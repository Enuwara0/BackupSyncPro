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
            ("🔋 Power (APM)", self._build_power_page()),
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

    # ── Page Builders ──────────────────────────────────────────

    PRESETS = {
        "Developer (Code/Web)": ["node_modules", ".git", "__pycache__", ".pio", "build", "dist", "venv", ".DS_Store"],
        "Content Creator (Media)": [".pkf", "Proxies", "Media Cache Files", "Render Files", ".DS_Store"],
        "General (Documents)": [".tmp", "~*", "Thumbs.db", ".DS_Store"],
    }

    def _build_backup_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(16)
        lay.setContentsMargins(24, 24, 24, 24)

        # Drive Profile Template / Preset
        lay.addWidget(self._section("Drive Profile Template"))

        tpl_row = QHBoxLayout()
        tpl_lbl = QLabel("Template Preset:")
        tpl_lbl.setObjectName("subtextLabel")
        tpl_row.addWidget(tpl_lbl)

        self.preset_combo = QComboBox()
        self.preset_combo.addItems([
            "Custom (Manual)",
            "Developer (Code/Web)",
            "Content Creator (Media)",
            "General (Documents)"
        ])
        self.preset_combo.setMinimumHeight(32)
        saved_preset = self.active_profile.get("profile_preset", "Custom (Manual)")
        if saved_preset in [
            "Custom (Manual)", "Developer (Code/Web)", "Content Creator (Media)", "General (Documents)"
        ]:
            self.preset_combo.setCurrentText(saved_preset)
        else:
            self.preset_combo.setCurrentIndex(0)

        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        tpl_row.addWidget(self.preset_combo, 1)
        lay.addLayout(tpl_row)

        lay.addSpacing(12)

        # Drive Label
        lay.addWidget(self._section("Drive Profile"))
        
        lbl_row = QHBoxLayout()
        lbl_text = QLabel("Name / Label:")
        lbl_text.setObjectName("subtextLabel")
        lbl_row.addWidget(lbl_text)
        
        self.hdd_label_edit = QLineEdit(self.active_profile.get("hdd_label", "My Portable HDD"))
        self.hdd_label_edit.setMinimumHeight(32)
        lbl_row.addWidget(self.hdd_label_edit)
        lay.addLayout(lbl_row)

        lay.addSpacing(12)
        lay.addWidget(self._section("Include Paths (Folders / Files to Back Up)"))

        self.include_area = PathChipArea(self)
        self.include_area.set_paths(self.active_profile.get("include_paths", []))
        lay.addWidget(self.include_area)

        # Quick Add Row
        inc_row = QHBoxLayout()
        self.new_include = QLineEdit()
        self.new_include.setPlaceholderText("Enter folder or file path to include…")
        self.new_include.setMinimumHeight(32)
        
        browse_dir_btn = QPushButton("📁 Folder")
        browse_dir_btn.setMinimumHeight(32)
        browse_dir_btn.clicked.connect(lambda: self._browse_add_path(self.new_include, is_dir=True))

        browse_file_btn = QPushButton("📄 File")
        browse_file_btn.setMinimumHeight(32)
        browse_file_btn.clicked.connect(lambda: self._browse_add_path(self.new_include, is_dir=False))

        add_inc_btn = QPushButton("＋ Add")
        add_inc_btn.setObjectName("primary")
        add_inc_btn.setMinimumHeight(32)
        add_inc_btn.clicked.connect(self._add_include)

        inc_row.addWidget(self.new_include, 1)
        inc_row.addWidget(browse_dir_btn)
        inc_row.addWidget(browse_file_btn)
        inc_row.addWidget(add_inc_btn)
        lay.addLayout(inc_row)

        lay.addSpacing(12)
        lay.addWidget(self._section("Destination Subfolder on Drive"))

        dest_row = QHBoxLayout()
        dest_lbl = QLabel("Backup folder:")
        dest_lbl.setObjectName("subtextLabel")
        dest_row.addWidget(dest_lbl)
        
        self.dest_edit = QLineEdit(self.active_profile.get("dest_subfolder", "Backup_Workspace"))
        self.dest_edit.setMinimumHeight(32)
        dest_row.addWidget(self.dest_edit)
        lay.addLayout(dest_row)

        lay.addSpacing(12)
        lay.addWidget(self._section("Exclude Patterns (Folder names to skip)"))

        self.exclude_area = PathChipArea(self)
        self.exclude_area.set_paths(self.active_profile.get("exclude_dirs", []))
        lay.addWidget(self.exclude_area)

        exc_row = QHBoxLayout()
        self.new_exclude = QLineEdit()
        self.new_exclude.setPlaceholderText("e.g. node_modules, .git, temp…")
        self.new_exclude.setMinimumHeight(32)

        add_exc_btn = QPushButton("＋ Add Exclude")
        add_exc_btn.setMinimumHeight(32)
        add_exc_btn.clicked.connect(self._add_exclude)

        exc_row.addWidget(self.new_exclude, 1)
        exc_row.addWidget(add_exc_btn)
        lay.addLayout(exc_row)

        lay.addStretch()
        return w

    def _build_schedule_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(16)
        lay.setContentsMargins(24, 24, 24, 24)

        lay.addWidget(self._section("Automatic Backup Schedule"))

        # Frequency
        freq_row = QHBoxLayout()
        freq_lbl = QLabel("Schedule Frequency:")
        freq_lbl.setObjectName("subtextLabel")
        freq_row.addWidget(freq_lbl)

        self.schedule_combo = QComboBox()
        self.schedule_combo.addItems(["Disabled (Manual only)", "Daily", "Weekly"])
        self.schedule_combo.setMinimumHeight(32)
        
        st = self.active_profile.get("schedule_type", "none")
        combo_map = {"none": 0, "daily": 1, "weekly": 2}
        self.schedule_combo.setCurrentIndex(combo_map.get(st, 0))
        self.schedule_combo.currentIndexChanged.connect(self._on_schedule_change)
        
        freq_row.addWidget(self.schedule_combo, 1)
        lay.addLayout(freq_row)

        # Time
        time_row = QHBoxLayout()
        time_lbl = QLabel("Run At Time:")
        time_lbl.setObjectName("subtextLabel")
        time_row.addWidget(time_lbl)

        sh = self.active_profile.get("schedule_hour", 2)
        sm = self.active_profile.get("schedule_minute", 0)
        
        self.time_edit = QTimeEdit()
        self.time_edit.setTime(QTime(sh, sm))
        self.time_edit.setDisplayFormat("hh:mm AP")
        self.time_edit.setMinimumHeight(32)
        time_row.addWidget(self.time_edit, 1)
        lay.addLayout(time_row)

        # Day of week
        day_row = QHBoxLayout()
        day_lbl = QLabel("Day of Week (Weekly only):")
        day_lbl.setObjectName("subtextLabel")
        day_row.addWidget(day_lbl)

        self.day_combo = QComboBox()
        self.day_combo.addItems([
            "Monday", "Tuesday", "Wednesday",
            "Thursday", "Friday", "Saturday", "Sunday"
        ])
        self.day_combo.setCurrentIndex(self.active_profile.get("schedule_weekday", 0))
        self.day_combo.setMinimumHeight(32)
        day_row.addWidget(self.day_combo, 1)
        lay.addLayout(day_row)

        # Info text
        self.schedule_info = QLabel("")
        self.schedule_info.setObjectName("subtextLabel")
        self.schedule_info.setWordWrap(True)
        lay.addWidget(self.schedule_info)

        # Initial enable/disable state
        self._on_schedule_change(self.schedule_combo.currentIndex())

        lay.addStretch()
        return w

    def _build_general_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(16)
        lay.setContentsMargins(24, 24, 24, 24)

        lay.addWidget(self._section("Appearance"))
        
        theme_row = QHBoxLayout()
        theme_lbl = QLabel("App Theme:")
        theme_lbl.setObjectName("subtextLabel")
        theme_row.addWidget(theme_lbl)

        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["Dark", "Light"])
        self.theme_combo.setMinimumHeight(32)
        current = self.cfg.get("theme", "dark").title()
        self.theme_combo.setCurrentText(current if current in ["Dark", "Light"] else "Dark")
        self.theme_combo.currentTextChanged.connect(self._on_theme_changed)
        theme_row.addWidget(self.theme_combo, 1)
        theme_row.addStretch()
        lay.addLayout(theme_row)

        lay.addSpacing(16)
        lay.addWidget(self._section("Drive Features"))
        
        self.enable_backup_check = ToggleSwitch("Enable Backup capabilities for this drive")
        self.enable_backup_check.setChecked(self.active_profile.get("enable_backup", True))
        lay.addWidget(self.enable_backup_check)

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

        lay.addStretch()
        return w

    def _build_power_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(16)
        lay.setContentsMargins(24, 24, 24, 24)

        lay.addWidget(self._section("Zero-Touch APM Power Management"))
        
        info = QLabel(
            "BackupSync Pro relies on native drive APM (Advanced Power Management) firmware.\n\n"
            "The background monitoring engine runs in a completely passive mode without reading or polling files, "
            "allowing your external drive to spin down and sleep naturally when idle."
        )
        info.setObjectName("subtextLabel")
        info.setWordWrap(True)
        lay.addWidget(info)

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

    def _section(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("sectionLabel")
        return lbl

    def _on_preset_changed(self, index: int):
        preset_name = self.preset_combo.currentText()
        if preset_name in self.PRESETS:
            patterns = self.PRESETS[preset_name]
            self.exclude_area.set_paths(patterns)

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
        QMessageBox.information(self, "Done", "All schedules and startup entries removed.")

    def _save(self):
        # Backup tab
        self.active_profile["profile_preset"]  = self.preset_combo.currentText()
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
        self.active_profile["ask_before_backup"] = self.ask_check.isChecked()
        self.active_profile["enable_backup"]     = self.enable_backup_check.isChecked()

        config.save(self.cfg)

        # Apply scheduler
        try:
            scheduler.apply(startup, sched_type, t.hour(), t.minute(), dow)
        except Exception as e:
            QMessageBox.warning(self, "Scheduler Warning",
                                f"Settings saved, but could not apply schedule:\n{e}")

        self.accept()
