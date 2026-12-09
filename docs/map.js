// The map under each cuisine's rankings: a free map (Leaflet over OpenStreetMap tiles), Google's map,
// or both side by side, with the MTA subway. Ported from nyc-deals' docs/app.js; Leaflet, subway.json,
// google-map.html and google-map.js are copied unchanged from nyc-deals (keep them identical).
//
// A page calls RankMap.mount({...}) once and map.update(filteredRows, fitKey) after each filter change.
// Leaflet and the subway load only when the map is open. Only rows with coordinates are drawn, and the
// pipeline publishes coordinates only for a trusted Google match (pipeline.write_dashboard_data).
(function () {
  "use strict";

  // ---------------------------------------------------------------- pure (tested under node)

  /** Rows the map can place: both coordinates known. A null coordinate is unknown, never 0,0. */
  function onMap(rows) {
    return rows.filter((r) => Number.isFinite(r.lat) && Number.isFinite(r.lng));
  }

  /** The lines the "Subway" choice asks for: "all", "123456" (the 1/2/3 and 4/5/6) or "off". */
  const SUBWAY_CHOICES = { all: null, "123456": ["1", "2", "3", "4", "5", "6"], off: [] };

  /** Which map to show: the free one (OpenStreetMap), Google's, or both side by side. */
  const MAP_ENGINES = ["free", "google", "both"];

  /** Where a map should look for these rows, and a key that changes only when that should change:
   * one restaurant up close, else the box around every row. Null with no rows. */
  function mapFit(placed, key) {
    if (!placed.length) return null;
    if (placed.length === 1) return { key, center: [placed[0].lat, placed[0].lng], zoom: 16 };
    const lats = placed.map((r) => r.lat), lngs = placed.map((r) => r.lng);
    return { key, bounds: [[Math.min(...lats), Math.min(...lngs)], [Math.max(...lats), Math.max(...lngs)]] };
  }

  /** The subway layer for a choice: the lines drawn and the stations shown, each station keeping only
   * the chosen routes. Routes are display names, so the S shuttles share one label. */
  function subwayLayer(subway, choice) {
    const only = SUBWAY_CHOICES[choice];
    if (!subway || (only && only.length === 0)) return { lines: [], stations: [] };
    const keep = (r) => !only || only.includes(r);
    const name = (r) => (subway.routes[r] ? subway.routes[r].name : r);
    const lines = subway.lines.filter((l) => keep(l.route)).map((l) => ({ ...l, color: subway.routes[l.route]?.color || "#808183" }));
    const stations = [];
    for (const s of subway.stations) {
      const routes = s.routes.filter(keep);
      if (routes.length) stations.push({ ...s, label: [...new Set(routes.map(name))].join(" ") });
    }
    return { lines, stations };
  }

  /** A dot's band, from the row's Rating Percentile in its own list: "top" (top 10%), "high" (top 25%),
   * "rest", "unrated" (no Composite rating: not ranked, so never coloured as if it were), or "visited". */
  function band(r) {
    if (r.visited) return "visited";
    if (r.composite_rating == null || r.rating_percentile == null) return "unrated";
    if (r.rating_percentile >= 90) return "top";
    if (r.rating_percentile >= 75) return "high";
    return "rest";
  }

  /** Draw order: unrated first, best last, so the best dot sits on top where dots overlap. */
  function drawOrder(rows) {
    return [...rows].sort((a, b) => (a.rating_percentile ?? -1) - (b.rating_percentile ?? -1));
  }

  /** A dot's card: name, neighborhood, rating line, price and status. Null and missing stay unsaid. */
  function popupText(r) {
    const rating = r.composite_rating == null
      ? "Unrated: no trusted rating source"
      : `Composite ${r.composite_rating.toFixed(2)}` +
        (r.rating_percentile != null ? ` · top ${Math.max(1, Math.round(100 - r.rating_percentile))}% of this list` : "") +
        (r.sources ? ` · ${r.sources}` : "");
    const price = r.price_str || (r.min_price ? `$${r.min_price}` : r.price_level) || null;
    const status = r.closed ? "Closed" : r.temporarily_closed ? "Temporarily closed" : null;
    return { title: r.name, hood: r._hood || null, rating, price, status, visited: Boolean(r.visited) };
  }

  /** Google Maps for a trusted place_id; null without one. */
  function googleUrl(r) {
    if (!r.place_id) return null;
    return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(r.name)}&query_place_id=${encodeURIComponent(r.place_id)}`;
  }

  const pure = { onMap, SUBWAY_CHOICES, MAP_ENGINES, mapFit, subwayLayer, band, drawOrder, popupText, googleUrl };

  // ---------------------------------------------------------------- browser
  const NYC = [[40.70, -74.02], [40.88, -73.86]];
  const BAND_VAR = { top: "--accent-primary", high: "--accent-secondary", rest: "--text-dim", unrated: "--border-strong", visited: "--accent-positive" };
  const KEYS = { open: "rankings.map.open", engine: "rankings.map.engine", subway: "rankings.map.subway" };
  const store = {
    get: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
    set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* storage blocked: fine */ } },
  };

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function mount(opts) {
    const base = opts.base || "../";
    const $ = (id) => document.getElementById(id);
    const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    const dark = () => document.documentElement.classList.contains("dark-mode");
    const colour = (r) => css(BAND_VAR[band(r)]);
    const state = {
      open: store.get(KEYS.open) !== "no",
      engine: MAP_ENGINES.includes(store.get(KEYS.engine)) ? store.get(KEYS.engine) : "free",
      subway: store.get(KEYS.subway) in SUBWAY_CHOICES ? store.get(KEYS.subway) : "all",
      rows: [], fitKey: "",
    };
    const map = { ready: null, L: null, m: null, places: null, subway: null, subwayData: null, drawnSubway: null, fitKey: null, me: null };
    const gmap = { started: false, ready: false, last: null, rows: [], shown: null };
    const shows = (engine) => state.engine === engine || state.engine === "both";
    let subwayLoad = null;
    const loadSubway = () => (subwayLoad ||= fetch(base + "subway.json").then((r) => (r.ok ? r.json() : null)).catch(() => null)
      .then((sub) => { map.subwayData = sub; return sub; }));
    const note = (t) => { $("map-note").textContent = t; };

    function loadLeaflet() {
      if (map.ready) return map.ready;
      const LEAFLET = base + "vendor/leaflet-1.9.4/";
      const link = document.createElement("link");
      link.rel = "stylesheet"; link.href = LEAFLET + "leaflet.css";
      document.head.append(link);
      const js = new Promise((ok, fail) => {
        const tag = document.createElement("script");
        tag.src = LEAFLET + "leaflet.js"; tag.onload = ok; tag.onerror = () => fail(new Error("leaflet"));
        document.head.append(tag);
      });
      map.ready = Promise.all([js, loadSubway()]).then(setUpMap);
      map.ready.catch(() => { map.ready = null; });
      return map.ready;
    }

    function setUpMap() {
      const L = (map.L = globalThis.L);
      const m = (map.m = L.map("map", { zoomControl: true, attributionControl: true }).fitBounds(NYC));
      m.attributionControl.setPrefix('<a href="https://leafletjs.com" target="_blank" rel="noopener">Leaflet</a>');   // the credit, without its flag
      m.createPane("subway").style.zIndex = 350;   // under the restaurants (overlayPane is 400)
      // OpenStreetMap's own tiles: free, no key, for light use with the attribution shown (CARTO's began asking
      // for a key in 2026). Their policy wants the site's address in the Referer, which browsers send by default.
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19, referrerPolicy: "strict-origin-when-cross-origin",
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · Subway: MTA',
      }).addTo(m);
      map.subway = L.layerGroup().addTo(m);
      map.places = L.featureGroup().addTo(m);
      m.on("zoomend", drawSubway);
      m.on("locationfound", (e) => {
        if (map.me) map.me.remove();
        map.me = L.circleMarker(e.latlng, { radius: 7, color: "#fff", weight: 2, fillColor: "#2a7de1", fillOpacity: 1 }).addTo(m);
        $("near-me").disabled = false;
      });
      m.on("locationerror", () => { $("near-me").disabled = false; note("Your location isn't available. Check the browser's permission for this site."); });
    }

    function drawSubway() {
      const L = map.L, zoom = map.m.getZoom();
      const key = `${state.subway}|${zoom >= 13}`;
      if (map.drawnSubway === key) return;
      map.drawnSubway = key;
      map.subway.clearLayers();
      const { lines, stations } = subwayLayer(map.subwayData, state.subway);
      for (const l of lines) L.polyline(l.path, { pane: "subway", color: l.color, weight: 3, opacity: 0.85, interactive: false }).addTo(map.subway);
      if (zoom < 13) return;   // stations only when close enough to read them
      for (const s of stations) {
        L.circleMarker([s.lat, s.lng], { pane: "subway", radius: 3.5, color: "#1d1b17", weight: 1.5, fillColor: "#fff", fillOpacity: 1 })
          .bindTooltip(el("span", "", `${s.name} · ${s.label}`), { direction: "top", offset: [0, -4] }).addTo(map.subway);
      }
    }

    function popup(r) {
      const t = popupText(r);
      const box = el("div", "rm-pop");
      box.append(el("strong", "", t.title));
      if (t.hood) box.append(el("div", "rm-pop-dim", t.hood));
      box.append(el("div", "rm-pop-rating", t.rating));
      if (t.price) box.append(el("div", "", t.price));
      if (t.status) box.append(el("div", "rm-pop-status", t.status));
      if (t.visited) box.append(el("div", "rm-pop-visited", "Visited ✓"));
      const links = el("div", "rm-pop-links");
      if (r.place_id) {
        const a = el("a", "", "Show in the table");
        a.href = `#place=${encodeURIComponent(r.place_id)}`;
        a.addEventListener("click", () => {
          hideCard();
          setTimeout(() => { const t = document.getElementById("data-table"); if (t) t.scrollIntoView({ block: "start" }); }, 0);
        });
        links.append(a);
      }
      const g = googleUrl(r);
      if (g) {
        const a = el("a", "", "Google Maps");
        a.href = g; a.target = "_blank"; a.rel = "noopener";
        links.append(links.childNodes.length ? " · " : "", a);
      }
      if (links.childNodes.length) box.append(links);
      return box;
    }

    // ------------------------------------------------ Google's map (google-map.html in an iframe)
    function startGoogle() {
      if (gmap.started) return;
      gmap.started = true;
      addEventListener("message", (e) => {
        if (e.origin !== location.origin || e.source !== $("gmap").contentWindow || !e.data) return;
        const m = e.data;
        if (m.type === "gmap:ready") { gmap.ready = true; if (gmap.last) $("gmap").contentWindow.postMessage(gmap.last, location.origin); }
        if (m.type === "gmap:status") note(m.text);
        if (m.type === "gmap:located") {
          $("near-me").disabled = false;
          if (!m.ok) note("Your location isn't available. Check the browser's permission for this site.");
        }
        if (m.type === "gmap:click" && gmap.rows[m.id]) showCard(gmap.rows[m.id]);
      });
      $("gmap").src = base + "google-map.html?v=3";
    }

    // A Google dot's card, over the map: the same box the free map's popup shows.
    function showCard(r) {
      gmap.shown = r;
      $("map-card-body").replaceChildren(popup(r));
      $("map-card").hidden = false;
    }
    function hideCard() {
      gmap.shown = null;
      $("map-card-body").replaceChildren();
      $("map-card").hidden = true;
    }

    async function drawGoogle(placed, fit) {
      startGoogle();
      const sub = await loadSubway();
      if (!state.open || !shows("google")) return;
      const { lines, stations } = subwayLayer(sub, state.subway);
      gmap.rows = placed;
      if (gmap.shown && !placed.includes(gmap.shown)) hideCard();
      gmap.last = {
        type: "gmap:show", subwayKey: state.subway, lines, stations, fit, me: null,
        dots: placed.map((r, id) => ({ id, lat: r.lat, lng: r.lng, title: r.name, color: colour(r), size: 7 })),
      };
      if (gmap.ready) $("gmap").contentWindow.postMessage(gmap.last, location.origin);
    }

    async function draw() {
      for (const b of $("map-box").querySelectorAll("[data-engine]")) b.setAttribute("aria-pressed", String(b.dataset.engine === state.engine));
      $("map-toggle").textContent = state.open ? "Hide map" : "Show map";
      $("map-toggle").setAttribute("aria-expanded", String(state.open));
      $("map-box").hidden = !state.open;
      if (!state.open) return;
      note("");
      $("map").hidden = !shows("free");
      $("gmap").hidden = !shows("google");
      $("maps").classList.toggle("both", state.engine === "both");
      const rows = state.rows;
      const placed = drawOrder(onMap(rows));
      // Refit when what's asked for changes (a borough, a neighborhood, a linked restaurant), not on every tweak.
      const fit = mapFit(placed, state.fitKey);
      const missing = rows.length - placed.length;
      if (missing) note(`${missing} of ${rows.length} aren't on the map: no trusted Google location.`);
      if (shows("google")) drawGoogle(placed, fit); else hideCard();
      if (!shows("free")) return;
      try { await loadLeaflet(); } catch {
        note("The map could not be loaded. Try again in a minute; the table below still works.");
        return;
      }
      if (!state.open || !shows("free")) return;
      const L = map.L;
      map.m.invalidateSize();
      drawSubway();
      map.places.clearLayers();
      const edge = dark() ? "#15110d" : "#FFFCF6";
      for (const r of placed) {
        L.circleMarker([r.lat, r.lng], { radius: 7, weight: 2, color: edge, fillColor: colour(r), fillOpacity: 0.95 })
          .bindPopup(popup(r), { maxWidth: 280 })
          .bindTooltip(el("span", "", r.name), { direction: "top", offset: [0, -6] })
          .addTo(map.places);
      }
      if (fit && fit.key !== map.fitKey) {
        map.fitKey = fit.key;
        if (fit.center) map.m.setView(fit.center, fit.zoom);
        else map.m.fitBounds(fit.bounds, { padding: [24, 24], maxZoom: 16 });
      }
    }

    // Controls. Each choice is remembered across every cuisine's page.
    $("map-toggle").addEventListener("click", () => {
      state.open = !state.open;
      store.set(KEYS.open, state.open ? "yes" : "no");
      draw();
    });
    $("subway").value = state.subway;
    $("subway").addEventListener("change", (e) => {
      state.subway = e.target.value;
      store.set(KEYS.subway, state.subway);
      if (map.m) { map.drawnSubway = null; drawSubway(); }
      if (gmap.started) draw();
    });
    $("near-me").addEventListener("click", () => {
      const free = shows("free") && map.m, google = shows("google") && gmap.ready;
      if (!free && !google) return;
      $("near-me").disabled = true;
      if (free) map.m.locate({ setView: true, maxZoom: 15, timeout: 10000 });
      if (google) $("gmap").contentWindow.postMessage({ type: "gmap:locate" }, location.origin);
    });
    $("map-card-close").addEventListener("click", hideCard);
    for (const b of $("map-box").querySelectorAll("[data-engine]")) b.addEventListener("click", () => {
      state.engine = b.dataset.engine;
      store.set(KEYS.engine, state.engine);
      draw().then(() => { if (map.m) map.m.invalidateSize(); });
    });

    return {
      /** Redraw for these rows. fitKey changes only when the map should re-centre. */
      update(rows, fitKey) {
        state.rows = rows;
        state.fitKey = fitKey || "";
        draw().catch(() => note("The map could not be drawn; the table below still works."));
      },
      /** Recolour after a theme change. */
      restyle() { if (state.open) draw().catch(() => {}); },
    };
  }

  const api = { ...pure, mount };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  globalThis.RankMap = api;
})();
