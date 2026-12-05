const cfg = window.JANASETU_CONFIG;
const supabase = window.supabase.createClient(cfg.supabaseUrl, cfg.supabaseAnonKey);
const $ = (id) => document.getElementById(id);
let accessToken = null;

function message(node, text, bad = false) { node.textContent = text; node.classList.toggle("error", bad); }
async function api(path, options = {}, privateCall = false) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (privateCall && accessToken) headers.Authorization = `Bearer ${accessToken}`;
  const res = await fetch(`${cfg.apiBase}${path}`, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || "Request failed. Please try again.");
  return data;
}
function setSession(session) {
  accessToken = session?.access_token || null;
  $("session").textContent = session?.user?.email || "Not signed in";
  $("auth-box").hidden = Boolean(session);
  $("report-form").hidden = !session;
  if (session) refreshAdmin().catch(() => {});
}
supabase.auth.getSession().then(({ data }) => setSession(data.session));
supabase.auth.onAuthStateChange((_event, session) => setSession(session));

$("signin").addEventListener("click", async () => {
  try {
    const { error } = await supabase.auth.signInWithOtp({ email: $("email").value, options: { emailRedirectTo: location.href.split("#")[0] } });
    if (error) throw error;
    message($("submit-result"), "Check your email for the sign-in link.");
  } catch (e) { message($("submit-result"), e.message, true); }
});
$("locate").addEventListener("click", () => {
  if (!navigator.geolocation) return message($("submit-result"), "Location is not available in this browser.", true);
  navigator.geolocation.getCurrentPosition(({ coords }) => { $("lat").value = coords.latitude; $("lng").value = coords.longitude; }, () => message($("submit-result"), "Could not get location. Enter coordinates manually.", true), { timeout: 10000 });
});
$("report-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const result = await api("/complaints", { method: "POST", body: JSON.stringify({ text: $("text").value, language: $("language").value, lat: Number($("lat").value), lng: Number($("lng").value) }) }, true);
    message($("submit-result"), `Report received. Save this tracking code: ${result.code}. Classification: ${result.classification_source}.`);
    $("code").value = result.code;
    $("report-form").reset();
  } catch (e) { message($("submit-result"), e.message, true); }
});
$("track-form").addEventListener("submit", async (event) => {
  event.preventDefault(); $("tracking").replaceChildren();
  try {
    const data = await api(`/complaints/code/${encodeURIComponent($("code").value.trim().toUpperCase())}`);
    const h = document.createElement("h3"); h.textContent = `Status: ${data.status.replaceAll("_", " ")}`; $("tracking").append(h);
    const p = document.createElement("p"); p.textContent = `Category: ${data.category || "Being classified"}`; $("tracking").append(p);
    const list = document.createElement("ol");
    for (const item of data.timeline) { const li = document.createElement("li"); li.textContent = `${item.status.replaceAll("_", " ")} · ${new Date(item.at).toLocaleString()}`; list.append(li); }
    $("tracking").append(list);
  } catch (e) { message($("tracking"), e.message, true); }
});
async function refreshAdmin() {
  if (!accessToken) return;
  try {
    const rows = await api("/admin/complaints", {}, true);
    $("admin-panel").hidden = false;
    const list = $("admin-list"); list.replaceChildren();
    for (const row of rows) { const article = document.createElement("article"); article.className = "admin-item"; const title = document.createElement("strong"); title.textContent = `${row.code} · ${row.category || "unclassified"} · ${row.classification_source || "pending"}`; const body = document.createElement("p"); body.textContent = row.original_text; const meta = document.createElement("small"); meta.textContent = `${row.status} · ${new Date(row.created_at).toLocaleString()}`; article.append(title, body, meta); list.append(article); }
  } catch { $("admin-panel").hidden = true; }
}
$("refresh-admin").addEventListener("click", refreshAdmin);

// A small, explicitly illustrative preview of the citizen reporting journey.
const journeySteps = [
  { icon: "✎", title: "Spot an issue", description: "Tell us what happened and where. Your report starts the journey." },
  { icon: "↗", title: "Submit your report", description: "Sign in, share the details and save your private tracking code." },
  { icon: "✓", title: "Follow its progress", description: "Use your tracking code to check the status and timeline." }
];
document.querySelectorAll(".step-dot").forEach((button, index, buttons) => {
  button.addEventListener("click", () => {
    const step = journeySteps[index];
    $("demo-icon").textContent = step.icon;
    $("demo-title").textContent = step.title;
    $("demo-description").textContent = step.description;
    $("demo-count").textContent = `0${index + 1} / 03`;
    buttons.forEach((dot, dotIndex) => {
      dot.classList.toggle("active", dotIndex === index);
      dot.setAttribute("aria-pressed", String(dotIndex === index));
    });
  });
});
