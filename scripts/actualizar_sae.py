"""Actualiza la base SAE histórica sumándole las "Tabla de Incidentes" exportadas del SAE.

Uso (desde scripts/):
    python actualizar_sae.py                       (histórica más nueva de fuentes/ + todas las Tabla de Incidentes de Descargas)
    python actualizar_sae.py --base RUTA --tablas "C:/.../Tabla de Incidentes*.csv" --salida RUTA

- No modifica la histórica: escribe un CSV nuevo en fuentes/ ("SAE - SAE (n+1).csv"), que pasa a ser el que usan los informes.
- Formato de salida = el de la histórica (mismas columnas, mismo orden, fechas d/m/aaaa h:mm:ss, lat.long armado).
  Al final se agregan columnas que solo traen las tablas nuevas (Medio de origen, tiempos por etapa) y "Archivo origen".
- Columnas renombradas por el SAE en nov. 2026: Barrio → Cuadricula, Cuadrante → Comisaria, Distrito → Comuna,
  Detenidos Totales → aprehendidos totales.
- Duplicados por Suceso ID: gana la fila del archivo exportado más tarde (trae el cierre más actualizado).
  Los sucesos que ya están en la histórica no se tocan.
- Imprime la cobertura por día (cantidad y franjas M/T/N) para ver qué días quedaron incompletos.
"""
import argparse
import csv
import datetime as dt
import glob
import os
import re
import sys
from collections import defaultdict

csv.field_size_limit(10**9)
BASE = os.path.dirname(os.path.abspath(__file__))
FUENTES = os.path.join(BASE, '..', 'fuentes')
DESCARGAS = os.path.join(os.path.expanduser('~'), 'Downloads')

RENOMBRES = {'Barrio': 'Cuadricula', 'Cuadrante': 'Comisaria', 'Distrito': 'Comuna',
             'Detenidos Totales': 'aprehendidos totales'}
EXTRA = ['Medio de origen', 'Tiempo creación - derivación', 'Tiempo Derivación - Despacho',
         'Tiempo Despacho - Asignación', 'Tiempo Asignación - Arribo', 'Archivo origen']


def fix(s):
    """La histórica trae el encabezado con doble codificación ('CreaciÃ³n'); se compara corregido."""
    for cod in ('cp1252', 'latin1'):
        try:
            return s.encode(cod).decode('utf-8')
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return s


def norm(s):
    return fix(s).replace('\xa0', ' ').strip()


def fecha(s):
    m = re.match(r'\s*(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})\s+(\d{1,2}):(\d{2})(?::(\d{2}))?', s or '')
    if not m:
        return None
    d, mo, y, h, mi, se = m.groups()
    y = int(y) + (2000 if len(y) == 2 else 0)
    return dt.datetime(y, int(mo), int(d), int(h), int(mi), int(se or 0))


def fmt(d):
    return f'{d.day}/{d.month}/{d.year} {d.hour}:{d.minute:02d}:{d.second:02d}' if d else ''


def segundos(t):
    m = re.match(r'\s*(\d+):(\d{2}):(\d{2})', t or '')
    return int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) if m else None


def leer_tabla(path):
    t = open(path, 'rb').read().decode('utf-8-sig')
    sep = ';' if t[:3000].count(';') > t[:3000].count(',') else ','
    rows = list(csv.reader(t.splitlines(), delimiter=sep))
    h = [RENOMBRES.get(c.strip(), c.strip()) for c in rows[0]]
    return [dict(zip(h, r)) for r in rows[1:] if r and r[0].strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', help='SAE histórica (por defecto la "SAE - SAE (n).csv" más nueva de fuentes/)')
    ap.add_argument('--tablas', default=os.path.join(DESCARGAS, 'Tabla de Incidentes*.csv'))
    ap.add_argument('--salida')
    a = ap.parse_args()

    base = a.base or max(glob.glob(os.path.join(FUENTES, 'SAE - SAE (*).csv')), key=os.path.getmtime)
    if not a.salida:
        n = max(int(re.search(r'\((\d+)\)', p)[1]) for p in glob.glob(os.path.join(FUENTES, 'SAE - SAE (*).csv')))
        a.salida = os.path.join(FUENTES, f'SAE - SAE ({n + 1}).csv')

    # --- histórica, tal cual ---
    with open(base, encoding='utf-8', newline='') as f:
        r = csv.reader(f)
        head = next(r)
        hist = list(r)
    cols = [norm(c) for c in head]
    ids_hist = {x[0].strip() for x in hist if x}
    fc_i = cols.index('Fecha Creacion')
    ult_hist = max(fecha(x[fc_i]) for x in hist if len(x) > fc_i and fecha(x[fc_i]))

    # --- tablas diarias: la exportada más tarde gana ---
    nuevos = {}
    archivos = sorted(glob.glob(a.tablas), key=os.path.getmtime)
    for p in archivos:
        for row in leer_tabla(p):
            sid = row['Suceso ID'].strip()
            if sid in ids_hist:
                continue
            row['Archivo origen'] = os.path.basename(p)
            nuevos[sid] = row

    salida = []
    for sid, row in nuevos.items():
        fc = fecha(row.get('Fecha Creacion'))
        if not fc:
            continue
        o = {c: (row.get(c) or '').strip() for c in cols}
        o['Suceso ID'] = sid
        o['Fecha Creacion'] = fmt(fc)
        o['Fecha Despacho'] = fmt(fecha(row.get('Fecha Despacho')))
        o['Fecha Arribo'] = fmt(fecha(row.get('Fecha Arribo')))
        o['Tiempo de respuesta'] = (row.get('Tiempo de respuesta') or '').strip()
        try:
            lat, lon = float(row['Latitud']), float(row['Longitud'])
            o['lat.long'] = f'{lat:.6f},{lon:.6f}'
        except (ValueError, KeyError):
            o['lat.long'] = ''
        o['solo.hora'] = f'{fc.hour:2d}'
        o['BARRIO'] = re.sub(r'^C\s*\d+\s*-\s*', '', o['Cuadricula']).strip()
        s = segundos(o['Tiempo Creación-Despacho'])
        o['Creacion-Arribo_segundos'] = f'{s},00' if s is not None else ''
        num = lambda c: int(float((o.get(c) or '0').replace(',', '.') or 0))
        o['total aprehendidos por genero'] = 'OK' if num('masculinos aprehendidos') + num('femeninas aprehendidas') == num('aprehendidos totales') else '!!!'
        fila = [o[c] for c in cols] + [(row.get(c) or '').strip() for c in EXTRA]
        salida.append((fc, int(sid) if sid.isdigit() else 0, fila))
    salida.sort(key=lambda z: (z[0], z[1]))

    with open(a.salida, 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f, lineterminator='\r\n')
        w.writerow(head + EXTRA)
        for x in hist:
            w.writerow(x + [''] * len(EXTRA))
        for _, _, fila in salida:
            w.writerow(fila)

    print(f'Histórica: {os.path.basename(base)} · {len(hist)} filas · último suceso {ult_hist:%d/%m/%Y %H:%M}')
    print(f'Tablas leídas: {len(archivos)} · sucesos nuevos agregados: {len(salida)}')
    print(f'Salida: {os.path.abspath(a.salida)} · {len(hist) + len(salida)} filas')
    dias = defaultdict(list)
    for fc, _, _ in salida:
        dias[fc.date()].append(fc)
    if dias:
        print('\nCobertura de lo agregado (M = 07-15 Hs, T = 15-19 Hs, N = 19-07 Hs):')
        d, fin = min(dias), max(dias)
        while d <= fin:
            v = dias.get(d, [])
            fr = ('M' if any(7 <= x.hour < 15 for x in v) else '-') + ('T' if any(15 <= x.hour < 19 for x in v) else '-') \
                + ('N' if any(x.hour >= 19 or x.hour < 7 for x in v) else '-')
            print(f'  {d:%d/%m/%Y} {len(v):4d}  {fr}{"  completo" if fr == "MTN" and min(v).hour == 0 and max(v).hour == 23 else ""}')
            d += dt.timedelta(days=1)


if __name__ == '__main__':
    main()
