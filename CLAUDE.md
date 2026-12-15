# Backend notes

## Satellite priorities (`apps/satellites`)

- `PUT /api/v1/satellites/priorities/<uuid>/orders/` accepts an optional
  `skus: [{op_rowid, selection_mode?, items: [{sku_rowid, position}]}]` (`selection_mode` = `COLOR` | `SIZE` | `SKU` | null,
  looked up by code in `satellites_priority_selection_mode` and stored on `satellites_priority_order.selection_mode_id`,
  NULL when omitted; an OP listed there must be in `order`). Per listed OP,
  `satellites_priority_order_sku.position` is the order number of the grid column holding the SKU, so SKUs of the same
  column share it (migration 0008 dropped the unique (order, position) constraint; (order, sku_rowid) stays unique).
  Removed SKUs are soft-deleted, returning ones revived, and the OP's `sku_version` is bumped. It runs in the same
  locked, versioned transaction as the OP order; without `skus` nothing changes. With `skus` the response also has
  `orders: [{op_rowid, selection_mode, skus: [{position, sku_rowid}]}]` (final saved state of the listed OPs).
- `POST .../publish/` stays bodyless. Its snapshot (`satellites_priority_publication.payload`) lists each OP with its
  `selection_mode` (null when none) and active `skus: [{position, sku_rowid}]` (empty when none were saved).
