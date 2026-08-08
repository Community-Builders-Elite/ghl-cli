"""
GHL Workflow CLI — control your GoHighLevel workflows from Claude Code.

Read, audit, duplicate, edit, and delete GoHighLevel workflows through GHL's
internal API. The normal GHL API can only list workflow names; this can see the
steps, clone them, and clean them up.

You should not need to read this file. Talk to Claude Code in plain English
("list my workflows", "duplicate X", "find empty test workflows") and it runs
this for you. This docstring is here so Claude knows how it works.

SETUP (one time): see SETUP.md. You need a .env file with:
    GHL_LOCATION_ID            your sub-account id
    GHL_FIREBASE_REFRESH_TOKEN  } from the capture extension, set-once auto-refresh
    GHL_FIREBASE_API_KEY        }
  (or, per-session instead of the two Firebase lines:)
    GHL_INTERNAL_BEARER
    GHL_INTERNAL_TOKEN_ID
  optional but needed for create/delete:
    GHL_COMPANY_ID, GHL_USER_ID

SAFETY: every write (create/duplicate/edit/delete) is dry-run + confirm. Nothing
changes your account until confirm=True is passed. Delete needs confirm=True AND
allow_delete=True. The Claude skill always shows you the plan and waits for your yes.
"""

import argparse
import json
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

BASE = "https://backend.leadconnectorhq.com"
SECURETOKEN_URL = "https://securetoken.googleapis.com/v1/token"
LOGIN_TOKEN_URL = f"{BASE}/oauth/2/login/token"


class GHLAuthError(RuntimeError):
    """Tokens missing or expired."""


class GHLConfigError(RuntimeError):
    """Required .env config missing."""


def _refresh_firebase_id_token(refresh_token, api_key):
    r = requests.post(SECURETOKEN_URL, params={"key": api_key},
                      data={"grant_type": "refresh_token", "refresh_token": refresh_token},
                      timeout=30)
    if not r.ok:
        raise GHLAuthError(
            "Token refresh failed. Your refresh token may have been revoked. "
            "Re-grab it from the capture extension ('Copy .env refresh config')."
        )
    j = r.json()
    return j.get("id_token"), j.get("refresh_token")


class GHLWorkflows:
    def __init__(self):
        self.location_id = os.environ.get("GHL_LOCATION_ID", "")
        self.company_id = os.environ.get("GHL_COMPANY_ID", "")
        self.user_id = os.environ.get("GHL_USER_ID", "")
        self.bearer = os.environ.get("GHL_INTERNAL_BEARER", "")
        self.token_id = os.environ.get("GHL_INTERNAL_TOKEN_ID", "")
        self.refresh_token = os.environ.get("GHL_FIREBASE_REFRESH_TOKEN", "")
        self.firebase_key = os.environ.get("GHL_FIREBASE_API_KEY", "")
        self.company_age = int(os.environ.get("GHL_COMPANY_AGE", "1"))
        self._refreshed = False

        if not self.location_id:
            raise GHLConfigError(
                "GHL_LOCATION_ID is not set in .env. See SETUP.md step 2 "
                "(it's the long ID in your GHL URL after /location/)."
            )
        if not self.bearer and not (self.refresh_token and self.firebase_key):
            raise GHLAuthError(
                "No auth tokens in .env. Open the capture extension and either:\n"
                "  - click 'Copy .env refresh config' (recommended, set-once), or\n"
                "  - click 'Copy .env tokens' (lasts ~1 hour)\n"
                "then paste into .env. See SETUP.md steps 3-4."
            )

    # ---- auth ----
    def _can_autorefresh(self):
        return bool(self.refresh_token and self.firebase_key)

    def _do_refresh(self):
        new_id, new_rt = _refresh_firebase_id_token(self.refresh_token, self.firebase_key)
        if not new_id:
            raise GHLAuthError("Token refresh returned nothing usable.")
        self.token_id = new_id
        if new_rt:
            self.refresh_token = new_rt
        r = requests.post(LOGIN_TOKEN_URL,
                          headers={"token-id": new_id, "channel": "APP", "source": "WEB_USER",
                                   "version": "2021-07-28", "content-type": "application/json"},
                          json={}, timeout=30)
        if r.ok:
            try:
                d = r.json()
                tok = d.get("access_token") or d.get("accessToken") or d.get("token") or ""
                if tok:
                    self.bearer = tok
            except ValueError:
                pass
        self._refreshed = True

    def _persist_refresh(self):
        if not self.refresh_token:
            return
        env = ROOT / ".env"
        try:
            lines = env.read_text(encoding="utf-8").splitlines()
        except OSError:
            return
        out, found = [], False
        for ln in lines:
            if ln.startswith("GHL_FIREBASE_REFRESH_TOKEN="):
                out.append(f"GHL_FIREBASE_REFRESH_TOKEN={self.refresh_token}"); found = True
            else:
                out.append(ln)
        if not found:
            out.append(f"GHL_FIREBASE_REFRESH_TOKEN={self.refresh_token}")
        try:
            env.write_text("\n".join(out) + "\n", encoding="utf-8")
        except OSError:
            pass

    def _headers(self):
        h = {
            "authorization": self.bearer if self.bearer.lower().startswith("bearer ")
            else f"Bearer {self.bearer}",
            "channel": "APP", "source": "WEB_USER", "version": "2021-07-28",
            "accept": "application/json, text/plain, */*", "content-type": "application/json",
        }
        if self.token_id:
            h["token-id"] = self.token_id
        return h

    def _req(self, method, path, params=None, body=None, _retry=True):
        if not self.bearer and self._can_autorefresh() and not self._refreshed:
            self._do_refresh(); self._persist_refresh()
        r = requests.request(method, f"{BASE}{path}", headers=self._headers(),
                             params=params, json=body, timeout=30)
        if r.status_code == 401:
            if _retry and self._can_autorefresh():
                self._refreshed = False
                self._do_refresh(); self._persist_refresh()
                return self._req(method, path, params=params, body=body, _retry=False)
            raise GHLAuthError(
                "Unauthorized (tokens expired). Re-grab from the capture extension "
                "and update .env. See SETUP.md."
            )
        if not r.ok:
            raise RuntimeError(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
        if r.text:
            try:
                return r.json()
            except ValueError:
                return r.text
        return None

    def _require(self, *fields):
        missing = [f for f in fields if not getattr(self, f)]
        if missing:
            names = {"company_id": "GHL_COMPANY_ID", "user_id": "GHL_USER_ID"}
            raise GHLConfigError(
                "This action needs: " + ", ".join(names.get(m, m) for m in missing) +
                " in .env. See SETUP.md (optional config section)."
            )

    # ---- READ ----
    def list_workflows(self, search=None):
        data = self._req("GET", "/workflows/", params={"locationId": self.location_id})
        wfs = data.get("workflows", []) if isinstance(data, dict) else []
        if search:
            s = search.lower()
            wfs = [w for w in wfs if s in (w.get("name", "").lower())]
        return wfs

    def get_workflow(self, workflow_id):
        return self._req("GET", f"/workflow/{self.location_id}/{workflow_id}")

    def get_triggers(self, workflow_id):
        return self._req("GET", f"/workflow/{self.location_id}/{workflow_id}/trigger")

    def enrollment(self, workflow_ids):
        """How many contacts have ever been enrolled (for safe-to-delete checks)."""
        if isinstance(workflow_ids, str):
            workflow_ids = [workflow_ids]
        return self._req("GET", "/workflows/status/search/enroll-stats-cache",
                         params={"workflowIds": workflow_ids, "locationId": self.location_id})

    # ---- WRITE (dry-run + confirm) ----
    def _dry(self, action, detail):
        return {"dryRun": True, "action": action, "detail": detail,
                "note": "Pass confirm=True to execute."}

    def duplicate_workflow(self, source_id, new_name, parent_id=None, confirm=False):
        self._require("company_id")
        if not confirm:
            return self._dry("duplicate", {"source_id": source_id, "new_name": new_name})
        body = {"new_workflow_name": new_name, "workflow_id": source_id, "parentId": parent_id,
                "company_id": self.company_id, "company_age": self.company_age}
        return self._req("POST", f"/workflow/{self.location_id}", body=body)

    def update_workflow(self, workflow_id, workflow_obj, confirm=False):
        if not confirm:
            return self._dry("update", {"workflow_id": workflow_id,
                                        "name": workflow_obj.get("name")})
        return self._req("PUT", f"/workflow/{self.location_id}/{workflow_id}", body=workflow_obj)

    def create_workflow(self, name, confirm=False):
        """Create an empty draft workflow shell. Add steps via build_nurture_sequence."""
        self._require("company_id")
        if not confirm:
            return self._dry("create", {"name": name})
        body = {"name": name, "status": "draft", "parentId": None,
                "updatedBy": self.user_id, "modifiedSteps": [], "deletedSteps": [],
                "createdSteps": [], "senderAddress": {}, "stopOnResponse": False,
                "allowMultiple": False, "allowMultipleOpportunity": False,
                "autoMarkAsRead": False, "eventStartDate": "", "timezone": "account",
                "workflowData": {"templates": []}, "triggersChanged": False,
                "oldTriggers": [], "newTriggers": [],
                "company_id": self.company_id, "company_age": self.company_age}
        return self._req("POST", f"/workflow/{self.location_id}", body=body)

    def set_trigger(self, workflow_id, trigger, confirm=False):
        body = dict(trigger)
        body.setdefault("workflowId", workflow_id)
        body.setdefault("location_id", self.location_id)
        body.setdefault("company_id", self.company_id)
        if not confirm:
            return self._dry("set_trigger", {"workflow_id": workflow_id,
                                             "type": trigger.get("type")})
        return self._req("POST", f"/workflow/{self.location_id}/trigger", body=body)

    # ---- STEP BUILDERS (verified shapes, tested 2026-06-22) ----
    @staticmethod
    def _email_step(step_id, order, subject, body, next_id, workflow_id):
        return {"id": step_id, "order": order, "type": "email", "name": "Email",
                "next": next_id,
                "attributes": {"isCloned": False, "fieldDefaults": {},
                    "trackingOptions": {"hasTrackingLinks": False, "hasUtmTracking": False,
                                        "hasTags": False, "sourceId": f"{workflow_id}:{step_id}"},
                    "conditions": [], "subject": subject,
                    "html": f'<p style="font-family:verdana,geneva,sans-serif;font-size:16px">{body}</p>',
                    "attachments": []}}

    @staticmethod
    def _wait_step(step_id, order, next_id, days=1):
        return {"id": step_id, "order": order, "type": "wait", "name": "Wait",
                "next": next_id,
                "attributes": {"type": "time",
                    "startAfter": {"type": "days", "value": days, "when": "after"},
                    "name": "Wait", "cat": "", "timePeriodInputMode": "standard",
                    "unitInputMode": "standard", "isHybridAction": True,
                    "hybridActionType": "wait", "convertToMultipath": False, "transitions": []}}

    def build_nurture_sequence(self, workflow_id, emails, wait_days=1, confirm=False):
        """Populate an existing workflow with an N-email nurture sequence, with a
        wait between each email. emails = [{"subject":..., "body":...}, ...]."""
        import uuid
        if not confirm:
            return self._dry("build_nurture_sequence",
                             {"workflow_id": workflow_id, "emails": len(emails),
                              "wait_days": wait_days})
        wf = self.get_workflow(workflow_id)
        steps, created = [], []
        ids = [str(uuid.uuid4()) for _ in range(len(emails) * 2 - 1)]
        order = 0
        for i, em in enumerate(emails):
            sid = ids[order]; created.append(sid)
            nxt = ids[order + 1] if order + 1 < len(ids) else None
            steps.append(self._email_step(sid, order, em["subject"], em["body"], nxt, workflow_id))
            order += 1
            if i < len(emails) - 1:
                wid_ = ids[order]; created.append(wid_)
                steps.append(self._wait_step(wid_, order, ids[order + 1], days=wait_days))
                order += 1
        wf.setdefault("workflowData", {})["templates"] = steps
        wf["createdSteps"] = created
        return self.update_workflow(workflow_id, wf, confirm=True)

    def add_form_trigger(self, workflow_id, form_id, confirm=False):
        """Add a form-submission trigger. Attaches to an EXISTING form (cannot create forms)."""
        trigger = {
            "status": "draft", "workflowId": workflow_id, "schedule_config": {},
            "conditions": [{"operator": "is-any-of", "field": "form.id",
                            "value": [form_id], "title": "Form is", "type": "string"}],
            "type": "form_submission", "masterType": "highlevel", "name": "Form Submitted",
            "actions": [{"workflow_id": workflow_id, "type": "add_to_workflow"}],
            "active": True, "triggersChanged": True, "location_id": self.location_id,
            "company_id": self.company_id, "company_age": self.company_age,
        }
        return self.set_trigger(workflow_id, trigger, confirm=confirm)

    def add_tag_trigger(self, workflow_id, tag, confirm=False):
        """Add a 'contact tag added' trigger. Verified shape (captured 2026-06-22)."""
        trigger = {
            "status": "draft", "workflowId": workflow_id, "schedule_config": {},
            "conditions": [{"field": "tagsAdded", "id": "tag-added", "title": "Tag Added",
                            "type": "select", "value": tag, "operator": "index-of-true"}],
            "type": "contact_tag", "masterType": "highlevel", "name": f"Tag Added: {tag}",
            "actions": [{"workflow_id": workflow_id, "type": "add_to_workflow"}],
            "active": True, "triggersChanged": True, "location_id": self.location_id,
            "company_id": self.company_id, "company_age": self.company_age,
        }
        return self.set_trigger(workflow_id, trigger, confirm=confirm)

    def list_forms(self, search=None, limit=200):
        """List forms (id is in `_id`). For picking a trigger target."""
        r = self._req("GET", "/forms/", params={"locationId": self.location_id, "limit": limit})
        forms = r.get("forms", []) if isinstance(r, dict) else []
        if search:
            s = search.lower()
            forms = [f for f in forms if s in (f.get("name", "").lower())]
        return [{"id": f.get("_id"), "name": f.get("name")} for f in forms]

    def delete_workflows(self, workflow_ids, confirm=False, allow_delete=False):
        self._require("user_id")
        if isinstance(workflow_ids, str):
            workflow_ids = [workflow_ids]
        if not (confirm and allow_delete):
            return self._dry("delete", {"workflow_ids": workflow_ids,
                                        "guard": "needs confirm=True AND allow_delete=True"})
        body = {"type": "workflow", "workflowIds": workflow_ids, "updatedBy": self.user_id}
        return self._req("DELETE", f"/workflow/{self.location_id}/delete", body=body)


def _print(o):
    print(json.dumps(o, indent=2, ensure_ascii=False))


def main():
    p = argparse.ArgumentParser(description="GHL Workflow CLI")
    sub = p.add_subparsers(dest="cmd", required=True)
    pl = sub.add_parser("list"); pl.add_argument("--search")
    pg = sub.add_parser("get"); pg.add_argument("workflow_id")
    pt = sub.add_parser("triggers"); pt.add_argument("workflow_id")
    pe = sub.add_parser("enrollment"); pe.add_argument("workflow_ids", nargs="+")
    pd = sub.add_parser("duplicate"); pd.add_argument("source_id"); pd.add_argument("new_name")
    pd.add_argument("--confirm", action="store_true")
    px = sub.add_parser("delete"); px.add_argument("workflow_ids", nargs="+")
    px.add_argument("--confirm", action="store_true"); px.add_argument("--allow-delete", action="store_true")
    a = p.parse_args()
    try:
        api = GHLWorkflows()
        if a.cmd == "list":
            wfs = api.list_workflows(search=a.search)
            print(f"{len(wfs)} workflows" + (f" matching '{a.search}'" if a.search else ""))
            for w in wfs:
                print(f"  {w.get('status','?'):10} {w.get('id')}  {w.get('name')}")
        elif a.cmd == "get":
            _print(api.get_workflow(a.workflow_id))
        elif a.cmd == "triggers":
            _print(api.get_triggers(a.workflow_id))
        elif a.cmd == "enrollment":
            _print(api.enrollment(a.workflow_ids))
        elif a.cmd == "duplicate":
            _print(api.duplicate_workflow(a.source_id, a.new_name, confirm=a.confirm))
        elif a.cmd == "delete":
            _print(api.delete_workflows(a.workflow_ids, confirm=a.confirm, allow_delete=a.allow_delete))
    except (GHLAuthError, GHLConfigError) as e:
        print(f"\nSETUP NEEDED: {e}\n", file=sys.stderr); sys.exit(2)


if __name__ == "__main__":
    main()
