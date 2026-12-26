# Online store

| Folder | Address | What it is |
|---|---|---|
| `v1/` | https://febro.id/fh/onlinestore/v1/ | The running shop: FastAPI, PostgreSQL db `onlinestore`, systemd `onlinestore`, port 3245 |
| `v2/` | https://febro.id/fh/onlinestore/v2/ | "LABEL 01" prototype supplied by the owner. Static files from `v2/preview/dist`, no server, no login, orders stay in the visitor's browser |

Old links under `/fh/onlinestore/` redirect to v1. nginx blocks: `v1/deploy/nginx-location.conf`.
Rebuild v2 with `cd v2/preview && npm install --ignore-scripts && npm run build`. `v2/backend` is not deployed: it has no HTTP API.
