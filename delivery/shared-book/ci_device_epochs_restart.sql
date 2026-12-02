SET ROLE shared_book_secure_api;
DO $$
DECLARE r record;
BEGIN
 SELECT * INTO r FROM shared_book.secure_read('00000000-0000-0000-0000-000000000020',sha256('owner-ci'::bytea));
 IF r.status<>'ok' OR r.revision<>2 OR r.epoch<>2 OR r.payload IS NULL THEN RAISE EXCEPTION 'rotation not durable'; END IF;
 IF (SELECT status FROM shared_book.secure_read('00000000-0000-0000-0000-000000000020',sha256('member-ci'::bytea)))<>'denied' THEN RAISE EXCEPTION 'revocation not durable'; END IF;
END $$;
RESET ROLE;
