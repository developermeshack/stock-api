"""Stock API: a JSON API for tracking stock in a small shop."""
import os
import secrets
import sqlite3
import sys
from pathlib import Path

from flask import Flask, abort, g, jsonify, request
from werkzeug.exceptions import HTTPException

HERE = Path(__file__).parent
MAX_NUMBER = 1_000_000


def text(data, field, longest=100):
    value = data.get(field)
    if not isinstance(value, str) or not value.strip() or len(value) > longest:
        abort(400, f"'{field}' must be text of 1 to {longest} characters.")
    return value.strip()


def number(data, field, default=None, lowest=0):
    value = data.get(field, default)
    if not isinstance(value, int) or isinstance(value, bool) or not lowest <= value <= MAX_NUMBER:
        abort(400, f"'{field}' must be a whole number from {lowest} to {MAX_NUMBER}.")
    return value


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400, "Send a JSON object.")
    return data


def create_app(api_key, database=None):
    app = Flask(__name__)
    app.config["DATABASE"] = str(database or HERE / "stock.db")

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        if "db" in g:
            g.pop("db").close()

    with app.app_context():
        db().executescript((HERE / "schema.sql").read_text())

    @app.errorhandler(HTTPException)
    def as_json(error):
        return jsonify(error=error.description), error.code

    @app.before_request
    def check_key():
        sent = request.headers.get("X-API-Key", "")
        if not secrets.compare_digest(sent.encode(), api_key.encode()):
            abort(401, "Send a valid X-API-Key header.")

    def find(product_id):
        product = db().execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        return product or abort(404, "No such product.")

    @app.get("/products")
    def list_products():
        search = request.args.get("search", "")
        query = "SELECT * FROM products WHERE (instr(lower(name), lower(?)) OR instr(lower(sku), lower(?)))"
        if request.args.get("low") == "1":
            query += " AND quantity <= reorder_level"
        rows = db().execute(query + " ORDER BY name", (search, search))
        return jsonify([dict(row) for row in rows])

    @app.post("/products")
    def create_product():
        data = body()
        values = (text(data, "sku", 40), text(data, "name"), number(data, "reorder_level", 0))
        try:
            with db() as connection:
                product_id = connection.execute(
                    "INSERT INTO products (sku, name, reorder_level) VALUES (?, ?, ?)", values
                ).lastrowid
        except sqlite3.IntegrityError:
            abort(409, "A product with that SKU already exists.")
        return jsonify(dict(find(product_id))), 201

    @app.get("/products/<int:product_id>")
    def get_product(product_id):
        return jsonify(dict(find(product_id)))

    @app.get("/products/<int:product_id>/movements")
    def list_movements(product_id):
        find(product_id)
        rows = db().execute(
            "SELECT id, change, reason, created_at FROM movements WHERE product_id = ? ORDER BY id",
            (product_id,),
        )
        return jsonify([dict(row) for row in rows])

    @app.post("/products/<int:product_id>/movements")
    def move_stock(product_id):
        find(product_id)
        data = body()
        change = number(data, "change", lowest=-MAX_NUMBER)
        if change == 0:
            abort(400, "'change' cannot be zero.")
        reason = text(data, "reason")
        # The check and the update are one statement, so two sales at once can't oversell.
        with db() as connection:
            updated = connection.execute(
                "UPDATE products SET quantity = quantity + ? WHERE id = ? AND quantity + ? >= 0",
                (change, product_id, change),
            ).rowcount
            if updated:
                connection.execute(
                    "INSERT INTO movements (product_id, change, reason) VALUES (?, ?, ?)",
                    (product_id, change, reason),
                )
        if not updated:
            abort(409, "Not enough stock.")
        return jsonify(dict(find(product_id))), 201

    return app


if __name__ == "__main__":
    key = os.environ.get("API_KEY")
    if not key:
        sys.exit("Set the API_KEY environment variable first.")
    create_app(key).run()
