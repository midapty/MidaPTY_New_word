"""Los pares de color del pago, con la fórmula WCAG (la misma de los informes de Feuxui): texto ≥ 4.5:1, borde de un
campo y ícono ≥ 3:1. Los colores se leen del propio ``pago.scss`` y de los tokens de la marca de ``dcasa.scss`` (no se
copian aquí): si alguien cambia un tono y el par deja de cumplir, esta prueba lo dice. Y la marca de MidaPTY: el pago no
usa nada de las tiendas de origen (azul, amarillo, Anton, Oswald, Inter), la letra sobre
el
acento es la oscura, y no hay degradados ni sombras."""
import re
from pathlib import Path

from odoo.tests import TransactionCase, tagged

SCSS = Path(__file__).resolve().parent.parent / 'static' / 'src' / 'scss'
BLANCO = '#FFFFFF'
TEXTO = '#0F1E3D'
ACENTO = '#F3E3A6'


def luminancia(color):
    canales = [int(color.lstrip('#')[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canales)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a, b):
    claro, oscuro = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


def tokens():
    """Las variables de color de tokens.scss (los tokens de la marca), dcasa.scss y pago.scss (con sus alias),
    ya resueltas a #RRGGBB."""
    brutos = {}
    for archivo in ('tokens.scss', 'dcasa.scss', 'pago.scss'):
        for nombre, valor in re.findall(r'^\$([a-z0-9-]+):\s*([^;/]+?);', (SCSS / archivo).read_text(), re.M):
            brutos[nombre] = valor.strip()
    resueltos = {}
    for nombre, bruto in brutos.items():
        valor = bruto
        while valor.startswith('$') and valor[1:] in brutos:
            valor = brutos[valor[1:]]
        if re.fullmatch(r'#[0-9A-Fa-f]{6}', valor):
            resueltos[nombre] = valor.upper()
    return resueltos


def mezcla(color, sobre, parte):
    """``color`` al ``parte`` (0 a 1) sobre ``sobre``: como el ``mix()`` de SCSS."""
    a = [int(color.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(sobre.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4)]
    return '#' + ''.join(f'{round(x * parte + y * (1 - parte)):02X}' for x, y in zip(a, b, strict=True))


@tagged('post_install', '-at_install')
class TestContrasteDelPago(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.c = tokens()

    def test_los_tokens_del_pago_existen_y_son_los_de_la_marca(self):
        for nombre in ('pago-tinta', 'pago-gris', 'pago-enlace', 'pago-accion', 'pago-en-accion', 'pago-accion-encima',
                       'pago-filo', 'pago-borde', 'pago-borde-campo', 'pago-elegida', 'pago-encima', 'pago-panel',
                       'pago-campo', 'pago-insignia', 'pago-icono', 'pago-apagado', 'pago-apagado-letra',
                       'pago-error', 'pago-error-fondo'):
            self.assertIn(nombre, self.c, '$' + nombre)
        c = self.c
        # Los de la paleta provisional (primary_variables.scss), tal cual.
        self.assertEqual((c['pago-tinta'], c['pago-accion'], c['pago-en-accion']), (TEXTO, ACENTO, TEXTO),
                         'el botón de pagar: acento con letra oscura')
        self.assertEqual((c['pago-enlace'], c['pago-filo'], c['pago-panel'], c['pago-elegida']),
                         ('#8A6D12', '#A8841C', '#FFFFFF', '#FCF8E9'))
        # Los ya mezclados son los de la marca: el acento al pasar el puntero es el `$bc-accent-hover` de tokens.scss
        # (mix al 88 % con el fondo), y `muted`, `line` y `control` son el texto al 70, 12 y 55 % sobre el fondo.
        self.assertEqual(c['pago-accion-encima'], mezcla(ACENTO, c['bc-bg'], .88))
        self.assertEqual(c['pago-gris'], mezcla(TEXTO, c['bc-bg'], .70))
        self.assertEqual(c['pago-borde'], mezcla(TEXTO, c['bc-bg'], .12))
        self.assertEqual(c['pago-borde-campo'], mezcla(TEXTO, c['bc-bg'], .55))
        self.assertEqual(c['pago-encima'], mezcla(c['pago-panel'], c['pago-elegida'], .5))

    def test_todo_texto_llega_a_4_5_a_1(self):
        c = self.c
        pares = [
            ('tinta sobre el fondo de la página', c['pago-tinta'], c['bc-bg']),
            ('tinta sobre la superficie (lista y resumen)', c['pago-tinta'], c['pago-panel']),
            ('tinta sobre la fila elegida', c['pago-tinta'], c['pago-elegida']),
            ('tinta sobre la fila bajo el puntero', c['pago-tinta'], c['pago-encima']),
            ('gris sobre el fondo (líneas del total, ayuda por WhatsApp)', c['pago-gris'], c['bc-bg']),
            ('gris sobre la superficie', c['pago-gris'], c['pago-panel']),
            ('gris sobre la fila elegida (ayuda del método)', c['pago-gris'], c['pago-elegida']),
            ('gris sobre la fila bajo el puntero', c['pago-gris'], c['pago-encima']),
            ('texto de ejemplo de un campo (placeholder)', c['pago-gris'], c['pago-campo']),
            ('enlace sobre el fondo', c['pago-enlace'], c['bc-bg']),
            ('enlace sobre la superficie (resumen plegable, «Editar»)', c['pago-enlace'], c['pago-panel']),
            ('«Aplicar» oscuro sobre el campo', c['pago-tinta'], c['pago-campo']),
            ('«Aplicar» oscuro sobre la fila elegida', c['pago-tinta'], c['pago-elegida']),
            ('texto del botón de pagar (oscuro sobre acento)', c['pago-en-accion'], c['pago-accion']),
            ('texto del botón de pagar bajo el puntero', c['pago-en-accion'], c['pago-accion-encima']),
            ('cantidad oscuro en la insignia suave', c['pago-tinta'], c['pago-insignia']),
            ('«Modo de prueba» oscuro sobre el fondo', c['pago-tinta'], c['pago-elegida']),
            ('antetítulo de la entrega (suave fuerte) sobre la superficie', c['pago-icono'], c['pago-panel']),
            ('«El pago no se completó» sobre el fondo', c['pago-error'], c['bc-bg']),
            ('«El pago no se completó» sobre la superficie', c['pago-error'], c['pago-panel']),
            ('botón de pagar sin método elegido', c['pago-apagado-letra'], c['pago-apagado']),
        ]
        for nombre, texto, fondo in pares:
            with self.subTest(par=nombre):
                self.assertGreaterEqual(contraste(texto, fondo), 4.5, f'{nombre}: {texto} sobre {fondo}')

    def test_la_marca_de_midapty_llega_a_aa(self):
        """Los tokens de la marca de ``dcasa.scss``: la letra azul marino sobre el blanco, el dorado claro (botón) y el
        dorado
        (bandas) llega a 4.5; el dorado de TEXTO chico (#8A6D12) llega a 4.5 sobre blanco y sobre lo elegido; el dorado
        aprobado de la lámina (#A8841C) solo llega a 3 (bordes, íconos y texto grande, nunca letra chica), y los dos
        rellenos dorados no sirven de letra."""
        c = self.c
        for nombre, esperado in (('bc-fg', '#0F1E3D'), ('bc-bg', '#FFFFFF'), ('bc-accent', '#F3E3A6'),
                                 ('bc-sage', '#C9A227'), ('bc-accent-strong', '#8A6D12'), ('bc-accent-edge',
                                     '#A8841C')):
            self.assertEqual(c[nombre], esperado, nombre)
        for nombre, texto, fondo in (('letra sobre el fondo', c['bc-fg'], c['bc-bg']),
                                     ('letra sobre el botón (dorado claro)', c['bc-fg'], c['bc-accent']),
                                     ('letra sobre la banda (dorado)', c['bc-fg'], c['bc-sage']),
                                     ('dorado de texto sobre el fondo', c['bc-accent-strong'], c['bc-bg']),
                                     ('dorado de texto sobre lo elegido', c['bc-accent-strong'], c['pago-elegida'])):
            self.assertGreaterEqual(contraste(texto, fondo), 4.5, nombre)
        self.assertGreaterEqual(contraste(c['bc-accent-edge'], c['bc-bg']), 3.0, 'borde e ícono dorados')
        self.assertLess(contraste(c['bc-accent-edge'], c['bc-bg']), 4.5, 'el aprobado no es para letra chica')
        for relleno in ('bc-accent', 'bc-sage'):
            self.assertLess(contraste(c[relleno], c['bc-bg']), 3.0, f'{relleno} es relleno, nunca letra ni borde')

    def test_bordes_e_iconos_llegan_a_3_a_1(self):
        c = self.c
        pares = [
            ('borde del campo del código de descuento', c['pago-borde-campo'], c['pago-campo']),
            ('radio sin elegir sobre la superficie', c['pago-borde-campo'], c['pago-panel']),
            ('radio elegido (oscuro)', c['pago-tinta'], c['pago-campo']),
            ('el filo acento de la fila elegida sobre la fila', c['pago-filo'], c['pago-elegida']),
            ('el filo acento sobre la superficie de al lado', c['pago-filo'], c['pago-panel']),
            ('candado e íconos de estado sobre el fondo', c['pago-icono'], c['pago-elegida']),
            ('ícono de fallo sobre su recuadro', c['pago-error'], c['pago-error-fondo']),
        ]
        for nombre, trazo, fondo in pares:
            with self.subTest(par=nombre):
                self.assertGreaterEqual(contraste(trazo, fondo), 3.0, f'{nombre}: {trazo} sobre {fondo}')

    def test_la_marca_el_pago_es_de_tommalo_plano_y_sin_nada_de_d_casa(self):
        archivos = ('pago.scss', '../../../../dcasa_pago_tilopay/static/src/scss/tilopay.scss',
                    '../../../../dcasa_pago_yappy/static/src/scss/yappy.scss')
        for archivo in archivos:
            ruta = SCSS / archivo
            if not ruta.exists():
                continue
            codigo = ruta.read_text()
            sin_comentarios = re.sub(r'//[^\n]*', '', re.sub(r'/\*.*?\*/', '', codigo, flags=re.S))
            with self.subTest(archivo=ruta.name):
                for de_dcasa in ('#1340B1', '#FED00F', '#0E2A6B', '#0F3591', '#1B2233', '#4A5163', 'ANTON', 'OSWALD',
                                 "'INTER'", '"INTER"'):
                    self.assertNotIn(de_dcasa, sin_comentarios.upper(), f'{ruta.name}: quedó {de_dcasa} de D\'CASA')
                self.assertNotIn('gradient', sin_comentarios, 'sistema plano: sin degradados')
                self.assertNotIn('text-shadow', sin_comentarios)
                self.assertNotIn('drop-shadow', sin_comentarios)
                for sombra in re.findall(r'box-shadow:\s*([^;]+);', sin_comentarios):
                    valor = sombra.replace('!important', '').strip()
                    self.assertTrue(valor == 'none' or re.fullmatch(r'(inset )?0 0 0 \d+px [^,]+', valor),
                                    f'solo anillos planos (sin desenfoque): {sombra}')
        pago = (SCSS / 'pago.scss').read_text()
        # Los titulares van como frase: la única caja alta del pago es el antetítulo de la entrega (12 px, .14em).
        self.assertEqual(pago.count('text-transform: uppercase'), 1)
        # La letra blanca nunca va sobre el acento: en el pago, lo que va sobre $pago-accion es $pago-en-accion
        # (oscuro).
        for bloque in re.findall(r'background: \$pago-accion;[^}]*', pago):
            self.assertNotIn('#fff', bloque.lower())
            self.assertNotIn('$bc-blanco', bloque)
