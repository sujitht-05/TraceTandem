"""
utils.py - Utility module for sample app
Contains additional code issues for demonstration
"""
import os, sys, json, time, hashlib, random

# Hardcoded secret in utility module
DB_PASSWORD = "prod_db_pass_2024"
ENCRYPTION_KEY = "aes-key-hardcoded-value"

# Unused function
def deprecated_function():
    # This function is never called
    pass

# Insecure deserialization
def load_config(config_str):
    import pickle
    # DANGER: pickle.loads on untrusted data allows code execution
    return pickle.loads(config_str.encode())

# Unbounded loop
def wait_for_response():
    while True:  # No timeout or break condition visible here
        response = check_server()
        if response:
            return response

def check_server():
    # Simulated check
    return random.choice([True, False, None])

# Large function doing too much
def process_everything(data, config, user, options, context, logger, db, cache, api, validator):
    # Too many parameters - should be refactored
    if not data:
        return None
    
    result = []
    for item in data:
        try:
            validated = validator.validate(item)
            if validated:
                cached = cache.get(item["id"])
                if not cached:
                    db_result = db.query(f"SELECT * FROM items WHERE id = {item['id']}")  # SQL Injection
                    cache.set(item["id"], db_result)
                    result.append(db_result)
                else:
                    result.append(cached)
        except:  # bare except
            logger.error("Failed")
    
    report = ""
    for r in result:
        report += str(r) + "\n"  # String concat in loop
    
    api.send(report)
    return result

# MD5 for file integrity (weak)
def check_file_integrity(filepath):
    with open(filepath, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()

# Global mutable
_global_state = []

def add_global(item):
    _global_state.append(item)
    return _global_state

# No input validation
def execute_query(query_string):
    conn = sqlite3.connect("app.db")
    return conn.execute(query_string)  # Direct query execution without sanitization
