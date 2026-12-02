"""
app.py - Main Flask Application for Ride On Rentals (Upgraded: GPS, AI & INR)

Handles routing, authentication, vehicle search/filtering, date-overlap-safe
INR bookings with GST breakdown, printable receipts, authorized Leaflet GPS
tracking, and the Gemini AI concierge chatbot.
"""

from datetime import date, datetime
from functools import wraps
import os
import re
from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from mysql.connector import Error
from werkzeug.security import check_password_hash, generate_password_hash

from chatbot import generate_chat_reply, get_chatbot_status
from database import get_connection, init_db
from pricing import GST_RATE, SERVICE_FEE_INR, calculate_rental_breakdown, format_inr

app = Flask(__name__)
app.secret_key = os.environ.get(
    "FLASK_SECRET_KEY", "ride-on-rentals-dev-secret-key"
)

# Register Indian Rupee Jinja2 filters
app.jinja_env.filters["inr"] = lambda value: format_inr(value, show_decimals=None)
app.jinja_env.filters["inr_exact"] = lambda value: format_inr(value, show_decimals=True)

EMAIL_REGEX = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PHONE_REGEX = re.compile(r"^[0-9+\-\s()]{7,20}$")
VALID_BOOKING_STATUSES = {"Pending", "Confirmed", "Completed", "Cancelled"}
VALID_VEHICLE_TYPES = {"Car", "Bike"}
VALID_VEHICLE_STATUSES = {"Available", "Booked", "Maintenance"}

INDIAN_HUBS = [
    {"city": "Bengaluru", "name": "MG Road Central Hub, Bengaluru", "lat": 12.9756, "lng": 77.6066},
    {"city": "Bengaluru", "name": "Kempegowda International Airport Hub", "lat": 13.1986, "lng": 77.7066},
    {"city": "Bengaluru", "name": "Koramangala 4th Block Hub, Bengaluru", "lat": 12.9352, "lng": 77.6245},
    {"city": "Mumbai", "name": "Bandra Kurla Complex Hub, Mumbai", "lat": 19.0653, "lng": 72.8680},
    {"city": "Mumbai", "name": "Chhatrapati Shivaji Airport Terminal 2, Mumbai", "lat": 19.0896, "lng": 72.8656},
    {"city": "New Delhi", "name": "Connaught Place Hub, New Delhi", "lat": 28.6315, "lng": 77.2167},
    {"city": "Pune", "name": "Koregaon Park Hub, Pune", "lat": 18.5362, "lng": 73.8940},
    {"city": "Hyderabad", "name": "HITEC City Hub, Hyderabad", "lat": 17.4435, "lng": 78.3772},
    {"city": "Chennai", "name": "Anna Nagar Hub, Chennai", "lat": 13.0850, "lng": 80.2101},
]


def is_safe_next_url(target):
    """Allow redirects only to relative local paths."""
    return bool(target and target.startswith("/") and not target.startswith("//"))


def parse_optional_coord(raw_val, min_val, max_val):
    """Parse optional float coordinate within valid bounds."""
    if raw_val is None or str(raw_val).strip() == "":
        return None
    try:
        val = float(raw_val)
    except (TypeError, ValueError):
        return None
    if min_val <= val <= max_val:
        return round(val, 7)
    return None


def parse_optional_positive_float(raw_val):
    if raw_val is None or str(raw_val).strip() == "":
        return None
    try:
        val = float(raw_val)
        return round(val, 2) if val >= 0 else None
    except (TypeError, ValueError):
        return None


def parse_optional_positive_int(raw_val):
    if raw_val is None or str(raw_val).strip() == "":
        return None
    try:
        val = int(float(raw_val))
        return val if val >= 0 else None
    except (TypeError, ValueError):
        return None


def login_required(view_func):
    """Require an authenticated user session."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login", next=request.path))
        return view_func(*args, **kwargs)

    return wrapped


def admin_required(view_func):
    """Require an authenticated admin session."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if session.get("role") != "admin":
            flash("Admin login is required to access the dashboard.", "warning")
            return redirect(url_for("admin_login", next=request.path))
        return view_func(*args, **kwargs)

    return wrapped


@app.context_processor
def inject_global_context():
    """Expose chatbot connection status and Indian hub presets to all templates."""
    return {
        "chatbot_status": get_chatbot_status(),
        "gst_percent": int(GST_RATE * 100),
        "service_fee_inr": SERVICE_FEE_INR,
    }


def sync_vehicle_availability(cursor, vehicle_id):
    """
    Keep vehicle availability accurate for today without overriding Maintenance.
    Marks 'Booked' if an active booking covers today; otherwise 'Available'.
    """
    cursor.execute(
        "SELECT availability_status FROM vehicles WHERE id = %s",
        (vehicle_id,),
    )
    vehicle = cursor.fetchone()
    if not vehicle or vehicle["availability_status"] == "Maintenance":
        return

    today_str = date.today().isoformat()
    cursor.execute(
        """
        SELECT COUNT(*) AS active_today
        FROM bookings
        WHERE vehicle_id = %s
          AND status IN ('Pending', 'Confirmed')
          AND pickup_date <= %s
          AND return_date >= %s
        """,
        (vehicle_id, today_str, today_str),
    )
    active_today = cursor.fetchone()["active_today"]
    new_status = "Booked" if active_today > 0 else "Available"
    cursor.execute(
        "UPDATE vehicles SET availability_status = %s WHERE id = %s",
        (new_status, vehicle_id),
    )


def parse_vehicle_form(form):
    """Validate and normalize admin vehicle add/edit form inputs."""
    name = form.get("name", "").strip()
    brand = form.get("brand", "").strip()
    model = form.get("model", "").strip()
    vehicle_type = form.get("vehicle_type", "").strip()
    category = form.get("category", "").strip()
    fuel_type = form.get("fuel_type", "").strip()
    transmission = form.get("transmission", "").strip()
    mileage = form.get("mileage", "").strip()
    registration_number = form.get("registration_number", "").strip().upper()
    image_url = form.get("image_url", "").strip() or "/static/images/car-sedan.jpg"
    description = form.get("description", "").strip()
    availability_status = form.get("availability_status", "Available").strip()
    featured = 1 if form.get("featured") else 0
    hub_city = form.get("hub_city", "Bengaluru").strip() or "Bengaluru"
    hub_address = form.get("hub_address", f"{hub_city} Central Hub").strip()

    if not all([name, brand, model, category, fuel_type, transmission, mileage, registration_number, description]):
        return None, "Please fill in all required vehicle fields."

    if vehicle_type not in VALID_VEHICLE_TYPES:
        return None, "Vehicle type must be Car or Bike."

    if availability_status not in VALID_VEHICLE_STATUSES:
        return None, "Invalid availability status."

    try:
        price_per_day = round(float(form.get("price_per_day", 0)), 2)
        seats = int(form.get("seats", 0))
        year = int(form.get("year", 0))
    except ValueError:
        return None, "Price, seats, and year must be valid numbers."

    if price_per_day <= 0 or seats < 1 or year < 2000 or year > 2035:
        return None, "Please enter realistic values for price, seats, and year."

    lat = parse_optional_coord(form.get("latitude"), -90.0, 90.0)
    lng = parse_optional_coord(form.get("longitude"), -180.0, 180.0)
    if lat is None:
        lat = 12.9716000
    if lng is None:
        lng = 77.5946000

    return {
        "name": name,
        "brand": brand,
        "model": model,
        "vehicle_type": vehicle_type,
        "category": category,
        "price_per_day": price_per_day,
        "fuel_type": fuel_type,
        "transmission": transmission,
        "seats": seats,
        "mileage": mileage,
        "year": year,
        "registration_number": registration_number,
        "image_url": image_url,
        "description": description,
        "availability_status": availability_status,
        "featured": featured,
        "hub_city": hub_city,
        "hub_address": hub_address,
        "latitude": lat,
        "longitude": lng,
    }, None


# ---------------- Public Routes ----------------


@app.route("/")
def index():
    """Home page showing hero, quick search, and featured vehicles."""
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        """
        SELECT * FROM vehicles
        WHERE featured = 1
        ORDER BY id ASC
        LIMIT 6
        """
    )
    featured_vehicles = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("index.html", featured_vehicles=featured_vehicles)


@app.route("/vehicles")
def vehicles():
    """Vehicle listing page with search and filter support."""
    q = request.args.get("q", "").strip()
    vehicle_type = request.args.get("vehicle_type", "").strip()
    availability = request.args.get("availability", "").strip()
    max_price_raw = request.args.get("max_price", "").strip()

    sql = "SELECT * FROM vehicles WHERE 1=1"
    params = []

    if q:
        like_term = f"%{q}%"
        sql += " AND (name LIKE %s OR brand LIKE %s OR model LIKE %s OR category LIKE %s OR hub_city LIKE %s)"
        params.extend([like_term, like_term, like_term, like_term, like_term])

    if vehicle_type in VALID_VEHICLE_TYPES:
        sql += " AND vehicle_type = %s"
        params.append(vehicle_type)

    if availability in VALID_VEHICLE_STATUSES:
        sql += " AND availability_status = %s"
        params.append(availability)

    if max_price_raw:
        try:
            max_price = float(max_price_raw)
            if max_price > 0:
                sql += " AND price_per_day <= %s"
                params.append(max_price)
        except ValueError:
            flash("Maximum price filter ignored because it was not a valid number.", "warning")
            max_price_raw = ""

    sql += " ORDER BY featured DESC, id ASC"

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(sql, tuple(params))
    vehicles_list = cursor.fetchall()
    cursor.close()
    conn.close()

    filters = {
        "q": q,
        "vehicle_type": vehicle_type,
        "availability": availability,
        "max_price": max_price_raw,
    }
    return render_template("vehicles.html", vehicles_list=vehicles_list, filters=filters)


@app.route("/vehicles/<int:vehicle_id>")
def vehicle_details(vehicle_id):
    """Detailed specifications, hub map location, and reserved dates for a vehicle."""
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM vehicles WHERE id = %s", (vehicle_id,))
    vehicle = cursor.fetchone()
    if not vehicle:
        cursor.close()
        conn.close()
        flash("Vehicle not found.", "error")
        return redirect(url_for("vehicles"))

    cursor.execute(
        """
        SELECT pickup_date, return_date, status
        FROM bookings
        WHERE vehicle_id = %s
          AND status IN ('Pending', 'Confirmed')
          AND return_date >= %s
        ORDER BY pickup_date ASC
        """,
        (vehicle_id, date.today().isoformat()),
    )
    upcoming_bookings = cursor.fetchall()

    cursor.close()
    conn.close()
    return render_template(
        "vehicle_details.html",
        vehicle=vehicle,
        upcoming_bookings=upcoming_bookings,
    )


# ---------------- GPS & Live Map Routes ----------------


@app.route("/map")
def live_map():
    """Interactive GPS map showing available vehicles, pickup/dropoff routing, and live trips."""
    return render_template("map.html", indian_hubs=INDIAN_HUBS)


@app.route("/api/vehicles/locations")
def api_vehicle_locations():
    """Return vehicle markers and latest shared coordinates for Leaflet map."""
    vehicle_type = request.args.get("vehicle_type", "").strip()
    only_available = request.args.get("only_available", "").strip() == "1"

    sql = """
        SELECT id, name, brand, model, vehicle_type, category, price_per_day,
               availability_status, hub_city, hub_address, latitude, longitude,
               image_url, gps_consent, last_location_update
        FROM vehicles
        WHERE 1=1
    """
    params = []
    if vehicle_type in VALID_VEHICLE_TYPES:
        sql += " AND vehicle_type = %s"
        params.append(vehicle_type)
    if only_available:
        sql += " AND availability_status = 'Available'"

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(sql, tuple(params))
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    vehicles_json = []
    for row in rows:
        vehicles_json.append({
            "id": row["id"],
            "name": row["name"],
            "brand": row["brand"],
            "model": row["model"],
            "vehicle_type": row["vehicle_type"],
            "category": row["category"],
            "price_per_day": float(row["price_per_day"]),
            "price_formatted": format_inr(row["price_per_day"]),
            "availability_status": row["availability_status"],
            "hub_city": row["hub_city"],
            "hub_address": row["hub_address"],
            "latitude": float(row["latitude"]) if row["latitude"] is not None else 12.9716,
            "longitude": float(row["longitude"]) if row["longitude"] is not None else 77.5946,
            "image_url": row["image_url"],
            "gps_consent": bool(row["gps_consent"]),
            "last_location_update": str(row["last_location_update"] or ""),
        })

    return jsonify({"vehicles": vehicles_json})


@app.route("/api/bookings/<int:booking_id>/location", methods=["GET", "POST"])
@login_required
def api_booking_location(booking_id):
    """
    Authorized GPS sharing & retrieval for a specific booking.
    Only the booking owner or an admin can view or update coordinates.
    """
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        """
        SELECT b.*, v.name AS vehicle_name, v.vehicle_type, v.registration_number,
               v.latitude AS hub_lat, v.longitude AS hub_lng, v.hub_address
        FROM bookings b
        JOIN vehicles v ON b.vehicle_id = v.id
        WHERE b.id = %s
        """,
        (booking_id,),
    )
    booking = cursor.fetchone()

    if not booking:
        cursor.close()
        conn.close()
        return jsonify({"ok": False, "error": "Booking not found."}), 404

    is_owner = booking["user_id"] == session.get("user_id")
    is_admin = session.get("role") == "admin"
    if not (is_owner or is_admin):
        cursor.close()
        conn.close()
        return jsonify({"ok": False, "error": "Unauthorized to access this trip location."}), 403

    if request.method == "POST":
        payload = request.get_json(silent=True) or {}
        if booking["status"] in ("Cancelled", "Completed"):
            cursor.close()
            conn.close()
            return jsonify({
                "ok": False,
                "error": f"Live tracking is closed because booking is {booking['status']}.",
            }), 400

        if "gps_tracking_enabled" in payload and not payload["gps_tracking_enabled"]:
            cursor.execute(
                "UPDATE bookings SET gps_tracking_enabled = 0 WHERE id = %s",
                (booking_id,),
            )
            conn.commit()
            cursor.close()
            conn.close()
            return jsonify({"ok": True, "gps_tracking_enabled": False, "message": "Live GPS sharing paused."})

        lat = parse_optional_coord(payload.get("latitude"), -90.0, 90.0)
        lng = parse_optional_coord(payload.get("longitude"), -180.0, 180.0)
        if lat is None or lng is None:
            cursor.close()
            conn.close()
            return jsonify({"ok": False, "error": "Valid latitude and longitude coordinates are required."}), 400

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        recorder_role = "admin" if is_admin else "customer"

        cursor.execute(
            """
            UPDATE bookings
            SET gps_tracking_enabled = 1,
                current_lat = %s,
                current_lng = %s,
                last_tracked_at = %s
            WHERE id = %s
            """,
            (lat, lng, now_str, booking_id),
        )
        cursor.execute(
            """
            UPDATE vehicles
            SET latitude = %s,
                longitude = %s,
                last_location_update = %s
            WHERE id = %s AND gps_consent = 1
            """,
            (lat, lng, now_str, booking["vehicle_id"]),
        )
        cursor.execute(
            """
            INSERT INTO vehicle_location_logs (booking_id, vehicle_id, latitude, longitude, recorded_by)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (booking_id, booking["vehicle_id"], lat, lng, recorder_role),
        )
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({
            "ok": True,
            "gps_tracking_enabled": True,
            "latitude": lat,
            "longitude": lng,
            "last_tracked_at": now_str,
        })

    # GET latest shared coordinates and recent trail
    cursor.execute(
        """
        SELECT latitude, longitude, recorded_by, recorded_at
        FROM vehicle_location_logs
        WHERE booking_id = %s
        ORDER BY id DESC
        LIMIT 10
        """,
        (booking_id,),
    )
    logs = cursor.fetchall()
    cursor.close()
    conn.close()

    return jsonify({
        "ok": True,
        "booking_id": booking["id"],
        "vehicle_name": booking["vehicle_name"],
        "registration_number": booking["registration_number"],
        "status": booking["status"],
        "gps_tracking_enabled": bool(booking["gps_tracking_enabled"]),
        "current_lat": float(booking["current_lat"]) if booking["current_lat"] is not None else None,
        "current_lng": float(booking["current_lng"]) if booking["current_lng"] is not None else None,
        "last_tracked_at": str(booking["last_tracked_at"] or ""),
        "pickup_location": booking["pickup_location"],
        "dropoff_location": booking["dropoff_location"],
        "pickup_lat": float(booking["pickup_lat"]) if booking["pickup_lat"] is not None else float(booking["hub_lat"]),
        "pickup_lng": float(booking["pickup_lng"]) if booking["pickup_lng"] is not None else float(booking["hub_lng"]),
        "dropoff_lat": float(booking["dropoff_lat"]) if booking["dropoff_lat"] is not None else None,
        "dropoff_lng": float(booking["dropoff_lng"]) if booking["dropoff_lng"] is not None else None,
        "recent_logs": [
            {
                "latitude": float(item["latitude"]),
                "longitude": float(item["longitude"]),
                "recorded_by": item["recorded_by"],
                "recorded_at": str(item["recorded_at"]),
            }
            for item in logs
        ],
    })


# ---------------- Booking & Receipt Routes ----------------


@app.route("/book/<int:vehicle_id>", methods=["GET", "POST"])
@login_required
def book_vehicle(vehicle_id):
    """Booking form with map route picker, INR+GST calculation, and overlap check."""
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM vehicles WHERE id = %s", (vehicle_id,))
    vehicle = cursor.fetchone()
    if not vehicle:
        cursor.close()
        conn.close()
        flash("Vehicle not found.", "error")
        return redirect(url_for("vehicles"))

    if vehicle["availability_status"] == "Maintenance":
        cursor.close()
        conn.close()
        flash("This vehicle is currently under maintenance and cannot be booked.", "error")
        return redirect(url_for("vehicle_details", vehicle_id=vehicle_id))

    cursor.execute("SELECT id, full_name, email, phone FROM users WHERE id = %s", (session["user_id"],))
    current_user = cursor.fetchone()

    cursor.execute(
        """
        SELECT pickup_date, return_date, status
        FROM bookings
        WHERE vehicle_id = %s
          AND status IN ('Pending', 'Confirmed')
          AND return_date >= %s
        ORDER BY pickup_date ASC
        """,
        (vehicle_id, date.today().isoformat()),
    )
    upcoming_bookings = cursor.fetchall()

    form_data = {}

    if request.method == "POST":
        form_data = request.form.to_dict()
        pickup_str = form_data.get("pickup_date", "").strip()
        return_str = form_data.get("return_date", "").strip()
        customer_name = form_data.get("customer_name", "").strip()
        customer_email = form_data.get("customer_email", "").strip()
        customer_phone = form_data.get("customer_phone", "").strip()
        pickup_location = form_data.get("pickup_location", "").strip()
        dropoff_location = form_data.get("dropoff_location", "").strip() or pickup_location
        notes = form_data.get("notes", "").strip()

        pickup_lat = parse_optional_coord(form_data.get("pickup_lat"), -90.0, 90.0)
        pickup_lng = parse_optional_coord(form_data.get("pickup_lng"), -180.0, 180.0)
        dropoff_lat = parse_optional_coord(form_data.get("dropoff_lat"), -90.0, 90.0)
        dropoff_lng = parse_optional_coord(form_data.get("dropoff_lng"), -180.0, 180.0)
        estimated_distance_km = parse_optional_positive_float(form_data.get("estimated_distance_km"))
        estimated_duration_min = parse_optional_positive_int(form_data.get("estimated_duration_min"))
        gps_tracking_enabled = 1 if form_data.get("gps_tracking_enabled") else 0

        error_msg = None
        pickup_dt = None
        return_dt = None

        try:
            pickup_dt = datetime.strptime(pickup_str, "%Y-%m-%d").date()
            return_dt = datetime.strptime(return_str, "%Y-%m-%d").date()
        except ValueError:
            error_msg = "Please select valid pickup and return dates."

        if not error_msg:
            if pickup_dt < date.today():
                error_msg = "Pickup date cannot be in the past."
            elif return_dt < pickup_dt:
                error_msg = "Return date must be on or after the pickup date."

        if not error_msg and (len(customer_name) < 2 or not pickup_location):
            error_msg = "Please enter your full name and select a pickup location."

        if not error_msg and not EMAIL_REGEX.match(customer_email):
            error_msg = "Please enter a valid email address."

        if not error_msg and not PHONE_REGEX.match(customer_phone):
            error_msg = "Please enter a valid phone number."

        if not error_msg:
            cursor.execute(
                """
                SELECT id, pickup_date, return_date
                FROM bookings
                WHERE vehicle_id = %s
                  AND status IN ('Pending', 'Confirmed')
                  AND pickup_date <= %s
                  AND return_date >= %s
                LIMIT 1
                """,
                (vehicle_id, return_dt.isoformat(), pickup_dt.isoformat()),
            )
            conflict = cursor.fetchone()
            if conflict:
                error_msg = (
                    f"This vehicle is already booked from {conflict['pickup_date']} "
                    f"to {conflict['return_date']}. Please choose different dates."
                )

        if error_msg:
            flash(error_msg, "error")
        else:
            total_days = (return_dt - pickup_dt).days + 1
            breakdown = calculate_rental_breakdown(vehicle["price_per_day"], total_days)

            if pickup_lat is None:
                pickup_lat = float(vehicle["latitude"]) if vehicle.get("latitude") is not None else 12.9716
            if pickup_lng is None:
                pickup_lng = float(vehicle["longitude"]) if vehicle.get("longitude") is not None else 77.5946

            cursor.execute(
                """
                INSERT INTO bookings (
                    user_id, vehicle_id, customer_name, customer_email,
                    customer_phone, pickup_location, dropoff_location,
                    pickup_lat, pickup_lng, dropoff_lat, dropoff_lng,
                    estimated_distance_km, estimated_duration_min,
                    pickup_date, return_date, total_days,
                    base_amount, gst_amount, service_fee, total_price,
                    notes, status, gps_tracking_enabled
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s,
                    %s, 'Pending', %s
                )
                """,
                (
                    session["user_id"],
                    vehicle_id,
                    customer_name,
                    customer_email,
                    customer_phone,
                    pickup_location,
                    dropoff_location,
                    pickup_lat,
                    pickup_lng,
                    dropoff_lat,
                    dropoff_lng,
                    estimated_distance_km,
                    estimated_duration_min,
                    pickup_dt.isoformat(),
                    return_dt.isoformat(),
                    breakdown["total_days"],
                    breakdown["base_amount"],
                    breakdown["gst_amount"],
                    breakdown["service_fee"],
                    breakdown["total_price"],
                    notes,
                    gps_tracking_enabled,
                ),
            )
            sync_vehicle_availability(cursor, vehicle_id)
            conn.commit()
            cursor.close()
            conn.close()
            flash(
                f"Booking confirmed for {vehicle['name']} ({breakdown['total_days']} day(s), "
                f"Final Payable: {format_inr(breakdown['total_price'], show_decimals=True)})!",
                "success",
            )
            return redirect(url_for("my_bookings"))

    cursor.close()
    conn.close()
    return render_template(
        "booking.html",
        vehicle=vehicle,
        current_user=current_user,
        upcoming_bookings=upcoming_bookings,
        form_data=form_data,
        indian_hubs=INDIAN_HUBS,
        now_date=date.today().isoformat(),
    )


@app.route("/my-bookings")
@login_required
def my_bookings():
    """Customer booking history page with live GPS tracking and receipts."""
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        """
        SELECT b.*, v.name AS vehicle_name, v.model AS vehicle_model,
               v.vehicle_type, v.registration_number, v.price_per_day
        FROM bookings b
        JOIN vehicles v ON b.vehicle_id = v.id
        WHERE b.user_id = %s
        ORDER BY b.created_at DESC, b.id DESC
        """,
        (session["user_id"],),
    )
    bookings_list = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("my_bookings.html", bookings_list=bookings_list)


@app.route("/bookings/<int:booking_id>/receipt")
@login_required
def booking_receipt(booking_id):
    """Printable INR GST receipt/invoice for a booking."""
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        """
        SELECT b.*, v.name AS vehicle_name, v.brand AS vehicle_brand,
               v.model AS vehicle_model, v.vehicle_type,
               v.registration_number, v.price_per_day
        FROM bookings b
        JOIN vehicles v ON b.vehicle_id = v.id
        WHERE b.id = %s
        """,
        (booking_id,),
    )
    booking = cursor.fetchone()
    cursor.close()
    conn.close()

    if not booking:
        flash("Receipt not found.", "error")
        return redirect(url_for("my_bookings"))

    if booking["user_id"] != session.get("user_id") and session.get("role") != "admin":
        flash("You do not have permission to view this receipt.", "error")
        return redirect(url_for("my_bookings"))

    # Backfill display breakdown cleanly for any legacy rows created before upgrade
    base_val = float(booking.get("base_amount") or 0)
    gst_val = float(booking.get("gst_amount") or 0)
    fee_val = float(booking.get("service_fee") or 0)
    if base_val <= 0:
        base_val = round(float(booking["price_per_day"]) * int(booking["total_days"]), 2)
        gst_val = max(round(float(booking["total_price"]) - base_val, 2), 0.0)
        fee_val = 0.0

    return render_template(
        "receipt.html",
        booking=booking,
        base_val=base_val,
        gst_val=gst_val,
        fee_val=fee_val,
    )


@app.route("/my-bookings/cancel/<int:booking_id>", methods=["POST"])
@login_required
def cancel_my_booking(booking_id):
    """Allow customers to cancel their own pending or confirmed booking."""
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        "SELECT id, vehicle_id, status FROM bookings WHERE id = %s AND user_id = %s",
        (booking_id, session["user_id"]),
    )
    booking = cursor.fetchone()

    if not booking:
        flash("Booking not found.", "error")
    elif booking["status"] not in ("Pending", "Confirmed"):
        flash("Only Pending or Confirmed bookings can be cancelled.", "warning")
    else:
        cursor.execute(
            "UPDATE bookings SET status = 'Cancelled', gps_tracking_enabled = 0 WHERE id = %s",
            (booking_id,),
        )
        sync_vehicle_availability(cursor, booking["vehicle_id"])
        conn.commit()
        flash(f"Booking #{booking_id} has been cancelled.", "info")

    cursor.close()
    conn.close()
    return redirect(url_for("my_bookings"))


# ---------------- AI Chatbot Routes ----------------


@app.route("/api/chat/status")
def api_chat_status():
    """Return honest Gemini AI connection status without exposing credentials."""
    return jsonify(get_chatbot_status())


@app.route("/api/chat", methods=["POST"])
def api_chat():
    """Handle natural-language chatbot messages via the Gemini backend."""
    payload = request.get_json(silent=True) or {}
    user_message = str(payload.get("message", "")).strip()

    if not user_message:
        return jsonify({"ok": False, "error": "Please enter a message."}), 400
    if len(user_message) > 1000:
        return jsonify({"ok": False, "error": "Message is too long (max 1000 characters)."}), 400

    history = session.get("chat_history", [])
    result = generate_chat_reply(
        user_message=user_message,
        conversation_history=history,
        user_id=session.get("user_id"),
    )

    if result["ok"]:
        session["chat_history"] = result["history"]
        return jsonify({
            "ok": True,
            "ai_connected": True,
            "reply": result["reply"],
        })

    status_code = 503 if not result["ai_connected"] else 500
    return jsonify({
        "ok": False,
        "ai_connected": result["ai_connected"],
        "error": result["error"],
    }), status_code


@app.route("/api/chat/reset", methods=["POST"])
def api_chat_reset():
    """Clear current user's chatbot conversation history."""
    session.pop("chat_history", None)
    return jsonify({"ok": True})


# ---------------- Authentication Routes ----------------


@app.route("/register", methods=["GET", "POST"])
def register():
    """Customer registration with password hashing and validation."""
    if session.get("user_id"):
        return redirect(url_for("index"))

    form_data = {}
    if request.method == "POST":
        form_data = request.form.to_dict()
        full_name = form_data.get("full_name", "").strip()
        email = form_data.get("email", "").strip().lower()
        phone = form_data.get("phone", "").strip()
        password = form_data.get("password", "")
        confirm_password = form_data.get("confirm_password", "")

        if len(full_name) < 2:
            flash("Full name must be at least 2 characters.", "error")
        elif not EMAIL_REGEX.match(email):
            flash("Please enter a valid email address.", "error")
        elif not PHONE_REGEX.match(phone):
            flash("Please enter a valid phone number.", "error")
        elif len(password) < 6:
            flash("Password must be at least 6 characters long.", "error")
        elif password != confirm_password:
            flash("Passwords do not match.", "error")
        else:
            conn = get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
            if cursor.fetchone():
                cursor.close()
                conn.close()
                flash("An account with this email already exists.", "error")
            else:
                password_hash = generate_password_hash(password)
                cursor.execute(
                    """
                    INSERT INTO users (full_name, email, phone, password_hash, role)
                    VALUES (%s, %s, %s, %s, 'customer')
                    """,
                    (full_name, email, phone, password_hash),
                )
                conn.commit()
                cursor.close()
                conn.close()
                flash("Registration successful! Please log in with your credentials.", "success")
                return redirect(url_for("login"))

    return render_template("register.html", form_data=form_data)


@app.route("/login", methods=["GET", "POST"])
def login():
    """Customer (and user) login page."""
    next_url = request.args.get("next", "") or request.form.get("next", "")
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not EMAIL_REGEX.match(email) or not password:
            flash("Please enter a valid email and password.", "error")
        else:
            conn = get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
            user = cursor.fetchone()
            cursor.close()
            conn.close()

            if user and check_password_hash(user["password_hash"], password):
                session["user_id"] = user["id"]
                session["full_name"] = user["full_name"]
                session["email"] = user["email"]
                session["role"] = user["role"]
                flash(f"Welcome back, {user['full_name']}!", "success")
                if is_safe_next_url(next_url):
                    return redirect(next_url)
                if user["role"] == "admin":
                    return redirect(url_for("admin_dashboard"))
                return redirect(url_for("vehicles"))
            else:
                flash("Invalid email or password.", "error")

    return render_template("login.html", is_admin_login=False, next_url=next_url)


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    """Dedicated admin login portal."""
    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    next_url = request.args.get("next", "") or request.form.get("next", "")
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            if user["role"] != "admin":
                flash("This account does not have administrator privileges.", "error")
            else:
                session["user_id"] = user["id"]
                session["full_name"] = user["full_name"]
                session["email"] = user["email"]
                session["role"] = user["role"]
                flash("Signed in to Admin Dashboard.", "success")
                if is_safe_next_url(next_url):
                    return redirect(next_url)
                return redirect(url_for("admin_dashboard"))
        else:
            flash("Invalid administrator email or password.", "error")

    return render_template("login.html", is_admin_login=True, next_url=next_url)


@app.route("/logout")
def logout():
    """Log out current user."""
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


# ---------------- Contact Route ----------------


@app.route("/contact", methods=["GET", "POST"])
def contact():
    """Contact page and message submission."""
    form_data = {}
    if request.method == "POST":
        form_data = request.form.to_dict()
        name = form_data.get("name", "").strip()
        email = form_data.get("email", "").strip()
        phone = form_data.get("phone", "").strip()
        subject = form_data.get("subject", "").strip()
        message = form_data.get("message", "").strip()

        if len(name) < 2:
            flash("Please enter your name.", "error")
        elif not EMAIL_REGEX.match(email):
            flash("Please enter a valid email address.", "error")
        elif not subject:
            flash("Please enter a subject.", "error")
        elif len(message) < 10:
            flash("Please write a message of at least 10 characters.", "error")
        else:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO contact_messages (user_id, name, email, phone, subject, message)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (session.get("user_id"), name, email, phone, subject, message),
            )
            conn.commit()
            cursor.close()
            conn.close()
            flash("Thank you! Your message has been received by our support team.", "success")
            return redirect(url_for("contact"))

    return render_template("contact.html", form_data=form_data)


# ---------------- Admin Dashboard Routes ----------------


@app.route("/admin")
@admin_required
def admin_dashboard():
    """Admin dashboard to manage vehicles, bookings, live tracking, customers, and messages."""
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM vehicles ORDER BY id DESC")
    vehicles_raw = cursor.fetchall()
    vehicles_list = []
    for v in vehicles_raw:
        item = dict(v)
        item["price_per_day"] = float(item["price_per_day"])
        item["latitude"] = float(item["latitude"]) if item.get("latitude") is not None else 12.9716
        item["longitude"] = float(item["longitude"]) if item.get("longitude") is not None else 77.5946
        item["created_at"] = str(item["created_at"])
        item["last_location_update"] = str(item.get("last_location_update") or "")
        vehicles_list.append(item)

    cursor.execute(
        """
        SELECT b.*, v.name AS vehicle_name, v.registration_number
        FROM bookings b
        JOIN vehicles v ON b.vehicle_id = v.id
        ORDER BY b.created_at DESC, b.id DESC
        """
    )
    bookings_list = cursor.fetchall()

    cursor.execute(
        """
        SELECT u.id, u.full_name, u.email, u.phone, u.created_at,
               COUNT(b.id) AS booking_count
        FROM users u
        LEFT JOIN bookings b ON u.id = b.user_id
        WHERE u.role = 'customer'
        GROUP BY u.id
        ORDER BY u.id DESC
        """
    )
    customers_list = cursor.fetchall()

    cursor.execute("SELECT * FROM contact_messages ORDER BY created_at DESC")
    messages_list = cursor.fetchall()

    cursor.execute(
        """
        SELECT COALESCE(SUM(total_price), 0) AS revenue
        FROM bookings
        WHERE status IN ('Confirmed', 'Completed')
        """
    )
    total_revenue = float(cursor.fetchone()["revenue"])

    cursor.close()
    conn.close()

    stats = {
        "total_vehicles": len(vehicles_list),
        "total_bookings": len(bookings_list),
        "total_customers": len(customers_list),
        "total_revenue": total_revenue,
    }

    return render_template(
        "admin_dashboard.html",
        stats=stats,
        vehicles=vehicles_list,
        bookings=bookings_list,
        customers=customers_list,
        messages=messages_list,
    )


@app.route("/admin/vehicles/add", methods=["POST"])
@admin_required
def admin_add_vehicle():
    """Add a new car or bike to the fleet."""
    data, error_msg = parse_vehicle_form(request.form)
    if error_msg:
        flash(error_msg, "error")
        return redirect(url_for("admin_dashboard"))

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO vehicles (
                name, brand, model, vehicle_type, category, price_per_day,
                fuel_type, transmission, seats, mileage, year,
                registration_number, image_url, description,
                availability_status, featured, hub_city, hub_address,
                latitude, longitude
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                data["name"],
                data["brand"],
                data["model"],
                data["vehicle_type"],
                data["category"],
                data["price_per_day"],
                data["fuel_type"],
                data["transmission"],
                data["seats"],
                data["mileage"],
                data["year"],
                data["registration_number"],
                data["image_url"],
                data["description"],
                data["availability_status"],
                data["featured"],
                data["hub_city"],
                data["hub_address"],
                data["latitude"],
                data["longitude"],
            ),
        )
        conn.commit()
        flash(f"Vehicle '{data['name']}' added successfully!", "success")
    except Error as err:
        flash(f"Could not add vehicle: {err.msg}", "error")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("admin_dashboard"))


@app.route("/admin/vehicles/edit/<int:vehicle_id>", methods=["POST"])
@admin_required
def admin_edit_vehicle(vehicle_id):
    """Update an existing vehicle's details and GPS hub."""
    data, error_msg = parse_vehicle_form(request.form)
    if error_msg:
        flash(error_msg, "error")
        return redirect(url_for("admin_dashboard"))

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            UPDATE vehicles
            SET name = %s, brand = %s, model = %s, vehicle_type = %s,
                category = %s, price_per_day = %s, fuel_type = %s,
                transmission = %s, seats = %s, mileage = %s, year = %s,
                registration_number = %s, image_url = %s, description = %s,
                availability_status = %s, featured = %s,
                hub_city = %s, hub_address = %s, latitude = %s, longitude = %s
            WHERE id = %s
            """,
            (
                data["name"],
                data["brand"],
                data["model"],
                data["vehicle_type"],
                data["category"],
                data["price_per_day"],
                data["fuel_type"],
                data["transmission"],
                data["seats"],
                data["mileage"],
                data["year"],
                data["registration_number"],
                data["image_url"],
                data["description"],
                data["availability_status"],
                data["featured"],
                data["hub_city"],
                data["hub_address"],
                data["latitude"],
                data["longitude"],
                vehicle_id,
            ),
        )
        conn.commit()
        flash(f"Vehicle '{data['name']}' updated successfully!", "success")
    except Error as err:
        flash(f"Could not update vehicle: {err.msg}", "error")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("admin_dashboard"))


@app.route("/admin/vehicles/delete/<int:vehicle_id>", methods=["POST"])
@admin_required
def admin_delete_vehicle(vehicle_id):
    """Delete a vehicle from the fleet."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM vehicles WHERE id = %s", (vehicle_id,))
    conn.commit()
    deleted = cursor.rowcount
    cursor.close()
    conn.close()

    if deleted:
        flash("Vehicle deleted.", "info")
    else:
        flash("Vehicle not found.", "error")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/bookings/status/<int:booking_id>", methods=["POST"])
@admin_required
def admin_update_booking_status(booking_id):
    """Update a booking's status and sync vehicle availability."""
    new_status = request.form.get("status", "").strip()
    if new_status not in VALID_BOOKING_STATUSES:
        flash("Invalid booking status.", "error")
        return redirect(url_for("admin_dashboard"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT id, vehicle_id FROM bookings WHERE id = %s", (booking_id,))
    booking = cursor.fetchone()

    if not booking:
        flash("Booking not found.", "error")
    else:
        if new_status in ("Completed", "Cancelled"):
            cursor.execute(
                "UPDATE bookings SET status = %s, gps_tracking_enabled = 0 WHERE id = %s",
                (new_status, booking_id),
            )
        else:
            cursor.execute(
                "UPDATE bookings SET status = %s WHERE id = %s",
                (new_status, booking_id),
            )
        sync_vehicle_availability(cursor, booking["vehicle_id"])
        conn.commit()
        flash(f"Booking #{booking_id} updated to {new_status}.", "success")

    cursor.close()
    conn.close()
    return redirect(url_for("admin_dashboard"))


if __name__ == "__main__":
    try:
        init_db()
    except Error as err:
        print(f"Database initialization warning: {err}")
    app.run(debug=True)
