import pandas as pd

products = [
    # Beverages
    {"product_name": "Coca-Cola 500ml", "category": "Beverages", "price": 2.50, "quantity": 50},
    {"product_name": "Pepsi 500ml", "category": "Beverages", "price": 2.30, "quantity": 45},
    {"product_name": "Sprite 500ml", "category": "Beverages", "price": 2.20, "quantity": 0},
    {"product_name": "Orange Juice 1L", "category": "Beverages", "price": 3.50, "quantity": 30},

    # Snacks
    {"product_name": "Lay's Classic Chips", "category": "Snacks", "price": 3.00, "quantity": 40},
    {"product_name": "Doritos Nacho", "category": "Snacks", "price": 3.50, "quantity": 35},
    {"product_name": "Pringles Original", "category": "Snacks", "price": 4.00, "quantity": 0},
    {"product_name": "Cheetos Crunchy", "category": "Snacks", "price": 2.80, "quantity": 25},

    # Dairy
    {"product_name": "Whole Milk 1L", "category": "Dairy", "price": 1.80, "quantity": 60},
    {"product_name": "Greek Yogurt", "category": "Dairy", "price": 2.50, "quantity": 40},
    {"product_name": "Cheddar Cheese 200g", "category": "Dairy", "price": 4.50, "quantity": 20},
    {"product_name": "Butter 250g", "category": "Dairy", "price": 3.20, "quantity": 0},

    # Bakery
    {"product_name": "White Bread", "category": "Bakery", "price": 2.00, "quantity": 30},
    {"product_name": "Croissant", "category": "Bakery", "price": 1.50, "quantity": 25},
    {"product_name": "Chocolate Muffin", "category": "Bakery", "price": 2.20, "quantity": 15},
    {"product_name": "Bagel Plain", "category": "Bakery", "price": 1.80, "quantity": 20},

    # Frozen
    {"product_name": "Vanilla Ice Cream 1L", "category": "Frozen", "price": 5.00, "quantity": 20},
    {"product_name": "Frozen Pizza", "category": "Frozen", "price": 6.50, "quantity": 15},
    {"product_name": "Fish Sticks 500g", "category": "Frozen", "price": 4.80, "quantity": 0},
    {"product_name": "Frozen Vegetables Mix", "category": "Frozen", "price": 3.00, "quantity": 25},
]

df = pd.DataFrame(products)
df.to_excel("inventory.xlsx", index=False)
print("Created inventory.xlsx with 20 products")
print(df.to_string())
