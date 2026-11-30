# TraceTandem

**Autonomous AI Developer Workflow, Debugging and Code Verification Agent**

> *Detect. Diagnose. Repair. Verify.*

---

## 🧩 Problem Statement

Modern software teams spend 30–50% of engineering time on debugging, code reviews, and security analysis. Manual review is slow, inconsistent, and unable to scale. Junior developers lack mentorship to identify subtle bugs and security vulnerabilities. Existing tools provide static analysis without explanation, context, or autonomous repair.

## 💡 Proposed Solution

TraceTandem is a **working agentic AI platform** that orchestrates four specialised AI agents to autonomously scan, analyse, explain, fix, and test your codebase — with full developer control and a kill switch.

---

## ✨ Features

| Feature | Description |
|---|---|
| 🔍 Repository Scanner | Upload ZIP or individual files; detect languages, stats, duplicates |
| 🐛 Bug Detection Agent | Mutable defaults, bare excepts, division by zero, TODO items |
| 🛡️ Security Agent | SQL injection, hardcoded credentials, eval/exec, shell injection, weak hashes |
| ⚡ Performance Agent | Loop inefficiencies, string concatenation, global variable access |
| ✨ Code Quality Agent | Long lines, complex functions, missing docstrings, large files |
| 🧠 Root Cause Explorer | Explains *why* each issue occurs and its consequences |
| 🔧 Fix Generator | Side-by-side original vs. suggested code with explanation |
| ✅ Safe Repair Mode | Human approval required before any file modification |
| 🧪 Autonomous Test Agent | Runs pytest in isolated subprocess with timeout |
| 📊 Risk Intelligence | Composite score (LOW/MEDIUM/HIGH/CRITICAL) with radar chart |
| 🗂️ Workflow Timeline | Real-time SSE-driven progress for all 8 agent stages |
| 📋 Report Generator | Downloadable JSON report with all findings, fixes, and test results |
| 🛑 Emergency Stop | Kill switch with reason logging; preserves existing analysis |
| 🧰 Repair Evidence Cards | Per-fix: problem, correction, reason, test, verification, decision |
| 🧠 Decision Memory | Per-session history of approved/rejected fixes |
| 🔥 Code Heatmap | Visual file-level issue concentration map |
| 🕷️ Bug Impact Mapper | Shows cross-file impact of detected bugs |

---

## 🏗️ Technology Stack

| Layer | Technology |
|---|---|
| Frontend | HTML5, CSS3 (custom dark theme), JavaScript (ES2020+) |
| UI Framework | Bootstrap 5.3 |
| Charts | Chart.js 4 (doughnut, bar, radar, gauge) |
| Backend | Python 3.10+, Flask 3 |
| AI | OpenAI GPT-4o-mini / Google Gemini 1.5 Flash (optional) |
| Fallback | Rule-based AST + regex analysis (no API key needed) |
| Code Analysis | Python AST, regex security patterns, cyclomatic complexity |
| Database | SQLite (5 tables: sessions, findings, fixes, tests, audit) |
| Test Runner | subprocess + pytest with 30s timeout |

---

## 🗂️ Project Structure

```
TraceTandem/
├── app.py           # Flask API: upload, analyze, approve, stop, report
├── agent.py         # Multi-agent orchestrator, LLM client, fix/report generators
├── analyzer.py      # Static analysis: AST, security, performance, quality, test runner
├── database.py      # SQLite: sessions, findings, fixes, tests, audit logs
├── templates/
│   └── index.html   # 10-section SPA dashboard
├── static/
│   ├── style.css    # Dark theme, glassmorphism, animations, heatmap
│   └── script.js    # SSE client, charts, timeline, fix approval
├── sample_repo/     # Demo vulnerable Python app for instant testing
│   ├── sample_app.py
│   ├── utils.py
│   └── test_sample.py
├── uploads/         # Session-scoped repo uploads (auto-created)
├── requirements.txt
├── .env.example
└── README.md
```

---

## 🚀 Installation

### Prerequisites
- Python 3.10 or higher
- pip

### Steps

```bash
# 1. Navigate to the project directory
cd TraceTandem

# 2. Create and activate a virtual environment
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Linux/Mac

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment (optional - works without API key)
copy .env.example .env
# Edit .env to add OPENAI_API_KEY or GEMINI_API_KEY (optional)

# 5. Run the application
python app.py
```

### Optional: Install pytest for test execution
```bash
pip install pytest
```

### Optional: LLM Integration
```bash
# For OpenAI GPT-4o-mini
pip install openai
# Add OPENAI_API_KEY=sk-... to .env

# For Google Gemini
pip install google-generativeai
# Add GEMINI_API_KEY=AIza... to .env
```

---

## ▶️ Running the Application

```bash
python app.py
```

Open your browser at: **http://localhost:5000**

### Quick Demo (No API Key Required)
1. Click **"Try Sample Demo"** on the overview page
2. The agent automatically loads the vulnerable sample repository
3. Watch the **Workflow Timeline** for real-time progress
4. Navigate to each section to review findings, fixes, and risk score

### Upload Your Own Code
1. Go to **Repository Scanner**
2. Drag & drop files or a ZIP archive
3. Click **Start Analysis**
4. Review findings across all 10 dashboard sections

---

## 🔐 Security Design

- **Path traversal prevention**: ZIP extraction validates all paths
- **Upload size limit**: 32MB maximum
- **No auto-execution**: Uploaded code is never executed automatically
- **API key safety**: Keys stored in .env, never exposed to frontend
- **Test isolation**: pytest runs in subprocess with 30-second timeout
- **Kill switch**: Emergency stop halts agents and logs the reason
- **Audit log**: Every agent action is recorded in SQLite
- **Safe Repair Mode**: Developer approval required for every fix

---

## 📊 Agent Workflow

```
Upload Repository
       ↓
Repository Scan (language detection, stats, duplicates)
       ↓
Multi-Agent Analysis (Bug | Security | Performance | Quality)
       ↓
Issues Identified & Catalogued
       ↓
Root Cause Intelligence (LLM or rule-based explanation)
       ↓
Risk Score Calculated (0-100, LOW/MEDIUM/HIGH/CRITICAL)
       ↓
Fix Recommendations Generated (side-by-side diffs)
       ↓
Developer Review & Approval (Safe Repair Mode)
       ↓
Tests Executed (pytest with timeout)
       ↓
Final Verification & Report Generation
```

---

## 📸 Dashboard Sections

| # | Section | Purpose |
|---|---|---|
| 1 | Overview | Key metrics, charts, quick actions |
| 2 | Repository Scanner | Upload UI, language breakdown, file stats |
| 3 | AI Code Review | Bug/performance/quality findings with filters |
| 4 | Security Analysis | Security-specific findings with severity |
| 5 | Root Cause Explorer | Why each issue occurs, consequences, priority |
| 6 | Fix Recommendations | Approve/reject fixes, Decision Memory |
| 7 | Test Center | Test run results, regression detection |
| 8 | Risk Intelligence | Risk gauge, radar chart, file heatmap |
| 9 | Workflow Timeline | Real-time agent execution timeline |
| 10 | Reports & History | Download reports, Evidence Cards, session history |

---

## 🔮 Future Enhancements

- [ ] Git repository integration (clone and analyse directly)
- [ ] GitHub/GitLab pull request review bot
- [ ] Multi-language AST analysis (tree-sitter integration)
- [ ] AI-powered auto-fix application with git commit
- [ ] Team collaboration with shared sessions
- [ ] CI/CD pipeline integration (GitHub Actions, Jenkins)
- [ ] Custom rule creation interface
- [ ] Incremental analysis (only changed files)
- [ ] Email/Slack notifications for critical findings
- [ ] SARIF report export for GitHub Security tab

---

## 📄 License

MIT License — Free to use, modify, and distribute.

---

*Built with ❤️ for the developer community.*
