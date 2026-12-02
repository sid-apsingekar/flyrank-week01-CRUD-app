# Task & Auth API

A FastAPI task CRUD API backed by PostgreSQL in Docker, extended with **Supabase Auth** (sign up, log in, log out, JWT verification, protected routes) and interactive **Swagger UI** Bearer authentication.

## Install and run

### Option A: Docker Compose (Tasks + Auth)

**Requirements:** Docker Desktop (or a compatible container runtime).

1. Copy the example environment file and fill in your Supabase keys:
   ```bash
   cp .env.example .env
   ```
2. Start the full stack:
   ```bash
   docker compose up
   ```
3. Open Swagger UI at `http://localhost:8000/docs`.

### Option B: Local Python (standalone)

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Start the API with a single command:

```bash
uvicorn main:app --reload
```

## Environment variables

Configure `.env` (git-ignored; never commit real keys) using `.env.example`:

```env
DATABASE_URL=postgresql://postgres:your_password@db:5432/tasks
SUPABASE_URL=https://your-project-ref.supabase.co
SUPABASE_KEY=your_anon_key
PORT=8000
```

- **Supabase setup:** Create a free project at [supabase.com](https://supabase.com), copy the base **Project URL** (without `/rest/v1/`) and **anon public key** from **Project Settings → API** (never use `service_role`). For local testing, turn **Confirm email** off under **Authentication → Sign In / Providers → Email**.

## API Reference

| Method | Path | Purpose | Auth Required | Success | Errors |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/` | API info | No | `200` | — |
| `GET` | `/health` | Health check | No | `200` | — |
| `GET` | `/tasks` | List all tasks | No | `200` | — |
| `GET` | `/tasks/{task_id}` | Get a task by ID | No | `200` | `404` |
| `POST` | `/tasks` | Create a new task | No | `201` | `400` |
| `PUT` | `/tasks/{task_id}` | Update a task | No | `200` | `400`, `404` |
| `DELETE` | `/tasks/{task_id}` | Delete a task | No | `204` | `404` |
| `POST` | `/auth/signup` | Create a new user account | No | `201` | `400` |
| `POST` | `/auth/login` | Authenticate & return JWT tokens | No | `200` | `400`, `401` |
| `POST` | `/auth/logout` | End the user's session | `Authorization: Bearer <token>` | `204` | `401` |
| `GET` | `/public/info` | Read public information | No | `200` | — |
| `GET` | `/protected/profile` | Read authenticated user metadata (`id`, `email`, `created_at`) | `Authorization: Bearer <token>` | `200` | `401` |
| `GET` | `/protected/dashboard` | Protected dashboard (reuses auth guard) | `Authorization: Bearer <token>` | `200` | `401` |

## Verify Auth Flow (`curl`)

```bash
# 1. Public route -> 200
curl -i http://localhost:8000/public/info

# 2. Protected route without token -> 401
curl -i http://localhost:8000/protected/profile

# 3. Sign up -> 201
curl -i -X POST http://localhost:8000/auth/signup \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"password123"}'

# 4. Log in -> 200 (copy access_token)
curl -i -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"password123"}'

# 5. Access protected route -> 200
curl -i http://localhost:8000/protected/profile \
  -H "Authorization: Bearer <ACCESS_TOKEN>"

# 6. Log out -> 204
curl -i -X POST http://localhost:8000/auth/logout \
  -H "Authorization: Bearer <ACCESS_TOKEN>"
```

## Swagger UI

Click **Authorize** in `/docs`, paste the `access_token` from `POST /auth/login`, and test protected endpoints directly from the browser.

![Swagger UI with Bearer Auth](images/swagger-ui-auth.png)

## Run tests

```bash
pytest -v
```

## Database (PostgreSQL in Docker)

- **Why PostgreSQL in Docker:** Postgres is a production-grade relational database, unlike SQLite or in-memory storage. Running it in Docker avoids manual installation and keeps the environment consistent.
- **Why the `db` service name matters:** inside Docker Compose, the API container connects to Postgres using the service name `db`, not `localhost`.

![Postgres tasks table](images/pg-table-screenshot.svg)
