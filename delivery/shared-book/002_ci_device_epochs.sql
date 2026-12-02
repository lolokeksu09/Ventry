-- E-07 M-03b-b. Synthetic CI only; no production migration or key provisioning.
BEGIN;
DO $$ BEGIN
 IF current_database() <> 'shared_book_ci' THEN RAISE EXCEPTION 'CI database required'; END IF;
END $$;
CREATE ROLE shared_book_secure_api NOLOGIN;
CREATE TABLE shared_book.devices (
 book_id uuid NOT NULL REFERENCES shared_book.books(id),
 device_id uuid NOT NULL CHECK (device_id <> '00000000-0000-0000-0000-000000000000'),
 credential_digest bytea NOT NULL UNIQUE CHECK (octet_length(credential_digest)=32),
 revoked boolean NOT NULL DEFAULT false,
 PRIMARY KEY(book_id,device_id)
);
ALTER TABLE shared_book.receipts ADD COLUMN key_epoch bigint NOT NULL DEFAULT 0 CHECK (key_epoch>=0),
 ADD COLUMN rotation boolean NOT NULL DEFAULT false,
 ADD COLUMN revoked_device uuid;

-- Internal helper; not callable by either runtime role.
CREATE FUNCTION shared_book.device_actor(p_book uuid,p_digest bytea)
RETURNS uuid LANGUAGE sql STABLE SET search_path=pg_catalog AS $$
 SELECT device_id FROM shared_book.devices
 WHERE book_id=p_book AND credential_digest=p_digest AND NOT revoked
$$;
CREATE FUNCTION shared_book.enroll_device(p_book uuid,p_owner_digest bytea,p_device uuid,p_digest bytea,p_role text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; actor uuid;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND THEN RETURN 'denied'; END IF;
 actor:=shared_book.device_actor(p_book,p_owner_digest);
 IF actor IS DISTINCT FROM b.owner_id THEN RETURN 'denied'; END IF;
 IF p_device IS NULL OR p_device=b.owner_id OR p_device='00000000-0000-0000-0000-000000000000'
 OR p_digest IS NULL OR octet_length(p_digest)<>32 OR p_role IS NULL OR p_role NOT IN ('reader','editor') THEN
   RETURN 'invalid';
 END IF;
 IF (SELECT count(*) FROM shared_book.devices WHERE book_id=p_book)>=64 THEN RETURN 'capacity'; END IF;
 BEGIN
   INSERT INTO shared_book.devices(book_id,device_id,credential_digest) VALUES(p_book,p_device,p_digest);
   INSERT INTO shared_book.members(book_id,actor_id,role) VALUES(p_book,p_device,p_role);
 EXCEPTION WHEN unique_violation THEN RETURN 'device_conflict';
 END;
 RETURN 'ok';
END $$;
CREATE FUNCTION shared_book.secure_read(p_book uuid,p_credential bytea)
RETURNS TABLE(status text,revision bigint,epoch bigint,payload bytea)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; actor uuid;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND THEN RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN; END IF;
 actor:=shared_book.device_actor(p_book,p_credential);
 IF actor IS NULL OR (actor<>b.owner_id AND NOT EXISTS
 (SELECT 1 FROM shared_book.members m WHERE m.book_id=p_book AND m.actor_id=actor)) THEN
   RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
 END IF;
 RETURN QUERY SELECT 'ok'::text,b.revision,b.key_epoch,b.payload;
END $$;
CREATE FUNCTION shared_book.secure_commit(p_book uuid,p_credential bytea,p_operation uuid,p_base bigint,
 p_epoch bigint,p_payload bytea,p_rotate boolean,p_revoke uuid)
RETURNS TABLE(status text,revision bigint,epoch bigint,digest bytea)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; r shared_book.receipts%ROWTYPE; actor uuid; h bytea; next_rev bigint;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND THEN RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN; END IF;
 actor:=shared_book.device_actor(p_book,p_credential);
 IF actor IS NULL OR (actor<>b.owner_id AND NOT EXISTS
 (SELECT 1 FROM shared_book.members m WHERE m.book_id=p_book AND m.actor_id=actor AND m.role='editor'))
 OR (p_rotate IS TRUE AND actor<>b.owner_id) THEN
   RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
 END IF;
 IF p_operation IS NULL OR p_operation='00000000-0000-0000-0000-000000000000' OR p_base IS NULL OR p_base<0
 OR p_epoch IS NULL OR p_epoch<=0 OR p_rotate IS NULL OR (NOT p_rotate AND p_revoke IS NOT NULL)
 OR p_payload IS NULL OR octet_length(p_payload) NOT BETWEEN 81 AND 16777216
 OR substring(p_payload FROM 1 FOR 4)<>decode('56534231','hex')
 OR substring(p_payload FROM 5 FOR 16)<>uuid_send(p_book)
 OR substring(p_payload FROM 21 FOR 8)<>int8send(p_epoch)
 OR substring(p_payload FROM 29 FOR 16)<>uuid_send(p_operation)
 OR substring(p_payload FROM 45 FOR 8)<>int8send(p_base) THEN
   RETURN QUERY SELECT 'invalid'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
 END IF;
 h:=sha256(p_payload);
 SELECT * INTO r FROM shared_book.receipts WHERE book_id=p_book AND operation_id=p_operation;
 IF FOUND THEN
   IF r.actor_id<>actor OR r.base_revision<>p_base OR r.digest<>h OR r.key_epoch<>p_epoch
   OR r.rotation<>p_rotate OR r.revoked_device IS DISTINCT FROM p_revoke THEN
     RETURN QUERY SELECT 'operation_mismatch'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
   END IF;
   -- Retry returns only the original receipt, never a previous ciphertext.
   RETURN QUERY SELECT 'ok'::text,r.accepted_revision,r.key_epoch,r.digest; RETURN;
 END IF;
 IF p_base<>b.revision THEN
   RETURN QUERY SELECT 'stale_revision'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
 END IF;
 IF (NOT p_rotate AND p_epoch<>b.key_epoch) OR (p_rotate AND
 (b.key_epoch>=100001 OR p_epoch<>b.key_epoch+1)) THEN
   RETURN QUERY SELECT 'epoch_conflict'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
 END IF;
 IF p_revoke IS NOT NULL AND (p_revoke=b.owner_id OR NOT EXISTS
 (SELECT 1 FROM shared_book.devices d WHERE d.book_id=p_book AND d.device_id=p_revoke AND NOT d.revoked)) THEN
   RETURN QUERY SELECT 'invalid'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
 END IF;
 IF b.revision>=100000 THEN RETURN QUERY SELECT 'capacity'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN; END IF;
 next_rev:=b.revision+1;
 INSERT INTO shared_book.receipts(book_id,operation_id,actor_id,base_revision,accepted_revision,digest,key_epoch,rotation,revoked_device)
 VALUES(p_book,p_operation,actor,p_base,next_rev,h,p_epoch,p_rotate,p_revoke);
 UPDATE shared_book.books SET revision=next_rev,key_epoch=p_epoch,payload=p_payload WHERE id=p_book;
 IF p_revoke IS NOT NULL THEN
   UPDATE shared_book.devices SET revoked=true WHERE book_id=p_book AND device_id=p_revoke;
   DELETE FROM shared_book.members WHERE book_id=p_book AND actor_id=p_revoke;
 END IF;
 RETURN QUERY SELECT 'ok'::text,next_rev,p_epoch,h;
END $$;
REVOKE ALL ON shared_book.devices FROM PUBLIC,shared_book_api,shared_book_secure_api;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA shared_book FROM PUBLIC;
GRANT USAGE ON SCHEMA shared_book TO shared_book_secure_api;
GRANT EXECUTE ON FUNCTION shared_book.enroll_device(uuid,bytea,uuid,bytea,text) TO shared_book_secure_api;
GRANT EXECUTE ON FUNCTION shared_book.secure_read(uuid,bytea) TO shared_book_secure_api;
GRANT EXECUTE ON FUNCTION shared_book.secure_commit(uuid,bytea,uuid,bigint,bigint,bytea,boolean,uuid) TO shared_book_secure_api;
COMMIT;
