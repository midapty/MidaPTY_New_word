"""La línea de tiempo del pedido en Python puro (sin base de datos): los textos, los tonos, el orden y los días.

El modelo (``models/sale_order_linea_tiempo.py``) lee la realidad con los permisos de la persona y arma cada evento
como un diccionario; aquí se decide cómo se ve y en qué orden. Así se prueba sin instalar nada.

Un evento es un diccionario de TEXTO (nunca registros):

``cuando`` (UTC, ``AAAA-MM-DD HH:MM:SS``), ``dia`` («Hoy», «Ayer» o «sáb 12 dic 2026»), ``hora`` («3:45 p. m.»),
``doc`` (de qué documento viene: pedido, factura, cobro, pasarela, entrega o chofer), ``tono`` (cómo se pinta),
``icono``, ``titulo``, ``detalle``, ``quien``, ``monto`` (ya con su símbolo; vacío si la persona no puede verlo),
``ref`` (número del documento) y ``abrir`` (``{'modelo', 'id'}`` si la persona puede abrir ese documento; si no, vacío).
"""

DIAS = ['lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom']
MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']

# De dónde viene cada evento, cómo se llama y con qué ícono se pinta (Font Awesome 4, el que trae Odoo).
DOCUMENTOS = {
    'pedido': ('Pedido', 'fa-shopping-bag'),
    'factura': ('Factura', 'fa-file-text-o'),
    'cobro': ('Cobro', 'fa-money'),
    'pasarela': ('Pago en línea', 'fa-credit-card'),
    'entrega': ('Entrega', 'fa-cube'),
    'chofer': ('Chofer', 'fa-motorcycle'),
}
TONOS = ('info', 'ok', 'aviso', 'mal', 'nota')

# El estado simple (A) -> el tono de la insignia. Las clases CSS son ``dcasa_ped_tono_<tono>``.
TONO_ESTADO = {
    'por_pagar': 'aviso',
    'abono': 'abono',
    'pagado': 'listo',
    'por_enviar': 'listo',
    'en_camino': 'camino',
    'parcial': 'camino',
    'entregado': 'ok',
    'devuelto': 'mal',
    'reembolsado': 'mal',
    'cancelado': 'gris',
}

PAGO_DE_FACTURA = {
    'not_paid': 'Sin pagar',
    'in_payment': 'Pago en proceso',
    'paid': 'Pagada',
    'partial': 'Con abono',
    'reversed': 'Devuelta con nota de crédito',
    'blocked': 'Pago bloqueado',
    'invoicing_legacy': 'Del sistema anterior',
}
ESTADO_DE_FACTURA = {'draft': 'Borrador', 'posted': 'Publicada', 'cancel': 'Cancelada'}
ESTADO_DE_SALIDA = {
    'draft': 'Borrador',
    'waiting': 'Esperando producto',
    'confirmed': 'Esperando producto',
    'assigned': 'Lista para salir',
    'done': 'Salió de bodega',
    'cancel': 'Cancelada',
}
ESTADO_DE_PASARELA = {
    'draft': ('Pago en línea iniciado', 'nota'),
    'pending': ('Pago en línea en espera', 'aviso'),
    'authorized': ('Pago en línea autorizado', 'aviso'),
    'done': ('Pago en línea confirmado', 'ok'),
    'cancel': ('Pago en línea cancelado', 'gris'),
    'error': ('Pago en línea con error', 'mal'),
}

MAX_TEXTO = 400


def recortar(texto, largo=MAX_TEXTO):
    """El texto en una sola línea limpia y no más largo que ``largo`` (con «…» si se cortó)."""
    texto = ' '.join(str(texto or '').split())
    return texto if len(texto) <= largo else texto[:largo - 1].rstrip() + '…'


def hora_texto(local):
    """``3:45 p. m.`` de una fecha con hora ya en la zona de la tienda."""
    hora = local.hour % 12 or 12
    return f"{hora}:{local.minute:02d} {'a. m.' if local.hour < 12 else 'p. m.'}"


def dia_texto(local, hoy):
    """«Hoy», «Ayer» o «sáb 12 dic 2026» (``hoy``: la fecha de hoy en la zona de la tienda)."""
    dia = local.date()
    if dia == hoy:
        return 'Hoy'
    if (hoy - dia).days == 1:
        return 'Ayer'
    return f"{DIAS[dia.weekday()]} {dia.day} {MESES[dia.month - 1]} {dia.year}"


def evento(cuando, doc, titulo, *, tono='info', detalle='', quien='', monto='', ref='', abrir=False, icono=None,
           local=None, hoy=None, orden=0):
    """Un evento listo para mostrar. ``cuando``: texto UTC; ``local``: la misma hora en la zona de la tienda."""
    if tono not in TONOS and tono not in ('abono', 'listo', 'camino', 'gris'):
        tono = 'info'
    return {
        'cuando': cuando,
        'dia': dia_texto(local, hoy) if local is not None and hoy is not None else '',
        'hora': hora_texto(local) if local is not None else '',
        'doc': doc,
        'doc_nombre': DOCUMENTOS.get(doc, ('', ''))[0],
        'tono': tono,
        'icono': icono or DOCUMENTOS.get(doc, ('', 'fa-circle'))[1],
        'titulo': recortar(titulo, 160),
        'detalle': recortar(detalle),
        'quien': recortar(quien, 80),
        'monto': monto or '',
        'ref': ref or '',
        'abrir': abrir or False,
        '_orden': orden,
    }


def ordenar(eventos, limite=150):
    """Los más nuevos primero. A la misma hora, el que pasa después en la vida del pedido sale más arriba (el cobro
    después de la factura, la entrega después del cobro). Devuelve a lo más ``limite`` eventos, sin la clave interna."""
    ordenados = sorted(eventos, key=lambda e: (e['cuando'], e['_orden']), reverse=True)[:limite]
    return [{clave: valor for clave, valor in e.items() if clave != '_orden'} for e in ordenados]
