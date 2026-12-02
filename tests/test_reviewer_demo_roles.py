import contextlib
import importlib.util
import io
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reviewer_demo_roles as roles


def document(values):
    def value(item):
        if isinstance(item, dict):
            return {'mapValue': {'fields': {key: value(v) for key, v in item.items()}}}
        if isinstance(item, list):
            return {'arrayValue': {'values': [value(v) for v in item]}}
        return {'stringValue': item}
    return {'fields': {key: value(item) for key, item in values.items()}}


class RoleDemoTests(unittest.TestCase):
    def setUp(self):
        self.group = {'name': 'App Review Demo', 'managers': [roles.MANAGER_EMAIL],
                      'restaurants': ['Test Tacos'], 'settings': {'votingCloseTime': '23:59', 'timezone': 'America/Chicago'}}
        self.docs = {'users/manager': document({'selectedGroup': 'demo'}),
                     'groups/demo': document(self.group),
                     'groups/demo/members/manager': document({'email': roles.MANAGER_EMAIL}),
                     'users/member': document({'selectedGroup': 'demo'}),
                     'groups/demo/members/member': document({'email': roles.MEMBER_EMAIL})}
        self.created = True
        self.writes = []
        self.env = patch.dict(os.environ, {'ASC_REVIEWER_PASSWORD': 'manager-fixture-password', 'ASC_REVIEWER_MEMBER_PASSWORD': 'member-fixture-password'})
        self.env.start()
        self.addCleanup(self.env.stop)

    def service(self, url, **kwargs):
        if 'signInWithPassword?' in url:
            manager = kwargs['payload']['email'] == roles.MANAGER_EMAIL
            if not manager and not self.created:
                raise roles.VerificationError('Service request failed (HTTP 400)')
            return {'idToken': 'manager-token' if manager else 'member-token', 'localId': 'manager' if manager else 'member'}
        if 'signUp?' in url:
            self.created = True
            self.writes.append(('signup', kwargs))
            return {'idToken': 'member-token', 'localId': 'member'}
        path = url.split('/documents/', 1)[1].split('?', 1)[0]
        if kwargs.get('method') == 'PATCH':
            self.writes.append((url, kwargs))
            self.docs[path] = kwargs['payload']
            return self.docs[path]
        if path not in self.docs:
            raise roles.VerificationError('Service request failed (HTTP 404)')
        return self.docs[path]

    def execute(self, action='audit'):
        with patch.object(roles, 'request', side_effect=self.service), contextlib.redirect_stdout(io.StringIO()) as output:
            result = roles.run(action)
        self.assertNotIn('fixture-password', output.getvalue())
        self.assertNotIn('manager-token', output.getvalue())
        return result

    def test_audit_uses_no_writes_and_verifies_distinct_roles(self):
        self.assertTrue(all(self.execute().values()))
        self.assertEqual(self.writes, [])

    def test_provision_creates_identity_and_manager_approved_member_only(self):
        self.created = False
        del self.docs['users/member']
        del self.docs['groups/demo/members/member']
        self.assertTrue(all(self.execute('provision').values()))
        self.assertEqual(len(self.writes), 3)
        membership = self.writes[-1]
        self.assertIn('groups/demo/members/member?currentDocument.exists=false', membership[0])
        self.assertEqual(membership[1]['token'], 'manager-token')
        self.assertNotIn('managers', membership[1]['payload']['fields'])

    def test_rerun_preserves_existing_membership(self):
        self.execute('provision')
        self.assertEqual(len(self.writes), 1)
        self.assertIn('users/member?', self.writes[0][0])

    def test_extra_manager_refuses_before_creating_member(self):
        self.group['managers'].append(roles.MEMBER_EMAIL)
        self.docs['groups/demo'] = document(self.group)
        with self.assertRaises(roles.VerificationError):
            self.execute('provision')
        self.assertEqual(self.writes, [])

    def test_pending_approval_fails_acceptance(self):
        self.docs['groups/demo/pendingMembers/member'] = document({'email': roles.MEMBER_EMAIL})
        with self.assertRaises(roles.VerificationError):
            self.execute()
        self.assertEqual(self.writes, [])

    def test_missing_secret_refuses_before_network(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(roles, 'request') as network:
            with self.assertRaises(roles.VerificationError):
                roles.run('provision')
            network.assert_not_called()


if __name__ == '__main__':
    unittest.main()
