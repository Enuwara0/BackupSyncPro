import os
import sys
import datetime
from typing import Optional
import qtawesome as qta
from PyQt6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QScrollArea, QProgressBar, QTextEdit, QMessageBox,
    QApplication, QFileDialog, QInputDialog
)

from src.utils import config
from src.utils.theme import ThemeManager
from src.utils.tray_icon import TrayIcon
from src.core import hdd_manager
from src.core.backup_engine import BackupWorker
from src.ui.components import HDDCard, QFlowLayout, ToggleSwitch
from src.ui.dialogs import SettingsDialog, ConfirmationDialog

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
            on_eject_hdd     = lambda uid: None,
            on_mount_hdd     = lambda uid: None,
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
        logo.setFont(ThemeManager.get_font(26))
        hdr.addWidget(logo)
        col = QVBoxLayout()
        title = QLabel("BackupSync Pro")
        title.setFont(ThemeManager.get_font(17, bold=True))
        sub = QLabel("Smart, scheduled, cross-platform backup (APM Zero-Touch)")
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
        self.scroll_layout.setContentsMargins(0, 5, 10, 5)
        self.scroll_layout.setSpacing(12)
        self.scroll_area.setWidget(self.scroll_content)
        root.addWidget(self.scroll_area, 1)

        # ── Progress ──
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("%p%")
        root.addWidget(self.progress_bar)

        # ── Toggle Logs Button ──
        self.toggle_logs_btn = QPushButton("Toggle Logs ▼")
        self.toggle_logs_btn.setObjectName("sidebarNav")
        self.toggle_logs_btn.setMinimumHeight(30)
        self.toggle_logs_btn.clicked.connect(self._toggle_logs)
        root.addWidget(self.toggle_logs_btn)

        # ── Log Container ──
        self.log_container = QWidget()
        self.log_container.setMaximumHeight(0)
        log_layout = QVBoxLayout(self.log_container)
        log_layout.setContentsMargins(0, 5, 0, 0)

        log_hdr = QHBoxLayout()
        log_title = QLabel("Log Output")
        log_title.setFont(ThemeManager.get_font(13, bold=True))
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
        self.log_box.setFont(QFont("Courier New", 11))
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
        self.cfg["theme"] = new_theme
        config.save(self.cfg)
        ThemeManager.apply_theme(QApplication.instance(), new_theme)
        self._refresh_status()

    def _check_for_drive_changes(self):
        current_drives = set(hdd_manager._get_candidate_roots())
        if current_drives != self._last_drives:
            self._last_drives = current_drives
            self._refresh_status()

    def closeEvent(self, event):
        event.ignore()
        self.hide()

    def _refresh_status(self):
        try:
            connected = hdd_manager.get_all_connected_hdds()
            connected_dict = {u: r for r, u in connected}
            
            while self.scroll_layout.count():
                item = self.scroll_layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
                    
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
                        config.save(self.cfg)
                        
                root_path = connected_dict.get(uid, "")
                if root_path and os.name == 'nt':
                    root_path = os.path.normpath(root_path)
                    
                card = HDDCard(uid, profile, is_conn, root_path, self)
                
                if is_conn and root_path:
                    if not hasattr(self, "_monitors"):
                        self._monitors = {}
                    if uid not in self._monitors or not self._monitors[uid].isRunning():
                        mon = hdd_manager.StorageActivityMonitor(root_path, uid, parent=self)
                        mon.status_changed.connect(card.set_activity_status)
                        mon.start()
                        self._monitors[uid] = mon
                    else:
                        try:
                            self._monitors[uid].status_changed.disconnect()
                        except Exception:
                            pass
                        self._monitors[uid].status_changed.connect(card.set_activity_status)

                self.scroll_layout.addWidget(card)
            
            is_running = getattr(self, "_backup_running", False)
            self.backup_all_btn.setEnabled(any_connected and not is_running)
            
            self._tray.update_menu(self.cfg, set(connected_dict.keys()))
        except Exception as e:
            import traceback
            print("ERROR in _refresh_status:")
            traceback.print_exc()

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
        config.save(self.cfg)
        
        connected = hdd_manager.get_all_connected_hdds()
        connected_dict = {u: r for r, u in connected}
        
        if uid not in connected_dict:
            self._log(f"⚠️  Skipping HDD {uid[:8]}... (Disconnected)")
            self._start_next_in_queue()
            return
            
        self._hdd_root = connected_dict[uid]
        self._log(f"\n── Starting Backup for {self.cfg['hdds'][uid].get('hdd_label', 'HDD')} ──")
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
            config.save(self.cfg)
            self._log(f"🗑️ Removed profile for {label}.")
            self._refresh_status()

    def open_hdd_settings(self, hdd_id: str):
        dlg = SettingsDialog(self.cfg, hdd_id, self)
        if dlg.exec():
            self.cfg = config.load()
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

        self._log(f"🔍 Reading hardware serial from {root}…")
        identity = hdd_manager.read_hdd_identity(root)

        if not identity:
            reply = QMessageBox.question(
                self, "Register HDD",
                f"No BackupSync identity file found at:\n{root}\n\nDo you want to initialize this drive?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
            default_label = f"Portable HDD ({Path(root).drive or Path(root).name})"
            identity = hdd_manager.write_hdd_identity(root, default_label)

        if not identity:
            QMessageBox.critical(self, "Error", "Failed to initialize HDD identity.")
            return

        hdd_id = identity.get("hdd_id") or identity.get("id")
        if not hdd_id:
            QMessageBox.critical(self, "Error", "Could not read drive UUID/identifier.")
            return

        label = identity.get("label", "Portable HDD")

        if "hdds" not in self.cfg:
            self.cfg["hdds"] = {}

        if hdd_id not in self.cfg["hdds"]:
            self.cfg["hdds"][hdd_id] = {
                "hdd_label": label,
                "dest_subfolder": f"Backup_{hdd_id[:8]}",
                "include_paths": [],
                "exclude_dirs": [".git", "__pycache__", "$RECYCLE.BIN", "System Volume Information"],
                "auto_backup": True,
                "enable_backup": True
            }
            config.save(self.cfg)
            self._log(f"✅ Registered new HDD: '{label}' ({hdd_id[:8]})")
        else:
            self._log(f"ℹ️  HDD '{label}' is already registered.")

        self._refresh_status()

    def _on_backup(self):
        if not self._hdd_root or not os.path.exists(self._hdd_root):
            self._log("❌ Cannot start backup: HDD is not connected.")
            return

        cfg = self.active_profile
        include_paths = cfg.get("include_paths", [])

        if not include_paths:
            self._log("⚠️ No folders selected for backup. Click Settings on the HDD card to configure.")
            QMessageBox.information(
                self, "No Folders Selected",
                "Please select at least one folder to back up in HDD Settings."
            )
            return

        dest = os.path.join(self._hdd_root, cfg.get("dest_subfolder", "Backup_Workspace"))
        excludes = cfg.get("exclude_dirs", [])
        dry_run = cfg.get("dry_run_first", False)

        self._set_running(True)
        self.progress_bar.setValue(0)

        self._log("━"*55)
        self._log(f"🚀 Starting {'DRY RUN ' if dry_run else ''}backup -> {dest}")
        self._log(f"   Include: {', '.join(include_paths)}")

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
            self._log(f"❌ {error_msg}")
            return
            
        if not changed_files:
            reply = QMessageBox.question(
                self, "Dry Run Complete",
                "No files have changed since the last backup.\n\nDo you still want to proceed with the backup?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                self._log("ℹ️ Backup cancelled — no changes detected.")
                return

        self._set_running(True)
        dest = os.path.join(self._hdd_root, self.active_profile.get("dest_subfolder", "Backup_Workspace"))
        self._worker = BackupWorker(
            self.active_profile.get("include_paths", []),
            dest,
            self.active_profile.get("exclude_dirs", []),
            dry_run=False
        )
        self._worker.log.connect(self._log)
        self._worker.progress.connect(self.progress_bar.setValue)
        self._worker.finished.connect(self._on_backup_done)
        self._worker.start()

    def _on_backup_done(self, success: bool):
        self._set_running(False)
        if success:
            self._log("🎉  Backup completed successfully!")
            duration_str = ""
            if hasattr(self, "_backup_start_time"):
                elapsed = datetime.datetime.now() - self._backup_start_time
                secs = elapsed.total_seconds()
                m, s = divmod(int(secs), 60)
                duration_str = f" in {m}m {s}s" if m > 0 else f" in {s}s"
                self._log(f"⏱️  Time taken: {duration_str.strip()}")

            if duration_str:
                self.active_profile["last_backup_duration"] = duration_str.replace(" in ", "")
            self.cfg["hdds"][self.cfg.get("active_hdd_id", "default")] = self.active_profile
            config.save(self.cfg)
            self._refresh_status()

            self._tray.notify("🔒 Backup Complete", f"All files backed up{duration_str}.")
        else:
            self._log("❌  Backup finished with errors. See log above.")
            self._tray.notify("⚠️ Backup Error", "Backup finished with errors. Open app to see log.", is_error=True)
        self._tray.set_backup_running(False)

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
        app.quit()

    worker = BackupWorker(include_paths, dest, excludes)
    worker.log.connect(print)
    worker.finished.connect(_done)
    worker.start()
    app.exec()
