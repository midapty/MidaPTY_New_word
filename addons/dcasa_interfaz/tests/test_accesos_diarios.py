"""Lo de todos los días, a un clic (pedido del dueño, 2027-01-01: «accesos directos, íconos, intuitividad… menos
ruido, todo ubicado de forma más cómoda»).

* El Inicio abre con los accesos a «Pedidos» y «Clientes» (lo que más se abre) y separa los accesos de todos los días
  de los de revisar el negocio.
* «Buscar en todo» busca de verdad en todo: clientes, productos y pedidos, además de las pantallas.
* Ningún botón del saludo queda con solo un dibujo en la computadora («Ver la tienda» lleva su nombre).
"""
from odoo import Command
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tools.misc import file_path

from .test_inicio_por_rol import ESPERAR_JS, crear_usuario

PARA_REVISAR = {'marketing', 'rotacion', 'valor_inventario', 'resumen_contable'}


def leer(ruta):
    with open(file_path(ruta), encoding='utf-8') as archivo:
        return archivo.read()


@tagged('post_install', '-at_install')
class TestAccesosDiariosEnElServidor(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.gerencia = crear_usuario(cls.env, 'gerencia_accesos', 'dcasa_base.group_gerencia')
        cls.vendedora = crear_usuario(cls.env, 'vendedora_accesos', 'dcasa_base.group_vendedora')
        cls.interno = crear_usuario(cls.env, 'interno_accesos', 'base.group_user')

    def atajos(self, usuario):
        return self.env['dcasa.tablero'].with_user(usuario).obtener_datos()['atajos']

    def test_pedidos_y_clientes_van_primero(self):
        atajos = self.atajos(self.gerencia)
        claves = [a['clave'] for a in atajos]
        self.assertEqual(claves[:4], ['pedidos', 'clientes', 'productos', 'facturas'])
        pedidos, clientes = atajos[0], atajos[1]
        self.assertEqual((pedidos['titulo'], pedidos['accion'], pedidos['vista']),
                         ('Pedidos', 'sale.action_orders', 'list'))
        self.assertEqual((clientes['titulo'], clientes['accion']), ('Clientes', 'contacts.action_contacts'))
        # Abren la misma pantalla que su menú: no hay dos «Pedidos» distintos.
        self.assertEqual(self.env.ref('sale.menu_sale_order').action, self.env.ref('sale.action_orders'))
        self.assertEqual(self.env.ref('contacts.res_partner_menu_contacts').action,
                         self.env.ref('contacts.action_contacts'))

    def test_cada_acceso_dice_si_es_de_todos_los_dias_o_de_revisar(self):
        atajos = self.atajos(self.gerencia)
        for atajo in atajos:
            self.assertIn(atajo.get('grupo'), ('dia', 'revisar'), atajo['clave'])
            self.assertEqual(atajo['grupo'] == 'revisar', atajo['clave'] in PARA_REVISAR, atajo['clave'])

    def test_solo_sale_lo_que_la_persona_tiene_en_su_menu(self):
        visibles = self.env['ir.ui.menu'].with_user(self.interno)._visible_menu_ids()
        claves = {a['clave'] for a in self.atajos(self.interno)}
        self.assertEqual('pedidos' in claves, self.env.ref('sale.menu_sale_order').id in visibles)
        self.assertEqual('clientes' in claves, self.env.ref('contacts.res_partner_menu_contacts').id in visibles)
        self.assertNotIn('pedidos', claves, 'quien no vende no tiene Pedidos')
        self.assertIn('pedidos', {a['clave'] for a in self.atajos(self.vendedora)})


@tagged('post_install', '-at_install')
class TestAccesosDiariosEnElCodigo(TransactionCase):

    def test_el_inicio_separa_lo_de_revisar(self):
        xml = leer('dcasa_interfaz/static/src/xml/inicio.xml')
        self.assertIn('class="o_dcasa_atajos_grupo"', xml)
        js = leer('dcasa_interfaz/static/src/js/inicio.js')
        self.assertIn('get atajosPorGrupo()', js)
        self.assertIn('titulo_de_grupo: "Para revisar el negocio"', js)

    def test_ver_la_tienda_lleva_su_nombre(self):
        xml = leer('dcasa_interfaz/static/src/xml/inicio.xml')
        self.assertIn('<span class="o_dcasa_ver_tienda_texto">Ver la tienda</span>', xml)

    def test_buscar_en_todo_tiene_quien_busque_las_fichas(self):
        js = leer('dcasa_interfaz/static/src/js/buscar_en_todo.js')
        for trozo in ('"res.partner"', '"product.template"', '"sale.order"', 'namespace: "/"', 'name_search'):
            self.assertIn(trozo, js)
        self.assertNotIn('Odoo', js.split('*/', 1)[1])


@tagged('post_install', '-at_install')
class TestAccesosDiariosEnElNavegador(HttpCase):

    def test_buscar_en_todo_encuentra_un_cliente_y_el_inicio_abre_pedidos(self):
        cliente = self.env['res.partner'].create({'name': 'Zulema Buscada Entodo'})
        producto = self.env['product.product'].create({'name': 'Zapatero buscado entodo', 'list_price': 10.0})
        pedido = self.env['sale.order'].create({
            'partner_id': cliente.id,
            'order_line': [Command.create({'product_id': producto.id, 'product_uom_qty': 1})]})
        pedido.action_confirm()
        cuerpo = '(async () => {' + ESPERAR_JS + r"""
    const celular = window.innerWidth < 768;
    await esperar(() => document.querySelector('.o_dcasa_inicio .o_dcasa_atajo'), 'los accesos del Inicio');
    // 1. Los accesos: Pedidos y Clientes primero; lo de revisar, aparte y con su título.
    igual(textos('.o_dcasa_atajo strong').slice(0, 2), ['Pedidos', 'Clientes'], 'los primeros accesos');
    const titulo = document.querySelector('.o_dcasa_atajos .o_dcasa_atajos_grupo');
    if (!titulo || titulo.textContent.trim() !== 'Para revisar el negocio') {
        throw new Error('falta el título de lo de revisar');
    }
    const despues = textos('.o_dcasa_atajos_grupo ~ .o_dcasa_atajo strong');
    for (const nombre of ['Pedidos', 'Clientes', 'Productos', 'Facturas']) {
        if (despues.includes(nombre)) { throw new Error(nombre + ' es de todos los días'); }
    }
    if (!despues.length) { throw new Error('bajo el título van los accesos de revisar'); }
    // 2. «Ver la tienda» dice lo que es: con su nombre escrito donde cabe (1520 px o más) y, si no, con su nombre para
    //    el puntero y el lector de pantalla. En la computadora los botones del saludo van en UN renglón.
    const tienda = document.querySelector('.o_dcasa_ver_tienda');
    const rotulo = tienda.querySelector('.o_dcasa_ver_tienda_texto');
    if (!rotulo) { throw new Error('«Ver la tienda» sin nombre'); }
    if ((rotulo.getBoundingClientRect().width > 40) !== (window.innerWidth >= 1520)) {
        throw new Error('el nombre de «Ver la tienda» se escribe desde 1520 px: ' + window.innerWidth);
    }
    if (tienda.getAttribute('aria-label') !== 'Ver la tienda' || tienda.title !== 'Ver la tienda') {
        throw new Error('«Ver la tienda» sin nombre accesible');
    }
    if (!celular) {
        const altos = new Set([...document.querySelectorAll('.o_dcasa_inicio_accesos > .btn')]
            .map((b) => Math.round(b.getBoundingClientRect().top)));
        if (altos.size !== 1) { throw new Error('los botones del saludo van en un renglón: ' + [...altos]); }
    }
    // 3. Un solo botón relleno en el Inicio: el de «Por hacer» ya no compite con «Nueva venta».
    for (const boton of document.querySelectorAll('.o_dcasa_tarea_boton')) {
        const fondo = getComputedStyle(boton).backgroundColor;
        if (fondo === 'rgb(15, 30, 61)') { throw new Error('el botón de «Por hacer» no va relleno: ' + fondo); }
    }
    // 4. Buscar en todo: el nombre de una clienta la encuentra y la abre.
    (await esperar(() => document.querySelector('.o_dcasa_barra_buscar'),
                   'el buscador')).click();
    const caja = await esperar(() => document.querySelector('.o_command_palette_search input'), 'la caja de buscar');
    if (/men[uú]/i.test(caja.placeholder)) { throw new Error('la caja no habla de «menús»: ' + caja.placeholder); }
    const escribir = async (texto) => {
        caja.value = '/' + texto;
        caja.dispatchEvent(new InputEvent('input', {bubbles: true}));
    };
    await escribir('Zulema Buscada');
    await esperar(() => [...document.querySelectorAll('.o_command_palette .o_command')]
        .find((el) => el.textContent.includes('Zulema Buscada Entodo')), 'la clienta en los resultados');
    await escribir('Zapatero buscado');
    await esperar(() => [...document.querySelectorAll('.o_command_palette .o_command')]
        .find((el) => el.textContent.toLowerCase().includes('zapatero buscado entodo')), 'el producto');
    await escribir('""" + pedido.name + r"""');
    await esperar(() => [...document.querySelectorAll('.o_command_palette .o_command')]
        .find((el) => el.textContent.includes('""" + pedido.name + r"""')), 'el pedido en los resultados');
    await escribir('Zulema Buscada');
    (await esperar(() => [...document.querySelectorAll('.o_command_palette .o_command')]
        .find((el) => el.textContent.includes('Zulema Buscada Entodo')), 'la clienta otra vez')).click();
    await esperar(() => document.querySelector('.o_form_view') && !document.querySelector('.o_command_palette'),
                  'la ficha de la clienta');
    await esperar(() => /Zulema Buscada Entodo/i.test(document.querySelector('.o_form_view').textContent
        + [...document.querySelectorAll('.o_form_view input')].map((i) => i.value).join(' ')), 'el nombre en la ficha');
    console.log('test successful');
})();
"""
        for tamano in ('1440x900', '1600x900', '390x844'):
            with self.subTest(tamano=tamano):
                self.browser_size = tamano
                self.browser_js('/odoo/action-dcasa_interfaz.action_dcasa_inicio', cuerpo, login='admin')

    def test_el_acceso_a_pedidos_abre_la_lista_y_sus_filtros_se_leen_enteros(self):
        cuerpo = '(async () => {' + ESPERAR_JS + r"""
    (await esperar(() => document.querySelector('.o_dcasa_inicio .o_dcasa_atajo_pedidos'), 'acceso a Pedidos')).click();
    await esperar(() => document.querySelector('.o_list_view .o_searchview_dropdown_toggler'), 'la lista de pedidos');
    if (!/orders/.test(window.location.pathname)) { throw new Error('no abrió Pedidos: ' + window.location.pathname); }
    document.querySelector('.o_searchview_dropdown_toggler').click();
    await esperar(() => document.querySelector('.o_search_bar_menu .o_menu_item'), 'el menú de filtros');
    const renglones = '.o_search_bar_menu .o_menu_item, .o_search_bar_menu .text-truncate';
    const cortados = [...document.querySelectorAll(renglones)]
        .filter((el) => el.scrollWidth > el.clientWidth + 1).map((el) => el.textContent.trim());
    if (cortados.length) { throw new Error('filtros cortados con puntos: ' + cortados.join(' | ')); }
    console.log('test successful');
})();
"""
        self.browser_size = '1440x900'
        self.browser_js('/odoo/action-dcasa_interfaz.action_dcasa_inicio', cuerpo, login='admin')
