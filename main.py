from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from prompt_toolkit import prompt
from prompt_toolkit.key_binding import KeyBindings
import questionary

import billing
import db
import pdf_generator


def choose_from_dict(label: str, mapping: dict) -> dict | None:
   choice = questionary.select(
       f"Select {label}:", 
       choices = list(mapping.keys()),
   ).ask()
   return mapping[choice] if choice is not None else None

def prompt_int(prompt:str) -> int:
    while True:
        raw = input(prompt).strip()
        try:
            val = int(raw)
            if val > 0:
                return val
            print("Value must be greater than 0.")
        except ValueError:
            print("Please enter a valid number.")

def prompt_decimal(prompt: str) -> Decimal:
    while True: 
        raw = input(prompt).strip()
        try: 
            val = Decimal(raw)
            if val > 0: 
                return val
            print("Value must be greater than 0.")
        except InvalidOperation:
            print("Please enter a valid number.")

def prompt_date(last_date=None):
    kb = KeyBindings()

    def step_date(event, days:int):
        buf = event.app.current_buffer
        raw = buf.text.strip()
        try:
            base = datetime.strptime(raw, "%d-%m-%Y").date() if raw else (last_date or datetime.now().date())
        except ValueError:
            base = last_date or datetime.now().date()
        new_text = (base + timedelta(days=days)).strftime("%d-%m-%Y")
        buf.text = new_text
        buf.cursor_position = len(new_text)

    @kb.add("up")
    def _(event):
        step_date(event, 1)

    @kb.add("down")
    def _(event):
        step_date(event, -1)

    default_str = last_date.strftime("%d-%m-%Y") if last_date else ""
    while True:
        try:
            raw = prompt(
                "Invoice date: ",
                default=default_str,
                key_bindings=kb,
            ).strip()
        except (KeyboardInterrupt, EOFError):
            return None

        if not raw:
            return datetime.now().date()
        try:
            return datetime.strptime(raw, "%d-%m-%Y").date()
        except ValueError:
            print("Invalid date. Use DD-MM-YYYY")
            default_str = ""
        

def collect_line_inputs(items: dict, rate_cache: dict) -> list[dict]:
    choices = list(items.keys()) + ["-- Done (finish invoice) --"]
    line_inputs = []
    while True:
        name = questionary.select("Select item: ", choices=choices).ask()
        
        if name is None:
            return []
        if name == "-- Done (finish invoice) --":
            if line_inputs:
                return line_inputs
            print("Add at least one item.")
            continue
        vehicle_no = input("Vehicle No. (press Enter to skip): ").strip().upper() or None

        qty = prompt_decimal("Quantity: ")
        if name in rate_cache:
            rate = rate_cache[name]
            print(f"Using batch rate for {name}: {rate}")
        else:
            rate = prompt_decimal("Rate: ")
            rate_cache[name] = rate

        line_inputs.append({
            "item": items[name],
            "qty": qty,
            "rate": rate,
            "vehicle_no": vehicle_no,
        })

def prompt_and_build_invoice(seller, customer, items, rate_cache=None, default_date=None, invoice_no=None) -> dict | None:
    if rate_cache is None:
        rate_cache = {}
    invoice_date = prompt_date(default_date)
    if invoice_date is None:
        return None
    line_input = collect_line_inputs(items, rate_cache)
    if not line_input:
        return None
    
    invoice = billing.build_invoice(seller, customer, line_input, invoice_date=invoice_date, invoice_no=invoice_no,)
    print(f"""
        SUMMARY:
        invoice no: {invoice['invoice_no']}
        subtotal: {invoice['subtotal']} 
        grand total: {invoice['grand_total']}
        eway bill required?: {'Yes' if invoice['eway_bill_required'] else 'No'} 
        """)

    return invoice 

def create_invoices_flow(conn, sellers, customers, items):
        seller = choose_from_dict("seller", sellers)
        if seller is None:
            return
        customer = choose_from_dict("customer", customers)
        if customer is None:
            return
        
        rate_cache = {}
        last_date = None
        while True: 
            invoice = prompt_and_build_invoice(seller, customers, items, rate_cache=rate_cache, default_date=last_date,)
            if invoice is None:
                break
            last_date = invoice["invoice_date"]

            if questionary.confirm(
                f"Save invoice #{invoice['invoice_no']}?",
                default=True
            ).ask():
                invoice_id = db.save_invoice(conn, invoice)
                print(f"Saved invoice #{invoice['invoice_no']}")
            else:
                print("Invoice not saved.")

            if not questionary.confirm("Add another invoice?", default=True).ask():
                break 

def generate_pdf_flow(conn, sellers):
    seller = choose_from_dict("seller", sellers)
    if seller is None:
        return
    start = prompt_int("From Invoice No: ")
    end = prompt_int("To Invoice No: ")
    
    try:
        raw_invoices = db.load_invoices_range(conn, seller["code"], start, end)
    except ValueError as e:
        print(e)
        return
    
    if not raw_invoices:
        print("No invoices found in that range.")
        return
    invoices = [billing.hydrate_invoice(r) for r in raw_invoices]
    
    pdf_path = pdf_generator.generate_invoice_pdf(
        invoices,
        f"output/{seller["code"]}_invoices_{start}_to_{end}.pdf",
    )
    print("PDF saved at:", pdf_path)

def generate_draft_invoice_flow(sellers, customers, items):
    seller = choose_from_dict("seller", sellers)
    if seller is None:
        return
    customer = choose_from_dict("customer", customers)
    if customer is None:
        return
    invoice_no = prompt_int("Draft Invoice No: ")
    invoice_date = prompt_date()
    if invoice_date is None:
        return
    invoice = prompt_and_build_invoice(seller, customer, items, invoice_no=invoice_no,)
    if invoice is None:
        return
    
    pdf_path = pdf_generator.generate_invoice_pdf(
        invoice,
        f"output/DRAFT_{seller['code']}_invoice_{invoice_no}.pdf",
    )
    print("Draft PDF saved at:", pdf_path)

def view_db_flow(conn, sellers, customers, items):
    while True: 
        choice = questionary.select(
            "View Database Info:",
            choices = [
                "Seller info",
                "Customer info",
                "Items info",
                "Saved invoices",
                "Back",
            ],
        ).ask()
        if choice == "Seller info":
            seller = choose_from_dict("seller", sellers)
            if seller is None:
                    return
            for k, v in seller.items():
                print(f" {k}: {v}")
        elif choice == "Customer info":
            customer = choose_from_dict("customer", customers)
            if customer is None:
                    return
            for k, v in customer.items():
                print(f" {k}: {v}")
        elif choice == "Items info":
            item = choose_from_dict("item", items)
            if item is None:
                    return
            for k, v in item.items():
                print(f" {k}: {v}")
        elif choice == "Saved invoices":
            seller = choose_from_dict("seller", sellers)
            if seller is None:
                    return
            rows = conn.execute(
                """
                select i.invoice_no, i.invoice_date, c.name as customer_name, i.grand_total
                from invoices i join customers c on c.customer_id = i.customer_id
                where lower(i.seller_code) = ?
                order by i.invoice_no desc
                """, 
                (seller["code"].strip().lower(),),
            ).fetchall()
            if not rows:
                print("No saved invoices found.")
            for r in rows: 
                print(f"#{r['invoice_no']} | {r['invoice_date']} | {r['customer_name']} | {r['grand_total']}")
        elif choice in (None, "Back"):
            break

def update_invoice_flow(conn, sellers, customers, items):
    seller = choose_from_dict("seller", sellers)
    if seller is None:
        return
    invoice_no = prompt_int("Enter Invoice No to edit: ")
    raw_list = db.load_invoices_range(conn, seller["code"], invoice_no, invoice_no)
    if not raw_list: 
        print("Invoice not found.")
        return
    customer = choose_from_dict("customer", customers)
    if customer is None:
        return

    updated = prompt_and_build_invoice(seller, customer, items, invoice_no=invoice_no)
    if updated is None:
        return

    if questionary.confirm(
        f"Save changes to invoice #{invoice_no}?",
        default=True
    ).ask():
        db.update_invoice(conn, raw_list[0]["invoice_id"], updated)
        print(f"Updated invoice #{invoice_no}")
    else:
        print("Cancelled. No changes saved.")


if __name__ == "__main__":
    conn = db.get_connection()
    db.init_db(conn)
    try:
        while True:
            sellers, customers, items = db.load_master_data(conn)

            choice = questionary.select(
                "GST Invoicer Options: ",
                choices = [
                    "create & save invoices",
                    "edit an invoice",
                    "generate pdf",
                    "view database info",
                    "generate draft invoice",
                    "exit",
                ],
            ).ask()

            if choice == "create & save invoices":
                create_invoices_flow(conn, sellers, customers, items)
            elif choice == "edit an invoice":
                update_invoice_flow(conn, sellers, customers, items)
            elif choice == "generate pdf":
                generate_pdf_flow(conn, sellers)
            elif choice == "view database info":
                view_db_flow(conn, sellers, customers, items)
            elif choice == "generate draft invoice":
                generate_draft_invoice_flow(sellers, customers, items)
            elif choice in (None, "exit"):
                break
    finally:
        conn.close()
