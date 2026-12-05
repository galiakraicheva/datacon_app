# Daylist

Daylist is a single-user todo app. Add todos, mark them complete, reopen them,
and delete them from a single list. A FastAPI backend stores todos in SQLite.
The Next.js frontend sends requests to that API through a same-origin rewrite.

## Run locally

Install uv, Bun, and Node.js 20.9 or later. uv can install Python 3.15 for you.
Run the backend and frontend in separate terminals from the repository root.

**Backend**

```sh
cd backend
uv sync --locked
uv run --locked uvicorn main:app --reload
```

**Frontend**

```sh
cd frontend
bun install --frozen-lockfile
bun run dev
```

Open [Daylist](http://127.0.0.1:3000). The frontend development and production
start commands both bind to IPv4 loopback. The default backend URL is
`http://127.0.0.1:8000`. Set `TODO_API_ORIGIN` for the frontend before starting
the development server or running a production build if that URL changes.

SQLite creates `backend/data/todos.sqlite3` on first startup. Keep that file
to retain todos between restarts. To store it elsewhere, set `TODO_DB_PATH`
for the backend to an absolute path on a writable volume.

## API

| Method | Path | JSON request | Success |
| --- | --- | --- | --- |
| GET | `/api/todos` | | 200 with todos in creation order |
| POST | `/api/todos` | `{"title":"Buy milk"}` | 201 with the new todo |
| PATCH | `/api/todos/{id}` | `{"completed":true}` | 200 with the updated todo |
| DELETE | `/api/todos/{id}` | | 204 with no body |

Each todo has a positive signed 64-bit integer `id`, a trimmed `title` of 1–200
characters, and a boolean `completed` flag. New todos start incomplete. The API
returns 404 for updates and deletes of missing todos and 422 for invalid input,
including IDs outside that range.

## Verify

- In `backend/`, run `uv run --locked python -m unittest -v`.
- In `frontend/`, run `bun run typecheck` and `bun run build`.
- In the browser, create and complete a todo, restart the backend, then reload
  and check that it stays complete. Reopen it, delete it, and reload again to
  confirm the deletion persists.
