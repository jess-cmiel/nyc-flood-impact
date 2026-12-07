import "./styles.css";
import maplibregl from "maplibre-gl";
import { MapboxOverlay } from "@deck.gl/mapbox";
import { GeoJsonLayer, ScatterplotLayer } from "@deck.gl/layers";

const NYC = {
  center: [-73.95, 40.72],
  zoom: 10.2,
};

const state = {
  scenario: "earth2-live",
  percentile: 50,
  selectedId: null,
  assets: [],
  diagnostics: {
    fn311: false,
    xray: false,
    delta: false,
    timestep: 12,
  },
};

const assetsUrlCandidates = [
  "/product_assets/decision_desk_shortlist.geojson",
  "../figures/product_assets/decision_desk_shortlist.geojson",
  "/figures/product_assets/decision_desk_shortlist.geojson",
];

const extentUrl = (pct) => `/tiles/vector/extent_p${pct}.geojson`;

function depthColor(pct) {
  if (pct <= 10) return [43, 140, 190, 160];
  if (pct <= 50) return [11, 110, 79, 180];
  return [166, 54, 38, 190];
}

async function fetchFirstJson(urls) {
  for (const url of urls) {
    try {
      const res = await fetch(url);
      if (!res.ok) continue;
      const data = await res.json();
      if (data && data.type === "FeatureCollection") return data;
    } catch {
      /* try next */
    }
  }
  return { type: "FeatureCollection", features: [] };
}

function assetRows(fc) {
  return (fc.features || []).map((f, i) => {
    const p = f.properties || {};
    const id = String(p.id || p.facility_id || p.name || i);
    const name = p.name || p.label || p.facility_name || id;
    const depth = Number(p.max_flood_depth_m ?? p.max_depth_m ?? p.depth_m ?? NaN);
    const exceed = Number(p.ensemble_exceedance ?? p.exceedance ?? p.p_exceed ?? NaN);
    const coords = f.geometry?.type === "Point" ? f.geometry.coordinates : null;
    return { id, name, depth, exceed, coords, feature: f };
  });
}

function renderTable(rows) {
  const tbody = document.querySelector("#assets-table tbody");
  tbody.innerHTML = "";
  const sorted = [...rows].sort((a, b) => (b.depth || -1) - (a.depth || -1));
  for (const row of sorted.slice(0, 80)) {
    const tr = document.createElement("tr");
    if (row.id === state.selectedId) tr.classList.add("selected");
    tr.dataset.id = row.id;
    tr.innerHTML = `
      <td>${escapeHtml(row.name)}</td>
      <td>${Number.isFinite(row.depth) ? row.depth.toFixed(2) + " m" : "—"}</td>
      <td>${Number.isFinite(row.exceed) ? (row.exceed * 100).toFixed(0) + "%" : "—"}</td>
    `;
    tr.addEventListener("click", () => {
      state.selectedId = row.id;
      renderTable(state.assets);
      if (row.coords) {
        map.flyTo({ center: row.coords, zoom: Math.max(map.getZoom(), 13), essential: true });
      }
      syncDeck();
    });
    tbody.appendChild(tr);
  }
}

function escapeHtml(s) {
  return String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

const map = new maplibregl.Map({
  container: "map",
  style: {
    version: 8,
    sources: {
      basemap: {
        type: "raster",
        tiles: [
          "https://basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}.png",
        ],
        tileSize: 256,
        attribution: "© OpenStreetMap © CARTO",
      },
    },
    layers: [{ id: "basemap", type: "raster", source: "basemap" }],
  },
  center: NYC.center,
  zoom: NYC.zoom,
  attributionControl: true,
});

const overlay = new MapboxOverlay({ interleaved: true, layers: [] });
map.addControl(overlay);
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");

let extentFc = { type: "FeatureCollection", features: [] };

function buildLayers() {
  const pct = state.percentile;
  const color = depthColor(pct);
  const layers = [
    new GeoJsonLayer({
      id: `extent-p${pct}`,
      data: extentFc,
      filled: true,
      stroked: false,
      getFillColor: color,
      getPointRadius: 45,
      pointRadiusUnits: "meters",
      opacity: 0.85,
      pickable: true,
    }),
    new ScatterplotLayer({
      id: "assets",
      data: state.assets.filter((a) => a.coords),
      getPosition: (d) => d.coords,
      getRadius: (d) => (d.id === state.selectedId ? 120 : 70),
      radiusUnits: "meters",
      getFillColor: (d) =>
        d.id === state.selectedId ? [11, 110, 79, 230] : [21, 32, 40, 200],
      pickable: true,
      onClick: (info) => {
        if (!info.object) return;
        state.selectedId = info.object.id;
        renderTable(state.assets);
        syncDeck();
      },
    }),
  ];
  if (state.diagnostics.fn311) {
    layers.push(
      new ScatterplotLayer({
        id: "fn311-stub",
        data: [],
        getPosition: (d) => d,
        getRadius: 20,
      })
    );
  }
  return layers;
}

function syncDeck() {
  overlay.setProps({ layers: buildLayers() });
}

async function loadExtent() {
  const fc = await fetchFirstJson([
    extentUrl(state.percentile),
    `/tiles/cogs/hmax_p${state.percentile}.tif.json`,
  ]);
  // Empty FeatureCollection is valid — do not throw.
  extentFc = fc?.type === "FeatureCollection" ? fc : { type: "FeatureCollection", features: [] };
  syncDeck();
}

async function boot() {
  const assetsFc = await fetchFirstJson(assetsUrlCandidates);
  state.assets = assetRows(assetsFc);
  renderTable(state.assets);
  await loadExtent();
  syncDeck();
}

map.on("load", () => {
  boot().catch((err) => {
    console.warn("Decision Desk boot warning:", err);
    extentFc = { type: "FeatureCollection", features: [] };
    syncDeck();
  });
});

document.querySelectorAll("[data-scenario]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-scenario]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.scenario = btn.dataset.scenario;
    // Historical Ida uses same depth stack in research scaffold; live swaps when available.
    loadExtent();
  });
});

document.querySelectorAll("[data-pct]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-pct]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.percentile = Number(btn.dataset.pct);
    loadExtent();
  });
});

const drawerToggle = document.getElementById("drawer-toggle");
const drawerBody = document.querySelector(".drawer-body");
drawerToggle.addEventListener("click", () => {
  const open = drawerBody.hasAttribute("hidden");
  if (open) drawerBody.removeAttribute("hidden");
  else drawerBody.setAttribute("hidden", "");
  drawerToggle.setAttribute("aria-expanded", open ? "true" : "false");
});

document.querySelectorAll("[data-layer]").forEach((el) => {
  el.addEventListener("change", () => {
    const key = el.dataset.layer;
    if (key === "timestep") state.diagnostics.timestep = Number(el.value);
    else state.diagnostics[key] = Boolean(el.checked);
    syncDeck();
  });
});

// Subtle entrance motion
requestAnimationFrame(() => {
  document.querySelector(".hud")?.animate(
    [
      { opacity: 0, transform: "translateX(-8px)" },
      { opacity: 1, transform: "translateX(0)" },
    ],
    { duration: 420, easing: "cubic-bezier(.2,.8,.2,1)" }
  );
  document.querySelector(".map")?.animate(
    [
      { opacity: 0.6, filter: "saturate(0.8)" },
      { opacity: 1, filter: "saturate(1)" },
    ],
    { duration: 700, easing: "ease-out" }
  );
  document.querySelector(".badge")?.animate(
    [
      { opacity: 0, transform: "translateY(-4px)" },
      { opacity: 1, transform: "translateY(0)" },
    ],
    { duration: 500, easing: "ease-out", delay: 120, fill: "both" }
  );
});
