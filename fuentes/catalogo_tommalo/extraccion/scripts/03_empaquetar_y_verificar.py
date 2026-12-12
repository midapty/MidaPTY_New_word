"""Comprime los entregables y los audita reabriéndolos desde disco.

La verificación recalcula precios, stock y rentabilidad a partir del JSON CRUDO
(no reutiliza modelo.py) para no validar el código contra sí mismo.
"""
import csv
import hashlib
import io
import json
import re
import sys
import zipfile
from collections import Counter

from openpyxl import load_workbook
from PIL import Image

from comun import BASE, DIR_IMG, NOMBRE_IMG, SALIDA, cargar_crudo, fichas

ZIP_IMG = SALIDA / f"{NOMBRE_IMG}.zip"
ZIP_TOTAL = BASE / "EXPORTACION_COMPLETA_DROPI_PANAMA.zip"
fallos = []


def comprobar(condicion, nombre, detalle=""):
    print(("  OK    " if condicion else "  FALLO ") + nombre + (f" — {detalle}" if detalle else ""))
    if not condicion:
        fallos.append(nombre)


def empaquetar():
    with zipfile.ZipFile(ZIP_IMG, "w", zipfile.ZIP_STORED) as z:  # ya son formatos comprimidos
        for f in sorted(DIR_IMG.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(SALIDA).as_posix())
    with zipfile.ZipFile(ZIP_TOTAL, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(SALIDA.rglob("*")):
            if f.is_file() and f != ZIP_IMG:  # el ZIP de imágenes duplicaría la carpeta
                modo = zipfile.ZIP_STORED if DIR_IMG in f.parents else zipfile.ZIP_DEFLATED
                z.write(f, f.relative_to(BASE).as_posix(), compress_type=modo)


def filas_excel(wb, hoja):
    it = wb[hoja].iter_rows(values_only=True)
    titulos = next(it)
    return [dict(zip(titulos, f)) for f in it]


def leer_csv(ruta):
    with open(ruta, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def num(v):
    return None if v in (None, "", "No disponible") else float(v)


def igual(a, b, tol=0.011):
    return (a is None and b is None) or (a is not None and b is not None and abs(a - b) <= tol)


def main():
    empaquetar()
    crudo = cargar_crudo()
    origen = {p["id"]: p for p in fichas(crudo)}

    # verdad independiente desde el crudo
    var_origen, stock_total = {}, 0
    for pid, p in origen.items():
        if p["type"] == "VARIABLE":
            for v in p["variations"]:
                var_origen[v["id"]] = (pid, float(v["sale_price"]), float(v["suggested_price"]), v["stock"])
                stock_total += v["stock"]
        else:
            stock_total += p["stock"]
    ids_listado = set()
    for ps in crudo["passes"]:
        r = ps["response"]
        ids_listado |= {o["id"] for o in (r.get("objects") or (r.get("data") or {}).get("objects") or [])}

    print("[Completitud]")
    comprobar(ids_listado == set(origen), "Cada ID del listado tiene ficha", f"{len(ids_listado)} / {len(origen)}")

    print("[JSON]")
    doc = json.loads((SALIDA / "CATALOGO_COMPLETO.json").read_text(encoding="utf-8"))
    P = doc["productos"]
    V = [v for p in P for v in p["variantes"]]
    comprobar({p["producto_id"] for p in P} == set(origen) and len(P) == len(origen), "Productos sin faltantes ni duplicados", str(len(P)))
    comprobar({v["variante_id"] for v in V} == set(var_origen) and len(V) == len(var_origen), "Variantes sin faltantes ni duplicados", str(len(V)))
    comprobar(all(v["producto_id"] == p["producto_id"] == var_origen[v["variante_id"]][0] for p in P for v in p["variantes"]), "Variantes vinculadas a su producto")
    comprobar(all((v["costo_proveedor"], v["precio_sugerido"], v["stock"]) == var_origen[v["variante_id"]][1:] for v in V), "Precios y stock de variantes iguales al origen")
    simples = [p for p in P if p["tipo"] == "SIMPLE"]
    comprobar(all((p["costo_proveedor"], p["precio_sugerido"], p["stock_total"]) == (float(origen[p["producto_id"]]["sale_price"]), float(origen[p["producto_id"]]["suggested_price"]), origen[p["producto_id"]]["stock"]) for p in simples), "Precios y stock de simples iguales al origen")
    comprobar(all(p["stock_total"] == sum(v["stock"] for v in p["variantes"]) for p in P if p["variantes"]), "Stock de variables = suma de variantes")
    comprobar(sum(p["stock_total"] for p in P) == stock_total, "Unidades totales", str(stock_total))
    malos = []
    for u in simples + V:
        c, s = u["costo_proveedor"], u["precio_sugerido"]
        if c and s and c > 0 and s > 0:
            esperado = (s - c, (s - c) / s * 100, (s - c) / c * 100)
        else:
            esperado = (None, None, None)
        if not all(igual(a, b) for a, b in zip(esperado, (u["ganancia_bruta"], u["margen_pct"], u["recargo_pct"]))):
            malos.append(u.get("variante_id") or u["producto_id"])
    comprobar(not malos, "Ganancia, margen y recargo correctos", f"{len(simples) + len(V)} unidades; errores {malos[:5]}")

    print("[CSV]")
    cp, cv = leer_csv(SALIDA / "CATALOGO_PRODUCTOS.csv"), leer_csv(SALIDA / "CATALOGO_VARIANTES.csv")
    comprobar(len(cp) == len(P) and len(cv) == len(V), "Número de filas", f"{len(cp)} productos, {len(cv)} variantes")
    comprobar(sum(int(f["Stock total"]) for f in cp) == stock_total, "Unidades en CSV de productos")
    comprobar(all(int(f["Stock"]) == var_origen[int(f["ID variante"])][3] and int(f["ID producto"]) == var_origen[int(f["ID variante"])][0] and num(f["Costo proveedor"]) == var_origen[int(f["ID variante"])][1] for f in cv), "CSV de variantes coincide con el origen")

    print("[Excel]")
    wb = load_workbook(SALIDA / "INVENTARIO_COMPLETO_DROPI_PANAMA.xlsx", read_only=True)
    esperadas = ["Resumen General", "Catálogo General", "Variantes", "Precios y Rentabilidad", "Inventario y Stock", "Imágenes", "Garantías", "Validación y Errores"]
    comprobar(wb.sheetnames == esperadas, "8 hojas presentes")
    resumen = {f["Indicador"]: f["Valor"] for f in filas_excel(wb, "Resumen General")}
    xp, xv = filas_excel(wb, "Catálogo General"), filas_excel(wb, "Variantes")
    xi, xr, xm = filas_excel(wb, "Inventario y Stock"), filas_excel(wb, "Precios y Rentabilidad"), filas_excel(wb, "Imágenes")
    comprobar(resumen["Total de productos"] == len(xp) == len(P), "Total de productos", str(len(xp)))
    comprobar(resumen["Total de variantes"] == len(xv) == len(V), "Total de variantes", str(len(xv)))
    comprobar(resumen["Total de unidades disponibles"] == sum(f["Stock total"] for f in xp) == sum(f["Stock (sumable)"] for f in xi) == stock_total, "Unidades: resumen = catálogo = inventario", str(stock_total))
    comprobar(len(xr) == len(simples) + len(V), "Una fila de rentabilidad por unidad", str(len(xr)))
    comprobar(all(f["Margen bruto %"] is None or igual((f["Precio sugerido"] - f["Costo proveedor"]) / f["Precio sugerido"], f["Margen bruto %"], 5.001e-5) for f in xr), "Márgenes en Excel (precisión 0,01 puntos)")
    valor = sum(f["Stock"] * f["Precio sugerido"] for f in xv) + sum(p["stock_total"] * p["precio_sugerido"] for p in simples)
    comprobar(igual(valor, resumen["Valor potencial de venta (USD)"], 0.05), "Valor potencial de venta", f"{valor:,.2f}")
    comprobar(len(xm) == len([r for p in P for r in p["imagenes"]]), "Filas de imágenes", str(len(xm)))
    wg = filas_excel(wb, "Garantías")
    crudas = json.loads((SALIDA / "_raw" / "dropi_tommalo_garantias.json").read_text(encoding="utf-8"))
    origen_g = sorted((int(k), g["id"], g["description"] or "") for k, v in crudas.items() for g in v["response"]["objects"] or [])
    json_g = sorted((p["producto_id"], g["garantia_id"], g["explicacion"] or "") for p in P for g in p["garantias"])
    comprobar(set(map(int, crudas)) == set(origen) and origen_g == json_g and len(wg) == len(origen_g),
              "Garantías completas en JSON y Excel", f"{len(wg)} garantías de {len(crudas)} productos")
    wb.close()

    print("[Imágenes]")
    refs = [r for p in P for r in p["imagenes"]]
    ok = [r for r in refs if r["estado"] == "OK"]
    archivos = {r["archivo"]: r["sha256"] for r in ok}
    danados = []
    for a, huella in archivos.items():
        ruta = SALIDA / a
        try:
            datos = ruta.read_bytes()
            assert datos and hashlib.sha256(datos).hexdigest() == huella
            Image.open(io.BytesIO(datos)).load()
        except Exception:
            danados.append(a)
    comprobar(not danados, "Archivos no vacíos, legibles y con su hash", f"{len(archivos)} archivos; dañados {danados[:3]}")
    en_disco = {f.relative_to(SALIDA).as_posix() for f in DIR_IMG.rglob("*") if f.is_file() and f.suffix != ".csv"}
    comprobar(en_disco == set(archivos), "Carpeta = manifiesto (sin sobrantes)")
    galeria_origen = Counter((pid, g["id"]) for pid, p in origen.items() for g in p["gallery"])
    galeria_man = Counter((r["producto_id"], r["gallery_id"]) for r in refs if r["origen"] == "galeria")
    comprobar(galeria_origen == galeria_man, "Toda foto de galería está en el manifiesto con su producto", str(sum(galeria_man.values())))
    comprobar(all(f"/products/{r['producto_id']}/" in r["url_origen"] for r in refs if r.get("url_origen")), "URL de origen pertenece al producto")
    incrustadas = sum(len(re.findall(r"data:image/", (p.get("description") or "") + (p.get("dropi_app_description") or ""))) for p in origen.values())
    comprobar(incrustadas == sum(r["origen"] != "galeria" for r in refs), "Imágenes incrustadas extraídas", str(incrustadas))
    comprobar(len(leer_csv(DIR_IMG / "MANIFIESTO_IMAGENES.csv")) == len(refs), "Manifiesto CSV completo")

    print("[HTML]")
    html = (SALIDA / "CATALOGO_NAVEGABLE.html").read_text(encoding="utf-8")
    bloque = re.search(r'<script type="application/json" id="datos">(.*?)</script>', html, re.S)
    datos = json.loads(bloque.group(1))
    comprobar(len(datos["p"]) == len(P) and sum(p["st"] for p in datos["p"]) == stock_total, "Datos incrustados completos")
    from urllib.parse import unquote
    rotas = [i for p in datos["p"] for i in p["img"] if not (SALIDA / unquote(i)).is_file()]
    comprobar(not rotas, "Rutas de imagen del HTML existen", f"rotas {len(rotas)}")

    print("[Seguridad]")
    sospecha = re.compile(r"eyJ[A-Za-z0-9_-]{15,}\.eyJ[A-Za-z0-9_-]{15,}\.|Bearer\s+[A-Za-z0-9._-]{30,}")
    textos = [f for f in SALIDA.rglob("*") if f.suffix in (".json", ".csv", ".html", ".md")]
    con_token = [f.name for f in textos if sospecha.search(f.read_text(encoding="utf-8-sig"))]
    comprobar(not con_token, "Sin tokens de sesión en los archivos", str(con_token))

    print("[ZIP]")
    for ruta, minimo in ((ZIP_IMG, len(archivos) + 1), (ZIP_TOTAL, len(archivos) + 7)):
        with zipfile.ZipFile(ruta) as z:
            comprobar(z.testzip() is None and len(z.namelist()) >= minimo, f"{ruta.name} abre sin errores",
                      f"{len(z.namelist())} entradas, {ruta.stat().st_size / 1e6:.1f} MB")

    print(f"\nRESULTADO: {'TODO CORRECTO' if not fallos else f'{len(fallos)} FALLOS: {fallos}'}")
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    main()
