-- No direct table access, no legacy authority, no non-owner management.
SET ROLE shared_book_secure_api;
DO $$ BEGIN
 IF has_table_privilege(current_user,'shared_book.team_changes','SELECT') OR
    has_table_privilege(current_user,'shared_book.team_changes','INSERT') OR
    has_table_privilege(current_user,'shared_book.devices','SELECT') OR
    has_function_privilege(current_user,'shared_book.set_member(uuid,uuid,uuid,text)','EXECUTE') THEN
  RAISE EXCEPTION 'team runtime privilege escape';
 END IF;
 IF NOT has_function_privilege(current_user,'shared_book.team_role(uuid,bytea,uuid,uuid,text,text)','EXECUTE') THEN
  RAISE EXCEPTION 'team role function missing';
 END IF;
 IF (SELECT status FROM shared_book.team_roster('00000000-0000-0000-0000-000000000020',decode(repeat('ff',32),'hex'))) <> 'denied' THEN
  RAISE EXCEPTION 'unauthenticated roster';
 END IF;
END $$;
RESET ROLE;
