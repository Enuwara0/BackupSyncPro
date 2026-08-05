"""
theme.py — Master Theme Manager
Premium dark-tech aesthetic: matte black finishes, neon-cyan accents.

Strategy:
  • QPalette  → safe global colour inheritance (no geometry side-effects)
  • QSS       → targeted overrides only (object-names or pseudo-elements).
                NEVER adds padding/margin to bare class selectors like QPushButton.
"""

from PyQt6.QtGui import QColor, QFont, QPalette
from PyQt6.QtWidgets import QApplication


class ThemeManager:
    # ══════════════════════════════════════════════════════════════
    #  Colour tokens
    # ══════════════════════════════════════════════════════════════
    THEMES: dict = {
        "dark": {
            # Backgrounds
            "BG":           "#0d0d0d",   # deepest matte-black canvas
            "SURFACE":      "#1a1a1a",   # panel / card surface
            "SURFACE2":     "#222222",   # elevated surface (inputs, dropdowns)
            "BORDER":       "#2d2d2d",   # subtle dividers
            # Text
            "TEXT":         "#e8eaed",   # off-white, easy on eyes
            "SUBTEXT":      "#7a8294",   # muted / secondary text
            # Accents
            "ACCENT":       "#00ffff",   # neon cyan – primary CTA
            "ACCENT_HOVER": "#00cccc",   # dimmed hover
            "ACCENT_DIM":   "rgba(0,255,255,0.08)",
            # Semantic
            "SUCCESS":      "#00e096",
            "DANGER":       "#ff4f6a",
            "WARNING":      "#ffb830",
            # Button helpers
            "BTN_BG":       "#202020",
            "BTN_HOVER":    "#2b2b2b",
            "BTN_PRESSED":  "#191919",
            "BTN_BORDER":   "#363636",
            "PRIMARY_FG":   "#0d0d0d",   # text on cyan button
        },
        "light": {
            "BG":           "#f0f2f5",
            "SURFACE":      "#ffffff",
            "SURFACE2":     "#f7f8fa",
            "BORDER":       "#dde1e7",
            "TEXT":         "#1a1a2e",
            "SUBTEXT":      "#5a6275",
            "ACCENT":       "#007acc",
            "ACCENT_HOVER": "#005fa3",
            "ACCENT_DIM":   "rgba(0,122,204,0.08)",
            "SUCCESS":      "#00875a",
            "DANGER":       "#d93025",
            "WARNING":      "#e37400",
            "BTN_BG":       "#ffffff",
            "BTN_HOVER":    "#eef1f5",
            "BTN_PRESSED":  "#e1e5eb",
            "BTN_BORDER":   "#c8cdd5",
            "PRIMARY_FG":   "#ffffff",
        },
    }

    # ══════════════════════════════════════════════════════════════
    #  Public API
    # ══════════════════════════════════════════════════════════════
    @classmethod
    def get_font(cls, size: int = 10, bold: bool = False, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
        """Return a copy of the application global font with specified size and weight, avoiding MS Sans Serif GDI fallback errors."""
        font = QFont(QApplication.font())
        font.setPointSize(size)
        if bold:
            font.setBold(True)
        elif weight != QFont.Weight.Normal:
            font.setWeight(weight)
        return font

    @classmethod
    def apply_theme(cls, app: QApplication, theme_name: str) -> None:
        """Apply palette + QSS. Safe — never breaks widget geometry."""
        if theme_name not in cls.THEMES:
            theme_name = "dark"
        c = cls.THEMES[theme_name]
        cls._apply_palette(app, c)
        app.setStyleSheet(cls._build_qss(c))

    # ══════════════════════════════════════════════════════════════
    #  QPalette — sets global colours without touching geometry
    # ══════════════════════════════════════════════════════════════
    @classmethod
    def _apply_palette(cls, app: QApplication, c: dict) -> None:
        p = QPalette()
        p.setColor(QPalette.ColorRole.Window,          QColor(c["BG"]))
        p.setColor(QPalette.ColorRole.WindowText,      QColor(c["TEXT"]))
        p.setColor(QPalette.ColorRole.Base,            QColor(c["SURFACE"]))
        p.setColor(QPalette.ColorRole.AlternateBase,   QColor(c["SURFACE2"]))
        p.setColor(QPalette.ColorRole.Text,            QColor(c["TEXT"]))
        p.setColor(QPalette.ColorRole.PlaceholderText, QColor(c["SUBTEXT"]))
        p.setColor(QPalette.ColorRole.Button,          QColor(c["BTN_BG"]))
        p.setColor(QPalette.ColorRole.ButtonText,      QColor(c["TEXT"]))
        p.setColor(QPalette.ColorRole.BrightText,      QColor(c["ACCENT"]))
        p.setColor(QPalette.ColorRole.Highlight,       QColor(c["ACCENT"]))
        p.setColor(QPalette.ColorRole.HighlightedText, QColor(c["PRIMARY_FG"]))
        p.setColor(QPalette.ColorRole.ToolTipBase,     QColor(c["SURFACE"]))
        p.setColor(QPalette.ColorRole.ToolTipText,     QColor(c["TEXT"]))
        p.setColor(QPalette.ColorRole.Mid,             QColor(c["BORDER"]))
        p.setColor(QPalette.ColorRole.Midlight,        QColor(c["SURFACE2"]))
        p.setColor(QPalette.ColorRole.Shadow,          QColor("#000000"))
        app.setPalette(p)

    # ══════════════════════════════════════════════════════════════
    #  QSS — targeted overrides only (no bare geometry resets)
    # ══════════════════════════════════════════════════════════════
    @classmethod
    def _build_qss(cls, c: dict) -> str:
        a  = c["ACCENT"]
        ah = c["ACCENT_HOVER"]
        ad = c["ACCENT_DIM"]
        return f"""

/* ── Windows & Dialogs ── */
QMainWindow, QDialog {{
    background-color: {c['BG']};
}}

/* ── Tooltips ── */
QToolTip {{
    background-color: {c['SURFACE2']};
    color: {c['TEXT']};
    border: 1px solid {c['BORDER']};
    border-radius: 4px;
    padding: 4px 8px;
}}

/* ── Named Labels ── */
QLabel#sectionLabel {{
    color: {c['SUBTEXT']};
    font-size: 10px;
    font-weight: bold;
    letter-spacing: 2px;
}}
QLabel#subtextLabel {{ color: {c['SUBTEXT']}; font-size: 12px; }}
QLabel#infoLabel    {{ color: {c['SUBTEXT']}; font-size: 11px; }}
QLabel#titleLabel   {{ color: {c['TEXT']};    font-size: 13px; font-weight: bold; }}
QLabel#accentLabel  {{ color: {a}; }}
QLabel#successLabel {{ color: {c['SUCCESS']}; font-size: 16px; }}

/* ── Menus ── */
QMenu {{
    background-color: {c['SURFACE2']};
    color: {c['TEXT']};
    border: 1px solid {c['BORDER']};
    border-radius: 6px;
    padding: 4px;
}}
QMenu::item {{
    background-color: transparent;
    color: {c['TEXT']};
    padding: 6px 24px 6px 12px;
    border-radius: 4px;
    border: 1px solid transparent;
}}
QMenu::item:selected {{
    background-color: {a};
    color: {c['PRIMARY_FG']};
    border: 1px solid {a};
}}
QMenu::item:disabled {{
    color: {c['SUBTEXT']};
    background-color: transparent;
}}
QMenu::separator {{
    height: 1px;
    background-color: {c['BORDER']};
    margin: 4px 8px;
}}

/* ── Tabs ── */
QTabWidget::pane {{
    border: 1px solid {c['BORDER']};
    border-radius: 8px;
    background-color: {c['SURFACE']};
}}
QTabBar::tab {{
    background: transparent;
    color: {c['SUBTEXT']};
    padding: 8px 22px;
    border: none;
    border-bottom: 2px solid transparent;
    margin-right: 4px;
    font-size: 13px;
}}
QTabBar::tab:selected {{
    color: {a};
    border-bottom: 2px solid {a};
    font-weight: bold;
}}
QTabBar::tab:hover:!selected {{
    color: {c['TEXT']};
    background-color: {ad};
}}

/* ── Standard Buttons ── */
QPushButton {{
    background-color: {c['SURFACE']};
    border: 1px solid {c['BORDER']};
    border-radius: 6px;
    padding: 7px 18px;
    color: {c['TEXT']};
}}
QPushButton:hover {{
    background-color: {c['BTN_HOVER']};
    border: 1px solid {a};
}}
QPushButton:pressed {{
    background-color: {c['BTN_PRESSED']};
}}
QPushButton:disabled {{
    color: {c['SUBTEXT']};
    background-color: {c['BG']};
    border: 1px solid {c['BORDER']};
}}

/* ── Settings Sidebar Nav ── */
QPushButton#sidebarNav {{
    background: transparent;
    border: none;
    border-left: 3px solid transparent;
    border-radius: 0px;
    text-align: left;
    padding: 10px 18px;
    color: {c['SUBTEXT']};
    font-size: 13px;
}}
QPushButton#sidebarNav:hover {{
    background-color: {ad};
    color: {c['TEXT']};
    border-left-color: {c['BORDER']};
}}
QPushButton#sidebarNav:checked {{
    background-color: {ad};
    color: {a};
    font-weight: bold;
    border-left: 3px solid {a};
}}

/* ── Primary / CTA Buttons ── */
QPushButton#primary {{
    background-color: {a};
    color: {c['PRIMARY_FG']};
    border: none;
    border-radius: 6px;
    padding: 8px 20px;
    font-weight: bold;
    font-size: 13px;
}}
QPushButton#primary:hover   {{ background-color: {ah}; }}
QPushButton#primary:pressed {{ background-color: {c['BORDER']}; }}
QPushButton#primary:disabled {{
    background-color: {c['BTN_BORDER']};
    color: {c['SUBTEXT']};
}}

/* ── Danger / Destructive Buttons ── */
QPushButton#danger {{
    background-color: transparent;
    color: {c['DANGER']};
    border: 1px solid {c['DANGER']};
    border-radius: 6px;
    padding: 7px 18px;
}}
QPushButton#danger:hover  {{ background-color: {c['DANGER']}; color: #ffffff; }}
QPushButton#danger:pressed {{ background-color: rgba(255,79,106,0.7); }}

/* ── Chip / Tag Buttons ── */
QPushButton#chip {{
    background-color: {c['SURFACE2']};
    color: {c['TEXT']};
    border: 1px solid {c['BORDER']};
    border-radius: 12px;
    padding: 3px 12px;
    font-size: 12px;
}}
QPushButton#chip:hover {{
    background-color: {c['DANGER']};
    border-color: {c['DANGER']};
    color: #ffffff;
}}

/* ── Progress Bar ── */
QProgressBar {{
    background-color: {c['SURFACE2']};
    border: 1px solid {c['BORDER']};
    border-radius: 6px;
    text-align: center;
    color: {c['TEXT']};
}}
QProgressBar::chunk {{
    background-color: {a};
    border-radius: 6px;
}}

/* ── Input Fields: border & colour only, NO padding reset ── */
QLineEdit, QTimeEdit, QSpinBox {{
    background-color: {c['SURFACE2']};
    color: {c['TEXT']};
    border: 1px solid {c['BORDER']};
    border-radius: 5px;
    selection-background-color: {a};
    selection-color: {c['PRIMARY_FG']};
}}
QLineEdit:focus, QTimeEdit:focus, QSpinBox:focus {{ border-color: {a}; }}
QLineEdit:disabled, QTimeEdit:disabled, QSpinBox:disabled {{
    color: {c['SUBTEXT']};
}}

QTextEdit, QPlainTextEdit {{
    background-color: {c['SURFACE2']};
    color: {c['TEXT']};
    border: 1px solid {c['BORDER']};
    border-radius: 5px;
    selection-background-color: {a};
    selection-color: {c['PRIMARY_FG']};
}}

QComboBox {{
    background-color: {c['SURFACE2']};
    color: {c['TEXT']};
    border: 1px solid {c['BORDER']};
    border-radius: 5px;
    padding: 5px 8px;
}}
QComboBox:focus {{ border-color: {a}; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: top right; width: 20px; border: none; }}
QComboBox QAbstractItemView {{
    background-color: {c['SURFACE2']};
    color: {c['TEXT']};
    border: 1px solid {a};
    border-radius: 4px;
    selection-background-color: {ad};
    selection-color: {a};
    outline: none;
}}

/* SpinBox arrows */
QSpinBox::up-button, QSpinBox::down-button {{
    background-color: {c['BORDER']};
    border: none;
    border-radius: 3px;
    width: 18px;
}}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background-color: {a}; }}

/* ── Slim Scrollbars ── */
QScrollBar:vertical {{
    background: transparent; width: 8px; border: none; margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {c['BTN_BORDER']}; min-height: 28px; border-radius: 4px;
}}
QScrollBar::handle:vertical:hover   {{ background: {c['SUBTEXT']}; }}
QScrollBar::handle:vertical:pressed {{ background: {a}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}

QScrollBar:horizontal {{
    background: transparent; height: 8px; border: none; margin: 0;
}}
QScrollBar::handle:horizontal {{
    background: {c['BTN_BORDER']}; min-width: 28px; border-radius: 4px;
}}
QScrollBar::handle:horizontal:hover   {{ background: {c['SUBTEXT']}; }}
QScrollBar::handle:horizontal:pressed {{ background: {a}; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: none; }}

QScrollArea {{ border: none; background: transparent; }}

/* ── Named Containers (Cards) ── */
/* Explicit background-color and border definitions per state to prevent OS transparency issues */
QFrame#card {{
    background-color: {c['SURFACE']};
    border: 1px solid {c['BORDER']};
    border-radius: 8px;
    margin: 0px;
    min-height: 100px;
}}
QFrame#card_cyan {{
    background-color: {c['SURFACE']};
    border: 1px solid {c['ACCENT']};
    border-radius: 8px;
    margin: 0px;
    min-height: 100px;
}}
QFrame#card_orange {{
    background-color: {c['SURFACE']};
    border: 1px solid {c['WARNING']};
    border-radius: 8px;
    margin: 0px;
    min-height: 100px;
}}
QFrame#card_gray {{
    background-color: {c['BG']};
    border: 1px solid {c['BTN_BORDER']};
    border-radius: 8px;
    margin: 0px;
    min-height: 100px;
}}
QFrame#chipArea {{
    background-color: {c['SURFACE']};
    border: 1px solid {c['BORDER']};
    border-radius: 8px;
    min-height: 60px;
}}
QFrame#sidebar {{
    background-color: {c['BG']};
    border-right: 1px solid {c['BORDER']};
}}
QWidget#scrollContent {{
    background-color: transparent;
}}
QStackedWidget {{
    background-color: {c['SURFACE']};
}}
QFrame#footer {{
    background-color: {c['BG']};
    border-top: 1px solid {c['BORDER']};
}}
QFrame#logBox {{
    background-color: {c['BG']};
    border: 1px solid {c['BORDER']};
    border-radius: 6px;
}}
"""
