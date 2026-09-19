import unittest
from edith.safety.permissions import PermissionManager
from edith.tools.permissions import PermissionLevel

class PermissionManagerTests(unittest.TestCase):
    def test_sensitive_action_is_blocked_by_default(self):
        allowed, reason = PermissionManager(default_level=PermissionLevel.CONFIRM).decide("send_message")
        self.assertFalse(allowed)
        self.assertIn("sensitive", reason)
    def test_trusted_allowlist_and_emergency_stop(self):
        manager = PermissionManager(default_level=PermissionLevel.TRUSTED_AUTOMATION, trusted_actions={"send_message"})
        self.assertTrue(manager.decide("send_message")[0])
        manager.stop()
        self.assertFalse(manager.decide("send_message")[0])
