import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "gst_billing.db"

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db(conn):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS sellers (
            seller_id INTEGER PRIMARY KEY AUTOINCREMENT,
		    code TEXT NOT NULL UNIQUE,
    		legal_name TEXT NOT NULL,
	    	address TEXT NOT NULL,
		    gstin TEXT NOT NULL,
	    	contact TEXT,
	    	email TEXT,
	    	bank_beneficiary TEXT NOT NULL,
            bank_name TEXT NOT NULL,
	    	account_no TEXT NOT NULL,
		    ifsc_no TEXT NOT NULL,
		    last_invoice_no INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS customers (
            customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
    		name TEXT NOT NULL UNIQUE,
	    	address TEXT NOT NULL,
	    	state TEXT NOT NULL DEFAULT 'West Bengal',
		    gstin TEXT NOT NULL,
		    pan_no TEXT,
		    email TEXT
        );

        CREATE TABLE IF NOT EXISTS items (
            item_id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_desc TEXT NOT NULL UNIQUE,
    		hsn_sac TEXT NOT NULL,
	    	unit TEXT NOT NULL,
		    gst_rate TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS invoices (
            invoice_id INTEGER PRIMARY KEY AUTOINCREMENT,
	    	seller_code TEXT NOT NULL,
            invoice_no INTEGER NOT NULL,
            invoice_date TEXT NOT NULL,
    		customer_id INTEGER NOT NULL,
            subtotal TEXT NOT NULL,
            cgst_amount TEXT NOT NULL,
            sgst_amount TEXT NOT NULL,
  		    round_off TEXT NOT NULL,
            grand_total TEXT NOT NULL,
  	        UNIQUE (seller_code, invoice_no),
            FOREIGN KEY (seller_code) REFERENCES sellers(code),
            FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
        );

        CREATE TABLE IF NOT EXISTS invoice_items (
            line_id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_id INTEGER NOT NULL,
            vehicle_no TEXT,
            item_id INTEGER NOT NULL,
      		qty TEXT NOT NULL,
            rate TEXT NOT NULL,
            line_amount TEXT NOT NULL,
            FOREIGN KEY (invoice_id) REFERENCES invoices(invoice_id),
            FOREIGN KEY (item_id) REFERENCES items(item_id)
        );
    """)

def load_master_data(conn):
    cursor = conn.cursor()
    try: 
        cursor.execute("select * from sellers")
        sellers = {row["code"].strip().lower(): dict(row) for row in cursor.fetchall()}
        cursor.execute("select * from customers")
        customers = {row["name"].strip().lower(): dict(row) for row in cursor.fetchall()}
        cursor.execute("select * from items")
        items = {row["item_desc"].strip().lower(): dict(row) for row in cursor.fetchall()} 

        return sellers, customers, items
    finally: 
        cursor.close()

def load_invoices_range(conn, seller_code:str, start:int, end:int) -> list[dict]:
    if start > end:
        raise ValueError("Starting invoice no. cannot be greater than ending invoice no.")
    
    sellers, customers, _ = load_master_data(conn)
    seller = sellers[seller_code.strip().lower()]
    customer_by_id = {c["customer_id"]: c for c in customers.values()}

    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT *
            FROM invoices
            WHERE LOWER(seller_code) = ? AND invoice_no BETWEEN ? AND ?
            ORDER BY invoice_no ASC
            """,
            (seller["code"].strip().lower(), start, end),
        )
        inv_rows = cur.fetchall()

        invoices = []
        for row in inv_rows:
            cur.execute(
                """
                SELECT ii.vehicle_no, ii.item_id, ii.qty, ii.rate, ii.line_amount, i.item_desc, i.hsn_sac, i.unit
                FROM invoice_items ii JOIN items i ON i.item_id = ii.item_id
                WHERE ii.invoice_id = ?
                ORDER BY ii.line_id ASC 
                """,
                (row["invoice_id"],),
            )
            inv = dict(row)
            inv["seller"] = seller
            inv["customer"] = customer_by_id[row["customer_id"]]
            inv["lines"] = [dict(r) for r in cur.fetchall()]
            invoices.append(inv)
        return invoices
    finally:
        cur.close()

def save_invoice(conn, invoice):
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO invoices (seller_code, invoice_no, invoice_date, customer_id, subtotal, cgst_amount, sgst_amount, round_off, grand_total)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                invoice["seller"]["code"],
                invoice["invoice_no"],
                invoice["invoice_date"].isoformat(),
                invoice["customer"]["customer_id"],
                str(invoice["subtotal"]),
                str(invoice["cgst_amount"]),
                str(invoice["sgst_amount"]),
                str(invoice["round_off"]),
                str(invoice["grand_total"]),
            ),
        )
        invoice_id = cur.lastrowid

        line_rows = [
            (
                invoice_id, 
                line["vehicle_no"],
                line["item_id"],
                str(line["qty"]),
                str(line["rate"]),
                str(line["line_amount"]),
            )
            for line in invoice["lines"]
        ]

        cur.executemany(
            """
            INSERT INTO invoice_items (invoice_id, vehicle_no, item_id, qty, rate, line_amount)
            VALUES (?, ?, ?, ?, ?, ?)
            """, 
            line_rows,
        )

        cur.execute(
            "UPDATE sellers SET last_invoice_no = ? WHERE seller_id = ?",
            (invoice["invoice_no"], invoice["seller"]["seller_id"]),
        )

        conn.commit()

        invoice["seller"]["last_invoice_no"] = invoice["invoice_no"]

        return invoice_id
    except Exception: 
        conn.rollback()
        raise
    finally:
        cur.close()

def update_invoice(conn, invoice_id, invoice):
    cur = conn.cursor()
    try:
        cur.execute(
            """
            update invoices
            set invoice_date = ?, customer_id = ?, subtotal = ?, cgst_amount = ?, sgst_amount = ?, round_off = ?, grand_total = ?
            where invoice_id = ?
            """,
            (
                invoice["invoice_date"].isoformat(),
                invoice["customer"]["customer_id"],
                str(invoice["subtotal"]),
                str(invoice["cgst_amount"]),
                str(invoice["sgst_amount"]),
                str(invoice["round_off"]),
                str(invoice["grand_total"]),
                invoice_id,
            ),
        )

        cur.execute(
            "delete from invoice_items where invoice_id = ?",
            (invoice_id,),
        )

        line_rows = [
            (
                invoice_id,
                line["vehicle_no"],
                line["item_id"],
                str(line["qty"]),
                str(line["rate"]),
                str(line["line_amount"]),
            )
            for line in invoice["lines"]
        ]
        cur.executemany(
            """
            insert into invoice_items (invoice_id, vehicle_no, item_id, qty, rate, line_amount)
            values (?, ?, ?, ?, ?, ?)
            """,
            line_rows,
        )

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()