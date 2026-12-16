# Pasar la tienda a su dominio propio: `midapty.com`

Hoy producción responde en `https://midapty.midapty.workers.dev`. Este documento es la lista, en orden, para que
responda en **`https://midapty.com`** (y que `https://www.midapty.com` lleve solo al dominio). Staging **no cambia**:
sigue en `https://midapty-staging.midapty.workers.dev`.

> Quién hace cada paso: **D** = el dueño (sus cuentas: GoDaddy, Cloudflare, GitHub, Yappy, Tilopay, Meta, Google).
> **O** = el operador (repositorio y despliegues). Ninguna clave se escribe en un chat ni en este repositorio.

## 1. Cómo funciona (lo que hay que saber)

- **El dominio se enciende con una variable, no con código.** En GitHub › Settings › Environments › **production** ›
  Variables existe (o se crea) `DOMINIO_PROPIO`. Vacía: todo sigue como hoy. Con `midapty.com`: el siguiente
  despliegue de producción conecta `midapty.com` y `www.midapty.com` al Worker `midapty`.
- Se conectan como **«Custom Domains» del Worker** (`routes` con `custom_domain: true`): Cloudflare crea solo los
  registros DNS y los certificados. Se eligió esto y no una «ruta» porque el Worker es el origen de todo el sitio (no
  hay otro servidor detrás) y así no hay que crear ni mantener registros DNS a mano.
- **`workers.dev` sigue respondiendo igual** (no redirige). Ahí siguen funcionando el paso de salud del despliegue, el
  respaldo previo, la carga del catálogo y cualquier webhook ya registrado.
- **Odoo arma sus enlaces con el dominio**: el despliegue pone `CANONICAL_HOST = midapty.com` y el contenedor, al
  arrancar, fija `web.base.url = https://midapty.com`. De ahí salen los enlaces y el logo de los correos, el dominio y
  el QR de facturas y cotizaciones, el aviso de pago de Yappy, el retorno de Tilopay, el catálogo de Meta, el webhook
  de Telegram de Brian y el `canonical` de cada página. Cambiarlo a mano en Odoo no sirve: cada arranque lo repone.
- El sitemap y `robots.txt` salen con el anfitrión por el que se piden: en el dominio salen con el dominio, solos.

### Qué pasa si se despliega antes de tiempo

| Situación | Qué pasa |
|---|---|
| Se despliega este código con `DOMINIO_PROPIO` **vacía** | Nada cambia. `edge/wrangler.jsonc` lleva `"routes": []`: el despliegue es igual al de hoy. **Por eso el código se puede subir ya.** |
| `DOMINIO_PROPIO = midapty.com` y la zona **no está en la cuenta**, está **«Pending»**, o al token **le falta el permiso** | El paso «El dominio propio ya se puede conectar» falla **antes** del respaldo y de `wrangler deploy`, con el motivo. **No se toca nada**: producción sigue como estaba. Se arregla lo que diga y se vuelve a desplegar. |
| (Lo que pasaría sin esa comprobación) | `wrangler deploy` sube el Worker y el contenedor nuevos y **al final** intenta conectar el dominio; ahí falla y el paso sale en rojo. El sitio **no se cae** (sigue en `workers.dev`), pero Odoo ya estaría armando enlaces con un dominio que no abre: correos, QR, y sobre todo el aviso de pago de Yappy. Por eso se comprueba antes. |
| `DOMINIO_PROPIO` puesta en el environment **staging** por error | Se ignora con un aviso. Staging nunca se lleva el dominio de producción. |
| El dominio ya tiene un registro DNS `A`, `AAAA` o `CNAME` en `midapty.com` o en `www` | El despliegue **lo reemplaza** por el del Worker (avisa antes en el registro del paso). Con un dominio nuevo no hay ninguno. No toca `MX` ni `TXT`. |
| Se vuelve a una versión **anterior** a este cambio (Volver a estable) | Esa versión no conoce la variable: despliega sin `routes`. Los dominios ya conectados **quedan conectados** (wrangler no los quita) y el canónico sigue siendo el dominio. |

## 2. Antes del día (no cambia nada visible)

| # | Quién | Qué | Cómo se comprueba |
|---|---|---|---|
| 1 | D | **Cloudflare › Add a domain** `midapty.com` (plan Free) y, en GoDaddy, cambiar los *nameservers* por los dos que da Cloudflare. El dominio es nuevo: no hay registros que copiar. **No** crear a mano registros `A`/`CNAME` para `@` ni `www`, y no tocar «Connect Worker» | En Cloudflare el dominio dice **Active** (puede tardar de minutos a unas horas) |
| 2 | D | **Permiso del token de despliegue.** Cloudflare › *Manage Account › Account API Tokens* (o *My Profile › API Tokens* si se creó ahí) › el token que está en GitHub como `CLOUDFLARE_API_TOKEN` › **Edit** › agregar **Zone › Workers Routes › Edit**, con *Zone Resources*: *Include › Specific zone ›* `midapty.com`. Guardar. El valor del token **no cambia**: no hay que tocar GitHub | El paso «El dominio propio ya se puede conectar» dice «Zona «midapty.com» activa y visible para el token» |
| 3 | O | Unir este cambio y **desplegarlo con `DOMINIO_PROPIO` vacía**, en este orden: Odoo a producción (CI/CD), **Desplegar Juan** a producción y **Desplegar puente** a producción. Así Juan y el puente ya aceptan enlaces de `midapty.com` antes de que Odoo empiece a armarlos (si no, el puente de WhatsApp rechaza las fotos y PDF que vengan del dominio nuevo) | Odoo › Conversaciones › Conexiones: «dominios del puente» incluye `midapty.com`. El sitio sigue en `workers.dev` |

Sobre el permiso del paso 2 (documentación de Cloudflare, «Workers › Authorization»): para agregar, cambiar o quitar un
Custom Domain con `wrangler deploy`, el token necesita, además de lo que ya tiene para desplegar el Worker,
**Zone › Workers Routes › Edit** (en la API: *Workers Routes Write*) sobre **cada zona afectada**. **No** hacen falta
*Zone › DNS › Edit* ni *SSL and Certificates*: el DNS y el certificado los crea Cloudflare por su cuenta. Ese mismo
permiso basta para la comprobación previa (ver la zona y su estado). *Zone › DNS › Read* es opcional: solo sirve para que
el despliegue avise si ya había un registro en `@` o `www`.

## 3. El día (un despliegue; unos 15 minutos)

| # | Quién | Qué | Cómo se comprueba | Cómo se vuelve atrás |
|---|---|---|---|---|
| 4 | D | GitHub › Settings › Environments › **production** › Variables › **New variable**: `DOMINIO_PROPIO` = `midapty.com` (minúsculas, sin `https://`, sin `www.`, sin barra). **`URL_SITIO` se deja como está** (`https://midapty.midapty.workers.dev`) y `CANONICAL_HOST` de GitHub, vacía o sin crear | La variable aparece en la lista | Borrar el valor |
| 5 | O | Desplegar producción (lo normal: Actions › **CI/CD** › *Run workflow* desde `main`, `desplegar_en = production`). Mejor con una versión nueva, para que el contenedor arranque de nuevo y Odoo tome el dominio | En el registro: «Dominio propio: midapty.com y www.midapty.com», «▶ CANONICAL_HOST vacío: se usa el dominio propio (midapty.com)», el paso de salud en verde y «https://midapty.com responde y www redirige al dominio» | §6 |
| 6 | O | Actions › **Desplegar Juan** › production. Toma `URL_SITIO = https://midapty.com` de la misma variable (solo si el dominio ya responde; si no, avisa y se queda en `workers.dev`) | En el registro: «▶ URL_SITIO de Juan: https://midapty.com». Un enlace a un producto que mande Juan abre | Vaciar la variable y volver a lanzarlo |
| 7 | D | Odoo › Brian › Telegram › **Registrar webhook** (Telegram pasa a llamar a `https://midapty.com/brian/telegram/…`). No es urgente: el anterior, en `workers.dev`, sigue funcionando | Un mensaje a Brian por Telegram contesta | Volver a registrar después de volver atrás |

Por qué `URL_SITIO` no se cambia ese día: el respaldo previo y el paso de salud llaman a `URL_SITIO`. Si ya dijera
`https://midapty.com`, el respaldo previo llamaría a un dominio que todavía no existe (lo crea ese mismo despliegue) y
el despliegue se frenaría. Con `workers.dev`, que responde siempre, no hay ese problema.

## 4. Paneles externos que dependen de la dirección

Las rutas son las de este código. Todo lo que dice `midapty.com` va **sin** `www`.

| Dónde | Qué poner | Notas |
|---|---|---|
| **Yappy** (Yappy Comercial › Métodos de cobro › Botón de pago) | Dominio del botón: `midapty.com`, letra por letra. Si el botón ya existía con la dirección `workers.dev`, se edita o se crea otro | En el panel de Cloudflare del Worker `midapty` › Settings › Variables: `YAPPY_DOMINIO` = `midapty.com` (texto, igual que en Yappy). El aviso de pago llega a `https://midapty.com/payment/yappy/ipn` (Odoo lo manda en cada cobro; no se configura en Yappy). Luego Odoo › Facturación › Proveedores de pago › Yappy directo › **Probar conexión**. Detalle: [YAPPY.md](YAPPY.md) |
| **Tilopay** (panel de Tilopay) | Nada obligatorio: la dirección de retorno viaja en cada cobro y sale sola como `https://midapty.com/payment/tilopay/return` | Si Tilopay tiene registrada una URL de aviso (webhook) o una lista de dominios permitidos para la cuenta, cambiarla a `https://midapty.com/payment/tilopay/webhook` y agregar `midapty.com`. Detalle: [TILOPAY.md](TILOPAY.md) |
| **Meta** (Business Settings › Brand safety › Domains) | Verificar `midapty.com` (registro `TXT` en Cloudflare › DNS) | Catálogo (Commerce Manager › Orígenes de datos): la dirección del feed es la que muestra Odoo, ahora `https://midapty.com/dcasa/meta/catalogo.csv?feed=…&token=…`: volver a copiarla y reemplazar la anterior. El píxel no cambia de id. Detalle: [META_CATALOGO.md](META_CATALOGO.md), [META_EVENTOS.md](META_EVENTOS.md) |
| **WhatsApp, Instagram y Messenger** (Meta for Developers › la app › Webhooks) | **Nada.** Sus webhooks apuntan al Worker de Juan (`…workers.dev`), que no se mueve | El puente de WhatsApp (QR) tampoco cambia de dirección; ya acepta medios de `midapty.com` (paso 3) |
| **Telegram de Juan** | **Nada** (mismo motivo) | — |
| **Google** (Google Cloud › APIs y servicios › Credenciales › el cliente OAuth de «Entrar con Google») | Agregar el origen `https://midapty.com` y la URI de redirección `https://midapty.com/mi-cuenta/google/vuelta` (sin quitar las de `workers.dev`) | Solo si «Entrar con Google» está en uso |
| **Cloudflare Turnstile** (si está en uso) | El widget › Hostnames: agregar `midapty.com` y `www.midapty.com` | [SEGURIDAD_ACCESO.md](SEGURIDAD_ACCESO.md) |
| **Cloudflare Access** (si se enciende la puerta del equipo) | En la aplicación de producción, agregar el destino `midapty.com` con la misma ruta, sin quitar el de `workers.dev`. El *AUD* no cambia | Hoy la puerta está apagada en producción |
| **Correo (Resend)** | Resend › Domains › Add `midapty.com` y copiar sus registros en Cloudflare › DNS (nube gris). El dominio nunca tuvo correo: no hay nada que migrar | Solo cuando se vaya a enviar correo a clientes. Hasta que diga **Verified**, no encender el envío. [CORREO.md](CORREO.md) |
| **Google Search Console** | Propiedad de dominio `midapty.com` (verifica con un `TXT`) y enviar `https://midapty.com/sitemap.xml` | Después del día |
| **Lo impreso** (QR, tarjetas, etiquetas) | Siempre `https://midapty.com/…`, nunca `workers.dev` | Un QR impreso es permanente |

## 5. Cómo comprobar que quedó bien

1. `https://midapty.com` abre la tienda con candado; `https://www.midapty.com/shop` termina en
   `https://midapty.com/shop`.
2. `https://midapty.com/__edge/health` responde `200`.
3. `https://midapty.midapty.workers.dev` sigue abriendo (es lo que usa el despliegue).
4. **Odoo ya usa el dominio:** en la portada, «Ver código fuente» › `rel="canonical"` dice `https://midapty.com/`; un
   PDF de cotización o factura imprime `midapty.com` y su QR abre. Si todavía sale la dirección `workers.dev`, el
   contenedor no se reinició con ese despliegue (el despliegue lo avisa): se corrige en el siguiente despliegue de una
   versión nueva.
5. Una compra de prueba con Yappy y otra con Tilopay quedan pagadas en Odoo.
6. Cloudflare › Workers & Pages › `midapty` › Settings › **Domains & Routes** lista `midapty.com`,
   `www.midapty.com` y `midapty.midapty.workers.dev`. El Worker `midapty-staging` **no** lista el dominio.
7. Una foto o un PDF enviado por WhatsApp (QR) desde Conversaciones llega al cliente.

Cuando todo lo anterior esté bien y hayan pasado unos días, **opcional**: cambiar `URL_SITIO` de `production` a
`https://midapty.com` (sin barra final). Desde entonces el respaldo previo, el paso de salud y «Cargar catálogo» pasan
por el dominio. No es necesario para que el sitio funcione.

## 6. Si algo sale mal / cómo volver atrás

- **El despliegue falla en «El dominio propio ya se puede conectar»:** no se tocó nada. Leer el motivo (zona no visible
  → pasos 1 y 2; zona «pending» → esperar a «Active») y volver a desplegar.
- **`https://midapty.com` no abre justo después:** el DNS y el certificado pueden tardar unos minutos. Si pasa de 30
  minutos: Cloudflare › `midapty.com` › DNS debe mostrar dos registros de tipo *Worker* (`@` y `www`); y SSL/TLS ›
  Edge Certificates, el certificado en *Active*.
- **Volver a `workers.dev`:** vaciar `DOMINIO_PROPIO` en el environment **production** y desplegar producción (y
  «Desplegar Juan»). Odoo vuelve a armar sus enlaces con `workers.dev` (si `URL_SITIO` se había cambiado, devolverla
  antes a `https://midapty.midapty.workers.dev`). Los dominios quedan conectados al Worker y siguen abriendo el sitio;
  para quitarlos del todo: Cloudflare › Workers & Pages › `midapty` › Settings › Domains & Routes › borrar los dos.
  Después: volver a registrar el webhook de Brian y devolver `YAPPY_DOMINIO` y el dominio del botón de Yappy.
- **Volver los servidores de nombres a GoDaddy** solo hace falta si se quiere sacar el dominio de Cloudflare; no es
  parte de volver atrás el sitio.

## 7. Dónde está cada cosa en el código

| Qué | Dónde |
|---|---|
| El dominio entra a la configuración del despliegue (y staging nunca se lo lleva) | `.github/scripts/preparar_config.mjs` |
| Comprobación previa de la zona y del permiso | `.github/scripts/comprobar_dominio.sh` (pruebas: `probar_comprobar_dominio.sh`) |
| Orden de los pasos, el canónico y el aviso final | `.github/workflows/desplegar.yml` |
| Juan toma la dirección del sitio | `.github/workflows/desplegar-juan.yml` |
| `www` → dominio (301; 308 en los envíos) | `edge/src/routing.ts` |
| `web.base.url` fija y congelada | `docker/entrypoint.sh` §4 |
| Dominios que Juan, el chat de la tienda y el puente aceptan | `juan/src/dcasa/estricto.ts` (`DOMINIOS_DEL_SITIO`), `juan/src/config.ts`, `juan/src/tienda/do.ts`, `puente-wa/wrangler.jsonc` (`MEDIOS_HOSTS_PERMITIDOS`), `addons/dcasa_conversaciones/models/panel_calculos.py` |
