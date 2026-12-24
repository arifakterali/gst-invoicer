# GST Invoicer

A local CLI GST billing and A4 PDF invoice generator built with Python, SQLite, and WeasyPrint.

## Features
- **Interactive CLI** (`questionary` + `prompt_toolkit`) with arrow-key selection and `↑`/`↓` date stepping
- **Intra-state GST math** (`Decimal` precision) with 50/50 CGST & SGST split, nearest-10 rounding, and ₹50,000 E-Way Bill threshold flag
- **Batch rate caching** across multiple invoices for the same seller and customer
- **Edit saved invoices** (`update_invoice`) without altering `last_invoice_no`
- **Batch & Draft PDF export** via WeasyPrint (`invoice.css`), rendering one A4 invoice per page

## Project Structure
- `main.py` — Interactive menu and CLI flows
- `billing.py` — GST line-item calculation, invoice totals, and hydration
- `db.py` — SQLite schema (`init_db`), master data loader, save/update/range queries
- `pdf_generator.py` — HTML rendering, Indian currency formatting, and WeasyPrint PDF export
- `invoice.css` — A4 print stylesheet
- `test_invoicer.py` — Unit and in-memory SQLite/PDF integration tests

## Setup
```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Usage
```bash
python main.py
```

1. On first run, `db.init_db` creates `gst_billing.db` with `sellers`, `customers`, `items`, `invoices`, and `invoice_items` tables.
2. Add your master records (`sellers`, `customers`, `items`) to `gst_billing.db`, then use the menu to create/edit invoices, inspect DB info, generate draft PDFs, or export a range of saved invoices to `output/`.

## Testing
```bash
python -m unittest test_invoicer.py -v
```
Tests run against an in-memory SQLite database (`:memory:`) and a temporary directory, leaving `gst_billing.db` untouched.

PS: A very customized project for a particular type of business owner. 
