"""El mapa del panel: los grupos de la barra lateral (Pedidos, Productos, Clientes…) armados para cada persona.

La agrupación vive en un solo archivo, ``data/mapa_panel.json``. Aquí se lee, se filtra por lo que la persona puede ver
(``ir.ui.menu._visible_menu_ids``, la misma regla que usa Odoo para sus menús, con los límites de ``dcasa_base``) y se
entrega en la forma de ``session_info['dcasa_panel']``::

    {"visibles_arriba": 7,
     "grupos": [{"clave", "nombre", "icono", "apps": [{"id", "xmlid", "nombre", "icono"}],
                 "secciones"?, "en_el_tablero"?}],
     "fijos": [{"id", "xmlid", "nombre", "icono"}]}

``id`` es el id del menú de Odoo (lo que recibe ``menu.selectMenu``), ``xmlid`` su identificador externo y ``icono`` el
nombre de un dibujo de Lucide: el archivo es ``/dcasa_interfaz/static/src/img/lucide/<icono>.svg``. Los primeros
``visibles_arriba`` grupos van a la vista y el resto bajo «Ver más». Nunca se cambian los xmlids de los menús: solo se
agrupan (la Guía y los permisos enlazan por ellos).
"""
import json
import logging

from odoo import api, models
from odoo.http import request
from odoo.tools.misc import file_path

_logger = logging.getLogger(__name__)

RUTA_MAPA = 'dcasa_interfaz/data/mapa_panel.json'
VISIBLES_ARRIBA = 7


def leer_mapa():
    """El archivo del mapa, tal cual (se lee cada vez: pesa poco y así un cambio se ve sin reiniciar)."""
    with open(file_path(RUTA_MAPA), encoding='utf-8') as archivo:
        return json.load(archivo)


class DcasaPanel(models.AbstractModel):
    _name = 'dcasa.panel'
    _description = 'Mapa del panel (grupos de la barra lateral)'

    @api.model
    def _mapa_para_sesion(self):
        """El panel de esta persona, listo para ``session_info['dcasa_panel']``."""
        depurando = bool(request and getattr(request.session, 'debug', ''))
        return self._armar(leer_mapa(), depurando)

    @api.model
    def _armar(self, mapa, depurando=False):
        Menu = self.env['ir.ui.menu']
        visibles = Menu._visible_menu_ids(depurando)
        menus = Menu.sudo()
        usados = set()

        def entrada(definicion):
            menu = self.env.ref(definicion['xmlid'], raise_if_not_found=False)
            if not menu or menu._name != 'ir.ui.menu' or menu.id not in visibles or menu.id in usados:
                return None
            usados.add(menu.id)
            return {
                'id': menu.id,
                'xmlid': definicion['xmlid'],
                'nombre': definicion.get('nombre') or menus.browse(menu.id).name,
                'icono': definicion['icono'],
            }

        grupos = []
        for grupo in mapa['grupos']:
            apps = [e for e in (entrada(a) for a in grupo['apps']) if e]
            grupos.append((grupo, apps))
        fijos = [e for e in (entrada(a) for a in mapa.get('fijos', [])) if e]
        # Lo que la persona ve y el mapa no menciona (una app nueva) cae en el grupo que lo recoge: nada desaparece.
        sueltas = menus.browse(sorted(visibles)).filtered(lambda m: not m.parent_id and m.id not in usados)
        for grupo, apps in grupos:
            if grupo.get('recoge_el_resto'):
                for menu in sueltas.sorted(lambda m: (m.sequence, m.id)):
                    apps.append({'id': menu.id, 'xmlid': menu.get_external_id().get(menu.id) or '',
                                 'nombre': menu.name, 'icono': 'layout-grid'})
        return {
            'visibles_arriba': mapa.get('visibles_arriba', VISIBLES_ARRIBA),
            # ``secciones`` y ``en_el_tablero`` (solo los grupos que los definen) viajan tal cual: la barra los resuelve
            # contra los menús que la persona ve (static/src/js/panel.js, ``seccionesPropias``).
            'grupos': [dict({'clave': g['clave'], 'nombre': g['nombre'], 'icono': g['icono'], 'apps': apps},
                            **{k: g[k] for k in ('secciones', 'en_el_tablero') if g.get(k)})
                       for g, apps in grupos if apps],
            'fijos': fijos,
        }
