"""La campana de la barra superior: cuánto está esperando a alguien. Solo lectura.

Cada alerta es un menú que ya existe (por ejemplo «Abonos por vencer») y cuenta lo mismo que ese menú le muestra a la
persona. Nada se escribe y nada se inventa:

* la alerta solo sale si la persona VE ese menú (``ir.ui.menu._visible_menu_ids``: los mismos grupos que el menú);
* se cuenta SIN ``sudo()``, así que mandan el permiso de lectura del modelo y las reglas de registro (una vendedora
  cuenta lo suyo, Gerencia lo de todos);
* un módulo que no está instalado, un campo que no existe o un error al contar apaga ESA alerta y las demás siguen.

Lo llama el controlador ``/dcasa/alertas`` (controllers/alertas.py); el método es privado para que no quede abierto por
RPC (la lista blanca de ``dcasa_base`` lo vigila).
"""
import logging

from odoo import api, models

_logger = logging.getLogger(__name__)

# Con tantos o más se avisa «99+» y no se cuenta más (la campana no necesita el número exacto de miles).
TOPE = 100

# (clave, menú, modelo, dominio). El nombre sale del menú: así la campana dice lo mismo que la barra lateral.
ALERTAS = (
    ('abonos', 'dcasa_abonos.menu_dcasa_abonos_por_vencer', 'account.move',
     [('move_type', '=', 'out_invoice'), ('dcasa_abono_pronto', '=', True)]),
    ('apartados', 'website_dcasa.menu_dcasa_apartados', 'sale.order',
     [('dcasa_apartado_vence', '!=', False), ('state', 'in', ('sent', 'sale'))]),
    ('contra_entrega', 'website_dcasa.menu_dcasa_contra_entrega', 'sale.order',
     [('dcasa_contra_entrega', '=', True), ('dcasa_contra_entrega_por_confirmar', '=', True)]),
    ('preguntas', 'dcasa_conversaciones.menu_dcasa_preguntas_pendientes', 'dcasa.pregunta_pendiente',
     [('estado', '=', 'nueva')]),
    ('descuentos', 'dcasa_base.menu_dcasa_descuentos_por_autorizar', 'dcasa.descuento.autorizacion',
     [('estado', '=', 'pendiente')]),
    ('resenas', 'website_dcasa.menu_dcasa_resenas', 'dcasa.resena', [('estado', '=', 'pendiente')]),
)


class DcasaAlertas(models.AbstractModel):
    _name = 'dcasa.alertas'
    _description = 'Alertas de la barra superior (solo lectura)'

    @api.model
    def _contar(self):
        """``{'total': n, 'items': [{clave, nombre, cantidad, tope, menu_id, menu_xmlid}]}`` de lo que la persona ve y
        tiene pendiente. Sin pendientes: ``items`` vacío."""
        if not self.env.user._is_internal():
            return {'total': 0, 'items': []}
        visibles = self.env['ir.ui.menu']._visible_menu_ids()
        items = []
        for clave, xmlid, modelo, dominio in ALERTAS:
            try:
                menu = self.env.ref(xmlid, raise_if_not_found=False)
                if not menu or menu.id not in visibles or modelo not in self.env:
                    continue
                objeto = self.env[modelo]
                if not objeto.has_access('read') or any(
                        regla[0] not in objeto._fields for regla in dominio):
                    continue
                cantidad = objeto.search_count(dominio, limit=TOPE)
            except Exception:
                _logger.exception('Alertas: no se pudo contar «%s»', clave)
                continue
            if cantidad:
                items.append({'clave': clave, 'nombre': menu.name, 'cantidad': cantidad, 'tope': TOPE,
                              'menu_id': menu.id, 'menu_xmlid': xmlid})
        return {'total': sum(item['cantidad'] for item in items), 'items': items}
