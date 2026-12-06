-- M-06b: monotonic per-device role generation, CI only.
BEGIN;
DO $$ BEGIN
 IF current_database()<>'shared_book_ci' THEN RAISE EXCEPTION 'CI database required'; END IF;
END $$;
ALTER TABLE shared_book.team_changes ADD COLUMN expected_role_version bigint
 CHECK(expected_role_version IS NULL OR expected_role_version>=0);
CREATE INDEX team_changes_device ON shared_book.team_changes(book_id,device_id);
CREATE OR REPLACE FUNCTION shared_book.team_roster(p_book uuid,p_credential bytea)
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
  'revoked',v.revoked,'role_version',(SELECT count(*) FROM shared_book.team_changes c WHERE c.book_id=v.book_id AND c.device_id=v.device_id)) ORDER BY v.device_id),'[]'::jsonb) INTO d
 FROM shared_book.devices v LEFT JOIN shared_book.members m ON m.book_id=v.book_id AND m.actor_id=v.device_id
 WHERE v.book_id=p_book;
 SELECT coalesce(jsonb_agg(jsonb_build_object('transfer_id',v.transfer_id,'device_id',v.device_id,
  'role',v.role,'epoch',v.key_epoch,'expires_at',v.expires_at,
  'status',CASE WHEN v.canceled THEN 'canceled' WHEN v.consumed THEN 'claimed'
    WHEN v.expires_at<=clock_timestamp() OR v.key_epoch<>b.key_epoch THEN 'expired' ELSE 'pending' END)
  ORDER BY v.transfer_id),'[]'::jsonb) INTO i FROM shared_book.invites v WHERE v.book_id=p_book;
 RETURN QUERY SELECT 'ok'::text,b.revision,b.key_epoch,d,i;
END $$;


-- Existing audit history is append-only and bounded. Its per-device count is
-- the generation; no reset on role toggles, no dependence on financial revision.
-- The old primitive stays private. Exact retries are checked before generation.
CREATE FUNCTION shared_book.team_role_checked(p_book uuid,p_credential bytea,p_operation uuid,
 p_device uuid,p_expected text,p_role text,p_version bigint)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; prior shared_book.team_changes%ROWTYPE; result text; current_version bigint;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND OR shared_book.device_actor(p_book,p_credential) IS DISTINCT FROM b.owner_id THEN RETURN 'denied'; END IF;
 IF p_version IS NULL OR p_version<0 THEN RETURN 'invalid'; END IF;
 SELECT * INTO prior FROM shared_book.team_changes WHERE book_id=p_book AND operation_id=p_operation;
 IF FOUND THEN
   IF prior.expected_role_version IS DISTINCT FROM p_version THEN RETURN 'operation_mismatch'; END IF;
   RETURN shared_book.team_role(p_book,p_credential,p_operation,p_device,p_expected,p_role);
 END IF;
 IF p_device IS NULL OR p_device=b.owner_id THEN RETURN 'invalid'; END IF;
 IF NOT EXISTS(SELECT 1 FROM shared_book.members m JOIN shared_book.devices d
    ON d.book_id=m.book_id AND d.device_id=m.actor_id
    WHERE m.book_id=p_book AND m.actor_id=p_device AND NOT d.revoked) THEN RETURN 'denied'; END IF;
 SELECT count(*) INTO current_version FROM shared_book.team_changes WHERE book_id=p_book AND device_id=p_device;
 IF current_version<>p_version THEN RETURN 'role_conflict'; END IF;
 result:=shared_book.team_role(p_book,p_credential,p_operation,p_device,p_expected,p_role);
 IF result='ok' THEN
   UPDATE shared_book.team_changes SET expected_role_version=p_version WHERE book_id=p_book AND operation_id=p_operation;
 END IF;
 RETURN result;
END $$;
REVOKE ALL ON FUNCTION shared_book.team_role_checked(uuid,bytea,uuid,uuid,text,text,bigint) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION shared_book.team_role(uuid,bytea,uuid,uuid,text,text) FROM shared_book_secure_api,shared_book_invite_api,shared_book_api;
GRANT EXECUTE ON FUNCTION shared_book.team_role_checked(uuid,bytea,uuid,uuid,text,text,bigint) TO shared_book_secure_api;
COMMIT;
