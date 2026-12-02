"""
chatbot.py - Gemini AI Assistant Integration for Ride On Rentals

Uses the official google-genai SDK (Interactions API) with live MySQL tool
calling for vehicle recommendations, INR cost estimates, and booking lookups.
Never fabricates an active AI connection if GEMINI_API_KEY is missing.
"""

import json
import os
from datetime import datetime

from database import get_connection
from pricing import calculate_rental_breakdown, format_inr

try:
    from google import genai
except ImportError:
    genai = None

DEFAULT_GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen")

SYSTEM_INSTRUCTION = """You are the official AI Ride Concierge for Ride On Rentals (India).
Help customers with car and bike rentals in India using clear, friendly, concise answers.

Rules:
1. Always quote all prices in Indian Rupees (₹ INR) using Indian numbering (e.g., ₹3,200, ₹1,25,000). Never use $ or USD.
2. When recommending vehicles, estimating costs, or checking booking status, ALWAYS call the provided tools to read real live data from the MySQL database. Do not invent vehicle IDs, prices, or booking statuses.
3. Explain rental charges transparently: Base Rental (days * daily rate) + 18% GST + ₹199 Platform & Roadside Assistance Fee.
4. For booking procedures: explain that customers select pickup/return dates, pick a hub or GPS location on the map, review the INR + GST breakdown, and confirm. Requirements: valid Indian Driving License and Government ID (Aadhaar/Passport) at pickup.
5. If a user asks about their bookings and is not logged in, politely instruct them to log in first.
"""

CHAT_TOOLS = [
    {
        "type": "function",
        "name": "search_vehicles",
        "description": "Search available cars and bikes in Ride On Rentals by type, city hub, max daily INR budget, or keyword.",
        "parameters": {
            "type": "object",
            "properties": {
                "vehicle_type": {
                    "type": "string",
                    "enum": ["", "Car", "Bike"],
                    "description": "Filter by Car or Bike, or empty string for both.",
                },
                "max_price_inr": {
                    "type": "number",
                    "description": "Optional maximum daily rental rate in INR.",
                },
                "hub_city": {
                    "type": "string",
                    "description": "Optional Indian city name such as Bengaluru, Mumbai, New Delhi, Pune, Hyderabad, Chennai.",
                },
                "query": {
                    "type": "string",
                    "description": "Optional keyword such as SUV, Sedan, Scooter, Cruiser, Electric.",
                },
            },
        },
    },
    {
        "type": "function",
        "name": "calculate_rental_cost",
        "description": "Calculate exact INR rental cost including 18% GST and ₹199 service fee for a specific vehicle ID and number of days or date range.",
        "parameters": {
            "type": "object",
            "properties": {
                "vehicle_id": {
                    "type": "integer",
                    "description": "The numeric ID of the vehicle.",
                },
                "days": {
                    "type": "integer",
                    "description": "Number of rental days (minimum 1). Optional if pickup_date and return_date are provided.",
                },
                "pickup_date": {
                    "type": "string",
                    "description": "Optional YYYY-MM-DD pickup date.",
                },
                "return_date": {
                    "type": "string",
                    "description": "Optional YYYY-MM-DD return date.",
                },
            },
            "required": ["vehicle_id"],
        },
    },
    {
        "type": "function",
        "name": "get_my_booking_status",
        "description": "Retrieve the currently logged-in customer's booking history and statuses.",
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "type": "function",
        "name": "get_rental_guide",
        "description": "Return Ride On Rentals India booking rules, required documents, GST/fee structure, GPS tracking consent policy, and support contact info.",
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
]


def get_chatbot_status():
    """Report whether the Gemini SDK and GEMINI_API_KEY are configured."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if genai is None:
        return {
            "connected": False,
            "model": DEFAULT_GEMINI_MODEL,
            "reason": "Python package 'google-genai' is not installed.",
        }
    if not api_key:
        return {
            "connected": False,
            "model": DEFAULT_GEMINI_MODEL,
            "reason": "GEMINI_API_KEY is not configured in environment variables (.env).",
        }
    return {
        "connected": True,
        "model": DEFAULT_GEMINI_MODEL,
        "reason": "Connected to Gemini API.",
    }


def _tool_search_vehicles(vehicle_type="", max_price_inr=None, hub_city="", query=""):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    sql = """
        SELECT id, name, brand, model, vehicle_type, category, price_per_day,
               fuel_type, transmission, seats, mileage, hub_city, hub_address,
               availability_status
        FROM vehicles
        WHERE availability_status != 'Maintenance'
    """
    params = []

    if vehicle_type in ("Car", "Bike"):
        sql += " AND vehicle_type = %s"
        params.append(vehicle_type)
    if max_price_inr:
        sql += " AND price_per_day <= %s"
        params.append(float(max_price_inr))
    if hub_city:
        sql += " AND hub_city LIKE %s"
        params.append(f"%{hub_city.strip()}%")
    if query:
        like_q = f"%{query.strip()}%"
        sql += " AND (name LIKE %s OR brand LIKE %s OR model LIKE %s OR category LIKE %s OR fuel_type LIKE %s)"
        params.extend([like_q, like_q, like_q, like_q, like_q])

    sql += " ORDER BY price_per_day ASC LIMIT 8"
    cursor.execute(sql, tuple(params))
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    results = []
    for r in rows:
        results.append({
            "id": r["id"],
            "name": r["name"],
            "brand": r["brand"],
            "model": r["model"],
            "type": r["vehicle_type"],
            "category": r["category"],
            "price_per_day_inr": float(r["price_per_day"]),
            "price_per_day_formatted": format_inr(r["price_per_day"]),
            "fuel_type": r["fuel_type"],
            "transmission": r["transmission"],
            "seats": r["seats"],
            "hub_city": r["hub_city"],
            "availability_status": r["availability_status"],
        })
    return {"count": len(results), "vehicles": results}


def _tool_calculate_rental_cost(vehicle_id, days=1, pickup_date=None, return_date=None):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        "SELECT id, name, model, price_per_day FROM vehicles WHERE id = %s",
        (int(vehicle_id),),
    )
    vehicle = cursor.fetchone()
    cursor.close()
    conn.close()

    if not vehicle:
        return {"error": f"No vehicle found with ID {vehicle_id}."}

    calc_days = int(days or 1)
    if pickup_date and return_date:
        try:
            d1 = datetime.strptime(pickup_date, "%Y-%m-%d").date()
            d2 = datetime.strptime(return_date, "%Y-%m-%d").date()
            if d2 >= d1:
                calc_days = (d2 - d1).days + 1
        except ValueError:
            pass

    breakdown = calculate_rental_breakdown(vehicle["price_per_day"], calc_days)
    return {
        "vehicle_id": vehicle["id"],
        "vehicle_name": vehicle["name"],
        "days": breakdown["total_days"],
        "daily_rate": format_inr(breakdown["daily_rate"], show_decimals=True),
        "base_amount": format_inr(breakdown["base_amount"], show_decimals=True),
        "gst_18_percent": format_inr(breakdown["gst_amount"], show_decimals=True),
        "service_fee": format_inr(breakdown["service_fee"], show_decimals=True),
        "final_payable_amount": format_inr(breakdown["total_price"], show_decimals=True),
    }


def _tool_get_my_booking_status(user_id):
    if not user_id:
        return {
            "authenticated": False,
            "message": "User is not logged in. Ask them to log in to view their personal bookings.",
        }

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        """
        SELECT b.id, v.name AS vehicle_name, b.pickup_date, b.return_date,
               b.pickup_location, b.dropoff_location, b.total_days,
               b.total_price, b.status, b.gps_tracking_enabled
        FROM bookings b
        JOIN vehicles v ON b.vehicle_id = v.id
        WHERE b.user_id = %s
        ORDER BY b.id DESC
        LIMIT 5
        """,
        (user_id,),
    )
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    bookings = []
    for b in rows:
        bookings.append({
            "booking_id": b["id"],
            "vehicle_name": b["vehicle_name"],
            "pickup_date": str(b["pickup_date"]),
            "return_date": str(b["return_date"]),
            "pickup_location": b["pickup_location"],
            "dropoff_location": b["dropoff_location"],
            "total_days": b["total_days"],
            "final_payable_inr": format_inr(b["total_price"], show_decimals=True),
            "status": b["status"],
            "gps_tracking_enabled": bool(b["gps_tracking_enabled"]),
        })
    return {"authenticated": True, "bookings": bookings}


def _tool_get_rental_guide():
    return {
        "booking_steps": [
            "1. Browse Cars & Bikes or locate nearby rides on the Live Map.",
            "2. Select pickup & return dates and choose pickup/drop-off points.",
            "3. Review automatic INR calculation (Base Rate + 18% GST + ₹199 Roadside Fee).",
            "4. Confirm booking (overlapping dates for the same vehicle are automatically blocked).",
            "5. Optionally enable authorized GPS trip sharing on My Bookings during your ride.",
        ],
        "required_documents": "Original Indian Driving License and Government Photo ID (Aadhaar / Passport) at pickup.",
        "tax_and_fees": "18% GST on base rental plus ₹199 platform & 24/7 roadside assistance fee.",
        "support_phone": "+91 80 4568 9200",
        "support_email": "support@rideonrentals.in",
        "main_hub": "142 MG Road, Indiranagar, Bengaluru, Karnataka 560038",
    }


def _execute_tool(name, arguments, user_id):
    args = arguments or {}
    if name == "search_vehicles":
        return _tool_search_vehicles(
            vehicle_type=args.get("vehicle_type", ""),
            max_price_inr=args.get("max_price_inr"),
            hub_city=args.get("hub_city", ""),
            query=args.get("query", ""),
        )
    if name == "calculate_rental_cost":
        return _tool_calculate_rental_cost(
            vehicle_id=args.get("vehicle_id", 1),
            days=args.get("days", 1),
            pickup_date=args.get("pickup_date"),
            return_date=args.get("return_date"),
        )
    if name == "get_my_booking_status":
        return _tool_get_my_booking_status(user_id)
    if name == "get_rental_guide":
        return _tool_get_rental_guide()
    return {"error": f"Unknown tool '{name}'."}


def generate_chat_reply(user_message, conversation_history=None, user_id=None):
    """
    Send a user message to Gemini Interactions API with live database tools.
    Returns a dict with keys: ok, ai_connected, reply, history, error.
    """
    status = get_chatbot_status()
    if not status["connected"]:
        return {
            "ok": False,
            "ai_connected": False,
            "reply": None,
            "history": conversation_history or [],
            "error": (
                f"Gemini AI is currently offline ({status['reason']}). "
                "Please set GEMINI_API_KEY in your .env file and restart the server."
            ),
        }

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    client = genai.Client(api_key=api_key)

    history = list(conversation_history or [])
    history.append({
        "type": "user_input",
        "content": [{"type": "text", "text": user_message}],
    })

    try:
        interaction = None
        for _ in range(4):
            interaction = client.interactions.create(
                model=DEFAULT_GEMINI_MODEL,
                store=False,
                system_instruction=SYSTEM_INSTRUCTION,
                input=history,
                tools=CHAT_TOOLS,
            )

            function_calls = []
            for step in interaction.steps:
                history.append(step.model_dump())
                if step.type == "function_call":
                    function_calls.append(step)

            if not function_calls:
                break

            for fc in function_calls:
                result = _execute_tool(fc.name, fc.arguments, user_id)
                history.append({
                    "type": "function_result",
                    "name": fc.name,
                    "call_id": fc.id,
                    "result": [{"type": "text", "text": json.dumps(result)}],
                })

        reply_text = (interaction.output_text or "").strip() if interaction else ""
        if not reply_text:
            reply_text = "I checked your request, but could not generate a response. Please try rephrasing."

        # Keep recent turns bounded to prevent oversized session storage
        trimmed_history = history[-20:]
        return {
            "ok": True,
            "ai_connected": True,
            "reply": reply_text,
            "history": trimmed_history,
            "error": None,
        }
    except Exception as exc:
        return {
            "ok": False,
            "ai_connected": False,
            "reply": None,
            "history": conversation_history or [],
            "error": f"Gemini API error: {str(exc)}",
        }
