# Production Deployment Guide — ReliefOps AI

This project is configured for **Neon (Lakebase Postgres + Neon Object Storage)**, a containerized **FastAPI + Gunicorn/Uvicorn** backend, and a static **React + Vite** operations console.

---

## 1. Provisioned Cloud Infrastructure (Neon)

- **Neon Project**: `reliefops-ai` (`shy-dust-32835539`, region `aws-us-east-2`, Postgres 17)
- **Branch**: `production` (`br-small-glade-be2rqr2q`)
- **Database**: `reliefops`
- **Object Storage Bucket**: `reliefops-media` (`private`, path-style S3 endpoint)

> [!IMPORTANT]
> Never commit `backend/.env` or paste live database passwords, `AUTH_SECRET_KEY`, `S3_SECRET_ACCESS_KEY`, or `NEXUS_API_KEY` into Git. Store them in your hosting provider's secret manager.

---

## 2. Backend Hosting (Render / Railway / Fly.io)

A production `Dockerfile`, `start.sh`, and `render.yaml` Blueprint are included:

- [backend/Dockerfile](file:///Users/laxyagaba/Documents/capestone/capestone/backend/Dockerfile): Python 3.13 slim image running as non-root `appuser` with `/health/live` healthcheck.
- [backend/start.sh](file:///Users/laxyagaba/Documents/capestone/capestone/backend/start.sh): Runs `alembic upgrade head`, runs idempotent `python -m app.cli bootstrap-admin`, and starts Gunicorn with `UvicornWorker`.
- [render.yaml](file:///Users/laxyagaba/Documents/capestone/capestone/render.yaml): Ready-to-import Blueprint for both the API service (`reliefops-api`) and static frontend (`reliefops-console`).

### Required Backend Environment Variables

| Variable | Production Value / Notes |
| --- | --- |
| `ENVIRONMENT` | `production` |
| `AUTO_CREATE_TABLES` | `false` (enforced on startup in production) |
| `DATABASE_URL` | Neon **pooled** URI (`-pooler`) for runtime queries |
| `DIRECT_DATABASE_URL` | Neon **direct** URI (no `-pooler`) for `alembic upgrade head` |
| `AUTH_SECRET_KEY` | Random 32+ byte secret (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) |
| `CORS_ORIGINS` | Exact frontend origin(s), e.g. `https://reliefops.vercel.app` (never `*`) |
| `MEDIA_STORAGE_BACKEND` | `s3` |
| `S3_BUCKET` | `reliefops-media` |
| `S3_ENDPOINT_URL` | Neon branch S3 endpoint (`https://<branch-id>.storage.c-9.us-east-2.aws.neon.tech`) |
| `S3_REGION` | `us-east-2` |
| `S3_ACCESS_KEY_ID` | Scoped Neon storage credential token ID |
| `S3_SECRET_ACCESS_KEY` | Scoped Neon storage S3 secret |
| `S3_FORCE_PATH_STYLE` | `true` |
| `NEXUS_API_KEY` | Verified Navigate Labs Nexus API key |
| `BOOTSTRAP_ADMIN_EMAIL` | Initial admin email (only used if no admin exists yet) |
| `BOOTSTRAP_ADMIN_PASSWORD` | Initial admin password (12–128 chars; remove or rotate after first login) |

### Production Safety Guards Built In
- Startup fails fast if `ENVIRONMENT=production` has `AUTO_CREATE_TABLES=true`, weak `AUTH_SECRET_KEY`, missing/wildcard `CORS_ORIGINS`, or incomplete S3 credentials when `MEDIA_STORAGE_BACKEND=s3`.
- Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store` on `/api/v1/*`, and `Strict-Transport-Security` in production).
- Sliding-window rate limiting on `/api/v1/auth/login` (`AUTH_RATE_LIMIT_PER_MINUTE=20`) and general API endpoints (`API_RATE_LIMIT_PER_MINUTE=240`).
- `/health/ready` verifies both Postgres (`SELECT 1`) and S3 bucket access (`HeadBucket`).

---

## 3. Frontend Hosting (Vercel / Netlify / Cloudflare Pages / Render Static)

SPA routing and security headers are pre-configured in:
- [frontend/vercel.json](file:///Users/laxyagaba/Documents/capestone/capestone/frontend/vercel.json)
- [frontend/netlify.toml](file:///Users/laxyagaba/Documents/capestone/capestone/frontend/netlify.toml)
- [frontend/public/_redirects](file:///Users/laxyagaba/Documents/capestone/capestone/frontend/public/_redirects)

### Build Settings
- **Root directory**: `frontend`
- **Build command**: `npm ci && npm run build`
- **Output directory**: `dist`
- **Environment variable**: `VITE_API_BASE_URL=https://<your-api-domain>/api/v1`

---

## 4. Verification & Post-Deploy Checklist

1. Verify backend health: `GET https://<api-domain>/health/ready` returns `{"status":"ready","database":"connected","storage":"s3"}`.
2. Sign in on the frontend with the bootstrapped admin account, then add coordinator/viewer accounts and optionally seed demo resources if demonstrating.
3. Remove `BOOTSTRAP_ADMIN_PASSWORD` from host environment variables once the first admin account is verified.
4. Set `NEXUS_API_KEY` and test text normalization, duplicate detection, vision, and TTS endpoints against live Nexus credits.

