import json
import sqlite3
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints

from event_schema import FIELDS, MAX_ID, clean_record

Area = Literal[
    "weekly", "post", "tickets", "budget", "sponsors", "speakers", "decisions",
    "targets", "meeting", "assumptions", "ticket_notes",
]
RecordId = Annotated[int, Path(ge=1, le=MAX_ID)]


class Completion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    completed: StrictBool


class RecordChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")
    changes: dict


class OwnerName(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def init_event(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS event_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            area TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'record',
            data TEXT NOT NULL,
            previous_status TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS event_records_area_id ON event_records (area, id)
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS event_owners (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            name_key TEXT NOT NULL UNIQUE
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS event_imports (source TEXT PRIMARY KEY)
    """)
    merge_attendance_targets(connection)
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS event_one_target ON event_records (area) WHERE area = 'targets'
    """)


def insert_record(connection, area, data, kind="record"):
    connection.execute(
        "INSERT INTO event_records (area, kind, data) VALUES (?, ?, ?)",
        (area, kind, json.dumps(data, ensure_ascii=False)),
    )


def merge_attendance_targets(connection, defaults=None):
    rows = connection.execute(
        "SELECT id, data FROM event_records WHERE area = 'targets' ORDER BY id",
    ).fetchall()
    if not rows:
        if defaults is not None:
            insert_record(connection, "targets", defaults)
        return
    if len(rows) == 1 and defaults is None:
        return

    # Earlier rows contain pre-import entries and take precedence over seeded values.
    values = dict(defaults or {})
    for _, data in reversed(rows):
        for key, value in json.loads(data).items():
            if value is not None or key not in values:
                values[key] = value
    target_id = rows[0][0]
    connection.execute(
        "UPDATE event_records SET data = ? WHERE id = ?", (json.dumps(values), target_id),
    )
    if len(rows) > 1:
        connection.execute("DELETE FROM event_records WHERE area = 'targets' AND id != ?", (target_id,))


def checkpoint(data):
    actuals = [data[key] for key in ("paid", "students", "complimentary") if data[key] is not None]
    paid, target = data["paid"], data["target"]
    return {
        "issued": sum(actuals) if actuals else None,
        "paid_gap": paid - target if paid is not None and target is not None else None,
    }


def snapshot(connection):
    records = {area: [] for area in FIELDS}
    for row in connection.execute("SELECT id, area, kind, data FROM event_records ORDER BY id"):
        data = json.loads(row["data"])
        record = {"id": row["id"], "kind": row["kind"], "data": data}
        if row["area"] == "tickets":
            record["computed"] = checkpoint(data)
        records[row["area"]].append(record)

    tasks = [record["data"] for record in records["weekly"] if record["kind"] == "record"]
    done = sum(task["status"] == "Done" for task in tasks)
    task_summary = {
        "total": len(tasks),
        "done": done,
        "blocked": sum(task["status"] == "Blocked" for task in tasks),
        "critical_open": sum(task["priority"] == "Critical" and task["status"] != "Done" for task in tasks),
        "completion_percent": 100 * done / len(tasks) if tasks else 0,
    }

    attendance = {}
    for key in ("paid", "students", "complimentary"):
        values = (record["data"][key] for record in records["tickets"])
        attendance[key] = max((value for value in values if value is not None), default=0)
    attendance["issued"] = sum(attendance.values())
    minimum = records["targets"][0]["data"]["paid_min"] if records["targets"] else None
    attendance["remaining_paid"] = None if minimum is None else max(0, minimum - attendance["paid"])

    budget = {}
    for column in ("planned", "actual"):
        totals = {"Income": Decimal(0), "Expense": Decimal(0)}
        for record in records["budget"]:
            data = record["data"]
            if data[column] is not None:
                totals[data["type"]] += Decimal(data[column])
        budget[f"{column}_income"] = f'{totals["Income"]:.2f}'
        budget[f"{column}_expense"] = f'{totals["Expense"]:.2f}'
        budget[f"{column}_net"] = f'{totals["Income"] - totals["Expense"]:.2f}'

    owners = [dict(row) for row in connection.execute("SELECT id, name FROM event_owners ORDER BY id")]
    return {
        "records": records,
        "owners": owners,
        "summary": {"tasks": task_summary, "attendance": attendance, "budget": budget},
    }


def get_record(connection, area, record_id):
    row = connection.execute(
        "SELECT data, previous_status FROM event_records WHERE area = ? AND id = ? AND kind = 'record'",
        (area, record_id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Record not found.")
    return json.loads(row["data"]), row["previous_status"]


def store_record(connection, record_id, original, data, previous):
    old_status = original.get("status")
    new_status = data.get("status")
    if old_status != new_status:
        previous = json.dumps(old_status) if new_status == "Done" else None
    connection.execute(
        "UPDATE event_records SET data = ?, previous_status = ? WHERE id = ?",
        (json.dumps(data, ensure_ascii=False), previous, record_id),
    )


def validated_record(connection, area, body):
    owner_ids = {row["id"] for row in connection.execute("SELECT id FROM event_owners")}
    try:
        return clean_record(area, body, owner_ids)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


def event_router(database):
    router = APIRouter(prefix="/api/event", tags=["event"])

    @router.get("")
    def get_event():
        with database() as connection:
            connection.execute("BEGIN")
            return {"fields": FIELDS, **snapshot(connection)}

    @router.post("/records/{area}", status_code=201)
    def create_record(area: Area, body: dict):
        with database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if area == "targets" and connection.execute(
                "SELECT 1 FROM event_records WHERE area = 'targets'"
            ).fetchone():
                raise HTTPException(409, "Attendance targets already exist.")
            insert_record(connection, area, validated_record(connection, area, body))
            return snapshot(connection)

    @router.put("/records/{area}/{record_id}")
    def edit_record(area: Area, record_id: RecordId, body: dict):
        with database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            original, previous = get_record(connection, area, record_id)
            data = validated_record(connection, area, body)
            store_record(connection, record_id, original, data, previous)
            return snapshot(connection)

    @router.patch("/records/{area}/{record_id}")
    def patch_record(area: Area, record_id: RecordId, body: Completion | RecordChanges):
        if isinstance(body, Completion) and area not in ("weekly", "post"):
            raise HTTPException(422, "Only tasks can be completed or reopened.")
        with database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            original, previous = get_record(connection, area, record_id)
            if isinstance(body, RecordChanges):
                data = validated_record(connection, area, original | body.changes)
                store_record(connection, record_id, original, data, previous)
            elif (original["status"] == "Done") != body.completed:
                if body.completed:
                    new_status = "Done"
                else:
                    new_status = json.loads(previous) if previous is not None else "Not started"
                store_record(connection, record_id, original, original | {"status": new_status}, previous)
            return snapshot(connection)

    @router.delete("/records/{area}/{record_id}")
    def delete_record(area: Area, record_id: RecordId):
        with database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            get_record(connection, area, record_id)
            connection.execute("DELETE FROM event_records WHERE id = ?", (record_id,))
            return snapshot(connection)

    @router.post("/owners", status_code=201)
    def create_owner(owner: OwnerName):
        with database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                connection.execute(
                    "INSERT INTO event_owners (name, name_key) VALUES (?, ?)",
                    (owner.name, owner.name.casefold()),
                )
            except sqlite3.IntegrityError as error:
                raise HTTPException(409, "That owner already exists.") from error
            return snapshot(connection)

    @router.put("/owners/{owner_id}")
    def rename_owner(owner_id: RecordId, owner: OwnerName):
        with database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                updated = connection.execute(
                    "UPDATE event_owners SET name = ?, name_key = ? WHERE id = ?",
                    (owner.name, owner.name.casefold(), owner_id),
                ).rowcount
            except sqlite3.IntegrityError as error:
                raise HTTPException(409, "That owner already exists.") from error
            if not updated:
                raise HTTPException(404, "Owner not found.")
            return snapshot(connection)

    return router
