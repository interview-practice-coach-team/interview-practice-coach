# Accounts, Persistent Records, and Cross-Session Trends Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add real email/password accounts, persistent per-user training records, and cross-session trend analysis while preserving the offline local workflow.

**Architecture:** Supabase Auth owns identities and access tokens. Supabase PostgreSQL stores each complete training record as JSONB, protected by row-level security. A small repository boundary selects the authenticated cloud store or the existing local JSON store. Trend calculations are pure Python functions over a user's saved records.

**Tech Stack:** Python 3.10+, Streamlit, requests, Supabase GoTrue/PostgREST REST APIs, PostgreSQL with RLS.

**Spec:** `docs/产品迭代-账号持久化与趋势.md`

## Global Constraints

- Keep the local mock workflow usable without Supabase or network access.
- Never store plaintext passwords or service-role keys in the repository.
- The anon key may be public; access to records must be enforced by RLS and user JWTs.
- Do not introduce a composite score. Trends report component presence/missing frequencies only.
- Preserve the existing `record.json` contract and existing public storage function signatures.
- A failed save must never transition the interface to the saved state.
- Second and later questions must contain a program-verified quote from the preceding answer.
- Python 3.10+ and existing test scripts must remain supported.

## Review Focus

- A signed-in user must never receive another user's record when IDs are guessed or list endpoints are queried.
- A server restart must not remove records because they live in Supabase PostgreSQL rather than Streamlit's ephemeral filesystem.
- Expired or malformed access tokens must return a recoverable account error rather than exposing local/global data.
- A failed cloud write or read-back mismatch must preserve the answer and allow retry.
- Legacy records with missing component fields must not crash trend analysis.

---

### Task 1: Account and Cloud Record Boundary

**Files:**
- Create: `core/accounts.py`
- Create: `core/cloud_store.py`
- Create: `tests/test_accounts_cloud.py`

**Interfaces:**
- Consumes: Supabase configuration `url`, `anon_key`, and injectable `requests.Session`.
- Produces: `AuthSession`, `SupabaseAuth`, `CloudTrainingStore`.
- Produces: `CloudTrainingStore.save_record(record, user_id) -> tuple[bool, str]`, `.list_records(user_id) -> list[dict]`, `.load_record(session_id, user_id) -> tuple[dict | None, str]`.

- [ ] Write failing boundary tests for password sign-in, sign-up requiring confirmation, expired-token error mapping, record upsert, read-back mismatch, and list parsing.
- [ ] Run the focused tests and confirm the missing-module failure.
- [ ] Implement minimal REST clients with explicit timeouts and safe error messages.
- [ ] Run focused tests green, then the complete offline suite.
- [ ] Commit the account/cloud boundary.

### Task 2: Supabase Schema and Local/Cloud Repository Selection

**Files:**
- Create: `supabase/migrations/202612210001_training_records.sql`
- Create: `core/repository.py`
- Create: `tests/test_repository.py`
- Modify: `core/config.py`
- Modify: `.streamlit/secrets.toml.example`
- Modify: `config.example.ini`

**Interfaces:**
- Consumes: `CloudTrainingStore` from Task 1 and existing `core.storage` functions.
- Produces: `LocalTrainingStore`, `CloudTrainingStoreAdapter`, and `build_record_store(cfg, access_token)`.

- [ ] Write failing tests proving unconfigured deployments use local storage and configured authenticated deployments use cloud storage.
- [ ] Add the PostgreSQL table, constraints, indexes, grants, and owner-only RLS policies.
- [ ] Implement repository selection and configuration loading.
- [ ] Run focused and complete offline tests.
- [ ] Commit schema and repository selection.

### Task 3: Cross-Session Trend Analysis

**Files:**
- Create: `core/trends.py`
- Create: `tests/test_trends.py`

**Interfaces:**
- Consumes: saved record dictionaries with `created_at`, `scene`, `rounds[].components`, and `feedback.suggestion`.
- Produces: `build_training_trend(records, max_sessions=10) -> dict`.

- [ ] Write failing tests for empty history, one session, multiple sessions, component presence rates, repeated missing components, ordering, and legacy/invalid records.
- [ ] Implement deterministic trend calculations without any composite score.
- [ ] Run focused tests and the complete offline suite.
- [ ] Commit the trend analyzer.

### Task 4: Account UI, Cloud History, and Trend Page

**Files:**
- Modify: `app.py`
- Create: `tests/test_account_ui.py`
- Modify: `tests/test_app.py`

**Interfaces:**
- Consumes: repository selection and trend analyzer.
- Produces: email/password login and registration forms; authenticated per-user history; sidebar trend action; logout; clear failure states.

- [ ] Add failing tests for local-mode compatibility, registration confirmation messaging, authenticated save routing, and trend rendering.
- [ ] Integrate account gate before training setup while preserving offline mode.
- [ ] Route save/list/load/continue through the selected record store.
- [ ] Add the trend page using tables/progress bars rather than a composite score.
- [ ] Run UI and core tests.
- [ ] Commit account and trend UI.

### Task 5: Correctness and Recoverability Fixes

**Files:**
- Modify: `app.py`
- Modify: `core/interview.py`
- Modify: `tests/test_app.py`
- Modify: `tests/test_core.py`

**Interfaces:**
- Consumes: existing state machine and question generator.
- Produces: save failure stays in feedback; invalid follow-up quotes retry once and then use a verified safe fallback; UI minimum rounds starts at four.

- [ ] Add failing tests for no false saved state, invalid follow-up retry/fallback, and four-round minimum.
- [ ] Implement minimal fixes.
- [ ] Run focused and full offline tests.
- [ ] Commit correctness fixes.

### Task 6: Operator Documentation and Defense Notes

**Files:**
- Create: `docs/产品迭代-账号持久化与趋势.md`
- Create: `docs/Supabase部署与验收.md`
- Create: `docs/三人讲解与答辩提纲.md`
- Modify: `README.md`

**Interfaces:**
- Consumes: implemented behavior.
- Produces: setup instructions, security model, acceptance checklist, and per-member explanation material.

- [ ] Verify every documented command against the implementation.
- [ ] Document credential placement, RLS tests, cloud/local fallback, and known limitations.
- [ ] Run full tests once more and inspect the complete branch diff.
- [ ] Commit documentation.

## Final Verification

- Run all offline Python test scripts and Streamlit AppTest flows.
- Compile Python sources.
- Confirm no `.streamlit/secrets.toml`, `config.ini`, service-role key, or real user data is tracked.
- Review RLS and authenticated request headers.
- Report any live Supabase checks that require project credentials the workspace does not contain.
