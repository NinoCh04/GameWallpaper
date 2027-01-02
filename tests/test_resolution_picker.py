"""Visual format chooser behavior (offscreen on CI)."""
import importlib.util
import os
import unittest
from unittest.mock import patch

QT_AVAILABLE = importlib.util.find_spec("PySide6") is not None


@unittest.skipUnless(QT_AVAILABLE, "PySide6 not available")
class ResolutionPickerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def make_picker(self):
        from resolution_picker import ResolutionPicker
        picker = ResolutionPicker()
        picker.automatic_size = (1080, 1920)
        picker.addItem("Automatic (1080 × 1920)", None)
        picker.addItem("1920 × 1080", [1920, 1080])
        picker.addItem("3440 × 1440", [3440, 1440])
        picker.refresh_icons()
        self.addCleanup(picker.deleteLater)
        return picker

    def test_silhouette_proportions_and_labels(self):
        from resolution_picker import aspect_label, screen_geometry
        for size in ((1080, 1920), (1920, 1080), (3440, 1440), (1080, 1080)):
            w, h = screen_geometry(size)
            self.assertAlmostEqual(w / h, size[0] / size[1])
            self.assertLessEqual(w, 128.00001)
            self.assertLessEqual(h, 78.00001)
        self.assertEqual(aspect_label((1080, 1920)), "9:16")
        self.assertEqual(aspect_label((3440, 1440)), "≈21:9")

    def test_dialog_selection_and_custom_validation(self):
        from resolution_picker import ResolutionDialog
        from PySide6.QtWidgets import QDialogButtonBox
        picker = self.make_picker()
        dialog = ResolutionDialog(picker)
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.group.checkedId(), 0)
        dialog.group.button(2).click()
        self.assertEqual(dialog.choice, 2)
        dialog.group.button(-2).click()
        dialog.width_input.setValue(8192)
        dialog.height_input.setValue(8192)
        ok = dialog.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.assertFalse(ok.isEnabled())
        dialog.width_input.setValue(1600)
        dialog.height_input.setValue(900)
        self.assertTrue(ok.isEnabled())
        self.assertEqual(dialog.custom_size, (1600, 900))
        self.assertEqual(picker.currentIndex(), 0)

    def test_card_labels_are_not_clipped_at_larger_font_size(self):
        from resolution_picker import ResolutionDialog
        picker = self.make_picker()
        dialog = ResolutionDialog(picker)
        self.addCleanup(dialog.deleteLater)
        dialog.setStyleSheet(dialog.styleSheet() + """
            QLabel#resolutionValue, QLabel#resolutionAspect { font-size: 19px; }
        """)
        dialog.resize(640, 480)
        dialog.show()
        self.addCleanup(dialog.close)
        self.app.processEvents()
        for index in range(3):
            card = dialog.group.button(index)
            for label in (card.resolution_label, card.aspect_ratio_label):
                with self.subTest(index=index, text=label.text()):
                    self.assertTrue(card.rect().contains(label.geometry()))
                    self.assertGreaterEqual(label.contentsRect().height(), label.fontMetrics().height())
                    height = label.heightForWidth(label.contentsRect().width())
                    if height >= 0:
                        self.assertGreaterEqual(label.contentsRect().height(), height)
            self.assertLess(card.preview_label.geometry().bottom(), card.resolution_label.geometry().top())
            self.assertLess(card.resolution_label.geometry().bottom(), card.aspect_ratio_label.geometry().top())
        self.assertEqual(dialog.group.button(1).resolution_label.text(), "1920 × 1080")
        self.assertEqual(dialog.group.button(1).aspect_ratio_label.text(), "16:9")

    def test_keyboard_card_selection_does_not_commit_before_accept(self):
        from resolution_picker import ResolutionDialog
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        picker = self.make_picker()
        dialog = ResolutionDialog(picker)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.addCleanup(dialog.close)
        card = dialog.group.button(2)
        card.setFocus()
        self.app.processEvents()
        self.assertIs(dialog.focusWidget(), card)
        QTest.keyClick(card, Qt.Key.Key_Space)
        self.assertEqual(dialog.choice, 2)
        self.assertEqual(picker.currentIndex(), 0)
        QTest.keyClick(card, Qt.Key.Key_Escape)
        self.assertFalse(dialog.isVisible())
        self.assertEqual(picker.currentIndex(), 0)

    def test_cancel_does_not_change_selection_and_custom_is_committed(self):
        from PySide6.QtWidgets import QDialog
        picker = self.make_picker()
        with patch("resolution_picker.ResolutionDialog.exec", return_value=QDialog.DialogCode.Rejected):
            picker.showPopup()
        self.assertEqual(picker.currentIndex(), 0)
        def accept_custom(dialog):
            dialog.group.button(-2).click()
            dialog.width_input.setValue(1600)
            dialog.height_input.setValue(900)
            return QDialog.DialogCode.Accepted
        with patch("resolution_picker.ResolutionDialog.exec", accept_custom):
            picker.showPopup()
        self.assertEqual(picker.currentData(), [1600, 900])
        self.assertFalse(picker.itemIcon(picker.currentIndex()).isNull())
