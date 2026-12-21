"""Validated tool schemas and the core-enforced plugin execution registry."""

from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import math
import time
from typing import Any, Callable

from .base import PluginResult
from ..security.approvals import ApprovalCompatibilityShim, ApprovalManager


class ToolError(ValueError):
    """A user-safe tool validation or execution error.

    ``code`` is a stable machine-readable reason used by the task engine:
    kill_switch, unknown_tool, disabled, invalid_arguments, approval_required,
    approval_invalid, permission_denied, scope_denied, tool_error.
    """

    def __init__(self, message: str = "", *, code: str = "tool_error", retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.retryable = retryable


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    run: Callable[..., Any]
    requires_confirmation: bool = False
    risk: str = "safe"
    permissions: tuple[str, ...] = ()
    plugin_id: str = "legacy"
    category: str = "Other"
    enabled: bool = True
    examples: tuple[str, ...] = ()
    agent_id: str = "sunday"
    # Optional manifest text used to build the approval summary, e.g.
    # "send draft {draft_id}". Formatted with the validated arguments.
    confirm_text: str | None = None
    # Optional check run after the tool: hook(arguments, result) -> bool.
    # The task engine reports success only when the hook returns True.
    verify_hook: Callable[[dict[str, Any], PluginResult], bool] | None = None
    # Permissions granted to the owning plugin. None means "not tracked"
    # (legacy tools); otherwise the tool's permissions must be a subset.
    granted_permissions: tuple[str, ...] | None = None
    # True when running the tool twice has the same effect as once, so the
    # engine may retry it after an ambiguous failure.
    idempotent: bool = False


# Set only while an already-authorized tool handler runs, so a legacy
# plugin's inner registry can execute the exact same tool+arguments the
# outer registry approved -- and nothing else. Direct handle() calls
# without outer approval still hit the inner gate.
_authorized_call: ContextVar[tuple[str, dict] | None] = ContextVar(
    "sunday_authorized_call", default=None)


def needs_approval_for(tool: ToolSpec) -> bool:
    return bool(tool.requires_confirmation or tool.risk in {"confirm", "dangerous"})


def approval_summary(tool: ToolSpec, arguments: dict[str, Any]) -> str:
    """Plain-language description of one exact call, for approval prompts."""
    if tool.confirm_text:
        try:
            return tool.confirm_text.format(**arguments)
        except (KeyError, IndexError, ValueError):
            return tool.confirm_text
    if not arguments:
        return tool.name.replace("_", " ")
    shown = ", ".join(f"{key}={str(value)[:60]}" for key, value in sorted(arguments.items()))
    return f"{tool.name.replace('_', ' ')} ({shown})"


class PluginRegistry:
    """Single source of truth for enabled plugin tools and their permissions."""

    def __init__(
        self,
        *,
        enforce_confirmations: bool = True,
        kill_switch: bool = False,
        activity_callback: Callable[[dict[str, Any]], None] | None = None,
        approval_manager: ApprovalManager | None = None,
        audit_log: Any = None,
    ):
        self._tools: dict[str, ToolSpec] = {}
        # Approvals are never optional: the flag is kept for API compatibility
        # but a confirm/dangerous tool always goes through ApprovalManager.
        self.enforce_confirmations = True
        self.kill_switch = kill_switch
        self.activity: list[dict[str, Any]] = []
        self.activity_callback = activity_callback
        self.approval_manager = approval_manager or ApprovalManager()
        self.approval_shim = ApprovalCompatibilityShim(self.approval_manager)
        self.audit_log = audit_log

    def register(self, tool: ToolSpec) -> None:
        if tool.name in self._tools:
            raise ToolError(f"Tool already registered: {tool.name}")
        if tool.risk not in {"safe", "confirm", "dangerous"}:
            raise ToolError(f"Unsupported risk level for tool {tool.name}.")
        self._tools[tool.name] = tool

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def definitions(self) -> list[dict[str, Any]]:
        if self.kill_switch:
            return []
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
            }
            for tool in self._tools.values()
            if tool.enabled
        ]

    def details(self) -> list[dict[str, Any]]:
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
                "risk": tool.risk,
                "permissions": list(tool.permissions),
                "plugin_id": tool.plugin_id,
                "agent_id": tool.agent_id,
                "category": tool.category,
                "enabled": tool.enabled and not self.kill_switch,
                "examples": list(tool.examples),
            }
            for tool in self._tools.values()
        ]

    # ---- approvals -------------------------------------------------------

    def request_approval(
        self,
        name: str,
        arguments: Any,
        *,
        channel: str = "both",
        expiry_seconds: float = 60.0,
    ):
        """Create a pending approval for one exact, validated call.

        Returns the ApprovalRecord. Its ``summary`` attribute holds the text
        to show or read aloud. The caller later approves it through the
        approval manager and passes ``approval_id`` to execute().
        """
        tool = self._require_tool(name)
        validated = validate_arguments(tool.parameters, arguments)
        record = self.approval_manager.create(
            tool.name, validated, tool.risk, channel, expiry_seconds=expiry_seconds
        )
        record.summary = approval_summary(tool, validated)
        return record

    # ---- execution -------------------------------------------------------

    def run(
        self,
        name: str,
        arguments: Any,
        *,
        spoken_confirmation: bool = False,
        approval_token: str | None = None,
    ) -> str:
        result = self.execute(
            name,
            arguments,
            spoken_confirmation=spoken_confirmation,
            approval_token=approval_token,
        )
        return result.speech

    def execute(
        self,
        name: str,
        arguments: Any,
        *,
        spoken_confirmation: bool = False,
        approval_token: str | None = None,
        agent_scope: set[str] | frozenset[str] | tuple[str, ...] | None = None,
        task_id: str | None = None,
        step_id: str | None = None,
    ) -> PluginResult:
        """Run one tool through every safety gate and return a structured result.

        Gates, in order: kill switch, tool exists and is enabled, argument
        schema, plugin-granted permissions, agent scope, approval. A
        confirm/dangerous tool runs only with an approval token that matches
        this exact tool and these exact arguments, or with
        spoken_confirmation=True settling an already-staged approval for
        that exact call (never for dangerous tools; HUD required there).
        """
        started = time.monotonic()
        tool = self.get(name)
        audit = {"task_id": task_id, "step_id": step_id, "tool": name}
        try:
            if self.kill_switch:
                raise ToolError(
                    "All Sunday powers are disabled by the global kill switch.",
                    code="kill_switch",
                )
            tool = self._require_tool(name)
            validated = validate_arguments(tool.parameters, arguments)
            audit.update(agent_id=tool.agent_id, risk=tool.risk, arguments=validated)
            self._check_permissions(tool, agent_scope)
            approval_id = self._authorize(tool, validated, spoken_confirmation, approval_token)
            audit["approval_id"] = approval_id
        except ToolError as error:
            self._audit(audit, outcome="refused", error_code=error.code, started=started)
            raise

        token = _authorized_call.set((tool.name, dict(validated)))
        try:
            result = _normalize_result(tool.run(**validated))
        except Exception as error:
            elapsed = time.monotonic() - started
            self._record_activity(
                tool,
                ok=False,
                elapsed=elapsed,
                confirmation_used=approval_id is not None,
                error=str(error),
            )
            code = getattr(error, "code", "tool_error")
            self._audit(audit, outcome="error", error_code=code, started=started)
            raise
        finally:
            _authorized_call.reset(token)

        verified = None
        if tool.verify_hook is not None:
            try:
                verified = bool(tool.verify_hook(validated, result))
            except Exception:
                verified = False
        elapsed = time.monotonic() - started
        result = replace(
            result,
            duration_ms=round(elapsed * 1000, 1),
            verified=verified,
            approval_id=approval_id,
            error_code=result.error_code or (None if result.ok else "tool_failed"),
        )
        self._record_activity(
            tool,
            ok=result.ok,
            elapsed=elapsed,
            confirmation_used=approval_id is not None,
            error=None if result.ok else result.display,
        )
        self._audit(
            audit,
            outcome="ok" if result.ok else "failed",
            error_code=result.error_code,
            started=started,
            verified=verified,
            changed=list(result.changed),
        )
        return result

    def set_kill_switch(self, disabled: bool) -> None:
        self.kill_switch = bool(disabled)
        if self.kill_switch:
            self.approval_manager.cancel_all()

    # ---- internals -------------------------------------------------------

    def _require_tool(self, name: str) -> ToolSpec:
        tool = self.get(name)
        if tool is None:
            raise ToolError(f"Unknown tool: {name}", code="unknown_tool")
        if not tool.enabled:
            raise ToolError(f"Power {tool.plugin_id} is disabled.", code="disabled")
        return tool

    @staticmethod
    def _check_permissions(tool: ToolSpec, agent_scope) -> None:
        needed = set(tool.permissions)
        if tool.granted_permissions is not None:
            missing = needed - set(tool.granted_permissions)
            if missing:
                raise ToolError(
                    f"Power {tool.plugin_id} was not granted: {', '.join(sorted(missing))}.",
                    code="permission_denied",
                )
        if agent_scope is not None:
            outside = needed - set(agent_scope)
            if outside:
                raise ToolError(
                    f"This agent may not use {', '.join(sorted(outside))}.",
                    code="scope_denied",
                )

    def _authorize(
        self,
        tool: ToolSpec,
        validated: dict[str, Any],
        spoken_confirmation: bool,
        approval_token: str | None,
    ) -> str | None:
        if not needs_approval_for(tool):
            return None
        authorized = _authorized_call.get()
        if authorized is not None and authorized[0] == tool.name \
                and authorized[1] == validated:
            return None  # outer registry already consumed the approval
        if approval_token:
            ok, message = self.approval_manager.consume(approval_token, tool.name, validated)
            if not ok:
                raise ToolError(
                    f"The approval is not valid for this action ({message}).",
                    code="approval_invalid",
                )
            return approval_token
        if spoken_confirmation:
            # A spoken yes only settles an approval that was already staged
            # for this exact tool+arguments. A bare yes with nothing pending
            # is rejected; it never creates its own approval.
            if tool.risk == "dangerous":
                raise ToolError(
                    "Dangerous actions require HUD approval, not voice.",
                    code="approval_invalid",
                )
            for record in self.approval_manager.list_pending():
                if (
                    record.state == "pending"
                    and record.tool_name == tool.name
                    and record.arguments == validated
                    and record.channel in {"voice", "both"}
                ):
                    ok, message = self.approval_manager.approve(
                        record.approval_id, "voice")
                    if not ok:
                        raise ToolError(
                            f"Approval failed ({message}).", code="approval_invalid")
                    ok, message = self.approval_manager.consume(
                        record.approval_id, tool.name, validated)
                    if not ok:
                        raise ToolError(
                            f"Approval failed ({message}).", code="approval_invalid")
                    return record.approval_id
            raise ToolError(
                "No pending approval matches this action; spoken confirmation "
                "alone cannot authorize it.",
                code="approval_invalid",
            )
        raise ToolError("This action requires a spoken confirmation.", code="approval_required")

    def _audit(self, base: dict[str, Any], *, outcome: str, error_code: str | None,
               started: float, **extra: Any) -> None:
        if self.audit_log is None:
            return
        try:
            self.audit_log.record(
                **base,
                outcome=outcome,
                error_code=error_code,
                duration_ms=round((time.monotonic() - started) * 1000, 1),
                **extra,
            )
        except Exception:
            # Auditing must never break a tool call; the activity log remains.
            pass

    def _record_activity(
        self,
        tool: ToolSpec,
        *,
        ok: bool,
        elapsed: float,
        confirmation_used: bool,
        error: str | None,
    ) -> None:
        item = {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "plugin_id": tool.plugin_id,
            "agent_id": tool.agent_id,
            "tool": tool.name,
            "ok": ok,
            "result": "success" if ok else "failed",
            "confirmation_used": bool(confirmation_used),
            "duration_ms": round(elapsed * 1000, 1),
        }
        if error:
            item["error"] = "Tool execution failed."
        self.activity.append(item)
        del self.activity[:-200]
        if self.activity_callback is not None:
            self.activity_callback(dict(item))


def _normalize_result(value: Any) -> PluginResult:
    if isinstance(value, PluginResult):
        return value
    if isinstance(value, str):
        return PluginResult(ok=True, speech=value, display=value)
    if isinstance(value, dict):
        if not isinstance(value.get("ok"), bool):
            raise ToolError("Plugin result must include a boolean 'ok' field.")
        speech = value.get("speech", "")
        display = value.get("display", speech)
        data = value.get("data", {})
        if not isinstance(speech, str) or not isinstance(display, str) or not isinstance(data, dict):
            raise ToolError("Plugin result speech, display, or data has an invalid type.")
        changed = value.get("changed", ())
        if isinstance(changed, str):
            changed = (changed,)
        return PluginResult(value["ok"], speech, display, data, tuple(str(c) for c in changed))
    raise ToolError("Plugin handler returned an unsupported result type.")


def validate_arguments(schema: dict[str, Any], arguments: Any) -> dict[str, Any]:
    if not isinstance(arguments, dict):
        raise ToolError("Tool arguments must be a JSON object.")
    _validate_value(schema, arguments, "arguments")
    return arguments


def _validate_value(schema: dict[str, Any], value: Any, path: str) -> None:
    expected = schema.get("type")
    matches = {
        "string": lambda item: isinstance(item, str),
        "integer": lambda item: isinstance(item, int) and not isinstance(item, bool),
        "number": lambda item: isinstance(item, (int, float)) and not isinstance(item, bool),
        "boolean": lambda item: isinstance(item, bool),
        "object": lambda item: isinstance(item, dict),
        "array": lambda item: isinstance(item, list),
    }
    if expected not in matches or not matches[expected](value):
        article = "an" if expected in {"integer", "object", "array"} else "a"
        raise ToolError(f"{path} must be {article} {expected or 'valid'} value.")
    if "enum" in schema and value not in schema["enum"]:
        raise ToolError(f"{path} is not an allowed value.")
    if expected in {"integer", "number"}:
        if not math.isfinite(value):
            raise ToolError(f"{path} must be finite.")
        if value < schema.get("minimum", value) or value > schema.get("maximum", value):
            raise ToolError(f"{path} is outside the allowed range.")
    if expected == "string":
        if len(value) > schema.get("maxLength", 2000):
            raise ToolError(f"{path} is too long.")
        if len(value) < schema.get("minLength", 0):
            raise ToolError(f"{path} is too short.")
    if expected == "array":
        if len(value) > schema.get("maxItems", 1000):
            raise ToolError(f"{path} has too many items.")
        if len(value) < schema.get("minItems", 0):
            raise ToolError(f"{path} has too few items.")
        for index, item in enumerate(value):
            _validate_value(schema["items"], item, f"{path}[{index}]")
    if expected == "object":
        properties = schema.get("properties", {})
        missing = [key for key in schema.get("required", []) if key not in value]
        extra = [key for key in value if key not in properties]
        if missing:
            raise ToolError(f"Missing required argument(s): {', '.join(missing)}")
        additional = schema.get("additionalProperties", False)
        if extra and additional is False:
            raise ToolError(f"Unexpected argument(s): {', '.join(extra)}")
        for key, item in value.items():
            if key in properties:
                _validate_value(properties[key], item, f"{path}.{key}")
            elif isinstance(additional, dict):
                _validate_value(additional, item, f"{path}.{key}")


def parse_intent(response_text: str, registry: PluginRegistry) -> tuple[str | None, dict[str, Any]]:
    import json

    try:
        intent = json.loads(response_text)
    except (TypeError, json.JSONDecodeError):
        raise ToolError("Tool intent was not valid JSON.")
    if (
        not isinstance(intent, dict)
        or set(intent) != {"tool", "arguments"}
        or (intent["tool"] is not None and not isinstance(intent["tool"], str))
    ):
        raise ToolError("Tool intent must contain exactly tool and arguments.")
    if intent["tool"] is None:
        if intent["arguments"] != {}:
            raise ToolError("A no-tool intent must have empty arguments.")
        return None, {}
    if registry.kill_switch:
        raise ToolError("All Sunday powers are disabled by the global kill switch.")
    tool = registry.get(intent["tool"])
    if tool is None or not tool.enabled:
        raise ToolError("Tool intent selected an unavailable or disabled tool.")
    return tool.name, validate_arguments(tool.parameters, intent["arguments"])


def build_registry(*registrars: Callable[[PluginRegistry], None]) -> PluginRegistry:
    registry = PluginRegistry()
    for register in registrars:
        register(registry)
    return registry


ToolRegistry = PluginRegistry
