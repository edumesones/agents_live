"""
Gradio UI for Inventory Agent System
Supports concurrent customers with real-time inventory updates
"""

import os
import uuid
from pathlib import Path

import gradio as gr

from inventory_agent import (
    process_customer_order,
    get_current_inventory,
    reset_inventory,
    get_customer_history,
    rate_limiter
)

BASE_DIR = Path(__file__).resolve().parent

def handle_order(customer_name: str, request: str) -> tuple:
    """Process customer order and return response with updated inventory"""
    if not customer_name.strip():
        customer_name = f"Customer_{uuid.uuid4().hex[:6]}"

    if not request.strip():
        return "Please enter your order request.", get_current_inventory()

    response, rate_limited, remaining = process_customer_order(customer_name, request)
    current_inv = get_current_inventory()

    return response, current_inv

def reset_inv():
    """Reset inventory and sessions"""
    result = reset_inventory()
    return result, get_current_inventory()

# Create the Gradio interface
with gr.Blocks(title="Inventory Agent System") as demo:
    gr.Markdown("""
    # 🏪 Inventory Agent System
    ### Multi-Customer Concurrent Order Processing with LangGraph

    This demo shows an agentic system that:
    - **Parses** customer requests using LLM
    - **Checks** inventory stock levels
    - **Processes** orders or **suggests alternatives** when out of stock
    - **Tracks order history** per customer with cumulative receipts
    - **Rate limits** to 5 requests per minute per customer
    - Handles **concurrent customers** with thread-safe inventory management
    """)

    with gr.Row():
        # Left column - Customer interactions
        with gr.Column(scale=2):
            gr.Markdown("## 🛒 Place Your Order")

            with gr.Tabs():
                # Customer 1 Tab
                with gr.TabItem("Customer 1"):
                    name1 = gr.Textbox(label="Customer Name", value="Alice", max_lines=1)
                    order1 = gr.Textbox(
                        label="Order Request",
                        placeholder="e.g., I want 2 Coca-Cola and 3 croissants",
                        lines=2
                    )
                    submit1 = gr.Button("Submit Order", variant="primary")
                    response1 = gr.Textbox(label="Order Response", lines=15, interactive=False)

                # Customer 2 Tab
                with gr.TabItem("Customer 2"):
                    name2 = gr.Textbox(label="Customer Name", value="Bob", max_lines=1)
                    order2 = gr.Textbox(
                        label="Order Request",
                        placeholder="e.g., Give me some Sprite and Pringles",
                        lines=2
                    )
                    submit2 = gr.Button("Submit Order", variant="primary")
                    response2 = gr.Textbox(label="Order Response", lines=15, interactive=False)

                # Customer 3 Tab
                with gr.TabItem("Customer 3"):
                    name3 = gr.Textbox(label="Customer Name", value="Carlos", max_lines=1)
                    order3 = gr.Textbox(
                        label="Order Request",
                        placeholder="e.g., I need milk, cheese and bread",
                        lines=2
                    )
                    submit3 = gr.Button("Submit Order", variant="primary")
                    response3 = gr.Textbox(label="Order Response", lines=15, interactive=False)

        # Right column - Inventory view
        with gr.Column(scale=1):
            gr.Markdown("## 📦 Current Inventory")
            inventory_display = gr.Textbox(
                label="Stock Levels",
                value=get_current_inventory(),
                lines=22,
                interactive=False
            )
            reset_btn = gr.Button("🔄 Reset Inventory & Sessions", variant="secondary")
            reset_status = gr.Textbox(label="Status", lines=1, interactive=False)

    # Graph visualization section
    gr.Markdown("---")
    gr.Markdown("## 🔀 LangGraph Agent Flow")
    gr.Image(value=str(BASE_DIR / "graph.png"), label="Agent Graph", show_label=False)

    # Example orders
    gr.Markdown("---")
    gr.Markdown("""
    ### 💡 Example Orders to Try:
    1. **First order**: "I want 2 Coca-Cola and 1 Greek Yogurt" (in stock)
    2. **Second order (same customer)**: "Give me 1 more Coca-Cola" → Shows cumulative receipt!
    3. **Out of stock**: "Give me 5 Sprite and some Pringles" → Suggests alternatives
    4. **Mixed**: "Get me bread, butter and cheese" → Partial fulfillment

    ⚠️ **Rate Limit**: 5 requests per minute per customer
    """)

    # Wire up the buttons
    submit1.click(
        fn=handle_order,
        inputs=[name1, order1],
        outputs=[response1, inventory_display]
    )

    submit2.click(
        fn=handle_order,
        inputs=[name2, order2],
        outputs=[response2, inventory_display]
    )

    submit3.click(
        fn=handle_order,
        inputs=[name3, order3],
        outputs=[response3, inventory_display]
    )

    reset_btn.click(
        fn=reset_inv,
        inputs=[],
        outputs=[reset_status, inventory_display]
    )

if __name__ == "__main__":
    # Local-only by default. A Gradio share link is a public tunnel to a
    # process that spends API credits and mutates the inventory file, so it
    # has to be asked for explicitly: GRADIO_SHARE=1 python app.py
    share = os.getenv("GRADIO_SHARE", "").lower() in ("1", "true", "yes")

    print("Starting Inventory Agent System...")
    if share:
        print("Creating public share link (GRADIO_SHARE is set)...")
    demo.launch(share=share)
