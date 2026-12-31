"""Los periodos del tablero «Pago a los choferes». Solo fechas, sin Odoo."""
from calendar import monthrange
from datetime import timedelta

SEMANA, QUINCENA, MES, MES_PASADO = 'semana', 'quincena', 'mes', 'mes_pasado'
PERIODOS = [(SEMANA, 'Esta semana'), (QUINCENA, 'Esta quincena'), (MES, 'Este mes'), (MES_PASADO, 'El mes pasado')]
MITAD_DE_MES = 15


def rango(periodo, hoy):
    """``(desde, hasta)``, los dos días incluidos. La semana va de lunes a domingo; la quincena, del 1 al 15 o del 16
    al último día del mes."""
    if periodo == SEMANA:
        lunes = hoy - timedelta(days=hoy.weekday())
        return lunes, lunes + timedelta(days=6)
    if periodo == QUINCENA:
        if hoy.day <= MITAD_DE_MES:
            return hoy.replace(day=1), hoy.replace(day=MITAD_DE_MES)
        return hoy.replace(day=MITAD_DE_MES + 1), hoy.replace(day=monthrange(hoy.year, hoy.month)[1])
    if periodo == MES:
        return hoy.replace(day=1), hoy.replace(day=monthrange(hoy.year, hoy.month)[1])
    if periodo == MES_PASADO:
        ultimo = hoy.replace(day=1) - timedelta(days=1)
        return ultimo.replace(day=1), ultimo
    raise ValueError(f'Periodo desconocido: {periodo!r}')
