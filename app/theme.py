"""主题：颜色令牌、QSS、SVG 线性图标。

界面用「深色为主 + 亮色可切」的两套令牌，QSS 由令牌生成，
切换主题只需要重新 apply 一次，不用重启。
"""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

# ---------------------------------------------------------------- 颜色令牌
DARK = {
    "bg": "#0B0E14",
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

GLASS = {
    "bg": "#0B1224",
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
}

FONT = "'Microsoft YaHei UI', 'Segoe UI', 'PingFang SC', sans-serif"
MONO = "'Cascadia Mono', 'Consolas', 'JetBrains Mono', monospace"


def qss(tokens: dict) -> str:
    t = tokens
    glass = bool(t.get("glass"))
    root_bg = (
        "qlineargradient(x1:0, y1:0, x2:1, y2:1,"
        " stop:0 #0A1024, stop:0.45 #121A33, stop:1 #1D1538)"
        if glass
        else t["bg"]
    )
    content_bg = "transparent" if glass else t["bg"]
    card_bg = (
        "qlineargradient(x1:0, y1:0, x2:0, y2:1,"
        " stop:0 rgba(255,255,255,0.13), stop:1 rgba(255,255,255,0.05))"
        if glass
        else t["surface"]
    )
    card_border = "rgba(255, 255, 255, 0.18)" if glass else t["border"]
    card_radius = 18 if glass else 14
    soft_bg = "rgba(255, 255, 255, 0.06)" if glass else t["surface_2"]
    soft_border = "rgba(255, 255, 255, 0.10)" if glass else t["border_soft"]
    soft_radius = 14 if glass else 12
    sidebar_bg = "rgba(10, 16, 28, 0.50)" if glass else t["sidebar"]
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
    background: {t['surface_2']};
    border: 1px solid {t['border']};
    border-radius: 9px;
    padding: 0 16px;
    min-height: 34px;
    color: {t['text']};
}}
QPushButton:hover {{ border-color: {t['accent']}; color: {t['accent']}; }}
QPushButton:pressed {{ background: {t['accent_soft']}; }}
QPushButton:disabled {{ color: {t['muted']}; border-color: {t['border_soft']}; }}

QPushButton[class="primary"] {{
    background: {t['accent']};
    border: 1px solid {t['accent']};
    color: #FFFFFF;
    font-weight: 600;
}}
QPushButton[class="primary"]:hover {{ background: {t['accent_hover']}; border-color: {t['accent_hover']}; }}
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
    border-radius: 7px;
    color: {t['muted']};
    padding: 0 16px;
    min-height: 28px;
    font-size: 12px;
}}
QPushButton[class="seg"]:hover {{ color: {t['text']}; }}
QPushButton[class="seg"]:checked {{
    background: {t['accent']};
    color: #FFFFFF;
    font-weight: 600;
}}

QToolButton#NavItem {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 0 12px;
    color: {t['muted']};
    text-align: left;
    font-size: 13px;
    min-height: 38px;
}}
QToolButton#NavItem:hover {{
    background: {t['surface_2']};
    color: {t['text']};
}}
QToolButton#NavItem:checked {{
    background: {t['accent_soft']};
    color: {t['text']};
    border: 1px solid rgba(91,140,255,0.35);
    font-weight: 600;
}}

QLineEdit, QComboBox, QSpinBox {{
    background: {t['input_bg']};
    border: 1px solid {t['border']};
    border-radius: 8px;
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
QCheckBox {{ spacing: 8px; color: {t['text_dim']}; }}
QCheckBox::indicator {{
    width: 16px; height: 16px;
    border: 1px solid {t['border']};
    border-radius: 4px;
    background: {t['input_bg']};
}}
QCheckBox::indicator:checked {{
    background: {t['accent']};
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
    tokens = {"dark": DARK, "light": LIGHT, "glass": GLASS}.get(mode, DARK)
    app.setStyleSheet(qss(tokens))
    return tokens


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


def shadow_color(tokens: dict) -> QColor:
    return QColor(0, 0, 0, 110 if tokens is DARK else 30)
