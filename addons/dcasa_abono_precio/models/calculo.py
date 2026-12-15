"""Las cifras del abono, sin base de datos: validar la tabla de rangos y calcular el abono de un carrito.

Todo se hace en CENTAVOS ENTEROS (``Decimal`` + ``ROUND_HALF_UP``): nunca se comparan decimales de punto flotante, así
un precio de $49.995 o de $50.00 cae siempre en el rango que dice el texto de la pantalla.

Reglas (informe abono_por_precio.md §2.2 y §2.3; las cifras NO son de nadie: la tabla nace vacía):

* Un rango es ``[desde, hasta)``: «desde» incluido, «hasta» excluido. El ÚLTIMO rango (el de precios más altos) incluye
  también su «hasta». Un precio que no cae en ningún rango (un hueco, o más arriba del último) no admite abono: se paga
  completo.
* ``abono_min`` es mayor que 0, tiene a lo más 2 decimales y es MENOR que el «desde» de su rango (así siempre queda
  saldo por cobrar).
* El rango se compara con el PRECIO UNITARIO QUE PAGA EL CLIENTE, sin ITBMS y con el descuento de la oferta ya aplicado
  (``price_subtotal / cantidad``). El ITBMS y el envío van en el saldo.
* Abono de una línea = ``abono_min`` del rango × cantidad. Una línea SIN rango va completa (su precio sin ITBMS).
  Cupones, premios de puntos y el envío no cambian el abono (bajan el saldo). Si NINGUNA línea cae en un rango no hay
  abono. Si el abono sale igual o mayor que el total del pedido tampoco (se paga completo).
"""
from decimal import ROUND_HALF_UP, Decimal

CENTAVOS = Decimal('0.01')
MAX_RANGOS = 20                      # un límite técnico para que la pantalla no se vuelva ingobernable, no del negocio
MAX_MONTO = Decimal('100000')        # nada de cifras absurdas (un tope de cordura, no una regla del negocio)


def a_centavos(valor):
    """Un monto (float, str, Decimal, int) como entero de centavos, con ``ROUND_HALF_UP``. ``None`` o algo que no es un
    número lanza ``ValueError``."""
    if valor is None or isinstance(valor, bool):
        raise ValueError('sin monto')
    try:
        decimal = Decimal(str(valor).strip().replace(',', '.')) if not isinstance(valor, Decimal) else valor
    except Exception as error:  # noqa: BLE001
        raise ValueError(f'no es un número: {valor!r}') from error
    if not decimal.is_finite():
        raise ValueError(f'no es un número: {valor!r}')
    return int((decimal * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def tiene_a_lo_mas_dos_decimales(valor):
    """¿El monto escrito tiene a lo más 2 decimales? (3 decimales se rechazan, no se redondean en silencio.)"""
    try:
        decimal = Decimal(str(valor).strip().replace(',', '.'))
    except Exception:  # noqa: BLE001
        return False
    if not decimal.is_finite() or abs(decimal) > MAX_MONTO * 1000:
        return False
    return decimal == decimal.quantize(CENTAVOS, rounding=ROUND_HALF_UP)


def dinero(centavos):
    return f'${centavos / 100:,.2f}'


def validar_rangos(rangos):  # noqa: PLR0912  # validación en una sola pasada; no se parte
    """Valida la tabla ``[(desde, hasta, abono_min), ...]`` (montos en dólares). Devuelve la lista de problemas en
    español sencillo (vacía = la tabla sirve). Una tabla vacía sirve: es «sin abono»."""
    problemas = []
    if len(rangos) > MAX_RANGOS:
        problemas.append(f'Hay demasiados rangos ({len(rangos)}): el máximo son {MAX_RANGOS}.')
        return problemas
    limpios = []
    for numero, fila in enumerate(rangos, start=1):
        etiqueta = f'Rango {numero}'
        try:
            desde, hasta, abono = fila
        except (TypeError, ValueError):
            problemas.append(f'{etiqueta}: faltan datos.')
            continue
        try:
            textos = []
            for nombre, valor in (('«desde»', desde), ('«hasta»', hasta), ('el abono', abono)):
                if not tiene_a_lo_mas_dos_decimales(valor):
                    textos.append(f'{nombre} tiene que ser un monto con a lo más 2 decimales')
            if textos:
                problemas.append(f'{etiqueta}: ' + '; '.join(textos) + '.')
                continue
            c_desde, c_hasta, c_abono = a_centavos(desde), a_centavos(hasta), a_centavos(abono)
        except ValueError:
            problemas.append(f'{etiqueta}: los montos tienen que ser números.')
            continue
        malos = []
        if c_desde <= 0:
            malos.append('«desde» tiene que ser mayor que 0')
        if c_hasta <= c_desde:
            malos.append('«hasta» tiene que ser mayor que «desde»')
        if c_abono <= 0:
            malos.append('el abono tiene que ser mayor que 0')
        elif c_abono >= c_desde > 0:
            malos.append(f'el abono ({dinero(c_abono)}) tiene que ser menor que el precio inicial del rango '
                         f'({dinero(c_desde)}) para que siempre quede saldo')
        if max(c_desde, c_hasta, c_abono) > MAX_MONTO * 100:
            malos.append(f'ningún monto puede pasar de {dinero(int(MAX_MONTO * 100))}')
        if malos:
            problemas.append(f'{etiqueta}: ' + '; '.join(malos) + '.')
            continue
        limpios.append((numero, c_desde, c_hasta, c_abono))
    # Sin traslape: ordenados por «desde», cada «desde» empieza donde termina el anterior o después.
    ordenados = sorted(limpios, key=lambda r: (r[1], r[2]))
    for anterior, actual in zip(ordenados, ordenados[1:], strict=False):
        if actual[1] < anterior[2]:
            problemas.append(
                f'Los rangos {anterior[0]} ({dinero(anterior[1])} a {dinero(anterior[2])}) y {actual[0]} '
                f'({dinero(actual[1])} a {dinero(actual[2])}) se cruzan: cada precio tiene que caer en un solo rango.')
    return problemas


def normalizar(rangos):
    """``[(desde, hasta, abono)]`` como centavos, ordenados por «desde». Supone que ``validar_rangos`` ya pasó."""
    return sorted(((a_centavos(d), a_centavos(h), a_centavos(a)) for d, h, a in rangos), key=lambda r: r[0])


def abono_del_precio(rangos_c, precio_c):
    """El abono (centavos) por UNA unidad de ese precio (centavos), o ``None`` si no cae en ningún rango. ``rangos_c``
    es
    ``normalizar(...)``: «desde» incluido, «hasta» excluido, y el último rango incluye su «hasta»."""
    ultimo = len(rangos_c) - 1
    for indice, (desde, hasta, abono) in enumerate(rangos_c):
        if desde <= precio_c < hasta or (indice == ultimo and precio_c == hasta):
            return abono
    return None


def calcular(rangos, lineas, total):
    """El abono de un carrito.

    ``rangos``: ``[(desde, hasta, abono)]`` en dólares (ya validados). ``lineas``: ``[{'id', 'nombre', 'cantidad',
    'subtotal'}]`` con el subtotal SIN impuestos de cada línea de producto (después de su descuento). ``total``: el
    total
    del pedido con envío e ITBMS. Devuelve ``{'abono', 'total', 'saldo', 'desglose': [...]}`` en CENTAVOS, o ``None`` si
    no hay abono (ninguna línea con rango, o el abono alcanza o pasa el total).
    """
    rangos_c = normalizar(rangos)
    if not rangos_c:
        return None
    total_c = a_centavos(total)
    desglose, suma, con_rango = [], 0, 0
    for linea in lineas:
        cantidad = Decimal(str(linea['cantidad']))
        subtotal_c = a_centavos(linea['subtotal'])
        if cantidad <= 0 or subtotal_c <= 0:
            continue                                  # un regalo, un descuento o una línea vacía: no suma al abono
        unitario_c = int((Decimal(subtotal_c) / cantidad).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        por_unidad = abono_del_precio(rangos_c, unitario_c)
        if por_unidad is None:
            abono_linea, completo = subtotal_c, True
        else:
            abono_linea = int((Decimal(por_unidad) * cantidad).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
            abono_linea, completo = min(abono_linea, subtotal_c), False
            con_rango += 1
        suma += abono_linea
        desglose.append({'linea': linea.get('id'), 'nombre': linea.get('nombre') or '', 'cantidad': float(cantidad),
                         'unitario': unitario_c, 'abono_unidad': por_unidad, 'abono': abono_linea,
                         'completo': completo})
    if not con_rango or suma <= 0 or suma >= total_c:
        return None
    return {'abono': suma, 'total': total_c, 'saldo': total_c - suma, 'desglose': desglose}
