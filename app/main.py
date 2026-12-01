import os, sqlite3, secrets, hashlib, hmac
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from .model_backend import AirLLMBackend

DB_PATH = os.getenv("MYAI_DB", "data/myai.sqlite3")
APP_PASSWORD = os.getenv("MYAI_PASSWORD", "")
app = FastAPI(title="MyAI")
backend = AirLLMBackend()
Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory="app/static"), name="static")

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS messages(
          id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL,
          content TEXT NOT NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS memory(
          id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT NOT NULL,
          created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(content, content='memory', content_rowid='id');
        CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(role, content, content='messages', content_rowid='id');
        CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
init_db()

def auth(request: Request):
    # HTTP Basic Auth; przeglądarka pokaże okno logowania.
    from fastapi.security import HTTPBasic, HTTPBasicCredentials
    from fastapi import Depends
    # Parsowanie nagłówka bezpiecznie: porównanie stałoczasowe hasła.
    header = request.headers.get("authorization", "")
    if not header.startswith("Basic "):
        raise HTTPException(401, "Zaloguj się", headers={"WWW-Authenticate": "Basic"})
    import base64
    try:
        user, password = base64.b64decode(header[6:]).decode().split(":", 1)
    except Exception:
        raise HTTPException(401, "Nieprawidłowe dane", headers={"WWW-Authenticate": "Basic"})
    good = hmac.compare_digest(user, "myai") and hmac.compare_digest(password, APP_PASSWORD)
    if not APP_PASSWORD or not good:
        raise HTTPException(401, "Nieprawidłowe dane", headers={"WWW-Authenticate": "Basic"})

@app.middleware("http")
async def protect(request: Request, call_next):
    if request.url.path == "/health":
        return await call_next(request)
    try:
        auth(request)
    except HTTPException as e:
        return JSONResponse({"detail": e.detail}, status_code=e.status_code,
                            headers=e.headers)
    return await call_next(request)

class ChatIn(BaseModel):
    message: str

def get_summary(c):
    row = c.execute("SELECT value FROM state WHERE key='summary'").fetchone()
    return row["value"] if row else ""

def retrieve_memories(c, query, limit=5):
    # FTS5 zapytanie z tokenami alfanumerycznymi; bezpieczne od błędów składni.
    terms = [x for x in query.split() if len(x) > 2][:8]
    if not terms:
        return ""
    match = " OR ".join('"' + t.replace('"', '') + '"' for t in terms)
    try:
        rows = c.execute(
            "SELECT content FROM memory_fts WHERE memory_fts MATCH ? LIMIT ?", (match, limit)
        ).fetchall()
        return "\n".join("- " + r["content"] for r in rows)
    except sqlite3.Error:
        return ""

@app.get("/health")
def health():
    return {"ok": True}

@app.get("/")
def index():
    return FileResponse("app/static/index.html")

@app.get("/api/history")
def history():
    with db() as c:
        rows = c.execute("SELECT id, role, content, created_at FROM messages ORDER BY id").fetchall()
        return [dict(r) for r in rows]

@app.post("/api/chat")
def chat(payload: ChatIn):
    message = payload.message.strip()
    if not message:
        raise HTTPException(400, "Wiadomość jest pusta")
    with db() as c:
        cur_user = c.execute("INSERT INTO messages(role,content) VALUES('user',?)", (message,))
        c.execute("INSERT INTO messages_fts(rowid,role,content) VALUES(?,?,?)",
                  (cur_user.lastrowid, "user", message))
        rows = c.execute("SELECT role,content FROM messages ORDER BY id DESC LIMIT 12").fetchall()
        msgs = [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]
        summary = get_summary(c)
        memories = retrieve_memories(c, message)
        # Dodatkowo przeszukaj dawne wiadomości, aby przywoływać kontekst sprzed wielu tygodni.
        terms = [x for x in message.split() if len(x) > 2][:8]
        if terms:
            match = " OR ".join('"' + t.replace('"', '') + '"' for t in terms)
            try:
                old = c.execute(
                    "SELECT role,content FROM messages_fts WHERE messages_fts MATCH ? ORDER BY rank LIMIT 8",
                    (match,)
                ).fetchall()
                old_text = "\\n".join(f"- {r['role']}: {r['content']}" for r in old)
                if old_text:
                    memories = (memories + "\\n" + "WYSZUKANE STARE WIADOMOŚCI:\\n" + old_text).strip()
            except sqlite3.Error:
                pass
        try:
            answer = backend.generate(msgs, memories, summary)
        except Exception as e:
            # Nie ukrywamy błędu modelu przed użytkownikiem.
            raise HTTPException(500, f"Błąd uruchomienia modelu: {type(e).__name__}: {e}")
        cur_assistant = c.execute("INSERT INTO messages(role,content) VALUES('assistant',?)", (answer,))
        c.execute("INSERT INTO messages_fts(rowid,role,content) VALUES(?,?,?)",
                  (cur_assistant.lastrowid, "assistant", answer))
        return {"answer": answer}

@app.get("/api/memories")
def memories():
    with db() as c:
        rows = c.execute("SELECT id,content,created_at FROM memory ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]

@app.post("/api/memories")
def add_memory(payload: ChatIn):
    content = payload.message.strip()
    if not content:
        raise HTTPException(400, "Pamięć jest pusta")
    with db() as c:
        cur = c.execute("INSERT INTO memory(content) VALUES(?)", (content,))
        c.execute("INSERT INTO memory_fts(rowid,content) VALUES(?,?)", (cur.lastrowid, content))
    return {"ok": True}

@app.delete("/api/memories/{memory_id}")
def delete_memory(memory_id: int):
    with db() as c:
        row = c.execute("SELECT content FROM memory WHERE id=?", (memory_id,)).fetchone()
        if row:
            c.execute("DELETE FROM memory_fts WHERE rowid=?", (memory_id,))
            c.execute("DELETE FROM memory WHERE id=?", (memory_id,))
    return {"ok": True}

@app.post("/api/summary")
def set_summary(payload: ChatIn):
    with db() as c:
        c.execute("INSERT INTO state(key,value) VALUES('summary',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (payload.message,))
    return {"ok": True}
