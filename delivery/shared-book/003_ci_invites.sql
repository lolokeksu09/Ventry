-- E-07 M-03c-b: CI-only invitation relay. Never stores raw book keys.
BEGIN;
DO $$ BEGIN
 IF current_database()<>'shared_book_ci' THEN RAISE EXCEPTION 'CI database required'; END IF;
END $$;
CREATE ROLE shared_book_invite_api NOLOGIN;
CREATE TABLE shared_book.invites (
 book_id uuid NOT NULL REFERENCES shared_book.books(id),
 transfer_id uuid NOT NULL,
 device_id uuid NOT NULL,
 invite_digest bytea NOT NULL UNIQUE CHECK(octet_length(invite_digest)=32),
 device_digest bytea NOT NULL CHECK(octet_length(device_digest)=32),
 role text NOT NULL CHECK(role IN ('reader','editor')),
 key_epoch bigint NOT NULL CHECK(key_epoch>0),
 packet bytea NOT NULL CHECK(octet_length(packet) BETWEEN 527 AND 606),
 expires_at timestamptz NOT NULL,
 consumed boolean NOT NULL DEFAULT false,
 canceled boolean NOT NULL DEFAULT false,
 PRIMARY KEY(book_id,transfer_id)
);

-- Caller must independently authenticate the recipient public key and device digest.
-- Header checks are structural only: recipients authenticate the signature before opening.
CREATE FUNCTION shared_book.issue_invite(p_book uuid,p_owner bytea,p_transfer uuid,p_device uuid,
 p_invite bytea,p_credential bytea,p_role text,p_epoch bigint,p_packet bytea)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; actor uuid; prior shared_book.invites%ROWTYPE;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND THEN RETURN 'denied'; END IF;
 actor:=shared_book.device_actor(p_book,p_owner);
 IF actor IS DISTINCT FROM b.owner_id THEN RETURN 'denied'; END IF;
 IF p_transfer IS NULL OR p_transfer='00000000-0000-0000-0000-000000000000'
 OR p_device IS NULL OR p_device=b.owner_id OR p_device='00000000-0000-0000-0000-000000000000'
 OR p_invite IS NULL OR octet_length(p_invite)<>32 OR p_credential IS NULL OR octet_length(p_credential)<>32
 OR p_invite=p_credential OR p_invite=p_owner OR p_credential=p_owner
 OR p_role IS NULL OR p_role NOT IN ('reader','editor') OR p_epoch IS DISTINCT FROM b.key_epoch
 OR p_packet IS NULL OR octet_length(p_packet) NOT BETWEEN 527 AND 606
 OR substring(p_packet FROM 1 FOR 4)<>decode('564b5431','hex')
 OR substring(p_packet FROM 5 FOR 16)<>uuid_send(p_book)
 OR substring(p_packet FROM 21 FOR 16)<>uuid_send(actor)
 OR substring(p_packet FROM 37 FOR 16)<>uuid_send(p_device)
 OR substring(p_packet FROM 53 FOR 8)<>int8send(p_epoch)
 OR substring(p_packet FROM 61 FOR 16)<>uuid_send(p_transfer)
 OR get_byte(p_packet,524)*256+get_byte(p_packet,525)<>octet_length(p_packet)-526
 THEN RETURN 'invalid'; END IF;
 SELECT * INTO prior FROM shared_book.invites WHERE book_id=p_book AND transfer_id=p_transfer;
 IF FOUND THEN
   IF prior.device_id=p_device AND prior.invite_digest=p_invite AND prior.device_digest=p_credential
   AND prior.role=p_role AND prior.key_epoch=p_epoch AND prior.packet=p_packet AND NOT prior.canceled
   AND prior.expires_at>clock_timestamp() THEN RETURN 'ok'; END IF;
   RETURN 'invite_conflict';
 END IF;
 IF EXISTS(SELECT 1 FROM shared_book.devices d WHERE d.book_id=p_book AND d.device_id=p_device)
 OR EXISTS(SELECT 1 FROM shared_book.devices d WHERE d.credential_digest=p_credential)
 THEN RETURN 'device_conflict'; END IF;
 IF (SELECT count(*) FROM shared_book.invites WHERE book_id=p_book)>=256 THEN RETURN 'capacity'; END IF;
 BEGIN
   INSERT INTO shared_book.invites(book_id,transfer_id,device_id,invite_digest,device_digest,role,key_epoch,packet,expires_at)
   VALUES(p_book,p_transfer,p_device,p_invite,p_credential,p_role,p_epoch,p_packet,clock_timestamp()+interval '15 minutes');
 EXCEPTION WHEN unique_violation THEN RETURN 'invite_conflict';
 END;
 RETURN 'ok';
END $$;

CREATE FUNCTION shared_book.claim_invite(p_book uuid,p_invite bytea,p_credential bytea)
RETURNS TABLE(status text,epoch bigint,transfer uuid,packet bytea)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; i shared_book.invites%ROWTYPE; result text;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND THEN RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::uuid,NULL::bytea; RETURN; END IF;
 SELECT * INTO i FROM shared_book.invites WHERE book_id=p_book AND invite_digest=p_invite AND device_digest=p_credential;
 IF NOT FOUND OR i.canceled OR i.expires_at<=clock_timestamp() OR i.key_epoch<>b.key_epoch THEN
   RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::uuid,NULL::bytea; RETURN;
 END IF;
 IF i.consumed THEN
   -- Same authorized recipient may retrieve identical ciphertext until expiry, not enroll twice.
   IF shared_book.device_actor(p_book,p_credential) IS DISTINCT FROM i.device_id OR NOT EXISTS
      (SELECT 1 FROM shared_book.members m WHERE m.book_id=p_book AND m.actor_id=i.device_id)
   THEN RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::uuid,NULL::bytea; RETURN; END IF;
 ELSE
   IF (SELECT count(*) FROM shared_book.devices WHERE book_id=p_book)>=64 THEN
     RETURN QUERY SELECT 'capacity'::text,NULL::bigint,NULL::uuid,NULL::bytea; RETURN;
   END IF;
   BEGIN
     INSERT INTO shared_book.devices(book_id,device_id,credential_digest) VALUES(p_book,i.device_id,p_credential);
     INSERT INTO shared_book.members(book_id,actor_id,role) VALUES(p_book,i.device_id,i.role);
     UPDATE shared_book.invites SET consumed=true WHERE book_id=p_book AND transfer_id=i.transfer_id;
   EXCEPTION WHEN unique_violation THEN
     RETURN QUERY SELECT 'device_conflict'::text,NULL::bigint,NULL::uuid,NULL::bytea; RETURN;
   END;
 END IF;
 RETURN QUERY SELECT 'ok'::text,i.key_epoch,i.transfer_id,i.packet;
END $$;

CREATE FUNCTION shared_book.cancel_invite(p_book uuid,p_owner bytea,p_transfer uuid)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; i shared_book.invites%ROWTYPE;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND OR shared_book.device_actor(p_book,p_owner) IS DISTINCT FROM b.owner_id THEN RETURN 'denied'; END IF;
 SELECT * INTO i FROM shared_book.invites WHERE book_id=p_book AND transfer_id=p_transfer;
 IF NOT FOUND THEN RETURN 'denied'; END IF;
 IF i.consumed THEN RETURN 'already_enrolled'; END IF;
 UPDATE shared_book.invites SET canceled=true WHERE book_id=p_book AND transfer_id=p_transfer;
 RETURN 'ok';
END $$;

REVOKE ALL ON shared_book.invites FROM PUBLIC,shared_book_api,shared_book_secure_api,shared_book_invite_api;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA shared_book FROM PUBLIC;
-- Previous synthetic direct enrollment is no longer available to the secure runtime.
REVOKE EXECUTE ON FUNCTION shared_book.enroll_device(uuid,bytea,uuid,bytea,text) FROM shared_book_secure_api;
GRANT USAGE ON SCHEMA shared_book TO shared_book_invite_api;
GRANT EXECUTE ON FUNCTION shared_book.issue_invite(uuid,bytea,uuid,uuid,bytea,bytea,text,bigint,bytea) TO shared_book_invite_api;
GRANT EXECUTE ON FUNCTION shared_book.claim_invite(uuid,bytea,bytea) TO shared_book_invite_api;
GRANT EXECUTE ON FUNCTION shared_book.cancel_invite(uuid,bytea,uuid) TO shared_book_invite_api;
COMMIT;
