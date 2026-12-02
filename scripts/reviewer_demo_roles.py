#!/usr/bin/env python3
"""Provision a pre-approved demo member; audit both roles; update private ASC notes.

Credentials come only from protected environment variables. No email is sent.
Default action is read-only (apart from normal sign-in bookkeeping).
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from urllib.parse import quote

from verify_reviewer_access import VerificationError, decode, request

MANAGER_EMAIL = 'lunchbunchappreview@gmail.com'
MEMBER_EMAIL = 'lunchbunchappreview+member@gmail.com'


def fields(document):
    return {key: decode(value) for key, value in document.get('fields', {}).items()}


def require_demo(group, manager_email, member_email):
    checks = {
        'named_demo': group.get('name') == 'App Review Demo',
        'exactly_one_demo_manager': group.get('managers') == [manager_email],
        'member_has_no_manager_role': member_email not in group.get('managers', []),
        'active_demo': group.get('status') != 'frozen',
        'populated_restaurants': bool(group.get('restaurants')),
        'demo_close_time': group.get('settings', {}).get('votingCloseTime') == '23:59',
        'demo_timezone': group.get('settings', {}).get('timezone') == 'America/Chicago',
    }
    if not all(checks.values()):
        print(json.dumps(checks))
        raise VerificationError('Demo role/configuration prerequisites failed; no provisioning attempted.')
    return checks


def run(action='audit'):
    manager_password = os.environ.get('ASC_REVIEWER_PASSWORD')
    member_password = os.environ.get('ASC_REVIEWER_MEMBER_PASSWORD')
    if not manager_password or not member_password:
        raise VerificationError('Both reviewer passwords must be supplied through the protected environment.')
    if manager_password == member_password:
        raise VerificationError('Demo identities must have distinct passwords.')
    source = (Path(__file__).resolve().parents[1] / 'src/index.html').read_text()
    api_key = re.search(r'apiKey:\s*"([^"]+)"', source).group(1)
    project = re.search(r'projectId:\s*"([^"]+)"', source).group(1)
    auth_base = 'https://identitytoolkit.googleapis.com/v1/accounts:'
    base = f'https://firestore.googleapis.com/v1/projects/{project}/databases/(default)/documents/'

    def sign_in(email, password):
        return request(auth_base + 'signInWithPassword?key=' + quote(api_key),
                       payload={'email': email, 'password': password, 'returnSecureToken': True})

    def get(path, session):
        return fields(request(base + path, token=session['idToken']))

    manager = sign_in(MANAGER_EMAIL, manager_password)
    profile = get('users/' + quote(manager['localId'], safe=''), manager)
    selected = profile.get('selectedGroup')
    if not isinstance(selected, str) or not selected:
        raise VerificationError('Manager has no selected group; refusing provisioning.')
    group_path = 'groups/' + quote(selected, safe='')
    group = get(group_path, manager)
    checks = require_demo(group, MANAGER_EMAIL, MEMBER_EMAIL)
    manager_member = get(group_path + '/members/' + quote(manager['localId'], safe=''), manager)
    if manager_member.get('email') != MANAGER_EMAIL:
        raise VerificationError('Manager membership must already exist.')

    created = False
    try:
        member = sign_in(MEMBER_EMAIL, member_password)
    except VerificationError as error:
        if action != 'provision' or 'HTTP 400' not in str(error):
            raise
        # Firebase refuses an existing identity with a different password.
        # Never reset a password or take over a conflicting existing identity.
        member = request(auth_base + 'signUp?key=' + quote(api_key),
                         payload={'email': MEMBER_EMAIL, 'password': member_password, 'returnSecureToken': True})
        created = True
    if member['localId'] == manager['localId']:
        raise VerificationError('Refusing: manager and member identities must be distinct.')
    member_path = 'users/' + quote(member['localId'], safe='')
    membership_path = group_path + '/members/' + quote(member['localId'], safe='')

    if action == 'provision':
        # Member writes only its own profile. Pre-approval is written with the
        # existing manager token, not by self-joining or elevating the new user.
        request(base + member_path + '?updateMask.fieldPaths=selectedGroup&updateMask.fieldPaths=displayName&updateMask.fieldPaths=email',
                token=member['idToken'], method='PATCH', payload={'fields': {
                    'selectedGroup': {'stringValue': selected},
                    'displayName': {'stringValue': 'App Review Member'},
                    'email': {'stringValue': MEMBER_EMAIL},
                }})
        try:
            existing = get(membership_path, manager)
        except VerificationError as error:
            if 'HTTP 404' not in str(error):
                raise
            existing = None
        if existing is None:
            request(base + membership_path + '?currentDocument.exists=false', token=manager['idToken'], method='PATCH', payload={'fields': {
                'email': {'stringValue': MEMBER_EMAIL},
                'displayName': {'stringValue': 'App Review Member'},
                'joinedAt': {'timestampValue': datetime.now(timezone.utc).isoformat()},
            }})
        elif existing.get('email') != MEMBER_EMAIL:
            raise VerificationError('Existing membership conflicts; refusing overwrite.')

    # Fresh authentication and independent read-back using EACH identity.
    member = sign_in(MEMBER_EMAIL, member_password)
    member_profile = get(member_path, member)
    member_group = get(group_path, member)
    membership = get(membership_path, member)
    pending_absent = False
    try:
        get(group_path + '/pendingMembers/' + quote(member['localId'], safe=''), member)
    except VerificationError as error:
        if 'HTTP 404' not in str(error):
            raise
        pending_absent = True
    checks.update({
        'distinct_password_identities': True,
        'manager_sign_in': True,
        'manager_approved_membership': True,
        'member_sign_in': True,
        'member_selects_same_demo': member_profile.get('selectedGroup') == selected,
        'member_approved_membership': membership.get('email') == MEMBER_EMAIL,
        'member_not_manager': MEMBER_EMAIL not in member_group.get('managers', []),
        'member_no_pending_approval': pending_absent,
    })
    print(json.dumps(checks, indent=2))
    if not all(checks.values()):
        raise VerificationError('Two-role acceptance failed; do not publish reviewer instructions.')
    if action == 'provision':
        print(json.dumps({'member_identity_created': created, 'preapproval_readback_verified': True}))
    if action == 'update-notes':
        import app_store_connect as asc
        import hmac
        def private_request(method, path, **kwargs):
            response = asc.requests.request(method, asc.BASE_URL + path,
                                            headers={'Authorization': 'Bearer ' + asc.token(), 'Content-Type': 'application/json'},
                                            timeout=30, **kwargs)
            if not response.ok:
                raise VerificationError(f'Private ASC request failed (HTTP {response.status_code}); no response body logged.')
            return response.json()

        versions = private_request('GET', '/apps/' + os.environ['ASC_APP_ID'] + '/appStoreVersions',
                                   params={'filter[platform]': 'IOS', 'limit': '50'})['data']
        versions = [version for version in versions if version['attributes'].get('versionString') == '1.0'
                    and version['attributes'].get('appStoreState') in {'REJECTED', 'DEVELOPER_REJECTED', 'PREPARE_FOR_SUBMISSION'}]
        if len(versions) != 1:
            raise VerificationError('Expected one editable version 1.0; no review metadata changed.')
        detail = private_request('GET', '/appStoreVersions/' + versions[0]['id'] + '/appStoreReviewDetail')['data']
        attrs = detail['attributes']
        if attrs.get('demoAccountName') != MANAGER_EMAIL or not hmac.compare_digest(attrs.get('demoAccountPassword') or '', manager_password):
            raise VerificationError('Primary ASC login differs from verified manager; no metadata changed.')
        notes = (
            'Two demo accounts are available in the same pre-populated App Review Demo group. '
            'For BOTH accounts, tap Sign in with Email on the launch screen; do not choose Google or Apple.\n\n'
            'MANAGER DEMO\nEmail: ' + MANAGER_EMAIL + '\nPassword: use the primary Sign-In Information password above.\n'
            'This is the group manager. Inspect voting/results/history, restaurant settings, member management, approval controls and notification settings. '
            'The existing demo group is active; no real purchase is needed to access it.\n\n'
            'MEMBER DEMO\nEmail: ' + MEMBER_EMAIL + '\nPassword: ' + member_password + '\n'
            'This is a separate, already-approved ordinary member of the SAME group, with no manager privileges. '
            'No payment, invitation acceptance or waiting for approval is needed. Inspect member voting/results/history and personal settings.\n\n'
            'Sign out between accounts. Voting closes at 11:59 PM America/Chicago. '
            'New non-demo members normally request access and wait for manager approval; this demo member is already approved. '
            'Only managers subscribe to create/manage groups; ordinary members join free.'
        )
        if len(notes) > 4000:
            raise VerificationError('Notes exceed Apple limit; no metadata changed.')
        path = '/appStoreReviewDetails/' + detail['id']
        private_request('PATCH', path, json={'data': {'type': 'appStoreReviewDetails', 'id': detail['id'], 'attributes': {'notes': notes}}})
        confirmed = private_request('GET', path)['data']['attributes']
        if confirmed.get('notes') != notes or confirmed.get('demoAccountName') != MANAGER_EMAIL:
            raise VerificationError('Review notes write attempted but read-back mismatch; inspect before retrying.')
        print(json.dumps({'private_review_notes_updated': True, 'both_roles_labelled': True, 'credentials_readback_confirmed': True}))
    return checks


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['audit', 'provision', 'update-notes'], nargs='?', default='audit')
    try:
        run(parser.parse_args().action)
    except VerificationError as error:
        raise SystemExit(str(error)) from None
    except Exception:
        # Never emit raw API objects/tracebacks that could include private notes.
        raise SystemExit('Unexpected service response; details suppressed to protect reviewer credentials.') from None
