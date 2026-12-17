"""Input validation for transactions entered through the app."""
import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import config


@dataclass
class ValidationResult:
    data: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def make_dedupe_key(invoice_no, stock_code, quantity, unit_price, invoice_date, customer_id) -> str:
    """Stable md5 over the business key. Used by the UNIQUE constraint to stop duplicates."""
    d = invoice_date if isinstance(invoice_date, str) else invoice_date.strftime("%Y-%m-%d %H:%M:%S")
    cid = "" if customer_id is None or customer_id != customer_id else str(int(customer_id))
    raw = f"{str(invoice_no).strip()}|{str(stock_code).strip().upper()}|{int(quantity)}|{float(unit_price):.4f}|{d}|{cid}"
    return hashlib.md5(raw.encode()).hexdigest()


def _to_int(value, name, errors):
    try:
        f = float(str(value).strip())
    except (TypeError, ValueError):
        errors.append(f"{name} must be a whole number.")
        return None
    if f != int(f):
        errors.append(f"{name} must be a whole number.")
        return None
    return int(f)


def validate_transaction(raw: dict, now: datetime | None = None) -> ValidationResult:
    errors: list[str] = []
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)

    invoice_no = str(raw.get("invoice_no") or "").strip().upper()
    if not invoice_no:
        errors.append("Invoice / Order ID is required.")
    elif len(invoice_no) > 20:
        errors.append("Invoice / Order ID must be at most 20 characters.")

    stock_code = str(raw.get("stock_code") or "").strip().upper()
    if not stock_code:
        errors.append("Product ID (StockCode) is required.")
    elif len(stock_code) > 30:
        errors.append("Product ID must be at most 30 characters.")

    description = " ".join(str(raw.get("description") or "").split()).upper()
    if len(description) < 2:
        errors.append("Product Name is required (at least 2 characters).")

    status = str(raw.get("order_status") or "Completed").strip().title()
    if status not in config.STATUSES:
        errors.append(f"Order Status must be one of: {', '.join(config.STATUSES)}.")

    quantity = _to_int(raw.get("quantity"), "Quantity", errors)
    if quantity is not None:
        if quantity == 0:
            errors.append("Quantity cannot be zero.")
        elif status == "Completed" and quantity < 0:
            errors.append("A Completed order needs a positive quantity.")
        elif abs(quantity) > 100_000:
            errors.append("Quantity looks unrealistic (max 100,000).")

    price = None
    try:
        price = float(str(raw.get("unit_price")).strip())
        if not price > 0:
            errors.append("Unit Price must be greater than 0.")
        elif price > 100_000:
            errors.append("Unit Price looks unrealistic (max 100,000).")
    except (TypeError, ValueError):
        errors.append("Unit Price must be a number.")

    invoice_date = raw.get("invoice_date")
    if not isinstance(invoice_date, datetime):
        errors.append("Invoice Date is required.")
        invoice_date = None
    elif invoice_date > now + timedelta(days=1):
        errors.append("Invoice Date cannot be in the future.")

    customer_id = None
    cid_raw = raw.get("customer_id")
    if cid_raw not in (None, "") and str(cid_raw).strip() != "":
        customer_id = _to_int(cid_raw, "Customer ID", errors)
        if customer_id is not None and not (0 < customer_id <= 99_999_999):
            errors.append("Customer ID must be a positive whole number.")

    country = " ".join(str(raw.get("country") or "").split()).title()
    if not country:
        errors.append("Country is required.")
    elif len(country) > 60:
        errors.append("Country name is too long.")

    discount = raw.get("discount_pct")
    if discount in (None, ""):
        discount = 0.0
    else:
        try:
            discount = float(discount)
            if not 0 <= discount <= 100:
                errors.append("Discount must be between 0 and 100 %.")
        except (TypeError, ValueError):
            errors.append("Discount must be a number.")

    if invoice_no.startswith("C") and status == "Completed" and not any("Order Status" in e for e in errors):
        errors.append("Invoice IDs starting with 'C' are cancellations: set Order Status to Cancelled or Returned.")

    if errors:
        return ValidationResult(errors=errors)

    invoice_date = invoice_date.replace(microsecond=0)
    data = dict(
        invoice_no=invoice_no, stock_code=stock_code, description=description,
        quantity=quantity, unit_price=round(price, 4), invoice_date=invoice_date,
        customer_id=customer_id, country=country, order_status=status,
        discount_pct=round(discount, 2),
    )
    data["dedupe_key"] = make_dedupe_key(invoice_no, stock_code, quantity, price, invoice_date, customer_id)
    return ValidationResult(data=data)
