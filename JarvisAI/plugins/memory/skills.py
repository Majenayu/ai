"""Section 1 skills for personal memory, contacts, password launcher, and encrypted vault."""

import base64
from datetime import date
import json
import os
import sqlite3
from contextlib import contextmanager
import shutil
import subprocess
import time
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from sunday.plugins import PluginContext, PluginResult, skill


_PASSWORD_MANAGER_ALLOWLIST = {
    "keepassxc": ["KeePassXC.exe"],
    "bitwarden": ["Bitwarden.exe"],
    "1password": ["1Password.exe"],
}
_PASSWORD_MANAGER_KNOWN_PATHS = {
    "keepassxc": [
        r"C:\Program Files\KeePassXC\KeePassXC.exe",
        r"C:\Program Files (x86)\KeePassXC\KeePassXC.exe",
    ],
    "bitwarden": [r"C:\Program Files\Bitwarden\Bitwarden.exe"],
    "1password": [r"C:\Program Files\1Password\app\8\1Password.exe"],
}
_PASSWORD_MANAGER_DISPLAY = {"keepassxc": "KeePassXC", "bitwarden": "Bitwarden", "1password": "1Password"}


def _password_manager_allowlist() -> dict:
    """Allowlist, extendable via SUNDAY_PASSWORD_MANAGERS JSON env, e.g.
    {"keepassxc": ["D:\\Tools\\KeePassXC.exe"]}. Values must be exe paths/names."""
    allow = {k: list(v) for k, v in _PASSWORD_MANAGER_ALLOWLIST.items()}
    raw = os.environ.get("SUNDAY_PASSWORD_MANAGERS", "").strip()
    if raw:
        try:
            extra = json.loads(raw)
        except json.JSONDecodeError:
            extra = {}
        if isinstance(extra, dict):
            for key, value in extra.items():
                if isinstance(key, str) and isinstance(value, list) and all(isinstance(x, str) for x in value):
                    allow[key.casefold()] = value
    return allow


def _find_password_manager(manager: str) -> str | None:
    for candidate in _PASSWORD_MANAGER_KNOWN_PATHS.get(manager, []):
        if os.path.isfile(candidate):
            return candidate
    for candidate in _password_manager_allowlist().get(manager, []):
        found = shutil.which(candidate) or (candidate if os.path.isfile(candidate) else None)
        if found:
            return found
    return None


@contextmanager
def _db_connect(ctx: PluginContext):
    path = ctx.profile_storage_path("memory.db")
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE IF NOT EXISTS birthdays (name_key TEXT PRIMARY KEY, name TEXT NOT NULL, date_str TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'birthday')"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS contacts (name_key TEXT PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '')"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS relationships (person_key TEXT PRIMARY KEY, person TEXT NOT NULL, relation TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS facts (fact_key TEXT PRIMARY KEY, label TEXT NOT NULL, value TEXT NOT NULL, updated_at REAL NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS item_locations (item_key TEXT PRIMARY KEY, item TEXT NOT NULL, location TEXT NOT NULL, updated_at REAL NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS documents (doc_key TEXT PRIMARY KEY, doc_name TEXT NOT NULL, expiry_date TEXT NOT NULL, lead_days INTEGER NOT NULL DEFAULT 30)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS vault (doc_key TEXT PRIMARY KEY, doc_name TEXT NOT NULL, salt_b64 TEXT NOT NULL, ciphertext TEXT NOT NULL, updated_at REAL NOT NULL)"
    )
    conn.commit()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _derive_fernet(passphrase: str, salt: bytes) -> Fernet:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=200_000,
    )
    key = base64.urlsafe_b64encode(kdf.derive(passphrase.encode("utf-8")))
    return Fernet(key)


@skill(
    ability_id="0036",
    name="birthday_keeper",
    description="Remembers birthdays and anniversaries.",
    triggers=["check upcoming birthdays"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["add", "list", "upcoming"]},
            "name": {"type": "string", "minLength": 1, "maxLength": 120},
            "date_str": {"type": "string", "minLength": 5, "maxLength": 10},
            "kind": {"type": "string", "enum": ["birthday", "anniversary"]},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def birthday_keeper(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    with _db_connect(ctx) as conn:
        if action == "add":
            name = params.get("name", "").strip()
            date_str = params.get("date_str", "").strip()
            kind = params.get("kind", "birthday")
            if not name or not date_str:
                return PluginResult(False, "Please provide both name and date.", "Missing fields.")
            conn.execute(
                "INSERT OR REPLACE INTO birthdays (name_key, name, date_str, kind) VALUES (?, ?, ?, ?)",
                (name.casefold(), name, date_str, kind),
            )
            return PluginResult(True, f"Saved {name}'s {kind} on {date_str}.", f"Saved {name} ({date_str}).")
        rows = [dict(r) for r in conn.execute("SELECT name, date_str, kind FROM birthdays ORDER BY name ASC").fetchall()]
    if not rows:
        return PluginResult(True, "No birthdays or anniversaries saved yet.", "None saved.", {"entries": []})
    summary = "; ".join(f"{r['name']} ({r['kind']}: {r['date_str']})" for r in rows)
    return PluginResult(True, f"Saved dates: {summary}.", summary, {"entries": rows})


@skill(
    ability_id="0037",
    name="gift_advisor",
    description="Suggests gifts based on what someone likes.",
    triggers=["suggest a gift for Alex"],
    parameters={
        "type": "object",
        "properties": {
            "person": {"type": "string", "minLength": 1, "maxLength": 120},
            "interests": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 80}, "maxItems": 20},
            "budget": {"type": "number", "minimum": 0, "maximum": 100000},
        },
        "required": ["person"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def gift_advisor(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    person = params["person"].strip()
    interests = [i.strip() for i in params.get("interests", []) if i.strip()]
    with _db_connect(ctx) as conn:
        row = conn.execute("SELECT note FROM contacts WHERE name_key=?", (person.casefold(),)).fetchone()
        if row and row["note"] and not interests:
            interests = [row["note"]]
    if not interests:
        ideas = ["Personalized notebook", "Artisan coffee or tea sampler", "Cozy throw blanket"]
    else:
        ideas = [f"Quality gear or book related to {interest}" for interest in interests[:4]]
    budget = params.get("budget")
    budget_text = f" within a {budget:.0f} budget" if budget else ""
    text = "; ".join(ideas)
    speech = f"Gift ideas for {person}{budget_text}: {text}."
    return PluginResult(True, speech, speech, {"person": person, "ideas": ideas})


@skill(
    ability_id="0038",
    name="manage_contacts",
    description="Stores contacts and details by voice.",
    triggers=["list my contacts"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["save", "find", "list"]},
            "name": {"type": "string", "minLength": 1, "maxLength": 120},
            "phone": {"type": "string", "minLength": 3, "maxLength": 40},
            "email": {"type": "string", "minLength": 3, "maxLength": 200},
            "note": {"type": "string", "minLength": 1, "maxLength": 300},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def manage_contacts(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    with _db_connect(ctx) as conn:
        if action == "save":
            name = params.get("name", "").strip()
            if not name:
                return PluginResult(False, "Please provide a contact name.", "Missing name.")
            conn.execute(
                "INSERT OR REPLACE INTO contacts (name_key, name, phone, email, note) VALUES (?, ?, ?, ?, ?)",
                (name.casefold(), name, params.get("phone", ""), params.get("email", ""), params.get("note", "")),
            )
            return PluginResult(True, f"Saved contact {name}.", f"Saved {name}.")
        if action == "find":
            name = params.get("name", "").strip().casefold()
            row = conn.execute("SELECT name, phone, email, note FROM contacts WHERE name_key=?", (name,)).fetchone()
            if row is None:
                return PluginResult(False, f"No contact named {params.get('name', '')}.", "Contact not found.")
            info = dict(row)
            parts = [p for p in (info["phone"], info["email"], info["note"]) if p]
            text = f"{info['name']}: {', '.join(parts) if parts else 'no details'}"
            return PluginResult(True, text, text, {"contact": info})
        rows = [dict(r) for r in conn.execute("SELECT name, phone, email FROM contacts ORDER BY name ASC").fetchall()]
    if not rows:
        return PluginResult(True, "You have no saved contacts.", "No contacts.", {"contacts": []})
    text = ", ".join(r["name"] for r in rows)
    return PluginResult(True, f"Contacts: {text}.", text, {"contacts": rows})


@skill(
    ability_id="0039",
    name="relationship_memory",
    description="Remembers how you know each person.",
    triggers=["how do I know Sam"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["save", "recall"]},
            "person": {"type": "string", "minLength": 1, "maxLength": 120},
            "relation": {"type": "string", "minLength": 1, "maxLength": 300},
        },
        "required": ["action", "person"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def relationship_memory(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    person = params["person"].strip()
    key = person.casefold()
    with _db_connect(ctx) as conn:
        if params["action"] == "save":
            relation = params.get("relation", "").strip()
            if not relation:
                return PluginResult(False, "Please tell me how you know this person.", "Missing relation.")
            conn.execute("INSERT OR REPLACE INTO relationships (person_key, person, relation) VALUES (?, ?, ?)", (key, person, relation))
            return PluginResult(True, f"Remembered how you know {person}: {relation}.", f"{person}: {relation}.")
        row = conn.execute("SELECT person, relation FROM relationships WHERE person_key=?", (key,)).fetchone()
    if row is None:
        return PluginResult(False, f"I don't have a relationship note for {person}.", "Not found.")
    speech = f"You know {row['person']}: {row['relation']}."
    return PluginResult(True, speech, speech, {"person": row["person"], "relation": row["relation"]})


@skill(
    ability_id="0040",
    name="fact_memory",
    description="Remembers facts you ask it to remember.",
    triggers=["list my remembered facts"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["save", "recall", "list"]},
            "key": {"type": "string", "minLength": 1, "maxLength": 120},
            "value": {"type": "string", "minLength": 1, "maxLength": 1000},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def fact_memory(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    with _db_connect(ctx) as conn:
        if action == "save":
            key = params.get("key", "").strip()
            val = params.get("value", "").strip()
            if not key or not val:
                return PluginResult(False, "Please specify both fact name and value.", "Missing fact.")
            conn.execute("INSERT OR REPLACE INTO facts (fact_key, label, value, updated_at) VALUES (?, ?, ?, ?)", (key.casefold(), key, val, time.time()))
            return PluginResult(True, f"I'll remember that {key} is {val}.", f"Saved {key}.")
        if action == "recall":
            key = params.get("key", "").strip()
            row = conn.execute("SELECT label, value FROM facts WHERE fact_key=?", (key.casefold(),)).fetchone()
            if row is None:
                return PluginResult(False, f"I have nothing stored for {key}.", "Not found.")
            return PluginResult(True, f"{row['label']}: {row['value']}.", f"{row['label']}: {row['value']}.", {"value": row["value"]})
        rows = [dict(r) for r in conn.execute("SELECT label, value FROM facts ORDER BY updated_at DESC").fetchall()]
    if not rows:
        return PluginResult(True, "No remembered facts stored yet.", "No facts.", {"facts": []})
    text = "; ".join(f"{r['label']}: {r['value']}" for r in rows)
    return PluginResult(True, f"Remembered facts: {text}.", text, {"facts": rows})


@skill(
    ability_id="0041",
    name="forget_memory",
    description="Forgets a fact when you tell it to.",
    triggers=["forget my locker code"],
    parameters={
        "type": "object",
        "properties": {
            "key": {"type": "string", "minLength": 1, "maxLength": 120},
            "kind": {"type": "string", "enum": ["fact", "item_location", "any"]},
        },
        "required": ["key"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def forget_memory(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    key = params["key"].strip().casefold()
    kind = params.get("kind", "any")
    removed = 0
    with _db_connect(ctx) as conn:
        if kind in {"fact", "any"}:
            removed += conn.execute("DELETE FROM facts WHERE fact_key=?", (key,)).rowcount
        if kind in {"item_location", "any"}:
            removed += conn.execute("DELETE FROM item_locations WHERE item_key=?", (key,)).rowcount
    if removed == 0:
        return PluginResult(False, f"Nothing named '{params['key']}' was found to forget.", "Not found.")
    return PluginResult(True, f"Forgot '{params['key']}'.", f"Forgot {params['key']}.")


@skill(
    ability_id="0042",
    name="item_location_memory",
    description="Recalls where you left an item you mentioned.",
    triggers=["where did I put my keys"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["save", "recall"]},
            "item": {"type": "string", "minLength": 1, "maxLength": 120},
            "location": {"type": "string", "minLength": 1, "maxLength": 200},
        },
        "required": ["action", "item"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def item_location_memory(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    item = params["item"].strip()
    key = item.casefold()
    with _db_connect(ctx) as conn:
        if params["action"] == "save":
            loc = params.get("location", "").strip()
            if not loc:
                return PluginResult(False, "Please tell me where you left it.", "Missing location.")
            conn.execute("INSERT OR REPLACE INTO item_locations (item_key, item, location, updated_at) VALUES (?, ?, ?, ?)", (key, item, loc, time.time()))
            return PluginResult(True, f"Noted that your {item} is {loc}.", f"{item}: {loc}.")
        row = conn.execute("SELECT item, location FROM item_locations WHERE item_key=?", (key,)).fetchone()
    if row is None:
        return PluginResult(False, f"I don't have a saved location for {item}.", "Not found.")
    speech = f"You left your {row['item']} at: {row['location']}."
    return PluginResult(True, speech, speech, {"location": row["location"]})


@skill(
    ability_id="0043",
    name="open_password_manager",
    description="Opens your password manager without reading, storing, or speaking secrets.",
    triggers=["open my password manager"],
    parameters={
        "type": "object",
        "properties": {
            "manager": {"type": "string", "enum": ["keepassxc", "bitwarden", "1password"]},
            "dry_run": {"type": "boolean"},
        },
        "required": [],
        "additionalProperties": False,
    },
    permissions=["system"],
)
def open_password_manager(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    # Safety rule 0043: opens the password manager only; never reads, stores, or speaks passwords.
    manager = str(params.get("manager", "keepassxc")).casefold()
    if manager not in _password_manager_allowlist():
        return PluginResult(False, "Unsupported password manager.", "Unsupported.")
    display = _PASSWORD_MANAGER_DISPLAY.get(manager, manager)
    if params.get("dry_run", False):
        speech = f"{display} is allowlisted. Sunday never reads or stores your passwords."
        return PluginResult(True, speech, speech, {"manager": manager, "dry_run": True})
    executable = _find_password_manager(manager)
    if executable is None:
        # 0043: this is NEEDS SETUP, not a defect.
        return PluginResult(
            False,
            f"{display} is not configured: it is not installed, so I did not open it. Install it from keepassxc.org, create or open your database once, then ask again.",
            f"{display} is not installed (NEEDS SETUP).",
            {"manager": manager, "needs_setup": True},
        )
    try:
        subprocess.Popen([executable], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return PluginResult(False, f"I found {display} but could not launch it, so it is not open.", f"{display} launch failed.")
    speech = f"Opened {display}. Sunday never reads or stores your passwords."
    return PluginResult(True, speech, speech, {"manager": manager})


@skill(
    ability_id="0044",
    name="document_expiry_keeper",
    description="Reminds you before IDs or licences expire.",
    triggers=["check my document expiry dates"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["add", "check"]},
            "doc_name": {"type": "string", "minLength": 1, "maxLength": 120},
            "expiry_date": {"type": "string", "minLength": 10, "maxLength": 10},
            "lead_days": {"type": "integer", "minimum": 1, "maximum": 365},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files", "notifications"],
)
def document_expiry_keeper(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    with _db_connect(ctx) as conn:
        if action == "add":
            name = params.get("doc_name", "").strip()
            exp = params.get("expiry_date", "").strip()
            if not name or not exp:
                return PluginResult(False, "Please provide document name and expiry date (YYYY-MM-DD).", "Missing details.")
            lead = int(params.get("lead_days", 30))
            conn.execute("INSERT OR REPLACE INTO documents (doc_key, doc_name, expiry_date, lead_days) VALUES (?, ?, ?, ?)", (name.casefold(), name, exp, lead))
            return PluginResult(True, f"Tracked expiry date {exp} for {name}.", f"Tracked {name}.")
        rows = [dict(r) for r in conn.execute("SELECT doc_name, expiry_date, lead_days FROM documents ORDER BY expiry_date ASC").fetchall()]
    if not rows:
        return PluginResult(True, "No document expiry dates tracked yet.", "No documents.", {"documents": []})
    today = date.today()
    expiring = []
    for r in rows:
        days_left = (date.fromisoformat(r["expiry_date"]) - today).days
        r["days_left"] = days_left
        if days_left <= r["lead_days"]:
            expiring.append(r)
    if expiring:
        warn = "; ".join(f"{d['doc_name']} expires in {d['days_left']} day(s)" for d in expiring)
        return PluginResult(True, f"Document alert: {warn}.", warn, {"documents": rows, "expiring": expiring})
    return PluginResult(True, f"All {len(rows)} tracked document(s) are well within expiry.", "All valid.", {"documents": rows, "expiring": []})


@skill(
    ability_id="0092",
    name="document_vault",
    description="Keeps scans or records of IDs and certificates encrypted.",
    triggers=["list documents in my vault"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["store", "retrieve", "list", "delete"]},
            "doc_name": {"type": "string", "minLength": 1, "maxLength": 120},
            "content": {"type": "string", "minLength": 1, "maxLength": 50000},
            "passphrase": {"type": "string", "minLength": 4, "maxLength": 200},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def document_vault(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    with _db_connect(ctx) as conn:
        if action == "list":
            rows = [r["doc_name"] for r in conn.execute("SELECT doc_name FROM vault ORDER BY doc_name ASC").fetchall()]
            if not rows:
                return PluginResult(True, "Your encrypted vault is empty.", "Vault empty.", {"documents": []})
            return PluginResult(True, f"Encrypted vault items: {', '.join(rows)}.", ", ".join(rows), {"documents": rows})
        doc_name = params.get("doc_name", "").strip()
        if not doc_name:
            return PluginResult(False, "Please specify a document name.", "Missing doc_name.")
        key = doc_name.casefold()
        if action == "delete":
            cur = conn.execute("DELETE FROM vault WHERE doc_key=?", (key,))
            return PluginResult(cur.rowcount > 0, f"Removed {doc_name} from the vault." if cur.rowcount else f"{doc_name} not found.", "Updated vault.")
        passphrase = params.get("passphrase", "")
        if len(passphrase) < 4:
            return PluginResult(False, "A passphrase of at least 4 characters is required for the encrypted vault.", "Missing passphrase.")
        if action == "store":
            content = params.get("content", "")
            if not content:
                return PluginResult(False, "Please provide document content to encrypt.", "Missing content.")
            salt = os.urandom(16)
            token = _derive_fernet(passphrase, salt).encrypt(content.encode("utf-8")).decode("ascii")
            salt_b64 = base64.b64encode(salt).decode("ascii")
            conn.execute(
                "INSERT OR REPLACE INTO vault (doc_key, doc_name, salt_b64, ciphertext, updated_at) VALUES (?, ?, ?, ?, ?)",
                (key, doc_name, salt_b64, token, time.time()),
            )
            return PluginResult(True, f"Encrypted and stored '{doc_name}' in your vault.", f"Stored {doc_name} (encrypted).")
        row = conn.execute("SELECT doc_name, salt_b64, ciphertext FROM vault WHERE doc_key=?", (key,)).fetchone()
    if row is None:
        return PluginResult(False, f"No encrypted document named '{doc_name}'.", "Not found.")
    try:
        salt = base64.b64decode(row["salt_b64"].encode("ascii"))
        plaintext = _derive_fernet(passphrase, salt).decrypt(row["ciphertext"].encode("ascii")).decode("utf-8")
    except InvalidToken:
        return PluginResult(False, "Incorrect passphrase for that vault item.", "Decryption failed.")
    return PluginResult(True, f"Decrypted '{row['doc_name']}' from your vault.", plaintext, {"doc_name": row["doc_name"], "content": plaintext})
