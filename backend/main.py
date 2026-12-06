import os
import sqlite3
from contextlib import asynccontextmanager, closing, contextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Response, status
from fastapi import Path as PathParam
from pydantic import BaseModel, StrictBool, StringConstraints

from event import event_router, init_event

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "todos.sqlite3"
TodoId = Annotated[int, PathParam(ge=1, le=2**63 - 1)]


class TodoCreate(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class TodoUpdate(BaseModel):
    completed: StrictBool


class Todo(BaseModel):
    id: int
    title: str
    completed: bool


def create_app(db_path: Path) -> FastAPI:
    @contextmanager
    def database():
        with closing(sqlite3.connect(db_path)) as connection, connection:
            connection.row_factory = sqlite3.Row
            yield connection

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS todos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1))
                )
            """)
            init_event(connection)
        yield

    app = FastAPI(title="Daylist API", lifespan=lifespan)
    app.include_router(event_router(database))

    @app.get("/api/todos")
    def list_todos() -> list[Todo]:
        with database() as connection:
            rows = connection.execute(
                "SELECT id, title, completed FROM todos ORDER BY id"
            ).fetchall()
        return [Todo(**row) for row in rows]

    @app.post("/api/todos", status_code=status.HTTP_201_CREATED)
    def add_todo(todo: TodoCreate) -> Todo:
        with database() as connection:
            row = connection.execute(
                "INSERT INTO todos (title) VALUES (?) RETURNING id, title, completed",
                (todo.title,),
            ).fetchone()
        return Todo(**row)

    @app.patch("/api/todos/{todo_id}")
    def update_todo(todo_id: TodoId, update: TodoUpdate) -> Todo:
        with database() as connection:
            row = connection.execute(
                "UPDATE todos SET completed = ? WHERE id = ? RETURNING id, title, completed",
                (update.completed, todo_id),
            ).fetchone()
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Todo not found")
        return Todo(**row)

    @app.delete("/api/todos/{todo_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_todo(todo_id: TodoId) -> Response:
        with database() as connection:
            deleted = connection.execute("DELETE FROM todos WHERE id = ?", (todo_id,)).rowcount
        if not deleted:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Todo not found")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return app


app = create_app(Path(os.environ.get("TODO_DB_PATH", DEFAULT_DB_PATH)).expanduser().resolve())
