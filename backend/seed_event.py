"""Import the DataCon planning workbook once into the local Daylist database."""

import argparse
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from event import init_event, insert_record, merge_attendance_targets
from event_schema import clean_record
from main import DEFAULT_DB_PATH

SOURCE = "datacon-2027-workbook"
TASK_COLUMNS = ("week", "week_dates", "workstream", "title", "action", "due",
                "priority", "owner_ids", "status", "notes")
OTHER_SHEETS = (
    ("Budget", "budget", ("type", "category", "title", "planned", "actual", "due",
                          "owner_ids", "status", "notes")),
    ("Sponsors", "sponsors", ("title", "industry", "source", "contact", "channel", "proposal",
                              "potential", "stage", "follow_up", "owner_ids", "notes")),
    ("Speaker Tracker", "speakers", ("title", "source", "announced", "participation", "topic", "photo",
                                     "bio", "slides", "travel", "contact", "owner_ids", "due", "notes")),
    ("Critical Decisions", "decisions", ("due", "title", "recommended", "dependency", "owner_ids",
                                         "status", "outcome", "follow_up")),
    ("Post Event", "post", ("due", "workstream", "title", "action", "owner_ids", "status")),
)
TICKET_COLUMNS = ("title", "date", "target", "paid", "students", "complimentary",
                  None, None, "response", "notes")
TARGET_KEYS = ("attendees_min", "attendees_stretch", "student_allocation", "paid_min", "paid_stretch")
HEADERS = {
    "Weekly Agenda": ("D3", "Meeting agenda / decision"),
    "Ticket KPIs": ("B4", "Checkpoint"),
    "Budget": ("C3", "Line item"),
    "Sponsors": ("A3", "Company"),
    "Speaker Tracker": ("A3", "Slot / speaker"),
    "Critical Decisions": ("B3", "Decision / approval"),
    "Post Event": ("C3", "Follow-up task"),
    "Overview": ("A4", "Minimum attendees"),
}


def cell_value(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


class WorkbookImport:
    def __init__(self, connection):
        self.connection = connection
        self.owners = dict(connection.execute("SELECT name_key, id FROM event_owners"))

    def owner_ids(self, cell):
        names = (name.strip() for name in re.split(r"[,;&]", cell or ""))
        ids = []
        for name in filter(None, names):
            key = name.casefold()
            if key not in self.owners:
                cursor = self.connection.execute(
                    "INSERT INTO event_owners (name, name_key) VALUES (?, ?)", (name, key),
                )
                self.owners[key] = cursor.lastrowid
            ids.append(self.owners[key])
        return ids

    def add(self, area, data, location):
        if "owner_ids" in data:
            data["owner_ids"] = self.owner_ids(data["owner_ids"])
        try:
            cleaned = clean_record(area, data, set(self.owners.values()))
        except ValueError as error:
            raise ValueError(f"{location}: {error}") from error
        insert_record(self.connection, area, cleaned)

    def rows(self, sheet, area, columns, first_row=4):
        for row_number, cells in enumerate(
            sheet.iter_rows(min_row=first_row, max_col=len(columns), values_only=True), first_row,
        ):
            data = {key: cell_value(value) for key, value in zip(columns, cells) if key is not None}
            if not any(value is not None for value in data.values()):
                continue
            if area == "tickets" and data["title"] == "TARGETS":
                # Display the numeric targets from Overview and keep the additional planning note.
                if data["response"]:
                    self.add("ticket_notes", {"title": data["response"]}, f"{sheet.title} row {row_number}")
                continue
            if area == "weekly" and not any(data[key] for key in ("workstream", "action", "due", "status")):
                week = data["week"]
                if week or data["title"]:
                    context = {"title": data["title"] or week, "week": re.sub(r"^Week ", "W", week or "")}
                    insert_record(self.connection, area, context, kind="context")
                continue
            self.add(area, data, f"{sheet.title} row {row_number}")

    def overview(self, sheet):
        targets = {key: cell_value(sheet.cell(row, 2).value) for row, key in enumerate(TARGET_KEYS, 4)}
        try:
            defaults = clean_record("targets", targets, set())
        except ValueError as error:
            raise ValueError(f"{sheet.title}: {error}") from error
        merge_attendance_targets(self.connection, defaults)
        for row in range(26, 29):
            duration, title = (sheet.cell(row, col).value for col in (1, 2))
            match = re.fullmatch(r"(\d+) min", str(duration))
            if not match:
                raise ValueError(f"{sheet.title} row {row}: expected a duration in minutes.")
            self.add("meeting", {"title": title, "minutes": int(match[1])}, f"{sheet.title} row {row}")
        for row, (note,) in enumerate(sheet.iter_rows(min_row=32, max_col=1, values_only=True), 32):
            if note:
                self.add("assumptions", {"title": note}, f"{sheet.title} row {row}")


def import_workbook(db_path, workbook_path):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        init_event(connection)
        if connection.execute("SELECT 1 FROM event_imports WHERE source = ?", (SOURCE,)).fetchone():
            return False

        book = load_workbook(workbook_path, data_only=True)
        try:
            for name, (cell, header) in HEADERS.items():
                if name not in book or book[name][cell].value != header:
                    raise ValueError(f"Expected the {name} sheet with its original column layout.")
            importer = WorkbookImport(connection)
            importer.rows(book["Weekly Agenda"], "weekly", TASK_COLUMNS)
            importer.rows(book["Ticket KPIs"], "tickets", TICKET_COLUMNS, first_row=5)
            for name, area, columns in OTHER_SHEETS:
                importer.rows(book[name], area, columns)
            importer.overview(book["Overview"])
            connection.execute("INSERT INTO event_imports (source) VALUES (?)", (SOURCE,))
        finally:
            book.close()
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--db", type=Path, default=Path(os.environ.get("TODO_DB_PATH", DEFAULT_DB_PATH)))
    args = parser.parse_args()
    try:
        imported = import_workbook(args.db.expanduser().resolve(), args.workbook.expanduser())
    except (ValueError, OSError, BadZipFile, InvalidFileException, sqlite3.Error) as error:
        parser.exit(1, f"Import failed: {error}\n")
    print("Imported the workbook." if imported else "This database already has the workbook import.")


if __name__ == "__main__":
    main()
