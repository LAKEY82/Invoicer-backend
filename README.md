<p align="center">
  <br/>
  <img src="https://img.shields.io/badge/Python-3.11+-blue.svg?style=for-the-badge&logo=python&logoColor=000000&labelColor=ececec&color=3F51B5" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/FastAPI-0.165-blue.svg?style=for-the-badge&logo=fastapi&logoColor=000000&labelColor=ececec&color=3F51B5" alt="FastAPI">
  <img src="https://img.shields.io/badge/MongoDB-data-blue.svg?style=for-the-badge&logo=mongodb&logoColor=000000&labelColor=ececec&color=3F51B5" alt="MongoDB">
  <img src="https://img.shields.io/badge/Supabase-storage-blue.svg?style=for-the-badge&logo=supabase&logoColor=000000&labelColor=ececec&color=3F51B5" alt="Supabase Storage">
  <br/>
  <br/>
</p>

<h1 align="center">Invoicer — Backend</h1>
<h3 align="center">AI invoice extraction API: upload any invoice file, get clean structured data back</h3>
<br/>
<img src="docs/dashboard.png" title="Invoicer dashboard (frontend)" alt="Invoicer dashboard">
<p align="center"><sub>The <a href="https://github.com/LAKEY82/invoicer-frontend">Invoicer frontend</a> running on this API.</sub></p>
<br/>

> [!WARNING]
> ⚠️ Never commit your `.env` file. It holds your OpenRouter key, MongoDB URI, Supabase **secret** key and JWT secret. Only `.env.example` belongs in git.

> [!NOTE]
> This is the API only. The web app (dashboard, uploads, invoice viewer) lives in **[invoicer-frontend](https://github.com/LAKEY82/invoicer-frontend)**. Interactive API docs are served at `http://localhost:8000/docs` once the server is running.

## Links

- [How it works](#how-it-works)
- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running](#running)
- [Using the API](#using-the-api)
- [API reference](#api-reference)
- [Data model](#data-model)
- [Project structure](#project-structure)
- [Troubleshooting](#troubleshooting)

## How it works

```
 file upload ──► document reader ──► AI vision model ──► validated JSON
 (any type)      (pages → images,     (OpenRouter)        (supplier, items,
                  office → text)                           totals, …)
                                                               │
        ┌──────────────────────────────────────────────────────┤
        ▼                                                      ▼
 Supabase Storage                                         MongoDB
 original file (private bucket,                           invoice data + users,
 signed links only)                                       every invoice owned by a user
```

1. The user signs in and uploads one or more files to `POST /api/v1/invoices/extract`.
2. The **document reader** detects the type from the file's *contents* (no extension needed). PDFs and images become page images; Word, Excel and text files become text.
3. The pages/text go to an **OpenRouter** vision model in JSON mode, and the reply is validated against a strict Pydantic schema.
4. The **original file** is stored in a private **Supabase Storage** bucket; the **extracted data** is stored in **MongoDB**, linked to the user who uploaded it.
5. The dashboard endpoint (`/invoices/stats`) turns a user's invoices into income totals by year, month, day and supplier.

## Features

| Feature                                                            | Status |
| :----------------------------------------------------------------- | ------ |
| Upload invoices as files (multipart, several at once)              | Yes    |
| Any file type: PDF, JPG/PNG/WEBP/GIF/BMP/TIFF, iPhone HEIC, DOCX, XLSX, TXT/CSV/JSON/XML/HTML/EML | Yes |
| Type detected from content, not the file extension                 | Yes    |
| AI extraction of supplier, invoice details, line items and totals  | Yes    |
| Strict JSON schema validation of the AI output                     | Yes    |
| User accounts with JWT auth (Argon2 password hashing)              | Yes    |
| Every invoice belongs to the user who uploaded it                  | Yes    |
| Invoice data in MongoDB, original files in Supabase Storage        | Yes    |
| Private bucket, short-lived signed links to view/download originals | Yes   |
| Deleting an invoice also deletes its stored file                   | Yes    |
| Income statistics: total, average, per year / month / day / supplier | Yes  |
| Multi-currency safe (amounts are never added across currencies)    | Yes    |
| Swagger UI with a working file picker and "Authorize" button       | Yes    |
| CORS configured for the frontend                                   | Yes    |
| Health check reporting database and storage status                 | Yes    |

## Requirements

| Tool             | Version / notes                                                        |
| :--------------- | :--------------------------------------------------------------------- |
| Python           | 3.11 or newer                                                          |
| MongoDB          | Local MongoDB 6+ or a free MongoDB Atlas cluster                       |
| Supabase project | Any plan. Only **Storage** is used, no tables needed                   |
| OpenRouter key   | [openrouter.ai/keys](https://openrouter.ai/keys), with a model that accepts images |

## Installation

```bash
git clone https://github.com/LAKEY82/Invoicer-backend.git
cd Invoicer-backend

# create and activate a virtual environment
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt

# create your config
cp .env.example .env        # Windows: copy .env.example .env
```

Then fill in `.env` (see [Configuration](#configuration)).

## Configuration

All settings are read from `.env` by [`app/core/config.py`](app/core/config.py). The server **refuses to start** if the OpenRouter key, the Supabase URL/key or a JWT secret of at least 32 characters is missing.

| Variable                      | Required | Default                                     | Description |
| :---------------------------- | :------: | :------------------------------------------ | :---------- |
| `OPENROUTER_API_KEY`          | ✅       | —                                           | OpenRouter API key |
| `AI_MODEL`                    |          | `openrouter/free`                           | OpenRouter model id; must support image input |
| `MONGODB_URI`                 |          | `mongodb://localhost:27017`                 | MongoDB connection string (local or Atlas) |
| `MONGODB_DB`                  |          | `invoice_ai`                                | Database name |
| `SUPABASE_URL`                | ✅       | —                                           | `https://<project-ref>.supabase.co` |
| `SUPABASE_KEY`                | ✅       | —                                           | Server-side **secret** key (`sb_secret_…` or legacy `service_role`) |
| `SUPABASE_BUCKET`             |          | `invoice-files`                             | Storage bucket; created as **private** on startup if missing |
| `JWT_SECRET_KEY`              | ✅       | —                                           | ≥ 32 characters, used to sign access tokens |
| `JWT_ALGORITHM`               |          | `HS256`                                     | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` |          | `60`                                        | Token lifetime |
| `FRONTEND_ORIGINS`            |          | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated origins allowed by CORS |

Generate a JWT secret:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### Supabase setup

Nothing to create by hand. On startup the API creates a **private** bucket called `SUPABASE_BUCKET` (15 MB file limit) if it does not exist. Files are saved as `<user_id>/<invoice_id>/<filename>` and can only be reached through signed links that the API hands out to the owner.

### MongoDB setup

Nothing to create by hand either. On startup the API creates the indexes it needs, including a **unique index on `users.email`**.

## Running

Run from the project root (the folder that contains `app/`):

```bash
uvicorn app.main:app --reload
```

| URL                                   | What                          |
| :------------------------------------ | :---------------------------- |
| http://localhost:8000/docs            | Swagger UI (try the API here) |
| http://localhost:8000/redoc           | ReDoc                         |
| http://localhost:8000/api/v1/health   | Health check                  |

The health check tells you whether MongoDB and Supabase Storage are reachable:

```json
{ "status": "healthy", "service": "invoice-ai-api", "database": "connected", "file_storage": "connected" }
```

## Using the API

### In Swagger UI

1. `POST /api/v1/auth/register` to create an account (or `/auth/login`).
2. Copy the `access_token` from the response.
3. Click **Authorize** (top right) and paste the token.
4. Open `POST /api/v1/invoices/extract`, click **Try it out**, then **Add string item** / **Choose File** for each invoice, and **Execute**.

### With curl

```bash
# 1. register (or use /auth/login with the same body minus "name")
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"name":"Jane","email":"jane@example.com","password":"a-strong-password"}'

TOKEN="paste access_token here"

# 2. extract one or more invoices
curl -X POST http://localhost:8000/api/v1/invoices/extract \
  -H "Authorization: Bearer $TOKEN" \
  -F "files=@invoice.pdf" \
  -F "files=@receipt.jpg"

# 3. income statistics for the dashboard
curl "http://localhost:8000/api/v1/invoices/stats?start=2026-01-01" \
  -H "Authorization: Bearer $TOKEN"
```

### Example extraction result

```json
[
  {
    "filename": "invoice.pdf",
    "status": "success",
    "invoice_id": "6650f1c2a9e4b2c3d4e5f678",
    "invoice_data": {
      "supplier": { "name": "Acme Supplies", "address": "1 Main St", "tax_id": null, "phone": null, "email": "billing@acme.example" },
      "invoice":  { "invoice_number": "INV-1042", "invoice_date": "2026-11-28", "due_date": "2026-12-28", "currency": "USD" },
      "items":    [ { "description": "Printer paper", "quantity": 10, "unit_price": 4.5, "total": 45.0 } ],
      "totals":   { "subtotal": 45.0, "tax": 4.5, "discount": null, "total": 49.5 }
    },
    "error": null
  }
]
```

Each file gets its own result, so one bad file does not fail the whole upload (`"status": "failed"` with an `error` message).

## API reference

All routes are under `/api/v1`. 🔒 = requires `Authorization: Bearer <token>`.

### Auth

| Method | Path             | Description |
| :----- | :--------------- | :---------- |
| POST   | `/auth/register` | Create an account. Body: `name`, `email`, `password`. Returns a token + user |
| POST   | `/auth/login`    | Log in. Body: `email`, `password`. Returns a token + user |
| GET    | `/auth/me` 🔒    | The signed-in user |

### Invoices

| Method | Path                         | Description |
| :----- | :--------------------------- | :---------- |
| GET    | `/health`                    | Service, database and file-storage status |
| POST   | `/invoices/extract` 🔒       | Multipart field `files` (one or many). Extracts, stores and returns each invoice |
| GET    | `/invoices` 🔒               | Your invoices, newest first. Query: `skip`, `limit` |
| GET    | `/invoices/stats` 🔒         | Income statistics. Query: `currency`, `start`, `end` (YYYY-MM-DD) |
| GET    | `/invoices/{id}` 🔒          | One invoice with its extracted data |
| GET    | `/invoices/{id}/file` 🔒     | Signed link (1 hour) to the original file. Query: `download=true` to force a download |
| DELETE | `/invoices/{id}` 🔒          | Delete the invoice and its stored file |

Users only ever see their own invoices: asking for someone else's id returns `404`.

### Statistics (`/invoices/stats`)

Returns, for **one currency** (default: the one you use most):

| Field            | Contents |
| :--------------- | :------- |
| `currencies`     | Every currency you have, with invoice count and total |
| `summary`        | `total`, `count`, `average`, first/last date, how many invoices had no total or no readable date |
| `this_month`     | Income so far this calendar month |
| `previous_month` | Last month's total, plus `to_date_total` for the same days (fair month-to-date comparison) |
| `monthly`        | One row per month in the range, empty months included as 0 |
| `daily`          | One row per day that has income |
| `yearly`         | One row per year |
| `top_suppliers`  | Top 8 suppliers by income, the rest grouped as "Other" |

Rules: an invoice is dated by its `invoice_date` when the AI could read it, otherwise by its upload day. Invoices without a total are counted but add nothing to income. Amounts in different currencies are never added together.

### Limits

| Limit                         | Value  |
| :---------------------------- | :----- |
| Max file size                 | 15 MB  |
| Pages sent to the AI per file | 10     |
| Image size sent to the AI     | 2000 px on the longest side |
| Text sent to the AI per file  | 30,000 characters |

## Data model

**MongoDB — `users`**

| Field           | Type     | Notes |
| :-------------- | :------- | :---- |
| `_id`           | ObjectId | |
| `name`, `email` | string   | `email` is unique |
| `password_hash` | string   | Argon2 |
| `created_at`, `updated_at` | datetime | |

**MongoDB — `invoices`**

| Field          | Type     | Notes |
| :------------- | :------- | :---- |
| `_id`          | ObjectId | the invoice id |
| `user_id`      | ObjectId | owner (indexed) |
| `filename`, `file_type`, `file_size`, `content_type` | | original file info |
| `file_sha256`  | string   | fingerprint of the original file |
| `file_path`    | string   | path in Supabase Storage, `null` if the upload failed |
| `invoice_data` | object   | supplier, invoice, items, totals (see example above) |
| `created_at`   | datetime | upload time |

**Supabase Storage — bucket `invoice-files` (private)**: `<user_id>/<invoice_id>/<filename>`

## Project structure

```
app/
├── main.py                    # FastAPI app, CORS, startup (indexes + bucket), Swagger file picker
├── api/
│   ├── routes.py              # /health and /invoices/* endpoints
│   └── auth_routes.py         # /auth/register, /auth/login, /auth/me
├── core/
│   ├── config.py              # settings from .env (+ startup checks)
│   └── security.py            # JWT verification, get_current_user dependency
├── database/
│   ├── mongodb.py             # shared MongoClient, collections, indexes
│   ├── invoice_repository.py  # invoice CRUD (always scoped to a user)
│   └── supabase_client.py     # Supabase client + bucket setup
├── processors/
│   └── document_reader.py     # any file -> page images and/or text
├── schemas/                   # Pydantic models (invoice, users, API responses)
└── services/
    ├── ai_extractor.py        # OpenRouter vision call + validation
    ├── auth_services.py       # password hashing, register / login, JWT creation
    ├── user_repository.py     # users collection
    ├── file_storage.py        # upload / delete / signed links in Supabase
    └── invoice_stats.py       # dashboard statistics
```

## Troubleshooting

| Problem | Fix |
| :------ | :-- |
| `ModuleNotFoundError: No module named 'app'` | Run `uvicorn` from the project root (the folder that contains `app/`), or add `--app-dir <path>` |
| `Activate.ps1 cannot be loaded` / not found | Make sure you are in the project folder; if blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once |
| `RuntimeError: ... is missing` on startup | A required value is empty in `.env` (see [Configuration](#configuration)) |
| Health shows `"database": "unavailable"` | MongoDB isn't running, or `MONGODB_URI` is wrong / your IP isn't allowed in Atlas |
| Health shows `"file_storage": "unavailable"` | Check `SUPABASE_URL` and that `SUPABASE_KEY` is the **secret** key |
| Browser shows a CORS error | Add the frontend's URL to `FRONTEND_ORIGINS` and restart |
| `401 Unauthorized` | Token missing or expired: log in again and re-authorize |
| "The original file is not stored for this invoice" | The data was saved, but the Supabase upload failed. Check the storage settings |
