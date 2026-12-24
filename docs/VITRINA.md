# La vitrina de la tienda (`dcasa_vitrina`)

Pedido del dueño (2026-12-19): la página no tenía personalidad, ni sentido de urgencia, ni coherencia; las páginas de
producto y sus descripciones eran muy malas y el espaciado no era simétrico. Inspiración: Temu y Shein, con la marca
aprobada (azul marino, dorado, Poppins; [MARCA_MIDAPTY.md](MARCA_MIDAPTY.md)).

Vive en un módulo propio, **encima** de `website_dcasa` y de la tienda de impulso, para que esos dos sigan siendo espejo
de la tienda de referencia (se les pueden traer mejoras) y lo propio de MidaPTY no se pise.

## Qué hace

| Pantalla | Antes | Ahora |
|---|---|---|
| Portada | Hero claro con una foto que cambia cada segundo, un carril «Lo más buscado» y bloques de texto | Hero azul marino con **una sola idea** (auditoría de la tienda, 2026-12-23): el titular del dueño, un solo botón, los datos reales (entrega y formas de pago) y las categorías, cada una con una foto de fondo blanco (`dcasa_foto_fondo_limpio`) → campaña y ofertas (si están encendidas) → Novedades → **una sección por categoría** (Belleza, Hogar, Salud, Otros) → opiniones, Socios y cobertura |
| Tarjeta de producto | Dos tarjetas distintas (portada e impulso) y la de /shop, cada una con sus medidas | **Una sola** en la portada y la ficha; la de /shop toma las mismas medidas. Nombre en 2 renglones, precio, «Agregar» a lo ancho |
| Ficha | Descripción plegada y vacía a la vista; nada debajo | Insignias reales arriba; debajo del botón, un **acordeón** con «Descripción» (abierta y ordenada) y «Detalles» (plegados), y después la tarjeta de entrega (pedido del dueño, 2026-12-21). Nada se repite: un solo «Agregar al carrito» a la vista (la barra fija del celular se esconde mientras se ve el botón de la ficha). Debajo, **«También te puede gustar»** |
| Nombre | «Set Pijama Short 2 Piezas REF52408» | «Set Pijama Short 2 Piezas» (solo en el sitio; por dentro sigue igual) |
| Descripción | El HTML del proveedor tal cual: párrafos vacíos, títulos en MAYÚSCULAS de varios tamaños, «disponible en bodega 500 unidades», enlaces a carpetas | Ordenada al pintar (`limpieza.py`): sin vacíos, títulos de dos tamaños, MAYÚSCULAS como frase y sin las líneas del proveedor |

## Medidas (un solo sistema)

`static/src/scss/vitrina.scss`: escala de 4 px, contenedor de 1152 px (el mismo ancho de la cabecera flotante), el mismo
aire entre secciones (40 → 64 px) y entre tarjetas (12 → 20 px). Fila de 5 tarjetas en la computadora (filas completas),
4 en la tableta y una fila que se desliza en el celular con la siguiente asomando.

## Urgencia: solo con datos reales

Nada se inventa. Lo que da urgencia sale del sistema y aparece solo si el dato existe:

- «Quedan pocas» y «Agotado»: la regla de existencias de la ficha (nunca el número). **Con las existencias en 0 en el
  sistema, toda la tienda sale «Agotado»: hay que cargar el inventario** (Inventario › Hacer inventario).
- «-X %», «Oferta del día», «Más vendido», «Nuevo», «N vendidos en los últimos días», cuenta regresiva: los de la tienda
  de impulso (Sitio web › Configuración › Tienda de impulso), que vienen **apagados**: los enciende Gerencia.
- Beneficios: entrega a domicilio, formas de pago habilitadas y WhatsApp solo si hay número.

## Pendiente o por decidir

- Categorías: «Belleza» tiene 129 productos y mezcla ropa interior, fajas y joyería. Unas subcategorías (Fajas, Joyería,
  Cuidado de la piel…) harían la portada y «También te puede gustar» mucho más precisos. Es una decisión del dueño.
- Las descripciones se ordenan, pero no se reescriben: si una dice algo que no es cierto o le falta lo importante, se
  corrige en el producto (Sitio web › Productos).

## Fotos parejas

Todas las fotos de producto de la vitrina y de /shop van en el mismo marco cuadrado, con el mismo fondo gris muy claro
(`$v-hundido`) y el mismo margen. El blanco de las fotos de estudio se funde con ese fondo; las que traen su propio fondo
quedan como una foto enmarcada del mismo tamaño. Ninguna foto se recorta ni se cambia. Para la portada (la foto de cada
categoría) se prefiere un producto con la foto de fondo blanco: el campo calculado `dcasa_foto_fondo_limpio` (`fotos.py`
mira si las cuatro esquinas son blancas y lisas).

## Productos estrella y más aire (2026-12-24)

- **Producto estrella** (`product.template.dcasa_estrella`, casilla en la pestaña de la tienda del producto, junto a
  «Publicado»). Los marcados salen en **«Nuestros favoritos»**, justo debajo del hero (hasta 3, en tarjetas grandes con
  la primera frase de su descripción y hasta 3 viñetas, tal como están escritas: `limpieza.frase_corta`). Sin ninguno
  marcado, la sección no sale. Su ficha lleva la insignia «Favorito», las fotos más anchas (62 %) y el título más grande.
- **Más aire y fotos más grandes:** 48 → 96 px arriba y abajo de cada sección, 4 tarjetas por fila en la computadora
  (antes 5) y 3 en la tableta.
- La marca de la ficha estrella es un `<span>` escondido antes de `#product_detail` (el estilo usa `:has()`): poner
  `t-attf-class` en `#wrap` borraba las clases fijas que Odoo le pone.
