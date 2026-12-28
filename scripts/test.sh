#!/usr/bin/env bash
# Instala los módulos de Tommalo en una base limpia y corre sus tests.
# Uso: scripts/test.sh [modulo1,modulo2]   (por defecto: todos los de addons/)
# Variables: DB_HOST DB_PORT DB_USER DB_PASSWORD DB_NAME HTTP_PORT PYTHON LIMIT_MEMORY_HARD
#            ODOO_DIR (Odoo a usar; por defecto vendor/odoo)  TEST_TAGS (p. ej. /website_dcasa:TestContratoVisual)
#            PARTE=«i/n» (solo corre las pruebas de la parte i de n: se instala TODO igual, pero cada parte prueba
#            sus módulos; el reparto es por cantidad de pruebas, las de navegador pesan PESO_NAVEGADOR veces (6), y sale de
#            los archivos, sin lista a mano)
#            SIN_AVANCE_MINUTOS (por defecto 45: si el registro no crece en ese tiempo se vuelcan las pilas de los hilos
#            y se corta; 0 lo apaga)  PROGRESO_MINUTOS (por defecto 10: cada cuánto se escribe «progreso», 0 lo apaga)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
DB_NAME="${DB_NAME:-dcasa_test}"
DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-5432}"
DB_USER="${DB_USER:-odoo}"
DB_PASSWORD="${DB_PASSWORD:-odoo}"
HTTP_PORT="${HTTP_PORT:-8169}"
LOG="${LOG:-$ROOT/.test.log}"
ODOO_DIR="${ODOO_DIR:-$ROOT/vendor/odoo}"
# Odoo le pone al proceso un tope de memoria VIRTUAL (limit_memory_hard, 2.5 GB de fábrica) pensado para un servidor que
# atiende peticiones. Toda la suite corre en UN proceso: con ~7,900 pruebas llegó al tope y una plantilla dio MemoryError al
# compilarse (corrida 47285287826, 2026-12-04). 0 = sin tope en las pruebas; producción conserva el suyo (docker/entrypoint.sh).
LIMIT_MEMORY_HARD="${LIMIT_MEMORY_HARD:-0}"

if [[ $# -gt 0 ]]; then
  MODULES="$1"
else
  MODULES="$(find "$ROOT/addons" -mindepth 2 -maxdepth 2 -name __manifest__.py -printf '%h\n' | xargs -n1 basename | sort | paste -sd, -)"
fi
# Reparto en partes (CI: dos trabajos en paralelo; una sola corrida pasaba de las 2 h 30 min). Cada parte INSTALA todos los
# módulos (las pruebas de un módulo necesitan a los demás) y solo PRUEBA los suyos. El peso de un módulo es su cantidad de
# «def test_»; el más pesado va a la parte con menos peso (determinista).
MODULOS_A_PROBAR="$MODULES"
if [[ -n "${PARTE:-}" && $# -eq 0 && -z "${TEST_TAGS:-}" ]]; then
  MODULOS_A_PROBAR="$("$PYTHON" - "$ROOT/addons" "$PARTE" "$MODULES" <<'PY'
import os
import re
import sys
from pathlib import Path

raiz, parte, modulos = Path(sys.argv[1]), sys.argv[2], sys.argv[3].split(',')
indice, total = (int(n) for n in parte.split('/'))
assert 1 <= indice <= total, parte
# Los módulos AISLADOS (la prueba punta a punta de cuadre tarda más de 1 h al final de una corrida larga, y 4 min en una base
# recién instalada) van solos en la ÚLTIMA parte; el resto se reparte en las demás.
aislados = [m for m in os.environ.get('AISLADOS', 'dcasa_cuadre').split(',') if m in modulos]
if total > 1 and aislados:
    if indice == total:
        print(','.join(sorted(aislados)))
        print('Parte %s: solo los módulos aislados %s' % (parte, ','.join(aislados)), file=sys.stderr)
        raise SystemExit(0)
    modulos = [m for m in modulos if m not in aislados]
    total -= 1
# Una prueba que abre el navegador (Chrome) tarda varias veces lo que una normal: con el mismo peso para todas, la parte 1
# juntó casi todas las de navegador y pasó de las 2 h mientras la 2 tardaba 1 h 10 min (corrida 52190508422, 2026-12-27).
CON_NAVEGADOR = re.compile(r'browser_js\(|start_tour\(|ChromeMovilCase|ChromeCase')
PESO_NAVEGADOR = int(os.environ.get('PESO_NAVEGADOR', '6'))


def peso_del_archivo(f):
    texto = f.read_text(encoding='utf-8', errors='replace')
    pruebas = len(re.findall(r'^\s*(?:async )?def test_', texto, re.M))
    return pruebas * (PESO_NAVEGADOR if CON_NAVEGADOR.search(texto) else 1)


peso = {m: sum(peso_del_archivo(f) for f in (raiz / m / 'tests').rglob('*.py')) for m in modulos}
carga, reparto = [0] * total, {n: [] for n in range(total)}
for m in sorted(modulos, key=lambda m: (-peso[m], m)):
    menor = min(range(total), key=lambda n: (carga[n], n))
    carga[menor] += peso[m]
    reparto[menor].append(m)
print(','.join(sorted(reparto[indice - 1])))
print('Parte %s: peso %d en %d módulos (las otras partes: %s)' % (
    parte, carga[indice - 1], len(reparto[indice - 1]), ', '.join(str(c) for n, c in enumerate(carga) if n != indice - 1)),
    file=sys.stderr)
PY
)"
fi
# La etiqueta «/módulo» de Odoo se confunde con la ruta de un archivo .py cuando el nombre termina en «?py» (su expresión
# regular deja el punto de «.py» sin escapar): con «/dcasa_pago_yappy» NO corre ninguna prueba y nadie se entera. Para esos
# módulos se usa la etiqueta simple «módulo» (Odoo también etiqueta cada prueba con el nombre de su módulo).
TEST_TAGS="${TEST_TAGS:-$(tr ',' '\n' <<<"$MODULOS_A_PROBAR" | awk '{ print ($0 ~ /..py$/ ? $0 : "/" $0) }' | paste -sd, -)}"

export PGPASSWORD="$DB_PASSWORD"
dropdb --if-exists -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" "$DB_NAME"

# Vigilante: una prueba colgada deja a Odoo callado hasta que alguien cancela el CI (corrida 49611277350: 25 min sin una línea).
# Cada PROGRESO_MINUTOS escribe cuántas pruebas van y cuál es la última (a la salida del trabajo, no al registro de Odoo); si el
# registro no crece en SIN_AVANCE_MINUTOS vuelca la pila de cada hilo de Odoo (SIGQUIT: queda en el registro y se ve dónde se
# colgó) y lo corta, para que el CI falle con la causa a la vista en vez de gastar horas.
vigilar() {
  local sin_avance="${SIN_AVANCE_MINUTOS:-45}" cada="${PROGRESO_MINUTOS:-10}" inicio ultimo_aviso pid
  inicio=$(date +%s); ultimo_aviso=$inicio
  while sleep 30; do
    [[ -f "$LOG" ]] || continue
    local ahora quieto
    ahora=$(date +%s); quieto=$(( ahora - $(stat -c %Y "$LOG") ))
    if (( cada > 0 && ahora - ultimo_aviso >= cada * 60 )); then
      ultimo_aviso=$ahora
      echo "▶ Progreso (+$(( (ahora - inicio) / 60 )) min): $(grep -c ': Starting ' "$LOG" || true) pruebas iniciadas; última:" \
           "$(grep ': Starting ' "$LOG" | tail -n 1 | sed -E 's/.*: Starting ([^ ]+).*/\1/' || true)"
    fi
    if (( sin_avance > 0 && quieto >= sin_avance * 60 )); then
      echo "✖ Sin una línea nueva en el registro hace $(( quieto / 60 )) min: se vuelcan las pilas de Odoo y se corta."
      pid="$(pgrep -f "odoo-bin.*-d $DB_NAME( |$)" | head -n 1 || true)"
      if [[ -n "$pid" ]]; then
        kill -QUIT "$pid" 2>/dev/null || true; sleep 15
        grep -A60 'Thread: ' "$LOG" | tail -n 200 || true   # las pilas, también a la salida del trabajo
        kill -TERM "$pid" 2>/dev/null || true; sleep 20; kill -KILL "$pid" 2>/dev/null || true
      fi
      return 0
    fi
  done
}

echo "▶ Instalando y probando: $MODULES"
if [[ "$MODULOS_A_PROBAR" != "$MODULES" ]]; then echo "▶ Esta parte (${PARTE}) prueba: $MODULOS_A_PROBAR"; fi
rm -f "$LOG"
vigilar &
VIGILANTE=$!
trap 'kill "$VIGILANTE" 2>/dev/null || true' EXIT
set +e
"$PYTHON" "$ODOO_DIR/odoo-bin" \
  --addons-path="$ODOO_DIR/addons,$ODOO_DIR/odoo/addons,$ROOT/addons" \
  --db_host="$DB_HOST" --db_port="$DB_PORT" --db_user="$DB_USER" --db_password="$DB_PASSWORD" \
  -d "$DB_NAME" -i "$MODULES" \
  --test-enable --test-tags="$TEST_TAGS" \
  --stop-after-init --log-level=test --http-port="$HTTP_PORT" \
  --limit-memory-hard="$LIMIT_MEMORY_HARD" \
  2>&1 | tee "$LOG"
rc=${PIPESTATUS[0]}
set -e

# odoo-bin no siempre devuelve != 0 ante un test fallido: se revisa el log.
if [[ $rc -ne 0 ]] || grep -qE '^[0-9-]+ [0-9:,]+ [0-9]+ (ERROR|CRITICAL) ' "$LOG"; then
  echo "✖ Fallaron la instalación o los tests. Detalle:"
  grep -E ' (ERROR|CRITICAL) ' "$LOG" | head -50 || true
  exit 1
fi
echo "✔ Tests OK ($MODULES)"
