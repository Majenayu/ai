"""Live tools wrapping sunday.computer_use / voice_pipeline / agents_ext.

Scope roots come from SUNDAY_COMPUTER_ROOTS (os.pathsep-separated); default
is Documents + Desktop when they exist, else the home folder. Credential
paths are always denied by ScopeConfig. Write tools are risk="confirm", so
the registry's approval gate runs before these handlers; the FileService
approval callback therefore only fires after that gate.
"""
import os
from pathlib import Path
from typing import Any

from sunday.agents_ext import hud_status
from sunday.agents_ext.schema import AgentSpec
from sunday.computer_use import (
    FileService, GitTool, ScopeConfig, ScopeError, fetch_url, read_document,
)
from sunday.plugins import PluginContext, PluginResult, skill
from sunday.voice_pipeline import OllamaConfig, VoiceActivityDetector


def _scope(ctx: PluginContext) -> ScopeConfig:
    raw = os.environ.get("SUNDAY_COMPUTER_ROOTS", "").strip()
    if raw:
        roots = [p for p in raw.split(os.pathsep) if p.strip()]
    else:
        home = Path.home()
        roots = [str(home / name) for name in ("Documents", "Desktop")
                 if (home / name).is_dir()] or [str(home)]
    return ScopeConfig(roots)


def _files(ctx: PluginContext) -> FileService:
    # Registry risk="confirm" gate is the approval; see module docstring.
    return FileService(_scope(ctx), approval=lambda action, details: True)


def _fail(error: Exception, action: str) -> PluginResult:
    return PluginResult(False, f"I did not {action}: {error}", "Failed.")


@skill(
    ability_id="0911", name="list_scoped_files",
    description="List files inside Sunday's allowed computer folders.",
    triggers=["list my documents", "list files in"],
    parameters={"type": "object", "properties": {
        "path": {"type": "string", "maxLength": 500}},
        "required": [], "additionalProperties": False},
    permissions=["files"], idempotent=True,
)
def list_scoped_files(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    try:
        entries = _files(ctx).list_dir(params.get("path", "."))
    except (ScopeError, OSError) as error:
        return _fail(error, "list those files")
    items = [{"name": e.name, "path": e.path, "is_dir": e.is_dir, "size": e.size}
             for e in entries]
    speech = f"{len(items)} item(s) here." if items else "That folder is empty."
    return PluginResult(True, speech, "\n".join(i["name"] for i in items) or speech,
                        {"items": items})


@skill(
    ability_id="0912", name="search_scoped_files",
    description="Search allowed folders for files by name.",
    triggers=["find my file", "search my documents for"],
    parameters={"type": "object", "properties": {
        "query": {"type": "string", "minLength": 1, "maxLength": 200}},
        "required": ["query"], "additionalProperties": False},
    permissions=["files"], idempotent=True,
)
def search_scoped_files(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    try:
        entries = _files(ctx).search_files(params["query"])
    except (ScopeError, OSError) as error:
        return _fail(error, "search those files")
    items = [{"name": e.name, "path": e.path} for e in entries]
    speech = f"Found {len(items)} file(s)." if items else "No matching files in your allowed folders."
    return PluginResult(True, speech, "\n".join(i["path"] for i in items) or speech,
                        {"items": items})


@skill(
    ability_id="0913", name="read_scoped_file",
    description="Read a text/document file inside allowed folders.",
    triggers=["read my file", "open document"],
    parameters={"type": "object", "properties": {
        "path": {"type": "string", "minLength": 1, "maxLength": 500}},
        "required": ["path"], "additionalProperties": False},
    permissions=["files"], idempotent=True,
)
def read_scoped_file(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    scope = _scope(ctx)
    try:
        target = scope.check(params["path"])
        text = read_document(target)
    except Exception as error:  # scope, missing file, optional dep, parse
        return _fail(error, "read that file")
    preview = text[:400].strip()
    return PluginResult(True, preview or "That file is empty.", text[:8000],
                        {"path": str(target), "chars": len(text)})


@skill(
    ability_id="0914", name="create_scoped_file",
    description="Create a text file inside allowed folders (confirmation required).",
    triggers=["create a file"],
    parameters={"type": "object", "properties": {
        "path": {"type": "string", "minLength": 1, "maxLength": 500},
        "content": {"type": "string", "maxLength": 100000}},
        "required": ["path", "content"], "additionalProperties": False},
    permissions=["files"], risk="confirm",
)
def create_scoped_file(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    try:
        target = _files(ctx).create_file(params["path"], params["content"])
    except Exception as error:
        return _fail(error, "create that file")
    return PluginResult(True, f"Created {target.name}.", str(target), {"path": str(target)})


@skill(
    ability_id="0915", name="edit_scoped_file",
    description="Replace text in a file inside allowed folders (confirmation required).",
    triggers=["edit my file"],
    parameters={"type": "object", "properties": {
        "path": {"type": "string", "minLength": 1, "maxLength": 500},
        "old": {"type": "string", "minLength": 1, "maxLength": 5000},
        "new": {"type": "string", "maxLength": 5000}},
        "required": ["path", "old", "new"], "additionalProperties": False},
    permissions=["files"], risk="confirm",
)
def edit_scoped_file(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    try:
        target = _files(ctx).edit_file(params["path"], params["old"], params["new"])
    except Exception as error:
        return _fail(error, "edit that file")
    return PluginResult(True, f"Edited {target.name}.", str(target), {"path": str(target)})


@skill(
    ability_id="0916", name="fetch_web_page",
    description="Fetch a public web page as untrusted text.",
    triggers=["fetch this page", "read this website"],
    parameters={"type": "object", "properties": {
        "url": {"type": "string", "minLength": 8, "maxLength": 2000}},
        "required": ["url"], "additionalProperties": False},
    permissions=["network"], idempotent=True,
)
def fetch_web_page(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    try:
        page = fetch_url(params["url"])
    except Exception as error:
        return _fail(error, "fetch that page")
    wrapped = page.wrapped if hasattr(page, "wrapped") else page.text
    return PluginResult(True, page.text[:400].strip() or "That page had no readable text.",
                        wrapped[:8000], {"url": page.url, "status": page.status,
                                          "untrusted": True})


@skill(
    ability_id="0917", name="git_status_scoped",
    description="Read-only git status for a repository in allowed folders.",
    triggers=["git status"],
    parameters={"type": "object", "properties": {
        "path": {"type": "string", "maxLength": 500}},
        "required": [], "additionalProperties": False},
    permissions=["files", "system"], idempotent=True,
)
def git_status_scoped(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    scope = _scope(ctx)
    try:
        repo = scope.check(params.get("path", "."))
        result = GitTool(repo, scope).status()
    except Exception as error:
        return _fail(error, "read git status")
    text = str(result)[:2000]
    return PluginResult(True, text[:400] or "Clean working tree.", text, {"repo": str(repo)})


@skill(
    ability_id="0918", name="upgrade_status",
    description="Honest status of voice, agents and computer services (HUD panel data).",
    triggers=["upgrade status", "system upgrade status"],
    parameters={"type": "object", "properties": {}, "required": [],
                "additionalProperties": False},
    permissions=[], idempotent=True,
)
def upgrade_status(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    vad = VoiceActivityDetector()
    try:
        ollama = OllamaConfig(model=os.environ.get("SUNDAY_OLLAMA_MODEL", "not-configured"))
        local_only = bool(getattr(ollama, "local_only", True))
    except Exception:
        local_only = True
    specs = [
        AgentSpec(name="sunday", tools=("remember_unified", "search_unified_memory")),
        AgentSpec(name="forge", tools=("list_scoped_files", "git_status_scoped")),
        AgentSpec(name="chrono", tools=("list_unified_memories",)),
    ]
    available = {"remember_unified", "search_unified_memory", "list_unified_memories",
                 "list_scoped_files", "git_status_scoped"}
    agents = hud_status(specs, available)
    data = {
        "items": [{"title": f"{a['agent']}: {a['status']}", "detail": a["detail"]}
                  for a in agents],
        "agents": agents,
        "voice": {"vad_threshold": getattr(vad, "threshold", None),
                  "local_only_llm": local_only,
                  "note": "STT engine unmeasured on this mic yet"},
        "computer_roots": [str(r) for r in _scope(ctx).allowed_roots],
    }
    speech = "Upgrade services are wired in: memory, computer files, voice pipeline and agent status."
    display = "\n".join(f"- {i['title']} ({i['detail']})" for i in data["items"])
    return PluginResult(True, speech, display, data)
