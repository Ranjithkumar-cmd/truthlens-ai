import hashlib
import json
import os
import secrets
import uuid
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
USERS_FILE = os.path.join(DATA_DIR, "users.json")
HISTORY_FILE = os.path.join(DATA_DIR, "chat_history.json")


def _ensure_storage():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(USERS_FILE):
        _atomic_write(USERS_FILE, {})
    if not os.path.exists(HISTORY_FILE):
        _atomic_write(HISTORY_FILE, {})


def _read_json(filepath):
    _ensure_storage()
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _atomic_write(filepath, data):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    tmp_path = filepath + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp_path, filepath)


def _hash_password(password, salt=None):
    if salt is None:
        salt = secrets.token_hex(16)
    pwd_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100000
    ).hex()
    return salt, pwd_hash


# ==========================================
# USER AUTHENTICATION (users.json)
# ==========================================
def register_user(username, password, full_name=""):
    uname = username.strip().lower()
    if len(uname) < 3 or " " in uname:
        return False, "Username must be at least 3 characters with no spaces."
    if len(password) < 4:
        return False, "Password must be at least 4 characters."

    users = _read_json(USERS_FILE)
    if uname in users:
        return False, "Username already exists. Please sign in."

    salt, pwd_hash = _hash_password(password)
    users[uname] = {
        "username": uname,
        "full_name": full_name.strip() or username.strip(),
        "salt": salt,
        "password_hash": pwd_hash,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    _atomic_write(USERS_FILE, users)
    return True, "Account created successfully!"


def authenticate_user(username, password):
    uname = username.strip().lower()
    users = _read_json(USERS_FILE)
    record = users.get(uname)
    if not record:
        return False, None, "Account not found. Please create an account first."

    _, candidate_hash = _hash_password(password, salt=record.get("salt", ""))
    if secrets.compare_digest(candidate_hash, record.get("password_hash", "")):
        return True, record, "Login successful!"
    return False, None, "Incorrect password. Please try again."


# ==========================================
# CHAT HISTORY PERSISTENCE (chat_history.json)
# ==========================================
def get_user_sessions(username):
    """Returns all saved chat sessions for a user, sorted newest first."""
    uname = username.strip().lower()
    all_history = _read_json(HISTORY_FILE)
    user_sessions = all_history.get(uname, {})
    session_list = list(user_sessions.values())
    session_list.sort(key=lambda s: s.get("updated_at", ""), reverse=True)
    return session_list


def get_session_messages(username, session_id):
    uname = username.strip().lower()
    all_history = _read_json(HISTORY_FILE)
    session = all_history.get(uname, {}).get(session_id)
    if not session:
        return []
    return session.get("messages", [])


def save_session(username, session_id, title, messages):
    """Creates or updates a chat session in chat_history.json."""
    uname = username.strip().lower()
    all_history = _read_json(HISTORY_FILE)
    if uname not in all_history:
        all_history[uname] = {}

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if not session_id:
        session_id = uuid.uuid4().hex[:10]

    existing = all_history[uname].get(session_id)
    clean_title = (title or "New Chat").strip().replace("\n", " ")[:48]
    if len((title or "").strip()) > 48:
        clean_title += "..."

    all_history[uname][session_id] = {
        "session_id": session_id,
        "title": existing["title"] if existing else clean_title,
        "created_at": existing["created_at"] if existing else now_str,
        "updated_at": now_str,
        "messages": messages
    }
    _atomic_write(HISTORY_FILE, all_history)
    return session_id


def delete_session(username, session_id):
    uname = username.strip().lower()
    all_history = _read_json(HISTORY_FILE)
    if uname in all_history and session_id in all_history[uname]:
        del all_history[uname][session_id]
        _atomic_write(HISTORY_FILE, all_history)