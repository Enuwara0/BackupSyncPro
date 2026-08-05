"""
tray_icon.py — System Tray / Menu Bar icon for BackupSync Pro.

  macOS   → Menu Bar icon (top-right)
  Linux   → System Tray (top panel)
  Windows → Notification Area (bottom-right)

Provides:
  • Left-click or "Show Window" → opens the main window
  • "Backup Now"               → triggers a backup without opening the full window
  • "Settings"                 → opens the settings dialog
  • "Quit"                     → exits the app
  • Balloon notification       → shown when a backup finishes
"""
import os
import sys
from PyQt6.QtCore    import QSize, Qt
from PyQt6.QtGui     import QColor, QIcon, QPainter, QPixmap, QPen, QBrush, QFont
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon
from src.core import hdd_manager
from src.utils.theme import ThemeManager

def resource_path(relative_path: str) -> str:
    """
    Resolve an absolute path to a bundled resource.

    - PyInstaller (frozen): resources are extracted to sys._MEIPASS at runtime.
    - Development:          this file lives at <project_root>/src/tray_icon.py,
                            so we walk up ONE level (src/ → project root) to
                            reach the directory that contains assets/.
    """
    try:
        # PyInstaller sets this attribute when running as a frozen .exe / .app
        base_path = sys._MEIPASS  # type: ignore[attr-defined]
    except AttributeError:
        # __file__ → .../BackupSyncPro/src/tray_icon.py
        # dirname  → .../BackupSyncPro/src/utils
        # dirname  → .../BackupSyncPro/src
        # dirname  → .../BackupSyncPro          ← project root
        base_path = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_path, relative_path)


# ══════════════════════════════════════════════════════════════
#  Icon generation (drawn with QPainter — no external image needed)
# ══════════════════════════════════════════════════════════════

def _make_tray_icon(size: int = 64) -> QIcon:
    """
    Draw a simple shield-with-lock icon in purple/white.
    Looks good at all tray sizes (16×16, 22×22, 32×32).
    """
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)

    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Shield body
    shield_color = QColor("#7c6af7")
    p.setBrush(QBrush(shield_color))
    p.setPen(Qt.PenStyle.NoPen)

    # Simple rounded rectangle as shield shape
    margin = size * 0.08
    w = size - 2 * margin
    h = size - 2 * margin
    radius = size * 0.22
    p.drawRoundedRect(int(margin), int(margin), int(w), int(h), radius, radius)

    # Lock icon (white)
    p.setPen(QPen(QColor("white"), max(1, size // 16)))
    p.setBrush(QBrush(QColor("white")))

    # Lock body
    lx = size * 0.35
    ly = size * 0.45
    lw = size * 0.30
    lh = size * 0.28
    p.drawRoundedRect(int(lx), int(ly), int(lw), int(lh), 3, 3)

    # Lock shackle (arc)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor("white"), max(1, size // 14)))
    sx = size * 0.37
    sy = size * 0.25
    sw = size * 0.26
    sh = size * 0.26
    p.drawArc(int(sx), int(sy), int(sw), int(sh), 0, 180 * 16)

    p.end()


    icon = QIcon()
    for s in (16, 22, 32, 48, 64):
        icon.addPixmap(pix.scaled(s, s, Qt.AspectRatioMode.KeepAspectRatio,
                                  Qt.TransformationMode.SmoothTransformation))
    return icon



# ══════════════════════════════════════════════════════════════
#  TrayIcon class
# ══════════════════════════════════════════════════════════════

class TrayIcon(QSystemTrayIcon):
    """
    System tray icon. The caller must pass callbacks:
      on_show_window   — show / raise the main window
      on_backup_hdd    — (hdd_id) trigger backup for a drive
      on_open_settings — (hdd_id) open settings for a drive
      on_eject_hdd     — (hdd_id) eject a drive
      on_mount_hdd     — (hdd_id) mount a drive
      on_quit          — exit the app
    """

    def __init__(self, on_show_window, on_backup_hdd,
                 on_open_settings, on_eject_hdd, on_mount_hdd, on_quit, parent=None):
        super().__init__(parent)

        self._on_show     = on_show_window
        self._on_backup   = on_backup_hdd
        self._on_settings = on_open_settings
        self._on_eject    = on_eject_hdd
        self._on_mount    = on_mount_hdd
        self._on_quit     = on_quit
        
        self.menu = QMenu()
        self.menu.setStyleSheet("""
            QMenu {
                background-color: #121212;
                border: 1px solid #2a2a2a;
                border-radius: 6px;
                padding: 2px 0px;
                color: #f3f4f6;
                font-size: 13px;
            }
            QMenu::item {
                padding: 4px 24px 4px 16px;
                background-color: transparent;
                color: #f3f4f6;
            }
            QMenu::item:selected {
                background-color: #8b5cf6;
                color: #ffffff;
            }
            QMenu::item:disabled {
                color: #6b7280;
            }
            QMenu::separator {
                height: 1px;
                background-color: #2a2a2a;
                margin: 4px 0px;
            }
        """)
        self.setContextMenu(self.menu)

        icon_path = resource_path("assets/icon.png")

        if os.path.exists(icon_path):
            self.setIcon(QIcon(icon_path))
        else:
            print(f"[TrayIcon] Warning: Native icon not found at '{icon_path}'. Using fallback shield icon.")
            self.setIcon(_make_tray_icon())
            
        self.setToolTip("BackupSync Pro")

        # Initial blank menu
        self.update_menu({}, set())

        # Left-click activates show
        self.activated.connect(self._on_activated)

    def update_menu(self, cfg: dict, connected_uids: set):
        self.menu.clear()
        
        show_action = self.menu.addAction("BackupSync Pro")
        show_action.setFont(ThemeManager.get_font(13, bold=True))
        show_action.triggered.connect(self._on_show)
        
        self.menu.addSeparator()
        
        hdds = cfg.get("hdds", {})
        if not hdds:
            no_hdd = self.menu.addAction("No Drives Registered")
            no_hdd.setEnabled(False)
        else:
            for uid, profile in hdds.items():
                is_conn = uid in connected_uids
                # Create sub-menu for this HDD
                status_dot = "●" if is_conn else "○"
                label = f"{status_dot}  {profile.get('hdd_label', 'Unknown HDD')}"
                
                sub = self.menu.addMenu(label)
                
                # We need to capture the current uid in the lambda
                def make_backup_cb(u=uid): return lambda: self._on_backup(u)
                def make_eject_cb(u=uid): return lambda: self._on_eject(u)
                def make_mount_cb(u=uid): return lambda: self._on_mount(u)
                def make_settings_cb(u=uid): return lambda: self._on_settings(u)
                
                # Quick Backup
                if profile.get("enable_backup", True):
                    act_backup = sub.addAction("▶ Quick Backup")
                    act_backup.setEnabled(is_conn)
                    act_backup.triggered.connect(make_backup_cb())
                
                # Eject / Mount
                if profile.get("enable_eject_mount", True):
                    if is_conn:
                        act_eject = sub.addAction("⏏︎ Safe Eject")
                        act_eject.triggered.connect(make_eject_cb())
                    else:
                        act_mount = sub.addAction("⏷ Mount")
                        # Check if physically connected but unmounted
                        dev = hdd_manager.find_device_by_uuid(uid)
                        if not dev:
                            act_mount.setEnabled(False)
                        act_mount.triggered.connect(make_mount_cb())
                        
                sub.addSeparator()
                
                # Settings
                act_settings = sub.addAction("⚙︎ Settings…")
                act_settings.triggered.connect(make_settings_cb())

        self.menu.addSeparator()
        
        quit_action = self.menu.addAction("Quit")
        quit_action.triggered.connect(self._on_quit)

    def _on_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            self._on_show()

    def notify(self, title: str, message: str, is_error: bool = False):
        icon_type = (QSystemTrayIcon.MessageIcon.Critical if is_error
                     else QSystemTrayIcon.MessageIcon.Information)
        self.showMessage(title, message, icon_type, 4000)

    def set_backup_running(self, running: bool):
        self.setToolTip("BackupSync Pro — backing up…" if running
                        else "BackupSync Pro")