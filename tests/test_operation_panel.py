"""Qt smoke tests: run on Windows builds; skipped when Qt is unavailable."""
import importlib.util
import os
import unittest

QT_AVAILABLE = importlib.util.find_spec("PySide6") is not None


@unittest.skipUnless(QT_AVAILABLE, "PySide6 non disponibile")
class OperationPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from operation_panel import OperationPanel
        from ui_theme import THEME
        self.panel = OperationPanel()
        self.panel.setStyleSheet(THEME)
        self.panel.resize(300, 240)
        self.panel.show()
        self.app.processEvents()
        self.addCleanup(self.panel.close)
        self.addCleanup(self.panel.finish)

    def test_preparation_cancel_and_finish(self):
        self.panel.begin("Demo")
        self.app.processEvents()
        self.assertTrue(self.panel.phase.isVisible())
        self.assertIn("Demo", self.panel.phase.text())
        self.assertTrue(self.panel.cancel.isEnabled())
        self.panel.request_cancel()
        self.assertFalse(self.panel.cancel.isEnabled())
        self.panel.finish()
        self.assertTrue(self.panel.phase.isHidden())
        self.assertTrue(self.panel.cancel.isHidden())
        self.panel.begin("Altro")
        self.assertTrue(self.panel.cancel.isEnabled())

    def test_widget_fade_teardown_with_live_animation(self):
        import contextlib
        import io
        from PySide6.QtWidgets import QWidget
        from shiboken6 import delete, isValid
        from ui_motion import WidgetFade

        # The Windows traceback arose while Qt was tearing down a Python filter.
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            widget = QWidget()
            widget.show()
            self.app.processEvents()
            fade = WidgetFade(widget)
            fade.play()
            self.assertTrue(fade.effect.isEnabled())
            delete(widget)
            self.app.processEvents()
            self.assertFalse(isValid(widget))
            self.assertFalse(isValid(fade))
            # Late cleanup must be harmless even if the C++ children are gone.
            fade.stop()
        self.assertNotIn("Error calling Python override", errors.getvalue())
        self.assertNotIn("Traceback", errors.getvalue())
