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


## Skill-based plugins (`skills.py`)

For multi-ability plugins, define tagged skill functions in `plugins/<plugin_id>/skills.py` using `@skill` from `sunday.plugins`:

```python
from sunday.plugins import PluginContext, PluginResult, SkillPlugin, skill

@skill(
    ability_id="0006",
    name="set_time_reminder",
    description="Reminds you at an exact time.",
    triggers=["remind me at 5 pm to call mom"],
    parameters={"type": "object", "properties": {"message": {"type": "string"}}, "required": ["message"], "additionalProperties": False},
    permissions=["notifications", "files"],
)
def set_time_reminder(params: dict, ctx: PluginContext) -> PluginResult:
    return PluginResult(True, "Saved.", "Saved.")
```

And export `Plugin(SkillPlugin)` with `skills_module = skills` in `plugins/<plugin_id>/__init__.py`.

## Section 1: Personal Assistant & Organizer (0001–0100)

Status legend:
- `done`: Implemented and verified by automated unit tests without external accounts or hardware.
- `partial`: Core logic and validation verified by automated tests (with mocks/dry-run); full live execution requires a Google account, network API, Windows desktop session, location hardware, or microphone/speaker hardware.
- `stub`: Planned only.

| Ability | Title | Plugin | File | Function | Status |
| --- | --- | --- | --- | --- | --- |
| 0001 | Personal Assistant | `core` | `plugins/core/actions.py` / `sunday/core/runtime.py` | `chat_with_ai` | done |
| 0002 | Calendar Keeper | `calendar` | `plugins/calendar/skills.py` | `create_calendar_event` | partial |
| 0003 | Meeting Rescheduler | `calendar` | `plugins/calendar/skills.py` | `reschedule_meeting` | partial |
| 0004 | Clash Detector | `calendar` | `plugins/calendar/skills.py` | `detect_calendar_clashes` | done |
| 0005 | Slot Finder | `calendar` | `plugins/calendar/skills.py` | `find_free_slot` | partial |
| 0006 | Time Reminder | `reminders` | `plugins/reminders/skills.py` | `set_time_reminder` | done |
| 0007 | Location Reminder | `reminders` | `plugins/reminders/skills.py` | `set_location_reminder` | partial |
| 0008 | Recurring Reminder | `reminders` | `plugins/reminders/skills.py` | `set_recurring_reminder` | done |
| 0009 | Snooze Handler | `reminders` | `plugins/reminders/skills.py` | `snooze_reminder` | done |
| 0010 | Alarm Clock | `reminders` | `plugins/reminders/skills.py` | `manage_alarm` | done |
| 0011 | Gentle Waker | `reminders` | `plugins/reminders/skills.py` | `gentle_wake_alarm` | partial |
| 0012 | Multi Timer | `reminders` | `plugins/reminders/skills.py` | `manage_timer` | done |
| 0013 | Stopwatch | `reminders` | `plugins/reminders/skills.py` | `stopwatch_action` | done |
| 0014 | To-Do Keeper | `tasks` | `plugins/tasks/skills.py` | `manage_todo` | done |
| 0015 | Priority Sorter | `tasks` | `plugins/tasks/skills.py` | `sort_tasks_by_priority` | done |
| 0016 | Task Breaker | `tasks` | `plugins/tasks/skills.py` | `break_down_task` | done |
| 0017 | Due Today Reader | `tasks` | `plugins/tasks/skills.py` | `read_due_today` | done |
| 0018 | Task Roller | `tasks` | `plugins/tasks/skills.py` | `roll_unfinished_tasks` | done |
| 0019 | Shopping List Keeper | `tasks` | `plugins/tasks/skills.py` | `manage_shopping_list` | done |
| 0020 | Restock Noter | `tasks` | `plugins/tasks/skills.py` | `note_restock` | done |
| 0021 | Voice Note Taker | `personal_notes` | `plugins/personal_notes/skills.py` | `take_voice_note` | done |
| 0022 | Note Searcher | `personal_notes` | `plugins/personal_notes/skills.py` | `search_notes` | done |
| 0023 | Note Cleaner | `personal_notes` | `plugins/personal_notes/skills.py` | `clean_note` | done |
| 0024 | Journal Prompter | `personal_notes` | `plugins/personal_notes/skills.py` | `journal_entry` | done |
| 0025 | Memory Lane Guide | `personal_notes` | `plugins/personal_notes/skills.py` | `memory_lane` | done |
| 0026 | Morning Briefer | `briefings` | `plugins/briefings/skills.py` | `morning_briefing` | partial |
| 0027 | Evening Briefer | `briefings` | `plugins/briefings/skills.py` | `evening_briefing` | done |
| 0028 | Weekly Planner | `briefings` | `plugins/briefings/skills.py` | `weekly_planner` | done |
| 0029 | Goal Coach | `habits` | `plugins/habits/skills.py` | `manage_goals` | done |
| 0030 | Habit Coach | `habits` | `plugins/habits/skills.py` | `track_habit` | done |
| 0031 | Pomodoro Timer | `habits` | `plugins/habits/skills.py` | `pomodoro_timer` | done |
| 0032 | Distraction Blocker | `briefings` | `plugins/briefings/skills.py` | `distraction_blocker` | partial |
| 0033 | Routine Runner | `briefings` | `plugins/briefings/skills.py` | `run_routine` | done |
| 0034 | Work Mode Starter | `briefings` | `plugins/briefings/skills.py` | `start_work_mode` | partial |
| 0035 | Bedtime Routine Runner | `briefings` | `plugins/briefings/skills.py` | `bedtime_routine` | partial |
| 0036 | Birthday Keeper | `memory` | `plugins/memory/skills.py` | `birthday_keeper` | done |
| 0037 | Gift Advisor | `memory` | `plugins/memory/skills.py` | `gift_advisor` | done |
| 0038 | Contact Saver | `memory` | `plugins/memory/skills.py` | `manage_contacts` | done |
| 0039 | Relationship Memory | `memory` | `plugins/memory/skills.py` | `relationship_memory` | done |
| 0040 | Fact Memory | `memory` | `plugins/memory/skills.py` | `fact_memory` | done |
| 0041 | Forget Command | `memory` | `plugins/memory/skills.py` | `forget_memory` | done |
| 0042 | Item Location Memory | `memory` | `plugins/memory/skills.py` | `item_location_memory` | done |
| 0043 | Password Reminder | `memory` | `plugins/memory/skills.py` | `open_password_manager` | partial |
| 0044 | Document Keeper | `memory` | `plugins/memory/skills.py` | `document_expiry_keeper` | done |
| 0045 | Bill Reminder | `reminders` | `plugins/reminders/skills.py` | `set_bill_reminder` | done |
| 0046 | Free Trial Guard | `reminders` | `plugins/reminders/skills.py` | `set_trial_guard` | done |
| 0047 | Deadline Guard | `reminders` | `plugins/reminders/skills.py` | `deadline_countdown` | done |
| 0048 | Party Planner | `briefings` | `plugins/briefings/skills.py` | `plan_party` | done |
| 0049 | Invitation Sender | `briefings` | `plugins/briefings/skills.py` | `send_invitation` / `track_invitation_rsvp` | done |
| 0050 | Meal Planner | `cooking` | `plugins/cooking/skills.py` | `plan_weekly_meals` | done |
| 0051 | Grocery List Builder | `cooking` | `plugins/cooking/skills.py` | `build_grocery_list` | done |
| 0052 | Cooking Step Reader | `cooking` | `plugins/cooking/skills.py` | `read_recipe_step` | done |
| 0053 | Recipe Scaler | `cooking` | `plugins/cooking/skills.py` | `scale_recipe` | done |
| 0054 | Fridge Chef | `cooking` | `plugins/cooking/skills.py` | `fridge_chef` | done |
| 0055 | Kitchen Helper | `cooking` | `plugins/cooking/skills.py` | `convert_kitchen_units` | done |
| 0056 | Laundry Helper | `household` | `plugins/household/skills.py` | `laundry_helper` | done |
| 0057 | Cleaning Planner | `household` | `plugins/household/skills.py` | `cleaning_planner` | done |
| 0058 | Packing Helper | `household` | `plugins/household/skills.py` | `packing_helper` | done |
| 0059 | Move Planner | `household` | `plugins/household/skills.py` | `move_planner` | done |
| 0060 | Wardrobe Advisor | `household` | `plugins/household/skills.py` | `wardrobe_advisor` | done |
| 0061 | Pros and Cons Weigher | `utilities` | `plugins/utilities/skills.py` | `pros_cons_weigher` | done |
| 0062 | Random Picker | `utilities` | `plugins/utilities/skills.py` | `random_picker` | done |
| 0063 | Daily Quote Giver | `utilities` | `plugins/utilities/skills.py` | `daily_quote` | done |
| 0064 | Energy Planner | `briefings` | `plugins/briefings/skills.py` | `energy_planner` | done |
| 0065 | Etiquette Advisor | `utilities` | `plugins/utilities/skills.py` | `etiquette_advisor` | done |
| 0066 | Name Pronouncer | `utilities` | `plugins/utilities/skills.py` | `name_pronouncer` | done |
| 0067 | Spelling Helper | `utilities` | `plugins/utilities/skills.py` | `spelling_helper` | done |
| 0068 | Dictionary | `utilities` | `plugins/utilities/skills.py` | `dictionary_lookup` | partial |
| 0069 | Thesaurus | `utilities` | `plugins/utilities/skills.py` | `thesaurus_lookup` | partial |
| 0070 | Unit Converter | `utilities` | `plugins/utilities/skills.py` | `unit_converter` | done |
| 0071 | Currency Converter | `utilities` | `plugins/utilities/skills.py` | `currency_converter` | partial |
| 0072 | World Clock | `core` | `plugins/core/actions.py` | `get_time` | done |
| 0073 | Time Zone Meeting Planner | `utilities` | `plugins/utilities/skills.py` | `timezone_meeting_planner` | done |
| 0074 | Calculator | `utilities` | `plugins/utilities/skills.py` | `voice_calculator` | done |
| 0075 | Date Calculator | `utilities` | `plugins/utilities/skills.py` | `date_calculator` | done |
| 0076 | Age Calculator | `utilities` | `plugins/utilities/skills.py` | `age_calculator` | done |
| 0077 | Tip Calculator | `utilities` | `plugins/utilities/skills.py` | `tip_calculator` | done |
| 0078 | Holiday Checker | `utilities` | `plugins/utilities/skills.py` | `holiday_checker` | partial |
| 0079 | Anniversary Planner | `briefings` | `plugins/briefings/skills.py` | `plan_anniversary` | done |
| 0080 | Calendar Importer | `calendar` | `plugins/calendar/skills.py` | `import_calendar_ics` | done |
| 0081 | Pickup Reminder | `reminders` | `plugins/reminders/skills.py` | `set_pickup_reminder` | done |
| 0082 | Medicine Reminder | `health_reminders` | `plugins/health_reminders/skills.py` | `medicine_reminder` | done |
| 0083 | Water Reminder | `health_reminders` | `plugins/health_reminders/skills.py` | `water_reminder` | done |
| 0084 | Posture Reminder | `health_reminders` | `plugins/health_reminders/skills.py` | `posture_reminder` | done |
| 0085 | Eye Care Reminder | `health_reminders` | `plugins/health_reminders/skills.py` | `eye_care_reminder` | done |
| 0086 | Sleep Coach | `habits` | `plugins/habits/skills.py` | `sleep_coach` | done |
| 0087 | Plant Carer | `household` | `plugins/household/skills.py` | `plant_carer` | done |
| 0088 | Pet Carer | `household` | `plugins/household/skills.py` | `pet_carer` | done |
| 0089 | Car Care Reminder | `household` | `plugins/household/skills.py` | `car_care_reminder` | done |
| 0090 | Home Maintenance Reminder | `household` | `plugins/household/skills.py` | `home_maintenance_reminder` | done |
| 0091 | Manual Finder | `household` | `plugins/household/skills.py` | `manual_finder` | done |
| 0092 | Document Vault | `memory` | `plugins/memory/skills.py` | `document_vault` | done |
| 0093 | Errand Batcher | `household` | `plugins/household/skills.py` | `errand_batcher` | done |
| 0094 | Daily Tip Giver | `utilities` | `plugins/utilities/skills.py` | `daily_tip` | done |
| 0095 | Word of the Day | `utilities` | `plugins/utilities/skills.py` | `word_of_the_day` | done |
| 0096 | Family Calendar Keeper | `calendar` | `plugins/calendar/skills.py` | `manage_family_calendar` | done |
| 0097 | Chore Reward Tracker | `tasks` | `plugins/tasks/skills.py` | `chore_reward_tracker` | done |
| 0098 | Guest Helper | `privacy` | `plugins/privacy/skills.py` | `guest_wifi_helper` | done |
| 0099 | Voice Profile Manager | `privacy` | `plugins/privacy/skills.py` | `voice_profile_manager` | done |
| 0100 | Privacy Switch | `privacy` | `plugins/privacy/skills.py` | `privacy_switch` | partial |
