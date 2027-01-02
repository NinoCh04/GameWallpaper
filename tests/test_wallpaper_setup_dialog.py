"""Regression tests for the first-run UI; no actual wallpaper changes."""
import importlib.util
import os
import unittest
from unittest.mock import Mock

QT_AVAILABLE = importlib.util.find_spec("PySide6") is not None


@unittest.skipUnless(QT_AVAILABLE, "PySide6 non disponibile")
class WallpaperSetupDialogTests(unittest.TestCase):
    def test_cancel_refresh_and_explicit_confirmation(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication, QDialog
        from wallpaper_setup_dialog import WallpaperSetupDialog
        app = QApplication.instance() or QApplication([])
        backend = Mock()
        backend.setup_monitors.return_value = [0, 1]
        def factory(kind):
            if kind == "wallpaper_engine":
                return backend
            raise OSError("unavailable")
        config = {"wallpaper_backend": "native", "native_monitor": None, "monitor": 1}
        commit = Mock(return_value=True)
        dialog = WallpaperSetupDialog(factory, config, commit)
        try:
            self.assertEqual(dialog.backend_choice.currentData(), "wallpaper_engine")
            self.assertIsNone(dialog.monitor_choice.currentData())
            self.assertFalse(dialog.confirm_button.isEnabled())
            dialog.monitor_choice.setCurrentIndex(dialog.monitor_choice.findData(1))
            self.assertTrue(dialog.confirm_button.isEnabled())
            commit.assert_not_called()
            backend.setup_monitors.return_value = [0]
            dialog.refresh_button.click()
            self.assertIsNone(dialog.monitor_choice.currentData())
            self.assertFalse(dialog.confirm_button.isEnabled())
            commit.assert_not_called()
            dialog.monitor_choice.setCurrentIndex(dialog.monitor_choice.findData(0))
            dialog.later_button.click()
            self.assertEqual(dialog.result(), QDialog.DialogCode.Rejected)
            commit.assert_not_called()
            dialog.deleteLater()
            dialog = WallpaperSetupDialog(factory, config, commit)
            self.assertEqual(dialog.monitor_choice.currentData(), 0)
            dialog.confirm_button.click()
            self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
            commit.assert_called_once_with("wallpaper_engine", 0)
            self.assertEqual(config, {"wallpaper_backend": "native", "native_monitor": None, "monitor": 1})
        finally:
            dialog.deleteLater()
            app.processEvents()

    def test_no_ready_backend_disables_apply_and_can_retry(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from wallpaper_setup_dialog import WallpaperSetupDialog
        app = QApplication.instance() or QApplication([])
        backend = Mock()
        backend.setup_monitors.return_value = []
        commit = Mock(return_value=False)
        def factory(kind):
            if kind == "wallpaper_engine":
                return backend
            raise OSError("unavailable")
        dialog = WallpaperSetupDialog(factory,
                                      {"wallpaper_backend": "native", "native_monitor": None}, commit)
        try:
            self.assertFalse(dialog.backend_choice.isEnabled())
            self.assertFalse(dialog.confirm_button.isEnabled())
            backend.setup_monitors.return_value = [0]
            dialog.refresh_button.click()
            self.assertTrue(dialog.backend_choice.isEnabled())
            self.assertTrue(dialog.confirm_button.isEnabled())
            commit.assert_not_called()
            dialog.show()
            app.processEvents()
            dialog.confirm_button.click()
            commit.assert_called_once()
            self.assertTrue(dialog.isVisible())  # Failed recheck stays unconfirmed.
        finally:
            dialog.deleteLater()
            app.processEvents()
