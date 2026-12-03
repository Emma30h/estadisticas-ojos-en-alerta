// Mapa de calor de la placa 3 (placas_zona.py reemplaza ESTILO, PTS y POL). Estilo oscuro de generar_informe.py.
(function () {
/*ESTILO*/
var PTS = /*PTS*/[], POL = /*POL*/[];
var m = new maplibregl.Map({container: document.getElementById('mapa'), style: estilo, attributionControl: false,
  interactive: false, pixelRatio: 2, preserveDrawingBuffer: true, fadeDuration: 0, center: [-64.19, -31.41], zoom: 11});
m.on('error', function (e) { console.error(e && e.error ? e.error.message : e); });
m.on('load', function () {
  m.addSource('zona', {type: 'geojson', data: {type: 'FeatureCollection', features: POL.map(function (a) {
    return {type: 'Feature', geometry: {type: 'Polygon', coordinates: [a.concat([a[0]])]}}; })}});
  m.addLayer({id: 'zonaf', type: 'fill', source: 'zona', paint: {'fill-color': '#22a6e4', 'fill-opacity': 0.05}});
  m.addSource('p', {type: 'geojson', data: {type: 'FeatureCollection', features: PTS.map(function (p) {
    return {type: 'Feature', geometry: {type: 'Point', coordinates: [p[1], p[0]]}}; })}});
  // Intensidad baja a propósito: con más, toda la zona queda roja y no se distinguen los focos.
  m.addLayer({id: 'calor', type: 'heatmap', source: 'p', paint: {
    'heatmap-weight': 1,
    'heatmap-intensity': ['interpolate', ['linear'], ['zoom'], 11, 0.3, 14, 0.55],
    'heatmap-radius': ['interpolate', ['linear'], ['zoom'], 11, 11, 14, 26],
    'heatmap-opacity': 0.85,
    'heatmap-color': ['interpolate', ['linear'], ['heatmap-density'],
      0, 'rgba(0,0,0,0)', 0.12, 'rgba(34,90,200,0.55)', 0.3, '#22a6e4', 0.5, '#3fe0a0', 0.7, '#f4d23c', 0.85, '#ff8a2a', 1, '#ff3030']}}, 'barrio');
  m.addLayer({id: 'zonal', type: 'line', source: 'zona', paint: {'line-color': '#5cc3f2', 'line-width': 2.2, 'line-opacity': 0.9}});
  var b = new maplibregl.LngLatBounds();
  POL.forEach(function (a) { a.forEach(function (p) { b.extend(p); }); });
  if (!POL.length) PTS.forEach(function (p) { b.extend([p[1], p[0]]); });
  m.fitBounds(b, {padding: 26, duration: 0});
  m.once('idle', function () { document.fonts.ready.then(function () { document.title = 'LISTO'; }); });
});
})();
