"""Brian al día con el negocio (2026-12-13): pedidos por estado, cuadre, cuenta de chofer, inventario, ofertas,
abono por precio y «cómo hago». Todo de lectura, salvo liquidar_chofer (sensible: lo confirma una persona)."""
from odoo import Command
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

NUEVAS = {
    'pedidos_por_estado': 'lectura', 'cuadre_contable': 'lectura', 'cuenta_de_chofer': 'lectura',
    'liquidar_chofer': 'sensible', 'inventario_y_conteos': 'lectura', 'ofertas_activas': 'lectura',
    'abono_por_precio': 'lectura', 'como_hago': 'lectura',
}


@tagged('post_install', '-at_install')
class TestBrianNegocio(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Usuarios = cls.env['res.users'].with_context(no_reset_password=True)

        def usuario(login, *grupos):
            return Usuarios.create({'name': login, 'login': login, 'group_ids': [
                Command.set([cls.env.ref(g).id for g in ('base.group_user', *grupos)])]})

        cls.vendedora = usuario('bn_vendedora', 'dcasa_base.group_vendedora')
        cls.jefe = usuario('bn_jefe', 'dcasa_base.group_gerencia', 'base.group_system')

    def ejecutar(self, usuario, nombre, argumentos=None):
        return self.env['brian.herramientas'].with_user(usuario).ejecutar(nombre, argumentos or {})

    def datos(self, usuario, nombre, argumentos=None):
        respuesta = self.ejecutar(usuario, nombre, argumentos)
        self.assertTrue(respuesta.get('ok'), respuesta)
        return respuesta['datos']

    def instalado(self, modulo):
        return self.env['ir.module.module']._get(modulo).state == 'installed'

    def test_niveles(self):
        todas = self.env['brian.herramientas']._todas()
        for nombre, nivel in NUEVAS.items():
            self.assertEqual(todas[nombre]['nivel'], nivel, nombre)

    def test_la_vendedora_no_ve_el_dinero_de_los_choferes_ni_el_cuadre(self):
        nombres = {e['name'] for e in self.env['brian.herramientas'].with_user(self.vendedora).catalogo()}
        for permitida in ('pedidos_por_estado', 'ofertas_activas', 'abono_por_precio', 'como_hago'):
            self.assertIn(permitida, nombres)
        for prohibida in ('cuadre_contable', 'cuenta_de_chofer', 'liquidar_chofer', 'inventario_y_conteos'):
            self.assertNotIn(prohibida, nombres)
            self.assertFalse(self.ejecutar(self.vendedora, prohibida, {'chofer': 'x'})['ok'])

    def test_liquidar_chofer_pide_confirmacion(self):
        if not self.instalado('dcasa_choferes_auto'):
            self.skipTest('dcasa_choferes_auto no está instalado')
        respuesta = self.ejecutar(self.jefe, 'liquidar_chofer', {'chofer': 'Nadie'})
        self.assertTrue(respuesta.get('requiere_confirmacion'), respuesta)

    def test_el_prompt_sabe_lo_del_negocio_y_no_trae_nombres_ajenos(self):
        fijo = self.env['brian.conversacion']._sistema_fijo()
        for texto in ('El envío NO cuenta como venta', 'pedidos_por_estado', 'como_hago', 'abono_por_precio',
                      'Seguimiento de ventas', 'cuadre_contable'):
            self.assertIn(texto, fijo)
        for ajeno in ('pana', 'casas', 'Tafi', 'Crediviva'):
            self.assertNotIn(ajeno, fijo)

    def test_como_hago_cuenta_un_paso_a_la_vez(self):
        if not self.instalado('dcasa_guia'):
            self.skipTest('dcasa_guia no está instalado')
        uno = self.datos(self.jefe, 'como_hago', {'tarea': 'cambiar un producto a un cliente'})
        self.assertEqual(uno['paso'], 1)
        self.assertGreater(uno['de'], 1)
        self.assertIn('Devolver al stock', uno['que_hacer_ahora'])
        self.assertIn('sigue', uno)
        dos = self.datos(self.jefe, 'como_hago', {'tarea': 'cambiar un producto a un cliente', 'paso': 2})
        self.assertEqual(dos['paso'], 2)
        self.assertNotEqual(uno['que_hacer_ahora'], dos['que_hacer_ahora'])
        malo = self.ejecutar(self.jefe, 'como_hago', {'tarea': 'cambiar un producto a un cliente', 'paso': 99})
        self.assertFalse(malo['ok'])

    def test_como_hago_cotizacion_devolucion_y_envio_traen_pasos(self):
        from odoo.addons.dcasa_guia.models import guia as G
        tareas = {t['id']: t for t in G.cargar_catalogo()['tareas']}
        for clave in ('cotizacion-nueva', 'devolucion-cliente', 'envio-cuanto-cuesta', 'cambio-de-producto'):
            self.assertTrue(tareas[clave].get('pasos'), clave)

    def test_como_hago_sin_resultado_no_inventa(self):
        if not self.instalado('dcasa_guia'):
            self.skipTest('dcasa_guia no está instalado')
        datos = self.datos(self.jefe, 'como_hago', {'tarea': 'zzzz qqqq'})
        self.assertIn('No encontré', datos['resultado'])

    def test_pedidos_por_estado(self):
        if not self.instalado('dcasa_pedidos'):
            self.skipTest('dcasa_pedidos no está instalado')
        datos = self.datos(self.vendedora, 'pedidos_por_estado')
        self.assertIn('por_estado', datos)
        datos = self.datos(self.jefe, 'pedidos_por_estado', {'estado': 'por_enviar'})
        self.assertEqual(datos['estado_pedido'], 'Por enviar')
        self.assertFalse(self.ejecutar(self.jefe, 'pedidos_por_estado', {'estado': 'inventado'})['ok'])

    def test_cuadre_contable(self):
        if not self.instalado('dcasa_cuadre'):
            self.skipTest('dcasa_cuadre no está instalado')
        datos = self.datos(self.jefe, 'cuadre_contable', {'periodo': 'este_mes'})
        self.assertTrue(datos['revisiones'])
        self.assertIn('resumen', datos)

    def test_inventario_ofertas_y_abono(self):
        if self.instalado('dcasa_existencias'):
            datos = self.datos(self.jefe, 'inventario_y_conteos')
            self.assertIn('decisiones_de_la_duena', datos)
        if self.instalado('dcasa_impulso'):
            datos = self.datos(self.vendedora, 'ofertas_activas')
            self.assertIn('tienda_de_impulso', datos)
        if self.instalado('dcasa_abono_precio'):
            datos = self.datos(self.vendedora, 'abono_por_precio', {'precio': 40})
            self.assertIn('abono', datos)
            self.assertIn('plazo_de_entrega', datos)

    def test_cuenta_de_chofer_que_no_existe(self):
        if not self.instalado('dcasa_choferes_auto'):
            self.skipTest('dcasa_choferes_auto no está instalado')
        respuesta = self.ejecutar(self.jefe, 'cuenta_de_chofer', {'chofer': 'Nadie Existe'})
        self.assertFalse(respuesta['ok'])
        self.assertIn('No encontré', respuesta['error'])
