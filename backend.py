from flask import Flask, request, jsonify, send_file, session, redirect, url_for, flash
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime, timedelta
from flask_bcrypt import Bcrypt
from flask_cors import CORS
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from functools import wraps
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from io import BytesIO
# from sqlalchemy import Column, String, Text, DECIMAL, Integer # Not directly used in the Flask app logic for table definitions, can be removed if not used elsewhere
import os # Import os for file path handling
import random # Import random for product image selection (if using dummy image URLs)

app = Flask(__name__, static_folder='static') # Ensure static_folder is defined for serving images
bcrypt = Bcrypt(app)
CORS(app) # Enable CORS for all routes

# --- Flask Configuration ---
app.config['SECRET_KEY'] = '671fd1ddec323a4bdf54e7bbc3a4392aad26d7666ef7626e' # IMPORTANT: Replace with a strong, random secret key in a production environment

# --- Flask-Login Setup ---
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login' # The endpoint name for the login route

# Database connection function
def get_db_connection():
    try:
        conn = psycopg2.connect(
            host="localhost",
            database="gulyam_db",
            user="postgres", # Replace with your DB user
            password="admin", # Replace with your DB password
            cursor_factory=RealDictCursor
        )
        return conn
    except psycopg2.Error as e:
        print(f"Database connection error: {e}")
        return None

# User model for Flask-Login
class User(UserMixin):
    def __init__(self, id, username, email, is_admin_status):
        self.id = id
        self.username = username
        self.email = email
        self.is_admin_status = is_admin_status

    def get_id(self):
        return str(self.id)

    @property
    def is_admin(self):
        return self.is_admin_status

# User loader for Flask-Login
@login_manager.user_loader
def load_user(user_id):
    conn = get_db_connection()
    if conn is None:
        return None
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    try:
        # Changed 'ecom_users' table name here
        # Corrected WHERE clause to use 'user_id' and removed [0] from fetchone()
        cursor.execute("SELECT user_id AS id, username, email, is_admin FROM ecom_users WHERE user_id = %s", (user_id,))
        user_data = cursor.fetchone() # Removed [0] as RealDictCursor returns dict directly
        if user_data:
            return User(id=user_data['id'], username=user_data['username'], email=user_data['email'], is_admin_status=user_data['is_admin'])
    except Exception as e:
        print(f"Error loading user: {e}")
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()
    return None

# Decorator to check if the user is an admin
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login'))
        if not current_user.is_admin:
            flash('You do not have administrative privileges to access this page.', 'danger')
            return redirect(url_for('dashboard')) # Or redirect to a forbidden page
        return f(*args, **kwargs)
    return decorated_function

# --- Authentication Routes ---
@app.route('/register', methods=['POST'])
def register():
    username = request.json.get('username')
    email = request.json.get('email')
    password = request.json.get('password')
    is_admin = request.json.get('is_admin', False) # Default to False if not provided

    if not all([username, email, password]):
        return jsonify({'error': 'Missing username, email, or password'}), 400

    hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')

    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500
    cursor = conn.cursor()
    try:
        # Changed 'ecom_users' table name here
        # Corrected RETURNING 'id' to 'user_id'
        # Changed 'password' column to 'password_hash' for INSERT
        cursor.execute(
            'INSERT INTO ecom_users (username, email, password_hash, is_admin) VALUES (%s, %s, %s, %s) RETURNING user_id',
            (username, email, hashed_password, is_admin)
        )
        user_id = cursor.fetchone()[0]
        conn.commit()
        return jsonify({'message': 'User registered successfully', 'user_id': user_id}), 201
    except psycopg2.IntegrityError:
        conn.rollback()
        return jsonify({'error': 'Email already registered'}), 409
    except Exception as e:
        conn.rollback()
        print(f"Error during registration: {e}")
        return jsonify({'error': 'Internal server error during registration'}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.json.get('email')
        password = request.json.get('password')

        conn = get_db_connection()
        if conn is None:
            return jsonify({'error': 'Database connection failed'}), 500
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        try:
            # Changed 'ecom_users' table name here
            # Corrected SELECT 'id' to 'user_id AS id' and removed [0] from fetchone()
            # Changed 'password' column to 'password_hash AS password' for SELECT
            cursor.execute("SELECT user_id AS id, username, email, password_hash AS password, is_admin FROM ecom_users WHERE email = %s", (email,))
            user_data = cursor.fetchone() # Removed [0] as RealDictCursor returns dict directly
            if user_data and bcrypt.check_password_hash(user_data['password'], password):
                user = User(id=user_data['id'], username=user_data['username'], email=user_data['email'], is_admin_status=user_data['is_admin'])
                login_user(user)
                return jsonify({'message': 'Login successful', 'is_admin': user.is_admin}), 200
            else:
                return jsonify({'error': 'Invalid email or password'}), 401
        except Exception as e:
            print(f"Error during login: {e}")
            return jsonify({'error': 'Internal server error during login'}), 500
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()
    return jsonify({'message': 'Please use POST request for login'}), 405 # For GET requests to /login

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return jsonify({'message': 'Logged out successfully'}), 200

@app.route('/check_auth', methods=['GET'])
def check_auth():
    if current_user.is_authenticated:
        return jsonify({'is_authenticated': True, 'username': current_user.username, 'is_admin': current_user.is_admin}), 200
    return jsonify({'is_authenticated': False}), 401

# --- Product Management Routes ---
@app.route('/products', methods=['GET'])
@login_required
def get_products():
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    try:
        # Changed 'ecom_productss' table name here
        cursor.execute('SELECT * FROM ecom_productss')
        products = cursor.fetchall()
        # Convert Decimal to float for JSON serialization if necessary
        for product in products:
            # This check for datetime is likely a copy-paste error, should be for Decimal
            # if 'price' in product and isinstance(product['price'], datetime):
            #     product['price'] = float(product['price'])
            if 'price' in product:
                product['price'] = float(product['price'])
        return jsonify(products), 200
    except Exception as e:
        print(f"Error fetching products: {e}")
        return jsonify({'error': 'Internal server error fetching products', 'details': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route('/products', methods=['POST'])
@admin_required
def add_product():
    name = request.json.get('name')
    description = request.json.get('description')
    price = request.json.get('price')
    stock = request.json.get('stock')
    image_url = request.json.get('image_url')

    if not image_url:
        dummy_images = [
            "https://via.placeholder.com/200x200/FF5733/FFFFFF?text=Product1",
            "https://via.placeholder.com/200x200/33FF57/FFFFFF?text=Product2",
            "https://via.placeholder.com/200x200/3357FF/FFFFFF?text=Product3",
            "https://via.placeholder.com/200x200/FF33DA/FFFFFF?text=Product4",
        ]
        image_url = random.choice(dummy_images)

    if not all([name, price, stock is not None]):
        return jsonify({'error': 'Missing product data (name, price, stock)'}), 400

    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500
    cursor = conn.cursor()
    try:
        # Changed 'ecom_productss' table name here
        cursor.execute(
            'INSERT INTO ecom_productss (name, description, price, stock, image_url) VALUES (%s, %s, %s, %s, %s) RETURNING id',
            (name, description, price, stock, image_url)
        )
        product_id = cursor.fetchone()[0]
        conn.commit()
        return jsonify({'message': 'Product added successfully', 'product_id': product_id}), 201
    except Exception as e:
        conn.rollback()
        print(f"Error adding product: {e}")
        return jsonify({'error': 'Internal server error adding product', 'details': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route('/products/<int:product_id>', methods=['PUT'])
@admin_required
def update_product(product_id):
    name = request.json.get('name')
    description = request.json.get('description')
    price = request.json.get('price')
    stock = request.json.get('stock')
    image_url = request.json.get('image_url')

    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500
    cursor = conn.cursor()
    try:
        # Changed 'ecom_productss' table name here
        cursor.execute(
            'UPDATE ecom_productss SET name = %s, description = %s, price = %s, stock = %s, image_url = %s WHERE id = %s',
            (name, description, price, stock, image_url, product_id)
        )
        conn.commit()
        if cursor.rowcount == 0:
            return jsonify({'error': 'Product not found'}), 404
        return jsonify({'message': 'Product updated successfully'}), 200
    except Exception as e:
        conn.rollback()
        print(f"Error updating product: {e}")
        return jsonify({'error': 'Internal server error updating product', 'details': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route('/products/<int:product_id>', methods=['DELETE'])
@admin_required
def delete_product(product_id):
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500
    cursor = conn.cursor()
    try:
        # Changed 'ecom_productss' table name here
        cursor.execute('DELETE FROM ecom_productss WHERE id = %s', (product_id,))
        conn.commit()
        if cursor.rowcount == 0:
            return jsonify({'error': 'Product not found'}), 404
        return jsonify({'message': 'Product deleted successfully'}), 200
    except Exception as e:
        conn.rollback()
        print(f"Error deleting product: {e}")
        return jsonify({'error': 'Internal server error deleting product', 'details': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

# --- Order Management Routes ---
@app.route('/orders', methods=['POST'])
@login_required
def create_order():
    user_id = current_user.id
    order_items_data = request.json.get('order_items') # List of {product_id, quantity}

    if not order_items_data:
        return jsonify({'error': 'No order items provided'}), 400

    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500
    cursor = conn.cursor()
    try:
        total_amount = 0
        product_prices = {}

        # Fetch product prices and calculate total amount
        for item in order_items_data:
            product_id = item['product_id']
            quantity = item['quantity']
            # Changed 'ecom_productss' table name here
            cursor.execute("SELECT price FROM ecom_productss WHERE id = %s", (product_id,))
            product = cursor.fetchone()
            if not product:
                conn.rollback()
                return jsonify({'error': f'Product with ID {product_id} not found'}), 404
            price = product[0] # Assuming price is the first column in the result
            product_prices[product_id] = price
            total_amount += price * quantity

        # Create the order header
        # Changed 'ecom_orders' table name here
        cursor.execute(
            'INSERT INTO ecom_orders (user_id, total_amount, order_status) VALUES (%s, %s, %s) RETURNING id',
            (user_id, total_amount, 'Pending') # Default status
        )
        order_id = cursor.fetchone()[0]

        # Insert order items
        for item in order_items_data:
            product_id = item['product_id']
            quantity = item['quantity']
            price_at_order = product_prices[product_id]
            # Changed 'ecom_orderitems' table name here
            cursor.execute(
                'INSERT INTO ecom_orderitems (order_id, product_id, quantity, price_at_order) VALUES (%s, %s, %s, %s)',
                (order_id, product_id, quantity, price_at_order)
            )

        conn.commit()
        return jsonify({'message': 'Order created successfully', 'order_id': order_id}), 201
    except Exception as e:
        conn.rollback()
        print(f"Error creating order: {e}")
        return jsonify({'error': 'Internal server error creating order', 'details': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route('/orders', methods=['GET'])
@login_required
def get_user_orders():
    user_id = current_user.id
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    try:
        # Changed 'ecom_orders' and 'ecom_orderitems' and 'ecom_productss' table names here
        cursor.execute("""
            SELECT
                o.id AS order_id,
                o.order_date,
                o.total_amount,
                o.order_status,
                oi.quantity AS item_quantity,
                oi.price_at_order,
                p.name AS product_name
            FROM ecom_orders o
            JOIN ecom_orderitems oi ON o.id = oi.order_id
            JOIN ecom_productss p ON oi.product_id = p.id
            WHERE o.user_id = %s
            ORDER BY o.order_date DESC;
        """, (user_id,))
        orders = cursor.fetchall()
        return jsonify(orders), 200
    except Exception as e:
        print(f"Error fetching user orders: {e}")
        return jsonify({'error': 'Internal server error fetching orders', 'details': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route('/orders/all', methods=['GET'])
@admin_required
def get_all_orders():
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    try:
        # Changed 'ecom_orders', 'ecom_orderitems', 'ecom_productss', and 'ecom_users' table names here
        cursor.execute("""
            SELECT
                o.id AS order_id,
                o.order_date,
                o.total_amount,
                o.order_status,
                u.username,
                u.email,
                oi.quantity AS item_quantity,
                oi.price_at_order,
                p.name AS product_name
            FROM ecom_orders o
            JOIN ecom_users u ON o.user_id = u.user_id -- Changed u.id to u.user_id
            JOIN ecom_orderitems oi ON o.id = oi.order_id
            JOIN ecom_productss p ON oi.product_id = p.id
            ORDER BY o.order_date DESC;
        """)
        orders = cursor.fetchall()
        return jsonify(orders), 200
    except Exception as e:
        print(f"Error fetching all orders: {e}")
        return jsonify({'error': 'Internal server error fetching all orders', 'details': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route('/orders/<int:order_id>/status', methods=['PUT'])
@admin_required
def update_order_status(order_id):
    new_status = request.json.get('status')
    if not new_status:
        return jsonify({'error': 'New status not provided'}), 400

    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500
    cursor = conn.cursor()
    try:
        # Changed 'ecom_orders' table name here
        cursor.execute(
            'UPDATE INTO ecom_orders SET order_status = %s WHERE id = %s',
            (new_status, order_id)
        )
        conn.commit()
        if cursor.rowcount == 0:
            return jsonify({'error': 'Order not found'}), 404
        return jsonify({'message': 'Order status updated successfully'}), 200
    except Exception as e:
        conn.rollback()
        print(f"Error updating order status: {e}")
        return jsonify({'error': 'Internal server error updating order status', 'details': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

# --- Shipment Management Routes ---
@app.route('/shipments', methods=['POST'])
@admin_required
def create_shipment():
    order_id = request.json.get('order_id')
    tracking_number = request.json.get('tracking_number')
    carrier = request.json.get('carrier')
    estimated_delivery = request.json.get('estimated_delivery') # Expected in YYYY-MM-DD format

    if not all([order_id, tracking_number, carrier, estimated_delivery]):
        return jsonify({'error': 'Missing shipment data'}), 400

    try:
        estimated_delivery_dt = datetime.strptime(estimated_delivery, '%Y-%m-%d')
    except ValueError:
        return jsonify({'error': 'Invalid estimated_delivery format. Use YYYY-MM-DD'}), 400

    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500
    cursor = conn.cursor()
    try:
        # Changed 'ecom_shipments' table name here
        cursor.execute(
            'INSERT INTO ecom_shipments (order_id, tracking_number, carrier, estimated_delivery) VALUES (%s, %s, %s, %s) RETURNING id',
            (order_id, tracking_number, carrier, estimated_delivery_dt)
        )
        shipment_id = cursor.fetchone()[0]
        conn.commit()
        # Optionally update order status to 'Shipped'
        # Changed 'ecom_orders' table name here
        cursor.execute(
            'UPDATE ecom_orders SET order_status = %s WHERE id = %s',
            ('Shipped', order_id)
        )
        conn.commit()
        return jsonify({'message': 'Shipment created successfully', 'shipment_id': shipment_id}), 201
    except Exception as e:
        conn.rollback()
        print(f"Error creating shipment: {e}")
        return jsonify({'error': 'Internal server error creating shipment', 'details': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route('/shipments', methods=['GET'])
@admin_required
def get_all_shipments():
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    try:
        # Changed 'ecom_shipments' table name here
        cursor.execute("""
            SELECT
                s.id AS shipment_id,
                s.order_id,
                s.tracking_number,
                s.carrier,
                s.shipment_date,
                s.estimated_delivery,
                o.order_status,
                u.username AS customer_username
            FROM ecom_shipments s
            JOIN ecom_orders o ON s.order_id = o.id
            JOIN ecom_users u ON o.user_id = u.user_id -- Changed u.id to u.user_id
            ORDER BY s.shipment_date DESC;
        """)
        shipments = cursor.fetchall()
        return jsonify(shipments), 200
    except Exception as e:
        print(f"Error fetching all shipments: {e}")
        return jsonify({'error': 'Internal server error fetching shipments', 'details': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route('/shipments/<int:shipment_id>', methods=['GET'])
@login_required
def get_shipment_details(shipment_id):
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    try:
        # Changed 'ecom_shipments', 'ecom_orders', 'ecom_orderitems', 'ecom_productss' table names here
        cursor.execute("""
            SELECT
                s.id AS shipment_id,
                s.order_id,
                s.tracking_number,
                s.carrier,
                s.shipment_date,
                s.estimated_delivery,
                o.order_status,
                oi.product_id,
                oi.quantity AS item_quantity,
                p.name AS product_name,
                p.description AS product_description,
                p.image_url AS product_image_url
            FROM ecom_shipments s
            JOIN ecom_orders o ON s.order_id = o.id
            JOIN ecom_orderitems oi ON o.id = oi.order_id
            JOIN ecom_productss p ON oi.product_id = p.id
            WHERE s.id = %s
        """, (shipment_id,))
        shipment_details = cursor.fetchall()

        if not shipment_details:
            return jsonify({'error': 'Shipment not found'}), 404

        # Group items by shipment for a cleaner response if multiple items in one shipment
        grouped_shipment = {
            "shipment_id": shipment_details[0]['shipment_id'],
            "order_id": shipment_details[0]['order_id'],
            "tracking_number": shipment_details[0]['tracking_number'],
            "carrier": shipment_details[0]['carrier'],
            "shipment_date": shipment_details[0]['shipment_date'],
            "estimated_delivery": shipment_details[0]['estimated_delivery'],
            "order_status": shipment_details[0]['order_status'],
            "products": []
        }
        for item in shipment_details:
            grouped_shipment['products'].append({
                "product_id": item['product_id'],
                "product_name": item['product_name'],
                "product_description": item['product_description'],
                "product_image_url": item['product_image_url'],
                "item_quantity": item['item_quantity']
            })

        return jsonify(grouped_shipment), 200
    except Exception as e:
        print(f"Error fetching shipment details: {e}")
        return jsonify({'error': 'Internal server error fetching shipment details', 'details': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

# --- Customer Report Generation ---
@app.route('/reports/customer_orders', methods=['GET'])
@admin_required
def generate_customer_order_report():
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    try:
        # Changed 'ecom_orders', 'ecom_users', 'ecom_orderitems', 'ecom_productss' table names here
        cursor.execute("""
            SELECT
                u.username,
                u.email,
                o.id AS order_id,
                o.order_date,
                o.total_amount,
                o.order_status,
                oi.quantity AS item_quantity,
                oi.price_at_order,
                p.name AS product_name
            FROM ecom_users u
            JOIN ecom_orders o ON u.user_id = o.user_id -- Changed u.id to u.user_id
            JOIN ecom_orderitems oi ON o.id = oi.order_id
            JOIN ecom_productss p ON oi.product_id = p.id
            ORDER BY u.username, o.order_date DESC;
        """)
        report_data = cursor.fetchall()

        if not report_data:
            return jsonify({'message': 'No customer order data available for report.'}), 404

        buffer = BytesIO()
        p = canvas.Canvas(buffer, pagesize=letter)
        width, height = letter
        y_position = height - 50
        
        p.setFont("Helvetica-Bold", 14)
        p.drawString(50, y_position, "Customer Order History Report")
        y_position -= 30

        last_user_email = None
        header_printed_for_user = {} # To track if order header printed for specific user (using email as key)

        for row in report_data:
            if y_position < 70: # Check if new page is needed
                p.showPage()
                y_position = height - 50
                p.setFont("Helvetica-Bold", 14)
                p.drawString(50, y_position, "Customer Order History Report (Continued)")
                y_position -= 30
                # Reset header_printed_for_user for the new page if it was for a specific user.
                # However, since the report groups by user, this logic should be fine
                # as a new user header will always be printed on a new page if needed.
                header_printed_for_user = {}

            current_user_email = row['email']

            if current_user_email != last_user_email:
                last_user_email = current_user_email
                # Reset header_printed_for_user for the new user, ensuring that order header not printed for this user yet
                
                p.setFont("Helvetica-Bold", 12)
                y_position -= 20 # Extra space for new user
                p.drawString(50, y_position, f"Customer: {row['username']} ({row['email']})")
                y_position -= 15
                p.setFont("Helvetica-Bold", 10)
                p.drawString(70, y_position, "Order ID | Date       | Total   | Status   | Product              | Qty | Price Paid")
                y_position -= 15
                p.setFont("Helvetica", 9) # Back to line item font
                header_printed_for_user[current_user_email] = True


            p.drawString(70, y_position,
                         f"{row['order_id']:<8} | "
                         f"{row['order_date'].strftime('%Y-%m-%d %H:%M'):<15} | "
                         f"${row['total_amount']:.2f:<8} | "
                         f"{row['order_status']:<9} | "
                         f"{row['product_name'][:20]:<20} | " # Truncate long product names
                         f"{row['item_quantity']:<3} | "
                         f"${row['price_at_order']:.2f}")
            y_position -= 15

        p.save()
        buffer.seek(0)
        return send_file(buffer, as_attachment=True, download_name='customer_order_history.pdf', mimetype='application/pdf')

    except Exception as e:
        print(f"Error generating customer order history report: {e}")
        return jsonify({'error': 'Internal server error during report generation', 'details': str(e)}), 500


# --- Run the Flask Application ---
if __name__ == '__main__':
    # Make sure you have your database 'gulyam_db' created and tables like
    # 'ecom_users', 'ecom_productss', 'ecom_orders', 'ecom_orderitems', 'ecom_shipments'
    app.run(debug=True)