---
name: ghl-workflows
description: "Read, audit, duplicate, edit, and delete the user's GoHighLevel workflows via GHL's internal API. Use when the user says: 'list my workflows', 'audit my workflows', 'clean up my workflows', 'find my test/empty workflows', 'duplicate workflow X', 'clone the template and rename it', 'what's inside workflow X', 'delete that test workflow', 'how many people are in workflow X', '/ghl-workflows'. Engine: engine/ghl_workflows.py."
user-invocable: true
---

# GHL WORKFLOWS

Lets the user control their GoHighLevel workflows in plain English. Reads the steps the normal GHL API can't see, and can duplicate, edit, audit, and delete.

**Engine:** `engine/ghl_workflows.py` (run with `python engine/ghl_workflows.py <cmd>`)
**Setup:** the user must complete `SETUP.md` first (a `.env` with their tokens).

---

## STEP 0 — first run / setup check

Run `python engine/ghl_workflows.py list`. If it prints `SETUP NEEDED: ...`, the user hasn't finished setup. Read the exact message and walk them through it using `SETUP.md`. Do NOT try to work around missing config or expired tokens, point them at the capture extension and wait.

If tokens expired mid-session (`Unauthorized`), tell them: "Open/refresh any GHL page, click the capture extension → Copy .env refresh config (or Copy .env tokens), paste into .env, then say go." If they used the set-once refresh option, the engine self-heals and this rarely happens.

---

## SAFETY (do not skip)

Every write is **dry-run + confirm**. NEVER create, duplicate, edit, or delete without first showing the user exactly what will change and getting an explicit "yes". The engine enforces this (writes no-op until `confirm=True`); you must also surface the plan and wait. Delete needs `confirm=True` AND `allow_delete=True`. This is the user's live account.

---

## What you can do

### Read / audit (safe)
- **List:** `python engine/ghl_workflows.py list [--search TERM]`
- **Inspect one:** `get <id>` (full steps) / `triggers <id>`
- **Enrollment:** `enrollment <id> [<id> ...]` → how many contacts ever entered (the key signal for safe deletes)
- **Audit:** list all, then for cleanup, combine status (draft vs published), last-updated age, and enrollment. Recommend keep/delete/review. Present as a table, never raw JSON. Rank delete candidates by: draft + old + zero enrollment = safest.

### Duplicate (write — dry-run + confirm)
`duplicate <sourceId> "New Name"` (dry-run) → show the user → on yes, add `--confirm`. GHL clones all steps + triggers server-side. Great for "copy my template for this week".

### Build a workflow (conversational — write, dry-run + confirm)
Don't assume a fixed shape. **Ask the user "what do you want to build?"**, map their description to the verified pieces, show the plan in plain English, confirm, then build.

Verified building blocks (any combination, any length):
- `create_workflow(name, confirm=True)` → empty draft, returns `{"id": ...}`.
- `build_nurture_sequence(workflow_id, emails, wait_days=N, confirm=True)` — `emails=[{"subject","body"}, ...]`, ANY number (3, 20, etc.), N days between each. Pull real copy from the user; don't invent it.
- `add_form_trigger(workflow_id, form_id, confirm=True)` — form-submission trigger. `list_forms(search=...)` to find the id. Attaches to EXISTING forms; can't create forms.
- `add_tag_trigger(workflow_id, tag, confirm=True)` — trigger when a contact tag is added.
- Uneven waits / tweaks: `get_workflow(id)` → edit `workflowData.templates[]` → `update_workflow(id, obj, confirm=True)`.

If the user asks for a step type NOT in this list (SMS, if/else, tag action, notification, goal, etc.): build what you can, tell them what you can't, and offer to capture it once with the extension so it can be added permanently. NEVER guess an uncaptured step format and write it live.

### Edit (write — dry-run + confirm)
Read with `get`, modify the object, then `update_workflow(id, obj, confirm=True)`. Always show a plain-language summary of what changes before confirming.

### Delete (write — DOUBLE guard)
`delete <id> [<id> ...] --confirm --allow-delete`. Always: (1) name exactly what will be deleted, (2) check enrollment first and warn if any workflow has contacts, (3) get explicit yes. Default to drafts with zero enrollment unless the user says otherwise.

---

## How to run a cleanup (the common job)

1. `list` everything. Count published vs draft.
2. Flag candidates: drafts not touched in a long time, obvious test names ("New Workflow : <number>"), clones ("Copy -").
3. For candidates, pull `enrollment` to confirm zero contacts. **Never recommend deleting a workflow with enrollment without flagging it loudly.**
4. Present a tiered table (safest first). Get the user to pick.
5. Dry-run the delete, show it, delete on confirm.

## Output style
- Concise. Tables, not raw JSON. After any write, state plainly what happened.
