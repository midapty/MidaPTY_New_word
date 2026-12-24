# Tienda de impulso (`dcasa_impulso`)

Módulo que vuelve la tienda más intensa para la compra por impulso: barra de anuncios, ofertas con reloj, tarjetas
densas, combos, complementos, barra fija en el celular y avisos en cada pantalla de la compra. **Todo viene apagado.**

## Regla de oro: cero números inventados

| Se muestra | De dónde sale |
|---|---|
| Precio tachado y «-%» / «Te ahorras $X» | Precio de **lista** del producto contra lo que cobra la tarifa del visitante. Se ignora `compare_list_price` (se escribe a mano). Sin diferencia real, no sale nada. |
| Cuenta regresiva | Fecha de fin guardada: la de la campaña del sitio o la del anuncio. Sin fecha de fin no hay reloj. Se compara contra la hora del servidor (`/impulso/hora`, sin caché); al llegar a cero desaparece. Nunca se reinicia. |
| «Quedan pocas» | Solo la etiqueta de `dcasa_base/disponibilidad.py`; nunca la cifra; sin inventario controlado no sale. |
| Barra de avance de ofertas | Vendido (pedidos confirmados desde el inicio de la campaña) contra existencias libres reales. Sin inventario o sin ventas, no sale. |
| Estrellas | Solo opiniones aprobadas (`dcasa.resena`). |
| Lo más vendido | Unidades de pedidos confirmados del sitio en los últimos N días. Sin ventas, la sección no sale. |
| «También compraron» | Pedidos reales que contienen ambos productos, con un mínimo configurable. |
| Escalones por cantidad | Regla real: «2 por $X» (dcasa_catalogo) o reglas de la tarifa con cantidad mínima. Solo si comprar más cuesta menos. |
| Envío gratis | Solo si hay umbral (`envio_gratis_desde` o la promoción vigente de `dcasa_envios`, si está instalado). |
| Combos | Tipo Combo de Odoo 19. «Ahorras desde» = suma de precios base − precio del combo. |

## Qué se agregó

- Barra superior rotativa (campaña, envío, texto propio) con reloj.
- Portada: banners, chips de categorías con íconos, Ofertas relámpago, Lo más vendido, Nuevos, Combos.
- Tarjetas (portada, /shop): precio tachado, insignia, «Agregar» rápido, sello de envío, estrellas.
- Ficha: «Te ahorras», reloj de la oferta, escalones por cantidad, «Compra rápida», «Completa tu pedido»,
  «También compraron», barra fija del celular.
- Carrito, pago, confirmación y Mi cuenta: franja con la oferta de turno, ahorro total y avance al envío gratis.
- Ajustes: Sitio web › Configuración › **Tienda de impulso** (interruptor general y uno por pieza; Guía incluida).

## Decisiones y desviaciones

- **Menú**: va en `Sitio web › Configuración` (como «Campaña del sitio»), no literalmente en «Ajustes › Tienda».
- **Rojo de señal `#C62828`** para la insignia de descuento y «pocas» (contraste 5,6 sobre blanco): no está en la paleta
  de marca; la dueña debe aprobarlo o cambiarlo.
- **Caché del borde**: las páginas anónimas se guardan en Cloudflare. Ninguna hora queda escrita en el HTML: el reloj
  lo pinta JS desde la fecha absoluta. Cambiar un ajuste avisa al borde (`dcasa.tienda.pendiente`, si existe).
- **CTA**: «Agregar al carrito» / «Ir a pagar»; en tarjetas compactas «Agregar». WhatsApp no se usa en las piezas nuevas.
- El botón fijo móvil de `website_dcasa` se reubica cuando la barra de impulso está activa (CSS), para no apilarse.
- `combo_armable.py` (cama + colchón) no se tocó.
- Mi cuenta: el módulo depende de `dcasa_mi_cuenta` para insertar la franja.

## Portada: carrusel de fotos reales y pie de página (2026-12-12)

Lo vive `website_dcasa`; aquí solo cómo se lleva con la tienda de impulso.

- **Carrusel del hero** (Sitio web › Configuración › **Carrusel de la portada**): fotos reales de los productos que elige
  Gerencia (o «Elegir por mí»: hasta 9, de Belleza, Hogar y Salud, con foto grande y fondo limpio), cada una con su nombre,
  su categoría, su precio real y un enlace. Cambia solo cada **1 segundo** (configurable de 0,8 a 15), con un fundido de
  0,4 s. Se enciende o se apaga con «Mostrar el carrusel»; vacío o apagado = el hero de solo texto. Es CSS y JS propios
  (`static/src/js/portada.js`), sin librerías.
- **Accesibilidad**: botón «Pausar / Reanudar» siempre a la vista, flechas, puntos, teclado (← →) y deslizar en el celular;
  se detiene con el puntero (de ratón) encima, con foco dentro, con la pestaña oculta y fuera de pantalla; con «reducir
  movimiento» no avanza solo; cada foto lleva su nombre como alt; solo la foto a la vista se puede tocar (`inert`).
- **Rendimiento**: la primera foto se precarga y es «eager»/prioridad alta (es la imagen LCP); las demás, perezosas y
  pedidas con una de ventaja por el JS; WebP del ancho justo (512/1024/1600) con respaldo, `sizes` exacto (496 px en
  escritorio). Cada foto trae `width`/`height`: no mueve la página.
- **Precio**: el de la tarifa del visitante; «Desde $X» solo si las variantes cuestan distinto; precio cero que la tienda no
  deja vender, no se muestra. Con la tienda de impulso (tarjetas encendidas): «-N %» y el precio de lista tachado, solo si el
  precio de lista es de verdad mayor que el cobrado y el producto tiene un solo precio (`_dcasa_hero_extra`).
- **Orden de la portada de impulso**: hero con fotos → tira de **beneficios** (envío gratis solo con umbral guardado,
  formas de pago habilitadas, WhatsApp solo si está configurado; sin dato no sale la pieza) → banners → chips → secciones.
  El carril «Lo más buscado» de la portada se queda donde estaba (más abajo; otras pruebas lo esperan) y las secciones
  muestran filas completas de 4 (5 productos → 4; 8 → 8).
- **Pie de página**: azul marino con detalles dorados; franja de contacto (WhatsApp, correo, dirección, redes) **solo con
  lo configurado** (WhatsApp y redes en Sitio web › Ajustes; correo y dirección en la empresa), enlaces fijos (Mi cuenta,
  Socios, Pagos y envíos → `/terminos#pagos-y-entregas`, Términos, Privacidad, Contacto), «Formas de pago» (solo los métodos
  habilitados y publicados) y el horario de Juan. El nombre sale de `website.name`.

## Urgencia real (todo apagado de fábrica; pestañas «Urgencia» y «Lleva más, paga menos»)

- **Oferta del día**: la dueña la enciende y elige el porcentaje, cuántos productos y, si quiere, cuáles. El sistema crea
  reglas de tarifa con fecha real (de las 00:00 a las 23:59 de Panamá) y un cron cada hora las mantiene. Si un producto
  ya tiene otra rebaja vigente, se salta: nunca se suman dos descuentos. Reloj real hasta las 23:59.
- **Insignias**: Oferta del día, Oferta -X% (solo con precio de lista mayor al cobrado), nombre de la promo, Más vendido
  (con el mínimo de ventas confirmadas que ella fije), Nuevo (por fecha de alta) y Últimas unidades (exige «avisar de
  pocas unidades» **y** marcar «mi inventario es confiable»).
- **Se vende rápido**: «N vendidos en los últimos D días», con pedidos confirmados y por encima del mínimo que ella fije.
- **Lleva N, paga M** (2x1, 3x2...): regla configurable por todo, categorías o productos, con fechas opcionales (con
  «hasta» sale un reloj real). Se regalan las unidades más baratas; el carrito muestra una línea negativa «Promo ...» con
  los impuestos correctos por línea, se recalcula al cambiar el carrito, al pagar y al confirmar, y no toca combos,
  entrega, «Precio por par», puntos ni ventas del mostrador. Esto reemplaza al antiguo «No implementado»: no usa
  `sale_loyalty`.
- **Por visitante** (`/impulso/estado`, nunca guardado en el borde): recordatorio de carrito (pasados X minutos, no en las
  pantallas de compra), aviso al salir (solo con ratón, una vez por visita, con algo real que decir) y barra de envío
  gratis en el aviso de «agregado al carrito».
- **Después de comprar**: en la confirmación, hasta 3 complementos; un clic crea un pedido NUEVO con los mismos datos de
  entrega (el pedido ya hecho no se toca; todavía hay que confirmar el pago en el pago normal).
- **Mi cuenta**: avisos de la oferta del día y de las promos vigentes; los puntos siguen siendo los de Socios y solo
  aparecen cuando el programa está disponible.
- Con «reducir movimiento» no hay animaciones; el aviso es un diálogo con Esc y foco.

## Cierre de venta

El módulo `dcasa_cierre_venta` suma cuatro piezas a esta misma pantalla y hace que «Envío gratis desde $X» se cumpla de
verdad al pagar. Con ese módulo, la barra, el sello y el anuncio del monto salen solo si el pago lo va a respetar. Ver
[CIERRE_DE_VENTA.md](CIERRE_DE_VENTA.md).

## Datos de prueba

`scripts/cargar_demo_impulso.py` (vía `odoo-bin shell`) crea 18 productos «(de prueba)», una campaña, ventas,
opiniones y enciende todo. Nunca en producción.

## Pendiente de la dueña

Aprobar el rojo de señal; definir el monto de envío gratis; elegir el porcentaje de la oferta del día y las promos N×M que quiere; revisar los
textos de los anuncios; confirmar que el inventario es confiable antes de encender «Quedan pocas».
