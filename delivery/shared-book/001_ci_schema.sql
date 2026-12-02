-- E-07 M-02. Isolated CI database only. Never included in Delivery migrations.
BEGIN;
DO $guard$
BEGIN
    IF current_database() <> 'shared_book_ci' THEN
        RAISE EXCEPTION 'isolated shared_book_ci database required';
    END IF;
END
$guard$;
CREATE ROLE shared_book_api NOLOGIN;
CREATE SCHEMA shared_book;
REVOKE ALL ON SCHEMA shared_book FROM PUBLIC;
CREATE TABLE shared_book.books (
    id uuid PRIMARY KEY CHECK (id <> '00000000-0000-0000-0000-000000000000'),
    owner_id uuid NOT NULL CHECK (owner_id <> '00000000-0000-0000-0000-000000000000'),
    revision bigint NOT NULL DEFAULT 0 CHECK (revision >= 0),
    key_epoch bigint NOT NULL DEFAULT 0 CHECK (key_epoch >= 0),
    payload bytea NOT NULL DEFAULT ''::bytea CHECK (octet_length(payload) <= 16777216)
);
CREATE TABLE shared_book.members (
    book_id uuid NOT NULL REFERENCES shared_book.books(id),
    actor_id uuid NOT NULL CHECK (actor_id <> '00000000-0000-0000-0000-000000000000'),
    role text NOT NULL CHECK (role IN ('editor','reader')),
    PRIMARY KEY (book_id, actor_id)
);
CREATE TABLE shared_book.receipts (
    book_id uuid NOT NULL REFERENCES shared_book.books(id),
    operation_id uuid NOT NULL CHECK (operation_id <> '00000000-0000-0000-0000-000000000000'),
    actor_id uuid NOT NULL,
    base_revision bigint NOT NULL CHECK (base_revision >= 0),
    accepted_revision bigint NOT NULL CHECK (accepted_revision > 0 AND accepted_revision - 1 = base_revision),
    digest bytea NOT NULL CHECK (octet_length(digest) = 32),
    PRIMARY KEY (book_id, operation_id),
    UNIQUE (book_id, accepted_revision)
);

-- All operations take the same book lock, including role changes.
-- The actor is supplied by a trusted future adapter, not by an untrusted HTTP caller.
CREATE FUNCTION shared_book.set_member(p_book uuid, p_actor uuid, p_member uuid, p_role text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE;
BEGIN
    SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch=0 FOR UPDATE;
    IF NOT FOUND OR p_actor IS DISTINCT FROM b.owner_id THEN RETURN 'denied'; END IF;
    IF p_member IS NULL OR p_member = b.owner_id OR
       p_member = '00000000-0000-0000-0000-000000000000' OR
       (p_role IS NOT NULL AND p_role NOT IN ('editor','reader')) THEN RETURN 'invalid'; END IF;
    IF p_role IS NULL THEN
        DELETE FROM shared_book.members WHERE book_id=p_book AND actor_id=p_member;
    ELSE
        INSERT INTO shared_book.members(book_id,actor_id,role) VALUES(p_book,p_member,p_role)
        ON CONFLICT(book_id,actor_id) DO UPDATE SET role=excluded.role;
    END IF;
    RETURN 'ok';
END
$$;

CREATE FUNCTION shared_book.read_snapshot(p_book uuid,p_actor uuid)
RETURNS TABLE(status text, revision bigint,payload bytea)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE;
BEGIN
    SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch=0 FOR UPDATE;
    IF NOT FOUND OR (p_actor IS DISTINCT FROM b.owner_id AND NOT EXISTS
        (SELECT 1 FROM shared_book.members m WHERE m.book_id=p_book AND m.actor_id=p_actor)) THEN
        RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::bytea; RETURN;
    END IF;
    RETURN QUERY SELECT 'ok'::text,b.revision,b.payload;
END
$$;

CREATE FUNCTION shared_book.commit_snapshot(p_book uuid,p_actor uuid,p_operation uuid,p_base bigint,p_payload bytea)
RETURNS TABLE(status text,revision bigint,digest bytea)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE b shared_book.books%ROWTYPE; r shared_book.receipts%ROWTYPE; h bytea; next_revision bigint;
BEGIN
    SELECT * INTO b FROM shared_book.books WHERE id=p_book AND key_epoch=0 FOR UPDATE;
    IF NOT FOUND OR (p_actor IS DISTINCT FROM b.owner_id AND NOT EXISTS
        (SELECT 1 FROM shared_book.members m WHERE m.book_id=p_book AND m.actor_id=p_actor AND m.role='editor')) THEN
        RETURN QUERY SELECT 'denied'::text,NULL::bigint,NULL::bytea; RETURN;
    END IF;
    IF p_operation IS NULL OR p_operation='00000000-0000-0000-0000-000000000000' OR
       p_base IS NULL OR p_base<0 OR p_payload IS NULL OR
       octet_length(p_payload) NOT BETWEEN 1 AND 16777216 THEN
        RETURN QUERY SELECT 'invalid'::text,NULL::bigint,NULL::bytea; RETURN;
    END IF;
    h:=pg_catalog.sha256(p_payload);
    SELECT * INTO r FROM shared_book.receipts WHERE book_id=p_book AND operation_id=p_operation;
    IF FOUND THEN
        IF r.actor_id<>p_actor OR r.base_revision<>p_base OR r.digest<>h THEN
            RETURN QUERY SELECT 'operation_mismatch'::text,NULL::bigint,NULL::bytea; RETURN;
        END IF;
        RETURN QUERY SELECT 'ok'::text,r.accepted_revision,r.digest; RETURN;
    END IF;
    IF b.revision<>p_base THEN
        RETURN QUERY SELECT 'stale_revision'::text,NULL::bigint,NULL::bytea; RETURN;
    END IF;
    IF b.revision>=100000 THEN
        RETURN QUERY SELECT 'capacity'::text,NULL::bigint,NULL::bytea; RETURN;
    END IF;
    next_revision:=b.revision+1;
    INSERT INTO shared_book.receipts(book_id,operation_id,actor_id,base_revision,accepted_revision,digest)
        VALUES(p_book,p_operation,p_actor,p_base,next_revision,h);
    UPDATE shared_book.books SET revision=next_revision,payload=p_payload WHERE id=p_book;
    RETURN QUERY SELECT 'ok'::text,next_revision,h;
END
$$;
REVOKE ALL ON ALL TABLES IN SCHEMA shared_book FROM PUBLIC,shared_book_api;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA shared_book FROM PUBLIC;
GRANT USAGE ON SCHEMA shared_book TO shared_book_api;
GRANT EXECUTE ON FUNCTION shared_book.set_member(uuid,uuid,uuid,text) TO shared_book_api;
GRANT EXECUTE ON FUNCTION shared_book.read_snapshot(uuid,uuid) TO shared_book_api;
GRANT EXECUTE ON FUNCTION shared_book.commit_snapshot(uuid,uuid,uuid,bigint,bytea) TO shared_book_api;
COMMIT;
