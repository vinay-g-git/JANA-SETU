let adminDensityMap;
let adminDensityLayer;
window.clearDensityMap = () => {
  if (adminDensityMap) adminDensityMap.remove();
  adminDensityMap = null;
  adminDensityLayer = null;
  document.getElementById("density-list")?.replaceChildren();
};
window.loadDensityMap = async (token, isCurrent) => {
  const status = document.getElementById("map-status");
  if (!window.L) {
    status.textContent = "The map could not load. Please check your internet connection and refresh.";
    return;
  }
  if (!adminDensityMap) {
    adminDensityMap = L.map("density-map").setView([12.9716, 77.5946], 11);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    }).addTo(adminDensityMap);
    adminDensityLayer = L.layerGroup().addTo(adminDensityMap);
  }
  adminDensityMap.invalidateSize();
  try {
    const response = await fetch(`${window.JANASETU_CONFIG.apiBase}/map/issue-density`, {headers: {Authorization: `Bearer ${token}`}});
    if (!response.ok) throw new Error("Unable to retrieve report counts");
    const data = await response.json();
    if (!isCurrent()) return;
    adminDensityLayer.clearLayers();
    document.getElementById("density-list").replaceChildren();
    const colors = {low: "#3b855a", medium: "#d9aa22", high: "#bf4339"};
    for (const point of data.points) {
      if (!Number.isFinite(point.lat) || !Number.isFinite(point.lng) || !Number.isInteger(point.count) || !colors[point.level]) continue;
      const popup = document.createElement("div");
      popup.textContent = `${point.count} ${point.count === 1 ? "report" : "reports"} in this approximate area`;
      L.circleMarker([point.lat, point.lng], {radius: 9 + Math.min(Math.sqrt(point.count) * 2, 12), color: colors[point.level], fillColor: colors[point.level], fillOpacity: .7, weight: 2}).addTo(adminDensityLayer).bindPopup(popup);
      const item = document.createElement("li");
      item.textContent = `Near ${point.lat.toFixed(3)}, ${point.lng.toFixed(3)}: ${point.count} ${point.count === 1 ? "report" : "reports"} (${point.level})`;
      document.getElementById("density-list").append(item);
    }
    status.textContent = data.points.length ? `${data.points.length} approximate areas shown.${data.truncated ? " Showing only the latest 1,000 reports; counts may be incomplete." : ""}` : "No reports are available in the Bengaluru pilot area yet.";
  } catch {
    if (isCurrent()) status.textContent = "Could not load report counts. Check that the API is running, then refresh.";
  }
};
