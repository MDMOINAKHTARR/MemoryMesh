.PHONY: dev-backend dev-frontend test seed

dev-backend:
	cd backend && uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-frontend:
	cd frontend && npm run dev

test:
	cd backend && uv run pytest -v

seed:
	cd backend && uv run python -m app.store.seed_cli
