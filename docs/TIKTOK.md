# Píxel de TikTok (`dcasa_tiktok`)

Mide, para los anuncios de TikTok, las visitas, los productos vistos, lo que se agrega al carrito, el inicio del pago y, con
otro interruptor, las ventas pagadas.
**Nace apagado y vacío.**

## Encenderlo

1. El abogado revisa la sección «Anuncios y medición con TikTok» (`addons/dcasa_tiktok/views/templates.xml`). Es un texto
   base y aparece solo en la política de privacidad al encender el píxel.
2. En TikTok Ads Manager › Eventos, copiar el ID del píxel. No es una clave secreta.
3. En *Sitio web › Configuración › Píxel de TikTok* (administradores), pegarlo, encenderlo y guardar. Se enciende también
   el aviso de cookies.

## Reglas

- Nada se le pide a TikTok hasta que la persona acepta las cookies. Con «Solo las necesarias», nunca.
- Solo en producción, y no se mide al personal con sesión.
- No se dibuja en las páginas con datos de la persona (su cuenta, la dirección, todo el pago, una búsqueda con un celular).
  El inicio del pago se cuenta en el botón «Ir a pagar».
- Nunca viajan nombre, correo ni celular.

## Avisar las ventas pagadas

Le dice a TikTok qué anuncio vendió. Tiene su propio interruptor («Ventas pagadas», en la misma pantalla) y nace apagado.

1. Con el píxel ya encendido, en TikTok Ads Manager › Eventos › el píxel › Configuración, generar la clave de la Events API.
2. Pegarla como secreto `TIKTOK_EVENTS_TOKEN` en GitHub (docs/DESPLIEGUE.md). Llega al servidor con el siguiente despliegue.
   Nunca se pega en el chat ni en Odoo.
3. Encender «Ventas pagadas». La política de privacidad agrega sola que se avisa lo que la persona compró.
4. *Sitio web › eCommerce › Ventas avisadas a TikTok* muestra cada una: pendiente, enviada o no enviada, con su error.

Reglas:

- Solo compras web **pagadas**, sin ITBMS, de quien aceptó las cookies al pagar. Quien no aceptó no deja ni una fila.
- Viajan el valor, los productos, la cookie `_ttp`, el clic del anuncio (`ttclid`), la IP y el navegador. Nunca nombre,
  correo ni celular.
- La manda un cron, después del cobro: TikTok nunca frena una venta. Si falla, reintenta hasta 6 días.
- El monto se lee de la factura al enviar. Una factura en corrección espera; una anulada no se avisa. Lo ya enviado no se
  retira.
- El permiso se vuelve a leer al pulsar «Pagar» y en la confirmación. Quien lo retira más tarde, sin volver a esas páginas,
  no detiene un aviso que ya estaba anotado.
- Los datos del navegador se borran al anotar la venta o, si el pedido no se paga, a los 30 días.

**Sin comprobar con TikTok de verdad:** hace falta la clave. El formato sale de guías de terceros sobre la Events API 1.3
(`event/track`, evento `Purchase`); la primera venta real se revisa en esa lista y en el Administrador de eventos.

## Pruebas

`addons/dcasa_tiktok/tests/`, también en un navegador de verdad. Ninguna llama a TikTok.
