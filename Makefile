.PHONY: api-check web-check check e2e

api-check:
	cd api && .venv/bin/ruff check .
	cd api && .venv/bin/mypy app tests
	cd api && .venv/bin/pytest -v

web-check:
	cd web && npm run lint
	cd web && npm run typecheck
	cd web && npm test
	cd web && npm run build

check: api-check web-check

e2e:
	cd web && npm run test:e2e
