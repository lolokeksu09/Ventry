-- Synthetic VKT1 framing only; real signature/decryption is a client responsibility.
SET ROLE shared_book_invite_api;
DO $$
DECLARE
 book constant uuid:='00000000-0000-0000-0000-000000000020';
 owner constant uuid:='00000000-0000-0000-0000-000000000021';
 device constant uuid:='00000000-0000-0000-0000-000000000040';
 transfer_id constant uuid:='00000000-0000-0000-0000-000000000041';
 second_device constant uuid:='00000000-0000-0000-0000-000000000042';
 second_transfer constant uuid:='00000000-0000-0000-0000-000000000043';
 third_device constant uuid:='00000000-0000-0000-0000-000000000044';
 third_transfer constant uuid:='00000000-0000-0000-0000-000000000045';
 owner_digest constant bytea:=sha256('owner-ci'::bytea);
 invite constant bytea:=sha256('invite-ci'::bytea);
 credential constant bytea:=sha256('invite-device-ci'::bytea);
 wrong constant bytea:=sha256('other-ci'::bytea);
 p bytea; p2 bytea; p3 bytea; r record;
BEGIN
 BEGIN PERFORM 1 FROM shared_book.invites; RAISE EXCEPTION 'direct table access'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 p:=decode('564b5431','hex')||uuid_send(book)||uuid_send(owner)||uuid_send(device)||int8send(2)||uuid_send(transfer_id)
 ||decode(repeat('01',448)||'0001'||'01','hex');
 IF shared_book.issue_invite(book,wrong,transfer_id,device,invite,credential,'editor',2,p)<>'denied' THEN RAISE EXCEPTION 'foreign issue'; END IF;
 IF shared_book.issue_invite(book,owner_digest,transfer_id,device,invite,credential,'editor',1,p)<>'invalid' THEN RAISE EXCEPTION 'old epoch'; END IF;
 IF shared_book.issue_invite(book,owner_digest,transfer_id,second_device,invite,credential,'editor',2,p)<>'invalid' THEN RAISE EXCEPTION 'recipient mismatch'; END IF;
 IF shared_book.issue_invite(book,owner_digest,transfer_id,device,invite,credential,'editor',2,p)<>'ok' THEN RAISE EXCEPTION 'issue'; END IF;
 IF shared_book.issue_invite(book,owner_digest,transfer_id,device,invite,credential,'editor',2,p)<>'ok' THEN RAISE EXCEPTION 'issue replay'; END IF;
 IF shared_book.issue_invite(book,owner_digest,transfer_id,device,invite,credential,'reader',2,p)<>'invite_conflict' THEN RAISE EXCEPTION 'role substitution'; END IF;
 IF (SELECT status FROM shared_book.claim_invite(book,invite,wrong))<>'denied' THEN RAISE EXCEPTION 'stolen invite'; END IF;
 IF (SELECT status FROM shared_book.claim_invite('00000000-0000-0000-0000-000000000030',invite,credential))<>'denied' THEN RAISE EXCEPTION 'cross tenant'; END IF;
 SELECT * INTO r FROM shared_book.claim_invite(book,invite,credential);
 IF r.status<>'ok' OR r.epoch<>2 OR r.transfer<>transfer_id OR r.packet<>p THEN RAISE EXCEPTION 'claim'; END IF;
 SELECT * INTO r FROM shared_book.claim_invite(book,invite,credential);
 IF r.status<>'ok' OR r.packet<>p THEN RAISE EXCEPTION 'lost reply'; END IF;
 IF shared_book.cancel_invite(book,owner_digest,transfer_id)<>'already_enrolled' THEN RAISE EXCEPTION 'consumed cancel'; END IF;
 p2:=decode('564b5431','hex')||uuid_send(book)||uuid_send(owner)||uuid_send(second_device)||int8send(2)||uuid_send(second_transfer)
 ||decode(repeat('02',448)||'0001'||'01','hex');
 IF shared_book.issue_invite(book,owner_digest,second_transfer,second_device,sha256('invite-cancel'::bytea),sha256('device-cancel'::bytea),'reader',2,p2)<>'ok' THEN RAISE EXCEPTION 'second invite'; END IF;
 IF shared_book.cancel_invite(book,owner_digest,second_transfer)<>'ok' THEN RAISE EXCEPTION 'cancel'; END IF;
 IF (SELECT status FROM shared_book.claim_invite(book,sha256('invite-cancel'::bytea),sha256('device-cancel'::bytea)))<>'denied' THEN RAISE EXCEPTION 'canceled invite'; END IF;
 p3:=decode('564b5431','hex')||uuid_send(book)||uuid_send(owner)||uuid_send(third_device)||int8send(2)||uuid_send(third_transfer)
 ||decode(repeat('03',448)||'0001'||'01','hex');
 IF shared_book.issue_invite(book,owner_digest,third_transfer,third_device,sha256('invite-expire'::bytea),sha256('device-expire'::bytea),'reader',2,p3)<>'ok' THEN RAISE EXCEPTION 'third invite'; END IF;
END $$;
RESET ROLE;
-- Fixture simulates elapsed time without slowing CI or exposing a clock override.
UPDATE shared_book.invites SET expires_at=clock_timestamp()-interval '1 second'
 WHERE transfer_id='00000000-0000-0000-0000-000000000045';
SET ROLE shared_book_invite_api;
DO $$ BEGIN
 IF (SELECT status FROM shared_book.claim_invite('00000000-0000-0000-0000-000000000020',sha256('invite-expire'::bytea),sha256('device-expire'::bytea)))<>'denied'
 THEN RAISE EXCEPTION 'expired invite'; END IF;
END $$;
RESET ROLE;
SET ROLE shared_book_secure_api;
DO $$ BEGIN
 IF (SELECT status FROM shared_book.secure_read('00000000-0000-0000-0000-000000000020',sha256('invite-device-ci'::bytea)))<>'ok'
 THEN RAISE EXCEPTION 'enrolled member cannot read'; END IF;
 BEGIN PERFORM shared_book.enroll_device('00000000-0000-0000-0000-000000000020',sha256('owner-ci'::bytea),'00000000-0000-0000-0000-000000000044',sha256('bypass'::bytea),'editor');
 RAISE EXCEPTION 'direct enrollment bypass'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $$;
RESET ROLE;
