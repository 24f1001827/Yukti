from __future__ import annotations

from collections import defaultdict
import csv
from datetime import datetime
from io import BytesIO, StringIO
import json
import re
from typing import Any, Optional
import uuid

import pandas as pd
from sqlalchemy.orm import Session

from core.database_models import ImportProfile, Order, OrderLineItem, Product
from core.logger import get_logger
from ml.strategist import _has_configured_llm_key
from models.schemas import normalize_phone_number

logger = get_logger(__name__)

_HEADER_KEYWORDS = {
    "product", "item", "particulars", "sku", "code", "description", "title",
    "qty", "quantity", "units", "billed", "nos", "pcs",
    "price", "rate", "mrp", "amount", "total", "revenue", "value", "sales",
    "date", "time", "timestamp", "voucher", "invoice", "bill", "order",
    "customer", "party", "buyer", "client", "phone", "mobile", "contact", "whatsapp", "email", "channel", "source",
    "cost", "cogs", "stock", "inventory", "promo", "discount",
}

_SYNONYMS: dict[str, list[tuple[str, float]]] = {
    "product_id": [
        ("product_id", 1.0), ("sku", 0.98), ("variant_sku", 0.96), ("item_code", 0.95),
        ("product_code", 0.95), ("part_no", 0.9), ("article_code", 0.9), ("item_id", 0.92),
        ("asin", 0.88), ("barcode", 0.84), ("code", 0.72),
    ],
    "product_name": [
        ("product_name", 1.0), ("item_name", 0.98), ("particulars", 0.96), ("item_description", 0.94),
        ("product_title", 0.94), ("product", 0.88), ("item", 0.86), ("description", 0.82),
        ("lineitem_name", 0.96), ("title", 0.8), ("goods", 0.8), ("material", 0.8),
    ],
    "quantity": [
        ("quantity", 1.0), ("qty", 0.98), ("billed_qty", 0.96), ("actual_qty", 0.94),
        ("lineitem_quantity", 0.96), ("units_sold", 0.95), ("net_qty", 0.93),
        ("units", 0.86), ("pcs", 0.84), ("nos", 0.84), ("count", 0.75),
    ],
    "unit_price": [
        ("unit_price", 1.0), ("selling_price", 0.97), ("item_price", 0.96), ("lineitem_price", 0.96),
        ("rate", 0.94), ("sales_price", 0.94), ("price_per_unit", 0.95), ("price", 0.9),
        ("mrp", 0.82), ("unit_rate", 0.95),
    ],
    "line_total": [
        ("line_total", 1.0), ("net_amount", 0.95), ("item_total", 0.95), ("total_amount", 0.92),
        ("sales_amount", 0.92), ("gross_amount", 0.9), ("amount", 0.88), ("value", 0.82),
        ("total", 0.8), ("revenue", 0.85),
    ],
    "order_time": [
        ("order_time", 1.0), ("order_date", 0.98), ("invoice_date", 0.96), ("bill_date", 0.96),
        ("voucher_date", 0.96), ("txn_date", 0.94), ("transaction_date", 0.94), ("created_at", 0.92),
        ("posting_date", 0.9), ("timestamp", 0.92), ("date", 0.92),
    ],
    "invoice_id": [
        ("order_id", 1.0), ("invoice_no", 0.97), ("invoice_id", 0.97), ("invoice_number", 0.97),
        ("voucher_no", 0.96), ("voucher_number", 0.96), ("bill_no", 0.95), ("order_number", 0.96),
        ("order_name", 0.88), ("receipt_no", 0.92), ("vch_no", 0.94),
    ],
    "customer_name": [
        ("customer_name", 1.0), ("party_name", 0.97), ("party_account_name", 0.96),
        ("buyer_name", 0.95), ("client_name", 0.94), ("billing_name", 0.92),
        ("customer", 0.9), ("party", 0.88), ("buyer", 0.88), ("account_name", 0.85),
    ],
    "customer_phone": [
        ("customer_phone", 1.0), ("mobile_number", 0.98), ("mobile_no", 0.98), ("mobile", 0.96),
        ("phone_number", 0.97), ("phone_no", 0.97), ("phone", 0.95), ("contact_number", 0.95),
        ("contact_no", 0.95), ("whatsapp", 0.93), ("buyer_phone", 0.96), ("cell", 0.86),
    ],
    "customer_email": [
        ("customer_email", 1.0), ("buyer_email", 0.96), ("billing_email", 0.95),
        ("email", 0.94), ("e_mail", 0.94), ("email_address", 0.94),
    ],
    "unit_cost": [
        ("unit_cost", 1.0), ("cost_price", 0.96), ("purchase_rate", 0.94), ("buying_price", 0.94),
        ("landing_cost", 0.92), ("cogs", 0.92), ("item_cost", 0.94), ("cost", 0.88),
    ],
    "channel": [
        ("channel", 1.0), ("sales_channel", 0.97), ("order_source", 0.94), ("source_name", 0.9),
        ("platform", 0.88), ("store", 0.82), ("source", 0.84), ("medium", 0.8),
    ],
    "is_promotion": [
        ("is_promotion", 1.0), ("promotion", 0.92), ("promo", 0.92), ("on_sale", 0.9),
        ("discount_applied", 0.9), ("has_discount", 0.9), ("discount_code", 0.82), ("coupon", 0.82),
    ],
    "inventory_level": [
        ("inventory_level", 1.0), ("stock_on_hand", 0.98), ("closing_stock", 0.95),
        ("available_stock", 0.94), ("available_qty", 0.92), ("stock", 0.88), ("inventory", 0.88),
    ],
}

_SUMMARY_ROW_RE = re.compile(
    r"^\s*(grand\s*total|sub\s*-?\s*total|total|net\s*total|page\s*total|closing\s*balance|carried\s*forward|brought\s*forward)\b",
    re.IGNORECASE,
)


def _norm_header(val: Any) -> str:
    s = str(val or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s


def compute_header_signature(columns: list[str]) -> str:
    normed = sorted({_norm_header(c) for c in columns if _norm_header(c)})
    return "|".join(normed)


def _is_empty_cell(val: Any) -> bool:
    if val is None:
        return True
    try:
        if pd.isna(val):
            return True
    except Exception:
        pass
    s = str(val).strip()
    return s == "" or s.lower() in {"nan", "none", "null"}


def clean_numeric(val: Any, allow_unit_suffix: bool = False) -> Optional[float]:
    """Parse messy numbers like '₹ 1,250.50', 'Rs. 450/-', '(120.00)', or '12 Nos'."""
    if _is_empty_cell(val):
        return None
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)

    s = str(val).strip()
    if not s or s in {"-", "--", "—", "N/A", "n/a", "nil", "NIL"}:
        return None

    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative = True
        s = s[1:-1].strip()

    # Remove Indian/global currency symbols and trailing '/-'
    s = re.sub(r"(?i)\b(?:inr|usd|eur|gbp|rs)\b\.?", "", s)
    s = s.replace("₹", "").replace("$", "").replace("€", "").replace("£", "")
    s = re.sub(r"/-+$", "", s).strip()
    s = s.replace(",", "")

    if allow_unit_suffix:
        # Handle Tally quantities like "12 Nos", "5.00 Pcs", "3 Boxes", "10 units"
        m = re.match(r"^([+-]?\d+(?:\.\d+)?)\s*[a-zA-Z.]*$", s)
        if m:
            num = float(m.group(1))
            return -num if negative else num

    try:
        num = float(s)
        return -num if negative else num
    except ValueError:
        return None


def parse_flexible_date(val: Any, dayfirst: bool = True) -> Optional[datetime]:
    if _is_empty_cell(val):
        return None
    if isinstance(val, datetime):
        return val.replace(tzinfo=None)
    if isinstance(val, pd.Timestamp):
        return val.to_pydatetime().replace(tzinfo=None)

    s = str(val).strip()
    if not s:
        return None

    # ISO YYYY-MM-DD should never flip month and day even when dayfirst=True
    if re.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}", s):
        try:
            dt = pd.to_datetime(s, dayfirst=False, errors="raise")
            return dt.to_pydatetime().replace(tzinfo=None)
        except Exception:
            pass

    try:
        dt = pd.to_datetime(s, dayfirst=dayfirst, errors="raise")
        return dt.to_pydatetime().replace(tzinfo=None)
    except Exception:
        return None


def _detect_dayfirst(values: list[Any]) -> tuple[bool, bool]:
    """Return (dayfirst, is_ambiguous) from sample date cells."""
    saw_slash_date = False
    for v in values:
        if _is_empty_cell(v):
            continue
        s = str(v).strip()
        if re.match(r"^\d{4}[-/]", s):
            continue
        m = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})", s)
        if m:
            saw_slash_date = True
            first = int(m.group(1))
            second = int(m.group(2))
            if first > 12 and second <= 12:
                return True, False
            if second > 12 and first <= 12:
                return False, False
    # Default to DD/MM/YYYY (True), mark ambiguous if non-ISO slash dates exist with both parts <= 12
    return True, saw_slash_date


def _parse_promo_flag(val: Any) -> bool:
    if _is_empty_cell(val):
        return False
    if isinstance(val, bool):
        return val
    s = str(val).strip().lower()
    if s in {"1", "true", "yes", "y", "promo", "sale", "applied"}:
        return True
    if s in {"0", "false", "no", "n", "none", "regular"}:
        return False
    # If mapped to a discount_code or discount_amount column: non-zero / non-empty code means promo!
    num = clean_numeric(s)
    if num is not None:
        return num > 0
    return len(s) > 1


def _read_raw_grid(filename: str, contents: bytes, sheet_name: Optional[str] = None) -> tuple[pd.DataFrame, Optional[str], list[str], str]:
    lower = (filename or "").lower()
    if lower.endswith((".xlsx", ".xls")):
        sheets_dict = pd.read_excel(BytesIO(contents), sheet_name=None, header=None, dtype=object)
        if not sheets_dict:
            raise ValueError("Excel workbook contains no sheets")
        sheet_names = list(sheets_dict.keys())
        chosen = sheet_name if (sheet_name and sheet_name in sheets_dict) else None
        if not chosen:
            # Pick sheet with the richest tabular footprint
            best_score = -1
            for name, sdf in sheets_dict.items():
                non_empty_rows = int((sdf.notna().sum(axis=1) >= 2).sum()) if not sdf.empty else 0
                score = non_empty_rows * max(1, min(int(sdf.shape[1]), 15))
                if score > best_score:
                    best_score = score
                    chosen = name
        return sheets_dict[chosen].copy(), chosen, sheet_names, "Excel Workbook"

    # CSV / TSV
    text: Optional[str] = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = contents.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("Could not decode text file")

    sample = "\n".join(text.splitlines()[:25])
    sep = ","
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=[",", "\t", ";", "|"])
        sep = dialect.delimiter
    except Exception:
        if "\t" in sample and sample.count("\t") > sample.count(","):
            sep = "\t"
        elif ";" in sample and sample.count(";") > sample.count(","):
            sep = ";"

    rows = list(csv.reader(StringIO(text), delimiter=sep))
    if not rows:
        raise ValueError("File is empty")
    max_width = max((len(r) for r in rows), default=0)
    padded = [r + [None] * (max_width - len(r)) for r in rows]
    df = pd.DataFrame(padded, dtype=object)
    return df, None, [], "CSV / Delimited Text"


def _detect_header_row(raw_df: pd.DataFrame) -> int:
    max_scan = min(25, len(raw_df))
    best_idx = 0
    best_score = -1e9

    for idx in range(max_scan):
        row_vals = [raw_df.iat[idx, c] for c in range(raw_df.shape[1])]
        non_empty = [str(v).strip() for v in row_vals if not _is_empty_cell(v)]
        if len(non_empty) < 2:
            continue

        text_cells = 0
        numeric_cells = 0
        keyword_hits = 0
        for cell in non_empty:
            if clean_numeric(cell) is not None:
                numeric_cells += 1
            else:
                text_cells += 1
            tokens = set(_norm_header(cell).split("_"))
            if tokens & _HEADER_KEYWORDS:
                keyword_hits += 1

        distinct_ratio = len(set(c.lower() for c in non_empty)) / max(1, len(non_empty))
        score = (
            len(non_empty) * 2.0
            + text_cells * 2.5
            - numeric_cells * 3.0
            + keyword_hits * 5.0
            + distinct_ratio * 3.0
            - idx * 0.15
        )
        if score > best_score:
            best_score = score
            best_idx = idx

    return best_idx


def _extract_table(raw_df: pd.DataFrame, header_row_idx: int) -> tuple[list[str], pd.DataFrame]:
    raw_headers = [raw_df.iat[header_row_idx, c] for c in range(raw_df.shape[1])]
    columns: list[str] = []
    seen: dict[str, int] = {}
    keep_col_indices: list[int] = []

    body = raw_df.iloc[header_row_idx + 1 :].copy()

    for c_idx, h_val in enumerate(raw_headers):
        col_has_data = any(not _is_empty_cell(v) for v in body.iloc[:, c_idx].head(100)) if not body.empty else False
        if _is_empty_cell(h_val) and not col_has_data:
            continue
        base_name = str(h_val).strip() if not _is_empty_cell(h_val) else f"Column_{c_idx + 1}"
        count = seen.get(base_name.lower(), 0)
        seen[base_name.lower()] = count + 1
        final_name = f"{base_name} ({count + 1})" if count > 0 else base_name
        columns.append(final_name)
        keep_col_indices.append(c_idx)

    if not keep_col_indices:
        raise ValueError("No usable columns detected in file")

    clean_df = body.iloc[:, keep_col_indices].copy()
    clean_df.columns = columns
    clean_df["_source_row"] = [header_row_idx + 2 + i for i in range(len(clean_df))]
    return columns, clean_df


def _score_header(col_name: str, field_key: str) -> float:
    norm = _norm_header(col_name)
    if not norm:
        return 0.0
    best = 0.0
    for syn, weight in _SYNONYMS.get(field_key, []):
        if norm == syn:
            best = max(best, weight)
        elif syn in norm or norm in syn:
            if len(syn) >= 4:
                best = max(best, weight * 0.82)
    return round(best, 3)


def _propose_column_mapping(columns: list[str], df: pd.DataFrame) -> tuple[dict[str, Any], dict[str, float], list[str]]:
    """Infer column mapping deterministically with optional LLM assistance on low-confidence headers."""
    scores: dict[str, dict[str, float]] = {}
    for field in _SYNONYMS:
        scores[field] = {col: _score_header(col, field) for col in columns}

    # Boost scores with data-type evidence on sample values
    for col in columns:
        sample_vals = [v for v in df[col].head(25).tolist() if not _is_empty_cell(v)]
        if not sample_vals:
            continue
        email_hits = sum(1 for v in sample_vals if "@" in str(v) and "." in str(v))
        if email_hits >= max(1, len(sample_vals) // 2):
            scores["customer_email"][col] = max(scores["customer_email"][col], 0.92)

        phone_hits = 0
        for v in sample_vals:
            raw_p = str(v).strip()
            if raw_p.endswith(".0"):
                raw_p = raw_p[:-2]
            digits_p = re.sub(r"\D+", "", raw_p)
            if (len(digits_p) == 10 and digits_p[0] in "6789") or (len(digits_p) == 12 and digits_p.startswith("91") and digits_p[2] in "6789"):
                phone_hits += 1
        if phone_hits >= max(1, len(sample_vals) // 2):
            scores["customer_phone"][col] = max(scores["customer_phone"][col], 0.92)

        num_hits = sum(1 for v in sample_vals if clean_numeric(v, allow_unit_suffix=True) is not None)
        if num_hits == 0:
            # Non-numeric columns cannot be quantity, unit_price, line_total, unit_cost, or inventory_level
            for num_field in ("quantity", "unit_price", "line_total", "unit_cost", "inventory_level"):
                scores[num_field][col] = 0.0

    used_cols: set[str] = set()
    chosen: dict[str, Optional[str]] = {}
    confidences: dict[str, float] = {}

    priority_order = [
        "product_id",
        "product_name",
        "quantity",
        "unit_price",
        "line_total",
        "order_time",
        "invoice_id",
        "customer_phone",
        "customer_email",
        "customer_name",
        "unit_cost",
        "channel",
        "is_promotion",
        "inventory_level",
    ]

    for field in priority_order:
        candidates = sorted(
            ((col, sc) for col, sc in scores[field].items() if col not in used_cols and sc >= 0.65),
            key=lambda x: x[1],
            reverse=True,
        )
        if candidates:
            col, sc = candidates[0]
            chosen[field] = col
            confidences[field] = sc
            used_cols.add(col)
        else:
            chosen[field] = None
            confidences[field] = 0.0

    # Determine price_value and price_mode
    ambiguities: list[str] = []
    if chosen["unit_price"]:
        price_col = chosen["unit_price"]
        price_mode = "unit_price"
        confidences["price_value"] = confidences["unit_price"]
    elif chosen["line_total"]:
        price_col = chosen["line_total"]
        price_mode = "line_total"
        confidences["price_value"] = confidences["line_total"]
        ambiguities.append(
            f"Mapped '{price_col}' as Line Total — Yukti will divide by Quantity to compute unit price. Switch to Unit Price if '{price_col}' is already per-unit."
        )
    else:
        price_col = None
        price_mode = "unit_price"
        confidences["price_value"] = 0.0

    # Detect date format (DD/MM vs MM/DD)
    date_dayfirst = True
    if chosen["order_time"]:
        sample_dates = df[chosen["order_time"]].head(30).tolist()
        date_dayfirst, date_ambiguous = _detect_dayfirst(sample_dates)
        if date_ambiguous:
            ambiguities.append(
                f"Dates in '{chosen['order_time']}' use slash/dash format with numbers ≤ 12. Defaulting to DD/MM/YYYY — toggle if your export uses MM/DD/YYYY."
            )

    mapping: dict[str, Any] = {
        "product_id": chosen["product_id"],
        "product_name": chosen["product_name"],
        "quantity": chosen["quantity"],
        "price_value": price_col,
        "price_mode": price_mode,
        "order_time": chosen["order_time"],
        "date_dayfirst": date_dayfirst,
        "invoice_id": chosen["invoice_id"],
        "customer_name": chosen["customer_name"],
        "customer_phone": chosen["customer_phone"],
        "customer_email": chosen["customer_email"],
        "unit_cost": chosen["unit_cost"],
        "channel": chosen["channel"],
        "is_promotion": chosen["is_promotion"],
        "inventory_level": chosen["inventory_level"],
    }

    # Optional LLM assist if key fields are still unmapped and LLM key is configured
    missing_core = (not mapping["product_id"] and not mapping["product_name"]) or not mapping["quantity"] or not mapping["price_value"]
    if missing_core and _has_configured_llm_key():
        try:
            from core.llm import get_llm

            sample_records = df[columns].head(5).fillna("").astype(str).to_dict(orient="records")
            prompt = (
                "Map these spreadsheet columns to Yukti order fields. Return ONLY valid JSON with keys: "
                "product_id, product_name, quantity, price_value, price_mode ('unit_price' or 'line_total'), "
                "order_time, invoice_id, customer_name, customer_email, unit_cost, channel, is_promotion, inventory_level. "
                "Use exact column names from the provided list or null.\n"
                f"Columns: {json.dumps(columns)}\n"
                f"Sample rows: {json.dumps(sample_records)}"
            )
            resp = get_llm().invoke(prompt)
            raw_txt = str(getattr(resp, "content", "")).strip()
            m = re.search(r"\{.*\}", raw_txt, re.DOTALL)
            if m:
                llm_map = json.loads(m.group(0))
                valid_col_set = set(columns)
                for k in mapping:
                    if k in ("price_mode", "date_dayfirst"):
                        continue
                    if not mapping[k] and llm_map.get(k) in valid_col_set:
                        mapping[k] = llm_map[k]
                        confidences[k] = 0.78
                if llm_map.get("price_mode") in ("unit_price", "line_total") and not chosen["unit_price"]:
                    mapping["price_mode"] = llm_map["price_mode"]
        except Exception as exc:
            logger.warning(f"Optional LLM column mapping skipped: {exc}")

    if not mapping["product_id"] and mapping["product_name"]:
        ambiguities.append(
            f"No SKU column found — Yukti will match existing products by name from '{mapping['product_name']}' and auto-generate clean SKU codes for new items."
        )

    return mapping, confidences, ambiguities


def _slug_sku(name: str, existing_ids: set[str]) -> str:
    tokens = re.findall(r"[A-Za-z0-9]+", name.upper())
    if not tokens:
        base = "SKU-ITEM"
    elif len(tokens) == 1:
        base = f"SKU-{tokens[0][:10]}"
    else:
        base = "SKU-" + "-".join(t[:6] for t in tokens[:3])
    candidate = base[:24]
    counter = 2
    while candidate in existing_ids:
        candidate = f"{base[:20]}-{counter}"
        counter += 1
    existing_ids.add(candidate)
    return candidate


def _prepare_rows(
    df: pd.DataFrame,
    mapping: dict[str, Any],
    existing_products: list[Product],
) -> dict[str, Any]:
    by_id = {p.product_id.upper(): p for p in existing_products}
    by_name = {p.product_name.strip().lower(): p for p in existing_products if p.product_name}
    reserved_ids = {p.product_id.upper() for p in existing_products}
    generated_name_to_sku: dict[str, str] = {}

    pid_col = mapping.get("product_id")
    pname_col = mapping.get("product_name")
    qty_col = mapping.get("quantity")
    price_col = mapping.get("price_value")
    price_mode = mapping.get("price_mode") or "unit_price"
    time_col = mapping.get("order_time")
    dayfirst = bool(mapping.get("date_dayfirst", True))
    inv_id_col = mapping.get("invoice_id")
    cname_col = mapping.get("customer_name")
    cphone_col = mapping.get("customer_phone")
    cemail_col = mapping.get("customer_email")
    cost_col = mapping.get("unit_cost")
    chan_col = mapping.get("channel")
    promo_col = mapping.get("is_promotion")
    stock_col = mapping.get("inventory_level")

    valid_cols = set(df.columns)

    def _cell(row: pd.Series, col: Optional[str]) -> Any:
        if not col or col not in valid_cols:
            return None
        v = row[col]
        return None if _is_empty_cell(v) else v

    # Carry-forward state for Tally/ERP multi-line invoices
    last_invoice_id: Optional[str] = None
    last_order_time: Optional[datetime] = None
    last_customer_name: Optional[str] = None
    last_customer_phone: Optional[str] = None
    last_customer_email: Optional[str] = None
    last_channel: Optional[str] = None

    cleaned_rows: list[dict[str, Any]] = []
    quarantined: list[dict[str, Any]] = []
    skipped_summary_rows = 0
    new_products: dict[str, dict[str, Any]] = {}

    for _, row in df.iterrows():
        src_row = int(row["_source_row"])
        non_empty_vals = [str(row[c]).strip() for c in df.columns if c != "_source_row" and not _is_empty_cell(row[c])]
        if not non_empty_vals:
            continue

        # Detect repeated mid-file header rows
        header_matches = sum(
            1 for c in df.columns if c != "_source_row" and not _is_empty_cell(row[c]) and str(row[c]).strip().lower() == c.strip().lower()
        )
        if header_matches >= 2:
            continue

        # Detect summary / total / subtotal rows
        if any(_SUMMARY_ROW_RE.match(val) for val in non_empty_vals[:4]):
            skipped_summary_rows += 1
            continue

        raw_pid = _cell(row, pid_col)
        raw_pname = _cell(row, pname_col)
        raw_qty = _cell(row, qty_col)
        raw_price = _cell(row, price_col)

        # If product, qty, and price are all empty, skip filler/narration row
        if raw_pid is None and raw_pname is None and raw_qty is None and raw_price is None:
            continue

        if raw_pid is None and raw_pname is None:
            quarantined.append({
                "row_number": src_row,
                "reason": "Missing product SKU or product name",
                "raw_preview": " · ".join(non_empty_vals[:4])[:140],
            })
            continue

        qty_num = clean_numeric(raw_qty, allow_unit_suffix=True) if qty_col else 1.0
        if qty_num is None or qty_num <= 0:
            quarantined.append({
                "row_number": src_row,
                "reason": f"Invalid quantity '{raw_qty}' (must be a positive number)",
                "raw_preview": " · ".join(non_empty_vals[:4])[:140],
            })
            continue
        quantity = max(1, int(round(qty_num)))

        price_num = clean_numeric(raw_price, allow_unit_suffix=False)
        if price_num is None or price_num < 0:
            quarantined.append({
                "row_number": src_row,
                "reason": f"Invalid price/amount '{raw_price}'",
                "raw_preview": " · ".join(non_empty_vals[:4])[:140],
            })
            continue

        unit_price = round(price_num / quantity, 2) if price_mode == "line_total" else round(price_num, 2)
        line_revenue = round(unit_price * quantity, 2)

        # Resolve product_id & product_name
        pid_str = str(raw_pid).strip() if raw_pid is not None else ""
        pname_str = str(raw_pname).strip() if raw_pname is not None else ""

        matched_prod: Optional[Product] = None
        if pid_str and pid_str.upper() in by_id:
            matched_prod = by_id[pid_str.upper()]
        elif pname_str and pname_str.lower() in by_name:
            matched_prod = by_name[pname_str.lower()]

        if matched_prod:
            final_pid = matched_prod.product_id
            final_pname = matched_prod.product_name
            is_new_product = False
        else:
            is_new_product = True
            if pid_str:
                final_pid = pid_str
                reserved_ids.add(final_pid.upper())
            else:
                key = pname_str.lower()
                if key not in generated_name_to_sku:
                    generated_name_to_sku[key] = _slug_sku(pname_str, reserved_ids)
                final_pid = generated_name_to_sku[key]
            final_pname = pname_str or final_pid

        # Parse optional fields + Tally carry-forward
        raw_inv = _cell(row, inv_id_col)
        if raw_inv is not None:
            last_invoice_id = str(raw_inv).strip()
        invoice_id = str(raw_inv).strip() if raw_inv is not None else last_invoice_id

        raw_time = _cell(row, time_col)
        parsed_dt: Optional[datetime] = None
        if raw_time is not None:
            parsed_dt = parse_flexible_date(raw_time, dayfirst=dayfirst)
            if parsed_dt is None:
                quarantined.append({
                    "row_number": src_row,
                    "reason": f"Unrecognized date format '{raw_time}'",
                    "raw_preview": " · ".join(non_empty_vals[:4])[:140],
                })
                continue
            last_order_time = parsed_dt
        order_dt = parsed_dt or last_order_time or datetime.utcnow().replace(microsecond=0)

        raw_cname = _cell(row, cname_col)
        if raw_cname is not None:
            last_customer_name = str(raw_cname).strip()
        customer_name = str(raw_cname).strip() if raw_cname is not None else last_customer_name

        raw_cphone = _cell(row, cphone_col)
        if raw_cphone is not None:
            p_str = str(raw_cphone).strip()
            if p_str.endswith(".0"):
                p_str = p_str[:-2]
            try:
                p_norm = normalize_phone_number(p_str)
            except ValueError:
                p_norm = p_str
            last_customer_phone = p_norm
        customer_phone = last_customer_phone if raw_cphone is None else last_customer_phone

        raw_cemail = _cell(row, cemail_col)
        if raw_cemail is not None:
            last_customer_email = str(raw_cemail).strip()
        customer_email = str(raw_cemail).strip() if raw_cemail is not None else last_customer_email

        raw_chan = _cell(row, chan_col)
        if raw_chan is not None:
            last_channel = str(raw_chan).strip()
        channel = str(raw_chan).strip() if raw_chan is not None else last_channel

        raw_cost = _cell(row, cost_col)
        unit_cost_num = clean_numeric(raw_cost) if raw_cost is not None else None
        if unit_cost_num is not None and unit_cost_num < 0:
            unit_cost_num = None

        raw_stock = _cell(row, stock_col)
        stock_num = clean_numeric(raw_stock, allow_unit_suffix=True) if raw_stock is not None else None
        inventory_level = int(round(stock_num)) if (stock_num is not None and stock_num >= 0) else None

        is_promo = _parse_promo_flag(_cell(row, promo_col)) if promo_col else False

        if is_new_product and final_pid not in new_products:
            new_products[final_pid] = {
                "product_id": final_pid,
                "product_name": final_pname,
                "base_price": unit_price,
                "cost": unit_cost_num,
                "stock_on_hand": inventory_level if inventory_level is not None else 100,
            }

        if invoice_id:
            group_key = f"inv:{invoice_id}"
        elif (customer_phone or customer_email or customer_name) and (time_col is not None):
            group_key = f"cust:{(customer_phone or customer_email or customer_name or '').lower()}|{order_dt.isoformat()}"
        else:
            group_key = f"row:{src_row}"

        effective_cost = (
            round(unit_cost_num, 2)
            if unit_cost_num is not None
            else (round(float(matched_prod.cost), 2) if (matched_prod and matched_prod.cost is not None) else 0.0)
        )

        cleaned_rows.append({
            "row_number": src_row,
            "group_key": group_key,
            "invoice_id": invoice_id,
            "product_id": final_pid,
            "product_name": final_pname,
            "is_new_product": is_new_product,
            "quantity": quantity,
            "unit_price": unit_price,
            "line_revenue": line_revenue,
            "unit_cost": effective_cost,
            "has_explicit_cost": unit_cost_num is not None,
            "order_time": order_dt,
            "date": order_dt.strftime("%Y-%m-%d"),
            "customer_name": customer_name,
            "customer_phone": customer_phone,
            "customer_email": customer_email,
            "channel": channel,
            "is_promotion": is_promo,
            "inventory_level": inventory_level,
        })

    estimated_orders = len({r["group_key"] for r in cleaned_rows})
    estimated_revenue = round(sum(r["line_revenue"] for r in cleaned_rows), 2)
    estimated_units = sum(r["quantity"] for r in cleaned_rows)

    return {
        "cleaned_rows": cleaned_rows,
        "quarantined": quarantined,
        "skipped_summary_rows": skipped_summary_rows,
        "new_products": list(new_products.values()),
        "estimated_orders": estimated_orders,
        "estimated_revenue": estimated_revenue,
        "estimated_units": estimated_units,
    }


def preview_smart_import(
    db: Session,
    ws_id: int,
    filename: str,
    contents: bytes,
    mapping_override: Optional[dict[str, Any]] = None,
    sheet_name: Optional[str] = None,
    hide_financials: bool = False,
) -> dict[str, Any]:
    raw_df, chosen_sheet, sheet_names, file_kind = _read_raw_grid(filename, contents, sheet_name=sheet_name)
    header_row_idx = _detect_header_row(raw_df)
    columns, table_df = _extract_table(raw_df, header_row_idx)
    signature = compute_header_signature(columns)

    saved_profile = (
        db.query(ImportProfile)
        .filter(ImportProfile.user_id == ws_id, ImportProfile.signature == signature)
        .first()
    )

    matched_saved_profile = False
    if mapping_override:
        mapping = dict(mapping_override)
        confidences = {k: 1.0 for k in mapping}
        ambiguities: list[str] = []
    elif saved_profile and isinstance(saved_profile.mapping, dict):
        matched_saved_profile = True
        mapping = dict(saved_profile.mapping)
        confidences = {k: 1.0 for k in mapping}
        ambiguities = []
    else:
        mapping, confidences, ambiguities = _propose_column_mapping(columns, table_df)

    existing_products = db.query(Product).filter(Product.user_id == ws_id).all()
    prepared = _prepare_rows(table_df, mapping, existing_products)

    sample_preview = []
    for r in prepared["cleaned_rows"][:8]:
        item = {
            "row_number": r["row_number"],
            "date": r["date"],
            "product_id": r["product_id"],
            "product_name": r["product_name"],
            "is_new_product": r["is_new_product"],
            "quantity": r["quantity"],
            "unit_price": r["unit_price"],
            "line_revenue": r["line_revenue"],
            "customer": r["customer_name"] or r["customer_phone"] or r["customer_email"] or "Walk-in",
            "channel": r["channel"] or "—",
        }
        if not hide_financials:
            item["unit_cost"] = r["unit_cost"]
        sample_preview.append(item)

    new_prods_out = [
        {k: v for k, v in np_item.items() if not (hide_financials and k == "cost")}
        for np_item in prepared["new_products"]
    ]

    dates = [r["date"] for r in prepared["cleaned_rows"]]
    date_range = {"start": min(dates), "end": max(dates)} if dates else None

    return {
        "filename": filename,
        "file_kind": file_kind,
        "sheet_name": chosen_sheet,
        "available_sheets": sheet_names,
        "header_row_number": header_row_idx + 1,
        "skipped_banner_rows": header_row_idx,
        "skipped_summary_rows": prepared["skipped_summary_rows"],
        "columns": columns,
        "signature": signature,
        "matched_saved_profile": matched_saved_profile,
        "proposed_mapping": mapping,
        "confidences": confidences,
        "ambiguities": ambiguities,
        "summary": {
            "valid_line_items": len(prepared["cleaned_rows"]),
            "quarantined_rows": len(prepared["quarantined"]),
            "estimated_orders": prepared["estimated_orders"],
            "estimated_units": prepared["estimated_units"],
            "estimated_revenue": prepared["estimated_revenue"],
            "new_products_count": len(new_prods_out),
            "date_range": date_range,
        },
        "new_products": new_prods_out[:25],
        "sample_rows": sample_preview,
        "quarantine_samples": prepared["quarantined"][:15],
    }


def commit_smart_import(
    db: Session,
    ws_id: int,
    filename: str,
    contents: bytes,
    mapping: dict[str, Any],
    sheet_name: Optional[str] = None,
    auto_create_products: bool = True,
    save_profile: bool = True,
) -> dict[str, Any]:
    raw_df, chosen_sheet, _, file_kind = _read_raw_grid(filename, contents, sheet_name=sheet_name)
    header_row_idx = _detect_header_row(raw_df)
    columns, table_df = _extract_table(raw_df, header_row_idx)
    signature = compute_header_signature(columns)

    existing_products = db.query(Product).filter(Product.user_id == ws_id).all()
    prepared = _prepare_rows(table_df, mapping, existing_products)

    if not prepared["cleaned_rows"]:
        raise ValueError(
            "No valid order rows found with the selected column mapping. Check Product, Quantity, and Price selections."
        )

    product_map = {p.product_id: p for p in existing_products}
    products_created = 0

    if auto_create_products:
        for np_spec in prepared["new_products"]:
            pid = np_spec["product_id"]
            if pid not in product_map:
                new_prod = Product(
                    user_id=ws_id,
                    product_id=pid,
                    product_name=np_spec["product_name"],
                    category="Imported",
                    base_price=round(float(np_spec["base_price"] or 0.0), 2),
                    cost=round(float(np_spec["cost"]), 2) if np_spec.get("cost") is not None else None,
                    stock_on_hand=int(np_spec.get("stock_on_hand") or 100),
                    lead_time_days=7,
                    service_level=0.95,
                )
                db.add(new_prod)
                product_map[pid] = new_prod
                products_created += 1
        if products_created:
            db.flush()

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in prepared["cleaned_rows"]:
        if r["product_id"] not in product_map:
            prepared["quarantined"].append({
                "row_number": r["row_number"],
                "reason": f"Product '{r['product_id']}' not in catalog and auto-create was disabled",
                "raw_preview": r["product_name"],
            })
            continue
        grouped[r["group_key"]].append(r)

    orders_created = 0
    line_items_created = 0
    total_imported_revenue = 0.0

    for _, items in grouped.items():
        first = items[0]
        order_id = str(uuid.uuid4())
        order_rev = 0.0
        order_cost = 0.0
        line_models: list[OrderLineItem] = []

        for r in items:
            prod = product_map[r["product_id"]]
            qty = int(r["quantity"])
            u_price = float(r["unit_price"])
            u_cost = float(r["unit_cost"]) if r["has_explicit_cost"] else float(prod.cost or 0.0)
            inv_lvl = r["inventory_level"]
            if inv_lvl is not None:
                prod.stock_on_hand = inv_lvl

            order_rev += qty * u_price
            order_cost += qty * u_cost
            line_models.append(
                OrderLineItem(
                    order_id=order_id,
                    user_id=ws_id,
                    product_id=prod.product_id,
                    quantity=qty,
                    unit_price=u_price,
                    unit_cost=u_cost,
                    inventory_level=inv_lvl,
                )
            )

        db.add(
            Order(
                user_id=ws_id,
                order_id=order_id,
                customer_name=first["customer_name"],
                customer_phone=first["customer_phone"],
                customer_email=first["customer_email"],
                order_time=first["order_time"],
                date=first["date"],
                channel=first["channel"],
                is_promotion=any(i["is_promotion"] for i in items),
                notes=f"Imported invoice {first['invoice_id']}" if first.get("invoice_id") else None,
                total_revenue=round(order_rev, 2),
                total_cost=round(order_cost, 2),
                total_profit=round(order_rev - order_cost, 2),
            )
        )
        db.add_all(line_models)
        orders_created += 1
        line_items_created += len(line_models)
        total_imported_revenue += order_rev

    if save_profile and signature:
        prof = (
            db.query(ImportProfile)
            .filter(ImportProfile.user_id == ws_id, ImportProfile.signature == signature)
            .first()
        )
        if prof:
            prof.mapping = mapping
            prof.source_hint = file_kind
            prof.updated_at = datetime.utcnow()
        else:
            db.add(
                ImportProfile(
                    user_id=ws_id,
                    signature=signature,
                    source_hint=file_kind,
                    mapping=mapping,
                )
            )

    db.commit()

    from core.notifications import evaluate_inventory_notifications

    evaluate_inventory_notifications(ws_id, db)

    return {
        "orders_created": orders_created,
        "line_items_created": line_items_created,
        "products_created": products_created,
        "imported_revenue": round(total_imported_revenue, 2),
        "quarantined_rows": len(prepared["quarantined"]),
        "quarantine_samples": prepared["quarantined"][:15],
        "profile_saved": bool(save_profile and signature),
        "sheet_name": chosen_sheet,
    }
