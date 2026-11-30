"""
database.py - SQLite persistence layer for TraceTandem
Tables: sessions, findings, fix_decisions, audit_logs
"""
import sqlite3, json, os
from datetime import datetime

DB_PATH = os.environ.get("DB_PATH", "tracetandem.db")

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_conn() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            status TEXT DEFAULT 'created',
            repo_name TEXT,
            languages TEXT,
            stats TEXT,
            risk_score REAL DEFAULT 0,
            risk_level TEXT DEFAULT 'UNKNOWN',
            stopped INTEGER DEFAULT 0,
            stop_reason TEXT,
            report_data TEXT
        );

        CREATE TABLE IF NOT EXISTS findings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            agent TEXT NOT NULL,
            category TEXT NOT NULL,
            severity TEXT NOT NULL,
            file_path TEXT,
            line_number INTEGER,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            evidence TEXT,
            confidence REAL DEFAULT 0.5,
            impact TEXT,
            recommendation TEXT,
            status TEXT DEFAULT 'open',
            FOREIGN KEY (session_id) REFERENCES sessions(id)
        );

        CREATE TABLE IF NOT EXISTS fix_decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            finding_id INTEGER NOT NULL,
            original_code TEXT,
            suggested_code TEXT,
            explanation TEXT,
            related_test TEXT,
            verification TEXT,
            decision TEXT DEFAULT 'pending',
            decided_at TEXT,
            confidence REAL DEFAULT 0.5,
            FOREIGN KEY (session_id) REFERENCES sessions(id),
            FOREIGN KEY (finding_id) REFERENCES findings(id)
        );

        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            timestamp TEXT NOT NULL,
            event TEXT NOT NULL,
            details TEXT
        );

        CREATE TABLE IF NOT EXISTS test_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            phase TEXT DEFAULT 'before',
            test_name TEXT NOT NULL,
            status TEXT NOT NULL,
            duration_ms REAL,
            output TEXT,
            error TEXT,
            FOREIGN KEY (session_id) REFERENCES sessions(id)
        );
        """)
    return True

# --- Session ---
def create_session(session_id: str, repo_name: str) -> dict:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO sessions (id, created_at, repo_name, status) VALUES (?, ?, ?, 'created')",
            (session_id, datetime.utcnow().isoformat(), repo_name)
        )
    return get_session(session_id)

def get_session(session_id: str) -> dict:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
    return dict(row) if row else None

def update_session(session_id: str, **kwargs):
    if not kwargs:
        return
    # Serialize dict/list values to JSON
    for k, v in kwargs.items():
        if isinstance(v, (dict, list)):
            kwargs[k] = json.dumps(v)
    sets = ", ".join(f"{k} = ?" for k in kwargs)
    vals = list(kwargs.values()) + [session_id]
    with get_conn() as conn:
        conn.execute(f"UPDATE sessions SET {sets} WHERE id = ?", vals)

def list_sessions(limit=20) -> list:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM sessions ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]

# --- Findings ---
def save_finding(session_id: str, finding: dict) -> int:
    with get_conn() as conn:
        cur = conn.execute("""
            INSERT INTO findings
              (session_id, agent, category, severity, file_path, line_number,
               title, description, evidence, confidence, impact, recommendation)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            session_id,
            finding.get("agent", "unknown"),
            finding.get("category", "general"),
            finding.get("severity", "LOW"),
            finding.get("file_path"),
            finding.get("line_number"),
            finding.get("title", ""),
            finding.get("description", ""),
            finding.get("evidence", ""),
            finding.get("confidence", 0.5),
            finding.get("impact", ""),
            finding.get("recommendation", "")
        ))
    return cur.lastrowid

def get_findings(session_id: str, agent: str = None) -> list:
    with get_conn() as conn:
        if agent:
            rows = conn.execute(
                "SELECT * FROM findings WHERE session_id = ? AND agent = ?",
                (session_id, agent)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM findings WHERE session_id = ? ORDER BY severity DESC",
                (session_id,)
            ).fetchall()
    return [dict(r) for r in rows]

# --- Fix Decisions ---
def save_fix(session_id: str, finding_id: int, fix: dict) -> int:
    with get_conn() as conn:
        cur = conn.execute("""
            INSERT INTO fix_decisions
              (session_id, finding_id, original_code, suggested_code,
               explanation, related_test, verification, confidence)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            session_id, finding_id,
            fix.get("original_code", ""),
            fix.get("suggested_code", ""),
            fix.get("explanation", ""),
            fix.get("related_test", ""),
            fix.get("verification", ""),
            fix.get("confidence", 0.5)
        ))
    return cur.lastrowid

def decide_fix(fix_id: int, decision: str) -> bool:
    with get_conn() as conn:
        conn.execute(
            "UPDATE fix_decisions SET decision = ?, decided_at = ? WHERE id = ?",
            (decision, datetime.utcnow().isoformat(), fix_id)
        )
    return True

def get_fixes(session_id: str) -> list:
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT fd.*, f.title, f.severity, f.file_path, f.line_number
            FROM fix_decisions fd
            JOIN findings f ON f.id = fd.finding_id
            WHERE fd.session_id = ?
            ORDER BY fd.id DESC
        """, (session_id,)).fetchall()
    return [dict(r) for r in rows]

# --- Test Results ---
def save_test_result(session_id: str, phase: str, result: dict):
    with get_conn() as conn:
        conn.execute("""
            INSERT INTO test_results (session_id, phase, test_name, status, duration_ms, output, error)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            session_id, phase,
            result.get("test_name", ""),
            result.get("status", "unknown"),
            result.get("duration_ms", 0),
            result.get("output", ""),
            result.get("error", "")
        ))

def get_test_results(session_id: str) -> list:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM test_results WHERE session_id = ? ORDER BY phase, id",
            (session_id,)
        ).fetchall()
    return [dict(r) for r in rows]

# --- Audit Logs ---
def audit_log(session_id: str, event: str, details: str = ""):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO audit_logs (session_id, timestamp, event, details) VALUES (?, ?, ?, ?)",
            (session_id or "system", datetime.utcnow().isoformat(), event, details)
        )

def get_audit_logs(session_id: str = None, limit: int = 100) -> list:
    with get_conn() as conn:
        if session_id:
            rows = conn.execute(
                "SELECT * FROM audit_logs WHERE session_id = ? ORDER BY id DESC LIMIT ?",
                (session_id, limit)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
    return [dict(r) for r in rows]
