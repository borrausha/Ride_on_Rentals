"""
database.py - MySQL Database Connection, Safe Migration, and Initialization

Connects to MySQL via mysql-connector-python, creates tables if missing,
safely migrates existing tables for GPS/INR upgrades without losing data,
and seeds starter vehicles and accounts in INR.
"""

import os
import mysql.connector
from mysql.connector import Error
from werkzeug.security import generate_password_hash


def load_local_env():
    """Load key=value pairs from a .env file in the project root if present."""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if not os.path.exists(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as env_file:
        for raw_line in env_file:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


load_local_env()


def get_db_config():
    """Return MySQL connection settings from environment variables."""
    return {
        "host": os.environ.get("MYSQL_HOST", "localhost"),
        "port": int(os.environ.get("MYSQL_PORT", "3306")),
        "user": os.environ.get("MYSQL_USER", "root"),
        "password": os.environ.get("MYSQL_PASSWORD", ""),
        "database": os.environ.get("MYSQL_DATABASE", "ride_on_rentals"),
    }


def get_connection(use_database=True):
    """Create and return a MySQL connection."""
    cfg = get_db_config()
    params = {
        "host": cfg["host"],
        "port": cfg["port"],
        "user": cfg["user"],
        "password": cfg["password"],
        "charset": "utf8mb4",
        "collation": "utf8mb4_unicode_ci",
    }
    if use_database:
        params["database"] = cfg["database"]
    return mysql.connector.connect(**params)


def add_column_if_missing(cursor, db_name, table_name, column_name, definition):
    """Safely add a column to an existing table without touching stored rows."""
    cursor.execute(
        """
        SELECT COUNT(*) AS col_count
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND COLUMN_NAME = %s
        """,
        (db_name, table_name, column_name),
    )
    if cursor.fetchone()["col_count"] == 0:
        cursor.execute(f"ALTER TABLE `{table_name}` ADD COLUMN `{column_name}` {definition}")


def migrate_existing_tables(cursor, db_name):
    """Add GPS, INR tax, and route columns to existing installations safely."""
    vehicle_migrations = [
        ("hub_city", "VARCHAR(80) NOT NULL DEFAULT 'Bengaluru'"),
        ("hub_address", "VARCHAR(180) NOT NULL DEFAULT 'MG Road Central Hub, Bengaluru'"),
        ("latitude", "DECIMAL(10, 7) NOT NULL DEFAULT 12.9716000"),
        ("longitude", "DECIMAL(10, 7) NOT NULL DEFAULT 77.5946000"),
        ("gps_consent", "TINYINT(1) NOT NULL DEFAULT 1"),
        ("last_location_update", "TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP"),
    ]
    for col, col_def in vehicle_migrations:
        add_column_if_missing(cursor, db_name, "vehicles", col, col_def)

    booking_migrations = [
        ("dropoff_location", "VARCHAR(150) NOT NULL DEFAULT 'Same as Pickup Hub'"),
        ("pickup_lat", "DECIMAL(10, 7) NULL"),
        ("pickup_lng", "DECIMAL(10, 7) NULL"),
        ("dropoff_lat", "DECIMAL(10, 7) NULL"),
        ("dropoff_lng", "DECIMAL(10, 7) NULL"),
        ("estimated_distance_km", "DECIMAL(8, 2) NULL"),
        ("estimated_duration_min", "INT NULL"),
        ("base_amount", "DECIMAL(10, 2) NOT NULL DEFAULT 0.00"),
        ("gst_amount", "DECIMAL(10, 2) NOT NULL DEFAULT 0.00"),
        ("service_fee", "DECIMAL(10, 2) NOT NULL DEFAULT 0.00"),
        ("gps_tracking_enabled", "TINYINT(1) NOT NULL DEFAULT 0"),
        ("current_lat", "DECIMAL(10, 7) NULL"),
        ("current_lng", "DECIMAL(10, 7) NULL"),
        ("last_tracked_at", "TIMESTAMP NULL"),
    ]
    for col, col_def in booking_migrations:
        add_column_if_missing(cursor, db_name, "bookings", col, col_def)


def init_db():
    """Create the database, tables, safe migrations, and starter Indian records."""
    cfg = get_db_config()
    db_name = cfg["database"]

    conn = get_connection(use_database=False)
    cursor = conn.cursor()
    cursor.execute(
        f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
        "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
    )
    cursor.close()
    conn.close()

    conn = get_connection(use_database=True)
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            full_name VARCHAR(100) NOT NULL,
            email VARCHAR(120) NOT NULL UNIQUE,
            phone VARCHAR(20) NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            role ENUM('customer', 'admin') NOT NULL DEFAULT 'customer',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS vehicles (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(120) NOT NULL,
            brand VARCHAR(80) NOT NULL,
            model VARCHAR(80) NOT NULL,
            vehicle_type ENUM('Car', 'Bike') NOT NULL,
            category VARCHAR(60) NOT NULL,
            price_per_day DECIMAL(10, 2) NOT NULL,
            fuel_type VARCHAR(40) NOT NULL,
            transmission VARCHAR(40) NOT NULL,
            seats INT NOT NULL DEFAULT 2,
            mileage VARCHAR(40) NOT NULL,
            year INT NOT NULL,
            registration_number VARCHAR(40) NOT NULL UNIQUE,
            image_url VARCHAR(255) NOT NULL,
            description TEXT NOT NULL,
            availability_status ENUM('Available', 'Booked', 'Maintenance') NOT NULL DEFAULT 'Available',
            featured TINYINT(1) NOT NULL DEFAULT 0,
            hub_city VARCHAR(80) NOT NULL DEFAULT 'Bengaluru',
            hub_address VARCHAR(180) NOT NULL DEFAULT 'MG Road Central Hub, Bengaluru',
            latitude DECIMAL(10, 7) NOT NULL DEFAULT 12.9716000,
            longitude DECIMAL(10, 7) NOT NULL DEFAULT 77.5946000,
            gps_consent TINYINT(1) NOT NULL DEFAULT 1,
            last_location_update TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            vehicle_id INT NOT NULL,
            customer_name VARCHAR(100) NOT NULL,
            customer_email VARCHAR(120) NOT NULL,
            customer_phone VARCHAR(20) NOT NULL,
            pickup_location VARCHAR(150) NOT NULL,
            dropoff_location VARCHAR(150) NOT NULL DEFAULT 'Same as Pickup Hub',
            pickup_lat DECIMAL(10, 7) NULL,
            pickup_lng DECIMAL(10, 7) NULL,
            dropoff_lat DECIMAL(10, 7) NULL,
            dropoff_lng DECIMAL(10, 7) NULL,
            estimated_distance_km DECIMAL(8, 2) NULL,
            estimated_duration_min INT NULL,
            pickup_date DATE NOT NULL,
            return_date DATE NOT NULL,
            total_days INT NOT NULL,
            base_amount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
            gst_amount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
            service_fee DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
            total_price DECIMAL(10, 2) NOT NULL,
            notes TEXT,
            status ENUM('Pending', 'Confirmed', 'Completed', 'Cancelled') NOT NULL DEFAULT 'Pending',
            gps_tracking_enabled TINYINT(1) NOT NULL DEFAULT 0,
            current_lat DECIMAL(10, 7) NULL,
            current_lng DECIMAL(10, 7) NULL,
            last_tracked_at TIMESTAMP NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT fk_bookings_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
            CONSTRAINT fk_bookings_vehicle FOREIGN KEY (vehicle_id) REFERENCES vehicles(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS vehicle_location_logs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            booking_id INT NOT NULL,
            vehicle_id INT NOT NULL,
            latitude DECIMAL(10, 7) NOT NULL,
            longitude DECIMAL(10, 7) NOT NULL,
            recorded_by ENUM('customer', 'admin', 'driver') NOT NULL DEFAULT 'customer',
            recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT fk_loc_booking FOREIGN KEY (booking_id) REFERENCES bookings(id) ON DELETE CASCADE,
            CONSTRAINT fk_loc_vehicle FOREIGN KEY (vehicle_id) REFERENCES vehicles(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS contact_messages (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NULL,
            name VARCHAR(100) NOT NULL,
            email VARCHAR(120) NOT NULL,
            phone VARCHAR(20) DEFAULT '',
            subject VARCHAR(150) NOT NULL,
            message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT fk_contact_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
        )
    """)

    # Preserve existing rows and safely add any missing upgrade columns
    migrate_existing_tables(cursor, db_name)

    # Seed default Admin and Demo Customer if users table is empty
    cursor.execute("SELECT COUNT(*) AS count FROM users")
    if cursor.fetchone()["count"] == 0:
        seed_users = [
            (
                "Ride On Admin",
                "admin@rideonrentals.com",
                "+91 98450 11220",
                generate_password_hash("Admin@123"),
                "admin",
            ),
            (
                "Aarav Sharma",
                "customer@rideonrentals.com",
                "+91 98201 44556",
                generate_password_hash("Customer@123"),
                "customer",
            ),
        ]
        cursor.executemany(
            """
            INSERT INTO users (full_name, email, phone, password_hash, role)
            VALUES (%s, %s, %s, %s, %s)
            """,
            seed_users,
        )

    # Seed starter Cars and Bikes with INR rates and Indian hub GPS coordinates
    cursor.execute("SELECT COUNT(*) AS count FROM vehicles")
    if cursor.fetchone()["count"] == 0:
        seed_vehicles = [
            (
                "Apex Executive Sedan",
                "Toyota",
                "Camry Hybrid 2025",
                "Car",
                "Sedan",
                3200.00,
                "Hybrid",
                "Automatic",
                5,
                "22 km/l",
                2025,
                "KA-01-RR-1001",
                "/static/images/car-sedan.jpg",
                "Smooth, whisper-quiet hybrid sedan with adaptive cruise control, Apple CarPlay, dual-zone climate control, and spacious boot for highway or city travel.",
                "Available",
                1,
                "Bengaluru",
                "MG Road Central Hub, Bengaluru",
                12.9756000,
                77.6066000,
            ),
            (
                "Horizon Ridge SUV",
                "Hyundai",
                "Creta SX(O) 2025",
                "Car",
                "SUV",
                4200.00,
                "Petrol",
                "Automatic",
                5,
                "17 km/l",
                2025,
                "MH-02-RR-1002",
                "/static/images/car-suv.jpg",
                "Spacious SUV built for family road trips across highways and hill stations. Equipped with panoramic sunroof, 360-degree camera, and ventilated seats.",
                "Available",
                1,
                "Mumbai",
                "Bandra Kurla Complex Hub, Mumbai",
                19.0653000,
                72.8680000,
            ),
            (
                "Metro Pulse Hatchback",
                "Tata",
                "Altroz XZ+ 2025",
                "Car",
                "Hatchback",
                1950.00,
                "Petrol",
                "Automatic",
                5,
                "19 km/l",
                2025,
                "DL-03-RR-1003",
                "/static/images/car-hatchback.jpg",
                "Nimble and fuel-efficient city hatchback that parks effortlessly in urban hubs while delivering comfortable highway stability.",
                "Available",
                0,
                "New Delhi",
                "Connaught Place Hub, New Delhi",
                28.6315000,
                77.2167000,
            ),
            (
                "Sapphire Grand Coupe",
                "BMW",
                "330Li M Sport",
                "Car",
                "Luxury",
                6800.00,
                "Petrol",
                "Automatic",
                5,
                "14 km/l",
                2025,
                "KA-03-RR-1004",
                "/static/images/car-coupe.svg",
                "Executive luxury sedan-coupe offering sporty handling, Vernasca leather seating, Harman Kardon audio, and chauffeur-ready rear legroom.",
                "Available",
                1,
                "Bengaluru",
                "Indiranagar 100ft Road Hub, Bengaluru",
                12.9784000,
                77.6408000,
            ),
            (
                "Ironclad Cruiser 350",
                "Royal Enfield",
                "Meteor 350",
                "Bike",
                "Cruiser",
                1250.00,
                "Petrol",
                "Manual",
                2,
                "36 km/l",
                2025,
                "GA-07-RR-2001",
                "/static/images/bike-cruiser.jpg",
                "Relaxed, torque-rich cruiser motorcycle ideal for coastal and highway rides. Features upright ergonomics, dual-channel ABS, and Tripper navigation.",
                "Available",
                1,
                "Bengaluru",
                "Koramangala 4th Block Hub, Bengaluru",
                12.9352000,
                77.6245000,
            ),
            (
                "BlueStreak R15 Sport",
                "Yamaha",
                "YZF-R15 V4",
                "Bike",
                "Sport",
                1850.00,
                "Petrol",
                "Manual",
                2,
                "40 km/l",
                2025,
                "PN-12-RR-2002",
                "/static/images/bike-sport.jpg",
                "Agile sport bike with liquid-cooled engine, quick-shifter, traction control, and aerodynamic fairing for weekend canyon and expressway rides.",
                "Available",
                1,
                "Pune",
                "Koregaon Park Hub, Pune",
                18.5362000,
                73.8940000,
            ),
            (
                "VoltGlide City Scooter",
                "Ather",
                "450X Pro",
                "Bike",
                "Scooter",
                750.00,
                "Electric",
                "Automatic",
                2,
                "145 km range",
                2025,
                "TS-09-RR-2003",
                "/static/images/bike-scooter.svg",
                "Zero-emission electric scooter with instant torque, Google-powered dashboard navigation, under-seat helmet storage, and effortless city commuting.",
                "Available",
                0,
                "Hyderabad",
                "HITEC City Hub, Hyderabad",
                17.4435000,
                78.3772000,
            ),
            (
                "Summit Explorer 450",
                "Royal Enfield",
                "Himalayan 450",
                "Bike",
                "Adventure",
                2400.00,
                "Petrol",
                "Manual",
                2,
                "30 km/l",
                2025,
                "TN-01-RR-2004",
                "/static/images/bike-adventure.svg",
                "Versatile adventure tourer built for Western Ghats and Himalayan expeditions. Includes tall windshield, switchable ABS, and luggage mounts.",
                "Available",
                1,
                "Chennai",
                "Anna Nagar Hub, Chennai",
                13.0850000,
                80.2101000,
            ),
        ]
        cursor.executemany(
            """
            INSERT INTO vehicles (
                name, brand, model, vehicle_type, category, price_per_day,
                fuel_type, transmission, seats, mileage, year,
                registration_number, image_url, description,
                availability_status, featured, hub_city, hub_address,
                latitude, longitude
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            seed_vehicles,
        )

    conn.commit()
    cursor.close()
    conn.close()


if __name__ == "__main__":
    try:
        init_db()
        print("Database 'ride_on_rentals' initialized and upgraded successfully!")
    except Error as err:
        print(f"MySQL Error: {err}")
