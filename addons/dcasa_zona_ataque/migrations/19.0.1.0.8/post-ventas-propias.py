"""Por qué cuenta cada venta de la Zona (``models/atribucion_propia.py``): las que ya contaban, contaban por el mensaje
de la Zona, y se les escribe ese motivo. No cambia ningún monto ni el libro de la comisión.

La regla «también cuenta lo que vende sin mensaje» NO se enciende aquí (``venta_propia_desde`` queda vacía): es dinero
del negocio y la decide el dueño."""


def migrate(cr, version):
    if not version:
        return
    cr.execute("UPDATE dcasa_za_atribucion SET motivo = 'mensaje' WHERE motivo IS NULL AND estado = 'activa'")
