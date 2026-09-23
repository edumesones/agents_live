#!/usr/bin/env python3
"""
Verifica stock de productos con matching permisivo.
Uso: python check_inventory.py --products '[{"producto": "coca cola", "cantidad": 2}]'
"""

import argparse
import json
import os
import sys
from pathlib import Path
from difflib import SequenceMatcher
import re

import pandas as pd

# Configuración - inventory.xlsx está en el directorio padre del skill
REPO_ROOT = Path(__file__).resolve().parents[2]
INVENTORY_FILE = REPO_ROOT / "inventory.xlsx"


def normalize(text: str) -> str:
    """Normaliza texto para matching: lowercase, sin caracteres especiales."""
    return re.sub(r'[^a-z0-9\s]', '', text.lower()).strip()


def find_product(search_term: str, df: pd.DataFrame) -> dict | None:
    """Busca producto con matching permisivo."""
    search_normalized = normalize(search_term)
    
    # 1. Coincidencia exacta (substring)
    for _, row in df.iterrows():
        if search_term.lower() in row['product_name'].lower():
            return row.to_dict()
    
    # 2. Coincidencia normalizada
    for _, row in df.iterrows():
        product_normalized = normalize(row['product_name'])
        if search_normalized in product_normalized or product_normalized in search_normalized:
            return row.to_dict()
    
    # 3. Fuzzy matching
    best_score = 0
    best_product = None
    
    for _, row in df.iterrows():
        product_normalized = normalize(row['product_name'])
        score = SequenceMatcher(None, search_normalized, product_normalized).ratio()
        
        # Boost si alguna palabra coincide
        for word in search_normalized.split():
            if len(word) > 2 and word in product_normalized:
                score += 0.3
        
        if score > best_score:
            best_score = score
            best_product = row.to_dict()
    
    # Mismo umbral que inventory_agent.py. A 0.4 el matcher devolvia falsos
    # positivos con productos que no existen en el catalogo: "fanta" -> "Croissant"
    # (0.429) y "water" -> "White Bread" (0.500). Es preferible devolver
    # "no_encontrado" con sugerencias que servir un producto equivocado.
    if best_score > 0.5 and best_product:
        return best_product
    
    return None


def get_alternatives(category: str, df: pd.DataFrame, exclude: str = None) -> list[dict]:
    """Obtiene alternativas con stock en la misma categoría."""
    alternatives = df[(df['category'] == category) & (df['quantity'] > 0)]
    if exclude:
        alternatives = alternatives[alternatives['product_name'] != exclude]
    
    return [
        {
            "product_name": row['product_name'],
            "price": float(row['price']),
            "quantity": int(row['quantity'])
        }
        for _, row in alternatives.head(3).iterrows()
    ]


def find_similar(search_term: str, df: pd.DataFrame) -> list[dict]:
    """Encuentra productos similares cuando no hay coincidencia."""
    search_normalized = normalize(search_term)
    similarities = []
    
    for _, row in df.iterrows():
        product_normalized = normalize(row['product_name'])
        score = SequenceMatcher(None, search_normalized, product_normalized).ratio()
        
        if search_normalized in product_normalized:
            score += 0.3
        
        similarities.append({
            "product_name": row['product_name'],
            "price": float(row['price']),
            "quantity": int(row['quantity']),
            "score": min(score, 1.0)
        })
    
    similarities.sort(key=lambda x: x['score'], reverse=True)
    return [s for s in similarities if s['quantity'] > 0][:3]


def check_inventory(products: list[dict]) -> list[dict]:
    """Verifica stock para lista de productos."""
    if not INVENTORY_FILE.exists():
        return [{"error": f"Archivo de inventario no encontrado: {INVENTORY_FILE}"}]
    
    df = pd.read_excel(INVENTORY_FILE)
    results = []
    
    for item in products:
        producto = item.get("producto", "")
        cantidad = item.get("cantidad", 1)
        
        found = find_product(producto, df)
        
        if found:
            stock = int(found['quantity'])
            
            if stock >= cantidad:
                status = "disponible"
                alternativas = []
            elif stock > 0:
                status = "parcial"
                alternativas = get_alternatives(found['category'], df, found['product_name'])
            else:
                status = "sin_stock"
                alternativas = get_alternatives(found['category'], df)
            
            results.append({
                "solicitado": producto,
                "encontrado": found['product_name'],
                "cantidad_pedida": cantidad,
                "stock_actual": stock,
                "precio": float(found['price']),
                "categoria": found['category'],
                "status": status,
                "puede_servir": min(cantidad, stock),
                "alternativas": alternativas
            })
        else:
            results.append({
                "solicitado": producto,
                "cantidad_pedida": cantidad,
                "status": "no_encontrado",
                "puede_servir": 0,
                "similares": find_similar(producto, df)
            })
    
    return results


def main():
    parser = argparse.ArgumentParser(description="Verificar inventario")
    parser.add_argument("--products", required=True, help="JSON con productos y cantidades")
    args = parser.parse_args()
    
    try:
        products = json.loads(args.products)
    except json.JSONDecodeError as e:
        print(json.dumps({"error": f"JSON inválido: {e}"}))
        sys.exit(1)
    
    results = check_inventory(products)
    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
