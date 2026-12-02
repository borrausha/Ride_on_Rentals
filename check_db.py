from database import get_connection
conn = get_connection()
cursor = conn.cursor(dictionary=True)

cursor.execute('SELECT COUNT(*) as cnt FROM users')
print('Users:', cursor.fetchone()['cnt'])

cursor.execute('SELECT COUNT(*) as cnt FROM vehicles')
print('Vehicles:', cursor.fetchone()['cnt'])

cursor.execute('SELECT COUNT(*) as cnt FROM bookings')
print('Bookings:', cursor.fetchone()['cnt'])

cursor.execute('SELECT full_name, role, email FROM users ORDER BY id')
for u in cursor.fetchall():
    print('  User:', u['full_name'], '(', u['role'], ') -', u['email'])

cursor.execute('SELECT name, vehicle_type, price_per_day, hub_city FROM vehicles ORDER BY id')
for v in cursor.fetchall():
    print('  Vehicle:', v['name'], '(', v['vehicle_type'], ') Rs.', v['price_per_day'], '-', v['hub_city'])

cursor.close()
conn.close()
print('DB check complete.')
