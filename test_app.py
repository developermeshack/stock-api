import pytest

from app import create_app


@pytest.fixture
def client(tmp_path):
    client = create_app("test-key", tmp_path / "test.db").test_client()
    client.environ_base["HTTP_X_API_KEY"] = "test-key"
    return client


@pytest.fixture
def product(client):
    data = {"sku": "TEA-1", "name": "Tea leaves", "reorder_level": 5}
    return client.post("/products", json=data).get_json()


def move(client, change, reason="count"):
    return client.post("/products/1/movements", json={"change": change, "reason": reason})


def test_key_is_required(client):
    response = client.get("/products", headers={"X-API-Key": "wrong"})
    assert response.status_code == 401
    assert "error" in response.get_json()


def test_new_product_starts_at_zero(product):
    assert product["quantity"] == 0


def test_stock_in_and_out(client, product):
    assert move(client, 20, "delivery").get_json()["quantity"] == 20
    assert move(client, -3, "sale").get_json()["quantity"] == 17
    history = client.get("/products/1/movements").get_json()
    assert [entry["change"] for entry in history] == [20, -3]


def test_cannot_oversell(client, product):
    move(client, 2)
    assert move(client, -3).status_code == 409
    assert client.get("/products/1").get_json()["quantity"] == 2
    assert len(client.get("/products/1/movements").get_json()) == 1


def test_low_stock_and_search(client, product):
    client.post("/products", json={"sku": "SUG-1", "name": "Sugar"})
    move(client, 50)
    assert [p["sku"] for p in client.get("/products?low=1").get_json()] == ["SUG-1"]
    assert [p["sku"] for p in client.get("/products?search=TEA").get_json()] == ["TEA-1"]
    assert client.get("/products?search=%25").get_json() == []


def test_duplicate_sku(client, product):
    assert client.post("/products", json={"sku": "TEA-1", "name": "Other"}).status_code == 409


@pytest.mark.parametrize("data", [
    None, [], {}, {"sku": "A"}, {"sku": "A", "name": " "},
    {"sku": "A", "name": "B", "reorder_level": -1}, {"sku": "A", "name": "B", "reorder_level": True},
])
def test_bad_products(client, data):
    assert client.post("/products", json=data).status_code == 400


@pytest.mark.parametrize("change", [0, 1.5, "2", None, 10**9])
def test_bad_movements(client, product, change):
    assert move(client, change).status_code == 400


def test_missing_product_is_json(client):
    response = client.get("/products/99")
    assert response.status_code == 404
    assert response.get_json() == {"error": "No such product."}
