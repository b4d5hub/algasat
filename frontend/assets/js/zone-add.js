(() => {
  const one = selector => document.querySelector(selector);
  const lat = one('#id_latitude'), lon = one('#id_longitude'), size = one('#id_size');
  const canvas = one('.zone-canvas'), expand = one('.zone-canvas > button[aria-pressed]');
  const search = one('.zone-search'), query = search.elements.q, results = one('.zone-results');
  const map = L.map('zone-map', {zoomSnap: .1, scrollWheelZoom: false, minZoom: 4, maxZoom: 18});
  map.attributionControl.setPrefix(false);
  L.tileLayer(map.getContainer().dataset.tiles, {attribution: 'Esri, Maxar, Earthstar Geographics'}).addTo(map);
  const square = L.rectangle([[0,0],[0,0]], {color:'#d9ff4c', weight:3, fillColor:'#45cd0b', fillOpacity:.38, interactive:false}).addTo(map);
  // A snapped corner can move away from the pointer before the release click.
  let markerGesture = false;
  map.getContainer().addEventListener('pointerdown', event => {
    markerGesture = Boolean(event.target.closest('.leaflet-marker-icon'));
  }, true);
  function marker(className, width, title) {
    const icon = L.divIcon({className, iconSize:[width,width]});
    return L.marker([0,0], {icon, draggable:true, title, autoPan:true}).addTo(map);
  }
  const center = marker('zone-center', 24, one('.zone-location p').textContent);
  const grips = ['getNorthWest','getNorthEast','getSouthWest','getSouthEast'].map(side => {
    const grip = marker('zone-grip', 11, one('.zone-dimension label').firstChild.textContent);
    grip.on('drag', () => {
      const point = grip.getLatLng(), origin = center.getLatLng();
      const km = 222.64 * Math.max(Math.abs(point.lat-origin.lat),
        Math.abs(point.lng-origin.lng)*Math.cos(origin.lat*Math.PI/180));
      size.value = Math.round(km);
      draw();
    });
    return {side, grip};
  });
  function draw() {
    const {lat:y, lng:x} = center.getLatLng();
    const km = Number(size.value), dy = km / 222.64, dx = dy / Math.cos(y*Math.PI/180);
    square.setBounds([[y-dy,x-dx],[y+dy,x+dx]]);
    const bounds = square.getBounds();
    for (const {side, grip} of grips) grip.setLatLng(bounds[side]());
    size.style.setProperty('--fill', (km-size.min)*100/(size.max-size.min) + '%');
    const dimensions = one('.zone-dimension output');
    if (dimensions) dimensions.textContent = km + ' × ' + km + ' km';
    one('.zone-surface output').textContent = km*km + ' km²';
  }
  function frame() {
    map.invalidateSize({animate:false});
    const wideEdit = canvas.closest('.zone-edit') && map.getSize().x > 480;
    const zoom = map.getBoundsZoom(square.getBounds()) - (wideEdit ? 2.3 : 2.05);
    map.setView(center.getLatLng(), zoom, {animate:false});
    map.panBy([map.getSize().x * (wideEdit ? .2 : .11), .07 * map.getSize().y], {animate:false});
  }
  function setPoint(point, focus=false) {
    center.setLatLng(point);
    lat.value = point.lat.toFixed(6);
    lon.value = point.lng.toFixed(6);
    draw();
    if (focus) frame();
  }
  function number(text) {
    return Number(text.replace(/[٠-٩۰-۹]/g, d => d.charCodeAt(0) & 15).replace(/[٫,]/g,'.').replace('−','-'));
  }
  function fromFields() {
    const y = number(lat.value), x = number(lon.value);
    if (!lat.value.trim() || !lon.value.trim() || !(Math.abs(y)<=85 && Math.abs(x)<=180)) return;
    center.setLatLng([y,x]);
    draw();
    frame();
  }
  center.setLatLng([30.2,-9.74]);
  draw();
  fromFields();
  if (!map.getZoom()) frame();
  size.addEventListener('input', draw);
  size.addEventListener('change', draw);
  lat.onchange = lon.onchange = fromFields;
  center.on('drag', () => setPoint(center.getLatLng()));
  map.on('click', event => {
    if (!markerGesture) setPoint(event.latlng);
  });
  new ResizeObserver(frame).observe(map.getContainer());
  expand.onclick = () => {
    expand.setAttribute('aria-pressed', canvas.classList.toggle('expanded'));
    frame();
  };
  const fit = one('.zone-fit');
  if (fit) fit.onclick = frame;
  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    results.hidden = true;
    if (canvas.classList.contains('expanded')) expand.click();
  });
  document.addEventListener('click', event => {
    if (!search.contains(event.target)) results.hidden = true;
  });
  let pending;
  function clear() {
    pending?.abort();
    results.hidden = true;
  }
  query.oninput = clear;
  search.onreset = event => {
    event.preventDefault();
    clear();
    query.value = '';
    query.focus();
  };
  search.onsubmit = async event => {
    event.preventDefault();
    clear();
    const q = query.value.trim();
    const gps = q.match(/^(-?\d+(?:\.\d+)?)\s*[,; ]\s*(-?\d+(?:\.\d+)?)$/);
    if (gps && Math.abs(gps[1])<=85 && Math.abs(gps[2])<=180) {
      setPoint(L.latLng(+gps[1],+gps[2]),true);
      return;
    }
    pending = new AbortController();
    results.textContent = '…';
    results.hidden = false;
    try {
      const response = await fetch(search.action + '?' + new URLSearchParams({q}), {signal:pending.signal});
      if (!response.ok) throw Error();
      const data = await response.json();
      results.textContent = data.results.length ? '' : search.dataset.empty;
      for (const place of data.results) {
        const button = document.createElement('button');
        button.type = 'button';
        button.textContent = place.name;
        button.onclick = () => {
          query.value = place.name;
          results.hidden = true;
          setPoint(L.latLng(place.lat,place.lon),true);
        };
        results.append(button);
      }
    } catch (error) {
      if (error.name !== 'AbortError') results.textContent = search.dataset.error;
    }
  };
})();
