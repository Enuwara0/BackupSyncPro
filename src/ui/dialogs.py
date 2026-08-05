import os
from PyQt6.QtCore import Qt, QTime
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QListWidget, QHBoxLayout, QPushButton,
    QFrame, QStackedWidget, QScrollArea, QLineEdit, QComboBox, QTimeEdit,
    QSpinBox, QFileDialog, QMessageBox, QWidget, QApplication
)

from src.utils import config
from src.utils.theme import ThemeManager
from src.core import scheduler
from src.ui.components import ToggleSwitch, PathChipArea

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
