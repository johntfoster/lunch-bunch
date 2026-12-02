#!/usr/bin/env python3
"""Inspect or resubmit Lunch Bunch through the App Store Connect API."""

from __future__ import annotations

import hmac
import os
import sys
import time
from typing import Any

import jwt
import requests


BASE_URL = "https://api.appstoreconnect.apple.com/v1"


def token() -> str:
    return jwt.encode(
        {
            "iss": os.environ["ASC_ISSUER_ID"],
            "iat": int(time.time()),
            "exp": int(time.time()) + 15 * 60,
            "aud": "appstoreconnect-v1",
        },
        os.environ["ASC_API_KEY_P8"].replace("\\n", "\n"),
        algorithm="ES256",
        headers={"kid": os.environ["ASC_KEY_ID"], "typ": "JWT"},
    )


def request(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
    response = requests.request(
        method,
        f"{BASE_URL}{path}",
        headers={"Authorization": f"Bearer {token()}", "Content-Type": "application/json"},
        timeout=60,
        **kwargs,
    )
    if not response.ok:
        print(f"App Store Connect {method} {path} failed ({response.status_code})")
        print(response.text)
        response.raise_for_status()
    return response.json() if response.content else {}


def list_all(path: str, params: dict[str, str]) -> list[dict[str, Any]]:
    payload = request("GET", path, params=params)
    items = list(payload.get("data", []))
    while next_url := payload.get("links", {}).get("next"):
        response = requests.get(
            next_url,
            headers={"Authorization": f"Bearer {token()}"},
            timeout=60,
        )
        response.raise_for_status()
        payload = response.json()
        items.extend(payload.get("data", []))
    return items


def get_review_submissions(app_id: str) -> list[dict[str, Any]]:
    submissions = list_all(
        f"/apps/{app_id}/reviewSubmissions",
        {"limit": "50"},
    )
    for submission in submissions:
        submission["reviewItems"] = list_all(
            f"/reviewSubmissions/{submission['id']}/items",
            {"limit": "50"},
        )
    return submissions


def get_builds(app_id: str) -> list[dict[str, Any]]:
    builds = list_all(
        f"/apps/{app_id}/builds",
        {"limit": "200"},
    )
    builds = list({build["id"]: build for build in builds}.values())
    builds.sort(key=lambda build: build["attributes"].get("uploadedDate", ""), reverse=True)
    return builds


def inspect() -> list[dict[str, Any]]:
    app_id = os.environ["ASC_APP_ID"]
    versions = list_all(
        f"/apps/{app_id}/appStoreVersions",
        {
            "filter[platform]": "IOS",
            "include": "build,appStoreVersionSubmission",
            "limit": "50",
        },
    )
    builds = get_builds(app_id)
    submissions = get_review_submissions(app_id)
    review_details = []
    for version in versions:
        details = request(
            "GET",
            f"/appStoreVersions/{version['id']}/appStoreReviewDetail",
        ).get("data")
        if details:
            review_details.append(details)

    print("iOS versions:")
    for version in versions:
        attrs = version["attributes"]
        build_id = version.get("relationships", {}).get("build", {}).get("data", {}) or {}
        submission_id = (
            version.get("relationships", {})
            .get("appStoreVersionSubmission", {})
            .get("data", {})
            or {}
        )
        print(
            f"- id={version['id']} version={attrs.get('versionString')} "
            f"state={attrs.get('appStoreState')} build={build_id.get('id', 'none')} "
            f"submission={submission_id.get('id', 'none')}"
        )

    print("Latest builds:")
    for build in builds:
        attrs = build["attributes"]
        print(
            f"- id={build['id']} version={attrs.get('version')} "
            f"uploaded={attrs.get('uploadedDate')} expired={attrs.get('expired')} "
            f"processingState={attrs.get('processingState')}"
        )

    print("Review submissions:")
    for submission in submissions:
        attrs = submission["attributes"]
        item_ids = ",".join(
            f"{item['id']}:{item.get('attributes', {}).get('state')}"
            for item in submission["reviewItems"]
        ) or "none"
        print(
            f"- id={submission['id']} state={attrs.get('state')} "
            f"platform={attrs.get('platform')} items={item_ids}"
        )

    print("App Review details:")
    for details in review_details:
        attrs = details["attributes"]
        print(
            f"- id={details['id']} demoAccountRequired={attrs.get('demoAccountRequired')} "
            f"demoAccountName={attrs.get('demoAccountName')} "
            f"contactEmail={attrs.get('contactEmail')}"
        )
        # Compare in the protected runner; never print the password from either source.
        supplied = os.environ.get("ASC_REVIEWER_PASSWORD")
        stored = attrs.get("demoAccountPassword")
        comparable = isinstance(stored, str) and bool(stored) and bool(supplied)
        matches = hmac.compare_digest(stored, supplied) if comparable else None
        print(f"  reviewerPasswordMatchesProtected={matches}")
    return versions


def resubmit() -> None:
    versions = inspect()
    candidates = [
        version
        for version in versions
        if version["attributes"].get("appStoreState")
        in {"REJECTED", "DEVELOPER_REJECTED", "PREPARE_FOR_SUBMISSION"}
    ]
    if len(candidates) != 1:
        states = ", ".join(
            f"{v['attributes'].get('versionString')}={v['attributes'].get('appStoreState')}"
            for v in versions
        )
        raise SystemExit(
            f"Expected exactly one resubmittable version; found {len(candidates)}. States: {states}"
        )

    version = candidates[0]
    build = version.get("relationships", {}).get("build", {}).get("data")
    if not build:
        raise SystemExit("The resubmittable version has no selected build; refusing to submit.")

    version_id = version["id"]
    version_string = version["attributes"].get("versionString")
    review_details = request(
        "GET",
        f"/appStoreVersions/{version_id}/appStoreReviewDetail",
    )["data"]
    reviewer_password = os.environ.get("ASC_REVIEWER_PASSWORD")
    if not reviewer_password:
        raise SystemExit("ASC_REVIEWER_PASSWORD is not configured.")
    request(
        "PATCH",
        f"/appStoreReviewDetails/{review_details['id']}",
        json={
            "data": {
                "type": "appStoreReviewDetails",
                "id": review_details["id"],
                "attributes": {
                    "demoAccountRequired": True,
                    "demoAccountName": "lunchbunchappreview@gmail.com",
                    "demoAccountPassword": reviewer_password,
                    "notes": (
                        "On the launch screen, tap Sign in with Email, then use the "
                        "demo account credentials provided above. Do not select Sign in "
                        "with Google. The account opens the App Review Demo group with "
                        "manager access to voting, results, history, restaurant settings, "
                        "member management, and notification settings. Voting in the demo "
                        "group closes at 11:59 PM America/Chicago."
                    ),
                },
            }
        },
    )
    print("Updated App Review demo account access.")
    time.sleep(15)

    valid_builds = [
        candidate
        for candidate in get_builds(os.environ["ASC_APP_ID"])
        if candidate["attributes"].get("processingState") == "VALID"
        and not candidate["attributes"].get("expired")
    ]
    if not valid_builds:
        raise SystemExit("No valid, unexpired builds are available for submission.")
    latest_build = valid_builds[0]
    if latest_build["id"] != build["id"]:
        request(
            "PATCH",
            f"/appStoreVersions/{version_id}",
            json={
                "data": {
                    "type": "appStoreVersions",
                    "id": version_id,
                    "relationships": {
                        "build": {
                            "data": {"type": "builds", "id": latest_build["id"]}
                        }
                    },
                }
            },
        )
        build = {"id": latest_build["id"]}
        print(f"Selected latest valid build: {build['id']}")
        time.sleep(10)

    request(
        "PATCH",
        f"/builds/{build['id']}",
        json={
            "data": {
                "type": "builds",
                "id": build["id"],
                "attributes": {"usesNonExemptEncryption": False},
            }
        },
    )
    print("Confirmed exempt encryption usage for the selected build.")
    time.sleep(10)

    print(f"Submitting iOS version {version_string} ({version_id}) with build {build['id']}")
    submissions = get_review_submissions(os.environ["ASC_APP_ID"])
    unresolved_submissions = [
        submission
        for submission in submissions
        if submission["attributes"].get("state") == "UNRESOLVED_ISSUES"
    ]
    if len(unresolved_submissions) > 1:
        ids = ", ".join(submission["id"] for submission in unresolved_submissions)
        raise SystemExit(f"Multiple unresolved submissions found; refusing to guess: {ids}")

    if unresolved_submissions:
        rejected_submission_id = unresolved_submissions[0]["id"]
        request(
            "PATCH",
            f"/reviewSubmissions/{rejected_submission_id}",
            json={
                "data": {
                    "type": "reviewSubmissions",
                    "id": rejected_submission_id,
                    "attributes": {"canceled": True},
                }
            },
        )
        print(f"Canceled unresolved review submission: {rejected_submission_id}")
        time.sleep(10)

    ready_drafts = [
        submission
        for submission in submissions
        if submission["attributes"].get("state") == "READY_FOR_REVIEW"
        and not submission["reviewItems"]
    ]
    if len(ready_drafts) > 1:
        ids = ", ".join(submission["id"] for submission in ready_drafts)
        raise SystemExit(f"Multiple empty review drafts found; refusing to guess: {ids}")

    if ready_drafts:
        submission_id = ready_drafts[0]["id"]
        print(f"Reusing empty review submission: {submission_id}")
    else:
        submission = request(
            "POST",
            "/reviewSubmissions",
            json={
                "data": {
                    "type": "reviewSubmissions",
                    "attributes": {"platform": "IOS"},
                    "relationships": {
                        "app": {
                            "data": {"type": "apps", "id": os.environ["ASC_APP_ID"]}
                        }
                    },
                }
            },
        )
        submission_id = submission["data"]["id"]
        print(f"Review submission created: {submission_id}")

    draft_items = list_all(
        f"/reviewSubmissions/{submission_id}/items",
        {"limit": "50"},
    )
    if not draft_items:
        item = request(
            "POST",
            "/reviewSubmissionItems",
            json={
                "data": {
                    "type": "reviewSubmissionItems",
                    "relationships": {
                        "reviewSubmission": {
                            "data": {"type": "reviewSubmissions", "id": submission_id}
                        },
                        "appStoreVersion": {
                            "data": {"type": "appStoreVersions", "id": version_id}
                        },
                    },
                }
            },
        )
        print(f"Review item created: {item['data']['id']}")
        time.sleep(10)

    submitted = request(
        "PATCH",
        f"/reviewSubmissions/{submission_id}",
        json={
            "data": {
                "type": "reviewSubmissions",
                "id": submission_id,
                "attributes": {"submitted": True},
            }
        },
    )
    print(
        f"Review submission state: "
        f"{submitted.get('data', {}).get('attributes', {}).get('state')}"
    )

    # Remove only empty READY_FOR_REVIEW drafts. The current one was created by a
    # failed automation attempt before the existing rejected submission was found.
    for draft in submissions:
        if (
            draft["id"] != submission_id
            and not draft["reviewItems"]
            and draft["attributes"].get("state") == "READY_FOR_REVIEW"
        ):
            request("DELETE", f"/reviewSubmissions/{draft['id']}")
            print(f"Removed empty review submission: {draft['id']}")


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "inspect"
    if action == "inspect":
        inspect()
    elif action == "resubmit":
        resubmit()
    else:
        raise SystemExit(f"Unknown action: {action}")
