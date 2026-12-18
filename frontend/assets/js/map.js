(() => {
  const target = document.querySelector(".zone-map");
  const payload = document.getElementById("map-data");
  if (!target || !payload || !window.L) return;

  const data = JSON.parse(payload.textContent);
  const coverage = L.latLngBounds(data.bounds);
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const map = L.map(target, {
    zoomControl: false, scrollWheelZoom: false, minZoom: 4, maxZoom: 12,
    zoomAnimation: !reduce, fadeAnimation: !reduce, markerZoomAnimation: !reduce,
  });
  const panel = target.closest(".map-panel");
  const controls = panel.querySelector(".map-controls");
  const fallback = target.querySelector(".map-fallback");
  const countries = map.createPane("land");
  countries.style.zIndex = "220";
  countries.style.pointerEvents = "none";
  const imagery = map.createPane("imagery");
  imagery.style.zIndex = "230";
  imagery.style.pointerEvents = "none";
  map.attributionControl.setPrefix(false);
  map.attributionControl.addAttribution('<a href="https://www.naturalearthdata.com/">Natural Earth</a>');
  L.control.scale({ imperial: false }).addTo(map);

  const colors = { normal: "#205b41", watch: "#704a10", priority: "#912f25",
    pending: "#23576c", nodata: "#4b5e69", insufficient: "#4b5e69" };
  function boundsFor(lat, lon, size) {
    const y = size / 222.64;
    const x = y / Math.cos(lat * Math.PI / 180);
    return [[lat - y, lon - x], [lat + y, lon + x]];
  }
  function pinIcon(status, location) {
    const node = document.createElement(location ? "a" : "span");
    node.className = "map-pin status-" + status;
    if (location) {
      node.href = location.url;
      node.setAttribute("aria-label", location.name + " · " + location.label);
    } else node.setAttribute("aria-hidden", "true");
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "icon");
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", target.dataset.icons + "#" + (location ? status : "pin"));
    svg.append(use);
    node.append(svg);
    return L.divIcon({ html: node, className: "coast-marker", iconSize: [44, 44], iconAnchor: [22, 22] });
  }

  const placed = L.latLngBounds([]);
  let activeBounds = coverage;
  L.rectangle(coverage, { color: "#356358", fill: false, weight: 2, dashArray: "6 6", interactive: false }).addTo(map);
  data.locations.forEach(location => {
    const square = boundsFor(location.lat, location.lon, location.size);
    L.rectangle(square, { color: colors[location.status], fillOpacity: .17, weight: 2, interactive: false }).addTo(map);
    L.marker([location.lat, location.lon], { icon: pinIcon(location.status, location), keyboard: false }).addTo(map);
    placed.extend(square);
  });
  if (placed.isValid()) activeBounds = placed;

  function fit() {
    map.fitBounds(activeBounds, { maxZoom: 9, padding: [23, 23], animate: false });
  }
  fit();
  controls.hidden = false;
  controls.querySelector('[data-map-action="in"]').addEventListener("click", () => map.zoomIn());
  controls.querySelector('[data-map-action="out"]').addEventListener("click", () => map.zoomOut());
  controls.querySelector('[data-map-action="fit"]').addEventListener("click", fit);
  const projection = L.CRS.EPSG3857.projection;
  const satelliteBounds = L.latLngBounds(
    projection.unproject(L.point(-1280174.1441, 3428158.5705)),
    projection.unproject(L.point(-940649.6972, 3636400.2312)),
  );
  const satellite = L.imageOverlay(target.dataset.satellite, satelliteBounds, {
    pane: "imagery",
    attribution: '<a href="https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9">Esri World Imagery</a>',
  });
  const layerButton = controls.querySelector('[data-map-action="satellite"]');
  if (data.demo) {
    satellite.addTo(map);
    layerButton.hidden = true;
    map.setMaxBounds(satelliteBounds);
    map.options.maxBoundsViscosity = 1;
    const constrainViewport = () => {
      const minimum = map.getBoundsZoom(satelliteBounds, true);
      map.setMinZoom(minimum);
      if (map.getZoom() < minimum) map.setZoom(minimum);
      map.panInsideBounds(satelliteBounds, { animate: false });
    };
    map.setView([30.4, -9.8], 9, { animate: false });
    constrainViewport();
    map.on("resize", constrainViewport);
    if (window.ResizeObserver) new ResizeObserver(() => map.invalidateSize()).observe(target);
  }
  layerButton.addEventListener("click", () => {
    if (map.hasLayer(satellite)) {
      map.removeLayer(satellite);
      layerButton.setAttribute("aria-pressed", "false");
      fit();
    } else {
      satellite.addTo(map);
      layerButton.setAttribute("aria-pressed", "true");
      if (!map.getBounds().intersects(satelliteBounds) || map.getZoom() < 8) {
        map.fitBounds(satelliteBounds, { animate: false });
      }
    }
  });
  fetch(target.dataset.land)
    .then(response => {
      if (!response.ok) throw new Error("map");
      return response.json();
    })
    .then(land => {
      L.geoJSON(land, {
        pane: "land", interactive: false,
        style: { fillColor: "#EEF0E9", fillOpacity: 1, weight: 1, color: "#5F857C" },
      }).addTo(map);
      fallback.hidden = true;
    })
    .catch(() => { fallback.hidden = false; });

  if (!data.editor) return;
  const latitude = document.getElementById("id_latitude");
  const longitude = document.getElementById("id_longitude");
  const size = document.getElementById("id_size");
  const output = document.getElementById("box-size");
  let marker;
  let outline;

  function number(value) {
    return Number(value.replace(/[٠-٩۰-۹]/g, digit => String(digit.charCodeAt(0) & 15))
      .replace(/[٫,]/g, ".").replace("−", "-"));
  }
  function update(recenter) {
    output.value = size.value + " × " + size.value + " km";
    const lat = number(latitude.value);
    const lon = number(longitude.value);
    if (!latitude.value.trim() || !longitude.value.trim() ||
        !Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 85 || Math.abs(lon) > 180) {
      if (marker) map.removeLayer(marker);
      if (outline) map.removeLayer(outline);
      marker = outline = undefined;
      activeBounds = coverage;
      if (data.demo) {
        target.dataset.selectionValid = "false";
        target.dispatchEvent(new CustomEvent("zone-selection", { bubbles: true, detail: { valid: false } }));
      }
      return;
    }
    const point = L.latLng(lat, lon);
    const bounds = boundsFor(lat, lon, Number(size.value));
    if (data.demo) {
      const valid = satelliteBounds.contains(L.latLngBounds(bounds));
      target.dataset.selectionValid = String(valid);
      target.dispatchEvent(new CustomEvent("zone-selection", { bubbles: true, detail: { valid, lat, lon, size: Number(size.value) } }));
      if (!valid) {
        if (marker) map.removeLayer(marker);
        if (outline) map.removeLayer(outline);
        marker = outline = undefined;
        return;
      }
    }
    if (!marker) {
      marker = L.marker(point, { draggable: true, keyboard: false, icon: pinIcon("pending") }).addTo(map);
      marker.on("drag", () => choose(marker.getLatLng(), false));
    } else if (!marker.getLatLng().equals(point, .000001)) marker.setLatLng(point);
    if (!outline) outline = L.rectangle(bounds, { color: data.demo ? "#C9F26A" : "#123D33", weight: data.demo ? 3 : 2, fillOpacity: .20, interactive: false }).addTo(map);
    else outline.setBounds(bounds);
    activeBounds = L.latLngBounds(bounds);
    if (recenter) fit();
  }
  function choose(point, recenter) {
    latitude.value = point.lat.toFixed(6);
    longitude.value = point.lng.toFixed(6);
    update(recenter);
  }
  latitude.addEventListener("change", () => update(true));
  longitude.addEventListener("change", () => update(true));
  size.addEventListener("input", () => update(false));
  map.on("click", event => choose(event.latlng, map.getZoom() < 7));
  update(Boolean(latitude.value && longitude.value));
})();
