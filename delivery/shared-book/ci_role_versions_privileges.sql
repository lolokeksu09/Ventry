SET ROLE shared_book_secure_api;
DO $$ BEGIN
 IF has_function_privilege(current_user,'shared_book.team_role(uuid,bytea,uuid,uuid,text,text)','EXECUTE') OR
    NOT has_function_privilege(current_user,'shared_book.team_role_checked(uuid,bytea,uuid,uuid,text,text,bigint)','EXECUTE') OR
    has_table_privilege(current_user,'shared_book.team_changes','UPDATE') THEN
   RAISE EXCEPTION 'role generation bypass';
 END IF;
END $$;
RESET ROLE;
SET ROLE shared_book_invite_api;
DO $$ BEGIN
 IF has_function_privilege(current_user,'shared_book.team_role(uuid,bytea,uuid,uuid,text,text)','EXECUTE') OR
    has_function_privilege(current_user,'shared_book.team_role_checked(uuid,bytea,uuid,uuid,text,text,bigint)','EXECUTE') THEN
   RAISE EXCEPTION 'invite role mutation bypass';
 END IF;
END $$;
RESET ROLE;
