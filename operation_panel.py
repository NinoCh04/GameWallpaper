"""Compact status and cancellation for ordinary artwork preparation."""
from i18n import tr
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QVBoxLayout,
)
from qt_i18n import QLabel, QPushButton


class OperationPanel(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("operationCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)
        heading = QLabel(tr('Stato'))
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        self.phase = QLabel()
        self.status = QLabel(tr('Pronto'))
        for label in (self.phase, self.status):
            label.setObjectName("statusText")
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            layout.addWidget(label)
        self.cancel = QPushButton(tr('Annulla preparazione'))
        layout.addWidget(self.cancel)
        self.finish()

    def begin(self, name):
        self.status.clear()
        self.phase.setText(tr('Preparazione artwork · {v0}', v0=name))
        self.phase.show()
        self.cancel.setEnabled(True)
        self.cancel.show()

    def request_cancel(self, message=None):
        self.phase.setText(message if message is not None else tr("Annullamento…"))
        self.cancel.setEnabled(False)

    def finish(self):
        self.phase.hide()
        self.cancel.hide()
