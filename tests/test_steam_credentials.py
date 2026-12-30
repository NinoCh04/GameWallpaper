import os
import unittest
from unittest.mock import Mock, patch

from steam_credentials import ACCOUNT, SERVICE, CredentialError, SteamCredentialStore


class CredentialTests(unittest.TestCase):
    def setUp(self):
        self.backend = Mock()
        self.backend.get_password.return_value = None
        self.store = SteamCredentialStore(lambda: self.backend)
        env = patch.dict(os.environ, {"STEAM_WEB_API_KEY": ""})
        env.start()
        self.addCleanup(env.stop)

    def test_remember_across_dialogs(self):
        self.store.remember("key")
        self.assertEqual(self.store.load(), "key")
        self.assertTrue(self.store.persistent)
        self.backend.set_password.assert_called_once_with(SERVICE, ACCOUNT, "key")
        self.store.remember("key")
        self.backend.set_password.assert_called_once()

    def test_reopen_after_restart(self):
        self.backend.get_password.return_value = "stored"
        self.assertEqual(self.store.load(), "stored")
        self.assertTrue(self.store.persistent)

    def test_forget(self):
        self.backend.get_password.return_value = "stored"
        self.assertEqual(self.store.load(), "stored")
        self.store.forget()
        self.backend.delete_password.assert_called_once_with(SERVICE, ACCOUNT)
        self.assertEqual(self.store.load(), "")
        self.assertFalse(self.store.persistent)

    def test_session_only_removes_stored_key(self):
        self.backend.get_password.return_value = "old"
        self.store.remember("new", persistent=False)
        self.backend.delete_password.assert_called_once_with(SERVICE, ACCOUNT)
        self.backend.set_password.assert_not_called()
        self.assertEqual(self.store.load(), "new")
        self.assertFalse(self.store.persistent)

    def test_failure_retains_session_without_leaking_secret(self):
        self.backend.set_password.side_effect = RuntimeError("secret")
        with self.assertRaises(CredentialError) as error:
            self.store.remember("secret")
        self.assertNotIn("secret", str(error.exception))
        self.assertEqual(self.store.load(), "secret")
        self.assertFalse(self.store.persistent)

    def test_missing_backend_allows_manual_use(self):
        store = SteamCredentialStore(Mock(side_effect=ImportError))
        self.assertEqual(store.load(), "")
        with self.assertRaises(CredentialError):
            store.remember("session-key")
        self.assertEqual(store.load(), "session-key")

    def test_empty_key_never_written(self):
        with self.assertRaises(CredentialError):
            self.store.remember(" ")
        self.backend.set_password.assert_not_called()


if __name__ == "__main__":
    unittest.main()
