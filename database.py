"""Backend: all database work for Smart Study Assistant (SQLite)."""
import hashlib
import hmac
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
DB_FILE = FOLDER / "study.db"


def run(sql, values=()):
    """Run one SQL query, save changes and return the rows."""
    with closing(sqlite3.connect(DB_FILE)) as connection:
        with connection:
            return connection.execute(sql, values).fetchall()


def init_db():
    run("""CREATE TABLE IF NOT EXISTS users (
        username TEXT PRIMARY KEY,
        salt TEXT NOT NULL,
        hash TEXT NOT NULL)""")
    columns = {row[1] for row in run("PRAGMA table_info(users)")}
    if "display_name" not in columns:
        run("ALTER TABLE users ADD COLUMN display_name TEXT NOT NULL DEFAULT ''")
    if "profile_photo" not in columns:
        run("ALTER TABLE users ADD COLUMN profile_photo BLOB")

    run("""CREATE TABLE IF NOT EXISTS materials (
        username TEXT PRIMARY KEY,
        file_name TEXT,
        content TEXT)""")
    run("""CREATE TABLE IF NOT EXISTS quiz_results (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT,
        score INTEGER,
        total INTEGER,
        taken_at TEXT DEFAULT (datetime('now', 'localtime')))""")

    # Copy old accounts from users.json so they can still log in
    old_file = FOLDER / "users.json"
    if old_file.exists():
        for name, record in json.loads(old_file.read_text("utf-8")).items():
            run("INSERT OR IGNORE INTO users (username, salt, hash) VALUES (?, ?, ?)",
                (name, record["salt"], record["hash"]))


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), 200_000
    ).hex()


def create_user(username, password):
    username = username.strip().lower()

    if len(username) < 3:
        return "Username must be at least 3 characters."
    if len(password) < 6:
        return "Password must be at least 6 characters."

    salt = os.urandom(16).hex()
    try:
        run("INSERT INTO users (username, salt, hash) VALUES (?, ?, ?)",
            (username, salt, hash_password(password, salt)))
    except sqlite3.IntegrityError:
        return "This username already exists."
    return None


def check_user(username, password):
    rows = run("SELECT salt, hash FROM users WHERE username = ?",
               (username.strip().lower(),))
    if not rows:
        return False
    salt, saved_hash = rows[0]
    return hmac.compare_digest(saved_hash, hash_password(password, salt))


def save_material(username, file_name, content):
    run("INSERT OR REPLACE INTO materials VALUES (?, ?, ?)",
        (username, file_name, content))


def load_material(username):
    rows = run("SELECT file_name, content FROM materials WHERE username = ?",
               (username,))
    return rows[0] if rows else ("", "")


def save_quiz(username, score, total):
    run("INSERT INTO quiz_results (username, score, total) VALUES (?, ?, ?)",
        (username, score, total))


def quiz_history(username):
    return run("""SELECT taken_at, score, total FROM quiz_results
                  WHERE username = ? ORDER BY id DESC""", (username,))


def get_profile(username):
    """Return the saved display name and optional image bytes."""
    rows = run("SELECT display_name, profile_photo FROM users WHERE username = ?",
               (username,))
    if not rows:
        return username.title(), None
    return rows[0][0] or username.title(), rows[0][1]


def update_profile(username, display_name, profile_photo=None):
    """Save profile text and, when supplied, a normalized avatar image."""
    if profile_photo is None:
        run("UPDATE users SET display_name = ? WHERE username = ?",
            (display_name.strip()[:40], username))
    else:
        run("UPDATE users SET display_name = ?, profile_photo = ? WHERE username = ?",
            (display_name.strip()[:40], sqlite3.Binary(profile_photo), username))
