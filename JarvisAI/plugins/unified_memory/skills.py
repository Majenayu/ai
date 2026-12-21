"""Live tools wrapping sunday.memory_service (Phase 3 wiring).

Storage: plugin_data/unified_memory/profiles/<profile>/unified_memory.db
The runtime reads the same DB for prompt retrieval (see runtime.py).
"""
from typing import Any

from sunday.memory_service import MemoryPausedError, MemoryService, SensitiveMemoryError
from sunday.plugins import PluginContext, PluginResult, skill


def _service(ctx: PluginContext) -> MemoryService:
    path = ctx.profile_storage_path("unified_memory.db")
    path.parent.mkdir(parents=True, exist_ok=True)
    return MemoryService(path)


def _profile(ctx: PluginContext) -> str:
    return ctx.get_active_profile()


@skill(
    ability_id="0901", name="remember_unified",
    description="Save a fact to Sunday's long-term unified memory.",
    triggers=["remember that", "remember this"],
    parameters={"type": "object", "properties": {
        "content": {"type": "string", "minLength": 1, "maxLength": 2000},
        "kind": {"type": "string", "maxLength": 40}},
        "required": ["content"], "additionalProperties": False},
    permissions=["files"],
)
def remember_unified(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    svc = _service(ctx)
    try:
        record = svc.add(_profile(ctx), params["content"],
                         kind=params.get("kind", "fact"), source="voice")
    except SensitiveMemoryError:
        return PluginResult(False, "I did not save that because it looks sensitive.", "Not saved (sensitive).")
    except MemoryPausedError:
        return PluginResult(False, "Memory is paused, so I did not save that.", "Memory paused.")
    finally:
        svc.close()
    speech = f"Remembered: {record.content}"
    return PluginResult(True, speech, speech, {"memory_id": record.id})


@skill(
    ability_id="0902", name="search_unified_memory",
    description="Search Sunday's long-term unified memory.",
    triggers=["what do you remember about", "search your memory for"],
    parameters={"type": "object", "properties": {
        "query": {"type": "string", "minLength": 1, "maxLength": 500}},
        "required": ["query"], "additionalProperties": False},
    permissions=["files"], idempotent=True,
)
def search_unified_memory(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    svc = _service(ctx)
    try:
        records = svc.search(_profile(ctx), params["query"], limit=10)
    finally:
        svc.close()
    if not records:
        return PluginResult(True, "I don't have a memory about that yet.", "No memories found.", {"items": []})
    lines = [r.content for r in records]
    speech = "I remember: " + "; ".join(lines[:3]) + "."
    return PluginResult(True, speech, "\n".join(f"- {line}" for line in lines),
                        {"items": [{"id": r.id, "content": r.content, "kind": r.kind} for r in records]})


@skill(
    ability_id="0903", name="list_unified_memories",
    description="List recent unified memories (HUD panel data).",
    triggers=["show my memories", "list memories"],
    parameters={"type": "object", "properties": {
        "limit": {"type": "integer", "minimum": 1, "maximum": 50}},
        "required": [], "additionalProperties": False},
    permissions=["files"], idempotent=True,
)
def list_unified_memories(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    svc = _service(ctx)
    try:
        records = svc.list_recent(_profile(ctx), limit=int(params.get("limit", 20)))
        paused = svc.is_paused(_profile(ctx))
    finally:
        svc.close()
    items = [{"id": r.id, "title": r.content, "kind": r.kind, "source": r.source} for r in records]
    speech = f"You have {len(items)} recent memories." + (" Memory is paused." if paused else "")
    display = "\n".join(f"- {i['title']}" for i in items) or "No memories yet."
    return PluginResult(True, speech, display, {"items": items, "paused": paused})


@skill(
    ability_id="0904", name="forget_unified_memory",
    description="Delete one unified memory by id.",
    triggers=["forget that memory"],
    parameters={"type": "object", "properties": {
        "memory_id": {"type": "string", "minLength": 1, "maxLength": 128}},
        "required": ["memory_id"], "additionalProperties": False},
    permissions=["files"], risk="confirm",
)
def forget_unified_memory(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    svc = _service(ctx)
    try:
        deleted = svc.delete(_profile(ctx), params["memory_id"])
    finally:
        svc.close()
    if not deleted:
        return PluginResult(False, "I could not find that memory, so nothing was deleted.", "Not found.")
    return PluginResult(True, "Forgot that memory.", "Deleted.", {"deleted": True})


@skill(
    ability_id="0905", name="memory_proposals",
    description="List pending memory proposals awaiting confirmation.",
    triggers=["show memory proposals"],
    parameters={"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    permissions=["files"], idempotent=True,
)
def memory_proposals(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    svc = _service(ctx)
    try:
        proposals = svc.list_proposals(_profile(ctx))
    finally:
        svc.close()
    items = [{"id": p.id, "content": p.content, "status": p.status} for p in proposals]
    speech = f"{len(items)} memory proposal(s) waiting." if items else "No memory proposals waiting."
    return PluginResult(True, speech, "\n".join(f"- {i['content']}" for i in items) or speech,
                        {"items": items})


@skill(
    ability_id="0906", name="confirm_memory_proposal",
    description="Confirm a pending memory proposal so it is saved.",
    triggers=["confirm that memory"],
    parameters={"type": "object", "properties": {
        "proposal_id": {"type": "string", "minLength": 1, "maxLength": 128}},
        "required": ["proposal_id"], "additionalProperties": False},
    permissions=["files"], risk="confirm",
)
def confirm_memory_proposal(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    svc = _service(ctx)
    try:
        record = svc.confirm_proposal(_profile(ctx), params["proposal_id"])
    except (ValueError, SensitiveMemoryError, MemoryPausedError) as error:
        return PluginResult(False, f"I did not save that proposal: {error}", "Not saved.")
    finally:
        svc.close()
    return PluginResult(True, f"Saved memory: {record.content}", record.content,
                        {"memory_id": record.id})


@skill(
    ability_id="0907", name="pause_unified_memory",
    description="Pause or resume unified memory saving.",
    triggers=["pause memory", "resume memory"],
    parameters={"type": "object", "properties": {
        "paused": {"type": "boolean"}}, "required": ["paused"],
        "additionalProperties": False},
    permissions=["files"],
)
def pause_unified_memory(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    svc = _service(ctx)
    try:
        svc.set_paused(_profile(ctx), bool(params["paused"]))
    finally:
        svc.close()
    speech = "Memory paused. I won't save new memories." if params["paused"] else "Memory resumed."
    return PluginResult(True, speech, speech, {"paused": bool(params["paused"])})


@skill(
    ability_id="0908", name="unified_memory_summary",
    description="Summarise what Sunday remembers.",
    triggers=["summarise your memory", "what do you remember"],
    parameters={"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    permissions=["files"], idempotent=True,
)
def unified_memory_summary(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    svc = _service(ctx)
    try:
        summary = svc.summarize(_profile(ctx))
    finally:
        svc.close()
    return PluginResult(True, summary or "I don't have any memories yet.", summary,
                        {"summary": summary})
