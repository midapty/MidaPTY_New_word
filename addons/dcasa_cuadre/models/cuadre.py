"""El cuadre contable: cada cifra importante se mide por DOS caminos independientes y se comparan.

Solo lee (``_cuadre`` nunca escribe). Cada línea: ``codigo``, ``nombre``, ``a_txt``/``a``, ``b_txt``/``b``, ``dif`` (a -
b), ``ok`` y ``detalle``. Lo que depende de la contadora no se decide aquí: se muestra como pendiente.
"""

from odoo import api, fields, models
from odoo.addons.dcasa_invoice.models.lineas import productos_de_flete
from odoo.addons.dcasa_invoice.models.ventas_sin_envio import es_linea_de_envio
from odoo.exceptions import AccessError

TOL = 0.015


class DcasaCuadre(models.AbstractModel):
    _name = 'dcasa.cuadre'
    _description = 'Cuadre contable (solo lectura)'

    @api.model
    def _linea(self, codigo, nombre, a_txt, a, b_txt, b, detalle=''):
        a, b = round(a, 2), round(b, 2)
        return {'codigo': codigo, 'nombre': nombre, 'a_txt': a_txt, 'a': a, 'b_txt': b_txt, 'b': b,
                'dif': round(a - b, 2), 'ok': abs(a - b) < TOL, 'detalle': detalle}

    @api.model
    def _cuadre(self, desde, hasta, company=None):
        company = company or self.env.company
        self = self.sudo().with_company(company).with_context(  # noqa: PLW0642  # se usa el mismo entorno en todo el método
            allowed_company_ids=[company.id])
        cr = self.env.cr
        self.env.flush_all()
        lineas = []
        # 1. El debe es igual al haber (todo lo publicado hasta el fin del periodo) y ningún asiento está cojo.
        cr.execute("""SELECT COALESCE(SUM(debit),0), COALESCE(SUM(credit),0) FROM account_move_line
                       WHERE company_id=%s AND parent_state='posted' AND date<=%s""", (company.id, hasta))
        d, h = cr.fetchone()
        cr.execute("""SELECT COUNT(*) FROM (SELECT move_id FROM account_move_line WHERE company_id=%s
                       AND parent_state='posted' AND date<=%s GROUP BY move_id
                       HAVING ABS(SUM(balance)) > 0.005) x""", (company.id, hasta))
        cojos = cr.fetchone()[0]
        lineas.append(self._linea('asientos', 'El debe es igual al haber', 'Debe', float(d), 'Haber', float(h),
                                  f'{cojos} asientos descuadrados' if cojos else ''))
        if cojos:
            lineas[-1]['ok'] = False
        lineas += self._cuadre_ventas(desde, hasta, company)
        lineas += self._cuadre_envios(desde, hasta, company)
        lineas += self._cuadre_caja(desde, hasta, company)
        lineas += self._cuadre_choferes(desde, hasta, company)
        lineas += self._cuadre_clientes(hasta, company)
        lineas += self._cuadre_itbms(desde, hasta, company)
        lineas += self._cuadre_inventario(company)
        return lineas

    # -- ventas -------------------------------------------------------------------------------------------------

    @api.model
    def _docs_del_periodo(self, desde, hasta, company):
        return self.env['account.move'].search([
            ('move_type', 'in', ('out_invoice', 'out_refund')), ('state', '=', 'posted'),
            ('company_id', '=', company.id), ('date', '>=', desde), ('date', '<=', hasta)])

    @api.model
    def _cuadre_ventas(self, desde, hasta, company):
        docs = self._docs_del_periodo(desde, hasta, company)
        sin_envio = company.dcasa_ventas_sin_envio
        # Camino 1: lo que dice el Inicio (base «Facturado»).
        inicio = self.env['dcasa.tablero']._medir(
            fields.Date.to_date(desde), fields.Date.to_date(hasta), 'facturado')['sin_itbms']
        # Camino 2: línea por línea de las facturas, restando las de envío.
        facturas = 0.0
        envio_en_ingresos = 0.0
        envio_total = 0.0
        productos = docs.line_ids.filtered(lambda x: x.display_type == 'product')
        fletes = productos_de_flete(productos.product_id)     # de una vez: no dos consultas por línea
        for ln in productos:
            monto = -ln.balance
            if es_linea_de_envio(ln, fletes):
                envio_total += monto
                if ln.account_id.account_type.startswith('income'):
                    envio_en_ingresos += monto
                if sin_envio:
                    continue
            facturas += monto
        # Camino 3: Contabilidad (las cuentas de ingresos), sin el envío que haya caído en ellas.
        self.env.cr.execute("""SELECT COALESCE(SUM(-l.balance),0) FROM account_move_line l
              JOIN account_account a ON a.id = l.account_id JOIN account_move m ON m.id = l.move_id
             WHERE l.company_id=%s AND l.parent_state='posted' AND l.date>=%s AND l.date<=%s
               AND l.tax_line_id IS NULL AND a.account_type IN ('income','income_other') AND m.move_type IN
               ('out_invoice','out_refund')""",
                            (company.id, desde, hasta))
        contabilidad = float(self.env.cr.fetchone()[0]) - (envio_en_ingresos if sin_envio else 0.0)
        return [
            self._linea('ventas_inicio', 'Ventas del Inicio = facturas sin envío', 'Inicio', inicio,
                        'Facturas' + (' sin envío' if sin_envio else ''), facturas),
            self._linea('ventas_conta', 'Ventas de Contabilidad = facturas sin envío', 'Contabilidad',
                        contabilidad, 'Facturas' + (' sin envío' if sin_envio else ''), facturas,
                        f'Envío cobrado en el periodo: {envio_total:.2f} (en ingresos: {envio_en_ingresos:.2f}). '
                        'Hasta que la contadora escoja la cuenta de los envíos por pagar, Contabilidad lo cuenta '
                        'como ingreso: esa parte se resta aquí.' if envio_en_ingresos else ''),
        ]

    # -- envío por pagar ------------------------------------------------------------------------------------------

    @api.model
    def _cuadre_envios(self, desde, hasta, company):
        cr = self.env.cr
        cr.execute("""SELECT COALESCE(SUM(-l.balance),0) FROM account_move_line l
                       WHERE l.company_id=%s AND l.parent_state='posted' AND l.date<=%s AND l.account_id IN
                       (SELECT DISTINCT account_id FROM account_move_line WHERE dcasa_envio_por_pagar)""",
                   (company.id, hasta))
        saldo = float(cr.fetchone()[0])
        Reg = self.env['dcasa.envio.por.pagar']
        por_pagar = 0.0
        cambiados = []
        for reg in Reg.search([('company_id', '=', company.id), ('estado', '=', 'por_pagar')]):
            if reg._monto_cambio() is None:
                por_pagar += reg.monto
            else:
                # La factura cambió después del despacho (nota de crédito): qué se le paga al chofer lo deciden
                # Gerencia y la contadora. No se compara aquí; se avisa.
                cambiados.append(reg.orden_id.name)
        ordenes = self.env['sale.order'].search([('company_id', '=', company.id)]).filtered(
            lambda o: o.order_line.invoice_lines.filtered('dcasa_envio_por_pagar'))
        con_registro = set(Reg.search([('company_id', '=', company.id)]).orden_id.ids)
        sin_despachar = sum(Reg._monto_de_la_venta(o) for o in ordenes if o.id not in con_registro)
        return [self._linea('envios', 'Envío por pagar: balance = lo que se le debe a los choferes',
                            'Balance', saldo, 'Por pagar + por despachar', por_pagar + sin_despachar,
                            ('PENDIENTE de la contadora: la factura cambió después del despacho en '
                             + ', '.join(cambiados[:10])) if cambiados else '')]

    # -- caja -----------------------------------------------------------------------------------------------------

    @api.model
    def _cuadre_caja(self, desde, hasta, company):
        pagos = self.env['account.payment'].search([
            ('company_id', '=', company.id), ('state', 'in', ('in_process', 'paid')), ('date', '<=', hasta),
            ('journal_id.type', 'in', ('bank', 'cash'))])
        total_pagos = sum(p.amount_signed for p in pagos)
        liquidez = 0.0
        for p in pagos:
            for ln in p.move_id.line_ids:
                if ln.account_id.account_type not in ('asset_receivable', 'liability_payable'):
                    liquidez += ln.balance
        return [self._linea('caja', 'La caja y el banco = los pagos registrados', 'Apuntes de caja/banco', liquidez,
                            'Pagos', total_pagos)]

    # -- choferes -------------------------------------------------------------------------------------------------

    @api.model
    def _cuadre_choferes(self, desde, hasta, company):
        cr = self.env.cr
        cr.execute("""SELECT COALESCE(SUM(CASE WHEN tipo='cobrado' THEN monto ELSE -monto END),0)
                        FROM dcasa_efectivo_movimiento""")
        libro = float(cr.fetchone()[0])
        por_chofer = sum(self.env['dcasa.transportista'].with_context(active_test=False).search([]).mapped('pendiente'))
        entregas = self.env['stock.picking'].search([('dcasa_efectivo_ids', '!=', False)])
        por_entrega = sum(entregas.mapped('dcasa_efectivo_pendiente'))
        lineas = [self._linea('rendir', 'Por rendir: lo que tienen los choferes = libro del efectivo',
                              'Suma por chofer', por_chofer, 'Libro', libro),
                  self._linea('rendir_entregas', 'Por rendir: suma por entrega = libro', 'Suma por entrega',
                              por_entrega, 'Libro', libro)]
        # Efectivo entregado a la empresa sin un pago en la factura: la caja física tiene el dinero y Contabilidad no.
        faltante = 0.0
        casos = []
        for entrega in entregas:
            ent = entrega.dcasa_efectivo_entregado
            if ent <= 0:
                continue
            facturas = entrega.sale_id.invoice_ids.filtered(
                lambda f: f.state == 'posted' and f.move_type == 'out_invoice')
            pagado = sum(f.amount_total - f.amount_residual for f in facturas)
            if pagado + TOL < ent:
                faltante += ent - pagado
                casos.append(entrega.name)
        lineas.append(self._linea('rendido_sin_pago', 'Efectivo entregado a la empresa ya está pagado en la factura',
                                  'Entregado por choferes', 0.0 + faltante, 'Sin pago en la factura', 0.0,
                                  'Falta registrar el pago en: ' + ', '.join(casos[:10]) if casos else ''))
        return lineas

    # -- clientes -------------------------------------------------------------------------------------------------

    @api.model
    def _cuadre_clientes(self, hasta, company):
        cr = self.env.cr
        cr.execute("""SELECT COALESCE(SUM(l.balance),0) FROM account_move_line l JOIN account_account a ON
        a.id=l.account_id
                       WHERE l.company_id=%s AND l.parent_state='posted' AND l.date<=%s
                         AND a.account_type='asset_receivable'""", (company.id, hasta))
        contable = float(cr.fetchone()[0])
        docs = self.env['account.move'].search([
            ('move_type', 'in', ('out_invoice', 'out_refund')), ('state', '=', 'posted'),
            ('company_id', '=', company.id), ('date', '<=', hasta)])
        residual = sum(docs.mapped('amount_residual_signed'))
        cr.execute("""SELECT COALESCE(SUM(l.amount_residual),0) FROM account_move_line l JOIN account_account a
                        ON a.id=l.account_id JOIN account_move m ON m.id=l.move_id
                       WHERE l.company_id=%s AND l.parent_state='posted' AND a.account_type='asset_receivable'
                         AND m.move_type NOT IN ('out_invoice','out_refund')""", (company.id,))
        a_favor = float(cr.fetchone()[0])
        cr.execute("""SELECT COALESCE(SUM(l.amount_residual),0) FROM account_move_line l JOIN account_account a
                        ON a.id=l.account_id WHERE l.company_id=%s AND l.parent_state='posted'
                         AND a.account_type='asset_receivable'""", (company.id,))
        residual_lineas = float(cr.fetchone()[0])
        return [self._linea('clientes', 'Lo que deben los clientes = facturas pendientes menos saldos a favor',
                            'Por cobrar según las líneas', residual_lineas, 'Facturas pendientes + saldos a favor',
                            residual + a_favor),
                self._linea('clientes_conta', 'Cuentas por cobrar del balance = lo que falta por cobrar',
                            'Balance (cuenta por cobrar)', contable, 'Falta por cobrar de las líneas',
                            residual_lineas)]

    # -- ITBMS ----------------------------------------------------------------------------------------------------

    @api.model
    def _cuadre_itbms(self, desde, hasta, company):
        docs = self._docs_del_periodo(desde, hasta, company)
        facturas = sum(docs.mapped('amount_tax_signed'))
        self.env.cr.execute("""SELECT COALESCE(SUM(-l.balance),0) FROM account_move_line l
              JOIN account_move m ON m.id=l.move_id
             WHERE l.company_id=%s AND l.parent_state='posted' AND l.date>=%s AND l.date<=%s
               AND l.tax_line_id IS NOT NULL AND m.move_type IN ('out_invoice','out_refund')""",
                            (company.id, desde, hasta))
        return [self._linea('itbms', 'ITBMS de las facturas = ITBMS de Contabilidad', 'Facturas', facturas,
                            'Contabilidad', float(self.env.cr.fetchone()[0]),
                            'Si el envío lleva ITBMS o no es una DECISIÓN de la contadora (pendiente).')]

    # -- inventario -----------------------------------------------------------------------------------------------

    @api.model
    def _cuadre_inventario(self, company):
        cr = self.env.cr
        cr.execute("""
            WITH q AS (SELECT q.product_id, SUM(q.quantity) cant FROM stock_quant q JOIN stock_location l
                         ON l.id=q.location_id WHERE l.usage='internal' AND q.company_id=%(c)s GROUP BY 1),
                 m AS (SELECT ml.product_id,
                              SUM(CASE WHEN li.usage='internal' THEN ml.quantity ELSE 0 END)
                            - SUM(CASE WHEN lo.usage='internal' THEN ml.quantity ELSE 0 END) cant
                         FROM stock_move_line ml JOIN stock_location lo ON lo.id=ml.location_id
                         JOIN stock_location li ON li.id=ml.location_dest_id
                        WHERE ml.state='done' AND ml.company_id=%(c)s GROUP BY 1)
            SELECT COUNT(*), COALESCE(SUM(ABS(COALESCE(q.cant,0)-COALESCE(m.cant,0))),0)
              FROM q FULL JOIN m ON m.product_id=q.product_id
             WHERE ABS(COALESCE(q.cant,0)-COALESCE(m.cant,0)) > 0.0001""", {'c': company.id})
        n, unidades = cr.fetchone()
        return [self._linea('inventario', 'Inventario: lo que hay en bodega = lo que dicen los movimientos hechos',
                            'Unidades que no cuadran', float(unidades), 'Esperado', 0.0,
                            f'{n} productos con diferencia' if n else '')]


class DcasaCuadreLinea(models.TransientModel):
    _name = 'dcasa.cuadre.linea'
    _description = 'Una revisión del cuadre contable'
    _order = 'sequence, id'

    revision_id = fields.Many2one('dcasa.cuadre.revision', ondelete='cascade')
    sequence = fields.Integer()
    name = fields.Char('Qué se revisa')
    a_txt = fields.Char('Una cifra')
    a = fields.Float(digits=(16, 2))
    b_txt = fields.Char('La otra cifra')
    b = fields.Float(digits=(16, 2))
    dif = fields.Float('Diferencia', digits=(16, 2))
    ok = fields.Boolean('Cuadra')
    detalle = fields.Char('Nota')


class DcasaCuadreRevision(models.TransientModel):
    _name = 'dcasa.cuadre.revision'
    _description = 'Cuadre contable'

    desde = fields.Date(required=True, default=lambda self: fields.Date.context_today(self).replace(day=1))
    hasta = fields.Date(required=True, default=fields.Date.context_today)
    linea_ids = fields.One2many('dcasa.cuadre.linea', 'revision_id', 'Revisiones')
    resumen = fields.Char(readonly=True)

    def action_revisar(self):
        self.ensure_one()
        if not self.env.user.has_group('account.group_account_user'):
            raise AccessError(self.env._('El cuadre contable es de contabilidad y Gerencia.'))
        lineas = self.env['dcasa.cuadre']._cuadre(self.desde, self.hasta, self.env.company)
        self.linea_ids = [fields.Command.clear()] + [fields.Command.create({
            'sequence': i, 'name': ln['nombre'], 'a_txt': ln['a_txt'], 'a': ln['a'], 'b_txt': ln['b_txt'],
            'b': ln['b'], 'dif': ln['dif'], 'ok': ln['ok'], 'detalle': ln['detalle']})
            for i, ln in enumerate(lineas)]
        mal = sum(1 for ln in lineas if not ln['ok'])
        self.resumen = self.env._('Todo cuadra.') if not mal else self.env._('%s revisiones no cuadran.', mal)
        return True

    def _compute_display_name(self):
        # Sin campo «name», Odoo pintaba «modelo,id» en el título del formulario.
        for registro in self:
            registro.display_name = registro._description
