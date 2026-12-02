#!/usr/bin/env python3
"""Audit reviewer access read-only by default; opt-in restores only demo selection.

Reads ASC_REVIEWER_PASSWORD from the environment; never prints credentials/tokens.
A successful authentication has Firebase's normal sign-in bookkeeping effects.
"""
import argparse
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


class VerificationError(Exception):
    pass


def request(url, *, token=None, payload=None, method=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = json.dumps(payload).encode() if payload is not None else None
    try:
        with urlopen(Request(url, data=data, headers=headers, method=method), timeout=20) as response:
            return json.load(response)
    except HTTPError as error:
        # Do not dump response bodies, requests, headers, credentials, or tokens.
        raise VerificationError(f"Service request failed (HTTP {error.code}); verify account/provider and document permissions.") from None
    except (URLError, TimeoutError):
        raise VerificationError("Service unavailable; verify connectivity and retry.") from None


def decode(field):
    if "mapValue" in field:
        return {key: decode(value) for key, value in field["mapValue"].get("fields", {}).items()}
    if "arrayValue" in field:
        return [decode(value) for value in field["arrayValue"].get("values", [])]
    return next(iter(field.values()), None)


def verify(*, restore_demo_selection=False):
    password = os.environ.get("ASC_REVIEWER_PASSWORD")
    if not password:
        raise VerificationError("ASC_REVIEWER_PASSWORD must be provided through a protected environment (not a command-line argument).")
    email = os.environ.get("ASC_REVIEWER_EMAIL", "lunchbunchappreview@gmail.com")
    source = (Path(__file__).resolve().parents[1] / "src/index.html").read_text()
    api_key = re.search(r'apiKey:\s*"([^"]+)"', source).group(1)
    project = re.search(r'projectId:\s*"([^"]+)"', source).group(1)
    session = request("https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=" + quote(api_key),
                      payload={"email": email, "password": password, "returnSecureToken": True})
    token, uid = session["idToken"], session["localId"]
    base = f"https://firestore.googleapis.com/v1/projects/{project}/databases/(default)/documents/"

    def document(path):
        result = request(base + path, token=token)
        return {key: decode(value) for key, value in result.get("fields", {}).items()}

    profile = document("users/" + quote(uid, safe=""))
    selected = profile.get("selectedGroup")
    if not isinstance(selected, str) or not selected:
        raise VerificationError("Password sign-in succeeded, but reviewer profile has no selected demo group.")
    group_path = "groups/" + quote(selected, safe="")
    group = document(group_path)
    member = document(group_path + "/members/" + quote(uid, safe=""))
    settings = group.get("settings", {})
    checks = {
        "password_sign_in": True,
        "selected_group_readable": True,
        "selected_group_is_review_demo": group.get("name") == "App Review Demo",
        "reviewer_is_manager": email in group.get("managers", []),
        "reviewer_is_member": member.get("email") == email,
        "group_active": group.get("status") != "frozen",
        "restaurants_available": bool(group.get("restaurants")),
        "review_notes_close_time_matches": settings.get("votingCloseTime") == "23:59",
        "review_notes_timezone_matches": settings.get("timezone") == "America/Chicago",
    }
    print(json.dumps(checks, indent=2))
    if not all(checks.values()):
        # Discover only the promised demo by name; do not log other groups or IDs.
        candidates = []
        next_page = ""
        while True:
            page = request(base + "groups?pageSize=100" + ("&pageToken=" + quote(next_page, safe="") if next_page else ""), token=token)
            for item in page.get("documents", []):
                data = {key: decode(value) for key, value in item.get("fields", {}).items()}
                if data.get("name") == "App Review Demo":
                    candidates.append((item["name"].split("/documents/", 1)[1], data))
            next_page = page.get("nextPageToken")
            if not next_page:
                break
        demo_checks = {"named_demo_group_unique": len(candidates) == 1}
        if len(candidates) == 1:
            demo_path, demo = candidates[0]
            try:
                demo_member = document(demo_path + "/members/" + quote(uid, safe=""))
                demo_checks["named_demo_reviewer_member"] = demo_member.get("email") == email
            except VerificationError:
                demo_checks["named_demo_reviewer_member"] = False
            demo_checks.update({
                "named_demo_reviewer_manager": email in demo.get("managers", []),
                "named_demo_active": demo.get("status") != "frozen",
                "named_demo_restaurants_available": bool(demo.get("restaurants")),
                "named_demo_close_time_matches": demo.get("settings", {}).get("votingCloseTime") == "23:59",
                "named_demo_timezone_matches": demo.get("settings", {}).get("timezone") == "America/Chicago",
                "profile_selects_named_demo": demo_path == group_path,
            })
        print(json.dumps(demo_checks, indent=2))
        if restore_demo_selection:
            ready = len(candidates) == 1 and all(value for key, value in demo_checks.items() if key != "profile_selects_named_demo")
            if not ready:
                raise VerificationError("Refusing repair: demo is not uniquely identifiable and fully ready. No data changed.")
            # This is the only write, explicitly requested by the opt-in flag.
            demo_id = demo_path.split("/", 1)[1]
            request(base + "users/" + quote(uid, safe="") + "?updateMask.fieldPaths=selectedGroup", token=token,
                    payload={"fields": {"selectedGroup": {"stringValue": demo_id}}}, method="PATCH")
            confirmed = document("users/" + quote(uid, safe=""))
            if confirmed.get("selectedGroup") != demo_id:
                raise VerificationError("Selection write was attempted but read-back did not confirm it. Reinspect before retrying.")
            print(json.dumps({"restored_demo_selection": True, "read_back_confirmed": True}))
            return {"restored_demo_selection": True, "read_back_confirmed": True}
        raise VerificationError("Reviewer prerequisites incomplete; no documents or account configuration were changed.")
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restore-demo-selection", action="store_true",
                        help="Explicitly restore ONLY reviewer profile.selectedGroup to the verified existing demo; requires authorization.")
    args = parser.parse_args()
    try:
        verify(restore_demo_selection=args.restore_demo_selection)
    except (VerificationError, KeyError, AttributeError, ValueError) as error:
        print(str(error) if isinstance(error, VerificationError) else "Unexpected service response; no credential details logged.", file=sys.stderr)
        sys.exit(1)
