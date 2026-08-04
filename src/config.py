"""
config.py — App configuration manager.
Loads and saves settings to config.json in the same folder as the app.
"""
import json
import os
import platform
import sys

def _get_app_dir():
    """Returns the directory where the app (or script) lives."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    # Go up one level from src/ to the project root
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_FILE = os.path.join(_get_app_dir(), "config.json")

# ──────────────────────────────────────────────
# Default config based on the current OS
# ──────────────────────────────────────────────
def _default_source():
    system = platform.system()
    if system == "Darwin":  # macOS
        return os.path.expanduser("~/Documents/Dev/ideaforworkspace/mac")
    elif system == "Linux":
        return os.path.expanduser("~/Dev")
    else:  # Windows
        return os.path.join(os.path.expanduser("~"), "Dev")

def _default_hdd_profile():
    return {
        "hdd_label": "My Portable HDD",
        "include_paths": [_default_source()],
        "dest_subfolder": "Backup_Workspace",
        "exclude_dirs": [
            "00_Scratchpad",
            "node_modules",
            ".git",
            ".pio",
            "build",
            "dist",
            "__pycache__",
        ],
        # Schedule
        "schedule_type": "none",   # "none" | "daily" | "weekly"
        "schedule_hour": 2,
        "schedule_minute": 0,
        "schedule_weekday": 0,     # 0=Mon … 6=Sun
        "ask_before_backup": True, # Dry run and confirm before manual backup
        # Auto-eject
        "auto_eject_after_backup": False,
        "auto_eject_delay_minutes": 2,  # Minutes to wait before ejecting
        "auto_eject_headless": True,    # Also eject after scheduled backups
        # History
        "last_backup_time": "",         # ISO timestamp of last successful backup
        "last_backup_files": 0,         # File count from last backup
        "last_backup_size": "",         # Size transferred
        "last_backup_duration": "",     # Duration of last backup
        # Feature Toggles
        "enable_backup": True,
        "enable_eject_mount": True,
    }

DEFAULT_CONFIG = {
    "active_hdd_id": "default",
    "theme": "dark",
    "hdds": {},
}

def load() -> dict:
    """Load config from disk. Returns defaults if file doesn't exist."""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                
                # Merge saved over defaults
                cfg = DEFAULT_CONFIG.copy()
                cfg.update(saved)
                
                # Migrate old flat config to profile-based config
                if "hdds" not in saved:
                    hdd_id = saved.get("hdd_identity_id", "default")
                    if not hdd_id: hdd_id = "default"
                    
                    profile = _default_hdd_profile()
                    for k in profile.keys():
                        if k in saved:
                            profile[k] = saved[k]
                            
                    cfg["hdds"] = {hdd_id: profile}
                    cfg["active_hdd_id"] = hdd_id
                    
                    # Clean up old keys from root level
                    for k in profile.keys():
                        cfg.pop(k, None)
                    cfg.pop("hdd_identity_id", None)
                    cfg.pop("source_path", None)

                # Ensure there's at least a default profile
                if not cfg.get("hdds"):
                    cfg["hdds"] = {"default": _default_hdd_profile()}
                    cfg["active_hdd_id"] = "default"
                    
                return cfg
        except Exception:
            pass
            
    # Fresh config
    cfg = DEFAULT_CONFIG.copy()
    cfg["hdds"] = {"default": _default_hdd_profile()}
    cfg["active_hdd_id"] = "default"
    return cfg

def save(cfg: dict):
    """Persist config to disk."""
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
