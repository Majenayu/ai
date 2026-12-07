"""Build and validate the first-pass parent-power / subpower catalog."""

import json
from pathlib import Path
from typing import Iterable

from .catalog import Capability, parse_catalog


GROUP_SPECS = (
    ("personal-organizer", "Daily Organizer & Memory", "Calendar, reminders, tasks, notes, and personal memory.", 0),
    ("goals-routines", "Goals, Routines & Personal Admin", "Planning, goals, routines, contacts, deadlines, and personal administration.", 1),
    ("home-everyday", "Home Life & Everyday Helpers", "Food, household tasks, travel preparation, reference, and everyday calculations.", 2),
    ("family-wellbeing", "Family, Wellbeing & Home Care", "Family coordination, health reminders, pets, maintenance, errands, and privacy.", 3),
    ("email-meetings", "Email, Messaging & Meetings", "Email, texts, chat apps, calls, voicemail, and meeting workflows.", 0),
    ("notifications-publishing", "Notifications, Publishing & Speech", "Notifications, social publishing, message writing, translation, and speaking practice.", 1),
    ("relationships-community", "Relationships, Contacts & Community", "Relationships, contact tools, events, calls, and communication safety.", 2),
    ("communication-companion", "Communication Automation & Voice Companion", "Mail rules, call utilities, community writing, companionship, and assistant voice modes.", 3),
    ("web-research", "Web Research, News & Public Information", "Search, fact checking, news, encyclopedic references, laws, and public programs.", 0),
    ("discovery-search", "Product, Place & Visual Discovery", "Product research, local places, entertainment lookup, and image-based identification.", 1),
    ("document-science", "Documents, Data & Science", "Label and document reading, datasets, statistics, mathematics, and science explanations.", 2),
    ("knowledge-learning", "Knowledge, Learning & Reference", "Knowledge tools, study support, writing feedback, personal search, and saved reading.", 3),
    ("desktop-files", "Apps, Windows & File Automation", "Launchers, windows, folders, file organization, archives, documents, and backups.", 0),
    ("screen-devices", "Screen, Input & Device Controls", "Screen capture, accessibility, typing, peripherals, audio, and connectivity controls.", 1),
    ("pc-health", "Network, PC Health & Maintenance", "Network tools, hardware telemetry, performance, updates, and device maintenance.", 2),
    ("power-browser", "Power, Diagnostics & Connected Devices", "Power actions, diagnostics, display/browser controls, phone links, and multi-PC tools.", 3),
    ("coding-workflow", "Coding, Debugging & Team Workflow", "Code authoring, review, debugging, tests, Git, issues, and release workflow.", 0),
    ("api-data", "Documentation, APIs & Data Work", "Project documents, APIs, databases, SQL, scripting, data cleanup, and analysis.", 1),
    ("ai-infrastructure", "Data, AI, Cloud & Performance", "Charts, machine learning, AI agents, local models, deployment, monitoring, and profiling.", 2),
    ("engineering-builder", "Architecture, Engineering & Assistant Building", "System design, engineering tools, learning, project scaffolding, and assistant extensions.", 3),
    ("device-account-audit", "Personal Network, Device & Account Audits", "Authorized audits of owned devices, networks, accounts, credentials, and permissions.", 0),
    ("malware-web-defense", "Malware, Web Defense & Security Learning", "Threat response, web defenses, patch guidance, secure labs, and defensive education.", 1),
    ("privacy-incident", "Privacy, Integrity & Incident Response", "Integrity checks, privacy, identity protection, secure sharing, and incident handling.", 2),
    ("home-security", "Home Security, Safety Controls & Privacy", "Owned smart-home security, family controls, access safeguards, and privacy protections.", 3),
    ("emergency-response", "Emergency Response & Incident Capture", "Emergency contacts, personal safety, first aid, police guidance, and incident notes.", 0),
    ("evidence-legal", "Evidence, Legal Help & Home Hazards", "Evidence management, legal/traffic guidance, and home hazard alerts.", 1),
    ("family-travel-safety", "Home, Family & Personal Safety", "Home safety, child/elder care, health/food safety, route, and travel safeguards.", 2),
    ("public-safety-followup", "Travel, Fraud & Public Safety Follow-up", "Claims, disaster readiness, workplace safety, harassment, fraud, and public resources.", 3),
    ("device-travel-tracking", "Personal Devices, Travel & Price Alerts", "Personal device/location tracking, travel status, delivery, commute, and price tracking.", 0),
    ("money-usage-health", "Money, Usage & Health Metrics", "Financial activity, household usage, digital wellbeing, productivity, and health measures.", 1),
    ("health-home-inventory", "Health, Household Inventory & Ownership", "Nutrition and health logs, home inventory, lending, warranties, and recurring costs.", 2),
    ("device-work-environment", "Device, Work & Environment Tracking", "Device and server status, applications, business signals, weather, and environmental alerts.", 3),
    ("personal-finance", "Personal Finance & Small-Business Accounting", "Budgets, savings, investing, loans, taxes, invoicing, bookkeeping, and pricing.", 0),
    ("business-growth", "Business Planning, Marketing & Customers", "Business plans, market research, branding, campaigns, sales, leads, and customer operations.", 1),
    ("business-career", "Business Delivery & Career Growth", "Projects, teams, recruiting, career documents, job search, and professional advancement.", 2),
    ("learning-finance", "Learning, Reporting & Financial Decisions", "Career learning, business reports, finance analysis, insurance, and income planning.", 3),
    ("health-home-travel", "Health, Home Automation & Trip Planning", "Personal health guidance, smart-home control, and trip/route planning.", 0),
    ("travel-media-creative", "Travel, Media & Creative Studio", "Travel language, music/video/media control, books, games, and creative production.", 1),
    ("video-home-learning", "Video, Home Projects & Learning", "Video tools, design, home projects, personal care, parenting, and structured learning.", 2),
    ("life-enrichment", "Brain Games, Lifestyle & Local Services", "Puzzles, culture, environment, pets, local services, shopping, and event bookings.", 3),
)

SECTIONS_PER_CATEGORY = 4
ITEMS_PER_POWER = 25


def build_power_groups(catalog: Iterable[Capability]) -> dict:
    """Assign every catalog item exactly once to a 25-feature parent power."""
    items = list(catalog)
    sections = list(dict.fromkeys(item.section for item in items))
    if len(sections) != 10:
        raise ValueError(f"Expected 10 catalog sections, found {len(sections)}.")
    if len(GROUP_SPECS) != len(sections) * SECTIONS_PER_CATEGORY:
        raise ValueError("Power group definitions do not cover all catalog sections.")

    groups = []
    for spec_index, (group_id, name, description, group_in_section) in enumerate(GROUP_SPECS):
        section_index = spec_index // SECTIONS_PER_CATEGORY
        section = sections[section_index]
        section_items = [item for item in items if item.section == section]
        start = group_in_section * ITEMS_PER_POWER
        selected = section_items[start:start + ITEMS_PER_POWER]
        if len(selected) != ITEMS_PER_POWER:
            raise ValueError(
                f"Power {group_id} needs {ITEMS_PER_POWER} items; found {len(selected)}."
            )
        groups.append({
            "id": group_id,
            "name": name,
            "description": description,
            "section": section,
            "subpowers": [
                {
                    "id": item.id_text,
                    "title": item.title,
                    "description": item.description,
                }
                for item in selected
            ],
        })

    validate_power_groups(groups, items)
    return {
        "schema_version": 1,
        "source": "list.txt",
        "power_count": len(groups),
        "subpower_count": sum(len(group["subpowers"]) for group in groups),
        "subpower_control_status": "planned",
        "groups": groups,
    }


def validate_power_groups(groups: list[dict], catalog: Iterable[Capability]) -> None:
    """Reject missing, duplicate, moved, or incorrectly described subpowers."""
    source = {item.id_text: item for item in catalog}
    seen = set()
    group_ids = set()
    for group in groups:
        group_id = group.get("id")
        if not isinstance(group_id, str) or group_id in group_ids:
            raise ValueError("Power group IDs must be unique non-empty strings.")
        group_ids.add(group_id)
        subpowers = group.get("subpowers")
        if not isinstance(subpowers, list) or not subpowers:
            raise ValueError(f"Power group {group_id} has no subpowers.")
        for subpower in subpowers:
            item_id = subpower.get("id")
            if item_id in seen:
                raise ValueError(f"Capability {item_id} appears in multiple powers.")
            if item_id not in source:
                raise ValueError(f"Unknown capability ID in grouping: {item_id}.")
            original = source[item_id]
            if (
                subpower.get("title") != original.title
                or subpower.get("description") != original.description
                or group.get("section") != original.section
            ):
                raise ValueError(f"Capability {item_id} does not match list.txt.")
            seen.add(item_id)
    missing = set(source) - seen
    if missing:
        raise ValueError(
            "Unassigned catalog capabilities: " + ", ".join(sorted(missing)[:10])
        )


def render_markdown(grouping: dict) -> str:
    """Render a reviewable index containing every grouped capability."""

    def escape_cell(value: str) -> str:
        return value.replace("|", r"\|")

    lines = [
        "# Sunday Power Groups",
        "",
        f"First-pass build plan: **{grouping['power_count']} parent powers**, "
        f"**{grouping['subpower_count']} individually identifiable subpowers**.",
        "",
        "Each row is one existing `list.txt` capability. Build one parent power "
        "as a plugin; expose its rows as independently enabled/disabled subpowers. "
        "The group boundaries are implementation batches, not a claim that every "
        "feature is already implemented.",
        "",
        "The current plugin manager toggles whole plugins. Individual subpower "
        "toggles must be added to plugin manifests, the runtime registry, settings, "
        "and Powers UI before these groups provide per-feature control.",
        "",
        "## Group index",
        "",
        "| Parent power | Catalog section | Subpowers |",
        "| --- | --- | ---: |",
    ]
    for group in grouping["groups"]:
        first = group["subpowers"][0]["id"]
        last = group["subpowers"][-1]["id"]
        lines.append(
            f"| [{group['name']}](#{group['id']}) | {group['section']} "
            f"| {first}–{last} (25) |"
        )
    for group in grouping["groups"]:
        lines.extend([
            "",
            f"<a id=\"{group['id']}\"></a>",
            f"## {group['name']}",
            "",
            f"**Section:** {group['section']}  ",
            f"**Purpose:** {group['description']}  ",
            f"**Subpowers:** {len(group['subpowers'])}",
            "",
            "| ID | Subpower | What it does |",
            "| --- | --- | --- |",
        ])
        for item in group["subpowers"]:
            lines.append(
                f"| {item['id']} | {escape_cell(item['title'])} "
                f"| {escape_cell(item['description'])} |"
            )
    return "\n".join(lines) + "\n"


def write_power_groups(base_dir: str | Path) -> dict:
    """Generate the structured JSON map and full human-readable grouping."""
    root = Path(base_dir).resolve()
    grouping = build_power_groups(parse_catalog(root / "list.txt"))
    (root / "power_groups.json").write_text(
        json.dumps(grouping, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    docs_dir = root / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    (docs_dir / "POWER_GROUPS.md").write_text(
        render_markdown(grouping), encoding="utf-8"
    )
    return grouping


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    grouping = write_power_groups(root)
    print(
        f"Wrote {grouping['power_count']} parent powers covering "
        f"{grouping['subpower_count']} catalog subpowers."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
