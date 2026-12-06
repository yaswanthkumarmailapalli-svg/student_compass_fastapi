'use strict';

const API = {
  baseUrl: window.location.protocol === 'file:' ? 'http://127.0.0.1:8000' : window.location.origin,
  timeoutMs: 65000,
  async request(path, { method = 'GET', body = undefined, isForm = false } = {}) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), this.timeoutMs);
    try {
      const headers = isForm ? { Accept: 'application/json' } : { 'Content-Type': 'application/json', Accept: 'application/json' };
      const res = await fetch(this.baseUrl + path, {
        method,
        signal: ctrl.signal,
        headers,
        body: body ? (isForm ? body : JSON.stringify(body)) : undefined
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Server returned HTTP ' + res.status);
      }
      return await res.json();
    } catch (e) {
      throw new Error(e.name === 'AbortError' ? 'Request timed out.' : (e.message || 'Network error'));
    } finally {
      clearTimeout(timer);
    }
  }
};

const ROUTES = ['Scholarship', 'Counselling', 'Dual support', 'Academic'];
const NEXT_STATUS = { 'Assigned': 'In Progress', 'In Progress': 'Completed', 'Completed': 'In Progress' };
const THRESHOLDS = { high: 70, medium: 40 };
const STATUS_CLASS = { 'Unassigned': 'st-unassigned', 'Assigned': 'st-assigned', 'In Progress': 'st-progress', 'Completed': 'st-completed' };

const $ = id => document.getElementById(id);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const urgencyLabel = u => u >= 3 ? 'High support urgency' : u === 2 ? 'Moderate support urgency' : u === 1 ? 'Low support urgency' : 'Routine';
const statusPill = s => `<span class="st ${STATUS_CLASS[s] || ''}">${esc(s)}</span>`;
const fmtDate = iso => { if (!iso) return ''; const d = new Date(iso); return isNaN(d) ? '' : d.toLocaleString(); };

let mode = 'enrol';
let selectedBatch = 'latest';
let records = [];
let unassignedHighRisk = [];
let summary = null;
let evalData = null;
let modelInsights = null;
let govAudit = null;
let selectedId = null;
let detailReturn = null;
let dlgReturn = null;
let navLock = 0;

const modeLabel = () => ({ sem1: 'After semester 1', sem2: 'After semester 2' }[mode] || 'At enrollment');

async function loadBatchOptions() {
  try {
    const batches = await API.request(`/predictions/batches?prediction_mode=${encodeURIComponent(mode)}`);
    const sel = $('batchSelect');
    if (!sel) return;
    const opts = ['<option value="latest">Latest upload (current)</option>'];
    batches.forEach((b, idx) => {
      const tag = idx === 0 ? ' · Current' : '';
      const dt = fmtDate(b.uploaded_at);
      opts.push(`<option value="${esc(b.batch_id)}">${esc(b.batch_id)} (${b.student_count} students${tag})${dt ? ' · ' + esc(dt) : ''}</option>`);
    });
    opts.push('<option value="all">All saved batches (history combined)</option>');
    sel.innerHTML = opts.join('');
    sel.value = [...sel.options].some(o => o.value === selectedBatch) ? selectedBatch : 'latest';
    selectedBatch = sel.value;
  } catch (_) { }
}

async function loadAllFromBackend() {
  const filters = currentFilters();
  const bParam = `batch_id=${encodeURIComponent(selectedBatch)}`;
  let qUrl = `/predictions?limit=500&prediction_mode=${encodeURIComponent(mode)}&${bParam}`;
  if (filters.risk !== 'all') qUrl += `&risk_tier=${encodeURIComponent(filters.risk)}`;
  if (filters.route !== 'all') qUrl += `&suggested_route=${encodeURIComponent(filters.route)}`;
  if (filters.status !== 'all') qUrl += `&intervention_status=${encodeURIComponent(filters.status)}`;
  if (filters.q) qUrl += `&search=${encodeURIComponent(filters.q)}`;

  try {
    const [health, recs, sum, ev, insights, gov, highUnassigned] = await Promise.all([
      API.request('/health'),
      API.request(qUrl),
      API.request(`/predictions/summary?prediction_mode=${encodeURIComponent(mode)}&${bParam}`),
      API.request(`/api/v1/model/evaluation?prediction_mode=${encodeURIComponent(mode)}`),
      API.request(`/api/model-insights?prediction_mode=${encodeURIComponent(mode)}`),
      API.request(`/governance/audit?prediction_mode=${encodeURIComponent(mode)}`),
      API.request(`/predictions/unassigned-high?prediction_mode=${encodeURIComponent(mode)}&${bParam}`)
    ]);
    records = recs;
    summary = sum;
    evalData = ev;
    modelInsights = insights;
    govAudit = gov;
    unassignedHighRisk = highUnassigned;
    renderDatasource(health);
    renderAll();
    await loadBatchOptions();
    await loadOutreachHistory();
    await loadScholarshipApplications();
  } catch (err) {
    $('dsApi').textContent = 'Error · ' + err.message;
    $('dsApi').className = 'apistate-err';
    toast('Backend sync failed: ' + err.message, 'error');
  }
}

async function loadScholarshipApplications() {
  const select = $('scholarshipApplicationId');
  const recipientInput = $('scholarshipRecipient');
  if (!select) return;
  try {
    const applications = await API.request('/scholarship-applications');
    if (!applications.length) {
      select.innerHTML = '<option value="">No scholarship applications found in database</option>';
      if (recipientInput) recipientInput.value = '';
      return;
    }
    const previous = select.value;
    select.innerHTML = applications.map(item =>
      `<option value="${item.id}" data-email="${esc(item.coordinator_email || '')}">#${item.id} · ${esc(item.student_identifier)} · ${esc(item.scholarship_scheme)} (${esc(item.email_status || item.application_status)})</option>`
    ).join('');
    if (previous && applications.some(item => String(item.id) === String(previous))) {
      select.value = previous;
    }
    const syncRecipient = () => {
      const opt = select.options[select.selectedIndex];
      if (recipientInput) recipientInput.value = opt ? (opt.dataset.email || '') : '';
    };
    select.onchange = syncRecipient;
    syncRecipient();
  } catch (err) {
    select.innerHTML = '<option value="">Could not load scholarship applications</option>';
  }
}

async function loadQueueOnly() {
  const filters = currentFilters();
  let qUrl = `/predictions?limit=500&prediction_mode=${encodeURIComponent(mode)}&batch_id=${encodeURIComponent(selectedBatch)}`;
  if (filters.risk !== 'all') qUrl += `&risk_tier=${encodeURIComponent(filters.risk)}`;
  if (filters.route !== 'all') qUrl += `&suggested_route=${encodeURIComponent(filters.route)}`;
  if (filters.status !== 'all') qUrl += `&intervention_status=${encodeURIComponent(filters.status)}`;
  if (filters.q) qUrl += `&search=${encodeURIComponent(filters.q)}`;
  try {
    records = await API.request(qUrl);
    renderRows();
    syncPreview();
  } catch (err) {
    toast('Could not filter queue: ' + err.message, 'error');
  }
}

const lastNums = {};
function setNum(id, text) {
  const el = $(id); text = String(text);
  if (el.textContent !== text) {
    el.textContent = text;
    if (lastNums[id] !== undefined) {
      el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash');
      setTimeout(() => el.classList.remove('flash'), 700);
    }
  }
  lastNums[id] = text;
}

function renderDatasource(health) {
  const ok = health && health.database === 'connected';
  const batchTag = selectedBatch === 'latest' ? 'latest batch' : selectedBatch === 'all' ? 'all batches' : selectedBatch;
  $('dsSource').textContent = 'MySQL · dropout_predictor';
  $('dsRecords').textContent = (summary ? summary.total_assessed : records.length) + ' records (' + modeLabel() + ' · ' + batchTag + ')';
  $('dsPred').textContent = 'Trained Random Forest scoring · ' + modeLabel().toLowerCase();
  $('dsApi').textContent = ok ? 'Connected (MySQL active)' : ('DB: ' + (health ? health.database : 'unreachable'));
  $('dsApi').className = ok ? 'apistate-ok' : 'apistate-err';
  $('dsStore').textContent = 'MySQL prediction_records table · open demo access';
}

function renderAll() {
  renderKpis();
  renderDistribution();
  renderRows();
  renderFeatures();
  renderEvaluation();
  renderTriage();
  renderGovernance();
  renderNotifications();
  syncPreview();
}

function renderKpis() {
  const s = summary || { total_assessed: 0, high_priority_count: 0, medium_priority_count: 0, low_priority_count: 0, unassigned_high_risk: 0, assigned_not_started: 0, in_progress_count: 0, completed_interventions: 0, support_completed_pct: 0, risk_distribution: { high_pct: 0, medium_pct: 0, low_pct: 0 } };
  setNum('kpiTotal', s.total_assessed);
  $('kpiTotalHint').textContent = 'MySQL records · ' + modeLabel();
  setNum('kpiHigh', s.high_priority_count);
  $('kpiHighHint').textContent = `${s.risk_distribution.high_pct}% of cohort · ${s.unassigned_high_risk} unassigned`;
  setNum('kpiMedium', s.medium_priority_count);
  $('kpiMediumHint').textContent = `${s.risk_distribution.medium_pct}% of cohort`;
  setNum('kpiDone', s.completed_interventions);
  const started = s.assigned_not_started + s.in_progress_count + s.completed_interventions;
  $('kpiDoneHint').textContent = started ? `${s.assigned_not_started} assigned · ${s.in_progress_count} in progress · ${s.completed_interventions} completed` : 'No interventions started yet';
  $('kpiTrack').style.width = s.support_completed_pct + '%';
  $('kpiTrackWrap').setAttribute('aria-valuenow', String(s.support_completed_pct));
}

function renderDistribution() {
  const s = summary;
  const total = s ? s.total_assessed : 0;
  $('mcDropout').textContent = 'Dropout: ' + (s ? s.dropout_class_count : 0);
  $('mcEnrolled').textContent = 'Enrolled: ' + (s ? s.enrolled_monitoring : 0);
  $('mcGraduate').textContent = 'Graduate: ' + (s ? s.graduate_class_count : 0);

  if (!total) {
    $('distBody').innerHTML = '<div class="empty"><strong>No records in this view yet</strong>Use <b>+ Assess Student</b>, <b>Upload Batch CSV / Excel</b>, or switch the batch dropdown above to view previous uploads.</div>';
  } else {
    const rows = [
      ['High risk', 'd-high', s.risk_distribution.high_pct, s.high_priority_count],
      ['Medium risk', 'd-medium', s.risk_distribution.medium_pct, s.medium_priority_count],
      ['Low risk', 'd-low', s.risk_distribution.low_pct, s.low_priority_count]
    ];
    $('distBody').innerHTML = rows.map(([lbl, cls, pct, cnt]) =>
      `<div class="tier"><span class="dot ${cls}"></span><span>${lbl}</span><div class="bar"><i class="${cls}" style="width:${pct}%"></i></div><strong>${pct}%</strong><span class="muted" style="width:70px">${cnt} of ${total}</span></div>`
    ).join('');
  }
  $('distSub').textContent = `${total} MySQL records · ${modeLabel()}`;
  $('distNote').textContent = `Provisional demonstration thresholds only (not validation-tuned): High ≥ ${THRESHOLDS.high}%, Medium ${THRESHOLDS.medium}–${THRESHOLDS.high - 1}%, Low < ${THRESHOLDS.medium}%.`;
}

function currentFilters() {
  return {
    q: $('search').value.trim(),
    risk: $('riskFilter').value,
    route: $('routeFilter').value,
    status: $('statusFilter').value
  };
}

function renderRows() {
  const sr = $('search'), gs = $('globalSearch');
  if (gs.value !== sr.value) gs.value = sr.value;

  const f = currentFilters();
  const filtering = f.q || f.risk !== 'all' || f.route !== 'all' || f.status !== 'all';
  const total = summary ? summary.total_assessed : records.length;

  $('queueCount').textContent = total ? `Showing ${records.length} of ${total} MySQL records` : 'No records in MySQL for this horizon/batch';
  $('queueTable').classList.toggle('hidden', !records.length);
  $('queueEmpty').classList.toggle('hidden', records.length > 0);
  if (!records.length) {
    $('emptyTitle').textContent = total ? 'No matching students' : 'No student records in this batch yet';
    $('emptyText').textContent = total ? 'No records match the current search and filter controls.' : 'Assess a student, upload a cohort CSV/Excel file, or choose a past upload from the batch selector above.';
    $('emptyClear').classList.toggle('hidden', !filtering);
  }

  $('studentRows').innerHTML = records.map((r, idx) => {
    const riskPct = r.risk || Math.round(r.dropout_probability * 100);
    const tierCls = r.risk_tier.toLowerCase();
    const st = r.intervention_status || 'Unassigned';
    const routeShown = r.assigned_route || r.suggested_route;
    return `<tr>
      <td data-label="Priority"><strong>${idx + 1}</strong></td>
      <td data-label="Student"><span class="student">${esc(r.student_identifier)}</span><div class="muted">Masked ID · Urgency ${r.urgency_level}/3</div></td>
      <td data-label="Dropout risk"><span><span class="riskbar" aria-hidden="true"><i class="${tierCls}" style="width:${riskPct}%"></i></span><strong>${riskPct}%</strong></span></td>
      <td data-label="Tier"><span class="pill ${tierCls}">${esc(r.risk_tier)}</span></td>
      <td data-label="Top driver">${esc(r.top_driver)}</td>
      <td data-label="Suggested route"><span class="tag">${esc(routeShown)}</span>${r.assigned_route && r.assigned_route !== r.suggested_route ? `<div class="muted">Model: ${esc(r.suggested_route)}</div>` : ''}</td>
      <td data-label="Status">${statusPill(st)}</td>
      <td><button class="ghost" data-action="view-student" data-id="${r.id}">View →</button></td>
    </tr>`;
  }).join('');
}

function renderFeatures() {
  const data = modelInsights || {};
  const verified = data.verified === true;
  const horizon = modeLabel();
  const metric = (label, value) => {
    const n = Number(value);
    const shown = Number.isFinite(n) ? `${(n * 100).toFixed(1)}%` : 'Unavailable';
    return `<div class="tile${Number.isFinite(n) ? ' key' : ''}"><small>${label}</small><div class="big">${shown}</div></div>`;
  };
  $('insightModelSummary').textContent = `${data.model_name || 'Model metadata unavailable'} · ${horizon} · ${Number(data.cohort?.total_students || 0)} saved records`;
  $('insightModelBadge').textContent = verified ? 'Verified model' : 'Trained model unavailable';
  $('insightModelBadge').className = verified ? 'pill low' : 'pill medium';
  $('modeNote').hidden = verified;
  $('modeNote').innerHTML = verified ? '' : `<strong>Trained model unavailable:</strong> ${esc(data.verification_message || 'The configured student_dropout_model.pkl could not be loaded.')}`;
  $('insightMetrics').innerHTML = verified && data.validation_metrics
    ? metric('Test accuracy', data.validation_metrics.accuracy) + metric('Macro F1', data.validation_metrics.macro_f1) + metric('Weighted F1', data.validation_metrics.weighted_f1)
    : '';

  const features = verified ? (data.feature_importances || []).slice(0, 8) : [];
  $('featureList').innerHTML = verified
    ? `<h4 class="insight-section-title">Top predictive features</h4>${features.length ? features.map(f => {
      const pct = Math.max(0, Math.min(100, Number(f.bar_pct) || 0));
      return `<div class="feature"><span>${esc(f.name)}</span><div class="bar" role="progressbar" aria-label="${esc(f.name)} importance" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}" title="Relative feature importance"><i style="width:${pct}%"></i></div><em>${Number(f.importance).toFixed(3)}</em></div>`;
    }).join('') : '<div class="empty">Feature importances are unavailable in this artifact.</div>'}`
    : '<div class="empty insight-empty">The trained model artifact is unavailable. See saved cohort driver frequencies below.</div>';

  const riskDrivers = data.risk_drivers || [];
  $('cohortDrivers').innerHTML = riskDrivers.length ? riskDrivers.map(item => {
    const pct = Math.max(0, Math.min(100, Number(item.share_pct) || 0));
    return `<div class="insight-row"><div class="insight-row-head"><span>${esc(item.name)}</span><strong>${item.student_count} students · ${pct.toFixed(1)}%</strong></div><div class="insight-track" role="progressbar" aria-label="${esc(item.name)} frequency" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}" title="${pct.toFixed(1)}% of high- and medium-priority students"><i style="width:${pct}%"></i></div></div>`;
  }).join('') : '<div class="empty">No high- or medium-priority records with saved risk drivers in this horizon.</div>';

  const weights = data.rule_weights || data.active_rule_weights || [];
  const modelConfig = data.model_configuration || {};
  const showModelConfig = verified || weights.length === 0;
  const ruleTitle = $('ruleChartTitle');
  ruleTitle.textContent = showModelConfig ? 'Model Configuration & Validation' : 'Active Scoring Rule Weights';
  $('ruleHorizonLabel').hidden = showModelConfig;
  $('modelConfigSub').hidden = !showModelConfig;
  $('modelConfigSub').textContent = showModelConfig ? 'Trained artifact settings and held-out Semester 2 validation' : '';
  $('ruleWeights').hidden = showModelConfig;
  $('modelConfigRows').hidden = !showModelConfig;
  if (showModelConfig) {
    const classes = (modelConfig.target_classes || ['Dropout', 'Enrolled', 'Graduate']).join(', ');
    const modelAvailable = verified;
    const algorithm = modelConfig.algorithm || (modelAvailable ? 'RandomForestClassifier' : 'Unavailable');
    const estimatorCount = modelConfig.n_estimators ?? (modelAvailable ? 300 : null);
    const benchmark = modelConfig.validation_benchmark || {};
    const accuracy = Number(benchmark.accuracy);
    const macroF1 = Number(benchmark.macro_f1);
    const weightedF1 = Number(benchmark.weighted_f1);
    const benchmarkText = [
      Number.isFinite(accuracy) ? `${(accuracy * 100).toFixed(2)}% Accuracy` : 'Accuracy unavailable',
      Number.isFinite(macroF1) ? `${macroF1.toFixed(4)} Macro F1` : 'Macro F1 unavailable',
      Number.isFinite(weightedF1) ? `${weightedF1.toFixed(4)} Weighted F1` : 'Weighted F1 unavailable',
    ].join(' · ');
    const rows = [
      ['Algorithm', modelAvailable ? `${algorithm} (${estimatorCount} trees, ${(modelConfig.criterion || 'gini') === 'gini' ? 'Gini' : modelConfig.criterion} criterion, max_features="${modelConfig.max_features || 'sqrt'}")` : algorithm],
      ['Framework', modelConfig.framework_version ? `scikit-learn ${modelConfig.framework_version}` : 'Unavailable'],
      ['Input Schema', modelConfig.input_feature_count ? `${modelConfig.input_feature_count} features (3-class target: ${classes})` : 'Unavailable'],
      ['Validation Benchmark (Semester 2)', benchmarkText],
    ];
    $('modelConfigRows').innerHTML = rows.map(([label, value]) =>
      `<div class="model-config-row"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`
    ).join('');
  } else {
    $('ruleHorizonLabel').textContent = `${horizon} · active scoring rules`;
    $('ruleWeights').innerHTML = weights.map(rule =>
      `<div class="rule-row" title="${esc(rule.detail)}"><span>${esc(rule.name)}<small>${esc(rule.detail)}</small></span><strong>${esc(rule.weight)}</strong></div>`
    ).join('');
  }

  const tiers = data.risk_tiers || [];
  $('insightTiers').innerHTML = tiers.map(row => {
    const pct = Math.max(0, Math.min(100, Number(row.share_pct) || 0));
    const avg = (Number(row.average_dropout_probability) * 100 || 0).toFixed(1);
    return `<div class="tier insight-tier"><span class="dot d-${row.tier.toLowerCase()}"></span><span>${esc(row.outcome)} / ${esc(row.tier)}</span><div class="bar" role="progressbar" aria-label="${esc(row.tier)} tier share" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}" title="${pct.toFixed(1)}% of cohort"><i class="d-${row.tier.toLowerCase()}" style="width:${pct}%"></i></div><strong>${row.student_count}</strong><span class="muted">Avg. risk ${avg}%</span></div>`;
  }).join('') || '<div class="empty">No cohort records in this horizon yet.</div>';

  const subgroups = data.subgroups || [];
  $('insightSubgroups').innerHTML = subgroups.length ? subgroups.map(row =>
    `<tr><td data-label="Group">${esc(row.dimension)} · ${esc(row.subgroup)}</td><td data-label="Students">${row.total}</td><td data-label="High risk">${row.high_count} (${Number(row.high_rate_pct).toFixed(1)}%)</td><td data-label="Avg. risk">${(Number(row.average_dropout_probability) * 100).toFixed(1)}%</td></tr>`
  ).join('') : '<tr><td colspan="4">No subgroup records in this horizon yet.</td></tr>';

  const badge = $('modeStatus');
  badge.textContent = verified ? 'Verified Random Forest' : 'Trained model unavailable';
  badge.className = verified ? 'pill low' : 'pill medium';
}

const pct1 = v => (v * 100).toFixed(1) + '%';
function validateEvaluation(ev) {
  const errs = [];
  if (!ev || typeof ev !== 'object') return ['No evaluation payload.'];
  if (ev.verified !== true) errs.push('Not marked verified.');
  const m = ev.metrics || {}, d = m.dropout || {};
  [['dropout precision', d.precision], ['dropout recall', d.recall], ['dropout F1', d.f1], ['macro F1', m.macroF1], ['accuracy', m.accuracy]].forEach(([n, v]) => {
    if (typeof v !== 'number' || !isFinite(v)) errs.push('Missing ' + n);
  });
  return errs;
}

function renderEvaluation() {
  const ev = evalData;
  const errs = validateEvaluation(ev);
  if (errs.length) {
    $('evalBody').innerHTML = '<div class="empty"><strong>Evaluation metrics unavailable</strong></div>';
    $('evalStatus').textContent = 'Unavailable'; $('evalStatus').className = 'pill medium';
    return;
  }
  const tile = (label, val, key) => `<div class="tile${key ? ' key' : ''}"><small>${label}</small><div class="big">${pct1(val)}</div></div>`;
  const m = ev.metrics;
  const { labels: L, matrix: M } = ev.confusionMatrix;
  const max = Math.max(1, ...M.flat());
  $('evalBody').innerHTML = `
    <div class="eval-meta">
      <div><small>Model</small><strong>${esc(ev.modelName)}</strong></div>
      <div><small>Test dataset</small><strong>${esc(ev.dataset.name)}</strong></div>
      <div><small>Test records</small><strong>${ev.dataset.nTest.toLocaleString()}</strong></div>
      <div><small>Horizon</small><strong>${modeLabel()}</strong></div>
    </div>
    <div class="metric-tiles">
      ${tile('Dropout precision', m.dropout.precision, true)}
      ${tile('Dropout recall', m.dropout.recall, true)}
      ${tile('Dropout F1-score', m.dropout.f1, true)}
      ${tile('Macro F1-score', m.macroF1)}
      ${tile('Accuracy', m.accuracy)}
    </div>
    <p class="cm-caption">Confusion matrix (rows = actual class, columns = predicted class)</p>
    <div class="cm-wrap"><table class="cm"><thead><tr><th scope="col"></th>${L.map(l => `<th scope="col">Predicted ${esc(l)}</th>`).join('')}</tr></thead><tbody>
      ${M.map((row, i) => `<tr><th scope="row" class="rowh">Actual ${esc(L[i])}</th>${row.map((v, j) => `<td class="${i === j ? 'diag' : ''}" style="background:color-mix(in srgb,var(--primary) ${Math.round(v / max * 40)}%,transparent)">${v.toLocaleString()}</td>`).join('')}</tr>`).join('')}
    </tbody></table></div>`;
  $('evalStatus').textContent = 'Verified result'; $('evalStatus').className = 'pill low';
}

function renderTriage() {
  const s = summary || { unassigned_high_risk: 0, assigned_not_started: 0, in_progress_count: 0, completed_interventions: 0 };
  setNum('ctUnassigned', s.unassigned_high_risk);
  setNum('ctAssigned', s.assigned_not_started);
  setNum('ctProgress', s.in_progress_count);
  setNum('ctCompleted', s.completed_interventions);
}

function renderGovernance() {
  const g = govAudit;
  if (!g) return;
  $('govBadge').textContent = g.fairness_status;
  $('govBadge').className = 'pill medium';

  const checks = [
    ['Student identifiers masked (STU-XXXX)', '<span class="pill low">Enforced</span>', `${g.masked_identifiers_pct}% of ${g.total_records} MySQL records anonymized.`],
    ['Advisor verification notes', '<span class="pill medium">Partial</span>', `${g.assigned_audit_count} assignment(s) stored; mandatory verification is not enforced.`],
    ['Demographic-feature governance', '<span class="pill medium">Review required</span>', 'Age and gender are model inputs; review subgroup outcomes before using scores to guide support.'],
    ['Student outreach delivery', '<span class="pill medium">Preview only</span>', 'No student message delivery is implemented; preview endpoint only.'],
    ['Leakage guardrail allowlist', '<span class="pill low">Enforced</span>', `Excluded in ${g.prediction_mode} mode: ${g.excluded_fields.join(', ')}.`],
    ['Subgroup risk-flag monitoring (not fairness audit)', '<span class="pill medium">Monitoring only</span>', 'Descriptive high-tier flag rates only; no ground-truth outcomes are available for a fairness performance audit.']
  ];
  $('privacyAuditRows').innerHTML = checks.map(([c, st, note]) =>
    `<tr><td data-label="Check">${c}</td><td data-label="Status">${st}</td><td data-label="Evidence">${esc(note)}</td></tr>`
  ).join('');

  if (g.subgroup_metrics && g.subgroup_metrics.length) {
    $('subgroupFairnessWrap').innerHTML = `
      <div class="sub" style="margin-bottom:8px;font-weight:600">Subgroup Risk-Flag Monitoring (MySQL) · not a fairness certification</div>
      <div class="table-wrap"><table class="fair-table"><thead><tr><th>Dimension</th><th>Subgroup</th><th>Students</th><th>High / Med / Low</th><th>High Flag Rate</th></tr></thead><tbody>
        ${g.subgroup_metrics.map(row => `<tr>
          <td data-label="Dimension">${esc(row.dimension)}</td>
          <td data-label="Subgroup"><strong>${esc(row.subgroup)}</strong></td>
          <td data-label="Students">${row.total}</td>
          <td data-label="Tiers">${row.high_count} / ${row.medium_count} / ${row.low_count}</td>
          <td data-label="High Rate"><span class="pill ${row.high_rate_pct >= 60 ? 'high' : row.high_rate_pct >= 30 ? 'medium' : 'low'}">${row.high_rate_pct}%</span></td>
        </tr>`).join('')}
      </tbody></table></div>`;
  } else {
    $('subgroupFairnessWrap').innerHTML = '<div class="sub">Score at least one student to populate live subgroup fairness metrics.</div>';
  }
}

function renderNotifications() {
  const s = summary || { unassigned_high_risk: 0, high_priority_count: 0, in_progress_count: 0, assigned_not_started: 0 };
  const n = s.unassigned_high_risk;
  const b = $('notifBadge');
  b.textContent = n; b.hidden = !n;
  const students = unassignedHighRisk.length
    ? unassignedHighRisk.map(r => `<button class="menu-item" role="menuitem" data-action="open-notif-student" data-id="${r.id}"><svg class="ic" aria-hidden="true"><use href="#i-alert"/></svg><span>${esc(r.student_identifier)} · ${r.risk || Math.round(r.dropout_probability * 100)}% risk<small>${esc(r.top_driver)} · Open triage record</small></span></button>`).join('')
    : '<div class="menu-item muted">No unassigned high-risk students</div>';
  $('notifMenu').innerHTML = `<div class="menu-head"><strong>Notifications</strong>${n} high-tier review${n === 1 ? '' : 's'} awaiting assignment</div>
    ${students}
    <button class="menu-item" role="menuitem" data-action="go" data-go="students"><svg class="ic" aria-hidden="true"><use href="#i-alert"/></svg><span>Review the high-priority queue<small>${n} unassigned of ${s.high_priority_count} high-tier records</small></span></button>
    <button class="menu-item" role="menuitem" data-action="go" data-go="interventions"><svg class="ic" aria-hidden="true"><use href="#i-clock"/></svg><span>Interventions in progress<small>${s.in_progress_count} in progress · ${s.assigned_not_started} assigned</small></span></button>
    <button class="menu-item" role="menuitem" data-action="go" data-go="insights"><svg class="ic" aria-hidden="true"><use href="#i-shield"/></svg><span>Prediction mode: ${modeLabel()}<small>${mode === 'sem2' ? 'Semester-1 and Semester-2 features enabled' : mode === 'sem1' ? 'Semester-1 features enabled' : 'Enrollment-safe allowlist enforced'}</small></span></button>`;
}

function currentId() {
  if (records.some(r => r.id === selectedId)) return selectedId;
  return records[0] ? records[0].id : (unassignedHighRisk[0] ? unassignedHighRisk[0].id : null);
}

function syncPreview() {
  const sel = $('previewStudent');
  sel.innerHTML = records.length
    ? records.map(r => `<option value="${r.id}">${esc(r.student_identifier)} (${r.risk_tier} · ${r.risk}%)</option>`).join('')
    : '<option value="">No records loaded</option>';
  const cur = currentId();
  if (cur) sel.value = String(cur);
  const rec = records.find(r => r.id === cur);
  const outreachRec = rec || unassignedHighRisk.find(r => r.id === cur);
  if ($('outreachRecipient')) $('outreachRecipient').value = outreachRec?.student_email || 'studentscholarshippredictor@gmail.com';
  $('advSubject').textContent = outreachRec ? `Review requested: Student ${outreachRec.student_identifier}` : 'No student selected';
  $('outreachLogStatus').textContent = outreachRec
    ? (outreachRec.advisor_alert_sent || outreachRec.student_outreach_sent
      ? 'Email delivery recorded'
      : 'SMTP ready')
    : 'No student';
}

function toast(msg, type = 'success') {
  const t = document.createElement('div');
  t.className = 'toast ' + (type === 'success' ? '' : type);
  t.textContent = msg;
  if (type === 'error') t.setAttribute('role', 'alert');
  $('toasts').appendChild(t);
  while ($('toasts').children.length > 4) $('toasts').firstChild.remove();
  setTimeout(() => t.remove(), type === 'error' ? 7000 : 4500);
}

function focusables(root) {
  return [...root.querySelectorAll('button,[href],input,select,textarea,[tabindex]:not([tabindex="-1"])')].filter(e => !e.disabled && !e.closest('[hidden],.hidden'));
}
function openDialog(title, sub, bodyHTML, actionsHTML) {
  $('dlgTitle').textContent = title;
  $('dlgSub').textContent = sub || '';
  $('dlgBody').innerHTML = bodyHTML;
  $('dlgActions').innerHTML = actionsHTML || '<button class="secondary" data-action="close-dialog">Close</button>';
  if ($('dialogModal').style.display !== 'flex') dlgReturn = document.activeElement;
  $('dialogModal').style.display = 'flex';
  const f = focusables($('dlgBody')).concat(focusables($('dlgActions')));
  (f.find(e => e.matches('select,input')) || f.find(e => !e.matches('.secondary')) || f[0] || $('dialogModal')).focus();
}
function closeDialog() {
  $('dialogModal').style.display = 'none';
  if (dlgReturn && document.contains(dlgReturn)) dlgReturn.focus();
  dlgReturn = null;
}
function closeModal() {
  $('detailModal').style.display = 'none';
  if (detailReturn && document.contains(detailReturn)) detailReturn.focus();
  detailReturn = null;
}

function showDetail(id) {
  const numId = Number(id);
  selectedId = numId;
  syncPreview();
  if (!fillDetail(numId)) return;
  if ($('detailModal').style.display !== 'flex') detailReturn = document.activeElement;
  $('detailModal').style.display = 'flex';
  const b = $('modalActions').querySelector('button');
  if (b) b.focus();
}

function fillDetail(id) {
  const r = records.find(x => x.id === id) || unassignedHighRisk.find(x => x.id === id);
  if (!r) { toast('Record not found in current view.', 'error'); return false; }
  const st = r.intervention_status || 'Unassigned';
  const routeShown = r.assigned_route || r.suggested_route;
  const card = (k, v) => `<div class="modal-card"><small>${k}</small><strong>${v}</strong></div>`;

  $('modalName').textContent = r.student_identifier;
  $('detailStudentEmail').value = r.student_email || '';
  $('modalSub').textContent = `MySQL Record #${r.id} · Mode: ${modeLabel()} · Outcome: ${r.predicted_outcome}`;
  $('modalGrid').innerHTML =
    card('Dropout risk score', (r.risk || Math.round(r.dropout_probability * 100)) + '%') +
    card('Risk tier', esc(r.risk_tier)) +
    card('Support urgency (tie-break)', urgencyLabel(r.urgency_level)) +
    card('Priority score', r.priority_score.toFixed(2)) +
    card('Suggested route', esc(routeShown)) +
    card('Intervention status', statusPill(st));

  $('modalSignal').textContent = `${r.top_driver}. ${r.driver_details}`;
  $('modalContribs').innerHTML = (r.driver_contributions || []).map(c =>
    `<span class="contrib-pill ${c.direction === 'risk' ? 'risk' : 'protective'}">${esc(c.label)}</span>`
  ).join('');

  $('modalVerified').innerHTML = r.verified_circumstances
    ? `<strong>${esc(r.verified_circumstances)}</strong><br>Assigned route: ${esc(routeShown)}${r.advisor_note ? `<br>Advisor note: ${esc(r.advisor_note)}` : ''}<br><span class="muted">Assigned ${esc(fmtDate(r.assigned_at))}</span>`
    : "Nothing verified yet. An advisor must verify the student's circumstances before support is assigned.";

  const btn = (a, label, cls = '') => `<button class="${cls}" data-action="${a}" data-id="${r.id}">${label}</button>`;
  let acts = '';
  if (st === 'Unassigned') acts = btn('open-assign', 'Assign support');
  else {
    const nextLbl = { 'Assigned': 'Start intervention', 'In Progress': 'Mark completed', 'Completed': 'Reopen (in progress)' }[st];
    acts = btn('advance-status', nextLbl, st === 'Completed' ? 'secondary' : '') + btn('open-assign', 'Edit assignment', 'secondary');
  }
  $('modalActions').innerHTML = acts + `<button class="outline" data-action="preview-advisor-id" data-id="${r.id}">Outreach</button><button class="secondary" data-action="close-modal">Close</button>`;
  return true;
}

function openAssign(id) {
  const numId = Number(id || currentId());
  const r = records.find(x => x.id === numId) || unassignedHighRisk.find(x => x.id === numId);
  if (!r) return;
  const activeRoute = r.assigned_route || r.suggested_route;
  const isEdit = r.intervention_status && r.intervention_status !== 'Unassigned';

  openDialog(
    (isEdit ? 'Edit assignment · ' : 'Assign support · ') + r.student_identifier,
    `Model suggestion: ${r.suggested_route} · Human verification required`,
    `<div class="block signal"><h3>Model signal (not verified)</h3><p>${esc(r.top_driver)}. Confirm actual circumstances with the student before assigning support.</p></div>
     <label class="field">Support route<select id="asRoute">${ROUTES.map(x => `<option${x === activeRoute ? ' selected' : ''}>${x}</option>`).join('')}</select></label>
     <label class="field">What did you verify with the student? (required)<input type="text" id="asVerified" maxlength="200" value="${esc(r.verified_circumstances || '')}" placeholder="e.g. Spoke with student; fee instalment plan arranged"><small>Describe verified circumstances, not model predictions.</small></label>
     <label class="field">Advisor note (optional)<input type="text" id="asNote" maxlength="140" value="${esc(r.advisor_note || '')}" placeholder="e.g. Prefers email follow-up"></label>
     <label class="check"><input type="checkbox" id="asConfirm" ${isEdit ? 'checked' : ''}><span>I have verified the student's circumstances and preferred contact method.</span></label>
     <div class="formerror" id="asError" role="alert" hidden></div>`,
    `<button data-action="submit-assign" data-id="${r.id}">${isEdit ? 'Update assignment' : 'Confirm assignment'}</button><button class="secondary" data-action="close-dialog">Cancel</button>`
  );
}

async function submitAssign(id) {
  const numId = Number(id);
  const r = records.find(x => x.id === numId) || unassignedHighRisk.find(x => x.id === numId);
  const route = $('asRoute').value;
  const verified = $('asVerified').value.trim();
  const note = $('asNote').value.trim();
  const ok = $('asConfirm').checked;
  const errs = [];
  if (!ROUTES.includes(route)) errs.push('Choose a valid support route.');
  if (verified.length < 3) errs.push('Describe what you verified with the student (at least 3 characters).');
  if (!ok) errs.push("Confirm that you verified the student's circumstances.");
  if (errs.length) {
    const e = $('asError');
    e.innerHTML = '<strong>Please fix:</strong><ul>' + errs.map(x => `<li>${esc(x)}</li>`).join('') + '</ul>';
    e.hidden = false; return;
  }

  const nextStatus = (!r || r.intervention_status === 'Unassigned') ? 'Assigned' : r.intervention_status;
  try {
    await API.request(`/predictions/${numId}/assign`, {
      method: 'PATCH',
      body: { route, verified_circumstances: verified, advisor_note: note, intervention_status: nextStatus }
    });
    closeDialog();
    await loadAllFromBackend();
    if ($('detailModal').style.display === 'flex') fillDetail(numId);
    toast(`Saved ${route} assignment to MySQL for ${r ? r.student_identifier : '#' + numId}.`);
  } catch (err) {
    toast('Assignment failed: ' + err.message, 'error');
  }
}

async function advanceStatus(id) {
  const numId = Number(id);
  const r = records.find(x => x.id === numId) || unassignedHighRisk.find(x => x.id === numId);
  if (!r) return;
  const next = NEXT_STATUS[r.intervention_status];
  if (!next) return;
  try {
    await API.request(`/predictions/${numId}/assign`, {
      method: 'PATCH',
      body: { intervention_status: next }
    });
    await loadAllFromBackend();
    fillDetail(numId);
    toast(`${r.student_identifier} updated to ${next} in MySQL.`);
  } catch (err) {
    toast('Status update failed: ' + err.message, 'error');
  }
}

function openAssessDialog() {
  const sem1 = mode === 'sem1' || mode === 'sem2';
  const sem2 = mode === 'sem2';
  openDialog(
    '+ Assess Student',
    `Horizon: ${modeLabel()} · Raw names/roll numbers are automatically masked to STU-XXXX`,
    `<div class="field-grid">
      <label class="field">Student ID or Name (PII Masked)<input type="text" id="inpSid" value="STU-1042" required></label>
      <label class="field">Student email (optional)<input type="email" id="inpEmail" maxlength="255" placeholder="student@example.edu"></label>
      <label class="field">Tuition fees up to date<select id="inpTuition"><option value="1">Paid / Up-to-date (1)</option><option value="0" selected>Overdue / Defaulted (0)</option></select></label>
      <label class="field">Debtor status<select id="inpDebtor"><option value="0">No active debt (0)</option><option value="1" selected>Active debtor (1)</option></select></label>
      <label class="field">Scholarship holder<select id="inpSchol"><option value="0" selected>No (0)</option><option value="1">Yes (1)</option></select></label>
      <label class="field">Admission grade (0–200)<input type="number" step="0.1" id="inpAdm" value="118.5" min="0" max="200"></label>
      <label class="field">Age at enrollment (model input; review subgroup performance)<input type="number" id="inpAge" value="23" min="16" max="80"></label>
      <label class="field">Gender (subgroup monitoring only)<select id="inpGender"><option value="1" selected>Male (1)</option><option value="0">Female (0)</option></select></label>
      <label class="field">Daytime/evening attendance<select id="inpDay"><option value="1" selected>Daytime (1)</option><option value="0">Evening (0)</option></select></label>
    </div>
    <div class="block signal${sem1 ? '' : ' hidden'}" id="sem1Fields"><h3>Semester-1 Academic Features (Enabled)</h3>
      <div class="field-grid">
        <label class="field">1st sem enrolled<input type="number" id="inpS1Enr" value="6" min="1" max="20"></label>
        <label class="field">1st sem approved<input type="number" id="inpS1App" value="2" min="0" max="20"></label>
        <label class="field">1st sem grade (0–20)<input type="number" step="0.1" id="inpS1Grd" value="10.2" min="0" max="20"></label>
      </div></div>
    <div class="block signal${sem2 ? '' : ' hidden'}" id="sem2Fields"><h3>Semester-2 Academic Features (Enabled)</h3>
      <div class="field-grid">
        <label class="field">2nd sem enrolled<input type="number" id="inpS2Enr" value="6" min="1" max="20"></label>
        <label class="field">2nd sem approved<input type="number" id="inpS2App" value="0" min="0" max="20"></label>
        <label class="field">2nd sem grade (0-20)<input type="number" step="0.1" id="inpS2Grd" value="0.0" min="0" max="20"></label>
      </div></div>
    <div class="sub${sem1 ? ' hidden' : ''}" id="semFieldsNote">Semester-1 and Semester-2 academic fields are excluded in <b>At enrollment</b> mode to prevent data leakage.</div>`,
    `<button id="btnAssessSubmit" data-action="submit-assess">Run demo score &amp; Save to MySQL</button><button class="secondary" data-action="close-dialog">Cancel</button>`
  );
}

function syncAssessHorizonFields() {
  const sem1 = mode === 'sem1' || mode === 'sem2';
  const sem2 = mode === 'sem2';
  if ($('sem1Fields')) $('sem1Fields').classList.toggle('hidden', !sem1);
  if ($('sem2Fields')) $('sem2Fields').classList.toggle('hidden', !sem2);
  if ($('semFieldsNote')) $('semFieldsNote').classList.toggle('hidden', sem1);
}

async function submitAssess() {
  const btn = $('btnAssessSubmit');
  btn.disabled = true; btn.textContent = 'Scoring…';
  const payload = {
    student_identifier: $('inpSid').value.trim() || 'STU-1042',
    student_email: $('inpEmail').value.trim(),
    prediction_mode: mode,
    tuition_fees_up_to_date: parseInt($('inpTuition').value, 10),
    debtor: parseInt($('inpDebtor').value, 10),
    scholarship_holder: parseInt($('inpSchol').value, 10),
    admission_grade: parseFloat($('inpAdm').value) || 120.0,
    age_at_enrollment: parseInt($('inpAge').value, 10) || 20,
    gender: parseInt($('inpGender').value, 10),
    daytime_evening_attendance: parseInt($('inpDay').value, 10)
  };
  if (mode === 'sem1' || mode === 'sem2') {
    payload.curricular_units_1st_sem_enrolled = parseInt($('inpS1Enr').value, 10) || 6;
    payload.curricular_units_1st_sem_approved = parseInt($('inpS1App').value, 10) || 0;
    payload.curricular_units_1st_sem_grade = parseFloat($('inpS1Grd').value) || 0.0;
  }
  if (mode === 'sem2') {
    payload.curricular_units_2nd_sem_enrolled = parseInt($('inpS2Enr').value, 10) || 1;
    payload.curricular_units_2nd_sem_approved = parseInt($('inpS2App').value, 10) || 0;
    payload.curricular_units_2nd_sem_grade = parseFloat($('inpS2Grd').value) || 0.0;
  }
  try {
    const saved = await API.request('/predict', { method: 'POST', body: payload });
    selectedId = saved.id;
    closeDialog();
    await loadAllFromBackend();
    toast(`Assessed ${saved.student_identifier} (${saved.risk_tier} risk · ${saved.risk}%) and saved to MySQL.`);
  } catch (err) {
    toast('Prediction error: ' + err.message, 'error');
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = 'Run demo score & Save to MySQL'; }
  }
}

function openUploadDialog() {
  openDialog(
    'Upload Batch CSV / Excel',
    `Horizon: ${modeLabel()} · Single-transaction bulk insert into MySQL`,
    `<label class="field">Select cohort CSV or Excel file (.csv, .xlsx, .xls) *<input type="file" id="csvFile" accept=".csv,.xlsx,.xls,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"><small>Supports UCI columns or snake_case headers, including Semester-2 columns for After semester 2. Target/Status is always blocked; horizon rules filter unavailable features.</small></label>
     <div style="margin-top:10px"><button type="button" class="secondary" data-action="download-template"><svg class="ic" aria-hidden="true"><use href="#i-download"/></svg> Download Sample CSV Template</button></div>`,
    `<button id="btnBatchSubmit" data-action="submit-upload">Upload &amp; Bulk Score</button><button class="secondary" data-action="close-dialog">Cancel</button>`
  );
}

async function submitUpload() {
  const fileEl = $('csvFile');
  if (!fileEl.files.length) { toast('Choose a CSV or Excel file first.', 'error'); return; }
  const btn = $('btnBatchSubmit');
  btn.disabled = true; btn.textContent = 'Bulk Scoring…';

  const form = new FormData();
  form.append('file', fileEl.files[0]);
  form.append('prediction_mode', mode);

  try {
    const res = await API.request('/predict/batch', { method: 'POST', body: form, isForm: true });
    selectedBatch = 'latest';
    closeDialog();
    await loadAllFromBackend();
    toast(`Batch ${res.batch_id}: ${res.total_processed} students saved (${res.high_risk_count} High, ${res.medium_risk_count} Medium). Previous batches remain in batch history.`);
  } catch (err) {
    toast('Batch upload failed: ' + err.message, 'error');
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = 'Upload & Bulk Score'; }
  }
}

function downloadSampleTemplate() {
  const csv = 'student_identifier,tuition_fees_up_to_date,debtor,scholarship_holder,gender,displaced,age_at_enrollment,admission_grade,curricular_units_1st_sem_enrolled,curricular_units_1st_sem_approved,curricular_units_1st_sem_grade,curricular_units_2nd_sem_enrolled,curricular_units_2nd_sem_approved,curricular_units_2nd_sem_grade\n' +
    'STU-1042,0,1,0,1,1,24,118.5,6,1,9.5,6,0,0.0\n' +
    'STU-1088,1,0,0,0,0,21,122.0,6,2,10.2,6,3,11.4\n' +
    'STU-1120,0,0,0,0,1,19,130.5,6,5,12.8,6,5,13.0\n' +
    'STU-1173,1,0,1,1,0,18,144.0,6,6,16.5,6,6,16.8\n' +
    'Alice Johnson,1,1,0,0,0,27,112.0,6,3,10.0,6,2,9.8\n';
  const blob = new Blob([csv], { type: 'text/csv' });
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'student_compass_sample.csv';
  document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(a.href);
}

function openTriage() {
  const waiting = records.filter(r => r.risk_tier === 'High' && r.intervention_status === 'Unassigned');
  const active = records.filter(r => r.intervention_status === 'In Progress');
  const row = (r, lbl) => `<div class="metric-row"><div><strong>${esc(r.student_identifier)}</strong> <span class="pill ${r.risk_tier.toLowerCase()}">${r.risk}%</span><div class="sub">${esc(r.top_driver)} · ${esc(r.assigned_route || r.suggested_route)} · ${urgencyLabel(r.urgency_level)}</div></div><button class="ghost" data-action="triage-review" data-id="${r.id}">${lbl} →</button></div>`;
  openDialog(
    'Open triage tasks',
    `${waiting.length} awaiting assignment · ${active.length} in progress · ${modeLabel()}`,
    `<h3 style="margin:6px 0 0">Awaiting assignment (high tier)</h3>${waiting.length ? waiting.map(r => row(r, 'Review')).join('') : '<div class="successbox">No unassigned high-tier reviews.</div>'}
     <h3 style="margin:18px 0 0">In progress</h3>${active.length ? active.map(r => row(r, 'Open')).join('') : '<div class="sub">No interventions in progress.</div>'}`
  );
}

async function openOutreachPreview(channel, explicitId = null) {
  const id = explicitId ? Number(explicitId) : currentId();
  if (!id) { toast('Assess or upload at least one student first.', 'error'); return; }
  try {
    const data = await API.request(`/predictions/${id}/outreach-preview`);
    const isAdv = channel === 'advisor';
    const msg = isAdv ? data.advisor_email : data.student_message;
    openDialog(
      isAdv ? 'Advisor notification preview' : 'Student message preview',
      `${data.student_identifier} · ${msg.tone}`,
      `<div class="mail ${isAdv ? 'clinical' : 'supportive'}"><div class="mail-meta"><b>To:</b> ${isAdv ? 'Assigned Academic Advisor' : 'Student (Masked)'}<br><b>Subject:</b> ${esc(msg.subject)}</div><div class="mail-body">${esc(msg.body)}</div></div>`,
      `<button id="btnCopyOutreach" data-action="copy-outreach">Copy message text</button><button class="secondary" data-action="close-dialog">Close</button>`
    );
    $('btnCopyOutreach').dataset.copyText = `Subject: ${msg.subject}\n\n${msg.body}`;
  } catch (err) {
    toast('Could not generate outreach preview: ' + err.message, 'error');
  }
}

async function loadOutreachHistory() {
  try {
    const history = await API.request('/predictions/outreach-logs?limit=25');
    $('outreachHistory').innerHTML = history.length ? history.map(row => `
      <div class="history-row"><strong>${esc(row.student_id)}</strong> · ${esc(row.channel)} · ${esc(row.status)}
        <div class="sub">${esc(row.recipient_email)} · ${esc(fmtDate(row.created_at))} · ${esc(row.subject)}</div>
        ${row.preview_url ? `<a href="${esc(row.preview_url)}" target="_blank" rel="noopener noreferrer">Open Ethereal preview</a>` : ''}
      </div>`).join('') : '<div class="sub">No outreach emails have been sent yet.</div>';
  } catch (err) {
    $('outreachHistory').textContent = 'Could not load email history: ' + err.message;
  }
}

async function saveStudentEmail(id) {
  const numId = Number(id || selectedId);
  const email = $('detailStudentEmail').value.trim();
  try {
    await API.request(`/predictions/${numId}/email`, { method: 'PATCH', body: { student_email: email } });
    const update = list => list.map(r => r.id === numId ? { ...r, student_email: email || null } : r);
    records = update(records);
    unassignedHighRisk = update(unassignedHighRisk);
    syncPreview();
    toast('Student email saved.');
  } catch (err) {
    toast('Could not save student email: ' + err.message, 'error');
  }
}

async function sendOutreach() {
  const id = Number($('previewStudent').value || currentId());
  if (!id) { toast('Assess or upload a student first.', 'error'); return; }
  const channel = $('outreachChannel').value;
  const recipient = $('outreachRecipient').value.trim();
  const btn = $('sendOutreachBtn');
  btn.disabled = true; btn.textContent = 'Sending…';
  try {
    const result = await API.request(`/predictions/${id}/outreach`, {
      method: 'POST', body: { channel, recipient_email: recipient }
    });
    const banner = $('outreachConfirmation');
    banner.hidden = false;
    banner.textContent = result.status === 'Captured'
      ? 'Email captured by Ethereal. It was not delivered to a real inbox. '
      : 'Email accepted by the SMTP server. ';
    if (result.preview_url) {
      const link = document.createElement('a'); link.href = result.preview_url;
      link.target = '_blank'; link.rel = 'noopener noreferrer'; link.textContent = 'Open delivered email preview';
      banner.append(' ', link);
    }
    await loadAllFromBackend();
    toast(result.message || `Email status: ${result.status}`);
  } catch (err) {
    toast('Email send failed: ' + err.message, 'error');
  } finally {
    btn.disabled = false; btn.textContent = 'Send Outreach Email';
  }
}

async function openScholarshipPreview() {
  const appId = parseInt($('scholarshipApplicationId').value, 10);
  if (!appId || appId < 1) { toast('Select a valid Scholarship Application.', 'error'); return; }
  try {
    const data = await API.request(`/scholarship-applications/${appId}/email-preview`);
    $('scholarshipRecipient').value = data.recipient || '';
    openDialog(
      `Scholarship Verification Email · Application #${data.application_id}`,
      `Recipient: ${data.recipient}`,
      `<div class="mail clinical"><div class="mail-meta"><b>To:</b> ${esc(data.recipient)}<br><b>Subject:</b> ${esc(data.subject)}</div><div class="mail-body">${esc(data.body)}</div></div>`,
      `<button id="btnSendScholarship" data-action="send-scholarship-email" data-id="${data.application_id}">Send Verification Email</button><button class="secondary" data-action="close-dialog">Cancel</button>`
    );
  } catch (err) {
    toast('Preview failed: ' + err.message, 'error');
  }
}

async function sendScholarshipEmail(appId) {
  const btn = $('btnSendScholarship');
  if (btn) { btn.disabled = true; btn.textContent = 'Sending…'; }
  try {
    const res = await API.request(`/scholarship-applications/${appId}/send-email`, {
      method: 'POST', body: {}
    });
    closeDialog();
    showScholarshipSendStatus(res);
    await loadScholarshipApplications();
  } catch (err) {
    toast('Send failed: ' + err.message, 'error');
    if (btn) { btn.disabled = false; btn.textContent = 'Send Verification Email'; }
  }
}

function showScholarshipSendStatus(result) {
  const banner = $('scholarshipSendStatus');
  banner.hidden = false;
  banner.textContent = result.status === 'Captured'
    ? `Email captured by Ethereal for ${result.recipient}. It was not delivered to a real inbox. `
    : `Email accepted by SMTP for ${result.recipient}. `;
  if (result.preview_url) {
    const link = document.createElement('a'); link.href = result.preview_url;
    link.target = '_blank'; link.rel = 'noopener noreferrer'; link.textContent = 'View the email';
    banner.append(link);
  }
  toast(result.message || `Scholarship email status: ${result.status}`);
}

async function sendScholarshipDirect() {
  const appId = parseInt($('scholarshipApplicationId').value, 10);
  if (!appId || appId < 1) { toast('Select a valid Scholarship Application.', 'error'); return; }
  await sendScholarshipEmail(appId);
}

function exportCsv() {
  if (!records.length) { toast('No records to export.', 'error'); return; }
  const cols = ['id', 'batch_id', 'student_identifier', 'prediction_mode', 'predicted_outcome', 'dropout_probability', 'risk_tier', 'top_driver', 'suggested_route', 'assigned_route', 'intervention_status', 'urgency_level', 'priority_score'];
  const lines = [cols.join(',')].concat(records.map(r => cols.map(c => `"${String(r[c] ?? '').replace(/"/g, '""')}"`).join(',')));
  const blob = new Blob([lines.join('\n')], { type: 'text/csv' });
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `student_compass_${mode}_${selectedBatch}_export.csv`;
  document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(a.href);
  toast('Exported ' + records.length + ' records to CSV.');
}

function setTheme(theme) {
  const t = theme === 'light' ? 'light' : 'dark';
  document.documentElement.classList.add('theme-anim');
  document.documentElement.setAttribute('data-theme', t);
  try { localStorage.setItem('sc-theme', t); } catch (e) { }
  $('themeToggle').setAttribute('aria-label', t === 'dark' ? 'Switch to light theme' : 'Switch to dark theme');
  document.querySelectorAll('[data-theme-opt]').forEach(b => b.setAttribute('aria-checked', String(b.dataset.themeOpt === t)));
  setTimeout(() => document.documentElement.classList.remove('theme-anim'), 250);
}

function setActiveNav(targetId) {
  document.querySelectorAll('#nav a').forEach(a => {
    const match = a.dataset.target === targetId;
    a.classList.toggle('active', match);
    a.setAttribute('aria-current', match ? 'true' : 'false');
    if (match) $('crumb').textContent = a.textContent.trim();
  });
}

function closeMenus() {
  document.querySelectorAll('.menu.open').forEach(m => m.classList.remove('open'));
  document.querySelectorAll('[data-menu]').forEach(b => b.setAttribute('aria-expanded', 'false'));
}

document.addEventListener('click', async e => {
  const menuBtn = e.target.closest('[data-menu]');
  if (menuBtn) {
    const target = $(menuBtn.dataset.menu);
    const open = target.classList.contains('open');
    closeMenus();
    if (!open) { target.classList.add('open'); menuBtn.setAttribute('aria-expanded', 'true'); }
    return;
  }
  if (!e.target.closest('.dropdown')) closeMenus();

  const themeOpt = e.target.closest('[data-theme-opt]');
  if (themeOpt) { setTheme(themeOpt.dataset.themeOpt); closeMenus(); return; }

  const navLink = e.target.closest('#nav a');
  if (navLink) {
    setActiveNav(navLink.dataset.target);
    document.body.classList.remove('nav-open');
    navLock = Date.now() + 800;
    return;
  }

  const actEl = e.target.closest('[data-action]');
  if (!actEl) return;
  const act = actEl.dataset.action;
  const id = actEl.dataset.id;

  if (act === 'refresh-all') await loadAllFromBackend();
  else if (act === 'open-assess') openAssessDialog();
  else if (act === 'submit-assess') await submitAssess();
  else if (act === 'open-upload') openUploadDialog();
  else if (act === 'submit-upload') await submitUpload();
  else if (act === 'download-template') downloadSampleTemplate();
  else if (act === 'export-csv') exportCsv();
  else if (act === 'clear-filters') { $('search').value = ''; $('globalSearch').value = ''; $('riskFilter').value = 'all'; $('routeFilter').value = 'all'; $('statusFilter').value = 'all'; await loadQueueOnly(); }
  else if (act === 'view-student') showDetail(id);
  else if (act === 'open-notif-student') { closeMenus(); $('students').scrollIntoView({ behavior: 'smooth' }); showDetail(id); }
  else if (act === 'open-assign') openAssign(id);
  else if (act === 'submit-assign') await submitAssign(id);
  else if (act === 'advance-status') await advanceStatus(id);
  else if (act === 'open-triage') openTriage();
  else if (act === 'triage-review') { closeDialog(); showDetail(id); }
  else if (act === 'preview-advisor') await openOutreachPreview('advisor');
  else if (act === 'preview-advisor-id') await openOutreachPreview('advisor', id);
  else if (act === 'preview-student') await openOutreachPreview('student');
  else if (act === 'copy-outreach') { try { await navigator.clipboard.writeText(actEl.dataset.copyText || ''); toast('Message copied to clipboard.'); } catch (_) { toast('Copy failed.', 'error'); } }
  else if (act === 'preview-scholarship-email') await openScholarshipPreview();
  else if (act === 'send-scholarship-email') await sendScholarshipEmail(id);
  else if (act === 'send-scholarship-direct') await sendScholarshipDirect();
  else if (act === 'save-student-email') await saveStudentEmail(id);
  else if (act === 'send-outreach') await sendOutreach();
  else if (act === 'close-modal') closeModal();
  else if (act === 'close-dialog') closeDialog();
  else if (act === 'go') { closeMenus(); const sec = $(actEl.dataset.go); if (sec) sec.scrollIntoView({ behavior: 'smooth' }); }
});

$('themeToggle').addEventListener('click', () => {
  const cur = document.documentElement.getAttribute('data-theme');
  setTheme(cur === 'light' ? 'dark' : 'light');
});

$('menuBtn').addEventListener('click', () => {
  if (window.innerWidth <= 767) {
    const open = document.body.classList.toggle('nav-open');
    $('menuBtn').setAttribute('aria-expanded', String(open));
  } else {
    const pinned = document.documentElement.classList.toggle('pinned');
    try { localStorage.setItem('sc-nav', pinned ? 'pinned' : 'rail'); } catch (e) { }
  }
});

$('scrim').addEventListener('click', () => {
  document.body.classList.remove('nav-open');
  $('menuBtn').setAttribute('aria-expanded', 'false');
});

$('modeSelect').addEventListener('change', async e => {
  mode = e.target.value;
  selectedBatch = 'latest';
  syncAssessHorizonFields();
  await loadAllFromBackend();
});

if ($('batchSelect')) {
  $('batchSelect').addEventListener('change', async e => {
    selectedBatch = e.target.value;
    await loadAllFromBackend();
  });
}

let searchTimer = null;
function onSearchInput(val) {
  $('search').value = val;
  $('globalSearch').value = val;
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadQueueOnly, 220);
}
$('search').addEventListener('input', e => onSearchInput(e.target.value));
$('globalSearch').addEventListener('input', e => onSearchInput(e.target.value));
['riskFilter', 'routeFilter', 'statusFilter'].forEach(fid => $(fid).addEventListener('change', loadQueueOnly));
$('previewStudent').addEventListener('change', e => { selectedId = Number(e.target.value); syncPreview(); });
$('outreachChannel').addEventListener('change', () => {
  const rec = records.find(r => r.id === Number($('previewStudent').value)) || unassignedHighRisk.find(r => r.id === Number($('previewStudent').value));
  $('outreachRecipient').value = $('outreachChannel').value === 'student'
    ? (rec?.student_email || '')
    : (rec?.student_email || 'studentscholarshippredictor@gmail.com');
});

document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    if ($('dialogModal').style.display === 'flex') closeDialog();
    else if ($('detailModal').style.display === 'flex') closeModal();
    closeMenus();
  }
});

window.addEventListener('scroll', () => {
  if (Date.now() < navLock) return;
  const ids = ['overview', 'students', 'insights', 'interventions', 'alerts', 'privacy'];
  let active = 'overview';
  for (const id of ids) {
    const el = $(id);
    if (el && el.getBoundingClientRect().top <= 140) active = id;
  }
  setActiveNav(active);
}, { passive: true });

(async function init() {
  setTheme(document.documentElement.getAttribute('data-theme') || 'dark');
  await loadAllFromBackend();
})();