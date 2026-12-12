"""Descarga las imágenes del catálogo en resolución original y genera el manifiesto.

Fuentes: galería de cada ficha (urlS3) e imágenes incrustadas en base64 en las
descripciones. Es reanudable: un archivo ya descargado y legible no se repite.
"""
import base64
import hashlib
import io
import json
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

from comun import CDN, DIR_IMG, MANIFIESTO, SALIDA, cargar_crudo, carpetas_por_producto, fichas

INTENTOS = 5
HILOS = 6
RE_DATA = re.compile(r"data:image/([a-zA-Z+.-]+);base64,([A-Za-z0-9+/=\s]+)")


def inspeccionar(datos):
    """Devuelve (formato, ancho, alto) o lanza excepción si no es una imagen legible."""
    if not datos:
        raise ValueError("archivo vacío")
    with Image.open(io.BytesIO(datos)) as im:
        formato, (ancho, alto) = im.format, im.size
        im.verify()
    with Image.open(io.BytesIO(datos)) as im:
        im.load()  # detecta archivos truncados que verify() deja pasar
    return formato, ancho, alto


def bajar(url, destino):
    if destino.exists():
        try:
            datos = destino.read_bytes()
            inspeccionar(datos)
            return datos, None
        except Exception:
            pass
    error = None
    for intento in range(INTENTOS):
        try:
            peticion = urllib.request.Request(url, headers={"User-Agent": "catalog-export/1.0"})
            with urllib.request.urlopen(peticion, timeout=60) as r:
                datos = r.read()
                esperado = r.headers.get("Content-Length")
            if esperado and int(esperado) != len(datos):
                raise ValueError(f"descarga truncada {len(datos)}/{esperado}")
            return datos, None
        except Exception as e:  # se reintenta con espera creciente
            error = f"{type(e).__name__}: {e}"
            if getattr(e, "code", None) in (403, 404):
                break
            time.sleep(1.5 * 2 ** intento)
    return None, error


def main():
    productos = fichas(cargar_crudo())
    carpetas = carpetas_por_producto(productos)

    referencias, por_url = [], {}
    for p in productos:
        carpeta = carpetas[p["id"]]
        usados = set()
        galeria = sorted(p.get("gallery") or [], key=lambda g: (not g.get("main"), g["id"]))
        principal_asignada = False
        for orden, g in enumerate(galeria, 1):
            clave = g.get("urlS3") or g.get("url")
            if not clave:
                referencias.append({"producto_id": p["id"], "gallery_id": g["id"], "estado": "sin URL"})
                continue
            url = clave if clave.startswith("http") else CDN + urllib.parse.quote(clave, safe="/()")
            original = clave.rsplit("/", 1)[-1]
            tronco, punto, ext = original.rpartition(".")
            if not punto:
                tronco, ext = original, ""
            # se recorta solo el tronco: la extensión original se conserva siempre
            tronco = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", tronco)[:90]
            nombre = tronco + (f".{ext}" if ext else "")
            if nombre.lower() in usados:
                nombre = f"{g['id']}_{nombre}"
            usados.add(nombre.lower())
            es_principal = bool(g.get("main")) and not principal_asignada
            principal_asignada = principal_asignada or es_principal
            ref = {
                "producto_id": p["id"], "sku": p.get("sku"), "producto": p["name"],
                "variante_id": g.get("variation_id"), "gallery_id": g["id"], "orden": orden,
                "rol": "principal" if es_principal else "galeria", "origen": "galeria",
                "url_origen": url, "_destino": DIR_IMG / carpeta / nombre,
            }
            referencias.append(ref)
            por_url.setdefault(url, []).append(ref)

        n = 0
        for campo in ("description", "dropi_app_description"):
            for m in RE_DATA.finditer(p.get(campo) or ""):
                n += 1
                ext = {"jpeg": "jpg", "svg+xml": "svg"}.get(m.group(1).lower(), m.group(1).lower())
                referencias.append({
                    "producto_id": p["id"], "sku": p.get("sku"), "producto": p["name"],
                    "variante_id": None, "gallery_id": None, "orden": n, "rol": "descripcion",
                    "origen": f"incrustada en {campo} (base64)", "url_origen": None,
                    "_destino": DIR_IMG / carpeta / f"descripcion-{n:02d}.{ext}", "_b64": m.group(2),
                })

    print(f"referencias: {len(referencias)} | URLs únicas: {len(por_url)}", flush=True)
    resultados = {}
    with ThreadPoolExecutor(max_workers=HILOS) as ex:
        futuros = {url: ex.submit(bajar, url, refs[0]["_destino"]) for url, refs in por_url.items()}
        for i, (url, fut) in enumerate(futuros.items(), 1):
            resultados[url] = fut.result()
            if i % 100 == 0:
                print(f"  {i}/{len(futuros)}", flush=True)

    # Escritura secuencial: un mismo contenido (sha256) se guarda una sola vez.
    por_hash = {}
    for ref in referencias:
        destino = ref.pop("_destino", None)
        b64 = ref.pop("_b64", None)
        if destino is None:
            continue
        if b64 is not None:
            try:
                datos, error = base64.b64decode(re.sub(r"\s", "", b64)), None
            except Exception as e:
                datos, error = None, f"base64 inválido: {e}"
        else:
            datos, error = resultados[ref["url_origen"]]
        if datos is not None:
            try:
                formato, ancho, alto = inspeccionar(datos)
            except Exception as e:
                datos, error = None, f"imagen ilegible: {e}"
        if datos is None:
            ref.update(estado="ERROR", error=error, archivo=None)
            continue
        huella = hashlib.sha256(datos).hexdigest()
        if huella in por_hash:
            ruta = por_hash[huella]
            ref["duplicada_de_archivo_existente"] = True
        else:
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(datos)
            ruta = por_hash[huella] = destino
            ref["duplicada_de_archivo_existente"] = False
        ref.update(estado="OK", archivo=ruta.relative_to(SALIDA).as_posix(), bytes=len(datos),
                   formato=formato, ancho=ancho, alto=alto, sha256=huella)

    MANIFIESTO.write_text(json.dumps(referencias, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = [r for r in referencias if r.get("estado") == "OK"]
    print(f"OK: {len(ok)} referencias | archivos únicos: {len(por_hash)} | "
          f"errores: {len(referencias) - len(ok)}")
    for r in referencias:
        if r.get("estado") != "OK":
            print("  ERROR", r["producto_id"], r.get("url_origen"), r.get("error") or r.get("estado"))


if __name__ == "__main__":
    main()
