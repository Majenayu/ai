# Sunday upgrade — additive modules implementation map

These packages are **additive**: they do not modify the existing plugin
registry or the Phase 2 orchestration engine (approvals, audit, task store,
planner, executor). Integration code should adapt them at the boundary —
e.g. pass the orchestrator's approval function as the `approval=` callback
and wrap return values in the project's structured-result format.

Copy layout (mirrors the target project root):

```
sunday/memory_service/    Phase 3
sunday/computer_use/      Phase 5
sunday/voice_pipeline/    Phase 4
sunday/agents_ext/        Phase 6
tests/                    Phase 7 (this suite)
docs/UPGRADE_IMPLEMENTATION.md
```

Run the tests (stdlib only; pytest optional):

```
python -m pytest tests -q
python -m unittest discover -s tests   # equivalent, no pytest needed
```

## Phase 3 — Memory (`sunday/memory_service/service.py`)

| Tracker item | Implementation | Test |
|---|---|---|
| SQLite + FTS5 schema | `memories`, `memories_fts` (bm25), `proposals`, `profile_settings` tables | `test_add_get_search` |
| Profile isolation | every query filters `profile_id`; no cross-profile path | `test_profile_isolation` |
| Add / search / get | `add`, `search` (FTS5 + LIKE fallback), `get`, `list_recent` | `TestCrudAndIsolation` |
| Dedupe | normalised-content SHA-256 per profile; duplicates return existing record | `test_dedupe_normalised` |
| Contradiction / supersede | same subject+predicate, new value → old record `status='superseded'`, kept for audit; explicit `supersede()` | `TestContradiction` |
| Extraction proposal/confirmation | rule-based `propose_from_text`; nothing auto-saves; `confirm_proposal` / `reject_proposal` | `TestExtraction` |
| No auto-save of sensitive data | password/key/OTP/card/ID patterns flagged `blocked_sensitive`, text **not persisted**, confirm always refused; direct `add` also refuses | `test_sensitive_never_saved`, `test_empty_and_sensitive_add_refused` |
| Retrieval with cap | `build_context(max_chars, max_tokens)` (~4 chars/token), citable `[id]` lines | `test_context_cap` |
| Import old memory / chat JSON | `import_json` (list, `{memories}`, `{chat_history}`/`{messages}`, or file path); chat turns become proposals only | `test_import_*` |
| Export / delete / pause | `export_profile`, `delete`, `delete_profile`, `set_paused` (writes blocked, reads allowed) | `test_delete_and_export_and_delete_profile`, `test_pause_blocks_writes_not_reads` |
| Backup / restore | SQLite backup API; restore validates integrity + schema first | `test_backup_and_restore`, `test_restore_rejects_garbage` |
| Summaries | extractive `summarize` (counts by kind + recent facts, no LLM) | `test_summary_and_entity_resolution` |
| Recent-entity resolution | `resolve_entity("it"/"that"/…)` from recent subjects/names | `test_summary_and_entity_resolution` |

## Phase 5 — Computer use (`sunday/computer_use/`)

| Tracker item | Implementation | Test |
|---|---|---|
| Scope config | `ScopeConfig`: allowed roots, paths fully resolved before checks (traversal/symlink-safe), credential paths denied even inside a root (`.ssh`, `.aws`, `.env*`, `*.pem/key`, `*credentials*`, browser stores, …) | `TestScope` |
| Files | `FileService.list_dir/search_files/read_text`; `create/edit/move/copy` require approval callback (no callback = denied), no silent overwrite, credential files hidden from listings | `TestFiles` |
| Documents | txt/md/csv/json stdlib; **docx/xlsx/pptx via stdlib ZIP+XML**; pdf via guarded optional `pypdf`/`PyPDF2` → `OptionalDependencyError` with install hint | `TestDocuments` |
| Screenshot / OCR | `capture_screenshot` (mss → Pillow ImageGrab), `ocr_image` (pytesseract); injectable backends; clear error when absent | `TestScreenGuards` |
| Web fetch | http/https only, embedded credentials rejected, **private/loopback/link-local/reserved IPs blocked incl. DNS + redirect targets**, timeout + size cap + truncation flag, script/style stripping, `wrap_untrusted` delimiters with marker-forgery neutralisation | `TestWeb` |
| Approved commands | `CommandTemplate` allowlist, placeholder validation (no shell metachars/whitespace/leading dash), `subprocess` list-args `shell=False`, approval required | `test_command_allowlist_and_approval`, `test_placeholder_injection_rejected` |
| Dev toolset | `GitTool.status/diff/recent_log` read-only; `apply_patch` (`git apply --check` first) and `commit` (explicit paths only) approval-gated | `test_git_readonly_and_approval_gated_writes` |

## Phase 4 — Voice / local AI (`sunday/voice_pipeline/`)

| Tracker item | Implementation | Test |
|---|---|---|
| VAD | pure energy VAD (`frame_energy`, streaming hangover, `segment`) for float or int16 samples | `TestVad` |
| Follow-up window | `FollowUpWindow` state machine IDLE→LISTENING→SPEAKING→FOLLOW_UP, expiry via injected clock | `test_full_conversation_cycle` |
| Interrupt / stop | barge-in `interrupt()` (keep listening) vs hard `stop()` (wake won't revive; `reset()` required) | `test_interrupt_and_stop` |
| Fake audio for tests | `FakeAudioSource` / `FakeAudioSink` (queue, play, interrupt-drop) | `TestFakeAudio`, voice e2e |
| STT selection | `EngineRecord` measured latency/accuracy; `select_stt_engine` with p95/accuracy constraints; unmeasured engines never win | `TestSttSelection` |
| Ollama / local-only | `OllamaConfig` rejects non-loopback hosts in local-only mode at construction; `/api/chat` + health check, injectable opener | `TestOllama` |
| Performance baseline | `PerformanceRecorder` mean/p50/p95, regression compare, JSON save/load, `measure()` context manager | `TestPerformance` |

## Phase 6 — Agents (`sunday/agents_ext/`)

| Tracker item | Implementation | Test |
|---|---|---|
| Agent schema validation | `AgentSpec` + `validate_agent(s)`: slug name, tool allowlist, permitted scopes, step/token/timeout bounds, all errors at once, duplicate-name check | `TestSchema` |
| Tool ownership coverage | `coverage_report`: owned / unowned / shared / unknown-claimed / ratio | `test_coverage_report` |
| Delegation, structured results + limits | `run_delegation`: normalises dict/`StructuredResult`, enforces steps, tool allowlist, token budget, timeout; handler exceptions become error results | `TestDelegation` |
| Scenario suite + scorecard | `Scenario`, `run_scenarios`, `scorecard` / `scorecard_markdown` / `scorecard_json` | `test_scenario_suite_and_scorecard` |
| Honest HUD status | `hud_status`: `planned` (no tools), `degraded` (tools missing at runtime), `ready` (all tools available) — never ready without tools | `test_hud_is_honest` |

## Phase 7 — Testing / polish

61 tests across `tests/test_memory.py`, `test_computer_use.py`,
`test_voice.py`, `test_agents.py`, `test_e2e.py`, including:

- **Privacy**: profile isolation, credential-path denial, sensitive-memory
  refusal/redaction, untrusted-web wrapping + SSRF blocking, local-only LLM.
- **Recovery**: backup/restore (incl. garbage rejection), supersede audit.
- **E2E**: extract → confirm → retrieve → delegate; file workflow with
  approval deny-then-allow; wake → speak → interrupt → follow-up expiry.

## Honest limitations — still needs the Windows PC / live verification

1. **Not yet integrated**: these modules are standalone. Wiring into the
   existing plugin registry, Phase 2 approval/audit flow, HUD, and scheduler
   happens during PC integration; approval callbacks and structured-result
   wrapping are the intended seams.
2. **Voice is primitives, not a live loop**: no microphone capture, wake-word
   engine, STT/TTS engine, or speaker output is included. VAD thresholds,
   follow-up timing, and STT latency/accuracy records must be measured on
   the real mic/room before `select_stt_engine` can choose honestly.
3. **Screenshot/OCR/PDF** need optional installs (`mss` or Pillow,
   `pytesseract` + Tesseract binary, `pypdf`) and a real desktop session to
   verify; only the guarded-error and injected-backend paths are tested here.
4. **Web fetch** resolves DNS then connects by hostname, so a narrow
   DNS-rebinding TOCTOU window remains; pinning the validated IP would be
   needed for a hardened deployment. Redirect targets are re-validated.
5. **Memory extraction is rule-based** (name/location/work/preferences/
   "remember that…"); it will miss paraphrases. An LLM extractor can feed
   the same proposal/confirmation flow later — the safety properties
   (no auto-save, sensitive blocked) must stay in this layer.
6. **Token caps are approximations** (~4 chars/token), consistent across
   memory retrieval and agent budgets.
7. **Windows specifics untested**: path casing, drive-letter roots, git
   availability/PATH, and file locking of the SQLite WAL database should be
   verified on the PC after copying. Code uses `pathlib` throughout and no
   absolute paths, so no changes are expected.
8. **Command templates** ship with a minimal read-only starter allowlist
   (`python_version`, `python_module_help`); extend deliberately, one
   template at a time.
