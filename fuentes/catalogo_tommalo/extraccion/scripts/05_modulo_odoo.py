"""Genera el módulo de Odoo 19 ``dcasa_catalogo_tommalo`` a partir de CATALOGO_COMPLETO.json.

Salida: ../ODOO/dcasa_catalogo_tommalo/ y su ZIP. No se conecta a ningún Odoo.
"""
import hashlib
import io
import json
import re
import shutil
import zipfile
from collections import Counter
from html import escape

from PIL import Image

from comun import BASE, SALIDA
from modelo import RE_CORREO, RE_TELEFONO

NOMBRE = "dcasa_catalogo_tommalo"
DESTINO = BASE / "ODOO" / NOMBRE
FUENTE = BASE / "scripts" / "odoo_modulo"
LADO_MAXIMO, PESO_MAXIMO = 1920, 600_000
CONFIG_INICIAL = {"impuesto": "itbms_se_suma", "publicar": False, "cargar_existencias": False,
                  "cargar_costo": True, "codigos_propios": False, "quitar_contacto": False}
# «Talla y color» solo trae colores en el catálogo y nunca convive con «Color» en una misma variante.
ALIAS = {"Talla y color": "Color"}
ORDEN_TALLAS = ["XS", "S", "S/M", "S-M", "M", "L", "L/XL", "L-XL", "XL", "1XL", "XXL", "2XL", "XXL-XXXL",
                "XXXL", "3XL"]
RE_SRC = re.compile(r"IMAGENES_CATALOGO_DROPI_PANAMA/[^\"'<>]+")
RE_GENERICO = re.compile(r"(-\d+|null(-\d+)?)", re.I)


def codigo_valido(s):
    return s if s and not RE_GENERICO.fullmatch(s.strip()) else None


def valor_unico(valores):
    """Dos atributos de origen para lo mismo (TONO y TONE): gana el que contiene al otro."""
    limpios = [" ".join(v.split()).upper() for v in valores]
    mayor = max(limpios, key=len)
    sin_guion = lambda t: re.sub(r"\s*-\s*", "-", t)  # «MACA -04» y «MACA-04» son lo mismo
    return mayor if all(sin_guion(v) in sin_guion(mayor) for v in limpios) else " / ".join(dict.fromkeys(limpios))


def orden_valor(nombre):
    if nombre in ORDEN_TALLAS:
        return (0, ORDEN_TALLAS.index(nombre), nombre)
    n = re.match(r"\D*(\d+)", nombre)
    return (1, int(n.group(1)) if n else 10**9, nombre)


class Fotos:
    def __init__(self, carpeta):
        self.carpeta, self.hechas = carpeta, {}

    def agregar(self, ruta):
        """Copia (o reduce) una foto de la exportación y devuelve su nombre dentro del módulo."""
        if ruta not in self.hechas:
            datos = (SALIDA / ruta).read_bytes()
            with Image.open(io.BytesIO(datos)) as im:
                formato = im.format
                if formato != "GIF" and (max(im.size) > LADO_MAXIMO or len(datos) > PESO_MAXIMO):
                    im.load()
                    im.thumbnail((LADO_MAXIMO, LADO_MAXIMO))
                    transparente = im.mode in ("RGBA", "LA", "P") and "A" in im.convert("RGBA").getbands() \
                        and im.convert("RGBA").getchannel("A").getextrema()[0] < 255
                    salida = io.BytesIO()
                    if transparente:
                        im.save(salida, "PNG", optimize=True)
                        formato = "PNG"
                    else:
                        im.convert("RGB").save(salida, "JPEG", quality=86, optimize=True)
                        formato = "JPEG"
                    datos = salida.getvalue()
            ext = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "GIF": "gif"}[formato]
            nombre = f"{hashlib.sha256(datos).hexdigest()[:20]}.{ext}"
            (self.carpeta / nombre).write_bytes(datos)
            self.hechas[ruta] = nombre
        return self.hechas[ruta]


def nota_interna(p, avisos):
    partes = [f"<p><b>Origen:</b> Dropi Panamá, producto {p['producto_id']} (consultado {escape(p['fecha_consulta'])}).<br/>"
              f"Código del proveedor: {escape(p['sku'] or 'no tiene')}.<br/>"
              f"Peso y medidas informados por Dropi, sin unidad y sin verificar: peso {p['peso']}, "
              f"{p['largo']} × {p['ancho']} × {p['alto']}.</p>"]
    if p["garantias"]:
        partes.append("<p><b>Garantías según Dropi:</b></p><ul>" + "".join(
            f"<li>{escape(g['tipo'])}: {g['plazo']} días. Texto: {escape(g['explicacion'] or 'vacío')}</li>"
            for g in p["garantias"]) + "</ul>")
    if avisos:
        partes.append("<p><b>Revisar antes de publicar:</b></p><ul>" +
                      "".join(f"<li>{escape(a)}</li>" for a in avisos) + "</ul>")
    return "".join(partes)


def convertir(p, incidencias, fotos, config):
    pid = p["producto_id"]
    criticas = {"Producto sin precio válido", "Variante sin precio válido", "Sugerido no supera el costo",
                "Imagen inaccesible", "Costo atípico entre variantes", "Foto en negro", "Nombre equivocado"}
    propias = [i for i in incidencias if i["producto_id"] == pid and i["severidad"] != "Info"
               and i["tipo"] not in ("Garantía sin explicación clara", "SKU de variante genérico")]
    avisos = list(dict.fromkeys(f"{i['tipo']}: {i['detalle']}" for i in propias))

    html = p["descripcion_html"]
    if config["quitar_contacto"]:
        html = RE_CORREO.sub("", RE_TELEFONO.sub("", html))
    de_texto = []

    def cambiar(m):
        nombre = fotos.agregar(m.group(0))
        de_texto.append(nombre)
        return f"tommalo-foto:{nombre}"

    html = RE_SRC.sub(cambiar, html)

    ok = [r for r in p["imagenes"] if r["estado"] == "OK" and r["origen"] == "galeria"]
    rutas = list(dict.fromkeys(([p["imagen_portada"]] if p["imagen_portada"] else []) + [r["archivo"] for r in ok]))
    nombres = list(dict.fromkeys(fotos.agregar(r) for r in rutas))

    def codigo(sku, respaldo):
        return codigo_valido(sku) or (respaldo if config["codigos_propios"] else None)

    item = {
        "id": pid, "nombre": " ".join(p["nombre"].split()),
        "categoria": p["categorias"][0]["nombre"] if p["categorias"] else None,
        "descripcion_html": html, "imagenes_descripcion": list(dict.fromkeys(de_texto)),
        "nota_interna_html": nota_interna(p, avisos),
        "revisar": any(i["tipo"] in criticas for i in propias),
        "foto": nombres[0] if nombres else None, "galeria": nombres[1:],
        "atributos": [], "variantes": [],
    }
    if p["tipo"] != "VARIABLE":
        item.update(precio_base=p["precio_sugerido"], codigo=codigo(p["sku"], f"DRP-{pid}"),
                    costo=p["costo_proveedor"], existencias=p["stock_total"])
        return item

    filas = []
    for v in p["variantes"]:
        columnas = {}
        for nombre, valor in v["atributos_normalizados"].items():
            columnas.setdefault(ALIAS.get(nombre, nombre), []).extend(valor.split(" | "))
        filas.append({"id": v["variante_id"], "combinacion": {k: valor_unico(x) for k, x in columnas.items()},
                      "codigo": codigo(v["sku_variante"], f"DRP-{pid}-{v['variante_id']}"),
                      "costo": v["costo_proveedor"], "precio": v["precio_sugerido"], "existencias": v["stock"]})
    nombres_attr = list(dict.fromkeys(k for f in filas for k in f["combinacion"]))
    assert all(set(f["combinacion"]) == set(nombres_attr) for f in filas), f"atributos desiguales en {pid}"
    combos = Counter(tuple(f["combinacion"][k] for k in nombres_attr) for f in filas)
    total = 1
    for k in nombres_attr:
        total *= len({f["combinacion"][k] for f in filas})
    assert max(combos.values()) == 1, f"combinaciones repetidas en {pid}"
    if total != len(filas):  # la carga archiva en Odoo las combinaciones que no existen en el origen
        print(f"  producto {pid}: {len(filas)} de {total} combinaciones existen; Odoo archivará las demás")

    base = min(f["precio"] for f in filas)
    decisivo = None
    if len({f["precio"] for f in filas}) > 1:
        for k in nombres_attr:
            por_valor = {}
            for f in filas:
                por_valor.setdefault(f["combinacion"][k], set()).add(f["precio"])
            if all(len(s) == 1 for s in por_valor.values()):
                decisivo = k
                break
        assert decisivo, f"precios que no dependen de un solo atributo en {pid}"
    for k in nombres_attr:
        valores = sorted({f["combinacion"][k] for f in filas}, key=orden_valor)
        extras = {v: round(next(f["precio"] for f in filas if f["combinacion"][k] == v) - base, 2)
                  for v in valores} if k == decisivo else {}
        item["atributos"].append({"nombre": k, "valores": valores, "extras": extras})
    item.update(precio_base=base, codigo=None, costo=None, existencias=None, variantes=filas)
    return item


def main():
    doc = json.loads((SALIDA / "CATALOGO_COMPLETO.json").read_text(encoding="utf-8"))
    config_ruta = DESTINO / "data" / "config.json"
    # una configuración ya editada se respeta al regenerar
    config = {**CONFIG_INICIAL, **(json.loads(config_ruta.read_text(encoding="utf-8")) if config_ruta.exists() else {})}
    if DESTINO.exists():
        shutil.rmtree(DESTINO)
    carpeta_fotos = DESTINO / "data" / "fotos"
    carpeta_fotos.mkdir(parents=True)
    for f in FUENTE.iterdir():
        if f.is_file():
            shutil.copy2(f, DESTINO / f.name)
    fotos = Fotos(carpeta_fotos)
    items = [convertir(p, doc["incidencias"], fotos, config) for p in doc["productos"]]
    (DESTINO / "data" / "catalogo.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    config_ruta.write_text(json.dumps(config, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    comprimido = BASE / "ODOO" / f"{NOMBRE}.zip"
    with zipfile.ZipFile(comprimido, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(DESTINO.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(DESTINO.parent).as_posix(),
                        compress_type=zipfile.ZIP_STORED if f.parent == carpeta_fotos else zipfile.ZIP_DEFLATED)
    variantes = sum(len(i["variantes"]) for i in items)
    peso = sum(f.stat().st_size for f in carpeta_fotos.iterdir()) / 1e6
    print(f"productos {len(items)} | variantes {variantes} | simples {sum(not i['atributos'] for i in items)} | "
          f"fotos {len(list(carpeta_fotos.iterdir()))} ({peso:.1f} MB) | marcados para revisar "
          f"{sum(i['revisar'] for i in items)} | zip {comprimido.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
