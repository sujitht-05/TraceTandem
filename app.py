"""
app.py - Flask application for TraceTandem
Routes: upload, analyze, approve-fix, run-tests, stop, report, history
SSE streaming for real-time agent progress
"""
import os, uuid, json, zipfile, threading, time
from pathlib import Path
from flask import (Flask, render_template, request, jsonify,
                   Response, send_file, stream_with_context)
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
import database as db
from agent import AgentOrchestrator

load_dotenv()

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024  # 32 MB
app.config["UPLOAD_FOLDER"] = os.path.join(os.path.dirname(__file__), "uploads")
app.secret_key = os.environ.get("SECRET_KEY", uuid.uuid4().hex)

ALLOWED_EXTENSIONS = {".py", ".js", ".ts", ".java", ".cs", ".cpp", ".c",
                      ".go", ".rb", ".php", ".rs", ".html", ".css", ".sql",
                      ".txt", ".md", ".yml", ".yaml", ".json", ".zip"}

# Active orchestrators keyed by session_id
_active_agents: dict[str, AgentOrchestrator] = {}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _allowed_file(filename: str) -> bool:
    return Path(filename).suffix.lower() in ALLOWED_EXTENSIONS

def _safe_extract_zip(zip_path: str, dest_dir: str) -> bool:
    """Extract ZIP, preventing path traversal."""
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in zf.namelist():
                target = os.path.realpath(os.path.join(dest_dir, member))
                if not target.startswith(os.path.realpath(dest_dir)):
                    return False  # Path traversal attempt
                zf.extract(member, dest_dir)
        return True
    except Exception:
        return False

def _get_repo_path(session_id: str) -> str:
    return os.path.join(app.config["UPLOAD_FOLDER"], session_id)

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.route("/")
def home():
    return 
 render_template("index.html",

 llm_provider=__import__("agent").LLM_PROVIDER)
 if _name_=="_main":
    app.run(debug=True)

@app.route("/api/upload", methods=["POST"])
def upload():
    """Accept file upload (single files or ZIP). Create session."""
    if "files" not in request.files:
        return jsonify({"error": "No files provided"}), 400

    files = request.files.getlist("files")
    if not files or all(f.filename == "" for f in files):
        return jsonify({"error": "Empty file list"}), 400

    session_id = str(uuid.uuid4())
    repo_dir = _get_repo_path(session_id)
    os.makedirs(repo_dir, exist_ok=True)

    repo_name = "uploaded_repo"
    saved = 0

    for file in files:
        if not file.filename or not _allowed_file(file.filename):
            continue
        fname = secure_filename(file.filename)
        dest = os.path.join(repo_dir, fname)
        file.save(dest)
        saved += 1

        if fname.endswith(".zip"):
            if _safe_extract_zip(dest, repo_dir):
                os.remove(dest)  # Remove the ZIP after extraction
            repo_name = Path(fname).stem

    if saved == 0:
        return jsonify({"error": "No valid files uploaded"}), 400

    repo_name = request.form.get("repo_name", repo_name)
    session = db.create_session(session_id, repo_name)
    db.audit_log(session_id, "UPLOAD", f"Uploaded {saved} file(s) to {repo_dir}")

    return jsonify({"session_id": session_id, "repo_name": repo_name,
                    "files_saved": saved, "status": "ready"})

@app.route("/api/analyze/<session_id>", methods=["POST"])
def start_analysis(session_id: str):
    """Launch the multi-agent analysis workflow in background thread."""
    session = db.get_session(session_id)
    if not session:
        return jsonify({"error": "Session not found"}), 404

    if session_id in _active_agents:
        return jsonify({"error": "Analysis already running"}), 409

    repo_path = _get_repo_path(session_id)
    if not os.path.isdir(repo_path):
        return jsonify({"error": "Repository not found"}), 404

    orchestrator = AgentOrchestrator(session_id, repo_path)
    _active_agents[session_id] = orchestrator

    thread = threading.Thread(target=orchestrator.run, daemon=True)
    thread.start()

    db.audit_log(session_id, "ANALYSIS_STARTED", "Multi-agent workflow launched")
    return jsonify({"status": "started", "session_id": session_id})

@app.route("/api/progress/<session_id>")
def progress_stream(session_id: str):
    """SSE endpoint: stream agent progress events."""
    def generate():
        sent = 0
        max_wait = 300  # 5 minutes max
        start = time.time()

        while time.time() - start < max_wait:
            orchestrator = _active_agents.get(session_id)
            if orchestrator:
                events = orchestrator.get_progress()
                while sent < len(events):
                    evt = events[sent]
                    yield f"data: {json.dumps(evt)}\n\n"
                    sent += 1

                # Check if done or stopped
                session = db.get_session(session_id)
                if session and session.get("status") in ("completed", "stopped", "error"):
                    yield f"data: {json.dumps({'stage': '__done__', 'status': 'done'})}\n\n"
                    break
            time.sleep(0.5)

        # Clean up
        _active_agents.pop(session_id, None)

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )

@app.route("/api/session/<session_id>")
def get_session(session_id: str):
    """Return full session data including findings and fixes."""
    session = db.get_session(session_id)
    if not session:
        return jsonify({"error": "Session not found"}), 404

    # Deserialize JSON fields
    for field in ("stats", "languages", "report_data"):
        val = session.get(field)
        if isinstance(val, str):
            try:
                session[field] = json.loads(val)
            except Exception:
                pass

    findings = db.get_findings(session_id)
    fixes = db.get_fixes(session_id)
    test_results = db.get_test_results(session_id)
    audit = db.get_audit_logs(session_id, limit=50)

    return jsonify({
        "session": session,
        "findings": findings,
        "fixes": fixes,
        "test_results": test_results,
        "audit_logs": audit
    })

@app.route("/api/findings/<session_id>")
def get_findings(session_id: str):
    agent_filter = request.args.get("agent")
    findings = db.get_findings(session_id, agent=agent_filter)
    return jsonify(findings)

@app.route("/api/approve-fix", methods=["POST"])
def approve_fix():
    """Developer approves or rejects a proposed fix."""
    data = request.get_json()
    fix_id = data.get("fix_id")
    decision = data.get("decision")  # "approved" or "rejected"
    session_id = data.get("session_id")

    if not fix_id or decision not in ("approved", "rejected"):
        return jsonify({"error": "Invalid request"}), 400

    db.decide_fix(fix_id, decision)
    db.audit_log(session_id, f"FIX_{decision.upper()}", f"Fix #{fix_id} {decision}")

    return jsonify({"status": "ok", "fix_id": fix_id, "decision": decision})

@app.route("/api/run-tests/<session_id>", methods=["POST"])
def run_tests(session_id: str):
    """Run tests after fixes have been applied."""
    session = db.get_session(session_id)
    if not session:
        return jsonify({"error": "Session not found"}), 404

    repo_path = _get_repo_path(session_id)
    from analyzer import run_tests_safely
    results = run_tests_safely(repo_path, session_id)

    for tr in results:
        db.save_test_result(session_id, "after", tr)

    db.audit_log(session_id, "TESTS_RUN_AFTER", f"{len(results)} tests executed")

    # Compare before/after
    before = [t for t in db.get_test_results(session_id) if t.get("phase") == "before"]
    after = [t for t in db.get_test_results(session_id) if t.get("phase") == "after"]
    regressions = [t for t in after if t.get("status") == "failed"]

    return jsonify({
        "results": results,
        "before_count": len(before),
        "after_count": len(after),
        "regressions": len(regressions),
        "regression_details": regressions
    })

@app.route("/api/stop/<session_id>", methods=["POST"])
def emergency_stop(session_id: str):
    """Kill switch – stop active agent execution."""
    data = request.get_json(silent=True) or {}
    reason = data.get("reason", "Emergency stop triggered by developer")

    orchestrator = _active_agents.get(session_id)
    if orchestrator:
        orchestrator.stop(reason)
        _active_agents.pop(session_id, None)
    else:
        db.update_session(session_id, stopped=1, stop_reason=reason, status="stopped")
        db.audit_log(session_id, "EMERGENCY_STOP", reason)

    return jsonify({"status": "stopped", "reason": reason})

@app.route("/api/report/<session_id>")
def download_report(session_id: str):
    """Download the full analysis report as JSON."""
    session = db.get_session(session_id)
    if not session:
        return jsonify({"error": "Session not found"}), 404

    report_data = session.get("report_data", "{}")
    if isinstance(report_data, str):
        try:
            report_data = json.loads(report_data)
        except Exception:
            report_data = {}

    if not report_data:
        # Build a quick report from DB
        findings = db.get_findings(session_id)
        fixes = db.get_fixes(session_id)
        test_results = db.get_test_results(session_id)
        from agent import generate_report
        for field in ("stats", "languages"):
            val = session.get(field)
            if isinstance(val, str):
                try:
                    session[field] = json.loads(val)
                except Exception:
                    pass
        report_data = generate_report(session_id, session, findings, fixes, test_results)

    # Save to temp file and stream
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json",
                                     delete=False, encoding="utf-8") as f:
        json.dump(report_data, f, indent=2)
        tmp_path = f.name

    db.audit_log(session_id, "REPORT_DOWNLOADED", "Full report downloaded")
    return send_file(tmp_path, as_attachment=True,
                     download_name=f"tracetandem_report_{session_id[:8]}.json",
                     mimetype="application/json")

@app.route("/api/history")
def history():
    """Return list of all analysis sessions."""
    sessions = db.list_sessions(limit=20)
    for s in sessions:
        for field in ("languages", "stats"):
            val = s.get(field)
            if isinstance(val, str):
                try:
                    s[field] = json.loads(val)
                except Exception:
                    s[field] = {}
    return jsonify(sessions)

@app.route("/api/decision-memory/<session_id>")
def decision_memory(session_id: str):
    """Return history of accepted/rejected fixes for a session."""
    fixes = db.get_fixes(session_id)
    decided = [f for f in fixes if f.get("decision") in ("approved", "rejected")]
    return jsonify(decided)

@app.route("/api/sample-repo")
def use_sample_repo():
    """Use the built-in sample repository for demonstration."""
    session_id = str(uuid.uuid4())
    sample_src = os.path.join(os.path.dirname(__file__), "sample_repo")
    repo_dir = _get_repo_path(session_id)

    import shutil
    shutil.copytree(sample_src, repo_dir)

    session = db.create_session(session_id, "sample_vulnerable_app")
    db.audit_log(session_id, "SAMPLE_LOADED", "Demo repository loaded")
    return jsonify({"session_id": session_id, "repo_name": "sample_vulnerable_app",
                    "status": "ready"})

@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "version": "1.0.0",
                    "llm": __import__("agent").LLM_PROVIDER})

# ---------------------------------------------------------------------------
# Error handlers
# ---------------------------------------------------------------------------
@app.errorhandler(413)
def too_large(e):
    return jsonify({"error": "File too large (max 32MB)"}), 413

@app.errorhandler(404)
def not_found(e):
    return jsonify({"error": "Endpoint not found"}), 404

@app.errorhandler(500)
def server_error(e):
    return jsonify({"error": "Internal server error"}), 500

# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    db.init_db()
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    debug = os.environ.get("FLASK_DEBUG", "False").lower() == "true"
    port = int(os.environ.get("PORT", 5000))
    print(f"\n🚀 TraceTandem running on http://localhost:{port}")
    print(f"📡 LLM Provider: {__import__('agent').LLM_PROVIDER}")
    app.run(host="0.0.0.0", port=port, debug=debug)
