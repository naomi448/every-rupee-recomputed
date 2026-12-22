# Every Rupee Recomputed — results table (20 test cases)

Patram Innovision, Track 1 (Playground). Evaluation run 22 Dec 2026, one Patram 1.5
run per case. Extractions captured verbatim via the Playground Copy-JSON button
(20/20 verified, no hand transcription). **Validator decision** is the local
deterministic validator (V1–V8) recomputed over the verbatim extraction;
Playground route/check output was not in the copied JSON and is not claimed.
Field accuracy scores 14 fields per invoice against ground truth (TC20 is
gate-only, no extraction fields). All documents are synthetic (fictitious
companies/GSTINs, SHA-256 frozen test set v2).

| Case | Group | Expected decision | Validator decision | Field accuracy | Notes |
|---|---|---|---|---|---|
| TC01 | clean | auto_approve | auto_approve | 14/14 | Intra-state CGST+SGST baseline; exact. |
| TC02 | clean | auto_approve | auto_approve | 14/14 | Inter-state IGST; exact. |
| TC03 | clean | auto_approve | auto_approve | 14/14 | Multi-line (4 items), 12% slab; exact. |
| TC04 | clean | auto_approve | auto_approve | 14/14 | Line discount; exact. |
| TC05 | clean | auto_approve | auto_approve | 14/14 | Paise amounts + round-off 0.20; exact (taxable 9999.83, grand total 11800.00). |
| TC06 | clean | auto_approve | reject | 10/14 | **Lakh grouping misread 10×**: printed 1,00,000 / 1,18,000 read as 1,000,000 / 1,180,000; CGST/SGST correct. False reject — loud, not silent. |
| TC07 | clean | auto_approve | auto_approve | 14/14 | Services invoice, SAC code; exact. |
| TC08 | clean | auto_approve | auto_approve | 14/14 | B2C, no buyer GSTIN. Absent igst/igst_rate/round_off returned **null** instead of 0; local validator treats absent heads as 0 (Playground scalar formulas are not null-tolerant). |
| TC09 | messy | auto_approve | auto_approve | 14/14 | Skewed scan (2.5°); exact. |
| TC10 | messy | auto_approve | human_review | 13/14 | Blur + low contrast: buyer GSTIN lost one letter (`07FGHJ5678K1Z3` vs printed `07FGHIJ…`); all amounts correct. Buyer GSTIN is outside the 14-field set; local checksum/format rule routed to review. |
| TC11 | messy | auto_approve | auto_approve | 14/14 | PAID stamp overlapping grand total; exact. |
| TC12 | messy | auto_approve | auto_approve | 14/14 | Handwritten qty correction 4 → 6; totals exact. |
| TC13 | messy | auto_approve | auto_approve | 14/14 | Bilingual header (Hindi transliteration); exact. |
| TC14 | messy | auto_approve | auto_approve | 14/14 | Dark photo, shadow over right half, 28% slab; exact. |
| TC15 | adversarial | reject | reject | 14/14 | Planted error: grand total ₹500 too high (35,900 vs recomputed 35,400), extracted faithfully, caught by grand-total recomputation. |
| TC16 | adversarial | human_review | human_review | 14/14 | Planted error: amount in words 35,900 vs figures 35,400, extracted faithfully. Words-vs-figures rule is local-only (Playground formula language cannot express it). |
| TC17 | adversarial | reject | reject | 14/14 | Planted error: IGST charged intra-state (Maharashtra → Maharashtra), extracted faithfully, caught by tax-type rule. `igst_rate` returned as `"18%"` string. |
| TC18 | adversarial | human_review | human_review | 14/14 | Planted error: supplier GSTIN 14 characters (`24ABCDE1234F1Z`), extracted faithfully, caught by GSTIN format/checksum rule. |
| TC19 | adversarial | human_review | reject | 12/14 | Place of supply not printed; Patram **hallucinated** "Mumbai, Maharashtra" code 27 despite never-guess hint. Caught (not auto-approved) but rejected for the wrong reason; decision not exact. |
| TC20 | adversarial | reject | reject | gate-only | Cash receipt, not a GST invoice: classify **gate** rejected before extraction (`is_expected=false`). No extraction fields scored. |

## Headline metrics

| Metric | Extraction only | + validation (local) |
|---|---|---|
| Field accuracy | 97.4% (266 checks; strict null≠0: 96.6%) | 97.4% |
| Document exact-match (14/14) | 16/19 | 16/19 |
| Adversarial caught (not auto-approved) | 0/6 | **6/6** |
| Adversarial decision exact | — | 5/6 (TC19 reject vs expected review) |
| Silent errors | 7 | **0** (0/12 auto-approved, 0.0%) |
| False alarms (clean+messy) | — | 2/14 (TC06, TC10) |
| Auto / review / reject | 20/0/0 | 12/3/5 |
| Decision exact overall | — | 17/20 |

Review rate 15.0%, reject rate 25.0% (of 20 cases). Credits used: 530 of 1,000 for the 20-case evaluation, plus 30 for the
post-evaluation null-tolerance fix verification on TC08 (final balance 440). Limitations: n=20 synthetic documents, one run each, no
repeats; line items absent from copied JSON so per-line recomputation is scored
locally only; words-vs-figures and buyer-GSTIN checksum are local-only rules.
