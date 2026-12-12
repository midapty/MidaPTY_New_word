# Cómo subir el catálogo de Tommalo a tu tienda nueva (copia de D'CASA)

Esta carpeta es un módulo de **Odoo 19**. Todavía **no se ha probado en un Odoo real**: pruébalo primero en staging.

## Pasos, cuando hayas creado la copia

Todo se hace en la **copia**. No cambies nada en el repositorio de D'CASA.

1. Sigue `docs/REPLICAR.md` para crear la copia.
2. **Quita los muebles de D'CASA** (paso 4.1 de esa guía). En `addons/dcasa_catalogo/`:
   - `data/catalogo.json` → deja solo `[]`
   - `data/inventario_anterior.csv` → deja solo la primera línea (los títulos)
   - `static/img/productos/` → vacía la carpeta

   No borres el módulo `dcasa_catalogo`: otros ocho módulos dependen de él.
   Tu guía avisa que instalar con el catálogo vacío no está probado, y varias pruebas usan ese catálogo.
3. Copia la carpeta `dcasa_catalogo_tommalo` dentro de `addons/`.
4. En `docker/entrypoint.sh`, en la lista `ODOO_MODULES`, agrega `dcasa_catalogo_tommalo` después de `dcasa_catalogo`.
5. Prueba en local: `scripts/test.sh dcasa_catalogo_tommalo`, y luego despliega a **staging**.
6. Revisa en staging (lista de abajo) antes de pasar a producción.

Para probar con pocos productos, en `odoo-bin shell`:

```python
from odoo.addons.dcasa_catalogo_tommalo.carga import cargar_catalogo
cargar_catalogo(env, solo=[3265, 11809, 4421]); env.cr.commit()
```

Si el módulo se instala por la lista de módulos, carga los 183 de una vez. La primera instalación puede tardar varios minutos por las fotos.

## Decisiones que puedes cambiar (`data/config.json`)

Cámbialas **antes** de instalar. Después no se reaplican a productos ya creados.

| Opción | Viene así | Qué significa |
|---|---|---|
| `impuesto` | `itbms_se_suma` | El precio sugerido entra sin ITBMS y se suma el 7 % (como D'CASA). `ninguno` = sin impuesto |
| `publicar` | `false` | Entran como borrador. `true` publica los que tienen foto y no tienen avisos |
| `cargar_existencias` | `false` | Entran sin existencias. `true` carga las cantidades de Dropi del 25-nov-2026 |
| `cargar_costo` | `true` | Pone como costo el «precio proveedor» de Dropi |
| `codigos_propios` | `false` | `true` crea referencias `DRP-…` donde no hay código |
| `quitar_contacto` | `false` | `true` borra correos y teléfonos de las descripciones |

`codigos_propios` y `quitar_contacto` se aplican al generar el módulo (`scripts/05_modulo_odoo.py`).

**Dos preguntas que debes responder:**
- ¿El precio sugerido de Dropi ya incluye ITBMS? Si es así, con la opción actual el cliente pagaría 7 % de más.
- Si la tienda es de Tommalo, el «precio proveedor» **no es su costo**; es lo que cobra a quien revende. Pon `cargar_costo: false`.

## Un detalle de los datos

El producto 12301 tiene 5 de las 6 combinaciones posibles (un color solo existe en una talla). Odoo crea las 6 y la carga **archiva** la que no existe.

## Revisar en staging

- 183 productos y 598 combinaciones de talla/color.
- Un producto con precios distintos por tamaño (4421) y uno con dos atributos (11809).
- Fotos y descripciones.
- Staging pone existencias de prueba a productos sin movimientos (`DCASA_STOCK_PRUEBA`): ponlo en 0 si no las quieres.
- D'CASA guarda los nombres en MAYÚSCULAS y asigna un código público: es lo esperado.
- Corrige lo que está en el reporte (precios, fotos, garantías). La nota interna de cada producto lo recuerda.

No desinstales el módulo para «volver a cargar»: los productos se conservan. Para recargar uno, bórralo en Odoo junto con su identificador externo.
