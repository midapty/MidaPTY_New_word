"""Cuándo cierra cada corte. Solo fechas, sin Odoo.

El día del corte entra completo: si la semana cierra el sábado, el sábado ya se puede pagar lo entregado
hasta ese momento.
"""
from calendar import monthrange
from datetime import timedelta

DIA, SEMANA, QUINCENA, MES = 'dia', 'semana', 'quincena', 'mes'
FRECUENCIAS = [(DIA, 'El mismo día'), (SEMANA, 'Por semana'), (QUINCENA, 'Por quincena'), (MES, 'Por mes')]
DOMINGO = 6
MITAD_DE_MES = 15


def es_corte(dia, cada, cierra=DOMINGO):
    """¿Ese día cierra un corte? ``cierra``: el día de la semana (0 = lunes … 6 = domingo); solo cuenta por semana."""
    if cada == DIA:
        return True
    if cada == SEMANA:
        return dia.weekday() == cierra
    fin_de_mes = dia.day == monthrange(dia.year, dia.month)[1]
    if cada == QUINCENA:
        return fin_de_mes or dia.day == MITAD_DE_MES
    if cada == MES:
        return fin_de_mes
    raise ValueError(f'Frecuencia desconocida: {cada!r}')


def ultimo_corte(hoy, cada, cierra=DOMINGO):
    """El corte más reciente, contando hoy."""
    dia = hoy
    while not es_corte(dia, cada, cierra):
        dia -= timedelta(days=1)
    return dia


def proximo_corte(hoy, cada, cierra=DOMINGO):
    """El corte que sigue, contando hoy."""
    dia = hoy
    while not es_corte(dia, cada, cierra):
        dia += timedelta(days=1)
    return dia
