#!/usr/bin/env python3
"""Íconos de las apps del panel (los ``web_icon`` de Odoo): cuadrado de 100 x 100 azul marino #0F1E3D con el dibujo de
Lucide en dorado #C9A227. Salen de los SVG autoalojados en ``addons/dcasa_interfaz/static/src/img/lucide/`` (licencia
ISC, ver LICENSE.txt de esa carpeta). Se corre a mano cuando cambia el dibujo o la marca; no corre en el servidor:

    python3 scripts/generar_iconos_apps.py

Cada ícono lleva el color azul marino y el dorado de la marca (los reconoce la «Marca del panel» para tinte por
empresa).
"""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
IMG = RAIZ / 'addons' / 'dcasa_interfaz' / 'static' / 'src' / 'img'
AZUL = '#0F1E3D'
DORADO = '#C9A227'
# archivo de la app -> dibujo de Lucide
ICONOS = {
    'inicio': 'house', 'ventas': 'shopping-bag', 'envios': 'truck', 'inventario': 'package',
    'compras': 'clipboard-list',
    'contactos': 'users', 'socios': 'badge-percent', 'crm': 'handshake', 'sitio_web': 'globe',
    'estadisticas': 'chart-no-axes-column', 'facturacion': 'receipt-text', 'contabilidad': 'landmark',
    'ajustes': 'settings', 'chat_interno': 'messages-square', 'calendario': 'calendar', 'rastreador_enlaces': 'link',
    'aplicaciones': 'layout-grid', 'pruebas': 'flask-conical', 'tableros': 'layout-dashboard',
    'guia': 'book-open', 'brian': 'sparkles', 'marketing': 'megaphone', 'nomina': 'wallet',
    'reembolsos': 'hand-coins', 'conversaciones': 'message-circle', 'empleados': 'id-card',
}


def dibujo(nombre):
    texto = (IMG / 'lucide' / f'{nombre}.svg').read_text(encoding='utf-8')
    cuerpo = re.search(r'<svg[^>]*>(.*)</svg>', texto, re.S).group(1)
    return re.sub(r'\s+', ' ', cuerpo).replace('> <', '><').strip()


def icono(nombre):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" rx="24" '
            f'fill="{AZUL}"/><g transform="translate(20 20) scale(2.5)" fill="none" stroke="{DORADO}" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{dibujo(nombre)}</g></svg>\n')


if __name__ == '__main__':
    for archivo, glifo in ICONOS.items():
        (IMG / 'iconos' / f'{archivo}.svg').write_text(icono(glifo), encoding='utf-8')
        print(archivo, '<-', glifo)
