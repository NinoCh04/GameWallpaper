"""Interactive image-coordinate retouch editor for static wallpapers."""
from i18n import tr, error_text
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QVBoxLayout,
)
from qt_i18n import QComboBox, QDialog, QLabel, QPushButton

from wallpaper_repair import repair_rectangle, selection_box


class RepairView(QGraphicsView):
    selection_changed = Signal(object)
    zoom_changed = Signal(int)

    def __init__(self, image, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setBackgroundBrush(QBrush(QColor("#0c131d")))
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.source_size = image.size
        self.pixmap_item = self.scene().addPixmap(QPixmap())
        pen = QPen(QColor("#8ce5ce"), 2, Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        self.selection_item = self.scene().addRect(QRectF(), pen, QBrush(QColor(118, 221, 196, 48)))
        self.selection_item.setZValue(1)
        self.selection_item.hide()
        self.start = None
        self.selectable = True
        self.fitted = True
        self.show_image(image)
        self.setSceneRect(0, 0, *image.size)

    def show_image(self, image):
        w, h = image.size
        qimage = QImage(image.tobytes(), w, h, w * 3, QImage.Format.Format_RGB888).copy()
        self.pixmap_item.setPixmap(QPixmap.fromImage(qimage))

    def fit_image(self):
        self.fitted = True
        self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self.zoom_changed.emit(round(self.transform().m11() * 100))

    def zoom(self, factor):
        current = self.transform().m11()
        target = min(5.0, max(.05, current * factor))
        self.fitted = False
        self.scale(target / current, target / current)
        self.zoom_changed.emit(round(target * 100))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "fitted", False):
            self.fit_image()

    def wheelEvent(self, event):
        self.zoom(1.25 if event.angleDelta().y() > 0 else .8)
        event.accept()

    def clear_selection(self):
        self.start = None
        self.selection_item.hide()
        self.selection_changed.emit(None)

    def restore_selection(self, box):
        x0, y0, x1, y1 = box
        self.start = None
        self.selection_item.setRect(QRectF(x0, y0, x1-x0, y1-y0))
        self.selection_item.show()
        self.selection_changed.emit(box)

    def _point(self, event):
        point = self.mapToScene(event.position().toPoint())
        w, h = self.source_size
        return QPointF(max(0., min(w, point.x())), max(0., min(h, point.y())))

    def mousePressEvent(self, event):
        if self.selectable and event.button() == Qt.MouseButton.LeftButton:
            if not self.sceneRect().contains(self.mapToScene(event.position().toPoint())):
                self.clear_selection()
                return
            self.start = self._point(event)
            self.selection_item.setRect(QRectF(self.start, self.start))
            self.selection_item.show()
            self.selection_changed.emit(None)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.start is not None:
            self.selection_item.setRect(QRectF(self.start, self._point(event)).normalized())
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.start is not None and event.button() == Qt.MouseButton.LeftButton:
            end = self._point(event)
            start, self.start = self.start, None
            self.selection_item.setRect(QRectF(start, end).normalized())
            self.selection_changed.emit((start.x(), start.y(), end.x(), end.y()))
            event.accept()
        else:
            super().mouseReleaseEvent(event)


class RepairDialog(QDialog):
    def __init__(self, image, game_name, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr('Correggi sfondo'))
        self.resize(880, 780)
        self.setMinimumSize(520, 460)
        self.original = image
        self.image = image.copy()
        self.history = []
        self.selection = None

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        title = QLabel(game_name)
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setObjectName("gameTitle")
        root.addWidget(title)
        instructions = QLabel(tr("Trascina un rettangolo intorno all'artefatto. Ingrandisci con la rotellina, poi premi Correggi selezione."))
        instructions.setWordWrap(True)
        root.addWidget(instructions)

        tools = QHBoxLayout()
        self.zoom_out = QPushButton("−")
        self.zoom_in = QPushButton("+")
        self.fit = QPushButton(tr('Adatta'))
        self.zoom_level = QLabel("100%")
        self.zoom_level.setObjectName("muted")
        self.compare = QPushButton(tr('Mostra originale'))
        self.compare.setCheckable(True)
        for widget in (self.zoom_out, self.zoom_in, self.fit, self.zoom_level):
            tools.addWidget(widget)
        tools.addStretch()
        tools.addWidget(self.compare)
        root.addLayout(tools)

        method_row = QHBoxLayout()
        method_row.addWidget(QLabel(tr('Metodo')))
        self.method_choice = QComboBox()
        self.method_choice.addItem(tr('Correzione rapida · superfici uniformi'), "quick")
        self.method_choice.addItem(tr('Ricostruzione texture · acqua, rocce, vegetazione'), "texture")
        self.method_choice.setToolTip(tr('La ricostruzione texture copia dettagli da patch vicine, senza sfocare.'))
        method_row.addWidget(self.method_choice, 1)
        root.addLayout(method_row)

        self.view = RepairView(image, self)
        root.addWidget(self.view, 1)
        self.status = QLabel(tr('Nessuna modifica. Il file originale resterà intatto.'))
        self.status.setObjectName("statusText")
        self.status.setWordWrap(True)
        root.addWidget(self.status)

        actions = QHBoxLayout()
        self.repair_button = QPushButton(tr('Correggi selezione'))
        self.repair_button.setObjectName("secondaryAccent")
        self.undo_button = QPushButton(tr('Annulla ritocco'))
        self.cancel_button = QPushButton(tr('Annulla'))
        self.save_button = QPushButton(tr('Salva sfondo'))
        self.save_button.setObjectName("primaryButton")
        for button in (self.repair_button, self.undo_button):
            actions.addWidget(button)
        actions.addStretch()
        actions.addWidget(self.cancel_button)
        actions.addWidget(self.save_button)
        root.addLayout(actions)

        self.view.selection_changed.connect(self.select)
        self.view.zoom_changed.connect(lambda percent: self.zoom_level.setText(f"{percent}%"))
        self.zoom_out.clicked.connect(lambda: self.view.zoom(.8))
        self.zoom_in.clicked.connect(lambda: self.view.zoom(1.25))
        self.fit.clicked.connect(self.view.fit_image)
        self.compare.toggled.connect(self.show_original)
        self.repair_button.clicked.connect(self.repair)
        self.undo_button.clicked.connect(self.undo)
        self.cancel_button.clicked.connect(self.reject)
        self.save_button.clicked.connect(self.accept)
        self.refresh_buttons()
        QTimer.singleShot(0, self.view.fit_image)

    def refresh_buttons(self):
        editing = not self.compare.isChecked()
        self.repair_button.setEnabled(editing and self.selection is not None)
        self.method_choice.setEnabled(editing)
        self.undo_button.setEnabled(editing and bool(self.history))
        self.compare.setEnabled(bool(self.history))
        self.save_button.setEnabled(editing and bool(self.history))

    def select(self, points):
        self.selection = None
        if points is not None:
            try:
                self.selection = selection_box(points, self.image.size)
                self.status.setText(tr('Selezione: {v0} × {v1} px', v0=self.selection[2] - self.selection[0], v1=self.selection[3] - self.selection[1]))
            except ValueError as error:
                self.status.setText(error_text(error))
        self.refresh_buttons()

    def repair(self):
        if self.selection is None or self.compare.isChecked():
            return
        box = self.selection
        try:
            repaired, method = repair_rectangle(self.image, box, method=self.method_choice.currentData())
        except Exception as error:
            self.status.setText(tr('Ritocco non riuscito: {v0}', v0=error))
            return
        self.history.append((box, self.image.crop(box)))
        self.image = repaired
        self.view.show_image(self.image)
        self.view.clear_selection()
        self.status.setText(tr("Ritocco completato con {v0}. Confronta con l'originale o salva.", v0=tr(method)))
        self.refresh_buttons()

    def undo(self):
        if not self.history or self.compare.isChecked():
            return
        box, old = self.history.pop()
        self.image.paste(old, box)
        self.view.show_image(self.image)
        self.view.restore_selection(box)
        self.status.setText(tr('Ultimo ritocco annullato. Puoi provare un altro metodo sulla stessa selezione.'))
        self.refresh_buttons()

    def show_original(self, enabled):
        self.view.selectable = not enabled
        self.view.clear_selection()
        self.view.show_image(self.original if enabled else self.image)
        self.compare.setText(tr('Mostra ritocco') if enabled else tr('Mostra originale'))
        self.refresh_buttons()
