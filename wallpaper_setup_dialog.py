"""Explicit, read-only guided selection until the user presses Apply."""
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
from i18n import tr
from qt_i18n import QComboBox, QDialog, QLabel, QPushButton
from wallpaper_setup import candidates, monitor_id, suggested_monitor


def backend_label(kind):
    if kind == "native":
        return tr("Windows nativo (immagini statiche)")
    if kind == "wallpaper_engine":
        return tr("Wallpaper Engine (opzionale)")
    return tr("Lively Wallpaper (sperimentale)")


def backend_hint(kind):
    if kind == "native":
        return tr("Scegli lo schermo in base a risoluzione e posizione. Usa uno sfondo Windows statico e chiudi Wallpaper Engine.")
    if kind == "wallpaper_engine":
        return tr("Gli indici Wallpaper Engine possono essere diversi da quelli di Windows.")
    return tr("Avvia Lively (installer), chiudi Wallpaper Engine e assegna uno sfondo indipendente al monitor.")


class WallpaperSetupDialog(QDialog):
    def __init__(self, factory, config, commit, parent=None):
        super().__init__(parent)
        self.factory, self.config, self.commit = factory, config, commit
        self.options = ()
        self.setWindowTitle(tr("Configura sfondi"))
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        intro = QLabel(tr("Scegli il motore e il monitor. Nessuna modifica fino alla conferma."))
        intro.setWordWrap(True)
        layout.addWidget(intro)

        backend_label_widget = QLabel(tr("Motore degli sfondi"))
        self.backend_choice = QComboBox()
        self.backend_choice.setAccessibleName(tr("Motore degli sfondi"))
        backend_label_widget.setBuddy(self.backend_choice)
        layout.addWidget(backend_label_widget)
        layout.addWidget(self.backend_choice)
        monitor_label = QLabel(tr("Monitor da gestire"))
        self.monitor_choice = QComboBox()
        self.monitor_choice.setAccessibleName(tr("Monitor da gestire"))
        monitor_label.setBuddy(self.monitor_choice)
        layout.addWidget(monitor_label)
        layout.addWidget(self.monitor_choice)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        self.refresh_button = QPushButton(tr("Rileva di nuovo"))
        self.refresh_button.clicked.connect(self.refresh)
        layout.addWidget(self.refresh_button)
        actions = QHBoxLayout()
        self.later_button = QPushButton(tr("Più tardi"))
        self.later_button.clicked.connect(self.reject)
        self.confirm_button = QPushButton(tr("Applica motore e monitor"))
        self.confirm_button.clicked.connect(self.confirm)
        actions.addWidget(self.later_button)
        actions.addWidget(self.confirm_button)
        layout.addLayout(actions)
        # An explicit button action is required, even for a single display.
        for button in (self.refresh_button, self.later_button, self.confirm_button):
            button.setAutoDefault(False)
        controls = (self.backend_choice, self.monitor_choice, self.refresh_button,
                    self.later_button, self.confirm_button)
        for first, second in zip(controls, controls[1:]):
            QWidget.setTabOrder(first, second)
        self.backend_choice.currentIndexChanged.connect(self.update_monitors)
        self.monitor_choice.currentIndexChanged.connect(self.update_confirm)
        self.refresh()

    def refresh(self):
        old_kind = self.backend_choice.currentData()
        old_monitor = self.monitor_choice.currentData()
        self.options = candidates(self.factory, self.config["wallpaper_backend"])
        self.backend_choice.blockSignals(True)
        self.backend_choice.clear()
        for option in self.options:
            self.backend_choice.addItem(backend_label(option.kind), option.kind)
        if old_kind is not None:
            self.backend_choice.setCurrentIndex(max(0, self.backend_choice.findData(old_kind)))
        self.backend_choice.setEnabled(bool(self.options))
        self.backend_choice.blockSignals(False)
        self.update_monitors()
        if old_kind == self.backend_choice.currentData() and old_monitor is not None:
            # Do not silently substitute a different display after a refresh.
            self.monitor_choice.setCurrentIndex(max(0, self.monitor_choice.findData(old_monitor)))

    def update_monitors(self, *_):
        self.monitor_choice.clear()
        self.monitor_choice.addItem(tr("Seleziona un monitor"), None)
        index = self.backend_choice.currentIndex()
        if index < 0:
            self.monitor_choice.setEnabled(False)
            self.hint.setText(tr("Nessun motore pronto. Imposta uno sfondo Windows statico oppure avvia un solo gestore esterno compatibile.")
                              + "\n\n" + tr("Avvia Wallpaper Engine manualmente prima di usare questo motore.")
                              + "\n" + backend_hint("lively"))
        else:
            option = self.options[index]
            self.monitor_choice.setEnabled(True)
            for monitor in option.monitors:
                label = (tr("Monitor {v0}", v0=monitor) if type(monitor) is int else
                         tr("Schermo {v0} × {v1} · ({v2}, {v3})",
                            v0=monitor.width, v1=monitor.height, v2=monitor.x, v3=monitor.y))
                self.monitor_choice.addItem(label, monitor_id(monitor))
            chosen = suggested_monitor(option, self.config)
            self.monitor_choice.setCurrentIndex(max(0, self.monitor_choice.findData(chosen)))
            self.hint.setText(backend_hint(option.kind))
        self.update_confirm()

    def update_confirm(self, *_):
        self.confirm_button.setEnabled(self.backend_choice.currentData() is not None
                                       and self.monitor_choice.currentData() is not None)

    def confirm(self):
        kind, monitor = self.backend_choice.currentData(), self.monitor_choice.currentData()
        if kind is not None and monitor is not None and self.commit(kind, monitor):
            self.accept()
