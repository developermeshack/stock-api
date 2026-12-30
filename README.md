# Stock API

A JSON API for tracking stock in a small shop. It records every delivery and sale, refuses to sell stock that isn't there, and lists what needs reordering.

**Built with:** Python, Flask, SQLite

## Run it

```
python3 -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
export API_KEY=choose-a-long-random-key      # Windows: set API_KEY=...
python app.py
```

## Use it

Send your key in the `X-API-Key` header with every request.

| Request | What it does |
|---|---|
| `GET /products` | List products. Add `?search=tea` or `?low=1` for low stock |
| `POST /products` | Add a product: `sku`, `name`, optional `reorder_level` |
| `GET /products/1` | Show one product |
| `POST /products/1/movements` | Change stock: `change` (such as 20 or -3) and `reason` |
| `GET /products/1/movements` | Show the stock history |

```
curl -X POST http://localhost:5000/products/1/movements \
  -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d '{"change": -3, "reason": "sale"}'
```

Errors come back as JSON, such as `{"error": "Not enough stock."}` with status 409.

## Test it

```
pytest
```

**Limits:** one shared key for everyone, no paging on long lists, and SQLite suits one shop rather than many busy branches.
