# Online Store

Fashion store (FastAPI, PostgreSQL, Jinja2, HTMX, Three.js) served at https://febro.id/fh/onlinestore/v1/.

- Run, test and deploy commands: `CLAUDE.md`
- What is built and what is not: `docs/ROADMAP.md`
- Where the build differs from the original plan: `docs/DECISIONS.md`
- Server files: `deploy/onlinestore.service`, `deploy/nginx-location.conf`
- Admin: `/fh/onlinestore/v1/admin/` (create the owner with `python -m app.cli create-owner EMAIL`)
- Uploads live in `data/` (not in git). Transfer receipts are in `data/private`, never served directly.
