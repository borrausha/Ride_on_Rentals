-- Ride On Rentals - MySQL Database Schema (Upgraded: GPS, INR & Taxes)
CREATE DATABASE IF NOT EXISTS ride_on_rentals
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE ride_on_rentals;

-- 1. Users table (stores both customers and admins)
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(120) NOT NULL UNIQUE,
    phone VARCHAR(20) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('customer', 'admin') NOT NULL DEFAULT 'customer',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Vehicles table (stores cars, bikes, INR rates, and GPS coordinates)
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
);

-- 3. Bookings table (stores INR breakdown, GST, route coordinates, and live tracking)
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
);

-- 4. Authorized GPS location history for active trips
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
);

-- 5. Contact messages table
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
);
