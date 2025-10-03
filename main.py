import os
import sqlite3
import json
import datetime
import platform
import subprocess
import sys
from pathlib import Path
import csv

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog

# ReportLab imports
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet

# -------------------- Config & Paths --------------------
BASE_DIR = Path.cwd()
DB_PATH = BASE_DIR / "database.db"
INVOICES_DIR = BASE_DIR / "invoices"
REPORTS_DIR = BASE_DIR / "reports"

SHOP_NAME = "MY SHOP"
SHOP_ADDRESS = "123, Example Street, City"
SHOP_PHONE = "+91-XXXXXXXXXX"
CURRENCY_SYMBOL = "₹"   # change if you prefer "INR " or "$"

# -------------------- Helpers --------------------
def ensure_dirs():
    INVOICES_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

def get_conn():
    return sqlite3.connect(DB_PATH)

def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS invoices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        invoice_no TEXT UNIQUE,
        date TEXT,
        customer_name TEXT,
        phone TEXT,
        items_json TEXT,
        subtotal REAL,
        gst_total REAL,
        net_amount REAL
    )
    """)
    conn.commit()
    conn.close()

def fmt(x):
    try:
        return f"{CURRENCY_SYMBOL}{float(x):,.2f}"
    except Exception:
        return f"{x}"

def open_file(path: Path):
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(path))
        elif sys.platform == "darwin":
            subprocess.run(["open", str(path)])
        else:
            subprocess.run(["xdg-open", str(path)])
    except Exception as e:
        print("open_file error:", e)

def print_file(path: Path):
    """Try to send PDF to default printer.
       - Windows: os.startfile(..., "print")
       - Linux/macOS: use 'lpr' if available
    """
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(path), "print")
        else:
            # use lpr on unix-like systems (requires system to have lpr installed)
            res = subprocess.run(["lpr", str(path)])
            if res.returncode != 0:
                messagebox.showinfo("Print", "Could not print via lpr. PDF opened for manual printing.")
                open_file(path)
    except Exception as e:
        messagebox.showwarning("Print", f"Printing failed: {e}\nOpening file instead.")
        open_file(path)

# -------------------- PDF: Invoice --------------------
def generate_invoice_pdf(invoice: dict) -> Path:
    """
    invoice dict should contain:
      invoice_no, date, customer_name, phone, items (list of dicts with keys name, qty, price, gst, total),
      subtotal, gst_total, net_amount
    """
    filename = INVOICES_DIR / f"{invoice['invoice_no']}.pdf"
    doc = SimpleDocTemplate(str(filename), pagesize=A4, rightMargin=30, leftMargin=30, topMargin=40, bottomMargin=30)
    styles = getSampleStyleSheet()
    elements = []

    # Header
    elements.append(Paragraph(f"<b>{SHOP_NAME}</b>", styles['Title']))
    elements.append(Paragraph(SHOP_ADDRESS, styles['Normal']))
    elements.append(Paragraph(f"Phone: {SHOP_PHONE}", styles['Normal']))
    elements.append(Spacer(1, 12))

    # Invoice & Customer info
    elements.append(Paragraph(f"<b>Invoice No:</b> {invoice['invoice_no']}", styles['Normal']))
    elements.append(Paragraph(f"<b>Date:</b> {invoice['date']}", styles['Normal']))
    elements.append(Paragraph(f"<b>Customer:</b> {invoice['customer_name']}", styles['Normal']))
    elements.append(Paragraph(f"<b>Phone:</b> {invoice['phone']}", styles['Normal']))
    elements.append(Spacer(1, 12))

    # Table: Items
    data = [["Item", "Qty", "Price", "GST%", "Total"]]
    for it in invoice['items']:
        data.append([
            it.get('name', ''),
            str(it.get('qty', '')),
            fmt(it.get('price', 0)),
            str(it.get('gst', 0)),
            fmt(it.get('total', 0)),
        ])

    # Add a blank row then totals row(s)
    table = Table(data, colWidths=[220, 50, 80, 50, 80])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.lightgrey),
        ("GRID", (0,0), (-1,-1), 0.5, colors.grey),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("ALIGN", (1,1), (-1,-1), "CENTER"),
        ("ALIGN", (2,1), (2,-1), "RIGHT"),
        ("ALIGN", (4,1), (4,-1), "RIGHT"),
    ]))
    elements.append(table)
    elements.append(Spacer(1, 12))

    # Totals
    elements.append(Paragraph(f"<b>Sub Total:</b> {fmt(invoice['subtotal'])}", styles['Normal']))
    elements.append(Paragraph(f"<b>GST Total:</b> {fmt(invoice['gst_total'])}", styles['Normal']))
    elements.append(Paragraph(f"<b>Net Amount:</b> {fmt(invoice['net_amount'])}", styles['Heading2']))
    elements.append(Spacer(1, 18))

    elements.append(Paragraph("Thank you for your business!", styles['Italic']))
    doc.build(elements)
    return filename

# -------------------- Reports (daily / monthly) --------------------
def export_daily_report(date_str: str, export_pdf=True, export_csv=True):
    """
    date_str: YYYY-MM-DD
    """
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT invoice_no, customer_name, date, subtotal, gst_total, net_amount FROM invoices WHERE date = ?", (date_str,))
    rows = cur.fetchall()
    conn.close()

    if not rows:
        messagebox.showinfo("Daily Report", f"No sales found for {date_str}")
        return

    # CSV
    if export_csv:
        csv_path = REPORTS_DIR / f"daily_{date_str}.csv"
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Invoice No", "Customer", "Date", "Sub Total", "GST", "Net Amount"])
            for r in rows:
                writer.writerow(r)
        # open CSV location
        # open_file(csv_path)  # optional

    # PDF
    if export_pdf:
        pdf_path = REPORTS_DIR / f"daily_{date_str}.pdf"
        doc = SimpleDocTemplate(str(pdf_path), pagesize=A4, rightMargin=30, leftMargin=30, topMargin=30)
        styles = getSampleStyleSheet()
        elements = []
        elements.append(Paragraph(f"<b>Daily Sales Report - {date_str}</b>", styles['Title']))
        elements.append(Spacer(1, 12))

        data = [["Invoice No", "Customer", "Date", "Sub Total", "GST", "Net Amount"]]
        total_sum = 0.0
        for r in rows:
            data.append([r[0], r[1], r[2], fmt(r[3]), fmt(r[4]), fmt(r[5])])
            try:
                total_sum += float(r[5])
            except:
                pass

        table = Table(data, colWidths=[90, 150, 70, 70, 60, 80])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), colors.lightgrey),
            ("GRID", (0,0), (-1,-1), 0.5, colors.grey),
            ("ALIGN", (3,1), (-1,-1), "RIGHT"),
        ]))
        elements.append(table)
        elements.append(Spacer(1, 12))
        elements.append(Paragraph(f"<b>Total Sales (Net):</b> {fmt(total_sum)}", styles['Heading2']))
        doc.build(elements)
        open_file(pdf_path)

    messagebox.showinfo("Daily Report", f"Daily report for {date_str} generated in {REPORTS_DIR}")

def export_monthly_report(month: int, year: int, export_pdf=True, export_csv=True):
    """
    month: 1-12
    year: e.g. 2025
    """
    month_str = f"{year}-{month:02d}"
    conn = get_conn()
    cur = conn.cursor()
    # date stored as YYYY-MM-DD; use LIKE to match month
    cur.execute("SELECT invoice_no, customer_name, date, subtotal, gst_total, net_amount FROM invoices WHERE date LIKE ?", (f"{month_str}%",))
    rows = cur.fetchall()
    conn.close()

    if not rows:
        messagebox.showinfo("Monthly Report", f"No sales found for {month}/{year}")
        return

    # CSV
    if export_csv:
        csv_path = REPORTS_DIR / f"monthly_{year}_{month:02d}.csv"
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Invoice No", "Customer", "Date", "Sub Total", "GST", "Net Amount"])
            for r in rows:
                writer.writerow(r)

    # PDF
    if export_pdf:
        pdf_path = REPORTS_DIR / f"monthly_{year}_{month:02d}.pdf"
        doc = SimpleDocTemplate(str(pdf_path), pagesize=A4, rightMargin=30, leftMargin=30, topMargin=30)
        styles = getSampleStyleSheet()
        elements = []
        elements.append(Paragraph(f"<b>Monthly Sales Report - {month}/{year}</b>", styles['Title']))
        elements.append(Spacer(1, 12))

        data = [["Invoice No", "Customer", "Date", "Sub Total", "GST", "Net Amount"]]
        total_sum = 0.0
        for r in rows:
            data.append([r[0], r[1], r[2], fmt(r[3]), fmt(r[4]), fmt(r[5])])
            try:
                total_sum += float(r[5])
            except:
                pass

        table = Table(data, colWidths=[90, 150, 70, 70, 60, 80])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), colors.lightgrey),
            ("GRID", (0,0), (-1,-1), 0.5, colors.grey),
            ("ALIGN", (3,1), (-1,-1), "RIGHT"),
        ]))
        elements.append(table)
        elements.append(Spacer(1, 12))
        elements.append(Paragraph(f"<b>Total Sales (Net):</b> {fmt(total_sum)}", styles['Heading2']))
        doc.build(elements)
        open_file(pdf_path)

    messagebox.showinfo("Monthly Report", f"Monthly report for {month}/{year} generated in {REPORTS_DIR}")

# -------------------- Tkinter GUI --------------------
class BillingApp:
    def __init__(self, root):
        self.root = root
        root.title("Billing & Invoice Management System")
        root.geometry("980x620")

        # state
        self.items = []  # list of dicts {name, qty, price, gst, total}

        # Top Frame: Customer Info
        f1 = ttk.LabelFrame(root, text="Customer Details", padding=8)
        f1.pack(fill="x", padx=8, pady=6)

        ttk.Label(f1, text="Customer Name:").grid(row=0, column=0, sticky="w")
        self.entry_name = ttk.Entry(f1, width=30)
        self.entry_name.grid(row=0, column=1, padx=6)

        ttk.Label(f1, text="Phone:").grid(row=0, column=2, sticky="w")
        self.entry_phone = ttk.Entry(f1, width=20)
        self.entry_phone.grid(row=0, column=3, padx=6)

        ttk.Label(f1, text="Invoice No:").grid(row=0, column=4, sticky="w")
        self.entry_invoice = ttk.Entry(f1, width=20)
        self.entry_invoice.grid(row=0, column=5, padx=6)
        # default invoice no
        self.entry_invoice.insert(0, datetime.datetime.now().strftime("INV%Y%m%d%H%M%S"))

        # Middle Frame: Add Items
        f2 = ttk.LabelFrame(root, text="Add Item", padding=8)
        f2.pack(fill="x", padx=8, pady=6)

        ttk.Label(f2, text="Item Name:").grid(row=0, column=0, sticky="w")
        self.entry_item = ttk.Entry(f2, width=30)
        self.entry_item.grid(row=0, column=1, padx=4)

        ttk.Label(f2, text="Qty:").grid(row=0, column=2, sticky="w")
        self.entry_qty = ttk.Entry(f2, width=8)
        self.entry_qty.grid(row=0, column=3, padx=4)
        self.entry_qty.insert(0, "1")

        ttk.Label(f2, text="Price:").grid(row=0, column=4, sticky="w")
        self.entry_price = ttk.Entry(f2, width=12)
        self.entry_price.grid(row=0, column=5, padx=4)

        ttk.Label(f2, text="GST %:").grid(row=0, column=6, sticky="w")
        self.entry_gst = ttk.Entry(f2, width=8)
        self.entry_gst.grid(row=0, column=7, padx=4)
        self.entry_gst.insert(0, "0")

        btn_add = ttk.Button(f2, text="Add Item", command=self.add_item)
        btn_add.grid(row=0, column=8, padx=6)

        btn_remove = ttk.Button(f2, text="Remove Selected", command=self.remove_selected)
        btn_remove.grid(row=0, column=9, padx=6)

        # Treeview for items
        columns = ("Item", "Qty", "Price", "GST", "Total")
        self.tree = ttk.Treeview(root, columns=columns, show="headings", height=12)
        for col in columns:
            self.tree.heading(col, text=col)
        self.tree.column("Item", width=380)
        self.tree.column("Qty", width=60, anchor="center")
        self.tree.column("Price", width=100, anchor="e")
        self.tree.column("GST", width=60, anchor="center")
        self.tree.column("Total", width=120, anchor="e")
        self.tree.pack(fill="both", padx=8, pady=6, expand=True)

        # Bottom Frame: Totals & Actions
        f3 = ttk.Frame(root, padding=8)
        f3.pack(fill="x", padx=8, pady=6)

        self.lbl_totals = ttk.Label(f3, text="Sub Total: 0.00   |   GST: 0.00   |   Net: 0.00", font=("Segoe UI", 11, "bold"))
        self.lbl_totals.pack(side="left", padx=6)

        action_frame = ttk.Frame(f3)
        action_frame.pack(side="right")

        ttk.Button(action_frame, text="Generate & Save Invoice", command=self.save_invoice).grid(row=0, column=0, padx=4)
        ttk.Button(action_frame, text="Generate, Save & Print", command=lambda: self.save_invoice_and_print()).grid(row=0, column=1, padx=4)
        ttk.Button(action_frame, text="Clear Items", command=self.clear_items).grid(row=0, column=2, padx=4)

        # Reports Frame
        rep_frame = ttk.LabelFrame(root, text="Reports", padding=8)
        rep_frame.pack(fill="x", padx=8, pady=6)

        ttk.Button(rep_frame, text="Daily Report (Today)", command=lambda: export_daily_report(datetime.date.today().isoformat())).grid(row=0, column=0, padx=6, pady=4)
        ttk.Button(rep_frame, text="Daily Report (Choose Date)", command=self.prompt_daily_report).grid(row=0, column=1, padx=6, pady=4)
        ttk.Button(rep_frame, text="Monthly Report (This Month)", command=lambda: export_monthly_report(datetime.date.today().month, datetime.date.today().year)).grid(row=0, column=2, padx=6, pady=4)
        ttk.Button(rep_frame, text="Monthly Report (Choose Month)", command=self.prompt_monthly_report).grid(row=0, column=3, padx=6, pady=4)
        ttk.Button(rep_frame, text="Export All Invoices (CSV)", command=self.export_all_invoices_csv).grid(row=0, column=4, padx=6, pady=4)

    # ----- GUI Methods -----
    def add_item(self):
        name = self.entry_item.get().strip()
        if not name:
            messagebox.showwarning("Validation", "Enter item name.")
            return
        try:
            qty = float(self.entry_qty.get())
            price = float(self.entry_price.get())
            gst = float(self.entry_gst.get())
        except ValueError:
            messagebox.showwarning("Validation", "Qty, Price and GST must be numeric.")
            return
        if qty <= 0 or price < 0:
            messagebox.showwarning("Validation", "Qty must be > 0 and price >= 0.")
            return

        subtotal = qty * price
        gst_amount = subtotal * (gst / 100.0)
        total = subtotal + gst_amount

        item = {"name": name, "qty": qty, "price": price, "gst": gst, "total": total}
        self.items.append(item)
        self.tree.insert("", "end", values=(name, str(int(qty) if qty.is_integer() else qty, ), f"{price:.2f}", f"{gst:.2f}", f"{total:.2f}"))
        # clear item entry (keeps price/gst for convenience)
        self.entry_item.delete(0, "end")
        self.entry_qty.delete(0, "end")
        self.entry_qty.insert(0, "1")
        self.update_totals()

    def remove_selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Remove", "Select a row to remove.")
            return
        for item_id in sel:
            vals = self.tree.item(item_id, "values")
            # remove first matching item from self.items
            name, qty_s, price_s, gst_s, total_s = vals[0], vals[1], vals[2], vals[3], vals[4]
            # parse numeric values for matching
            try:
                qty = float(qty_s)
                price = float(price_s)
                gst = float(gst_s)
                total = float(total_s)
            except:
                qty = price = gst = total = None
            # find matching index
            idx_to_remove = None
            for idx, d in enumerate(self.items):
                if d['name'] == name and float(d['qty']) == qty and abs(float(d['price']) - price) < 0.001 and abs(float(d['gst']) - gst) < 0.001:
                    idx_to_remove = idx
                    break
            if idx_to_remove is not None:
                self.items.pop(idx_to_remove)
            self.tree.delete(item_id)
        self.update_totals()

    def clear_items(self):
        self.items = []
        for row in self.tree.get_children():
            self.tree.delete(row)
        self.update_totals()

    def update_totals(self):
        subtotal = sum(d['qty'] * d['price'] for d in self.items)
        gst_total = sum((d['qty'] * d['price'] * d['gst'] / 100.0) for d in self.items)
        net = subtotal + gst_total
        self.lbl_totals.config(text=f"Sub Total: {fmt(subtotal)}   |   GST: {fmt(gst_total)}   |   Net: {fmt(net)}")

    def save_invoice(self):
        if not self.items:
            messagebox.showwarning("Save Invoice", "Add at least one item.")
            return
        cname = self.entry_name.get().strip()
        phone = self.entry_phone.get().strip()
        inv_no = self.entry_invoice.get().strip()
        if not inv_no:
            messagebox.showwarning("Validation", "Invoice number cannot be empty.")
            return
        date_str = datetime.date.today().isoformat()
        subtotal = sum(d['qty'] * d['price'] for d in self.items)
        gst_total = sum((d['qty'] * d['price'] * d['gst'] / 100.0) for d in self.items)
        net_amount = subtotal + gst_total

        # prepare invoice dict
        invoice = {
            "invoice_no": inv_no,
            "date": date_str,
            "customer_name": cname,
            "phone": phone,
            "items": self.items,
            "subtotal": subtotal,
            "gst_total": gst_total,
            "net_amount": net_amount,
        }

        # save to DB
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                INSERT INTO invoices (invoice_no, date, customer_name, phone, items_json, subtotal, gst_total, net_amount)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (inv_no, date_str, cname, phone, json.dumps(self.items), subtotal, gst_total, net_amount))
            conn.commit()
        except sqlite3.IntegrityError:
            conn.close()
            messagebox.showerror("Save Invoice", f"Invoice number '{inv_no}' already exists. Use a unique number.")
            return
        conn.close()

        # generate PDF
        pdf_path = generate_invoice_pdf(invoice)
        open_file(pdf_path)
        messagebox.showinfo("Saved", f"Invoice {inv_no} saved and PDF generated.")

        # reset for next invoice
        self.entry_invoice.delete(0, "end")
        self.entry_invoice.insert(0, datetime.datetime.now().strftime("INV%Y%m%d%H%M%S"))
        self.clear_items()

    def save_invoice_and_print(self):
        self.save_invoice()
        # last saved invoice - invoice number is now the previous one (we reset it), so the saved invoice file is the previous name
        # To make this robust we can simply ask the user for invoice no to print or detect last created in INVOICES_DIR.
        # For simplicity: ask which invoice to print:
        inv = simpledialog.askstring("Print Invoice", "Enter invoice number to print (e.g. the one you just saved):")
        if inv:
            pdf_path = INVOICES_DIR / f"{inv}.pdf"
            if pdf_path.exists():
                print_file(pdf_path)
            else:
                messagebox.showerror("Print", f"Invoice PDF not found: {pdf_path}")

    def prompt_daily_report(self):
        date_str = simpledialog.askstring("Daily Report", "Enter date (YYYY-MM-DD):", initialvalue=datetime.date.today().isoformat())
        if date_str:
            try:
                datetime.datetime.strptime(date_str, "%Y-%m-%d")
            except ValueError:
                messagebox.showerror("Date", "Invalid date format. Use YYYY-MM-DD.")
                return
            export_daily_report(date_str)

    def prompt_monthly_report(self):
        val = simpledialog.askstring("Monthly Report", "Enter month and year as MM-YYYY (e.g. 09-2025):")
        if not val:
            return
        try:
            mm, yyyy = val.split("-")
            month = int(mm)
            year = int(yyyy)
            if not (1 <= month <= 12):
                raise ValueError
        except Exception:
            messagebox.showerror("Input", "Invalid format. Use MM-YYYY (e.g. 09-2025).")
            return
        export_monthly_report(month, year)

    def export_all_invoices_csv(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT invoice_no, date, customer_name, phone, subtotal, gst_total, net_amount, items_json FROM invoices")
        rows = cur.fetchall()
        conn.close()
        if not rows:
            messagebox.showinfo("Export", "No invoices to export.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialdir=str(REPORTS_DIR), filetypes=[("CSV files","*.csv")], title="Save all invoices as CSV")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Invoice No", "Date", "Customer", "Phone", "Sub Total", "GST", "Net Amount", "Items(JSON)"])
            for r in rows:
                writer.writerow(r)
        messagebox.showinfo("Export", f"All invoices exported to {path}")
        open_file(Path(path))

# -------------------- Run App --------------------
def main():
    ensure_dirs()
    init_db()
    root = tk.Tk()
    app = BillingApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
