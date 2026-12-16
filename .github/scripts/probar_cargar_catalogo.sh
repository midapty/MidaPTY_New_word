#!/usr/bin/env bash
# Prueba .github/scripts/cargar_catalogo.sh contra un sitio falso (un servidor local que contesta, en orden, lo que
# cada caso le pide), sin Cloudflare: que espere mientras la carga sigue, que tolere un reinicio y que no insista
# cuando el token es malo o la versión desplegada no trae la ruta.
set -euo pipefail

cd "$(dirname "$0")"
SCRIPT="$PWD/cargar_catalogo.sh"
TOKEN="tttttttttttttttttttttttttttttttttttttttt"
tmp="$(mktemp -d)"
servidor_pid=""
trap '[[ -z "$servidor_pid" ]] || kill "$servidor_pid" 2>/dev/null || true; rm -rf "$tmp"' EXIT

cat >"$tmp/sitio_falso.py" <<'PY'
"""Sitio falso: POST /__edge/catalogo contesta, en orden, los códigos de respuestas.json (el último se repite)."""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

carpeta, token = sys.argv[1], sys.argv[2]
ESTADOS = {200: 'completo', 202: 'sigue', 409: 'en_curso', 500: 'fallo', 503: 'omitido'}


class Sitio(BaseHTTPRequestHandler):
    def do_POST(self):
        with open(f'{carpeta}/respuestas.json', encoding='utf-8') as archivo:
            respuestas = json.load(archivo)
        with open(f'{carpeta}/vueltas', 'a+', encoding='utf-8') as archivo:
            archivo.seek(0)
            vuelta = len(archivo.read())
            archivo.write('.')
        estado = respuestas[min(vuelta, len(respuestas) - 1)]
        if self.path != '/__edge/catalogo':
            estado = 404
        elif self.headers.get('Authorization') != f'Bearer {token}':
            estado = 401
        linea = 'CATALOGO %s %s' % (ESTADOS.get(estado, 'error'), json.dumps(
            {'estado': ESTADOS.get(estado, 'error'), 'avance': f'{vuelta}/3', 'resumen': {'creados': vuelta}}))
        cuerpo = json.dumps({'estado': ESTADOS.get(estado, 'fallo'), 'salida': f'· avance\n{linea}'}).encode()
        self.send_response(estado)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, *args):
        pass


HTTPServer(('127.0.0.1', int(sys.argv[3])), Sitio).serve_forever()
PY

puerto=$((20000 + RANDOM % 20000))
echo "[404]" >"$tmp/respuestas.json"
python3 "$tmp/sitio_falso.py" "$tmp" "$TOKEN" "$puerto" &
servidor_pid=$!
for _ in $(seq 1 50); do
  curl -s -o /dev/null -X POST "http://127.0.0.1:${puerto}/x" && break
  sleep 0.1
done

fallas=0
# caso <nombre> <código de salida esperado> <vueltas esperadas> <texto esperado> <respuestas JSON> [token]
caso() {
  local nombre="$1" esperado="$2" vueltas="$3" texto="$4" respuestas="$5" token="${6:-$TOKEN}" rc=0 hechas
  echo "$respuestas" >"$tmp/respuestas.json"
  rm -f "$tmp/vueltas"
  URL_SITIO="http://127.0.0.1:${puerto}" RESPALDO_TOKEN="$token" PAUSA_S=0 FALLOS_MAX=3 ESPERA_MINUTOS=1 \
    GITHUB_STEP_SUMMARY="$tmp/resumen.md" "$SCRIPT" >"$tmp/salida.log" 2>&1 || rc=$?
  hechas="$(wc -c <"$tmp/vueltas" | tr -d ' ')"
  if [[ "$rc" != "$esperado" || "$hechas" != "$vueltas" ]] || ! grep -q "$texto" "$tmp/salida.log"; then
    echo "✖ $nombre: salió con $rc tras $hechas llamadas (esperaba $esperado tras $vueltas y «$texto»)"
    sed 's/^/    /' "$tmp/salida.log"
    fallas=$((fallas + 1))
  else
    echo "✔ $nombre"
  fi
}

caso "completa a la primera" 0 1 "Carga del catálogo completa" '[200]'
caso "sigue en curso y luego termina" 0 4 "CATALOGO completo" '[202, 202, 409, 200]'
caso "un reinicio a media carga se tolera" 0 4 "Carga del catálogo completa" '[202, 503, 500, 200]'
caso "tres fallos seguidos detienen la espera" 1 3 "no avanza" '[500]'
caso "el token malo no se reintenta" 1 1 "rechazó el token" '[200]' "otro-token-que-no-es-el-del-sitio-0000000"
caso "sin la ruta desplegada no se reintenta" 1 1 "desplegar primero" '[404]'
grep -q "| creados |" "$tmp/resumen.md" || { echo "✖ el resumen de la ejecución no trae los conteos"; fallas=$((fallas + 1)); }

if ((fallas)); then
  echo "$fallas caso(s) fallaron"
  exit 1
fi
echo "cargar_catalogo.sh: todos los casos pasaron"
