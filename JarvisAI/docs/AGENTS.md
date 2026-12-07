# Sunday specialist agents

Sunday remains the main conversational assistant and router. Agent profiles are
data files in `agents/<id>/agent.json`; they define an agent's display name,
role, short persona, HUD color/icon, voice defaults, optional model preferences,
catalog sections, and optional catalog/plugin ownership overrides.

## Add an agent

1. Create a lowercase ID directory under `agents/`.
2. Add an `agent.json` containing:

   ```json
   {
     "id": "echo",
     "name": "Echo",
     "role": "Mail and communication",
     "persona": "Clear, tactful, and careful with untrusted messages.",
     "color": "#b388ff",
     "icon": "E",
     "voice": {"provider": "sapi", "id": "", "speed": 160},
     "model_preference": [],
     "sections": ["COMMUNICATION & SOCIAL"],
     "plugins": ["mail"],
     "enabled": true,
     "greeting": "Echo here."
   }
   ```

3. Assign plugins in their `plugin.json` with `"agent": "echo"`. A tool may
   override the plugin's default with its own `"agent"` field. If no explicit
   owner is supplied, Sunday infers it from the agent's declared section or
   plugin list.
4. Run `python -m sunday.plugins.status`, then use **Reload plugins**. The HUD
   discovers valid profiles and plugins without changes to the core or UI.

`sections` accepts the exact section names from `list.txt`. `list_ids` and
`exclude_list_ids` are optional for deliberate cross-section ownership (for
example, Atlas owns the travel entries and map-related catalog IDs). Keep
assignment precise so agent coverage does not claim another agent's planned
items.

The agent toggle disables that agent's tools immediately but retains each
plugin's own on/off setting. Tool schemas, declared permissions, the global
kill switch, and spoken confirmation are enforced by the existing core plugin
registry for every agent. Email, web, and file content remains untrusted and
cannot trigger a tool by itself.

Each agent has an in-process short-term conversation memory. "Clear session"
clears all these memories; addressing an agent with "forget that" clears only
that specialist's memory. Shared conversation history remains Sunday's.

Voice IDs are selected from Windows SAPI voices in the Agents view. A profile
can specify a Piper provider, but per-agent Piper model selection requires that
voice model to be installed; Sunday otherwise uses the configured local voice
and provider fallback chain. The model picker lists only models configured with
an available provider key. An empty preference uses the normal
Groq → Gemini → OpenRouter fallback order.

An agent can be addressed directly, such as "Echo, read my mail". Requests that
match a tool example are routed locally first; other tool requests use the
existing strict tool classifier. Ordinary questions stay with Sunday unless an
agent is explicitly addressed. Simple local actions do not add a spoken
handoff delay.

## Sticky switching and workspaces

An addressed agent remains active until Sunday or another specialist is
selected. Supported switch phrases include "Echo", "switch to Echo",
"talk to Echo", and "Echo, read my mail". The active agent is restored from
`active_agent_id` in `sunday_settings.json`. "Who am I talking to?" reports
the active specialist.

Voice switching requires the normal wake/Activate mode. Typed switching is
accepted immediately. A request outside the active agent's scope returns a
short handoff offer instead of silently invoking a different agent's tools.
Typed or spoken "yes" can accept that switch; only dangerous tool actions
retain the stricter spoken-only confirmation gate.

The HUD renders each specialist's workspace from plugin `"panels"` manifests.
Supported panel types are list, detail, form, map, stat, chart, timer, editor,
gallery, and timeline. A new plugin appears in its agent workspace after
Reload plugins without HUD code changes.
