"""Offline tests for the deterministic core of the agent.

The model is stubbed, so these run with no API key and no network: the point of
keeping the LLM at the edge is that everything worth testing can be tested
without it.

Scope is deliberately narrow — these cover the routing guard, the rate limiter
and the stock arithmetic. They say nothing about how well the parser or the
fuzzy matcher work on real language; see the Limitations section of the README.

    pytest -q
"""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

# A key must exist for ChatOpenAI to construct, but it is never used: every
# test replaces `llm` with a stub before invoking the graph.
import os

os.environ.setdefault("OPENAI_API_KEY", "sk-not-used-in-tests")

import inventory_agent as ia  # noqa: E402


class FakeMessage:
    def __init__(self, content):
        self.content = content


class FakeLLM:
    """Stands in for ChatOpenAI. `reply` may be a string or a callable."""

    def __init__(self, reply):
        self.reply = reply
        self.calls = 0

    def invoke(self, messages):
        self.calls += 1
        content = self.reply(messages) if callable(self.reply) else self.reply
        return FakeMessage(content)


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    """Every test starts from the seed inventory and empty session state."""
    ia.reset_inventory()
    ia.rate_limiter.requests.clear()
    yield
    ia.reset_inventory()
    ia.rate_limiter.requests.clear()


def stub(monkeypatch, reply):
    fake = FakeLLM(reply)
    monkeypatch.setattr(ia, "llm", fake)
    return fake


def test_unparseable_reply_does_not_confirm_an_empty_order(monkeypatch):
    """The regression this guards: `all([])` is True, so an empty parse used to
    route into process_order and confirm an order with no items."""
    stub(monkeypatch, "I'm sorry, I don't understand.")

    response, rate_limited, _ = ia.process_customer_order("Garbage", "asdkjh qwe")

    assert not rate_limited
    assert "could not identify" in response
    assert "Order #" not in response


def test_json_object_instead_of_list_is_rejected(monkeypatch):
    """The model returning a bare object, not a list, must not slip through."""
    stub(monkeypatch, '{"product": "coca cola", "quantity": 1}')

    response, _, _ = ia.process_customer_order("Shape", "one coke")

    assert "could not identify" in response
    assert "Order #" not in response


def test_fenced_json_is_parsed(monkeypatch):
    """Models like to wrap JSON in a code fence; that is handled."""
    stub(monkeypatch, '```json\n[{"product": "coca cola", "quantity": 1}]\n```')

    response, _, _ = ia.process_customer_order("Fenced", "a coke")

    assert "Order #1" in response


def test_order_decrements_stock_exactly_once(monkeypatch):
    stub(monkeypatch, '[{"product": "coca cola", "quantity": 2}]')
    before = ia.inventory.check_product("Coca-Cola 500ml")["quantity"]

    response, _, _ = ia.process_customer_order("Buyer", "2 cokes")

    after = ia.inventory.check_product("Coca-Cola 500ml")["quantity"]
    assert "Order #1" in response
    assert after == before - 2


def test_unknown_product_suggests_instead_of_substituting(monkeypatch):
    """A product that is not in the catalogue must not be silently swapped for
    an unrelated one. At a 0.4 fuzzy threshold, "fanta" matched "Croissant"."""
    stub(monkeypatch, '[{"product": "fanta", "quantity": 1}]')

    response, _, _ = ia.process_customer_order("Unknown", "a fanta")

    assert "not found" in response.lower()
    assert "Croissant x1" not in response


def test_out_of_stock_item_is_not_sold(monkeypatch):
    stub(monkeypatch, '[{"product": "Sprite 500ml", "quantity": 3}]')

    response, _, _ = ia.process_customer_order("Thirsty", "3 sprites")

    assert "OUT OF STOCK" in response
    assert ia.inventory.check_product("Sprite 500ml")["quantity"] == 0


def test_partial_stock_fulfils_what_exists(monkeypatch):
    stub(monkeypatch, '[{"product": "Whole Milk 1L", "quantity": 100}]')
    before = ia.inventory.check_product("Whole Milk 1L")["quantity"]

    response, _, _ = ia.process_customer_order("Bulk", "100 milks")

    assert f"Only {before} available" in response
    assert ia.inventory.check_product("Whole Milk 1L")["quantity"] == 0


def test_rate_limited_request_never_reaches_the_model(monkeypatch):
    """The limiter runs before graph.invoke, so a blocked request costs nothing."""
    fake = stub(monkeypatch, '[{"product": "coca cola", "quantity": 1}]')

    for _ in range(5):
        ia.process_customer_order("Spammer", "one coke")
    calls_after_five = fake.calls

    response, rate_limited, remaining = ia.process_customer_order("Spammer", "one coke")

    assert rate_limited
    assert remaining == 0
    assert "Rate limit exceeded" in response
    assert fake.calls == calls_after_five


def test_rate_limit_is_per_customer(monkeypatch):
    stub(monkeypatch, '[{"product": "coca cola", "quantity": 1}]')

    for _ in range(5):
        ia.process_customer_order("Noisy", "one coke")

    _, rate_limited, _ = ia.process_customer_order("Quiet", "one coke")
    assert not rate_limited


def test_session_history_accumulates_per_customer(monkeypatch):
    stub(monkeypatch, '[{"product": "coca cola", "quantity": 1}]')

    ia.process_customer_order("Regular", "a coke")
    response, _, _ = ia.process_customer_order("Regular", "another coke")

    assert "Order #2" in response
    assert "Session Total: $5.00" in response
    assert "No orders yet" not in ia.get_customer_history("Regular")


def test_graph_has_the_four_expected_nodes():
    nodes = set(ia.graph.get_graph().nodes)
    assert {"parse_request", "check_inventory", "process_order",
            "suggest_alternatives"} <= nodes
