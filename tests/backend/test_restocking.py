"""
Tests for restocking API endpoints (recommendations and submitted orders).
"""
import pytest

import main


@pytest.fixture(autouse=True)
def reset_restocking_orders():
    """Submitted orders live in a module-level list; clear it so tests stay independent."""
    main.restocking_orders.clear()
    yield
    main.restocking_orders.clear()


def full_restock_cost(client):
    """Cost of restocking every positive demand gap in full."""
    forecasts = client.get("/api/demand").json()
    return sum(
        (f["forecasted_demand"] - f["current_demand"]) * f["unit_cost"]
        for f in forecasts
        if f["forecasted_demand"] > f["current_demand"]
    )


class TestDemandForecastCostFields:
    """Test the cost and lead time fields added to demand forecasts."""

    def test_demand_forecast_cost_types(self, client):
        """Test that every forecast has a positive unit cost and lead time."""
        data = client.get("/api/demand").json()
        assert len(data) > 0

        for forecast in data:
            assert isinstance(forecast["unit_cost"], (int, float))
            assert isinstance(forecast["lead_time_days"], int)
            assert forecast["unit_cost"] > 0
            assert forecast["lead_time_days"] > 0


class TestRestockingRecommendationEndpoints:
    """Test suite for the restocking recommendation endpoint."""

    def test_get_recommendations_structure(self, client):
        """Test the recommendation response structure."""
        response = client.get("/api/restocking/recommendations?budget=25000")
        assert response.status_code == 200

        data = response.json()
        for field in ["budget", "items", "total_cost", "remaining_budget", "lead_time_days"]:
            assert field in data
        assert isinstance(data["items"], list)
        assert len(data["items"]) > 0

        for line in data["items"]:
            for field in ["item_sku", "item_name", "trend", "quantity",
                          "unit_cost", "line_total", "lead_time_days"]:
                assert field in line
            assert isinstance(line["quantity"], int)
            assert line["quantity"] > 0

    def test_recommendations_within_budget(self, client):
        """Test that the total never exceeds the budget."""
        for budget in [0, 500, 1000, 10000, 25000, 100000]:
            data = client.get(f"/api/restocking/recommendations?budget={budget}").json()
            assert data["total_cost"] <= budget + 0.01
            assert abs(data["remaining_budget"] - (budget - data["total_cost"])) < 0.01

    def test_recommendations_line_total_calculation(self, client):
        """Test that line totals and the order total add up."""
        data = client.get("/api/restocking/recommendations?budget=25000").json()

        for line in data["items"]:
            assert abs(line["line_total"] - line["quantity"] * line["unit_cost"]) < 0.01
        assert abs(data["total_cost"] - sum(l["line_total"] for l in data["items"])) < 0.01

    def test_recommendations_quantity_capped_by_demand_gap(self, client):
        """Test that no item is restocked beyond its forecast demand gap."""
        forecasts = {f["item_sku"]: f for f in client.get("/api/demand").json()}
        data = client.get("/api/restocking/recommendations?budget=100000").json()

        for line in data["items"]:
            f = forecasts[line["item_sku"]]
            assert line["quantity"] <= f["forecasted_demand"] - f["current_demand"]

    def test_recommendations_exclude_items_without_gap(self, client):
        """Test that flat or falling demand items are never recommended."""
        forecasts = client.get("/api/demand").json()
        no_gap = {f["item_sku"] for f in forecasts if f["forecasted_demand"] <= f["current_demand"]}
        data = client.get("/api/restocking/recommendations?budget=100000").json()

        for line in data["items"]:
            assert line["item_sku"] not in no_gap

    def test_recommendations_increasing_trend_first(self, client):
        """Test that increasing-trend items are prioritised ahead of others."""
        data = client.get("/api/restocking/recommendations?budget=100000").json()
        trends = [line["trend"].lower() for line in data["items"]]

        seen_non_increasing = False
        for trend in trends:
            if trend != "increasing":
                seen_non_increasing = True
            else:
                assert not seen_non_increasing

    def test_recommendations_large_budget_covers_all_gaps(self, client):
        """Test that a budget above the full restock cost funds every gap in full."""
        full_cost = full_restock_cost(client)
        data = client.get(f"/api/restocking/recommendations?budget={full_cost + 1000}").json()
        assert abs(data["total_cost"] - full_cost) < 0.01

    def test_recommendations_lead_time_is_slowest_item(self, client):
        """Test that order lead time equals the longest item lead time."""
        data = client.get("/api/restocking/recommendations?budget=25000").json()
        assert data["lead_time_days"] == max(l["lead_time_days"] for l in data["items"])

    def test_recommendations_zero_budget(self, client):
        """Test that a zero budget yields no items."""
        data = client.get("/api/restocking/recommendations?budget=0").json()
        assert data["items"] == []
        assert data["total_cost"] == 0
        assert data["lead_time_days"] == 0

    def test_recommendations_negative_budget(self, client):
        """Test that a negative budget is rejected."""
        response = client.get("/api/restocking/recommendations?budget=-100")
        assert response.status_code == 422

    def test_recommendations_missing_budget(self, client):
        """Test that the budget parameter is required."""
        response = client.get("/api/restocking/recommendations")
        assert response.status_code == 422


class TestRestockingOrderEndpoints:
    """Test suite for submitting and listing restocking orders."""

    def test_get_restocking_orders_empty(self, client):
        """Test that no orders exist before any submission."""
        response = client.get("/api/restocking-orders")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_restocking_order(self, client):
        """Test submitting an order matches the recommendation for that budget."""
        rec = client.get("/api/restocking/recommendations?budget=25000").json()

        response = client.post("/api/restocking-orders", json={"budget": 25000})
        assert response.status_code == 201

        order = response.json()
        assert order["status"] == "Submitted"
        assert order["order_number"].startswith("RST-")
        assert order["items"] == rec["items"]
        assert abs(order["total_cost"] - rec["total_cost"]) < 0.01
        assert order["lead_time_days"] == rec["lead_time_days"]

    def test_restocking_order_dates_format(self, client):
        """Test that created and expected delivery dates are ISO and lead-time apart."""
        from datetime import datetime

        order = client.post("/api/restocking-orders", json={"budget": 25000}).json()
        created = datetime.fromisoformat(order["created_date"])
        expected = datetime.fromisoformat(order["expected_delivery"])
        assert (expected - created).days == order["lead_time_days"]

    def test_created_order_appears_in_list(self, client):
        """Test that submitted orders are listed newest first."""
        first = client.post("/api/restocking-orders", json={"budget": 5000}).json()
        second = client.post("/api/restocking-orders", json={"budget": 20000}).json()

        orders = client.get("/api/restocking-orders").json()
        assert [o["id"] for o in orders] == [second["id"], first["id"]]
        assert first["order_number"] != second["order_number"]

    def test_create_restocking_order_budget_too_small(self, client):
        """Test that a budget too small to buy anything is rejected."""
        response = client.post("/api/restocking-orders", json={"budget": 1})
        assert response.status_code == 400
        assert "detail" in response.json()
        assert client.get("/api/restocking-orders").json() == []

    def test_create_restocking_order_invalid_budget(self, client):
        """Test that zero, negative or missing budgets fail validation."""
        for payload in [{"budget": 0}, {"budget": -50}, {}]:
            response = client.post("/api/restocking-orders", json=payload)
            assert response.status_code == 422
