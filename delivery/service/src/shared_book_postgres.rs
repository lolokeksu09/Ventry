//! CI-only durable adapter. It is not linked into the Delivery HTTP binary.
use tokio_postgres::{GenericClient, Error};
use uuid::Uuid;

#[derive(Debug, PartialEq, Eq)]
pub struct Reply {
    pub status: String,
    pub revision: Option<i64>,
    pub bytes: Option<Vec<u8>>,
}

pub async fn read(db: &impl GenericClient, book: Uuid, actor: Uuid) -> Result<Reply, Error> {
    let r=db.query_one("SELECT status,revision,payload FROM shared_book.read_snapshot($1,$2)",
        &[&book,&actor]).await?;
    Ok(Reply {status:r.try_get(0)?,revision:r.try_get(1)?,bytes:r.try_get(2)?})
}

pub async fn commit(db: &impl GenericClient, book: Uuid, actor: Uuid, operation: Uuid,
    base: i64, payload: &[u8]) -> Result<Reply, Error> {
    let r=db.query_one("SELECT status,revision,digest FROM shared_book.commit_snapshot($1,$2,$3,$4,$5)",
        &[&book,&actor,&operation,&base,&payload]).await?;
    Ok(Reply {status:r.try_get(0)?,revision:r.try_get(1)?,bytes:r.try_get(2)?})
}

pub async fn membership(db: &impl GenericClient, book: Uuid, actor: Uuid, member: Uuid,
    role: Option<&str>) -> Result<String, Error> {
    db.query_one("SELECT shared_book.set_member($1,$2,$3,$4)", &[&book,&actor,&member,&role])
        .await?.try_get(0)
}
