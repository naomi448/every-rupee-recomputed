# Every Rupee Recomputed — a GST invoice verifier that measures its own silent errors
*Patram Innovision, Track 1 (Playground) — write-up, 22 Dec 2026. All figures from Yan-pasted Playground JSON, 20/20 cases verified.*

## Problem
Accounts-payable teams do not fear an invoice the system flags — they fear the one it pays wrongly without a word. A vision model that extracts a GST invoice "helpfully" can silently repair a wrong total, misread Indian lakh grouping (₹1,18,000), or invent a missing place of supply, and the payment goes out. We built a verifier whose headline metric is therefore not extraction accuracy but the **silent-error rate**: how often a wrong document is auto-approved.

## What we built
A Patram Playground workflow ("Every Rupee Recomputed v2", adapted from the stock Invoice batch template — the mechanism is not our claim; the evaluation is):
1. **Classify gate** — non-GST documents are rejected before extraction.
2. **Extract exactly as printed** — supplier/buyer GSTINs, invoice no./date, place of supply, taxable total, split CGST/SGST/IGST rates and amounts, round-off, grand total and total-in-words, line items. Hints forbid computing, correcting or guessing; absent heads are 0.
3. **Check in code, not by model** — deterministic rules recompute line amounts (qty × rate − discount), tax from split rates, tax type from supplier state vs place-of-supply code, and taxable + tax + round-off = grand total (₹1 tolerance), plus GSTIN validity and required-field checks.
4. **Route** — hard failures (tax type, grand total) reject; softer mismatches go to human review; clean documents auto-approve.

The same rule set is implemented locally (validator V1–V8) so every Playground extraction can be re-scored reproducibly, including two rules the Playground formula language cannot express: amount-in-words vs figures, and buyer-GSTIN checksum. We label those as local-only wherever they matter.

## Evaluation design
20 synthetic GST invoices (fictitious companies/GSTINs, checksum-valid, SHA-256 frozen): 8 clean (intra/inter-state, multi-line, discount, paise round-off, lakh-format total, services SAC, B2C), 6 messy (skew, blur, PAID stamp over total, handwritten correction, bilingual header, shadow), 6 adversarial with planted errors (₹500 arithmetic error, words≠figures, wrong IGST type, malformed GSTIN, missing place of supply, non-invoice cash receipt). One Patram 1.5 run per case; extractions captured verbatim via the Playground Copy-JSON button (no hand transcription). 14 fields scored per invoice against ground truth.

## Results (20/20 verified)
| Metric | Extraction only | + validation |
|---|---|---|
| Field accuracy | 97.4% (266 checks) | 97.4% |
| Document exact-match | 16/19 | 16/19 |
| Adversarial caught (not auto-approved) | 0/6 | **6/6** |
| Silent errors | 7 | **0** (0/12 auto-approved) |
| False alarms (clean+messy) | — | 2/14 |
| Auto / review / reject | 20/0/0 | 12/3/5 |

Decisions are the local validator recomputed over the verbatim extractions; Playground route/checks were not in the copied JSON and are not claimed.

## What Patram actually did — findings
- **Faithful, not helpful — mostly.** Planted errors were extracted as printed (₹35,900 wrong total, words≠figures, wrong IGST, 14-char GSTIN), so deterministic checks could catch all six adversarial cases. Messy documents (skew, stamp, handwriting, shadow) extracted exactly.
- **Lakh grouping fails 10×.** ₹1,00,000 / ₹1,18,000 were read as 1,000,000 / 1,180,000 while CGST/SGST were correct — a clean invoice false-rejected, but loudly, not silently. Indian-format numbers are the single biggest extraction risk we found.
- **One hallucination.** With place of supply not printed, Patram invented "Mumbai, Maharashtra (27)" despite a never-guess hint — caught, but for the wrong reason. Missing-field hallucination is exactly what silent-error measurement exists to expose.
- **Small format slips:** absent tax heads returned as null instead of 0 (the submitted workflow's formulas are made null-tolerant with sum(), verified on TC08: 11/11 checks, auto_approve), an "18%" rate string, one buyer-GSTIN letter dropped under blur.

## Limitations
n=20 synthetic documents, one run each, no repeats; synthetic layouts are cleaner than real supplier scans; line items are absent from copied JSON so per-line recomputation is scored locally only; words-vs-figures and buyer-GSTIN checksum are local-only rules. Results should be read as a measured pilot, not a production claim.

## Impact
For an SME paying hundreds of GST invoices a month, the workflow turns "trust the extraction" into an auditable split: auto-approve the provably consistent majority, send the rest to a human with the exact failed rule attached. In our test that split caught every planted error with zero silent approvals — and, just as usefully, showed precisely where Patram still needs guardrails (lakh formatting, missing fields).
