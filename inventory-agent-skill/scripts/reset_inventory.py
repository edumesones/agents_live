#!/usr/bin/env python3
"""
Reinicia el inventario a valores por defecto y limpia las sesiones.
Uso: python reset_inventory.py

El catalogo semilla vive en create_inventory.py, en la raiz del repo. Este
script lo importa en lugar de mantener su propia copia: dos listas de
productos que se pueden desincronizar son un bug esperando a ocurrir.
"""

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SESSIONS_FILE = REPO_ROOT / "sessions.json"
RATE_LIMIT_FILE = REPO_ROOT / "rate_limits.json"

sys.path.insert(0, str(REPO_ROOT))

try:
    from create_inventory import PRODUCTS, create_inventory
except ImportError:
    print(json.dumps({
        "success": False,
        "error": f"No se encontro create_inventory.py en {REPO_ROOT}. "
                 "Este skill se ejecuta desde dentro del repo agents_live."
    }, indent=2, ensure_ascii=False))
    sys.exit(1)


def reset() -> dict:
    """Reinicia inventario, sesiones y contadores de rate limit."""
    inventory_file = create_inventory(REPO_ROOT / "inventory.xlsx")

    for state_file in (SESSIONS_FILE, RATE_LIMIT_FILE):
        if state_file.exists():
            state_file.unlink()

    return {
        "success": True,
        "message": "Inventario y sesiones reiniciados",
        "inventory_file": str(inventory_file),
        "products_count": len(PRODUCTS),
    }


def main():
    print(json.dumps(reset(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
