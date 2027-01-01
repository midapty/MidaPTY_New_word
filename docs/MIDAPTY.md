# MidaPTY: de dónde sale esta base y qué está decidido

MidaPTY es una tienda en línea de Panamá (belleza, hogar y salud). Un proveedor de Dropi surte la mercadería.
Este repositorio es **solo la base**: se prepara todo y **no se despliega** hasta que el cliente pague Cloudflare.

El nombre visible sale de **una sola fuente** (`NEGOCIO_NOMBRE`: empresa y sitio de Odoo, y variable del edge).
Nunca se escribe fijo en plantillas ni en Python; ver «Cero D'CASA visible» en `CLAUDE.md`.

## De dónde viene (SHA base, para traer mejoras después)

Este repositorio es privado: aquí sí se nombra la tienda de referencia. Nada de esto sale en páginas, correos,
facturas ni mensajes.

| Molde | Repositorio | SHA base |
|---|---|---|
| Tienda de referencia (principal) | `juanarrietabusiness-pixel/System-Baby-Cale` | `7739044df878c1619054ef6ea1b46aad1ad75bdd` |
| Tienda de referencia (original) | `dcasapty/D_Casa_new_word` | `d928a82e500400fe933a9251ae9a63cf0ee325a9` |
| Último commit compartido | | `d2ba8caf` |

Primer commit limpio: sin historial de los moldes, para no arrastrar datos de otros clientes. Para traer mejoras:
`git diff <SHA base>..<SHA nuevo>` en la tienda de referencia, y se aplican a mano o con `git apply` descartando lo que
traiga datos de ese negocio (REPLICAR.md §8).

## Qué se mantiene como espejo de la tienda de referencia

Los módulos `dcasa_*` y `website_dcasa` siguen la tienda de referencia para poder traer sus mejoras. Por eso se
conservan los identificadores técnicos `dcasa_*` (módulos, modelos, campos, rutas, parámetros). Lo que **no** se
espeja es todo lo que ve una persona: eso sale del nombre del negocio y de textos neutros.

## Qué se hizo

- Nombres de Cloudflare propios: Workers `midapty`, `midapty-staging`, `midapty-chatbot(-staging)`,
  `midapty-puente-wa(-staging)`, repositorio de imagen `midapty-odoo`, buckets `midapty-production` y
  `midapty-staging`. Sin dominio (`"routes": []`) y subdominio `workers.dev` como `SUBDOMINIO-PENDIENTE`.
  Excepción: las sales criptográficas del puente de WhatsApp (`tommalo-puente-wa/...`) no se cambian, o se
  invalidaría la sesión guardada.
- Cookies y cabeceras técnicas neutras en Odoo y en el edge: `tienda_personal` (se sigue leyendo `dcasa_personal`),
  `__Host-tienda_puerta`, `X-Tienda-Cache/Estado/Borde/Puerta*`.
- Factura y QR: el código del flete es `FLETE` (con migración desde el nombre anterior) y el QR del documento vive
  en `/doc/<TIPO>/<REF>` (la ruta vieja `/dcasa/doc/...` responde 301). El edge trata `/doc/` igual: sin caché.
- Catálogo vacío: la instalación no carga productos. Categorías: Belleza, Hogar, Salud y Otros (las del proveedor); en la
  tienda, además, Ropa, Joyería, Juguetes y sus subcategorías (docs/CATALOGO.md).
- Sin páginas de marketing de otros negocios (beneficios, historia, tips, preguntas frecuentes, testimonios).
- Marca provisional neutra: [MARCA_MIDAPTY.md](MARCA_MIDAPTY.md). Nombre de fábrica en los datos: «Mi negocio»;
  el arranque lo reemplaza por `NEGOCIO_NOMBRE`.
- Prefijo técnico `dcasa_` conservado (REPLICAR.md §4.2).

## Decisiones

| Tema | Estado |
|---|---|
| Nombre | **MidaPTY** (así se escribe), leído de `NEGOCIO_NOMBRE` |
| Repositorio | Privado; pregunta 7 de [PENDIENTES_DEL_CLIENTE.md](PENDIENTES_DEL_CLIENTE.md) |
| Todo lo demás (ITBMS, tienda física, desde dónde despacha, logo, colores, precios, dominio) | **PENDIENTE**: [PENDIENTES_DEL_CLIENTE.md](PENDIENTES_DEL_CLIENTE.md) |

Los interruptores de identidad están en `docker/negocio.env` con un valor seguro y reversible hasta que el cliente decida.
