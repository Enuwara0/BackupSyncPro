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
        logo.setFont(ThemeManager.get_font(26))
        hdr.addWidget(logo)
        col = QVBoxLayout()
        title = QLabel("BackupSync Pro")
        title.setFont(ThemeManager.get_font(17, bold=True))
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
        self._eject_icon_lbl.setFont(ThemeManager.get_font(18))
        banner_lay.addWidget(self._eject_icon_lbl)

        txt_col = QVBoxLayout()
        txt_col.setSpacing(2)
        self._eject_title_lbl = QLabel("Auto-Eject Pending")
        self._eject_title_lbl.setFont(ThemeManager.get_font(11, bold=True))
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
        try:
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
                # Safely normalize Windows paths
                if root_path and os.name == 'nt':
                    root_path = os.path.normpath(root_path)
                    
                card = HDDCard(uid, profile, is_conn, root_path, self)
                
                self.scroll_layout.addWidget(card)
            
            is_running = getattr(self, "_backup_running", False)
            self.backup_all_btn.setEnabled(any_connected and not is_running)
            
            # Update Tray Menu dynamically
            self._tray.update_menu(self.cfg, set(connected_dict.keys()))
        except Exception as e:
            import traceback
            print("ERROR in _refresh_status:")
            traceback.print_exc()
            if hasattr(self, "_log"):
                self._log(f"UI Error during refresh: {e}")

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
