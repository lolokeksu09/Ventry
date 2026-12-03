-- Verify actual activation replacement at the same installation, distinct
-- from transfer/ABA tests in ci_license_authority_test.sql.
BEGIN;
DO $$
DECLARE book constant uuid:='00000000-0000-0000-0000-000000000050';
 sub constant uuid:='00000000-0000-0000-0000-000000000150';
 install constant uuid:='00000000-0000-0000-0000-000000000151';
 employee constant uuid:='00000000-0000-0000-0000-000000000155';
 pending constant uuid:='00000000-0000-0000-0000-000000000156';
 transfer uuid:=gen_random_uuid(); replacement uuid:=gen_random_uuid();
 owner_digest bytea; employee_digest bytea:=sha256('session employee'::bytea);
 invite_digest bytea:=sha256('session invite'::bytea);
 pending_digest bytea:=sha256('session pending'::bytea);
 proof_digest bytea:=sha256('session proof'::bytea);
 old_refresh bytea:=sha256('synthetic refresh'::bytea);
 new_code bytea:=sha256('replacement activation'::bytea);
 new_refresh bytea:=sha256('replacement refresh'::bytea);
 claims jsonb; old_binding bigint;
BEGIN
 SELECT credential_digest INTO STRICT owner_digest FROM shared_book.devices WHERE book_id=book;
 SELECT binding_revision INTO STRICT old_binding FROM shared_book.book_license WHERE book_id=book;
 INSERT INTO shared_book.devices(book_id,device_id,credential_digest) VALUES(book,employee,employee_digest);
 INSERT INTO shared_book.members(book_id,actor_id,role) VALUES(book,employee,'reader');
 -- Synthetic pending offer, separate from the real VKT1 HTTPS acceptance.
 INSERT INTO shared_book.invites(book_id,transfer_id,device_id,invite_digest,device_digest,role,key_epoch,packet,expires_at)
 VALUES(book,transfer,pending,invite_digest,pending_digest,'reader',1,decode(repeat('00',527),'hex'),clock_timestamp()+interval '10 minutes');
 INSERT INTO shared_book.invite_proofs VALUES(book,transfer,proof_digest,decode(repeat('00',387),'hex'));
 IF (SELECT status FROM shared_book.fetch_confirmed_invite(book,invite_digest,pending_digest)) IS DISTINCT FROM 'ok' THEN RAISE EXCEPTION 'active pending offer denied'; END IF;
 PERFORM delivery.grant_period(sub,gen_random_uuid(),'month',29900);
 IF (SELECT status FROM shared_book.team_self(book,owner_digest)) IS DISTINCT FROM 'ok'
 OR (SELECT status FROM shared_book.team_self(book,employee_digest)) IS DISTINCT FROM 'ok' THEN RAISE EXCEPTION 'renewal invalidated current activation'; END IF;
 -- A new activation code alone does not revoke the current session.
 PERFORM delivery.api_issue_activation(sub,replacement,new_code,false);
 IF (SELECT status FROM shared_book.team_self(book,owner_digest)) IS DISTINCT FROM 'ok' THEN RAISE EXCEPTION 'unused activation revoked current session'; END IF;
 claims:=delivery.api_activate(new_code,install,new_refresh,'raschet');
 IF claims IS NULL OR (claims->>'may_create_debt') IS DISTINCT FROM 'true' THEN RAISE EXCEPTION 'replacement activation failed'; END IF;
 IF (SELECT binding_revision FROM delivery.activation_session WHERE subscription_id=sub) IS DISTINCT FROM old_binding THEN RAISE EXCEPTION 'test did not preserve installation generation'; END IF;
 IF delivery.api_refresh_entitlement(old_refresh,install,'raschet') IS NOT NULL THEN RAISE EXCEPTION 'old refresh accepted'; END IF;
 IF (SELECT status FROM shared_book.team_self(book,owner_digest)) IS DISTINCT FROM 'denied'
 OR (SELECT status FROM shared_book.secure_read(book,employee_digest)) IS DISTINCT FROM 'denied'
 OR (SELECT status FROM shared_book.fetch_confirmed_invite(book,invite_digest,pending_digest)) IS DISTINCT FROM 'denied'
 OR (SELECT status FROM shared_book.confirm_invite(book,invite_digest,pending_digest,proof_digest)) IS DISTINCT FROM 'denied'
 THEN RAISE EXCEPTION 'replaced activation retained book authority'; END IF;
 IF EXISTS(SELECT 1 FROM shared_book.devices WHERE book_id=book AND device_id=pending) THEN RAISE EXCEPTION 'denied confirm mutated membership'; END IF;
 IF shared_book.bind_activated_book(book,owner_digest,sub,install,new_refresh) THEN RAISE EXCEPTION 'silent rebind accepted'; END IF;
END $$;
SET LOCAL ROLE shared_book_secure_api;
DO $$ BEGIN
 IF has_function_privilege(current_user,'shared_book.bind_activated_book(uuid,bytea,uuid,uuid,bytea)','EXECUTE') THEN RAISE EXCEPTION 'runtime provisioning bypass'; END IF;
END $$;
RESET ROLE;
SET LOCAL ROLE shared_book_invite_api;
DO $$ BEGIN
 IF has_function_privilege(current_user,'shared_book.bind_activated_book(uuid,bytea,uuid,uuid,bytea)','EXECUTE') THEN RAISE EXCEPTION 'invite provisioning bypass'; END IF;
END $$;
RESET ROLE;
ROLLBACK;
