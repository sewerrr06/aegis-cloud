.PHONY: demo up down test lint logs benchmark
demo: up
up:
	cd ui && npm ci && npm run build
	docker compose up --build -d
	curl -fsS --retry 20 --retry-all-errors --retry-delay 1 http://127.0.0.1:8765/health/ready
down:
	docker compose down
test:
	docker compose exec -T api python -m pytest -p no:cacheprovider -q
	cd ui && npm test
lint:
	uvx ruff check --isolated --select E9,F *.py
	cd ui && npx tsc --noEmit
logs:
	docker compose logs -f
benchmark:
	docker compose exec -T api python -m pytest -p no:cacheprovider -s -k test_large
	docker compose exec -T api python benchmark.py
