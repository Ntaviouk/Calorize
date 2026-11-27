# Deployment

Calorize runs as two containers: `db` (PostgreSQL 19) and `app` (FastAPI serving the built frontend). TLS is
terminated by a reverse proxy in front of `app`.

## Requirements

- A Linux host with Docker Engine and the Compose plugin
- A domain name pointing at the host (needed for HTTPS)
- Ports 80 and 443 open for the reverse proxy; the app itself listens on `127.0.0.1:8000` only

## Configuration

```bash
cp .env.example .env
# edit .env: set POSTGRES_PASSWORD, DATABASE_URL (same password), SECRET_KEY, CORS_ORIGINS, VAPID_SUBJECT
```

| Variable | Required | Description |
|---|---|---|
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | yes | Credentials the `db` container is initialised with. Changing them later does not change an existing volume |
| `DATABASE_URL` | yes | `postgresql+psycopg://USER:PASSWORD@db:5432/DB`. The app refuses to start without a PostgreSQL URL. URL-encode special characters in the password |
| `SECRET_KEY` | yes | Signs session JWTs and derives the key encrypting users' AI provider keys. Changing it logs everyone out and makes stored AI keys unreadable (users re-enter them) |
| `COOKIE_SECURE` | yes (`true`) | `Secure` flag of the 30-day session cookie. Must be `true` in production; with `false` the cookie also travels over plain HTTP. Use `false` only for local HTTP |
| `CORS_ORIGINS` | no | Comma-separated allowed origins. The bundled frontend is same-origin, so this only matters for a frontend hosted elsewhere |
| `GOOGLE_CLIENT_ID` | no | Enables Google Sign-In; add your site origin to the OAuth client's authorised JavaScript origins |
| `VAPID_SUBJECT` | no | Contact for Web Push (`mailto:you@example.com`) |
| `VAPID_PRIVATE_KEY`, `VAPID_PUBLIC_KEY` | no | Web Push keys. When empty they are generated once into `data/vapid.json` in the data volume |
| `FORWARDED_ALLOW_IPS` | no | Proxies whose `X-Forwarded-*` headers uvicorn trusts. `*` is acceptable because the port is bound to localhost only; set the proxy IP if you expose the port |
| `APP_PORT` | no | Host port on 127.0.0.1 (default 8000) |

## Start

```bash
docker compose up -d --build
docker compose logs -f app
curl -s http://127.0.0.1:8000/api/health     # {"status":"ok","db":"up"}
```

On every start the `app` container runs `alembic upgrade head` and then uvicorn with `--proxy-headers`. The catalog
of common foods is seeded on first boot. `/api/health` returns 503 when the database is unreachable.

## HTTPS reverse proxy

Camera/barcode scanning (`getUserMedia`), Web Push and the installable PWA only work in a secure context, so the site
must be served over HTTPS. Caddy obtains and renews certificates automatically:

```caddyfile
calorize.example.com {
    encode zstd gzip
    reverse_proxy 127.0.0.1:8000
}
```

Install Caddy on the host (or run it as another container on the same network and proxy to `app:8000`), then
`systemctl reload caddy`. Caddy sets `X-Forwarded-For/Proto` itself, which uvicorn uses to see the original scheme
and client address. Put the public URL in `CORS_ORIGINS` (for example `https://calorize.example.com`).

## Data and uploads

- Database: named volume `pgdata`.
- `backend/data` inside the app container is the named volume `appdata`. It holds chat images uploaded to Mira and
  `vapid.json` (the Web Push keys; losing it invalidates existing push subscriptions). Include it in backups.

Find the volumes with `docker volume ls` (prefixed by the compose project name).

## Backups

Database dump (compressed custom format):

```bash
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > calorize-$(date +%F).dump
```

Restore into an empty database (stop the app first):

```bash
docker compose stop app
docker compose exec -T db sh -c 'dropdb -U "$POSTGRES_USER" "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner' < calorize-2026-01-01.dump
docker compose start app
```

Uploads and VAPID keys:

```bash
docker run --rm -v <project>_appdata:/data -v "$PWD":/backup alpine tar czf /backup/appdata-$(date +%F).tgz -C /data .
```

Run the dump from cron and copy it off the host. Users can also export their own data from the app.

## Upgrading

```bash
git pull
docker compose up -d --build
```

The new `app` container applies pending migrations on start. Take a `pg_dump` first. To roll back a bad release,
check out the previous revision, rebuild, and restore the dump if a migration changed the schema.

## Notes

- Do not publish the PostgreSQL port; the `db` service has no `ports` entry and is reachable only from `app`.
- Run `docker compose logs app` first when something fails; configuration errors are printed at startup.
