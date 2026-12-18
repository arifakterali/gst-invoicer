from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP


EWAY_BILL_CAP = Decimal("50000.00")

def round_money(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def calculate_line_item(item, qty, rate, vehicle_no=None):
    qty_d = Decimal(str(qty))
    rate_d = Decimal(str(rate))
    gst_d = Decimal(str(item["gst_rate"]))

    if qty_d <= 0 or rate_d <= 0:
        raise ValueError("Invalid Quanity and/or Rate Values!")
 
    line_amount = round_money(qty_d * rate_d)
    half_rate = gst_d / Decimal("2")
    cgst = round_money(line_amount * half_rate / Decimal(100))
    sgst = round_money(line_amount * half_rate / Decimal(100))
    line_total = round_money(line_amount + cgst + sgst)

    return {
        "item_id": item["item_id"],
        "item_desc": item["item_desc"],
        "hsn_sac": item["hsn_sac"],
        "unit": item["unit"],
        "vehicle_no": vehicle_no, 
        "qty": qty_d,
        "rate": round_money(rate_d),
        "line_amount": line_amount,
        "cgst_rate": half_rate,
        "cgst_amount": cgst,
        "sgst_rate": half_rate,
        "sgst_amount": sgst,
        "line_total": line_total,
    }

def build_invoice(seller, customer, line_input, invoice_date=None, invoice_no=None):
    if not line_input:
        raise ValueError("Invoice must have at least one item.")

    invoice_date = invoice_date or datetime.now().date()
    if invoice_no is None:
        invoice_no = seller["last_invoice_no"] + 1

    lines = [
        calculate_line_item(
            entry["item"],
            entry["qty"],
            entry["rate"],
            entry.get("vehicle_no"),
        )
        for entry in line_input
    ]

    subtotal = round_money(sum((l["line_amount"] for l in lines), Decimal("0.00")))
    cgst_amount = round_money(sum((l["cgst_amount"] for l in lines), Decimal("0.00")))
    sgst_amount = round_money(sum((l["sgst_amount"] for l in lines), Decimal("0.00")))    
    raw_total = round_money(subtotal + cgst_amount + sgst_amount)
    grand_total = raw_total.quantize(Decimal("1E1"), rounding=ROUND_HALF_UP).quantize(Decimal("0.01"))
    round_off = grand_total - raw_total
    eway_bill_required = grand_total > EWAY_BILL_CAP

    return {
        "seller": seller,
        "customer": customer,
        "invoice_no": invoice_no,
        "invoice_date": invoice_date,
        "lines": lines,
        "subtotal": subtotal,
        "cgst_amount": cgst_amount,
        "sgst_amount": sgst_amount, 
        "round_off": round_off,
        "grand_total": grand_total,
        "eway_bill_required": eway_bill_required,
    }

def hydrate_invoice(raw: dict) -> dict:
    grand_total = Decimal(raw["grand_total"])
    return {
        "seller": raw["seller"],
        "customer": raw["customer"],
        "invoice_no": raw["invoice_no"],
        "invoice_date": datetime.strptime(raw["invoice_date"], "%Y-%m-%d").date(),
        "lines": raw["lines"],
        "subtotal": Decimal(raw["subtotal"]),
        "cgst_amount": Decimal(raw["cgst_amount"]), 
        "sgst_amount": Decimal(raw["sgst_amount"]), 
        "round_off": Decimal(raw["round_off"]),
        "grand_total": grand_total,
        "eway_bill_required": grand_total > EWAY_BILL_CAP,
    }
