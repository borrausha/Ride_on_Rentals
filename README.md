# Ride On Rentals — Car & Bike Rental Platform (India)

A full-stack Flask + MySQL vehicle rental web application built for Indian city hubs, featuring transparent **₹ INR + 18% GST** billing, date-overlap-safe reservations, printable tax invoices, an interactive **Leaflet GPS map**, an admin management dashboard, and an optional **Gemini AI Ride Concierge** (`RideAI`).

---

## Key Features

- **Fleet Browsing & Filtering**: Search cars and bikes by keyword, vehicle type (`Car` / `Bike`), availability status, and maximum daily ₹ INR rate.
- **Transparent INR & GST Billing**: Automatic breakdown of base rental (`days × daily rate`), **18% GST**, and **₹199** platform & 24×7 roadside assistance fee with Indian Rupee number formatting (`₹1,25,000`).
- **Overlap-Safe Bookings & Printable Receipts**: Prevents conflicting bookings on the same vehicle dates and generates printable GST tax invoices (`/bookings/<id>/receipt`).
- **Interactive Live GPS Map (`/map`)**: Built with Leaflet and OpenStreetMap to display Indian pickup hubs and real-time vehicle availability, plus authorized trip location logging (`/api/bookings/<id>/location`).
- **Gemini AI Concierge (`RideAI`)**: Floating chatbot powered by the official `google-genai` SDK (Interactions API) with live MySQL tool calling for vehicle search, INR cost estimation, rental guidelines, and booking status checks.
- **Admin Dashboard (`/admin`)**: Manage fleet vehicles (add, edit, delete, GPS coordinates), update booking statuses (`Pending`, `Confirmed`, `Completed`, `Cancelled`), view customers, and read contact messages.

---

## Tech Stack

- **Backend**: Python 3, Flask, Werkzeug (password hashing & session security)
- **Database**: MySQL (`mysql-connector-python`)
- **AI Assistant**: Google Gemini API (`google-genai`)
- **Frontend**: HTML5, CSS3, Vanilla JavaScript, Jinja2 templates, Leaflet.js

---

## Project Structure

```text
Ride_on_Rentals/
├── app.py                  # Main Flask application, routes, APIs, and auth
├── chatbot.py              # Gemini AI concierge with live MySQL tool calling
├── database.py             # MySQL connection, auto-migration, and seed data
├── pricing.py              # INR formatting and 18% GST + service fee logic
├── schema.sql              # MySQL database schema
├── requirements.txt        # Python dependencies
├── .env.example            # Sample environment configuration
├── .gitignore              # Git ignore rules (protects .env & caches)
├── check_db.py             # Quick database verification utility
├── fix_prices.py           # One-time INR/hub migration script for legacy rows
├── fix_bookings.py         # One-time INR booking recalculation helper
├── static/
│   ├── css/style.css       # Application & chatbot styles
│   ├── js/script.js        # Validation, map, admin tabs, and chatbot client
│   └── images/             # Fleet & banner assets
└── templates/              # Jinja2 HTML templates
```

---

## Local Setup & Installation

### 1. Clone the Repository
```bash
git clone https://github.com/borrausha/Ride_on_Rentals.git
cd Ride_on_Rentals
```

### 2. Create & Activate a Virtual Environment (Recommended)
```bash
python -m venv venv
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# macOS / Linux:
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables
Copy `.env.example` to `.env` and fill in your local MySQL credentials and optional Gemini API key:
```bash
cp .env.example .env
```
Edit `.env`:
```env
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_mysql_password
MYSQL_DATABASE=ride_on_rentals
FLASK_SECRET_KEY=replace-with-a-strong-random-secret

# Optional: enables live Gemini AI replies in RideAI
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-4-hydrogen
```

### 5. Initialize MySQL Database
Ensure your MySQL server is running, then initialize the schema and starter Indian fleet/accounts:
```bash
python database.py
```
*(Alternatively, you can import `schema.sql` directly into MySQL.)*

### 6. Run the Application
```bash
python app.py
```
Open your browser and visit `http://127.0.0.1:5000`.

---

## Starter Demo Accounts

When `database.py` seeds an empty `users` table, two starter accounts are created for local testing:

| Role     | Email                         | Password       |
| -------- | ----------------------------- | -------------- |
| Admin    | `admin@rideonrentals.com`     | `Admin@123`    |
| Customer | `customer@rideonrentals.com`  | `Customer@123` |

> **Security Note**: Change or remove starter accounts and set a strong `FLASK_SECRET_KEY` before deploying to any public environment. Never commit your `.env` file.
