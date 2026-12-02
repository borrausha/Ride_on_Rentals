"""
Fix existing vehicle prices from USD to proper INR values,
and fix hub_city assignments from defaults.
Run once to update the existing seeded vehicles.
"""
from database import get_connection

INR_UPDATES = [
    # (name pattern, new_price_inr, hub_city, hub_address, lat, lng)
    ("Apex Executive Sedan",   3200.00, "Bengaluru",  "MG Road Central Hub, Bengaluru",           12.9756, 77.6066),
    ("Horizon Ridge SUV",      4200.00, "Mumbai",     "Bandra Kurla Complex Hub, Mumbai",          19.0653, 72.8680),
    ("Metro Pulse Hatchback",  1950.00, "New Delhi",  "Connaught Place Hub, New Delhi",            28.6315, 77.2167),
    ("Sapphire Grand Coupe",   6800.00, "Bengaluru",  "Indiranagar 100ft Road Hub, Bengaluru",     12.9784, 77.6408),
    ("Ironclad Cruiser 350",   1250.00, "Bengaluru",  "Koramangala 4th Block Hub, Bengaluru",      12.9352, 77.6245),
    ("BlueStreak",             1850.00, "Pune",       "Koregaon Park Hub, Pune",                   18.5362, 73.8940),
    ("VoltGlide City Scooter",  750.00, "Hyderabad",  "HITEC City Hub, Hyderabad",                 17.4435, 78.3772),
    ("Summit Explorer",        2400.00, "Chennai",    "Anna Nagar Hub, Chennai",                   13.0850, 80.2101),
]

conn = get_connection()
cursor = conn.cursor()

for name_part, price, city, address, lat, lng in INR_UPDATES:
    cursor.execute(
        """UPDATE vehicles
           SET price_per_day = %s, hub_city = %s, hub_address = %s, latitude = %s, longitude = %s
           WHERE name LIKE %s""",
        (price, city, address, lat, lng, f"%{name_part}%")
    )
    print(f"Updated: {name_part} -> Rs.{price:,.0f} / {city}")

conn.commit()
cursor.close()
conn.close()
print("Vehicle prices and hubs updated to INR successfully!")
