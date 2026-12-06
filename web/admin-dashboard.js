(() => {
  let revision = 0;
  const node = (tag, className, text) => {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  };
  const pretty = value => (value || 'Unclassified').replaceAll('_', ' ');
  const openSection = (buttonId, targetId) => {
    document.getElementById(buttonId)?.click();
    document.getElementById(targetId)?.scrollIntoView({behavior: 'smooth', block: 'start'});
  };
  function metric(title, value, detail, symbol) {
    const card = node('article', 'dashboard-card dashboard-metric');
    const top = node('div', 'dashboard-metric-top');
    top.append(node('span', 'dashboard-label', title), node('span', 'dashboard-symbol', symbol));
    const number = node('strong', 'dashboard-value', String(value));
    card.append(top, number, node('p', 'dashboard-hint', detail));
    return {card, number};
  }
  function breakdown(title, values, empty) {
    const card = node('article', 'dashboard-card dashboard-breakdown');
    const head = node('div', 'dashboard-card-head');
    head.append(node('h3', '', title), node('span', 'dashboard-label', 'LATEST 50'));
    card.append(head);
    const entries = Object.entries(values).sort((a, b) => b[1] - a[1]);
    if (!entries.length) { card.append(node('p', 'dashboard-empty', empty)); return card; }
    const max = Math.max(...entries.map(entry => entry[1]));
    for (const [label, count] of entries) {
      const row = node('div', 'dashboard-bar-row');
      const bar = node('span', 'dashboard-bar');
      const fill = node('span', 'dashboard-bar-fill'); fill.style.width = `${count / max * 100}%`; bar.append(fill);
      row.append(node('span', 'dashboard-bar-label', pretty(label)), bar, node('strong', '', String(count)));
      card.append(row);
    }
    return card;
  }
  window.renderAdminDashboard = ({reports, token, load, isCurrent}) => {
    const currentRevision = ++revision;
    const isStillCurrent = () => currentRevision === revision && isCurrent(token) && root.isConnected;
    const panel = document.getElementById('admin-panel');
    let root = document.getElementById('admin-dashboard');
    if (!root) { root = node('section', 'admin-dashboard'); root.id = 'admin-dashboard'; panel.insertBefore(root, document.getElementById('confirm-incident')); }
    root.replaceChildren();
    const header = node('div', 'dashboard-header');
    const heading = node('div'); heading.append(node('p', 'dashboard-eyebrow', 'ADMIN OVERVIEW'), node('h2', '', 'See the connections.'), node('p', 'dashboard-subtitle', 'A snapshot of recent reports and possible links.'));
    const refresh = node('button', 'dashboard-refresh', 'Refresh overview'); refresh.type = 'button'; refresh.addEventListener('click', () => document.getElementById('refresh-admin').click());
    header.append(heading, refresh); root.append(header);
    const scope = node('p', 'dashboard-scope', 'Report counts use the latest 50 reports. Connection and recurrence suggestions scan up to 1,000 reports or incidents and require human review.'); root.append(scope);
    const now = Date.now(), sevenDaysAgo = now - 7 * 86400000;
    const recentWeek = reports.filter(row => { const timestamp = Date.parse(row.created_at); return timestamp >= sevenDaysAgo && timestamp <= now; }).length;
    const linked = new Set(reports.map(row => row.incident_id).filter(Boolean)).size;
    const submitted = reports.filter(row => row.status === 'submitted').length;
    const metrics = node('div', 'dashboard-metrics');
    metrics.append(metric('Reports in last 7 days', recentWeek, 'Among the latest 50 reports', '▤').card,
                   metric('Linked incidents', linked, 'Represented in recent reports', '⌘').card,
                   metric('Submitted reports', submitted, 'Current status: report received', '◷').card);
    const recurrenceMetric = metric('Possible recurrences', '—', 'Checking recent incident history', '↻'); metrics.append(recurrenceMetric.card); root.append(metrics);
    const primary = node('div', 'dashboard-grid');
    const causeCard = node('article', 'dashboard-card dashboard-feature');
    causeCard.append(node('h3', '', 'Possible shared cause'), node('p', 'dashboard-label', 'EVIDENCE-LINKED SUGGESTION'));
    const causeBody = node('div', 'dashboard-feature-body'); causeBody.append(node('p', 'dashboard-empty', 'Checking for possible connections...')); causeCard.append(causeBody);
    const recentCard = node('article', 'dashboard-card dashboard-feature');
    const recentHead = node('div', 'dashboard-card-head'); const recentTitle = node('div'); recentTitle.append(node('h3', '', 'Recent signals'), node('p', 'dashboard-label', 'LATEST REPORTS'));
    const viewAll = node('button', 'dashboard-text-button', 'View all →'); viewAll.type = 'button'; viewAll.addEventListener('click', () => document.getElementById('admin-list').scrollIntoView({behavior:'smooth', block:'start'}));
    recentHead.append(recentTitle, viewAll); recentCard.append(recentHead);
    if (!reports.length) recentCard.append(node('p', 'dashboard-empty', 'No reports have been submitted yet.'));
    for (const row of reports.slice(0, 4)) {
      const item = node('div', 'dashboard-signal');
      item.append(node('span', 'dashboard-signal-icon', '◎'));
      const detail = node('div'); detail.append(node('strong', '', `${pretty(row.category)} · ${row.code}`), node('p', '', `${statusLabel(row.status)} · ${formatDate(row.created_at)}`));
      item.append(detail); recentCard.append(item);
    }
    primary.append(causeCard, recentCard); root.append(primary);
    const categories = {}, statuses = {};
    for (const row of reports) { const category = row.category || 'unclassified'; categories[category] = (categories[category] || 0) + 1; const status = row.status || 'unknown'; statuses[status] = (statuses[status] || 0) + 1; }
    const secondary = node('div', 'dashboard-grid'); secondary.append(breakdown('Reports by category', categories, 'No categories to show yet.'), breakdown('Resolution watch', statuses, 'No status data to show yet.')); root.append(secondary);
    load('/admin/dependency-candidates').then(data => {
      if (!isStillCurrent()) return;
      causeBody.replaceChildren();
      const candidate = data.candidates.find(item => item.review?.review_state !== 'rejected');
      if (!candidate) { causeBody.append(node('p', 'dashboard-empty', 'No active possible connections found. Confirm separate incidents to look for evidence.')); return; }
      causeBody.append(node('strong', 'dashboard-cause', candidate.possible_cause), node('p', 'dashboard-hint', `${candidate.distance_m} m apart · ${candidate.time_delta_hours} hours apart`));
      const codes = node('div', 'dashboard-evidence');
      for (const code of candidate.evidence_codes || []) codes.append(node('span', '', code));
      causeBody.append(codes, node('p', 'dashboard-disclaimer', 'Possible cause only. Proximity does not establish causation; verification is required.'));
      const review = node('button', 'dashboard-review', 'Review evidence →'); review.type = 'button'; review.addEventListener('click', () => openSection('load-dependencies', 'dependency-list')); causeBody.append(review);
    }).catch(() => { if (isStillCurrent()) causeBody.textContent = 'Could not load possible connections. Use the review tools below.'; });
    load('/admin/recurrences').then(data => {
      if (!isStillCurrent()) return;
      recurrenceMetric.number.textContent = String(data.candidates.length);
      recurrenceMetric.card.querySelector('.dashboard-hint').textContent = 'Suggestions require review';
      const review = node('button', 'dashboard-text-button', 'Review recurrences →'); review.type = 'button'; review.addEventListener('click', () => openSection('load-recurrences', 'recurrence-list')); recurrenceMetric.card.append(review);
    }).catch(() => { if (isStillCurrent()) recurrenceMetric.card.querySelector('.dashboard-hint').textContent = 'Could not load suggestions'; });
  };
  function statusLabel(status) { return ({submitted:'Report received', under_review:'Under review', in_progress:'Action in progress', resolved:'Resolved', rejected:'Rejected'})[status] || pretty(status); }
  function formatDate(value) { const date = new Date(value); return Number.isNaN(date.getTime()) ? 'Date unavailable' : date.toLocaleDateString(); }
})();
