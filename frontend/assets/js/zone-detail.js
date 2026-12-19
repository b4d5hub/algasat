(() => {
  const one = selector => document.querySelector(selector);
  const location = JSON.parse(one('#detail-location').textContent);
  const map = L.map('detail-map', {scrollWheelZoom:false, zoomSnap:.1, maxZoom:18});
  map.attributionControl.setPrefix(false);
  const layers = {
    sat: L.tileLayer(map.getContainer().dataset.tiles, { attribution:'Esri World Imagery' }),
    street: L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    })
  };
  const select = one('.detail-map select');
  const processed = JSON.parse(one('#processed-layers')?.textContent || '{}');
  const note = one('#layer-note');
  let overlay, pending;
  async function showLayer() {
    pending?.abort();
    overlay?.remove();
    const key = select.value;
    Object.values(layers).forEach(layer => layer.remove());
    (layers[key] || layers.sat).addTo(map);
    if (!note) return;
    const meta = processed[key];
    note.hidden = !meta;
    if (!meta) return;
    const controller = new AbortController();
    pending = controller;
    note.textContent = note.dataset.loading;
    const parts = [meta.label, meta.date];
    if (meta.synthetic) parts.push(note.dataset.demo);
    try {
      const response = await fetch(meta.url, {signal:controller.signal});
      if (!response.ok) throw Error();
      const data = await response.json();
      if (controller.signal.aborted) return;
      if (key === 'events') {
        overlay = L.geoJSON(data, {style:{color:'#ff7b29',weight:2,fillOpacity:.28}});
      } else {
        const raster = data.layers.find(layer => layer.kind === 'value_png');
        if (!raster || meta.value == null) throw Error();
        const value = new Intl.NumberFormat(document.documentElement.lang, {maximumFractionDigits:3}).format(meta.value);
        parts.push(value + ' ' + raster.units);
        overlay = L.imageOverlay(raster.url,raster.leaflet_bounds,{opacity:.74});
        overlay.on('error', () => {
          if (!controller.signal.aborted) note.textContent = note.dataset.error;
        });
      }
      overlay.addTo(map);
      shape.bringToFront();
      note.textContent = parts.join(' · ');
    } catch {
      if (!controller.signal.aborted) note.textContent = note.dataset.error;
    }
  }
  select.onchange = showLayer;
  const {lat,lon,size,geometry} = location;
  const dy = size/222.64, dx = dy/Math.cos(lat*Math.PI/180);
  const style = {weight:3.5, color:'#cdff45', fillColor:'#60d72c', fillOpacity:.34};
  const shape = (geometry ? L.geoJSON(geometry,{style}) :
    L.rectangle([[lat-dy,lon-dx],[lat+dy,lon+dx]],style)).addTo(map);
  L.marker([lat,lon], {icon:L.divIcon({className:'detail-pin',iconSize:[24,24]}), interactive:false, keyboard:false}).addTo(map);
  function fit() {
    map.invalidateSize({animate:false});
    const bounds = shape.getBounds();
    map.setView(bounds.getCenter(),map.getBoundsZoom(bounds)-1.55,{animate:false});
    map.panBy([map.getSize().x*.105,0],{animate:false});
  }
  fit();
  showLayer();
  new ResizeObserver(fit).observe(map.getContainer());
  const expand = one('.detail-canvas button');
  expand.onclick = () => {
    expand.setAttribute('aria-pressed',expand.parentNode.classList.toggle('expanded'));
    fit();
  };
  document.addEventListener('keydown',event => {
    if (event.key === 'Escape' && expand.getAttribute('aria-pressed') === 'true') expand.click();
  });
  const source = one('#detail-points');
  if (!source) return;
  const points = JSON.parse(source.textContent);
  const color = getComputedStyle(one('.zone-detail')).getPropertyValue('--signal').trim();
  const number = new Intl.NumberFormat(document.documentElement.lang,{minimumFractionDigits:1, maximumFractionDigits:2});
  const label = {
    id:'lastValue',
    afterDatasetsDraw(chart) {
      const data = chart.data.datasets[2].data;
      const index = data.findLastIndex(v => v != null);
      if (index < 0) return;
      const point = chart.getDatasetMeta(2).data[index];
      const ctx = chart.ctx;
      ctx.save();
      ctx.font = 'bold 15px sans-serif';
      const value = number.format(data[index]);
      const w = ctx.measureText(value).width + 16;
      const x = Math.max(chart.chartArea.left,point.x-w-7), y = Math.max(0,point.y-34);
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.roundRect(x,y,w,25,6);
      ctx.fill();
      ctx.fillStyle = 'white';
      ctx.fillText(value,x+8,y+18);
      ctx.restore();
    }
  };
  const buttons = document.querySelectorAll('.detail-days button');
  let chart;
  function render(button) {
    buttons.forEach(item => item.setAttribute('aria-pressed', item === button));
    const rows = points.slice(-Number(button.dataset.days));
    chart?.destroy();
    const empty = rows.every(p => p.value == null);
    one('.detail-history .hint').hidden = !empty;
    one('.detail-plot').hidden = one('.detail-legend').hidden = empty;
    if (empty) return;
    const band = rows.filter(p => p.low != null && p.high != null);
    const range = one('.detail-legend bdi');
    range.parentNode.hidden = !band.length;
    range.textContent = band.length && band.every(p => p.low === band[0].low && p.high === band[0].high)
      ? '(' + number.format(band[0].low) + ' – ' + number.format(band[0].high) + ' mg/m³)' : '';
    chart = drawReadingChart(one('.detail-plot canvas'),rows,color,one('#rail').hasAttribute('data-demo'),[label]);
  }
  buttons.forEach(button => button.onclick = () => render(button));
  render(one('.detail-days [aria-pressed=true]'));
})();
