"""La página del repartidor externo (``/repartidor/<secreto>``): SUS entregas y lo mínimo del cliente.

Solo lo que necesita para llegar y cobrar: pedido, nombre de pila, teléfono, zona y dirección, cómo reconocer el sitio,
cuánto cobrar y la página del chofer de esa entrega (``/entrega/<secreto>``: ruta en Waze o Google Maps). Nunca
productos, precios, costos, el precio para revendedores ni entregas de otro transportista.
"""
from odoo import api, models

RUTA_REPARTIDOR = '/repartidor/'


class Transportista(models.Model):
    _inherit = 'dcasa.transportista'

    @api.model
    def _del_secreto(self, token):
        """El transportista activo de ese secreto, o un registro vacío."""
        if not isinstance(token, str) or not 16 <= len(token) <= 64:
            return self.sudo().browse()
        return self.sudo().search([('token', '=', token), ('active', '=', True)], limit=1)

    def _para_el_repartidor(self):
        """La lista de sus entregas por llevar (con lo mínimo)."""
        self.ensure_one()
        Entrega = self.env['dcasa.ubicacion.entrega'].sudo()
        entregas = self.sudo().entrega_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel')
            and p.sale_id.state == 'sale' and not p.sale_id.dcasa_contra_entrega_por_confirmar)
        lista = []
        for entrega in entregas.sorted('id'):
            # Solo mira: un GET no escribe (antes alargaba la vigencia de /entrega/ y rotaba su secreto si estaba
            # cerrada). Sin página abierta no hay enlace: la entrega se imprime o se confirma desde la tienda.
            enlace = Entrega._de_la_venta(entrega.sale_id, crear=False)
            if enlace and not enlace._abierta():
                enlace = Entrega.browse()
            datos = enlace._para_el_chofer() if enlace else {}
            lista.append({
                'pedido': entrega.sale_id.name,
                'nombre': datos.get('nombre', ''),
                'telefono': datos.get('telefono', ''),
                'telefono_tel': datos.get('telefono_tel', ''),
                'zona': (datos.get('zona') or '').replace(' · ', ', '),
                'direccion': datos.get('direccion', ''),
                'referencia': datos.get('referencia', ''),
                'cobrar': datos.get('cobrar', ''),
                'guia': entrega.dcasa_guia or '',
                'pagina': f'/entrega/{enlace.token}' if enlace else '',
            })
        return lista

    def _cookie_para_cobrar(self):
        """Gancho de ``dcasa_cobro_entrega``: la cookie firmada que se pone al abrir ``/repartidor/<secreto>`` y que
        le permite cobrar desde la página del QR. Aquí no hay ninguna (el QR solo deja VER); el módulo de cobro la
        devuelve como ``(nombre, valor, opciones)``."""
        self.ensure_one()
        return None

    def _ruta_del_repartidor(self):
        self.ensure_one()
        return RUTA_REPARTIDOR + self.sudo().token
