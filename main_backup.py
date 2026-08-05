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

import qtawesome as qta

from PyQt6.QtCore import Qt, QTime, QTimer, QRect, QSize, QPoint, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui  import QColor, QFont, QPalette, QPainter
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QInputDialog,
    QHBoxLayout, QLabel, QLayout, QLayoutItem, QLineEdit, QListWidget, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QScrollArea, QSpinBox, QTextEdit,
    QSizePolicy, QTabWidget, QTimeEdit, QVBoxLayout, QGridLayout, QWidget, QStackedWidget,
)
from typing import Optional

from src.utils import config
from src.core import hdd_manager
from src.core import scheduler
from src.core.backup_engine import BackupWorker
from src.utils.tray_icon import TrayIcon


from src.utils.theme import ThemeManager


# ══════════════════════════════════════════════════════════════
#  Custom UI Widgets
# ══════════════════════════════════════════════════════════════

class ToggleSwitch(QCheckBox):
    """A modern mobile-style toggle switch instead of standard checkbox."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        cfg = config.load()
        theme_name = cfg.get("theme", "dark")
        c = ThemeManager.THEMES.get(theme_name, ThemeManager.THEMES["dark"])
        
        self._bg_color = QColor(c["BORDER"])
        self._circle_color = QColor("#cdd6f4")
        self._active_color = QColor(c["ACCENT"])
        self._text_color = QColor(c["TEXT"])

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
        p.setPen(self._text_color)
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
        lbl.setObjectName("titleLabel")
        lay.addWidget(lbl)

        self.list_widget = QListWidget()
        self.list_widget.addItems(changed_files)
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
        
        side_lay = QVBoxLayout(sidebar)
        side_lay.setContentsMargins(0, 16, 0, 16)
        side_lay.setSpacing(4)
        
        self.nav_buttons = []
        self.stack = QStackedWidget()
        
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
            btn.setObjectName("sidebarNav")
            btn.clicked.connect(lambda checked, i=idx: self._switch_page(i))
            self.nav_buttons.append(btn)
            side_lay.addWidget(btn)
            
            # Add to stack wrapped in scrollable area
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            widget.setObjectName("scrollContent")
            scroll.setWidget(widget)
            self.stack.addWidget(scroll)

        side_lay.addStretch()
        root.addWidget(sidebar)
        
        # ── Right Content Area ──
        right_frame = QFrame()
        right_lay = QVBoxLayout(right_frame)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(0)
        
        right_lay.addWidget(self.stack)
        
        # Footer Action Bar
        footer = QFrame()
        footer.setFixedHeight(60)
        foot_lay = QHBoxLayout(footer)
        foot_lay.setContentsMargins(24, 0, 24, 0)
        
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        
        save_btn = QPushButton("Save Settings")
        save_btn.setObjectName("primary")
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
        self.schedule_info.setObjectName("subtextLabel")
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
        info.setObjectName("subtextLabel")
        info.setWordWrap(True)
        info.setMinimumHeight(35)
        lay.addWidget(info)

        lay.addSpacing(16)
        lay.addWidget(self._section("Appearance"))
        
        theme_row = QHBoxLayout()
        theme_lbl = QLabel("Theme Selection:")
        theme_lbl.setObjectName("titleLabel")
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["Dark", "Light"])
        self.theme_combo.setCurrentText("Light" if self.cfg.get("theme", "dark") == "light" else "Dark")
        self.theme_combo.currentTextChanged.connect(self._on_theme_changed)
        
        theme_row.addWidget(theme_lbl)
        theme_row.addWidget(self.theme_combo)
        theme_row.addStretch()
        lay.addLayout(theme_row)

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

    def _on_theme_changed(self, text: str):
        theme_name = text.lower()
        self.cfg["theme"] = theme_name
        config.save(self.cfg)
        ThemeManager.apply_theme(QApplication.instance(), theme_name)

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
        self.eject_check.setToolTip("Safely unmounts the drive after a manual backup completes.")
        lay.addWidget(self.eject_check)

        # Indented container
        indent_w = QWidget()
        indent_lay = QVBoxLayout(indent_w)
        indent_lay.setContentsMargins(24, 0, 0, 0)
        indent_lay.setSpacing(12)

        delay_row = QHBoxLayout()
        self.delay_lbl = QLabel("Wait before ejecting:")
        self.delay_lbl.setObjectName("subtextLabel")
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
        self.eject_headless_check.setToolTip("Allows the app to auto-eject the drive after scheduled background backups finish.")
        indent_lay.addWidget(self.eject_headless_check)
        
        lay.addWidget(indent_w)

        eject_info = QLabel(
            "After ejecting you can safely unplug the drive. "
            "Click 'Scan HDD' to reconnect when you plug it back in."
        )
        eject_info.setObjectName("subtextLabel")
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
        self.idle_eject_check.setToolTip("Ejects the drive if the system is idle, preventing unnecessary disk spin.")
        lay.addWidget(self.idle_eject_check)

        # Indented container
        indent_w = QWidget()
        indent_lay = QVBoxLayout(indent_w)
        indent_lay.setContentsMargins(24, 0, 0, 0)
        indent_lay.setSpacing(12)

        idle_row = QHBoxLayout()
        self.idle_lbl = QLabel("System idle timeout:")
        self.idle_lbl.setObjectName("subtextLabel")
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
        info.setObjectName("subtextLabel")
        info.setWordWrap(True)
        lay.addWidget(info)
        
        clear_btn = QPushButton("Remove All Schedules && Startup Entries")
        clear_btn.setObjectName("danger")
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
        
        # Calculate Capacity
        import shutil
        pct = 0
        if is_connected and root_path:
            try:
                total, used, free = shutil.disk_usage(root_path)
                pct = int((used / total) * 100) if total > 0 else 0
            except:
                pass
                
        if not is_connected:
            self.setObjectName("card_gray")
        elif pct < 50:
            self.setObjectName("card_cyan")
        else:
            self.setObjectName("card_orange")
            
        self.setFixedWidth(290)

        layout = QGridLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(6)
        
        # ── Row 0: Icon, Title, Menu ──
        self.icon_lbl = QLabel("⛁")
        self.icon_lbl.setFont(QFont("", 24))
        self.icon_lbl.setStyleSheet("color: #7a8294;")
        layout.addWidget(self.icon_lbl, 0, 0)
        
        title = QLabel(profile.get("hdd_label", "Unknown HDD"))
        title.setFont(QFont("", 13, QFont.Weight.Bold))
        layout.addWidget(title, 0, 1)
        
        from PyQt6.QtWidgets import QMenu, QSizePolicy, QToolButton
        from PyQt6.QtGui import QAction, QFontMetrics
        
        btn_menu = QToolButton()
        btn_menu.setIcon(qta.icon('fa5s.ellipsis-v', color='#A0A0A0', color_active='#00FFFF'))
        btn_menu.setFixedSize(24, 24)
        btn_menu.setToolTip("Drive Options")
        btn_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        btn_menu.setStyleSheet("""
            QToolButton {
                background: transparent;
                border: none;
            }
            QToolButton:hover {
                background-color: rgba(255, 255, 255, 0.1);
                border-radius: 4px;
            }
            QToolButton::menu-indicator { 
                image: none; 
            }
        """)
        menu = QMenu(btn_menu)
        
        action_settings = QAction(qta.icon('fa5s.cog'), "Settings", self)
        action_settings.triggered.connect(lambda: self.mw.open_hdd_settings(self.hdd_id))
        menu.addAction(action_settings)
        
        action_remove = QAction(qta.icon('fa5s.trash'), "Remove Drive", self)
        action_remove.triggered.connect(lambda: self.mw.remove_hdd_profile(self.hdd_id))
        menu.addAction(action_remove)
            
        btn_menu.setMenu(menu)
        layout.addWidget(btn_menu, 0, 2, Qt.AlignmentFlag.AlignRight)
        
        # ── Row 1-3: Info ──
        raw_path = root_path if is_connected else "Disconnected"
        fm = QFontMetrics(QFont("", 10))
        elided_path = fm.elidedText(raw_path, Qt.TextElideMode.ElideMiddle, 180)
        path_lbl = QLabel(elided_path)
        path_lbl.setObjectName("infoLabel")
        path_lbl.setStyleSheet("font-size: 10px;")
        layout.addWidget(path_lbl, 1, 0, 1, 3)
        
        fs_type = hdd_manager.get_filesystem_type(root_path) if is_connected and root_path else "—"
        self.fmt_lbl = QLabel(f"Fmt: {fs_type}")
        self.fmt_lbl.setStyleSheet("color: #888888; font-size: 10px;")
        layout.addWidget(self.fmt_lbl, 2, 0, 1, 3)
        
        last_ts = profile.get("last_backup_time", "")
        if last_ts:
            try:
                import datetime
                dt = datetime.datetime.fromisoformat(last_ts)
                fmt_time = dt.strftime("%Y-%m-%d %H:%M")
                self.last_lbl = QLabel(f"Last: {fmt_time}")
            except:
                self.last_lbl = QLabel("Last: Unknown")
        else:
            self.last_lbl = QLabel("Last: Never")
        self.last_lbl.setStyleSheet("color: #888888; font-size: 10px;")
        layout.addWidget(self.last_lbl, 3, 0, 1, 3)
        
        # ── Row 4: Progress & Buttons ──
        bot_layout = QHBoxLayout()
        prog_bar = QProgressBar()
        prog_bar.setValue(pct)
        prog_bar.setTextVisible(False)
        prog_bar.setFixedHeight(4)
        pct_lbl = QLabel(f"{pct}%")
        pct_lbl.setFont(QFont("", 10, QFont.Weight.Bold))
        bot_layout.addWidget(prog_bar)
        bot_layout.addWidget(pct_lbl)
        
        bot_layout.addStretch()
        
        self.btn_backup = QPushButton(qta.icon('fa5s.play', color='#121212', color_active='#000000'), "")
        self.btn_backup.setObjectName("primary")
        self.btn_backup.setFixedSize(24, 24)
        self.btn_backup.setToolTip("Backup Now")
        self.btn_backup.setEnabled(is_connected and not getattr(self.mw, "_backup_running", False))
        self.btn_backup.clicked.connect(lambda: self.mw.queue_backup([self.hdd_id]))
        bot_layout.addWidget(self.btn_backup)
        
        self.btn_eject = None
        self.btn_mount = None
        last_dev = profile.get("last_device_node")
        
        if is_connected:
            self.btn_eject = QPushButton(qta.icon('fa5s.eject', color='#A0A0A0', color_active='#00FFFF'), "")
            self.btn_eject.setObjectName("chip")
            self.btn_eject.setFixedSize(24, 24)
            self.btn_eject.setToolTip("Eject Drive")
            self.btn_eject.clicked.connect(lambda: self.mw.eject_hdd_by_id(self.hdd_id, self.root_path))
            bot_layout.addWidget(self.btn_eject)
        elif last_dev:
            self.btn_mount = QPushButton(qta.icon('fa5s.plug', color='gray'), "")
            self.btn_mount.setObjectName("chip")
            self.btn_mount.setFixedSize(24, 24)
            self.btn_mount.setToolTip("Attempt to Mount Drive")
            self.btn_mount.clicked.connect(lambda: self.mw.remount_drive(self.hdd_id))
            bot_layout.addWidget(self.btn_mount)
            
        layout.addLayout(bot_layout, 4, 0, 1, 3)
        
        if not is_connected:
            self.set_disconnected_state()

    def set_disconnected_state(self):
        """Visually update the card to a Disconnected state."""
        self.icon_lbl.setStyleSheet("color: #333333;")
        
        self.btn_backup.hide()
        if self.btn_eject:
            self.btn_eject.hide()

    # ── Slots ─────────────────────────────────────────────────────────────────

    def _show_partition_notice(self):
        """Display a dark/cyan styled QMessageBox about file system compatibility."""
        msg = QMessageBox(self)
        msg.setWindowTitle("File System Compatibility")
        msg.setText(
            "For seamless cross-platform backups between Windows and macOS, "
            "we highly recommend using the EXFAT format."
        )
        msg.setInformativeText(
            "• EXFAT: Fully supported on Windows, macOS, and Linux.\n"
            "• NTFS: Supported on Windows, but read-only on macOS.\n"
            "• APFS/Mac OS Extended: Supported on macOS, but not natively recognized on Windows.\n\n"
            "Note: Native drive formatting features will be introduced in V2.0."
        )
        msg.setIcon(QMessageBox.Icon.Information)
        msg.setStandardButtons(QMessageBox.StandardButton.Ok)

        # ── Apply dark/cyan stylesheet ──
        msg.setStyleSheet("""
            QMessageBox {
                background-color: #1e1e1e;
                color: #f3f4f6;
                font-size: 13px;
            }
            QMessageBox QLabel {
                color: #f3f4f6;
                background: transparent;
            }
            QMessageBox QPushButton {
                background-color: #121212;
                color: #00e5ff;
                border: 1px solid #00e5ff;
                border-radius: 6px;
                padding: 6px 20px;
                font-size: 12px;
            }
            QMessageBox QPushButton:hover {
                background-color: rgba(0,229,255,0.12);
            }
            QMessageBox QPushButton:pressed {
                background-color: rgba(0,229,255,0.25);
            }
        """)
        msg.exec()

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
            on_mount_hdd     = self.remount_drive,
            on_quit          = QApplication.instance().quit,
            parent           = self,
        )
        self._tray.show()

        self._refresh_status()

        # ── Auto-Detect Drives Polling ──
        self._last_drives = set(hdd_manager._get_candidate_roots())
        self._auto_detect_timer = QTimer(self)
        self._auto_detect_timer.timeout.connect(self._check_for_drive_changes)
        self._auto_detect_timer.start(2500)  # Check every 2.5 seconds

    def _check_for_drive_changes(self):
        """Silently polls for newly plugged or unplugged drives and refreshes the UI if changed."""
        current_drives = set(hdd_manager._get_candidate_roots())
        if current_drives != self._last_drives:
            self._last_drives = current_drives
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
        sub.setObjectName("subtextLabel")
        col.addWidget(title)
        col.addWidget(sub)
        hdr.addLayout(col)
        hdr.addStretch()
        
        # Theme Toggle in Header
        self.btn_theme = QPushButton()
        self.btn_theme.setFixedSize(30, 30)
        self.btn_theme.setObjectName("chip")
        current_theme = self.cfg.get("theme", "dark")
        icon_name = 'fa5s.moon' if current_theme == "light" else 'fa5s.sun'
        icon_color = 'white' if current_theme == "light" else 'black'
        self.btn_theme.setIcon(qta.icon(icon_name, color=icon_color))
        self.btn_theme.clicked.connect(self._toggle_theme)
        
        hdr.addWidget(self.btn_theme)

        # Schedule badge
        self.sched_badge = QLabel("")
        hdr.addWidget(self.sched_badge)
        root.addLayout(hdr)


        # ── Global Actions ──
        act_row = QHBoxLayout()
        self.scan_btn = QPushButton("⟳ Scan")
        self.scan_btn.clicked.connect(self._on_scan)
        self.scan_btn.setMinimumHeight(38)
        
        self.init_btn = QPushButton("＋ Register New HDD")
        self.init_btn.clicked.connect(self._on_init_hdd)
        self.init_btn.setMinimumHeight(38)
        
        self.backup_all_btn = QPushButton("▶ Backup All Connected")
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
        self.scroll_content = QWidget()
        self.scroll_content.setObjectName("scrollContent")
        self.scroll_layout = QFlowLayout(self.scroll_content)
        self.scroll_layout.setContentsMargins(0, 5, 10, 5) # Leave space for scrollbar
        self.scroll_layout.setSpacing(12)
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
        self._eject_title_lbl.setObjectName("accentLabel")
        self._eject_time_lbl = QLabel("Ejecting in 2:00")
        self._eject_time_lbl.setObjectName("subtextLabel")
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

        # ── Toggle Logs Button ──
        self.toggle_logs_btn = QPushButton("Toggle Logs ▼")
        self.toggle_logs_btn.setObjectName("sidebarNav")
        self.toggle_logs_btn.setMinimumHeight(30)
        self.toggle_logs_btn.clicked.connect(self._toggle_logs)
        root.addWidget(self.toggle_logs_btn)

        # ── Log Container ──
        self.log_container = QWidget()
        self.log_container.setMaximumHeight(0) # Hidden by default
        log_layout = QVBoxLayout(self.log_container)
        log_layout.setContentsMargins(0, 5, 0, 0)

        log_hdr = QHBoxLayout()
        log_title = QLabel("Log Output")
        log_title.setFont(QFont("", 13, QFont.Weight.Bold))
        log_hdr.addWidget(log_title)
        log_hdr.addStretch()
        
        self.auto_scroll_check = ToggleSwitch("Auto-scroll")
        self.auto_scroll_check.setChecked(True)
        log_hdr.addWidget(self.auto_scroll_check)
        
        clear_btn = QPushButton("Clear")
        clear_btn.setObjectName("chip")
        clear_btn.setMinimumWidth(70)
        clear_btn.clicked.connect(lambda: self.log_box.clear())
        log_hdr.addWidget(clear_btn)
        log_layout.addLayout(log_hdr)

        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setFont(QFont("Menlo, Consolas, monospace", 11))
        log_layout.addWidget(self.log_box)
        
        root.addWidget(self.log_container)



    # ─────────────────────────────────────────
    
    def _toggle_logs(self):
        is_hidden = self.log_container.maximumHeight() == 0
        self.log_anim = QPropertyAnimation(self.log_container, b"maximumHeight")
        self.log_anim.setDuration(300)
        self.log_anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
        
        if is_hidden:
            self.log_anim.setStartValue(0)
            self.log_anim.setEndValue(250)
            self.toggle_logs_btn.setText("Hide Logs ▲")
        else:
            self.log_anim.setStartValue(self.log_container.height())
            self.log_anim.setEndValue(0)
            self.toggle_logs_btn.setText("Toggle Logs ▼")
            
        self.log_anim.start()

    def _toggle_theme(self):
        current = self.cfg.get("theme", "dark")
        new_theme = "light" if current == "dark" else "dark"
        icon_name = 'fa5s.moon' if new_theme == "light" else 'fa5s.sun'
        icon_color = 'white' if new_theme == "light" else 'black'
        self.btn_theme.setIcon(qta.icon(icon_name, color=icon_color))
        self._on_theme_changed(new_theme)

    def _on_theme_changed(self, text: str):
        theme_name = text.lower()
        self.cfg["theme"] = theme_name
        config.save(self.cfg)
        ThemeManager.apply_theme(QApplication.instance(), theme_name)
        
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
                dev_node = hdd_manager.get_device_node(connected_dict[uid])
                if dev_node:
                    self.cfg["hdds"][uid]["last_device_node"] = dev_node
                    from src.utils import config
                    config.save(self.cfg)
                    
            root_path = connected_dict.get(uid, "")
            card = HDDCard(uid, profile, is_conn, root_path, self)
            
            self.scroll_layout.addWidget(card)
        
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
        from src.utils import config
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
            from src.utils import config
            config.save(self.cfg)
            self._log(f"🗑️ Removed profile for {label}.")
            self._refresh_status()

    def open_hdd_settings(self, hdd_id: str):
        from main import SettingsDialog
        dlg = SettingsDialog(self.cfg, hdd_id, self)
        if dlg.exec():
            from src.utils import config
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

    def remount_drive(self, hdd_id: str):
        profile = self.cfg.get("hdds", {}).get(hdd_id)
        if not profile: return
        
        device_node = profile.get("last_device_node")
        if not device_node:
            QMessageBox.critical(self, "Remount Failed", "No device node stored for this drive.")
            return
            
        import subprocess, platform
        self._log(f"⏫  Attempting to remount {profile.get('hdd_label', 'HDD')} at {device_node}...")
        
        if platform.system() == "Darwin":
            cmd = ['diskutil', 'mount', device_node]
        elif platform.system() == "Linux":
            cmd = ['udisksctl', 'mount', '-b', device_node]
        else:
            QMessageBox.critical(self, "Remount Failed", "Software remounting is not easily supported on this OS.")
            return
            
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            self._log(f"✅  Remount successful: {result.stdout.strip()}")
            self._refresh_status()
        else:
            err_msg = result.stderr.strip() or result.stdout.strip()
            self._log(f"⚠️  Remount failed: {err_msg}")
            QMessageBox.critical(self, "Mount Error", f"Command failed:\n{err_msg}")
            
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
                from src.utils import config
                config.save(self.cfg)
                self._refresh_status()
            return
            
        label, ok = QInputDialog.getText(self, "HDD Label", "Enter a name for this HDD:", text="My Portable HDD")
        if not ok or not label:
            label = "My Portable HDD"
            
        from src.utils import config
        from src.utils.config import _default_hdd_profile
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
            from src.utils import config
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
                self.status_dot.setObjectName("successLabel")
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
        c = ThemeManager.THEMES.get(self.cfg.get("theme", "dark"), ThemeManager.THEMES["dark"])
        # Convert simple emojis/keywords to HTML color
        if "❌" in text or "⚠️" in text or "failed" in text.lower() or "error" in text.lower():
            html = f'<span style="color: {c["DANGER"]};">{text}</span>'
        elif "✅" in text or "successfully" in text.lower():
            html = f'<span style="color: {c["SUCCESS"]};">{text}</span>'
        elif "⟳" in text or "⏏" in text or "＋" in text or "⏷" in text or "▶" in text or "🔍" in text:
            html = f'<span style="color: {c["ACCENT"]};">{text}</span>'
        else:
            html = f'<span style="color: {c["SUBTEXT"]};">{text}</span>'
            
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
                ok_ej, msg = hdd_manager.spindown_hdd(root)
                print(f"BackupSync: Spin Down — {msg}")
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
    cfg = config.load()
    ThemeManager.apply_theme(app, cfg.get("theme", "dark"))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()