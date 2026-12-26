import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from io import BytesIO

from backend.models.bookkeeping import ConfirmReceipt
from backend.models.farm import ExpenseInput
from backend.services.farm_records import RecordConflict
from backend.services.sarvam_client import get_client

MAX_RECEIPT_BYTES = 8 * 1024 * 1024
DOC_OPTIONS = {"max_retries": 0}
PDF_MIME = "application/pdf"
FORMATS = {"image/jpeg": "jpg", "image/png": "png", PDF_MIME: "pdf"}


def file_type(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"%PDF-") and b"%%EOF" in data[-1024:]:
        return PDF_MIME
    return None


def text_field(description):
    return {"type": "string", "description": description}


def money_field(description):
    return {"type": "number", "description": description + " In INR."}


SCHEMA = {
    "type": "object", "properties": {
        "shop": text_field("Merchant or shop name"),
        "invoice_number": text_field("Receipt or invoice number, if printed"),
        "purchase_date": text_field("Purchase date in YYYY-MM-DD"),
        "currency": text_field("ISO currency code evidenced on the bill, such as INR when ₹ or rupees appear"),
        "items": {"type": "array", "description": "Individual purchased products only, excluding totals, taxes and discounts",
                  "items": {"type": "object", "properties": {
                      "product": text_field("Printed product name"),
                      "product_en": text_field("Faithful English name of this same product. Preserve brands and do not add details."),
                      "product_te": text_field("Faithful Telugu name of this same product. Preserve brands and do not add details."),
                      "quantity": {"type": "number", "description": "Printed quantity"},
                      "unit_price": money_field("Printed price for one unit"),
                      "total": money_field("Printed line total"),
                  }}},
        "discount": money_field("Document-wide discount total, if printed"),
        "tax": money_field("Combined bill tax, including applicable GST components, if printed"),
        "bill_total": money_field("Final amount to pay, after taxes and discounts"),
    },
}

CATEGORY_TERMS = {
    "seeds": r"\bseeds?\b|విత్తన",
    "fertilizer": r"\bfertili[sz]ers?\b|\b(?:urea|dap|npk|potash|compost)\b|ఎరువ|యూరియా",
    "pesticides": r"\b(?:pesticide|insecticide|fungicide|herbicide)s?\b|పురుగుమంద",
    "diesel": r"\bdiesel\b|డీజిల్",
    "equipment": r"\b(?:tractor|machinery|sprayer|equipment)\b|పరికర",
    "irrigation": r"\b(?:irrigation|drip)\b|నీటిపారుదల",
    "transport": r"\b(?:transport|freight)\b|రవాణా",
}
CATEGORY_TE = {"seeds": "విత్తనాలు", "fertilizer": "ఎరువులు", "pesticides": "పురుగుమందులు", "diesel": "డీజిల్",
               "equipment": "పరికరాలు", "irrigation": "నీటిపారుదల", "transport": "రవాణా", "other": "ఇతర ఖర్చు"}


def submit_document(data, mime, language, key):
    endpoint = get_client().doc_ai
    return endpoint.extract(
        file=[("receipt." + FORMATS[mime], BytesIO(data), mime)],
        language=language, schema=json.dumps(SCHEMA), output_format="json",
        instructions="Read the printed values. Leave missing fields null. Never treat subtotals, tax or discounts as items.",
        idempotency_key=key, request_options=DOC_OPTIONS,
    ).job_id


def document_result(job_id):
    endpoint = get_client().doc_ai
    status = endpoint.get_status(job_id=job_id, request_options=DOC_OPTIONS).status
    if status in ("failed", "rejected", "cancelled"):
        return normalize_result({}, {}, unreadable=True)
    if status not in ("completed", "partially_completed"):
        return None
    result = endpoint.get_results(job_id=job_id, request_options=DOC_OPTIONS)
    return normalize_result(result.result or {}, result.annotations or {}, unreadable=status == "partially_completed")


def clean_text(value):
    return str(value).strip()[:80] if isinstance(value, str) else ""


def decimal_text(value, places):
    if value is None or isinstance(value, bool):
        return ""
    try:
        amount = Decimal(str(value))
        if amount.is_finite() and 0 <= amount <= 100_000_000 and amount == round(amount, places):
            return format(amount.normalize(), "f")
    except (InvalidOperation, ValueError):
        pass
    return ""


def annotation_scores(value, prefix=""):
    if isinstance(value, dict):
        if isinstance(value.get("confidence"), (int, float)):
            yield prefix, value["confidence"]
        for key, child in value.items():
            if isinstance(child, (list, dict)):
                yield from annotation_scores(child, f"{prefix}.{key}" if prefix else key)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from annotation_scores(child, f"{prefix}.{index}")


def normalize_result(raw, annotations, *, unreadable=False):
    if not isinstance(raw, dict):
        raw = {}
    scores = dict(annotation_scores(annotations))
    uncertain = []

    def read(key, value):
        if not value or scores.get(key, scores.get(re.sub(r"\.(\d+)\.", r"[\1].", key), 0)) < 0.8:
            uncertain.append(key)
        return value

    purchased = clean_text(raw.get("purchase_date"))
    try:
        purchased = date.fromisoformat(purchased).isoformat()
    except ValueError:
        purchased = ""
    items = []
    raw_items = raw.get("items")
    for index, row in enumerate(raw_items[:50] if isinstance(raw_items, list) else []):
        if not isinstance(row, dict):
            continue
        prefix = f"items.{index}."
        product = read(prefix + "product", clean_text(row.get("product")))
        categories = [name for name, regex in CATEGORY_TERMS.items() if re.search(regex, product, re.I)]
        category = categories[0] if len(categories) == 1 else "other"
        en = clean_text(row.get("product_en")) or (category.replace("_", " ").capitalize() + " · " + product)[:80]
        te = clean_text(row.get("product_te")) or (CATEGORY_TE[category] + " · " + product)[:80]
        items.append({"product": product, "quantity": read(prefix + "quantity", decimal_text(row.get("quantity"), 3)),
                      "unit_price": read(prefix + "unit_price", decimal_text(row.get("unit_price"), 2)),
                      "total": read(prefix + "total", decimal_text(row.get("total"), 2)), "category": category,
                      "description_te": te, "description_en": en})
    currency = read("currency", clean_text(raw.get("currency")).upper())
    draft = {"shop": read("shop", clean_text(raw.get("shop"))), "invoice_number": clean_text(raw.get("invoice_number")),
             "purchase_date": read("purchase_date", purchased), "items": items,
             "discount": read("discount", decimal_text(raw.get("discount"), 2)),
             "tax": read("tax", decimal_text(raw.get("tax"), 2)), "currency": currency,
             "bill_total": read("bill_total", decimal_text(raw.get("bill_total"), 2))}
    return {"draft": draft, "uncertain": uncertain, "unreadable": unreadable or not items}


def allocate(total, weights):
    subtotal = sum(weights)
    portions = [divmod(total * weight, subtotal) for weight in weights]
    amounts = [part[0] for part in portions]
    order = sorted(range(len(weights)), key=lambda i: -portions[i][1])
    for index in order[:total - sum(amounts)]:
        amounts[index] += 1
    return amounts


def fingerprint(receipt):
    fields = [receipt.shop.casefold().strip(), receipt.purchase_date.isoformat()]
    if receipt.invoice_number:
        fields.extend(["invoice", receipt.invoice_number.casefold().strip()])
    else:
        fields.extend([receipt.bill_total_paise, sorted((item.product.casefold().strip(), item.total_paise) for item in receipt.items)])
    return sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()


def confirm_scan(records, scan, receipt: ConfirmReceipt):
    if scan["confirmed"]:
        return json.loads(scan["confirmed"])
    if not scan["draft"]:
        raise RecordConflict("Wait for the scan to finish before confirming.")
    draft = json.loads(scan["draft"])["draft"]
    if draft["currency"] and draft["currency"] not in ("INR", "₹", "RS"):
        raise RecordConflict("Only INR receipts can be recorded.")
    farm = records._require_farm()
    records.season(receipt.season_id)
    key = fingerprint(receipt)
    if records.db.execute("SELECT 1 FROM receipt_scans WHERE farm_id=? AND fingerprint=?", (farm, key)).fetchone():
        raise RecordConflict("A receipt with these details was already recorded.")
    portions = allocate(receipt.bill_total_paise, [item.total_paise for item in receipt.items])
    expense_ids = []
    for item, amount in zip(receipt.items, portions):
        if amount == 0:
            continue
        expense = records.save_expense(ExpenseInput(
            season_id=receipt.season_id, category=item.category, amount_rupees=format(Decimal(amount) / 100, ".2f"),
            description=item.product, description_en=item.description_en, description_te=item.description_te,
            spent_on=receipt.purchase_date,
        ))
        expense_ids.append(expense["id"])
    result = {"id": scan["id"], "expense_ids": expense_ids, "total_paise": receipt.bill_total_paise}
    records.db.executemany("INSERT INTO scan_expenses VALUES (?,?,?)", ((farm, scan["id"], e) for e in expense_ids))
    saved = {**result, "receipt": receipt.model_dump(mode="json")}
    records.db.execute("UPDATE receipt_scans SET fingerprint=?,confirmed=? WHERE farm_id=? AND id=?",
                       (key, json.dumps(saved, ensure_ascii=False), farm, scan["id"]))
    return saved
