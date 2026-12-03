"""Detalle de los hechos que quedan en FUERA DE CUADRANTE, para revisarlos uno por uno con la usuaria.
Por cada uno: origen (911 o CeA), cuadrante más cercano y distancia, barrio del KML, calles más cercanas (OSM),
recurso y relato.

Uso (desde scripts/):
  python fuera_detalle.py "C:/ruta/Tabla general.csv" "C:/ruta/Tabla 911.csv"
"""
import csv
import json
import math
import os
import sys

import mensaje_whatsapp as mw

csv.field_size_limit(10**9)


def _dist(lon, lat, anillo):
    """Metros del punto al anillo (0 si está dentro)."""
    if mw._dentro(lon, lat, anillo):
        return 0
    mx, my = 111320 * math.cos(math.radians(lat)), 110540
    mejor = None
    for (x1, y1), (x2, y2) in zip(anillo, anillo[1:] + anillo[:1]):
        ax, ay, bx, by = (x1 - lon) * mx, (y1 - lat) * my, (x2 - lon) * mx, (y2 - lat) * my
        L = (bx - ax) ** 2 + (by - ay) ** 2
        t = max(0, min(1, -(ax * (bx - ax) + ay * (by - ay)) / L)) if L else 0
        d = math.hypot(ax + t * (bx - ax), ay + t * (by - ay))
        mejor = d if mejor is None else min(mejor, d)
    return mejor


def _cercanos(lon, lat, poligonos, n):
    mejor = {}
    for e, a in poligonos:
        d = _dist(lon, lat, a)
        if e not in mejor or d < mejor[e]:
            mejor[e] = d
    return sorted(mejor.items(), key=lambda x: x[1])[:n]


def _calles(lon, lat, calles, n=3):
    mx, my = 111320 * math.cos(math.radians(lat)), 110540
    mejor = {}
    for nombre, pts in calles:
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            ax, ay, bx, by = (x1 - lon) * mx, (y1 - lat) * my, (x2 - lon) * mx, (y2 - lat) * my
            if min(abs(ax), abs(bx)) > 400 or min(abs(ay), abs(by)) > 400:
                continue
            L = (bx - ax) ** 2 + (by - ay) ** 2
            t = max(0, min(1, -(ax * (bx - ax) + ay * (by - ay)) / L)) if L else 0
            d = math.hypot(ax + t * (bx - ax), ay + t * (by - ay))
            if nombre not in mejor or d < mejor[nombre]:
                mejor[nombre] = d
    return sorted(mejor.items(), key=lambda x: x[1])[:n]


def main():
    general, t911 = sys.argv[1], sys.argv[2]
    filas = mw.leer_tabla(general)
    ids911 = {r['Suceso ID'].strip() for r in csv.DictReader(open(t911, encoding='utf-8-sig'), delimiter=';')}
    zonas = json.load(open(os.path.join(mw.BASE, 'catalogo', 'zonas_mensaje.json'), encoding='utf-8'))
    cuadrantes, barrios = mw._cargar_kml()
    osm = json.load(open(os.path.join(mw.BASE, 'fuentes', 'calles_osm_cordoba.json'), encoding='utf-8'))
    calles = [(w['tags']['name'], [(p['lon'], p['lat']) for p in w['geometry']])
              for w in osm['elements'] if w.get('tags', {}).get('name') and w.get('geometry')]
    for r in filas:
        if mw.zona_de(r, zonas) != mw.FUERA:
            continue
        sid = r['Suceso ID'].strip()
        print(f"\n{sid} {'911' if sid in ids911 else 'CEA'} {r['Fecha Creacion'][:14]} | cuad='{r['Cuadricula']}' "
              f"com='{r['Comisaria']}' '{r['Comuna']}' | {r['Tipo y Subtipo']} | res='{r['Resultado']}' | rec='{r['Recurso'].strip()}'")
        try:
            lat, lon = float(r['Latitud']), float(r['Longitud'])
        except ValueError:
            print('   sin coordenada')
        else:
            q = _cercanos(lon, lat, cuadrantes, 1)[0]
            b = _cercanos(lon, lat, barrios, 2)
            c = _calles(lon, lat, calles)
            print(f"   C{q[0]} a {q[1]:.0f} m | barrio {[f'{e} {d:.0f}m' for e, d in b]} | calles {[f'{e} {d:.0f}m' for e, d in c]}")
        print('    ' + r['Relato'].replace('\n', ' ')[:900])


if __name__ == '__main__':
    main()
