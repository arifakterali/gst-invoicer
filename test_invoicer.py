from datetime import date
from decimal import Decimal
import sqlite3
import tempfile
from pathlib import Path
import unittest

import billing
import db
import pdf_generator


class TestBillingMath(unittest.TestCase):
    def setUp(self):
        self.seller = {"code": "TEST", "last_invoice_no": 10}
        self.customer = {"customer_id": 1, "name": "Test Buyer"}
        self.item = {
            "item_id": 1,
            "item_desc": '5/8"',
            "hsn_sac": "2517",
            "unit": "MT",
            "gst_rate": "5.00",
        }

    def test_calculate_line_item_fractional_qty(self):
        line = billing.calculate_line_item(self.item, "28.50", "1600", "WB458528")
        self.assertEqual(line["line_amount"], Decimal("45600.00"))
        self.assertEqual(line["cgst_amount"], Decimal("1140.00"))
        self.assertEqual(line["sgst_amount"], Decimal("1140.00"))
        self.assertEqual(line["line_total"], Decimal("47880.00"))

    def test_calculate_line_item_invalid_values(self):
        with self.assertRaises(ValueError):
            billing.calculate_line_item(self.item, 0, 100)
        with self.assertRaises(ValueError):
            billing.calculate_line_item(self.item, 5, -10)

    def test_build_invoice_nearest_ten_rounding(self):
        # 40*1200 + 5*300 = 49500.00 + 1237.50 + 1237.50 = 51975.00 -> 51980.00 (+5.00)
        inv_up = billing.build_invoice(
            self.seller,
            self.customer,
            [
                {"item": self.item, "qty": 40, "rate": 1200},
                {"item": self.item, "qty": 5, "rate": 300},
            ],
            invoice_date=date(2026, 12, 17),
        )
        self.assertEqual(inv_up["invoice_no"], 11)
        self.assertEqual(inv_up["round_off"], Decimal("5.00"))
        self.assertEqual(inv_up["grand_total"], Decimal("51980.00"))

        # 10.04 * 100 = 1004.00 + 25.10 + 25.10 = 1054.20 -> 1050.00 (-4.20)
        inv_down = billing.build_invoice(
            self.seller,
            self.customer,
            [{"item": self.item, "qty": "10.04", "rate": 100}],
            invoice_date=date(2026, 12, 17),
        )
        self.assertEqual(inv_down["round_off"], Decimal("-4.20"))
        self.assertEqual(inv_down["grand_total"], Decimal("1050.00"))

    def test_eway_bill_cap_boundary(self):
        item_zero_gst = {**self.item, "gst_rate": "0.00"}
        inv_at_cap = billing.build_invoice(
            self.seller,
            self.customer,
            [{"item": item_zero_gst, "qty": 50, "rate": 1000}],
        )
        inv_over_cap = billing.build_invoice(
            self.seller,
            self.customer,
            [{"item": item_zero_gst, "qty": 50, "rate": 1001}],
        )
        self.assertFalse(inv_at_cap["eway_bill_required"])
        self.assertTrue(inv_over_cap["eway_bill_required"])


class TestDatabaseAndPDF(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        db.init_db(self.conn)

        self.conn.execute(
            """
            INSERT INTO sellers (
                code, legal_name, address, gstin, contact, email,
                bank_beneficiary, bank_name, account_no, ifsc_no, last_invoice_no
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "TST", "Test Stone Works", "Nalhati, WB", "19AAAAA0000A1Z5",
                "9999999999", "test@example.com", "Test Stone Works",
                "SBI", "1234567890", "SBIN0001234", 10,
            ),
        )
        self.conn.execute(
            """
            INSERT INTO customers (name, address, state, gstin)
            VALUES (?, ?, ?, ?)
            """,
            ("Test Buyer", "Birbhum, WB", "West Bengal", "19BBBBB0000B1Z5"),
        )
        self.conn.execute(
            """
            INSERT INTO items (item_desc, hsn_sac, unit, gst_rate)
            VALUES (?, ?, ?, ?)
            """,
            ('5/8"', "2517", "MT", "5.00"),
        )
        self.conn.commit()

        sellers, customers, items = db.load_master_data(self.conn)
        self.seller = sellers["tst"]
        self.customer = customers["test buyer"]
        self.item = items['5/8"']

    def tearDown(self):
        self.conn.close()

    def test_save_load_and_hydrate_round_trip(self):
        inv = billing.build_invoice(
            self.seller,
            self.customer,
            [{"item": self.item, "qty": "28.50", "rate": "1600", "vehicle_no": "WB458528"}],
            invoice_date=date(2026, 12, 24),
        )
        invoice_id = db.save_invoice(self.conn, inv)
        self.assertEqual(invoice_id, 1)
        self.assertEqual(self.seller["last_invoice_no"], 11)

        raw_list = db.load_invoices_range(self.conn, "tst", 11, 11)
        self.assertEqual(len(raw_list), 1)

        hydrated = billing.hydrate_invoice(raw_list[0])
        self.assertEqual(hydrated["invoice_no"], 11)
        self.assertEqual(hydrated["invoice_date"], date(2026, 12, 24))
        self.assertEqual(hydrated["grand_total"], Decimal("47880.00"))
        self.assertEqual(len(hydrated["lines"]), 1)
        self.assertEqual(hydrated["lines"][0]["vehicle_no"], "WB458528")

    def test_duplicate_invoice_no_rolls_back(self):
        inv1 = billing.build_invoice(
            self.seller,
            self.customer,
            [{"item": self.item, "qty": 10, "rate": 100}],
            invoice_date=date(2026, 12, 24),
            invoice_no=11,
        )
        db.save_invoice(self.conn, inv1)

        inv_dup = billing.build_invoice(
            self.seller,
            self.customer,
            [{"item": self.item, "qty": 20, "rate": 100}],
            invoice_date=date(2026, 12, 24),
            invoice_no=11,
        )
        with self.assertRaises(sqlite3.IntegrityError):
            db.save_invoice(self.conn, inv_dup)

    def test_update_invoice_preserves_last_invoice_no(self):
        inv = billing.build_invoice(
            self.seller,
            self.customer,
            [{"item": self.item, "qty": 10, "rate": 100}],
            invoice_date=date(2026, 12, 24),
        )
        invoice_id = db.save_invoice(self.conn, inv)
        self.assertEqual(self.seller["last_invoice_no"], 11)

        updated = billing.build_invoice(
            self.seller,
            self.customer,
            [{"item": self.item, "qty": 20, "rate": 150, "vehicle_no": "WB12AB1234"}],
            invoice_date=date(2026, 12, 25),
            invoice_no=11,
        )
        db.update_invoice(self.conn, invoice_id, updated)

        # last_invoice_no in DB must still be 11
        row = self.conn.execute(
            "SELECT last_invoice_no FROM sellers WHERE seller_id = ?",
            (self.seller["seller_id"],),
        ).fetchone()
        self.assertEqual(row["last_invoice_no"], 11)

        hydrated = billing.hydrate_invoice(db.load_invoices_range(self.conn, "tst", 11, 11)[0])
        self.assertEqual(hydrated["invoice_date"], date(2026, 12, 25))
        self.assertEqual(hydrated["grand_total"], Decimal("3150.00"))
        self.assertEqual(len(hydrated["lines"]), 1)
        self.assertEqual(hydrated["lines"][0]["vehicle_no"], "WB12AB1234")

    def test_generate_invoice_pdf_creates_valid_pdf(self):
        inv = billing.build_invoice(
            self.seller,
            self.customer,
            [{"item": self.item, "qty": "28.50", "rate": "1600", "vehicle_no": "WB458528"}],
            invoice_date=date(2026, 12, 24),
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "test_invoice.pdf"
            result_path = pdf_generator.generate_invoice_pdf([inv], out_path)
            self.assertTrue(result_path.exists())
            data = result_path.read_bytes()
            self.assertTrue(data.startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
