"""La factura fiscal la puede emitir una sociedad aparte del nombre de la tienda.

La tienda vende y entrega su comprobante con su nombre comercial; la factura fiscal ante la DGI la emite otra
sociedad, con su razón social y su RUC. Esos datos van solo al XML de la DGI y al bloque de la factura electrónica
impresa: nunca al comprobante ni al encabezado o pie de los documentos.
"""
from lxml import etree

from odoo.addons.dcasa_fe_pa.models import catalogos as C
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import FeComun

NS = {'d': C.NAMESPACE}
RAZON = 'SOCIEDAD EMISORA DE PRUEBA, S.A.'
RUC = '155799999-2-2026'
FISCAL = {'l10n_pa_fe_razon_social': RAZON, 'l10n_pa_fe_ruc': RUC, 'l10n_pa_fe_dv': '12',
          'l10n_pa_fe_direccion': 'Calle fiscal 9, Ciudad de Panamá', 'l10n_pa_fe_correo': 'fiscal@example.com'}


@tagged('post_install', '-at_install')
class TestEmisorFiscalAparte(FeComun):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # La tienda no tiene RUC en su ficha: solo su nombre comercial.
        cls.company.write({'vat': False, 'l10n_pa_dv': False})

    def test_sin_ficha_aparte_el_emisor_es_la_empresa(self):
        self.company.write({'vat': '155700001-2-2026', 'l10n_pa_dv': '45'})
        ficha = self.company._l10n_pa_fe_emisor_ficha()
        self.assertFalse(ficha['aparte'])
        self.assertEqual((ficha['nombre'], ficha['ruc'], ficha['dv']), (self.company.name, '155700001-2-2026', '45'))

    def test_la_dgi_recibe_la_sociedad_y_el_comprobante_solo_el_nombre_de_la_tienda(self):
        self.company.write(FISCAL)
        self._activar('autorizar')
        factura = self._factura(self.contribuyente)
        doc = factura.l10n_pa_fe_documento_ids
        raiz = etree.fromstring(doc.payload.encode())
        self.assertEqual(raiz.findtext('d:gDGen/d:gEmis/d:dNombEm', namespaces=NS), RAZON)
        self.assertEqual(raiz.findtext('d:gDGen/d:gEmis/d:gRucEmi/d:dRuc', namespaces=NS), RUC)
        self.assertEqual(raiz.findtext('d:gDGen/d:gEmis/d:gRucEmi/d:dDV', namespaces=NS), '12')
        self.assertEqual(raiz.findtext('d:gDGen/d:gEmis/d:dDirecEm', namespaces=NS), 'Calle fiscal 9, Ciudad de Panamá')
        self.assertEqual(raiz.findtext('d:gDGen/d:gEmis/d:dCorElectEmi', namespaces=NS), 'fiscal@example.com')
        self.assertTrue(C.cufe_valido(doc.cufe))

        # Antes de autorizarse, lo impreso es el comprobante: solo el nombre de la tienda.
        comprobante = self._render(factura)
        self.assertIn(self.company.name, comprobante)
        for dato in (RAZON, RUC, 'Calle fiscal 9', 'fiscal@example.com'):
            self.assertNotIn(dato, comprobante)

        self.env['dcasa.fe.documento']._cron_procesar()
        self.assertEqual(doc.estado, 'autorizado')
        self.assertEqual((doc.emisor_nombre, doc.emisor_ruc, doc.emisor_dv), (RAZON, RUC, '12'))
        fiscal = self._render(factura)
        self.assertIn(f'Emisor: <span>{RAZON}</span>', fiscal)
        self.assertIn(RUC, fiscal)
        # La dirección y el correo fiscales viajan en el XML, no en el papel de la tienda.
        self.assertNotIn('fiscal@example.com', fiscal)

        # Editar la ficha después no cambia lo que ya fue a la DGI.
        self.company.l10n_pa_fe_razon_social = 'OTRA, S.A.'
        self.assertIn(RAZON, self._render(factura))

    def test_ficha_aparte_incompleta_dice_que_falta(self):
        self.company.write({'l10n_pa_fe_ruc': RUC})
        self._activar()
        factura = self._factura(self.contribuyente, publicar=False)
        with self.assertRaises(UserError) as error:
            factura.action_post()
        mensaje = str(error.exception)
        self.assertIn('El emisor fiscal no tiene razón social.', mensaje)
        self.assertIn('El emisor fiscal no tiene DV.', mensaje)
        self.assertIn('El emisor fiscal no tiene dirección.', mensaje)
        self.assertNotIn('La empresa no tiene RUC', mensaje, 'Con ficha aparte la tienda no necesita RUC propio')
        self.assertEqual(factura.state, 'draft')

    def test_dv_fiscal_son_digitos(self):
        with self.assertRaises(ValidationError):
            self.company.l10n_pa_fe_dv = 'AB'
