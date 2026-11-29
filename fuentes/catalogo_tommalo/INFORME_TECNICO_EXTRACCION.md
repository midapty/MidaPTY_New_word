# Informe técnico de extracción — TOMMALO-PANAMA (Dropi Panamá)

## 1. Alcance y resultado

| Dato | Valor |
|---|---|
| Proveedor | TOMMALO-PANAMA (usuario `luzdary`, ID 3711) |
| País / bodega | Panamá / Ciudad de Panamá (IDs de bodega 100 y 115) |
| Fecha de las fichas | **Actualizado** 2026-11-25, 20:15:07 – 20:19:56 (hora de Panamá, UTC-5). Primera foto: 19:31:35 – 19:36:58 |
| Productos extraídos | **183** (115 simples, 68 variables) |
| Variantes | **598** (37 agotadas) |
| Unidades | **13.428** (5.958 en simples + 7.470 en variantes) |
| Referencias de imagen | 1.158 → 1.155 descargadas, **3 inaccesibles** |
| Archivos de imagen únicos | 992 (169,6 MB) |
| Productos incompletos | 40 |
| Valor potencial de venta | USD 393.260,78 |
| Costo potencial del inventario | USD 207.562,00 |
| Ganancia bruta potencial | USD 185.698,78 |

**Estado: completo respecto a lo visible para la cuenta, confirmado en la propia interfaz (sección 4.4). Las cifras de 283 y 456 de la plataforma no corresponden a productos visibles y Dropi no documenta qué cuentan** (sección 4.3).

## 2. Fuentes de datos

Acceso con la sesión ya iniciada del usuario en Chrome. Todas las llamadas fueron de lectura.

| Uso | Método y ruta | Notas |
|---|---|---|
| Listado | `POST api.dropi.pa/api/products/v4/index` | Cabecera `Authorization: Bearer …` |
| Listado alterno (control) | `POST api-v2.dropi.pa/bff/catalog/products/v4/index` | Cabecera `X-Authorization` |
| **Ficha** | `GET api.dropi.pa/api/products/productlist/v1/show/?id={id}` | Fuente principal |
| Recursos adicionales | `GET api.dropi.pa/api/products/{id}/resources` | Vacío en los 183 |
| Estadísticas del proveedor | `GET api.dropi.pa/api/products/supplier/v1?user_id=3711` | `total_products` |
| Cifras del perfil | `GET api-v2.dropi.pa/indicators/supplier/3711/{information,metrics,indicators}` | Exige `X-Host: PA` |
| Imágenes | `https://d39ru7awumhhs2.cloudfront.net/{urlS3}` | Público |

### Cómo se encontró el endpoint de la ficha
1. El interceptor de `XMLHttpRequest` y la lectura de red de la extensión no capturaron las llamadas (el búfer de rendimiento del navegador estaba lleno con 250 entradas).
2. **Funcionó:** leer el JavaScript público de la aplicación. El servicio de productos define `getProductById` → `/products/productlist/v1/show/` y `getProductV2` → `/products/v2/{id}`.
3. Se probaron ambos: `productlist/v1/show` devuelve más de 50 campos; `v2` es un resumen. `productlist/v1/showlist` falló (`Failed to fetch`).
4. No fue necesario leer el DOM ficha por ficha.

## 3. Procedimiento

1. Recorridos del listado con orden fijo, unidos por `id` (tabla de la sección 4).
2. Una ficha y una consulta de recursos por producto, con pausa de ~0,45 s y reintentos con espera creciente. Ningún error de ficha.
3. Progreso guardado en IndexedDB del navegador para poder reanudar. Un primer intento se perdió al cerrarse la pestaña y se repitió desde cero.
4. JSON crudo en `_raw/`: `dropi_tommalo_raw.json` (foto vigente: 183 fichas, 8 páginas de listado y la consulta `v2` de los 40 productos incompletos) y `dropi_tommalo_raw_foto1_1931.json` (primera foto, con las 79 entradas de recorrido de la sección 4). Antes de guardar se eliminaron las claves de correo, teléfono y dirección. No contiene el token de sesión (se comprobó antes de exportar).
5. Imágenes: descarga en resolución original, validación decodificando cada archivo, deduplicación por SHA-256.
6. Generación de entregables y verificación automática con los scripts de `../scripts/`.

## 4. Reconciliación del total

### 4.1 Recorridos del listado

| Recorrido | Únicos | Tamaño de cada página |
|---|---|---|
| 60, fecha descendente | 183 | 59, 59, 59, 6, 0 |
| 60, fecha ascendente | 183 | 59, 59, 59, 6, 0 |
| 100, descendente | 183 | 98, 85, 0 |
| 50, ascendente | 183 | 49, 50, 49, 35, 0 |
| 20, descendente | 183 | 20, 19, 20, 19, 20, 20, 20, 20, 19, 6, 0 |
| Orden por ID / por precio | 183 / 183 | — |
| Orden aleatorio (el de la interfaz) | **134** (184 registros, 50 repetidos) | 58, 60, 60, 6, 0 |
| `get_stock: true` | 183 | — |
| `userVerified: true` | 183 | — |
| Privado / Favoritos / Con órdenes | 0 / 0 / 0 | — |
| Stock 0–0 / stock 1–1.000.000 | 0 / 183 | — |
| Bodega 100 | 91 (todos simples) | filtro parcial: excluye variables y 24 simples |
| API alterna `api-v2` (100 por página) | 183 | 98, 85, 0 |
| Categorías: Belleza / Hogar / Salud / Otro | 129 / 31 / 13 / 6 = 179 | + 4 sin categoría = **183** |

Ningún recorrido válido añadió un producto fuera de los 183.

### 4.2 La «pérdida» de un registro por página
Las páginas de 59 no ocultan productos: al mover los bordes de página (20, 50, 60 y 100, en ambos sentidos) el conjunto resultante es idéntico. La causa interna no se pudo determinar.

### 4.3 Cifras de la plataforma

| Cifra | Origen | Qué se sabe |
|---|---|---|
| **283** «Productos» en el perfil | `indicators/…/metrics` → `total_monthly_products` | El mismo bloque trae `total_monthly_orders` = 2.578 y `total_monthly_dropshippers` = 105, que el perfil muestra al lado. Por su nombre es una métrica mensual; **no cuenta el catálogo visible** (ver control en 4.4). |
| **456** | `products/supplier/v1` → `total_products` | No se muestra en el perfil. Criterio no documentado. |
| **183** | Listado | Productos que esta cuenta dropshipper puede ver. |

**Qué falta y por qué:** respecto a 283 hay 100 de diferencia y respecto a 456 hay 273. Dropi no documenta qué cuentan esos campos y el listado no expone ningún producto adicional con ningún filtro. Es **posible, pero no comprobado**, que incluyan productos desactivados, eliminados, sin stock o privados para otras cuentas. No se enumeraron IDs a ciegas ni se intentó ver productos no listados.

**Para cerrarlo**, pedir al proveedor o a soporte de Dropi: (1) listado de sus productos activos con ID; (2) definición de `total_monthly_products` y `total_products`; (3) si existen productos privados que quieran habilitar a esta cuenta.

### 4.4 Auditoría posterior en la interfaz (2026-11-25, ~20:00 de Panamá)

Evidencia en `_raw/auditoria_interfaz.json` y `_raw/dropi_verificacion_en_vivo.json`.

**Recorrido en pantalla.** El catálogo no carga con scroll sino con el botón «Mostrar más productos», pulsado hasta «No hay más productos para mostrar»:

| Orden en la interfaz | Cargas | Productos al final |
|---|---|---|
| Aleatorio (por defecto) | 87 → 127 → 131 | **131** (incompleto) |
| Más recientes | 88 → 177 → 183 | **183**, mismos IDs que la exportación |

No se recorrieron en pantalla los órdenes por precio (por API, el orden por precio ascendente dio 183).

**Búsqueda por texto** dentro del proveedor (12 términos): ningún producto fuera de los 183.

**Control con otros proveedores:**

| Proveedor | Visibles en listado | «Productos» del perfil | `total_products` |
|---|---|---|---|
| TOMMALO-PANAMA | 183 | 283 | 456 |
| ECOMFIVE | 193 | 589 | 610 |
| MultiShop | 151 | 161 | 167 |
| Distri REvolution | 43 | 77 | 142 |

En los cuatro, la cifra del perfil supera lo visible: la diferencia no es propia de esta extracción.

**Datos en vivo contra la exportación:** mismos 183 IDs, nombres, SKU, 598 variantes y precios. Cambió el stock de 2 variantes del producto 11809 (4→3 y 2→0): 13.428 unidades en vivo frente a 13.431 exportadas. La exportación se actualizó después (sección 4.5).

**Fotos:** revisión visual de 30 portadas al azar; todas corresponden a su producto.

### 4.5 Actualización (2026-11-25, 20:15 – 20:19)

Se volvió a extraer el listado y las 183 fichas, sin errores.

- Único cambio: stock del producto 11809, de 24 a 21 (variante 8347: 4→3; variante 8348: 2→0).
- Precios, nombres, SKU, descripciones, variantes y número de fotos: sin cambios.
- **Imágenes:** las 3 inaccesibles siguen en HTTP 403 y las fichas apuntan a las mismas direcciones. Los dos productos afectados conservan otras fotos válidas (3 y 6), revisadas visualmente.
- **SKU y categorías:** se consultó además `products/v2/{id}` para los 40 incompletos. No aporta ningún SKU ni categoría adicional.

Lo que sigue incompleto no existe en las fuentes consultadas y no se rellenó. `PENDIENTES_PARA_PROVEEDOR.csv` lo lista con columnas en blanco para completarlo.

### 4.6 Garantías (agregadas el 2026-11-25, ~20:30)

Las extracciones anteriores **no incluían la pestaña «Garantías»** de la ficha. Se obtuvo con `POST api.dropi.pa/api/productwarranty/show` `{product_id}`, consulta de solo lectura, para los 183 productos sin errores: 730 garantías (181 productos con 4 tipos y 2 con 3), todas con plazo de 10 días. Quedan en la hoja «Garantías», `CATALOGO_GARANTIAS.csv`, el JSON y el HTML; crudo en `_raw/dropi_tommalo_garantias.json`.

Se revisaron las tres pestañas de la ficha (Detalles, Garantías y Recursos adicionales). El botón «Formato de órdenes masivas» y «Ver informe» no son datos del catálogo y no se extrajeron.

### 4.7 Revisión manual de fotos y textos (2026-11-26)

Se miraron las 1.042 imágenes en hojas de contacto. Los hallazgos están en `scripts/revision_visual.json` y en la hoja «Validación y Errores»; además se agregó la regla «Costo atípico entre variantes» (producto 11806: una variante con costo 1 frente a 11).

## 5. Reglas y supuestos de datos

- Costo = `sale_price` (la interfaz lo rotula «Precio proveedor»). Dropi no entrega otro precio de venta registrado: la columna «Precio venta registrado Dropi» repite ese campo.
- Sugerido = `suggested_price`. Moneda USD.
- Ganancia = sugerido − costo; margen = ganancia / sugerido × 100; recargo = ganancia / costo × 100.
- No se incluyen impuestos, transporte, comisiones ni devoluciones.
- **Productos variables:** el precio «padre» de la ficha no coincide con el listado (48 lo traen con costo 0) en los 68 casos señalados en validación. Se usan los precios por variante, que coinciden con el listado en las 598 variantes. Cuando difieren entre sí, el producto muestra mínimo y máximo.
- **Stock:** en simples sale del producto; en variables, solo de las variantes. En la hoja «Inventario y Stock» la columna «Stock (sumable)» totaliza 13.428; la columna «Total del producto» es informativa y no debe sumarse.
- Vacío / «No disponible» / `null` significan que Dropi no informa el dato.

## 6. Incidencias (detalle en la hoja «Validación y Errores»)

| Severidad | Incidencia | Casos |
|---|---|---|
| Error | Imagen inaccesible (HTTP 403): producto 5557 (2) y 9141 (1) | 3 |
| Advertencia | Descripción con correo o teléfono del proveedor | 77 |
| Advertencia | Producto con SKU de variante genérico (`-0`, `-1`…) | 51 |
| Advertencia | Producto sin SKU | 34 |
| Advertencia | Producto sin categoría (3364, 4120, 4123, 4141) | 4 |
| Advertencia | Stock negativo en bodega 115 (productos 3265 y 3360) | 3 variantes |
| Advertencia | SKU duplicado `BRA51960` (6309 y 6310) | 2 |
| Advertencia | Sugerido no supera el costo: producto 10135 (costo 15, sugerido 8) | 2 variantes |
| Info | Precio padre distinto al de las variantes | 68 |
| Info | Imagen idéntica en varios productos | 38 |
| Info | Variantes agotadas | 37 |
| Info | Marca de imagen principal ausente o repetida / portada sustituida | 5 / 4 |

Productos incompletos (40): 34 sin SKU, 4 sin categoría, 2 con imagen inaccesible.

## 7. Imágenes

| Rol | Referencias | Comentario |
|---|---|---|
| principal | 181 | Marcadas por Dropi |
| galeria | 850 | |
| icono_descripcion | 127 | Emojis/iconos de ≤ 80 px incrustados en base64; **no son fotos de producto** (corregido el 26-nov: antes 23 figuraban como imágenes) |

- Se conserva el nombre original (los muy largos se recortan sin perder la extensión; los caracteres no válidos en Windows se sustituyen por `-`). Las incrustadas se llaman `descripcion-NN.ext`.
- Carpeta por SKU cuando es único; si no, `ID-{id}`.
- Un archivo idéntico se guarda una sola vez y las demás referencias apuntan a él (163 reutilizaciones). Por eso los productos 6987 y 7891 no tienen carpeta propia: **usar siempre la ruta del manifiesto o del JSON**, nunca deducirla.
- Dropi no asocia imágenes a variantes (`variation_id` vacío en toda la galería). No se asignaron fotos por suposición.

## 8. Limitaciones

- Es una foto del momento: stock y precios cambian.
- Dimensiones y peso llegan sin unidad.
- Sin marca, nombre comercial, descripción corta, subcategoría, precios mínimo/máximo, código de barras ni fecha de actualización.
- «Nombre en pedido» es un texto automático de Dropi que puede incluir precio y stock.
- La URL de ficha usa un `slug` reconstruido a partir del nombre.
- Las llamadas exploratorias (pruebas de endpoints y del primer intento) no se guardaron en `_raw/`. Los endpoints antiguos `products/index` y `v3/index` devolvieron error interno y `v2/index` no admite POST; la API alterna limitó la velocidad (HTTP 429) durante las pruebas. Cuatro recorridos de categoría con formato erróneo figuran en el crudo como cancelados y se repitieron correctamente.
- `CATALOGO_COMPLETO.json` y las descripciones conservan el contacto del proveedor tal como aparece en Dropi.
