# Píxel de TikTok (`dcasa_tiktok`)

Mide, para los anuncios de TikTok, las visitas, los productos vistos, lo que se agrega al carrito y el inicio del pago.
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
- **No se mandan las ventas.** El navegador no sabe si un pedido se pagó. Mandarlas desde el servidor, como ya se hace con
  Meta, sería otro trabajo y pide una clave de TikTok.

## Pruebas

`addons/dcasa_tiktok/tests/test_tiktok.py`, también en un navegador de verdad. Ninguna llama a TikTok.
