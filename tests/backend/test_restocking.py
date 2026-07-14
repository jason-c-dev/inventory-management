"""
Tests for restocking API endpoints.
"""
import math
import re

import pytest

from mock_data import orders


@pytest.fixture
def orders_cleanup():
    """Truncate any orders appended during a test.

    The orders list is a shared module-level object; truncate in place
    (never rebind) so other tests see the original data.
    """
    original_count = len(orders)
    yield
    del orders[original_count:]


class TestRestockingRecommendations:
    """Test suite for GET /api/restocking/recommendations."""

    def test_get_recommendations_default(self, client):
        """Test recommendations without a budget return the full plan."""
        response = client.get("/api/restocking/recommendations")
        assert response.status_code == 200

        data = response.json()
        assert isinstance(data, dict)
        assert data["budget_max"] % 1000 == 0
        assert data["budget"] == data["budget_max"]
        assert data["total_cost"] <= data["budget_max"]
        assert len(data["items"]) == 9

        # With no budget constraint every item is fully selected
        for item in data["items"]:
            assert item["selected"] is True
            assert item["order_quantity"] == item["recommended_quantity"]

    def test_recommendation_structure(self, client):
        """Test that recommendation items have proper structure."""
        response = client.get("/api/restocking/recommendations")
        data = response.json()

        required_fields = [
            "item_sku", "item_name", "trend", "current_demand",
            "forecasted_demand", "demand_gap", "recommended_quantity",
            "order_quantity", "unit_cost", "line_cost", "lead_time_days",
            "supplier", "score", "selected"
        ]
        for item in data["items"]:
            for field in required_fields:
                assert field in item
            assert isinstance(item["unit_cost"], (int, float))
            assert item["unit_cost"] > 0
            assert isinstance(item["lead_time_days"], int)
            assert item["lead_time_days"] > 0

    def test_recommendations_zero_budget(self, client):
        """Test that a zero budget selects nothing."""
        response = client.get("/api/restocking/recommendations?budget=0")
        assert response.status_code == 200

        data = response.json()
        assert data["total_cost"] == 0
        for item in data["items"]:
            assert item["selected"] is False
            assert item["order_quantity"] == 0

    def test_recommendations_negative_budget(self, client):
        """Test that a negative budget is rejected."""
        response = client.get("/api/restocking/recommendations?budget=-5")
        assert response.status_code == 422

    def test_recommendations_small_budget_partial_fill(self, client):
        """Test that a small budget partially fills the top-scored item."""
        response = client.get("/api/restocking/recommendations?budget=500")
        assert response.status_code == 200

        data = response.json()
        assert data["total_cost"] <= 500

        # WDG-001 (increasing, biggest relative gap) ranks first and gets
        # a partial quantity: floor(500 / 42.50) = 11 units
        top = data["items"][0]
        assert top["item_sku"] == "WDG-001"
        assert top["selected"] is True
        assert top["order_quantity"] == 11

    def test_recommendations_score_ordering(self, client):
        """Test items are ordered by score with trend priority."""
        response = client.get("/api/restocking/recommendations")
        data = response.json()

        scores = [item["score"] for item in data["items"]]
        assert scores == sorted(scores, reverse=True)

        # All increasing items rank before stable, stable before decreasing
        trend_rank = {"increasing": 0, "stable": 1, "decreasing": 2}
        ranks = [trend_rank[item["trend"]] for item in data["items"]]
        assert ranks == sorted(ranks)

    def test_recommendations_huge_budget(self, client):
        """Test that a huge budget fills every item completely."""
        response = client.get("/api/restocking/recommendations?budget=999999")
        assert response.status_code == 200

        data = response.json()
        for item in data["items"]:
            assert item["order_quantity"] == item["recommended_quantity"]
        assert data["remaining_budget"] > 0

    def test_recommendations_budget_respected(self, client):
        """Test total cost never exceeds the requested budget."""
        for budget in [100, 1000, 5000, 15000]:
            response = client.get(f"/api/restocking/recommendations?budget={budget}")
            data = response.json()
            assert data["total_cost"] <= budget

            # Line costs must sum to the total
            selected_sum = sum(i["line_cost"] for i in data["items"])
            assert abs(selected_sum - data["total_cost"]) < 0.01


class TestDemandForecastEnrichment:
    """Test suite for the enriched demand forecast fields."""

    def test_demand_forecasts_include_restocking_fields(self, client):
        """Test that demand forecasts carry cost, lead time and supplier."""
        response = client.get("/api/demand")
        assert response.status_code == 200

        data = response.json()
        assert len(data) > 0
        for forecast in data:
            assert forecast["unit_cost"] > 0
            assert forecast["lead_time_days"] > 0
            assert isinstance(forecast["supplier"], str)
            assert len(forecast["supplier"]) > 0


class TestCreateRestockOrder:
    """Test suite for POST /api/restocking/orders."""

    def test_create_restock_order(self, client, orders_cleanup):
        """Test creating a valid restocking order."""
        response = client.post(
            "/api/restocking/orders",
            json={"items": [
                {"item_sku": "WDG-001", "quantity": 10},
                {"item_sku": "FLT-405", "quantity": 20},
            ]},
        )
        assert response.status_code == 201

        order = response.json()
        assert re.fullmatch(r"ORD-2025-\d{4}", order["order_number"])
        assert order["status"] == "Submitted"
        assert order["customer"] == "Internal Restocking"
        assert order["actual_delivery"] is None

        # Total is computed server-side from forecast unit costs
        expected_total = 10 * 42.50 + 20 * 6.95
        assert abs(order["total_value"] - expected_total) < 0.01

        # Items carry lead_time_days for the Orders-tab lead time column
        for item in order["items"]:
            assert item["lead_time_days"] > 0

        # Expected delivery is after the order date
        assert order["expected_delivery"] > order["order_date"]

    def test_created_order_appears_in_orders(self, client, orders_cleanup):
        """Test the created order shows up in GET /api/orders and validates."""
        create_response = client.post(
            "/api/restocking/orders",
            json={"items": [{"item_sku": "GSK-203", "quantity": 5}]},
        )
        assert create_response.status_code == 201
        created = create_response.json()

        # The whole collection must still pass response_model validation
        response = client.get("/api/orders")
        assert response.status_code == 200

        data = response.json()
        matching = [o for o in data if o["id"] == created["id"]]
        assert len(matching) == 1
        assert matching[0]["status"] == "Submitted"

    def test_create_restock_order_unknown_sku(self, client, orders_cleanup):
        """Test that an unknown SKU is rejected."""
        response = client.post(
            "/api/restocking/orders",
            json={"items": [{"item_sku": "NOPE-999", "quantity": 5}]},
        )
        assert response.status_code == 400

        data = response.json()
        assert "detail" in data
        assert "NOPE-999" in data["detail"]

    def test_create_restock_order_empty_items(self, client, orders_cleanup):
        """Test that an empty items list is rejected."""
        response = client.post("/api/restocking/orders", json={"items": []})
        assert response.status_code == 400

    def test_create_restock_order_zero_quantity(self, client, orders_cleanup):
        """Test that a zero quantity is rejected."""
        response = client.post(
            "/api/restocking/orders",
            json={"items": [{"item_sku": "WDG-001", "quantity": 0}]},
        )
        assert response.status_code == 400

    def test_sequential_orders_get_distinct_ids(self, client, orders_cleanup):
        """Test that consecutive orders get new ids and order numbers."""
        first = client.post(
            "/api/restocking/orders",
            json={"items": [{"item_sku": "WDG-001", "quantity": 1}]},
        ).json()
        second = client.post(
            "/api/restocking/orders",
            json={"items": [{"item_sku": "FLT-405", "quantity": 1}]},
        ).json()

        assert first["id"] != second["id"]
        assert first["order_number"] != second["order_number"]
        assert int(second["id"]) == int(first["id"]) + 1
