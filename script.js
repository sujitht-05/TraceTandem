/**
 * script.js - TraceTandem frontend logic
 * Features: file upload, SSE streaming, charts, timeline, fix approval,
 *           decision memory, emergency stop, heatmap, report download
 */

// ===== State =====
const State = {
  sessionId: null,
  findings: [],
  fixes: [],
  testResults: [],
  decisionMemory: [],
  isAnalyzing: false,
  uploadedFiles: null,
  charts: {},
};

// ===== Navigation =====
function showSection(name) {
  document.querySelectorAll('.section').forEach(el => el.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach(el => el.classList.remove('active'));
  document.getElementById(`section-${name}`)?.classList.add('active');
  document.getElementById(`nav-${name}`)?.classList.add('active');
  if (name === 'reports') loadHistory();
  if (name === 'timeline') renderTimeline();
}

// ===== Toast Notifications =====
function toast(msg, type = 'info') {
  const icons = { info: 'ℹ️', success: '✅', warning: '⚠️', error: '❌' };
  const colors = { info: 'var(--accent-blue)', success: 'var(--accent-green)', warning: 'var(--accent-yellow)', error: 'var(--accent-red)' };
  const container = document.getElementById('toast-container');
  const el = document.createElement('div');
  el.className = 'toast';
  el.style.borderLeftColor = colors[type];
  el.style.borderLeftWidth = '3px';
  el.innerHTML = `<span>${icons[type]}</span><span>${msg}</span>`;
  container.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transform = 'translateX(100%)'; el.style.transition = '0.3s'; setTimeout(() => el.remove(), 300); }, 3500);
}

// ===== File Upload =====
const uploadZone = document.getElementById('upload-zone');
if (uploadZone) {
  uploadZone.addEventListener('dragover', e => { e.preventDefault(); uploadZone.classList.add('drag-over'); });
  uploadZone.addEventListener('dragleave', () => uploadZone.classList.remove('drag-over'));
  uploadZone.addEventListener('drop', e => {
    e.preventDefault();
    uploadZone.classList.remove('drag-over');
    handleFileSelect(e.dataTransfer.files);
  });
}

function handleFileSelect(files) {
  if (!files || files.length === 0) return;
  State.uploadedFiles = files;
  const preview = document.getElementById('upload-preview');
  const list = document.getElementById('upload-file-list');
  preview.style.display = 'block';
  const names = Array.from(files).map(f => `<span class="badge badge-info">${f.name}</span>`).join(' ');
  list.innerHTML = `<div class="d-flex flex-wrap gap-1">${names}</div>`;
}

function clearUpload() {
  State.uploadedFiles = null;
  document.getElementById('upload-preview').style.display = 'none';
  document.getElementById('file-input').value = '';
}

async function startAnalysis() {
  if (!State.uploadedFiles) return;
  const btn = document.getElementById('start-analysis-btn');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Uploading...';

  const formData = new FormData();
  Array.from(State.uploadedFiles).forEach(f => formData.append('files', f));

  try {
    const res = await fetch('/api/upload', { method: 'POST', body: formData });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Upload failed');

    State.sessionId = data.session_id;
    toast(`Repository "${data.repo_name}" uploaded. Starting analysis...`, 'success');
    btn.innerHTML = '<span class="spinner"></span> Analysing...';

    await launchAnalysis();
  } catch (err) {
    toast(err.message, 'error');
    btn.disabled = false;
    btn.innerHTML = '<i class="bi bi-play-fill"></i> Start Analysis';
  }
}

async function loadSampleRepo() {
  const btn = document.getElementById('load-sample-btn');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Loading...';

  try {
    const res = await fetch('/api/sample-repo');
    const data = await res.json();
    State.sessionId = data.session_id;
    toast('Sample repository loaded! Starting analysis...', 'success');
    showSection('timeline');
    await launchAnalysis();
  } catch (err) {
    toast('Failed to load sample: ' + err.message, 'error');
    btn.disabled = false;
    btn.innerHTML = '<i class="bi bi-box-seam"></i> Try Sample Demo';
  }
}

// ===== Analysis Launch + SSE =====
let _sseSource = null;
let _timelineEvents = [];

async function launchAnalysis() {
  State.isAnalyzing = true;
  State.findings = [];
  State.fixes = [];
  _timelineEvents = [];

  // Start the backend agent workflow
  await fetch(`/api/analyze/${State.sessionId}`, { method: 'POST' });

  // Open SSE stream
  if (_sseSource) _sseSource.close();
  _sseSource = new EventSource(`/api/progress/${State.sessionId}`);

  _sseSource.onmessage = (e) => {
    const event = JSON.parse(e.data);
    if (event.stage === '__done__') {
      _sseSource.close();
      onAnalysisComplete();
      return;
    }
    _timelineEvents.push(event);
    renderTimeline();
    handleProgressEvent(event);
  };

  _sseSource.onerror = () => {
    _sseSource.close();
    if (State.isAnalyzing) onAnalysisComplete();
  };

  showSection('timeline');
}

function handleProgressEvent(event) {
  const { stage, status, message, data } = event;

  if (stage === 'repository_scan' && status === 'completed' && data) {
    updateRepoStats(data);
  }
  if (stage === 'risk_scoring' && data) {
    updateRiskDisplay(data.score, data.level);
  }
  if (stage === 'tests_executed' && data && data.results) {
    updateTestResults(data.results);
  }
}

async function onAnalysisComplete() {
  State.isAnalyzing = false;
  if (!State.sessionId) return;

  try {
    const res = await fetch(`/api/session/${State.sessionId}`);
    const data = await res.json();

    State.findings = data.findings || [];
    State.fixes = data.fixes || [];
    State.testResults = data.test_results || [];

    const session = data.session || {};
    updateOverviewStats(session, State.findings, State.fixes, State.testResults);
    renderFindings();
    renderFixes();
    renderTestResults(State.testResults);
    renderEvidenceCards();
    renderHeatmap();
    renderCharts();

    if (session.risk_score !== undefined) {
      updateRiskDisplay(session.risk_score, session.risk_level);
    }

    document.getElementById('download-report-btn').disabled = false;
    document.getElementById('run-tests-btn').disabled = false;

    const startBtn = document.getElementById('start-analysis-btn');
    if (startBtn) {
      startBtn.disabled = false;
      startBtn.innerHTML = '<i class="bi bi-play-fill"></i> Start Analysis';
    }
    document.getElementById('load-sample-btn').disabled = false;
    document.getElementById('load-sample-btn').innerHTML = '<i class="bi bi-box-seam"></i> Try Sample Demo';

    toast(`Analysis complete! Found ${State.findings.length} issues.`, 'success');
    updateCurrentReport(session, State.findings, State.fixes, State.testResults);
  } catch (err) {
    toast('Error loading results: ' + err.message, 'error');
  }
}

// ===== Timeline Render =====
const STAGE_LABELS = {
  repository_scan: 'Repository Scanned',
  code_analysis: 'Code Analysed',
  issues_identified: 'Issues Identified',
  root_cause: 'Root Cause Found',
  risk_scoring: 'Risk Score Calculated',
  fix_proposed: 'Fixes Proposed',
  tests_executed: 'Tests Executed',
  final_verification: 'Final Verification',
  emergency_stop: 'Emergency Stop',
  error: 'Error',
};

function renderTimeline() {
  const container = document.getElementById('workflow-timeline');
  if (!container) return;

  const allStages = Object.keys(STAGE_LABELS);
  // Merge static stages with received events
  const eventMap = {};
  _timelineEvents.forEach(e => {
    if (!eventMap[e.stage] || e.status === 'completed') eventMap[e.stage] = e;
  });

  const badge = document.getElementById('timeline-status-badge');
  const isRunning = State.isAnalyzing;
  if (badge) {
    badge.className = isRunning ? 'badge badge-info' : (State.sessionId ? 'badge badge-agent' : 'badge badge-info');
    badge.textContent = isRunning ? '⚡ Running...' : (State.sessionId ? '✅ Completed' : 'No session active');
  }

  container.innerHTML = allStages.map(stage => {
    const evt = eventMap[stage];
    const status = evt ? (evt.status === 'completed' ? 'completed' : evt.status === 'running' ? 'running' : 'info') : 'pending';
    const statusClass = evt ? (evt.status === 'completed' ? 'completed' : evt.status === 'running' ? 'running' : evt.status === 'failed' ? 'failed' : 'pending') : 'pending';
    const statusIcon = { completed: '✅', running: '⚡', failed: '❌', pending: '⏳', info: '📌', stopped: '🛑' }[statusClass] || '⏳';

    return `
    <div class="timeline-item ${statusClass}">
      <div class="d-flex justify-between align-center">
        <div class="timeline-stage">${statusIcon} ${STAGE_LABELS[stage] || stage}</div>
        ${evt ? `<span class="badge ${statusClass === 'completed' ? 'badge-low' : statusClass === 'running' ? 'badge-info' : 'badge-medium'}">${evt.status}</span>` : '<span class="badge" style="background:rgba(100,116,139,0.2);color:var(--text-muted)">pending</span>'}
      </div>
      ${evt ? `<div class="timeline-msg">${evt.message}</div>` : ''}
      ${evt ? `<div class="timeline-time">${new Date(evt.timestamp * 1000).toLocaleTimeString()}</div>` : ''}
    </div>`;
  }).join('');
}

// ===== Findings Render =====
let _currentFilter = 'all';

function filterFindings(agent) {
  _currentFilter = agent;
  ['all', 'bug', 'perf', 'quality'].forEach(id => {
    document.getElementById(`filter-${id}`)?.classList.remove('btn-primary');
    document.getElementById(`filter-${id}`)?.classList.add('btn-secondary');
  });
  const filterMap = { all: 'all', bug_detection: 'bug', performance: 'perf', code_quality: 'quality' };
  const btnId = `filter-${filterMap[agent] || 'all'}`;
  document.getElementById(btnId)?.classList.remove('btn-secondary');
  document.getElementById(btnId)?.classList.add('btn-primary');
  renderFindings();
}

function renderFindings() {
  const all = State.findings;
  const filtered = _currentFilter === 'all' ? all : all.filter(f => f.agent === _currentFilter);
  const nonSecurity = filtered.filter(f => f.agent !== 'security');
  const secFindings = all.filter(f => f.agent === 'security');

  renderFindingList('code-findings-list', nonSecurity);
  renderFindingList('security-findings-list', secFindings);
  renderRootCauses(all);
}

function renderFindingList(containerId, findings) {
  const container = document.getElementById(containerId);
  if (!container) return;

  if (findings.length === 0) {
    container.innerHTML = '<div class="empty-state"><div class="empty-state-icon">✨</div><div class="empty-state-text">No issues in this category.</div></div>';
    return;
  }

  container.innerHTML = findings.map(f => findingCardHTML(f)).join('');
}

function findingCardHTML(f) {
  const sev = (f.severity || 'low').toLowerCase();
  const conf = Math.round((f.confidence || 0.5) * 100);
  const hasFixId = f.fix_id !== undefined && f.fix_id !== null;
  return `
  <div class="finding-card ${sev}">
    <div class="finding-header">
      <div class="finding-title">${escHtml(f.title || '')}</div>
    </div>
    <div class="finding-meta">
      <span class="badge badge-${sev}">${(f.severity || 'LOW')}</span>
      <span class="badge badge-agent">${agentLabel(f.agent)}</span>
      ${f.file_path ? `<span class="badge badge-info text-mono">📄 ${escHtml(f.file_path)}${f.line_number ? ':' + f.line_number : ''}</span>` : ''}
    </div>
    <div class="finding-desc">${escHtml(f.description || '')}</div>
    ${f.evidence ? `<div class="code-evidence">${escHtml(f.evidence)}</div>` : ''}
    <div class="confidence-bar">
      <span style="font-size:0.75rem;color:var(--text-muted)">Confidence</span>
      <div class="confidence-track"><div class="confidence-fill" style="width:${conf}%"></div></div>
      <span class="confidence-pct">${conf}%</span>
    </div>
    ${f.recommendation ? `<div class="mt-2" style="font-size:0.8rem;color:var(--accent-cyan)">💡 ${escHtml(f.recommendation)}</div>` : ''}
  </div>`;
}

function agentLabel(agent) {
  const labels = { bug_detection: '🐛 Bug Agent', security: '🛡️ Security Agent', performance: '⚡ Perf Agent', code_quality: '✨ Quality Agent' };
  return labels[agent] || agent;
}

// ===== Root Cause Render =====
function renderRootCauses(findings) {
  const container = document.getElementById('rootcause-list');
  if (!container) return;

  const withRC = findings.filter(f => f.root_cause);
  const topSeverity = findings.filter(f => ['CRITICAL','HIGH'].includes(f.severity)).slice(0, 15);
  const toRender = withRC.length > 0 ? withRC.slice(0, 15) : topSeverity;

  if (toRender.length === 0) {
    container.innerHTML = '<div class="empty-state"><div class="empty-state-icon">🧠</div><div class="empty-state-text">Root cause data will appear after analysis.</div></div>';
    return;
  }

  container.innerHTML = toRender.map(f => {
    const rc = f.root_cause || {};
    return `
    <div class="card mb-3">
      <div class="d-flex justify-between align-center mb-2">
        <div class="finding-title">${escHtml(f.title)}</div>
        <span class="badge badge-${(f.severity||'low').toLowerCase()}">${f.severity}</span>
      </div>
      <div class="finding-meta">
        ${f.file_path ? `<span class="badge badge-info text-mono">📄 ${escHtml(f.file_path)}${f.line_number?':'+f.line_number:''}</span>` : ''}
      </div>
      <hr class="divider" style="margin:0.75rem 0">
      <div class="row g-3">
        <div class="col-md-6">
          <div style="font-size:0.75rem;color:var(--text-muted);margin-bottom:4px">ROOT CAUSE</div>
          <div style="font-size:0.875rem">${escHtml(rc.root_cause || f.description || '')}</div>
        </div>
        <div class="col-md-6">
          <div style="font-size:0.75rem;color:var(--text-muted);margin-bottom:4px">CONSEQUENCE</div>
          <div style="font-size:0.875rem;color:var(--accent-orange)">${escHtml(rc.consequence || f.impact || '')}</div>
        </div>
      </div>
      ${rc.fix_priority ? `<div class="mt-2"><span class="badge badge-${rc.fix_priority==='immediate'?'critical':rc.fix_priority==='soon'?'high':'low'}">Priority: ${rc.fix_priority}</span></div>` : ''}
    </div>`;
  }).join('');
}

// ===== Fixes Render =====
function renderFixes() {
  const container = document.getElementById('fixes-list');
  if (!container) return;

  if (State.fixes.length === 0) {
    container.innerHTML = '<div class="empty-state"><div class="empty-state-icon">🔧</div><div class="empty-state-text">No fix recommendations yet.</div></div>';
    return;
  }

  document.getElementById('decision-memory-card').style.display = State.decisionMemory.length > 0 ? 'block' : 'none';

  container.innerHTML = State.fixes.map(fix => {
    const decided = fix.decision && fix.decision !== 'pending';
    const conf = Math.round((fix.confidence || 0.5) * 100);
    return `
    <div class="fix-card" id="fix-${fix.id}">
      <div class="fix-card-header">
        <div>
          <div class="finding-title">${escHtml(fix.title || 'Fix Recommendation')}</div>
          <div class="finding-meta mt-1">
            <span class="badge badge-${(fix.severity||'low').toLowerCase()}">${fix.severity || ''}</span>
            ${fix.file_path ? `<span class="badge badge-info text-mono">${escHtml(fix.file_path)}${fix.line_number?':'+fix.line_number:''}</span>` : ''}
            ${decided ? `<span class="badge ${fix.decision==='approved'?'badge-low':'badge-critical'}">${fix.decision==='approved'?'✅ Approved':'❌ Rejected'}</span>` : ''}
          </div>
        </div>
        <div class="d-flex flex-column align-center gap-1">
          <div class="confidence-bar" style="width:140px">
            <div class="confidence-track" style="flex:1"><div class="confidence-fill" style="width:${conf}%"></div></div>
            <span class="confidence-pct">${conf}%</span>
          </div>
          <div style="font-size:0.7rem;color:var(--text-muted)">Fix Confidence</div>
        </div>
      </div>
      <div class="code-compare">
        <div class="code-panel original">
          <div class="code-panel-label">— Original</div>
          <pre>${escHtml(fix.original_code || '# Original code')}</pre>
        </div>
        <div class="code-panel suggested">
          <div class="code-panel-label">+ Suggested</div>
          <pre>${escHtml(fix.suggested_code || '# Suggested fix')}</pre>
        </div>
      </div>
      <div style="padding:0.75rem 1.25rem;font-size:0.85rem;color:var(--text-secondary);border-top:1px solid var(--border)">
        💬 ${escHtml(fix.explanation || '')}
      </div>
      ${fix.related_test ? `<div style="padding:0.5rem 1.25rem;font-size:0.8rem;font-family:var(--font-mono);color:var(--accent-cyan);border-top:1px solid var(--border)">🧪 ${escHtml(fix.related_test)}</div>` : ''}
      <div class="fix-actions">
        ${!decided ? `
          <button class="btn btn-success btn-sm" onclick="decideFix(${fix.id}, 'approved')">
            <i class="bi bi-check-lg"></i> Approve Fix
          </button>
          <button class="btn btn-danger btn-sm" onclick="decideFix(${fix.id}, 'rejected')">
            <i class="bi bi-x-lg"></i> Reject
          </button>
        ` : `<span style="font-size:0.8rem;color:var(--text-muted)">Decision recorded at ${fix.decided_at || 'unknown'}</span>`}
      </div>
    </div>`;
  }).join('');
}

async function decideFix(fixId, decision) {
  if (!State.sessionId) return;
  try {
    const res = await fetch('/api/approve-fix', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fix_id: fixId, decision, session_id: State.sessionId })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error);

    // Update in state
    const fix = State.fixes.find(f => f.id === fixId);
    if (fix) {
      fix.decision = decision;
      fix.decided_at = new Date().toISOString();
      State.decisionMemory.push({ fix_id: fixId, decision, title: fix.title, timestamp: new Date().toLocaleTimeString() });
    }

    renderFixes();
    renderDecisionMemory();
    toast(`Fix #${fixId} ${decision}!`, decision === 'approved' ? 'success' : 'warning');
  } catch (err) {
    toast('Failed to record decision: ' + err.message, 'error');
  }
}

function renderDecisionMemory() {
  const container = document.getElementById('decision-memory-list');
  if (!container) return;
  container.innerHTML = State.decisionMemory.map(d => `
    <span class="badge ${d.decision === 'approved' ? 'badge-low' : 'badge-critical'}" title="${d.timestamp}">
      ${d.decision === 'approved' ? '✅' : '❌'} ${escHtml(d.title || 'Fix #' + d.fix_id)}
    </span>`).join('');
  document.getElementById('decision-memory-card').style.display = State.decisionMemory.length > 0 ? 'block' : 'none';
}

// ===== Test Results =====
function updateTestResults(results) {
  State.testResults = results;
  renderTestResults(results);
}

function renderTestResults(results) {
  const passed = results.filter(r => r.status === 'passed').length;
  const failed = results.filter(r => r.status === 'failed').length;
  const regressions = results.filter(r => r.status === 'failed' && r.phase === 'after').length;

  setEl('test-total', results.length);
  setEl('test-passed', passed);
  setEl('test-failed', failed);
  setEl('test-regressions', regressions);

  const container = document.getElementById('test-results-list');
  if (!container) return;
  if (results.length === 0) {
    container.innerHTML = '<div class="empty-state"><div class="empty-state-icon">🧪</div><div class="empty-state-text">No test results.</div></div>';
    return;
  }

  container.innerHTML = results.map(r => `
  <div class="test-row">
    <div class="test-status-dot ${r.status}"></div>
    <div class="test-name">${escHtml(r.test_name || 'test')}</div>
    <span class="badge ${r.phase === 'after' ? 'badge-agent' : 'badge-info'}">${r.phase || 'before'}</span>
    <span class="badge ${r.status === 'passed' ? 'badge-low' : r.status === 'failed' ? 'badge-critical' : 'badge-medium'}">${r.status}</span>
    <div class="test-duration">${r.duration_ms ? r.duration_ms + 'ms' : ''}</div>
  </div>
  ${r.output && r.status !== 'passed' ? `<div class="code-evidence mb-2" style="font-size:0.75rem">${escHtml(r.output.substring(0, 500))}</div>` : ''}`).join('');

  updateTestChart(passed, failed, results.filter(r => r.status === 'error').length);
}

async function runTests() {
  if (!State.sessionId) return;
  const btn = document.getElementById('run-tests-btn');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Running...';

  try {
    const res = await fetch(`/api/run-tests/${State.sessionId}`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error);

    renderTestResults([...State.testResults, ...data.results]);
    if (data.regressions > 0) {
      toast(`⚠️ ${data.regressions} regression(s) detected!`, 'warning');
    } else {
      toast(`Tests complete: ${data.results.filter(r=>r.status==='passed').length} passed`, 'success');
    }
  } catch (err) {
    toast('Test run failed: ' + err.message, 'error');
  } finally {
    btn.disabled = false;
    btn.innerHTML = '<i class="bi bi-play-circle"></i> Run Tests';
  }
}

// ===== Evidence Cards =====
function renderEvidenceCards() {
  const container = document.getElementById('evidence-cards-list');
  if (!container) return;

  const withFix = State.fixes.slice(0, 10);
  if (withFix.length === 0) {
    container.innerHTML = '<div class="empty-state py-3"><div class="empty-state-text">No evidence cards yet.</div></div>';
    return;
  }

  container.innerHTML = withFix.map(fix => `
  <div class="evidence-card">
    <div class="evidence-card-header">🧰 ${escHtml(fix.title || 'Fix Evidence')}</div>
    <div class="evidence-row">
      <div class="evidence-label">Original Problem</div>
      <div class="evidence-value text-mono" style="font-size:0.8rem">${escHtml(fix.original_code || '—')}</div>
    </div>
    <div class="evidence-row">
      <div class="evidence-label">Suggested Fix</div>
      <div class="evidence-value text-success text-mono" style="font-size:0.8rem">${escHtml(fix.suggested_code || '—')}</div>
    </div>
    <div class="evidence-row">
      <div class="evidence-label">Reason</div>
      <div class="evidence-value">${escHtml(fix.explanation || '—')}</div>
    </div>
    <div class="evidence-row">
      <div class="evidence-label">Related Test</div>
      <div class="evidence-value text-info text-mono" style="font-size:0.8rem">${escHtml(fix.related_test || '—')}</div>
    </div>
    <div class="evidence-row">
      <div class="evidence-label">Verification</div>
      <div class="evidence-value">${escHtml(fix.verification || '—')}</div>
    </div>
    <div class="evidence-row">
      <div class="evidence-label">Decision</div>
      <div class="evidence-value">
        <span class="badge ${fix.decision === 'approved' ? 'badge-low' : fix.decision === 'rejected' ? 'badge-critical' : 'badge-medium'}">
          ${fix.decision || 'pending'}
        </span>
      </div>
    </div>
  </div>`).join('');
}

// ===== Heatmap =====
function renderHeatmap() {
  const container = document.getElementById('heatmap-container');
  if (!container) return;

  // Count issues per file
  const fileCounts = {};
  State.findings.forEach(f => {
    if (f.file_path) fileCounts[f.file_path] = (fileCounts[f.file_path] || 0) + 1;
  });

  const sorted = Object.entries(fileCounts).sort((a, b) => b[1] - a[1]).slice(0, 10);
  if (sorted.length === 0) {
    container.innerHTML = '<div class="empty-state py-3"><div class="empty-state-text">No heatmap data.</div></div>';
    return;
  }

  const max = sorted[0][1];
  container.innerHTML = sorted.map(([file, count]) => {
    const pct = Math.round((count / max) * 100);
    const heat = pct > 75 ? '#ef4444' : pct > 50 ? '#f97316' : pct > 25 ? '#f59e0b' : '#10b981';
    return `
    <div class="heatmap-file">
      <div class="heatmap-filename" title="${file}">${file.split('/').pop()}</div>
      <div class="heatmap-track">
        <div class="heatmap-fill" style="width:${pct}%;background:${heat}">${count} issue${count > 1 ? 's' : ''}</div>
      </div>
    </div>`;
  }).join('');
}

// ===== Repo Stats =====
function updateRepoStats(data) {
  document.getElementById('repo-stats').style.display = 'block';
  setEl('rs-files', data.files || 0);
  setEl('rs-lines', data.lines || 0);
  setEl('rs-langs', data.languages ? Object.keys(data.languages).length : 0);
}

// ===== Overview Stats =====
function updateOverviewStats(session, findings, fixes, tests) {
  const critical = findings.filter(f => ['CRITICAL','HIGH'].includes(f.severity)).length;
  const passed = tests.filter(t => t.status === 'passed').length;
  const pending = fixes.filter(f => !f.decision || f.decision === 'pending').length;
  const stats = session.stats || {};
  const langs = session.languages || {};

  setEl('stat-total-issues', findings.length);
  setEl('stat-critical', critical);
  setEl('stat-files', stats.total_files || (session.stats && typeof session.stats === 'object' ? session.stats.total_files : '—') || '—');
  setEl('stat-tests-passed', passed);
  setEl('stat-fixes-pending', pending);

  const riskEl = document.getElementById('stat-risk-score');
  if (riskEl && session.risk_score !== undefined) riskEl.textContent = session.risk_score;

  const riskLevel = session.risk_level || '';
  const levelEl = document.getElementById('stat-risk-level');
  if (levelEl && riskLevel) {
    levelEl.textContent = riskLevel;
    levelEl.className = `badge badge-${riskLevel.toLowerCase() === 'critical' ? 'critical' : riskLevel.toLowerCase() === 'high' ? 'high' : riskLevel.toLowerCase() === 'medium' ? 'medium' : 'low'}`;
  }

  // Language chart
  if (Object.keys(langs).length > 0) {
    renderLangChart(langs);
    setEl('rs-langs', Object.keys(langs).length);
  }

  // Largest files
  renderLargestFiles(stats.largest_files || []);
}

function renderLargestFiles(files) {
  const container = document.getElementById('largest-files-list');
  if (!container) return;
  if (files.length === 0) { container.innerHTML = '<div class="text-muted" style="font-size:0.85rem">No data</div>'; return; }
  container.innerHTML = files.map(f => `
  <div class="d-flex justify-between align-center py-1" style="border-bottom:1px solid var(--border)">
    <span class="text-mono" style="font-size:0.8rem;color:var(--text-secondary)">${f.path.split('/').pop()}</span>
    <div class="d-flex gap-2">
      <span class="badge badge-info">${f.language}</span>
      <span class="text-muted" style="font-size:0.75rem">${f.lines} lines</span>
    </div>
  </div>`).join('');
}

// ===== Risk Display =====
function updateRiskDisplay(score, level) {
  const levelEl = document.getElementById('risk-level-label');
  const scoreEl = document.getElementById('risk-score-label');
  if (levelEl) {
    levelEl.textContent = level;
    levelEl.className = `risk-level-text ${(level||'').toLowerCase()}`;
  }
  if (scoreEl) scoreEl.textContent = `Score: ${score} / 100`;

  updateRiskGauge(score, level);
}

// ===== Current Report Summary =====
function updateCurrentReport(session, findings, fixes, tests) {
  const container = document.getElementById('current-report-summary');
  if (!container) return;

  const passed = tests.filter(t => t.status === 'passed').length;
  const failed = tests.filter(t => t.status === 'failed').length;
  const sevCounts = { CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0 };
  findings.forEach(f => { sevCounts[f.severity] = (sevCounts[f.severity] || 0) + 1; });

  container.innerHTML = `
  <div class="row g-3">
    <div class="col-md-6">
      <table style="width:100%;font-size:0.875rem">
        <tr><td class="text-muted" style="padding:4px 0">Repository</td><td style="font-weight:600">${escHtml(session.repo_name || '—')}</td></tr>
        <tr><td class="text-muted" style="padding:4px 0">Session ID</td><td class="text-mono" style="font-size:0.75rem">${session.id || '—'}</td></tr>
        <tr><td class="text-muted" style="padding:4px 0">Risk Level</td>
            <td><span class="badge badge-${(session.risk_level||'low').toLowerCase()}">${session.risk_level || '—'}</span></td></tr>
        <tr><td class="text-muted" style="padding:4px 0">Risk Score</td><td style="font-weight:600">${session.risk_score || 0} / 100</td></tr>
        <tr><td class="text-muted" style="padding:4px 0">Analysis Mode</td>
            <td><span class="llm-badge" style="font-size:0.7rem">${document.getElementById('llm-status')?.textContent || '—'}</span></td></tr>
      </table>
    </div>
    <div class="col-md-6">
      <div class="d-flex flex-wrap gap-2 mb-3">
        <span class="badge badge-critical">CRITICAL: ${sevCounts.CRITICAL}</span>
        <span class="badge badge-high">HIGH: ${sevCounts.HIGH}</span>
        <span class="badge badge-medium">MEDIUM: ${sevCounts.MEDIUM}</span>
        <span class="badge badge-low">LOW: ${sevCounts.LOW}</span>
      </div>
      <div>Tests: <span class="text-success">${passed} passed</span> / <span class="text-danger">${failed} failed</span></div>
      <div class="mt-1">Fixes: ${fixes.filter(f=>f.decision==='approved').length} approved, ${fixes.filter(f=>f.decision==='rejected').length} rejected</div>
    </div>
  </div>`;
}

// ===== History =====
async function loadHistory() {
  try {
    const res = await fetch('/api/history');
    const sessions = await res.json();
    renderHistory(sessions);
  } catch { /* silently ignore */ }
}

function renderHistory(sessions) {
  const container = document.getElementById('history-list');
  if (!container) return;
  if (!sessions || sessions.length === 0) {
    container.innerHTML = '<div class="empty-state py-3"><div class="empty-state-text">No previous sessions.</div></div>';
    return;
  }

  container.innerHTML = sessions.map(s => `
  <div class="card mb-2 cursor-pointer" onclick="loadSession('${s.id}')" style="cursor:pointer">
    <div class="d-flex justify-between align-center">
      <div>
        <div style="font-weight:600">${escHtml(s.repo_name || 'Unknown')}</div>
        <div class="text-muted" style="font-size:0.78rem">${s.created_at || ''}</div>
      </div>
      <div class="d-flex gap-2 align-center">
        <span class="badge badge-${(s.risk_level||'low').toLowerCase()}">${s.risk_level || '?'}</span>
        <span class="badge badge-info">${s.status || 'unknown'}</span>
        ${s.stopped ? '<span class="badge badge-critical">STOPPED</span>' : ''}
      </div>
    </div>
  </div>`).join('');
}

async function loadSession(sessionId) {
  State.sessionId = sessionId;
  try {
    const res = await fetch(`/api/session/${sessionId}`);
    const data = await res.json();
    State.findings = data.findings || [];
    State.fixes = data.fixes || [];
    State.testResults = data.test_results || [];

    const session = data.session || {};
    // Deserialise stats if string
    if (typeof session.stats === 'string') { try { session.stats = JSON.parse(session.stats); } catch {} }
    if (typeof session.languages === 'string') { try { session.languages = JSON.parse(session.languages); } catch {} }

    updateOverviewStats(session, State.findings, State.fixes, State.testResults);
    renderFindings();
    renderFixes();
    renderTestResults(State.testResults);
    renderEvidenceCards();
    renderHeatmap();
    renderCharts();
    if (session.risk_score !== undefined) updateRiskDisplay(session.risk_score, session.risk_level);
    updateCurrentReport(session, State.findings, State.fixes, State.testResults);

    document.getElementById('download-report-btn').disabled = false;
    document.getElementById('run-tests-btn').disabled = false;
    toast('Session loaded!', 'success');
    showSection('overview');
  } catch (err) {
    toast('Failed to load session: ' + err.message, 'error');
  }
}

// ===== Report Download =====
async function downloadReport() {
  if (!State.sessionId) return;
  window.location.href = `/api/report/${State.sessionId}`;
  toast('Downloading report...', 'info');
}

// ===== Emergency Stop =====
function emergencyStop() {
  document.getElementById('stop-modal').classList.add('open');
}

function closeStopModal() {
  document.getElementById('stop-modal').classList.remove('open');
}

async function confirmStop() {
  const reason = document.getElementById('stop-reason-input').value || 'Emergency stop triggered by developer';
  closeStopModal();

  if (_sseSource) { _sseSource.close(); _sseSource = null; }
  State.isAnalyzing = false;

  if (State.sessionId) {
    try {
      await fetch(`/api/stop/${State.sessionId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reason })
      });
    } catch {}
  }

  _timelineEvents.push({ stage: 'emergency_stop', status: 'stopped', message: reason, timestamp: Date.now() / 1000 });
  renderTimeline();
  toast('🛑 Emergency stop executed. Analysis halted.', 'warning');

  const btn = document.getElementById('start-analysis-btn');
  if (btn) { btn.disabled = false; btn.innerHTML = '<i class="bi bi-play-fill"></i> Start Analysis'; }
  document.getElementById('load-sample-btn').disabled = false;
  document.getElementById('load-sample-btn').innerHTML = '<i class="bi bi-box-seam"></i> Try Sample Demo';
}

// ===== Charts =====
const CHART_COLORS = {
  bg: ['rgba(239,68,68,0.7)', 'rgba(249,115,22,0.7)', 'rgba(245,158,11,0.7)', 'rgba(16,185,129,0.7)', 'rgba(59,130,246,0.7)', 'rgba(139,92,246,0.7)', 'rgba(236,72,153,0.7)'],
  border: ['#ef4444','#f97316','#f59e0b','#10b981','#3b82f6','#8b5cf6','#ec4899']
};

function mkChart(id, type, data, opts = {}) {
  const canvas = document.getElementById(id);
  if (!canvas) return;
  if (State.charts[id]) State.charts[id].destroy();
  const ctx = canvas.getContext('2d');
  State.charts[id] = new Chart(ctx, {
    type, data,
    options: {
      responsive: true, maintainAspectRatio: true,
      plugins: { legend: { labels: { color: '#94a3b8', font: { size: 11 } } } },
      scales: type !== 'doughnut' && type !== 'radar' ? {
        x: { ticks: { color: '#64748b' }, grid: { color: 'rgba(255,255,255,0.05)' } },
        y: { ticks: { color: '#64748b' }, grid: { color: 'rgba(255,255,255,0.05)' } }
      } : {},
      ...opts
    }
  });
}

function renderCharts() {
  const sevCounts = { CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0 };
  const agentCounts = {};
  State.findings.forEach(f => {
    sevCounts[f.severity] = (sevCounts[f.severity] || 0) + 1;
    agentCounts[agentLabel(f.agent)] = (agentCounts[agentLabel(f.agent)] || 0) + 1;
  });

  mkChart('chart-breakdown', 'doughnut', {
    labels: Object.keys(sevCounts),
    datasets: [{ data: Object.values(sevCounts), backgroundColor: ['#ef4444','#f97316','#f59e0b','#10b981'], borderWidth: 0 }]
  });

  mkChart('chart-agents', 'bar', {
    labels: Object.keys(agentCounts),
    datasets: [{ label: 'Issues', data: Object.values(agentCounts), backgroundColor: CHART_COLORS.bg, borderRadius: 6 }]
  }, { plugins: { legend: { display: false } } });
}

function renderLangChart(langs) {
  const labels = Object.keys(langs);
  const vals = Object.values(langs);
  mkChart('chart-langs', 'doughnut', {
    labels, datasets: [{ data: vals, backgroundColor: CHART_COLORS.bg.slice(0, labels.length), borderWidth: 0 }]
  });
}

function updateTestChart(passed, failed, error) {
  mkChart('chart-tests', 'bar', {
    labels: ['Passed', 'Failed', 'Error'],
    datasets: [{ label: 'Tests', data: [passed, failed, error], backgroundColor: ['#10b981','#ef4444','#f97316'], borderRadius: 6 }]
  }, { plugins: { legend: { display: false } } });
}

function updateRiskGauge(score, level) {
  const color = level === 'CRITICAL' ? '#ef4444' : level === 'HIGH' ? '#f97316' : level === 'MEDIUM' ? '#f59e0b' : '#10b981';
  mkChart('chart-risk-gauge', 'doughnut', {
    labels: ['Risk', 'Safe'],
    datasets: [{ data: [score, 100 - score], backgroundColor: [color, 'rgba(255,255,255,0.05)'], borderWidth: 0, circumference: 180, rotation: 270 }]
  }, {
    plugins: { legend: { display: false }, tooltip: { enabled: false } },
    cutout: '70%'
  });

  // Radar chart
  const bugCount = State.findings.filter(f => f.agent === 'bug_detection').length;
  const secCount = State.findings.filter(f => f.agent === 'security').length;
  const perfCount = State.findings.filter(f => f.agent === 'performance').length;
  const qualCount = State.findings.filter(f => f.agent === 'code_quality').length;
  const critCount = State.findings.filter(f => f.severity === 'CRITICAL').length;

  mkChart('chart-radar', 'radar', {
    labels: ['Bug Risk', 'Security', 'Performance', 'Code Quality', 'Critical Issues'],
    datasets: [{
      label: 'Risk Factors',
      data: [
        Math.min(bugCount * 10, 100),
        Math.min(secCount * 15, 100),
        Math.min(perfCount * 8, 100),
        Math.min(qualCount * 5, 100),
        Math.min(critCount * 20, 100)
      ],
      backgroundColor: 'rgba(59,130,246,0.2)',
      borderColor: '#3b82f6',
      pointBackgroundColor: '#3b82f6',
    }]
  }, {
    scales: { r: { ticks: { color: '#64748b', backdropColor: 'transparent', stepSize: 20 }, grid: { color: 'rgba(255,255,255,0.08)' }, pointLabels: { color: '#94a3b8', font: { size: 11 } } } }
  });
}

// ===== Utilities =====
function setEl(id, val) {
  const el = document.getElementById(id);
  if (el) el.textContent = val;
}

function escHtml(str) {
  if (!str) return '';
  return String(str).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

// ===== Init =====
document.addEventListener('DOMContentLoaded', () => {
  renderTimeline();
  loadHistory();
  updateTestChart(0, 0, 0);
  renderCharts();
});
