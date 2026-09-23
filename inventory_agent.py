"""
Inventory Management Agent System using LangGraph
Handles concurrent customer requests with stock management
"""

import json
import os
import threading
import time
from datetime import datetime
from collections import defaultdict
from pathlib import Path
import pandas as pd
from typing import TypedDict, List, Dict, Any

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langgraph.graph import StateGraph, END, START
from langgraph.checkpoint.memory import MemorySaver
from dotenv import load_dotenv

from create_inventory import create_inventory

# Anchor every path to this file, not to the current working directory,
# so the app behaves the same however it is launched.
BASE_DIR = Path(__file__).resolve().parent
INVENTORY_FILE = BASE_DIR / "inventory.xlsx"

load_dotenv(BASE_DIR / ".env")

OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# Thread-safe inventory manager
class InventoryManager:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._data_lock = threading.Lock()
        self.reload_inventory()
        self._initialized = True

    def reload_inventory(self):
        """Reload inventory from the xlsx file, seeding it if it is missing.

        The spreadsheet is generated data, not source, so it is not in the
        repository. Seeding it here means a fresh clone starts instead of
        failing on a missing file.
        """
        with self._data_lock:
            if not INVENTORY_FILE.exists():
                create_inventory(INVENTORY_FILE)
            self.df = pd.read_excel(INVENTORY_FILE)

    def get_inventory(self) -> pd.DataFrame:
        """Get current inventory state"""
        with self._data_lock:
            return self.df.copy()

    def _normalize(self, text: str) -> str:
        """Normalize text for matching: lowercase, remove special chars"""
        import re
        return re.sub(r'[^a-z0-9\s]', '', text.lower()).strip()

    def check_product(self, product_name: str) -> Dict[str, Any]:
        """Check if product exists and has stock (permissive matching)"""
        from difflib import SequenceMatcher

        with self._data_lock:
            search_normalized = self._normalize(product_name)

            # Try exact substring match first
            matches = self.df[self.df['product_name'].str.lower().str.contains(product_name.lower(), regex=False)]

            # If no match, try normalized matching
            if matches.empty:
                for idx, row in self.df.iterrows():
                    product_normalized = self._normalize(row['product_name'])
                    # Check if normalized search is in normalized product name
                    if search_normalized in product_normalized or product_normalized in search_normalized:
                        matches = self.df.iloc[[idx]]
                        break

            # If still no match, try fuzzy matching
            if matches.empty:
                best_score = 0
                best_idx = None
                for idx, row in self.df.iterrows():
                    product_normalized = self._normalize(row['product_name'])
                    score = SequenceMatcher(None, search_normalized, product_normalized).ratio()
                    # Boost if words match
                    for word in search_normalized.split():
                        if len(word) > 2 and word in product_normalized:
                            score += 0.3
                    if score > best_score:
                        best_score = score
                        best_idx = idx

                # Accept if score is good enough (>0.5)
                if best_score > 0.5 and best_idx is not None:
                    matches = self.df.iloc[[best_idx]]

            if matches.empty:
                return {"found": False, "product": None, "quantity": 0, "price": 0, "category": None}

            product = matches.iloc[0]
            return {
                "found": True,
                "product": product['product_name'],
                "quantity": int(product['quantity']),
                "price": float(product['price']),
                "category": product['category']
            }

    def get_alternatives(self, category: str, exclude_product: str = None) -> List[Dict]:
        """Get alternative products in same category with stock"""
        with self._data_lock:
            alternatives = self.df[
                (self.df['category'] == category) &
                (self.df['quantity'] > 0)
            ]
            if exclude_product:
                alternatives = alternatives[alternatives['product_name'] != exclude_product]
            return alternatives.to_dict('records')

    def find_similar_products(self, search_term: str, top_n: int = 3) -> List[Dict]:
        """Find similar products by name using fuzzy matching"""
        from difflib import SequenceMatcher

        with self._data_lock:
            search_lower = search_term.lower()
            similarities = []

            for _, row in self.df.iterrows():
                product_name = row['product_name'].lower()
                # Calculate similarity score
                score = SequenceMatcher(None, search_lower, product_name).ratio()
                # Boost score if search term is contained in product name
                if search_lower in product_name:
                    score += 0.3
                # Boost if any word matches
                for word in search_lower.split():
                    if word in product_name:
                        score += 0.2

                similarities.append({
                    'product_name': row['product_name'],
                    'category': row['category'],
                    'price': float(row['price']),
                    'quantity': int(row['quantity']),
                    'score': min(score, 1.0)
                })

            # Sort by score and return top matches with stock
            similarities.sort(key=lambda x: x['score'], reverse=True)
            return [s for s in similarities if s['quantity'] > 0][:top_n]

    def update_stock(self, product_name: str, quantity_sold: int) -> bool:
        """Update stock after sale (thread-safe)"""
        with self._data_lock:
            idx = self.df[self.df['product_name'] == product_name].index
            if len(idx) == 0:
                return False
            current_qty = self.df.loc[idx[0], 'quantity']
            new_qty = max(0, current_qty - quantity_sold)
            self.df.loc[idx[0], 'quantity'] = new_qty
            # Save to file
            self.df.to_excel(INVENTORY_FILE, index=False)
            return True


# Customer Session Manager for order history
class CustomerSessionManager:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._data_lock = threading.Lock()
        self.sessions: Dict[str, Dict] = {}
        self._initialized = True

    def _get_or_create_session_unlocked(self, customer_id: str) -> Dict:
        """Internal: Get or create session (caller must hold lock)"""
        if customer_id not in self.sessions:
            self.sessions[customer_id] = {
                "order_count": 0,
                "orders": [],
                "grand_total": 0.0
            }
        return self.sessions[customer_id]

    def get_or_create_session(self, customer_id: str) -> Dict:
        """Get existing session or create new one"""
        with self._data_lock:
            return self._get_or_create_session_unlocked(customer_id)

    def add_order(self, customer_id: str, items: List[Dict], total: float) -> int:
        """Add order to customer history, return order number"""
        with self._data_lock:
            session = self._get_or_create_session_unlocked(customer_id)
            session["order_count"] += 1
            order_num = session["order_count"]
            session["orders"].append({
                "order_num": order_num,
                "items": items,
                "total": total,
                "timestamp": datetime.now().strftime("%H:%M:%S")
            })
            session["grand_total"] += total
            return order_num

    def get_history(self, customer_id: str) -> Dict:
        """Get customer order history"""
        with self._data_lock:
            return self.sessions.get(customer_id, {
                "order_count": 0,
                "orders": [],
                "grand_total": 0.0
            })

    def clear_session(self, customer_id: str):
        """Clear a specific customer session"""
        with self._data_lock:
            if customer_id in self.sessions:
                del self.sessions[customer_id]

    def clear_all_sessions(self):
        """Clear all customer sessions"""
        with self._data_lock:
            self.sessions.clear()


# Rate Limiter (5 queries per minute per customer)
class RateLimiter:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._data_lock = threading.Lock()
        self.requests: Dict[str, List[float]] = defaultdict(list)
        self.max_requests = 5
        self.window_seconds = 60
        self._initialized = True

    def check_and_record(self, customer_id: str) -> tuple[bool, int]:
        """Check if request is allowed, record it if so. Returns (allowed, seconds_to_wait)"""
        with self._data_lock:
            now = time.time()

            # Clean old timestamps
            self.requests[customer_id] = [
                t for t in self.requests[customer_id]
                if now - t < self.window_seconds
            ]

            if len(self.requests[customer_id]) >= self.max_requests:
                # Calculate wait time
                oldest = min(self.requests[customer_id])
                wait_time = int(self.window_seconds - (now - oldest)) + 1
                return False, wait_time

            self.requests[customer_id].append(now)
            return True, 0

    def get_remaining(self, customer_id: str) -> int:
        """Get remaining requests for customer"""
        with self._data_lock:
            now = time.time()
            self.requests[customer_id] = [
                t for t in self.requests[customer_id]
                if now - t < self.window_seconds
            ]
            return self.max_requests - len(self.requests[customer_id])


# Graph State Definition
class OrderState(TypedDict):
    customer_id: str
    messages: List[Any]
    request: str
    parsed_items: List[Dict]
    stock_results: List[Dict]
    response: str
    order_complete: bool


# Initialize LLM, Inventory, Sessions, and Rate Limiter
llm = ChatOpenAI(model=OPENAI_MODEL, temperature=0)
inventory = InventoryManager()
sessions = CustomerSessionManager()
rate_limiter = RateLimiter()


# Node Functions
def parse_request(state: OrderState) -> OrderState:
    """Agent 1: Parse customer request to extract products and quantities"""

    system_prompt = """You are a product parser. Extract products and quantities from customer requests.
    Return a JSON list with format: [{"product": "product name", "quantity": number}]
    If quantity is not specified, assume 1.
    Only return the JSON, nothing else."""

    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=f"Customer request: {state['request']}")
    ]

    response = llm.invoke(messages)

    # The model is asked for JSON, but it is never trusted to return it.
    # Anything that does not survive parsing and shape-checking becomes an
    # empty item list, which the router turns into a clarification request.
    try:
        content = response.content.strip()
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
        parsed = json.loads(content)
    except (json.JSONDecodeError, IndexError, AttributeError, TypeError):
        parsed = []

    if not isinstance(parsed, list):
        parsed = []
    parsed = [item for item in parsed if isinstance(item, dict) and item.get("product")]

    return {
        **state,
        "parsed_items": parsed,
        "messages": state["messages"] + [AIMessage(content=f"Parsed items: {parsed}")]
    }


def check_inventory(state: OrderState) -> OrderState:
    """Check stock for each requested product"""

    results = []
    for item in state["parsed_items"]:
        product_name = item.get("product", "")
        requested_qty = item.get("quantity", 1)

        stock_info = inventory.check_product(product_name)

        result = {
            "requested_product": product_name,
            "requested_quantity": requested_qty,
            **stock_info
        }

        # Check if we have enough stock
        if stock_info["found"]:
            if stock_info["quantity"] >= requested_qty:
                result["status"] = "available"
                result["can_fulfill"] = requested_qty
            elif stock_info["quantity"] > 0:
                result["status"] = "partial"
                result["can_fulfill"] = stock_info["quantity"]
                result["alternatives"] = inventory.get_alternatives(
                    stock_info["category"],
                    stock_info["product"]
                )
            else:
                result["status"] = "out_of_stock"
                result["can_fulfill"] = 0
                result["alternatives"] = inventory.get_alternatives(stock_info["category"])
        else:
            result["status"] = "not_found"
            result["can_fulfill"] = 0
            # Find similar products when not found
            result["similar"] = inventory.find_similar_products(product_name)

        results.append(result)

    return {
        **state,
        "stock_results": results,
        "messages": state["messages"] + [AIMessage(content=f"Stock check: {results}")]
    }


def should_process_order(state: OrderState) -> str:
    """Route based on stock availability.

    An empty stock_results means nothing could be parsed out of the request.
    `all([])` is True, so without this guard a failed parse would fall through
    to process_order and confirm an empty order.
    """
    if not state["stock_results"]:
        return "suggest_alternatives"

    all_available = all(
        r.get("status") == "available"
        for r in state["stock_results"]
    )
    return "process_order" if all_available else "suggest_alternatives"


def process_order(state: OrderState) -> OrderState:
    """Process order: calculate total and update stock"""

    total = 0
    order_details = []

    for result in state["stock_results"]:
        if result["status"] == "available":
            qty = result["can_fulfill"]
            price = result["price"]
            subtotal = qty * price
            total += subtotal

            # Update inventory
            inventory.update_stock(result["product"], qty)

            order_details.append({
                "product": result["product"],
                "quantity": qty,
                "unit_price": price,
                "subtotal": subtotal
            })

    # Record order in session
    customer_id = state["customer_id"]
    order_num = sessions.add_order(customer_id, order_details, total)
    history = sessions.get_history(customer_id)

    # Build response with history
    response = f"✅ Order #{order_num} confirmed for {customer_id}!\n\n"
    response += "🛒 Current Order:\n"
    for item in order_details:
        response += f"  • {item['product']} x{item['quantity']} @ ${item['unit_price']:.2f} = ${item['subtotal']:.2f}\n"
    response += f"\n💰 Order Total: ${total:.2f}\n"

    # Add history if more than one order
    if history["order_count"] > 1:
        response += "\n" + "─" * 30 + "\n"
        response += "📜 Order History:\n"
        for order in history["orders"]:
            marker = " (current)" if order["order_num"] == order_num else ""
            response += f"  Order #{order['order_num']} [{order['timestamp']}]: ${order['total']:.2f}{marker}\n"
            for item in order["items"]:
                response += f"    - {item['product']} x{item['quantity']}\n"
        response += f"\n🏆 Session Total: ${history['grand_total']:.2f}"

    return {
        **state,
        "response": response,
        "order_complete": True
    }


def suggest_alternatives(state: OrderState) -> OrderState:
    """Suggest alternative products when stock is unavailable"""

    customer_id = state["customer_id"]

    if not state["stock_results"]:
        return {
            **state,
            "response": (
                f"❓ Sorry {customer_id}, I could not identify any product in "
                "that request.\n\nTry naming the products and quantities, "
                'e.g. "2 Coca-Cola and 1 Greek Yogurt".'
            ),
            "order_complete": False,
        }

    order_details = []
    total = 0
    status_lines = []

    for result in state["stock_results"]:
        product = result.get("product") or result["requested_product"]

        if result["status"] == "available":
            qty = result["can_fulfill"]
            subtotal = qty * result["price"]
            total += subtotal
            status_lines.append(f"✅ {product} x{qty} - ${subtotal:.2f}")
            inventory.update_stock(result["product"], qty)
            order_details.append({
                "product": result["product"],
                "quantity": qty,
                "unit_price": result["price"],
                "subtotal": subtotal
            })

        elif result["status"] == "partial":
            available = result["can_fulfill"]
            subtotal = available * result["price"]
            total += subtotal
            status_lines.append(f"⚠️ {product}: Only {available} available (requested {result['requested_quantity']})")
            status_lines.append(f"   Partial order: {available} x ${result['price']:.2f} = ${subtotal:.2f}")
            inventory.update_stock(result["product"], available)
            order_details.append({
                "product": result["product"],
                "quantity": available,
                "unit_price": result["price"],
                "subtotal": subtotal
            })

            if result.get("alternatives"):
                status_lines.append("   📌 Similar products available:")
                for alt in result["alternatives"][:3]:
                    status_lines.append(f"      - {alt['product_name']} (${alt['price']:.2f}, {alt['quantity']} in stock)")

        elif result["status"] == "out_of_stock":
            status_lines.append(f"❌ {product}: OUT OF STOCK")
            if result.get("alternatives"):
                status_lines.append("   📌 Similar products available:")
                for alt in result["alternatives"][:3]:
                    status_lines.append(f"      - {alt['product_name']} (${alt['price']:.2f}, {alt['quantity']} in stock)")
        else:
            status_lines.append(f"❓ {result['requested_product']}: Product not found")
            if result.get("similar"):
                status_lines.append("   🔍 Did you mean:")
                for sim in result["similar"]:
                    status_lines.append(f"      - {sim['product_name']} (${sim['price']:.2f}, {sim['quantity']} in stock)")

    # Record order in session (even partial orders)
    order_num = sessions.add_order(customer_id, order_details, total) if total > 0 else 0
    history = sessions.get_history(customer_id)

    # Build response
    if order_num > 0:
        response = f"📋 Order #{order_num} Status for {customer_id}:\n\n"
    else:
        response = f"📋 Order Status for {customer_id}:\n\n"

    response += "\n".join(status_lines)

    if total > 0:
        response += f"\n\n💰 Order Total: ${total:.2f}"

    # Add history if more than one order
    if history["order_count"] > 1:
        response += "\n\n" + "─" * 30 + "\n"
        response += "📜 Order History:\n"
        for order in history["orders"]:
            marker = " (current)" if order["order_num"] == order_num else ""
            response += f"  Order #{order['order_num']} [{order['timestamp']}]: ${order['total']:.2f}{marker}\n"
            for item in order["items"]:
                response += f"    - {item['product']} x{item['quantity']}\n"
        response += f"\n🏆 Session Total: ${history['grand_total']:.2f}"

    return {
        **state,
        "response": response,
        "order_complete": True
    }


# Build the Graph
def create_inventory_graph():
    """Create and compile the LangGraph"""

    workflow = StateGraph(OrderState)

    # Add nodes
    workflow.add_node("parse_request", parse_request)
    workflow.add_node("check_inventory", check_inventory)
    workflow.add_node("process_order", process_order)
    workflow.add_node("suggest_alternatives", suggest_alternatives)

    # Add edges
    workflow.add_edge(START, "parse_request")
    workflow.add_edge("parse_request", "check_inventory")

    # Conditional routing
    workflow.add_conditional_edges(
        "check_inventory",
        should_process_order,
        {
            "process_order": "process_order",
            "suggest_alternatives": "suggest_alternatives"
        }
    )

    workflow.add_edge("process_order", END)
    workflow.add_edge("suggest_alternatives", END)

    # Compile with memory for concurrent sessions
    memory = MemorySaver()
    return workflow.compile(checkpointer=memory)


# Create graph instance
graph = create_inventory_graph()


def process_customer_order(customer_id: str, request: str) -> tuple[str, bool, int]:
    """Process a single customer order

    Returns: (response, rate_limited, remaining_requests)
    """
    # Check rate limit
    allowed, wait_time = rate_limiter.check_and_record(customer_id)
    remaining = rate_limiter.get_remaining(customer_id)

    if not allowed:
        return (
            f"⛔ Rate limit exceeded for {customer_id}!\n\n"
            f"You have made 5 requests in the last minute.\n"
            f"Please wait {wait_time} seconds before trying again.",
            True,
            0
        )

    initial_state = {
        "customer_id": customer_id,
        "messages": [],
        "request": request,
        "parsed_items": [],
        "stock_results": [],
        "response": "",
        "order_complete": False
    }

    config = {"configurable": {"thread_id": customer_id}}

    result = graph.invoke(initial_state, config)

    # Add rate limit info to response
    response = result["response"]
    response += f"\n\n📊 Requests remaining: {remaining}/5 per minute"

    return response, False, remaining


def get_current_inventory() -> str:
    """Get formatted current inventory"""
    df = inventory.get_inventory()
    return df.to_string(index=False)


def reset_inventory():
    """Reset inventory and clear all sessions"""
    create_inventory(INVENTORY_FILE)
    inventory.reload_inventory()
    sessions.clear_all_sessions()
    return "Inventory and customer sessions reset"


def get_customer_history(customer_id: str) -> str:
    """Get formatted customer order history"""
    history = sessions.get_history(customer_id)
    if history["order_count"] == 0:
        return f"No orders yet for {customer_id}"

    result = f"📜 Order History for {customer_id}\n"
    result += "=" * 30 + "\n"
    for order in history["orders"]:
        result += f"\nOrder #{order['order_num']} [{order['timestamp']}]: ${order['total']:.2f}\n"
        for item in order["items"]:
            result += f"  - {item['product']} x{item['quantity']} @ ${item['unit_price']:.2f}\n"
    result += "\n" + "=" * 30
    result += f"\n🏆 Total Spent: ${history['grand_total']:.2f}"
    return result


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding='utf-8')

    # Test the system
    print("Testing Inventory Agent System\n")
    print("=" * 50)

    # Test 1: First order for Alice
    result, _, _ = process_customer_order("Alice", "I want 2 Coca-Cola and 1 Greek Yogurt")
    print(result)
    print("\n" + "=" * 50)

    # Test 2: Second order for Alice (should show history)
    result, _, _ = process_customer_order("Alice", "Give me 1 more Coca-Cola")
    print(result)
    print("\n" + "=" * 50)

    # Test 3: Out of stock
    result, _, _ = process_customer_order("Bob", "I need 3 Sprite and some Pringles")
    print(result)
