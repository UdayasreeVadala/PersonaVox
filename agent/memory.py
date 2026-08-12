"""
Decision memory for Gatekeeper.

Every message that passes through the classifier gets logged along with what
the agent decided and (if escalated) what the owner decided. This is the
"it gets sharper over time" mechanism the pitch leans on — it's a real,
inspectable log, not a vague claim.
"""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass, asdict
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "gatekeeper.db"


SCHEMA = """
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    channel TEXT NOT NULL,
    sender TEXT,
    text TEXT,
    category TEXT,          -- routine | high_value | ignore
    reasoning TEXT,
    action TEXT,             -- auto_replied | escalated | logged_only
    owner_response TEXT,     -- null until owner replies, e.g. "approve" / "reject" / free text
    conversation_id TEXT
);
CREATE TABLE IF NOT EXISTS style_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    channel TEXT,
    sender TEXT,
    category TEXT,          -- what the message was classified as
    draft TEXT,             -- the reply we proposed (owner's voice)
    final TEXT,             -- what actually went out
    verdict TEXT            -- approved | edited
);
CREATE TABLE IF NOT EXISTS contacts (
    sender TEXT PRIMARY KEY,
    label TEXT NOT NULL,     -- close | warm | outer | noise
    updated_ts REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    channel TEXT,
    direction TEXT,          -- in | out
    sent_by TEXT,            -- agent | human
    preview TEXT,
    status TEXT              -- received | auto_replied | drafted | sent | edited | rejected | logged
);
CREATE TABLE IF NOT EXISTS unsent_drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    intent TEXT,
    draft TEXT,
    reason TEXT              -- canceled | draft_only | no_target
);
"""


@dataclass
class Decision:
    ts: float
    channel: str
    sender: str
    text: str
    category: str
    reasoning: str
    action: str
    conversation_id: str
    owner_response: str | None = None


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    for statement in SCHEMA.split(";"):
        statement = statement.strip()
        if statement:
            conn.execute(statement)
    # Migrate pre-PersonaVox contact labels to the circle names.
    conn.execute("UPDATE contacts SET label='close' WHERE label IN ('close_friend','friend')")
    conn.execute("UPDATE contacts SET label='warm' WHERE label IN ('acquaintance')")
    conn.execute("UPDATE contacts SET label='outer' WHERE label IN ('stranger')")
    return conn


def log_decision(d: Decision) -> int:
    conn = _connect()
    cur = conn.execute(
        """INSERT INTO decisions
           (ts, channel, sender, text, category, reasoning, action, owner_response, conversation_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (d.ts, d.channel, d.sender, d.text, d.category, d.reasoning, d.action,
         d.owner_response, d.conversation_id),
    )
    conn.commit()
    row_id = cur.lastrowid
    conn.close()
    return row_id


def record_owner_response(conversation_id: str, response: str) -> None:
    """Called when the owner replies on Telegram to an escalation, so we can
    close the loop on that decision."""
    conn = _connect()
    # SQLite doesn't support ORDER BY / LIMIT directly in UPDATE, so find the
    # target row id first, then update by id.
    row = conn.execute(
        """SELECT id FROM decisions
           WHERE conversation_id = ? AND owner_response IS NULL
           ORDER BY ts DESC LIMIT 1""",
        (conversation_id,),
    ).fetchone()
    if row is not None:
        conn.execute(
            "UPDATE decisions SET owner_response = ? WHERE id = ?",
            (response, row[0]),
        )
        conn.commit()
    conn.close()


def recent_pattern_summary(limit: int = 30) -> str:
    """Builds a short natural-language summary of recent owner decisions to
    inject into the classifier prompt, so the model's escalation threshold
    adapts over the run instead of staying static."""
    conn = _connect()
    rows = conn.execute(
        """SELECT sender, text, category, owner_response FROM decisions
           WHERE owner_response IS NOT NULL
           ORDER BY ts DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    conn.close()

    if not rows:
        return "No prior owner decisions yet — use judgment based on message content alone."

    approved = [r for r in rows if r[3] and "approve" in r[3].lower()]
    rejected = [r for r in rows if r[3] and "reject" in r[3].lower()]

    lines = [
        f"Owner has approved {len(approved)} and rejected/ignored {len(rejected)} "
        f"of the last {len(rows)} escalations.",
    ]
    if rejected:
        examples = "; ".join(f'"{r[1][:80]}"' for r in rejected[:3])
        lines.append(f"Recently rejected/ignored messages looked like: {examples}")
    if approved:
        examples = "; ".join(f'"{r[1][:80]}"' for r in approved[:3])
        lines.append(f"Recently approved (genuinely wanted) messages looked like: {examples}")

    return "\n".join(lines)


def all_decisions() -> list[dict]:
    conn = _connect()
    rows = conn.execute("SELECT * FROM decisions ORDER BY ts DESC").fetchall()
    cols = [c[0] for c in conn.execute("SELECT * FROM decisions LIMIT 0").description]
    conn.close()
    return [dict(zip(cols, r)) for r in rows]


def log_style_sample(channel: str, sender: str, category: str,
                     draft: str | None, final: str, verdict: str) -> None:
    """Records what we proposed in the owner's voice and what actually went
    out (verdict = "approved" when the draft was sent untouched, "edited"
    when the owner rewrote it). This table is the style-memory feedback loop:
    the classifier few-shots off these pairs, so the voice sharpens the more
    the owner uses it."""
    conn = _connect()
    conn.execute(
        """INSERT INTO style_samples (ts, channel, sender, category, draft, final, verdict)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (time.time(), channel, sender, category, draft, final, verdict),
    )
    conn.commit()
    conn.close()


def voice_summary(limit: int = 8) -> str:
    """Builds a few-shot style prompt from the owner's most recent real
    responses (draft we proposed -> what the owner actually sent), so the
    classifier's drafts sound like the owner instead of a generic bot."""
    conn = _connect()
    rows = conn.execute(
        """SELECT draft, final, verdict FROM style_samples
           WHERE final IS NOT NULL AND trim(final) != ''
           ORDER BY ts DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    conn.close()

    if not rows:
        return ("The owner hasn't approved any replies yet. Until they do, draft "
                "in their voice as best you can: warm, direct, natural — like a "
                "real person typing, not corporate copy. Short sentences, minimal "
                "formality.")

    lines = ["Style memory — the owner's recent real responses (what we drafted -> "
             "what the owner actually sent). Mirror this voice exactly:"]
    for i, (draft, final, verdict) in enumerate(rows, 1):
        marker = "sent as-is" if verdict == "approved" else "owner rewrote it"
        lines.append(f'{i}. draft: "{draft}" -> owner sent: "{final}" ({marker})')
    return "\n".join(lines)


def set_contact(sender: str, label: str) -> None:
    """Labels a sender: close_friend | acquaintance | stranger."""
    conn = _connect()
    conn.execute(
        "INSERT OR REPLACE INTO contacts (sender, label, updated_ts) VALUES (?, ?, ?)",
        (sender, label, time.time()),
    )
    conn.commit()
    conn.close()


def get_contact_label(sender: str) -> str:
    """Returns the stored label, or "unknown" if the sender isn't labeled."""
    if not sender:
        return "unknown"
    conn = _connect()
    row = conn.execute(
        "SELECT label FROM contacts WHERE sender = ?", (sender,),
    ).fetchone()
    conn.close()
    return row[0] if row else "unknown"


def list_contacts() -> list[dict]:
    conn = _connect()
    rows = conn.execute(
        "SELECT sender, label, updated_ts FROM contacts ORDER BY updated_ts DESC",
    ).fetchall()
    conn.close()
    return [{"sender": r[0], "label": r[1], "ts": r[2]} for r in rows]


def find_sender(partial: str) -> str | None:
    """Resolves a fuzzy name from the owner (e.g. "alice") to a stored sender
    label, checking labeled contacts first, then every sender ever seen."""
    conn = _connect()
    pattern = f"%{partial}%"
    row = conn.execute(
        "SELECT sender FROM contacts WHERE sender LIKE ? COLLATE NOCASE LIMIT 1",
        (pattern,),
    ).fetchone()
    if row is None:
        row = conn.execute(
            """SELECT sender FROM decisions
               WHERE sender IS NOT NULL AND sender LIKE ? COLLATE NOCASE
               ORDER BY ts DESC LIMIT 1""",
            (pattern,),
        ).fetchone()
    conn.close()
    return row[0] if row else None


def all_style_samples() -> list[dict]:
    conn = _connect()
    rows = conn.execute("SELECT * FROM style_samples ORDER BY ts DESC").fetchall()
    cols = [c[0] for c in conn.execute("SELECT * FROM style_samples LIMIT 0").description]
    conn.close()
    return [dict(zip(cols, r)) for r in rows]


def set_setting(key: str, value: str) -> None:
    conn = _connect()
    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
        (key, value),
    )
    conn.commit()
    conn.close()


def get_setting(key: str, default: str | None = None) -> str | None:
    conn = _connect()
    row = conn.execute(
        "SELECT value FROM settings WHERE key = ?", (key,),
    ).fetchone()
    conn.close()
    return row[0] if row else default


def consent_granted() -> bool:
    return (get_setting("consent", "false") or "false").lower() == "true"


def grant_consent() -> None:
    set_setting("consent", "true")


def get_mode() -> str:
    """normal | draft_only | disabled. In draft_only and disabled nothing is
    ever sent; disabled additionally suppresses escalations entirely."""
    return get_setting("mode", "normal") or "normal"


def set_mode(mode: str) -> None:
    set_setting("mode", mode)


def log_activity(channel: str | None, direction: str, sent_by: str,
                 preview: str, status: str) -> None:
    conn = _connect()
    conn.execute(
        """INSERT INTO activity (ts, channel, direction, sent_by, preview, status)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (time.time(), channel, direction, sent_by, preview[:120], status),
    )
    conn.commit()
    conn.close()


def recent_activity(limit: int = 10) -> list[dict]:
    conn = _connect()
    rows = conn.execute(
        "SELECT * FROM activity ORDER BY ts DESC LIMIT ?", (limit,),
    ).fetchall()
    cols = [c[0] for c in conn.execute("SELECT * FROM activity LIMIT 0").description]
    conn.close()
    return [dict(zip(cols, r)) for r in rows]


def record_unsent_draft(intent: str | None, draft: str | None, reason: str) -> None:
    conn = _connect()
    conn.execute(
        """INSERT INTO unsent_drafts (ts, intent, draft, reason) VALUES (?, ?, ?, ?)""",
        (time.time(), intent, draft, reason),
    )
    conn.commit()
    conn.close()


def unsent_drafts() -> list[dict]:
    conn = _connect()
    rows = conn.execute(
        "SELECT * FROM unsent_drafts ORDER BY ts DESC", (),
    ).fetchall()
    cols = [c[0] for c in conn.execute("SELECT * FROM unsent_drafts LIMIT 0").description]
    conn.close()
    return [dict(zip(cols, r)) for r in rows]


def wipe_style() -> None:
    """Erases all learned style data (the 'wipe learned style' control)."""
    conn = _connect()
    conn.execute("DELETE FROM style_samples")
    conn.commit()
    conn.close()


def forget_contact(name: str) -> str | None:
    """Removes a person entirely: label, decision history, and style samples.
    Returns the resolved sender label, or None if no match was found."""
    sender = find_sender(name)
    if sender is None:
        return None
    conn = _connect()
    conn.execute("DELETE FROM contacts WHERE sender = ?", (sender,))
    conn.execute("DELETE FROM decisions WHERE sender = ?", (sender,))
    conn.execute("DELETE FROM style_samples WHERE sender = ?", (sender,))
    conn.commit()
    conn.close()
    return sender
