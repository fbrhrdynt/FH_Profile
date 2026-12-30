# Online store

| Folder | Address | What it is |
|---|---|---|
| `v1/` | https://febro.id/fh/onlinestore/v1/ | The running shop: FastAPI, PostgreSQL db `onlinestore`, systemd `onlinestore`, port 3245 |
| moved to `/opt/dev/klype` (branch `klype` of this repository) | https://opsdev.febro.id/klype/ | Klype design on the same engine, plus RajaOngkir, promos, refunds and staff. PostgreSQL db `onlinestore_v2`, systemd `onlinestore-v2`, port 3246 |

Old links under `/fh/onlinestore/` redirect to v1. nginx blocks: `v1/deploy/nginx-location.conf`.
The two shops share nothing but the server: separate databases, uploads, cookies and services.
