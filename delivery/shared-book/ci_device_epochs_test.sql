-- psql ON_ERROR_STOP=1. Only synthetic digests and structural mock VSB1 payloads.
DO $$ BEGIN
 IF current_database()<>'shared_book_ci' THEN RAISE EXCEPTION 'CI only'; END IF;
END $$;
INSERT INTO shared_book.books(id,owner_id,key_epoch) VALUES
 ('00000000-0000-0000-0000-000000000020','00000000-0000-0000-0000-000000000021',1),
 ('00000000-0000-0000-0000-000000000030','00000000-0000-0000-0000-000000000031',1);
INSERT INTO shared_book.devices(book_id,device_id,credential_digest) VALUES
 ('00000000-0000-0000-0000-000000000020','00000000-0000-0000-0000-000000000021',sha256('owner-ci'::bytea)),
 ('00000000-0000-0000-0000-000000000030','00000000-0000-0000-0000-000000000031',sha256('other-ci'::bytea));
SET ROLE shared_book_api;
DO $$ BEGIN
 IF (SELECT status FROM shared_book.read_snapshot('00000000-0000-0000-0000-000000000020','00000000-0000-0000-0000-000000000021'))<>'denied'
 THEN RAISE EXCEPTION 'legacy bypass'; END IF;
END $$;
RESET ROLE;
SET ROLE shared_book_secure_api;
DO $$
DECLARE
 book constant uuid:='00000000-0000-0000-0000-000000000020';
 other constant uuid:='00000000-0000-0000-0000-000000000030';
 member constant uuid:='00000000-0000-0000-0000-000000000022';
 op1 constant uuid:='00000000-0000-0000-0000-000000000023';
 op2 constant uuid:='00000000-0000-0000-0000-000000000024';
 op3 constant uuid:='00000000-0000-0000-0000-000000000025';
 owner_token constant bytea:=sha256('owner-ci'::bytea);
 member_token constant bytea:=sha256('member-ci'::bytea);
 wrong constant bytea:=sha256('other-ci'::bytea);
 a bytea; b bytea; stale bytea; r record;
BEGIN
 BEGIN PERFORM 1 FROM shared_book.devices; RAISE EXCEPTION 'direct table access'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN PERFORM shared_book.device_actor(book,owner_token); RAISE EXCEPTION 'private helper access'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN PERFORM shared_book.read_snapshot(book,member); RAISE EXCEPTION 'legacy API access'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 IF shared_book.enroll_device(book,wrong,member,member_token,'editor')<>'denied' THEN RAISE EXCEPTION 'foreign enroll'; END IF;
 IF shared_book.enroll_device(book,owner_token,member,member_token,'editor')<>'ok' THEN RAISE EXCEPTION 'enroll'; END IF;
 IF shared_book.enroll_device(book,owner_token,member,wrong,'reader')<>'device_conflict' THEN RAISE EXCEPTION 'device replacement'; END IF;
 IF (SELECT status FROM shared_book.secure_read(other,member_token))<>'denied' THEN RAISE EXCEPTION 'tenant bypass'; END IF;
 -- Fake tag/body by design: the server cannot verify GCM without the key.
 a:=decode('56534231','hex')||uuid_send(book)||int8send(1)||uuid_send(op1)||int8send(0)||decode(repeat('01',29),'hex');
 b:=decode('56534231','hex')||uuid_send(book)||int8send(2)||uuid_send(op2)||int8send(1)||decode(repeat('02',29),'hex');
 stale:=decode('56534231','hex')||uuid_send(book)||int8send(1)||uuid_send(op3)||int8send(2)||decode(repeat('03',29),'hex');
 SELECT * INTO r FROM shared_book.secure_commit(book,member_token,op1,0,1,a,false,NULL);
 IF r.status<>'ok' OR r.revision<>1 THEN RAISE EXCEPTION 'first write'; END IF;
 IF (SELECT status FROM shared_book.secure_commit(book,member_token,op2,1,2,b,true,member))<>'denied' THEN RAISE EXCEPTION 'editor rotation'; END IF;
 IF (SELECT status FROM shared_book.secure_commit(book,owner_token,op2,1,1,b,false,NULL))<>'invalid' THEN RAISE EXCEPTION 'header mismatch'; END IF;
 SELECT * INTO r FROM shared_book.secure_commit(book,owner_token,op2,1,2,b,true,member);
 IF r.status<>'ok' OR r.revision<>2 OR r.epoch<>2 THEN RAISE EXCEPTION 'rotation'; END IF;
 IF (SELECT status FROM shared_book.secure_read(book,member_token))<>'denied' THEN RAISE EXCEPTION 'revoked read'; END IF;
 IF (SELECT status FROM shared_book.secure_commit(book,member_token,op1,0,1,a,false,NULL))<>'denied' THEN RAISE EXCEPTION 'revoked retry'; END IF;
 IF (SELECT status FROM shared_book.secure_commit(book,owner_token,op3,2,1,stale,false,NULL))<>'epoch_conflict' THEN RAISE EXCEPTION 'old epoch accepted'; END IF;
 SELECT * INTO r FROM shared_book.secure_commit(book,owner_token,op2,1,2,b,true,member);
 IF r.status<>'ok' OR r.revision<>2 OR r.digest<>sha256(b) THEN RAISE EXCEPTION 'rotation retry'; END IF;
 SELECT * INTO r FROM shared_book.secure_read(book,owner_token);
 IF r.status<>'ok' OR r.revision<>2 OR r.epoch<>2 OR r.payload<>b THEN RAISE EXCEPTION 'state changed'; END IF;
END $$;
RESET ROLE;
