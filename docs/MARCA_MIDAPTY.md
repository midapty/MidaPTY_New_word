# Marca de MidaPTY

La marca está **aprobada** (lámina de logo de la dueña). Este documento es el contrato: colores, letra, reglas de uso y
contraste. El nombre «MidaPTY» sale de una sola fuente en el código (la configuración de la empresa y del sitio), nunca
fijo en las plantillas; este documento solo trata de la imagen.

## Colores

| Papel | Color | Se usa para | Nunca para |
|---|---|---|---|
| Azul marino | `#0F1E3D` | Letra, títulos, enlaces, íconos, aro de foco, fondos oscuros (banda de campaña, panel de noche) | |
| Dorado | `#C9A227` | **Relleno y detalles**: bandas, insignias, filetes, el trazo de la «M» del logo | Letra ni borde fino (2.4 sobre blanco) |
| Dorado claro | `#F3E3A6` | **Brillos** y fondos suaves de la tienda (en el panel, el botón principal pasó al dorado `#C9A227`, 2026-12-12: un solo dorado), con letra azul marino encima | Letra ni borde (1.3 sobre blanco) |
| Blanco | `#FFFFFF` | Fondo de página, tarjetas y superficies | |
| **Dorado de texto** | `#8A6D12` | Letra pequeña dorada: enlaces de acción, «ahorras $X», etiquetas, precio de premio | |
| Dorado aprobado de la lámina | `#A8841C` | «PTY» del logo, **títulos grandes (≥ 24 px)**, bordes e íconos (3.5) | Letra pequeña (3.5 no llega a 4.5) |

`#8A6D12` es un color **derivado** del dorado aprobado (el mismo tono, más oscuro) para que la letra pequeña cumpla AA:
sobre blanco da 4.91. Es la letra de la etiqueta de la propia lámina.

Derivados (mezclas medidas, no colores nuevos de marca):

| Papel | Valor | Cómo sale |
|---|---|---|
| Botón al pasar el puntero | `#F5E9B8` | dorado claro con 20 % de blanco (letra marino 13.4) |
| Botón pulsado | `#DCCF9C` | dorado claro con 10 % de azul marino (letra marino 11.5) |
| Fondo de lo elegido | `#FCF8E9` | dorado claro al 25 % sobre blanco (letra marino 15.5) |
| Letra de apoyo | `#576277` | azul marino al 70 % sobre blanco (6.1) |
| Letra de apoyo fuerte | `#3F4B64` | azul marino al 80 % (8.7) |
| Borde de lo que se toca | `#7B8394` | azul marino al 55 % (3.8) |
| Líneas que separan | `#E2E4E8` | azul marino al 12 % |
| Fondo hundido (cabecera de tabla) | `#F5F6F7` | azul marino al 4 % |
| Verde «bien» (estados) | `#53735C` | no es de la marca: es de estados, se queda |

**En el panel, de día (aprobado por el dueño el 2026-12-31):** los colores de la marca son los mismos; cambia cómo se usan.
El botón principal y lo elegido van en **azul marino con letra blanca** (`--dc-naranja`/`--dc-en-naranja`, 16.5), uno solo
relleno por pantalla; los demás botones, blancos con borde suave. El **dorado queda de detalle** (`--dc-oro` con letra marino
`--dc-en-oro`: «Crear», los números en pastilla, la barra de hoy, la primera barra de un gráfico). El fondo de la página es
gris muy claro y las tarjetas van blancas, sin borde. La tienda (la web) no cambia. Hojas: `dcasa_interfaz/static/src/scss/zzz_moderno.scss`.

Modo oscuro del panel: fondo `#0E1118`, superficie `#141821` (azul marino con poca saturación a propósito: así no gira con
el principal de otra empresa), letra blanca, botón dorado claro con letra azul marino, bordes e íconos `#C9A227`.

## Contraste (AA) y cómo se vigila

| Combinación | Contraste | AA |
|---|---|---|
| Azul marino sobre blanco | 16.5 | sí |
| Azul marino sobre dorado claro (botón) | 12.8 | sí |
| Azul marino sobre dorado (banda) | 6.8 | sí |
| `#8A6D12` sobre blanco | 4.91 | sí (letra pequeña) |
| `#8A6D12` sobre `#FCF8E9` | 4.6 | sí |
| `#A8841C` sobre blanco | 3.5 | solo texto grande (≥ 24 px, o 18.7 px en negrita), bordes e íconos |
| Dorado `#C9A227` o dorado claro sobre blanco | 2.4 y 1.3 | no: son relleno |

Las pruebas lo fijan en cada módulo (`website_dcasa/tests/test_pago_contraste.py`, `test_diseno.py`, `test_accesibilidad.py`,
`dcasa_interfaz/tests/test_marca_panel.py`, `test_modo_oscuro.py` y las `test_marca.py` de catálogo, Mi cuenta, Buscar con
foto, chat de la tienda, Socios, Camila, cookies y acceso del equipo). Antes de aprobar un color nuevo se mide con
`dcasa_interfaz/marca/colores.py` (`contraste(a, b)`), que es la misma cuenta WCAG 2.1 de las pruebas.

## Letra

**Poppins**, autoalojada (SIL OFL 1.1, licencia en `static/src/fonts/OFL-Poppins.txt`). **Sin Google Fonts**: ni `@import` ni
`preconnect` a `fonts.googleapis.com` o `fonts.gstatic.com` (una prueba lo vigila).

* **Bold (700)**: el logo y los titulares.
* **Regular (400)**: todos los textos.
* Los pesos intermedios que pide el CSS se **mapean**: 500 se dibuja con Regular y 600 con Bold (cada `@font-face` declara un
  rango, `400 500` y `600 700`). No se cargaron Medium ni SemiBold (si la dueña los quiere, se agregan archivos y se parten
  los rangos).
* Archivos: `Poppins-Regular-latin.woff2` y `Poppins-Bold-latin.woff2` (español completo) y sus `-latin-ext` de respaldo, en
  `addons/website_dcasa/static/src/fonts/` (sitio) y `addons/dcasa_base/static/src/fonts/` (panel y páginas sueltas). Los PDF
  (wkhtmltopdf no lee woff2) usan `Poppins-Regular.ttf` y `Poppins-Bold.ttf` de `dcasa_base`.
* Los correos llevan `Poppins, Arial, Helvetica, sans-serif`: los clientes de correo casi nunca cargan la letra web, y
  Arial es el respaldo.
* Titulares como frase (nunca en mayúsculas); antetítulos de 12 px en mayúsculas.

## Logo, favicon e íconos

| Qué | Archivo |
|---|---|
| Logo completo (fondo transparente, para blanco) | `addons/dcasa_base/static/img/logo-principal.svg` (copia en `website_dcasa/static/src/img/`) y `logo.png` (1136 × 256, el de la empresa, el sitio y Odoo) |
| Logo en negativo (sobre azul marino) | `addons/dcasa_base/static/img/logo-negativo.svg` |
| Logo para correos | `addons/dcasa_base/static/img/logo_correo.png` (300 px de ancho) |
| Monograma («M» dorada con destello ✦) | `monograma.svg` y `monograma.png`; `monograma-negativo.svg` (sobre cuadrado azul marino) |
| Favicon del sitio | `website_dcasa/static/src/img/favicon.png` (512), `favicon.svg`, `favicon.ico`; Odoo saca el del sitio de `website.favicon` |
| Íconos de la pantalla de inicio y de la app | `addons/dcasa_base/static/img/icono/` (`logo-192`, `logo-512`, `logo-maskable-*`, `apple-touch-icon`; `insignia-96`, la «M» blanca de la barra de avisos). Los usan la tienda, el panel, la app de los choferes y las páginas sueltas (`dcasa_base.icono_inicio`): ningún módulo lleva copia propia |

* La **cabecera del sitio** y la del pago muestran el logo **en imagen** (`logo-principal.svg`, con el nombre del sitio como
  `alt`), no el nombre escrito. En el editor sigue el campo del logo de Odoo.
* Los **íconos de apps** salen del **monograma**, no del logo con letras (una palabra ancha sale diminuta en un cuadrado):
  `python scripts/iconos_de_la_marca.py` (necesita `cairosvg`) regenera `monograma.png`, los íconos, la insignia y el favicon del
  sitio.
* Reglas del logo: sobre blanco, «Mida» azul marino y «PTY» `#A8841C` (es texto grande: el logo); sobre azul marino, «Mida»
  blanco y «PTY» `#C9A227`. No se recolorea ni se deforma.

## Dónde se cambia (un solo lugar por cosa)

| Qué | Dónde |
|---|---|
| Paleta y letra del sitio (Odoo) | `addons/website_dcasa/static/src/scss/primary_variables.scss` (paleta `midapty`) y `dcasa.scss` (tokens `$bc-*`) |
| Letra autoalojada del sitio | `addons/website_dcasa/static/src/scss/fuentes.scss` |
| Panel: variables de Odoo | `addons/dcasa_base/static/src/scss/primary_variables.scss` (y `backend.scss`, la letra) |
| Panel: tokens propios `--dc-*` | `addons/dcasa_interfaz/static/src/scss/tokens.scss`; de noche, `static/src/oscuro/` |
| Panel: colores de fábrica y giro por empresa | `addons/dcasa_interfaz/marca/colores.py` ([MARCA_DEL_PANEL.md](MARCA_DEL_PANEL.md)) |
| Colores de facturas, correos y reportes | `addons/dcasa_base/data/res_company_data.xml` (`#0F1E3D` y `#C9A227`) |
| Logo y favicon del sitio | `addons/website_dcasa/data/website_data.xml` |

`res_company_data.xml` y `website_data.xml` son `noupdate="1"`: no se vuelven a aplicar en una base ya creada. Por eso hay
migraciones que ponen la marca nueva una sola vez, respetando lo que la dueña haya cambiado: `dcasa_base` 19.0.1.13.0
(colores de la empresa y logo), `website_dcasa` 19.0.1.23.0 (logo y favicon del sitio) y `dcasa_interfaz` 19.0.1.5.0 (colores
de fábrica del panel). En una base nueva los datos ya salen con la marca.

## Reglas

1. El dorado claro y el dorado son **relleno**: nunca letra ni borde. Encima va el azul marino, nunca blanco.
2. La letra dorada pequeña es `#8A6D12`. El `#A8841C` solo en títulos grandes, logo, bordes e íconos.
3. Un solo lugar por cosa (tabla de arriba): los demás módulos toman esos valores.
4. Si se cambia un color, se actualizan en el mismo cambio las pruebas de contraste y las referencias visuales
   (`scripts/actualizar_referencias_visuales.sh`).

## Pendiente de la dueña

* El fondo de página es blanco; la lámina usa `#F7F5EF` solo en el tablero. Si lo quiere crema, es un valor (`$bc-bg` y
  `--dc-crema`).
* Ícono de perfil: se hizo el cuadrado azul marino con la «M» dorada (más legible chico); la lámina muestra también un círculo
  dorado claro con «M» azul marino.
* Imagen para compartir en redes (`og`): falta una con el logo y una frase aprobada.
* Pesos Medium y SemiBold de Poppins (hoy 500 → Regular y 600 → Bold).
