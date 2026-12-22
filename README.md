# Every Rupee Recomputed

A GST invoice verifier built on the BharatGen **Patram 1.5 Playground** (Patram Innovision Hackathon, Track 1: Paperwork on Autopilot).

Patram extracts invoice fields **exactly as printed** — never computed, corrected, or guessed. Deterministic code rules then recompute every rupee: line amounts, tax, tax type (CGST+SGST vs IGST by place of supply), grand total, GSTIN validity, required fields, and sanity. Each invoice is routed to `auto_approve`, `human_review`, or `reject`. A document gate rejects non-invoices before extraction.

The headline metric is the **silent-error rate**: invoices auto-approved despite being wrong.

## Results (20 synthetic cases: 8 clean, 6 messy, 6 adversarial)

- Field accuracy **97.4%**, document exact-match **16/19** invoices
- **Silent errors 0/12** auto-approved (extraction-only ablation: 7 silent)
- Adversarial cases caught **6/6** (planted arithmetic error, words≠figures, wrong tax type, malformed GSTIN, missing place of supply, non-invoice receipt)
- False alarms on clean+messy **2/14** (lakh-format total misread 10×, buyer GSTIN dropped letter under blur)

All documents are synthetic. Decisions in the results table are recomputed by the local validator from the recorded extractions; the Playground workflow implements the same rules in its Check block (null tax heads handled via `sum()`, verified 11/11 checks, route `auto_approve` on the B2C case).

## Files

- `workflow-final.json` — Playground workflow export (import via Share → paste JSON)
- `ground_truth.json`, `results.json`, `results-table.md/.csv` — test cases and measured results
- `validator.py`, `metrics.py` — deterministic rules and scoring
- `generator.py` — synthetic invoice generator (test-case PNGs ship in the submission bundle)
- `writeup.md` — 2-page write-up

## Reproduce

1. Import `workflow-final.json` into the Patram Playground (Share → paste JSON).
2. Run it on a synthetic invoice; read the Decision route.
3. Locally: `python3 validator.py` / `python3 metrics.py` against `results.json` and `ground_truth.json`.
