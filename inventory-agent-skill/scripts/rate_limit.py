#!/usr/bin/env python3
"""
Verifica y registra rate limiting por cliente.
Uso: python rate_limit.py --customer "Alice" --action check|record
"""

import argparse
import json
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RATE_LIMIT_FILE = REPO_ROOT / "rate_limits.json"

MAX_REQUESTS = 5
WINDOW_SECONDS = 60


def load_limits() -> dict:
    """Carga datos de rate limiting."""
    if RATE_LIMIT_FILE.exists():
        with open(RATE_LIMIT_FILE, "r") as f:
            return json.load(f)
    return {}


def save_limits(limits: dict):
    """Guarda datos de rate limiting."""
    with open(RATE_LIMIT_FILE, "w") as f:
        json.dump(limits, f, indent=2)


def check_rate_limit(customer: str) -> dict:
    """Verifica si el cliente puede hacer una request."""
    limits = load_limits()
    now = time.time()
    
    if customer not in limits:
        limits[customer] = []
    
    # Limpiar timestamps antiguos
    limits[customer] = [t for t in limits[customer] if now - t < WINDOW_SECONDS]
    
    current_count = len(limits[customer])
    remaining = MAX_REQUESTS - current_count
    
    if current_count >= MAX_REQUESTS:
        oldest = min(limits[customer])
        wait_time = int(WINDOW_SECONDS - (now - oldest)) + 1
        return {
            "allowed": False,
            "remaining": 0,
            "wait_seconds": wait_time,
            "message": f"Rate limit excedido. Espera {wait_time} segundos."
        }
    
    return {
        "allowed": True,
        "remaining": remaining,
        "wait_seconds": 0
    }


def record_request(customer: str) -> dict:
    """Registra una request del cliente."""
    limits = load_limits()
    now = time.time()
    
    if customer not in limits:
        limits[customer] = []
    
    # Limpiar y añadir
    limits[customer] = [t for t in limits[customer] if now - t < WINDOW_SECONDS]
    limits[customer].append(now)
    
    save_limits(limits)
    
    remaining = MAX_REQUESTS - len(limits[customer])
    return {
        "recorded": True,
        "remaining": remaining
    }


def main():
    parser = argparse.ArgumentParser(description="Rate limiting")
    parser.add_argument("--customer", required=True, help="Nombre del cliente")
    parser.add_argument("--action", choices=["check", "record"], required=True)
    args = parser.parse_args()
    
    if args.action == "check":
        result = check_rate_limit(args.customer)
    else:
        result = record_request(args.customer)
    
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
