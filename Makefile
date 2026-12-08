.PHONY: dev-backend dev-frontend test seed bench bench-validate bench-setup-mem0 bench-mem0 bench-heldout

dev-backend:
	cd backend && uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-frontend:
	cd frontend && npm run dev

test:
	cd backend && uv run pytest -v

seed:
	cd backend && uv run python -m app.store.seed_cli

bench-validate:
	uv run --project backend python benchmarks/validate_dataset.py

bench-setup-mem0:
	uv venv benchmarks/.venv-mem0 --python 3.11 && uv pip install --python benchmarks/.venv-mem0 -r benchmarks/requirements-mem0.txt

bench:
	uv run --project backend python benchmarks/validate_dataset.py
	uv run --project backend python benchmarks/run_bench.py --runs 3

bench-mem0:
	uv run --project backend python benchmarks/run_bench.py --systems mem0 --runs 3 --merge-existing

bench-heldout:
	uv run --project backend python benchmarks/run_bench.py --dataset benchmarks/data/heldout.json --results-dir benchmarks/results/heldout --runs 3
