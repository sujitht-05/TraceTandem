"""
test_sample.py - Test cases for the sample app (some pass, some fail)
"""
import pytest

def test_addition():
    assert 1 + 1 == 2

def test_string_ops():
    name = "TraceTandem"
    assert name.upper() == "TRACETANDEM"
    assert name.lower() == "tracetandem"

def test_list_operations():
    data = [3, 1, 4, 1, 5, 9, 2, 6]
    assert sorted(data) == [1, 1, 2, 3, 4, 5, 6, 9]
    assert len(data) == 8

def test_dict_operations():
    config = {"host": "localhost", "port": 5432}
    assert "host" in config
    assert config["port"] == 5432

def test_mutable_default_bug():
    """This test demonstrates the mutable default argument bug."""
    # Simulating the bug
    def add_item(item, lst=[]):
        lst.append(item)
        return lst
    
    result1 = add_item("a")
    result2 = add_item("b")
    # Bug: result2 will be ["a", "b"] not ["b"]
    assert len(result2) == 2  # This passes but reveals the bug

def test_hash_function():
    """Test that password hashing produces consistent output."""
    import hashlib
    password = "testpass"
    h1 = hashlib.md5(password.encode()).hexdigest()
    h2 = hashlib.md5(password.encode()).hexdigest()
    assert h1 == h2  # Consistent, but MD5 is still insecure

def test_will_pass():
    """A simple passing test."""
    assert True

def test_basic_math():
    assert 10 / 2 == 5
    assert 7 % 3 == 1
    assert 2 ** 10 == 1024
