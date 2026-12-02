-- Synthetic fixtures; admin-only; never load into a real database.
DO $$ BEGIN
    IF current_database() <> 'shared_book_ci' THEN RAISE EXCEPTION 'CI only'; END IF;
END $$;
INSERT INTO shared_book.books(id,owner_id) VALUES
('00000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000002'),
('00000000-0000-0000-0000-000000000004','00000000-0000-0000-0000-000000000005');
