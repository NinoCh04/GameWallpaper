"""Local support report preview and explicit copy/export actions."""
from PySide6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QPlainTextEdit, QVBoxLayout, QWidget
from i18n import tr
from qt_i18n import QDialog, QLabel, QPushButton
from support_diagnostics import recommendations, report_text, save_new_report


def action_message(code):
    return {
        "recovery": tr("Ripristina manualmente lo sfondo Lively e controlla il file lively-recovery.json."),
        "backend": tr("Motore degli sfondi non disponibile. Apri le impostazioni."),
        "verification": tr("Impossibile verificare il motore o i monitor. Controlla le impostazioni."),
        "incomplete": tr("Alcuni controlli non sono riusciti. Il risultato è parziale."),
        "monitor": tr("Seleziona un monitor Windows collegato nelle impostazioni."),
        "native_close_we": tr("Chiudi Wallpaper Engine prima di usare il motore nativo."),
        "close_lively": tr("Chiudi Lively prima di usare un altro motore."),
        "static_picture": tr("Il motore nativo richiede uno sfondo Windows statico, non una presentazione, Spotlight o un'immagine estesa su più monitor."),
        "start_we": tr("Avvia Wallpaper Engine manualmente prima di usare questo motore."),
        "lively_close_we": tr("Chiudi Wallpaper Engine prima di usare Lively."),
        "start_lively": tr("Avvia Lively (installer), chiudi Wallpaper Engine e assegna uno sfondo indipendente al monitor."),
        "libraries": tr("Aggiorna le librerie o controlla le cartelle dei giochi nelle impostazioni."),
    }[code]


class DiagnosticsDialog(QDialog):
    def __init__(self, collect, parent=None):
        super().__init__(parent)
        self.collect = collect
        self.setWindowTitle(tr("Diagnostica"))
        self.resize(690, 590)
        self.setMinimumSize(440, 340)
        layout = QVBoxLayout(self)
        intro = QLabel(tr("Controllo in sola lettura. Il report non contiene nomi dei giochi, percorsi, identificativi o log. Rivedilo prima di condividerlo."))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setAccessibleName(tr("Anteprima report diagnostico"))
        layout.addWidget(self.preview, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        actions = QHBoxLayout()
        self.refresh_button = QPushButton(tr("Aggiorna diagnostica"))
        self.copy_button = QPushButton(tr("Copia report"))
        self.save_button = QPushButton(tr("Salva report JSON"))
        close = QPushButton(tr("Chiudi"))
        for button in (self.refresh_button, self.copy_button, self.save_button, close):
            button.setAutoDefault(False)
            actions.addWidget(button)
        layout.addLayout(actions)
        self.refresh_button.clicked.connect(self.refresh)
        self.copy_button.clicked.connect(self.copy)
        self.save_button.clicked.connect(self.save)
        close.clicked.connect(self.reject)
        order = (self.preview, self.refresh_button, self.copy_button, self.save_button, close)
        for first, second in zip(order, order[1:]):
            QWidget.setTabOrder(first, second)
        self.text = ""
        self.refresh()

    def refresh(self):
        self.status.clear()
        try:
            report = self.collect()
            self.text = report_text(report)
            messages = [str(action_message(code)) for code in recommendations(report)]
            summary = "\n".join("• " + message for message in messages) if messages else str(
                tr("Nessun problema evidente rilevato. Non è un test completo di compatibilità."))
            self.summary.setText(summary)
        except Exception:
            self.text = ""
            self.summary.setText(tr("Impossibile creare il report diagnostico. Riprova."))
        self.preview.setPlainText(self.text)
        self.copy_button.setEnabled(bool(self.text))
        self.save_button.setEnabled(bool(self.text))

    def copy(self):
        if self.text:
            QApplication.clipboard().setText(self.text)
            self.status.setText(tr("Report copiato."))

    def save(self):
        if not self.text:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self, tr("Salva report JSON"), "gamewallpaper-diagnostics.json", "JSON (*.json)")
        if not filename:
            return
        try:
            save_new_report(filename, self.text)
        except FileExistsError:
            self.status.setText(tr("Il file esiste già. Scegli un nuovo nome."))
        except OSError:
            self.status.setText(tr("Impossibile salvare il report."))
        else:
            self.status.setText(tr("Report salvato."))
