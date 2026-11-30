"""
sample_app.py - Intentionally vulnerable Flask web app for TraceTandem demo
Contains: SQL injection, hardcoded secrets, bare excepts, mutable defaults,
          insecure random, eval usage, unused imports, and more.
"""
import os, re, random, hashlib, sqlite3
import requests  # unused import - should be flagged

# Hardcoded credentials - SECURITY VULNERABILITY
DATABASE_URL = "sqlite:///users.db"
SECRET_KEY = "supersecretkey123"
API_TOKEN = "sk-prod-xK9mN2pQ8rT5vW3yZ1aB4cD7eF0gH"
ADMIN_PASSWORD = "admin123"

# Global mutable state
user_cache = []  # TODO: replace with proper caching

def get_db():
    return sqlite3.connect("users.db")

# SQL Injection vulnerability
def get_user_by_name(username):
    conn = get_db()
    # FIXME: This is insecure - use parameterized queries
    query = f"SELECT * FROM users WHERE username = '{username}'"
    result = conn.execute(query).fetchone()
    return result

# Mutable default argument bug
def add_to_history(item, history=[]):
    history.append(item)
    return history

# Bare except - catches everything including KeyboardInterrupt
def risky_operation(data):
    try:
        result = eval(data)  # Code injection via eval
        return result
    except:
        pass  # Silent failure - bad practice

# Weak hashing
def hash_password(password):
    return hashlib.md5(password.encode()).hexdigest()  # MD5 is broken

# Insecure random for token generation
def generate_token():
    return str(random.random())  # Not cryptographically secure

# String concatenation in a loop - performance issue
def build_report(items):
    result = ""
    for item in items:
        result += str(item) + ", "  # O(n^2) string building
    return result

# Path traversal vulnerability
def read_user_file(filename):
    base_dir = "/uploads"
    path = base_dir + "/" + filename  # No validation!
    with open(path, "r") as f:
        return f.read()

# Overly broad exception handling
def process_request(req_data):
    try:
        return json.loads(req_data)
    except Exception as e:
        print(f"Error: {e}")  # Logs but swallows
        return {}

# High cyclomatic complexity function
def validate_user(user, role, permissions, context, flags, options):
    if not user:
        return False
    if role == "admin":
        if "read" in permissions:
            if "write" in permissions:
                if context.get("active"):
                    if flags.get("verified"):
                        if options.get("allow"):
                            return True
                        elif options.get("override"):
                            return True
                        else:
                            return False
                    else:
                        return False
                else:
                    return False
            else:
                return False
        else:
            return False
    elif role == "user":
        if "read" in permissions:
            return True
        else:
            return False
    else:
        return False

# Debug mode in production
def start_server():
    from flask import Flask
    app = Flask(__name__)
    app.run(debug=True, host="0.0.0.0")  # Debug mode + all interfaces exposed

# Division without zero check
def calculate_rate(total, count):
    return total / count  # ZeroDivisionError if count == 0

# Shell injection risk
def run_command(user_input):
    import subprocess
    subprocess.run(f"echo {user_input}", shell=True)  # Shell injection!

class UserManager:
    def __init__(self):
        self.users = {}
        self.db = None

    def authenticate(self, username, password):
        # Timing attack vulnerable comparison
        stored = self.users.get(username, "")
        return stored == password  # Should use hmac.compare_digest

    def create_user(self, username, password, role="user", groups=[], tags={}):
        # Mutable default arguments!
        hashed = hash_password(password)
        self.users[username] = {"hash": hashed, "role": role, "groups": groups, "tags": tags}
        # XXX: Need to add email validation
        return True

    def get_user_data(self, user_id):
        # Path traversal risk
        filename = f"users/{user_id}.json"
        with open(filename) as f:
            return f.read()
