import re

with open("main_backup.py", "r") as f:
    code = f.read()

# Extract ToggleSwitch
m = re.search(r'class ToggleSwitch\(QCheckBox\):.*?#  Exclude Chip Widget', code, re.DOTALL)
toggle = m.group(0).replace('#  Exclude Chip Widget', '').strip()

# Extract PathChipArea
m = re.search(r'class PathChipArea\(QWidget\):.*?#  QFlowLayout', code, re.DOTALL)
path_chip = m.group(0).replace('#  QFlowLayout', '').strip()

# Extract QFlowLayout
m = re.search(r'class QFlowLayout\(QLayout\):.*?#  Confirmation Dialog', code, re.DOTALL)
flow_layout = m.group(0).replace('#  Confirmation Dialog', '').strip()

# Extract HDDCard
m = re.search(r'class HDDCard\(QFrame\):.*?class ConfirmationDialog\(QDialog\):', code, re.DOTALL)
hdd_card = m.group(0).replace('class ConfirmationDialog(QDialog):', '').strip()

# Create components.py
with open("src/ui/components.py", "w") as f:
    f.write('''import os
import shutil
import datetime
import qtawesome as qta
from typing import Optional, TYPE_CHECKING

from PyQt6.QtCore import Qt, QSize, QRect, QPoint, QTimer
from PyQt6.QtGui import QColor, QPainter, QFont, QFontMetrics, QAction
from PyQt6.QtWidgets import (
    QWidget, QCheckBox, QLayout, QLayoutItem, QPushButton, 
    QFrame, QLabel, QMenu, QToolButton, QHBoxLayout, QVBoxLayout, QGridLayout,
    QProgressBar, QMessageBox, QFileDialog, QLineEdit
)

from src.utils import config
from src.utils.theme import ThemeManager
from src.core import hdd_manager

if TYPE_CHECKING:
    from src.ui.main_window import MainWindow

''' + toggle + '\n\n' + path_chip + '\n\n' + flow_layout + '\n\n' + hdd_card + '\n')
