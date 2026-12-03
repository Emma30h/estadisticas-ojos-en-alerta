"""Tres placas 9:16 para celular (1440x2560) de una zona: ingresos, resultados y mapa de calor.

Uso (desde scripts/):
    python placas_zona.py NORTE 2026-11-19 2026-12-02
    python placas_zona.py ESTE 2026-11-19 2026-12-02 --tabla "C:/.../Tabla de Incidentes (65).csv"
    python placas_zona.py NORTE 2026-11-19 2026-12-02 --motos 123,456 --autos 789 --bicis 111

Zonas (catalogo/zonas_mensaje.json): NORTE, ESTE, SUR, CENTRO/OESTE.
- Período: DESDE y HASTA inclusive. Se parte en semanas de 7 días desde DESDE (si sobran días, el último
  bloque queda más corto). Promedio semanal = total / días * 7.
- Zona de cada hecho: mismo criterio que los mensajes de WhatsApp (mensaje_whatsapp.zona_de): barrio del sistema,
  Comuna, ubicaciones manuales o coordenada. Los fuera de cuadrante no entran.
- Barrios con nombre oficial (catálogo); DJP 24 se muestra como "24 bis".
- Secuestros: la columna "vehículos secuestrados" no distingue motos de autos. El script clasifica leyendo el
  relato (moto / bicicleta / vehículo) y deja todo en "Archivos para editar/revision.txt" para controlar.
  Si alguno está mal, se corrige con --motos / --autos / --bicis / --no-contar (listas de Suceso ID).
- Salida: Desktop/Direccion Monitoreo Cordobeses en Alerta/Hechos Zona X DD-MM al DD-MM-AAAA/
  con las 3 PNG a la vista y los HTML, el logo y revision.txt en "Archivos para editar".
- Necesita internet (mapa de OpenFreeMap y MapLibre) y Chrome o Edge.
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict

import mensaje_whatsapp as m

BASE = m.BASE
CAT = os.path.join(BASE, 'catalogo')
SCRIPTS = os.path.dirname(os.path.abspath(__file__))
DESCARGAS = os.path.join(os.path.expanduser('~'), 'Downloads')
ESCRITORIO = os.path.join(os.path.expanduser('~'), 'Desktop', 'Direccion Monitoreo Cordobeses en Alerta')
CHROME = [r'C:\Program Files\Google\Chrome\Application\chrome.exe',
          r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe']
MED = ['WHATSAPP', '911', 'RADIO', 'VIDEO VIGILANCIA']
ACC = {'alteracion': 'alteración', 'publico': 'público', 'automovil': 'automóvil', 'motovehiculo': 'motovehículo',
       'transito': 'tránsito', 'limpiavridos': 'limpiavidrios', 'via': 'vía', 'vehiculo': 'vehículo',
       'vehiculos': 'vehículos', 'exoticos': 'exóticos', 'electrica': 'eléctrica', 'genero': 'género',
       'agresion': 'agresión', 'policia': 'policía'}


def n(x):
    """Formato es-AR: miles con punto, decimales con coma (1 decimal solo si hace falta)."""
    s = f'{x:,.1f}' if isinstance(x, float) and round(x, 1) != int(x) else f'{int(round(x)):,}'
    return s.replace(',', 'X').replace('.', ',').replace('X', '.')


def num(r, c):
    try:
        return int(float((r.get(c) or '0').replace(',', '.') or 0))
    except ValueError:
        return 0


def tipif(t):
    mm = re.match(r'^(.*?)\s*\(([^()]*)\)\s*$', t.strip())
    a, b = (mm.group(1), mm.group(2)) if mm else (t, '')
    cap = lambda s: ' '.join(ACC.get(w, w) for w in s.strip().lower().split()).capitalize()
    if a.upper().startswith('CONSTATADORES'):
        return cap(b).replace('Cuida-coches', 'Cuidacoches') if b else 'Cuidacoches'
    if not b or b.strip().upper() == a.strip().upper():
        return cap(a)
    return f'{cap(a)} · {cap(b)}'


def clasificar_vehiculo(r):
    t = re.sub(r'\s+', ' ', (r['Relato'] + ' ' + r['Tipo y Subtipo']).upper())
    if re.search(r'BICICLETA', t) and not re.search(r'MOTO', t):
        return 'bici'
    if re.search(r'MOTOCICLETA|MOTOVEH|CICLOMOTOR|\bMOTO\b|CUATRICICLO', t):
        return 'moto'
    return 'auto'


def ids(s):
    return {x.strip() for x in (s or '').split(',') if x.strip()}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('zona')
    ap.add_argument('desde', type=dt.date.fromisoformat)
    ap.add_argument('hasta', type=dt.date.fromisoformat)
    ap.add_argument('--tabla', help='Tabla de Incidentes (por defecto la más nueva de Descargas)')
    ap.add_argument('--salida')
    ap.add_argument('--motos', default='')
    ap.add_argument('--autos', default='')
    ap.add_argument('--bicis', default='')
    ap.add_argument('--no-contar', default='', help='Suceso ID que no cuentan como vehículo secuestrado')
    ap.add_argument('--sin-imagenes', action='store_true', help='solo datos y HTML, sin capturar las PNG')
    a = ap.parse_args()

    zonas = json.load(open(os.path.join(CAT, 'zonas_mensaje.json'), encoding='utf-8'))
    zona = a.zona.upper()
    if zona not in zonas:
        sys.exit(f'Zona desconocida: {a.zona}. Opciones: {", ".join(zonas)}')
    nombre_zona = 'Centro/Oeste' if zona == 'CENTRO/OESTE' else zona.title()
    tabla = a.tabla or max(glob.glob(os.path.join(DESCARGAS, 'Tabla de Incidentes*.csv')), key=os.path.getmtime)
    filas = m.leer_tabla(tabla)
    for r in filas:
        r['_fc'] = dt.datetime.strptime(r['Fecha Creacion'].strip(), '%d-%m-%y %H:%M:%S')

    # --- control de cobertura del CSV ---
    dias = (a.hasta - a.desde).days + 1
    por_dia = Counter(r['_fc'].date() for r in filas)
    faltan = [a.desde + dt.timedelta(i) for i in range(dias) if not por_dia.get(a.desde + dt.timedelta(i))]
    incompletos = [d for d in por_dia if a.desde <= d <= a.hasta
                   and (min(r['_fc'] for r in filas if r['_fc'].date() == d).hour > 1
                        or max(r['_fc'] for r in filas if r['_fc'].date() == d).hour < 22)]
    print(f'Tabla: {tabla}')
    if faltan:
        print('AVISO: días sin datos en el CSV: ' + ', '.join(f'{d:%d/%m}' for d in faltan))
    if incompletos:
        print('AVISO: días que parecen incompletos (no llegan de 00 a 23 Hs): ' + ', '.join(f'{d:%d/%m}' for d in sorted(incompletos)))

    Z = [r for r in filas if a.desde <= r['_fc'].date() <= a.hasta and m.zona_de(r, zonas) == zona]
    if not Z:
        sys.exit('No hay hechos de esa zona en el período.')

    # --- semanas ---
    bloques = []
    d = a.desde
    while d <= a.hasta:
        f = min(d + dt.timedelta(6), a.hasta)
        bloques.append((d, f))
        d = f + dt.timedelta(1)
    bloque = lambda r: next(i for i, (i0, i1) in enumerate(bloques) if i0 <= r['_fc'].date() <= i1)
    et = lambda b: f'{b[0]:%d/%m} al {b[1]:%d/%m}'
    sem = [Counter() for _ in bloques]
    for r in Z:
        sem[bloque(r)][r['Medio de origen'].strip().upper()] += 1
    medios_tot = Counter(r['Medio de origen'].strip().upper() for r in Z)
    otros = [k for k in medios_tot if k not in MED]
    if otros:
        print('AVISO: medios de origen no previstos (no van en la tabla): ' + ', '.join(f'{k} ({medios_tot[k]})' for k in otros))
    factor = 7 / dias

    # --- barrios (nombre oficial del catálogo) ---
    import csv
    eq = {m._barrio(x['nombre_sistema']): x for x in csv.DictReader(open(os.path.join(CAT, 'equivalencias_barrios.csv'), encoding='utf-8-sig'), delimiter=';')}
    ofi = {}
    for c in csv.DictReader(open(os.path.join(CAT, 'catalogo_barrios.csv'), encoding='utf-8-sig'), delimiter=';'):
        for k in ('nombre en Excel', 'nombre en KML programa', 'barrio (nombre oficial web)'):
            ofi.setdefault(m._plano(c[k].strip()).upper(), c)

    def barrio(r):
        mm = m.ubicacion_manual(r)
        if mm:
            c = ofi.get(m._plano(mm['barrio']).upper())
            return (c['barrio (nombre oficial web)'] if c else mm['barrio'].title()), mm['djp']
        if r['Cuadricula'].strip():
            e = eq.get(m._barrio(r['Cuadricula']))
            if e:
                c = ofi.get(m._plano(e['barrio_oficial'].strip()).upper())
                return (c['barrio (nombre oficial web)'] if c else e['barrio_oficial'].title()), e['distrito']
        b = m.barrio_por_coordenada(r)
        if b:
            nm = re.sub(r'^C\d+ · ', '', b[0])
            c = ofi.get(m._plano(nm.strip()).upper())
            return (c['barrio (nombre oficial web)'] if c else nm.title()), (c['DJP'] if c else '')
        return 'Sin barrio', ''
    bc, bd = defaultdict(Counter), {}
    for r in Z:
        b, dj = barrio(r)
        bc[b][r['Medio de origen'].strip().upper()] += 1
        bc[b]['_t'] += 1
        bd[b] = dj
    ranking = sorted(bc.items(), key=lambda kv: -kv[1]['_t'])[:10]

    # --- resultados ---
    fm, fa, fb, fn = ids(a.motos), ids(a.autos), ids(a.bicis), ids(a.no_contar)
    veh = {}
    for r in Z:
        if num(r, 'vehículos secuestrados'):
            sid = r['Suceso ID'].strip()
            veh[sid] = ('moto' if sid in fm else 'auto' if sid in fa else 'bici' if sid in fb
                        else 'no' if sid in fn else clasificar_vehiculo(r))
    res = defaultdict(lambda: [0] * len(bloques))
    for r in Z:
        i, sid = bloque(r), r['Suceso ID'].strip()
        res['Positivos'][i] += r['Resultado'].strip().lower() == 'positivo'
        res['Aprehendidos mayores'][i] += num(r, 'mayores aprehendidos')
        res['Aprehendidos menores'][i] += num(r, 'menores aprehendidos')
        res['Motocicletas secuestradas'][i] += veh.get(sid) == 'moto'
        res['Vehículos secuestrados'][i] += veh.get(sid) == 'auto'
        res['Armas / réplicas secuestradas'][i] += num(r, 'armas de fuego secuestradas') + num(r, 'armas blancas secuestradas')
    tip = Counter(tipif(r['Tipo y Subtipo']) for r in Z).most_common(10)

    # --- salida ---
    salida = a.salida or os.path.join(ESCRITORIO, f'Hechos Zona {nombre_zona.replace("/", "-")} {a.desde:%d-%m} al {a.hasta:%d-%m-%Y}')
    edit = os.path.join(salida, 'Archivos para editar')
    os.makedirs(os.path.join(edit, 'img'), exist_ok=True)
    shutil.copy(os.path.join(BASE, 'plantillas', 'logo_ojo_oscuro.png'), os.path.join(edit, 'img'))

    # revisión de secuestros (para controlar antes de entregar)
    with open(os.path.join(edit, 'revision.txt'), 'w', encoding='utf-8') as f:
        f.write(f'Zona {nombre_zona} · {a.desde:%d/%m/%Y} al {a.hasta:%d/%m/%Y} · {os.path.basename(tabla)}\n\n')
        f.write('VEHÍCULOS SECUESTRADOS (columna del SAE), clasificados por el relato. Corregir con --motos/--autos/--bicis/--no-contar\n')
        for r in Z:
            sid = r['Suceso ID'].strip()
            if sid in veh:
                rel = re.sub(r'\s+', ' ', r['Relato'])
                p = max(0, rel.upper().find('SECUES') - 200)
                f.write(f'\n[{veh[sid].upper()}] {sid} · {r["_fc"]:%d/%m %H:%M} · {r["Tipo y Subtipo"]}\n  …{rel[p:p + 450]}…\n')
        f.write('\n\nRELATOS QUE MENCIONAN ARMAS O RÉPLICAS (la placa cuenta solo las columnas de armas secuestradas)\n')
        for r in Z:
            rel = re.sub(r'\s+', ' ', r['Relato'])
            mm = re.search(r'(?i)r[eé]plica|arma de fuego|pistola|rev[oó]lver|arma blanca|cuchillo|navaja', rel)
            if mm:
                f.write(f'\n{r["Suceso ID"]} · armas col: fuego {num(r, "armas de fuego secuestradas")}, blancas {num(r, "armas blancas secuestradas")} · '
                        f'{r["Resultado"]}\n  …{rel[max(0, mm.start() - 200):mm.start() + 250]}…\n')

    PER = f'Periodo : {a.desde:%d/%m/%Y} al {a.hasta:%d/%m/%Y}'
    tr = lambda c, cls='': f'<tr class="{cls}">' + ''.join(f'<td>{x}</td>' for x in c) + '</tr>'
    th = lambda c: '<tr>' + ''.join(f'<th>{x}</th>' for x in c) + '</tr>'
    css = open(os.path.join(BASE, 'plantillas', 'placa_zona.css'), encoding='utf-8').read()
    listo = "<script>document.fonts.ready.then(function(){document.title='LISTO'})</script>"

    def pagina(titulo, cuerpo, head='', extra='', script=listo):
        return (f'<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>…</title>{head}<style>{css}{extra}</style></head>'
                f'<body><div class="pl"><div class="wm">D.M.C.A</div><img class="logo" src="img/logo_ojo_oscuro.png">'
                f'<h1>{titulo}</h1><div class="per">{PER}</div><div class="cuerpo">{cuerpo}</div></div>{script}</body></html>')
    dtto = lambda x: '24 bis' if x == '24' else x
    total = len(Z)

    # Placa 1: ingresos
    f1 = [[et(b)] + [n(s.get(x, 0)) for x in MED] + [n(sum(s[x] for x in MED))] for b, s in zip(bloques, sem)]
    f1.append(['Promedio semanal'] + [n(medios_tot.get(x, 0) * factor) for x in MED] + [n(sum(medios_tot[x] for x in MED) * factor)])
    c1 = (f'<div class="kpis"><div class="k"><b>{n(total)}</b><span>hechos en los<br>últimos {dias} días</span></div>'
          f'<div class="k"><b>{n(total * factor)}</b><span>promedio<br>por semana</span></div></div>'
          f'<div><h2>POR SEMANA Y MEDIO DE INGRESO</h2><table>{th(["SEMANA", "WHATSAPP", "911", "RADIO", "VIDEOVIG.", "TOTAL"])}'
          + ''.join(tr(f, 'prom' if f[0].startswith('Prom') else '') for f in f1) + '</table></div>'
          f'<div><h2>BARRIOS CON MÁS HECHOS</h2><table class="rk">{th(["#", "BARRIO", "DTTO", "WHATSAPP", "911", "RADIO", "VIDEOVIG.", "TOTAL"])}'
          + ''.join(tr([i + 1, b, dtto(bd[b])] + [n(c[x]) if c[x] else '–' for x in MED] + [n(c['_t'])]) for i, (b, c) in enumerate(ranking))
          + '</table></div>')
    # Placa 2: resultados
    orden = ['Positivos', 'Aprehendidos mayores', 'Aprehendidos menores', 'Motocicletas secuestradas',
             'Vehículos secuestrados', 'Armas / réplicas secuestradas']
    apre = sum(res['Aprehendidos mayores']) + sum(res['Aprehendidos menores'])
    c2 = (f'<div class="kpis"><div class="k"><b>{n(sum(res["Positivos"]))}</b><span>hechos<br>positivos</span></div>'
          f'<div class="k"><b>{n(apre)}</b><span>personas<br>aprehendidas</span></div></div>'
          f'<div><h2>RESULTADOS POR SEMANA</h2><table>{th(["CONCEPTO"] + [et(b).upper() for b in bloques] + ["TOTAL"])}'
          + ''.join(tr([k] + [n(v) for v in res[k]] + [n(sum(res[k]))]) for k in orden) + '</table></div>'
          f'<div><h2>TIPIFICACIONES MÁS FRECUENTES</h2><table class="rk">{th(["#", "TIPIFICACIÓN", "HECHOS"])}'
          + ''.join(tr([i + 1, t, n(c)]) for i, (t, c) in enumerate(tip)) + '</table></div>')
    # Placa 3: mapa de calor
    pts = []
    for r in Z:
        try:
            la, lo = float(r['Latitud']), float(r['Longitud'])
            if -31.6 < la < -31.2 and -64.4 < lo < -64.0:
                pts.append([round(la, 6), round(lo, 6)])
        except ValueError:
            pass
    cuad, _ = m._cargar_kml()
    qs = [q for q, z in m.ZONA_CUADRANTE.items() if z == zona]
    pol = [ar for e, ar in cuad if e in qs]
    gi = open(os.path.join(SCRIPTS, 'generar_informe.py'), encoding='utf-8').read()
    estilo = re.search(r"(  var F = .*?\n  };\n)\n  function dibujar", gi, re.S).group(1)
    js = (open(os.path.join(BASE, 'plantillas', 'placa_zona_mapa.js'), encoding='utf-8').read()
          .replace('/*ESTILO*/', estilo).replace('/*PTS*/[]', json.dumps(pts)).replace('/*POL*/[]', json.dumps(pol)))
    head3 = '<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/maplibre-gl/4.7.1/maplibre-gl.min.css">'
    c3 = '<div id="mapa"></div><div class="ley"><span>Menos hechos</span><i></i><span>Más hechos</span></div>'
    paginas = {
        'placa 1 - ingresos': pagina(f'Hechos ingresados<br>Zona {nombre_zona}', c1),
        'placa 2 - resultados': pagina(f'Resultados<br>Zona {nombre_zona}', c2, extra='td{padding:11px 10px}'),
        'placa 3 - mapa de calor': pagina(f'Mapa de calor<br>Zona {nombre_zona}', c3, head3, '.cuerpo{justify-content:flex-start;padding-top:26px}',
                                          '<script src="https://cdnjs.cloudflare.com/ajax/libs/maplibre-gl/4.7.1/maplibre-gl.min.js"></script><script>' + js + '</script>'),
    }
    for nom, html in paginas.items():
        open(os.path.join(edit, nom + '.html'), 'w', encoding='utf-8').write(html)

    if not a.sin_imagenes:
        chrome = next((c for c in CHROME if os.path.exists(c)), None)
        if not chrome:
            sys.exit('No se encontró Chrome ni Edge.')
        for nom in paginas:
            r = subprocess.run(['node', os.path.join(SCRIPTS, 'captura_placa.js'), os.path.join(edit, nom + '.html'),
                                os.path.join(salida, nom + '.png'), chrome], capture_output=True, text=True)
            if r.returncode:
                sys.exit(f'Error al capturar {nom}:\n{r.stderr[-1500:]}')

    # --- resumen para el mensaje de WhatsApp ---
    print(f'\nZona {nombre_zona} · {a.desde:%d/%m/%Y} al {a.hasta:%d/%m/%Y} ({dias} días) · UT ' + ', '.join(dtto(x) for x in zonas[zona]))
    print(f'Hechos: {total} · promedio semanal {n(total * factor)} · por día {n(total / dias)}')
    for b, s in zip(bloques, sem):
        print(f'  {et(b)}: {sum(s.values())}')
    print('Medios: ' + ', '.join(f'{k} {medios_tot[k]}' for k in MED + otros if medios_tot[k]))
    print('Barrios: ' + ', '.join(f'{b} ({c["_t"]})' for b, c in ranking[:5]))
    for k in orden:
        print(f'{k}: {sum(res[k])}  ' + ' / '.join(map(str, res[k])))
    print(f'Bicicletas secuestradas (no van en la placa): {sum(1 for v in veh.values() if v == "bici")}')
    print('Tipificaciones: ' + ', '.join(f'{t} ({c})' for t, c in tip[:3]))
    print(f'Fuera de cuadrante en el período (toda la ciudad, no se cuentan): '
          f'{sum(1 for r in filas if a.desde <= r["_fc"].date() <= a.hasta and m.zona_de(r, zonas) == m.FUERA)}')
    print(f'\nSalida: {salida}')
    print(f'Revisar secuestros en: {os.path.join(edit, "revision.txt")}')


if __name__ == '__main__':
    main()
