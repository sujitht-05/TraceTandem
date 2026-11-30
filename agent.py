"""
agent.py - Multi-agent orchestration for TraceTandem
Agents: Bug Detection, Security, Performance, Code Quality
LLM integration with rule-based fallback
"""
import os, json, re, time, threading
from pathlib import Path
from analyzer import (
    scan_repository, safe_read, detect_language,
    analyze_python_ast, scan_security, scan_performance,
    scan_bugs, scan_quality, calculate_risk, map_bug_impact
)
import database as db

# ---------------------------------------------------------------------------
# LLM client (optional – falls back to rule-based if no key)
# ---------------------------------------------------------------------------
def _get_llm_client():
    """Return a simple callable that sends prompt to an LLM and returns text."""
    openai_key = os.environ.get("OPENAI_API_KEY", "")
    gemini_key = os.environ.get("GEMINI_API_KEY", "")

    if openai_key:
        try:
            import openai
            client = openai.OpenAI(api_key=openai_key)
            def call_openai(prompt):
                resp = client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[
                        {"role": "system", "content": "You are an expert code reviewer. Respond ONLY with valid JSON."},
                        {"role": "user", "content": prompt}
                    ],
                    max_tokens=2000, temperature=0.2
                )
                return resp.choices[0].message.content
            return call_openai, "openai"
        except Exception:
            pass

    if gemini_key:
        try:
            import google.generativeai as genai
            genai.configure(api_key=gemini_key)
            model = genai.GenerativeModel("gemini-1.5-flash")
            def call_gemini(prompt):
                resp = model.generate_content(prompt)
                return resp.text
            return call_gemini, "gemini"
        except Exception:
            pass

    return None, "rule_based"

LLM_CALL, LLM_PROVIDER = _get_llm_client()

def llm_analyze(prompt: str) -> dict:
    """Call LLM and return parsed JSON, or empty dict on failure."""
    if not LLM_CALL:
        return {}
    try:
        raw = LLM_CALL(prompt)
        # Strip markdown code fences if present
        raw = re.sub(r'```json\s*|\s*```', '', raw).strip()
        return json.loads(raw)
    except Exception:
        return {}

# ---------------------------------------------------------------------------
# Fix generator
# ---------------------------------------------------------------------------
FIX_TEMPLATES = {
    "mutable_default": {
        "original": "def func(arg=[]):",
        "suggested": "def func(arg=None):\n    if arg is None:\n        arg = []",
        "explanation": "Mutable defaults are shared across calls. Use None and initialize inside.",
        "confidence": 0.95
    },
    "except_bare": {
        "original": "except:",
        "suggested": "except Exception as e:",
        "explanation": "Bare except catches SystemExit/KeyboardInterrupt. Catch specific exceptions.",
        "confidence": 0.92
    },
    "hardcoded_secret": {
        "original": 'password = "mysecret"',
        "suggested": 'password = os.environ.get("PASSWORD", "")',
        "explanation": "Move credentials to environment variables.",
        "confidence": 0.98
    },
    "eval_exec": {
        "original": "result = eval(user_input)",
        "suggested": "# Remove eval(); use ast.literal_eval() for safe evaluation\nresult = ast.literal_eval(user_input)",
        "explanation": "eval() runs arbitrary code. Use ast.literal_eval() for safe expression parsing.",
        "confidence": 0.90
    },
    "sql_injection": {
        "original": 'db.execute(f"SELECT * FROM users WHERE id = {user_id}")',
        "suggested": 'db.execute("SELECT * FROM users WHERE id = ?", (user_id,))',
        "explanation": "Use parameterized queries to prevent SQL injection.",
        "confidence": 0.97
    },
    "debug_mode": {
        "original": "app.run(debug=True)",
        "suggested": "app.run(debug=os.environ.get('FLASK_DEBUG', 'False').lower() == 'true')",
        "explanation": "Never hardcode debug=True in production.",
        "confidence": 0.95
    },
    "md5_sha1": {
        "original": "hashlib.md5(data)",
        "suggested": "hashlib.sha256(data)",
        "explanation": "MD5 is cryptographically broken. Use SHA-256 or stronger.",
        "confidence": 0.93
    },
    "string_concat_loop": {
        "original": "result += str(item)",
        "suggested": "parts.append(str(item))  # then: result = ''.join(parts)",
        "explanation": "String concatenation in loops is O(n²). Use join() instead.",
        "confidence": 0.88
    },
}

def generate_fix(finding: dict) -> dict:
    """Generate a targeted fix for a finding. Try LLM first, fall back to templates."""
    category = finding.get("category", "")
    evidence = finding.get("evidence", "")
    filepath = finding.get("file_path", "")
    line = finding.get("line_number", 0)

    # Try LLM enhancement
    if LLM_CALL and evidence:
        prompt = f"""You are a code repair expert. Given this finding, generate a minimal fix.
Finding: {finding.get('title')}
Description: {finding.get('description')}
File: {filepath}, Line: {line}
Problematic code: {evidence}

Return ONLY this JSON:
{{
  "original_code": "exact problematic code snippet",
  "suggested_code": "corrected code snippet",
  "explanation": "why this fix works",
  "related_test": "one-line pytest test to verify the fix",
  "verification": "how to verify the fix is correct",
  "confidence": 0.0 to 1.0
}}"""
        llm_fix = llm_analyze(prompt)
        if llm_fix and "suggested_code" in llm_fix:
            llm_fix.setdefault("confidence", 0.85)
            return llm_fix

    # Rule-based fallback
    template = FIX_TEMPLATES.get(category, {})
    return {
        "original_code": evidence or template.get("original", "# Original code at line " + str(line)),
        "suggested_code": template.get("suggested", "# Apply the recommended fix here"),
        "explanation": finding.get("recommendation", "Apply the suggested improvement."),
        "related_test": f"# Test that {finding.get('title', 'issue')} is resolved",
        "verification": "Re-run static analysis after applying the fix.",
        "confidence": template.get("confidence", 0.65)
    }

# ---------------------------------------------------------------------------
# Root Cause Intelligence
# ---------------------------------------------------------------------------
def explain_root_cause(finding: dict) -> dict:
    """Explain WHY the error occurs and what the consequences are."""
    if LLM_CALL:
        prompt = f"""Explain the root cause of this code finding in developer-friendly terms.
Title: {finding.get('title')}
Description: {finding.get('description')}
Evidence: {finding.get('evidence')}
File: {finding.get('file_path')}, Line: {finding.get('line_number')}

Return ONLY this JSON:
{{
  "root_cause": "clear explanation of why this occurs",
  "consequence": "what happens if not fixed",
  "affected_area": "what parts of the system are affected",
  "fix_priority": "immediate|soon|eventually"
}}"""
        result = llm_analyze(prompt)
        if result and "root_cause" in result:
            return result

    # Fallback
    severity = finding.get("severity", "LOW")
    priority_map = {"CRITICAL": "immediate", "HIGH": "soon", "MEDIUM": "soon", "LOW": "eventually"}
    return {
        "root_cause": finding.get("description", "Issue detected by static analysis."),
        "consequence": finding.get("impact", "May cause unexpected behavior."),
        "affected_area": finding.get("file_path", "Unknown file"),
        "fix_priority": priority_map.get(severity, "eventually")
    }

# ---------------------------------------------------------------------------
# Test case generator
# ---------------------------------------------------------------------------
def generate_test_cases(findings: list, repo_path: str) -> list:
    """Generate pytest-compatible test cases for detected issues."""
    tests = []
    seen_categories = set()

    for finding in findings[:10]:  # Limit to 10 test cases
        category = finding.get("category", "")
        if category in seen_categories:
            continue
        seen_categories.add(category)

        if LLM_CALL:
            prompt = f"""Generate a minimal pytest test case for this code finding.
Finding: {finding.get('title')}
Description: {finding.get('description')}
File: {finding.get('file_path')}, Line: {finding.get('line_number')}

Return ONLY this JSON:
{{
  "test_name": "test_descriptive_name",
  "test_code": "complete pytest function as a string",
  "description": "what this test verifies"
}}"""
            result = llm_analyze(prompt)
            if result and "test_code" in result:
                tests.append(result)
                continue

        # Rule-based test generation
        tests.append({
            "test_name": f"test_{category}_{len(tests)+1}",
            "test_code": f"""def test_{category}_{len(tests)+1}():
    # Verifies: {finding.get('title')}
    # File: {finding.get('file_path')}, Line: {finding.get('line_number')}
    # TODO: Implement specific assertion for this finding
    assert True, "{finding.get('description')}"
""",
            "description": f"Checks that '{finding.get('title')}' is resolved"
        })

    return tests

# ---------------------------------------------------------------------------
# Report generator
# ---------------------------------------------------------------------------
def generate_report(session_id: str, session: dict, findings: list,
                    fixes: list, test_results: list) -> dict:
    """Compile a comprehensive evidence-based report."""
    severity_counts = {}
    agent_counts = {}
    for f in findings:
        sev = f.get("severity", "LOW")
        severity_counts[sev] = severity_counts.get(sev, 0) + 1
        agt = f.get("agent", "unknown")
        agent_counts[agt] = agent_counts.get(agt, 0) + 1

    passed = sum(1 for t in test_results if t.get("status") == "passed")
    failed = sum(1 for t in test_results if t.get("status") == "failed")

    # Try LLM executive summary
    summary_text = ""
    if LLM_CALL:
        prompt = f"""Write a 3-sentence executive summary for a code analysis report.
Repository: {session.get('repo_name', 'Unknown')}
Total Issues: {len(findings)}
Risk Level: {session.get('risk_level', 'UNKNOWN')}
Critical Issues: {severity_counts.get('CRITICAL', 0)}
High Issues: {severity_counts.get('HIGH', 0)}
Tests Passed: {passed}, Failed: {failed}
Provide a professional summary in JSON: {{"executive_summary": "..."}}"""
        result = llm_analyze(prompt)
        summary_text = result.get("executive_summary", "")

    if not summary_text:
        summary_text = (
            f"TraceTandem analyzed '{session.get('repo_name', 'Unknown')}' and identified "
            f"{len(findings)} issues with a risk level of {session.get('risk_level', 'UNKNOWN')}. "
            f"Critical findings: {severity_counts.get('CRITICAL', 0)}, "
            f"High: {severity_counts.get('HIGH', 0)}, "
            f"Medium: {severity_counts.get('MEDIUM', 0)}, Low: {severity_counts.get('LOW', 0)}."
        )

    return {
        "session_id": session_id,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "repository": session.get("repo_name", "Unknown"),
        "executive_summary": summary_text,
        "risk_score": session.get("risk_score", 0),
        "risk_level": session.get("risk_level", "UNKNOWN"),
        "total_findings": len(findings),
        "severity_breakdown": severity_counts,
        "agent_breakdown": agent_counts,
        "test_summary": {"passed": passed, "failed": failed, "total": len(test_results)},
        "findings": findings[:50],  # Limit for report size
        "fixes": fixes[:20],
        "llm_provider": LLM_PROVIDER,
        "analysis_mode": "ai_enhanced" if LLM_CALL else "rule_based"
    }

# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------
class AgentOrchestrator:
    def __init__(self, session_id: str, repo_path: str):
        self.session_id = session_id
        self.repo_path = repo_path
        self.stopped = False
        self._progress = []
        self._lock = threading.Lock()

    def _emit(self, stage: str, status: str, message: str, data: dict = None):
        event = {
            "stage": stage, "status": status, "message": message,
            "data": data or {}, "timestamp": time.time()
        }
        with self._lock:
            self._progress.append(event)
        db.audit_log(self.session_id, f"{stage}:{status}", message)

    def get_progress(self) -> list:
        with self._lock:
            return list(self._progress)

    def stop(self, reason: str = "User requested stop"):
        self.stopped = True
        db.update_session(self.session_id, stopped=1, stop_reason=reason, status="stopped")
        self._emit("emergency_stop", "stopped", f"Agent stopped: {reason}")
        db.audit_log(self.session_id, "EMERGENCY_STOP", reason)

    def run(self):
        """Full 10-step autonomous agent workflow."""
        try:
            self._run_workflow()
        except Exception as e:
            self._emit("error", "failed", str(e))
            db.update_session(self.session_id, status="error")

    def _run_workflow(self):
        # Step 1: Repository scan
        self._emit("repository_scan", "running", "Scanning repository structure...")
        db.update_session(self.session_id, status="scanning")
        repo_stats = scan_repository(self.repo_path)
        db.update_session(
            self.session_id,
            stats=repo_stats,
            languages=repo_stats.get("languages", {}),
            status="scanned"
        )
        self._emit("repository_scan", "completed",
                   f"Scanned {repo_stats['total_files']} files, {repo_stats['total_lines']} lines",
                   {"files": repo_stats["total_files"], "languages": repo_stats["languages"]})

        if self.stopped:
            return

        # Step 2: Code analysis across all files
        self._emit("code_analysis", "running", "Analyzing source code with multi-agent system...")
        db.update_session(self.session_id, status="analyzing")

        all_findings = []
        for file_info in repo_stats["files"]:
            if self.stopped:
                break
            filepath = file_info["path"]
            abs_path = os.path.join(self.repo_path, filepath)
            content = safe_read(abs_path)
            if not content:
                continue

            lang = file_info["language"]

            # Bug Detection Agent
            bugs = scan_bugs(content, filepath)
            all_findings.extend(bugs)

            # Security Agent
            if lang in ("Python", "JavaScript", "PHP", "Java", "C#", "TypeScript"):
                sec = scan_security(content, filepath)
                all_findings.extend(sec)

            # Performance Agent
            if lang in ("Python", "JavaScript"):
                perf = scan_performance(content, filepath)
                all_findings.extend(perf)

            # Code Quality Agent (with AST for Python)
            ast_data = None
            if lang == "Python":
                ast_data = analyze_python_ast(content, filepath)
            qual = scan_quality(content, filepath, ast_data)
            all_findings.extend(qual)

            # LLM enhancement for the first few Python files
            if lang == "Python" and LLM_CALL and len(all_findings) < 5:
                prompt = f"""Review this Python code and identify up to 3 additional issues not caught by static analysis.
File: {filepath}
Code (first 2000 chars): {content[:2000]}

Return ONLY this JSON array:
[{{"agent": "bug_detection", "category": "logic_error", "severity": "HIGH",
   "file_path": "{filepath}", "line_number": 1, "title": "Issue title",
   "description": "...", "evidence": "...", "confidence": 0.75,
   "recommendation": "...", "impact": "..."}}]"""
                llm_findings = llm_analyze(prompt)
                if isinstance(llm_findings, list):
                    all_findings.extend(llm_findings[:3])

        self._emit("code_analysis", "completed",
                   f"Found {len(all_findings)} issues across all agents",
                   {"total": len(all_findings)})

        if self.stopped:
            return

        # Step 3: Save findings to DB
        self._emit("issues_identified", "running", "Cataloguing and prioritising findings...")
        for finding in all_findings:
            fid = db.save_finding(self.session_id, finding)
            finding["id"] = fid
        self._emit("issues_identified", "completed",
                   f"{len(all_findings)} issues stored with severity classification")

        # Step 4: Root cause analysis
        self._emit("root_cause", "running", "Performing root cause analysis...")
        db.update_session(self.session_id, status="root_cause")
        # We do root cause for top-10 findings by severity
        severity_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        top_findings = sorted(all_findings, key=lambda x: severity_order.get(x.get("severity","LOW"), 3))[:10]
        for finding in top_findings:
            if self.stopped:
                break
            rca = explain_root_cause(finding)
            finding["root_cause"] = rca
        self._emit("root_cause", "completed", "Root cause analysis complete for top findings")

        # Step 5: Risk scoring
        risk_score, risk_level = calculate_risk(all_findings)
        db.update_session(self.session_id, risk_score=risk_score, risk_level=risk_level)
        self._emit("risk_scoring", "completed",
                   f"Risk Score: {risk_score} ({risk_level})",
                   {"score": risk_score, "level": risk_level})

        if self.stopped:
            return

        # Step 6: Fix generation
        self._emit("fix_proposed", "running", "Generating targeted fix recommendations...")
        db.update_session(self.session_id, status="fixing")
        for finding in top_findings:
            if self.stopped:
                break
            fix = generate_fix(finding)
            fix_id = db.save_fix(self.session_id, finding.get("id", 0), fix)
            finding["fix_id"] = fix_id
        self._emit("fix_proposed", "completed", f"Generated {len(top_findings)} fix recommendations")

        # Step 7: Test generation
        if not self.stopped:
            self._emit("tests_executed", "running", "Generating test cases...")
            db.update_session(self.session_id, status="testing")
            generated_tests = generate_test_cases(all_findings, self.repo_path)
            self._emit("tests_executed", "info",
                       f"Generated {len(generated_tests)} test cases",
                       {"tests": generated_tests})

            # Run actual tests if they exist
            from analyzer import run_tests_safely
            test_results = run_tests_safely(self.repo_path, self.session_id)
            for tr in test_results:
                db.save_test_result(self.session_id, "before", tr)
            passed = sum(1 for t in test_results if t.get("status") == "passed")
            failed = sum(1 for t in test_results if t.get("status") == "failed")
            self._emit("tests_executed", "completed",
                       f"Tests: {passed} passed, {failed} failed",
                       {"passed": passed, "failed": failed, "results": test_results})

        # Step 8: Bug impact mapping
        if not self.stopped:
            self._emit("final_verification", "running", "Mapping bug impact across codebase...")
            impact_map = map_bug_impact(all_findings[:20], repo_stats)
            self._emit("final_verification", "info", "Bug impact map generated",
                       {"impact_map": impact_map[:10]})

        # Step 9: Final report
        if not self.stopped:
            db.update_session(self.session_id, status="reporting")
            fixes = db.get_fixes(self.session_id)
            test_results_db = db.get_test_results(self.session_id)
            session = db.get_session(self.session_id)
            report = generate_report(self.session_id, session, all_findings, fixes, test_results_db)
            db.update_session(self.session_id, report_data=report, status="completed")
            self._emit("final_verification", "completed",
                       "Analysis complete. Report ready for download.",
                       {"report_summary": {
                           "total_findings": len(all_findings),
                           "risk_score": risk_score,
                           "risk_level": risk_level
                       }})
