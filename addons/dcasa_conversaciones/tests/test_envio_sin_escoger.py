"""Cuándo ``cotizar_envio`` no le manda una lista para escoger (traído de la tienda hermana, 2026-12-30): dio su
barriada con su corregimiento, solo dijo el distrito, o todos los lugares que se llaman así cuestan lo mismo. Y «José»
y «Jose» son el mismo lugar para el cliente."""
import json

from odoo.tests import tagged

from .test_envios_juan import EnviosJuanCase


@tagged('post_install', '-at_install')
class TestEnvioSinHacerlaEscoger(EnviosJuanCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Lugar = cls.env['dcasa.envio.lugar'].with_user(cls.gerencia)

    def test_su_barriada_y_su_corregimiento_en_cualquier_orden(self):
        barriada = self.Lugar.create({'name': 'Loma Ficticia', 'tipo': 'barrio', 'corr': '30 de Prueba',
                                      'dist': 'Panamá', 'km': 20.0})
        self.Lugar.create([{'name': nombre, 'tipo': 'referencia', 'corr': '30 de Prueba', 'dist': 'Panamá', 'km': km}
                           for nombre, km in (('parque de Loma Ficticia', 21.0), ('Mini Super Loma Ficticia', 30.0))])
        for texto in ('La 30 de prueba _ loma ficticia', 'Loma Ficticia, 30 de Prueba', 'barriada loma ficticia'):
            with self.subTest(texto=texto):
                datos = self.envio(lugar=texto)
                self.assertEqual((datos['estado'], datos['lugar']['lugar_id']), ('precio', barriada.id), datos)

    def test_solo_el_distrito_pregunta_la_barriada_sin_lista_ni_precio(self):
        self.Lugar.create([{'name': f'Sector {n} de Pueblo Ficticio', 'tipo': 'barrio', 'corr': f'Zona {n}',
                            'dist': 'Pueblo Ficticio', 'km': 20.0 + n} for n in range(1, 5)])
        datos = self.envio(lugar='soy de pueblo ficticio')
        self.assertEqual(datos['estado'], 'pedir_barriada', datos)
        self.assertEqual(datos['frase_para_el_cliente'], 'Sí llegamos a Pueblo Ficticio. ¿En qué barriada o sector '
                                                         'está?')
        self.assertNotIn('$', json.dumps(datos, ensure_ascii=False))
        self.assertNotIn('opciones', datos)

    def test_solo_el_distrito_sin_ningun_precio_no_dice_que_llegamos(self):
        self.Lugar.create([{'name': f'Sector {n} de Valle Remoto', 'tipo': 'barrio', 'corr': f'Zona {n}',
                            'dist': 'Valle Remoto', 'km': 900.0 + n} for n in range(1, 4)])
        datos = self.envio(lugar='vivo en valle remoto')
        self.assertEqual(datos['estado'], 'pedir_barriada', datos)
        self.assertNotIn('llegamos', datos['frase_para_el_cliente'])
        self.assertIn('Valle Remoto', datos['frase_para_el_cliente'])

    def test_si_todos_cuestan_lo_mismo_no_se_le_hace_escoger(self):
        lugares = self.Lugar.create([
            {'name': f'{antes}Rincón Simulado', 'tipo': tipo, 'corr': corr, 'dist': 'Panamá', 'km': 22.0}
            for antes, tipo, corr in (('Farmacia ', 'referencia', 'Monte Prisma'),
                                      ('Altos de ', 'barrio', 'Parque Lejano'))])
        datos = self.envio(lugar='rincon simulado')
        self.assertEqual((datos['estado'], datos['lugar']['lugar_id']), ('precio', lugares[1].id), datos)
        self.assertIn('no le preguntes cuál', datos['instruccion'])
        self.assertNotIn('_todos_iguales', json.dumps(datos))
        lugares[0].sudo().km = 45.0                         # uno cuesta distinto: hay que preguntar cuál
        self.assertEqual(self.envio(lugar='rincon simulado')['estado'], 'varios')

    def test_con_una_palabra_que_no_es_del_lugar_no_se_supone_el_precio(self):
        self.Lugar.create([{'name': f'Rincón Simulado {n}', 'tipo': 'barrio', 'corr': 'Monte Prisma', 'dist': 'Panamá',
                            'km': 22.0} for n in ('A1', 'B2')])
        self.assertNotEqual(self.envio(lugar='rincon simulado de los pinos')['estado'], 'precio')

    def test_en_distintos_distritos_sigue_la_lista(self):
        datos = self.envio(lugar='ensayo')
        self.assertEqual(datos['estado'], 'varios')

    def test_con_y_sin_tilde_es_el_mismo_lugar(self):
        # Otro «qué es» (barrio y edificio): con el mismo, la calculadora no deja agregar el segundo.
        self.Lugar.create([{'name': nombre, 'tipo': tipo, 'corr': 'Monte Prisma', 'dist': 'Panamá', 'km': km}
                           for nombre, tipo, km in (('Villa José Ficticia', 'barrio', 22.0),
                                                    ('Villa Jose Ficticia', 'edificio', 45.0))])
        datos = self.envio(lugar='villa jose ficticia')
        self.assertEqual(datos['estado'], 'no_encontrado', datos)
        self.assertEqual(datos['motivo'], 'mismo_nombre', 'los ve iguales y no cuestan lo mismo: ningún precio')
