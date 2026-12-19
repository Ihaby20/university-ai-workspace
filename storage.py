import json
import sqlite3
import uuid
from datetime import datetime, timezone
import streamlit as st

SCHEMA = """
CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY, title TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS messages(id TEXT PRIMARY KEY, chat_id TEXT, role TEXT, content TEXT, files TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS preferences(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS memories(id TEXT PRIMARY KEY, content TEXT);
CREATE TABLE IF NOT EXISTS usage(id TEXT PRIMARY KEY, model TEXT, input INTEGER, output INTEGER, created TEXT);
"""
TABLES = {
    "chats": ("id", "title", "updated"),
    "messages": ("id", "chat_id", "role", "content", "files", "created"),
    "preferences": ("key", "value"),
    "memories": ("id", "content"),
    "usage": ("id", "model", "input", "output", "created"),
}

def now():
    return datetime.now(timezone.utc).isoformat()

def connect():
    if "workspace_db" not in st.session_state:
        conn = sqlite3.connect(":memory:", check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.executescript(SCHEMA)
        st.session_state.workspace_db = conn
    return st.session_state.workspace_db

def query(sql, params=()):
    with connect() as db:
        cursor = db.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()] if cursor.description else []

def uid():
    return str(uuid.uuid4())

def new_chat(title="New chat"):
    id = uid()
    query("INSERT INTO chats VALUES(?,?,?)", (id, title, now()))
    return id

def add_message(chat, role, content, files=None):
    query("INSERT INTO messages VALUES(?,?,?,?,?,?)", (uid(), chat, role, content, json.dumps(files or []), now()))
    query("UPDATE chats SET updated=? WHERE id=?", (now(), chat))

def pref(key, default=None):
    rows = query("SELECT value FROM preferences WHERE key=?", (key,))
    return json.loads(rows[0]["value"]) if rows else default

def save_pref(key, value):
    query("INSERT OR REPLACE INTO preferences VALUES(?,?)", (key, json.dumps(value)))

def delete_chat(id):
    query("DELETE FROM messages WHERE chat_id=?", (id,))
    query("DELETE FROM chats WHERE id=?", (id,))

def export_workspace():
    return json.dumps({"format": 1, "tables": {
        table: query("SELECT * FROM " + table) for table in TABLES
    }}, ensure_ascii=False).encode("utf-8")

def import_workspace(data):
    payload = json.loads(data)
    if payload.get("format") != 1 or not isinstance(payload.get("tables"), dict):
        raise ValueError("This is not a supported workspace backup.")
    with connect() as db:
        for table, columns in TABLES.items():
            rows = payload["tables"].get(table, [])
            if not isinstance(rows, list):
                raise ValueError("Invalid backup.")
            sql = "INSERT OR IGNORE INTO " + table + " (" + ",".join(columns) + ") VALUES (" + ",".join("?" for _ in columns) + ")"
            for row in rows:
                if not isinstance(row, dict) or not all(c in row for c in columns):
                    raise ValueError("Invalid backup row.")
                db.execute(sql, tuple(row[c] for c in columns))
