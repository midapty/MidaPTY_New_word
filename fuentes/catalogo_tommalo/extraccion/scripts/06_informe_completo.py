"""Informe completo (HTML para imprimir a PDF) con hallazgos, cálculos, todos los productos y todas las fotos."""
import base64
import collections as C
import io
import json
from html import escape

from PIL import Image

from comun import SALIDA

D = json.loads((SALIDA / "CATALOGO_COMPLETO.json").read_text(encoding="utf-8"))
P, R, INC = D["productos"], D["metadatos"], D["incidencias"]
ID = {p["producto_id"]: p for p in P}


def usd(v):
    return "—" if v is None else f"-${-v:,.2f}" if v < 0 else f"${v:,.2f}"


def num(v):
    return "—" if v is None else f"{v:,.0f}"


def pct(v):
    return "—" if v is None else f"{v:.1f}%"


def rango(a, b, f):
    return f(a) if a == b else f"{f(a)} a {f(b)}"


def corto(s, n):
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 1] + "…"


# ---------------------------------------------------------------- base de cálculo
UNIDADES = []  # una fila por variante o producto simple
for p in P:
    for v in p["variantes"] or [None]:
        u = v or p
        q = v["stock"] if v else p["stock_total"]
        c, s = u["costo_proveedor"], u["precio_sugerido"]
        UNIDADES.append({"p": p, "v": v, "q": q, "c": c, "s": s, "g": s - c, "m": u["margen_pct"], "r": u["recargo_pct"],
                         "vc": q * c, "vs": q * s, "vg": q * (s - c)})


def suma(filas):
    t = {k: sum(f[k] for f in filas) for k in ("q", "vc", "vs", "vg")}
    t["m"] = t["vg"] / t["vs"] * 100 if t["vs"] else None
    return t


TOTAL = suma(UNIDADES)
assert TOTAL["q"] == R["total_unidades"]
assert abs(TOTAL["vs"] - R["valor_potencial_venta"]) < 0.05 and abs(TOTAL["vc"] - R["costo_potencial_inventario"]) < 0.05
assert abs(TOTAL["vg"] - R["ganancia_bruta_potencial"]) < 0.05

POR_PRODUCTO = {p["producto_id"]: suma([u for u in UNIDADES if u["p"] is p]) for p in P}


def tabla(cabeza, filas, clase="", derecha=()):
    th = "".join(f'<th class="{"n" if i in derecha else ""}">{escape(str(c))}</th>' for i, c in enumerate(cabeza))
    tr = "".join("<tr>" + "".join(
        f'<td class="{"n" if i in derecha else ""}">{c if isinstance(c, Html) else escape(str(c))}</td>'
        for i, c in enumerate(f)) + "</tr>" for f in filas)
    return f'<table class="{clase}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'


class Html(str):
    pass


def incid(*tipos):
    return [i for i in INC if i["tipo"] in tipos]


def ids_de(tipo):
    return sorted({i["producto_id"] for i in incid(tipo) if i["producto_id"]})


_mini = {}


def miniatura(ruta, lado=150):
    if (ruta, lado) not in _mini:
        with Image.open(SALIDA / ruta) as im:
            im = im.convert("RGB")
            im.thumbnail((lado, lado))
            b = io.BytesIO()
            im.save(b, "JPEG", quality=62)
        _mini[(ruta, lado)] = "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
    return _mini[(ruta, lado)]


def fotos_de(p):
    return list(dict.fromkeys(r["archivo"] for r in p["imagenes"] if r["estado"] == "OK" and r["rol"] != "icono_descripcion"))


# ---------------------------------------------------------------- secciones
def s_resumen():
    urg = [("10135", "2 variantes «Paquete x2» con costo $15.00 y precio sugerido $8.00",
            "Pierde $7.00 por unidad vendida"),
           ("11806", "1 variante (verde 2XL) con costo $1.00; las otras 19 cuestan $11.00", "Probable error de costo"),
           ("11046", "Una foto de la galería es un cuadro negro", "Cambiar foto"),
           ("5557, 9141", "3 fotos no abren (error 403), incluida la principal", "Volver a subir"),
           (f"{len(ids_de('Stock negativo en una bodega'))} productos", "Existencias negativas en la bodega 115", "Ajustar inventario"),
           ("20 productos", "La garantía marca 10 días y su texto dice otro plazo", "Unificar plazo")]
    kpis = [("Productos visibles", num(R["total_productos"])), ("Variantes", num(R["total_variantes"])),
            ("Unidades", num(TOTAL["q"])), ("Fotos de producto", num(sum(len(fotos_de(p)) for p in P))),
            ("Inventario a costo", usd(TOTAL["vc"])), ("Inventario a precio sugerido", usd(TOTAL["vs"])),
            ("Ganancia bruta potencial", usd(TOTAL["vg"])), ("Margen ponderado", pct(TOTAL["m"]))]
    k = "".join(f"<div><strong>{v}</strong>{escape(t)}</div>" for t, v in kpis)
    sev = C.Counter(i["severidad"] for i in INC)
    return f"""<h2 id="s1">1. Resumen</h2>
<div class="kpis">{k}</div>
<p class="nota">La ganancia bruta supone vender todas las unidades al precio sugerido. No descuenta impuestos, envíos, comisiones, publicidad ni devoluciones.</p>
<h3>Lo urgente</h3>{tabla(["Producto", "Qué pasa", "Consecuencia o acción"], urg)}
<h3>Cantidad de observaciones registradas</h3>
{tabla(["Nivel", "Observaciones", "Qué significa"], [("Error", sev["Error"], "Dato incorrecto o archivo que falla"), ("Advertencia", sev["Advertencia"], "Revisar antes de vender o publicar"), ("Info", sev["Info"], "Particularidad que conviene saber")], derecha=(1,))}
<p>Una observación es un hallazgo en un producto o variante; un producto puede tener varias.</p>"""


def s_alcance():
    return f"""<h2 id="s2">2. Alcance y forma de calcular</h2>
<div class="dos"><div>
<h3>De dónde salen los datos</h3><ul>
<li>Cuenta de dropshipper en Dropi Panamá, proveedor TOMMALO-PANAMA (ID 3711), bodega Ciudad de Panamá.</li>
<li>Fichas y precios: 25-nov-2026, 20:15 a 20:20. Garantías: 20:30 a 20:33. Revisión de fotos y textos: 26-nov-2026.</li>
<li>Se ven 183 productos. En pantalla, ordenando por «Más recientes», la lista termina en 183.</li>
<li>El perfil dice {R['plataforma_total_mensual']} y otro servicio de Dropi dice {R['plataforma_total_proveedor_v1']}. Dropi no explica qué cuentan y no se pudo comprobar. En otros tres proveedores la cifra del perfil también supera lo visible.</li>
<li>Stock y precios cambian con las ventas: este informe es una foto de ese momento.</li></ul>
</div><div>
<h3>Fórmulas</h3>
{tabla(["Indicador", "Cálculo"], [("Costo", "«Precio proveedor» de Dropi"), ("Precio", "«Precio sugerido» de Dropi"), ("Ganancia por unidad", "precio − costo"), ("Margen", "ganancia ÷ precio"), ("Recargo", "ganancia ÷ costo"), ("Valor de inventario", "unidades × costo (o × precio)"), ("Margen ponderado", "ganancia total ÷ venta total")])}
<p class="nota">Si quien evalúa es el propio proveedor, el «precio proveedor» es lo que cobra a quien revende, no su costo de compra. En productos con tallas o colores se calcula variante por variante. Moneda: USD.</p>
<p class="nota">Para recalcular con otros supuestos use el Excel INVENTARIO_COMPLETO_DROPI_PANAMA.xlsx (hojas «Precios y Rentabilidad» e «Inventario y Stock»).</p>
</div></div>"""


def grupo(titulo, clave, orden=None):
    g = C.defaultdict(list)
    for u in UNIDADES:
        g[clave(u)].append(u)
    claves = orden if orden else sorted(g, key=lambda k: -suma(g[k])["vs"])
    filas = []
    for k in claves:
        if k not in g:
            continue
        t = suma(g[k])
        filas.append((k, num(len({u["p"]["producto_id"] for u in g[k]})), num(len(g[k])), num(t["q"]), usd(t["vc"]),
                      usd(t["vs"]), usd(t["vg"]), pct(t["m"]), pct(t["vs"] / TOTAL["vs"] * 100)))
    return f"<h3>{escape(titulo)}</h3>" + tabla(
        ["Grupo", "Productos", "Variantes o simples", "Unidades", "Valor a costo", "Valor a precio", "Ganancia bruta", "Margen", "% de la venta"],
        filas, derecha=range(1, 9))


def tramo(v, cortes, formato):
    anterior = None
    for c in cortes:
        if v < c:
            return f"{formato(anterior)} a menos de {formato(c)}" if anterior is not None else f"menos de {formato(c)}"
        anterior = c
    return f"{formato(anterior)} o más"


def etiquetas(cortes, formato):
    return [f"menos de {formato(cortes[0])}"] + [f"{formato(a)} a menos de {formato(b)}" for a, b in zip(cortes, cortes[1:])] + [f"{formato(cortes[-1])} o más"]


def s_economia():
    dol, por = lambda v: f"${v:g}", lambda v: f"{v:g}%"
    cp, cm = [15, 20, 30, 40, 50], [0, 30, 40, 50, 60]
    escen = [(f"{x}% del inventario", num(TOTAL["q"] * x / 100), usd(TOTAL["vc"] * x / 100), usd(TOTAL["vs"] * x / 100),
              usd(TOTAL["vg"] * x / 100)) for x in (100, 75, 50, 25, 10)]
    sens = []
    for extra in (0, 2, 4, 6, 8, 10):
        neg = [u for u in UNIDADES if u["g"] - extra <= 0]
        g = TOTAL["vg"] - extra * TOTAL["q"]
        sens.append((usd(extra), usd(g), pct(g / TOTAL["vs"] * 100), num(len({u["p"]["producto_id"] for u in neg})), num(sum(u["q"] for u in neg))))
    return f"""<h2 id="s3">3. Evaluación económica</h2>
{grupo("Por categoría", lambda u: u["p"]["categoria"] or "Sin categoría")}
{grupo("Por tipo de producto", lambda u: "Con tallas, colores o modelos" if u["v"] else "Simple")}
{grupo("Por precio sugerido", lambda u: tramo(u["s"], cp, dol), etiquetas(cp, dol))}
{grupo("Por margen", lambda u: tramo(u["m"], cm, por), etiquetas(cm, por))}
<h3>Escenarios de venta</h3>
<p>Supone que cada producto vende la misma proporción de sus existencias.</p>
{tabla(["Se vende", "Unidades", "Costo", "Venta", "Ganancia bruta"], escen, derecha=range(1, 5))}
<h3>Sensibilidad a un gasto adicional por unidad (supuesto, no es un dato de Dropi)</h3>
<p>Muestra qué pasaría si cada unidad vendida tuviera ese gasto extra, por ejemplo envío o publicidad.</p>
{tabla(["Gasto extra por unidad", "Ganancia al vender todo", "Margen", "Productos con alguna variante sin ganancia", "Unidades sin ganancia"], sens, derecha=range(0, 5))}"""


def ranking(titulo, clave, n=15, reverse=True):
    orden = sorted(P, key=clave, reverse=reverse)[:n]
    filas = []
    for p in orden:
        t = POR_PRODUCTO[p["producto_id"]]
        filas.append((p["producto_id"], corto(p["nombre"], 52), rango(p["costo_min"], p["costo_max"], usd),
                      rango(p["sugerido_min"], p["sugerido_max"], usd), num(t["q"]), usd(t["vs"]), usd(t["vg"]), pct(t["m"])))
    return f"<h3>{escape(titulo)}</h3>" + tabla(["ID", "Producto", "Costo", "Precio", "Unid.", "Venta potencial", "Ganancia potencial", "Margen"], filas, derecha=range(2, 8))


def s_rankings():
    orden = sorted((POR_PRODUCTO[p["producto_id"]]["vs"] for p in P), reverse=True)
    conc = [(f"Los {n} productos de mayor valor", usd(sum(orden[:n])), pct(sum(orden[:n]) / TOTAL["vs"] * 100)) for n in (10, 20, 37, 50, 90)]
    m = lambda p: POR_PRODUCTO[p["producto_id"]]["m"]
    return f"""<h2 id="s4">4. Productos que más y menos pesan</h2>
<h3>Concentración del valor de venta</h3>{tabla(["Grupo", "Venta potencial", "% del total"], conc, derecha=(1, 2))}
{ranking("Mayor ganancia potencial", lambda p: POR_PRODUCTO[p["producto_id"]]["vg"], 20)}
{ranking("Mayor margen", m)}
{ranking("Menor margen", m, reverse=False)}
{ranking("Mayor ganancia por unidad", lambda p: p["ganancia_max"])}
{ranking("Menor ganancia potencial", lambda p: POR_PRODUCTO[p["producto_id"]]["vg"], reverse=False)}"""


def s_precios():
    malas = [u for u in UNIDADES if u["g"] <= 0]
    f1 = [(u["p"]["producto_id"], corto(u["p"]["nombre"], 40), u["v"]["atributos_texto"] if u["v"] else "—", usd(u["c"]), usd(u["s"]), usd(u["g"]), num(u["q"]), usd(u["vg"])) for u in malas]
    perdida = sum(u["vg"] for u in malas)
    atip = []
    for i in incid("Costo atípico entre variantes"):
        u = next(u for u in UNIDADES if u["v"] and u["v"]["variante_id"] == i["variante_id"])
        otros = max(x["c"] for x in UNIDADES if x["p"] is u["p"])
        atip.append((u["p"]["producto_id"], u["v"]["atributos_texto"], usd(u["c"]), usd(otros), usd(u["s"]), num(u["q"]), usd((otros - u["c"]) * u["q"])))
    dif = []
    for p in P:
        g = C.defaultdict(list)
        for u in UNIDADES:
            if u["p"] is p and u["v"]:
                g[(u["c"], u["s"])].append(u)
        if len(g) > 1:
            for (c, s), us in sorted(g.items(), key=lambda x: x[0][1]):
                etiquetas_ = [u["v"]["atributos_texto"] for u in us]
                dif.append((p["producto_id"], corto(p["nombre"], 36), corto(" / ".join(etiquetas_[:3]) + (f" y {len(etiquetas_) - 3} más" if len(etiquetas_) > 3 else ""), 90), usd(c), usd(s), usd(s - c), pct(us[0]["m"]), num(sum(u["q"] for u in us))))
    paquetes = []
    for pid, mapa in ((6663, {"1": 1, "2": 2, "3": 3}), (12101, {"30": 30, "60": 60, "90": 90}), (12102, {"30": 30, "60": 60, "90": 90}), (12103, {"30": 30, "3O": 30, "60": 60})):
        for u in sorted((u for u in UNIDADES if u["p"]["producto_id"] == pid), key=lambda u: u["s"]):
            texto = u["v"]["atributos_texto"]
            n = next(v for k, v in mapa.items() if f" {k} " in f" {texto.split(':', 1)[1]} ")
            paquetes.append((pid, corto(u["p"]["nombre"], 34), texto, n, usd(u["c"]), usd(u["s"]), f"${u['c'] / n:.3f}", f"${u['s'] / n:.3f}"))
    bajos = sorted((u for u in UNIDADES if 0 < u["m"] < 30), key=lambda u: u["m"])
    f5 = [(u["p"]["producto_id"], corto(u["p"]["nombre"], 44), u["v"]["atributos_texto"] if u["v"] else "—", usd(u["c"]), usd(u["s"]), usd(u["g"]), pct(u["m"]), num(u["q"])) for u in bajos]
    pares = [(6201, 6987), (11015, 12094), (7889, 7892), (7890, 7891), (8698, 11014), (9142, 9197), (6032, 6033), (11806, 11808)]
    f6 = [(i, corto(ID[i]["nombre"], 44), rango(ID[i]["costo_min"], ID[i]["costo_max"], usd), rango(ID[i]["sugerido_min"], ID[i]["sugerido_max"], usd), pct(POR_PRODUCTO[i]["m"]), num(ID[i]["stock_total"])) for par in pares for i in par]
    padres = len(incid("Precio padre de la ficha difiere de variantes"))
    ceros = sum(1 for p in P if p["tipo"] == "VARIABLE" and not p["ficha_precio_padre_costo"])
    return f"""<h2 id="s5">5. Hallazgos de precios</h2>
<h3>5.1 Precio sugerido igual o menor que el costo</h3>
{tabla(["ID", "Producto", "Variante", "Costo", "Precio", "Ganancia/u", "Unid.", "Resultado si se venden"], f1, derecha=range(3, 8))}
<p>Venderlas todas al precio sugerido restaría <b>{usd(-perdida)}</b>. Ese efecto ya está dentro de la ganancia total. Sin esas unidades, la ganancia potencial sería {usd(TOTAL['vg'] - perdida)}.</p>
<h3>5.2 Costo muy distinto al de las demás variantes</h3>
{tabla(["ID", "Variante", "Costo registrado", "Costo de las demás", "Precio", "Unid.", "Costo que faltaría si es un error"], atip, derecha=range(2, 7))}
<h3>5.3 Productos con precios distintos según la variante</h3>
{tabla(["ID", "Producto", "Variantes", "Costo", "Precio", "Ganancia/u", "Margen", "Unid."], dif, derecha=range(3, 8))}
<p>Observaciones: en 6678 los dos colores cuestan igual y se sugieren a $19.00 y $20.00. En 6663 el costo por unidad del paquete de 3 es mayor que el del paquete de 2.</p>
<h3>5.4 Precio por unidad en paquetes</h3>
{tabla(["ID", "Producto", "Presentación", "Piezas", "Costo", "Precio", "Costo por pieza", "Precio por pieza"], paquetes, derecha=range(3, 8))}
<h3>5.5 Margen positivo menor de 30%</h3>
{tabla(["ID", "Producto", "Variante", "Costo", "Precio", "Ganancia/u", "Margen", "Unid."], f5, derecha=range(3, 8))}
<h3>5.6 Productos parecidos para comparar precios</h3>
<p>Selección por nombre o fotos similares. Una diferencia no es necesariamente un error.</p>
{tabla(["ID", "Producto", "Costo", "Precio", "Margen", "Unid."], f6, "pares", derecha=range(2, 6))}
<h3>5.7 Precio general de la ficha en productos con variantes</h3>
<p>En {padres} productos con variantes el precio general de la ficha no coincide con el de sus variantes; {ceros} lo tienen en $0.00. La pantalla de Dropi muestra el precio de la variante y es el que usa este informe. Conviene no importar el precio general a otra tienda.</p>"""


def s_inventario():
    ag = C.defaultdict(list)
    for u in UNIDADES:
        if u["q"] <= 0:
            ag[u["p"]["producto_id"]].append(u["v"]["atributos_texto"] if u["v"] else "Producto")
    f1 = [(i, corto(ID[i]["nombre"], 46), len(v), " / ".join(v)) for i, v in sorted(ag.items())]
    neg = [(i["producto_id"], corto(i["producto"], 40), i["variante_id"] or "—", i["detalle"]) for i in incid("Stock negativo en una bodega")]
    bajo = sorted((p for p in P if p["stock_total"] <= 10), key=lambda p: p["stock_total"])
    f3 = [(p["producto_id"], corto(p["nombre"], 52), p["stock_total"], usd(p["sugerido_min"]), usd(POR_PRODUCTO[p["producto_id"]]["vg"])) for p in bajo]
    bandas = [("0", lambda q: q == 0), ("1 a 5", lambda q: 1 <= q <= 5), ("6 a 20", lambda q: 6 <= q <= 20), ("21 a 100", lambda q: 21 <= q <= 100), ("más de 100", lambda q: q > 100)]
    f4 = [(n, sum(f(p["stock_total"]) for p in P), sum(f(u["q"]) for u in UNIDADES)) for n, f in bandas]
    return f"""<h2 id="s6">6. Inventario</h2>
<h3>Distribución de existencias</h3>{tabla(["Unidades en existencia", "Productos", "Variantes o simples"], f4, derecha=(1, 2))}
<h3>Existencias negativas</h3>{tabla(["ID", "Producto", "ID variante", "Detalle"], neg)}
<h3>Productos con 10 unidades o menos ({len(f3)})</h3>{tabla(["ID", "Producto", "Unid.", "Precio desde", "Ganancia potencial"], f3, derecha=(2, 3, 4))}
<h3>Variantes agotadas ({sum(len(v) for v in ag.values())})</h3>{tabla(["ID", "Producto", "Cantidad", "Cuáles"], f1, derecha=(2,))}"""


def s_imagenes():
    refs = [r for p in P for r in p["imagenes"]]
    gal = [r for r in refs if r["origen"] == "galeria"]
    ok = [r for r in gal if r["estado"] == "OK"]
    arch = {r["archivo"]: r for r in refs if r["estado"] == "OK"}
    tam = C.Counter()
    for r in ok:
        m = min(r["ancho"], r["alto"])
        tam["menos de 500" if m < 500 else "500 a 799" if m < 800 else "800 a 1199" if m < 1200 else "1200 o más"] += 1
    resumen = [("Referencias de galería en Dropi", len(gal)), ("Descargadas y legibles", len(ok)), ("No abren", len(gal) - len(ok)),
               ("Fotos distintas sumando cada producto", sum(len(fotos_de(p)) for p in P)),
               ("Iconos incrustados en descripciones (no son fotos)", sum(r["rol"] == "icono_descripcion" for r in refs)),
               ("Archivos únicos guardados (incluye iconos)", len(arch)),
               ("Peso total en disco", f"{sum((SALIDA / a).stat().st_size for a in arch) / 1e6:.1f} MB"),
               ("Fotos asociadas a una talla o color", 0)]
    fmt = C.Counter(r["formato"] for r in arch.values())
    porprod = C.Counter(len(fotos_de(p)) for p in P)
    rotas = [(r["producto_id"], corto(r["producto"], 40), r.get("error", ""), Html(f'<span class="url">{escape(r["url_origen"])}</span>')) for r in gal if r["estado"] != "OK"]
    vis = [(i["severidad"], i["tipo"], i["producto_id"], corto(i["producto"], 36), i["detalle"]) for i in incid(
        "Foto en negro", "Foto repetida", "Fotos con bebés en cinturón térmico", "Código distinto en la foto",
        "Color de la variante no coincide con la foto", "Nombre no coincide con foto y descripción", "Nombre equivocado",
        "Tres bóxers comparten referencia y fotos", "Mismas fotos con precios distintos", "Fotos de antes y después")]
    comp = [(i["producto_id"], corto(i["producto"], 46), i["detalle"]) for i in incid("Imagen compartida entre productos")]
    chicas = []
    for p in P:
        r = next((r for r in p["imagenes"] if r.get("archivo") == p["imagen_portada"]), None)
        n = len(fotos_de(p))
        notas = ([f"{n} foto(s)"] if n <= 2 else []) + ([f"portada {r['ancho']}×{r['alto']}"] if r and min(r["ancho"], r["alto"]) < 500 else [])
        if notas:
            chicas.append((p["producto_id"], corto(p["nombre"], 52), ", ".join(notas)))
    return f"""<h2 id="s7">7. Imágenes extraídas</h2>
<div class="dos"><div>{tabla(["Dato", "Cantidad"], resumen, derecha=(1,))}</div>
<div>{tabla(["Tamaño del lado menor (px)", "Fotos"], [(k, tam[k]) for k in ("menos de 500", "500 a 799", "800 a 1199", "1200 o más")], derecha=(1,))}
{tabla(["Formato", "Archivos"], fmt.most_common(), derecha=(1,))}</div></div>
<h3>Fotos por producto</h3>{tabla(["Fotos"] + [str(k) for k in sorted(porprod)], [["Productos"] + [porprod[k] for k in sorted(porprod)]], derecha=range(1, len(porprod) + 1))}
<h3>Fotos que no abren</h3>{tabla(["ID", "Producto", "Error", "Dirección en Dropi"], rotas)}
<h3>Lo que se encontró al mirar las fotos</h3>{tabla(["Nivel", "Hallazgo", "ID", "Producto", "Detalle"], vis)}
<h3>Pocas fotos o portada pequeña</h3>{tabla(["ID", "Producto", "Detalle"], chicas)}
<h3>Archivos idénticos en productos distintos ({len(comp)})</h3><p>Incluye guías de tallas y gráficos informativos que se repiten a propósito.</p>{tabla(["ID", "Producto", "Con cuáles"], comp)}"""


def s_datos():
    tipos = C.defaultdict(list)
    for i in INC:
        tipos[(i["severidad"], i["tipo"])].append(i)
    orden = {"Error": 0, "Advertencia": 1, "Info": 2}
    filas = []
    for (sev, t), l in sorted(tipos.items(), key=lambda x: (orden[x[0][0]], -len(x[1]), x[0][1])):
        ids = sorted({i["producto_id"] for i in l if i["producto_id"]})
        filas.append((sev, t, len(l), len(ids), ", ".join(map(str, ids)) if ids else "Todo el catálogo"))
    salud = [(i["producto_id"], corto(i["producto"], 46), i["detalle"]) for i in incid("Afirmación de salud a revisar")]
    G = [g for p in P for g in p["garantias"]]
    calidad = C.Counter(g["calidad_texto"] for g in G)
    textos = C.Counter((g["explicacion"] or "(vacío)").strip() for g in G).most_common(15)
    nombres = [(7895, "CREATININA", "CREATINA"), (7900, "GPL", "GLP"), (3849, "PNEGRA", "PIEDRA NEGRA"), (7890, "BOXDER", "BOXER"),
               (7896, "NFLAMACION", "INFLAMACIÓN"), (11015, "PLUS SIZ", "PLUS SIZE"), (11808, "NAVIDE;A", "NAVIDEÑA"),
               (12103, "PAQUETE X 3O (letra O)", "PAQUETE X 30"), (11015, "CORAL LIGTH", "CORAL LIGHT"), (7892, "ROYALL", "ROYAL"),
               (7113, "CHESNUT / COFFE", "CHESTNUT / COFFEE")]
    medidas = C.Counter((p["largo"], p["ancho"], p["alto"]) for p in P).most_common(8)
    atrib = C.Counter(a["nombre"] for p in P for v in p["variantes"] for a in v["atributos"]).most_common()
    con_sku = sum(bool(p["sku"]) for p in P)
    complet = [("Nombre", len(P)), ("Descripción", sum(bool(p["descripcion_texto"]) for p in P)), ("Al menos una foto", sum(bool(fotos_de(p)) for p in P)),
               ("Precio y costo", sum(p["estado_calculo"] != "Pendiente de validación" for p in P)), ("Existencias", sum(p["stock_total"] is not None for p in P)),
               ("Garantías", sum(bool(p["garantias"]) for p in P)), ("Categoría", sum(bool(p["categorias"]) for p in P)), ("SKU", con_sku),
               ("Marca", 0), ("Código de barras", 0), ("Fecha de actualización", 0)]
    return f"""<h2 id="s8">8. Calidad de los datos</h2>
<h3>Qué campos están completos</h3>{tabla(["Campo", "Productos con dato", "de", "%"], [(c, n, len(P), pct(n / len(P) * 100)) for c, n in complet], derecha=(1, 2, 3))}
<h3>Todas las observaciones por tipo</h3>{tabla(["Nivel", "Tipo", "Casos", "Prod.", "ID de los productos"], filas, "ids", derecha=(2, 3))}
<h3>Promesas de salud para revisar</h3><p>Es una selección de criterio para revisión comercial o legal; no es un dictamen.</p>{tabla(["ID", "Producto", "Qué dice"], salud)}
<h3>Errores de escritura detectados</h3>{tabla(["ID", "Dice", "Sugerido"], nombres)}
<p>Además, {sum('  ' in p['nombre'] for p in P)} nombres tienen espacios dobles. La revisión de ortografía no es exhaustiva.</p>
<div class="dos"><div><h3>Calidad del texto de las {len(G)} garantías</h3>{tabla(["Calidad", "Garantías"], calidad.most_common(), derecha=(1,))}{tabla(["Texto más repetido", "Veces"], textos, derecha=(1,))}</div>
<div><h3>Medidas más repetidas (unidad no informada)</h3>{tabla(["Largo × ancho × alto", "Productos"], [(" × ".join(f"{x:g}" for x in k), n) for k, n in medidas], derecha=(1,))}
<h3>Nombres usados para los atributos</h3>{tabla(["Atributo", "Veces"], atrib, derecha=(1,))}</div></div>"""


def s_acciones():
    filas = [
        (1, "Corregir precio sugerido o costo", "10135", "Evita pérdida directa"),
        (2, "Confirmar el costo de la variante verde 2XL", "11806", "Evita entregar a $1.00"),
        (3, "Reemplazar foto negra y subir las 3 que no abren", "11046, 5557, 9141", "Galerías completas"),
        (4, "Ajustar existencias negativas", "3265, 3360", "Inventario confiable"),
        (5, "Unificar plazo y texto de las garantías", "180 productos", "Menos reclamos"),
        (6, "Corregir nombres, colores y códigos que no cuadran con la foto", "ver sección 7", "Menos devoluciones"),
        (7, "Revisar promesas de salud", "ver sección 8", "Menor riesgo en anuncios y reclamos"),
        (8, "Asignar SKU y categoría; crear códigos por variante", "34 sin SKU, 4 sin categoría, 51 genéricos", "Control e importación"),
        (9, "Medir y pesar productos", "todo el catálogo", "Cálculo de envíos"),
        (10, "Unificar «Talla», «Color», «Tono», «Tamaño» y asociar fotos a colores", "68 productos con variantes", "Tienda ordenada"),
        (11, "Quitar teléfono y correo del proveedor si se publica en otra tienda", f"{len(ids_de('Descripción con contacto del proveedor'))} productos", "Contacto correcto"),
    ]
    return f'<h2 id="s9">9. Orden sugerido para corregir</h2>{tabla(["Orden", "Acción", "Productos", "Para qué"], filas, derecha=(0,))}'


def marcas(pid):
    l = [i for i in INC if i["producto_id"] == pid and i["severidad"] != "Info"]
    return C.Counter(i["severidad"] for i in l)


def a_productos():
    filas = []
    for p in sorted(P, key=lambda p: p["producto_id"]):
        i = p["producto_id"]
        t, m = POR_PRODUCTO[i], marcas(i)
        filas.append((i, p["sku"] or "—", corto(p["nombre"], 46), p["categoria"] or "—", p["num_variantes"] or "—", num(t["q"]),
                      rango(p["costo_min"], p["costo_max"], usd), rango(p["sugerido_min"], p["sugerido_max"], usd),
                      rango(p["ganancia_min"], p["ganancia_max"], usd), rango(p["margen_min_pct"], p["margen_max_pct"], pct),
                      rango(p["recargo_min_pct"], p["recargo_max_pct"], pct), usd(t["vc"]), usd(t["vs"]), usd(t["vg"]),
                      f"{m['Error']}/{m['Advertencia']}"))
    filas.append(("", "", "TOTAL", "", sum(p["num_variantes"] for p in P), num(TOTAL["q"]), "", "", "", pct(TOTAL["m"]), "",
                  usd(TOTAL["vc"]), usd(TOTAL["vs"]), usd(TOTAL["vg"]), ""))
    return '<h2 id="aA">Anexo A. Los 183 productos con sus cálculos</h2><p>«Obs.» = errores / advertencias.</p>' + tabla(
        ["ID", "SKU", "Producto", "Categ.", "Var.", "Unid.", "Costo", "Precio", "Ganancia/u", "Margen", "Recargo", "Valor costo", "Valor venta", "Ganancia pot.", "Obs."],
        filas, "denso total", derecha=range(4, 15))


def a_variantes():
    filas = []
    for u in UNIDADES:
        v = u["v"]
        if v:
            filas.append((u["p"]["producto_id"], v["variante_id"], corto(u["p"]["nombre"], 36), corto(v["atributos_texto"], 52), v["sku_variante"] or "—",
                          usd(u["c"]), usd(u["s"]), usd(u["g"]), pct(u["m"]), num(u["q"]), usd(u["vs"]), usd(u["vg"])))
    t = suma([u for u in UNIDADES if u["v"]])
    filas.append(("", "", "TOTAL VARIANTES", "", "", "", "", "", pct(t["m"]), num(t["q"]), usd(t["vs"]), usd(t["vg"])))
    return f'<h2 id="aB">Anexo B. Las {len(filas) - 1} variantes</h2>' + tabla(
        ["ID prod.", "ID var.", "Producto", "Talla, color o modelo", "SKU", "Costo", "Precio", "Ganancia/u", "Margen", "Unid.", "Valor venta", "Ganancia pot."],
        filas, "denso total", derecha=range(5, 12))


def a_fotos():
    bloques = []
    for p in sorted(P, key=lambda p: p["producto_id"]):
        i = p["producto_id"]
        t = POR_PRODUCTO[i]
        figs = "".join(f'<figure><img src="{miniatura(a)}" alt=""><figcaption>{n}</figcaption></figure>' for n, a in enumerate(fotos_de(p), 1))
        figs += "".join('<figure class="mala"><div>No abre</div><figcaption>—</figcaption></figure>' for r in p["imagenes"] if r["estado"] != "OK" and r["origen"] == "galeria")
        obs = list(dict.fromkeys(f"{x['tipo']}" for x in INC if x["producto_id"] == i and x["severidad"] != "Info"))
        bloques.append(f"""<section class="ficha"><div class="cab"><h4>{i} · {escape(' '.join(p['nombre'].split()))}</h4>
<p>SKU {escape(p['sku'] or 'no tiene')} · {escape(p['categoria'] or 'sin categoría')} · costo {rango(p['costo_min'], p['costo_max'], usd)} · precio {rango(p['sugerido_min'], p['sugerido_max'], usd)} · margen {rango(p['margen_min_pct'], p['margen_max_pct'], pct)} · {num(t['q'])} unidades · {str(p['num_variantes']) + ' variantes' if p['num_variantes'] else 'producto simple'} · {len(fotos_de(p))} fotos</p>
{f'<p class="obs">Revisar: {escape("; ".join(obs))}</p>' if obs else ''}</div><div class="tira">{figs}</div></section>""")
    return '<h2 id="aC">Anexo C. Todas las fotos, producto por producto</h2><p>El número bajo cada foto es su orden en la galería. Los originales en tamaño completo están en la carpeta IMAGENES_CATALOGO_DROPI_PANAMA.</p>' + "".join(bloques)


def a_garantias():
    tipos = ["Producto incompleto", "Mal funcionamiento", "Producto roto", "Producto diferente"]
    filas = []
    for p in sorted(P, key=lambda p: p["producto_id"]):
        g = {x["tipo"]: (x["explicacion"] or "(vacío)") for x in p["garantias"]}
        filas.append([p["producto_id"], corto(p["nombre"], 40)] + [corto(g.get(t, "NO EXISTE"), 70) for t in tipos])
    return '<h2 id="aD">Anexo D. Texto de las garantías</h2><p>Plazo marcado en todas: 10 días.</p>' + tabla(["ID", "Producto"] + tipos, filas, "denso")


ESTILO = """
@page{size:Letter landscape;margin:11mm 10mm 13mm;@bottom-left{content:"Catálogo TOMMALO-PANAMA · Dropi Panamá · datos del 25-nov-2026";font:7.5pt Arial;color:#5a6473}@bottom-right{content:"Página " counter(page) " de " counter(pages);font:7.5pt Arial;color:#5a6473}}
*{box-sizing:border-box;-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{margin:0;font:9pt/1.4 Arial,Helvetica,sans-serif;color:#16202e;background:#fff}
h1{font-size:26pt;margin:0 0 6pt;color:#1f3864}
h2{font-size:15pt;color:#fff;background:#1f3864;padding:6pt 9pt;margin:0 0 9pt;break-before:page;break-after:avoid}
h3{font-size:11pt;color:#1f3864;margin:11pt 0 4pt;break-after:avoid}
h4{font-size:9.5pt;margin:0}
p{margin:3pt 0 6pt}ul{margin:3pt 0;padding-left:14pt}
table{width:100%;border-collapse:collapse;margin:0 0 7pt;font-size:8.2pt}
th,td{border:.5pt solid #c3cbd8;padding:2.5pt 4pt;text-align:left;vertical-align:top}
th{background:#e6ebf4}thead{display:table-header-group}tr{break-inside:avoid}
tbody tr:nth-child(even){background:#f6f8fb}
.n{text-align:right;font-variant-numeric:tabular-nums}
td.n{white-space:nowrap}
table.denso{font-size:6.6pt}table.denso th,table.denso td{padding:1.5pt 2.5pt}
table.denso td.n{white-space:normal}
table.total tbody tr:last-child{font-weight:700;background:#e6ebf4}
table.ids td:last-child{font-size:7pt}
table.pares tbody tr:nth-child(4n+1),table.pares tbody tr:nth-child(4n+2){background:#fff}
table.pares tbody tr:nth-child(4n+3),table.pares tbody tr:nth-child(4n){background:#edf1f8}
.url{font-size:6.5pt;word-break:break-all}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:7pt;margin-bottom:6pt}
.kpis div{border:1pt solid #1f3864;border-radius:4pt;padding:7pt;text-align:center}
.kpis strong{display:block;font-size:17pt;color:#1f3864}
.nota{color:#5a6473;font-size:8pt}
.dos{display:grid;grid-template-columns:1fr 1fr;gap:14pt;align-items:start}
.portada{height:180mm;display:flex;flex-direction:column;justify-content:center}
.indice{columns:2;font-size:11pt;margin-top:18pt}.indice a{color:#16202e;text-decoration:none;display:block;padding:2.5pt 0}
.ficha{border-top:1pt solid #1f3864;padding:5pt 0 3pt}
.cab{break-inside:avoid;break-after:avoid}.cab p{margin:1pt 0 3pt;font-size:7.8pt}
.obs{color:#9a2a00;font-weight:700}
.tira{display:grid;grid-template-columns:repeat(10,1fr);gap:3pt}
figure{margin:0;break-inside:avoid;text-align:center}
figure img,figure div{width:100%;aspect-ratio:1;object-fit:contain;border:.5pt solid #c3cbd8;background:#fff}
figure div{display:flex;align-items:center;justify-content:center;color:#9a2a00;font-weight:700}
figcaption{font-size:6.5pt;color:#5a6473}
"""


def main():
    indice = [("s1", "1. Resumen"), ("s2", "2. Alcance y forma de calcular"), ("s3", "3. Evaluación económica"),
              ("s4", "4. Productos que más y menos pesan"), ("s5", "5. Hallazgos de precios"), ("s6", "6. Inventario"),
              ("s7", "7. Imágenes extraídas"), ("s8", "8. Calidad de los datos"), ("s9", "9. Orden sugerido para corregir"),
              ("aA", "Anexo A. Los 183 productos con cálculos"), ("aB", "Anexo B. Las 598 variantes"),
              ("aC", "Anexo C. Todas las fotos"), ("aD", "Anexo D. Garantías")]
    portada = f"""<div class="portada"><h1>Informe completo del catálogo<br>TOMMALO-PANAMA en Dropi</h1>
<p style="font-size:13pt">Hallazgos, precios, rentabilidad, inventario, productos e imágenes · para evaluación y cálculos</p>
<p>Datos tomados el 25 de noviembre de 2026 · Informe del 26 de noviembre de 2026 · Cifras en dólares (USD)</p>
<div class="indice">{''.join(f'<a href="#{i}">{t}</a>' for i, t in indice)}</div></div>"""
    cuerpo = portada + "".join(f() for f in (s_resumen, s_alcance, s_economia, s_rankings, s_precios, s_inventario,
                                             s_imagenes, s_datos, s_acciones, a_productos, a_variantes, a_fotos, a_garantias))
    html = (f'<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Informe completo catálogo Tommalo</title>'
            f"<style>{ESTILO}</style></head><body>{cuerpo}</body></html>")
    (SALIDA / "INFORME_COMPLETO_CATALOGO.html").write_text(html, encoding="utf-8")
    print("productos", len(P), "| variantes", sum(1 for u in UNIDADES if u["v"]), "| miniaturas", len(_mini),
          "| unidades", TOTAL["q"], "| venta", round(TOTAL["vs"], 2), "| costo", round(TOTAL["vc"], 2),
          "| ganancia", round(TOTAL["vg"], 2), "| margen", round(TOTAL["m"], 2), "| MB", round(len(html) / 1e6, 1))


if __name__ == "__main__":
    main()
