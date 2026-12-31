"""Íconos de la pantalla de inicio y favicon, hechos del MONOGRAMA de la marca: python scripts/iconos_de_la_marca.py

Pedido de la dueña (2026-10-22): «el ícono que se crea cuando se guarda la página o panel administrativo en los
celulares en pantallas de inicio debe ser estrictamente el logo». Con la marca de MidaPTY el logo completo es una
palabra ancha («Mida» + «PTY», 568 × 128): en un cuadrado salía diminuto. Por eso los íconos salen del MONOGRAMA (la «M»
dorada con destello, ``addons/dcasa_base/static/img/monograma.svg``), puesto sobre el azul marino de la marca
(``#0F1E3D``), como el favicon aprobado (``marca/favicon.svg``). El logo completo (``logo.png``) sigue siendo el de la
empresa, el sitio y los correos.

La fuente es el SVG: se dibuja con cairosvg (``pip install cairosvg``) y se deja también ``monograma.png`` (1024 px,
fondo transparente) para quien solo tenga Pillow (las pruebas). Todos son el monograma entero, centrado y sin recortar:

* ``logo-192.png`` y ``logo-512.png``: cuadrado azul marino de esquinas redondas y fondo transparente en las esquinas
  (manifiesto «any», favicon del panel).
* ``logo-maskable-192.png`` y ``logo-maskable-512.png``: azul marino a pleno cuadro y el monograma dentro de la zona
  segura (el círculo del 80 %), para que Android lo recorte en círculo o en gota sin cortarle nada.
* ``apple-touch-icon.png`` (180 × 180): azul marino a pleno cuadro, sin transparencia (el iPhone pinta de negro lo
  transparente; él mismo redondea las esquinas).
* ``insignia-96.png``: el monograma en blanco sobre transparente, para la barra de avisos de Android.
* ``addons/website_dcasa/static/src/img/favicon.png``: el mismo de 512 «any», del que Odoo saca el favicon del sitio.

La cabecera del sitio y la del pago muestran ``logo-principal.svg`` directamente (website_dcasa/static/src/img/).
Si cambia el monograma, se vuelve a correr y se suben las imágenes nuevas.
"""
import io
import math
from pathlib import Path

from PIL import Image, ImageDraw

RAIZ = Path(__file__).resolve().parent.parent
MONOGRAMA_SVG = RAIZ / 'addons/dcasa_base/static/img/monograma.svg'
MONOGRAMA = RAIZ / 'addons/dcasa_base/static/img/monograma.png'
CARPETA = RAIZ / 'addons/dcasa_base/static/img/icono'
FAVICON_DEL_SITIO = RAIZ / 'addons/website_dcasa/static/src/img/favicon.png'
AZUL_MARINO = (15, 30, 61, 255)   # #0F1E3D
RADIO_DE_ESQUINA = 0.23           # como marca/favicon.svg (rx 23 de 100)

# Zona segura de un ícono «maskable»: un círculo de radio 40 % del lado (Android lo recorta en círculo o en gota).
ZONA_SEGURA = 0.4
# (archivo, lado en píxeles, ancho del monograma sobre el lado o ZONA_SEGURA, 'redondo' | 'lleno')
ICONOS = (
    ('logo-192.png', 192, 0.70, 'redondo'),
    ('logo-512.png', 512, 0.70, 'redondo'),
    ('logo-maskable-192.png', 192, ZONA_SEGURA, 'lleno'),
    ('logo-maskable-512.png', 512, ZONA_SEGURA, 'lleno'),
    ('apple-touch-icon.png', 180, 0.72, 'lleno'),
)


def dibujar_monograma():
    """El SVG del monograma, a 1024 px y fondo transparente."""
    try:
        import cairosvg
    except ImportError as error:   # pragma: no cover
        raise SystemExit('Hace falta cairosvg para dibujar el SVG: pip install cairosvg') from error
    png = cairosvg.svg2png(url=str(MONOGRAMA_SVG), output_width=1024, output_height=1024)
    return Image.open(io.BytesIO(png)).convert('RGBA')


def visible(imagen):
    """Lo que se ve del monograma: sin el margen transparente de alrededor."""
    caja = imagen.getchannel('A').point(lambda v: 255 if v > 24 else 0).getbbox()
    return imagen.crop(caja) if caja else imagen


def ancho_en_zona_segura(monograma):
    """El ancho (sobre el lado) con el que el monograma entero cae dentro del círculo de la zona segura: su esquina
    queda a la mitad de su diagonal del centro. Sale de su proporción, con dos decimales hacia abajo."""
    return math.floor(2 * ZONA_SEGURA / math.hypot(1, monograma.height / monograma.width) * 100) / 100


def componer(monograma, lado, ancho_relativo, forma):
    """El monograma, entero y centrado, sobre el azul marino de un cuadrado de ``lado`` píxeles."""
    ancho = round(lado * ancho_relativo)
    alto = round(ancho * monograma.height / monograma.width)
    reducido = monograma.resize((ancho, alto), Image.LANCZOS)
    if forma == 'redondo':
        # Esquinas redondas y transparentes, con bordes suaves (se dibuja al cuádruple y se reduce).
        mascara = Image.new('L', (lado * 4, lado * 4), 0)
        ImageDraw.Draw(mascara).rounded_rectangle(
            (0, 0, lado * 4 - 1, lado * 4 - 1), radius=round(lado * 4 * RADIO_DE_ESQUINA), fill=255)
        mascara = mascara.resize((lado, lado), Image.LANCZOS)
        lienzo = Image.new('RGBA', (lado, lado), (0, 0, 0, 0))
        lienzo.paste(Image.new('RGBA', (lado, lado), AZUL_MARINO), (0, 0), mascara)
    else:
        lienzo = Image.new('RGBA', (lado, lado), AZUL_MARINO)
    lienzo.alpha_composite(reducido, ((lado - ancho) // 2, (lado - alto) // 2))
    return lienzo if forma == 'redondo' else lienzo.convert('RGB')


def insignia(monograma, lado=96):
    """La forma del monograma, blanca sobre transparente, centrada y con un poco de aire."""
    ancho = round(lado * 0.86)
    alto = round(ancho * monograma.height / monograma.width)
    forma = monograma.getchannel('A').resize((ancho, alto), Image.LANCZOS)
    lienzo = Image.new('RGBA', (lado, lado), (255, 255, 255, 0))
    blanco = Image.new('RGBA', (ancho, alto), (255, 255, 255, 255))
    lienzo.paste(blanco, ((lado - ancho) // 2, (lado - alto) // 2), forma)
    return lienzo


def main():
    completo = dibujar_monograma()
    completo.save(MONOGRAMA, optimize=True)
    print(MONOGRAMA.relative_to(RAIZ))
    monograma = visible(completo)
    CARPETA.mkdir(exist_ok=True)
    for archivo, lado, ancho, forma in ICONOS:
        relativo = ancho_en_zona_segura(monograma) if ancho == ZONA_SEGURA else ancho
        componer(monograma, lado, relativo, forma).save(CARPETA / archivo, optimize=True)
        print(f'{CARPETA.relative_to(RAIZ) / archivo}')
    insignia(monograma).save(CARPETA / 'insignia-96.png', optimize=True)
    print(f'{CARPETA.relative_to(RAIZ) / "insignia-96.png"}')
    componer(monograma, 512, 0.70, 'redondo').save(FAVICON_DEL_SITIO, optimize=True)
    print(FAVICON_DEL_SITIO.relative_to(RAIZ))


if __name__ == '__main__':
    main()
