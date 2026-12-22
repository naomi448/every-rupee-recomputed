"""Deterministic validator for 'Every Rupee Recomputed' (Patram Innovision Track 1).

Implements rules V1-V8 + routing from riset-konsep.md section 2, operating on
the extraction JSON schema defined there. Pure standard library, offline.

Design principle: Patram reads, rules recompute. The validator never guesses:
missing/unparseable critical data routes to human review, hard failures
(wrong tax type V3, grand-total mismatch V4, non-invoice gate) reject.
"""
import re
from datetime import date

TOL = 1.0  # rupee tolerance for round-off, per design
REASONABLE_RATES = {0, 0.25, 1, 3, 5, 12, 18, 28}
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
GSTIN_CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_check_char(first14):
    """GSTIN check character (15th) for the first 14 characters.

    Standard mod-36 algorithm: each character's value is its index in
    0-9A-Z; values are multiplied by alternating factors 1, 2, 1, 2...
    starting with 1 at the first character; each product contributes
    quotient + remainder on division by 36; the check character is
    charset[(36 - sum mod 36) mod 36]. Verified against published
    known-valid GSTIN examples (check chars reproduced exactly)."""
    total = 0
    for i, ch in enumerate(first14):
        product = GSTIN_CHARSET.index(ch) * (2 if i % 2 else 1)
        total += product // 36 + product % 36
    return GSTIN_CHARSET[(36 - total % 36) % 36]


def gstin_checksum_valid(gstin):
    """True iff gstin is 15 chars and its check character matches."""
    if not gstin or len(gstin) != 15:
        return False
    try:
        return gstin_check_char(gstin[:14]) == gstin[14]
    except ValueError:
        return False

HARD_RULES = {"GATE_document_type", "V3_tax_type", "V4_grand_total"}


def parse_money(value):
    """Parse a money value that may be a number or a string in Indian
    (1,18,000.00) or international (118,000.00) format, with optional
    rupee symbol / 'Rs.' prefix. Returns float or None."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if not s or s.lower() in ("null", "none", "-", "n/a"):
        return None
    s = s.replace("₹", "").replace(",", "").replace(" ", "")
    s = re.sub(r"^(Rs\.?|INR)", "", s, flags=re.I)
    s = s.rstrip("/-")
    try:
        return float(s)
    except ValueError:
        return None


def parse_percent(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().rstrip("%")
    try:
        return float(s)
    except ValueError:
        return None


_ONES = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19,
}
_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_SCALES = {"hundred": 100, "thousand": 1_000, "lakh": 100_000,
           "lac": 100_000, "crore": 10_000_000, "million": 1_000_000}


def words_to_number(text):
    """Parse an English amount-in-words, Indian system included
    ('Rupees One Lakh Eighteen Thousand Only' -> 118000).
    Returns float, or None if unparseable."""
    if not text or not isinstance(text, str):
        return None
    s = text.lower().replace("-", " ").replace(",", " ")
    s = re.sub(r"\b(rupees?|rs|inr|only|and)\b", " ", s)
    # paise part: '... and Fifty Paise' -> keep rupees part only if paise named
    paise = 0.0
    if "paise" in s or "paisa" in s:
        parts = re.split(r"\bpaise?\b", s)
        # number words immediately before 'paise' belong to paise; simplest
        # robust approach: parse whole, then handle separately below.
        s = parts[0]
        # trailing small number in s is the paise count if a scale word
        # appeared earlier; ambiguous, so only treat last token group
        # after final scale as paise when it is < 100 and s has a scale.
        tokens = s.split()
        if any(t in _SCALES for t in tokens):
            tail = []
            for t in reversed(tokens):
                if t in _ONES or t in _TENS:
                    tail.append(t)
                else:
                    break
            if tail:
                p = _parse_word_tokens(list(reversed(tail)))
                if p is not None and p < 100:
                    paise = p / 100.0
                    s = " ".join(tokens[: len(tokens) - len(tail)])
    value = _parse_word_tokens(s.split())
    if value is None:
        return None
    return value + paise


def _parse_word_tokens(tokens):
    if not tokens:
        return None
    total = 0.0
    current = 0.0
    seen = False
    for tok in tokens:
        if tok in _ONES:
            current += _ONES[tok]
            seen = True
        elif tok in _TENS:
            current += _TENS[tok]
            seen = True
        elif tok == "hundred":
            current = (current or 1) * 100
            seen = True
        elif tok in _SCALES:
            total += (current or 1) * _SCALES[tok]
            current = 0.0
            seen = True
        else:
            return None
    if not seen:
        return None
    return total + current


def _rule(rule_id, status, message):
    return {"rule": rule_id, "status": status, "message": message}


def validate(doc, reference_date=None):
    """Validate one extraction dict. Returns a copy with 'validation',
    'decision' and 'decision_reasons' filled in."""
    doc = dict(doc)
    rules = []
    ref = reference_date or date.today()

    supplier = doc.get("supplier") or {}
    buyer = doc.get("buyer") or {}
    tax = doc.get("tax") or {}
    items = doc.get("line_items") or []

    # --- Gate: is this a GST tax invoice at all? ---
    doc_type = (doc.get("document_type") or "").strip().lower()
    if doc_type and doc_type != "gst_tax_invoice":
        rules.append(_rule("GATE_document_type", "fail",
                           f"Document type is '{doc_type}', not a GST tax invoice"))
        doc["validation"] = rules
        doc["decision"] = "reject"
        doc["decision_reasons"] = [rules[0]["message"]]
        return doc
    rules.append(_rule("GATE_document_type", "pass", "GST tax invoice"))

    taxable_total = parse_money(doc.get("taxable_total"))
    grand_total = parse_money(doc.get("grand_total"))
    round_off = parse_money(doc.get("round_off"))
    if round_off is None:
        round_off = 0.0
    rate = parse_percent(tax.get("rate_percent"))
    cgst = parse_money(tax.get("cgst")) or 0.0
    sgst = parse_money(tax.get("sgst")) or 0.0
    igst = parse_money(tax.get("igst")) or 0.0
    tax_total = cgst + sgst + igst
    tax_type = (tax.get("type") or "").strip().upper() or None
    if tax_type is None:  # infer from amounts, for robustness
        if igst > 0 and cgst == 0 and sgst == 0:
            tax_type = "IGST"
        elif cgst > 0 or sgst > 0:
            tax_type = "CGST_SGST"

    # --- V1: line items sum to taxable total ---
    if items and taxable_total is not None:
        problems = []
        line_sum = 0.0
        for i, it in enumerate(items, 1):
            qty = parse_money(it.get("qty"))
            unit = parse_money(it.get("rate"))
            disc = parse_money(it.get("discount")) or 0.0
            line_taxable = parse_money(it.get("taxable_value"))
            if line_taxable is not None:
                line_sum += line_taxable
            if qty is not None and unit is not None and line_taxable is not None:
                expected = qty * unit - disc
                if abs(expected - line_taxable) > TOL:
                    problems.append(
                        f"line {i}: qty x rate - discount = {expected:.2f} "
                        f"but taxable value printed {line_taxable:.2f}")
        if abs(line_sum - taxable_total) > TOL:
            problems.append(
                f"sum of line taxable values {line_sum:.2f} != "
                f"taxable total {taxable_total:.2f}")
        if problems:
            rules.append(_rule("V1_line_sum", "fail", "; ".join(problems)))
        else:
            rules.append(_rule("V1_line_sum", "pass",
                               "Line items sum to taxable total"))
    else:
        rules.append(_rule("V1_line_sum", "not_applicable",
                           "Line items or taxable total missing"))

    # --- V2: tax amount = taxable x rate ---
    if taxable_total is not None and rate is not None:
        expected_tax = taxable_total * rate / 100.0
        problems = []
        if abs(expected_tax - tax_total) > TOL:
            problems.append(
                f"taxable {taxable_total:.2f} x {rate:g}% = {expected_tax:.2f} "
                f"but tax printed {tax_total:.2f}")
        if tax_type == "CGST_SGST" and abs(cgst - sgst) > TOL:
            problems.append(f"CGST {cgst:.2f} != SGST {sgst:.2f}")
        if problems:
            rules.append(_rule("V2_tax_amount", "fail", "; ".join(problems)))
        else:
            rules.append(_rule("V2_tax_amount", "pass",
                               "Tax amount matches taxable x rate"))
    else:
        rules.append(_rule("V2_tax_amount", "not_applicable",
                           "Taxable total or tax rate missing"))

    # --- V3: correct tax type for place of supply (hard fail) ---
    supplier_gstin = (supplier.get("gstin") or "").strip().upper() or None
    supplier_state = (str(supplier.get("state_code")).strip()
                      if supplier.get("state_code") else None)
    if supplier_state is None and supplier_gstin and supplier_gstin[:2].isdigit():
        supplier_state = supplier_gstin[:2]
    pos = doc.get("place_of_supply_state_code")
    pos = str(pos).strip() if pos not in (None, "") else None
    if supplier_state and pos and tax_type:
        intra = supplier_state.zfill(2) == pos.zfill(2)
        expected_type = "CGST_SGST" if intra else "IGST"
        if tax_type == expected_type:
            rules.append(_rule("V3_tax_type", "pass",
                               f"{'Intra' if intra else 'Inter'}-state supply "
                               f"correctly charged {tax_type}"))
        else:
            rules.append(_rule(
                "V3_tax_type", "fail",
                f"{tax_type} charged but supplier state {supplier_state} "
                f"vs place of supply {pos} requires {expected_type}"))
    else:
        rules.append(_rule("V3_tax_type", "not_applicable",
                           "Supplier state, place of supply or tax type missing"))

    # --- V4: grand total recomputed (hard fail) ---
    if taxable_total is not None and grand_total is not None:
        recomputed = taxable_total + tax_total + round_off
        if abs(recomputed - grand_total) > TOL:
            rules.append(_rule(
                "V4_grand_total", "fail",
                f"taxable + tax + round-off = {recomputed:.2f} but grand "
                f"total printed {grand_total:.2f} "
                f"(difference {grand_total - recomputed:+.2f})"))
        else:
            rules.append(_rule("V4_grand_total", "pass",
                               "Grand total recomputes exactly"))
    else:
        rules.append(_rule("V4_grand_total", "not_applicable",
                           "Taxable total or grand total missing"))

    # --- V5: amount in words vs figures ---
    words = doc.get("grand_total_in_words")
    if words and grand_total is not None:
        parsed = words_to_number(words)
        if parsed is None:
            rules.append(_rule("V5_words_vs_figures", "fail",
                               "Amount in words could not be parsed"))
        elif abs(parsed - grand_total) > TOL:
            rules.append(_rule(
                "V5_words_vs_figures", "fail",
                f"Words say {parsed:.2f} but figures say {grand_total:.2f}"))
        else:
            rules.append(_rule("V5_words_vs_figures", "pass",
                               "Words match figures"))
    elif words:
        rules.append(_rule("V5_words_vs_figures", "not_applicable",
                           "Grand total missing"))
    else:
        rules.append(_rule("V5_words_vs_figures", "not_applicable",
                           "No amount in words printed"))

    # --- V6: GSTIN format + checksum ---
    problems = []
    if supplier_gstin:
        if not GSTIN_RE.match(supplier_gstin):
            problems.append(
                f"supplier GSTIN '{supplier_gstin}' is not 15-char GSTIN format")
        elif not (1 <= int(supplier_gstin[:2]) <= 38):
            problems.append(
                f"supplier GSTIN state code {supplier_gstin[:2]} out of range")
        elif not gstin_checksum_valid(supplier_gstin):
            problems.append(
                f"supplier GSTIN '{supplier_gstin}' fails checksum "
                f"(expected check character "
                f"'{gstin_check_char(supplier_gstin[:14])}')")
    buyer_gstin = (buyer.get("gstin") or "").strip().upper() or None
    if buyer_gstin:
        if not GSTIN_RE.match(buyer_gstin):
            problems.append(f"buyer GSTIN '{buyer_gstin}' is not GSTIN format")
        elif not gstin_checksum_valid(buyer_gstin):
            problems.append(
                f"buyer GSTIN '{buyer_gstin}' fails checksum "
                f"(expected check character "
                f"'{gstin_check_char(buyer_gstin[:14])}')")
    if problems:
        rules.append(_rule("V6_gstin_format_checksum", "fail",
                           "; ".join(problems)))
    elif supplier_gstin:
        rules.append(_rule("V6_gstin_format_checksum", "pass",
                           "GSTIN format and checksum valid"))
    else:
        rules.append(_rule("V6_gstin_format_checksum", "not_applicable",
                           "Supplier GSTIN missing"))

    # --- V7: required fields present ---
    required = {
        "invoice_no": doc.get("invoice_no"),
        "invoice_date": doc.get("invoice_date"),
        "supplier GSTIN": supplier_gstin,
        "place of supply": pos,
        "taxable_total": taxable_total,
        "grand_total": grand_total,
    }
    missing = [k for k, v in required.items() if v in (None, "")]
    if missing:
        rules.append(_rule("V7_completeness", "fail",
                           "Missing required field(s): " + ", ".join(missing)))
    else:
        rules.append(_rule("V7_completeness", "pass",
                           "All required fields present"))

    # --- V8: sanity ---
    problems = []
    inv_date_raw = doc.get("invoice_date")
    if inv_date_raw:
        try:
            y, m, d = (int(p) for p in str(inv_date_raw)[:10].split("-"))
            inv_date = date(y, m, d)
            if (inv_date - ref).days > 1:
                problems.append(f"invoice date {inv_date} is in the future")
        except (ValueError, TypeError):
            problems.append(f"invoice date '{inv_date_raw}' unparseable")
    if grand_total is not None and grand_total <= 0:
        problems.append("grand total is not positive")
    if rate is not None and rate not in REASONABLE_RATES:
        problems.append(f"tax rate {rate:g}% is not a standard GST slab")
    if problems:
        rules.append(_rule("V8_sanity", "fail", "; ".join(problems)))
    else:
        rules.append(_rule("V8_sanity", "pass", "Date, total and rate sane"))

    # --- Routing ---
    fails = [r for r in rules if r["status"] == "fail"]
    hard = [r for r in fails if r["rule"] in HARD_RULES]
    if hard:
        decision = "reject"
    elif fails:
        decision = "human_review"
    else:
        decision = "auto_approve"

    doc["validation"] = rules
    doc["decision"] = decision
    doc["decision_reasons"] = [f"{r['rule']}: {r['message']}" for r in fails]
    return doc
