"""
Tests for task and purchase order API endpoints.
"""
import pytest

import main


@pytest.fixture(autouse=True)
def reset_in_memory_state():
    """Tasks and purchase orders live in module-level lists; snapshot and restore them
    so tests stay independent of each other and of the seed data."""
    saved_pos = list(main.purchase_orders)
    main.tasks.clear()
    main.task_seq = 0
    yield
    main.tasks.clear()
    main.task_seq = 0
    main.purchase_orders[:] = saved_pos


def new_task(client, title="Check stock", priority="high", due="2025-10-08"):
    response = client.post("/api/tasks", json={"title": title, "priority": priority, "dueDate": due})
    assert response.status_code == 201
    return response.json()


def po_payload(backlog_item_id, **overrides):
    payload = {
        "backlog_item_id": backlog_item_id,
        "supplier_name": "Acme Supply",
        "quantity": 100,
        "unit_cost": 12.5,
        "expected_delivery_date": "2025-11-01",
        "notes": "Rush",
    }
    payload.update(overrides)
    return payload


def backlog_item_without_po(client):
    items = client.get("/api/backlog").json()
    return next(item for item in items if not item["has_purchase_order"])


class TestTaskEndpoints:
    """Test suite for task endpoints."""

    def test_get_all_tasks_initially_empty(self, client):
        """Test that the task list starts empty."""
        response = client.get("/api/tasks")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_task(self, client):
        """Test creating a task returns it as pending with a string ID."""
        task = new_task(client)
        assert task["title"] == "Check stock"
        assert task["priority"] == "high"
        assert task["dueDate"] == "2025-10-08"
        assert task["status"] == "pending"
        assert isinstance(task["id"], str)

    def test_get_tasks_newest_first(self, client):
        """Test that created tasks are listed newest first."""
        first = new_task(client, title="First")
        second = new_task(client, title="Second")
        ids = [t["id"] for t in client.get("/api/tasks").json()]
        assert ids == [second["id"], first["id"]]

    def test_create_task_requires_title(self, client):
        """Test that an empty title is rejected."""
        response = client.post("/api/tasks", json={"title": "", "dueDate": "2025-10-08"})
        assert response.status_code == 422

    def test_toggle_task(self, client):
        """Test toggling a task to completed and back to pending."""
        task = new_task(client)
        response = client.patch(f"/api/tasks/{task['id']}")
        assert response.status_code == 200
        assert response.json()["status"] == "completed"
        assert client.patch(f"/api/tasks/{task['id']}").json()["status"] == "pending"

    def test_delete_task(self, client):
        """Test deleting a task removes it from the list."""
        task = new_task(client)
        response = client.delete(f"/api/tasks/{task['id']}")
        assert response.status_code == 204
        assert client.get("/api/tasks").json() == []

    def test_toggle_nonexistent_task(self, client):
        """Test toggling a task that doesn't exist."""
        response = client.patch("/api/tasks/nonexistent-999")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_delete_nonexistent_task(self, client):
        """Test deleting a task that doesn't exist."""
        response = client.delete("/api/tasks/nonexistent-999")
        assert response.status_code == 404


class TestPurchaseOrderEndpoints:
    """Test suite for purchase order endpoints."""

    def test_create_purchase_order(self, client):
        """Test creating a purchase order for a backlog item."""
        item = backlog_item_without_po(client)
        response = client.post("/api/purchase-orders", json=po_payload(item["id"]))
        assert response.status_code == 201

        po = response.json()
        assert po["backlog_item_id"] == item["id"]
        assert po["supplier_name"] == "Acme Supply"
        assert po["quantity"] == 100
        assert abs(po["unit_cost"] - 12.5) < 0.01
        assert po["status"] == "Pending"
        assert po["id"].startswith("PO-")
        assert "T" in po["created_date"]

    def test_backlog_reflects_purchase_order(self, client):
        """Test that the backlog shows the PO flag and ID after creation."""
        item = backlog_item_without_po(client)
        assert item["purchase_order_id"] is None

        po = client.post("/api/purchase-orders", json=po_payload(item["id"])).json()
        updated = next(b for b in client.get("/api/backlog").json() if b["id"] == item["id"])
        assert updated["has_purchase_order"] is True
        assert updated["purchase_order_id"] == po["id"]

    def test_get_purchase_order_by_backlog_item(self, client):
        """Test fetching the PO raised for a backlog item."""
        item = backlog_item_without_po(client)
        created = client.post("/api/purchase-orders", json=po_payload(item["id"])).json()

        response = client.get(f"/api/purchase-orders/{item['id']}")
        assert response.status_code == 200
        assert response.json() == created

    def test_get_nonexistent_purchase_order(self, client):
        """Test fetching a PO for a backlog item that has none."""
        item = backlog_item_without_po(client)
        response = client.get(f"/api/purchase-orders/{item['id']}")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_create_duplicate_purchase_order(self, client):
        """Test that a backlog item can only have one PO."""
        item = backlog_item_without_po(client)
        client.post("/api/purchase-orders", json=po_payload(item["id"]))
        response = client.post("/api/purchase-orders", json=po_payload(item["id"]))
        assert response.status_code == 409

    def test_create_purchase_order_unknown_backlog_item(self, client):
        """Test creating a PO for a backlog item that doesn't exist."""
        response = client.post("/api/purchase-orders", json=po_payload("nonexistent-999"))
        assert response.status_code == 404

    @pytest.mark.parametrize("field", ["quantity", "unit_cost"])
    def test_create_purchase_order_non_positive_values(self, client, field):
        """Test that zero quantity or unit cost is rejected."""
        item = backlog_item_without_po(client)
        response = client.post("/api/purchase-orders", json=po_payload(item["id"], **{field: 0}))
        assert response.status_code == 400
