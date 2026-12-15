"""Qt stylesheet for the LKam desktop UI."""

DARK_STYLE = """
QMainWindow, QWidget {
    background-color: #0f1117;
    color: #eef1f7;
    font-family: Inter, "Segoe UI", sans-serif;
    font-size: 13px;
}
QFrame#Card {
    background-color: #181b24;
    border: 1px solid #2e3446;
    border-radius: 10px;
}
QLabel#Title {
    font-size: 16px;
    font-weight: 700;
}
QLabel#SectionTitle {
    font-size: 14px;
    font-weight: 600;
    margin-bottom: 4px;
}
QLabel#Muted {
    color: #98a2b3;
    font-size: 12px;
}
QLabel#Badge {
    background-color: #222633;
    border: 1px solid #2e3446;
    border-radius: 11px;
    padding: 4px 10px;
    color: #98a2b3;
    font-weight: 600;
    font-size: 12px;
}
QLabel#MonoBox {
    background-color: #222633;
    border: 1px solid #2e3446;
    border-radius: 8px;
    padding: 8px 10px;
    font-family: monospace;
    font-size: 12px;
    color: #cbd5e1;
}
QPushButton {
    background-color: #222633;
    border: 1px solid #2e3446;
    border-radius: 8px;
    padding: 7px 12px;
    font-weight: 600;
}
QPushButton:hover {
    border-color: #4f8cff;
}
QPushButton#Primary {
    background-color: #4f8cff;
    border-color: #4f8cff;
    color: #ffffff;
}
QPushButton#Danger {
    background-color: #ef4444;
    border-color: #ef4444;
    color: #ffffff;
}
QPushButton:checked {
    background-color: #243b6b;
    border-color: #4f8cff;
    color: #cfe0ff;
}
QComboBox {
    background-color: #222633;
    border: 1px solid #2e3446;
    border-radius: 8px;
    padding: 5px 10px;
}
QScrollArea {
    border: none;
    background-color: transparent;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #2e3446;
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: #4f8cff;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #eef1f7;
    border: 2px solid #4f8cff;
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 9px;
}
QSlider::handle:horizontal:hover {
    background: #ffffff;
    border-color: #7aa8ff;
}
"""
