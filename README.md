# PSG Global Media

> **Giving Voice to the People, Reporting the Truth.** — *Inform • Inspire • Connect*

Full-featured Flask digital newsroom and broadcast media platform powered by **Neon PostgreSQL**, **Cloudflare R2** object storage, and **Vercel** deployment.

## Architecture & Features

- **Editorial Newsroom**: Rotating hero headlines with swipe & arrow controls, breaking news ticker, Latest News, Editor's Picks, Featured Stories, category desks (`News`, `Politics`, `Business`, `Entertainment`, `Sports`, `Blog`, `Videos`, `World`, `Technology`), full-text search, live-blog SSE coverage, likes, bookmarks, and reader comments.
- **Admin CMS**: Block-based story editor, revisions, editorial workflow (`draft` → `review` → `ready` → `published`), category management, user & role management, comment moderation, ad slot rotation, and drag-and-drop Media Library.
- **Database**: **Neon PostgreSQL** (serverless pooling with `pool_pre_ping`, `sslmode=require`, and SQLite fallback for local development/testing).
- **Image & Media Storage**: **Cloudflare R2** via S3-compatible `boto3` client with automatic Pillow EXIF orientation handling, max-width resizing, and WebP compression (with graceful local `/uploads/` fallback).
- **Deployment**: Ready for **Vercel** (`vercel.json` + `api/index.py`) and Gunicorn/Render (`wsgi.py`, `render.yaml`).

## Quick Start

```bash
pip install -r requirements.txt
cp .env.example .env
# Fill in DATABASE_URL (Neon) and R2_* credentials in .env

flask db upgrade
flask seed-categories
flask create-admin
python run.py
```

## Required Environment Variables (Vercel / Production)

| Variable | Description |
| --- | --- |
| `SECRET_KEY` | Strong random Flask session secret |
| `DATABASE_URL` | Neon PostgreSQL connection URI (`postgresql://...?sslmode=require`) |
| `R2_ACCOUNT_ID` | Cloudflare Account ID |
| `R2_ACCESS_KEY_ID` | Cloudflare R2 S3 Access Key ID |
| `R2_SECRET_ACCESS_KEY` | Cloudflare R2 S3 Secret Access Key |
| `R2_BUCKET_NAME` | Cloudflare R2 bucket name |
| `R2_PUBLIC_URL` | Public bucket base URL (`https://pub-xxx.r2.dev` or custom domain) |
| `SITE_URL` | Public Vercel / custom domain URL |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | Optional Google OAuth credentials |