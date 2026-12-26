---
name: zen-core
description: >
  Bundled headless execution toolkit (`domain_ctl` / `zen-ctl`) for Zen (Dispatcher, Anchor, Verifier):
  persistent Chromium sessions (`web://active`), structured Office/PDF/PIM/SQLite/config inspection & editing,
  visual verification (`zen-ctl render`), external workspace snapshots (`zen-ctl tx`), bounded output paging,
  and headless VS Code CLI (`code`).
---

# Zen Core Toolkit Skill (`Dispatcher` · `Anchor` · `Verifier`)

`Zen` provides a self-contained headless execution environment and CLI (`zen-ctl` / `domain_ctl`) so language models can solve multi-application web, desktop, document, spreadsheet, presentation, PDF, database, and software engineering workflows reliably.

## 1. Fast Discovery & Inspection

```bash
# Inspect active environment tools, listening services, and open sockets
zen-ctl discover

# Bounded structural summary of any directory, .docx, .xlsx, .pptx, .pdf, .ics, .eml, .sqlite, .csv, or media file
zen-ctl obs /workspace/q4_forecast.xlsx
```

## 2. External Workspace Snapshots & Rollback (Zero `.git` Pollution)

```bash
# Save an external content-addressed snapshot before risky multi-file edits
zen-ctl tx '{"action":"checkpoint","path":"/workspace","label":"pre-refactor"}'

# Diff or atomically roll back if an experiment fails
zen-ctl tx '{"action":"rollback","id":"<snapshot-id>"}'
```

## 3. Multimodal Visual Rendering (`zen-ctl render` / `view_image`)

Whenever editing visual deliverables (`.pptx`, `.docx`, `.xlsx`, `.pdf`, `.svg`, images) or web apps (`web://active`), render to PNG (optionally with `--grid` coordinate rulers) and inspect visually:

```bash
zen-ctl render /workspace/deck.pptx --out /tmp/preview --dpi 150 --first-page 1 --last-page 2
zen-ctl render web://active --out /tmp/web-preview
```

## 4. Persistent Browser (`web://active`) & Process–Disk Sync

- **Persistent Chromium (`web://active`)**:
  ```bash
  zen-ctl obs web://active
  zen-ctl mut web://active '{"op":"open","url":"http://127.0.0.1:8080/dashboard"}'
  zen-ctl mut web://active '{"action":"type","ref":"el:2","text":"INV-2049"}'
  zen-ctl mut web://active '{"action":"click","ref":"el:5"}'
  zen-ctl mut web://active '{"op":"flush"}'
  ```
- **Desktop App Config Persistence**: Applications such as `GIMP`, `VLC`, and `Thunderbird` overwrite their config files (`gimprc`, `vlcrc`, `prefs.js`) when exiting. Check `zen-ctl gui live-apps` and edit configs while the holding process is closed, or cleanly reload so live memory and disk remain synchronized.
- **Headless VS Code**: Use `code --install-extension`, `code --list-extensions`, and `~/.config/Code/User/settings.json` directly.
