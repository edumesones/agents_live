#!/usr/bin/env python3
"""
Procesa un pedido: actualiza stock y registra en sesión del cliente.
Uso: python process_order.py --customer "Alice" --items '[{"product": "Coca-Cola 500ml", "quantity": 2, "price": 2.5}]'
"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

# Configuración - archivos en el directorio padre del skill (agents_live/)
REPO_ROOT = Path(__file__).resolve().parents[2]
INVENTORY_FILE = REPO_ROOT / "inventory.xlsx"
SESSIONS_FILE = REPO_ROOT / "sessions.json"


def load_sessions() -> dict:
    """Carga sesiones de clientes."""
    if SESSIONS_FILE.exists():
        with open(SESSIONS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_sessions(sessions: dict):
    """Guarda sesiones de clientes."""
    with open(SESSIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(sessions, f, indent=2, ensure_ascii=False)


def update_stock(items: list[dict]) -> bool:
    """Actualiza stock en el inventario."""
    if not INVENTORY_FILE.exists():
        return False
    
    df = pd.read_excel(INVENTORY_FILE)
    
    for item in items:
        product_name = item["product"]
        quantity = item["quantity"]
        
        idx = df[df['product_name'] == product_name].index
        if len(idx) > 0:
            current = df.loc[idx[0], 'quantity']
            df.loc[idx[0], 'quantity'] = max(0, current - quantity)
    
    df.to_excel(INVENTORY_FILE, index=False)
    return True


def process_order(customer: str, items: list[dict]) -> dict:
    """Procesa un pedido completo."""
    # Cargar sesiones
    sessions = load_sessions()
    
    # Crear sesión si no existe
    if customer not in sessions:
        sessions[customer] = {
            "order_count": 0,
            "orders": [],
            "grand_total": 0.0
        }
    
    session = sessions[customer]
    
    # Calcular total del pedido
    order_items = []
    total = 0.0
    
    for item in items:
        subtotal = item["quantity"] * item["price"]
        total += subtotal
        order_items.append({
            "product": item["product"],
            "quantity": item["quantity"],
            "unit_price": item["price"],
            "subtotal": round(subtotal, 2)
        })
    
    # Actualizar stock
    update_stock(items)
    
    # Registrar pedido
    session["order_count"] += 1
    order_num = session["order_count"]
    
    order = {
        "order_num": order_num,
        "items": order_items,
        "total": round(total, 2),
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    
    session["orders"].append(order)
    session["grand_total"] = round(session["grand_total"] + total, 2)
    
    # Guardar sesiones
    save_sessions(sessions)
    
    return {
        "success": True,
        "order_num": order_num,
        "customer": customer,
        "items": order_items,
        "order_total": round(total, 2),
        "session_total": session["grand_total"],
        "order_count": session["order_count"],
        "timestamp": order["timestamp"]
    }


def main():
    parser = argparse.ArgumentParser(description="Procesar pedido")
    parser.add_argument("--customer", required=True, help="Nombre del cliente")
    parser.add_argument("--items", required=True, help="JSON con items a procesar")
    args = parser.parse_args()
    
    try:
        items = json.loads(args.items)
    except json.JSONDecodeError as e:
        print(json.dumps({"error": f"JSON inválido: {e}"}))
        sys.exit(1)
    
    result = process_order(args.customer, items)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
