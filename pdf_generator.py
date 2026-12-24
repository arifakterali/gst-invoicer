import html
from pathlib import Path
from weasyprint import HTML, CSS

CSS_PATH = Path(__file__).resolve().parent / "invoice.css"
_ONES = ("", "One", "Two", "Three","Four", "Five", "Six", "Seven", "Eight", "Nine",
             "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
        "Seventeen", "Eighteen", "Nineteen",
    )
_TENS = ("", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy",
    "Eighty", "Ninety")

def esc(val)-> str:
    return html.escape("" if val is None else str(val))

def _two_digits(n:int) -> str:
    return _ONES[n] if n < 20 else f"{_TENS[n // 10]} {_ONES[n % 10]}".strip()

def _indian_words(n:int) -> str:
    if n == 0:
        return "Zero"
    parts = []
    for div, label in ((10000000, "Crore"), (100000, "Lakh"), (1000, "Thousand"), (100, "Hundred")):
        q, n = divmod(n, div)
        if q: 
            parts.append(f"{_indian_words(q) if q >= 100 else _two_digits(q)} {label}")
    if n:
        parts.append(_two_digits(n))
    return " ".join(parts)

def amount_in_words(amount):
    rupees = int(amount)
    paise = round((float(amount) - rupees) * 100)
    words = f"Rupees {_indian_words(rupees)}"
    if paise:
        words += f" and Paise {_two_digits(paise)}"
    return f"{words} Only"    

def format_inr(val) -> str:
    s = f"{float(val):.2f}"
    whole, dec = s.split(".")
    neg = whole.startswith("-")
    if neg:
        whole = whole[1:]
    if len(whole) > 3:
        last3 = whole[-3:]
        rest = whole[:-3]
        groups = []
        while rest: 
            groups.append(rest[-2:])
            rest = rest[:-2]
        whole = ",".join(reversed(groups)) + "," + last3
    return f"{'-' if neg else ''}{whole}.{dec}"

def render_invoice_body(invoice) -> str:
    seller = invoice["seller"]
    customer = invoice["customer"]
    invoice_date = invoice["invoice_date"].strftime("%d-%m-%Y")

    rows = []
    for idx, line in enumerate(invoice["lines"], start=1):
        rows.append(
            f"<tr>"
            f"<td class='center'>{idx}</td>"
            f"<td class='center'>{esc(line['vehicle_no'] or '-')}</td>"
            f"<td class='center'>{esc(line['item_desc'])}</td>"
            f"<td class='center'>{esc(line['hsn_sac'])}</td>"
            f"<td class='num'>₹{format_inr(line['rate'])}</td>"
            f"<td class='num'>{float(line['qty']):.3f} {esc(line['unit'])}</td>"
            f"<td class='num'>₹{format_inr(line['line_amount'])}</td>"
            f"</tr>"
        )
    for _ in range(max(0, 10 - len(rows))):
        rows.append("<tr>" + "<td>&nbsp;</td>" * 7 + "</tr>")

    return f"""
    <div class="invoice-page">
        <div class="title-banner">TAX INVOICE</div>

        <div class="header-row">
	        <div class="seller-col">
                <div class="seller-name">{esc(seller["legal_name"])}</div>
                <table class="kv-table">
                    <tr>
                        <td class="kv-label">Address:</td><td>{esc(seller["address"])}</td>
                    </tr>
                    <tr>
                        <td class="kv-label">GSTIN:</td><td>{esc(seller["gstin"])}</td>
                    </tr>
                    <tr>
                        <td class="kv-label">Contact:</td><td>{esc(seller["contact"] or "-")}</td>
                    </tr>
                    <tr>
                        <td class="kv-label">E-Mail:</td><td>{esc(seller["email"] or "-")}</td>
                    </tr>
                </table>
            </div>
            <div class="meta-col">
                <table class="kv-table">
                    <tr>
                        <td class="kv-label">Invoice Date:</td><td>{invoice_date}</td>
                    </tr>
                    <tr>
                        <td class="kv-label">Invoice No:</td><td>{invoice["invoice_no"]}</td>
                    </tr>
                </table>
            </div>
        </div>
        
        <div class="party-bar">
            <div class="left">BILLED TO: </div>
        </div>
        <div class="party-grid">
            <div class="party-col">
                <table class="kv-table">
  	                <tr>
                        <td class="kv-label">Name:</td><td><strong>{esc(customer["name"])}</strong></td>
                    </tr>
                    <tr>
                        <td class="kv-label">Address:</td><td>{esc(customer["address"])}</td>
                    </tr>
                    <tr>
                        <td class="kv-label">State:</td><td>{esc(customer["state"])}</td>
                    </tr>
                    <tr>
                        <td class="kv-label">GSTIN:</td><td>{esc(customer["gstin"])}</td>
                    </tr>
                </table>
            </div>
        </div>

        <table class="items-table">
            <thead>
                <tr>
                    <th>S/No</th><th>Vehicle No</th><th>Description</th><th>HSN/SAC</th><th>Rate</th><th>Qty</th><th>Amount</th>
                </tr>
            </thead>
            <tbody>
                {"".join(rows)}
            </tbody>
            <tfoot>
                <tr class="sub-row">
                    <td colspan="4" rowspan="5" class="words-cell">
                        <strong style="color:#688c32;">Amount in Words:</strong>
                        {esc(amount_in_words(invoice["grand_total"]))}
                    </td>
                    <td colspan="2">SUB TOTAL</td>
                    <td class="num">₹{format_inr(invoice["subtotal"])}</td>
                </tr>
                <tr>
                    <td colspan="2">CGST</td>
                    <td class="num">₹{format_inr(invoice["cgst_amount"])}</td>
                </tr>
                <tr>
                    <td colspan="2">SGST</td>
                    <td class="num">₹{format_inr(invoice["sgst_amount"])}</td>
                </tr>
                <tr>
                    <td colspan="2">ROUND OFF</td>
                    <td class="num">₹{format_inr(invoice["round_off"])}</td>
                </tr>
                <tr class="total-final">
                    <td colspan="2">GRAND TOTAL</td>
                    <td class="num">₹{format_inr(invoice["grand_total"])}</td>
                </tr>
            </tfoot>
        </table>

        <div class="bottom-grid">
            <div class="decl-col">
                <strong>Declaration:</strong><br>
                We declare that this invoice shows the actual price of the goods described and that all particulars are true and correct.
            </div>
            <div class="bank-col">
                <strong>Bank Details:</strong><br>
                Beneficiary: {esc(seller["bank_beneficiary"])}<br>
                Bank Name: {esc(seller["bank_name"])}<br>
                A/c No: {esc(seller["account_no"])}<br>
                IFSC: {esc(seller["ifsc_no"])}
            </div>
            <div class="sig-col">
                <div><strong>For {esc(seller["legal_name"])}</strong></div>
                <div class="sig-label">Authorised Signatory</div>
            </div>
        </div> 
    </div>
    """

def render_batch_invoices(invoices: list) -> str:
    bodies = "\n".join(render_invoice_body(inv) for inv in invoices)
    return f"""
    <!DOCTYPE HTML>
    <html>
    <head>
        <meta charset="utf-8">

    </head>
    <body>
        {bodies}
    </body>
    </html>
    """

def generate_invoice_pdf(invoices, output_path) -> Path:
    if isinstance(invoices, dict):
        invoices = [invoices]
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    HTML(string=render_batch_invoices(invoices)).write_pdf(
        str(out),
        stylesheets = [CSS(filename=str(CSS_PATH))],
        )
    return out
