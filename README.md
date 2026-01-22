# Inventory Agent System

A multi-customer concurrent order processing system built with **LangChain**, **LangGraph**, and **Gradio**.

![LangGraph Flow](graph.png)

## Features

### Core Functionality
- **Natural Language Order Processing**: Customers can place orders using natural language (e.g., "I want 2 Coca-Colas and a yogurt")
- **LLM-Powered Parsing**: Uses GPT-4o-mini to extract products and quantities from customer requests
- **Real-time Inventory Management**: Thread-safe stock updates with concurrent customer support

### Intelligent Product Matching
- **Permissive Search**: Handles typos and variations
  - "coca cola" matches "Coca-Cola 500ml"
  - "lays" matches "Lay's Classic Chips"
  - "milk" matches "Whole Milk 1L"
- **Fuzzy Matching**: Uses SequenceMatcher for similarity scoring
- **Smart Suggestions**: When product not found, suggests similar items

### Order Management
- **Stock Availability Check**:
  - Available: Process order normally
  - Partial Stock: Fulfill what's available, suggest alternatives
  - Out of Stock: Suggest similar products from same category
  - Not Found: Suggest similar products using fuzzy matching

### Cumulative Receipts
- Tracks order history per customer session
- Shows order number: "Order #1", "Order #2", etc.
- Displays full order history with timestamps
- Calculates session total across all orders

### Rate Limiting
- Maximum 5 requests per minute per customer
- Shows remaining requests after each order
- Displays wait time when limit exceeded

### Concurrent Customers
- Thread-safe inventory management using locks
- Singleton pattern for shared state
- Multiple customers can order simultaneously

## Architecture

```
START
  │
  ▼
┌─────────────────┐
│  parse_request  │  ← LLM extracts products & quantities
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ check_inventory │  ← Fuzzy matching + stock check
└────────┬────────┘
         │
    ┌────┴────┐
    ▼         ▼
┌───────┐ ┌──────────────────┐
│process│ │suggest_alternatives│
│ order │ │                    │
└───┬───┘ └─────────┬──────────┘
    │               │
    ▼               ▼
   END             END
```

## Tech Stack

- **LangChain**: LLM orchestration
- **LangGraph**: Agent workflow graph
- **OpenAI GPT-4o-mini**: Natural language parsing
- **Gradio**: Web UI
- **Pandas**: Inventory data management
- **Threading**: Concurrent access control

## Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/agents_live.git
cd agents_live

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# or
.venv\Scripts\activate  # Windows

# Install dependencies
pip install langchain langchain-openai langgraph gradio pandas openpyxl python-dotenv

# Set up environment
echo "OPENAI_API_KEY=sk-your-key-here" > .env
```

## Usage

### 1. Generate Inventory
```bash
python create_inventory.py
```

### 2. Run the Application
```bash
python app.py
```

### 3. Access the UI
- Local: http://127.0.0.1:7860
- Public: Share link displayed in terminal (72h valid)

## Example Orders

| Request | Result |
|---------|--------|
| "I want 2 Coca-Cola and 1 Greek Yogurt" | Order processed, stock updated |
| "Give me 5 Sprite and some Pringles" | Out of stock, suggests alternatives |
| "I need 100 Whole Milk" | Partial fulfillment + suggestions |
| "Get me a Fanta" | Not found, suggests similar beverages |

## Project Structure

```
agents_live/
├── app.py                 # Gradio UI
├── inventory_agent.py     # LangGraph agent system
├── create_inventory.py    # Inventory generator
├── generate_graph.py      # Graph visualization
├── graph.png              # LangGraph flow diagram
├── inventory.xlsx         # Product inventory (generated)
├── .env                   # API keys (not in repo)
├── .gitignore
├── PYTHON_ENV.md          # Environment setup notes
└── README.md
```

## Key Components

### InventoryManager
- Singleton pattern with thread-safe access
- Permissive product matching (exact → normalized → fuzzy)
- Real-time stock updates with Excel persistence

### CustomerSessionManager
- Tracks order history per customer
- Cumulative receipt generation
- Session total calculation

### RateLimiter
- Sliding window rate limiting
- 5 requests per minute per customer
- Thread-safe implementation

## License

MIT

## Contributing

1. Fork the repository
2. Create a feature branch
3. Submit a pull request
