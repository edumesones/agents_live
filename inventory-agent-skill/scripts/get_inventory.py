#!/usr/bin/env python3
"""
Muestra el inventario actual.
Uso: python get_inventory.py [--format json|table]
"""

import argparse
import json
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
INVENTORY_FILE = REPO_ROOT / "inventory.xlsx"


def get_inventory(format: str = "table") -> str:
    """Obtiene el inventario actual."""
    if not INVENTORY_FILE.exists():
        return "Error: Archivo de inventario no encontrado"
    
    df = pd.read_excel(INVENTORY_FILE)
    
    if format == "json":
        return json.dumps(df.to_dict('records'), indent=2, ensure_ascii=False)
    else:
        return df.to_string(index=False)


def main():
    parser = argparse.ArgumentParser(description="Mostrar inventario")
    parser.add_argument("--format", choices=["json", "table"], default="table")
    args = parser.parse_args()
    
    print(get_inventory(args.format))


if __name__ == "__main__":
    main()
