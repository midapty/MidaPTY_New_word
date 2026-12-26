"""Fotos parejas: saber si la foto de un producto tiene el fondo blanco y liso (la de estudio) o trae su propio fondo
(una persona, un cuarto, un fondo de color).

Función pura (sin Odoo): la prueba ``tests/test_fotos.py``. Solo mira la foto; no la cambia.
"""
import io

from PIL import Image

_CLARO = 235        # cada canal por encima de esto cuenta como blanco
_LISO = 12          # diferencia máxima entre el más claro y el más oscuro de una esquina


def fondo_limpio(datos):
    """``True`` si las cuatro esquinas de la foto son blancas y lisas. Con una foto rota o vacía, ``False``."""
    if not datos:
        return False
    try:
        imagen = Image.open(io.BytesIO(datos))
        imagen.load()
    except (OSError, ValueError, Image.DecompressionBombError):
        return False
    if imagen.mode in ('RGBA', 'LA') or 'transparency' in imagen.info:
        fondo = Image.new('RGBA', imagen.size, (255, 255, 255, 255))
        fondo.alpha_composite(imagen.convert('RGBA'))
        imagen = fondo
    imagen = imagen.convert('L')
    ancho, alto = imagen.size
    lado = max(2, min(ancho, alto) // 10)
    for x, y in ((0, 0), (ancho - lado, 0), (0, alto - lado), (ancho - lado, alto - lado)):
        minimo, maximo = imagen.crop((x, y, x + lado, y + lado)).getextrema()
        if minimo < _CLARO or maximo - minimo > _LISO:
            return False
    return True
