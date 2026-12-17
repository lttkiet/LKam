"""Qt stylesheet and design tokens for the LKam desktop UI."""

BG = "#080a0f"
SIDEBAR_BG = "#10131a"
CARD_BG = "#10131a"
INNER_BG = "#161a23"
INNER_BG_HOVER = "#1d2230"
BORDER = "#262c3a"
BORDER_STRONG = "#374052"
TEXT = "#f4f7fb"
TEXT_MUTED = "#aab4c4"
ACCENT = "#4fe3c1"
ACCENT_DIM = "#0f2a27"
ACCENT_BORDER = "#1f6b5c"
DANGER = "#ff4d5e"
DANGER_BG = "#2a1216"
DANGER_TEXT = "#ffb3ba"
GREEN = "#4ade9b"

DARK_STYLE = f"""
QMainWindow, QWidget {{
    background-color: {BG};
    color: {TEXT};
    font-family: Inter, "Segoe UI", sans-serif;
    font-size: 11px;
}}
QWidget#Root, QWidget#Workspace, QWidget#LeftColumn, QWidget#RightContainer,
QWidget#Page, QWidget#PageContent, QScrollArea, QScrollArea > QWidget > QWidget {{
    background-color: {BG};
}}
QFrame#Sidebar {{
    background-color: {SIDEBAR_BG};
    border: none;
    border-right: 1px solid {BORDER};
}}
QFrame#TopBar {{
    background-color: {BG};
    border: none;
    border-bottom: 1px solid {BORDER};
}}
QFrame#Card, QFrame#RailCard {{
    background-color: {CARD_BG};
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QFrame#InnerCard {{
    background-color: {INNER_BG};
    border: 1px solid {BORDER};
    border-radius: 9px;
}}
QFrame#InnerCardStrong {{
    background-color: {INNER_BG};
    border: 1px solid {BORDER_STRONG};
    border-radius: 10px;
}}
QFrame#SidebarCard {{
    background-color: {INNER_BG};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}
QFrame#Divider {{
    background-color: {BORDER};
    border: none;
    max-height: 1px;
    min-height: 1px;
}}
QFrame#VCamDivider {{
    background-color: {BORDER};
    border: none;
    max-height: 1px;
    min-height: 1px;
}}
QLabel {{
    background: transparent;
    border: none;
}}
QLabel#Title {{
    color: {TEXT};
    font-size: 16px;
    font-weight: 700;
}}
QLabel#ScreenTitle {{
    color: {TEXT};
    font-size: 16px;
    font-weight: 600;
}}
QLabel#ScreenSubtitle {{
    color: {TEXT_MUTED};
    font-size: 10px;
}}
QLabel#SectionLabel {{
    color: {TEXT_MUTED};
    font-size: 9px;
    font-weight: 600;
    letter-spacing: 0.9px;
}}
QLabel#Muted {{
    color: {TEXT_MUTED};
    font-size: 10px;
}}
QLabel#Hint {{
    color: {TEXT_MUTED};
    font-size: 9px;
}}
QLabel#Body {{
    color: {TEXT_MUTED};
    font-size: 11px;
}}
QLabel#Strong {{
    color: {TEXT};
    font-size: 12px;
    font-weight: 600;
}}
QLabel#Brand {{
    color: {TEXT};
    font-size: 16px;
    font-weight: 700;
}}
QLabel#Version {{
    color: {TEXT_MUTED};
    font-size: 9px;
}}
QLabel#Value {{
    color: {TEXT};
    font-size: 11px;
    font-weight: 600;
}}
QLabel#MonoBox {{
    background-color: {INNER_BG};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 3px;
    font-family: "Cascadia Mono", Consolas, monospace;
    font-size: 10px;
    color: {TEXT_MUTED};
}}
QLabel#Badge {{
    background-color: {INNER_BG};
    border: 1px solid {BORDER};
    border-radius: 11px;
    padding: 3px 10px;
    color: {TEXT_MUTED};
    font-size: 10px;
    font-weight: 600;
}}
QLabel#Pill {{
    border-radius: 11px;
    padding: 3px 10px;
    font-size: 10px;
    font-weight: 600;
}}
QLabel#PillLive {{
    background-color: {DANGER_BG};
    border: 1px solid {DANGER};
    color: {DANGER};
    border-radius: 11px;
    padding: 3px 10px;
    font-size: 10px;
    font-weight: 600;
}}
QLabel#PillTeal {{
    background-color: {ACCENT_DIM};
    border: 1px solid {ACCENT_BORDER};
    color: {ACCENT};
    border-radius: 11px;
    padding: 3px 10px;
    font-size: 10px;
    font-weight: 600;
}}
QLabel#PillIdle {{
    background-color: {INNER_BG};
    border: 1px solid {BORDER};
    color: {TEXT_MUTED};
    border-radius: 11px;
    padding: 3px 10px;
    font-size: 10px;
    font-weight: 600;
}}
QLabel#OutputBadge {{
    background-color: {ACCENT_DIM};
    border: 1px solid {ACCENT_BORDER};
    color: {ACCENT};
    border-radius: 10px;
    padding: 4px 12px;
    font-size: 8px;
    font-weight: 600;
    letter-spacing: 0.5px;
}}
QPushButton {{
    background-color: {INNER_BG};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 7px 14px;
    color: {TEXT};
    font-size: 11px;
    font-weight: 600;
}}
QPushButton:hover {{
    border-color: {BORDER_STRONG};
    background-color: {INNER_BG_HOVER};
}}
QPushButton:pressed {{
    background-color: #111620;
}}
QPushButton:disabled {{
    color: #596273;
    border-color: {BORDER};
    background-color: #12151c;
}}
QPushButton#Primary {{
    background-color: {ACCENT};
    border-color: {ACCENT};
    color: {BG};
}}
QPushButton#Primary:hover {{
    background-color: #67ecd0;
    border-color: #67ecd0;
}}
QPushButton#Danger {{
    background-color: {DANGER};
    border-color: {DANGER};
    color: {BG};
}}
QPushButton#Danger:hover {{
    background-color: #ff6474;
    border-color: #ff6474;
}}
QPushButton#DangerOutline {{
    background-color: {DANGER_BG};
    border-color: {DANGER};
    color: {DANGER_TEXT};
}}
QPushButton#DangerOutline:hover {{
    background-color: #35161b;
    border-color: {DANGER};
}}
QPushButton#TopAction {{
    background-color: {INNER_BG};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 8px 14px;
    color: {TEXT};
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#TopAction:hover {{
    border-color: {BORDER_STRONG};
}}
QPushButton#TopDanger {{
    background-color: {DANGER};
    border: 1px solid {DANGER};
    border-radius: 8px;
    padding: 8px 14px;
    color: {BG};
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#TopPrimary {{
    background-color: {ACCENT};
    border: 1px solid {ACCENT};
    border-radius: 8px;
    padding: 8px 14px;
    color: {BG};
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#TopRecordActive {{
    background-color: {DANGER_BG};
    border: 1px solid {DANGER};
    border-radius: 8px;
    padding: 8px 14px;
    color: {DANGER_TEXT};
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#IconButton {{
    background-color: transparent;
    border: none;
    padding: 0px;
}}
QPushButton#IconButton:hover {{
    background-color: {INNER_BG};
    border-radius: 8px;
}}
QPushButton#SquareButton {{
    background-color: {INNER_BG};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 0px;
}}
QPushButton#SquareButton:hover {{
    border-color: {BORDER_STRONG};
    background-color: {INNER_BG_HOVER};
}}
QPushButton#SquareButton:checked {{
    background-color: {ACCENT_DIM};
    border-color: {ACCENT};
}}
QPushButton#NavButton {{
    background-color: transparent;
    border: none;
    border-radius: 8px;
    padding: 0px;
    color: {TEXT_MUTED};
    font-size: 12px;
    font-weight: 400;
    text-align: left;
}}
QPushButton#NavButton:hover {{
    background-color: #141923;
}}
QPushButton#NavButton:checked {{
    background-color: {ACCENT_DIM};
    color: {TEXT};
    font-weight: 600;
}}
QPushButton#RailTab {{
    background-color: transparent;
    border: none;
    border-radius: 0px;
    padding: 0px 0px 10px 0px;
    color: {TEXT_MUTED};
    font-size: 11px;
    font-weight: 400;
    text-align: left;
}}
QPushButton#RailTab:hover {{
    color: {TEXT};
}}
QPushButton#RailTab:checked {{
    color: {TEXT};
    font-weight: 600;
    border-bottom: 2px solid {ACCENT};
}}
QPushButton#Chip {{
    background-color: transparent;
    border: 1px solid {BORDER};
    border-radius: 14px;
    padding: 5px 10px;
    color: {TEXT_MUTED};
    font-size: 10px;
    font-weight: 600;
}}
QPushButton#Chip:hover {{
    border-color: {BORDER_STRONG};
    color: {TEXT};
}}
QPushButton#Chip:checked {{
    background-color: {ACCENT_DIM};
    border-color: {ACCENT};
    color: {ACCENT};
}}
QPushButton#PresetChip {{
    background-color: {INNER_BG};
    border: 1px solid {BORDER};
    border-radius: 7px;
    padding: 8px 12px;
    color: {TEXT};
    font-size: 10px;
    font-weight: 600;
}}
QPushButton#PresetChip:hover {{
    border-color: {BORDER_STRONG};
}}
QPushButton#PresetChip:checked {{
    background-color: {ACCENT_DIM};
    border-color: {ACCENT};
    color: {ACCENT};
}}
QPushButton#SegmentedButton {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 6px 12px;
    color: {TEXT_MUTED};
    font-size: 10px;
    font-weight: 600;
}}
QPushButton#SegmentedButton:hover {{
    color: {TEXT};
}}
QPushButton#SegmentedButton:checked {{
    background-color: {CARD_BG};
    border: 1px solid {BORDER_STRONG};
    color: {TEXT};
}}
QPushButton#AnchorButton {{
    background-color: {CARD_BG};
    border: 1px solid {BORDER_STRONG};
    border-radius: 5px;
    padding: 0px;
}}
QPushButton#AnchorButton:hover {{
    border-color: {ACCENT_BORDER};
}}
QPushButton#AnchorButton:checked {{
    background-color: {ACCENT_DIM};
    border: 1px solid {ACCENT};
}}
QPushButton#RowButton {{
    background-color: {INNER_BG};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 10px 14px;
    color: {TEXT_MUTED};
    font-size: 11px;
    font-weight: 600;
    text-align: left;
}}
QPushButton#RowButton:hover {{
    border-color: {BORDER_STRONG};
    color: {TEXT};
}}
QPushButton#LinkButton {{
    background: transparent;
    border: none;
    padding: 0px;
    color: {ACCENT};
    font-size: 9px;
    font-weight: 600;
    text-align: left;
}}
QPushButton#OverlayRow {{
    background-color: {INNER_BG};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 0px;
    color: {TEXT};
    font-size: 11px;
    font-weight: 400;
    text-align: left;
}}
QPushButton#SettingsButton {{
    background-color: transparent;
    border: none;
    border-radius: 8px;
    padding: 6px 8px;
    color: {TEXT_MUTED};
    font-size: 11px;
    font-weight: 400;
    text-align: left;
}}
QPushButton#SettingsButton:hover {{
    background-color: #141923;
    color: {TEXT};
}}
QComboBox {{
    background-color: {INNER_BG};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 8px 28px 8px 11px;
    color: {TEXT};
    font-size: 11px;
}}
QComboBox:hover {{
    border-color: {BORDER_STRONG};
}}
QComboBox::drop-down {{
    border: none;
    width: 26px;
}}
QComboBox::down-arrow {{
    image: none;
    width: 0px;
    height: 0px;
}}
QComboBox QAbstractItemView {{
    background-color: {INNER_BG};
    border: 1px solid {BORDER_STRONG};
    selection-background-color: {ACCENT_DIM};
    selection-color: {ACCENT};
    color: {TEXT};
    outline: none;
    padding: 4px;
}}
QComboBox#FieldCombo {{
    background-color: transparent;
    border: none;
    padding: 8px 26px 8px 4px;
    color: {TEXT};
    font-size: 11px;
}}
QComboBox#FieldCombo:hover {{
    border: none;
}}
QLineEdit {{
    background-color: {INNER_BG};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 8px 11px;
    color: {TEXT};
    font-size: 11px;
    selection-background-color: {ACCENT_BORDER};
}}
QLineEdit:focus {{
    border-color: {ACCENT_BORDER};
}}
QScrollArea {{
    border: none;
    background-color: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 6px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {BORDER_STRONG};
    border-radius: 3px;
    min-height: 28px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QSlider::groove:horizontal {{
    height: 4px;
    background: {BORDER};
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {ACCENT};
    border-radius: 2px;
}}
QSlider::add-page:horizontal {{
    background: {BORDER};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: {TEXT};
    border: 1px solid {TEXT};
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 7px;
}}
QSlider::handle:horizontal:hover {{
    background: #ffffff;
    border-color: #ffffff;
}}
QSlider::sub-page:horizontal:disabled {{
    background: #2a3140;
}}
QSlider::handle:horizontal:disabled {{
    background: #596273;
    border-color: #596273;
}}
QToolTip {{
    background-color: {INNER_BG};
    color: {TEXT};
    border: 1px solid {BORDER_STRONG};
    padding: 4px 8px;
}}
QDialog {{
    background-color: {BG};
}}
"""

# Legacy alias used by older imports and external scripts.
DARK_STYLE = DARK_STYLE
