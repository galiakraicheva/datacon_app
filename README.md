# Daylist for DataCon 2027

Daylist tracks the conference workbook in eight editable views. The overview
summarizes weekly tasks, passes issued and the cash budget. The original
personal todo list is available at `/todos`.

## Run locally

Install uv, Bun and Node.js 20.9 or later. uv can install Python 3.15 for you.

**Backend**

```sh
cd backend
uv sync --locked
uv run --locked python -m seed_event "/path/to/your/private-workbook.xlsx"
uv run --locked uvicorn main:app --reload
```

The import is optional for an empty workspace. Run it once per database with
the original workbook layout. Keep the workbook outside the repository. The
import and its completion marker are saved in one transaction. Running the
command again against the same database leaves your edits and deletions in place.
If you enter attendance targets before the import, the workbook fills the empty
target fields and keeps the values you entered.

SQLite stores data in `backend/data/todos.sqlite3` by default. Keep that file
between restarts. To store it elsewhere, set `TODO_DB_PATH` to an absolute path
on a writable volume before importing and starting the backend. You can also
pass `--db /path/to/data.sqlite3` to the import command. The importer adds event
data to the existing database while preserving personal todos.

**Frontend**

In a second terminal from the repository root:

```sh
cd frontend
bun install --frozen-lockfile
bun run dev
```

Open [the planning workspace](http://127.0.0.1:3000). Both servers bind to IPv4
loopback by default. Set `TODO_API_ORIGIN` before starting or building the
frontend to change the backend origin from `http://127.0.0.1:8000`.

### Using the workspace

- Use **Manage owners** to add names or rename an existing owner. You can
  assign multiple owners to a record from its editor.
- Weekly Agenda and Post Event each support task filters, including overdue
  tasks and tasks due on a selected date. Completing and reopening a task
  restores its previous status when one was recorded.
- Ticket checkpoints use cumulative actuals. The overview uses the highest
  reported count in each pass category. Blank amounts and checkpoint inputs
  remain blank in their records.
- Budget totals use the planned and actual amounts in the Income and Expense
  lines. The net is income minus expenses.

## API

The frontend proxies `/api/event` and `/api/todos` to FastAPI. Visit
[the OpenAPI documentation](http://127.0.0.1:8000/docs) while the backend is
running. The original todo endpoints and response fields remain available.

## Verify

- In `backend/`, run `uv run --locked python -m unittest -v`. The import tests
  generate a synthetic workbook and use a temporary SQLite database.
- In `frontend/`, run `bun run typecheck` and `bun run build`.
