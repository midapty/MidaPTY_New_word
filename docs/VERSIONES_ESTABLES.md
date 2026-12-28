# Versiones estables (a dónde volver si algo se rompe)

Cada vez que una versión queda en producción y el cliente confirma que se ve bien, se agrega aquí y en
`.github/versiones_estables.json` (y su nombre en las opciones de `.github/workflows/volver-a-estable.yml`).

> Las versiones estables de los negocios anteriores apuntan a imágenes de **sus** cuentas de Cloudflare, que no existen
> en la de este negocio: por eso se quitaron. `estable-1` es la primera propia y **todavía no se ensayó en staging**.

## Las versiones guardadas

| Versión | Desde | Qué trae | Código | `app_version` | `imagen_digest` |
|---|---|---|---|---|---|
| **estable-1** (sin ensayar) | 2026-12-24, 12:46 a. m. | Primera versión estable propia: la tienda de impulso encendida con lo que no pide una cifra, envíos por provincia, cierre de venta y ficha que vende. Quedan apagadas la oferta del día, las promociones y la barra de anuncios. Juan: Desplegar Juan 51889284738 (`7a0407ec3f7d`, publicado el 25-dic) | `0aa1788b4805` (`main`, PR #23) | `517fe3ac7d74a016cfce619a9e071c5dc655447e` | `sha256:3fb17897590ec1933b2594d06a4c5b0a563188a00044f92a96386443601a78a1` |

Qué se guarda de cada una:

- **El código:** una rama con su nombre (`estable-AAAA-MM-DD`) que no se toca, hecha desde `main` con el PR ya unido
  (mismo código; desde las sesiones de Claude no se pueden crear etiquetas de git). `estable-1` no tiene rama propia: su
  código es un commit de `main` (`0aa1788`), que ya no cambia (`main` solo avanza). El commit exacto con que se
  construyó la imagen es el `app_version` y queda guardado en su PR.
- **La imagen ya construida y probada:** en el registro de Cloudflare, con la etiqueta `dcasa-odoo:<app_version>`.
  No se reconstruye nada para volver. Ningún flujo de este repositorio la borra; cuánto la guarda Cloudflare por su
  cuenta **no está confirmado**.
- **Los datos:** no se guardan «con la versión». Los cuidan los respaldos: cualquier minuto de los **últimos 7 días**
  (pgBackRest), una copia por día de los **últimos 30 días** y la copia anual de cierre (`docs/OPERACION.md`).

## Cómo volver a una versión estable

**Con el botón** (sin copiar nada): Actions → **Volver a una versión estable** → *Run workflow*, en `main`:

- `entorno`: `production` (o `staging` para ensayar primero);
- `version`: la de la tabla (hoy, `estable-1`);
- `respaldo_previo`: marcado (desmarcarlo solo si el sitio está caído y el respaldo no puede hacerse).

Llama al mismo flujo *Desplegar*: el último paso espera a que responda esa versión con la base al día y la vigila 600 s
antes de confirmar (`.github/scripts/esperar_salud.sh`), así que cuenta unos 15 minutos, como un despliegue normal. Los
datos de cada versión viven en `.github/versiones_estables.json` (una prueba de CI revisa que estén bien escritos).

**A mano** (si el botón todavía no está en `main`): Actions → **Desplegar** → *Run workflow*, en `main`, con el mismo
`entorno` y `respaldo_previo` y el `app_version` y el `imagen_digest` de la tabla.

**Si un día Cloudflare ya no tuviera la imagen:** lanzar **CI/CD** sobre la rama `estable-AAAA-MM-DD` con
`desplegar_en = staging` (reconstruye y prueba la misma versión) y después desplegar a producción ese commit con el
digest de su resumen, como siempre.

**Qué pasa con los datos.** Hay dos maneras, y se elige según el problema:

1. **Volver solo el programa (lo normal):** las ventas, facturas, clientes y todo lo que se hizo después **se quedan**.
   Lo que solo existía en las versiones nuevas (campos o pantallas que la estable no tiene) deja de verse y sus datos
   se pierden. `estable-1` ya trae el candado «nunca hacia atrás»: al volver a ella desde una versión más nueva, el
   arranque se niega a bajar la base. Hay que pegar en el panel de Cloudflare del Worker
   `DCASA_PERMITIR_BAJAR=<su app_version>` antes de desplegar (y quitarla después).
2. **Volver todo a un momento (programa y datos):** solo si un cambio **dañó datos**. Se pierde todo lo hecho después
   de ese momento: decisión de la dueña. Es una sola operación: `DCASA_RESTAURAR_HASTA` con la hora y, en el mismo
   arranque, el despliegue de la versión estable (`docs/OPERACION.md`, «Volver atrás un despliegue»).

**Antes de necesitarlo:** ensayarlo en staging (desplegar ahí la versión estable y abrir Inicio, Conversaciones y una
cotización). Mientras no se haya ensayado, volver puede dar sorpresas (p. ej. un módulo que la versión nueva instaló y
la vieja no conoce). `estable-1` **no se ha ensayado**.

**Juan va aparte.** El botón vuelve Odoo y el borde (`dcasa`); el Worker de Juan (`dcasa-juan`) se despliega con
*Desplegar Juan* desde la rama o el commit que se quiera. La versión de Juan de cada estable está en su fila («Juan
Desplegar Juan N»); para volver Juan, lanzar *Desplegar Juan* (`production`, `dry_run` sin marcar) sobre ese
commit de `main`. Ojo: una corrida de *Desplegar Juan* en verde puede haber sido solo una validación. Publicó si su
trabajo «Desplegar a production» corrió; si dice *skipped*, no.

## Cómo se agrega una versión estable

Cuando un despliegue a producción queda «Confirmado» y la dueña dice que se ve bien:

1. Crear la rama `estable-AAAA-MM-DD` desde `main` (ya con el PR unido), o anotar el commit de `main` si no se puede
   crear la rama desde la sesión.
2. Agregar la versión a `.github/versiones_estables.json` (con el `app_version` y el `imagen_digest` del resumen del
   despliegue) y su nombre a las opciones de `version` en `.github/workflows/volver-a-estable.yml`.
3. Agregar la fila a la tabla de arriba y anotarlo en la bitácora (`docs/LEEME_PRIMERO.md`).
4. Ensayarla en staging con el botón (`entorno: staging`) y anotar el resultado en su fila.
