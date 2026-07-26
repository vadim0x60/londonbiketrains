/* global L, NETWORK_DATA */

const data = window.NETWORK_DATA;
const lineById = new Map(data.lines.map((line) => [line.id, line]));
const stationById = new Map(data.stations.map((station) => [station.id, station]));
const lineLayers = new Map();
const stationMarkers = new Map();
let activeFilter = "all";
let selectedMarker = null;

const map = L.map("map", {
  zoomControl: false,
  minZoom: 9,
  maxZoom: 17,
  preferCanvas: true,
}).fitBounds(data.bounds, { padding: [18, 18] });
L.control.zoom({ position: "topright" }).addTo(map);

L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", {
  subdomains: "abcd",
  maxZoom: 20,
  attribution: "&copy; OpenStreetMap contributors &copy; CARTO",
}).addTo(map);

map.createPane("railLines");
map.getPane("railLines").style.zIndex = 390;
map.createPane("stations");
map.getPane("stations").style.zIndex = 410;

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function lineWeight(line) {
  return line.kind === "national-rail" ? 4.5 : 4;
}

function showLine(lineId) {
  const line = lineById.get(lineId);
  document.querySelector("#selection").innerHTML = `
    <p class="type">${line.kind === "national-rail" ? "National Rail" : "Transport for London"}</p>
    <h2>${escapeHtml(line.name)}</h2>
    <p class="policy">${escapeHtml(line.summary)}</p>
    <a href="${line.source}" target="_blank" rel="noreferrer">Read the official bike policy ↗</a>
  `;
}

function showStation(station) {
  const lines = station.lineIds.map((id) => lineById.get(id)).filter(Boolean);
  document.querySelector("#selection").innerHTML = `
    <p class="type">Station</p>
    <h2>${escapeHtml(station.name)}</h2>
    <p class="policy">Off-peak, no-reservation services shown at this station:</p>
    <div class="line-badges">${lines.map((line) => `<span class="line-badge"><i style="background:${line.colour}"></i>${escapeHtml(line.name)}</span>`).join("")}</div>
  `;
}

function selectStation(station, zoom = true) {
  if (selectedMarker) {
    selectedMarker.getElement()?.querySelector(".station-marker")?.classList.remove("selected");
  }
  const marker = stationMarkers.get(station.id);
  selectedMarker = marker;
  if (!map.hasLayer(marker)) marker.addTo(map);
  marker.getElement()?.querySelector(".station-marker")?.classList.add("selected");
  if (zoom) map.flyTo([station.lat, station.lon], Math.max(map.getZoom(), 14), { duration: 0.8 });
  marker.openTooltip();
  showStation(station);
}

data.network.features.forEach((item) => {
  const line = lineById.get(item.properties.lineId);
  const layer = L.geoJSON(item, {
    pane: "railLines",
    style: {
      color: line.colour,
      weight: lineWeight(line),
      opacity: line.kind === "national-rail" ? 0.82 : 0.72,
      lineCap: "round",
      lineJoin: "round",
    },
  });
  layer.on("mouseover", (event) => {
    event.target.setStyle({ weight: lineWeight(line) + 3, opacity: 1 });
    event.target.bringToFront();
  });
  layer.on("mouseout", (event) => {
    event.target.setStyle({ weight: lineWeight(line), opacity: line.kind === "national-rail" ? 0.82 : 0.72 });
  });
  layer.on("click", () => showLine(line.id));
  layer.bindTooltip(line.name, { sticky: true, direction: "top" });
  layer.addTo(map);
  if (!lineLayers.has(line.id)) lineLayers.set(line.id, []);
  lineLayers.get(line.id).push(layer);
});

const markerIcon = L.divIcon({ className: "", html: '<div class="station-marker"></div>', iconSize: [10, 10], iconAnchor: [5, 5] });
data.stations.forEach((station) => {
  const marker = L.marker([station.lat, station.lon], {
    pane: "stations",
    icon: markerIcon,
    title: station.name,
    riseOnHover: true,
  });
  marker.bindTooltip(station.name, { direction: "top", offset: [0, -6] });
  marker.on("click", () => selectStation(station, false));
  stationMarkers.set(station.id, marker);
});

function refreshStationMarkers() {
  stationMarkers.forEach((marker, stationId) => {
    const station = stationById.get(stationId);
    const matchesFilter = station.lineIds.some((lineId) => activeFilter === "all" || lineById.get(lineId)?.kind === activeFilter);
    const visible = matchesFilter && (map.getZoom() >= 12 || marker === selectedMarker);
    if (visible && !map.hasLayer(marker)) marker.addTo(map);
    if (!visible && map.hasLayer(marker)) map.removeLayer(marker);
  });
}

function applyFilter(filter) {
  activeFilter = filter;
  document.querySelectorAll(".filter").forEach((button) => {
    const active = button.dataset.filter === filter;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-pressed", String(active));
  });

  lineLayers.forEach((layers, lineId) => {
    const visible = filter === "all" || lineById.get(lineId).kind === filter;
    layers.forEach((layer) => {
      if (visible && !map.hasLayer(layer)) layer.addTo(map);
      if (!visible && map.hasLayer(layer)) map.removeLayer(layer);
    });
  });

  refreshStationMarkers();
}

document.querySelectorAll(".filter").forEach((button) => {
  button.addEventListener("click", () => applyFilter(button.dataset.filter));
});
map.on("zoomend", refreshStationMarkers);

const searchInput = document.querySelector("#station-search");
const searchResults = document.querySelector("#search-results");
const clearSearch = document.querySelector("#clear-search");

function matchingStations(query) {
  const normalized = query.trim().toLocaleLowerCase();
  if (!normalized) return [];
  return data.stations
    .filter((station) => station.name.toLocaleLowerCase().includes(normalized))
    .filter((station) => station.lineIds.some((id) => activeFilter === "all" || lineById.get(id)?.kind === activeFilter))
    .sort((a, b) => {
      const aStarts = a.name.toLocaleLowerCase().startsWith(normalized) ? 0 : 1;
      const bStarts = b.name.toLocaleLowerCase().startsWith(normalized) ? 0 : 1;
      return aStarts - bStarts || a.name.localeCompare(b.name);
    })
    .slice(0, 7);
}

function renderSearch() {
  const matches = matchingStations(searchInput.value);
  clearSearch.classList.toggle("visible", Boolean(searchInput.value));
  if (!matches.length) {
    searchResults.hidden = true;
    searchResults.innerHTML = "";
    return;
  }
  searchResults.innerHTML = matches.map((station) => {
    const lineNames = station.lineIds.map((id) => lineById.get(id)?.name).filter(Boolean).join(" · ");
    return `<li><button type="button" role="option" data-station-id="${station.id}"><strong>${escapeHtml(station.name)}</strong><span>${escapeHtml(lineNames)}</span></button></li>`;
  }).join("");
  searchResults.hidden = false;
}

searchInput.addEventListener("input", renderSearch);
searchInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    const first = matchingStations(searchInput.value)[0];
    if (first) {
      event.preventDefault();
      selectStation(first);
      searchInput.value = first.name;
      searchResults.hidden = true;
    }
  }
  if (event.key === "Escape") searchResults.hidden = true;
});
searchResults.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-station-id]");
  if (!button) return;
  const station = stationById.get(button.dataset.stationId);
  searchInput.value = station.name;
  searchResults.hidden = true;
  selectStation(station);
});
clearSearch.addEventListener("click", () => {
  searchInput.value = "";
  searchResults.hidden = true;
  clearSearch.classList.remove("visible");
  searchInput.focus();
});
document.addEventListener("click", (event) => {
  if (!event.target.closest(".search-wrap")) searchResults.hidden = true;
});

document.querySelector("#locate").addEventListener("click", () => {
  map.locate({ setView: true, maxZoom: 14 });
});
map.on("locationfound", (event) => {
  L.circleMarker(event.latlng, { radius: 7, weight: 3, color: "#fff", fillColor: "#ef6c35", fillOpacity: 1 }).addTo(map).bindTooltip("You are here", { permanent: false }).openTooltip();
});
map.on("locationerror", () => {
  document.querySelector("#locate").title = "Location unavailable";
});

const dialog = document.querySelector("#about-dialog");
document.querySelector("#about-button").addEventListener("click", () => dialog.showModal());
document.querySelector(".dialog-close").addEventListener("click", () => dialog.close());
dialog.addEventListener("click", (event) => {
  if (event.target === dialog) dialog.close();
});
document.querySelector("#data-date").textContent = data.generatedAt;
