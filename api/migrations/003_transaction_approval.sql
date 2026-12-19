-- A client approval may be retried after a dropped response. Keep it unique
-- within a shop so a retry returns the first committed ledger entry.
ALTER TABLE transactions ADD COLUMN idempotency_key TEXT;
CREATE UNIQUE INDEX transactions_shop_idempotency_uidx
  ON transactions (shop_id, idempotency_key)
  WHERE idempotency_key IS NOT NULL;
