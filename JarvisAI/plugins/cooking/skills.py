"""Section 1 skills for meal planning, recipes, and kitchen conversions."""

import json
import os
from typing import Any

from sunday.plugins import PluginContext, PluginResult, skill


_DISH_INGREDIENTS = {
    "vegetable pasta": ["pasta", "tomatoes", "garlic", "olive oil", "basil"],
    "omelette": ["eggs", "milk", "cheese", "spinach", "butter"],
    "stir fry": ["rice", "bell pepper", "soy sauce", "garlic", "tofu"],
    "lentil soup": ["lentils", "carrots", "onion", "garlic", "vegetable broth"],
    "grilled cheese": ["bread", "cheese", "butter"],
    "oatmeal bowl": ["oats", "milk", "banana", "honey"],
    "chickpea salad": ["chickpeas", "cucumber", "tomatoes", "lemon", "olive oil"],
}

_VOLUME_ML = {"tsp": 4.92892, "tbsp": 14.7868, "cup": 236.588, "cups": 236.588, "ml": 1.0, "l": 1000.0}
_MASS_G = {"g": 1.0, "kg": 1000.0, "oz": 28.3495, "lb": 453.592}


def _load_state(ctx: PluginContext) -> dict[str, Any]:
    path = ctx.profile_storage_path("cooking_state.json")
    if not path.is_file():
        return {"meal_plan": {}, "recipe": {"title": "", "steps": [], "index": 0}}
    return json.loads(path.read_text(encoding="utf-8"))


def _save_state(ctx: PluginContext, state: dict[str, Any]) -> None:
    path = ctx.profile_storage_path("cooking_state.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp, path)


@skill(
    ability_id="0050",
    name="plan_weekly_meals",
    description="Plans weekly meals from foods you like.",
    triggers=["plan my meals for the week"],
    parameters={
        "type": "object",
        "properties": {
            "favorites": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 120}, "maxItems": 20},
            "diet": {"type": "string", "minLength": 1, "maxLength": 60},
        },
        "required": [],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def plan_weekly_meals(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    pool = [item.strip() for item in params.get("favorites", []) if item.strip()] or list(_DISH_INGREDIENTS.keys())
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    plan = {day: pool[idx % len(pool)] for idx, day in enumerate(days)}
    state = _load_state(ctx)
    state["meal_plan"] = plan
    _save_state(ctx, state)
    summary = ", ".join(f"{d}: {m}" for d, m in plan.items())
    return PluginResult(True, f"Planned weekly meals: {summary}.", summary, {"meal_plan": plan})


@skill(
    ability_id="0051",
    name="build_grocery_list",
    description="Builds a grocery list from the meal plan.",
    triggers=["build a grocery list from my meal plan"],
    parameters={
        "type": "object",
        "properties": {"dishes": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 120}, "maxItems": 20}},
        "required": [],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def build_grocery_list(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    state = _load_state(ctx)
    dishes = params.get("dishes") or list(state.get("meal_plan", {}).values())
    if not dishes:
        return PluginResult(True, "No meal plan saved yet; plan weekly meals or pass dishes.", "No meals planned.", {"groceries": []})
    groceries = []
    seen = set()
    for dish in dishes:
        for ing in _DISH_INGREDIENTS.get(dish.strip().casefold(), [dish.strip()]):
            if ing.casefold() not in seen:
                seen.add(ing.casefold())
                groceries.append(ing)
    text = ", ".join(groceries)
    return PluginResult(True, f"Grocery list ({len(groceries)} items): {text}.", text, {"groceries": groceries})


@skill(
    ability_id="0052",
    name="read_recipe_step",
    description="Reads recipe steps aloud one at a time.",
    triggers=["read the next recipe step"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["load", "next", "prev", "repeat"]},
            "title": {"type": "string", "minLength": 1, "maxLength": 120},
            "steps": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 500}, "maxItems": 40},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def read_recipe_step(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    state = _load_state(ctx)
    recipe = state.setdefault("recipe", {"title": "", "steps": [], "index": 0})
    if action == "load":
        title = params.get("title", "Recipe").strip()
        steps = [s.strip() for s in params.get("steps", []) if s.strip()]
        if not steps:
            return PluginResult(False, "Please provide recipe steps to load.", "Missing steps.")
        recipe = {"title": title, "steps": steps, "index": 0}
        state["recipe"] = recipe
        _save_state(ctx, state)
        return PluginResult(True, f"Loaded {title} ({len(steps)} steps). Step 1: {steps[0]}", steps[0], recipe)
    steps = recipe.get("steps", [])
    if not steps:
        return PluginResult(False, "No recipe is currently loaded.", "No recipe loaded.")
    idx = int(recipe.get("index", 0))
    if action == "next":
        idx = min(len(steps) - 1, idx + 1)
    elif action == "prev":
        idx = max(0, idx - 1)
    recipe["index"] = idx
    state["recipe"] = recipe
    _save_state(ctx, state)
    speech = f"Step {idx + 1} of {len(steps)}: {steps[idx]}"
    return PluginResult(True, speech, speech, {"step_number": idx + 1, "total_steps": len(steps), "step": steps[idx]})


@skill(
    ability_id="0053",
    name="scale_recipe",
    description="Scales a recipe for more or fewer people.",
    triggers=["scale a 2-serving recipe for 6 people"],
    parameters={
        "type": "object",
        "properties": {
            "base_servings": {"type": "number", "minimum": 0.5, "maximum": 100},
            "target_servings": {"type": "number", "minimum": 0.5, "maximum": 100},
            "ingredients": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "minLength": 1, "maxLength": 80},
                        "amount": {"type": "number", "minimum": 0, "maximum": 100000},
                        "unit": {"type": "string", "minLength": 1, "maxLength": 30},
                    },
                    "required": ["name", "amount", "unit"],
                    "additionalProperties": False,
                },
                "minItems": 1,
                "maxItems": 40,
            },
        },
        "required": ["base_servings", "target_servings", "ingredients"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def scale_recipe(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    factor = float(params["target_servings"]) / float(params["base_servings"])
    scaled = [
        {"name": item["name"], "amount": round(float(item["amount"]) * factor, 2), "unit": item["unit"]}
        for item in params["ingredients"]
    ]
    text = ", ".join(f"{s['amount']:g} {s['unit']} {s['name']}" for s in scaled)
    speech = f"Scaled for {params['target_servings']:g} servings: {text}."
    return PluginResult(True, speech, speech, {"factor": factor, "ingredients": scaled})


@skill(
    ability_id="0054",
    name="fridge_chef",
    description="Suggests a dish from ingredients you have.",
    triggers=["what can I cook with eggs, spinach, and cheese"],
    parameters={
        "type": "object",
        "properties": {"ingredients": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 60}, "minItems": 1, "maxItems": 30}},
        "required": ["ingredients"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def fridge_chef(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    have = {item.strip().casefold() for item in params["ingredients"] if item.strip()}
    ranked = []
    for dish, reqs in _DISH_INGREDIENTS.items():
        matched = [r for r in reqs if r in have]
        if matched:
            missing = [r for r in reqs if r not in have]
            ranked.append({"dish": dish.title(), "matched": len(matched), "missing": missing})
    ranked.sort(key=lambda item: (len(item["missing"]), -item["matched"]))
    if not ranked:
        return PluginResult(True, "Try a quick stir-fry or soup with the ingredients you have.", "No exact match.", {"suggestions": []})
    top = ranked[0]
    miss_text = f" (missing {', '.join(top['missing'])})" if top["missing"] else " (you have everything!)"
    speech = f"You can make {top['dish']}{miss_text}."
    return PluginResult(True, speech, speech, {"suggestions": ranked[:3]})


@skill(
    ability_id="0055",
    name="convert_kitchen_units",
    description="Converts cooking units and temperatures.",
    triggers=["convert 350 F to C"],
    parameters={
        "type": "object",
        "properties": {
            "value": {"type": "number", "minimum": -100, "maximum": 100000},
            "from_unit": {"type": "string", "minLength": 1, "maxLength": 20},
            "to_unit": {"type": "string", "minLength": 1, "maxLength": 20},
        },
        "required": ["value", "from_unit", "to_unit"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def convert_kitchen_units(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    val = float(params["value"])
    src = params["from_unit"].strip().casefold()
    dst = params["to_unit"].strip().casefold()
    if src in {"c", "celsius"} and dst in {"f", "fahrenheit"}:
        out = round(val * 9.0 / 5.0 + 32.0, 2)
    elif src in {"f", "fahrenheit"} and dst in {"c", "celsius"}:
        out = round((val - 32.0) * 5.0 / 9.0, 2)
    elif src in _VOLUME_ML and dst in _VOLUME_ML:
        out = round(val * _VOLUME_ML[src] / _VOLUME_ML[dst], 3)
    elif src in _MASS_G and dst in _MASS_G:
        out = round(val * _MASS_G[src] / _MASS_G[dst], 3)
    else:
        return PluginResult(False, f"Cannot convert between {src} and {dst}.", "Incompatible units.")
    speech = f"{val:g} {params['from_unit']} is {out:g} {params['to_unit']}."
    return PluginResult(True, speech, speech, {"value": out, "unit": params["to_unit"]})
