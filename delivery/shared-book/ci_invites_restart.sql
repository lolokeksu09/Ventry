SET ROLE shared_book_invite_api;
DO $$
DECLARE r record;
BEGIN
 SELECT * INTO r FROM shared_book.claim_invite('00000000-0000-0000-0000-000000000020',sha256('invite-ci'::bytea),sha256('invite-device-ci'::bytea));
 IF r.status<>'ok' OR r.epoch<>2 OR r.transfer<>'00000000-0000-0000-0000-000000000041' OR octet_length(r.packet)<>527 THEN RAISE EXCEPTION 'claim not durable'; END IF;
END $$;
RESET ROLE;
SET ROLE shared_book_secure_api;
DO $$
DECLARE b constant uuid:='00000000-0000-0000-0000-000000000020';
 op constant uuid:='00000000-0000-0000-0000-000000000046';
 p bytea; r record;
BEGIN
 p:=decode('56534231','hex')||uuid_send(b)||int8send(3)||uuid_send(op)||int8send(2)||decode(repeat('03',29),'hex');
 SELECT * INTO r FROM shared_book.secure_commit(b,sha256('owner-ci'::bytea),op,2,3,p,true,'00000000-0000-0000-0000-000000000040');
 IF r.status<>'ok' OR r.epoch<>3 THEN RAISE EXCEPTION 'rotation'; END IF;
END $$;
RESET ROLE;
SET ROLE shared_book_invite_api;
DO $$ BEGIN
 IF (SELECT status FROM shared_book.claim_invite('00000000-0000-0000-0000-000000000020',sha256('invite-ci'::bytea),sha256('invite-device-ci'::bytea)))<>'denied'
 THEN RAISE EXCEPTION 'old epoch invite replay'; END IF;
END $$;
RESET ROLE;
