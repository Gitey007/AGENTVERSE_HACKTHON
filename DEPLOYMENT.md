# DEPLOYMENT & PRODUCTION HOSTING STRATEGY
**Project:** The Certificate Agent (HackIndia PS-01)

This guide documents production hardening, host-neutral deployment architectures, public HTTPS configuration for QR codes, database persistence, and our hybrid pre-rendered bundle delivery.

---

> [!CAUTION] CRITICAL PRODUCTION SECURITY CHECKLIST
> Before running this application on any public server:
> 1. **Set a Strong Admin Password**: Set `ADMIN_SEED_PASSWORD=<your-admin-password>` in `.env`. The application refuses to start in production if the admin password matches a development placeholder.
> 2. **Set a Cryptographically Secure `SECRET_KEY`**: Set `SECRET_KEY` in `.env` to a 50+ character random string. The application **will refuse to start** if `SECRET_KEY` is missing or matches the dev default when `DEBUG=False`.
> 3. **Set a Secret `HMAC_SECRET_KEY`**: This seed validates certificate checksums. The application **refuses to start** if `HMAC_SECRET_KEY` matches the dev default when `DEBUG=False`.
> 4. **Configure `SITE_URL`**: Set `SITE_URL=https://your-domain.com` in `.env` so all generated QR codes, Open Graph tags (`og:image`, `og:url`), and LinkedIn share links point to your live public domain.
> 5. **Set `DEBUG=False`**: Never deploy with `DEBUG=True`.
> 6. **Configure `ALLOWED_HOSTS` & `CSRF_TRUSTED_ORIGINS`**: Explicitly set your domains (e.g. `your-domain.com,api.your-domain.com`). Wildcards are forbidden in production.

---

## 1. Hosting Architecture Options

### Option A: The Hybrid Architecture (Recommended for Low-Cost / Free Hosts)
In this mode, heavy Playwright Chromium and FFmpeg video rendering is performed **locally on your machine**, and pre-rendered export artifacts are packaged into a bundle and deployed to the host.

- **On your local machine**:
  ```bash
  # 1. Set production SITE_URL and HMAC_SECRET_KEY in local .env
  # 2. Issue your event certificates and pre-generate all media exports
  python manage.py render_exports --all --verbose
  
  # 3. Package database records and pre-rendered files into a deployable bundle
  python manage.py export_demo_bundle --output demo_bundle_hackindia.zip
  ```
- **On your production host**:
  ```bash
  # 1. Set RENDER_ENABLED=0 in production .env
  # 2. Deploy your code and upload demo_bundle_hackindia.zip
  python manage.py migrate
  python manage.py import_demo_bundle demo_bundle_hackindia.zip --overwrite
  ```
- **Result**: The production web service runs on minimal RAM (256 MB - 512 MB), uses standard Python without requiring headless Chromium or GPU drivers, serves pre-rendered 1080p PNGs, 16:9 PDFs, and < 3MB MP4s instantly from disk, and serves the live 60 FPS animated SVG web certificate at `/c/<id>/`.

---

### Option B: Full Containerized Rendering (Docker / VPS / Railway / Render)
If your host supports full containers (e.g. Railway, Render Docker, Fly.io, or VPS):
- Set `RENDER_ENABLED=1`.
- Ensure base image is `python:3.11-slim` with system font libraries.
- Run `playwright install --with-deps chromium`.
- Use a **single Gunicorn worker** for any rendering requests (`--workers 1 --threads 4`) or delegate export jobs to a background queue to ensure `RENDER_GLOBAL_LOCK` and `ID_LOCKS` prevent CPU/RAM starvation.

---

## 2. Database Persistence & Storage

- **PostgreSQL (Production Standard)**:
  - Configure `DATABASE_URL=postgres://user:password@hostname:5432/dbname`.
  - Django connects automatically using `dj-database-url` with connection pooling enabled (`conn_max_age=600`).
  - Supported cloud providers: Neon.tech, Supabase, Render Postgres, AWS RDS.
- **SQLite (Local Dev Only)**:
  - Ephemeral hosts (standard Render, Heroku) wipe SQLite files on restart. Only use SQLite locally or when mounting a persistent block storage volume.
- **Static Files with WhiteNoise**:
  - Configured with `whitenoise.storage.CompressedManifestStaticFilesStorage`.
  - Run `python manage.py collectstatic --noinput` during your build step. Static files (CSS, JS, fonts) are compressed and cached with long-expiry headers.

---

## 3. Public Health Check & Monitoring

A dedicated health check endpoint is available at `/healthz`:
```bash
curl -I https://your-domain.com/healthz
```
*HTTP 200 Response Payload:*
```json
{
  "status": "ok",
  "database": "ok",
  "render_enabled": false
}
```

---

## 4. HMAC Key Immutability Warning

> [!WARNING]
> **Changing `HMAC_SECRET_KEY` Invalidates Existing IDs**:
> The `HMAC_SECRET_KEY` is mathematically bound to every certificate ID format (`HI26-XXXX-YYYY`). If you change `HMAC_SECRET_KEY` after issuing certificates, previously printed physical certificates, saved links, and QR codes will fail checksum verification.
> **Rule**: Choose your production `HMAC_SECRET_KEY` once and persist it securely.
