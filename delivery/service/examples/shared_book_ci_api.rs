//! Isolated synthetic TLS acceptance backend. Not a Delivery binary or production API.
#[path = "../src/shared_book_postgres.rs"]
mod storage;
#[path = "../src/shared_book_secure_http.rs"]
mod secure_http;

use axum::{Router, Json, body::Bytes, extract::{DefaultBodyLimit, Path, Request, State},
    http::{HeaderMap, HeaderValue, StatusCode, header}, middleware::{self, Next},
    response::{IntoResponse, Response}, routing::{get, post}, Extension};
use serde::Deserialize;
use serde_json::json;
use sha2::{Digest, Sha256};
use std::{sync::Arc, time::Duration};
use subtle::ConstantTimeEq;
use tokio::sync::Semaphore;
use tokio_postgres::{Client, NoTls};
use uuid::Uuid;

const MAX: usize = 16 * 1024 * 1024;
struct App { db: Client, tokens: Vec<([u8;32],Uuid)>, slots: Arc<Semaphore> }
type Shared = Arc<App>;

fn error(status: StatusCode, code: &str) -> Response {
    (status, Json(json!({"error":code}))).into_response()
}
fn rejection(code: &str) -> Response {
    match code {
        "denied" => error(StatusCode::NOT_FOUND, "unavailable"),
        "invalid" => error(StatusCode::BAD_REQUEST, "invalid"),
        "stale_revision" | "operation_mismatch" => error(StatusCode::CONFLICT, code),
        "capacity" => error(StatusCode::SERVICE_UNAVAILABLE, "capacity"),
        _ => error(StatusCode::SERVICE_UNAVAILABLE, "unavailable"),
    }
}
fn digest(token: &str) -> Option<[u8;32]> {
    if token.len()!=64 || !token.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) { return None; }
    Some(Sha256::digest(token.as_bytes()).into())
}
fn single<'a>(headers: &'a HeaderMap, key: &str) -> Option<&'a str> {
    let mut values=headers.get_all(key).iter();
    let value=values.next()?.to_str().ok()?;
    if values.next().is_some() { return None; }
    Some(value)
}
async fn guard(State(app): State<Shared>, mut request: Request, next: Next) -> Response {
    let mut response=async {
        let supplied=single(request.headers(),"authorization")
            .and_then(|v|v.strip_prefix("Bearer ")).and_then(digest);
        let Some(supplied)=supplied else {return error(StatusCode::UNAUTHORIZED,"unauthorized");};
        let mut actor=None;
        for (expected,id) in &app.tokens {
            if bool::from(expected.ct_eq(&supplied)) { actor=Some(*id); }
        }
        let Some(actor)=actor else {return error(StatusCode::UNAUTHORIZED,"unauthorized");};
        let Ok(_permit)=app.slots.clone().try_acquire_owned() else {return error(StatusCode::TOO_MANY_REQUESTS,"try_later");};
        request.extensions_mut().insert(actor);
        match tokio::time::timeout(Duration::from_secs(15),next.run(request)).await {
            Ok(response)=>response,
            Err(_)=>error(StatusCode::REQUEST_TIMEOUT,"retry_same_operation"),
        }
    }.await;
    response.headers_mut().insert(header::CACHE_CONTROL,HeaderValue::from_static("no-store"));
    response.headers_mut().insert(header::X_CONTENT_TYPE_OPTIONS,HeaderValue::from_static("nosniff"));
    response
}
async fn read(State(app):State<Shared>, Extension(actor):Extension<Uuid>, Path(book):Path<Uuid>) -> Response {
    match storage::read(&app.db,book,actor).await {
        Ok(r) if r.status=="ok" => {
            let (Some(rev),Some(bytes))=(r.revision,r.bytes) else {return rejection("unavailable");};
            let mut response=bytes.into_response();
            response.headers_mut().insert("x-book-revision",HeaderValue::from_str(&rev.to_string()).expect("integer header"));
            response
        }
        Ok(r)=>rejection(&r.status),
        Err(_)=>rejection("unavailable"),
    }
}
async fn write(State(app):State<Shared>, Extension(actor):Extension<Uuid>, Path(book):Path<Uuid>,
    headers:HeaderMap, body:Bytes) -> Response {
    if single(&headers,"content-type")!=Some("application/octet-stream") {return error(StatusCode::UNSUPPORTED_MEDIA_TYPE,"invalid_type");}
    let operation=single(&headers,"x-operation-id").and_then(|v|Uuid::parse_str(v).ok());
    let base=single(&headers,"x-base-revision").and_then(|v|v.parse::<i64>().ok());
    let (Some(operation),Some(base))=(operation,base) else {return rejection("invalid");};
    if operation.is_nil() || base<0 || body.is_empty() || body.len()>MAX {return rejection("invalid");}
    match storage::commit(&app.db,book,actor,operation,base,&body).await {
        Ok(r) if r.status=="ok"=>{
            let (Some(rev),Some(bytes))=(r.revision,r.bytes) else {return rejection("unavailable");};
            Json(json!({"operation_id":operation,"revision":rev,"digest":hex::encode(bytes)})).into_response()
        }
        Ok(r)=>rejection(&r.status),
        Err(_)=>rejection("unavailable"),
    }
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Membership { role: serde_json::Value }
async fn member(State(app):State<Shared>, Extension(actor):Extension<Uuid>,
    Path((book,member)):Path<(Uuid,Uuid)>, Json(request):Json<Membership>) -> Response {
    // JSON null is an explicit revocation. Missing role must not revoke a member accidentally.
    let role=match &request.role { serde_json::Value::Null=>None, serde_json::Value::String(s)=>Some(s.as_str()), _=>return rejection("invalid") };
    match storage::membership(&app.db,book,actor,member,role).await {
        Ok(status) if status=="ok"=>Json(json!({"status":"ok"})).into_response(),
        Ok(status)=>rejection(&status),
        Err(_)=>rejection("unavailable"),
    }
}

#[tokio::main]
async fn main() {
    let (db,connection)=tokio_postgres::connect(&std::env::var("SHARED_BOOK_TEST_DSN").expect("CI DSN required"),NoTls).await.expect("CI DB");
    tokio::spawn(async move { connection.await.expect("CI DB connection"); });
    let row=db.query_one("SELECT current_database(),current_user",&[]).await.expect("CI DB identity");
    assert_eq!(row.get::<_,String>(0),"shared_book_ci");
    assert_eq!(row.get::<_,String>(1),"shared_book_runtime");
    let mut tokens=Vec::new();
    for (name,id) in [("SHARED_OWNER_TOKEN",5u128),("SHARED_EDITOR_TOKEN",3),("SHARED_OTHER_TOKEN",2)] {
        let token=digest(&std::env::var(name).expect("CI credential required")).expect("canonical CI credential");
        assert!(!tokens.iter().any(|(prior,_)| prior==&token),"distinct CI credentials required");
        tokens.push((token,Uuid::from_u128(id)));
    }
    let app=Arc::new(App{db,tokens,slots:Arc::new(Semaphore::new(4))});
    let routes=Router::new()
        .route("/v1/books/{book}/snapshot",get(read).put(write))
        .route("/v1/books/{book}/members/{member}",post(member).layer(DefaultBodyLimit::max(1024)))
        .layer(DefaultBodyLimit::max(MAX))
        .layer(middleware::from_fn_with_state(app.clone(),guard)).with_state(app);
    let routes=routes.merge(secure_http::router().await);
    let listener=tokio::net::TcpListener::bind("127.0.0.1:18971").await.expect("CI loopback");
    axum::serve(listener,routes).await.expect("CI API");
}
