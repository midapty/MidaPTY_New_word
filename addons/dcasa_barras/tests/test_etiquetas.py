"""Etiquetas numeradas del rollo: asignar a un producto, pasarla, reemplazarla, quitarla y que quede historial."""
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..models.etiqueta import DcasaBarrasEtiquetas, codigo_de_etiqueta
from .comun import BarrasCommon


@tagged('post_install', '-at_install')
class TestCodigoDeEtiqueta(BarrasCommon):
    """Qué se lee como una etiqueta (sin base de datos: es una función)."""

    def test_se_guarda_en_mayusculas_y_sin_saltos_de_linea(self):
        for escrito in ('MP0001', 'mp0001', ' mp0001 ', '\r\nmp0001\n'):
            self.assertEqual(codigo_de_etiqueta(escrito), 'MP0001', repr(escrito))

    def test_lo_que_no_es_una_etiqueta(self):
        for malo in (None, '', '   ', 'MP 0001', 'ñandú', 'x' * 64, 'x' * 300, 12, True, ['MP0001'], 'MP\u200b01'):
            self.assertIsNone(codigo_de_etiqueta(malo), repr(malo))

    def test_cualquier_simbolo_del_teclado_vale(self):
        self.assertEqual(codigo_de_etiqueta('a-b_c.1/2'), 'A-B_C.1/2')


@tagged('post_install', '-at_install')
class TestEtiquetas(BarrasCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.a = cls.producto('Zzmesa A de etiqueta', 'ZZT-ETQ-A', precio=50, unidades=3)
        cls.b = cls.producto('Zzmesa B de etiqueta', 'ZZT-ETQ-B', precio=60)
        cls.c = cls.producto('Zzmesa C de etiqueta', 'ZZT-ETQ-C', precio=70)
        cls.Historial = cls.env['dcasa.barras.etiqueta']

    def gerente(self):
        return self.como(self.gerencia)

    def historial(self, codigo):
        return self.Historial.search([('codigo', '=', codigo)], order='id')

    def visto(self, codigo):
        """Lo que la pantalla le mostró a la persona al escanear la etiqueta."""
        r = self.gerente().etiqueta(codigo)
        return {'estado': r['estado'], 'dueno_id': r['producto']['id'] if r['producto'] else False}

    def asignar(self, codigo, producto, confirmar=False, visto=None):
        """``confirmar=True``: la persona vio cómo estaba la etiqueta y está de acuerdo."""
        if confirmar:
            visto = self.visto(codigo)
        return self.gerente().asignar_etiqueta(codigo, producto.id, visto)

    # ------------------------------------------------------------------
    def test_una_etiqueta_nueva_no_es_de_nadie(self):
        r = self.gerente().etiqueta('mp9001')
        self.assertEqual((r['codigo'], r['estado'], r['producto'], r['antes']), ('MP9001', 'libre', None, False))

    def test_asignar_deja_el_numero_como_codigo_de_barras(self):
        r = self.asignar('mp9001', self.a)
        self.assertEqual(r['resultado'], 'ok')
        self.assertEqual((r['etiqueta_anterior'], r['dueno_anterior']), ('', ''))
        self.assertEqual(self.a.barcode, 'MP9001')
        self.assertEqual(r['ficha']['codigo_de_barras'], 'MP9001')
        fila = self.historial('MP9001')
        self.assertEqual([(f.accion, f.producto_id, f.usuario_id) for f in fila],
                         [('asignada', self.a, self.gerencia)])
        self.assertEqual(fila.company_id, self.env.company)
        self.assertEqual(fila.producto_nombre, self.a.display_name)

    def test_el_escaner_encuentra_el_producto_por_su_etiqueta_sin_mirar_mayusculas(self):
        self.asignar('MP9001', self.a)
        for escrito in ('MP9001', 'mp9001'):   # un lector con las mayúsculas invertidas escribe «mp9001»
            r = self.como(self.vendedora).buscar(escrito)
            self.assertEqual((r['resultado'], r['forma']), ('ok', 'codigo_de_barras'), escrito)
            self.assertEqual(r['productos'][0]['id'], self.a.id)

    def test_una_etiqueta_asignada_dice_de_quien_es(self):
        self.asignar('MP9001', self.a)
        r = self.gerente().etiqueta('mp9001')
        self.assertEqual((r['estado'], r['producto']['id']), ('asignada', self.a.id))

    def test_asignar_la_misma_etiqueta_al_mismo_producto_no_hace_nada(self):
        self.asignar('MP9001', self.a)
        r = self.asignar('mp9001', self.a)
        self.assertEqual(r['resultado'], 'igual')
        self.assertEqual(len(self.historial('MP9001')), 1)

    # --- pasarla a otro producto ---------------------------------------------------------------------------------
    def test_pasarla_a_otro_producto_pide_confirmar_y_mientras_no_cambia_nada(self):
        self.asignar('MP9001', self.a)
        r = self.asignar('MP9001', self.b)   # sin que la persona haya visto nada
        self.assertEqual((r['resultado'], r['motivo'], r['dueno']['id']), ('confirmar', 'dueno', self.a.id))
        self.assertEqual((self.a.barcode, self.b.barcode), ('MP9001', False))
        self.assertEqual(len(self.historial('MP9001')), 1)

    def test_pasarla_a_otro_producto_confirmado_deja_al_anterior_sin_etiqueta(self):
        self.asignar('MP9001', self.a)
        r = self.asignar('MP9001', self.b, confirmar=True)
        self.assertEqual((r['resultado'], r['dueno_anterior']), ('ok', self.a.display_name))
        self.assertEqual((self.a.barcode, self.b.barcode), (False, 'MP9001'))
        self.assertEqual(
            [(f.accion, f.producto_id, f.motivo) for f in self.historial('MP9001')],
            [('asignada', self.a, ''),
             ('retirada', self.a, f'Pasó a «{self.b.display_name}»'),
             ('asignada', self.b, f'Venía de «{self.a.display_name}»')])

    def test_la_confirmacion_vale_solo_para_lo_que_la_persona_vio(self):
        """Si otra persona pasó la etiqueta mientras tanto, el clic de confirmar no se la quita al nuevo dueño."""
        self.asignar('MP9001', self.a)
        visto = self.visto('MP9001')                       # la persona ve: «es de A»
        self.asignar('MP9001', self.c, confirmar=True)     # otra persona la pasa a C
        r = self.gerente().asignar_etiqueta('MP9001', self.b.id, visto)
        self.assertEqual((r['resultado'], r['motivo'], r['dueno']['id']), ('confirmar', 'dueno', self.c.id))
        self.assertEqual((self.a.barcode, self.b.barcode, self.c.barcode), (False, False, 'MP9001'))
        self.assertEqual(self.gerente().asignar_etiqueta('MP9001', self.b.id, self.visto('MP9001'))['resultado'], 'ok')
        self.assertEqual((self.b.barcode, self.c.barcode), ('MP9001', False))

    def test_lo_confirmado_como_retirada_no_vale_si_ya_tiene_dueno(self):
        self.asignar('MP9001', self.a)
        self.asignar('MP9002', self.a)                     # MP9001 queda retirada
        visto = self.visto('MP9001')                       # la persona ve: «retirada»
        self.asignar('MP9001', self.c, confirmar=True)     # otra persona la usa otra vez
        r = self.gerente().asignar_etiqueta('MP9001', self.b.id, visto)
        self.assertEqual((r['resultado'], r['motivo']), ('confirmar', 'dueno'))
        self.assertFalse(self.b.barcode)

    def test_una_etiqueta_libre_no_pide_confirmar_aunque_llegue_algo_raro_en_lo_visto(self):
        self.assertEqual(self.gerente().asignar_etiqueta(
            'MP9001', self.a.id, {'estado': 'asignada', 'dueno_id': self.b.id})['resultado'], 'ok')

    def test_lo_visto_tiene_que_ser_lo_que_manda_la_pantalla(self):
        for malo in ('si', 1, True, [], [True], {}, {'estado': 'otra'}, {'estado': ['libre']},
                     {'estado': 'asignada', 'dueno_id': 'x'}, {'estado': 'asignada', 'dueno_id': True},
                     {'estado': 'asignada', 'dueno_id': 1.5}):
            with self.assertUserError('no se entiende'):
                self.gerente().asignar_etiqueta('MP9001', self.a.id, malo)
        self.assertFalse(self.a.barcode)

    def test_las_mayusculas_no_hacen_otro_dueno(self):
        self.asignar('MP9001', self.a)
        r = self.asignar('mp9001', self.b)
        self.assertEqual((r['resultado'], r['motivo']), ('confirmar', 'dueno'))

    def test_un_codigo_en_minusculas_que_ya_tenia_un_producto_tambien_cuenta(self):
        self.a.barcode = 'mp9050'   # puesto a mano antes de las etiquetas, en minúsculas
        r = self.gerente().etiqueta('MP9050')
        self.assertEqual((r['estado'], r['producto']['id']), ('asignada', self.a.id))
        self.assertEqual(self.asignar('MP9050', self.b)['resultado'], 'confirmar')
        self.assertEqual(self.a.barcode, 'mp9050')

    def test_dos_duenos_con_distinta_capitalizacion_se_limpian_los_dos(self):
        self.a.barcode = 'mp9060'
        self.b.barcode = 'MP9060'   # Odoo distingue mayúsculas: pueden coexistir
        self.assertEqual(self.asignar('MP9060', self.c)['resultado'], 'confirmar')
        self.assertEqual(self.asignar('MP9060', self.c, confirmar=True)['resultado'], 'ok')
        self.assertEqual((self.a.barcode, self.b.barcode, self.c.barcode), (False, False, 'MP9060'))

    def test_pasarla_a_un_producto_que_ya_tenia_otra_etiqueta(self):
        """Los dos movimientos juntos: el dueño la suelta y el nuevo deja la suya."""
        self.asignar('MP9001', self.a)
        self.asignar('MP9002', self.b)
        r = self.asignar('MP9001', self.b, confirmar=True)
        self.assertEqual((r['resultado'], r['etiqueta_anterior'], r['dueno_anterior']),
                         ('ok', 'MP9002', self.a.display_name))
        self.assertEqual((self.a.barcode, self.b.barcode), (False, 'MP9001'))
        self.assertEqual([(f.accion, f.producto_id, f.motivo) for f in self.historial('MP9002')],
                         [('asignada', self.b, ''), ('retirada', self.b, 'Reemplazada por MP9001')])
        self.assertEqual([(f.accion, f.producto_id) for f in self.historial('MP9001')],
                         [('asignada', self.a), ('retirada', self.a), ('asignada', self.b)])

    def test_si_el_dueno_esta_archivado_la_etiqueta_sigue_siendo_suya(self):
        self.asignar('MP9001', self.a)
        self.a.action_archive()
        self.assertEqual(self.gerente().etiqueta('MP9001')['estado'], 'asignada')
        self.assertEqual(self.asignar('MP9001', self.b)['resultado'], 'confirmar')
        self.assertEqual(self.asignar('MP9001', self.b, confirmar=True)['resultado'], 'ok')
        self.assertEqual((self.a.barcode, self.b.barcode), (False, 'MP9001'))

    def test_se_puede_asignar_a_un_producto_archivado_y_quitarle_la_etiqueta(self):
        self.b.action_archive()
        self.assertEqual(self.asignar('MP9001', self.b)['resultado'], 'ok')
        self.assertEqual(self.gerente().quitar_etiqueta(self.b.id, 'MP9001')['resultado'], 'ok')
        self.assertFalse(self.b.barcode)

    def test_escanear_la_etiqueta_de_un_producto_archivado_dice_que_esta_archivado(self):
        self.asignar('MP9001', self.a)
        self.a.action_archive()
        for usuario in (self.vendedora, self.gerencia):
            r = self.como(usuario).buscar('mp9001')
            self.assertEqual(r['resultado'], 'no_encontrado')
            self.assertEqual(r['archivado']['producto'], self.a.display_name)
            self.assertFalse(r['retirada'])
        self.assertFalse(self.como(self.vendedora).buscar('MP0000')['archivado'])

    # --- reemplazar y quitar -------------------------------------------------------------------------------------
    def test_reemplazar_la_etiqueta_deja_la_vieja_retirada(self):
        self.asignar('MP9001', self.a)
        r = self.asignar('MP9002', self.a)
        self.assertEqual((r['resultado'], r['etiqueta_anterior']), ('ok', 'MP9001'))
        self.assertEqual(self.a.barcode, 'MP9002')
        self.assertEqual([(f.accion, f.motivo) for f in self.historial('MP9001')],
                         [('asignada', ''), ('retirada', 'Reemplazada por MP9002')])
        viejo = self.gerente().etiqueta('MP9001')
        self.assertEqual(viejo['estado'], 'retirada')
        self.assertEqual(viejo['antes']['producto'], self.a.display_name)
        self.assertEqual(viejo['antes']['motivo'], 'Reemplazada por MP9002')

    def test_escanear_una_etiqueta_retirada_avisa_en_vez_de_decir_solo_que_no_existe(self):
        self.asignar('MP9001', self.a)
        self.asignar('MP9002', self.a)
        for usuario in (self.vendedora, self.gerencia):   # la Vendedora también lo ve
            r = self.como(usuario).buscar('mp9001')
            self.assertEqual(r['resultado'], 'no_encontrado')
            self.assertEqual(r['retirada']['producto'], self.a.display_name)
            self.assertFalse(r['archivado'])
        self.assertFalse(self.como(self.vendedora).buscar('MP9002')['retirada'])
        self.assertFalse(self.como(self.vendedora).buscar('MP0000')['retirada'], 'una etiqueta que nunca existió')

    def test_usar_otra_vez_una_etiqueta_retirada_pide_confirmar(self):
        self.asignar('MP9001', self.a)
        self.asignar('MP9002', self.a)
        r = self.asignar('MP9001', self.c)
        self.assertEqual((r['resultado'], r['motivo']), ('confirmar', 'retirada'))
        self.assertEqual(r['antes']['producto'], self.a.display_name)
        self.assertFalse(self.c.barcode)
        self.assertEqual(self.asignar('MP9001', self.c, confirmar=True)['resultado'], 'ok')
        self.assertEqual(self.c.barcode, 'MP9001')
        self.assertEqual(self.gerente().etiqueta('MP9001')['estado'], 'asignada')

    def test_quitar_la_etiqueta(self):
        self.asignar('MP9001', self.a)
        r = self.gerente().quitar_etiqueta(self.a.id, 'mp9001')
        self.assertEqual((r['resultado'], r['etiqueta_anterior']), ('ok', 'MP9001'))
        self.assertFalse(self.a.barcode)
        self.assertEqual([(f.accion, f.motivo) for f in self.historial('MP9001')],
                         [('asignada', ''), ('retirada', 'Quitada a mano')])
        self.assertEqual(self.gerente().etiqueta('MP9001')['estado'], 'retirada')
        with self.assertUserError('no tiene etiqueta'):
            self.gerente().quitar_etiqueta(self.a.id, 'MP9001')

    def test_quitar_solo_la_etiqueta_que_la_persona_vio(self):
        """Si mientras tanto se le puso otra etiqueta al producto, no se quita la nueva por error."""
        self.asignar('MP9001', self.a)
        self.asignar('MP9002', self.a)
        with self.assertUserError('cambió mientras tanto'):
            self.gerente().quitar_etiqueta(self.a.id, 'MP9001')
        self.assertEqual(self.a.barcode, 'MP9002')
        for malo in ('', 'MP 9002', None, 5):
            with self.assertUserError('etiqueta'):
                self.gerente().quitar_etiqueta(self.a.id, malo)

    # --- lo que no se puede -------------------------------------------------------------------------------------
    def test_lo_que_no_se_lee_como_etiqueta_se_rechaza(self):
        for malo in ('', '   ', 'MP 9001', 'ñandú', 'x' * 64, None, 12, True):
            with self.assertUserError('etiqueta'):
                self.gerente().etiqueta(malo)
            with self.assertUserError('etiqueta'):
                self.asignar(malo, self.a)
        self.assertFalse(self.a.barcode)

    def test_el_producto_tiene_que_ser_un_producto(self):
        for malo in (True, 'abc', None, -1, 99999999):
            with self.assertUserError():
                self.gerente().asignar_etiqueta('MP9001', malo)
            with self.assertUserError():
                self.gerente().quitar_etiqueta(malo, 'MP9001')

    def test_el_codigo_de_un_empaque_no_puede_ser_etiqueta(self):
        self.env['product.uom'].create({
            'uom_id': self.env.ref('uom.product_uom_unit').id, 'product_id': self.b.id, 'barcode': 'MP9100'})
        with self.assertUserError('empaque'):
            self.asignar('mp9100', self.a)
        self.assertFalse(self.a.barcode)

    def test_los_comodines_de_busqueda_no_encuentran_otras_etiquetas(self):
        self.asignar('MP8001', self.a)
        self.asignar('MP8002', self.b)
        self.gerente().quitar_etiqueta(self.b.id, 'MP8002')    # MP8002 retirada
        for escrito in ('MP_001', 'MP_002', 'MP%', 'MP8%', '%', '_'):
            self.assertEqual(self.gerente().etiqueta(escrito)['estado'], 'libre', escrito)
            self.assertFalse(self.como(self.vendedora).buscar(escrito)['retirada'], escrito)
        r = self.asignar('MP_001', self.c)   # un comodín se guarda como texto: no le quita nada a MP8001
        self.assertEqual(r['resultado'], 'ok')
        self.assertEqual((self.a.barcode, self.c.barcode), ('MP8001', 'MP_001'))

    def test_solo_gerencia_asigna_etiquetas(self):
        self.asignar('MP9001', self.a)
        filas = self.Historial.search_count([])
        # El administrador de Inventario sin Productos, el de Productos sin Inventario (este SÍ puede escribir el
        # producto: solo la regla de Gerencia lo frena), la Vendedora y quien no usa Inventario: nada de esto.
        visto = {'estado': 'asignada', 'dueno_id': self.a.id}
        for usuario in (self.solo_inventario, self.solo_productos, self.vendedora, self.sin_inventario):
            barras = self.como(usuario)
            for llamada in (lambda b: b.etiqueta('MP9001'), lambda b: b.asignar_etiqueta('MP9001', self.b.id, visto),
                            lambda b: b.asignar_etiqueta('MP9003', self.b.id),
                            lambda b: b.quitar_etiqueta(self.a.id, 'MP9001')):
                with self.assertRaises(AccessError, msg=usuario.login):
                    llamada(barras)
        self.assertEqual((self.a.barcode, self.b.barcode), ('MP9001', False))
        self.assertEqual(self.Historial.search_count([]), filas)

    def test_etiqueta_no_ve_lo_de_otra_empresa(self):
        otra = self.env['res.company'].create({'name': 'Otra empresa de prueba'})
        ajeno = self.producto('Zzajeno', 'ZZT-AJENO', barcode='MP7001', company_id=otra.id)
        self.Historial.sudo().create({
            'codigo': 'MP7002', 'accion': 'retirada', 'producto_nombre': 'Ajeno', 'company_id': otra.id})
        self.assertEqual(ajeno.barcode, 'MP7001')
        for codigo in ('MP7001', 'MP7002'):
            self.assertEqual(self.gerente().etiqueta(codigo)['estado'], 'libre', codigo)

    def test_un_fallo_a_medias_no_deja_nada_a_medias(self):
        self.asignar('MP9001', self.a)
        original = DcasaBarrasEtiquetas._anotar_etiqueta

        def falla_al_ultimo(modelo, codigo, accion, producto, motivo):
            if accion == 'asignada':
                raise UserError('falla de prueba')
            return original(modelo, codigo, accion, producto, motivo)

        with patch.object(DcasaBarrasEtiquetas, '_anotar_etiqueta', falla_al_ultimo), \
                self.assertRaisesRegex(UserError, 'falla de prueba'):
            self.asignar('MP9001', self.b, confirmar=True)
        self.a.invalidate_recordset()
        self.b.invalidate_recordset()
        self.assertEqual((self.a.barcode, self.b.barcode), ('MP9001', False), 'el dueño no se queda sin etiqueta')
        self.assertEqual(len(self.historial('MP9001')), 1, 'ni el historial a medias')

    # --- el historial ve todos los cambios del código de barras, vengan de donde vengan --------------------------
    def test_borrar_el_codigo_en_la_ficha_deja_la_etiqueta_retirada(self):
        self.asignar('MP9001', self.a)
        self.a.with_user(self.gerencia).write({'barcode': False})
        self.assertEqual([(f.accion, f.motivo, f.usuario_id) for f in self.historial('MP9001')],
                         [('asignada', '', self.gerencia),
                          ('retirada', 'Cambiada en la ficha del producto', self.gerencia)])
        self.assertEqual(self.gerente().etiqueta('MP9001')['estado'], 'retirada')
        self.assertTrue(self.como(self.vendedora).buscar('MP9001')['retirada'])

    def test_cambiar_el_codigo_desde_la_ficha_de_la_plantilla_tambien_queda(self):
        self.asignar('MP9001', self.a)
        self.a.product_tmpl_id.with_user(self.gerencia).write({'barcode': 'MP9777'})
        self.assertEqual(self.a.barcode, 'MP9777')
        self.assertEqual([f.accion for f in self.historial('MP9001')], ['asignada', 'retirada'])
        self.assertEqual([(f.accion, f.producto_id) for f in self.historial('MP9777')], [('asignada', self.a)])

    def test_cambiar_solo_las_mayusculas_no_anota_nada(self):
        self.asignar('MP9001', self.a)
        self.a.write({'barcode': 'mp9001'})
        self.assertEqual(len(self.historial('MP9001')), 1)
        self.a.write({'name': 'Otro nombre'})
        self.assertEqual(len(self.historial('MP9001')), 1)

    def test_eliminar_el_producto_deja_la_etiqueta_retirada(self):
        efimero = self.producto('Zzefimero', 'ZZT-EFI')
        self.asignar('MP9001', efimero)
        nombre = efimero.display_name
        efimero.unlink()
        self.assertEqual([(f.accion, f.motivo, f.producto_nombre) for f in self.historial('MP9001')],
                         [('asignada', '', nombre), ('retirada', 'El producto se eliminó', nombre)])
        r = self.gerente().etiqueta('MP9001')
        self.assertEqual((r['estado'], r['antes']['producto']), ('retirada', nombre))

    def test_eliminar_un_producto_sin_etiqueta_no_anota(self):
        filas = self.Historial.search_count([])
        self.producto('Zzefimero2', 'ZZT-EFI2').unlink()
        self.assertEqual(self.Historial.search_count([]), filas)

    # --- historial ----------------------------------------------------------------------------------------------
    def test_el_historial_no_se_edita_ni_se_borra_ni_se_crea_a_mano(self):
        self.asignar('MP9001', self.a)
        fila = self.historial('MP9001')
        for usuario in (self.gerencia, self.env.ref('base.user_admin')):
            with self.assertRaises(UserError):
                fila.with_user(usuario).write({'motivo': 'otro'})
            with self.assertRaises(UserError):
                fila.with_user(usuario).unlink()
        # Con sudo no hay ACL: solo el bloqueo propio del modelo lo impide (y es un aviso, no un error de permisos).
        with self.assertRaises(UserError) as editar:
            fila.sudo().write({'codigo': 'MP0000'})
        with self.assertRaises(UserError) as borrar:
            fila.sudo().unlink()
        self.assertIs(type(editar.exception), UserError)
        self.assertIs(type(borrar.exception), UserError)
        for usuario in (self.gerencia, self.vendedora):
            with self.assertRaises(AccessError):
                self.Historial.with_user(usuario).create(
                    {'codigo': 'MP9999', 'accion': 'asignada', 'producto_nombre': 'falso'})

    def test_la_vendedora_lee_el_historial_pero_solo_de_su_empresa(self):
        self.asignar('MP9001', self.a)
        otra = self.env['res.company'].create({'name': 'Otra empresa de prueba'})
        self.Historial.sudo().create({
            'codigo': 'MP7777', 'accion': 'retirada', 'producto_nombre': 'Ajeno', 'company_id': otra.id})
        vistos = self.Historial.with_user(self.vendedora).search([]).mapped('codigo')
        self.assertIn('MP9001', vistos)
        self.assertNotIn('MP7777', vistos)
        self.assertFalse(self.como(self.vendedora).buscar('MP7777')['retirada'], 'tampoco avisa de lo ajeno')

    def test_buscar_por_nombre_trae_la_etiqueta_que_ya_tiene(self):
        self.asignar('MP9001', self.a)
        encontrados = {p['id']: p for p in self.como(self.vendedora).buscar_por_nombre('zzmesa')}
        self.assertEqual(encontrados[self.a.id]['codigo_de_barras'], 'MP9001')
        self.assertEqual(encontrados[self.b.id]['codigo_de_barras'], '')
