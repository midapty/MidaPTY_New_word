# ruff: noqa: E501
"""«¿Qué quiero hacer?»: el centro de acciones. Una tarjeta por situación del día, escrita como la dice la dueña.

El catálogo vive en ``data/centro.json`` (una sola fuente, igual que la Guía). Cada tarjeta lleva a una pantalla que
ya existe y que la persona puede abrir (los mismos permisos del menú); las que no puede abrir no salen. Solo lee.
"""
import json
import logging

from odoo import api, models
from odoo.tools.misc import file_path

_logger = logging.getLogger(__name__)
RUTA = 'dcasa_sencillez/data/centro.json'


def cargar_centro():
    with open(file_path(RUTA), encoding='utf-8') as archivo:
        return json.load(archivo)


class DcasaCentro(models.AbstractModel):
    _name = 'dcasa.centro'
    _description = '¿Qué quiero hacer? (centro de acciones)'

    @api.model
    def obtener(self):
        """``{'grupos': [{'clave','titulo','icono','detalle','tarjetas': [...]}]}`` con las tarjetas que quien mira puede
        abrir. Un grupo sin tarjetas no sale."""
        guia = self.env['dcasa.guia']
        centro = cargar_centro()
        visibles = guia._menus_visibles()
        grupos = []
        for grupo in centro['grupos']:
            tarjetas = []
            for tarjeta in grupo['tarjetas']:
                if not guia._tiene_algun_grupo(tarjeta.get('grupos')):
                    continue
                destino = guia._resolver_destino(tarjeta.get('destino'), visibles)
                if not destino:
                    continue
                tarjetas.append({
                    'id': tarjeta['id'], 'titulo': tarjeta['titulo'], 'detalle': tarjeta['detalle'],
                    'icono': tarjeta.get('icono') or 'fa-circle', 'destino': destino,
                    'guia': tarjeta.get('guia') or '',
                })
            if tarjetas:
                grupos.append({'clave': grupo['clave'], 'titulo': grupo['titulo'], 'icono': grupo['icono'],
                               'detalle': grupo.get('detalle') or '', 'tarjetas': tarjetas})
        return {'grupos': grupos, 'total': sum(len(g['tarjetas']) for g in grupos)}
