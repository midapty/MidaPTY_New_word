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

## Promociones 2x1 / «lleva 3 paga 2» (Odoo loyalty)

**No implementado.** `sale_loyalty`/`website_sale_loyalty` no están en el repositorio y chocan con el «Precio por par»
(`_dcasa_pares_al_dia`) y las líneas de campaña/combo. Alternativa ya disponible: el precio por par y los escalones por
cantidad. Si se quiere, va en un módulo puente aparte con pruebas propias.

## Datos de prueba

`scripts/cargar_demo_impulso.py` (vía `odoo-bin shell`) crea 18 productos «(de prueba)», una campaña, ventas,
opiniones y enciende todo. Nunca en producción.

## Pendiente de la dueña

Aprobar el rojo de señal; definir el monto de envío gratis; decidir si quiere promos 2x1 (módulo puente); revisar los
textos de los anuncios; confirmar que el inventario es confiable antes de encender «Quedan pocas».
