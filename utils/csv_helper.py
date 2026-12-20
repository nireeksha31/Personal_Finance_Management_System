"""CSV bank statement parsing, auto-categorization, deduplication, and safe CSV exports."""

import csv
import hashlib
import io
import re
from datetime import datetime
from typing import Any, Optional

# Common header aliases found in Indian & international bank CSV statements
DATE_HEADERS = {"date", "txn date", "transaction date", "value date", "posting date", "trans date"}
DESC_HEADERS = {"description", "narration", "particulars", "details", "remarks", "merchant", "memo", "title"}
AMOUNT_HEADERS = {"amount", "txn amount", "transaction amount", "value"}
DEBIT_HEADERS = {"debit", "withdrawal", "withdrawal amt", "withdrawal amt.", "debit amount", "dr", "paid out"}
CREDIT_HEADERS = {"credit", "deposit", "deposit amt", "deposit amt.", "credit amount", "cr", "paid in"}
TYPE_HEADERS = {"type", "txn type", "transaction type", "dr/cr", "cr/dr"}
METHOD_HEADERS = {"payment method", "mode", "channel", "method", "instrument"}


def sanitize_csv_cell(value: Any) -> str:
    """Prevent CSV formula injection in exported spreadsheets."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def build_csv_response_bytes(headers: list[str], rows: list[list[Any]]) -> bytes:
    """Serialize headers and rows into UTF-8 CSV bytes safely."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([sanitize_csv_cell(h) for h in headers])
    for row in rows:
        writer.writerow([sanitize_csv_cell(cell) for cell in row])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def normalize_description(text: str) -> str:
    """Normalize transaction descriptions for stable duplicate fingerprints."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip().lower())
    cleaned = re.sub(r"[^a-z0-9 ]", "", cleaned)
    return cleaned[:160]


def make_tx_fingerprint(user_id: int, tx_date: str, amount: float, description: str, tx_type: str) -> str:
    """Compute a deterministic SHA-256 fingerprint for duplicate detection."""
    payload = f"{user_id}|{tx_date}|{float(amount):.2f}|{tx_type.lower()}|{normalize_description(description)}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _parse_amount(raw: Any) -> Optional[float]:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text in ("-", "--", "N/A", "na"):
        return None
    # Strip currency symbols, commas, spaces, Dr/Cr markers
    neg = False
    if text.startswith("(") and text.endswith(")"):
        neg = True
        text = text[1:-1]
    text = re.sub(r"[₹$€£,\s]", "", text)
    if text.lower().endswith("dr"):
        neg = True
        text = text[:-2]
    elif text.lower().endswith("cr"):
        text = text[:-2]
    try:
        val = float(text)
    except ValueError:
        return None
    if val != val:
        return None
    return -val if neg and val > 0 else val


def _parse_date(raw: Any) -> Optional[str]:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    # Drop trailing timestamp if present
    text_date = text.split(" ")[0].strip() if "T" not in text else text.split("T")[0].strip()
    for candidate in (text, text_date):
        for fmt in (
            "%Y-%m-%d",
            "%d-%m-%Y",
            "%d/%m/%Y",
            "%m/%d/%Y",
            "%Y/%m/%d",
            "%d.%m.%Y",
            "%d-%b-%Y",
            "%d %b %Y",
            "%d-%B-%Y",
            "%d %B %Y",
            "%d/%m/%y",
            "%d-%m-%y",
        ):
            try:
                return datetime.strptime(candidate, fmt).date().isoformat()
            except ValueError:
                continue
    return None


def _detect_column(headers_lower: list[str], candidates: set[str]) -> Optional[int]:
    for idx, h in enumerate(headers_lower):
        if h in candidates:
            return idx
    for idx, h in enumerate(headers_lower):
        for c in candidates:
            if c in h:
                return idx
    return None


def parse_statement_csv(file_bytes: bytes) -> dict[str, Any]:
    """Read raw bank CSV bytes and extract headers plus normalized transaction rows."""
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = file_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("Unable to decode CSV file encoding. Please save as UTF-8 CSV.")

    # Detect delimiter safely
    sample = text[:4096]
    delimiter = ","
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","

    reader = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    if not reader or len(reader) < 2:
        raise ValueError("CSV file must include a header row and at least one transaction row.")

    # Skip leading empty rows or metadata lines until a likely header row is found
    header_idx = 0
    for i, row in enumerate(reader[:10]):
        joined = " ".join(c.strip().lower() for c in row)
        if any(k in joined for k in ("date", "amount", "debit", "credit", "description", "narration")):
            header_idx = i
            break

    raw_headers = [c.strip() for c in reader[header_idx]]
    headers_lower = [h.lower() for h in raw_headers]

    date_col = _detect_column(headers_lower, DATE_HEADERS)
    desc_col = _detect_column(headers_lower, DESC_HEADERS)
    amount_col = _detect_column(headers_lower, AMOUNT_HEADERS)
    debit_col = _detect_column(headers_lower, DEBIT_HEADERS)
    credit_col = _detect_column(headers_lower, CREDIT_HEADERS)
    type_col = _detect_column(headers_lower, TYPE_HEADERS)
    method_col = _detect_column(headers_lower, METHOD_HEADERS)

    rows = []
    skipped = 0
    for row_num, raw_row in enumerate(reader[header_idx + 1 :], start=header_idx + 2):
        if not raw_row or not any(c.strip() for c in raw_row):
            continue

        def cell(idx: Optional[int]) -> str:
            if idx is None or idx >= len(raw_row):
                return ""
            return raw_row[idx].strip()

        tx_date = _parse_date(cell(date_col))
        description = cell(desc_col) or f"Statement Entry #{row_num}"
        method = cell(method_col) or "Bank Transfer"

        tx_type = "expense"
        amount = None

        if debit_col is not None or credit_col is not None:
            dr = _parse_amount(cell(debit_col)) if debit_col is not None else None
            cr = _parse_amount(cell(credit_col)) if credit_col is not None else None
            if cr is not None and cr > 0:
                tx_type = "income"
                amount = abs(cr)
            elif dr is not None and abs(dr) > 0:
                tx_type = "expense"
                amount = abs(dr)
        elif amount_col is not None:
            amt = _parse_amount(cell(amount_col))
            if amt is not None and amt != 0:
                type_val = cell(type_col).lower() if type_col is not None else ""
                if type_val in ("cr", "credit", "income", "deposit", "in"):
                    tx_type = "income"
                    amount = abs(amt)
                elif type_val in ("dr", "debit", "expense", "withdrawal", "out"):
                    tx_type = "expense"
                    amount = abs(amt)
                elif amt < 0:
                    tx_type = "expense"
                    amount = abs(amt)
                else:
                    tx_type = "income" if "salary" in description.lower() or "credit" in description.lower() or "refund" in description.lower() else "expense"
                    amount = abs(amt)

        if not tx_date or amount is None or amount <= 0:
            skipped += 1
            continue

        rows.append(
            {
                "row_num": row_num,
                "date": tx_date,
                "description": description[:200],
                "amount": round(amount, 2),
                "type": tx_type,
                "payment_method": method[:50],
            }
        )

    return {
        "headers": raw_headers,
        "rows": rows,
        "skipped_unparseable": skipped,
        "detected": {
            "date": raw_headers[date_col] if date_col is not None else None,
            "description": raw_headers[desc_col] if desc_col is not None else None,
            "amount": raw_headers[amount_col] if amount_col is not None else None,
            "debit": raw_headers[debit_col] if debit_col is not None else None,
            "credit": raw_headers[credit_col] if credit_col is not None else None,
            "type": raw_headers[type_col] if type_col is not None else None,
        },
    }


def auto_categorize(
    description: str,
    tx_type: str,
    rules: list[dict[str, Any]],
    fallback_income_cat_id: Optional[int],
    fallback_expense_cat_id: Optional[int],
) -> Optional[int]:
    """Match a transaction description against user categorization rules ordered by priority."""
    haystack = (description or "").lower()
    for rule in rules:
        if not rule.get("is_active", 1):
            continue
        if rule.get("transaction_type") != tx_type:
            continue
        keyword = (rule.get("keyword") or "").strip().lower()
        if keyword and keyword in haystack:
            return rule["category_id"]
    # Try matching across types only if nothing matched above? Better to keep type integrity.
    return fallback_income_cat_id if tx_type == "income" else fallback_expense_cat_id
