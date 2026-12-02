import contextlib
import importlib.util
import io
import os
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("reviewer_audit", Path(__file__).resolve().parents[1] / "scripts/verify_reviewer_access.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class ReviewerAuditTests(unittest.TestCase):
    def test_missing_password_fails_before_network(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(audit, "request") as service:
            with self.assertRaises(audit.VerificationError):
                audit.verify()
            service.assert_not_called()

    def test_success_outputs_only_checks_and_uses_no_write_requests(self):
        responses = [
            {"idToken": "fixture-token", "localId": "fixture-user"},
            {"fields": {"selectedGroup": {"stringValue": "demo"}}},
            {"fields": {
                "name": {"stringValue": "App Review Demo"},
                "managers": {"arrayValue": {"values": [{"stringValue": "reviewer@example.test"}]}},
                "restaurants": {"arrayValue": {"values": [{"mapValue": {"fields": {"name": {"stringValue": "Test Tacos"}}}}]}},
                "settings": {"mapValue": {"fields": {"votingCloseTime": {"stringValue": "23:59"}, "timezone": {"stringValue": "America/Chicago"}}}}
            }},
            {"fields": {"email": {"stringValue": "reviewer@example.test"}}}
        ]
        output = io.StringIO()
        with patch.dict(os.environ, {"ASC_REVIEWER_PASSWORD": "fixture-password", "ASC_REVIEWER_EMAIL": "reviewer@example.test"}), patch.object(audit, "request", side_effect=responses) as service, contextlib.redirect_stdout(output):
            self.assertTrue(all(audit.verify().values()))
        self.assertEqual(service.call_count, 4)
        for call in service.call_args_list[1:]:
            self.assertNotIn("payload", call.kwargs)
        self.assertNotIn("fixture-password", output.getvalue())
        self.assertNotIn("fixture-token", output.getvalue())
        self.assertNotIn("reviewer@example.test", output.getvalue())

    def mismatch_responses(self):
        fields = {
            "name": {"stringValue": "App Review Demo"},
            "managers": {"arrayValue": {"values": [{"stringValue": "reviewer@example.test"}]}},
            "restaurants": {"arrayValue": {"values": [{"stringValue": "test"}]}},
            "settings": {"mapValue": {"fields": {"votingCloseTime": {"stringValue": "23:59"}, "timezone": {"stringValue": "America/Chicago"}}}}
        }
        return [
            {"idToken": "fixture-token", "localId": "fixture-user"},
            {"fields": {"selectedGroup": {"stringValue": "wrong-group"}}},
            {"fields": {}},
            {"fields": {"email": {"stringValue": "reviewer@example.test"}}},
            {"documents": [{"name": "projects/test/databases/(default)/documents/groups/fixture-demo", "fields": fields}]},
            {"fields": {"email": {"stringValue": "reviewer@example.test"}}}
        ]

    def test_wrong_selected_group_discovers_demo_without_identity_or_writes(self):
        responses = self.mismatch_responses()
        output = io.StringIO()
        with patch.dict(os.environ, {"ASC_REVIEWER_PASSWORD": "fixture-password", "ASC_REVIEWER_EMAIL": "reviewer@example.test"}), patch.object(audit, "request", side_effect=responses) as service, contextlib.redirect_stdout(output):
            with self.assertRaises(audit.VerificationError):
                audit.verify()
        self.assertIn('"profile_selects_named_demo": false', output.getvalue())
        self.assertIn('"named_demo_reviewer_manager": true', output.getvalue())
        self.assertNotIn("fixture-demo", output.getvalue())
        self.assertNotIn("fixture-token", output.getvalue())
        for call in service.call_args_list[1:]:
            self.assertNotIn("payload", call.kwargs)

    def test_opt_in_restores_exactly_one_profile_field_and_confirms_readback(self):
        responses = self.mismatch_responses() + [{}, {"fields": {"selectedGroup": {"stringValue": "fixture-demo"}}}]
        with patch.dict(os.environ, {"ASC_REVIEWER_PASSWORD": "fixture-password", "ASC_REVIEWER_EMAIL": "reviewer@example.test"}), patch.object(audit, "request", side_effect=responses) as service, contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(audit.verify(restore_demo_selection=True)["read_back_confirmed"])
        writes = [call for call in service.call_args_list if call.kwargs.get("method") == "PATCH"]
        self.assertEqual(len(writes), 1)
        self.assertIn("users/fixture-user?updateMask.fieldPaths=selectedGroup", writes[0].args[0])
        self.assertEqual(writes[0].kwargs["payload"], {"fields": {"selectedGroup": {"stringValue": "fixture-demo"}}})

    def test_opt_in_refuses_incomplete_demo_without_any_patch(self):
        responses = self.mismatch_responses()
        responses[-2]["documents"][0]["fields"]["managers"] = {"arrayValue": {"values": []}}
        with patch.dict(os.environ, {"ASC_REVIEWER_PASSWORD": "fixture-password", "ASC_REVIEWER_EMAIL": "reviewer@example.test"}), patch.object(audit, "request", side_effect=responses) as service, contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(audit.VerificationError, "Refusing repair"):
                audit.verify(restore_demo_selection=True)
        self.assertFalse(any(call.kwargs.get("method") == "PATCH" for call in service.call_args_list))


if __name__ == "__main__":
    unittest.main()
