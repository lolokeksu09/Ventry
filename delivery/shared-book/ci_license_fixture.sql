-- Synthetic owner binding only; no runtime provisioning or new pricing.
SELECT delivery.create_subscription('00000000-0000-0000-0000-000000000150',gen_random_uuid(),'raschet');
SELECT delivery.set_installation('00000000-0000-0000-0000-000000000150',gen_random_uuid(),NULL,'00000000-0000-0000-0000-000000000151');
SELECT delivery.grant_period('00000000-0000-0000-0000-000000000150',gen_random_uuid(),'trial',0);
INSERT INTO shared_book.book_license VALUES(
 '00000000-0000-0000-0000-000000000050','00000000-0000-0000-0000-000000000150','00000000-0000-0000-0000-000000000151',1);
