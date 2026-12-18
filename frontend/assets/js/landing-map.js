(() => {
  const target = document.getElementById('live-map');
  if (!target || !window.L) return;
  const ar = document.documentElement.lang === 'ar';
  const t = (fr, arabic) => ar ? arabic : fr;
  const data = JSON.parse(document.getElementById('map-data').textContent);
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const workspace = document.getElementById('map-workspace');
  const feedback = document.getElementById('map-feedback');
  const latInput = document.getElementById('id_latitude');
  const lonInput = document.getElementById('id_longitude');
  const sizeInput = document.getElementById('id_size');
  const error = document.getElementById('preview-error');
  const next = document.getElementById('prepare-zone');
  const map = L.map(target, {zoomControl:false, scrollWheelZoom:true, minZoom:2, maxZoom:19,
    zoomAnimation:!reduce, fadeAnimation:!reduce, markerZoomAnimation:!reduce, worldCopyJump:true}).setView([30.4,-9.65],10);
  map.attributionControl.setPrefix(false);
  L.control.scale({imperial:false, position:'bottomleft'}).addTo(map);
  const layers = {
    satellite: L.tileLayer(data.satellite, {maxZoom:19, maxNativeZoom:19, attribution:'Tiles © Esri — Source: Esri, Vantor, Earthstar Geographics, and the GIS User Community'}),
    street: L.tileLayer(data.street, {maxZoom:19, maxNativeZoom:19, attribution:'Tiles © Esri — HERE, Garmin, Intermap, USGS, and the GIS User Community'})
  };
  let activeLayer = layers.satellite;
  let tileErrors = 0;
  function say(text) {feedback.textContent=text;feedback.hidden=!text;}
  Object.values(layers).forEach(layer => {
    layer.on('loading', () => {if(layer===activeLayer){tileErrors=0;say(t('Chargement de la carte…','جارٍ تحميل الخريطة…'));}});
    layer.on('tileerror',()=>{if(layer===activeLayer)tileErrors++;});
    layer.on('load',()=>{if(layer===activeLayer)say(tileErrors ? t('Certaines tuiles sont indisponibles. Essayez le fond Plan.','بعض أجزاء الخريطة غير متاحة. جربوا وضع الخريطة.') : '');});
  });
  activeLayer.addTo(map);
  document.querySelectorAll('[data-layer]').forEach(button=>button.addEventListener('click',()=>{
    if(activeLayer===layers[button.dataset.layer])return;
    map.removeLayer(activeLayer);activeLayer=layers[button.dataset.layer];activeLayer.addTo(map);
    document.querySelectorAll('[data-layer]').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
  }));
  let center=L.latLng(30.4,-9.65), size=10, outline, marker, handle, mode='move', anchor=null;
  const centerIcon=L.divIcon({className:'selection-center',html:'<span></span>',iconSize:[24,24],iconAnchor:[12,12]});
  const resizeIcon=L.divIcon({className:'selection-resize',html:'<span></span>',iconSize:[24,24],iconAnchor:[12,12]});
  function bounds() {
    const dy=size/222.64, dx=dy/Math.cos(center.lat*Math.PI/180);
    return L.latLngBounds([[center.lat-dy,center.lng-dx],[center.lat+dy,center.lng+dx]]);
  }
  function sync() {
    if(!center)return;
    const b=bounds();
    latInput.value=center.lat.toFixed(6);lonInput.value=center.lng.toFixed(6);sizeInput.value=size;
    document.getElementById('coordinate-readout').textContent=`${center.lat.toFixed(5)}, ${center.lng.toFixed(5)}`;
    document.getElementById('box-size').value=`${size} × ${size} km`;
    const area=`${Number((size*size).toFixed(2))} km²`;
    document.getElementById('selected-area').textContent=area;document.getElementById('map-area').textContent=area;
    document.getElementById('selection-state').textContent=t('Zone définie','تم تحديد المنطقة');
    document.getElementById('map-selection-label').textContent=t('Zone de suivi','منطقة المتابعة');
    document.querySelectorAll('[data-size]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.size)===size)));
    sizeInput.style.setProperty('--range-progress',`${(size-8)/7*100}%`);
    error.hidden=true;next.removeAttribute('aria-disabled');next.removeAttribute('tabindex');
    next.href=next.dataset.url+'?'+new URLSearchParams({lat:center.lat.toFixed(6),lon:center.lng.toFixed(6),size});
    if(!outline) outline=L.rectangle(b,{color:'#c9f26a',weight:2,fillColor:'#c9f26a',fillOpacity:.12,interactive:false}).addTo(map);
    else outline.setBounds(b);
    if(!marker){
      marker=L.marker(center,{icon:centerIcon,draggable:true,title:t('Déplacer le centre de la zone','تحريك مركز المنطقة'),autoPan:true}).addTo(map);
      marker.on('drag',()=>{center=marker.getLatLng().wrap();center.lat=Math.max(-84,Math.min(84,center.lat));sync();});
    } else marker.setLatLng(center);
    if(!handle){
      handle=L.marker(b.getSouthEast(),{icon:resizeIcon,draggable:true,title:t('Redimensionner la zone (8 à 15 km)','تغيير حجم المنطقة (8 إلى 15 كم)')}).addTo(map);
      handle.on('drag',()=>{const p=handle.getLatLng();size=Math.max(8,Math.min(15,Math.round(Math.max(Math.abs(p.lat-center.lat)*222.64,Math.abs(p.lng-center.lng)*222.64*Math.cos(center.lat*Math.PI/180))*2)/2));sync();});
    }else handle.setLatLng(b.getSouthEast());
    target.dataset.selectionValid='true';
    target.dispatchEvent(new CustomEvent('zone-selection',{bubbles:true,detail:{lat:center.lat,lon:center.lng,size,valid:true}}));
  }
  function fit(){if(center)map.fitBounds(bounds(),{padding:[70,70],maxZoom:13,animate:!reduce});else map.setView([30.4,-9.65],10,{animate:!reduce});}
  function choose(point, recenter=true){center=L.latLng(Math.max(-84,Math.min(84,point.lat)),point.lng).wrap();sync();if(recenter)fit();}
  function setMode(value){mode=value;anchor=null;target.classList.toggle('drawing',value==='draw');document.querySelectorAll('[data-tool="move"],[data-tool="draw"]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.tool===value)));say(value==='draw'?t('Cliquez pour placer un coin, puis un second pour définir le carré (8–15 km). Échap pour annuler.','انقروا لتحديد زاوية ثم زاوية ثانية لرسم المربع (8–15 كم). Escape للإلغاء.'):'');}
  function drawTo(point){if(!anchor)return;center=L.latLng((anchor.lat+point.lat)/2,(anchor.lng+point.lng)/2);size=Math.max(8,Math.min(15,Math.round(Math.max(Math.abs(anchor.lat-point.lat)*111.32,Math.abs(anchor.lng-point.lng)*111.32*Math.cos(center.lat*Math.PI/180))*2)/2));sync();}
  map.on('click',event=>{if(mode==='draw'){if(!anchor)anchor=event.latlng;else{drawTo(event.latlng);setMode('move');fit();}}else choose(event.latlng,false);});
  map.on('mousemove',event=>{if(mode==='draw'&&anchor)drawTo(event.latlng);});
  document.querySelectorAll('[data-tool]').forEach(button=>button.addEventListener('click',async()=>{
    const tool=button.dataset.tool;
    if(tool==='move'||tool==='draw'){setMode(tool);target.focus();}
    if(tool==='clear'){
      [outline,marker,handle].forEach(layer=>{if(layer)map.removeLayer(layer);});outline=marker=handle=null;center=null;setMode('move');
      ['selected-area','map-area','coordinate-readout'].forEach(id=>document.getElementById(id).textContent='—');
      document.getElementById('selection-state').textContent=t('À définir','غير محددة');
      next.setAttribute('aria-disabled','true');next.setAttribute('tabindex','-1');target.dataset.selectionValid='false';
      say(t('Cliquez sur la carte ou recherchez un lieu pour définir votre zone.','انقروا على الخريطة أو ابحثوا عن مكان لتحديد منطقتكم.'));
    }
    if(tool==='fullscreen'){
      try{if(document.fullscreenElement)await document.exitFullscreen();else if(workspace.requestFullscreen)await workspace.requestFullscreen();else workspace.classList.toggle('expanded-map');}
      catch{workspace.classList.toggle('expanded-map');}
      map.invalidateSize();
    }
  }));
  document.addEventListener('keydown',e=>{if(e.key==='Escape'){setMode('move');workspace.classList.remove('expanded-map');document.getElementById('place-results').hidden=true;}});
  document.addEventListener('fullscreenchange',()=>map.invalidateSize());
  if(window.ResizeObserver)new ResizeObserver(()=>map.invalidateSize()).observe(target);
  document.querySelector('[data-map="in"]').onclick=()=>map.zoomIn();
  document.querySelector('[data-map="out"]').onclick=()=>map.zoomOut();
  document.querySelector('[data-map="fit"]').onclick=fit;
  map.on('zoomend',()=>{target.dataset.zoom=map.getZoom();document.querySelector('[data-map="in"]').disabled=map.getZoom()>=19;document.querySelector('[data-map="out"]').disabled=map.getZoom()<=2;});
  function applyInputs(){const lat=Number(latInput.value),lon=Number(lonInput.value);if(!latInput.value||!lonInput.value||!Number.isFinite(lat)||!Number.isFinite(lon)||Math.abs(lat)>84||Math.abs(lon)>180){error.hidden=false;error.textContent=t('Saisissez des coordonnées valides : latitude −84 à 84, longitude −180 à 180.','أدخلوا إحداثيات صحيحة: خط العرض من −84 إلى 84 وخط الطول من −180 إلى 180.');next.setAttribute('aria-disabled','true');target.dataset.selectionValid='false';return;}choose(L.latLng(lat,lon));}
  latInput.addEventListener('change',applyInputs);lonInput.addEventListener('change',applyInputs);
  sizeInput.addEventListener('input',()=>{size=Number(sizeInput.value);if(center)sync();});
  document.querySelectorAll('[data-size]').forEach(b=>b.addEventListener('click',()=>{size=Number(b.dataset.size);if(center)sync();else sizeInput.value=size;}));
  next.addEventListener('click',e=>{if(next.getAttribute('aria-disabled')==='true')e.preventDefault();});
  const tabs=[...document.querySelectorAll('.selection-tabs [role=tab]')];
  function selectTab(tab){tabs.forEach(b=>{b.setAttribute('aria-selected',String(b===tab));b.tabIndex=b===tab?0:-1;document.getElementById(b.getAttribute('aria-controls')).hidden=b!==tab;});}
  tabs.forEach((tab,index)=>{tab.onclick=()=>selectTab(tab);tab.onkeydown=e=>{if(['ArrowLeft','ArrowRight','Home','End'].includes(e.key)){e.preventDefault();const b=tabs[e.key==='Home'?0:e.key==='End'?1:1-index];selectTab(b);b.focus();}};});
  const search=document.getElementById('place-search'),query=document.getElementById('place-query'),results=document.getElementById('place-results');
  let requestId=0;
  query.addEventListener('input',()=>{requestId++;results.hidden=true;});
  search.addEventListener('submit',async e=>{
    e.preventDefault();const q=query.value.trim();if(q.length<3)return;
    const coords=q.match(/^(-?\d+(?:\.\d+)?)\s*[,;]\s*(-?\d+(?:\.\d+)?)$/);
    if(coords){latInput.value=coords[1];lonInput.value=coords[2];applyInputs();results.hidden=true;return;}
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
  sync();target.dataset.zoom=map.getZoom();
})();
