import psycopg2
from psycopg2.extras import RealDictCursor
from faker import Faker # type: ignore
import random

# Database connection details (ensure these match your Flask app's details)
DB_HOST = "localhost"
DB_NAME = "gulyam_db"
DB_USER = "postgres"
DB_PASSWORD = "admin"

def get_db_connection():
    """Establishes and returns a database connection."""
    try:
        conn = psycopg2.connect(
            host=DB_HOST,
            database=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD,
            cursor_factory=RealDictCursor
        )
        return conn
    except psycopg2.Error as e:
        print(f"Database connection error: {e}")
        return None

def generate_and_insert_products(num_products=1000):
    """
    Generates fake product data and inserts it into the Products table.
    """
    fake = Faker()
    conn = None # Initialize conn to None
    try:
        conn = get_db_connection()
        if not conn:
            print("Failed to connect to the database. Exiting.")
            return

        cur = conn.cursor()
        print(f"Starting product data generation and insertion for {num_products} products...")

        # Uncomment the following lines if you want to delete all existing products before inserting new ones
        # print("Clearing existing products from the database...")
        # cur.execute("DELETE FROM ecom_productss")
        # conn.commit()
        # print("Existing products cleared successfully.")

        # Define a list of more diverse product categories
        categories = [
            'Electronics', 'Apparel', 'Home & Kitchen', 'Books', 'Sports & Outdoors',
            'Beauty & Personal Care', 'Toys & Games', 'Automotive', 'Garden & Outdoor',
            'Health & Household', 'Pet Supplies', 'Handmade', 'Digital Goods',
            'Groceries', 'Office Products', 'Industrial & Scientific', 'Baby'
        ]

        # Define a list of generic locations
        locations = [
            'Warehouse A-Shelf 1', 'Warehouse B-Aisle 5', 'Main Storage-Zone C',
            'Distribution Center-Rack 12', 'Backstock Room-Bin 3', 'Returns Section-Area F'
        ]

        for i in range(num_products):
            product_name = fake.unique.bs().title() # More varied and creative product names
            description = fake.paragraph(nb_sentences=4, variable_nb_sentences=True)
            category = random.choice(categories)
            quantity = random.randint(5, 500) # Quantity between 5 and 500
            location = random.choice(locations)
            # Generate a random image URL using picsum.photos for diverse images
            image_url = f"https://picsum.photos/id/{random.randint(1, 1084)}/400/300"
            price = round(random.uniform(1.99, 1500.00), 2) # Wider price range

            cur.execute(
                """
                INSERT INTO ecom_productss (name, description, category, quantity, location, image_url, price)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (product_name, description, category, quantity, location, image_url, price)
            )

            if (i + 1) % 100 == 0:
                print(f"--- Inserted {i + 1} products so far ---")

        conn.commit()
        print(f"\nSuccessfully inserted {num_products} products into the database.")

    except psycopg2.Error as e:
        if conn: # Check if conn was successfully established before attempting rollback
            conn.rollback()
        print(f"Database error during insertion: {e}")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
    finally:
        if conn:
            cur.close() # Ensure cursor is closed
            conn.close()
            print("Database connection closed.")

if __name__ == "__main__":
    # You can change the number of products here if needed
    generate_and_insert_products(num_products=1000)