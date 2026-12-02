//! E-07 isolated protocol model. Not registered in the live Delivery service.
//! The caller must supply an authenticated principal; no bearer token is accepted here.
//! An in-memory model is not durable storage, transport encryption or a deployed API.
use sha2::{Digest, Sha256};
use std::collections::HashMap;
use uuid::Uuid;

pub const MAX_SNAPSHOT_BYTES: usize = 16 * 1024 * 1024;
const MAX_RECEIPTS: usize = 100_000;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Role { Editor, Reader }

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Reject {
    Denied, Invalid, StaleRevision, OperationMismatch, Capacity,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Receipt {
    pub operation: Uuid,
    pub revision: u64,
    pub digest: [u8; 32],
}

struct Accepted {
    actor: Uuid,
    base: u64,
    receipt: Receipt,
}

pub struct Commit {
    pub book: Uuid,
    pub operation: Uuid,
    pub base: u64,
    // Opaque snapshot bytes; cryptography must be supplied and verified at integration.
    pub payload: Vec<u8>,
}

pub struct Book {
    id: Uuid,
    owner: Uuid,
    members: HashMap<Uuid, Role>,
    revision: u64,
    payload: Vec<u8>,
    accepted: HashMap<Uuid, Accepted>,
}

impl Book {
    pub fn new(id: Uuid, owner: Uuid) -> Result<Self, Reject> {
        if id.is_nil() || owner.is_nil() { return Err(Reject::Invalid); }
        Ok(Self { id, owner, members: HashMap::new(), revision: 0,
            payload: Vec::new(), accepted: HashMap::new() })
    }

    fn check_book(&self, book: Uuid) -> Result<(), Reject> {
        if self.id != book { return Err(Reject::Denied); }
        Ok(())
    }

    fn can_read(&self, actor: Uuid) -> bool {
        actor == self.owner || self.members.contains_key(&actor)
    }

    fn can_write(&self, actor: Uuid) -> bool {
        actor == self.owner || self.members.get(&actor) == Some(&Role::Editor)
    }

    pub fn set_member(&mut self, actor: Uuid, book: Uuid, member: Uuid,
        role: Option<Role>) -> Result<(), Reject> {
        self.check_book(book)?;
        if actor != self.owner { return Err(Reject::Denied); }
        if member.is_nil() || member == self.owner { return Err(Reject::Invalid); }
        match role {
            Some(role) => { self.members.insert(member, role); }
            None => { self.members.remove(&member); }
        }
        Ok(())
    }

    pub fn read(&self, actor: Uuid, book: Uuid) -> Result<(u64, &[u8]), Reject> {
        self.check_book(book)?;
        if !self.can_read(actor) { return Err(Reject::Denied); }
        Ok((self.revision, &self.payload))
    }

    pub fn commit(&mut self, actor: Uuid, request: Commit) -> Result<Receipt, Reject> {
        // Check current authorization BEFORE receipt lookup, including retries.
        self.check_book(request.book)?;
        if !self.can_write(actor) { return Err(Reject::Denied); }
        if request.operation.is_nil() || request.payload.is_empty()
            || request.payload.len() > MAX_SNAPSHOT_BYTES { return Err(Reject::Invalid); }
        let digest: [u8; 32] = Sha256::digest(&request.payload).into();
        if let Some(prior) = self.accepted.get(&request.operation) {
            if prior.actor != actor || prior.base != request.base || prior.receipt.digest != digest {
                return Err(Reject::OperationMismatch);
            }
            return Ok(prior.receipt.clone());
        }
        if request.base != self.revision { return Err(Reject::StaleRevision); }
        if self.accepted.len() >= MAX_RECEIPTS { return Err(Reject::Capacity); }
        let next = self.revision.checked_add(1).ok_or(Reject::Capacity)?;
        let receipt = Receipt { operation: request.operation, revision: next, digest };
        // The durable adapter must do these three changes in one database transaction.
        self.accepted.insert(request.operation, Accepted { actor, base: request.base, receipt: receipt.clone() });
        self.payload = request.payload;
        self.revision = next;
        Ok(receipt)
    }
}
