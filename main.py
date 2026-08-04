"""
main.py — BackupSync Pro  (v3)
Cross-platform desktop backup application (PyQt6 + Python 3.8+).

New in v3:
  • System Tray / Menu Bar icon (Mac top bar, Linux tray, Windows bottom-right)
  • Close button hides to tray — app keeps running in background
  • "Backup Now" from tray context menu
  • Exclude list: Browse button to pick folders from disk (no typing needed)
"""
from __future__ import annotations

import datetime
import os
import sys

from PyQt6.QtCore import Qt, QTime, QTimer, QRect, QSize, QPoint
from PyQt6.QtGui  import QColor, QFont, QPalette, QPainter
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QInputDialog,
    QHBoxLayout, QLabel, QLayout, QLayoutItem, QLineEdit, QListWidget, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QScrollArea, QSpinBox, QTextEdit,
    QSizePolicy, QTabWidget, QTimeEdit, QVBoxLayout, QWidget, QStackedWidget,
)
from typing import Optional

from src import config
from src import hdd_manager
from src import scheduler
from src.backup_engine import BackupWorker
from src.tray_icon import TrayIcon


# ══════════════════════════════════════════════════════════════
#  Dark palette
# ══════════════════════════════════════════════════════════════

BG      = "#121212"    # Matte black
SURFACE = "#1e1e1e"    # Dark grey surface
BORDER  = "#2a2a2a"
ACCENT  = "#00e5ff"    # Vibrant purple / Electric blue
TEXT    = "#f3f4f6"
SUBTEXT = "#9ca3af"
SUCCESS = "#34d399"
DANGER  = "#f87171"
WARNING = "#fbbf24"

STYLESHEET = f"""
QMainWindow, QDialog {{
    background: {BG};
}}
QWidget {{
    font-family: 'Segoe UI', 'Ubuntu', Arial, sans-serif;
}}
QMainWindow {{   font-size: 13px;
    color: {TEXT};
    background: {BG};
}}
QLabel {{
    background: transparent; 
}}
QTabWidget::pane {{
    border: 1px solid {BORDER};
    border-radius: 8px;
    background: {SURFACE};
}}
QTabBar::tab {{
    background: {BG};
    color: {SUBTEXT};
    padding: 8px 20px;
    border-bottom: 2px solid transparent;
    margin-right: 2px;
}}
QTabBar::tab:selected {{
    color: {TEXT};
    border-bottom: 2px solid {ACCENT};
}}
QTabBar::tab:hover {{
    color: {TEXT};
}}
QPushButton {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 7px 18px;
    color: {TEXT};
}}
QPushButton:hover {{
    background: #383850;
}}
QPushButton:disabled {{
    color: #8992a5;
    background: #232334;
}}
QPushButton#primary {{
    background: {ACCENT};
    border: none;
    color: #121212;
    font-weight: bold;
}}
QPushButton#primary:hover {{ background: #00b8cc; }}
QPushButton#primary:disabled {{ background: {BORDER}; color: {SUBTEXT}; }}
QPushButton#chip {{
    background: {BORDER};
    border: none;
    border-radius: 12px;
    padding: 5px 14px;
    font-size: 12px;
    color: {TEXT};
}}
QPushButton#chip:hover {{ background: {DANGER}; color: #1e1e2e; }}
QProgressBar {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 6px;
    height: 14px;
    text-align: center;
}}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 6px; }}
QTextEdit {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px;
    color: {TEXT};
}}
QPlainTextEdit {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px;
    color: {TEXT};
}}
QLineEdit {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 10px;
    color: {TEXT};
}}
QLineEdit:focus {{ border-color: {ACCENT}; }}
QComboBox {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 10px;
    color: {TEXT};
}}
QComboBox::drop-down {{ border: none; }}
QComboBox QAbstractItemView {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    color: {TEXT};
    selection-background-color: {ACCENT};
}}
QTimeEdit {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 10px;
    color: {TEXT};
}}
QTimeEdit:focus {{ border-color: {ACCENT}; }}
QSpinBox {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 5px 8px;
    color: {TEXT};
}}
QSpinBox:focus {{ border-color: {ACCENT}; }}
QSpinBox::up-button, QSpinBox::down-button {{
    background: {BORDER};
    border: none;
    border-radius: 3px;
    width: 16px;
}}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{
    background: {ACCENT};
}}
QCheckBox {{
    spacing: 8px;
}}
QCheckBox::indicator {{
    width: 16px; height: 16px;
    border-radius: 4px;
    border: 1px solid {BORDER};
    background: {SURFACE};
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
    image: url(none);
}}
#card {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 12px;
    padding: 16px;
}}
#sectionLabel {{
    color: {SUBTEXT};
    font-size: 11px;
    font-weight: bold;
    text-transform: uppercase;
    letter-spacing: 1px;
}}
#chipArea {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 8px;
    min-height: 60px;
}}

/* Modern Scrollbars */
QScrollBar:vertical {{
    border: none;
    background: transparent;
    width: 10px;
    margin: 0px 0px 0px 0px;
}}
QScrollBar::handle:vertical {{
    background: #4b5563;
    min-height: 20px;
    border-radius: 5px;
}}
QScrollBar::handle:vertical:hover {{
    background: #6b7280;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    border: none;
    background: none;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
}}
"""


def apply_dark_palette(app: QApplication):
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window,          QColor(BG))
    palette.setColor(QPalette.ColorRole.WindowText,      QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Base,            QColor(SURFACE))
    palette.setColor(QPalette.ColorRole.AlternateBase,   QColor(BORDER))
    palette.setColor(QPalette.ColorRole.Text,            QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Button,          QColor(SURFACE))
    palette.setColor(QPalette.ColorRole.ButtonText,      QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Highlight,       QColor(ACCENT))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(BG))
    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET)


# ══════════════════════════════════════════════════════════════
#  Custom UI Widgets
# ══════════════════════════════════════════════════════════════

class ToggleSwitch(QCheckBox):
    """A modern mobile-style toggle switch instead of standard checkbox."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._bg_color = QColor(BORDER)
        self._circle_color = QColor("#cdd6f4")
        self._active_color = QColor(ACCENT)

    def sizeHint(self):
        s = super().sizeHint()
        return QSize(s.width() + 48, max(24, s.height()))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Draw toggle
        y_center = self.height() // 2
        bg_rect = QRect(0, y_center - 11, 40, 22)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._active_color if self.isChecked() else self._bg_color)
        p.drawRoundedRect(bg_rect, 11, 11)
        
        p.setBrush(self._circle_color)
        circle_rect = QRect(20 if self.isChecked() else 2, bg_rect.y() + 2, 18, 18)
        p.drawEllipse(circle_rect)
        
        # Draw text
        p.setPen(QColor(TEXT))
        p.setFont(self.font())
        text_rect = QRect(48, 0, self.width() - 48, self.height())
        p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        p.end()

# ══════════════════════════════════════════════════════════════
#  Exclude Chip Widget
# ══════════════════════════════════════════════════════════════

class PathChipArea(QWidget):
    """A wrap-around area of dismissible 'chip' buttons for paths."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("chipArea")
        self._layout = QFlowLayout(self)
        self._layout.setSpacing(6)
        self._layout.setContentsMargins(8, 8, 8, 8)

    def set_paths(self, paths: list):
        # Clear all
        while self._layout.count():
            item = self._layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for p in paths:
            self._add_chip(p)

    def _add_chip(self, text: str):
        btn = QPushButton(f"  {text}  ×")
        btn.setObjectName("chip")
        btn.setFixedHeight(26)
        btn.clicked.connect(lambda _, b=btn: self._remove_chip(b))
        self._layout.addWidget(btn)

    def add_path(self, text: str):
        text = text.strip()
        if not text:
            return
        # Prevent duplicates
        for i in range(self._layout.count()):
            w = self._layout.itemAt(i).widget()
            if w and text in w.text():
                return
        self._add_chip(text)

    def _remove_chip(self, btn: QPushButton):
        self._layout.removeWidget(btn)
        btn.deleteLater()

    def get_paths(self) -> list:
        result = []
        for i in range(self._layout.count()):
            w = self._layout.itemAt(i).widget()
            if w:
                # strip the leading/trailing spaces and the ' ×' suffix
                raw = w.text().strip()
                # removesuffix is Python 3.9+, use manual strip for 3.8 compat
                if raw.endswith("×"):
                    raw = raw[:-1].strip()
                result.append(raw)
        return result


# ══════════════════════════════════════════════════════════════
#  QFlowLayout (wrapping layout, not in Qt by default)
# ══════════════════════════════════════════════════════════════

class QFlowLayout(QLayout):
    def __init__(self, parent=None, margin=0, hspacing=6, vspacing=6):
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._hspace = hspacing
        self._vspace = vspacing
        if parent is not None:
            self.setContentsMargins(margin, margin, margin, margin)

    def addItem(self, item): self._items.append(item)
    def count(self): return len(self._items)
    def itemAt(self, i): return self._items[i] if 0 <= i < len(self._items) else None
    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None
    def expandingDirections(self): return Qt.Orientation(0)
    def hasHeightForWidth(self): return True
    def heightForWidth(self, width): return self._do_layout(QRect(0, 0, width, 0), test=True)
    def setGeometry(self, rect): super().setGeometry(rect); self._do_layout(rect)
    def sizeHint(self): return self.minimumSize()
    def minimumSize(self):
        s = QSize()
        for item in self._items:
            s = s.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        return s + QSize(m.left()+m.right(), m.top()+m.bottom())

    def _do_layout(self, rect, test=False):
        m = self.contentsMargins()
        effective = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, row_h = effective.x(), effective.y(), 0
        for item in self._items:
            wgt = item.widget()
            space_x = self._hspace
            space_y = self._vspace
            next_x = x + item.sizeHint().width() + space_x
            if next_x - space_x > effective.right() and row_h > 0:
                x = effective.x()
                y += row_h + space_y
                next_x = x + item.sizeHint().width() + space_x
                row_h = 0
            if not test:
                item.setGeometry(QRect(QPoint(x, y), item.sizeHint()))
            x = next_x
            row_h = max(row_h, item.sizeHint().height())
        return y + row_h - rect.y() + m.bottom()


# ══════════════════════════════════════════════════════════════
#  Confirmation Dialog
# ══════════════════════════════════════════════════════════════

class ConfirmationDialog(QDialog):
    def __init__(self, changed_files: list[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Confirm Backup")
        self.setMinimumSize(500, 400)

        lay = QVBoxLayout(self)

        lbl = QLabel(f"The following {len(changed_files)} files will be copied, updated, or overwritten.\nDo you want to proceed?")
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"color: {TEXT}; font-size: 13px; font-weight: bold;")
        lay.addWidget(lbl)

        self.list_widget = QListWidget()
        self.list_widget.addItems(changed_files)
        self.list_widget.setStyleSheet(f"background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 6px; color: {TEXT}; padding: 4px;")
        lay.addWidget(self.list_widget)

        btn_box = QHBoxLayout()
        btn_box.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)

        proceed_btn = QPushButton("🚀 Proceed")
        proceed_btn.setObjectName("primary")
        proceed_btn.clicked.connect(self.accept)

        btn_box.addWidget(cancel_btn)
        btn_box.addWidget(proceed_btn)
        lay.addLayout(btn_box)


# ══════════════════════════════════════════════════════════════
#  Settings Dialog (Tabbed)
# ══════════════════════════════════════════════════════════════

class SettingsDialog(QDialog):
    def __init__(self, cfg: dict, active_id: str, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.active_id = active_id
        self.active_profile = self.cfg.get("hdds", {}).get(active_id, {})
        self.setWindowTitle("⚙  Settings")
        self.resize(750, 520)
        self.setMinimumSize(700, 500)
        self._build_ui()

    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Sidebar ──
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(180)
        sidebar.setStyleSheet(f"#sidebar {{ background-color: {BG}; border-right: 1px solid {BORDER}; }}")
        
        side_lay = QVBoxLayout(sidebar)
        side_lay.setContentsMargins(0, 16, 0, 16)
        side_lay.setSpacing(4)
        
        self.nav_buttons = []
        self.stack = QStackedWidget()
        self.stack.setStyleSheet(f"QStackedWidget {{ background-color: {SURFACE}; }}")
        
        pages = [
            ("📁 Backup", self._build_backup_page()),
            ("🕐 Schedule", self._build_schedule_page()),
            ("🎛 General", self._build_general_page()),
            ("⚡ Automations", self._build_automations_page()),
            ("🔋 Power", self._build_power_page()),
            ("🛑 System Reset", self._build_danger_page())
        ]
        
        for idx, (title, widget) in enumerate(pages):
            # Create Sidebar Button
            btn = QPushButton(title)
            btn.setCheckable(True)
            btn.setStyleSheet(f"""
                QPushButton {{
                    text-align: left;
                    padding: 10px 16px;
                    background: transparent;
                    border: none;
                    border-left: 3px solid transparent;
                    color: {SUBTEXT};
                    font-size: 13px;
                    border-radius: 0px;
                }}
                QPushButton:hover {{
                    background: #1e2a2a;
                    color: {TEXT};
                    border-left: 3px solid rgba(0, 229, 255, 0.35);
                }}
                QPushButton:checked {{
                    color: {ACCENT};
                    font-weight: bold;
                    background: rgba(0, 229, 255, 0.08);
                    border-left: 3px solid {ACCENT};
                }}
            """)
            btn.clicked.connect(lambda checked, i=idx: self._switch_page(i))
            self.nav_buttons.append(btn)
            side_lay.addWidget(btn)
            
            # Add to stack wrapped in scrollable area
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setStyleSheet(f"""
                QScrollArea {{ background-color: {SURFACE}; border: none; }}
                QScrollArea > QWidget > QWidget {{ background-color: {SURFACE}; }}
            """)
            widget.setObjectName("scrollContent")
            widget.setStyleSheet(f"QWidget#scrollContent {{ background-color: {SURFACE}; }}")
            scroll.setWidget(widget)
            self.stack.addWidget(scroll)

        side_lay.addStretch()
        root.addWidget(sidebar)
        
        # ── Right Content Area ──
        right_frame = QFrame()
        right_frame.setStyleSheet(f"background-color: {SURFACE};")
        right_lay = QVBoxLayout(right_frame)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(0)
        
        right_lay.addWidget(self.stack)
        
        # Footer Action Bar
        footer = QFrame()
        footer.setStyleSheet(f"QFrame {{ background-color: {BG}; border-top: 1px solid {BORDER}; }}")
        footer.setFixedHeight(60)
        foot_lay = QHBoxLayout(footer)
        foot_lay.setContentsMargins(24, 0, 24, 0)
        
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        
        save_btn = QPushButton("Save Settings")
        save_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {ACCENT};
                color: #0a0a0a;
                font-weight: bold;
                font-size: 13px;
                border: none;
                border-radius: 8px;
                padding: 8px 20px;
            }}
            QPushButton:hover {{
                background-color: #33ecff;
            }}
            QPushButton:pressed {{
                background-color: #00b8cc;
            }}
        """)
        save_btn.clicked.connect(self._save)
        
        foot_lay.addStretch()
        foot_lay.addWidget(cancel_btn)
        foot_lay.addWidget(save_btn)
        
        right_lay.addWidget(footer)
        root.addWidget(right_frame)
        
        # Initialize
        self._switch_page(0)

    def _switch_page(self, index):
        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == index)
        self.stack.setCurrentIndex(index)

    # ── Page Builders ─────────────────────────────────────────────

    def _build_backup_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(16)
        lay.setContentsMargins(24, 24, 24, 24)

        lay.addWidget(self._section("HDD Friendly Name"))
        self.hdd_label_edit = QLineEdit(self.active_profile.get("hdd_label", "My Portable HDD"))
        lay.addWidget(self.hdd_label_edit)

        lay.addSpacing(16)
        lay.addWidget(self._section("Include Paths (What to backup)"))
        self.include_area = PathChipArea()
        self.include_area.set_paths(self.active_profile.get("include_paths", []))
        lay.addWidget(self.include_area)
        
        inc_row = QHBoxLayout()
        self.new_include = QLineEdit()
        self.new_include.setPlaceholderText("Type path or Browse...")
        self.new_include.returnPressed.connect(self._add_include)
        inc_row.addWidget(self.new_include)
        
        add_inc_btn = QPushButton("＋ Add")
        add_inc_btn.clicked.connect(self._add_include)
        inc_row.addWidget(add_inc_btn)
        
        browse_inc_dir = QPushButton("📂 Folder")
        browse_inc_dir.clicked.connect(lambda: self._browse_add_path(self.new_include, True))
        inc_row.addWidget(browse_inc_dir)
        
        browse_inc_file = QPushButton("📄 File")
        browse_inc_file.clicked.connect(lambda: self._browse_add_path(self.new_include, False))
        inc_row.addWidget(browse_inc_file)
        
        lay.addLayout(inc_row)

        lay.addSpacing(16)
        lay.addWidget(self._section("HDD Destination Sub-folder"))
        self.dest_edit = QLineEdit(self.active_profile.get("dest_subfolder", "Backup_Workspace"))
        lay.addWidget(self.dest_edit)

        lay.addSpacing(16)
        lay.addWidget(self._section("Exclude Paths (What to ignore)"))
        self.exclude_area = PathChipArea()
        self.exclude_area.set_paths(self.active_profile.get("exclude_dirs", []))
        lay.addWidget(self.exclude_area)

        add_ex_row = QHBoxLayout()
        self.new_exclude = QLineEdit()
        self.new_exclude.setPlaceholderText("Type path or Browse...")
        self.new_exclude.returnPressed.connect(self._add_exclude)
        add_ex_row.addWidget(self.new_exclude)
        
        add_ex_btn = QPushButton("＋ Add")
        add_ex_btn.clicked.connect(self._add_exclude)
        add_ex_row.addWidget(add_ex_btn)
        
        browse_ex_dir = QPushButton("📂 Folder")
        browse_ex_dir.clicked.connect(lambda: self._browse_add_path(self.new_exclude, True))
        add_ex_row.addWidget(browse_ex_dir)
        
        browse_ex_file = QPushButton("📄 File")
        browse_ex_file.clicked.connect(lambda: self._browse_add_path(self.new_exclude, False))
        add_ex_row.addWidget(browse_ex_file)
        
        lay.addLayout(add_ex_row)

        lay.addStretch()
        return w

    def _build_schedule_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(16)
        lay.setContentsMargins(24, 24, 24, 24)

        lay.addWidget(self._section("Backup Frequency"))
        self.schedule_combo = QComboBox()
        self.schedule_combo.addItems(["⛔  Manual only (no auto-backup)",
                                      "📅  Daily backup",
                                      "📆  Weekly backup"])
        sched = self.active_profile.get("schedule_type", "none")
        idx = {"none": 0, "daily": 1, "weekly": 2}.get(sched, 0)
        self.schedule_combo.setCurrentIndex(idx)
        self.schedule_combo.currentIndexChanged.connect(self._on_schedule_change)
        lay.addWidget(self.schedule_combo)

        # Time row
        time_row = QHBoxLayout()
        time_row.addWidget(QLabel("Backup at time:"))
        self.time_edit = QTimeEdit()
        self.time_edit.setDisplayFormat("hh:mm AP")
        saved_h = self.active_profile.get("schedule_hour", 2)
        saved_m = self.active_profile.get("schedule_minute", 0)
        self.time_edit.setTime(QTime(saved_h, saved_m))
        self.time_edit.setFixedWidth(120)
        time_row.addWidget(self.time_edit)
        time_row.addStretch()
        lay.addLayout(time_row)

        # Weekday row
        day_row = QHBoxLayout()
        day_row.addWidget(QLabel("Day of week:"))
        self.day_combo = QComboBox()
        self.day_combo.addItems(["Monday", "Tuesday", "Wednesday",
                                 "Thursday", "Friday", "Saturday", "Sunday"])
        saved_dow = self.active_profile.get("schedule_weekday", 0)
        self.day_combo.setCurrentIndex(saved_dow)
        day_row.addWidget(self.day_combo)
        day_row.addStretch()
        lay.addLayout(day_row)

        self.schedule_info = QLabel("")
        self.schedule_info.setStyleSheet(f"color: {SUBTEXT}; font-size: 12px;")
        self.schedule_info.setWordWrap(True)
        lay.addWidget(self.schedule_info)

        lay.addStretch()
        self._on_schedule_change(idx)
        return w

    def _build_general_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(16)
        lay.setContentsMargins(24, 24, 24, 24)

        lay.addWidget(self._section("Startup Behaviour"))
        self.startup_check = ToggleSwitch("Launch BackupSync Pro at system startup")
        self.startup_check.setChecked(scheduler.is_startup_enabled())
        lay.addWidget(self.startup_check)

        info = QLabel(
            "When enabled, the app will run a silent backup automatically "
            "each time you log in (no window will open unless an error occurs)."
        )
        info.setStyleSheet(f"color: {SUBTEXT}; font-size: 12px;")
        info.setWordWrap(True)
        info.setMinimumHeight(35)
        lay.addWidget(info)

        lay.addSpacing(16)
        lay.addWidget(self._section("Drive Features"))
        
        self.enable_backup_check = ToggleSwitch("Enable Backup capabilities for this drive")
        self.enable_backup_check.setChecked(self.active_profile.get("enable_backup", True))
        lay.addWidget(self.enable_backup_check)
        
        self.enable_eject_check = ToggleSwitch("Enable Eject/Mount capabilities for this drive")
        self.enable_eject_check.setChecked(self.active_profile.get("enable_eject_mount", True))
        lay.addWidget(self.enable_eject_check)

        lay.addStretch()
        return w

    def _build_automations_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(16)
        lay.setContentsMargins(24, 24, 24, 24)
        
        lay.addWidget(self._section("Safety"))
        self.ask_check = ToggleSwitch("Ask for confirmation before starting scheduled backup")
        self.ask_check.setChecked(self.active_profile.get("ask_before_backup", True))
        lay.addWidget(self.ask_check)

        lay.addSpacing(16)
        lay.addWidget(self._section("Auto-Eject After Backup"))

        self.eject_check = ToggleSwitch("Automatically eject HDD after backup")
        self.eject_check.setChecked(self.active_profile.get("auto_eject_after_backup", False))
        self.eject_check.toggled.connect(self._on_eject_toggle)
        lay.addWidget(self.eject_check)

        # Indented container
        indent_w = QWidget()
        indent_lay = QVBoxLayout(indent_w)
        indent_lay.setContentsMargins(24, 0, 0, 0)
        indent_lay.setSpacing(12)

        delay_row = QHBoxLayout()
        self.delay_lbl = QLabel("Wait before ejecting:")
        self.delay_lbl.setStyleSheet(f"color:{SUBTEXT}; font-size:12px;")
        delay_row.addWidget(self.delay_lbl)

        self.eject_delay_spin = QSpinBox()
        self.eject_delay_spin.setRange(0, 60)
        self.eject_delay_spin.setValue(self.active_profile.get("auto_eject_delay_minutes", 2))
        self.eject_delay_spin.setSuffix(" minutes  (0 = immediate)")
        self.eject_delay_spin.setMinimumHeight(28)
        self.eject_delay_spin.setFixedWidth(220)
        delay_row.addWidget(self.eject_delay_spin)
        delay_row.addStretch()
        indent_lay.addLayout(delay_row)

        self.eject_headless_check = ToggleSwitch("Apply auto-eject when backing up in headless mode")
        self.eject_headless_check.setChecked(self.active_profile.get("auto_eject_headless", True))
        indent_lay.addWidget(self.eject_headless_check)
        
        lay.addWidget(indent_w)

        eject_info = QLabel(
            "After ejecting you can safely unplug the drive. "
            "Click 'Scan HDD' to reconnect when you plug it back in."
        )
        eject_info.setStyleSheet(f"color: {SUBTEXT}; font-size: 11px;")
        eject_info.setWordWrap(True)
        eject_info.setMinimumHeight(35)
        lay.addWidget(eject_info)

        self._on_eject_toggle(self.eject_check.isChecked())
        lay.addStretch()
        return w

    def _build_power_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(16)
        lay.setContentsMargins(24, 24, 24, 24)

        lay.addWidget(self._section("Smart Power Management"))
        
        self.idle_eject_check = ToggleSwitch("Auto-eject HDD when system is idle")
        self.idle_eject_check.setChecked(self.active_profile.get("idle_auto_eject", False))
        self.idle_eject_check.toggled.connect(self._on_idle_toggle)
        lay.addWidget(self.idle_eject_check)

        # Indented container
        indent_w = QWidget()
        indent_lay = QVBoxLayout(indent_w)
        indent_lay.setContentsMargins(24, 0, 0, 0)
        indent_lay.setSpacing(12)

        idle_row = QHBoxLayout()
        self.idle_lbl = QLabel("System idle timeout:")
        self.idle_lbl.setStyleSheet(f"color:{SUBTEXT}; font-size:12px;")
        idle_row.addWidget(self.idle_lbl)

        self.idle_spin = QSpinBox()
        self.idle_spin.setRange(5, 240)
        self.idle_spin.setValue(self.active_profile.get("idle_timeout_minutes", 30))
        self.idle_spin.setSuffix(" minutes")
        self.idle_spin.setMinimumHeight(28)
        self.idle_spin.setFixedWidth(220)
        idle_row.addWidget(self.idle_spin)
        idle_row.addStretch()
        indent_lay.addLayout(idle_row)
        
        lay.addWidget(indent_w)
        self._on_idle_toggle(self.idle_eject_check.isChecked())

        lay.addStretch()
        return w

    def _build_danger_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(16)
        lay.setContentsMargins(24, 24, 24, 24)

        lay.addWidget(self._section("System Reset"))
        
        info = QLabel(
            "Resetting will remove all schedules and startup entries from your system."
        )
        info.setStyleSheet(f"color: {SUBTEXT}; font-size: 12px;")
        info.setWordWrap(True)
        lay.addWidget(info)
        
        clear_btn = QPushButton("Remove All Schedules && Startup Entries")
        clear_btn.setStyleSheet(f"""
            QPushButton {{
                border: 1px solid {DANGER};
                color: {DANGER};
                background: transparent;
                border-radius: 8px;
                padding: 7px 18px;
                font-size: 13px;
            }}
            QPushButton:hover {{
                background: rgba(248, 113, 113, 0.12);
                border: 1px solid #ff9494;
                color: #ff9494;
            }}
            QPushButton:pressed {{
                background: rgba(248, 113, 113, 0.25);
            }}
        """)
        clear_btn.clicked.connect(self._clear_all)
        lay.addWidget(clear_btn)

        lay.addStretch()
        return w

    # ── Logic ──────────────────────────────────────────────────

    def _on_eject_toggle(self, enabled: bool):
        self.delay_lbl.setEnabled(enabled)
        self.eject_delay_spin.setEnabled(enabled)
        self.eject_headless_check.setEnabled(enabled)
        
    def _on_idle_toggle(self, enabled: bool):
        self.idle_lbl.setEnabled(enabled)
        self.idle_spin.setEnabled(enabled)

    def _section(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("sectionLabel")
        return lbl

    def _browse_add_path(self, line_edit: QLineEdit, is_dir: bool):
        start = line_edit.text().strip() or os.path.expanduser("~")
        if is_dir:
            path = QFileDialog.getExistingDirectory(self, "Select folder", start)
        else:
            path, _ = QFileDialog.getOpenFileName(self, "Select file", start)
            
        if path:
            line_edit.setText(path)

    def _add_include(self):
        self.include_area.add_path(self.new_include.text())
        self.new_include.clear()

    def _add_exclude(self):
        self.exclude_area.add_path(self.new_exclude.text())
        self.new_exclude.clear()

    def _on_schedule_change(self, idx: int):
        show_time = idx > 0
        show_day  = idx == 2
        self.time_edit.setEnabled(show_time)
        self.day_combo.setEnabled(show_day)
        labels = [
            "No automatic backup will run.",
            "The app will back up every day at the chosen time.",
            "The app will back up once a week on the chosen day.",
        ]
        self.schedule_info.setText(labels[idx])

    def _clear_all(self):
        scheduler.remove_all()
        self.startup_check.setChecked(False)
        QMessageBox.information(self, "Done", "All schedules and startup entries removed.")

    def _save(self):
        # Backup tab
        self.active_profile["hdd_label"]      = self.hdd_label_edit.text().strip()
        self.active_profile["include_paths"]  = self.include_area.get_paths()
        self.active_profile["dest_subfolder"] = self.dest_edit.text().strip()
        self.active_profile["exclude_dirs"]   = self.exclude_area.get_paths()

        # Schedule tab
        sched_map = {0: "none", 1: "daily", 2: "weekly"}
        sched_type = sched_map[self.schedule_combo.currentIndex()]
        t = self.time_edit.time()
        dow = self.day_combo.currentIndex()
        self.active_profile["schedule_type"]    = sched_type
        self.active_profile["schedule_hour"]    = t.hour()
        self.active_profile["schedule_minute"]  = t.minute()
        self.active_profile["schedule_weekday"] = dow

        # System tab items
        startup = self.startup_check.isChecked()
        self.active_profile["ask_before_backup"]        = self.ask_check.isChecked()
        self.active_profile["auto_eject_after_backup"]  = self.eject_check.isChecked()
        self.active_profile["auto_eject_delay_minutes"] = self.eject_delay_spin.value()
        self.active_profile["auto_eject_headless"]      = self.eject_headless_check.isChecked()
        self.active_profile["idle_auto_eject"]          = self.idle_eject_check.isChecked()
        self.active_profile["idle_timeout_minutes"]     = self.idle_spin.value()
        
        self.active_profile["enable_backup"]      = self.enable_backup_check.isChecked()
        self.active_profile["enable_eject_mount"] = self.enable_eject_check.isChecked()

        config.save(self.cfg)

        # Apply scheduler
        try:
            scheduler.apply(startup, sched_type, t.hour(), t.minute(), dow)
        except Exception as e:
            QMessageBox.warning(self, "Scheduler Warning",
                                f"Settings saved, but could not apply schedule:\n{e}")

        self.accept()



#  Main Window
# ══════════════════════════════════════════════════════════════


from PyQt6.QtWidgets import QFrame

class HDDCard(QFrame):
    def __init__(self, hdd_id, profile, is_connected, root_path, main_window):
        super().__init__()
        self.hdd_id = hdd_id
        self.profile = profile
        self.is_connected = is_connected
        self.root_path = root_path
        self.mw = main_window
        
        self.setObjectName("card")
        if is_connected:
            self.setStyleSheet("#card { border-left: 4px solid #34d399; }")
        else:
            self.setStyleSheet("#card { border-left: 4px solid #3f3f46; opacity: 0.6; }")
            
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        
        # Left Side: Info
        left_col = QVBoxLayout()
        
        hdr = QHBoxLayout()
        dot = QLabel("●")
        dot.setFont(QFont("", 14))
        dot.setStyleSheet(f"color: {'#34d399' if is_connected else '#f87171'};")
        
        name = QLabel(profile.get("hdd_label", "Unknown HDD"))
        name.setFont(QFont("", 14, QFont.Weight.Bold))
        
        hdr.addWidget(dot)
        hdr.addWidget(name)
        hdr.addStretch()
        left_col.addLayout(hdr)
        
        # Stats & Paths
        path_lbl = QLabel(root_path if is_connected else "Disconnected")
        path_lbl.setStyleSheet("color: #9ca3af; font-size: 11px; padding-left: 20px;")
        left_col.addWidget(path_lbl)
        
        includes = profile.get("include_paths", [])
        inc_lbl = QLabel("Includes: " + (", ".join(includes) if includes else "None"))
        inc_lbl.setStyleSheet("color: #9ca3af; font-size: 11px; padding-left: 20px;")
        left_col.addWidget(inc_lbl)
        
        last_ts = profile.get("last_backup_time", "")
        if last_ts:
            try:
                import datetime
                dt = datetime.datetime.fromisoformat(last_ts)
                fmt = dt.strftime("%Y-%m-%d %H:%M")
                files = profile.get("last_backup_files", 0)
                stats_str = f"({files} files)"
                last_lbl = QLabel(f"Last Backup: {fmt} {stats_str}")
            except:
                last_lbl = QLabel("Last Backup: Unknown")
        else:
            last_lbl = QLabel("Last Backup: Never")
        last_lbl.setStyleSheet("color: #6b7280; font-size: 11px; padding-left: 20px;")
        left_col.addWidget(last_lbl)
        
        layout.addLayout(left_col, stretch=1)
        
        # Right Side: Buttons
        right_col = QVBoxLayout()
        right_col.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        
        # Top buttons (Delete, Settings, Eject)
        top_btn_row = QHBoxLayout()
        
        btn_delete = QPushButton("✕")
        btn_delete.setFixedSize(30, 28)
        btn_delete.setToolTip("Remove HDD")
        btn_delete.setStyleSheet("QPushButton { padding: 0px; } QPushButton:hover { background: #f87171; color: #121212; border-color: #f87171; }")
        btn_delete.clicked.connect(lambda: self.mw.remove_hdd_profile(self.hdd_id))
        
        btn_settings = QPushButton("⚙︎")
        btn_settings.setFixedSize(30, 28)
        btn_settings.setToolTip("Settings")
        btn_settings.setStyleSheet("QPushButton { padding: 0px; }")
        btn_settings.clicked.connect(lambda: self.mw.open_hdd_settings(self.hdd_id))
        
        # Check if physically connected but unmounted
        ejected_device = hdd_manager.find_device_by_uuid(self.hdd_id) if not is_connected else None
        
        if is_connected:
            btn_eject = QPushButton("⏏︎ Eject")
            btn_eject.setFixedHeight(28)
            btn_eject.clicked.connect(lambda: self.mw.eject_hdd_by_id(self.hdd_id, self.root_path))
        else:
            btn_eject = QPushButton("⏷ Mount")
            btn_eject.setFixedHeight(28)
            btn_eject.setEnabled(bool(ejected_device))
            if not ejected_device:
                btn_eject.setToolTip("Cannot mount: drive is physically disconnected. Replug manually.")
            btn_eject.clicked.connect(lambda: self.mw.mount_hdd_by_id(self.hdd_id))
        
        top_btn_row.addWidget(btn_delete)
        top_btn_row.addWidget(btn_settings)
        top_btn_row.addWidget(btn_eject)
        right_col.addLayout(top_btn_row)
        
        btn_backup = QPushButton("▶ Backup")
        btn_backup.setFixedHeight(34)
        btn_backup.setObjectName("primary")
        btn_backup.setEnabled(is_connected)
        btn_backup.clicked.connect(lambda: self.mw.queue_backup([self.hdd_id]))
        right_col.addWidget(btn_backup)
        
        enable_backup = profile.get("enable_backup", True)
        enable_eject_mount = profile.get("enable_eject_mount", True)
        
        btn_eject.setVisible(enable_eject_mount)
        btn_backup.setVisible(enable_backup)
        
        layout.addLayout(right_col)

class MainWindow(QMainWindow):
    @property
    def active_profile(self) -> dict:
        active_id = self.cfg.get("active_hdd_id", "default")
        return self.cfg.get("hdds", {}).get(active_id, {})

    def __init__(self):
        super().__init__()
        self.cfg = config.load()
        self._hdd_root: Optional[str] = None
        self._worker: Optional[BackupWorker] = None

        self.setWindowTitle("BackupSync Pro")
        self.setMinimumSize(700, 600)
        self._build_ui()
        # ── System Tray Icon ──
        self._tray = TrayIcon(
            on_show_window   = self._show_window,
            on_backup_hdd    = self._backup_now_from_tray,
            on_open_settings = self.open_hdd_settings,
            on_eject_hdd     = self.eject_hdd_by_id,
            on_mount_hdd     = self.mount_hdd_by_id,
            on_quit          = QApplication.instance().quit,
            parent           = self,
        )
        self._tray.show()

        self._refresh_status()

    def closeEvent(self, event):
        """Hide to tray instead of quitting."""
        event.ignore()
        self.hide()
        self._tray.notify("BackupSync Pro",
                          "Running in background. Click the tray icon to reopen.")

    def _show_window(self):
        self.show()
        self.raise_()
        self.activateWindow()

    def _backup_now_from_tray(self, hdd_id: str):
        """Trigger backup from tray for a specific HDD."""
        self._show_window()
        self.queue_backup([hdd_id])
        
    def mount_hdd_by_id(self, hdd_id: str):
        profile = self.cfg.get("hdds", {}).get(hdd_id)
        if not profile: return
        self._log(f"⏷  Attempting to mount {profile.get('hdd_label', 'HDD')}... (Note: macOS requires diskutil for mounting)")
        self._refresh_status()

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(16)

        # ── Header ──
        hdr = QHBoxLayout()
        logo = QLabel("🔒")
        logo.setFont(QFont("", 26))
        hdr.addWidget(logo)
        col = QVBoxLayout()
        title = QLabel("BackupSync Pro")
        title.setFont(QFont("", 17, QFont.Weight.Bold))
        sub = QLabel("Smart, scheduled, cross-platform backup")
        sub.setStyleSheet(f"color: {SUBTEXT}; font-size: 12px;")
        col.addWidget(title)
        col.addWidget(sub)
        hdr.addLayout(col)
        hdr.addStretch()

        # Schedule badge
        self.sched_badge = QLabel("")
        self.sched_badge.setStyleSheet(
            f"background:{BORDER}; border-radius:10px; padding:3px 10px; font-size:11px; color:{SUBTEXT};")
        hdr.addWidget(self.sched_badge)
        root.addLayout(hdr)


        # ── Global Actions ──
        act_row = QHBoxLayout()
        self.scan_btn = QPushButton("⟳  Scan")
        self.scan_btn.clicked.connect(self._on_scan)
        self.scan_btn.setMinimumHeight(38)
        
        self.init_btn = QPushButton("＋  Register New HDD")
        self.init_btn.clicked.connect(self._on_init_hdd)
        self.init_btn.setMinimumHeight(38)
        
        self.backup_all_btn = QPushButton("▶  Backup All Connected")
        self.backup_all_btn.setObjectName("primary")
        self.backup_all_btn.clicked.connect(self._on_backup_all_connected)
        self.backup_all_btn.setMinimumHeight(38)
        
        act_row.addWidget(self.scan_btn)
        act_row.addWidget(self.init_btn)
        act_row.addStretch()
        act_row.addWidget(self.backup_all_btn)
        root.addLayout(act_row)
        
        # ── HDDs Scroll Area ──
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self.scroll_content = QWidget()
        self.scroll_content.setStyleSheet("background: transparent;")
        self.scroll_layout = QVBoxLayout(self.scroll_content)
        self.scroll_layout.setContentsMargins(0, 5, 10, 5) # Leave space for scrollbar
        self.scroll_layout.setSpacing(12)
        self.scroll_layout.addStretch()
        self.scroll_area.setWidget(self.scroll_content)
        root.addWidget(self.scroll_area, 1)

        # ── Progress ──
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("%p%")
        root.addWidget(self.progress_bar)

        # ── Auto-eject countdown banner (hidden until needed) ──
        self._eject_banner = QWidget()
        self._eject_banner.setObjectName("card")
        self._eject_banner.setStyleSheet(
            f"background: #2a1f3d; border: 1px solid {ACCENT}; "
            f"border-radius: 10px; padding: 0px;"
        )
        banner_lay = QHBoxLayout(self._eject_banner)
        banner_lay.setContentsMargins(14, 10, 14, 10)
        banner_lay.setSpacing(12)

        self._eject_icon_lbl = QLabel("💿")
        self._eject_icon_lbl.setFont(QFont("", 18))
        banner_lay.addWidget(self._eject_icon_lbl)

        txt_col = QVBoxLayout()
        txt_col.setSpacing(2)
        self._eject_title_lbl = QLabel("Auto-Eject Pending")
        self._eject_title_lbl.setFont(QFont("", 11, QFont.Weight.Bold))
        self._eject_title_lbl.setStyleSheet(f"color: {ACCENT};")
        self._eject_time_lbl = QLabel("Ejecting in 2:00")
        self._eject_time_lbl.setStyleSheet(f"color: {SUBTEXT}; font-size: 11px;")
        txt_col.addWidget(self._eject_title_lbl)
        txt_col.addWidget(self._eject_time_lbl)
        banner_lay.addLayout(txt_col)
        banner_lay.addStretch()

        self._cancel_eject_btn = QPushButton("✕  Cancel Eject")
        self._cancel_eject_btn.setFixedHeight(30)
        self._cancel_eject_btn.clicked.connect(self._cancel_eject)
        banner_lay.addWidget(self._cancel_eject_btn)

        self._eject_banner.hide()
        root.addWidget(self._eject_banner)

        # ── Log ──
        log_hdr = QHBoxLayout()
        log_title = QLabel("Log Output")
        log_title.setStyleSheet("font-weight: bold; color: #f3f4f6;")
        log_hdr.addWidget(log_title)
        log_hdr.addStretch()
        
        self.auto_scroll_check = ToggleSwitch("Auto-scroll")
        self.auto_scroll_check.setChecked(True)
        log_hdr.addWidget(self.auto_scroll_check)
        
        clear_btn = QPushButton("Clear")
        clear_btn.setMinimumWidth(70)
        clear_btn.clicked.connect(lambda: self.log_box.clear())
        log_hdr.addWidget(clear_btn)
        root.addLayout(log_hdr)

        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setFont(QFont("Menlo, Consolas, monospace", 11))
        self.log_box.setMinimumHeight(180)
        self.log_box.setStyleSheet("background: #0a0a0a; border: 1px solid #1f1f1f;")
        root.addWidget(self.log_box)



    # ─────────────────────────────────────────

    def _refresh_status(self):
        connected = hdd_manager.get_all_connected_hdds()
        connected_dict = {uid: root for root, uid in connected}
        
        while self.scroll_layout.count():
            item = self.scroll_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.spacerItem():
                pass
                
        hdds = self.cfg.get("hdds", {})
        has_real = any(uid != "default" for uid in hdds)
        any_connected = False
        
        for uid, profile in hdds.items():
            if uid == "default" and has_real:
                continue
            is_conn = uid in connected_dict
            if is_conn and uid != "default":
                any_connected = True
            root_path = connected_dict.get(uid, "")
            card = HDDCard(uid, profile, is_conn, root_path, self)
            self.scroll_layout.addWidget(card)
            
        self.scroll_layout.addStretch()
        
        is_running = getattr(self, "_backup_running", False)
        self.backup_all_btn.setEnabled(any_connected and not is_running)
        
        # Update Tray Menu dynamically
        self._tray.update_menu(self.cfg, set(connected_dict.keys()))

    def queue_backup(self, hdd_ids: list):
        if getattr(self, "_backup_running", False):
            self._log("⚠️  A backup is already running.")
            return
            
        self.backup_queue = hdd_ids
        self._start_next_in_queue()
        
    def _start_next_in_queue(self):
        if not hasattr(self, "backup_queue") or not self.backup_queue:
            self._set_running(False)
            self._log("🎉 All queued backups completed!")
            self._refresh_status()
            return
            
        uid = self.backup_queue.pop(0)
        self.cfg["active_hdd_id"] = uid
        from src import config
        config.save(self.cfg)
        
        connected = hdd_manager.get_all_connected_hdds()
        connected_dict = {u: r for r, u in connected}
        
        if uid not in connected_dict:
            self._log(f"⚠️  Skipping HDD {uid[:8]}... (Disconnected)")
            self._start_next_in_queue()
            return
            
        self._hdd_root = connected_dict[uid]
        self._log(f"\\n── Starting Backup for {self.cfg['hdds'][uid].get('hdd_label', 'HDD')} ──")
        self._on_backup()

    def _on_backup_all_connected(self):
        connected = hdd_manager.get_all_connected_hdds()
        connected_uids = [u for r, u in connected if u in self.cfg.get("hdds", {}) and u != "default"]
        if not connected_uids:
            self._log("⚠️ No registered HDDs connected to backup.")
            return
        self.queue_backup(connected_uids)
        
    def remove_hdd_profile(self, hdd_id: str):
        label = self.cfg["hdds"][hdd_id].get("hdd_label", "HDD")
        reply = QMessageBox.question(
            self, "Remove HDD",
            f"Are you sure you want to remove the profile for '{label}'?\n\nThis will NOT delete any backups, but will remove its settings.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            del self.cfg["hdds"][hdd_id]
            from src import config
            config.save(self.cfg)
            self._log(f"🗑️ Removed profile for {label}.")
            self._refresh_status()

    def open_hdd_settings(self, hdd_id: str):
        from main import SettingsDialog
        dlg = SettingsDialog(self.cfg, hdd_id, self)
        if dlg.exec():
            from src import config
            self.cfg = config.load()
            self._refresh_status()
            
    def eject_hdd_by_id(self, hdd_id: str, root_path: str = None):
        if not root_path:
            connected = hdd_manager.get_all_connected_hdds()
            root_path = next((r for r, u in connected if u == hdd_id), None)
            
        if root_path:
            if getattr(self, "_backup_running", False):
                self._log("⚠️ Cannot eject while backup is running.")
                return
                
            reply = QMessageBox.question(
                self, "Eject HDD",
                f"Safely eject the HDD at:\\n{root_path}\\n\\nMake sure no backup is running before ejecting.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

            if hasattr(self, "_stop_eject_countdown"):
                self._stop_eject_countdown()

            self._log(f"💿  Unmounting HDD at {root_path}…")
            ok, msg, device = hdd_manager.eject_hdd(root_path)
            if ok:
                self._log(f"✅  {msg}")
                self._tray.notify("💿 HDD Unmounted", "Safe to unplug — or click Mount to reconnect.")
            else:
                self._log(f"⚠️  Unmount failed: {msg}")
                self._tray.notify("⚠️ Unmount Failed", msg, is_error=True)
        else:
            self._log(f"⚠️  Cannot eject. Drive is not connected.")
            
        self._refresh_status()

    def mount_hdd_by_id(self, hdd_id: str):
        profile = self.cfg.get("hdds", {}).get(hdd_id)
        if not profile: return
        
        device = hdd_manager.find_device_by_uuid(hdd_id)
        if not device:
            QMessageBox.information(self, "Mount HDD", "No device node found to remount. Please replug the drive manually.")
            self._log(f"⚠️  Cannot mount {profile.get('hdd_label', 'HDD')}: Drive is physically disconnected.")
            return
            
        self._log(f"⏫  Mounting {profile.get('hdd_label', 'HDD')} ({device})…")
        ok, msg, mount_path = hdd_manager.mount_hdd(device)
        if ok:
            self._log(f"✅  {msg}")
            self._tray.notify("⏫ HDD Mounted", f"{profile.get('hdd_label', 'HDD')} is back online.")
        else:
            self._log(f"⚠️  Mount failed: {msg}")
            self._tray.notify("⚠️ Mount Failed", msg, is_error=True)
            
        self._refresh_status()

    # ─────────────────────────────────────────
    def _on_scan(self):
        self._log("⟳  Scanning for HDDs…")
        self._refresh_status()
        if self._hdd_root:
            self._log(f"✅  HDD found at: {self._hdd_root}")
        else:
            self._log("❌  HDD not found. Plug it in and try again.")

    def _on_init_hdd(self):
        root = QFileDialog.getExistingDirectory(self, "Select the root of your Portable HDD")
        if not root:
            return
            
        uid = hdd_manager.get_native_uuid(root)
        if not uid:
            QMessageBox.critical(self, "Error", "Could not read Native UUID of this drive.\nMake sure it is a valid physical volume.")
            return
            
        if uid in self.cfg.get("hdds", {}):
            reply = QMessageBox.question(
                self, "HDD already registered",
                f"This HDD is already paired as \"{self.cfg['hdds'][uid].get('label', '?')}\".\n"
                "Switch to this HDD profile?",
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.cfg["active_hdd_id"] = uid
                from src import config
                config.save(self.cfg)
                self._refresh_status()
            return
            
        label, ok = QInputDialog.getText(self, "HDD Label", "Enter a name for this HDD:", text="My Portable HDD")
        if not ok or not label:
            label = "My Portable HDD"
            
        from src import config
        from config import _default_hdd_profile
        profile = _default_hdd_profile()
        profile["hdd_label"] = label
        
        if "hdds" not in self.cfg:
            self.cfg["hdds"] = {}
        self.cfg["hdds"][uid] = profile
        self.cfg["active_hdd_id"] = uid
        config.save(self.cfg)
        
        self._log(f"＋  HDD registered! ID: {uid[:8]}...")
        self._refresh_status()

    def _on_backup(self):
        if hasattr(self, "_stop_eject_countdown"):
            self._stop_eject_countdown()

        if not self._hdd_root:
            QMessageBox.warning(self, "No HDD", "Connect and scan for the HDD first.")
            return
        
        include_paths = self.active_profile.get("include_paths", [])
        if not include_paths:
            QMessageBox.critical(self, "Source Missing", "Please add at least one folder/file to 'Include Paths'.")
            return
            
        ask = self.active_profile.get("ask_before_backup", True)
        self._start_backup_task(dry_run=ask)

    def _start_backup_task(self, dry_run: bool):
        # Indeterminate progress bar during backup
        self.progress_bar.setRange(0, 0)
        
        include_paths = self.active_profile.get("include_paths", [])
        dest = os.path.join(self._hdd_root, self.active_profile.get("dest_subfolder", "Backup_Workspace"))
        excludes = self.active_profile.get("exclude_dirs", [])
        
        self._set_running(True)
        self.progress_bar.setValue(0)
        
        if dry_run:
            self._log("━"*55)
            self._log("▶  Analyzing files (Dry Run)…")
            self._log("━"*55)
        else:
            self._log("━"*55)
            self._log("▶  Starting backup")
            self._log(f"   Includes: {len(include_paths)} item(s)")
            self._log(f"   Dest:    {dest}")
            self._log(f"   Exclude: {', '.join(excludes)}")
            self._log("━"*55)
            
        self._backup_start_time = datetime.datetime.now()
        self._worker = BackupWorker(include_paths, dest, excludes, dry_run=dry_run)
        self._worker.log.connect(self._log)
        self._worker.progress.connect(self.progress_bar.setValue)
        self._worker.finished.connect(self._on_backup_done)
        self._worker.dry_run_finished.connect(self._on_dry_run_finished)
        self._worker.start()

    def _on_dry_run_finished(self, changed_files: list, error_msg: str):
        self._set_running(False)
        
        if error_msg:
            if hasattr(self, '_tray'):
                self._tray.notify("Backup Failed", error_msg, is_error=True)
            QMessageBox.warning(self, "Backup Error", error_msg)
            self._log(f"❌ {error_msg}")
            return
            
        if not changed_files:
            reply = QMessageBox.question(
                self, 
                "No Changes Detected", 
                "The dry-run could not detect any new or modified files.\n\n"
                "If you just added empty folders or if parsing failed, you can force the backup anyway.\n\n"
                "Do you want to proceed with the backup?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                self._log("✅  Backup cancelled by user.")
                return
            
        dlg = ConfirmationDialog(changed_files, self)
        if dlg.exec():
            self._start_backup_task(dry_run=False)
        else:
            self._log("⏹  Backup cancelled by user.")

    def _on_backup_done(self, success: bool):
        self._set_running(False)
        self._worker = None
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100 if success else 0)

        if success:
            # Calculate duration
            duration_str = ""
            if hasattr(self, "_backup_start_time") and self._backup_start_time:
                elapsed = datetime.datetime.now() - self._backup_start_time
                total_secs = int(elapsed.total_seconds())
                if total_secs >= 60:
                    duration_str = f" in {total_secs // 60}m {total_secs % 60}s"
                else:
                    duration_str = f" in {total_secs}s"

            self._log(f"✅  Backup completed successfully{duration_str}!")

            if hasattr(self, '_tray'):
                self._tray.notify("Backup Complete", f"Backup completed successfully{duration_str}!")

            # Save last backup time & stats
            self.active_profile["last_backup_time"] = datetime.datetime.now().isoformat()
            if duration_str:
                self.active_profile["last_backup_duration"] = duration_str.replace(" in ", "")
            self.cfg["hdds"][self.cfg.get("active_hdd_id", "default")] = self.active_profile
            from src import config
            config.save(self.cfg)
            self._refresh_status()

            # Auto-eject with countdown banner
            if self.active_profile.get("auto_eject_after_backup", False) and self._hdd_root:
                delay_min = self.active_profile.get("auto_eject_delay_minutes", 2)
                delay_secs = max(0, delay_min) * 60
                if delay_secs == 0:
                    self._do_eject()
                else:
                    self._eject_seconds_left = delay_secs

                    # Single-shot timer fires the actual eject
                    self._eject_timer = QTimer(self)
                    self._eject_timer.setSingleShot(True)
                    self._eject_timer.timeout.connect(self._do_eject_from_countdown)
                    self._eject_timer.start(delay_secs * 1000)

                    # Per-second tick updates the countdown display
                    self._tick_timer = QTimer(self)
                    self._tick_timer.setInterval(1000)
                    self._tick_timer.timeout.connect(self._tick_eject_countdown)
                    self._tick_timer.start()

                    # Show the banner
                    self._update_eject_banner_text()
                    self._eject_banner.show()

            self._tray.notify("🔒 Backup Complete",
                              f"All files backed up{duration_str}.")
        else:
            self._log("❌  Backup finished with errors. See log above.")
            self._tray.notify("⚠️ Backup Error",
                              "Backup finished with errors. Open app to see log.",
                              is_error=True)
        self._tray.set_backup_running(False)

    def _update_eject_banner_text(self):
        """Refresh the countdown label in the eject banner."""
        secs = getattr(self, "_eject_seconds_left", 0)
        if secs <= 0:
            self._eject_time_lbl.setText("Ejecting now…")
            return
        m, s = divmod(secs, 60)
        if m > 0:
            self._eject_time_lbl.setText(f"HDD will eject in  {m}:{s:02d}  •  No activity detected")
        else:
            self._eject_time_lbl.setText(f"HDD will eject in  {s}s  •  No activity detected")

    def _tick_eject_countdown(self):
        """Called every second while auto-eject countdown is running."""
        self._eject_seconds_left = getattr(self, "_eject_seconds_left", 1) - 1
        if self._eject_seconds_left <= 0:
            self._eject_seconds_left = 0
        self._update_eject_banner_text()

        # Animate the disc icon (alternate 💿 / 🔵 for pulsing effect)
        icons = ["💿", "🔵"]
        tick = getattr(self, "_eject_icon_tick", 0)
        self._eject_icon_lbl.setText(icons[tick % 2])
        self._eject_icon_tick = tick + 1

    def _do_eject_from_countdown(self):
        """Called by _eject_timer when the countdown completes."""
        self._stop_eject_countdown()
        self._do_eject()

    def _cancel_eject(self):
        """User pressed Cancel — stop the countdown and hide the banner."""
        self._stop_eject_countdown()
        self._log("⏹  Auto-eject cancelled.")
        self._tray.notify("⏹ Eject Cancelled", "Auto-eject was cancelled.")

    def _stop_eject_countdown(self):
        """Stop all countdown timers and hide the banner."""
        if hasattr(self, "_eject_timer") and self._eject_timer is not None:
            self._eject_timer.stop()
            self._eject_timer = None
        if hasattr(self, "_tick_timer") and self._tick_timer is not None:
            self._tick_timer.stop()
            self._tick_timer = None
        self._eject_seconds_left = 0
        if hasattr(self, "_eject_banner"):
            self._eject_banner.hide()

    def _on_mount_hdd(self):
        """Remount a previously unmounted HDD."""
        device = getattr(self, "_ejected_device", None)
        if not device:
            QMessageBox.information(self, "Mount HDD",
                "No device to remount.\nPlug the drive back in and click 'Scan HDD'.")
            return
        self._log(f"⏫  Mounting {device}…")
        ok, msg, mount_path = hdd_manager.mount_hdd(device)
        if ok:
            self._log(f"✅  {msg}")
            self._tray.notify("⏫ HDD Mounted", "Drive is back online.")
            self._ejected_device = None
            self.mount_btn.setEnabled(False)

            if mount_path and os.path.isdir(mount_path):
                # Use the exact path returned by the mount command — fastest
                self._hdd_root = mount_path
                identity = hdd_manager.read_hdd_identity(mount_path)
                label = (identity or {}).get("label", self.active_profile.get("hdd_label", "HDD"))
                self.status_label.setText(f"{label}  ✓")
                self.status_dot.setStyleSheet(f"color:{SUCCESS}; font-size:16px;")
                self.hdd_path_label.setText(mount_path)
                self.backup_btn.setEnabled(True)
                self.eject_btn.setEnabled(True)
                self._tray.set_hdd_connected(True)
                self._log(f"🔍  HDD online at: {mount_path}")
            else:
                # Fallback: re-scan (e.g. Windows or path parsing failed)
                self._refresh_status()
                if self._hdd_root:
                    self._log(f"🔍  HDD detected at: {self._hdd_root}")
                else:
                    self._log("⚠️  Mounted but could not detect HDD path. Try Scan HDD.")
        else:
            self._log(f"⚠️  Mount failed: {msg}")
            self._tray.notify("⚠️ Mount Failed", msg, is_error=True)

    def _set_running(self, running: bool):
        self._backup_running = running
        self.scan_btn.setEnabled(not running)
        self.init_btn.setEnabled(not running)
        self.backup_all_btn.setEnabled(not running)
        self._tray.set_backup_running(running)
        self._refresh_status()

    def _on_settings(self):
        dlg = SettingsDialog(self.cfg, self.cfg.get("active_hdd_id", "default"), self)
        if dlg.exec():
            self.cfg = config.load()
            self._refresh_status()

    def _log(self, text: str):
        # Convert simple emojis/keywords to HTML color
        if "❌" in text or "⚠️" in text or "failed" in text.lower() or "error" in text.lower():
            html = f'<span style="color: {DANGER};">{text}</span>'
        elif "✅" in text or "successfully" in text.lower():
            html = f'<span style="color: {SUCCESS};">{text}</span>'
        elif "⟳" in text or "⏏" in text or "＋" in text or "⏷" in text or "▶" in text or "🔍" in text:
            html = f'<span style="color: {ACCENT};">{text}</span>'
        else:
            html = f'<span style="color: {SUBTEXT};">{text}</span>'
            
        self.log_box.append(html)
        if hasattr(self, 'auto_scroll_check') and self.auto_scroll_check.isChecked():
            self.log_box.verticalScrollBar().setValue(
                self.log_box.verticalScrollBar().maximum())


# ══════════════════════════════════════════════════════════════
#  Headless backup mode  (--headless-backup flag)
# ══════════════════════════════════════════════════════════════

def headless_backup():
    """Run a silent backup without opening the GUI (called by scheduler)."""
    import hdd_manager, config
    from backup_engine import BackupWorker
    from PyQt6.QtCore import QCoreApplication
    cfg  = config.load()
    root = hdd_manager.scan_for_hdd(cfg.get("hdd_identity_id", ""))
    if not root:
        print("BackupSync: HDD not found — skipping scheduled backup.")
        return
    include_paths = cfg.get("include_paths", [])
    dest = os.path.join(root, cfg.get("dest_subfolder", "Backup_Workspace"))
    excludes = cfg.get("exclude_dirs", [])
    app  = QCoreApplication(sys.argv)

    def _done(ok):
        if ok:
            # Save last backup time
            cfg["last_backup_time"] = datetime.datetime.now().isoformat()
            config.save(cfg)
            # Auto-eject if enabled for headless mode
            if cfg.get("auto_eject_after_backup", False) and cfg.get("auto_eject_headless", True):
                delay_min = cfg.get("auto_eject_delay_minutes", 2)
                import time
                if delay_min > 0:
                    print(f"BackupSync: Waiting {delay_min} min before eject…")
                    time.sleep(delay_min * 60)
                ok_ej, msg, _dev = hdd_manager.eject_hdd(root)
                print(f"BackupSync: Eject — {msg}")
        app.quit()

    worker = BackupWorker(include_paths, dest, excludes)
    worker.log.connect(print)
    worker.finished.connect(_done)
    worker.start()
    app.exec()


# ══════════════════════════════════════════════════════════════
#  Entry point
# ══════════════════════════════════════════════════════════════

def main():
    if "--headless-backup" in sys.argv:
        headless_backup()
        return

    # Windows: set App User Model ID so the taskbar groups under our icon,
    # not under the Python launcher. Must be called before QApplication.
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "BackupSyncPro.App.1"
            )
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName("BackupSync Pro")
    # Keep running when the main window is closed (tray stays active)
    app.setQuitOnLastWindowClosed(False)
    apply_dark_palette(app)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()