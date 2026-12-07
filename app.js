const DATA_FILES = {
  districts: "data/damietta_districts.geojson",
  hospitals: "data/hospitals.geojson",
  buf2: "data/buffer_2km.geojson",
  buf5: "data/buffer_5km.geojson",
  underserved: "data/underserved_areas.geojson",
};

const state = {
  raw: {},
  selectedDistrict: "ALL",
  highlightCritical: false,
  chart: null,
  layers: {
    districts: null,
    buf5: null,
    buf2: null,
    underserved: null,
    hospitals: null,
  },
  underservedLayerMap: new Map(),
};

// Initialize Leaflet Map
const map = L.map("map", {
  center: [31.34, 31.73],
  zoom: 11,
  zoomControl: true,
});

const osmBase = L.tileLayer(
  "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
  {
    attribution: "&copy; OpenStreetMap contributors",
    maxZoom: 19,
  }
).addTo(map);

const satelliteBase = L.tileLayer(
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
  {
    attribution: "Tiles &copy; Esri",
    maxZoom: 19,
  }
);

L.control.layers(
  { "OpenStreetMap": osmBase, "Satellite (Esri)": satelliteBase },
  null,
  { position: "topright" }
).addTo(map);

// Custom panes for clean QGIS-like z-ordering
map.createPane("districtsPane").style.zIndex = 350;
map.createPane("buf5Pane").style.zIndex = 380;
map.createPane("buf2Pane").style.zIndex = 390;
map.createPane("underservedPane").style.zIndex = 410;
map.createPane("hospitalsPane").style.zIndex = 450;

function getUnderservedColor(distKm) {
  if (distKm > 8.5) return "#b91c1c";
  if (distKm > 6.5) return "#ea580c";
  return "#f59e0b";
}

function hospitalIcon() {
  return L.divIcon({
    className: "",
    html: '<div class="hospital-cross-marker" title="Hospital">+</div>',
    iconSize: [24, 24],
    iconAnchor: [12, 12],
    popupAnchor: [0, -12],
  });
}

async function loadAllData() {
  try {
    const entries = await Promise.all(
      Object.entries(DATA_FILES).map(async ([key, url]) => {
        const res = await fetch(url);
        if (!res.ok) throw new Error(`HTTP ${res.status} loading ${url}`);
        return [key, await res.json()];
      })
    );
    state.raw = Object.fromEntries(entries);
    populateDistrictFilter();
    renderAll();
  } catch (err) {
    const statusEl = document.getElementById("mapStatus");
    statusEl.classList.remove("hidden");
    statusEl.innerHTML = `
      <div class="max-w-md space-y-2">
        <div class="font-bold text-rose-400">Unable to load GeoJSON files</div>
        <div class="text-xs text-slate-300">${err.message}</div>
        <div class="text-xs text-slate-400">Make sure you serve this folder over HTTP (e.g., <code>python -m http.server 8000</code>) rather than opening <code>index.html</code> via <code>file://</code>.</div>
      </div>`;
  }
}

function populateDistrictFilter() {
  const select = document.getElementById("districtFilter");
  const districts = state.raw.districts.features
    .map((f) => f.properties.district_name)
    .sort();
  districts.forEach((name) => {
    const opt = document.createElement("option");
    opt.value = name;
    opt.textContent = name;
    select.appendChild(opt);
  });
}

function filterFeatures(fc, districtField = "district_name") {
  if (state.selectedDistrict === "ALL") return fc.features;
  return fc.features.filter(
    (f) => f.properties[districtField] === state.selectedDistrict
  );
}

function renderAll() {
  renderMapLayers();
  updateKPIs();
  renderChart();
  renderUnderservedList();
}

function renderMapLayers() {
  Object.values(state.layers).forEach((lyr) => {
    if (lyr && map.hasLayer(lyr)) map.removeLayer(lyr);
  });
  state.underservedLayerMap.clear();

  // 1. Districts
  const distFeatures = filterFeatures(state.raw.districts);
  state.layers.districts = L.geoJSON(
    { type: "FeatureCollection", features: distFeatures },
    {
      pane: "districtsPane",
      style: (feat) => ({
        color: "#64748b",
        weight: feat.properties.district_name === state.selectedDistrict ? 2.5 : 1.5,
        fillColor: "#1e293b",
        fillOpacity: 0.22,
      }),
      onEachFeature: (feat, layer) => {
        const p = feat.properties;
        layer.bindPopup(`
          <div class="space-y-1 text-xs">
            <div class="font-bold text-sm text-white">${p.district_name} (${p.district_ar || ""})</div>
            <div>Population: <b>${Number(p.population || 0).toLocaleString()}</b></div>
            <div>Hospitals: <b>${p.hosp_count}</b></div>
            <div>Avg. Distance: <b>${p.avg_dist_km} km</b></div>
            <div>2 km Coverage: <b class="text-emerald-400">${p.pct_2km}%</b></div>
            <div>5 km Coverage: <b class="text-amber-400">${p.pct_5km}%</b></div>
          </div>
        `);
      },
    }
  );

  // 2. 5 km Buffer
  state.layers.buf5 = L.geoJSON(state.raw.buf5, {
    pane: "buf5Pane",
    style: {
      color: "#d97706",
      weight: 1.5,
      dashArray: "6 4",
      fillColor: "#f59e0b",
      fillOpacity: 0.16,
    },
  });

  // 3. 2 km Buffer
  state.layers.buf2 = L.geoJSON(state.raw.buf2, {
    pane: "buf2Pane",
    style: {
      color: "#059669",
      weight: 1.5,
      fillColor: "#10b981",
      fillOpacity: 0.24,
    },
  });

  // 4. Underserved Priority Zones
  let underFeatures = filterFeatures(state.raw.underserved);
  if (state.highlightCritical) {
    underFeatures = underFeatures.filter(
      (f) => f.properties.priority_tier === "Critical" || f.properties.dist_km > 8.5
    );
  }
  state.layers.underserved = L.geoJSON(
    { type: "FeatureCollection", features: underFeatures },
    {
      pane: "underservedPane",
      style: (feat) => {
        const d = Number(feat.properties.dist_km || 0);
        const isCritical = feat.properties.priority_tier === "Critical" || d > 8.5;
        return {
          color: "#7f1d1d",
          weight: state.highlightCritical && isCritical ? 2.5 : 1.2,
          fillColor: getUnderservedColor(d),
          fillOpacity: state.highlightCritical ? 0.85 : 0.68,
          className: state.highlightCritical && isCritical ? "critical-highlight" : "",
        };
      },
      onEachFeature: (feat, layer) => {
        const p = feat.properties;
        state.underservedLayerMap.set(p.res_id, layer);
        layer.bindPopup(`
          <div class="space-y-1 text-xs">
            <div class="font-bold text-sm text-rose-300">${p.zone_name}</div>
            <div>Markaz: <b>${p.district_name}</b></div>
            <div>Priority Tier: <b class="text-amber-300">${p.priority_tier}</b></div>
            <div>Nearest Hospital: <b>${p.nearest_hosp}</b></div>
            <div>Distance: <b>${p.dist_km} km</b> (${p.dist_m} m)</div>
            <div>Est. Population: <b>${Number(p.est_pop || 0).toLocaleString()}</b></div>
          </div>
        `);
      },
    }
  );

  // 5. Hospitals
  const hospFeatures = filterFeatures(state.raw.hospitals);
  state.layers.hospitals = L.geoJSON(
    { type: "FeatureCollection", features: hospFeatures },
    {
      pane: "hospitalsPane",
      pointToLayer: (_, latlng) => L.marker(latlng, { icon: hospitalIcon() }),
      onEachFeature: (feat, layer) => {
        const p = feat.properties;
        layer.bindPopup(`
          <div class="space-y-1 text-xs">
            <div class="font-bold text-sm text-white">${p.name}</div>
            ${p.name_ar ? `<div class="text-xs text-emerald-300">${p.name_ar}</div>` : ""}
            <div>Type: <b>${p.type}</b></div>
            <div>Markaz: <b>${p.district_name}</b></div>
            <div class="text-slate-400">Source: ${p.source || "QGIS Export"}</div>
          </div>
        `);
      },
    }
  );

  syncLayerVisibility();
  fitToActiveDistrict();
}

function syncLayerVisibility() {
  const mapping = [
    ["toggleDistricts", state.layers.districts],
    ["toggleBuf5", state.layers.buf5],
    ["toggleBuf2", state.layers.buf2],
    ["toggleUnderserved", state.layers.underserved],
    ["toggleHospitals", state.layers.hospitals],
  ];
  mapping.forEach(([id, layer]) => {
    if (!layer) return;
    const checked = document.getElementById(id).checked;
    if (checked && !map.hasLayer(layer)) layer.addTo(map);
    if (!checked && map.hasLayer(layer)) map.removeLayer(layer);
  });
}

function fitToActiveDistrict() {
  map.invalidateSize();
  if (state.selectedDistrict === "ALL") {
    map.fitBounds([[31.14, 31.52], [31.54, 31.92]], {
      padding: [24, 24],
      maxZoom: 11,
    });
    return;
  }
  if (state.layers.districts && state.layers.districts.getLayers().length > 0) {
    map.fitBounds(state.layers.districts.getBounds(), {
      padding: [30, 30],
      maxZoom: 12,
    });
  }
}

function updateKPIs() {
  const dists = filterFeatures(state.raw.districts);
  const hosps = filterFeatures(state.raw.hospitals);

  document.getElementById("kpiHospitals").textContent = hosps.length;
  document.getElementById("kpiHospitalsSub").textContent =
    state.selectedDistrict === "ALL"
      ? "Across all 7 Damietta centers"
      : `Inside ${state.selectedDistrict}`;

  const avg2 =
    dists.reduce((acc, f) => acc + Number(f.properties.pct_2km || 0), 0) /
    (dists.length || 1);
  const avg5 =
    dists.reduce((acc, f) => acc + Number(f.properties.pct_5km || 0), 0) /
    (dists.length || 1);

  document.getElementById("kpiPct2km").textContent = `${avg2.toFixed(1)}%`;
  document.getElementById("kpiPct5km").textContent = `${avg5.toFixed(1)}%`;

  const worst = [...state.raw.districts.features].sort(
    (a, b) =>
      Number(a.properties.pct_5km) - Number(b.properties.pct_5km) ||
      Number(b.properties.avg_dist_km) - Number(a.properties.avg_dist_km)
  )[0];
  if (worst) {
    document.getElementById("kpiUnderserved").textContent = worst.properties.district_name;
    document.getElementById("kpiUnderservedSub").textContent =
      `Avg. ${worst.properties.avg_dist_km} km • ${worst.properties.pct_5km}% within 5 km`;
  }
}

function renderChart() {
  const ctx = document.getElementById("equityChart").getContext("2d");
  const features = [...state.raw.districts.features].sort(
    (a, b) => Number(b.properties.avg_dist_km) - Number(a.properties.avg_dist_km)
  );
  const labels = features.map((f) => f.properties.district_name);
  const hospCounts = features.map((f) => f.properties.hosp_count);
  const avgDists = features.map((f) => f.properties.avg_dist_km);

  if (state.chart) state.chart.destroy();

  state.chart = new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Hospitals Count",
          data: hospCounts,
          backgroundColor: "rgba(16, 185, 129, 0.75)",
          borderColor: "#10b981",
          borderWidth: 1,
          borderRadius: 6,
          yAxisID: "y",
        },
        {
          label: "Avg. Distance to Hospital (km)",
          data: avgDists,
          backgroundColor: "rgba(244, 63, 94, 0.75)",
          borderColor: "#f43f5e",
          borderWidth: 1,
          borderRadius: 6,
          yAxisID: "y1",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          labels: { color: "#cbd5e1", font: { size: 11 } },
        },
      },
      scales: {
        x: {
          ticks: { color: "#94a3b8", font: { size: 11 } },
          grid: { color: "rgba(51, 65, 85, 0.35)" },
        },
        y: {
          position: "left",
          beginAtZero: true,
          title: { display: true, text: "Hospitals", color: "#10b981", font: { size: 11 } },
          ticks: { color: "#94a3b8", stepSize: 1 },
          grid: { color: "rgba(51, 65, 85, 0.35)" },
        },
        y1: {
          position: "right",
          beginAtZero: true,
          title: { display: true, text: "Avg. Distance (km)", color: "#f43f5e", font: { size: 11 } },
          ticks: { color: "#94a3b8" },
          grid: { drawOnChartArea: false },
        },
      },
    },
  });
}

function renderUnderservedList() {
  const listEl = document.getElementById("underservedList");
  let items = filterFeatures(state.raw.underserved);
  if (state.highlightCritical) {
    items = items.filter(
      (f) => f.properties.priority_tier === "Critical" || f.properties.dist_km > 8.5
    );
  }
  items = [...items].sort(
    (a, b) => Number(b.properties.dist_km) - Number(a.properties.dist_km)
  );

  if (items.length === 0) {
    listEl.innerHTML = `<div class="py-6 text-center text-xs text-slate-400">No underserved zones match the current filter.</div>`;
    return;
  }

  listEl.innerHTML = items
    .map((f) => {
      const p = f.properties;
      const badgeColor =
        p.priority_tier === "Critical"
          ? "bg-red-500/20 text-red-300 border-red-500/40"
          : p.priority_tier === "High"
          ? "bg-orange-500/20 text-orange-300 border-orange-500/40"
          : "bg-amber-500/20 text-amber-300 border-amber-500/40";
      return `
        <button type="button" data-resid="${p.res_id}" class="w-full text-left py-2.5 px-2 hover:bg-slate-800/70 rounded-lg transition flex items-center justify-between gap-2">
          <div class="min-w-0">
            <div class="text-xs font-semibold text-white truncate">${p.zone_name}</div>
            <div class="text-[11px] text-slate-400 truncate">${p.district_name} &bull; Nearest: ${p.nearest_hosp}</div>
          </div>
          <div class="flex items-center gap-2 shrink-0">
            <span class="text-xs font-bold text-rose-300">${p.dist_km} km</span>
            <span class="px-2 py-0.5 text-[10px] font-semibold rounded-full border ${badgeColor}">${p.priority_tier}</span>
          </div>
        </button>`;
    })
    .join("");

  listEl.querySelectorAll("button[data-resid]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const layer = state.underservedLayerMap.get(btn.dataset.resid);
      if (layer) {
        map.fitBounds(layer.getBounds(), { padding: [60, 60], maxZoom: 13 });
        layer.openPopup();
      }
    });
  });
}

// Event Listeners
document.getElementById("districtFilter").addEventListener("change", (e) => {
  state.selectedDistrict = e.target.value;
  renderAll();
});

document.getElementById("highlightCriticalBtn").addEventListener("click", (e) => {
  state.highlightCritical = !state.highlightCritical;
  e.currentTarget.classList.toggle("bg-rose-500/30", state.highlightCritical);
  e.currentTarget.classList.toggle("text-white", state.highlightCritical);
  renderAll();
});

["toggleDistricts", "toggleHospitals", "toggleBuf2", "toggleBuf5", "toggleUnderserved"].forEach(
  (id) => {
    document.getElementById(id).addEventListener("change", syncLayerVisibility);
  }
);

document.getElementById("resetViewBtn").addEventListener("click", () => {
  state.selectedDistrict = "ALL";
  state.highlightCritical = false;
  document.getElementById("districtFilter").value = "ALL";
  const btn = document.getElementById("highlightCriticalBtn");
  btn.classList.remove("bg-rose-500/30", "text-white");
  renderAll();
});

loadAllData();
