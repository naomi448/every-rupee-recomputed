"""Metrics for 'Every Rupee Recomputed' (Patram Innovision Track 1).

Scores a results.json (extractions, e.g. from Patram Playground runs)
against ground_truth.json: field accuracy over 14 fields/doc, document
exact-match, silent-error rate, planted-error catch rate, false-alarm
rate, review rate, plus an extraction-only ablation (no validation layer:
everything extracted is auto-approved) to show what validation buys.

Usage:
    python3 metrics.py results.json [--gt ground_truth.json] [--out report.md]

results.json format: a list of extraction dicts (schema in
riset-konsep.md section 2), or {"cases": [...]} / {"results": [...]}.
Each entry needs case_id. Decisions are recomputed with validator.py so
the numbers are reproducible from the extractions alone.

Playground batch format (added 2026-12-22 for batch 1, TC01-TC05):
entries may instead be {"case_id": ..., "extraction": {...flat fields
as reported by the Playground...}, "playground_route": ...,
"checks_passed": n, "checks_total": n, "credits_used": n}. Such
entries are normalised to the nested schema by normalize_result():
flat supplier/buyer name+gstin, place_of_supply_code, split
cgst_rate/sgst_rate/igst_rate summed into tax.rate_percent,
DD/MM/YYYY dates converted to ISO, and document_type "TAX INVOICE"
mapped to "gst_tax_invoice". Verbatim values stay untouched in
results.json; normalisation happens only in memory for scoring.
--present-only scores only cases present in results (interim batches)
instead of counting not-yet-run cases as field failures.
"""
import argparse
import json
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validator import parse_money, parse_percent, validate, words_to_number

MONEY_TOL = 1.0

# 14 scored fields per document (riset-konsep.md section 3)
FIELDS = ["invoice_no", "invoice_date", "supplier_gstin",
          "place_of_supply_state_code", "taxable_total", "tax_type",
          "tax_rate_percent", "cgst", "sgst", "igst", "round_off",
          "grand_total", "words_match", "decision"]


def field_value(doc, field, decision=None):
    tax = doc.get("tax") or {}
    supplier = doc.get("supplier") or {}
    if field == "supplier_gstin":
        v = supplier.get("gstin")
        return v.strip().upper() if isinstance(v, str) else v
    if field == "tax_type":
        v = tax.get("type")
        return v.strip().upper() if isinstance(v, str) else v
    if field == "tax_rate_percent":
        return tax.get("rate_percent")
    if field in ("cgst", "sgst", "igst"):
        return tax.get(field)
    if field == "words_match":
        words = doc.get("grand_total_in_words")
        total = parse_money(doc.get("grand_total"))
        if not words or total is None:
            return None
        parsed = words_to_number(words)
        if parsed is None:
            return False
        return abs(parsed - total) <= MONEY_TOL
    if field == "decision":
        return decision
    return doc.get(field)


def values_match(field, expected, actual):
    if expected is None or actual is None:
        return expected is None and actual is None
    if field in ("taxable_total", "cgst", "sgst", "igst", "round_off",
                 "grand_total", "tax_rate_percent"):
        e, a = parse_money(expected), parse_money(actual)
        if e is None or a is None:
            return False
        return abs(e - a) <= MONEY_TOL
    if field == "place_of_supply_state_code":
        return str(expected).zfill(2) == str(actual).zfill(2)
    if isinstance(expected, str) and isinstance(actual, str):
        return expected.strip().lower() == actual.strip().lower()
    return expected == actual


def score(gt_cases, results, reference_date=None):
    """Return (summary dict, per-case rows)."""
    ref = reference_date or date(2026, 12, 29)  # after all invoice dates
    by_id = {r["case_id"]: r for r in results}
    rows = []
    field_hits = {f: 0 for f in FIELDS}
    field_total = {f: 0 for f in FIELDS}

    for gt in gt_cases:
        cid = gt["case_id"]
        res = by_id.get(cid)
        expected_decision = gt["expected_decision"]
        if res is None:
            rows.append({"case_id": cid, "group": gt["group"],
                         "present": False, "fields_correct": 0,
                         "exact_match": False, "decision": None,
                         "expected_decision": expected_decision,
                         "planted_error": gt.get("planted_error")})
            for f in FIELDS:
                field_total[f] += 1
            continue
        validated = validate(res, reference_date=ref)
        decision = validated["decision"]
        # expected words_match from ground truth itself
        gt_decision_doc = dict(gt)
        correct = 0
        wrong_fields = []
        for f in FIELDS:
            expected = field_value(gt_decision_doc, f,
                                   decision=expected_decision)
            actual = field_value(res, f, decision=decision)
            field_total[f] += 1
            if values_match(f, expected, actual):
                field_hits[f] += 1
                correct += 1
            else:
                wrong_fields.append(f)
        rows.append({
            "case_id": cid, "group": gt["group"], "present": True,
            "fields_correct": correct, "wrong_fields": wrong_fields,
            "exact_match": correct == len(FIELDS),
            "decision": decision, "expected_decision": expected_decision,
            "playground_route": res.get("playground_route"),
            "planted_error": gt.get("planted_error"),
            "reasons": validated["decision_reasons"],
        })

    n = len(gt_cases)
    present = [r for r in rows if r["present"]]
    auto = [r for r in present if r["decision"] == "auto_approve"]
    # Silent error: auto-approved although the document should not have
    # passed - either ground truth says it must not auto-approve, or a
    # critical field was extracted wrong (internally consistent misread
    # that no arithmetic rule can catch).
    critical = {"supplier_gstin", "taxable_total", "tax_type", "cgst",
                "sgst", "igst", "grand_total"}
    def is_silent(r):
        return (r["expected_decision"] != "auto_approve"
                or bool(critical & set(r.get("wrong_fields", []))))
    silent = [r for r in auto if is_silent(r)]
    planted = [r for r in present if r["planted_error"]
               and r["planted_error"] not in ("missing_place_of_supply",
                                              "not_an_invoice")]
    planted_caught = [r for r in planted if r["decision"] != "auto_approve"]
    clean = [r for r in present if r["group"] == "clean"]
    false_alarms = [r for r in clean if r["decision"] != "auto_approve"]
    review = [r for r in present if r["decision"] == "human_review"]
    rejected = [r for r in present if r["decision"] == "reject"]

    # Extraction-only ablation: no validation -> everything auto-approved
    ablation_silent = [r for r in present if is_silent(r)]

    total_checks = sum(field_total.values())
    total_hits = sum(field_hits.values())
    summary = {
        "documents": n,
        "documents_present": len(present),
        "field_checks": total_checks,
        "field_accuracy": total_hits / total_checks if total_checks else 0,
        "per_field_accuracy": {
            f: (field_hits[f] / field_total[f] if field_total[f] else None)
            for f in FIELDS},
        "document_exact_match": sum(1 for r in rows if r["exact_match"]),
        "auto_approved": len(auto),
        "sent_to_review": len(review),
        "rejected": len(rejected),
        "silent_errors": len(silent),
        "silent_error_rate": (len(silent) / len(auto)) if auto else 0.0,
        "planted_errors": len(planted),
        "planted_errors_caught": len(planted_caught),
        "planted_catch_rate": (len(planted_caught) / len(planted)
                               if planted else None),
        "false_alarms_on_clean": len(false_alarms),
        "clean_documents": len(clean),
        "review_rate": len(review) / n if n else 0,
        "ablation_extraction_only": {
            "auto_approved": len(present),
            "silent_errors": len(ablation_silent),
            "planted_errors_caught": 0,
        },
    }
    return summary, rows


def render_markdown(summary, rows, label="results"):
    s = summary
    a = s["ablation_extraction_only"]
    lines = [
        f"## Metrics — {label}",
        "",
        "| Metric | Extraction only (baseline) | + Validation layer |",
        "|---|---|---|",
        f"| Field accuracy ({s['field_checks']} checks) | "
        f"{s['field_accuracy']:.1%} | {s['field_accuracy']:.1%} |",
        f"| Document exact-match | {s['document_exact_match']}/{s['documents']} | "
        f"{s['document_exact_match']}/{s['documents']} |",
        f"| Planted errors caught | {a['planted_errors_caught']}/{s['planted_errors']} | "
        f"{s['planted_errors_caught']}/{s['planted_errors']} |",
        f"| Silent errors (auto-approved but wrong) | {a['silent_errors']} | "
        f"{s['silent_errors']} |",
        f"| False alarms on clean docs | n/a | "
        f"{s['false_alarms_on_clean']}/{s['clean_documents']} |",
        f"| Sent to human review | n/a | {s['sent_to_review']}/{s['documents']} |",
        f"| Rejected | n/a | {s['rejected']}/{s['documents']} |",
        "",
        f"Silent-error rate (of auto-approved): {s['silent_error_rate']:.1%} "
        f"({s['silent_errors']}/{s['auto_approved']}). "
        f"Review rate: {s['review_rate']:.1%}.",
        "",
        "| Case | Group | Fields | Decision | Expected | Planted error |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['case_id']} | {r['group']} | "
            f"{r['fields_correct'] if r['present'] else '-'}/14 | "
            f"{r['decision'] or 'MISSING'} | {r['expected_decision']} | "
            f"{r['planted_error'] or ''} |")
    return "\n".join(lines) + "\n"


def normalize_result(entry):
    """Map a Playground batch entry (flat extraction) to the nested
    schema validator.py/metrics expect. Nested-schema entries pass
    through unchanged apart from carrying playground metadata."""
    doc = dict(entry.get("extraction") or entry)
    doc["case_id"] = entry["case_id"]
    for key in ("playground_route", "playground_decision",
                "checks_passed", "checks_total", "credits_used"):
        if key in entry:
            doc[key] = entry[key]
    if "supplier" not in doc and ("supplier_name" in doc
                                  or "supplier_gstin" in doc):
        gstin = doc.get("supplier_gstin")
        doc["supplier"] = {
            "name": doc.get("supplier_name"),
            "gstin": gstin,
            "state_code": gstin[:2] if gstin and gstin[:2].isdigit()
                          else None,
        }
    if "buyer" not in doc and ("buyer_name" in doc
                               or "buyer_gstin" in doc):
        doc["buyer"] = {"name": doc.get("buyer_name"),
                        "gstin": doc.get("buyer_gstin")}
    if not doc.get("place_of_supply_state_code"):
        doc["place_of_supply_state_code"] = doc.get(
            "place_of_supply_code")
    if "tax" not in doc:
        # parse_percent, not parse_money: TC17 igst_rate came back "18%"
        rates = [parse_percent(doc.get(k)) for k in
                 ("cgst_rate", "sgst_rate", "igst_rate")]
        doc["tax"] = {
            "type": doc.get("tax_type"),
            "rate_percent": (sum(r for r in rates if r is not None)
                             if any(r is not None for r in rates)
                             else None),
            "cgst": doc.get("cgst"), "sgst": doc.get("sgst"),
            "igst": doc.get("igst"),
        }
    raw_date = doc.get("invoice_date")
    if isinstance(raw_date, str) and "/" in raw_date:
        parts = raw_date.strip().split("/")
        if len(parts) == 3 and len(parts[2]) == 4:
            d, m, y = parts
            doc["invoice_date"] = f"{y}-{m.zfill(2)}-{d.zfill(2)}"
    dtype = (doc.get("document_type") or "").strip().lower()
    if dtype in ("tax invoice", "gst tax invoice"):
        doc["document_type"] = "gst_tax_invoice"
    return doc


def load_results(path):
    with open(path) as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        for key in ("cases", "results", "extractions"):
            if key in data:
                # Skip quarantined/unverified markers: they carry no
                # extraction and must never be scored as results.
                return [normalize_result(e) for e in data[key]
                        if e.get("extraction")]
        return [normalize_result(data)]
    return [normalize_result(e) for e in data if e.get("extraction")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--gt", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "ground_truth.json"))
    ap.add_argument("--out")
    ap.add_argument("--label", default="results")
    ap.add_argument("--present-only", action="store_true",
                    help="score only cases present in results "
                         "(interim batch reporting)")
    args = ap.parse_args()

    with open(args.gt) as fh:
        gt_cases = json.load(fh)["cases"]
    results = load_results(args.results)
    if args.present_only:
        present_ids = {r["case_id"] for r in results}
        gt_cases = [g for g in gt_cases
                    if g["case_id"] in present_ids]
    summary, rows = score(gt_cases, results)
    md = render_markdown(summary, rows, label=args.label)
    print(md)
    print(json.dumps({k: v for k, v in summary.items()
                      if k != "per_field_accuracy"}, indent=2))
    if args.out:
        with open(args.out, "w") as fh:
            fh.write(md)


if __name__ == "__main__":
    main()
