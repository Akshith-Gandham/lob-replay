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
	$(PY) scripts/16_ac_analyze.py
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

# spec, sanitizer and Stage 3 pipelines (hours; needs quint under tools/quint, WSL Ubuntu, ITCH events)
reproduce-extra:
	tools/quint/node_modules/.bin/quint run specs/lob_matching.qnt --main=lob_matching --max-samples=20000 --max-steps=12 --n-traces=20000 --out-itf='data/itf_big/t_{seq}.itf.json' --invariant=allInvariants
	$(PY) scripts/14_spec_replay.py --traces 'data/itf_big/*.itf.json' --out results/spec_replay.json
	bash scripts/run_ac.sh dev 4
	bash scripts/run_ac.sh test 4
	$(PY) scripts/17_latency.py
