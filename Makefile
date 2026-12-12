PY = .venv/Scripts/python -u

.PHONY: setup lint typecheck test verify reproduce

setup:
	uv pip install --python .venv/Scripts/python.exe -e ".[dev]" ../lob-simulator

lint:
	$(PY) -m ruff check .

typecheck:
	$(PY) -m mypy

test:
	$(PY) -m pytest tests -q

verify:
	$(PY) scripts/verify_claims.py --strict

reproduce: test
	@echo "experiment targets are added as the stages land"
