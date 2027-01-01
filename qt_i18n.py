"""Small Qt adapters that retranslate text in place, without rebuilding widgets."""
from i18n import LocalizedText, render, set_language, get_language
from PySide6.QtCore import QLibraryInfo, QLocale, QSignalBlocker, QTranslator
from PySide6.QtWidgets import (
    QApplication, QLabel as _Label, QPushButton as _Button,
    QCheckBox as _CheckBox, QGroupBox as _GroupBox, QLineEdit as _LineEdit,
    QComboBox as _ComboBox, QDialog as _Dialog, QListWidget as _ListWidget,
)


class _Localized:
    def _remember(self, name, value):
        bindings = self.__dict__.setdefault("_localized", {})
        if isinstance(value, LocalizedText):
            bindings[name] = value
        else:
            bindings.pop(name, None)
        return render(value)

    def setToolTip(self, text):
        super().setToolTip(self._remember("setToolTip", text))

    def setAccessibleName(self, text):
        super().setAccessibleName(self._remember("setAccessibleName", text))

    def setWindowTitle(self, text):
        super().setWindowTitle(self._remember("setWindowTitle", text))

    def retranslate(self):
        with QSignalBlocker(self):
            for name, value in getattr(self, "_localized", {}).copy().items():
                getattr(super(), name)(render(value))


class _TextWidget(_Localized):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if args and isinstance(args[0], LocalizedText):
            self._remember("setText", args[0])

    def setText(self, text):
        super().setText(self._remember("setText", text))


class QLabel(_TextWidget, _Label):
    def clear(self):
        self._remember("setText", "")
        super().clear()

    def setPixmap(self, pixmap):
        self._remember("setText", "")
        super().setPixmap(pixmap)


class QPushButton(_TextWidget, _Button):
    pass


class QCheckBox(_TextWidget, _CheckBox):
    pass


class QGroupBox(_Localized, _GroupBox):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if args and isinstance(args[0], LocalizedText):
            self._remember("setTitle", args[0])


class QLineEdit(_Localized, _LineEdit):
    def setPlaceholderText(self, text):
        super().setPlaceholderText(self._remember("setPlaceholderText", text))


class QListWidget(_Localized, _ListWidget):
    pass


class QDialog(_Localized, _Dialog):
    pass


class QComboBox(_Localized, _ComboBox):
    def clear(self):
        super().clear()
        # Dynamic monitor lists rebuild in place. Drop stale translated rows.
        self.__dict__.pop("_localized_items", None)

    def addItem(self, text, userData=None):
        index = self.count()
        super().addItem(render(text), userData)
        if isinstance(text, LocalizedText):
            self.__dict__.setdefault("_localized_items", {})[index] = text

    def retranslate(self):
        super().retranslate()
        with QSignalBlocker(self):
            for index, value in getattr(self, "_localized_items", {}).items():
                self.setItemText(index, render(value))


def apply_language(preference):
    """Use OS UI language preferences, update Qt's own standard button labels."""
    app = QApplication.instance()
    set_language(preference, QLocale.system().uiLanguages())
    QLocale.setDefault(QLocale(get_language().replace("-", "_")))
    old = getattr(app, "_gamewallpaper_translator", None)
    if old is not None:
        app.removeTranslator(old)
        old.deleteLater()
    translator = QTranslator(app)
    path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if get_language() != "en" and translator.load(QLocale(), "qtbase", "_", path):
        app.installTranslator(translator)
    app._gamewallpaper_translator = translator


def retranslate_widgets():
    """Only our adapters, including open dialogs; no input/state is regenerated."""
    for widget in QApplication.allWidgets():
        if isinstance(widget, _Localized):
            widget.retranslate()
        elif getattr(widget, "_retranslate_on_language_change", False):
            widget.retranslate()
