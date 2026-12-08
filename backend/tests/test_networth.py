"""Tests for net worth API endpoints."""

import pytest

# =============================================================================
# Group Tests
# =============================================================================


class TestGroupList:
    """Tests for listing groups."""

    def test_list_groups_empty(self, client):
        """GET /api/networth/groups returns empty list initially."""
        response = client.get("/api/networth/groups")
        assert response.status_code == 200
        assert response.json == []

    def test_list_groups_sorted(self, client):
        """GET /api/networth/groups returns groups sorted by display_order."""
        client.post(
            "/api/networth/groups",
            json={
                "name": "Second",
                "group_type": "asset",
                "display_order": 2,
            },
        )
        client.post(
            "/api/networth/groups",
            json={
                "name": "First",
                "group_type": "asset",
                "display_order": 1,
            },
        )

        response = client.get("/api/networth/groups")
        assert response.status_code == 200
        assert len(response.json) == 2
        assert response.json[0]["name"] == "First"
        assert response.json[1]["name"] == "Second"


class TestGroupCreate:
    """Tests for creating groups."""

    def test_create_group_minimal(self, client):
        """POST /api/networth/groups creates group with required fields."""
        response = client.post(
            "/api/networth/groups",
            json={
                "name": "Cash",
                "group_type": "asset",
            },
        )
        assert response.status_code == 201
        data = response.json

        assert data["name"] == "Cash"
        assert data["group_type"] == "asset"
        assert data["color"] == "#6b7280"  # Default
        assert data["display_order"] == 0  # Default
        assert "id" in data
        assert "created_at" in data

    def test_create_group_full(self, client):
        """POST /api/networth/groups creates group with all fields."""
        response = client.post(
            "/api/networth/groups",
            json={
                "name": "Investments",
                "group_type": "asset",
                "color": "#3b82f6",
                "display_order": 10,
            },
        )
        assert response.status_code == 201
        data = response.json

        assert data["color"] == "#3b82f6"
        assert data["display_order"] == 10

    def test_create_group_missing_name(self, client):
        """POST /api/networth/groups requires name."""
        response = client.post(
            "/api/networth/groups",
            json={"group_type": "asset"},
        )
        assert response.status_code == 400
        assert "name" in response.json["error"].lower()

    def test_create_group_missing_type(self, client):
        """POST /api/networth/groups requires group_type."""
        response = client.post(
            "/api/networth/groups",
            json={"name": "Test"},
        )
        assert response.status_code == 400
        assert "group_type" in response.json["error"].lower()

    def test_create_group_invalid_type(self, client):
        """POST /api/networth/groups validates group_type."""
        response = client.post(
            "/api/networth/groups",
            json={"name": "Test", "group_type": "invalid"},
        )
        assert response.status_code == 400
        assert response.json["error"] == "group_type must be one of: asset, liability"

    def test_create_group_invalid_color(self, client):
        """POST /api/networth/groups validates color format."""
        response = client.post(
            "/api/networth/groups",
            json={"name": "Test", "group_type": "asset", "color": "invalid"},
        )
        assert response.status_code == 400
        assert "color" in response.json["error"].lower()


class TestGroupUpdate:
    """Tests for updating groups."""

    def test_update_group(self, client):
        """PUT /api/networth/groups/<id> updates group."""
        create_response = client.post(
            "/api/networth/groups",
            json={
                "name": "Old Name",
                "group_type": "asset",
            },
        )
        group_id = create_response.json["id"]

        response = client.put(
            f"/api/networth/groups/{group_id}",
            json={"name": "New Name", "color": "#ef4444"},
        )
        assert response.status_code == 200
        assert response.json["name"] == "New Name"
        assert response.json["color"] == "#ef4444"

    def test_update_group_not_found(self, client):
        """PUT /api/networth/groups/<id> returns 404 for non-existent."""
        response = client.put("/api/networth/groups/999", json={"name": "Test"})
        assert response.status_code == 404

    def test_update_group_invalid_type(self, client):
        """PUT /api/networth/groups/<id> lists valid group types in order."""
        create_response = client.post(
            "/api/networth/groups",
            json={"name": "Test", "group_type": "asset"},
        )
        group_id = create_response.json["id"]

        response = client.put(
            f"/api/networth/groups/{group_id}",
            json={"group_type": "invalid"},
        )
        assert response.status_code == 400
        assert response.json["error"] == "group_type must be one of: asset, liability"


class TestGroupDelete:
    """Tests for deleting groups."""

    def test_delete_group(self, client):
        """DELETE /api/networth/groups/<id> removes group."""
        create_response = client.post(
            "/api/networth/groups",
            json={"name": "Test", "group_type": "asset"},
        )
        group_id = create_response.json["id"]

        response = client.delete(f"/api/networth/groups/{group_id}")
        assert response.status_code == 200

        # Verify it's gone
        list_response = client.get("/api/networth/groups")
        assert len(list_response.json) == 0

    def test_delete_group_not_found(self, client):
        """DELETE /api/networth/groups/<id> returns 404 for non-existent."""
        response = client.delete("/api/networth/groups/999")
        assert response.status_code == 404

    def test_delete_group_has_categories(self, client):
        """DELETE /api/networth/groups/<id> fails if group has categories."""
        # Create group
        group_response = client.post(
            "/api/networth/groups",
            json={"name": "Cash", "group_type": "asset"},
        )
        group_id = group_response.json["id"]

        # Create category in this group
        client.post(
            "/api/networth/categories",
            json={"name": "Checking", "group_id": group_id},
        )

        # Try to delete group
        response = client.delete(f"/api/networth/groups/{group_id}")
        assert response.status_code == 409
        assert "categories" in response.json["error"].lower()


# =============================================================================
# Category Tests
# =============================================================================


@pytest.fixture
def asset_group(client):
    """Create an asset group for testing."""
    response = client.post(
        "/api/networth/groups",
        json={"name": "Cash", "group_type": "asset"},
    )
    return response.json


@pytest.fixture
def liability_group(client):
    """Create a liability group for testing."""
    response = client.post(
        "/api/networth/groups",
        json={"name": "Loans", "group_type": "liability"},
    )
    return response.json


class TestCategoryList:
    """Tests for listing categories."""

    def test_list_categories_empty(self, client):
        """GET /api/networth/categories returns empty list initially."""
        response = client.get("/api/networth/categories")
        assert response.status_code == 200
        assert response.json == []

    def test_list_categories_sorted(self, client, asset_group):
        """GET /api/networth/categories returns categories sorted by display_order."""
        group_id = asset_group["id"]
        client.post(
            "/api/networth/categories",
            json={
                "name": "Second",
                "group_id": group_id,
                "display_order": 2,
            },
        )
        client.post(
            "/api/networth/categories",
            json={
                "name": "First",
                "group_id": group_id,
                "display_order": 1,
            },
        )

        response = client.get("/api/networth/categories")
        assert response.status_code == 200
        assert len(response.json) == 2
        assert response.json[0]["name"] == "First"
        assert response.json[1]["name"] == "Second"


class TestCategoryCreate:
    """Tests for creating categories."""

    def test_create_category_minimal(self, client, asset_group):
        """POST /api/networth/categories creates category with required fields."""
        response = client.post(
            "/api/networth/categories",
            json={
                "name": "My Savings",
                "group_id": asset_group["id"],
            },
        )
        assert response.status_code == 201
        data = response.json

        assert data["name"] == "My Savings"
        assert data["group_id"] == asset_group["id"]
        assert data["is_personal"] is True  # Default
        assert data["display_order"] == 0  # Default
        assert "id" in data
        assert "created_at" in data

    def test_create_category_full(self, client, asset_group):
        """POST /api/networth/categories creates category with all fields."""
        response = client.post(
            "/api/networth/categories",
            json={
                "name": "Company Account",
                "group_id": asset_group["id"],
                "is_personal": False,
                "display_order": 10,
            },
        )
        assert response.status_code == 201
        data = response.json

        assert data["is_personal"] is False
        assert data["display_order"] == 10

    def test_create_category_missing_name(self, client, asset_group):
        """POST /api/networth/categories requires name."""
        response = client.post(
            "/api/networth/categories",
            json={"group_id": asset_group["id"]},
        )
        assert response.status_code == 400
        assert "name" in response.json["error"].lower()

    def test_create_category_missing_group(self, client):
        """POST /api/networth/categories requires group_id."""
        response = client.post(
            "/api/networth/categories",
            json={"name": "Test"},
        )
        assert response.status_code == 400
        assert "group_id" in response.json["error"].lower()

    def test_create_category_invalid_group(self, client):
        """POST /api/networth/categories validates group_id exists."""
        response = client.post(
            "/api/networth/categories",
            json={"name": "Test", "group_id": 999},
        )
        assert response.status_code == 400
        assert "group" in response.json["error"].lower()

    def test_create_category_name_too_long(self, client, asset_group):
        """POST /api/networth/categories rejects name > 100 chars."""
        response = client.post(
            "/api/networth/categories",
            json={
                "name": "x" * 101,
                "group_id": asset_group["id"],
            },
        )
        assert response.status_code == 400

    def test_create_category_no_body(self, client):
        """POST /api/networth/categories with no body returns 400."""
        response = client.post(
            "/api/networth/categories", content_type="application/json"
        )
        assert response.status_code == 400


class TestCategoryUpdate:
    """Tests for updating categories."""

    def test_update_category(self, client, asset_group):
        """PUT /api/networth/categories/<id> updates category."""
        create_response = client.post(
            "/api/networth/categories",
            json={
                "name": "Old Name",
                "group_id": asset_group["id"],
            },
        )
        category_id = create_response.json["id"]

        response = client.put(
            f"/api/networth/categories/{category_id}",
            json={"name": "New Name", "display_order": 5},
        )
        assert response.status_code == 200
        assert response.json["name"] == "New Name"
        assert response.json["display_order"] == 5

    def test_update_category_not_found(self, client):
        """PUT /api/networth/categories/<id> returns 404 for non-existent."""
        response = client.put("/api/networth/categories/999", json={"name": "Test"})
        assert response.status_code == 404

    def test_update_category_no_body(self, client, asset_group):
        """PUT /api/networth/categories/<id> with no body returns 400."""
        create_response = client.post(
            "/api/networth/categories",
            json={"name": "Test", "group_id": asset_group["id"]},
        )
        category_id = create_response.json["id"]

        response = client.put(
            f"/api/networth/categories/{category_id}",
            content_type="application/json",
        )
        assert response.status_code == 400


class TestCategoryDelete:
    """Tests for deleting categories."""

    def test_delete_category(self, client, asset_group):
        """DELETE /api/networth/categories/<id> removes category."""
        create_response = client.post(
            "/api/networth/categories",
            json={"name": "Test", "group_id": asset_group["id"]},
        )
        category_id = create_response.json["id"]

        response = client.delete(f"/api/networth/categories/{category_id}")
        assert response.status_code == 200

        # Verify it's gone
        list_response = client.get("/api/networth/categories")
        assert len(list_response.json) == 0

    def test_delete_category_not_found(self, client):
        """DELETE /api/networth/categories/<id> returns 404 for non-existent."""
        response = client.delete("/api/networth/categories/999")
        assert response.status_code == 404

    def test_delete_category_in_use(self, client, asset_group):
        """DELETE /api/networth/categories/<id> fails if category is used."""
        # Create category
        cat_response = client.post(
            "/api/networth/categories",
            json={"name": "Cash", "group_id": asset_group["id"]},
        )
        category_id = cat_response.json["id"]

        # Create snapshot using this category
        client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": category_id, "amount": 1000}],
            },
        )

        # Try to delete category
        response = client.delete(f"/api/networth/categories/{category_id}")
        assert response.status_code == 409
        assert "used in" in response.json["error"].lower()


class TestCategorySeed:
    """Tests for seeding categories."""

    def test_seed_categories(self, client):
        """POST /api/networth/categories/seed creates default groups and categories."""
        response = client.post("/api/networth/categories/seed")
        assert response.status_code == 201
        assert response.json["groups"] == 6
        assert response.json["categories"] == 11

    def test_seed_categories_already_exists(self, client):
        """POST /api/networth/categories/seed fails if groups/categories exist."""
        client.post("/api/networth/categories/seed")

        response = client.post("/api/networth/categories/seed")
        assert response.status_code == 409


# =============================================================================
# Snapshot Tests
# =============================================================================


@pytest.fixture
def seeded_categories(client):
    """Fixture that seeds default categories and returns category lookup."""
    client.post("/api/networth/categories/seed")
    response = client.get("/api/networth/categories")
    return {c["name"]: c for c in response.json}


class TestSnapshotList:
    """Tests for listing snapshots."""

    def test_list_snapshots_empty(self, client):
        """GET /api/networth returns empty list initially."""
        response = client.get("/api/networth")
        assert response.status_code == 200
        assert response.json == []

    def test_list_snapshots_sorted_desc(self, client, seeded_categories):
        """GET /api/networth returns snapshots sorted by date descending."""
        cats = seeded_categories
        cash_id = cats["Checking"]["id"]

        client.post(
            "/api/networth",
            json={
                "month": 3,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 1000}],
            },
        )
        client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 500}],
            },
        )
        client.post(
            "/api/networth",
            json={
                "month": 2,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 750}],
            },
        )

        response = client.get("/api/networth")
        assert response.status_code == 200
        data = response.json

        assert len(data) == 3
        assert data[0]["month"] == 3
        assert data[1]["month"] == 2
        assert data[2]["month"] == 1


class TestSnapshotGet:
    """Tests for getting specific snapshot."""

    def test_get_snapshot_by_year_month(self, client, seeded_categories):
        """GET /api/networth/<year>/<month> returns specific snapshot."""
        cash_id = seeded_categories["Checking"]["id"]
        client.post(
            "/api/networth",
            json={
                "month": 6,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 5000}],
            },
        )

        response = client.get("/api/networth/2024/6")
        assert response.status_code == 200
        data = response.json

        assert data["month"] == 6
        assert data["year"] == 2024
        assert len(data["entries"]) == 1
        assert data["entries"][0]["amount"] == 5000.0

    def test_get_snapshot_not_found(self, client):
        """GET /api/networth/<year>/<month> returns 404 for non-existent."""
        response = client.get("/api/networth/2024/1")
        assert response.status_code == 404

    def test_get_snapshot_invalid_month(self, client):
        """GET /api/networth/<year>/<month> validates month range."""
        response = client.get("/api/networth/2024/13")
        assert response.status_code == 400

        response = client.get("/api/networth/2024/0")
        assert response.status_code == 400


class TestSnapshotCreate:
    """Tests for creating snapshots."""

    def test_create_snapshot_minimal(self, client):
        """POST /api/networth creates snapshot with just month/year."""
        response = client.post("/api/networth", json={"month": 1, "year": 2024})
        assert response.status_code == 201
        data = response.json

        assert data["month"] == 1
        assert data["year"] == 2024
        assert data["entries"] == []
        assert data["net_worth"] == 0.0
        assert "id" in data
        assert "timestamp" in data

    def test_create_snapshot_with_entries(self, client, seeded_categories):
        """POST /api/networth creates snapshot with entries."""
        cats = seeded_categories
        response = client.post(
            "/api/networth",
            json={
                "month": 6,
                "year": 2024,
                "entries": [
                    {"category_id": cats["Checking"]["id"], "amount": 5000},
                    {"category_id": cats["Savings"]["id"], "amount": 10000},
                    {"category_id": cats["Student Loan"]["id"], "amount": -5000},
                ],
            },
        )
        assert response.status_code == 201
        data = response.json

        assert len(data["entries"]) == 3
        assert data["total_assets"] == 15000.0
        assert data["total_liabilities"] == -5000.0
        assert data["net_worth"] == 10000.0

    def test_create_snapshot_missing_month(self, client):
        """POST /api/networth requires month."""
        response = client.post("/api/networth", json={"year": 2024})
        assert response.status_code == 400
        assert "month" in response.json["error"].lower()

    def test_create_snapshot_missing_year(self, client):
        """POST /api/networth requires year."""
        response = client.post("/api/networth", json={"month": 1})
        assert response.status_code == 400
        assert "year" in response.json["error"].lower()

    def test_create_snapshot_invalid_month(self, client):
        """POST /api/networth validates month range."""
        response = client.post("/api/networth", json={"month": 13, "year": 2024})
        assert response.status_code == 400

        response = client.post("/api/networth", json={"month": 0, "year": 2024})
        assert response.status_code == 400

    def test_create_snapshot_duplicate(self, client):
        """POST /api/networth rejects duplicate year/month."""
        client.post("/api/networth", json={"month": 1, "year": 2024})

        response = client.post("/api/networth", json={"month": 1, "year": 2024})
        assert response.status_code == 409

    def test_create_snapshot_invalid_category(self, client):
        """POST /api/networth rejects invalid category_id."""
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": 999, "amount": 1000}],
            },
        )
        assert response.status_code == 400
        assert "category" in response.json["error"].lower()

    def test_create_snapshot_amount_exceeds_max(self, client, seeded_categories):
        """POST /api/networth rejects amount > 1 billion."""
        cash_id = seeded_categories["Checking"]["id"]
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 1_000_000_001}],
            },
        )
        assert response.status_code == 400
        assert "exceeds" in response.json["error"].lower()

    def test_create_snapshot_no_body(self, client):
        """POST /api/networth with no body returns 400."""
        response = client.post("/api/networth", content_type="application/json")
        assert response.status_code == 400


class TestSnapshotUpdate:
    """Tests for updating snapshots."""

    def test_update_snapshot_entries(self, client, seeded_categories):
        """PUT /api/networth/<id> updates entries."""
        cats = seeded_categories
        create_response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 1000}],
            },
        )
        snapshot_id = create_response.json["id"]

        response = client.put(
            f"/api/networth/{snapshot_id}",
            json={
                "entries": [
                    {"category_id": cats["Checking"]["id"], "amount": 2000},
                    {"category_id": cats["Savings"]["id"], "amount": 5000},
                ]
            },
        )
        assert response.status_code == 200
        data = response.json

        assert len(data["entries"]) == 2
        assert data["net_worth"] == 7000.0

    def test_update_snapshot_not_found(self, client):
        """PUT /api/networth/<id> returns 404 for non-existent."""
        response = client.put("/api/networth/999", json={"entries": []})
        assert response.status_code == 404

    def test_update_snapshot_change_month_year(self, client):
        """PUT /api/networth/<id> can change month/year if no conflict."""
        create_response = client.post("/api/networth", json={"month": 1, "year": 2024})
        snapshot_id = create_response.json["id"]

        response = client.put(
            f"/api/networth/{snapshot_id}", json={"month": 2, "year": 2024}
        )
        assert response.status_code == 200
        assert response.json["month"] == 2

    def test_update_snapshot_month_year_conflict(self, client):
        """PUT /api/networth/<id> rejects if new month/year would conflict."""
        client.post("/api/networth", json={"month": 1, "year": 2024})
        create_response = client.post("/api/networth", json={"month": 2, "year": 2024})
        snapshot_id = create_response.json["id"]

        response = client.put(
            f"/api/networth/{snapshot_id}", json={"month": 1, "year": 2024}
        )
        assert response.status_code == 409

    @pytest.mark.parametrize("year", [1899, 2101])
    def test_update_snapshot_rejects_out_of_range_year(
        self, client, seeded_categories, year
    ):
        """PUT /api/networth/<id> rejects years outside 1900-2100 like create."""
        cats = seeded_categories
        create_response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 1000}],
            },
        )
        snapshot_id = create_response.json["id"]

        response = client.put(
            f"/api/networth/{snapshot_id}",
            json={
                "year": year,
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 2000}],
            },
        )
        assert response.status_code == 400
        assert response.json == {"error": "year must be between 1900 and 2100"}

        unchanged = client.get("/api/networth/2024/1")
        assert unchanged.status_code == 200
        assert unchanged.json["id"] == snapshot_id
        assert unchanged.json["net_worth"] == 1000.0
        assert client.get(f"/api/networth/{year}/1").status_code == 404

    @pytest.mark.parametrize("year", [1900, 2100])
    def test_update_snapshot_accepts_boundary_year(self, client, year):
        """PUT /api/networth/<id> accepts the boundary years 1900 and 2100."""
        create_response = client.post("/api/networth", json={"month": 1, "year": 2024})
        snapshot_id = create_response.json["id"]

        response = client.put(f"/api/networth/{snapshot_id}", json={"year": year})
        assert response.status_code == 200
        assert response.json["year"] == year


class TestSnapshotDelete:
    """Tests for deleting snapshots."""

    def test_delete_snapshot(self, client):
        """DELETE /api/networth/<id> removes snapshot."""
        create_response = client.post("/api/networth", json={"month": 1, "year": 2024})
        snapshot_id = create_response.json["id"]

        response = client.delete(f"/api/networth/{snapshot_id}")
        assert response.status_code == 200

        # Verify it's gone
        list_response = client.get("/api/networth")
        assert len(list_response.json) == 0

    def test_delete_snapshot_not_found(self, client):
        """DELETE /api/networth/<id> returns 404 for non-existent."""
        response = client.delete("/api/networth/999")
        assert response.status_code == 404

    def test_delete_snapshot_cascades_entries(self, client, seeded_categories):
        """DELETE /api/networth/<id> also deletes associated entries."""
        cash_id = seeded_categories["Checking"]["id"]
        create_response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 1000}],
            },
        )
        snapshot_id = create_response.json["id"]

        # Delete snapshot
        client.delete(f"/api/networth/{snapshot_id}")

        # Category should still be deletable (entries were cascaded)
        response = client.delete(f"/api/networth/categories/{cash_id}")
        assert response.status_code == 200


# =============================================================================
# Calculation Tests
# =============================================================================


class TestNetWorthCalculations:
    """Tests for net worth derived field calculations."""

    def test_total_assets_calculation(self, client, seeded_categories):
        """Net worth correctly calculates total assets."""
        cats = seeded_categories
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [
                    {"category_id": cats["Checking"]["id"], "amount": 1000},
                    {"category_id": cats["Savings"]["id"], "amount": 2000},
                    {
                        "category_id": cats["Personal Investments"]["id"],
                        "amount": 10000,
                    },
                ],
            },
        )
        assert response.status_code == 201
        assert response.json["total_assets"] == 13000.0

    def test_total_liabilities_calculation(self, client, seeded_categories):
        """Net worth correctly calculates total liabilities."""
        cats = seeded_categories
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [
                    {"category_id": cats["Student Loan"]["id"], "amount": -10000},
                    {"category_id": cats["Credit Card"]["id"], "amount": -500},
                ],
            },
        )
        assert response.status_code == 201
        assert response.json["total_liabilities"] == -10500.0

    def test_net_worth_calculation(self, client, seeded_categories):
        """Net worth is total_assets + total_liabilities."""
        cats = seeded_categories
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [
                    {"category_id": cats["Checking"]["id"], "amount": 5000},
                    {"category_id": cats["Savings"]["id"], "amount": 10000},
                    {"category_id": cats["Student Loan"]["id"], "amount": -3000},
                ],
            },
        )
        assert response.status_code == 201
        data = response.json

        assert data["total_assets"] == 15000.0
        assert data["total_liabilities"] == -3000.0
        assert data["net_worth"] == 12000.0

    def test_personal_wealth_calculation(self, client, seeded_categories):
        """Personal wealth includes personal assets + liabilities."""
        cats = seeded_categories
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [
                    {"category_id": cats["Checking"]["id"], "amount": 1000},  # personal
                    {
                        "category_id": cats["Personal Investments"]["id"],
                        "amount": 5000,
                    },  # personal
                    {
                        "category_id": cats["Company Investments"]["id"],
                        "amount": 10000,
                    },  # NOT personal
                    {
                        "category_id": cats["Student Loan"]["id"],
                        "amount": -2000,
                    },  # personal liability
                ],
            },
        )
        assert response.status_code == 201
        data = response.json

        # Personal = 1000 + 5000 - 2000 = 4000
        assert data["personal_wealth"] == 4000.0

    def test_company_wealth_calculation(self, client, seeded_categories):
        """Company wealth includes only company assets."""
        cats = seeded_categories
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [
                    {"category_id": cats["Checking"]["id"], "amount": 5000},  # personal
                    {"category_id": cats["Company Investments"]["id"], "amount": 10000},
                    {"category_id": cats["Company Checkings"]["id"], "amount": 3000},
                ],
            },
        )
        assert response.status_code == 201
        assert response.json["company_wealth"] == 13000.0

    def test_group_totals_and_percentages(self, client, seeded_categories):
        """Snapshot includes group totals and percentages."""
        cats = seeded_categories
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [
                    {"category_id": cats["Checking"]["id"], "amount": 5000},
                    {"category_id": cats["Personal Investments"]["id"], "amount": 5000},
                ],
            },
        )
        assert response.status_code == 201
        data = response.json

        # Total assets = 10000, by group name
        assert data["by_group"]["Cash"] == 5000.0
        assert data["by_group"]["Investments"] == 5000.0
        assert data["percentages"]["Cash_pct"] == 50.0
        assert data["percentages"]["Investments_pct"] == 50.0

    def test_percentages_zero_assets(self, client):
        """Percentage calculations handle zero assets."""
        response = client.post("/api/networth", json={"month": 1, "year": 2024})
        assert response.status_code == 201
        data = response.json

        assert data["percentages"] == {}

    def test_change_from_previous_first_month(self, client, seeded_categories):
        """First snapshot has 0 change_from_previous."""
        cash_id = seeded_categories["Checking"]["id"]
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 10000}],
            },
        )
        assert response.status_code == 201
        assert response.json["change_from_previous"] == 0

    def test_change_from_previous_subsequent_months(self, client, seeded_categories):
        """Subsequent snapshots show change from previous month."""
        cash_id = seeded_categories["Checking"]["id"]

        # January: 10000 net worth
        client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 10000}],
            },
        )

        # February: 12500 net worth
        response = client.post(
            "/api/networth",
            json={
                "month": 2,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 12500}],
            },
        )
        assert response.status_code == 201
        assert response.json["change_from_previous"] == 2500.0

    def test_change_from_previous_year_boundary(self, client, seeded_categories):
        """Change calculation works across year boundary."""
        cash_id = seeded_categories["Checking"]["id"]

        # December 2023: 50000
        client.post(
            "/api/networth",
            json={
                "month": 12,
                "year": 2023,
                "entries": [{"category_id": cash_id, "amount": 50000}],
            },
        )

        # January 2024: 52000
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 52000}],
            },
        )
        assert response.status_code == 201
        assert response.json["change_from_previous"] == 2000.0


# =============================================================================
# Seed Tests
# =============================================================================


class TestNetWorthSeed:
    """Tests for net worth seed endpoint."""

    def test_seed_requires_categories(self, client):
        """POST /api/networth/seed fails without categories."""
        response = client.post("/api/networth/seed")
        assert response.status_code == 400
        assert "categories" in response.json["error"].lower()

    def test_seed_creates_data(self, client, seeded_categories):
        """POST /api/networth/seed creates example data."""
        response = client.post("/api/networth/seed")
        assert response.status_code == 201
        assert response.json["count"] == 12

    def test_seed_creates_12_months(self, client, seeded_categories):
        """POST /api/networth/seed creates exactly 12 months."""
        client.post("/api/networth/seed")

        response = client.get("/api/networth")
        assert len(response.json) == 12

    def test_seed_data_has_growth(self, client, seeded_categories):
        """Seeded data shows growth over time."""
        client.post("/api/networth/seed")

        response = client.get("/api/networth")
        data = response.json

        # Data is sorted desc, so first is most recent
        first_month = data[-1]  # January (oldest)
        last_month = data[0]  # December (newest)

        assert last_month["net_worth"] > first_month["net_worth"]

    def test_seed_rejects_if_data_exists(self, client, seeded_categories):
        """POST /api/networth/seed fails if data already exists."""
        client.post("/api/networth/seed")

        response = client.post("/api/networth/seed")
        assert response.status_code == 409

    def test_seed_calculates_derived_fields(self, client, seeded_categories):
        """Seeded data has all derived fields calculated."""
        client.post("/api/networth/seed")

        # Get a mid-year snapshot
        response = client.get("/api/networth")
        data = response.json
        june = next(s for s in data if s["month"] == 6)

        # Check that calculated fields are populated
        assert june["total_assets"] > 0
        assert june["net_worth"] > 0
        assert "Investments" in june["by_group"]
        assert "Cash" in june["by_group"]


# =============================================================================
# Edge Cases
# =============================================================================


class TestEdgeCases:
    """Tests for edge cases and boundary conditions."""

    def test_list_sorted_across_years(self, client, seeded_categories):
        """GET /api/networth sorts correctly across year boundaries."""
        cash_id = seeded_categories["Checking"]["id"]
        client.post(
            "/api/networth",
            json={
                "month": 12,
                "year": 2023,
                "entries": [{"category_id": cash_id, "amount": 1000}],
            },
        )
        client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 1000}],
            },
        )
        client.post(
            "/api/networth",
            json={
                "month": 11,
                "year": 2023,
                "entries": [{"category_id": cash_id, "amount": 1000}],
            },
        )

        response = client.get("/api/networth")
        data = response.json

        assert len(data) == 3
        # Most recent first
        assert data[0]["year"] == 2024 and data[0]["month"] == 1
        assert data[1]["year"] == 2023 and data[1]["month"] == 12
        assert data[2]["year"] == 2023 and data[2]["month"] == 11

    def test_change_from_previous_gap_in_months(self, client, seeded_categories):
        """change_from_previous is 0 when previous month is missing."""
        cash_id = seeded_categories["Checking"]["id"]

        # Only create January and March (skip February)
        client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 10000}],
            },
        )

        response = client.post(
            "/api/networth",
            json={
                "month": 3,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 15000}],
            },
        )
        # March should not find February
        assert response.json["change_from_previous"] == 0

    def test_zero_net_worth(self, client, seeded_categories):
        """Handles zero net worth correctly (assets = liabilities)."""
        cats = seeded_categories
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [
                    {"category_id": cats["Checking"]["id"], "amount": 5000},
                    {"category_id": cats["Student Loan"]["id"], "amount": -5000},
                ],
            },
        )
        assert response.status_code == 201
        assert response.json["net_worth"] == 0

    def test_negative_net_worth(self, client, seeded_categories):
        """Handles negative net worth (liabilities > assets)."""
        cats = seeded_categories
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [
                    {"category_id": cats["Checking"]["id"], "amount": 2000},
                    {"category_id": cats["Student Loan"]["id"], "amount": -10000},
                ],
            },
        )
        assert response.status_code == 201
        assert response.json["net_worth"] == -8000.0

    def test_only_liabilities(self, client, seeded_categories):
        """Handles snapshot with only liabilities."""
        cats = seeded_categories
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [
                    {"category_id": cats["Student Loan"]["id"], "amount": -15000},
                    {"category_id": cats["Credit Card"]["id"], "amount": -2000},
                ],
            },
        )
        assert response.status_code == 201
        assert response.json["total_assets"] == 0
        assert response.json["total_liabilities"] == -17000.0
        assert response.json["net_worth"] == -17000.0

    def test_decimal_precision(self, client, seeded_categories):
        """Amounts preserve decimal precision."""
        cash_id = seeded_categories["Checking"]["id"]
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 1234.56}],
            },
        )
        assert response.status_code == 201
        assert response.json["entries"][0]["amount"] == 1234.56

    def test_string_amount_conversion(self, client, seeded_categories):
        """String amounts are converted correctly."""
        cash_id = seeded_categories["Checking"]["id"]
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": "5000.50"}],
            },
        )
        assert response.status_code == 201
        assert response.json["entries"][0]["amount"] == 5000.50

    def test_very_large_amounts(self, client, seeded_categories):
        """Handles very large (but valid) amounts."""
        cash_id = seeded_categories["Checking"]["id"]
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 999_999_999.99}],
            },
        )
        assert response.status_code == 201
        assert response.json["entries"][0]["amount"] == 999_999_999.99

    def test_change_from_previous_negative(self, client, seeded_categories):
        """change_from_previous can be negative (wealth decreased)."""
        cash_id = seeded_categories["Checking"]["id"]
        client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 20000}],
            },
        )

        response = client.post(
            "/api/networth",
            json={
                "month": 2,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 15000}],
            },
        )
        assert response.json["change_from_previous"] == -5000.0

    def test_update_recalculates_next_month(self, client, seeded_categories):
        """Updating a snapshot recalculates next month's change_from_previous."""
        cash_id = seeded_categories["Checking"]["id"]

        # Create January: 10000
        jan_response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 10000}],
            },
        )
        jan_id = jan_response.json["id"]

        # Create February: 15000 (change = +5000)
        feb_response = client.post(
            "/api/networth",
            json={
                "month": 2,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 15000}],
            },
        )
        assert feb_response.json["change_from_previous"] == 5000.0

        # Update January to 12000
        client.put(
            f"/api/networth/{jan_id}",
            json={"entries": [{"category_id": cash_id, "amount": 12000}]},
        )

        # February's change should now be 15000 - 12000 = 3000
        feb_check = client.get("/api/networth/2024/2")
        assert feb_check.json["change_from_previous"] == 3000.0

    def test_update_recalculates_across_year_boundary(self, client, seeded_categories):
        """Updating December recalculates January's change_from_previous."""
        cash_id = seeded_categories["Checking"]["id"]

        # Create December 2023: 50000
        dec_response = client.post(
            "/api/networth",
            json={
                "month": 12,
                "year": 2023,
                "entries": [{"category_id": cash_id, "amount": 50000}],
            },
        )
        dec_id = dec_response.json["id"]

        # Create January 2024: 55000 (change = +5000)
        jan_response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cash_id, "amount": 55000}],
            },
        )
        assert jan_response.json["change_from_previous"] == 5000.0

        # Update December to 52000
        client.put(
            f"/api/networth/{dec_id}",
            json={"entries": [{"category_id": cash_id, "amount": 52000}]},
        )

        # January's change should now be 55000 - 52000 = 3000
        jan_check = client.get("/api/networth/2024/1")
        assert jan_check.json["change_from_previous"] == 3000.0

    def _create_snapshot(self, client, cash_id, year, month, amount):
        response = client.post(
            "/api/networth",
            json={
                "month": month,
                "year": year,
                "entries": [{"category_id": cash_id, "amount": amount}],
            },
        )
        assert response.status_code == 201
        return response.json

    def test_move_recalculates_old_next_month(self, client, seeded_categories):
        """Moving a snapshot away recalculates the month after its old position."""
        cash_id = seeded_categories["Checking"]["id"]
        self._create_snapshot(client, cash_id, 2025, 1, 1000)
        feb = self._create_snapshot(client, cash_id, 2025, 2, 1500)
        mar = self._create_snapshot(client, cash_id, 2025, 3, 1700)
        assert mar["change_from_previous"] == 200.0

        response = client.put(f"/api/networth/{feb['id']}", json={"month": 6})
        assert response.status_code == 200

        # March no longer has a previous month, like a fresh gap snapshot
        mar_check = client.get("/api/networth/2025/3")
        assert mar_check.json["change_from_previous"] == 0

    def test_move_recalculates_old_and_new_next_month(self, client, seeded_categories):
        """Moving a snapshot recalculates the old and the new next month."""
        cash_id = seeded_categories["Checking"]["id"]
        self._create_snapshot(client, cash_id, 2025, 1, 1000)
        feb = self._create_snapshot(client, cash_id, 2025, 2, 1500)
        self._create_snapshot(client, cash_id, 2025, 3, 1700)
        self._create_snapshot(client, cash_id, 2025, 7, 2000)
        self._create_snapshot(client, cash_id, 2025, 8, 2600)

        client.put(f"/api/networth/{feb['id']}", json={"month": 6})

        assert client.get("/api/networth/2025/3").json["change_from_previous"] == 0
        # July now follows the moved snapshot: 2000 - 1500
        assert client.get("/api/networth/2025/7").json["change_from_previous"] == 500.0
        assert client.get("/api/networth/2025/8").json["change_from_previous"] == 600.0

    def test_move_december_recalculates_january(self, client, seeded_categories):
        """Moving December away recalculates the following January."""
        cash_id = seeded_categories["Checking"]["id"]
        dec = self._create_snapshot(client, cash_id, 2024, 12, 50000)
        jan = self._create_snapshot(client, cash_id, 2025, 1, 55000)
        assert jan["change_from_previous"] == 5000.0

        client.put(f"/api/networth/{dec['id']}", json={"month": 6, "year": 2024})

        assert client.get("/api/networth/2025/1").json["change_from_previous"] == 0

    def test_move_into_old_next_month_slot(self, client, seeded_categories):
        """Moving a snapshot one month forward recalculates it and its neighbors."""
        cash_id = seeded_categories["Checking"]["id"]
        self._create_snapshot(client, cash_id, 2025, 1, 1000)
        feb = self._create_snapshot(client, cash_id, 2025, 2, 1500)
        self._create_snapshot(client, cash_id, 2025, 4, 1700)

        response = client.put(f"/api/networth/{feb['id']}", json={"month": 3})

        # March has no February before it; April follows March: 1700 - 1500
        assert response.json["change_from_previous"] == 0
        assert client.get("/api/networth/2025/4").json["change_from_previous"] == 200.0


class TestDisplayOrderValidation:
    """Tests for display_order validation."""

    def test_create_category_invalid_display_order(self, client, asset_group):
        """POST /api/networth/categories rejects non-integer display_order."""
        response = client.post(
            "/api/networth/categories",
            json={
                "name": "Test",
                "group_id": asset_group["id"],
                "display_order": "not_an_int",
            },
        )
        assert response.status_code == 400
        assert "display_order" in response.json["error"].lower()

    def test_update_category_invalid_display_order(self, client, asset_group):
        """PUT /api/networth/categories/<id> rejects non-integer display_order."""
        create_response = client.post(
            "/api/networth/categories",
            json={"name": "Test", "group_id": asset_group["id"]},
        )
        category_id = create_response.json["id"]

        response = client.put(
            f"/api/networth/categories/{category_id}",
            json={"display_order": "invalid"},
        )
        assert response.status_code == 400
        assert "display_order" in response.json["error"].lower()


# =============================================================================
# Forecast Tests
# =============================================================================


class TestForecast:
    """Tests for net worth forecast endpoint."""

    def test_forecast_no_snapshots(self, client):
        """GET /api/networth/forecast returns empty projections with no data."""
        response = client.get("/api/networth/forecast")
        assert response.status_code == 200
        data = response.json
        assert data["period"] == "quarter"
        assert data["months_ahead"] == 12
        assert data["monthly_change_rate"] == 0
        assert data["data_points_used"] == 0
        assert data["projections"] == []

    def test_forecast_single_snapshot(self, client, seeded_categories):
        """GET /api/networth/forecast with one snapshot returns zero rate."""
        cats = seeded_categories
        client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2025,
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 50000}],
            },
        )

        response = client.get("/api/networth/forecast")
        assert response.status_code == 200
        data = response.json
        # With only one snapshot, no change can be calculated
        assert data["monthly_change_rate"] == 0
        assert data["data_points_used"] == 0
        # But projections should still be generated (at flat rate)
        assert len(data["projections"]) == 12

    def test_forecast_two_snapshots(self, client, seeded_categories):
        """GET /api/networth/forecast calculates rate from two snapshots."""
        cats = seeded_categories

        # Create two snapshots with 2000 increase
        client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2025,
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 50000}],
            },
        )
        client.post(
            "/api/networth",
            json={
                "month": 2,
                "year": 2025,
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 52000}],
            },
        )

        response = client.get("/api/networth/forecast")
        assert response.status_code == 200
        data = response.json
        assert data["monthly_change_rate"] == 2000
        assert data["data_points_used"] == 1
        assert len(data["projections"]) == 12

        # First projection should be March 2025
        assert data["projections"][0]["month"] == 3
        assert data["projections"][0]["year"] == 2025
        # 52000 + 2000 = 54000
        assert data["projections"][0]["projected_net_worth"] == 54000

    def test_forecast_quarter_average(self, client, seeded_categories):
        """GET /api/networth/forecast averages over quarter by default."""
        cats = seeded_categories

        # Create 4 snapshots with varying changes
        client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2025,
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 50000}],
            },
        )
        client.post(
            "/api/networth",
            json={
                "month": 2,
                "year": 2025,
                # +1000
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 51000}],
            },
        )
        client.post(
            "/api/networth",
            json={
                "month": 3,
                "year": 2025,
                # +2000
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 53000}],
            },
        )
        client.post(
            "/api/networth",
            json={
                "month": 4,
                "year": 2025,
                # +3000
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 56000}],
            },
        )

        response = client.get("/api/networth/forecast")
        data = response.json
        # Average of last 3 months: (3000 + 2000 + 1000) / 3 = 2000
        assert data["monthly_change_rate"] == 2000
        assert data["data_points_used"] == 3

    def test_forecast_period_month(self, client, seeded_categories):
        """GET /api/networth/forecast?period=month uses only last month change."""
        cats = seeded_categories

        client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2025,
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 50000}],
            },
        )
        client.post(
            "/api/networth",
            json={
                "month": 2,
                "year": 2025,
                # +1000
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 51000}],
            },
        )
        client.post(
            "/api/networth",
            json={
                "month": 3,
                "year": 2025,
                # +3000
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 54000}],
            },
        )

        response = client.get("/api/networth/forecast?period=month")
        data = response.json
        assert data["period"] == "month"
        # Only uses most recent change (54000 - 51000 = 3000)
        assert data["monthly_change_rate"] == 3000
        assert data["data_points_used"] == 1

    def test_forecast_period_year(self, client, seeded_categories):
        """GET /api/networth/forecast?period=year uses 12 months of data."""
        cats = seeded_categories

        # Create 13 months of snapshots
        for i in range(13):
            month = (i % 12) + 1
            year = 2024 if i < 12 else 2025
            amount = 50000 + (i * 1000)
            client.post(
                "/api/networth",
                json={
                    "month": month,
                    "year": year,
                    "entries": [
                        {"category_id": cats["Checking"]["id"], "amount": amount}
                    ],
                },
            )

        response = client.get("/api/networth/forecast?period=year")
        data = response.json
        assert data["period"] == "year"
        # Average of all 12 months of changes = 1000 each
        assert data["monthly_change_rate"] == 1000
        assert data["data_points_used"] == 12

    def test_forecast_months_ahead(self, client, seeded_categories):
        """GET /api/networth/forecast?months_ahead=6 returns 6 projections."""
        cats = seeded_categories

        client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2025,
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 50000}],
            },
        )
        client.post(
            "/api/networth",
            json={
                "month": 2,
                "year": 2025,
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 52000}],
            },
        )

        response = client.get("/api/networth/forecast?months_ahead=6")
        data = response.json
        assert data["months_ahead"] == 6
        assert len(data["projections"]) == 6

    def test_forecast_invalid_period(self, client):
        """GET /api/networth/forecast rejects invalid period."""
        response = client.get("/api/networth/forecast?period=weekly")
        assert response.status_code == 400
        assert (
            response.json["error"]
            == "period must be one of: month, quarter, half_year, year"
        )

    def test_forecast_invalid_months_ahead(self, client):
        """GET /api/networth/forecast rejects invalid months_ahead."""
        response = client.get("/api/networth/forecast?months_ahead=0")
        assert response.status_code == 400

        response = client.get("/api/networth/forecast?months_ahead=37")
        assert response.status_code == 400

        response = client.get("/api/networth/forecast?months_ahead=not_a_number")
        assert response.status_code == 400

    def test_forecast_year_rollover(self, client, seeded_categories):
        """GET /api/networth/forecast handles year rollover correctly."""
        cats = seeded_categories

        # Create snapshot in November 2025
        client.post(
            "/api/networth",
            json={
                "month": 11,
                "year": 2025,
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 50000}],
            },
        )
        client.post(
            "/api/networth",
            json={
                "month": 12,
                "year": 2025,
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 51000}],
            },
        )

        response = client.get("/api/networth/forecast?months_ahead=3")
        data = response.json

        # Projections should roll into 2026
        assert data["projections"][0]["month"] == 1
        assert data["projections"][0]["year"] == 2026
        assert data["projections"][1]["month"] == 2
        assert data["projections"][1]["year"] == 2026

    def test_forecast_negative_change(self, client, seeded_categories):
        """GET /api/networth/forecast handles negative trends correctly."""
        cats = seeded_categories

        client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2025,
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 50000}],
            },
        )
        client.post(
            "/api/networth",
            json={
                "month": 2,
                "year": 2025,
                # -2000
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 48000}],
            },
        )

        response = client.get("/api/networth/forecast")
        data = response.json
        assert data["monthly_change_rate"] == -2000
        # First projection: 48000 - 2000 = 46000
        assert data["projections"][0]["projected_net_worth"] == 46000


class TestSnapshotChangePercent:
    """Tests for the month-over-month change_percent field (issue #56)."""

    def test_change_percent_zero_for_first_snapshot(self, client, seeded_categories):
        """First snapshot has no prior value, so change_percent is 0."""
        cats = seeded_categories
        response = client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 10000}],
            },
        )
        assert response.status_code == 201
        assert response.json["change_from_previous"] == 0.0
        assert response.json["change_percent"] == 0.0

    def test_change_percent_computed_from_previous(self, client, seeded_categories):
        """change_percent is the change relative to the previous net worth."""
        cats = seeded_categories
        client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 10000}],
            },
        )
        response = client.post(
            "/api/networth",
            json={
                "month": 2,
                "year": 2024,
                "entries": [{"category_id": cats["Checking"]["id"], "amount": 11000}],
            },
        )
        assert response.status_code == 201
        # +1000 on a 10000 base -> 10%
        assert response.json["change_from_previous"] == 1000.0
        assert response.json["change_percent"] == 10.0


# =============================================================================
# Market / Saved Split Tests (issue #261)
# =============================================================================


@pytest.fixture
def split_categories(client):
    """Investments carry market risk; cash and a loan do not."""
    assets = client.post(
        "/api/networth/groups", json={"name": "Assets", "group_type": "asset"}
    ).json
    loans = client.post(
        "/api/networth/groups", json={"name": "Loans", "group_type": "liability"}
    ).json

    def category(name, group, tracks_market=False):
        return client.post(
            "/api/networth/categories",
            json={
                "name": name,
                "group_id": group["id"],
                "tracks_market": tracks_market,
            },
        ).json

    return {
        "Investments": category("Investments", assets, tracks_market=True),
        "Cash": category("Cash", assets),
        "Loan": category("Loan", loans),
    }


def _snapshot(client, year, month, entries):
    """POST a snapshot from (category, amount[, contribution]) tuples."""
    payload = []
    for category, amount, *rest in entries:
        entry = {"category_id": category["id"], "amount": amount}
        if rest:
            entry["contribution"] = rest[0]
        payload.append(entry)
    response = client.post(
        "/api/networth", json={"year": year, "month": month, "entries": payload}
    )
    assert response.status_code == 201, response.json
    return response.json


class TestTracksMarketCategory:
    """Categories carry a tracks_market flag, false by default."""

    def test_defaults_to_false(self, client, asset_group):
        response = client.post(
            "/api/networth/categories",
            json={"name": "Checking", "group_id": asset_group["id"]},
        )
        assert response.status_code == 201
        assert response.json["tracks_market"] is False

    def test_create_and_update(self, client, asset_group):
        created = client.post(
            "/api/networth/categories",
            json={
                "name": "Funds",
                "group_id": asset_group["id"],
                "tracks_market": True,
            },
        ).json
        assert created["tracks_market"] is True

        updated = client.put(
            f"/api/networth/categories/{created['id']}",
            json={"tracks_market": False},
        ).json
        assert updated["tracks_market"] is False

        listed = client.get("/api/networth/categories").json
        assert listed[0]["tracks_market"] is False


class TestMarketSavedSplit:
    """market_change and saved_change split change_from_previous."""

    def test_issue_example(self, client, split_categories):
        """+3500 total: +2500 market, +1000 saved (500 + 200 + 300)."""
        cats = split_categories
        _snapshot(
            client,
            2024,
            1,
            [
                (cats["Investments"], 100000),
                (cats["Cash"], 10000),
                (cats["Loan"], -20000),
            ],
        )
        data = _snapshot(
            client,
            2024,
            2,
            [
                (cats["Investments"], 103000, 500),
                (cats["Cash"], 10200),
                (cats["Loan"], -19700),
            ],
        )

        assert data["change_from_previous"] == 3500.0
        assert data["market_change"] == 2500.0
        assert data["saved_change"] == 1000.0
        assert data["contributions_missing"] == []

        by_category = {e["category"]["name"]: e for e in data["entries"]}
        assert by_category["Investments"]["contribution"] == 500.0
        assert by_category["Cash"]["contribution"] is None

    def test_first_snapshot_reports_null(self, client, split_categories):
        cats = split_categories
        data = _snapshot(client, 2024, 1, [(cats["Investments"], 100000, 1000)])
        assert data["market_change"] is None
        assert data["saved_change"] is None
        assert data["contributions_missing"] == []

    def test_gap_month_reports_null(self, client, split_categories):
        """change_from_previous compares with the calendar month before; so does this."""
        cats = split_categories
        _snapshot(client, 2024, 1, [(cats["Investments"], 100000)])
        data = _snapshot(client, 2024, 3, [(cats["Investments"], 105000)])
        assert data["change_from_previous"] == 0.0
        assert data["market_change"] is None
        assert data["saved_change"] is None

    def test_null_contribution_is_zero_and_listed(self, client, split_categories):
        cats = split_categories
        _snapshot(client, 2024, 1, [(cats["Investments"], 100000)])
        data = _snapshot(client, 2024, 2, [(cats["Investments"], 103000)])
        assert data["market_change"] == 3000.0
        assert data["saved_change"] == 0.0
        assert data["contributions_missing"] == ["Investments"]

    def test_zero_contribution_is_not_missing(self, client, split_categories):
        cats = split_categories
        _snapshot(client, 2024, 1, [(cats["Investments"], 100000)])
        data = _snapshot(client, 2024, 2, [(cats["Investments"], 99000, 0)])
        assert data["market_change"] == -1000.0
        assert data["saved_change"] == 0.0
        assert data["contributions_missing"] == []

    def test_negative_contribution_is_money_taken_out(self, client, split_categories):
        """A 2000 sale moved to cash: market +1000, nothing saved overall."""
        cats = split_categories
        _snapshot(
            client, 2024, 1, [(cats["Investments"], 100000), (cats["Cash"], 5000)]
        )
        data = _snapshot(
            client,
            2024,
            2,
            [(cats["Investments"], 99000, -2000), (cats["Cash"], 7000)],
        )
        assert data["change_from_previous"] == 1000.0
        assert data["market_change"] == 1000.0
        assert data["saved_change"] == 0.0

    def test_new_category_uses_zero_previous(self, client, split_categories):
        cats = split_categories
        _snapshot(client, 2024, 1, [(cats["Cash"], 10000)])
        data = _snapshot(
            client,
            2024,
            2,
            [(cats["Cash"], 5000), (cats["Investments"], 5100, 5000)],
        )
        assert data["change_from_previous"] == 100.0
        assert data["market_change"] == 100.0
        assert data["saved_change"] == 0.0

    def test_category_dropped_from_snapshot_counts_as_zero(
        self, client, split_categories
    ):
        """No entry this month means 0 now, with an unknown contribution."""
        cats = split_categories
        _snapshot(client, 2024, 1, [(cats["Investments"], 1000), (cats["Cash"], 1000)])
        data = _snapshot(client, 2024, 2, [(cats["Cash"], 1000)])
        assert data["change_from_previous"] == -1000.0
        assert data["market_change"] == -1000.0
        assert data["saved_change"] == 0.0
        assert data["contributions_missing"] == ["Investments"]

    def test_loan_repayment_is_saved_not_market(self, client, split_categories):
        cats = split_categories
        _snapshot(client, 2024, 1, [(cats["Loan"], -20000), (cats["Cash"], 5000)])
        data = _snapshot(
            client, 2024, 2, [(cats["Loan"], -19700), (cats["Cash"], 5000)]
        )
        assert data["total_liabilities"] == -19700.0
        assert data["change_from_previous"] == 300.0
        assert data["market_change"] == 0.0
        assert data["saved_change"] == 300.0

    def test_update_replaces_contributions(self, client, split_categories):
        cats = split_categories
        _snapshot(client, 2024, 1, [(cats["Investments"], 100000)])
        created = _snapshot(client, 2024, 2, [(cats["Investments"], 103000)])
        response = client.put(
            f"/api/networth/{created['id']}",
            json={
                "entries": [
                    {
                        "category_id": cats["Investments"]["id"],
                        "amount": 103000,
                        "contribution": 500,
                    }
                ]
            },
        )
        assert response.status_code == 200
        assert response.json["market_change"] == 2500.0
        assert response.json["saved_change"] == 500.0
        assert response.json["contributions_missing"] == []

    def test_split_follows_edits_to_previous_month(self, client, split_categories):
        cats = split_categories
        first = _snapshot(client, 2024, 1, [(cats["Investments"], 100000)])
        _snapshot(client, 2024, 2, [(cats["Investments"], 103000, 500)])
        client.put(
            f"/api/networth/{first['id']}",
            json={
                "entries": [
                    {"category_id": cats["Investments"]["id"], "amount": 101000}
                ]
            },
        )
        data = client.get("/api/networth/2024/2").json
        assert data["change_from_previous"] == 2000.0
        assert data["market_change"] == 1500.0
        assert data["saved_change"] == 500.0

    def test_list_includes_split(self, client, split_categories):
        cats = split_categories
        _snapshot(client, 2024, 1, [(cats["Investments"], 100000)])
        _snapshot(client, 2024, 2, [(cats["Investments"], 103000, 500)])
        listed = client.get("/api/networth").json
        assert [s["market_change"] for s in listed] == [2500.0, None]
        assert [s["saved_change"] for s in listed] == [500.0, None]

    def test_invalid_contribution_rejected(self, client, split_categories):
        cats = split_categories
        for bad in ("lots", True, "Infinity"):
            response = client.post(
                "/api/networth",
                json={
                    "year": 2024,
                    "month": 1,
                    "entries": [
                        {
                            "category_id": cats["Investments"]["id"],
                            "amount": 1,
                            "contribution": bad,
                        }
                    ],
                },
            )
            assert response.status_code == 400
            assert "contribution" in response.json["error"]

    def test_snapshots_without_contributions_keep_their_fields(
        self, client, seeded_categories
    ):
        """No tracked categories: every existing field as before, all of it saved."""
        cats = seeded_categories
        client.post(
            "/api/networth",
            json={
                "month": 1,
                "year": 2024,
                "entries": [
                    {"category_id": cats["Checking"]["id"], "amount": 10000},
                    {"category_id": cats["Student Loan"]["id"], "amount": -5000},
                ],
            },
        )
        data = client.post(
            "/api/networth",
            json={
                "month": 2,
                "year": 2024,
                "entries": [
                    {"category_id": cats["Checking"]["id"], "amount": 11000},
                    {"category_id": cats["Student Loan"]["id"], "amount": -4500},
                ],
            },
        ).json

        assert data["total_assets"] == 11000.0
        assert data["total_liabilities"] == -4500.0
        assert data["net_worth"] == 6500.0
        assert data["change_from_previous"] == 1500.0
        assert data["change_percent"] == 30.0
        assert data["personal_wealth"] == 6500.0
        assert data["company_wealth"] == 0.0
        assert data["by_group"] == {"Cash": 11000.0}
        assert data["liabilities_by_group"] == {"Loans": 4500.0}
        assert data["entries"][0]["contribution"] is None
        assert data["entries"][0]["category"]["tracks_market"] is False
        assert data["market_change"] == 0.0
        assert data["saved_change"] == 1500.0
        assert data["contributions_missing"] == []
