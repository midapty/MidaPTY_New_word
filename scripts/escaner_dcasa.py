#!/usr/bin/env python3
"""Escáner «Cero D'CASA visible»: busca menciones de D'Casa / Baby Caleb que un cliente, una factura, un chat o un
agente podrían ver. Sale con 1 si encuentra alguna (así sirve de puerta en el CI) y con 0 si no hay ninguna.

Los identificadores técnicos (dcasa_*, dcasa.*, DCASA_*, website_dcasa, rutas /dcasa/, cabeceras X-Dcasa-*, clases
SociosDcasa…) NO cuentan: son el prefijo técnico, que se queda. Lo que no sea tan obvio se permite a propósito en
``scripts/escaner_permitidos.txt`` (ahí se explica el formato). Cada excepción lleva su motivo.

Uso: scripts/escaner_dcasa.py [RAIZ] [--resumen] [--ejecucion] [--permitidos ARCHIVO]
  RAIZ            carpeta a revisar (por defecto, la raíz del repositorio).
  --resumen       cuenta por carpeta en vez de listar cada línea.
  --ejecucion     solo lo que llega a un cliente o a un agente en ejecución: salta docs/, pruebas, CI, scripts y los
                  comentarios (la lista de «prohibido» de una prueba y la historia de un comentario no cuentan).
"""
import argparse
import collections
import fnmatch
import os
import re
import sys

EXT = {'.py', '.xml', '.json', '.csv', '.md', '.js', '.ts', '.mjs', '.scss', '.html', '.txt', '.env', '.jsonc',
       '.yml', '.yaml', '.sh', '.po', '.pot', '.mako', '.qweb', '.css'}
SKIP_DIRS = {'.git', 'node_modules', 'vendor', '.venv', 'fuentes', 'up media', 'capturas', 'img', 'historico'}
# En modo --ejecucion: carpetas y archivos que nunca llegan a un cliente.
SKIP_EJECUCION_DIRS = {'docs', 'tests', 'test', '.github', 'scripts'}
SKIP_EJECUCION_ARCHIVOS = ('test_*.py', '*.test.ts', '*.test.mjs', 'CLAUDE.md', 'README.md', '*.md')

# Nombres propios del negocio ajeno (visibles). Armado en pedazos: este archivo no debe contener el nombre completo.
_D = "d"
_T = "to"  # el nombre provisional anterior de la tienda («To» + «mmalo»): tampoco debe verse
PAT = re.compile(
    r"((?<![A-Za-z])" + _D + r"(?:\\?['’´`])?\s?casa(?!\w)|\b" + _D + r"casapty\b|\b" + _D + r"-casa\b"
    r"|baby\s?caleb|babycaleb|" + _T + r"mmalo)", re.I)
# Identificadores técnicos que se ignoran dentro de la línea.
TEC = re.compile(
    r"(dcasa_\w+|dcasa\.\w+|DCASA_\w+|website_dcasa\w*|/dcasa/?\w*|dcasa-\w+|X-Dcasa-[\w-]+"
    r"|\w*Dcasa\w*"
    r"|\bdcasa\b(?=[\"'\]\)\s:=,/.-]))", re.I)
# Rastros del molde que NO son un nombre propio pero que una persona ve: nombres de archivo que baja el cliente
# (``cotizacion-<molde>.pdf``), el nombre de un servidor MCP, la jerga de otro negocio en un menú. Se buscan en la línea
# ENTERA (sin quitar identificadores técnicos: ``cotizacion-dcasa.pdf`` parecería uno) y solo en modo ``--ejecucion``.
# Armado en pedazos para que este archivo no los lleve escritos de corrido.
_P = "dca" + "sa"
RASTROS = re.compile(
    r"((?:cotizacion|mi-cuarto|envios|brian|factura|comprobante)-" + _P + r"\b"
    r"|Zona de " + "Ata" + r"que"
    r"|camas y colchones)", re.I)
COMENTARIO = re.compile(r"^\s*(#|//|/\*|\*|<!--|-->)")


def error(mensaje):
    print(mensaje, file=sys.stderr)
    sys.exit(2)


def leer_permitidos(ruta, raiz):
    """Archivo, un permiso por línea: ``archivo: GLOB | motivo`` (el archivo entero), ``token: REGEX | motivo`` (un
    identificador técnico que se ignora en cualquier línea) o ``linea: GLOB :: REGEX | motivo`` (solo las líneas de
    ese archivo que casan). Líneas vacías y con «#» al inicio se saltan. Toda excepción debe llevar su motivo."""
    archivos, tokens, lineas = [], [], []
    if not ruta or not os.path.isfile(ruta):
        return archivos, tokens, lineas
    for n, crudo in enumerate(open(ruta, encoding='utf-8'), 1):
        linea = crudo.strip()
        if not linea or linea.startswith('#'):
            continue
        cuerpo, _, motivo = linea.partition('|')
        if not motivo.strip():
            error(f'{ruta}:{n}: falta el motivo después de «|»: {linea[:80]}')
        tipo, _, valor = cuerpo.partition(':')
        tipo, valor = tipo.strip(), valor.strip()
        if tipo == 'archivo':
            archivos.append(valor)
        elif tipo == 'token':
            tokens.append(re.compile(valor, re.I))
        elif tipo == 'linea':
            glob, _, regex = valor.partition('::')
            lineas.append((glob.strip(), re.compile(regex.strip(), re.I)))
        else:
            error(f'{ruta}:{n}: tipo desconocido «{tipo}» (archivo, token o linea)')
    return archivos, tokens, lineas


def main(argv=None):  # noqa: PLR0912, PLR0915
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    aqui = os.path.dirname(os.path.abspath(__file__))
    ap.add_argument('raiz', nargs='?', default=os.path.dirname(aqui))
    ap.add_argument('--resumen', action='store_true')
    ap.add_argument('--ejecucion', action='store_true')
    ap.add_argument('--permitidos', default=os.path.join(aqui, 'escaner_permitidos.txt'))
    a = ap.parse_args(argv)
    raiz = a.raiz
    archivos_ok, tokens_ok, lineas_ok = leer_permitidos(a.permitidos, raiz)
    hall = collections.defaultdict(list)
    for d, ds, fs in os.walk(raiz):
        ds[:] = [x for x in ds if x not in SKIP_DIRS and not (a.ejecucion and x in SKIP_EJECUCION_DIRS)]
        for f in fs:
            p = os.path.join(d, f)
            rel = os.path.relpath(p, raiz)
            if os.path.splitext(f)[1].lower() not in EXT:
                continue
            if a.ejecucion and any(fnmatch.fnmatch(f, g) for g in SKIP_EJECUCION_ARCHIVOS):
                continue
            if any(fnmatch.fnmatch(rel, g) for g in archivos_ok):
                continue
            try:
                txt = open(p, encoding='utf-8', errors='ignore').read()
            except OSError:
                continue
            reglas = [rx for g, rx in lineas_ok if fnmatch.fnmatch(rel, g)]
            en_docstring = False
            en_comentario_xml = False
            for i, linea in enumerate(txt.splitlines(), 1):
                if a.ejecucion and rel.endswith('.py'):
                    # Docstrings de módulo/función: «"""» abre y cierra; no cuentan en modo ejecución.
                    veces = linea.count('"""') + linea.count("'''")
                    if en_docstring or veces:
                        if veces % 2:
                            en_docstring = not en_docstring
                        if en_docstring or veces:
                            continue
                if a.ejecucion and rel.endswith(('.xml', '.html')):
                    # Comentario XML de varias líneas: todo lo de dentro, de «<!--» a «-->», no se ve en ejecución.
                    estaba = en_comentario_xml
                    if '<!--' in linea and '-->' not in linea.split('<!--', 1)[1]:
                        en_comentario_xml = True
                    elif en_comentario_xml and '-->' in linea:
                        en_comentario_xml = False
                    if estaba or en_comentario_xml:
                        continue
                if a.ejecucion and COMENTARIO.match(linea):
                    continue
                l2 = TEC.sub('', linea)
                for rx in tokens_ok:
                    l2 = rx.sub('', l2)
                if not PAT.search(l2) and not (a.ejecucion and RASTROS.search(linea)):
                    continue
                if any(rx.search(linea) for rx in reglas):
                    continue
                hall[rel].append((i, linea.strip()[:160]))
    total = sum(len(v) for v in hall.values())
    if a.resumen:
        por = collections.Counter()
        for p, v in hall.items():
            por['/'.join(p.split('/')[:2])] += len(v)
        for k, n in por.most_common(40):
            print(f'{n:5d}  {k}')
    else:
        for p, v in sorted(hall.items()):
            for i, linea in v:
                print(f'{p}:{i}: {linea}')
    print(f'\nTOTAL menciones visibles: {total} en {len(hall)} archivos', file=sys.stderr)
    return 1 if total else 0


if __name__ == '__main__':
    sys.exit(main())
