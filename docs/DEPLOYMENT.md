# Running Epiloom for a trusted group

Epiloom has no user accounts. It has three access modes, set by environment variables and shown by
`/api/health` and when the server starts:

| Mode | How | Who can use it |
| --- | --- | --- |
| This machine only (default) | nothing to set | Requests from the same computer. Anything else gets a 403. |
| Shared with a token | `EPILOOM_TOKEN=<at least 16 characters>` | Anyone with the token. They open `https://your-host/?token=<token>` once, which stores it in a cookie, or send `Authorization: Bearer <token>`. |
| Open to the network | `EPILOOM_ALLOW_REMOTE=1` | Anyone who can reach the port. Only use this behind your own access control, such as a VPN or a proxy that signs people in. |

Everyone with the token sees and can delete every saved experiment and imported dataset. It is a
shared workspace for people who trust each other, not a multi-user service.

Limits, also from the environment:

- `EPILOOM_MAX_BODY`: largest request in bytes (default 5,000,000).
- `EPILOOM_RUNS_PER_MINUTE`: experiments one address may run or re-run per minute (default 30; 0
  turns the limit off).

## A small shared server

1. Generate a token: `python -c "import secrets; print(secrets.token_urlsafe(24))"`.
2. Edit `docker-compose.yml`: replace `EPILOOM_ALLOW_REMOTE: "1"` with `EPILOOM_TOKEN: <token>`,
   change the published port from `127.0.0.1:8000:8000` to what your proxy expects, and change the
   database password.
3. Put a reverse proxy with HTTPS in front (Caddy, nginx or your platform's), so the token never
   crosses the network unencrypted. The cookie is marked secure when the request arrives over
   HTTPS.
4. `docker compose up -d --build`, then share the `?token=` link with the group.

The image runs as an unprivileged user, installs the exact Python versions in
`requirements.lock` (the ones the tests last passed with) and has a health check. The CI audits those
versions and the frontend's production dependencies for known vulnerabilities. The base images are
pinned to Python 3.12 and Node 22 on Debian bookworm, not to digests; pin digests if you need
byte-for-byte rebuilds.

## Backups

- PostgreSQL (the Compose setup): `docker compose exec db pg_dump -U epiloom epiloom > epiloom.sql`;
  restore with `psql`. Run it from cron and keep copies off the machine.
- SQLite (`epiloom serve` without Docker): copy the database file (`epiloom.db`, or the path in
  `EPILOOM_DATABASE_URL`) while the server is stopped, or use `sqlite3 epiloom.db ".backup copy.db"`
  while it runs.

Saved experiments record their full settings, the code version and a fingerprint of the result, so
after a restore "Re-run to check" confirms that results still reproduce.

## Updates

1. Back up first.
2. `git pull`, read `CHANGELOG.md` for changes to model results, then
   `docker compose up -d --build`.
3. Open Experiments and re-run a few saved ones. A different fingerprint means a result changed;
   the changelog should say why.
