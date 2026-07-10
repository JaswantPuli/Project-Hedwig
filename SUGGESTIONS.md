# Project Hedwig — Suggestions & Deferred Changes

This document records changes that were **intentionally NOT made** during the
refactor because they could alter runtime behaviour, plus recommendations for a
future v2.0. The refactor itself was strictly behaviour-preserving; everything
in this file is a *proposal*, not something that was applied.

Each item lists **why**, **benefits**, **drawbacks**, and **migration
difficulty**.

---

## A. Behaviour-affecting changes deferred (NOT applied)

### A1. Retry limit / max-recent-files constants are defined conceptually but not enforced
- **Why deferred:** The original app has *no* automatic retry cap and *no*
  bound on `recent_files`. The task brief mentioned example constants like
  `UPLOAD_RETRY_LIMIT = 3` and `MAX_RECENT_FILES = 50`, but the current code
  never limits retries (retries are manual, via the Failed Uploads tab) and
  never prunes `recent_files`. Introducing enforcement would change behaviour.
- **Benefits:** Bounded memory for long-running sessions; automatic retry of
  transient network failures.
- **Drawbacks:** Automatic retries could mask real errors or double-upload if a
  partial upload actually succeeded server-side. Pruning `recent_files` could
  re-trigger overlays for files re-touched after the prune window.
- **Migration difficulty:** Low code-wise, but needs product decision +
  Windows testing. Recommend adding `recent_files` pruning first (safe) and
  automatic retry later (needs idempotency handling).

### A2. `datetime.now()` for month/date folders uses local time; `log()` uses UTC
- **Why deferred:** The folder hierarchy (`Month Year`, `Date`) is built from
  **local** time while log timestamps are **UTC**. This is the original
  behaviour. Changing either would move files into different Drive folders or
  change log formats, breaking backward compatibility with existing folders/logs.
- **Benefits:** Consistency; unambiguous timestamps across branches/timezones.
- **Drawbacks:** Existing Drive folders are named in local time; switching to
  UTC would split a day's uploads across two folders around midnight.
- **Migration difficulty:** Medium. Requires a documented cut-over date.

### A3. Drive folder lookup can match folders outside the intended parent chain
- **Why deferred:** `find_or_create_folder` searches by name (+ parent when
  provided) with `pageSize=5` and takes the first match. In theory two folders
  with the same name under the same parent could exist; the first is chosen.
  This matches the original and changing the disambiguation strategy could route
  uploads to a different (pre-existing) folder.
- **Benefits:** Deterministic, collision-proof folder resolution.
- **Drawbacks:** Any change risks selecting a *different* existing folder than
  the original code would have, moving where files land.
- **Migration difficulty:** Medium; needs care and Drive-side verification.

### A4. `MediaFileUpload(path, resumable=False)` for large files
- **Why deferred:** Uploads are non-resumable. A large recording that drops
  mid-transfer must restart. The original chose non-resumable; switching to
  `resumable=True` changes the upload code path and failure semantics.
- **Benefits:** Robust large-file uploads; progress reporting becomes possible.
- **Drawbacks:** Different error/retry behaviour; needs testing against the
  Failed Uploads flow.
- **Migration difficulty:** Low-Medium.

### A5. Overlay `Cancel` leaves the file untracked
- **Why deferred:** Cancelling the overlay simply closes it; the detected file
  is neither uploaded nor recorded. This is the original behaviour. Adding a
  "deferred/skipped" queue would be a feature change.
- **Migration difficulty:** Medium (new persistent state + UI).

---

## B. Changes that WERE applied (behaviour-identical, for transparency)

- **Fixed a Python-version portability bug (approved):** original line
  `q = f"... name='{name.replace("'","\\'")}'"` used nested same-type quotes
  inside an f-string, which only parses on **Python 3.12+** even though the
  README claims 3.8+. On 3.8–3.11 the app fails to start with a `SyntaxError`.
  Rewritten to pre-compute the escaped name before the f-string. **Runtime
  behaviour is identical**; it now also runs on older interpreters.
- **Removed genuinely dead code** (see change summary): unused
  `from logging import info`, redundant `import os.path` / `from os import path`,
  the never-invoked `save_config_from_editor` / `reload_config_into_editor`
  (they reference `self.config_text`, a widget that is never created — they would
  `AttributeError` if called), and the write-only `self.selected_file`.

---

## C. Recommendations for Project Hedwig v2.0

1. **Automated tests.** Extract pure logic (folder-path building, batch-code
   mapping, config migration) behind seams and add unit tests with a mocked
   Drive service. The new module split makes this straightforward.
2. **Structured logging + rotation.** `logs.json` is rewritten in full on every
   entry (O(n) per log). For a long-lived deployment, switch to append-only
   JSON-lines with size-based rotation. (Deferred here: changes the on-disk log
   format.)
3. **Config schema validation & migration.** Validate `config.json` on load and
   migrate old shapes forward explicitly, so a malformed edit surfaces a clear
   error instead of a traceback.
4. **Automatic retry queue with idempotency.** Combine A1 + A4: resumable
   uploads + a bounded retry queue that checks whether the file already exists
   in the target folder before re-uploading.
5. **Reconcile README vs. reality.** The README documents a *service account*
   setup, but the running code uses *OAuth* (`credentials.json` + `token.json`).
   Auth was intentionally left as OAuth. Update the README to match, or add
   real service-account support as a configurable option.
6. **Windows service / tray mode.** For unattended coordinator machines, run the
   watcher headless in the system tray with the overlay appearing on demand.
7. **Per-branch config profiles.** For multi-branch rollout, support named
   profiles (watch folder + Drive root + batch codes) selectable at startup.
8. **Graceful offline handling.** Detect no-network up front and queue uploads
   rather than failing into the Failed Uploads tab.
