(() => {
  const one = selector => document.querySelector(selector);
  const all = selector => Array.from(document.querySelectorAll(selector));
  const rail = one("#rail");
  const toggle = one(".rail-toggle");
  const scrim = one(".scrim");
  const menus = all(".dash-bar details");
  function drawer(open) {
    rail.classList.toggle("open", open);
    toggle.setAttribute("aria-expanded", String(open));
    scrim.hidden = !open;
    if (open) rail.querySelector("nav a").focus();
    else toggle.focus();
  }
  toggle.onclick = () => drawer(true);
  scrim.onclick = () => drawer(false);
  rail.onclick = event => {
    if (event.target.closest("a") && rail.classList.contains("open")) drawer(false);
  };
  document.addEventListener("click", event => {
    menus.forEach(menu => {
      if (!menu.contains(event.target) || event.target.closest(".drop")) menu.open = false;
    });
  });
  document.addEventListener("keydown", event => {
    if (event.key !== "Escape") return;
    if (rail.classList.contains("open")) drawer(false);
    if (one(".dash-map.expanded")) one("#expand").click();
    menus.forEach(menu => { menu.open = false; });
  });

  const payload = one("#dashboard-data");
  if (!payload) {
    const region = one(".region");
    if (region) {
      one("[data-fit]").onclick = () => location.assign(region.dataset.dashboard + "#zones");
      all(".region [data-pick]").forEach(button => {
        button.onclick = () => {
          const picker = one("#history-zone");
          if (picker) {
            picker.selectedIndex = Number(button.dataset.pick);
            picker.form.requestSubmit();
          } else location.assign(region.dataset.dashboard + "#zone-" + button.dataset.pick);
        };
      });
    }
    return;
  }
  const { locations, satellite } = JSON.parse(payload.textContent);
  const rows = all("[data-zone]");
  const manager = one(".zone-manager");
  const chartBox = one(".history");
  const ranges = all("[data-days]");
  const demo = rail.hasAttribute("data-demo");
  let current = 0;
  let period = 30;
  let graph;
  let request;
  let focusMap;

  function select(index, focus = true) {
    current = index;
    if (manager) {
      rows.forEach((button,i) => button.closest("tr").classList.toggle("selected", focus && i === index));
      if (focus && focusMap) focusMap(index);
      return;
    }
    const location = locations[index];
    rows.forEach((row, i) => row.setAttribute("aria-pressed", String(i === index)));
    const list = one(".zones ol");
    const box = rows[index].getBoundingClientRect();
    const bounds = list.getBoundingClientRect();
    if (box.top < bounds.top || box.bottom > bounds.bottom) {
      list.scrollTop += box.top - bounds.top;
    }
    if (focus && focusMap) focusMap(index);
    if (!chartBox) return;
    one("#station").textContent = location.name;
    one("#reading").textContent = rows[index].querySelector(".measure")?.textContent || "";
    draw();
  }
  rows.forEach((row, i) => { row.onclick = () => select(i); });
  all("[data-pick]").forEach(button => {
    button.onclick = event => {
      if (manager) event.preventDefault();
      select(Number(button.dataset.pick));
    };
  });
  ranges.forEach(button => {
    button.onclick = () => {
      period = Number(button.dataset.days);
      ranges.forEach(other => other.setAttribute("aria-pressed", String(other === button)));
      draw();
    };
  });

  async function draw() {
    const location = locations[current];
    request?.abort();
    request = new AbortController();
    const { signal } = request;
    graph?.destroy();
    graph = null;
    const canvas = one(".plot canvas");
    const retry = one(".plot button");
    const empty = one(".plot p");
    canvas.hidden = empty.hidden = retry.hidden = true;
    chartBox.setAttribute("aria-busy", "true");
    try {
      if (!location.values && location.series) {
        const response = await fetch(location.series, { signal });
        if (!response.ok) throw new Error("series");
        const data = await response.json();
        if (signal.aborted) return;
        location.values = data.values;
      }
      const points = (location.values || []).slice(-period);
      const last = points.findLastIndex(p => p.value != null);
      if (last < 0) {
        empty.hidden = false;
        return;
      }
      await document.fonts.ready;
      if (signal.aborted) return;
      const color = getComputedStyle(rows[current]).getPropertyValue("--dot").trim();
      graph = drawReadingChart(canvas, points, color, demo);
    } catch {
      if (!signal.aborted) {
        canvas.hidden = true;
        retry.hidden = false;
        retry.onclick = draw;
      }
    } finally {
      if (!signal.aborted) chartBox.removeAttribute("aria-busy");
    }
  }

  function createMap() {
    const panel = one(".dash-map");
    const el = one("#sea-map");
    const map = L.map(el, { zoomControl: false, scrollWheelZoom: false, zoomSnap: .25, minZoom: 4, maxZoom: 16 });
    map.attributionControl.setPrefix(false);
    L.control.scale({
      imperial: false,
      position: document.documentElement.dir === "rtl" ? "bottomright" : "bottomleft",
    }).addTo(map);
    const bounds = L.latLngBounds([]);
    const outlines = [];
    const markers = locations.map((place, i) => {
      const center = [place.lat, place.lon];
      const dy = place.size / 222.64;
      const dx = dy / Math.cos(place.lat * Math.PI / 180);
      const square = [[place.lat - dy, place.lon - dx], [place.lat + dy, place.lon + dx]];
      bounds.extend(square);
      const color = getComputedStyle(rows[i]).getPropertyValue("--dot").trim();
      outlines.push(L.rectangle(square, { color, fillOpacity: .19, weight: 2, interactive: false }).addTo(map));
      const number = document.createElement("span");
      number.className = "number signal-" + place.status;
      number.textContent = i + 1;
      const label = document.createElement("span");
      label.textContent = place.name;
      const marker = L.marker(center, {
        icon: L.divIcon({ html: number, className: "station", iconSize: [31,31] }),
        title: place.name + " · " + place.label, riseOnHover: true,
      }).addTo(map);
      marker.bindTooltip(label, { permanent: locations.length <= 5, direction: el.clientWidth > 550 ? "right" : "auto", offset: [33,0],
        className: "station-label", opacity: 1 });
      marker.on("click", () => select(i));
      return marker;
    });
    const fit = () => map.fitBounds(bounds, {
      paddingTopLeft: [38, el.clientWidth < 550 ? 64 : 38],
      paddingBottomRight: [38,38], maxZoom: 11, animate: false,
    });
    fit();
    if (manager) {
      manager.addEventListener("zones-filter", () => {
        const visible = L.latLngBounds([]);
        rows.forEach((button, i) => {
          const hidden = button.closest("tr").hidden;
          for (const layer of [markers[i], outlines[i]]) {
            if (hidden) layer.remove();
            else layer.addTo(map);
          }
          if (!hidden) visible.extend(outlines[i].getBounds());
        });
        if (visible.isValid()) map.fitBounds(visible, {
          paddingTopLeft: [42, el.clientWidth < 550 ? 64 : 26],
          paddingBottomRight: [42,26], maxZoom: 11, animate: false,
        });
      });
    }
    one("[data-fit]").onclick = fit;
    focusMap = i => {
      if (manager) {
        if (!map.hasLayer(markers[i])) manager.dispatchEvent(new Event("zones-clear"));
        map.fitBounds(outlines[i].getBounds(), { padding: [75,75], maxZoom: 11, animate: false });
        if (!panel.classList.contains("expanded")) panel.scrollIntoView({block:"nearest"});
      }
      const point = markers[i].getLatLng();
      markers.forEach((marker, j) => marker.setZIndexOffset(i === j ? 500 : 0));
      map.panInside(point, { padding: [70,75], animate: false });
      markers[i].openTooltip();
    };
    const projection = L.CRS.EPSG3857.projection;
    const imageBounds = L.latLngBounds(
      projection.unproject(L.point(-1280174.1441, 3428158.5705)),
      projection.unproject(L.point(-940649.6972, 3636400.2312))
    );
    const imagery = L.layerGroup().addTo(map);
    const attribution = '<a href="https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9">Esri World Imagery</a>';
    const backdrop = map.createPane("backdrop");
    backdrop.style.zIndex = 190;
    L.imageOverlay(el.dataset.coast, imageBounds, { pane: "backdrop", attribution, interactive: false }).addTo(imagery);
    if (satellite) {
      L.tileLayer(satellite, { maxZoom: 16, attribution }).addTo(imagery)
        .on("tileerror", () => { if (!imageBounds.contains(map.getBounds())) one(".map-issue").hidden = false; })
        .on("tileload", () => { one(".map-issue").hidden = true; });
    }
    map.createPane("land").style.zIndex = 210;
    const plan = L.layerGroup();
    const base = one("#basemap");
    base.onclick = async () => {
      const showImage = !map.hasLayer(imagery);
      if (!showImage && !plan.getLayers().length) {
        base.disabled = true;
        try {
          const response = await fetch(el.dataset.land);
          if (!response.ok) throw new Error("land");
          L.geoJSON(await response.json(), { interactive: false, pane: "land",
            style: { fillColor: "#e6e6d0", weight: 1, fillOpacity: 1, color: "#b5c5a6" },
            attribution: '<a href="https://www.naturalearthdata.com/">Natural Earth</a>',
          }).addTo(plan);
        } catch {
          one(".map-issue").hidden = false;
          return;
        } finally { base.disabled = false; }
      }
      one(".map-issue").hidden = true;
      map.removeLayer(showImage ? plan : imagery);
      map.addLayer(showImage ? imagery : plan);
      base.setAttribute("aria-pressed", String(showImage));
      base.children[1].hidden = !showImage;
      base.children[2].hidden = showImage;
    };
    one("#expand").onclick = event => {
      const full = panel.classList.toggle("expanded");
      event.currentTarget.setAttribute("aria-pressed", String(full));
      map.invalidateSize();
    };
    one(".zoom button:first-child").onclick = () => map.zoomIn();
    one(".zoom button:last-child").onclick = () => map.zoomOut();
    let narrow = el.clientWidth <= 550;
    new ResizeObserver(() => {
      map.invalidateSize();
      if (narrow !== (el.clientWidth <= 550)) {
        narrow = !narrow;
        markers.forEach(marker => { marker.getTooltip().options.direction = narrow ? "auto" : "right"; });
        fit();
      }
    }).observe(el);
  }
  const index = Number(location.hash.match(/^#zone-(\d+)$/)?.[1]);
  select(rows[index] ? index : 0, false);
  if (window.L) createMap();
  else one(".map-issue").hidden = false;
})();
