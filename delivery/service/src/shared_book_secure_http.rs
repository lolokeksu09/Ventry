//! M-03d: CI-only secure routes; all authority is evaluated inside the locked SQL functions.
//! Never register this router in the public Delivery binary.
use axum::{Router,Json,body::Bytes,extract::{DefaultBodyLimit,Path,Request,State},
 http::{HeaderMap,HeaderValue,StatusCode,header},middleware::{self,Next},
 response::{IntoResponse,Response},routing::{get,post,put},Extension};
use serde::Deserialize;
use serde_json::json;
use sha2::{Digest,Sha256};
use std::{sync::Arc,time::Duration};
use tokio::sync::Semaphore;
use tokio_postgres::{Client,NoTls};
use uuid::Uuid;

const MAX:usize=16*1024*1024;
struct App { db:Client, slots:Arc<Semaphore> }
type Shared=Arc<App>;
#[derive(Clone)]
struct Credential([u8;32]);

fn error(status:StatusCode,code:&str)->Response {
 (status,Json(json!({"error":code}))).into_response()
}
fn rejection(code:&str)->Response {
 match code {
  "denied"=>error(StatusCode::NOT_FOUND,"unavailable"),
  "invalid"=>error(StatusCode::BAD_REQUEST,"invalid"),
  "stale_revision"|"operation_mismatch"|"epoch_conflict"|"role_conflict"|"roster_conflict"|"invite_conflict"|"device_conflict"|"already_enrolled"=>error(StatusCode::CONFLICT,code),
  "capacity"=>error(StatusCode::SERVICE_UNAVAILABLE,"capacity"),
  _=>error(StatusCode::SERVICE_UNAVAILABLE,"unavailable"),
 }
}
fn single<'a>(h:&'a HeaderMap,key:&str)->Option<&'a str>{
 let mut values=h.get_all(key).iter();
 let v=values.next()?.to_str().ok()?;
 if values.next().is_some(){return None;}
 Some(v)
}
fn canonical(s:&str)->bool {
 s.len()==64 && s.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b))
}
fn token(s:&str)->Option<[u8;32]>{
 if !canonical(s){return None;}
 Some(Sha256::digest(s.as_bytes()).into())
}
fn digest(s:&str)->Option<Vec<u8>>{
 if !canonical(s){return None;}
 hex::decode(s).ok()
}
async fn guard(State(app):State<Shared>,mut request:Request,next:Next)->Response{
 let mut response=async{
  let Some(d)=single(request.headers(),"authorization").and_then(|v|v.strip_prefix("Bearer ")).and_then(token)
   else{return error(StatusCode::UNAUTHORIZED,"unauthorized");};
  let Ok(_permit)=app.slots.clone().try_acquire_owned() else{return error(StatusCode::TOO_MANY_REQUESTS,"try_later");};
  request.extensions_mut().insert(Credential(d));
  match tokio::time::timeout(Duration::from_secs(15),next.run(request)).await{
   Ok(response)=>response,
   Err(_)=>error(StatusCode::REQUEST_TIMEOUT,"retry_same_operation"),
  }
 }.await;
 response.headers_mut().insert(header::CACHE_CONTROL,HeaderValue::from_static("no-store"));
 response.headers_mut().insert(header::X_CONTENT_TYPE_OPTIONS,HeaderValue::from_static("nosniff"));
 response
}
fn binary(bytes:Vec<u8>,revision:Option<i64>,epoch:i64,transfer:Option<Uuid>)->Response{
 let mut r=bytes.into_response();
 let h=r.headers_mut();
 h.insert("x-key-epoch",HeaderValue::from_str(&epoch.to_string()).expect("integer"));
 if let Some(rev)=revision{h.insert("x-book-revision",HeaderValue::from_str(&rev.to_string()).expect("integer"));}
 if let Some(id)=transfer{h.insert("x-transfer-id",HeaderValue::from_str(&id.to_string()).expect("uuid"));}
 r
}
async fn read(State(app):State<Shared>,Extension(c):Extension<Credential>,Path(book):Path<Uuid>)->Response{
 let Ok(r)=app.db.query_one("SELECT status,revision,epoch,payload FROM shared_book.secure_read($1,$2)",&[&book,&&c.0[..]]).await
 else{return rejection("unavailable");};
 let Ok(status)=r.try_get::<_,String>(0) else{return rejection("unavailable");};
 if status!="ok"{return rejection(&status);}
 match (r.try_get::<_,i64>(1),r.try_get::<_,i64>(2),r.try_get::<_,Vec<u8>>(3)){
  (Ok(rev),Ok(epoch),Ok(bytes))=>binary(bytes,Some(rev),epoch,None),
  _=>rejection("unavailable"),
 }
}
async fn commit(app:Shared,c:Credential,book:Uuid,h:HeaderMap,body:Bytes,rotate:bool)->Response{
 if single(&h,"content-type")!=Some("application/octet-stream"){return error(StatusCode::UNSUPPORTED_MEDIA_TYPE,"invalid_type");}
 let op=single(&h,"x-operation-id").and_then(|s|Uuid::parse_str(s).ok());
 let base=single(&h,"x-base-revision").and_then(|s|s.parse::<i64>().ok());
 let epoch=single(&h,"x-key-epoch").and_then(|s|s.parse::<i64>().ok());
 let (Some(op),Some(base),Some(epoch))=(op,base,epoch) else{return rejection("invalid");};
 let revoke=if h.contains_key("x-revoke-device"){
  if !rotate{return rejection("invalid");}
  let Some(id)=single(&h,"x-revoke-device").and_then(|s|Uuid::parse_str(s).ok()) else{return rejection("invalid");};
  Some(id)
 }else{None};
 // VRT1: magic + u32 BE manifest byte length + JSON array + exact VSB1.
 let (manifest,payload)=if rotate {
  if body.len()<8||&body[..4]!=b"VRT1"{return rejection("invalid");}
  let n=u32::from_be_bytes(body[4..8].try_into().expect("length")) as usize;
  if n==0||n>100000||body.len()<8+n{return rejection("invalid");}
  let Ok(m)=serde_json::from_slice::<serde_json::Value>(&body[8..8+n]) else{return rejection("invalid");};
  if !m.is_array(){return rejection("invalid");}
  (m,&body[8+n..])
 }else{(json!([]),&body[..])};
 if op.is_nil()||base<0||epoch<=0||!(81..=MAX).contains(&payload.len()){return rejection("invalid");}
 let Ok(r)=app.db.query_one("SELECT status,revision,epoch,digest FROM shared_book.commit_with_delivery($1,$2,$3,$4,$5,$6,$7,$8,$9)",
 &[&book,&&c.0[..],&op,&base,&epoch,&payload,&rotate,&revoke,&manifest]).await else{return rejection("unavailable");};
 let Ok(status)=r.try_get::<_,String>(0) else{return rejection("unavailable");};
 if status!="ok"{return rejection(&status);}
 match (r.try_get::<_,i64>(1),r.try_get::<_,i64>(2),r.try_get::<_,Vec<u8>>(3)){
  (Ok(revision),Ok(epoch),Ok(d))=>Json(json!({"operation_id":op,"revision":revision,"epoch":epoch,"digest":hex::encode(d)})).into_response(),
  _=>rejection("unavailable"),
 }
}
async fn write(State(app):State<Shared>,Extension(c):Extension<Credential>,Path(book):Path<Uuid>,h:HeaderMap,body:Bytes)->Response{
 commit(app,c,book,h,body,false).await
}
async fn rotate(State(app):State<Shared>,Extension(c):Extension<Credential>,Path(book):Path<Uuid>,h:HeaderMap,body:Bytes)->Response{
 commit(app,c,book,h,body,true).await
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Invite { transfer_id:Uuid,device_id:Uuid,invite_digest:String,device_digest:String,role:String,epoch:i64,packet_hex:String,proof_digest:String,challenge_hex:String }
async fn issue(State(app):State<Shared>,Extension(c):Extension<Credential>,Path(book):Path<Uuid>,Json(i):Json<Invite>)->Response{
 let (Some(invite),Some(device))=(digest(&i.invite_digest),digest(&i.device_digest)) else{return rejection("invalid");};
 if !(1054..=1212).contains(&i.packet_hex.len()){return rejection("invalid");}
 let Ok(packet)=hex::decode(&i.packet_hex) else{return rejection("invalid");};
 let Some(proof)=digest(&i.proof_digest) else{return rejection("invalid");};
 if !(774..=932).contains(&i.challenge_hex.len()){return rejection("invalid");}
 let Ok(challenge)=hex::decode(&i.challenge_hex) else{return rejection("invalid");};
 let Ok(r)=app.db.query_one("SELECT shared_book.issue_confirmed_invite($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)",
 &[&book,&&c.0[..],&i.transfer_id,&i.device_id,&invite,&device,&i.role,&i.epoch,&packet,&proof,&challenge]).await else{return rejection("unavailable");};
 match r.try_get::<_,String>(0){Ok(s) if s=="ok"=>Json(json!({"status":"ok"})).into_response(),Ok(s)=>rejection(&s),Err(_)=>rejection("unavailable")}
}
async fn claim(State(app):State<Shared>,Extension(c):Extension<Credential>,Path(book):Path<Uuid>,h:HeaderMap)->Response{
 let Some(invite)=single(&h,"x-invite-token").and_then(token) else{return rejection("invalid");};
 let Ok(r)=app.db.query_one("SELECT status,epoch,transfer,packet,challenge FROM shared_book.fetch_confirmed_invite($1,$2,$3)",
 &[&book,&&invite[..],&&c.0[..]]).await else{return rejection("unavailable");};
 let Ok(status)=r.try_get::<_,String>(0) else{return rejection("unavailable");};
 if status!="ok"{return rejection(&status);}
 match(r.try_get::<_,i64>(1),r.try_get::<_,Uuid>(2),r.try_get::<_,Vec<u8>>(3),r.try_get::<_,Vec<u8>>(4)){
  (Ok(epoch),Ok(id),Ok(packet),Ok(challenge))=>Json(json!({"epoch":epoch,"transfer_id":id,"packet_hex":hex::encode(packet),"challenge_hex":hex::encode(challenge)})).into_response(),
  _=>rejection("unavailable"),
 }
}
async fn confirm(State(app):State<Shared>,Extension(c):Extension<Credential>,Path(book):Path<Uuid>,h:HeaderMap)->Response{
 let Some(invite)=single(&h,"x-invite-token").and_then(token) else{return rejection("invalid");};
 let Some(proof)=single(&h,"x-enrollment-proof").and_then(token) else{return rejection("invalid");};
 let Ok(r)=app.db.query_one("SELECT status,epoch,transfer,packet FROM shared_book.confirm_invite($1,$2,$3,$4)",
 &[&book,&&invite[..],&&c.0[..],&&proof[..]]).await else{return rejection("unavailable");};
 let Ok(status)=r.try_get::<_,String>(0) else{return rejection("unavailable");};
 if status!="ok"{return rejection(&status);}
 match(r.try_get::<_,i64>(1),r.try_get::<_,Uuid>(2),r.try_get::<_,Vec<u8>>(3)){
  (Ok(epoch),Ok(id),Ok(packet))=>binary(packet,None,epoch,Some(id)),
  _=>rejection("unavailable"),
 }
}
async fn cancel(State(app):State<Shared>,Extension(c):Extension<Credential>,Path((book,transfer)):Path<(Uuid,Uuid)>)->Response{
 let Ok(r)=app.db.query_one("SELECT shared_book.cancel_invite($1,$2,$3)",&[&book,&&c.0[..],&transfer]).await else{return rejection("unavailable");};
 match r.try_get::<_,String>(0){Ok(s) if s=="ok"=>Json(json!({"status":"ok"})).into_response(),Ok(s)=>rejection(&s),Err(_)=>rejection("unavailable")}
}
async fn team_self(State(app):State<Shared>,Extension(c):Extension<Credential>,Path(book):Path<Uuid>)->Response{
 let Ok(r)=app.db.query_one("SELECT status,device,role,revision,epoch FROM shared_book.team_self($1,$2)",&[&book,&&c.0[..]]).await else{return rejection("unavailable");};
 let Ok(s)=r.try_get::<_,String>(0) else{return rejection("unavailable");};
 if s!="ok"{return rejection(&s);}
 match(r.try_get::<_,Uuid>(1),r.try_get::<_,String>(2),r.try_get::<_,i64>(3),r.try_get::<_,i64>(4)){
  (Ok(device),Ok(role),Ok(revision),Ok(epoch))=>Json(json!({"device_id":device,"role":role,"revision":revision,"epoch":epoch})).into_response(),
  _=>rejection("unavailable"),
 }
}
async fn team_roster(State(app):State<Shared>,Extension(c):Extension<Credential>,Path(book):Path<Uuid>)->Response{
 let Ok(r)=app.db.query_one("SELECT status,revision,epoch,devices,invites FROM shared_book.team_roster($1,$2)",&[&book,&&c.0[..]]).await else{return rejection("unavailable");};
 let Ok(s)=r.try_get::<_,String>(0) else{return rejection("unavailable");};
 if s!="ok"{return rejection(&s);}
 match(r.try_get::<_,i64>(1),r.try_get::<_,i64>(2),r.try_get::<_,serde_json::Value>(3),r.try_get::<_,serde_json::Value>(4)){
  (Ok(revision),Ok(epoch),Ok(devices),Ok(invites))=>Json(json!({"revision":revision,"epoch":epoch,"devices":devices,"invites":invites})).into_response(),
  _=>rejection("unavailable"),
 }
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct RoleChange {operation_id:Uuid,expected_role:String,role:String,expected_role_version:i64}
async fn team_role(State(app):State<Shared>,Extension(c):Extension<Credential>,Path((book,device)):Path<(Uuid,Uuid)>,Json(i):Json<RoleChange>)->Response{
 let Ok(r)=app.db.query_one("SELECT shared_book.team_role_checked($1,$2,$3,$4,$5,$6,$7)",&[&book,&&c.0[..],&i.operation_id,&device,&i.expected_role,&i.role,&i.expected_role_version]).await else{return rejection("unavailable");};
 match r.try_get::<_,String>(0){Ok(s) if s=="ok"=>Json(json!({"status":"ok"})).into_response(),Ok(s)=>rejection(&s),Err(_)=>rejection("unavailable")}
}
async fn team_audit(State(app):State<Shared>,Extension(c):Extension<Credential>,Path(book):Path<Uuid>)->Response{
 let Ok(r)=app.db.query_one("SELECT status,events FROM shared_book.team_audit($1,$2)",&[&book,&&c.0[..]]).await else{return rejection("unavailable");};
 let Ok(s)=r.try_get::<_,String>(0) else{return rejection("unavailable");};
 if s!="ok"{return rejection(&s);}
 match r.try_get::<_,serde_json::Value>(1){Ok(events)=>Json(json!({"events":events})).into_response(),Err(_)=>rejection("unavailable")}
}
async fn rotation_packet(State(app):State<Shared>,Extension(c):Extension<Credential>,Path(book):Path<Uuid>)->Response{
 let Ok(r)=app.db.query_one("SELECT status,epoch,operation,packet FROM shared_book.current_rotation_packet($1,$2)",&[&book,&&c.0[..]]).await else{return rejection("unavailable");};
 let Ok(status)=r.try_get::<_,String>(0) else{return rejection("unavailable");};
 if status!="ok"{return rejection(&status);}
 match(r.try_get::<_,i64>(1),r.try_get::<_,Uuid>(2),r.try_get::<_,Vec<u8>>(3)){
  (Ok(epoch),Ok(operation),Ok(packet))=>binary(packet,None,epoch,Some(operation)),
  _=>rejection("unavailable"),
 }
}
pub async fn router()->Router{
 let (db,connection)=tokio_postgres::connect(&std::env::var("SHARED_BOOK_SECURE_DSN").expect("CI DSN required"),NoTls).await.expect("CI DB");
 tokio::spawn(async move{connection.await.expect("CI DB connection");});
 let r=db.query_one("SELECT current_database(),current_user",&[]).await.expect("CI identity");
 assert_eq!(r.get::<_,String>(0),"shared_book_ci");
 assert_eq!(r.get::<_,String>(1),"shared_book_secure_runtime");
 let app=Arc::new(App{db,slots:Arc::new(Semaphore::new(4))});
 Router::new()
 .route("/v2/books/{book}/self",get(team_self))
 .route("/v2/books/{book}/team",get(team_roster))
 .route("/v2/books/{book}/team/{device}/role",post(team_role).layer(DefaultBodyLimit::max(1024)))
 .route("/v2/books/{book}/team/audit",get(team_audit))
 .route("/v2/books/{book}/snapshot",get(read).put(write))
 .route("/v2/books/{book}/rotate",put(rotate).layer(DefaultBodyLimit::max(MAX+100008)))
 .route("/v2/books/{book}/key",get(rotation_packet))
 .route("/v2/books/{book}/invites",post(issue).layer(DefaultBodyLimit::max(4096)))
 .route("/v2/books/{book}/claim",post(claim).layer(DefaultBodyLimit::max(1024)))
 .route("/v2/books/{book}/confirm",post(confirm).layer(DefaultBodyLimit::max(1024)))
 .route("/v2/books/{book}/invites/{transfer}/cancel",post(cancel).layer(DefaultBodyLimit::max(1024)))
 .layer(DefaultBodyLimit::max(MAX))
 .layer(middleware::from_fn_with_state(app.clone(),guard)).with_state(app)
}
