-- Existing synthetic HTTPS fixture. Roll back all test mutations.
BEGIN;
DO $$
DECLARE book constant uuid:='00000000-0000-0000-0000-000000000050';
 sub constant uuid:='00000000-0000-0000-0000-000000000150';
 install constant uuid:='00000000-0000-0000-0000-000000000151';
 other constant uuid:='00000000-0000-0000-0000-000000000152';
 token bytea; employee constant uuid:='00000000-0000-0000-0000-000000000153';
 employee_token bytea:=sha256('synthetic employee'::bytea);
BEGIN
 SELECT credential_digest INTO STRICT token FROM shared_book.devices WHERE book_id=book;
 IF (SELECT status FROM shared_book.team_self(book,token)) IS DISTINCT FROM 'ok' THEN RAISE EXCEPTION 'active owner denied'; END IF;
 IF (SELECT status FROM shared_book.team_self(book,sha256('wrong'::bytea))) IS DISTINCT FROM 'denied' THEN RAISE EXCEPTION 'invalid credential accepted'; END IF;
 INSERT INTO shared_book.devices(book_id,device_id,credential_digest) VALUES(book,employee,employee_token);
 INSERT INTO shared_book.members(book_id,actor_id,role) VALUES(book,employee,'reader');
 IF (SELECT status FROM shared_book.team_self(book,employee_token)) IS DISTINCT FROM 'ok' THEN RAISE EXCEPTION 'active employee denied'; END IF;
 DELETE FROM shared_book.book_license WHERE book_id=book;
 IF (SELECT status FROM shared_book.team_self(book,token)) IS DISTINCT FROM 'denied' THEN RAISE EXCEPTION 'unbound book accepted'; END IF;
 IF NOT shared_book.bind_activated_book(book,token,sub,install,sha256('synthetic refresh'::bytea)) THEN RAISE EXCEPTION 'restore fixture binding failed'; END IF;
 UPDATE delivery.subscription SET valid_until=clock_timestamp()-interval '1 second' WHERE id=sub;
 IF (SELECT status FROM shared_book.secure_read(book,token)) IS DISTINCT FROM 'denied' OR
    (SELECT status FROM shared_book.team_roster(book,token)) IS DISTINCT FROM 'denied' OR
    (SELECT status FROM shared_book.team_self(book,employee_token)) IS DISTINCT FROM 'denied' OR
    (SELECT status FROM shared_book.team_self(book,token)) IS DISTINCT FROM 'denied' THEN
   RAISE EXCEPTION 'expired subscription accepted'; END IF;
 PERFORM delivery.grant_period(sub,gen_random_uuid(),'month',29900);
 IF (SELECT status FROM shared_book.team_self(book,token)) IS DISTINCT FROM 'ok' THEN RAISE EXCEPTION 'renewal did not restore authority'; END IF;
 PERFORM delivery.set_installation(sub,gen_random_uuid(),install,other);
 IF (SELECT status FROM shared_book.team_self(book,token)) IS DISTINCT FROM 'denied' THEN RAISE EXCEPTION 'transferred installation accepted'; END IF;
 PERFORM delivery.set_installation(sub,gen_random_uuid(),other,install);
 IF (SELECT status FROM shared_book.team_self(book,token)) IS DISTINCT FROM 'denied' THEN RAISE EXCEPTION 'installation ABA accepted'; END IF;
END $$;
SET LOCAL ROLE shared_book_secure_api;
DO $$ BEGIN
 IF has_table_privilege(current_user,'shared_book.book_license','INSERT,UPDATE,DELETE') OR
    has_schema_privilege(current_user,'delivery','USAGE') OR
    has_table_privilege(current_user,(SELECT c.oid FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='delivery' AND c.relname='subscription'),'SELECT,UPDATE') OR
    has_function_privilege(current_user,'shared_book.active_book_license(uuid)','EXECUTE') OR
    has_function_privilege(current_user,'shared_book.device_actor(uuid,bytea)','EXECUTE') THEN
   RAISE EXCEPTION 'license authority bypass'; END IF;
END $$;
RESET ROLE;
SET LOCAL ROLE shared_book_invite_api;
DO $$ BEGIN
 IF has_table_privilege(current_user,'shared_book.book_license','INSERT,UPDATE,DELETE') OR
    has_function_privilege(current_user,'shared_book.active_book_license(uuid)','EXECUTE') THEN
   RAISE EXCEPTION 'invite license bypass'; END IF;
END $$;
RESET ROLE;
ROLLBACK;
