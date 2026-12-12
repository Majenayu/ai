"""Section 1 skills for household chores, laundry, packing, moving, wardrobe, and maintenance."""

from datetime import date, timedelta
import json
import os
from typing import Any
from urllib.parse import quote_plus

from sunday.plugins import PluginContext, PluginResult, skill


_LAUNDRY_GUIDES = {
    "coffee": "Blot immediately with cold water, apply mild liquid detergent or vinegar-water mix, let sit 10 minutes, and wash cold.",
    "grease": "Sprinkle baking soda or cornstarch to absorb oil, brush off, rub dish soap gently, and wash warm as label allows.",
    "ink": "Place paper towel underneath, dab with rubbing alcohol using a cotton swab, rinse cold, and wash.",
    "wine": "Blot (never rub), cover with salt or club soda, rinse cold, and treat with enzyme detergent.",
    "hand wash": "Wash gently in cool water under 30C; do not wring or machine agitate.",
    "do not bleach": "Triangle with an X means avoid chlorine and oxygen bleach.",
    "tumble dry low": "Circle inside square with one dot means machine dry on low heat only.",
}

_ERRAND_ZONES = {
    "grocery": ("supermarket", "groceries", "milk", "bread", "produce", "vegetables", "fruit"),
    "pharmacy": ("pharmacy", "medicine", "prescription", "vitamins"),
    "post_bank": ("post office", "parcel", "package", "mail", "bank", "atm"),
    "hardware_home": ("hardware", "lightbulb", "paint", "filter", "plant"),
}


def _load_state(ctx: PluginContext, shared: bool = False) -> dict[str, Any]:
    path = ctx.storage_path("household_shared.json") if shared else ctx.profile_storage_path("household.json")
    if not path.is_file():
        return {"chores": [], "members": [], "offset": 0, "move": [], "plants": [], "pets": [], "cars": [], "home": [], "manuals": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def _save_state(ctx: PluginContext, state: dict[str, Any], shared: bool = False) -> None:
    path = ctx.storage_path("household_shared.json") if shared else ctx.profile_storage_path("household.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp, path)


@skill(
    ability_id="0056",
    name="laundry_helper",
    description="Explains care labels and stain removal.",
    triggers=["how do I remove a coffee stain"],
    parameters={
        "type": "object",
        "properties": {"topic": {"type": "string", "minLength": 1, "maxLength": 120}},
        "required": ["topic"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def laundry_helper(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    topic = params["topic"].strip().casefold()
    for key, advice in _LAUNDRY_GUIDES.items():
        if key in topic:
            return PluginResult(True, advice, advice, {"topic": key})
    advice = f"For '{params['topic']}': check the garment care tag first, pre-treat gently in cold water, and avoid heat drying until the stain lifts."
    return PluginResult(True, advice, advice, {"topic": topic})


@skill(
    ability_id="0057",
    name="cleaning_planner",
    description="Rotates household chores among family members.",
    triggers=["show this week's chore rotation"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["setup", "rotate", "list"]},
            "chores": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 80}, "maxItems": 30},
            "members": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 80}, "maxItems": 20},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def cleaning_planner(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    state = _load_state(ctx, shared=True)
    if action == "setup":
        chores = [c.strip() for c in params.get("chores", []) if c.strip()]
        members = [m.strip() for m in params.get("members", []) if m.strip()]
        if not chores or not members:
            return PluginResult(False, "Please provide both chores and family members.", "Missing chores or members.")
        state["chores"] = chores
        state["members"] = members
        state["offset"] = 0
        _save_state(ctx, state, shared=True)
    elif action == "rotate":
        if not state.get("chores") or not state.get("members"):
            return PluginResult(False, "Set up chores and members first.", "Not configured.")
        state["offset"] = (int(state.get("offset", 0)) + 1) % len(state["members"])
        _save_state(ctx, state, shared=True)
    chores = state.get("chores", [])
    members = state.get("members", [])
    if not chores or not members:
        return PluginResult(True, "No chore rotation configured yet.", "No rotation.", {"assignments": []})
    offset = int(state.get("offset", 0))
    assignments = [{"chore": chore, "member": members[(idx + offset) % len(members)]} for idx, chore in enumerate(chores)]
    text = "; ".join(f"{a['chore']}: {a['member']}" for a in assignments)
    return PluginResult(True, f"Chore assignments: {text}.", text, {"assignments": assignments})


@skill(
    ability_id="0058",
    name="packing_helper",
    description="Builds a packing list for a trip and its weather.",
    triggers=["build a packing list for a 4 day business trip"],
    parameters={
        "type": "object",
        "properties": {
            "destination": {"type": "string", "minLength": 1, "maxLength": 120},
            "days": {"type": "integer", "minimum": 1, "maximum": 90},
            "weather": {"type": "string", "enum": ["cold", "mild", "hot", "rainy"]},
            "trip_type": {"type": "string", "enum": ["leisure", "business"]},
        },
        "required": ["destination"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def packing_helper(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    dest = params["destination"].strip()
    days = int(params.get("days", 3))
    weather = params.get("weather", "mild")
    trip_type = params.get("trip_type", "leisure")
    items = [f"{days}x tops", f"{days}x underwear & socks", "Toiletries", "Phone charger", "ID / travel tickets"]
    if weather == "cold":
        items += ["Warm coat", "Sweater", "Gloves"]
    elif weather == "rainy":
        items += ["Rain jacket", "Compact umbrella", "Waterproof shoes"]
    elif weather == "hot":
        items += ["Sunglasses", "Sunscreen", "Light breathable clothes"]
    if trip_type == "business":
        items += ["Laptop & charger", "Business attire"]
    text = ", ".join(items)
    speech = f"Packing list for {days} day(s) in {dest} ({weather}, {trip_type}): {text}."
    return PluginResult(True, speech, speech, {"items": items})


@skill(
    ability_id="0059",
    name="move_planner",
    description="Plans a house move step by step.",
    triggers=["check my house move checklist"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["init", "complete", "status"]},
            "move_date": {"type": "string", "minLength": 8, "maxLength": 32},
            "step": {"type": "string", "minLength": 1, "maxLength": 160},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def move_planner(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    state = _load_state(ctx)
    if action == "init":
        default_steps = [
            {"step": "Declutter and donate unused items", "done": False},
            {"step": "Book movers or moving truck", "done": False},
            {"step": "Gather boxes and packing tape", "done": False},
            {"step": "Update postal address and utilities", "done": False},
            {"step": "Pack essentials overnight bag", "done": False},
        ]
        state["move"] = default_steps
        state["move_date"] = params.get("move_date", "")
        _save_state(ctx, state)
        return PluginResult(True, f"Created a {len(default_steps)}-step house move checklist.", "Move checklist created.", {"steps": default_steps})
    steps = state.get("move", [])
    if action == "complete":
        target = params.get("step", "").strip().casefold()
        for item in steps:
            if target and target in item["step"].casefold():
                item["done"] = True
        _save_state(ctx, state)
    pending = [s["step"] for s in steps if not s["done"]]
    if not steps:
        return PluginResult(True, "No move checklist initialized yet.", "No move plan.", {"steps": []})
    speech = f"{len(pending)} move step(s) remaining" + (f"; next: {pending[0]}." if pending else "; all done!")
    return PluginResult(True, speech, speech, {"steps": steps, "pending": pending})


@skill(
    ability_id="0060",
    name="wardrobe_advisor",
    description="Suggests outfits for weather and occasion.",
    triggers=["what should I wear today"],
    parameters={
        "type": "object",
        "properties": {
            "temp_c": {"type": "number", "minimum": -50, "maximum": 60},
            "rain": {"type": "boolean"},
            "occasion": {"type": "string", "enum": ["casual", "work", "formal", "workout"]},
        },
        "required": [],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def wardrobe_advisor(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    temp = float(params.get("temp_c", 22))
    rain = bool(params.get("rain", False))
    occasion = params.get("occasion", "casual")
    base = {
        "casual": "jeans or chinos with a comfortable shirt",
        "work": "tailored trousers and a collared shirt or blouse",
        "formal": "a suit or formal dress with dress shoes",
        "workout": "breathable athletic wear and running shoes",
    }[occasion]
    layer = "Add a warm coat and scarf" if temp < 12 else ("Bring a light jacket" if temp < 20 else "Light single layer is ideal")
    rain_note = ", plus an umbrella or waterproof outer layer" if rain else ""
    speech = f"For {occasion} at {temp:g}C: wear {base}. {layer}{rain_note}."
    return PluginResult(True, speech, speech, {"temp_c": temp, "occasion": occasion, "rain": rain})


@skill(
    ability_id="0087",
    name="plant_carer",
    description="Reminds you to water plants.",
    triggers=["check which plants need water"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["add", "water", "check"]},
            "plant": {"type": "string", "minLength": 1, "maxLength": 100},
            "interval_days": {"type": "integer", "minimum": 1, "maximum": 90},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files", "notifications"],
)
def plant_carer(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    state = _load_state(ctx)
    plants = state.setdefault("plants", [])
    today = date.today()
    if action == "add":
        name = params.get("plant", "").strip()
        if not name:
            return PluginResult(False, "Please name the plant.", "Missing plant name.")
        interval = int(params.get("interval_days", 3))
        plants.append({"plant": name, "interval_days": interval, "next_water": (today + timedelta(days=interval)).isoformat()})
        _save_state(ctx, state)
        return PluginResult(True, f"Added {name} to water every {interval} day(s).", f"Added {name}.")
    if action == "water":
        name = params.get("plant", "").strip().casefold()
        for p in plants:
            if p["plant"].casefold() == name:
                p["next_water"] = (today + timedelta(days=p["interval_days"])).isoformat()
                _save_state(ctx, state)
                return PluginResult(True, f"Logged watering for {p['plant']}. Next due {p['next_water']}.", "Watered.")
        return PluginResult(False, "Plant not found.", "Plant not found.")
    due = [p["plant"] for p in plants if date.fromisoformat(p["next_water"]) <= today]
    speech = f"Plants needing water today: {', '.join(due)}." if due else "All tracked plants are hydrated."
    return PluginResult(True, speech, speech, {"due": due, "plants": plants})


def _append_care_item(ctx: PluginContext, bucket: str, fields: dict[str, Any], label: str) -> PluginResult:
    state = _load_state(ctx)
    items = state.setdefault(bucket, [])
    items.append(fields)
    _save_state(ctx, state)
    return PluginResult(True, f"Saved {label} reminder.", f"Saved {label}.", {bucket: items})


@skill(
    ability_id="0088",
    name="pet_carer",
    description="Reminds you about pet food, walks, and vet visits.",
    triggers=["check my pet care reminders"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["add", "list"]},
            "pet_name": {"type": "string", "minLength": 1, "maxLength": 80},
            "task": {"type": "string", "minLength": 1, "maxLength": 160},
            "due_date": {"type": "string", "minLength": 8, "maxLength": 32},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files", "notifications"],
)
def pet_carer(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    if params["action"] == "add":
        pet = params.get("pet_name", "Pet").strip()
        task = params.get("task", "").strip()
        if not task:
            return PluginResult(False, "Please specify the pet care task.", "Missing task.")
        return _append_care_item(ctx, "pets", {"pet": pet, "task": task, "due_date": params.get("due_date", "")}, f"{pet}: {task}")
    items = _load_state(ctx).get("pets", [])
    if not items:
        return PluginResult(True, "No pet care reminders saved.", "No pet reminders.", {"pets": []})
    text = "; ".join(f"{i['pet']} - {i['task']}" for i in items)
    return PluginResult(True, f"Pet care: {text}.", text, {"pets": items})


@skill(
    ability_id="0089",
    name="car_care_reminder",
    description="Reminds you about servicing and insurance renewals.",
    triggers=["check car care reminders"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["add", "check"]},
            "item": {"type": "string", "minLength": 1, "maxLength": 120},
            "due_date": {"type": "string", "minLength": 8, "maxLength": 32},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files", "notifications"],
)
def car_care_reminder(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    if params["action"] == "add":
        item = params.get("item", "").strip()
        due = params.get("due_date", "").strip()
        if not item or not due:
            return PluginResult(False, "Please specify car care item and due date.", "Missing fields.")
        return _append_care_item(ctx, "cars", {"item": item, "due_date": due}, f"car {item}")
    items = _load_state(ctx).get("cars", [])
    if not items:
        return PluginResult(True, "No car care reminders saved.", "No car reminders.", {"cars": []})
    text = "; ".join(f"{i['item']} ({i['due_date']})" for i in items)
    return PluginResult(True, f"Car care: {text}.", text, {"cars": items})


@skill(
    ability_id="0090",
    name="home_maintenance_reminder",
    description="Reminds you about filters, pest control, and repairs.",
    triggers=["check home maintenance reminders"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["add", "check"]},
            "task": {"type": "string", "minLength": 1, "maxLength": 120},
            "due_date": {"type": "string", "minLength": 8, "maxLength": 32},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files", "notifications"],
)
def home_maintenance_reminder(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    if params["action"] == "add":
        task = params.get("task", "").strip()
        due = params.get("due_date", "").strip()
        if not task or not due:
            return PluginResult(False, "Please specify maintenance task and due date.", "Missing fields.")
        return _append_care_item(ctx, "home", {"task": task, "due_date": due}, f"home {task}")
    items = _load_state(ctx).get("home", [])
    if not items:
        return PluginResult(True, "No home maintenance reminders saved.", "No home reminders.", {"home": []})
    text = "; ".join(f"{i['task']} ({i['due_date']})" for i in items)
    return PluginResult(True, f"Home maintenance: {text}.", text, {"home": items})


@skill(
    ability_id="0091",
    name="manual_finder",
    description="Finds the user manual for any device you own.",
    triggers=["find the manual for my washing machine"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["find", "save"]},
            "device": {"type": "string", "minLength": 1, "maxLength": 120},
            "location": {"type": "string", "minLength": 1, "maxLength": 400},
        },
        "required": ["device"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def manual_finder(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    device = params["device"].strip()
    state = _load_state(ctx)
    manuals = state.setdefault("manuals", {})
    if params.get("action") == "save":
        loc = params.get("location", "").strip()
        if not loc:
            return PluginResult(False, "Please provide the manual path or URL.", "Missing location.")
        manuals[device.casefold()] = {"device": device, "location": loc}
        _save_state(ctx, state)
        return PluginResult(True, f"Saved manual location for {device}.", f"Saved {device}: {loc}")
    saved = manuals.get(device.casefold())
    if saved:
        return PluginResult(True, f"Manual for {saved['device']}: {saved['location']}.", saved["location"], saved)
    query_url = f"https://duckduckgo.com/?q={quote_plus(device + ' user manual pdf')}"
    speech = f"No local manual saved for {device}; search link prepared."
    return PluginResult(True, f"{speech} {query_url}", query_url, {"search_url": query_url})


@skill(
    ability_id="0093",
    name="errand_batcher",
    description="Groups errands into one efficient trip.",
    triggers=["batch my errands for today"],
    parameters={
        "type": "object",
        "properties": {
            "errands": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 160}, "minItems": 1, "maxItems": 30}
        },
        "required": ["errands"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def errand_batcher(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    groups: dict[str, list[str]] = {}
    for errand in params["errands"]:
        lower = errand.casefold()
        zone = "other"
        for candidate, keywords in _ERRAND_ZONES.items():
            if any(kw in lower for kw in keywords):
                zone = candidate
                break
        groups.setdefault(zone, []).append(errand.strip())
    summary = "; ".join(f"{zone.replace('_', ' ')}: {', '.join(items)}" for zone, items in groups.items())
    return PluginResult(True, f"Batched errands by stop: {summary}.", summary, {"groups": groups})
