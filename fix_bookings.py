"""
Check and fix the existing booking amounts to reflect INR.
"""
from database import get_connection
from pricing import calculate_rental_breakdown

conn = get_connection()
cursor = conn.cursor(dictionary=True)

# Check existing bookings
cursor.execute("""
    SELECT b.id, b.vehicle_id, b.total_days, b.total_price, b.base_amount,
           b.gst_amount, b.service_fee, v.price_per_day, v.name AS vehicle_name
    FROM bookings b
    JOIN vehicles v ON b.vehicle_id = v.id
""")
bookings = cursor.fetchall()

for b in bookings:
    breakdown = calculate_rental_breakdown(b['price_per_day'], b['total_days'])
    print(f"Booking #{b['id']} ({b['vehicle_name']}): total_days={b['total_days']}, old_total=Rs.{b['total_price']}, new_total=Rs.{breakdown['total_price']:.2f}")
    cursor.execute("""
        UPDATE bookings SET base_amount=%s, gst_amount=%s, service_fee=%s, total_price=%s
        WHERE id=%s
    """, (breakdown['base_amount'], breakdown['gst_amount'], breakdown['service_fee'], breakdown['total_price'], b['id']))

conn.commit()
cursor.close()
conn.close()
print("Booking amounts recalculated to INR!")
