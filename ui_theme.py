"""Shared dark visual language for GameWallpaper and its dialogs."""

THEME = """
QMainWindow, QDialog, QWidget#appRoot {
    background-color: #111720;
    color: #e7eef5;
}
QWidget {
    font-family: "Segoe UI";
    font-size: 13px;
    color: #e7eef5;
}
QFrame#libraryPanel, QFrame#card {
    background: #1a2330;
    border: 1px solid #293747;
    border-radius: 12px;
}
QFrame#operationCard {
    background: #1b2835;
    border: 1px solid #3c5264;
    border-radius: 12px;
}
QWidget#controls, QScrollArea#controlsScroll,
QWidget#settingsContent, QScrollArea#settingsScroll {
    background: #111720;
    border: none;
}
QLabel#brandTitle {
    font-size: 24px;
    font-weight: 700;
    color: #f0f5fa;
}
QLabel#gameTitle {
    font-size: 26px;
    font-weight: 700;
    color: #f0f5fa;
}
QLabel#sectionTitle {
    font-size: 15px;
    font-weight: 600;
    color: #e7eef5;
}
QLabel#muted {
    color: #a3b2c3;
    font-size: 12px;
}
QLabel#statusText {
    color: #c6d3e1;
    font-size: 13px;
}
QLabel#associationStatus {
    color: #76ddc4;
    font-size: 13px;
}
QLabel#preview, QLabel#workshopPreview {
    background-color: #101721;
    border: 1px solid #293747;
    border-radius: 8px;
    color: #a3b2c3;
    padding: 8px;
}
QListWidget, QPlainTextEdit, QLineEdit, QComboBox {
    background: #111a25;
    border: 2px solid #334355;
    border-radius: 7px;
    color: #e7eef5;
    selection-background-color: #234b4d;
    selection-color: #f0f5fa;
}
QLineEdit, QComboBox {
    padding: 7px 9px;
    min-height: 21px;
}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus, QListWidget:focus {
    border-color: #f6d365;
}
QLineEdit:disabled, QComboBox:disabled {
    color: #687889;
    background: #18212c;
}
QListWidget {
    outline: none;
    padding: 4px;
}
QListWidget#gameList::item {
    padding: 5px 6px;
    margin: 1px 0;
}
QListWidget#gameList {
    border: 2px solid transparent;
    background: #1a2330;
}
QListWidget#gameList:focus {
    border-color: #f6d365;
}
QListWidget::item {
    padding: 9px;
    margin: 2px 0;
    border-radius: 7px;
    border: 1px solid transparent;
}
QListWidget::item:hover {
    background: #253443;
}
QListWidget::item:selected {
    background: #234444;
    border: 1px solid #397d72;
    color: #ffffff;
}
QListWidget::item:focus {
    border-color: #f6d365;
}
QPushButton {
    background: #283748;
    border: 2px solid #394b5e;
    border-radius: 7px;
    padding: 8px 12px;
    min-height: 19px;
    font-weight: 600;
}
QPushButton:hover {
    background: #35495b;
    border-color: #557184;
}
QPushButton:pressed {
    background: #223141;
}
QPushButton#primaryButton {
    background: #76ddc4;
    border: 2px solid #76ddc4;
    color: #102927;
}
QPushButton#primaryButton:hover {
    background: #a0e9d7;
    border-color: #a0e9d7;
}
QPushButton#secondaryAccent {
    background: #1b3c3b;
    border: 2px solid #478f83;
    color: #a0efdb;
}
QPushButton#secondaryAccent:hover {
    background: #27504b;
    border-color: #76ddc4;
}
QPushButton:focus, QPushButton#secondaryAccent:focus {
    border-color: #f6d365;
}
/* Dark focus border on the light primary button, rather than low-contrast yellow. */
QPushButton#primaryButton:focus {
    background: #b9f4e4;
    border-color: #102927;
}
QPushButton:disabled, QPushButton#primaryButton:disabled,
QPushButton#secondaryAccent:disabled {
    background: #202b38;
    border-color: #293747;
    color: #687889;
}
QCheckBox, QRadioButton {
    spacing: 8px;
    border: 2px solid transparent;
    border-radius: 5px;
    padding: 2px 0;
}
QCheckBox:focus, QRadioButton:focus {
    border-color: #f6d365;
}
QCheckBox:disabled {
    color: #687889;
}
QComboBox QAbstractItemView {
    background: #1a2330;
    selection-background-color: #234444;
    color: #e7eef5;
    border: 1px solid #334355;
}
QGroupBox {
    background: #1a2330;
    border: 1px solid #293747;
    border-radius: 9px;
    margin-top: 12px;
    padding: 10px;
    font-weight: 600;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 5px;
    color: #a3b2c3;
}
QStatusBar {
    background: #1a2330;
    color: #a3b2c3;
    border-top: 1px solid #293747;
    font-size: 12px;
    padding: 3px 12px;
}
QMenu {
    background: #1a2330;
    border: 1px solid #334355;
    padding: 5px;
}
QMenu::item { padding: 7px 15px; }
QMenu::item:selected { background: #234444; }
QScrollBar:vertical {
    background: #111a25;
    width: 9px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #42586b;
    border-radius: 4px;
    min-height: 22px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
"""
