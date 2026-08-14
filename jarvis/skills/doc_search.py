import difflib
import os
import re
import sqlite3

from jarvis.core.logger import setup_logger
from jarvis.core.paths import app_base_dir

PROJECT_ROOT = app_base_dir()
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "file_index.db"

SKIP_DIRS = {
    "node_modules",
    ".git",
    "__pycache__",
    "$recycle.bin",
    "system volume information",
    "windows",
    "program files",
    "program files (x86)",
    "appdata",
    "temp",
    "$windows.~bt",
    "$windows.~ws",
    "recovery",
    "perflogs",
    "msocache",
}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY,
    path TEXT UNIQUE,
    filename TEXT,
    extension TEXT,
    modified_time REAL
)
"""

FTS_SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS files_fts USING fts5(
    filename,
    extension,
    tokenize = 'unicode61'
)
"""

UPSERT_SQL = """
INSERT INTO files (path, filename, extension, modified_time) VALUES (?, ?, ?, ?)
ON CONFLICT(path) DO UPDATE SET
    filename = excluded.filename,
    extension = excluded.extension,
    modified_time = excluded.modified_time
"""

FTS_SEARCH_SQL = """
SELECT f.path, f.filename, f.modified_time
FROM files f
JOIN files_fts ON files_fts.rowid = f.id
WHERE files_fts MATCH ?
ORDER BY bm25(files_fts)
LIMIT ?
"""

LIKE_SQL = """
SELECT path, filename, modified_time
FROM files
WHERE filename LIKE ? ESCAPE '\\'
ORDER BY modified_time DESC
LIMIT ?
"""

ALL_SQL = "SELECT path, filename, modified_time FROM files"

_logger = None


def _log():
    global _logger
    if _logger is None:
        _logger = setup_logger()
    return _logger


def _connect() -> sqlite3.Connection:
    """Open (creating if needed) the SQLite index and ensure both tables exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute(SCHEMA_SQL)
    try:
        conn.execute(FTS_SCHEMA)
    except sqlite3.OperationalError:
        # FTS5 not available in this SQLite build; searches fall back to LIKE.
        pass
    return conn


def _fts_insert(conn: sqlite3.Connection, fid: int, filename: str, extension: str) -> None:
    """Replace the FTS entry for file id `fid` with the given name/extension."""
    conn.execute("DELETE FROM files_fts WHERE rowid = ?", (fid,))
    conn.execute(
        "INSERT INTO files_fts(rowid, filename, extension) VALUES (?, ?, ?)",
        (fid, filename, extension),
    )


def _index_entry(
    conn: sqlite3.Connection, path: str, filename: str, extension: str, mtime: float
) -> None:
    """Upsert one path into both the files table and its FTS mirror."""
    conn.execute(UPSERT_SQL, (path, filename, extension, mtime))
    row = conn.execute("SELECT id FROM files WHERE path = ?", (path,)).fetchone()
    if row is None:
        return
    _fts_insert(conn, row[0], filename, extension)


def _index_folders(config) -> list[str]:
    """Expand the configured index folders, expanding 'This PC' to fixed drives."""
    raw = (
        config.get("index_folders")
        if isinstance(config, dict)
        else getattr(config, "index_folders", None)
    )
    if not raw:
        return []
    folders = []
    for folder in raw:
        folder = os.path.expanduser(str(folder)).replace("/", os.sep)
        if "This PC" in folder:
            folders.extend(_fixed_drives())
        elif os.path.isdir(folder):
            folders.append(folder)
    return folders


def index_folders(config) -> list[str]:
    """Return the list of concrete folders to index for the given config."""
    return _index_folders(config)


def _fixed_drives() -> list[str]:
    """Return the roots of local fixed drives C: through H: that exist."""
    drives = []
    for letter in "CDEFGH":
        root = f"{letter}:\\"
        if os.path.isdir(root):
            drives.append(root)
    return drives


def build_index(folders: list[str]) -> int:
    """Walk `folders` and rebuild the index, returning how many entries were added.

    Folders and files are both indexed (folders with extension "(dir)") so
    directory names are searchable too. System/ignore directories are skipped.
    """
    conn = _connect()
    try:
        count = 0
        for folder in [os.path.expanduser(str(f)) for f in folders]:
            if not os.path.isdir(folder):
                continue
            for root, dirs, files in os.walk(folder):
                dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]
                # Index the folders themselves so folder names are searchable.
                for dirname in dirs:
                    dir_path = os.path.join(root, dirname)
                    try:
                        mtime = os.stat(dir_path).st_mtime
                    except OSError:
                        mtime = 0.0
                    _index_entry(conn, dir_path, dirname, "(dir)", mtime)
                    count += 1
                for fname in files:
                    path = os.path.join(root, fname)
                    try:
                        mtime = os.stat(path).st_mtime
                    except OSError:
                        mtime = 0.0
                    _index_entry(
                        conn,
                        path,
                        fname,
                        os.path.splitext(fname)[1].lstrip("."),
                        mtime,
                    )
                    count += 1
        conn.commit()
        _log().info("Index build complete: %d entries.", count)
        return count
    finally:
        conn.close()


def _fts_match_query(query: str) -> str:
    """Build an FTS5 MATCH expression with per-term prefix matching."""
    terms = [
        re.sub(r"[^0-9A-Za-z_.-]", " ", t).strip()
        for t in query.split()
        if t.strip()
    ]
    terms = [t for t in terms if t]
    if not terms:
        return ""
    return " AND ".join(f"{t}*" for t in terms)


def search_docs(query: str, limit: int = 10) -> list[dict]:
    """Search the index for `query`, returning ranked result dicts.

    Uses FTS5 first for speed, then substring (LIKE) and finally fuzzy
    (difflib) matches for misspellings. Each result is a dict with keys
    path, filename, and modified_time. Returns [] when there is no index
    or nothing matches.
    """
    if not query or not DB_PATH.exists():
        return []
    conn = _connect()
    try:
        results = []

        match_q = _fts_match_query(query)
        if match_q:
            try:
                rows = conn.execute(FTS_SEARCH_SQL, (match_q, limit)).fetchall()
                results = [
                    {"path": r[0], "filename": r[1], "modified_time": r[2]}
                    for r in rows
                ]
            except sqlite3.OperationalError:
                results = []

        # Fallback: substring match (covers FTS misspelling / partial words).
        if len(results) < 3:
            escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            rows = conn.execute(
                LIKE_SQL, (f"%{escaped}%", limit * 5)
            ).fetchall()
            known = {r["path"] for r in results}
            for r in rows:
                if r[0] in known:
                    continue
                known.add(r[0])
                results.append({"path": r[0], "filename": r[1], "modified_time": r[2]})
            results = results[:limit]

        # Last-resort fuzzy match (typos).
        if len(results) < 3:
            all_rows = conn.execute(ALL_SQL).fetchall()
            matches = difflib.get_close_matches(
                query, [r[1] for r in all_rows], n=3, cutoff=0.6
            )
            known = {r["path"] for r in results}
            fuzzy = []
            for name in matches:
                for r in all_rows:
                    if r[1] == name and r[0] not in known:
                        fuzzy.append(
                            {
                                "path": r[0],
                                "filename": r[1],
                                "modified_time": r[2],
                            }
                        )
                        known.add(r[0])
                        break
            fuzzy.sort(key=lambda r: -r["modified_time"])
            results.extend(fuzzy)

        _log().info("Search %r returned %d result(s).", query, len(results))
        return results[:limit]
    finally:
        conn.close()


def _should_skip_path(path: str) -> bool:
    """Return True if any path component is in the skip list (case-insensitive)."""
    lowered = path.replace("/", os.sep).lower()
    parts = [p for p in lowered.split(os.sep) if p]
    for part in parts:
        if part in SKIP_DIRS:
            return True
    return False


def delete_path(path: str) -> None:
    """Remove a single path from both the files table and its FTS mirror."""
    conn = _connect()
    try:
        row = conn.execute("SELECT id FROM files WHERE path = ?", (path,)).fetchone()
        if row is None:
            return
        conn.execute("DELETE FROM files_fts WHERE rowid = ?", (row[0],))
        conn.execute("DELETE FROM files WHERE path = ?", (path,))
        conn.commit()
    finally:
        conn.close()


def open_doc(query: str) -> dict:
    """Open the best matching indexed file or folder for `query`.

    Prefers an exact filename match; otherwise opens the most recently
    modified best match. Returns a result dict with {"success": bool,
    "message": str} — failures are recoverable and never raise.
    """
    if not query or not DB_PATH.exists():
        return {"success": False, "message": "Nothing to open."}
    name = query.strip().lower()
    conn = _connect()
    try:
        rows = conn.execute(ALL_SQL).fetchall()
    finally:
        conn.close()

    if not rows:
        return {"success": False, "message": f"I couldn't find '{query}'."}

    exact = [r for r in rows if r[1].lower() == name]
    if exact:
        best = exact[0]
    else:
        matches = difflib.get_close_matches(name, [r[1] for r in rows], n=1, cutoff=0.6)
        if not matches:
            return {"success": False, "message": f"I couldn't find '{query}'."}
        best = next((r for r in rows if r[1] == matches[0]), None)
        if best is None:
            return {"success": False, "message": f"I couldn't find '{query}'."}

    try:
        os.startfile(best[0])
        _log().info("Opened indexed doc %r.", best[1])
        return {"success": True, "message": f"Opening {best[1]}."}
    except OSError as exc:
        _log().warning("Could not open %r: %s", best[1], exc)
        return {"success": False, "message": f"Couldn't open '{best[1]}': {exc}"}


def reindex(config) -> str:
    """Clear and rebuild the whole index from the configured folders.

    Returns a human-readable summary like "Indexed 500 files across 2 folders."
    """
    folders = _index_folders(config)
    conn = _connect()
    try:
        conn.execute("DELETE FROM files_fts")
        conn.execute("DELETE FROM files")
        conn.commit()
    finally:
        conn.close()
    count = build_index(folders)
    message = f"Indexed {count} files across {len(folders)} folders."
    _log().info("Reindex complete: %s", message)
    return message


if __name__ == "__main__":
    from jarvis.core.config_loader import load_config

    print(reindex(load_config()))
    for name in ("main", "config"):
        print(name, "->", [r["path"] for r in search_docs(name)])