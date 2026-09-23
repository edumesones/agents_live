"""Seed catalogue for the demo store.

This module is the single source of truth for the starting inventory: the
Gradio app, the agent's reset action and the skill's reset script all call
`create_inventory()` instead of keeping their own copy of the product list.

Some products start at quantity 0 on purpose. They are what makes the
out-of-stock and partial-fulfilment branches of the graph reachable in a demo
without having to drain the stock by hand first.
"""

from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
INVENTORY_FILE = BASE_DIR / "inventory.xlsx"

PRODUCTS = [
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


def create_inventory(path: Path = INVENTORY_FILE) -> Path:
    """Write the seed catalogue to `path`, overwriting whatever is there."""
    pd.DataFrame(PRODUCTS).to_excel(path, index=False)
    return path


if __name__ == "__main__":
    written = create_inventory()
    print(f"Created {written} with {len(PRODUCTS)} products")
    print(pd.DataFrame(PRODUCTS).to_string())
