# Plan de Tommalo en tres etapas

Escrito el 2026-11-29 con lo que dijo la persona dueña. Cada dato de «qué ya existe» se comprobó en el código
(se nombra el archivo); lo que no se pudo comprobar o no existe se dice así. Nada de esto está desplegado.

## La idea, en pocas palabras

Tommalo **es proveedor en Panamá**: compra en China, trae la mercadería a Panamá y la vende como proveedor. Quiere
llevar al cliente final igual que hace D'CASA: con su propia tienda en línea. Después quiere vendedores propios y
externos. Y a futuro, ser **mejor que Dropi**: una plataforma donde otras tiendas vendan lo de Tommalo.

| Etapa | Qué es | Cuándo |
|---|---|---|
| 1 | Tommalo como **una tienda más** para el comprador final | **Ahora** (todo listo para esta etapa) |
| 2 | **Vendedores** propios y externos, cada uno con su enlace, bajo la marca de Tommalo | Después de la etapa 1 |
| 3 | **Plataforma de proveedores** con API para otras tiendas (mejor que Dropi) | A futuro. **No se construye ahora** |

---

## Etapa 1 — Tienda para el comprador final (ahora)

**Qué ya existe en el código**

- La tienda web: `addons/website_dcasa/` (portada, categorías Belleza/Hogar/Salud/Otro, carrito, pago, páginas legales) y
  `addons/dcasa_tienda_borde/` (la tienda rápida en el borde de Cloudflare, `edge/src/handler.ts`).
- El catálogo con productos y variantes: `addons/dcasa_catalogo/` (hoy vacío a propósito). El cargador del catálogo del
  proveedor ya está listo y probado con datos de ejemplo: `addons/dcasa_catalogo/origen.py` y
  `scripts/cargar_catalogo_origen.py` (ver [CATALOGO.md](CATALOGO.md)).
- Formas de pago hoy: **Transferencia bancaria**, **Yappy** (`addons/dcasa_pago_yappy/`, [YAPPY.md](YAPPY.md)) y
  **Tilopay** con tarjeta (`addons/dcasa_pago_tilopay/`, [TILOPAY.md](TILOPAY.md)). Las claves las pone la persona en
  Cloudflare ([PASO_A_PASO_CLAVES.md](PASO_A_PASO_CLAVES.md)); sin claves no cobran.
- Entregas: `addons/dcasa_envios/` ([ENVIOS.md](ENVIOS.md)) y la ubicación del cliente en el mapa
  (`addons/dcasa_ubicacion/`; necesita las claves de mapas).
- Cuenta del cliente y puntos Socios: `addons/dcasa_mi_cuenta/`, `addons/dcasa_socios/`.
- Factura y factura electrónica de Panamá: `addons/dcasa_invoice/`, `addons/dcasa_fe_pa/` ([FACTURA_ELECTRONICA.md](FACTURA_ELECTRONICA.md)).
- Atención por chat: Brian en la tienda (`addons/dcasa_brian_tienda/`) y Juan por WhatsApp/Instagram (`juan/`, `puente-wa/`).
- Anuncios: catálogo y eventos para Meta (`addons/dcasa_meta_catalogo/`, `addons/dcasa_meta_eventos/`).

**Tommalo hoy como «venta 100 % en línea»**: el sistema apaga solo «Pago en la tienda» y «Retiro en tienda» cuando no hay
tienda física (`addons/website_dcasa/models/tienda.py`, parámetro `website_dcasa.sin_tienda_fisica`, que `docker/negocio.env`
deja en 1). Eso deja transferencia, Yappy, tarjeta y el **pago contra entrega** (pagar al recibir), que la persona dueña pidió el
2026-11-29: está construido, encendido y se puede apagar; sus reglas están por confirmar (pregunta 16 de
[PENDIENTES_DEL_CLIENTE.md](PENDIENTES_DEL_CLIENTE.md) y [el diseño](superpowers/specs/2026-11-29-pago-contra-entrega-diseno.md)).

**Los tres precios de cada producto (decisión de la persona dueña, 2026-11-29).** Por variante (hay productos con
precio distinto por talla), desde la etapa 1:

| Precio | Qué es | Dónde vive | Quién lo ve |
|---|---|---|---|
| **Costo** | Lo que le cuesta cada unidad traída de China, puesto en Panamá | `standard_price` de Odoo; lo llena Gerencia; al cargar el catálogo queda **vacío** | Solo Gerencia y administradores |
| **Precio para revendedores** | El precio al que se vende a otras tiendas (el de Dropi, que Tommalo sigue usando); informativo para llevar Dropi y la tienda ordenados | `dcasa_precio_revendedor` (`addons/dcasa_base/models/product.py`); al cargar sale de `costo_proveedor` del origen | Solo Gerencia y administradores |
| **Precio de venta** | El precio público (el «sugerido» que se pone en Dropi) | `lst_price`/`list_price` de Odoo; al cargar sale de `precio_sugerido` | Todos: clientes, vendedores internos y externos |

El costo y el precio para revendedores **nunca** salen en la web, el chat de la tienda, Juan, el catálogo de Meta, los
documentos del cliente ni a los vendedores: los dos campos llevan `groups` en el modelo (quien no es Gerencia recibe un
error de permisos si los pide) y hay pruebas que lo comprueban (`dcasa_base/tests/test_tres_precios.py`,
`dcasa_catalogo/tests/test_tres_precios_web.py`, `dcasa_invoice/tests/test_factura_completa.py`, y las de Juan, el panel
de conversaciones y el feed de Meta). Gerencia los ve **juntos en una lista** (Inventario › Productos › **Precios y
costos**), con la **ganancia y el margen** calculados contra el costo cuando existe, y los edita **en bloque** (marca varias
filas, cambia un valor y se aplica a todas; también sirve «Importar» de Odoo con la columna del código).

**Qué falta**

1. El **catálogo real** (183 productos, 598 variantes, fotos): se carga con el cargador ya preparado, **cuando la persona
   decida si el repositorio pasa a privado**. Entra sin publicar, sin existencias y sin costo.
2. Los **datos del negocio**: RUC, dirección, teléfono, correo, WhatsApp, redes (`PENDIENTES_DEL_CLIENTE.md`).
3. La **marca**: logo, colores, tipografía ([MARCA_TOMMALO.md](MARCA_TOMMALO.md)).
4. El **costo** de cada producto (lo que cuesta traerlo de China, por unidad, puesto en Panamá), que lo escribe la persona
   dueña. El «costo proveedor» que trae Dropi **no es el costo de Tommalo**: es su precio a revendedores, y por eso se
   carga en «Precio para revendedores». Mientras el costo esté vacío, la ganancia no se calcula.
5. Las **existencias**: se cuentan en Odoo (no vienen del archivo del proveedor).
6. Cómo se **cobra y entrega** (tarifas de envío, quién lleva, quién cobra al entregar) y los textos legales con asesoría.
7. La **cuenta de Cloudflare pagada**, el dominio y las claves; recién entonces el despliegue ([DOMINIO.md](DOMINIO.md)).

**Quién decide:** la persona dueña (marca, precios, pagos, envíos, datos) y su asesoría legal y contable (textos legales,
ITBMS). Yo (Claude) preparo y pruebo; no despliego.

---

## Etapa 2 — Vendedores propios y externos, con enlace bajo la marca de Tommalo

**Qué ya existe en el código** (programa apagado y sin cifras: ver [VENDEDORES.md](VENDEDORES.md))

- El programa de vendedores: `addons/dcasa_socios/` (`models/vend_*.py`, `models/res_partner_vend.py`,
  `controllers/vendedores.py`). Cada vendedor recibe un código `VEN…` y un enlace **`/v/<código>`** del propio sitio de
  Tommalo (así el cliente cae en la tienda de Tommalo, no en otra marca): ruta `link_del_vendedor` en
  `controllers/vendedores.py`. El panel del vendedor es `/socios/vendedor`, y los términos, `/vendedores/terminos`.
- Vale para **empleados y gente de afuera**: en `vend_*` el externo acumula puntos igual que el interno.
- La comisión: cuando la factura queda **pagada**, Odoo calcula los puntos (`models/vend_comision.py`); un solo nivel,
  nada se paga por afiliar, y un error del programa nunca hace fallar una venta ([CLAUDE.md](../CLAUDE.md)).
- Las cifras se ajustan desde Ajustes › Programa de vendedores, con versión y vigencia hacia adelante.
- Comisión por ventas del sitio web: `addons/dcasa_comision_web/` ([COMISION_WEB.md](COMISION_WEB.md)).
- **Hoy el vendedor solo cambia sus puntos por mercancía.** No existe pago en efectivo.
- El canje de los externos está **apagado a propósito** (`canje.externosHabilitado = false` en
  `addons/dcasa_socios/data/puntos.json`) hasta que lo revisen por escrito el abogado laboral y la contadora; el efectivo
  también (`efectivoHabilitado = false`, no existe canje en efectivo).

**Qué falta**

1. **Las cifras**: tasas de comisión, topes, días de espera y premios están en `null`/PENDIENTE en `puntos.json`. No se
   inventan: las decide la persona.
2. **Encender** el programa (`programaActivo`) solo cuando las cifras estén. **No se enciende todavía.**
3. **Quién afilia:** hoy solo Gerencia o la caja afilian desde la ficha del contacto; **no hay auto-registro** de
   vendedores externos. Si Tommalo quiere que cualquiera se inscriba solo, hay que construirlo (no existe).
4. El dictamen del abogado y la contadora sobre los externos (laboral, impuestos).
5. Que el enlace de cada vendedor use el **dominio de Tommalo** (depende del dominio, [DOMINIO.md](DOMINIO.md)); hoy los
   textos usan el marcador `tommalo.example`.
6. **Que el vendedor pueda cobrar en efectivo** (decisión de la persona, 2026-11-29: «si tendrán su pago en efectivo o la
   posibilidad de cobrar»). Hoy **no existe**: el código lo dice a propósito (`efectivoHabilitado = false`, «solo con
   dictamen escrito del contador y del abogado»). La etapa 2 debe permitirlo, pero **solo después de ese dictamen**: cómo se
   paga (efectivo, transferencia), cada cuánto, con qué retenciones y si el vendedor es empleado o independiente. **No se
   construye ni se enciende ahora, y no se inventa ninguna cifra.**

**Quién decide:** la persona dueña (cifras y reglas), el abogado laboral y la contadora (externos y efectivo). Los vendedores
internos y externos ven y usan **solo el precio de venta**; nunca el costo ni el precio para revendedores.

---

## Etapa 3 — Plataforma de proveedores con API (futuro; no se construye ahora)

**Qué ya existe en el código:** **nada** de esta etapa. Lo único relacionado es:

- Odoo 19 trae una API externa (`/json/2`), pero el borde la **bloquea a propósito** (`edge/src/routing.ts`,
  `BLOCKED_PREFIXES`; explicado en [DESPLIEGUE.md](DESPLIEGUE.md)): ahí se dice que «cuando alguien la necesite se abrirá
  con su propia protección». **No se abre ni se toca.**
- Brian (el asistente interno) lee un Excel de un proveedor para proponer cambios de catálogo; es una herramienta interna,
  no una API para otras tiendas.

**Qué faltaría** (solo para tenerlo anotado, **no se hace ahora**): cuentas de tiendas revendedoras, su catálogo con
precios para ellas (el «precio para revendedores» de cada variante ya existe, solo para Gerencia), pedidos que entran por
API, despacho directo al cliente de la otra tienda, liquidación y cobro, y una API pública con claves, límites y
protección. **Cada tienda conectada por API pondrá su propio precio de venta** al público; Tommalo no se lo fija. Es otro proyecto, y se diseña después de que las etapas 1 y 2 estén vendiendo.

**Quién decide:** la persona dueña, cuando la etapa 1 esté vendiendo.

---

## Lo que se hace ahora y lo que no

- **Sí:** dejar lista la etapa 1 (cargador del catálogo, documentos, preguntas al cliente).
- **No todavía:** confirmar las reglas del pago contra entrega con el cliente, encender el programa de vendedores, abrir la API externa,
  cargar el catálogo real, desplegar nada.
