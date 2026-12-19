(() => {
  const el = id => document.getElementById(id);
  const select = el('id_zone');
  const locations = JSON.parse(el('order-locations').textContent);
  const start = el('id_start'), end = el('id_end');
  const periods = [...document.querySelectorAll('.order-periods button')];
  const year = Number(end.max.slice(0, 4)) - 1;
  const ranges = {
    6: [year + '-07-01', year + '-12-31'],
    12: [year + '-01-01', year + '-12-31'],
    36: [(year - 2) + '-01-01', year + '-12-31']
  };
  function showPeriod(months) {
    periods.forEach(button => {
      const active = button.dataset.months === months;
      button.setAttribute('aria-pressed', active);
      if (active) el('chosen-period').textContent = months === '0'
        ? [start, end].map(input => input.value.split('-').reverse().join('/')).join(' – ')
        : button.textContent;
    });
  }
  periods.forEach(button => button.onclick = () => {
    const months = button.dataset.months;
    if (months === '0') start.focus();
    else [start.value, end.value] = ranges[months];
    showPeriod(months);
  });
  start.oninput = end.oninput = () => showPeriod('0');
  showPeriod(Object.keys(ranges).find(k => ranges[k][0] === start.value && ranges[k][1] === end.value) || '0');

  const layers = [...document.querySelectorAll('.order-layers input')];
  function updateLayers() {
    const count = layers.filter(input => input.checked).length;
    el('chosen-count').textContent = count;
    layers[0].required = !count;
  }
  layers.forEach(input => input.onchange = updateLayers);
  updateLayers();

  const lat = el('id_latitude'), lon = el('id_longitude'), size = el('id_size');
  const map = L.map('quote-map', {scrollWheelZoom: false, zoomSnap: .1, attributionControl: false});
  L.control.attribution({prefix: false}).addTo(map);
  L.tileLayer(el('quote-map').dataset.tiles, {attribution: 'Esri, Maxar, Earthstar Geographics', maxZoom: 18}).addTo(map);
  const area = L.layerGroup().addTo(map);
  const style = {color: '#ceff36', weight: 2, fillColor: '#87ed18', fillOpacity: .28};
  const pin = L.divIcon({className: 'order-pin', iconSize: [18,18], iconAnchor: [9,18]});
  function draw(recenter) {
    const saved = locations[select.value];
    const custom = !saved;
    el('custom-area').hidden = !custom;
    for (const input of [lat, lon, size]) {
      input.disabled = !custom;
      input.required = custom;
    }
    const name = select.selectedOptions[0]?.textContent || '';
    el('chosen-zone').textContent = name;
    const y = saved?.lat ?? lat.valueAsNumber, x = saved?.lon ?? lon.valueAsNumber;
    const km = saved?.size ?? size.valueAsNumber;
    const souss = y >= 29 && y <= 31.35 && x >= -10.8 && x <= -9;
    el('area-name').textContent = name + (souss ? ', Souss-Massa' : '');
    el('dimensions').textContent = km && !saved?.geometry ? km + ' × ' + km + ' km' : '';
    area.clearLayers();
    if (custom && ![lat, lon, size].every(input => input.validity.valid)) {
      if (!map.getZoom()) map.setView([30.2, -9.74], 9);
      return;
    }
    const dy = km / 222.64, dx = dy / Math.cos(y * Math.PI / 180);
    const shape = saved?.geometry ? L.geoJSON(saved.geometry, {style}) :
      L.rectangle([[y-dy, x-dx], [y+dy, x+dx]], style);
    area.addLayer(shape);
    area.addLayer(L.marker([y, x], {icon: pin, interactive: false, keyboard: false}));
    if (recenter) {
      const bounds = shape.getBounds();
      const narrow = map.getSize().x < 480;

      const center = bounds.getCenter();
      const zoom = map.getBoundsZoom(bounds) - 1.65;
      map.setView(center, zoom, {animate: false});
      if (!narrow) map.panBy([map.getSize().x * .21, 0], {animate: false});
    }
  }
  select.onchange = () => draw(true);
  el('new-area').onclick = () => {
    select.value = 'new';
    draw(true);
    map.getContainer().focus();
  };
  map.on('click', ({latlng}) => {
    if (select.value !== 'new') return;
    lat.value = latlng.lat.toFixed(6);
    lon.value = latlng.lng.toFixed(6);
    draw(false);
  });
  for (const input of [lat, lon, size]) input.onchange = () => draw(true);
  const expand = el('expand-area');
  expand.onclick = () => {
    const open = expand.parentElement.classList.toggle('expanded');
    expand.setAttribute('aria-pressed', open);
    map.invalidateSize();
    draw(true);
  };
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && expand.getAttribute('aria-pressed') === 'true') expand.click();
  });
  new ResizeObserver(() => {
    map.invalidateSize({animate: false});
    draw(true);
  }).observe(map.getContainer());
  draw(true);
})();
