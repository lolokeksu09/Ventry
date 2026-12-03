-- E-07 M-06e: bind remote book authority to a specific Delivery activation.
-- CI only; never applied to production. No refresh secrets are copied.
BEGIN;
DO $$ BEGIN
 IF current_database()<>'shared_book_ci' THEN RAISE EXCEPTION 'CI database required'; END IF;
 IF EXISTS(SELECT 1 FROM shared_book.book_license) THEN RAISE EXCEPTION 'explicit binding migration required'; END IF;
END $$;
ALTER TABLE shared_book.book_license ADD COLUMN activation_id uuid NOT NULL REFERENCES delivery.activation_code(id);

-- Privileged provisioning primitive only. Validate owner device and actual
-- current Delivery refresh credential, pin the server-selected activation.
-- No implicit rebind on repeat, transfer, or replacement of activation.
CREATE FUNCTION shared_book.bind_activated_book(p_book uuid,p_owner bytea,p_sub uuid,p_install uuid,p_refresh bytea)
RETURNS boolean LANGUAGE plpgsql VOLATILE SET search_path=pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; a delivery.activation_session%ROWTYPE; claims jsonb;
BEGIN
 SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch>0 FOR UPDATE;
 IF NOT FOUND OR NOT EXISTS(SELECT 1 FROM shared_book.devices d WHERE d.book_id=p_book
    AND d.device_id=b.owner_id AND NOT d.revoked AND d.credential_digest=p_owner)
    OR p_refresh IS NULL OR octet_length(p_refresh)<>32 OR p_refresh=p_owner THEN RETURN false; END IF;
 -- entitlement_claims locks the subscription, just as activation and renewal do.
 claims:=delivery.entitlement_claims(p_sub,p_install,p_refresh,'raschet');
 IF claims IS NULL OR (claims->>'may_create_debt') IS DISTINCT FROM 'true' THEN RETURN false; END IF;
 SELECT * INTO a FROM delivery.activation_session WHERE subscription_id=p_sub;
 IF NOT FOUND THEN RETURN false; END IF;
 INSERT INTO shared_book.book_license(book_id,subscription_id,installation_id,binding_revision,activation_id)
 VALUES(p_book,p_sub,p_install,a.binding_revision,a.activation_id) ON CONFLICT(book_id) DO NOTHING;
 RETURN EXISTS(SELECT 1 FROM shared_book.book_license l WHERE l.book_id=p_book AND l.subscription_id=p_sub
    AND l.installation_id=p_install AND l.binding_revision=a.binding_revision AND l.activation_id=a.activation_id);
END $$;

CREATE OR REPLACE FUNCTION shared_book.active_book_license(p_book uuid)
RETURNS boolean LANGUAGE plpgsql VOLATILE SET search_path=pg_catalog AS $$
DECLARE binding shared_book.book_license%ROWTYPE; s delivery.subscription%ROWTYPE;
BEGIN
 SELECT * INTO binding FROM shared_book.book_license WHERE book_id=p_book FOR SHARE;
 IF NOT FOUND THEN RETURN false; END IF;
 SELECT * INTO s FROM delivery.subscription WHERE id=binding.subscription_id FOR SHARE;
 IF NOT FOUND OR s.product_code IS DISTINCT FROM 'raschet'
  OR s.installation_id IS DISTINCT FROM binding.installation_id
  OR s.valid_until IS NULL OR s.valid_until<=clock_timestamp() THEN RETURN false; END IF;
 RETURN binding.binding_revision IS NOT DISTINCT FROM
  (SELECT max(e.revision) FROM delivery.installation_event e WHERE e.subscription_id=s.id)
  AND EXISTS(SELECT 1 FROM delivery.activation_session a
    WHERE a.subscription_id=s.id AND a.installation_id=binding.installation_id
    AND a.binding_revision=binding.binding_revision AND a.activation_id=binding.activation_id);
END $$;
REVOKE ALL ON FUNCTION shared_book.bind_activated_book(uuid,bytea,uuid,uuid,bytea),shared_book.active_book_license(uuid)
 FROM PUBLIC,shared_book_api,shared_book_secure_api,shared_book_invite_api,delivery_api;
COMMIT;
