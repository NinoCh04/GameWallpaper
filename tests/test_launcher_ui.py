"""Exercise the simplified launcher with no Steam/Wallpaper Engine side effects."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

QT_AVAILABLE = importlib.util.find_spec("PySide6") is not None


@unittest.skipUnless(QT_AVAILABLE, "PySide6 non disponibile")
class LauncherUITests(unittest.TestCase):
    def setUp(self):
        for target in ("launcher.is_linux", "app_config.is_linux"):
            patcher = patch(target, return_value=False)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_only_web_generation_and_standard_artwork_controls(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication, QPushButton
        from launcher import Launcher
        from app_config import default_config, write_config, load_config
        from i18n import set_language, get_language

        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write_config(root / "config.json", {**default_config(), "language": "it", "wallpaper_backend": "wallpaper_engine"})
            detector = Mock(games=[{"appid": "123", "name": "Demo"}], steam_path=root)
            engine = Mock()
            engine.available_monitors.return_value = [0, 1]
            with patch("launcher.state_directory", return_value=root), \
                 patch("launcher.default_artwork_dir", return_value=root / "artwork"), \
                 patch("launcher.application_directory", return_value=root), \
                 patch("launcher.GameDetector", return_value=detector), \
                 patch("launcher.WallpaperEngine", return_value=engine), \
                 patch("launcher.WallpaperSession"), patch("launcher.CoverDownloader"), \
                 patch("support_links.SUPPORT_URLS", {}), \
                 patch("launcher.is_startup_enabled", return_value=False), \
                 patch.object(Launcher, "setup_tray"), patch.object(Launcher, "monitor_games"):
                window = Launcher()
                try:
                    self.assertEqual(window.game_list.count(), 1)
                    self.assertTrue(window.chatgpt_button.isEnabled())
                    self.assertTrue(window.gemini_button.isEnabled())
                    self.assertTrue(window.artwork_button.isEnabled())
                    self.assertTrue(window.workshop_button.isEnabled())
                    modes = [window.fit_mode.itemData(i) for i in range(window.fit_mode.count())]
                    self.assertEqual(modes, ["fill", "contain"])
                    buttons = [button.text() for button in window.findChildren(QPushButton)]
                    self.assertFalse(any("FLUX" in text or "Rigenera" in text or "OCR" in text for text in buttons))
                    self.assertEqual(window.settings_button.text(), "Impostazioni")
                    for widget, name in (
                        (window.game_search, "Cerca un gioco"),
                        (window.store_filter, "Filtra per libreria"),
                        (window.game_list, "Libreria giochi"),
                        (window.preview, "Anteprima del monitor"),
                        (window.chatgpt_button, "Genera con ChatGPT"),
                        (window.gemini_button, "Genera con Gemini"),
                        (window.language_choice, "Lingua"),
                        (window.fit_mode, "Adattamento artwork"),
                        (window.resolution_choice, "Risoluzione artwork"),
                        (window.backend_choice, "Motore degli sfondi"),
                        (window.monitor_choice, "Monitor da gestire"),
                        (window.monitor_apply, "Applica motore e monitor"),
                        (window.library_store_choice, "Gestione librerie"),
                        (window.manual_game_list, "Giochi indipendenti"),
                    ):
                        with self.subTest(accessible_name=name):
                            self.assertEqual(widget.accessibleName(), name)
                    self.assertEqual(window.support_panel.title.text(), "Sostieni lo sviluppo")
                    self.assertEqual(window.support_panel.buttons, {})
                    from i18n import tr
                    from PySide6.QtGui import QPixmap
                    selected = window.game_list.currentItem()
                    session = window.session
                    timer = window.monitor_timer
                    downloader = window.cover_downloader
                    window.game_search.setText("Dem")
                    window.operation_panel.begin("Demo")
                    window.last_monitor_status = tr("In esecuzione: {v0}", v0="Demo")
                    pixmap = QPixmap(32, 64)
                    pixmap.fill()
                    window.preview.set_source(pixmap)
                    window.language_choice.setCurrentIndex(window.language_choice.findData("en"))
                    self.assertEqual(load_config(root / "config.json")["language"], "en")
                    self.assertEqual(window.language_status.text(), "")
                    self.assertEqual(get_language(), "en")
                    self.assertEqual(window.settings_button.text(), "Settings")
                    self.assertEqual(window.settings_dialog.windowTitle(), "GameWallpaper settings")
                    self.assertEqual(window.support_panel.title.text(), "Support development")
                    self.assertEqual(window.game_search.placeholderText(), "Search games")
                    for widget, name in (
                        (window.game_search, "Search games"),
                        (window.store_filter, "Filter by library"),
                        (window.game_list, "Game library"),
                        (window.preview, "Monitor preview"),
                        (window.chatgpt_button, "Generate with ChatGPT"),
                        (window.gemini_button, "Generate with Gemini"),
                        (window.language_choice, "Language"),
                        (window.fit_mode, "Artwork fit"),
                        (window.resolution_choice, "Artwork resolution"),
                        (window.backend_choice, "Wallpaper backend"),
                        (window.monitor_choice, "Target monitor"),
                        (window.monitor_apply, "Apply backend and monitor"),
                        (window.library_store_choice, "Manage libraries"),
                        (window.manual_game_list, "Independent games"),
                    ):
                        with self.subTest(accessible_name=name):
                            self.assertEqual(widget.accessibleName(), name)
                    self.assertEqual(window.game_search.text(), "Dem")
                    self.assertIs(window.game_list.currentItem(), selected)
                    self.assertIs(window.session, session)
                    self.assertIs(window.monitor_timer, timer)
                    self.assertTrue(timer.isActive())
                    self.assertIs(window.cover_downloader, downloader)
                    self.assertEqual(window.preview.original.cacheKey(), pixmap.cacheKey())
                    self.assertEqual(window.operation_panel.phase.text(), "Preparing artwork · Demo")
                    self.assertEqual(window.statusBar().currentMessage(), "Running: Demo")
                    window.language_choice.setCurrentIndex(window.language_choice.findData("fr"))
                    self.assertEqual(window.settings_button.text(), "Paramètres")
                    self.assertIn("partielle", window.language_status.text())
                    window.language_choice.setCurrentIndex(window.language_choice.findData("en"))
                    self.assertEqual(window.settings_button.text(), "Settings")
                    with patch.object(window, "write_config", return_value=False):
                        window.language_choice.setCurrentIndex(window.language_choice.findData("it"))
                    self.assertEqual(window.language_choice.currentData(), "en")
                    self.assertEqual(get_language(), "en")
                    self.assertEqual(window.language_status.text(), "Could not save the language.")
                    self.assertEqual(load_config(root / "config.json")["language"], "en")
                finally:
                    window.monitor_timer.stop()
                    window.stop_ui_animations()
                    window.deleteLater()
                    app.processEvents()
                english_window = Launcher()
                try:
                    self.assertEqual(english_window.settings_button.text(), "Settings")
                    self.assertEqual(english_window.artwork_button.text(), "Use cover")
                    self.assertEqual(english_window.language_choice.currentData(), "en")
                    self.assertEqual(english_window.fit_mode.itemText(0), "Fill screen (crop)")
                    self.assertEqual(english_window.chatgpt_button.text(), "ChatGPT")
                    english_window.language_choice.setCurrentIndex(english_window.language_choice.findData("it"))
                    self.assertEqual(load_config(root / "config.json")["language"], "it")
                    self.assertEqual(english_window.settings_button.text(), "Impostazioni")
                    self.assertEqual(english_window.language_status.text(), "")
                finally:
                    english_window.monitor_timer.stop()
                    english_window.stop_ui_animations()
                    english_window.deleteLater()
                    app.processEvents()
                    set_language("it")

    def test_responsive_resize_preserves_game_selection_and_scroll_access(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication, QBoxLayout
        from PySide6.QtGui import QPixmap
        from launcher import Launcher
        from app_config import default_config, write_config

        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write_config(root / "config.json", {**default_config(), "language": "en",
                                                 "wallpaper_backend": "wallpaper_engine"})
            detector = Mock(games=[{"appid": "123", "name": "Demo"}], steam_path=root)
            engine = Mock()
            engine.available_monitors.return_value = [0, 1]
            with patch("launcher.state_directory", return_value=root), \
                 patch("launcher.default_artwork_dir", return_value=root / "artwork"), \
                 patch("launcher.application_directory", return_value=root), \
                 patch("launcher.GameDetector", return_value=detector), \
                 patch("launcher.WallpaperEngine", return_value=engine), \
                 patch("launcher.WallpaperSession"), patch("launcher.CoverDownloader"), \
                 patch("launcher.is_startup_enabled", return_value=False), \
                 patch.object(Launcher, "setup_tray"), patch.object(Launcher, "monitor_games"):
                window = Launcher()
                try:
                    window.show()
                    app.processEvents()
                    selected = window.game_list.currentItem()
                    session = window.session
                    window.game_search.setText("Demo")
                    pixmap = QPixmap(32, 64)
                    pixmap.fill()
                    window.preview.set_source(pixmap)
                    for width, height, body, detail in (
                        (1240, 760, QBoxLayout.Direction.LeftToRight, QBoxLayout.Direction.LeftToRight),
                        (900, 520, QBoxLayout.Direction.LeftToRight, QBoxLayout.Direction.TopToBottom),
                        (450, 380, QBoxLayout.Direction.TopToBottom, QBoxLayout.Direction.TopToBottom),
                        (1240, 760, QBoxLayout.Direction.LeftToRight, QBoxLayout.Direction.LeftToRight),
                    ):
                        window.resize(width, height)
                        app.processEvents()
                        self.assertEqual(window._responsive_body.direction(), body)
                        self.assertEqual(window._responsive_detail.direction(), detail)
                        self.assertIs(window.game_list.currentItem(), selected)
                        self.assertIs(window.session, session)
                        self.assertEqual(window.game_search.text(), "Demo")
                        self.assertEqual(window.preview.original.cacheKey(), pixmap.cacheKey())
                        if width == 450:
                            self.assertLess(window.width(), 760)
                            self.assertGreater(window.main_scroll.verticalScrollBar().maximum(), 0)
                            window.main_scroll.ensureWidgetVisible(window._responsive_controls)
                            app.processEvents()
                            self.assertGreater(window.main_scroll.verticalScrollBar().value(), 0)
                finally:
                    window.monitor_timer.stop()
                    window.stop_ui_animations()
                    window.hide()
                    window.deleteLater()
                    app.processEvents()

    def test_linux_keyboard_navigation_in_visual_order(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication, QPushButton
        from wallpaper_images import Monitor
        from launcher import Launcher
        from app_config import default_config, write_config
        from i18n import get_language, set_language

        self.addCleanup(set_language, get_language())
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            detector = Mock(games=[{"appid": "123", "name": "Demo"}], steam_path=root)
            engine = Mock()
            engine.available_monitors.return_value = [Monitor("vertical", 0, 0, 1080, 1920)]
            with patch("launcher.is_linux", return_value=True), \
                 patch("app_config.is_linux", return_value=True), \
                 patch("launcher.state_directory", return_value=root), \
                 patch("launcher.default_artwork_dir", return_value=root / "artwork"), \
                 patch("launcher.application_directory", return_value=root), \
                 patch("launcher.GameDetector", return_value=detector), \
                 patch.object(Launcher, "create_backend", return_value=engine), \
                 patch("launcher.recover_pending", return_value=()), \
                 patch("launcher.WallpaperSession"), patch("launcher.CoverDownloader"), \
                 patch("launcher.linux_startup.is_startup_enabled", return_value=False), \
                 patch.object(Launcher, "setup_tray"), patch.object(Launcher, "monitor_games"):
                config_path = root / "config.json"
                write_config(config_path, {**default_config(), "language": "en",
                             "wallpaper_backend": "swaybg", "swaybg_monitor": "vertical",
                             "ui_animations": False})
                before = config_path.read_bytes()
                window = Launcher()
                dialog = window.settings_dialog

                def advance(owner, expected, backwards=False):
                    current = owner.focusWidget()
                    QTest.keyClick(current, Qt.Key.Key_Backtab if backwards else Qt.Key.Key_Tab,
                                   Qt.KeyboardModifier.ShiftModifier if backwards else Qt.KeyboardModifier.NoModifier)
                    app.processEvents()
                    self.assertIs(owner.focusWidget(), expected)

                try:
                    window.show()
                    window.activateWindow()
                    app.processEvents()
                    window.resize(440, 380)
                    app.processEvents()
                    window.setup_button.setFocus()
                    advance(window, window.settings_button)
                    advance(window, window.game_search)
                    window.game_search.setText("Dem")
                    app.processEvents()
                    for expected in (window.store_filter, window.refresh_libraries_button,
                                     window.game_list, window.chatgpt_button,
                                     window.gemini_button, window.artwork_button):
                        advance(window, expected)
                    advance(window, window.gemini_button, backwards=True)
                    QTest.keyClick(window.gemini_button, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
                    app.processEvents()
                    self.assertIs(window.focusWidget(), window.game_search)
                    self.assertEqual(window.game_search.selectedText(), "Dem")

                    # A disabled action is not a stop in the Tab sequence.
                    window.gemini_button.setEnabled(False)
                    window.chatgpt_button.setFocus()
                    advance(window, window.artwork_button)

                    dialog.show()
                    dialog.activateWindow()
                    app.processEvents()
                    window.language_choice.setFocus()
                    for expected in (window.auto_artwork, window.fit_mode,
                                     window.resolution_choice, window.backend_choice,
                                     window.monitor_choice):
                        advance(dialog, expected)
                    if window.monitor_apply.isEnabled():
                        advance(dialog, window.monitor_apply)
                    advance(dialog, window.startup_check)
                    dependencies = next(button for button in dialog.findChildren(QPushButton)
                                        if button.text() == "Compatibility and dependencies")
                    advance(dialog, dependencies)
                    advance(dialog, window.animations_check)
                    advance(dialog, window.library_store_choice)
                    # Only the active stacked library page is reachable.
                    window.library_store_choice.setCurrentIndex(window.library_store_choice.findData("manual"))
                    app.processEvents()
                    advance(dialog, window.manual_game_list)
                    advance(dialog, window.library_store_choice, backwards=True)
                    self.assertEqual(config_path.read_bytes(), before)
                    engine.set_wallpaper.assert_not_called()
                finally:
                    dialog.hide()
                    window.monitor_timer.stop()
                    window.stop_ui_animations()
                    window.hide()
                    window.deleteLater()
                    app.processEvents()

    def test_non_steam_library_search_cover_and_no_steam_download(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PIL import Image
        from PySide6.QtWidgets import QApplication
        from launcher import Launcher, CoverDownloader
        from app_config import default_config, write_config
        from i18n import get_language, set_language
        self.addCleanup(set_language, get_language())
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cover = root / "reference.png"
            Image.new("RGB", (300, 450), "blue").save(cover)
            games = [{"appid": "gog-123", "name": "Demo GOG", "store": "gog"},
                     {"appid": "123", "name": "Demo Steam", "store": "steam"}]
            write_config(root / "config.json", {**default_config(), "language": "en"})
            detector = Mock(games=games, steam_path=root / "no-steam")
            with patch("launcher.state_directory", return_value=root), \
                 patch("launcher.default_artwork_dir", return_value=root / "artwork"), \
                 patch("launcher.application_directory", return_value=root), \
                 patch("launcher.GameDetector", return_value=detector), \
                 patch("launcher.WallpaperSession"), patch("launcher.CoverDownloader"), \
                 patch("launcher.is_startup_enabled", return_value=False), \
                 patch.object(Launcher, "setup_tray"), patch.object(Launcher, "monitor_games"):
                window = Launcher()
                try:
                    self.assertEqual(window.game_list.count(), 2)
                    window.game_search.setText("GOG")
                    self.assertTrue(window.game_items["123"].isHidden())
                    self.assertFalse(window.game_items["gog-123"].isHidden())
                    window.game_list.setCurrentItem(window.game_items["gog-123"])
                    self.assertTrue(window.import_cover_button.isEnabled())
                    with patch("launcher.QFileDialog.getOpenFileName", return_value=(str(cover), "")):
                        window.import_game_cover()
                    self.assertTrue((window.cover_cache / "gog-123.jpg").is_file())
                    self.assertFalse(window.game_items["gog-123"].icon().isNull())
                    window.game_search.clear()
                    window.game_list.setCurrentItem(window.game_items["123"])
                    self.assertFalse(window.import_cover_button.isEnabled())
                finally:
                    window.monitor_timer.stop()
                    window.stop_ui_animations()
                    window.deleteLater()
                    app.processEvents()
            downloader = CoverDownloader([games[0]], root, root / "empty-cache")
            with patch("launcher.urlopen") as network:
                downloader.run()
                network.assert_not_called()

    def test_library_refresh_preserves_session_search_associations_and_language(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from launcher import Launcher
        from app_config import load_config, write_config, default_config
        from i18n import get_language, set_language
        self.addCleanup(set_language, get_language())
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cover = root / "wallpaper.jpg"
            cover.touch()
            games = [{"appid": "123", "name": "Demo Steam", "store": "steam"}]
            extra = {"appid": "gog-42", "name": "Demo GOG", "store": "gog"}
            write_config(root / "config.json", {**default_config(), "language": "en",
                         "games": {"123": str(cover)}})
            detector = Mock(games=games, steam_path=root)
            refreshed = Mock(games=games + [extra], steam_path=root)
            with patch("launcher.state_directory", return_value=root), \
                 patch("launcher.default_artwork_dir", return_value=root / "artwork"), \
                 patch("launcher.application_directory", return_value=root), \
                 patch("launcher.GameDetector", side_effect=[detector, refreshed]) as factory, \
                 patch("launcher.WallpaperSession"), patch("launcher.CoverDownloader") as worker, \
                 patch("launcher.is_startup_enabled", return_value=False), \
                 patch.object(Launcher, "setup_tray"), patch.object(Launcher, "monitor_games"):
                worker.return_value.isRunning.return_value = False
                window = Launcher()
                try:
                    session = window.session
                    window.game_search.setText("Steam")
                    window.game_list.setCurrentItem(window.game_items["123"])
                    automatic, folders = window.library_settings["epic"]
                    automatic.setChecked(False)
                    with patch("launcher.QFileDialog.getExistingDirectory", return_value=str(root)):
                        window.add_library_folder("epic")
                        window.add_library_folder("epic")
                    self.assertEqual(folders.count(), 1)
                    window.apply_library_settings()
                    self.assertEqual(window.game_list.count(), 2)
                    self.assertEqual(window.selected_game["appid"], "123")
                    self.assertEqual(window.game_search.text(), "Steam")
                    self.assertTrue(window.game_items["gog-42"].isHidden())
                    self.assertIs(window.session, session)
                    self.assertIs(session.detector, refreshed)
                    self.assertTrue(window.monitor_timer.isActive())
                    saved = load_config(root / "config.json")
                    self.assertEqual(saved["games"], {"123": str(cover)})
                    self.assertFalse(saved["game_libraries"]["epic"]["auto_detect"])
                    self.assertEqual(saved["game_libraries"]["epic"]["additional_paths"], [str(root.resolve())])
                    self.assertEqual(factory.call_args.kwargs["preferences"], saved["game_libraries"])
                    window.language_choice.setCurrentIndex(window.language_choice.findData("it"))
                    self.assertEqual(window.refresh_libraries_button.text(), "Aggiorna librerie")
                    self.assertEqual(window.library_apply.text(), "Salva e aggiorna librerie")
                    self.assertIn("GOG: 1", window.library_status.text())
                finally:
                    window.monitor_timer.stop()
                    window.stop_ui_animations()
                    window.deleteLater()
                    app.processEvents()

    def test_manual_game_and_store_filter_without_restart(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from launcher import Launcher
        from app_config import load_config, write_config, default_config
        from game_libraries import DISCOVERY_STORES
        from i18n import get_language, set_language
        self.addCleanup(set_language, get_language())
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            game_dir = root / "Independent"
            game_dir.mkdir()
            executable = game_dir / "game.exe"
            executable.touch()
            config = default_config()
            config["language"] = "en"
            config["game_libraries"] = {store: {"auto_detect": False, "additional_paths": []}
                                        for store in DISCOVERY_STORES}
            write_config(root / "config.json", config)
            with patch("launcher.state_directory", return_value=root), \
                 patch("launcher.default_artwork_dir", return_value=root / "artwork"), \
                 patch("launcher.application_directory", return_value=root), \
                 patch("launcher.WallpaperSession"), patch("launcher.CoverDownloader") as worker, \
                 patch.object(Launcher, "create_backend", side_effect=OSError()), \
                 patch("launcher.is_startup_enabled", return_value=False), \
                 patch.object(Launcher, "setup_tray"), patch.object(Launcher, "monitor_games"):
                worker.return_value.isRunning.return_value = False
                window = Launcher()
                try:
                    self.assertEqual(window.game_list.count(), 0)
                    self.assertEqual(window.library_store_choice.count(), 8)
                    window.library_store_choice.setCurrentIndex(window.library_store_choice.findData("manual"))
                    with patch("launcher.QFileDialog.getOpenFileName", return_value=(str(executable), "")), \
                         patch("launcher.QInputDialog.getText", return_value=("Indie Test", True)):
                        window.add_manual_game()
                        window.add_manual_game()
                    self.assertEqual(window.manual_game_list.count(), 1)
                    session = window.session
                    window.apply_library_settings()
                    self.assertIs(window.session, session)
                    self.assertEqual(window.game_list.count(), 1)
                    appid = next(iter(window.game_items))
                    window.store_filter.setCurrentIndex(window.store_filter.findData("xbox"))
                    self.assertTrue(window.game_items[appid].isHidden())
                    window.store_filter.setCurrentIndex(window.store_filter.findData("manual"))
                    self.assertFalse(window.game_items[appid].isHidden())
                    self.assertEqual(load_config(root / "config.json")["manual_games"][0]["name"], "Indie Test")
                    window.language_choice.setCurrentIndex(window.language_choice.findData("it"))
                    self.assertEqual(window.store_filter.currentText(), "Giochi indipendenti")
                    self.assertEqual(window.library_store_choice.currentText(), "Giochi indipendenti")
                    updated = {**window.config, "games": {appid: str(root / "wallpaper.jpg")}}
                    self.assertTrue(window.write_config(updated))
                    window.manual_game_list.takeItem(0)
                    window.apply_library_settings()
                    self.assertEqual(window.game_list.count(), 0)
                    self.assertIn(appid, load_config(root / "config.json")["games"])
                finally:
                    window.monitor_timer.stop()
                    window.stop_ui_animations()
                    window.deleteLater()
                    app.processEvents()

    def test_native_start_without_steam_or_wallpaper_engine_and_select_monitor(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication, QMessageBox
        from launcher import Launcher
        from app_config import load_config
        from windows_wallpaper import Monitor
        from i18n import get_language, set_language
        self.addCleanup(set_language, get_language())
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            detector = Mock(games=[], steam_path=root / "steam-not-installed")
            native = Mock()
            native.available_monitors.return_value = [
                Monitor("main", 0, 0, 3440, 1440),
                Monitor("vertical", 3440, 0, 1080, 1920),
            ]
            with patch("launcher.state_directory", return_value=root), \
                 patch("launcher.default_artwork_dir", return_value=root / "artwork"), \
                 patch("launcher.application_directory", return_value=root), \
                 patch("launcher.Path.home", return_value=root / "isolated-home"), \
                 patch("launcher.GameDetector", return_value=detector), \
                 patch("launcher.WallpaperEngine", side_effect=FileNotFoundError), \
                 patch("launcher.WindowsWallpaper", return_value=native) as factory, \
                 patch("launcher.CoverDownloader"), \
                 patch("launcher.is_startup_enabled", return_value=False), \
                 patch.object(Launcher, "setup_tray"), patch.object(Launcher, "monitor_games"), \
                 patch("launcher.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
                window = Launcher()
                try:
                    self.assertEqual(window.game_list.count(), 0)
                    self.assertEqual(window.backend_choice.currentData(), "native")
                    self.assertIsNone(window.monitor_choice.currentData())
                    self.assertFalse(window.monitor_apply.isEnabled())
                    self.assertFalse(window.workshop_button.isEnabled())
                    native.set_wallpaper.assert_not_called()
                    window.monitor_choice.setCurrentIndex(window.monitor_choice.findData("vertical"))
                    self.assertTrue(window.monitor_apply.isEnabled())
                    window.apply_monitor()
                    factory.assert_called_with("vertical", root)
                    config = load_config(root / "config.json")
                    self.assertEqual(config["native_monitor"], "vertical")
                    self.assertEqual(config["monitor"], 1)  # legacy index unaffected
                    self.assertIs(window.session.engine, native)
                    window.backend_choice.setCurrentIndex(window.backend_choice.findData("wallpaper_engine"))
                    self.assertFalse(window.monitor_apply.isEnabled())
                    self.assertEqual(load_config(root / "config.json")["wallpaper_backend"], "native")
                    window.backend_choice.setCurrentIndex(window.backend_choice.findData("native"))
                    self.assertEqual(window.monitor_choice.currentData(), "vertical")
                    window.language_choice.setCurrentIndex(window.language_choice.findData("en"))
                    self.assertIn("Display 1080 × 1920", window.monitor_choice.currentText())
                    self.assertEqual(window.output_size, (1080, 1920))
                    window.monitor_choice.setCurrentIndex(window.monitor_choice.findData("main"))
                    window.apply_monitor()
                    self.assertEqual(window.output_size, (3440, 1440))
                    self.assertIn("3440 × 1440", window.resolution_choice.itemText(0))
                    self.assertEqual(load_config(root / "config.json")["native_monitor"], "main")
                finally:
                    window.monitor_timer.stop()
                    window.stop_ui_animations()
                    window.deleteLater()
                    app.processEvents()

    def test_guided_setup_saves_detected_backend_and_monitor_in_one_action(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication, QComboBox, QPushButton
        from launcher import Launcher
        from qt_i18n import QDialog
        from app_config import load_config
        from windows_wallpaper import Monitor
        from i18n import get_language, set_language
        self.addCleanup(set_language, get_language())
        app = QApplication.instance() or QApplication([])
        for linux, kind, key in ((False, "native", "native_monitor"), (True, "swaybg", "swaybg_monitor")):
            with self.subTest(linux=linux), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                backend = Mock()
                backend.available_monitors.return_value = backend.setup_monitors.return_value = [
                    Monitor("main", 0, 0, 3440, 1440),
                    Monitor("vertical", 3440, 0, 1080, 1920)]
                def factory(self, requested, monitor=None):
                    if requested != kind:
                        raise OSError("Unavailable")
                    return backend
                def use_wizard(dialog):
                    combos = dialog.findChildren(QComboBox)
                    buttons = dialog.findChildren(QPushButton)
                    self.assertEqual(len(combos), 2)
                    self.assertEqual(combos[0].accessibleName(), "Wallpaper backend")
                    self.assertEqual(combos[1].accessibleName(), "Target monitor")
                    self.assertEqual(combos[0].currentData(), kind)
                    self.assertIsNone(combos[1].currentData())
                    confirm = next(button for button in buttons if button.text() == "Get started")
                    self.assertFalse(confirm.isEnabled())
                    combos[1].setCurrentIndex(combos[1].findData("vertical"))
                    confirm.click()
                    return dialog.result()
                with patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": ""}), \
                     patch("launcher.is_linux", return_value=linux), \
                     patch("app_config.is_linux", return_value=linux), \
                     patch("launcher.state_directory", return_value=root), \
                     patch("launcher.application_directory", return_value=root), \
                     patch("launcher.default_artwork_dir", return_value=root / "artwork"), \
                     patch("launcher.Path.home", return_value=root / "isolated-home"), \
                     patch("launcher.GameDetector", return_value=Mock(games=[], steam_path=None)), \
                     patch("launcher.CoverDownloader"), patch("launcher.is_startup_enabled", return_value=False), \
                     patch.object(Launcher, "setup_tray"), patch.object(Launcher, "monitor_games"), \
                     patch.object(Launcher, "create_backend", new=factory):
                    window = Launcher()
                    try:
                        self.assertTrue(window.setup_needed())
                        with patch.object(QDialog, "exec", new=use_wizard):
                            window.show_setup_if_needed()
                        config = load_config(root / "config.json")
                        self.assertEqual(config["wallpaper_backend"], kind)
                        self.assertEqual(config[key], "vertical")
                        self.assertFalse(window.setup_needed())
                        backend.set_wallpaper.assert_not_called()
                    finally:
                        window.monitor_timer.stop()
                        window.deleteLater()
                        app.processEvents()

    def test_missing_legacy_wallpaper_engine_does_not_prevent_startup(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication, QMessageBox
        from launcher import Launcher
        from app_config import load_config
        from windows_wallpaper import Monitor
        from i18n import get_language, set_language
        self.addCleanup(set_language, get_language())
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "config.json").write_text('{"monitor":2,"games":{"123":"scene.pkg"}}')
            detector = Mock(games=[{"appid": "123", "name": "Demo"}], steam_path=root)
            native = Mock()
            native.available_monitors.return_value = [Monitor("vertical", 0, 0, 1080, 1920)]
            with patch("launcher.state_directory", return_value=root), \
                 patch("launcher.default_artwork_dir", return_value=root / "artwork"), \
                 patch("launcher.application_directory", return_value=root), \
                 patch("launcher.GameDetector", return_value=detector), \
                 patch("launcher.WallpaperEngine", side_effect=FileNotFoundError), \
                 patch("launcher.WindowsWallpaper", return_value=native), \
                 patch("launcher.CoverDownloader"), \
                 patch("launcher.is_startup_enabled", return_value=False), \
                 patch.object(Launcher, "setup_tray"), patch.object(Launcher, "monitor_games"), \
                 patch("launcher.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
                window = Launcher()
                try:
                    self.assertIsNone(window.engine)
                    self.assertEqual(window.config["wallpaper_backend"], "wallpaper_engine")
                    self.assertEqual(window.game_list.count(), 1)
                    self.assertFalse(window.monitor_apply.isEnabled())
                    window.backend_choice.setCurrentIndex(window.backend_choice.findData("native"))
                    window.monitor_choice.setCurrentIndex(window.monitor_choice.findData("vertical"))
                    window.apply_monitor()
                    saved = load_config(root / "config.json")
                    self.assertEqual(saved["games"], {"123":"scene.pkg"})
                    self.assertEqual(saved["monitor"], 2)
                    self.assertEqual(saved["wallpaper_backend"], "native")
                    self.assertEqual(saved["native_monitor"], "vertical")
                    self.assertFalse(window.workshop_button.isEnabled())
                    native.set_wallpaper.assert_not_called()
                finally:
                    window.monitor_timer.stop()
                    window.stop_ui_animations()
                    window.deleteLater()
                    app.processEvents()

    def test_open_secondary_dialogs_retranslate_without_losing_state(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from PIL import Image
        from qt_i18n import apply_language, retranslate_widgets
        from chatgpt_dialog import WebWallpaperDialog
        from repair_dialog import RepairDialog
        from workshop_dialog import WorkshopDialog
        from workshop import WorkshopItem
        from i18n import get_language, render
        app = QApplication.instance() or QApplication([])
        self.addCleanup(apply_language, get_language())
        apply_language("it")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cover = root / "cover.png"
            image = Image.new("RGB", (360, 640), "orange")
            image.save(cover)
            web = WebWallpaperDialog("Demo", (360, 640), cover, downloads=root)
            repair = RepairDialog(image, "Demo")
            with patch("workshop_dialog.steam_credentials.load", return_value=""):
                workshop = WorkshopDialog("Demo", root)
            for dialog in (web, repair, workshop):
                self.addCleanup(dialog.deleteLater)
                self.addCleanup(dialog.close)
            web.show_image(image)
            before_pixmap = web.preview.pixmap().cacheKey()
            before_image = web.image
            repair.method_choice.setCurrentIndex(1)
            repair.selection = (10, 20, 40, 50)
            repair_image = repair.image
            workshop.query.setText("custom search")
            workshop.show_results([
                WorkshopItem("1", "First", "desc", "", ("Portrait 1080 x 1920",), 1),
                WorkshopItem("2", "Second", "desc", "", ("Portrait 1080 x 1920",), 2),
            ])
            workshop.results.setCurrentRow(1)
            selected = workshop.current_item()
            apply_language("en")
            retranslate_widgets()
            self.assertIn("Generate with ChatGPT", web.windowTitle())
            self.assertIn("original signatures or credits", render(web.prompt))
            apply_language("fr")
            retranslate_widgets()
            self.assertIn("Transforme l’image de référence", render(web.prompt))
            apply_language("en")
            retranslate_widgets()
            self.assertIn("original signatures or credits", render(web.prompt))
            self.assertIs(web.image, before_image)
            self.assertEqual(web.preview.pixmap().cacheKey(), before_pixmap)
            self.assertTrue(web.save.isEnabled())
            self.assertTrue(web.timer.isActive())
            self.assertEqual(repair.windowTitle(), "Retouch wallpaper")
            self.assertEqual(repair.method_choice.currentData(), "texture")
            self.assertEqual(repair.selection, (10, 20, 40, 50))
            self.assertIs(repair.image, repair_image)
            self.assertEqual(workshop.query.text(), "custom search")
            self.assertIs(workshop.current_item(), selected)
            self.assertIn("declared", workshop.results.item(1).text())
            self.assertIn("subscribers", workshop.metadata.text())
            self.assertEqual(workshop.search_button.text(), "Search")
            web.timer.stop()
