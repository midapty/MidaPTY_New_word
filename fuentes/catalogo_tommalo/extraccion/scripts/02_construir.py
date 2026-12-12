"""Genera Excel (7 hojas), CSV, JSON relacional, HTML navegable y manifiesto de imágenes."""
import csv
import json
import urllib.parse

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from comun import DIR_IMG, SALIDA
from modelo import ND, construir, resumen

USD = '"$"#,##0.00'
PCT = "0.00%"
LIMITE_CELDA = 32767
COLUMNAS_ATRIBUTO = []  # se completa con los atributos presentes


def col(titulo, clave, formato=None, ancho=None):
    return {"t": titulo, "k": clave, "f": formato, "w": ancho}


def valor(fila, c):
    v = fila.get(c["k"]) if isinstance(c["k"], str) else c["k"](fila)
    if isinstance(v, bool):
        v = "Sí" if v else "No"
    return v


def unir(lista, clave):
    return " | ".join(str(x[clave]) for x in lista)


def columnas_productos():
    return [
        col("ID producto", "producto_id"), col("SKU", "sku", ancho=20), col("Nombre", "nombre", ancho=50),
        col("Nombre comercial", "nombre_comercial"), col("Nombre en guía", "nombre_en_guia", ancho=35),
        col("Nombre en pedido", "nombre_en_pedido", ancho=40), col("Tipo", "tipo"),
        col("Categoría", "categoria"), col("ID categoría", lambda p: unir(p["categorias"], "id") or None),
        col("Subcategoría", "subcategoria"), col("Marca", "marca"), col("Proveedor", "proveedor", ancho=20),
        col("ID proveedor", "proveedor_id"), col("Estado", "estado"), col("Archivado", "archivado"),
        col("Privado", "privado"), col("Fecha creación", "fecha_creacion", ancho=20),
        col("Fecha actualización", "fecha_actualizacion"),
        col("Descripción corta", "descripcion_corta"),
        col("Descripción (texto)", "descripcion_texto", ancho=60),
        col("Descripción (HTML)", "descripcion_html", ancho=40),
        col("Moneda", "moneda"),
        col("Costo proveedor", "costo_proveedor", USD), col("Costo mín.", "costo_min", USD),
        col("Costo máx.", "costo_max", USD), col("Precio venta registrado Dropi (sale_price)", "costo_proveedor", USD),
        col("Precio sugerido", "precio_sugerido", USD), col("Sugerido mín.", "sugerido_min", USD),
        col("Sugerido máx.", "sugerido_max", USD), col("Precio mínimo permitido", "precio_minimo_permitido", USD),
        col("Precio máximo permitido", "precio_maximo_permitido", USD),
        col("Ganancia bruta", "ganancia_bruta", USD), col("Margen bruto %", "margen_pct", PCT),
        col("Recargo %", "recargo_pct", PCT), col("Estado cálculo", "estado_calculo", ancho=24),
        col("Stock total", "stock_total"), col("Origen del stock", "origen_stock", ancho=24),
        col("Disponibilidad", "disponibilidad"), col("Bodega", lambda p: unir(p["bodegas"], "bodega") or None, ancho=18),
        col("Ciudad bodega", lambda p: unir(p["bodegas"], "ciudad") or None, ancho=20), col("País", "pais"),
        col("Nº variantes", "num_variantes"), col("Variantes agotadas", "variantes_agotadas"),
        col("Nº imágenes", "num_imagenes"), col("Imagen de portada", "imagen_portada", ancho=50),
        col("Carpeta de imágenes", "carpeta_imagenes", ancho=22),
        col("Peso (unidad no informada)", "peso"), col("Largo (unidad no informada)", "largo"),
        col("Ancho (unidad no informada)", "ancho"), col("Alto (unidad no informada)", "alto"),
        col("Código de barras", "codigo_barras"),
        col("URL ficha (slug reconstruido)", "url_ficha", ancho=50),
        col("Fecha consulta (Panamá)", "fecha_consulta", ancho=20),
        col("Datos faltantes", lambda p: ", ".join(p["datos_faltantes"]) or None, ancho=30),
    ]


def columnas_variantes():
    atributos = [col(f"Atributo: {n}", (lambda n: lambda v: v["atributos_normalizados"].get(n))(n), ancho=18)
                 for n in COLUMNAS_ATRIBUTO]
    return [
        col("ID variante", "variante_id"), col("Clave única", "clave_unica", ancho=22),
        col("ID producto", "producto_id"), col("SKU producto", "sku_producto", ancho=20),
        col("Producto", "producto", ancho=45), col("SKU variante", "sku_variante", ancho=18),
        col("Atributos (original)", "atributos_texto", ancho=40), *atributos,
        col("Moneda", "moneda"), col("Costo proveedor", "costo_proveedor", USD),
        col("Precio sugerido", "precio_sugerido", USD), col("Ganancia bruta", "ganancia_bruta", USD),
        col("Margen bruto %", "margen_pct", PCT), col("Recargo %", "recargo_pct", PCT),
        col("Estado cálculo", "estado_calculo", ancho=22), col("Stock", "stock"),
        col("Disponibilidad", "disponibilidad"),
        col("Bodega", lambda v: unir(v["bodegas"], "bodega") or None, ancho=18),
        col("Imagen de la variante", "imagen"), col("País", "pais"),
        col("Fecha consulta (Panamá)", "fecha_consulta", ancho=20),
    ]


def escribir_csv(ruta, columnas, filas):
    with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        titulos = [c["t"] for c in columnas]
        w.writerow(titulos)
        for fila in filas:
            salida = []
            for c in columnas:
                v = valor(fila, c)
                if v is None:
                    v = ""  # vacío = No disponible
                salida.append(v)
            w.writerow(salida)


def celda_excel(ws, fila, columna, v, formato=None):
    if isinstance(v, str):
        v = ILLEGAL_CHARACTERS_RE.sub("", v)
        if len(v) > LIMITE_CELDA:
            v = v[:LIMITE_CELDA - 80] + " […recortado por límite de Excel; texto completo en CATALOGO_COMPLETO.json]"
    c = ws.cell(row=fila, column=columna, value=v)
    if isinstance(v, str):
        c.data_type = "s"  # nunca interpretar texto como fórmula
    if formato and isinstance(v, (int, float)):
        c.number_format = formato
    return c


def hoja(wb, nombre, columnas, filas, congelar="D2"):
    ws = wb.create_sheet(nombre)
    azul = PatternFill("solid", fgColor="1F3864")
    for j, c in enumerate(columnas, 1):
        h = celda_excel(ws, 1, j, c["t"])
        h.font, h.fill = Font(bold=True, color="FFFFFF"), azul
        h.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(j)].width = c["w"] or max(12, min(len(c["t"]) + 3, 22))
    for i, fila in enumerate(filas, 2):
        for j, c in enumerate(columnas, 1):
            v = valor(fila, c)
            if c["f"] == PCT and v is not None:
                v = round(v / 100, 6)
            if v is None:
                v = ND if c["f"] is None else None
            celda_excel(ws, i, j, v, c["f"])
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = congelar
    ws.auto_filter.ref = f"A1:{get_column_letter(len(columnas))}{len(filas) + 1}"
    return ws


def construir_excel(productos, variantes, imagenes, incidencias, r):
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumen General"
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width, ws.column_dimensions["C"].width = 46, 24, 90
    filas = [
        ("Proveedor", r["proveedor"], f"ID {r['proveedor_id']}"), ("País", r["pais"], None),
        ("Bodega", r["bodega"], None), ("Moneda", r["moneda"], None),
        ("Inicio de extracción (fichas)", r["extraccion_inicio"], r["zona_horaria"]),
        ("Fin de extracción (fichas)", r["extraccion_fin"], r["zona_horaria"]),
        ("Total de productos", r["total_productos"], "Productos visibles para la cuenta"),
        ("Productos simples", r["productos_simples"], None), ("Productos variables", r["productos_variables"], None),
        ("Total de variantes", r["total_variantes"], None),
        ("Total de unidades disponibles", r["total_unidades"], "Simples + variantes, sin duplicar"),
        ("Unidades en productos simples", r["unidades_en_simples"], None),
        ("Unidades en variantes", r["unidades_en_variantes"], None),
        ("Productos disponibles", r["productos_disponibles"], "Stock total > 0"),
        ("Productos agotados", r["productos_agotados"], "Stock total = 0"),
        ("Variantes agotadas", r["variantes_agotadas"], None),
        ("Productos sin precio válido", r["productos_sin_precio"], None),
        ("Productos sin imágenes", r["productos_sin_imagenes"], None),
        ("Productos con información incompleta", r["productos_incompletos"],
         "Falta SKU, categoría, descripción, alguna imagen, precio o stock"),
        ("Valor potencial de venta (USD)", r["valor_potencial_venta"], "Σ stock × precio sugerido"),
        ("Costo potencial del inventario (USD)", r["costo_potencial_inventario"], "Σ stock × costo proveedor"),
        ("Ganancia bruta potencial (USD)", r["ganancia_bruta_potencial"],
         "Sin impuestos, transporte, comisiones ni devoluciones"),
        ("Unidades incluidas en la valoración", r["unidades_valoradas"], None),
        ("Referencias de imagen", r["referencias_imagen"], None),
        ("Referencias descargadas", r["referencias_imagen_ok"], None),
        ("Referencias con error", r["referencias_imagen_error"], None),
        ("Archivos de imagen únicos", r["archivos_imagen"], None),
        ("Cifra del perfil del proveedor", r["plataforma_total_mensual"],
         "Campo total_monthly_products; no cuenta el catálogo visible (definición no documentada por Dropi)"),
        ("Cifra del servicio de proveedor v1", r["plataforma_total_proveedor_v1"],
         "Campo total_products; criterio no documentado por Dropi"),
        ("Estado de la reconciliación", "183 confirmados",
         "La interfaz con orden «Más recientes» termina en 183. Qué cuentan 283 y 456 no está documentado. Ver informe 4.4."),
    ]
    for j, t in enumerate(("Indicador", "Valor", "Nota"), 1):
        h = celda_excel(ws, 1, j, t)
        h.font, h.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864")
    for i, (a, b, nota) in enumerate(filas, 2):
        celda_excel(ws, i, 1, a).font = Font(bold=True)
        celda_excel(ws, i, 2, b, USD if "(USD)" in a else "#,##0").alignment = Alignment(horizontal="right")
        if nota:
            celda_excel(ws, i, 3, nota).alignment = Alignment(wrap_text=True)
    ws.freeze_panes = "B2"

    hoja(wb, "Catálogo General", columnas_productos(), productos)
    hoja(wb, "Variantes", columnas_variantes(), variantes, "F2")

    precios = []
    inventario = []
    for p in productos:
        base = {"producto_id": p["producto_id"], "sku_producto": p["sku"], "producto": p["nombre"]}
        unidades = p["variantes"] if p["tipo"] == "VARIABLE" else [None]
        for v in unidades:
            u = v or p
            comun = {**base, "nivel": "Variante" if v else "Producto simple",
                     "variante_id": v["variante_id"] if v else None,
                     "sku_variante": v["sku_variante"] if v else None,
                     "atributos": v["atributos_texto"] if v else None}
            precios.append({**comun, "moneda": p["moneda"], **{k: u[k] for k in (
                "costo_proveedor", "precio_sugerido", "ganancia_bruta", "margen_pct", "recargo_pct", "estado_calculo")}})
            stock = v["stock"] if v else p["stock_total"]
            for b in u["bodegas"] or [{"bodega_id": None, "bodega": None, "ciudad": None, "stock": stock}]:
                inventario.append({**comun, "bodega_id": b["bodega_id"], "bodega": b["bodega"], "ciudad": b["ciudad"],
                                   "pais": p["pais"], "stock": b["stock"],
                                   "disponibilidad": "Saldo negativo" if b["stock"] < 0
                                   else ("Disponible" if b["stock"] > 0 else "Agotado"),
                                   "stock_total_producto": p["stock_total"], "fecha_consulta": u["fecha_consulta"]})
    base_cols = [col("Nivel", "nivel", ancho=16), col("ID producto", "producto_id"), col("ID variante", "variante_id"),
                 col("SKU producto", "sku_producto", ancho=20), col("SKU variante", "sku_variante", ancho=16),
                 col("Producto", "producto", ancho=45), col("Atributos", "atributos", ancho=36)]
    hoja(wb, "Precios y Rentabilidad", base_cols + [
        col("Moneda", "moneda"), col("Costo proveedor", "costo_proveedor", USD),
        col("Precio sugerido", "precio_sugerido", USD), col("Ganancia bruta", "ganancia_bruta", USD),
        col("Margen bruto %", "margen_pct", PCT), col("Recargo %", "recargo_pct", PCT),
        col("Estado cálculo", "estado_calculo", ancho=22)], precios)
    hoja(wb, "Inventario y Stock", base_cols + [
        col("ID bodega", "bodega_id"), col("Bodega", "bodega", ancho=18), col("Ciudad", "ciudad", ancho=20),
        col("País", "pais"), col("Stock (sumable)", "stock"), col("Disponibilidad", "disponibilidad"),
        col("Total del producto (informativo, NO sumar)", "stock_total_producto", ancho=24),
        col("Fecha consulta (Panamá)", "fecha_consulta", ancho=20)], inventario)
    hoja(wb, "Imágenes", columnas_imagenes(), imagenes)
    hoja(wb, "Garantías", columnas_garantias(), filas_garantias(productos))
    hoja(wb, "Validación y Errores", [
        col("Severidad", "severidad"), col("Tipo", "tipo", ancho=40), col("ID producto", "producto_id"),
        col("SKU", "sku", ancho=20), col("Producto", "producto", ancho=45), col("ID variante", "variante_id"),
        col("Detalle", "detalle", ancho=90)], incidencias, "C2")
    wb.save(SALIDA / "INVENTARIO_COMPLETO_DROPI_PANAMA.xlsx")
    return len(precios), len(inventario)


def filas_garantias(productos):
    return [{**g, "producto_id": p["producto_id"], "sku": p["sku"], "producto": p["nombre"]}
            for p in productos for g in p["garantias"]]


def columnas_garantias():
    return [col("ID producto", "producto_id"), col("SKU", "sku", ancho=20), col("Producto", "producto", ancho=45),
            col("ID garantía", "garantia_id"), col("Tipo de garantía", "tipo", ancho=24), col("Plazo", "plazo"),
            col("Unidad", "unidad_plazo"), col("Explicación (original)", "explicacion", ancho=60),
            col("Calidad del texto", "calidad_texto", ancho=36),
            col("Fecha consulta (Panamá)", "fecha_consulta", ancho=20)]


def columnas_imagenes():
    return [
        col("ID producto", "producto_id"), col("SKU", "sku", ancho=20), col("Producto", "producto", ancho=45),
        col("ID variante", "variante_id"), col("ID galería", "gallery_id"), col("Rol", "rol", ancho=18),
        col("Orden", "orden"), col("Estado", "estado"),
        col("Archivo", lambda r: (r.get("archivo") or "").rsplit("/", 1)[-1] or None, ancho=40),
        col("Ruta local", "archivo", ancho=70), col("URL de origen", "url_origen", ancho=70),
        col("Origen", "origen", ancho=30), col("Formato", "formato"), col("Ancho px", "ancho"),
        col("Alto px", "alto"), col("Bytes", "bytes"), col("SHA-256", "sha256", ancho=30),
        col("Reutiliza archivo existente", "duplicada_de_archivo_existente"), col("Error", "error", ancho=40),
    ]


def escribir_pendientes(productos, incidencias):
    """Plantilla para que el proveedor complete lo que Dropi no informa. No se rellena nada."""
    notas = {}
    for i in incidencias:
        if i["tipo"] in ("Imagen inaccesible", "Sugerido no supera el costo", "Stock negativo en una bodega",
                         "SKU de producto duplicado"):
            notas.setdefault(i["producto_id"], []).append(f"{i['tipo']}: {i['detalle']}")
    filas = []
    for p in productos:
        pid, falta = p["producto_id"], p["datos_faltantes"]
        if not falta and pid not in notas:
            continue
        filas.append({"id": pid, "nombre": p["nombre"], "sku": p["sku"], "categoria": p["categoria"],
                      "falta": ", ".join(falta) or None, "notas": " || ".join(dict.fromkeys(notas.get(pid, []))) or None,
                      "foto": p["imagen_portada"], "url": p["url_ficha"], "vacio": None})
    escribir_csv(SALIDA / "PENDIENTES_PARA_PROVEEDOR.csv", [
        col("ID producto", "id"), col("Producto", "nombre"), col("SKU actual", "sku"),
        col("Categoría actual", "categoria"), col("Datos faltantes", "falta"), col("Otras observaciones", "notas"),
        col("SKU (completar)", "vacio"), col("Categoría (completar)", "vacio"), col("Corrección (completar)", "vacio"),
        col("Imagen de referencia", "foto"), col("URL ficha", "url")], filas)
    return len(filas)


def construir_html(productos, r):
    def ruta(a):
        return "/".join(urllib.parse.quote(x) for x in a.split("/")) if a else None

    datos = []
    for p in productos:
        vistas, fotos = set(), []
        orden = sorted((i for i in p["imagenes"] if i["estado"] == "OK" and i["rol"] != "icono_descripcion"),
                       key=lambda i: (i["archivo"] != p["imagen_portada"],))
        for i in orden:
            if i["archivo"] not in vistas:
                vistas.add(i["archivo"])
                fotos.append(ruta(i["archivo"]))
        datos.append({
            "id": p["producto_id"], "sku": p["sku"], "n": p["nombre"], "t": p["tipo"],
            "cat": [c["nombre"] for c in p["categorias"]] or ["Sin categoría"],
            "gar": [[g["tipo"], g["plazo"], g["explicacion"]] for g in p["garantias"]],
            "d": p["descripcion_texto"], "c": [p["costo_min"], p["costo_max"]],
            "s": [p["sugerido_min"], p["sugerido_max"]], "m": [p["margen_min_pct"], p["margen_max_pct"]],
            "g": [p["ganancia_min"], p["ganancia_max"]], "r": [p["recargo_min_pct"], p["recargo_max_pct"]],
            "ec": p["estado_calculo"], "st": p["stock_total"], "disp": p["disponibilidad"],
            "va": p["variantes_agotadas"], "img": fotos, "url": p["url_ficha"], "f": p["fecha_consulta"],
            "v": [[v["variante_id"], v["sku_variante"], v["atributos_texto"], v["costo_proveedor"],
                   v["precio_sugerido"], v["ganancia_bruta"], v["margen_pct"], v["stock"]] for v in p["variantes"]],
        })
    plantilla = (SALIDA.parent / "scripts" / "plantilla_catalogo.html").read_text(encoding="utf-8")
    incrustado = json.dumps({"r": r, "p": datos}, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    (SALIDA / "CATALOGO_NAVEGABLE.html").write_text(plantilla.replace("__DATOS__", incrustado), encoding="utf-8")


def main():
    productos, imagenes, incidencias, crudo = construir()
    r = resumen(productos, imagenes, incidencias, crudo)
    variantes = [{**v, "sku_producto": p["sku"], "producto": p["nombre"], "moneda": p["moneda"], "pais": p["pais"]}
                 for p in productos for v in p["variantes"]]
    COLUMNAS_ATRIBUTO[:] = sorted({k for v in variantes for k in v["atributos_normalizados"]},
                                  key=lambda n: (n != "Talla", n != "Color", n))
    orden = {"Error": 0, "Advertencia": 1, "Info": 2}
    incidencias.sort(key=lambda i: (orden[i["severidad"]], i["tipo"], i["producto_id"] or 0))

    escribir_csv(SALIDA / "CATALOGO_PRODUCTOS.csv", columnas_productos(), productos)
    escribir_csv(SALIDA / "CATALOGO_VARIANTES.csv", columnas_variantes(), variantes)
    escribir_csv(DIR_IMG / "MANIFIESTO_IMAGENES.csv", columnas_imagenes(), imagenes)
    escribir_csv(SALIDA / "CATALOGO_GARANTIAS.csv", columnas_garantias(), filas_garantias(productos))
    n_precios, n_inv = construir_excel(productos, variantes, imagenes, incidencias, r)

    categorias = {c["id"]: c for p in productos for c in p["categorias"]}
    bodegas = {b["bodega_id"]: {k: b[k] for k in ("bodega_id", "bodega", "ciudad")}
               for p in productos for b in p["bodegas"]}
    documento = {
        "version_esquema": "1.0",
        "metadatos": {**r, "supuestos": [
            "costo_proveedor = sale_price; precio_sugerido = suggested_price; moneda USD.",
            "Márgenes y recargos en porcentaje (50.0 = 50 %). Excluyen impuestos, transporte y comisiones.",
            "En productos VARIABLE precio y stock salen de las variantes; ficha_precio_padre_* es solo auditoría.",
            "null significa «No disponible».",
        ]},
        "proveedor": {"id": r["proveedor_id"], "nombre": r["proveedor"], "pais": r["pais"]},
        "categorias": sorted(categorias.values(), key=lambda c: c["id"]),
        "bodegas": list(bodegas.values()),
        "productos": productos,
        "incidencias": incidencias,
    }
    (SALIDA / "CATALOGO_COMPLETO.json").write_text(json.dumps(documento, ensure_ascii=False, indent=1),
                                                   encoding="utf-8")
    construir_html(productos, r)
    print("filas de pendientes", escribir_pendientes(productos, incidencias))
    print(json.dumps(r, ensure_ascii=False, indent=1))
    print("filas precios", n_precios, "| filas inventario", n_inv, "| incidencias", len(incidencias))
    from collections import Counter
    for k, n in sorted(Counter((i["severidad"], i["tipo"]) for i in incidencias).items()):
        print(" ", k, n)
    print("incompletos:", Counter(f for p in productos for f in p["datos_faltantes"]))
    print("html > límite:", sum(len(p["descripcion_html"]) > LIMITE_CELDA for p in productos),
          "| U+FFFD:", sum("�" in p["descripcion_texto"] for p in productos))


if __name__ == "__main__":
    main()
