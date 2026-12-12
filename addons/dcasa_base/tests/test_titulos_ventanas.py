"""Los títulos de formulario nunca deben salir como «modelo,id» (p. ej. «dcasa.cuadre.revision,4»).

Odoo usa el campo ``name`` (o ``_rec_name``) como título del registro. Un modelo sin ese campo
y sin ``_compute_display_name`` pinta «modelo,id» arriba del formulario. Este test recorre TODAS
las acciones de ventana que traen los módulos ``dcasa_*`` y ``website_dcasa`` y falla si el título
de un registro nuevo (o de uno ya guardado) sale con esa forma.
"""
from odoo.tests import TransactionCase, tagged

# Los ajustes estándar de Odoo (res.config.settings) no muestran título de registro.
SALVO = {'res.config.settings'}


@tagged('post_install', '-at_install')
class TestTitulosVentanas(TransactionCase):

    def _acciones_propias(self):
        datos = self.env['ir.model.data'].search([
            ('model', '=', 'ir.actions.act_window'), '|',
            ('module', '=like', 'dcasa\\_%'), ('module', '=', 'website_dcasa')])
        acciones = self.env['ir.actions.act_window'].browse(datos.mapped('res_id')).exists()
        return acciones.filtered(lambda a: a.res_model in self.env and a.res_model not in SALVO)

    def test_titulo_nunca_es_modelo_coma_id(self):
        acciones = self._acciones_propias()
        self.assertTrue(acciones, 'No se encontró ninguna acción de ventana propia.')
        malos = []
        for modelo in sorted(set(acciones.mapped('res_model'))):
            Modelo = self.env[modelo]
            candidatos = [Modelo.new({})]
            existente = Modelo.search([], limit=1) if not Modelo._transient else Modelo.browse()
            if existente:
                candidatos.append(existente)
            for registro in candidatos:
                titulo = registro.display_name or ''
                if titulo.startswith(modelo + ','):
                    malos.append('%s -> %s' % (modelo, titulo))
                    break
        self.assertFalse(malos, 'Títulos de formulario con el nombre técnico (falta _rec_name o '
                         '_compute_display_name):\n  ' + '\n  '.join(malos))

    def test_titulo_del_cuadre_es_legible(self):
        if 'dcasa.cuadre.revision' not in self.env:
            self.skipTest('dcasa_cuadre no está instalado')
        revision = self.env['dcasa.cuadre.revision'].create({})
        self.assertEqual(revision.display_name, 'Cuadre contable')
