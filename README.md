# Zippto Night Owl — Executive Decision Dashboard

- **Live App:** https://zippto-night-owl-eznziuav9xkjipv53bzb6ty.streamlit.app
- **Logic:** UTC-to-IST (`00:00–03:59`), deduplication, city alias mapping, and fixed ₹2,300/night store overhead (including 0-order store-nights).
-## Setup & Run Locally
1. Install dependencies: `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (no real secrets in git).
3. Start local infra (if using Compose): `docker compose up -d`
4. Run Inventory API: `uvicorn inventory_app:app --host 0.0.0.0 --port 8000`

## Live Demo & Endpoints
- Swagger Docs: https://blinkhut-flash-sale.onrender.com/docs
- `POST /api/eval/setup`
- `POST /api/cart/reserve`

## Feature Status & AI Usage
- Working: FastAPI routes, live Render deployment, Swagger UI.
- Pending: Full Redis/Postgres persistence across all three services, automated load tests.
- AI Usage: Used AI assistance for scaffolding, debugging deployment commands, and drafting documentation; all code and trade-offs reviewed manually.
-
