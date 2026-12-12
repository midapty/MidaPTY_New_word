"""Convierte las respuestas crudas de Dropi en un modelo relacional producto → variantes.

Reglas:
- Costo = sale_price. Sugerido = suggested_price. Moneda USD.
- SIMPLE: precio y stock del producto. VARIABLE: precio y stock SOLO de las variantes
  (el precio «padre» de la ficha no coincide con el listado y se conserva solo como auditoría).
- Un dato ausente queda como None («No disponible»); no se infiere.
"""
import json
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

from comun import (CRUDO, MANIFIESTO, MONEDA, PAIS, PROVEEDOR, cargar_crudo, carpetas_por_producto,
                   fichas)

ND = "No disponible"
# Nombres tal como los muestra la ficha de Dropi en español
NOMBRE_GARANTIA = {"Incomplete order": "Producto incompleto", "Malfunction": "Mal funcionamiento",
                   "Broken product": "Producto roto", "Different order": "Producto diferente"}
RE_SIN_TEXTO = re.compile(r"(null|n\W{0,2}a|n(o)?[ .\-]*aplica)?", re.I)
PENDIENTE = "Pendiente de validación"
PANAMA_TZ = timezone(timedelta(hours=-5))
RE_DATA = re.compile(r"data:image/[a-zA-Z+.-]+;base64,[A-Za-z0-9+/=\s]+")
RE_CORREO = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
RE_TELEFONO = re.compile(r"(?<!\d)6\d{3}[- ]?\d{4}(?!\d)")
ALIAS_ATRIBUTO = {
    "COLOR": "Color", "COLORES": "Color", "TALLA": "Talla", "TALLAS": "Talla", "SIZE": "Talla",
    "TONO": "Tono", "TONE": "Tono", "TAMANO": "Tamaño", "CANTIDAD": "Cantidad",
    "MEDIDAS": "Medidas", "ESTILO": "Estilo", "MODELO": "Modelo", "SABOR": "Sabor",
}


class _Texto(HTMLParser):
    BLOQUES = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "ul", "ol", "table"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes, self.omitir = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.omitir += 1
        if tag in self.BLOQUES:
            self.partes.append("\n")
        if tag == "li":
            self.partes.append("• ")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.omitir:
            self.omitir -= 1
        if tag in self.BLOQUES:
            self.partes.append("\n")

    def handle_data(self, data):
        if not self.omitir:
            self.partes.append(data)


def texto_plano(html):
    p = _Texto()
    p.feed(html or "")
    p.close()
    t = "".join(p.partes).replace("\xa0", " ")
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\s*\n\s*", "\n", t).strip()


def numero(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def rentabilidad(costo, sugerido):
    if costo is None or sugerido is None or costo <= 0 or sugerido <= 0:
        return {"ganancia_bruta": None, "margen_pct": None, "recargo_pct": None, "estado_calculo": PENDIENTE}
    g = sugerido - costo
    return {"ganancia_bruta": round(g, 2), "margen_pct": round(g / sugerido * 100, 2),
            "recargo_pct": round(g / costo * 100, 2), "estado_calculo": "OK"}


def hora_panama(iso):
    if not iso:
        return None
    d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return d.astimezone(PANAMA_TZ).strftime("%Y-%m-%d %H:%M:%S")


def nombre_columna_atributo(nombre):
    base = (nombre or "").strip().upper()
    sin_tilde = "".join(c for c in unicodedata.normalize("NFD", base) if unicodedata.category(c) != "Mn")
    return ALIAS_ATRIBUTO.get(sin_tilde, base.capitalize() or "Atributo")


def slug(nombre):
    s = unicodedata.normalize("NFD", nombre.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def unico(valores):
    s = set(valores)
    return s.pop() if len(s) == 1 else None


def extremos(valores):
    v = [x for x in valores if x is not None]
    return (min(v), max(v)) if v else (None, None)


def tipo_texto_garantia(texto):
    t = (texto or "").strip()
    if RE_SIN_TEXTO.fullmatch(t):
        return "Sin explicación (vacío, NULL o N/A)"
    if re.fullmatch(r"\d+", t):
        return "Solo un número"
    return "Con texto"


def cargar_garantias():
    ruta = CRUDO.parent / "dropi_tommalo_garantias.json"
    crudas = json.loads(ruta.read_text(encoding="utf-8"))
    salida = {}
    for pid, dato in crudas.items():
        salida[int(pid)] = [{
            "garantia_id": g["id"], "tipo": NOMBRE_GARANTIA.get(g["name"], g["name"]), "tipo_original": g["name"],
            "plazo": g["quantity_time"], "unidad_plazo": g["time"], "explicacion": g["description"],
            "calidad_texto": tipo_texto_garantia(g["description"]), "fecha_consulta": hora_panama(dato["fetched_at"]),
        } for g in dato["response"].get("objects") or []]
    return salida


def cargar_imagenes():
    refs = json.loads(MANIFIESTO.read_text(encoding="utf-8"))
    for r in refs:
        if r.get("estado") == "OK" and r["rol"] == "descripcion" and max(r["ancho"], r["alto"]) <= 80:
            r["rol"] = "icono_descripcion"
    return refs


def construir():
    crudo = cargar_crudo()
    productos_raw = fichas(crudo)
    consultas = {d["id"]: d["fetched_at"] for d in crudo["details"]}
    recursos = {d["id"]: (d.get("resources") or {}).get("objects") for d in crudo["details"]}
    carpetas = carpetas_por_producto(productos_raw)
    imagenes = cargar_imagenes()
    garantias = cargar_garantias()
    por_producto = defaultdict(list)
    for r in imagenes:
        por_producto[r["producto_id"]].append(r)

    incidencias = []

    def incidencia(severidad, tipo, p, detalle, variante=None):
        incidencias.append({"severidad": severidad, "tipo": tipo, "producto_id": p["id"] if p else None,
                            "sku": (p.get("sku") or None) if p else None,
                            "producto": p["name"].strip() if p else None,
                            "variante_id": variante, "detalle": detalle})

    skus = Counter((p.get("sku") or "").strip().upper() for p in productos_raw)
    duenos_hash = defaultdict(set)
    for r in imagenes:
        if r.get("estado") == "OK" and r["rol"] != "icono_descripcion":
            duenos_hash[r["sha256"]].add(r["producto_id"])

    productos = []
    for p in productos_raw:
        pid, tipo = p["id"], p["type"]
        sku = (p.get("sku") or "").strip() or None
        consulta = consultas[pid]
        imgs = por_producto[pid]
        ok = [r for r in imgs if r["estado"] == "OK"]
        fotos = [r for r in ok if r["rol"] != "icono_descripcion"]
        marcada = next((r for r in fotos if r["rol"] == "principal"), None)
        portada = marcada or next((r for r in fotos if r["rol"] == "galeria"), None) or (fotos[0] if fotos else None)

        def ruta_incrustada(campo_html):
            rutas = iter([r["archivo"] for r in imgs if r.get("origen", "").startswith(f"incrustada en {campo_html} ")])
            return lambda m: next(rutas, None) or ""

        html = RE_DATA.sub(ruta_incrustada("description"), p.get("description") or "")
        html_app = RE_DATA.sub(ruta_incrustada("dropi_app_description"), p.get("dropi_app_description") or "")
        texto = texto_plano(html)

        variantes = []
        for v in sorted(p.get("variations") or [], key=lambda x: x["id"]):
            atributos = [{"nombre": a["attribute_name"], "valor": a["value"]} for a in v.get("attribute_values") or []]
            columnas = defaultdict(list)
            for a in atributos:
                columnas[nombre_columna_atributo(a["nombre"])].append(str(a["valor"]))
            bodegas = [{"bodega_id": w["warehouse_id"], "bodega": w["warehouse"]["name"],
                        "ciudad": (w["warehouse"].get("city") or {}).get("name"), "stock": w["stock"]}
                       for w in v.get("warehouse_product_variation") or []]
            costo, sug, stock = numero(v.get("sale_price")), numero(v.get("suggested_price")), v.get("stock")
            variantes.append({
                "variante_id": v["id"], "producto_id": pid, "clave_unica": f"DRP-{pid}-{v['id']}",
                "sku_variante": (v.get("sku") or "").strip() or None,
                "atributos": atributos,
                "atributos_texto": "; ".join(f"{a['nombre']}: {a['valor']}" for a in atributos),
                "atributos_normalizados": {k: " | ".join(x) for k, x in columnas.items()},
                "costo_proveedor": costo, "precio_sugerido": sug, **rentabilidad(costo, sug),
                "stock": stock,
                "disponibilidad": ND if stock is None else ("Disponible" if stock > 0 else "Agotado"),
                "bodegas": bodegas, "imagen": None, "external_id": v.get("external_id"),
                "fecha_consulta": hora_panama(consulta),
            })

        if tipo == "VARIABLE":
            costos = [v["costo_proveedor"] for v in variantes]
            sugeridos = [v["precio_sugerido"] for v in variantes]
            costo, sug = unico(costos), unico(sugeridos)
            c_min, c_max = extremos(costos)
            s_min, s_max = extremos(sugeridos)
            g_min, g_max = extremos(v["ganancia_bruta"] for v in variantes)
            m_min, m_max = extremos(v["margen_pct"] for v in variantes)
            r_min, r_max = extremos(v["recargo_pct"] for v in variantes)
            calc = {"ganancia_bruta": unico(v["ganancia_bruta"] for v in variantes),
                    "margen_pct": unico(v["margen_pct"] for v in variantes),
                    "recargo_pct": unico(v["recargo_pct"] for v in variantes)}
            if not variantes or any(v["estado_calculo"] != "OK" for v in variantes):
                calc["estado_calculo"] = PENDIENTE
            elif len({(v["costo_proveedor"], v["precio_sugerido"]) for v in variantes}) > 1:
                calc["estado_calculo"] = "OK (rango entre variantes)"
            else:
                calc["estado_calculo"] = "OK"
            stocks = [v["stock"] for v in variantes]
            stock = None if not stocks or any(s is None for s in stocks) else sum(stocks)
            origen_stock = "Suma de variantes"
            bodegas = defaultdict(int)
            nombres = {}
            for v in variantes:
                for b in v["bodegas"]:
                    bodegas[b["bodega_id"]] += b["stock"]
                    nombres[b["bodega_id"]] = (b["bodega"], b["ciudad"])
            bodegas = [{"bodega_id": k, "bodega": nombres[k][0], "ciudad": nombres[k][1], "stock": s}
                       for k, s in bodegas.items()]
        else:
            costo, sug = numero(p.get("sale_price")), numero(p.get("suggested_price"))
            c_min = c_max = costo
            s_min = s_max = sug
            calc = rentabilidad(costo, sug)
            g_min = g_max = calc["ganancia_bruta"]
            m_min = m_max = calc["margen_pct"]
            r_min = r_max = calc["recargo_pct"]
            stock, origen_stock = p.get("stock"), "Stock del producto simple"
            bodegas = [{"bodega_id": w["warehouse_id"], "bodega": w["warehouse"]["name"],
                        "ciudad": (w["warehouse"].get("city") or {}).get("name"), "stock": w["stock"]}
                       for w in p.get("warehouse_product") or []]

        categorias = [{"id": c["id"], "nombre": c["name"], "padre_id": c.get("parent_category") or None}
                      for c in p.get("categories") or []]

        faltantes = []
        if not sku:
            faltantes.append("SKU")
        if not categorias:
            faltantes.append("categoría")
        if not texto:
            faltantes.append("descripción")
        if not fotos:
            faltantes.append("imágenes")
        elif len(fotos) < len([r for r in imgs if r["rol"] != "icono_descripcion"]):
            faltantes.append("imagen inaccesible")
        if calc["estado_calculo"] == PENDIENTE:
            faltantes.append("precio válido")
        if stock is None:
            faltantes.append("stock")

        prod = {
            "producto_id": pid, "sku": sku, "carpeta_imagenes": carpetas[pid],
            "nombre": p["name"].strip(), "nombre_comercial": None,
            "nombre_en_pedido": p.get("name_in_order"), "nombre_en_guia": p.get("name_in_guide"),
            "tipo": tipo,
            "descripcion_html": html, "descripcion_texto": texto, "descripcion_corta": None,
            "descripcion_app_dropi_html": html_app or None,
            "categorias": categorias,
            "categoria": " / ".join(c["nombre"] for c in categorias) or None, "subcategoria": None,
            "marca": None, "proveedor_id": p.get("user_id"), "proveedor": PROVEEDOR["nombre"],
            "estado": "Activo" if p.get("active") else "Inactivo",
            "archivado": p.get("archived"), "privado": p.get("privated_product"),
            "fecha_creacion": hora_panama(p.get("created_at")),
            "fecha_actualizacion": hora_panama(p.get("updated_at")),
            "moneda": MONEDA,
            "costo_proveedor": costo, "costo_min": c_min, "costo_max": c_max,
            "precio_sugerido": sug, "sugerido_min": s_min, "sugerido_max": s_max,
            "precio_minimo_permitido": None, "precio_maximo_permitido": None,
            **calc,
            "ganancia_min": g_min, "ganancia_max": g_max, "margen_min_pct": m_min, "margen_max_pct": m_max,
            "recargo_min_pct": r_min, "recargo_max_pct": r_max,
            "ficha_precio_padre_costo": numero(p.get("sale_price")),
            "ficha_precio_padre_sugerido": numero(p.get("suggested_price")),
            "stock_total": stock, "origen_stock": origen_stock,
            "disponibilidad": ND if stock is None else ("Disponible" if stock > 0 else "Agotado"),
            "bodegas": bodegas, "pais": PAIS,
            "peso": numero(p.get("weight")), "largo": numero(p.get("length")),
            "ancho": numero(p.get("width")), "alto": numero(p.get("height")),
            "codigo_barras": p.get("bar_code"),
            "num_variantes": len(variantes),
            "variantes_agotadas": sum(v["disponibilidad"] == "Agotado" for v in variantes),
            "num_imagenes": len({r["archivo"] for r in fotos}),
            "imagen_portada": portada["archivo"] if portada else None,
            "imagenes": imgs, "recursos_adicionales": recursos.get(pid) or [], "garantias": garantias[pid],
            "url_ficha": f"https://app.dropi.pa/dashboard/product-details/{pid}/{slug(p['name'])}",
            "fecha_consulta": hora_panama(consulta),
            "datos_faltantes": faltantes, "variantes": variantes,
        }
        productos.append(prod)

        # ---- validaciones por producto ----
        if not sku:
            incidencia("Advertencia", "Producto sin SKU", p, f"Se usa la carpeta {carpetas[pid]} y el ID como clave.")
        elif skus[sku.upper()] > 1:
            incidencia("Advertencia", "SKU de producto duplicado", p, f"SKU «{sku}» repetido en {skus[sku.upper()]} productos.")
        genericos = [v for v in variantes if v["sku_variante"] and re.fullmatch(r"-\d+", v["sku_variante"])]
        if genericos:
            incidencia("Advertencia", "SKU de variante genérico", p,
                       f"{len(genericos)} variantes con SKU tipo «-0», «-1» (no único entre productos). Usar variante_id.")
        costos_var = sorted(v["costo_proveedor"] for v in variantes if v["costo_proveedor"])
        if costos_var:
            mediana = costos_var[len(costos_var) // 2]
            for v in variantes:
                if v["costo_proveedor"] and v["costo_proveedor"] < mediana * 0.4:
                    incidencia("Error", "Costo atípico entre variantes", p,
                               f"{v['atributos_texto']}: costo {v['costo_proveedor']:g} frente a {mediana:g} en las demás.",
                               v["variante_id"])
        combos = Counter(v["atributos_texto"].strip().upper() for v in variantes)
        for combo, n in combos.items():
            if n > 1:
                incidencia("Advertencia", "Variantes con atributos repetidos", p, f"«{combo}» aparece {n} veces.")
        for v in variantes:
            if v["estado_calculo"] != "OK":
                incidencia("Error", "Variante sin precio válido", p,
                           f"Costo {v['costo_proveedor']} / sugerido {v['precio_sugerido']}.", v["variante_id"])
            elif v["ganancia_bruta"] <= 0:
                incidencia("Advertencia", "Sugerido no supera el costo", p,
                           f"Costo {v['costo_proveedor']} / sugerido {v['precio_sugerido']}.", v["variante_id"])
            if not v["atributos"]:
                incidencia("Advertencia", "Variante sin atributos", p, "Sin atributos informados.", v["variante_id"])
            if v["disponibilidad"] == "Agotado":
                incidencia("Info", "Variante agotada", p, v["atributos_texto"], v["variante_id"])
        if tipo == "SIMPLE":
            if calc["estado_calculo"] == PENDIENTE:
                incidencia("Error", "Producto sin precio válido", p, f"Costo {costo} / sugerido {sug}.")
            elif calc["ganancia_bruta"] <= 0:
                incidencia("Advertencia", "Sugerido no supera el costo", p, f"Costo {costo} / sugerido {sug}.")
            if stock != sum(b["stock"] for b in bodegas):
                incidencia("Error", "Stock inconsistente con bodegas", p, f"Stock {stock} vs bodegas {bodegas}.")
        else:
            padre = (prod["ficha_precio_padre_costo"], prod["ficha_precio_padre_sugerido"])
            if any(padre != (v["costo_proveedor"], v["precio_sugerido"]) for v in variantes):
                incidencia("Info", "Precio padre de la ficha difiere de variantes", p,
                           f"Ficha padre costo/sugerido {padre[0]}/{padre[1]}; se usan los precios por variante.")
        for u in variantes or [{"variante_id": None, "bodegas": bodegas, "stock": stock}]:
            if any(b["stock"] < 0 for b in u["bodegas"]):
                detalle = " + ".join(f"bodega {b['bodega_id']}: {b['stock']}" for b in u["bodegas"])
                incidencia("Advertencia", "Stock negativo en una bodega", p,
                           f"{detalle} = neto {u['stock']} (el neto es el stock que muestra Dropi).", u["variante_id"])
        sin_texto = [g for g in garantias[pid] if g["calidad_texto"] != "Con texto"]
        if sin_texto:
            incidencia("Advertencia", "Garantía sin explicación clara", p,
                       "; ".join(f"{g['tipo']}: «{g['explicacion'] or ''}»" for g in sin_texto))
        if len(garantias[pid]) != len(NOMBRE_GARANTIA):
            faltan = set(NOMBRE_GARANTIA.values()) - {g["tipo"] for g in garantias[pid]}
            incidencia("Advertencia", "Falta un tipo de garantía", p, ", ".join(sorted(faltan)))
        if not categorias:
            incidencia("Advertencia", "Producto sin categoría", p, "La ficha no informa categoría.")
        if not texto:
            incidencia("Advertencia", "Producto sin descripción", p, "Descripción vacía.")
        if not fotos:
            incidencia("Error", "Producto sin imágenes", p, "Ninguna imagen descargable.")
        for r in imgs:
            if r["estado"] != "OK":
                incidencia("Error", "Imagen inaccesible", p, f"{r.get('error') or r['estado']} — {r.get('url_origen')}")
        marcadas = sum(bool(g.get("main")) for g in p.get("gallery") or [])
        if marcadas != 1:
            incidencia("Info", "Marca de imagen principal anómala", p, f"La ficha marca {marcadas} imágenes como principal.")
        if portada and portada is not marcada:
            incidencia("Info", "Portada sustituida", p,
                       f"Sin imagen principal descargable; portada: otra imagen del mismo producto ({portada['archivo']}).")
        compartidas = sorted({o for r in fotos for o in duenos_hash[r["sha256"]] if o != pid})
        if compartidas:
            incidencia("Info", "Imagen compartida entre productos", p, f"Archivo idéntico en producto(s) {compartidas}.")
        crudo_desc = RE_DATA.sub("", (p.get("description") or "") + " " + (p.get("dropi_app_description") or ""))
        if RE_CORREO.search(crudo_desc) or RE_TELEFONO.search(crudo_desc):
            incidencia("Advertencia", "Descripción con contacto del proveedor", p,
                       "Incluye correo o teléfono; revisar antes de publicar en otra tienda.")

    visual = json.loads((Path(__file__).parent / "revision_visual.json").read_text(encoding="utf-8"))
    por_id = {p["id"]: p for p in productos_raw}
    for h in visual["hallazgos"]:
        for pid in h["productos"]:
            incidencia(h["severidad"], h["tipo"], por_id[pid], h["detalle"])

    incidencia("Info", "Imágenes por variante no disponibles", None,
               "Ninguna imagen de galería trae variation_id: Dropi no asocia fotos a variantes en este catálogo.")
    incidencia("Info", "Campos no informados por Dropi", None,
               "Marca, nombre comercial, descripción corta, subcategoría, precios mínimo/máximo, "
               "fecha de actualización y código de barras llegan vacíos o no existen.")

    return productos, imagenes, incidencias, crudo


def resumen(productos, imagenes, incidencias, crudo):
    unidades = []  # una entrada por unidad de stock: producto simple o variante
    for p in productos:
        unidades += p["variantes"] if p["tipo"] == "VARIABLE" else [p]
    con = [(u.get("stock", u.get("stock_total")), u) for u in unidades]
    validas = [(s, u) for s, u in con if s is not None and u["estado_calculo"].startswith("OK")]
    ok = [r for r in imagenes if r["estado"] == "OK"]
    fechas = sorted(p["fecha_consulta"] for p in productos)
    meta = crudo["meta"]
    return {
        "proveedor": PROVEEDOR["nombre"], "proveedor_id": PROVEEDOR["id"], "pais": PAIS,
        "bodega": PROVEEDOR["bodega_ciudad"], "moneda": MONEDA,
        "extraccion_inicio": fechas[0], "extraccion_fin": fechas[-1], "zona_horaria": "America/Panama (UTC-5)",
        "total_productos": len(productos),
        "productos_simples": sum(p["tipo"] == "SIMPLE" for p in productos),
        "productos_variables": sum(p["tipo"] == "VARIABLE" for p in productos),
        "total_variantes": sum(p["num_variantes"] for p in productos),
        "total_unidades": sum(s for s, _ in con if s is not None),
        "unidades_en_simples": sum(p["stock_total"] for p in productos if p["tipo"] == "SIMPLE"),
        "unidades_en_variantes": sum(v["stock"] for p in productos for v in p["variantes"]),
        "productos_disponibles": sum(p["disponibilidad"] == "Disponible" for p in productos),
        "productos_agotados": sum(p["disponibilidad"] == "Agotado" for p in productos),
        "variantes_agotadas": sum(p["variantes_agotadas"] for p in productos),
        "productos_sin_precio": sum(p["estado_calculo"] == PENDIENTE for p in productos),
        "productos_sin_imagenes": sum(p["num_imagenes"] == 0 for p in productos),
        "productos_incompletos": sum(bool(p["datos_faltantes"]) for p in productos),
        "valor_potencial_venta": round(sum(s * u["precio_sugerido"] for s, u in validas), 2),
        "costo_potencial_inventario": round(sum(s * u["costo_proveedor"] for s, u in validas), 2),
        "ganancia_bruta_potencial": round(sum(s * u["ganancia_bruta"] for s, u in validas), 2),
        "unidades_valoradas": sum(s for s, _ in validas),
        "referencias_imagen": len(imagenes), "referencias_imagen_ok": len(ok),
        "referencias_imagen_error": len(imagenes) - len(ok),
        "archivos_imagen": len({r["archivo"] for r in ok}),
        "incidencias_error": sum(i["severidad"] == "Error" for i in incidencias),
        "incidencias_advertencia": sum(i["severidad"] == "Advertencia" for i in incidencias),
        "incidencias_info": sum(i["severidad"] == "Info" for i in incidencias),
        "plataforma_total_mensual": meta["indicators_metrics"]["data"]["total_monthly_products"],
        "plataforma_total_proveedor_v1": meta["supplier_v1"]["objects"]["total_products"],
    }
