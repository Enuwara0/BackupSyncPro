"""
scheduler.py — Cross-platform scheduled backup and startup management.

  macOS   → LaunchAgent plist  (~/Library/LaunchAgents/)
  Linux   → crontab + ~/.config/autostart/*.desktop
  Windows → schtasks.exe + Startup folder shortcut
"""
import os
import platform
import subprocess
import sys
from pathlib import Path
from typing import Optional

SYSTEM = platform.system()
APP_ID = "com.backupsync.BackupSyncPro"


# ══════════════════════════════════════════════════════════════
#  Helpers
# ══════════════════════════════════════════════════════════════

def _python_exec() -> str:
    """Path to the running Python (or frozen executable)."""
    if getattr(sys, "frozen", False):
        return sys.executable
    return sys.executable


def _script_path() -> str:
    """Path to main.py (or the frozen .app)."""
    if getattr(sys, "frozen", False):
        return sys.executable
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")


# ══════════════════════════════════════════════════════════════
#  macOS LaunchAgent
# ══════════════════════════════════════════════════════════════

_LAUNCH_AGENTS_DIR = Path.home() / "Library" / "LaunchAgents"
_PLIST_PATH = _LAUNCH_AGENTS_DIR / f"{APP_ID}.plist"


def _build_plist(run_at_load: bool, hour: Optional[int], minute: Optional[int], weekday: Optional[int]) -> str:
    """
    Build a launchd plist XML string.
    weekday: 0=Sun .. 6=Sat, None = daily
    """
    calendar_interval = ""
    if hour is not None:
        items = f"            <key>Hour</key><integer>{hour}</integer>\n"
        items += f"            <key>Minute</key><integer>{minute or 0}</integer>\n"
        if weekday is not None:
            items += f"            <key>Weekday</key><integer>{weekday}</integer>\n"
        calendar_interval = f"""
    <key>StartCalendarInterval</key>
    <dict>
{items}    </dict>"""

    run_at_load_xml = "<true/>" if run_at_load else "<false/>"
    python = _python_exec()
    script = _script_path()

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>{APP_ID}</string>
    <key>ProgramArguments</key>
    <array>
        <string>{python}</string>
        <string>{script}</string>
        <string>--headless-backup</string>
    </array>
    <key>RunAtLoad</key>
    {run_at_load_xml}{calendar_interval}
    <key>StandardOutPath</key>
    <string>{Path.home()}/Library/Logs/BackupSyncPro.log</string>
    <key>StandardErrorPath</key>
    <string>{Path.home()}/Library/Logs/BackupSyncPro.log</string>
</dict>
</plist>
"""


def _launchd_load():
    subprocess.run(["launchctl", "load", "-w", str(_PLIST_PATH)],
                   capture_output=True)


def _launchd_unload():
    if _PLIST_PATH.exists():
        subprocess.run(["launchctl", "unload", "-w", str(_PLIST_PATH)],
                       capture_output=True)


# ══════════════════════════════════════════════════════════════
#  Linux cron + autostart
# ══════════════════════════════════════════════════════════════

_DESKTOP_FILE = Path.home() / ".config" / "autostart" / "BackupSyncPro.desktop"
_CRON_MARKER = f"# BackupSyncPro-{APP_ID}"


def _cron_line(hour: int, minute: int, weekday: Optional[int]) -> str:
    dow = str(weekday) if weekday is not None else "*"
    cmd = f"{_python_exec()} {_script_path()} --headless-backup"
    return f"{minute} {hour} * * {dow} {cmd} {_CRON_MARKER}"


def _get_crontab() -> str:
    result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else ""


def _set_crontab(content: str):
    proc = subprocess.Popen(["crontab", "-"], stdin=subprocess.PIPE, text=True)
    proc.communicate(content)


def _remove_cron():
    lines = [l for l in _get_crontab().splitlines() if _CRON_MARKER not in l]
    _set_crontab("\n".join(lines) + "\n")


def _add_cron(hour: int, minute: int, weekday: Optional[int]):
    _remove_cron()
    existing = _get_crontab().rstrip()
    new_line = _cron_line(hour, minute, weekday)
    _set_crontab(existing + "\n" + new_line + "\n")


# ══════════════════════════════════════════════════════════════
#  Windows Task Scheduler
# ══════════════════════════════════════════════════════════════

_WIN_TASK_NAME = "BackupSyncPro"
_WIN_DAYS = {0: "SUN", 1: "MON", 2: "TUE", 3: "WED", 4: "THU", 5: "FRI", 6: "SAT"}


def _win_create_task(run_at_logon: bool, hour: Optional[int],
                     minute: Optional[int], weekday: Optional[int]):
    # Remove existing task first
    subprocess.run(
        ["schtasks", "/Delete", "/TN", _WIN_TASK_NAME, "/F"],
        capture_output=True,
    )
    cmd = f'"{_python_exec()}" "{_script_path()}" --headless-backup'
    time_str = f"{hour:02d}:{(minute or 0):02d}"

    if run_at_logon and hour is None:
        # Startup only
        subprocess.run([
            "schtasks", "/Create", "/TN", _WIN_TASK_NAME,
            "/TR", cmd, "/SC", "ONLOGON", "/RL", "HIGHEST", "/F",
        ], capture_output=True)
    elif hour is not None:
        schedule = "WEEKLY" if weekday is not None else "DAILY"
        args = [
            "schtasks", "/Create", "/TN", _WIN_TASK_NAME,
            "/TR", cmd, "/SC", schedule,
            "/ST", time_str, "/RL", "HIGHEST", "/F",
        ]
        if weekday is not None:
            args += ["/D", _WIN_DAYS.get(weekday, "MON")]
        subprocess.run(args, capture_output=True)


# ══════════════════════════════════════════════════════════════
#  Public API
# ══════════════════════════════════════════════════════════════

def apply(run_at_startup: bool, schedule_type: str,
          hour: int, minute: int, weekday: Optional[int]):
    """
    Apply schedule + startup settings for the current OS.

    schedule_type: "none" | "daily" | "weekly"
    weekday:       0=Mon … 6=Sun  (only used when schedule_type=="weekly")
    """
    sched_hour = hour if schedule_type != "none" else None
    sched_min  = minute if schedule_type != "none" else None
    sched_dow  = weekday if schedule_type == "weekly" else None

    if SYSTEM == "Darwin":
        _LAUNCH_AGENTS_DIR.mkdir(parents=True, exist_ok=True)
        _launchd_unload()
        if run_at_startup or sched_hour is not None:
            plist = _build_plist(run_at_startup, sched_hour, sched_min, sched_dow)
            _PLIST_PATH.write_text(plist, encoding="utf-8")
            _launchd_load()
        elif _PLIST_PATH.exists():
            _PLIST_PATH.unlink()

    elif SYSTEM == "Linux":
        # Startup .desktop
        if run_at_startup:
            _DESKTOP_FILE.parent.mkdir(parents=True, exist_ok=True)
            _DESKTOP_FILE.write_text(
                f"[Desktop Entry]\nType=Application\nName=BackupSync Pro\n"
                f"Exec={_python_exec()} {_script_path()} --headless-backup\n"
                f"Hidden=false\nNoDisplay=false\nX-GNOME-Autostart-enabled=true\n",
                encoding="utf-8",
            )
        elif _DESKTOP_FILE.exists():
            _DESKTOP_FILE.unlink()

        # Cron schedule
        if sched_hour is not None:
            _add_cron(sched_hour, sched_min or 0, sched_dow)
        else:
            _remove_cron()

    else:  # Windows
        _win_create_task(run_at_startup, sched_hour, sched_min, sched_dow)


def remove_all():
    """Remove all schedules and startup entries."""
    apply(False, "none", 0, 0, None)


def is_startup_enabled() -> bool:
    """Check if startup-on-login is currently configured."""
    if SYSTEM == "Darwin":
        return _PLIST_PATH.exists()
    elif SYSTEM == "Linux":
        return _DESKTOP_FILE.exists()
    else:
        result = subprocess.run(
            ["schtasks", "/Query", "/TN", _WIN_TASK_NAME],
            capture_output=True,
        )
        return result.returncode == 0
