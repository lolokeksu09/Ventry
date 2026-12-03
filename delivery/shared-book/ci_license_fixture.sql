-- Use the actual Delivery activation contract, not fabricated session rows.
DO $$
DECLARE book constant uuid:='00000000-0000-0000-0000-000000000050';
 sub constant uuid:='00000000-0000-0000-0000-000000000150';
 install constant uuid:='00000000-0000-0000-0000-000000000151';
 code_id constant uuid:='00000000-0000-0000-0000-000000000154';
 code_hash bytea:=sha256('synthetic activation'::bytea);
 refresh_hash bytea:=sha256('synthetic refresh'::bytea);
 owner_digest bytea;
 claims jsonb;
BEGIN
 PERFORM delivery.create_subscription(sub,gen_random_uuid(),'raschet');
 PERFORM delivery.api_issue_activation(sub,code_id,code_hash,true);
 claims:=delivery.api_activate(code_hash,install,refresh_hash,'raschet');
 IF claims IS NULL OR (claims->>'may_create_debt') IS DISTINCT FROM 'true' THEN RAISE EXCEPTION 'synthetic activation failed'; END IF;
 SELECT credential_digest INTO STRICT owner_digest FROM shared_book.devices WHERE book_id=book;
 IF shared_book.bind_activated_book(book,owner_digest,sub,install,sha256('wrong refresh'::bytea)) THEN RAISE EXCEPTION 'invalid refresh accepted'; END IF;
 IF shared_book.bind_activated_book(book,sha256('wrong owner'::bytea),sub,install,refresh_hash) THEN RAISE EXCEPTION 'invalid owner accepted'; END IF;
 IF NOT shared_book.bind_activated_book(book,owner_digest,sub,install,refresh_hash) THEN RAISE EXCEPTION 'activation binding failed'; END IF;
 IF NOT shared_book.bind_activated_book(book,owner_digest,sub,install,refresh_hash) THEN RAISE EXCEPTION 'binding retry failed'; END IF;
END $$;
