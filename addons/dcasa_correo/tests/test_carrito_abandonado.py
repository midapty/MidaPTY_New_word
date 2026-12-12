"""El correo del carrito abandonado (plantilla de Odoo) llega en tuteo y con la marca, nunca en «usted» ni en inglés."""
import re

from odoo.tests import TransactionCase, tagged

USTED = ('Dejó', 'su carrito', 'Quiere', 'quiere completar', 'Continúe', 'Resume order', 'You left')


@tagged('post_install', '-at_install')
class TestCarritoAbandonado(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        producto = cls.env['product.product'].create({'name': 'CREMA HIDRATANTE', 'list_price': 10})
        cliente = cls.env['res.partner'].create({'name': 'Cliente de prueba', 'email': 'c@example.com'})
        cls.orden = cls.env['sale.order'].create({
            'partner_id': cliente.id, 'website_id': cls.env.ref('website.default_website').id,
            'order_line': [(0, 0, {'product_id': producto.id})]})
        cls.plantilla = cls.env.ref('website_sale.mail_template_sale_cart_recovery')

    def _textos(self, idioma):
        plantilla = self.plantilla.with_context(lang=idioma)
        cuerpo = str(plantilla._render_field('body_html', self.orden.ids)[self.orden.id])
        asunto = plantilla._render_field('subject', self.orden.ids)[self.orden.id]
        return asunto, re.sub(r'<[^>]+>', ' ', cuerpo)

    def test_tuteo_en_todos_los_idiomas(self):
        for idioma in ('es_419', 'en_US'):
            asunto, texto = self._textos(idioma)
            self.assertEqual(asunto, 'Dejaste productos en tu carrito', idioma)
            self.assertIn('¿Quieres terminar tu compra?', texto, idioma)
            self.assertIn('Seguir con mi compra', texto, idioma)
            self.assertIn('Crema Hidratante', texto, idioma)
            for frase in USTED:
                self.assertIsNone(re.search(r'\b%s\b' % re.escape(frase), asunto + texto), f'{idioma}: «{frase}»')

    def test_el_boton_lleva_al_carrito_con_su_acceso(self):
        cuerpo = str(self.plantilla._render_field('body_html', self.orden.ids)[self.orden.id])
        self.assertIn('/shop/cart?id=%s' % self.orden.id, cuerpo)
        self.assertIn('access_token=', cuerpo)
