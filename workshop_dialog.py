"""Qt interface for browsing Workshop candidates without blocking the GUI."""
from i18n import tr, error_text
from app_config import DEFAULT_ARTWORK_SIZE
from math import gcd
from PySide6.QtCore import QThread, Signal, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
from PySide6.QtWidgets import (
    QVBoxLayout,
    QHBoxLayout,
    QListWidget,
    QPlainTextEdit,
    QMessageBox,
    QFrame,
    QSizePolicy,
)
from qt_i18n import QDialog, QLabel, QLineEdit, QPushButton, QComboBox, QCheckBox, QGroupBox
from workshop import (browse_url, find_installed_wallpaper, search_workshop, WorkshopError,
                      MAX_PREVIEW_BYTES, preview_thumbnail)
from workshop_filters import WorkshopFilters, resolution_of, motion_of, progressive_filter, fit_label
from steam_credentials import steam_credentials, CredentialError
from ui_theme import THEME


class SearchWorker(QThread):
    results = Signal(object)
    failed = Signal(object)
    progress = Signal(object)

    def __init__(self, query, key, parent=None):
        super().__init__(parent)
        self.query = query
        self.key = key

    def run(self):
        try:
            self.results.emit(search_workshop(
                self.query, self.key, limit=100, progress=self.progress.emit
            ))
        except WorkshopError as error:
            self.failed.emit(error_text(error))
        except Exception as error:
            self.failed.emit(tr('Errore imprevisto nella ricerca Steam ({v0}).', v0=type(error).__name__))
        finally:
            self.key = ""


class WorkshopDialog(QDialog):
    def retranslate(self):
        super().retranslate()
        for row, item in enumerate(self.items):
            self.results.item(row).setText(self.result_label(item))

    def result_label(self, item):
        return f"{item.title}\n{resolution_of(item).label} — {fit_label(item, self.target_size)}"

    def __init__(self, game_name, steam_path, parent=None, target_size=DEFAULT_ARTWORK_SIZE):
        super().__init__(parent)
        self.setWindowTitle("Workshop — " + game_name)
        self.resize(1120, 780)
        self.setMinimumSize(940, 640)
        self.setStyleSheet(THEME)
        self.steam_path = steam_path
        self.target_size = target_size
        tw, th = target_size
        target_orientation = 'portrait' if th > tw else 'landscape' if tw > th else 'square'
        self.items = []
        self.all_items = []
        self.has_searched = False
        self.selected_path = None
        self.worker = None
        self.reply = None
        self.network = QNetworkAccessManager(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 12)
        layout.setSpacing(12)
        self.query = QLineEdit(game_name)
        self.query.setPlaceholderText(tr('Nome del gioco, personaggio o ambientazione'))
        self.key = QLineEdit(steam_credentials.load())
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText(tr('Chiave Steam Web API'))
        self.remember_key = QCheckBox(tr('Ricorda su questo PC'))
        self.remember_key.setChecked(steam_credentials.persistent or not self.key.text())
        self.save_key_button = QPushButton(tr('Salva chiave'))
        self.forget_key = QPushButton(tr('Dimentica chiave'))
        self.credential_status = QLabel(
            tr('Chiave salvata nel Gestore credenziali') if steam_credentials.persistent
            else tr('Salva la chiave anche senza effettuare una ricerca.')
        )
        self.credential_status.setWordWrap(True)
        self.credential_status.setObjectName("statusText")
        self.search_button = QPushButton(tr('Cerca'))
        self.search_button.setObjectName("primaryButton")
        self.web_button = QPushButton(tr('Apri ricerca su Steam'))
        self.key_button = QPushButton(tr('Ottieni chiave API'))
        title = QLabel(tr('Cerca sfondi nel Workshop'))
        title.setObjectName("brandTitle")
        layout.addWidget(title)
        search_row = QHBoxLayout()
        search_row.addWidget(self.query, 1)
        search_row.addWidget(self.search_button)
        search_row.addWidget(self.web_button)
        layout.addLayout(search_row)
        credentials = QGroupBox(tr('Chiave Steam Web API'))
        credentials_layout = QVBoxLayout(credentials)
        credentials_layout.setSpacing(6)
        key_row = QHBoxLayout()
        key_row.addWidget(self.key, 1)
        key_row.addWidget(self.key_button)
        credentials_layout.addLayout(key_row)
        credentials_row = QHBoxLayout()
        credentials_row.addWidget(self.remember_key)
        credentials_row.addWidget(self.credential_status, 1)
        credentials_row.addWidget(self.save_key_button)
        credentials_row.addWidget(self.forget_key)
        credentials_layout.addLayout(credentials_row)
        layout.addWidget(credentials)
        self.forget_key.clicked.connect(self.clear_key)
        self.save_key_button.clicked.connect(self.save_key)
        self.key.textEdited.connect(self.key_edited)

        filters = QGroupBox(tr('Compatibilità e tipo'))
        filters_layout = QVBoxLayout(filters)
        self.flexible = QCheckBox(tr('Ricerca flessibile: mostra anche sfondi da adattare'))
        self.flexible.setChecked(True)
        filters_layout.addWidget(self.flexible)
        first_row = QHBoxLayout()
        self.orientation = QComboBox()
        for label, value in ((tr('Tutti'), "all"), (tr('Verticale'), "portrait"), (tr('Orizzontale'), "landscape"), (tr('Quadrato'), "square")):
            self.orientation.addItem(label, value)
        self.orientation.setCurrentIndex(self.orientation.findData(target_orientation))
        self.min_resolution = QComboBox()
        for label, value in ((tr('Qualsiasi'), 0), ("720 px", 720), ("1080 px", 1080), ("1440 px", 1440), ("2160 px", 2160)):
            self.min_resolution.addItem(label, value)
        self.min_resolution.setCurrentIndex(2)
        self.motion = QComboBox()
        for label, value in (
            (tr('Tutti'), "all"),
            (tr('Scene (movimento non garantito)'), "scene"),
            ("Video", "video"),
            (tr('Animati dichiarati / Video'), "animated"),
            (tr('Statici dichiarati'), "static"),
        ):
            self.motion.addItem(label, value)
        first_row.addWidget(QLabel(tr('Orientamento')))
        first_row.addWidget(self.orientation, 1)
        first_row.addWidget(QLabel(tr('Lato corto minimo')))
        first_row.addWidget(self.min_resolution, 1)
        first_row.addWidget(QLabel(tr('Tipo')))
        first_row.addWidget(self.motion, 1)
        filters_layout.addLayout(first_row)

        second_row = QHBoxLayout()
        self.ratio = QCheckBox(tr('Rapporto del monitor {v0}:{v1}', v0=tw // gcd(tw, th), v1=th // gcd(tw, th)))
        self.ratio.setChecked(True)
        self.include_dynamic = QCheckBox(tr('Risoluzione dinamica'))
        self.include_dynamic.setChecked(True)
        self.include_unknown = QCheckBox(tr('Risoluzione sconosciuta'))
        for widget in (self.ratio, self.include_dynamic, self.include_unknown):
            second_row.addWidget(widget)
        self.show_all_button = QPushButton(tr('Mostra tutti i risultati'))
        second_row.addWidget(self.show_all_button)
        self.show_all_button.clicked.connect(self.reset_filters)
        filters_layout.addLayout(second_row)
        layout.addWidget(filters)

        self.flexible.toggled.connect(self.search_mode_changed)
        self.orientation.currentIndexChanged.connect(self.orientation_changed)
        for widget in (self.min_resolution, self.motion):
            widget.currentIndexChanged.connect(self.apply_filters)
        for widget in (self.ratio, self.include_dynamic, self.include_unknown):
            widget.toggled.connect(self.apply_filters)

        body = QHBoxLayout()
        body.setSpacing(12)
        results_card = QFrame()
        results_card.setObjectName("card")
        results_layout = QVBoxLayout(results_card)
        results_layout.setContentsMargins(12, 12, 12, 12)
        results_title = QLabel(tr('Risultati'))
        results_title.setObjectName("sectionTitle")
        results_layout.addWidget(results_title)
        self.results = QListWidget()
        self.results.setWordWrap(True)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        results_layout.addWidget(self.results, 1)
        body.addWidget(results_card, 1)

        detail_card = QFrame()
        detail_card.setObjectName("card")
        detail = QVBoxLayout(detail_card)
        detail.setContentsMargins(12, 12, 12, 12)
        detail_title = QLabel(tr('Anteprima e dettagli'))
        detail_title.setObjectName("sectionTitle")
        detail.addWidget(detail_title)
        self.preview = QLabel(tr('Seleziona un risultato'))
        self.preview.setObjectName("workshopPreview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(190)
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        detail.addWidget(self.preview)
        self.metadata = QLabel("")
        self.metadata.setTextFormat(Qt.TextFormat.PlainText)
        self.metadata.setWordWrap(True)
        detail.addWidget(self.metadata)
        self.description = QPlainTextEdit()
        self.description.setReadOnly(True)
        detail.addWidget(self.description, 1)
        self.open_button = QPushButton(tr('Apri elemento nel Workshop'))
        self.use_button = QPushButton(tr('Associa sfondo già scaricato'))
        self.use_button.setObjectName("primaryButton")
        self.open_button.setEnabled(False)
        self.use_button.setEnabled(False)
        detail.addWidget(self.open_button)
        detail.addWidget(self.use_button)
        body.addWidget(detail_card, 1)
        layout.addLayout(body, 1)

        self.status = QLabel(tr('Cerca su Steam e verifica l’anteprima prima di associare lo sfondo.'))
        self.status.setObjectName("statusText")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.search_button.clicked.connect(self.start_search)
        self.query.returnPressed.connect(self.start_search)
        self.key.returnPressed.connect(self.start_search)
        self.web_button.clicked.connect(self.open_browse)
        self.key_button.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl("https://steamcommunity.com/dev/apikey")
        ))
        self.results.currentRowChanged.connect(self.show_item)
        self.open_button.clicked.connect(self.open_item)
        self.use_button.clicked.connect(self.use_item)
        self.search_mode_changed()

    def key_edited(self, *_):
        self.credential_status.setText(tr('Chiave modificata: premi Salva chiave o Cerca.'))

    def save_key(self):
        try:
            steam_credentials.remember(self.key.text(), self.remember_key.isChecked())
            self.credential_status.setText(
                tr('Chiave salvata nel Gestore credenziali (validità da verificare su Steam).')
                if steam_credentials.persistent
                else tr('Chiave ricordata per questa sessione.')
            )
        except CredentialError as error:
            self.credential_status.setText(error_text(error))

    def clear_key(self):
        self.key.clear()
        try:
            steam_credentials.forget()
            self.credential_status.setText(tr('Chiave rimossa da GameWallpaper.'))
        except CredentialError as error:
            self.credential_status.setText(error_text(error))

    def open_browse(self):
        QDesktopServices.openUrl(QUrl(browse_url(self.query.text().strip())))

    def start_search(self):
        if self.worker is not None:
            return
        if not self.key.text().strip():
            self.status.setText(tr('Inserisci la tua chiave Steam Web API o apri la ricerca su Steam.'))
            return
        if not self.query.text().strip():
            self.status.setText(tr('Inserisci un termine di ricerca.'))
            return
        self.save_key()
        self.items = []
        self.all_items = []
        self.has_searched = False
        self.results.clear()
        self.show_item(-1)
        self.search_button.setEnabled(False)
        self.key.setEnabled(False)
        self.remember_key.setEnabled(False)
        self.forget_key.setEnabled(False)
        self.save_key_button.setEnabled(False)
        self.status.setText(tr('Ricerca in corso...'))
        self.worker = SearchWorker(self.query.text(), self.key.text(), self)
        self.worker.results.connect(self.show_results)
        self.worker.failed.connect(self.status.setText)
        self.worker.progress.connect(self.status.setText)
        self.worker.finished.connect(self.search_finished)
        self.worker.start()

    def search_finished(self):
        self.search_button.setEnabled(True)
        self.key.setEnabled(True)
        self.remember_key.setEnabled(True)
        self.forget_key.setEnabled(True)
        self.save_key_button.setEnabled(True)
        self.worker.deleteLater()
        self.worker = None

    def show_results(self, items):
        if steam_credentials.persistent:
            self.credential_status.setText(tr('Chiave salvata nel Gestore credenziali; ricerca Steam riuscita.'))
        self.all_items = items
        self.has_searched = True
        self.apply_filters()

    def reset_filters(self):
        self.motion.setCurrentIndex(0)
        self.flexible.setChecked(True)
        self.apply_filters()

    def search_mode_changed(self, *_):
        strict = not self.flexible.isChecked()
        for widget in (self.orientation, self.min_resolution, self.include_dynamic, self.include_unknown):
            widget.setEnabled(strict)
        self.ratio.setEnabled(strict)
        self.apply_filters()

    def orientation_changed(self, *_):
        tw, th = self.target_size
        target_orientation = "portrait" if th > tw else "landscape" if tw > th else "square"
        if self.orientation.currentData() not in ("all", target_orientation):
            self.ratio.setChecked(False)
        self.search_mode_changed()

    def apply_filters(self, *_):
        if not self.has_searched:
            return

        filters = WorkshopFilters(
            orientation=self.orientation.currentData(),
            min_short_side=self.min_resolution.currentData(),
            ratio_9_16=self.ratio.isChecked(),
            include_dynamic=self.include_dynamic.isChecked(),
            include_unknown=self.include_unknown.isChecked(),
            motion=self.motion.currentData(), target_size=self.target_size,
        )
        if self.flexible.isChecked():
            self.items = progressive_filter(self.all_items, motion=self.motion.currentData(), target_size=self.target_size)
        else:
            self.items = filters.filter(self.all_items)
        self.results.clear()
        self.show_item(-1)
        for item in self.items:
            self.results.addItem(self.result_label(item))
        count = len(self.items)
        total = len(self.all_items)
        message = tr('{v0} di {v1} risultati Steam corrispondono ai filtri.', v0=count, v1=total)
        if self.flexible.isChecked() and count:
            message += tr(' Ordinati per compatibilità dichiarata; anteprime da verificare.')
        if total == 0:
            message = tr('Ricerca Steam completata: nessun risultato per questo termine.')
        elif count == 0:
            message += tr(' Steam ha trovato degli sfondi, ma nessuno supera i filtri. Usa Mostra tutti i risultati.')
        self.status.setText(message)
        if self.items:
            self.results.setCurrentRow(0)

    def current_item(self):
        row = self.results.currentRow()
        return self.items[row] if 0 <= row < len(self.items) else None

    def show_item(self, row):
        if self.reply is not None:
            previous = self.reply
            self.reply = None
            previous.abort()
        self.preview.clear()
        self.preview.setText(tr('Anteprima non disponibile'))
        self.metadata.clear()
        self.description.clear()
        item = self.current_item()
        self.open_button.setEnabled(item is not None)
        self.use_button.setEnabled(item is not None)
        if item is None:
            return

        motion_labels = {
            "static": tr('Statico dichiarato'),
            "animated": tr('Animato dichiarato / Video'),
            "unknown": tr('Movimento non verificato'),
        }
        self.metadata.setText(
            tr('{v0}\n{v1:,} iscritti\nRisoluzione: {v2}\nCompatibilità: {v3}\nTipo: {v4}\n', v0=item.title, v1=item.subscriptions, v2=resolution_of(item).label, v3=fit_label(item, self.target_size), v4=motion_labels[motion_of(item)])
            + ", ".join(item.tags)
        )
        self.description.setPlainText(item.description)
        if not item.preview_url:
            return

        request = QNetworkRequest(QUrl(item.preview_url))
        request.setTransferTimeout(8000)
        request.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.ManualRedirectPolicy,
        )
        reply = self.network.get(request)
        self.reply = reply
        self.preview.setText(tr('Caricamento anteprima...'))
        reply.downloadProgress.connect(
            lambda received, total: reply.abort() if max(received, total) > MAX_PREVIEW_BYTES else None
        )
        reply.finished.connect(lambda: self.preview_finished(reply))

    def preview_finished(self, reply):
        if self.reply is reply:
            self.reply = None
            pixmap = QPixmap()
            data = None
            if (reply.error() == QNetworkReply.NetworkError.NoError
                    and reply.bytesAvailable() <= MAX_PREVIEW_BYTES):
                data = preview_thumbnail(bytes(reply.readAll()))
            if data is not None and pixmap.loadFromData(data, "PNG"):
                self.preview.setPixmap(pixmap.scaled(
                    400, 200, Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                ))
            else:
                self.preview.setText(tr('Anteprima non disponibile'))
        reply.deleteLater()

    def open_item(self):
        item = self.current_item()
        if item:
            QDesktopServices.openUrl(QUrl(item.url))

    def use_item(self):
        item = self.current_item()
        if item is None:
            return
        try:
            path = find_installed_wallpaper(self.steam_path, item.id)
        except OSError:
            path = None
        if path is None:
            QMessageBox.information(
                self, tr('Sfondo non disponibile'),
                tr("Apri l'elemento nel Workshop, iscriviti e attendi il download di Steam. Poi riprova. Per ora sono supportati i progetti Scene e Video.")
            )
            return
        if self.worker is not None:
            self.status.setText(tr('Attendi il completamento della ricerca.'))
            return
        self.selected_path = path
        self.accept()

    def reject(self):
        if self.worker is not None:
            self.status.setText(tr('Attendi il completamento della ricerca prima di chiudere.'))
            return
        super().reject()

    def closeEvent(self, event):
        if self.worker is not None:
            self.status.setText(tr('Attendi il completamento della ricerca prima di chiudere.'))
            event.ignore()
            return
        super().closeEvent(event)
