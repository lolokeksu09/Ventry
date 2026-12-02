-- M-05a: owner-managed device roles and sanitized audit. CI ONLY.
BEGIN;
DO $$ BEGIN
 IF current_database()<>'shared_book_ci' THEN RAISE EXCEPTION 'CI database required'; END IF;
END $$;
CREATE TABLE shared_book.team_changes (
 book_id uuid NOT NULL REFERENCES shared_book.books(id),
 operation_id uuid NOT NULL,
 actor_id uuid NOT NULL,
 device_id uuid NOT NULL,
 before_role text NOT NULL CHECK(before_role IN ('reader','editor')),
 after_role text NOT NULL CHECK(after_role IN ('reader','editor')),
 changed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(book_id,operation_id)
);
-- No credential digests, packets, keys, book payload or customer data in responses.
CREATE FUNCTION shared_book.team_self(p_book uuid,p_credential bytea)
RETURNS TABLE(status text,device uuid,role text,revision bigint,epoch bigint)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; a uuid; r text;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF FOUND THEN
   a:=shared_book.device_actor(p_book,p_credential);
   IF a=b.owner_id THEN r:='owner';
   ELSE SELECT m.role INTO r FROM shared_book.members m WHERE m.book_id=p_book AND m.actor_id=a;
   END IF;
 END IF;
 IF r IS NULL THEN RETURN QUERY SELECT 'denied'::text,NULL::uuid,NULL::text,NULL::bigint,NULL::bigint; RETURN; END IF;
 RETURN QUERY SELECT 'ok'::text,a,r,b.revision,b.key_epoch;
END $$;

CREATE FUNCTION shared_book.team_roster(p_book uuid,p_credential bytea)
RETURNS TABLE(status text,revision bigint,epoch bigint,devices jsonb,invites jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; d jsonb; i jsonb;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND OR shared_book.device_actor(p_book,p_credential) IS DISTINCT FROM b.owner_id THEN
   RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::bigint,NULL::jsonb,NULL::jsonb; RETURN;
 END IF;
 SELECT coalesce(jsonb_agg(jsonb_build_object('device_id',v.device_id,
  'role',CASE WHEN v.device_id=b.owner_id THEN 'owner' WHEN v.revoked THEN NULL ELSE m.role END,
  'revoked',v.revoked) ORDER BY v.device_id),'[]'::jsonb) INTO d
 FROM shared_book.devices v LEFT JOIN shared_book.members m ON m.book_id=v.book_id AND m.actor_id=v.device_id
 WHERE v.book_id=p_book;
 SELECT coalesce(jsonb_agg(jsonb_build_object('transfer_id',v.transfer_id,'device_id',v.device_id,
  'role',v.role,'epoch',v.key_epoch,'expires_at',v.expires_at,
  'status',CASE WHEN v.canceled THEN 'canceled' WHEN v.consumed THEN 'claimed'
    WHEN v.expires_at<=clock_timestamp() OR v.key_epoch<>b.key_epoch THEN 'expired' ELSE 'pending' END)
  ORDER BY v.transfer_id),'[]'::jsonb) INTO i FROM shared_book.invites v WHERE v.book_id=p_book;
 RETURN QUERY SELECT 'ok'::text,b.revision,b.key_epoch,d,i;
END $$;

-- Explicit expected role prevents a delayed command from undoing a different change.
-- Same operation may retry after role change; authorization always checked first.
CREATE FUNCTION shared_book.team_role(p_book uuid,p_credential bytea,p_operation uuid,
 p_device uuid,p_expected text,p_role text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; a uuid; r text; prior shared_book.team_changes%ROWTYPE;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND THEN RETURN 'denied'; END IF;
 a:=shared_book.device_actor(p_book,p_credential);
 IF a IS DISTINCT FROM b.owner_id THEN RETURN 'denied'; END IF;
 IF p_operation IS NULL OR p_operation='00000000-0000-0000-0000-000000000000'
 OR p_device IS NULL OR p_device=b.owner_id
 OR p_expected IS NULL OR p_expected NOT IN ('reader','editor')
 OR p_role IS NULL OR p_role NOT IN ('reader','editor') OR p_role=p_expected THEN RETURN 'invalid'; END IF;
 SELECT * INTO prior FROM shared_book.team_changes WHERE book_id=p_book AND operation_id=p_operation;
 IF FOUND THEN
  IF prior.actor_id=a AND prior.device_id=p_device AND prior.before_role=p_expected AND prior.after_role=p_role THEN RETURN 'ok'; END IF;
  RETURN 'operation_mismatch';
 END IF;
 SELECT m.role INTO r FROM shared_book.members m JOIN shared_book.devices d ON d.book_id=m.book_id AND d.device_id=m.actor_id
 WHERE m.book_id=p_book AND m.actor_id=p_device AND NOT d.revoked;
 IF NOT FOUND THEN RETURN 'denied'; END IF;
 IF r<>p_expected THEN RETURN 'role_conflict'; END IF;
 IF (SELECT count(*) FROM shared_book.team_changes WHERE book_id=p_book)>=10000 THEN RETURN 'capacity'; END IF;
 UPDATE shared_book.members SET role=p_role WHERE book_id=p_book AND actor_id=p_device;
 INSERT INTO shared_book.team_changes(book_id,operation_id,actor_id,device_id,before_role,after_role)
 VALUES(p_book,p_operation,a,p_device,r,p_role);
 RETURN 'ok';
END $$;

-- A bounded role-change journal; financial commit metadata is separately available
-- in receipts. No claim that device actors are independently verified employees.
CREATE FUNCTION shared_book.team_audit(p_book uuid,p_credential bytea)
RETURNS TABLE(status text,events jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; j jsonb;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND OR shared_book.device_actor(p_book,p_credential) IS DISTINCT FROM b.owner_id THEN
   RETURN QUERY SELECT 'denied'::text,NULL::jsonb; RETURN;
 END IF;
 SELECT coalesce(jsonb_agg(jsonb_build_object('operation_id',v.operation_id,'actor_id',v.actor_id,
  'device_id',v.device_id,'before_role',v.before_role,'after_role',v.after_role,
  'changed_at',v.changed_at) ORDER BY v.changed_at DESC,v.operation_id DESC),'[]'::jsonb) INTO j
 FROM (SELECT * FROM shared_book.team_changes WHERE book_id=p_book ORDER BY changed_at DESC,operation_id DESC LIMIT 100) v;
 RETURN QUERY SELECT 'ok'::text,j;
END $$;
REVOKE ALL ON shared_book.team_changes FROM PUBLIC,shared_book_api,shared_book_secure_api,shared_book_invite_api;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA shared_book FROM PUBLIC;
GRANT EXECUTE ON FUNCTION shared_book.team_self(uuid,bytea),shared_book.team_roster(uuid,bytea),
 shared_book.team_role(uuid,bytea,uuid,uuid,text,text),shared_book.team_audit(uuid,bytea) TO shared_book_secure_api;
COMMIT;
