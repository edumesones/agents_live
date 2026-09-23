---
name: inventory-order-agent
description: |
  Agente de procesamiento de pedidos con gestión de inventario en tiempo real.
  Triggers: "procesa mi pedido", "quiero comprar", "necesito X productos",
  "dame X unidades de", "añade al carrito", "haz un pedido de".
  Funcionalidades: parseo de lenguaje natural, verificación de stock,
  matching permisivo de productos, sugerencia de alternativas, actualización de inventario.
---

# Inventory Order Agent

Variante del sistema como **Agent Skill**: en lugar de un grafo de LangGraph, el
modelo anfitrión sigue este documento y llama a scripts deterministas. La lógica
de negocio (matching, stock, sesiones, rate limit) es la misma y sigue estando en
Python; lo único que cambia es quién orquesta los pasos.

## Entorno de Ejecución

**Requisitos**: Python 3.10+ con `pandas` y `openpyxl` (ver `requirements.txt` en
la raíz del repo).

**Ubicación**: este skill se ejecuta desde dentro del repo. Los scripts resuelven
sus rutas con `Path(__file__).resolve().parents[2]`, así que funcionan desde
cualquier directorio de trabajo sin configuración.

**Estructura de archivos**:
```
<repo>/
├── inventory.xlsx          # Inventario (generado)
├── sessions.json           # Historial de pedidos (generado)
├── rate_limits.json        # Rate limiting (generado)
├── create_inventory.py     # Catálogo semilla (fuente de verdad)
└── inventory-agent-skill/
    ├── SKILL.md
    └── scripts/
```

## Workflow

### 1. Parsear el pedido

Extraer del mensaje del usuario:
- Productos solicitados (nombres, pueden ser aproximados)
- Cantidades (si no se especifica, asumir 1)

Ejemplo: "Quiero 2 cocacolas y 3 pringles" → `[{"producto": "cocacola", "cantidad": 2}, {"producto": "pringles", "cantidad": 3}]`

### 2. Comprobar rate limit

```bash
python scripts/rate_limit.py --customer "<NOMBRE>" --action check
```

Si `allowed` es `false`, parar y comunicar `wait_seconds` al usuario. Si es
`true`, registrar la petición con `--action record`.

### 3. Verificar inventario

```bash
python scripts/check_inventory.py --products '<JSON_PRODUCTOS>'
```

El script devuelve para cada producto:
- `disponible`: stock >= cantidad solicitada
- `parcial`: 0 < stock < cantidad solicitada
- `sin_stock`: stock = 0
- `no_encontrado`: producto no existe (incluye sugerencias similares)

### 4. Decidir acción

- **Todo disponible** → Procesar pedido completo
- **Alguno parcial/sin_stock** → Procesar lo disponible + sugerir alternativas
- **Nada disponible** → Solo sugerir alternativas, sin tocar el stock

### 5. Procesar pedido

```bash
python scripts/process_order.py --customer '<NOMBRE>' --items '<JSON_ITEMS>'
```

El script:
- Actualiza stock en `inventory.xlsx`
- Registra el pedido en la sesión del cliente (`sessions.json`)
- Devuelve el recibo en JSON

**Importante**: el stock solo se descuenta aquí. Nunca edites `inventory.xlsx`
directamente ni inventes precios; usa siempre los que devuelve
`check_inventory.py`.

### 6. Generar respuesta

Formato de respuesta exitosa:
```
✅ Pedido #N confirmado para [Cliente]

🛒 Items:
  • Producto x Cantidad @ $Precio = $Subtotal

💰 Total: $XX.XX
📊 Requests restantes: X/5 por minuto
```

Formato con alternativas:
```
📋 Estado del pedido para [Cliente]

✅ Procesado:
  • Producto x Cantidad - $Subtotal

❌ Sin stock:
  • Producto - No disponible
  📌 Alternativas: Producto1 ($X), Producto2 ($Y)

💰 Total parcial: $XX.XX
```

## Reglas de Negocio

1. **Rate limiting**: máximo 5 pedidos por minuto por cliente
2. **Matching permisivo**:
   - "coca cola" → "Coca-Cola 500ml"
   - "lays" → "Lay's Classic Chips"
3. **Alternativas**: siempre de la misma categoría y con stock > 0
4. **Historial**: se mantiene por cliente en `sessions.json`

## Scripts Disponibles

| Script | Función |
|--------|---------|
| `scripts/check_inventory.py` | Verifica stock con fuzzy matching |
| `scripts/process_order.py` | Procesa pedido y actualiza stock |
| `scripts/get_inventory.py` | Muestra inventario actual |
| `scripts/rate_limit.py` | Consulta y registra el rate limit por cliente |
| `scripts/reset_inventory.py` | Reinicia inventario y sesiones |

## Archivos de Datos (en la raíz del repo, NO dentro del skill)

- `inventory.xlsx`: inventario de productos (producto, categoría, precio, cantidad)
- `sessions.json`: historial de pedidos por cliente (generado)
- `rate_limits.json`: control de rate limiting (generado)
