# GHL CLI

Control your GoHighLevel **workflows, funnels, and pages** from Claude Code, in
plain English.

GoHighLevel's official API can only list workflow names, and has **no access to
funnels or pages at all**. This toolkit uses GHL's **internal API** (the same
calls the GHL website itself makes) so you can do the things the builder UI
makes slow:

**Workflows** (`engine/ghl_workflows.py`)
- List & audit every workflow (status, age, how many contacts are enrolled)
- Find dead test workflows and abandoned drafts to clean up
- Duplicate a template workflow (clones all steps + triggers in one click)
- Build nurture sequences, add form/tag triggers, edit steps
- Delete workflows (safely, with confirmation)

**Funnels & pages** (`engine/ghl_funnels.py`)
- List & inspect every funnel, its steps, and its pages
- Push HTML sections straight into a page's Custom Code elements (write your
  page as numbered HTML files, push, done — no copy-paste into the builder)
- Build a whole page from a folder of HTML files, one section per file
- Clone a funnel (all steps + pages) for next month's campaign
- Create new funnels and pages from scratch
- Delete funnels (safely, with double confirmation)

You do it all by talking to Claude Code: *"audit my workflows"*, *"push these
sections into my sales page"*, *"clone the workshop funnel and duplicate its
email workflow for September"*.

---

## ⚠️ Read this first
This uses GoHighLevel's **internal/unofficial API**. It is not supported by GHL
and may violate their terms of service. Use it on your own account, at your own
risk. Your tokens stay on your machine in a `.env` file that is never committed
or shared. There is no server, nothing leaves your computer except calls to GHL.

---

## Setup
See **[SETUP.md](SETUP.md)**. About 15 minutes, no coding required, and one
setup covers both tools. You install a small Chrome extension, copy a few
values, paste them into one file.

## Safety
Every change (create / duplicate / push / build / clone / edit / delete) is
**dry-run + confirm**. Claude always shows you exactly what will happen and
waits for your "yes" before anything touches your account. Deletes have an
extra confirmation, and for workflows Claude checks how many contacts are
enrolled first so you never nuke a workflow with live history. Pages you create
or edit stay **drafts** until you publish them in the GHL builder.

## What's in here
```
engine/ghl_workflows.py   the workflow tool (you don't edit this; Claude runs it)
engine/ghl_funnels.py     the funnel/page tool
engine/templates/         a real captured GHL section scaffold (used to build pages)
extension/                the Chrome extension that grabs your token (shared)
.claude/skills/           the Claude Code skills (the plain-English interface)
.env.example              copy to .env and fill in (see SETUP.md) — one .env for both
SETUP.md                  step-by-step setup
```

## How it works (for the curious)
The GHL web app authenticates with a Firebase token + a LeadConnector bearer
token. The capture extension reads those from your logged-in browser session.
Both tools use them to call `backend.leadconnectorhq.com` the same way the app
does. With the "refresh config" option, they renew their own tokens so you set
it up once and forget it.

## Limits
- Native GHL page elements (order forms, calendars, surveys) can't be authored
  from here — push your custom sections around them and drop the native element
  in the builder.
- Publishing a page is builder-only. Everything this writes lands as a draft.
- These are undocumented APIs; GHL can change them without notice. If something
  breaks after a GHL update, it needs a re-capture, not a workaround.

---

*Not affiliated with or endorsed by GoHighLevel.*
