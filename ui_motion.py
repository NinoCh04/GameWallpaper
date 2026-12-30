"""Short, interruptible UI animations. No animation timers when idle."""
from PySide6.QtCore import QObject, QEasingCurve, QPropertyAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect
from shiboken6 import isValid


def can_animate(widget, enabled=True):
    return enabled and widget.isVisible() and not widget.window().isMinimized()


class WidgetFade(QObject):
    """Fade in; the owning window/panel explicitly stops motion on hide or close.

    Do not install a Python QObject event filter on the owning widget: Qt can
    dispatch events during C++ teardown, after Python attributes are gone.
    """
    def __init__(self, widget, duration=180, start_opacity=0.55):
        super().__init__(widget)
        self.widget = widget
        self.enabled = True
        self.start_opacity = start_opacity
        self.effect = QGraphicsOpacityEffect(widget)
        self.effect.setOpacity(1.0)
        self.effect.setEnabled(False)
        widget.setGraphicsEffect(self.effect)
        self.animation = QPropertyAnimation(self.effect, b"opacity", self)
        self.animation.setDuration(duration)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.finished.connect(self.stop)

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        if not self.enabled:
            self.stop()

    def play(self):
        self.stop()
        if not can_animate(self.widget, self.enabled):
            return
        self.effect.setOpacity(self.start_opacity)
        self.effect.setEnabled(True)
        self.animation.setStartValue(self.start_opacity)
        self.animation.setEndValue(1.0)
        self.animation.start()

    def stop(self):
        # A late signal during widget teardown must not touch deleted Qt objects.
        animation = getattr(self, "animation", None)
        effect = getattr(self, "effect", None)
        if animation is not None and isValid(animation):
            animation.stop()
        if effect is not None and isValid(effect):
            effect.setOpacity(1.0)
            effect.setEnabled(False)
