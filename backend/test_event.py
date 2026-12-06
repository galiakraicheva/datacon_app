import json
import sqlite3
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from openpyxl import Workbook

from main import create_app
from seed_event import import_workbook


def synthetic_workbook(path, *, broken=False):
    book = Workbook()
    book.remove(book.active)
    sheets = {
        "Weekly Agenda": [
            ["W1", "3–9 May", "Logistics", "Book room", "Signed agreement", date(2030, 5, 6),
             "Critical", "Avery & Robin", "In progress", "Check capacity"],
            ["Week 2"],
            ["W2", None, None, "Rehearsal planning"],
            ["W2", None, "Program", "Write schedule", "Publish schedule", None, "High", None, "Done"],
        ],
        "Ticket KPIs": [
            ["Baseline", date(2030, 5, 6), 15, 10, 0, None, "=SUM(D5:F5)", "=D5-C5"],
            ["W1", date(2030, 5, 10), 25, 9, 6, 2],
            ["W2", date(2030, 5, 17), 40],
        ],
        "Budget": [
            ["Income", "Sales", "Door sales", 100.10],
            ["Expense", "Venue", "Room rental", None, 25.25],
        ],
        "Sponsors": [["Example Cooperative", "Retail", "Referral", "Coordinator", "example.test",
                      "Event table", None, "Decision pending", date(2030, 5, 6)]],
        "Speaker Tracker": [["Demo talk", "Proposal", "No", "Pending", "Topic", "Received", "Missing",
                             "Requested", "By rail", "example.test", None, date(2030, 5, 6), "Call"]],
        "Critical Decisions": [[date(2030, 5, 6), "Approve room", "Room A", "Quote", None, "Open",
                                None, "Call venue"]],
        "Post Event": [[date(2030, 5, 22), "Finance", "Close ledger", "Ledger reconciled", None, "Not started"]],
    }
    for name, rows in sheets.items():
        sheet = book.create_sheet(name)
        for index, row in enumerate(rows, start=5 if name == "Ticket KPIs" else 4):
            for column, value in enumerate(row, start=1):
                sheet.cell(index, column, value)
    book["Ticket KPIs"]["A17"] = "TARGETS"
    book["Ticket KPIs"]["I17"] = "Track all passes"
    overview = book.create_sheet("Overview")
    for row, value in enumerate([80, 100, 20, 50, 70], start=4):
        overview.cell(row, 2, value)
    for row, minutes in enumerate([5, 10, 15], start=26):
        overview.cell(row, 1, f"{minutes} min")
        overview.cell(row, 2, f"Topic {minutes}")
    overview["A32"] = "Example assumption"
    if broken:
        book["Budget"]["A5"] = "Invalid type"
    for name, cell, label in (
        ("Weekly Agenda", "D3", "Meeting agenda / decision"), ("Ticket KPIs", "B4", "Checkpoint"),
        ("Budget", "C3", "Line item"), ("Sponsors", "A3", "Company"),
        ("Speaker Tracker", "A3", "Slot / speaker"), ("Critical Decisions", "B3", "Decision / approval"),
        ("Post Event", "C3", "Follow-up task"), ("Overview", "A4", "Minimum attendees"),
    ):
        book[name][cell] = label
    book.save(path)


class EventTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.db = directory / "todos.sqlite3"
        self.workbook = directory / "synthetic.xlsx"
        synthetic_workbook(self.workbook)

    def test_import_upgrade_and_persistence(self):
        with closing(sqlite3.connect(self.db)) as connection, connection:
            connection.execute("CREATE TABLE todos (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, completed INTEGER NOT NULL)")
            connection.execute("INSERT INTO todos VALUES (42, 'Existing todo', 1)")
        self.assertTrue(import_workbook(self.db, self.workbook))
        with TestClient(create_app(self.db)) as client:
            snapshot = client.get("/api/event").json()
            records = snapshot["records"]
            weekly = records["weekly"]
            self.assertEqual([row["kind"] for row in weekly], ["record", "context", "context", "record"])
            self.assertEqual(weekly[0]["data"]["due"], "2030-05-06")
            self.assertEqual(weekly[0]["data"]["action"], "Signed agreement")
            self.assertEqual(weekly[1]["data"]["title"], "Week 2")
            self.assertEqual(weekly[2]["data"]["title"], "Rehearsal planning")
            self.assertEqual(snapshot["summary"]["tasks"], {
                "total": 2, "done": 1, "blocked": 0, "critical_open": 1, "completion_percent": 50,
            })
            owner_ids = weekly[0]["data"]["owner_ids"]
            self.assertEqual([owner["name"] for owner in snapshot["owners"]], ["Avery", "Robin"])
            owner_id = owner_ids[0]
            self.assertEqual(client.put(f"/api/event/owners/{owner_id}", json={"name": "  Riley  "}).status_code, 200)
            self.assertEqual(client.post("/api/event/owners", json={"name": "riley"}).status_code, 409)
            self.assertEqual(client.post("/api/event/owners", json={"name": "Taylor"}).status_code, 201)

            for area in ("weekly", "post"):
                response = client.post(f"/api/event/records/{area}", json={"title": "New task", "owner_ids": owner_ids})
                self.assertEqual(response.status_code, 201)
                record = response.json()["records"][area][-1]
                url = f"/api/event/records/{area}/{record['id']}"
                data = {"title": "Edited task", "status": "Blocked", "priority": "Critical",
                        "owner_ids": owner_ids, "due": "2030-05-11", "week": "W3", "workstream": "Operations"}
                self.assertEqual(client.put(url, json=data).status_code, 200)
                for completed, expected in ((True, "Done"), (True, "Done"), (False, "Blocked")):
                    response = client.patch(url, json={"completed": completed})
                    self.assertEqual(response.json()["records"][area][-1]["data"]["status"], expected)
                if area == "weekly":
                    self.assertEqual(response.json()["summary"]["tasks"]["blocked"], 1)
                    self.assertEqual(response.json()["summary"]["tasks"]["critical_open"], 2)
                    self.assertEqual(client.delete(url).status_code, 200)
            self.assertEqual(client.delete(f"/api/event/records/weekly/{weekly[-1]['id']}").status_code, 200)

        self.assertFalse(import_workbook(self.db, self.workbook))
        with TestClient(create_app(self.db)) as client:
            snapshot = client.get("/api/event").json()
            self.assertEqual(snapshot["summary"]["tasks"]["total"], 1)
            self.assertEqual(snapshot["records"]["weekly"][0]["data"]["owner_ids"], owner_ids)
            self.assertEqual(snapshot["records"]["post"][-1]["data"]["title"], "Edited task")
            self.assertEqual([owner["name"] for owner in snapshot["owners"]], ["Riley", "Robin", "Taylor"])
            self.assertEqual(client.get("/api/todos").json(), [{"id": 42, "title": "Existing todo", "completed": True}])

    def test_rollups_blanks_and_editable_workbook_areas(self):
        import_workbook(self.db, self.workbook)
        with TestClient(create_app(self.db)) as client:
            snapshot = client.get("/api/event").json()
            records = snapshot["records"]
            self.assertEqual(snapshot["summary"]["attendance"], {
                "paid": 10, "students": 6, "complimentary": 2, "issued": 18, "remaining_paid": 40,
            })
            self.assertEqual([item["computed"] for item in records["tickets"]], [
                {"issued": 10, "paid_gap": -5},
                {"issued": 17, "paid_gap": -16},
                {"issued": None, "paid_gap": None},
            ])
            self.assertEqual([r["data"]["minutes"] for r in records["meeting"]], [5, 10, 15])
            self.assertIsNone(records["budget"][1]["data"]["planned"])
            self.assertEqual(snapshot["summary"]["budget"], {
                "planned_income": "100.10", "planned_expense": "0.00", "planned_net": "100.10",
                "actual_income": "0.00", "actual_expense": "25.25", "actual_net": "-25.25",
            })

            edits = {
                "sponsors": ("stage", "Proposal sent"),
                "speakers": ("travel", "By bus"),
                "decisions": ("follow_up", "Get written approval"),
                "meeting": ("minutes", 8),
                "assumptions": ("title", "New assumption"),
                "ticket_notes": ("title", "Updated guidance"),
                "targets": ("paid_min", 60),
                "tickets": ("target", 12),
                "budget": ("actual", "90.55"),
            }
            for area, (field, value) in edits.items():
                record = records[area][0]
                response = client.put(
                    f"/api/event/records/{area}/{record['id']}", json={**record["data"], field: value},
                )
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["records"][area][0]["data"][field], value)
            self.assertEqual(response.json()["summary"]["budget"]["actual_net"], "65.30")
            self.assertEqual(response.json()["summary"]["attendance"]["remaining_paid"], 50)
            self.assertEqual(response.json()["records"]["tickets"][0]["computed"]["paid_gap"], -2)

            url = f"/api/event/records/tickets/{records['tickets'][2]['id']}"
            response = client.put(url, json={**records["tickets"][2]["data"], "students": 0, "target": None})
            self.assertEqual(response.json()["records"]["tickets"][2]["computed"], {"issued": 0, "paid_gap": None})

    def test_invalid_input_and_failed_import_are_atomic(self):
        synthetic_workbook(self.workbook, broken=True)
        with self.assertRaises(ValueError):
            import_workbook(self.db, self.workbook)
        with TestClient(create_app(self.db)) as client:
            for body in ({"title": "  "}, {"title": "Example", "status": "Unknown"},
                         {"title": "Example", "owner_ids": [99]}, {"title": "Example", "due": "yesterday"}):
                self.assertEqual(client.post("/api/event/records/weekly", json=body).status_code, 422)
            self.assertEqual(client.get("/api/event").json()["records"]["weekly"], [])
        synthetic_workbook(self.workbook)
        self.assertTrue(import_workbook(self.db, self.workbook))

    def test_partial_task_edit_preserves_an_intervening_completion(self):
        import_workbook(self.db, self.workbook)
        with TestClient(create_app(self.db)) as client:
            for area in ("weekly", "post"):
                record = client.get("/api/event").json()["records"][area][0]
                url = f"/api/event/records/{area}/{record['id']}"
                self.assertEqual(client.patch(url, json={"completed": True}).status_code, 200)

                response = client.patch(url, json={"changes": {"notes": "Updated note"}})
                self.assertEqual(response.status_code, 200)
                updated = response.json()["records"][area][0]["data"]
                self.assertEqual(updated, {**record["data"], "status": "Done", "notes": "Updated note"})

                response = client.patch(url, json={"completed": False})
                self.assertEqual(response.json()["records"][area][0]["data"]["status"], record["data"]["status"])
                response = client.patch(url, json={"changes": {"notes": None}})
                self.assertIsNone(response.json()["records"][area][0]["data"]["notes"])
                self.assertEqual(client.patch(url, json={"changes": {"status": "Invalid"}}).status_code, 422)

    def test_import_fills_missing_targets_without_replacing_existing_values(self):
        with TestClient(create_app(self.db)) as client:
            response = client.post("/api/event/records/targets", json={"paid_min": 30, "student_allocation": 0})
            self.assertEqual(response.status_code, 201)
            target_id = response.json()["records"]["targets"][0]["id"]

        self.assertTrue(import_workbook(self.db, self.workbook))
        self.assertFalse(import_workbook(self.db, self.workbook))
        with TestClient(create_app(self.db)) as client:
            event = client.get("/api/event").json()
            self.assertEqual(event["records"]["targets"], [{
                "id": target_id, "kind": "record", "data": {
                    "attendees_min": 80, "attendees_stretch": 100, "student_allocation": 0,
                    "paid_min": 30, "paid_stretch": 70,
                },
            }])
            self.assertEqual(event["summary"]["attendance"]["remaining_paid"], 20)
            response = client.patch(f"/api/event/records/targets/{target_id}", json={"changes": {"paid_min": 40}})
            self.assertEqual(response.json()["summary"]["attendance"]["remaining_paid"], 30)

    def test_upgrade_combines_duplicate_targets_from_an_earlier_import(self):
        import_workbook(self.db, self.workbook)
        with closing(sqlite3.connect(self.db)) as connection, connection:
            connection.execute("DROP INDEX IF EXISTS event_one_target")
            seeded_id, seeded = connection.execute(
                "SELECT id, data FROM event_records WHERE area = 'targets'",
            ).fetchone()
            original = {"paid_min": 30, "paid_stretch": None, "student_allocation": None,
                        "attendees_min": None, "attendees_stretch": None}
            connection.execute(
                "UPDATE event_records SET data = ? WHERE id = ?", (json.dumps(original), seeded_id),
            )
            connection.execute("INSERT INTO event_records (area, data) VALUES ('targets', ?)", (seeded,))

        with TestClient(create_app(self.db)) as client:
            records = client.get("/api/event").json()["records"]["targets"]
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["id"], seeded_id)
            self.assertEqual(records[0]["data"], {**json.loads(seeded), "paid_min": 30})
