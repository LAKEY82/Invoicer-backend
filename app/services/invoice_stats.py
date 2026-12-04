"""
Income statistics for the dashboard, computed from a user's invoices.

Rules:
- Amounts in different currencies are never added together: every
  figure is for ONE currency (the dashboard picks which).
- An invoice is dated by its invoice_date when that can be read,
  otherwise by the day it was uploaded (created_at).
- Invoices with no total are counted, but add nothing to income.
"""

from collections import defaultdict
from datetime import date, datetime, timezone

from bson import ObjectId

from app.database.mongodb import get_invoices_collection


NO_CURRENCY = ""  # label used for invoices whose currency is unknown

TOP_SUPPLIERS = 8

# Accepted invoice_date formats, tried in order (ISO first: the AI is
# asked for YYYY-MM-DD). Day-first before month-first for ambiguous dates.
DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d.%m.%Y",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%d-%m-%Y",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d, %Y",
    "%B %d, %Y",
)


def _parse_invoice_date(value) -> date | None:
    if not value or not isinstance(value, str):
        return None

    text = value.strip()

    for fmt in DATE_FORMATS:
        try:
            parsed = datetime.strptime(text, fmt).date()
        except ValueError:
            continue

        # Ignore obviously wrong years (AI misreads)
        if 1990 <= parsed.year <= date.today().year + 1:
            return parsed

    return None


def _invoice_day(document: dict) -> tuple[date, bool]:
    """(day, True if from invoice_date / False if from upload time)."""

    data = document.get("invoice_data") or {}
    parsed = _parse_invoice_date((data.get("invoice") or {}).get("invoice_date"))

    if parsed:
        return parsed, True

    created = document.get("created_at") or datetime.now(timezone.utc)
    return created.date(), False


def _currency(document: dict) -> str:
    data = document.get("invoice_data") or {}
    code = ((data.get("invoice") or {}).get("currency") or "").strip().upper()
    return code or NO_CURRENCY


def _total(document: dict) -> float | None:
    data = document.get("invoice_data") or {}
    value = (data.get("totals") or {}).get("total")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)

    return None


def _supplier(document: dict) -> str:
    data = document.get("invoice_data") or {}
    name = ((data.get("supplier") or {}).get("name") or "").strip()
    return name or "Unknown supplier"


def _month_key(day: date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def _months_between(first: date, last: date) -> list[str]:
    months = []
    year, month = first.year, first.month

    while (year, month) <= (last.year, last.month):
        months.append(f"{year:04d}-{month:02d}")
        month += 1
        if month > 12:
            year, month = year + 1, 1

    return months


def _bucket():
    return {"total": 0.0, "count": 0}


def _rows(buckets: dict, key_name: str, keys=None) -> list[dict]:
    keys = keys if keys is not None else sorted(buckets)
    return [
        {
            key_name: key,
            "total": round(buckets[key]["total"], 2) if key in buckets else 0.0,
            "count": buckets[key]["count"] if key in buckets else 0,
        }
        for key in keys
    ]


def compute_stats(
    user_id: ObjectId,
    currency: str | None = None,
    start: date | None = None,
    end: date | None = None,
) -> dict:
    documents = list(
        get_invoices_collection().find(
            {"user_id": user_id},
            {
                "invoice_data.invoice.invoice_date": 1,
                "invoice_data.invoice.currency": 1,
                "invoice_data.totals.total": 1,
                "invoice_data.supplier.name": 1,
                "created_at": 1,
            },
        )
    )

    # ---- currencies available (all time), most-used first
    by_currency: dict[str, dict] = defaultdict(_bucket)

    for document in documents:
        bucket = by_currency[_currency(document)]
        bucket["count"] += 1
        bucket["total"] += _total(document) or 0.0

    currencies = sorted(
        by_currency.items(),
        key=lambda item: (-item[1]["count"], item[0]),
    )

    if currency is None:
        selected = currencies[0][0] if currencies else NO_CURRENCY
    else:
        selected = currency.strip().upper()

    # ---- the slice: one currency, within the date range
    today = date.today()
    this_month = _month_key(today)
    previous_month = _month_key(
        date(today.year - 1, 12, 1) if today.month == 1
        else date(today.year, today.month - 1, 1)
    )

    monthly: dict[str, dict] = defaultdict(_bucket)
    daily: dict[str, dict] = defaultdict(_bucket)
    yearly: dict[str, dict] = defaultdict(_bucket)
    suppliers: dict[str, dict] = defaultdict(_bucket)
    calendar_months: dict[str, dict] = defaultdict(_bucket)  # ignores range
    # Last month up to the same day-of-month as today, for a fair
    # "this month so far vs last month so far" comparison.
    previous_to_date = _bucket()

    total = 0.0
    count = 0
    missing_total = 0
    dated_by_upload = 0
    first_day: date | None = None
    last_day: date | None = None

    for document in documents:
        if _currency(document) != selected:
            continue

        day, from_invoice = _invoice_day(document)
        amount = _total(document)

        # "This month vs last month" always uses calendar months.
        month = _month_key(day)
        if month in (this_month, previous_month):
            calendar_months[month]["count"] += 1
            calendar_months[month]["total"] += amount or 0.0

            if month == previous_month and day.day <= today.day:
                previous_to_date["count"] += 1
                previous_to_date["total"] += amount or 0.0

        if (start and day < start) or (end and day > end):
            continue

        count += 1
        if not from_invoice:
            dated_by_upload += 1
        if amount is None:
            missing_total += 1
            amount = 0.0

        total += amount
        first_day = day if first_day is None else min(first_day, day)
        last_day = day if last_day is None else max(last_day, day)

        for buckets, key in (
            (monthly, month),
            (daily, day.isoformat()),
            (yearly, str(day.year)),
            (suppliers, _supplier(document)),
        ):
            buckets[key]["total"] += amount
            buckets[key]["count"] += 1

    # ---- monthly series without gaps (empty months show as 0)
    month_keys = None
    range_first = start or first_day
    range_last = end or last_day

    if range_first and range_last and range_first <= range_last:
        month_keys = _months_between(range_first, range_last)
        if len(month_keys) > 240:  # very wide custom ranges: no zero-fill
            month_keys = None

    # ---- top suppliers, the rest folded into "Other"
    ranked = sorted(suppliers.items(), key=lambda item: -item[1]["total"])
    top = [
        {"name": name, "total": round(b["total"], 2), "count": b["count"]}
        for name, b in ranked[:TOP_SUPPLIERS]
    ]
    rest = ranked[TOP_SUPPLIERS:]
    if rest:
        top.append(
            {
                "name": f"Other ({len(rest)} suppliers)",
                "total": round(sum(b["total"] for _, b in rest), 2),
                "count": sum(b["count"] for _, b in rest),
                "is_other": True,
            }
        )

    return {
        "currency": selected,
        "currencies": [
            {"code": code, "count": b["count"], "total": round(b["total"], 2)}
            for code, b in currencies
        ],
        "start": start.isoformat() if start else None,
        "end": end.isoformat() if end else None,
        "summary": {
            "total": round(total, 2),
            "count": count,
            "average": round(total / (count - missing_total), 2)
            if count - missing_total > 0 else None,
            "missing_total": missing_total,
            "dated_by_upload": dated_by_upload,
            "first_date": first_day.isoformat() if first_day else None,
            "last_date": last_day.isoformat() if last_day else None,
        },
        "this_month": {
            "month": this_month,
            "total": round(calendar_months[this_month]["total"], 2),
            "count": calendar_months[this_month]["count"],
        },
        "previous_month": {
            "month": previous_month,
            "total": round(calendar_months[previous_month]["total"], 2),
            "count": calendar_months[previous_month]["count"],
            # Same days of last month as have passed this month (1..today)
            "to_date_total": round(previous_to_date["total"], 2),
            "to_date_count": previous_to_date["count"],
            "to_date_day": today.day,
        },
        "monthly": _rows(monthly, "month", month_keys),
        "daily": _rows(daily, "date"),
        "yearly": _rows(yearly, "year"),
        "top_suppliers": top,
    }
