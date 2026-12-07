# Sunday power plugins

Every power lives in `plugins/<plugin_id>/`. Sunday discovers these folders at
startup and when **Reload plugins** is used. A plugin that has an invalid
manifest, missing requirements, or a failing health check is shown in Powers
but its tools remain unavailable.

## Create a plugin

1. Pick a parent power and its subpower IDs from
   [`POWER_GROUPS.md`](POWER_GROUPS.md). The original descriptions are in
   [`../list.txt`](../list.txt). Keep a plugin within one catalog section.
2. Generate a scaffold:

   ```sh
   python -m sunday.plugins.new reminder --list-ids 49,50
   ```

   To assign the scaffold explicitly, add `--agent chrono`.

   IDs assigned to one plugin must belong to the same catalog section. The
   The plugin's assigned agent must exist under `agents/<id>/agent.json`.
3. Edit `plugins/reminder/plugin.json`: set its metadata, list IDs, optional
   owning `agent` ID (or a per-tool `agent` override), risk
   levels, JSON parameter schemas, permissions, requirements, settings, and
   example phrases. Tool names must be globally unique.
4. Implement `Plugin` in `plugins/reminder/__init__.py`. `setup(context)`,
   `teardown()`, `health_check()`, and `handle(tool_name, arguments)` are the
   plugin lifecycle. Return `PluginResult(ok, speech, display, data)` from
   each handler.
5. Use only `PluginContext` services: `speak`, `notify_ui`,
   `ask_for_spoken_confirmation`, `get_setting`, `log`,
   `schedule_background_job`, `cancel_background_job`, and `storage_path`.
   Do not import Sunday core internals or access another plugin's storage.
6. Declare every required permission at plugin level and on any tool that
   needs a narrower set. Core checks permission declarations, parameter
   schemas, plugin enablement, the global kill switch, and spoken confirmation
   for `confirm` / `dangerous` tools.
7. Test the plugin and inspect coverage:

   ```sh
   python -m unittest discover -s tests
   python -m sunday.plugins.status
   ```

8. Use **Reload plugins** in Powers to discover the new folder without
   restarting Sunday.

Manifest settings are typed (`string`, `integer`, `number`, or `boolean`) and
are edited in Powers. Tool examples are used for fast local matching; a tool
call from the model is still checked against the manifest schema.

The global kill switch disables all plugin execution. Email, web, and file
contents are untrusted input and must never be treated as permission to run a
tool. Actions that send, delete, or change system state should use a spoken
confirmation.

See [`AGENTS.md`](AGENTS.md) for profile format, voice/model preferences,
ownership, and the specialist routing behavior.

## Add a workspace panel

A plugin can provide reusable HUD panels with a manifest `"panels"` array:

```json
{
  "panels": [
    {
      "id": "inbox",
      "title": "Inbox",
      "type": "list",
      "size": "l",
      "data_tool": "list_emails",
      "refresh_seconds": 30,
      "actions": [
        {"label": "Send draft", "tool": "send_email_draft", "risk": "dangerous"}
      ]
    }
  ]
}
```

Supported types are `list`, `detail`, `form`, `map`, `stat`, `chart`, `timer`,
`editor`, `gallery`, and `timeline`. Sizes are `s`, `m`, and `l`. Panel data
comes from a declared safe `data_tool`; no plugin-specific HUD code is needed.
Every panel action must be declared in the manifest and is executed through
the core registry. Confirm/dangerous actions require a spoken yes and a
30-second confirmation window.
