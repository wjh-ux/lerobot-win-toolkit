"""主题：颜色令牌、QSS、SVG 线性图标。

界面用「深色为主 + 亮色可切」的两套令牌，QSS 由令牌生成，
切换主题只需要重新 apply 一次，不用重启。
"""

from __future__ import annotations

import math

from PySide6.QtCore import QByteArray, QEvent, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPixmap, QRadialGradient
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QWidget

# ---------------------------------------------------------------- 颜色令牌
DARK = {
    "bg": "#0B0E14",
    "dialog_bg": "#141B28",
    "sidebar": "#0E1219",
    "surface": "#131925",
    "surface_2": "#182031",
    "surface_hover": "#1A2334",
    "border": "#232C3D",
    "border_soft": "#1B2333",
    "text": "#E8EDF7",
    "text_dim": "#B7C1D4",
    "muted": "#7F8BA3",
    "accent": "#5B8CFF",
    "accent_hover": "#7AA2FF",
    "accent_soft": "rgba(91, 140, 255, 0.14)",
    "violet": "#9B7CFF",
    "success": "#3DDC97",
    "warn": "#F5B424",
    "danger": "#FF6B6B",
    "log_bg": "#070A10",
    "log_text": "#C6D2E6",
    "input_bg": "#0C1119",
    "shadow": "rgba(0, 0, 0, 0.45)",
}

LIGHT = {
    "bg": "#F3F5FA",
    "dialog_bg": "#FFFFFF",
    "sidebar": "#FFFFFF",
    "surface": "#FFFFFF",
    "surface_2": "#F7F9FD",
    "surface_hover": "#F0F4FC",
    "border": "#E1E7F2",
    "border_soft": "#EDF1F8",
    "text": "#18202F",
    "text_dim": "#3C4A61",
    "muted": "#6B7A93",
    "accent": "#2F6BFF",
    "accent_hover": "#4A80FF",
    "accent_soft": "rgba(47, 107, 255, 0.10)",
    "violet": "#7C5CFF",
    "success": "#12A46B",
    "warn": "#B7791F",
    "danger": "#D93B3B",
    "log_bg": "#0B0F16",
    "log_text": "#D6DEEB",
    "input_bg": "#FFFFFF",
    "shadow": "rgba(15, 30, 60, 0.10)",
}

GLASS_DARK = {
    "bg": "#0B1224",
    "dialog_bg": "#121A2E",
    "sidebar": "rgba(12, 18, 32, 0.55)",
    "surface": "rgba(255, 255, 255, 0.07)",
    "surface_2": "rgba(255, 255, 255, 0.05)",
    "surface_hover": "rgba(255, 255, 255, 0.12)",
    "border": "rgba(255, 255, 255, 0.16)",
    "border_soft": "rgba(255, 255, 255, 0.10)",
    "text": "#ECF3FF",
    "text_dim": "#C3D0E6",
    "muted": "#8FA0BD",
    "accent": "#7CC7FF",
    "accent_hover": "#9BD8FF",
    "accent_soft": "rgba(124, 199, 255, 0.16)",
    "violet": "#B79CFF",
    "success": "#5BE7B0",
    "warn": "#FFCF6B",
    "danger": "#FF8A8A",
    "log_bg": "rgba(6, 10, 18, 0.72)",
    "log_text": "#DCE6F7",
    "input_bg": "rgba(255, 255, 255, 0.06)",
    "shadow": "rgba(0, 0, 0, 0.55)",
    "glass": True,
    "aurora": True,
    "aurora_stops": [(0.0, "#070C1A"), (0.45, "#0E1730"), (1.0, "#1A1233")],
    "aurora_blobs": [
        "rgba(124, 199, 255, 0.42)",
        "rgba(183, 156, 255, 0.34)",
        "rgba(91, 231, 176, 0.24)",
        "rgba(255, 138, 216, 0.14)",
    ],
    "sheen": "rgba(255, 255, 255, 0.10)",
    "streak_alpha": 10,
    "noise_alpha": 10,
    "card_border": "rgba(255, 255, 255, 0.22)",
    "card_top": "rgba(255, 255, 255, 0.10)",
    "card_bottom": "rgba(255, 255, 255, 0.03)",
    "btn_bg": (
        "qlineargradient(x1:0, y1:0, x2:0, y2:1,"
        " stop:0 rgba(255,255,255,0.20), stop:1 rgba(255,255,255,0.07))"
    ),
    "btn_bg_hover": (
        "qlineargradient(x1:0, y1:0, x2:0, y2:1,"
        " stop:0 rgba(255,255,255,0.32), stop:1 rgba(255,255,255,0.12))"
    ),
    "btn_border": "rgba(255, 255, 255, 0.26)",
    "btn_top": "rgba(255, 255, 255, 0.50)",
    "seg_on": (
        "qlineargradient(x1:0, y1:0, x2:0, y2:1,"
        " stop:0 #4FA3F7, stop:1 #1F6FD0)"
    ),
    "primary_bg": (
        "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #6FBCFF, stop:1 #2C7BE5)"
    ),
    "field_bg": "rgba(255, 255, 255, 0.08)",
    "nav_hover": "rgba(255, 255, 255, 0.12)",
    "nav_on": "rgba(124, 199, 255, 0.28)",
    "nav_on_border": "rgba(124, 199, 255, 0.45)",
    "thumb_top": "#57ABFF",
    "thumb_bottom": "#1E6ED0",
}

GLASS_LIGHT = {
    "bg": "#EDF2FC",
    "dialog_bg": "#F8FAFF",
    "sidebar": "rgba(255, 255, 255, 0.55)",
    "surface": "rgba(255, 255, 255, 0.55)",
    "surface_2": "rgba(255, 255, 255, 0.40)",
    "surface_hover": "rgba(255, 255, 255, 0.78)",
    "border": "rgba(255, 255, 255, 0.80)",
    "border_soft": "rgba(255, 255, 255, 0.55)",
    "text": "#152036",
    "text_dim": "#33415C",
    "muted": "#5C6B85",
    "accent": "#3B7CFF",
    "accent_hover": "#5B92FF",
    "accent_soft": "rgba(59, 124, 255, 0.12)",
    "violet": "#7C5CFF",
    "success": "#0E9C67",
    "warn": "#B57A16",
    "danger": "#D93B3B",
    "log_bg": "rgba(11, 15, 22, 0.90)",
    "log_text": "#DCE6F7",
    "input_bg": "rgba(255, 255, 255, 0.70)",
    "shadow": "rgba(20, 40, 80, 0.14)",
    "glass": True,
    "aurora": True,
    "aurora_stops": [(0.0, "#F4F7FF"), (0.5, "#E9F0FF"), (1.0, "#F4EDFF")],
    "aurora_blobs": [
        "rgba(124, 163, 255, 0.55)",
        "rgba(199, 124, 255, 0.40)",
        "rgba(91, 231, 200, 0.34)",
        "rgba(255, 160, 220, 0.22)",
    ],
    "sheen": "rgba(255, 255, 255, 0.80)",
    "streak_alpha": 60,
    "noise_alpha": 16,
    "card_border": "rgba(255, 255, 255, 0.95)",
    "card_top": "rgba(255, 255, 255, 0.78)",
    "card_bottom": "rgba(255, 255, 255, 0.50)",
    "btn_bg": (
        "qlineargradient(x1:0, y1:0, x2:0, y2:1,"
        " stop:0 rgba(255,255,255,0.95), stop:1 rgba(255,255,255,0.62))"
    ),
    "btn_bg_hover": (
        "qlineargradient(x1:0, y1:0, x2:0, y2:1,"
        " stop:0 rgba(255,255,255,1.0), stop:1 rgba(255,255,255,0.78))"
    ),
    "btn_border": "rgba(255, 255, 255, 0.95)",
    "btn_top": "rgba(255, 255, 255, 1.0)",
    "seg_on": (
        "qlineargradient(x1:0, y1:0, x2:0, y2:1,"
        " stop:0 #5B92FF, stop:1 #2F6BFF)"
    ),
    "primary_bg": (
        "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #6AA0FF, stop:1 #2F6BFF)"
    ),
    "field_bg": "rgba(255, 255, 255, 0.78)",
    "nav_hover": "rgba(255, 255, 255, 0.70)",
    "nav_on": "rgba(59, 124, 255, 0.20)",
    "nav_on_border": "rgba(59, 124, 255, 0.40)",
    "thumb_top": "#6AA0FF",
    "thumb_bottom": "#2F6BFF",
}

FONT = "'Microsoft YaHei UI', 'Segoe UI', 'PingFang SC', sans-serif"
MONO = "'Cascadia Mono', 'Consolas', 'JetBrains Mono', monospace"


def qss(tokens: dict) -> str:
    t = tokens
    glass = bool(t.get("glass"))
    root_bg = "transparent" if glass else t["bg"]
    content_bg = "transparent" if glass else t["bg"]
    card_bg = (
        "qlineargradient(x1:0, y1:0, x2:0, y2:1,"
        f" stop:0 {t.get('card_top', 'rgba(255,255,255,0.10)')},"
        f" stop:1 {t.get('card_bottom', 'rgba(255,255,255,0.03)')})"
        if glass
        else t["surface"]
    )
    card_border = (
        t.get("card_border", "rgba(255, 255, 255, 0.30)") if glass else t["border"]
    )
    card_radius = 20 if glass else 14
    card_top = f"border-top: 1px solid {t.get('sheen', card_border)};" if glass else ""
    nav_color = t["text_dim"] if glass else t["muted"]
    if glass:
        btn_bg = t["btn_bg"]
        btn_hover = t["btn_bg_hover"]
        btn_border = t["btn_border"]
        btn_top = t["btn_top"]
        btn_radius = 11
        seg_on = t["seg_on"]
        primary_bg = t["primary_bg"]
        field_bg = t["field_bg"]
        nav_hover = t["nav_hover"]
        nav_on = t["nav_on"]
        nav_on_border = t["nav_on_border"]
    else:
        btn_bg = t["surface_2"]
        btn_hover = t["surface_hover"]
        btn_border = t["border"]
        btn_top = t["border_soft"]
        btn_radius = 9
        seg_on = t["accent"]
        primary_bg = t["accent"]
        field_bg = t["input_bg"]
        nav_hover = t["surface_2"]
        nav_on = t["accent_soft"]
        nav_on_border = "rgba(91,140,255,0.35)"
    soft_bg = "rgba(255, 255, 255, 0.06)" if glass else t["surface_2"]
    soft_border = "rgba(255, 255, 255, 0.10)" if glass else t["border_soft"]
    soft_radius = 14 if glass else 12
    # 深浅玻璃的 sidebar 色各自在 token 里（暗 rgba(12,18,32,.55) / 浅 rgba(255,255,255,.55)），
    # 这里别再写死深色，否则浅色玻璃侧栏发黑。
    sidebar_bg = t["sidebar"]
    return f"""
* {{
    font-family: {FONT};
    outline: none;
}}
QWidget {{
    color: {t['text']};
    font-size: 13px;
}}
#Root {{ background: {root_bg}; }}
#Sidebar {{ background: {sidebar_bg}; border-right: 1px solid {t['border']}; }}
#Content {{ background: {content_bg}; }}
#BrandMark {{ border-radius: 11px; }}
#BrandTitle {{ font-size: 15px; font-weight: 600; color: {t['text']}; }}
#BrandSub {{ font-size: 11px; color: {t['muted']}; }}
#PageTitle {{ font-size: 22px; font-weight: 600; }}
#PageSub {{ font-size: 12px; color: {t['muted']}; }}
#SectionTitle {{ font-size: 13px; font-weight: 600; color: {t['text_dim']}; }}
#Muted {{ color: {t['muted']}; }}
#Tiny {{ font-size: 11px; color: {t['muted']}; }}
#Mono {{ font-family: {MONO}; }}

QFrame[class="card"] {{
    background: {card_bg};
    border: 1px solid {card_border};
    {card_top}
    border-radius: {card_radius}px;
}}
QFrame[class="card"][clickable="true"]:hover {{
    border: 1px solid {t['accent']};
    background: {t['surface_hover']};
}}
QFrame[class="soft"] {{
    background: {soft_bg};
    border: 1px solid {soft_border};
    border-radius: {soft_radius}px;
}}
QFrame[class="divider"] {{ background: {t['border']}; max-height: 1px; border: none; }}

QLabel[class="h1"] {{ font-size: 22px; font-weight: 600; }}
QLabel[class="h2"] {{ font-size: 15px; font-weight: 600; }}
QLabel[class="body"] {{ color: {t['text_dim']}; }}
QLabel[class="muted"] {{ color: {t['muted']}; }}
QLabel[class="kicker"] {{ color: {t['muted']}; font-size: 11px; letter-spacing: 1px; }}

QPushButton {{
    background: {btn_bg};
    border: 1px solid {btn_border};
    border-top: 1px solid {btn_top};
    border-radius: {btn_radius}px;
    padding: 0 16px;
    min-height: 34px;
    color: {t['text']};
}}
QPushButton:hover {{ background: {btn_hover}; border-color: {t['accent']}; color: {t['accent']}; }}
QPushButton:pressed {{ background: {t['accent_soft']}; }}
QPushButton:disabled {{ color: {t['muted']}; border-color: {t['border_soft']}; }}

QPushButton[class="primary"] {{
    background: {primary_bg};
    border: 1px solid {btn_border};
    border-top: 1px solid {btn_top};
    color: #FFFFFF;
    font-weight: 600;
}}
QPushButton[class="primary"]:hover {{ background: {t['accent_hover']}; border-color: {t['accent_hover']}; color: #FFFFFF; }}
QPushButton[class="primary"]:pressed {{ background: {t['accent']}; }}
QPushButton[class="primary"]:disabled {{ background: {t['surface_2']}; color: {t['muted']}; border-color: {t['border']}; }}

QPushButton[class="secondary"] {{
    background: transparent;
    border: 1px solid {t['border']};
}}
QPushButton[class="ghost"] {{
    background: transparent;
    border: 1px solid transparent;
    color: {t['muted']};
}}
QPushButton[class="ghost"]:hover {{ color: {t['accent']}; background: {t['accent_soft']}; }}
QPushButton[class="danger"] {{
    background: transparent;
    border: 1px solid {t['border']};
    color: {t['danger']};
}}
QPushButton[class="danger"]:hover {{ border-color: {t['danger']}; background: rgba(255,107,107,0.08); }}
QPushButton[class="danger"]:disabled {{ color: {t['muted']}; border-color: {t['border_soft']}; }}

QPushButton[class="seg"] {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: {max(7, btn_radius - 3)}px;
    color: {t['muted']};
    padding: 0 16px;
    min-height: 28px;
    font-size: 12px;
}}
QPushButton[class="seg"]:hover {{ color: {t['text']}; background: {btn_bg}; }}
QPushButton[class="seg"]:checked {{
    background: {seg_on};
    border: 1px solid {btn_border};
    border-top: 1px solid {btn_top};
    color: #FFFFFF;
    font-weight: 600;
}}
QPushButton[class="seg"]:checked:hover {{
    background: {seg_on};
    color: #FFFFFF;
}}

QToolButton#NavItem {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: {btn_radius}px;
    padding: 0 12px;
    color: {nav_color};
    text-align: left;
    font-size: 13px;
    min-height: 38px;
}}
QToolButton#NavItem:hover {{
    background: {nav_hover};
    color: {t['text']};
}}
QToolButton#NavItem:checked {{
    background: {nav_on};
    color: {t['text']};
    border: 1px solid {nav_on_border};
    border-top: 1px solid {btn_top};
    font-weight: 600;
}}

QLineEdit, QComboBox, QSpinBox {{
    background: {field_bg};
    border: 1px solid {btn_border};
    border-top: 1px solid {btn_top};
    border-radius: {max(8, btn_radius - 2)}px;
    padding: 6px 10px;
    min-height: 22px;
    selection-background-color: {t['accent']};
    selection-color: #FFFFFF;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {t['accent']}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background: {t['surface']};
    border: 1px solid {t['border']};
    selection-background-color: {t['accent_soft']};
    selection-color: {t['text']};
    padding: 4px;
}}
QAbstractItemView {{
    background: {t['surface']};
    color: {t['text']};
    border: 1px solid {t['border']};
    selection-background-color: {t['accent_soft']};
    selection-color: {t['text']};
    outline: none;
    padding: 4px;
}}
QMessageBox {{
    background: {t.get('dialog_bg', t['surface'])};
}}
QMessageBox QLabel {{
    color: {t['text']};
    background: transparent;
    font-size: 13px;
}}
QMessageBox QPushButton {{
    min-width: 78px;
    min-height: 30px;
}}

QCheckBox {{ spacing: 8px; color: {t['text_dim']}; }}
QCheckBox::indicator {{
    width: 16px; height: 16px;
    border: 1px solid {btn_border};
    border-top: 1px solid {btn_top};
    border-radius: 5px;
    background: {field_bg};
}}
QCheckBox::indicator:checked {{
    background: {seg_on};
    border-color: {t['accent']};
}}

QPlainTextEdit#Log {{
    background: {t['log_bg']};
    color: {t['log_text']};
    font-family: {MONO};
    font-size: 12px;
    border: none;
    padding: 10px 12px;
    selection-background-color: {t['accent']};
}}
QLineEdit#LogInput {{
    background: {t['input_bg']};
    font-family: {MONO};
    font-size: 12px;
}}

QSlider::groove:horizontal {{
    height: 6px;
    background: {t['border_soft']};
    border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background: {t['accent']};
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 8px;
    background: {t['accent']};
    border: 2px solid rgba(255,255,255,0.55);
}}
QSlider::handle:horizontal:hover {{
    background: {t['accent_hover']};
}}

QProgressBar {{
    background: {t['border_soft']};
    border: none;
    border-radius: 3px;
    max-height: 6px;
    min-height: 6px;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 {t['accent']}, stop:1 {t['violet']});
    border-radius: 3px;
}}

QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['border']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t['muted']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {t['border']}; border-radius: 4px; min-width: 30px; }}

QTableWidget {{
    background: transparent;
    border: none;
    gridline-color: {t['border_soft']};
    selection-background-color: {t['accent_soft']};
    selection-color: {t['text']};
}}
QHeaderView::section {{
    background: transparent;
    color: {t['muted']};
    border: none;
    border-bottom: 1px solid {t['border']};
    padding: 8px 6px;
    font-size: 11px;
}}
QTableWidget::item {{ padding: 6px; border-bottom: 1px solid {t['border_soft']}; }}

QToolTip {{
    background: {t['surface']};
    color: {t['text']};
    border: 1px solid {t['border']};
    padding: 6px 8px;
    border-radius: 6px;
}}
QMenu {{
    background: {t['surface']};
    border: 1px solid {t['border']};
    padding: 6px;
}}
QMenu::item {{ padding: 7px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t['accent_soft']}; }}
"""


# ---------------------------------------------------------------- SVG 图标
# Feather 风格的路径，stroke 由调用方着色
_ICONS = {
    "home": '<path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M9 22V12h6v10"/>',
    "download": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="M7 10l5 5 5-5"/><path d="M12 15V3"/>',
    "check": '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><path d="M22 4L12 14.01l-3-3"/>',
    "cpu": '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/>'
           '<path d="M9 1v3M15 1v3M9 20v3M15 20v3M1 9h3M1 15h3M20 9h3M20 15h3"/>',
    "arm": '<path d="M6 3v6a4 4 0 0 0 4 4h4a4 4 0 0 1 4 4v4"/>'
           '<circle cx="6" cy="3" r="2"/><circle cx="18" cy="21" r="2"/>',
    "play": '<circle cx="12" cy="12" r="10"/><path d="M10 8l6 4-6 4z"/>',
    "layers": '<path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/>',
    "sliders": '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3"/>'
               '<path d="M1 14h6M9 8h6M17 16h6"/>',
    "terminal": '<path d="M4 17l6-6-6-6"/><path d="M12 19h8"/>',
    "info": '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>',
    "refresh": '<path d="M23 4v6h-6M1 20v-6h6"/>'
               '<path d="M3.5 9a9 9 0 0 1 14.9-3.4L23 10M1 14l4.6 4.4A9 9 0 0 0 20.5 15"/>',
    "folder": '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>',
    "camera": '<path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/>'
              '<circle cx="12" cy="13" r="4"/>',
    "link": '<path d="M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1"/>'
            '<path d="M14 11a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/>',
    "zap": '<path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/>',
    "trash": '<path d="M3 6h18M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>',
    "copy": '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    "chevron": '<path d="M9 18l6-6-6-6"/>',
    "x": '<path d="M18 6L6 18M6 6l12 12"/>',
    "maximize": '<path d="M8 3H5a2 2 0 0 0-2 2v3M21 8V5a2 2 0 0 0-2-2h-3M3 16v3a2 2 0 0 0 2 2h3M16 21h3a2 2 0 0 0 2-2v-3"/>',
    "minimize": '<path d="M4 12h16"/>',
}


def render_icon(name: str, color: str, size: int = 20, stroke: float = 1.8) -> QPixmap:
    """把 SVG 路径渲染成指定颜色的 QPixmap（带 devicePixelRatio 处理）。"""
    path = _ICONS.get(name, _ICONS["info"])
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="{stroke}" '
        f'stroke-linecap="round" stroke-linejoin="round">{path}</svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pix


def icon(name: str, color: str, size: int = 20) -> QIcon:
    return QIcon(render_icon(name, color, size))


def apply_theme(app, mode: str) -> dict:
    tokens = {
        "dark": DARK,
        "light": LIGHT,
        "glass": GLASS_DARK,
        "glass_light": GLASS_LIGHT,
    }.get(mode, DARK)
    app.setStyleSheet(qss(tokens))
    try:
        app._dsh_tokens = tokens
    except Exception:
        pass
    return tokens


def enable_acrylic(window, color: str = "#0B1224", alpha: int = 150, enabled: bool = True) -> None:
    """Windows 亚克力模糊：让窗口背景真正"透"出去，而不是整窗半透明。

    用未公开的 SetWindowCompositionAttribute(WCA_ACCENT_POLICY)。
    失败就静默跳过，调用方自己决定是否退回不透明。
    """
    try:
        import ctypes

        class ACCENTPOLICY(ctypes.Structure):
            _fields_ = [
                ("AccentState", ctypes.c_int),
                ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_uint),
                ("AnimationId", ctypes.c_int),
            ]

        class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
            _fields_ = [
                ("Attribute", ctypes.c_int),
                ("Data", ctypes.c_void_p),
                ("SizeOfData", ctypes.c_size_t),
            ]

        accent = ACCENTPOLICY()
        accent.AccentState = 4 if enabled else 0  # ACRYLICBLURBEHIND / DISABLED
        accent.AccentFlags = 2
        q = QColor(color)
        a = alpha if enabled else 0
        accent.GradientColor = (a << 24) | (q.blue() << 16) | (q.green() << 8) | q.red()

        data = WINDOWCOMPOSITIONATTRIBDATA()
        data.Attribute = 19  # WCA_ACCENT_POLICY
        data.Data = ctypes.cast(ctypes.pointer(accent), ctypes.c_void_p)
        data.SizeOfData = ctypes.sizeof(accent)
        ctypes.windll.user32.SetWindowCompositionAttribute(int(window.winId()), ctypes.byref(data))
    except Exception:
        pass


def set_dark_title_bar(window, dark: bool = True) -> None:
    """Windows 10/11 的深色标题栏；失败就静默跳过（不影响功能）。"""
    try:
        import ctypes

        hwnd = int(window.winId())
        value = ctypes.c_int(1 if dark else 0)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE 及旧编号
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)
            )
        # 标题栏与边框颜色（Win11 22H2+），失败无妨
        if dark:
            for attr, color in ((35, 0x0B0E14), (34, 0x0E1219)):
                c = ctypes.c_int(color)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(c), ctypes.sizeof(c))
    except Exception:
        pass


def css_color(spec) -> QColor:
    """把 #RRGGBB / rgba(r,g,b,a) 统一转成 QColor。

    Qt 的 QColor 不认 CSS 的 rgba() 字符串（会得到 invalid/黑色），
    而令牌里大量用 rgba() 表达半透明，所以这里自己解析。
    """
    s = str(spec).strip()
    if s.startswith("rgba(") and s.endswith(")"):
        parts = [p.strip() for p in s[5:-1].split(",")]
        if len(parts) == 4:
            try:
                return QColor(
                    int(float(parts[0])),
                    int(float(parts[1])),
                    int(float(parts[2])),
                    int(float(parts[3]) * 255),
                )
            except ValueError:
                pass
    if s.startswith("rgb(") and s.endswith(")"):
        parts = [p.strip() for p in s[4:-1].split(",")]
        if len(parts) == 3:
            try:
                return QColor(int(float(parts[0])), int(float(parts[1])), int(float(parts[2])))
            except ValueError:
                pass
    return QColor(s)


class AuroraRoot(QWidget):
    """主窗口背景：玻璃主题下画缓慢移动的光斑；普通主题就是纯色底。"""

    def __init__(self, tokens: dict, parent=None):
        super().__init__(parent)
        self.setObjectName("Root")
        self.tokens = tokens
        self._phase = 0.0
        self._mouse = QPointF(0.5, 0.5)
        self._offset = QPointF(0.0, 0.0)
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)  # 全局鼠标位置，用来做视差

    def eventFilter(self, obj, event):  # noqa: N802
        if event.type() == QEvent.Type.MouseMove and self.tokens.get("aurora"):
            try:
                pos = self.mapFromGlobal(event.globalPosition().toPoint())
                self._mouse = QPointF(
                    min(1.0, max(0.0, pos.x() / max(1, self.width()))),
                    min(1.0, max(0.0, pos.y() / max(1, self.height()))),
                )
            except Exception:
                pass
        return False

    def _tick(self):
        if not self.tokens.get("aurora"):
            return
        self._phase += 0.0045  # 一圈大约 55 秒，够慢
        # 鼠标视差：光斑整体朝鼠标方向偏最多 ±12% 窗口，平滑跟随
        target_x = (self._mouse.x() - 0.5) * 0.24 * self.width()
        target_y = (self._mouse.y() - 0.5) * 0.24 * self.height()
        self._offset.setX(self._offset.x() + (target_x - self._offset.x()) * 0.05)
        self._offset.setY(self._offset.y() + (target_y - self._offset.y()) * 0.05)
        self.update()

    def set_tokens(self, tokens: dict):
        self.tokens = tokens
        self.update()

    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        t = self.tokens
        if not t.get("aurora"):
            painter.fillRect(self.rect(), QColor(t.get("bg", "#0B0E14")))
            return
        base = QLinearGradient(0, 0, rect.width(), rect.height())
        for pos, col in t.get("aurora_stops", []):
            c = QColor(col)
            if t.get("aurora"):
                c.setAlpha(170)  # 留一点透明给窗口背后的亚克力模糊
            base.setColorAt(float(pos), c)
        painter.fillRect(self.rect(), base)
        span = max(rect.width(), rect.height())
        intensity = float(t.get("intensity", 1.0))
        for i, col in enumerate(t.get("aurora_blobs", [])):
            c = css_color(col)
            c.setAlpha(max(0, min(255, int(c.alpha() * intensity))))
            cx = rect.width() * (
                0.5 + 0.50 * math.sin(self._phase * (0.80 + i * 0.19) + i * 2.0)
            )
            cy = rect.height() * (
                0.5 + 0.42 * math.cos(self._phase * (0.62 + i * 0.15) + i * 1.3)
            )
            # 不同光斑视差系数不同，鼠标移动时会有层次
            parallax = 0.55 + 0.20 * i
            cx += self._offset.x() * parallax
            cy += self._offset.y() * parallax
            radius = span * (0.62 + 0.09 * math.sin(self._phase * 0.7 + i))
            grad = QRadialGradient(QPointF(cx, cy), radius)
            grad.setColorAt(0.0, c)
            mid = QColor(c)
            mid.setAlpha(int(c.alpha() * 0.45))
            grad.setColorAt(0.55, mid)
            edge = QColor(c)
            edge.setAlpha(0)
            grad.setColorAt(1.0, edge)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(grad)
            painter.drawEllipse(QPointF(cx, cy), radius, radius)


def shadow_color(tokens: dict) -> QColor:
    return QColor(0, 0, 0, 110 if tokens is DARK else 30)
