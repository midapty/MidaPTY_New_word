# Catálogo de Tommalo (material de origen)

Extraído de Dropi Panamá el **2026-11-25**, proveedor `TOMMALO-PANAMA`. Es la copia de respaldo del material con el que se
llenará la tienda y se armará la marca. **Repositorio privado: no hacerlo público sin retirar esta carpeta** (también
queda en el historial): trae precios para revendedores y un correo de contacto.

| Qué | Archivo |
|---|---|
| Catálogo completo (la fuente que se carga) | `CATALOGO_COMPLETO.json` |
| Fotos (la ruta de cada una está en `productos[].imagenes[].archivo`) | `IMAGENES_CATALOGO_DROPI_PANAMA/` |
| Hojas para revisar | `*.csv`, `INVENTARIO_COMPLETO_DROPI_PANAMA.xlsx` |
| Informes | `CATALOGO_NAVEGABLE.html`, `INFORME_COMPLETO_CATALOGO.pdf`, `REPORTE_PARA_JEFES.pdf` |
| Pendientes que debe completar el proveedor | `PENDIENTES_PARA_PROVEEDOR.csv` |
| Cómo se extrajo | `INFORME_TECNICO_EXTRACCION.md`, `extraccion/` |

Resumen de la extracción: 183 productos (115 simples, 68 con variantes), 598 variantes, 13 428 unidades.

**No se subió** (está solo en la computadora de origen): los comprimidos `.zip` (repiten las fotos), las respuestas en
bruto de Dropi (`_raw/`, con datos de cuentas) y el módulo anterior `dcasa_catalogo_tommalo` (lo reemplaza el cargador de
`addons/dcasa_catalogo/origen.py`).

Esta carpeta no entra en la imagen del servidor (`.dockerignore` excluye `fuentes`).
