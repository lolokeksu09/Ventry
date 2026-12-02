#[path = "../src/shared_book_protocol.rs"]
mod protocol;

use protocol::{Book, Commit, Reject, Role, MAX_SNAPSHOT_BYTES};
use uuid::Uuid;

fn id(n: u128) -> Uuid { Uuid::from_u128(n) }
fn command(book: u128, op: u128, base: u64, bytes: &[u8]) -> Commit {
    Commit { book: id(book), operation: id(op), base, payload: bytes.to_vec() }
}

#[test]
fn two_devices_conflict_without_overwrite_and_retry_is_idempotent() {
    let mut book = Book::new(id(1), id(2)).unwrap();
    book.set_member(id(2), id(1), id(3), Some(Role::Editor)).unwrap();
    let receipt = book.commit(id(2), command(1, 10, 0, b"snapshot A")).unwrap();
    assert_eq!(receipt.revision, 1);
    assert_eq!(book.commit(id(3), command(1, 11, 0, b"snapshot B")), Err(Reject::StaleRevision));
    assert_eq!(book.read(id(3), id(1)).unwrap(), (1, b"snapshot A".as_slice()));
    let merged = book.commit(id(3), command(1, 12, 1, b"explicitly reconciled")).unwrap();
    assert_eq!(merged.revision, 2);
    assert_eq!(book.commit(id(2), command(1, 10, 0, b"snapshot A")).unwrap(), receipt);
    assert_eq!(book.read(id(2), id(1)).unwrap(), (2, b"explicitly reconciled".as_slice()));
}

#[test]
fn replay_cannot_change_body_actor_or_base() {
    let mut book = Book::new(id(1), id(2)).unwrap();
    book.set_member(id(2), id(1), id(3), Some(Role::Editor)).unwrap();
    book.commit(id(2), command(1, 10, 0, b"A")).unwrap();
    assert_eq!(book.commit(id(2), command(1, 10, 0, b"B")), Err(Reject::OperationMismatch));
    assert_eq!(book.commit(id(3), command(1, 10, 0, b"A")), Err(Reject::OperationMismatch));
    assert_eq!(book.commit(id(2), command(1, 10, 1, b"A")), Err(Reject::OperationMismatch));
    assert_eq!(book.read(id(2), id(1)).unwrap(), (1, b"A".as_slice()));
}

#[test]
fn tenant_isolation_and_role_revocation_checked_at_each_operation() {
    let mut a = Book::new(id(1), id(2)).unwrap();
    let mut b = Book::new(id(4), id(5)).unwrap();
    a.set_member(id(2), id(1), id(3), Some(Role::Reader)).unwrap();
    assert_eq!(a.set_member(id(3), id(1), id(3), Some(Role::Editor)), Err(Reject::Denied));
    assert_eq!(a.commit(id(3), command(1, 10, 0, b"A")), Err(Reject::Denied));
    assert_eq!(a.read(id(3), id(1)).unwrap().0, 0);
    assert_eq!(a.read(id(2), id(4)), Err(Reject::Denied));
    assert_eq!(a.commit(id(2), command(4, 10, 0, b"A")), Err(Reject::Denied));
    assert_eq!(b.commit(id(2), command(4, 10, 0, b"A")), Err(Reject::Denied));
    a.set_member(id(2), id(1), id(3), Some(Role::Editor)).unwrap();
    a.commit(id(3), command(1, 10, 0, b"A")).unwrap();
    a.set_member(id(2), id(1), id(3), None).unwrap();
    assert_eq!(a.commit(id(3), command(1, 10, 0, b"A")), Err(Reject::Denied));
    assert_eq!(a.read(id(3), id(1)), Err(Reject::Denied));
    assert_eq!(b.read(id(5), id(4)).unwrap().0, 0);
}

#[test]
fn invalid_request_leaves_revision_and_receipts_unchanged() {
    let mut book = Book::new(id(1), id(2)).unwrap();
    assert_eq!(book.commit(id(2), command(1, 0, 0, b"A")), Err(Reject::Invalid));
    assert_eq!(book.commit(id(2), command(1, 10, 0, b"")), Err(Reject::Invalid));
    assert_eq!(book.commit(id(2), command(1, 10, 0, &vec![0; MAX_SNAPSHOT_BYTES + 1])), Err(Reject::Invalid));
    assert_eq!(book.read(id(2), id(1)).unwrap().0, 0);
    assert_eq!(book.commit(id(2), command(1, 10, 0, b"A")).unwrap().revision, 1);
}
