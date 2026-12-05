-- E-07 M-06d: CI-only license continuity authority. No production migration.
BEGIN;
DO $$ BEGIN
 IF current_database()<>'shared_book_ci' THEN RAISE EXCEPTION 'CI database required'; END IF;
END $$;
-- Existing Delivery subscription is the sole source of entitlement.
CREATE TABLE shared_book.book_license (
 book_id uuid PRIMARY KEY REFERENCES shared_book.books(id),
 subscription_id uuid NOT NULL REFERENCES delivery.subscription(id),
 installation_id uuid NOT NULL,
 binding_revision bigint NOT NULL CHECK(binding_revision>0)
);
REVOKE ALL ON shared_book.book_license FROM PUBLIC,shared_book_api,shared_book_secure_api,shared_book_invite_api;
-- Call within the locked book transaction. Delivery bind and renewal
-- serialize on the same subscription row; Delivery never locks a book.
CREATE FUNCTION shared_book.active_book_license(p_book uuid)
RETURNS boolean LANGUAGE plpgsql VOLATILE SET search_path=pg_catalog AS $$
DECLARE binding shared_book.book_license%ROWTYPE; s delivery.subscription%ROWTYPE;
BEGIN
 SELECT * INTO binding FROM shared_book.book_license WHERE book_id=p_book FOR SHARE;
 IF NOT FOUND THEN RETURN false; END IF;
 SELECT * INTO s FROM delivery.subscription WHERE id=binding.subscription_id FOR SHARE;
 IF NOT FOUND OR s.product_code IS DISTINCT FROM 'raschet'
  OR s.installation_id IS DISTINCT FROM binding.installation_id
  OR s.valid_until IS NULL OR s.valid_until<=clock_timestamp() THEN RETURN false; END IF;
 RETURN binding.binding_revision IS NOT DISTINCT FROM
  (SELECT max(e.revision) FROM delivery.installation_event e WHERE e.subscription_id=s.id);
END $$;
-- Established secure operations use device_actor under the book lock.
CREATE OR REPLACE FUNCTION shared_book.device_actor(p_book uuid,p_digest bytea)
RETURNS uuid LANGUAGE plpgsql VOLATILE SET search_path=pg_catalog AS $$
DECLARE actor uuid;
BEGIN
 SELECT device_id INTO actor FROM shared_book.devices
 WHERE book_id=p_book AND credential_digest=p_digest AND NOT revoked;
 IF NOT FOUND OR NOT shared_book.active_book_license(p_book) THEN RETURN NULL; END IF;
 RETURN actor;
END $$;
-- Pending recipients have no membership; check license before fetch/confirm.
CREATE OR REPLACE FUNCTION shared_book.fetch_confirmed_invite(p_book uuid,p_invite bytea,p_credential bytea)
RETURNS TABLE(status text,epoch bigint,transfer uuid,packet bytea,challenge bytea)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; i shared_book.invites%ROWTYPE; c bytea;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND OR NOT shared_book.active_book_license(p_book) THEN RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::uuid,NULL::bytea,NULL::bytea; RETURN; END IF;
 SELECT * INTO i FROM shared_book.invites WHERE book_id=p_book AND invite_digest=p_invite AND device_digest=p_credential;
 IF NOT FOUND OR i.canceled OR i.expires_at<=clock_timestamp() OR i.key_epoch<>b.key_epoch THEN
   RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::uuid,NULL::bytea,NULL::bytea; RETURN;
 END IF;
 IF i.consumed AND (shared_book.device_actor(p_book,p_credential) IS DISTINCT FROM i.device_id OR NOT EXISTS
    (SELECT 1 FROM shared_book.members m WHERE m.book_id=p_book AND m.actor_id=i.device_id)) THEN
   RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::uuid,NULL::bytea,NULL::bytea; RETURN;
 END IF;
 SELECT p.challenge INTO c FROM shared_book.invite_proofs p WHERE p.book_id=p_book AND p.transfer_id=i.transfer_id;
 IF NOT FOUND THEN RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::uuid,NULL::bytea,NULL::bytea; RETURN; END IF;
 RETURN QUERY SELECT 'ok'::text,i.key_epoch,i.transfer_id,i.packet,c;
END $$;

-- SQL rechecks all current constraints under the same book lock. Only this
-- proof-gated function may invoke the old membership-creating claim primitive.
CREATE OR REPLACE FUNCTION shared_book.confirm_invite(p_book uuid,p_invite bytea,p_credential bytea,p_proof bytea)
RETURNS TABLE(status text,epoch bigint,transfer uuid,packet bytea)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; i shared_book.invites%ROWTYPE;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND OR NOT shared_book.active_book_license(p_book) THEN RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::uuid,NULL::bytea; RETURN; END IF;
 SELECT * INTO i FROM shared_book.invites WHERE book_id=p_book AND invite_digest=p_invite AND device_digest=p_credential;
 IF NOT FOUND OR i.canceled OR i.expires_at<=clock_timestamp() OR i.key_epoch<>b.key_epoch OR NOT EXISTS
   (SELECT 1 FROM shared_book.invite_proofs p WHERE p.book_id=p_book AND p.transfer_id=i.transfer_id AND p.proof_digest=p_proof)
 THEN RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::uuid,NULL::bytea; RETURN; END IF;
 RETURN QUERY SELECT * FROM shared_book.claim_invite(p_book,p_invite,p_credential);
END $$;


REVOKE ALL ON FUNCTION shared_book.active_book_license(uuid),shared_book.device_actor(uuid,bytea)
 FROM PUBLIC,shared_book_api,shared_book_secure_api,shared_book_invite_api;
COMMIT;
