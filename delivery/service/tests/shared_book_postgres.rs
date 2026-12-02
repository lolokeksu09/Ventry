#[path = "../src/shared_book_postgres.rs"]
mod storage;

use sha2::{Digest,Sha256};
use tokio_postgres::{Client, NoTls};
use uuid::Uuid;

fn id(n:u128)->Uuid { Uuid::from_u128(n) }
async fn connect()->Client {
    let dsn=std::env::var("SHARED_BOOK_TEST_DSN").expect("isolated CI DSN required");
    let (client,connection)=tokio_postgres::connect(&dsn,NoTls).await.unwrap();
    tokio::spawn(async move { connection.await.expect("CI connection"); });
    let row=client.query_one("SELECT current_database(),current_user",&[]).await.unwrap();
    assert_eq!(row.get::<_,String>(0),"shared_book_ci");
    assert_eq!(row.get::<_,String>(1),"shared_book_runtime");
    client
}

#[tokio::test]
#[ignore = "requires isolated PostgreSQL CI fixture"]
async fn concurrent_rollback_and_revocation() {
    let mut a=connect().await;
    let b=connect().await;
    let book=id(1); let owner=id(2); let editor=id(3);
    assert!(a.query("SELECT * FROM shared_book.books",&[]).await.is_err());
    assert!(a.execute("UPDATE shared_book.books SET revision=0",&[]).await.is_err());
    assert_eq!(storage::membership(&a,book,owner,editor,Some("reader")).await.unwrap(),"ok");
    assert_eq!(storage::read(&b,book,editor).await.unwrap().revision,Some(0));
    assert_eq!(storage::commit(&b,book,editor,id(10),0,b"denied").await.unwrap().status,"denied");
    assert_eq!(storage::membership(&b,book,editor,editor,Some("editor")).await.unwrap(),"denied");
    assert_eq!(storage::read(&a,id(4),owner).await.unwrap().status,"denied");
    assert_eq!(storage::commit(&a,id(4),owner,id(10),0,b"denied").await.unwrap().status,"denied");
    assert_eq!(storage::membership(&a,book,owner,editor,Some("editor")).await.unwrap(),"ok");

    let (first,second)=tokio::join!(
        storage::commit(&a,book,owner,id(10),0,b"A"),
        storage::commit(&b,book,editor,id(11),0,b"B"));
    let first=first.unwrap(); let second=second.unwrap();
    assert!(matches!((first.status.as_str(),second.status.as_str()),("ok","stale_revision")|("stale_revision","ok")));
    let (actor,op,payload,receipt)=if first.status=="ok" {(owner,id(10),b"A".as_slice(),first)}
        else {(editor,id(11),b"B".as_slice(),second)};
    assert_eq!(receipt.revision,Some(1));
    assert_eq!(storage::read(&a,book,owner).await.unwrap().bytes.as_deref(),Some(payload));
    assert_eq!(storage::commit(&a,book,actor,op,0,payload).await.unwrap(),receipt);
    assert_eq!(storage::commit(&a,book,actor,op,0,b"different").await.unwrap().status,"operation_mismatch");

    let tx=a.transaction().await.unwrap();
    assert_eq!(storage::commit(&tx,book,owner,id(12),1,b"uncommitted").await.unwrap().revision,Some(2));
    tx.rollback().await.unwrap();
    assert_eq!(storage::read(&b,book,editor).await.unwrap().revision,Some(1));
    let durable=storage::commit(&a,book,owner,id(12),1,b"durable").await.unwrap();
    assert_eq!(durable.revision,Some(2));
    assert_eq!(durable.bytes,Some(Sha256::digest(b"durable").to_vec()));
    let editor_receipt=storage::commit(&b,book,editor,id(13),2,b"final").await.unwrap();
    assert_eq!(editor_receipt.revision,Some(3));
    assert_eq!(storage::membership(&a,book,owner,editor,None).await.unwrap(),"ok");
    assert_eq!(storage::commit(&b,book,editor,id(13),2,b"final").await.unwrap().status,"denied");
    assert_eq!(storage::read(&b,book,editor).await.unwrap().status,"denied");
    assert_eq!(storage::read(&a,id(4),id(5)).await.unwrap().revision,Some(0));
    assert_eq!(storage::commit(&a,book,owner,id(14),3,b"").await.unwrap().status,"invalid");
    assert_eq!(storage::read(&a,book,owner).await.unwrap().revision,Some(3));
}

#[tokio::test]
#[ignore = "must run after database restart and first CI scenario"]
async fn durable_receipt_after_restart() {
    let c=connect().await;
    let r=storage::read(&c,id(1),id(2)).await.unwrap();
    assert_eq!(r.revision,Some(3));
    assert_eq!(r.bytes.as_deref(),Some(b"final".as_slice()));
    let retry=storage::commit(&c,id(1),id(2),id(12),1,b"durable").await.unwrap();
    assert_eq!(retry.status,"ok");
    assert_eq!(retry.revision,Some(2));
    assert_eq!(retry.bytes,Some(Sha256::digest(b"durable").to_vec()));
    assert_eq!(storage::commit(&c,id(1),id(3),id(13),2,b"final").await.unwrap().status,"denied");
    assert_eq!(storage::read(&c,id(1),id(2)).await.unwrap(),r);
}
