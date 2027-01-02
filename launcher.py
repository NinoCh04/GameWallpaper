from i18n import tr, get_language, language_options, render
from qt_i18n import apply_language, retranslate_widgets
import sys
import shutil
import secrets

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QBoxLayout,
    QListWidgetItem,
    QFrame,
    QFileDialog,
    QFileIconProvider,
    QMessageBox,
    QMenu,
    QStyle,
    QSystemTrayIcon,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QInputDialog,
)
from qt_i18n import QLabel, QPushButton, QDialog, QCheckBox, QComboBox, QLineEdit, QListWidget

from game_detector import GameDetector
from game_libraries import valid_game_id, store_name, available_stores
from wallpaper_engine import WallpaperEngine
from lively_wallpaper import LivelyWallpaper, LivelyPending, MEDIA_EXTENSIONS
from windows_wallpaper import WindowsWallpaper
from wallpaper_images import Monitor, STATIC_EXTENSIONS
from platform_support import is_linux, executable_path_allowed, linux_default_backend, linux_desktop_backends
from linux_wallpaper import AwwwWallpaper
from swaybg_wallpaper import SwaybgWallpaper
from desktop_wallpaper import GnomeWallpaper, PlasmaWallpaper, XfceWallpaper
from wallpaper_setup import BACKEND_MONITOR_KEYS, BACKEND_NAMES, candidates as setup_candidates, monitor_id, monitor_ids, suggested_monitor
from wallpaper_session import WallpaperSession
from workshop_dialog import WorkshopDialog
from game_artwork import GameArtworkManager
from steam_artwork import (create_steam_wallpaper, default_artwork_dir,
                           has_valid_association, needs_artwork, generated_artwork_dir, source_candidates, valid_cover, MAX_BYTES, MAX_PIXELS)
from app_config import (application_directory, state_directory, load_config, write_config as persist_config,
                        set_association, remove_association, resume_artwork, restore_previous_artwork,
                        DEFAULT_ARTWORK_SIZE, ARTWORK_PRESETS, normalize_artwork_size, resolve_artwork_size,
                        normalize_library_settings, normalize_manual_games)
from app_logging import LOGGER, setup_logging
from windows_startup import is_startup_enabled, set_startup_enabled
import linux_startup
from linux_dependencies import missing_commands, install_suggestion
from recovery_journal import pending_kinds, recover_pending
from ui_theme import THEME
from resolution_picker import ResolutionPicker
from operation_panel import OperationPanel
from chatgpt_dialog import WebWallpaperDialog
from chatgpt_web import web_provider
from repair_dialog import RepairDialog
from wallpaper_repair import can_repair, load_wallpaper, save_repaired_wallpaper
from ui_motion import WidgetFade
from support_panel import SupportPanel
from PySide6.QtCore import Qt, QEvent
from pathlib import Path
from urllib.request import urlopen
from PySide6.QtCore import QThread, Signal, QTimer, QLockFile, QUrl
from PySide6.QtGui import QPixmap, QImageReader
from PySide6.QtGui import QIcon, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtCore import QSize, QFileInfo

LINUX_BACKENDS = ("swaybg", "awww", "plasma", "gnome", "xfce")


class CoverDownloader(QThread):
    """Resolve reference covers for every supported store without blocking the UI."""

    cover_ready = Signal(str, str)
    icon_ready = Signal(str, str)
    executable_icon_ready = Signal(str, str)

    def __init__(self, games, steam_path, cache_dir, legacy_caches=(), parent=None):
        super().__init__(parent)
        self.games = list(games)
        self.manager = GameArtworkManager(steam_path, cache_dir, legacy_caches)

    def run(self):
        for game in self.games:
            if self.isInterruptionRequested():
                break
            appid = str(game.get("appid", ""))
            if not valid_game_id(appid):
                continue
            try:
                executable = self.manager.executable_candidate(game)
                if executable is not None:
                    self.executable_icon_ready.emit(appid, str(executable))
                cover = self.manager.resolve_reference(game, self.isInterruptionRequested)
                if cover is None:
                    LOGGER.info("Nessuna immagine di riferimento disponibile per %s", appid)
                else:
                    self.cover_ready.emit(appid, str(cover))
                icon = self.manager.icon_path(game)
                if icon is not None:
                    self.icon_ready.emit(appid, str(icon))
            except Exception as error:
                LOGGER.warning("Artwork %s: %s", appid, type(error).__name__)


class ArtworkWorker(QThread):
    def __init__(self, steam_path, appid, output_dir, cover, parent=None,
                 fit_mode="fill", size=DEFAULT_ARTWORK_SIZE):
        super().__init__(parent)
        self.args = (steam_path, appid, output_dir, cover)
        self.fit_mode = fit_mode
        self.size = size
        self.path = None

    def run(self):
        try:
            self.path = create_steam_wallpaper(
                *self.args, fit_mode=self.fit_mode,
                cancelled=self.isInterruptionRequested, size=self.size,
            )
        except Exception as error:
            LOGGER.warning("Preparazione artwork non riuscita: %s", type(error).__name__)


class WallpaperPreview(QLabel):
    """Fit the original pixmap to the available space after every resize."""
    def __init__(self):
        super().__init__(tr('Seleziona un gioco'))
        self.original = QPixmap()
        self.setObjectName("preview")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setMinimumSize(200, 220)
        self.fade = WidgetFade(self, duration=220, start_opacity=0.45)

    def set_source(self, pixmap):
        self.original = pixmap
        self.fit()
        if not pixmap.isNull():
            self.fade.play()

    def clear(self):
        self.fade.stop()
        self.original = QPixmap()
        super().clear()

    def fit(self):
        if not self.original.isNull() and not self.contentsRect().size().isEmpty():
            super().setPixmap(self.original.scaled(
                self.contentsRect().size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()


class Launcher(QMainWindow):

    def update_wallpaper_preview(self):
        if self.selected_game is None:
            return

        appid = str(self.selected_game["appid"])

        wallpaper = self.config["games"].get(appid)

        self.preview.clear()

        if not wallpaper:
            self.association_status.setText(tr('Artwork automatico in pausa') if appid in self.config["artwork_disabled"] else tr('Nessuno sfondo associato'))
            self.preview.setText(tr('Scegli un artwork o un file locale'))
            return

        path = self.base_dir / wallpaper

        if not path.is_file():
            self.association_status.setText(tr('File non disponibile'))
            self.preview.setText(tr('File dello sfondo non trovato'))
            return

        generated = generated_artwork_dir(self.artwork_dir, path) is not None
        pixmap = QPixmap(str(path))
        if generated:
            dimensions = f" · {pixmap.width()} × {pixmap.height()}" if not pixmap.isNull() else ""
            self.association_status.setText(tr('Artwork adattato') + dimensions)
        else:
            self.association_status.setText(tr('Sfondo personalizzato associato'))

        if pixmap.isNull():
            self.preview.setText(
                tr('Sfondo associato:\n{v0}', v0=path.name)
            )
            return

        self.preview.set_source(pixmap)

    def select_wallpaper(self):
        if self.selected_game is None:
            return

        file_filter = (tr("Immagini statiche (*.jpg *.jpeg *.png *.webp *.bmp)")
                       if self.config["wallpaper_backend"] in ("native", *LINUX_BACKENDS) else
                       tr("Media Lively (*.jpg *.jpeg *.png *.webp *.bmp *.mp4 *.webm *.gif)")
                       if self.config["wallpaper_backend"] == "lively" else
                       tr('Sfondi (*.jpg *.jpeg *.png *.webp *.bmp *.mp4 *.webm *.pkg);;Tutti i file (*)'))
        filename, _ = QFileDialog.getOpenFileName(
            self, tr('Seleziona sfondo'), str(self.base_dir / "wallpapers"), file_filter
        )

        if not filename:
            return

        self.save_wallpaper(filename)

    def write_config(self, updated):
        try:
            persist_config(self.config_path, updated)
        except OSError as error:
            LOGGER.warning("Salvataggio configurazione fallito: %s", type(error).__name__)
            return False
        self.config = updated
        return True

    def save_wallpaper(self, filename, appid=None):
        if appid is None:
            if self.selected_game is None:
                return False
            appid = str(self.selected_game["appid"])
        if (self.config["wallpaper_backend"] in ("native", *LINUX_BACKENDS)
                and Path(filename).suffix.lower() not in STATIC_EXTENSIONS):
            self.artwork_status.setText(tr("Il motore nativo supporta solo immagini statiche."))
            return False
        if (self.config["wallpaper_backend"] == "lively"
                and Path(filename).suffix.casefold() not in MEDIA_EXTENSIONS):
            self.artwork_status.setText(tr("Formato sfondo Lively non supportato."))
            return False
        if not Path(filename).is_file():
            self.artwork_status.setText(tr('File dello sfondo non disponibile.'))
            return False
        if not self.write_config(set_association(self.config, appid, filename)):
            self.artwork_status.setText(tr("Impossibile salvare l'associazione."))
            return False
        LOGGER.info("Sfondo associato al gioco %s", appid)
        self.update_game_item(appid)
        self.update_wallpaper_preview()
        self.update_artwork_buttons()
        return True

    def remove_or_resume(self):
        if self.selected_game is None:
            return
        appid = str(self.selected_game["appid"])
        if appid in self.config["artwork_disabled"]:
            if self.write_config(resume_artwork(self.config, appid)):
                self.artwork_attempted.discard(appid)
                self.artwork_status.setText(tr('Artwork automatico riattivato.'))
            else:
                self.artwork_status.setText(tr('Impossibile salvare la modifica.'))
        elif appid in self.config["games"]:
            answer = QMessageBox.question(self, tr("Rimuovere l'associazione?"),
                tr("L'immagine rimarrà sul disco. L'artwork automatico sarà sospeso per questo gioco finché non lo riattivi."))
            if answer != QMessageBox.StandardButton.Yes:
                return
            if self.write_config(remove_association(self.config, appid)):
                LOGGER.info("Associazione rimossa per %s; automatico sospeso", appid)
                self.artwork_status.setText(tr('Associazione rimossa. Nessun file eliminato.'))
            else:
                self.artwork_status.setText(tr('Impossibile salvare la modifica.'))
        self.update_game_item(appid)
        self.update_wallpaper_preview()
        self.update_artwork_buttons()

    def __init__(self):
        super().__init__()

        self.setWindowTitle("GameWallpaper — 1.1.0-beta.1")
        icon_path = Path(__file__).resolve().parent / "assets-generated" / "gamewallpaper.ico"
        self.app_icon = QIcon(str(icon_path)) if icon_path.is_file() else QIcon()
        if not self.app_icon.isNull():
            self.setWindowIcon(self.app_icon)
            QApplication.instance().setWindowIcon(self.app_icon)
        # Qt sizes are logical pixels, including on high-DPI displays.
        self.setMinimumSize(360, 300)
        screen = self.screen()
        available = screen.availableGeometry() if screen is not None else None
        self.resize(min(1240, max(360, available.width() - 48)) if available else 1240,
                    min(760, max(300, available.height() - 80)) if available else 760)

        self.base_dir = application_directory()
        self.state_dir = state_directory()
        self.cover_cache = self.state_dir / "cache" / "covers"
        self.legacy_roots = () if is_linux() else (self.base_dir, Path.home() / "GameWallpaper")
        self.config_path = self.state_dir / "config.json"
        self.config = load_config(self.config_path, [p / "config.json" for p in self.legacy_roots])
        if is_linux():
            if self.config["wallpaper_backend"] not in LINUX_BACKENDS:
                self.config["wallpaper_backend"] = linux_default_backend()
        elif self.config["wallpaper_backend"] in LINUX_BACKENDS:
            self.config["wallpaper_backend"] = "native"
        self.detector = GameDetector(preferences=self.config["game_libraries"], manual_games=self.config["manual_games"])
        self.cover_downloader = None
        self._cover_refresh_pending = False
        apply_language(self.config["language"])
        self.last_monitor_status = None

        self.selected_game = None
        # main() holds the per-user instance lock. Recover before constructing
        # the new wallpaper session, while no monitoring timer is running.
        self.recovery_pending = ()
        if is_linux():
            self.recovery_pending = recover_pending(self.state_dir, self.create_backend)
            if self.recovery_pending:
                LOGGER.warning("Linux wallpaper recovery pending: %s", ",".join(self.recovery_pending))
        try:
            self.engine = self.create_backend(self.config["wallpaper_backend"])
        except (OSError, ValueError) as error:
            LOGGER.warning("Configured wallpaper backend unavailable: %s", type(error).__name__)
            self.engine = None
        self.session = WallpaperSession(self.detector, self.engine, self.base_dir)
        self.artwork_dir = default_artwork_dir()
        self.artwork_attempted = set()
        self.artwork_worker = None
        self.artwork_job = None
        self.repair_dialog_active = False
        self.web_dialog_active = False
        self.output_size = self.resolve_output_size(self.config["artwork_size"])

        self.init_ui()
        self.select_button.clicked.connect(self.select_wallpaper)
        self.workshop_button.clicked.connect(self.open_workshop)
        self.remove_button.clicked.connect(self.remove_or_resume)
        self.settings_button.clicked.connect(self.open_settings)
        self.setup_button.clicked.connect(self.open_wallpaper_setup)
        self.logs_button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.state_dir / "gamewallpaper.log"))))
        self.artwork_button.clicked.connect(self.use_steam_artwork)
        self.import_cover_button.clicked.connect(self.import_game_cover)
        self.chatgpt_button.clicked.connect(lambda: self.generate_with_web("chatgpt"))
        self.gemini_button.clicked.connect(lambda: self.generate_with_web("gemini"))
        self.undo_button.clicked.connect(self.undo_artwork)
        self.repair_button.clicked.connect(self.repair_wallpaper)
        self.auto_artwork.toggled.connect(self.save_auto_artwork)
        self.fit_mode.currentIndexChanged.connect(self.save_fit_preferences)
        self.resolution_choice.currentIndexChanged.connect(self.save_resolution_preferences)
        self.artwork_cancel.clicked.connect(self.cancel_artwork)
        self.startup_check.toggled.connect(self.save_startup)
        self.animations_check.toggled.connect(self.save_animation_preferences)
        self.language_choice.currentIndexChanged.connect(self.save_language_preference)
        self.apply_animation_preferences(self.config["ui_animations"])
        self.game_search.textChanged.connect(self.filter_games)

        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.load_games()

        self.game_list.currentItemChanged.connect(
            self.on_game_selected
        )

        if self.game_list.count():
            self.game_list.setCurrentRow(0)

        self.statusBar().showMessage(tr('In attesa di un gioco...'))
        self.monitor_timer = QTimer(self)
        self.monitor_timer.timeout.connect(self.monitor_games)
        self.monitor_timer.start(max(500, int(self.config["check_interval"] * 1000)))
        self.tray_icon = None
        self.exit_requested = False
        self.tray_hint_shown = False
        self.setup_tray()
        if is_linux():
            QApplication.instance().screenAdded.connect(self.restore_on_display_change)
            QApplication.instance().screenRemoved.connect(self.restore_on_display_change)
        self.monitor_games()

    def restore_on_display_change(self, *_):
        # GNOME settings are global: if another screen appears, remove our
        # managed wallpaper immediately instead of taking over both displays.
        kind = self.config["wallpaper_backend"]
        if kind == "gnome" or (kind == "swaybg" and self.config["swaybg_monitor"] not in self.linux_screens()):
            try:
                self.session.restore()
            except (OSError, ValueError) as error:
                LOGGER.warning("Linux display change restoration failed: %s", type(error).__name__)

    def setup_needed(self):
        key = BACKEND_MONITOR_KEYS[self.config["wallpaper_backend"]]
        if is_linux() and self.recovery_pending:
            return True
        return self.config[key] is None or self.engine is None

    def show_setup_if_needed(self):
        if self.recovery_pending:
            self.open_dependency_help()
        elif self.setup_needed():
            self.open_wallpaper_setup()

    def open_wallpaper_setup(self):
        # Detection is read-only. Suspend ticks so a previously running
        # wallpaper session cannot change under the user's selection.
        if is_linux() and self.recovery_pending:
            self.open_dependency_help()
            return
        was_active = self.monitor_timer.isActive()
        self.monitor_timer.stop()
        try:
            options = setup_candidates(self.create_backend, linux=is_linux(),
                                       preferred=self.config["wallpaper_backend"])
            dialog = QDialog(self)
            dialog.setWindowTitle(tr("Configura sfondi"))
            dialog.setMinimumWidth(440)
            layout = QVBoxLayout(dialog)
            if not options:
                guide = QLabel(tr("Nessun motore pronto per questo desktop Linux. Controlla la compatibilità e configura uno sfondo ripristinabile.") if is_linux() else
                               tr("Nessun motore pronto. Imposta uno sfondo Windows statico oppure avvia un solo gestore esterno compatibile."))
                guide.setWordWrap(True)
                layout.addWidget(guide)
                if is_linux():
                    help_button = QPushButton(tr("Compatibilità e dipendenze"))
                    help_button.clicked.connect(self.open_dependency_help)
                    layout.addWidget(help_button)
                close = QPushButton(tr("Chiudi"))
                close.clicked.connect(dialog.reject)
                layout.addWidget(close)
                dialog.exec()
                return
            intro = QLabel(tr("Scegli il monitor da gestire. Gli altri schermi non verranno modificati."))
            intro.setWordWrap(True)
            layout.addWidget(intro)
            backend_label = QLabel(tr("Motore degli sfondi"))
            layout.addWidget(backend_label)
            backend_choice = QComboBox()
            backend_choice.setAccessibleName(tr("Motore degli sfondi"))
            backend_label.setBuddy(backend_choice)
            for option in options:
                backend_choice.addItem(BACKEND_NAMES[option.kind], option.kind)
            layout.addWidget(backend_choice)
            output_label = QLabel(tr("Monitor da gestire"))
            layout.addWidget(output_label)
            output_choice = QComboBox()
            output_choice.setAccessibleName(tr("Monitor da gestire"))
            output_label.setBuddy(output_choice)
            layout.addWidget(output_choice)
            hint = QLabel("")
            hint.setWordWrap(True)
            layout.addWidget(hint)
            actions = QHBoxLayout()
            later = QPushButton(tr("Più tardi"))
            later.clicked.connect(dialog.reject)
            actions.addWidget(later)
            confirm = QPushButton(tr("Inizia"))
            actions.addWidget(confirm)
            layout.addLayout(actions)
            QWidget.setTabOrder(backend_choice, output_choice)
            QWidget.setTabOrder(output_choice, later)
            QWidget.setTabOrder(later, confirm)

            def refresh(*_):
                option = options[backend_choice.currentIndex()]
                output_choice.clear()
                output_choice.addItem(tr("Seleziona un monitor"), None)
                for monitor in option.monitors:
                    if type(monitor) is int:
                        label = tr("Monitor {v0}", v0=monitor)
                    else:
                        label = tr("Schermo {v0} × {v1} · ({v2}, {v3})", v0=monitor.width,
                                   v1=monitor.height, v2=monitor.x, v3=monitor.y)
                        if is_linux():
                            label = f"{label} · {monitor.id}"
                    output_choice.addItem(label, monitor_id(monitor))
                chosen = suggested_monitor(option, self.config)
                output_choice.setCurrentIndex(max(0, output_choice.findData(chosen)))
                if option.kind == "swaybg":
                    hint.setText(tr("Il supporto Wayland è sperimentale: verifica che il cambio avvenga solo sul monitor scelto."))
                elif option.kind in ("plasma", "gnome", "xfce"):
                    hint.setText(tr("Il supporto nativo Linux è sperimentale. Verifica il ripristino dello sfondo alla chiusura del gioco."))
                elif option.kind == "wallpaper_engine":
                    hint.setText(tr('Gli indici Wallpaper Engine possono essere diversi da quelli di Windows.'))
                else:
                    hint.clear()
                confirm.setEnabled(output_choice.currentData() is not None)

            def accept():
                kind, monitor = backend_choice.currentData(), output_choice.currentData()
                if monitor is not None and self.commit_wallpaper_target(kind, monitor, ready_only=True):
                    dialog.accept()

            backend_choice.currentIndexChanged.connect(refresh)
            output_choice.currentIndexChanged.connect(lambda *_: confirm.setEnabled(output_choice.currentData() is not None))
            confirm.clicked.connect(accept)
            refresh()
            dialog.exec()
        finally:
            if was_active:
                self.monitor_timer.start()

    def open_settings(self):
        # A monitor may have been attached or Wallpaper Engine installed since launch.
        self.backend_choice.blockSignals(True)
        self.backend_choice.setCurrentIndex(self.backend_choice.findData(self.config["wallpaper_backend"]))
        self.backend_choice.blockSignals(False)
        self.refresh_monitor_choices()
        self.update_automatic_resolution()
        self.monitor_label.setText(self.resolution_label())
        self.populate_library_settings()
        QTimer.singleShot(0, self.settings_fade.play)
        self.settings_dialog.exec()
        self.settings_fade.stop()

    def save_language_preference(self, *_):
        chosen = self.language_choice.currentData()
        if chosen == self.config["language"]:
            return
        if not self.write_config({**self.config, "language": chosen}):
            self.language_choice.blockSignals(True)
            self.language_choice.setCurrentIndex(self.language_choice.findData(self.config["language"]))
            self.language_choice.blockSignals(False)
            self.language_status.setText(tr("Impossibile salvare la lingua."))
            return
        apply_language(chosen)
        retranslate_widgets()
        for appid in self.game_items:
            self.update_game_item(appid)
        self.filter_games(self.game_search.text())
        self.update_library_counts()
        self.refresh_monitor_text()
        self.refresh_tray_text()
        self.update_language_status()
        self.update_responsive_layout(self.width())

    def update_language_status(self):
        complete = next((complete for code, _, complete in language_options()
                         if code == get_language()), False)
        self.language_status.setText(
            "" if complete else tr("Traduzione parziale · inglese per le voci mancanti")
        )

    def refresh_monitor_text(self):
        status = render(self.last_monitor_status) if self.last_monitor_status is not None else tr('In attesa di un gioco...')
        self.statusBar().showMessage(status)
        if self.tray_icon is not None:
            self.tray_icon.setToolTip(f"GameWallpaper — {status}"[:127])

    def refresh_tray_text(self):
        if self.tray_icon is not None:
            self.tray_open.setText(tr('Apri GameWallpaper'))
            self.tray_exit.setText(tr('Esci'))

    def apply_animation_preferences(self, enabled):
        self.preview.fade.set_enabled(enabled)
        self.game_title_fade.set_enabled(enabled)
        self.settings_fade.set_enabled(enabled)

    def save_animation_preferences(self, enabled):
        if self.write_config({**self.config, "ui_animations": bool(enabled)}):
            self.apply_animation_preferences(enabled)
        else:
            self.animations_check.blockSignals(True)
            self.animations_check.setChecked(self.config["ui_animations"])
            self.animations_check.blockSignals(False)
            self.artwork_status.setText(tr('Impossibile salvare la preferenza animazioni.'))

    def stop_ui_animations(self):
        if hasattr(self, "preview"):
            self.preview.fade.stop()
        if hasattr(self, "game_title_fade"):
            self.game_title_fade.stop()
        if hasattr(self, "settings_fade"):
            self.settings_fade.stop()

    def hideEvent(self, event):
        self.stop_ui_animations()
        super().hideEvent(event)

    def changeEvent(self, event):
        if event.type() == QEvent.Type.WindowStateChange and self.isMinimized():
            self.stop_ui_animations()
        super().changeEvent(event)

    def setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        icon = self.app_icon if not self.app_icon.isNull() else self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        self.setWindowIcon(icon)
        self.tray_icon = QSystemTrayIcon(icon, self)
        self.tray_icon.setToolTip("GameWallpaper")

        self.tray_menu = QMenu(self)
        self.tray_open = self.tray_menu.addAction(tr('Apri GameWallpaper'), self.show_window)
        self.tray_menu.addSeparator()
        self.tray_exit = self.tray_menu.addAction(tr('Esci'), self.request_exit)
        self.tray_icon.setContextMenu(self.tray_menu)
        self.tray_icon.activated.connect(self.on_tray_activated)
        self.tray_icon.show()

        # L'assenza di finestre visibili non deve fermare il monitoraggio.
        QApplication.instance().setQuitOnLastWindowClosed(False)

    def show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def on_tray_activated(self, reason):
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_window()

    def request_exit(self):
        self.exit_requested = True
        self.close()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_responsive_body"):
            self.update_responsive_layout(event.size().width())

    def update_responsive_layout(self, width):
        """Reflow existing widgets; preserve selections, timers and artwork."""
        narrow = width < 760
        stacked_detail = width < 1100
        self._responsive_header.setDirection(
            QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight)
        self._responsive_header_actions.setDirection(
            QBoxLayout.Direction.TopToBottom if width < 520 else QBoxLayout.Direction.LeftToRight)
        self._responsive_body.setDirection(
            QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight)
        self._responsive_detail.setDirection(
            QBoxLayout.Direction.TopToBottom if stacked_detail else QBoxLayout.Direction.LeftToRight)
        self._responsive_library.setMinimumWidth(0 if narrow else 230)
        self._responsive_library.setMaximumWidth(16777215 if narrow else 330)
        self._responsive_library.setMinimumHeight(230 if narrow else 0)
        self._responsive_library.setMaximumHeight(290 if narrow else 16777215)
        self._responsive_body.setStretch(0, 0 if narrow else 1)
        self._responsive_body.setStretch(1, 3)
        # In stacked mode let the outer viewport scroll instead of forcing
        # the wallpaper controls into a tiny nested scrolling region.
        self._responsive_controls.setMinimumHeight(
            self._responsive_controls.widget().minimumSizeHint().height() + 4
            if stacked_detail else 0)
        self._responsive_controls.setMinimumWidth(0 if stacked_detail else 320)
        self._responsive_detail.setStretch(0, 1 if stacked_detail else 3)
        self._responsive_detail.setStretch(1, 0 if stacked_detail else 2)

    def init_ui(self):
        central = QWidget()
        central.setObjectName("appRoot")
        self.main_scroll = QScrollArea()
        self.main_scroll.setObjectName("mainScroll")
        self.main_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.main_scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.main_scroll.setWidgetResizable(True)
        self.main_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setCentralWidget(self.main_scroll)
        self.setStyleSheet(THEME)

        root = QVBoxLayout(central)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(14)

        header = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        brand_row = QHBoxLayout()
        if not self.app_icon.isNull():
            brand_icon = QLabel()
            brand_icon.setPixmap(self.app_icon.pixmap(34, 34))
            brand_row.addWidget(brand_icon)
        brand = QLabel("GameWallpaper")
        brand.setObjectName("brandTitle")
        brand_row.addWidget(brand)
        brand_row.addStretch()
        header.addLayout(brand_row, 1)
        header_actions = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.monitor_label = QLabel(self.resolution_label())
        self.monitor_label.setObjectName("muted")
        self.monitor_label.setWordWrap(True)
        header_actions.addWidget(self.monitor_label)
        self.setup_button = QPushButton(tr("Configura sfondi"))
        header_actions.addWidget(self.setup_button)
        self.settings_button = QPushButton(tr('Impostazioni'))
        header_actions.addWidget(self.settings_button)
        header.addLayout(header_actions)
        root.addLayout(header)

        body = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        body.setSpacing(14)
        root.addLayout(body, 1)

        library = QFrame()
        library.setObjectName("libraryPanel")
        library.setMinimumWidth(255)
        library.setMaximumWidth(330)
        sidebar = QVBoxLayout(library)
        sidebar.setContentsMargins(12, 14, 12, 10)
        sidebar.setSpacing(11)
        library_header = QHBoxLayout()
        title = QLabel(tr('Libreria giochi'))
        title.setObjectName("sectionTitle")
        self.library_count = QLabel("")
        self.library_count.setObjectName("muted")
        library_header.addWidget(title)
        library_header.addStretch()
        library_header.addWidget(self.library_count)
        sidebar.addLayout(library_header)
        self.game_search = QLineEdit()
        self.game_search.setAccessibleName(tr("Cerca un gioco"))
        self.game_search.setPlaceholderText(tr('Cerca un gioco'))
        self.game_search.setClearButtonEnabled(True)
        find_key = QKeySequence(QKeySequence.StandardKey.Find)
        self.game_search.setToolTip(tr('Cerca un gioco') + ' (' + find_key.toString(QKeySequence.SequenceFormat.NativeText) + ')')
        self.search_shortcut = QShortcut(find_key, self)
        self.search_shortcut.activated.connect(self.focus_game_search)
        sidebar.addWidget(self.game_search)
        self.store_filter = QComboBox()
        self.store_filter.setAccessibleName(tr("Filtra per libreria"))
        self.store_filter.addItem(tr("Tutte le librerie"), None)
        for store in (*available_stores(is_linux()), "manual"):
            self.store_filter.addItem(store_name({"store": store}), store)
        self.store_filter.currentIndexChanged.connect(lambda _: self.filter_games(self.game_search.text()))
        sidebar.addWidget(self.store_filter)
        self.refresh_libraries_button = QPushButton(tr("Aggiorna librerie"))
        self.refresh_libraries_button.clicked.connect(self.refresh_libraries)
        sidebar.addWidget(self.refresh_libraries_button)
        self.game_list = QListWidget()
        self.game_list.setAccessibleName(tr("Libreria giochi"))
        self.game_list.setObjectName("gameList")
        self.game_list.setWordWrap(True)
        self.game_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sidebar.addWidget(self.game_list, 1)
        body.addWidget(library, 1)

        main = QVBoxLayout()
        main.setSpacing(12)
        self.game_title = QLabel(tr('Seleziona un gioco'))
        self.game_title.setObjectName("gameTitle")
        self.game_title.setWordWrap(True)
        self.game_title.setTextFormat(Qt.TextFormat.PlainText)
        main.addWidget(self.game_title)
        self.game_title_fade = WidgetFade(self.game_title, duration=160, start_opacity=0.65)
        self.association_status = QLabel("")
        self.association_status.setObjectName("associationStatus")
        self.association_status.setTextFormat(Qt.TextFormat.PlainText)
        self.association_status.setWordWrap(True)
        main.addWidget(self.association_status)
        detail = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        detail.setSpacing(12)

        preview_card = QFrame()
        preview_card.setObjectName("card")
        preview_layout = QVBoxLayout(preview_card)
        preview_layout.setContentsMargins(12, 12, 12, 12)
        caption = QLabel(tr('Anteprima del monitor'))
        caption.setObjectName("sectionTitle")
        preview_layout.addWidget(caption)
        self.preview = WallpaperPreview()
        self.preview.setAccessibleName(tr("Anteprima del monitor"))
        preview_layout.addWidget(self.preview, 1)
        detail.addWidget(preview_card, 3)

        controls_scroll = QScrollArea()
        controls_scroll.setObjectName("controlsScroll")
        controls_scroll.setWidgetResizable(True)
        controls_scroll.setFrameShape(QFrame.Shape.NoFrame)
        controls_scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        controls_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        controls_scroll.setMinimumWidth(320)
        controls = QWidget()
        controls.setObjectName("controls")
        controls_layout = QVBoxLayout(controls)
        controls_layout.setContentsMargins(0, 0, 5, 0)
        controls_layout.setSpacing(12)

        actions = QFrame()
        actions.setObjectName("card")
        actions_layout = QVBoxLayout(actions)
        actions_layout.setContentsMargins(14, 14, 14, 14)
        actions_layout.setSpacing(8)
        actions_title = QLabel(tr('Sfondo'))
        actions_title.setObjectName("sectionTitle")
        actions_layout.addWidget(actions_title)
        self.artwork_button = QPushButton(tr('Usa copertina'))
        self.import_cover_button = QPushButton(tr('Importa copertina'))
        self.import_cover_button.setToolTip(tr('Salva una copertina locale per questo gioco.'))
        self.artwork_button.setToolTip(tr('Adatta la copertina senza generazione IA.'))
        self.chatgpt_button = QPushButton("ChatGPT")
        self.chatgpt_button.setAccessibleName(tr("Genera con {v0}", v0="ChatGPT"))
        self.chatgpt_button.setObjectName("primaryButton")
        self.chatgpt_button.setToolTip(tr('Apri ChatGPT nel browser e importa il risultato dopo averlo verificato. Nessuna API key necessaria.'))
        self.gemini_button = QPushButton("Gemini")
        self.gemini_button.setAccessibleName(tr("Genera con {v0}", v0="Gemini"))
        self.gemini_button.setObjectName("secondaryAccent")
        self.gemini_button.setToolTip(tr('Apri Gemini nel browser e importa il risultato dopo averlo verificato.'))
        self.repair_button = QPushButton(tr('Correggi sfondo'))
        self.repair_button.setToolTip(tr('Ritocca una piccola zona dell’immagine con strumenti locali non generativi.'))
        self.undo_button = QPushButton(tr('Ripristina sfondo precedente'))
        self.select_button = QPushButton(tr('Scegli file locale'))
        self.workshop_button = QPushButton(tr('Cerca nel Workshop'))
        self.remove_button = QPushButton(tr('Rimuovi associazione'))
        self.artwork_button.setEnabled(False)
        web_label = QLabel(tr('Genera con IA online'))
        web_label.setObjectName("muted")
        actions_layout.addWidget(web_label)
        web_row = QHBoxLayout()
        for button in (self.chatgpt_button, self.gemini_button):
            button.setEnabled(False)
            web_row.addWidget(button)
        actions_layout.addLayout(web_row)
        local_label = QLabel(tr('Altre sorgenti'))
        local_label.setObjectName("muted")
        actions_layout.addWidget(local_label)
        for button in (self.artwork_button, self.import_cover_button, self.select_button, self.workshop_button):
            button.setEnabled(False)
            actions_layout.addWidget(button)
        manage_label = QLabel(tr('Gestisci sfondo'))
        manage_label.setObjectName("muted")
        actions_layout.addWidget(manage_label)
        for button in (self.repair_button, self.undo_button, self.remove_button):
            button.setEnabled(False)
            actions_layout.addWidget(button)
        # Keep preparation status separate from wallpaper actions.
        self.operation_panel = OperationPanel()
        self.artwork_status = self.operation_panel.status
        self.artwork_cancel = self.operation_panel.cancel
        controls_layout.addWidget(actions)
        controls_layout.addWidget(self.operation_panel)

        self.settings_dialog = QDialog(self)
        self.settings_dialog.setWindowTitle(tr('Impostazioni GameWallpaper'))
        available = self.screen().availableGeometry() if self.screen() is not None else None
        self.settings_dialog.resize(min(490, max(320, available.width() - 40)) if available else 490,
                                    min(530, max(300, available.height() - 80)) if available else 530)
        settings_layout = QVBoxLayout(self.settings_dialog)
        settings_layout.setContentsMargins(16, 16, 16, 16)
        settings_layout.setSpacing(12)
        language_row = QHBoxLayout()
        language_label = QLabel(tr("Lingua"))
        language_row.addWidget(language_label)
        self.language_choice = QComboBox()
        self.language_choice.setAccessibleName(tr("Lingua"))
        language_label.setBuddy(self.language_choice)
        self.language_choice.addItem(tr("Lingua di sistema"), "system")
        for code, name, complete in language_options():
            label = name if complete else name + " · " + tr("Anteprima")
            self.language_choice.addItem(label, code)
        self.language_choice.setCurrentIndex(self.language_choice.findData(self.config["language"]))
        language_row.addWidget(self.language_choice, 1)
        settings_layout.addLayout(language_row)
        self.language_status = QLabel("")
        self.language_status.setObjectName("muted")
        self.language_status.setWordWrap(True)
        settings_layout.addWidget(self.language_status)
        self.update_language_status()
        settings_scroll = QScrollArea()
        settings_scroll.setObjectName("settingsScroll")
        settings_scroll.setFrameShape(QFrame.Shape.NoFrame)
        settings_scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        settings_scroll.setWidgetResizable(True)
        settings_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        settings_content = QWidget()
        settings_content.setObjectName("settingsContent")
        settings_sections = QVBoxLayout(settings_content)
        settings_sections.setContentsMargins(0, 0, 5, 0)
        settings_sections.setSpacing(12)
        automation = QFrame()
        automation.setObjectName("card")
        automation_layout = QVBoxLayout(automation)
        automation_layout.setContentsMargins(14, 14, 14, 14)
        automation_layout.setSpacing(8)
        automation_title = QLabel(tr('Artwork adattato'))
        automation_title.setObjectName("sectionTitle")
        automation_layout.addWidget(automation_title)
        self.auto_artwork = QCheckBox(tr('Usa copertina se manca lo sfondo'))
        self.auto_artwork.setChecked(self.config.get("auto_artwork", True))
        self.fit_mode = QComboBox()
        self.fit_mode.setAccessibleName(tr("Adattamento artwork"))
        self.fit_mode.addItem(tr('Riempi schermo (ritaglio)'), "fill")
        self.fit_mode.addItem(tr('Immagine intera (sfondo sfocato)'), "contain")
        self.fit_mode.setCurrentIndex(self.fit_mode.findData(self.config["fit_mode"]))
        self.fit_mode.setToolTip(tr('Vale solo per le copertine adattate, non per gli sfondi importati.'))
        self.startup_check = QCheckBox(tr("Avvia all’accesso in background") if is_linux() else tr('Avvia con Windows in background'))
        try:
            self.startup_check.setChecked(linux_startup.is_startup_enabled() if is_linux() else is_startup_enabled())
        except (OSError, ImportError, ValueError):
            self.startup_check.setEnabled(False)
            self.startup_check.setToolTip(tr('Impossibile leggere le impostazioni di avvio.'))
        automation_layout.addWidget(self.auto_artwork)
        fit_label = QLabel(tr('Adattamento artwork'))
        fit_label.setObjectName("muted")
        fit_label.setBuddy(self.fit_mode)
        automation_layout.addWidget(fit_label)
        automation_layout.addWidget(self.fit_mode)
        resolution_label = QLabel(tr('Risoluzione artwork'))
        resolution_label.setObjectName("muted")
        automation_layout.addWidget(resolution_label)
        self.resolution_choice = ResolutionPicker()
        self.resolution_choice.setAccessibleName(tr("Risoluzione artwork"))
        resolution_label.setBuddy(self.resolution_choice)
        self.populate_resolution_choices()
        self.resolution_choice.setToolTip(
            tr("Automatico usa il monitor selezionato, se disponibile.") if is_linux() else
            tr("Automatico usa il monitor Windows selezionato, se disponibile. Per Wallpaper Engine scegli la risoluzione se il monitor non è identificabile."))
        automation_layout.addWidget(self.resolution_choice)
        settings_sections.addWidget(automation)
        display = QFrame()
        display.setObjectName("card")
        display_layout = QVBoxLayout(display)
        display_layout.setContentsMargins(14, 14, 14, 14)
        display_layout.setSpacing(8)
        display_title = QLabel(tr('Monitor, avvio e interfaccia'))
        display_title.setObjectName("sectionTitle")
        display_layout.addWidget(display_title)
        backend_label = QLabel(tr("Motore degli sfondi"))
        backend_label.setObjectName("muted")
        display_layout.addWidget(backend_label)
        self.backend_choice = QComboBox()
        self.backend_choice.setAccessibleName(tr("Motore degli sfondi"))
        backend_label.setBuddy(self.backend_choice)
        if is_linux():
            self.backend_choice.addItem("swaybg (Wayland)", "swaybg")
            self.backend_choice.addItem("awww (Wayland)", "awww")
            self.backend_choice.addItem("KDE Plasma", "plasma")
            self.backend_choice.addItem("GNOME", "gnome")
            self.backend_choice.addItem("Xfce (X11)", "xfce")
        else:
            self.backend_choice.addItem(tr("Windows nativo (immagini statiche)"), "native")
            self.backend_choice.addItem(tr("Wallpaper Engine (opzionale)"), "wallpaper_engine")
            self.backend_choice.addItem(tr("Lively Wallpaper (sperimentale)"), "lively")
        self.backend_choice.setCurrentIndex(self.backend_choice.findData(self.config["wallpaper_backend"]))
        display_layout.addWidget(self.backend_choice)
        monitor_label = QLabel(tr("Monitor da gestire"))
        monitor_label.setObjectName("muted")
        display_layout.addWidget(monitor_label)
        monitor_row = QHBoxLayout()
        self.monitor_choice = QComboBox()
        self.monitor_choice.setAccessibleName(tr("Monitor da gestire"))
        monitor_label.setBuddy(self.monitor_choice)
        monitor_row.addWidget(self.monitor_choice, 1)
        self.monitor_apply = QPushButton(tr('Applica'))
        self.monitor_apply.setAccessibleName(tr("Applica motore e monitor"))
        self.monitor_apply.clicked.connect(self.apply_monitor)
        monitor_row.addWidget(self.monitor_apply)
        display_layout.addLayout(monitor_row)
        self.monitor_hint = QLabel("")
        self.monitor_hint.setWordWrap(True)
        self.monitor_hint.setObjectName("muted")
        display_layout.addWidget(self.monitor_hint)
        self.backend_choice.currentIndexChanged.connect(self.refresh_monitor_choices)
        self.monitor_choice.currentIndexChanged.connect(self.update_monitor_apply)
        self.refresh_monitor_choices()
        display_layout.addWidget(self.startup_check)
        dependencies = None
        if is_linux():
            dependencies = QPushButton(tr("Compatibilità e dipendenze"))
            dependencies.clicked.connect(self.open_dependency_help)
            display_layout.addWidget(dependencies)
        self.animations_check = QCheckBox(tr('Abilita animazioni dell’interfaccia'))
        self.animations_check.setChecked(self.config["ui_animations"])
        self.animations_check.setToolTip(tr('Transizioni brevi solo quando la finestra è visibile.'))
        display_layout.addWidget(self.animations_check)
        settings_sections.addWidget(display)

        libraries = QFrame()
        libraries.setObjectName("card")
        library_layout = QVBoxLayout(libraries)
        library_layout.setContentsMargins(14, 14, 14, 14)
        title = QLabel(tr("Gestione librerie"))
        title.setObjectName("sectionTitle")
        library_layout.addWidget(title)
        hint = QLabel(tr("Rilevamento locale dei giochi installati. Per i launcher non Steam aggiungi la cartella dei metadati, non quella dei giochi.") if is_linux() else
                      tr("Rilevamento locale dei giochi installati. Aggiungi cartelle se un gioco non compare."))
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        library_layout.addWidget(hint)
        self.library_settings = {}
        library_tab_order = []
        self.library_store_choice = QComboBox()
        self.library_store_choice.setAccessibleName(tr("Gestione librerie"))
        self.library_stack = QStackedWidget()
        library_layout.addWidget(self.library_store_choice)
        library_layout.addWidget(self.library_stack)
        for store, name in available_stores(is_linux()).items():
            self.library_store_choice.addItem(name, store)
            panel = QWidget()
            layout = QVBoxLayout(panel)
            layout.setContentsMargins(0, 0, 0, 0)
            automatic = QCheckBox(tr("Rilevamento automatico"))
            layout.addWidget(automatic)
            folders = QListWidget()
            folders.setAccessibleName(tr("Cartelle aggiuntive per {v0}", v0=name))
            folders.setMaximumHeight(100)
            folders.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            layout.addWidget(folders)
            actions = QHBoxLayout()
            add = QPushButton(tr("Aggiungi cartella"))
            remove = QPushButton(tr("Rimuovi cartella"))
            add.clicked.connect(lambda checked=False, store=store: self.add_library_folder(store))
            remove.clicked.connect(lambda checked=False, folders=folders:
                                   folders.takeItem(folders.currentRow()) if folders.currentRow() >= 0 else None)
            actions.addWidget(add)
            actions.addWidget(remove)
            layout.addLayout(actions)
            self.library_stack.addWidget(panel)
            self.library_settings[store] = (automatic, folders)
            library_tab_order.extend((automatic, folders, add, remove))

        self.library_store_choice.addItem(tr("Giochi indipendenti"), "manual")
        manual = QWidget()
        manual_layout = QVBoxLayout(manual)
        manual_layout.setContentsMargins(0, 0, 0, 0)
        manual_hint = QLabel(tr("Seleziona l’eseguibile del gioco; non verrà avviato da GameWallpaper."))
        manual_hint.setWordWrap(True)
        manual_layout.addWidget(manual_hint)
        self.manual_game_list = QListWidget()
        self.manual_game_list.setAccessibleName(tr("Giochi indipendenti"))
        self.manual_game_list.setMaximumHeight(100)
        manual_layout.addWidget(self.manual_game_list)
        actions = QHBoxLayout()
        add = QPushButton(tr("Aggiungi gioco"))
        remove = QPushButton(tr("Rimuovi gioco"))
        add.clicked.connect(self.add_manual_game)
        remove.clicked.connect(lambda: self.manual_game_list.takeItem(self.manual_game_list.currentRow())
                               if self.manual_game_list.currentRow() >= 0 else None)
        actions.addWidget(add)
        actions.addWidget(remove)
        manual_layout.addLayout(actions)
        self.library_stack.addWidget(manual)
        library_tab_order.extend((self.manual_game_list, add, remove))
        self.library_store_choice.currentIndexChanged.connect(self.library_stack.setCurrentIndex)
        self.library_apply = QPushButton(tr("Salva e aggiorna librerie"))
        self.library_apply.clicked.connect(self.apply_library_settings)
        library_layout.addWidget(self.library_apply)
        self.library_status = QLabel("")
        self.library_status.setWordWrap(True)
        self.library_status.setObjectName("muted")
        library_layout.addWidget(self.library_status)
        self.populate_library_settings()
        settings_sections.addWidget(libraries)

        diagnostics = QFrame()
        diagnostics.setObjectName("card")
        diagnostics_layout = QVBoxLayout(diagnostics)
        diagnostics_layout.setContentsMargins(14, 14, 14, 14)
        diagnostics_title = QLabel(tr('Diagnostica'))
        diagnostics_title.setObjectName("sectionTitle")
        diagnostics_layout.addWidget(diagnostics_title)
        self.logs_button = QPushButton(tr('Apri registro attività'))
        diagnostics_layout.addWidget(self.logs_button)
        settings_sections.addWidget(diagnostics)
        self.support_panel = SupportPanel(settings_content)
        settings_sections.addWidget(self.support_panel)
        settings_sections.addStretch()
        settings_scroll.setWidget(settings_content)
        self.settings_fade = WidgetFade(settings_content, duration=180, start_opacity=0.70)
        settings_layout.addWidget(settings_scroll, 1)
        close_settings = QPushButton(tr('Chiudi'))
        close_settings.clicked.connect(self.settings_dialog.accept)
        settings_layout.addWidget(close_settings)
        controls_layout.addStretch()
        controls_scroll.setWidget(controls)
        detail.addWidget(controls_scroll, 2)
        main.addLayout(detail, 1)
        body.addLayout(main, 3)
        self._responsive_header = header
        self._responsive_header_actions = header_actions
        self._responsive_library = library
        self._responsive_detail = detail
        self._responsive_controls = controls_scroll
        self._responsive_body = body
        self.main_scroll.setWidget(central)
        self.update_responsive_layout(self.width())

        # Define the focus order after all widgets have been parented.
        # The responsive layout changes orientation, not the reading order.
        main_tab_order = (
            self.setup_button, self.settings_button, self.game_search,
            self.store_filter, self.refresh_libraries_button, self.game_list,
            self.chatgpt_button, self.gemini_button, self.artwork_button,
            self.import_cover_button, self.select_button, self.workshop_button,
            self.repair_button, self.undo_button, self.remove_button,
            self.artwork_cancel,
        )
        settings_tab_order = (
            self.language_choice, self.auto_artwork, self.fit_mode,
            self.resolution_choice, self.backend_choice, self.monitor_choice,
            self.monitor_apply, self.startup_check,
            *((dependencies,) if dependencies is not None else ()),
            self.animations_check, self.library_store_choice, *library_tab_order,
            self.library_apply, self.logs_button,
            *self.support_panel.buttons.values(), close_settings,
        )
        for order in (main_tab_order, settings_tab_order):
            for first, second in zip(order, order[1:]):
                QWidget.setTabOrder(first, second)

    def focus_game_search(self):
        self.game_search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.game_search.selectAll()

    def populate_library_settings(self):
        for store, (automatic, folders) in self.library_settings.items():
            settings = self.config["game_libraries"][store]
            automatic.setChecked(settings["auto_detect"])
            folders.clear()
            for path in settings["additional_paths"]:
                folders.addItem(path)
        self.manual_game_list.clear()
        for game in self.config["manual_games"]:
            self.append_manual_game(game)

    def append_manual_game(self, game):
        item = QListWidgetItem(game["name"])
        item.setData(Qt.ItemDataRole.UserRole, game)
        item.setToolTip(game["executable"])
        self.manual_game_list.addItem(item)

    def manual_games_from_ui(self):
        return [self.manual_game_list.item(i).data(Qt.ItemDataRole.UserRole)
                for i in range(self.manual_game_list.count())]

    def add_manual_game(self):
        raw, _ = QFileDialog.getOpenFileName(self.settings_dialog, tr("Seleziona eseguibile del gioco"),
                                             "", tr("Tutti i file (*)") if is_linux() else tr("Eseguibili Windows (*.exe)"))
        if not raw:
            return
        try:
            path = Path(raw).resolve(strict=True)
            if not executable_path_allowed(path, "linux" if is_linux() else "win32", existing=True):
                return
        except (OSError, ValueError, RuntimeError):
            return
        name, accepted = QInputDialog.getText(self.settings_dialog, tr("Aggiungi gioco"),
                                              tr("Nome del gioco"), text=path.stem)
        if not accepted:
            return
        current = self.manual_games_from_ui()
        games = normalize_manual_games(current + [{"name": name, "executable": str(path)}])
        if len(games) > len(current):
            self.append_manual_game(games[-1])
        else:
            self.library_status.setText(tr("Gioco già presente, nome non valido o limite raggiunto."))

    def add_library_folder(self, store):
        automatic, folders = self.library_settings[store]
        raw = QFileDialog.getExistingDirectory(self.settings_dialog, tr("Seleziona cartella della libreria"))
        if not raw:
            return
        try:
            path = Path(raw).resolve(strict=True)
        except (OSError, ValueError, RuntimeError):
            return
        existing = [folders.item(i).text() for i in range(folders.count())]
        paths = normalize_library_settings({store: {
            "additional_paths": existing + [str(path)]}})[store]["additional_paths"]
        if len(paths) > len(existing):
            folders.addItem(str(path))
        elif str(path) not in existing:
            self.library_status.setText(tr("Cartella non valida o limite raggiunto."))

    def apply_library_settings(self):
        settings = normalize_library_settings({
            **self.config["game_libraries"],
            **{store: {"auto_detect": automatic.isChecked(),
                    "additional_paths": [folders.item(i).text() for i in range(folders.count())]}
            for store, (automatic, folders) in self.library_settings.items()}
        })
        self.refresh_libraries(settings=settings, manual=normalize_manual_games(self.manual_games_from_ui()))

    def refresh_libraries(self, checked=False, *, settings=None, manual=None):
        """Swap the discovery snapshot, not the ongoing wallpaper session."""
        if self.artwork_worker is not None or self.repair_dialog_active or self.web_dialog_active:
            self.library_status.setText(tr("Attendi il completamento dell’operazione in corso."))
            return
        chosen = self.config["game_libraries"] if settings is None else settings
        chosen_manual = self.config["manual_games"] if manual is None else manual
        detector = GameDetector(preferences=chosen, manual_games=chosen_manual)
        if (settings is not None or manual is not None) and not self.write_config({
                **self.config, "game_libraries": chosen, "manual_games": chosen_manual}):
            self.library_status.setText(tr("Impossibile salvare le impostazioni delle librerie."))
            return
        self.detector = detector
        self.session.detector = detector
        self.load_games(refresh=True)

    def load_games(self, refresh=False):
        selected = str(self.selected_game["appid"]) if self.selected_game else None
        icons = {appid: item.icon() for appid, item in getattr(self, "game_items", {}).items()}
        previous_block = self.game_list.blockSignals(True)
        try:
            self.game_list.clear()
            self.game_list.setIconSize(QSize(36, 54))
            self.game_items = {}
            games = sorted(self.detector.games, key=lambda game: game["name"].casefold())
            for game in games:
                appid = str(game["appid"])
                item = QListWidgetItem(game["name"])
                item.setData(Qt.ItemDataRole.UserRole, game)
                self.game_list.addItem(item)
                self.game_items[appid] = item
                if appid in icons and not icons[appid].isNull():
                    item.setIcon(icons[appid])
                else:
                    item.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon))
                self.update_game_item(appid)
            self.filter_games(self.game_search.text())
            if refresh:
                item = self.game_items.get(selected)
                if item is not None and not item.isHidden():
                    self.game_list.setCurrentItem(item)
                else:
                    self.game_list.setCurrentRow(-1)
        finally:
            self.game_list.blockSignals(previous_block)
        if refresh:
            self.on_game_selected(self.game_list.currentItem(), None)
        self.update_library_counts()
        self.start_cover_download()

    def update_library_counts(self):
        counts = {store: sum(g.get("store", "steam") == store for g in self.detector.games) for store in (*available_stores(is_linux()), "manual")}
        self.library_status.setText(" · ".join(
            f"{store_name({'store': store})}: {count}" for store, count in counts.items()))

    def start_cover_download(self):
        previous = self.cover_downloader
        if previous is not None:
            if previous.isRunning():
                # Do not freeze the window waiting for outstanding HTTP requests.
                self._cover_refresh_pending = True
                previous.requestInterruption()
                return
            previous.deleteLater()
        self._cover_refresh_pending = False
        self.cover_downloader = CoverDownloader(
            self.detector.games, self.detector.steam_path, self.cover_cache,
            [p / "cache" / "covers" for p in self.legacy_roots], self
        )
        self.cover_downloader.cover_ready.connect(self.update_cover)
        self.cover_downloader.icon_ready.connect(self.update_game_icon)
        self.cover_downloader.executable_icon_ready.connect(self.update_executable_icon)
        self.cover_downloader.finished.connect(self.cover_download_finished)
        self.cover_downloader.start()

    def cover_download_finished(self):
        if self._cover_refresh_pending and not self.exit_requested:
            self.start_cover_download()

    def update_game_item(self, appid):
        item = self.game_items.get(str(appid))
        if item is None:
            return
        game = item.data(Qt.ItemDataRole.UserRole)
        if str(appid) in self.config["artwork_disabled"]:
            note = tr('Automatico in pausa')
        elif has_valid_association(self.base_dir, self.config["games"].get(str(appid))):
            note = tr('✓ Sfondo associato')
        else:
            note = ""
        item.setText(game["name"] + "\n" + store_name(game) + (" · " + note if note else ""))

    def update_cover(self, appid, path):
        item = self.game_items.get(appid)
        if item is None:
            return
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        size = reader.size()
        if not size.isValid() or size.width() * size.height() > MAX_PIXELS:
            return
        reader.setScaledSize(size.scaled(QSize(84, 126), Qt.AspectRatioMode.KeepAspectRatio))
        image = reader.read()
        if not image.isNull():
            item.setIcon(QIcon(QPixmap.fromImage(image)))

    def update_executable_icon(self, appid, path):
        # QFileIconProvider uses native shell icons; keep QPixmap work on the GUI thread.
        item = self.game_items.get(str(appid))
        if item is not None and sys.platform == "win32":
            icon = QFileIconProvider().icon(QFileInfo(path))
            if not icon.isNull():
                item.setIcon(icon)

    def update_game_icon(self, appid, path):
        item = self.game_items.get(str(appid))
        if item is None:
            return
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        reader.setScaledSize(QSize(64, 64))
        image = reader.read()
        if not image.isNull():
            item.setIcon(QIcon(QPixmap.fromImage(image)))

    def monitor_games(self):
        try:
            if is_linux() and self.recovery_pending:
                status = tr("Ripristino in sospeso. Apri Compatibilità e dipendenze.")
            else:
                status = self.session.tick(self.config["games"])
                self.check_artwork_jobs()
        except LivelyPending as pending:
            status = str(pending)
        except Exception as error:
            status = tr('Errore monitoraggio: {v0}', v0=error)

        interval = max(500, int(self.config["check_interval"] * 1000))
        if not self.isVisible() and not self.session.last_running and self.artwork_worker is None:
            interval = max(5000, interval)
        if self.monitor_timer.interval() != interval:
            self.monitor_timer.setInterval(interval)

        if status != self.last_monitor_status:
            LOGGER.info("%s", status)
            self.last_monitor_status = status
        self.refresh_monitor_text()

    def closeEvent(self, event):
        if (
            self.tray_icon is not None
            and self.tray_icon.isVisible()
            and QSystemTrayIcon.isSystemTrayAvailable()
            and not self.exit_requested
        ):
            event.ignore()
            self.hide()
            if not self.tray_hint_shown:
                self.tray_icon.showMessage(
                    "GameWallpaper",
                    tr("Il monitoraggio continua in background. Usa Esci dal menu dell'icona per arrestarlo."),
                )
                self.tray_hint_shown = True
            return

        if self.artwork_worker is not None:
            self.exit_requested = True
            self.monitor_timer.stop()
            self.artwork_worker.requestInterruption()
            self.show_window()
            self.operation_panel.request_cancel(tr('Interruzione della preparazione…'))
            event.ignore()
            return

        self.monitor_timer.stop()

        try:
            self.session.restore()
        except Exception as error:
            self.exit_requested = False
            self.show_window()
            QMessageBox.critical(self, tr('Errore ripristino'), str(error))
            self.monitor_timer.start()
            event.ignore()
            return

        self._cover_refresh_pending = False
        if self.cover_downloader.isRunning():
            self.cover_downloader.requestInterruption()
            self.cover_downloader.wait()

        if self.tray_icon is not None:
            self.tray_icon.hide()

        super().closeEvent(event)
        QTimer.singleShot(0, QApplication.instance().quit)

    def on_game_selected(self, current, previous):
        if current is None:
            self.selected_game = None
            self.select_button.setEnabled(False)
            self.workshop_button.setEnabled(False)
            self.artwork_button.setEnabled(False)
            self.game_title_fade.stop()
            self.game_title.setText(tr('Seleziona un gioco'))
            self.association_status.clear()
            self.preview.clear()
            self.preview.setText(tr('Nessuno sfondo selezionato'))
            self.update_artwork_buttons()
            return

        game = current.data(Qt.ItemDataRole.UserRole)

        self.selected_game = game

        self.game_title.setText(game["name"])
        self.game_title_fade.play()

        self.select_button.setEnabled(True)
        self.workshop_button.setEnabled(True)
        self.update_wallpaper_preview()
        self.update_artwork_buttons()

    def open_workshop(self):
        if self.selected_game is None or self.config["wallpaper_backend"] != "wallpaper_engine":
            return
        dialog = WorkshopDialog(
            self.selected_game["name"], self.detector.steam_path, self, target_size=self.output_size
        )
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.selected_path:
            self.save_wallpaper(dialog.selected_path)
        dialog.deleteLater()

    def save_auto_artwork(self, enabled):
        if not self.write_config({**self.config, "auto_artwork": bool(enabled)}):
            self.artwork_status.setText(tr('Impossibile salvare la preferenza artwork.'))

    def save_fit_preferences(self, *_):
        if self.write_config({**self.config, "fit_mode": self.fit_mode.currentData()}):
            self.artwork_attempted.clear()
            self.artwork_status.setText(tr('Adattamento salvato: aggiornamento automatico al prossimo rilevamento del gioco.'))
            self.update_artwork_buttons()
        else:
            self.fit_mode.blockSignals(True)
            self.fit_mode.setCurrentIndex(self.fit_mode.findData(self.config["fit_mode"]))
            self.fit_mode.blockSignals(False)
            self.artwork_status.setText(tr('Impossibile salvare la preferenza di adattamento.'))

    @staticmethod
    def screen_resolutions():
        return [(round(screen.size().width() * screen.devicePixelRatio()),
                 round(screen.size().height() * screen.devicePixelRatio()))
                for screen in QApplication.screens()]

    def resolve_output_size(self, preferred=None):
        if size := normalize_artwork_size(preferred):
            return size
        target = None
        if self.config["wallpaper_backend"] in ("native", "lively", *LINUX_BACKENDS) and self.engine is not None:
            try:
                monitor = next((m for m in self.engine.available_monitors()
                                if m.id == self.config[BACKEND_MONITOR_KEYS[self.config["wallpaper_backend"]]]), None)
                if monitor is not None:
                    target = (monitor.width, monitor.height)
            except (OSError, ValueError, TypeError):
                pass
        return resolve_artwork_size(self.screen_resolutions(), preferred, target)

    def populate_resolution_choices(self):
        automatic = self.resolve_output_size()
        preferred = normalize_artwork_size(self.config["artwork_size"])
        options = {DEFAULT_ARTWORK_SIZE, self.output_size, automatic, *ARTWORK_PRESETS}
        options.update(size for value in self.screen_resolutions() if (size := normalize_artwork_size(value)))
        if preferred is not None:
            options.add(preferred)
        self.resolution_choice.blockSignals(True)
        self.resolution_choice.clear()
        self.resolution_choice.automatic_size = automatic
        self.resolution_choice.addItem(tr('Automatico ({v0} × {v1})', v0=automatic[0], v1=automatic[1]), None)
        for size in sorted(options):
            self.resolution_choice.addItem(f"{size[0]} × {size[1]}", list(size))
            if size == preferred:
                self.resolution_choice.setCurrentIndex(self.resolution_choice.count() - 1)
        self.resolution_choice.refresh_icons()
        self.resolution_choice.blockSignals(False)

    def update_automatic_resolution(self):
        new_size = self.resolve_output_size(self.config["artwork_size"])
        if new_size != self.output_size:
            self.output_size = new_size
            self.artwork_attempted.clear()
        self.populate_resolution_choices()

    def resolution_label(self):
        w, h = self.output_size
        backend = BACKEND_NAMES[self.config["wallpaper_backend"]]
        return f"{backend}  ·  {w} × {h}"

    def save_resolution_preferences(self, *_):
        preferred = normalize_artwork_size(self.resolution_choice.currentData())
        if self.write_config({**self.config, "artwork_size": preferred}):
            self.output_size = self.resolve_output_size(preferred)
            self.monitor_label.setText(self.resolution_label())
            self.artwork_attempted.clear()
            self.artwork_status.setText(tr('Risoluzione salvata: verrà usata alla prossima elaborazione.'))
        else:
            self.resolution_choice.blockSignals(True)
            old = normalize_artwork_size(self.config["artwork_size"])
            index = next((i for i in range(self.resolution_choice.count())
                          if normalize_artwork_size(self.resolution_choice.itemData(i)) == old), 0)
            self.resolution_choice.setCurrentIndex(index)
            self.resolution_choice.blockSignals(False)

    def start_artwork(self, game, manual=False):
        if self.artwork_worker is not None or self.repair_dialog_active or self.web_dialog_active:
            return
        appid = str(game["appid"])
        self.artwork_attempted.add(appid)
        LOGGER.info("Preparazione artwork per %s", appid)
        self.artwork_job = {
            "appid": appid, "name": game["name"], "manual": manual,
            "previous": self.config["games"].get(appid),
            "fit_mode": self.config["fit_mode"],
            "size": self.output_size, "cancelled": False,
        }
        cover = self.cover_cache / f"{appid}.jpg"
        if not cover.is_file():
            cover = next((root / "cache" / "covers" / f"{appid}.jpg"
                          for root in self.legacy_roots
                          if (root / "cache" / "covers" / f"{appid}.jpg").is_file()), cover)
        worker = ArtworkWorker(
            self.detector.steam_path, appid, self.artwork_dir, cover,
            self, fit_mode=self.config["fit_mode"], size=self.output_size,
        )
        self.artwork_worker = worker
        worker.finished.connect(self.artwork_finished)
        self.operation_panel.begin(game["name"])
        self.update_artwork_buttons()
        worker.start()

    def cancel_artwork(self):
        if self.artwork_worker is None or self.artwork_job is None:
            return
        self.artwork_job["cancelled"] = True
        self.artwork_worker.requestInterruption()
        self.operation_panel.request_cancel()

    def artwork_finished(self):
        worker, job = self.artwork_worker, self.artwork_job
        if worker is None:
            return
        self.artwork_worker = None
        self.artwork_job = None
        self.operation_panel.finish()
        path = worker.path
        worker.deleteLater()
        appid = job["appid"]
        if self.exit_requested:
            QTimer.singleShot(0, self.close)
            return
        if job["cancelled"]:
            self.artwork_attempted.add(appid)
            self.artwork_status.setText(tr('Elaborazione annullata. Sfondo precedente mantenuto.'))
        elif self.config["games"].get(appid) != job["previous"]:
            self.artwork_status.setText(tr('Sfondo cambiato nel frattempo: associazione corrente mantenuta.'))
        elif not job["manual"] and (not self.auto_artwork.isChecked() or appid in self.config["artwork_disabled"]):
            self.artwork_status.setText(tr('Preparazione completata; associazione automatica disattivata.'))
        elif job["fit_mode"] != self.config["fit_mode"] or job["size"] != self.output_size:
            self.artwork_attempted.discard(appid)
            self.artwork_status.setText(tr('Adattamento o risoluzione cambiati: rigenera con le nuove impostazioni.'))
        elif path is None:
            LOGGER.warning("Nessun artwork disponibile per %s", appid)
            self.artwork_status.setText(tr('Nessuna copertina locale utilizzabile.'))
        elif self.save_wallpaper(path, appid):
            self.artwork_status.setText(tr('Artwork adattato associato.'))
        self.update_artwork_buttons()

    def import_game_cover(self):
        if not self.selected_game or self.artwork_worker is not None:
            return
        appid = str(self.selected_game["appid"])
        if not valid_game_id(appid) or appid.isdecimal():
            return
        path, _ = QFileDialog.getOpenFileName(self, tr("Importa copertina"), "",
                                             "Images (*.jpg *.jpeg *.png *.webp)")
        if not path:
            return
        try:
            self.cover_cache.mkdir(parents=True, exist_ok=True)
            target = self.cover_cache / f"{appid}.jpg"
            # Unique temporary file: the downloader might still be reading the cache.
            temporary = self.cover_cache / f"{appid}-{secrets.token_hex(8)}.tmp"
            try:
                with Path(path).open("rb") as source:
                    data = source.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise ValueError("Oversized cover")
                temporary.write_bytes(data)
                if not valid_cover(temporary):
                    raise ValueError("Invalid cover")
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)
            self.update_cover(appid, str(target))
            self.artwork_attempted.discard(appid)
            self.artwork_status.setText(tr("Copertina importata."))
        except (OSError, ValueError):
            QMessageBox.warning(self, tr("Importa copertina"), tr("Copertina non leggibile o troppo grande."))

    def use_steam_artwork(self):
        if self.selected_game is None:
            return
        game = self.selected_game
        appid = str(game["appid"])
        if has_valid_association(self.base_dir, self.config["games"].get(appid)):
            answer = QMessageBox.question(
                self, tr('Sostituire lo sfondo?'),
                tr("Vuoi sostituire lo sfondo associato con la copertina adattata?"),
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.start_artwork(game, manual=True)

    def generate_with_web(self, provider="chatgpt"):
        if (self.selected_game is None or self.artwork_worker is not None
                or self.repair_dialog_active or self.web_dialog_active):
            return
        provider_name, _ = web_provider(provider)
        game = self.selected_game
        appid = str(game["appid"])
        previous = self.config["games"].get(appid)
        cover = next((path for path in (self.cover_cache / f"{appid}.jpg",
                      *(root / "cache" / "covers" / f"{appid}.jpg" for root in self.legacy_roots))
                      if path.is_file()), None)
        self.web_dialog_active = True
        self.update_artwork_buttons()
        dialog = None
        try:
            sources = source_candidates(self.detector.steam_path, appid, cover, size=self.output_size)
            dialog = WebWallpaperDialog(game["name"], self.output_size, sources[0] if sources else cover, self, provider=provider)
            QTimer.singleShot(0, dialog.open_chat)
            if dialog.exec() != QDialog.DialogCode.Accepted or dialog.image is None or self.exit_requested:
                return
            if self.config["games"].get(appid) != previous:
                self.artwork_status.setText(tr('Associazione cambiata: sfondo {v0} non salvato.', v0=provider_name))
                return
            # Keep externally generated files outside the automatic Steam artwork cache.
            target = self.state_dir / "wallpapers" / f"{appid}-{provider}-{secrets.token_hex(8)}.png"
            save_repaired_wallpaper(dialog.image, target)
            if self.save_wallpaper(target, appid):
                self.artwork_status.setText(tr('Sfondo {v0} associato. Puoi ripristinare quello precedente.', v0=provider_name))
            else:
                target.unlink(missing_ok=True)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, tr('Genera con {v0}', v0=provider_name), str(error))
        finally:
            if dialog is not None:
                dialog.deleteLater()
            self.web_dialog_active = False
            self.update_artwork_buttons()

    def repair_wallpaper(self):
        if self.selected_game is None or self.artwork_worker is not None or self.repair_dialog_active:
            return
        game = self.selected_game
        appid = str(game["appid"])
        previous = self.config["games"].get(appid)
        if not previous:
            return
        self.repair_dialog_active = True
        self.update_artwork_buttons()
        try:
            image = load_wallpaper(self.base_dir / previous)
            dialog = RepairDialog(image, game["name"], self)
            try:
                accepted = dialog.exec() == QDialog.DialogCode.Accepted
                if not accepted or not dialog.history or self.exit_requested:
                    return
                if self.config["games"].get(appid) != previous:
                    self.artwork_status.setText(tr('Associazione cambiata: ritocco non salvato.'))
                    return
                target = self.state_dir / "wallpapers" / f"{appid}-retouch-{secrets.token_hex(8)}.png"
                save_repaired_wallpaper(dialog.image, target)
                if self.save_wallpaper(target, appid):
                    self.artwork_status.setText(tr('Sfondo ritoccato e associato. Originale disponibile tramite Ripristina.'))
                else:
                    target.unlink(missing_ok=True)
            finally:
                dialog.deleteLater()
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, tr('Correggi sfondo'), str(error))
        finally:
            self.repair_dialog_active = False
            self.update_artwork_buttons()

    def undo_artwork(self):
        if self.selected_game is None or self.artwork_worker is not None:
            return
        appid = str(self.selected_game["appid"])
        restored = restore_previous_artwork(self.config, appid)
        if restored is None or not self.write_config(restored):
            self.artwork_status.setText(tr('Sfondo precedente non disponibile.'))
        else:
            self.artwork_status.setText(tr('Sfondo precedente ripristinato. Artwork automatico in pausa per questo gioco.'))
            self.update_game_item(appid)
            self.update_wallpaper_preview()
        self.update_artwork_buttons()

    @staticmethod
    def linux_screens():
        screens = {}
        for screen in QApplication.screens():
            geometry = screen.geometry()
            scale = screen.devicePixelRatio()
            screens[screen.name()] = Monitor(screen.name(), geometry.x(), geometry.y(),
                                             round(geometry.width() * scale),
                                             round(geometry.height() * scale))
        return screens

    @staticmethod
    def linux_logical_screens():
        result = {}
        for screen in QApplication.screens():
            g = screen.geometry()
            result[screen.name()] = (g.x(), g.y(), g.width(), g.height())
        return result

    def create_backend(self, kind, monitor=None):
        if is_linux():
            if kind not in linux_desktop_backends(QApplication.platformName()):
                raise OSError(tr("Motore non compatibile con la sessione desktop Linux."))
            selected = self.config[BACKEND_MONITOR_KEYS[kind]] if monitor is None else monitor
            if kind == "swaybg":
                return SwaybgWallpaper(selected, screens=self.linux_screens)
            if kind == "awww":
                return AwwwWallpaper(selected, self.state_dir, screens=self.linux_screens)
            if kind == "plasma":
                return PlasmaWallpaper(selected, self.state_dir, screens=self.linux_screens,
                                       logical_screens=self.linux_logical_screens)
            native = {"gnome": GnomeWallpaper, "xfce": XfceWallpaper}[kind]
            return native(selected, self.state_dir, screens=self.linux_screens)
        if kind == "native":
            return WindowsWallpaper(self.config["native_monitor"] if monitor is None else monitor,
                                    self.state_dir)
        if kind == "lively":
            return LivelyWallpaper(self.config["lively_monitor"] if monitor is None else monitor, self.state_dir)
        if kind == "wallpaper_engine":
            return WallpaperEngine(
                monitor=self.config["monitor"] if monitor is None else monitor,
                steam_path=self.detector.steam_path,
                additional_paths=self.config["game_libraries"]["steam"]["additional_paths"],
            )
        raise ValueError(tr("Motore degli sfondi non valido."))

    def refresh_monitor_choices(self, *_):
        kind = self.backend_choice.currentData()
        key = BACKEND_MONITOR_KEYS[kind]
        selected = self.config[key]
        options = []
        unavailable = False
        try:
            engine = self.create_backend(kind)
            if kind in ("native", "lively", *LINUX_BACKENDS):
                options = [(m.id, tr("Schermo {v0} × {v1} · ({v2}, {v3})",
                                    v0=m.width, v1=m.height, v2=m.x, v3=m.y))
                           for m in engine.available_monitors()]
                if kind in LINUX_BACKENDS:
                    options = [(value, f"{label} · {value}") for value, label in options]
            else:
                options = [(index, tr("Monitor {v0}", v0=index)) for index in engine.available_monitors()]
        except (OSError, ValueError, KeyError, TypeError) as error:
            LOGGER.info("Wallpaper backend monitor list unavailable: %s", type(error).__name__)
            unavailable = True
        self.available_monitor_ids = {value for value, _ in options}
        self.monitor_choice.blockSignals(True)
        self.monitor_choice.clear()
        self.monitor_choice.addItem(tr("Seleziona un monitor"), None)
        for value, label in options:
            self.monitor_choice.addItem(label, value)
        if selected is not None and selected not in self.available_monitor_ids:
            self.monitor_choice.addItem(tr("Monitor salvato non disponibile"), selected)
        idx = self.monitor_choice.findData(selected) if selected is not None else 0
        self.monitor_choice.setCurrentIndex(max(0, idx))
        self.monitor_choice.blockSignals(False)
        if kind == "swaybg":
            hint = tr("swaybg crea uno sfondo temporaneo sul monitor selezionato. Il desktop originale rimane invariato. Esegui prima il test di compatibilità Wayland.")
        elif kind == "awww":
            hint = tr("awww deve essere già in esecuzione su Wayland con uno sfondo statico indipendente. Non viene avviato da GameWallpaper.")
        elif kind == "gnome":
            hint = tr("GNOME supporta lo sfondo nativo solo con un monitor collegato.")
        elif kind in ("plasma", "xfce"):
            hint = tr("Il supporto nativo Linux è sperimentale. Verifica il ripristino dello sfondo alla chiusura del gioco.")
        elif kind == "lively":
            hint = tr("Avvia Lively (installer), chiudi Wallpaper Engine e assegna uno sfondo indipendente al monitor.")
        elif unavailable:
            hint = tr("Motore degli sfondi non disponibile. Installa Wallpaper Engine o scegli Windows nativo.")
        elif kind == "native":
            hint = tr("Scegli lo schermo in base a risoluzione e posizione. Usa uno sfondo Windows statico e chiudi Wallpaper Engine.")
        else:
            hint = tr('Gli indici Wallpaper Engine possono essere diversi da quelli di Windows.')
        self.monitor_hint.setText(hint)
        self.update_monitor_apply()

    def update_monitor_apply(self, *_):
        self.monitor_apply.setEnabled(not self.recovery_pending and self.monitor_choice.currentData() in self.available_monitor_ids)

    def apply_monitor(self):
        kind = self.backend_choice.currentData()
        monitor = self.monitor_choice.currentData()
        key = BACKEND_MONITOR_KEYS[kind]
        if monitor is None or monitor not in self.available_monitor_ids:
            return
        if kind == self.config["wallpaper_backend"] and monitor == self.config[key] and self.engine is not None:
            return
        answer = QMessageBox.question(self, tr("Cambiare motore o monitor?"),
            tr("Ripristinare lo sfondo precedente e gestire solo il monitor selezionato?"))
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.commit_wallpaper_target(kind, monitor)

    def commit_wallpaper_target(self, kind, monitor, *, ready_only=False):
        key = BACKEND_MONITOR_KEYS[kind]
        if is_linux() and self.recovery_pending:
            self.open_dependency_help()
            return False
        try:
            engine = self.create_backend(kind, monitor)
            # Recheck at confirmation, without changing desktop state.
            monitors = engine.setup_monitors() if ready_only else engine.available_monitors()
            if monitor not in monitor_ids(monitors):
                raise OSError(tr("Seleziona un monitor Linux collegato nelle impostazioni.") if is_linux() else tr("Seleziona un monitor Windows collegato nelle impostazioni."))
            self.session.restore()
        except Exception as error:
            LOGGER.warning("Wallpaper backend switch cancelled: %s", type(error).__name__)
            QMessageBox.warning(self, tr("Cambio monitor"), str(error))
            return False
        if not self.write_config({**self.config, "wallpaper_backend": kind, key: monitor}):
            self.artwork_status.setText(tr("Impossibile salvare il monitor."))
            return False
        self.engine = engine
        self.session.engine = engine
        self.update_automatic_resolution()
        self.monitor_label.setText(self.resolution_label())
        self.update_artwork_buttons()
        self.artwork_status.setText(tr("Motore e monitor salvati."))
        LOGGER.info("Wallpaper backend changed: %s", kind)
        return True

    def open_dependency_help(self):
        if not is_linux():
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("Compatibilità e dipendenze"))
        dialog.setMinimumWidth(440)
        layout = QVBoxLayout(dialog)
        if self.recovery_pending:
            warning = QLabel(tr("Ripristino in sospeso. Apri Compatibilità e dipendenze.") +
                             " · " + ", ".join(BACKEND_NAMES[kind] for kind in self.recovery_pending))
            warning.setWordWrap(True)
            layout.addWidget(warning)
            retry = QPushButton(tr("Riprova il ripristino"))
            def retry_recovery():
                self.recovery_pending = recover_pending(self.state_dir, self.create_backend)
                self.refresh_monitor_choices()
                if not self.recovery_pending:
                    dialog.accept()
                else:
                    QMessageBox.information(dialog, "GameWallpaper",
                        tr("Ripristino non ancora possibile. Verifica lo sfondo e il monitor originali."))
            retry.clicked.connect(retry_recovery)
            layout.addWidget(retry)
            folder = QPushButton(tr("Apri cartella di recupero"))
            folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.state_dir))))
            layout.addWidget(folder)
        compatible = linux_desktop_backends(QApplication.platformName())
        if not compatible:
            label = QLabel(tr("Motore non compatibile con la sessione desktop Linux."))
            label.setWordWrap(True)
            layout.addWidget(label)
        for kind in compatible:
            missing = missing_commands(kind)
            label = QLabel(BACKEND_NAMES[kind] + " — " + (
                tr("Comandi mancanti: {v0}", v0=" / ".join(missing)) if missing else
                tr("Comandi disponibili; verifica il motore e lo sfondo originale.")))
            label.setWordWrap(True)
            layout.addWidget(label)
            command = install_suggestion(kind, QApplication.platformName())
            if command:
                command_label = QLabel(command)
                command_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                layout.addWidget(command_label)
                copy = QPushButton(tr("Copia comando"))
                copy.clicked.connect(lambda _, cmd=command: QApplication.clipboard().setText(cmd))
                layout.addWidget(copy)
        close = QPushButton(tr("Chiudi"))
        close.clicked.connect(dialog.accept)
        layout.addWidget(close)
        explanation = QLabel(tr("Installa i componenti mancanti con il gestore pacchetti della tua distribuzione. GameWallpaper non esegue questi comandi."))
        explanation.setWordWrap(True)
        layout.addWidget(explanation)
        dialog.exec()
        self.refresh_monitor_choices()

    def save_startup(self, enabled):
        read = linux_startup.is_startup_enabled if is_linux() else is_startup_enabled
        write = linux_startup.set_startup_enabled if is_linux() else set_startup_enabled
        try:
            write(enabled, sys.executable, self.base_dir / "launcher.py", frozen=getattr(sys, "frozen", False))
            self.artwork_status.setText(
                (tr("Avvio automatico all’accesso attivato.") if is_linux() else
                 tr('Avvio automatico con Windows attivato.')) if enabled else tr('Avvio automatico disattivato.')
            )
        except (OSError, ImportError, ValueError):
            self.startup_check.blockSignals(True)
            try:
                self.startup_check.setChecked(read())
            except (OSError, ImportError, ValueError):
                self.startup_check.setChecked(False)
            finally:
                self.startup_check.blockSignals(False)
            self.artwork_status.setText(tr("Impossibile modificare l'avvio automatico."))

    def filter_games(self, query):
        query = query.strip().casefold()
        for row in range(self.game_list.count()):
            item = self.game_list.item(row)
            game = item.data(Qt.ItemDataRole.UserRole)
            chosen = self.store_filter.currentData()
            item.setHidden((chosen is not None and chosen != game.get("store", "steam"))
                           or query not in (game["name"] + " " + store_name(game)).casefold())
        visible = sum(not self.game_list.item(row).isHidden() for row in range(self.game_list.count()))
        self.library_count.setText(tr('{v0} giochi', v0=visible))
        current = self.game_list.currentItem()
        if current is not None and current.isHidden():
            self.game_list.setCurrentRow(-1)

    def update_artwork_buttons(self):
        appid = str(self.selected_game["appid"]) if self.selected_game else ""
        paused = appid in self.config["artwork_disabled"]
        idle = (self.artwork_worker is None and not self.repair_dialog_active
                and not self.web_dialog_active)
        self.refresh_libraries_button.setEnabled(idle)
        self.library_apply.setEnabled(idle)
        self.artwork_button.setEnabled(bool(appid) and idle)
        self.import_cover_button.setEnabled(bool(appid) and idle and not appid.isdecimal())
        self.select_button.setEnabled(bool(appid) and idle)
        workshop_available = self.config["wallpaper_backend"] == "wallpaper_engine" and self.engine is not None
        self.workshop_button.setEnabled(bool(appid) and idle and workshop_available)
        self.workshop_button.setToolTip("" if workshop_available else tr("Il Workshop richiede Wallpaper Engine."))
        self.chatgpt_button.setEnabled(bool(appid) and idle)
        self.gemini_button.setEnabled(bool(appid) and idle)
        current = self.config["games"].get(appid)
        self.repair_button.setEnabled(bool(current) and idle and can_repair(self.base_dir / current))
        previous = self.config.get("previous_artwork", {}).get(appid)
        self.undo_button.setEnabled(bool(previous) and idle and Path(previous).is_file())
        self.remove_button.setText(tr('Riattiva automatico') if paused else tr('Rimuovi associazione'))
        self.remove_button.setEnabled(bool(appid) and idle and (paused or appid in self.config["games"]))

    def check_artwork_jobs(self):
        running = self.session.last_running
        active = {str(game["appid"]) for game in running}
        self.artwork_attempted.intersection_update(active)
        if self.artwork_worker is not None or self.repair_dialog_active or self.web_dialog_active or not self.auto_artwork.isChecked():
            return
        for game in running:
            appid = str(game["appid"])
            if appid in self.artwork_attempted or appid in self.config["artwork_disabled"]:
                continue
            if not needs_artwork(self.base_dir, self.artwork_dir, appid,
                                 self.config["games"].get(appid), self.config["fit_mode"], self.output_size):
                continue
            self.start_artwork(game)
            return


def verify_loaded_qt_replacements(platform):
    """The CI probe checks the actual loaded disposable DLLs, not just filenames."""
    import ctypes
    from ctypes import wintypes

    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        raise RuntimeError("Qt replacement probe requires a frozen Windows application")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    get_handle = kernel.GetModuleHandleW
    get_handle.argtypes = [wintypes.LPCWSTR]
    get_handle.restype = wintypes.HMODULE
    get_path = kernel.GetModuleFileNameW
    get_path.argtypes = [wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    get_path.restype = wintypes.DWORD
    internal = (Path(sys.executable).parent / "_internal").resolve()
    marker = b"\nGameWallpaper Qt replacement probe v1\n"
    names = ("Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll", "Qt6Network.dll",
             "QtCore.pyd", "QtGui.pyd", "QtWidgets.pyd", "QtNetwork.pyd",
             "pyside6.abi3.dll", "shiboken6.abi3.dll",
             "qwindows.dll" if platform == "windows" else "qoffscreen.dll")
    for name in names:
        handle = get_handle(name)
        if not handle:
            raise RuntimeError(f"Qt probe could not find loaded module: {name}")
        buffer = ctypes.create_unicode_buffer(32768)
        length = get_path(handle, buffer, len(buffer))
        if not 0 < length < len(buffer):
            raise RuntimeError(f"Qt probe could not read module path: {name}")
        path = Path(buffer.value).resolve()
        if not path.is_relative_to(internal):
            raise RuntimeError(f"Qt probe loaded an external module: {name}")
        with path.open("rb") as stream:
            stream.seek(-len(marker), 2)
            if stream.read() != marker:
                raise RuntimeError(f"Qt probe loaded a file without the marker: {name}")


def verify_loaded_external_msvc_runtime():
    """Check that the frozen process actually uses system-installed runtimes."""
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    get_handle = kernel.GetModuleHandleW
    get_handle.argtypes = [wintypes.LPCWSTR]
    get_handle.restype = wintypes.HMODULE
    get_path = kernel.GetModuleFileNameW
    get_path.argtypes = [wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    get_path.restype = wintypes.DWORD
    system_directory = kernel.GetSystemDirectoryW
    system_directory.argtypes = [wintypes.LPWSTR, wintypes.UINT]
    system_directory.restype = wintypes.UINT
    buffer = ctypes.create_unicode_buffer(32768)
    length = system_directory(buffer, len(buffer))
    if not 0 < length < len(buffer):
        raise RuntimeError("Cannot locate Windows system directory")
    system = Path(buffer.value).resolve()
    required = ("msvcp140.dll", "vcruntime140.dll", "ucrtbase.dll")
    for name in (*required, "msvcp140_1.dll", "msvcp140_2.dll", "vcruntime140_1.dll"):
        handle = get_handle(name)
        if not handle:
            if name in required:
                raise RuntimeError(f"Expected loaded Microsoft runtime: {name}")
            continue
        length = get_path(handle, buffer, len(buffer))
        if not 0 < length < len(buffer) or Path(buffer.value).resolve().parent != system:
            raise RuntimeError(f"Microsoft runtime not loaded from system directory: {name}")


def packaged_smoke_test():
    """Run a local Qt/image/translation check without Steam or persistent state."""
    import os
    from PIL import Image, ImageQt
    import cv2
    import numpy as np
    from PySide6.QtNetwork import QNetworkAccessManager
    from PySide6.QtCore import QLibraryInfo
    os.environ["QT_QPA_PLATFORM"] = (os.environ.get("QT_QPA_PLATFORM", "offscreen")
                                        if os.environ.get("GAMEWALLPAPER_VERIFY_QT_SUBSTITUTION") == "1"
                                        else "offscreen")
    app = QApplication([sys.argv[0]])
    apply_language("en")
    widget = QWidget()
    label = QLabel("GameWallpaper", widget)
    pixmap = QPixmap.fromImage(ImageQt.ImageQt(Image.new("RGB", (16, 16))))
    assert not pixmap.isNull()
    label.setPixmap(pixmap)
    network = QNetworkAccessManager()
    assert network is not None
    if (getattr(sys, "frozen", False) and
            (Path(sys.executable).parent / "NATIVE_QT_TLS.json").is_file()):
        import ssl
        from PySide6.QtNetwork import QSslSocket
        assert QSslSocket.supportsSsl()
        assert QSslSocket.activeBackend().lower() == "schannel"
        assert "openssl" not in {name.lower() for name in QSslSocket.availableBackends()}
        assert ssl.OPENSSL_VERSION.startswith("OpenSSL 3.5.10 ")
        assert ssl.create_default_context().verify_mode == ssl.CERT_REQUIRED
    data = np.zeros((8, 8, 3), dtype=np.uint8)
    mask = np.zeros((8, 8), dtype=np.uint8)
    assert cv2.inpaint(data, mask, 3, cv2.INPAINT_TELEA).shape == data.shape
    assert Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath)).is_dir()
    widget.show()
    app.processEvents()
    if os.environ.get("GAMEWALLPAPER_VERIFY_QT_SUBSTITUTION") == "1":
        verify_loaded_qt_replacements(app.platformName())
    if (getattr(sys, "frozen", False) and
            (Path(sys.executable).parent / "EXTERNAL_MSVC_RUNTIME.json").is_file()):
        assert np.allclose(np.fft.fft([1.0, 0.0]), [1.0, 1.0])
        verify_loaded_external_msvc_runtime()
    widget.close()
    return 0


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--swaybg-child" and is_linux():
        from swaybg_child import main as renderer_main
        return renderer_main(sys.argv[2:])
    if "--smoke-test" in sys.argv:
        return packaged_smoke_test()
    minimized = "--minimized" in sys.argv
    app = QApplication([sys.argv[0]])
    apply_language("system")
    # The lock lives outside the repository and stays held through wallpaper restore.
    state_dir = state_directory()
    try:
        state_dir.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(state_dir / "launcher.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            if not minimized:
                QMessageBox.information(None, "GameWallpaper",
                    tr("GameWallpaper è già aperto o il lock non è disponibile. Controlla l'icona accanto all'orologio."))
            return 0
    except OSError as error:
        QMessageBox.critical(None, "GameWallpaper", tr('Impossibile inizializzare il programma: {v0}', v0=error))
        return 1
    try:
        setup_logging(state_dir)
        LOGGER.info("Avvio GameWallpaper 1.1.0-beta.1")
        window = Launcher()
        if not minimized or window.tray_icon is None or window.recovery_pending:
            window.show()
            if not minimized or window.recovery_pending:
                QTimer.singleShot(0, window.show_setup_if_needed)
        return app.exec()
    except Exception as error:
        LOGGER.warning("Avvio non riuscito: %s", type(error).__name__)
        QMessageBox.critical(None, "GameWallpaper", tr('Errore di avvio: {v0}', v0=error))
        return 1
    finally:
        LOGGER.info("Chiusura GameWallpaper")
        lock.unlock()


if __name__ == "__main__":
    sys.exit(main())
