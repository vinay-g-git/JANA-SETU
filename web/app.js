const cfg = window.JANASETU_CONFIG;
const supabaseClient = window.supabase.createClient(cfg.supabaseUrl, cfg.supabaseAnonKey);
const $ = (id) => document.getElementById(id);
let accessToken = null;
let reportListVersion = 0;
let reportListOffset = 0;
let notificationVersion = 0;
let notificationOffset = 0;
let notificationTimer = null;
let notificationItems = [];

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
  const previousToken = accessToken;
  accessToken = session?.access_token || null;
  $("session").textContent = session?.user?.email || "Not signed in";
  $("signout").hidden = !session;
  $("auth-box").hidden = Boolean(session);
  $("report-form").hidden = !session;
  $("report-intro").textContent = session ? "Tell us about an issue in your neighbourhood." : "Sign in to tell us about an issue in your neighbourhood.";
  $("my-reports").hidden = !session;
  const notificationsPanel = $("notifications-panel");
  if (notificationsPanel) $("notifications-toggle").hidden = !session;
  if (previousToken !== accessToken) {
    $("admin-page-link")?.remove();
    if ($('admin-access-message')) {
      $('admin-access-message').hidden = false;
      $('admin-access-message').textContent = 'Sign in with an administrator account to access the dashboard.';
    }
    reportListVersion++;
    $("my-reports-list").replaceChildren();
    $("more-my-reports").hidden = true;
    $("tracking").replaceChildren();
    $("admin-panel").hidden = true;
    if ($("admin-map-panel")) $("admin-map-panel").hidden = true;
    window.clearDensityMap?.();
    notificationVersion++;
    notificationOffset = 0;
    notificationItems = [];
    if (notificationsPanel) {
      notificationsPanel.hidden = true;
      $("notifications-toggle").setAttribute("aria-expanded", "false");
      $("notifications-toggle").setAttribute("aria-label", "Notifications");
      $("notifications-dot").hidden = true;
      $("notifications-list").replaceChildren();
      $("notifications-status").textContent = "";
      $("more-notifications").hidden = true;
    }
    if (notificationTimer) clearInterval(notificationTimer);
    notificationTimer = null;
  }
  if (session) {
    refreshAdmin().catch(() => {});
    refreshMyReports();
    if (notificationsPanel) {
      refreshNotifications();
      if (!notificationTimer) notificationTimer = setInterval(() => {
        if (!document.hidden && notificationsPanel.hidden) refreshNotifications();
      }, 30000);
    }
    const notificationCode = new URLSearchParams(location.search).get("notification");
    if (document.body.dataset.page === "track" && notificationCode && /^JS-[A-Z0-9]{8}$/.test(notificationCode)) {
      history.replaceState(null, "", location.pathname + "#track");
      setTimeout(() => { $("code").value = notificationCode; $("track-form").requestSubmit(); }, 0);
    }
    if (["report", "track", "admin"].includes(new URLSearchParams(location.search).get("view"))) {
      history.replaceState(null, "", location.pathname);
    }
  }
}
supabaseClient.auth.getSession().then(({ data }) => setSession(data.session));
supabaseClient.auth.onAuthStateChange((_event, session) => setSession(session));

$("signout").addEventListener("click", async () => {
  const { error } = await supabaseClient.auth.signOut();
  if (error) message($("signin-result"), `Could not sign out: ${error.message}`, true);
});

$("signin").addEventListener("click", async () => {
  try {
    const view = document.body.dataset.page === "admin" ? "admin" : document.body.dataset.page === "track" ? "track" : "report";
    const { error } = await supabaseClient.auth.signInWithOtp({ email: $("email").value, options: { emailRedirectTo: `${location.origin}/?view=${view}` } });
    if (error) throw error;
    message($("signin-result"), "Check your email for the sign-in link.");
  } catch (e) { message($("signin-result"), e.message, true); }
});
$("locate").addEventListener("click", () => {
  if (!navigator.geolocation) return message($("submit-result"), "Location is not available in this browser.", true);
  navigator.geolocation.getCurrentPosition(({ coords }) => { $("lat").value = coords.latitude; $("lng").value = coords.longitude; }, () => message($("submit-result"), "Could not get location. Enter coordinates manually.", true), { timeout: 10000 });
});
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
if (!SpeechRecognition) {
  $("voice").disabled = true;
  $("voice-status").textContent = "Voice input is unavailable in this browser. You can type your report.";
} else {
  const recognition = new SpeechRecognition();
  let listening = false;
  let speechError = false;
  let finalResults = new Map();
  recognition.continuous = false;
  recognition.interimResults = false;
  recognition.onresult = event => {
    for (let i = event.resultIndex; i < event.results.length; i++) {
      if (event.results[i].isFinal) finalResults.set(i, event.results[i][0].transcript.trim());
    }
  };
  recognition.onerror = event => {
    speechError = true;
    $("voice-status").textContent = event.error === "language-not-supported"
      ? "This browser's speech service does not support the selected language. Please type your report."
      : "Could not hear you. Check microphone access or type your report.";
  };
  recognition.onend = () => {
    listening = false;
    $("language").disabled = false;
    $("voice").textContent = "Speak instead";
    const transcript = [...finalResults.entries()].sort((a, b) => a[0] - b[0]).map(entry => entry[1]).filter(Boolean).join(" ");
    if (transcript) {
      $("text").value = [$("text").value.trim(), transcript].filter(Boolean).join(" ").slice(0, 2000);
      $("voice-status").textContent = "Finished listening. Review and edit the text before submitting.";
    } else if (!speechError) {
      $("voice-status").textContent = "No speech was detected. Please try again.";
    }
  };
  $("voice").addEventListener("click", () => {
    if (listening) { recognition.stop(); return; }
    recognition.lang = {en: "en-IN", kn: "kn-IN", hi: "hi-IN"}[$("language").value];
    finalResults = new Map();
    speechError = false;
    try {
      recognition.start();
      listening = true;
      $("language").disabled = true;
      $("voice").textContent = "Finish listening";
      $("voice-status").textContent = "Listening... Text will appear when you finish speaking.";
    }
    catch { $("voice-status").textContent = "Could not start the microphone. Please try again."; }
  });
}
$("report-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const lat = Number($("lat").value), lng = Number($("lng").value);
  if (lat < 12.75 || lat > 13.20 || lng < 77.40 || lng > 77.85) {
    return message($("submit-result"), "This pilot accepts locations in the approximate Bengaluru area only. Check the latitude and longitude.", true);
  }
  const file = $("photo").files[0];
  if (file && (!["image/jpeg", "image/png"].includes(file.type) || file.size > 5 * 1024 * 1024)) {
    return message($("submit-result"), "Choose a JPEG or PNG photo no larger than 5 MB.", true);
  }
  const button = event.currentTarget.querySelector('[type="submit"]');
  button.disabled = true; button.textContent = "Submitting...";
  try {
    const result = await api("/complaints", { method: "POST", body: JSON.stringify({ text: $("text").value, language: $("language").value, lat, lng }) }, true);
    $("code").value = result.code;
    $("report-form").reset();
    message($("submit-result"), `Report received. Find it under My reports. Tracking code: ${result.code}.`);
    if (file) {
      try {
        const response = await fetch(`${cfg.apiBase}/complaints/${encodeURIComponent(result.id)}/photo`, {method: "POST", headers: {"Content-Type": file.type, Authorization: `Bearer ${accessToken}`}, body: file});
        if (!response.ok) throw new Error("Photo upload failed");
        message($("submit-result"), `Report and photo received. Find it under My reports. Tracking code: ${result.code}.`);
      } catch { message($("submit-result"), `Report saved under My reports. Tracking code: ${result.code}. The photo could not be uploaded.`, true); }
    }
    refreshMyReports();
  } catch (e) { message($("submit-result"), e.message, true); }
  finally { button.disabled = false; button.textContent = "Submit report"; }
});
const statusLabels = {submitted:"Report received", under_review:"Under review", in_progress:"Action in progress", resolved:"Resolved", rejected:"Report rejected"};
function statusName(status) { return statusLabels[status] || status.replaceAll("_", " "); }
async function refreshNotifications(append = false) {
  if (!accessToken || !$('notifications-panel')) return;
  const token = accessToken, version = ++notificationVersion;
  const offset = append ? notificationOffset : 0;
  const list = $('notifications-list'), more = $('more-notifications');
  if (!append) $('notifications-status').textContent = 'Loading updates...';
  more.disabled = true;
  try {
    const data = await api(`/notifications?limit=30&offset=${offset}`, {}, true);
    if (version !== notificationVersion || token !== accessToken) return;
    $('notifications-dot').hidden = !data.has_unread;
    $('notifications-toggle').setAttribute('aria-label', data.has_unread ? 'Notifications, unread updates' : 'Notifications');
    notificationItems = append ? [...notificationItems, ...data.notifications] : data.notifications;
    notificationOffset = offset + data.notifications.length;
    list.replaceChildren();
    for (const item of notificationItems) {
      const card = document.createElement('article'); card.className = 'notification-item';
      const text = document.createElement('strong'); text.textContent = `Report ${item.code}: ${statusName(item.status)}`;
      const date = new Date(item.at);
      const meta = document.createElement('p'); meta.textContent = `${item.read ? 'Read' : 'Unread'} · ${Number.isNaN(date.getTime()) ? 'Date unavailable' : date.toLocaleString()}`;
      const view = document.createElement('button'); view.type = 'button'; view.className = 'secondary'; view.textContent = 'View report';
      view.addEventListener('click', () => {
        if (document.body.dataset.page !== 'track') {
          location.assign(`track.html?notification=${encodeURIComponent(item.code)}#track`);
          return;
        }
        $('notifications-panel').hidden = true;
        $('notifications-toggle').setAttribute('aria-expanded', 'false');
        $('code').value = item.code; $('track-form').requestSubmit(); $('track').scrollIntoView({behavior: 'smooth'});
      });
      card.append(text, meta, view);
      if (!item.read) {
        const mark = document.createElement('button'); mark.type = 'button'; mark.textContent = 'Mark as read';
        mark.addEventListener('click', async () => {
          mark.disabled = true;
          try {
            await api(`/notifications/${encodeURIComponent(item.id)}/read`, {method: 'POST'}, true);
            if (token === accessToken) await refreshNotifications();
          } catch (error) { if (token === accessToken) $('notifications-status').textContent = error.message; }
          finally { mark.disabled = false; }
        });
        card.append(mark);
      }
      list.append(card);
    }
    const unread = notificationItems.filter(item => !item.read).length;
    $('notifications-status').textContent = notificationItems.length ? `${unread} unread among the updates shown.` : 'No status updates yet.';
    more.hidden = !data.has_more;
  } catch {
    if (version === notificationVersion && token === accessToken) $('notifications-status').textContent = 'Could not load updates. Use Refresh to try again.';
  } finally { if (version === notificationVersion) more.disabled = false; }
}
if ($('notifications-panel')) {
  $('notifications-toggle').addEventListener('click', () => {
    const panel = $('notifications-panel');
    panel.hidden = !panel.hidden;
    $('notifications-toggle').setAttribute('aria-expanded', String(!panel.hidden));
    if (!panel.hidden) refreshNotifications();
  });
  document.addEventListener('click', event => {
    if (!$('notifications-panel').hidden && !event.target.closest('.notification-wrap')) {
      $('notifications-panel').hidden = true;
      $('notifications-toggle').setAttribute('aria-expanded', 'false');
    }
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !$('notifications-panel').hidden) {
      $('notifications-panel').hidden = true;
      $('notifications-toggle').setAttribute('aria-expanded', 'false');
      $('notifications-toggle').focus();
    }
  });
  $('refresh-notifications').addEventListener('click', () => refreshNotifications());
  $('more-notifications').addEventListener('click', () => refreshNotifications(true));
}
async function refreshMyReports(append = false) {
  if (!accessToken) return;
  const token = accessToken;
  const version = ++reportListVersion;
  const offset = append ? reportListOffset : 0;
  const container = $("my-reports-list");
  const more = $("more-my-reports");
  if (!append) { container.textContent = "Loading your reports..."; more.hidden = true; }
  more.disabled = true;
  try {
    const data = await api(`/complaints/mine?limit=20&offset=${offset}`, {}, true);
    if (version !== reportListVersion || token !== accessToken) return;
    if (!append) container.replaceChildren();
    if (!append && data.reports.length === 0) container.textContent = "You have not submitted any reports yet.";
    for (const report of data.reports) {
      const button = document.createElement("button");
      button.type = "button"; button.className = "my-report-item";
      const description = document.createElement("strong"); description.textContent = report.original_text;
      const details = document.createElement("span");
      const date = new Date(report.created_at);
      details.textContent = `${statusName(report.status)} · ${Number.isNaN(date.getTime()) ? "Date unavailable" : date.toLocaleDateString()}`;
      button.append(description, details);
      button.addEventListener("click", () => {
        $("code").value = report.code;
        $("track-form").requestSubmit();
      });
      container.append(button);
    }
    reportListOffset = offset + data.reports.length;
    more.hidden = !data.has_more;
  } catch (error) {
    if (version !== reportListVersion || token !== accessToken) return;
    if (!append) container.textContent = "Could not load your reports. Use Refresh to try again.";
    else {
      const notice = document.createElement("p");
      notice.className = "error"; notice.textContent = "Could not load more reports. Please try again.";
      container.append(notice);
    }
  } finally {
    if (version === reportListVersion) more.disabled = false;
  }
}
$("refresh-my-reports").addEventListener("click", () => refreshMyReports());
$("more-my-reports").addEventListener("click", () => refreshMyReports(true));
$("code").addEventListener("input", event => { event.target.value = event.target.value.toUpperCase(); });
$("track-form").addEventListener("submit", async (event) => {
  event.preventDefault(); $("tracking").replaceChildren();
  try {
    const data = await api(`/complaints/code/${encodeURIComponent($("code").value.trim().toUpperCase())}`);
    const tracking = $("tracking");
    const summary = document.createElement("div"); summary.className = "tracking-summary";
    const label = document.createElement("span"); label.className = "tracking-label"; label.textContent = "CURRENT STATUS";
    const title = document.createElement("h3"); title.textContent = statusName(data.status);
    const meta = document.createElement("p"); meta.textContent = `${data.code} · ${data.category ? data.category.replaceAll("_", " ") : "Being classified"}`;
    summary.append(label, title, meta); tracking.append(summary);
    const routing = document.createElement("p");
    routing.textContent = data.assigned_department ? `Assigned in JANASETU to ${data.assigned_department}. This prototype has not sent the report to an external authority.` : "Department assignment: awaiting admin review.";
    summary.append(routing);
    const heading = document.createElement("h4"); heading.textContent = "Your report journey"; tracking.append(heading);
    const list = document.createElement("ol"); list.className = "status-journey";
    const steps = ["submitted", "under_review", "in_progress", "resolved"];
    if (data.status === "rejected") steps.push("rejected");
    for (const [index, status] of steps.entries()) {
      const event = [...data.timeline].reverse().find(entry => entry.status === status);
      const current = data.status === status;
      const li = document.createElement("li");
      li.className = current && status === "rejected" ? "rejected" : current ? "current" : event ? "complete" : "pending";
      const dot = document.createElement("span"); dot.className = "status-dot"; dot.textContent = event ? "✓" : String(index + 1); dot.setAttribute("aria-hidden", "true");
      const detail = document.createElement("div"); const name = document.createElement("strong"); name.textContent = statusName(status);
      const note = document.createElement("small");
      if (event) { const date = new Date(event.at); note.textContent = Number.isNaN(date.getTime()) ? "Update recorded" : date.toLocaleString(); }
      else note.textContent = current ? "Current status" : "Waiting for an update";
      detail.append(name, note); li.append(dot, detail); list.append(li);
    }
    tracking.append(list);
  } catch (e) { message($("tracking"), e.message, true); }
});
async function refreshAdmin() {
  if (!accessToken) return;
  const token = accessToken;
  try {
    const [rows, departments] = await Promise.all([api("/admin/complaints", {}, true), api("/admin/departments", {}, true)]);
    if (token !== accessToken) return;
    if (!$('admin-page-link')) {
      const link = document.createElement('a');
      link.id = 'admin-page-link'; link.href = 'admin.html'; link.className = 'header-cta'; link.textContent = 'Admin';
      document.querySelector('.header-right')?.prepend(link);
    }
    if (document.body.dataset.page !== 'admin') return;
    if ($('admin-access-message')) $('admin-access-message').hidden = true;
    $("admin-panel").hidden = false;
    if (document.body.dataset.page === "admin") {
      window.renderAdminDashboard?.({reports: rows, token, load: path => api(path, {}, true), isCurrent: current => current === accessToken});
    }
    if ($("admin-map-panel")) {
      $("admin-map-panel").hidden = false;
      window.loadDensityMap?.(token, () => token === accessToken);
    }
    const list = $("admin-list"); list.replaceChildren();
    if (!rows.length) list.textContent = "No reports yet.";
    for (const row of rows) {
      const article = document.createElement("article"); article.className = "admin-item";
      const selection = document.createElement("label"); selection.textContent = row.incident_id ? "Linked to an incident" : "Select for incident";
      const check = document.createElement("input"); check.type = "checkbox"; check.value = row.id; check.className = "incident-selection"; check.disabled = Boolean(row.incident_id) || row.status !== "submitted";
      selection.prepend(check);
      const title = document.createElement("strong"); title.textContent = `${row.code} · ${row.category || "unclassified"} · ${row.classification_source || "pending"}`;
      const body = document.createElement("p"); body.textContent = row.original_text;
      const meta = document.createElement("small"); meta.textContent = `${statusName(row.status)} · ${new Date(row.created_at).toLocaleString()}`;
      const departmentInfo = document.createElement("p");
      const assigned = departments.find(item => item.code === row.incidents?.department_code);
      departmentInfo.textContent = assigned ? `Assigned internally: ${assigned.name}` : `Suggested department: ${row.suggested_department || "Municipal general review"} · Awaiting admin assignment`;
      const form = document.createElement("form"); form.className = "admin-status-form";
      const label = document.createElement("label"); label.textContent = row.incident_id ? "Update status for all reports in this incident" : "Update status";
      const select = document.createElement("select"); select.setAttribute("aria-label", `Status for ${row.code}`);
      for (const status of ["submitted", "under_review", "in_progress", "resolved", "rejected"]) {
        const option = document.createElement("option"); option.value = status; option.textContent = statusName(status); option.selected = status === row.status; select.append(option);
      }
      label.append(select);
      const noteLabel = document.createElement("label"); noteLabel.textContent = "Internal note (optional)";
      const note = document.createElement("input"); note.maxLength = 500; note.placeholder = "Visible to staff only"; noteLabel.append(note);
      const submit = document.createElement("button"); submit.type = "submit"; submit.textContent = "Save status";
      const result = document.createElement("p"); result.className = "result"; result.setAttribute("aria-live", "polite");
      form.append(label, noteLabel, submit, result);
      form.addEventListener("submit", async event => {
        event.preventDefault(); submit.disabled = true;
        try {
          const path = row.incident_id ? `/admin/incidents/${encodeURIComponent(row.incident_id)}/status` : `/admin/complaints/${encodeURIComponent(row.id)}/status`;
          await api(path, {method:"PATCH", body:JSON.stringify({new_status:select.value, note:note.value.trim() || null})}, true);
          await refreshAdmin();
          refreshNotifications();
        } catch (error) { message(result, error.message, true); }
        finally { submit.disabled = false; }
      });
      article.append(selection, title, body, meta, departmentInfo, form);
      if (row.incident_id || (row.status === "submitted" && row.category)) {
        const routeForm = document.createElement("form"); routeForm.className = "admin-status-form";
        const routeLabel = document.createElement("label"); routeLabel.textContent = row.incident_id ? "Assign incident to an internal department" : "Assign this report to an internal department";
        const routeSelect = document.createElement("select");
        const placeholder = document.createElement("option"); placeholder.value = ""; placeholder.textContent = "Choose a department"; routeSelect.append(placeholder);
        const defaultDepartment = {drainage_sewage:"municipal_drainage", roads:"municipal_roads", sanitation:"municipal_sanitation", water:"water_services", lighting:"street_lighting", other:"municipal_review"}[row.category];
        for (const department of departments) {
          const option = document.createElement("option"); option.value = department.code; option.textContent = department.name;
          option.selected = department.code === (row.incidents?.department_code || defaultDepartment); routeSelect.append(option);
        }
        routeSelect.required = true; routeLabel.append(routeSelect);
        const routeButton = document.createElement("button"); routeButton.type = "submit"; routeButton.textContent = "Assign department";
        const routeMessage = document.createElement("p"); routeMessage.className = "result"; routeMessage.setAttribute("aria-live", "polite");
        routeForm.append(routeLabel, routeButton, routeMessage);
        routeForm.addEventListener("submit", async event => {
          event.preventDefault(); routeButton.disabled = true; let incidentId = row.incident_id;
          try {
            if (!incidentId) {
              const incident = await api("/admin/incidents/confirm", {method:"POST", body:JSON.stringify({complaint_ids:[row.id]})}, true);
              incidentId = incident.incident_id;
            }
            await api(`/admin/incidents/${encodeURIComponent(incidentId)}/department`, {method:"PATCH", body:JSON.stringify({department_code:routeSelect.value})}, true);
            await refreshAdmin();
            message($("admin-result"), "Department assigned inside JANASETU. No external delivery was made.");
          } catch (error) {
            if (incidentId && !row.incident_id) { await refreshAdmin(); message($("admin-result"), "Incident created, but the department was not assigned. Please try assigning it below.", true); }
            else message(routeMessage, error.message, true);
          }
          finally { routeButton.disabled = false; }
        });
        article.append(routeForm);
      } else if (!row.incident_id) {
        const routeHelp = document.createElement("p"); routeHelp.className = "input-hint";
        routeHelp.textContent = row.category ? "Department assignment is available for new or already grouped reports. This report is not grouped and is no longer in the submitted status." : "A classified category is needed before this report can be assigned.";
        article.append(routeHelp);
      }
      list.append(article);
    }
    loadDepartmentGroups(token, departments);
  } catch {
    if (token !== accessToken) return;
    $('admin-page-link')?.remove();
    if ($('admin-access-message')) {
      $('admin-access-message').hidden = false;
      $('admin-access-message').textContent = 'Administrator access is required, or the dashboard could not be loaded. Please check your account and connection.';
    }
    $("admin-panel").hidden = true;
    if ($("admin-map-panel")) $("admin-map-panel").hidden = true;
    window.clearDensityMap?.();
  }
}

async function loadDepartmentGroups(token, departments) {
  const panel = $("admin-panel");
  let section = $("suggested-groups");
  if (!section) {
    section = document.createElement("section"); section.id = "suggested-groups"; section.className = "intelligence-panel";
    panel.insertBefore(section, $("admin-list"));
  }
  section.textContent = "Finding possible report groups...";
  try {
    const data = await api("/admin/report-groups", {}, true);
    if (token !== accessToken) return;
    section.replaceChildren();
    const heading = document.createElement("h3"); heading.textContent = "Suggested groups"; section.append(heading);
    const description = document.createElement("p"); description.className = "card-description";
    description.textContent = "Nearby similar reports are suggestions. Confirm the group before assigning it; this does not send it to an external authority."; section.append(description);
    if (data.truncated) { const notice = document.createElement("p"); notice.textContent = "Suggestions cover the latest 1,000 ungrouped reports only."; section.append(notice); }
    if (!data.groups.length) { const empty = document.createElement("p"); empty.textContent = "No similar ungrouped reports found."; section.append(empty); }
    for (const group of data.groups) {
      const card = document.createElement("article"); card.className = "dependency-card";
      const title = document.createElement("strong"); title.textContent = `${group.category.replaceAll("_", " ")} · ${group.reports.length} reports`;
      const codes = document.createElement("p"); codes.textContent = group.reports.map(report => report.code).join(" · ");
      const label = document.createElement("label"); label.textContent = "Department for this group";
      const select = document.createElement("select");
      for (const department of departments) { const option = document.createElement("option"); option.value = department.code; option.textContent = department.name; option.selected = department.code === group.suggested_department_code; select.append(option); }
      label.append(select);
      const action = document.createElement("button"); action.type = "button"; action.textContent = "Confirm group and assign";
      const result = document.createElement("p"); result.className = "result"; result.setAttribute("aria-live", "polite");
      action.addEventListener("click", async () => {
        action.disabled = true; let incidentId;
        try {
          const incident = await api("/admin/incidents/confirm", {method:"POST", body:JSON.stringify({complaint_ids:group.report_ids})}, true);
          incidentId = incident.incident_id;
          await api(`/admin/incidents/${encodeURIComponent(incidentId)}/department`, {method:"PATCH", body:JSON.stringify({department_code:select.value})}, true);
          await refreshAdmin();
          message($("admin-result"), "Group confirmed and assigned inside JANASETU. No external delivery was made.");
        } catch (error) {
          if (incidentId) { await refreshAdmin(); message($("admin-result"), "Group created, but assignment failed. Assign a department from its report below.", true); }
          else message(result, error.message, true);
        } finally { action.disabled = false; }
      });
      card.append(title, codes, label, action, result); section.append(card);
    }
  } catch {
    if (token === accessToken) section.textContent = "Could not load suggested groups. Refresh to try again.";
  }
}
$("refresh-admin").addEventListener("click", refreshAdmin);
$("confirm-incident").addEventListener("click", async () => {
  const ids = [...document.querySelectorAll(".incident-selection:checked")].map(input => input.value);
  if (!ids.length) return message($("admin-result"), "Select at least one report.", true);
  const button = $("confirm-incident"); button.disabled = true;
  try {
    await api("/admin/incidents/confirm", {method:"POST", body:JSON.stringify({complaint_ids:ids})}, true);
    await refreshAdmin();
    message($("admin-result"), "Incident confirmed.");
  } catch (error) { message($("admin-result"), error.message, true); }
  finally { button.disabled = false; }
});

async function loadIntelligence() {
  const list = $("dependency-list"); list.textContent = "Loading connections...";
  try {
    const [data, hypotheses] = await Promise.all([api("/admin/dependency-candidates", {}, true), api("/admin/hypotheses", {}, true)]);
    list.replaceChildren();
    if (!data.candidates.length) list.textContent = "No candidates yet. Confirm incidents to find possible connections.";
    for (const candidate of data.candidates) {
      const card = document.createElement("article"); card.className = "dependency-card";
      const graph = document.createElement("div"); graph.className = "dependency-graph";
      for (const [index, code] of candidate.evidence_codes.entries()) {
        if (index) { const line = document.createElement("span"); line.className = "dependency-line"; line.textContent = "possible link"; graph.append(line); }
        const node = document.createElement("strong"); node.textContent = code; graph.append(node);
      }
      const heading = document.createElement("h3"); heading.textContent = candidate.possible_cause;
      const evidence = document.createElement("p"); evidence.textContent = `${candidate.distance_m} m apart · ${candidate.time_delta_hours} hours apart · ${candidate.rule_id}`;
      const state = document.createElement("p"); state.textContent = `Review: ${candidate.review?.review_state || "pending"} · Verification required`;
      const result = document.createElement("p"); result.className = "result"; result.setAttribute("aria-live", "polite");
      const review = document.createElement("button"); review.type = "button"; review.textContent = "Confirm link";
      const reject = document.createElement("button"); reject.type = "button"; reject.className = "secondary"; reject.textContent = "Reject";
      const act = async review_state => {
        review.disabled = true; reject.disabled = true;
        try {
          await api("/admin/dependencies/review", {method:"POST", body:JSON.stringify({incident_a:candidate.incident_a, incident_b:candidate.incident_b, rule_id:candidate.rule_id, review_state})}, true);
          await loadIntelligence();
        } catch (error) { message(result, error.message, true); }
        finally { review.disabled = false; reject.disabled = false; }
      };
      review.addEventListener("click", () => act("confirmed")); reject.addEventListener("click", () => act("rejected"));
      card.append(graph, heading, evidence, state, review, reject);
      if (candidate.review?.review_state === "confirmed") {
        const hypothesis = document.createElement("button"); hypothesis.type = "button"; hypothesis.className = "secondary"; hypothesis.textContent = "Suggest hypothesis";
        hypothesis.addEventListener("click", async () => {
          hypothesis.disabled = true;
          try { await api("/admin/hypotheses", {method:"POST",body:JSON.stringify({dependency_link_ids:[candidate.review.id]})}, true); await loadIntelligence(); }
          catch (error) { message(result, error.message, true); hypothesis.disabled = false; }
        });
        card.append(hypothesis);
      }
      card.append(result); list.append(card);
    }
    const output = $("hypothesis-list"); output.replaceChildren();
    if (!hypotheses.length) output.textContent = "No hypotheses yet.";
    for (const item of hypotheses) {
      const card = document.createElement("article"); card.className = "dependency-card";
      const heading = document.createElement("strong"); heading.textContent = item.possible_cause;
      const detail = document.createElement("p"); detail.textContent = "Rule-based suggestion · Verification required";
      const alternatives = document.createElement("ul");
      for (const alternative of item.alternatives) { const entry = document.createElement("li"); entry.textContent = alternative; alternatives.append(entry); }
      card.append(heading, detail, alternatives); output.append(card);
    }
  } catch (error) { message(list, error.message, true); }
}
$("load-dependencies").addEventListener("click", loadIntelligence);

async function loadRecurrences() {
  const list = $("recurrence-list"); list.textContent = "Checking reports...";
  try {
    const data = await api("/admin/recurrences", {}, true);
    list.replaceChildren();
    if (!data.candidates.length) list.textContent = "No suspected recurrences found.";
    for (const candidate of data.candidates) {
      const card = document.createElement("article"); card.className = "dependency-card";
      const heading = document.createElement("strong"); heading.textContent = "Suspected recurrence";
      const codes = document.createElement("p"); codes.textContent = `Previous report: ${candidate.prior_report_code} · New report: ${candidate.new_report_code}`;
      const details = document.createElement("p"); details.textContent = `Previous resolution: ${new Date(candidate.prior_resolved_at).toLocaleString()} · New report: ${new Date(candidate.new_report_at).toLocaleString()}`;
      const evidence = document.createElement("p"); evidence.textContent = `${candidate.distance_m} m apart · ${candidate.similarity}% text similarity · Review: ${candidate.review?.review_state || "pending"}`;
      const result = document.createElement("p"); result.className = "result"; result.setAttribute("aria-live", "polite");
      const confirm = document.createElement("button"); confirm.type = "button"; confirm.textContent = "Confirm for follow-up";
      const reject = document.createElement("button"); reject.type = "button"; reject.className = "secondary"; reject.textContent = "Reject";
      const review = async review_state => {
        confirm.disabled = true; reject.disabled = true;
        try {
          await api("/admin/recurrences/review", {method:"POST", body:JSON.stringify({new_incident_id:candidate.new_incident_id, prior_incident_id:candidate.prior_incident_id, review_state})}, true);
          await loadRecurrences();
        } catch (error) { message(result, error.message, true); }
        finally { confirm.disabled = false; reject.disabled = false; }
      };
      confirm.addEventListener("click", () => review("confirmed"));
      reject.addEventListener("click", () => review("rejected"));
      card.append(heading, codes, details, evidence, confirm, reject, result); list.append(card);
    }
  } catch (error) { message(list, error.message, true); }
}
$("load-recurrences").addEventListener("click", loadRecurrences);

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
