# import os
# import io
# import csv
# import json
# import logging
# import smtplib
# import threading
# from datetime import datetime, timezone
# from email.message import EmailMessage

# from flask import (
#     Flask, render_template, request, jsonify, redirect, url_for,
#     flash, session, make_response, current_app, abort
# )
# from dotenv import load_dotenv
# from flask_wtf import CSRFProtect
# from flask_wtf.csrf import CSRFError, generate_csrf
# from flask_session import Session

# from reportlab.lib.pagesizes import A4
# from reportlab.pdfgen import canvas

# import sqlite3

# # -------------------------------------------------------------------
# # App setup
# # -------------------------------------------------------------------
# load_dotenv()

# app = Flask(__name__, template_folder='templates', static_folder='static')
# app.logger.setLevel(logging.DEBUG)

# app.secret_key = os.getenv('FLASK_SECRET', 'devsecret')
# app.config.update({
#     'SESSION_TYPE': 'filesystem',
#     'SESSION_COOKIE_HTTPONLY': True,
#     'SESSION_COOKIE_SAMESITE': 'Lax',
#     'SESSION_COOKIE_SECURE': False,
# })

# Session(app)
# csrf = CSRFProtect(app)

# app.jinja_env.globals['generate_csrf'] = generate_csrf


# @app.context_processor
# def expose_helpers():
#     def endpoint_exists(name):
#         return name in current_app.view_functions
#     return {'endpoint_exists': endpoint_exists}


# @app.errorhandler(CSRFError)
# def handle_csrf(e):
#     app.logger.warning(
#         "CSRFError: %s; headers=%s; body=%s",
#         e.description, dict(request.headers), request.get_data(as_text=True)
#     )
#     return jsonify({'status': 'error', 'message': 'CSRF token missing or invalid'}), 400


# # -------------------------------------------------------------------
# # Config
# # -------------------------------------------------------------------
# DB_PATH = os.getenv('SQLITE_PATH', os.path.join(os.getcwd(), 'busia_wms.sqlite3'))
# LOW_STOCK_THRESHOLD = int(os.getenv('LOW_STOCK_THRESHOLD', 10))

# DEFAULT_UNITS = ['pcs', 'bag', 'bottle', 'pack', 'jerrycan']
# DEFAULT_CATEGORIES = ['Food', 'NFI', 'Health', 'Beverages', 'General']

# MAIL_HOST = os.getenv('BUSIA_SMTP_HOST') or os.getenv('MAIL_HOST')
# MAIL_PORT = int(os.getenv('BUSIA_SMTP_PORT', os.getenv('MAIL_PORT', 587)))
# MAIL_USER = os.getenv('BUSIA_SMTP_USER') or os.getenv('MAIL_USER')
# MAIL_PASS = os.getenv('BUSIA_SMTP_PASS') or os.getenv('MAIL_PASS')
# MAIL_FROM = os.getenv('BUSIA_EMAIL_FROM') or os.getenv('MAIL_FROM') or MAIL_USER or 'no-reply@example.com'
# MAIL_FROM_NAME = os.getenv('BUSIA_EMAIL_FROM_NAME', 'Busia WMS')
# MAIL_USE_TLS = os.getenv('BUSIA_SMTP_TLS', '1') not in ('0', 'false', 'False')

# BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# UPLOAD_DIR = os.path.join(BASE_DIR, 'generated_docs')
# os.makedirs(UPLOAD_DIR, exist_ok=True)


# # -------------------------------------------------------------------
# # DB helpers
# # -------------------------------------------------------------------
# def get_conn():
#     conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES)
#     conn.row_factory = sqlite3.Row
#     conn.execute("PRAGMA foreign_keys = ON;")
#     return conn


# def init_db():
#     ddl = """
#     PRAGMA foreign_keys = ON;

#     CREATE TABLE IF NOT EXISTS sequences (
#       name TEXT PRIMARY KEY,
#       last INTEGER NOT NULL DEFAULT 0
#     );

#     CREATE TABLE IF NOT EXISTS items (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       sku TEXT NOT NULL UNIQUE,
#       name TEXT NOT NULL,
#       unit TEXT DEFAULT 'pcs',
#       category TEXT,
#       on_hand INTEGER DEFAULT 0,
#       reorder_level INTEGER DEFAULT 0,
#       price REAL DEFAULT NULL,
#       carton_price REAL DEFAULT NULL,
#       description TEXT,
#       created_at DATETIME DEFAULT (datetime('now')),
#       updated_at DATETIME DEFAULT (datetime('now'))
#     );

#     CREATE TABLE IF NOT EXISTS locations (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       code TEXT UNIQUE,
#       name TEXT NOT NULL,
#       type TEXT,
#       capacity INTEGER DEFAULT NULL,
#       description TEXT,
#       notes TEXT,
#       created_at DATETIME DEFAULT (datetime('now')),
#       updated_at DATETIME DEFAULT (datetime('now'))
#     );

#     CREATE TABLE IF NOT EXISTS suppliers (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       code TEXT UNIQUE,
#       name TEXT NOT NULL,
#       contact_name TEXT,
#       phone TEXT,
#       email TEXT,
#       address TEXT,
#       notes TEXT,
#       created_at DATETIME DEFAULT (datetime('now'))
#     );

#     CREATE TABLE IF NOT EXISTS users (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       username TEXT NOT NULL UNIQUE,
#       full_name TEXT,
#       email TEXT,
#       password_hash TEXT,
#       role TEXT DEFAULT 'user',
#       is_active INTEGER DEFAULT 1,
#       created_at DATETIME DEFAULT (datetime('now'))
#     );

#     -- Goods Receipt Note header. grn_no / order_ref are generated on confirm,
#     -- not on page load, so re-opening the page doesn't burn sequence numbers.
#     CREATE TABLE IF NOT EXISTS receipts (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       receipt_no TEXT NOT NULL UNIQUE,
#       grn_no TEXT DEFAULT NULL,
#       order_ref TEXT DEFAULT NULL,
#       supplier TEXT DEFAULT NULL,
#       supplier_email TEXT DEFAULT NULL,
#       po_no TEXT DEFAULT NULL,
#       condition_status TEXT DEFAULT NULL,
#       condition_notes TEXT DEFAULT NULL,
#       received_by TEXT DEFAULT NULL,
#       confirmed INTEGER DEFAULT 0,
#       confirmed_at DATETIME DEFAULT NULL,
#       document_path TEXT DEFAULT NULL,
#       email_sent INTEGER DEFAULT 0,
#       email_error TEXT DEFAULT NULL,
#       created_at DATETIME DEFAULT (datetime('now'))
#     );

#     CREATE TABLE IF NOT EXISTS receipt_lines (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       receipt_id INTEGER NOT NULL,
#       sku TEXT NOT NULL,
#       qty REAL NOT NULL,
#       unit TEXT DEFAULT 'pcs',
#       location TEXT DEFAULT NULL,
#       batch_id TEXT DEFAULT NULL,
#       expiry TEXT DEFAULT NULL,
#       created_at DATETIME DEFAULT (datetime('now')),
#       FOREIGN KEY (receipt_id) REFERENCES receipts(id) ON DELETE CASCADE
#     );

#     CREATE TABLE IF NOT EXISTS drivers (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       name TEXT NOT NULL,
#       phone TEXT,
#       license_no TEXT,
#       created_at DATETIME DEFAULT (datetime('now'))
#     );

#     CREATE TABLE IF NOT EXISTS vehicles (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       reg_no TEXT NOT NULL UNIQUE,
#       make_model TEXT,
#       capacity TEXT,
#       created_at DATETIME DEFAULT (datetime('now'))
#     );

#     -- Delivery Note header. delivery_no / order_ref are generated on confirm,
#     -- same pattern as the GRN receipts above.
#     CREATE TABLE IF NOT EXISTS deliveries (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       delivery_no TEXT NOT NULL UNIQUE,
#       order_ref TEXT DEFAULT NULL,
#       recipient TEXT DEFAULT NULL,
#       recipient_phone TEXT DEFAULT NULL,
#       recipient_email TEXT DEFAULT NULL,
#       address TEXT,
#       vehicle_id INTEGER DEFAULT NULL,
#       vehicle_reg TEXT,
#       driver_id INTEGER DEFAULT NULL,
#       driver_name TEXT,
#       driver_phone TEXT,
#       remarks TEXT,
#       created_by TEXT DEFAULT NULL,
#       confirmed INTEGER DEFAULT 0,
#       confirmed_at DATETIME DEFAULT NULL,
#       document_path TEXT DEFAULT NULL,
#       email_sent INTEGER DEFAULT 0,
#       email_error TEXT DEFAULT NULL,
#       created_at DATETIME DEFAULT (datetime('now')),
#       updated_at DATETIME DEFAULT (datetime('now')),
#       FOREIGN KEY (vehicle_id) REFERENCES vehicles(id) ON DELETE SET NULL,
#       FOREIGN KEY (driver_id) REFERENCES drivers(id) ON DELETE SET NULL
#     );

#     CREATE TABLE IF NOT EXISTS delivery_lines (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       delivery_id INTEGER NOT NULL,
#       sku TEXT NOT NULL,
#       qty REAL NOT NULL,
#       unit TEXT DEFAULT 'pcs',
#       location TEXT DEFAULT NULL,
#       batch_id TEXT DEFAULT NULL,
#       created_at DATETIME DEFAULT (datetime('now')),
#       FOREIGN KEY (delivery_id) REFERENCES deliveries(id) ON DELETE CASCADE
#     );

#     CREATE TABLE IF NOT EXISTS stock_ledger (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       sku TEXT DEFAULT NULL,
#       item_sku TEXT DEFAULT NULL,
#       qty REAL NOT NULL,
#       txn_type TEXT NOT NULL,
#       location_id INTEGER DEFAULT NULL,
#       from_location_id INTEGER DEFAULT NULL,
#       to_location_id INTEGER DEFAULT NULL,
#       reference TEXT DEFAULT NULL,
#       batch_no TEXT DEFAULT NULL,
#       created_by TEXT DEFAULT NULL,
#       when_ts DATETIME DEFAULT (datetime('now')),
#       notes TEXT,
#       FOREIGN KEY (from_location_id) REFERENCES locations(id) ON DELETE SET NULL,
#       FOREIGN KEY (to_location_id) REFERENCES locations(id) ON DELETE SET NULL
#     );
#     """
#     conn = get_conn()
#     try:
#         conn.executescript(ddl)
#         conn.commit()
#     finally:
#         conn.close()


# init_db()


# def ensure_columns(table, columns):
#     """Add any missing columns to an existing table (simple migration for upgrades)."""
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute(f"PRAGMA table_info({table})")
#         existing = {row['name'] for row in cur.fetchall()}
#         for col, decl in columns.items():
#             if col not in existing:
#                 cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
#         conn.commit()
#     finally:
#         conn.close()


# # Covers databases created by an earlier version of this app that predates
# # the driver/vehicle/recipient-contact and PDF/email columns on deliveries.
# ensure_columns('deliveries', {
#     'recipient_phone': 'TEXT',
#     'recipient_email': 'TEXT',
#     'vehicle_id': 'INTEGER',
#     'driver_id': 'INTEGER',
#     'driver_phone': 'TEXT',
#     'confirmed': 'INTEGER DEFAULT 0',
#     'confirmed_at': 'DATETIME',
#     'document_path': 'TEXT',
#     'email_sent': 'INTEGER DEFAULT 0',
#     'email_error': 'TEXT',
# })


# # -------------------------------------------------------------------
# # Sequence-based GRN / Order Ref generators
# # -------------------------------------------------------------------
# def next_sequence(name):
#     """Atomically bump and return the next integer in a named sequence."""
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("BEGIN IMMEDIATE")
#         cur.execute("SELECT last FROM sequences WHERE name = ?", (name,))
#         row = cur.fetchone()
#         if row is None:
#             val = 1
#             cur.execute("INSERT INTO sequences (name, last) VALUES (?, ?)", (name, val))
#         else:
#             val = int(row['last']) + 1
#             cur.execute("UPDATE sequences SET last = ? WHERE name = ?", (val, name))
#         conn.commit()
#         return val
#     finally:
#         conn.close()


# def generate_grn_no():
#     seq = next_sequence('grn')
#     return f"GRN-{datetime.utcnow().strftime('%Y%m%d')}-{seq:04d}"


# def generate_order_ref():
#     seq = next_sequence('order_ref')
#     return f"ORD-{datetime.utcnow().strftime('%Y%m%d')}-{seq:04d}"


# def generate_delivery_no():
#     seq = next_sequence('delivery_no')
#     return f"DN-{datetime.utcnow().strftime('%Y%m%d')}-{seq:04d}"


# # -------------------------------------------------------------------
# # PDF generation
# # -------------------------------------------------------------------
# def generate_pdf_for_receipt(grn_no, order_ref, supplier, supplier_email, condition, condition_notes, lines):
#     filename = f"{grn_no}.pdf"
#     path = os.path.join(UPLOAD_DIR, filename)
#     c = canvas.Canvas(path, pagesize=A4)

#     c.setFont("Helvetica-Bold", 14)
#     c.drawString(40, 800, f"Goods Received Note {grn_no}")

#     c.setFont("Helvetica", 10)
#     c.drawString(40, 782, f"Date: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
#     c.drawString(40, 767, f"Order Ref: {order_ref or ''}")
#     c.drawString(40, 752, f"Supplier: {supplier or ''}")
#     c.drawString(40, 737, f"Supplier Email: {supplier_email or ''}")
#     c.drawString(40, 722, f"Condition: {condition or 'good'}")
#     if condition_notes:
#         c.drawString(40, 707, f"Notes: {condition_notes[:90]}")

#     y = 680
#     c.setFont("Helvetica-Bold", 10)
#     c.drawString(40, y, "SKU")
#     c.drawString(220, y, "Qty")
#     c.drawString(280, y, "Unit")
#     c.drawString(340, y, "Location")
#     c.drawString(440, y, "Batch")
#     c.setFont("Helvetica", 10)
#     y -= 18

#     for ln in lines:
#         c.drawString(40, y, str(ln.get('sku', '')))
#         c.drawString(220, y, str(ln.get('qty', '')))
#         c.drawString(280, y, str(ln.get('unit', '') or ''))
#         c.drawString(340, y, str(ln.get('location', '') or ''))
#         c.drawString(440, y, str(ln.get('batch_id', '') or ''))
#         y -= 16
#         if y < 60:
#             c.showPage()
#             y = 800

#     c.showPage()
#     c.save()
#     return path


# # -------------------------------------------------------------------
# # Email
# # -------------------------------------------------------------------
# def send_receipt_email(to_email, grn_no, order_ref, pdf_path, receipt_id):
#     """Send the receipt PDF to the supplier and record success/failure on the receipt row."""
#     def _send():
#         error = None
#         try:
#             if not MAIL_HOST:
#                 raise RuntimeError("Mail server is not configured (BUSIA_SMTP_HOST missing)")

#             msg = EmailMessage()
#             msg['Subject'] = f"Goods Received Confirmation {grn_no}"
#             msg['From'] = f"{MAIL_FROM_NAME} <{MAIL_FROM}>"
#             msg['To'] = to_email
#             msg.set_content(
#                 f"Dear Supplier,\n\n"
#                 f"We confirm receipt of goods for GRN {grn_no} (Order {order_ref}).\n"
#                 f"Please find the goods received note attached for your records.\n\n"
#                 f"Regards,\n{MAIL_FROM_NAME}"
#             )
#             with open(pdf_path, 'rb') as f:
#                 msg.add_attachment(
#                     f.read(), maintype='application', subtype='pdf',
#                     filename=os.path.basename(pdf_path)
#                 )

#             if MAIL_USE_TLS:
#                 s = smtplib.SMTP(MAIL_HOST, MAIL_PORT, timeout=20)
#                 s.starttls()
#             else:
#                 s = smtplib.SMTP_SSL(MAIL_HOST, MAIL_PORT, timeout=20)
#             if MAIL_USER:
#                 s.login(MAIL_USER, MAIL_PASS)
#             s.send_message(msg)
#             s.quit()
#         except Exception as exc:
#             error = str(exc)
#             app.logger.exception("Failed to email receipt %s to %s", grn_no, to_email)

#         conn = get_conn()
#         try:
#             conn.execute(
#                 "UPDATE receipts SET email_sent = ?, email_error = ? WHERE id = ?",
#                 (0 if error else 1, error, receipt_id)
#             )
#             conn.commit()
#         finally:
#             conn.close()

#     threading.Thread(target=_send, daemon=True).start()


# def generate_pdf_for_delivery(delivery_no, order_ref, recipient, recipient_phone, recipient_email,
#                                address, driver_name, driver_phone, vehicle_reg, remarks, lines):
#     filename = f"{delivery_no}.pdf"
#     path = os.path.join(UPLOAD_DIR, filename)
#     c = canvas.Canvas(path, pagesize=A4)

#     c.setFont("Helvetica-Bold", 14)
#     c.drawString(40, 800, f"Delivery Note {delivery_no}")

#     c.setFont("Helvetica", 10)
#     c.drawString(40, 782, f"Date: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
#     c.drawString(40, 767, f"Order Ref: {order_ref or ''}")
#     c.drawString(40, 752, f"Recipient: {recipient or ''}")
#     c.drawString(40, 737, f"Recipient Phone: {recipient_phone or ''}")
#     c.drawString(40, 722, f"Recipient Email: {recipient_email or ''}")
#     c.drawString(40, 707, f"Address: {(address or '')[:80]}")
#     c.drawString(40, 692, f"Driver: {driver_name or ''}  ({driver_phone or ''})")
#     c.drawString(40, 677, f"Vehicle: {vehicle_reg or ''}")
#     if remarks:
#         c.drawString(40, 662, f"Remarks: {remarks[:90]}")

#     y = 635
#     c.setFont("Helvetica-Bold", 10)
#     c.drawString(40, y, "SKU")
#     c.drawString(220, y, "Qty")
#     c.drawString(280, y, "Unit")
#     c.drawString(340, y, "Location")
#     c.drawString(440, y, "Batch")
#     c.setFont("Helvetica", 10)
#     y -= 18

#     for ln in lines:
#         c.drawString(40, y, str(ln.get('sku', '')))
#         c.drawString(220, y, str(ln.get('qty', '')))
#         c.drawString(280, y, str(ln.get('unit', '') or ''))
#         c.drawString(340, y, str(ln.get('location', '') or ''))
#         c.drawString(440, y, str(ln.get('batch_id', '') or ''))
#         y -= 16
#         if y < 100:
#             c.showPage()
#             y = 800

#     y -= 40
#     if y < 100:
#         c.showPage()
#         y = 800
#     c.drawString(40, y, "Recipient signature: ____________________     Date: ____________")

#     c.showPage()
#     c.save()
#     return path





# import os
# import smtplib
# import ssl
# import threading
# from email.message import EmailMessage
# from dotenv import load_dotenv

# load_dotenv()  # loads /home/user/Busia-WMS/.env automatically


# def _smtp_config():
#     host = os.getenv('BUSIA_SMTP_HOST', '').strip()
#     port = int(os.getenv('BUSIA_SMTP_PORT', '587'))
#     use_tls = os.getenv('BUSIA_SMTP_USE_TLS', 'true').strip().lower() in ('1', 'true', 'yes')
#     user = os.getenv('BUSIA_SMTP_USER', '').strip()
#     password = os.getenv('BUSIA_SMTP_PASS', '').strip()
#     from_addr = os.getenv('BUSIA_SMTP_FROM', '').strip() or user
#     return host, port, use_tls, user, password, from_addr


# def send_delivery_email(recipient_email, delivery_no, order_ref, pdf_path, delivery_id=None):
#     """
#     Queues a softcopy PDF delivery note email in a background thread.
#     Returns True if queued, False if missing config/file/recipient.
#     """
#     if not recipient_email or not pdf_path or not os.path.isfile(pdf_path):
#         return False

#     host, port, use_tls, user, password, from_addr = _smtp_config()
#     if not host or not from_addr:
#         app.logger.warning(
#             "Skipping email for %s: SMTP not configured (set BUSIA_SMTP_HOST and BUSIA_SMTP_FROM/USER in .env).",
#             delivery_no
#         )
#         return False

#     def _send():
#         try:
#             msg = EmailMessage()
#             msg['Subject'] = f"Delivery Note {delivery_no}" + (f" ({order_ref})" if order_ref else "")
#             msg['From'] = from_addr
#             msg['To'] = recipient_email
#             msg.set_content(
#                 f"Hello,\n\n"
#                 f"Please find attached the softcopy of Delivery Note {delivery_no}"
#                 f"{f' (Order/PO Ref: {order_ref})' if order_ref else ''}.\n\n"
#                 f"Regards,\nBusia County Warehouse\n"
#             )

#             with open(pdf_path, 'rb') as f:
#                 pdf_bytes = f.read()
#             msg.add_attachment(
#                 pdf_bytes,
#                 maintype='application',
#                 subtype='pdf',
#                 filename=f"{delivery_no}.pdf"
#             )

#             context = ssl.create_default_context()
#             if port == 465:
#                 with smtplib.SMTP_SSL(host, port, timeout=20, context=context) as server:
#                     if user and password:
#                         server.login(user, password)
#                     server.send_message(msg)
#             else:
#                 with smtplib.SMTP(host, port, timeout=20) as server:
#                     server.ehlo()
#                     if use_tls:
#                         server.starttls(context=context)
#                         server.ehlo()
#                     if user and password:
#                         server.login(user, password)
#                     server.send_message(msg)

#             app.logger.info("Emailed delivery note %s to %s", delivery_no, recipient_email)
#         except Exception:
#             app.logger.exception("Failed to email delivery note %s to %s", delivery_no, recipient_email)

#     threading.Thread(target=_send, daemon=True).start()
#     return True

# def send_delivery_email(to_email, delivery_no, order_ref, pdf_path, delivery_id):
#     """Send the delivery note PDF to the recipient and record success/failure."""
#     def _send():
#         error = None
#         try:
#             if not MAIL_HOST:
#                 raise RuntimeError("Mail server is not configured (BUSIA_SMTP_HOST missing)")

#             msg = EmailMessage()
#             msg['Subject'] = f"Delivery Note {delivery_no}"
#             msg['From'] = f"{MAIL_FROM_NAME} <{MAIL_FROM}>"
#             msg['To'] = to_email
#             msg.set_content(
#                 f"Dear Recipient,\n\n"
#                 f"Please find attached the delivery note {delivery_no} (Order {order_ref}) "
#                 f"for the goods dispatched to you.\n\n"
#                 f"Regards,\n{MAIL_FROM_NAME}"
#             )
#             with open(pdf_path, 'rb') as f:
#                 msg.add_attachment(
#                     f.read(), maintype='application', subtype='pdf',
#                     filename=os.path.basename(pdf_path)
#                 )

#             if MAIL_USE_TLS:
#                 s = smtplib.SMTP(MAIL_HOST, MAIL_PORT, timeout=20)
#                 s.starttls()
#             else:
#                 s = smtplib.SMTP_SSL(MAIL_HOST, MAIL_PORT, timeout=20)
#             if MAIL_USER:
#                 s.login(MAIL_USER, MAIL_PASS)
#             s.send_message(msg)
#             s.quit()
#         except Exception as exc:
#             error = str(exc)
#             app.logger.exception("Failed to email delivery note %s to %s", delivery_no, to_email)

#         conn = get_conn()
#         try:
#             conn.execute(
#                 "UPDATE deliveries SET email_sent = ?, email_error = ? WHERE id = ?",
#                 (0 if error else 1, error, delivery_id)
#             )
#             conn.commit()
#         finally:
#             conn.close()

#     threading.Thread(target=_send, daemon=True).start()








import os
import io
import re
import csv
import ssl
import json
import logging
import smtplib
import sqlite3
import threading
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr, parseaddr

from dotenv import load_dotenv
from flask import (
    Flask, render_template, request, jsonify, redirect, url_for,
    flash, session, make_response, current_app, abort
)
from flask_session import Session
from flask_wtf import CSRFProtect
from flask_wtf.csrf import CSRFError, generate_csrf

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


# -------------------------------------------------------------------
# Paths & Environment Helpers
# -------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, '.env'))


def _env_str(names, default=''):
    for name in names:
        val = os.getenv(name)
        if val is not None and val.strip() != '':
            return val.strip()
    return default


def _env_int(names, default):
    raw = _env_str(names, '')
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _get_smtp_config():
    host = _env_str(['BUSIA_SMTP_HOST', 'MAIL_HOST'])
    port = _env_int(['BUSIA_SMTP_PORT', 'MAIL_PORT'], 587)
    user = _env_str(['BUSIA_SMTP_USER', 'MAIL_USER'])
    password = _env_str(['BUSIA_SMTP_PASS', 'MAIL_PASS'])
    from_addr = _env_str(
        ['BUSIA_EMAIL_FROM', 'BUSIA_SMTP_FROM', 'MAIL_FROM'],
        user or 'no-reply@example.com'
    )
    from_name = _env_str(['BUSIA_EMAIL_FROM_NAME', 'MAIL_FROM_NAME'], 'Busia WMS')
    tls_raw = _env_str(['BUSIA_SMTP_TLS', 'BUSIA_SMTP_USE_TLS'], '1').lower()
    use_tls = tls_raw not in ('0', 'false', 'no', 'off')
    return {
        'host': host,
        'port': port,
        'user': user,
        'password': password,
        'from_addr': from_addr,
        'from_name': from_name,
        'use_tls': use_tls,
    }


def _format_sender(from_addr, from_name):
    parsed_name, parsed_email = parseaddr(from_addr or '')
    if not parsed_email:
        return from_addr
    return formataddr((parsed_name or from_name or '', parsed_email))


# -------------------------------------------------------------------
# App setup
# -------------------------------------------------------------------
app = Flask(__name__, template_folder='templates', static_folder='static')
app.logger.setLevel(logging.DEBUG)

app.secret_key = _env_str(['FLASK_SECRET'], 'devsecret')
app.config.update({
    'SESSION_TYPE': 'filesystem',
    'SESSION_COOKIE_HTTPONLY': True,
    'SESSION_COOKIE_SAMESITE': 'Lax',
    'SESSION_COOKIE_SECURE': False,
})

Session(app)
csrf = CSRFProtect(app)

app.jinja_env.globals['generate_csrf'] = generate_csrf


@app.context_processor
def expose_helpers():
    def endpoint_exists(name):
        return name in current_app.view_functions
    return {'endpoint_exists': endpoint_exists}


@app.errorhandler(CSRFError)
def handle_csrf(e):
    app.logger.warning(
        "CSRFError: %s; method=%s; path=%s",
        e.description, request.method, request.path
    )
    return jsonify({'status': 'error', 'message': 'CSRF token missing or invalid'}), 400


# -------------------------------------------------------------------
# Config
# -------------------------------------------------------------------
DB_PATH = _env_str(['SQLITE_PATH'], os.path.join(BASE_DIR, 'busia_wms.sqlite3'))
LOW_STOCK_THRESHOLD = _env_int(['LOW_STOCK_THRESHOLD'], 10)

DEFAULT_UNITS = ['pcs', 'bag', 'bottle', 'pack', 'jerrycan']
DEFAULT_CATEGORIES = ['Food', 'NFI', 'Health', 'Beverages', 'General']

_smtp_init = _get_smtp_config()
MAIL_HOST = _smtp_init['host']
MAIL_PORT = _smtp_init['port']
MAIL_USER = _smtp_init['user']
MAIL_PASS = _smtp_init['password']
MAIL_FROM = _smtp_init['from_addr']
MAIL_FROM_NAME = _smtp_init['from_name']
MAIL_USE_TLS = _smtp_init['use_tls']

UPLOAD_DIR = os.path.join(BASE_DIR, 'generated_docs')
os.makedirs(UPLOAD_DIR, exist_ok=True)


# -------------------------------------------------------------------
# DB helpers
# -------------------------------------------------------------------
def get_conn():
    conn = sqlite3.connect(
        DB_PATH,
        timeout=15,
        detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    ddl = """
    PRAGMA foreign_keys = ON;

    CREATE TABLE IF NOT EXISTS sequences (
      name TEXT PRIMARY KEY,
      last INTEGER NOT NULL DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS items (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      sku TEXT NOT NULL UNIQUE,
      name TEXT NOT NULL,
      unit TEXT DEFAULT 'pcs',
      category TEXT,
      on_hand INTEGER DEFAULT 0,
      reorder_level INTEGER DEFAULT 0,
      price REAL DEFAULT NULL,
      carton_price REAL DEFAULT NULL,
      description TEXT,
      created_at DATETIME DEFAULT (datetime('now')),
      updated_at DATETIME DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS locations (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      code TEXT UNIQUE,
      name TEXT NOT NULL,
      type TEXT,
      capacity INTEGER DEFAULT NULL,
      description TEXT,
      notes TEXT,
      created_at DATETIME DEFAULT (datetime('now')),
      updated_at DATETIME DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS suppliers (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      code TEXT UNIQUE,
      name TEXT NOT NULL,
      contact_name TEXT,
      phone TEXT,
      email TEXT,
      address TEXT,
      notes TEXT,
      created_at DATETIME DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS users (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      username TEXT NOT NULL UNIQUE,
      full_name TEXT,
      email TEXT,
      password_hash TEXT,
      role TEXT DEFAULT 'user',
      is_active INTEGER DEFAULT 1,
      created_at DATETIME DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS receipts (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      receipt_no TEXT NOT NULL UNIQUE,
      grn_no TEXT DEFAULT NULL,
      order_ref TEXT DEFAULT NULL,
      supplier TEXT DEFAULT NULL,
      supplier_email TEXT DEFAULT NULL,
      po_no TEXT DEFAULT NULL,
      condition_status TEXT DEFAULT NULL,
      condition_notes TEXT DEFAULT NULL,
      received_by TEXT DEFAULT NULL,
      confirmed INTEGER DEFAULT 0,
      confirmed_at DATETIME DEFAULT NULL,
      document_path TEXT DEFAULT NULL,
      email_sent INTEGER DEFAULT 0,
      email_error TEXT DEFAULT NULL,
      created_at DATETIME DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS receipt_lines (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      receipt_id INTEGER NOT NULL,
      sku TEXT NOT NULL,
      qty REAL NOT NULL,
      unit TEXT DEFAULT 'pcs',
      location TEXT DEFAULT NULL,
      batch_id TEXT DEFAULT NULL,
      expiry TEXT DEFAULT NULL,
      created_at DATETIME DEFAULT (datetime('now')),
      FOREIGN KEY (receipt_id) REFERENCES receipts(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS drivers (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL,
      phone TEXT,
      license_no TEXT,
      created_at DATETIME DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS vehicles (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      reg_no TEXT NOT NULL UNIQUE,
      make_model TEXT,
      capacity TEXT,
      created_at DATETIME DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS deliveries (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      delivery_no TEXT NOT NULL UNIQUE,
      order_ref TEXT DEFAULT NULL,
      recipient TEXT DEFAULT NULL,
      recipient_phone TEXT DEFAULT NULL,
      recipient_email TEXT DEFAULT NULL,
      address TEXT,
      vehicle_id INTEGER DEFAULT NULL,
      vehicle_reg TEXT,
      driver_id INTEGER DEFAULT NULL,
      driver_name TEXT,
      driver_phone TEXT,
      remarks TEXT,
      created_by TEXT DEFAULT NULL,
      confirmed INTEGER DEFAULT 0,
      confirmed_at DATETIME DEFAULT NULL,
      document_path TEXT DEFAULT NULL,
      email_sent INTEGER DEFAULT 0,
      email_error TEXT DEFAULT NULL,
      created_at DATETIME DEFAULT (datetime('now')),
      updated_at DATETIME DEFAULT (datetime('now')),
      FOREIGN KEY (vehicle_id) REFERENCES vehicles(id) ON DELETE SET NULL,
      FOREIGN KEY (driver_id) REFERENCES drivers(id) ON DELETE SET NULL
    );

    CREATE TABLE IF NOT EXISTS delivery_lines (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      delivery_id INTEGER NOT NULL,
      item_sku TEXT NOT NULL,
      qty REAL NOT NULL,
      unit TEXT DEFAULT 'pcs',
      location_id INTEGER DEFAULT NULL,
      batch_no TEXT DEFAULT NULL,
      expiry TEXT DEFAULT NULL,
      line_notes TEXT DEFAULT NULL,
      created_at DATETIME DEFAULT (datetime('now')),
      FOREIGN KEY (delivery_id) REFERENCES deliveries(id) ON DELETE CASCADE,
      FOREIGN KEY (location_id) REFERENCES locations(id) ON DELETE SET NULL
    );

    CREATE TABLE IF NOT EXISTS stock_ledger (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      sku TEXT DEFAULT NULL,
      item_sku TEXT DEFAULT NULL,
      qty REAL NOT NULL,
      txn_type TEXT NOT NULL,
      location_id INTEGER DEFAULT NULL,
      from_location_id INTEGER DEFAULT NULL,
      to_location_id INTEGER DEFAULT NULL,
      reference TEXT DEFAULT NULL,
      batch_no TEXT DEFAULT NULL,
      created_by TEXT DEFAULT NULL,
      when_ts DATETIME DEFAULT (datetime('now')),
      notes TEXT,
      FOREIGN KEY (from_location_id) REFERENCES locations(id) ON DELETE SET NULL,
      FOREIGN KEY (to_location_id) REFERENCES locations(id) ON DELETE SET NULL
    );
    """
    conn = get_conn()
    try:
        conn.executescript(ddl)
        conn.commit()
    finally:
        conn.close()


init_db()


def ensure_columns(table, columns):
    """Add any missing columns to an existing table (simple migration for upgrades)."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f"PRAGMA table_info({table})")
        existing = {row['name'] for row in cur.fetchall()}
        for col, decl in columns.items():
            if col not in existing:
                cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
        conn.commit()
    finally:
        conn.close()


ensure_columns('deliveries', {
    'recipient_phone': 'TEXT',
    'recipient_email': 'TEXT',
    'vehicle_id': 'INTEGER',
    'driver_id': 'INTEGER',
    'driver_phone': 'TEXT',
    'confirmed': 'INTEGER DEFAULT 0',
    'confirmed_at': 'DATETIME',
    'document_path': 'TEXT',
    'email_sent': 'INTEGER DEFAULT 0',
    'email_error': 'TEXT',
})


# -------------------------------------------------------------------
# Sequence-based GRN / Order Ref / Delivery No generators
# -------------------------------------------------------------------
def next_sequence(name):
    """Atomically bump and return the next integer in a named sequence."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("BEGIN IMMEDIATE")
        cur.execute("SELECT last FROM sequences WHERE name = ?", (name,))
        row = cur.fetchone()
        if row is None:
            val = 1
            cur.execute("INSERT INTO sequences (name, last) VALUES (?, ?)", (name, val))
        else:
            val = int(row['last']) + 1
            cur.execute("UPDATE sequences SET last = ? WHERE name = ?", (val, name))
        conn.commit()
        return val
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def generate_grn_no():
    seq = next_sequence('grn')
    return f"GRN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{seq:04d}"


def generate_order_ref():
    seq = next_sequence('order_ref')
    return f"ORD-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{seq:04d}"


def generate_delivery_no():
    seq = next_sequence('delivery_no')
    return f"DN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{seq:04d}"


# -------------------------------------------------------------------
# PDF generation helpers
# -------------------------------------------------------------------
def _fmt_qty(val):
    try:
        num = float(val or 0)
        return str(int(num)) if num.is_integer() else f"{num:g}"
    except (TypeError, ValueError):
        return str(val or '0')


def _fit_text(c, text, font_name, font_size, max_width):
    text = str(text or '')
    if c.stringWidth(text, font_name, font_size) <= max_width:
        return text
    ellipsis = '...'
    while text and c.stringWidth(text + ellipsis, font_name, font_size) > max_width:
        text = text[:-1]
    return text + ellipsis


def _safe_pdf_path(doc_no):
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    safe_no = re.sub(r'[^A-Za-z0-9._-]+', '_', str(doc_no or 'document'))
    return os.path.join(UPLOAD_DIR, f"{safe_no}.pdf")


def generate_pdf_for_receipt(
    grn_no, order_ref, supplier, supplier_email, condition, condition_notes, lines
):
    path = _safe_pdf_path(grn_no)
    c = canvas.Canvas(path, pagesize=A4)
    width, height = A4
    left = 40
    right = width - 40
    now_str = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')

    def draw_header():
        c.setFont("Helvetica-Bold", 14)
        c.drawString(left, height - 48, f"Goods Received Note {grn_no or ''}")
        c.setFont("Helvetica", 10)
        c.drawString(left, height - 66, f"Date: {now_str}")
        c.drawString(left, height - 81, f"Order Ref: {order_ref or ''}")
        c.drawString(left, height - 96, _fit_text(c, f"Supplier: {supplier or ''}", "Helvetica", 10, right - left))
        c.drawString(left, height - 111, _fit_text(c, f"Supplier Email: {supplier_email or ''}", "Helvetica", 10, right - left))
        c.drawString(left, height - 126, f"Condition: {condition or 'good'}")
        if condition_notes:
            c.drawString(left, height - 141, _fit_text(c, f"Notes: {condition_notes}", "Helvetica", 10, right - left))

    def draw_table_header(y_pos):
        c.setFillColor(colors.HexColor("#f2f2f2"))
        c.rect(left, y_pos - 6, right - left, 20, stroke=0, fill=1)
        c.setFillColor(colors.black)
        c.setFont("Helvetica-Bold", 9.5)
        c.drawString(left + 4, y_pos, "SKU")
        c.drawRightString(255, y_pos, "Qty")
        c.drawString(270, y_pos, "Unit")
        c.drawString(330, y_pos, "Location")
        c.drawString(450, y_pos, "Batch")
        c.setStrokeColor(colors.HexColor("#999999"))
        c.line(left, y_pos - 6, right, y_pos - 6)
        return y_pos - 22

    draw_header()
    y = draw_table_header(height - 168)
    c.setStrokeColor(colors.HexColor("#e5e5e5"))

    for ln in (lines or []):
        if y < 60:
            c.showPage()
            draw_header()
            y = draw_table_header(height - 168)
            c.setStrokeColor(colors.HexColor("#e5e5e5"))

        sku = ln.get('sku') or ln.get('item_sku') or ''
        qty = _fmt_qty(ln.get('qty'))
        unit = ln.get('unit') or ''
        location = ln.get('location') or '—'
        batch = ln.get('batch_id') or ln.get('batch_no') or '—'

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.black)
        c.drawString(left + 4, y, _fit_text(c, sku, "Helvetica", 9, 155))
        c.drawRightString(255, y, _fit_text(c, qty, "Helvetica", 9, 50))
        c.drawString(270, y, _fit_text(c, unit, "Helvetica", 9, 52))
        c.drawString(330, y, _fit_text(c, location, "Helvetica", 9, 112))
        c.drawString(450, y, _fit_text(c, batch, "Helvetica", 9, right - 450))
        c.line(left, y - 6, right, y - 6)
        y -= 18

    c.save()
    return path


def generate_pdf_for_delivery(
    delivery_no, order_ref, recipient, recipient_phone, recipient_email,
    address, driver_name, driver_phone, vehicle_reg, remarks, lines,
    prepared_by='web'
):
    path = _safe_pdf_path(delivery_no)
    c = canvas.Canvas(path, pagesize=A4)
    width, height = A4
    left = 40
    right = width - 40
    now_str = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')

    def draw_header():
        c.setFont("Helvetica-Bold", 15)
        c.drawString(left, height - 48, "Busia County Warehouse")
        c.setFont("Helvetica", 10)
        c.drawString(left, height - 66, f"Delivery Note: {delivery_no or ''}")
        c.drawString(left, height - 80, f"Order / PO Ref: {order_ref or ''}")

        c.setFont("Helvetica", 9)
        c.drawRightString(right, height - 48, f"Date: {now_str}")
        c.drawRightString(right, height - 62, _fit_text(c, f"Recipient: {recipient or ''}", "Helvetica", 9, 250))
        if recipient_phone:
            c.drawRightString(right, height - 75, f"Phone: {recipient_phone}")
        if recipient_email:
            c.drawRightString(right, height - 88, _fit_text(c, f"Email: {recipient_email}", "Helvetica", 9, 250))
        if address:
            c.drawRightString(right, height - 101, _fit_text(c, f"Address: {address}", "Helvetica", 9, 250))

        c.setStrokeColor(colors.HexColor("#cccccc"))
        c.line(left, height - 116, right, height - 116)

    def draw_table_header(y_pos):
        c.setFillColor(colors.HexColor("#f2f2f2"))
        c.rect(left, y_pos - 6, right - left, 20, stroke=0, fill=1)
        c.setFillColor(colors.black)
        c.setFont("Helvetica-Bold", 9)
        c.drawString(left + 4, y_pos, "SKU")
        c.drawString(130, y_pos, "Description")
        c.drawString(308, y_pos, "Batch")
        c.drawRightString(442, y_pos, "Qty")
        c.drawString(456, y_pos, "Location")
        c.setStrokeColor(colors.HexColor("#999999"))
        c.line(left, y_pos - 6, right, y_pos - 6)
        return y_pos - 22

    draw_header()
    y = draw_table_header(height - 140)
    c.setStrokeColor(colors.HexColor("#e5e5e5"))

    for ln in (lines or []):
        if y < 120:
            c.showPage()
            draw_header()
            y = draw_table_header(height - 140)
            c.setStrokeColor(colors.HexColor("#e5e5e5"))

        sku = ln.get('item_sku') or ln.get('sku') or ''
        name = ln.get('name') or sku
        batch = ln.get('batch_no') or ln.get('batch_id') or '—'
        qty_display = f"{_fmt_qty(ln.get('qty'))} {ln.get('unit') or ''}".strip()
        location = ln.get('location') or '—'

        c.setFont("Helvetica", 8.5)
        c.setFillColor(colors.black)
        c.drawString(left + 4, y, _fit_text(c, sku, "Helvetica", 8.5, 82))
        c.drawString(130, y, _fit_text(c, name, "Helvetica", 8.5, 172))
        c.drawString(308, y, _fit_text(c, batch, "Helvetica", 8.5, 76))
        c.drawRightString(442, y, _fit_text(c, qty_display, "Helvetica", 8.5, 58))
        c.drawString(456, y, _fit_text(c, location, "Helvetica", 8.5, right - 456))
        c.line(left, y - 6, right, y - 6)
        y -= 18

    y -= 16
    if y < 110:
        c.showPage()
        y = height - 60

    c.setFont("Helvetica", 9)
    driver_display = driver_name or '—'
    if driver_name and driver_phone:
        driver_display = f"{driver_name} ({driver_phone})"
    elif not driver_name and driver_phone:
        driver_display = driver_phone

    c.drawString(left, y, _fit_text(c, f"Driver: {driver_display}", "Helvetica", 9, 250))
    c.drawString(300, y, _fit_text(c, f"Vehicle: {vehicle_reg or '—'}", "Helvetica", 9, right - 300))
    y -= 18

    if remarks:
        c.drawString(left, y, _fit_text(c, f"Remarks: {remarks}", "Helvetica", 9, right - left))
        y -= 18

    c.drawString(left, y, f"Prepared by: {prepared_by or 'web'}")
    y -= 30
    c.drawString(left, y, "Recipient signature: __________________________     Date: _________________")

    c.save()
    return path


# -------------------------------------------------------------------
# Email helpers
# -------------------------------------------------------------------
_EMAIL_STATUS_TABLES = {'receipts', 'deliveries'}


def _update_email_status(table, row_id, sent, error):
    if table not in _EMAIL_STATUS_TABLES or row_id is None:
        return
    conn = get_conn()
    try:
        conn.execute(
            f"UPDATE {table} SET email_sent = ?, email_error = ? WHERE id = ?",
            (1 if sent else 0, error, row_id)
        )
        conn.commit()
    except Exception:
        app.logger.exception("Failed to update email status on %s id=%s", table, row_id)
    finally:
        conn.close()


def _queue_document_email(table, row_id, to_email, subject, body, pdf_path, doc_label):
    if not to_email:
        return False

    if not pdf_path or not os.path.isfile(pdf_path):
        err = f"PDF file missing for {doc_label}"
        app.logger.warning("Skipping email for %s: %s", doc_label, err)
        _update_email_status(table, row_id, False, err)
        return False

    cfg = _get_smtp_config()
    if not cfg['host']:
        err = "Mail server is not configured (set BUSIA_SMTP_HOST in .env)"
        app.logger.warning("Skipping email for %s: %s", doc_label, err)
        _update_email_status(table, row_id, False, err)
        return False

    if cfg['user'] and not cfg['password']:
        err = "SMTP password is missing (set BUSIA_SMTP_PASS in .env)"
        app.logger.warning("Skipping email for %s: %s", doc_label, err)
        _update_email_status(table, row_id, False, err)
        return False

    def _send():
        error = None
        try:
            msg = EmailMessage()
            msg['Subject'] = subject
            msg['From'] = _format_sender(cfg['from_addr'], cfg['from_name'])
            msg['To'] = to_email
            msg.set_content(body)

            with open(pdf_path, 'rb') as f:
                msg.add_attachment(
                    f.read(),
                    maintype='application',
                    subtype='pdf',
                    filename=os.path.basename(pdf_path)
                )

            context = ssl.create_default_context()
            if cfg['port'] == 465 or not cfg['use_tls']:
                with smtplib.SMTP_SSL(cfg['host'], cfg['port'], timeout=20, context=context) as server:
                    if cfg['user'] and cfg['password']:
                        server.login(cfg['user'], cfg['password'])
                    server.send_message(msg)
            else:
                with smtplib.SMTP(cfg['host'], cfg['port'], timeout=20) as server:
                    server.ehlo()
                    server.starttls(context=context)
                    server.ehlo()
                    if cfg['user'] and cfg['password']:
                        server.login(cfg['user'], cfg['password'])
                    server.send_message(msg)

            app.logger.info("Emailed %s to %s", doc_label, to_email)
        except Exception as exc:
            error = str(exc)
            app.logger.exception("Failed to email %s to %s", doc_label, to_email)

        _update_email_status(table, row_id, error is None, error)

    threading.Thread(target=_send, daemon=True).start()
    return True


def send_receipt_email(to_email, grn_no, order_ref, pdf_path, receipt_id=None):
    """Queue the GRN receipt PDF to the supplier and record success/failure."""
    cfg = _get_smtp_config()
    body = (
        f"Dear Supplier,\n\n"
        f"We confirm receipt of goods for GRN {grn_no} (Order {order_ref}).\n"
        f"Please find the goods received note attached for your records.\n\n"
        f"Regards,\n{cfg['from_name']}"
    )
    return _queue_document_email(
        table='receipts',
        row_id=receipt_id,
        to_email=to_email,
        subject=f"Goods Received Confirmation {grn_no}",
        body=body,
        pdf_path=pdf_path,
        doc_label=f"receipt {grn_no}",
    )


def send_delivery_email(to_email, delivery_no, order_ref, pdf_path, delivery_id=None):
    """Queue the delivery note PDF to the recipient and record success/failure."""
    cfg = _get_smtp_config()
    body = (
        f"Dear Recipient,\n\n"
        f"Please find attached Delivery Note {delivery_no} (Order {order_ref}) "
        f"for the goods dispatched to you.\n\n"
        f"Regards,\n{cfg['from_name']}"
    )
    return _queue_document_email(
        table='deliveries',
        row_id=delivery_id,
        to_email=to_email,
        subject=f"Delivery Note {delivery_no}",
        body=body,
        pdf_path=pdf_path,
        doc_label=f"delivery note {delivery_no}",
    )




# -------------------------------------------------------------------
# Dashboard / index
# -------------------------------------------------------------------
from datetime import datetime, timedelta, timezone


def _build_dashboard_data(alert_limit=10, recent_limit=8, trend_days=30):
    """Collects all KPI, alert, movement, and chart data for / and /api/dashboard."""
    threshold = float(globals().get('LOW_STOCK_THRESHOLD', 5))
    today_utc = datetime.now(timezone.utc).date()
    start_date = today_utc - timedelta(days=trend_days - 1)
    start_str = start_date.isoformat()

    items_raw = []
    processed_items = []
    low_alerts_all = []
    recent_movements = []
    category_totals = {}
    daily_map = {
        (start_date + timedelta(days=i)).isoformat(): {
            'date': (start_date + timedelta(days=i)).isoformat(),
            'label': (start_date + timedelta(days=i)).strftime('%b %d'),
            'qty_in': 0.0,
            'qty_out': 0.0,
            'count': 0,
        }
        for i in range(trend_days)
    }

    healthy_count = 0
    low_only_count = 0
    out_of_stock_count = 0
    total_units = 0.0

    conn = get_conn()
    try:
        cur = conn.cursor()

        # 1. Load items
        cur.execute("""
            SELECT sku,
                   name,
                   COALESCE(NULLIF(unit, ''), 'pcs') AS unit,
                   COALESCE(NULLIF(TRIM(category), ''), 'Uncategorized') AS category,
                   COALESCE(on_hand, 0) AS on_hand,
                   COALESCE(reorder_level, ?) AS reorder_level
            FROM items
            ORDER BY name ASC, sku ASC
        """, (threshold,))

        for r in cur.fetchall():
            on_hand = float(r['on_hand'] or 0)
            reorder_level = float(r['reorder_level'] if r['reorder_level'] is not None else threshold)
            if not math.isfinite(on_hand):
                on_hand = 0.0
            if not math.isfinite(reorder_level):
                reorder_level = threshold

            total_units += on_hand
            sku = r['sku'] or ''
            name = r['name'] or sku
            unit = r['unit'] or 'pcs'
            category = r['category'] or 'Uncategorized'

            if on_hand <= 0:
                stock_status = 'out'
                out_of_stock_count += 1
            elif on_hand <= reorder_level:
                stock_status = 'low'
                low_only_count += 1
            else:
                stock_status = 'healthy'
                healthy_count += 1

            pct = 0
            if on_hand > 0:
                pct = min(100, max(6, round((on_hand / reorder_level) * 100))) if reorder_level > 0 else 100

            item_dict = {
                'sku': sku,
                'name': name,
                'unit': unit,
                'category': category,
                'on_hand': int(on_hand) if on_hand.is_integer() else round(on_hand, 2),
                'on_hand_display': _fmt_qty(on_hand),
                'reorder_level': int(reorder_level) if reorder_level.is_integer() else round(reorder_level, 2),
                'reorder_display': _fmt_qty(reorder_level),
                'deficit': round(reorder_level - on_hand, 2),
                'status': stock_status,
                'pct': pct,
            }
            items_raw.append(item_dict)
            processed_items.append(item_dict)

            if stock_status in ('out', 'low'):
                low_alerts_all.append(item_dict)

            cat_entry = category_totals.setdefault(category, {'name': category, 'units': 0.0, 'skus': 0})
            cat_entry['units'] += max(0.0, on_hand)
            cat_entry['skus'] += 1

        # Most urgent reorder alerts first (out of stock, then largest deficit)
        low_alerts_all.sort(
            key=lambda x: (0 if x['status'] == 'out' else 1, -x['deficit'], x['on_hand'], x['name'].lower())
        )

        # 2. Inspect live stock_ledger schema dynamically
        sl_cols = _get_table_columns(cur, 'stock_ledger')
        ts_expr = (
            "sl.when_ts" if 'when_ts' in sl_cols
            else ("sl.created_at" if 'created_at' in sl_cols else "''")
        )
        type_expr = (
            "COALESCE(sl.txn_type, '')" if 'txn_type' in sl_cols
            else ("COALESCE(sl.movement_type, '')" if 'movement_type' in sl_cols else "''")
        )

        if 'sku' in sl_cols and 'item_sku' in sl_cols:
            sku_expr = "COALESCE(NULLIF(sl.sku, ''), NULLIF(sl.item_sku, ''), '')"
        elif 'item_sku' in sl_cols:
            sku_expr = "COALESCE(sl.item_sku, '')"
        elif 'sku' in sl_cols:
            sku_expr = "COALESCE(sl.sku, '')"
        else:
            sku_expr = "''"

        ref_expr = "COALESCE(sl.reference, '')" if 'reference' in sl_cols else "''"
        user_expr = "COALESCE(sl.created_by, '')" if 'created_by' in sl_cols else "''"

        # 3. Daily movement flow (last 30 days, excludes TRANSFER from in/out unit sums)
        if 'qty' in sl_cols and ('when_ts' in sl_cols or 'created_at' in sl_cols):
            cur.execute(f"""
                SELECT substr({ts_expr}, 1, 10) AS day,
                       SUM(CASE WHEN UPPER({type_expr}) <> 'TRANSFER' AND COALESCE(sl.qty, 0) > 0
                                THEN COALESCE(sl.qty, 0) ELSE 0 END) AS qty_in,
                       SUM(CASE WHEN UPPER({type_expr}) <> 'TRANSFER' AND COALESCE(sl.qty, 0) < 0
                                THEN ABS(COALESCE(sl.qty, 0)) ELSE 0 END) AS qty_out,
                       COUNT(1) AS txn_count
                FROM stock_ledger sl
                WHERE substr({ts_expr}, 1, 10) >= ?
                GROUP BY day
                ORDER BY day ASC
            """, (start_str,))
            for r in cur.fetchall():
                day_key = str(r['day'] or '')[:10]
                if day_key in daily_map:
                    daily_map[day_key]['qty_in'] = round(float(r['qty_in'] or 0), 2)
                    daily_map[day_key]['qty_out'] = round(float(r['qty_out'] or 0), 2)
                    daily_map[day_key]['count'] = int(r['txn_count'] or 0)

        # 4. Recent movements feed
        order_parts = []
        if 'when_ts' in sl_cols or 'created_at' in sl_cols:
            order_parts.append(f"{ts_expr} DESC")
        if 'id' in sl_cols:
            order_parts.append("sl.id DESC")
        order_sql = ("ORDER BY " + ", ".join(order_parts)) if order_parts else ""

        cur.execute(f"""
            SELECT {ts_expr} AS ts,
                   {sku_expr} AS sku,
                   COALESCE(NULLIF(i.name, ''), '') AS item_name,
                   COALESCE(NULLIF(i.unit, ''), '') AS unit,
                   sl.qty AS qty,
                   {type_expr} AS txn_type,
                   {ref_expr} AS reference,
                   {user_expr} AS username
            FROM stock_ledger sl
            LEFT JOIN items i ON i.sku = {sku_expr}
            {order_sql}
            LIMIT ?
        """, (recent_limit,))

        for r in cur.fetchall():
            q_num = float(r['qty'] or 0)
            q_body = _fmt_qty(q_num)
            qty_display = f"+{q_body}" if q_num > 0 else q_body
            recent_movements.append({
                'ts': _fmt_ledger_ts(r['ts']),
                'sku': r['sku'] or '',
                'item_name': r['item_name'] or '',
                'unit': r['unit'] or '',
                'qty': int(q_num) if q_num.is_integer() else round(q_num, 2),
                'qty_display': qty_display,
                'txn_type': (r['txn_type'] or '').upper(),
                'reference': r['reference'] or '',
                'user': r['username'] or '',
            })

        # 5. Category & Top SKU distributions
        sorted_cats = sorted(category_totals.values(), key=lambda c: (-c['units'], -c['skus'], c['name'].lower()))
        if len(sorted_cats) > 7:
            head = sorted_cats[:6]
            tail = sorted_cats[6:]
            head.append({
                'name': 'Other',
                'units': round(sum(c['units'] for c in tail), 2),
                'skus': sum(c['skus'] for c in tail),
            })
            categories = head
        else:
            categories = sorted_cats

        for c in categories:
            u = float(c['units'])
            c['units'] = int(u) if u.is_integer() else round(u, 2)

        top_skus = [
            {'sku': it['sku'], 'name': it['name'], 'units': max(0, it['on_hand']), 'unit': it['unit']}
            for it in sorted(processed_items, key=lambda x: (-x['on_hand'], x['name'].lower()))[:7]
        ]

        daily_series = list(daily_map.values())
        last_7 = daily_series[-7:]
        movements_7d = sum(d['count'] for d in last_7)
        units_in_7d = round(sum(d['qty_in'] for d in last_7), 2)
        units_out_7d = round(sum(d['qty_out'] for d in last_7), 2)

        now_utc_str = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
        total_units_clean = int(total_units) if total_units.is_integer() else round(total_units, 2)

        dashboard = {
            # Backward-compatible keys
            'active_skus': len(processed_items),
            'units_on_hand': total_units_clean,
            'low_stock_alerts': len(low_alerts_all),
            'reorder_alerts': low_alerts_all[:alert_limit],
            'recent_movements': recent_movements,
            # Extended dashboard keys
            'low_alerts_total': len(low_alerts_all),
            'categories_count': len(category_totals),
            'stats': {
                'active_skus': len(processed_items),
                'units_on_hand': total_units_clean,
                'low_stock_alerts': len(low_alerts_all),
                'low_only': low_only_count,
                'out_of_stock': out_of_stock_count,
                'healthy': healthy_count,
                'movements_7d': movements_7d,
                'units_in_7d': int(units_in_7d) if units_in_7d.is_integer() else units_in_7d,
                'units_out_7d': int(units_out_7d) if units_out_7d.is_integer() else units_out_7d,
                'recent_movements': len(recent_movements),
            },
            'health': {
                'healthy': healthy_count,
                'low': low_only_count,
                'out': out_of_stock_count,
                'total': len(processed_items),
            },
            'daily_series': daily_series,
            'categories': categories,
            'top_skus': top_skus,
            'updated_at': now_utc_str,
        }
        return dashboard, items_raw, low_alerts_all
    finally:
        conn.close()


@app.route('/', methods=['GET'])
def index():
    try:
        dashboard, items, low_alerts = _build_dashboard_data(alert_limit=8, recent_limit=8, trend_days=30)
    except Exception:
        app.logger.exception("index() failed")
        now_utc_str = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
        items, low_alerts = [], []
        dashboard = {
            'active_skus': 0,
            'units_on_hand': 0,
            'low_stock_alerts': 0,
            'reorder_alerts': [],
            'recent_movements': [],
            'low_alerts_total': 0,
            'categories_count': 0,
            'stats': {
                'active_skus': 0, 'units_on_hand': 0, 'low_stock_alerts': 0,
                'low_only': 0, 'out_of_stock': 0, 'healthy': 0,
                'movements_7d': 0, 'units_in_7d': 0, 'units_out_7d': 0, 'recent_movements': 0,
            },
            'health': {'healthy': 0, 'low': 0, 'out': 0, 'total': 0},
            'daily_series': [],
            'categories': [],
            'top_skus': [],
            'updated_at': now_utc_str,
        }

    return render_template(
        'index.html',
        items=items,
        low_alerts=dashboard['reorder_alerts'],
        recent_movements=dashboard['recent_movements'],
        stats=dashboard['stats'],
        dashboard=dashboard,
        now=dashboard['updated_at'],
        user=session.get('username'),
        csrf_token=generate_csrf()
    )


@app.route('/api/dashboard', methods=['GET'])
def api_dashboard():
    try:
        dashboard, _, _ = _build_dashboard_data(alert_limit=10, recent_limit=8, trend_days=30)
        return jsonify(dashboard), 200
    except Exception:
        app.logger.exception("api_dashboard failed")
        return jsonify({
            'status': 'error',
            'message': 'Server error fetching dashboard.',
            'reorder_alerts': [],
            'recent_movements': [],
        }), 500




# @app.route('/')
# def index():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             SELECT sku, name, unit, category,
#                    COALESCE(on_hand, 0) AS on_hand,
#                    COALESCE(reorder_level, ?) AS reorder_level
#             FROM items
#             ORDER BY name ASC
#         """, (LOW_STOCK_THRESHOLD,))
#         items = [dict(r) for r in cur.fetchall()]

#         cur.execute("""
#             SELECT when_ts AS `when`, sku, qty, txn_type
#             FROM stock_ledger
#             ORDER BY when_ts DESC
#             LIMIT 5
#         """)
#         recent_movements = [dict(r) for r in cur.fetchall()]
#     except Exception:
#         app.logger.exception("index() failed")
#         items, recent_movements = [], []
#     finally:
#         conn.close()

#     low_alerts = [it for it in items if it['on_hand'] <= it['reorder_level']]
#     stats = {
#         'active_skus': len(items),
#         'units_on_hand': sum(it['on_hand'] for it in items),
#         'recent_movements': len(recent_movements),
#     }

#     return render_template(
#         'index.html', items=items, user=session.get('username'),
#         low_alerts=low_alerts, recent_movements=recent_movements,
#         stats=stats, now=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
#         # stats=stats, now=datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')
#     )


# @app.route('/api/dashboard', methods=['GET'])
# def api_dashboard():
#     conn = get_conn()
#     payload = {'active_skus': 0, 'units_on_hand': 0, 'low_stock_alerts': 0,
#                'reorder_alerts': [], 'recent_movements': []}
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT COUNT(DISTINCT sku) AS n FROM items")
#         payload['active_skus'] = cur.fetchone()['n']

#         cur.execute("SELECT COALESCE(SUM(on_hand),0) AS n FROM items")
#         payload['units_on_hand'] = cur.fetchone()['n']

#         cur.execute("""
#             SELECT sku, name, unit, category, on_hand,
#                    COALESCE(reorder_level, ?) AS reorder_level
#             FROM items
#             WHERE on_hand <= COALESCE(reorder_level, ?)
#             ORDER BY (COALESCE(reorder_level, ?) - on_hand) DESC
#             LIMIT 10
#         """, (LOW_STOCK_THRESHOLD, LOW_STOCK_THRESHOLD, LOW_STOCK_THRESHOLD))
#         alerts = [dict(r) for r in cur.fetchall()]
#         payload['reorder_alerts'] = alerts
#         payload['low_stock_alerts'] = len(alerts)

#         cur.execute("""
#             SELECT when_ts AS ts, sku, qty, txn_type, created_by AS user
#             FROM stock_ledger ORDER BY when_ts DESC LIMIT 10
#         """)
#         payload['recent_movements'] = [dict(r) for r in cur.fetchall()]
#         return jsonify(payload), 200
#     except Exception:
#         app.logger.exception("api_dashboard failed")
#         return jsonify({'status': 'error', 'message': 'Server error fetching dashboard',
#                          'reorder_alerts': [], 'recent_movements': []}), 500
#     finally:
#         conn.close()


# -------------------------------------------------------------------
# Items
# -------------------------------------------------------------------
import csv
import io
import math
import re
import sqlite3
from flask import (
    abort, flash, jsonify, make_response, redirect,
    render_template, request, session, url_for
)

SKU_RE = re.compile(r'^[A-Za-z0-9_-]+$')
ALLOWED_ITEM_SORTS = {
    'name': 'ORDER BY LOWER(name) ASC, LOWER(sku) ASC',
    'sku': 'ORDER BY LOWER(sku) ASC',
    'stock_asc': 'ORDER BY COALESCE(on_hand, 0) ASC, LOWER(name) ASC',
    'stock_desc': 'ORDER BY COALESCE(on_hand, 0) DESC, LOWER(name) ASC',
    'category': 'ORDER BY LOWER(COALESCE(NULLIF(TRIM(category), \'\'), \'zzzz\')) ASC, LOWER(name) ASC',
}


def parse_reorder_level(val):
    """
    Returns None if blank, or a non-negative int/float.
    Raises ValueError on negative, boolean, NaN/inf, or non-numeric input.
    """
    if val is None:
        return None
    if isinstance(val, bool):
        raise ValueError('Reorder level must be a non-negative number.')
    s = str(val).strip()
    if s == '':
        return None
    try:
        num = float(s)
    except (TypeError, ValueError):
        raise ValueError('Reorder level must be a non-negative number.')
    if not math.isfinite(num) or num < 0:
        raise ValueError('Reorder level must be 0 or greater.')
    return int(num) if num.is_integer() else round(num, 2)


def _csv_safe(value):
    """Prevents spreadsheet formula injection when opening CSVs in Excel."""
    if value is None:
        return ''
    if isinstance(value, (int, float)):
        return value
    s = str(value)
    if s and s[0] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + s
    return s


def _classify_item(row_dict, threshold):
    on_hand = float(row_dict.get('on_hand') or 0)
    raw_reorder = row_dict.get('reorder_level')
    reorder_level = float(raw_reorder if raw_reorder is not None else threshold)
    if not math.isfinite(on_hand):
        on_hand = 0.0
    if not math.isfinite(reorder_level):
        reorder_level = threshold

    if on_hand <= 0:
        status = 'out'
    elif on_hand <= reorder_level:
        status = 'low'
    else:
        status = 'healthy'

    pct = 0
    if on_hand > 0:
        pct = min(100, max(6, round((on_hand / reorder_level) * 100))) if reorder_level > 0 else 100

    sku = row_dict.get('sku') or ''
    name = row_dict.get('name') or sku
    unit = row_dict.get('unit') or 'pcs'
    category = (row_dict.get('category') or '').strip()

    return {
        'sku': sku,
        'name': name,
        'unit': unit,
        'category': category,
        'on_hand': int(on_hand) if on_hand.is_integer() else round(on_hand, 2),
        'on_hand_display': _fmt_qty(on_hand),
        'reorder_level': int(reorder_level) if reorder_level.is_integer() else round(reorder_level, 2),
        'reorder_display': _fmt_qty(reorder_level),
        'has_custom_reorder': raw_reorder is not None,
        'deficit': round(reorder_level - on_hand, 2),
        'status': status,
        'pct': pct,
    }


def _query_items_filtered(cur, q='', category='', status='', sort='name'):
    threshold = float(globals().get('LOW_STOCK_THRESHOLD', 5))
    order_sql = ALLOWED_ITEM_SORTS.get(sort, ALLOWED_ITEM_SORTS['name'])

    sql = """
        SELECT sku,
               name,
               COALESCE(NULLIF(unit, ''), 'pcs') AS unit,
               COALESCE(TRIM(category), '') AS category,
               COALESCE(on_hand, 0) AS on_hand,
               COALESCE(reorder_level, ?) AS reorder_level
        FROM items
    """
    params = [threshold]
    clauses = []

    if category:
        if category.lower() == 'uncategorized':
            clauses.append("(category IS NULL OR TRIM(category) = '')")
        else:
            clauses.append("LOWER(TRIM(category)) = LOWER(?)")
            params.append(category)

    if q:
        clauses.append("(sku LIKE ? OR name LIKE ? OR COALESCE(category, '') LIKE ?)")
        like_q = f"%{q}%"
        params.extend([like_q, like_q, like_q])

    if status == 'out':
        clauses.append("COALESCE(on_hand, 0) <= 0")
    elif status == 'low':
        clauses.append("COALESCE(on_hand, 0) > 0 AND COALESCE(on_hand, 0) <= COALESCE(reorder_level, ?)")
        params.append(threshold)
    elif status == 'alert':
        clauses.append("COALESCE(on_hand, 0) <= COALESCE(reorder_level, ?)")
        params.append(threshold)
    elif status == 'healthy':
        clauses.append("COALESCE(on_hand, 0) > 0 AND COALESCE(on_hand, 0) > COALESCE(reorder_level, ?)")
        params.append(threshold)

    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += f" {order_sql}"

    cur.execute(sql, params)
    items_list = [_classify_item(dict(r), threshold) for r in cur.fetchall()]
    low_alerts = [it for it in items_list if it['status'] in ('out', 'low')]
    low_alerts.sort(
        key=lambda x: (0 if x['status'] == 'out' else 1, -x['deficit'], x['on_hand'], x['name'].lower())
    )
    return items_list, low_alerts, threshold


def _fetch_recent_ledger_rows(cur, limit=10, sku=None):
    """Schema-safe fetch for recent stock_ledger entries with item & location names."""
    sl_cols = _get_table_columns(cur, 'stock_ledger')
    loc_cols = _get_table_columns(cur, 'locations')

    ts_expr = (
        "sl.when_ts" if 'when_ts' in sl_cols
        else ("sl.created_at" if 'created_at' in sl_cols else "''")
    )
    type_expr = (
        "COALESCE(sl.txn_type, '')" if 'txn_type' in sl_cols
        else ("COALESCE(sl.movement_type, '')" if 'movement_type' in sl_cols else "''")
    )

    if 'sku' in sl_cols and 'item_sku' in sl_cols:
        sku_expr = "COALESCE(NULLIF(sl.sku, ''), NULLIF(sl.item_sku, ''), '')"
    elif 'item_sku' in sl_cols:
        sku_expr = "COALESCE(sl.item_sku, '')"
    elif 'sku' in sl_cols:
        sku_expr = "COALESCE(sl.sku, '')"
    else:
        sku_expr = "''"

    if 'batch_no' in sl_cols and 'batch_id' in sl_cols:
        batch_expr = "COALESCE(NULLIF(sl.batch_no, ''), NULLIF(sl.batch_id, ''), '')"
    elif 'batch_no' in sl_cols:
        batch_expr = "COALESCE(sl.batch_no, '')"
    elif 'batch_id' in sl_cols:
        batch_expr = "COALESCE(sl.batch_id, '')"
    else:
        batch_expr = "''"

    ref_expr = "COALESCE(sl.reference, '')" if 'reference' in sl_cols else "''"
    user_expr = "COALESCE(sl.created_by, '')" if 'created_by' in sl_cols else "''"
    notes_expr = "COALESCE(sl.notes, '')" if 'notes' in sl_cols else "''"

    def _loc_label(alias):
        if 'code' in loc_cols:
            return f"COALESCE(NULLIF({alias}.name, ''), NULLIF({alias}.code, ''), '')"
        return f"COALESCE({alias}.name, '')"

    joins = [f"LEFT JOIN items i ON i.sku = {sku_expr}"]
    if 'location_id' in sl_cols:
        joins.append("LEFT JOIN locations l_main ON l_main.id = sl.location_id")
        loc_main_expr = _loc_label('l_main')
    else:
        loc_main_expr = "''"

    if 'from_location_id' in sl_cols:
        joins.append("LEFT JOIN locations l_from ON l_from.id = sl.from_location_id")
        loc_from_expr = _loc_label('l_from')
    else:
        loc_from_expr = "''"

    if 'to_location_id' in sl_cols:
        joins.append("LEFT JOIN locations l_to ON l_to.id = sl.to_location_id")
        loc_to_expr = _loc_label('l_to')
    else:
        loc_to_expr = "''"

    where_sql = ""
    params = []
    if sku:
        if 'sku' in sl_cols and 'item_sku' in sl_cols:
            where_sql = "WHERE (sl.sku = ? OR sl.item_sku = ?)"
            params.extend([sku, sku])
        elif 'item_sku' in sl_cols:
            where_sql = "WHERE sl.item_sku = ?"
            params.append(sku)
        else:
            where_sql = "WHERE sl.sku = ?"
            params.append(sku)

    order_parts = []
    if 'when_ts' in sl_cols or 'created_at' in sl_cols:
        order_parts.append(f"{ts_expr} DESC")
    if 'id' in sl_cols:
        order_parts.append("sl.id DESC")
    order_sql = ("ORDER BY " + ", ".join(order_parts)) if order_parts else ""

    cur.execute(f"""
        SELECT {ts_expr} AS ts,
               {type_expr} AS txn_type,
               {sku_expr} AS sku,
               COALESCE(NULLIF(i.name, ''), '') AS item_name,
               COALESCE(NULLIF(i.unit, ''), '') AS unit,
               sl.qty AS qty,
               {batch_expr} AS batch_no,
               {ref_expr} AS reference,
               {user_expr} AS username,
               {notes_expr} AS notes,
               {loc_main_expr} AS loc_main,
               {loc_from_expr} AS loc_from,
               {loc_to_expr} AS loc_to
        FROM stock_ledger sl
        {' '.join(joins)}
        {where_sql}
        {order_sql}
        LIMIT ?
    """, (*params, limit))

    out = []
    for r in cur.fetchall():
        q_num = float(r['qty'] or 0)
        q_body = _fmt_qty(q_num)
        qty_display = f"+{q_body}" if q_num > 0 else q_body

        loc_from = r['loc_from'] or ''
        loc_to = r['loc_to'] or ''
        loc_main = r['loc_main'] or ''
        if loc_from and loc_to and loc_from != loc_to:
            location_display = f"{loc_from} → {loc_to}"
        else:
            location_display = loc_main or loc_to or loc_from or ''

        out.append({
            'ts': _fmt_ledger_ts(r['ts']),
            'txn_type': (r['txn_type'] or '').upper(),
            'sku': r['sku'] or '',
            'item_name': r['item_name'] or '',
            'unit': r['unit'] or '',
            'qty': int(q_num) if q_num.is_integer() else round(q_num, 2),
            'qty_display': qty_display,
            'batch_no': r['batch_no'] or '',
            'location': location_display,
            'reference': r['reference'] or '',
            'username': r['username'] or '',
            'notes': r['notes'] or '',
        })
    return out


# -------------------------------------------------------------------
# GET /items — Master SKU Catalog
# -------------------------------------------------------------------
@app.route('/items', methods=['GET'])
def items():
    selected_category = _clean_str(request.args.get('category'))
    q = _clean_str(request.args.get('q'))
    status_filter = _clean_str(request.args.get('status')).lower()
    if status_filter not in ('', 'healthy', 'low', 'out', 'alert'):
        status_filter = ''
    sort_by = _clean_str(request.args.get('sort')).lower() or 'name'
    if sort_by not in ALLOWED_ITEM_SORTS:
        sort_by = 'name'

    default_cats = list(globals().get('DEFAULT_CATEGORIES') or [])
    default_units = list(globals().get('DEFAULT_UNITS') or ['pcs', 'kg', 'g', 'L', 'ml', 'box', 'bag', 'pack'])

    item_rows = []
    low_alerts = []
    recent_movements = []
    categories = []
    modal_categories = list(default_cats)
    total_skus = 0
    threshold = float(globals().get('LOW_STOCK_THRESHOLD', 5))
    stats = {
        'active_skus': 0,
        'total_skus': 0,
        'units_on_hand': 0,
        'units_on_hand_display': '0',
        'low_alerts': 0,
        'low_only': 0,
        'out_of_stock': 0,
        'healthy': 0,
        'recent_movements': 0,
    }

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(1) AS cnt FROM items")
        total_skus = int(cur.fetchone()['cnt'] or 0)

        item_rows, low_alerts, threshold = _query_items_filtered(
            cur, q=q, category=selected_category, status=status_filter, sort=sort_by
        )
        recent_movements = _fetch_recent_ledger_rows(cur, limit=8)

        cur.execute("""
            SELECT COALESCE(NULLIF(TRIM(category), ''), 'Uncategorized') AS category,
                   COUNT(1) AS cnt
            FROM items
            GROUP BY COALESCE(NULLIF(TRIM(category), ''), 'Uncategorized')
            ORDER BY LOWER(category) ASC
        """)
        db_cats = [{'name': r['category'], 'count': int(r['cnt'] or 0)} for r in cur.fetchall()]
        categories = db_cats or [{'name': c, 'count': ''} for c in default_cats]

        # Union of DB categories + defaults so New Item modal always keeps defaults
        seen_cats = set()
        merged_cats = []
        for cname in [c['name'] for c in db_cats if c['name'] != 'Uncategorized'] + default_cats:
            key = cname.strip().lower()
            if key and key not in seen_cats:
                seen_cats.add(key)
                merged_cats.append(cname.strip())
        modal_categories = sorted(merged_cats, key=lambda x: x.lower())

        total_units = sum(float(it['on_hand']) for it in item_rows)
        low_only = sum(1 for it in item_rows if it['status'] == 'low')
        out_count = sum(1 for it in item_rows if it['status'] == 'out')
        healthy_count = sum(1 for it in item_rows if it['status'] == 'healthy')

        stats = {
            'active_skus': len(item_rows),
            'total_skus': total_skus,
            'units_on_hand': int(total_units) if total_units.is_integer() else round(total_units, 2),
            'units_on_hand_display': _fmt_qty(total_units),
            'low_alerts': len(low_alerts),
            'low_only': low_only,
            'out_of_stock': out_count,
            'healthy': healthy_count,
            'recent_movements': len(recent_movements),
        }
    except Exception:
        app.logger.exception("Failed to load items catalog")
    finally:
        conn.close()

    return render_template(
        'items.html',
        items=item_rows,
        low_alerts=low_alerts,
        stats=stats,
        recent_movements=recent_movements,
        units=default_units,
        categories=categories,
        modal_categories=modal_categories,
        selected_category=selected_category,
        filters={
            'q': q,
            'category': selected_category,
            'status': status_filter,
            'sort': sort_by,
        },
        default_threshold=int(threshold) if threshold.is_integer() else threshold,
        user=session.get('username'),
        csrf_token=generate_csrf()
    )


# -------------------------------------------------------------------
# GET /export_items — Export matching (or all) items to Excel-friendly CSV
# -------------------------------------------------------------------
@app.route('/export_items', methods=['GET'])
def export_items():
    q = _clean_str(request.args.get('q'))
    category = _clean_str(request.args.get('category'))
    status_filter = _clean_str(request.args.get('status')).lower()
    if status_filter not in ('', 'healthy', 'low', 'out', 'alert'):
        status_filter = ''
    sort_by = _clean_str(request.args.get('sort')).lower() or 'name'
    if sort_by not in ALLOWED_ITEM_SORTS:
        sort_by = 'name'

    conn = get_conn()
    try:
        cur = conn.cursor()
        rows, _, _ = _query_items_filtered(
            cur, q=q, category=category, status=status_filter, sort=sort_by
        )

        si = io.StringIO()
        writer = csv.writer(si)
        writer.writerow(['SKU', 'Name', 'Unit', 'Category', 'On Hand', 'Reorder Level', 'Status'])
        for it in rows:
            writer.writerow([
                _csv_safe(it['sku']),
                _csv_safe(it['name']),
                _csv_safe(it['unit']),
                _csv_safe(it['category'] or 'Uncategorized'),
                it['on_hand'],
                it['reorder_level'],
                it['status'].upper(),
            ])

        csv_bytes = si.getvalue().encode('utf-8-sig')
        output = make_response(csv_bytes)
        output.headers['Content-Disposition'] = 'attachment; filename="items.csv"'
        output.headers['Content-Type'] = 'text/csv; charset=utf-8'
        return output
    except Exception:
        app.logger.exception("Failed to export items")
        flash('Failed to export items CSV.', 'danger')
        return redirect(url_for('items'))
    finally:
        conn.close()


# -------------------------------------------------------------------
# POST /api/items — Create a new SKU via JSON or form payload
# -------------------------------------------------------------------
@app.route('/api/items', methods=['POST'])
def api_create_item():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = request.form.to_dict() if request.form else None
    if not isinstance(data, dict) or not data:
        return jsonify({'status': 'error', 'message': 'Invalid or empty payload.'}), 400

    sku = _clean_str(data.get('sku'))
    name = _clean_str(data.get('name'))
    unit = _clean_str(data.get('unit')) or 'pcs'
    category = _clean_str(data.get('category'))

    if not sku or not name:
        return jsonify({'status': 'error', 'message': 'SKU and name are required.'}), 400
    if not SKU_RE.match(sku):
        return jsonify({
            'status': 'error',
            'message': 'SKU may only contain letters, numbers, hyphens, and underscores.'
        }), 400
    if sku.lower() == 'adjust':
        return jsonify({'status': 'error', 'message': '"adjust" is a reserved URL name. Choose another SKU.'}), 400
    if not unit:
        return jsonify({'status': 'error', 'message': 'Unit is required.'}), 400

    try:
        reorder_level = parse_reorder_level(data.get('reorder_level'))
    except ValueError as err:
        return jsonify({'status': 'error', 'message': str(err)}), 400

    threshold = float(globals().get('LOW_STOCK_THRESHOLD', 5))

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM items WHERE LOWER(sku) = LOWER(?)", (sku,))
        if cur.fetchone():
            return jsonify({'status': 'error', 'message': f"SKU '{sku}' already exists."}), 400

        cur.execute("""
            INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
            VALUES (?, ?, ?, ?, 0, ?, datetime('now'), datetime('now'))
        """, (sku, name, unit, category, reorder_level))
        conn.commit()

        item_payload = _classify_item({
            'sku': sku,
            'name': name,
            'unit': unit,
            'category': category,
            'on_hand': 0,
            'reorder_level': reorder_level,
        }, threshold)

        return jsonify({'status': 'ok', 'item': item_payload}), 201
    except sqlite3.IntegrityError:
        conn.rollback()
        return jsonify({'status': 'error', 'message': f"SKU '{sku}' already exists."}), 400
    except Exception:
        conn.rollback()
        app.logger.exception("Failed to create item")
        return jsonify({'status': 'error', 'message': 'Server error creating item.'}), 500
    finally:
        conn.close()


# -------------------------------------------------------------------
# POST /create_item — Non-AJAX form fallback
# -------------------------------------------------------------------
@app.route('/create_item', methods=['POST'])
def create_item():
    sku = _clean_str(request.form.get('sku'))
    name = _clean_str(request.form.get('name'))

    unit_select = _clean_str(request.form.get('unit_select'))
    unit = (
        _clean_str(request.form.get('unit_final'))
        or (_clean_str(request.form.get('unit_other')) if unit_select == '__other__' else unit_select)
        or _clean_str(request.form.get('unit'))
        or 'pcs'
    )

    cat_select = _clean_str(request.form.get('category_select'))
    category = (
        _clean_str(request.form.get('category_final'))
        or (_clean_str(request.form.get('category_other')) if cat_select == '__other__' else cat_select)
        or _clean_str(request.form.get('category'))
    )

    if not sku or not name:
        flash('SKU and Name are required.', 'danger')
        return redirect(url_for('items'))
    if not SKU_RE.match(sku) or sku.lower() == 'adjust':
        flash('Invalid or reserved SKU. Use letters, numbers, hyphens, or underscores.', 'danger')
        return redirect(url_for('items'))

    try:
        reorder_level = parse_reorder_level(request.form.get('reorder_level'))
    except ValueError as err:
        flash(str(err), 'danger')
        return redirect(url_for('items'))

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM items WHERE LOWER(sku) = LOWER(?)", (sku,))
        if cur.fetchone():
            flash(f"SKU '{sku}' already exists.", 'danger')
            return redirect(url_for('items'))

        cur.execute("""
            INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
            VALUES (?, ?, ?, ?, 0, ?, datetime('now'), datetime('now'))
        """, (sku, name, unit, category, reorder_level))
        conn.commit()
        flash(f'Item {sku} created.', 'success')
    except sqlite3.IntegrityError:
        conn.rollback()
        flash(f"SKU '{sku}' already exists.", 'danger')
    except Exception:
        conn.rollback()
        app.logger.exception("Failed to create item (form)")
        flash('Server error while creating item.', 'danger')
    finally:
        conn.close()

    return redirect(url_for('items'))


# -------------------------------------------------------------------
# GET /item/<sku> — Item Detail with Stock by Location & Movement History
# -------------------------------------------------------------------
@app.route('/item/<sku>', methods=['GET'])
def item_detail(sku):
    sku = _clean_str(sku)
    if not sku:
        abort(404)
    if sku.lower() == 'adjust' and 'adjust_stock_picker' in current_app.view_functions:
        return redirect(url_for('adjust_stock_picker'))

    threshold = float(globals().get('LOW_STOCK_THRESHOLD', 5))
    item_data = None
    movements = []
    location_breakdown = []
    item_stats = {
        'txn_count': 0,
        'total_in_display': '0',
        'total_out_display': '0',
        'last_movement_ts': '',
        'last_movement_type': '',
    }
    db_failed = False

    conn = get_conn()
    try:
        cur = conn.cursor()
        item_cols = _get_table_columns(cur, 'items')
        created_sel = "created_at" if 'created_at' in item_cols else "'' AS created_at"
        updated_sel = "updated_at" if 'updated_at' in item_cols else "'' AS updated_at"

        cur.execute(f"""
            SELECT sku, name, COALESCE(NULLIF(unit, ''), 'pcs') AS unit,
                   COALESCE(TRIM(category), '') AS category,
                   COALESCE(on_hand, 0) AS on_hand,
                   reorder_level,
                   {created_sel},
                   {updated_sel}
            FROM items
            WHERE sku = ?
        """, (sku,))
        row = cur.fetchone()

        if row:
            raw_dict = dict(row)
            item_data = _classify_item(raw_dict, threshold)
            item_data['created_at'] = _fmt_ledger_ts(raw_dict.get('created_at'))
            item_data['updated_at'] = _fmt_ledger_ts(raw_dict.get('updated_at'))

            movements = _fetch_recent_ledger_rows(cur, limit=25, sku=sku)

            # Aggregate item stats & stock by location dynamically from stock_ledger
            sl_cols = _get_table_columns(cur, 'stock_ledger')
            loc_cols = _get_table_columns(cur, 'locations')

            def _loc_label(alias):
                if 'code' in loc_cols:
                    return f"COALESCE(NULLIF({alias}.name, ''), NULLIF({alias}.code, ''), '')"
                return f"COALESCE({alias}.name, '')"

            type_expr = (
                "COALESCE(sl.txn_type, '')" if 'txn_type' in sl_cols
                else ("COALESCE(sl.movement_type, '')" if 'movement_type' in sl_cols else "''")
            )
            joins = []
            if 'location_id' in sl_cols:
                joins.append("LEFT JOIN locations l_main ON l_main.id = sl.location_id")
                loc_main_expr = _loc_label('l_main')
            else:
                loc_main_expr = "''"

            if 'from_location_id' in sl_cols:
                joins.append("LEFT JOIN locations l_from ON l_from.id = sl.from_location_id")
                loc_from_expr = _loc_label('l_from')
            else:
                loc_from_expr = "''"

            if 'to_location_id' in sl_cols:
                joins.append("LEFT JOIN locations l_to ON l_to.id = sl.to_location_id")
                loc_to_expr = _loc_label('l_to')
            else:
                loc_to_expr = "''"

            if 'sku' in sl_cols and 'item_sku' in sl_cols:
                sku_where = "(sl.sku = ? OR sl.item_sku = ?)"
                sku_params = (sku, sku)
            elif 'item_sku' in sl_cols:
                sku_where = "sl.item_sku = ?"
                sku_params = (sku,)
            else:
                sku_where = "sl.sku = ?"
                sku_params = (sku,)

            cur.execute(f"""
                SELECT {type_expr} AS txn_type,
                       COALESCE(sl.qty, 0) AS qty,
                       {loc_main_expr} AS loc_main,
                       {loc_from_expr} AS loc_from,
                       {loc_to_expr} AS loc_to
                FROM stock_ledger sl
                {' '.join(joins)}
                WHERE {sku_where}
            """, sku_params)

            loc_totals = {}
            total_in = 0.0
            total_out = 0.0
            txn_count = 0

            for mr in cur.fetchall():
                txn_count += 1
                t = (mr['txn_type'] or '').upper()
                q_val = float(mr['qty'] or 0)
                if t == 'TRANSFER':
                    lf = mr['loc_from'] or ''
                    lt = mr['loc_to'] or ''
                    if lf and lt and lf != lt:
                        loc_totals[lf] = loc_totals.get(lf, 0.0) - abs(q_val)
                        loc_totals[lt] = loc_totals.get(lt, 0.0) + abs(q_val)
                    continue

                if q_val > 0:
                    total_in += q_val
                elif q_val < 0:
                    total_out += abs(q_val)

                loc_name = mr['loc_main'] or mr['loc_to'] or mr['loc_from'] or 'Unassigned'
                loc_totals[loc_name] = loc_totals.get(loc_name, 0.0) + q_val

            for lname, lqty in sorted(loc_totals.items(), key=lambda kv: (-kv[1], kv[0].lower())):
                if abs(lqty) < 1e-9:
                    continue
                location_breakdown.append({
                    'name': lname,
                    'qty': int(lqty) if lqty.is_integer() else round(lqty, 2),
                    'qty_display': _fmt_qty(lqty),
                })

            max_abs = max((abs(float(b['qty'])) for b in location_breakdown), default=1.0)
            for b in location_breakdown:
                b['pct'] = min(100, max(6, round((abs(float(b['qty'])) / max_abs) * 100)))

            item_stats = {
                'txn_count': txn_count,
                'total_in_display': _fmt_qty(total_in),
                'total_out_display': _fmt_qty(total_out),
                'last_movement_ts': movements[0]['ts'] if movements else '',
                'last_movement_type': movements[0]['txn_type'] if movements else '',
            }
    except Exception:
        db_failed = True
        app.logger.exception("Failed to load item detail for %s", sku)
    finally:
        conn.close()

    if db_failed:
        abort(500)
    if not item_data:
        abort(404)

    return render_template(
        'item_detail.html',
        sku=item_data['sku'],
        item=item_data,
        movements=movements,
        location_breakdown=location_breakdown,
        item_stats=item_stats,
        user=session.get('username'),
        csrf_token=generate_csrf()
    )


# def parse_reorder_level(val):
#     if val in (None, ''):
#         return None
#     try:
#         return int(val)
#     except (TypeError, ValueError):
#         return None


# @app.route('/items')
# def items():
#     selected_category = (request.args.get('category') or '').strip() or None
#     q = (request.args.get('q') or '').strip() or None

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         sql = """
#             SELECT sku, name, unit, category, COALESCE(on_hand,0) AS on_hand,
#                    COALESCE(reorder_level, ?) AS reorder_level
#             FROM items
#         """
#         params = [LOW_STOCK_THRESHOLD]
#         clauses = []
#         if selected_category:
#             clauses.append("category = ?")
#             params.append(selected_category)
#         if q:
#             clauses.append("(sku LIKE ? OR name LIKE ?)")
#             params += [f"%{q}%", f"%{q}%"]
#         if clauses:
#             sql += " WHERE " + " AND ".join(clauses)
#         sql += " ORDER BY name ASC"

#         cur.execute(sql, params)
#         item_rows = [dict(r) for r in cur.fetchall()]

#         low_alerts = [it for it in item_rows if it['on_hand'] <= it['reorder_level']]

#         cur.execute("""
#             SELECT when_ts AS `when`, sku, qty, txn_type
#             FROM stock_ledger ORDER BY when_ts DESC LIMIT 10
#         """)
#         recent_movements = [dict(r) for r in cur.fetchall()]

#         cur.execute("""
#             SELECT category, COUNT(1) AS cnt FROM items
#             WHERE category IS NOT NULL AND category != ''
#             GROUP BY category ORDER BY category ASC
#         """)
#         cat_rows = cur.fetchall()
#         categories = [{'name': r['category'], 'count': r['cnt']} for r in cat_rows] \
#             or [{'name': c, 'count': ''} for c in DEFAULT_CATEGORIES]

#         stats = {
#             'active_skus': len(item_rows),
#             'units_on_hand': sum(it['on_hand'] for it in item_rows),
#             'recent_movements': len(recent_movements),
#         }
#     except Exception:
#         app.logger.exception("Failed to load items dashboard")
#         item_rows, low_alerts, recent_movements = [], [], []
#         categories = [{'name': c, 'count': ''} for c in DEFAULT_CATEGORIES]
#         stats = {'active_skus': 0, 'units_on_hand': 0, 'recent_movements': 0}
#     finally:
#         conn.close()

#     return render_template(
#         'items.html', items=item_rows, low_alerts=low_alerts, stats=stats,
#         recent_movements=recent_movements, units=DEFAULT_UNITS, categories=categories,
#         selected_category=selected_category, user=session.get('username')
#     )


# @app.route('/export_items')
# def export_items():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             SELECT sku, name, unit, category, COALESCE(on_hand,0) AS on_hand,
#                    COALESCE(reorder_level, ?) AS reorder_level
#             FROM items ORDER BY name ASC
#         """, (LOW_STOCK_THRESHOLD,))
#         rows = cur.fetchall()

#         si = io.StringIO()
#         writer = csv.writer(si)
#         writer.writerow(['SKU', 'Name', 'Unit', 'Category', 'On hand', 'Reorder level'])
#         for r in rows:
#             writer.writerow([r['sku'], r['name'], r['unit'], r['category'], r['on_hand'], r['reorder_level']])

#         output = make_response(si.getvalue())
#         output.headers["Content-Disposition"] = "attachment; filename=items.csv"
#         output.headers["Content-type"] = "text/csv"
#         return output
#     except Exception:
#         app.logger.exception("Failed to export items")
#         return redirect(url_for('items'))
#     finally:
#         conn.close()


# @app.route('/api/items', methods=['POST'])
# def api_create_item():
#     data = request.get_json(silent=True) or request.form.to_dict()
#     if not data:
#         return jsonify({'status': 'error', 'message': 'Invalid or empty payload'}), 400

#     sku = (data.get('sku') or '').strip()
#     name = (data.get('name') or '').strip()
#     unit = (data.get('unit') or '').strip() or 'pcs'
#     category = (data.get('category') or '').strip()
#     reorder_level = parse_reorder_level(data.get('reorder_level'))

#     if not sku or not name:
#         return jsonify({'status': 'error', 'message': 'SKU and name are required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT COUNT(1) AS cnt FROM items WHERE sku = ?", (sku,))
#         if cur.fetchone()['cnt'] > 0:
#             return jsonify({'status': 'error', 'message': 'SKU already exists'}), 400

#         cur.execute("""
#             INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
#             VALUES (?, ?, ?, ?, 0, ?, datetime('now'), datetime('now'))
#         """, (sku, name, unit, category, reorder_level))
#         conn.commit()

#         return jsonify({'status': 'ok', 'item': {
#             'sku': sku, 'name': name, 'unit': unit, 'category': category,
#             'on_hand': 0, 'reorder_level': reorder_level if reorder_level is not None else LOW_STOCK_THRESHOLD
#         }}), 200
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create item")
#         return jsonify({'status': 'error', 'message': 'Server error creating item'}), 500
#     finally:
#         conn.close()


# @app.route('/create_item', methods=['POST'])
# def create_item():
#     sku = (request.form.get('sku') or '').strip()
#     name = (request.form.get('name') or '').strip()
#     unit = (request.form.get('unit_final') or request.form.get('unit_select') or 'pcs').strip()
#     category = (request.form.get('category_final') or request.form.get('category_select') or '').strip()
#     reorder_level = parse_reorder_level(request.form.get('reorder_level'))

#     if not sku or not name:
#         flash('SKU and Name are required.', 'danger')
#         return redirect(url_for('items'))

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT COUNT(1) AS cnt FROM items WHERE sku = ?", (sku,))
#         if cur.fetchone()['cnt'] > 0:
#             flash('SKU already exists.', 'danger')
#             return redirect(url_for('items'))

#         cur.execute("""
#             INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
#             VALUES (?, ?, ?, ?, 0, ?, datetime('now'), datetime('now'))
#         """, (sku, name, unit, category, reorder_level))
#         conn.commit()
#         flash(f'Item {sku} created.', 'success')
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create item (form)")
#         flash('Server error while creating item.', 'danger')
#     finally:
#         conn.close()

#     return redirect(url_for('items'))


# @app.route('/item/<sku>')
# def item_detail(sku):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             SELECT sku, name, unit, category, COALESCE(on_hand,0) AS on_hand,
#                    COALESCE(reorder_level, ?) AS reorder_level
#             FROM items WHERE sku = ?
#         """, (LOW_STOCK_THRESHOLD, sku))
#         item = cur.fetchone()

#         cur.execute("""
#             SELECT when_ts AS `when`, qty, txn_type, location_id
#             FROM stock_ledger WHERE sku = ? ORDER BY when_ts DESC LIMIT 10
#         """, (sku,))
#         movements = cur.fetchall()
#     except Exception:
#         app.logger.exception("Failed to load item detail")
#         item, movements = None, []
#     finally:
#         conn.close()

#     return render_template('item_detail.html', sku=sku, item=item, movements=movements, user=session.get('username'))



import math
import sqlite3
from urllib.parse import urlparse
from flask import abort, current_app, jsonify, redirect, render_template, request, session, url_for

ALLOWED_ADJUST_TYPES = {'adjust', 'receive', 'issue'}


def _safe_local_next(candidate, fallback_url):
    val = _clean_str(candidate)
    if val.startswith('/') and not val.startswith('//'):
        parsed = urlparse(val)
        if not parsed.scheme and not parsed.netloc:
            return val
    return fallback_url


@app.route('/adjust', methods=['GET'])
@app.route('/item/adjust', methods=['GET'])
def adjust_stock_picker():
    """Item picker so sidebar links never need a hardcoded placeholder SKU."""
    selected_sku = _clean_str(request.args.get('sku'))
    if selected_sku and selected_sku.lower() != 'adjust':
        return redirect(url_for('adjust_stock', sku=selected_sku))

    items_list = []
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT sku, name, unit, on_hand, reorder_level
            FROM items
            ORDER BY LOWER(name) ASC, LOWER(sku) ASC
        """)
        for r in cur.fetchall():
            on_hand_raw = float(r['on_hand'] or 0)
            if not math.isfinite(on_hand_raw):
                on_hand_raw = 0.0
            reorder_raw = float(r['reorder_level']) if r['reorder_level'] is not None else None
            if reorder_raw is not None and not math.isfinite(reorder_raw):
                reorder_raw = None

            items_list.append({
                'sku': r['sku'],
                'name': r['name'] or r['sku'],
                'unit': r['unit'] or 'pcs',
                'on_hand': int(on_hand_raw) if on_hand_raw.is_integer() else round(on_hand_raw, 4),
                'on_hand_display': _fmt_qty(on_hand_raw),
                'reorder_level': (
                    int(reorder_raw) if reorder_raw is not None and reorder_raw.is_integer() else reorder_raw
                ),
                'is_low': (
                    reorder_raw is not None
                    and reorder_raw > 0
                    and 0 < on_hand_raw <= reorder_raw
                ),
                'is_negative': on_hand_raw < 0,
            })
    except Exception:
        app.logger.exception("Failed to load items for adjust stock picker")
    finally:
        conn.close()

    return render_template(
        'adjust_pick.html',
        items=items_list,
        user=session.get('username'),
        csrf_token=generate_csrf()
    )


@app.route('/item/<path:sku>/adjust', methods=['GET', 'POST'])
def adjust_stock(sku):
    sku = _clean_str(sku)
    if not sku:
        abort(404)

    if sku.lower() == 'adjust' and request.method == 'GET':
        return redirect(url_for('adjust_stock_picker'))

    allow_negative = globals().get('ALLOW_NEGATIVE_STOCK', True)

    def _build_back_url(target_sku):
        default_back = (
            url_for('item_detail', sku=target_sku)
            if 'item_detail' in current_app.view_functions
            else url_for('ledger')
        )
        return _safe_local_next(request.args.get('next'), default_back)

    if request.method == 'GET':
        item_row = None
        locations_list = []
        loc_stock_map = {}
        recent_movements = []
        db_failed = False

        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT sku, name, unit, on_hand, reorder_level
                FROM items
                WHERE LOWER(sku) = LOWER(?)
            """, (sku,))
            item_row = cur.fetchone()

            if item_row:
                canonical_sku = item_row['sku']
                loc_cols = _get_table_columns(cur, 'locations')
                sl_cols = _get_table_columns(cur, 'stock_ledger')

                code_sel = "code," if 'code' in loc_cols else "'' AS code,"
                cur.execute(f"SELECT id, {code_sel} name FROM locations ORDER BY LOWER(name) ASC")
                locations_list = [dict(r) for r in cur.fetchall()]

                # Per-bin stock balances for live location preview in adjust_stock.html
                all_stock = _compute_stock_by_location(cur, sl_cols)
                loc_stock_map = all_stock.get(canonical_sku, {})

                # Recent 5 ledger entries for this SKU
                if sl_cols:
                    ts_expr = (
                        "sl.when_ts" if 'when_ts' in sl_cols
                        else ("sl.created_at" if 'created_at' in sl_cols else "''")
                    )
                    if 'txn_type' in sl_cols and 'movement_type' in sl_cols:
                        type_expr = "COALESCE(NULLIF(sl.txn_type, ''), NULLIF(sl.movement_type, ''), '')"
                    elif 'txn_type' in sl_cols:
                        type_expr = "COALESCE(sl.txn_type, '')"
                    elif 'movement_type' in sl_cols:
                        type_expr = "COALESCE(sl.movement_type, '')"
                    else:
                        type_expr = "''"

                    if 'sku' in sl_cols and 'item_sku' in sl_cols:
                        sku_expr = "COALESCE(NULLIF(sl.sku, ''), NULLIF(sl.item_sku, ''), '')"
                    elif 'item_sku' in sl_cols:
                        sku_expr = "COALESCE(sl.item_sku, '')"
                    elif 'sku' in sl_cols:
                        sku_expr = "COALESCE(sl.sku, '')"
                    else:
                        sku_expr = "''"

                    ref_expr = "COALESCE(sl.reference, '')" if 'reference' in sl_cols else "''"
                    joins = []
                    if 'location_id' in sl_cols:
                        joins.append("LEFT JOIN locations l_main ON l_main.id = sl.location_id")
                        loc_main_expr = "COALESCE(l_main.name, '')"
                    else:
                        loc_main_expr = "''"

                    if 'from_location_id' in sl_cols:
                        joins.append("LEFT JOIN locations l_from ON l_from.id = sl.from_location_id")
                        loc_from_expr = "COALESCE(l_from.name, '')"
                    else:
                        loc_from_expr = "''"

                    if 'to_location_id' in sl_cols:
                        joins.append("LEFT JOIN locations l_to ON l_to.id = sl.to_location_id")
                        loc_to_expr = "COALESCE(l_to.name, '')"
                    else:
                        loc_to_expr = "''"

                    order_col = "sl.id DESC" if 'id' in sl_cols else f"{ts_expr} DESC"

                    cur.execute(f"""
                        SELECT {ts_expr} AS created_at,
                               {type_expr} AS movement_type,
                               sl.qty AS qty,
                               {ref_expr} AS reference,
                               {loc_main_expr} AS loc_main,
                               {loc_from_expr} AS loc_from,
                               {loc_to_expr} AS loc_to
                        FROM stock_ledger sl
                        {' '.join(joins)}
                        WHERE LOWER({sku_expr}) = LOWER(?)
                        ORDER BY {order_col}
                        LIMIT 5
                    """, (canonical_sku,))

                    for mv in cur.fetchall():
                        mtype = (mv['movement_type'] or '').upper()
                        l_main = mv['loc_main'] or ''
                        l_from = mv['loc_from'] or ''
                        l_to = mv['loc_to'] or ''

                        if mtype == 'TRANSFER_OUT' and l_main and l_to and l_main != l_to:
                            loc_label = f"{l_main} → {l_to}"
                        elif mtype == 'TRANSFER_IN' and l_main and l_from and l_main != l_from:
                            loc_label = f"{l_main} ← {l_from}"
                        elif l_from and l_to and l_from != l_to:
                            loc_label = f"{l_from} → {l_to}"
                        else:
                            loc_label = l_main or l_to or l_from or ''

                        qty_display, qty_sign = _fmt_ledger_qty(mv['qty'], movement_type=mtype)
                        recent_movements.append({
                            'created_at': _fmt_ledger_ts(mv['created_at']),
                            'movement_type': mtype,
                            'location': loc_label,
                            'qty_display': qty_display,
                            'qty_sign': qty_sign,
                            'reference': mv['reference'] or '',
                        })
        except Exception:
            db_failed = True
            app.logger.exception("Failed to load adjust_stock page for %s", sku)
        finally:
            conn.close()

        if db_failed:
            abort(500)
        if not item_row:
            abort(404)

        on_hand_raw = float(item_row['on_hand'] or 0)
        if not math.isfinite(on_hand_raw):
            on_hand_raw = 0.0
        reorder_raw = float(item_row['reorder_level']) if item_row['reorder_level'] is not None else None
        if reorder_raw is not None and not math.isfinite(reorder_raw):
            reorder_raw = None

        item_data = {
            'sku': item_row['sku'],
            'name': item_row['name'] or item_row['sku'],
            'unit': item_row['unit'] or 'pcs',
            'on_hand': int(on_hand_raw) if on_hand_raw.is_integer() else round(on_hand_raw, 4),
            'on_hand_display': _fmt_qty(on_hand_raw),
            'reorder_level': (
                int(reorder_raw) if reorder_raw is not None and reorder_raw.is_integer() else reorder_raw
            ),
        }

        return render_template(
            'adjust_stock.html',
            sku=item_data['sku'],
            item=item_data,
            locations=locations_list,
            loc_stock_map=loc_stock_map,
            recent_movements=recent_movements,
            back_url=_build_back_url(item_data['sku']),
            allow_negative=allow_negative,
            user=session.get('username'),
            csrf_token=generate_csrf()
        )

    # POST: validate JSON payload
    if sku.lower() == 'adjust':
        return jsonify({'status': 'error', 'message': 'Select a valid item SKU first.'}), 400

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'status': 'error', 'message': 'Invalid JSON payload.'}), 400

    txn_type = (_clean_str(data.get('txn_type')) or 'adjust').lower()
    if txn_type not in ALLOWED_ADJUST_TYPES:
        return jsonify({'status': 'error', 'message': 'Invalid movement type.'}), 400

    raw_qty = data.get('qty')
    if isinstance(raw_qty, bool) or raw_qty is None or str(raw_qty).strip() == '':
        return jsonify({'status': 'error', 'message': 'Quantity must be a valid number.'}), 400
    try:
        qty = float(raw_qty)
    except (TypeError, ValueError):
        return jsonify({'status': 'error', 'message': 'Quantity must be a valid number.'}), 400

    if not math.isfinite(qty) or qty == 0:
        return jsonify({'status': 'error', 'message': 'Quantity must be a non-zero number.'}), 400

    # Normalize sign by movement type: Receive always adds, Issue always subtracts;
    # Adjustment preserves the sign entered by the user.
    if txn_type == 'receive':
        signed_qty = abs(qty)
    elif txn_type == 'issue':
        signed_qty = -abs(qty)
    else:
        signed_qty = qty

    rounded_qty = round(signed_qty, 4)
    if rounded_qty == 0:
        return jsonify({'status': 'error', 'message': 'Quantity is too small (minimum 0.0001).'}), 400
    clean_qty = int(rounded_qty) if rounded_qty.is_integer() else rounded_qty

    reference = _clean_str(data.get('reference')) or None
    batch_no = _clean_str(data.get('batch_no') or data.get('batch_id') or data.get('batch')) or None
    note = _clean_str(data.get('note')) or None
    username = _clean_str(session.get('username')) or 'web'

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("BEGIN IMMEDIATE")

        cur.execute(
            "SELECT sku, name, unit, on_hand FROM items WHERE LOWER(sku) = LOWER(?)",
            (sku,)
        )
        item_row = cur.fetchone()
        if not item_row:
            conn.rollback()
            return jsonify({'status': 'error', 'message': f"Item '{sku}' was not found."}), 404

        canonical_sku = item_row['sku']
        current_on_hand = float(item_row['on_hand'] or 0)
        if not math.isfinite(current_on_hand):
            current_on_hand = 0.0

        # Round before negative check to avoid float artifacts (e.g. 0.3 - 0.1 - 0.2 = -2.77e-17)
        projected_raw = round(current_on_hand + float(clean_qty), 4)
        if projected_raw == 0:
            projected_raw = 0.0
        if not allow_negative and projected_raw < 0:
            conn.rollback()
            return jsonify({
                'status': 'error',
                'message': f"Insufficient stock for {canonical_sku} (available: {_fmt_qty(current_on_hand)})."
            }), 400

        try:
            location_id, location_name = _resolve_location(
                cur, data.get('location_id'), data.get('location')
            )
        except ValueError as loc_err:
            conn.rollback()
            return jsonify({'status': 'error', 'message': str(loc_err)}), 400

        item_cols = _get_table_columns(cur, 'items')
        sl_cols = _get_table_columns(cur, 'stock_ledger')
        sl_data = {}

        if 'sku' in sl_cols:
            sl_data['sku'] = canonical_sku
        if 'item_sku' in sl_cols:
            sl_data['item_sku'] = canonical_sku
        if 'qty' in sl_cols:
            sl_data['qty'] = clean_qty
        if 'txn_type' in sl_cols:
            sl_data['txn_type'] = txn_type.upper()
        if 'movement_type' in sl_cols:
            sl_data['movement_type'] = txn_type.upper()
        if 'location_id' in sl_cols and location_id is not None:
            sl_data['location_id'] = location_id
        if clean_qty > 0 and 'to_location_id' in sl_cols and location_id is not None:
            sl_data['to_location_id'] = location_id
        if clean_qty < 0 and 'from_location_id' in sl_cols and location_id is not None:
            sl_data['from_location_id'] = location_id
        if 'reference' in sl_cols:
            sl_data['reference'] = reference
        if 'batch_no' in sl_cols:
            sl_data['batch_no'] = batch_no
        if 'batch_id' in sl_cols:
            sl_data['batch_id'] = batch_no
        if 'created_by' in sl_cols:
            sl_data['created_by'] = username
        if 'notes' in sl_cols:
            sl_data['notes'] = note

        sl_cols_list = list(sl_data.keys())
        sl_vals_sql = ['?' for _ in sl_cols_list]
        if 'when_ts' in sl_cols:
            sl_cols_list.append('when_ts')
            sl_vals_sql.append("datetime('now')")
        if 'created_at' in sl_cols:
            sl_cols_list.append('created_at')
            sl_vals_sql.append("datetime('now')")

        cur.execute(
            f"INSERT INTO stock_ledger ({', '.join(sl_cols_list)}) VALUES ({', '.join(sl_vals_sql)})",
            tuple(sl_data.values())
        )

        if 'updated_at' in item_cols:
            cur.execute(
                "UPDATE items SET on_hand = COALESCE(on_hand, 0) + ?, updated_at = datetime('now') WHERE sku = ?",
                (clean_qty, canonical_sku)
            )
        else:
            cur.execute(
                "UPDATE items SET on_hand = COALESCE(on_hand, 0) + ? WHERE sku = ?",
                (clean_qty, canonical_sku)
            )

        cur.execute("SELECT COALESCE(on_hand, 0) AS on_hand FROM items WHERE sku = ?", (canonical_sku,))
        persisted_raw = round(float(cur.fetchone()['on_hand'] or 0), 4)
        new_on_hand = int(persisted_raw) if persisted_raw.is_integer() else persisted_raw
        conn.commit()

        return jsonify({
            'status': 'ok',
            'sku': canonical_sku,
            'txn_type': txn_type.upper(),
            'qty': clean_qty,
            'location_id': location_id,
            'location': location_name or None,
            'new_on_hand': new_on_hand,
            'redirect_url': _build_back_url(canonical_sku),
        }), 200
    except sqlite3.OperationalError:
        conn.rollback()
        app.logger.exception("Database busy while adjusting stock for %s", sku)
        return jsonify({'status': 'error', 'message': 'Database was busy, please try again.'}), 503
    except Exception:
        conn.rollback()
        app.logger.exception("Failed to adjust stock for %s", sku)
        return jsonify({'status': 'error', 'message': 'Failed to adjust stock.'}), 500
    finally:
        conn.close()

# ALLOWED_ADJUST_TYPES = {'adjust', 'receive', 'issue'}


# @app.route('/adjust', methods=['GET'])
# @app.route('/item/adjust', methods=['GET'])
# def adjust_stock_picker():
#     """Item picker so sidebar links never need a hardcoded placeholder SKU."""
#     selected_sku = _clean_str(request.args.get('sku'))
#     if selected_sku and selected_sku.lower() != 'adjust':
#         return redirect(url_for('adjust_stock', sku=selected_sku))

#     items_list = []
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             SELECT sku, name, unit, on_hand, reorder_level
#             FROM items
#             ORDER BY name ASC, sku ASC
#         """)
#         for r in cur.fetchall():
#             on_hand_raw = float(r['on_hand'] or 0)
#             reorder_raw = float(r['reorder_level']) if r['reorder_level'] is not None else None
#             items_list.append({
#                 'sku': r['sku'],
#                 'name': r['name'] or r['sku'],
#                 'unit': r['unit'] or 'pcs',
#                 'on_hand': on_hand_raw,
#                 'on_hand_display': _fmt_qty(on_hand_raw),
#                 'reorder_level': reorder_raw,
#                 'is_low': reorder_raw is not None and reorder_raw > 0 and on_hand_raw <= reorder_raw,
#                 'is_negative': on_hand_raw < 0,
#             })
#     except Exception:
#         app.logger.exception("Failed to load items for adjust stock picker")
#     finally:
#         conn.close()

#     return render_template(
#         'adjust_pick.html',
#         items=items_list,
#         user=session.get('username'),
#         csrf_token=generate_csrf()
#     )


# @app.route('/item/<sku>/adjust', methods=['GET', 'POST'])
# def adjust_stock(sku):
#     sku = _clean_str(sku)
#     if not sku:
#         abort(404)

#     if sku.lower() == 'adjust' and request.method == 'GET':
#         return redirect(url_for('adjust_stock_picker'))

#     back_url = (
#         url_for('item_detail', sku=sku)
#         if 'item_detail' in current_app.view_functions
#         else url_for('ledger')
#     )
#     allow_negative = globals().get('ALLOW_NEGATIVE_STOCK', True)

#     if request.method == 'GET':
#         item_row = None
#         locations_list = []
#         db_failed = False

#         conn = get_conn()
#         try:
#             cur = conn.cursor()
#             cur.execute("""
#                 SELECT sku, name, unit, on_hand, reorder_level
#                 FROM items
#                 WHERE sku = ?
#             """, (sku,))
#             item_row = cur.fetchone()

#             if item_row:
#                 cur.execute("SELECT id, name FROM locations ORDER BY name ASC")
#                 locations_list = [dict(r) for r in cur.fetchall()]
#         except Exception:
#             db_failed = True
#             app.logger.exception("Failed to load adjust_stock page for %s", sku)
#         finally:
#             conn.close()

#         if db_failed:
#             abort(500)
#         if not item_row:
#             abort(404)

#         on_hand_raw = float(item_row['on_hand'] or 0)
#         if not math.isfinite(on_hand_raw):
#             on_hand_raw = 0.0
#         reorder_raw = float(item_row['reorder_level']) if item_row['reorder_level'] is not None else None

#         item_data = {
#             'sku': item_row['sku'],
#             'name': item_row['name'] or item_row['sku'],
#             'unit': item_row['unit'] or 'pcs',
#             'on_hand': int(on_hand_raw) if on_hand_raw.is_integer() else on_hand_raw,
#             'on_hand_display': _fmt_qty(on_hand_raw),
#             'reorder_level': (
#                 int(reorder_raw) if reorder_raw is not None and reorder_raw.is_integer() else reorder_raw
#             ),
#         }

#         return render_template(
#             'adjust_stock.html',
#             sku=item_data['sku'],
#             item=item_data,
#             locations=locations_list,
#             back_url=back_url,
#             allow_negative=allow_negative,
#             user=session.get('username'),
#             csrf_token=generate_csrf()
#         )

#     # POST: validate JSON payload
#     if sku.lower() == 'adjust':
#         return jsonify({'status': 'error', 'message': 'Select a valid item SKU first.'}), 400

#     data = request.get_json(silent=True)
#     if not isinstance(data, dict):
#         return jsonify({'status': 'error', 'message': 'Invalid JSON payload.'}), 400

#     txn_type = (_clean_str(data.get('txn_type')) or 'adjust').lower()
#     if txn_type not in ALLOWED_ADJUST_TYPES:
#         return jsonify({'status': 'error', 'message': 'Invalid movement type.'}), 400

#     raw_qty = data.get('qty')
#     if isinstance(raw_qty, bool) or raw_qty is None or str(raw_qty).strip() == '':
#         return jsonify({'status': 'error', 'message': 'Quantity must be a valid number.'}), 400
#     try:
#         qty = float(raw_qty)
#     except (TypeError, ValueError):
#         return jsonify({'status': 'error', 'message': 'Quantity must be a valid number.'}), 400

#     if not math.isfinite(qty) or qty == 0:
#         return jsonify({'status': 'error', 'message': 'Quantity must be a non-zero number.'}), 400

#     # Normalize sign by movement type: Receive always adds, Issue always subtracts;
#     # Adjustment preserves the sign entered by the user.
#     if txn_type == 'receive':
#         signed_qty = abs(qty)
#     elif txn_type == 'issue':
#         signed_qty = -abs(qty)
#     else:
#         signed_qty = qty

#     clean_qty = int(signed_qty) if signed_qty.is_integer() else round(signed_qty, 4)
#     reference = _clean_str(data.get('reference')) or None
#     batch_no = _clean_str(data.get('batch_no') or data.get('batch_id') or data.get('batch')) or None
#     note = _clean_str(data.get('note')) or None
#     username = _clean_str(session.get('username')) or 'web'

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("BEGIN IMMEDIATE")

#         cur.execute("SELECT sku, name, unit, on_hand FROM items WHERE sku = ?", (sku,))
#         item_row = cur.fetchone()
#         if not item_row:
#             conn.rollback()
#             return jsonify({'status': 'error', 'message': f"Item '{sku}' was not found."}), 404

#         current_on_hand = float(item_row['on_hand'] or 0)
#         new_on_hand_raw = current_on_hand + float(clean_qty)
#         if not allow_negative and new_on_hand_raw < 0:
#             conn.rollback()
#             return jsonify({
#                 'status': 'error',
#                 'message': f"Insufficient stock for {sku} (available: {_fmt_qty(current_on_hand)})."
#             }), 400

#         try:
#             location_id, location_name = _resolve_location(
#                 cur, data.get('location_id'), data.get('location')
#             )
#         except ValueError as loc_err:
#             conn.rollback()
#             return jsonify({'status': 'error', 'message': str(loc_err)}), 400

#         sl_cols = _get_table_columns(cur, 'stock_ledger')
#         sl_data = {}

#         if 'sku' in sl_cols:
#             sl_data['sku'] = sku
#         if 'item_sku' in sl_cols:
#             sl_data['item_sku'] = sku
#         if 'qty' in sl_cols:
#             sl_data['qty'] = clean_qty
#         if 'txn_type' in sl_cols:
#             sl_data['txn_type'] = txn_type.upper()
#         elif 'movement_type' in sl_cols:
#             sl_data['movement_type'] = txn_type.upper()
#         if 'location_id' in sl_cols and location_id is not None:
#             sl_data['location_id'] = location_id
#         if clean_qty > 0 and 'to_location_id' in sl_cols and location_id is not None:
#             sl_data['to_location_id'] = location_id
#         if clean_qty < 0 and 'from_location_id' in sl_cols and location_id is not None:
#             sl_data['from_location_id'] = location_id
#         if 'reference' in sl_cols:
#             sl_data['reference'] = reference
#         if 'batch_no' in sl_cols:
#             sl_data['batch_no'] = batch_no
#         elif 'batch_id' in sl_cols:
#             sl_data['batch_id'] = batch_no
#         if 'created_by' in sl_cols:
#             sl_data['created_by'] = username
#         if 'notes' in sl_cols:
#             sl_data['notes'] = note

#         sl_cols_list = list(sl_data.keys())
#         sl_vals_sql = ['?' for _ in sl_cols_list]
#         if 'when_ts' in sl_cols:
#             sl_cols_list.append('when_ts')
#             sl_vals_sql.append("datetime('now')")
#         elif 'created_at' in sl_cols:
#             sl_cols_list.append('created_at')
#             sl_vals_sql.append("datetime('now')")

#         cur.execute(
#             f"INSERT INTO stock_ledger ({', '.join(sl_cols_list)}) VALUES ({', '.join(sl_vals_sql)})",
#             tuple(sl_data.values())
#         )

#         cur.execute(
#             "UPDATE items SET on_hand = COALESCE(on_hand, 0) + ?, updated_at = datetime('now') WHERE sku = ?",
#             (clean_qty, sku)
#         )
#         conn.commit()

#         new_on_hand = int(new_on_hand_raw) if new_on_hand_raw.is_integer() else round(new_on_hand_raw, 4)
#         return jsonify({
#             'status': 'ok',
#             'sku': sku,
#             'txn_type': txn_type.upper(),
#             'qty': clean_qty,
#             'location_id': location_id,
#             'location': location_name or None,
#             'new_on_hand': new_on_hand,
#             'redirect_url': back_url,
#         }), 200
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to adjust stock for %s", sku)
#         return jsonify({'status': 'error', 'message': 'Failed to adjust stock.'}), 500
#     finally:
#         conn.close()




# @app.route('/item/<sku>/adjust', methods=['GET', 'POST'])
# def adjust_stock(sku):
#     if request.method == 'GET':
#         conn = get_conn()
#         try:
#             cur = conn.cursor()
#             cur.execute("SELECT name FROM locations ORDER BY name ASC")
#             locations_list = [r['name'] for r in cur.fetchall()]
#         except Exception:
#             app.logger.exception("Failed to load locations for adjust_stock")
#             locations_list = []
#         finally:
#             conn.close()
#         return render_template('adjust_stock.html', sku=sku, locations=locations_list, user=session.get('username'))

#     data = request.get_json(silent=True) or {}
#     try:
#         qty = float(data.get('qty', 0) or 0)
#     except (TypeError, ValueError):
#         qty = 0
#     txn_type = (data.get('txn_type') or 'adjust').strip().lower()
#     location = data.get('location') or None
#     note = data.get('note') or None

#     if qty == 0:
#         return jsonify({'status': 'error', 'message': 'Quantity required'}), 400

#     # Normalize the sign by movement type: Receive always adds stock,
#     # Issue always removes it. Only a plain Adjustment keeps the sign
#     # the user actually typed (positive to add, negative to remove).
#     if txn_type == 'receive':
#         qty = abs(qty)
#     elif txn_type == 'issue':
#         qty = -abs(qty)

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, reference, notes, created_by, when_ts)
#             VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
#         """, (sku, sku, qty, txn_type.upper(), location, note, session.get('username', 'system')))
#         cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) + ?, updated_at = datetime('now') WHERE sku = ?", (qty, sku))
#         conn.commit()
#         return jsonify({'status': 'ok'})
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to adjust stock")
#         return jsonify({'status': 'error', 'message': 'Failed to adjust stock'}), 500
#     finally:
#         conn.close()


# -------------------------------------------------------------------
# Receive goods (GRN) — auto GRN/order ref + PDF + email on confirm
# -------------------------------------------------------------------
# import os
# import uuid
# import time
# import sqlite3
# from datetime import datetime, timezone
# from flask import request, jsonify, session, render_template, send_file, abort
# from reportlab.lib.pagesizes import A4
# from reportlab.pdfgen import canvas

# # --- DB and output paths ---
# DB_PATH = os.path.join(os.path.dirname(__file__), 'busia_wms.sqlite3')
# OUT_DIR = os.path.join(os.path.dirname(__file__), 'generated_docs')
# os.makedirs(OUT_DIR, exist_ok=True)

# def get_conn():
#     conn = sqlite3.connect(DB_PATH, timeout=30)
#     conn.row_factory = sqlite3.Row
#     return conn

# # --- Helper: Minimal PDF generator ---
# def generate_pdf_for_receipt(grn_no, order_ref, supplier_email, condition, condition_notes, lines):
#     filename = f"{grn_no}.pdf"
#     out_path = os.path.join(OUT_DIR, filename)

#     c = canvas.Canvas(out_path, pagesize=A4)
#     c.setTitle(f"GRN {grn_no}")
#     c.setFont("Helvetica-Bold", 14)
#     c.drawString(40, 800, f"Goods Received Note: {grn_no}")
#     c.setFont("Helvetica", 10)
#     c.drawString(40, 785, f"Order Ref: {order_ref or ''}")
#     c.drawString(300, 785, f"Date: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
#     c.drawString(40, 770, f"Supplier Email: {supplier_email or ''}")
#     c.drawString(40, 755, f"Condition: {condition} {('- ' + condition_notes) if condition_notes else ''}")

#     y = 730
#     c.setFont("Helvetica-Bold", 10)
#     c.drawString(40, y, "SKU")
#     c.drawString(180, y, "Qty")
#     c.drawString(230, y, "Unit")
#     c.drawString(290, y, "Batch")
#     c.drawString(380, y, "Location")
#     c.setFont("Helvetica", 10)
#     y -= 16

#     for ln in lines:
#         c.drawString(40, y, str(ln.get('sku', '')))
#         c.drawString(180, y, str(ln.get('qty', '')))
#         c.drawString(230, y, str(ln.get('unit', '')))
#         c.drawString(290, y, str(ln.get('batch_no') or ln.get('batch_id', '')))
#         c.drawString(380, y, str(ln.get('location', '')))
#         y -= 14
#         if y < 60:
#             c.showPage()
#             y = 800
#     c.showPage()
#     c.save()
#     return out_path

# # --- Helper: Collision-proof Receipt creation ---
# def create_receipt_row(cur, conn):
#     attempts = 0
#     max_attempts = 5
#     while attempts < max_attempts:
#         attempts += 1
#         receipt_no = f"RCPT-{uuid.uuid4().hex[:12]}"
#         try:
#             cur.execute(
#                 "INSERT INTO receipts (receipt_no, created_at) VALUES (?, datetime('now'))",
#                 (receipt_no,)
#             )
#             conn.commit()
#             receipt_id = cur.lastrowid
#             cur.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
#             return receipt_id, cur.fetchone()
#         except sqlite3.IntegrityError:
#             conn.rollback()
#             time.sleep(0.02)
#             continue
#     raise RuntimeError("Failed to create unique receipt after multiple attempts")


# # --- Routes ---

# @app.route('/receive', methods=['GET'])
# def receive():
#     conn = get_conn()
#     items_list, locations_list, receipt = [], [], None
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
#         items_list = [dict(r) for r in cur.fetchall()]

#         cur.execute("SELECT name FROM locations ORDER BY name ASC")
#         locations_list = [r['name'] for r in cur.fetchall()]

#         receipt_id = request.args.get('id')
#         if receipt_id:
#             cur.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
#             row = cur.fetchone()
#             if row:
#                 receipt = dict(row)

#         if not receipt:
#             receipt_id, row = create_receipt_row(cur, conn)
#             receipt = dict(row)
#     except Exception:
#         app.logger.exception("Failed to load receive page data")
#         receipt = receipt or {'id': '', 'receipt_no': ''}
#     finally:
#         conn.close()

#     return render_template(
#         'receive.html', items=items_list, locations=locations_list,
#         user=session.get('username'), receipt=receipt
#     )


# @app.route('/api/receive', methods=['POST'])
# def api_receive():
#     data = request.get_json(silent=True) or {}

#     supplier = (data.get('supplier') or '').strip()
#     supplier_email = (data.get('supplier_email') or '').strip()
#     po_ref = (data.get('po_ref') or '').strip()
#     condition = (data.get('condition') or 'good').strip().lower()
#     condition_notes = (data.get('condition_notes') or '').strip()
#     confirmed_by = (data.get('confirmed_by') or session.get('username') or 'web').strip()
#     lines = data.get('lines') or []

#     if not supplier or not supplier_email:
#         return jsonify({'status': 'error', 'message': 'Supplier and email are required.'}), 400
#     if not lines or not any(l.get('sku') and float(l.get('qty') or 0) > 0 for l in lines):
#         return jsonify({'status': 'error', 'message': 'At least one valid line is required.'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         receipt_id = data.get('receipt_id')
        
#         if receipt_id:
#             cur.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
#             hdr = cur.fetchone()
#             if not hdr:
#                 receipt_id, hdr = create_receipt_row(cur, conn)
#         else:
#             receipt_id, hdr = create_receipt_row(cur, conn)

#         grn_no = hdr['grn_no'] or f"GRN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{int(datetime.now(timezone.utc).timestamp())}"
#         order_ref = hdr['order_ref'] or po_ref or f"ORD-{int(datetime.now(timezone.utc).timestamp())}"

#         clean_lines = []
#         for ln in lines:
#             sku = (ln.get('sku') or '').strip()
#             try:
#                 qty = float(ln.get('qty') or 0)
#             except (ValueError, TypeError):
#                 qty = 0
#             if not sku or qty <= 0:
#                 continue
                
#             unit = (ln.get('unit') or '').strip() or 'pcs'
#             location = (ln.get('location') or '').strip() or None
#             batch_id = (ln.get('batch') or ln.get('batch_id') or '').strip() or None
#             expiry = (ln.get('expiry') or '').strip() or None

#             cur.execute("""
#                 INSERT INTO receipt_lines (receipt_id, sku, qty, unit, location, batch_id, expiry)
#                 VALUES (?, ?, ?, ?, ?, ?, ?)
#             """, (receipt_id, sku, qty, unit, location, batch_id, expiry))

#             cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) + ?, updated_at = datetime('now') WHERE sku = ?", (qty, sku))
#             if cur.rowcount == 0:
#                 cur.execute("""
#                     INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
#                     VALUES (?, ?, ?, '', ?, NULL, datetime('now'), datetime('now'))
#                 """, (sku, sku, unit, qty))

#             cur.execute("""
#                 INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, reference, batch_no, created_by, when_ts, notes)
#                 VALUES (?, ?, ?, 'RECEIVE', ?, ?, ?, datetime('now'), ?)
#             """, (sku, sku, qty, grn_no, batch_id, confirmed_by, f"GRN {grn_no}"))

#             clean_lines.append({'sku': sku, 'qty': qty, 'unit': unit, 'location': location, 'batch_id': batch_id})

#         cur.execute("""
#             UPDATE receipts
#             SET grn_no = ?, order_ref = ?, supplier = ?, supplier_email = ?, po_no = ?,
#                 condition_status = ?, condition_notes = ?, received_by = ?,
#                 confirmed = 1, confirmed_at = datetime('now')
#             WHERE id = ?
#         """, (grn_no, order_ref, supplier, supplier_email, po_ref, condition, condition_notes, confirmed_by, receipt_id))
#         conn.commit()

#         pdf_path = None
#         try:
#             pdf_path = generate_pdf_for_receipt(grn_no, order_ref, supplier_email, condition, condition_notes, clean_lines)
#             cur.execute("UPDATE receipts SET document_path = ? WHERE id = ?", (pdf_path, receipt_id))
#             conn.commit()
#         except Exception:
#             app.logger.exception("PDF generation failed for receipt %s", receipt_id)

#         return jsonify({
#             'status': 'ok',
#             'receipt_id': receipt_id,
#             'grn_no': grn_no,
#             'order_ref': order_ref,
#             'pdf_path': pdf_path
#         })

#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to process GRN")
#         return jsonify({'status': 'error', 'message': 'Failed to process GRN'}), 500
#     finally:
#         conn.close()


# @app.route('/receive/<int:receipt_id>/pdf')
# def download_receipt_pdf(receipt_id):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT document_path, grn_no FROM receipts WHERE id = ?", (receipt_id,))
#         row = cur.fetchone()
#     finally:
#         conn.close()

#     if not row or not row['document_path'] or not os.path.exists(row['document_path']):
#         abort(404)

#     return send_file(row['document_path'], as_attachment=False,
#                       download_name=f"{row['grn_no'] or receipt_id}.pdf")


# @app.route('/receipt/<string:grn_no>')
# def print_receipt(grn_no):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT * FROM receipts WHERE grn_no = ?", (grn_no,))
#         tx = cur.fetchone()
#         if not tx:
#             abort(404)
#         cur.execute("""
#             SELECT rl.sku, i.name AS name, rl.qty, rl.unit, rl.location, rl.batch_id, rl.expiry
#             FROM receipt_lines rl
#             LEFT JOIN items i ON i.sku = rl.sku
#             WHERE rl.receipt_id = ?
#         """, (tx['id'],))
#         lines = [dict(r) for r in cur.fetchall()]
#     finally:
#         conn.close()

#     return render_template('grn_print.html', tx=dict(tx), lines=lines)


# @app.route('/receive', methods=['GET'])
# def receive():
#     conn = get_conn()
#     items_list, locations_list, receipt = [], [], None
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
#         items_list = [dict(r) for r in cur.fetchall()]

#         cur.execute("SELECT name FROM locations ORDER BY name ASC")
#         locations_list = [r['name'] for r in cur.fetchall()]

#         receipt_id = request.args.get('id')
#         if receipt_id:
#             cur.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
#             row = cur.fetchone()
#             if row:
#                 receipt = dict(row)

#         if not receipt:
#             receipt_no = f"RCPT-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
#             # receipt_no = f"RCPT-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
#             cur.execute(
#                 "INSERT INTO receipts (receipt_no, created_at) VALUES (?, datetime('now'))",
#                 (receipt_no,)
#             )
#             conn.commit()
#             receipt = {'id': cur.lastrowid, 'receipt_no': receipt_no}
#     except Exception:
#         app.logger.exception("Failed to load receive page data")
#         receipt = receipt or {'id': ''}
#     finally:
#         conn.close()

#     return render_template(
#         'receive.html', items=items_list, locations=locations_list,
#         user=session.get('username'), receipt=receipt, csrf_token=generate_csrf()
#     )


# @app.route('/api/receive', methods=['POST'])
# def api_receive():
#     data = request.get_json(silent=True) or {}

#     supplier = (data.get('supplier') or '').strip()
#     supplier_email = (data.get('supplier_email') or '').strip()
#     po_ref = (data.get('po_ref') or '').strip()
#     condition = (data.get('condition') or 'good').strip().lower()
#     condition_notes = (data.get('condition_notes') or '').strip()
#     confirmed_by = (data.get('confirmed_by') or session.get('username') or 'web').strip()
#     lines = data.get('lines') or []

#     # Basic validation
#     if not supplier or not supplier_email:
#         return jsonify({'status': 'error', 'message': 'Supplier and email are required.'}), 400
#     if not lines or not any(l.get('sku') and float(l.get('qty') or 0) > 0 for l in lines):
#         return jsonify({'status': 'error', 'message': 'At least one valid line is required.'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()

#         # Find or create receipt record
#         receipt_id = data.get('receipt_id')
#         if receipt_id:
#             cur.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
#             hdr = cur.fetchone()
#             if not hdr:
#                 receipt_id = None
#         if not receipt_id:
#             receipt_no = f"RCPT-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
#             cur.execute("INSERT INTO receipts (receipt_no, created_at) VALUES (?, datetime('now'))", (receipt_no,))
#             receipt_id = cur.lastrowid
#             cur.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
#             hdr = cur.fetchone()

#         # Generate GRN and Order ref
#         grn_no = hdr['grn_no'] or generate_grn_no()
#         order_ref = hdr['order_ref'] or po_ref or generate_order_ref()

#         # Insert lines, update stock, create ledger
#         clean_lines = []
#         for ln in lines:
#             sku = (ln.get('sku') or '').strip()
#             try:
#                 qty = float(ln.get('qty') or 0)
#             except:
#                 qty = 0
#             if not sku or qty <= 0:
#                 continue
#             unit = (ln.get('unit') or '').strip() or 'pcs'
#             location = (ln.get('location') or '').strip() or None
#             batch_id = (ln.get('batch') or ln.get('batch_id') or '').strip() or None
#             expiry = (ln.get('expiry') or '').strip() or None

#             # Insert receipt line
#             cur.execute("""
#                 INSERT INTO receipt_lines (receipt_id, sku, qty, unit, location, batch_id, expiry)
#                 VALUES (?, ?, ?, ?, ?, ?, ?)
#             """, (receipt_id, sku, qty, unit, location, batch_id, expiry))

#             # Update stock
#             cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) + ?, updated_at = datetime('now') WHERE sku = ?", (qty, sku))
#             if cur.rowcount == 0:
#                 # Insert new item if not exists
#                 cur.execute("""
#                     INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
#                     VALUES (?, ?, ?, '', ?, NULL, datetime('now'), datetime('now'))
#                 """, (sku, sku, unit, qty))
#             # Insert ledger entry
#             cur.execute("""
#                 INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, reference, batch_no, created_by, when_ts, notes)
#                 VALUES (?, ?, ?, 'RECEIVE', ?, ?, ?, datetime('now'), ?)
#             """, (sku, sku, qty, grn_no, batch_id, confirmed_by, f"GRN {grn_no}"))

#             clean_lines.append({'sku': sku, 'qty': qty, 'unit': unit, 'location': location, 'batch_id': batch_id})

#         # Update receipt header
#         cur.execute("""
#             UPDATE receipts
#             SET grn_no = ?, order_ref = ?, supplier = ?, supplier_email = ?, po_no = ?,
#                 condition_status = ?, condition_notes = ?, received_by = ?,
#                 confirmed = 1, confirmed_at = datetime('now')
#             WHERE id = ?
#         """, (grn_no, order_ref, supplier, supplier_email, po_ref, condition, condition_notes, confirmed_by, receipt_id))
#         conn.commit()

#         # Generate PDF
#         pdf_path = None
#         try:
#             pdf_path = generate_pdf_for_receipt(
#                 grn_no, order_ref, supplier, supplier_email, condition, condition_notes, clean_lines
#             )
#             cur.execute("UPDATE receipts SET document_path = ? WHERE id = ?", (pdf_path, receipt_id))
#             conn.commit()
#         except Exception:
#             app.logger.exception("PDF generation failed for receipt %s", receipt_id)

#         # Send email if condition is 'good'
#         email_sent = False
#         if pdf_path and condition == 'good':
#             try:
#                 send_receipt_email(supplier_email, grn_no, order_ref, pdf_path, receipt_id)
#                 email_sent = True
#             except Exception:
#                 app.logger.exception("Failed to send email for receipt %s", receipt_id)

#         return jsonify({
#             'status': 'ok',
#             'receipt_id': receipt_id,
#             'grn_no': grn_no,
#             'order_ref': order_ref,
#             'pdf_path': pdf_path,
#             'email_sent': email_sent
#         })

#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to process GRN")
#         return jsonify({'status': 'error', 'message': 'Failed to process GRN'}), 500
#     finally:
#         conn.close()

# # place near the top of app.py with your other imports
# # --- top-of-file imports (ensure these are present once) ---
# import os
# import sqlite3
# import inspect
# import random
# from datetime import datetime, timezone
# from flask import request, jsonify, session  # DO NOT import current_app as app
# from reportlab.lib.pagesizes import A4
# from reportlab.pdfgen import canvas

# # --- DB and output paths (one-time) ---
# DB_PATH = os.path.join(os.path.dirname(__file__), 'busia_wms.sqlite3')
# OUT_DIR = os.path.join(os.path.dirname(__file__), 'generated_docs')
# os.makedirs(OUT_DIR, exist_ok=True)

# def get_conn():
#     conn = sqlite3.connect(DB_PATH, timeout=30)
#     conn.row_factory = sqlite3.Row
#     return conn

# # --- Minimal PDF generator matching the signature your app expects ---
# def generate_pdf_for_receipt(grn_no, order_ref, supplier, supplier_email, condition, condition_notes, lines):
#     filename = f"{grn_no}.pdf"
#     out_path = os.path.join(OUT_DIR, filename)
#     c = canvas.Canvas(out_path, pagesize=A4)
#     c.setFont("Helvetica-Bold", 14)
#     c.drawString(40, 800, f"Goods Received Note {grn_no}")
#     c.setFont("Helvetica", 10)
#     c.drawString(40, 785, f"Order Ref: {order_ref or ''}")
#     c.drawString(300, 785, f"Date: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
#     c.drawString(40, 770, f"Supplier: {supplier or ''}")
#     c.drawString(40, 755, f"Supplier Email: {supplier_email or ''}")
#     c.drawString(40, 740, f"Condition: {condition} {('- ' + condition_notes) if condition_notes else ''}")

#     y = 715
#     c.setFont("Helvetica-Bold", 10)
#     c.drawString(40, y, "SKU"); c.drawString(180, y, "Qty")
#     c.drawString(230, y, "Unit"); c.drawString(290, y, "Batch"); c.drawString(380, y, "Location")
#     c.setFont("Helvetica", 10)
#     y -= 16
#     for ln in lines:
#         c.drawString(40, y, str(ln.get('sku', '')))
#         c.drawString(180, y, str(ln.get('qty', '')))
#         c.drawString(230, y, str(ln.get('unit', '')))
#         c.drawString(290, y, str(ln.get('batch_id', '')))
#         c.drawString(380, y, str(ln.get('location', '')))
#         y -= 14
#         if y < 60:
#             c.showPage(); y = 800
#     c.showPage()
#     c.save()
#     return out_path



# import uuid
# import sqlite3
# import time
# from datetime import datetime, timezone
# from flask import request, jsonify, session

# def create_receipt_row(cur, conn):
#     """
#     Insert a new receipts row with a collision-proof receipt_no.
#     Returns (receipt_id, row) on success or raises RuntimeError after retries.
#     """
#     attempts = 0
#     max_attempts = 5
#     while attempts < max_attempts:
#         attempts += 1
#         receipt_no = f"RCPT-{uuid.uuid4().hex}"
#         try:
#             cur.execute(
#                 "INSERT INTO receipts (receipt_no, created_at) VALUES (?, datetime('now'))",
#                 (receipt_no,)
#             )
#             conn.commit()
#             receipt_id = cur.lastrowid
#             cur.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
#             return receipt_id, cur.fetchone()
#         except sqlite3.IntegrityError as e:
#             conn.rollback()
#             app.logger.warning("Receipt insert collision (attempt %s): %s", attempts, e)
#             time.sleep(0.02)
#             continue
#     raise RuntimeError("Failed to create unique receipt after multiple attempts")



# @app.route('/receive/<int:receipt_id>/pdf')
# def download_receipt_pdf(receipt_id):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT document_path, grn_no FROM receipts WHERE id = ?", (receipt_id,))
#         row = cur.fetchone()
#     finally:
#         conn.close()

#     if not row or not row['document_path'] or not os.path.exists(row['document_path']):
#         abort(404)

#     from flask import send_file
#     return send_file(row['document_path'], as_attachment=False,
#                       download_name=f"{row['grn_no'] or receipt_id}.pdf")


# @app.route('/receipt/<string:grn_no>')
# def print_receipt(grn_no):
#     """Printable HTML view of a GRN (opens window.print() automatically)."""
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT * FROM receipts WHERE grn_no = ?", (grn_no,))
#         tx = cur.fetchone()
#         if not tx:
#             abort(404)
#         cur.execute("""
#             SELECT rl.sku, i.name AS name, rl.qty, rl.unit, rl.location, rl.batch_id, rl.expiry
#             FROM receipt_lines rl
#             LEFT JOIN items i ON i.sku = rl.sku
#             WHERE rl.receipt_id = ?
#         """, (tx['id'],))
#         lines = [dict(r) for r in cur.fetchall()]
#     finally:
#         conn.close()

#     return render_template('grn_print.html', tx=dict(tx), lines=lines)

# =====================================================================
# RECEIVE / GRN MODULE
# Paste this block into app.py, replacing EVERY existing definition of:
#   - /receive              (GET)
#   - /api/receive          (POST)
#   - /api/receive/confirm  (DELETE if present — this endpoint must not exist)
#   - /receive/<id>/pdf     (GET)
#   - /receipt/<grn_no>     (GET)
#   - generate_pdf_for_receipt
#   - generate_grn_no / generate_order_ref / next_sequence
#
# Assumes these already exist earlier in app.py: app, get_conn(), session,
# generate_csrf, and the 'sequences' table in your schema. If 'sequences'
# doesn't exist yet, run this once:
#
#   CREATE TABLE IF NOT EXISTS sequences (
#     name TEXT PRIMARY KEY,
#     last INTEGER NOT NULL DEFAULT 0
#   );
# =====================================================================

# =====================================================================
# RECEIVE / GRN MODULE
# Paste this block into app.py, replacing EVERY existing definition of:
#   - /receive              (GET)
#   - /api/receive          (POST)
#   - /receive/<id>/pdf     (GET)
#   - /receipt/<grn_no>     (GET)
#   - generate_pdf_for_receipt
#   - generate_grn_no / generate_order_ref / next_sequence
#
# Assumes app, get_conn(), session, generate_csrf already exist earlier
# in app.py, and that a 'sequences' table exists:
#
#   CREATE TABLE IF NOT EXISTS sequences (
#     name TEXT PRIMARY KEY,
#     last INTEGER NOT NULL DEFAULT 0
#   );
#
# IMPORTANT ONE-LINE FIX to your existing get_conn():
# add a busy_timeout so concurrent requests from different users WAIT
# briefly for a lock instead of failing instantly:
#
#   def get_conn():
#       conn = sqlite3.connect(DB_PATH, ...)
#       conn.row_factory = sqlite3.Row
#       conn.execute("PRAGMA foreign_keys = ON;")
#       conn.execute("PRAGMA busy_timeout = 5000;")   # <-- add this line
#       return conn
# =====================================================================
import os
import time
import sqlite3
from datetime import datetime, timezone

from flask import render_template, request, jsonify, session, abort, send_file
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT_DIR = os.path.join(os.getcwd(), 'generated_docs')
os.makedirs(OUT_DIR, exist_ok=True)


# ---------------------------------------------------------------------
# Sequence-based GRN / Order Ref generators.
#
# Each call opens its OWN short-lived connection, commits, and closes —
# it must never be called while another connection in the same request
# still has an uncommitted write open, or SQLite's single-writer lock
# will deadlock the two connections against each other and raise
# "database is locked". That's why api_receive() below calls these
# BEFORE opening its own write connection.
# ---------------------------------------------------------------------
def next_sequence(name, retries=3):
    last_err = None
    for attempt in range(retries):
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("BEGIN IMMEDIATE")
            cur.execute("SELECT last FROM sequences WHERE name = ?", (name,))
            row = cur.fetchone()
            if row is None:
                val = 1
                cur.execute("INSERT INTO sequences (name, last) VALUES (?, ?)", (name, val))
            else:
                val = int(row['last']) + 1
                cur.execute("UPDATE sequences SET last = ? WHERE name = ?", (val, name))
            conn.commit()
            return val
        except sqlite3.OperationalError as e:
            last_err = e
            try:
                conn.rollback()
            except Exception:
                pass
            time.sleep(0.15 * (attempt + 1))  # brief backoff, then retry
        finally:
            conn.close()
    raise last_err


def generate_grn_no():
    seq = next_sequence('grn')
    return f"GRN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{seq:04d}"


def generate_order_ref():
    seq = next_sequence('order_ref')
    return f"ORD-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{seq:04d}"


# ---------------------------------------------------------------------
# PDF generator — ONE definition only, 7 positional args
# ---------------------------------------------------------------------
def generate_pdf_for_receipt(grn_no, order_ref, supplier, supplier_email,
                              condition, condition_notes, lines):
    out_path = os.path.join(OUT_DIR, f"{grn_no}.pdf")
    c = canvas.Canvas(out_path, pagesize=A4)

    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, 800, f"Goods Received Note {grn_no}")

    c.setFont("Helvetica", 10)
    c.drawString(40, 782, f"Order Ref: {order_ref or ''}")
    c.drawString(300, 782, f"Date: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    c.drawString(40, 767, f"Supplier: {supplier or ''}")
    c.drawString(40, 752, f"Supplier Email: {supplier_email or ''}")
    c.drawString(40, 737, f"Condition: {condition or 'good'}")
    if condition_notes:
        c.drawString(40, 722, f"Notes: {condition_notes[:90]}")

    y = 695
    c.setFont("Helvetica-Bold", 10)
    c.drawString(40, y, "SKU")
    c.drawString(200, y, "Qty")
    c.drawString(250, y, "Unit")
    c.drawString(310, y, "Batch")
    c.drawString(410, y, "Location")
    c.setFont("Helvetica", 10)
    y -= 16

    for ln in lines:
        c.drawString(40, y, str(ln.get('sku', '')))
        c.drawString(200, y, str(ln.get('qty', '')))
        c.drawString(250, y, str(ln.get('unit', '') or ''))
        c.drawString(310, y, str(ln.get('batch_id', '') or ''))
        c.drawString(410, y, str(ln.get('location', '') or ''))
        y -= 14
        if y < 60:
            c.showPage()
            y = 800

    c.showPage()
    c.save()
    return out_path


# ---------------------------------------------------------------------
# GET /receive — load the form
# ---------------------------------------------------------------------
# @app.route('/receive', methods=['GET'])
# def receive():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
#         items_list = [dict(r) for r in cur.fetchall()]

#         cur.execute("SELECT name FROM locations ORDER BY name ASC")
#         locations_list = [r['name'] for r in cur.fetchall()]
#     except Exception:
#         app.logger.exception("Failed to load receive page data")
#         items_list, locations_list = [], []
#     finally:
#         conn.close()

#     return render_template(
#         'receive.html', items=items_list, locations=locations_list,
#         user=session.get('username'), receipt={'id': ''}, csrf_token=generate_csrf()
#     )


# # ---------------------------------------------------------------------
# # POST /api/receive — confirm the GRN: save lines, update stock,
# # generate the PDF, email the supplier if condition is good.
# # ---------------------------------------------------------------------
# @app.route('/api/receive', methods=['POST'])
# def api_receive():
#     data = request.get_json(silent=True) or {}

#     supplier = (data.get('supplier') or '').strip()
#     supplier_email = (data.get('supplier_email') or '').strip()
#     po_ref = (data.get('po_ref') or '').strip()
#     condition = (data.get('condition') or 'good').strip().lower()
#     condition_notes = (data.get('condition_notes') or '').strip()
#     confirmed_by = (data.get('confirmed_by') or session.get('username') or 'web').strip()
#     lines = data.get('lines') or []

#     if not supplier:
#         return jsonify({'status': 'error', 'message': 'Supplier is required'}), 400
#     if not supplier_email:
#         return jsonify({'status': 'error', 'message': 'Supplier email is required'}), 400
#     if not lines or not any(l.get('sku') and float(l.get('qty', 0) or 0) > 0 for l in lines):
#         return jsonify({'status': 'error', 'message': 'At least one valid line is required'}), 400

#     # ---- Generate identifiers FIRST, on their own short-lived connection,
#     # before opening the main write connection below. This is the fix for
#     # "database is locked" — it guarantees only one write transaction is
#     # ever open at a time within this request. ----
#     try:
#         grn_no = generate_grn_no()
#         order_ref = po_ref or generate_order_ref()
#     except sqlite3.OperationalError:
#         app.logger.exception("Could not allocate GRN/order sequence")
#         return jsonify({'status': 'error', 'message': 'Database was busy, please try again.'}), 503

#     conn = get_conn()
#     try:
#         cur = conn.cursor()

#         receipt_no = f"RCPT-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
#         cur.execute("INSERT INTO receipts (receipt_no, created_at) VALUES (?, datetime('now'))", (receipt_no,))
#         receipt_id = cur.lastrowid

#         clean_lines = []
#         for ln in lines:
#             sku = (ln.get('sku') or '').strip()
#             try:
#                 qty = float(ln.get('qty') or 0)
#             except (TypeError, ValueError):
#                 qty = 0
#             if not sku or qty <= 0:
#                 continue

#             unit = (ln.get('unit') or '').strip() or None
#             location = (ln.get('location') or '').strip() or None
#             batch_id = (ln.get('batch') or ln.get('batch_id') or '').strip() or None
#             expiry = (ln.get('expiry') or '').strip() or None

#             cur.execute("""
#                 INSERT INTO receipt_lines (receipt_id, sku, qty, unit, location, batch_id, expiry)
#                 VALUES (?, ?, ?, ?, ?, ?, ?)
#             """, (receipt_id, sku, qty, unit, location, batch_id, expiry))

#             cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) + ?, updated_at = datetime('now') WHERE sku = ?", (qty, sku))
#             if cur.rowcount == 0:
#                 cur.execute("""
#                     INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
#                     VALUES (?, ?, ?, '', ?, NULL, datetime('now'), datetime('now'))
#                 """, (sku, sku, unit or 'pcs', qty))

#             cur.execute("""
#                 INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, reference, batch_no, created_by, when_ts, notes)
#                 VALUES (?, ?, ?, 'RECEIVE', ?, ?, ?, datetime('now'), ?)
#             """, (sku, sku, qty, grn_no, batch_id, confirmed_by, f"GRN {grn_no}"))

#             clean_lines.append({'sku': sku, 'qty': qty, 'unit': unit, 'location': location, 'batch_id': batch_id})

#         cur.execute("""
#             UPDATE receipts
#             SET grn_no = ?, order_ref = ?, supplier = ?, supplier_email = ?, po_no = ?,
#                 condition_status = ?, condition_notes = ?, received_by = ?,
#                 confirmed = 1, confirmed_at = datetime('now')
#             WHERE id = ?
#         """, (grn_no, order_ref, supplier, supplier_email, po_ref,
#               condition, condition_notes, confirmed_by, receipt_id))
#         conn.commit()

#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to process GRN")
#         return jsonify({'status': 'error', 'message': 'Failed to process GRN'}), 500
#     finally:
#         conn.close()

#     # ---- PDF generation and email happen AFTER the write connection above
#     # has been committed and closed, so they can't contend with it either. ----
#     pdf_path = None
#     try:
#         pdf_path = generate_pdf_for_receipt(
#             grn_no, order_ref, supplier, supplier_email, condition, condition_notes, clean_lines
#         )
#         conn2 = get_conn()
#         try:
#             conn2.execute("UPDATE receipts SET document_path = ? WHERE id = ?", (pdf_path, receipt_id))
#             conn2.commit()
#         finally:
#             conn2.close()
#     except Exception:
#         app.logger.exception("PDF generation failed for receipt %s", receipt_id)

#     emailed = False
#     if pdf_path and condition == 'good':
#         try:
#             send_receipt_email(supplier_email, grn_no, order_ref, pdf_path, receipt_id)
#             emailed = True
#         except NameError:
#             app.logger.warning("send_receipt_email() not defined — skipping email step")

#     return jsonify({
#         'status': 'ok',
#         'receipt_id': receipt_id,
#         'grn_no': grn_no,
#         'order_ref': order_ref,
#         'pdf_generated': bool(pdf_path),
#         'email_queued': emailed,
#     }), 200


# # ---------------------------------------------------------------------
# # GET /receive/<id>/pdf — download the stored PDF
# # ---------------------------------------------------------------------
# @app.route('/receive/<int:receipt_id>/pdf')
# def download_receipt_pdf(receipt_id):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT document_path, grn_no FROM receipts WHERE id = ?", (receipt_id,))
#         row = cur.fetchone()
#     finally:
#         conn.close()

#     if not row or not row['document_path'] or not os.path.exists(row['document_path']):
#         abort(404)

#     return send_file(row['document_path'], as_attachment=False,
#                       download_name=f"{row['grn_no'] or receipt_id}.pdf")


# # ---------------------------------------------------------------------
# # GET /receipt/<grn_no> — printable HTML view
# # ---------------------------------------------------------------------
# @app.route('/receipt/<string:grn_no>')
# def print_receipt(grn_no):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT * FROM receipts WHERE grn_no = ?", (grn_no,))
#         tx = cur.fetchone()
#         if not tx:
#             abort(404)
#         cur.execute("""
#             SELECT rl.sku, i.name AS name, rl.qty, rl.unit, rl.location, rl.batch_id, rl.expiry
#             FROM receipt_lines rl
#             LEFT JOIN items i ON i.sku = rl.sku
#             WHERE rl.receipt_id = ?
#         """, (tx['id'],))
#         lines = [dict(r) for r in cur.fetchall()]
#     finally:
#         conn.close()

#     return render_template('grn_print.html', tx=dict(tx), lines=lines)

# import math
# import os
# import re
# import sqlite3
# from flask import send_file

# # Ensure older databases have all expected columns on receipts
# ensure_columns('receipts', {
#     'grn_no': 'TEXT',
#     'order_ref': 'TEXT',
#     'supplier': 'TEXT',
#     'supplier_email': 'TEXT',
#     'po_no': 'TEXT',
#     'condition_status': 'TEXT',
#     'condition_notes': 'TEXT',
#     'received_by': 'TEXT',
#     'confirmed': 'INTEGER DEFAULT 0',
#     'confirmed_at': 'DATETIME',
#     'document_path': 'TEXT',
#     'email_sent': 'INTEGER DEFAULT 0',
#     'email_error': 'TEXT',
# })

# EMAIL_RE = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')


# def _clean_str(value):
#     if value is None or isinstance(value, (dict, list, bool)):
#         return ''
#     return str(value).strip()


# def _parse_optional_int(value):
#     if value is None or isinstance(value, bool):
#         return None
#     if isinstance(value, int):
#         return value
#     s = _clean_str(value)
#     return int(s) if s.isdigit() else None


# def _get_table_columns(cur, table):
#     cur.execute(f"PRAGMA table_info({table})")
#     return {row['name'] for row in cur.fetchall()}


# def _resolve_location(cur, raw_location_id, raw_location):
#     """
#     Accepts either a numeric location_id or a location name.
#     Returns (location_id, location_name). Raises ValueError if not found.
#     """
#     candidate = raw_location_id if raw_location_id not in (None, '') else raw_location
#     if candidate in (None, ''):
#         return None, ''

#     loc_id = _parse_optional_int(candidate)
#     if loc_id is not None:
#         cur.execute("SELECT id, name FROM locations WHERE id = ?", (loc_id,))
#         row = cur.fetchone()
#         if row:
#             return row['id'], row['name']

#     loc_name = _clean_str(candidate)
#     cur.execute("SELECT id, name FROM locations WHERE LOWER(name) = LOWER(?)", (loc_name,))
#     row = cur.fetchone()
#     if row:
#         return row['id'], row['name']

#     raise ValueError(f"Location '{loc_name}' does not exist")


# # ---------------------------------------------------------------------
# # GET /receive — render Goods Receipt Note page
# # ---------------------------------------------------------------------
# @app.route('/receive', methods=['GET'])
# def receive():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
#         items_list = [dict(r) for r in cur.fetchall()]

#         cur.execute("SELECT id, name FROM locations ORDER BY name ASC")
#         locations_list = [dict(r) for r in cur.fetchall()]
#     except Exception:
#         app.logger.exception("Failed to load receive page data")
#         items_list, locations_list = [], []
#     finally:
#         conn.close()

#     return render_template(
#         'receive.html',
#         items=items_list,
#         locations=locations_list,
#         user=session.get('username'),
#         receipt={'id': ''},
#         csrf_token=generate_csrf()
#     )


# # ---------------------------------------------------------------------
# # POST /api/receive — confirm the GRN: save lines, update stock,
# # generate the PDF, email the supplier if condition is good.
# # ---------------------------------------------------------------------
# @app.route('/api/receive', methods=['POST'])
# def api_receive():
#     data = request.get_json(silent=True)
#     if not isinstance(data, dict):
#         return jsonify({'status': 'error', 'message': 'Invalid JSON payload.'}), 400

#     supplier = _clean_str(data.get('supplier'))
#     supplier_email = _clean_str(data.get('supplier_email'))
#     po_ref = _clean_str(data.get('po_ref'))
#     condition = (_clean_str(data.get('condition')) or 'good').lower()
#     condition_notes = _clean_str(data.get('condition_notes'))
#     confirmed_by = _clean_str(session.get('username')) or _clean_str(data.get('confirmed_by')) or 'web'
#     raw_lines = data.get('lines')

#     if not supplier:
#         return jsonify({'status': 'error', 'message': 'Supplier name is required.'}), 400
#     if not supplier_email or not EMAIL_RE.match(supplier_email):
#         return jsonify({'status': 'error', 'message': 'A valid supplier email is required.'}), 400
#     if condition not in ('good', 'damaged'):
#         return jsonify({'status': 'error', 'message': 'Invalid receipt condition.'}), 400
#     if not isinstance(raw_lines, list) or len(raw_lines) == 0:
#         return jsonify({'status': 'error', 'message': 'At least one valid line is required.'}), 400

#     # Step 1: Validate all lines and inspect schema on a read-only connection
#     # BEFORE allocating sequence numbers or opening a write transaction.
#     clean_lines = []
#     line_errors = {}

#     read_conn = get_conn()
#     try:
#         cur = read_conn.cursor()
#         rl_cols = _get_table_columns(cur, 'receipt_lines')
#         sl_cols = _get_table_columns(cur, 'stock_ledger')

#         for idx, ln in enumerate(raw_lines):
#             errs = []
#             if not isinstance(ln, dict):
#                 line_errors[str(idx)] = ['Invalid line item format']
#                 continue

#             sku = _clean_str(ln.get('sku') or ln.get('item_sku'))
#             if not sku:
#                 errs.append('SKU is required')

#             raw_qty = ln.get('qty')
#             qty = 0.0
#             if isinstance(raw_qty, bool) or raw_qty is None:
#                 errs.append('Quantity must be a valid number')
#             else:
#                 try:
#                     qty = float(raw_qty)
#                     if not math.isfinite(qty) or qty <= 0:
#                         errs.append('Quantity must be greater than 0')
#                 except (TypeError, ValueError):
#                     errs.append('Quantity must be a valid number')

#             clean_qty = int(qty) if math.isfinite(qty) and qty > 0 and qty.is_integer() else qty

#             location_id = None
#             location_name = ''
#             raw_loc_id = ln.get('location_id')
#             raw_loc = ln.get('location')
#             try:
#                 location_id, location_name = _resolve_location(cur, raw_loc_id, raw_loc)
#             except ValueError as loc_err:
#                 if 'location_id' in rl_cols:
#                     errs.append(str(loc_err))
#                 else:
#                     location_name = _clean_str(raw_loc or raw_loc_id)

#             item_row = None
#             if sku:
#                 cur.execute("SELECT sku, name, unit FROM items WHERE sku = ?", (sku,))
#                 item_row = cur.fetchone()

#             if errs:
#                 line_errors[str(idx)] = errs
#                 continue

#             unit = (
#                 _clean_str(ln.get('unit'))
#                 or (item_row['unit'] if item_row and item_row['unit'] else 'pcs')
#             )
#             batch_no = _clean_str(ln.get('batch_no') or ln.get('batch_id') or ln.get('batch')) or None
#             expiry = _clean_str(ln.get('expiry')) or None

#             clean_lines.append({
#                 'sku': sku,
#                 'item_sku': sku,
#                 'qty': clean_qty,
#                 'unit': unit,
#                 'location_id': location_id,
#                 'location': location_name or None,
#                 'batch_id': batch_no,
#                 'batch_no': batch_no,
#                 'expiry': expiry,
#             })
#     except Exception:
#         app.logger.exception("Failed to validate GRN payload")
#         return jsonify({'status': 'error', 'message': 'Failed to validate receipt lines.'}), 500
#     finally:
#         read_conn.close()

#     if line_errors:
#         return jsonify({
#             'status': 'error',
#             'message': 'Please fix the highlighted line errors.',
#             'errors': line_errors,
#         }), 400

#     if not clean_lines:
#         return jsonify({'status': 'error', 'message': 'At least one valid line is required.'}), 400

#     # Step 2: Allocate sequence numbers on their own short connection
#     # before opening the main write transaction (prevents "database is locked").
#     try:
#         grn_no = generate_grn_no()
#         order_ref = po_ref or generate_order_ref()
#     except sqlite3.OperationalError:
#         app.logger.exception("Could not allocate GRN/order sequence")
#         return jsonify({'status': 'error', 'message': 'Database was busy, please try again.'}), 503

#     # Step 3: Persist header, items, lines, and stock_ledger atomically.
#     conn = get_conn()
#     try:
#         cur = conn.cursor()

#         receipt_no = f"RCPT-{grn_no}"
#         cur.execute("""
#             INSERT INTO receipts (
#                 receipt_no, grn_no, order_ref, supplier, supplier_email, po_no,
#                 condition_status, condition_notes, received_by,
#                 confirmed, confirmed_at, created_at
#             ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, datetime('now'), datetime('now'))
#         """, (
#             receipt_no, grn_no, order_ref, supplier, supplier_email, po_ref,
#             condition, condition_notes, confirmed_by
#         ))
#         receipt_id = cur.lastrowid

#         for ln in clean_lines:
#             # Update item on_hand FIRST (or create item if new SKU) so any
#             # foreign key on receipt_lines/stock_ledger referencing items(sku) succeeds.
#             cur.execute(
#                 "UPDATE items SET on_hand = COALESCE(on_hand, 0) + ?, updated_at = datetime('now') WHERE sku = ?",
#                 (ln['qty'], ln['sku'])
#             )
#             if cur.rowcount == 0:
#                 cur.execute("""
#                     INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
#                     VALUES (?, ?, ?, '', ?, NULL, datetime('now'), datetime('now'))
#                 """, (ln['sku'], ln['sku'], ln['unit'], ln['qty']))

#             # Build receipt_lines INSERT using only columns that exist in the live DB
#             rl_data = {'receipt_id': receipt_id}
#             if 'sku' in rl_cols:
#                 rl_data['sku'] = ln['sku']
#             if 'item_sku' in rl_cols:
#                 rl_data['item_sku'] = ln['item_sku']
#             if 'qty' in rl_cols:
#                 rl_data['qty'] = ln['qty']
#             if 'unit' in rl_cols:
#                 rl_data['unit'] = ln['unit']
#             if 'location_id' in rl_cols:
#                 rl_data['location_id'] = ln['location_id']
#             if 'location' in rl_cols:
#                 rl_data['location'] = ln['location']
#             if 'batch_no' in rl_cols:
#                 rl_data['batch_no'] = ln['batch_no']
#             if 'batch_id' in rl_cols:
#                 rl_data['batch_id'] = ln['batch_id']
#             if 'expiry' in rl_cols:
#                 rl_data['expiry'] = ln['expiry']

#             rl_cols_sql = ', '.join(rl_data.keys())
#             rl_placeholders = ', '.join('?' for _ in rl_data)
#             cur.execute(
#                 f"INSERT INTO receipt_lines ({rl_cols_sql}) VALUES ({rl_placeholders})",
#                 tuple(rl_data.values())
#             )

#             # Build stock_ledger INSERT using only columns that exist in the live DB
#             sl_data = {}
#             if 'sku' in sl_cols:
#                 sl_data['sku'] = ln['sku']
#             if 'item_sku' in sl_cols:
#                 sl_data['item_sku'] = ln['item_sku']
#             if 'qty' in sl_cols:
#                 sl_data['qty'] = abs(ln['qty'])
#             if 'txn_type' in sl_cols:
#                 sl_data['txn_type'] = 'RECEIVE'
#             if 'location_id' in sl_cols and ln['location_id'] is not None:
#                 sl_data['location_id'] = ln['location_id']
#             if 'to_location_id' in sl_cols and ln['location_id'] is not None:
#                 sl_data['to_location_id'] = ln['location_id']
#             if 'reference' in sl_cols:
#                 sl_data['reference'] = grn_no
#             if 'batch_no' in sl_cols:
#                 sl_data['batch_no'] = ln['batch_no']
#             if 'created_by' in sl_cols:
#                 sl_data['created_by'] = confirmed_by
#             if 'notes' in sl_cols:
#                 sl_data['notes'] = f"GRN {grn_no}"

#             sl_cols_list = list(sl_data.keys())
#             sl_vals_sql = ['?' for _ in sl_cols_list]
#             if 'when_ts' in sl_cols:
#                 sl_cols_list.append('when_ts')
#                 sl_vals_sql.append("datetime('now')")

#             cur.execute(
#                 f"INSERT INTO stock_ledger ({', '.join(sl_cols_list)}) VALUES ({', '.join(sl_vals_sql)})",
#                 tuple(sl_data.values())
#             )

#         conn.commit()
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to process GRN")
#         return jsonify({'status': 'error', 'message': 'Failed to process GRN.'}), 500
#     finally:
#         conn.close()

#     # Step 4: PDF generation and email happen AFTER commit & close.
#     pdf_path = None
#     try:
#         pdf_path = generate_pdf_for_receipt(
#             grn_no, order_ref, supplier, supplier_email, condition, condition_notes, clean_lines
#         )
#         if pdf_path:
#             conn2 = get_conn()
#             try:
#                 conn2.execute("UPDATE receipts SET document_path = ? WHERE id = ?", (pdf_path, receipt_id))
#                 conn2.commit()
#             finally:
#                 conn2.close()
#     except Exception:
#         app.logger.exception("PDF generation failed for receipt %s", receipt_id)

#     emailed = False
#     if pdf_path and condition == 'good':
#         try:
#             emailed = bool(send_receipt_email(supplier_email, grn_no, order_ref, pdf_path, receipt_id))
#         except Exception:
#             app.logger.exception("Failed to queue receipt email for %s", grn_no)

#     return jsonify({
#         'status': 'ok',
#         'receipt_id': receipt_id,
#         'grn_no': grn_no,
#         'order_ref': order_ref,
#         'condition': condition,
#         'pdf_generated': bool(pdf_path),
#         'email_queued': emailed,
#     }), 200


# # ---------------------------------------------------------------------
# # GET /receive/<id>/pdf — download the stored PDF
# # ---------------------------------------------------------------------
# @app.route('/receive/<int:receipt_id>/pdf')
# def download_receipt_pdf(receipt_id):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT document_path, grn_no FROM receipts WHERE id = ?", (receipt_id,))
#         row = cur.fetchone()
#     finally:
#         conn.close()

#     if not row or not row['document_path'] or not os.path.isfile(row['document_path']):
#         abort(404)

#     return send_file(
#         row['document_path'],
#         as_attachment=False,
#         download_name=f"{row['grn_no'] or receipt_id}.pdf"
#     )


# # ---------------------------------------------------------------------
# # GET /receipt/<grn_no> — printable HTML view
# # ---------------------------------------------------------------------
# @app.route('/receipt/<string:grn_no>')
# def print_receipt(grn_no):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT * FROM receipts WHERE grn_no = ?", (grn_no,))
#         tx = cur.fetchone()
#         if not tx:
#             abort(404)

#         rl_cols = _get_table_columns(cur, 'receipt_lines')

#         if 'item_sku' in rl_cols and 'sku' in rl_cols:
#             sku_expr = "COALESCE(NULLIF(rl.item_sku, ''), rl.sku)"
#         elif 'item_sku' in rl_cols:
#             sku_expr = "rl.item_sku"
#         else:
#             sku_expr = "rl.sku"

#         unit_expr = (
#             "COALESCE(NULLIF(rl.unit, ''), i.unit, 'pcs')"
#             if 'unit' in rl_cols
#             else "COALESCE(i.unit, 'pcs')"
#         )

#         if 'batch_no' in rl_cols and 'batch_id' in rl_cols:
#             batch_expr = "COALESCE(NULLIF(rl.batch_no, ''), rl.batch_id, '')"
#         elif 'batch_no' in rl_cols:
#             batch_expr = "COALESCE(rl.batch_no, '')"
#         elif 'batch_id' in rl_cols:
#             batch_expr = "COALESCE(rl.batch_id, '')"
#         else:
#             batch_expr = "''"

#         expiry_expr = "COALESCE(rl.expiry, '')" if 'expiry' in rl_cols else "''"

#         joins = [f"LEFT JOIN items i ON i.sku = {sku_expr}"]
#         if 'location_id' in rl_cols:
#             loc_cols = _get_table_columns(cur, 'locations')
#             joins.append("LEFT JOIN locations l ON l.id = rl.location_id")
#             if 'location' in rl_cols:
#                 loc_expr = "COALESCE(NULLIF(l.name, ''), rl.location, '')"
#             elif 'code' in loc_cols:
#                 loc_expr = "COALESCE(NULLIF(l.name, ''), NULLIF(l.code, ''), '')"
#             else:
#                 loc_expr = "COALESCE(l.name, '')"
#         elif 'location' in rl_cols:
#             loc_expr = "COALESCE(rl.location, '')"
#         else:
#             loc_expr = "''"

#         cur.execute(f"""
#             SELECT {sku_expr} AS sku,
#                    COALESCE(NULLIF(i.name, ''), {sku_expr}) AS name,
#                    rl.qty,
#                    {unit_expr} AS unit,
#                    {loc_expr} AS location,
#                    {batch_expr} AS batch_id,
#                    {expiry_expr} AS expiry
#             FROM receipt_lines rl
#             {' '.join(joins)}
#             WHERE rl.receipt_id = ?
#         """, (tx['id'],))
#         lines = [dict(r) for r in cur.fetchall()]
#     finally:
#         conn.close()

#     return render_template('grn_print.html', tx=dict(tx), lines=lines)




import math
import os
import re
import sqlite3
from datetime import datetime
from flask import abort, jsonify, render_template, request, send_file, session

# Ensure older databases have all expected columns on receipts
ensure_columns('receipts', {
    'grn_no': 'TEXT',
    'order_ref': 'TEXT',
    'supplier': 'TEXT',
    'supplier_email': 'TEXT',
    'po_no': 'TEXT',
    'condition_status': 'TEXT',
    'condition_notes': 'TEXT',
    'received_by': 'TEXT',
    'confirmed': 'INTEGER DEFAULT 0',
    'confirmed_at': 'DATETIME',
    'document_path': 'TEXT',
    'email_sent': 'INTEGER DEFAULT 0',
    'email_error': 'TEXT',
})

EMAIL_RE = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
ISO_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
SAFE_FILENAME_RE = re.compile(r'[^A-Za-z0-9_.-]+')
SKU_RE = re.compile(r'^[A-Za-z0-9_-]+$')


def _clean_str(value):
    if value is None or isinstance(value, (dict, list, bool)):
        return ''
    return str(value).strip()


def _parse_optional_int(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    s = _clean_str(value)
    return int(s) if (s.isascii() and s.isdigit()) else None


def _normalize_qty(val):
    rounded = round(float(val), 4)
    return int(rounded) if rounded.is_integer() else rounded


def _get_table_columns(cur, table):
    cur.execute(f"PRAGMA table_info({table})")
    return {row['name'] for row in cur.fetchall()}


def _resolve_location(cur, raw_location_id, raw_location):
    """
    Accepts either a numeric location_id, a location name, or a location code.
    Returns (location_id, location_name). Raises ValueError if not found or invalid.
    """
    if isinstance(raw_location_id, bool) or isinstance(raw_location, bool):
        raise ValueError("Invalid location value")

    candidate = raw_location_id if _clean_str(raw_location_id) != '' else raw_location
    if candidate is None or _clean_str(candidate) == '':
        return None, ''

    loc_id = _parse_optional_int(candidate)
    if loc_id is not None:
        cur.execute("SELECT id, name FROM locations WHERE id = ?", (loc_id,))
        row = cur.fetchone()
        if row:
            return row['id'], row['name']

    loc_text = _clean_str(candidate)
    loc_cols = _get_table_columns(cur, 'locations')
    if 'code' in loc_cols:
        cur.execute(
            "SELECT id, name FROM locations WHERE LOWER(name) = LOWER(?) OR LOWER(code) = LOWER(?)",
            (loc_text, loc_text)
        )
    else:
        cur.execute("SELECT id, name FROM locations WHERE LOWER(name) = LOWER(?)", (loc_text,))
    row = cur.fetchone()
    if row:
        return row['id'], row['name']

    raise ValueError(f"Location '{loc_text}' does not exist")


# ---------------------------------------------------------------------
# GET /receive — render Goods Receipt Note page
# ---------------------------------------------------------------------
@app.route('/receive', methods=['GET'])
def receive():
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT sku, name, unit FROM items ORDER BY LOWER(name) ASC, LOWER(sku) ASC")
        items_list = [dict(r) for r in cur.fetchall()]

        loc_cols = _get_table_columns(cur, 'locations')
        code_sel = "code," if 'code' in loc_cols else "'' AS code,"
        cur.execute(f"SELECT id, {code_sel} name FROM locations ORDER BY LOWER(name) ASC")
        locations_list = [dict(r) for r in cur.fetchall()]
    except Exception:
        app.logger.exception("Failed to load receive page data")
        items_list, locations_list = [], []
    finally:
        conn.close()

    return render_template(
        'receive.html',
        items=items_list,
        locations=locations_list,
        user=session.get('username'),
        receipt={'id': ''},
        csrf_token=generate_csrf()
    )


# ---------------------------------------------------------------------
# POST /api/receive — confirm the GRN: save lines, update stock,
# generate the PDF, email the supplier if condition is good.
# ---------------------------------------------------------------------
@app.route('/api/receive', methods=['POST'])
def api_receive():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'status': 'error', 'message': 'Invalid JSON payload.'}), 400

    supplier = _clean_str(data.get('supplier'))
    supplier_email = _clean_str(data.get('supplier_email'))
    po_ref = _clean_str(data.get('po_ref'))
    condition = (_clean_str(data.get('condition')) or 'good').lower()
    condition_notes = _clean_str(data.get('condition_notes'))
    confirmed_by = _clean_str(session.get('username')) or _clean_str(data.get('confirmed_by')) or 'web'
    raw_lines = data.get('lines')

    if not supplier:
        return jsonify({'status': 'error', 'message': 'Supplier name is required.'}), 400
    if not supplier_email or not EMAIL_RE.match(supplier_email):
        return jsonify({'status': 'error', 'message': 'A valid supplier email is required.'}), 400
    if condition not in ('good', 'damaged'):
        return jsonify({'status': 'error', 'message': 'Invalid receipt condition.'}), 400
    if not isinstance(raw_lines, list) or len(raw_lines) == 0:
        return jsonify({'status': 'error', 'message': 'At least one valid line is required.'}), 400

    # Step 1: Validate all lines and inspect schema on a read-only connection
    # BEFORE allocating sequence numbers or opening a write transaction.
    clean_lines = []
    line_errors = {}

    read_conn = get_conn()
    try:
        cur = read_conn.cursor()
        rl_cols = _get_table_columns(cur, 'receipt_lines')
        sl_cols = _get_table_columns(cur, 'stock_ledger')

        for idx, ln in enumerate(raw_lines):
            errs = []
            if not isinstance(ln, dict):
                line_errors[str(idx)] = ['Invalid line item format']
                continue

            sku = _clean_str(ln.get('sku') or ln.get('item_sku'))
            item_row = None
            if not sku:
                errs.append('SKU is required')
            else:
                cur.execute("SELECT sku, name, unit FROM items WHERE LOWER(sku) = LOWER(?)", (sku,))
                item_row = cur.fetchone()
                if item_row:
                    sku = item_row['sku']  # canonical DB casing
                elif not SKU_RE.match(sku) or sku.lower() == 'adjust':
                    errs.append('SKU may only contain letters, numbers, hyphens, and underscores')

            raw_qty = ln.get('qty')
            clean_qty = 0
            if isinstance(raw_qty, bool) or raw_qty is None or _clean_str(raw_qty) == '':
                errs.append('Quantity must be a valid number')
            else:
                try:
                    qty = float(raw_qty)
                    if not math.isfinite(qty) or qty <= 0:
                        errs.append('Quantity must be greater than 0')
                    else:
                        clean_qty = _normalize_qty(qty)
                        if clean_qty <= 0:
                            errs.append('Quantity must be greater than 0')
                except (TypeError, ValueError):
                    errs.append('Quantity must be a valid number')

            location_id = None
            location_name = ''
            raw_loc_id = ln.get('location_id')
            raw_loc = ln.get('location')
            try:
                location_id, location_name = _resolve_location(cur, raw_loc_id, raw_loc)
            except ValueError as loc_err:
                if 'location_id' in rl_cols:
                    errs.append(str(loc_err))
                else:
                    location_name = _clean_str(raw_loc or raw_loc_id)

            expiry = _clean_str(ln.get('expiry')) or None
            if expiry:
                if not ISO_DATE_RE.match(expiry):
                    errs.append('Expiry date must use YYYY-MM-DD format')
                else:
                    try:
                        datetime.strptime(expiry, '%Y-%m-%d')
                    except ValueError:
                        errs.append('Expiry date is not a valid calendar date')

            if errs:
                line_errors[str(idx)] = errs
                continue

            unit = (
                _clean_str(ln.get('unit'))
                or (item_row['unit'] if item_row and item_row['unit'] else 'pcs')
            )
            batch_no = _clean_str(ln.get('batch_no') or ln.get('batch_id') or ln.get('batch')) or None

            clean_lines.append({
                'sku': sku,
                'item_sku': sku,
                'qty': clean_qty,
                'unit': unit,
                'location_id': location_id,
                'location': location_name or None,
                'batch_id': batch_no,
                'batch_no': batch_no,
                'expiry': expiry,
            })
    except Exception:
        app.logger.exception("Failed to validate GRN payload")
        return jsonify({'status': 'error', 'message': 'Failed to validate receipt lines.'}), 500
    finally:
        read_conn.close()

    if line_errors:
        return jsonify({
            'status': 'error',
            'message': 'Please fix the highlighted line errors.',
            'errors': line_errors,
        }), 400

    if not clean_lines:
        return jsonify({'status': 'error', 'message': 'At least one valid line is required.'}), 400

    # Step 2: Allocate sequence numbers on their own short connection
    # before opening the main write transaction (prevents "database is locked").
    try:
        grn_no = generate_grn_no()
        order_ref = po_ref or generate_order_ref()
    except sqlite3.OperationalError:
        app.logger.exception("Could not allocate GRN/order sequence")
        return jsonify({'status': 'error', 'message': 'Database was busy, please try again.'}), 503

    # Step 3: Persist header, items, lines, and stock_ledger atomically.
    conn = get_conn()
    try:
        cur = conn.cursor()

        receipt_no = f"RCPT-{grn_no}"
        cur.execute("""
            INSERT INTO receipts (
                receipt_no, grn_no, order_ref, supplier, supplier_email, po_no,
                condition_status, condition_notes, received_by,
                confirmed, confirmed_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, datetime('now'), datetime('now'))
        """, (
            receipt_no, grn_no, order_ref, supplier, supplier_email, po_ref,
            condition, condition_notes, confirmed_by
        ))
        receipt_id = cur.lastrowid

        for ln in clean_lines:
            # Update item on_hand FIRST (or create item if new SKU) so any
            # foreign key on receipt_lines/stock_ledger referencing items(sku) succeeds.
            cur.execute(
                "UPDATE items SET on_hand = COALESCE(on_hand, 0) + ?, updated_at = datetime('now') WHERE sku = ?",
                (ln['qty'], ln['sku'])
            )
            if cur.rowcount == 0:
                cur.execute("""
                    INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
                    VALUES (?, ?, ?, '', ?, NULL, datetime('now'), datetime('now'))
                """, (ln['sku'], ln['sku'], ln['unit'], ln['qty']))

            # Build receipt_lines INSERT using only columns that exist in the live DB
            rl_data = {'receipt_id': receipt_id}
            if 'sku' in rl_cols:
                rl_data['sku'] = ln['sku']
            if 'item_sku' in rl_cols:
                rl_data['item_sku'] = ln['item_sku']
            if 'qty' in rl_cols:
                rl_data['qty'] = ln['qty']
            if 'unit' in rl_cols:
                rl_data['unit'] = ln['unit']
            if 'location_id' in rl_cols:
                rl_data['location_id'] = ln['location_id']
            if 'location' in rl_cols:
                rl_data['location'] = ln['location']
            if 'batch_no' in rl_cols:
                rl_data['batch_no'] = ln['batch_no']
            if 'batch_id' in rl_cols:
                rl_data['batch_id'] = ln['batch_id']
            if 'expiry' in rl_cols:
                rl_data['expiry'] = ln['expiry']

            rl_cols_sql = ', '.join(rl_data.keys())
            rl_placeholders = ', '.join('?' for _ in rl_data)
            cur.execute(
                f"INSERT INTO receipt_lines ({rl_cols_sql}) VALUES ({rl_placeholders})",
                tuple(rl_data.values())
            )

            # Build stock_ledger INSERT using only columns that exist in the live DB
            sl_data = {}
            if 'sku' in sl_cols:
                sl_data['sku'] = ln['sku']
            if 'item_sku' in sl_cols:
                sl_data['item_sku'] = ln['item_sku']
            if 'qty' in sl_cols:
                sl_data['qty'] = abs(ln['qty'])
            if 'txn_type' in sl_cols:
                sl_data['txn_type'] = 'RECEIVE'
            if 'movement_type' in sl_cols:
                sl_data['movement_type'] = 'RECEIVE'
            if 'location_id' in sl_cols and ln['location_id'] is not None:
                sl_data['location_id'] = ln['location_id']
            if 'to_location_id' in sl_cols and ln['location_id'] is not None:
                sl_data['to_location_id'] = ln['location_id']
            if 'reference' in sl_cols:
                sl_data['reference'] = grn_no
            if 'batch_no' in sl_cols:
                sl_data['batch_no'] = ln['batch_no']
            if 'batch_id' in sl_cols:
                sl_data['batch_id'] = ln['batch_id']
            if 'created_by' in sl_cols:
                sl_data['created_by'] = confirmed_by
            if 'notes' in sl_cols:
                sl_data['notes'] = f"GRN {grn_no}"

            sl_cols_list = list(sl_data.keys())
            sl_vals_sql = ['?' for _ in sl_cols_list]
            if 'when_ts' in sl_cols:
                sl_cols_list.append('when_ts')
                sl_vals_sql.append("datetime('now')")
            if 'created_at' in sl_cols:
                sl_cols_list.append('created_at')
                sl_vals_sql.append("datetime('now')")

            cur.execute(
                f"INSERT INTO stock_ledger ({', '.join(sl_cols_list)}) VALUES ({', '.join(sl_vals_sql)})",
                tuple(sl_data.values())
            )

        conn.commit()
    except sqlite3.OperationalError:
        conn.rollback()
        app.logger.exception("Database busy while processing GRN")
        return jsonify({'status': 'error', 'message': 'Database was busy, please try again.'}), 503
    except sqlite3.IntegrityError:
        conn.rollback()
        app.logger.exception("Integrity error while processing GRN %s", grn_no)
        return jsonify({'status': 'error', 'message': 'Duplicate receipt reference or constraint conflict. Please retry.'}), 409
    except Exception:
        conn.rollback()
        app.logger.exception("Failed to process GRN")
        return jsonify({'status': 'error', 'message': 'Failed to process GRN.'}), 500
    finally:
        conn.close()

    # Step 4: PDF generation and email happen AFTER commit & close.
    pdf_path = None
    try:
        pdf_path = generate_pdf_for_receipt(
            grn_no, order_ref, supplier, supplier_email, condition, condition_notes, clean_lines
        )
        if pdf_path:
            conn2 = get_conn()
            try:
                conn2.execute("UPDATE receipts SET document_path = ? WHERE id = ?", (pdf_path, receipt_id))
                conn2.commit()
            finally:
                conn2.close()
    except Exception:
        app.logger.exception("PDF generation failed for receipt %s", receipt_id)

    emailed = False
    if pdf_path and condition == 'good':
        try:
            emailed = bool(send_receipt_email(supplier_email, grn_no, order_ref, pdf_path, receipt_id))
        except Exception as err:
            app.logger.exception("Failed to queue receipt email for %s", grn_no)
            conn3 = get_conn()
            try:
                conn3.execute(
                    "UPDATE receipts SET email_error = ? WHERE id = ?",
                    (str(err)[:500], receipt_id)
                )
                conn3.commit()
            except Exception:
                app.logger.exception("Failed to record email_error for receipt %s", receipt_id)
            finally:
                conn3.close()

    return jsonify({
        'status': 'ok',
        'receipt_id': receipt_id,
        'grn_no': grn_no,
        'order_ref': order_ref,
        'condition': condition,
        'pdf_generated': bool(pdf_path),
        'email_queued': emailed,
    }), 200


# ---------------------------------------------------------------------
# GET /receive/<id>/pdf — download the stored PDF
# ---------------------------------------------------------------------
@app.route('/receive/<int:receipt_id>/pdf')
def download_receipt_pdf(receipt_id):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT document_path, grn_no FROM receipts WHERE id = ?", (receipt_id,))
        row = cur.fetchone()
    finally:
        conn.close()

    if not row or not row['document_path']:
        abort(404)

    real_path = os.path.realpath(row['document_path'])
    if not real_path.lower().endswith('.pdf') or not os.path.isfile(real_path):
        abort(404)

    safe_name = SAFE_FILENAME_RE.sub('_', str(row['grn_no'] or receipt_id))
    return send_file(
        real_path,
        mimetype='application/pdf',
        as_attachment=False,
        download_name=f"{safe_name}.pdf"
    )


# ---------------------------------------------------------------------
# GET /receipt/<grn_no> — printable HTML view
# ---------------------------------------------------------------------
@app.route('/receipt/<string:grn_no>')
def print_receipt(grn_no):
    grn_no = _clean_str(grn_no)
    if not grn_no:
        abort(404)

    tx = None
    lines = []
    db_failed = False

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM receipts WHERE LOWER(grn_no) = LOWER(?)", (grn_no,))
        tx_row = cur.fetchone()
        if tx_row:
            tx = dict(tx_row)
            rl_cols = _get_table_columns(cur, 'receipt_lines')

            if 'item_sku' in rl_cols and 'sku' in rl_cols:
                sku_expr = "COALESCE(NULLIF(rl.item_sku, ''), rl.sku)"
            elif 'item_sku' in rl_cols:
                sku_expr = "rl.item_sku"
            else:
                sku_expr = "rl.sku"

            unit_expr = (
                "COALESCE(NULLIF(rl.unit, ''), i.unit, 'pcs')"
                if 'unit' in rl_cols
                else "COALESCE(i.unit, 'pcs')"
            )

            if 'batch_no' in rl_cols and 'batch_id' in rl_cols:
                batch_expr = "COALESCE(NULLIF(rl.batch_no, ''), rl.batch_id, '')"
            elif 'batch_no' in rl_cols:
                batch_expr = "COALESCE(rl.batch_no, '')"
            elif 'batch_id' in rl_cols:
                batch_expr = "COALESCE(rl.batch_id, '')"
            else:
                batch_expr = "''"

            expiry_expr = "COALESCE(rl.expiry, '')" if 'expiry' in rl_cols else "''"

            joins = [f"LEFT JOIN items i ON i.sku = {sku_expr}"]
            if 'location_id' in rl_cols:
                loc_cols = _get_table_columns(cur, 'locations')
                joins.append("LEFT JOIN locations l ON l.id = rl.location_id")
                if 'location' in rl_cols:
                    loc_expr = "COALESCE(NULLIF(l.name, ''), rl.location, '')"
                elif 'code' in loc_cols:
                    loc_expr = "COALESCE(NULLIF(l.name, ''), NULLIF(l.code, ''), '')"
                else:
                    loc_expr = "COALESCE(l.name, '')"
            elif 'location' in rl_cols:
                loc_expr = "COALESCE(rl.location, '')"
            else:
                loc_expr = "''"

            cur.execute(f"""
                SELECT {sku_expr} AS sku,
                       COALESCE(NULLIF(i.name, ''), {sku_expr}) AS name,
                       rl.qty,
                       {unit_expr} AS unit,
                       {loc_expr} AS location,
                       {batch_expr} AS batch_id,
                       {expiry_expr} AS expiry
                FROM receipt_lines rl
                {' '.join(joins)}
                WHERE rl.receipt_id = ?
            """, (tx['id'],))

            for r in cur.fetchall():
                d = dict(r)
                try:
                    d['qty'] = _normalize_qty(d['qty'] or 0)
                except (TypeError, ValueError):
                    pass
                lines.append(d)
    except Exception:
        db_failed = True
        app.logger.exception("Failed to load receipt %s for printing", grn_no)
    finally:
        conn.close()

    if db_failed:
        abort(500)
    if not tx:
        abort(404)

    return render_template('grn_print.html', tx=tx, lines=lines)
# import os
# from datetime import datetime, timezone

# from flask import render_template, request, jsonify, session, abort, send_file
# from reportlab.lib.pagesizes import A4
# from reportlab.pdfgen import canvas

# OUT_DIR = os.path.join(os.getcwd(), 'generated_docs')
# os.makedirs(OUT_DIR, exist_ok=True)


# # ---------------------------------------------------------------------
# # Sequence-based GRN / Order Ref generators (no duplicates elsewhere!)
# # ---------------------------------------------------------------------
# def next_sequence(name):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("BEGIN IMMEDIATE")
#         cur.execute("SELECT last FROM sequences WHERE name = ?", (name,))
#         row = cur.fetchone()
#         if row is None:
#             val = 1
#             cur.execute("INSERT INTO sequences (name, last) VALUES (?, ?)", (name, val))
#         else:
#             val = int(row['last']) + 1
#             cur.execute("UPDATE sequences SET last = ? WHERE name = ?", (val, name))
#         conn.commit()
#         return val
#     finally:
#         conn.close()


# def generate_grn_no():
#     seq = next_sequence('grn')
#     return f"GRN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{seq:04d}"


# def generate_order_ref():
#     seq = next_sequence('order_ref')
#     return f"ORD-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{seq:04d}"


# # ---------------------------------------------------------------------
# # PDF generator — ONE definition only, 7 positional args
# # ---------------------------------------------------------------------
# def generate_pdf_for_receipt(grn_no, order_ref, supplier, supplier_email,
#                               condition, condition_notes, lines):
#     out_path = os.path.join(OUT_DIR, f"{grn_no}.pdf")
#     c = canvas.Canvas(out_path, pagesize=A4)

#     c.setFont("Helvetica-Bold", 14)
#     c.drawString(40, 800, f"Goods Received Note {grn_no}")

#     c.setFont("Helvetica", 10)
#     c.drawString(40, 782, f"Order Ref: {order_ref or ''}")
#     c.drawString(300, 782, f"Date: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
#     c.drawString(40, 767, f"Supplier: {supplier or ''}")
#     c.drawString(40, 752, f"Supplier Email: {supplier_email or ''}")
#     c.drawString(40, 737, f"Condition: {condition or 'good'}")
#     if condition_notes:
#         c.drawString(40, 722, f"Notes: {condition_notes[:90]}")

#     y = 695
#     c.setFont("Helvetica-Bold", 10)
#     c.drawString(40, y, "SKU")
#     c.drawString(200, y, "Qty")
#     c.drawString(250, y, "Unit")
#     c.drawString(310, y, "Batch")
#     c.drawString(410, y, "Location")
#     c.setFont("Helvetica", 10)
#     y -= 16

#     for ln in lines:
#         c.drawString(40, y, str(ln.get('sku', '')))
#         c.drawString(200, y, str(ln.get('qty', '')))
#         c.drawString(250, y, str(ln.get('unit', '') or ''))
#         c.drawString(310, y, str(ln.get('batch_id', '') or ''))
#         c.drawString(410, y, str(ln.get('location', '') or ''))
#         y -= 14
#         if y < 60:
#             c.showPage()
#             y = 800

#     c.showPage()
#     c.save()
#     return out_path


# # ---------------------------------------------------------------------
# # GET /receive — load the form
# # ---------------------------------------------------------------------
# @app.route('/receive', methods=['GET'])
# def receive():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
#         items_list = [dict(r) for r in cur.fetchall()]

#         cur.execute("SELECT name FROM locations ORDER BY name ASC")
#         locations_list = [r['name'] for r in cur.fetchall()]
#     except Exception:
#         app.logger.exception("Failed to load receive page data")
#         items_list, locations_list = [], []
#     finally:
#         conn.close()

#     return render_template(
#         'receive.html', items=items_list, locations=locations_list,
#         user=session.get('username'), receipt={'id': ''}, csrf_token=generate_csrf()
#     )


# # ---------------------------------------------------------------------
# # POST /api/receive — confirm the GRN: save lines, update stock,
# # generate the PDF, email the supplier if condition is good.
# # ---------------------------------------------------------------------
# @app.route('/api/receive', methods=['POST'])
# def api_receive():
#     data = request.get_json(silent=True) or {}

#     supplier = (data.get('supplier') or '').strip()
#     supplier_email = (data.get('supplier_email') or '').strip()
#     po_ref = (data.get('po_ref') or '').strip()
#     condition = (data.get('condition') or 'good').strip().lower()
#     condition_notes = (data.get('condition_notes') or '').strip()
#     confirmed_by = (data.get('confirmed_by') or session.get('username') or 'web').strip()
#     lines = data.get('lines') or []

#     if not supplier:
#         return jsonify({'status': 'error', 'message': 'Supplier is required'}), 400
#     if not supplier_email:
#         return jsonify({'status': 'error', 'message': 'Supplier email is required'}), 400
#     if not lines or not any(l.get('sku') and float(l.get('qty', 0) or 0) > 0 for l in lines):
#         return jsonify({'status': 'error', 'message': 'At least one valid line is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()

#         receipt_no = f"RCPT-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
#         cur.execute("INSERT INTO receipts (receipt_no, created_at) VALUES (?, datetime('now'))", (receipt_no,))
#         receipt_id = cur.lastrowid

#         grn_no = generate_grn_no()
#         order_ref = po_ref or generate_order_ref()

#         clean_lines = []
#         for ln in lines:
#             sku = (ln.get('sku') or '').strip()
#             try:
#                 qty = float(ln.get('qty') or 0)
#             except (TypeError, ValueError):
#                 qty = 0
#             if not sku or qty <= 0:
#                 continue

#             unit = (ln.get('unit') or '').strip() or None
#             location = (ln.get('location') or '').strip() or None
#             batch_id = (ln.get('batch') or ln.get('batch_id') or '').strip() or None
#             expiry = (ln.get('expiry') or '').strip() or None

#             cur.execute("""
#                 INSERT INTO receipt_lines (receipt_id, sku, qty, unit, location, batch_id, expiry)
#                 VALUES (?, ?, ?, ?, ?, ?, ?)
#             """, (receipt_id, sku, qty, unit, location, batch_id, expiry))

#             cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) + ?, updated_at = datetime('now') WHERE sku = ?", (qty, sku))
#             if cur.rowcount == 0:
#                 cur.execute("""
#                     INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
#                     VALUES (?, ?, ?, '', ?, NULL, datetime('now'), datetime('now'))
#                 """, (sku, sku, unit or 'pcs', qty))

#             cur.execute("""
#                 INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, reference, batch_no, created_by, when_ts, notes)
#                 VALUES (?, ?, ?, 'RECEIVE', ?, ?, ?, datetime('now'), ?)
#             """, (sku, sku, qty, grn_no, batch_id, confirmed_by, f"GRN {grn_no}"))

#             clean_lines.append({'sku': sku, 'qty': qty, 'unit': unit, 'location': location, 'batch_id': batch_id})

#         cur.execute("""
#             UPDATE receipts
#             SET grn_no = ?, order_ref = ?, supplier = ?, supplier_email = ?, po_no = ?,
#                 condition_status = ?, condition_notes = ?, received_by = ?,
#                 confirmed = 1, confirmed_at = datetime('now')
#             WHERE id = ?
#         """, (grn_no, order_ref, supplier, supplier_email, po_ref,
#               condition, condition_notes, confirmed_by, receipt_id))
#         conn.commit()

#         pdf_path = None
#         try:
#             pdf_path = generate_pdf_for_receipt(
#                 grn_no, order_ref, supplier, supplier_email, condition, condition_notes, clean_lines
#             )
#             cur.execute("UPDATE receipts SET document_path = ? WHERE id = ?", (pdf_path, receipt_id))
#             conn.commit()
#         except Exception:
#             app.logger.exception("PDF generation failed for receipt %s", receipt_id)

#         emailed = False
#         if pdf_path and condition == 'good':
#             try:
#                 send_receipt_email(supplier_email, grn_no, order_ref, pdf_path, receipt_id)
#                 emailed = True
#             except NameError:
#                 app.logger.warning("send_receipt_email() not defined — skipping email step")

#         return jsonify({
#             'status': 'ok',
#             'receipt_id': receipt_id,
#             'grn_no': grn_no,
#             'order_ref': order_ref,
#             'pdf_generated': bool(pdf_path),
#             'email_queued': emailed,
#         }), 200

#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to process GRN")
#         return jsonify({'status': 'error', 'message': 'Failed to process GRN'}), 500
#     finally:
#         conn.close()


# # ---------------------------------------------------------------------
# # GET /receive/<id>/pdf — download the stored PDF
# # ---------------------------------------------------------------------
# @app.route('/receive/<int:receipt_id>/pdf')
# def download_receipt_pdf(receipt_id):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT document_path, grn_no FROM receipts WHERE id = ?", (receipt_id,))
#         row = cur.fetchone()
#     finally:
#         conn.close()

#     if not row or not row['document_path'] or not os.path.exists(row['document_path']):
#         abort(404)

#     return send_file(row['document_path'], as_attachment=False,
#                       download_name=f"{row['grn_no'] or receipt_id}.pdf")


# # ---------------------------------------------------------------------
# # GET /receipt/<grn_no> — printable HTML view
# # ---------------------------------------------------------------------
# @app.route('/receipt/<string:grn_no>')
# def print_receipt(grn_no):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT * FROM receipts WHERE grn_no = ?", (grn_no,))
#         tx = cur.fetchone()
#         if not tx:
#             abort(404)
#         cur.execute("""
#             SELECT rl.sku, i.name AS name, rl.qty, rl.unit, rl.location, rl.batch_id, rl.expiry
#             FROM receipt_lines rl
#             LEFT JOIN items i ON i.sku = rl.sku
#             WHERE rl.receipt_id = ?
#         """, (tx['id'],))
#         lines = [dict(r) for r in cur.fetchall()]
#     finally:
#         conn.close()

#     return render_template('grn_print.html', tx=dict(tx), lines=lines)
# -------------------------------------------------------------------
# Drivers & Vehicles (used to populate the issue/delivery dropdowns)
# -------------------------------------------------------------------
# @app.route('/api/drivers', methods=['GET'])
# def api_list_drivers():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT id, name, phone, license_no FROM drivers ORDER BY name ASC")
#         return jsonify({'status': 'ok', 'drivers': [dict(r) for r in cur.fetchall()]})
#     finally:
#         conn.close()


# @app.route('/api/drivers', methods=['POST'])
# def api_create_driver():
#     data = request.get_json(silent=True) or {}
#     name = (data.get('name') or '').strip()
#     phone = (data.get('phone') or '').strip()
#     license_no = (data.get('license_no') or '').strip()
#     if not name:
#         return jsonify({'status': 'error', 'message': 'Driver name is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("INSERT INTO drivers (name, phone, license_no, created_at) VALUES (?, ?, ?, datetime('now'))",
#                     (name, phone, license_no))
#         conn.commit()
#         return jsonify({'status': 'ok', 'driver': {'id': cur.lastrowid, 'name': name, 'phone': phone, 'license_no': license_no}}), 201
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create driver")
#         return jsonify({'status': 'error', 'message': 'Failed to create driver'}), 500
#     finally:
#         conn.close()


# @app.route('/api/vehicles', methods=['GET'])
# def api_list_vehicles():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT id, reg_no, make_model, capacity FROM vehicles ORDER BY reg_no ASC")
#         return jsonify({'status': 'ok', 'vehicles': [dict(r) for r in cur.fetchall()]})
#     finally:
#         conn.close()


# @app.route('/api/vehicles', methods=['POST'])
# def api_create_vehicle():
#     data = request.get_json(silent=True) or {}
#     reg_no = (data.get('reg_no') or '').strip()
#     make_model = (data.get('make_model') or '').strip()
#     capacity = (data.get('capacity') or '').strip()
#     if not reg_no:
#         return jsonify({'status': 'error', 'message': 'Vehicle registration number is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT COUNT(1) AS cnt FROM vehicles WHERE reg_no = ?", (reg_no,))
#         if cur.fetchone()['cnt'] > 0:
#             return jsonify({'status': 'error', 'message': 'Vehicle already registered'}), 400

#         cur.execute("INSERT INTO vehicles (reg_no, make_model, capacity, created_at) VALUES (?, ?, ?, datetime('now'))",
#                     (reg_no, make_model, capacity))
#         conn.commit()
#         return jsonify({'status': 'ok', 'vehicle': {'id': cur.lastrowid, 'reg_no': reg_no, 'make_model': make_model, 'capacity': capacity}}), 201
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create vehicle")
#         return jsonify({'status': 'error', 'message': 'Failed to create vehicle'}), 500
#     finally:
#         conn.close()


# -------------------------------------------------------------------
# Issue goods / Delivery Note — auto delivery/order no + PDF + optional email
# -------------------------------------------------------------------
# import math
# import os
# import re
# import sqlite3
# from datetime import datetime, timezone
# from flask import abort, jsonify, render_template, request, send_file, session
# from reportlab.lib import colors
# from reportlab.lib.pagesizes import A4
# from reportlab.pdfgen import canvas

# # Policy flags for /api/issue
# ALLOW_UNKNOWN_SKU = False      # Set True if you want missing SKUs auto-created
# ALLOW_NEGATIVE_STOCK = True    # Set False to block issuing more than items.on_hand

# # -------------------------------------------------------------------
# # Shared helpers (keep only ONE copy in app.py if already added for /receive)
# # -------------------------------------------------------------------
# EMAIL_RE = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')


# def _clean_str(value):
#     if value is None or isinstance(value, (dict, list, bool)):
#         return ''
#     return str(value).strip()


# def _parse_optional_int(value):
#     if value is None or isinstance(value, bool):
#         return None
#     if isinstance(value, int):
#         return value
#     s = _clean_str(value)
#     return int(s) if s.isdigit() else None


# def _get_table_columns(cur, table):
#     cur.execute(f"PRAGMA table_info({table})")
#     return {row['name'] for row in cur.fetchall()}


# def _resolve_location(cur, raw_location_id, raw_location):
#     """
#     Accepts either a numeric location_id or a location name.
#     Returns (location_id, location_name). Raises ValueError if not found.
#     """
#     candidate = raw_location_id if raw_location_id not in (None, '') else raw_location
#     if candidate in (None, ''):
#         return None, ''

#     loc_id = _parse_optional_int(candidate)
#     if loc_id is not None:
#         cur.execute("SELECT id, name FROM locations WHERE id = ?", (loc_id,))
#         row = cur.fetchone()
#         if row:
#             return row['id'], row['name']

#     loc_name = _clean_str(candidate)
#     cur.execute("SELECT id, name FROM locations WHERE LOWER(name) = LOWER(?)", (loc_name,))
#     row = cur.fetchone()
#     if row:
#         return row['id'], row['name']

#     raise ValueError(f"Location '{loc_name}' does not exist")


# def _fmt_qty(val):
#     try:
#         num = float(val or 0)
#         return str(int(num)) if num.is_integer() else f"{num:g}"
#     except (TypeError, ValueError):
#         return str(val or '0')


# def _fit_text(c, text, font_name, font_size, max_width):
#     text = str(text or '')
#     if c.stringWidth(text, font_name, font_size) <= max_width:
#         return text
#     ellipsis = '...'
#     while text and c.stringWidth(text + ellipsis, font_name, font_size) > max_width:
#         text = text[:-1]
#     return text + ellipsis


# def _get_docs_dir():
#     folder = globals().get('UPLOAD_DIR') or os.path.join(
#         os.path.dirname(os.path.abspath(__file__)), 'generated_docs'
#     )
#     os.makedirs(folder, exist_ok=True)
#     return folder


# # -------------------------------------------------------------------
# # Drivers & Vehicles API
# # -------------------------------------------------------------------
# @app.route('/api/drivers', methods=['GET'])
# def api_list_drivers():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT id, name, phone, license_no FROM drivers ORDER BY name ASC")
#         return jsonify({'status': 'ok', 'drivers': [dict(r) for r in cur.fetchall()]})
#     except Exception:
#         app.logger.exception("Failed to list drivers")
#         return jsonify({'status': 'error', 'message': 'Failed to load drivers.'}), 500
#     finally:
#         conn.close()


# @app.route('/api/drivers', methods=['POST'])
# def api_create_driver():
#     data = request.get_json(silent=True)
#     if not isinstance(data, dict):
#         return jsonify({'status': 'error', 'message': 'Invalid JSON payload.'}), 400

#     name = _clean_str(data.get('name'))
#     phone = _clean_str(data.get('phone'))
#     license_no = _clean_str(data.get('license_no'))

#     if not name:
#         return jsonify({'status': 'error', 'message': 'Driver name is required.'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute(
#             "INSERT INTO drivers (name, phone, license_no, created_at) VALUES (?, ?, ?, datetime('now'))",
#             (name, phone, license_no)
#         )
#         conn.commit()
#         return jsonify({
#             'status': 'ok',
#             'driver': {
#                 'id': cur.lastrowid,
#                 'name': name,
#                 'phone': phone,
#                 'license_no': license_no,
#             }
#         }), 201
#     except sqlite3.IntegrityError:
#         conn.rollback()
#         return jsonify({'status': 'error', 'message': 'Driver already exists or violates a constraint.'}), 400
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create driver")
#         return jsonify({'status': 'error', 'message': 'Failed to create driver.'}), 500
#     finally:
#         conn.close()


# @app.route('/api/vehicles', methods=['GET'])
# def api_list_vehicles():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT id, reg_no, make_model, capacity FROM vehicles ORDER BY reg_no ASC")
#         return jsonify({'status': 'ok', 'vehicles': [dict(r) for r in cur.fetchall()]})
#     except Exception:
#         app.logger.exception("Failed to list vehicles")
#         return jsonify({'status': 'error', 'message': 'Failed to load vehicles.'}), 500
#     finally:
#         conn.close()


# @app.route('/api/vehicles', methods=['POST'])
# def api_create_vehicle():
#     data = request.get_json(silent=True)
#     if not isinstance(data, dict):
#         return jsonify({'status': 'error', 'message': 'Invalid JSON payload.'}), 400

#     reg_no = _clean_str(data.get('reg_no'))
#     make_model = _clean_str(data.get('make_model'))
#     capacity = _clean_str(data.get('capacity'))

#     if not reg_no:
#         return jsonify({'status': 'error', 'message': 'Vehicle registration number is required.'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT 1 FROM vehicles WHERE LOWER(reg_no) = LOWER(?)", (reg_no,))
#         if cur.fetchone():
#             return jsonify({'status': 'error', 'message': 'Vehicle already registered.'}), 400

#         cur.execute(
#             "INSERT INTO vehicles (reg_no, make_model, capacity, created_at) VALUES (?, ?, ?, datetime('now'))",
#             (reg_no, make_model, capacity)
#         )
#         conn.commit()
#         return jsonify({
#             'status': 'ok',
#             'vehicle': {
#                 'id': cur.lastrowid,
#                 'reg_no': reg_no,
#                 'make_model': make_model,
#                 'capacity': capacity,
#             }
#         }), 201
#     except sqlite3.IntegrityError:
#         conn.rollback()
#         return jsonify({'status': 'error', 'message': 'Vehicle already registered.'}), 400
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create vehicle")
#         return jsonify({'status': 'error', 'message': 'Failed to create vehicle.'}), 500
#     finally:
#         conn.close()


# # -------------------------------------------------------------------
# # Delivery Note PDF generator
# # -------------------------------------------------------------------
# def generate_pdf_for_delivery(
#     delivery_no, order_ref, recipient, recipient_phone, recipient_email,
#     address, driver_name, driver_phone, vehicle_reg, remarks, lines,
#     prepared_by='web'
# ):
#     docs_dir = _get_docs_dir()
#     safe_no = re.sub(r'[^A-Za-z0-9._-]+', '_', str(delivery_no or 'delivery'))
#     pdf_path = os.path.join(docs_dir, f"{safe_no}.pdf")

#     c = canvas.Canvas(pdf_path, pagesize=A4)
#     width, height = A4
#     left = 40
#     right = width - 40
#     now_str = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')

#     def draw_header():
#         c.setFont("Helvetica-Bold", 15)
#         c.drawString(left, height - 48, "Busia County Warehouse")
#         c.setFont("Helvetica", 10)
#         c.drawString(left, height - 66, f"Delivery Note: {delivery_no or ''}")
#         c.drawString(left, height - 80, f"Order / PO Ref: {order_ref or ''}")

#         c.setFont("Helvetica", 9)
#         c.drawRightString(right, height - 48, f"Date: {now_str}")
#         c.drawRightString(right, height - 62, _fit_text(c, f"Recipient: {recipient or ''}", "Helvetica", 9, 250))
#         if recipient_phone:
#             c.drawRightString(right, height - 75, _fit_text(c, f"Phone: {recipient_phone}", "Helvetica", 9, 250))
#         if recipient_email:
#             c.drawRightString(right, height - 88, _fit_text(c, f"Email: {recipient_email}", "Helvetica", 9, 250))
#         if address:
#             c.drawRightString(right, height - 101, _fit_text(c, f"Address: {address}", "Helvetica", 9, 250))

#         c.setStrokeColor(colors.HexColor("#cccccc"))
#         c.line(left, height - 116, right, height - 116)

#     def draw_table_header(y_pos):
#         c.setFillColor(colors.HexColor("#f2f2f2"))
#         c.rect(left, y_pos - 6, right - left, 20, stroke=0, fill=1)
#         c.setFillColor(colors.black)
#         c.setFont("Helvetica-Bold", 9)
#         c.drawString(left + 4, y_pos, "SKU")
#         c.drawString(130, y_pos, "Description")
#         c.drawString(308, y_pos, "Batch")
#         c.drawRightString(442, y_pos, "Qty")
#         c.drawString(456, y_pos, "Location")
#         c.setStrokeColor(colors.HexColor("#999999"))
#         c.line(left, y_pos - 6, right, y_pos - 6)
#         return y_pos - 22

#     draw_header()
#     y = draw_table_header(height - 140)
#     c.setStrokeColor(colors.HexColor("#e5e5e5"))

#     for ln in (lines or []):
#         if y < 120:
#             c.showPage()
#             draw_header()
#             y = draw_table_header(height - 140)
#             c.setStrokeColor(colors.HexColor("#e5e5e5"))

#         sku = ln.get('item_sku') or ln.get('sku') or ''
#         name = ln.get('name') or sku
#         batch = ln.get('batch_no') or ln.get('batch_id') or '—'
#         qty_display = f"{_fmt_qty(ln.get('qty'))} {ln.get('unit') or ''}".strip()
#         location = ln.get('location') or '—'

#         c.setFont("Helvetica", 8.5)
#         c.setFillColor(colors.black)
#         c.drawString(left + 4, y, _fit_text(c, sku, "Helvetica", 8.5, 82))
#         c.drawString(130, y, _fit_text(c, name, "Helvetica", 8.5, 172))
#         c.drawString(308, y, _fit_text(c, batch, "Helvetica", 8.5, 76))
#         c.drawRightString(442, y, _fit_text(c, qty_display, "Helvetica", 8.5, 58))
#         c.drawString(456, y, _fit_text(c, location, "Helvetica", 8.5, right - 456))
#         c.line(left, y - 6, right, y - 6)
#         y -= 18

#     y -= 16
#     if y < 110:
#         c.showPage()
#         y = height - 60

#     c.setFont("Helvetica", 9)
#     driver_display = driver_name or '—'
#     if driver_name and driver_phone:
#         driver_display = f"{driver_name} ({driver_phone})"
#     elif not driver_name and driver_phone:
#         driver_display = driver_phone

#     c.drawString(left, y, _fit_text(c, f"Driver: {driver_display}", "Helvetica", 9, 250))
#     c.drawString(300, y, _fit_text(c, f"Vehicle: {vehicle_reg or '—'}", "Helvetica", 9, right - 300))
#     y -= 18

#     if remarks:
#         c.drawString(left, y, _fit_text(c, f"Remarks: {remarks}", "Helvetica", 9, right - left))
#         y -= 18

#     c.drawString(left, y, f"Prepared by: {prepared_by or 'web'}")
#     y -= 30
#     c.drawString(left, y, "Recipient signature: __________________________     Date: _________________")

#     c.save()
#     return pdf_path


# # -------------------------------------------------------------------
# # Issue goods / Delivery Note routes
# # -------------------------------------------------------------------
# @app.route('/issue', methods=['GET'])
# def issue():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
#         items_list = [dict(r) for r in cur.fetchall()]
#         cur.execute("SELECT id, name FROM locations ORDER BY name ASC")
#         locations_list = [dict(r) for r in cur.fetchall()]
#         cur.execute("SELECT id, name, phone, license_no FROM drivers ORDER BY name ASC")
#         drivers_list = [dict(r) for r in cur.fetchall()]
#         cur.execute("SELECT id, reg_no, make_model, capacity FROM vehicles ORDER BY reg_no ASC")
#         vehicles_list = [dict(r) for r in cur.fetchall()]
#     except Exception:
#         app.logger.exception("Failed to load issue page data")
#         items_list, locations_list, drivers_list, vehicles_list = [], [], [], []
#     finally:
#         conn.close()

#     return render_template(
#         'issue.html',
#         items=items_list,
#         locations=locations_list,
#         drivers=drivers_list,
#         vehicles=vehicles_list,
#         user=session.get('username'),
#         csrf_token=generate_csrf()
#     )


# @app.route('/api/issue', methods=['POST'])
# def api_issue():
#     """
#     Confirms a delivery note (issue):
#       1. Validates recipient, email, and every submitted line (indexed 400 errors).
#       2. Resolves locations, real item names/units, drivers, and vehicles.
#       3. Allocates sequence numbers outside the write transaction to avoid DB locks.
#       4. Saves deliveries, items, delivery_lines, and stock_ledger atomically.
#       5. Generates PDF and queues email AFTER commit & close.
#     """
#     data = request.get_json(silent=True)
#     if not isinstance(data, dict):
#         return jsonify({'status': 'error', 'message': 'Invalid JSON payload.'}), 400

#     recipient = _clean_str(data.get('recipient'))
#     recipient_phone = _clean_str(data.get('recipient_phone'))
#     recipient_email = _clean_str(data.get('recipient_email'))
#     address = _clean_str(data.get('address'))
#     remarks = _clean_str(data.get('remarks'))
#     order_ref_in = _clean_str(data.get('order_ref'))

#     driver_id = _parse_optional_int(data.get('driver_id'))
#     vehicle_id = _parse_optional_int(data.get('vehicle_id'))
#     driver_name = _clean_str(data.get('driver_name'))
#     driver_phone = _clean_str(data.get('driver_phone'))
#     vehicle_reg = _clean_str(data.get('vehicle_reg'))
#     raw_lines = data.get('lines')
#     username = _clean_str(session.get('username')) or 'web'

#     if not recipient:
#         return jsonify({'status': 'error', 'message': 'Recipient name is required.'}), 400
#     if recipient_email and not EMAIL_RE.match(recipient_email):
#         return jsonify({'status': 'error', 'message': 'Please enter a valid recipient email address.'}), 400
#     if not isinstance(raw_lines, list) or len(raw_lines) == 0:
#         return jsonify({'status': 'error', 'message': 'At least one valid line is required.'}), 400

#     # Step 1: Validate lines & inspect live schema on a read-only connection
#     normalized_lines = []
#     line_errors = {}
#     requested_by_sku = {}

#     read_conn = get_conn()
#     try:
#         cur = read_conn.cursor()
#         dl_cols = _get_table_columns(cur, 'delivery_lines')
#         sl_cols = _get_table_columns(cur, 'stock_ledger')

#         for idx, ln in enumerate(raw_lines):
#             errs = []
#             if not isinstance(ln, dict):
#                 line_errors[str(idx)] = ['Invalid line item format']
#                 continue

#             item_sku = _clean_str(ln.get('item_sku') or ln.get('sku'))
#             if not item_sku:
#                 errs.append('SKU is required')

#             raw_qty = ln.get('qty')
#             qty = 0.0
#             if isinstance(raw_qty, bool) or raw_qty is None:
#                 errs.append('Quantity must be a valid number')
#             else:
#                 try:
#                     qty = float(raw_qty)
#                     if not math.isfinite(qty) or qty <= 0:
#                         errs.append('Quantity must be greater than 0')
#                 except (TypeError, ValueError):
#                     errs.append('Quantity must be a valid number')

#             clean_qty = int(qty) if math.isfinite(qty) and qty > 0 and qty.is_integer() else qty

#             location_id = None
#             location_name = ''
#             raw_loc_id = ln.get('location_id')
#             raw_loc = ln.get('location')
#             try:
#                 location_id, location_name = _resolve_location(cur, raw_loc_id, raw_loc)
#             except ValueError as loc_err:
#                 if 'location_id' in dl_cols:
#                     errs.append(str(loc_err))
#                 else:
#                     location_name = _clean_str(raw_loc or raw_loc_id)

#             item_row = None
#             if item_sku:
#                 cur.execute("SELECT sku, name, unit, on_hand FROM items WHERE sku = ?", (item_sku,))
#                 item_row = cur.fetchone()
#                 if not item_row and not ALLOW_UNKNOWN_SKU:
#                     errs.append(f"SKU '{item_sku}' was not found in inventory")

#             if item_row and not errs and not ALLOW_NEGATIVE_STOCK:
#                 available = float(item_row['on_hand'] or 0)
#                 cumulative = requested_by_sku.get(item_sku, 0.0) + float(clean_qty)
#                 if cumulative > available:
#                     avail_disp = int(available) if available.is_integer() else available
#                     errs.append(f"Insufficient stock for {item_sku} (available: {avail_disp})")

#             if errs:
#                 line_errors[str(idx)] = errs
#                 continue

#             requested_by_sku[item_sku] = requested_by_sku.get(item_sku, 0.0) + float(clean_qty)
#             unit = (
#                 _clean_str(ln.get('unit'))
#                 or (item_row['unit'] if item_row and item_row['unit'] else 'pcs')
#             )
#             item_name = (item_row['name'] if item_row and item_row['name'] else item_sku)
#             batch_no = _clean_str(ln.get('batch_no') or ln.get('batch_id') or ln.get('batch')) or None
#             expiry = _clean_str(ln.get('expiry')) or None
#             line_notes = _clean_str(ln.get('line_notes') or ln.get('notes')) or None

#             normalized_lines.append({
#                 'item_sku': item_sku,
#                 'sku': item_sku,
#                 'name': item_name,
#                 'qty': clean_qty,
#                 'unit': unit,
#                 'location_id': location_id,
#                 'location': location_name or None,
#                 'batch_no': batch_no,
#                 'batch_id': batch_no,
#                 'expiry': expiry,
#                 'line_notes': line_notes,
#             })

#         # Resolve driver & vehicle on read connection (clear missing IDs to avoid FK errors)
#         if driver_id is not None:
#             cur.execute("SELECT name, phone FROM drivers WHERE id = ?", (driver_id,))
#             d = cur.fetchone()
#             if d:
#                 driver_name = d['name']
#                 driver_phone = driver_phone or (d['phone'] or '')
#             else:
#                 driver_id = None

#         if vehicle_id is not None:
#             cur.execute("SELECT reg_no FROM vehicles WHERE id = ?", (vehicle_id,))
#             v = cur.fetchone()
#             if v:
#                 vehicle_reg = v['reg_no']
#             else:
#                 vehicle_id = None
#     except Exception:
#         app.logger.exception("Failed to validate issue payload")
#         return jsonify({'status': 'error', 'message': 'Failed to validate delivery lines.'}), 500
#     finally:
#         read_conn.close()

#     if line_errors:
#         return jsonify({
#             'status': 'error',
#             'message': 'Please fix the highlighted line errors.',
#             'errors': line_errors,
#         }), 400

#     if not normalized_lines:
#         return jsonify({'status': 'error', 'message': 'At least one valid line is required.'}), 400

#     # Step 2: Allocate sequence numbers on their own short connection
#     # BEFORE opening the main write transaction (prevents "database is locked").
#     try:
#         delivery_no = generate_delivery_no()
#         order_ref = order_ref_in or generate_order_ref()
#     except sqlite3.OperationalError:
#         app.logger.exception("Could not allocate delivery/order sequence")
#         return jsonify({'status': 'error', 'message': 'Database was busy, please try again.'}), 503

#     # Step 3: Persist delivery header, stock update, lines, and ledger atomically
#     conn = get_conn()
#     try:
#         cur = conn.cursor()

#         cur.execute("""
#             INSERT INTO deliveries (
#                 delivery_no, order_ref, recipient, recipient_phone, recipient_email,
#                 address, vehicle_id, vehicle_reg, driver_id, driver_name, driver_phone,
#                 remarks, created_by, confirmed, confirmed_at, created_at, updated_at
#             ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, datetime('now'), datetime('now'), datetime('now'))
#         """, (
#             delivery_no, order_ref, recipient, recipient_phone, recipient_email,
#             address, vehicle_id, vehicle_reg, driver_id, driver_name, driver_phone,
#             remarks, username
#         ))
#         delivery_id = cur.lastrowid

#         for ln in normalized_lines:
#             # Decrement on_hand FIRST (or create placeholder if allowed) so any FK succeeds
#             cur.execute(
#                 "UPDATE items SET on_hand = COALESCE(on_hand, 0) - ?, updated_at = datetime('now') WHERE sku = ?",
#                 (abs(ln['qty']), ln['item_sku'])
#             )
#             if cur.rowcount == 0 and ALLOW_UNKNOWN_SKU:
#                 cur.execute("""
#                     INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
#                     VALUES (?, ?, ?, '', ?, NULL, datetime('now'), datetime('now'))
#                 """, (ln['item_sku'], ln['item_sku'], ln['unit'], -abs(ln['qty'])))

#             # Build delivery_lines INSERT matching live table columns
#             dl_data = {'delivery_id': delivery_id}
#             if 'item_sku' in dl_cols:
#                 dl_data['item_sku'] = ln['item_sku']
#             if 'sku' in dl_cols:
#                 dl_data['sku'] = ln['sku']
#             if 'qty' in dl_cols:
#                 dl_data['qty'] = ln['qty']
#             if 'unit' in dl_cols:
#                 dl_data['unit'] = ln['unit']
#             if 'location_id' in dl_cols:
#                 dl_data['location_id'] = ln['location_id']
#             if 'location' in dl_cols:
#                 dl_data['location'] = ln['location']
#             if 'batch_no' in dl_cols:
#                 dl_data['batch_no'] = ln['batch_no']
#             if 'batch_id' in dl_cols:
#                 dl_data['batch_id'] = ln['batch_id']
#             if 'expiry' in dl_cols:
#                 dl_data['expiry'] = ln['expiry']
#             if 'line_notes' in dl_cols:
#                 dl_data['line_notes'] = ln['line_notes']

#             dl_cols_sql = ', '.join(dl_data.keys())
#             dl_placeholders = ', '.join('?' for _ in dl_data)
#             cur.execute(
#                 f"INSERT INTO delivery_lines ({dl_cols_sql}) VALUES ({dl_placeholders})",
#                 tuple(dl_data.values())
#             )

#             # Build stock_ledger INSERT matching live table columns
#             sl_data = {}
#             if 'sku' in sl_cols:
#                 sl_data['sku'] = ln['sku']
#             if 'item_sku' in sl_cols:
#                 sl_data['item_sku'] = ln['item_sku']
#             if 'qty' in sl_cols:
#                 sl_data['qty'] = -abs(ln['qty'])
#             if 'txn_type' in sl_cols:
#                 sl_data['txn_type'] = 'ISSUE'
#             if 'location_id' in sl_cols and ln['location_id'] is not None:
#                 sl_data['location_id'] = ln['location_id']
#             if 'from_location_id' in sl_cols and ln['location_id'] is not None:
#                 sl_data['from_location_id'] = ln['location_id']
#             if 'reference' in sl_cols:
#                 sl_data['reference'] = delivery_no
#             if 'batch_no' in sl_cols:
#                 sl_data['batch_no'] = ln['batch_no']
#             if 'created_by' in sl_cols:
#                 sl_data['created_by'] = username
#             if 'notes' in sl_cols:
#                 sl_data['notes'] = f"Delivery {delivery_no}"

#             sl_cols_list = list(sl_data.keys())
#             sl_vals_sql = ['?' for _ in sl_cols_list]
#             if 'when_ts' in sl_cols:
#                 sl_cols_list.append('when_ts')
#                 sl_vals_sql.append("datetime('now')")

#             cur.execute(
#                 f"INSERT INTO stock_ledger ({', '.join(sl_cols_list)}) VALUES ({', '.join(sl_vals_sql)})",
#                 tuple(sl_data.values())
#             )

#         conn.commit()
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create issue")
#         return jsonify({'status': 'error', 'message': 'Failed to issue goods.'}), 500
#     finally:
#         conn.close()

#     # Step 4: Generate PDF and queue email AFTER commit & close
#     pdf_path = None
#     try:
#         pdf_path = generate_pdf_for_delivery(
#             delivery_no, order_ref, recipient, recipient_phone, recipient_email,
#             address, driver_name, driver_phone, vehicle_reg, remarks,
#             normalized_lines, prepared_by=username
#         )
#         if pdf_path:
#             conn2 = get_conn()
#             try:
#                 conn2.execute("UPDATE deliveries SET document_path = ? WHERE id = ?", (pdf_path, delivery_id))
#                 conn2.commit()
#                 app.logger.info("PDF generated at: %s", pdf_path)
#             finally:
#                 conn2.close()
#     except Exception:
#         app.logger.exception("PDF generation failed for delivery %s", delivery_id)

#     emailed = False
#     if pdf_path and recipient_email:
#         try:
#             emailed = bool(send_delivery_email(recipient_email, delivery_no, order_ref, pdf_path, delivery_id))
#         except Exception:
#             app.logger.exception("Failed to queue delivery email for %s", delivery_no)

#     return jsonify({
#         'status': 'ok',
#         'delivery_id': delivery_id,
#         'delivery_no': delivery_no,
#         'order_ref': order_ref,
#         'pdf_generated': bool(pdf_path),
#         'email_queued': emailed,
#     }), 200


# @app.route('/issue/<int:delivery_id>/pdf')
# def download_delivery_pdf(delivery_id):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT document_path, delivery_no FROM deliveries WHERE id = ?", (delivery_id,))
#         row = cur.fetchone()
#     finally:
#         conn.close()

#     if not row or not row['document_path'] or not os.path.isfile(row['document_path']):
#         abort(404)

#     return send_file(
#         row['document_path'],
#         as_attachment=False,
#         download_name=f"{row['delivery_no'] or delivery_id}.pdf"
#     )


# @app.route('/delivery/<string:delivery_no>')
# def print_delivery_note(delivery_no):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT * FROM deliveries WHERE delivery_no = ?", (delivery_no,))
#         tx = cur.fetchone()
#         if not tx:
#             abort(404)

#         dl_cols = _get_table_columns(cur, 'delivery_lines')

#         if 'item_sku' in dl_cols and 'sku' in dl_cols:
#             sku_expr = "COALESCE(NULLIF(dl.item_sku, ''), dl.sku)"
#         elif 'item_sku' in dl_cols:
#             sku_expr = "dl.item_sku"
#         else:
#             sku_expr = "dl.sku"

#         unit_expr = (
#             "COALESCE(NULLIF(dl.unit, ''), i.unit, 'pcs')"
#             if 'unit' in dl_cols
#             else "COALESCE(i.unit, 'pcs')"
#         )

#         if 'batch_no' in dl_cols and 'batch_id' in dl_cols:
#             batch_expr = "COALESCE(NULLIF(dl.batch_no, ''), dl.batch_id, '')"
#         elif 'batch_no' in dl_cols:
#             batch_expr = "COALESCE(dl.batch_no, '')"
#         elif 'batch_id' in dl_cols:
#             batch_expr = "COALESCE(dl.batch_id, '')"
#         else:
#             batch_expr = "''"

#         joins = [f"LEFT JOIN items i ON i.sku = {sku_expr}"]
#         if 'location_id' in dl_cols:
#             loc_cols = _get_table_columns(cur, 'locations')
#             joins.append("LEFT JOIN locations l ON l.id = dl.location_id")
#             if 'location' in dl_cols:
#                 loc_expr = "COALESCE(NULLIF(l.name, ''), dl.location, '')"
#             elif 'code' in loc_cols:
#                 loc_expr = "COALESCE(NULLIF(l.name, ''), NULLIF(l.code, ''), '')"
#             else:
#                 loc_expr = "COALESCE(l.name, '')"
#         elif 'location' in dl_cols:
#             loc_expr = "COALESCE(dl.location, '')"
#         else:
#             loc_expr = "''"

#         cur.execute(f"""
#             SELECT {sku_expr} AS sku,
#                    COALESCE(NULLIF(i.name, ''), {sku_expr}) AS name,
#                    dl.qty,
#                    {unit_expr} AS unit,
#                    {batch_expr} AS batch_id,
#                    {loc_expr} AS location
#             FROM delivery_lines dl
#             {' '.join(joins)}
#             WHERE dl.delivery_id = ?
#         """, (tx['id'],))
#         lines = [dict(r) for r in cur.fetchall()]
#     finally:
#         conn.close()

#     return render_template('delivery_note.html', tx=dict(tx), lines=lines)


import math
import os
import re
import sqlite3
from datetime import datetime, timezone
from flask import abort, jsonify, render_template, request, send_file, session
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

# Policy flags for /api/issue
ALLOW_UNKNOWN_SKU = False      # Set True if you want missing SKUs auto-created
ALLOW_NEGATIVE_STOCK = True    # Set False to block issuing more than items.on_hand

# Ensure older databases have driver & turnboy columns on deliveries
ensure_columns('deliveries', {
    'driver_name': 'TEXT',
    'driver_phone': 'TEXT',
    'turnboy_id': 'INTEGER',
    'turnboy_name': 'TEXT',
    'turnboy_phone': 'TEXT',
    'email_error': 'TEXT',
})


def ensure_turnboys_table():
    conn = get_conn()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS turnboys (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT,
                id_no TEXT,
                created_at DATETIME DEFAULT (datetime('now'))
            )
        """)
        conn.commit()
    except Exception:
        app.logger.exception("Failed to ensure turnboys table")
    finally:
        conn.close()


ensure_turnboys_table()

# -------------------------------------------------------------------
# Shared helpers (keep only ONE copy in app.py)
# -------------------------------------------------------------------
EMAIL_RE = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
ISO_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
SAFE_FILENAME_RE = re.compile(r'[^A-Za-z0-9_.-]+')
SKU_RE = re.compile(r'^[A-Za-z0-9_-]+$')


class _InsufficientStockError(Exception):
    pass


def _clean_str(value):
    if value is None or isinstance(value, (dict, list, bool)):
        return ''
    return str(value).strip()


def _parse_optional_int(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    s = _clean_str(value)
    return int(s) if (s.isascii() and s.isdigit()) else None


def _normalize_qty(val):
    rounded = round(float(val), 4)
    return int(rounded) if rounded.is_integer() else rounded


def _get_table_columns(cur, table):
    cur.execute(f"PRAGMA table_info({table})")
    return {row['name'] for row in cur.fetchall()}


def _resolve_location(cur, raw_location_id, raw_location):
    """
    Accepts either a numeric location_id, a location name, or a location code.
    Returns (location_id, location_name). Raises ValueError if not found or invalid.
    """
    if isinstance(raw_location_id, bool) or isinstance(raw_location, bool):
        raise ValueError("Invalid location value")

    candidate = raw_location_id if _clean_str(raw_location_id) != '' else raw_location
    if candidate is None or _clean_str(candidate) == '':
        return None, ''

    loc_id = _parse_optional_int(candidate)
    if loc_id is not None:
        cur.execute("SELECT id, name FROM locations WHERE id = ?", (loc_id,))
        row = cur.fetchone()
        if row:
            return row['id'], row['name']

    loc_text = _clean_str(candidate)
    loc_cols = _get_table_columns(cur, 'locations')
    if 'code' in loc_cols:
        cur.execute(
            "SELECT id, name FROM locations WHERE LOWER(name) = LOWER(?) OR LOWER(code) = LOWER(?)",
            (loc_text, loc_text)
        )
    else:
        cur.execute("SELECT id, name FROM locations WHERE LOWER(name) = LOWER(?)", (loc_text,))
    row = cur.fetchone()
    if row:
        return row['id'], row['name']

    raise ValueError(f"Location '{loc_text}' does not exist")


def _fmt_qty(val):
    try:
        num = float(val or 0)
        return str(int(num)) if num.is_integer() else f"{num:g}"
    except (TypeError, ValueError):
        return str(val or '0')


def _fit_text(c, text, font_name, font_size, max_width):
    text = str(text or '')
    if c.stringWidth(text, font_name, font_size) <= max_width:
        return text
    ellipsis = '...'
    while text and c.stringWidth(text + ellipsis, font_name, font_size) > max_width:
        text = text[:-1]
    return text + ellipsis


def _get_docs_dir():
    folder = globals().get('UPLOAD_DIR') or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), 'generated_docs'
    )
    os.makedirs(folder, exist_ok=True)
    return folder


# -------------------------------------------------------------------
# Drivers, Turnboys & Vehicles API
# -------------------------------------------------------------------
@app.route('/api/drivers', methods=['GET'])
def api_list_drivers():
    conn = get_conn()
    try:
        cur = conn.cursor()
        d_cols = _get_table_columns(cur, 'drivers')
        if not d_cols:
            return jsonify({'status': 'ok', 'drivers': []})
        phone_sel = "phone" if 'phone' in d_cols else "'' AS phone"
        lic_sel = "license_no" if 'license_no' in d_cols else "'' AS license_no"
        cur.execute(f"SELECT id, name, {phone_sel}, {lic_sel} FROM drivers ORDER BY LOWER(name) ASC")
        return jsonify({'status': 'ok', 'drivers': [dict(r) for r in cur.fetchall()]})
    except Exception:
        app.logger.exception("Failed to list drivers")
        return jsonify({'status': 'error', 'message': 'Failed to load drivers.'}), 500
    finally:
        conn.close()


@app.route('/api/drivers', methods=['POST'])
def api_create_driver():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'status': 'error', 'message': 'Invalid JSON payload.'}), 400

    name = _clean_str(data.get('name'))
    phone = _clean_str(data.get('phone'))
    license_no = _clean_str(data.get('license_no'))

    if not name:
        return jsonify({'status': 'error', 'message': 'Driver name is required.'}), 400

    conn = get_conn()
    try:
        cur = conn.cursor()
        d_cols = _get_table_columns(cur, 'drivers')
        if 'phone' in d_cols:
            cur.execute(
                "SELECT 1 FROM drivers WHERE LOWER(name) = LOWER(?) AND COALESCE(phone, '') = ?",
                (name, phone)
            )
            if cur.fetchone():
                return jsonify({'status': 'error', 'message': 'This driver is already saved.'}), 400

        ins_data = {'name': name}
        if 'phone' in d_cols:
            ins_data['phone'] = phone
        if 'license_no' in d_cols:
            ins_data['license_no'] = license_no

        cols_list = list(ins_data.keys())
        vals_sql = ['?' for _ in cols_list]
        if 'created_at' in d_cols:
            cols_list.append('created_at')
            vals_sql.append("datetime('now')")

        cur.execute(
            f"INSERT INTO drivers ({', '.join(cols_list)}) VALUES ({', '.join(vals_sql)})",
            tuple(ins_data.values())
        )
        conn.commit()
        return jsonify({
            'status': 'ok',
            'driver': {
                'id': cur.lastrowid,
                'name': name,
                'phone': phone,
                'license_no': license_no,
            }
        }), 201
    except sqlite3.IntegrityError:
        conn.rollback()
        return jsonify({'status': 'error', 'message': 'Driver already exists or violates a constraint.'}), 400
    except Exception:
        conn.rollback()
        app.logger.exception("Failed to create driver")
        return jsonify({'status': 'error', 'message': 'Failed to create driver.'}), 500
    finally:
        conn.close()


@app.route('/api/turnboys', methods=['GET'])
def api_list_turnboys():
    conn = get_conn()
    try:
        cur = conn.cursor()
        tb_cols = _get_table_columns(cur, 'turnboys')
        if not tb_cols:
            return jsonify({'status': 'ok', 'turnboys': []})
        phone_sel = "phone" if 'phone' in tb_cols else "'' AS phone"
        id_no_sel = "id_no" if 'id_no' in tb_cols else "'' AS id_no"
        cur.execute(f"SELECT id, name, {phone_sel}, {id_no_sel} FROM turnboys ORDER BY LOWER(name) ASC")
        return jsonify({'status': 'ok', 'turnboys': [dict(r) for r in cur.fetchall()]})
    except Exception:
        app.logger.exception("Failed to list turnboys")
        return jsonify({'status': 'error', 'message': 'Failed to load turnboys.'}), 500
    finally:
        conn.close()


@app.route('/api/turnboys', methods=['POST'])
def api_create_turnboy():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'status': 'error', 'message': 'Invalid JSON payload.'}), 400

    name = _clean_str(data.get('name'))
    phone = _clean_str(data.get('phone'))
    id_no = _clean_str(data.get('id_no'))

    if not name:
        return jsonify({'status': 'error', 'message': 'Turnboy name is required.'}), 400

    conn = get_conn()
    try:
        cur = conn.cursor()
        tb_cols = _get_table_columns(cur, 'turnboys')
        if 'phone' in tb_cols:
            cur.execute(
                "SELECT 1 FROM turnboys WHERE LOWER(name) = LOWER(?) AND COALESCE(phone, '') = ?",
                (name, phone)
            )
            if cur.fetchone():
                return jsonify({'status': 'error', 'message': 'This turnboy is already saved.'}), 400

        ins_data = {'name': name}
        if 'phone' in tb_cols:
            ins_data['phone'] = phone
        if 'id_no' in tb_cols:
            ins_data['id_no'] = id_no

        cols_list = list(ins_data.keys())
        vals_sql = ['?' for _ in cols_list]
        if 'created_at' in tb_cols:
            cols_list.append('created_at')
            vals_sql.append("datetime('now')")

        cur.execute(
            f"INSERT INTO turnboys ({', '.join(cols_list)}) VALUES ({', '.join(vals_sql)})",
            tuple(ins_data.values())
        )
        conn.commit()
        return jsonify({
            'status': 'ok',
            'turnboy': {
                'id': cur.lastrowid,
                'name': name,
                'phone': phone,
                'id_no': id_no,
            }
        }), 201
    except sqlite3.IntegrityError:
        conn.rollback()
        return jsonify({'status': 'error', 'message': 'Turnboy already exists or violates a constraint.'}), 400
    except Exception:
        conn.rollback()
        app.logger.exception("Failed to create turnboy")
        return jsonify({'status': 'error', 'message': 'Failed to create turnboy.'}), 500
    finally:
        conn.close()


@app.route('/api/vehicles', methods=['GET'])
def api_list_vehicles():
    conn = get_conn()
    try:
        cur = conn.cursor()
        v_cols = _get_table_columns(cur, 'vehicles')
        if not v_cols:
            return jsonify({'status': 'ok', 'vehicles': []})
        model_sel = "make_model" if 'make_model' in v_cols else "'' AS make_model"
        cap_sel = "capacity" if 'capacity' in v_cols else "'' AS capacity"
        cur.execute(f"SELECT id, reg_no, {model_sel}, {cap_sel} FROM vehicles ORDER BY LOWER(reg_no) ASC")
        return jsonify({'status': 'ok', 'vehicles': [dict(r) for r in cur.fetchall()]})
    except Exception:
        app.logger.exception("Failed to list vehicles")
        return jsonify({'status': 'error', 'message': 'Failed to load vehicles.'}), 500
    finally:
        conn.close()


@app.route('/api/vehicles', methods=['POST'])
def api_create_vehicle():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'status': 'error', 'message': 'Invalid JSON payload.'}), 400

    reg_no = _clean_str(data.get('reg_no'))
    make_model = _clean_str(data.get('make_model'))
    capacity = _clean_str(data.get('capacity'))

    if not reg_no:
        return jsonify({'status': 'error', 'message': 'Vehicle registration number is required.'}), 400

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM vehicles WHERE LOWER(reg_no) = LOWER(?)", (reg_no,))
        if cur.fetchone():
            return jsonify({'status': 'error', 'message': 'Vehicle already registered.'}), 400

        v_cols = _get_table_columns(cur, 'vehicles')
        ins_data = {'reg_no': reg_no}
        if 'make_model' in v_cols:
            ins_data['make_model'] = make_model
        if 'capacity' in v_cols:
            ins_data['capacity'] = capacity

        cols_list = list(ins_data.keys())
        vals_sql = ['?' for _ in cols_list]
        if 'created_at' in v_cols:
            cols_list.append('created_at')
            vals_sql.append("datetime('now')")

        cur.execute(
            f"INSERT INTO vehicles ({', '.join(cols_list)}) VALUES ({', '.join(vals_sql)})",
            tuple(ins_data.values())
        )
        conn.commit()
        return jsonify({
            'status': 'ok',
            'vehicle': {
                'id': cur.lastrowid,
                'reg_no': reg_no,
                'make_model': make_model,
                'capacity': capacity,
            }
        }), 201
    except sqlite3.IntegrityError:
        conn.rollback()
        return jsonify({'status': 'error', 'message': 'Vehicle already registered.'}), 400
    except Exception:
        conn.rollback()
        app.logger.exception("Failed to create vehicle")
        return jsonify({'status': 'error', 'message': 'Failed to create vehicle.'}), 500
    finally:
        conn.close()


# -------------------------------------------------------------------
# Delivery Note PDF generator (with Driver + Phone & Turnboy + Phone)
# -------------------------------------------------------------------
def generate_pdf_for_delivery(
    delivery_no, order_ref, recipient, recipient_phone, recipient_email,
    address, driver_name, driver_phone, vehicle_reg, remarks, lines,
    prepared_by='web', turnboy_name='', turnboy_phone=''
):
    docs_dir = _get_docs_dir()
    safe_no = SAFE_FILENAME_RE.sub('_', str(delivery_no or 'delivery'))
    pdf_path = os.path.join(docs_dir, f"{safe_no}.pdf")

    c = canvas.Canvas(pdf_path, pagesize=A4)
    width, height = A4
    left = 40
    right = width - 40
    now_str = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')

    def _person_label(name, phone):
        if name and phone:
            return f"{name} ({phone})"
        return name or phone or '—'

    def draw_header():
        c.setFont("Helvetica-Bold", 15)
        c.drawString(left, height - 48, "Busia County Warehouse")
        c.setFont("Helvetica", 10)
        c.drawString(left, height - 66, f"Delivery Note: {delivery_no or ''}")
        c.drawString(left, height - 80, f"Order / PO Ref: {order_ref or ''}")

        c.setFont("Helvetica", 9)
        c.drawRightString(right, height - 48, f"Date: {now_str}")
        c.drawRightString(right, height - 62, _fit_text(c, f"Recipient: {recipient or ''}", "Helvetica", 9, 250))
        if recipient_phone:
            c.drawRightString(right, height - 75, _fit_text(c, f"Phone: {recipient_phone}", "Helvetica", 9, 250))
        if recipient_email:
            c.drawRightString(right, height - 88, _fit_text(c, f"Email: {recipient_email}", "Helvetica", 9, 250))
        if address:
            c.drawRightString(right, height - 101, _fit_text(c, f"Address: {address}", "Helvetica", 9, 250))

        c.setStrokeColor(colors.HexColor("#cccccc"))
        c.line(left, height - 116, right, height - 116)

    def draw_table_header(y_pos):
        c.setFillColor(colors.HexColor("#f2f2f2"))
        c.rect(left, y_pos - 6, right - left, 20, stroke=0, fill=1)
        c.setFillColor(colors.black)
        c.setFont("Helvetica-Bold", 9)
        c.drawString(left + 4, y_pos, "SKU")
        c.drawString(130, y_pos, "Description")
        c.drawString(308, y_pos, "Batch")
        c.drawRightString(442, y_pos, "Qty")
        c.drawString(456, y_pos, "Location")
        c.setStrokeColor(colors.HexColor("#999999"))
        c.line(left, y_pos - 6, right, y_pos - 6)
        return y_pos - 22

    draw_header()
    y = draw_table_header(height - 140)
    c.setStrokeColor(colors.HexColor("#e5e5e5"))

    total_qty = 0.0
    line_items = list(lines or [])
    for ln in line_items:
        if y < 130:
            c.showPage()
            draw_header()
            y = draw_table_header(height - 140)
            c.setStrokeColor(colors.HexColor("#e5e5e5"))

        sku = ln.get('item_sku') or ln.get('sku') or ''
        name = ln.get('name') or sku
        batch = ln.get('batch_no') or ln.get('batch_id') or '—'
        try:
            total_qty += float(ln.get('qty') or 0)
        except (TypeError, ValueError):
            pass
        qty_display = f"{_fmt_qty(ln.get('qty'))} {ln.get('unit') or ''}".strip()
        location = ln.get('location') or '—'

        c.setFont("Helvetica", 8.5)
        c.setFillColor(colors.black)
        c.drawString(left + 4, y, _fit_text(c, sku, "Helvetica", 8.5, 82))
        c.drawString(130, y, _fit_text(c, name, "Helvetica", 8.5, 172))
        c.drawString(308, y, _fit_text(c, batch, "Helvetica", 8.5, 76))
        c.drawRightString(442, y, _fit_text(c, qty_display, "Helvetica", 8.5, 58))
        c.drawString(456, y, _fit_text(c, location, "Helvetica", 8.5, right - 456))
        c.line(left, y - 6, right, y - 6)
        y -= 18

    # Totals summary strip
    c.setFillColor(colors.HexColor("#fafafa"))
    c.rect(left, y - 4, right - left, 18, stroke=0, fill=1)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(left + 4, y + 2, f"Total lines: {len(line_items)}")
    c.drawRightString(442, y + 2, f"Total qty: {_fmt_qty(total_qty)}")
    y -= 26

    # Keep crew, remarks, and signature block together on one page
    if y < 130:
        c.showPage()
        y = height - 60

    driver_display = _person_label(driver_name, driver_phone)
    turnboy_display = _person_label(turnboy_name, turnboy_phone)

    c.setFont("Helvetica", 9)
    c.drawString(left, y, _fit_text(c, f"Driver: {driver_display}", "Helvetica", 9, 255))
    c.drawString(305, y, _fit_text(c, f"Vehicle: {vehicle_reg or '—'}", "Helvetica", 9, right - 305))
    y -= 16

    c.drawString(left, y, _fit_text(c, f"Turnboy: {turnboy_display}", "Helvetica", 9, 255))
    c.drawString(305, y, _fit_text(c, f"Prepared by: {prepared_by or 'web'}", "Helvetica", 9, right - 305))
    y -= 16

    if remarks:
        c.drawString(left, y, _fit_text(c, f"Remarks: {remarks}", "Helvetica", 9, right - left))
        y -= 18

    y -= 18
    c.drawString(left, y, "Recipient signature: __________________________     Date: _________________")

    c.save()
    return pdf_path


# -------------------------------------------------------------------
# Issue goods / Delivery Note routes
# -------------------------------------------------------------------
@app.route('/issue', methods=['GET'])
def issue():
    items_list, locations_list, drivers_list, turnboys_list, vehicles_list = [], [], [], [], []
    conn = get_conn()
    try:
        cur = conn.cursor()

        cur.execute("SELECT sku, name, unit, COALESCE(on_hand, 0) AS on_hand FROM items ORDER BY LOWER(name) ASC, LOWER(sku) ASC")
        for r in cur.fetchall():
            d = dict(r)
            try:
                d['on_hand'] = _normalize_qty(d['on_hand'] or 0)
            except (TypeError, ValueError):
                d['on_hand'] = 0
            items_list.append(d)

        loc_cols = _get_table_columns(cur, 'locations')
        code_sel = "code," if 'code' in loc_cols else "'' AS code,"
        cur.execute(f"SELECT id, {code_sel} name FROM locations ORDER BY LOWER(name) ASC")
        locations_list = [dict(r) for r in cur.fetchall()]

        d_cols = _get_table_columns(cur, 'drivers')
        if d_cols:
            phone_sel = "phone" if 'phone' in d_cols else "'' AS phone"
            lic_sel = "license_no" if 'license_no' in d_cols else "'' AS license_no"
            cur.execute(f"SELECT id, name, {phone_sel}, {lic_sel} FROM drivers ORDER BY LOWER(name) ASC")
            drivers_list = [dict(r) for r in cur.fetchall()]

        tb_cols = _get_table_columns(cur, 'turnboys')
        if tb_cols:
            tb_phone_sel = "phone" if 'phone' in tb_cols else "'' AS phone"
            tb_id_sel = "id_no" if 'id_no' in tb_cols else "'' AS id_no"
            cur.execute(f"SELECT id, name, {tb_phone_sel}, {tb_id_sel} FROM turnboys ORDER BY LOWER(name) ASC")
            turnboys_list = [dict(r) for r in cur.fetchall()]

        v_cols = _get_table_columns(cur, 'vehicles')
        if v_cols:
            model_sel = "make_model" if 'make_model' in v_cols else "'' AS make_model"
            cap_sel = "capacity" if 'capacity' in v_cols else "'' AS capacity"
            cur.execute(f"SELECT id, reg_no, {model_sel}, {cap_sel} FROM vehicles ORDER BY LOWER(reg_no) ASC")
            vehicles_list = [dict(r) for r in cur.fetchall()]
    except Exception:
        app.logger.exception("Failed to load issue page data")
    finally:
        conn.close()

    return render_template(
        'issue.html',
        items=items_list,
        locations=locations_list,
        drivers=drivers_list,
        turnboys=turnboys_list,
        vehicles=vehicles_list,
        user=session.get('username'),
        csrf_token=generate_csrf()
    )


@app.route('/api/issue', methods=['POST'])
def api_issue():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'status': 'error', 'message': 'Invalid JSON payload.'}), 400

    recipient = _clean_str(data.get('recipient'))
    recipient_phone = _clean_str(data.get('recipient_phone'))
    recipient_email = _clean_str(data.get('recipient_email'))
    address = _clean_str(data.get('address'))
    remarks = _clean_str(data.get('remarks'))
    order_ref_in = _clean_str(data.get('order_ref'))

    driver_id = _parse_optional_int(data.get('driver_id'))
    driver_name = _clean_str(data.get('driver_name'))
    driver_phone = _clean_str(data.get('driver_phone'))

    turnboy_id = _parse_optional_int(data.get('turnboy_id'))
    turnboy_name = _clean_str(data.get('turnboy_name'))
    turnboy_phone = _clean_str(data.get('turnboy_phone'))

    vehicle_id = _parse_optional_int(data.get('vehicle_id'))
    vehicle_reg = _clean_str(data.get('vehicle_reg'))

    raw_lines = data.get('lines')
    username = _clean_str(session.get('username')) or 'web'

    if not recipient:
        return jsonify({'status': 'error', 'message': 'Recipient name is required.'}), 400
    if recipient_email and not EMAIL_RE.match(recipient_email):
        return jsonify({'status': 'error', 'message': 'Please enter a valid recipient email address.'}), 400
    if not isinstance(raw_lines, list) or len(raw_lines) == 0:
        return jsonify({'status': 'error', 'message': 'At least one valid line is required.'}), 400

    # Step 1: Validate lines, crew, vehicle & inspect live schema on a read-only connection
    normalized_lines = []
    line_errors = {}
    requested_by_sku = {}

    read_conn = get_conn()
    try:
        cur = read_conn.cursor()
        del_cols = _get_table_columns(cur, 'deliveries')
        dl_cols = _get_table_columns(cur, 'delivery_lines')
        sl_cols = _get_table_columns(cur, 'stock_ledger')
        tb_cols = _get_table_columns(cur, 'turnboys')

        for idx, ln in enumerate(raw_lines):
            errs = []
            if not isinstance(ln, dict):
                line_errors[str(idx)] = ['Invalid line item format']
                continue

            item_sku = _clean_str(ln.get('item_sku') or ln.get('sku'))
            item_row = None
            if not item_sku:
                errs.append('SKU is required')
            else:
                cur.execute(
                    "SELECT sku, name, unit, on_hand FROM items WHERE LOWER(sku) = LOWER(?)",
                    (item_sku,)
                )
                item_row = cur.fetchone()
                if item_row:
                    item_sku = item_row['sku']  # canonical DB casing
                elif not ALLOW_UNKNOWN_SKU:
                    errs.append(f"SKU '{item_sku}' was not found in inventory")
                elif not SKU_RE.match(item_sku) or item_sku.lower() == 'adjust':
                    errs.append('SKU may only contain letters, numbers, hyphens, and underscores')

            raw_qty = ln.get('qty')
            clean_qty = 0
            if isinstance(raw_qty, bool) or raw_qty is None or _clean_str(raw_qty) == '':
                errs.append('Quantity must be a valid number')
            else:
                try:
                    qty = float(raw_qty)
                    if not math.isfinite(qty) or qty <= 0:
                        errs.append('Quantity must be greater than 0')
                    else:
                        clean_qty = _normalize_qty(qty)
                        if clean_qty <= 0:
                            errs.append('Quantity must be greater than 0')
                except (TypeError, ValueError):
                    errs.append('Quantity must be a valid number')

            location_id = None
            location_name = ''
            raw_loc_id = ln.get('location_id')
            raw_loc = ln.get('location')
            try:
                location_id, location_name = _resolve_location(cur, raw_loc_id, raw_loc)
            except ValueError as loc_err:
                if 'location_id' in dl_cols:
                    errs.append(str(loc_err))
                else:
                    location_name = _clean_str(raw_loc or raw_loc_id)

            expiry = _clean_str(ln.get('expiry')) or None
            if expiry:
                if not ISO_DATE_RE.match(expiry):
                    errs.append('Expiry date must use YYYY-MM-DD format')
                else:
                    try:
                        datetime.strptime(expiry, '%Y-%m-%d')
                    except ValueError:
                        errs.append('Expiry date is not a valid calendar date')

            if item_row and not errs and not ALLOW_NEGATIVE_STOCK:
                available = float(item_row['on_hand'] or 0)
                cumulative = requested_by_sku.get(item_sku, 0.0) + float(clean_qty)
                if cumulative > available:
                    errs.append(f"Insufficient stock for {item_sku} (available: {_fmt_qty(available)})")

            if errs:
                line_errors[str(idx)] = errs
                continue

            requested_by_sku[item_sku] = requested_by_sku.get(item_sku, 0.0) + float(clean_qty)
            unit = (
                _clean_str(ln.get('unit'))
                or (item_row['unit'] if item_row and item_row['unit'] else 'pcs')
            )
            item_name = (item_row['name'] if item_row and item_row['name'] else item_sku)
            batch_no = _clean_str(ln.get('batch_no') or ln.get('batch_id') or ln.get('batch')) or None
            line_notes = _clean_str(ln.get('line_notes') or ln.get('notes')) or None

            normalized_lines.append({
                'item_sku': item_sku,
                'sku': item_sku,
                'name': item_name,
                'qty': clean_qty,
                'unit': unit,
                'location_id': location_id,
                'location': location_name or None,
                'batch_no': batch_no,
                'batch_id': batch_no,
                'expiry': expiry,
                'line_notes': line_notes,
            })

        # Resolve driver (edited phone wins; otherwise fall back to DB phone)
        if driver_id is not None:
            cur.execute("SELECT name, phone FROM drivers WHERE id = ?", (driver_id,))
            d = cur.fetchone()
            if d:
                driver_name = d['name']
                driver_phone = driver_phone or (d['phone'] or '')
            else:
                driver_id = None

        # Resolve turnboy (edited phone wins; otherwise fall back to DB phone)
        if turnboy_id is not None and tb_cols:
            tb_phone_col = "phone" if 'phone' in tb_cols else "'' AS phone"
            cur.execute(f"SELECT name, {tb_phone_col} FROM turnboys WHERE id = ?", (turnboy_id,))
            tb = cur.fetchone()
            if tb:
                turnboy_name = tb['name']
                turnboy_phone = turnboy_phone or (tb['phone'] or '')
            else:
                turnboy_id = None
        elif not tb_cols:
            turnboy_id = None

        # Resolve vehicle
        if vehicle_id is not None:
            cur.execute("SELECT reg_no FROM vehicles WHERE id = ?", (vehicle_id,))
            v = cur.fetchone()
            if v:
                vehicle_reg = v['reg_no']
            else:
                vehicle_id = None
    except Exception:
        app.logger.exception("Failed to validate issue payload")
        return jsonify({'status': 'error', 'message': 'Failed to validate delivery lines.'}), 500
    finally:
        read_conn.close()

    if line_errors:
        return jsonify({
            'status': 'error',
            'message': 'Please fix the highlighted line errors.',
            'errors': line_errors,
        }), 400

    if not normalized_lines:
        return jsonify({'status': 'error', 'message': 'At least one valid line is required.'}), 400

    # Step 2: Allocate sequence numbers on their own short connection
    try:
        delivery_no = generate_delivery_no()
        order_ref = order_ref_in or generate_order_ref()
    except sqlite3.OperationalError:
        app.logger.exception("Could not allocate delivery/order sequence")
        return jsonify({'status': 'error', 'message': 'Database was busy, please try again.'}), 503

    # Step 3: Persist delivery header, stock update, lines, and ledger atomically
    conn = get_conn()
    try:
        cur = conn.cursor()

        del_data = {}
        for col_name, col_val in (
            ('delivery_no', delivery_no),
            ('order_ref', order_ref),
            ('recipient', recipient),
            ('recipient_phone', recipient_phone),
            ('recipient_email', recipient_email),
            ('address', address),
            ('vehicle_id', vehicle_id),
            ('vehicle_reg', vehicle_reg),
            ('driver_id', driver_id),
            ('driver_name', driver_name),
            ('driver_phone', driver_phone),
            ('turnboy_id', turnboy_id),
            ('turnboy_name', turnboy_name),
            ('turnboy_phone', turnboy_phone),
            ('remarks', remarks),
            ('created_by', username),
            ('confirmed', 1),
        ):
            if col_name in del_cols:
                del_data[col_name] = col_val

        del_cols_list = list(del_data.keys())
        del_vals_sql = ['?' for _ in del_cols_list]
        for ts_col in ('confirmed_at', 'created_at', 'updated_at'):
            if ts_col in del_cols:
                del_cols_list.append(ts_col)
                del_vals_sql.append("datetime('now')")

        cur.execute(
            f"INSERT INTO deliveries ({', '.join(del_cols_list)}) VALUES ({', '.join(del_vals_sql)})",
            tuple(del_data.values())
        )
        delivery_id = cur.lastrowid

        for ln in normalized_lines:
            dec_qty = abs(ln['qty'])
            if ALLOW_NEGATIVE_STOCK:
                cur.execute(
                    "UPDATE items SET on_hand = COALESCE(on_hand, 0) - ?, updated_at = datetime('now') WHERE sku = ?",
                    (dec_qty, ln['item_sku'])
                )
                if cur.rowcount == 0 and ALLOW_UNKNOWN_SKU:
                    cur.execute("""
                        INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
                        VALUES (?, ?, ?, '', ?, NULL, datetime('now'), datetime('now'))
                    """, (ln['item_sku'], ln['item_sku'], ln['unit'], -dec_qty))
            else:
                cur.execute(
                    """UPDATE items
                       SET on_hand = COALESCE(on_hand, 0) - ?, updated_at = datetime('now')
                       WHERE sku = ? AND COALESCE(on_hand, 0) >= ?""",
                    (dec_qty, ln['item_sku'], dec_qty)
                )
                if cur.rowcount == 0:
                    raise _InsufficientStockError(
                        f"Insufficient stock for {ln['item_sku']} (changed concurrently — please refresh and retry)."
                    )

            # Build delivery_lines INSERT matching live table columns
            dl_data = {'delivery_id': delivery_id}
            if 'item_sku' in dl_cols:
                dl_data['item_sku'] = ln['item_sku']
            if 'sku' in dl_cols:
                dl_data['sku'] = ln['sku']
            if 'qty' in dl_cols:
                dl_data['qty'] = ln['qty']
            if 'unit' in dl_cols:
                dl_data['unit'] = ln['unit']
            if 'location_id' in dl_cols:
                dl_data['location_id'] = ln['location_id']
            if 'location' in dl_cols:
                dl_data['location'] = ln['location']
            if 'batch_no' in dl_cols:
                dl_data['batch_no'] = ln['batch_no']
            if 'batch_id' in dl_cols:
                dl_data['batch_id'] = ln['batch_id']
            if 'expiry' in dl_cols:
                dl_data['expiry'] = ln['expiry']
            if 'line_notes' in dl_cols:
                dl_data['line_notes'] = ln['line_notes']

            dl_cols_sql = ', '.join(dl_data.keys())
            dl_placeholders = ', '.join('?' for _ in dl_data)
            cur.execute(
                f"INSERT INTO delivery_lines ({dl_cols_sql}) VALUES ({dl_placeholders})",
                tuple(dl_data.values())
            )

            # Build stock_ledger INSERT matching live table columns
            sl_data = {}
            if 'sku' in sl_cols:
                sl_data['sku'] = ln['sku']
            if 'item_sku' in sl_cols:
                sl_data['item_sku'] = ln['item_sku']
            if 'qty' in sl_cols:
                sl_data['qty'] = -dec_qty
            if 'txn_type' in sl_cols:
                sl_data['txn_type'] = 'ISSUE'
            if 'movement_type' in sl_cols:
                sl_data['movement_type'] = 'ISSUE'
            if 'location_id' in sl_cols and ln['location_id'] is not None:
                sl_data['location_id'] = ln['location_id']
            if 'from_location_id' in sl_cols and ln['location_id'] is not None:
                sl_data['from_location_id'] = ln['location_id']
            if 'reference' in sl_cols:
                sl_data['reference'] = delivery_no
            if 'batch_no' in sl_cols:
                sl_data['batch_no'] = ln['batch_no']
            if 'batch_id' in sl_cols:
                sl_data['batch_id'] = ln['batch_id']
            if 'created_by' in sl_cols:
                sl_data['created_by'] = username
            if 'notes' in sl_cols:
                sl_data['notes'] = f"Delivery {delivery_no}"

            sl_cols_list = list(sl_data.keys())
            sl_vals_sql = ['?' for _ in sl_cols_list]
            if 'when_ts' in sl_cols:
                sl_cols_list.append('when_ts')
                sl_vals_sql.append("datetime('now')")
            if 'created_at' in sl_cols:
                sl_cols_list.append('created_at')
                sl_vals_sql.append("datetime('now')")

            cur.execute(
                f"INSERT INTO stock_ledger ({', '.join(sl_cols_list)}) VALUES ({', '.join(sl_vals_sql)})",
                tuple(sl_data.values())
            )

        conn.commit()
    except _InsufficientStockError as stock_err:
        conn.rollback()
        return jsonify({'status': 'error', 'message': str(stock_err)}), 409
    except sqlite3.OperationalError:
        conn.rollback()
        app.logger.exception("Database busy while issuing goods")
        return jsonify({'status': 'error', 'message': 'Database was busy, please try again.'}), 503
    except sqlite3.IntegrityError:
        conn.rollback()
        app.logger.exception("Integrity error while creating delivery %s", delivery_no)
        return jsonify({'status': 'error', 'message': 'Duplicate delivery reference or constraint conflict. Please retry.'}), 409
    except Exception:
        conn.rollback()
        app.logger.exception("Failed to create issue")
        return jsonify({'status': 'error', 'message': 'Failed to issue goods.'}), 500
    finally:
        conn.close()

    # Step 4: Generate PDF and queue email AFTER commit & close
    pdf_path = None
    try:
        pdf_path = generate_pdf_for_delivery(
            delivery_no, order_ref, recipient, recipient_phone, recipient_email,
            address, driver_name, driver_phone, vehicle_reg, remarks,
            normalized_lines, prepared_by=username,
            turnboy_name=turnboy_name, turnboy_phone=turnboy_phone
        )
        if pdf_path:
            conn2 = get_conn()
            try:
                conn2.execute("UPDATE deliveries SET document_path = ? WHERE id = ?", (pdf_path, delivery_id))
                conn2.commit()
                app.logger.info("PDF generated at: %s", pdf_path)
            finally:
                conn2.close()
    except Exception:
        app.logger.exception("PDF generation failed for delivery %s", delivery_id)

    emailed = False
    if pdf_path and recipient_email:
        try:
            emailed = bool(send_delivery_email(recipient_email, delivery_no, order_ref, pdf_path, delivery_id))
        except Exception as err:
            app.logger.exception("Failed to queue delivery email for %s", delivery_no)
            conn3 = get_conn()
            try:
                conn3.execute(
                    "UPDATE deliveries SET email_error = ? WHERE id = ?",
                    (str(err)[:500], delivery_id)
                )
                conn3.commit()
            except Exception:
                app.logger.exception("Failed to record email_error for delivery %s", delivery_id)
            finally:
                conn3.close()

    return jsonify({
        'status': 'ok',
        'delivery_id': delivery_id,
        'delivery_no': delivery_no,
        'order_ref': order_ref,
        'driver_name': driver_name,
        'driver_phone': driver_phone,
        'turnboy_name': turnboy_name,
        'turnboy_phone': turnboy_phone,
        'pdf_generated': bool(pdf_path),
        'email_queued': emailed,
    }), 200


@app.route('/issue/<int:delivery_id>/pdf')
def download_delivery_pdf(delivery_id):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT document_path, delivery_no FROM deliveries WHERE id = ?", (delivery_id,))
        row = cur.fetchone()
    finally:
        conn.close()

    if not row or not row['document_path']:
        abort(404)

    docs_root = os.path.realpath(_get_docs_dir())
    real_path = os.path.realpath(row['document_path'])
    try:
        in_docs_dir = os.path.commonpath([docs_root, real_path]) == docs_root
    except ValueError:
        in_docs_dir = False

    if not in_docs_dir or not real_path.lower().endswith('.pdf') or not os.path.isfile(real_path):
        abort(404)

    safe_name = SAFE_FILENAME_RE.sub('_', str(row['delivery_no'] or delivery_id))
    return send_file(
        real_path,
        mimetype='application/pdf',
        as_attachment=False,
        download_name=f"{safe_name}.pdf"
    )


@app.route('/delivery/<string:delivery_no>')
def print_delivery_note(delivery_no):
    delivery_no = _clean_str(delivery_no)
    if not delivery_no:
        abort(404)

    tx = None
    lines = []
    db_failed = False

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM deliveries WHERE LOWER(delivery_no) = LOWER(?)", (delivery_no,))
        tx_row = cur.fetchone()
        if tx_row:
            tx = dict(tx_row)

            # Backfill missing driver / turnboy name or phone from DB for older rows
            if tx.get('driver_id') and (not tx.get('driver_name') or not tx.get('driver_phone')):
                cur.execute("SELECT name, phone FROM drivers WHERE id = ?", (tx['driver_id'],))
                d_row = cur.fetchone()
                if d_row:
                    tx['driver_name'] = tx.get('driver_name') or d_row['name'] or ''
                    tx['driver_phone'] = tx.get('driver_phone') or d_row['phone'] or ''

            tb_cols = _get_table_columns(cur, 'turnboys')
            if tb_cols and tx.get('turnboy_id') and (not tx.get('turnboy_name') or not tx.get('turnboy_phone')):
                tb_phone_col = "phone" if 'phone' in tb_cols else "'' AS phone"
                cur.execute(f"SELECT name, {tb_phone_col} FROM turnboys WHERE id = ?", (tx['turnboy_id'],))
                tb_row = cur.fetchone()
                if tb_row:
                    tx['turnboy_name'] = tx.get('turnboy_name') or tb_row['name'] or ''
                    tx['turnboy_phone'] = tx.get('turnboy_phone') or tb_row['phone'] or ''

            dl_cols = _get_table_columns(cur, 'delivery_lines')

            if 'item_sku' in dl_cols and 'sku' in dl_cols:
                sku_expr = "COALESCE(NULLIF(dl.item_sku, ''), dl.sku)"
            elif 'item_sku' in dl_cols:
                sku_expr = "dl.item_sku"
            else:
                sku_expr = "dl.sku"

            unit_expr = (
                "COALESCE(NULLIF(dl.unit, ''), i.unit, 'pcs')"
                if 'unit' in dl_cols
                else "COALESCE(i.unit, 'pcs')"
            )

            if 'batch_no' in dl_cols and 'batch_id' in dl_cols:
                batch_expr = "COALESCE(NULLIF(dl.batch_no, ''), dl.batch_id, '')"
            elif 'batch_no' in dl_cols:
                batch_expr = "COALESCE(dl.batch_no, '')"
            elif 'batch_id' in dl_cols:
                batch_expr = "COALESCE(dl.batch_id, '')"
            else:
                batch_expr = "''"

            joins = [f"LEFT JOIN items i ON i.sku = {sku_expr}"]
            if 'location_id' in dl_cols:
                loc_cols = _get_table_columns(cur, 'locations')
                joins.append("LEFT JOIN locations l ON l.id = dl.location_id")
                if 'location' in dl_cols:
                    loc_expr = "COALESCE(NULLIF(l.name, ''), dl.location, '')"
                elif 'code' in loc_cols:
                    loc_expr = "COALESCE(NULLIF(l.name, ''), NULLIF(l.code, ''), '')"
                else:
                    loc_expr = "COALESCE(l.name, '')"
            elif 'location' in dl_cols:
                loc_expr = "COALESCE(dl.location, '')"
            else:
                loc_expr = "''"

            cur.execute(f"""
                SELECT {sku_expr} AS sku,
                       COALESCE(NULLIF(i.name, ''), {sku_expr}) AS name,
                       dl.qty,
                       {unit_expr} AS unit,
                       {batch_expr} AS batch_id,
                       {loc_expr} AS location
                FROM delivery_lines dl
                {' '.join(joins)}
                WHERE dl.delivery_id = ?
            """, (tx['id'],))

            for r in cur.fetchall():
                d = dict(r)
                try:
                    d['qty'] = _normalize_qty(d['qty'] or 0)
                except (TypeError, ValueError):
                    pass
                lines.append(d)
    except Exception:
        db_failed = True
        app.logger.exception("Failed to load delivery note %s for printing", delivery_no)
    finally:
        conn.close()

    if db_failed:
        abort(500)
    if not tx:
        abort(404)

    return render_template('delivery_note.html', tx=tx, lines=lines)

# @app.route('/issue')
# def issue():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
#         items_list = [dict(r) for r in cur.fetchall()]
#         cur.execute("SELECT name FROM locations ORDER BY name ASC")
#         locations_list = [r['name'] for r in cur.fetchall()]
#         cur.execute("SELECT id, name, phone, license_no FROM drivers ORDER BY name ASC")
#         drivers_list = [dict(r) for r in cur.fetchall()]
#         cur.execute("SELECT id, reg_no, make_model, capacity FROM vehicles ORDER BY reg_no ASC")
#         vehicles_list = [dict(r) for r in cur.fetchall()]
#     except Exception:
#         app.logger.exception("Failed to load issue page data")
#         items_list, locations_list, drivers_list, vehicles_list = [], [], [], []
#     finally:
#         conn.close()

#     return render_template(
#         'issue.html', items=items_list, locations=locations_list,
#         drivers=drivers_list, vehicles=vehicles_list,
#         user=session.get('username'), csrf_token=generate_csrf()
#     )


# @app.route('/api/issue', methods=['POST'])
# def api_issue():
#     """
#     Confirms a delivery in one shot:
#       1. auto-generates delivery_no / order_ref
#       2. resolves the chosen driver/vehicle (or accepts free text)
#       3. saves the picked lines, decrements item on_hand, writes stock_ledger entries
#       4. generates the delivery note PDF (stored for later printing/download)
#       5. emails the PDF to the recipient if an email address was given
#     """
#     data = request.get_json(silent=True) or {}

#     recipient = (data.get('recipient') or '').strip()
#     recipient_phone = (data.get('recipient_phone') or '').strip()
#     recipient_email = (data.get('recipient_email') or '').strip()
#     address = (data.get('address') or '').strip()
#     remarks = (data.get('remarks') or '').strip()
#     order_ref_in = (data.get('order_ref') or '').strip()
#     driver_id = data.get('driver_id') or None
#     vehicle_id = data.get('vehicle_id') or None
#     # free-text fallbacks, used if no driver_id/vehicle_id was selected
#     driver_name = (data.get('driver_name') or '').strip()
#     driver_phone = (data.get('driver_phone') or '').strip()
#     vehicle_reg = (data.get('vehicle_reg') or '').strip()
#     lines = data.get('lines') or []

#     if not recipient:
#         return jsonify({'status': 'error', 'message': 'Recipient name is required'}), 400
#     if not lines or not any(l.get('sku') and float(l.get('qty', 0) or 0) > 0 for l in lines):
#         return jsonify({'status': 'error', 'message': 'At least one valid line is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()

#         # resolve driver
#         if driver_id:
#             cur.execute("SELECT name, phone FROM drivers WHERE id = ?", (driver_id,))
#             d = cur.fetchone()
#             if d:
#                 driver_name, driver_phone = d['name'], d['phone']

#         # resolve vehicle
#         if vehicle_id:
#             cur.execute("SELECT reg_no FROM vehicles WHERE id = ?", (vehicle_id,))
#             v = cur.fetchone()
#             if v:
#                 vehicle_reg = v['reg_no']

#         delivery_no = generate_delivery_no()
#         order_ref = order_ref_in or generate_order_ref()

#         cur.execute("""
#             INSERT INTO deliveries (
#                 delivery_no, order_ref, recipient, recipient_phone, recipient_email,
#                 address, vehicle_id, vehicle_reg, driver_id, driver_name, driver_phone,
#                 remarks, created_by, confirmed, confirmed_at, created_at, updated_at
#             ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, datetime('now'), datetime('now'), datetime('now'))
#         """, (delivery_no, order_ref, recipient, recipient_phone, recipient_email,
#               address, vehicle_id, vehicle_reg, driver_id, driver_name, driver_phone,
#               remarks, session.get('username', 'web')))
#         delivery_id = cur.lastrowid

#         clean_lines = []
#         for ln in lines:
#             sku = (ln.get('sku') or '').strip()
#             try:
#                 qty = float(ln.get('qty') or 0)
#             except (TypeError, ValueError):
#                 qty = 0
#             if not sku or qty <= 0:
#                 continue
#             location = (ln.get('location') or '').strip() or None
#             batch_id = (ln.get('batch_id') or '').strip() or None

#             cur.execute("""
#                 INSERT INTO delivery_lines (delivery_id, sku, qty, location, batch_id)
#                 VALUES (?, ?, ?, ?, ?)
#             """, (delivery_id, sku, qty, location, batch_id))

#             cur.execute("""
#                 INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, reference, batch_no, created_by, when_ts, notes)
#                 VALUES (?, ?, ?, 'ISSUE', ?, ?, ?, datetime('now'), ?)
#             """, (sku, sku, -abs(qty), delivery_no, batch_id, session.get('username', 'web'), f"Delivery {delivery_no}"))
#             cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) - ?, updated_at = datetime('now') WHERE sku = ?", (abs(qty), sku))

#             clean_lines.append({'sku': sku, 'qty': qty, 'location': location, 'batch_id': batch_id})

#         conn.commit()

#         # generate the delivery note PDF
#         pdf_path = None
#         try:
#             pdf_path = generate_pdf_for_delivery(
#                 delivery_no, order_ref, recipient, recipient_phone, recipient_email,
#                 address, driver_name, driver_phone, vehicle_reg, remarks, clean_lines
#             )
#             cur.execute("UPDATE deliveries SET document_path = ? WHERE id = ?", (pdf_path, delivery_id))
#             conn.commit()
#         except Exception:
#             app.logger.exception("PDF generation failed for delivery %s", delivery_id)

#         emailed = False
#         if pdf_path and recipient_email:
#             send_delivery_email(recipient_email, delivery_no, order_ref, pdf_path, delivery_id)
#             emailed = True

#         return jsonify({
#             'status': 'ok',
#             'delivery_id': delivery_id,
#             'delivery_no': delivery_no,
#             'order_ref': order_ref,
#             'pdf_generated': bool(pdf_path),
#             'email_queued': emailed,
#         })
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create issue")
#         return jsonify({'status': 'error', 'message': 'Failed to issue goods'}), 500
#     finally:
#         conn.close()
# @app.route('/api/issue', methods=['POST'])
# def api_issue():
#     """
#     Create a delivery (issue) and persist lines using schema column names:
#     delivery_lines.item_sku, location_id, batch_no, expiry, line_notes.
#     """
#     data = request.get_json(silent=True) or {}

#     recipient = (data.get('recipient') or '').strip()
#     recipient_phone = (data.get('recipient_phone') or '').strip()
#     recipient_email = (data.get('recipient_email') or '').strip()
#     address = (data.get('address') or '').strip()
#     remarks = (data.get('remarks') or '').strip()
#     order_ref_in = (data.get('order_ref') or '').strip()
#     driver_id = data.get('driver_id') or None
#     vehicle_id = data.get('vehicle_id') or None
#     driver_name = (data.get('driver_name') or '').strip()
#     driver_phone = (data.get('driver_phone') or '').strip()
#     vehicle_reg = (data.get('vehicle_reg') or '').strip()
#     lines = data.get('lines') or []

#     if not recipient:
#         return jsonify({'status': 'error', 'message': 'Recipient name is required'}), 400

#     # Normalize and validate lines first (ensure item_sku present)
#     normalized_lines = []
#     for ln in lines:
#         if not isinstance(ln, dict):
#             continue
#         item_sku = (ln.get('item_sku') or ln.get('sku') or '').strip()
#         try:
#             qty = float(ln.get('qty') or 0)
#         except (TypeError, ValueError):
#             qty = 0
#         if not item_sku or qty <= 0:
#             app.logger.debug("Skipping invalid issue line (missing sku or qty): %s", ln)
#             continue
#         unit = (ln.get('unit') or '').strip() or 'pcs'

#         # prefer numeric location_id; accept location or location_id
#         location_id = None
#         if ln.get('location_id') is not None:
#             location_id = ln.get('location_id')
#         elif ln.get('location') is not None:
#             try:
#                 location_id = int(ln.get('location'))
#             except Exception:
#                 location_id = None

#         # use batch_no column (DB uses batch_no)
#         batch_no = (ln.get('batch') or ln.get('batch_id') or ln.get('batch_no') or '').strip() or None
#         expiry = (ln.get('expiry') or '').strip() or None
#         line_notes = (ln.get('line_notes') or ln.get('notes') or '').strip() or None

#         normalized_lines.append({
#             'item_sku': item_sku,
#             'qty': qty,
#             'unit': unit,
#             'location_id': location_id,
#             'batch_no': batch_no,
#             'expiry': expiry,
#             'line_notes': line_notes
#         })

#     if not normalized_lines:
#         return jsonify({'status': 'error', 'message': 'At least one valid line is required.'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()

#         # resolve driver
#         if driver_id:
#             cur.execute("SELECT name, phone FROM drivers WHERE id = ?", (driver_id,))
#             d = cur.fetchone()
#             if d:
#                 driver_name, driver_phone = d['name'], d['phone']

#         # resolve vehicle
#         if vehicle_id:
#             cur.execute("SELECT reg_no FROM vehicles WHERE id = ?", (vehicle_id,))
#             v = cur.fetchone()
#             if v:
#                 vehicle_reg = v['reg_no']

#         delivery_no = generate_delivery_no()
#         order_ref = order_ref_in or generate_order_ref()

#         cur.execute("""
#             INSERT INTO deliveries (
#                 delivery_no, order_ref, recipient, recipient_phone, recipient_email,
#                 address, vehicle_id, vehicle_reg, driver_id, driver_name, driver_phone,
#                 remarks, created_by, confirmed, confirmed_at, created_at, updated_at
#             ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, datetime('now'), datetime('now'), datetime('now'))
#         """, (delivery_no, order_ref, recipient, recipient_phone, recipient_email,
#               address, vehicle_id, vehicle_reg, driver_id, driver_name, driver_phone,
#               remarks, session.get('username', 'web')))
#         delivery_id = cur.lastrowid

#         # Insert normalized lines using schema column names
#         for ln in normalized_lines:
#             item_sku = ln['item_sku']
#             qty = ln['qty']
#             unit = ln['unit']
#             location_id = ln['location_id']
#             batch_no = ln['batch_no']
#             expiry = ln['expiry']
#             line_notes = ln['line_notes']

#             cur.execute("""
#                 INSERT INTO delivery_lines
#                     (delivery_id, item_sku, qty, unit, location_id, batch_no, expiry, line_notes)
#                 VALUES (?, ?, ?, ?, ?, ?, ?, ?)
#             """, (delivery_id, item_sku, qty, unit, location_id, batch_no, expiry, line_notes))

#             # ledger: record negative qty for issue
#             cur.execute("""
#                 INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, reference, batch_no, created_by, when_ts, notes)
#                 VALUES (?, ?, ?, 'ISSUE', ?, ?, ?, datetime('now'), ?)
#             """, (item_sku, item_sku, -abs(qty), delivery_no, batch_no, session.get('username', 'web'), f"Delivery {delivery_no}"))

#             # decrement on_hand; if item missing, create placeholder with negative on_hand
#             cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) - ?, updated_at = datetime('now') WHERE sku = ?", (abs(qty), item_sku))
#             if cur.rowcount == 0:
#                 cur.execute("""
#                     INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
#                     VALUES (?, ?, ?, '', ?, NULL, datetime('now'), datetime('now'))
#                 """, (item_sku, item_sku, unit, -qty))

#         conn.commit()

#         # generate the delivery note PDF
#         pdf_path = None
#         try:
#             pdf_path = generate_pdf_for_delivery(
#                 delivery_no, order_ref, recipient, recipient_phone, recipient_email,
#                 address, driver_name, driver_phone, vehicle_reg, remarks, normalized_lines
#             )
#             if pdf_path:
#                 cur.execute("UPDATE deliveries SET document_path = ? WHERE id = ?", (pdf_path, delivery_id))
#                 conn.commit()
#                 app.logger.info("PDF generated at: %s", pdf_path)
#         except Exception:
#             app.logger.exception("PDF generation failed for delivery %s", delivery_id)

#         emailed = False
#         if pdf_path and recipient_email:
#             try:
#                 send_delivery_email(recipient_email, delivery_no, order_ref, pdf_path, delivery_id)
#                 emailed = True
#             except Exception:
#                 app.logger.exception("Failed to send delivery email for %s", delivery_id)

#         return jsonify({
#             'status': 'ok',
#             'delivery_id': delivery_id,
#             'delivery_no': delivery_no,
#             'order_ref': order_ref,
#             'pdf_generated': bool(pdf_path),
#             'email_queued': emailed,
#         })
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create issue")
#         return jsonify({'status': 'error', 'message': 'Failed to issue goods'}), 500
#     finally:
#         conn.close()


# import os
# import re
# from datetime import datetime, timezone
# from reportlab.lib import colors
# from reportlab.lib.pagesizes import A4
# from reportlab.pdfgen import canvas

# BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# DOCS_DIR = os.path.join(BASE_DIR, 'generated_docs')


# def _fmt_qty(val):
#     try:
#         num = float(val or 0)
#         return str(int(num)) if num.is_integer() else f"{num:g}"
#     except (TypeError, ValueError):
#         return str(val or '0')


# def _fit_text(c, text, font_name, font_size, max_width):
#     text = str(text or '')
#     if c.stringWidth(text, font_name, font_size) <= max_width:
#         return text
#     ellipsis = '...'
#     while text and c.stringWidth(text + ellipsis, font_name, font_size) > max_width:
#         text = text[:-1]
#     return text + ellipsis


# def generate_pdf_for_delivery(
#     delivery_no, order_ref, recipient, recipient_phone, recipient_email,
#     address, driver_name, driver_phone, vehicle_reg, remarks, lines,
#     prepared_by='web'
# ):
#     os.makedirs(DOCS_DIR, exist_ok=True)
#     safe_no = re.sub(r'[^A-Za-z0-9._-]+', '_', str(delivery_no or 'delivery'))
#     pdf_path = os.path.join(DOCS_DIR, f"{safe_no}.pdf")

#     c = canvas.Canvas(pdf_path, pagesize=A4)
#     width, height = A4
#     left = 40
#     right = width - 40
#     now_str = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')

#     def draw_header():
#         c.setFont("Helvetica-Bold", 15)
#         c.drawString(left, height - 48, "Busia County Warehouse")
#         c.setFont("Helvetica", 10)
#         c.drawString(left, height - 66, f"Delivery Note: {delivery_no or ''}")
#         c.drawString(left, height - 80, f"Order / PO Ref: {order_ref or ''}")

#         c.setFont("Helvetica", 9)
#         c.drawRightString(right, height - 48, f"Date: {now_str}")
#         c.drawRightString(right, height - 62, f"Recipient: {recipient or ''}")
#         if recipient_phone:
#             c.drawRightString(right, height - 75, f"Phone: {recipient_phone}")
#         if recipient_email:
#             c.drawRightString(right, height - 88, f"Email: {recipient_email}")
#         if address:
#             c.drawRightString(right, height - 101, f"Address: {address}")

#         c.setStrokeColor(colors.HexColor("#cccccc"))
#         c.line(left, height - 116, right, height - 116)

#     def draw_table_header(y_pos):
#         c.setFillColor(colors.HexColor("#f2f2f2"))
#         c.rect(left, y_pos - 6, right - left, 20, stroke=0, fill=1)
#         c.setFillColor(colors.black)
#         c.setFont("Helvetica-Bold", 9)
#         c.drawString(left + 4, y_pos, "SKU")
#         c.drawString(130, y_pos, "Description")
#         c.drawString(308, y_pos, "Batch")
#         c.drawRightString(442, y_pos, "Qty")
#         c.drawString(456, y_pos, "Location")
#         c.setStrokeColor(colors.HexColor("#999999"))
#         c.line(left, y_pos - 6, right, y_pos - 6)
#         return y_pos - 22

#     draw_header()
#     y = draw_table_header(height - 140)

#     c.setStrokeColor(colors.HexColor("#e5e5e5"))
#     for ln in (lines or []):
#         if y < 120:
#             c.showPage()
#             draw_header()
#             y = draw_table_header(height - 140)

#         sku = ln.get('item_sku') or ln.get('sku') or ''
#         name = ln.get('name') or sku
#         batch = ln.get('batch_no') or ln.get('batch_id') or '—'
#         qty_str = _fmt_qty(ln.get('qty'))
#         unit = ln.get('unit') or ''
#         qty_display = f"{qty_str} {unit}".strip()
#         location = ln.get('location') or '—'

#         c.setFont("Helvetica", 8.5)
#         c.setFillColor(colors.black)
#         c.drawString(left + 4, y, _fit_text(c, sku, "Helvetica", 8.5, 82))
#         c.drawString(130, y, _fit_text(c, name, "Helvetica", 8.5, 172))
#         c.drawString(308, y, _fit_text(c, batch, "Helvetica", 8.5, 76))
#         c.drawRightString(442, y, _fit_text(c, qty_display, "Helvetica", 8.5, 58))
#         c.drawString(456, y, _fit_text(c, location, "Helvetica", 8.5, right - 456))

#         c.line(left, y - 6, right, y - 6)
#         y -= 18

#     y -= 16
#     if y < 110:
#         c.showPage()
#         y = height - 60

#     c.setFont("Helvetica", 9)
#     driver_display = driver_name or '—'
#     if driver_name and driver_phone:
#         driver_display = f"{driver_name} ({driver_phone})"
#     elif not driver_name and driver_phone:
#         driver_display = driver_phone

#     c.drawString(left, y, f"Driver: {driver_display}")
#     c.drawString(300, y, f"Vehicle: {vehicle_reg or '—'}")
#     y -= 18

#     if remarks:
#         c.drawString(left, y, _fit_text(c, f"Remarks: {remarks}", "Helvetica", 9, right - left))
#         y -= 18

#     c.drawString(left, y, f"Prepared by: {prepared_by or 'web'}")
#     y -= 30
#     c.drawString(left, y, "Recipient signature: __________________________     Date: _________________")

#     c.save()
#     return pdf_path

# @app.route('/issue/<int:delivery_id>/pdf')
# def download_delivery_pdf(delivery_id):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT document_path, delivery_no FROM deliveries WHERE id = ?", (delivery_id,))
#         row = cur.fetchone()
#     finally:
#         conn.close()

#     if not row or not row['document_path'] or not os.path.exists(row['document_path']):
#         abort(404)

#     from flask import send_file
#     return send_file(row['document_path'], as_attachment=False,
#                       download_name=f"{row['delivery_no'] or delivery_id}.pdf")

# @app.route('/delivery/<string:delivery_no>')
# def print_delivery_note(delivery_no):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT * FROM deliveries WHERE delivery_no = ?", (delivery_no,))
#         tx = cur.fetchone()
#         if not tx:
#             abort(404)
#         cur.execute("""
#             SELECT dl.item_sku AS sku, i.name AS name, dl.qty, dl.unit,
#                    dl.batch_no AS batch_id,
#                    COALESCE(l.name, l.code, '') AS location
#             FROM delivery_lines dl
#             LEFT JOIN items i ON i.sku = dl.item_sku
#             LEFT JOIN locations l ON l.id = dl.location_id
#             WHERE dl.delivery_id = ?
#         """, (tx['id'],))
#         lines = [dict(r) for r in cur.fetchall()]
#     finally:
#         conn.close()
#     return render_template('delivery_note.html', tx=dict(tx), lines=lines)

# @app.route('/delivery/<string:delivery_no>')
# def print_delivery_note(delivery_no):
#     """Printable HTML view of a delivery note (opens window.print() automatically)."""
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT * FROM deliveries WHERE delivery_no = ?", (delivery_no,))
#         tx = cur.fetchone()
#         if not tx:
#             abort(404)
#         cur.execute("""
#             SELECT dl.sku, i.name AS name, dl.qty, dl.location, dl.batch_id
#             FROM delivery_lines dl
#             LEFT JOIN items i ON i.sku = dl.sku
#             WHERE dl.delivery_id = ?
#         """, (tx['id'],))
#         lines = [dict(r) for r in cur.fetchall()]
#     finally:
#         conn.close()

#     return render_template('delivery_note.html', tx=dict(tx), lines=lines)


# -------------------------------------------------------------------
# Ledger
# -------------------------------------------------------------------
# def _fmt_ledger_ts(value):
#     if value is None:
#         return ''
#     if hasattr(value, 'strftime'):
#         return value.strftime('%Y-%m-%d %H:%M:%S')
#     return str(value).strip()


# def _fmt_ledger_qty(value):
#     try:
#         num = float(value or 0)
#         if not math.isfinite(num) or num == 0:
#             return '0', 'zero'
#         body = str(int(num)) if num.is_integer() else f"{num:g}"
#         if num > 0:
#             return f"+{body}", 'pos'
#         return body, 'neg'
#     except (TypeError, ValueError):
#         return str(value or '0'), 'zero'


# @app.route('/ledger', methods=['GET'])
# def ledger():
#     q = (request.args.get('q') or '').strip()
#     txn_type_filter = (request.args.get('type') or '').strip().upper()
#     loc_filter_id = _parse_optional_int(request.args.get('location_id'))
#     try:
#         limit = int(request.args.get('limit') or 200)
#     except ValueError:
#         limit = 200
#     limit = max(10, min(limit, 1000))

#     rows = []
#     locations_list = []
#     txn_types = []

#     conn = get_conn()
#     try:
#         cur = conn.cursor()

#         # Filter dropdown data
#         cur.execute("SELECT id, name FROM locations ORDER BY name ASC")
#         locations_list = [dict(r) for r in cur.fetchall()]

#         sl_cols = _get_table_columns(cur, 'stock_ledger')
#         loc_cols = _get_table_columns(cur, 'locations')

#         ts_expr = (
#             "sl.when_ts" if 'when_ts' in sl_cols
#             else ("sl.created_at" if 'created_at' in sl_cols else "''")
#         )
#         type_expr = (
#             "COALESCE(sl.txn_type, '')" if 'txn_type' in sl_cols
#             else ("COALESCE(sl.movement_type, '')" if 'movement_type' in sl_cols else "''")
#         )

#         if 'sku' in sl_cols and 'item_sku' in sl_cols:
#             sku_expr = "COALESCE(NULLIF(sl.sku, ''), NULLIF(sl.item_sku, ''), '')"
#         elif 'item_sku' in sl_cols:
#             sku_expr = "COALESCE(sl.item_sku, '')"
#         elif 'sku' in sl_cols:
#             sku_expr = "COALESCE(sl.sku, '')"
#         else:
#             sku_expr = "''"

#         if 'batch_no' in sl_cols and 'batch_id' in sl_cols:
#             batch_expr = "COALESCE(NULLIF(sl.batch_no, ''), NULLIF(sl.batch_id, ''), '')"
#         elif 'batch_no' in sl_cols:
#             batch_expr = "COALESCE(sl.batch_no, '')"
#         elif 'batch_id' in sl_cols:
#             batch_expr = "COALESCE(sl.batch_id, '')"
#         else:
#             batch_expr = "''"

#         ref_expr = "COALESCE(sl.reference, '')" if 'reference' in sl_cols else "''"
#         user_expr = "COALESCE(sl.created_by, '')" if 'created_by' in sl_cols else "''"
#         notes_expr = "COALESCE(sl.notes, '')" if 'notes' in sl_cols else "''"

#         if 'txn_type' in sl_cols or 'movement_type' in sl_cols:
#             cur.execute(f"""
#                 SELECT DISTINCT UPPER({type_expr}) AS t
#                 FROM stock_ledger sl
#                 WHERE TRIM({type_expr}) <> ''
#                 ORDER BY t ASC
#             """)
#             txn_types = [r['t'] for r in cur.fetchall() if r['t']]

#         # Build dynamic JOINs for items and locations
#         joins = [f"LEFT JOIN items i ON i.sku = {sku_expr}"]

#         def _loc_label(alias):
#             if 'code' in loc_cols:
#                 return f"COALESCE(NULLIF({alias}.name, ''), NULLIF({alias}.code, ''), '')"
#             return f"COALESCE({alias}.name, '')"

#         loc_id_cols = []
#         if 'location_id' in sl_cols:
#             joins.append("LEFT JOIN locations l_main ON l_main.id = sl.location_id")
#             loc_main_expr = _loc_label('l_main')
#             loc_id_sel = "sl.location_id AS location_id"
#             loc_id_cols.append('sl.location_id')
#         else:
#             loc_main_expr = "''"
#             loc_id_sel = "NULL AS location_id"

#         if 'from_location_id' in sl_cols:
#             joins.append("LEFT JOIN locations l_from ON l_from.id = sl.from_location_id")
#             loc_from_expr = _loc_label('l_from')
#             loc_id_cols.append('sl.from_location_id')
#         else:
#             loc_from_expr = "''"

#         if 'to_location_id' in sl_cols:
#             joins.append("LEFT JOIN locations l_to ON l_to.id = sl.to_location_id")
#             loc_to_expr = _loc_label('l_to')
#             loc_id_cols.append('sl.to_location_id')
#         else:
#             loc_to_expr = "''"

#         # Parameterized filters
#         where_clauses = []
#         params = []

#         if q:
#             like_val = f"%{q}%"
#             search_cols = [sku_expr, "COALESCE(i.name, '')", ref_expr, batch_expr, user_expr, notes_expr]
#             where_clauses.append("(" + " OR ".join(f"{col} LIKE ?" for col in search_cols) + ")")
#             params.extend([like_val] * len(search_cols))

#         if txn_type_filter:
#             where_clauses.append(f"UPPER({type_expr}) = ?")
#             params.append(txn_type_filter)

#         if loc_filter_id is not None and loc_id_cols:
#             where_clauses.append("(" + " OR ".join(f"{col} = ?" for col in loc_id_cols) + ")")
#             params.extend([loc_filter_id] * len(loc_id_cols))

#         where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

#         order_parts = []
#         if 'when_ts' in sl_cols or 'created_at' in sl_cols:
#             order_parts.append(f"{ts_expr} DESC")
#         if 'id' in sl_cols:
#             order_parts.append("sl.id DESC")
#         order_sql = ("ORDER BY " + ", ".join(order_parts)) if order_parts else ""

#         cur.execute(f"""
#             SELECT {ts_expr} AS created_at,
#                    {type_expr} AS movement_type,
#                    {sku_expr} AS sku,
#                    COALESCE(NULLIF(i.name, ''), '') AS item_name,
#                    COALESCE(NULLIF(i.unit, ''), '') AS unit,
#                    sl.qty AS qty,
#                    {batch_expr} AS batch_no,
#                    {ref_expr} AS reference,
#                    {user_expr} AS username,
#                    {notes_expr} AS notes,
#                    {loc_id_sel},
#                    {loc_main_expr} AS loc_main,
#                    {loc_from_expr} AS loc_from,
#                    {loc_to_expr} AS loc_to
#             FROM stock_ledger sl
#             {' '.join(joins)}
#             {where_sql}
#             {order_sql}
#             LIMIT ?
#         """, (*params, limit))

#         for r in cur.fetchall():
#             loc_from = r['loc_from'] or ''
#             loc_to = r['loc_to'] or ''
#             loc_main = r['loc_main'] or ''

#             if loc_from and loc_to and loc_from != loc_to:
#                 location_display = f"{loc_from} → {loc_to}"
#             else:
#                 location_display = loc_main or loc_to or loc_from or ''

#             qty_display, qty_sign = _fmt_ledger_qty(r['qty'])

#             rows.append({
#                 'created_at': _fmt_ledger_ts(r['created_at']),
#                 'movement_type': (r['movement_type'] or '').upper(),
#                 'sku': r['sku'] or '',
#                 'item_name': r['item_name'] or '',
#                 'unit': r['unit'] or '',
#                 'location_id': r['location_id'],
#                 'location': location_display,
#                 'batch_no': r['batch_no'] or '',
#                 'qty': r['qty'],
#                 'qty_display': qty_display,
#                 'qty_sign': qty_sign,
#                 'reference': r['reference'] or '',
#                 'username': r['username'] or '',
#                 'notes': r['notes'] or '',
#             })
#     except Exception:
#         app.logger.exception("Failed to load ledger")
#         rows = []
#     finally:
#         conn.close()

#     return render_template(
#         'ledger.html',
#         rows=rows,
#         locations=locations_list,
#         txn_types=txn_types,
#         filters={
#             'q': q,
#             'type': txn_type_filter,
#             'location_id': loc_filter_id or '',
#             'limit': limit,
#         },
#         user=session.get('username'),
#         csrf_token=generate_csrf()
#     )



def _fmt_ledger_ts(value):
    if value is None:
        return ''
    if hasattr(value, 'strftime'):
        return value.strftime('%Y-%m-%d %H:%M:%S')
    return str(value).strip()


def _fmt_ledger_num(value):
    try:
        num = float(value or 0)
        if not math.isfinite(num):
            return '0'
        rounded = round(num, 4)
        if rounded == 0:
            return '0'
        if rounded.is_integer():
            return f"{int(rounded):,}"
        return f"{rounded:,.4f}".rstrip('0').rstrip('.')
    except (TypeError, ValueError):
        return str(value or '0')


def _fmt_ledger_qty(value, movement_type=''):
    mtype = (movement_type or '').upper()
    try:
        num = float(value or 0)
        if not math.isfinite(num):
            return '0', 'zero'
        rounded = round(num, 4)
        if rounded == 0:
            return '0', 'zero'
        body = _fmt_ledger_num(abs(rounded))
        # Single-entry TRANSFER moves stock without changing total inventory
        if mtype == 'TRANSFER':
            return f"⇄ {body}", 'move'
        if rounded > 0:
            return f"+{body}", 'pos'
        return f"-{body}", 'neg'
    except (TypeError, ValueError):
        return str(value or '0'), 'zero'


@app.route('/ledger', methods=['GET'])
def ledger():
    q = (request.args.get('q') or '').strip()
    txn_type_filter = (request.args.get('type') or '').strip().upper()
    loc_filter_id = _parse_optional_int(request.args.get('location_id'))
    try:
        limit = int(request.args.get('limit') or 200)
    except ValueError:
        limit = 200
    limit = max(10, min(limit, 1000))

    rows = []
    locations_list = []
    txn_types = []
    load_error = False
    summary = {
        'entry_count': 0,
        'received': '0',
        'issued': '0',
        'transferred': '0',
        'transferred_sub': '0 moved',
        'net': '0',
        'net_sign': 'zero',
    }

    conn = get_conn()
    try:
        cur = conn.cursor()

        sl_cols = _get_table_columns(cur, 'stock_ledger')
        loc_cols = _get_table_columns(cur, 'locations')

        code_sel = "code," if 'code' in loc_cols else "'' AS code,"
        cur.execute(f"SELECT id, {code_sel} name FROM locations ORDER BY LOWER(name) ASC")
        locations_list = [dict(r) for r in cur.fetchall()]

        ts_expr = (
            "sl.when_ts" if 'when_ts' in sl_cols
            else ("sl.created_at" if 'created_at' in sl_cols else "''")
        )

        if 'txn_type' in sl_cols and 'movement_type' in sl_cols:
            type_expr = "COALESCE(NULLIF(sl.txn_type, ''), NULLIF(sl.movement_type, ''), '')"
        elif 'txn_type' in sl_cols:
            type_expr = "COALESCE(sl.txn_type, '')"
        elif 'movement_type' in sl_cols:
            type_expr = "COALESCE(sl.movement_type, '')"
        else:
            type_expr = "''"

        if 'sku' in sl_cols and 'item_sku' in sl_cols:
            sku_expr = "COALESCE(NULLIF(sl.sku, ''), NULLIF(sl.item_sku, ''), '')"
        elif 'item_sku' in sl_cols:
            sku_expr = "COALESCE(sl.item_sku, '')"
        elif 'sku' in sl_cols:
            sku_expr = "COALESCE(sl.sku, '')"
        else:
            sku_expr = "''"

        if 'batch_no' in sl_cols and 'batch_id' in sl_cols:
            batch_expr = "COALESCE(NULLIF(sl.batch_no, ''), NULLIF(sl.batch_id, ''), '')"
        elif 'batch_no' in sl_cols:
            batch_expr = "COALESCE(sl.batch_no, '')"
        elif 'batch_id' in sl_cols:
            batch_expr = "COALESCE(sl.batch_id, '')"
        else:
            batch_expr = "''"

        ref_expr = "COALESCE(sl.reference, '')" if 'reference' in sl_cols else "''"
        user_expr = "COALESCE(sl.created_by, '')" if 'created_by' in sl_cols else "''"
        notes_expr = "COALESCE(sl.notes, '')" if 'notes' in sl_cols else "''"

        if 'txn_type' in sl_cols or 'movement_type' in sl_cols:
            cur.execute(f"""
                SELECT DISTINCT UPPER({type_expr}) AS t
                FROM stock_ledger sl
                WHERE TRIM({type_expr}) <> ''
                ORDER BY t ASC
            """)
            txn_types = [r['t'] for r in cur.fetchall() if r['t']]

        # Keep an active query-string type selectable even on an empty DB
        if txn_type_filter and txn_type_filter not in txn_types:
            txn_types = sorted(set(txn_types + [txn_type_filter]))

        # Dynamic JOINs for items and locations
        joins = [f"LEFT JOIN items i ON i.sku = {sku_expr}"]

        def _loc_label(alias):
            if 'code' in loc_cols:
                return f"COALESCE(NULLIF({alias}.name, ''), NULLIF({alias}.code, ''), '')"
            return f"COALESCE({alias}.name, '')"

        has_main = 'location_id' in sl_cols
        has_from = 'from_location_id' in sl_cols
        has_to = 'to_location_id' in sl_cols

        if has_main:
            joins.append("LEFT JOIN locations l_main ON l_main.id = sl.location_id")
            loc_main_expr = _loc_label('l_main')
            loc_id_sel = "sl.location_id AS location_id"
        else:
            loc_main_expr = "''"
            loc_id_sel = "NULL AS location_id"

        if has_from:
            joins.append("LEFT JOIN locations l_from ON l_from.id = sl.from_location_id")
            loc_from_expr = _loc_label('l_from')
        else:
            loc_from_expr = "''"

        if has_to:
            joins.append("LEFT JOIN locations l_to ON l_to.id = sl.to_location_id")
            loc_to_expr = _loc_label('l_to')
        else:
            loc_to_expr = "''"

        # Parameterized filters
        where_clauses = []
        params = []

        if q:
            like_val = f"%{q}%"
            search_cols = [sku_expr, "COALESCE(i.name, '')", ref_expr, batch_expr, user_expr, notes_expr]
            where_clauses.append("(" + " OR ".join(f"{col} LIKE ?" for col in search_cols) + ")")
            params.extend([like_val] * len(search_cols))

        if txn_type_filter:
            where_clauses.append(f"UPPER({type_expr}) = ?")
            params.append(txn_type_filter)

        # Accurate location filter for double-entry TRANSFER_OUT / TRANSFER_IN rows:
        # match strictly on sl.location_id when present; only check from/to columns
        # for single-entry TRANSFER rows or legacy rows where sl.location_id is NULL.
        if loc_filter_id is not None:
            loc_conds = []
            fallback_cols = [c for c, ok in (('sl.from_location_id', has_from), ('sl.to_location_id', has_to)) if ok]
            if has_main:
                loc_conds.append("sl.location_id = ?")
                params.append(loc_filter_id)
                if fallback_cols:
                    fb_or = " OR ".join(f"{c} = ?" for c in fallback_cols)
                    loc_conds.append(f"(UPPER({type_expr}) = 'TRANSFER' AND ({fb_or}))")
                    params.extend([loc_filter_id] * len(fallback_cols))
                    loc_conds.append(f"(sl.location_id IS NULL AND ({fb_or}))")
                    params.extend([loc_filter_id] * len(fallback_cols))
            elif fallback_cols:
                for c in fallback_cols:
                    loc_conds.append(f"{c} = ?")
                    params.append(loc_filter_id)

            if loc_conds:
                where_clauses.append("(" + " OR ".join(loc_conds) + ")")

        where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

        # Accurate KPI totals over ALL matching rows (not truncated by LIMIT)
        cur.execute(f"""
            SELECT COUNT(*) AS entry_count,
                   COALESCE(SUM(CASE WHEN UPPER({type_expr}) = 'RECEIVE' THEN ABS(sl.qty) ELSE 0 END), 0) AS total_received,
                   COALESCE(SUM(CASE WHEN UPPER({type_expr}) = 'ISSUE' THEN ABS(sl.qty) ELSE 0 END), 0) AS total_issued,
                   COALESCE(SUM(CASE WHEN UPPER({type_expr}) = 'TRANSFER_IN' THEN ABS(sl.qty) ELSE 0 END), 0) AS transfer_in,
                   COALESCE(SUM(CASE WHEN UPPER({type_expr}) = 'TRANSFER_OUT' THEN ABS(sl.qty) ELSE 0 END), 0) AS transfer_out,
                   COALESCE(SUM(CASE WHEN UPPER({type_expr}) = 'TRANSFER' THEN ABS(sl.qty) ELSE 0 END), 0) AS transfer_single,
                   COALESCE(SUM(sl.qty), 0) AS net_movement
            FROM stock_ledger sl
            {' '.join(joins)}
            {where_sql}
        """, tuple(params))
        agg = cur.fetchone()
        if agg:
            t_in = float(agg['transfer_in'] or 0)
            t_out = float(agg['transfer_out'] or 0)
            t_single = float(agg['transfer_single'] or 0)

            if loc_filter_id is not None:
                transferred_val = t_in + t_out + t_single
                parts = []
                if t_in > 0:
                    parts.append(f"+{_fmt_ledger_num(t_in)} in")
                if t_out > 0:
                    parts.append(f"-{_fmt_ledger_num(t_out)} out")
                if t_single > 0:
                    parts.append(f"⇄ {_fmt_ledger_num(t_single)} single")
                transferred_sub = " · ".join(parts) if parts else "No bin transfers"
            elif txn_type_filter == 'TRANSFER_OUT':
                transferred_val = t_out
                transferred_sub = "Outgoing legs only"
            elif txn_type_filter == 'TRANSFER_IN':
                transferred_val = t_in
                transferred_sub = "Incoming legs only"
            else:
                # Globally count only the IN leg of double-entry pairs (+ single-entry rows)
                transferred_val = t_in + t_single
                transferred_sub = "Nets to 0 globally" if t_in > 0 else "Single-entry moves"

            net_val = float(agg['net_movement'] or 0)
            net_display, net_sign = _fmt_ledger_qty(net_val)

            summary = {
                'entry_count': int(agg['entry_count'] or 0),
                'received': _fmt_ledger_num(agg['total_received']),
                'issued': _fmt_ledger_num(agg['total_issued']),
                'transferred': _fmt_ledger_num(transferred_val),
                'transferred_sub': transferred_sub,
                'net': net_display,
                'net_sign': net_sign,
            }

        order_parts = []
        if 'when_ts' in sl_cols or 'created_at' in sl_cols:
            order_parts.append(f"{ts_expr} DESC")
        if 'id' in sl_cols:
            order_parts.append("sl.id DESC")
        order_sql = ("ORDER BY " + ", ".join(order_parts)) if order_parts else ""

        cur.execute(f"""
            SELECT {ts_expr} AS created_at,
                   {type_expr} AS movement_type,
                   {sku_expr} AS sku,
                   COALESCE(NULLIF(i.name, ''), '') AS item_name,
                   COALESCE(NULLIF(i.unit, ''), '') AS unit,
                   sl.qty AS qty,
                   {batch_expr} AS batch_no,
                   {ref_expr} AS reference,
                   {user_expr} AS username,
                   {notes_expr} AS notes,
                   {loc_id_sel},
                   {loc_main_expr} AS loc_main,
                   {loc_from_expr} AS loc_from,
                   {loc_to_expr} AS loc_to
            FROM stock_ledger sl
            {' '.join(joins)}
            {where_sql}
            {order_sql}
            LIMIT ?
        """, (*params, limit))

        for r in cur.fetchall():
            mtype = (r['movement_type'] or '').upper()
            loc_from = r['loc_from'] or ''
            loc_to = r['loc_to'] or ''
            loc_main = r['loc_main'] or ''
            location_sub = ''

            if mtype == 'TRANSFER_OUT':
                location_display = loc_main or loc_from or ''
                if loc_to and loc_to != location_display:
                    location_sub = f"→ {loc_to}"
            elif mtype == 'TRANSFER_IN':
                location_display = loc_main or loc_to or ''
                if loc_from and loc_from != location_display:
                    location_sub = f"← {loc_from}"
            elif loc_from and loc_to and loc_from != loc_to:
                location_display = f"{loc_from} → {loc_to}"
            else:
                location_display = loc_main or loc_to or loc_from or ''

            ref_val = r['reference'] or ''
            raw_notes = (r['notes'] or '').strip()
            # Suppress auto-generated boilerplate notes that duplicate the route/ref columns
            hide_notes = (
                not raw_notes
                or raw_notes == f"GRN {ref_val}"
                or raw_notes == f"Delivery {ref_val}"
                or (ref_val and raw_notes.startswith(f"Transfer {ref_val}:"))
            )

            qty_display, qty_sign = _fmt_ledger_qty(r['qty'], movement_type=mtype)

            rows.append({
                'created_at': _fmt_ledger_ts(r['created_at']),
                'movement_type': mtype,
                'sku': r['sku'] or '',
                'item_name': r['item_name'] or '',
                'unit': r['unit'] or '',
                'location_id': r['location_id'],
                'location': location_display,
                'location_sub': location_sub,
                'batch_no': r['batch_no'] or '',
                'qty': r['qty'],
                'qty_display': qty_display,
                'qty_sign': qty_sign,
                'reference': ref_val,
                'username': r['username'] or '',
                'notes': '' if hide_notes else raw_notes,
            })
    except Exception:
        load_error = True
        app.logger.exception("Failed to load ledger")
        rows = []
    finally:
        conn.close()

    return render_template(
        'ledger.html',
        rows=rows,
        locations=locations_list,
        txn_types=txn_types,
        summary=summary,
        load_error=load_error,
        filters={
            'q': q,
            'type': txn_type_filter,
            'location_id': loc_filter_id or '',
            'limit': limit,
        },
        user=session.get('username'),
        csrf_token=generate_csrf()
    )

# @app.route('/ledger')
# def ledger():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             SELECT when_ts AS created_at, txn_type AS movement_type, sku, qty, reference, created_by AS username
#             FROM stock_ledger ORDER BY when_ts DESC LIMIT 200
#         """)
#         rows = [dict(r) for r in cur.fetchall()]
#     except Exception:
#         app.logger.exception("Failed to load ledger")
#         rows = []
#     finally:
#         conn.close()
#     return render_template('ledger.html', rows=rows, user=session.get('username'))


# -------------------------------------------------------------------
# Locations
# -------------------------------------------------------------------
# @app.route('/locations')
# def locations():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT id, code, name, type, capacity, description FROM locations ORDER BY name ASC")
#         rows = [dict(r) for r in cur.fetchall()]
#     except Exception:
#         app.logger.exception("Failed to load locations")
#         rows = []
#     finally:
#         conn.close()
#     return render_template('locations.html', locations=rows, user=session.get('username'))


# @app.route('/api/locations', methods=['POST'])
# def api_create_location():
#     data = request.get_json(silent=True) or {}
#     code = (data.get('code') or '').strip()
#     name = (data.get('name') or '').strip()
#     loc_type = (data.get('type') or '').strip() or 'Storage'
#     try:
#         capacity = int(data.get('capacity') or 0)
#     except (TypeError, ValueError):
#         capacity = 0
#     description = (data.get('description') or '').strip()

#     if not name:
#         return jsonify({'status': 'error', 'message': 'Name is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         if code:
#             cur.execute("SELECT COUNT(1) AS cnt FROM locations WHERE code = ?", (code,))
#             if cur.fetchone()['cnt'] > 0:
#                 return jsonify({'status': 'error', 'message': 'Location code already exists'}), 400
#         else:
#             prefix = ''.join(c for c in loc_type.upper() if c.isalnum())[:4] or 'LOC'
#             code = f"{prefix}-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"

#         cur.execute("""
#             INSERT INTO locations (code, name, type, capacity, description, created_at, updated_at)
#             VALUES (?, ?, ?, ?, ?, datetime('now'), datetime('now'))
#         """, (code, name, loc_type, capacity, description))
#         conn.commit()

#         cur.execute("SELECT id, code, name, type, capacity, description FROM locations WHERE code = ?", (code,))
#         loc = dict(cur.fetchone())
#         return jsonify({'status': 'ok', 'location': loc}), 201
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create location")
#         return jsonify({'status': 'error', 'message': 'Failed to create location'}), 500
#     finally:
#         conn.close()


# @app.route('/export_locations')
# def export_locations():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT code, name, type, capacity, description FROM locations ORDER BY name ASC")
#         rows = cur.fetchall()

#         si = io.StringIO()
#         writer = csv.writer(si)
#         writer.writerow(['Code', 'Name', 'Type', 'Capacity', 'Description'])
#         for r in rows:
#             writer.writerow([r['code'], r['name'], r['type'], r['capacity'], r['description']])

#         output = make_response(si.getvalue())
#         output.headers["Content-Disposition"] = "attachment; filename=locations.csv"
#         output.headers["Content-type"] = "text/csv"
#         return output
#     except Exception:
#         app.logger.exception("Failed to export locations")
#         return redirect(url_for('locations'))
#     finally:
#         conn.close()


# @app.route('/api/locations/<string:code>', methods=['PUT'])
# def api_update_location(code):
#     data = request.get_json(silent=True) or {}
#     new_code = (data.get('code') or '').strip()
#     name = (data.get('name') or '').strip()
#     loc_type = (data.get('type') or '').strip() or 'Storage'
#     try:
#         capacity = int(data.get('capacity') or 0)
#     except (TypeError, ValueError):
#         capacity = 0
#     description = (data.get('description') or '').strip()

#     if not name:
#         return jsonify({'status': 'error', 'message': 'Name is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT id FROM locations WHERE code = ?", (code,))
#         if not cur.fetchone():
#             return jsonify({'status': 'error', 'message': 'Location not found'}), 404

#         final_code = new_code or code
#         if new_code and new_code != code:
#             cur.execute("SELECT COUNT(1) AS cnt FROM locations WHERE code = ?", (new_code,))
#             if cur.fetchone()['cnt'] > 0:
#                 return jsonify({'status': 'error', 'message': 'New code already exists'}), 400

#         cur.execute("""
#             UPDATE locations SET code = ?, name = ?, type = ?, capacity = ?, description = ?, updated_at = datetime('now')
#             WHERE code = ?
#         """, (final_code, name, loc_type, capacity, description, code))
#         conn.commit()

#         cur.execute("SELECT id, code, name, type, capacity, description FROM locations WHERE code = ?", (final_code,))
#         loc = dict(cur.fetchone())
#         return jsonify({'status': 'ok', 'location': loc}), 200
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to update location")
#         return jsonify({'status': 'error', 'message': 'Failed to update location'}), 500
#     finally:
#         conn.close()


# @app.route('/api/locations/<string:code>', methods=['DELETE'])
# def api_delete_location(code):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT id FROM locations WHERE code = ?", (code,))
#         if not cur.fetchone():
#             return jsonify({'status': 'error', 'message': 'Location not found'}), 404

#         cur.execute("SELECT COUNT(1) AS cnt FROM stock_ledger WHERE location_id = (SELECT id FROM locations WHERE code = ?)", (code,))
#         if cur.fetchone()['cnt'] > 0:
#             return jsonify({'status': 'error', 'message': 'Cannot delete a location with stock movements.'}), 400

#         cur.execute("DELETE FROM locations WHERE code = ?", (code,))
#         conn.commit()
#         return jsonify({'status': 'ok'}), 200
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to delete location")
#         return jsonify({'status': 'error', 'message': 'Failed to delete location'}), 500
#     finally:
#         conn.close()

import csv
import io
import math
import re
import secrets
import sqlite3
from datetime import datetime, timezone
from flask import (
    flash, jsonify, make_response, redirect,
    render_template, request, session, url_for
)

LOC_CODE_RE = re.compile(r'^[A-Za-z0-9_.-]+$')
DEFAULT_LOCATION_TYPES = ['Storage', 'Receiving', 'Picking', 'Dispatch', 'Other']
ALLOWED_LOCATION_SORTS = {
    'name', 'code', 'capacity_desc', 'stock_desc', 'util_desc', 'active_desc'
}


def parse_capacity(val):
    """Returns a non-negative int capacity (0 when blank). Raises ValueError on invalid input."""
    if val is None:
        return 0
    if isinstance(val, bool):
        raise ValueError('Capacity must be a non-negative whole number.')
    s = str(val).strip()
    if s == '':
        return 0
    try:
        num = float(s)
    except (TypeError, ValueError):
        raise ValueError('Capacity must be a non-negative whole number.')
    if not math.isfinite(num) or num < 0 or not num.is_integer():
        raise ValueError('Capacity must be a whole number of 0 or greater.')
    return int(num)


def _normalize_loc_id(val):
    if val is None or str(val).strip() == '':
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return val


def _generate_unique_location_code(cur, loc_type):
    prefix = ''.join(c for c in (loc_type or '').upper() if c.isalnum())[:4] or 'LOC'
    for _ in range(8):
        stamp = datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')
        candidate = f"{prefix}-{stamp}-{secrets.token_hex(2).upper()}"
        cur.execute("SELECT 1 FROM locations WHERE LOWER(code) = LOWER(?)", (candidate,))
        if not cur.fetchone():
            return candidate
    return f"{prefix}-{secrets.token_hex(4).upper()}"


def _count_location_movements(cur, location_id):
    sl_cols = _get_table_columns(cur, 'stock_ledger')
    loc_cols = [c for c in ('location_id', 'from_location_id', 'to_location_id') if c in sl_cols]
    if not loc_cols:
        return 0
    where = " OR ".join(f"{c} = ?" for c in loc_cols)
    cur.execute(f"SELECT COUNT(1) AS cnt FROM stock_ledger WHERE {where}", tuple(location_id for _ in loc_cols))
    return int(cur.fetchone()['cnt'] or 0)


def _build_locations_stats_map(cur):
    """Schema-safe per-location aggregation of net units, active SKUs, movements, and last activity."""
    sl_cols = _get_table_columns(cur, 'stock_ledger')
    if not sl_cols:
        return {}

    has_loc = 'location_id' in sl_cols
    has_from = 'from_location_id' in sl_cols
    has_to = 'to_location_id' in sl_cols
    if not (has_loc or has_from or has_to):
        return {}

    type_expr = (
        "COALESCE(sl.txn_type, '')" if 'txn_type' in sl_cols
        else ("COALESCE(sl.movement_type, '')" if 'movement_type' in sl_cols else "''")
    )
    if 'sku' in sl_cols and 'item_sku' in sl_cols:
        sku_expr = "COALESCE(NULLIF(sl.sku, ''), NULLIF(sl.item_sku, ''), '')"
    elif 'item_sku' in sl_cols:
        sku_expr = "COALESCE(sl.item_sku, '')"
    elif 'sku' in sl_cols:
        sku_expr = "COALESCE(sl.sku, '')"
    else:
        sku_expr = "''"

    ts_expr = (
        "COALESCE(sl.when_ts, '')" if 'when_ts' in sl_cols
        else ("COALESCE(sl.created_at, '')" if 'created_at' in sl_cols else "''")
    )
    loc_expr = "sl.location_id" if has_loc else "NULL"
    from_expr = "sl.from_location_id" if has_from else "NULL"
    to_expr = "sl.to_location_id" if has_to else "NULL"

    cur.execute(f"""
        SELECT {type_expr} AS txn_type,
               {sku_expr} AS sku,
               COALESCE(sl.qty, 0) AS qty,
               {ts_expr} AS ts,
               {loc_expr} AS loc_id,
               {from_expr} AS from_loc_id,
               {to_expr} AS to_loc_id
        FROM stock_ledger sl
    """)

    stats_map = {}

    def _ensure(lid):
        if lid not in stats_map:
            stats_map[lid] = {
                'movement_count': 0,
                'units_stored': 0.0,
                'skus': {},
                'last_ts': '',
            }
        return stats_map[lid]

    for r in cur.fetchall():
        t = (r['txn_type'] or '').upper()
        sku = (r['sku'] or '').strip()
        ts = str(r['ts'] or '').strip()
        try:
            q_val = float(r['qty'] or 0)
        except (TypeError, ValueError):
            q_val = 0.0
        if not math.isfinite(q_val):
            q_val = 0.0

        loc_id = _normalize_loc_id(r['loc_id'])
        from_id = _normalize_loc_id(r['from_loc_id'])
        to_id = _normalize_loc_id(r['to_loc_id'])

        if t == 'TRANSFER':
            if from_id is not None and to_id is not None and from_id != to_id:
                abs_q = abs(q_val)
                st_f = _ensure(from_id)
                st_f['movement_count'] += 1
                st_f['units_stored'] -= abs_q
                if sku:
                    st_f['skus'][sku] = st_f['skus'].get(sku, 0.0) - abs_q
                if ts and ts > st_f['last_ts']:
                    st_f['last_ts'] = ts

                st_t = _ensure(to_id)
                st_t['movement_count'] += 1
                st_t['units_stored'] += abs_q
                if sku:
                    st_t['skus'][sku] = st_t['skus'].get(sku, 0.0) + abs_q
                if ts and ts > st_t['last_ts']:
                    st_t['last_ts'] = ts
            else:
                target = loc_id if loc_id is not None else (to_id if to_id is not None else from_id)
                if target is not None:
                    st = _ensure(target)
                    st['movement_count'] += 1
                    if ts and ts > st['last_ts']:
                        st['last_ts'] = ts
            continue

        target = loc_id if loc_id is not None else (to_id if to_id is not None else from_id)
        if target is None:
            continue
        st = _ensure(target)
        st['movement_count'] += 1
        st['units_stored'] += q_val
        if sku:
            st['skus'][sku] = st['skus'].get(sku, 0.0) + q_val
        if ts and ts > st['last_ts']:
            st['last_ts'] = ts

    return stats_map


def _enrich_location_row(row_dict, stat=None):
    loc_id = _normalize_loc_id(row_dict.get('id'))
    code = _clean_str(row_dict.get('code'))
    name = _clean_str(row_dict.get('name')) or code
    loc_type = _clean_str(row_dict.get('type')) or 'Storage'
    try:
        capacity = max(0, int(row_dict.get('capacity') or 0))
    except (TypeError, ValueError):
        capacity = 0
    description = _clean_str(row_dict.get('description'))

    raw_units = float(stat['units_stored']) if stat else 0.0
    if abs(raw_units) < 1e-9 or not math.isfinite(raw_units):
        raw_units = 0.0
    units_clean = int(raw_units) if raw_units.is_integer() else round(raw_units, 2)
    sku_count = sum(1 for v in stat['skus'].values() if abs(v) >= 1e-9) if stat else 0
    movement_count = int(stat['movement_count']) if stat else 0
    last_ts = _fmt_ledger_ts(stat['last_ts']) if (stat and stat.get('last_ts')) else ''

    if capacity > 0:
        if raw_units < 0:
            util_pct = 0
            bar_pct = 100
            is_over = False
            is_near_full = False
            usage_status = 'negative'
        else:
            util_pct = round((raw_units / capacity) * 100) if raw_units > 0 else 0
            bar_pct = min(100, max(4, util_pct)) if raw_units > 0 else 0
            is_over = raw_units > capacity
            is_near_full = (not is_over) and (util_pct >= 85)
            usage_status = (
                'over' if is_over
                else ('near_full' if is_near_full else ('occupied' if raw_units > 0 else 'empty'))
            )
    else:
        util_pct = None
        bar_pct = 0
        is_over = False
        is_near_full = False
        usage_status = 'negative' if raw_units < 0 else ('occupied' if raw_units > 0 else 'empty')

    type_lower = loc_type.lower()
    if type_lower in ('storage', 'receiving', 'picking', 'dispatch'):
        type_key = type_lower
    else:
        type_key = 'other'

    return {
        'id': loc_id,
        'code': code,
        'name': name,
        'type': loc_type,
        'type_key': type_key,
        'capacity': capacity,
        'capacity_display': f"{capacity:,}" if capacity > 0 else '—',
        'description': description,
        'units_stored': units_clean,
        'units_display': _fmt_qty(raw_units),
        'sku_count': sku_count,
        'movement_count': movement_count,
        'last_movement_ts': last_ts,
        'utilization_pct': util_pct,
        'bar_pct': bar_pct,
        'is_over_capacity': is_over,
        'is_near_full': is_near_full,
        'usage_status': usage_status,
        'can_delete': movement_count == 0,
    }


def _query_locations_enriched(cur, q='', loc_type='', usage='', sort='name'):
    cur.execute("SELECT id, code, name, type, capacity, description FROM locations ORDER BY LOWER(name) ASC")
    raw_rows = [dict(r) for r in cur.fetchall()]
    stats_map = _build_locations_stats_map(cur)

    all_locs = [_enrich_location_row(r, stats_map.get(_normalize_loc_id(r.get('id')))) for r in raw_rows]

    # Build type list (defaults + any custom DB types) with counts
    type_counts = {}
    for loc in all_locs:
        key = loc['type'].lower()
        if key not in type_counts:
            type_counts[key] = {'name': loc['type'], 'count': 0}
        type_counts[key]['count'] += 1

    ordered_types = []
    seen = set()
    for t in DEFAULT_LOCATION_TYPES:
        k = t.lower()
        if k in type_counts:
            ordered_types.append(type_counts[k])
        else:
            ordered_types.append({'name': t, 'count': 0})
        seen.add(k)
    for k, obj in sorted(type_counts.items()):
        if k not in seen:
            ordered_types.append(obj)

    filtered = all_locs
    if q:
        ql = q.lower()
        filtered = [
            loc for loc in filtered
            if ql in loc['code'].lower()
            or ql in loc['name'].lower()
            or ql in loc['type'].lower()
            or ql in loc['description'].lower()
        ]
    if loc_type:
        tl = loc_type.lower()
        filtered = [loc for loc in filtered if loc['type'].lower() == tl]
    if usage == 'occupied':
        filtered = [loc for loc in filtered if loc['units_stored'] > 0 or loc['sku_count'] > 0]
    elif usage == 'empty':
        filtered = [loc for loc in filtered if loc['units_stored'] == 0 and loc['sku_count'] == 0]
    elif usage == 'alert':
        filtered = [loc for loc in filtered if loc['is_over_capacity'] or loc['is_near_full'] or loc['units_stored'] < 0]
    elif usage == 'unrated':
        filtered = [loc for loc in filtered if loc['capacity'] == 0]

    sort_key = sort if sort in ALLOWED_LOCATION_SORTS else 'name'
    if sort_key == 'code':
        filtered.sort(key=lambda x: x['code'].lower())
    elif sort_key == 'capacity_desc':
        filtered.sort(key=lambda x: (-x['capacity'], x['name'].lower()))
    elif sort_key == 'stock_desc':
        filtered.sort(key=lambda x: (-x['units_stored'], x['name'].lower()))
    elif sort_key == 'util_desc':
        filtered.sort(key=lambda x: (-(x['utilization_pct'] if x['utilization_pct'] is not None else -1), -x['units_stored'], x['name'].lower()))
    elif sort_key == 'active_desc':
        filtered.sort(key=lambda x: (-x['movement_count'], -x['units_stored'], x['name'].lower()))
    else:
        filtered.sort(key=lambda x: (x['name'].lower(), x['code'].lower()))

    total_cap = sum(loc['capacity'] for loc in filtered)
    rated_count = sum(1 for loc in filtered if loc['capacity'] > 0)
    rated_units = sum(loc['units_stored'] for loc in filtered if loc['capacity'] > 0 and loc['units_stored'] > 0)
    total_units = sum(loc['units_stored'] for loc in filtered)
    occupied_count = sum(1 for loc in filtered if loc['units_stored'] > 0 or loc['sku_count'] > 0)
    empty_count = len(filtered) - occupied_count
    alert_count = sum(1 for loc in filtered if loc['is_over_capacity'] or loc['is_near_full'] or loc['units_stored'] < 0)

    stats = {
        'total_locations': len(filtered),
        'total_all': len(all_locs),
        'total_capacity': total_cap,
        'total_capacity_display': f"{total_cap:,}",
        'rated_count': rated_count,
        'total_units_display': _fmt_qty(total_units),
        'overall_util_pct': round((rated_units / total_cap) * 100) if total_cap > 0 else None,
        'occupied_count': occupied_count,
        'empty_count': empty_count,
        'alert_count': alert_count,
    }
    return filtered, all_locs, ordered_types, stats


# -------------------------------------------------------------------
# GET /locations — Warehouse Bin & Rack Directory
# -------------------------------------------------------------------
@app.route('/locations', methods=['GET'])
def locations():
    q = _clean_str(request.args.get('q'))
    selected_type = _clean_str(request.args.get('type'))
    usage = _clean_str(request.args.get('usage')).lower()
    if usage not in ('', 'occupied', 'empty', 'alert', 'unrated'):
        usage = ''
    sort_by = _clean_str(request.args.get('sort')).lower() or 'name'
    if sort_by not in ALLOWED_LOCATION_SORTS:
        sort_by = 'name'

    rows, all_rows, location_types = [], [], [{'name': t, 'count': 0} for t in DEFAULT_LOCATION_TYPES]
    stats = {
        'total_locations': 0, 'total_all': 0, 'total_capacity': 0,
        'total_capacity_display': '0', 'rated_count': 0, 'total_units_display': '0',
        'overall_util_pct': None, 'occupied_count': 0, 'empty_count': 0, 'alert_count': 0,
    }

    conn = get_conn()
    try:
        cur = conn.cursor()
        rows, all_rows, location_types, stats = _query_locations_enriched(
            cur, q=q, loc_type=selected_type, usage=usage, sort=sort_by
        )
    except Exception:
        app.logger.exception("Failed to load locations")
    finally:
        conn.close()

    return render_template(
        'locations.html',
        locations=rows,
        all_locations=all_rows,
        location_types=location_types,
        stats=stats,
        filters={
            'q': q,
            'type': selected_type,
            'usage': usage,
            'sort': sort_by,
        },
        user=session.get('username'),
        csrf_token=generate_csrf()
    )


# -------------------------------------------------------------------
# GET /export_locations — Filtered Excel-safe CSV Export
# -------------------------------------------------------------------
@app.route('/export_locations', methods=['GET'])
def export_locations():
    q = _clean_str(request.args.get('q'))
    loc_type = _clean_str(request.args.get('type'))
    usage = _clean_str(request.args.get('usage')).lower()
    if usage not in ('', 'occupied', 'empty', 'alert', 'unrated'):
        usage = ''
    sort_by = _clean_str(request.args.get('sort')).lower() or 'name'
    if sort_by not in ALLOWED_LOCATION_SORTS:
        sort_by = 'name'

    conn = get_conn()
    try:
        cur = conn.cursor()
        rows, _, _, _ = _query_locations_enriched(
            cur, q=q, loc_type=loc_type, usage=usage, sort=sort_by
        )

        si = io.StringIO()
        writer = csv.writer(si)
        writer.writerow([
            'Code', 'Name', 'Type', 'Capacity', 'Units Stored',
            'Active SKUs', 'Utilization (%)', 'Movements', 'Last Activity (UTC)', 'Description'
        ])
        for loc in rows:
            writer.writerow([
                _csv_safe(loc['code']),
                _csv_safe(loc['name']),
                _csv_safe(loc['type']),
                loc['capacity'],
                loc['units_stored'],
                loc['sku_count'],
                f"{loc['utilization_pct']}%" if loc['utilization_pct'] is not None else '',
                loc['movement_count'],
                _csv_safe(loc['last_movement_ts']),
                _csv_safe(loc['description']),
            ])

        output = make_response(si.getvalue().encode('utf-8-sig'))
        output.headers['Content-Disposition'] = 'attachment; filename="locations.csv"'
        output.headers['Content-Type'] = 'text/csv; charset=utf-8'
        return output
    except Exception:
        app.logger.exception("Failed to export locations")
        flash('Failed to export locations CSV.', 'danger')
        return redirect(url_for('locations'))
    finally:
        conn.close()


# -------------------------------------------------------------------
# POST /api/locations — Create a new location
# -------------------------------------------------------------------
@app.route('/api/locations', methods=['POST'])
def api_create_location():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'status': 'error', 'message': 'Invalid or empty JSON payload.'}), 400

    code = _clean_str(data.get('code'))
    name = _clean_str(data.get('name'))
    loc_type = _clean_str(data.get('type')) or 'Storage'
    description = _clean_str(data.get('description'))

    if not name:
        return jsonify({'status': 'error', 'message': 'Location name is required.'}), 400
    if code and not LOC_CODE_RE.match(code):
        return jsonify({
            'status': 'error',
            'message': 'Code may only contain letters, numbers, hyphens, underscores, and dots.'
        }), 400

    try:
        capacity = parse_capacity(data.get('capacity'))
    except ValueError as err:
        return jsonify({'status': 'error', 'message': str(err)}), 400

    conn = get_conn()
    try:
        cur = conn.cursor()
        if code:
            cur.execute("SELECT 1 FROM locations WHERE LOWER(code) = LOWER(?)", (code,))
            if cur.fetchone():
                return jsonify({'status': 'error', 'message': f"Location code '{code}' already exists."}), 400
        else:
            code = _generate_unique_location_code(cur, loc_type)

        cur.execute("""
            INSERT INTO locations (code, name, type, capacity, description, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, datetime('now'), datetime('now'))
        """, (code, name, loc_type, capacity, description))
        conn.commit()

        cur.execute("SELECT id, code, name, type, capacity, description FROM locations WHERE code = ?", (code,))
        loc = _enrich_location_row(dict(cur.fetchone()), None)
        return jsonify({'status': 'ok', 'location': loc}), 201
    except sqlite3.IntegrityError:
        conn.rollback()
        return jsonify({'status': 'error', 'message': f"Location code '{code}' already exists."}), 400
    except Exception:
        conn.rollback()
        app.logger.exception("Failed to create location")
        return jsonify({'status': 'error', 'message': 'Server error creating location.'}), 500
    finally:
        conn.close()


# -------------------------------------------------------------------
# PUT /api/locations/<code> — Update an existing location
# -------------------------------------------------------------------
@app.route('/api/locations/<string:code>', methods=['PUT'])
def api_update_location(code):
    code = _clean_str(code)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'status': 'error', 'message': 'Invalid or empty JSON payload.'}), 400

    new_code = _clean_str(data.get('code'))
    name = _clean_str(data.get('name'))
    loc_type = _clean_str(data.get('type')) or 'Storage'
    description = _clean_str(data.get('description'))

    if not name:
        return jsonify({'status': 'error', 'message': 'Location name is required.'}), 400
    if new_code and new_code != code and not LOC_CODE_RE.match(new_code):
        return jsonify({
            'status': 'error',
            'message': 'Code may only contain letters, numbers, hyphens, underscores, and dots.'
        }), 400

    try:
        capacity = parse_capacity(data.get('capacity'))
    except ValueError as err:
        return jsonify({'status': 'error', 'message': str(err)}), 400

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM locations WHERE code = ?", (code,))
        existing = cur.fetchone()
        if not existing:
            return jsonify({'status': 'error', 'message': 'Location not found.'}), 404
        loc_id = int(existing['id'])

        final_code = new_code or code
        if final_code != code:
            cur.execute(
                "SELECT 1 FROM locations WHERE LOWER(code) = LOWER(?) AND id != ?",
                (final_code, loc_id)
            )
            if cur.fetchone():
                return jsonify({'status': 'error', 'message': f"Location code '{final_code}' already exists."}), 400

        cur.execute("""
            UPDATE locations
            SET code = ?, name = ?, type = ?, capacity = ?, description = ?, updated_at = datetime('now')
            WHERE id = ?
        """, (final_code, name, loc_type, capacity, description, loc_id))
        conn.commit()

        cur.execute("SELECT id, code, name, type, capacity, description FROM locations WHERE id = ?", (loc_id,))
        stats_map = _build_locations_stats_map(cur)
        loc = _enrich_location_row(dict(cur.fetchone()), stats_map.get(loc_id))
        return jsonify({'status': 'ok', 'location': loc}), 200
    except sqlite3.IntegrityError:
        conn.rollback()
        return jsonify({'status': 'error', 'message': 'Location code already exists.'}), 400
    except Exception:
        conn.rollback()
        app.logger.exception("Failed to update location %s", code)
        return jsonify({'status': 'error', 'message': 'Server error updating location.'}), 500
    finally:
        conn.close()


# -------------------------------------------------------------------
# DELETE /api/locations/<code> — Delete unused location safely
# -------------------------------------------------------------------
@app.route('/api/locations/<string:code>', methods=['DELETE'])
def api_delete_location(code):
    code = _clean_str(code)
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, name FROM locations WHERE code = ?", (code,))
        row = cur.fetchone()
        if not row:
            return jsonify({'status': 'error', 'message': 'Location not found.'}), 404
        loc_id = int(row['id'])

        move_cnt = _count_location_movements(cur, loc_id)
        if move_cnt > 0:
            noun = 'movement' if move_cnt == 1 else 'movements'
            return jsonify({
                'status': 'error',
                'message': f"Cannot delete: this location has {move_cnt} recorded stock {noun}."
            }), 400

        cur.execute("DELETE FROM locations WHERE id = ?", (loc_id,))
        conn.commit()
        return jsonify({'status': 'ok', 'deleted_code': code}), 200
    except sqlite3.IntegrityError:
        conn.rollback()
        return jsonify({
            'status': 'error',
            'message': 'Cannot delete: this location is still referenced by existing records.'
        }), 400
    except Exception:
        conn.rollback()
        app.logger.exception("Failed to delete location %s", code)
        return jsonify({'status': 'error', 'message': 'Server error deleting location.'}), 500
    finally:
        conn.close()


# -------------------------------------------------------------------
# GET /api/locations/<code>/stock — Bin contents & recent activity
# -------------------------------------------------------------------
@app.route('/api/locations/<string:code>/stock', methods=['GET'])
def api_location_stock(code):
    code = _clean_str(code)
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, code, name, type, capacity, description FROM locations WHERE code = ?", (code,))
        loc_row = cur.fetchone()
        if not loc_row:
            return jsonify({'status': 'error', 'message': 'Location not found.'}), 404
        loc_id = int(loc_row['id'])

        sl_cols = _get_table_columns(cur, 'stock_ledger')
        if not sl_cols:
            loc_data = _enrich_location_row(dict(loc_row), None)
            return jsonify({'status': 'ok', 'location': loc_data, 'items': [], 'recent_movements': []}), 200

        has_loc = 'location_id' in sl_cols
        has_from = 'from_location_id' in sl_cols
        has_to = 'to_location_id' in sl_cols
        loc_clauses = []
        params = []
        if has_loc:
            loc_clauses.append("sl.location_id = ?")
            params.append(loc_id)
        if has_from:
            loc_clauses.append("sl.from_location_id = ?")
            params.append(loc_id)
        if has_to:
            loc_clauses.append("sl.to_location_id = ?")
            params.append(loc_id)

        if not loc_clauses:
            loc_data = _enrich_location_row(dict(loc_row), None)
            return jsonify({'status': 'ok', 'location': loc_data, 'items': [], 'recent_movements': []}), 200

        type_expr = (
            "COALESCE(sl.txn_type, '')" if 'txn_type' in sl_cols
            else ("COALESCE(sl.movement_type, '')" if 'movement_type' in sl_cols else "''")
        )
        if 'sku' in sl_cols and 'item_sku' in sl_cols:
            sku_expr = "COALESCE(NULLIF(sl.sku, ''), NULLIF(sl.item_sku, ''), '')"
        elif 'item_sku' in sl_cols:
            sku_expr = "COALESCE(sl.item_sku, '')"
        elif 'sku' in sl_cols:
            sku_expr = "COALESCE(sl.sku, '')"
        else:
            sku_expr = "''"

        ts_expr = (
            "COALESCE(sl.when_ts, '')" if 'when_ts' in sl_cols
            else ("COALESCE(sl.created_at, '')" if 'created_at' in sl_cols else "''")
        )
        ref_expr = "COALESCE(sl.reference, '')" if 'reference' in sl_cols else "''"
        loc_expr = "sl.location_id" if has_loc else "NULL"
        from_expr = "sl.from_location_id" if has_from else "NULL"
        to_expr = "sl.to_location_id" if has_to else "NULL"

        order_parts = []
        if 'when_ts' in sl_cols or 'created_at' in sl_cols:
            order_parts.append(f"{ts_expr} DESC")
        if 'id' in sl_cols:
            order_parts.append("sl.id DESC")
        order_sql = ("ORDER BY " + ", ".join(order_parts)) if order_parts else ""

        cur.execute(f"""
            SELECT {ts_expr} AS ts,
                   {type_expr} AS txn_type,
                   {sku_expr} AS sku,
                   COALESCE(NULLIF(i.name, ''), '') AS item_name,
                   COALESCE(NULLIF(i.unit, ''), 'pcs') AS unit,
                   COALESCE(TRIM(i.category), '') AS category,
                   COALESCE(sl.qty, 0) AS qty,
                   {ref_expr} AS reference,
                   {loc_expr} AS loc_id,
                   {from_expr} AS from_loc_id,
                   {to_expr} AS to_loc_id
            FROM stock_ledger sl
            LEFT JOIN items i ON i.sku = {sku_expr}
            WHERE {' OR '.join(loc_clauses)}
            {order_sql}
        """, params)

        sku_totals = {}
        sku_meta = {}
        recent = []
        net_units = 0.0
        move_count = 0
        last_ts = ''

        for r in cur.fetchall():
            move_count += 1
            t = (r['txn_type'] or '').upper()
            sku = (r['sku'] or '').strip()
            q_val = float(r['qty'] or 0)
            ts = str(r['ts'] or '').strip()
            if ts and ts > last_ts:
                last_ts = ts

            lid = _normalize_loc_id(r['loc_id'])
            fid = _normalize_loc_id(r['from_loc_id'])
            tid = _normalize_loc_id(r['to_loc_id'])

            delta = q_val
            if t == 'TRANSFER':
                if fid == loc_id and tid != loc_id:
                    delta = -abs(q_val)
                elif tid == loc_id and fid != loc_id:
                    delta = abs(q_val)
                else:
                    delta = 0.0
            elif lid is not None and lid != loc_id:
                delta = 0.0

            net_units += delta
            if sku:
                sku_totals[sku] = sku_totals.get(sku, 0.0) + delta
                if sku not in sku_meta:
                    sku_meta[sku] = {
                        'name': r['item_name'] or sku,
                        'unit': r['unit'] or 'pcs',
                        'category': r['category'] or 'Uncategorized',
                    }

            if len(recent) < 10:
                d_body = _fmt_qty(delta)
                recent.append({
                    'ts': _fmt_ledger_ts(ts),
                    'txn_type': t,
                    'sku': sku,
                    'item_name': r['item_name'] or sku,
                    'unit': r['unit'] or 'pcs',
                    'qty': int(delta) if delta.is_integer() else round(delta, 2),
                    'qty_display': f"+{d_body}" if delta > 0 else d_body,
                    'reference': r['reference'] or '',
                })

        items_in_bin = []
        for sku, qty in sku_totals.items():
            if abs(qty) < 1e-9:
                continue
            m = sku_meta.get(sku, {'name': sku, 'unit': 'pcs', 'category': 'Uncategorized'})
            items_in_bin.append({
                'sku': sku,
                'name': m['name'],
                'unit': m['unit'],
                'category': m['category'],
                'qty': int(qty) if qty.is_integer() else round(qty, 2),
                'qty_display': _fmt_qty(qty),
            })
        items_in_bin.sort(key=lambda x: (-x['qty'], x['name'].lower()))

        loc_data = _enrich_location_row(dict(loc_row), {
            'movement_count': move_count,
            'units_stored': net_units,
            'skus': sku_totals,
            'last_ts': last_ts,
        })
        return jsonify({
            'status': 'ok',
            'location': loc_data,
            'items': items_in_bin,
            'recent_movements': recent,
        }), 200
    except Exception:
        app.logger.exception("Failed to load stock for location %s", code)
        return jsonify({'status': 'error', 'message': 'Server error loading bin contents.'}), 500
    finally:
        conn.close()


import math
import os
import re
import sqlite3
from datetime import datetime, timezone
from flask import abort, jsonify, render_template, request, send_file, session
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

# Policy flags for /api/transfer
DOUBLE_ENTRY_LEDGER = True       # True: writes TRANSFER_OUT (-qty) & TRANSFER_IN (+qty) rows
                                 # False: writes a single TRANSFER row (+qty) with from/to columns
ALLOW_NEGATIVE_TRANSFER = True   # Set False if every bin balance is strictly seeded in stock_ledger


def ensure_transfer_tables():
    conn = get_conn()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS transfers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                transfer_no TEXT UNIQUE NOT NULL,
                order_ref TEXT,
                transfer_mode TEXT DEFAULT 'bin',
                reason TEXT,
                from_location_id INTEGER,
                from_location TEXT,
                to_location_id INTEGER,
                to_location TEXT,
                vehicle_id INTEGER,
                vehicle_reg TEXT,
                driver_id INTEGER,
                driver_name TEXT,
                driver_phone TEXT,
                turnboy_id INTEGER,
                turnboy_name TEXT,
                turnboy_phone TEXT,
                remarks TEXT,
                created_by TEXT,
                confirmed INTEGER DEFAULT 1,
                confirmed_at DATETIME,
                document_path TEXT,
                created_at DATETIME DEFAULT (datetime('now')),
                updated_at DATETIME DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS transfer_lines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                transfer_id INTEGER NOT NULL,
                sku TEXT NOT NULL,
                item_sku TEXT,
                qty REAL NOT NULL,
                unit TEXT,
                from_location_id INTEGER,
                from_location TEXT,
                to_location_id INTEGER,
                to_location TEXT,
                batch_no TEXT,
                batch_id TEXT,
                expiry TEXT,
                line_notes TEXT,
                FOREIGN KEY (transfer_id) REFERENCES transfers(id) ON DELETE CASCADE
            )
        """)
        conn.commit()
    except Exception:
        app.logger.exception("Failed to ensure transfer tables")
    finally:
        conn.close()


ensure_transfer_tables()


def _generate_transfer_no():
    """Allocates sequential TRF-YYYYMMDD-0001 on a short standalone connection."""
    today = datetime.now(timezone.utc).strftime('%Y%m%d')
    prefix = f"TRF-{today}-"
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT transfer_no FROM transfers WHERE transfer_no LIKE ? ORDER BY transfer_no DESC LIMIT 1",
            (f"{prefix}%",)
        )
        row = cur.fetchone()
        next_num = 1
        if row and row['transfer_no']:
            tail = str(row['transfer_no']).rsplit('-', 1)[-1]
            if tail.isascii() and tail.isdigit():
                next_num = int(tail) + 1
        return f"{prefix}{next_num:04d}"
    finally:
        conn.close()


def _compute_stock_by_location(cur, sl_cols):
    """
    Returns {sku: {str(location_id): normalized_qty}} derived from stock_ledger
    when location_id and qty exist. Fails softly if ledger uses a different schema.
    """
    if not sl_cols or 'qty' not in sl_cols or 'location_id' not in sl_cols:
        return {}
    sku_col = 'item_sku' if 'item_sku' in sl_cols else ('sku' if 'sku' in sl_cols else None)
    if not sku_col:
        return {}

    stock_map = {}
    try:
        cur.execute(f"""
            SELECT {sku_col} AS sku, location_id, SUM(qty) AS bal
            FROM stock_ledger
            WHERE location_id IS NOT NULL AND {sku_col} IS NOT NULL AND {sku_col} != ''
            GROUP BY {sku_col}, location_id
        """)
        for r in cur.fetchall():
            sku = str(r['sku'])
            loc_key = str(r['location_id'])
            try:
                bal = _normalize_qty(r['bal'] or 0)
            except (TypeError, ValueError):
                continue
            stock_map.setdefault(sku, {})[loc_key] = bal
    except Exception:
        app.logger.debug("Could not compute per-location stock from stock_ledger", exc_info=True)
    return stock_map


# -------------------------------------------------------------------
# Stock Transfer PDF generator
# -------------------------------------------------------------------
def generate_pdf_for_transfer(
    transfer_no, order_ref, transfer_mode, reason,
    from_location, to_location, remarks, lines,
    prepared_by='web', vehicle_reg='',
    driver_name='', driver_phone='',
    turnboy_name='', turnboy_phone=''
):
    docs_dir = _get_docs_dir()
    safe_no = SAFE_FILENAME_RE.sub('_', str(transfer_no or 'transfer'))
    pdf_path = os.path.join(docs_dir, f"{safe_no}.pdf")

    c = canvas.Canvas(pdf_path, pagesize=A4)
    width, height = A4
    left = 40
    right = width - 40
    now_str = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    mode_label = "Inter-Warehouse Transfer" if transfer_mode == 'warehouse' else "Internal Bin-to-Bin Transfer"

    def _person_label(name, phone):
        if name and phone:
            return f"{name} ({phone})"
        return name or phone or '—'

    def draw_header():
        # Accent bar
        c.setFillColor(colors.HexColor("#0891b2"))
        c.rect(0, height - 10, width / 2, 10, stroke=0, fill=1)
        c.setFillColor(colors.HexColor("#6366f1"))
        c.rect(width / 2, height - 10, width / 2, 10, stroke=0, fill=1)

        c.setFillColor(colors.HexColor("#0f172a"))
        c.setFont("Helvetica-Bold", 15)
        c.drawString(left, height - 46, "Busia County Warehouse")
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#0891b2"))
        c.drawString(left, height - 62, "STOCK TRANSFER NOTE")

        c.setFillColor(colors.HexColor("#334155"))
        c.setFont("Helvetica", 9)
        c.drawString(left, height - 78, f"Transfer No: {transfer_no or ''}")
        c.drawString(left, height - 91, f"Reference: {order_ref or '—'}")

        c.drawRightString(right, height - 46, f"Date: {now_str}")
        c.drawRightString(right, height - 60, f"Type: {mode_label}")
        if reason:
            c.drawRightString(right, height - 74, _fit_text(c, f"Reason: {reason}", "Helvetica", 9, 240))

        # Origin -> Destination strip
        box_y = height - 134
        c.setFillColor(colors.HexColor("#f1f5f9"))
        c.setStrokeColor(colors.HexColor("#cbd5e1"))
        c.roundRect(left, box_y, right - left, 32, 4, stroke=1, fill=1)

        c.setFont("Helvetica-Bold", 7.5)
        c.setFillColor(colors.HexColor("#0891b2"))
        c.drawString(left + 12, box_y + 20, "FROM (ORIGIN)")
        c.setFillColor(colors.HexColor("#6366f1"))
        c.drawString(width / 2 + 24, box_y + 20, "TO (DESTINATION)")

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#0f172a"))
        c.drawString(left + 12, box_y + 7, _fit_text(c, from_location or 'Multiple bins', "Helvetica-Bold", 10, 210))
        c.drawCentredString(width / 2, box_y + 11, "→")
        c.drawString(width / 2 + 24, box_y + 7, _fit_text(c, to_location or 'Multiple bins', "Helvetica-Bold", 10, 210))

    def draw_table_header(y_pos):
        c.setFillColor(colors.HexColor("#0f172a"))
        c.rect(left, y_pos - 6, right - left, 20, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 8.5)
        c.drawString(left + 6, y_pos, "SKU")
        c.drawString(122, y_pos, "Item Description")
        c.drawString(268, y_pos, "From → To")
        c.drawString(410, y_pos, "Batch")
        c.drawRightString(right - 6, y_pos, "Qty")
        return y_pos - 22

    draw_header()
    y = draw_table_header(height - 158)
    c.setStrokeColor(colors.HexColor("#e2e8f0"))

    total_qty = 0.0
    line_items = list(lines or [])
    for idx, ln in enumerate(line_items):
        if y < 140:
            c.showPage()
            draw_header()
            y = draw_table_header(height - 158)
            c.setStrokeColor(colors.HexColor("#e2e8f0"))

        if idx % 2 == 1:
            c.setFillColor(colors.HexColor("#f8fafc"))
            c.rect(left, y - 6, right - left, 18, stroke=0, fill=1)

        sku = ln.get('sku') or ln.get('item_sku') or ''
        name = ln.get('name') or sku
        route_str = f"{ln.get('from_location') or '—'} → {ln.get('to_location') or '—'}"
        batch = ln.get('batch_no') or ln.get('batch_id') or '—'
        try:
            total_qty += float(ln.get('qty') or 0)
        except (TypeError, ValueError):
            pass
        qty_display = f"{_fmt_qty(ln.get('qty'))} {ln.get('unit') or ''}".strip()

        c.setFillColor(colors.HexColor("#0f172a"))
        c.setFont("Helvetica", 8)
        c.drawString(left + 6, y, _fit_text(c, sku, "Helvetica", 8, 72))
        c.drawString(122, y, _fit_text(c, name, "Helvetica", 8, 140))
        c.drawString(268, y, _fit_text(c, route_str, "Helvetica", 8, 136))
        c.drawString(410, y, _fit_text(c, batch, "Helvetica", 8, 68))
        c.setFont("Helvetica-Bold", 8)
        c.drawRightString(right - 6, y, _fit_text(c, qty_display, "Helvetica-Bold", 8, 66))
        c.line(left, y - 6, right, y - 6)
        y -= 18

    # Totals bar
    c.setFillColor(colors.HexColor("#eef2ff"))
    c.rect(left, y - 4, right - left, 19, stroke=0, fill=1)
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(left + 6, y + 2, f"Total lines: {len(line_items)}")
    c.drawRightString(right - 6, y + 2, f"Total units moved: {_fmt_qty(total_qty)}")
    y -= 28

    if y < 135:
        c.showPage()
        y = height - 60

    c.setFont("Helvetica", 9)
    if transfer_mode == 'warehouse' or vehicle_reg or driver_name or turnboy_name:
        c.drawString(left, y, _fit_text(c, f"Driver: {_person_label(driver_name, driver_phone)}", "Helvetica", 9, 255))
        c.drawString(305, y, _fit_text(c, f"Vehicle: {vehicle_reg or '—'}", "Helvetica", 9, right - 305))
        y -= 16
        c.drawString(left, y, _fit_text(c, f"Turnboy: {_person_label(turnboy_name, turnboy_phone)}", "Helvetica", 9, 255))
        c.drawString(305, y, _fit_text(c, f"Prepared by: {prepared_by or 'web'}", "Helvetica", 9, right - 305))
        y -= 16
    else:
        c.drawString(left, y, _fit_text(c, f"Prepared by: {prepared_by or 'web'}", "Helvetica", 9, 255))
        y -= 16

    if remarks:
        c.drawString(left, y, _fit_text(c, f"Remarks: {remarks}", "Helvetica", 9, right - left))
        y -= 18

    y -= 22
    c.setFont("Helvetica", 8.5)
    c.drawString(left, y, "Dispatched by: ______________________     Received by: ______________________     Date: _____________")

    c.save()
    return pdf_path


# -------------------------------------------------------------------
# GET /transfer — render Stock Transfer page
# -------------------------------------------------------------------
@app.route('/transfer', methods=['GET'])
def transfer():
    items_list, locations_list, drivers_list, turnboys_list, vehicles_list = [], [], [], [], []
    stock_by_loc = {}

    conn = get_conn()
    try:
        cur = conn.cursor()

        cur.execute("SELECT sku, name, unit, COALESCE(on_hand, 0) AS on_hand FROM items ORDER BY LOWER(name) ASC, LOWER(sku) ASC")
        for r in cur.fetchall():
            d = dict(r)
            try:
                d['on_hand'] = _normalize_qty(d['on_hand'] or 0)
            except (TypeError, ValueError):
                d['on_hand'] = 0
            items_list.append(d)

        loc_cols = _get_table_columns(cur, 'locations')
        code_sel = "code," if 'code' in loc_cols else "'' AS code,"
        cur.execute(f"SELECT id, {code_sel} name FROM locations ORDER BY LOWER(name) ASC")
        locations_list = [dict(r) for r in cur.fetchall()]

        sl_cols = _get_table_columns(cur, 'stock_ledger')
        stock_by_loc = _compute_stock_by_location(cur, sl_cols)

        d_cols = _get_table_columns(cur, 'drivers')
        if d_cols:
            phone_sel = "phone" if 'phone' in d_cols else "'' AS phone"
            cur.execute(f"SELECT id, name, {phone_sel} FROM drivers ORDER BY LOWER(name) ASC")
            drivers_list = [dict(r) for r in cur.fetchall()]

        tb_cols = _get_table_columns(cur, 'turnboys')
        if tb_cols:
            tb_phone_sel = "phone" if 'phone' in tb_cols else "'' AS phone"
            cur.execute(f"SELECT id, name, {tb_phone_sel} FROM turnboys ORDER BY LOWER(name) ASC")
            turnboys_list = [dict(r) for r in cur.fetchall()]

        v_cols = _get_table_columns(cur, 'vehicles')
        if v_cols:
            model_sel = "make_model" if 'make_model' in v_cols else "'' AS make_model"
            cur.execute(f"SELECT id, reg_no, {model_sel} FROM vehicles ORDER BY LOWER(reg_no) ASC")
            vehicles_list = [dict(r) for r in cur.fetchall()]
    except Exception:
        app.logger.exception("Failed to load transfer page data")
    finally:
        conn.close()

    return render_template(
        'transfer.html',
        items=items_list,
        locations=locations_list,
        drivers=drivers_list,
        turnboys=turnboys_list,
        vehicles=vehicles_list,
        stock_by_loc=stock_by_loc,
        user=session.get('username'),
        csrf_token=generate_csrf()
    )


# -------------------------------------------------------------------
# POST /api/transfer — validate, persist transfer & paired ledger rows,
# generate Transfer Note PDF
# -------------------------------------------------------------------
@app.route('/api/transfer', methods=['POST'])
def api_transfer():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'status': 'error', 'message': 'Invalid JSON payload.'}), 400

    transfer_mode = (_clean_str(data.get('transfer_mode')) or 'bin').lower()
    if transfer_mode not in ('bin', 'warehouse'):
        return jsonify({'status': 'error', 'message': 'Invalid transfer mode.'}), 400

    order_ref = _clean_str(data.get('order_ref'))
    reason = _clean_str(data.get('reason'))
    remarks = _clean_str(data.get('remarks'))
    username = _clean_str(session.get('username')) or 'web'
    raw_lines = data.get('lines')

    driver_id = _parse_optional_int(data.get('driver_id'))
    driver_name = _clean_str(data.get('driver_name'))
    driver_phone = _clean_str(data.get('driver_phone'))
    turnboy_id = _parse_optional_int(data.get('turnboy_id'))
    turnboy_name = _clean_str(data.get('turnboy_name'))
    turnboy_phone = _clean_str(data.get('turnboy_phone'))
    vehicle_id = _parse_optional_int(data.get('vehicle_id'))
    vehicle_reg = _clean_str(data.get('vehicle_reg'))

    if transfer_mode == 'bin':
        driver_id = turnboy_id = vehicle_id = None
        driver_name = driver_phone = turnboy_name = turnboy_phone = vehicle_reg = ''

    if not isinstance(raw_lines, list) or len(raw_lines) == 0:
        return jsonify({'status': 'error', 'message': 'At least one valid transfer line is required.'}), 400

    # Step 1: Validate header route, lines, crew & stock on a read-only connection
    normalized_lines = []
    line_errors = {}
    header_from_id, header_from_name = None, ''
    header_to_id, header_to_name = None, ''
    requested_by_bin = {}

    read_conn = get_conn()
    try:
        cur = read_conn.cursor()
        tr_cols = _get_table_columns(cur, 'transfers')
        tl_cols = _get_table_columns(cur, 'transfer_lines')
        sl_cols = _get_table_columns(cur, 'stock_ledger')
        tb_cols = _get_table_columns(cur, 'turnboys')

        stock_by_loc = _compute_stock_by_location(cur, sl_cols)

        try:
            header_from_id, header_from_name = _resolve_location(
                cur, data.get('from_location_id'), data.get('from_location')
            )
            header_to_id, header_to_name = _resolve_location(
                cur, data.get('to_location_id'), data.get('to_location')
            )
        except ValueError as loc_err:
            return jsonify({'status': 'error', 'message': str(loc_err)}), 400

        for idx, ln in enumerate(raw_lines):
            errs = []
            if not isinstance(ln, dict):
                line_errors[str(idx)] = ['Invalid line item format']
                continue

            sku = _clean_str(ln.get('sku') or ln.get('item_sku'))
            item_row = None
            if not sku:
                errs.append('SKU is required')
            else:
                cur.execute(
                    "SELECT sku, name, unit, on_hand FROM items WHERE LOWER(sku) = LOWER(?)",
                    (sku,)
                )
                item_row = cur.fetchone()
                if item_row:
                    sku = item_row['sku']
                else:
                    errs.append(f"SKU '{sku}' was not found in inventory")

            raw_qty = ln.get('qty')
            clean_qty = 0
            if isinstance(raw_qty, bool) or raw_qty is None or _clean_str(raw_qty) == '':
                errs.append('Quantity must be a valid number')
            else:
                try:
                    qty = float(raw_qty)
                    if not math.isfinite(qty) or qty <= 0:
                        errs.append('Quantity must be greater than 0')
                    else:
                        clean_qty = _normalize_qty(qty)
                        if clean_qty <= 0:
                            errs.append('Quantity must be greater than 0')
                except (TypeError, ValueError):
                    errs.append('Quantity must be a valid number')

            # Resolve line-specific or header-default origin & destination
            ln_from_raw_id = ln.get('from_location_id')
            ln_from_raw = ln.get('from_location')
            ln_to_raw_id = ln.get('to_location_id')
            ln_to_raw = ln.get('to_location')

            from_id, from_name = header_from_id, header_from_name
            to_id, to_name = header_to_id, header_to_name

            if _clean_str(ln_from_raw_id) != '' or _clean_str(ln_from_raw) != '':
                try:
                    from_id, from_name = _resolve_location(cur, ln_from_raw_id, ln_from_raw)
                except ValueError as e:
                    errs.append(f"Origin: {e}")

            if _clean_str(ln_to_raw_id) != '' or _clean_str(ln_to_raw) != '':
                try:
                    to_id, to_name = _resolve_location(cur, ln_to_raw_id, ln_to_raw)
                except ValueError as e:
                    errs.append(f"Destination: {e}")

            if not from_id:
                errs.append('Origin location (From) is required')
            if not to_id:
                errs.append('Destination location (To) is required')
            if from_id and to_id and from_id == to_id:
                errs.append('Origin and destination locations must be different')

            expiry = _clean_str(ln.get('expiry')) or None
            if expiry:
                if not ISO_DATE_RE.match(expiry):
                    errs.append('Expiry date must use YYYY-MM-DD format')
                else:
                    try:
                        datetime.strptime(expiry, '%Y-%m-%d')
                    except ValueError:
                        errs.append('Expiry date is not a valid calendar date')

            if not errs and not ALLOW_NEGATIVE_TRANSFER and stock_by_loc:
                avail = float(stock_by_loc.get(sku, {}).get(str(from_id), 0))
                key = (sku, from_id)
                cumulative = requested_by_bin.get(key, 0.0) + float(clean_qty)
                if cumulative > avail:
                    errs.append(
                        f"Insufficient stock for {sku} in {from_name} (available: {_fmt_qty(avail)})"
                    )

            if errs:
                line_errors[str(idx)] = errs
                continue

            requested_by_bin[(sku, from_id)] = requested_by_bin.get((sku, from_id), 0.0) + float(clean_qty)
            unit = (
                _clean_str(ln.get('unit'))
                or (item_row['unit'] if item_row and item_row['unit'] else 'pcs')
            )
            item_name = (item_row['name'] if item_row and item_row['name'] else sku)
            batch_no = _clean_str(ln.get('batch_no') or ln.get('batch_id') or ln.get('batch')) or None
            line_notes = _clean_str(ln.get('line_notes') or ln.get('notes')) or None

            normalized_lines.append({
                'sku': sku,
                'item_sku': sku,
                'name': item_name,
                'qty': clean_qty,
                'unit': unit,
                'from_location_id': from_id,
                'from_location': from_name,
                'to_location_id': to_id,
                'to_location': to_name,
                'batch_no': batch_no,
                'batch_id': batch_no,
                'expiry': expiry,
                'line_notes': line_notes,
            })

        # Resolve optional transit crew (warehouse mode)
        if driver_id is not None:
            cur.execute("SELECT name, phone FROM drivers WHERE id = ?", (driver_id,))
            d = cur.fetchone()
            if d:
                driver_name = d['name']
                driver_phone = driver_phone or (d['phone'] or '')
            else:
                driver_id = None

        if turnboy_id is not None and tb_cols:
            tb_phone_col = "phone" if 'phone' in tb_cols else "'' AS phone"
            cur.execute(f"SELECT name, {tb_phone_col} FROM turnboys WHERE id = ?", (turnboy_id,))
            tb = cur.fetchone()
            if tb:
                turnboy_name = tb['name']
                turnboy_phone = turnboy_phone or (tb['phone'] or '')
            else:
                turnboy_id = None
        elif not tb_cols:
            turnboy_id = None

        if vehicle_id is not None:
            cur.execute("SELECT reg_no FROM vehicles WHERE id = ?", (vehicle_id,))
            v = cur.fetchone()
            if v:
                vehicle_reg = v['reg_no']
            else:
                vehicle_id = None
    except Exception:
        app.logger.exception("Failed to validate transfer payload")
        return jsonify({'status': 'error', 'message': 'Failed to validate transfer lines.'}), 500
    finally:
        read_conn.close()

    if line_errors:
        return jsonify({
            'status': 'error',
            'message': 'Please fix the highlighted transfer line errors.',
            'errors': line_errors,
        }), 400

    if not normalized_lines:
        return jsonify({'status': 'error', 'message': 'At least one valid transfer line is required.'}), 400

    # Infer header summary labels if lines had custom overrides
    unique_from = {(ln['from_location_id'], ln['from_location']) for ln in normalized_lines}
    unique_to = {(ln['to_location_id'], ln['to_location']) for ln in normalized_lines}
    summary_from_id, summary_from_name = (next(iter(unique_from)) if len(unique_from) == 1 else (header_from_id, 'Multiple bins'))
    summary_to_id, summary_to_name = (next(iter(unique_to)) if len(unique_to) == 1 else (header_to_id, 'Multiple bins'))

    # Step 2 & 3: Allocate transfer_no and persist atomically (retry up to 3x on rare number collision)
    transfer_id = None
    transfer_no = None
    for attempt in range(3):
        try:
            transfer_no = _generate_transfer_no()
        except sqlite3.OperationalError:
            app.logger.exception("Could not allocate transfer sequence")
            return jsonify({'status': 'error', 'message': 'Database was busy, please try again.'}), 503

        conn = get_conn()
        try:
            cur = conn.cursor()

            tr_data = {}
            for col_name, col_val in (
                ('transfer_no', transfer_no),
                ('order_ref', order_ref or transfer_no),
                ('transfer_mode', transfer_mode),
                ('reason', reason),
                ('from_location_id', summary_from_id),
                ('from_location', summary_from_name),
                ('to_location_id', summary_to_id),
                ('to_location', summary_to_name),
                ('vehicle_id', vehicle_id),
                ('vehicle_reg', vehicle_reg),
                ('driver_id', driver_id),
                ('driver_name', driver_name),
                ('driver_phone', driver_phone),
                ('turnboy_id', turnboy_id),
                ('turnboy_name', turnboy_name),
                ('turnboy_phone', turnboy_phone),
                ('remarks', remarks),
                ('created_by', username),
                ('confirmed', 1),
            ):
                if col_name in tr_cols:
                    tr_data[col_name] = col_val

            tr_cols_list = list(tr_data.keys())
            tr_vals_sql = ['?' for _ in tr_cols_list]
            for ts_col in ('confirmed_at', 'created_at', 'updated_at'):
                if ts_col in tr_cols:
                    tr_cols_list.append(ts_col)
                    tr_vals_sql.append("datetime('now')")

            cur.execute(
                f"INSERT INTO transfers ({', '.join(tr_cols_list)}) VALUES ({', '.join(tr_vals_sql)})",
                tuple(tr_data.values())
            )
            transfer_id = cur.lastrowid

            def _insert_ledger_row(ln, qty_signed, txn_type, loc_id, note_text):
                sl_data = {}
                if 'sku' in sl_cols:
                    sl_data['sku'] = ln['sku']
                if 'item_sku' in sl_cols:
                    sl_data['item_sku'] = ln['item_sku']
                if 'qty' in sl_cols:
                    sl_data['qty'] = qty_signed
                if 'txn_type' in sl_cols:
                    sl_data['txn_type'] = txn_type
                if 'movement_type' in sl_cols:
                    sl_data['movement_type'] = txn_type
                if 'location_id' in sl_cols and loc_id is not None:
                    sl_data['location_id'] = loc_id
                if 'from_location_id' in sl_cols:
                    sl_data['from_location_id'] = ln['from_location_id']
                if 'to_location_id' in sl_cols:
                    sl_data['to_location_id'] = ln['to_location_id']
                if 'reference' in sl_cols:
                    sl_data['reference'] = transfer_no
                if 'batch_no' in sl_cols:
                    sl_data['batch_no'] = ln['batch_no']
                if 'batch_id' in sl_cols:
                    sl_data['batch_id'] = ln['batch_id']
                if 'created_by' in sl_cols:
                    sl_data['created_by'] = username
                if 'notes' in sl_cols:
                    sl_data['notes'] = note_text

                sl_cols_list = list(sl_data.keys())
                sl_vals_sql = ['?' for _ in sl_cols_list]
                if 'when_ts' in sl_cols:
                    sl_cols_list.append('when_ts')
                    sl_vals_sql.append("datetime('now')")
                if 'created_at' in sl_cols:
                    sl_cols_list.append('created_at')
                    sl_vals_sql.append("datetime('now')")

                cur.execute(
                    f"INSERT INTO stock_ledger ({', '.join(sl_cols_list)}) VALUES ({', '.join(sl_vals_sql)})",
                    tuple(sl_data.values())
                )

            for ln in normalized_lines:
                tl_data = {'transfer_id': transfer_id}
                for col_name, col_val in (
                    ('sku', ln['sku']),
                    ('item_sku', ln['item_sku']),
                    ('qty', ln['qty']),
                    ('unit', ln['unit']),
                    ('from_location_id', ln['from_location_id']),
                    ('from_location', ln['from_location']),
                    ('to_location_id', ln['to_location_id']),
                    ('to_location', ln['to_location']),
                    ('batch_no', ln['batch_no']),
                    ('batch_id', ln['batch_id']),
                    ('expiry', ln['expiry']),
                    ('line_notes', ln['line_notes']),
                ):
                    if col_name in tl_cols:
                        tl_data[col_name] = col_val

                cur.execute(
                    f"INSERT INTO transfer_lines ({', '.join(tl_data.keys())}) VALUES ({', '.join('?' for _ in tl_data)})",
                    tuple(tl_data.values())
                )

                move_qty = abs(ln['qty'])
                if DOUBLE_ENTRY_LEDGER:
                    _insert_ledger_row(
                        ln, -move_qty, 'TRANSFER_OUT', ln['from_location_id'],
                        f"Transfer {transfer_no}: out to {ln['to_location']}"
                    )
                    _insert_ledger_row(
                        ln, move_qty, 'TRANSFER_IN', ln['to_location_id'],
                        f"Transfer {transfer_no}: in from {ln['from_location']}"
                    )
                else:
                    _insert_ledger_row(
                        ln, move_qty, 'TRANSFER', ln['to_location_id'],
                        f"Transfer {transfer_no}: {ln['from_location']} -> {ln['to_location']}"
                    )

            conn.commit()
            break
        except sqlite3.IntegrityError:
            conn.rollback()
            if attempt == 2:
                app.logger.exception("Transfer number collision persisted after retries")
                return jsonify({'status': 'error', 'message': 'Could not generate a unique transfer number. Please retry.'}), 409
        except sqlite3.OperationalError:
            conn.rollback()
            app.logger.exception("Database busy while saving transfer")
            return jsonify({'status': 'error', 'message': 'Database was busy, please try again.'}), 503
        except Exception:
            conn.rollback()
            app.logger.exception("Failed to process stock transfer")
            return jsonify({'status': 'error', 'message': 'Failed to process stock transfer.'}), 500
        finally:
            conn.close()

    # Step 4: Generate Transfer Note PDF AFTER commit & close
    pdf_path = None
    final_ref = order_ref or transfer_no
    try:
        pdf_path = generate_pdf_for_transfer(
            transfer_no, final_ref, transfer_mode, reason,
            summary_from_name, summary_to_name, remarks, normalized_lines,
            prepared_by=username, vehicle_reg=vehicle_reg,
            driver_name=driver_name, driver_phone=driver_phone,
            turnboy_name=turnboy_name, turnboy_phone=turnboy_phone
        )
        if pdf_path:
            conn2 = get_conn()
            try:
                conn2.execute("UPDATE transfers SET document_path = ? WHERE id = ?", (pdf_path, transfer_id))
                conn2.commit()
            finally:
                conn2.close()
    except Exception:
        app.logger.exception("PDF generation failed for transfer %s", transfer_id)

    return jsonify({
        'status': 'ok',
        'transfer_id': transfer_id,
        'transfer_no': transfer_no,
        'order_ref': final_ref,
        'from_location': summary_from_name,
        'to_location': summary_to_name,
        'pdf_generated': bool(pdf_path),
    }), 200


# -------------------------------------------------------------------
# GET /transfer/<id>/pdf — download stored Transfer Note PDF
# -------------------------------------------------------------------
@app.route('/transfer/<int:transfer_id>/pdf')
def download_transfer_pdf(transfer_id):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT document_path, transfer_no FROM transfers WHERE id = ?", (transfer_id,))
        row = cur.fetchone()
    finally:
        conn.close()

    if not row or not row['document_path']:
        abort(404)

    docs_root = os.path.realpath(_get_docs_dir())
    real_path = os.path.realpath(row['document_path'])
    try:
        in_docs_dir = os.path.commonpath([docs_root, real_path]) == docs_root
    except ValueError:
        in_docs_dir = False

    if not in_docs_dir or not real_path.lower().endswith('.pdf') or not os.path.isfile(real_path):
        abort(404)

    safe_name = SAFE_FILENAME_RE.sub('_', str(row['transfer_no'] or transfer_id))
    return send_file(
        real_path,
        mimetype='application/pdf',
        as_attachment=False,
        download_name=f"{safe_name}.pdf"
    )


# -------------------------------------------------------------------
# GET /transfer/<transfer_no> — printable HTML Transfer Note
# -------------------------------------------------------------------
@app.route('/transfer/<string:transfer_no>')
def print_transfer_note(transfer_no):
    transfer_no = _clean_str(transfer_no)
    if not transfer_no:
        abort(404)

    tx = None
    lines = []
    db_failed = False

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM transfers WHERE LOWER(transfer_no) = LOWER(?)", (transfer_no,))
        tx_row = cur.fetchone()
        if tx_row:
            tx = dict(tx_row)

            cur.execute("""
                SELECT tl.sku,
                       COALESCE(NULLIF(i.name, ''), tl.sku) AS name,
                       tl.qty,
                       COALESCE(NULLIF(tl.unit, ''), i.unit, 'pcs') AS unit,
                       COALESCE(NULLIF(lf.name, ''), tl.from_location, '') AS from_location,
                       COALESCE(NULLIF(lt.name, ''), tl.to_location, '') AS to_location,
                       COALESCE(NULLIF(tl.batch_no, ''), tl.batch_id, '') AS batch_id,
                       COALESCE(tl.expiry, '') AS expiry
                FROM transfer_lines tl
                LEFT JOIN items i ON i.sku = tl.sku
                LEFT JOIN locations lf ON lf.id = tl.from_location_id
                LEFT JOIN locations lt ON lt.id = tl.to_location_id
                WHERE tl.transfer_id = ?
            """, (tx['id'],))

            for r in cur.fetchall():
                d = dict(r)
                try:
                    d['qty'] = _normalize_qty(d['qty'] or 0)
                except (TypeError, ValueError):
                    pass
                lines.append(d)
    except Exception:
        db_failed = True
        app.logger.exception("Failed to load transfer note %s for printing", transfer_no)
    finally:
        conn.close()

    if db_failed:
        abort(500)
    if not tx:
        abort(404)

    return render_template('transfer_note.html', tx=tx, lines=lines)

# -------------------------------------------------------------------
# Debug / seed (debug mode only)
# -------------------------------------------------------------------
@app.route('/debug_db')
def debug_db():
    if not app.debug:
        abort(403)
    conn = get_conn()
    out = {'db_path': DB_PATH}
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) AS cnt FROM items")
        out['items_count'] = cur.fetchone()['cnt']
        cur.execute("SELECT sku, name, unit, category, on_hand, reorder_level FROM items ORDER BY sku LIMIT 20")
        out['sample_items'] = [dict(r) for r in cur.fetchall()]
    except Exception as e:
        out['error'] = str(e)
    finally:
        conn.close()
    return app.response_class(response=json.dumps(out, default=str, indent=2), mimetype='application/json')


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.getenv('PORT', 5000)), debug=True)






# @app.route('/api/receive', methods=['POST'])
# def api_receive():
#     """
#     Confirms a GRN in one shot:
#       1. auto-generates grn_no / order_ref if not already set on the receipt
#       2. saves the received lines
#       3. updates item on_hand + writes stock_ledger entries
#       4. generates the GRN PDF
#       5. emails the PDF to the supplier (async, only if condition == 'good')
#     """
#     data = request.get_json(silent=True) or {}

#     supplier = (data.get('supplier') or '').strip()
#     supplier_email = (data.get('supplier_email') or '').strip()
#     po_ref = (data.get('po_ref') or '').strip()
#     condition = (data.get('condition') or 'good').strip().lower()
#     condition_notes = (data.get('condition_notes') or '').strip()
#     confirmed_by = (data.get('confirmed_by') or session.get('username') or 'web').strip()
#     lines = data.get('lines') or []

#     if not supplier:
#         return jsonify({'status': 'error', 'message': 'Supplier is required'}), 400
#     if not supplier_email:
#         return jsonify({'status': 'error', 'message': 'Supplier email is required'}), 400
#     if not lines or not any(l.get('sku') and float(l.get('qty', 0) or 0) > 0 for l in lines):
#         return jsonify({'status': 'error', 'message': 'At least one valid line is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()

#         # find or create the receipt header
#         receipt_id = data.get('receipt_id') or None
#         if receipt_id:
#             cur.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
#             hdr = cur.fetchone()
#             if not hdr:
#                 receipt_id = None
#         if not receipt_id:
#             receipt_no = f"RCPT-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
#             cur.execute("INSERT INTO receipts (receipt_no, created_at) VALUES (?, datetime('now'))", (receipt_no,))
#             receipt_id = cur.lastrowid
#             cur.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
#             hdr = cur.fetchone()

#         grn_no = hdr['grn_no'] or generate_grn_no()
#         order_ref = hdr['order_ref'] or po_ref or generate_order_ref()

#         # insert lines + update stock
#         clean_lines = []
#         for ln in lines:
#             sku = (ln.get('sku') or '').strip()
#             try:
#                 qty = float(ln.get('qty') or 0)
#             except (TypeError, ValueError):
#                 qty = 0
#             if not sku or qty <= 0:
#                 continue

#             unit = (ln.get('unit') or '').strip() or None
#             location = (ln.get('location') or '').strip() or None
#             batch_id = (ln.get('batch') or ln.get('batch_id') or '').strip() or None
#             expiry = (ln.get('expiry') or '').strip() or None

#             cur.execute("""
#                 INSERT INTO receipt_lines (receipt_id, sku, qty, unit, location, batch_id, expiry)
#                 VALUES (?, ?, ?, ?, ?, ?, ?)
#             """, (receipt_id, sku, qty, unit, location, batch_id, expiry))

#             cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) + ?, updated_at = datetime('now') WHERE sku = ?", (qty, sku))
#             if cur.rowcount == 0:
#                 cur.execute("""
#                     INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
#                     VALUES (?, ?, ?, '', ?, NULL, datetime('now'), datetime('now'))
#                 """, (sku, sku, unit or 'pcs', qty))

#             cur.execute("""
#                 INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, reference, batch_no, created_by, when_ts, notes)
#                 VALUES (?, ?, ?, 'RECEIVE', ?, ?, ?, datetime('now'), ?)
#             """, (sku, sku, qty, grn_no, batch_id, confirmed_by, f"GRN {grn_no}"))

#             clean_lines.append({'sku': sku, 'qty': qty, 'unit': unit, 'location': location, 'batch_id': batch_id})

#         # finalize header
#         cur.execute("""
#             UPDATE receipts
#             SET grn_no = ?, order_ref = ?, supplier = ?, supplier_email = ?, po_no = ?,
#                 condition_status = ?, condition_notes = ?, received_by = ?,
#                 confirmed = 1, confirmed_at = datetime('now')
#             WHERE id = ?
#         """, (grn_no, order_ref, supplier, supplier_email, po_ref,
#               condition, condition_notes, confirmed_by, receipt_id))
#         conn.commit()

#         # generate the PDF
#         pdf_path = None
#         try:
#             pdf_path = generate_pdf_for_receipt(
#                 grn_no, order_ref, supplier, supplier_email, condition, condition_notes, clean_lines
#             )
#             cur.execute("UPDATE receipts SET document_path = ? WHERE id = ?", (pdf_path, receipt_id))
#             conn.commit()
#         except Exception:
#             app.logger.exception("PDF generation failed for receipt %s", receipt_id)

#         # email the supplier — only when goods were confirmed in good condition
#         emailed = False
#         if pdf_path and condition == 'good':
#             send_receipt_email(supplier_email, grn_no, order_ref, pdf_path, receipt_id)
#             emailed = True

#         return jsonify({
#             'status': 'ok',
#             'receipt_id': receipt_id,
#             'grn_no': grn_no,
#             'order_ref': order_ref,
#             'pdf_generated': bool(pdf_path),
#             'email_queued': emailed,
#         }), 200

#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to process GRN")
#         return jsonify({'status': 'error', 'message': 'Failed to process GRN'}), 500
#     finally:
#         conn.close()



# @app.route('/api/receive/confirm', methods=['POST'])
# def api_receive_confirm():
#     app.logger.debug("Incoming /api/receive/confirm headers: %s", dict(request.headers))
#     app.logger.debug("Incoming /api/receive/confirm raw body: %s", request.get_data(as_text=True))

#     data = request.get_json(silent=True) or {}
#     receipt_id = data.get('receipt_id')
#     confirmed_by = data.get('confirmed_by') or session.get('username') or 'web'

#     if not receipt_id:
#         return jsonify({'status': 'error', 'message': 'receipt_id is required'}), 400

#     conn = None
#     cur = None
#     try:
#         conn = get_conn()
#         cur = conn.cursor()

#         cur.execute("SELECT id, receipt_no, grn_no, order_ref, supplier_email, confirmed FROM receipts WHERE id = ?", (receipt_id,))
#         hdr = cur.fetchone()
#         if not hdr:
#             return jsonify({'status': 'error', 'message': 'Receipt not found'}), 404

#         def row_val(row, key, default=None):
#             try:
#                 v = row[key]
#                 return v if v is not None else default
#             except Exception:
#                 return default

#         if row_val(hdr, 'confirmed', 0):
#             return jsonify({'status': 'error', 'message': 'Receipt already confirmed'}), 400

#         grn_no = row_val(hdr, 'grn_no')
#         if not grn_no:
#             grn_no = f"GRN-{datetime.utcnow().strftime('%Y%m%d')}-{int(datetime.utcnow().timestamp())}"
#             cur.execute("UPDATE receipts SET grn_no = ? WHERE id = ?", (grn_no, receipt_id))

#         order_ref = row_val(hdr, 'order_ref')
#         if not order_ref:
#             order_ref = f"ORD-{int(datetime.utcnow().timestamp())}"
#             cur.execute("UPDATE receipts SET order_ref = ? WHERE id = ?", (order_ref, receipt_id))

#         try:
#             cur.execute("SELECT sku, qty, unit, location, batch_id, expiry FROM receipt_lines WHERE receipt_id = ?", (receipt_id,))
#             rows = cur.fetchall() or []
#             if rows:
#                 pdf_lines = []
#                 for r in rows:
#                     pdf_lines.append({
#                         'sku': r['sku'],
#                         'qty': r['qty'],
#                         'unit': r['unit'] if 'unit' in r.keys() else None,
#                         'location': r['location'] if 'location' in r.keys() else None,
#                         'batch_id': r['batch_id'] if 'batch_id' in r.keys() else None,
#                         'expiry': r['expiry'] if 'expiry' in r.keys() else None
#                     })
#             else:
#                 pdf_lines = data.get('lines') or []
#         except Exception:
#             pdf_lines = data.get('lines') or []

#         cur.execute("UPDATE receipts SET confirmed = 1, confirmed_at = datetime('now'), received_by = ? WHERE id = ?",
#                     (confirmed_by, receipt_id))
#         conn.commit()

#         try:
#             supplier_email = row_val(hdr, 'supplier_email') or data.get('supplier_email') or None
#             pdf_path = generate_pdf_for_receipt(grn_no, order_ref, supplier_email, pdf_lines)
#             app.logger.info("PDF generated at: %s", pdf_path)
#             try:
#                 cur.execute("UPDATE receipts SET document_path = ? WHERE id = ?", (pdf_path, receipt_id))
#                 conn.commit()
#             except Exception:
#                 app.logger.exception("Failed to update receipts.document_path for %s", receipt_id)
#         except Exception:
#             app.logger.exception("PDF generation failed for receipt %s", receipt_id)
#             pdf_path = None

#         return jsonify({'status': 'ok', 'receipt_id': receipt_id, 'grn_no': grn_no, 'order_ref': order_ref, 'document_path': pdf_path}), 200

#     except Exception:
#         if conn:
#             try:
#                 conn.rollback()
#             except Exception:
#                 pass
#         app.logger.exception("Failed to confirm receipt %s", receipt_id)
#         return jsonify({'status': 'error', 'message': 'Failed to confirm receipt'}), 500
#     finally:
#         try:
#             if cur: cur.close()
#         except Exception:
#             pass
#         try:
#             if conn: conn.close()
#         except Exception:
#             pass






# def generate_pdf_for_receipt(grn_no, order_ref, supplier, supplier_email, condition, condition_notes, lines):
#     filename = f"{grn_no}.pdf"
#     out_path = os.path.join(OUT_DIR, filename)

#     c = canvas.Canvas(out_path, pagesize=A4)
#     c.setTitle(f"GRN {grn_no}")
#     c.setFont("Helvetica-Bold", 14)
#     c.drawString(40, 800, f"Goods Received Note {grn_no}")
#     c.setFont("Helvetica", 10)
#     c.drawString(40, 785, f"Order Ref: {order_ref or ''}")
#     c.drawString(300, 785, f"Date: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
#     c.drawString(40, 770, f"Supplier: {supplier_email or ''}")
#     c.drawString(40, 755, f"Condition: {condition} {('- ' + condition_notes) if condition_notes else ''}")

#     y = 730
#     c.setFont("Helvetica-Bold", 10)
#     c.drawString(40, y, "SKU")
#     c.drawString(180, y, "Qty")
#     c.drawString(230, y, "Unit")
#     c.drawString(290, y, "Batch")
#     c.drawString(380, y, "Location")
#     c.setFont("Helvetica", 10)
#     y -= 16

#     for ln in lines:
#         c.drawString(40, y, str(ln.get('sku', '')))
#         c.drawString(180, y, str(ln.get('qty', '')))
#         c.drawString(230, y, str(ln.get('unit', '')))
#         c.drawString(290, y, str(ln.get('batch_no', '')))
#         c.drawString(380, y, str(ln.get('location', '')))
#         y -= 14
#         if y < 60:
#             c.showPage()
#             y = 800
#     c.showPage()
#     c.save()
#     return out_path



# @app.route('/api/receive/confirm', methods=['POST'])
# def api_receive_confirm():
#     app.logger.debug("Incoming /api/receive/confirm headers: %s", dict(request.headers))
#     app.logger.debug("Incoming /api/receive/confirm raw body: %s", request.get_data(as_text=True))

#     data = request.get_json(silent=True) or {}
#     # normalize receipt_id and confirmed_by
#     receipt_id = (data.get('receipt_id') or '').strip()
#     confirmed_by = data.get('confirmed_by') or session.get('username') or 'web'

#     conn = None
#     cur = None
#     try:
#         conn = get_conn()
#         cur = conn.cursor()

#         # If no receipt_id provided, create one safely and get its header row
#         if not receipt_id:
#             try:
#                 receipt_id, hdr = create_receipt_row(cur, conn)
#             except Exception as e:
#                 app.logger.exception("Failed to create receipt id: %s", e)
#                 return jsonify({'status': 'error', 'message': 'Failed to create receipt id'}), 500
#         else:
#             # ensure receipt_id is an integer when passed as string
#             try:
#                 receipt_id = int(receipt_id)
#             except Exception:
#                 # if it's not an integer, try to look up by receipt_no
#                 cur.execute("SELECT id FROM receipts WHERE receipt_no = ? LIMIT 1", (receipt_id,))
#                 r = cur.fetchone()
#                 if r:
#                     receipt_id = r['id']
#                 else:
#                     return jsonify({'status': 'error', 'message': 'Invalid receipt_id'}), 400

#         # load header
#         cur.execute("SELECT id, receipt_no, grn_no, order_ref, supplier_email, confirmed FROM receipts WHERE id = ?", (receipt_id,))
#         hdr = cur.fetchone()
#         if not hdr:
#             return jsonify({'status': 'error', 'message': 'Receipt not found'}), 404

#         def row_val(row, key, default=None):
#             try:
#                 v = row[key]
#                 return v if v is not None else default
#             except Exception:
#                 try:
#                     return row.get(key, default)
#                 except Exception:
#                     return default

#         if row_val(hdr, 'confirmed', 0):
#             return jsonify({'status': 'error', 'message': 'Receipt already confirmed'}), 400

#         # timezone-aware grn/order generation
#         grn_no = row_val(hdr, 'grn_no')
#         if not grn_no:
#             grn_no = f"GRN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{int(datetime.now(timezone.utc).timestamp())}"
#             cur.execute("UPDATE receipts SET grn_no = ? WHERE id = ?", (grn_no, receipt_id))

#         order_ref = row_val(hdr, 'order_ref')
#         if not order_ref:
#             order_ref = f"ORD-{int(datetime.now(timezone.utc).timestamp())}"
#             cur.execute("UPDATE receipts SET order_ref = ? WHERE id = ?", (order_ref, receipt_id))

#         # load lines using actual schema; fallback to request lines
#         try:
#             cur.execute("SELECT * FROM receipt_lines WHERE receipt_id = ?", (receipt_id,))
#             rows = cur.fetchall() or []
#             if rows:
#                 pdf_lines = []
#                 for r in rows:
#                     rd = dict(r)
#                     pdf_lines.append({
#                         'sku': rd.get('item_sku') or rd.get('sku') or '',
#                         'qty': rd.get('qty') or 0,
#                         'unit': rd.get('unit') or '',
#                         'batch_no': rd.get('batch_no') or rd.get('batch') or '',
#                         'line_notes': rd.get('line_notes') or '',
#                         'location_id': rd.get('location_id') or rd.get('location') or None
#                     })
#             else:
#                 pdf_lines = data.get('lines') or []
#         except Exception:
#             pdf_lines = data.get('lines') or []

#         # resolve location names
#         def resolve_location_name(cur, loc_id):
#             if not loc_id:
#                 return ''
#             try:
#                 cur.execute("SELECT name, code FROM locations WHERE id = ? LIMIT 1", (loc_id,))
#                 r = cur.fetchone()
#                 if r:
#                     try:
#                         return r['name'] or r['code'] or str(loc_id)
#                     except Exception:
#                         return r[0] or r[1] or str(loc_id)
#             except Exception:
#                 pass
#             return str(loc_id)

#         for ln in pdf_lines:
#             loc_id = ln.pop('location_id', None)
#             ln['location'] = resolve_location_name(cur, loc_id)

#         # generate PDF (use defaults for condition fields)
#         supplier_email = row_val(hdr, 'supplier_email') or data.get('supplier_email') or None
#         condition = data.get('condition', 'Good')
#         condition_notes = data.get('condition_notes', '')

#         # call helper (ensure signature matches your implementation)
#         pdf_path = generate_pdf_for_receipt(grn_no, order_ref, supplier_email, condition, condition_notes, pdf_lines)
#         app.logger.info("PDF generated at: %s", pdf_path)

#         # mark confirmed and save document path
#         cur.execute(
#             "UPDATE receipts SET confirmed = 1, confirmed_at = datetime('now'), received_by = ?, document_path = ? WHERE id = ?",
#             (confirmed_by, pdf_path, receipt_id)
#         )
#         conn.commit()

#         return jsonify({
#             'status': 'ok',
#             'receipt_id': receipt_id,
#             'grn_no': grn_no,
#             'order_ref': order_ref,
#             'document_path': pdf_path
#         }), 200

#     except Exception:
#         if conn:
#             try:
#                 conn.rollback()
#             except Exception:
#                 pass
#         app.logger.exception("Failed to confirm receipt %s", receipt_id)
#         return jsonify({'status': 'error', 'message': 'Failed to confirm receipt'}), 500
#     finally:
#         try:
#             if cur: cur.close()
#         except Exception:
#             pass
#         try:
#             if conn: conn.close()
#         except Exception:
#             pass


# --- The confirmed endpoint (paste this where your other routes live) ---
# @app.route('/api/receive/confirm', methods=['POST'])
# def api_receive_confirm():
#     app.logger.debug("Incoming /api/receive/confirm headers: %s", dict(request.headers))
#     app.logger.debug("Incoming /api/receive/confirm raw body: %s", request.get_data(as_text=True))

#     data = request.get_json(silent=True) or {}
#     receipt_id = data.get('receipt_id')
#     confirmed_by = data.get('confirmed_by') or session.get('username') or 'web'

#     if not receipt_id:
#         return jsonify({'status': 'error', 'message': 'receipt_id is required'}), 400

#     conn = None
#     cur = None
#     try:
#         conn = get_conn()
#         cur = conn.cursor()

#         cur.execute("SELECT id, receipt_no, grn_no, order_ref, supplier_email, confirmed FROM receipts WHERE id = ?", (receipt_id,))
#         hdr = cur.fetchone()
#         if not hdr:
#             return jsonify({'status': 'error', 'message': 'Receipt not found'}), 404

#         def row_val(row, key, default=None):
#             try:
#                 v = row[key]
#                 return v if v is not None else default
#             except Exception:
#                 try:
#                     return row.get(key, default)
#                 except Exception:
#                     return default

#         if row_val(hdr, 'confirmed', 0):
#             return jsonify({'status': 'error', 'message': 'Receipt already confirmed'}), 400

#         # timezone-aware grn/order generation
#         grn_no = row_val(hdr, 'grn_no')
#         if not grn_no:
#             grn_no = f"GRN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{int(datetime.now(timezone.utc).timestamp())}"
#             cur.execute("UPDATE receipts SET grn_no = ? WHERE id = ?", (grn_no, receipt_id))

#         order_ref = row_val(hdr, 'order_ref')
#         if not order_ref:
#             order_ref = f"ORD-{int(datetime.now(timezone.utc).timestamp())}"
#             cur.execute("UPDATE receipts SET order_ref = ? WHERE id = ?", (order_ref, receipt_id))

#         # load lines using actual schema; fallback to request lines
#         try:
#             cur.execute("SELECT * FROM receipt_lines WHERE receipt_id = ?", (receipt_id,))
#             rows = cur.fetchall() or []
#             if rows:
#                 pdf_lines = []
#                 for r in rows:
#                     rd = dict(r)
#                     pdf_lines.append({
#                         'sku': rd.get('item_sku') or rd.get('sku') or '',
#                         'qty': rd.get('qty') or 0,
#                         'unit': rd.get('unit') or '',
#                         'batch_no': rd.get('batch_no') or rd.get('batch') or '',
#                         'line_notes': rd.get('line_notes') or '',
#                         'location_id': rd.get('location_id') or rd.get('location') or None
#                     })
#             else:
#                 pdf_lines = data.get('lines') or []
#         except Exception:
#             pdf_lines = data.get('lines') or []

#         # resolve location names
#         def resolve_location_name(cur, loc_id):
#             if not loc_id:
#                 return ''
#             try:
#                 cur.execute("SELECT name, code FROM locations WHERE id = ? LIMIT 1", (loc_id,))
#                 r = cur.fetchone()
#                 if r:
#                     try:
#                         return r['name'] or r['code'] or str(loc_id)
#                     except Exception:
#                         return r[0] or r[1] or str(loc_id)
#             except Exception:
#                 pass
#             return str(loc_id)

#         for ln in pdf_lines:
#             loc_id = ln.pop('location_id', None)
#             ln['location'] = resolve_location_name(cur, loc_id)

#         # generate PDF (use defaults for condition fields)
#         supplier_email = row_val(hdr, 'supplier_email') or data.get('supplier_email') or None
#         condition = data.get('condition', 'Good')
#         condition_notes = data.get('condition_notes', '')

#         # call helper (this implementation matches the signature above)
#         pdf_path = generate_pdf_for_receipt(grn_no, order_ref, supplier_email, condition, condition_notes, pdf_lines)
#         app.logger.info("PDF generated at: %s", pdf_path)

#         # mark confirmed and save document path
#         cur.execute(
#             "UPDATE receipts SET confirmed = 1, confirmed_at = datetime('now'), received_by = ?, document_path = ? WHERE id = ?",
#             (confirmed_by, pdf_path, receipt_id)
#         )
#         conn.commit()

#         return jsonify({
#             'status': 'ok',
#             'receipt_id': receipt_id,
#             'grn_no': grn_no,
#             'order_ref': order_ref,
#             'document_path': pdf_path
#         }), 200

#     except Exception:
#         if conn:
#             try:
#                 conn.rollback()
#             except Exception:
#                 pass
#         app.logger.exception("Failed to confirm receipt %s", receipt_id)
#         return jsonify({'status': 'error', 'message': 'Failed to confirm receipt'}), 500
#     finally:
#         try:
#             if cur: cur.close()
#         except Exception:
#             pass
#         try:
#             if conn: conn.close()
#         except Exception:
#             pass







#!/usr/bin/env python3
# regen_pdf_for_receipt.py
# import sqlite3
# import os
# import sys
# from datetime import datetime
# from reportlab.lib.pagesizes import A4
# from reportlab.pdfgen import canvas

# DB = 'busia_wms.sqlite3'
# OUT_DIR = os.path.join(os.path.dirname(__file__), 'generated_docs')
# os.makedirs(OUT_DIR, exist_ok=True)

# def pdf_from_rows(path, grn_no, order_ref, supplier_email, lines, receipt_meta):
#     c = canvas.Canvas(path, pagesize=A4)
#     c.setTitle(f"GRN {grn_no}")
#     c.setFont("Helvetica-Bold", 14)
#     c.drawString(40, 800, f"Goods Received Note {grn_no}")
#     c.setFont("Helvetica", 10)
#     c.drawString(40, 785, f"Order Ref: {order_ref or ''}")
#     c.drawString(300, 785, f"Date: {receipt_meta.get('created_at','')}")
#     c.drawString(40, 770, f"Supplier Email: {supplier_email or ''}")
#     y = 740
#     c.setFont("Helvetica-Bold", 10)
#     c.drawString(40, y, "SKU")
#     c.drawString(180, y, "Qty")
#     c.drawString(230, y, "Unit")
#     c.drawString(290, y, "Batch")
#     c.drawString(380, y, "Location")
#     c.setFont("Helvetica", 10)
#     y -= 16
#     for ln in lines:
#         c.drawString(40, y, str(ln.get('sku','')))
#         c.drawString(180, y, str(ln.get('qty','')))
#         c.drawString(230, y, str(ln.get('unit','')))
#         c.drawString(290, y, str(ln.get('batch_no','')))
#         c.drawString(380, y, str(ln.get('location','')))
#         y -= 14
#         if y < 60:
#             c.showPage()
#             y = 800
#     c.showPage()
#     c.save()

# def resolve_location(cur, location_id):
#     if not location_id:
#         return ''
#     try:
#         cur.execute("SELECT name, code FROM locations WHERE id = ? LIMIT 1", (location_id,))
#         r = cur.fetchone()
#         if r:
#             return r['name'] or r['code'] or str(location_id)
#     except Exception:
#         pass
#     return str(location_id)

# def main(receipt_id):
#     conn = sqlite3.connect(DB)
#     conn.row_factory = sqlite3.Row
#     cur = conn.cursor()

#     # load receipt header
#     cur.execute("SELECT id, receipt_no, grn_no, order_ref, supplier_email, created_at FROM receipts WHERE id = ?", (receipt_id,))
#     hdr = cur.fetchone()
#     if not hdr:
#         print("Receipt not found:", receipt_id)
#         conn.close()
#         sys.exit(1)

#     receipt_no = hdr['receipt_no'] or f"RCPT-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
#     grn_no = hdr['grn_no'] or f"GRN-{datetime.utcnow().strftime('%Y%m%d')}-{int(datetime.utcnow().timestamp())}"
#     order_ref = hdr['order_ref']
#     supplier_email = hdr['supplier_email']
#     receipt_meta = {'created_at': hdr['created_at']}

#     # fetch lines using actual schema
#     cur.execute("SELECT * FROM receipt_lines WHERE receipt_id = ?", (receipt_id,))
#     rows = cur.fetchall()
#     lines = []
#     for r in rows:
#         rowd = dict(r)
#         ln = {
#             'sku': rowd.get('item_sku') or rowd.get('sku') or '',
#             'qty': rowd.get('qty') or 0,
#             'unit': rowd.get('unit') or '',
#             'batch_no': rowd.get('batch_no') or rowd.get('batch') or '',
#             'line_notes': rowd.get('line_notes') or '',
#             'created_at': rowd.get('created_at') or ''
#         }
#         # resolve location_id -> name if present
#         loc_id = rowd.get('location_id') or rowd.get('location') or None
#         ln['location'] = resolve_location(cur, loc_id)
#         lines.append(ln)

#     # generate PDF
#     filename = f"{grn_no}.pdf"
#     out_path = os.path.join(OUT_DIR, filename)
#     pdf_from_rows(out_path, grn_no, order_ref, supplier_email, lines, receipt_meta)
#     print("PDF written to:", out_path)

#     # update receipts.document_path
#     try:
#         cur.execute("UPDATE receipts SET document_path = ? WHERE id = ?", (out_path, receipt_id))
#         conn.commit()
#         print("Updated receipts.document_path for id", receipt_id)
#     except Exception as e:
#         print("Failed to update receipts.document_path:", e)

#     cur.close()
#     conn.close()




# import uuid
# import sqlite3
# import time

# def create_receipt_row(cur, conn):
#     """
#     Insert a new receipts row with a collision-proof receipt_no.
#     Returns (receipt_id, row) on success or raises RuntimeError after retries.
#     """
#     attempts = 0
#     max_attempts = 5
#     while attempts < max_attempts:
#         attempts += 1
#         receipt_no = f"RCPT-{uuid.uuid4().hex}"
#         try:
#             cur.execute(
#                 "INSERT INTO receipts (receipt_no, created_at) VALUES (?, datetime('now'))",
#                 (receipt_no,)
#             )
#             conn.commit()
#             receipt_id = cur.lastrowid
#             cur.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
#             return receipt_id, cur.fetchone()
#         except sqlite3.IntegrityError as e:
#             conn.rollback()
#             app.logger.warning("Receipt insert collision (attempt %s): %s", attempts, e)
#             time.sleep(0.02)
#             continue
#     raise RuntimeError("Failed to create unique receipt after multiple attempts")



# import os
# import io
# import csv
# import json
# import logging
# import smtplib
# import threading
# from datetime import datetime
# from email.message import EmailMessage

# from flask import (
#     Flask, render_template, request, jsonify, redirect, url_for,
#     flash, session, make_response, current_app, abort
# )
# from dotenv import load_dotenv
# from flask_wtf import CSRFProtect
# from flask_wtf.csrf import CSRFError, generate_csrf
# from flask_session import Session

# from reportlab.lib.pagesizes import A4
# from reportlab.pdfgen import canvas

# import sqlite3

# # -------------------------------------------------------------------
# # App setup
# # -------------------------------------------------------------------
# load_dotenv()

# app = Flask(__name__, template_folder='templates', static_folder='static')
# app.logger.setLevel(logging.DEBUG)

# app.secret_key = os.getenv('FLASK_SECRET', 'devsecret')
# app.config.update({
#     'SESSION_TYPE': 'filesystem',
#     'SESSION_COOKIE_HTTPONLY': True,
#     'SESSION_COOKIE_SAMESITE': 'Lax',
#     'SESSION_COOKIE_SECURE': False,
# })

# Session(app)
# csrf = CSRFProtect(app)

# app.jinja_env.globals['generate_csrf'] = generate_csrf


# @app.context_processor
# def expose_helpers():
#     def endpoint_exists(name):
#         return name in current_app.view_functions
#     return {'endpoint_exists': endpoint_exists}


# @app.errorhandler(CSRFError)
# def handle_csrf(e):
#     app.logger.warning(
#         "CSRFError: %s; headers=%s; body=%s",
#         e.description, dict(request.headers), request.get_data(as_text=True)
#     )
#     return jsonify({'status': 'error', 'message': 'CSRF token missing or invalid'}), 400


# # -------------------------------------------------------------------
# # Config
# # -------------------------------------------------------------------
# DB_PATH = os.getenv('SQLITE_PATH', os.path.join(os.getcwd(), 'busia_wms.sqlite3'))
# LOW_STOCK_THRESHOLD = int(os.getenv('LOW_STOCK_THRESHOLD', 10))

# DEFAULT_UNITS = ['pcs', 'bag', 'bottle', 'pack', 'jerrycan']
# DEFAULT_CATEGORIES = ['Food', 'NFI', 'Health', 'Beverages', 'General']

# MAIL_HOST = os.getenv('BUSIA_SMTP_HOST') or os.getenv('MAIL_HOST')
# MAIL_PORT = int(os.getenv('BUSIA_SMTP_PORT', os.getenv('MAIL_PORT', 587)))
# MAIL_USER = os.getenv('BUSIA_SMTP_USER') or os.getenv('MAIL_USER')
# MAIL_PASS = os.getenv('BUSIA_SMTP_PASS') or os.getenv('MAIL_PASS')
# MAIL_FROM = os.getenv('BUSIA_EMAIL_FROM') or os.getenv('MAIL_FROM') or MAIL_USER or 'no-reply@example.com'
# MAIL_FROM_NAME = os.getenv('BUSIA_EMAIL_FROM_NAME', 'Busia WMS')
# MAIL_USE_TLS = os.getenv('BUSIA_SMTP_TLS', '1') not in ('0', 'false', 'False')

# BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# UPLOAD_DIR = os.path.join(BASE_DIR, 'generated_docs')
# os.makedirs(UPLOAD_DIR, exist_ok=True)


# # -------------------------------------------------------------------
# # DB helpers
# # -------------------------------------------------------------------
# def get_conn():
#     conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES)
#     conn.row_factory = sqlite3.Row
#     conn.execute("PRAGMA foreign_keys = ON;")
#     return conn


# def init_db():
#     ddl = """
#     PRAGMA foreign_keys = ON;

#     CREATE TABLE IF NOT EXISTS sequences (
#       name TEXT PRIMARY KEY,
#       last INTEGER NOT NULL DEFAULT 0
#     );

#     CREATE TABLE IF NOT EXISTS items (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       sku TEXT NOT NULL UNIQUE,
#       name TEXT NOT NULL,
#       unit TEXT DEFAULT 'pcs',
#       category TEXT,
#       on_hand INTEGER DEFAULT 0,
#       reorder_level INTEGER DEFAULT 0,
#       price REAL DEFAULT NULL,
#       carton_price REAL DEFAULT NULL,
#       description TEXT,
#       created_at DATETIME DEFAULT (datetime('now')),
#       updated_at DATETIME DEFAULT (datetime('now'))
#     );

#     CREATE TABLE IF NOT EXISTS locations (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       code TEXT UNIQUE,
#       name TEXT NOT NULL,
#       type TEXT,
#       capacity INTEGER DEFAULT NULL,
#       description TEXT,
#       notes TEXT,
#       created_at DATETIME DEFAULT (datetime('now')),
#       updated_at DATETIME DEFAULT (datetime('now'))
#     );

#     CREATE TABLE IF NOT EXISTS suppliers (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       code TEXT UNIQUE,
#       name TEXT NOT NULL,
#       contact_name TEXT,
#       phone TEXT,
#       email TEXT,
#       address TEXT,
#       notes TEXT,
#       created_at DATETIME DEFAULT (datetime('now'))
#     );

#     CREATE TABLE IF NOT EXISTS users (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       username TEXT NOT NULL UNIQUE,
#       full_name TEXT,
#       email TEXT,
#       password_hash TEXT,
#       role TEXT DEFAULT 'user',
#       is_active INTEGER DEFAULT 1,
#       created_at DATETIME DEFAULT (datetime('now'))
#     );

#     -- Goods Receipt Note header. grn_no / order_ref are generated on confirm,
#     -- not on page load, so re-opening the page doesn't burn sequence numbers.
#     CREATE TABLE IF NOT EXISTS receipts (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       receipt_no TEXT NOT NULL UNIQUE,
#       grn_no TEXT DEFAULT NULL,
#       order_ref TEXT DEFAULT NULL,
#       supplier TEXT DEFAULT NULL,
#       supplier_email TEXT DEFAULT NULL,
#       po_no TEXT DEFAULT NULL,
#       condition_status TEXT DEFAULT NULL,
#       condition_notes TEXT DEFAULT NULL,
#       received_by TEXT DEFAULT NULL,
#       confirmed INTEGER DEFAULT 0,
#       confirmed_at DATETIME DEFAULT NULL,
#       document_path TEXT DEFAULT NULL,
#       email_sent INTEGER DEFAULT 0,
#       email_error TEXT DEFAULT NULL,
#       created_at DATETIME DEFAULT (datetime('now'))
#     );

#     CREATE TABLE IF NOT EXISTS receipt_lines (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       receipt_id INTEGER NOT NULL,
#       sku TEXT NOT NULL,
#       qty REAL NOT NULL,
#       unit TEXT DEFAULT 'pcs',
#       location TEXT DEFAULT NULL,
#       batch_id TEXT DEFAULT NULL,
#       expiry TEXT DEFAULT NULL,
#       created_at DATETIME DEFAULT (datetime('now')),
#       FOREIGN KEY (receipt_id) REFERENCES receipts(id) ON DELETE CASCADE
#     );

#     CREATE TABLE IF NOT EXISTS drivers (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       name TEXT NOT NULL,
#       phone TEXT,
#       license_no TEXT,
#       created_at DATETIME DEFAULT (datetime('now'))
#     );

#     CREATE TABLE IF NOT EXISTS vehicles (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       reg_no TEXT NOT NULL UNIQUE,
#       make_model TEXT,
#       capacity TEXT,
#       created_at DATETIME DEFAULT (datetime('now'))
#     );

#     -- Delivery Note header. delivery_no / order_ref are generated on confirm,
#     -- same pattern as the GRN receipts above.
#     CREATE TABLE IF NOT EXISTS deliveries (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       delivery_no TEXT NOT NULL UNIQUE,
#       order_ref TEXT DEFAULT NULL,
#       recipient TEXT DEFAULT NULL,
#       recipient_phone TEXT DEFAULT NULL,
#       recipient_email TEXT DEFAULT NULL,
#       address TEXT,
#       vehicle_id INTEGER DEFAULT NULL,
#       vehicle_reg TEXT,
#       driver_id INTEGER DEFAULT NULL,
#       driver_name TEXT,
#       driver_phone TEXT,
#       remarks TEXT,
#       created_by TEXT DEFAULT NULL,
#       confirmed INTEGER DEFAULT 0,
#       confirmed_at DATETIME DEFAULT NULL,
#       document_path TEXT DEFAULT NULL,
#       email_sent INTEGER DEFAULT 0,
#       email_error TEXT DEFAULT NULL,
#       created_at DATETIME DEFAULT (datetime('now')),
#       updated_at DATETIME DEFAULT (datetime('now')),
#       FOREIGN KEY (vehicle_id) REFERENCES vehicles(id) ON DELETE SET NULL,
#       FOREIGN KEY (driver_id) REFERENCES drivers(id) ON DELETE SET NULL
#     );

#     CREATE TABLE IF NOT EXISTS delivery_lines (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       delivery_id INTEGER NOT NULL,
#       sku TEXT NOT NULL,
#       qty REAL NOT NULL,
#       unit TEXT DEFAULT 'pcs',
#       location TEXT DEFAULT NULL,
#       batch_id TEXT DEFAULT NULL,
#       created_at DATETIME DEFAULT (datetime('now')),
#       FOREIGN KEY (delivery_id) REFERENCES deliveries(id) ON DELETE CASCADE
#     );

#     CREATE TABLE IF NOT EXISTS stock_ledger (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       sku TEXT DEFAULT NULL,
#       item_sku TEXT DEFAULT NULL,
#       qty REAL NOT NULL,
#       txn_type TEXT NOT NULL,
#       location_id INTEGER DEFAULT NULL,
#       from_location_id INTEGER DEFAULT NULL,
#       to_location_id INTEGER DEFAULT NULL,
#       reference TEXT DEFAULT NULL,
#       batch_no TEXT DEFAULT NULL,
#       created_by TEXT DEFAULT NULL,
#       when_ts DATETIME DEFAULT (datetime('now')),
#       notes TEXT,
#       FOREIGN KEY (from_location_id) REFERENCES locations(id) ON DELETE SET NULL,
#       FOREIGN KEY (to_location_id) REFERENCES locations(id) ON DELETE SET NULL
#     );
#     """
#     conn = get_conn()
#     try:
#         conn.executescript(ddl)
#         conn.commit()
#     finally:
#         conn.close()


# init_db()


# def ensure_columns(table, columns):
#     """Add any missing columns to an existing table (simple migration for upgrades)."""
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute(f"PRAGMA table_info({table})")
#         existing = {row['name'] for row in cur.fetchall()}
#         for col, decl in columns.items():
#             if col not in existing:
#                 cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
#         conn.commit()
#     finally:
#         conn.close()


# # Covers databases created by an earlier version of this app that predates
# # the driver/vehicle/recipient-contact and PDF/email columns on deliveries.
# ensure_columns('deliveries', {
#     'recipient_phone': 'TEXT',
#     'recipient_email': 'TEXT',
#     'vehicle_id': 'INTEGER',
#     'driver_id': 'INTEGER',
#     'driver_phone': 'TEXT',
#     'confirmed': 'INTEGER DEFAULT 0',
#     'confirmed_at': 'DATETIME',
#     'document_path': 'TEXT',
#     'email_sent': 'INTEGER DEFAULT 0',
#     'email_error': 'TEXT',
# })


# # -------------------------------------------------------------------
# # Sequence-based GRN / Order Ref generators
# # -------------------------------------------------------------------
# def next_sequence(name):
#     """Atomically bump and return the next integer in a named sequence."""
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("BEGIN IMMEDIATE")
#         cur.execute("SELECT last FROM sequences WHERE name = ?", (name,))
#         row = cur.fetchone()
#         if row is None:
#             val = 1
#             cur.execute("INSERT INTO sequences (name, last) VALUES (?, ?)", (name, val))
#         else:
#             val = int(row['last']) + 1
#             cur.execute("UPDATE sequences SET last = ? WHERE name = ?", (val, name))
#         conn.commit()
#         return val
#     finally:
#         conn.close()


# def generate_grn_no():
#     seq = next_sequence('grn')
#     return f"GRN-{datetime.utcnow().strftime('%Y%m%d')}-{seq:04d}"


# def generate_order_ref():
#     seq = next_sequence('order_ref')
#     return f"ORD-{datetime.utcnow().strftime('%Y%m%d')}-{seq:04d}"


# def generate_delivery_no():
#     seq = next_sequence('delivery_no')
#     return f"DN-{datetime.utcnow().strftime('%Y%m%d')}-{seq:04d}"


# # -------------------------------------------------------------------
# # PDF generation
# # -------------------------------------------------------------------
# def generate_pdf_for_receipt(grn_no, order_ref, supplier, supplier_email, condition, condition_notes, lines):
#     filename = f"{grn_no}.pdf"
#     path = os.path.join(UPLOAD_DIR, filename)
#     c = canvas.Canvas(path, pagesize=A4)

#     c.setFont("Helvetica-Bold", 14)
#     c.drawString(40, 800, f"Goods Received Note {grn_no}")

#     c.setFont("Helvetica", 10)
#     c.drawString(40, 782, f"Date: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
#     c.drawString(40, 767, f"Order Ref: {order_ref or ''}")
#     c.drawString(40, 752, f"Supplier: {supplier or ''}")
#     c.drawString(40, 737, f"Supplier Email: {supplier_email or ''}")
#     c.drawString(40, 722, f"Condition: {condition or 'good'}")
#     if condition_notes:
#         c.drawString(40, 707, f"Notes: {condition_notes[:90]}")

#     y = 680
#     c.setFont("Helvetica-Bold", 10)
#     c.drawString(40, y, "SKU")
#     c.drawString(220, y, "Qty")
#     c.drawString(280, y, "Unit")
#     c.drawString(340, y, "Location")
#     c.drawString(440, y, "Batch")
#     c.setFont("Helvetica", 10)
#     y -= 18

#     for ln in lines:
#         c.drawString(40, y, str(ln.get('sku', '')))
#         c.drawString(220, y, str(ln.get('qty', '')))
#         c.drawString(280, y, str(ln.get('unit', '') or ''))
#         c.drawString(340, y, str(ln.get('location', '') or ''))
#         c.drawString(440, y, str(ln.get('batch_id', '') or ''))
#         y -= 16
#         if y < 60:
#             c.showPage()
#             y = 800

#     c.showPage()
#     c.save()
#     return path


# # -------------------------------------------------------------------
# # Email
# # -------------------------------------------------------------------
# def send_receipt_email(to_email, grn_no, order_ref, pdf_path, receipt_id):
#     """Send the receipt PDF to the supplier and record success/failure on the receipt row."""
#     def _send():
#         error = None
#         try:
#             if not MAIL_HOST:
#                 raise RuntimeError("Mail server is not configured (BUSIA_SMTP_HOST missing)")

#             msg = EmailMessage()
#             msg['Subject'] = f"Goods Received Confirmation {grn_no}"
#             msg['From'] = f"{MAIL_FROM_NAME} <{MAIL_FROM}>"
#             msg['To'] = to_email
#             msg.set_content(
#                 f"Dear Supplier,\n\n"
#                 f"We confirm receipt of goods for GRN {grn_no} (Order {order_ref}).\n"
#                 f"Please find the goods received note attached for your records.\n\n"
#                 f"Regards,\n{MAIL_FROM_NAME}"
#             )
#             with open(pdf_path, 'rb') as f:
#                 msg.add_attachment(
#                     f.read(), maintype='application', subtype='pdf',
#                     filename=os.path.basename(pdf_path)
#                 )

#             if MAIL_USE_TLS:
#                 s = smtplib.SMTP(MAIL_HOST, MAIL_PORT, timeout=20)
#                 s.starttls()
#             else:
#                 s = smtplib.SMTP_SSL(MAIL_HOST, MAIL_PORT, timeout=20)
#             if MAIL_USER:
#                 s.login(MAIL_USER, MAIL_PASS)
#             s.send_message(msg)
#             s.quit()
#         except Exception as exc:
#             error = str(exc)
#             app.logger.exception("Failed to email receipt %s to %s", grn_no, to_email)

#         conn = get_conn()
#         try:
#             conn.execute(
#                 "UPDATE receipts SET email_sent = ?, email_error = ? WHERE id = ?",
#                 (0 if error else 1, error, receipt_id)
#             )
#             conn.commit()
#         finally:
#             conn.close()

#     threading.Thread(target=_send, daemon=True).start()


# def generate_pdf_for_delivery(delivery_no, order_ref, recipient, recipient_phone, recipient_email,
#                                address, driver_name, driver_phone, vehicle_reg, remarks, lines):
#     filename = f"{delivery_no}.pdf"
#     path = os.path.join(UPLOAD_DIR, filename)
#     c = canvas.Canvas(path, pagesize=A4)

#     c.setFont("Helvetica-Bold", 14)
#     c.drawString(40, 800, f"Delivery Note {delivery_no}")

#     c.setFont("Helvetica", 10)
#     c.drawString(40, 782, f"Date: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
#     c.drawString(40, 767, f"Order Ref: {order_ref or ''}")
#     c.drawString(40, 752, f"Recipient: {recipient or ''}")
#     c.drawString(40, 737, f"Recipient Phone: {recipient_phone or ''}")
#     c.drawString(40, 722, f"Recipient Email: {recipient_email or ''}")
#     c.drawString(40, 707, f"Address: {(address or '')[:80]}")
#     c.drawString(40, 692, f"Driver: {driver_name or ''}  ({driver_phone or ''})")
#     c.drawString(40, 677, f"Vehicle: {vehicle_reg or ''}")
#     if remarks:
#         c.drawString(40, 662, f"Remarks: {remarks[:90]}")

#     y = 635
#     c.setFont("Helvetica-Bold", 10)
#     c.drawString(40, y, "SKU")
#     c.drawString(220, y, "Qty")
#     c.drawString(280, y, "Unit")
#     c.drawString(340, y, "Location")
#     c.drawString(440, y, "Batch")
#     c.setFont("Helvetica", 10)
#     y -= 18

#     for ln in lines:
#         c.drawString(40, y, str(ln.get('sku', '')))
#         c.drawString(220, y, str(ln.get('qty', '')))
#         c.drawString(280, y, str(ln.get('unit', '') or ''))
#         c.drawString(340, y, str(ln.get('location', '') or ''))
#         c.drawString(440, y, str(ln.get('batch_id', '') or ''))
#         y -= 16
#         if y < 100:
#             c.showPage()
#             y = 800

#     y -= 40
#     if y < 100:
#         c.showPage()
#         y = 800
#     c.drawString(40, y, "Recipient signature: ____________________     Date: ____________")

#     c.showPage()
#     c.save()
#     return path


# def send_delivery_email(to_email, delivery_no, order_ref, pdf_path, delivery_id):
#     """Send the delivery note PDF to the recipient and record success/failure."""
#     def _send():
#         error = None
#         try:
#             if not MAIL_HOST:
#                 raise RuntimeError("Mail server is not configured (BUSIA_SMTP_HOST missing)")

#             msg = EmailMessage()
#             msg['Subject'] = f"Delivery Note {delivery_no}"
#             msg['From'] = f"{MAIL_FROM_NAME} <{MAIL_FROM}>"
#             msg['To'] = to_email
#             msg.set_content(
#                 f"Dear Recipient,\n\n"
#                 f"Please find attached the delivery note {delivery_no} (Order {order_ref}) "
#                 f"for the goods dispatched to you.\n\n"
#                 f"Regards,\n{MAIL_FROM_NAME}"
#             )
#             with open(pdf_path, 'rb') as f:
#                 msg.add_attachment(
#                     f.read(), maintype='application', subtype='pdf',
#                     filename=os.path.basename(pdf_path)
#                 )

#             if MAIL_USE_TLS:
#                 s = smtplib.SMTP(MAIL_HOST, MAIL_PORT, timeout=20)
#                 s.starttls()
#             else:
#                 s = smtplib.SMTP_SSL(MAIL_HOST, MAIL_PORT, timeout=20)
#             if MAIL_USER:
#                 s.login(MAIL_USER, MAIL_PASS)
#             s.send_message(msg)
#             s.quit()
#         except Exception as exc:
#             error = str(exc)
#             app.logger.exception("Failed to email delivery note %s to %s", delivery_no, to_email)

#         conn = get_conn()
#         try:
#             conn.execute(
#                 "UPDATE deliveries SET email_sent = ?, email_error = ? WHERE id = ?",
#                 (0 if error else 1, error, delivery_id)
#             )
#             conn.commit()
#         finally:
#             conn.close()

#     threading.Thread(target=_send, daemon=True).start()


# # -------------------------------------------------------------------
# # Dashboard / index
# # -------------------------------------------------------------------
# @app.route('/')
# def index():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             SELECT sku, name, unit, category,
#                    COALESCE(on_hand, 0) AS on_hand,
#                    COALESCE(reorder_level, ?) AS reorder_level
#             FROM items
#             ORDER BY name ASC
#         """, (LOW_STOCK_THRESHOLD,))
#         items = [dict(r) for r in cur.fetchall()]

#         cur.execute("""
#             SELECT when_ts AS `when`, sku, qty, txn_type
#             FROM stock_ledger
#             ORDER BY when_ts DESC
#             LIMIT 5
#         """)
#         recent_movements = [dict(r) for r in cur.fetchall()]
#     except Exception:
#         app.logger.exception("index() failed")
#         items, recent_movements = [], []
#     finally:
#         conn.close()

#     low_alerts = [it for it in items if it['on_hand'] <= it['reorder_level']]
#     stats = {
#         'active_skus': len(items),
#         'units_on_hand': sum(it['on_hand'] for it in items),
#         'recent_movements': len(recent_movements),
#     }

#     return render_template(
#         'index.html', items=items, user=session.get('username'),
#         low_alerts=low_alerts, recent_movements=recent_movements,
#         stats=stats, now=datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')
#     )


# @app.route('/api/dashboard', methods=['GET'])
# def api_dashboard():
#     conn = get_conn()
#     payload = {'active_skus': 0, 'units_on_hand': 0, 'low_stock_alerts': 0,
#                'reorder_alerts': [], 'recent_movements': []}
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT COUNT(DISTINCT sku) AS n FROM items")
#         payload['active_skus'] = cur.fetchone()['n']

#         cur.execute("SELECT COALESCE(SUM(on_hand),0) AS n FROM items")
#         payload['units_on_hand'] = cur.fetchone()['n']

#         cur.execute("""
#             SELECT sku, name, unit, category, on_hand,
#                    COALESCE(reorder_level, ?) AS reorder_level
#             FROM items
#             WHERE on_hand <= COALESCE(reorder_level, ?)
#             ORDER BY (COALESCE(reorder_level, ?) - on_hand) DESC
#             LIMIT 10
#         """, (LOW_STOCK_THRESHOLD, LOW_STOCK_THRESHOLD, LOW_STOCK_THRESHOLD))
#         alerts = [dict(r) for r in cur.fetchall()]
#         payload['reorder_alerts'] = alerts
#         payload['low_stock_alerts'] = len(alerts)

#         cur.execute("""
#             SELECT when_ts AS ts, sku, qty, txn_type, created_by AS user
#             FROM stock_ledger ORDER BY when_ts DESC LIMIT 10
#         """)
#         payload['recent_movements'] = [dict(r) for r in cur.fetchall()]
#         return jsonify(payload), 200
#     except Exception:
#         app.logger.exception("api_dashboard failed")
#         return jsonify({'status': 'error', 'message': 'Server error fetching dashboard',
#                          'reorder_alerts': [], 'recent_movements': []}), 500
#     finally:
#         conn.close()


# # -------------------------------------------------------------------
# # Items
# # -------------------------------------------------------------------
# def parse_reorder_level(val):
#     if val in (None, ''):
#         return None
#     try:
#         return int(val)
#     except (TypeError, ValueError):
#         return None


# @app.route('/items')
# def items():
#     selected_category = (request.args.get('category') or '').strip() or None
#     q = (request.args.get('q') or '').strip() or None

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         sql = """
#             SELECT sku, name, unit, category, COALESCE(on_hand,0) AS on_hand,
#                    COALESCE(reorder_level, ?) AS reorder_level
#             FROM items
#         """
#         params = [LOW_STOCK_THRESHOLD]
#         clauses = []
#         if selected_category:
#             clauses.append("category = ?")
#             params.append(selected_category)
#         if q:
#             clauses.append("(sku LIKE ? OR name LIKE ?)")
#             params += [f"%{q}%", f"%{q}%"]
#         if clauses:
#             sql += " WHERE " + " AND ".join(clauses)
#         sql += " ORDER BY name ASC"

#         cur.execute(sql, params)
#         item_rows = [dict(r) for r in cur.fetchall()]

#         low_alerts = [it for it in item_rows if it['on_hand'] <= it['reorder_level']]

#         cur.execute("""
#             SELECT when_ts AS `when`, sku, qty, txn_type
#             FROM stock_ledger ORDER BY when_ts DESC LIMIT 10
#         """)
#         recent_movements = [dict(r) for r in cur.fetchall()]

#         cur.execute("""
#             SELECT category, COUNT(1) AS cnt FROM items
#             WHERE category IS NOT NULL AND category != ''
#             GROUP BY category ORDER BY category ASC
#         """)
#         cat_rows = cur.fetchall()
#         categories = [{'name': r['category'], 'count': r['cnt']} for r in cat_rows] \
#             or [{'name': c, 'count': ''} for c in DEFAULT_CATEGORIES]

#         stats = {
#             'active_skus': len(item_rows),
#             'units_on_hand': sum(it['on_hand'] for it in item_rows),
#             'recent_movements': len(recent_movements),
#         }
#     except Exception:
#         app.logger.exception("Failed to load items dashboard")
#         item_rows, low_alerts, recent_movements = [], [], []
#         categories = [{'name': c, 'count': ''} for c in DEFAULT_CATEGORIES]
#         stats = {'active_skus': 0, 'units_on_hand': 0, 'recent_movements': 0}
#     finally:
#         conn.close()

#     return render_template(
#         'items.html', items=item_rows, low_alerts=low_alerts, stats=stats,
#         recent_movements=recent_movements, units=DEFAULT_UNITS, categories=categories,
#         selected_category=selected_category, user=session.get('username')
#     )


# @app.route('/export_items')
# def export_items():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             SELECT sku, name, unit, category, COALESCE(on_hand,0) AS on_hand,
#                    COALESCE(reorder_level, ?) AS reorder_level
#             FROM items ORDER BY name ASC
#         """, (LOW_STOCK_THRESHOLD,))
#         rows = cur.fetchall()

#         si = io.StringIO()
#         writer = csv.writer(si)
#         writer.writerow(['SKU', 'Name', 'Unit', 'Category', 'On hand', 'Reorder level'])
#         for r in rows:
#             writer.writerow([r['sku'], r['name'], r['unit'], r['category'], r['on_hand'], r['reorder_level']])

#         output = make_response(si.getvalue())
#         output.headers["Content-Disposition"] = "attachment; filename=items.csv"
#         output.headers["Content-type"] = "text/csv"
#         return output
#     except Exception:
#         app.logger.exception("Failed to export items")
#         return redirect(url_for('items'))
#     finally:
#         conn.close()


# @app.route('/api/items', methods=['POST'])
# def api_create_item():
#     data = request.get_json(silent=True) or request.form.to_dict()
#     if not data:
#         return jsonify({'status': 'error', 'message': 'Invalid or empty payload'}), 400

#     sku = (data.get('sku') or '').strip()
#     name = (data.get('name') or '').strip()
#     unit = (data.get('unit') or '').strip() or 'pcs'
#     category = (data.get('category') or '').strip()
#     reorder_level = parse_reorder_level(data.get('reorder_level'))

#     if not sku or not name:
#         return jsonify({'status': 'error', 'message': 'SKU and name are required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT COUNT(1) AS cnt FROM items WHERE sku = ?", (sku,))
#         if cur.fetchone()['cnt'] > 0:
#             return jsonify({'status': 'error', 'message': 'SKU already exists'}), 400

#         cur.execute("""
#             INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
#             VALUES (?, ?, ?, ?, 0, ?, datetime('now'), datetime('now'))
#         """, (sku, name, unit, category, reorder_level))
#         conn.commit()

#         return jsonify({'status': 'ok', 'item': {
#             'sku': sku, 'name': name, 'unit': unit, 'category': category,
#             'on_hand': 0, 'reorder_level': reorder_level if reorder_level is not None else LOW_STOCK_THRESHOLD
#         }}), 200
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create item")
#         return jsonify({'status': 'error', 'message': 'Server error creating item'}), 500
#     finally:
#         conn.close()


# @app.route('/create_item', methods=['POST'])
# def create_item():
#     sku = (request.form.get('sku') or '').strip()
#     name = (request.form.get('name') or '').strip()
#     unit = (request.form.get('unit_final') or request.form.get('unit_select') or 'pcs').strip()
#     category = (request.form.get('category_final') or request.form.get('category_select') or '').strip()
#     reorder_level = parse_reorder_level(request.form.get('reorder_level'))

#     if not sku or not name:
#         flash('SKU and Name are required.', 'danger')
#         return redirect(url_for('items'))

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT COUNT(1) AS cnt FROM items WHERE sku = ?", (sku,))
#         if cur.fetchone()['cnt'] > 0:
#             flash('SKU already exists.', 'danger')
#             return redirect(url_for('items'))

#         cur.execute("""
#             INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
#             VALUES (?, ?, ?, ?, 0, ?, datetime('now'), datetime('now'))
#         """, (sku, name, unit, category, reorder_level))
#         conn.commit()
#         flash(f'Item {sku} created.', 'success')
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create item (form)")
#         flash('Server error while creating item.', 'danger')
#     finally:
#         conn.close()

#     return redirect(url_for('items'))


# @app.route('/item/<sku>')
# def item_detail(sku):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             SELECT sku, name, unit, category, COALESCE(on_hand,0) AS on_hand,
#                    COALESCE(reorder_level, ?) AS reorder_level
#             FROM items WHERE sku = ?
#         """, (LOW_STOCK_THRESHOLD, sku))
#         item = cur.fetchone()

#         cur.execute("""
#             SELECT when_ts AS `when`, qty, txn_type, location_id
#             FROM stock_ledger WHERE sku = ? ORDER BY when_ts DESC LIMIT 10
#         """, (sku,))
#         movements = cur.fetchall()
#     except Exception:
#         app.logger.exception("Failed to load item detail")
#         item, movements = None, []
#     finally:
#         conn.close()

#     return render_template('item_detail.html', sku=sku, item=item, movements=movements, user=session.get('username'))


# @app.route('/item/<sku>/adjust', methods=['GET', 'POST'])
# def adjust_stock(sku):
#     if request.method == 'GET':
#         return render_template('adjust_stock.html', sku=sku, user=session.get('username'))

#     data = request.get_json(silent=True) or {}
#     qty = float(data.get('qty', 0) or 0)
#     txn_type = data.get('txn_type', 'adjust')
#     location = data.get('location') or None
#     note = data.get('note') or None

#     if qty == 0:
#         return jsonify({'status': 'error', 'message': 'Quantity required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, reference, notes, created_by, when_ts)
#             VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
#         """, (sku, sku, qty, txn_type, location, note, session.get('username', 'system')))
#         cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) + ?, updated_at = datetime('now') WHERE sku = ?", (qty, sku))
#         conn.commit()
#         return jsonify({'status': 'ok'})
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to adjust stock")
#         return jsonify({'status': 'error', 'message': 'Failed to adjust stock'}), 500
#     finally:
#         conn.close()


# # -------------------------------------------------------------------
# # Receive goods (GRN) — auto GRN/order ref + PDF + email on confirm
# # -------------------------------------------------------------------
# @app.route('/receive', methods=['GET'])
# def receive():
#     conn = get_conn()
#     items_list, locations_list, receipt = [], [], None
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
#         items_list = [dict(r) for r in cur.fetchall()]

#         cur.execute("SELECT name FROM locations ORDER BY name ASC")
#         locations_list = [r['name'] for r in cur.fetchall()]

#         receipt_id = request.args.get('id')
#         if receipt_id:
#             cur.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
#             row = cur.fetchone()
#             if row:
#                 receipt = dict(row)

#         if not receipt:
#             receipt_no = f"RCPT-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
#             cur.execute(
#                 "INSERT INTO receipts (receipt_no, created_at) VALUES (?, datetime('now'))",
#                 (receipt_no,)
#             )
#             conn.commit()
#             receipt = {'id': cur.lastrowid, 'receipt_no': receipt_no}
#     except Exception:
#         app.logger.exception("Failed to load receive page data")
#         receipt = receipt or {'id': ''}
#     finally:
#         conn.close()

#     return render_template(
#         'receive.html', items=items_list, locations=locations_list,
#         user=session.get('username'), receipt=receipt, csrf_token=generate_csrf()
#     )


# @app.route('/api/receive', methods=['POST'])
# def api_receive():
#     """
#     Confirms a GRN in one shot:
#       1. auto-generates grn_no / order_ref if not already set on the receipt
#       2. saves the received lines
#       3. updates item on_hand + writes stock_ledger entries
#       4. generates the GRN PDF
#       5. emails the PDF to the supplier (async, only if condition == 'good')
#     """
#     data = request.get_json(silent=True) or {}

#     supplier = (data.get('supplier') or '').strip()
#     supplier_email = (data.get('supplier_email') or '').strip()
#     po_ref = (data.get('po_ref') or '').strip()
#     condition = (data.get('condition') or 'good').strip().lower()
#     condition_notes = (data.get('condition_notes') or '').strip()
#     confirmed_by = (data.get('confirmed_by') or session.get('username') or 'web').strip()
#     lines = data.get('lines') or []

#     if not supplier:
#         return jsonify({'status': 'error', 'message': 'Supplier is required'}), 400
#     if not supplier_email:
#         return jsonify({'status': 'error', 'message': 'Supplier email is required'}), 400
#     if not lines or not any(l.get('sku') and float(l.get('qty', 0) or 0) > 0 for l in lines):
#         return jsonify({'status': 'error', 'message': 'At least one valid line is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()

#         # find or create the receipt header
#         receipt_id = data.get('receipt_id') or None
#         if receipt_id:
#             cur.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
#             hdr = cur.fetchone()
#             if not hdr:
#                 receipt_id = None
#         if not receipt_id:
#             receipt_no = f"RCPT-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
#             cur.execute("INSERT INTO receipts (receipt_no, created_at) VALUES (?, datetime('now'))", (receipt_no,))
#             receipt_id = cur.lastrowid
#             cur.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
#             hdr = cur.fetchone()

#         grn_no = hdr['grn_no'] or generate_grn_no()
#         order_ref = hdr['order_ref'] or po_ref or generate_order_ref()

#         # insert lines + update stock
#         clean_lines = []
#         for ln in lines:
#             sku = (ln.get('sku') or '').strip()
#             try:
#                 qty = float(ln.get('qty') or 0)
#             except (TypeError, ValueError):
#                 qty = 0
#             if not sku or qty <= 0:
#                 continue

#             unit = (ln.get('unit') or '').strip() or None
#             location = (ln.get('location') or '').strip() or None
#             batch_id = (ln.get('batch') or ln.get('batch_id') or '').strip() or None
#             expiry = (ln.get('expiry') or '').strip() or None

#             cur.execute("""
#                 INSERT INTO receipt_lines (receipt_id, sku, qty, unit, location, batch_id, expiry)
#                 VALUES (?, ?, ?, ?, ?, ?, ?)
#             """, (receipt_id, sku, qty, unit, location, batch_id, expiry))

#             cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) + ?, updated_at = datetime('now') WHERE sku = ?", (qty, sku))
#             if cur.rowcount == 0:
#                 cur.execute("""
#                     INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
#                     VALUES (?, ?, ?, '', ?, NULL, datetime('now'), datetime('now'))
#                 """, (sku, sku, unit or 'pcs', qty))

#             cur.execute("""
#                 INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, reference, batch_no, created_by, when_ts, notes)
#                 VALUES (?, ?, ?, 'RECEIVE', ?, ?, ?, datetime('now'), ?)
#             """, (sku, sku, qty, grn_no, batch_id, confirmed_by, f"GRN {grn_no}"))

#             clean_lines.append({'sku': sku, 'qty': qty, 'unit': unit, 'location': location, 'batch_id': batch_id})

#         # finalize header
#         cur.execute("""
#             UPDATE receipts
#             SET grn_no = ?, order_ref = ?, supplier = ?, supplier_email = ?, po_no = ?,
#                 condition_status = ?, condition_notes = ?, received_by = ?,
#                 confirmed = 1, confirmed_at = datetime('now')
#             WHERE id = ?
#         """, (grn_no, order_ref, supplier, supplier_email, po_ref,
#               condition, condition_notes, confirmed_by, receipt_id))
#         conn.commit()

#         # generate the PDF
#         pdf_path = None
#         try:
#             pdf_path = generate_pdf_for_receipt(
#                 grn_no, order_ref, supplier, supplier_email, condition, condition_notes, clean_lines
#             )
#             cur.execute("UPDATE receipts SET document_path = ? WHERE id = ?", (pdf_path, receipt_id))
#             conn.commit()
#         except Exception:
#             app.logger.exception("PDF generation failed for receipt %s", receipt_id)

#         # email the supplier — only when goods were confirmed in good condition
#         emailed = False
#         if pdf_path and condition == 'good':
#             send_receipt_email(supplier_email, grn_no, order_ref, pdf_path, receipt_id)
#             emailed = True

#         return jsonify({
#             'status': 'ok',
#             'receipt_id': receipt_id,
#             'grn_no': grn_no,
#             'order_ref': order_ref,
#             'pdf_generated': bool(pdf_path),
#             'email_queued': emailed,
#         }), 200

#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to process GRN")
#         return jsonify({'status': 'error', 'message': 'Failed to process GRN'}), 500
#     finally:
#         conn.close()


# @app.route('/receive/<int:receipt_id>/pdf')
# def download_receipt_pdf(receipt_id):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT document_path, grn_no FROM receipts WHERE id = ?", (receipt_id,))
#         row = cur.fetchone()
#     finally:
#         conn.close()

#     if not row or not row['document_path'] or not os.path.exists(row['document_path']):
#         abort(404)

#     from flask import send_file
#     return send_file(row['document_path'], as_attachment=False,
#                       download_name=f"{row['grn_no'] or receipt_id}.pdf")


# @app.route('/receipt/<string:grn_no>')
# def print_receipt(grn_no):
#     """Printable HTML view of a GRN (opens window.print() automatically)."""
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT * FROM receipts WHERE grn_no = ?", (grn_no,))
#         tx = cur.fetchone()
#         if not tx:
#             abort(404)
#         cur.execute("""
#             SELECT rl.sku, i.name AS name, rl.qty, rl.unit, rl.location, rl.batch_id, rl.expiry
#             FROM receipt_lines rl
#             LEFT JOIN items i ON i.sku = rl.sku
#             WHERE rl.receipt_id = ?
#         """, (tx['id'],))
#         lines = [dict(r) for r in cur.fetchall()]
#     finally:
#         conn.close()

#     return render_template('grn_print.html', tx=dict(tx), lines=lines)


# # -------------------------------------------------------------------
# # Drivers & Vehicles (used to populate the issue/delivery dropdowns)
# # -------------------------------------------------------------------
# @app.route('/api/drivers', methods=['GET'])
# def api_list_drivers():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT id, name, phone, license_no FROM drivers ORDER BY name ASC")
#         return jsonify({'status': 'ok', 'drivers': [dict(r) for r in cur.fetchall()]})
#     finally:
#         conn.close()


# @app.route('/api/drivers', methods=['POST'])
# def api_create_driver():
#     data = request.get_json(silent=True) or {}
#     name = (data.get('name') or '').strip()
#     phone = (data.get('phone') or '').strip()
#     license_no = (data.get('license_no') or '').strip()
#     if not name:
#         return jsonify({'status': 'error', 'message': 'Driver name is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("INSERT INTO drivers (name, phone, license_no, created_at) VALUES (?, ?, ?, datetime('now'))",
#                     (name, phone, license_no))
#         conn.commit()
#         return jsonify({'status': 'ok', 'driver': {'id': cur.lastrowid, 'name': name, 'phone': phone, 'license_no': license_no}}), 201
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create driver")
#         return jsonify({'status': 'error', 'message': 'Failed to create driver'}), 500
#     finally:
#         conn.close()


# @app.route('/api/vehicles', methods=['GET'])
# def api_list_vehicles():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT id, reg_no, make_model, capacity FROM vehicles ORDER BY reg_no ASC")
#         return jsonify({'status': 'ok', 'vehicles': [dict(r) for r in cur.fetchall()]})
#     finally:
#         conn.close()


# @app.route('/api/vehicles', methods=['POST'])
# def api_create_vehicle():
#     data = request.get_json(silent=True) or {}
#     reg_no = (data.get('reg_no') or '').strip()
#     make_model = (data.get('make_model') or '').strip()
#     capacity = (data.get('capacity') or '').strip()
#     if not reg_no:
#         return jsonify({'status': 'error', 'message': 'Vehicle registration number is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT COUNT(1) AS cnt FROM vehicles WHERE reg_no = ?", (reg_no,))
#         if cur.fetchone()['cnt'] > 0:
#             return jsonify({'status': 'error', 'message': 'Vehicle already registered'}), 400

#         cur.execute("INSERT INTO vehicles (reg_no, make_model, capacity, created_at) VALUES (?, ?, ?, datetime('now'))",
#                     (reg_no, make_model, capacity))
#         conn.commit()
#         return jsonify({'status': 'ok', 'vehicle': {'id': cur.lastrowid, 'reg_no': reg_no, 'make_model': make_model, 'capacity': capacity}}), 201
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create vehicle")
#         return jsonify({'status': 'error', 'message': 'Failed to create vehicle'}), 500
#     finally:
#         conn.close()


# # -------------------------------------------------------------------
# # Issue goods / Delivery Note — auto delivery/order no + PDF + optional email
# # -------------------------------------------------------------------
# @app.route('/issue')
# def issue():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
#         items_list = [dict(r) for r in cur.fetchall()]
#         cur.execute("SELECT name FROM locations ORDER BY name ASC")
#         locations_list = [r['name'] for r in cur.fetchall()]
#         cur.execute("SELECT id, name, phone, license_no FROM drivers ORDER BY name ASC")
#         drivers_list = [dict(r) for r in cur.fetchall()]
#         cur.execute("SELECT id, reg_no, make_model, capacity FROM vehicles ORDER BY reg_no ASC")
#         vehicles_list = [dict(r) for r in cur.fetchall()]
#     except Exception:
#         app.logger.exception("Failed to load issue page data")
#         items_list, locations_list, drivers_list, vehicles_list = [], [], [], []
#     finally:
#         conn.close()

#     return render_template(
#         'issue.html', items=items_list, locations=locations_list,
#         drivers=drivers_list, vehicles=vehicles_list,
#         user=session.get('username'), csrf_token=generate_csrf()
#     )


# @app.route('/api/issue', methods=['POST'])
# def api_issue():
#     """
#     Confirms a delivery in one shot:
#       1. auto-generates delivery_no / order_ref
#       2. resolves the chosen driver/vehicle (or accepts free text)
#       3. saves the picked lines, decrements item on_hand, writes stock_ledger entries
#       4. generates the delivery note PDF (stored for later printing/download)
#       5. emails the PDF to the recipient if an email address was given
#     """
#     data = request.get_json(silent=True) or {}

#     recipient = (data.get('recipient') or '').strip()
#     recipient_phone = (data.get('recipient_phone') or '').strip()
#     recipient_email = (data.get('recipient_email') or '').strip()
#     address = (data.get('address') or '').strip()
#     remarks = (data.get('remarks') or '').strip()
#     order_ref_in = (data.get('order_ref') or '').strip()
#     driver_id = data.get('driver_id') or None
#     vehicle_id = data.get('vehicle_id') or None
#     # free-text fallbacks, used if no driver_id/vehicle_id was selected
#     driver_name = (data.get('driver_name') or '').strip()
#     driver_phone = (data.get('driver_phone') or '').strip()
#     vehicle_reg = (data.get('vehicle_reg') or '').strip()
#     lines = data.get('lines') or []

#     if not recipient:
#         return jsonify({'status': 'error', 'message': 'Recipient name is required'}), 400
#     if not lines or not any(l.get('sku') and float(l.get('qty', 0) or 0) > 0 for l in lines):
#         return jsonify({'status': 'error', 'message': 'At least one valid line is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()

#         # resolve driver
#         if driver_id:
#             cur.execute("SELECT name, phone FROM drivers WHERE id = ?", (driver_id,))
#             d = cur.fetchone()
#             if d:
#                 driver_name, driver_phone = d['name'], d['phone']

#         # resolve vehicle
#         if vehicle_id:
#             cur.execute("SELECT reg_no FROM vehicles WHERE id = ?", (vehicle_id,))
#             v = cur.fetchone()
#             if v:
#                 vehicle_reg = v['reg_no']

#         delivery_no = generate_delivery_no()
#         order_ref = order_ref_in or generate_order_ref()

#         cur.execute("""
#             INSERT INTO deliveries (
#                 delivery_no, order_ref, recipient, recipient_phone, recipient_email,
#                 address, vehicle_id, vehicle_reg, driver_id, driver_name, driver_phone,
#                 remarks, created_by, confirmed, confirmed_at, created_at, updated_at
#             ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, datetime('now'), datetime('now'), datetime('now'))
#         """, (delivery_no, order_ref, recipient, recipient_phone, recipient_email,
#               address, vehicle_id, vehicle_reg, driver_id, driver_name, driver_phone,
#               remarks, session.get('username', 'web')))
#         delivery_id = cur.lastrowid

#         clean_lines = []
#         for ln in lines:
#             sku = (ln.get('sku') or '').strip()
#             try:
#                 qty = float(ln.get('qty') or 0)
#             except (TypeError, ValueError):
#                 qty = 0
#             if not sku or qty <= 0:
#                 continue
#             location = (ln.get('location') or '').strip() or None
#             batch_id = (ln.get('batch_id') or '').strip() or None

#             cur.execute("""
#                 INSERT INTO delivery_lines (delivery_id, sku, qty, location, batch_id)
#                 VALUES (?, ?, ?, ?, ?)
#             """, (delivery_id, sku, qty, location, batch_id))

#             cur.execute("""
#                 INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, reference, batch_no, created_by, when_ts, notes)
#                 VALUES (?, ?, ?, 'ISSUE', ?, ?, ?, datetime('now'), ?)
#             """, (sku, sku, -abs(qty), delivery_no, batch_id, session.get('username', 'web'), f"Delivery {delivery_no}"))
#             cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) - ?, updated_at = datetime('now') WHERE sku = ?", (abs(qty), sku))

#             clean_lines.append({'sku': sku, 'qty': qty, 'location': location, 'batch_id': batch_id})

#         conn.commit()

#         # generate the delivery note PDF
#         pdf_path = None
#         try:
#             pdf_path = generate_pdf_for_delivery(
#                 delivery_no, order_ref, recipient, recipient_phone, recipient_email,
#                 address, driver_name, driver_phone, vehicle_reg, remarks, clean_lines
#             )
#             cur.execute("UPDATE deliveries SET document_path = ? WHERE id = ?", (pdf_path, delivery_id))
#             conn.commit()
#         except Exception:
#             app.logger.exception("PDF generation failed for delivery %s", delivery_id)

#         emailed = False
#         if pdf_path and recipient_email:
#             send_delivery_email(recipient_email, delivery_no, order_ref, pdf_path, delivery_id)
#             emailed = True

#         return jsonify({
#             'status': 'ok',
#             'delivery_id': delivery_id,
#             'delivery_no': delivery_no,
#             'order_ref': order_ref,
#             'pdf_generated': bool(pdf_path),
#             'email_queued': emailed,
#         })
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create issue")
#         return jsonify({'status': 'error', 'message': 'Failed to issue goods'}), 500
#     finally:
#         conn.close()


# @app.route('/issue/<int:delivery_id>/pdf')
# def download_delivery_pdf(delivery_id):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT document_path, delivery_no FROM deliveries WHERE id = ?", (delivery_id,))
#         row = cur.fetchone()
#     finally:
#         conn.close()

#     if not row or not row['document_path'] or not os.path.exists(row['document_path']):
#         abort(404)

#     from flask import send_file
#     return send_file(row['document_path'], as_attachment=False,
#                       download_name=f"{row['delivery_no'] or delivery_id}.pdf")


# @app.route('/delivery/<string:delivery_no>')
# def print_delivery_note(delivery_no):
#     """Printable HTML view of a delivery note (opens window.print() automatically)."""
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT * FROM deliveries WHERE delivery_no = ?", (delivery_no,))
#         tx = cur.fetchone()
#         if not tx:
#             abort(404)
#         cur.execute("""
#             SELECT dl.sku, i.name AS name, dl.qty, dl.location, dl.batch_id
#             FROM delivery_lines dl
#             LEFT JOIN items i ON i.sku = dl.sku
#             WHERE dl.delivery_id = ?
#         """, (tx['id'],))
#         lines = [dict(r) for r in cur.fetchall()]
#     finally:
#         conn.close()

#     return render_template('delivery_note.html', tx=dict(tx), lines=lines)


# # -------------------------------------------------------------------
# # Ledger
# # -------------------------------------------------------------------
# @app.route('/ledger')
# def ledger():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             SELECT when_ts AS created_at, txn_type AS movement_type, sku, qty, reference, created_by AS username
#             FROM stock_ledger ORDER BY when_ts DESC LIMIT 200
#         """)
#         rows = [dict(r) for r in cur.fetchall()]
#     except Exception:
#         app.logger.exception("Failed to load ledger")
#         rows = []
#     finally:
#         conn.close()
#     return render_template('ledger.html', rows=rows, user=session.get('username'))


# # -------------------------------------------------------------------
# # Locations
# # -------------------------------------------------------------------
# @app.route('/locations')
# def locations():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT id, code, name, type, capacity, description FROM locations ORDER BY name ASC")
#         rows = [dict(r) for r in cur.fetchall()]
#     except Exception:
#         app.logger.exception("Failed to load locations")
#         rows = []
#     finally:
#         conn.close()
#     return render_template('locations.html', locations=rows, user=session.get('username'))


# @app.route('/api/locations', methods=['POST'])
# def api_create_location():
#     data = request.get_json(silent=True) or {}
#     code = (data.get('code') or '').strip()
#     name = (data.get('name') or '').strip()
#     loc_type = (data.get('type') or '').strip() or 'Storage'
#     try:
#         capacity = int(data.get('capacity') or 0)
#     except (TypeError, ValueError):
#         capacity = 0
#     description = (data.get('description') or '').strip()

#     if not name:
#         return jsonify({'status': 'error', 'message': 'Name is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         if code:
#             cur.execute("SELECT COUNT(1) AS cnt FROM locations WHERE code = ?", (code,))
#             if cur.fetchone()['cnt'] > 0:
#                 return jsonify({'status': 'error', 'message': 'Location code already exists'}), 400
#         else:
#             prefix = ''.join(c for c in loc_type.upper() if c.isalnum())[:4] or 'LOC'
#             code = f"{prefix}-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"

#         cur.execute("""
#             INSERT INTO locations (code, name, type, capacity, description, created_at, updated_at)
#             VALUES (?, ?, ?, ?, ?, datetime('now'), datetime('now'))
#         """, (code, name, loc_type, capacity, description))
#         conn.commit()

#         cur.execute("SELECT id, code, name, type, capacity, description FROM locations WHERE code = ?", (code,))
#         loc = dict(cur.fetchone())
#         return jsonify({'status': 'ok', 'location': loc}), 201
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create location")
#         return jsonify({'status': 'error', 'message': 'Failed to create location'}), 500
#     finally:
#         conn.close()


# @app.route('/export_locations')
# def export_locations():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT code, name, type, capacity, description FROM locations ORDER BY name ASC")
#         rows = cur.fetchall()

#         si = io.StringIO()
#         writer = csv.writer(si)
#         writer.writerow(['Code', 'Name', 'Type', 'Capacity', 'Description'])
#         for r in rows:
#             writer.writerow([r['code'], r['name'], r['type'], r['capacity'], r['description']])

#         output = make_response(si.getvalue())
#         output.headers["Content-Disposition"] = "attachment; filename=locations.csv"
#         output.headers["Content-type"] = "text/csv"
#         return output
#     except Exception:
#         app.logger.exception("Failed to export locations")
#         return redirect(url_for('locations'))
#     finally:
#         conn.close()


# @app.route('/api/locations/<string:code>', methods=['PUT'])
# def api_update_location(code):
#     data = request.get_json(silent=True) or {}
#     new_code = (data.get('code') or '').strip()
#     name = (data.get('name') or '').strip()
#     loc_type = (data.get('type') or '').strip() or 'Storage'
#     try:
#         capacity = int(data.get('capacity') or 0)
#     except (TypeError, ValueError):
#         capacity = 0
#     description = (data.get('description') or '').strip()

#     if not name:
#         return jsonify({'status': 'error', 'message': 'Name is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT id FROM locations WHERE code = ?", (code,))
#         if not cur.fetchone():
#             return jsonify({'status': 'error', 'message': 'Location not found'}), 404

#         final_code = new_code or code
#         if new_code and new_code != code:
#             cur.execute("SELECT COUNT(1) AS cnt FROM locations WHERE code = ?", (new_code,))
#             if cur.fetchone()['cnt'] > 0:
#                 return jsonify({'status': 'error', 'message': 'New code already exists'}), 400

#         cur.execute("""
#             UPDATE locations SET code = ?, name = ?, type = ?, capacity = ?, description = ?, updated_at = datetime('now')
#             WHERE code = ?
#         """, (final_code, name, loc_type, capacity, description, code))
#         conn.commit()

#         cur.execute("SELECT id, code, name, type, capacity, description FROM locations WHERE code = ?", (final_code,))
#         loc = dict(cur.fetchone())
#         return jsonify({'status': 'ok', 'location': loc}), 200
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to update location")
#         return jsonify({'status': 'error', 'message': 'Failed to update location'}), 500
#     finally:
#         conn.close()


# @app.route('/api/locations/<string:code>', methods=['DELETE'])
# def api_delete_location(code):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT id FROM locations WHERE code = ?", (code,))
#         if not cur.fetchone():
#             return jsonify({'status': 'error', 'message': 'Location not found'}), 404

#         cur.execute("SELECT COUNT(1) AS cnt FROM stock_ledger WHERE location_id = (SELECT id FROM locations WHERE code = ?)", (code,))
#         if cur.fetchone()['cnt'] > 0:
#             return jsonify({'status': 'error', 'message': 'Cannot delete a location with stock movements.'}), 400

#         cur.execute("DELETE FROM locations WHERE code = ?", (code,))
#         conn.commit()
#         return jsonify({'status': 'ok'}), 200
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to delete location")
#         return jsonify({'status': 'error', 'message': 'Failed to delete location'}), 500
#     finally:
#         conn.close()


# # -------------------------------------------------------------------
# # Debug / seed (debug mode only)
# # -------------------------------------------------------------------
# @app.route('/debug_db')
# def debug_db():
#     if not app.debug:
#         abort(403)
#     conn = get_conn()
#     out = {'db_path': DB_PATH}
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT COUNT(*) AS cnt FROM items")
#         out['items_count'] = cur.fetchone()['cnt']
#         cur.execute("SELECT sku, name, unit, category, on_hand, reorder_level FROM items ORDER BY sku LIMIT 20")
#         out['sample_items'] = [dict(r) for r in cur.fetchall()]
#     except Exception as e:
#         out['error'] = str(e)
#     finally:
#         conn.close()
#     return app.response_class(response=json.dumps(out, default=str, indent=2), mimetype='application/json')


# if __name__ == '__main__':
#     app.run(host='0.0.0.0', port=int(os.getenv('PORT', 5000)), debug=True)















# import os
# import io
# import csv
# import json
# import logging
# import smtplib
# import threading
# from datetime import datetime
# from email.message import EmailMessage

# from flask import (
#     Flask, render_template, request, jsonify, redirect, url_for,
#     flash, session, make_response, current_app, abort
# )
# from dotenv import load_dotenv
# from flask_wtf import CSRFProtect
# from flask_wtf.csrf import CSRFError, generate_csrf
# from flask_session import Session

# from reportlab.lib.pagesizes import A4
# from reportlab.pdfgen import canvas

# import sqlite3

# # -------------------------------------------------------------------
# # App setup
# # -------------------------------------------------------------------
# load_dotenv()

# app = Flask(__name__, template_folder='templates', static_folder='static')
# app.logger.setLevel(logging.DEBUG)

# app.secret_key = os.getenv('FLASK_SECRET', 'devsecret')
# app.config.update({
#     'SESSION_TYPE': 'filesystem',
#     'SESSION_COOKIE_HTTPONLY': True,
#     'SESSION_COOKIE_SAMESITE': 'Lax',
#     'SESSION_COOKIE_SECURE': False,
# })

# Session(app)
# csrf = CSRFProtect(app)

# app.jinja_env.globals['generate_csrf'] = generate_csrf


# @app.context_processor
# def expose_helpers():
#     def endpoint_exists(name):
#         return name in current_app.view_functions
#     return {'endpoint_exists': endpoint_exists}


# @app.errorhandler(CSRFError)
# def handle_csrf(e):
#     app.logger.warning(
#         "CSRFError: %s; headers=%s; body=%s",
#         e.description, dict(request.headers), request.get_data(as_text=True)
#     )
#     return jsonify({'status': 'error', 'message': 'CSRF token missing or invalid'}), 400


# # -------------------------------------------------------------------
# # Config
# # -------------------------------------------------------------------
# DB_PATH = os.getenv('SQLITE_PATH', os.path.join(os.getcwd(), 'busia_wms.sqlite3'))
# LOW_STOCK_THRESHOLD = int(os.getenv('LOW_STOCK_THRESHOLD', 10))

# DEFAULT_UNITS = ['pcs', 'bag', 'bottle', 'pack', 'jerrycan']
# DEFAULT_CATEGORIES = ['Food', 'NFI', 'Health', 'Beverages', 'General']

# MAIL_HOST = os.getenv('BUSIA_SMTP_HOST') or os.getenv('MAIL_HOST')
# MAIL_PORT = int(os.getenv('BUSIA_SMTP_PORT', os.getenv('MAIL_PORT', 587)))
# MAIL_USER = os.getenv('BUSIA_SMTP_USER') or os.getenv('MAIL_USER')
# MAIL_PASS = os.getenv('BUSIA_SMTP_PASS') or os.getenv('MAIL_PASS')
# MAIL_FROM = os.getenv('BUSIA_EMAIL_FROM') or os.getenv('MAIL_FROM') or MAIL_USER or 'no-reply@example.com'
# MAIL_FROM_NAME = os.getenv('BUSIA_EMAIL_FROM_NAME', 'Busia WMS')
# MAIL_USE_TLS = os.getenv('BUSIA_SMTP_TLS', '1') not in ('0', 'false', 'False')

# BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# UPLOAD_DIR = os.path.join(BASE_DIR, 'generated_docs')
# os.makedirs(UPLOAD_DIR, exist_ok=True)


# # -------------------------------------------------------------------
# # DB helpers
# # -------------------------------------------------------------------
# def get_conn():
#     conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES)
#     conn.row_factory = sqlite3.Row
#     conn.execute("PRAGMA foreign_keys = ON;")
#     return conn


# def init_db():
#     ddl = """
#     PRAGMA foreign_keys = ON;

#     CREATE TABLE IF NOT EXISTS sequences (
#       name TEXT PRIMARY KEY,
#       last INTEGER NOT NULL DEFAULT 0
#     );

#     CREATE TABLE IF NOT EXISTS items (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       sku TEXT NOT NULL UNIQUE,
#       name TEXT NOT NULL,
#       unit TEXT DEFAULT 'pcs',
#       category TEXT,
#       on_hand INTEGER DEFAULT 0,
#       reorder_level INTEGER DEFAULT 0,
#       price REAL DEFAULT NULL,
#       carton_price REAL DEFAULT NULL,
#       description TEXT,
#       created_at DATETIME DEFAULT (datetime('now')),
#       updated_at DATETIME DEFAULT (datetime('now'))
#     );

#     CREATE TABLE IF NOT EXISTS locations (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       code TEXT UNIQUE,
#       name TEXT NOT NULL,
#       type TEXT,
#       capacity INTEGER DEFAULT NULL,
#       description TEXT,
#       notes TEXT,
#       created_at DATETIME DEFAULT (datetime('now')),
#       updated_at DATETIME DEFAULT (datetime('now'))
#     );

#     CREATE TABLE IF NOT EXISTS suppliers (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       code TEXT UNIQUE,
#       name TEXT NOT NULL,
#       contact_name TEXT,
#       phone TEXT,
#       email TEXT,
#       address TEXT,
#       notes TEXT,
#       created_at DATETIME DEFAULT (datetime('now'))
#     );

#     CREATE TABLE IF NOT EXISTS users (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       username TEXT NOT NULL UNIQUE,
#       full_name TEXT,
#       email TEXT,
#       password_hash TEXT,
#       role TEXT DEFAULT 'user',
#       is_active INTEGER DEFAULT 1,
#       created_at DATETIME DEFAULT (datetime('now'))
#     );

#     -- Goods Receipt Note header. grn_no / order_ref are generated on confirm,
#     -- not on page load, so re-opening the page doesn't burn sequence numbers.
#     CREATE TABLE IF NOT EXISTS receipts (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       receipt_no TEXT NOT NULL UNIQUE,
#       grn_no TEXT DEFAULT NULL,
#       order_ref TEXT DEFAULT NULL,
#       supplier TEXT DEFAULT NULL,
#       supplier_email TEXT DEFAULT NULL,
#       po_no TEXT DEFAULT NULL,
#       condition_status TEXT DEFAULT NULL,
#       condition_notes TEXT DEFAULT NULL,
#       received_by TEXT DEFAULT NULL,
#       confirmed INTEGER DEFAULT 0,
#       confirmed_at DATETIME DEFAULT NULL,
#       document_path TEXT DEFAULT NULL,
#       email_sent INTEGER DEFAULT 0,
#       email_error TEXT DEFAULT NULL,
#       created_at DATETIME DEFAULT (datetime('now'))
#     );

#     CREATE TABLE IF NOT EXISTS receipt_lines (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       receipt_id INTEGER NOT NULL,
#       sku TEXT NOT NULL,
#       qty REAL NOT NULL,
#       unit TEXT DEFAULT 'pcs',
#       location TEXT DEFAULT NULL,
#       batch_id TEXT DEFAULT NULL,
#       expiry TEXT DEFAULT NULL,
#       created_at DATETIME DEFAULT (datetime('now')),
#       FOREIGN KEY (receipt_id) REFERENCES receipts(id) ON DELETE CASCADE
#     );

#     CREATE TABLE IF NOT EXISTS deliveries (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       delivery_no TEXT NOT NULL UNIQUE,
#       order_ref TEXT DEFAULT NULL,
#       recipient TEXT DEFAULT NULL,
#       address TEXT,
#       vehicle_reg TEXT,
#       driver_name TEXT,
#       remarks TEXT,
#       created_by TEXT DEFAULT NULL,
#       created_at DATETIME DEFAULT (datetime('now')),
#       updated_at DATETIME DEFAULT (datetime('now'))
#     );

#     CREATE TABLE IF NOT EXISTS stock_ledger (
#       id INTEGER PRIMARY KEY AUTOINCREMENT,
#       sku TEXT DEFAULT NULL,
#       item_sku TEXT DEFAULT NULL,
#       qty REAL NOT NULL,
#       txn_type TEXT NOT NULL,
#       location_id INTEGER DEFAULT NULL,
#       from_location_id INTEGER DEFAULT NULL,
#       to_location_id INTEGER DEFAULT NULL,
#       reference TEXT DEFAULT NULL,
#       batch_no TEXT DEFAULT NULL,
#       created_by TEXT DEFAULT NULL,
#       when_ts DATETIME DEFAULT (datetime('now')),
#       notes TEXT,
#       FOREIGN KEY (from_location_id) REFERENCES locations(id) ON DELETE SET NULL,
#       FOREIGN KEY (to_location_id) REFERENCES locations(id) ON DELETE SET NULL
#     );
#     """
#     conn = get_conn()
#     try:
#         conn.executescript(ddl)
#         conn.commit()
#     finally:
#         conn.close()


# init_db()


# # -------------------------------------------------------------------
# # Sequence-based GRN / Order Ref generators
# # -------------------------------------------------------------------
# def next_sequence(name):
#     """Atomically bump and return the next integer in a named sequence."""
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("BEGIN IMMEDIATE")
#         cur.execute("SELECT last FROM sequences WHERE name = ?", (name,))
#         row = cur.fetchone()
#         if row is None:
#             val = 1
#             cur.execute("INSERT INTO sequences (name, last) VALUES (?, ?)", (name, val))
#         else:
#             val = int(row['last']) + 1
#             cur.execute("UPDATE sequences SET last = ? WHERE name = ?", (val, name))
#         conn.commit()
#         return val
#     finally:
#         conn.close()


# def generate_grn_no():
#     seq = next_sequence('grn')
#     return f"GRN-{datetime.utcnow().strftime('%Y%m%d')}-{seq:04d}"


# def generate_order_ref():
#     seq = next_sequence('order_ref')
#     return f"ORD-{datetime.utcnow().strftime('%Y%m%d')}-{seq:04d}"


# # -------------------------------------------------------------------
# # PDF generation
# # -------------------------------------------------------------------
# def generate_pdf_for_receipt(grn_no, order_ref, supplier, supplier_email, condition, condition_notes, lines):
#     filename = f"{grn_no}.pdf"
#     path = os.path.join(UPLOAD_DIR, filename)
#     c = canvas.Canvas(path, pagesize=A4)

#     c.setFont("Helvetica-Bold", 14)
#     c.drawString(40, 800, f"Goods Received Note {grn_no}")

#     c.setFont("Helvetica", 10)
#     c.drawString(40, 782, f"Date: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
#     c.drawString(40, 767, f"Order Ref: {order_ref or ''}")
#     c.drawString(40, 752, f"Supplier: {supplier or ''}")
#     c.drawString(40, 737, f"Supplier Email: {supplier_email or ''}")
#     c.drawString(40, 722, f"Condition: {condition or 'good'}")
#     if condition_notes:
#         c.drawString(40, 707, f"Notes: {condition_notes[:90]}")

#     y = 680
#     c.setFont("Helvetica-Bold", 10)
#     c.drawString(40, y, "SKU")
#     c.drawString(220, y, "Qty")
#     c.drawString(280, y, "Unit")
#     c.drawString(340, y, "Location")
#     c.drawString(440, y, "Batch")
#     c.setFont("Helvetica", 10)
#     y -= 18

#     for ln in lines:
#         c.drawString(40, y, str(ln.get('sku', '')))
#         c.drawString(220, y, str(ln.get('qty', '')))
#         c.drawString(280, y, str(ln.get('unit', '') or ''))
#         c.drawString(340, y, str(ln.get('location', '') or ''))
#         c.drawString(440, y, str(ln.get('batch_id', '') or ''))
#         y -= 16
#         if y < 60:
#             c.showPage()
#             y = 800

#     c.showPage()
#     c.save()
#     return path


# # -------------------------------------------------------------------
# # Email
# # -------------------------------------------------------------------
# def send_receipt_email(to_email, grn_no, order_ref, pdf_path, receipt_id):
#     """Send the receipt PDF to the supplier and record success/failure on the receipt row."""
#     def _send():
#         error = None
#         try:
#             if not MAIL_HOST:
#                 raise RuntimeError("Mail server is not configured (BUSIA_SMTP_HOST missing)")

#             msg = EmailMessage()
#             msg['Subject'] = f"Goods Received Confirmation {grn_no}"
#             msg['From'] = f"{MAIL_FROM_NAME} <{MAIL_FROM}>"
#             msg['To'] = to_email
#             msg.set_content(
#                 f"Dear Supplier,\n\n"
#                 f"We confirm receipt of goods for GRN {grn_no} (Order {order_ref}).\n"
#                 f"Please find the goods received note attached for your records.\n\n"
#                 f"Regards,\n{MAIL_FROM_NAME}"
#             )
#             with open(pdf_path, 'rb') as f:
#                 msg.add_attachment(
#                     f.read(), maintype='application', subtype='pdf',
#                     filename=os.path.basename(pdf_path)
#                 )

#             if MAIL_USE_TLS:
#                 s = smtplib.SMTP(MAIL_HOST, MAIL_PORT, timeout=20)
#                 s.starttls()
#             else:
#                 s = smtplib.SMTP_SSL(MAIL_HOST, MAIL_PORT, timeout=20)
#             if MAIL_USER:
#                 s.login(MAIL_USER, MAIL_PASS)
#             s.send_message(msg)
#             s.quit()
#         except Exception as exc:
#             error = str(exc)
#             app.logger.exception("Failed to email receipt %s to %s", grn_no, to_email)

#         conn = get_conn()
#         try:
#             conn.execute(
#                 "UPDATE receipts SET email_sent = ?, email_error = ? WHERE id = ?",
#                 (0 if error else 1, error, receipt_id)
#             )
#             conn.commit()
#         finally:
#             conn.close()

#     threading.Thread(target=_send, daemon=True).start()


# # -------------------------------------------------------------------
# # Dashboard / index
# # -------------------------------------------------------------------
# @app.route('/')
# def index():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             SELECT sku, name, unit, category,
#                    COALESCE(on_hand, 0) AS on_hand,
#                    COALESCE(reorder_level, ?) AS reorder_level
#             FROM items
#             ORDER BY name ASC
#         """, (LOW_STOCK_THRESHOLD,))
#         items = [dict(r) for r in cur.fetchall()]

#         cur.execute("""
#             SELECT when_ts AS `when`, sku, qty, txn_type
#             FROM stock_ledger
#             ORDER BY when_ts DESC
#             LIMIT 5
#         """)
#         recent_movements = [dict(r) for r in cur.fetchall()]
#     except Exception:
#         app.logger.exception("index() failed")
#         items, recent_movements = [], []
#     finally:
#         conn.close()

#     low_alerts = [it for it in items if it['on_hand'] <= it['reorder_level']]
#     stats = {
#         'active_skus': len(items),
#         'units_on_hand': sum(it['on_hand'] for it in items),
#         'recent_movements': len(recent_movements),
#     }

#     return render_template(
#         'index.html', items=items, user=session.get('username'),
#         low_alerts=low_alerts, recent_movements=recent_movements,
#         stats=stats, now=datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')
#     )


# @app.route('/api/dashboard', methods=['GET'])
# def api_dashboard():
#     conn = get_conn()
#     payload = {'active_skus': 0, 'units_on_hand': 0, 'low_stock_alerts': 0,
#                'reorder_alerts': [], 'recent_movements': []}
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT COUNT(DISTINCT sku) AS n FROM items")
#         payload['active_skus'] = cur.fetchone()['n']

#         cur.execute("SELECT COALESCE(SUM(on_hand),0) AS n FROM items")
#         payload['units_on_hand'] = cur.fetchone()['n']

#         cur.execute("""
#             SELECT sku, name, unit, category, on_hand,
#                    COALESCE(reorder_level, ?) AS reorder_level
#             FROM items
#             WHERE on_hand <= COALESCE(reorder_level, ?)
#             ORDER BY (COALESCE(reorder_level, ?) - on_hand) DESC
#             LIMIT 10
#         """, (LOW_STOCK_THRESHOLD, LOW_STOCK_THRESHOLD, LOW_STOCK_THRESHOLD))
#         alerts = [dict(r) for r in cur.fetchall()]
#         payload['reorder_alerts'] = alerts
#         payload['low_stock_alerts'] = len(alerts)

#         cur.execute("""
#             SELECT when_ts AS ts, sku, qty, txn_type, created_by AS user
#             FROM stock_ledger ORDER BY when_ts DESC LIMIT 10
#         """)
#         payload['recent_movements'] = [dict(r) for r in cur.fetchall()]
#         return jsonify(payload), 200
#     except Exception:
#         app.logger.exception("api_dashboard failed")
#         return jsonify({'status': 'error', 'message': 'Server error fetching dashboard',
#                          'reorder_alerts': [], 'recent_movements': []}), 500
#     finally:
#         conn.close()


# # -------------------------------------------------------------------
# # Items
# # -------------------------------------------------------------------
# def parse_reorder_level(val):
#     if val in (None, ''):
#         return None
#     try:
#         return int(val)
#     except (TypeError, ValueError):
#         return None


# @app.route('/items')
# def items():
#     selected_category = (request.args.get('category') or '').strip() or None
#     q = (request.args.get('q') or '').strip() or None

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         sql = """
#             SELECT sku, name, unit, category, COALESCE(on_hand,0) AS on_hand,
#                    COALESCE(reorder_level, ?) AS reorder_level
#             FROM items
#         """
#         params = [LOW_STOCK_THRESHOLD]
#         clauses = []
#         if selected_category:
#             clauses.append("category = ?")
#             params.append(selected_category)
#         if q:
#             clauses.append("(sku LIKE ? OR name LIKE ?)")
#             params += [f"%{q}%", f"%{q}%"]
#         if clauses:
#             sql += " WHERE " + " AND ".join(clauses)
#         sql += " ORDER BY name ASC"

#         cur.execute(sql, params)
#         item_rows = [dict(r) for r in cur.fetchall()]

#         low_alerts = [it for it in item_rows if it['on_hand'] <= it['reorder_level']]

#         cur.execute("""
#             SELECT when_ts AS `when`, sku, qty, txn_type
#             FROM stock_ledger ORDER BY when_ts DESC LIMIT 10
#         """)
#         recent_movements = [dict(r) for r in cur.fetchall()]

#         cur.execute("""
#             SELECT category, COUNT(1) AS cnt FROM items
#             WHERE category IS NOT NULL AND category != ''
#             GROUP BY category ORDER BY category ASC
#         """)
#         cat_rows = cur.fetchall()
#         categories = [{'name': r['category'], 'count': r['cnt']} for r in cat_rows] \
#             or [{'name': c, 'count': ''} for c in DEFAULT_CATEGORIES]

#         stats = {
#             'active_skus': len(item_rows),
#             'units_on_hand': sum(it['on_hand'] for it in item_rows),
#             'recent_movements': len(recent_movements),
#         }
#     except Exception:
#         app.logger.exception("Failed to load items dashboard")
#         item_rows, low_alerts, recent_movements = [], [], []
#         categories = [{'name': c, 'count': ''} for c in DEFAULT_CATEGORIES]
#         stats = {'active_skus': 0, 'units_on_hand': 0, 'recent_movements': 0}
#     finally:
#         conn.close()

#     return render_template(
#         'items.html', items=item_rows, low_alerts=low_alerts, stats=stats,
#         recent_movements=recent_movements, units=DEFAULT_UNITS, categories=categories,
#         selected_category=selected_category, user=session.get('username')
#     )


# @app.route('/export_items')
# def export_items():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             SELECT sku, name, unit, category, COALESCE(on_hand,0) AS on_hand,
#                    COALESCE(reorder_level, ?) AS reorder_level
#             FROM items ORDER BY name ASC
#         """, (LOW_STOCK_THRESHOLD,))
#         rows = cur.fetchall()

#         si = io.StringIO()
#         writer = csv.writer(si)
#         writer.writerow(['SKU', 'Name', 'Unit', 'Category', 'On hand', 'Reorder level'])
#         for r in rows:
#             writer.writerow([r['sku'], r['name'], r['unit'], r['category'], r['on_hand'], r['reorder_level']])

#         output = make_response(si.getvalue())
#         output.headers["Content-Disposition"] = "attachment; filename=items.csv"
#         output.headers["Content-type"] = "text/csv"
#         return output
#     except Exception:
#         app.logger.exception("Failed to export items")
#         return redirect(url_for('items'))
#     finally:
#         conn.close()


# @app.route('/api/items', methods=['POST'])
# def api_create_item():
#     data = request.get_json(silent=True) or request.form.to_dict()
#     if not data:
#         return jsonify({'status': 'error', 'message': 'Invalid or empty payload'}), 400

#     sku = (data.get('sku') or '').strip()
#     name = (data.get('name') or '').strip()
#     unit = (data.get('unit') or '').strip() or 'pcs'
#     category = (data.get('category') or '').strip()
#     reorder_level = parse_reorder_level(data.get('reorder_level'))

#     if not sku or not name:
#         return jsonify({'status': 'error', 'message': 'SKU and name are required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT COUNT(1) AS cnt FROM items WHERE sku = ?", (sku,))
#         if cur.fetchone()['cnt'] > 0:
#             return jsonify({'status': 'error', 'message': 'SKU already exists'}), 400

#         cur.execute("""
#             INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
#             VALUES (?, ?, ?, ?, 0, ?, datetime('now'), datetime('now'))
#         """, (sku, name, unit, category, reorder_level))
#         conn.commit()

#         return jsonify({'status': 'ok', 'item': {
#             'sku': sku, 'name': name, 'unit': unit, 'category': category,
#             'on_hand': 0, 'reorder_level': reorder_level if reorder_level is not None else LOW_STOCK_THRESHOLD
#         }}), 200
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create item")
#         return jsonify({'status': 'error', 'message': 'Server error creating item'}), 500
#     finally:
#         conn.close()


# @app.route('/create_item', methods=['POST'])
# def create_item():
#     sku = (request.form.get('sku') or '').strip()
#     name = (request.form.get('name') or '').strip()
#     unit = (request.form.get('unit_final') or request.form.get('unit_select') or 'pcs').strip()
#     category = (request.form.get('category_final') or request.form.get('category_select') or '').strip()
#     reorder_level = parse_reorder_level(request.form.get('reorder_level'))

#     if not sku or not name:
#         flash('SKU and Name are required.', 'danger')
#         return redirect(url_for('items'))

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT COUNT(1) AS cnt FROM items WHERE sku = ?", (sku,))
#         if cur.fetchone()['cnt'] > 0:
#             flash('SKU already exists.', 'danger')
#             return redirect(url_for('items'))

#         cur.execute("""
#             INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
#             VALUES (?, ?, ?, ?, 0, ?, datetime('now'), datetime('now'))
#         """, (sku, name, unit, category, reorder_level))
#         conn.commit()
#         flash(f'Item {sku} created.', 'success')
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create item (form)")
#         flash('Server error while creating item.', 'danger')
#     finally:
#         conn.close()

#     return redirect(url_for('items'))


# @app.route('/item/<sku>')
# def item_detail(sku):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             SELECT sku, name, unit, category, COALESCE(on_hand,0) AS on_hand,
#                    COALESCE(reorder_level, ?) AS reorder_level
#             FROM items WHERE sku = ?
#         """, (LOW_STOCK_THRESHOLD, sku))
#         item = cur.fetchone()

#         cur.execute("""
#             SELECT when_ts AS `when`, qty, txn_type, location_id
#             FROM stock_ledger WHERE sku = ? ORDER BY when_ts DESC LIMIT 10
#         """, (sku,))
#         movements = cur.fetchall()
#     except Exception:
#         app.logger.exception("Failed to load item detail")
#         item, movements = None, []
#     finally:
#         conn.close()

#     return render_template('item_detail.html', sku=sku, item=item, movements=movements, user=session.get('username'))


# @app.route('/item/<sku>/adjust', methods=['GET', 'POST'])
# def adjust_stock(sku):
#     if request.method == 'GET':
#         return render_template('adjust_stock.html', sku=sku, user=session.get('username'))

#     data = request.get_json(silent=True) or {}
#     qty = float(data.get('qty', 0) or 0)
#     txn_type = data.get('txn_type', 'adjust')
#     location = data.get('location') or None
#     note = data.get('note') or None

#     if qty == 0:
#         return jsonify({'status': 'error', 'message': 'Quantity required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, reference, notes, created_by, when_ts)
#             VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
#         """, (sku, sku, qty, txn_type, location, note, session.get('username', 'system')))
#         cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) + ?, updated_at = datetime('now') WHERE sku = ?", (qty, sku))
#         conn.commit()
#         return jsonify({'status': 'ok'})
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to adjust stock")
#         return jsonify({'status': 'error', 'message': 'Failed to adjust stock'}), 500
#     finally:
#         conn.close()


# # -------------------------------------------------------------------
# # Receive goods (GRN) — auto GRN/order ref + PDF + email on confirm
# # -------------------------------------------------------------------
# @app.route('/receive', methods=['GET'])
# def receive():
#     conn = get_conn()
#     items_list, locations_list, receipt = [], [], None
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
#         items_list = [dict(r) for r in cur.fetchall()]

#         cur.execute("SELECT name FROM locations ORDER BY name ASC")
#         locations_list = [r['name'] for r in cur.fetchall()]

#         receipt_id = request.args.get('id')
#         if receipt_id:
#             cur.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
#             row = cur.fetchone()
#             if row:
#                 receipt = dict(row)

#         if not receipt:
#             receipt_no = f"RCPT-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
#             cur.execute(
#                 "INSERT INTO receipts (receipt_no, created_at) VALUES (?, datetime('now'))",
#                 (receipt_no,)
#             )
#             conn.commit()
#             receipt = {'id': cur.lastrowid, 'receipt_no': receipt_no}
#     except Exception:
#         app.logger.exception("Failed to load receive page data")
#         receipt = receipt or {'id': ''}
#     finally:
#         conn.close()

#     return render_template(
#         'receive.html', items=items_list, locations=locations_list,
#         user=session.get('username'), receipt=receipt, csrf_token=generate_csrf()
#     )


# @app.route('/api/receive', methods=['POST'])
# def api_receive():
#     """
#     Confirms a GRN in one shot:
#       1. auto-generates grn_no / order_ref if not already set on the receipt
#       2. saves the received lines
#       3. updates item on_hand + writes stock_ledger entries
#       4. generates the GRN PDF
#       5. emails the PDF to the supplier (async, only if condition == 'good')
#     """
#     data = request.get_json(silent=True) or {}

#     supplier = (data.get('supplier') or '').strip()
#     supplier_email = (data.get('supplier_email') or '').strip()
#     po_ref = (data.get('po_ref') or '').strip()
#     condition = (data.get('condition') or 'good').strip().lower()
#     condition_notes = (data.get('condition_notes') or '').strip()
#     confirmed_by = (data.get('confirmed_by') or session.get('username') or 'web').strip()
#     lines = data.get('lines') or []

#     if not supplier:
#         return jsonify({'status': 'error', 'message': 'Supplier is required'}), 400
#     if not supplier_email:
#         return jsonify({'status': 'error', 'message': 'Supplier email is required'}), 400
#     if not lines or not any(l.get('sku') and float(l.get('qty', 0) or 0) > 0 for l in lines):
#         return jsonify({'status': 'error', 'message': 'At least one valid line is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()

#         # find or create the receipt header
#         receipt_id = data.get('receipt_id') or None
#         if receipt_id:
#             cur.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
#             hdr = cur.fetchone()
#             if not hdr:
#                 receipt_id = None
#         if not receipt_id:
#             receipt_no = f"RCPT-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
#             cur.execute("INSERT INTO receipts (receipt_no, created_at) VALUES (?, datetime('now'))", (receipt_no,))
#             receipt_id = cur.lastrowid
#             cur.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
#             hdr = cur.fetchone()

#         grn_no = hdr['grn_no'] or generate_grn_no()
#         order_ref = hdr['order_ref'] or po_ref or generate_order_ref()

#         # insert lines + update stock
#         clean_lines = []
#         for ln in lines:
#             sku = (ln.get('sku') or '').strip()
#             try:
#                 qty = float(ln.get('qty') or 0)
#             except (TypeError, ValueError):
#                 qty = 0
#             if not sku or qty <= 0:
#                 continue

#             unit = (ln.get('unit') or '').strip() or None
#             location = (ln.get('location') or '').strip() or None
#             batch_id = (ln.get('batch') or ln.get('batch_id') or '').strip() or None
#             expiry = (ln.get('expiry') or '').strip() or None

#             cur.execute("""
#                 INSERT INTO receipt_lines (receipt_id, sku, qty, unit, location, batch_id, expiry)
#                 VALUES (?, ?, ?, ?, ?, ?, ?)
#             """, (receipt_id, sku, qty, unit, location, batch_id, expiry))

#             cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) + ?, updated_at = datetime('now') WHERE sku = ?", (qty, sku))
#             if cur.rowcount == 0:
#                 cur.execute("""
#                     INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at, updated_at)
#                     VALUES (?, ?, ?, '', ?, NULL, datetime('now'), datetime('now'))
#                 """, (sku, sku, unit or 'pcs', qty))

#             cur.execute("""
#                 INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, reference, batch_no, created_by, when_ts, notes)
#                 VALUES (?, ?, ?, 'RECEIVE', ?, ?, ?, datetime('now'), ?)
#             """, (sku, sku, qty, grn_no, batch_id, confirmed_by, f"GRN {grn_no}"))

#             clean_lines.append({'sku': sku, 'qty': qty, 'unit': unit, 'location': location, 'batch_id': batch_id})

#         # finalize header
#         cur.execute("""
#             UPDATE receipts
#             SET grn_no = ?, order_ref = ?, supplier = ?, supplier_email = ?, po_no = ?,
#                 condition_status = ?, condition_notes = ?, received_by = ?,
#                 confirmed = 1, confirmed_at = datetime('now')
#             WHERE id = ?
#         """, (grn_no, order_ref, supplier, supplier_email, po_ref,
#               condition, condition_notes, confirmed_by, receipt_id))
#         conn.commit()

#         # generate the PDF
#         pdf_path = None
#         try:
#             pdf_path = generate_pdf_for_receipt(
#                 grn_no, order_ref, supplier, supplier_email, condition, condition_notes, clean_lines
#             )
#             cur.execute("UPDATE receipts SET document_path = ? WHERE id = ?", (pdf_path, receipt_id))
#             conn.commit()
#         except Exception:
#             app.logger.exception("PDF generation failed for receipt %s", receipt_id)

#         # email the supplier — only when goods were confirmed in good condition
#         emailed = False
#         if pdf_path and condition == 'good':
#             send_receipt_email(supplier_email, grn_no, order_ref, pdf_path, receipt_id)
#             emailed = True

#         return jsonify({
#             'status': 'ok',
#             'receipt_id': receipt_id,
#             'grn_no': grn_no,
#             'order_ref': order_ref,
#             'pdf_generated': bool(pdf_path),
#             'email_queued': emailed,
#         }), 200

#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to process GRN")
#         return jsonify({'status': 'error', 'message': 'Failed to process GRN'}), 500
#     finally:
#         conn.close()


# @app.route('/receive/<int:receipt_id>/pdf')
# def download_receipt_pdf(receipt_id):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT document_path, grn_no FROM receipts WHERE id = ?", (receipt_id,))
#         row = cur.fetchone()
#     finally:
#         conn.close()

#     if not row or not row['document_path'] or not os.path.exists(row['document_path']):
#         abort(404)

#     from flask import send_file
#     return send_file(row['document_path'], as_attachment=False,
#                       download_name=f"{row['grn_no'] or receipt_id}.pdf")




# @app.route('/api/receive/confirm', methods=['POST'])
# def api_receive_confirm():
#     """
#     Confirm an existing receipt (receipt_id) and generate the GRN PDF.
#     Expects JSON: { "receipt_id": 123, "confirmed_by": "username" }
#     """
#     app.logger.debug("Incoming /api/receive/confirm headers: %s", dict(request.headers))
#     app.logger.debug("Incoming /api/receive/confirm raw body: %s", request.get_data(as_text=True))

#     data = request.get_json(silent=True) or {}
#     receipt_id = data.get('receipt_id')
#     confirmed_by = data.get('confirmed_by') or session.get('username') or 'web'

#     if not receipt_id:
#         return jsonify({'status': 'error', 'message': 'receipt_id is required'}), 400

#     conn = None
#     cur = None
#     try:
#         conn = get_conn()
#         cur = conn.cursor()

#         # load receipt header
#         cur.execute("SELECT id, receipt_no, grn_no, order_ref, supplier_email, confirmed FROM receipts WHERE id = ?", (receipt_id,))
#         hdr = cur.fetchone()
#         if not hdr:
#             return jsonify({'status': 'error', 'message': 'Receipt not found'}), 404

#         # sqlite3.Row does not support .get(); use indexing with fallback
#         def row_val(row, key, default=None):
#             try:
#                 v = row[key]
#                 return v if v is not None else default
#             except Exception:
#                 return default

#         confirmed_flag = row_val(hdr, 'confirmed', 0)
#         if confirmed_flag:
#             return jsonify({'status': 'error', 'message': 'Receipt already confirmed'}), 400

#         # ensure grn_no exists
#         grn_no = row_val(hdr, 'grn_no')
#         if not grn_no:
#             grn_no = f"GRN-{datetime.utcnow().strftime('%Y%m%d')}-{int(datetime.utcnow().timestamp())}"
#             cur.execute("UPDATE receipts SET grn_no = ? WHERE id = ?", (grn_no, receipt_id))

#         # ensure order_ref exists
#         order_ref = row_val(hdr, 'order_ref')
#         if not order_ref:
#             order_ref = f"ORD-{int(datetime.utcnow().timestamp())}"
#             cur.execute("UPDATE receipts SET order_ref = ? WHERE id = ?", (order_ref, receipt_id))

#         # load lines from DB; fallback to any lines provided in request
#         try:
#             cur.execute("SELECT sku, qty, unit, location, batch_id, expiry FROM receipt_lines WHERE receipt_id = ?", (receipt_id,))
#             rows = cur.fetchall() or []
#             if rows:
#                 pdf_lines = [{'sku': r['sku'], 'qty': r['qty'], 'unit': r.get('unit') if isinstance(r, dict) else r['unit'],
#                               'location': r.get('location') if isinstance(r, dict) else r['location'],
#                               'batch_id': r.get('batch_id') if isinstance(r, dict) else r['batch_id'],
#                               'expiry': r.get('expiry') if isinstance(r, dict) else r['expiry']} for r in rows]
#             else:
#                 pdf_lines = data.get('lines') or []
#         except Exception:
#             pdf_lines = data.get('lines') or []

#         # mark confirmed
#         cur.execute("UPDATE receipts SET confirmed = 1, confirmed_at = datetime('now'), received_by = ? WHERE id = ?",
#                     (confirmed_by, receipt_id))
#         conn.commit()

#         # generate PDF from persisted rows (or fallback)
#         try:
#             supplier_email = row_val(hdr, 'supplier_email') or data.get('supplier_email') or None
#             pdf_path = generate_pdf_for_receipt(grn_no, order_ref, supplier_email, pdf_lines)
#             app.logger.info("PDF generated at: %s", pdf_path)
#             try:
#                 cur.execute("UPDATE receipts SET document_path = ? WHERE id = ?", (pdf_path, receipt_id))
#                 conn.commit()
#             except Exception:
#                 app.logger.exception("Failed to update receipts.document_path for %s", receipt_id)
#         except Exception:
#             app.logger.exception("PDF generation failed for receipt %s", receipt_id)
#             pdf_path = None

#         return jsonify({
#             'status': 'ok',
#             'receipt_id': receipt_id,
#             'grn_no': grn_no,
#             'order_ref': order_ref,
#             'document_path': pdf_path
#         }), 200

#     except Exception:
#         if conn:
#             try:
#                 conn.rollback()
#             except Exception:
#                 pass
#         app.logger.exception("Failed to confirm receipt %s", receipt_id)
#         return jsonify({'status': 'error', 'message': 'Failed to confirm receipt'}), 500
#     finally:
#         try:
#             if cur: cur.close()
#         except Exception:
#             pass
#         try:
#             if conn: conn.close()
#         except Exception:
#             pass

# # -------------------------------------------------------------------
# # Issue goods
# # -------------------------------------------------------------------
# @app.route('/issue')
# def issue():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
#         items_list = [dict(r) for r in cur.fetchall()]
#         cur.execute("SELECT name FROM locations ORDER BY name ASC")
#         locations_list = [r['name'] for r in cur.fetchall()]
#     except Exception:
#         app.logger.exception("Failed to load issue page data")
#         items_list, locations_list = [], []
#     finally:
#         conn.close()

#     return render_template('issue.html', items=items_list, locations=locations_list, user=session.get('username'))


# @app.route('/api/issue', methods=['POST'])
# def api_issue():
#     data = request.get_json(silent=True) or {}
#     now = datetime.utcnow()
#     delivery_no = (data.get('delivery_no') or '').strip() or f"DN-{now.strftime('%Y%m%d%H%M%S')}"
#     order_ref = (data.get('order_ref') or '').strip() or f"PO-{now.strftime('%Y%m%d%H%M%S')}"
#     recipient = (data.get('recipient') or '').strip()
#     address = (data.get('address') or '').strip()
#     vehicle_reg = (data.get('vehicle_reg') or '').strip()
#     driver_name = (data.get('driver_name') or '').strip()
#     remarks = (data.get('remarks') or '').strip()
#     lines = data.get('lines') or []

#     if not recipient:
#         return jsonify({'status': 'error', 'message': 'Recipient name is required'}), 400
#     if not lines or not any(l.get('sku') and float(l.get('qty', 0) or 0) > 0 for l in lines):
#         return jsonify({'status': 'error', 'message': 'At least one valid line is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             INSERT INTO deliveries (delivery_no, order_ref, recipient, address, vehicle_reg, driver_name, remarks, created_by, created_at, updated_at)
#             VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))
#         """, (delivery_no, order_ref, recipient, address, vehicle_reg, driver_name, remarks, session.get('username', 'web')))

#         for ln in lines:
#             sku = (ln.get('sku') or '').strip()
#             try:
#                 qty = float(ln.get('qty') or 0)
#             except (TypeError, ValueError):
#                 qty = 0
#             if not sku or qty <= 0:
#                 continue
#             location = (ln.get('location') or '').strip() or None
#             batch_id = (ln.get('batch_id') or '').strip() or None

#             cur.execute("""
#                 INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, reference, batch_no, created_by, when_ts)
#                 VALUES (?, ?, ?, 'ISSUE', ?, ?, ?, datetime('now'))
#             """, (sku, sku, -abs(qty), delivery_no, batch_id, session.get('username', 'web')))
#             cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) - ?, updated_at = datetime('now') WHERE sku = ?", (abs(qty), sku))

#         conn.commit()
#         return jsonify({'status': 'ok', 'delivery_no': delivery_no, 'order_ref': order_ref})
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create issue")
#         return jsonify({'status': 'error', 'message': 'Failed to issue goods'}), 500
#     finally:
#         conn.close()


# # -------------------------------------------------------------------
# # Ledger
# # -------------------------------------------------------------------
# @app.route('/ledger')
# def ledger():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             SELECT when_ts AS created_at, txn_type AS movement_type, sku, qty, reference, created_by AS username
#             FROM stock_ledger ORDER BY when_ts DESC LIMIT 200
#         """)
#         rows = [dict(r) for r in cur.fetchall()]
#     except Exception:
#         app.logger.exception("Failed to load ledger")
#         rows = []
#     finally:
#         conn.close()
#     return render_template('ledger.html', rows=rows, user=session.get('username'))


# # -------------------------------------------------------------------
# # Locations
# # -------------------------------------------------------------------
# @app.route('/locations')
# def locations():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT id, code, name, type, capacity, description FROM locations ORDER BY name ASC")
#         rows = [dict(r) for r in cur.fetchall()]
#     except Exception:
#         app.logger.exception("Failed to load locations")
#         rows = []
#     finally:
#         conn.close()
#     return render_template('locations.html', locations=rows, user=session.get('username'))


# @app.route('/api/locations', methods=['POST'])
# def api_create_location():
#     data = request.get_json(silent=True) or {}
#     code = (data.get('code') or '').strip()
#     name = (data.get('name') or '').strip()
#     loc_type = (data.get('type') or '').strip() or 'Storage'
#     try:
#         capacity = int(data.get('capacity') or 0)
#     except (TypeError, ValueError):
#         capacity = 0
#     description = (data.get('description') or '').strip()

#     if not name:
#         return jsonify({'status': 'error', 'message': 'Name is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         if code:
#             cur.execute("SELECT COUNT(1) AS cnt FROM locations WHERE code = ?", (code,))
#             if cur.fetchone()['cnt'] > 0:
#                 return jsonify({'status': 'error', 'message': 'Location code already exists'}), 400
#         else:
#             prefix = ''.join(c for c in loc_type.upper() if c.isalnum())[:4] or 'LOC'
#             code = f"{prefix}-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"

#         cur.execute("""
#             INSERT INTO locations (code, name, type, capacity, description, created_at, updated_at)
#             VALUES (?, ?, ?, ?, ?, datetime('now'), datetime('now'))
#         """, (code, name, loc_type, capacity, description))
#         conn.commit()

#         cur.execute("SELECT id, code, name, type, capacity, description FROM locations WHERE code = ?", (code,))
#         loc = dict(cur.fetchone())
#         return jsonify({'status': 'ok', 'location': loc}), 201
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to create location")
#         return jsonify({'status': 'error', 'message': 'Failed to create location'}), 500
#     finally:
#         conn.close()


# @app.route('/export_locations')
# def export_locations():
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT code, name, type, capacity, description FROM locations ORDER BY name ASC")
#         rows = cur.fetchall()

#         si = io.StringIO()
#         writer = csv.writer(si)
#         writer.writerow(['Code', 'Name', 'Type', 'Capacity', 'Description'])
#         for r in rows:
#             writer.writerow([r['code'], r['name'], r['type'], r['capacity'], r['description']])

#         output = make_response(si.getvalue())
#         output.headers["Content-Disposition"] = "attachment; filename=locations.csv"
#         output.headers["Content-type"] = "text/csv"
#         return output
#     except Exception:
#         app.logger.exception("Failed to export locations")
#         return redirect(url_for('locations'))
#     finally:
#         conn.close()


# @app.route('/api/locations/<string:code>', methods=['PUT'])
# def api_update_location(code):
#     data = request.get_json(silent=True) or {}
#     new_code = (data.get('code') or '').strip()
#     name = (data.get('name') or '').strip()
#     loc_type = (data.get('type') or '').strip() or 'Storage'
#     try:
#         capacity = int(data.get('capacity') or 0)
#     except (TypeError, ValueError):
#         capacity = 0
#     description = (data.get('description') or '').strip()

#     if not name:
#         return jsonify({'status': 'error', 'message': 'Name is required'}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT id FROM locations WHERE code = ?", (code,))
#         if not cur.fetchone():
#             return jsonify({'status': 'error', 'message': 'Location not found'}), 404

#         final_code = new_code or code
#         if new_code and new_code != code:
#             cur.execute("SELECT COUNT(1) AS cnt FROM locations WHERE code = ?", (new_code,))
#             if cur.fetchone()['cnt'] > 0:
#                 return jsonify({'status': 'error', 'message': 'New code already exists'}), 400

#         cur.execute("""
#             UPDATE locations SET code = ?, name = ?, type = ?, capacity = ?, description = ?, updated_at = datetime('now')
#             WHERE code = ?
#         """, (final_code, name, loc_type, capacity, description, code))
#         conn.commit()

#         cur.execute("SELECT id, code, name, type, capacity, description FROM locations WHERE code = ?", (final_code,))
#         loc = dict(cur.fetchone())
#         return jsonify({'status': 'ok', 'location': loc}), 200
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to update location")
#         return jsonify({'status': 'error', 'message': 'Failed to update location'}), 500
#     finally:
#         conn.close()


# @app.route('/api/locations/<string:code>', methods=['DELETE'])
# def api_delete_location(code):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT id FROM locations WHERE code = ?", (code,))
#         if not cur.fetchone():
#             return jsonify({'status': 'error', 'message': 'Location not found'}), 404

#         cur.execute("SELECT COUNT(1) AS cnt FROM stock_ledger WHERE location_id = (SELECT id FROM locations WHERE code = ?)", (code,))
#         if cur.fetchone()['cnt'] > 0:
#             return jsonify({'status': 'error', 'message': 'Cannot delete a location with stock movements.'}), 400

#         cur.execute("DELETE FROM locations WHERE code = ?", (code,))
#         conn.commit()
#         return jsonify({'status': 'ok'}), 200
#     except Exception:
#         conn.rollback()
#         app.logger.exception("Failed to delete location")
#         return jsonify({'status': 'error', 'message': 'Failed to delete location'}), 500
#     finally:
#         conn.close()


# # -------------------------------------------------------------------
# # Debug / seed (debug mode only)
# # -------------------------------------------------------------------
# @app.route('/debug_db')
# def debug_db():
#     if not app.debug:
#         abort(403)
#     conn = get_conn()
#     out = {'db_path': DB_PATH}
#     try:
#         cur = conn.cursor()
#         cur.execute("SELECT COUNT(*) AS cnt FROM items")
#         out['items_count'] = cur.fetchone()['cnt']
#         cur.execute("SELECT sku, name, unit, category, on_hand, reorder_level FROM items ORDER BY sku LIMIT 20")
#         out['sample_items'] = [dict(r) for r in cur.fetchall()]
#     except Exception as e:
#         out['error'] = str(e)
#     finally:
#         conn.close()
#     return app.response_class(response=json.dumps(out, default=str, indent=2), mimetype='application/json')


# if __name__ == '__main__':
#     app.run(host='0.0.0.0', port=int(os.getenv('PORT', 5000)), debug=True)












# # import os
# # import csv
# # import io
# # from datetime import datetime
# # from flask import Flask, render_template, request, jsonify, redirect, url_for, session, send_file, make_response, abort
# # from dotenv import load_dotenv
# # from werkzeug.security import generate_password_hash, check_password_hash
# # from functools import wraps
# # from flask_wtf import CSRFProtect
# # from flask_wtf.csrf import CSRFError, generate_csrf
# # from flask_session import Session
# # import smtplib
# # from email.message import EmailMessage
# # from weasyprint import HTML
# # import io as _io
# # from flask_wtf.csrf import generate_csrf
# # # existing imports remain
# # # put this once in app.py after app = Flask(...)
# # from flask import current_app
# # import logging



# # # dropdown defaults used by templates and routes
# # DEFAULT_UNITS = ['pcs', 'bag', 'bottle', 'pack', 'jerrycan']
# # DEFAULT_CATEGORIES = ['Food', 'NFI', 'Health', 'Beverages', 'General']


# # load_dotenv()
# # app = Flask(__name__, template_folder='templates', static_folder='static')

# # app.jinja_env.globals['generate_csrf'] = generate_csrf




# # app.logger.setLevel(logging.DEBUG)


# # @app.context_processor
# # def expose_helpers():
# #     def endpoint_exists(name):
# #         return name in current_app.view_functions
# #     return {'endpoint_exists': endpoint_exists}


# # # helper for templates: check if an endpoint exists
# # def endpoint_exists(name):
# #     return name in app.view_functions
# # app.jinja_env.globals['endpoint_exists'] = endpoint_exists
# # app.jinja_env.globals['generate_csrf'] = generate_csrf


# # # stable secret for CSRF/session
# # app.secret_key = os.getenv('FLASK_SECRET', 'devsecret')

# # # Session & cookie settings for local development
# # app.config.update({
# #     'SESSION_TYPE': 'filesystem',
# #     'SESSION_COOKIE_HTTPONLY': True,
# #     'SESSION_COOKIE_SAMESITE': 'Lax',
# #     'SESSION_COOKIE_SECURE': False
# # })

# # # initialize server-side session and CSRF protection
# # Session(app)
# # csrf = CSRFProtect(app)





# # @app.errorhandler(CSRFError)
# # def handle_csrf(e):
# #     app.logger.warning("CSRFError: %s; headers=%s; body=%s",
# #                        e.description, dict(request.headers), request.get_data(as_text=True))
# #     return jsonify({'status':'error','message':'CSRF token missing or invalid'}), 400

# # from flask_wtf.csrf import CSRFError

# # @app.errorhandler(CSRFError)
# # def handle_csrf(e):
# #     app.logger.warning("CSRFError: %s; headers=%s; body=%s",
# #                        e.description, dict(request.headers), request.get_data(as_text=True))
# #     return jsonify({'status':'error','message':'CSRF token missing or invalid'}), 400


# # DB_CONFIG = {
# #     'user': os.getenv('DB_USER','root'),
# #     'password': os.getenv('DB_PASS',''),
# #     'host': os.getenv('DB_HOST','127.0.0.1'),
# #     'database': os.getenv('DB_NAME','busia_wms'),
# #     'autocommit': False
# # }

# # MAIL_HOST = os.getenv('MAIL_HOST')
# # MAIL_PORT = int(os.getenv('MAIL_PORT', 587))
# # MAIL_USER = os.getenv('MAIL_USER')
# # MAIL_PASS = os.getenv('MAIL_PASS')
# # MAIL_FROM = os.getenv('MAIL_FROM', MAIL_USER)
# # LOW_STOCK_THRESHOLD = int(os.getenv('LOW_STOCK_THRESHOLD', 10))

# # # --- SQLite configuration and helpers (replace MySQL parts) ---
# # import sqlite3

# # # Path to sqlite DB file (use env or default to project file)
# # DB_PATH = os.getenv('SQLITE_PATH', os.path.join(os.getcwd(), 'busia_wms.sqlite3'))

# # def get_conn():
# #     """
# #     Return a sqlite3.Connection with row_factory set to sqlite3.Row.
# #     Use detect_types so DATETIME fields are returned as strings (or parsed if needed).
# #     """
# #     conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES)
# #     conn.row_factory = sqlite3.Row
# #     # enable foreign keys
# #     conn.execute("PRAGMA foreign_keys = ON;")
# #     return conn

# # def init_db():
# #     """
# #     Create tables if they don't exist. Called once at startup.
# #     Note: stock_ledger.when_ts column added to match queries in your app.
# #     """
# #     ddl = """
# #     PRAGMA foreign_keys = ON;

# #     CREATE TABLE IF NOT EXISTS items (
# #       id INTEGER PRIMARY KEY AUTOINCREMENT,
# #       sku TEXT NOT NULL UNIQUE,
# #       name TEXT NOT NULL,
# #       unit TEXT DEFAULT 'pcs',
# #       category TEXT,
# #       reorder_level INTEGER DEFAULT 0,
# #       price REAL DEFAULT NULL,
# #       carton_price REAL DEFAULT NULL,
# #       description TEXT,
# #       created_at DATETIME DEFAULT (datetime('now')),
# #       updated_at DATETIME DEFAULT (datetime('now'))
# #     );

# #     CREATE TABLE IF NOT EXISTS locations (
# #       id INTEGER PRIMARY KEY AUTOINCREMENT,
# #       code TEXT UNIQUE,
# #       name TEXT NOT NULL,
# #       type TEXT,
# #       capacity INTEGER DEFAULT NULL,
# #       notes TEXT,
# #       created_at DATETIME DEFAULT (datetime('now')),
# #       updated_at DATETIME DEFAULT (datetime('now'))
# #     );

# #     CREATE TABLE IF NOT EXISTS suppliers (
# #       id INTEGER PRIMARY KEY AUTOINCREMENT,
# #       code TEXT UNIQUE,
# #       name TEXT NOT NULL,
# #       contact_name TEXT,
# #       phone TEXT,
# #       email TEXT,
# #       address TEXT,
# #       notes TEXT,
# #       created_at DATETIME DEFAULT (datetime('now'))
# #     );

# #     CREATE TABLE IF NOT EXISTS customers (
# #       id INTEGER PRIMARY KEY AUTOINCREMENT,
# #       code TEXT UNIQUE,
# #       name TEXT NOT NULL,
# #       contact_name TEXT,
# #       phone TEXT,
# #       email TEXT,
# #       address TEXT,
# #       notes TEXT,
# #       created_at DATETIME DEFAULT (datetime('now'))
# #     );

# #     CREATE TABLE IF NOT EXISTS users (
# #       id INTEGER PRIMARY KEY AUTOINCREMENT,
# #       username TEXT NOT NULL UNIQUE,
# #       full_name TEXT,
# #       email TEXT,
# #       password_hash TEXT,
# #       role TEXT DEFAULT 'user',
# #       is_active INTEGER DEFAULT 1,
# #       created_at DATETIME DEFAULT (datetime('now'))
# #     );

# #     CREATE TABLE IF NOT EXISTS batches (
# #       id INTEGER PRIMARY KEY AUTOINCREMENT,
# #       batch_no TEXT NOT NULL,
# #       item_sku TEXT NOT NULL,
# #       manufacture_date DATE DEFAULT NULL,
# #       expiry_date DATE DEFAULT NULL,
# #       qty INTEGER DEFAULT 0,
# #       created_at DATETIME DEFAULT (datetime('now')),
# #       updated_at DATETIME DEFAULT (datetime('now')),
# #       UNIQUE (batch_no, item_sku),
# #       FOREIGN KEY (item_sku) REFERENCES items(sku) ON DELETE CASCADE ON UPDATE CASCADE
# #     );

# #     CREATE TABLE IF NOT EXISTS receipts (
# #       id INTEGER PRIMARY KEY AUTOINCREMENT,
# #       receipt_no TEXT NOT NULL UNIQUE,
# #       supplier_id INTEGER DEFAULT NULL,
# #       po_no TEXT DEFAULT NULL,
# #       received_by TEXT DEFAULT NULL,
# #       received_at DATETIME DEFAULT (datetime('now')),
# #       notes TEXT,
# #       created_at DATETIME DEFAULT (datetime('now')),
# #       FOREIGN KEY (supplier_id) REFERENCES suppliers(id) ON DELETE SET NULL
# #     );

# #     CREATE TABLE IF NOT EXISTS receipt_lines (
# #       id INTEGER PRIMARY KEY AUTOINCREMENT,
# #       receipt_id INTEGER NOT NULL,
# #       item_sku TEXT NOT NULL,
# #       qty INTEGER NOT NULL,
# #       unit TEXT DEFAULT 'pcs',
# #       location_id INTEGER DEFAULT NULL,
# #       batch_no TEXT DEFAULT NULL,
# #       line_notes TEXT,
# #       created_at DATETIME DEFAULT (datetime('now')),
# #       FOREIGN KEY (receipt_id) REFERENCES receipts(id) ON DELETE CASCADE,
# #       FOREIGN KEY (item_sku) REFERENCES items(sku) ON DELETE RESTRICT,
# #       FOREIGN KEY (location_id) REFERENCES locations(id) ON DELETE SET NULL
# #     );

# #     CREATE TABLE IF NOT EXISTS deliveries (
# #       id INTEGER PRIMARY KEY AUTOINCREMENT,
# #       delivery_no TEXT NOT NULL UNIQUE,
# #       order_ref TEXT DEFAULT NULL,
# #       recipient TEXT DEFAULT NULL,
# #       address TEXT,
# #       vehicle_reg TEXT,
# #       driver_name TEXT,
# #       remarks TEXT,
# #       created_by TEXT DEFAULT NULL,
# #       created_at DATETIME DEFAULT (datetime('now')),
# #       updated_at DATETIME DEFAULT (datetime('now'))
# #     );

# #     CREATE TABLE IF NOT EXISTS delivery_lines (
# #       id INTEGER PRIMARY KEY AUTOINCREMENT,
# #       delivery_id INTEGER NOT NULL,
# #       item_sku TEXT NOT NULL,
# #       qty INTEGER NOT NULL,
# #       unit TEXT DEFAULT 'pcs',
# #       location_id INTEGER DEFAULT NULL,
# #       batch_no TEXT DEFAULT NULL,
# #       line_notes TEXT,
# #       created_at DATETIME DEFAULT (datetime('now')),
# #       FOREIGN KEY (delivery_id) REFERENCES deliveries(id) ON DELETE CASCADE,
# #       FOREIGN KEY (item_sku) REFERENCES items(sku) ON DELETE RESTRICT,
# #       FOREIGN KEY (location_id) REFERENCES locations(id) ON DELETE SET NULL
# #     );

# #     CREATE TABLE IF NOT EXISTS stock_ledger (
# #       id INTEGER PRIMARY KEY AUTOINCREMENT,
# #       sku TEXT DEFAULT NULL,
# #       item_sku TEXT DEFAULT NULL,
# #       qty INTEGER NOT NULL,
# #       txn_type TEXT NOT NULL,
# #       location_id INTEGER DEFAULT NULL,
# #       from_location_id INTEGER DEFAULT NULL,
# #       to_location_id INTEGER DEFAULT NULL,
# #       reference TEXT DEFAULT NULL,
# #       batch_no TEXT DEFAULT NULL,
# #       created_by TEXT DEFAULT NULL,
# #       when_ts DATETIME DEFAULT (datetime('now')),
# #       notes TEXT,
# #       FOREIGN KEY (from_location_id) REFERENCES locations(id) ON DELETE SET NULL,
# #       FOREIGN KEY (to_location_id) REFERENCES locations(id) ON DELETE SET NULL
# #     );

# #     CREATE TABLE IF NOT EXISTS inventory_counts (
# #       id INTEGER PRIMARY KEY AUTOINCREMENT,
# #       count_no TEXT NOT NULL UNIQUE,
# #       performed_by TEXT,
# #       location_id INTEGER DEFAULT NULL,
# #       notes TEXT,
# #       created_at DATETIME DEFAULT (datetime('now')),
# #       FOREIGN KEY (location_id) REFERENCES locations(id) ON DELETE SET NULL
# #     );

# #     CREATE TABLE IF NOT EXISTS inventory_count_lines (
# #       id INTEGER PRIMARY KEY AUTOINCREMENT,
# #       count_id INTEGER NOT NULL,
# #       item_sku TEXT NOT NULL,
# #       counted_qty INTEGER NOT NULL,
# #       expected_qty INTEGER DEFAULT NULL,
# #       variance INTEGER GENERATED ALWAYS AS (counted_qty - COALESCE(expected_qty,0)) VIRTUAL,
# #       notes TEXT,
# #       FOREIGN KEY (count_id) REFERENCES inventory_counts(id) ON DELETE CASCADE,
# #       FOREIGN KEY (item_sku) REFERENCES items(sku) ON DELETE RESTRICT
# #     );
# #     """
# #     conn = get_conn()
# #     try:
# #         conn.executescript(ddl)
# #         conn.commit()
# #     finally:
# #         conn.close()

# # # initialize DB at startup
# # init_db()

# # # --- upsert_items adapted for SQLite ---
# # def upsert_items(conn, rows):
# #     """
# #     Insert or update multiple items using SQLite ON CONFLICT (sku) DO UPDATE.
# #     Returns number of rows affected (sum of changes).
# #     """
# #     if not rows:
# #         return 0

# #     sql = """
# #     INSERT INTO items
# #       (sku, name, unit, category, reorder_level, price, carton_price, description, created_at, updated_at)
# #     VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))
# #     ON CONFLICT(sku) DO UPDATE SET
# #       name = excluded.name,
# #       unit = excluded.unit,
# #       category = excluded.category,
# #       reorder_level = excluded.reorder_level,
# #       price = excluded.price,
# #       carton_price = excluded.carton_price,
# #       description = excluded.description,
# #       updated_at = datetime('now')
# #     """
# #     params = []
# #     for r in rows:
# #         params.append((
# #             r.get('sku'),
# #             r.get('name'),
# #             r.get('unit') or 'pcs',
# #             r.get('category') or 'General',
# #             int(r.get('reorder_level') or 0),
# #             float(r.get('price')) if r.get('price') not in (None, '') else None,
# #             float(r.get('carton_price')) if r.get('carton_price') not in (None, '') else None,
# #             r.get('description') or ''
# #         ))

# #     cur = conn.cursor()
# #     try:
# #         cur.executemany(sql, params)
# #         conn.commit()
# #         # sqlite3.Cursor.rowcount is -1 for executemany in some versions; use total_changes
# #         return conn.total_changes
# #     except Exception:
# #         conn.rollback()
# #         raise
# #     finally:
# #         cur.close()




# # @app.route('/seed_items', methods=['POST'])
# # def seed_items():
# #     if not app.debug:
# #         return jsonify({'status': 'error', 'message': 'Seeding allowed only in debug mode'}), 403

# #     default_items = [
# #         {'sku':'SOAP-100G','name':'Soap 100g','unit':'bar','category':'Hygiene','reorder_level':50,'price':30.00,'carton_price':300.00,'description':'Generic soap bar','initial_qty':200},
# #         {'sku':'SOAP-100G','name':'Soap 1kg','unit':'bar','category':'Hygiene',
# #  'reorder_level':50,'price':150.00,'carton_price':1500.00,
# #  'description':'Generic 1kg soap bar','initial_qty':200},
# #         {'sku':'DOWNY-500ML','name':'Downy Fabric Softener 500ml','unit':'bottle','category':'Cleaning','reorder_level':20,'price':250.00,'carton_price':3000.00,'description':'Downy 500ml bottle (carton of 12)','initial_qty':60},
# #         {'sku':'DOWNY-1L','name':'Downy Fabric Softener 1L','unit':'bottle','category':'Cleaning','reorder_level':15,'price':450.00,'carton_price':5400.00,'description':'Downy 1L bottle (carton of 12)','initial_qty':40},
# #         {'sku':'WATER-500ML','name':'Bottled Water 500ml','unit':'bottle','category':'Beverages','reorder_level':100,'price':30.00,'carton_price':720.00,'description':'500ml bottled water (carton of 24)','initial_qty':240},
# #         {'sku':'WATER-1.5L','name':'Bottled Water 1.5L','unit':'bottle','category':'Beverages','reorder_level':60,'price':80.00,'carton_price':1920.00,'description':'1.5L bottled water (carton of 24)','initial_qty':120},

# #         # Cooking oil realistic KES prices
# #         {'sku':'COOK-OIL-20L','name':'Cooking Oil 20L','unit':'jerrycan','category':'Food','reorder_level':5,'price':4200.00,'carton_price':None,'description':'Cooking oil 20L jerrycan','initial_qty':10},
# #         {'sku':'COOK-OIL-10L','name':'Cooking Oil 10L','unit':'jerrycan','category':'Food','reorder_level':8,'price':2200.00,'carton_price':None,'description':'Cooking oil 10L jerrycan','initial_qty':12},
# #         {'sku':'COOK-OIL-5L','name':'Cooking Oil 5L','unit':'jerrycan','category':'Food','reorder_level':12,'price':1200.00,'carton_price':None,'description':'Cooking oil 5L jerrycan','initial_qty':20},
# #         {'sku':'COOK-OIL-2L','name':'Cooking Oil 2L','unit':'bottle','category':'Food','reorder_level':20,'price':350.00,'carton_price':None,'description':'Cooking oil 2L bottle','initial_qty':50},
# #         {'sku':'COOK-OIL-1L','name':'Cooking Oil 1L','unit':'bottle','category':'Food','reorder_level':40,'price':190.00,'carton_price':None,'description':'Cooking oil 1L bottle','initial_qty':80},

# #         # Staples and condiments
# #         {'sku':'SUGAR-1KG','name':'Sugar 1kg','unit':'kg','category':'Food','reorder_level':30,'price':150.00,'carton_price':None,'description':'Refined sugar 1kg pack','initial_qty':100},
# #         {'sku':'SALT-500G','name':'Salt 500g','unit':'pack','category':'Food','reorder_level':40,'price':40.00,'carton_price':None,'description':'Table salt 500g','initial_qty':150},
# #         {'sku':'SALT-1KG','name':'Salt 1kg','unit':'kg','category':'Food','reorder_level':20,'price':70.00,'carton_price':None,'description':'Table salt 1kg','initial_qty':80},

# #         # Seasoning and small groceries
# #         {'sku':'ROYCO-50G','name':'Royco Seasoning 50g','unit':'pack','category':'Food','reorder_level':50,'price':60.00,'carton_price':None,'description':'Royco seasoning small pack','initial_qty':200},

# #         # Snacks and biscuits
# #         {'sku':'BISCUITS-200G','name':'Biscuits 200g','unit':'pack','category':'Food','reorder_level':30,'price':120.00,'carton_price':None,'description':'Assorted biscuits 200g','initial_qty':120},
# #         {'sku':'KIDS-SNACKS-50G','name':'Kids Snacks 50g','unit':'pack','category':'Food','reorder_level':40,'price':50.00,'carton_price':None,'description':'Kids snack pack 50g','initial_qty':160},

# #         # Household smalls
# #         {'sku':'MATCHBOX-1','name':'Matchbox (single)','unit':'pc','category':'Household','reorder_level':200,'price':10.00,'carton_price':300.00,'description':'Single matchbox (carton of 60)','initial_qty':1000},
# #         {'sku':'CANDLES-1PC','name':'Candle (single)','unit':'pc','category':'Household','reorder_level':100,'price':15.00,'carton_price':600.00,'description':'Single candle (carton of 60)','initial_qty':400},

# #         # Baby care (Pampers) realistic KES prices
# #         {'sku':'PAMPERS-S','name':'Pampers Size S','unit':'pack','category':'Baby','reorder_level':20,'price':600.00,'carton_price':None,'description':'Pampers small pack','initial_qty':40},
# #         {'sku':'PAMPERS-M','name':'Pampers Size M','unit':'pack','category':'Baby','reorder_level':20,'price':750.00,'carton_price':None,'description':'Pampers medium pack','initial_qty':40},
# #         {'sku':'PAMPERS-L','name':'Pampers Size L','unit':'pack','category':'Baby','reorder_level':20,'price':900.00,'carton_price':None,'description':'Pampers large pack','initial_qty':40},
# #         {'sku':'PAMPERS-XL','name':'Pampers Size XL','unit':'pack','category':'Baby','reorder_level':15,'price':1100.00,'carton_price':None,'description':'Pampers XL pack','initial_qty':30}
# #     ]

# #     conn = None
# #     try:
# #         conn = get_conn()
# #         cur = conn.cursor()
# #         try:
# #             # 1) upsert items (ensures price fields are stored)
# #             inserted = upsert_items(conn, default_items)

# #             # 2) insert initial stock_ledger entries with price info in notes
# #             ledger_sql = """
# #                 INSERT INTO stock_ledger
# #                   (sku, item_sku, qty, txn_type, location_id, reference, batch_no, created_by, when_ts, notes)
# #                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), ?)
# #             """
# #             ledger_params = []
# #             for it in default_items:
# #                 sku = it['sku']
# #                 qty = int(it.get('initial_qty', int(it.get('reorder_level', 10)) * 2))
# #                 unit_price = float(it.get('price')) if it.get('price') not in (None, '') else 0.0
# #                 total_value = round(unit_price * qty, 2)
# #                 notes = f"unit_price={unit_price:.2f}; total_value={total_value:.2f}; seeded_by=seed"
# #                 ledger_params.append((sku, sku, qty, 'INITIAL', None, 'seed', None, 'seed', notes))

# #             cur.executemany(ledger_sql, ledger_params)
# #             conn.commit()
# #             return jsonify({
# #                 'status': 'ok',
# #                 'message': f'Seeded {len(default_items)} items and created {len(ledger_params)} initial ledger entries'
# #             })
# #         except Exception:
# #             conn.rollback()
# #             raise
# #         finally:
# #             cur.close()
# #     except Exception:
# #         if conn:
# #             conn.rollback()
# #         app.logger.exception("Failed to seed items and ledger")
# #         return jsonify({'status': 'error', 'message': 'Failed to seed items and ledger'}), 500
# #     finally:
# #         if conn:
# #             conn.close()


# # # Temporary debug route — add to app.py, restart Flask, then open /debug_db
# # @app.route('/debug_db')
# # def debug_db():
# #     import json
# #     conn = None
# #     cur = None
# #     out = {
# #         'db_path': None,
# #         'items_count': None,
# #         'sample_items': [],
# #         'ledger_totals_sample': []
# #     }
# #     try:
# #         out['db_path'] = DB_PATH if 'DB_PATH' in globals() else os.getenv('SQLITE_PATH', None)

# #         conn = get_conn()
# #         cur = conn.cursor(dictionary=True)

# #         # items count
# #         cur.execute("SELECT COUNT(*) AS cnt FROM items")
# #         row = cur.fetchone()
# #         out['items_count'] = row.get('cnt', 0) if row else 0

# #         # sample items (first 20)
# #         cur.execute("SELECT sku, name, COALESCE(is_seeded,0) AS is_seeded, unit, category, reorder_level FROM items ORDER BY sku LIMIT 20")
# #         out['sample_items'] = cur.fetchall() or []

# #         # ledger totals grouped by item_sku and sku (show top 20)
# #         cur.execute("""
# #             SELECT COALESCE(item_sku, sku) AS key_sku, SUM(qty) AS on_hand
# #             FROM stock_ledger
# #             GROUP BY COALESCE(item_sku, sku)
# #             ORDER BY on_hand DESC
# #             LIMIT 20
# #         """)
# #         out['ledger_totals_sample'] = cur.fetchall() or []

# #     except Exception as e:
# #         out['error'] = str(e)
# #     finally:
# #         try:
# #             if cur:
# #                 cur.close()
# #             if conn:
# #                 conn.close()
# #         except:
# #             pass

# #     return app.response_class(response=json.dumps(out, default=str, indent=2), mimetype='application/json')


# # # --- add to app.py (imports near top) ---
# # from datetime import datetime
# # from flask import jsonify, request


# # import traceback



# # # Add near your other imports
# # from datetime import datetime
# # from flask import jsonify

# # # Robust dashboard API
# # @app.route('/api/dashboard', methods=['GET'])
# # def api_dashboard():
# #     conn = None
# #     cur = None
# #     # default payload values
# #     payload = {
# #         'active_skus': 0,
# #         'units_on_hand': 0,
# #         'low_stock_alerts': 0,
# #         'reorder_alerts': [],
# #         'recent_movements': []
# #     }
# #     try:
# #         conn = get_conn()
# #         try:
# #             cur = conn.cursor(dictionary=True)
# #             dict_cursor = True
# #         except Exception:
# #             cur = conn.cursor()
# #             dict_cursor = False

# #         # Active SKUs
# #         try:
# #             cur.execute("SELECT COUNT(DISTINCT sku) AS active_skus FROM items")
# #             row = cur.fetchone()
# #             payload['active_skus'] = int((row['active_skus'] if dict_cursor else row[0]) if row else 0)
# #         except Exception as e:
# #             app.logger.exception("Failed active_skus query: %s", e)

# #         # Units on hand (sum from ledger)
# #         try:
# #             cur.execute("SELECT COALESCE(SUM(qty),0) AS units_on_hand FROM stock_ledger")
# #             row = cur.fetchone()
# #             payload['units_on_hand'] = int((row['units_on_hand'] if dict_cursor else row[0]) if row else 0)
# #         except Exception as e:
# #             app.logger.exception("Failed units_on_hand query: %s", e)

# #         # Low stock alerts (safe per-item computation)
# #         try:
# #             cur.execute("""
# #                 SELECT COUNT(1) AS low_stock_alerts
# #                 FROM (
# #                   SELECT i.sku, COALESCE(SUM(sl.qty),0) AS on_hand, COALESCE(i.reorder_level, ?) AS reorder_level
# #                   FROM items i
# #                   LEFT JOIN stock_ledger sl ON sl.sku = i.sku
# #                   GROUP BY i.sku, i.reorder_level
# #                 ) t
# #                 WHERE t.reorder_level IS NOT NULL AND t.on_hand <= t.reorder_level
# #             """, (LOW_STOCK_THRESHOLD,))
# #             row = cur.fetchone()
# #             payload['low_stock_alerts'] = int((row['low_stock_alerts'] if dict_cursor else row[0]) if row else 0)
# #         except Exception as e:
# #             app.logger.exception("Failed low_stock_alerts query: %s", e)

# #         # Reorder alerts details (limit 10)
# #         try:
# #             cur.execute("""
# #                 SELECT i.sku, i.name, i.unit, i.category, COALESCE(SUM(sl.qty),0) AS on_hand, COALESCE(i.reorder_level, ?) AS reorder_level
# #                 FROM items i
# #                 LEFT JOIN stock_ledger sl ON sl.sku = i.sku
# #                 GROUP BY i.sku, i.name, i.unit, i.category, i.reorder_level
# #                 HAVING reorder_level IS NOT NULL AND on_hand <= reorder_level
# #                 ORDER BY (reorder_level - on_hand) DESC
# #                 LIMIT 10
# #             """, (LOW_STOCK_THRESHOLD,))
# #             rows = cur.fetchall() or []
# #             alerts = []
# #             for r in rows:
# #                 if dict_cursor:
# #                     alerts.append({
# #                         'sku': r.get('sku'),
# #                         'name': r.get('name'),
# #                         'unit': r.get('unit'),
# #                         'category': r.get('category'),
# #                         'on_hand': int(r.get('on_hand') or 0),
# #                         'reorder_level': int(r.get('reorder_level') or 0)
# #                     })
# #                 else:
# #                     alerts.append({
# #                         'sku': r[0], 'name': r[1], 'unit': r[2],
# #                         'category': r[3], 'on_hand': int(r[4] or 0), 'reorder_level': int(r[5] or 0)
# #                     })
# #             payload['reorder_alerts'] = alerts
# #         except Exception as e:
# #             app.logger.exception("Failed reorder_alerts query: %s", e)
# #             payload['reorder_alerts'] = []

# #         # Recent movements (limit 10)
# #         try:
# #             cur.execute("""
# #                 SELECT when_ts AS ts, sku, qty, txn_type, user
# #                 FROM stock_ledger
# #                 ORDER BY when_ts DESC
# #                 LIMIT 10
# #             """)
# #             rows = cur.fetchall() or []
# #             moves = []
# #             for r in rows:
# #                 if dict_cursor:
# #                     moves.append({
# #                         'sku': r.get('sku'),
# #                         'qty': int(r.get('qty') or 0),
# #                         'type': r.get('txn_type'),
# #                         'user': r.get('user'),
# #                         'ts': str(r.get('ts'))
# #                     })
# #                 else:
# #                     moves.append({
# #                         'sku': r[1], 'qty': int(r[2] or 0), 'type': r[3], 'user': r[4], 'ts': str(r[0])
# #                     })
# #             payload['recent_movements'] = moves
# #         except Exception as e:
# #             app.logger.exception("Failed recent_movements query: %s", e)
# #             payload['recent_movements'] = []

# #         return jsonify(payload), 200

# #     except Exception as exc:
# #         app.logger.exception("api_dashboard top-level exception: %s", exc)
# #         # return safe error with no null lists
# #         return jsonify({'status': 'error', 'message': 'Server error fetching dashboard', 'reorder_alerts': [], 'recent_movements': []}), 500
# #     finally:
# #         try:
# #             if cur: cur.close()
# #         except Exception:
# #             pass
# #         try:
# #             if conn: conn.close()
# #         except Exception:
# #             pass


# # # Replace index() with ledger-based on_hand computation for initial render
# # @app.route('/')
# # def index():
# #     conn = None
# #     cur = None
# #     items = []
# #     recent_movements = []
# #     try:
# #         conn = get_conn()
# #         try:
# #             cur = conn.cursor(dictionary=True)
# #             dict_cursor = True
# #         except Exception:
# #             cur = conn.cursor()
# #             dict_cursor = False

# #         # Items: compute on_hand from stock_ledger
# #         try:
# #             cur.execute("""
# #                 SELECT
# #                   i.sku,
# #                   i.name,
# #                   i.unit,
# #                   i.category,
# #                   COALESCE(SUM(sl.qty), 0) AS on_hand,
# #                   COALESCE(i.reorder_level, %s) AS reorder_level
# #                 FROM items i
# #                 LEFT JOIN stock_ledger sl ON sl.sku = i.sku
# #                 GROUP BY i.sku, i.name, i.unit, i.category, i.reorder_level
# #                 ORDER BY i.name ASC
# #             """, (LOW_STOCK_THRESHOLD,))
# #             items = cur.fetchall() or []
# #         except Exception:
# #             app.logger.exception("Failed items query in index()")
# #             items = []

# #         # Recent movements for initial render
# #         try:
# #             cur.execute("""
# #                 SELECT when_ts AS `when`, sku, qty, txn_type
# #                 FROM stock_ledger
# #                 ORDER BY when_ts DESC
# #                 LIMIT 5
# #             """)
# #             recent_movements = cur.fetchall() or []
# #         except Exception:
# #             app.logger.exception("Failed recent_movements query in index()")
# #             recent_movements = []

# #     except Exception:
# #         app.logger.exception("index() top-level exception")
# #     finally:
# #         if cur:
# #             cur.close()
# #         if conn:
# #             conn.close()

# #     low_alerts = [it for it in items if int(it.get('on_hand', 0)) <= int(it.get('reorder_level', LOW_STOCK_THRESHOLD))]

# #     stats = {
# #         'active_skus': len(items),
# #         'units_on_hand': sum(int(it.get('on_hand', 0)) for it in items),
# #         'recent_movements': len(recent_movements)
# #     }

# #     return render_template(
# #         'index.html',
# #         items=items,
# #         user=session.get('username'),
# #         low_alerts=low_alerts,
# #         recent_movements=recent_movements,
# #         stats=stats,
# #         now=datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')
# #     )



# # # -------------------------
# # # Items page + API + export
# # # -------------------------


# # # --- Add near top of app.py (after imports) ---
# # from flask import (
# #     Flask, render_template, request, jsonify, redirect, url_for,
# #     flash, session, make_response, current_app
# # )
# # import io, csv, math
# # import logging
# # app.logger.setLevel(logging.DEBUG)



# # # Defaults used by templates
# # DEFAULT_UNITS = ['pcs', 'bag', 'bottle', 'pack', 'jerrycan']
# # DEFAULT_CATEGORIES = ['Food', 'NFI', 'Health', 'Beverages', 'General']

# # # Context helper exposed to Jinja templates
# # @app.context_processor
# # def expose_helpers():
# #     def endpoint_exists(name):
# #         return name in current_app.view_functions
# #     return {'endpoint_exists': endpoint_exists}

# # # Utility to parse reorder level safely
# # def parse_reorder_level(val):
# #     if val is None:
# #         return None
# #     s = str(val).strip()
# #     if s == '':
# #         return None
# #     try:
# #         return int(s)
# #     except ValueError:
# #         return None

# # # -------------------------
# # # Items dashboard (with category counts)
# # # -------------------------
# # @app.route('/items')
# # def items():
# #     conn = None
# #     cur = None
# #     items = []
# #     low_alerts = []
# #     recent_movements = []
# #     stats = {'active_skus': 0, 'units_on_hand': 0, 'recent_movements': 0}
# #     categories = []

# #     # read filters
# #     selected_category = (request.args.get('category') or '').strip() or None
# #     q = (request.args.get('q') or '').strip() or None

# #     try:
# #         conn = get_conn()
# #         # try dictionary cursor, fallback to normal cursor
# #         try:
# #             cur = conn.cursor(dictionary=True)
# #             dict_cursor = True
# #         except Exception:
# #             cur = conn.cursor()
# #             dict_cursor = False

# #         # Build base SQL with optional search and category filter
# #         base_sql = """
# #             SELECT
# #               i.sku,
# #               i.name,
# #               i.unit,
# #               i.category,
# #               COALESCE(i.reorder_level, %s) AS reorder_level,
# #               COALESCE(SUM(sl.qty), 0) AS on_hand
# #             FROM items i
# #             LEFT JOIN stock_ledger sl ON sl.sku = i.sku
# #         """
# #         params = [LOW_STOCK_THRESHOLD]

# #         where_clauses = []
# #         if selected_category:
# #             where_clauses.append("i.category = %s")
# #             params.append(selected_category)
# #         if q:
# #             # search by sku or name (case-insensitive for most DBs)
# #             where_clauses.append("(i.sku LIKE %s OR i.name LIKE %s)")
# #             like_q = f"%{q}%"
# #             params.extend([like_q, like_q])

# #         if where_clauses:
# #             base_sql += " WHERE " + " AND ".join(where_clauses)

# #         base_sql += """
# #             GROUP BY i.sku, i.name, i.unit, i.category, i.reorder_level
# #             ORDER BY i.name ASC
# #         """

# #         # Try execute with MySQL-style (%s) then sqlite (?) fallback
# #         executed = False
# #         try:
# #             cur.execute(base_sql, tuple(params))
# #             executed = True
# #         except Exception:
# #             try:
# #                 sqlite_sql = base_sql.replace('%s', '?')
# #                 cur.execute(sqlite_sql, tuple(params))
# #                 executed = True
# #             except Exception:
# #                 # last resort: interpolate LOW_STOCK_THRESHOLD only (safe if int)
# #                 try:
# #                     fallback_sql = base_sql.replace('%s', str(int(LOW_STOCK_THRESHOLD)))
# #                     cur.execute(fallback_sql)
# #                     executed = True
# #                 except Exception:
# #                     executed = False

# #         if not executed:
# #             raise RuntimeError("Failed to execute items query with available DB driver.")

# #         raw_rows = cur.fetchall() or []
# #         items = []
# #         for r in raw_rows:
# #             if dict_cursor or hasattr(r, 'keys'):
# #                 row = {k: r[k] for k in r.keys()}
# #             else:
# #                 cols = [c[0] for c in cur.description] if cur.description else []
# #                 row = {cols[i]: r[i] for i in range(len(cols))}
# #             # normalize
# #             row['on_hand'] = int(row.get('on_hand') or 0)
# #             rl = row.get('reorder_level')
# #             row['reorder_level'] = int(rl) if rl is not None and str(rl).strip() != '' else None
# #             items.append(row)

# #         # compute stats and low alerts
# #         stats['active_skus'] = len(items)
# #         stats['units_on_hand'] = sum(it.get('on_hand', 0) for it in items)
# #         low_alerts = [it for it in items if (it.get('reorder_level') is not None and it.get('on_hand', 0) <= it.get('reorder_level'))]

# #         # recent movements (10 latest)
# #         try:
# #             cur.execute("""
# #                 SELECT when_ts AS `when`, sku, qty, txn_type
# #                 FROM stock_ledger
# #                 ORDER BY when_ts DESC
# #                 LIMIT 10
# #             """)
# #             mv = cur.fetchall() or []
# #             recent_movements = []
# #             for r in mv:
# #                 if dict_cursor or hasattr(r, 'keys'):
# #                     recent_movements.append({'when': r.get('when'), 'sku': r.get('sku'), 'qty': r.get('qty'), 'txn_type': r.get('txn_type')})
# #                 else:
# #                     recent_movements.append({'when': r[0], 'sku': r[1], 'qty': r[2], 'txn_type': r[3]})
# #             stats['recent_movements'] = len(recent_movements)
# #         except Exception:
# #             recent_movements = []
# #             stats['recent_movements'] = 0

# #         # categories with counts (preferred: dynamic)
# #         try:
# #             # MySQL-style
# #             try:
# #                 cur.execute("SELECT category, COUNT(1) AS cnt FROM items WHERE category IS NOT NULL GROUP BY category ORDER BY category ASC")
# #             except Exception:
# #                 # sqlite fallback
# #                 cur.execute("SELECT category, COUNT(1) AS cnt FROM items WHERE category IS NOT NULL GROUP BY category ORDER BY category ASC")
# #             cat_rows = cur.fetchall() or []
# #             categories = []
# #             for r in cat_rows:
# #                 if dict_cursor or hasattr(r, 'keys'):
# #                     name = r.get('category')
# #                     cnt = r.get('cnt') or 0
# #                 else:
# #                     name = r[0] if len(r) > 0 else None
# #                     cnt = r[1] if len(r) > 1 else 0
# #                 if name:
# #                     categories.append({'name': name, 'count': int(cnt)})
# #             if not categories:
# #                 # fallback to defaults
# #                 categories = [{'name': c, 'count': ''} for c in DEFAULT_CATEGORIES]
# #         except Exception:
# #             categories = [{'name': c, 'count': ''} for c in DEFAULT_CATEGORIES]

# #     except Exception:
# #         app.logger.exception("Failed to load items dashboard")
# #         items = []
# #         low_alerts = []
# #         recent_movements = []
# #         categories = [{'name': c, 'count': ''} for c in DEFAULT_CATEGORIES]
# #     finally:
# #         try:
# #             if cur: cur.close()
# #         except: pass
# #         try:
# #             if conn: conn.close()
# #         except: pass

# #     return render_template('items.html',
# #                            items=items,
# #                            low_alerts=low_alerts,
# #                            stats=stats,
# #                            recent_movements=recent_movements,
# #                            units=DEFAULT_UNITS,
# #                            categories=categories,
# #                            selected_category=selected_category,
# #                            user=session.get('username'))

# # # -------------------------
# # # Export items CSV
# # # -------------------------
# # @app.route('/export_items')
# # def export_items():
# #     conn = None
# #     cur = None
# #     try:
# #         conn = get_conn()
# #         try:
# #             cur = conn.cursor(dictionary=True)
# #         except Exception:
# #             cur = conn.cursor()

# #         cur.execute("""
# #             SELECT
# #               i.sku,
# #               i.name,
# #               i.unit,
# #               i.category,
# #               COALESCE(i.reorder_level, %s) AS reorder_level,
# #               COALESCE(SUM(sl.qty), 0) AS on_hand
# #             FROM items i
# #             LEFT JOIN stock_ledger sl ON sl.sku = i.sku
# #             GROUP BY i.sku, i.name, i.unit, i.category, i.reorder_level
# #             ORDER BY i.name ASC
# #         """, (LOW_STOCK_THRESHOLD,))
# #         rows = cur.fetchall() or []

# #         si = io.StringIO()
# #         writer = csv.writer(si)
# #         writer.writerow(['SKU', 'Name', 'Unit', 'Category', 'On hand', 'Reorder level'])
# #         for r in rows:
# #             if hasattr(r, 'keys'):
# #                 sku = r.get('sku'); name = r.get('name'); unit = r.get('unit'); cat = r.get('category')
# #                 on_hand = r.get('on_hand', 0); rl = r.get('reorder_level')
# #             else:
# #                 cols = [c[0] for c in cur.description]
# #                 mapping = {cols[i]: r[i] for i in range(len(cols))}
# #                 sku = mapping.get('sku'); name = mapping.get('name'); unit = mapping.get('unit'); cat = mapping.get('category')
# #                 on_hand = mapping.get('on_hand', 0); rl = mapping.get('reorder_level')
# #             writer.writerow([sku, name, unit, cat, on_hand, rl])

# #         output = make_response(si.getvalue())
# #         output.headers["Content-Disposition"] = "attachment; filename=items.csv"
# #         output.headers["Content-type"] = "text/csv"
# #         return output
# #     except Exception:
# #         app.logger.exception("Failed to export items")
# #         return redirect(url_for('items'))
# #     finally:
# #         if cur: cur.close()
# #         if conn: conn.close()


# # @app.route('/api/items', methods=['POST'])
# # def api_create_item():
# #     """
# #     Robust handler for POST /api/items:
# #     - Logs request data inside request context
# #     - Accepts JSON (falls back to form)
# #     - Validates fields and parses reorder_level safely
# #     - Checks duplicate SKU (works with MySQL dict cursor and sqlite3.Row)
# #     - Inserts item with MySQL/SQLite placeholder fallbacks
# #     """
# #     # Debug (only inside request context)
# #     app.logger.debug("api_create_item: raw body: %r", request.get_data())
# #     app.logger.debug("api_create_item: parsed json: %r", request.get_json(silent=True))
# #     app.logger.debug("api_create_item: headers: %r", dict(request.headers))

# #     # Parse JSON or fallback to form
# #     data = request.get_json(silent=True)
# #     if data is None:
# #         form = request.form.to_dict()
# #         if form:
# #             data = form
# #             app.logger.debug("api_create_item: using form fallback: %r", data)
# #         else:
# #             return jsonify({'status': 'error', 'message': 'Invalid JSON payload or empty body'}), 400

# #     # Normalize fields
# #     sku = (data.get('sku') or '').strip()
# #     name = (data.get('name') or '').strip()
# #     unit = (data.get('unit') or '').strip() or 'pcs'
# #     category = (data.get('category') or '').strip()
# #     try:
# #         rl_raw = data.get('reorder_level')
# #         reorder_level = None if rl_raw in (None, '') else int(rl_raw)
# #     except Exception:
# #         return jsonify({'status': 'error', 'message': 'Reorder level must be an integer or omitted'}), 400

# #     if not sku or not name:
# #         return jsonify({'status': 'error', 'message': 'SKU and name are required'}), 400

# #     conn = None
# #     cur = None
# #     try:
# #         conn = get_conn()
# #         # Try to get a dict-style cursor; fall back to default cursor
# #         try:
# #             cur = conn.cursor(dictionary=True)
# #             dict_cursor = True
# #         except Exception:
# #             cur = conn.cursor()
# #             dict_cursor = False

# #         # Duplicate check (parameterized; try MySQL style then sqlite style)
# #         executed = False
# #         try:
# #             cur.execute("SELECT COUNT(1) AS cnt FROM items WHERE sku = %s", (sku,))
# #             executed = True
# #         except Exception:
# #             try:
# #                 cur.execute("SELECT COUNT(1) AS cnt FROM items WHERE sku = ?", (sku,))
# #                 executed = True
# #             except Exception:
# #                 # last resort: use sqlite-style with parameter (safer than string interpolation)
# #                 cur.execute("SELECT COUNT(1) AS cnt FROM items WHERE sku = ?", (sku,))
# #                 executed = True

# #         row = cur.fetchone()
# #         cnt = 0
# #         if row:
# #             # sqlite3.Row supports mapping access by key or index but not .get()
# #             try:
# #                 cnt = row['cnt']            # works for dict cursor and sqlite3.Row
# #             except Exception:
# #                 try:
# #                     cnt = row[0]           # fallback to index access
# #                 except Exception:
# #                     cnt = 0

# #         try:
# #             if int(cnt) > 0:
# #                 return jsonify({'status': 'error', 'message': 'SKU already exists'}), 400
# #         except Exception:
# #             # defensive: treat non-int as zero
# #             cnt = 0

# #         # Insert item (MySQL then sqlite fallback)
# #         insert_sql = """
# #             INSERT INTO items (sku, name, unit, category, reorder_level, created_at)
# #             VALUES (%s, %s, %s, %s, %s, NOW())
# #         """
# #         params = (sku, name, unit, category, reorder_level)
# #         inserted = False
# #         try:
# #             cur.execute(insert_sql, params)
# #             inserted = True
# #         except Exception:
# #             try:
# #                 insert_sql_sqlite = insert_sql.replace('%s', '?').replace('NOW()', "datetime('now')")
# #                 cur.execute(insert_sql_sqlite, params)
# #                 inserted = True
# #             except Exception as e:
# #                 app.logger.debug("api_create_item: insert fallback failed: %s", e)
# #                 inserted = False

# #         if not inserted:
# #             conn.rollback()
# #             return jsonify({'status': 'error', 'message': 'Database insert failed'}), 500

# #         conn.commit()

# #         item = {
# #             'sku': sku,
# #             'name': name,
# #             'unit': unit,
# #             'category': category,
# #             'on_hand': 0,
# #             'reorder_level': reorder_level if reorder_level is not None else LOW_STOCK_THRESHOLD
# #         }
# #         return jsonify({'status': 'ok', 'item': item}), 200

# #     except Exception as exc:
# #         if conn:
# #             try:
# #                 conn.rollback()
# #             except Exception:
# #                 pass
# #         app.logger.exception("Failed to create item (api_create_item): %s", exc)
# #         return jsonify({'status': 'error', 'message': 'Server error while creating item. Check server logs.'}), 500
# #     finally:
# #         try:
# #             if cur: cur.close()
# #         except Exception:
# #             pass
# #         try:
# #             if conn: conn.close()
# #         except Exception:
# #             pass

# # # -------------------------
# # # Non-AJAX fallback: create_item (form POST)
# # # -------------------------
# # @app.route('/create_item', methods=['POST'])
# # def create_item():
# #     sku = (request.form.get('sku') or '').strip()
# #     name = (request.form.get('name') or '').strip()
# #     unit = (request.form.get('unit_final') or request.form.get('unit_other') or request.form.get('unit_select') or 'pcs').strip()
# #     category = (request.form.get('category_final') or request.form.get('category_other') or request.form.get('category_select') or '').strip()
# #     reorder_level = parse_reorder_level(request.form.get('reorder_level'))

# #     if not sku or not name:
# #         flash('SKU and Name are required.', 'danger')
# #         return redirect(url_for('items'))

# #     conn = None
# #     cur = None
# #     try:
# #         conn = get_conn()
# #         cur = conn.cursor()
# #         cur.execute("SELECT COUNT(1) FROM items WHERE sku = %s", (sku,))
# #         if cur.fetchone()[0] > 0:
# #             flash('SKU already exists.', 'danger')
# #             return redirect(url_for('items'))

# #         cur.execute("""
# #             INSERT INTO items (sku, name, unit, category, reorder_level, created_at)
# #             VALUES (%s, %s, %s, %s, %s, NOW())
# #         """, (sku, name, unit, category, reorder_level))
# #         conn.commit()
# #         flash(f'Item {sku} created.', 'success')
# #     except Exception:
# #         if conn: conn.rollback()
# #         app.logger.exception("Failed to create item (create_item)")
# #         flash('Server error while creating item.', 'danger')
# #     finally:
# #         if cur: cur.close()
# #         if conn: conn.close()

# #     return redirect(url_for('items'))

# # # -------------------------
# # # Item detail (unchanged)
# # # -------------------------
# # @app.route('/item/<sku>')
# # def item_detail(sku):
# #     conn = None
# #     cur = None
# #     item = None
# #     movements = []
# #     try:
# #         conn = get_conn()
# #         try:
# #             cur = conn.cursor(dictionary=True)
# #         except Exception:
# #             cur = conn.cursor()

# #         cur.execute("""
# #             SELECT sku, name, unit, category, COALESCE(reorder_level, %s) AS reorder_level
# #             FROM items WHERE sku = %s
# #         """, (LOW_STOCK_THRESHOLD, sku))
# #         item = cur.fetchone()

# #         cur.execute("""
# #             SELECT when_ts AS `when`, qty, txn_type, location_id
# #             FROM stock_ledger
# #             WHERE sku = %s
# #             ORDER BY when_ts DESC
# #             LIMIT 10
# #         """, (sku,))
# #         movements = cur.fetchall() or []
# #     except Exception:
# #         app.logger.exception("Failed to load item detail")
# #     finally:
# #         if cur: cur.close()
# #         if conn: conn.close()

# #     return render_template('item_detail.html', sku=sku, item=item, movements=movements, user=session.get('username'))



# # @app.route('/item/<sku>/adjust', methods=['GET','POST'])
# # def adjust_stock(sku):
# #     if request.method == 'GET':
# #         return render_template('adjust_stock.html', sku=sku, user=session.get('username'))
# #     # POST: apply adjustment
# #     data = request.get_json(silent=True) or {}
# #     qty = int(data.get('qty', 0))
# #     txn_type = data.get('txn_type', 'adjust')
# #     location = data.get('location') or None
# #     note = data.get('note') or None

# #     if qty == 0:
# #         return jsonify({'status':'error','message':'Quantity required'}), 400

# #     conn = None
# #     cur = None
# #     try:
# #         conn = get_conn()
# #         cur = conn.cursor()
# #         cur.execute("""
# #             INSERT INTO stock_ledger (sku, qty, txn_type, location_id, reference, created_at)
# #             VALUES (%s, %s, %s, %s, %s, NOW())
# #         """, (sku, qty, txn_type, location, note))
# #         conn.commit()
# #         return jsonify({'status':'ok'})
# #     except Exception:
# #         if conn:
# #             conn.rollback()
# #         app.logger.exception("Failed to adjust stock")
# #         return jsonify({'status':'error','message':'Failed to adjust stock'}), 500
# #     finally:
# #         if cur:
# #             cur.close()
# #         if conn:
# #             conn.close()



# # # --- add near top of app.py (merge with existing imports) ---
# # import os
# # import threading
# # import sqlite3
# # from datetime import datetime
# # from flask import request, jsonify, render_template, session, current_app
# # from flask_wtf.csrf import generate_csrf

# # # reportlab for PDF generation (install with pip if missing)
# # from reportlab.lib.pagesizes import A4
# # from reportlab.pdfgen import canvas

# # # ensure generated_docs exists and is absolute
# # BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# # UPLOAD_DIR = os.path.join(BASE_DIR, 'generated_docs')
# # os.makedirs(UPLOAD_DIR, exist_ok=True)
# # # --- minimal PDF helper ---
# # def generate_pdf_for_receipt(grn_no, order_ref, supplier_email, lines):
# #     filename = f"{grn_no}.pdf"
# #     path = os.path.join(UPLOAD_DIR, filename)
# #     c = canvas.Canvas(path, pagesize=A4)
# #     c.setFont("Helvetica-Bold", 14)
# #     c.drawString(40, 800, f"Goods Received Note {grn_no}")
# #     c.setFont("Helvetica", 10)
# #     c.drawString(40, 780, f"Date: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
# #     c.drawString(40, 765, f"Order Ref: {order_ref or ''}")
# #     c.drawString(40, 750, f"Supplier Email: {supplier_email or ''}")
# #     y = 730
# #     c.setFont("Helvetica-Bold", 10)
# #     c.drawString(40, y, "SKU")
# #     c.drawString(200, y, "Qty")
# #     c.drawString(260, y, "Unit")
# #     c.drawString(320, y, "Location")
# #     c.setFont("Helvetica", 10)
# #     y -= 18
# #     for ln in lines:
# #         c.drawString(40, y, str(ln.get('sku', '')))
# #         c.drawString(200, y, str(ln.get('qty', '')))
# #         c.drawString(260, y, str(ln.get('unit', '')))
# #         c.drawString(320, y, str(ln.get('location', '')))
# #         y -= 16
# #         if y < 60:
# #             c.showPage()
# #             y = 800
# #     c.showPage()
# #     c.save()
# #     return path
# # # --- GET /receive (replace your existing receive function) ---
# # @app.route('/receive', methods=['GET'])
# # def receive():
# #     conn = None
# #     cur = None
# #     items = []
# #     locations = []
# #     receipt = None
# #     csrf_token = ''
# #     try:
# #         conn = get_conn()
# #         cur = conn.cursor()

# #         # items
# #         try:
# #             cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
# #             rows = cur.fetchall() or []
# #             items = [{'sku': r['sku'], 'name': r['name'], 'unit': r['unit']} for r in rows]
# #         except Exception:
# #             items = []

# #         # locations
# #         try:
# #             cur.execute("SELECT name FROM locations ORDER BY name ASC")
# #             rows = cur.fetchall() or []
# #             locations = [r['name'] for r in rows]
# #         except Exception:
# #             try:
# #                 cur.execute("SELECT DISTINCT location_id FROM stock_ledger WHERE location_id IS NOT NULL")
# #                 rows = cur.fetchall() or []
# #                 locations = [r['location_id'] for r in rows]
# #             except Exception:
# #                 locations = []

# #         # existing receipt if id provided
# #         receipt_id = request.args.get('id')
# #         if receipt_id:
# #             try:
# #                 cur.execute("SELECT id, grn_no, order_ref, supplier_email FROM receipts WHERE id = ?", (receipt_id,))
# #                 row = cur.fetchone()
# #                 if row:
# #                     receipt = {
# #                         'id': row['id'],
# #                         'grn_no': row.get('grn_no'),
# #                         'order_ref': row.get('order_ref'),
# #                         'supplier_email': row.get('supplier_email')
# #                     }
# #             except Exception:
# #                 receipt = None

# #         # create lightweight receipt header if none
# #         if not receipt:
# #             try:
# #                 receipt_no = f"RCPT-{datetime.utcnow().strftime('%Y%m%d')}-{int(datetime.utcnow().timestamp())}"
# #                 cur.execute(
# #                     "INSERT INTO receipts (receipt_no, created_at, po_no, supplier_email) VALUES (?, datetime('now'), ?, ?)",
# #                     (receipt_no, None, None)
# #                 )
# #                 conn.commit()
# #                 receipt_id = cur.lastrowid
# #                 receipt = {'id': receipt_id, 'receipt_no': receipt_no}
# #             except Exception:
# #                 app.logger.exception("Failed to create lightweight receipt header")
# #                 receipt = {'id': ''}

# #         csrf_token = generate_csrf()

# #     except Exception:
# #         app.logger.exception("Failed to load receive page data")
# #         receipt = receipt or {'id': ''}
# #         csrf_token = ''
# #     finally:
# #         try:
# #             if cur: cur.close()
# #         except Exception:
# #             pass
# #         try:
# #             if conn: conn.close()
# #         except Exception:
# #             pass

# #     return render_template('receive.html',
# #                            items=items,
# #                            locations=locations,
# #                            user=session.get('username'),
# #                            receipt=receipt,
# #                            csrf_token=csrf_token)
# # # --- POST /api/receive (replace your existing api_receive) ---
# # @app.route('/api/receive', methods=['POST'])
# # def api_receive():
# #     app.logger.debug("Incoming /api/receive headers: %s", dict(request.headers))
# #     app.logger.debug("Incoming /api/receive raw body: %s", request.get_data(as_text=True))

# #     data = request.get_json(silent=True) or {}
# #     grn_no = (data.get('grn_no') or '').strip()
# #     supplier = (data.get('supplier') or '').strip()
# #     po_ref = (data.get('po_ref') or '').strip()
# #     lines = data.get('lines') or []

# #     if not grn_no:
# #         grn_no = f"GRN-{datetime.utcnow().strftime('%Y%m%d')}-{int(datetime.utcnow().timestamp())}"

# #     if not supplier:
# #         return jsonify({'status': 'error', 'message': 'Supplier is required'}), 400
# #     if not lines or not any(l.get('sku') and float(l.get('qty', 0)) > 0 for l in lines):
# #         return jsonify({'status': 'error', 'message': 'At least one valid line is required'}), 400

# #     conn = None
# #     cur = None
# #     try:
# #         conn = get_conn()
# #         cur = conn.cursor()

# #         # ensure receipt header exists (use provided receipt_id or create new)
# #         receipt_id = data.get('receipt_id') or None
# #         if receipt_id:
# #             cur.execute("SELECT id FROM receipts WHERE id = ?", (receipt_id,))
# #             if not cur.fetchone():
# #                 receipt_id = None

# #         if not receipt_id:
# #             receipt_no = f"RCPT-{datetime.utcnow().strftime('%Y%m%d')}-{int(datetime.utcnow().timestamp())}"
# #             cur.execute(
# #                 "INSERT INTO receipts (receipt_no, created_at, po_no, supplier_email) VALUES (?, datetime('now'), ?, ?)",
# #                 (receipt_no, po_ref or None, data.get('supplier_email') or None)
# #             )
# #             receipt_id = cur.lastrowid

# #         # persist grn_no and order_ref if missing
# #         cur.execute("SELECT grn_no, order_ref FROM receipts WHERE id = ?", (receipt_id,))
# #         hdr = cur.fetchone()
# #         existing_grn = hdr['grn_no'] if hdr and 'grn_no' in hdr.keys() else None
# #         existing_order = hdr['order_ref'] if hdr and 'order_ref' in hdr.keys() else None

# #         if not existing_grn:
# #             cur.execute("UPDATE receipts SET grn_no = ? WHERE id = ?", (grn_no, receipt_id))
# #         if not existing_order:
# #             order_ref = f"ORD-{int(datetime.utcnow().timestamp())}"
# #             cur.execute("UPDATE receipts SET order_ref = ? WHERE id = ?", (order_ref, receipt_id))
# #         else:
# #             order_ref = existing_order

# #         # insert lines, update items and ledger
# #         for ln in lines:
# #             sku = (ln.get('sku') or '').strip()
# #             try:
# #                 qty = float(ln.get('qty') or 0)
# #             except Exception:
# #                 qty = 0
# #             unit = (ln.get('unit') or '').strip() or None
# #             batch_id = (ln.get('batch_id') or '').strip() or None
# #             location = (ln.get('location') or '').strip() or None
# #             expiry = (ln.get('expiry') or '').strip() or None
# #             name = (ln.get('name') or '').strip() or sku

# #             if not sku or qty <= 0:
# #                 continue

# #             try:
# #                 cur.execute("""
# #                     INSERT INTO receipt_lines (receipt_id, sku, qty, unit, location, batch_id, expiry)
# #                     VALUES (?, ?, ?, ?, ?, ?, ?)
# #                 """, (receipt_id, sku, qty, unit, location, batch_id, expiry))
# #             except Exception:
# #                 pass

# #             cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) + ? WHERE sku = ?", (qty, sku))
# #             if cur.rowcount == 0:
# #                 cur.execute(
# #                     "INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at) VALUES (?,?,?,?,?,?,datetime('now'))",
# #                     (sku, name, unit, '', int(qty), None)
# #                 )

# #             to_location_id = None
# #             if location:
# #                 try:
# #                     cur.execute("SELECT id FROM locations WHERE code = ? OR name = ? LIMIT 1", (location, location))
# #                     lr = cur.fetchone()
# #                     to_location_id = lr['id'] if lr and 'id' in lr.keys() else None
# #                 except Exception:
# #                     to_location_id = None

# #             cur.execute("""
# #                 INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, to_location_id, reference, batch_id, expiry_date, created_by, when_ts)
# #                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
# #             """, (sku, sku, qty, 'RECEIVE', to_location_id, grn_no, batch_id, expiry, data.get('confirmed_by', 'system')))

# #         cur.execute("UPDATE receipts SET confirmed = 1, confirmed_at = datetime('now'), supplier_email = COALESCE(supplier_email, ?) WHERE id = ?",
# #                     (data.get('supplier_email') or None, receipt_id))

# #         conn.commit()

# #         # generate PDF and update receipts.document_path
# #         try:
# #             try:
# #                 cur.execute("SELECT sku, qty, unit, location FROM receipt_lines WHERE receipt_id = ?", (receipt_id,))
# #                 pdf_rows = cur.fetchall()
# #                 if pdf_rows:
# #                     pdf_lines = [{'sku': r['sku'], 'qty': r['qty'], 'unit': r.get('unit'), 'location': r.get('location')} for r in pdf_rows]
# #                 else:
# #                     pdf_lines = [{'sku': l.get('sku'), 'qty': l.get('qty'), 'unit': l.get('unit'), 'location': l.get('location')} for l in lines]
# #             except Exception:
# #                 pdf_lines = [{'sku': l.get('sku'), 'qty': l.get('qty'), 'unit': l.get('unit'), 'location': l.get('location')} for l in lines]

# #             supplier_for_email = data.get('supplier_email') or None
# #             pdf_path = generate_pdf_for_receipt(grn_no, order_ref if 'order_ref' in locals() else None, supplier_for_email, pdf_lines)
# #             app.logger.info("PDF generated at: %s", pdf_path)

# #             try:
# #                 cur.execute("UPDATE receipts SET document_path = ? WHERE id = ?", (pdf_path, receipt_id))
# #                 conn.commit()
# #             except Exception:
# #                 app.logger.exception("Failed to update receipts.document_path for %s", receipt_id)
# #         except Exception:
# #             app.logger.exception("PDF generation failed for receipt %s", receipt_id)
# #             pdf_path = None

# #         # optional async email (keeps app responsive)
# #         try:
# #             smtp_cfg = {
# #                 'host': current_app.config.get('SMTP_HOST', 'localhost'),
# #                 'port': int(current_app.config.get('SMTP_PORT', 25)),
# #                 'username': current_app.config.get('SMTP_USER', ''),
# #                 'password': current_app.config.get('SMTP_PASS', ''),
# #                 'use_tls': bool(current_app.config.get('SMTP_USE_TLS', False))
# #             }
# #             subject = f"Goods Received Confirmation {grn_no}"
# #             body = f"Goods received for GRN {grn_no} (Order {order_ref if 'order_ref' in locals() else ''})."
# #             if supplier_for_email and pdf_path and smtp_cfg['host']:
# #                 def _send():
# #                     try:
# #                         from email.message import EmailMessage
# #                         msg = EmailMessage()
# #                         msg['Subject'] = subject
# #                         msg['From'] = smtp_cfg['username'] or 'no-reply@example.com'
# #                         msg['To'] = supplier_for_email
# #                         msg.set_content(body)
# #                         with open(pdf_path, 'rb') as f:
# #                             data_bytes = f.read()
# #                         msg.add_attachment(data_bytes, maintype='application', subtype='pdf', filename=os.path.basename(pdf_path))
# #                         import smtplib
# #                         if smtp_cfg['use_tls']:
# #                             s = smtplib.SMTP(smtp_cfg['host'], smtp_cfg['port'])
# #                             s.starttls()
# #                         else:
# #                             s = smtplib.SMTP(smtp_cfg['host'], smtp_cfg['port'])
# #                         if smtp_cfg['username']:
# #                             s.login(smtp_cfg['username'], smtp_cfg['password'])
# #                         s.send_message(msg)
# #                         s.quit()
# #                     except Exception:
# #                         app.logger.exception("Async email send failed for receipt %s", receipt_id)
# #                 t = threading.Thread(target=_send, daemon=True)
# #                 t.start()
# #         except Exception:
# #             app.logger.exception("Failed to queue email for receipt %s", receipt_id)

# #         return jsonify({'status': 'ok', 'grn_no': grn_no, 'order_ref': order_ref if 'order_ref' in locals() else None, 'receipt_id': receipt_id}), 200

# #     except Exception:
# #         if conn:
# #             try:
# #                 conn.rollback()
# #             except Exception:
# #                 pass
# #         app.logger.exception("Failed to process GRN")
# #         return jsonify({'status': 'error', 'message': 'Failed to process GRN'}), 500
# #     finally:
# #         try:
# #             if cur: cur.close()
# #         except Exception:
# #             pass
# #         try:
# #             if conn: conn.close()
# #         except Exception:
# #             pass


# # # Add this import near your other imports if not already present
# # # required imports (add near the top of app.py if not already present)
# # # from datetime import datetime
# # # from flask import request, render_template, session
# # # from flask_wtf.csrf import generate_csrf

# # # # GET /receive handler (replace the broken receive() in app.py with this)
# # # @app.route('/receive', methods=['GET'])
# # # def receive():
# # #     """
# # #     Render the receive goods page. Supplies:
# # #       - items: list of {sku, name, unit}
# # #       - locations: list of location names/ids
# # #       - receipt: header dict with id (created if missing)
# # #       - csrf_token: token for POSTs
# # #     """
# # #     conn = None
# # #     cur = None
# # #     items = []
# # #     locations = []
# # #     receipt = None
# # #     csrf_token = ''

# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor()

# # #         # items for select
# # #         try:
# # #             cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
# # #             rows = cur.fetchall() or []
# # #             items = [{'sku': r['sku'], 'name': r['name'], 'unit': r['unit']} for r in rows]
# # #         except Exception:
# # #             items = []

# # #         # try locations table, fallback to distinct location_id in stock_ledger
# # #         try:
# # #             cur.execute("SELECT name FROM locations ORDER BY name ASC")
# # #             rows = cur.fetchall() or []
# # #             locations = [r['name'] for r in rows]
# # #         except Exception:
# # #             try:
# # #                 cur.execute("SELECT DISTINCT location_id FROM stock_ledger WHERE location_id IS NOT NULL")
# # #                 rows = cur.fetchall() or []
# # #                 locations = [r['location_id'] for r in rows]
# # #             except Exception:
# # #                 locations = []

# # #         # ensure a receipt header exists for the page (optional id param)
# # #         receipt_id = request.args.get('id')
# # #         if receipt_id:
# # #             try:
# # #                 cur.execute("SELECT id, grn_no, order_ref, supplier_email FROM receipts WHERE id = ?", (receipt_id,))
# # #                 row = cur.fetchone()
# # #                 if row:
# # #                     receipt = {
# # #                         'id': row['id'],
# # #                         'grn_no': row.get('grn_no'),
# # #                         'order_ref': row.get('order_ref'),
# # #                         'supplier_email': row.get('supplier_email')
# # #                     }
# # #             except Exception:
# # #                 receipt = None

# # #         # if no existing receipt, create a lightweight header and ensure required receipt_no
# # #         if not receipt:
# # #             try:
# # #                 receipt_no = f"RCPT-{datetime.utcnow().strftime('%Y%m%d')}-{int(datetime.utcnow().timestamp())}"
# # #                 cur.execute(
# # #                     "INSERT INTO receipts (receipt_no, created_at, po_no, supplier_email) VALUES (?, datetime('now'), ?, ?)",
# # #                     (receipt_no, None, None)
# # #                 )
# # #                 conn.commit()
# # #                 receipt_id = cur.lastrowid
# # #                 receipt = {'id': receipt_id, 'receipt_no': receipt_no}
# # #             except Exception:
# # #                 # if insert fails, return a blank receipt id so the page still renders
# # #                 app.logger.exception("Failed to create lightweight receipt header")
# # #                 receipt = {'id': ''}

# # #         # generate CSRF token for the page
# # #         csrf_token = generate_csrf()

# # #     except Exception:
# # #         app.logger.exception("Failed to load receive page data")
# # #         receipt = receipt or {'id': ''}
# # #         csrf_token = ''
# # #     finally:
# # #         try:
# # #             if cur:
# # #                 cur.close()
# # #         except Exception:
# # #             pass
# # #         try:
# # #             if conn:
# # #                 conn.close()
# # #         except Exception:
# # #             pass

# # #     return render_template(
# # #         'receive.html',
# # #         items=items,
# # #         locations=locations,
# # #         user=session.get('username'),
# # #         receipt=receipt,
# # #         csrf_token=csrf_token
# # #     )

# # # from flask_wtf.csrf import generate_csrf   # add near other imports

# # # @app.route('/receive', methods=['GET'])
# # # def receive():
# # #     """
# # #     Render the receive goods page. Supplies:
# # #       - items: list of {sku, name, unit}
# # #       - locations: list of location names/ids
# # #       - receipt: header dict with id (created if missing)
# # #       - csrf_token: token for POSTs
# # #     """
# # #     conn = None
# # #     cur = None
# # #     items = []
# # #     locations = []
# # #     receipt = None
# # #     csrf_token = ''
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor()

# # #         # items for select
# # #         cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
# # #         rows = cur.fetchall() or []
# # #         items = [{'sku': r['sku'], 'name': r['name'], 'unit': r['unit']} for r in rows]

# # #         # try locations table, fallback to distinct location_id in stock_ledger
# # #         try:
# # #             cur.execute("SELECT name FROM locations ORDER BY name ASC")
# # #             rows = cur.fetchall() or []
# # #             locations = [r['name'] for r in rows]
# # #         except Exception:
# # #             cur.execute("SELECT DISTINCT location_id FROM stock_ledger WHERE location_id IS NOT NULL")
# # #             rows = cur.fetchall() or []
# # #             locations = [r['location_id'] for r in rows]

# # #         # ensure a receipt header exists for the page
# # #         receipt_id = request.args.get('id')
# # #         if receipt_id:
# # #             cur.execute("SELECT id, supplier, grn_no FROM receipts WHERE id = ?", (receipt_id,))
# # #             row = cur.fetchone()
# # #             if row:
# # #                 receipt = {'id': row['id'], 'supplier': row.get('supplier'), 'grn_no': row.get('grn_no')}
# # #         if not receipt:
# # #             cur.execute("INSERT INTO receipts (created_at, po_no, supplier_email) VALUES (datetime('now'), ?, ?)", (po_ref or None, data.get('supplier_email') or None))
# # # receipt_id = cur.lastrowid
# # #             receipt_id = cur.lastrowid
# # #             receipt = {'id': receipt_id}

# # #         # generate CSRF token for the page (Flask-WTF)
# # #         csrf_token = generate_csrf()

# # #     except Exception:
# # #         app.logger.exception("Failed to load receive page data")
# # #         receipt = receipt or {'id': ''}
# # #         csrf_token = ''
# # #     finally:
# # #         try:
# # #             if cur: cur.close()
# # #         except Exception:
# # #             pass
# # #         try:
# # #             if conn: conn.close()
# # #         except Exception:
# # #             pass

# # #     return render_template('receive.html',
# # #                            items=items,
# # #                            locations=locations,
# # #                            user=session.get('username'),
# # #                            receipt=receipt,
# # #                            csrf_token=csrf_token)

# # # from datetime import datetime
# # # from flask import request, jsonify, render_template, session

# # # def _exec(cur, query, params=()):
# # #     """
# # #     Execute a query trying sqlite3-style ? placeholders first,
# # #     then retry with %s placeholders for MySQL-style connectors.
# # #     Returns the cursor after successful execute.
# # #     """
# # #     try:
# # #         cur.execute(query, params)
# # #         return cur
# # #     except Exception:
# # #         # try converting ? -> %s and retry
# # #         try:
# # #             q2 = query.replace('?', '%s')
# # #             cur.execute(q2, params)
# # #             return cur
# # #         except Exception:
# # #             # re-raise original exception for outer handler to log
# # #             raise

# # # from datetime import datetime
# # # from flask import request, jsonify, render_template, session

# # # # NOTE: Do NOT use `from flask import current_app as app`
# # # # Ensure this file is executed after `app = Flask(__name__)` is defined.

# # # def _exec_sqlite(cur, query, params=()):
# # #     """Execute sqlite3 query using ? placeholders; raise on error."""
# # #     cur.execute(query, params)
# # #     return cur

# # # @app.route('/receive', methods=['GET'])
# # # def receive():
# # #     """
# # #     Render the receive goods page. Supplies:
# # #       - items: list of {sku, name, unit}
# # #       - locations: list of location names/ids
# # #     """
# # #     conn = None
# # #     cur = None
# # #     items = []
# # #     locations = []
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor()

# # #         # items for select
# # #         cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
# # #         rows = cur.fetchall() or []
# # #         items = [{'sku': r['sku'], 'name': r['name'], 'unit': r['unit']} for r in rows]

# # #         # try locations table, fallback to distinct location_id in stock_ledger
# # #         try:
# # #             cur.execute("SELECT name FROM locations ORDER BY name ASC")
# # #             rows = cur.fetchall() or []
# # #             locations = [r['name'] for r in rows]
# # #         except Exception:
# # #             cur.execute("SELECT DISTINCT location_id FROM stock_ledger WHERE location_id IS NOT NULL")
# # #             rows = cur.fetchall() or []
# # #             locations = [r['location_id'] for r in rows]

# # #     except Exception:
# # #         app.logger.exception("Failed to load receive page data")
# # #     finally:
# # #         try:
# # #             if cur: cur.close()
# # #         except Exception:
# # #             pass
# # #         try:
# # #             if conn: conn.close()
# # #         except Exception:
# # #             pass

# # #     return render_template('receive.html', items=items, locations=locations, user=session.get('username'))

# # # @app.route('/api/receive', methods=['POST'])
# # # def api_receive():
# # #     app.logger.debug("Incoming /api/receive headers: %s", dict(request.headers))
# # #     app.logger.debug("Incoming /api/receive raw body: %s", request.get_data(as_text=True))

# # #     data = request.get_json(silent=True) or {}
# # #     grn_no = (data.get('grn_no') or '').strip()
# # #     supplier = (data.get('supplier') or '').strip()
# # #     po_ref = (data.get('po_ref') or '').strip()
# # #     lines = data.get('lines') or []

# # #     # generate GRN if not provided
# # #     if not grn_no:
# # #         grn_no = generate_grn_no()

# # #     # basic header validation
# # #     if not supplier:
# # #         return jsonify({'status': 'error', 'message': 'Supplier is required'}), 400
# # #     if not lines or not any(l.get('sku') and float(l.get('qty', 0)) > 0 for l in lines):
# # #         return jsonify({'status': 'error', 'message': 'At least one valid line is required'}), 400

# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor()

# # #         # ensure receipt header exists (use provided receipt_id or create new)
# # #         receipt_id = data.get('receipt_id') or None
# # #         if receipt_id:
# # #             cur.execute("SELECT id FROM receipts WHERE id = ?", (receipt_id,))
# # #             if not cur.fetchone():
# # #                 receipt_id = None

# # #         if not receipt_id:
# # #             # receipts table in your DB has columns: receipt_no, supplier_id, po_no, received_by, ...
# # #             # we don't have supplier_id mapping here, so store supplier_email and po_no
# # #             cur.execute("INSERT INTO receipts (created_at, po_no, supplier_email) VALUES (datetime('now'), ?, ?)",
# # #                         (po_ref, data.get('supplier_email') or None))
# # #             receipt_id = cur.lastrowid

# # #         # persist grn_no and order_ref on receipts if missing
# # #         cur.execute("SELECT grn_no, order_ref FROM receipts WHERE id = ?", (receipt_id,))
# # #         hdr = cur.fetchone()
# # #         existing_grn = hdr['grn_no'] if hdr and 'grn_no' in hdr.keys() else None
# # #         existing_order = hdr['order_ref'] if hdr and 'order_ref' in hdr.keys() else None

# # #         if not existing_grn:
# # #             cur.execute("UPDATE receipts SET grn_no = ? WHERE id = ?", (grn_no, receipt_id))
# # #         if not existing_order:
# # #             try:
# # #                 order_ref = generate_order_ref()
# # #             except Exception:
# # #                 order_ref = f"ORD-{int(datetime.utcnow().timestamp())}"
# # #             cur.execute("UPDATE receipts SET order_ref = ? WHERE id = ?", (order_ref, receipt_id))
# # #         else:
# # #             order_ref = existing_order

# # #         # collect unique SKUs from payload and validate existence
# # #         skus = sorted({(l.get('sku') or '').strip() for l in lines if l.get('sku')})
# # #         sku_exists = {}
# # #         if skus:
# # #             placeholders = ','.join('?' for _ in skus)
# # #             cur.execute(f"SELECT sku FROM items WHERE sku IN ({placeholders})", tuple(skus))
# # #             found_rows = cur.fetchall() or []
# # #             found = {r['sku'] for r in found_rows}
# # #             for s in skus:
# # #                 sku_exists[s] = (s in found)

# # #         # per-line validation
# # #         errors = {}
# # #         for idx, ln in enumerate(lines):
# # #             ln_sku = (ln.get('sku') or '').strip()
# # #             try:
# # #                 ln_qty = float(ln.get('qty') or 0)
# # #             except Exception:
# # #                 ln_qty = 0
# # #             line_errs = []
# # #             if not ln_sku:
# # #                 line_errs.append('SKU required')
# # #             elif ln_sku not in sku_exists:
# # #                 line_errs.append('SKU not provided')
# # #             elif not sku_exists.get(ln_sku, False):
# # #                 line_errs.append('Unknown SKU')
# # #             if ln_qty <= 0:
# # #                 line_errs.append('Quantity must be greater than zero')
# # #             if line_errs:
# # #                 errors[idx] = line_errs

# # #         if errors:
# # #             return jsonify({'status': 'error', 'message': 'Validation errors', 'errors': errors}), 400

# # #         # Insert receipt_lines, ledger rows and update/create items
# # #         for ln in lines:
# # #             sku = (ln.get('sku') or '').strip()
# # #             try:
# # #                 qty = float(ln.get('qty') or 0)
# # #             except Exception:
# # #                 qty = 0
# # #             unit = (ln.get('unit') or '').strip() or None
# # #             batch_id = (ln.get('batch_id') or '').strip() or None
# # #             location = (ln.get('location') or '').strip() or None
# # #             expiry = (ln.get('expiry') or '').strip() or None
# # #             name = (ln.get('name') or '').strip() or sku

# # #             if not sku or qty <= 0:
# # #                 continue

# # #             # insert receipt line if table exists
# # #             try:
# # #                 cur.execute("""
# # #                     INSERT INTO receipt_lines (receipt_id, sku, qty, unit, location, batch_id, expiry)
# # #                     VALUES (?, ?, ?, ?, ?, ?, ?)
# # #                 """, (receipt_id, sku, qty, unit, location, batch_id, expiry))
# # #             except Exception:
# # #                 # ignore if table missing
# # #                 pass

# # #             # update items.on_hand; if no row updated, insert item
# # #             cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) + ? WHERE sku = ?", (qty, sku))
# # #             if cur.rowcount == 0:
# # #                 cur.execute(
# # #                     "INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at) VALUES (?,?,?,?,?,?,datetime('now'))",
# # #                     (sku, name, unit, '', int(qty), None)
# # #                 )

# # #             # resolve location id if locations table uses names/codes
# # #             to_location_id = None
# # #             if location:
# # #                 try:
# # #                     cur.execute("SELECT id FROM locations WHERE code = ? OR name = ? LIMIT 1", (location, location))
# # #                     lr = cur.fetchone()
# # #                     to_location_id = lr['id'] if lr and 'id' in lr.keys() else None
# # #                 except Exception:
# # #                     to_location_id = None

# # #             # insert ledger row
# # #             cur.execute("""
# # #                 INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, to_location_id, reference, batch_id, expiry_date, created_by, when_ts)
# # #                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
# # #             """, (sku, sku, qty, 'RECEIVE', to_location_id, grn_no, batch_id, expiry, data.get('confirmed_by','system')))

# # #         # mark receipt confirmed and save supplier email if provided
# # #         cur.execute("UPDATE receipts SET confirmed = 1, confirmed_at = datetime('now'), supplier_email = COALESCE(supplier_email, ?) WHERE id = ?",
# # #                     (data.get('supplier_email') or None, receipt_id))

# # #         conn.commit()

# # #         # generate PDF and update receipts.document_path
# # #         try:
# # #             # reload lines for PDF if receipt_lines table exists
# # #             try:
# # #                 cur.execute("SELECT sku, qty, unit, location FROM receipt_lines WHERE receipt_id = ?", (receipt_id,))
# # #                 pdf_rows = cur.fetchall()
# # #                 if pdf_rows:
# # #                     pdf_lines = [{'sku': r['sku'], 'qty': r['qty'], 'unit': r.get('unit'), 'location': r.get('location')} for r in pdf_rows]
# # #                 else:
# # #                     pdf_lines = [{'sku': l.get('sku'), 'qty': l.get('qty'), 'unit': l.get('unit'), 'location': l.get('location')} for l in lines]
# # #             except Exception:
# # #                 pdf_lines = [{'sku': l.get('sku'), 'qty': l.get('qty'), 'unit': l.get('unit'), 'location': l.get('location')} for l in lines]

# # #             supplier_for_email = data.get('supplier_email') or None
# # #             pdf_path = generate_pdf_for_receipt(grn_no, order_ref, supplier_for_email, pdf_lines)
# # #             app.logger.info("PDF generated at: %s", pdf_path)

# # #             try:
# # #                 cur.execute("UPDATE receipts SET document_path = ? WHERE id = ?", (pdf_path, receipt_id))
# # #                 conn.commit()
# # #             except Exception:
# # #                 app.logger.exception("Failed to update receipts.document_path for %s", receipt_id)
# # #         except Exception:
# # #             app.logger.exception("PDF generation failed for receipt %s", receipt_id)
# # #             pdf_path = None

# # #         # send email async if supplier email present and pdf created
# # #         smtp_cfg = {
# # #             'host': current_app.config.get('SMTP_HOST', 'smtp.example.com'),
# # #             'port': int(current_app.config.get('SMTP_PORT', 587)),
# # #             'username': current_app.config.get('SMTP_USER', 'user@example.com'),
# # #             'password': current_app.config.get('SMTP_PASS', 'secret'),
# # #             'use_tls': True
# # #         }
# # #         subject = f"Goods Received Confirmation {grn_no}"
# # #         body = f"Dear Supplier,\n\nWe confirm receipt of goods for GRN {grn_no} (Order {order_ref}). Please find attached the goods received note.\n\nRegards,\nWarehouse Team"
# # #         if supplier_for_email and pdf_path:
# # #             try:
# # #                 send_email_async(supplier_for_email, subject, body, pdf_path, smtp_cfg)
# # #             except Exception:
# # #                 app.logger.exception("Failed to start async email for receipt %s", receipt_id)

# # #         return jsonify({'status': 'ok', 'grn_no': grn_no, 'order_ref': order_ref, 'receipt_id': receipt_id}), 200

# # #     except Exception:
# # #         if conn:
# # #             try:
# # #                 conn.rollback()
# # #             except Exception:
# # #                 pass
# # #         app.logger.exception("Failed to process GRN")
# # #         return jsonify({'status': 'error', 'message': 'Failed to process GRN'}), 500
# # #     finally:
# # #         try:
# # #             if cur: cur.close()
# # #         except Exception:
# # #             pass
# # #         try:
# # #             if conn: conn.close()
# # #         except Exception:
# # #             pass

# # # @app.route('/api/receive', methods=['POST'])
# # # def api_receive():

# # #     app.logger.debug("Incoming /api/receive headers: %s", dict(request.headers))
# # #     app.logger.debug("Incoming /api/receive raw body: %s", request.get_data(as_text=True))
# # #     """
# # #     Accepts JSON:
# # #       { grn_no, supplier, po_ref, lines: [{ sku, qty, unit, batch_id, location, expiry, name, category, reorder_level }] }
# # #     Validates and inserts ledger rows, updates/creates items, and returns { status:'ok', grn_no:'...' }.
# # #     """
# # #     data = request.get_json(silent=True) or {}
# # #     grn_no = (data.get('grn_no') or '').strip()
# # #     supplier = (data.get('supplier') or '').strip()
# # #     po_ref = (data.get('po_ref') or '').strip()
# # #     lines = data.get('lines') or []

# # #     # generate GRN if not provided
# # #     if not grn_no:
# # #         grn_no = f"GRN-{datetime.utcnow().strftime('%Y%m%d')}-{int(datetime.utcnow().timestamp())}"

# # #     # basic header validation
# # #     if not supplier:
# # #         return jsonify({'status': 'error', 'message': 'Supplier is required'}), 400
# # #     if not lines or not any(l.get('sku') and float(l.get('qty', 0)) > 0 for l in lines):
# # #         return jsonify({'status': 'error', 'message': 'At least one valid line is required'}), 400

# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor()

# # #         # collect unique SKUs from payload
# # #         skus = sorted({(l.get('sku') or '').strip() for l in lines if l.get('sku')})
# # #         sku_exists = {}
# # #         if skus:
# # #             placeholders = ','.join('?' for _ in skus)
# # #             cur.execute(f"SELECT sku FROM items WHERE sku IN ({placeholders})", tuple(skus))
# # #             found_rows = cur.fetchall() or []
# # #             found = {r['sku'] for r in found_rows}
# # #             for s in skus:
# # #                 sku_exists[s] = (s in found)

# # #         # per-line validation
# # #         errors = {}
# # #         for idx, ln in enumerate(lines):
# # #             ln_sku = (ln.get('sku') or '').strip()
# # #             try:
# # #                 ln_qty = float(ln.get('qty') or 0)
# # #             except Exception:
# # #                 ln_qty = 0
# # #             line_errs = []
# # #             if not ln_sku:
# # #                 line_errs.append('SKU required')
# # #             elif ln_sku not in sku_exists:
# # #                 line_errs.append('SKU not provided')
# # #             elif not sku_exists.get(ln_sku, False):
# # #                 line_errs.append('Unknown SKU')
# # #             if ln_qty <= 0:
# # #                 line_errs.append('Quantity must be greater than zero')
# # #             if line_errs:
# # #                 errors[idx] = line_errs

# # #         if errors:
# # #             return jsonify({'status': 'error', 'message': 'Validation errors', 'errors': errors}), 400

# # #         # optional: insert GRN header if table exists (SQLite)
# # #         try:
# # #             cur.execute("INSERT INTO grn (grn_no, supplier, po_ref, created_at) VALUES (?, ?, ?, datetime('now'))", (grn_no, supplier, po_ref))
# # #         except Exception:
# # #             # ignore if grn table doesn't exist
# # #             pass

# # #         # Insert ledger rows and update/create items
# # #         for ln in lines:
# # #             sku = (ln.get('sku') or '').strip()
# # #             try:
# # #                 qty = float(ln.get('qty') or 0)
# # #             except Exception:
# # #                 qty = 0
# # #             unit = (ln.get('unit') or '').strip() or None
# # #             batch_id = (ln.get('batch_id') or '').strip() or None
# # #             location = (ln.get('location') or '').strip() or None
# # #             expiry = (ln.get('expiry') or '').strip() or None
# # #             name = (ln.get('name') or '').strip() or sku
# # #             category = (ln.get('category') or '').strip() or ''
# # #             reorder_level = ln.get('reorder_level') if ln.get('reorder_level') is not None else None

# # #             if not sku or qty <= 0:
# # #                 continue

# # #             # update cached on_hand; if no row updated, insert item
# # #             cur.execute("UPDATE items SET on_hand = on_hand + ? WHERE sku = ?", (qty, sku))
# # #             if cur.rowcount == 0:
# # #                 cur.execute(
# # #                     "INSERT INTO items (sku, name, unit, category, on_hand, reorder_level, created_at) VALUES (?,?,?,?,?,?,datetime('now'))",
# # #                     (sku, name, unit, category, int(qty), reorder_level)
# # #                 )

# # #             # insert ledger row
# # #             cur.execute("""
# # #                 INSERT INTO stock_ledger
# # #                   (sku, qty, txn_type, location_id, reference, batch_id, expiry_date, created_at)
# # #                 VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
# # #             """, (sku, qty, 'receive', location, grn_no, batch_id, expiry))

# # #         conn.commit()
# # #         return jsonify({'status': 'ok', 'grn_no': grn_no}), 200

# # #     except Exception:
# # #         if conn:
# # #             try:
# # #                 conn.rollback()
# # #             except Exception:
# # #                 pass
# # #         app.logger.exception("Failed to process GRN")
# # #         return jsonify({'status': 'error', 'message': 'Failed to process GRN'}), 500
# # #     finally:
# # #         try:
# # #             if cur: cur.close()
# # #         except Exception:
# # #             pass
# # #         try:
# # #             if conn: conn.close()
# # #         except Exception:
# # #             pass


# # # --- add these imports at top of app.py ---
# # # import sqlite3
# # # import threading
# # # import os
# # # from datetime import datetime
# # # from flask import current_app, request, jsonify
# # # from email.message import EmailMessage
# # # import smtplib
# # # from reportlab.lib.pagesizes import A4
# # # from reportlab.pdfgen import canvas
# # # import os




# # # # --- configuration (adjust if needed) ---
# # # DB_PATH = 'busia_wms.sqlite3'   # path to your sqlite DB
# # # BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# # # UPLOAD_DIR = os.path.join(BASE_DIR, 'generated_docs')
# # # os.makedirs(UPLOAD_DIR, exist_ok=True)

# # # # --- sequence helpers ---
# # # def next_sequence(name):
# # #     conn = sqlite3.connect(DB_PATH)
# # #     cur = conn.cursor()
# # #     cur.execute("BEGIN")
# # #     cur.execute("SELECT last FROM sequences WHERE name = ?", (name,))
# # #     row = cur.fetchone()
# # #     if row is None:
# # #         cur.execute("INSERT INTO sequences (name, last) VALUES (?, ?)", (name, 1))
# # #         val = 1
# # #     else:
# # #         val = row[0] + 1
# # #         cur.execute("UPDATE sequences SET last = ? WHERE name = ?", (val, name))
# # #     conn.commit()
# # #     conn.close()
# # #     return val

# # # def generate_grn_no():
# # #     seq = next_sequence('grn')
# # #     return f"GRN-{datetime.utcnow().strftime('%Y%m%d')}-{seq:04d}"

# # # def generate_order_ref():
# # #     seq = next_sequence('order_ref')
# # #     return f"ORD-{datetime.utcnow().strftime('%Y%m%d')}-{seq:04d}"

# # # # --- PDF generation ---
# # # def generate_pdf_for_receipt(grn_no, order_ref, supplier, lines):
# # #     filename = f"{grn_no}.pdf"
# # #     path = os.path.join(UPLOAD_DIR, filename)
# # #     c = canvas.Canvas(path, pagesize=A4)
# # #     c.setFont("Helvetica-Bold", 14)
# # #     c.drawString(40, 800, f"Goods Received Note {grn_no}")
# # #     c.setFont("Helvetica", 10)
# # #     c.drawString(40, 780, f"Date: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
# # #     c.drawString(40, 760, f"Order Ref: {order_ref}")
# # #     c.drawString(40, 740, f"Supplier: {supplier or ''}")
# # #     y = 720
# # #     c.setFont("Helvetica-Bold", 10)
# # #     c.drawString(40, y, "SKU")
# # #     c.drawString(200, y, "Qty")
# # #     c.drawString(260, y, "Unit")
# # #     c.drawString(320, y, "Location")
# # #     c.setFont("Helvetica", 10)
# # #     y -= 20
# # #     for line in lines:
# # #         c.drawString(40, y, str(line.get('sku','')))
# # #         c.drawString(200, y, str(line.get('qty','')))
# # #         c.drawString(260, y, str(line.get('unit','')))
# # #         c.drawString(320, y, str(line.get('location','')))
# # #         y -= 18
# # #         if y < 60:
# # #             c.showPage()
# # #             y = 800
# # #     c.showPage()
# # #     c.save()
# # #     return path

# # # # --- email helpers ---
# # # def send_email_with_attachment(to_email, subject, body, attachment_path, smtp_cfg):
# # #     msg = EmailMessage()
# # #     msg['Subject'] = subject
# # #     msg['From'] = smtp_cfg['username']
# # #     msg['To'] = to_email
# # #     msg.set_content(body)
# # #     with open(attachment_path, 'rb') as f:
# # #         data = f.read()
# # #     msg.add_attachment(data, maintype='application', subtype='pdf', filename=os.path.basename(attachment_path))

# # #     if smtp_cfg.get('use_tls', True):
# # #         server = smtplib.SMTP(smtp_cfg['host'], smtp_cfg['port'])
# # #         server.starttls()
# # #     else:
# # #         server = smtplib.SMTP_SSL(smtp_cfg['host'], smtp_cfg['port'])
# # #     server.login(smtp_cfg['username'], smtp_cfg['password'])
# # #     server.send_message(msg)
# # #     server.quit()

# # # def send_email_async(to_email, subject, body, attachment_path, smtp_cfg):
# # #     t = threading.Thread(target=send_email_with_attachment, args=(to_email, subject, body, attachment_path, smtp_cfg))
# # #     t.daemon = True
# # #     t.start()

# # # # --- confirm endpoint (receipts / receipt_lines) ---
# # # @app.route('/api/receive/confirm', methods=['POST'])
# # # def api_receive_confirm():
# # #     payload = request.get_json() or {}
# # #     receipt_id = payload.get('receipt_id') or payload.get('grn_id')
# # #     if not receipt_id:
# # #         return jsonify({'status':'error','message':'Missing receipt_id'}), 400

# # #     conn = sqlite3.connect(DB_PATH)
# # #     cur = conn.cursor()
# # #     try:
# # #         # load header
# # #         cur.execute("SELECT id, grn_no, order_ref, supplier_email, supplier FROM receipts WHERE id = ?", (receipt_id,))
# # #         row = cur.fetchone()
# # #         if not row:
# # #             return jsonify({'status':'error','message':'Receipt not found'}), 404
# # #         _, existing_grn_no, existing_order_ref, supplier_email, supplier_name = row

# # #         # generate numbers if missing
# # #         grn_no = existing_grn_no or generate_grn_no()
# # #         order_ref = existing_order_ref or generate_order_ref()
# # #         if not existing_grn_no:
# # #             cur.execute("UPDATE receipts SET grn_no = ? WHERE id = ?", (grn_no, receipt_id))
# # #         if not existing_order_ref:
# # #             cur.execute("UPDATE receipts SET order_ref = ? WHERE id = ?", (order_ref, receipt_id))

# # #         # load lines
# # #         cur.execute("SELECT sku, qty, unit, location, batch_id, expiry FROM receipt_lines WHERE receipt_id = ?", (receipt_id,))
# # #         lines = [{'sku':r[0],'qty':r[1],'unit':r[2],'location':r[3],'batch_id':r[4],'expiry':r[5]} for r in cur.fetchall()]

# # #         # insert ledger rows and update items.on_hand
# # #         for line in lines:
# # #             loc_code = line.get('location')
# # #             cur.execute("SELECT id FROM locations WHERE code = ? OR name = ? LIMIT 1", (loc_code, loc_code))
# # #             loc_row = cur.fetchone()
# # #             to_location_id = loc_row[0] if loc_row else None

# # #             cur.execute("""
# # #                 INSERT INTO stock_ledger (sku, item_sku, qty, txn_type, to_location_id, reference, batch_id, expiry_date, created_by, when_ts)
# # #                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
# # #             """, (line['sku'], line['sku'], line['qty'], 'RECEIVE', to_location_id, grn_no, line.get('batch_id'), line.get('expiry'), payload.get('confirmed_by','system')))

# # #             cur.execute("UPDATE items SET on_hand = COALESCE(on_hand,0) + ? WHERE sku = ?", (line['qty'], line['sku']))

# # #         # mark confirmed
# # #         cur.execute("UPDATE receipts SET confirmed = 1, confirmed_at = datetime('now'), supplier_email = COALESCE(supplier_email, ?) WHERE id = ?", (supplier_email or payload.get('supplier_email'), receipt_id))
# # #         conn.commit()

# # #         # generate PDF and save path
# # #         supplier_for_email = supplier_email or payload.get('supplier_email') or supplier_name
# # #         pdf_path = generate_pdf_for_receipt(grn_no, order_ref, supplier_for_email, lines)
# # #         cur.execute("UPDATE receipts SET document_path = ? WHERE id = ?", (pdf_path, receipt_id))
# # #         conn.commit()

# # #         # send email async if supplier email present
# # #         smtp_cfg = {
# # #             'host': current_app.config.get('SMTP_HOST', 'smtp.example.com'),
# # #             'port': current_app.config.get('SMTP_PORT', 587),
# # #             'username': current_app.config.get('SMTP_USER', 'user@example.com'),
# # #             'password': current_app.config.get('SMTP_PASS', 'secret'),
# # #             'use_tls': True
# # #         }
# # #         subject = f"Goods Received Confirmation {grn_no}"
# # #         body = f"Dear Supplier,\n\nWe confirm receipt of goods for GRN {grn_no} (Order {order_ref}). Please find attached the goods received note.\n\nRegards,\nWarehouse Team"
# # #         if supplier_for_email:
# # #             send_email_async(supplier_for_email, subject, body, pdf_path, smtp_cfg)

# # #         return jsonify({'status':'ok','message':'Receipt confirmed','grn_no':grn_no,'order_ref':order_ref}), 200

# # #     except Exception as e:
# # #         conn.rollback()
# # #         current_app.logger.exception("Failed to confirm receipt")
# # #         return jsonify({'status':'error','message':'Failed to process confirmation','detail':str(e)}), 500
# # #     finally:
# # #         conn.close()
# # # import os
# # # import threading
# # # import sqlite3
# # # import smtplib
# # # from email.message import EmailMessage
# # # from datetime import datetime
# # # from flask import current_app

# # # # PDF library
# # # from reportlab.lib.pagesizes import A4
# # # from reportlab.pdfgen import canvas

# # # # Ensure upload dir is absolute and exists
# # # BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# # # UPLOAD_DIR = os.path.join(BASE_DIR, 'generated_docs')
# # # os.makedirs(UPLOAD_DIR, exist_ok=True)

# # # DB_PATH = os.path.join(BASE_DIR, 'busia_wms.sqlite3')  # adjust if your DB path differs

# # # # --- sequence helpers (sqlite) ---
# # # def next_sequence(name):
# # #     conn = sqlite3.connect(DB_PATH)
# # #     conn.row_factory = sqlite3.Row
# # #     cur = conn.cursor()
# # #     cur.execute("BEGIN")
# # #     cur.execute("SELECT last FROM sequences WHERE name = ?", (name,))
# # #     row = cur.fetchone()
# # #     if row is None:
# # #         cur.execute("INSERT INTO sequences (name, last) VALUES (?, ?)", (name, 1))
# # #         val = 1
# # #     else:
# # #         val = int(row['last']) + 1
# # #         cur.execute("UPDATE sequences SET last = ? WHERE name = ?", (val, name))
# # #     conn.commit()
# # #     conn.close()
# # #     return val

# # # def generate_grn_no():
# # #     seq = next_sequence('grn')
# # #     return f"GRN-{datetime.utcnow().strftime('%Y%m%d')}-{seq:04d}"

# # # def generate_order_ref():
# # #     seq = next_sequence('order_ref')
# # #     return f"ORD-{datetime.utcnow().strftime('%Y%m%d')}-{seq:04d}"

# # # # --- PDF generation helper ---
# # # def generate_pdf_for_receipt(grn_no, order_ref, supplier, lines):
# # #     filename = f"{grn_no}.pdf"
# # #     path = os.path.join(UPLOAD_DIR, filename)
# # #     c = canvas.Canvas(path, pagesize=A4)
# # #     c.setFont("Helvetica-Bold", 14)
# # #     c.drawString(40, 800, f"Goods Received Note {grn_no}")
# # #     c.setFont("Helvetica", 10)
# # #     c.drawString(40, 780, f"Date: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
# # #     c.drawString(40, 765, f"Order Ref: {order_ref}")
# # #     c.drawString(40, 750, f"Supplier: {supplier or ''}")
# # #     y = 730
# # #     c.setFont("Helvetica-Bold", 10)
# # #     c.drawString(40, y, "SKU")
# # #     c.drawString(200, y, "Qty")
# # #     c.drawString(260, y, "Unit")
# # #     c.drawString(320, y, "Location")
# # #     c.setFont("Helvetica", 10)
# # #     y -= 18
# # #     for line in lines:
# # #         c.drawString(40, y, str(line.get('sku','')))
# # #         c.drawString(200, y, str(line.get('qty','')))
# # #         c.drawString(260, y, str(line.get('unit','')))
# # #         c.drawString(320, y, str(line.get('location','')))
# # #         y -= 16
# # #         if y < 60:
# # #             c.showPage()
# # #             y = 800
# # #     c.showPage()
# # #     c.save()
# # #     return path

# # # # --- email helpers ---
# # # def send_email_with_attachment(to_email, subject, body, attachment_path, smtp_cfg):
# # #     msg = EmailMessage()
# # #     msg['Subject'] = subject
# # #     msg['From'] = smtp_cfg['username']
# # #     msg['To'] = to_email
# # #     msg.set_content(body)
# # #     with open(attachment_path, 'rb') as f:
# # #         data = f.read()
# # #     msg.add_attachment(data, maintype='application', subtype='pdf', filename=os.path.basename(attachment_path))

# # #     if smtp_cfg.get('use_tls', True):
# # #         server = smtplib.SMTP(smtp_cfg['host'], smtp_cfg['port'])
# # #         server.starttls()
# # #     else:
# # #         server = smtplib.SMTP_SSL(smtp_cfg['host'], smtp_cfg['port'])
# # #     server.login(smtp_cfg['username'], smtp_cfg['password'])
# # #     server.send_message(msg)
# # #     server.quit()

# # # def send_email_async(to_email, subject, body, attachment_path, smtp_cfg):
# # #     t = threading.Thread(target=send_email_with_attachment, args=(to_email, subject, body, attachment_path, smtp_cfg))
# # #     t.daemon = True
# # #     t.start()



# # # from datetime import datetime
# # # from flask import request, jsonify

# # # @app.route('/receive')
# # # def receive():
# # #     """
# # #     Render the receive goods page. Supplies:
# # #       - items: list of {sku, name, unit}
# # #       - locations: list of location names/ids
# # #     """
# # #     conn = None
# # #     cur = None
# # #     items = []
# # #     locations = []
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor(dictionary=True)

# # #         # items for select
# # #         cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
# # #         items = cur.fetchall() or []

# # #         # try locations table, fallback to distinct location_id in stock_ledger
# # #         try:
# # #             cur.execute("SELECT name FROM locations ORDER BY name ASC")
# # #             locations = [r['name'] for r in cur.fetchall() or []]
# # #         except Exception:
# # #             cur.execute("SELECT DISTINCT location_id FROM stock_ledger WHERE location_id IS NOT NULL")
# # #             locations = [r['location_id'] for r in cur.fetchall() or []]

# # #     except Exception:
# # #         app.logger.exception("Failed to load receive page data")
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()

# # #     return render_template('receive.html', items=items, locations=locations, user=session.get('username'))

# # # from datetime import datetime
# # # from flask import request, jsonify

# # # @app.route('/api/receive', methods=['POST'])
# # # def api_receive():
# # #     """
# # #     Accepts JSON:
# # #       { grn_no, supplier, po_ref, lines: [{ sku, qty, unit, batch_id, location, expiry }] }
# # #     Validates SKU existence per-line and returns per-line errors if any.
# # #     On success inserts stock_ledger rows and returns { status:'ok', grn_no:'...' }.
# # #     """
# # #     data = request.get_json(silent=True) or {}
# # #     grn_no = (data.get('grn_no') or '').strip()
# # #     supplier = (data.get('supplier') or '').strip()
# # #     po_ref = (data.get('po_ref') or '').strip()
# # #     lines = data.get('lines') or []

# # #     # generate GRN if not provided
# # #     if not grn_no:
# # #         grn_no = f"GRN-{datetime.utcnow().strftime('%Y%m%d')}-{int(datetime.utcnow().timestamp())}"

# # #     # basic header validation
# # #     if not supplier:
# # #         return jsonify({'status': 'error', 'message': 'Supplier is required'}), 400
# # #     if not lines or not any(l.get('sku') and float(l.get('qty', 0)) > 0 for l in lines):
# # #         return jsonify({'status': 'error', 'message': 'At least one valid line is required'}), 400

# # #     # Validate SKUs and other per-line checks
# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor(dictionary=True)

# # #         # collect unique SKUs from payload
# # #         skus = sorted({(l.get('sku') or '').strip() for l in lines if l.get('sku')})
# # #         sku_exists = {}
# # #         if skus:
# # #             # query items table for these SKUs
# # #             format_strings = ','.join(['%s'] * len(skus))
# # #             cur.execute(f"SELECT sku FROM items WHERE sku IN ({format_strings})", tuple(skus))
# # #             found = {r['sku'] for r in cur.fetchall() or []}
# # #             for s in skus:
# # #                 sku_exists[s] = (s in found)

# # #         # build per-line errors
# # #         errors = {}
# # #         for idx, ln in enumerate(lines):
# # #             ln_sku = (ln.get('sku') or '').strip()
# # #             ln_qty = 0
# # #             try:
# # #                 ln_qty = float(ln.get('qty') or 0)
# # #             except Exception:
# # #                 ln_qty = 0
# # #             line_errs = []
# # #             if not ln_sku:
# # #                 line_errs.append('SKU required')
# # #             elif ln_sku not in sku_exists:
# # #                 # SKU not present in payload unique set (empty) -> treat as missing
# # #                 line_errs.append('SKU not provided')
# # #             elif not sku_exists.get(ln_sku, False):
# # #                 line_errs.append('Unknown SKU')
# # #             if ln_qty <= 0:
# # #                 line_errs.append('Quantity must be greater than zero')
# # #             if line_errs:
# # #                 errors[idx] = line_errs

# # #         if errors:
# # #             return jsonify({'status': 'error', 'message': 'Validation errors', 'errors': errors}), 400

# # #         # optional: insert GRN header if table exists
# # #         try:
# # #             cur.execute("""
# # #                 INSERT INTO grn (grn_no, supplier, po_ref, created_at)
# # #                 VALUES (%s, %s, %s, NOW())
# # #             """, (grn_no, supplier, po_ref))
# # #         except Exception:
# # #             # ignore if grn table doesn't exist
# # #             pass

# # #         # Insert ledger rows for each line (positive qty)
# # #         for ln in lines:
# # #             sku = (ln.get('sku') or '').strip()
# # #             try:
# # #                 qty = float(ln.get('qty') or 0)
# # #             except Exception:
# # #                 qty = 0
# # #             unit = (ln.get('unit') or '').strip() or None
# # #             batch_id = (ln.get('batch_id') or '').strip() or None
# # #             location = (ln.get('location') or '').strip() or None
# # #             expiry = (ln.get('expiry') or '').strip() or None

# # #             if not sku or qty <= 0:
# # #                 continue

# # #             cur.execute("""
# # #                 INSERT INTO stock_ledger
# # #                   (sku, qty, txn_type, location_id, reference, batch_id, expiry_date, created_at)
# # #                 VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
# # #             """, (sku, qty, 'receive', location, grn_no, batch_id, expiry))

# # #         conn.commit()
# # #         return jsonify({'status': 'ok', 'grn_no': grn_no})
# # #     except Exception:
# # #         if conn:
# # #             conn.rollback()
# # #         app.logger.exception("Failed to process GRN")
# # #         return jsonify({'status': 'error', 'message': 'Failed to process GRN'}), 500
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()



# # from datetime import datetime
# # from flask import request, jsonify

# # @app.route('/issue')
# # def issue():
# #     """
# #     Render the issue page with items and locations for selects.
# #     Template expects: items, locations, user
# #     """
# #     conn = None
# #     cur = None
# #     items = []
# #     locations = []
# #     try:
# #         conn = get_conn()
# #         cur = conn.cursor(dictionary=True)
# #         cur.execute("SELECT sku, name, unit FROM items ORDER BY name ASC")
# #         items = cur.fetchall() or []

# #         # try locations table first, fallback to distinct location_id
# #         try:
# #             cur.execute("SELECT name FROM locations ORDER BY name ASC")
# #             locations = [r['name'] for r in cur.fetchall() or []]
# #         except Exception:
# #             cur.execute("SELECT DISTINCT location_id FROM stock_ledger WHERE location_id IS NOT NULL")
# #             locations = [r['location_id'] for r in cur.fetchall() or []]
# #     except Exception:
# #         app.logger.exception("Failed to load issue page data")
# #     finally:
# #         if cur:
# #             cur.close()
# #         if conn:
# #             conn.close()

# #     return render_template('issue.html', items=items, locations=locations, user=session.get('username'))


# # @app.route('/api/issue', methods=['POST'])
# # def api_issue():
# #     """
# #     Accepts JSON payload:
# #       {
# #         delivery_no (optional),
# #         order_ref (optional),
# #         recipient, address, vehicle_reg, driver_name, remarks,
# #         lines: [{ sku, qty, unit, location, batch_id, expiry }]
# #       }

# #     Returns:
# #       - 200 { status:'ok', delivery_no: 'DN-20260818-1072', order_ref: 'PO-20260818-2500' }
# #       - 400 { status:'error', message:'...', errors: { line_index: ['err1','err2'] } }
# #       - 500 on server error
# #     """
# #     data = request.get_json(silent=True) or {}
# #     delivery_no = (data.get('delivery_no') or '').strip()
# #     order_ref = (data.get('order_ref') or '').strip()
# #     recipient = (data.get('recipient') or '').strip()
# #     address = (data.get('address') or '').strip()
# #     vehicle_reg = (data.get('vehicle_reg') or '').strip()
# #     driver_name = (data.get('driver_name') or '').strip()
# #     remarks = (data.get('remarks') or '').strip()
# #     lines = data.get('lines') or []

# #     # auto-generate delivery_no and order_ref if missing
# #     now = datetime.utcnow()
# #     if not delivery_no:
# #         delivery_no = f"DN-{now.strftime('%Y%m%d')}-{int(now.timestamp()) % 10000}"
# #     if not order_ref:
# #         order_ref = f"PO-{now.strftime('%Y%m%d')}-{int(now.timestamp()) % 10000}"

# #     # header validation
# #     if not recipient:
# #         return jsonify({'status':'error','message':'Recipient name is required'}), 400
# #     if not lines or not any(l.get('sku') and float(l.get('qty', 0)) > 0 for l in lines):
# #         return jsonify({'status':'error','message':'At least one valid line is required'}), 400

# #     conn = None
# #     cur = None
# #     try:
# #         conn = get_conn()
# #         cur = conn.cursor(dictionary=True)

# #         # Validate SKUs in bulk
# #         payload_skus = sorted({(l.get('sku') or '').strip() for l in lines if l.get('sku')})
# #         sku_exists = {}
# #         if payload_skus:
# #             placeholders = ','.join(['%s'] * len(payload_skus))
# #             cur.execute(f"SELECT sku FROM items WHERE sku IN ({placeholders})", tuple(payload_skus))
# #             found = {r['sku'] for r in cur.fetchall() or []}
# #             for s in payload_skus:
# #                 sku_exists[s] = (s in found)

# #         # per-line validation
# #         errors = {}
# #         for idx, ln in enumerate(lines):
# #             ln_sku = (ln.get('sku') or '').strip()
# #             try:
# #                 ln_qty = float(ln.get('qty') or 0)
# #             except Exception:
# #                 ln_qty = 0
# #             line_errs = []
# #             if not ln_sku:
# #                 line_errs.append('SKU required')
# #             elif ln_sku not in sku_exists:
# #                 line_errs.append('SKU not provided in payload')
# #             elif not sku_exists.get(ln_sku, False):
# #                 line_errs.append('Unknown SKU')
# #             if ln_qty <= 0:
# #                 line_errs.append('Quantity must be greater than zero')
# #             # optional: validate location exists if you want (skip for now)
# #             if line_errs:
# #                 errors[idx] = line_errs

# #         if errors:
# #             return jsonify({'status':'error','message':'Validation errors', 'errors': errors}), 400

# #         # Optional: insert delivery header into a delivery table if present
# #         try:
# #             cur.execute("""
# #                 INSERT INTO deliveries (delivery_no, order_ref, recipient, address, vehicle_reg, driver_name, remarks, created_at)
# #                 VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
# #             """, (delivery_no, order_ref, recipient, address, vehicle_reg, driver_name, remarks))
# #         except Exception:
# #             # ignore if deliveries table doesn't exist
# #             pass

# #         # Insert ledger rows for each line (negative qty)
# #         for ln in lines:
# #             sku = (ln.get('sku') or '').strip()
# #             try:
# #                 qty = float(ln.get('qty') or 0)
# #             except Exception:
# #                 qty = 0
# #             location = (ln.get('location') or '').strip() or None
# #             batch_id = (ln.get('batch_id') or '').strip() or None
# #             expiry = (ln.get('expiry') or '').strip() or None

# #             if not sku or qty <= 0:
# #                 continue

# #             cur.execute("""
# #                 INSERT INTO stock_ledger (sku, qty, txn_type, location_id, reference, batch_id, expiry_date, created_at)
# #                 VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
# #             """, (sku, -abs(qty), 'issue', location, delivery_no, batch_id, expiry))

# #         conn.commit()
# #         return jsonify({'status':'ok', 'delivery_no': delivery_no, 'order_ref': order_ref})
# #     except Exception:
# #         if conn:
# #             conn.rollback()
# #         app.logger.exception("Failed to create issue")
# #         return jsonify({'status':'error','message':'Failed to issue goods'}), 500
# #     finally:
# #         if cur:
# #             cur.close()
# #         if conn:
# #             conn.close()

# # # -------------------------
# # # Ledger page (recent)
# # # -------------------------
# # @app.route('/ledger')
# # def ledger():
# #     conn = None
# #     cur = None
# #     rows = []
# #     try:
# #         conn = get_conn()
# #         cur = conn.cursor(dictionary=True)
# #         cur.execute("""
# #             SELECT created_at, txn_type AS movement_type, sku, location_id, qty, reference, created_by AS username
# #             FROM stock_ledger
# #             ORDER BY created_at DESC
# #             LIMIT 200
# #         """)
# #         rows = cur.fetchall() or []
# #     except Exception:
# #         app.logger.exception("Failed to load ledger")
# #     finally:
# #         if cur:
# #             cur.close()
# #         if conn:
# #             conn.close()
# #     return render_template('ledger.html', rows=rows, user=session.get('username'))


# # import csv
# # import io
# # from flask import make_response

# # # @app.route('/locations')
# # # def locations():
# # #     """Render locations page with bin/rack mapping cards."""
# # #     conn = None
# # #     cur = None
# # #     rows = []
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor(dictionary=True)
# # #         cur.execute("""
# # #             SELECT id, code, name, type, capacity, description
# # #             FROM locations
# # #             ORDER BY name ASC
# # #         """)
# # #         rows = cur.fetchall() or []
# # #     except Exception:
# # #         app.logger.exception("Failed to load locations")
# # #         rows = []
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()

# # #     return render_template('locations.html', locations=rows, user=session.get('username'))


# # # @app.route('/api/locations', methods=['POST'])
# # # def api_create_location():
# # #     """
# # #     Create a new location.
# # #     Expects JSON: { code, name, type, capacity, description }
# # #     Returns: { status: 'ok', location: {...} } or { status:'error', message:'...' }
# # #     """
# # #     data = request.get_json(silent=True) or {}
# # #     code = (data.get('code') or '').strip()
# # #     name = (data.get('name') or '').strip()
# # #     loc_type = (data.get('type') or '').strip()
# # #     try:
# # #         capacity = int(data.get('capacity') or 0)
# # #     except Exception:
# # #         capacity = 0
# # #     description = (data.get('description') or '').strip()

# # #     if not code or not name:
# # #         return jsonify({'status': 'error', 'message': 'Code and name are required'}), 400

# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor(dictionary=True)

# # #         # prevent duplicate code
# # #         cur.execute("SELECT COUNT(1) AS cnt FROM locations WHERE code = %s", (code,))
# # #         if cur.fetchone().get('cnt', 0) > 0:
# # #             return jsonify({'status': 'error', 'message': 'Location code already exists'}), 400

# # #         cur.execute("""
# # #             INSERT INTO locations (code, name, type, capacity, description, created_at)
# # #             VALUES (%s, %s, %s, %s, %s, NOW())
# # #         """, (code, name, loc_type, capacity, description))
# # #         conn.commit()

# # #         # return created row (id may not be available without SELECT; do a select)
# # #         cur.execute("SELECT id, code, name, type, capacity, description FROM locations WHERE code = %s", (code,))
# # #         loc = cur.fetchone() or {
# # #             'id': None, 'code': code, 'name': name, 'type': loc_type, 'capacity': capacity, 'description': description
# # #         }

# # #         return jsonify({'status': 'ok', 'location': loc})
# # #     except Exception:
# # #         if conn:
# # #             conn.rollback()
# # #         app.logger.exception("Failed to create location")
# # #         return jsonify({'status': 'error', 'message': 'Failed to create location'}), 500
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()


# # # @app.route('/export_locations')
# # # def export_locations():
# # #     """Export locations as CSV for download."""
# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor(dictionary=True)
# # #         cur.execute("SELECT code, name, type, capacity, description FROM locations ORDER BY name ASC")
# # #         rows = cur.fetchall() or []

# # #         si = io.StringIO()
# # #         writer = csv.writer(si)
# # #         writer.writerow(['Code', 'Name', 'Type', 'Capacity', 'Description'])
# # #         for r in rows:
# # #             writer.writerow([r.get('code',''), r.get('name',''), r.get('type',''), r.get('capacity',0), r.get('description','')])

# # #         output = make_response(si.getvalue())
# # #         output.headers["Content-Disposition"] = "attachment; filename=locations.csv"
# # #         output.headers["Content-type"] = "text/csv"
# # #         return output
# # #     except Exception:
# # #         app.logger.exception("Failed to export locations")
# # #         return redirect(url_for('locations'))
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()
# # @app.route('/locations')
# # def locations():
# #     """Render locations page with bin/rack mapping cards."""
# #     conn = None
# #     cur = None
# #     rows = []
# #     try:
# #         conn = get_conn()
# #         cur = conn.cursor()
# #         cur.execute("""
# #             SELECT id, code, name, type, capacity, description
# #             FROM locations
# #             ORDER BY name ASC
# #         """)
# #         rows = cur.fetchall() or []
# #     except Exception:
# #         app.logger.exception("Failed to load locations")
# #         rows = []
# #     finally:
# #         if cur: cur.close()
# #         if conn: conn.close()

# #     return render_template('locations.html', locations=rows, user=session.get('username'))

# # @app.route('/api/locations', methods=['POST'])
# # def api_create_location():
# #     """
# #     Create a new location.
# #     Accepts JSON: { code, name, type, capacity, description }
# #     If code is empty, server generates a unique code.
# #     """
# #     data = request.get_json(silent=True) or {}
# #     code = (data.get('code') or '').strip()
# #     name = (data.get('name') or '').strip()
# #     loc_type = (data.get('type') or '').strip() or 'Storage'
# #     try:
# #         capacity = int(data.get('capacity') or 0)
# #     except Exception:
# #         capacity = 0
# #     description = (data.get('description') or '').strip()

# #     if not name:
# #         return jsonify({'status': 'error', 'message': 'Name is required'}), 400

# #     conn = None
# #     cur = None
# #     try:
# #         conn = get_conn()
# #         cur = conn.cursor()

# #         # If code provided, validate uniqueness
# #         if code:
# #             cur.execute("SELECT COUNT(1) AS cnt FROM locations WHERE code = ?", (code,))
# #             row = cur.fetchone()
# #             if row and row['cnt'] > 0:
# #                 return jsonify({'status': 'error', 'message': 'Location code already exists'}), 400
# #         else:
# #             # Auto-generate code: TYPE_ABBR-YYYYMMDDHHMMSS
# #             # Use first 2-4 letters of type (uppercase) as prefix
# #             prefix = ''.join([c for c in loc_type.upper() if c.isalnum()])[:4] or 'LOC'
# #             ts = datetime.utcnow().strftime('%Y%m%d%H%M%S')
# #             code = f"{prefix}-{ts}"

# #             # Ensure uniqueness (very unlikely collision, but check)
# #             cur.execute("SELECT COUNT(1) AS cnt FROM locations WHERE code = ?", (code,))
# #             row = cur.fetchone()
# #             if row and row['cnt'] > 0:
# #                 # fallback to include microseconds
# #                 ts = datetime.utcnow().strftime('%Y%m%d%H%M%S%f')
# #                 code = f"{prefix}-{ts}"

# #         # Insert row
# #         cur.execute("""
# #             INSERT INTO locations (code, name, type, capacity, description, created_at)
# #             VALUES (?, ?, ?, ?, ?, datetime('now'))
# #         """, (code, name, loc_type, capacity, description))
# #         conn.commit()

# #         # Return created row
# #         cur.execute("SELECT id, code, name, type, capacity, description FROM locations WHERE code = ?", (code,))
# #         loc = cur.fetchone()
# #         return jsonify({'status': 'ok', 'location': dict(loc) if loc else {
# #             'id': None, 'code': code, 'name': name, 'type': loc_type, 'capacity': capacity, 'description': description
# #         }}), 201

# #     except Exception:
# #         if conn:
# #             try:
# #                 conn.rollback()
# #             except Exception:
# #                 pass
# #         app.logger.exception("Failed to create location")
# #         return jsonify({'status': 'error', 'message': 'Failed to create location'}), 500
# #     finally:
# #         if cur: cur.close()
# #         if conn: conn.close()



# # @app.route('/export_locations')
# # def export_locations():
# #     """Export locations as CSV for download."""
# #     conn = None
# #     cur = None
# #     try:
# #         conn = get_conn()
# #         cur = conn.cursor()
# #         cur.execute("SELECT code, name, type, capacity, description FROM locations ORDER BY name ASC")
# #         rows = cur.fetchall() or []

# #         si = io.StringIO()
# #         writer = csv.writer(si)
# #         writer.writerow(['Code', 'Name', 'Type', 'Capacity', 'Description'])
# #         for r in rows:
# #             writer.writerow([r['code'], r['name'], r['type'], r['capacity'], r['description']])

# #         output = make_response(si.getvalue())
# #         output.headers["Content-Disposition"] = "attachment; filename=locations.csv"
# #         output.headers["Content-type"] = "text/csv"
# #         return output
# #     except Exception:
# #         app.logger.exception("Failed to export locations")
# #         return redirect(url_for('locations'))
# #     finally:
# #         if cur: cur.close()
# #         if conn: conn.close()

# # @app.route('/api/locations/<string:code>', methods=['PUT'])
# # def api_update_location(code):
# #     data = request.get_json(silent=True) or {}
# #     new_code = (data.get('code') or '').strip()
# #     name = (data.get('name') or '').strip()
# #     loc_type = (data.get('type') or '').strip() or 'Storage'
# #     try:
# #         capacity = int(data.get('capacity') or 0)
# #     except Exception:
# #         capacity = 0
# #     description = (data.get('description') or '').strip()

# #     if not name:
# #         return jsonify({'status': 'error', 'message': 'Name is required'}), 400

# #     conn = None
# #     cur = None
# #     try:
# #         conn = get_conn()
# #         cur = conn.cursor()

# #         # ensure original exists
# #         cur.execute("SELECT id FROM locations WHERE code = ?", (code,))
# #         row = cur.fetchone()
# #         if not row:
# #             return jsonify({'status': 'error', 'message': 'Location not found'}), 404

# #         # if new_code provided and different, ensure uniqueness
# #         if new_code and new_code != code:
# #             cur.execute("SELECT COUNT(1) AS cnt FROM locations WHERE code = ?", (new_code,))
# #             r = cur.fetchone()
# #             if r and r['cnt'] > 0:
# #                 return jsonify({'status': 'error', 'message': 'New code already exists'}), 400
# #         final_code = new_code or code

# #         # Try update including description; fallback if column missing
# #         try:
# #             cur.execute("""
# #                 UPDATE locations
# #                 SET code = ?, name = ?, type = ?, capacity = ?, description = ?
# #                 WHERE code = ?
# #             """, (final_code, name, loc_type, capacity, description, code))
# #         except sqlite3.OperationalError:
# #             # fallback without description
# #             cur.execute("""
# #                 UPDATE locations
# #                 SET code = ?, name = ?, type = ?, capacity = ?
# #                 WHERE code = ?
# #             """, (final_code, name, loc_type, capacity, code))

# #         conn.commit()
# #         cur.execute("SELECT id, code, name, type, capacity, description FROM locations WHERE code = ?", (final_code,))
# #         loc = cur.fetchone()
# #         return jsonify({'status': 'ok', 'location': dict(loc) if loc else {'code': final_code, 'name': name, 'type': loc_type, 'capacity': capacity, 'description': description}}), 200
# #     except Exception:
# #         if conn:
# #             try:
# #                 conn.rollback()
# #             except Exception:
# #                 pass
# #         app.logger.exception("Failed to update location")
# #         return jsonify({'status': 'error', 'message': 'Failed to update location'}), 500
# #     finally:
# #         if cur: cur.close()
# #         if conn: conn.close()


# # @app.route('/api/locations/<string:code>', methods=['DELETE'])
# # def api_delete_location(code):
# #     conn = None
# #     cur = None
# #     try:
# #         conn = get_conn()
# #         cur = conn.cursor()
# #         cur.execute("SELECT id FROM locations WHERE code = ?", (code,))
# #         if not cur.fetchone():
# #             return jsonify({'status': 'error', 'message': 'Location not found'}), 404

# #         # Optionally: check for dependent records (stock_ledger, items referencing location) before delete
# #         # Example: prevent delete if stock exists at location
# #         try:
# #             cur.execute("SELECT COUNT(1) AS cnt FROM stock_ledger WHERE location_id = ?", (code,))
# #             r = cur.fetchone()
# #             if r and r['cnt'] > 0:
# #                 return jsonify({'status': 'error', 'message': 'Cannot delete location with stock movements. Clear stock first.'}), 400
# #         except Exception:
# #             # if stock_ledger doesn't exist or query fails, continue with delete
# #             pass

# #         cur.execute("DELETE FROM locations WHERE code = ?", (code,))
# #         conn.commit()
# #         return jsonify({'status': 'ok'}), 200
# #     except Exception:
# #         if conn:
# #             try:
# #                 conn.rollback()
# #             except Exception:
# #                 pass
# #         app.logger.exception("Failed to delete location")
# #         return jsonify({'status': 'error', 'message': 'Failed to delete location'}), 500
# #     finally:
# #         if cur: cur.close()
# #         if conn: conn.close()


# # if __name__ == '__main__':
# #     app.run(host='0.0.0.0', port=int(os.getenv('PORT', 5000)), debug=True)






# # # # export FLASK_SECRET="replace-with-secret"
# # # export SQLITE_PATH="/path/to/busia_wms.sqlite3"
# # # export BUSIA_SMTP_HOST="smtp.example.com"
# # # export BUSIA_SMTP_PORT="587"
# # # export BUSIA_SMTP_USER="smtp-user"    help  add some onmy  code so as it can  GRN no. is automatically generated and the order reference is also automatically generated too and also once the goods received are checked and once confirm receipt and update stock button is clicked a document is automatically generated and a soft copy is sent to the supplier through email to confirm that is received
# # # export BUSIA_SMTP_PASS="smtp-pass"
# # # export BUSIA_EMAIL_FROM="no-reply@example.com"
# # # export BUSIA_EMAIL_FROM_NAME="Busia WMS"


# # # @app.route('/api/locations', methods=['POST'])
# # # def api_create_location():
# # #     """
# # #     Create a new location.
# # #     Expects JSON: { code, name, type, capacity, description }
# # #     Returns: { status: 'ok', location: {...} } or { status:'error', message:'...' }
# # #     """
# # #     data = request.get_json(silent=True) or {}
# # #     code = (data.get('code') or '').strip()
# # #     name = (data.get('name') or '').strip()
# # #     loc_type = (data.get('type') or '').strip()
# # #     try:
# # #         capacity = int(data.get('capacity') or 0)
# # #     except Exception:
# # #         capacity = 0
# # #     description = (data.get('description') or '').strip()

# # #     if not code or not name:
# # #         return jsonify({'status': 'error', 'message': 'Code and name are required'}), 400

# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor()

# # #         # prevent duplicate code
# # #         cur.execute("SELECT COUNT(1) AS cnt FROM locations WHERE code = ?", (code,))
# # #         row = cur.fetchone()
# # #         if row and row['cnt'] > 0:
# # #             return jsonify({'status': 'error', 'message': 'Location code already exists'}), 400

# # #         cur.execute("""
# # #             INSERT INTO locations (code, name, type, capacity, description, created_at)
# # #             VALUES (?, ?, ?, ?, ?, datetime('now'))
# # #         """, (code, name, loc_type, capacity, description))
# # #         conn.commit()

# # #         # return created row
# # #         cur.execute("SELECT id, code, name, type, capacity, description FROM locations WHERE code = ?", (code,))
# # #         loc = cur.fetchone() or {
# # #             'id': None, 'code': code, 'name': name, 'type': loc_type,
# # #             'capacity': capacity, 'description': description
# # #         }

# # #         return jsonify({'status': 'ok', 'location': loc})
# # #     except Exception:
# # #         if conn: conn.rollback()
# # #         app.logger.exception("Failed to create location")
# # #         return jsonify({'status': 'error', 'message': 'Failed to create location'}), 500
# # #     finally:
# # #         if cur: cur.close()
# # #         if conn: conn.close()



# # # @app.route('/')
# # # def index():
# # #     conn = None
# # #     cur = None
# # #     items = []
# # #     recent_movements = []
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor(dictionary=True)
# # #         cur.execute("""
# # #             SELECT
# # #               i.sku,
# # #               i.name,
# # #               i.unit,
# # #               i.category,
# # #               COALESCE(SUM(sl.qty), 0) AS on_hand,
# # #               COALESCE(i.reorder_level, %s) AS reorder_level
# # #             FROM items i
# # #             LEFT JOIN stock_ledger sl ON sl.sku = i.sku
# # #             GROUP BY i.sku, i.name, i.unit, i.category, i.reorder_level
# # #             ORDER BY i.name ASC
# # #         """, (LOW_STOCK_THRESHOLD,))
# # #         items = cur.fetchall() or []

# # #         cur.execute("""
# # #             SELECT when_ts AS `when`, sku, qty, txn_type
# # #             FROM stock_ledger
# # #             ORDER BY when_ts DESC
# # #             LIMIT 5
# # #         """)
# # #         recent_movements = cur.fetchall() or []
# # #     except Exception:
# # #         app.logger.exception("Failed to load items or movements")
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()

# # #     low_alerts = [it for it in items if int(it.get('on_hand', 0)) <= int(it.get('reorder_level', LOW_STOCK_THRESHOLD))]

# # #     stats = {
# # #         'active_skus': len(items),
# # #         'units_on_hand': sum(int(it.get('on_hand', 0)) for it in items),
# # #         'recent_movements': len(recent_movements)
# # #     }

# # #     return render_template(
# # #         'index.html',
# # #         items=items,
# # #         user=session.get('username'),
# # #         low_alerts=low_alerts,
# # #         recent_movements=recent_movements,
# # #         stats=stats,
# # #         now=datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')
# # #     )





# # # --- add this API endpoint ---
# # # @app.route('/api/dashboard', methods=['GET'])
# # # def api_dashboard():
# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         try:
# # #             cur = conn.cursor(dictionary=True)
# # #             dict_cursor = True
# # #         except Exception:
# # #             cur = conn.cursor()
# # #             dict_cursor = False

# # #         # Active SKUs
# # #         cur.execute("SELECT COUNT(DISTINCT sku) AS active_skus FROM items")
# # #         row = cur.fetchone()
# # #         active_skus = (row['active_skus'] if dict_cursor else row[0]) if row else 0

# # #         # Units on hand (prefer on_hand column)
# # #         try:
# # #             cur.execute("SELECT COALESCE(SUM(on_hand),0) AS units_on_hand FROM items")
# # #             row = cur.fetchone()
# # #             units_on_hand = (row['units_on_hand'] if dict_cursor else row[0]) if row else 0
# # #         except Exception:
# # #             cur.execute("SELECT COALESCE(SUM(qty),0) AS units_on_hand FROM stock_ledger")
# # #             row = cur.fetchone()
# # #             units_on_hand = (row['units_on_hand'] if dict_cursor else row[0]) if row else 0

# # #         # Low stock alerts
# # #         cur.execute("SELECT COUNT(1) AS low_stock_alerts FROM items WHERE reorder_level IS NOT NULL AND on_hand <= reorder_level")
# # #         row = cur.fetchone()
# # #         low_stock_alerts = (row['low_stock_alerts'] if dict_cursor else row[0]) if row else 0

# # #         # Reorder alerts (limit 10)
# # #         cur.execute("""
# # #             SELECT sku, name, unit, category, on_hand, reorder_level
# # #             FROM items
# # #             WHERE reorder_level IS NOT NULL AND on_hand <= reorder_level
# # #             ORDER BY (reorder_level - on_hand) DESC
# # #             LIMIT 10
# # #         """)
# # #         rows = cur.fetchall() or []
# # #         reorder_alerts = []
# # #         for r in rows:
# # #             if dict_cursor:
# # #                 reorder_alerts.append({
# # #                     'sku': r.get('sku'),
# # #                     'name': r.get('name'),
# # #                     'unit': r.get('unit'),
# # #                     'category': r.get('category'),
# # #                     'on_hand': r.get('on_hand'),
# # #                     'reorder_level': r.get('reorder_level')
# # #                 })
# # #             else:
# # #                 reorder_alerts.append({
# # #                     'sku': r[0], 'name': r[1], 'unit': r[2],
# # #                     'category': r[3], 'on_hand': r[4], 'reorder_level': r[5]
# # #                 })

# # #         # Recent movements (limit 10) from stock_ledger
# # #         cur.execute("""
# # #             SELECT when_ts AS ts, sku, qty, txn_type, user
# # #             FROM stock_ledger
# # #             ORDER BY when_ts DESC
# # #             LIMIT 10
# # #         """)
# # #         rows = cur.fetchall() or []
# # #         recent_movements = []
# # #         for r in rows:
# # #             if dict_cursor:
# # #                 recent_movements.append({
# # #                     'sku': r.get('sku'),
# # #                     'qty': r.get('qty'),
# # #                     'type': r.get('txn_type'),
# # #                     'user': r.get('user'),
# # #                     'ts': str(r.get('ts'))
# # #                 })
# # #             else:
# # #                 recent_movements.append({
# # #                     'sku': r[1], 'qty': r[2], 'type': r[3], 'user': r[4], 'ts': str(r[0])
# # #                 })

# # #         payload = {
# # #             'active_skus': int(active_skus),
# # #             'units_on_hand': int(units_on_hand),
# # #             'low_stock_alerts': int(low_stock_alerts),
# # #             'reorder_alerts': reorder_alerts,
# # #             'recent_movements': recent_movements
# # #         }
# # #         return jsonify(payload), 200

# # #     except Exception as exc:
# # #         app.logger.exception("api_dashboard failed: %s", exc)
# # #         return jsonify({'status': 'error', 'message': 'Server error fetching dashboard'}), 500
# # #     finally:
# # #         try: 
# # #             if cur: cur.close()
# # #         except Exception:
# # #             pass
# # #         try:
# # #             if conn: conn.close()
# # #         except Exception:
# # #             pass
# # # Temporary debug version of /api/dashboard — paste in place of your current route.
# # # Remove this after debugging.

# # # -------------------------
# # # API: create item (AJAX)
# # # -------------------------
# # # @app.route('/api/items', methods=['POST'])
# # # def api_create_item():

# # #     app.logger.debug("api_create_item: raw body: %r", request.get_data())
# # #     app.logger.debug("api_create_item: parsed json: %r", request.get_json(silent=True))
# # #     app.logger.debug("api_create_item: headers: %r", dict(request.headers))

# # #     data = request.get_json(silent=True)
# # #     if not data:
# # #         return jsonify({'status':'error','message':'Invalid JSON payload'}), 400

# # #     sku = (data.get('sku') or '').strip()
# # #     name = (data.get('name') or '').strip()
# # #     unit = (data.get('unit') or '').strip() or 'pcs'
# # #     category = (data.get('category') or '').strip()
# # #     reorder_level = parse_reorder_level(data.get('reorder_level'))

# # #     if not sku or not name:
# # #         return jsonify({'status':'error','message':'SKU and name are required'}), 400

# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         try:
# # #             cur = conn.cursor(dictionary=True)
# # #             dict_cursor = True
# # #         except Exception:
# # #             cur = conn.cursor()
# # #             dict_cursor = False

# # #         # duplicate check
# # #         cur.execute("SELECT COUNT(1) AS cnt FROM items WHERE sku = %s", (sku,))
# # #         row = cur.fetchone()
# # #         cnt = row.get('cnt') if dict_cursor or hasattr(row, 'keys') else (row[0] if row else 0)
# # #         if cnt > 0:
# # #             return jsonify({'status':'error','message':'SKU already exists'}), 400

# # #         # insert
# # #         cur.execute("""
# # #             INSERT INTO items (sku, name, unit, category, reorder_level, created_at)
# # #             VALUES (%s, %s, %s, %s, %s, NOW())
# # #         """, (sku, name, unit, category, reorder_level))
# # #         conn.commit()

# # #         item = {
# # #             'sku': sku,
# # #             'name': name,
# # #             'unit': unit,
# # #             'category': category,
# # #             'on_hand': 0,
# # #             'reorder_level': reorder_level if reorder_level is not None else LOW_STOCK_THRESHOLD
# # #         }
# # #         return jsonify({'status':'ok', 'item': item}), 200

# # #     except Exception as exc:
# # #         if conn: conn.rollback()
# # #         app.logger.exception("Failed to create item (api_create_item): %s", exc)
# # #         return jsonify({'status':'error','message':'Server error while creating item. Check server logs.'}), 500
# # #     finally:
# # #         if cur: cur.close()
# # #         if conn: conn.close()
# # # @app.route('/api/items', methods=['POST'])
# # # def api_create_item():
# # #     """
# # #     Single robust handler for POST /api/items.
# # #     - Logs request data inside request context only.
# # #     - Accepts JSON; falls back to form-encoded data.
# # #     - Validates sku and name, parses reorder_level safely.
# # #     - Inserts into DB with MySQL/SQLite placeholder fallbacks.
# # #     """
# # #     # Debug (only inside request context)
# # #     app.logger.debug("api_create_item: raw body: %r", request.get_data())
# # #     app.logger.debug("api_create_item: parsed json: %r", request.get_json(silent=True))
# # #     app.logger.debug("api_create_item: headers: %r", dict(request.headers))

# # #     # Try JSON first, then fallback to form data
# # #     data = request.get_json(silent=True)
# # #     if data is None:
# # #         form = request.form.to_dict()
# # #         if form:
# # #             data = form
# # #             app.logger.debug("api_create_item: using form fallback: %r", data)
# # #         else:
# # #             return jsonify({'status': 'error', 'message': 'Invalid JSON payload or empty body'}), 400

# # #     # Extract and normalize fields
# # #     sku = (data.get('sku') or '').strip()
# # #     name = (data.get('name') or '').strip()
# # #     unit = (data.get('unit') or '').strip() or 'pcs'
# # #     category = (data.get('category') or '').strip()
# # #     try:
# # #         rl_raw = data.get('reorder_level')
# # #         reorder_level = None if rl_raw in (None, '') else int(rl_raw)
# # #     except Exception:
# # #         return jsonify({'status': 'error', 'message': 'Reorder level must be an integer or omitted'}), 400

# # #     if not sku or not name:
# # #         return jsonify({'status': 'error', 'message': 'SKU and name are required'}), 400

# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         # dictionary cursor if available
# # #         try:
# # #             cur = conn.cursor(dictionary=True)
# # #             dict_cursor = True
# # #         except Exception:
# # #             cur = conn.cursor()
# # #             dict_cursor = False

# # #         # Duplicate check (parameterized; fallback to sqlite style)
# # #         executed = False
# # #         try:
# # #             cur.execute("SELECT COUNT(1) AS cnt FROM items WHERE sku = %s", (sku,))
# # #             executed = True
# # #         except Exception:
# # #             try:
# # #                 cur.execute("SELECT COUNT(1) AS cnt FROM items WHERE sku = ?", (sku,))
# # #                 executed = True
# # #             except Exception:
# # #                 # last resort (avoid in production)
# # #                 cur.execute(f"SELECT COUNT(1) AS cnt FROM items WHERE sku = '{sku}'")
# # #                 executed = True

# # #         row = cur.fetchone()
# # #         cnt = 0
# # #         if row:
# # #             if dict_cursor or hasattr(row, 'keys'):
# # #                 cnt = row.get('cnt') or 0
# # #             else:
# # #                 cnt = row[0] if len(row) > 0 else 0

# # #         if int(cnt) > 0:
# # #             return jsonify({'status': 'error', 'message': 'SKU already exists'}), 400

# # #         # Insert item (MySQL then sqlite fallback)
# # #         insert_sql = """
# # #             INSERT INTO items (sku, name, unit, category, reorder_level, created_at)
# # #             VALUES (%s, %s, %s, %s, %s, NOW())
# # #         """
# # #         params = (sku, name, unit, category, reorder_level)
# # #         inserted = False
# # #         try:
# # #             cur.execute(insert_sql, params)
# # #             inserted = True
# # #         except Exception:
# # #             try:
# # #                 insert_sql_sqlite = insert_sql.replace('%s', '?').replace('NOW()', "datetime('now')")
# # #                 cur.execute(insert_sql_sqlite, params)
# # #                 inserted = True
# # #             except Exception as e:
# # #                 app.logger.debug("api_create_item: insert fallback failed: %s", e)
# # #                 inserted = False

# # #         if not inserted:
# # #             conn.rollback()
# # #             return jsonify({'status': 'error', 'message': 'Database insert failed'}), 500

# # #         conn.commit()

# # #         item = {
# # #             'sku': sku,
# # #             'name': name,
# # #             'unit': unit,
# # #             'category': category,
# # #             'on_hand': 0,
# # #             'reorder_level': reorder_level if reorder_level is not None else LOW_STOCK_THRESHOLD
# # #         }
# # #         return jsonify({'status': 'ok', 'item': item}), 200

# # #     except Exception as exc:
# # #         if conn:
# # #             try:
# # #                 conn.rollback()
# # #             except Exception:
# # #                 pass
# # #         app.logger.exception("Failed to create item (api_create_item): %s", exc)
# # #         return jsonify({'status': 'error', 'message': 'Server error while creating item. Check server logs.'}), 500
# # #     finally:
# # #         try:
# # #             if cur: cur.close()
# # #         except Exception:
# # #             pass
# # #         try:
# # #             if conn: conn.close()
# # #         except Exception:
# # #             pass

# # # Add or replace in app.py (merge with your existing imports)
# # # from collections import defaultdict

# # # @app.route('/items')
# # # def items():
# # #     """
# # #     Items dashboard: returns items, stats, low_alerts, recent_movements, units/categories if needed.
# # #     Works with sqlite3 or MySQL connectors (dictionary cursor fallback).
# # #     """
# # #     conn = None
# # #     cur = None
# # #     items = []
# # #     locations = []
# # #     low_alerts = []
# # #     stats = {'active_skus': 0, 'units_on_hand': 0, 'recent_movements': 0}
# # #     recent_movements = []

# # #     try:
# # #         conn = get_conn()
# # #         # dictionary cursor if supported
# # #         try:
# # #             cur = conn.cursor(dictionary=True)
# # #         except Exception:
# # #             cur = conn.cursor()

# # #         # Query items with aggregated on_hand
# # #         sql = """
# # #             SELECT
# # #               i.sku,
# # #               i.name,
# # #               i.unit,
# # #               i.category,
# # #               COALESCE(i.reorder_level, %s) AS reorder_level,
# # #               COALESCE(SUM(sl.qty), 0) AS on_hand
# # #             FROM items i
# # #             LEFT JOIN stock_ledger sl ON sl.sku = i.sku
# # #             GROUP BY i.sku, i.name, i.unit, i.category, i.reorder_level
# # #             ORDER BY i.name ASC
# # #         """
# # #         # Try MySQL-style first (most common in your app)
# # #         try:
# # #             cur.execute(sql, (LOW_STOCK_THRESHOLD,))
# # #         except Exception:
# # #             # fallback: try sqlite placeholder style
# # #             try:
# # #                 cur.execute(sql.replace('%s', '?'), (LOW_STOCK_THRESHOLD,))
# # #             except Exception:
# # #                 # last resort: interpolate integer (safe if LOW_STOCK_THRESHOLD is int)
# # #                 cur.execute(sql.replace('%s', str(int(LOW_STOCK_THRESHOLD))))

# # #         raw = cur.fetchall() or []
# # #         items = []
# # #         for r in raw:
# # #             if hasattr(r, 'keys'):
# # #                 row = {k: r[k] for k in r.keys()}
# # #             else:
# # #                 cols = [c[0] for c in cur.description] if cur.description else []
# # #                 row = {cols[i]: r[i] for i in range(len(cols))}
# # #             # normalize types
# # #             row['on_hand'] = int(row.get('on_hand') or 0)
# # #             rl = row.get('reorder_level')
# # #             row['reorder_level'] = int(rl) if rl is not None and str(rl).strip() != '' else None
# # #             items.append(row)

# # #         # Compute stats
# # #         stats['active_skus'] = len(items)
# # #         stats['units_on_hand'] = sum(it.get('on_hand', 0) for it in items)
# # #         # low alerts: on_hand <= reorder_level (only when reorder_level defined and > 0)
# # #         low_alerts = [it for it in items if (it.get('reorder_level') is not None and it.get('on_hand', 0) <= it.get('reorder_level'))]

# # #         # recent movements (10 latest)
# # #         try:
# # #             cur.execute("""
# # #                 SELECT when_ts AS `when`, sku, qty, txn_type
# # #                 FROM stock_ledger
# # #                 ORDER BY when_ts DESC
# # #                 LIMIT 10
# # #             """)
# # #             mv = cur.fetchall() or []
# # #             recent_movements = []
# # #             for r in mv:
# # #                 if hasattr(r, 'keys'):
# # #                     recent_movements.append({'when': r.get('when'), 'sku': r.get('sku'), 'qty': r.get('qty'), 'txn_type': r.get('txn_type')})
# # #                 else:
# # #                     recent_movements.append({'when': r[0], 'sku': r[1], 'qty': r[2], 'txn_type': r[3]})
# # #             stats['recent_movements'] = len(recent_movements)
# # #         except Exception:
# # #             recent_movements = []
# # #             stats['recent_movements'] = 0

# # #     except Exception:
# # #         app.logger.exception("Failed to load items dashboard")
# # #         items = []
# # #         low_alerts = []
# # #         recent_movements = []
# # #     finally:
# # #         try:
# # #             if cur: cur.close()
# # #         except: pass
# # #         try:
# # #             if conn: conn.close()
# # #         except: pass

# # #     return render_template('items.html',
# # #                            items=items,
# # #                            locations=locations,
# # #                            low_alerts=low_alerts,
# # #                            stats=stats,
# # #                            recent_movements=recent_movements,
# # #                            units=DEFAULT_UNITS,
# # #                            categories=DEFAULT_CATEGORIES,
# # #                            user=session.get('username'))



# # # # @app.route('/items')
# # # # def items():
# # # #     """
# # # #     Robust /items route compatible with SQLite and MySQL connectors.
# # # #     Normalizes DB rows to a list of dicts for the template.
# # # #     """
# # # #     conn = None
# # # #     cur = None
# # # #     items = []
# # # #     locations = []

# # # #     try:
# # # #         conn = get_conn()

# # # #         # Try to create a dictionary cursor if supported (MySQL connector)
# # # #         try:
# # # #             cur = conn.cursor(dictionary=True)
# # # #             dict_cursor_supported = True
# # # #         except Exception:
# # # #             # Fallback for sqlite3 and other drivers
# # # #             cur = conn.cursor()
# # # #             dict_cursor_supported = False

# # # #         # SQL uses a placeholder; we'll attempt SQLite-style first, then MySQL-style
# # # #         sql_sqlite = """
# # # #             SELECT
# # # #               i.sku,
# # # #               i.name,
# # # #               i.unit,
# # # #               i.category,
# # # #               COALESCE(i.reorder_level, ?) AS reorder_level,
# # # #               COALESCE(SUM(sl.qty), 0) AS on_hand
# # # #             FROM items i
# # # #             LEFT JOIN stock_ledger sl ON sl.item_sku = i.sku
# # # #             GROUP BY i.sku, i.name, i.unit, i.category, i.reorder_level
# # # #             ORDER BY i.name ASC
# # # #         """

# # # #         executed = False
# # # #         # Try SQLite-style parameter
# # # #         try:
# # # #             cur.execute(sql_sqlite, (LOW_STOCK_THRESHOLD,))
# # # #             executed = True
# # # #         except Exception:
# # # #             # Try MySQL-style (%s)
# # # #             try:
# # # #                 sql_mysql = sql_sqlite.replace('?', '%s')
# # # #                 cur.execute(sql_mysql, (LOW_STOCK_THRESHOLD,))
# # # #                 executed = True
# # # #             except Exception:
# # # #                 # Last resort: interpolate integer directly (safe if LOW_STOCK_THRESHOLD is an int)
# # # #                 try:
# # # #                     sql_fallback = sql_sqlite.replace('?', str(int(LOW_STOCK_THRESHOLD)))
# # # #                     cur.execute(sql_fallback)
# # # #                     executed = True
# # # #                 except Exception:
# # # #                     executed = False

# # # #         if not executed:
# # # #             raise RuntimeError("Failed to execute items query with available DB driver.")

# # # #         # Fetch rows and normalize to list of dicts
# # # #         raw_rows = cur.fetchall() or []
# # # #         items = []
# # # #         for r in raw_rows:
# # # #             # mapping-like row (MySQL dict cursor or sqlite3.Row)
# # # #             if hasattr(r, 'keys'):
# # # #                 # r behaves like a mapping
# # # #                 items.append({k: r[k] for k in r.keys()})
# # # #             else:
# # # #                 # tuple row: map using cursor.description
# # # #                 cols = [c[0] for c in cur.description] if cur.description else []
# # # #                 items.append({cols[i]: r[i] for i in range(len(cols))})

# # # #         # Load locations (try simple query; normalize results)
# # # #         try:
# # # #             cur.execute("SELECT name FROM locations ORDER BY name ASC")
# # # #             loc_rows = cur.fetchall() or []
# # # #             locations = []
# # # #             for r in loc_rows:
# # # #                 if hasattr(r, 'keys'):
# # # #                     locations.append(r.get('name'))
# # # #                 else:
# # # #                     locations.append(r[0] if len(r) > 0 else None)
# # # #             locations = [l for l in locations if l]
# # # #         except Exception:
# # # #             # fallback: distinct location_id from ledger
# # # #             try:
# # # #                 cur.execute("SELECT DISTINCT location_id FROM stock_ledger WHERE location_id IS NOT NULL")
# # # #                 loc_rows = cur.fetchall() or []
# # # #                 locations = []
# # # #                 for r in loc_rows:
# # # #                     if hasattr(r, 'keys'):
# # # #                         locations.append(r.get('location_id'))
# # # #                     else:
# # # #                         locations.append(r[0] if len(r) > 0 else None)
# # # #                 locations = [l for l in locations if l]
# # # #             except Exception:
# # # #                 locations = []

# # # #     except Exception:
# # # #         app.logger.exception("Failed to load items or locations")
# # # #         items = []
# # # #         locations = []
# # # #     finally:
# # # #         try:
# # # #             if cur:
# # # #                 cur.close()
# # # #         except:
# # # #             pass
# # # #         try:
# # # #             if conn:
# # # #                 conn.close()
# # # #         except:
# # # #             pass

# # # #     return render_template('items.html', items=items, locations=locations, user=session.get('username'))


# # # # @app.route('/items')
# # # # def items():
# # # #     conn = None
# # # #     cur = None
# # # #     items = []
# # # #     locations = []
# # # #     try:
# # # #         conn = get_conn()
# # # #         cur = conn.cursor(dictionary=True)

# # # #         cur.execute("""
# # # #             SELECT
# # # #               i.sku,
# # # #               i.name,
# # # #               i.unit,
# # # #               i.category,
# # # #               COALESCE(i.reorder_level, %s) AS reorder_level,
# # # #               COALESCE(SUM(sl.qty), 0) AS on_hand
# # # #             FROM items i
# # # #             LEFT JOIN stock_ledger sl ON sl.item_sku = i.sku
# # # #             GROUP BY i.sku, i.name, i.unit, i.category, i.reorder_level
# # # #             ORDER BY i.name ASC
# # # #         """, (LOW_STOCK_THRESHOLD,))
# # # #         items = cur.fetchall() or []

# # # #         try:
# # # #             cur.execute("SELECT name FROM locations ORDER BY name ASC")
# # # #             locations = [r['name'] for r in cur.fetchall() or []]
# # # #         except Exception:
# # # #             try:
# # # #                 cur.execute("SELECT DISTINCT location_id FROM stock_ledger WHERE location_id IS NOT NULL")
# # # #                 locations = [r['location_id'] for r in cur.fetchall() or []]
# # # #             except Exception:
# # # #                 locations = []

# # # #     except Exception:
# # # #         app.logger.exception("Failed to load items or locations")
# # # #         items = []
# # # #         locations = []
# # # #     finally:
# # # #         if cur:
# # # #             cur.close()
# # # #         if conn:
# # # #             conn.close()

# # # #     return render_template('items.html', items=items, locations=locations, user=session.get('username'))

# # # # @app.route('/items')
# # # # def items():
# # # #     """Render items list page with items and available locations."""
# # # #     conn = None
# # # #     cur = None
# # # #     items = []
# # # #     locations = []
# # # #     try:
# # # #         conn = get_conn()
# # # #         cur = conn.cursor(dictionary=True)

# # # #         # Load items with on_hand aggregated from stock_ledger
# # # #         cur.execute("""
# # # #             SELECT
# # # #               i.sku,
# # # #               i.name,
# # # #               i.unit,
# # # #               i.category,
# # # #               COALESCE(i.reorder_level, %s) AS reorder_level,
# # # #               COALESCE(SUM(sl.qty), 0) AS on_hand
# # # #             FROM items i
# # # #             LEFT JOIN stock_ledger sl ON sl.sku = i.sku
# # # #             GROUP BY i.sku, i.name, i.unit, i.category, i.reorder_level
# # # #             ORDER BY i.name ASC
# # # #         """, (LOW_STOCK_THRESHOLD,))
# # # #         items = cur.fetchall() or []

# # # #         # Try to load locations from a locations table; fallback to distinct locations in stock_ledger
# # # #         try:
# # # #             cur.execute("SELECT name FROM locations ORDER BY name ASC")
# # # #             locations = [r['name'] for r in cur.fetchall() or []]
# # # #         except Exception:
# # # #             # fallback: distinct location_id from stock_ledger
# # # #             try:
# # # #                 cur.execute("SELECT DISTINCT location_id FROM stock_ledger WHERE location_id IS NOT NULL")
# # # #                 locations = [r['location_id'] for r in cur.fetchall() or []]
# # # #             except Exception:
# # # #                 locations = []

# # # #     except Exception:
# # # #         app.logger.exception("Failed to load items or locations")
# # # #         items = []
# # # #         locations = []
# # # #     finally:
# # # #         if cur:
# # # #             cur.close()
# # # #         if conn:
# # # #             conn.close()

# # # #     return render_template('items.html', items=items, locations=locations, user=session.get('username'))


# # # @app.route('/export_items')
# # # def export_items():
# # #     """Export items as CSV for download."""
# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor(dictionary=True)
# # #         cur.execute("""
# # #             SELECT
# # #               i.sku,
# # #               i.name,
# # #               i.unit,
# # #               i.category,
# # #               COALESCE(i.reorder_level, %s) AS reorder_level,
# # #               COALESCE(SUM(sl.qty), 0) AS on_hand
# # #             FROM items i
# # #             LEFT JOIN stock_ledger sl ON sl.sku = i.sku
# # #             GROUP BY i.sku, i.name, i.unit, i.category, i.reorder_level
# # #             ORDER BY i.name ASC
# # #         """, (LOW_STOCK_THRESHOLD,))
# # #         rows = cur.fetchall() or []
# # #         # Build CSV in memory
# # #         si = io.StringIO()
# # #         writer = csv.writer(si)
# # #         writer.writerow(['SKU', 'Name', 'Unit', 'Category', 'On hand', 'Reorder level'])
# # #         for r in rows:
# # #             writer.writerow([r.get('sku'), r.get('name'), r.get('unit'), r.get('category'),
# # #                              r.get('on_hand', 0), r.get('reorder_level')])

# # #         output = make_response(si.getvalue())
# # #         output.headers["Content-Disposition"] = "attachment; filename=items.csv"
# # #         output.headers["Content-type"] = "text/csv"
# # #         return output

# # #     except Exception:
# # #         app.logger.exception("Failed to export items")
# # #         return redirect(url_for('items'))
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()

# # # @app.route('/api/items', methods=['POST'])
# # # def api_create_item():
# # #     data = request.get_json(silent=True)
# # #     if not data:
# # #         return jsonify({'status':'error','message':'Invalid JSON payload'}), 400

# # #     sku = (data.get('sku') or '').strip()
# # #     name = (data.get('name') or '').strip()
# # #     unit = (data.get('unit') or '').strip() or 'pcs'
# # #     category = (data.get('category') or '').strip()
# # #     reorder_level_raw = data.get('reorder_level')

# # #     # validate
# # #     if not sku or not name:
# # #         return jsonify({'status':'error','message':'SKU and name are required'}), 400
# # #     try:
# # #         reorder_level = None
# # #         if reorder_level_raw is not None and str(reorder_level_raw).strip() != '':
# # #             reorder_level = int(reorder_level_raw)
# # #     except ValueError:
# # #         return jsonify({'status':'error','message':'Reorder level must be an integer'}), 400

# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         # try dictionary cursor, fallback to normal cursor
# # #         try:
# # #             cur = conn.cursor(dictionary=True)
# # #         except Exception:
# # #             cur = conn.cursor()

# # #         # check duplicate SKU
# # #         cur.execute("SELECT COUNT(1) AS cnt FROM items WHERE sku = %s", (sku,))
# # #         row = cur.fetchone()
# # #         cnt = row.get('cnt') if isinstance(row, dict) else (row[0] if row else 0)
# # #         if cnt > 0:
# # #             return jsonify({'status':'error','message':'SKU already exists'}), 400

# # #         # insert
# # #         cur.execute("""
# # #             INSERT INTO items (sku, name, unit, category, reorder_level, created_at)
# # #             VALUES (%s, %s, %s, %s, %s, NOW())
# # #         """, (sku, name, unit, category, reorder_level))
# # #         conn.commit()

# # #         item = {
# # #             'sku': sku,
# # #             'name': name,
# # #             'unit': unit,
# # #             'category': category,
# # #             'on_hand': 0,
# # #             'reorder_level': reorder_level if reorder_level is not None else LOW_STOCK_THRESHOLD
# # #         }
# # #         return jsonify({'status':'ok', 'item': item}), 200

# # #     except Exception as exc:
# # #         if conn:
# # #             conn.rollback()
# # #         # log full exception for debugging
# # #         app.logger.exception("Failed to create item (api_create_item): %s", exc)
# # #         # return a helpful message to the client (not stack trace)
# # #         return jsonify({'status':'error','message':'Server error while creating item. Check server logs for details.'}), 500
# # #     finally:
# # #         if cur:
# # #             try: cur.close()
# # #             except: pass
# # #         if conn:
# # #             try: conn.close()
# # #             except: pass


# # # # @app.route('/api/items', methods=['POST'])
# # # # def api_create_item():
# # # #     data = request.get_json(silent=True)
# # # #     if not data:
# # # #         return jsonify({'status':'error','message':'Invalid JSON payload'}), 400

# # # #     sku = (data.get('sku') or '').strip()
# # # #     name = (data.get('name') or '').strip()
# # # #     unit = (data.get('unit') or '').strip() or 'pcs'
# # # #     category = (data.get('category') or '').strip()
# # # #     reorder_level = data.get('reorder_level')

# # # #     if not sku or not name:
# # # #         return jsonify({'status':'error','message':'SKU and name are required'}), 400

# # # #     try:
# # # #         if reorder_level is not None and str(reorder_level).strip() != '':
# # # #             reorder_level = int(reorder_level)
# # # #         else:
# # # #             reorder_level = None
# # # #     except ValueError:
# # # #         return jsonify({'status':'error','message':'Reorder level must be an integer'}), 400

# # # #     conn = None
# # # #     cur = None
# # # #     try:
# # # #         conn = get_conn()
# # # #         cur = conn.cursor(dictionary=True)

# # # #         cur.execute("SELECT COUNT(1) AS cnt FROM items WHERE sku = %s", (sku,))
# # # #         if cur.fetchone().get('cnt', 0) > 0:
# # # #             return jsonify({'status':'error','message':'SKU already exists'}), 400

# # # #         cur.execute("""
# # # #             INSERT INTO items (sku, name, unit, category, reorder_level, created_at)
# # # #             VALUES (%s, %s, %s, %s, %s, NOW())
# # # #         """, (sku, name, unit, category, reorder_level))
# # # #         conn.commit()

# # # #         item = {
# # # #             'sku': sku,
# # # #             'name': name,
# # # #             'unit': unit,
# # # #             'category': category,
# # # #             'on_hand': 0,
# # # #             'reorder_level': reorder_level if reorder_level is not None else LOW_STOCK_THRESHOLD
# # # #         }
# # # #         return jsonify({'status':'ok', 'item': item}), 200

# # # #     except Exception:
# # # #         if conn:
# # # #             conn.rollback()
# # # #         app.logger.exception("Failed to create item (api_create_item)")
# # # #         return jsonify({'status':'error','message':'Server error while creating item'}), 500
# # # #     finally:
# # # #         if cur:
# # # #             cur.close()
# # # #         if conn:
# # # #             conn.close()


# # # @app.route('/api/items/check', methods=['GET'])
# # # def api_check_item():
# # #     """
# # #     Query param: sku
# # #     Returns JSON: { exists: true/false }
# # #     """
# # #     sku = (request.args.get('sku') or '').strip()
# # #     if not sku:
# # #         return jsonify({'exists': False}), 200

# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor()
# # #         cur.execute("SELECT COUNT(1) FROM items WHERE sku = %s", (sku,))
# # #         exists = cur.fetchone()[0] > 0
# # #         return jsonify({'exists': exists}), 200
# # #     except Exception:
# # #         app.logger.exception("Failed to check SKU")
# # #         return jsonify({'exists': False}), 200
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()



# # # # -------------------------
# # # # Item detail and adjust
# # # # -------------------------
# # # @app.route('/item/<sku>')
# # # def item_detail(sku):
# # #     conn = None
# # #     cur = None
# # #     item = None
# # #     movements = []
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor(dictionary=True)
# # #         cur.execute("""
# # #             SELECT sku, name, unit, category, COALESCE(reorder_level, %s) AS reorder_level
# # #             FROM items WHERE sku = %s
# # #         """, (LOW_STOCK_THRESHOLD, sku))
# # #         item = cur.fetchone()

# # #         cur.execute("""
# # #             SELECT when_ts AS `when`, qty, txn_type, location_id
# # #             FROM stock_ledger
# # #             WHERE sku = %s
# # #             ORDER BY when_ts DESC
# # #             LIMIT 10
# # #         """, (sku,))
# # #         movements = cur.fetchall() or []
# # #     except Exception:
# # #         app.logger.exception("Failed to load item detail")
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()

# # #     return render_template('item_detail.html', sku=sku, item=item, movements=movements, user=session.get('username'))





# # # # Temporary debug route — add to app.py, restart Flask, then open /debug_db
# # # @app.route('/debug_db')
# # # def debug_db():
# # #     import json
# # #     conn = None
# # #     cur = None
# # #     out = {'db_path': None, 'items_count': None, 'sample_items': [], 'ledger_totals_sample': []}
# # #     try:
# # #         # show which DB path the app is using
# # #         out['db_path'] = DB_PATH if 'DB_PATH' in globals() else os.getenv('SQLITE_PATH', None)

# # #         conn = get_conn()
# # #         cur = conn.cursor(dictionary=True)

# # #         # items count
# # #         cur.execute("SELECT COUNT(*) AS cnt FROM items")
# # #         out['items_count'] = cur.fetchone().get('cnt', 0)

# # #         # sample items (first 20)
# # #         cur.execute("SELECT sku, name, COALESCE(is_seeded,0) AS is_seeded, unit, category, reorder_level FROM items ORDER BY sku LIMIT 20")
# # #         out['sample_items'] = cur.fetchall() or []

# # #         # ledger totals grouped by item_sku and sku (show top 20)
# # #         cur.execute("""
# # #             SELECT COALESCE(item_sku, sku) AS key_sku, SUM(qty) AS on_hand
# # #             FROM stock_ledger
# # #             GROUP BY COALESCE(item_sku, sku)
# # #             ORDER BY on_hand DESC
# # #             LIMIT 20
# # #         """)
# # #         out['ledger_totals_sample'] = cur.fetchall() or []

# # #     except Exception as e:
# # #         out['error'] = str(e)
# # #     finally:
# # #         try:
# # #             if cur: cur.close()
# # #             if conn: conn.close()
# # #         except:
# # #             pass
# # #     return app.response_class(response=json.dumps(out, default=str, indent=2), mimetype='application/json')




# # # @app.route('/api/dashboard', methods=['GET'])
# # # def api_dashboard_debug():
# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         try:
# # #             cur = conn.cursor(dictionary=True)
# # #             dict_cursor = True
# # #         except Exception:
# # #             cur = conn.cursor()
# # #             dict_cursor = False

# # #         # Active SKUs
# # #         cur.execute("SELECT COUNT(DISTINCT sku) AS active_skus FROM items")
# # #         row = cur.fetchone()
# # #         active_skus = (row['active_skus'] if dict_cursor else row[0]) if row else 0

# # #         # Units on hand
# # #         cur.execute("SELECT COALESCE(SUM(on_hand),0) AS units_on_hand FROM items")
# # #         row = cur.fetchone()
# # #         units_on_hand = (row['units_on_hand'] if dict_cursor else row[0]) if row else 0

# # #         # Low stock alerts
# # #         cur.execute("SELECT COUNT(1) AS low_stock_alerts FROM items WHERE reorder_level IS NOT NULL AND on_hand <= reorder_level")
# # #         row = cur.fetchone()
# # #         low_stock_alerts = (row['low_stock_alerts'] if dict_cursor else row[0]) if row else 0

# # #         # Reorder alerts (limit 10)
# # #         cur.execute("""
# # #             SELECT sku, name, unit, category, on_hand, reorder_level
# # #             FROM items
# # #             WHERE reorder_level IS NOT NULL AND on_hand <= reorder_level
# # #             ORDER BY (reorder_level - on_hand) DESC
# # #             LIMIT 10
# # #         """)
# # #         rows = cur.fetchall() or []
# # #         reorder_alerts = []
# # #         for r in rows:
# # #             if dict_cursor:
# # #                 reorder_alerts.append({
# # #                     'sku': r.get('sku'),
# # #                     'name': r.get('name'),
# # #                     'unit': r.get('unit'),
# # #                     'category': r.get('category'),
# # #                     'on_hand': r.get('on_hand'),
# # #                     'reorder_level': r.get('reorder_level')
# # #                 })
# # #             else:
# # #                 reorder_alerts.append({
# # #                     'sku': r[0], 'name': r[1], 'unit': r[2],
# # #                     'category': r[3], 'on_hand': r[4], 'reorder_level': r[5]
# # #                 })

# # #         # Recent movements
# # #         cur.execute("""
# # #             SELECT when_ts AS ts, sku, qty, txn_type, user
# # #             FROM stock_ledger
# # #             ORDER BY when_ts DESC
# # #             LIMIT 10
# # #         """)
# # #         rows = cur.fetchall() or []
# # #         recent_movements = []
# # #         for r in rows:
# # #             if dict_cursor:
# # #                 recent_movements.append({
# # #                     'sku': r.get('sku'),
# # #                     'qty': r.get('qty'),
# # #                     'type': r.get('txn_type'),
# # #                     'user': r.get('user'),
# # #                     'ts': str(r.get('ts'))
# # #                 })
# # #             else:
# # #                 recent_movements.append({
# # #                     'sku': r[1], 'qty': r[2], 'type': r[3], 'user': r[4], 'ts': str(r[0])
# # #                 })

# # #         payload = {
# # #             'active_skus': int(active_skus),
# # #             'units_on_hand': int(units_on_hand),
# # #             'low_stock_alerts': int(low_stock_alerts),
# # #             'reorder_alerts': reorder_alerts,
# # #             'recent_movements': recent_movements
# # #         }
# # #         return jsonify(payload), 200

# # #     except Exception as exc:
# # #         tb = traceback.format_exc()
# # #         app.logger.error("api_dashboard_debug exception: %s", tb)
# # #         # Return traceback in JSON for debugging (remove in production)
# # #         return jsonify({'status': 'error', 'message': 'Server error fetching dashboard', 'traceback': tb}), 500
# # #     finally:
# # #         try:
# # #             if cur: cur.close()
# # #         except Exception:
# # #             pass
# # #         try:
# # #             if conn: conn.close()
# # #         except Exception:
# # #             pass


# # # # --- replace your existing index() with this improved version ---
# # # @app.route('/')
# # # def index():
# # #     conn = None
# # #     cur = None
# # #     items = []
# # #     recent_movements = []
# # #     try:
# # #         conn = get_conn()
# # #         try:
# # #             cur = conn.cursor(dictionary=True)
# # #             dict_cursor = True
# # #         except Exception:
# # #             cur = conn.cursor()
# # #             dict_cursor = False

# # #         # Items: prefer stored on_hand, fallback to ledger sum
# # #         cur.execute("""
# # #             SELECT
# # #               i.sku,
# # #               i.name,
# # #               i.unit,
# # #               i.category,
# # #               COALESCE(i.on_hand, COALESCE(SUM(sl.qty), 0)) AS on_hand,
# # #               COALESCE(i.reorder_level, %s) AS reorder_level
# # #             FROM items i
# # #             LEFT JOIN stock_ledger sl ON sl.sku = i.sku
# # #             GROUP BY i.sku, i.name, i.unit, i.category, i.on_hand, i.reorder_level
# # #             ORDER BY i.name ASC
# # #         """, (LOW_STOCK_THRESHOLD,))
# # #         items = cur.fetchall() or []

# # #         # Recent movements for initial render
# # #         cur.execute("""
# # #             SELECT when_ts AS `when`, sku, qty, txn_type
# # #             FROM stock_ledger
# # #             ORDER BY when_ts DESC
# # #             LIMIT 5
# # #         """)
# # #         recent_movements = cur.fetchall() or []
# # #     except Exception:
# # #         app.logger.exception("Failed to load items or movements")
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()

# # #     low_alerts = [it for it in items if int(it.get('on_hand', 0)) <= int(it.get('reorder_level', LOW_STOCK_THRESHOLD))]

# # #     stats = {
# # #         'active_skus': len(items),
# # #         'units_on_hand': sum(int(it.get('on_hand', 0)) for it in items),
# # #         'recent_movements': len(recent_movements)
# # #     }

# # #     return render_template(
# # #         'index.html',
# # #         items=items,
# # #         user=session.get('username'),
# # #         low_alerts=low_alerts,
# # #         recent_movements=recent_movements,
# # #         stats=stats,
# # #         now=datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')
# # #     )

# # # from flask import render_template, session, current_app as app, jsonify
# # # from decimal import Decimal

# # # LOW_STOCK_THRESHOLD = 5  # adjust as needed

# # # @app.route('/items')
# # # def items():
# # #     """Render items list page with items and available locations."""
# # #     conn = None
# # #     cur = None
# # #     items = []
# # #     locations = []

# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor(dictionary=True)

# # #         # Aggregate on_hand from stock_ledger. Support both sl.sku and sl.item_sku column names.
# # #         # Use COALESCE to fall back to LOW_STOCK_THRESHOLD when reorder_level is NULL.
# # #         cur.execute("""
# # #             SELECT
# # #               i.sku,
# # #               i.name,
# # #               i.unit,
# # #               i.category,
# # #               COALESCE(i.reorder_level, %s) AS reorder_level,
# # #               COALESCE(SUM(COALESCE(sl.qty, 0)), 0) AS on_hand
# # #             FROM items i
# # #             LEFT JOIN stock_ledger sl
# # #               ON ( (sl.sku IS NOT NULL AND sl.sku = i.sku)
# # #                    OR (sl.item_sku IS NOT NULL AND sl.item_sku = i.sku) )
# # #             GROUP BY i.sku, i.name, i.unit, i.category, i.reorder_level
# # #             ORDER BY i.name ASC
# # #         """, (LOW_STOCK_THRESHOLD,))
# # #         items = cur.fetchall() or []

# # #         # Normalize on_hand to int (some drivers return Decimal)
# # #         for r in items:
# # #             val = r.get('on_hand', 0)
# # #             if isinstance(val, Decimal):
# # #                 r['on_hand'] = int(val)
# # #             else:
# # #                 try:
# # #                     r['on_hand'] = int(val or 0)
# # #                 except Exception:
# # #                     r['on_hand'] = 0

# # #         # Try to load locations from locations table (preferred)
# # #         try:
# # #             cur.execute("SELECT id, COALESCE(name, code) AS name FROM locations ORDER BY name ASC")
# # #             loc_rows = cur.fetchall() or []
# # #             # return list of names (or dicts if you prefer)
# # #             locations = [r['name'] for r in loc_rows]
# # #         except Exception:
# # #             # fallback 1: distinct location_id/from_location_id/to_location_id from stock_ledger
# # #             try:
# # #                 cur.execute("""
# # #                     SELECT DISTINCT COALESCE(location_id, from_location_id, to_location_id) AS loc
# # #                     FROM stock_ledger
# # #                     WHERE COALESCE(location_id, from_location_id, to_location_id) IS NOT NULL
# # #                     ORDER BY loc
# # #                 """)
# # #                 locations = [r['loc'] for r in cur.fetchall() or []]
# # #             except Exception:
# # #                 # final fallback: empty list
# # #                 locations = []

# # #     except Exception:
# # #         app.logger.exception("Failed to load items or locations")
# # #         items = []
# # #         locations = []
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()

# # #     return render_template('items.html', items=items, locations=locations, user=session.get('username'))





# # # @app.route('/api/items', methods=['POST'])
# # # def api_create_item():
# # #     """
# # #     Create a new item. Returns JSON:
# # #       { status: 'ok', item: { sku, name, unit, category, on_hand, reorder_level } }
# # #     or { status: 'error', message: '...' }
# # #     """
# # #     data = request.get_json(silent=True) or {}
# # #     sku = (data.get('sku') or '').strip()
# # #     name = (data.get('name') or '').strip()
# # #     unit = (data.get('unit') or '').strip() or 'pcs'
# # #     category = (data.get('category') or '').strip()
# # #     reorder_level = data.get('reorder_level')
# # #     try:
# # #         reorder_level = int(reorder_level) if reorder_level is not None and str(reorder_level).strip() != '' else None
# # #     except Exception:
# # #         reorder_level = None

# # #     if not sku or not name:
# # #         return jsonify({'status': 'error', 'message': 'SKU and name are required'}), 400

# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor(dictionary=True)

# # #         # check duplicate
# # #         cur.execute("SELECT COUNT(1) AS cnt FROM items WHERE sku = %s", (sku,))
# # #         if cur.fetchone().get('cnt', 0) > 0:
# # #             return jsonify({'status': 'error', 'message': 'SKU already exists'}), 400

# # #         # insert
# # #         cur.execute("""
# # #             INSERT INTO items (sku, name, unit, category, reorder_level, created_at)
# # #             VALUES (%s, %s, %s, %s, %s, NOW())
# # #         """, (sku, name, unit, category, reorder_level))
# # #         conn.commit()

# # #         # return created item (on_hand default 0)
# # #         item = {
# # #             'sku': sku,
# # #             'name': name,
# # #             'unit': unit,
# # #             'category': category,
# # #             'on_hand': 0,
# # #             'reorder_level': reorder_level if reorder_level is not None else LOW_STOCK_THRESHOLD
# # #         }
# # #         return jsonify({'status': 'ok', 'item': item})
# # #     except Exception:
# # #         if conn:
# # #             conn.rollback()
# # #         app.logger.exception("Failed to create item")
# # #         return jsonify({'status': 'error', 'message': 'Failed to create item'}), 500
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()



# # # @app.route('/api/items', methods=['POST'])
# # # def api_create_item():
# # #     """
# # #     Simple API endpoint to create a new item.
# # #     Expects JSON: { sku, name, unit, category }
# # #     Returns JSON { status: 'ok' } or { status: 'error', message: '...' }
# # #     """
# # #     data = request.get_json(silent=True) or {}
# # #     sku = (data.get('sku') or '').strip()
# # #     name = (data.get('name') or '').strip()
# # #     unit = (data.get('unit') or '').strip() or 'pcs'
# # #     category = (data.get('category') or '').strip()

# # #     if not sku or not name:
# # #         return jsonify({'status': 'error', 'message': 'SKU and name are required'}), 400

# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor()
# # #         # Insert item if not exists
# # #         cur.execute("SELECT COUNT(1) FROM items WHERE sku = %s", (sku,))
# # #         if cur.fetchone()[0] > 0:
# # #             return jsonify({'status': 'error', 'message': 'SKU already exists'}), 400

# # #         cur.execute("""
# # #             INSERT INTO items (sku, name, unit, category, created_at)
# # #             VALUES (%s, %s, %s, %s, NOW())
# # #         """, (sku, name, unit, category))
# # #         conn.commit()
# # #         return jsonify({'status': 'ok'})
# # #     except Exception:
# # #         if conn:
# # #             conn.rollback()
# # #         app.logger.exception("Failed to create item")
# # #         return jsonify({'status': 'error', 'message': 'Failed to create item'}), 500
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()




# # # -------------------------
# # # Receive / Issue pages + API
# # # -------------------------
# # # @app.route('/receive')
# # # def receive():
# # #     # simple page that can be extended; uses items and locations for selects
# # #     conn = None
# # #     cur = None
# # #     items = []
# # #     locations = []
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor(dictionary=True)
# # #         cur.execute("SELECT sku, name FROM items ORDER BY name ASC")
# # #         items = cur.fetchall() or []
# # #         try:
# # #             cur.execute("SELECT name FROM locations ORDER BY name ASC")
# # #             locations = [r['name'] for r in cur.fetchall() or []]
# # #         except Exception:
# # #             cur.execute("SELECT DISTINCT location_id FROM stock_ledger WHERE location_id IS NOT NULL")
# # #             locations = [r['location_id'] for r in cur.fetchall() or []]
# # #     except Exception:
# # #         app.logger.exception("Failed to load receive page data")
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()
# # #     return render_template('receive.html', items=items, locations=locations, user=session.get('username'))




# # # @app.route('/api/receive', methods=['POST'])
# # # def api_receive():
# # #     """
# # #     Accepts JSON:
# # #       { grn_no, supplier, po_ref, lines: [{ sku, qty, unit, batch_id, location, expiry }] }
# # #     Creates stock_ledger rows (positive qty) and returns { status:'ok', grn_no: '...' }.
# # #     """
# # #     data = request.get_json(silent=True) or {}
# # #     grn_no = (data.get('grn_no') or '').strip()
# # #     supplier = (data.get('supplier') or '').strip()
# # #     po_ref = (data.get('po_ref') or '').strip()
# # #     lines = data.get('lines') or []

# # #     # generate GRN if not provided
# # #     if not grn_no:
# # #         grn_no = f"GRN-{datetime.utcnow().strftime('%Y%m%d')}-{int(datetime.utcnow().timestamp())}"

# # #     if not supplier:
# # #         return jsonify({'status': 'error', 'message': 'Supplier is required'}), 400
# # #     if not lines or not any(l.get('sku') and float(l.get('qty', 0)) > 0 for l in lines):
# # #         return jsonify({'status': 'error', 'message': 'At least one valid line is required'}), 400

# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor()

# # #         # Insert a GRN header record if you have a grn table (optional)
# # #         try:
# # #             cur.execute("""
# # #                 INSERT INTO grn (grn_no, supplier, po_ref, created_at)
# # #                 VALUES (%s, %s, %s, NOW())
# # #             """, (grn_no, supplier, po_ref))
# # #         except Exception:
# # #             # ignore if grn table doesn't exist
# # #             pass

# # #         # Insert ledger rows for each line (positive qty)
# # #         for ln in lines:
# # #             sku = (ln.get('sku') or '').strip()
# # #             try:
# # #                 qty = float(ln.get('qty') or 0)
# # #             except Exception:
# # #                 qty = 0
# # #             unit = (ln.get('unit') or '').strip() or None
# # #             batch_id = (ln.get('batch_id') or '').strip() or None
# # #             location = (ln.get('location') or '').strip() or None
# # #             expiry = (ln.get('expiry') or '').strip() or None

# # #             if not sku or qty <= 0:
# # #                 continue

# # #             # Insert into stock_ledger: positive qty for receive
# # #             cur.execute("""
# # #                 INSERT INTO stock_ledger
# # #                   (sku, qty, txn_type, location_id, reference, batch_id, expiry_date, created_at)
# # #                 VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
# # #             """, (sku, qty, 'receive', location, grn_no, batch_id, expiry))

# # #         conn.commit()
# # #         return jsonify({'status': 'ok', 'grn_no': grn_no})
# # #     except Exception:
# # #         if conn:
# # #             conn.rollback()
# # #         app.logger.exception("Failed to process GRN")
# # #         return jsonify({'status': 'error', 'message': 'Failed to process GRN'}), 500
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()



# # # @app.route('/issue')
# # # def issue():
# # #     # page with items and locations for the issue form
# # #     conn = None
# # #     cur = None
# # #     items = []
# # #     locations = []
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor(dictionary=True)
# # #         cur.execute("SELECT sku, name FROM items ORDER BY name ASC")
# # #         items = cur.fetchall() or []
# # #         try:
# # #             cur.execute("SELECT name FROM locations ORDER BY name ASC")
# # #             locations = [r['name'] for r in cur.fetchall() or []]
# # #         except Exception:
# # #             cur.execute("SELECT DISTINCT location_id FROM stock_ledger WHERE location_id IS NOT NULL")
# # #             locations = [r['location_id'] for r in cur.fetchall() or []]
# # #     except Exception:
# # #         app.logger.exception("Failed to load issue page data")
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()
# # #     return render_template('issue.html', items=items, locations=locations, user=session.get('username'))


# # # @app.route('/api/issue', methods=['POST'])
# # # def api_issue():
# # #     """
# # #     Accepts JSON payload:
# # #     { delivery_no, customer, lines: [{sku, qty, location}] }
# # #     Creates ledger entries and returns {status:'ok', delivery_no: '...'}
# # #     """
# # #     data = request.get_json(silent=True) or {}
# # #     delivery_no = data.get('delivery_no') or f"DN-{int(datetime.utcnow().timestamp())}"
# # #     customer = data.get('customer') or ''
# # #     lines = data.get('lines') or []

# # #     if not customer or not lines:
# # #         return jsonify({'status':'error','message':'Customer and lines required'}), 400

# # #     conn = None
# # #     cur = None
# # #     try:
# # #         conn = get_conn()
# # #         cur = conn.cursor()
# # #         # Insert ledger rows for each line (negative qty for issue)
# # #         for ln in lines:
# # #             sku = ln.get('sku')
# # #             qty = int(ln.get('qty') or 0)
# # #             loc = ln.get('location') or None
# # #             if not sku or qty <= 0:
# # #                 continue
# # #             cur.execute("""
# # #                 INSERT INTO stock_ledger (sku, qty, txn_type, location_id, reference, created_at)
# # #                 VALUES (%s, %s, %s, %s, %s, NOW())
# # #             """, (sku, -abs(qty), 'issue', loc, delivery_no))
# # #         conn.commit()
# # #         return jsonify({'status':'ok', 'delivery_no': delivery_no})
# # #     except Exception:
# # #         if conn:
# # #             conn.rollback()
# # #         app.logger.exception("Failed to create issue")
# # #         return jsonify({'status':'error','message':'Failed to issue goods'}), 500
# # #     finally:
# # #         if cur:
# # #             cur.close()
# # #         if conn:
# # #             conn.close()


























































# # # USE busia_wms;

# # # CREATE TABLE IF NOT EXISTS items (
# # #   id INT AUTO_INCREMENT PRIMARY KEY,
# # #   sku VARCHAR(128) NOT NULL UNIQUE,
# # #   name VARCHAR(255) NOT NULL,
# # #   unit VARCHAR(64) DEFAULT 'pcs',
# # #   category VARCHAR(128),
# # #   reorder_level INT DEFAULT 0,
# # #   price DECIMAL(10,2) DEFAULT NULL,
# # #   carton_price DECIMAL(10,2) DEFAULT NULL,
# # #   description TEXT,
# # #   created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
# # #   updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
# # # ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

# # # CREATE TABLE IF NOT EXISTS locations (
# # #   id INT AUTO_INCREMENT PRIMARY KEY,
# # #   code VARCHAR(64) UNIQUE,
# # #   name VARCHAR(128) NOT NULL,
# # #   type VARCHAR(64),
# # #   capacity INT DEFAULT NULL,
# # #   notes TEXT,
# # #   created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
# # #   updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
# # # ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

# # # CREATE TABLE IF NOT EXISTS suppliers (
# # #   id INT AUTO_INCREMENT PRIMARY KEY,
# # #   code VARCHAR(64) UNIQUE,
# # #   name VARCHAR(255) NOT NULL,
# # #   contact_name VARCHAR(255),
# # #   phone VARCHAR(64),
# # #   email VARCHAR(255),
# # #   address TEXT,
# # #   notes TEXT,
# # #   created_at DATETIME DEFAULT CURRENT_TIMESTAMP
# # # ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

# # # CREATE TABLE IF NOT EXISTS customers (
# # #   id INT AUTO_INCREMENT PRIMARY KEY,
# # #   code VARCHAR(64) UNIQUE,
# # #   name VARCHAR(255) NOT NULL,
# # #   contact_name VARCHAR(255),
# # #   phone VARCHAR(64),
# # #   email VARCHAR(255),
# # #   address TEXT,
# # #   notes TEXT,
# # #   created_at DATETIME DEFAULT CURRENT_TIMESTAMP
# # # ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

# # # CREATE TABLE IF NOT EXISTS users (
# # #   id INT AUTO_INCREMENT PRIMARY KEY,
# # #   username VARCHAR(128) NOT NULL UNIQUE,
# # #   full_name VARCHAR(255),
# # #   email VARCHAR(255),
# # #   password_hash VARCHAR(255),
# # #   role VARCHAR(64) DEFAULT 'user',
# # #   is_active TINYINT(1) DEFAULT 1,
# # #   created_at DATETIME DEFAULT CURRENT_TIMESTAMP
# # # ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

# # # CREATE TABLE IF NOT EXISTS batches (
# # #   id INT AUTO_INCREMENT PRIMARY KEY,
# # #   batch_no VARCHAR(128) NOT NULL,
# # #   item_sku VARCHAR(128) NOT NULL,
# # #   manufacture_date DATE DEFAULT NULL,
# # #   expiry_date DATE DEFAULT NULL,
# # #   qty INT DEFAULT 0,
# # #   created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
# # #   updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
# # #   UNIQUE KEY ux_batch_item (batch_no, item_sku),
# # #   CONSTRAINT fk_batches_item FOREIGN KEY (item_sku) REFERENCES items(sku) ON DELETE CASCADE ON UPDATE CASCADE
# # # ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

# # # CREATE TABLE IF NOT EXISTS receipts (
# # #   id INT AUTO_INCREMENT PRIMARY KEY,
# # #   receipt_no VARCHAR(128) NOT NULL UNIQUE,
# # #   supplier_id INT DEFAULT NULL,
# # #   po_no VARCHAR(128) DEFAULT NULL,
# # #   received_by VARCHAR(128) DEFAULT NULL,
# # #   received_at DATETIME DEFAULT CURRENT_TIMESTAMP,
# # #   notes TEXT,
# # #   created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
# # #   CONSTRAINT fk_receipts_supplier FOREIGN KEY (supplier_id) REFERENCES suppliers(id) ON DELETE SET NULL
# # # ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

# # # CREATE TABLE IF NOT EXISTS receipt_lines (
# # #   id INT AUTO_INCREMENT PRIMARY KEY,
# # #   receipt_id INT NOT NULL,
# # #   item_sku VARCHAR(128) NOT NULL,
# # #   qty INT NOT NULL,
# # #   unit VARCHAR(64) DEFAULT 'pcs',
# # #   location_id INT DEFAULT NULL,
# # #   batch_no VARCHAR(128) DEFAULT NULL,
# # #   line_notes TEXT,
# # #   created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
# # #   CONSTRAINT fk_receipt_lines_receipt FOREIGN KEY (receipt_id) REFERENCES receipts(id) ON DELETE CASCADE,
# # #   CONSTRAINT fk_receipt_lines_item FOREIGN KEY (item_sku) REFERENCES items(sku) ON DELETE RESTRICT,
# # #   CONSTRAINT fk_receipt_lines_loc FOREIGN KEY (location_id) REFERENCES locations(id) ON DELETE SET NULL
# # # ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

# # # CREATE TABLE IF NOT EXISTS deliveries (
# # #   id INT AUTO_INCREMENT PRIMARY KEY,
# # #   delivery_no VARCHAR(128) NOT NULL UNIQUE,
# # #   order_ref VARCHAR(128) DEFAULT NULL,
# # #   recipient VARCHAR(255) DEFAULT NULL,
# # #   address TEXT,
# # #   vehicle_reg VARCHAR(64),
# # #   driver_name VARCHAR(128),
# # #   remarks TEXT,
# # #   created_by VARCHAR(128) DEFAULT NULL,
# # #   created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
# # #   updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
# # # ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

# # # CREATE TABLE IF NOT EXISTS delivery_lines (
# # #   id INT AUTO_INCREMENT PRIMARY KEY,
# # #   delivery_id INT NOT NULL,
# # #   item_sku VARCHAR(128) NOT NULL,
# # #   qty INT NOT NULL,
# # #   unit VARCHAR(64) DEFAULT 'pcs',
# # #   location_id INT DEFAULT NULL,
# # #   batch_no VARCHAR(128) DEFAULT NULL,
# # #   line_notes TEXT,
# # #   created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
# # #   CONSTRAINT fk_delivery_lines_delivery FOREIGN KEY (delivery_id) REFERENCES deliveries(id) ON DELETE CASCADE,
# # #   CONSTRAINT fk_delivery_lines_item FOREIGN KEY (item_sku) REFERENCES items(sku) ON DELETE RESTRICT,
# # #   CONSTRAINT fk_delivery_lines_loc FOREIGN KEY (location_id) REFERENCES locations(id) ON DELETE SET NULL
# # # ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

# # # CREATE TABLE IF NOT EXISTS stock_ledger (
# # #   id BIGINT AUTO_INCREMENT PRIMARY KEY,
# # #   sku VARCHAR(128) DEFAULT NULL,
# # #   item_sku VARCHAR(128) DEFAULT NULL,
# # #   qty INT NOT NULL,
# # #   txn_type VARCHAR(32) NOT NULL,
# # #   location_id INT DEFAULT NULL,
# # #   from_location_id INT DEFAULT NULL,
# # #   to_location_id INT DEFAULT NULL,
# # #   reference VARCHAR(255) DEFAULT NULL,
# # #   batch_no VARCHAR(128) DEFAULT NULL,
# # #   created_by VARCHAR(128) DEFAULT NULL,
# # #   created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
# # #   notes TEXT,
# # #   INDEX idx_ledger_sku (sku),
# # #   INDEX idx_ledger_item_sku (item_sku),
# # #   CONSTRAINT fk_ledger_from_loc FOREIGN KEY (from_location_id) REFERENCES locations(id) ON DELETE SET NULL,
# # #   CONSTRAINT fk_ledger_to_loc FOREIGN KEY (to_location_id) REFERENCES locations(id) ON DELETE SET NULL
# # # ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

# # # CREATE TABLE IF NOT EXISTS inventory_counts (
# # #   id INT AUTO_INCREMENT PRIMARY KEY,
# # #   count_no VARCHAR(128) NOT NULL UNIQUE,
# # #   performed_by VARCHAR(128),
# # #   location_id INT DEFAULT NULL,
# # #   notes TEXT,
# # #   created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
# # #   CONSTRAINT fk_counts_loc FOREIGN KEY (location_id) REFERENCES locations(id) ON DELETE SET NULL
# # # ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

# # # CREATE TABLE IF NOT EXISTS inventory_count_lines (
# # #   id INT AUTO_INCREMENT PRIMARY KEY,
# # #   count_id INT NOT NULL,
# # #   item_sku VARCHAR(128) NOT NULL,
# # #   counted_qty INT NOT NULL,
# # #   expected_qty INT DEFAULT NULL,
# # #   variance INT AS (counted_qty - IFNULL(expected_qty,0)) STORED,
# # #   notes TEXT,
# # #   CONSTRAINT fk_count_lines_count FOREIGN KEY (count_id) REFERENCES inventory_counts(id) ON DELETE CASCADE,
# # #   CONSTRAINT fk_count_lines_item FOREIGN KEY (item_sku) REFERENCES items(sku) ON DELETE RESTRICT
# # # ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
