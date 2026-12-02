-- M-05d-a: atomic key redistribution with revocation. CI only.
BEGIN;
DO $$ BEGIN
 IF current_database()<>'shared_book_ci' THEN RAISE EXCEPTION 'CI database required'; END IF;
END $$;
ALTER TABLE shared_book.receipts ADD COLUMN rotation_manifest_digest bytea
 CHECK(rotation_manifest_digest IS NULL OR octet_length(rotation_manifest_digest)=32);
CREATE TABLE shared_book.rotation_packets (
 book_id uuid NOT NULL REFERENCES shared_book.books(id),
 device_id uuid NOT NULL,
 epoch bigint NOT NULL CHECK(epoch>0),
 operation_id uuid NOT NULL,
 packet bytea NOT NULL CHECK(octet_length(packet) BETWEEN 527 AND 606),
 PRIMARY KEY(book_id,device_id),
 FOREIGN KEY(book_id,device_id) REFERENCES shared_book.devices(book_id,device_id),
 FOREIGN KEY(book_id,operation_id) REFERENCES shared_book.receipts(book_id,operation_id)
);
-- Normal writes keep the old contract. Rotations MUST carry a manifest covering
-- exactly the current remaining non-owner members. No direct runtime bypass.
CREATE FUNCTION shared_book.commit_with_delivery(p_book uuid,p_credential bytea,p_operation uuid,
 p_base bigint,p_epoch bigint,p_payload bytea,p_rotate boolean,p_revoke uuid,p_packets jsonb)
RETURNS TABLE(status text,revision bigint,epoch bigint,digest bytea)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; prior shared_book.receipts%ROWTYPE;
 a uuid; item jsonb; device uuid; packet bytea; original bytea;
 seen uuid[]:=ARRAY[]::uuid[]; expected integer; manifest bytea; result record;
BEGIN
 IF p_rotate IS FALSE THEN
   IF p_packets IS DISTINCT FROM '[]'::jsonb OR p_revoke IS NOT NULL THEN
     RETURN QUERY SELECT 'invalid'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
   END IF;
   RETURN QUERY SELECT * FROM shared_book.secure_commit(p_book,p_credential,p_operation,p_base,p_epoch,p_payload,false,NULL::uuid);
   RETURN;
 END IF;
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND OR shared_book.device_actor(p_book,p_credential) IS DISTINCT FROM b.owner_id THEN
   RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
 END IF;
 a:=b.owner_id;
 IF p_rotate IS DISTINCT FROM true OR p_packets IS NULL OR jsonb_typeof(p_packets)<>'array'
 OR octet_length(p_packets::text)>100000 THEN
   RETURN QUERY SELECT 'invalid'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
 END IF;
 IF jsonb_array_length(p_packets)>63 THEN RETURN QUERY SELECT 'invalid'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN; END IF;
 manifest:=sha256(convert_to(p_packets::text,'UTF8'));
 -- Same exact manifest/operation/payload may replay even after another rotation,
 -- but never returns a key packet or alters the current roster.
 SELECT * INTO prior FROM shared_book.receipts WHERE book_id=p_book AND operation_id=p_operation;
 IF FOUND THEN
   IF prior.rotation_manifest_digest IS DISTINCT FROM manifest THEN
     RETURN QUERY SELECT 'operation_mismatch'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
   END IF;
   RETURN QUERY SELECT * FROM shared_book.secure_commit(p_book,p_credential,p_operation,p_base,p_epoch,p_payload,true,p_revoke);
   RETURN;
 END IF;
 IF p_base IS DISTINCT FROM b.revision THEN RETURN QUERY SELECT 'stale_revision'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN; END IF;
 IF p_epoch IS DISTINCT FROM b.key_epoch+1 THEN RETURN QUERY SELECT 'epoch_conflict'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN; END IF;
 SELECT count(*) INTO expected FROM shared_book.members m JOIN shared_book.devices d
 ON d.book_id=m.book_id AND d.device_id=m.actor_id
 WHERE m.book_id=p_book AND NOT d.revoked AND d.device_id IS DISTINCT FROM p_revoke;
 IF jsonb_array_length(p_packets)<>expected THEN
   RETURN QUERY SELECT 'roster_conflict'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
 END IF;
 FOR item IN SELECT value FROM jsonb_array_elements(p_packets) LOOP
   IF jsonb_typeof(item)<>'object' OR NOT (item ?& ARRAY['device_id','packet_hex'])
      OR (item - 'device_id' - 'packet_hex')<>'{}'::jsonb
      OR jsonb_typeof(item->'device_id')<>'string' OR jsonb_typeof(item->'packet_hex')<>'string'
      OR length(item->>'packet_hex') NOT BETWEEN 1054 AND 1212
      OR (item->>'packet_hex') !~ '^[0-9a-f]+$' THEN
     RETURN QUERY SELECT 'invalid'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
   END IF;
   BEGIN
     device:=(item->>'device_id')::uuid;
     packet:=decode(item->>'packet_hex','hex');
   EXCEPTION WHEN data_exception THEN
     RETURN QUERY SELECT 'invalid'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
   END;
   IF device::text<>item->>'device_id' OR device=ANY(seen) OR device=a OR device IS NOT DISTINCT FROM p_revoke
     OR NOT EXISTS(SELECT 1 FROM shared_book.members m JOIN shared_book.devices d
       ON d.book_id=m.book_id AND d.device_id=m.actor_id
       WHERE m.book_id=p_book AND m.actor_id=device AND NOT d.revoked) THEN
     RETURN QUERY SELECT 'roster_conflict'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
   END IF;
   -- Confirmed enrollment anchors the public-key fingerprints. Devices from
   -- legacy synthetic enrollment must be re-enrolled before redistribution.
   SELECT i.packet INTO original FROM shared_book.invites i JOIN shared_book.invite_proofs f
     ON f.book_id=i.book_id AND f.transfer_id=i.transfer_id
     WHERE i.book_id=p_book AND i.device_id=device AND i.consumed AND NOT i.canceled
     ORDER BY i.key_epoch DESC,i.transfer_id LIMIT 1;
   IF NOT FOUND THEN RETURN QUERY SELECT 'roster_conflict'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN; END IF;
   IF octet_length(packet) NOT BETWEEN 527 AND 606
     OR substring(packet FROM 1 FOR 4)<>decode('564b5431','hex')
     OR substring(packet FROM 5 FOR 16)<>uuid_send(p_book)
     OR substring(packet FROM 21 FOR 16)<>uuid_send(a)
     OR substring(packet FROM 37 FOR 16)<>uuid_send(device)
     OR substring(packet FROM 53 FOR 8)<>int8send(p_epoch)
     OR substring(packet FROM 61 FOR 16)<>uuid_send(p_operation)
     OR substring(packet FROM 77 FOR 64)<>substring(original FROM 77 FOR 64) THEN
     RETURN QUERY SELECT 'invalid'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
   END IF;
   IF get_byte(packet,524)*256+get_byte(packet,525)<>octet_length(packet)-526 THEN
     RETURN QUERY SELECT 'invalid'::text,NULL::bigint,NULL::bigint,NULL::bytea; RETURN;
   END IF;
   seen:=array_append(seen,device);
 END LOOP;
 SELECT * INTO result FROM shared_book.secure_commit(p_book,p_credential,p_operation,p_base,p_epoch,p_payload,true,p_revoke);
 IF result.status='ok' THEN
   UPDATE shared_book.receipts SET rotation_manifest_digest=manifest WHERE book_id=p_book AND operation_id=p_operation;
   DELETE FROM shared_book.rotation_packets WHERE book_id=p_book;
   FOR item IN SELECT value FROM jsonb_array_elements(p_packets) LOOP
     INSERT INTO shared_book.rotation_packets(book_id,device_id,epoch,operation_id,packet)
     VALUES(p_book,(item->>'device_id')::uuid,p_epoch,p_operation,decode(item->>'packet_hex','hex'));
   END LOOP;
 END IF;
 RETURN QUERY SELECT result.status,result.revision,result.epoch,result.digest;
END $$;

CREATE FUNCTION shared_book.current_rotation_packet(p_book uuid,p_credential bytea)
RETURNS TABLE(status text,epoch bigint,operation uuid,packet bytea)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; a uuid; p shared_book.rotation_packets%ROWTYPE;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF FOUND THEN
   a:=shared_book.device_actor(p_book,p_credential);
   IF a IS NOT NULL AND EXISTS(SELECT 1 FROM shared_book.members m WHERE m.book_id=p_book AND m.actor_id=a) THEN
     SELECT * INTO p FROM shared_book.rotation_packets v WHERE v.book_id=p_book AND v.device_id=a AND v.epoch=b.key_epoch;
     IF FOUND THEN RETURN QUERY SELECT 'ok'::text,p.epoch,p.operation_id,p.packet; RETURN; END IF;
   END IF;
 END IF;
 RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::uuid,NULL::bytea;
END $$;
REVOKE ALL ON shared_book.rotation_packets FROM PUBLIC,shared_book_api,shared_book_secure_api,shared_book_invite_api;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA shared_book FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION shared_book.secure_commit(uuid,bytea,uuid,bigint,bigint,bytea,boolean,uuid) FROM shared_book_secure_api,shared_book_invite_api;
GRANT EXECUTE ON FUNCTION shared_book.commit_with_delivery(uuid,bytea,uuid,bigint,bigint,bytea,boolean,uuid,jsonb),
 shared_book.current_rotation_packet(uuid,bytea) TO shared_book_secure_api;
COMMIT;
