SET ROLE shared_book_secure_api;
DO $$ BEGIN
 IF has_table_privilege(current_user,'shared_book.rotation_packets','SELECT') OR
    has_table_privilege(current_user,'shared_book.rotation_packets','INSERT') OR
    has_function_privilege(current_user,'shared_book.secure_commit(uuid,bytea,uuid,bigint,bigint,bytea,boolean,uuid)','EXECUTE') THEN
   RAISE EXCEPTION 'rotation delivery bypass';
 END IF;
 IF NOT has_function_privilege(current_user,'shared_book.commit_with_delivery(uuid,bytea,uuid,bigint,bigint,bytea,boolean,uuid,jsonb)','EXECUTE') THEN
   RAISE EXCEPTION 'rotation wrapper unavailable';
 END IF;
END $$;
RESET ROLE;
