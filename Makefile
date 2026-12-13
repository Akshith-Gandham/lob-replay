PY = .venv/Scripts/python -u

.PHONY: setup lint typecheck test verify reproduce reproduce-full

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

# regenerates summaries, claims, figures and checks every README number from the committed result JSONs
reproduce: test
	$(PY) scripts/10_analyze.py
	$(PY) scripts/11_summaries.py > /dev/null
	$(PY) scripts/12_make_claims.py
	$(PY) scripts/13_plots.py
	$(PY) scripts/verify_claims.py

# raw-data pipeline (needs the 7 ITCH files under data/raw, about 31 GB; hours of CPU)
reproduce-full:
	bash scripts/run_recon_all.sh results
	$(PY) scripts/08_make_jobs.py --split dev --out logs/jobs_dev
	bash scripts/run_stage2.sh dev 8
	$(PY) scripts/09_select.py
	$(PY) scripts/08_make_jobs.py --split test --out logs/jobs_test
	bash scripts/run_stage2.sh test 8
	$(MAKE) reproduce
