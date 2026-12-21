"""Section 1 skills for everyday utilities, converters, calculators, and reference."""

import ast
from datetime import date, datetime, timedelta, timezone
import operator
import random
import re
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests

from sunday.plugins import PluginContext, PluginResult, skill


_QUOTES = (
    "Small consistent steps beat occasional bursts of effort.",
    "Clarity precedes mastery: start with the next concrete action.",
    "Done is better than waiting for perfect.",
    "Protect your attention like your most valuable resource.",
)

_DAILY_TIPS = (
    "Press Win+V on Windows to open clipboard history when enabled.",
    "Use the 2-minute rule: if a small task takes under two minutes, do it immediately.",
    "Store spare keys and chargers in one fixed spot so you never search twice.",
    "Batch similar errands in one loop to save both fuel and time.",
)

_WORDS_OF_DAY = (
    ("lucid", "expressed clearly; easy to understand", "She gave a lucid explanation of the design."),
    ("pragmatic", "dealing with things sensibly and realistically", "We took a pragmatic approach to the deadline."),
    ("resilient", "able to recover quickly from difficulties", "The local cache keeps the calendar resilient offline."),
    ("concise", "giving a lot of information clearly and in a few words", "Keep spoken replies concise."),
)

_FALLBACK_DICT = {
    "concise": ("giving a lot of information clearly and briefly", ["brief", "succinct", "terse"], ["verbose", "wordy"]),
    "serendipity": ("the occurrence of finding valuable things by chance", ["fortuity", "luck"], ["misfortune"]),
}

_LENGTH_M = {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0, "in": 0.0254, "ft": 0.3048, "yd": 0.9144, "mi": 1609.344, "mile": 1609.344, "miles": 1609.344}
_MASS_G = {"mg": 0.001, "g": 1.0, "kg": 1000.0, "oz": 28.349523125, "lb": 453.59237, "lbs": 453.59237}
_VOL_ML = {"ml": 1.0, "l": 1000.0, "tsp": 4.92892, "tbsp": 14.7868, "cup": 236.588, "gal": 3785.41}

_COMMON_HOLIDAYS = {
    "US": [("01-01", "New Year's Day"), ("07-04", "Independence Day"), ("11-11", "Veterans Day"), ("12-25", "Christmas Day")],
    "IN": [("01-26", "Republic Day"), ("08-15", "Independence Day"), ("10-02", "Gandhi Jayanti"), ("12-25", "Christmas Day")],
    "GB": [("01-01", "New Year's Day"), ("12-25", "Christmas Day"), ("12-26", "Boxing Day")],
}

_BIN_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _safe_eval_math(expr: str) -> float:
    cleaned = expr.strip().lower()
    pct_match = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*(?:%|percent)\s+of\s+(-?\d+(?:\.\d+)?)", cleaned)
    if pct_match:
        return (float(pct_match.group(1)) / 100.0) * float(pct_match.group(2))
    cleaned = cleaned.replace("^", "**")
    node = ast.parse(cleaned, mode="eval").body

    def _eval(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return float(n.value)
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN_OPS:
            return float(_BIN_OPS[type(n.op)](_eval(n.left), _eval(n.right)))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _UNARY_OPS:
            return float(_UNARY_OPS[type(n.op)](_eval(n.operand)))
        raise ValueError("Unsupported math expression.")

    return _eval(node)


@skill(
    ability_id="0061",
    name="pros_cons_weigher",
    description="Weighs pros and cons with you.",
    triggers=["weigh pros and cons of remote work"],
    parameters={
        "type": "object",
        "properties": {
            "topic": {"type": "string", "minLength": 1, "maxLength": 160},
            "pros": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 200}, "maxItems": 20},
            "cons": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 200}, "maxItems": 20},
        },
        "required": ["topic"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def pros_cons_weigher(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    pros = params.get("pros", [])
    cons = params.get("cons", [])
    topic = params["topic"].strip()
    lean = "Pros currently outnumber cons" if len(pros) > len(cons) else ("Cons currently outnumber pros" if len(cons) > len(pros) else "Pros and cons are evenly balanced")
    speech = f"For {topic}: {len(pros)} pro(s) and {len(cons)} con(s). {lean}."
    return PluginResult(True, speech, speech, {"topic": topic, "pros": pros, "cons": cons})


@skill(
    ability_id="0062",
    name="random_picker",
    description="Flips a coin or picks randomly when you cannot decide.",
    triggers=["flip a coin"],
    parameters={
        "type": "object",
        "properties": {
            "mode": {"type": "string", "enum": ["coin", "dice", "choice"]},
            "options": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 120}, "maxItems": 50},
            "sides": {"type": "integer", "minimum": 2, "maximum": 1000},
        },
        "required": [],
        "additionalProperties": False,
    },
    permissions=[],
)
def random_picker(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    mode = params.get("mode", "choice" if params.get("options") else "coin")
    if mode == "coin":
        pick = random.choice(["Heads", "Tails"])
        return PluginResult(True, f"Coin flip: {pick}.", pick, {"result": pick})
    if mode == "dice":
        sides = int(params.get("sides", 6))
        roll = random.randint(1, sides)
        return PluginResult(True, f"Rolled a {roll} on a {sides}-sided die.", str(roll), {"result": roll})
    options = [o.strip() for o in params.get("options", []) if o.strip()]
    if not options:
        return PluginResult(False, "Please provide options to pick from.", "No options.")
    pick = random.choice(options)
    return PluginResult(True, f"I picked: {pick}.", pick, {"result": pick})


@skill(
    ability_id="0063",
    name="daily_quote",
    description="Shares a motivating quote each morning.",
    triggers=["give me a daily quote"],
    parameters={"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    permissions=[],
)
def daily_quote(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    quote_text = _QUOTES[date.today().toordinal() % len(_QUOTES)]
    return PluginResult(True, quote_text, quote_text, {"quote": quote_text})


@skill(
    ability_id="0065",
    name="etiquette_advisor",
    description="Advises on polite replies and customs.",
    triggers=["how do I politely decline an invite"],
    parameters={
        "type": "object",
        "properties": {"situation": {"type": "string", "minLength": 1, "maxLength": 200}},
        "required": ["situation"],
        "additionalProperties": False,
    },
    permissions=[],
)
def etiquette_advisor(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    sit = params["situation"].strip().casefold()
    if "decline" in sit or "no" in sit:
        reply = "Thank them warmly, state clearly that you cannot make it without over-explaining, and suggest catching up another time if desired."
    elif "late" in sit:
        reply = "Message as soon as you realize, apologize briefly without excuses, and give an accurate updated arrival time."
    else:
        reply = f"For '{params['situation']}': keep your tone warm, direct, and appreciative, and respect the other person's time."
    return PluginResult(True, reply, reply)


@skill(
    ability_id="0066",
    name="name_pronouncer",
    description="Says names and words correctly.",
    triggers=["how do you pronounce Siobhan"],
    parameters={
        "type": "object",
        "properties": {"word": {"type": "string", "minLength": 1, "maxLength": 100}},
        "required": ["word"],
        "additionalProperties": False,
    },
    permissions=[],
)
def name_pronouncer(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    word = params["word"].strip()
    overrides = {"siobhan": "shiv-AWN", "nginx": "engine-X", "gif": "giff or jiff"}
    phonetic = overrides.get(word.casefold()) or "-".join(re.findall(r"[^aeiouy]*[aeiouy]+(?:[^aeiouy](?![aeiouy]))?", word, flags=re.I) or [word])
    speech = f"{word} is pronounced: {phonetic}."
    return PluginResult(True, speech, speech, {"word": word, "phonetic": phonetic})


@skill(
    ability_id="0067",
    name="spelling_helper",
    description="Spells any word letter by letter.",
    triggers=["how do you spell rhythm"],
    parameters={
        "type": "object",
        "properties": {"word": {"type": "string", "minLength": 1, "maxLength": 100}},
        "required": ["word"],
        "additionalProperties": False,
    },
    permissions=[],
)
def spelling_helper(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    word = params["word"].strip()
    letters = ", ".join(word.upper())
    speech = f"{word} is spelled: {letters}."
    return PluginResult(True, speech, speech, {"letters": list(word)})


def _dictionary_api(word: str) -> dict[str, Any] | None:
    try:
        resp = requests.get(f"https://api.dictionaryapi.dev/api/v2/entries/en/{quote(word)}", timeout=3.0)
        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, list) and data:
                return data[0]
    except requests.RequestException:
        return None
    return None


@skill(
    ability_id="0068",
    name="dictionary_lookup",
    description="Defines words and gives examples.",
    triggers=["define serendipity"],
    parameters={
        "type": "object",
        "properties": {"word": {"type": "string", "minLength": 1, "maxLength": 80}},
        "required": ["word"],
        "additionalProperties": False,
    },
    permissions=["network"],
)
def dictionary_lookup(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    word = params["word"].strip()
    entry = _dictionary_api(word)
    if entry:
        meanings = entry.get("meanings", [])
        if meanings and meanings[0].get("definitions"):
            defn = meanings[0]["definitions"][0].get("definition", "")
            ex = meanings[0]["definitions"][0].get("example", "")
            speech = f"{word}: {defn}" + (f" Example: {ex}" if ex else "")
            return PluginResult(True, speech, speech, {"word": word, "definition": defn, "example": ex})
    fb = _FALLBACK_DICT.get(word.casefold())
    if fb:
        return PluginResult(True, f"{word}: {fb[0]}.", fb[0], {"word": word, "definition": fb[0]})
    return PluginResult(False, f"Could not find a definition for '{word}' right now.", "Definition unavailable.")


@skill(
    ability_id="0069",
    name="thesaurus_lookup",
    description="Gives synonyms and antonyms.",
    triggers=["give me synonyms for concise"],
    parameters={
        "type": "object",
        "properties": {"word": {"type": "string", "minLength": 1, "maxLength": 80}},
        "required": ["word"],
        "additionalProperties": False,
    },
    permissions=["network"],
)
def thesaurus_lookup(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    word = params["word"].strip()
    entry = _dictionary_api(word)
    syns, ants = [], []
    source = "online dictionary"
    if entry:
        for meaning in entry.get("meanings", []):
            syns.extend(meaning.get("synonyms", []))
            ants.extend(meaning.get("antonyms", []))
            for definition in meaning.get("definitions", []):
                syns.extend(definition.get("synonyms", []))
                ants.extend(definition.get("antonyms", []))
    if not syns and not ants and word.casefold() in _FALLBACK_DICT:
        _, syns, ants = _FALLBACK_DICT[word.casefold()]
        source = "offline fallback"
    syns = list(dict.fromkeys(s for s in syns if s and s.casefold() != word.casefold()))
    ants = list(dict.fromkeys(a for a in ants if a and a.casefold() != word.casefold()))
    if not syns and not ants:
        return PluginResult(False, f"No synonyms or antonyms found for '{word}'. I may be offline or the word is not in my dictionary.", "None found.")
    syn_text = ", ".join(syns[:5]) if syns else "none"
    ant_text = ", ".join(ants[:5]) if ants else "none"
    speech = f"For {word}: synonyms are {syn_text}; antonyms are {ant_text}."
    return PluginResult(True, speech, speech, {"synonyms": syns[:8], "antonyms": ants[:8], "source": source})


@skill(
    ability_id="0070",
    name="unit_converter",
    description="Converts lengths, weights, and volumes.",
    triggers=["convert 10 km to miles"],
    parameters={
        "type": "object",
        "properties": {
            "value": {"type": "number", "minimum": -1000000, "maximum": 1000000000},
            "from_unit": {"type": "string", "minLength": 1, "maxLength": 20},
            "to_unit": {"type": "string", "minLength": 1, "maxLength": 20},
        },
        "required": ["value", "from_unit", "to_unit"],
        "additionalProperties": False,
    },
    permissions=[],
)
def unit_converter(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    val = float(params["value"])
    src = params["from_unit"].strip().casefold()
    dst = params["to_unit"].strip().casefold()
    for table in (_LENGTH_M, _MASS_G, _VOL_ML):
        if src in table and dst in table:
            out = round(val * table[src] / table[dst], 4)
            speech = f"{val:g} {params['from_unit']} equals {out:g} {params['to_unit']}."
            return PluginResult(True, speech, speech, {"value": out})
    if src in {"c", "celsius"} and dst in {"f", "fahrenheit"}:
        out = round(val * 9 / 5 + 32, 2)
        return PluginResult(True, f"{val:g} C equals {out:g} F.", str(out), {"value": out})
    if src in {"f", "fahrenheit"} and dst in {"c", "celsius"}:
        out = round((val - 32) * 5 / 9, 2)
        return PluginResult(True, f"{val:g} F equals {out:g} C.", str(out), {"value": out})
    return PluginResult(False, f"Cannot convert {src} to {dst}.", "Incompatible units.")


@skill(
    ability_id="0071",
    name="currency_converter",
    description="Converts money at current rates.",
    triggers=["convert 100 USD to EUR"],
    parameters={
        "type": "object",
        "properties": {
            "amount": {"type": "number", "minimum": 0, "maximum": 1000000000},
            "from_currency": {"type": "string", "minLength": 3, "maxLength": 3},
            "to_currency": {"type": "string", "minLength": 3, "maxLength": 3},
        },
        "required": ["amount", "from_currency", "to_currency"],
        "additionalProperties": False,
    },
    permissions=["network"],
)
def currency_converter(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    amount = float(params["amount"])
    src = params["from_currency"].strip().upper()
    dst = params["to_currency"].strip().upper()
    if src == dst:
        return PluginResult(True, f"{amount:.2f} {src} is {amount:.2f} {dst}.", f"{amount:.2f} {dst}", {"converted": amount})
    try:
        resp = requests.get(
            "https://api.frankfurter.app/latest",
            params={"amount": amount, "from": src, "to": dst},
            timeout=3.0,
        )
        if resp.status_code != 200:
            return PluginResult(False, "Currency rate lookup failed.", f"HTTP {resp.status_code}")
        rates = resp.json().get("rates", {})
        if dst not in rates:
            return PluginResult(False, f"Currency code {dst} was not returned.", "Unknown currency.")
        converted = round(float(rates[dst]), 2)
        speech = f"{amount:g} {src} is {converted:.2f} {dst}."
        return PluginResult(True, speech, speech, {"converted": converted, "currency": dst})
    except requests.RequestException:
        return PluginResult(False, "Currency service is unreachable right now.", "Network unavailable.")


_COMMON_TZ_OFFSETS = {
    "utc": (0, "UTC"),
    "america/new_york": (-5, "America/New_York"),
    "america/chicago": (-6, "America/Chicago"),
    "america/denver": (-7, "America/Denver"),
    "america/los_angeles": (-8, "America/Los_Angeles"),
    "europe/london": (0, "Europe/London"),
    "europe/berlin": (1, "Europe/Berlin"),
    "europe/paris": (1, "Europe/Paris"),
    "asia/kolkata": (5.5, "Asia/Kolkata"),
    "asia/tokyo": (9, "Asia/Tokyo"),
    "asia/singapore": (8, "Asia/Singapore"),
    "australia/sydney": (10, "Australia/Sydney"),
}


def _resolve_tz(name: str):
    cleaned = name.strip()
    try:
        z = ZoneInfo(cleaned)
        return z, z.key
    except ZoneInfoNotFoundError:
        entry = _COMMON_TZ_OFFSETS.get(cleaned.casefold())
        if entry is not None:
            hours, label = entry
            return timezone(timedelta(hours=hours), name=label), label
        raise


@skill(
    ability_id="0073",
    name="timezone_meeting_planner",
    description="Finds a meeting time across time zones.",
    triggers=["find a meeting time between America/New_York and Asia/Kolkata"],
    parameters={
        "type": "object",
        "properties": {
            "timezones": {"type": "array", "items": {"type": "string", "minLength": 2, "maxLength": 64}, "minItems": 2, "maxItems": 10},
            "date_str": {"type": "string", "minLength": 10, "maxLength": 10},
        },
        "required": ["timezones"],
        "additionalProperties": False,
    },
    permissions=[],
)
def timezone_meeting_planner(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    try:
        zones = [_resolve_tz(tz) for tz in params["timezones"]]
    except ZoneInfoNotFoundError as err:
        return PluginResult(False, f"Unknown time zone: {err}.", "Invalid timezone.")
    ref_date = date.fromisoformat(params.get("date_str") or date.today().isoformat())
    base_utc = datetime(ref_date.year, ref_date.month, ref_date.day, 0, 0, tzinfo=timezone.utc)
    matches = []
    for hour in range(24):
        instant = base_utc.replace(hour=hour)
        locals_dt = [instant.astimezone(z) for z, _label in zones]
        if all(8 <= dt.hour <= 19 for dt in locals_dt):
            matches.append([f"{label}: {dt.strftime('%H:%M')}" for (_z, label), dt in zip(zones, locals_dt)])
    if not matches:
        return PluginResult(False, "No overlapping 8 AM to 7 PM hours found across those time zones.", "No overlap.")
    best = ", ".join(matches[0])
    speech = f"Best overlapping meeting window: {best}."
    return PluginResult(True, speech, speech, {"slots": matches[:5]})


@skill(
    ability_id="0074",
    name="voice_calculator",
    description="Does arithmetic and percentages by voice.",
    triggers=["calculate 18 percent of 250"],
    parameters={
        "type": "object",
        "properties": {"expression": {"type": "string", "minLength": 1, "maxLength": 200}},
        "required": ["expression"],
        "additionalProperties": False,
    },
    permissions=[],
)
def voice_calculator(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    try:
        result = _safe_eval_math(params["expression"])
    except (ValueError, SyntaxError, ZeroDivisionError) as err:
        return PluginResult(False, f"Could not evaluate expression: {err}", "Invalid expression.")
    text = f"{result:g}"
    return PluginResult(True, f"The answer is {text}.", text, {"result": result})


@skill(
    ability_id="0075",
    name="date_calculator",
    description="Counts days between dates.",
    triggers=["how many days between 2026-12-12 and 2027-01-01"],
    parameters={
        "type": "object",
        "properties": {
            "start_date": {"type": "string", "minLength": 10, "maxLength": 10},
            "end_date": {"type": "string", "minLength": 10, "maxLength": 10},
        },
        "required": ["start_date", "end_date"],
        "additionalProperties": False,
    },
    permissions=[],
)
def date_calculator(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    d1 = date.fromisoformat(params["start_date"])
    d2 = date.fromisoformat(params["end_date"])
    days = (d2 - d1).days
    speech = f"There are {abs(days)} day(s) between {d1.isoformat()} and {d2.isoformat()}."
    return PluginResult(True, speech, speech, {"days": days})


@skill(
    ability_id="0076",
    name="age_calculator",
    description="Tells exact age from a birth date.",
    triggers=["calculate age from 1995-05-12"],
    parameters={
        "type": "object",
        "properties": {
            "birth_date": {"type": "string", "minLength": 10, "maxLength": 10},
            "as_of_date": {"type": "string", "minLength": 10, "maxLength": 10},
        },
        "required": ["birth_date"],
        "additionalProperties": False,
    },
    permissions=[],
)
def age_calculator(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    born = date.fromisoformat(params["birth_date"])
    ref = date.fromisoformat(params.get("as_of_date") or date.today().isoformat())
    years = ref.year - born.year - ((ref.month, ref.day) < (born.month, born.day))
    months = (ref.month - born.month - (ref.day < born.day)) % 12
    speech = f"Age is {years} year(s) and {months} month(s)."
    return PluginResult(True, speech, speech, {"years": years, "months": months})


@skill(
    ability_id="0077",
    name="tip_calculator",
    description="Splits a bill and calculates tips.",
    triggers=["split a 120 bill 3 ways with 15 percent tip"],
    parameters={
        "type": "object",
        "properties": {
            "bill_amount": {"type": "number", "minimum": 0, "maximum": 1000000},
            "tip_percent": {"type": "number", "minimum": 0, "maximum": 100},
            "split_ways": {"type": "integer", "minimum": 1, "maximum": 100},
        },
        "required": ["bill_amount"],
        "additionalProperties": False,
    },
    permissions=[],
)
def tip_calculator(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    bill = float(params["bill_amount"])
    pct = float(params.get("tip_percent", 15.0))
    ways = int(params.get("split_ways", 1))
    tip = round(bill * pct / 100.0, 2)
    total = round(bill + tip, 2)
    each = round(total / ways, 2)
    speech = f"Tip is {tip:.2f}, total is {total:.2f}, and each person pays {each:.2f}."
    return PluginResult(True, speech, speech, {"tip": tip, "total": total, "per_person": each})


@skill(
    ability_id="0078",
    name="holiday_checker",
    description="Lists public holidays for your region.",
    triggers=["check public holidays for US"],
    parameters={
        "type": "object",
        "properties": {
            "country": {"type": "string", "minLength": 2, "maxLength": 4},
            "year": {"type": "integer", "minimum": 1970, "maximum": 2100},
        },
        "required": [],
        "additionalProperties": False,
    },
    permissions=[],
)
def holiday_checker(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    country = str(params.get("country") or ctx.get_setting("default_country", "US")).upper()
    year = int(params.get("year") or date.today().year)
    try:
        import holidays as holidays_pkg  # type: ignore

        cal = holidays_pkg.country_holidays(country, years=year)
        items = [{"date": d.isoformat(), "name": n} for d, n in sorted(cal.items())]
    except Exception:
        base = _COMMON_HOLIDAYS.get(country, _COMMON_HOLIDAYS["US"])
        items = [{"date": f"{year}-{mmdd}", "name": name} for mmdd, name in base]
    summary = "; ".join(f"{h['date']}: {h['name']}" for h in items[:6])
    return PluginResult(True, f"{country} holidays in {year}: {summary}.", summary, {"holidays": items})


@skill(
    ability_id="0094",
    name="daily_tip",
    description="Teaches one useful tip each day.",
    triggers=["give me today's tip"],
    parameters={"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    permissions=[],
)
def daily_tip(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    tip = _DAILY_TIPS[date.today().toordinal() % len(_DAILY_TIPS)]
    return PluginResult(True, tip, tip, {"tip": tip})


@skill(
    ability_id="0095",
    name="word_of_the_day",
    description="Teaches one new English word each day.",
    triggers=["what is the word of the day"],
    parameters={"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    permissions=[],
)
def word_of_the_day(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    word, defn, ex = _WORDS_OF_DAY[date.today().toordinal() % len(_WORDS_OF_DAY)]
    speech = f"Word of the day: {word} — {defn}. Example: {ex}"
    return PluginResult(True, speech, speech, {"word": word, "definition": defn, "example": ex})
