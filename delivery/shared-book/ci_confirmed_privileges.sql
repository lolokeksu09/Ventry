SET ROLE shared_book_invite_api;
DO $$ BEGIN
 IF has_table_privilege(current_user,'shared_book.invite_proofs','SELECT') OR
    has_table_privilege(current_user,'shared_book.invite_proofs','INSERT') OR
    has_function_privilege(current_user,'shared_book.claim_invite(uuid,bytea,bytea)','EXECUTE') OR
    has_function_privilege(current_user,'shared_book.issue_invite(uuid,bytea,uuid,uuid,bytea,bytea,text,bigint,bytea)','EXECUTE') THEN
   RAISE EXCEPTION 'confirmed enrollment bypass';
 END IF;
 IF NOT has_function_privilege(current_user,'shared_book.confirm_invite(uuid,bytea,bytea,bytea)','EXECUTE') THEN
   RAISE EXCEPTION 'confirmation unavailable';
 END IF;
END $$;
RESET ROLE;
SET ROLE shared_book_secure_api;
DO $$ BEGIN
 IF has_function_privilege(current_user,'shared_book.claim_invite(uuid,bytea,bytea)','EXECUTE') OR
    has_table_privilege(current_user,'shared_book.invite_proofs','SELECT') THEN
   RAISE EXCEPTION 'secure role bypass';
 END IF;
END $$;
RESET ROLE;
