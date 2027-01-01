"""La pantalla de Gerencia: Sitio web › Configuración › «Abono mínimo por precio».

Una lista editable de rangos (desde · hasta · abono), un interruptor y un motivo. El servidor decide todo: al guardar
vuelve a comprobar el permiso y valida (``calculo.validar_rangos``); si algo no cumple, NO se guarda nada. Cada guardado
crea UNA versión nueva (``dcasa.abono.reglas``) que rige desde ahora (o desde la fecha futura que se ponga).

Además: el ajuste ÚNICO de los días hábiles de despacho (``dcasa_abono_precio.dias_de_despacho``, vacío = no se promete
nada) dentro de Ajustes › Tienda en línea.
"""
from odoo import api, fields, models
from odoo.exceptions import UserError

from .abono_reglas import MODOS, cargar_fabrica

PARAMETRO_DIAS_DE_DESPACHO = 'dcasa_abono_precio.dias_de_despacho'
MAXIMO_DIAS_DE_DESPACHO = 60
PARAMETRO_EXIGIDO = 'dcasa_abono_precio.exigido'
PARAMETRO_SI_NO_RECIBE = 'dcasa_abono_precio.si_no_recibe'
SI_NO_RECIBE = [
    ('devolver', 'Se le devuelve completo'),
    ('descontar', 'Se le devuelve menos lo que costó el viaje'),
    ('quedarse', 'La tienda se lo queda'),
    ('caso', 'Gerencia decide cada caso'),
]


def dias_de_despacho(env):
    """Los días hábiles que se prometen para despachar (``dcasa_abono_precio.dias_de_despacho``), o ``0`` si el ajuste
    está vacío (entonces la frase NO se muestra: nunca se promete nada que la dueña no haya dicho). Un valor que no es
    un entero entre 1 y 60 cuenta como vacío. Nunca se promete el mismo día."""
    valor = env['ir.config_parameter'].sudo().get_param(PARAMETRO_DIAS_DE_DESPACHO)
    try:
        dias = int(str(valor).strip()) if valor not in (None, False, '') else 0
    except (TypeError, ValueError):
        return 0
    return dias if 1 <= dias <= MAXIMO_DIAS_DE_DESPACHO else 0


def frase_de_despacho(env):
    """«Tu pedido se despacha en N días hábiles» o ``''`` si no hay ajuste. UNA sola frase para el carrito, el pago, la
    confirmación y los correos."""
    dias = dias_de_despacho(env)
    if not dias:
        return ''
    if dias == 1:
        return env._('Tu pedido se despacha en 1 día hábil.')
    return env._('Tu pedido se despacha en %s días hábiles.', dias)


class DcasaAbonoAjustesRango(models.TransientModel):
    _name = 'dcasa.abono.ajustes.rango'
    _description = 'Un rango en la pantalla de Ajustes del abono mínimo'
    _order = 'precio_desde, id'

    ajustes_id = fields.Many2one('dcasa.abono.ajustes', ondelete='cascade', required=True)
    precio_desde = fields.Float('Desde (incluido)', digits=(16, 2))
    precio_hasta = fields.Float('Hasta (excluido)', digits=(16, 2))
    abono_min = fields.Float('Abono mínimo por unidad', digits=(16, 2))
    porcentaje = fields.Float('Abono sobre el precio inicial (%)', compute='_compute_porcentaje', digits=(16, 1))

    @api.depends('precio_desde', 'abono_min')
    def _compute_porcentaje(self):
        for rango in self:
            rango.porcentaje = (rango.abono_min / rango.precio_desde * 100.0) if rango.precio_desde else 0.0


class DcasaAbonoAjustesTramo(models.TransientModel):
    _name = 'dcasa.abono.ajustes.tramo'
    _description = 'Un tramo por total de la compra en la pantalla de Ajustes del abono mínimo'

    ajustes_id = fields.Many2one('dcasa.abono.ajustes', ondelete='cascade', required=True)
    hasta = fields.Float('Compras de hasta (incluido)', digits=(16, 2), help='0 = en adelante.')
    porcentaje = fields.Float('Abono (%)', digits=(5, 2))


class DcasaAbonoAjustes(models.TransientModel):
    _name = 'dcasa.abono.ajustes'
    _description = 'Ajustes del abono mínimo por precio (pantalla de Gerencia)'

    @api.depends('version_vista')
    def _compute_display_name(self):
        """El título de la pantalla: sin esto salía el nombre técnico «dcasa.abono.ajustes,NewId_0x7f…»."""
        for ajustes in self:
            ajustes.display_name = self.env._('Abono mínimo por precio')

    activo = fields.Boolean(
        'Ofrecer abono en la tienda', help='Si lo apagas no se ofrece abono (solo pago completo). Los pedidos que ya '
        'eligieron abono conservan su monto.')
    modo = fields.Selection(MODOS, 'Cómo se calcula', required=True, default='precio')
    rango_ids = fields.One2many('dcasa.abono.ajustes.rango', 'ajustes_id', 'Rangos')
    tramo_ids = fields.One2many('dcasa.abono.ajustes.tramo', 'ajustes_id', 'Tramos')
    piso = fields.Float('El abono siempre pasa de (%)', digits=(5, 2),
                        help='Aunque el porcentaje del tramo dé justo, el abono sube al dólar que pase de aquí.')
    motivo = fields.Char('Por qué lo cambias', help='Opcional. Queda escrito en el historial con tu nombre y la fecha.')
    vigente_desde = fields.Datetime(
        'Rige desde', help='Vacío = desde ahora. Solo hacia adelante: no se acepta una fecha que ya pasó.')
    version_vista = fields.Integer(readonly=True)
    estado = fields.Text('Qué rige ahora', readonly=True)
    politica_escrita = fields.Boolean('La política del abono está escrita', readonly=True)
    despacho_dias = fields.Integer('Días hábiles de despacho', readonly=True)

    @api.model
    def _valores_iniciales(self):
        Reglas = self.env['dcasa.abono.reglas']
        Reglas._exigir_gerencia()
        vigente = Reglas._vigentes()
        rangos = vigente['rangos']
        if vigente['version']:
            if not vigente['activo'] and not rangos and not vigente['tramos']:
                estado = self.env._('Versión %s: sin abono (solo pago completo).', vigente['version'])
            else:
                estado = self.env._('Versión %(version)s: %(estado)s', version=vigente['version'],
                                    estado=Reglas.sudo().search([('numero', '=', vigente['version'])]).resumen)
        else:
            estado = self.env._('Todavía no hay ninguna tabla: solo se ofrece pago completo.')
        empresa = self.env.company
        return {
            'activo': vigente['activo'], 'version_vista': vigente['version'], 'estado': estado,
            'politica_escrita': bool(empresa.sudo()._dcasa_abono_condiciones_lista()),
            'despacho_dias': dias_de_despacho(self.env),
            'rango_ids': [(0, 0, {'precio_desde': d, 'precio_hasta': h, 'abono_min': a}) for d, h, a in rangos],
            'modo': vigente['modo'], 'piso': vigente['piso'],
            'tramo_ids': [(0, 0, {'hasta': h, 'porcentaje': p}) for h, p in vigente['tramos']],
        }

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        res.update({k: v for k, v in self._valores_iniciales().items() if k in fields_list})
        return res

    def _rangos_de_la_pantalla(self):
        self.ensure_one()
        return [(r.precio_desde, r.precio_hasta, r.abono_min) for r in self.rango_ids]

    def action_guardar(self):
        """Botón «Guardar»: crea una versión nueva con lo que quedó en la pantalla (o avisa que no cambió nada)."""
        self.ensure_one()
        version = self.env['dcasa.abono.reglas']._guardar_desde_pantalla(
            self.activo, self._rangos_de_la_pantalla(), motivo=self.motivo, version_vista=self.version_vista,
            vigente_desde=self.vigente_desde, modo=self.modo, piso=self.piso,
            tramos=[(t.hasta, t.porcentaje) for t in self.tramo_ids])
        if not version:
            raise UserError(self.env._('No cambiaste nada: sigue rigiendo la misma tabla.'))
        return self._recargar()

    def action_poner_propuesta(self):
        """Botón «Poner los tramos aprobados»: escribe en la pantalla los de la fábrica (``data/abono.json``). No guarda
        ni enciende nada."""
        self.ensure_one()
        self.env['dcasa.abono.reglas']._exigir_gerencia()
        propuesta = cargar_fabrica()['propuestaPorTotal']
        self.write({'modo': 'total', 'piso': propuesta['siempreMasDe'], 'tramo_ids': [fields.Command.clear()] + [
            fields.Command.create({'hasta': t['comprasDeHasta'] or 0, 'porcentaje': t['porcentaje']})
            for t in propuesta['tramos']]})
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
                'target': 'current', 'name': self.display_name}

    def action_sin_abono(self):
        """Botón «Volver a sin abono»: una versión más (no borra nada del historial)."""
        self.ensure_one()
        self.env['dcasa.abono.reglas']._volver_a_sin_abono(motivo=self.motivo, version_vista=self.version_vista)
        return self._recargar()

    def action_historial(self):
        self.env['dcasa.abono.reglas']._exigir_gerencia()
        return self.env['ir.actions.act_window']._for_xml_id('dcasa_abono_precio.action_dcasa_abono_reglas')

    def _recargar(self):
        return self.env['ir.actions.act_window']._for_xml_id('dcasa_abono_precio.action_dcasa_abono_ajustes')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dcasa_abono_exigido = fields.Boolean(
        'Pagar al recibir solo con abono', config_parameter=PARAMETRO_EXIGIDO,
        help='Encendido, el cliente paga completo o reserva con abono: ya no puede pedir sin pagar nada. Si el abono '
             'no está encendido, solo queda pagar completo.')
    dcasa_abono_si_no_recibe = fields.Selection(
        SI_NO_RECIBE, 'Si el cliente no recibe', config_parameter=PARAMETRO_SI_NO_RECIBE,
        help='Qué hacer con el abono cuando el cliente no recibe el pedido. Solo se le recuerda a Gerencia al anular: '
             'el sistema no cobra, descuenta ni devuelve nada solo. Lo que lee el cliente es la política del abono.')
    dcasa_abono_dias_de_despacho = fields.Integer(
        'Días hábiles para despachar', config_parameter=PARAMETRO_DIAS_DE_DESPACHO,
        help='Si pones un número, la tienda dice «Tu pedido se despacha en N días hábiles» donde dice el plazo de la '
             'entrega a domicilio (entrega, pago, confirmación, correo y Mi cuenta) y en el resumen del abono (nunca '
             'el '
             'mismo día). Si además escribes el «Plazo de entrega a domicilio», ese texto gana: es una sola frase. '
             'Vacío o 0 = no se muestra ni se promete nada.')

    def set_values(self):
        for ajuste in self:
            dias = ajuste.dcasa_abono_dias_de_despacho
            if dias and not 1 <= dias <= MAXIMO_DIAS_DE_DESPACHO:
                raise UserError(self.env._('Los días de despacho van de 1 a %s (o vacío para no prometer nada).',
                                           MAXIMO_DIAS_DE_DESPACHO))
        return super().set_values()

    def action_dcasa_abono_abrir(self):
        self.env['dcasa.abono.reglas']._exigir_gerencia()
        return self.env['ir.actions.act_window']._for_xml_id('dcasa_abono_precio.action_dcasa_abono_ajustes')
