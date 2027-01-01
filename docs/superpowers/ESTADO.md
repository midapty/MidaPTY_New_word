# Estado de la base de Tommalo (se actualiza a medida que avanza)

Todo vive en `main`. Última actualización: **2026-12-31**. Lo del 29-nov está más abajo, en «Qué pasó el 29-nov» y «Lo que me detuvo».
Diseño y plan: [specs](specs/2026-11-27-base-tommalo-diseno.md) · [plan](plans/2026-11-27-plan-base-tommalo.md).

## Dos subidas del 2027-01-01 desde la sesión fija de MidaPTY (en producción, con el «sí» del dueño)

**Primera (9:00 a. m.; main `6642a39a`, imagen probada `2f49f3b0`, corrida 53135140984, Desplegar 53147124315 con
respaldo previo; Juan publicado después, 53148785385):**
- **Enlace único `/mi-compra`** (`docs/ENLACE_UNICO.md`; `dcasa_zona_ataque/models/compra_puerta.py`,
  `tests/test_enlace_unico.py`): la Zona, las vendedoras y Juan mandan siempre el mismo enlace; «¿Este pedido va para esta
  dirección?» con huella y «No, a otra»; «Esto se llena una sola vez»; puerta del servidor
  (`_dcasa_compra_por_que_no_paga`: página, portal, `/transaction` y `payment.transaction.create`); al chat solo llega
  «completó sus datos»; tarea «Revisar el precio del envío»; botón «Ir a pagar».
- **Aviso de la hora de corte** (`docs/HORA_CORTE_ENVIO.md`, `website_dcasa` 19.0.1.29.0): hora del sábado, domingo sin
  envíos, «Días sin envíos» (vacía de fábrica), aviso antes y después de la hora, retiro sin aviso y agencia con su texto.
  Se ajusta en Ajustes › Tienda en línea.
- **Juan** (`juan/src/dcasa/enlaces.ts`, `test/dcasa/puerta-del-cobro.test.ts`): lista cerrada de enlaces de cobro y cobro
  solo con un «sí» o un pedido de pagar. El PR 59 (Juan manda el enlace) está en producción desde el 2026-12-31.
- **Menús desplegables del panel** (`dcasa_interfaz/static/src/scss/zzz_moderno.scss`).

**Segunda (10:40 a. m.; main `70548c77`, imagen probada `2c2a22c4`, corrida 53148787624, Desplegar 53159258820 con
respaldo previo), auditoría de comodidad del panel:**
- «Buscar en todo» encuentra clientes, productos y pedidos (`dcasa_interfaz/static/src/js/buscar_en_todo.js`).
- Inicio: accesos «Pedidos» y «Clientes» primero y «Para revisar el negocio» aparte; un solo botón relleno.
- Cotización: botón «Enlace de pago» (`dcasa_zona_ataque/models/enlace_pago_pedido.py`); «Enviar» por correo pasa a «Acciones».
- Tarjetas Pago / Factura / Entrega legibles cuando quedan angostas.
- Celular (`zzz_celular_accesible.scss`): «volver» visible, cabecera opaca, zonas de toque de 44 px, contraste AA.

**Sin probar:** un pago real con Yappy por el enlace único (le toca al dueño).
**Propuestas que esperan al dueño:** «Cobrar» en cada pedido por pagar y acciones dentro de las tarjetas del pedido;
«Chats» en la barra de abajo del celular; rótulos en las herramientas de Conversaciones; que «Enviar por WhatsApp» mande el
enlace único; avisos de «Nueva venta» y «Cobrar» solo al pulsar; 22 conteos al abrir Ventas
(`dcasa_interfaz/static/src/js/filtros_rapidos.js`).
**Sigue:** segunda ronda del enlace único (reintento de Yappy a los 7 minutos, dinero en revisión, portal completo sin
sesión), consulta a Yappy YP-0002 (rama `claude/project-thread-fkphrf`, `18278be0`, sin «sí»), oferta del día tapada en
`/mi-cuenta`, «Paga al recibir» en Colón y la burbuja de WhatsApp sobre «Usa una llave de acceso».

## Los ajustes de la tienda ya se pueden abrir (2027-01-01, rama `claude/project-thread-d5yl0d`; **sin unir ni publicar**)

- **Qué pasaba:** «WhatsApp de ventas», ITBMS, plazo de entrega, envío gratis y lo demás vivían en la sección «Sitio web»
  de Ajustes, que es del grupo «Editor y diseñador» y aquí nadie lo tiene. Nadie los veía y «Sitio web › Configuración ›
  Ajustes» abría en blanco. Y aunque se vieran, guardarlos fallaba: escribir en el sitio es de ese mismo grupo.
- **Arreglo:** sección propia «Tienda en línea» en Ajustes (`website_dcasa/views/res_config_settings_views.xml`); ese
  menú abre ahí. Los ajustes `dcasa_*` que escriben en el sitio se guardan con sudo, solo para administradores
  (`models/res_config_settings.py`). Se suman las redes (Instagram, Facebook, TikTok). `dcasa_vitrina` y
  `dcasa_abono_precio` cuelgan del bloque nuevo.
- **Del recorrido del dueño por la tienda (2027-01-01):** la página de gracias del formulario ya no trae los datos de
  ejemplo de Odoo; la portada dice las formas de pago como el pie (un solo Yappy); en computadora la página le hace
  sitio al chat abierto en tamaño normal (no tapa «Finalizar compra» ni los botones); la burbuja se aparta también del
  botón de carrito de la lista.
- **Ya en vivo:** el dueño escribió el número en el teléfono de la empresa (Ajustes › Empresas), que hace de WhatsApp de
  ventas cuando el campo está vacío.
- **Falta:** el «sí» del dueño para unir y publicar.

## Cada producto en su categoría de la tienda (2026-12-31; en producción)

- **Qué pasaba:** el proveedor mete en Belleza ropa, joyería y audífonos. Al pedir «cuidado de la piel», el chat mostró
  brasieres: ningún producto decía «piel», salvo los brasieres **color PIEL**.
- **Arreglo:** categorías nuevas (Ropa, Joyería y Juguetes, y debajo de Belleza, Hogar y Ropa las suyas) y la lista a mano
  `addons/dcasa_catalogo/data/categorias_tienda.json`; la migración 19.0.2.7.0 de `dcasa_catalogo` mueve 163 de 189 productos.
  Quien pide una categoría ve primero lo de esa categoría y no lo que coincide por color (`_j_puntuados`).
- **No cambia:** precios, existencias, publicación, la categoría interna (inventario) ni la dirección de Belleza, Hogar,
  Salud y Otros. Lo que alguien movió a mano no se toca.
- **Para volver atrás:** `categorias_tienda.devolver(env)`; lo de antes queda en `dcasa_catalogo.categorias_tienda_antes`.
- **Un producto nuevo** que no está en la lista entra en la categoría del proveedor: hay que ponerle la suya.

## Envíos: menú ordenado y tablero con lo que se le debe a cada chofer, etapa 3 (2026-12-31; **sin unir ni publicar**, rama `claude/project-thread-s8uwu1`)

- Las etapas 1 y 2 (Ventas, Conversaciones y «Mail Marketing») ya están en `main` y en producción (subida conjunta #55).
- **Qué pidió el dueño:** Envíos tenía unas 25 entradas sueltas; quiere «un tablero atractivo» y saber de una vez
  cuánto se le debe a cada chofer.
- **Cómo (solo el mapa, ningún menú de Odoo se mueve):** el grupo `envios` trae `secciones`: Tablero de envíos · Pago a
  los choferes · Tablero de entregas · Calculadora · Choferes · carpetas «Cuentas con los choferes», «Tarifas y
  lugares» y «Ajustes de envíos» (recoge el resto).
- **Tablero:** sección `envios` de `tableros.json`; menú y acción en `dcasa_pago_motorizados`
  (`menu_envios_tablero`, secuencia -1). Las cifras y la lista «Lo que se le debe a cada chofer» salen de
  `dcasa.chofer.panel.datos('mes')` (`dcasa_pago_motorizados/models/tablero_envios.py`): los mismos números de «Pago a
  los choferes». Quien no puede ver ese dinero no ve cifras ni lista.
- El tablero genérico acepta ahora una **lista propia** por sección (`"lista": "<nombre>"` → `_lista_<nombre>`).
- Guía: tarea `tablero-envios`. Pruebas: `dcasa_pago_motorizados/tests/test_tablero_envios.py`.
- **Sigue:** Productos y Clientes, Finanzas/Tienda online/Marketing, perfiles (Bodega, Marketing) y las herramientas
  de la Zona de ataque en la Bandeja.

## Subida conjunta del 2026-12-31 (PR 55, con el «sí» del dueño)

- **Van juntos:** los PR 54 (menús de Ventas y Conversaciones), 55 (a dónde no vamos), 56 (encender lo construido), 57 (pago a los
  choferes), 58 (chat, pie y contacto), 59 (Juan: envío y enlace de pago), 60 (icono), 61 (diseño del panel), 62 (consulta de
  Yappy), 63 (correo «Recibimos tu pedido») y 65 (pantalla del chofer). Donde una sección de abajo diga «sin unir» o «sin publicar», manda lo de aquí.
- **Al juntar:** `no_vamos` se importa después de `chat` en `dcasa_envio_zonas`, para que el «no vamos» se mire antes del precio.
- **Sin entrega (Metetí, islas):** el pago ya estaba frenado; ahora tampoco se ofrece el abono, «Entrega» dice «No llegamos a tu
  lugar» y «Confirmar» sale apagado hasta cambiar la dirección (`_dcasa_zona_sin_entrega`).
- **En producción desde el 2026-12-31, 4:58 p. m. (Juan, 5:00 p. m.):** main `13264da3`, imagen probada `dcf7fb43197e`, corridas
  53043033087 (tienda, vigilada 10 minutos) y 53044834753 (Juan). Falta ver en vivo un pago real y la consulta a Yappy.
- **Segunda subida, el mismo día a las 7:53 p. m.:** PR 64 (categorías), main `65f4cb4b`, imagen probada `71d52ddf7e4e`, corrida 53064525440.
  Comprobado en vivo: joyería (31), brasieres (13) y «piel».
- **Orden:** la tienda y después Juan. Si algo sale mal, se vuelve a la imagen anterior con «Volver a la versión anterior».

## A dónde no vamos: Darién y las islas (2026-12-31; PR 55)

- **Qué pasaba:** al encender el envío por provincia, la mensajería se ofrecía en 7 lugares de Darién, 3 de Guna Yala, Isla
  Grande e Isla Colón, y el reparto propio en islas que no están en la tabla (Contadora) con la tarifa general de Panamá.
- **Arreglo:** Envíos › A dónde no vamos (`addons/dcasa_envio_zonas/models/no_vamos.py`). Al actualizar nace con la lista del
  dueño (migración 19.0.1.3.0). Juan contesta `no_vamos`: publicar Odoo y luego Juan.
- **Mientras se publica:** dos listas para pegar en Tarifas por provincia (Biblioteca, `envios/chrome/`).

## Juan manda solo el enlace de pago (2026-12-31; **sin publicar**: espera el «sí» del dueño)

- **Qué cambia:** cuando el cliente quiere pagar, Juan le manda el enlace donde completa sus datos, marca su casa, ve el total y
  paga. Interruptor «Juan manda el enlace de pago» en Ajustes de Juan, **encendido de fábrica** (pedido del dueño).
- **Dónde:** `dcasa_zona_ataque/models/herramientas_juan_pago.py` y `juan/` (prompt, `conEnlaceDePago`, falta
  `enlace_sin_herramienta`). Reglas en [JUAN.md](../JUAN.md), «El enlace de pago».
- **Envío por provincia:** Juan lo cotiza y el enlace lo pone solo (`dcasa_envio_zonas/models/chat.py`). **Encendido en producción desde el 2026-12-31**; apagado,
  quien pide a domicilio espera a que una persona le ponga el envío.
- **El chat de la web dice el mismo envío que el carrito** (lo vio el dueño el 31-dic: el carrito decía $0.00 y el chat mandaba a una
  vendedora), por escrito y con «Usar mi ubicación»: `dcasa_envio_zonas/controllers/juan.py`.
- **Orden al publicar:** primero la tienda, después Juan. Sale junto con «A dónde no vamos» (PR 55).
- **Sin probar:** un pago real de punta a punta desde el chat.

## Cuatro fallas de la página de pago (2027-01-01; en su rama, sin unir)

El dueño recorrió la tienda como cliente con todo encendido (Colón y Metetí, Darién) y anotó cinco fallas de pantalla.

- **Darién decía cosas que se contradicen.** Ahora la disculpa sale una sola vez, bajo «Entrega»; se fueron el aviso de
  Odoo («no se encontró ningún método…»), el cuadro rojo que la repetía y el título «Confirmar pedido» suelto. El resumen
  dice «No llegamos a esa dirección» en vez de «te cotizamos por WhatsApp · por cotizar»
  (`sale.order._cierre_sin_entrega`, que contesta `dcasa_envio_zonas`).
- **«Pagar» encendido con Darién escrito y sin guardar:** comprobado que no cobra. Ese botón primero guarda la dirección
  y vuelve a dibujar la página; a Darién el servidor no deja pagar (`_check_cart_is_ready_to_be_paid`). Con la dirección
  sin entrega ya no promete «termina el pago con el botón de abajo».
- **Ofrecía tarjeta sin tarjeta:** «Pagar todo hoy» ya no nombra medios, y el abono nombra solo lo encendido
  (`sale.order._dcasa_abono_medios`: «Yappy», «tarjeta» o «tarjeta o Yappy»).
- **Dos ahorros distintos:** el de «Pagar ahora» va sin ITBMS, igual que «Descuento por pagar ahora» y «Ahorraste».
- **Sin hacer:** la oferta del día tapada en la pantalla de ingreso. No se pudo reproducir; falta la captura del dueño.
- **Probado en local:** 290 de 291 pruebas de `dcasa_abono_precio`, `dcasa_envio_zonas` y `dcasa_cierre_venta`; la que
  falla (`test_el_7_por_ciento_se_ve_en_su_linea…`, «7,00» por «7.00») falla igual sin este cambio en esa base local. Y
  el recorrido en Chromium, en computadora y a 390 px.

## Lo ya construido sale encendido (2026-12-31; en producción desde ese día, versión `dcf7fb43197e`, dentro de la subida conjunta del PR 55)

- **Pedido del dueño:** lo que se programa no debe quedar apagado; prefiere apagarlo él. Mida nunca ha vendido.
- **Qué es:** `DCASA_ENCENDER_LO_LISTO=1` en `docker/negocio.env`; el arranque (paso «2c5») enciende, UNA vez cada pieza, lo
  que no necesita clave, cifra ni texto (`addons/dcasa_base/encendido.py`). Lo que Gerencia apague después se respeta.
- **Qué enciende de nuevo (14):** pago en una sola página, envío a la vista desde el carrito, opiniones al pagar, insignias,
  combos, guía de tallas, existencias para Google, QR en documentos, nota de entrega fácil, búsqueda por significado de Juan,
  enlace de pago para las vendedoras, el cliente completa sus datos, «Mandar a Caja» en Conversaciones y el cobro del chofer
  con Yappy o tarjeta. La lista entera, con lo que NO se enciende y por qué: [ENCENDIDO](../ENCENDIDO.md).
- **Regla desde hoy:** una pieza nueva que no necesite un dato del dueño entra a `PIEZAS` en el mismo cambio que la crea.
- **Probado en local** (todos los módulos instalados): las 7 pruebas de `TestEncendido`; y en Chromium, tres compras de
  invitado hasta el final con el pago en una sola página (celular y computadora, Yappy manual), sin el aviso «No pudimos
  seguir» que se había anotado el 27-dic. **Sin probar:** el paso del arranque dentro de la imagen (lo prueba el trabajo
  «docker» del CI) y una compra de verdad con Yappy directo desde la página nueva.
- **Ojo al publicar:** «Nuevo» saldrá en casi todo el catálogo hasta que cumpla 30 días de cargado.
- **Comprobado en vivo (2026-12-31):** `/dcasa/salud` sana con la versión `dcf7fb43197e` y la tienda ya muestra «Nuevo» en
  las tarjetas (una de las piezas que enciende este paso). **Sin comprobar:** el registro del arranque (no hay acceso desde
  una sesión) y una compra de verdad con Yappy directo desde el pago en una sola página.

## El ícono de Mida en la app de los choferes (2026-12-31; **sin publicar**, espera el «sí» del dueño)

- **Qué pasaba:** al guardar «Mis entregas» en el celular salía el nombre del molde. El módulo llevaba sus propias imágenes; al
  cambiar la marca se recolorearon y así la revisión de huellas ya no las reconocía.
- **Arreglo:** `dcasa_choferes` usa los íconos de la marca (`dcasa_base/static/img/icono`), sin copia propia, también en los avisos
  (`insignia-96.png`, nueva). La plantilla `dcasa_base.icono_inicio` los pone además en el enlace del repartidor, el de envíos para
  choferes, el mapa, el cobro y la compra, que no tenían ninguno. Tienda y panel ya estaban bien.
- **En un celular que ya guardó el viejo:** quitarlo y volver a guardarlo.

## «Pago a los choferes»: una sola pantalla (2026-12-31; en una rama, **sin unir ni publicar**)

- **Qué cambia:** Envíos › Pago a los choferes muestra cuánto se le debe a cada chofer y cuánto cuestan los envíos por semana,
  quincena o mes. Está también en Reportes contables y en el Inicio. Detalle en `docs/PAGO_MOTORIZADOS.md`.
- **Dónde:** `dcasa_pago_motorizados` (`models/panel.py`, `static/src/panel`). No hay datos nuevos: solo lee.
- **En vivo falta:** crear el primer chofer y encender el envío por provincia; sin eso la pantalla sale en cero.

## El panel con el diseño nuevo: marino para actuar, dorado de detalle (2026-12-31; **sin unir ni desplegar**: rama `claude/project-thread-k99vgt`)

- **Pedido del dueño (puntos 14, 18, 19, 20 y 21 de su lista):** el botón dorado con letra oscura no le gustaba, volver atrás
  era difícil, el pedido no usaba el ancho, la Actividad salía abajo y quedaban cosas de Odoo a la vista. Aprobó la
  propuesta con fotos el 2026-12-31 y pidió llevarla a producción.
- **Colores (solo de día; la noche no cambia):** el relleno de acción (`--dc-naranja`) pasa a azul marino con letra blanca;
  un solo botón relleno por pantalla y los demás blancos; el dorado queda de detalle (`--dc-oro`/`--dc-en-oro`: «Crear», los
  números en pastilla, la barra de hoy); fondo gris muy claro y tarjetas sin borde. Todo en hojas nuevas que solo usan fichas
  (`zzz_moderno.scss`), así la «Marca del panel» de cada negocio lo hereda. La tienda (web) no cambia.
- **Volver:** la miga de Odoo se ve como un botón «← Pedidos» a la izquierda del título (`zzz_volver.scss`; mismo enlace).
- **Pedido a todo el ancho** (`dcasa_pedidos/static/src/scss/zz_pedido_moderno.scss`): tarjetas a la izquierda, cliente y
  datos a la derecha.
- **Actividad a la derecha** en pantallas de 1280 px o más (`actividad.js`, `disposicionDelPanel`) con borde que se arrastra
  (`corredizo.js`; también la ficha del cliente en Conversaciones). El ancho se recuerda en el navegador de cada persona.
- **Productos en gráficos:** «Lo más vendido», «Mejor margen» y «Lo que no se mueve» abren una pantalla de barras con tres
  pestañas (`models/productos_graficos.py`, `productos_graficos.js`). Mismas cifras que las tablas, que siguen en «Ver la
  tabla completa». Solo Gerencia.
- **Sin Odoo a la vista:** el contacto del sistema ya no se llama «OdooBot» sino «Sistema» (`models/sin_odoobot.py`; no pisa
  un nombre puesto a mano), Ajustes sin los dibujos de las apps y los textos de Conversaciones ya no dicen «en Odoo».
- **Pruebas:** `test_diseno_moderno.py`, `test_productos_graficos.py` y las de color que cambiaron de dorado a marino.
- **Falta:** los mensajes viejos en inglés del canal #general (son datos, se borran a mano si molestan) y el ícono del
  engranaje de «acciones».

## Conversaciones con su propio grupo en la barra y su tablero, etapa 2 (2026-12-31; **sin unir ni publicar**)

- **Qué pidió el dueño:** «no veo el menú Conversaciones, lo sigo viendo dentro de Tienda online»; quiere ahí el chat
  interno, los canales y el correo a clientes, que en esta tienda se llama **«Mail Marketing»** (no «Camila»).
- **Cómo:** solo el mapa (`mapa_panel.json`), sin mover menús de Odoo. Grupo nuevo `conversaciones` (sexto, a la
  vista; «Análisis» pasa a «Ver más») con: Tablero de conversaciones · Clientes que escriben
  (`menu_dcasa_conversaciones_root`) · Seguimiento de ventas (`dcasa_zona_ataque.menu_za`) · Mail Marketing
  (`dcasa_camila.menu_camila`) · Chat del equipo (`mail.menu_root_discuss`, sigue siendo solo de Gerencia). Sale de
  «Tienda online», de «Más herramientas», de Marketing y de Clientes (regla «una pantalla, un solo lugar»).
- Tablero: sección `conversaciones` de `tableros.json` (sin cifras de dinero; `cifras` es opcional) y
  `dcasa_conversaciones.menu_conversaciones_tablero` (secuencia -1) con su acción.
- «Mail Marketing»: nombre del menú, de la acción y del título de la pantalla, y las rutas en la Guía y en lo que dice
  Brian. **Falta decidir con el dueño** si los textos de adentro que nombran a «Camila» como asistente también cambian.
- **Pruebas:** `dcasa_conversaciones/tests/test_tablero_conversaciones.py`; `test_mapa_panel.py` al día.

## Ventas: menú propio y tablero de entrada, etapa 1 de la reorganización (2026-12-31; **sin unir ni publicar**, rama `claude/project-thread-s8uwu1`)

- **Qué pidió el dueño:** menús ordenados para personas de 50 a 70 años, pocos clics, «un tablero por sección con un
  botón a cada herramienta» y **no perder ninguna herramienta**. Eligió empezar por Ventas (antes «Pedidos»).
- **Cómo se hizo (sin mover ni renombrar ningún menú de Odoo ni xmlid):**
  - `data/mapa_panel.json`: un grupo puede traer `secciones` (su menú propio en la barra: hojas por xmlid, carpetas con
    `hijos` o con el `arbol` de un menú de Odoo, y una carpeta `recoge_el_resto` donde cae lo que no se nombró) y
    `en_el_tablero` (lo que sale de la barra porque vive en el tablero). `models/panel.py` los pasa;
    `js/panel.js › seccionesPropias` arma el árbol. El grupo conserva la clave `pedidos` y ahora se llama **Ventas**
    (también `MENUS_RENOMBRADOS['sale.sale_menu_root']`).
  - Barra de Ventas, 8 entradas: Tablero de ventas · Nueva venta · Pedidos · Cotizaciones · Facturas · Devolver, cambiar
    o anular · Reportes de ventas · Ajustes de ventas.
  - **Tablero de sección**, genérico: `data/tableros.json` (qué lleva cada uno), `models/tablero_seccion.py`
    (`dcasa.tablero.seccion.datos(seccion)`), acción cliente `dcasa_tablero_seccion` con la sección en el contexto,
    `js|xml|scss/tablero_seccion.*`. Arriba las cifras (las mismas definiciones del Inicio), en medio «Espera por ti»
    (el conteo es el de la lista que abre: dominio de la acción + su filtro `search_default_*`) y abajo los botones.
    Cada quien ve solo lo que su menú le deja ver (se comprueba el menú **y todas sus carpetas**) y nadie ve el conteo
    de una lista que no puede leer. Para sumar Envíos, Productos…: una sección nueva en `tableros.json`, un método
    `_cifras_<nombre>`, una acción con su contexto y las `secciones` del grupo en el mapa.
  - El menú del tablero va con secuencia -1 bajo `sale.sale_menu_root`: tocar «Ventas» abre el tablero.
  - Guía: tarea `tablero-ventas`. Brian: pantalla `tablero_de_ventas`.
- **Pruebas:** `dcasa_interfaz/tests/test_tablero_seccion.py` (servidor y navegador), y al día
  `test_mapa_panel.py`, `test_una_pantalla_un_lugar.py`, `dcasa_pedidos/tests/test_linea_tiempo.py` y
  `dcasa_guia/tests/test_llevame_navegador.py`.
- **Sigue (cada etapa con el visto bueno del dueño):** Envíos (con los datos de `dcasa.chofer.panel` del hilo de
  choferes), Conversaciones con su menú y «Mail Marketing», Productos y Clientes, Finanzas/Tienda online/Marketing,
  perfiles (Bodega, Marketing) y las herramientas de la Zona de ataque en la Bandeja.

## Una pantalla, un solo lugar en la barra del panel (2026-12-31; **sin unir ni publicar**, rama `claude/project-thread-s8uwu1`)

- **Qué pasaba:** lo que el mapa del panel saca a un grupo propio («Precios en combo» y «Descuentos por autorizar» en
  Descuentos, «Productos» fuera de Pedidos, el carrusel y la campaña en Contenido…) seguía saliendo también en la sección
  de origen. Al tocarlo ahí, la barra saltaba al otro grupo (el dueño: «toco Precios en combo en Productos y me lleva a Descuentos»).
- **Arreglo:** `sinLoQueTieneSuGrupo` en `addons/dcasa_interfaz/static/src/js/panel.js`; la usa `secciones()` de la barra
  (y el cajón del celular, que la hereda). No se mueve ni se borra ningún menú de Odoo. Prueba de navegador:
  `tests/test_una_pantalla_un_lugar.py`.
- **Lo grande está en propuesta, sin tocar código:** el reordenamiento de todos los menús (Pedidos, Envíos, Productos,
  Conversaciones con menú propio, tableros de entrada) espera el visto bueno del dueño.

## El chat de la tienda vende y WhatsApp queda como dato (2026-12-31, rama `claude/project-thread-d5yl0d`; **sin unir ni publicar**)

- **Comparado con la tienda de referencia:** el chat de la web es el mismo motor (se amplía, propone productos, arma el
  carrito, calcula el envío, da la cotización en PDF, notas de voz). Lo único que no se trajo es el robot de la burbuja
  (imágenes del molde). Viene encendido.
- **Qué cambia:** la burbuja se mueve cada tanto y suelta un halo las primeras veces; «Pregunta en el chat» en la
  búsqueda sin resultados y en el carrito vacío; en el pie el WhatsApp es el número a la vista, sin botón; la tarjeta
  vieja de producto pierde el WhatsApp al lado del carrito. Detalle en [BRIAN_TIENDA.md](../BRIAN_TIENDA.md).
- **Al escribir el número** (Sitio web › Ajustes › «WhatsApp de ventas») siguen saliendo, a propósito: el número en el
  pie y en «Horario y contacto», los botones de las páginas de contacto, «¿Dudas? Escríbenos» al pagar, «Coordinar mi
  entrega por WhatsApp» después de comprar, el ícono dentro del chat y la burbuja verde donde el chat no sale (Mi cuenta).
- **Tras la prueba en vivo del dueño (2026-12-31):** el asistente se llama **Daniel** (Odoo, página y Worker de Juan:
  hay que publicar los dos); el pie ya no lleva horario (se enciende en Sitio web › Ajustes si hace falta) y cada forma
  de pago sale con su ícono, Yappy una sola vez; el chat no se reabre solo en el carrito y la burbuja se aparta de los
  botones de la lista; el formulario de contacto queda con la etiqueta «Contacto del sitio web» y avisa al correo de la
  empresa ([CORREO.md](../CORREO.md) § 8). Los botones de WhatsApp abren el formulario mientras no se escriba el número.
  **Sin resolver:** en celular «cuidado de la piel» trajo sostenes (relevancia de la búsqueda del chat).
- **Probado en local** con el Worker simulado, en celular y computadora. **Sin probar:** el chat en vivo en midapty.com
  (esta sesión no llega al sitio).
- **Falta:** el «sí» del dueño para unir y publicar, y escribir el número en Ajustes.


## Correo «Recibimos tu pedido» (2026-12-31, `dcasa_correo` 19.0.1.3.0; sin unir ni desplegar)

- A quien compra en la tienda en línea y todavía debe algo (contra entrega, pago en la tienda, abono o transferencia) le llega
  qué pidió, el total, lo pagado y lo que falta. Uno por pedido; encendido de fábrica. Ver [CORREO](../CORREO.md).
- Corregido: con la «Factura automática», el correo de la factura del abono decía «¡Tu compra está pagada!» a quien todavía
  debía el resto. Ahora es el correo del abono, con las cifras del pedido.
- En producción el correo a clientes está encendido desde el 2026-12-31 (remitente `ventas@` del dominio de la tienda).

## La pantalla del chofer, paso a paso y con colores que dicen algo (2026-12-31; **propuesta, sin unir ni publicar**: espera el «sí» del dueño)

- **Qué avisó el dueño:** tras su entrega de prueba, «¿Cómo salió?» era mucho texto y, con el celular en oscuro, el botón
  «Marcar: Entregado» (azul marino) se perdía en el fondo azul medianoche. La usarán personas de 50 a 70 años.
- **Qué cambia en `/choferes`:** el camino del pedido va numerado (Tomado · En camino · Cobrar, si hay algo por cobrar ·
  Entregar), una franja «Ahora: …» dice qué toca, y «¿Cómo salió?» son tres opciones grandes con dibujo: **Entregado** en
  verde relleno (un toque y «Sí, ya lo entregué»; la nota y la foto quedan debajo, opcionales), «No estuvo en casa» en ámbar
  y «Se devolvió» en rojo. Cuánto cobrar va en grande; sin cobrar, «Entregado» espera y el botón de abajo lleva a cobrar.
- **Colores:** verde = salió bien, ámbar = ojo, rojo = no se pudo, y `--pri` = lo que toca (marino de día, dorado claro de
  noche). Sin mayúsculas sostenidas. El dorado sigue solo sobre azul de día. El enlace `/repartidor/<secreto>` usa los mismos.
- **Dónde:** `dcasa_choferes/views/choferes_templates.xml` y, en `dcasa_choferes_auto`, `cobrar_templates.xml` y
  `repartidor_templates.xml`. Solo plantillas y estilos: ni rutas, ni reglas, ni datos. Sigue sin script.
- **Pruebas:** `test_de_dia_y_de_noche_cada_boton_del_pedido_se_ve_y_se_lee` (Chrome, claro y oscuro: letra 4.5 a 1 y forma
  3 a 1; con la hoja de antes falla de noche) y `test_el_camino_tiene_el_paso_de_cobrar_y_no_deja_entregar_antes`.
- **Capturas** de cada paso en claro y oscuro: carpeta `pantalla-chofer/` de los archivos del proyecto.
- **No se tocó:** lo del PR #60 (ícono, avisos, `push_templates.xml`) ni lo del PR #57 (fichas del panel y pago a choferes).

## Lo que vino de Baby Caleb, el aviso de la hora de corte y los lugares sin cobertura (2026-12-30; **en producción desde el 2026-12-30 a las 8:50 p. m.**: main 864cc97, imagen probada 6a180e9, corrida 52858544083, Desplegar 52877304898, Desplegar Juan 52879283919)

Pedido de ABRINAY en la sesión fija el 2026-12-30.

- **Juan cotiza sin perder la venta** (juan/src/odoo/cliente.ts, motor/herramientas.ts, motor/conversacion.ts; Odoo: herramientas_juan_cotizacion.py con candado): `cotizar` se pide una vez más si Odoo tarda (18 s por intento), sin duplicarse; si falla dos veces, pasa a una vendedora. Un «si» o un «2» llega a `registrar_pregunta_sin_respuesta` con la pregunta que contestaba.
- **Barriadas** (herramientas_juan_envios.py): barriada y corregimiento en cualquier orden sin lista; solo el distrito → `pedir_barriada`; si todos cuestan igual, sale el precio sin escoger.
- **La casa antes del pago**: solo en el prompt (aquí Juan no cobra; el enlace lo saca una persona y el punto no lo frena, decisión del 2026-12-20).
- **Aviso de la hora de corte** (website_dcasa/models/hora_corte.py, docs/HORA_CORTE_ENVIO.md): Sitio web › Configuración › Ajustes; sin hora, no sale. Sale en /shop/payment, en la página del enlace de pago, en /mi-compra y en el mensaje con el enlace.
- **Lugares «Sin cobertura» sin enlace de pago** (dcasa_envio_zonas/models/cobro.py, dcasa_zona_ataque/models/enlace_pago.py): freno firme para ventas de la Zona, vendedoras y Brian; retiro y agencia siguen.
- No se trajo: la lista recordada de lugares, el turno rehecho, agencia por distrito (no existen aquí).

## Privacidad y Seguimiento de ventas (2026-12-31; **en producción desde el 2026-12-31 a las 10:45 p. m.**: main 1cf5abc, imagen probada c2535a0, corrida 53073286819, Desplegar 53082750112 con respaldo previo)

- **La compra web sin cuenta de otra persona** (cuelga de la ficha dueña del celular) ya no se ve en /my (5 reglas en dcasa_contactos/security/portal_compra_sin_cuenta.xml), no entra en el carrito ni en el pago exprés (website_dcasa/controllers/main.py, `_dcasa_direccion_ajena`) y no sale para opinar (website_dcasa/models/resena.py). Viene de Baby Caleb y D'CASA (tema 42 de Chatman).
- **Seguimiento de ventas:** `iniciar()` en store.js respeta `this.version`; un filtro tocado mientras abre ya no lo pisa la primera lista (D'CASA 557f1bc2).
- **Prueba de Mermas** con el usuario en UTC: el último día del mes, de 7 p. m. a medianoche, fallaba por la hora del navegador (Baby Caleb 01a4cbf).
- Dos trampas de la noche: otra sesión publicó dos veces (PR 55 y 64) y la imagen vieja ya no se deja subir (base_al_dia=false en staging); hay que traer main y volver a correr. Y «/dcasa_pago_yappy» en TEST_TAGS no corre nada (usar «dcasa_pago_yappy»).

## Sigue (2027-01-01)

- Enlace único de Baby Caleb (be139443): datos, casa, «¿va para esta dirección?», pago, aviso de la hora de corte que respeta sábados, domingos y «Días sin envíos», y la lista cerrada de enlaces para el asistente (#leccion109).
- Los dos interruptores del enlace de pago desde las conversaciones los enciende la dueña (CRM › Configuración › Seguimiento de ventas › Ajustes).

## Nadie paga sin su envío, y retiro en agencia con casilla (2026-12-29; unido con lo de los choferes, **en producción desde el 2026-12-29 a las 9 p. m.**: Desplegar 52659229164, versión 0c1b1ddce2b8)

- **Qué pasaba:** con el envío por provincia apagado, «Entrega a domicilio» va por cotizar en $0 y se podía pagar con todo,
  Yappy incluido. Encendido, quedaba el mismo hueco en un lugar sin tarifa.
- **Arreglo:** `addons/dcasa_envio_zonas/models/cobro.py` y [ENVIO_POR_PROVINCIA.md](../ENVIO_POR_PROVINCIA.md) › «Nadie paga sin su envío».
- **Ojo al publicar:** la regla empieza a regir al encender el envío por provincia, no antes.
- **Decidido por el dueño (2026-12-29):** el envío sigue **dentro del precio**, como el plan del 23. No se bajan precios.
- **Revisión independiente:** encontró que un clic de una vendedora abría el pago (se miraba quién tocó la línea por última
  vez) y que un pago abierto antes de cambiar la dirección entraba sin aviso. Arreglado con su prueba.
- **Falta:** encenderlo, y las tarifas y agencias confirmadas del retiro.

## Los choferes cobran en su panel y no se entrega sin cobrar (2026-12-29; unido con lo del envío, **en producción desde el 2026-12-29 a las 9 p. m.**, junto con lo del envío)

- **Qué cambia:** el panel `/choferes` dice cuánto cobrar y deja anotar el efectivo (o cobrar con Yappy/tarjeta); no deja marcar
  «Entregado» si falta cobrar; se puede cobrar el saldo de un abono; «Liquidar» pregunta cuánto efectivo trajo. Detalle en
  `docs/CHOFERES.md`, «Cobrar desde el panel».
- **Dónde:** `dcasa_choferes_auto`, `dcasa_cobro_entrega`, `website_dcasa` (libro del efectivo).
- **Pruebas que no corrían:** `TestCobroDelChofer` usaba un mixin HTTP sin `HttpCase` y nunca se ejecutaba. Ya corre.
- **Recorrido completo** con un chofer ficticio en una base de prueba local. **Sin probar:** una pasarela real.
- **Decidido (dueño, 2026-12-29):** al motorizado se le paga la tarifa fija del plan aprobado, no el envío completo; el envío va
  dentro del precio. Un paquete que el cliente no ha pagado queda «En espera» (`dcasa_pago_motorizados`).
- **En vivo falta configurar:** choferes, el pago si fue y no pudo entregar, las condiciones del abono y encender el envío por
  provincia anotando cuánto del precio es envío. La cuenta de «Envíos por pagar» se deja vacía.

## Juan corrige la misma cotización (2026-12-28; **en producción desde el 2026-12-29 a las 9 p. m.**, salió con el PR #52; Juan en cbd7690. Con él salieron los dos arreglos de la propuesta 28: Sofía no pierde lo escrito y el número de casa a la vista)

- **Qué cambia:** si el cliente cambia su pedido en el chat, Juan corrige la MISMA cotización (mismo número, PDF nuevo que
  reemplaza al anterior) en vez de armar otra. Si pide algo además, arma otra aparte. Si no está claro, le pregunta una vez:
  «¿Te cambio la cotización que te mandé o te hago otra aparte?». La idéntica ya no se duplica pasadas dos horas.
- **Permiso:** propuesta 22 de Chatman, con el «sí» de la persona dueña hasta producción. Viene de la tienda hermana y se adaptó
  aquí: la promoción por pares se acomoda sola al corregir (3 cajas $55.00 → 2 $35.00 → 5 $90.00 en la misma cotización) y usa
  el candado común entre corregir y cobrar (`_dcasa_apartar_para_cobro`), no un `SELECT … FOR UPDATE`.
- **No se corrige sola:** la que se está pagando o tiene el comprobante en Caja, la que tiene un enlace de pago vigente, y la
  que ajustó una persona del equipo. Ahí Juan arma otra aparte o pasa a una vendedora.
- **Dónde:** `addons/dcasa_conversaciones/models/herramientas_juan_cotizacion_corregir.py`, el prompt de Juan
  (`juan/src/dcasa/prompt.ts`) y `docs/JUAN_ODOO.md`. Cambia `juan/`: al publicar hay que desplegar también Juan.
- **Revisión independiente (2026-12-28):** encontró tres fallas medias y se arreglaron con su prueba: corregir le subía el precio
  a lo que el cliente no cambió, no respetaba un envío puesto a mano por una persona y dejaba viejo el «total que tiene el
  cliente». Los límites que quedan están en `docs/JUAN_ODOO.md`.
- **Un solo cambio:** se programó dos veces el mismo día (PR #48 y PR #49). Quedó el #48, que lleva dentro el #49 entero (con lo que
  encontró su revisión) y además: el candado probado con dos conexiones de verdad, y que una cotización vieja sin huella con el
  precio puesto a mano cuenta como «la ajustó una persona».
- **Falta:** el CI con staging, unir y publicar (Odoo primero y después Juan; de noche y avisando la hora, `docs/DESPLIEGUE.md`).
- **Probado en local** con todos los módulos instalados: 202 pruebas de cotización, envíos, pares, CRM y candado, 0 fallas; y
  las 3037 del Worker de Juan. **Sin probar:** una conversación real por WhatsApp.

## Sofía ya no pierde lo escrito si se toca «Revisar ahora» muy pronto (2026-12-28; en borrador, sin publicar)

- **Qué pasaba:** la pantalla pide lo pendiente al abrir. Si alguien tocaba «Revisar ahora» antes de que llegara, esa respuesta vieja
  llegaba después, quitaba la tarjeta nueva y se perdía lo escrito. Lo avisó Baby Caleb; el código de aquí era el mismo.
- **Arreglo:** cada pedido lleva su número y uno viejo no pisa a uno más nuevo (`pedir`, en `dcasa_sofia/static/src/js/sofia.js`).
- **Prueba:** `test_una_respuesta_vieja_no_borra_lo_que_se_esta_escribiendo` falla con el código de antes y pasa con el nuevo.

## Al aceptar el punto del mapa, el número de casa queda a la vista (2026-12-28; en borrador, sin publicar)

- **Qué pasaba:** al tocar «Sí, aceptar» se quita del historial el paso de la capa, y el navegador devolvía la página a donde estaba al
  abrirla: el número de casa tenía el foco pero podía quedar fuera de la pantalla. Lo avisó Baby Caleb; se reprodujo con una página
  suelta en Chromium, no en la tienda.
- **Arreglo:** mientras la capa está abierta, `history.scrollRestoration` va en «manual» y vuelve a «auto» al quitarse el paso.
- **Prueba:** `test_2` de `test_capa_mapa.py` ahora mira que el número de casa se vea, no solo que tenga el foco.

## Google y Facebook vuelven a leer la tienda, claves de Yappy y Juan contesta lo pendiente (2026-12-28; en producción desde las 4:48 p. m. de Panamá)

- **En vivo:** `d1d3366c1135` (Desplegar 52391732742, CI/CD 52376755553 con staging), imagen
  `sha256:9d46dac559a0a678d31ad7721f2521874a49eb4da2a9caca91ffb0a6165e20c5`, con el «sí» del dueño y respaldo previo. Odoo abajo unos 3
  minutos; sana y los 600 s de vigilancia con la base al día. En `main` es el PR #50 (`6517054f`), mismo árbol.
- **robots.txt:** `User-agent: *` sin reglas se juntaba con el primer `Disallow: /` y vetaba a todos los buscadores. Ahora lleva `Allow: /`
  y se comprobó en vivo después de subir. Detalle en `docs/SEGURIDAD_ACCESO.md`.
- **Yappy:** con esa subida el contenedor arranca de nuevo y toma las claves que el dueño puso en Cloudflare. Falta la compra de prueba.
- **Juan (PR #51, solo el Worker):** al volver un chat al asistente, contesta lo que el cliente preguntó mientras nadie lo atendía.
- **WhatsApp oficial:** conectado y contestando en la prueba del dueño. **Falta:** probar que una persona conteste desde Conversaciones, y que
  el aviso de «un cliente pide una persona» le llegue a alguien: no hay ningún Telegram vinculado. Después, el número en la tienda.
- **Falta también:** otra lectura en el Depurador de Meta, la «Eliminación de datos» de la app, y conectar Instagram y Messenger.

## Yappy directo, encendido y con un cobro real (2026-12-29)

- **En vivo:** Botón de Pago creado en Yappy Comercial para `https://midapty.com`; las cuatro variables `YAPPY_*` están en el panel del
  Worker `midapty` (`--keep-vars` las conserva) y «Yappy directo» quedó Activado por decisión del dueño.
- **Comprobado en real:** una compra pequeña de la web quedó confirmada, con su factura pagada. La cerró el aviso firmado de
  Yappy (un solo aviso «E», sin confirmación a mano).
- **Sin comprobar:** un pago rechazado, uno cancelado y uno con la página cerrada a mitad.
- **Consulta de pagos (2026-12-31, en la rama `claude/project-thread-fkphrf`, SIN desplegar):** con las tres claves `YAPPY_API_*`
  de «Integraciones», un cobro cuyo aviso se perdió se confirma solo si no hay ninguna duda (`docs/YAPPY.md` §17). Probado solo con un
  Yappy simulado. Falta: que el dueño pegue las claves, desplegar con su «sí» y pulsar «Probar conexión».
- **Propuesta, sin construir:** usar la misma consulta para cotejar los comprobantes del chat; Caja sigue aprobando.

## Pruebas de navegador en el CI, sus arreglos, y premios quietos con el pago en camino (2026-12-28; en producción desde las 2:22 a. m. de Panamá)

- **En vivo desde las 4:13 a. m.:** `0b62676ca3eb` (Desplegar 52262933071, CI/CD 52249799483), imagen
  `sha256:92dfa82f940679ac0d93f233aa7f4ca37bb14d879c05285bf09c85ed9373c8ab`: el PR #46 (el carrito web con el comprobante en
  Caja, abajo). Respaldo previo, sana y los 600 s de vigilancia con la base al día.
- **Antes, desde las 2:22 a. m.:** `220343434206` (Desplegar 52246590175), imagen
  `sha256:ca7a77196cc84da12484314aac433cd5620aa15f53b0ae220b1a5808efedb467`, con el «sí» del dueño y respaldo previo. Odoo estuvo
  abajo unos 2 minutos y medio; sana, y los 600 s de vigilancia con la base al día. En `main` es el PR #37 (`470b4f63`), mismo árbol
  que el commit probado `22034343` (CI/CD 52229768494, con staging). Con él entraron el #39 y el #42, que se cierran como incluidos.
- **Y antes de esa:** `fb7c733db1be` (Desplegar 52223010819), imagen `sha256:a11ff4afee435a3eb89000f8492bf4495ba5854c058c00269aed1890d5d0299f`.
- **Qué salió:** las pruebas de navegador corren en el CI (cinco partes); «Confirmar» una venta vuelve a preguntar por las novedades;
  la pastilla de disponibilidad, el botón del asistente en tabletas y la barra de abajo con el teléfono acostado; y lo de premios y
  cambios a mano con el pago en camino (detalle abajo, en «Corregir una cotización»).
- **Dos pruebas que fallan a veces en el CI sin que falle la tienda** (las dos pasaron al repetir la parte):
  `test_cabecera_con_la_pagina_abierta_desplazada` usaba la aplicación pública antes de que existiera (ya arreglada, espera al
  servicio); y en `dcasa_pago_yappy` Chrome se cierra con la página de estado a media carga y deja un «TypeError: Failed to fetch» que
  `scripts/test.sh` cuenta como error aunque las 4165 pruebas pasen. Arreglada el 2026-12-28 en el PR #48
  (en borrador): la prueba esperaba solo a que cambiara la dirección; ahora espera a que la página termine de arrancar.
- **Falta verlo** en un teléfono de verdad: el mapa con Google Maps real, el teclado sobre el buscador y el permiso de ubicación negado.

## El mapa de la dirección a pantalla completa (2026-12-27; en producción desde ese día, 11:22 p. m. de Panamá)

- **En vivo:** `fb7c733db1be` (Desplegar 52223010819), imagen
  `sha256:a11ff4afee435a3eb89000f8492bf4495ba5854c058c00269aed1890d5d0299f`, con el «sí» del dueño y respaldo previo. Sana a los 4
  minutos y los 600 s de vigilancia, con la base al día. En `main` es el PR #41 (`d89065e5`). Con ella salieron el #38 y el #40.
- **Falta verlo** con Google Maps de verdad y en un teléfono.
- **Qué cambia:** en «¿Dónde te entregamos?», «Marcar en el mapa» abre el mapa a pantalla completa, con el buscador arriba y una hoja
  abajo con la zona, el envío y «Sí, aceptar». Detalle: `docs/UBICACION.md`. El dueño lo pidió con su «sí» hasta producción
  tras verlo en la tienda hermana. Reemplaza la franja del PR #37, que no se une.
- **El «atrás» del teléfono** cierra el mapa sin borrar lo escrito (viene del PR #37, que ya se puede cerrar).
- **De paso:** a 320 px de ancho «Confirmar ›» se salía 3 px y ensanchaba la página de la dirección. Arreglado (`dcasa.scss`).
- **Probado en local con Chrome** (el CI se salta las pruebas de navegador hasta que entre el PR #39): todo `dcasa_ubicacion`,
  `website_dcasa` y `dcasa_cierre_venta`.
- **Visto y NO tocado:** con «Pago en una sola página» encendido (hoy apagado), al guardar la dirección en la prueba sale «No pudimos
  seguir. Revisa tu señal…» aunque la dirección sí queda guardada. Pasa igual sin este cambio. Mirarlo antes de encenderlo.

## Pruebas de navegador encendidas en el CI (2026-12-27; unidas el 28-dic con el PR #37)

- El CI se saltaba todas las pruebas de Chrome (unas 600) porque faltaba `websocket-client`; `scripts/test.sh` no lo nota porque
  Odoo las marca «skipped». La rama `claude/pruebas-navegador-…` lo instala. Al encenderlas salieron 26 pruebas rojas.
- De las 7 que tocan al cliente, 2 eran defectos de verdad y van arreglados en la misma rama:
  - **Confirmar una venta nunca preguntaba por las novedades**: el «Confirmar» que se ve es el de `dcasa_venta_guiada` (esconde los
    dos de Odoo) y no llevaba la marca `dcasa_camila_preguntar`. Ahora la lleva (`dcasa_venta_guiada` 19.0.1.0.1).
  - **La pastilla de disponibilidad bajaba de renglón en celulares de 360 a 390 px** (la letra de la marca es más ancha): va más
    apretada hasta 430 px (`dcasa_catalogo` 19.0.2.6.1). Solo «Quedan pocas» a 360 px sigue bajando, pegada al precio.
- Las otras 5 eran pruebas viejas (producto sin foto en la portada, columna «Combo» que ahora viene escondida, y una medida que
  buscaba el marco de Mi cuenta en páginas que no lo llevan).
- De las 10 de la caja de respuesta del panel de conversaciones, 2 destaparon defectos de verdad del panel, arreglados:
  - **En tableta (768 a 991 px) el botón flotante del asistente tapaba «Enviar» y «Nota interna»**: el hueco empezaba en 992 px
    y el botón se ve desde 768 (`dcasa_brian` 19.0.1.1.1).
  - **Con el celular acostado (400 px de alto o menos) la barra de pestañas de abajo se comía la pantalla**: ahí se esconde y
    vuelven las tres rayas de arriba (`dcasa_interfaz` 19.0.1.8.1).
  Las demás medían «pegada abajo» contra el borde de la pantalla sin contar esa barra, o buscaban la franja «Falta conectar el
  bot», que desde el 12-dic solo ve Gerencia.
- Las 9 de referencias visuales se pusieron al día con el diseño de hoy (decisión del coordinador, se deshace fácil): la portada
  es la de la vitrina (hero azul marino, cabecera casi opaca encima), el panel lleva menú lateral y barra de abajo, el aviso de
  cookies usa el dorado de bordes y la burbuja se esconde en el carrito del celular. Se borraron las capturas del hero del molde.
- **Falta:** repartir mejor las partes del CI (la parte 1 se corta por tiempo) y ver la corrida completa en verde.
- **Reparto en cinco partes (28-dic):** con el navegador encendido la parte 1 de 3 pasó de las 2 h y GitHub la cortó
  (corrida 52190508422; las partes 2 y 3 en verde). Ahora son 5 (la 5 es solo `dcasa_cuadre`) y en el reparto una prueba de
  navegador pesa 6 (`PESO_NAVEGADOR` en `scripts/test.sh`).


## Corregir una cotización mientras entra su pago (2026-12-27; en producción desde ese día, 1:51 p. m. de Panamá)

- **En vivo hasta el 27-dic en la noche:** `806f76625123` (Desplegar 52155149487), imagen
  `sha256:682454c3bc441f1f172a175bc4237fc96d4261026807d38d6a8e68a30869c791`, con el «sí» del dueño y respaldo previo. Sana a los 4
  minutos y los 600 s de vigilancia, con la base al día. En `main` es el PR #36 (`d0294dd0`).
- **El PR #38 (límites de las herramientas de Brian) y el #40 («Cobrar premio»)** salieron con la subida del mapa.
- **El fallo era real.** Con dos conexiones, en una copia: 5 de 6 cruces terminaban sin error y con montos distintos (comprobante o
  pago por $10.70 y la venta en $21.40 o $53.50). Solo se veía el que corrige primero y manda el comprobante después.
- **El arreglo:** un solo candado (`dcasa_base/models/candado_cobro.py`) que toman los dos lados: quien corrige (Zona, Brian, el
  panel de combos, el descuento con clave de Gerencia, el envío de Juan, «¿Cómo se entrega?», el enlace del cliente, marcar la casa) y quien cobra (el comprobante a Caja y la transacción al nacer). El
  segundo choca, Odoo repite su petición y ya ve lo que hizo el primero.
- **`_correr` se tragaba el choque** («error inesperado»). Ahora sube si llama el MCP o la API de Juan; en el chat y Telegram se
  avisa que se pida de nuevo en otro mensaje. El MCP leía el cuerpo sin guardarlo: repetida, la petición llegaba vacía.
- **Cambia algo que se nota:** con un pago en curso (también uno abierto hace menos de 2 horas y sin terminar) o un comprobante en
  Caja, la Zona, Brian y el panel de combos ya no cambian los productos de esa cotización, y el descuento con clave no entra. Para otra compra se arma una nueva.
- **«Cobrar premio» en el mostrador (PR #40; en vivo desde la subida del mapa):** bajaba el total con un pago o un comprobante en
  camino; comprobado en una copia. Ahora avisa y el código sigue sirviendo. El carrito de la tienda web no cambia.
- **Premios con el comprobante en Caja:** resuelto con el PR #42, en vivo desde el 28-dic (dentro del #37, arriba).
- **El carrito web con el comprobante en Caja (PR #46, en vivo desde el 28-dic):** el cliente ya no puede
  cambiar esa compra; queda quieta con un aviso y lo nuevo va en otro carrito. Si Caja lo rechaza, el carrito vuelve.
- **Sigue abierto:** un comprobante que nadie resuelve deja su premio sin vencer.
- **No cubre** (corregir a mano en Ventas ya avisa y frena desde el PR #42) a quien lleva más de 2 horas en la página de Tilopay sin pagar: si el monto no cuadra, lo mira Caja.
- Prueba con dos conexiones: `DCASA_PRUEBA_CONCURRENCIA=1 TEST_TAGS=/dcasa_zona_ataque:TestCandadoReal scripts/test.sh`.

## Cierre del repositorio (2026-12-26, 11:22 p. m. de Panamá)

- **En producción hasta el 27-dic:** `d01144659168` (Desplegar 52054705032, aplicado a las 11:08 p. m.), imagen
  `sha256:0e28bd415ab536165729a65a77659871e0cfc6c673dd0209a6bd4a0fc3beb44e`. Mismo código que `main` en `a455c211` (PR #34; con
  él entraron #22, #32 y #33). Sana los 600 s de vigilancia, con la base al día. No queda código en `main` sin desplegar.
- **La anterior:** `3a58406f5f3d` (Desplegar 51993759289, 2:05 p. m.), imagen
  `sha256:f980fccb5e2a859068f52a8c6fc44fbe19445a42e6aaff1d7df97cdce521164a`, `main` `dea30960` (PR #27, con #21, #28, #29, #30 y #31).
- **Páginas guardadas en midapty.com:** la portada y `/shop`, completas; `/black-weekend` sale «falta».
- **Ramas:** se borraron las 66 ya unidas, tras comparar su contenido con `main`. Se conservan a propósito `catalogo/tommalo-datos`
  (la usa de fábrica *Cargar catálogo*) y `claude/enciende-impulso` (su punta, `517fe3ac7d74`, es el `app_version` de `estable-1`).
  Desde las sesiones de Claude no se pueden borrar ramas (403 del proxy): lo hace el dueño en GitHub.
- **Google Maps:** el dueño guardó las dos claves en Cloudflare y la tienda arrancó después de eso. Falta que pruebe el mapa al pagar.
- **Por comprobar:** ensayar la vuelta a `estable-1`. (El cruce entre corregir una cotización y cobrarla ya se reprodujo: ver abajo.)
- **Falta (personas):** las claves de Tilopay o Yappy, el visto bueno al texto del abono y encender los envíos
  ([DIA_DE_LA_CONEXION](../DIA_DE_LA_CONEXION.md)).

## Entrar con Google: política de privacidad (2026-12-26, `dcasa_google` 19.0.1.1.0)

- En producción desde el 26-dic, 11:08 p. m. `/privacidad` trae «Si entras con tu cuenta de Google» aunque el botón esté apagado. El dueño aprobó publicarla sin esperar
  al abogado.
- El dueño creó el cliente de Google, pegó el ID y el secreto en Ajustes y probó crear una cuenta nueva y entrar: funciona.
  **Falta:** verificar la marca ([MI_CUENTA_GOOGLE](../MI_CUENTA_GOOGLE.md), paso 8) y que el abogado lea el párrafo.

## TikTok avisa las ventas pagadas (2026-12-24, `dcasa_tiktok` 19.0.1.1.0; en producción y APAGADO desde el 26-dic)

El servidor avisa a TikTok cada compra web pagada de quien aceptó las cookies, sin nombre, correo ni celular
(docs/TIKTOK.md). Interruptor propio, apagado. Falta: la clave `TIKTOK_EVENTS_TOKEN`, el visto bueno del abogado y probar
con TikTok de verdad.

## Promociones, cambios y contacto (2026-12-26; en producción desde ese día, Desplegar 51993759289)

Pedido del dueño: ofertas encendidas ya, en los productos que dejan más. Detalle en [CIERRE_DE_VENTA](../CIERRE_DE_VENTA.md).

- Al actualizar se encienden solos paquetes, oferta del día, 5 % por pagar por adelantado, producto extra y la frase de garantía.
- El 5 % ya se entiende con «Pagar al recibir solo con abono»: un solo selector. Hasta que haya una forma de pagar en línea
  encendida, el 5 % no sale.
- Garantía de 3 meses (la legal para bienes nuevos: artículo 21 del Decreto Ejecutivo 46 de 2009) y cambios en 7 días
  (`dcasa_invoice`): se escriben una vez en Ajustes › Empresas › Documentos de la tienda y
  salen en la factura, la cotización y Términos.
- Correo de la empresa: `clientes@` más el dominio de la tienda, si estaba vacío. WhatsApp: **falta el número**; el logo del pie
  lleva al formulario y cambia solo al escribirlo en Sitio web › Ajustes.
- Segunda revisión independiente del dinero (26-dic), con Tilopay y Yappy simuladas. Corregido: a quien pagaba el total con su
  descuento, habiendo escogido abono o pagar al recibir en otra pestaña, Tilopay le cobraba y el pago quedaba en revisión;
  y un pago nuevo por el monto viejo no pasa (`dcasa_con_premio`). Queda, de antes: con un pedido ya confirmado para pagar al
  recibir, si el cliente termina además un pago viejo con tarjeta, Gerencia recibe el aviso pero el pedido sigue diciendo que
  se cobre en la puerta.
- **Por decidir:** las existencias. El 26-dic, 95 productos publicados en la tienda no salían en el catálogo del proveedor.

## Encender el envío por provincia desde Brian (2026-12-26, `dcasa_envio_zonas` 19.0.1.1.0)

El dueño aprobó su propuesta de envíos y pidió tenerla en producción. Como el repositorio es público, las tarifas y lo que se
le paga a cada motorizado no van en el código: entran por Brian con cuatro herramientas nuevas ([ENVIO_POR_PROVINCIA](../ENVIO_POR_PROVINCIA.md),
«Para encenderlo»). Subir este cambio no enciende nada.

- Hora de corte del motorizado: 3 p. m. (dueño, 2026-12-26). Portobelo y Costa Abajo van por la mensajería.
- **Se enciende el día que se conecte Tilopay o Yappy directo** (dueño, 2026-12-26): los pasos están en
  [DIA_DE_LA_CONEXION](../DIA_DE_LA_CONEXION.md). Falta su visto bueno a las condiciones del abono (sin ellas solo se cobra completo).
  Los motorizados los registran ellos.
- El retiro en agencia no se carga todavía: con varias agencias por lugar, falta que el cliente pueda escoger.


## ITBMS del 7 % ENCENDIDO por defecto, sumado al pagar (2026-12-26, rama `claude/project-thread-8em59j`; en producción desde el 26-dic, Desplegar 51993759289)

Decisión del dueño, ya sabiendo lo de la Ley 473 de 2025 (precio total a la vista): el precio se ve sin ITBMS, dice
«+ ITBMS», y el 7 % se suma al final. **No se le vuelve a preguntar.** No espera a la contadora.

- **Qué es:** `dcasa_base.poner_itbms(env, modo)` con `no`, `sumado` o `incluido`. `list_price` no se toca: $42.50 se paga a
  $42.50, $45.48 o $42.50 (39.72 + 2.78). Se elige en Ajustes › Sitio web; lo elegido a mano (`dcasa_base.itbms_a_mano`)
  manda sobre `DCASA_COBRA_ITBMS` (`0`, `1` o `incluido`), que ahora es solo el valor de fábrica: `1`.
- **Una sola venta:** botón «Quitar ITBMS» en la cotización (Gerencia, antes de confirmar; `sale.order.dcasa_sin_itbms`).
- **Corregido de paso:** el mensaje que acompaña la cotización decía «Los precios son más ITBMS» aunque no se cobrara.
- **Ojo:** con `incluido`, la ganancia de la ficha descuenta el 7 %. Los montos de reglas que dicen «sin ITBMS» (abono por
  precio, promociones de envío) se siguen midiendo sin él. El combo de campaña en la web solo sale si el precio es sin ITBMS.
- **«+ ITBMS» que faltaba:** complementos del carrito, precios por cantidad, producto extra al pagar y la oferta tras la
  compra. El carrito lateral enseña el 7 % en su propia línea.
- **Al encender:** los carritos abiertos suman el 7 %, menos el que tenga un pago en curso (ya se le mandó el total a la
  pasarela). El envío también lleva el 7 % si su producto lo lleva. Los productos creados con el ITBMS apagado lo reciben.
- **Después de subir, comprobar:** DRP-10913-7612 se ve a $42.50 + ITBMS y en el carrito paga $45.48.

## En producción el 2026-12-24, de madrugada: dos subidas

1. **12:20 a. m., `98afd02f34b1`** (PR #17, con #15, #16 y #19 dentro; `main` `a6fdb3cb2551`). Imagen
   `sha256:58cc2929b0390f547a8b9d3d6f290c56a5ac9d97a013168d3ff6d14d449a3506`, Desplegar 51516769407. Juan: 51519336161.
2. **12:46 a. m., `517fe3ac7d74`** (PR #23; `main` `0aa1788b`). Imagen
   `sha256:3fb17897590ec1933b2594d06a4c5b0a563188a00044f92a96386443601a78a1`, Desplegar 51520501545. Estuvo en vivo hasta el 26-dic.

Las dos: sanas, base al día, `midapty.com` responde, inventario igual (9,744 unidades). Tienda de impulso encendida; oferta
del día, promociones y barra de anuncios, apagadas. Envíos por provincia y abono, apagados. Si la 2 fallara, se vuelve a la imagen de la 1.

## Pago flexible a los motorizados (2026-12-26, `dcasa_pago_motorizados`; en producción desde el 26-dic, Desplegar 51993759289)

Contabilidad escoge si se les paga el mismo día, por semana, por quincena o por mes, para todos o distinto para uno, y marca
pagado con comprobante. Reglas en [PAGO_MOTORIZADOS](../PAGO_MOTORIZADOS.md). Lee el libro de `dcasa_envio_zonas`; sin el envío
por provincia encendido y sus montos escritos, la pantalla sale vacía. El usuario de la contadora lo crea el dueño.

## Primera versión estable propia: `estable-1` (2026-12-26; propuesta, sin ensayar)

Es la que estuvo en producción del 24 al 26-dic (Desplegar 51520501545, `517fe3ac7d74`), sana. Desde el 26-dic, 12:21 a. m., corre
la del pago en una sola página (Desplegar 51902338890, `a1533a2f9324`): si esa falla, `estable-1` es a donde volver. Ver
docs/VERSIONES_ESTABLES.md.
**Juan se puso al día el 25-dic, 10:19 p. m.:** Desplegar Juan 51889284738, `7a0407ec3f7d`, con el «sí» del dueño; `/salud` ya lo dice.
Hasta entonces seguía el de 51501582598 (`d14fee5226c3`), porque la corrida 51519336161 (24-dic) solo validó, no publicó.

## Más procesador y páginas guardadas (en producción desde 2026-12-26 19:05 UTC, `3a58406f`)

- Producción pasó de ½ a 1 vCPU (4 GiB, 8 GB) y `TIENDA_ESTATICA=on`. Ensayado de punta a punta en local con ese commit.
- Las páginas guardadas se renuevan con cualquier ajuste `dcasa_*` del sitio y a las 00:00 de Panamá.
- Staging NO las ensaya: al environment `staging` de GitHub le falta el secreto `TIENDA_FEED_TOKEN` (distinto al de producción).
- El «falta» que escribió ese despliegue es de `workers.dev`; cada dirección guarda las suyas. Desde ahora se mira la del dominio.
- Volver atrás: `"standard-1"` y `"off"` en `edge/wrangler.jsonc`, y desplegar.

## Pago en una sola página y envío desde el carrito (2026-12-24, `dcasa_cierre_venta` 19.0.1.1.0; en producción desde el 2026-12-26, APAGADO)

Pedido del dueño, con la tienda de la competencia como referencia. Cuatro piezas nuevas en la Tienda de impulso, todas
APAGADAS: pago en una sola página, envío a la vista desde el carrito, opiniones al pagar y la frase de garantía (vacía).
Reglas y detalles en [CIERRE_DE_VENTA](../CIERRE_DE_VENTA.md). Probado con el envío por provincia y el abono apagados y
encendidos. `dcasa_envio_zonas` ahora depende de `dcasa_cierre_venta` (para decir que el envío espera la dirección).

- Revisión adversarial independiente: encontró que, al irse la señal a mitad de guardar, el segundo toque dejaba el envío en
  la dirección vieja; que la entrega podía cambiar sin aviso antes de cobrar; y que un refresco fallido borraba lo escrito.
  Las tres, corregidas y probadas en el navegador.
- Falta: la frase de garantía del dueño, y probar un cobro de verdad con tarjeta y con Yappy desde esta página
  (en la copia local esas pasarelas no cobran).

## 2026-12-22: conexión con Chatman, preparada y APAGADA (rama `claude/dreamy-thompson-qfibzd`; en `main` desde el 24-dic)
- **Qué es:** Chatman es el lugar común donde los sistemas hermanos se comparan y sus agentes se dejan lo aprendido.
- **Qué entró:** la regla «Chatman» en `CLAUDE.md` y el flujo `.github/workflows/chatman-ficha.yml`, que manda nombres
  técnicos, versiones y huellas (ni código ni datos de clientes) y el documento de contexto agéntico.
- **Está apagado** hasta que exista la variable `CHATMAN_URL` del repositorio. No toca Odoo, el borde ni el despliegue.
- **Sigue:** unir este cambio (Chatman ya está en vivo desde el 2026-12-22), poner `CHATMAN_URL` (variable) y `CHATMAN_LLAVE` (secreto), y correr «Ficha para Chatman».

## Encender los diseños nuevos (2026-12-23, `dcasa_ficha_venta` 19.0.1.1.0; en producción desde el 24-dic)

El dueño quiere verlos en la tienda real. La migración enciende la Tienda de impulso, una sola vez, con las piezas que no
necesitan una cifra suya (la lista está en `ENCENDER`). Lo demás queda apagado aunque tuviera un monto o una regla escrita:
envío gratis, promos, oferta del día, paquetes, premio por pagar antes y fecha de entrega. Si ya estaba encendida a mano,
no toca nada; una instalación nueva sigue naciendo apagada. Las insignias quedan apagadas: con el catálogo recién subido,
todos los productos dirían «Nuevo».

- Falta: las cifras del dueño para lo que quedó apagado.

## Al día con la tienda de referencia, segunda vuelta (2026-12-23, rama `claude/project-thread-qtugl6`; en producción desde el 24-dic)

Se trajo lo que la tienda de referencia hizo desde `2416e5be`: #182, #184, #185 y su última tanda sin unir (`0ee4eb0a` más
los dos arreglos de facturas `f8672f0b` y `a517707c`), adaptado a Mida:

- **Choferes:** la app en cinco pestañas (Disponibles, Mías, Ruta, Historial, Cuenta) y «Disponible / No estoy». «Mi
  cuenta» y los entregados por semana de Mida se conservan.
- **Mis pedidos:** página propia con filtros y la línea Pago → Bodega → Chofer, la misma arriba del chat.
- **Pagos por validar** en columnas, y mandar el comprobante a Caja desde Conversaciones (interruptor apagado).
- **Envío en el chat:** «🚚 Envío» y «¿Cómo se entrega?» en Conversaciones y en la Zona, «Mensajería» como forma de entrega.
- **Enlace de pago:** vence, no cobra lo agotado y el cliente puede completar sus datos (esto último, apagado).

**Propio de Mida (el dueño, 2026-12-23):** los datos de envío son OBLIGATORIOS para las vendedoras. `DCASA_ENVIO_OBLIGATORIO=1`
(`docker/negocio.env`) lo enciende una sola vez al arrancar, con «Envío en el chat para las vendedoras» y «Pagos por validar» en
el Inicio de Caja; lo que cambie
Gerencia se respeta. Vale sin tienda física (en la referencia la regla no corría sin «Retiro en tienda»), y mientras no haya
tarifa una persona le pone el precio al envío a domicilio (`dcasa.envio.reglas._precio_a_mano`).

**No se trajo / quedó apagado:** el «pago semanal» de choferes de la referencia (sin unir allá; Mida ya tiene lo suyo); la
comisión por ventas sin mensaje (`venta_propia_desde` vacía: es dinero, la decide el dueño); WhatsApp interno.

**Revisión adversarial independiente (2026-12-23):** nada grave. Se corrigió: un pedido que «regresa a la tienda» no se manda a
otro chofer hasta que Bodega lo recibe, y ahí la salida deja de ser del chofer que lo dejó; el precio a mano no se abre si la
casa del cliente tiene tarifa, y uno mal escrito se corrige ahí mismo; y la regla de entrega no se salta por el contexto ni
marcando la venta como «de la web». Queda igual que en `main`: quien tenga dos cuentas, una con Caja, podría validar lo que
mandó con la otra (se compara la cuenta, no la persona).

**Pruebas del navegador que ya fallaban en `main` y siguen igual (no son de esta rama):** la caja de responder de Conversaciones
en el celular espera estar pegada al borde de abajo y la barra inferior de Mida ocupa esos 60 px (`TestCajaDeDosRenglonesEnElCelular`,
`TestPanelEnElCelular`); la caja vacía mide 135 px y no 130 (`TestDisposicionDeEscritorio`); «Enviar» a 768 px; y el aviso de
«Sugerir» sin bot. Hay que ajustar esas pruebas (o la caja) en otra propuesta.

**Falta (personas):** la tarifa de envíos (otro hilo), alta de choferes, y cuenta y diario de envíos por pagar.

## Ficha que vende y píxel de TikTok (2026-12-23, módulos nuevos `dcasa_ficha_venta` y `dcasa_tiktok`; en producción desde el 24-dic)

Sale de comparar la tienda con la auditoría de la competencia que trajo el dueño. Todo apagado y sin cifras:

- En *Tienda de impulso*: paquetes de 2 y 3, fecha estimada de entrega, «Paga al recibir», guía de tallas, «Quedan 3» por
  talla y opiniones con foto (docs/FICHA_QUE_VENDE.md). El contador falso de «pedido reservado» no se hizo a propósito.
- Píxel de TikTok (docs/TIKTOK.md). El de Meta ya estaba: a los dos les falta el ID del dueño y el visto bueno del abogado.
- Va encima de «Cierre de venta». El motor de promos de `dcasa_impulso` ganó dos ganchos (`_del_carrito`, `_rebajar`).
- Una revisión independiente, con segunda lectura, encontró fallas en paquetes, pedidos cancelados o copiados, fotos y
  medición; corregidas y con prueba en la misma rama.
- Falta: los montos y los días (los escribe el dueño); el envío y los textos de los productos van en otros hilos.

## Cierre de venta (2026-12-23, rama `claude/project-thread-iz295l`, módulo nuevo `dcasa_cierre_venta`; en producción desde el 24-dic)

El dueño quiere todas las herramientas de venta en el código, apagadas, para encenderlas cuando quiera. Van cuatro, en
*Tienda de impulso*: carrito al lado, producto extra al pagar, premio por pagar por adelantado (en vez de contra entrega)
y «Envío gratis desde $X» aplicado de verdad (antes solo se anunciaba). Reglas en docs/CIERRE_DE_VENTA.md.

- La regla del envío gratis cuelga del pedido: `sale.order._dcasa_envio_gratis_activo()`. El envío por provincia (PR #15,
  `dcasa_envio_zonas`) hoy le pregunta solo al sitio: el segundo que entre a `main` tiene que unirlos.
- Una revisión independiente de los cobros encontró 8 fallas (2 graves); corregidas y con prueba en la misma rama.
- Falta: el monto y el porcentaje (los escribe el dueño) y el resto de la lista, que espera la auditoría de la
  competencia.

## En producción el 2026-12-23, 9:08 p. m. (PR #14 con el PR #18 dentro, `a48af2136c10`)

`main` quedó en `b6cd77039c3d` (mismo árbol). Imagen `sha256:172a8fef2e9a497087fc326d72556fe93dbbca13aa053605379120417c1393e6`,
Desplegar 51487556332: sana, base al día, 10 minutos vigilada, `midapty.com` responde. Juan: Desplegar Juan 51490852787.
El inventario quedó igual (9,744 unidades). Juan sigue apagado y sin claves de Meta.

## Juan: Instagram y Messenger por otra app de Meta (2026-12-23; en producción desde el 24-dic)

`META_PAGE_APP_SECRET` (opcional; vacía = `META_APP_SECRET`) firma los avisos de la página y de Instagram cuando su app
no es la de WhatsApp. Además, Juan solo atiende mensajes de la página del negocio. Solo toca a Juan; ver
docs/JUAN_CANALES.md. Sin probar en vivo: faltan las claves de Meta.

## WhatsApp: clientes que no muestran su teléfono (2026-12-22; en producción desde el 23-dic)

Meta omite el teléfono de quien usa nombre de usuario y manda un identificador. Juan ignoraba ese mensaje y Odoo lo
habría rechazado. Ahora entra, se guarda y se contesta; el identificador nunca se toma por un celular. Toca a Juan
(`bsuid.ts`, `whatsappCloud.ts`) y a Odoo (`celulares.py`, API de Juan, puntos, Seguimiento, avisos de entrega): se
suben los dos, **Odoo primero**. En la misma rama, Instagram por inicio de sesión de Instagram envía a
`<user_id>/messages` (antes `me/messages`, que Meta puede rechazar). Ver docs/JUAN_CANALES.md §1. Sin probar en vivo (Juan aún no está conectado a WhatsApp).

## El nombre de fábrica se quedaba en textos guardados (2026-12-22; en producción desde el 23-dic)

La instalación guarda textos con «Mi negocio» y el arranque pone el nombre después: la bienvenida de Juan («Somos Mi
negocio.»), la marca del catálogo para Meta y el título de Contacto para Google se quedaban con el viejo. Ahora cada
módulo cambia ese texto exacto al actualizar y al poner el nombre; lo que alguien escribió no se toca. El almacén, sus
rutas y sus secuencias (solo los ve el equipo) siguen con el nombre de fábrica.

## Promociones de impulso: línea solo del sistema (2026-12-23; en producción desde el 23-dic)

La línea de «Lleva N, paga M» la escribe y la cambia solo el servidor, y «Actualizar precios» ya no la toca.

## Factura fiscal con emisor aparte (2026-12-22; en producción desde el 23-dic)

El dueño: el comprobante sale solo con el nombre de la tienda y la factura fiscal la emite otra sociedad. Antes no se
podía: la única ficha (`res.company`) sale en el comprobante, el pie, la página y el XML. Ahora `dcasa_fe_pa` tiene un
«Emisor fiscal» aparte en *Ajustes › Empresas › Factura electrónica (DGI)* (razón social, RUC, DV, dirección, teléfono
y correo), que va solo al XML de la DGI y al bloque de la FE impresa (guardado en el documento). Ver
docs/FACTURA_ELECTRONICA.md. No se cargó ningún dato real: los escribe la persona tras hablar con la contadora.

## En producción el 2026-12-21 (PR #10 + PR #8, `63b4420d5d88`)

- Squash `86b26aa` en `main` (árbol igual al probado); imagen
  `sha256:fe69d45fbf09b714112c5480bfbe8d40fb910698511b2268ba8f938fb674a5e6` (CI 50892591321 a staging, Desplegar
  50909951906 a producción con respaldo previo, Juan 50914022514). Salud: `version 63b4420d5d88`, `base_al_dia: true`,
  `humo: ok`. Caída de Odoo de unos 10 minutos, a las 5:05 PM de Panamá (el dueño pidió no esperar a la noche).
- Qué entró: las dos secciones de abajo (choferes y al día con la referencia) y el rediseño de la vitrina (PR #8,
  `dcasa_vitrina`).
- Falta configurar (personas, no código): cuenta y diario de envíos por pagar (contadora), día de pago y alta de
  choferes (Gerencia).

## Contabilidad de choferes: «Mi cuenta», entregados aparte y día de pago (2026-12-21; en producción)

Auditoría (Claude Doc «Auditoría: contabilidad de choferes (Mida)»): el sistema ya separa el envío de la venta con la
cuenta de «envíos por pagar», pero en Mida esa cuenta está VACÍA (el envío hoy infla las ventas) y no hay chofer de
siempre ni diario: lo escoge la contadora en Envíos › Ajustes de envíos por pagar. Mida aún no tiene choferes de alta.
Decisiones del dueño: el chofer SÍ ve su cuenta; una línea de envío por pedido; pago semanal para todos. Hecho en la
misma rama: `/choferes/mi-cuenta`, `/choferes/entregados` (por semana, de 10 en 10) y «Día de pago de los choferes»
(aviso en la campana a Gerencia y Caja). Ver docs/CHOFERES.md. Falta: que Gerencia escoja el día y la contadora la cuenta.

## Al día con la tienda de referencia (2026-12-21, rama `claude/project-thread-kr8wbh`; en producción)

Se trajeron las entregas #175 a #180 de la tienda de referencia (de `d991108c` a `2416e5be`), adaptadas a Mida:

- **Seguimiento de ventas:** pantalla nueva sin encabezado ni botón rojo (pausar va en Ajustes), filtros segmentados
  que abren en «Míos», ficha del cliente en panel, etiqueta de venta (11 etiquetas, también en Conversaciones), enlace de
  pago, envío o retiro obligatorio antes de mandar el comprobante, casos fuera de la cola, cuentas de una persona.
- **Envíos:** «Listo en bodega», escalera del envío en la venta, Gerencia mueve tarjetas del tablero, vista partida de
  «Entregas pendientes». La sucursal de transporte usa el método `dcasa_transporte` de Mida y el nombre de la empresa del
  ajuste del sitio (nada fijo). El gancho `_pedido_liberado_por_pago` y la exclusión de `dcasa_transportista_id` se
  conservan.
- **Tienda y cuentas:** compra web sin cuenta (lo escrito va a un contacto «Compra web sin cuenta» dentro de la ficha),
  entrar con Google con menos pasos.
- **No se trajo:** el modo oscuro gris (Mida sigue con su noche azul marino y dorado) ni las capturas y bitácoras de la
  tienda de referencia. Nombres, teléfonos, RUC y correos ajenos cambiados; el escáner queda en cero.

## En producción el 2026-12-19 (PR #7, `a2700facaa67`)

- Squash `5913b58` en `main`; imagen `sha256:ba0575ea9ad65623018de68bc9bc7a751260426306c85bcc8475afe9760d6098`
  (CI 50539975436 a staging, Desplegar 50553524682 a producción, Juan 50555519280). Salud: `version a2700facaa67`,
  `base_al_dia: true`, `humo: ok`.
- Qué entró: al día con la referencia (lo apartado no se vende, comprar como invitado, Seguimiento de ventas con sus
  mejoras y la regla de comisiones), menú del panel en acordeón sin «Ver más», auditoría de nombres, cotización con todo
  arriba y productos abajo, «Descartar» de un clic, «Existencias por variante» primero, kits fijos (`dcasa.crear.kit`,
  combo de Odoo con una opción por unidad; precio de Gerencia; nace sin publicar).
- Falta: rediseño de la web (la red de la sesión no abre el sitio), Servientrega (cuenta y claves; API en
  servientregaapi.com), Juan sin `JUAN_URL`/`JUAN_WORKER_TOKEN`, Meta, correo y pagos (lista completa en el documento
  «Mida PTY: lista para salir a producción»).
## Rediseño de la vitrina (2026-12-19, rama `claude/project-thread-7t0brz`, módulo nuevo `dcasa_vitrina`)
- Portada por categorías (hero azul marino con 4 fotos reales, burbujas de categorías, beneficios reales, Novedades y una
  sección por categoría), una sola tarjeta de producto, ficha de venta (puntos clave, descripción completa ordenada,
  «También te puede gustar») y nombres sin la referencia del proveedor en el sitio. Ver docs/VITRINA.md.
- Probado en local con el catálogo real (183 productos) y existencias de prueba; capturas en el hilo. **No desplegado.**
- Hallazgo: en producción las existencias están en 0 y la tienda de impulso apagada: toda la tienda sale «Agotado» y sin
  insignias. Lo arregla cargar el inventario y encender las piezas de impulso (decisión del dueño).

## Catálogo real a la nube (2026-12-16, paquete `catalogo-nube`)
- Flujo manual «Cargar catálogo» (`.github/workflows/cargar-catalogo.yml`): paquete (JSON reducido + fotos) al almacén
  privado del entorno → `POST /__edge/catalogo` (token de respaldos) → `dcasa-cargar-catalogo` dentro del contenedor →
  acción planificada de Odoo que carga por partes y sigue donde quedó. Sin secretos nuevos. Detalle: docs/CATALOGO.md.
- Probado en local de punta a punta con el catálogo real (183 productos, 711 variantes vendibles, 183 fotos principales
  + 836 de galería, 183 publicados, 711 con precio para revendedores, costo vacío): 5 a 8 min, con un corte a la mitad; repetir
  no duplicó nada. **No probado en Cloudflare**: falta desplegar esta versión y lanzar el flujo en staging.
- Arreglo: repetir la carga ya no mete la foto principal otra vez como galería en los productos de una sola foto.
- Costo: el origen no lo trae (su `costo_proveedor` es el precio a revendedores); queda vacío hasta que la dueña decida.

## Cierre del 13-dic (paquetes `sencillez-admin`, `brian-al-dia`, `velocidad`, `espejo-ronda2`, `decisiones`)
- Todo está unido en `integracion/ola2`; instalación limpia de los módulos sin errores y escáner de menciones ajenas en 0.
- `dcasa_sencillez` (nuevo): «Devolver o cambiar», «Anular o corregir» y «¿Qué quiero hacer?» en palabras simples; reglas de
  devolución vacías o marcadas «propuesta» (las decide la dueña). Recibir mercancía de un proveedor sigue en pantallas de Odoo
  (solo pasos en la Guía).
- Brian: 8 herramientas nuevas (7 de lectura y `liquidar_chofer` con confirmación), prompt con el negocio real, sin cifras
  inventadas. Quedan 6 herramientas del molde de camas por decidir si se apagan.
- Velocidad de la tienda en el celular: portada 2.8 s → 1.7 s (laboratorio, con compresión); falta medir en Cloudflare real.
- Pendiente de programación: botones táctiles <44 px, limpieza del atributo «Color», abono con saldo por Yappy/tarjeta,
  referencias visuales del carrusel (`scripts/actualizar_referencias_visuales.sh`), firmas de fábrica de los chats.
- Pendiente de la dueña: `docs/DECISIONES_DONA_LUZ.md` (85 decisiones con propuesta) y la velocidad del carrusel (hoy 1 s).
- Las pruebas de navegador (Chrome) y de PDF fallan en este entorno por razones ajenas al código.

## Espejo «Ronda 2» (2026-12-13, paquete `espejo-ronda2`)
- Pasado de la referencia (71 cambios): choferes (correo «va en camino», lista por zona), Seguimiento de ventas (filtro de la
  ventana y descartar), tema por horario (apagado de fábrica), SEO/GA4, contactos (limpieza, grupos, olas), módulo nuevo
  `dcasa_google` (apagado y sin ID), correos, mantenimiento. Lo que no se pasó (envío desde 2027, cifras del 12-dic, umbral
  de 4 GB, staging que duerme) y las decisiones para la dueña: docs/ESPEJO_13_DIC.md.

## Portada y pie (2026-12-12, paquete `portada-carrusel`)
- Carrusel del hero con fotos reales (1 s por foto, configurable, encendido/apagado, «Elegir por mí»), pie de página nuevo con
  franja de contacto y formas de pago, y portada de impulso con beneficios reales. Ver docs/IMPULSO.md. Referencias visuales
  `hero-portada-carrusel-*.webp` y `cabecera-portada-carrusel-*.webp` de `website_dcasa/tests/referencia/`: **por regenerar**
  con `scripts/actualizar_referencias_visuales.sh` (el test de píxeles se salta sin todos los módulos).
- **2026-12-16, paquete `portada`:** el hero ya no dice «PENDIENTE»: titular «Date ese gusto hoy», subtítulo y «Ver el
  catálogo» (pedido del dueño). Con la lista del carrusel vacía, el hero pone solo las **novedades** (publicados con foto
  más nuevos, hasta 8, primero los que tienen existencias; la etiqueta dice «Novedades» solo si todos son recientes,
  con los días de «nuevo» de impulso; la selección vive en memoria 2 min y no cuesta consultas en cada página); la lista del panel manda si tiene
  productos; apagado o sin nada publicado = solo texto. Referencias `hero-portada-*.webp` y `hero-portada-carrusel-*.webp`
  regeneradas.

## Velocidad de la tienda en el celular (2026-12-13, paquete `velocidad`)
- **Hecho (cada paso medido con Lighthouse móvil, ver el informe del paquete):** la foto de la primera tarjeta de la portada es la LCP
  (ansiosa + `fetchpriority=high`; las 3 siguientes ansiosas, el resto perezosas); los estilos de carrito, pago, cuenta, Socios, cuarto y
  ubicación del checkout van en `website_dcasa.assets_internas` y no los bajan la portada, la tienda, las categorías ni las fichas
  (`website._dcasa_pagina_ligera`; una ruta desconocida los baja: nunca queda sin estilo); `tokens.scss` (variables de la marca) se lista
  primero en los dos paquetes; fotos de tarjetas en WebP de 384 px.
- **Al agregar CSS nuevo de una pantalla interna:** ponerlo en `website_dcasa.assets_internas` (manifiesto del módulo), no en `web.assets_frontend`.
  Si lo usa también el chat de Brian o cualquier página ligera, va en `web.assets_frontend` (ej.: `ubicacion_chat.scss`).
- **No hecho (decisión o medición en Cloudflare):** quitar CSS/JS de Odoo que esta tienda no usa (html_builder `background.scss`, wishlist,
  comparador), pasar a carga por página el JS de ubicación/cuarto/Yappy, FontAwesome recortado, traducciones de `mail` en la tienda.

## Hecho
- Moldes clonados (solo lectura) y SHA base anotados (docs/MIDAPTY.md). Revisión de D'CASA vs Baby Caleb: Baby Caleb ya
  incluye todo lo de D'CASA posterior a `d2ba8caf`, salvo un aumento de versión de despliegue que no aplica.
- Base copiada de Baby Caleb sin historial, sin fotos, catálogo, `fuentes/`, `up media/`, informes ni historia de otros negocios.
- Nombres de Cloudflare propios (`tommalo*`, buckets, imagen), sin dominio, subdominio `subdominio-pendiente`.
- Colores de marca de otros negocios sustituidos por una paleta gris neutra; logo provisional («T»), no inventado como marca.
- Catálogo vacío (`catalogo.json` sin productos) con las categorías Belleza, Hogar, Salud y Otros.
- Documentos: CLAUDE.md, README, docs/README, TOMMALO, MARCA_TOMMALO, CATALOGO, DOMINIO, LEEME_PRIMERO, PRIORIDADES,
  PASO_A_PASO_CLAVES (con bloque MAPAS), PENDIENTES_DEL_CLIENTE, diseño y plan.
- `scripts/revisar_datos_ajenos.sh` (revisión antes de cada push) y `scripts/cargar_catalogo_ejemplo.py` (catálogo de
  EJEMPLO inventado, marcado «de prueba», nunca en producción).
- Versiones estables: las de D'CASA se quitaron (apuntaban a su registro); marcador `pendiente`.

## Qué pasó el 29-nov (hecho en el repositorio)
- **Tres precios por variante** (`dcasa_base`): costo (queda vacío al cargar), precio para revendedores (campo `dcasa_precio_revendedor`) y precio
  de venta. Costo y revendedores solo los ven quienes ya ven costos (Gerencia, administradores, contabilidad, compras, inventario: el
  «costo cerrado» de `costos_cerrados.py`; se descartó poner `groups=` en el campo de Odoo porque rompía entregas y facturas). Lista
  «Precios y costos» (Inventario) con ganancia y margen, editable en bloque. **Ojo:** no es «solo Gerencia» sino ese grupo más amplio;
  confirmarlo con la persona.
- **Cargador del catálogo de origen** (`addons/dcasa_catalogo/origen.py`, `scripts/cargar_catalogo_origen.py`): probado **solo con datos
  inventados**. **No entiende el archivo real** (ver «Falla conocida»).
- **Pago contra entrega**, **transportistas** (repartidor propio, externo o empresa de mensajería), **control del efectivo** con libro
  que no se edita ni se borra y **enlace del repartidor con secreto** (`website_dcasa`, `dcasa_ubicacion`, `dcasa_barras`). Sin
  conectores de API (Servientrega, DHL): solo el punto de extensión documentado (`docs/ENVIOS.md`).
- **Revisión adversarial independiente** del pago contra entrega y del efectivo: sin hallazgos críticos ni altos; 4 medios y varios bajos,
  que se están arreglando (ver «En curso»).
- **Documentos nuevos:** `PLAN_TRES_ETAPAS`, `ENVIOS_PARA_EL_FINAL`, `LISTO_PARA_PRODUCCION`, `TRASPASO`, diseño del pago contra entrega,
  «Usar Tommalo como molde» en `REPLICAR`. Se quitó `.github/dependabot.yml`.
- **Seguridad del propio repositorio:** `scripts/revisar_datos_ajenos.sh` ahora falla si falta `rg`, ya no guarda completos el teléfono, el
  RUC ni la dirección que busca, y rechaza imágenes con la huella de una imagen de otro negocio.

## Probado (resultados reales)
- **Corrida completa de Odoo del 27-nov** (37 módulos juntos): 7708 pruebas, 0 fallos tras corregir. **Es anterior a todo lo del 29-nov:
  hay que repetirla** (ver «Siguiente paso»).
- **Hoy, por módulos:** tres precios `TestTresPrecios` 10/10; `dcasa_catalogo` 275/275 (antes de agregar el precio para revendedores al
  cargador); `dcasa_invoice`, `dcasa_conversaciones`, `dcasa_meta_catalogo` y las pruebas de privacidad de costos pasaron en una corrida
  de 2669 pruebas cuyos únicos fallos eran los tres de tres precios (ya corregidos y repetidos) y los de la Guía por no tener instalados
  `dcasa_nomina`/`dcasa_contabilidad`/`website_dcasa`. El agente del pago contra entrega corrió 2182 pruebas de sus módulos (2 fallos y 4
  errores, corregidos o explicados) y luego 53 de las clases afectadas con 0 fallos.
- **Workers (29-nov):** `edge` 326/326, `juan` 2246 (41 saltadas), `puente-wa` 744/744; `typecheck` sin errores en los tres.
- `ruff check addons scripts` pasa. `scripts/revisar_datos_ajenos.sh` sin hallazgos duros (se corre antes de cada subida).
- En un **clon limpio** (28-nov): el submódulo `vendor/odoo` se baja con `git submodule update --init --depth 1`, `ruff`, `scripts/tests`,
  el dry-run de despliegue de producción y staging y `edge` 326/326.

## No probado / pendiente de probar
- **La corrida completa de Odoo con todo lo del 29-nov** (se detuvo para arreglar hallazgos y no se ha repetido).
- Falla conocida de la corrida parcial de `dcasa_comision_web` (`test_revision4_carrito`, 148 consultas contra 50): salía antes de
  los cambios y no salió en la corrida completa del 27-nov; si reaparece, investigar.
- **Del pago contra entrega no probado:** el navegador real, el despacho de Bodega con un pedido contra entrega, la carrera real de dos
  personas pulsando a la vez, y la comisión web después del cobro (depende de reglas no cargadas en la prueba).
- Flujos de GitHub (CI), imagen Docker (no hay servicio de Docker aquí), shellcheck y actionlint, el despliegue y todo lo de Cloudflare.
- Las capturas de referencia visual se regeneraron localmente; no se compararon contra el CI.

## En curso
- Arreglos de los hallazgos medios de la revisión adversarial (último commit «En curso (sin probar completo)»): contra entrega que no vence
  ni tiene tope, marcas que no se limpian al cancelar la transacción, «No se entregó» que ignora el efectivo ya anotado, y el libro del
  efectivo sin tope ni protección de carreras; más el enlace del repartidor y las cifras de efectivo legibles por cualquier interno.
- **Transferencia y Yappy manual salen ENCENDIDAS de fábrica** (se pidió que salgan apagadas hasta que existan las cuentas). Cambiarlo
  exige tocar el arranque de la imagen (`docker/negocio.env`, `entrypoint.sh`) y la prueba de identidad del CI; por ahora hay que
  apagarlas en Odoo (`PASO_A_PASO_CLAVES.md`).

## Falla conocida del cargador con el archivo real
El orquestador probó `convertir_origen` con el `CATALOGO_COMPLETO.json` real: salen 167 de 183 productos y fallan tres supuestos:
(a) `imagenes` es una lista de objetos con la ruta en `archivo` (hoy 0 de 1061 fotos se leen); (b) `variantes[].atributos` es una lista
`[{"nombre","valor"}]` (hoy el valor sale como el número de la variante) y hay productos con dos atributos y una combinación faltante, que
no debe quedar vendible; (c) 16 productos sin código se descartan (deben recibir una referencia propia estable `DRP-<producto_id>`).
**No está arreglado todavía** (primero espero a que termine el agente que edita el mismo archivo) y se arreglará probando con datos
inventados con esa forma.

## Lo que me detuvo
- **Permiso (29-nov):** al intentar integrar a mi rama la rama `catalogo/tommalo-datos` (el catálogo real, 1021 archivos, unos 200 MB, con
  precios para revendedores y un correo del proveedor), el sistema de permisos de la sesión **bloqueó la fusión por «fuga de información
  sensible»**. Mi encargo original era no subir el catálogo, y el permiso llegó solo por mensajes del orquestador, sin un «sí» directo de
  la persona en esta conversación. No lo esquivé. **No está integrado.**
- **Rama `main`:** no la he creado; mi instrucción es subir solo a `claude/hopeful-cerf-y23p5l` salvo permiso explícito de la persona. Los
  pasos exactos están en `docs/TRASPASO.md` (y el commit de cabecera llevaría `[skip ci]`).
- **No abro el PR (borrador):** `ci.yml` se dispara con cada PR y correría pruebas completas e imagen Docker; el encargo dice «sin lanzar
  flujos».
- **Historial:** los commits viejos conservan, completos, un teléfono, un RUC y una dirección de otros negocios (de la primera versión del
  script de revisión). Quitarlos exige reescribir el historial, que está prohibido; lo decide la persona.

## Siguiente paso

- **Barra de navegación del panel (pedido del dueño, 2026-12-16, para una próxima entrega; importante):** hoy son
  «carpetas que se abren y se abren» y se termina bajando demasiado. Quiere algo sofisticado e intuitivo (acordeones o
  similar), con menos clics y menos recorrido. Avisó que dará más detalles: pedirle una captura antes de diseñar.
1. La persona (o quien tenga su autoridad) da el «sí» directo para: integrar el catálogo real, crear `main`, y, si quiere, abrir el PR.
2. Terminar los arreglos «en curso», arreglar el cargador con las tres fallas, dejar la transferencia y el Yappy manual apagados de fábrica.
3. Repetir la corrida completa de Odoo y los Workers; actualizar este archivo con los números.
4. Revisión de seguridad de lo agregado y de los valores de marca centralizados.
5. Decisiones del cliente: [PENDIENTES_DEL_CLIENTE.md](../PENDIENTES_DEL_CLIENTE.md); orden hasta producción: [LISTO_PARA_PRODUCCION.md](../LISTO_PARA_PRODUCCION.md).

## Paquete flujo-simple (cotización → pedido → factura → cobro)
- Módulo nuevo `dcasa_venta_guiada`: pantalla «Nueva venta» (cliente, productos, entrega, cobro; total por partes antes de guardar; avisos de qué falta)
  y el botón «Cobrar» (asistente de un paso, desde el pedido y desde la factura; avisa por qué no deja avanzar; candado contra doble cobro).
- En el pedido, «Confirmar» (cotización) o «Cobrar» (Caja) es el primer botón, el que se ve en el celular. «Registrar cobro» del Inicio lleva a la lista de pedidos por cobrar.
- Pendiente de decidir: el estado «Por pagar» para una cotización en borrador (lo fija `dcasa_pedidos/motor/estado.py` y sus pruebas); descuentos y precios a mano solo en la cotización de Odoo.
- Pruebas: 36 del módulo (más 3 de carreras reales con `DCASA_PRUEBA_CONCURRENCIA=1`). Capturas en `/home/user/wt/flujo-simple-capturas/`.

## Paquete «inventario-facil» (rama `paquete/inventario-facil`, sobre `integracion/ola2`)
Hecho (con pruebas): asistente «Hacer inventario» (`dcasa_existencias`, modelo `dcasa.conteo`: por categoría o lista completa,
columna «Cantidad contada», hoja para descargar/importar, vista previa de diferencias y aplicar solo Gerencia, queda en la bitácora
con origen «Hacer inventario»); Escáner › Contar busca por nombre con todas las coincidencias paginadas y mensaje correcto;
**costo al recibir** según la política de Ajustes (`politica_costo`: `estandar` por defecto, solo llena si el costo era 0; `promedio`);
**vender sin existencias** (`vender_sin_stock`: `avisar` por defecto o `bloquear`; las ventas de la tienda web nunca se bloquean aquí);
Inicio del día 1: un solo aviso «Aún sin inventario: empieza aquí» con botón (sin avisos duplicados); «Agotado» en la tarjeta de la
tienda; el código `DRP-…` ya no sale en las líneas de pedido; limpieza de textos del proveedor (`dcasa_catalogo/depuracion.py`):
quita lo de DROPI / «al mayor» / correos / políticas de cambio, resuelve las fotos de ruta relativa (o las quita si no existen),
guarda cada cambio en «Textos del proveedor quitados» (con «Deshacer») y marca «Falta escribir la descripción» si algo queda vacío.
Orden con el respaldo real: actualizar los módulos (corre la migración MP- de `dcasa_base`) y luego
`scripts/depurar_textos_catalogo.py` (variable `CATALOGO_FOTOS`).
Sin resolver (decide la dueña): costo estándar o promedio; avisar o bloquear; qué política de cambios/garantía publicar; 9 productos
con enlaces externos (Drive/Canva/YouTube) en el texto; la vista del conteo en celular (390 px) es utilizable pero apretada.

## Paquete «dominio» (rama `paquete/dominio`, sobre `integracion/ola2`)
Preparado, **sin desplegar**: el paso de producción a `midapty.com` (y `www` → dominio) se enciende con la variable `DOMINIO_PROPIO`
del environment `production` de GitHub; `edge/wrangler.jsonc` sigue con `"routes": []`, así que este código se puede subir antes de
que el dominio esté activo en Cloudflare. El despliegue comprueba la zona y el permiso del token antes de tocar nada
(`.github/scripts/comprobar_dominio.sh`), agrega los dos «Custom Domains» (`preparar_config.mjs`), usa el dominio como canónico y deja
`workers.dev` encendido (salud, respaldo y catálogo siguen por `URL_SITIO`). Juan, el chat de la tienda y el puente aceptan ya
`midapty.com` además de `workers.dev`. Pasos manuales, permisos del token, paneles externos y vuelta atrás: `docs/DOMINIO.md`.
Falta (dueño): zona «Active», permiso *Zone › Workers Routes › Edit* en el token, crear la variable; luego los paneles de Yappy, Meta y
Google. Sin comprobar en real: si un despliegue con la misma imagen reinicia el contenedor (el despliegue avisa si Odoo sigue con la
dirección anterior).

## Precios con flete, ITBMS apagado y «Envío gratis» (2026-12-22, rama `claude/project-thread-8em59j`; en producción desde el 23-dic)

- **Precios (ya en producción, por el MCP):** 147 productos con el precio con flete del Excel del dueño, tal cual, sin
  dividirlo entre 1.07. Aparte: 6 con precio dudoso (variantes de costo distinto), 2 sin precio en el Excel y 6 que no
  existen en Mida. 
- **ITBMS (reemplazado el 26-dic, ver arriba):** estaba en `DCASA_COBRA_ITBMS=0`. `volver_a_cobrar_itbms` lo deshace:
  poner `1` y desplegar. **Hasta que esto se suba, el carrito sigue sumando el 7 %.**
  La factura electrónica (`dcasa_fe_pa`) pide un ITBMS en cada línea: si se enciende con el ITBMS apagado, los productos
  necesitan antes el «ITBMS 0 % exento».
- **Costos:** herramienta `poner_costos` de Brian (Gerencia). Falta cargar los del Excel después de subirla.
- **Permitir en el registro:** lo sensible que pide una persona por el MCP ya se permite o rechaza en *Brian › Registro de
  acciones* (quien lo pidió o un administrador). Antes solo se podía por Telegram, y en producción no hay chat vinculado.
- **Stock:** el dueño mandó cargar las unidades del Excel tal cual (2026-12-22). `cargar_existencias` lo hace con una
  confirmación por lista. Orden después de subir: ITBMS apagado, costos y, al final, el stock.
- **«Envío gratis en todo Panamá»:** `website.dcasa_envio_gratis`, apagado de fábrica (docs/ENVIOS.md). Falta el «sí» del
  dueño para encenderlo; antes, decidir qué responde Juan cuando preguntan por el costo del envío.

## Envío por provincia y Servientrega (2026-12-23, rama `claude/project-thread-aa7oma`; en producción y apagado desde el 24-dic)

- **Módulo nuevo `dcasa_envio_zonas`, apagado y sin tarifas** (docs/ENVIO_POR_PROVINCIA.md): tarifas por provincia y
  lugar del reparto propio y de una empresa de mensajería (a domicilio y con retiro en agencia), descuento del envío que ya trae el precio y la opción más
  económica marcada en el paso de entrega.
- **Comprobado:** los 159 productos con precio del Excel traen el envío por dentro.
- **Las tarifas de Servientrega ya llegaron** (705 lugares, dos orígenes). Las listas para cargar están en la biblioteca
  del proyecto (`envios/`), no aquí: el repositorio es público. Cargadas con éxito en la base de prueba. Origen de fábrica: Colón (dicho por el dueño); se cambia en Ajustes.
- **Puente sin servicio web:** «Quién lo lleva» (un solo responsable), aprobación de Gerencia, archivo CSV de guías, revisión
  de guías contra pedidos, agencias, cargo por gestión ($0) y recaudo (apagado). Ventas y envíos por separado, por pedido.
- **Envío incluido o aparte:** saca y devuelve la parte de envío de los precios sin contarla dos veces; el cliente escoge quién lo
  lleva, con precio y días; la tienda pone una diferencia pequeña si queda margen. Los textos ya no dicen que se cotiza por WhatsApp
  cuando rige el envío por provincia, y el código postal perdió el asterisco.
- **Propuesta aprobada por el dueño (2026-12-23), hecha como ajustes y apagada** (docs/ENVIO_POR_PROVINCIA.md › «Quién lleva qué»):
  el cliente nunca paga diferencia; el motorizado marcado donde llegan los dos; el viaje a la ciudad (8 paquetes o 1 día) con aviso y
  «Pasar a la mensajería»; abono por el total de la compra; el resto al recibir con el motorizado y antes de salir con la mensajería;
  cuenta de lo que se le debe a cada motorizado por paquete. `dcasa_envio_zonas` depende ahora de `dcasa_choferes` y `dcasa_abono_precio`.
- **Falta (dueño):** qué pasa con el abono si el cliente no recibe y las condiciones del abono escritas; un ejemplo del «Informe General» y probar el CSV con una guía real; confirmar con
  Servientrega las agencias y los lugares que solo dan precio desde Colón, el usuario y la clave del servicio web de Servientrega, y su «sí» para encenderlo.
- **Falta (código):** la conexión con Servientrega (sin clave no se puede probar) y que Juan lea estas tarifas.
