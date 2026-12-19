(() => {
  const form = document.querySelector('.archive .filters');
  const search = form.querySelector('input[type=search]');
  let timer;
  form.addEventListener('submit', () => clearTimeout(timer));
  form.querySelectorAll('select').forEach(field => field.onchange = () => form.requestSubmit());
  search.oninput = event => {
    clearTimeout(timer);
    if (event.isComposing) return;
    timer = setTimeout(() => {
      const url = new URL(location.href);
      url.search = new URLSearchParams(new FormData(form));
      url.hash = 'search';
      location.replace(url);
    }, 450);
  };
  if (location.hash === '#search') {
    search.focus({preventScroll:true});
    search.setSelectionRange(search.value.length, search.value.length);
  }
  const geo = document.getElementById('note-geo');
  if (!geo || !window.L) return;
  const {lat, lon, size, tiles} = JSON.parse(geo.textContent);
  const map = L.map('site-map', {
    zoomControl:false, dragging:false, scrollWheelZoom:false, touchZoom:false,
    doubleClickZoom:false, boxZoom:false, keyboard:false, zoomSnap:.25
  });
  map.attributionControl.setPrefix(false);
  L.tileLayer(tiles, {attribution:'Esri World Imagery', maxZoom:18}).addTo(map);
  const dy = size / 222.64, dx = dy / Math.cos(lat * Math.PI / 180);
  const color = getComputedStyle(document.getElementById('preview')).getPropertyValue('--dot').trim();
  const box = L.rectangle([[lat-dy,lon-dx],[lat+dy,lon+dx]],{color,interactive:false}).addTo(map);
  L.circleMarker([lat,lon],{radius:6,color:'white',fillColor:color,fillOpacity:1}).addTo(map);
  function fit() {
    map.invalidateSize();
    map.fitBounds(box.getBounds().pad(1.2),{animate:false});
  }
  fit();
  new ResizeObserver(fit).observe(map.getContainer());
})();
