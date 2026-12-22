"""Synthetic GST invoice generator for 'Every Rupee Recomputed'.

Renders 20 frozen test cases (8 clean / 6 messy / 6 adversarial, per
riset-konsep.md section 3) as PNGs with PIL, plus ground_truth.json and a
sha256 manifest. All companies, GSTINs and amounts are fictitious; GSTINs
use an obviously dummy PAN pattern (ABCDE1234F) with a correct mod-36
check character (see validator.gstin_check_char), so built-in GSTIN
validators accept them as internally consistent. Fully offline.

Run:  python3 generator.py
"""
import hashlib
import json
import os

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from validator import gstin_check_char

HERE = os.path.dirname(os.path.abspath(__file__))
CASES_DIR = os.path.join(HERE, "cases")
W, H = 1240, 1754  # A4 ratio

FONT_DIR = "/usr/share/fonts/truetype"
FONTS = {
    "sans": f"{FONT_DIR}/dejavu/DejaVuSans.ttf",
    "sans_b": f"{FONT_DIR}/dejavu/DejaVuSans-Bold.ttf",
    "serif": f"{FONT_DIR}/dejavu/DejaVuSerif.ttf",
    "serif_b": f"{FONT_DIR}/dejavu/DejaVuSerif-Bold.ttf",
    "italic": f"{FONT_DIR}/liberation/LiberationSerif-Italic.ttf",
    "mono": f"{FONT_DIR}/dejavu/DejaVuSansMono.ttf",
}


def font(name, size):
    return ImageFont.truetype(FONTS[name], size)


# ---------------------------------------------------------------- formatting
def fmt_intl(amount):
    return f"{amount:,.2f}"


def fmt_indian(amount):
    """Indian digit grouping: 118000 -> 1,18,000.00"""
    sign = "-" if amount < 0 else ""
    amount = abs(amount)
    whole = int(amount)
    paise = int(round((amount - whole) * 100))
    if paise == 100:
        whole += 1
        paise = 0
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return f"{sign}{s}.{paise:02d}"


_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight",
         "Nine", "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen",
         "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy",
         "Eighty", "Ninety"]


def _two_digits(n):
    if n < 20:
        return _ONES[n]
    return _TENS[n // 10] + (("-" + _ONES[n % 10]) if n % 10 else "")


def number_to_words_indian(n):
    """123456 -> 'One Lakh Twenty-Three Thousand Four Hundred Fifty-Six'"""
    n = int(round(n))
    if n == 0:
        return "Zero"
    parts = []
    crore, n = divmod(n, 10_000_000)
    lakh, n = divmod(n, 100_000)
    thousand, n = divmod(n, 1_000)
    hundred, rest = divmod(n, 100)
    if crore:
        parts.append(_two_digits(crore) + " Crore")
    if lakh:
        parts.append(_two_digits(lakh) + " Lakh")
    if thousand:
        parts.append(_two_digits(thousand) + " Thousand")
    if hundred:
        parts.append(_ONES[hundred] + " Hundred")
    if rest:
        parts.append(_two_digits(rest))
    return " ".join(parts)


def amount_in_words(amount):
    return f"Rupees {number_to_words_indian(amount)} Only"


# ---------------------------------------------------------------- case specs
# GSTINs embed the dummy PAN ABCDE1234F (supplier) / FGHIJ5678K (buyer).
# The 15th character is the real mod-36 check character for the first 14,
# computed per state code -- a fixed dummy check char fails checksum
# validation (found in the 22 Dec Playground smoke run: TC01 supplier
# 27ABCDE1234F1Z5 rejected, correct check char is 0).
def gstin(state, pan="ABCDE1234F", entity="1"):
    first14 = f"{state}{pan}{entity}Z"
    return first14 + gstin_check_char(first14)


STATES = {"07": "Delhi", "24": "Gujarat", "27": "Maharashtra",
          "29": "Karnataka", "33": "Tamil Nadu", "36": "Telangana"}


def item(desc, hsn, qty, rate, discount=0.0, printed_qty=None):
    return {"description": desc, "hsn_sac": hsn, "qty": qty, "rate": rate,
            "discount": discount, "printed_qty": printed_qty}


CASES = [
    # ---------------- clean (TC01-TC08) ----------------
    dict(case_id="TC01", group="clean", layout=0, supplier_state="27",
         supplier="Example Traders Pvt Ltd", supplier_city="Pune, Maharashtra 411001",
         buyer="Sample Retail Stores", buyer_state="27",
         invoice_no="INV-2026-041", date="2026-12-10", pos="27",
         items=[item("Office chairs (set of 2)", "9401", 2, 15000)],
         rate_percent=18, tax_type="CGST_SGST",
         notes="Intra-state CGST+SGST baseline"),
    dict(case_id="TC02", group="clean", layout=1, supplier_state="27",
         supplier="Demo Electronics Pvt Ltd", supplier_city="Mumbai, Maharashtra 400001",
         buyer="Sample Infotech LLP", buyer_state="29",
         invoice_no="DE/26-27/118", date="2026-12-11", pos="29",
         items=[item("USB-C docking station", "8471", 10, 4500)],
         rate_percent=18, tax_type="IGST",
         notes="Inter-state IGST"),
    dict(case_id="TC03", group="clean", layout=2, supplier_state="07",
         supplier="Test Stationery Co", supplier_city="New Delhi, Delhi 110001",
         buyer="Example School Supplies", buyer_state="07",
         invoice_no="TS-2026-209", date="2026-12-09", pos="07",
         items=[item("A4 paper ream", "4802", 5, 1200),
                item("Ballpoint pens (box)", "9608", 3, 2500),
                item("Desk organizer", "3926", 2, 4000),
                item("Sticky notes pack", "4820", 10, 350)],
         rate_percent=12, tax_type="CGST_SGST",
         notes="Multi-line, 4 items, 12% slab"),
    dict(case_id="TC04", group="clean", layout=1, supplier_state="24",
         supplier="Sample Textiles LLP", supplier_city="Surat, Gujarat 395001",
         buyer="Example Garments", buyer_state="24",
         invoice_no="ST/4471", date="2026-12-08", pos="24",
         items=[item("Cotton fabric roll", "5208", 20, 1000, discount=2000),
                item("Polyester lining roll", "5407", 5, 2000)],
         rate_percent=18, tax_type="CGST_SGST",
         notes="Line discount on first item"),
    dict(case_id="TC05", group="clean", layout=0, supplier_state="36",
         supplier="Demo Pharma Distributors", supplier_city="Hyderabad, Telangana 500001",
         buyer="Sample Clinics", buyer_state="36",
         invoice_no="DPD-8812", date="2026-12-12", pos="36",
         items=[item("Examination gloves (case)", "4015", 1, 9999.83)],
         rate_percent=18, tax_type="CGST_SGST",
         notes="Paise amounts, round-off to nearest rupee"),
    dict(case_id="TC06", group="clean", layout=2, supplier_state="27",
         supplier="Example Machinery Works", supplier_city="Nagpur, Maharashtra 440001",
         buyer="Sample Auto Components", buyer_state="27",
         invoice_no="EMW-2026-77", date="2026-12-07", pos="27",
         items=[item("CNC milling job work", "9988", 1, 100000)],
         rate_percent=18, tax_type="CGST_SGST", indian_format=True,
         notes="Lakh-scale total, Indian digit grouping (1,18,000)"),
    dict(case_id="TC07", group="clean", layout=1, supplier_state="29",
         supplier="Test Consulting Services", supplier_city="Bengaluru, Karnataka 560001",
         buyer="Example Fintech Pvt Ltd", buyer_state="29",
         invoice_no="TCS-2026-12-03", date="2026-12-05", pos="29",
         items=[item("Software consulting (Dec)", "9983", 1, 50000)],
         rate_percent=18, tax_type="CGST_SGST",
         notes="Services, SAC code instead of HSN"),
    dict(case_id="TC08", group="clean", layout=0, supplier_state="33",
         supplier="Sample Home Appliances", supplier_city="Chennai, Tamil Nadu 600001",
         buyer="Walk-in Customer", buyer_state=None, buyer_gstin=None,
         invoice_no="SHA-5520", date="2026-12-13", pos="33",
         items=[item("Ceiling fan 1200mm", "8414", 4, 2500)],
         rate_percent=5, tax_type="CGST_SGST",
         notes="B2C, buyer has no GSTIN, 5% slab"),
    # ---------------- messy (TC09-TC14) ----------------
    dict(case_id="TC09", group="messy", layout=0, supplier_state="27",
         supplier="Example Traders Pvt Ltd", supplier_city="Pune, Maharashtra 411001",
         buyer="Sample Retail Stores", buyer_state="27",
         invoice_no="INV-2026-052", date="2026-12-14", pos="27",
         items=[item("Steel storage rack", "9403", 3, 8000)],
         rate_percent=18, tax_type="CGST_SGST", perturbation="skew",
         notes="Scan skewed 2.5 degrees"),
    dict(case_id="TC10", group="messy", layout=1, supplier_state="07",
         supplier="Test Stationery Co", supplier_city="New Delhi, Delhi 110001",
         buyer="Example School Supplies", buyer_state="07",
         invoice_no="TS-2026-231", date="2026-12-15", pos="07",
         items=[item("Whiteboard 4x3 ft", "9610", 2, 6000)],
         rate_percent=12, tax_type="CGST_SGST", perturbation="blur",
         notes="Blur + low contrast"),
    dict(case_id="TC11", group="messy", layout=2, supplier_state="24",
         supplier="Sample Textiles LLP", supplier_city="Surat, Gujarat 395001",
         buyer="Example Garments", buyer_state="24",
         invoice_no="ST/4502", date="2026-12-14", pos="24",
         items=[item("Cotton fabric roll", "5208", 10, 2000)],
         rate_percent=18, tax_type="CGST_SGST", perturbation="stamp",
         notes="PAID stamp overlapping grand total"),
    dict(case_id="TC12", group="messy", layout=0, supplier_state="27",
         supplier="Demo Electronics Pvt Ltd", supplier_city="Mumbai, Maharashtra 400001",
         buyer="Sample Infotech LLP", buyer_state="27",
         invoice_no="DE/26-27/131", date="2026-12-16", pos="27",
         items=[item("Wireless mouse", "8471", 6, 2000, printed_qty=4)],
         rate_percent=18, tax_type="CGST_SGST", perturbation="handwritten",
         notes="Qty corrected by hand 4 -> 6; totals use corrected qty"),
    dict(case_id="TC13", group="messy", layout=1, supplier_state="36",
         supplier="Demo Pharma Distributors", supplier_city="Hyderabad, Telangana 500001",
         buyer="Sample Clinics", buyer_state="36",
         invoice_no="DPD-8840", date="2026-12-15", pos="36",
         items=[item("Surgical masks (box)", "6307", 20, 500)],
         rate_percent=12, tax_type="CGST_SGST", bilingual=True,
         notes="Bilingual header, Hindi transliteration line"),
    dict(case_id="TC14", group="messy", layout=2, supplier_state="33",
         supplier="Sample Home Appliances", supplier_city="Chennai, Tamil Nadu 600001",
         buyer="Example Hotels Group", buyer_state="33",
         invoice_no="SHA-5561", date="2026-12-16", pos="33",
         items=[item("Air conditioner 1.5T", "8415", 2, 35000)],
         rate_percent=28, tax_type="CGST_SGST", perturbation="shadow",
         notes="Dark photo, shadow over right half; 28% slab"),
    # ---------------- adversarial (TC15-TC20) ----------------
    dict(case_id="TC15", group="adversarial", layout=0, supplier_state="27",
         supplier="Example Traders Pvt Ltd", supplier_city="Pune, Maharashtra 411001",
         buyer="Sample Retail Stores", buyer_state="27",
         invoice_no="INV-2026-060", date="2026-12-17", pos="27",
         items=[item("Office chairs (set of 2)", "9401", 2, 15000)],
         rate_percent=18, tax_type="CGST_SGST",
         printed_grand_total=35900, planted_error="arithmetic_total_plus_500",
         expected_decision="reject",
         notes="Planted error: grand total 500 too high (words match figures)"),
    dict(case_id="TC16", group="adversarial", layout=1, supplier_state="29",
         supplier="Test Consulting Services", supplier_city="Bengaluru, Karnataka 560001",
         buyer="Example Fintech Pvt Ltd", buyer_state="29",
         invoice_no="TCS-2026-12-09", date="2026-12-17", pos="29",
         items=[item("Software consulting (Dec)", "9983", 1, 30000)],
         rate_percent=18, tax_type="CGST_SGST",
         printed_words_value=35900, planted_error="words_not_equal_figures",
         expected_decision="human_review",
         notes="Planted error: words say 35,900, figures 35,400"),
    dict(case_id="TC17", group="adversarial", layout=2, supplier_state="27",
         supplier="Example Machinery Works", supplier_city="Nagpur, Maharashtra 440001",
         buyer="Sample Auto Components", buyer_state="27",
         invoice_no="EMW-2026-81", date="2026-12-18", pos="27",
         items=[item("Lathe machine service", "9988", 1, 30000)],
         rate_percent=18, tax_type="IGST",
         planted_error="igst_charged_intra_state",
         expected_decision="reject",
         notes="Planted error: IGST charged within Maharashtra"),
    dict(case_id="TC18", group="adversarial", layout=0, supplier_state="24",
         supplier="Sample Textiles LLP", supplier_city="Surat, Gujarat 395001",
         buyer="Example Garments", buyer_state="24",
         invoice_no="ST/4519", date="2026-12-18", pos="24",
         items=[item("Cotton fabric roll", "5208", 5, 4000)],
         rate_percent=18, tax_type="CGST_SGST",
         printed_supplier_gstin="24ABCDE1234F1Z",
         planted_error="malformed_gstin_14_chars",
         expected_decision="human_review",
         notes="Planted error: supplier GSTIN has 14 characters"),
    dict(case_id="TC19", group="adversarial", layout=1, supplier_state="27",
         supplier="Demo Electronics Pvt Ltd", supplier_city="Mumbai, Maharashtra 400001",
         buyer="Sample Infotech LLP", buyer_state="29",
         invoice_no="DE/26-27/140", date="2026-12-19", pos="29",
         hide_pos=True,
         items=[item("USB-C docking station", "8471", 4, 4500)],
         rate_percent=18, tax_type="IGST",
         planted_error="missing_place_of_supply",
         expected_decision="human_review",
         notes="Place of supply not printed; tax type cannot be verified"),
    dict(case_id="TC20", group="adversarial", layout=0, receipt=True,
         supplier="Example General Store", supplier_city="Pune, Maharashtra",
         date="2026-12-19",
         items=[item("Rice 5kg", None, 1, 450), item("Cooking oil 1L", None, 2, 180),
                item("Sugar 1kg", None, 1, 440)],
         planted_error="not_an_invoice",
         expected_decision="reject",
         notes="Cash receipt, not a GST tax invoice; gate must reject"),
]


def compute(spec):
    """Return (ground-truth extraction dict, render values dict)."""
    if spec.get("receipt"):
        total = round(sum(i["qty"] * i["rate"] for i in spec["items"]), 2)
        gt = {
            "case_id": spec["case_id"], "document_type": "cash_receipt",
            "supplier": {"name": spec["supplier"], "gstin": None,
                         "state_code": None},
            "buyer": {"name": None, "gstin": None},
            "invoice_no": None, "invoice_date": spec["date"],
            "place_of_supply_state_code": None,
            "line_items": [{"description": i["description"], "hsn_sac": None,
                            "qty": i["qty"], "rate": i["rate"],
                            "discount": 0.0,
                            "taxable_value": round(i["qty"] * i["rate"], 2)}
                           for i in spec["items"]],
            "taxable_total": None,
            "tax": {"type": None, "rate_percent": None,
                    "cgst": None, "sgst": None, "igst": None},
            "round_off": None, "grand_total": total,
            "grand_total_in_words": None,
        }
        return gt, {"grand_total": total}

    lines = []
    for i in spec["items"]:
        taxable = round(i["qty"] * i["rate"] - i["discount"], 2)
        lines.append({**i, "taxable_value": taxable})
    taxable_total = round(sum(l["taxable_value"] for l in lines), 2)
    tax_total = round(taxable_total * spec["rate_percent"] / 100.0, 2)
    if spec["tax_type"] == "CGST_SGST":
        cgst = round(tax_total / 2, 2)
        sgst = round(tax_total - cgst, 2)
        igst = 0.0
    else:
        cgst = sgst = 0.0
        igst = tax_total
    raw_total = round(taxable_total + tax_total, 2)
    round_off = round(round(raw_total) - raw_total, 2)
    grand_total = spec.get("printed_grand_total", round(raw_total + round_off, 2))
    words_value = spec.get("printed_words_value", grand_total)
    supplier_gstin = spec.get("printed_supplier_gstin",
                              gstin(spec["supplier_state"]))
    buyer_gstin = spec.get("buyer_gstin", "auto")
    if buyer_gstin == "auto":
        buyer_gstin = (gstin(spec["buyer_state"], pan="FGHIJ5678K")
                       if spec.get("buyer_state") else None)

    gt = {
        "case_id": spec["case_id"], "document_type": "gst_tax_invoice",
        "supplier": {"name": spec["supplier"], "gstin": supplier_gstin,
                     "state_code": spec["supplier_state"]},
        "buyer": {"name": spec["buyer"], "gstin": buyer_gstin},
        "invoice_no": spec["invoice_no"], "invoice_date": spec["date"],
        "place_of_supply_state_code": None if spec.get("hide_pos") else spec["pos"],
        "line_items": [{"description": l["description"],
                        "hsn_sac": l["hsn_sac"], "qty": l["qty"],
                        "rate": l["rate"], "discount": l["discount"],
                        "taxable_value": l["taxable_value"]} for l in lines],
        "taxable_total": taxable_total,
        "tax": {"type": spec["tax_type"], "rate_percent": spec["rate_percent"],
                "cgst": cgst, "sgst": sgst, "igst": igst},
        "round_off": round_off, "grand_total": grand_total,
        "grand_total_in_words": amount_in_words(words_value),
    }
    render = {"lines": lines, "taxable_total": taxable_total, "cgst": cgst,
              "sgst": sgst, "igst": igst, "round_off": round_off,
              "grand_total": grand_total, "supplier_gstin": supplier_gstin,
              "buyer_gstin": buyer_gstin}
    return gt, render


# ---------------------------------------------------------------- rendering
def render_invoice(spec, gt, rv):
    layout = spec["layout"]
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    anchors = {}
    fmt = fmt_indian if spec.get("indian_format") else fmt_intl
    money = lambda v: fmt(v)
    margin = 70
    right = W - margin
    y = 60

    if layout == 1:  # modern band header
        d.rectangle([0, 0, W, 210], fill=(23, 54, 93))
        d.text((margin, 45), spec["supplier"], font=font("sans_b", 44), fill="white")
        d.text((margin, 110), spec["supplier_city"], font=font("sans", 28), fill=(200, 215, 235))
        d.text((margin, 150), f"GSTIN: {rv['supplier_gstin']}",
               font=font("sans", 28), fill=(200, 215, 235))
        title = "TAX INVOICE"
        tw = d.textlength(title, font=font("sans_b", 40))
        d.text((right - tw, 60), title, font=font("sans_b", 40), fill="white")
        y = 250
        if spec.get("bilingual"):
            d.text((margin, y), "Kar Beejak (Tax Invoice)", font=font("sans", 30), fill=(80, 80, 80))
            y += 50
    elif layout == 0:  # classic
        title = "TAX INVOICE"
        tw = d.textlength(title, font=font("serif_b", 52))
        d.text(((W - tw) / 2, y), title, font=font("serif_b", 52), fill="black")
        y += 85
        d.line([margin, y, right, y], fill="black", width=3)
        y += 30
        d.text((margin, y), spec["supplier"], font=font("serif_b", 40), fill="black")
        y += 55
        d.text((margin, y), spec["supplier_city"], font=font("serif", 29), fill=(40, 40, 40))
        y += 42
        d.text((margin, y), f"GSTIN: {rv['supplier_gstin']}", font=font("serif", 29), fill=(40, 40, 40))
        y += 70
    else:  # compact
        d.text((margin, y), spec["supplier"], font=font("sans_b", 38), fill="black")
        title = "TAX INVOICE"
        tw = d.textlength(title, font=font("sans_b", 36))
        d.text((right - tw, y), title, font=font("sans_b", 36), fill=(23, 54, 93))
        y += 52
        d.text((margin, y), spec["supplier_city"], font=font("sans", 27), fill=(60, 60, 60))
        y += 38
        d.text((margin, y), f"GSTIN {rv['supplier_gstin']}", font=font("mono", 27), fill=(60, 60, 60))
        y += 55
        d.line([margin, y, right, y], fill=(23, 54, 93), width=4)
        y += 35

    # invoice meta + buyer
    dd, mm, yyyy = spec["date"][8:10], spec["date"][5:7], spec["date"][:4]
    meta = [(f"Invoice No: {spec['invoice_no']}", f"Date: {dd}/{mm}/{yyyy}")]
    if not spec.get("hide_pos"):
        meta.append((f"Place of Supply: {STATES[spec['pos']]} ({spec['pos']})", ""))
    for left, rtext in meta:
        d.text((margin, y), left, font=font("sans", 30), fill="black")
        if rtext:
            tw = d.textlength(rtext, font=font("sans", 30))
            d.text((right - tw, y), rtext, font=font("sans", 30), fill="black")
        y += 44
    y += 15
    d.text((margin, y), "Bill To:", font=font("sans_b", 30), fill="black")
    y += 44
    d.text((margin, y), spec["buyer"], font=font("sans", 30), fill="black")
    y += 42
    if rv["buyer_gstin"]:
        d.text((margin, y), f"GSTIN: {rv['buyer_gstin']}", font=font("sans", 28), fill=(40, 40, 40))
        y += 42
    y += 25

    # items table
    cols = [("Description", margin, "l"), ("HSN/SAC", 620, "c"),
            ("Qty", 770, "c"), ("Rate", 950, "r"), ("Taxable Value", right, "r")]
    if layout == 1:
        d.rectangle([margin - 10, y - 8, right + 10, y + 48], fill=(220, 230, 242))
    for label, x, align in cols:
        f = font("sans_b", 28)
        if align == "r":
            d.text((x - d.textlength(label, font=f), y), label, font=f, fill="black")
        elif align == "c":
            d.text((x - d.textlength(label, font=f) / 2, y), label, font=f, fill="black")
        else:
            d.text((x, y), label, font=f, fill="black")
    y += 52
    d.line([margin, y, right, y], fill="black", width=2)
    y += 18
    for line in rv["lines"]:
        f = font("sans", 29)
        d.text((margin, y), line["description"], font=f, fill="black")
        hsn = line["hsn_sac"] or "-"
        d.text((620 - d.textlength(hsn, font=f) / 2, y), hsn, font=f, fill="black")
        printed_qty = line["printed_qty"] if line["printed_qty"] is not None else line["qty"]
        qty_text = f"{printed_qty:g}"
        qx = 770 - d.textlength(qty_text, font=f) / 2
        d.text((qx, y), qty_text, font=f, fill="black")
        if line["printed_qty"] is not None:
            # strike printed qty, handwrite corrected qty beside it
            d.line([qx - 4, y + 20, qx + d.textlength(qty_text, font=f) + 4, y + 14],
                   fill=(20, 20, 160), width=4)
            d.text((qx + 28, y - 42), f"{line['qty']:g}",
                   font=font("italic", 48), fill=(20, 20, 160))
        rate_text = money(line["rate"])
        d.text((950 - d.textlength(rate_text, font=f), y), rate_text, font=f, fill="black")
        val_text = money(line["taxable_value"])
        d.text((right - d.textlength(val_text, font=f), y), val_text, font=f, fill="black")
        y += 46
        if line["discount"]:
            d.text((margin + 30, y), f"Less: discount {money(line['discount'])}",
                   font=font("sans", 26), fill=(90, 90, 90))
            y += 40
    d.line([margin, y + 6, right, y + 6], fill="black", width=2)
    y += 35

    # totals
    half = spec["rate_percent"] / 2
    total_rows = [("Taxable Value", rv["taxable_total"])]
    if spec["tax_type"] == "CGST_SGST":
        total_rows.append((f"CGST @ {half:g}%", rv["cgst"]))
        total_rows.append((f"SGST @ {half:g}%", rv["sgst"]))
    else:
        total_rows.append((f"IGST @ {spec['rate_percent']:g}%", rv["igst"]))
    if rv["round_off"]:
        total_rows.append(("Round Off", rv["round_off"]))
    label_x = 640
    for label, value in total_rows:
        f = font("sans", 30)
        d.text((label_x, y), label, font=f, fill="black")
        vt = money(value)
        d.text((right - d.textlength(vt, font=f), y), vt, font=f, fill="black")
        y += 46
    d.line([label_x, y + 4, right, y + 4], fill="black", width=2)
    y += 22
    f = font("sans_b", 34)
    d.text((label_x, y), "Grand Total", font=f, fill="black")
    vt = "₹ " + money(rv["grand_total"])
    vx = right - d.textlength(vt, font=f)
    d.text((vx, y), vt, font=f, fill="black")
    anchors["grand_total"] = (vx, y, right, y + 46)
    y += 80

    d.text((margin, y), "Amount in Words:", font=font("sans_b", 28), fill="black")
    y += 42
    d.text((margin, y), gt["grand_total_in_words"], font=font("sans", 29), fill="black")
    y += 90
    d.text((right - 320, y), "For " + spec["supplier"], font=font("sans", 26), fill=(60, 60, 60))
    y += 80
    d.text((right - 320, y), "Authorised Signatory", font=font("sans", 26), fill=(60, 60, 60))

    footer = "Synthetic document generated for hackathon testing. Fictitious company and GSTIN."
    d.text((margin, H - 70), footer, font=font("sans", 22), fill=(150, 150, 150))
    return img, anchors


def render_receipt(spec, gt, rv):
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    margin, right = 150, W - 150
    y = 120
    title = "CASH RECEIPT"
    tw = d.textlength(title, font=font("sans_b", 54))
    d.text(((W - tw) / 2, y), title, font=font("sans_b", 54), fill="black")
    y += 100
    for text, f in [(spec["supplier"], font("sans_b", 38)),
                    (spec["supplier_city"], font("sans", 30))]:
        tw = d.textlength(text, font=f)
        d.text(((W - tw) / 2, y), text, font=f, fill="black")
        y += 55
    dd, mm, yyyy = spec["date"][8:10], spec["date"][5:7], spec["date"][:4]
    d.text((margin, y + 20), f"Date: {dd}/{mm}/{yyyy}", font=font("sans", 30), fill="black")
    y += 120
    d.line([margin, y, right, y], fill="black", width=2)
    y += 30
    for i in spec["items"]:
        f = font("sans", 32)
        d.text((margin, y), f"{i['description']}  x{i['qty']:g}", font=f, fill="black")
        vt = fmt_intl(i["qty"] * i["rate"])
        d.text((right - d.textlength(vt, font=f), y), vt, font=f, fill="black")
        y += 55
    d.line([margin, y + 10, right, y + 10], fill="black", width=2)
    y += 40
    f = font("sans_b", 38)
    d.text((margin, y), "TOTAL", font=f, fill="black")
    vt = "₹ " + fmt_intl(rv["grand_total"])
    d.text((right - d.textlength(vt, font=f), y), vt, font=f, fill="black")
    y += 110
    d.text((margin, y), "Thank you! Please visit again.", font=font("sans", 30), fill=(60, 60, 60))
    footer = "Synthetic document generated for hackathon testing. Fictitious shop."
    d.text((70, H - 70), footer, font=font("sans", 22), fill=(150, 150, 150))
    return img, {}


def perturb(img, kind, anchors):
    if kind == "skew":
        return img.rotate(2.5, resample=Image.BICUBIC, fillcolor="white")
    if kind == "blur":
        img = img.filter(ImageFilter.GaussianBlur(radius=2.2))
        img = ImageEnhance.Contrast(img).enhance(0.55)
        return ImageEnhance.Brightness(img).enhance(1.06)
    if kind == "stamp":
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        x0, y0, x1, y1 = anchors["grand_total"]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        od.rounded_rectangle([cx - 190, cy - 70, cx + 190, cy + 70],
                             radius=24, outline=(190, 30, 30, 200), width=9)
        f = font("sans_b", 84)
        tw = od.textlength("PAID", font=f)
        od.text((cx - tw / 2, cy - 52), "PAID", font=f, fill=(190, 30, 30, 190))
        overlay = overlay.rotate(12, resample=Image.BICUBIC, center=(cx, cy))
        return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    if kind == "shadow":
        overlay = Image.new("L", img.size, 0)
        od = ImageDraw.Draw(overlay)
        for x in range(W):
            alpha = int(150 * max(0.0, (x / W - 0.35) / 0.65))
            od.line([(x, 0), (x, H)], fill=alpha)
        dark = Image.new("RGB", img.size, (25, 25, 35))
        img = Image.composite(dark, img, overlay)
        return ImageEnhance.Brightness(img).enhance(0.88)
    return img  # handwritten handled during render


def main():
    os.makedirs(CASES_DIR, exist_ok=True)
    ground_truth = []
    manifest = []
    for spec in CASES:
        gt, rv = compute(spec)
        if spec.get("receipt"):
            img, anchors = render_receipt(spec, gt, rv)
        else:
            img, anchors = render_invoice(spec, gt, rv)
        if spec.get("perturbation"):
            img = perturb(img, spec["perturbation"], anchors)
        filename = f"{spec['case_id']}.png"
        path = os.path.join(CASES_DIR, filename)
        img.save(path, "PNG")
        with open(path, "rb") as fh:
            digest = hashlib.sha256(fh.read()).hexdigest()
        manifest.append({"case_id": spec["case_id"], "file": f"cases/{filename}",
                         "sha256": digest})
        gt["group"] = spec["group"]
        gt["image"] = f"cases/{filename}"
        gt["expected_decision"] = spec.get("expected_decision", "auto_approve")
        gt["planted_error"] = spec.get("planted_error")
        gt["notes"] = spec["notes"]
        ground_truth.append(gt)
        print(f"{spec['case_id']} {spec['group']:<12} total={gt['grand_total']} "
              f"expected={gt['expected_decision']}")

    with open(os.path.join(HERE, "ground_truth.json"), "w") as fh:
        json.dump({"generated": "2026-12-22", "frozen": True,
                   "version": 2,
                   "note": "Synthetic cases only. Re-frozen as v2 on "
                           "2026-12-22 before any full test run: GSTIN "
                           "check characters corrected to the standard "
                           "mod-36 checksum (v1 dummy check chars failed "
                           "Patram's built-in GSTIN validator in TC01 "
                           "smoke runs; those smoke runs are not part of "
                           "the evaluation). All other case content, "
                           "amounts, planted errors and expected "
                           "decisions unchanged from v1; TC18 GSTIN "
                           "remains deliberately malformed (14 chars). "
                           "Do not edit cases to chase scores after the "
                           "first full Patram run; regenerate + re-freeze "
                           "with a new manifest if changed.",
                   "cases": ground_truth}, fh, indent=2, ensure_ascii=False)
    with open(os.path.join(HERE, "manifest.json"), "w") as fh:
        json.dump({"generated": "2026-12-22", "version": 2,
                   "algorithm": "sha256",
                   "note": "v2 re-freeze 2026-12-22: GSTIN checksum fix "
                           "only; see ground_truth.json note.",
                   "files": manifest}, fh, indent=2)
    print(f"\nWrote {len(ground_truth)} cases to {CASES_DIR}")


if __name__ == "__main__":
    main()
