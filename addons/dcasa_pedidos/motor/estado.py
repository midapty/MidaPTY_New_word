"""El estado simple de un pedido, en Python puro (sin base de datos): una sola función que lee la «foto» de lo que dicen
la venta, el dinero y la entrega, y contesta en una palabra. Así la tabla de verdad se prueba sin instalar nada.

Nunca se escribe a mano: el modelo arma la foto con ``sale.order._dcasa_foto_estado`` y guarda lo que aquí sale.

Orden de las reglas (la primera que se cumple gana):

1. **Cancelado**: la venta está cancelada.
2. **Por pagar**: cotización (borrador o enviada).
3. **Reembolsado**: ya se devolvió todo lo cobrado (nota de crédito publicada o devolución de la pasarela).
4. **Devuelto**: la mercancía que salió ya volvió completa al almacén (y el dinero no se ha devuelto todo).
5. **En camino**: un chofer tiene el pedido en la calle.
6. **Entregado**: todas las salidas hechas y no falta nada por llegar.
7. **Entrega parcial**: salió una parte; falta otra (o se cerró la entrega con menos de lo pedido).
8. Con salida por preparar: **Por enviar** si está pagado completo o es contra entrega confirmada por una persona;
   **Abono recibido** si hay algo cobrado pero falta; si no, **Por pagar**.
9. Sin salida (servicios): **Pagado**, **Abono recibido** o **Por pagar**.
"""

CANCELADO = 'cancelado'
POR_PAGAR = 'por_pagar'
ABONO = 'abono'
PAGADO = 'pagado'
POR_ENVIAR = 'por_enviar'
EN_CAMINO = 'en_camino'
PARCIAL = 'parcial'
ENTREGADO = 'entregado'
DEVUELTO = 'devuelto'
REEMBOLSADO = 'reembolsado'

ESTADOS = [
    (POR_PAGAR, 'Por pagar'),
    (ABONO, 'Abono recibido'),
    (PAGADO, 'Pagado'),
    (POR_ENVIAR, 'Por enviar'),
    (EN_CAMINO, 'En camino'),
    (PARCIAL, 'Entrega parcial'),
    (ENTREGADO, 'Entregado'),
    (DEVUELTO, 'Devuelto'),
    (REEMBOLSADO, 'Reembolsado'),
    (CANCELADO, 'Cancelado'),
]
NOMBRES = dict(ESTADOS)

# El estado simple -> el tono de su insignia: la ÚNICA tabla (la lee la línea de tiempo, las tarjetas y la insignia del
# encabezado; static/src/js/pedidos.js la repite y una prueba cuida que no se desparejen). Los tonos son los del panel
# (dcasa_interfaz, scss/insignias.scss): aviso = ámbar (falta algo), info = azul (en proceso), exito = verde (listo),
# critico = rojo (se deshizo o se canceló).
TONO_ESTADO = {
    POR_PAGAR: 'aviso',
    ABONO: 'aviso',
    PAGADO: 'exito',
    POR_ENVIAR: 'aviso',
    EN_CAMINO: 'info',
    PARCIAL: 'info',
    ENTREGADO: 'exito',
    DEVUELTO: 'critico',
    REEMBOLSADO: 'critico',
    CANCELADO: 'critico',
}

# Los que ya no esperan nada: el pedido terminó (o se deshizo).
CERRADOS = (CANCELADO, REEMBOLSADO, DEVUELTO, ENTREGADO)
# Medio centavo: lo que los montos redondeados a 2 decimales no distinguen.
TOLERANCIA = 0.005


def _redondo(monto):
    return round(float(monto or 0.0) + 1e-9, 2)


def calcular(foto):
    """``foto`` es un diccionario con:

    ``state`` (estado de Odoo), ``total``, ``cobrado`` (lo cobrado en total: facturas o pasarela, lo que sea mayor),
    ``reembolsado`` (lo devuelto: notas de crédito o devoluciones de la pasarela), ``contra_entrega``,
    ``por_confirmar`` (contra entrega sin confirmar), ``salidas_pendientes`` y ``salidas_hechas`` (salidas de bodega
    no canceladas), ``faltante`` (las salidas están hechas pero salió menos de lo pedido), ``devuelto_todo`` (todo lo
    que salió ya volvió) y ``chofer_en_camino``.

    Regresa ``{'estado', 'cobrado', 'por_cobrar', 'tiene_abono'}`` (montos redondeados a centavos).
    """
    total = _redondo(foto.get('total'))
    cobrado = _redondo(foto.get('cobrado'))
    reembolsado = _redondo(foto.get('reembolsado'))
    neto = max(_redondo(cobrado - reembolsado), 0.0)
    estado = _estado(foto, total, cobrado, reembolsado)
    cerrado_sin_deuda = estado in (CANCELADO, REEMBOLSADO, DEVUELTO)
    por_cobrar = 0.0 if cerrado_sin_deuda else max(_redondo(total - cobrado), 0.0)
    # «Con abono»: algo cobrado y no todo, sin devoluciones de dinero de por medio.
    tiene_abono = bool(
        estado != CANCELADO and cobrado > TOLERANCIA and cobrado < total - TOLERANCIA and reembolsado <= TOLERANCIA)
    return {'estado': estado, 'cobrado': neto, 'por_cobrar': por_cobrar, 'tiene_abono': tiene_abono}


def _estado(foto, total, cobrado, reembolsado):
    if foto.get('state') == 'cancel':
        return CANCELADO
    if foto.get('state') not in ('sale', 'done'):
        return POR_PAGAR
    if cobrado > TOLERANCIA and reembolsado >= cobrado - TOLERANCIA:
        return REEMBOLSADO
    pendientes = int(foto.get('salidas_pendientes') or 0)
    hechas = int(foto.get('salidas_hechas') or 0)
    if hechas and not pendientes and foto.get('devuelto_todo'):
        return DEVUELTO
    if foto.get('chofer_en_camino'):
        return EN_CAMINO
    if hechas:
        return PARCIAL if (pendientes or foto.get('faltante')) else ENTREGADO
    pagado_completo = cobrado >= total - TOLERANCIA
    contra_entrega_confirmada = bool(foto.get('contra_entrega')) and not foto.get('por_confirmar')
    if pendientes:
        if pagado_completo or contra_entrega_confirmada:
            return POR_ENVIAR
    elif pagado_completo:
        return PAGADO
    return ABONO if cobrado > TOLERANCIA else POR_PAGAR
