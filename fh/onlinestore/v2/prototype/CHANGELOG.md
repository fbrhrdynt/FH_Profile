# Changelog

## Unreleased

### 2026-12-26, admin redesign

Changed

- Admin in the preview: side navigation (a bottom bar on phones), order views by
  status with search and a side panel, stock as a size chart per product,
  vouchers as tickets, grouped theme colours with a contrast summary, readable
  names in the audit log. Tables become cards on phones.
- Messages now show above an open dialog instead of behind it.
- Two more weeks of sample orders; saved preview data starts fresh.

Added

- Sales for the last 14 days on the overview, with a table view and keyboard use.
- Two more browser journeys for the admin.

### 2026-12-26, redesign after review

Changed

- New storefront look in the preview: indigo, marigold, pink and mint; heavier
  headline type (fonts now served with the site); rounded, pressable controls.
- Home page: washing line of swinging garments, category tiles, new arrivals on
  a line, material ribbon, colour pots that dye a tee.
- Product page: dye transition between colours, turnable 3D view made from the
  drawing, garment flies to the bag.
- Cart shows how far free delivery is; a paid order gets a stamp.
- Theme has three new accent colours. Saved preview data starts fresh because
  the theme shape changed.

Added

- Motion follows the reduced-motion setting and has a stop button.
- Four more browser journeys for the new pieces.

### 2026-12-26

Added

- Implementation plan with architecture findings, open decisions and phases.
- Python domain rules: money, pricing, vouchers, order and payment states,
  permissions, passwords, tokens, TOTP, secret encryption, log redaction.
- Midtrans and Xendit notification checks and a local sandbox provider (the
  first two not yet tested against the providers).
- PostgreSQL schema with stock, voucher, expiry, webhook and refund functions.
- Redis rate limiter script.
- Reference and demo seed data; backup restore drill script.
- Storefront and admin preview in Indonesian and English.
- Unit, database and browser tests; screenshots at 360, 768 and 1280 px.

Fixed during testing of the preview

- Size filter now shows only products with that size in stock.
- Closing a dialog returns keyboard focus to the button that opened it.
- Admin pages no longer scroll sideways on narrow phones.
- Layout problems found in screenshots on phone and tablet widths.
