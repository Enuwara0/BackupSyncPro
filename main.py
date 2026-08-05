import sys
from PyQt6.QtWidgets import QApplication

from src.utils import config
from src.utils.theme import ThemeManager
from src.ui.main_window import MainWindow, headless_backup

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
    theme_name = cfg.get("theme", "dark")
    ThemeManager.apply_theme(app, theme_name)
    
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec())

if __name__ == "__main__":
    main()