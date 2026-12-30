"""Explicit browser handoff and review of locally downloaded wallpaper candidates."""
from i18n import tr, error_text, render
from pathlib import Path

from PIL import Image, ImageQt
from PySide6.QtCore import QMimeData, QSize, QStandardPaths, QTimer, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QDrag, QImage, QImageReader, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)
from qt_i18n import QDialog, QLabel, QPushButton

from chatgpt_web import (DownloadTracker, IMAGE_SUFFIXES, MAX_BYTES, MAX_PIXELS,
                         fit_candidate, load_candidate, wallpaper_prompt, web_provider)


class CoverDragLabel(QLabel):
    """The original cover can be dragged as a local file, not a rescaled preview."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(72, 96)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet("background: #111820; border-radius: 6px;")
        self.setToolTip(tr('Trascina la copertina nella chat per allegare il file originale.'))
        self.path = None
        self.press_pos = None

    def set_cover(self, path):
        self.path = None
        self.clear()
        try:
            available = bool(path and path.is_file() and path.stat().st_size <= MAX_BYTES)
        except OSError:
            available = False
        if available:
            reader = QImageReader(str(path))
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid() and size.width() * size.height() <= MAX_PIXELS:
                reader.setScaledSize(size.scaled(QSize(72, 96), Qt.AspectRatioMode.KeepAspectRatio))
                image = reader.read()
                if not image.isNull():
                    self.path = path
                    self.setPixmap(QPixmap.fromImage(image).scaled(
                        self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation))
        if self.path is None:
            self.setText("—")
        self.setCursor(Qt.CursorShape.OpenHandCursor if self.path else Qt.CursorShape.ArrowCursor)

    def drag_mime(self):
        if not self.path or not self.path.is_file():
            return None
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(self.path))])
        return mime

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.press_pos = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.press_pos = None
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        if (self.press_pos is None or not event.buttons() & Qt.MouseButton.LeftButton
                or (event.position().toPoint() - self.press_pos).manhattanLength()
                < QApplication.startDragDistance()):
            return
        self.press_pos = None
        mime = self.drag_mime()
        if mime is None:
            return
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(self.pixmap())
        drag.exec(Qt.DropAction.CopyAction)


class WebWallpaperDialog(QDialog):
    _retranslate_on_language_change = True

    def __init__(self, game_name, size, cover, parent=None, downloads=None, provider="chatgpt"):
        super().__init__(parent)
        self.provider_name, self.provider_url = web_provider(provider)
        self.setWindowTitle(tr('Genera con {v0} — {v1}', v0=self.provider_name, v1=game_name))
        self.setAcceptDrops(True)
        self.resize(840, 620)
        self.game_name = game_name
        self.size_target = size
        self.cover = Path(cover).resolve() if cover else None
        self.prompt = wallpaper_prompt(game_name, size)
        self.image = None
        self.downloads = Path(downloads or QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation) or Path.home() / "Downloads")
        self.tracker = DownloadTracker(self.downloads)
        self.candidates = []
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.scan_downloads)

        layout = QHBoxLayout(self)
        controls = QVBoxLayout()
        layout.addLayout(controls, 1)
        title = QLabel(tr('Genera con {v0}', v0=self.provider_name))
        title.setObjectName("sectionTitle")
        controls.addWidget(title)
        instructions = QLabel(
            tr('1. Incolla il prompt nella chat, senza inviarlo.\n2. Trascina la copertina nella chat oppure copiala e incollala. Invia.\n3. Scarica il risultato: apparirà nella lista qui sotto.')
        )
        instructions.setWordWrap(True)
        controls.addWidget(instructions)

        self.open_button = QPushButton(tr('Apri {v0} e copia prompt', v0=self.provider_name))
        self.open_button.setObjectName("primaryButton")
        self.open_button.clicked.connect(self.open_chat)
        controls.addWidget(self.open_button)
        self.copy_prompt_button = QPushButton(tr('Copia prompt'))
        self.copy_prompt_button.clicked.connect(self.copy_prompt)
        controls.addWidget(self.copy_prompt_button)
        cover_section = QHBoxLayout()
        self.cover_thumbnail = CoverDragLabel()
        cover_section.addWidget(self.cover_thumbnail)
        cover_controls = QVBoxLayout()
        cover_section.addLayout(cover_controls, 1)
        self.cover_label = QLabel()
        self.cover_label.setWordWrap(True)
        cover_controls.addWidget(self.cover_label)
        self.copy_cover_image_button = QPushButton(tr('Copia copertina (immagine)'))
        self.copy_cover_image_button.setObjectName("secondaryAccent")
        self.copy_cover_image_button.setToolTip(tr("Copia l'immagine originale negli appunti per allegarla con Ctrl+V."))
        self.copy_cover_image_button.clicked.connect(self.copy_cover_image)
        cover_controls.addWidget(self.copy_cover_image_button)
        cover_row = QHBoxLayout()
        self.copy_cover = QPushButton(tr('Copia percorso'))
        self.copy_cover.setToolTip(tr('Copia il percorso della copertina per il selettore file del browser.'))
        self.copy_cover.clicked.connect(self.copy_cover_path)
        cover_row.addWidget(self.copy_cover)
        choose_cover = QPushButton(tr('Cambia copertina'))
        choose_cover.clicked.connect(self.choose_cover)
        cover_row.addWidget(choose_cover)
        cover_controls.addLayout(cover_row)
        controls.addLayout(cover_section)
        self.update_cover_label()

        self.folder_label = QLabel()
        self.folder_label.setWordWrap(True)
        controls.addWidget(self.folder_label)
        folder_button = QPushButton(tr('Cambia cartella download'))
        folder_button.clicked.connect(self.choose_downloads)
        controls.addWidget(folder_button)
        self.update_folder_label()
        self.download_list = QListWidget()
        self.download_list.setMinimumHeight(90)
        self.download_list.currentItemChanged.connect(self.select_download)
        self.download_list.itemActivated.connect(lambda item: self.show_file(item.data(Qt.ItemDataRole.UserRole)))
        controls.addWidget(self.download_list, 1)

        import_row = QHBoxLayout()
        file_button = QPushButton(tr('Scegli file'))
        file_button.clicked.connect(self.choose_file)
        clipboard_button = QPushButton(tr('Incolla immagine'))
        clipboard_button.clicked.connect(self.paste_image)
        import_row.addWidget(file_button)
        import_row.addWidget(clipboard_button)
        controls.addLayout(import_row)
        self.status = QLabel(tr('In attesa di una nuova immagine.'))
        self.status.setWordWrap(True)
        controls.addWidget(self.status)

        right = QVBoxLayout()
        layout.addLayout(right, 1)
        self.preview = QLabel(tr('Trascina qui lo sfondo generato\noppure premi Ctrl+V'))
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(220, 320)
        self.preview.setStyleSheet("background: #111820; border-radius: 6px;")
        right.addWidget(self.preview, 1)
        buttons = QHBoxLayout()
        cancel = QPushButton(tr('Annulla'))
        cancel.clicked.connect(self.reject)
        self.save = QPushButton(tr('Associa sfondo'))
        self.save.setObjectName("primaryButton")
        self.save.setEnabled(False)
        self.save.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(self.save)
        right.addLayout(buttons)
        self.paste_shortcut = QShortcut(QKeySequence.StandardKey.Paste, self)
        self.paste_shortcut.activated.connect(self.paste_image)
        self.timer.start()

    def retranslate(self):
        """Refresh localized dialog text and prompt without resetting its state."""
        super().retranslate()
        self.prompt = wallpaper_prompt(self.game_name, self.size_target)

    def copy_prompt(self):
        QApplication.clipboard().setText(render(self.prompt))
        self.copy_prompt_button.setText(tr('Prompt copiato · ricopia'))

    def open_chat(self):
        self.copy_prompt()
        if not QDesktopServices.openUrl(QUrl(self.provider_url)):
            self.status.setText(tr('Impossibile aprire il browser. Apri {v0} manualmente.', v0=self.provider_url))

    def update_cover_label(self):
        available = bool(self.cover and self.cover.is_file())
        self.copy_cover.setEnabled(available)
        self.copy_cover_image_button.setEnabled(available)
        self.cover_thumbnail.set_cover(self.cover)
        self.cover_label.setText(
            tr('Copertina: {v0}', v0=self.cover.name)
            if available else tr('Copertina non disponibile: scegli un file locale.')
        )

    def copy_cover_image(self):
        # The cover is input material: preserve its original size and aspect ratio.
        if not self.cover or not self.cover.is_file():
            self.update_cover_label()
            self.cover_label.setText(tr('Copertina non disponibile: scegli un file locale.'))
            return
        try:
            if self.cover.stat().st_size > MAX_BYTES:
                raise ValueError(tr('File troppo grande per gli appunti.'))
            reader = QImageReader(str(self.cover))
            reader.setAutoTransform(True)
            size = reader.size()
            if not size.isValid() or size.width() * size.height() > MAX_PIXELS:
                raise ValueError(tr('Copertina non leggibile o troppo grande.'))
            image = reader.read()
            if image.isNull():
                raise ValueError(tr('Impossibile leggere la copertina.'))
        except (OSError, ValueError) as error:
            self.cover_label.setText(tr("{v0} Usa un'altra copertina.", v0=error))
            return
        QApplication.clipboard().setImage(image)
        self.copy_prompt_button.setText(tr('Copia prompt'))
        self.cover_label.setText(
            tr('Copertina copiata ({v0} × {v1}). Incolla in {v2} con Ctrl+V.', v0=image.width(), v1=image.height(), v2=self.provider_name)
        )

    def copy_cover_path(self):
        if self.cover and self.cover.is_file():
            QApplication.clipboard().setText(str(self.cover))
            self.copy_prompt_button.setText(tr('Copia prompt'))
            self.cover_label.setText(tr('Percorso copiato: incollalo nel selettore file del browser.'))

    def choose_cover(self):
        path, _ = QFileDialog.getOpenFileName(
            self, tr('Scegli copertina'), str(self.cover.parent if self.cover else Path.home()),
            tr('Immagini (*.png *.jpg *.jpeg *.webp *.bmp)'))
        if path:
            self.cover = Path(path).resolve()
            self.update_cover_label()

    def update_folder_label(self):
        self.folder_label.setText(tr('Nuovi download: {v0}', v0=self.downloads))

    def choose_downloads(self):
        folder = QFileDialog.getExistingDirectory(self, tr('Cartella download'), str(self.downloads))
        if folder:
            self.downloads = Path(folder)
            self.tracker = DownloadTracker(self.downloads)
            self.candidates = []
            self.download_list.clear()
            self.update_folder_label()
            self.status.setText(tr('Monitoraggio nuova cartella. Per file già presenti usa Scegli file.'))

    def scan_downloads(self):
        paths = self.tracker.poll()
        if paths == self.candidates:
            return
        selected = self.download_list.currentItem()
        selected_path = selected.data(Qt.ItemDataRole.UserRole) if selected else None
        self.candidates = paths
        self.download_list.blockSignals(True)
        self.download_list.clear()
        for path in paths:
            item = QListWidgetItem(path.name)
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.download_list.addItem(item)
            if str(path) == selected_path:
                self.download_list.setCurrentItem(item)
        self.download_list.blockSignals(False)
        # Auto-preview only when no candidate has already been reviewed.
        if self.image is None and paths and self.download_list.currentItem() is None:
            self.download_list.setCurrentRow(0)

    def select_download(self, current, previous):
        if current:
            self.show_file(current.data(Qt.ItemDataRole.UserRole))

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, tr('Scegli sfondo generato'), str(self.downloads),
            tr('Immagini (*.png *.jpg *.jpeg *.webp *.bmp)'))
        if path:
            self.show_file(path)

    def show_file(self, path):
        try:
            self.show_image(load_candidate(path, self.size_target))
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            self.show_error(error)

    def _local_drop_path(self, mime):
        if not mime.hasUrls():
            return None
        urls = mime.urls()
        if len(urls) != 1 or not urls[0].isLocalFile():
            return None
        path = Path(urls[0].toLocalFile())
        return path if path.suffix.lower() in IMAGE_SUFFIXES and path.is_file() else None

    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if event.source() is not self.cover_thumbnail and (
                self._local_drop_path(mime) is not None or mime.hasImage()):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event):
        if event.source() is self.cover_thumbnail:
            event.ignore()
            return
        mime = event.mimeData()
        path = self._local_drop_path(mime)
        if path is not None:
            self.show_file(path)
        elif mime.hasImage():
            image = mime.imageData()
            if isinstance(image, QPixmap):
                image = image.toImage()
            self.import_qimage(image)
        else:
            event.ignore()
            return
        # Never signal a move: importing must leave the downloaded original intact.
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

    def paste_image(self):
        self.import_qimage(QApplication.clipboard().image())

    def import_qimage(self, clipboard):
        if not isinstance(clipboard, QImage) or clipboard.isNull():
            self.show_error(tr("Gli appunti non contengono un'immagine."))
            return
        if clipboard.width() * clipboard.height() > MAX_PIXELS:
            self.show_error(tr('Immagine troppo grande.'))
            return
        try:
            self.show_image(ImageQt.fromqimage(clipboard))
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            self.show_error(error)

    def show_image(self, image):
        original = image.size
        self.image = fit_candidate(image, self.size_target)
        w, h = self.size_target
        note = f"{original[0]} × {original[1]} → {w} × {h}."
        if original[0] * h != original[1] * w:
            note += tr(" Ritaglio centrale per riempire il monitor; verifica l'anteprima.")
        self.status.setText(note)
        self.render_preview()
        self.save.setEnabled(True)

    def show_error(self, error):
        self.image = None
        self.preview.clear()
        self.preview.setText(tr('Anteprima non disponibile'))
        self.save.setEnabled(False)
        self.status.setText(error_text(error))

    def render_preview(self):
        if self.image is not None:
            thumb = self.image.copy()
            thumb.thumbnail((max(1, self.preview.width() - 8), max(1, self.preview.height() - 8)),
                            Image.Resampling.LANCZOS)
            self.preview.setPixmap(QPixmap.fromImage(ImageQt.ImageQt(thumb)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "preview"):
            self.render_preview()

    def accept(self):
        if self.image is not None:
            super().accept()

    def done(self, result):
        self.timer.stop()
        super().done(result)

