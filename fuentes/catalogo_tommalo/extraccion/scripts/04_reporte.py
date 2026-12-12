"""Reporte en lenguaje sencillo: qué se extrajo y qué debe corregir el proveedor.

Genera REPORTE_PARA_JEFES.html (para imprimir a PDF) y una versión sin esqueleto
(argumento opcional: ruta de salida) para publicarla como página.
"""
import base64
import collections as C
import io
import json
import re
import sys
from html import escape
from pathlib import Path

from PIL import Image

from comun import SALIDA

D = json.loads((SALIDA / "CATALOGO_COMPLETO.json").read_text(encoding="utf-8"))
P = D["productos"]
ID = {p["producto_id"]: p for p in P}
R = D["metadatos"]
_cache = {}


def miniatura(ruta):
    if not ruta:
        return '<span class="sinfoto">sin foto</span>'
    if ruta not in _cache:
        with Image.open(SALIDA / ruta) as im:
            im = im.convert("RGB")
            im.thumbnail((128, 128))
            b = io.BytesIO()
            im.save(b, "JPEG", quality=68)
        _cache[ruta] = "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
    return f'<img src="{_cache[ruta]}" alt="">'


def miles(n):
    return f"{n:,}".replace(",", ".")


def tabla(filas, titulo_detalle="Qué se ve"):
    """filas: lista de (producto_id, detalle en texto plano)."""
    cuerpo = "".join(
        f'<tr><td class="foto">{miniatura(ID[i]["imagen_portada"])}</td><td class="id">{i}</td>'
        f'<td>{escape(ID[i]["nombre"])}</td><td>{escape(d)}</td></tr>' for i, d in filas)
    return ('<div class="rueda"><table><thead><tr><th>Foto</th><th>ID</th><th>Producto</th>'
            f'<th>{titulo_detalle}</th></tr></thead><tbody>{cuerpo}</tbody></table></div>')


def lista_corta(ids):
    return '<ul class="columnas">' + "".join(
        f'<li><b>{i}</b> {escape(ID[i]["nombre"])}</li>' for i in ids) + "</ul>"


def plural(n, uno, varios):
    return f"{n} {uno if n == 1 else varios}"


def hallazgos():
    """Cada hallazgo: (nivel, título, cuántos, qué pasa, qué hacer, detalle HTML)."""
    out = []

    def add(nivel, titulo, cuantos, pasa, hacer, detalle=""):
        out.append((nivel, titulo, cuantos, pasa, hacer, detalle))

    # --- urgentes ---
    precio = {}
    for p in P:
        unidades = p["variantes"] or [p]
        malas = [u for u in unidades if u["ganancia_bruta"] is not None and u["ganancia_bruta"] <= 0]
        if malas:
            u = malas[0]
            precio[p["producto_id"]] = (f"Cuesta ${u['costo_proveedor']:.2f} y el precio sugerido es "
                                        f"${u['precio_sugerido']:.2f} ({plural(len(malas), 'talla o color', 'tallas o colores')})")
    add("urgente", "El precio de venta es menor que el costo", plural(len(precio), "producto", "productos"),
        "Quien venda al precio sugerido pierde dinero.", "Corregir el precio sugerido o el costo.",
        tabla(precio.items()))

    atipicos = [(i["producto_id"], i["detalle"]) for i in D["incidencias"] if i["tipo"] == "Costo atípico entre variantes"]
    add("urgente", "Un costo muy distinto al de sus otras tallas", plural(len(atipicos), "producto", "productos"),
        "Parece un error de digitación: esa talla se entregaría casi regalada.", "Corregir el costo.", tabla(atipicos))

    negras = [(i["producto_id"], i["detalle"]) for i in D["incidencias"] if i["tipo"] == "Foto en negro"]
    add("urgente", "Foto en negro", plural(len(negras), "producto", "productos"),
        "La galería muestra un cuadro negro.", "Cambiar la foto.", tabla(negras))

    revisar = [(i["producto_id"], i["detalle"]) for i in D["incidencias"]
               if i["tipo"] in ("Nombre equivocado", "Nombre no coincide con foto y descripción",
                                "Color de la variante no coincide con la foto", "Código distinto en la foto",
                                "Mismas fotos con precios distintos", "Fotos con bebés en cinturón térmico",
                                "Tres bóxers comparten referencia y fotos")]
    add("importante", "El nombre, el color o el precio no cuadran con la foto", plural(len(revisar), "caso", "casos"),
        "El comprador puede recibir algo distinto a lo que vio.", "Revisar cada caso y corregir.",
        tabla(revisar, "Qué no cuadra"))

    salud = list(dict.fromkeys((i["producto_id"], i["detalle"]) for i in D["incidencias"]
                               if i["tipo"] == "Afirmación de salud a revisar"))
    add("importante", "Promesas de salud para revisar", plural(len(salud), "producto", "productos"),
        "Prometer curas o pérdida de peso puede traer reclamos o bloqueos de anuncios.",
        "Revisar los textos y las fotos antes de publicar.", tabla(salud, "Qué dice"))

    rotas = C.Counter(r["producto_id"] for p in P for r in p["imagenes"] if r["estado"] != "OK")
    add("urgente", "Fotos que no abren", f"{sum(rotas.values())} fotos en {len(rotas)} productos",
        "Dropi da error al abrirlas. Incluye la foto principal.", "Volver a subir las fotos y marcar una como principal.",
        tabla([(i, f"{plural(n, 'foto dañada', 'fotos dañadas')}. Otras que sí abren: {ID[i]['num_imagenes']}")
               for i, n in rotas.items()]))

    contra = C.defaultdict(list)
    for p in P:
        for g in p["garantias"]:
            texto = g["explicacion"] or ""
            if any(int(n) != g["plazo"] for n in re.findall(r"(\d+)\s*d[ií]as?", texto, re.I)):
                contra[p["producto_id"]].append(f"{g['tipo']}: dice «{texto}»")
    add("urgente", "La garantía se contradice", plural(len(contra), "producto", "productos"),
        "Arriba dice 10 días, pero la explicación dice otro número de días. El cliente no sabe cuál vale.",
        "Elegir un solo plazo y escribirlo igual en los dos lugares.",
        tabla([(i, " · ".join(dict.fromkeys(t))) for i, t in contra.items()], "Texto escrito (el plazo marcado es 10 días)"))

    negativo = C.defaultdict(list)
    for p in P:
        for u in p["variantes"] or [p]:
            for b in u["bodegas"]:
                if b["stock"] < 0:
                    nombre = u.get("atributos_texto") or "Producto"
                    negativo[p["producto_id"]].append(f"{nombre}: bodega {b['bodega_id']} marca {b['stock']}")
    add("urgente", "Existencias en negativo", plural(len(negativo), "producto", "productos"),
        "Una segunda bodega muestra cantidades menores que cero. El total que se ve sale de restarlas.",
        "Contar el inventario y ajustar la bodega.", tabla([(i, " · ".join(t)) for i, t in negativo.items()]))

    # --- importantes ---
    sin_sku = [p["producto_id"] for p in P if not p["sku"]]
    add("importante", "Productos sin código (SKU)", plural(len(sin_sku), "producto", "productos"),
        "Sin código es difícil buscarlos, contarlos y pasarlos a otra tienda.", "Ponerle un código único a cada uno.",
        tabla([(i, "Falta el código") for i in sin_sku]))

    skus = C.defaultdict(list)
    for p in P:
        if p["sku"]:
            skus[p["sku"].upper()].append(p["producto_id"])
    repetidos = [(i, f"Código {k}") for k, v in skus.items() if len(v) > 1 for i in v]
    add("importante", "Un mismo código en dos productos", plural(len(repetidos), "producto", "productos"),
        "Dos productos distintos se confunden entre sí.", "Cambiar uno de los dos códigos.", tabla(repetidos))

    genericos = [p["producto_id"] for p in P
                 if any(re.fullmatch(r"-\d+", v["sku_variante"] or "") for v in p["variantes"])]
    add("importante", "Tallas y colores sin código propio", plural(len(genericos), "producto", "productos"),
        "Sus tallas y colores tienen códigos como «-0» o «-1», que se repiten entre productos.",
        "Crear un código para cada talla y color, por ejemplo CODIGO-NEGRO-M.", lista_corta(genericos))

    G = [g for p in P for g in p["garantias"]]
    nulos = sum((g["explicacion"] or "").strip().upper() == "NULL" for g in G)
    numero = sum(g["calidad_texto"] == "Solo un número" for g in G)
    vacias = sum(g["calidad_texto"].startswith("Sin explicación") for g in G)
    mal = sum(any(g["calidad_texto"] != "Con texto" for g in p["garantias"]) for p in P)
    ninguna = sum(all(g["calidad_texto"] != "Con texto" for g in p["garantias"]) for p in P)
    ejemplos = C.Counter((g["explicacion"] or "").strip() for g in G if g["calidad_texto"] != "Con texto")
    add("importante", "Garantías que no explican nada", f"{mal} de {len(P)} productos",
        f"De {len(G)} garantías, {numero} solo tienen un número y {vacias} dicen NULL, N/A, «no aplica» o están vacías "
        f"({nulos} dicen literalmente NULL). En {ninguna} productos ninguna garantía tiene explicación.",
        "Escribir una frase clara en cada garantía: cuántos días hay y qué se debe hacer.",
        "<p>Lo que más se repite: " + ", ".join(f"«{escape(t or '(vacío)')}» {n} veces" for t, n in ejemplos.most_common(6))
        + ". La lista completa está en la hoja «Garantías» del Excel.</p>")

    tres = [p for p in P if len(p["garantias"]) < 4]
    faltan = [(p["producto_id"], "Falta «Producto diferente»") for p in tres
              if "Producto diferente" not in {g["tipo"] for g in p["garantias"]}]
    add("importante", "Falta un tipo de garantía", plural(len(faltan), "producto", "productos"),
        "Los demás tienen cuatro garantías y estos solo tres.", "Agregar la que falta.", tabla(faltan))

    sin_cat = [p["producto_id"] for p in P if not p["categorias"]]
    add("importante", "Productos sin categoría", plural(len(sin_cat), "producto", "productos"),
        "No aparecen cuando alguien filtra por categoría.", "Asignarles categoría.",
        tabla([(i, "Sin categoría") for i in sin_cat]))

    medidas = lambda p: (p["largo"], p["ancho"], p["alto"])
    cero = [p["producto_id"] for p in P if 0 in medidas(p) or None in medidas(p)]
    diez = [p["producto_id"] for p in P if medidas(p) == (10, 10, 10)]
    add("importante", "Medidas que no parecen reales", f"{len(cero)} en cero y {len(diez)} con 10 × 10 × 10",
        "Una medida en cero es imposible, y tantos productos distintos con 10 × 10 × 10 parece un valor puesto por defecto. "
        "Estos datos suelen usarse para calcular envíos.", "Medir y pesar los productos y anotar los datos reales.",
        tabla([(i, " × ".join(f"{x:g}" for x in medidas(ID[i]))) for i in cero], "Largo × ancho × alto")
        + "<p>Con 10 × 10 × 10:</p>" + lista_corta(diez))

    # --- orden y presentación ---
    nombres = [(3849, "Dice «PNEGRA». Sugerido: «PIEDRA NEGRA»"), (7890, "Dice «BOXDER». Sugerido: «BOXER»"),
               (7896, "Dice «NFLAMACION». Sugerido: «INFLAMACIÓN»"), (11015, "Dice «PLUS SIZ». Sugerido: «PLUS SIZE»"),
               (11808, "Dice «NAVIDE;A». Sugerido: «NAVIDEÑA»"),
               (7895, "Dice «CREATININA». Sugerido: «CREATINA»"), (7900, "Dice «GPL». Sugerido: «GLP»")]
    marcas = {3849: "PNEGRA", 7890: "BOXDER", 7896: "NFLAMACION", 11015: "SIZ ", 11808: "NAVIDE;A", 7895: "CREATININA", 7900: "GPL"}
    nombres = [(i, d) for i, d in nombres if i in ID and marcas[i] in ID[i]["nombre"]]
    dobles = sum("  " in p["nombre"] for p in P)
    add("ordenar", "Nombres mal escritos", f"{len(nombres)} detectados",
        f"Se ven poco profesionales. Además, {dobles} nombres tienen espacios dobles. Puede haber otros errores.",
        "Corregir y repasar todos los nombres.", tabla(nombres, "Corrección"))

    errores = {r"\b3O\b": "«3O» con letra O. Debe ser «30»", "LIGTH": "«LIGTH». Debe ser «LIGHT»",
               "ROYALL": "«ROYALL». Debe ser «ROYAL»", "CHESNUT": "«CHESNUT». Debe ser «CHESTNUT»",
               r"COFFE\b": "«COFFE». Debe ser «COFFEE»"}
    letras = C.defaultdict(list)
    for p in P:
        for patron, mensaje in errores.items():
            if any(re.search(patron, v["atributos_texto"], re.I) for v in p["variantes"]):
                letras[p["producto_id"]].append(mensaje)
    presentes = {a["nombre"] for p in P for v in p["variantes"] for a in v["atributos"]}
    grupos = [g for g in (["COLOR", "COLORES", "color"], ["TALLA", "TALLAS", "SIZE"], ["TONO", "TONE"],
                          ["TAMANO", "TAMAÑO"]) if len(presentes & set(g)) > 1]
    formas = "; ".join(" / ".join(f"«{n}»" for n in g if n in presentes) for g in grupos)
    add("ordenar", "Tallas y colores escritos de muchas formas", f"{len(grupos)} datos con varios nombres",
        f"Para el mismo dato se usan nombres distintos: {formas}. En otra tienda saldrían filtros repetidos.",
        "Usar siempre las mismas palabras: «Talla», «Color», «Tono», «Tamaño».",
        tabla([(i, " · ".join(m)) for i, m in letras.items()], "Error de escritura"))

    portadas = C.defaultdict(list)
    for p in P:
        for r in p["imagenes"]:
            if r.get("archivo") == p["imagen_portada"]:
                portadas[r["sha256"]].append(p["producto_id"])
                break
    iguales = [v for v in portadas.values() if len(v) > 1]
    add("ordenar", "Misma foto principal en productos distintos", f"{len(iguales)} parejas",
        "El comprador puede creer que son el mismo producto.", "Revisar si es correcto. Si no, cambiar la foto.",
        tabla([(i, "Igual que el producto " + ", ".join(str(x) for x in g if x != i)) for g in iguales for i in g]))

    pocas = [(p["producto_id"], plural(p["num_imagenes"], "foto", "fotos")) for p in P if p["num_imagenes"] <= 2]
    chicas = []
    for p in P:
        r = next((r for r in p["imagenes"] if r.get("archivo") == p["imagen_portada"]), None)
        if r and min(r["ancho"], r["alto"]) < 500:
            chicas.append((p["producto_id"], f"Foto principal pequeña: {r['ancho']} × {r['alto']} puntos"))
    add("ordenar", "Pocas fotos o fotos pequeñas", f"{len(pocas)} con 1 o 2 fotos y {len(chicas)} con foto pequeña",
        "Se venden peor y se ven borrosas al ampliarlas.", "Agregar fotos y usar fotos de al menos 800 × 800.",
        tabla(pocas + chicas))

    variables = sum(p["tipo"] == "VARIABLE" for p in P)
    add("ordenar", "Las fotos no dicen de qué color son", f"{variables} productos con tallas o colores",
        "Al elegir un color, la tienda no sabe qué foto mostrar.",
        "Indicar qué foto corresponde a cada color, o poner el color en el nombre del archivo.")
    orden_nivel = {"urgente": 0, "importante": 1, "ordenar": 2}
    return sorted(out, key=lambda c: orden_nivel[c[0]])


ESTILO = """
:root{--papel:#f6f7f9;--hoja:#ffffff;--tinta:#16202e;--gris:#556274;--linea:#d9dee6;--rojo:#b3261e;--ambar:#8a5a00;--azul:#1d4f91;--verde:#13703f;--rojo-f:#fdeceb;--ambar-f:#fff3d6;--azul-f:#e8f0fb;--verde-f:#e4f5ec}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--papel:#10151c;--hoja:#19212b;--tinta:#e9eef5;--gris:#a3b0c0;--linea:#2e3947;--rojo:#ff9a92;--ambar:#f5c35c;--azul:#93bdf5;--verde:#6fd6a0;--rojo-f:#3a1d1c;--ambar-f:#382a0c;--azul-f:#172a44;--verde-f:#11301f;color-scheme:dark}}
:root[data-theme="dark"]{--papel:#10151c;--hoja:#19212b;--tinta:#e9eef5;--gris:#a3b0c0;--linea:#2e3947;--rojo:#ff9a92;--ambar:#f5c35c;--azul:#93bdf5;--verde:#6fd6a0;--rojo-f:#3a1d1c;--ambar-f:#382a0c;--azul-f:#172a44;--verde-f:#11301f;color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:var(--papel);color:var(--tinta);font:16px/1.55 'Atkinson Hyperlegible',Verdana,sans-serif}
main{max-width:880px;margin:0 auto;padding-block:28px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
h1,h2,h3{font-family:'Archivo','Arial Narrow',Arial,sans-serif;line-height:1.2;text-wrap:balance}
h1{font-size:2rem;margin:0 0 4px}h2{font-size:1.4rem;margin:36px 0 12px;border-bottom:3px solid var(--tinta);padding-bottom:6px}h3{font-size:1.15rem;margin:0}
.fecha{color:var(--gris);margin:0}
.respuesta{background:var(--verde-f);border:2px solid var(--verde);border-radius:8px;padding:16px;margin-top:18px;font-size:1.1rem}
.respuesta b{color:var(--verde)}
.cifras{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:14px}
.cifras div{background:var(--hoja);border:1px solid var(--linea);border-radius:8px;padding:12px;text-align:center}
.cifras strong{display:block;font:700 1.7rem 'Archivo',Arial,sans-serif}
@media (max-width:560px){.cifras{grid-template-columns:repeat(2,1fr)}}
.rueda{overflow-x:auto}
table{border-collapse:collapse;width:100%;background:var(--hoja);font-size:.88rem}
th,td{border:1px solid var(--linea);padding:7px 9px;text-align:left;vertical-align:middle}
th{background:var(--papel)}
td.foto{width:76px;padding:4px}td.foto img{width:66px;height:66px;object-fit:contain;background:#fff;display:block}
td.id{font-variant-numeric:tabular-nums;font-weight:700;white-space:nowrap}
.sinfoto{color:var(--gris);font-size:.75rem}
.chip{display:inline-block;border-radius:4px;padding:1px 8px;font-weight:700;font-size:.8rem;white-space:nowrap}
.urgente{color:var(--rojo);background:var(--rojo-f)}.importante{color:var(--ambar);background:var(--ambar-f)}.ordenar{color:var(--azul);background:var(--azul-f)}
.si{color:var(--verde);background:var(--verde-f)}.parte{color:var(--ambar);background:var(--ambar-f)}.no{color:var(--rojo);background:var(--rojo-f)}
.caso{margin:0 0 26px}
.caso header{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:6px}
.caso .cuantos{color:var(--gris)}
.caso p{margin:4px 0 8px}
.columnas{columns:2 300px;font-size:.84rem;padding-left:18px;margin:6px 0}
.columnas li{break-inside:avoid}
.aviso{background:var(--hoja);border:1px solid var(--linea);border-radius:8px;padding:14px}
@media print{
 :root,:root:not([data-theme="light"]){--papel:#fff;--hoja:#fff;--tinta:#16202e;--gris:#556274;--linea:#c9d0da;--rojo:#b3261e;--ambar:#8a5a00;--azul:#1d4f91;--verde:#13703f;--rojo-f:#fdeceb;--ambar-f:#fff3d6;--azul-f:#e8f0fb;--verde-f:#e4f5ec;color-scheme:light}
 @page{size:Letter;margin:13mm}
 *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
 body{font-size:11.5pt}main{max-width:none;padding:0}
 .cifras{grid-template-columns:repeat(4,1fr)}
 tr,.cifras,.respuesta,.aviso{break-inside:avoid}thead{display:table-header-group}
 h2,h3,.caso header,.caso p{break-after:avoid}
 .salto{break-before:page}
}
"""

NIVEL = {"urgente": "Urgente", "importante": "Importante", "ordenar": "Ordenar"}


def cuerpo():
    casos = hallazgos()
    galeria = [r for p in P for r in p["imagenes"] if r["origen"] == "galeria"]
    fotos_ok = sum(r["estado"] == "OK" for r in galeria)
    con_sku = sum(bool(p["sku"]) for p in P)
    con_cat = sum(bool(p["categorias"]) for p in P)
    n = len(P)
    garantias = sum(len(p["garantias"]) for p in P)
    contacto = sum(i["tipo"] == "Descripción con contacto del proveedor" for i in D["incidencias"])

    tenemos = [
        ("si", "Sí", "Productos que se pueden ver", f"{n} de {n}"),
        ("si", "Sí", "Fotos de los productos",
         f"{miles(fotos_ok)} de {miles(len(galeria))}. Las {len(galeria) - fotos_ok} que faltan están dañadas en Dropi"),
        ("si", "Sí", "Descripciones y características", f"{sum(bool(p['descripcion_texto']) for p in P)} de {n}"),
        ("si", "Sí", "Tallas, colores, tonos y modelos", f"{R['total_variantes']} combinaciones, cada una con precio y cantidad"),
        ("si", "Sí", "Precios y existencias", f"{miles(R['total_unidades'])} unidades"),
        ("si", "Sí", "Garantías", f"{garantias} (muchas mal escritas)"),
        ("parte", "Falta algo", "Código del producto (SKU)", f"{con_sku} de {n}. Los otros no lo tienen"),
        ("parte", "Falta algo", "Categoría", f"{con_cat} de {n}"),
        ("parte", "Revisar", "Peso y medidas", "Están guardados, pero varios no parecen reales"),
        ("no", "No existe", "Marca y código de barras", "No aparecen en Dropi"),
        ("no", "No existe", "Videos o archivos extra", "Ningún producto los tiene"),
    ]
    filas = "".join(f'<tr><td><span class="chip {c}">{e}</span></td><td>{escape(q)}</td><td>{escape(d)}</td></tr>'
                    for c, e, q, d in tenemos)
    resumen = "".join(
        f'<tr><td class="id">{k}</td><td><span class="chip {nv}">{NIVEL[nv]}</span></td>'
        f"<td>{escape(t)}</td><td>{escape(c)}</td></tr>" for k, (nv, t, c, *_) in enumerate(casos, 1))
    detalle = "".join(
        f'<section class="caso"><header><span class="chip {nv}">{NIVEL[nv]}</span><h3>{k}. {escape(t)}</h3>'
        f'<span class="cuantos">{escape(c)}</span></header><p><b>Qué pasa:</b> {escape(pasa)}</p>'
        f"<p><b>Qué hacer:</b> {escape(hacer)}</p>{det}</section>"
        for k, (nv, t, c, pasa, hacer, det) in enumerate(casos, 1))

    return f"""<main>
<h1>Revisión del catálogo Tommalo en Dropi Panamá</h1>
<p class="fecha">Datos tomados el 25 de noviembre de 2026, entre las 8:15 y las 8:35 p. m. Las cantidades cambian con cada venta.</p>
<div class="respuesta"><b>Sí, se guardó todo lo que Dropi muestra de los {n} productos que se pueden ver:</b> fotos, descripciones, tallas, colores, precios, cantidades y garantías. Lo que falta es porque no está en Dropi o está dañado allí.</div>
<div class="cifras"><div><strong>{n}</strong>productos</div><div><strong>{R['total_variantes']}</strong>tallas y colores</div><div><strong>{miles(fotos_ok)}</strong>fotos</div><div><strong>{miles(R['total_unidades'])}</strong>unidades</div></div>

<h2>Qué tenemos y qué no</h2>
<div class="rueda"><table><thead><tr><th>¿Está?</th><th>Dato</th><th>Cuánto</th></tr></thead><tbody>{filas}</tbody></table></div>

<h2>¿Sirve para la tienda nueva en Odoo?</h2>
<div class="aviso"><p><b>Sí, ya está preparado el paquete para Odoo</b> con los productos, tallas, colores, fotos, descripciones y precios. <b>Falta probarlo</b> cuando la tienda nueva exista.</p>
<p>Antes de publicar en otra tienda hay que revisar {contacto} productos cuya descripción trae teléfono o correo.</p></div>

<h2>Una duda para revisar: el perfil dice {R['plataforma_total_mensual']}</h2>
<div class="aviso"><p>El perfil en Dropi muestra {R['plataforma_total_mensual']} productos, pero la lista termina en <b>{n}</b>. Dropi no explica qué cuenta ese número. <b>Revisen en su panel</b> si tienen productos apagados u ocultos, o pregunten a soporte de Dropi.</p></div>

<h2 class="salto">Qué hay que corregir</h2>
<p><span class="chip urgente">Urgente</span> afecta dinero o clientes. <span class="chip importante">Importante</span> dificulta vender y ordenar. <span class="chip ordenar">Ordenar</span> mejora la presentación.</p>
<div class="rueda"><table><thead><tr><th>Nº</th><th>Nivel</th><th>Problema</th><th>Cuántos</th></tr></thead><tbody>{resumen}</tbody></table></div>

<h2 class="salto">Detalle de cada problema</h2>
<p>El número <b>ID</b> sirve para encontrar el producto en Dropi.</p>
{detalle}
</main>"""


def main():
    cabeza = ('<title>Revisión catálogo Tommalo</title>\n<meta name="claude:viewport-fit-sides" content="cover">\n'
              '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wght@700&'
              'family=Atkinson+Hyperlegible:wght@400;700&display=swap">\n' f"<style>{ESTILO}</style>\n")
    contenido = cuerpo()
    completo = ('<!doctype html>\n<html lang="es" data-theme="light">\n<head>\n<meta charset="utf-8">\n'
                '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
                f"{cabeza}</head>\n<body>\n{contenido}\n</body>\n</html>\n")
    (SALIDA / "REPORTE_PARA_JEFES.html").write_text(completo, encoding="utf-8")
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(cabeza + contenido, encoding="utf-8")
    for k, (nivel, titulo, cuantos, *_) in enumerate(hallazgos(), 1):
        print(k, nivel, "|", titulo, "|", cuantos)
    print("KB", len(completo) // 1024)


if __name__ == "__main__":
    main()
