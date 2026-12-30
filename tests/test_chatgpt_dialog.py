import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

QT_AVAILABLE = importlib.util.find_spec("PySide6") is not None


@unittest.skipUnless(QT_AVAILABLE, "PySide6 non disponibile")
class ChatGPTDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from i18n import set_language, get_language
        self.addCleanup(set_language, get_language())
        set_language("it")
        from chatgpt_dialog import WebWallpaperDialog
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.cover = self.folder / "cover.png"
        Image.new("RGB", (90, 160), "orange").save(self.cover)
        self.dialog = WebWallpaperDialog("Demo", (360, 640), self.cover, downloads=self.folder)
        self.dialog.show()
        self.app.processEvents()
        self.addCleanup(self.dialog.close)

    def test_open_browser_and_clipboard(self):
        with patch("chatgpt_dialog.QDesktopServices.openUrl", return_value=True) as open_url:
            self.dialog.open_chat()
            self.assertEqual(open_url.call_args.args[0].toString(), "https://chatgpt.com/")
        self.assertIn("Demo", self.app.clipboard().text())
        self.dialog.copy_cover_path()
        self.assertTrue(Path(self.app.clipboard().text()).samefile(self.cover))
        self.dialog.copy_prompt()
        self.assertIn("Demo", self.app.clipboard().text())

    def test_copy_cover_image_preserves_dimensions_and_pixels(self):
        self.dialog.copy_cover_image_button.click()
        image = self.app.clipboard().image()
        self.assertFalse(image.isNull())
        self.assertEqual((image.width(), image.height()), (90, 160))
        self.assertEqual(image.pixelColor(10, 10).getRgb()[:3], (255, 165, 0))
        self.assertIn("Ctrl+V", self.dialog.cover_label.text())
        self.assertIsNone(self.dialog.image)
        self.assertFalse(self.dialog.save.isEnabled())
        self.dialog.copy_prompt()
        self.assertIn("Demo", self.app.clipboard().text())

    def test_copy_cover_image_handles_missing_and_corrupt_file(self):
        self.app.clipboard().setText("keep")
        self.cover.write_bytes(b"not an image")
        self.dialog.copy_cover_image()
        self.assertEqual(self.app.clipboard().text(), "keep")
        self.assertIn("non leggibile", self.dialog.cover_label.text())
        self.cover.unlink()
        self.dialog.copy_cover_image()
        self.assertFalse(self.dialog.copy_cover_image_button.isEnabled())
        self.assertFalse(self.dialog.copy_cover.isEnabled())
        self.assertEqual(self.app.clipboard().text(), "keep")

    def test_copy_cover_image_supports_landscape_reference(self):
        Image.new("RGB", (160, 90), "blue").save(self.cover)
        self.dialog.copy_cover_image()
        image = self.app.clipboard().image()
        self.assertEqual((image.width(), image.height()), (160, 90))

    def test_gemini_uses_own_browser_url_and_feedback(self):
        from chatgpt_dialog import WebWallpaperDialog
        dialog = WebWallpaperDialog("Demo", (360, 640), self.cover,
                                    downloads=self.folder, provider="gemini")
        self.addCleanup(dialog.close)
        with patch("chatgpt_dialog.QDesktopServices.openUrl", return_value=True) as open_url:
            dialog.open_chat()
            self.assertEqual(open_url.call_args.args[0].toString(), "https://gemini.google.com/app")
        self.assertIn("Demo", self.app.clipboard().text())
        self.assertIn("Gemini", dialog.windowTitle())
        dialog.copy_cover_image()
        self.assertIn("Gemini", dialog.cover_label.text())

    def test_cover_drag_uses_original_local_file(self):
        mime = self.dialog.cover_thumbnail.drag_mime()
        self.assertEqual(len(mime.urls()), 1)
        self.assertTrue(mime.urls()[0].isLocalFile())
        # Qt returns a slash-separated local path, including on Windows.
        # Compare filesystem paths rather than their platform-specific spelling.
        self.assertEqual(Path(mime.urls()[0].toLocalFile()).resolve(), self.cover.resolve())
        self.assertFalse(self.dialog.cover_thumbnail.pixmap().isNull())

    def test_drop_import_uses_local_file_and_never_fetches_remote_url(self):
        from PySide6.QtCore import QMimeData, Qt, QUrl
        from unittest.mock import Mock
        path = self.folder / "result.png"
        Image.new("RGB", (90, 160), "blue").save(path)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(path))])
        event = Mock()
        event.source.return_value = None
        event.mimeData.return_value = mime
        self.dialog.dragEnterEvent(event)
        event.accept.assert_called_once()
        event.setDropAction.assert_called_with(Qt.DropAction.CopyAction)
        self.dialog.dropEvent(event)
        event.setDropAction.assert_called_with(Qt.DropAction.CopyAction)
        self.assertTrue(path.is_file())
        self.assertTrue(self.dialog.save.isEnabled())
        self.assertEqual(self.dialog.image.getpixel((0, 0)), (0, 0, 255))
        mime.setUrls([QUrl("https://example.com/image.png")])
        self.dialog.dropEvent(event)
        event.ignore.assert_called_once()
        self.assertEqual(self.dialog.image.getpixel((0, 0)), (0, 0, 255))

    def test_new_download_preview_requires_approval(self):
        from PySide6.QtWidgets import QDialog
        self.dialog.accept()
        self.assertEqual(self.dialog.result(), QDialog.DialogCode.Rejected)
        path = self.folder / "new.png"
        Image.new("RGB", (90, 160), "blue").save(path)
        self.dialog.scan_downloads()
        self.assertFalse(self.dialog.save.isEnabled())
        self.dialog.scan_downloads()
        self.assertTrue(self.dialog.save.isEnabled())
        self.assertEqual(self.dialog.image.size, (360, 640))
        self.assertEqual(self.dialog.result(), QDialog.DialogCode.Rejected)
        self.dialog.save.click()
        self.assertEqual(self.dialog.result(), QDialog.DialogCode.Accepted)
        self.assertFalse(self.dialog.timer.isActive())

    def test_clipboard_import_and_rejected_landscape(self):
        from PySide6.QtGui import QImage
        image = QImage(90, 160, QImage.Format.Format_RGB32)
        image.fill(0xff336699)
        self.app.clipboard().setImage(image)
        self.dialog.paste_image()
        self.assertTrue(self.dialog.save.isEnabled())
        path = self.folder / "bad.png"
        Image.new("RGB", (160, 90)).save(path)
        self.dialog.show_file(path)
        self.assertFalse(self.dialog.save.isEnabled())
        self.assertIsNone(self.dialog.image)

    def test_second_download_does_not_replace_reviewed_preview(self):
        first = self.folder / "first.png"
        Image.new("RGB", (90, 160), "blue").save(first)
        self.dialog.scan_downloads()
        self.dialog.scan_downloads()
        second = self.folder / "second.png"
        Image.new("RGB", (90, 160), "red").save(second)
        self.dialog.scan_downloads()
        self.dialog.scan_downloads()
        self.assertEqual(self.dialog.image.getpixel((0, 0)), (0, 0, 255))
        self.assertEqual(self.dialog.download_list.count(), 2)

    def test_launcher_associates_only_approved_image_and_preserves_previous(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from PySide6.QtWidgets import QDialog
        from app_config import default_config, set_association, restore_previous_artwork
        from launcher import Launcher

        previous = self.folder / "previous.png"
        Image.new("RGB", (90, 160), "orange").save(previous)
        owner = SimpleNamespace(
            selected_game={"appid": "123", "name": "Demo"},
            artwork_worker=None, repair_dialog_active=False,
            web_dialog_active=False, exit_requested=False, cover_cache=self.folder,
            legacy_roots=(), detector=SimpleNamespace(steam_path=self.folder),
            output_size=(360, 640), state_dir=self.folder,
            config=set_association(default_config(), "123", previous),
            update_artwork_buttons=Mock(), artwork_status=Mock(),
        )

        def save(path, appid):
            owner.config = set_association(owner.config, appid, path)
            return True

        owner.save_wallpaper = Mock(side_effect=save)
        dialog = Mock()
        dialog.image = Image.new("RGB", (360, 640), "blue")
        with patch("launcher.WebWallpaperDialog", return_value=dialog) as created, patch("launcher.QTimer.singleShot"):
            dialog.exec.return_value = QDialog.DialogCode.Rejected
            Launcher.generate_with_web(owner)
            owner.save_wallpaper.assert_not_called()
            self.assertFalse(owner.web_dialog_active)
            dialog.exec.return_value = QDialog.DialogCode.Accepted
            Launcher.generate_with_web(owner, "gemini")
            self.assertEqual(created.call_args.kwargs["provider"], "gemini")
        target = Path(owner.config["games"]["123"])
        self.assertTrue(target.parent.samefile(self.folder / "wallpapers"))
        self.assertIn("-gemini-", target.name)
        self.assertTrue(target.is_file())
        self.assertTrue(Path(owner.config["previous_artwork"]["123"]).samefile(previous))
        self.assertTrue(Path(restore_previous_artwork(owner.config, "123")["games"]["123"]).samefile(previous))
        self.assertFalse(owner.web_dialog_active)
