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
    
    # Fix Windows DirectWrite raster font errors by setting a modern global font & font substitutions
    from PyQt6.QtGui import QFont
    if sys.platform == "win32":
        font = QFont("Segoe UI", 9)
        QFont.insertSubstitution("MS Sans Serif", "Segoe UI")
        QFont.insertSubstitution("MS Shell Dlg", "Segoe UI")
        QFont.insertSubstitution("MS Shell Dlg 2", "Segoe UI")
        QFont.insertSubstitution("System", "Segoe UI")
    elif sys.platform == "darwin":
        font = QFont(".AppleSystemUIFont", 13)
    else:  # Linux
        font = QFont("Roboto", 10)
        font.setFamilies(["Roboto", "Ubuntu", "DejaVu Sans", "sans-serif"])
    app.setFont(font)
    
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