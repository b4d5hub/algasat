(() => {
  const target = document.getElementById('live-map');
  if (!target || !window.L) return;
  const ar = document.documentElement.lang === 'ar';
  const t = (fr, arabic) => ar ? arabic : fr;
  const data = JSON.parse(document.getElementById('map-data').textContent);
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const workspace = document.getElementById('map-workspace');
  const feedback = document.getElementById('map-feedback');
  const sizeInput = document.getElementById('id_size');
  const next = document.getElementById('prepare-zone');
  const map = L.map(target, {
    zoomControl:false, zoomSnap:0.25, minZoom:2, maxZoom:19,
    zoomAnimation:!reduce, fadeAnimation:!reduce, markerZoomAnimation:!reduce, worldCopyJump:true
  });
  map.attributionControl.setPrefix(false);
  L.control.scale({imperial:false, maxWidth:135, position:'bottomright'}).addTo(map);
  const tiles = L.tileLayer(data.satellite, {
    maxZoom:19, attribution:'Tiles © Esri — Source: Esri, Vantor, Earthstar Geographics, and the GIS User Community'
  });
  let failures = 0;
  tiles.on('loading', () => { failures = 0; });
  tiles.on('tileerror', () => { failures++; });
  tiles.on('load', () => {
    feedback.hidden = failures === 0;
    feedback.textContent = failures ? t('Imagerie partiellement indisponible.', 'بعض الصور غير متاحة.') : '';
  });
  tiles.addTo(map);

  let center = L.latLng(30.4, -9.65), size = 10;
  function bounds() {
    const dy = size / 222.64, dx = dy / Math.cos(center.lat * Math.PI / 180);
    return L.latLngBounds([[center.lat - dy, center.lng - dx], [center.lat + dy, center.lng + dx]]);
  }
  // Show the bay around the initial selection, leaving room for the floating controls.
  let defaultView = true;
  function showBay() {
    const narrow = target.clientWidth < 540;
    map.setView([30.44, narrow ? -9.65 : -9.52], narrow ? 9.5 : 10, {animate:false});
    defaultView = true;
  }
  showBay();
  map.on('dragstart zoomstart', () => { defaultView = false; });
  const outline = L.rectangle(bounds(), {
    color:'#d5fb56', weight:2.5, fillOpacity:.055, interactive:false
  }).addTo(map);
  const pin = L.marker(center, {
    icon:L.divIcon({className:'selection-center', iconSize:[34,44], iconAnchor:[17,22],
      html:'<svg viewBox="0 0 34 44" width="34" height="44" aria-hidden="true"><path fill="white" fill-rule="evenodd" d="M17 44C11 35 1 26 1 17a16 16 0 0 1 32 0c0 9-10 18-16 27ZM17 10a7 7 0 1 0 0 14 7 7 0 0 0 0-14Z"/></svg>'}),
    draggable:true, autoPan:true, title:t('Déplacer le centre de la zone','تحريك مركز المنطقة')
  }).addTo(map);
  const corners = ['getNorthWest','getNorthEast','getSouthWest','getSouthEast'];
  const handles = corners.map((corner, index) => {
    const handle = L.marker(bounds()[corner](), {
      icon:L.divIcon({className:'selection-resize', html:'<span></span>', iconSize:[28,28]}),
      title:t('Redimensionner la zone','تغيير حجم المنطقة'), draggable:true, keyboard:false
    }).addTo(map);
    handle.getElement().style.cursor = index === 0 || index === 3 ? 'nwse-resize' : 'nesw-resize';
    handle.on('drag', () => {
      const p = handle.getLatLng();
      const width = Math.abs(p.lng-center.lng)*222.64*Math.cos(center.lat*Math.PI/180);
      const height = Math.abs(p.lat-center.lat)*222.64;
      resize(Math.max(8,Math.min(15,Math.round(Math.max(width,height)*2)/2)));
    });
    return handle;
  });

  function sync() {
    const b = bounds();
    outline.setBounds(b);
    pin.setLatLng(center);
    handles.forEach((handle,i) => handle.setLatLng(b[corners[i]]()));
    sizeInput.value = size;
    const service = workspace.querySelector("input[name=service]:checked").value;
    next.href = (service === 'report' ? next.dataset.report : next.dataset.url)+'?'+new URLSearchParams({
      lat:center.lat.toFixed(6), lon:center.lng.toFixed(6), size, service
    });
    target.dataset.selectionValid = 'true';
    target.dispatchEvent(new CustomEvent('zone-selection',{bubbles:true,detail:{lat:center.lat,lon:center.lng,size,valid:true}}));
  }
  function resize(value) {
    size = value;
    sync();
  }
  function fit() {
    // Leave coastal context around the selection after search or recentering.
    const zoom = map.getBoundsZoom(bounds().pad(1.5));
    map.setView(center, Math.min(zoom, 10.5), {animate:!reduce});
  }
  function choose(point, recenter=true) {
    defaultView = false;
    center = L.latLng(Math.max(-84,Math.min(84,point.lat)),point.lng).wrap();
    sync();
    if (recenter) fit();
  }
  pin.on('drag', () => choose(pin.getLatLng(),false));
  map.on('click', event => choose(event.latlng,false));
  const expand = workspace.querySelector('[data-tool="fullscreen"]');
  function layout() {
    expand.setAttribute('aria-pressed',String(document.fullscreenElement===workspace || workspace.classList.contains('expanded-map')));
    map.invalidateSize();
  }
  expand.onclick = async () => {
    if (workspace.classList.contains('expanded-map')) workspace.classList.remove('expanded-map');
    else if (document.fullscreenElement) await document.exitFullscreen();
    else {
      try { await workspace.requestFullscreen(); }
      catch { workspace.classList.add('expanded-map'); }
    }
    layout();
  };
  document.addEventListener('keydown', e => {
    if (e.key==='Escape') {
      workspace.classList.remove('expanded-map');
      results.hidden=true;
      layout();
    }
  });
  document.addEventListener('fullscreenchange',layout);
  if (window.ResizeObserver) new ResizeObserver(() => {
    map.invalidateSize();
    if (defaultView) showBay();
  }).observe(target);
  document.querySelector('[data-map="in"]').onclick=()=>map.zoomIn();
  document.querySelector('[data-map="out"]').onclick=()=>map.zoomOut();
  document.querySelector('[data-map="fit"]').onclick=fit;
  map.on('zoomend',()=>{target.dataset.zoom=map.getZoom();document.querySelector('[data-map="in"]').disabled=map.getZoom()>=19;document.querySelector('[data-map="out"]').disabled=map.getZoom()<=2;});
  sizeInput.addEventListener('change',()=>resize(Number(sizeInput.value)));
  const services = [...workspace.querySelectorAll('input[name=service]')];
  function selectService(value) {
    const radio = services.find(input => input.value === value);
    if (radio) radio.checked = true;
    sync();
  }
  services.forEach(input => input.addEventListener('change',sync));
  document.querySelectorAll('[data-service]').forEach(link => {
    link.addEventListener('click',()=>selectService(link.dataset.service));
  });
  selectService(new URLSearchParams(location.search).get('service'));
  const search=document.getElementById('place-search'),query=document.getElementById('place-query'),results=document.getElementById('place-results');
  const fullHint = query.placeholder;
  function updateHint() {
    const width = query.clientWidth;
    query.placeholder = width < 160 ? t('Lieu ou GPS','مكان أو GPS')
      : width < 305 ? t('Lieu ou coordonnées','مكان أو إحداثيات') : fullHint;
  }
  updateHint();
  if (window.ResizeObserver) new ResizeObserver(updateHint).observe(query);
  let requestId=0;
  query.addEventListener('input',()=>{requestId++;results.hidden=true;});
  search.addEventListener('submit',async e=>{
    e.preventDefault();const q=query.value.trim();if(q.length<3)return;
    const coords=q.match(/^(-?\d+(?:\.\d+)?)\s*[,;]\s*(-?\d+(?:\.\d+)?)$/);
    if (coords) {
      results.hidden = Math.abs(coords[1]) <= 84 && Math.abs(coords[2]) <= 180;
      if (results.hidden) choose(L.latLng(+coords[1],+coords[2]));
      else results.textContent = t('Coordonnées hors limites.', 'الإحداثيات خارج النطاق.');
      return;
    }
    const token=++requestId;results.replaceChildren();results.hidden=false;results.textContent=t('Recherche…','جارٍ البحث…');search.setAttribute('aria-busy','true');
    try{
      const response=await fetch(search.dataset.url+'?'+new URLSearchParams({q}));
      if(!response.ok)throw new Error(response.status===429?'busy':'network');
      const body=await response.json();if(token!==requestId)return;results.replaceChildren();
      if(!body.results.length)results.textContent=t('Aucun lieu trouvé. Essayez une ville ou des coordonnées.','لم يتم العثور على مكان. جربوا مدينة أو إحداثيات.');
      body.results.forEach(item=>{const b=document.createElement('button');b.type='button';b.textContent=item.name;b.addEventListener('click',()=>{query.value=item.name;choose(L.latLng(item.lat,item.lon));results.hidden=true;target.focus();});results.append(b);});
      const credit=document.createElement('small');credit.textContent='© OpenStreetMap · Nominatim';results.append(credit);
    }catch(e){if(token===requestId)results.textContent=e.message==='busy'?t('Veuillez patienter deux secondes avant une nouvelle recherche.','انتظروا ثانيتين قبل البحث مجدداً.'):t('Recherche indisponible. Utilisez la carte ou les coordonnées GPS.','البحث غير متاح. استخدموا الخريطة أو إحداثيات GPS.');}
    finally{search.removeAttribute('aria-busy');}
  });
  query.addEventListener('keydown',e=>{if(e.key==='ArrowDown'&&!results.hidden){e.preventDefault();results.querySelector('button')?.focus();}});
  results.addEventListener('keydown',e=>{const buttons=[...results.querySelectorAll('button')];const index=buttons.indexOf(document.activeElement);if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();buttons[(index+(e.key==='ArrowDown'?1:-1)+buttons.length)%buttons.length]?.focus();}if(e.key==='Escape')query.focus();});
  document.addEventListener('click',e=>{if(!search.contains(e.target)&&!results.contains(e.target))results.hidden=true;});
  sync();
  target.dataset.zoom=map.getZoom();
})();
