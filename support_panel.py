"""Optional development support, with no payments handled by the app."""
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QVBoxLayout

from i18n import tr
from qt_i18n import QLabel, QPushButton
from support_links import active_support_links


class SupportPanel(QFrame):
    def __init__(self, parent=None, *, urls=None, opener=None):
        super().__init__(parent)
        self.setObjectName("card")
        self._opener = QDesktopServices.openUrl if opener is None else opener
        self.buttons = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)
        self.title = QLabel(tr("Sostieni lo sviluppo"))
        self.title.setObjectName("sectionTitle")
        layout.addWidget(self.title)
        self.description = QLabel(tr("GameWallpaper è gratuito. Il sostegno allo sviluppo è sempre facoltativo."))
        self.description.setWordWrap(True)
        layout.addWidget(self.description)

        for provider, url in active_support_links(urls):
            button = QPushButton({"github": "GitHub Sponsors", "ko_fi": "Ko-fi"}[provider])
            button.clicked.connect(lambda checked=False, url=url: self._open(url))
            self.buttons[provider] = button
            layout.addWidget(button)

        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        if self.buttons:
            self.status.hide()
        else:
            self.status.setText(tr("GitHub Sponsors e Ko-fi saranno disponibili dopo l’attivazione."))

    def _open(self, url):
        if self._opener(QUrl(url)):
            self.status.clear()
            self.status.hide()
        else:
            self.status.setText(tr("Impossibile aprire la pagina di supporto."))
            self.status.show()
