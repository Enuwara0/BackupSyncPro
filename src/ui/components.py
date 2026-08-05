import os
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
        self.icon_lbl.setFont(ThemeManager.get_font(24))
        self.icon_lbl.setStyleSheet("color: #7a8294;")
        layout.addWidget(self.icon_lbl, 0, 0)
        
        title = QLabel(profile.get("hdd_label", "Unknown HDD"))
        title.setFont(ThemeManager.get_font(13, bold=True))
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
        fm = QFontMetrics(ThemeManager.get_font(10))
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
        
        # ── Activity Status Badge ──
        init_status = "Active" if is_connected else "Spun Down"
        init_color = "#10B981" if is_connected else "#94A3B8"
        self.status_lbl = QLabel(f"Status: {init_status}")
        self.status_lbl.setStyleSheet(f"color: {init_color}; font-size: 10px; font-weight: bold;")
        layout.addWidget(self.status_lbl, 4, 0, 1, 3)

        # ── Row 5: Progress & Buttons ──
        bot_layout = QHBoxLayout()
        prog_bar = QProgressBar()
        prog_bar.setValue(pct)
        prog_bar.setTextVisible(False)
        prog_bar.setFixedHeight(4)
        pct_lbl = QLabel(f"{pct}%")
        pct_lbl.setFont(ThemeManager.get_font(10, bold=True))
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
        
        self.btn_spindown = QPushButton(qta.icon('fa5s.moon', color='#A0A0A0', color_active='#00FFFF'), "")
        self.btn_spindown.setObjectName("chip")
        self.btn_spindown.setFixedSize(24, 24)
        self.btn_spindown.setToolTip("Spin Down Now (Safe Unplug)")
        self.btn_spindown.setEnabled(is_connected)
        self.btn_spindown.clicked.connect(lambda: self.mw.spindown_hdd_by_id(self.hdd_id, self.root_path))
        bot_layout.addWidget(self.btn_spindown)
            
        layout.addLayout(bot_layout, 5, 0, 1, 3)
        
        if not is_connected:
            self.set_disconnected_state()

    def set_activity_status(self, hdd_id_or_path: str, status_text: str, color_hex: str = "#10B981"):
        """Dynamically update the drive activity status text and badge color."""
        if hasattr(self, "status_lbl"):
            self.status_lbl.setText(f"Status: {status_text}")
            self.status_lbl.setStyleSheet(f"color: {color_hex}; font-size: 10px; font-weight: bold;")

    def set_disconnected_state(self):
        """Visually update the card to a Disconnected state."""
        self.icon_lbl.setStyleSheet("color: #333333;")
        self.btn_backup.hide()
        if hasattr(self, "btn_spindown"):
            self.btn_spindown.hide()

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
