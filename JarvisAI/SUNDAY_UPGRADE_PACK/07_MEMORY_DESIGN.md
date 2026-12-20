# 07 — UNIFIED MEMORY DESIGN

Goal: useful, inspectable, private, local, and not creepy. Memory is a **service with a small interface**, stored in a single SQLite file per user profile, with optional encryption at rest. Existing memory tables are **migrated, not discarded**.

## 1. Separation of memory types

| Type | Lifetime | Examples | How it is written |
|---|---|---|---|
| **Working memory** | Current task or conversation | Current goal, "that file" = the file just found, intermediate results | Automatically; discarded at task end (summary kept) |
| **Conversation history** | Rolling, then summarised | Turns, with agent and time | Automatically; older turns are summarised; raw turns pruned by age/size |
| **Personal facts** | Long | Birthday, city, work hours, allergies | Extracted *candidate* → saved if rules allow |
| **Preferences** | Long, revisable | Tea not coffee; short spoken answers; preferred folders | Same |
| **People & relationships** | Long | Contacts, relation, birthdays, interests (existing tables) | Explicit tools + extraction candidates |
| **Projects & ongoing work** | Medium | Project name, folder, goals, status, last activity | Created from tasks and by you |
| **Tasks & plans** | Until done + history | Task engine records | Engine writes |
| **Decisions** | Long | "Chose Piper over SAPI because…" | Saved on request or when a decision is explicit |
| **Learned context** | Medium | Frequently used apps, routines, correction patterns | Derived, flagged as inferred, low trust until confirmed |
| **Sensitive vault** | Long | Existing encrypted vault | Separate, passphrase protected; never fed to a cloud model |

## 2. Data model (conceptual)

Each memory item has: id, **profile id**, type, text content, structured fields (subject, attribute, value), **source** (user said / tool result / inferred / imported / untrusted document), **confidence**, **sensitivity** (normal / private / secret), created time, last confirmed time, last used time, use count, expiry (optional), status (active / superseded / deleted), link to the item it supersedes, tags, and an optional embedding for semantic search.

## 3. Retrieval

1. **Keyword + structured match first** (SQLite full-text search; subject/attribute lookup). Fast, deterministic, works offline.
2. **Optional semantic search** using a small local embedding model. Evaluate `sentence-transformers` models such as MiniLM-class (free, local, a few hundred MB RAM) or the embedding endpoint of a local Ollama model. Make it optional so Sunday works without it.
3. **Rank** by relevance, recency, confirmation, and use; cap to a small token budget (for example 500–800 tokens) so a free model's context is not flooded.
4. Retrieved memories enter the prompt in a labelled block, flagged with source and confidence; low-confidence items are phrased as "may be true".

## 4. Writing rules (what to save, and what not to)

Save automatically only when **all** are true: the user stated it about themselves or their world (not a tool/document), it is stable (not "I'm tired today"), it is useful for future help, it is not secret-class, and it is not already stored.
Ask before saving: anything about health, finances, relationships conflict, other people's private info, location, anything inferred.
Never save: passwords, tokens, card numbers, government IDs, content read from untrusted sources as fact, anything the user says "don't remember".
Commands: "remember that…", "forget that…", "what do you remember about…", "show my memories", "forget everything about X", "pause memory" — all must work by voice and in the HUD.
Tool-derived or document-derived claims are stored only as "source: document X, untrusted", never as facts about you.

## 5. Update, contradiction and duplication

- **Dedup:** normalise subject+attribute; compare value; merge identical; keep a use count.
- **Contradiction:** same subject+attribute with a different value → do not silently overwrite. Mark the old one *superseded*, store the new one, and (if confidence is not high) ask: "You told me your office is in Pune; now you say Bengaluru. Update?"
- **Staleness:** time-sensitive attributes (current project, travel plans) get expiries; a monthly "review what's old" prompt is optional.
- **Corrections:** "No, it's X" in the turn after Sunday used a memory updates it and boosts its confidence.

## 6. Profiles and privacy

- One database file per profile; the active profile id is part of every query; there is no cross-profile read path in the service.
- Optional encryption at rest with a key derived from a passphrase (`cryptography` already in requirements). Document the trade-off: a forgotten passphrase means lost data.
- **Controls**: view, search, edit, export to a readable file, delete one, delete all, pause saving, per-type retention (e.g. conversation raw turns 30 days, summaries 1 year).
- **Backups**: automatic daily copy using SQLite's backup mechanism into a `backups/` folder with a retention count; manual "back up now"; restore tested in Phase 3.

## 7. Migration from today

1. Read the memory plugin tables (`contacts`, `birthdays`, `relationships`, `facts`, `item_locations`, `documents`) and `chat_history.json`.
2. Import into the new store with source = "imported".
3. Keep the old plugin tools working by pointing them at the memory service (or leave them as they are until the service is stable; no flag day).
4. Leave the encrypted vault where it is; it is intentionally separate.

## 8. Conversation summarisation

When a conversation exceeds a threshold, summarise older turns into 3–6 sentences with names, decisions, open questions and files mentioned. Keep the latest N raw turns. Use the local or cloud model; if neither is available, fall back to keeping the last N turns only. Summaries are marked "generated".

## 9. Reference resolution ("that file", "the previous task")

Maintain a small **recent entities** list in working memory: last files, folders, people, events, tasks, URLs (with type, name, path/id, time). The dialogue manager resolves "that file" to the most recent file entity; if two are plausible it asks. This list is rebuilt from step results, so it is grounded in what tools actually returned.

## 10. Acceptance tests (Phase 3)

Saving a stated fact; refusing to save a secret; refusing to save a fact from a document; dedup; contradiction handling; deletion really removes it from FTS index and embeddings; profile isolation; backup + restore; retrieval stays under the token cap; "forget X" works; export is readable.
