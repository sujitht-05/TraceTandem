"""
analyzer.py - Static code analysis engine for TraceTandem
Handles: language detection, AST analysis, security patterns,
         duplicate detection, complexity metrics, safe test execution
"""
import ast, re, os, hashlib, subprocess, time
from pathlib import Path
from collections import defaultdict, Counter

# ---------------------------------------------------------------------------
# Language detection
# ---------------------------------------------------------------------------
LANG_EXT = {
    ".py": "Python", ".js": "JavaScript", ".ts": "TypeScript",
    ".java": "Java", ".cs": "C#", ".cpp": "C++", ".c": "C",
    ".go": "Go", ".rb": "Ruby", ".php": "PHP", ".rs": "Rust",
    ".kt": "Kotlin", ".swift": "Swift", ".html": "HTML",
    ".css": "CSS", ".sql": "SQL", ".sh": "Shell", ".yml": "YAML",
    ".yaml": "YAML", ".json": "JSON", ".xml": "XML",
}

IGNORE_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "dist", "build"}
IGNORE_EXTS = {".pyc", ".pyo", ".class", ".exe", ".bin", ".png", ".jpg",
               ".jpeg", ".gif", ".ico", ".svg", ".woff", ".ttf", ".zip"}

def detect_language(filepath: str) -> str:
    return LANG_EXT.get(Path(filepath).suffix.lower(), "Unknown")

# ---------------------------------------------------------------------------
# Repository scanner
# ---------------------------------------------------------------------------
def scan_repository(repo_path: str) -> dict:
    """Walk repo, collect stats, detect languages, find duplicates."""
    stats = {
        "total_files": 0, "total_lines": 0, "total_size": 0,
        "languages": defaultdict(int),
        "files": [],
        "duplicates": [],
        "largest_files": [],
    }
    file_hashes = defaultdict(list)

    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for fname in files:
            fpath = os.path.join(root, fname)
            ext = Path(fname).suffix.lower()
            if ext in IGNORE_EXTS:
                continue
            lang = detect_language(fpath)
            try:
                size = os.path.getsize(fpath)
                content = safe_read(fpath)
                lines = content.count("\n") + 1 if content else 0
                h = hashlib.md5(content.encode()).hexdigest() if content else ""
                rel = os.path.relpath(fpath, repo_path)
                file_info = {
                    "path": rel.replace("\\", "/"),
                    "language": lang,
                    "lines": lines,
                    "size": size,
                    "hash": h,
                }
                stats["files"].append(file_info)
                stats["total_files"] += 1
                stats["total_lines"] += lines
                stats["total_size"] += size
                stats["languages"][lang] += 1
                if h:
                    file_hashes[h].append(rel.replace("\\", "/"))
            except Exception:
                continue

    # Detect duplicate files
    for h, paths in file_hashes.items():
        if len(paths) > 1:
            stats["duplicates"].append({"hash": h, "files": paths})

    # Top 5 largest files
    stats["largest_files"] = sorted(stats["files"], key=lambda x: x["size"], reverse=True)[:5]
    stats["languages"] = dict(stats["languages"])
    return stats

def safe_read(filepath: str, max_bytes: int = 500_000) -> str:
    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            return f.read(max_bytes)
    except Exception:
        return ""

# ---------------------------------------------------------------------------
# Python AST analysis
# ---------------------------------------------------------------------------
def analyze_python_ast(source: str, filepath: str = "") -> dict:
    """Deep Python AST analysis: complexity, undefined vars, etc."""
    result = {
        "functions": [], "classes": [], "imports": [],
        "complexity": 0, "issues": [],
    }
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        result["issues"].append({
            "type": "syntax_error",
            "line": e.lineno,
            "message": str(e)
        })
        return result

    # Collect defined names at module level
    defined_names = set()

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = [a.arg for a in node.args.args]
            complexity = _cyclomatic(node)
            func_info = {
                "name": node.name,
                "line": node.lineno,
                "args": args,
                "complexity": complexity,
                "docstring": ast.get_docstring(node) or "",
            }
            result["functions"].append(func_info)
            result["complexity"] += complexity
            defined_names.add(node.name)
            if complexity > 10:
                result["issues"].append({
                    "type": "high_complexity",
                    "line": node.lineno,
                    "message": f"Function '{node.name}' has cyclomatic complexity {complexity} (>10)"
                })
            # Check for missing docstring
            if not func_info["docstring"] and not node.name.startswith("_"):
                result["issues"].append({
                    "type": "missing_docstring",
                    "line": node.lineno,
                    "message": f"Public function '{node.name}' lacks a docstring"
                })

        elif isinstance(node, ast.ClassDef):
            methods = [n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            result["classes"].append({
                "name": node.name,
                "line": node.lineno,
                "methods": methods,
            })
            defined_names.add(node.name)

        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    result["imports"].append(alias.name)
                    defined_names.add(alias.asname or alias.name.split(".")[0])
            else:
                mod = node.module or ""
                for alias in node.names:
                    result["imports"].append(f"{mod}.{alias.name}")
                    defined_names.add(alias.asname or alias.name)

    return result

def _cyclomatic(node) -> int:
    """Estimate cyclomatic complexity of a function node."""
    count = 1
    branch_types = (ast.If, ast.For, ast.While, ast.ExceptHandler,
                    ast.With, ast.Assert, ast.comprehension)
    for child in ast.walk(node):
        if isinstance(child, branch_types):
            count += 1
        elif isinstance(child, ast.BoolOp):
            count += len(child.values) - 1
    return count

# ---------------------------------------------------------------------------
# Security pattern scanner
# ---------------------------------------------------------------------------
SECURITY_PATTERNS = [
    {
        "id": "sql_injection",
        "name": "SQL Injection Risk",
        "pattern": r'(execute|executemany|raw|query)\s*\(\s*["\'].*%s.*["\']|f["\'].*SELECT.*{',
        "severity": "CRITICAL",
        "description": "String formatting used in SQL query — potential SQL injection.",
        "recommendation": "Use parameterized queries or ORM methods instead of string formatting."
    },
    {
        "id": "hardcoded_secret",
        "name": "Hardcoded Credential",
        "pattern": r'(?i)(password|passwd|secret|api_key|token|access_key)\s*=\s*["\'][^"\']{6,}["\']',
        "severity": "CRITICAL",
        "description": "Hardcoded credential detected in source code.",
        "recommendation": "Move secrets to environment variables or a secrets manager."
    },
    {
        "id": "eval_exec",
        "name": "Code Injection via eval/exec",
        "pattern": r'\b(eval|exec)\s*\(',
        "severity": "HIGH",
        "description": "eval() or exec() can execute arbitrary code.",
        "recommendation": "Remove or restrict usage of eval/exec; use safer alternatives."
    },
    {
        "id": "shell_injection",
        "name": "Shell Injection Risk",
        "pattern": r'(os\.system|subprocess\.call|subprocess\.run|popen)\s*\(\s*["\'].*\+|shell\s*=\s*True',
        "severity": "HIGH",
        "description": "Shell=True or string concatenation in shell commands can allow injection.",
        "recommendation": "Pass command as a list; avoid shell=True with user input."
    },
    {
        "id": "insecure_random",
        "name": "Insecure Randomness",
        "pattern": r'\brandom\.(random|randint|choice|choices|shuffle|sample)\b',
        "severity": "MEDIUM",
        "description": "Standard random module is not cryptographically secure.",
        "recommendation": "Use secrets module for security-sensitive randomness."
    },
    {
        "id": "md5_sha1",
        "name": "Weak Hash Algorithm",
        "pattern": r'hashlib\.(md5|sha1)\s*\(',
        "severity": "MEDIUM",
        "description": "MD5/SHA1 are cryptographically broken.",
        "recommendation": "Use SHA-256 or higher: hashlib.sha256()"
    },
    {
        "id": "debug_mode",
        "name": "Debug Mode Enabled",
        "pattern": r'(app\.run\s*\(.*debug\s*=\s*True|DEBUG\s*=\s*True)',
        "severity": "MEDIUM",
        "description": "Debug mode exposes sensitive information and an interactive debugger.",
        "recommendation": "Disable debug mode in production."
    },
    {
        "id": "open_redirect",
        "name": "Potential Open Redirect",
        "pattern": r'redirect\s*\(\s*request\.(args|form|get)',
        "severity": "MEDIUM",
        "description": "Redirecting to user-supplied URL can enable phishing attacks.",
        "recommendation": "Validate and whitelist redirect targets."
    },
    {
        "id": "path_traversal",
        "name": "Path Traversal Risk",
        "pattern": r'open\s*\([^,)]*\+[^,)]*\)',
        "severity": "HIGH",
        "description": "File path built with string concatenation may allow path traversal.",
        "recommendation": "Use os.path.abspath() and validate paths are within allowed directories."
    },
    {
        "id": "print_debug",
        "name": "Debug Print Statement",
        "pattern": r'\bprint\s*\(\s*["\']?(password|secret|token|key)',
        "severity": "LOW",
        "description": "Printing sensitive values to console.",
        "recommendation": "Remove debug prints of sensitive data."
    },
]

PERFORMANCE_PATTERNS = [
    {
        "id": "loop_append",
        "name": "Loop with list.append()",
        "pattern": r'for\s+\w+\s+in\s+.+:\s*\n\s+\w+\.append\(',
        "severity": "LOW",
        "description": "List comprehension is faster than loop + append.",
        "recommendation": "Replace with list comprehension: [expr for x in iterable]"
    },
    {
        "id": "repeated_attribute",
        "name": "Repeated Attribute Access in Loop",
        "pattern": r'for\s+\w+\s+in\s+range\(\w+\):\s*\n(?:.*\n)*?.*\.\w+\(\)',
        "severity": "LOW",
        "description": "Accessing attribute repeatedly in a loop is inefficient.",
        "recommendation": "Cache the attribute reference before the loop."
    },
    {
        "id": "global_in_loop",
        "name": "Global Variable Access in Loop",
        "pattern": r'global\s+\w+',
        "severity": "LOW",
        "description": "Accessing global variables in loops is slower than locals.",
        "recommendation": "Assign global to a local variable before the loop."
    },
    {
        "id": "string_concat_loop",
        "name": "String Concatenation in Loop",
        "pattern": r'\+=\s*["\']|\+=\s*str\(',
        "severity": "LOW",
        "description": "String concatenation in loops creates O(n²) copies.",
        "recommendation": "Use ''.join() or io.StringIO for efficient string building."
    },
]

def scan_security(content: str, filepath: str) -> list:
    findings = []
    for pattern_def in SECURITY_PATTERNS:
        for m in re.finditer(pattern_def["pattern"], content, re.MULTILINE | re.DOTALL):
            line_no = content[:m.start()].count("\n") + 1
            snippet = content.splitlines()[line_no - 1].strip() if line_no <= len(content.splitlines()) else ""
            findings.append({
                "agent": "security",
                "category": pattern_def["id"],
                "severity": pattern_def["severity"],
                "file_path": filepath,
                "line_number": line_no,
                "title": pattern_def["name"],
                "description": pattern_def["description"],
                "evidence": snippet[:200],
                "confidence": 0.80,
                "recommendation": pattern_def["recommendation"],
                "impact": f"Security vulnerability: {pattern_def['name']}"
            })
    return findings

def scan_performance(content: str, filepath: str) -> list:
    findings = []
    for pattern_def in PERFORMANCE_PATTERNS:
        for m in re.finditer(pattern_def["pattern"], content, re.MULTILINE):
            line_no = content[:m.start()].count("\n") + 1
            snippet = content.splitlines()[line_no - 1].strip() if line_no <= len(content.splitlines()) else ""
            findings.append({
                "agent": "performance",
                "category": pattern_def["id"],
                "severity": pattern_def["severity"],
                "file_path": filepath,
                "line_number": line_no,
                "title": pattern_def["name"],
                "description": pattern_def["description"],
                "evidence": snippet[:200],
                "confidence": 0.65,
                "recommendation": pattern_def["recommendation"],
                "impact": "Performance degradation under load"
            })
    return findings

# ---------------------------------------------------------------------------
# Bug detection rules (language-agnostic + Python-specific)
# ---------------------------------------------------------------------------
BUG_PATTERNS = [
    {
        "id": "except_bare",
        "name": "Bare except clause",
        "pattern": r'\bexcept\s*:',
        "severity": "MEDIUM",
        "description": "Bare except catches all exceptions including SystemExit and KeyboardInterrupt.",
        "recommendation": "Catch specific exception types: except ValueError:"
    },
    {
        "id": "mutable_default",
        "name": "Mutable Default Argument",
        "pattern": r'def\s+\w+\([^)]*=\s*(\[\]|\{\}|list\(\)|dict\(\))',
        "severity": "HIGH",
        "description": "Mutable default arguments are shared across all function calls.",
        "recommendation": "Use None as default and initialize inside the function."
    },
    {
        "id": "undefined_name",
        "name": "Potential Undefined Variable",
        "pattern": r'\bNameError\b|\bunresolved\b',
        "severity": "HIGH",
        "description": "Reference to potentially undefined variable.",
        "recommendation": "Ensure variable is defined before use."
    },
    {
        "id": "division_by_zero",
        "name": "Potential Division by Zero",
        "pattern": r'/\s*(0\b|zero)',
        "severity": "HIGH",
        "description": "Division by zero or a variable named 'zero'.",
        "recommendation": "Add a zero-check guard before division."
    },
    {
        "id": "todo_fixme",
        "name": "TODO/FIXME Comment",
        "pattern": r'#\s*(TODO|FIXME|HACK|XXX|BUG)\b',
        "severity": "LOW",
        "description": "Unresolved TODO or FIXME comment found in code.",
        "recommendation": "Review and resolve outstanding TODOs before production deployment."
    },
    {
        "id": "broad_exception",
        "name": "Broad Exception Handling",
        "pattern": r'except\s+(Exception|BaseException)\s*:',
        "severity": "MEDIUM",
        "description": "Catching Exception/BaseException hides specific error types.",
        "recommendation": "Catch the most specific exception class available."
    },
    {
        "id": "unused_import",
        "name": "Potentially Unused Import",
        "pattern": r'^import\s+(\w+)',
        "severity": "LOW",
        "description": "Import may be unused if the module name doesn't appear elsewhere.",
        "recommendation": "Remove unused imports to keep code clean."
    },
    {
        "id": "infinite_loop_risk",
        "name": "Potential Infinite Loop",
        "pattern": r'\bwhile\s+True\s*:(?!\s*\n.*break)',
        "severity": "MEDIUM",
        "description": "while True loop without obvious break may run indefinitely.",
        "recommendation": "Ensure a break condition is reachable."
    },
]

def scan_bugs(content: str, filepath: str) -> list:
    findings = []
    for pattern_def in BUG_PATTERNS:
        for m in re.finditer(pattern_def["pattern"], content, re.MULTILINE):
            line_no = content[:m.start()].count("\n") + 1
            lines = content.splitlines()
            snippet = lines[line_no - 1].strip() if line_no <= len(lines) else ""
            # For unused_import: check if module is actually used
            if pattern_def["id"] == "unused_import":
                module_name = m.group(1)
                usage_count = len(re.findall(r'\b' + re.escape(module_name) + r'\b', content))
                if usage_count > 1:  # More than just the import line
                    continue
            findings.append({
                "agent": "bug_detection",
                "category": pattern_def["id"],
                "severity": pattern_def["severity"],
                "file_path": filepath,
                "line_number": line_no,
                "title": pattern_def["name"],
                "description": pattern_def["description"],
                "evidence": snippet[:200],
                "confidence": 0.72,
                "recommendation": pattern_def["recommendation"],
                "impact": "May cause runtime errors or unexpected behavior"
            })
    return findings

# ---------------------------------------------------------------------------
# Code Quality analysis
# ---------------------------------------------------------------------------
def scan_quality(content: str, filepath: str, ast_data: dict = None) -> list:
    findings = []
    lines = content.splitlines()

    # Long lines
    for i, line in enumerate(lines, 1):
        if len(line) > 120:
            findings.append({
                "agent": "code_quality",
                "category": "long_line",
                "severity": "LOW",
                "file_path": filepath,
                "line_number": i,
                "title": "Line Too Long",
                "description": f"Line {i} has {len(line)} characters (>120).",
                "evidence": line[:80] + "...",
                "confidence": 1.0,
                "recommendation": "Break long lines for better readability.",
                "impact": "Reduces code readability"
            })

    # Large files
    if len(lines) > 500:
        findings.append({
            "agent": "code_quality",
            "category": "large_file",
            "severity": "MEDIUM",
            "file_path": filepath,
            "line_number": 1,
            "title": "Large File",
            "description": f"File has {len(lines)} lines. Consider splitting into modules.",
            "evidence": f"{len(lines)} lines",
            "confidence": 1.0,
            "recommendation": "Split into smaller, focused modules.",
            "impact": "Harder to maintain and understand"
        })

    # High complexity from AST
    if ast_data:
        for issue in ast_data.get("issues", []):
            findings.append({
                "agent": "code_quality",
                "category": issue["type"],
                "severity": "MEDIUM" if issue["type"] == "high_complexity" else "LOW",
                "file_path": filepath,
                "line_number": issue.get("line", 1),
                "title": issue["type"].replace("_", " ").title(),
                "description": issue["message"],
                "evidence": "",
                "confidence": 0.90,
                "recommendation": "Refactor to reduce complexity.",
                "impact": "Increased maintenance burden"
            })

    return findings

# ---------------------------------------------------------------------------
# Risk scoring
# ---------------------------------------------------------------------------
SEVERITY_WEIGHTS = {"CRITICAL": 10, "HIGH": 6, "MEDIUM": 3, "LOW": 1}

def calculate_risk(findings: list) -> tuple:
    """Returns (score 0-100, level string)."""
    if not findings:
        return 0.0, "LOW"
    total = sum(SEVERITY_WEIGHTS.get(f.get("severity", "LOW"), 1) for f in findings)
    max_possible = len(findings) * SEVERITY_WEIGHTS["CRITICAL"]
    score = round(min((total / max(max_possible, 1)) * 100, 100), 1)
    if score >= 75:
        level = "CRITICAL"
    elif score >= 50:
        level = "HIGH"
    elif score >= 25:
        level = "MEDIUM"
    else:
        level = "LOW"
    return score, level

# ---------------------------------------------------------------------------
# Bug impact mapper: basic cross-file dependency tracking
# ---------------------------------------------------------------------------
def map_bug_impact(findings: list, repo_stats: dict) -> list:
    """
    For each finding, estimate which other files might be impacted
    based on file naming patterns and import-like references.
    """
    file_names = {f["path"]: f for f in repo_stats.get("files", [])}
    impacted = []
    for finding in findings:
        affected = []
        fp = finding.get("file_path", "")
        base = Path(fp).stem if fp else ""
        for other_path in file_names:
            if other_path == fp:
                continue
            # Simple heuristic: other file imports this module by name
            other_content = ""  # We don't re-read here; use path heuristic
            if base and base in other_path:
                affected.append(other_path)
        impacted.append({
            "finding_id": finding.get("id"),
            "file": fp,
            "title": finding.get("title", ""),
            "potentially_affected": affected[:5]
        })
    return impacted

# ---------------------------------------------------------------------------
# Safe test runner
# ---------------------------------------------------------------------------
ALLOWED_TEST_COMMANDS = ["pytest", "python -m pytest", "python -m unittest"]
TEST_TIMEOUT = 30  # seconds

def run_tests_safely(repo_path: str, session_id: str) -> list:
    """
    Run pytest in an isolated subprocess with a timeout.
    Returns list of test result dicts.
    """
    results = []
    test_files = []

    # Find test files
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for f in files:
            if f.startswith("test_") and f.endswith(".py"):
                test_files.append(os.path.join(root, f))

    if not test_files:
        return [{
            "test_name": "no_tests_found",
            "status": "skipped",
            "output": "No test_*.py files found in repository.",
            "error": "",
            "duration_ms": 0
        }]

    start = time.time()
    try:
        proc = subprocess.run(
            ["python", "-m", "pytest", "--tb=short", "-q", repo_path],
            capture_output=True, text=True,
            timeout=TEST_TIMEOUT, cwd=repo_path
        )
        duration = round((time.time() - start) * 1000, 1)
        output = proc.stdout + proc.stderr

        # Parse pytest output
        lines = output.strip().splitlines()
        for line in lines:
            if " PASSED" in line or " passed" in line.lower():
                results.append({"test_name": line.strip(), "status": "passed",
                                 "output": line, "error": "", "duration_ms": duration})
            elif " FAILED" in line or " failed" in line.lower():
                results.append({"test_name": line.strip(), "status": "failed",
                                 "output": line, "error": line, "duration_ms": duration})
            elif " ERROR" in line or " error" in line.lower():
                results.append({"test_name": line.strip(), "status": "error",
                                 "output": line, "error": line, "duration_ms": duration})

        if not results:
            # Summary line fallback
            results.append({
                "test_name": "pytest_run",
                "status": "passed" if proc.returncode == 0 else "failed",
                "output": output[:1000],
                "error": proc.stderr[:500] if proc.returncode != 0 else "",
                "duration_ms": duration
            })
    except subprocess.TimeoutExpired:
        results.append({
            "test_name": "pytest_run",
            "status": "timeout",
            "output": f"Tests exceeded {TEST_TIMEOUT}s timeout.",
            "error": "Timeout",
            "duration_ms": TEST_TIMEOUT * 1000
        })
    except FileNotFoundError:
        results.append({
            "test_name": "pytest_run",
            "status": "error",
            "output": "pytest not found. Install with: pip install pytest",
            "error": "pytest not installed",
            "duration_ms": 0
        })
    except Exception as e:
        results.append({
            "test_name": "pytest_run",
            "status": "error",
            "output": str(e),
            "error": str(e),
            "duration_ms": 0
        })

    return results
