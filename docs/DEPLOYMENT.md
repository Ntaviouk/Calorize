# Deployment

Production runs on a single Ubuntu 24.04 VM with Docker Compose: `app` (the Calorize image from GHCR), `db`
(`postgres:19-alpine`) and `caddy` (reverse proxy, automatic HTTPS). GitHub Actions tests the code, builds the image
and deploys it over SSH when you click **Run workflow**.

| Stack | File | Use |
|---|---|---|
| Local / self-host, builds the image from source, app on `127.0.0.1:8000` | `docker-compose.yml` + `.env.example` | Development or your own reverse proxy |
| Production, pulls a prebuilt image, Caddy on 80/443 | `deploy/docker-compose.prod.yml` + `deploy/Caddyfile` | The VM described below |

The app always runs with exactly one uvicorn worker (APScheduler sends water reminders in-process, so more workers
would duplicate them). Persistent volumes: `pgdata` (database), `appdata` (`backend/data`: chat images and Web Push
VAPID keys), `caddy_data` (certificates).

## 1. Azure for Students

1. Activate Azure for Students through the GitHub Student Pack (about $100 credit, no card required).
2. In the portal create a **Virtual machine**:
   - Image: Ubuntu Server 24.04 LTS.
   - Size: the smallest burstable (B-series) size with at least 1 GB RAM (2 GB is more comfortable). Pricing and
     availability differ per region and subscription, so check the cost estimate shown on the create page.
   - Region: a nearby one, for example West Europe, North Europe or Poland Central.
   - Authentication: SSH public key (use your own key for admin access).
   - Inbound ports: 22, 80, 443.
3. Open the VM's **Public IP address** resource: set the assignment to **Static**, and under **Configuration** set a
   **DNS name label**. Your hostname becomes `<label>.<region>.cloudapp.azure.com`. This is the `DOMAIN`.
4. Optional: the Student Pack includes a free custom domain (for example Namecheap `.me` or Name.com). Create an A
   record pointing to the static IP (or a CNAME to the Azure DNS name; in DNS panels that append the zone, end the target with a dot) and use that name as `DOMAIN`. Put the old Azure name into `REDIRECT_DOMAINS` so it redirects. Also update the `DOMAIN` variable in GitHub, because the deploy health check uses it.

Port 80 must stay open: Caddy needs it to obtain the Let's Encrypt certificate.

## 2. Deploy key

Create a dedicated key pair for GitHub (no passphrase) and authorise it on the VM:

```bash
ssh-keygen -t ed25519 -f calorize-deploy -C calorize-deploy -N ""
ssh-copy-id -i calorize-deploy.pub <admin-user>@<DOMAIN>     # or append the .pub line to ~/.ssh/authorized_keys
```

Keep `calorize-deploy` (private) only for the GitHub secret, then delete the local copy.

## 3. Bootstrap the server

Copy `deploy/setup-server.sh` to the VM and run it once as the admin user:

```bash
scp deploy/setup-server.sh <admin-user>@<DOMAIN>:
ssh <admin-user>@<DOMAIN> 'bash setup-server.sh'
```

It installs Docker Engine and the compose plugin from Docker's apt repository, adds you to the `docker` group,
creates a 2 GB swapfile if there is no swap, enables unattended upgrades, opens ufw for SSH/80/443, creates
`/opt/calorize` and generates `/opt/calorize/.env` (asks for `DOMAIN`, optional Google client ID and push contact
email; random `SECRET_KEY` and `POSTGRES_PASSWORD`; mode 600). Re-running it does not overwrite an existing `.env`.
Log out and in again afterwards. See the variable table in `.env.example` for everything else you can set in `.env`.

## 4. GitHub configuration

Repository **Settings > Environments > New environment** `production`. Optionally add yourself as **Required
reviewer** so each deployment waits for your approval.

| Name | Type | Level | Value |
|---|---|---|---|
| `SSH_HOST` | secret | environment `production` (or repository) | VM hostname or IP |
| `SSH_USER` | secret | environment `production` | admin user on the VM |
| `SSH_PRIVATE_KEY` | secret | environment `production` | contents of `calorize-deploy` |
| `DOMAIN` | variable | environment `production` (or repository) | the public hostname, no `https://` |
| `SSH_PORT` | variable, optional | environment `production` | only if SSH is not on 22 |

Environment-level secrets are only released to the deploy job after any reviewer approves, so prefer that level.
No registry secret is needed: the workflow uses the built-in `GITHUB_TOKEN` for GHCR.

## 5. Deploy

**Actions > Deploy > Run workflow** (optionally enter another branch, tag or commit in `ref`; default `main`).

1. `tests` runs the whole CI workflow (backend tests with the coverage gate, frontend lint and build, the Robot Framework E2E suite, Docker build). All four jobs must pass.
2. `build` pushes `ghcr.io/ntaviouk/calorize:<sha>` and `:latest`.
3. `deploy` (waits for approval if configured) copies `docker-compose.prod.yml`, `Caddyfile`, `release.sh` and
   `backup.sh` to `/opt/calorize`, logs the server into GHCR with the job token, records the running tag, writes the
   new `IMAGE_TAG` to `.env`, pulls and runs `docker compose up -d`. The app applies Alembic migrations on start.
   The job then polls `https://DOMAIN/api/health` for about two minutes.
4. If the health check fails, `release.sh rollback` restores the previous tag and restarts, and the job fails.
   Rollback cannot undo a database migration; restore a backup if a migration changed the schema. On the very first
   deployment there is no previous tag, so nothing is rolled back.
5. The server logs out of GHCR, prunes unused images older than a week, and the run summary shows the sha and URL.

Because `IMAGE_TAG` lives in `/opt/calorize/.env`, a reboot or a manual `docker compose -f docker-compose.prod.yml up -d`
keeps the deployed version.

The first request after a fresh deployment may take a few seconds while Caddy obtains the certificate.

Note on SSH trust: the workflow records the host key with `ssh-keyscan` at run time, so it protects against later
tampering with the connection only as far as the first scan can be trusted.

## Operations

```bash
cd /opt/calorize
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f app      # also: db, caddy
curl -s https://<DOMAIN>/api/health                        # {"status":"ok","db":"up"}
```

### Backups

`backup.sh` writes `/opt/calorize/backups/calorize-YYYYmmdd.sql.gz` and keeps the last 14. After the first deploy:

```bash
chmod +x /opt/calorize/backup.sh
crontab -e
# 17 3 * * * /opt/calorize/backup.sh >> /opt/calorize/backups/backup.log 2>&1
```

Copy dumps off the VM from time to time (for example `scp`). Restore into an empty database:

```bash
cd /opt/calorize
docker compose -f docker-compose.prod.yml stop app
docker compose -f docker-compose.prod.yml exec -T db sh -c 'dropdb -U "$POSTGRES_USER" "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
gunzip -c backups/calorize-YYYYmmdd.sql.gz | docker compose -f docker-compose.prod.yml exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
docker compose -f docker-compose.prod.yml start app
```

Uploads and VAPID keys live in the `appdata` volume (`docker volume ls`, prefixed `calorize_`):

```bash
docker run --rm -v calorize_appdata:/data -v "$PWD":/backup alpine tar czf /backup/appdata-$(date +%F).tgz -C /data .
```

### Security headers and CSP

All security headers are set in `deploy/Caddyfile`. The Content-Security-Policy is currently **report-only**
(`Content-Security-Policy-Report-Only`), so nothing is blocked; browsers POST violations to `/api/csp-report`, which logs one
line per report. Watch them with:

```bash
cd /opt/calorize
docker compose -f docker-compose.prod.yml logs app | grep csp
```

Each line reads `csp violation directive=<directive> blocked=<url or inline/eval> document=<page>`. Reports caused by browser
extensions (`blocked=chrome-extension`, `moz-extension`, `safari-extension`) can be ignored.

To enforce the policy after about a week without unexpected reports, edit `deploy/Caddyfile` and rename the header
`Content-Security-Policy-Report-Only` to `Content-Security-Policy` (keep the value, including `report-uri`), then
commit and run the Deploy workflow (it copies the Caddyfile to the server), then on the server run
`docker compose -f docker-compose.prod.yml restart caddy` so Caddy re-reads the file (Compose does not notice a changed bind-mounted file). Roll back by renaming it back. When the app starts
loading something new (another script host, image host, inline style), add it to the policy first.

### Google Sign-In

Set `GOOGLE_CLIENT_ID` in `/opt/calorize/.env` (then `docker compose -f docker-compose.prod.yml up -d`) and add
`https://<DOMAIN>` to the OAuth client's **Authorised JavaScript origins** in Google Cloud Console.

For the OAuth consent screen (Branding page) use the application homepage `https://<DOMAIN>/` and the privacy policy
`https://<DOMAIN>/privacy` (a public page served by the SPA, no login needed).

### Cost

Create an Azure **budget alert** (Cost Management > Budgets) well below your credit, for example $5 per month, and
check the credit balance in the Azure for Students page. Deallocate the VM when you do not need it; a static public
IP keeps a small charge while the VM is stopped.

## Configuration reference

Variables read from `.env` (the app and `docker-compose.yml` share them):

| Variable | Description |
|---|---|
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Credentials the `db` container is initialised with. Changing them later does not change an existing volume |
| `DATABASE_URL` | `postgresql+psycopg://USER:PASSWORD@db:5432/DB`. URL-encode special characters in the password |
| `SECRET_KEY` | Signs session JWTs and derives the key encrypting users' AI provider keys. Changing it logs everyone out and makes stored AI keys unreadable |
| `COOKIE_SECURE` | Must be `true` in production |
| `CORS_ORIGINS` | Allowed origins; the bundled frontend is same-origin, so this rarely matters |
| `GOOGLE_CLIENT_ID` | Enables Google Sign-In |
| `VAPID_SUBJECT`, `VAPID_PRIVATE_KEY`, `VAPID_PUBLIC_KEY` | Web Push. Keys are generated into `data/vapid.json` when empty |
| `FORWARDED_ALLOW_IPS` | Proxies whose `X-Forwarded-*` headers uvicorn trusts. `*` is acceptable in production because the app port is not published, only Caddy reaches it |
| `DOMAIN` | Production only: hostname Caddy serves and requests a certificate for |
| `REDIRECT_DOMAINS` | Production only, optional: other hostnames (space separated) that permanently redirect to `DOMAIN`, e.g. the Azure `*.cloudapp.azure.com` name after moving to a custom domain |
| `IMAGE_TAG` | Production only: managed by `release.sh` |

## Local or self-hosted use

`docker-compose.yml` builds the image from the checkout and publishes the app on `127.0.0.1:8000`:

```bash
cp .env.example .env     # set POSTGRES_PASSWORD, DATABASE_URL, SECRET_KEY, CORS_ORIGINS
docker compose up -d --build
curl -s http://127.0.0.1:8000/api/health
```

Put your own HTTPS reverse proxy in front (camera scanning, Web Push and the PWA need a secure context). To upgrade:
`git pull && docker compose up -d --build`, after taking a `pg_dump`.

The PostgreSQL port is never published in either stack.
