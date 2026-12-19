-- Each active split belongs to one payment. Voiding the payment releases the receipt.
CREATE TABLE receipts (
  id SERIAL PRIMARY KEY,
  shop_id INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
  reference TEXT NOT NULL,
  amount NUMERIC(12,2) NOT NULL CHECK(amount > 0),
  status TEXT NOT NULL CHECK(status IN ('SUCCESS','PENDING','FAILED')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE(shop_id, reference),
  UNIQUE(shop_id, id)
);
ALTER TABLE transactions ADD COLUMN receipt_id INTEGER,
  ADD COLUMN sale_amount NUMERIC(12,2),
  ADD CONSTRAINT shop_receipt FOREIGN KEY(shop_id, receipt_id) REFERENCES receipts(shop_id,id),
  ADD CONSTRAINT split_shape CHECK (
    (receipt_id IS NULL AND sale_amount IS NULL) OR
    (receipt_id IS NOT NULL AND type='payment' AND sale_amount IS NOT NULL AND sale_amount>=0)
  );
CREATE UNIQUE INDEX one_active_split ON transactions(receipt_id)
  WHERE receipt_id IS NOT NULL AND NOT voided;
