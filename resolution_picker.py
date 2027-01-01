"""Visual artwork resolution picker; selection does not change Windows displays."""
from math import gcd

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import (QButtonGroup, QDialogButtonBox, QGridLayout, QHBoxLayout,
                               QRadioButton, QScrollArea, QSizePolicy, QSpinBox, QPushButton, QVBoxLayout, QWidget)

from app_config import DEFAULT_ARTWORK_SIZE, normalize_artwork_size
from i18n import render, tr
from qt_i18n import QComboBox, QDialog, QLabel


def aspect_label(size):
    w, h = size
    factor = gcd(w, h)
    ratio = w / h
    for a, b in ((21, 9), (9, 21)):
        if abs(ratio / (a / b) - 1) < 0.035 and (w // factor, h // factor) != (a, b):
            return f"≈{a}:{b}"
    return f"{w // factor}:{h // factor}"


def screen_geometry(size, width=128, height=78):
    w, h = size
    scale = min(width / w, height / h)
    return w * scale, h * scale


def monitor_icon(size):
    """Draw original vector-like monitor artwork, proportional to pixel aspect ratio."""
    canvas = QPixmap(148, 106)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    w, h = screen_geometry(size)
    x, y = (148 - w) / 2, (82 - h) / 2 + 3
    bottom = y + h
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#53697a"))
    painter.drawRoundedRect(QRectF(70, bottom, 8, 11), 2, 2)
    painter.drawRoundedRect(QRectF(55, bottom + 10, 38, 4), 2, 2)
    painter.setPen(QPen(QColor("#91a7bb"), 1.5))
    painter.setBrush(QColor("#101922"))
    painter.drawRoundedRect(QRectF(x, y, w, h), 4, 4)
    screen = QRectF(x + 4, y + 4, w - 8, h - 8)
    gradient = QLinearGradient(screen.topLeft(), screen.bottomRight())
    gradient.setColorAt(0, QColor("#193747"))
    gradient.setColorAt(0.55, QColor("#317e84"))
    gradient.setColorAt(1, QColor("#7adfc4"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gradient)
    painter.drawRoundedRect(screen, 1, 1)
    # Abstract landscape, clipped within the display; no external assets.
    painter.setBrush(QColor("#163b48"))
    painter.drawPolygon(QPolygonF([QPointF(screen.left(), screen.bottom()),
        QPointF(screen.left(), screen.top() + screen.height() * .70),
        QPointF(screen.left() + screen.width() * .35, screen.top() + screen.height() * .40),
        QPointF(screen.left() + screen.width() * .70, screen.top() + screen.height() * .80),
        QPointF(screen.right(), screen.top() + screen.height() * .52),
        QPointF(screen.right(), screen.bottom())]))
    painter.end()
    return QIcon(canvas)


class ResolutionCard(QPushButton):
    """Checkable card with independent, layout-managed text lines.

    QToolButton's native multiline text layout can clip glyphs on Windows
    when a large icon and two text lines share the button's paint rectangle.
    """
    def __init__(self, title, size):
        super().__init__()
        self.setObjectName("resolutionCard")
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.setAccessibleName(f"{title} — {aspect_label(size)}")
        self.setToolTip(self.accessibleName())
        body = QVBoxLayout(self)
        body.setContentsMargins(12, 12, 12, 12)
        body.setSpacing(5)
        self.preview_label = QLabel()
        self.preview_label.setObjectName("resolutionPreview")
        self.preview_label.setPixmap(monitor_icon(size).pixmap(QSize(148, 106)))
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.resolution_label = QLabel(title)
        self.resolution_label.setObjectName("resolutionValue")
        self.resolution_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.resolution_label.setWordWrap(True)
        self.aspect_ratio_label = QLabel(aspect_label(size))
        self.aspect_ratio_label.setObjectName("resolutionAspect")
        self.aspect_ratio_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for label in (self.preview_label, self.resolution_label, self.aspect_ratio_label):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            body.addWidget(label)

    def sizeHint(self):
        return self.layout().sizeHint()

    def minimumSizeHint(self):
        return self.layout().minimumSize()


class ResolutionDialog(QDialog):
    def __init__(self, combo):
        super().__init__(combo)
        self.setWindowTitle(tr("Risoluzione artwork"))
        self.resize(690, 540)
        self.choice = combo.currentIndex()
        self.custom_size = None
        self.group = QButtonGroup(self)
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        grid = QGridLayout(content)
        grid.setSpacing(9)
        sizes = [(index, normalize_artwork_size(combo.itemData(index)))
                 for index in range(1, combo.count())]
        # Put portrait, square, standard landscape and ultrawide cards together.
        sizes = [(i, s) for i, s in sizes if s is not None]
        sizes.sort(key=lambda pair: (pair[1][0] / pair[1][1], pair[1][0], pair[1][1]))
        options = [(0, combo.automatic_size)] + sizes
        for cell, (index, size) in enumerate(options):
            card = ResolutionCard(combo.itemText(index), size)
            self.group.addButton(card, index)
            grid.addWidget(card, cell // 3, cell % 3)
            card.setChecked(index == self.choice)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        row = QHBoxLayout()
        custom = QRadioButton(render(tr("Risoluzione personalizzata")))
        self.group.addButton(custom, -2)
        row.addWidget(custom)
        self.width_input, self.height_input = QSpinBox(), QSpinBox()
        current = normalize_artwork_size(combo.currentData()) or combo.automatic_size
        for control, value, label in ((self.width_input, current[0], tr("Larghezza")),
                                      (self.height_input, current[1], tr("Altezza"))):
            control.setRange(320, 8192)
            control.setValue(value)
            control.setAccessibleName(render(label))
            control.setEnabled(False)
        row.addWidget(self.width_input)
        row.addWidget(QLabel("×"))
        row.addWidget(self.height_input)
        outer.addLayout(row)
        self.validation_label = QLabel(tr("Risoluzione non valida"))
        self.validation_label.hide()
        outer.addWidget(self.validation_label)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        outer.addWidget(self.buttons)
        self.group.idClicked.connect(self.select)
        self.width_input.valueChanged.connect(self.validate)
        self.height_input.valueChanged.connect(self.validate)
        self.setStyleSheet("""
            QPushButton#resolutionCard { background:#1a2330; border:2px solid #334355;
                border-radius:10px; padding:0; color:#e7eef5; }
            QPushButton#resolutionCard:hover { background:#253443; border-color:#557184; }
            QPushButton#resolutionCard:checked { background:#234444; border:2px solid #76ddc4; }
            QPushButton#resolutionCard:focus { border-color:#f6d365; }
            QRadioButton:focus, QSpinBox:focus { border:2px solid #f6d365; border-radius:5px; }
            QLabel#resolutionPreview, QLabel#resolutionValue, QLabel#resolutionAspect {
                background:transparent; border:none; padding:0; }
            QLabel#resolutionValue { color:#f0f5fa; font-size:15px; font-weight:600; }
            QLabel#resolutionAspect { color:#bcd1de; font-size:14px; font-weight:500; }
        """)

    def select(self, index):
        self.choice = index
        self.width_input.setEnabled(index == -2)
        self.height_input.setEnabled(index == -2)
        self.validate()

    def validate(self, *_):
        self.custom_size = normalize_artwork_size((self.width_input.value(), self.height_input.value()))
        invalid = self.choice == -2 and self.custom_size is None
        self.validation_label.setVisible(invalid)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(not invalid)


class ResolutionPicker(QComboBox):
    """Keep the ordinary combo data model and its currentIndexChanged signal."""
    automatic_size = DEFAULT_ARTWORK_SIZE

    def refresh_icons(self):
        self.setIconSize(QSize(62, 44))
        for index in range(self.count()):
            size = normalize_artwork_size(self.itemData(index)) or self.automatic_size
            self.setItemIcon(index, monitor_icon(size))

    def showPopup(self):
        if not self.count():
            return
        dialog = ResolutionDialog(self)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            if dialog.choice == -2:
                size = dialog.custom_size
                if size is None:
                    return
                index = next((i for i in range(1, self.count())
                              if normalize_artwork_size(self.itemData(i)) == size), -1)
                if index == -1:
                    self.addItem(f"{size[0]} × {size[1]}", list(size))
                    index = self.count() - 1
                    self.setItemIcon(index, monitor_icon(size))
                self.setCurrentIndex(index)
            else:
                self.setCurrentIndex(dialog.choice)
        finally:
            dialog.deleteLater()
