# Traspaso del repositorio a la cuenta de la dueña

Explicado en sencillo. Hoy el repositorio vive en la cuenta de quien lo preparó y es **privado**. Cuando la dueña decida
«dar el salto», se **traspasa a su cuenta de GitHub** y desde ahí se despliega. Este documento dice cómo, qué **no** viaja y
qué hay que rehacer. **Nada de esto se ha hecho:** no hay traspaso, ni despliegue, ni cuentas ni claves creadas.

## Antes de traspasar (lo hace quien tiene el repositorio)

1. Dejar `main` con el estado final y las pruebas corridas (ver [LISTO_PARA_PRODUCCION.md](LISTO_PARA_PRODUCCION.md) y
   [superpowers/ESTADO.md](superpowers/ESTADO.md)).
2. Anotar los **nombres** (no los valores) de los secretos y variables que hoy existan en GitHub, para rehacerlos
   ([PASO_A_PASO_CLAVES.md](PASO_A_PASO_CLAVES.md)).
3. Confirmar que **la dueña ya tiene su cuenta de GitHub** (gratis alcanza para recibirlo) y que puede aceptar el traspaso.

## Cómo se traspasa

1. Quien tiene el repositorio: GitHub › el repositorio › **Settings › General › Danger Zone › Transfer ownership**. Escribe el
   usuario de la dueña y confirma.
2. La dueña recibe un **correo de GitHub**: lo acepta (si no lo acepta en unos días, vence y se repite).
3. GitHub **redirige** la dirección vieja a la nueva, pero conviene cambiarla donde esté guardada:
   `git remote set-url origin https://github.com/<cuenta-de-la-dueña>/<repositorio>.git`.
4. Los **PR, issues y el historial viajan con el repositorio**. Los submódulos (Odoo, `https://github.com/odoo/odoo.git`) no
   cambian.

## Qué NO viaja (hay que rehacerlo en su cuenta)

| Qué | Por qué | Qué hacer |
|---|---|---|
| **Secretos** (de repositorio y de cada entorno) | GitHub no los traslada ni se pueden leer | La dueña los **pega de nuevo**, solo ella, nunca por chat: [PASO_A_PASO_CLAVES.md](PASO_A_PASO_CLAVES.md) |
| **Entornos** (`staging` y `production`) con sus reglas y aprobadores | Son de la cuenta/repositorio | Crearlos otra vez con los mismos nombres; `production` con aprobación de la dueña |
| **Permisos y colaboradores**, reglas de ramas, ajustes de Actions | Dependen de la cuenta | Volver a invitar a quien trabaje (Claude y otras personas) y reponer las reglas |
| **La app de Claude para GitHub** y otras integraciones | La instalación es de la cuenta | Reinstalarla en la cuenta de la dueña y darle acceso solo a este repositorio |
| **Actualizaciones automáticas (Dependabot)** | Se quitaron (`.github/dependabot.yml`) | Volver a encenderlas solo si la dueña quiere |
| **Cuentas externas** (Cloudflare, Tilopay, Yappy, Meta, Google, la IA) | No son de GitHub | Siempre fueron de la dueña: [PASO_A_PASO_CLAVES.md](PASO_A_PASO_CLAVES.md) |
| **Etiquetas, proyectos y webhooks** | Algunos no viajan | Revisarlos |

**Ojo con el catálogo real:** vive en `fuentes/catalogo_tommalo/` (con precios para revendedores y un correo del proveedor). El repositorio
es **privado** y no debe volverse público sin retirar esa carpeta (también está en el historial). No entra en la imagen del servidor.

**Lo que sí queda:** el código, los documentos, el historial, los flujos de `.github/workflows` y sus pruebas.

## El plan de GitHub que necesitará si el repositorio sigue privado

- Un repositorio **privado** en una cuenta gratuita funciona para guardar el código, pero **los «Environments» con sus
  secretos y aprobaciones no están disponibles en repositorios privados de cuentas gratuitas**: hace falta un plan de pago
  (Pro para una persona, o Team). Los flujos de despliegue de este repositorio **dependen de esos Environments**
  (`staging` y `production`).
- Además, los **minutos de Actions** de un repositorio privado son limitados por plan; el CI completo tarda más de una hora.
- Opciones: (a) pagar el plan que incluya Environments; (b) volver el repositorio **público** (entonces los Environments
  funcionan gratis, pero el código queda a la vista: nada de datos del negocio en él); (c) correr las pruebas en la
  computadora y desplegar a mano con la persona presente.
- **Confirma el plan y su costo actual en la página de precios de GitHub** antes de decidir: aquí no se afirma ninguna cifra.

## Orden desde el traspaso hasta publicar

1. La dueña acepta el traspaso y revisa que ve el repositorio.
2. **Crea y paga su cuenta de Cloudflare** ([PASO_A_PASO_CLAVES.md](PASO_A_PASO_CLAVES.md) pasos 1–4) y decide el plan de GitHub.
3. Recrea los **entornos** y pega los **secretos** (quien despliega le dice *dónde*; ella los pega).
4. Reinstala la **app de Claude** (si quiere seguir trabajando con Claude) y vuelve a dar acceso a quien trabaje.
5. Cambia en el código el **subdominio** y los **marcadores** (`subdominio-pendiente`, `tommalo.example`) por los reales.
6. Despliega a **staging**, prueba (comprar, pagar, entregar, factura, respaldo y simulacro de restauración).
7. Con su **«sí» final**, despliega a **producción** y vigila la salud ([DESPLIEGUE.md](DESPLIEGUE.md),
   [VERSIONES_ESTABLES.md](VERSIONES_ESTABLES.md)).

El detalle de lo que falta en cada paso está en [LISTO_PARA_PRODUCCION.md](LISTO_PARA_PRODUCCION.md).

## Si se usa este repositorio como molde para otra empresa

Ver [REPLICAR.md](REPLICAR.md) («Usar Tommalo como molde»).
