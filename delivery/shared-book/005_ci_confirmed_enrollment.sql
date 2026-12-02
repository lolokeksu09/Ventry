-- M-05c-a: two-phase enrollment, isolated CI database only.
BEGIN;
DO $$ BEGIN
 IF current_database()<>'shared_book_ci' THEN RAISE EXCEPTION 'CI database required'; END IF;
END $$;
CREATE TABLE shared_book.invite_proofs (
 book_id uuid NOT NULL,
 transfer_id uuid NOT NULL,
 proof_digest bytea NOT NULL UNIQUE CHECK(octet_length(proof_digest)=32),
 challenge bytea NOT NULL CHECK(octet_length(challenge) BETWEEN 387 AND 466),
 PRIMARY KEY(book_id,transfer_id),
 FOREIGN KEY(book_id,transfer_id) REFERENCES shared_book.invites(book_id,transfer_id)
);
-- Owner must encrypt an independent random 32-byte proof to the SAME verified
-- RSA-3072 public key as VKT1. Digest is SHA256 of lowercase hex ASCII.
-- Server does not learn book key, proof plaintext or recipient private key.
CREATE FUNCTION shared_book.issue_confirmed_invite(p_book uuid,p_owner bytea,p_transfer uuid,p_device uuid,
 p_invite bytea,p_credential bytea,p_role text,p_epoch bigint,p_packet bytea,p_proof bytea,p_challenge bytea)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; prior shared_book.invite_proofs%ROWTYPE; result text;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND OR shared_book.device_actor(p_book,p_owner) IS DISTINCT FROM b.owner_id THEN RETURN 'denied'; END IF;
 IF p_proof IS NULL OR octet_length(p_proof)<>32 OR p_challenge IS NULL
 OR octet_length(p_challenge) NOT BETWEEN 387 AND 466 OR p_proof=p_invite OR p_proof=p_credential OR p_proof=p_owner THEN RETURN 'invalid'; END IF;
 IF get_byte(p_challenge,384)*256+get_byte(p_challenge,385)<>octet_length(p_challenge)-386 THEN RETURN 'invalid'; END IF;
 SELECT * INTO prior FROM shared_book.invite_proofs WHERE book_id=p_book AND transfer_id=p_transfer;
 IF FOUND THEN
   IF prior.proof_digest<>p_proof OR prior.challenge<>p_challenge THEN RETURN 'invite_conflict'; END IF;
   RETURN shared_book.issue_invite(p_book,p_owner,p_transfer,p_device,p_invite,p_credential,p_role,p_epoch,p_packet);
 END IF;
 -- Never upgrade a legacy offer into a confirmed offer.
 IF EXISTS(SELECT 1 FROM shared_book.invites WHERE book_id=p_book AND transfer_id=p_transfer) THEN RETURN 'invite_conflict'; END IF;
 BEGIN
   result:=shared_book.issue_invite(p_book,p_owner,p_transfer,p_device,p_invite,p_credential,p_role,p_epoch,p_packet);
   IF result<>'ok' THEN RETURN result; END IF;
   INSERT INTO shared_book.invite_proofs VALUES(p_book,p_transfer,p_proof,p_challenge);
 EXCEPTION WHEN unique_violation THEN RETURN 'invite_conflict';
 END;
 RETURN 'ok';
END $$;

-- Fetch is read-only with respect to membership. Both tokens required, no proof digest returned.
CREATE FUNCTION shared_book.fetch_confirmed_invite(p_book uuid,p_invite bytea,p_credential bytea)
RETURNS TABLE(status text,epoch bigint,transfer uuid,packet bytea,challenge bytea)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; i shared_book.invites%ROWTYPE; c bytea;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND THEN RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::uuid,NULL::bytea,NULL::bytea; RETURN; END IF;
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
CREATE FUNCTION shared_book.confirm_invite(p_book uuid,p_invite bytea,p_credential bytea,p_proof bytea)
RETURNS TABLE(status text,epoch bigint,transfer uuid,packet bytea)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; i shared_book.invites%ROWTYPE;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND THEN RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::uuid,NULL::bytea; RETURN; END IF;
 SELECT * INTO i FROM shared_book.invites WHERE book_id=p_book AND invite_digest=p_invite AND device_digest=p_credential;
 IF NOT FOUND OR i.canceled OR i.expires_at<=clock_timestamp() OR i.key_epoch<>b.key_epoch OR NOT EXISTS
   (SELECT 1 FROM shared_book.invite_proofs p WHERE p.book_id=p_book AND p.transfer_id=i.transfer_id AND p.proof_digest=p_proof)
 THEN RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::uuid,NULL::bytea; RETURN; END IF;
 RETURN QUERY SELECT * FROM shared_book.claim_invite(p_book,p_invite,p_credential);
END $$;

REVOKE ALL ON shared_book.invite_proofs FROM PUBLIC,shared_book_api,shared_book_secure_api,shared_book_invite_api;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA shared_book FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION shared_book.issue_invite(uuid,bytea,uuid,uuid,bytea,bytea,text,bigint,bytea),
 shared_book.claim_invite(uuid,bytea,bytea) FROM shared_book_invite_api,shared_book_secure_api;
GRANT EXECUTE ON FUNCTION shared_book.issue_confirmed_invite(uuid,bytea,uuid,uuid,bytea,bytea,text,bigint,bytea,bytea,bytea),
 shared_book.fetch_confirmed_invite(uuid,bytea,bytea),
 shared_book.confirm_invite(uuid,bytea,bytea,bytea) TO shared_book_invite_api;
COMMIT;
