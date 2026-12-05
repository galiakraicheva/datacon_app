import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from main import create_app


class TodoApiTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.db_path = Path(directory) / "data" / "todos.sqlite3"

    def test_todo_lifecycle_persists_across_app_instances(self):
        with TestClient(create_app(self.db_path)) as client:
            self.assertEqual(client.get("/api/todos").json(), [])

            response = client.post("/api/todos", json={"title": "  Pick up books  "})
            self.assertEqual(response.status_code, 201)
            todo = response.json()
            self.assertEqual(todo["title"], "Pick up books")
            self.assertIs(todo["completed"], False)
            self.assertEqual(client.get("/api/todos").json(), [todo])
            url = f"/api/todos/{todo['id']}"

            completed = {**todo, "completed": True}
            response = client.patch(url, json={"completed": True})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), completed)

        with TestClient(create_app(self.db_path)) as client:
            self.assertEqual(client.get("/api/todos").json(), [completed])
            self.assertEqual(client.patch(url, json={"completed": False}).json(), todo)
            response = client.delete(url)
            self.assertEqual(response.status_code, 204)
            self.assertEqual(response.content, b"")

        with TestClient(create_app(self.db_path)) as client:
            self.assertEqual(client.get("/api/todos").json(), [])
            new_todo = client.post("/api/todos", json={"title": "Return books"}).json()
            self.assertNotEqual(new_todo["id"], todo["id"])
            self.assertEqual(client.patch(url, json={"completed": True}).status_code, 404)
            self.assertEqual(client.delete(url).status_code, 404)
            self.assertEqual(client.get("/api/todos").json(), [new_todo])

    def test_rejects_invalid_input_without_changing_todos(self):
        with TestClient(create_app(self.db_path)) as client:
            for title in ("", " \t\n", "x" * 201, 123, None):
                with self.subTest(title=title):
                    response = client.post("/api/todos", json={"title": title})
                    self.assertEqual(response.status_code, 422)

            todo = client.post("/api/todos", json={"title": "Read"}).json()
            url = f"/api/todos/{todo['id']}"
            for body in ({}, {"completed": "false"}, {"completed": 1}):
                with self.subTest(body=body):
                    self.assertEqual(client.patch(url, json=body).status_code, 422)

            self.assertEqual(client.get("/api/todos").json(), [todo])

    def test_explicit_completion_update_is_idempotent(self):
        with TestClient(create_app(self.db_path)) as client:
            todo = client.post("/api/todos", json={"title": "Read"}).json()
            url = f"/api/todos/{todo['id']}"
            for _ in range(2):
                response = client.patch(url, json={"completed": True})
                self.assertEqual(response.status_code, 200)
                self.assertIs(response.json()["completed"], True)

    def test_update_and_delete_reject_invalid_todo_ids(self):
        with TestClient(create_app(self.db_path)) as client:
            for todo_id in (0, -1, 2**63, "not-an-integer"):
                with self.subTest(todo_id=todo_id):
                    url = f"/api/todos/{todo_id}"
                    for response in (
                        client.patch(url, json={"completed": True}),
                        client.delete(url),
                    ):
                        self.assertEqual(response.status_code, 422)
                        self.assertEqual(response.json()["detail"][0]["loc"], ["path", "todo_id"])

    def test_largest_valid_todo_id_returns_not_found_for_a_missing_todo(self):
        with TestClient(create_app(self.db_path)) as client:
            url = f"/api/todos/{2**63 - 1}"
            self.assertEqual(client.patch(url, json={"completed": True}).status_code, 404)
            self.assertEqual(client.delete(url).status_code, 404)
