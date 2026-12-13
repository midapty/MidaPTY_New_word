# Espejo del 13 de diciembre de 2026 («Ronda 2»)

> Rama: `paquete/espejo-ronda2` (sale de `integracion/ola2`). Fuente: la rama de la tienda de referencia
> `claude/merge-rama-to-main-ty3koz`, que pasó de `32076c0b` (12-dic 08:00 UTC, nuestro espejo anterior) a `61e1b716`
> (su `main` quedó en `095ed255`, «Ronda 2»): 71 cambios y 269 archivos.

Misma regla de siempre: **espejo al día de la tienda de referencia, cero nombres de ella a la vista, y lo nuestro gana
cuando choca**. Este documento dice en palabras sencillas qué trajo la referencia, qué se pasó, qué no y por qué, y qué
queda para decidir.

## 1. Qué trae de nuevo la referencia

| Tema | Qué es |
|---|---|
| Choferes | Correo «tu pedido va en camino» al cliente (corto, sin nombre ni teléfono del chofer), lista de entregas por zona y «mandar al chofer». |
| Seguimiento de ventas (antes «Zona de Ataque») | Filtro de la ventana de 24 horas de WhatsApp y «descartar»: anula las cotizaciones abiertas de ese caso. |
| Envío fuera de la comisión desde 2027 | Una regla con fecha: el envío deja de contar para la comisión y la meta a partir del 1 de enero de 2027. |
| Tema por horario | El panel puede ser claro de día y oscuro de noche (hora de Panamá); cada persona puede fijar claro, oscuro o automático. |
| SEO y Google | Título y descripción por categoría, `noindex` del carrito y el pago, existencias para Google (apagado), Search Console, etiqueta GA4 por Gerencia. |
| Contactos | Limpieza de fichas repetidas («Revisar y unir», con historial) y grupos de contactos con «olas» de invitación al programa de Socios. |
| Mi cuenta con Google (`dcasa_google`) | Módulo nuevo: entrar a Mi cuenta con Google. Viene apagado y sin ID de cliente. |
| Correos | Logo del correo que puede viajar dentro del mensaje (apagado), la clase «camino» en la política de correos. |
| Mantenimiento | Aviso de «la base pesa mucho» redactado en palabras claras, con el espacio libre que queda. |
| Conversaciones, Brian, rendimiento | Herramienta de choferes para Brian, hora de Panamá en los grupos de contactos, menos consultas en algunas listas. |
| «Cifras de fábrica nuevas» (12-dic) | Otra vez cifras: cotización vence a 15 días, notas de Juan de 3000 letras, Brian 60 acciones por minuto, compra web sin pago se cancela a las 72 h. |
| Staging y Edge | El staging se duerme a los 30 minutos, umbral de la base en 4 GB, `/mi-cuenta/google` nunca va a caché. |

## 2. Qué se pasó (ya está en MidaPTY)

- **Choferes:** correo «Tu pedido va en camino» (con el azul marino y el dorado de MidaPTY, no el azul de la referencia),
  lista por zona, «mandar al chofer» y la herramienta de Brian.
- **Seguimiento de ventas:** filtro de la ventana de 24 h y «descartar» (con el nombre visible «Seguimiento de ventas»;
  el prefijo técnico `dcasa_` no cambia).
- **Tema por horario:** modelo y ajustes (`dcasa.tema.ajuste`), preferencia por persona, menú de usuario con los tres
  temas, hojas oscuras. **Viene apagado** (ver decisiones).
- **SEO:** categorías con su descripción, `noindex` del carrito/pago, Search Console, eventos de analítica, existencias
  en Google (apagado). Los textos salen del **nombre del negocio de la configuración**, sin dirección ni teléfono
  inventados.
- **Contactos:** «Revisar y unir», historial de limpieza, grupos de contactos y olas de invitación (nada envía mensajes).
- **`dcasa_google`:** módulo completo, re-nombrado a «Entrar a Mi cuenta con Google». Va en `ODOO_MODULES` del arranque
  y en el `Makefile`. Instala `auth_oauth` (su puerta queda cerrada). Sin ID ni secreto de Google: el botón no aparece.
- **Correos:** logo dentro del mensaje (apagado); se conservó nuestro diseño de correo (Poppins, azul marino).
- **Mantenimiento:** el texto nuevo del aviso (`_texto_alerta_base`) con el espacio de disco.
- **Edge:** `/mi-cuenta/google` en las rutas que nunca se guardan; reglas de bots; pruebas nuevas (logo del correo y SEO).
- **Guía de ayuda:** 10 tareas nuevas (grupos de contactos, olas, Search Console, existencias en Google, filtro de la
  ventana, descartar, aviso «en camino», horas del tema, vincular Google, encender Mi cuenta con Google); 313 tareas en total.
- **Documentos:** `SEO.md` (neutral), `TEMA_POR_HORARIO.md`, `CONTACTOS_LIMPIEZA.md`, `MI_CUENTA_GOOGLE.md`.

## 3. Lo que ya teníamos (no se tocó)

- **El envío no cuenta como venta:** `dcasa_invoice` (`ventas_sin_envio`) ya lo excluye en facturas, comisión, meta y
  cifras, y con un interruptor general (encendido de fábrica).
- Plazo de entrega y días de despacho en una sola fuente, prefijos MP-/MID, panel dorado #C9A227, correos con Poppins.

## 4. Donde chocan la referencia y lo nuestro (gana MidaPTY)

| Tema | Referencia | MidaPTY (se queda) |
|---|---|---|
| Envío y comisión | El envío sale de la comisión **desde el 1 de enero de 2027** (regla con fecha, `dcasa.envio.regla`). | Ya sale **hoy**, en todas las cifras (`ventas_sin_envio`). La regla con fecha **no se pasó** (habría dos fuentes de verdad). |
| Cifras de fábrica del 12-dic | Cotización 15 días; Juan 15 días y 3000 letras; Brian 60/min; web sin pago cancela a las 72 h. | Las nuestras: cotización = días de la empresa, Juan 3 días y 2000 letras, Brian 30/min, web sin pago apagado. **Ninguna se pasó**, ni sus migraciones. |
| Staging | Se duerme a los 30 min; Black Weekend y bucket R2 en staging. | Lo nuestro (`wrangler.jsonc` sin cambios). |
| Aviso de base | Avisa a los 4 GB. | Avisa a los **0.7 GB** (nuestro umbral). Solo se pasó el texto nuevo. |
| Tema por horario | Una migración lo **enciende** en la tienda que ya existe. | Esa migración no se adoptó: **nace apagado** y lo enciende Gerencia. |
| Logo de correos y azules | Azul `#1340B1`, amarillo `#FED00F`. | Azul marino `#0F1E3D` y dorado `#C9A227`/`#F3E3A6`. |
| «Zona de Ataque» | Nombre visible. | «Seguimiento de ventas». |

## 5. Qué NO se pasó y por qué

- La regla de envío con fecha 2027 y todo lo que cuelga de ella (nómina, socios, comisión web, Zona, documento
  `ENVIO_Y_COMISION.md`): ya lo cubre `ventas_sin_envio`, y mantener las dos daría cifras distintas.
- El paquete «Cifras de fábrica nuevas del 12 dic» (commit `6d150f23`): son decisiones de negocio de la otra tienda,
  no nuestras (ver tabla de arriba). Tampoco `test_pago_web.py` de esa parte ni `docs/WEB_PAGO_PENDIENTE.md`.
- `RELEVO_RONDA_2.md`: es el relevo interno de la otra tienda.
- Todo texto con su nombre, su dirección, su teléfono, La Chorrera, o el «camas y colchones»: se sustituyó por el
  nombre del negocio de la configuración o por texto neutro.

## 6. Decisiones para la dueña

1. **Envío desde 2027:** nosotros ya lo sacamos hoy. ¿Está bien así, o quiere una fecha de arranque?
2. **Tema por horario:** viene apagado. Para encenderlo: Ventas › Configuración › Tema del panel. ¿Lo enciende de fábrica?
3. **Cifras (15 días / 3000 letras / 60 por minuto / 72 horas):** no se adoptaron. Si quiere alguna, es cambiar un número.
4. **Entrar con Google:** necesita que la dueña cree el ID de cliente y el secreto en Google (paso a paso en
   `docs/MI_CUENTA_GOOGLE.md`). Nunca se pidió ni se inventó ninguno. Viene apagado.
5. **Search Console y GA4:** el código de verificación y la etiqueta los pone Gerencia; hoy están vacíos.
6. **Existencias en Google y logo dentro del correo:** apagados.
7. **Aviso de base:** se queda en 0.7 GB; en la referencia es 4 GB. Cámbielo si el servidor es más grande.
8. **Nombre del programa en la consola de Google:** debe ser el nombre del negocio.

## 7. Qué se probó

Instalación limpia de todos los módulos (incluido `dcasa_google`) sin errores. Detalle en el informe de la entrega.
Pruebas fallidas que **ya fallaban antes** (no son de este espejo): PDF del abono (no pinta fuentes en esta máquina),
`test_interfaz_con_la_marca_de_midapty` (espera un dorado viejo), lista blanca de RPC con entradas de `dcasa_barras`,
`dcasa_impulso` y `dcasa_base`, `test_el_codigo_propio_no_se_cuela_por_sudo` (`dcasa_venta_guiada`), y las de navegador
inestables (`cinta_se_va_sola`, `ordenar_por_stock…`).
Se corrigieron **pruebas** (no código) que suponían marca de la otra tienda: encabezado `X-Tienda-Correo`, logo sin
atributo `height`, botón dorado del correo «va en camino», `og:title` igual al título de la pestaña, barra superior
siempre marino, proveedor de pago que no sea contra entrega.
