#!/usr/bin/env python3
"""Inspect or resubmit Lunch Bunch through the App Store Connect API."""

from __future__ import annotations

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
    builds = list_all(
        f"/apps/{app_id}/builds",
        {
            "limit": "10",
        },
    )
    builds.sort(key=lambda build: build["attributes"].get("uploadedDate", ""), reverse=True)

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
    print(f"Submitting iOS version {version_string} ({version_id}) with build {build['id']}")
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


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "inspect"
    if action == "inspect":
        inspect()
    elif action == "resubmit":
        resubmit()
    else:
        raise SystemExit(f"Unknown action: {action}")
