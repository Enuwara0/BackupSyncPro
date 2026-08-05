import re

with open("main_backup.py", "r") as f:
    code = f.read()

# Extract ConfirmationDialog
m = re.search(r'class ConfirmationDialog\(QDialog\):.*?class SettingsDialog\(QDialog\):', code, re.DOTALL)
confirm_dlg = m.group(0).replace('class SettingsDialog(QDialog):', '').strip()

# Extract SettingsDialog
m = re.search(r'class SettingsDialog\(QDialog\):.*?#  Main Window', code, re.DOTALL)
settings_dlg = m.group(0).replace('#  Main Window', '').strip()

# Create dialogs.py
with open("src/ui/dialogs.py", "w") as f:
    f.write('''import os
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

''' + confirm_dlg + '\n\n' + settings_dlg + '\n')

# Extract MainWindow
m = re.search(r'class MainWindow\(QMainWindow\):.*?(?=# ══════════════════════════════════════════════════════════════\n#  Headless)', code, re.DOTALL)
main_window = m.group(0).strip()

# Extract headless_backup
m = re.search(r'def headless_backup\(\):.*?# ══════════════════════════════════════════════════════════════\n#  Entry point', code, re.DOTALL)
headless = m.group(0).replace('# ══════════════════════════════════════════════════════════════\n#  Entry point', '').strip()

with open("src/ui/main_window.py", "w") as f:
    f.write('''import os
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

''' + main_window + '\n\n' + headless + '\n')
