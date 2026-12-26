# Blinkhut Flash Sale — Architecture

## Overview
Modular backend designed for flash-sale traffic spikes, split into three FastAPI services:
- `inventory_app.py`: Stock setup and cart reservation endpoints (`/api/eval/setup`, `/api/cart/reserve`).
- `checkout_app.py`: Order flow and payment webhook verification.
- `catalog_app.py`: Catalog reads and product metadata.

## Data Flow & Concurrency
- Current live deployment (`inventory_app.py` on Render) uses in-memory structures for quick evaluation and Swagger docs (`/docs`).
- Target production design uses:
  - **Redis**: Atomic stock check-and-decrement (Lua script) with TTL reservation keys.
  - **PostgreSQL**: Durable orders, idempotency keys, and transactional outbox.
  - **Docker Compose**: Local orchestration for app services, Postgres, and Redis.

## Trade-offs & Limitations
- In-memory `STOCK` dictionary is not safe against multi-worker race conditions under heavy concurrency.
- Render free tier spins down on inactivity, causing cold-start delays on the first request.
- Next steps: wire persistent Redis/Postgres across all services, add load tests, and enforce distributed locking.
-
