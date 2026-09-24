# Inventory Order Agent

A small, complete agent system for a problem that is easy to describe and easy to
get wrong: **let a customer order in plain language, and let that order mutate
real stock without the language model ever being the thing that mutates it.**

A customer types *"I want 2 Coca-Colas and a yogurt"*. Somewhere between that
sentence and a receipt there is a price lookup, a stock check, a partial
fulfilment decision and a write to a shared store that other customers are
reading at the same time. The interesting engineering is not the parsing — it is
drawing the line between the part that is allowed to be probabilistic and the
part that has to be exact.

Built with **LangGraph**, **LangChain** and **Gradio**.

![LangGraph flow](graph.png)

*(The diagram is rendered from the compiled graph by `generate_graph.py`, so it
cannot drift away from the code.)*

---


## Architecture

```mermaid
flowchart TD
    U["'I want 2 Coca-Colas and a yogurt'"] --> RL{"rate limit<br/>5 req/min"}
    RL --> P["parse<br/>one LLM call → typed list"]
    P --> C{"check stock<br/>fuzzy match ≥ 0.5"}
    C -->|available| F["fulfil<br/>price maths · partial orders"]
    C -->|missing| A["suggest alternatives"]
    F --> X[("Excel inventory<br/>lock-guarded write")]
    subgraph D ["deterministic Python — no model"]
        C
        F
        A
        X
    end
```

One model call, at the door. Everything after it is deterministic.

## Design decisions

These are the choices worth defending, and why they were made.

### 1. The model sits at the edge, never in the core

The LLM does exactly one thing: turn free text into a typed list of
`{product, quantity}`. That is it. Everything downstream — product matching,
price lookup, stock arithmetic, the decision to fulfil or refuse, the write to
disk — is ordinary Python.

The model cannot set a price, invent a product, decide a discount, or write to
the inventory. The blast radius of a hallucination is one badly parsed item, and
the next stage catches it: an unknown product name simply fails to match.

This also means the entire business core is testable and reviewable without an
API key.

### 2. An explicit graph rather than a free-form tool loop

The agent is a `StateGraph` with four nodes and a single conditional edge:

```
START → parse_request → check_inventory ─┬→ process_order        → END
                                         └→ suggest_alternatives → END
```

An agent that loops over tools until it decides it is finished has an unbounded
number of reachable states and an unbounded cost per request. This one has
neither: every order costs **exactly one model call**, every path terminates, and
the reachable states fit in a picture. For an operation that spends money and
decrements stock, "you can draw it on a whiteboard" is worth more than
flexibility.

The trade-off is real and deliberate: this graph cannot handle a request it was
not designed for (see *Limitations*).

### 3. State is split by how long it has to live

Three kinds of state, three mechanisms, on purpose:

| State | Lives in | Why |
|---|---|---|
| Per-request working state | `OrderState` (a `TypedDict`) flowing through the graph | Explicit, typed, no hidden globals between nodes |
| Conversation thread | LangGraph `MemorySaver`, keyed by `thread_id = customer_id` | Each customer is an isolated thread; concurrent customers cannot read each other's checkpoints |
| Business state (stock, order history) | Lock-guarded singletons, persisted to `inventory.xlsx` / session objects | One writer at a time; survives across requests |

All filesystem paths are anchored to the module's own directory, not the current
working directory, so the app behaves identically however it is launched.

### 4. What happens when something fails

Concrete answers, because "the agent handles errors" is not one:

- **The model returns something that is not JSON.** Parsing is wrapped, the
  result is shape-checked (`list` of `dict`s with a `product` key), and anything
  else collapses to an empty item list.
- **Nothing could be parsed.** This was the sharp edge. The router asked
  `all(r.status == "available" for r in results)` — and `all([])` is `True`, so an
  unparseable request would have sailed straight into `process_order` and
  confirmed an empty order. There is now an explicit guard: no parsed items means
  the customer is asked to rephrase, and no order number is issued.
- **The product does not exist.** Three-stage matching (exact substring →
  normalised → `SequenceMatcher` fuzzy). If all three fail, the customer gets the
  closest in-stock products as *suggestions* instead of an error. The fuzzy stage
  has a floor on it, because a matcher that is too permissive is worse than one
  that gives up: at a `0.4` cutoff, `"fanta"` scored `0.429` against
  `"Croissant"` and the customer would have been sold a croissant. Below the
  threshold the answer is "not found, did you mean…", never a substitution.
- **Not enough stock.** The order is partially fulfilled at the available
  quantity and alternatives from the same category are suggested — rather than
  failing the whole basket over one item.
- **Two customers order the last unit.** Read-modify-write on the inventory is
  inside a `threading.Lock`, so the second customer sees the decremented figure.
  Stock is clamped at zero and never goes negative.

### 5. Guardrails on what the agent is allowed to do

- **No model-authored writes.** Stock is only ever decremented by
  `update_stock()`, with a quantity computed from the inventory itself, never
  from model output.
- **Rate limiting before the graph runs** — 5 requests per minute per customer,
  sliding window. It is checked *before* `graph.invoke()`, so a customer hitting
  the limit costs zero API credits.
- **The public share link is opt-in.** Gradio's `share=True` opens a public
  tunnel to a process that spends API credits and mutates state, so it now
  requires `GRADIO_SHARE=1` instead of being the default.
- **The key never leaves the environment.** `.env` is git-ignored;
  `.env.example` documents what is needed.

### 6. Two runtimes over the same domain logic

The same problem is implemented twice, which is the point:

- **`inventory_agent.py` + `app.py`** — the LangGraph application, orchestrated
  in code.
- **`inventory-agent-skill/`** — an Agent Skill: a `SKILL.md` describing the
  workflow, plus deterministic CLI scripts that a host model calls. Here the
  orchestration is done by the host model and the business logic stays in Python.

The seed catalogue lives in `create_inventory.py` and both variants import it, so
there is no second copy of the product list to drift. They had already drifted
once — the two implementations carried different fuzzy thresholds and different
product lists, which is exactly the failure mode duplicated logic invites. The
data is now shared; the matching code still is not, and that is the honest cost
of maintaining two runtimes.

---

## Running it

**Requirements:** Python 3.10+ (the skill scripts use PEP 604 `X | None`
annotations) and an OpenAI API key.

```bash
git clone https://github.com/edumesones/agents_live.git
cd agents_live

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env             # then put your key in it
```

Run the UI:

```bash
python app.py                    # http://127.0.0.1:7860
```

The inventory spreadsheet is generated on first run. To regenerate or reset it by
hand:

```bash
python create_inventory.py
```

To redraw the graph image after changing the graph (needs network — it renders
through Mermaid):

```bash
python generate_graph.py
```

### Tests

The model is stubbed, so the suite runs with no API key and no network — which
is the practical payoff of keeping the LLM at the edge:

```bash
pip install pytest
pytest -q                        # 11 tests
```

They cover the routing guard, the rate limiter, stock arithmetic and the
partial/out-of-stock branches. They do **not** measure parsing or matching
quality; see *Limitations*.

### The skill variant

The scripts are deterministic and need no API key, which makes them the easiest
way to see the business logic on its own:

```bash
python inventory-agent-skill/scripts/check_inventory.py \
  --products '[{"producto": "coca cola", "cantidad": 2}]'

python inventory-agent-skill/scripts/get_inventory.py
python inventory-agent-skill/scripts/reset_inventory.py
```

### Things to try in the UI

| Request | What it exercises |
|---|---|
| "I want 2 Coca-Cola and 1 Greek Yogurt" | Happy path, stock decremented |
| "Give me 1 more Coca-Cola" (same customer) | Cumulative session receipt |
| "Give me 5 Sprite and some Pringles" | Out of stock → category alternatives |
| "I need 100 Whole Milk" | Partial fulfilment |
| "Get me a Fanta" | Unknown product → fuzzy suggestions |
| Six orders in a minute | Rate limiter |

Sprite, Pringles, Butter and Fish Sticks start at zero stock deliberately, so the
out-of-stock branches are reachable without draining anything first.

---

## Limitations

The honest list. Everything here is a real gap, not a roadmap.

- **Thin test coverage.** There are 11 offline tests over the deterministic core
  and the failure routing. There are no tests for the Gradio layer, no
  concurrency tests (the locking is argued for, not proven under load), and none
  for the skill scripts.
- **No evaluation.** The parser and the fuzzy matcher have never been measured
  against a labelled set. The fuzzy threshold (`0.5`) was picked by hand against
  a dozen probe queries, not derived from data — that probe is what surfaced
  `"fanta" → "Croissant"` at the old `0.4` cutoff, and a different catalogue
  would need a different number. Matching quality is asserted by example, not by
  a metric.
- **No performance figures.** None are quoted anywhere in this README, because
  none have been measured.
- **No human-in-the-loop.** Orders execute immediately; there is no approval step
  before stock is decremented. A real deployment of this shape would want a
  confirmation node before `process_order`.
- **Excel is not a database.** `inventory.xlsx` is rewritten in full on every
  update and is only safe within a single process. Two processes against the same
  file will lose writes. It is a demo store, chosen for legibility.
- **In-memory state.** Session history and rate-limit counters live in process
  memory and vanish on restart, and would not be shared across multiple workers.
  (The skill variant persists both to JSON, which has the same multi-process
  caveat.)
- **No authentication.** The customer identity is a free-text field; anyone can
  type anyone's name, and the rate limit is trivially bypassed by changing it.
- **Single-turn.** There is no clarification loop — an ambiguous request is
  answered with a request to rephrase, not a follow-up question, and the graph
  keeps no pending basket between turns.
- **No CI.** Nothing runs automatically on push.
- **The skill's documentation is in Spanish**, while the rest of the repository is
  in English.

---

## Project structure

```
agents_live/
├── app.py                      # Gradio UI, 3 concurrent customer tabs
├── inventory_agent.py          # LangGraph agent, inventory/session/rate-limit managers
├── create_inventory.py         # Seed catalogue (single source of truth)
├── generate_graph.py           # Renders graph.png from the compiled graph
├── graph.png
├── requirements.txt
├── .env.example
├── tests/
│   └── test_agent_offline.py   # Runs with the model stubbed — no API key needed
└── inventory-agent-skill/      # Agent Skill variant of the same domain logic
    ├── SKILL.md
    └── scripts/
```

Generated at runtime and git-ignored: `inventory.xlsx`, `sessions.json`,
`rate_limits.json`.

## License

MIT — see [LICENSE](LICENSE).
