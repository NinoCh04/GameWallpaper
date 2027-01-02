"""Qt preview, explicit copy, export and failure handling."""
import importlib.util
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

QT_AVAILABLE = importlib.util.find_spec("PySide6") is not None


@unittest.skipUnless(QT_AVAILABLE, "PySide6 non disponibile")
class DiagnosticsDialogTests(unittest.TestCase):
    def test_preview_copy_save_and_failed_refresh(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from diagnostics_dialog import DiagnosticsDialog
        from i18n import get_language, set_language
        from support_diagnostics import snapshot, report_text

        self.addCleanup(set_language, get_language())
        set_language("en")
        app = QApplication.instance() or QApplication([])
        backend = Mock()
        backend.available_monitors.return_value = [0]
        report = snapshot({"wallpaper_backend": "wallpaper_engine", "monitor": 0, "games": {}},
                          Mock(games=[], discovery_reports=[]), Mock(return_value=backend),
                          version="1.0.0", system="win32", session_active=False,
                          wallpaper_engine_running=lambda: True, lively_running=lambda: False,
                          picture_mode=lambda: True, recovery_pending=lambda: False)
        collect = Mock(return_value=report)
        dialog = DiagnosticsDialog(collect)
        try:
            self.assertTrue(dialog.preview.isReadOnly())
            self.assertEqual(dialog.preview.accessibleName(), "Diagnostic report preview")
            self.assertEqual(json.loads(dialog.preview.toPlainText()), report)
            self.assertEqual(dialog.text, report_text(report))
            dialog.copy_button.click()
            self.assertEqual(app.clipboard().text(), dialog.text)
            with TemporaryDirectory() as folder:
                filename = Path(folder) / "report.json"
                with patch("diagnostics_dialog.QFileDialog.getSaveFileName", return_value=("", "")):
                    dialog.save_button.click()
                self.assertFalse(filename.exists())
                with patch("diagnostics_dialog.QFileDialog.getSaveFileName",
                           return_value=(str(filename), "JSON (*.json)")):
                    dialog.save_button.click()
                    self.assertEqual(filename.read_text(), dialog.text)
                    dialog.save_button.click()
                    self.assertEqual(dialog.status.text(), "The file already exists. Choose a new name.")
                    self.assertEqual(filename.read_text(), dialog.text)
            collect.side_effect = OSError("PRIVATE_PATH")
            dialog.refresh_button.click()
            self.assertFalse(dialog.copy_button.isEnabled())
            self.assertFalse(dialog.save_button.isEnabled())
            self.assertEqual(dialog.preview.toPlainText(), "")
            self.assertNotIn("PRIVATE_PATH", dialog.summary.text())
        finally:
            dialog.deleteLater()
            app.processEvents()
