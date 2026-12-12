# Rerun log

One line per rerun of a scored run, with the reason. First-run numbers stay reported.

## 2026-12-12 Stage 1 reconciliation, run 1 -> run 2

- Run 1 (`results/run1_dev`, `results/run1_test`): first scored run of the frozen Stage 1 code on the 5 test days (and 2 dev days). `src/lobreplay/refbook.py` was edited (per-level membership added for the queue models, no change to reconciliation logic) while the batch was running, so manifests for 07302019, 08302019 and 10302019 carry `dirty: true` and an older `git_sha`. The numbers are valid but not provenance-clean.
- Run 2 (`results/dev`, `results/test`): identical command (`scripts/run_recon_all.sh`) on a clean tree, so the final claims cite clean manifests.
- Run 1 headline, kept as reported: test days 25,327,251 messages compared, 0 mismatches, 0 bad engine executions; E head-hit rate minimum 96.88%, so the "at least 98.5% on every ticker-day" prediction is a miss (see HYPOTHESES.md).

## 2026-12-12 Stage 2 dev selection, run 1 -> run 2

Dev selection (A-S, fixed, skew grids under M2 at zero latency) was rerun because a sanity check showed M4 above M2 in fills; M4 and the through-trade rule were corrected in `src/lobreplay/queue.py`. Run 1 was never used for a scored claim. Test days had not been touched.
