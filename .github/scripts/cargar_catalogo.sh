#!/usr/bin/env bash
# Pide al sitio que cargue el paquete del catálogo que ya está en el almacén privado, y espera a que termine.
#
# Usa el endpoint del borde (edge/CONTRATO_CONTENEDOR.md §2, docs/CATALOGO.md):
#   POST ${URL_SITIO}/__edge/catalogo  con  Authorization: Bearer <RESPALDO_TOKEN>
#   200 carga completa · 202 sigue en curso (la carga continúa sola dentro de Odoo; se vuelve a preguntar) ·
#   409 ya hay otra llamada esperando · 503 Odoo apagado o arrancando · 500 falló · 401 token malo ·
#   404 la versión desplegada todavía no trae esta ruta (o no hay RESPALDO_TOKEN en el Worker).
# Cada llamada responde en hasta 14 min. La respuesta trae el final de la salida del script del contenedor:
# solo conteos y referencias, nunca precios ni claves. La última línea útil empieza por «CATALOGO».
#
# Entradas: URL_SITIO, RESPALDO_TOKEN. Opcionales: ESPERA_MINUTOS (300), PAUSA_S (20), FALLOS_MAX (5: respuestas
# 500/503/sin respuesta SEGUIDAS que se toleran; el contenedor puede reiniciarse a media carga y la carga sigue).
set -euo pipefail

: "${URL_SITIO:?}" "${RESPALDO_TOKEN:?}"
limite=$((SECONDS + ${ESPERA_MINUTOS:-300} * 60))
pausa_s="${PAUSA_S:-20}"
fallos_max="${FALLOS_MAX:-5}"
respuesta="$(mktemp)"
trap 'rm -f "$respuesta"' EXIT
fallos=0
vuelta=0

# Lo que dijo el script del contenedor (campo «salida» o «motivo» del JSON del borde), sin colores ni nada más.
decir_salida() {
  python3 - "$respuesta" <<'PY' || head -c 2000 "$respuesta" || true
import json
import sys

with open(sys.argv[1], encoding='utf-8', errors='replace') as archivo:
    datos = json.load(archivo)
print((datos.get('salida') or datos.get('motivo') or '').strip())
PY
}

resumen() {
  python3 - "$respuesta" <<'PY' >> "${GITHUB_STEP_SUMMARY:-/dev/null}" || true
import json
import sys

with open(sys.argv[1], encoding='utf-8', errors='replace') as archivo:
    salida = json.load(archivo).get('salida') or ''
linea = next((x for x in reversed(salida.splitlines()) if x.startswith('CATALOGO ')), '')
if linea:
    datos = json.loads(linea.split(' ', 2)[2])
    print('### Carga del catálogo:', datos.get('estado'), f"({datos.get('avance')} productos del catálogo)")
    print('')
    print('| Qué | Cuántos |')
    print('|---|---|')
    for clave, valor in (datos.get('resumen') or {}).items():
        print(f"| {clave.replace('_', ' ')} | {', '.join(map(str, valor)) or '0' if isinstance(valor, list) else valor} |")
    for clave in ('existencias_de_prueba', 'detalle', 'motivo'):
        if clave in datos:
            print(f"| {clave.replace('_', ' ')} | {datos[clave]} |")
PY
}

while true; do
  vuelta=$((vuelta + 1))
  echo "Pidiendo la carga a ${URL_SITIO}/__edge/catalogo (vuelta ${vuelta}) ..."
  codigo="$(curl -sS -o "$respuesta" -w '%{http_code}' --max-time 900 -X POST \
    -H "Authorization: Bearer ${RESPALDO_TOKEN}" "${URL_SITIO}/__edge/catalogo" || true)"
  case "$codigo" in
    200)
      decir_salida
      resumen
      echo "Carga del catálogo completa."
      exit 0
      ;;
    202)
      fallos=0
      decir_salida
      ;;
    409)
      echo "Ya hay otra llamada esperando la carga; vuelvo a preguntar."
      ;;
    401)
      echo "::error::El sitio rechazó el token (HTTP 401): RESPALDO_TOKEN del entorno no es el del Worker."
      exit 1
      ;;
    404)
      echo "::error::El sitio no tiene la ruta de carga (HTTP 404): hay que desplegar primero la versión que la trae."
      exit 1
      ;;
    *)
      fallos=$((fallos + 1))
      echo "::warning::Respuesta ${codigo:-sin respuesta} (${fallos}/${fallos_max} seguidas)."
      decir_salida
      if ((fallos >= fallos_max)); then
        resumen
        echo "::error::La carga del catálogo no avanza (HTTP ${codigo:-sin respuesta} ${fallos} veces seguidas)."
        exit 1
      fi
      ;;
  esac
  if ((SECONDS >= limite)); then
    resumen
    echo "::error::Se acabó el tiempo de espera y la carga no terminó. Lo ya cargado queda; volver a lanzar sigue donde quedó."
    exit 1
  fi
  sleep "$pausa_s"
done
