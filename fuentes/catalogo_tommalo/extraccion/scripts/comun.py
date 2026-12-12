"""Rutas y utilidades compartidas por los scripts de exportación."""
import json
import re
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
SALIDA = BASE / "EXPORTACION_DROPI_PANAMA"
CRUDO = SALIDA / "_raw" / "dropi_tommalo_raw.json"
NOMBRE_IMG = "IMAGENES_CATALOGO_DROPI_PANAMA"
DIR_IMG = SALIDA / NOMBRE_IMG
MANIFIESTO = SALIDA / "_raw" / "manifiesto_imagenes.json"
CDN = "https://d39ru7awumhhs2.cloudfront.net/"
PROVEEDOR = {"id": 3711, "nombre": "TOMMALO-PANAMA", "usuario": "luzdary", "bodega_ciudad": "CIUDAD DE PANAMA"}
PAIS = "PANAMA"
MONEDA = "USD"


def cargar_crudo():
    with open(CRUDO, encoding="utf-8") as f:
        return json.load(f)


def fichas(crudo):
    """Fichas de producto ordenadas por ID."""
    return sorted((d["show"]["objects"] for d in crudo["details"]), key=lambda o: o["id"])


def limpiar_nombre(texto, maximo=60):
    texto = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", str(texto or "")).strip(" .")
    return texto[:maximo].rstrip(" .")


def carpetas_por_producto(productos):
    """SKU como carpeta cuando existe y es único; en caso contrario ID-<id>."""
    claves = Counter(limpiar_nombre(p.get("sku")).upper() for p in productos)
    salida = {}
    for p in productos:
        sku = limpiar_nombre(p.get("sku"))
        unico = sku and claves[sku.upper()] == 1 and not sku.upper().startswith("ID-")
        salida[p["id"]] = sku if unico else f"ID-{p['id']}"
    return salida
