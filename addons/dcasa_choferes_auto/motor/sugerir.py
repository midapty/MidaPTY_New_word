"""Quién se lleva cada entrega: la sugerencia, en Python puro y sin base de datos (``wizard/sugerir.py`` la usa).

La regla es corta y se puede explicar en una frase, para que quien asigna entienda por qué le salió ese chofer:

1. Las entregas se reparten de la más cercana a la más lejana (y la misma zona junta).
2. Para cada una se miran solo los choferes activos que todavía caben (si hay tope de pedidos a la vez).
3. Se prefiere al chofer que **cubre esa zona** (la anotó en su ficha). Si nadie la cubre, entran todos.
4. Entre ellos se prefiere al que **ya va por esa zona** (misma ruta), siempre que no lleve más de un pedido de más
   que el que menos lleva; si no, gana **el que menos lleva**. El empate lo rompe el orden de la ficha.

Nada aquí inventa un criterio de dinero ni de distancia: solo usa lo que ya está en la ficha del chofer y en la entrega.
"""

import unicodedata

# Cuántos pedidos de más puede llevar un chofer para que se prefiera «ya va por esa zona» sobre «el que menos lleva».
HOLGURA_DE_RUTA = 1

MOTIVO_ZONA = 'zona'
MOTIVO_RUTA = 'ruta'
MOTIVO_CARGA = 'carga'
MOTIVOS = {
    MOTIVO_ZONA: 'Cubre esa zona',
    MOTIVO_RUTA: 'Ya va por esa zona',
    MOTIVO_CARGA: 'Es quien lleva menos',
}
SIN_CUPO = 'sin_cupo'
SIN_CHOFERES = 'sin_choferes'
NO_SE_ASIGNO = {
    SIN_CUPO: 'Todos los choferes ya llevan lo máximo que pueden llevar.',
    SIN_CHOFERES: 'No hay choferes activos.',
}


def normal(texto):
    """Minúsculas, sin tildes y con los espacios en uno: «La  Chorrera» y «la chorrera» son lo mismo."""
    sin_tildes = unicodedata.normalize('NFKD', texto or '').encode('ascii', 'ignore').decode()
    return ' '.join(sin_tildes.lower().split())


def terminos(zonas):
    """Las zonas que cubre un chofer, ya limpias: ``'La Chorrera, Arraiján'`` → ``['la chorrera', 'arraijan']``."""
    crudos = (zonas or '').replace(';', ',').replace('\n', ',').split(',')
    return [t for t in (normal(c) for c in crudos) if t]


def cubre(zonas, zona_entrega):
    """¿Alguna de las zonas del chofer aparece en la zona de la entrega («Barrio Colón, La Chorrera»)?"""
    destino = normal(zona_entrega)
    return bool(destino) and any(t in destino for t in terminos(zonas))


def _clave_de_zona(zona):
    return normal(zona)


def sugerir(entregas, choferes, holgura=HOLGURA_DE_RUTA):
    """Reparte ``entregas`` entre ``choferes``.

    ``entregas``: ``[{'id', 'zona', 'km'}]`` (lo que va primero se reparte primero: se ordenan aquí por km y zona).
    ``choferes``: ``[{'id', 'zonas', 'carga', 'tope'}]`` con ``tope`` 0 = sin tope; el orden de la lista desempata.
    Devuelve ``(asignadas, sin_asignar)``: ``[{'entrega', 'chofer', 'motivo'}]`` y ``[{'entrega', 'razon'}]``.
    No cambia lo que recibe.
    """
    orden = {chofer['id']: n for n, chofer in enumerate(choferes)}
    carga = {chofer['id']: int(chofer.get('carga') or 0) for chofer in choferes}
    zonas_de = {chofer['id']: set() for chofer in choferes}
    asignadas, sin_asignar = [], []
    # El que no tiene km conocido va al final (como en la lista del chofer).
    ordenadas = sorted(
        entregas,
        key=lambda e: (e.get('km') in (None, 0, 0.0), e.get('km') or 0.0, _clave_de_zona(e.get('zona')), e['id']),
    )
    if not choferes:
        return [], [{'entrega': e['id'], 'razon': SIN_CHOFERES} for e in ordenadas]
    for entrega in ordenadas:
        zona = _clave_de_zona(entrega.get('zona'))
        con_cupo = [c for c in choferes if not c.get('tope') or carga[c['id']] < c['tope']]
        if not con_cupo:
            sin_asignar.append({'entrega': entrega['id'], 'razon': SIN_CUPO})
            continue
        cubren = [c for c in con_cupo if cubre(c.get('zonas'), entrega.get('zona'))]
        candidatos = cubren or con_cupo
        menos = min(carga[c['id']] for c in candidatos)

        def puntaje(chofer, menos=menos, zona=zona):
            va_por_ahi = bool(zona) and zona in zonas_de[chofer['id']]
            ruta = va_por_ahi and carga[chofer['id']] <= menos + holgura
            return (not ruta, carga[chofer['id']], orden[chofer['id']])

        elegido = min(candidatos, key=puntaje)
        if bool(zona) and zona in zonas_de[elegido['id']] and carga[elegido['id']] <= menos + holgura:
            motivo = MOTIVO_RUTA
        elif cubren:
            motivo = MOTIVO_ZONA
        else:
            motivo = MOTIVO_CARGA
        carga[elegido['id']] += 1
        if zona:
            zonas_de[elegido['id']].add(zona)
        asignadas.append({'entrega': entrega['id'], 'chofer': elegido['id'], 'motivo': motivo})
    return asignadas, sin_asignar
