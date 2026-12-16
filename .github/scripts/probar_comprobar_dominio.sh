#!/usr/bin/env bash
# Prueba .github/scripts/comprobar_dominio.sh contra un Cloudflare falso (un servidor local), sin credenciales:
# el despliegue con dominio propio solo sigue si el token ve la zona y la zona está activa (docs/DOMINIO.md).
set -euo pipefail

cd "$(dirname "$0")"
SCRIPT="$PWD/comprobar_dominio.sh"
tmp="$(mktemp -d)"
servidor_pid=""
trap '[[ -z "$servidor_pid" ]] || kill "$servidor_pid" 2>/dev/null || true; rm -rf "$tmp"' EXIT

cat >"$tmp/cloudflare_falso.py" <<'PY'
"""Cloudflare falso: /zones y /zones/<id>/dns_records contestan lo que diga caso.json."""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

carpeta = sys.argv[1]


class Api(BaseHTTPRequestHandler):
    def do_GET(self):
        with open(f'{carpeta}/caso.json', encoding='utf-8') as archivo:
            caso = json.load(archivo)
        partes = urlsplit(self.path)
        nombre = parse_qs(partes.query).get('name', [''])[0]
        estado, resultado = 200, []
        if self.headers.get('Authorization') != 'Bearer token-de-prueba':
            estado = 401
        elif partes.path == '/zones':
            estado = caso.get('estado_zonas', 200)
            if nombre == caso.get('zona'):
                resultado = [{'id': 'z1', 'name': nombre, 'status': caso.get('estado', 'active')}]
        elif partes.path == '/zones/z1/dns_records':
            estado = caso.get('estado_dns', 200)
            resultado = caso.get('dns', {}).get(nombre, [])
        else:
            estado = 404
        cuerpo = json.dumps({'success': estado == 200, 'result': resultado if estado == 200 else None}).encode()
        self.send_response(estado)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, *args):
        pass


servidor = HTTPServer(('127.0.0.1', 0), Api)
with open(f'{carpeta}/puerto', 'w', encoding='utf-8') as archivo:
    archivo.write(str(servidor.server_port))
servidor.serve_forever()
PY

python3 "$tmp/cloudflare_falso.py" "$tmp" &
servidor_pid=$!
for _ in $(seq 1 50); do [[ -s "$tmp/puerto" ]] && break; sleep 0.1; done
API="http://127.0.0.1:$(cat "$tmp/puerto")"

fallos=0
# caso <descripción> <salida esperada> <dominio> <caso JSON> <texto que debe salir> [token]
caso() {
  printf '%s' "$4" >"$tmp/caso.json"
  local rc=0
  DOMINIO_PROPIO="$3" CLOUDFLARE_API_TOKEN="${6:-token-de-prueba}" CLOUDFLARE_ACCOUNT_ID=cuenta CF_API="$API" \
    "$SCRIPT" >"$tmp/salida" 2>&1 || rc=$?
  if [[ "$rc" != "$2" ]] || ! grep -q "$5" "$tmp/salida"; then
    echo "✖ $1: salió $rc (se esperaba $2) o falta «$5»"; sed 's/^/    /' "$tmp/salida"; fallos=$((fallos + 1))
  else
    echo "✔ $1"
  fi
}

caso "sin dominio no hace nada" 0 "" '{}' "sigue solo en su dirección workers.dev"
caso "zona activa: se puede desplegar" 0 midapty.com '{"zona":"midapty.com"}' "listo para conectar: midapty.com y www.midapty.com"
caso "zona pendiente: no se despliega" 1 midapty.com '{"zona":"midapty.com","estado":"pending"}' "no «active»"
caso "el token no ve la zona: no se despliega" 1 midapty.com '{"zona":"otra.com"}' "no ve ninguna zona"
caso "el token no puede leer zonas: no se despliega" 1 midapty.com '{"zona":"midapty.com","estado_zonas":403}' "no puede leer zonas"
caso "token malo: no se despliega" 1 midapty.com '{"zona":"midapty.com"}' "respondió 401" otro-token
caso "un subdominio vive en la zona de su padre" 0 tienda.midapty.com '{"zona":"midapty.com"}' "Zona «midapty.com» activa"
caso "con DNS previo avisa y sigue" 0 midapty.com \
  '{"zona":"midapty.com","dns":{"www.midapty.com":[{"type":"CNAME","content":"otro.example"}]}}' \
  "::warning::www.midapty.com ya tiene DNS (CNAME → otro.example)"
caso "sin permiso de DNS sigue igual" 0 midapty.com '{"zona":"midapty.com","estado_dns":403}' "se salta el aviso"
caso "con https:// se rechaza" 1 "https://midapty.com" '{}' "no es un dominio propio"
caso "con www. se rechaza" 1 "www.midapty.com" '{}' "no es un dominio propio"
caso "workers.dev no es dominio propio" 1 "midapty.midapty.workers.dev" '{}' "no es un dominio propio"
caso "mayúsculas o barra se rechazan" 1 "MidaPTY.com/" '{}' "no es un dominio propio"

if [[ "$fallos" -gt 0 ]]; then
  echo "::error::${fallos} caso(s) de comprobar_dominio.sh fallaron."
  exit 1
fi
echo "comprobar_dominio.sh: todos los casos pasan."
