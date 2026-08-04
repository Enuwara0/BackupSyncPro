<div align="center">

# ⚡ BackupSync Pro

**Automated. Intelligent. Relentless.**

*A cross-platform desktop backup application built with Python & PyQt6.*

---

[![Release](https://img.shields.io/github/v/release/YOUR_USERNAME/BackupSyncPro?style=for-the-badge&logo=github&logoColor=00e5ff&color=121212&labelColor=1e1e1e)](https://github.com/YOUR_USERNAME/BackupSyncPro/releases)
[![Build](https://img.shields.io/github/actions/workflow/status/YOUR_USERNAME/BackupSyncPro/release.yml?style=for-the-badge&logo=githubactions&logoColor=00e5ff&color=121212&labelColor=1e1e1e&label=CI%2FCD)](https://github.com/YOUR_USERNAME/BackupSyncPro/actions)
[![Python](https://img.shields.io/badge/Python-3.11+-00e5ff?style=for-the-badge&logo=python&logoColor=00e5ff&color=121212&labelColor=1e1e1e)](https://python.org)
[![PyQt6](https://img.shields.io/badge/PyQt6-6.4+-00e5ff?style=for-the-badge&logo=qt&logoColor=00e5ff&color=121212&labelColor=1e1e1e)](https://pypi.org/project/PyQt6/)
[![License](https://img.shields.io/badge/License-MIT-00e5ff?style=for-the-badge&color=121212&labelColor=1e1e1e)](LICENSE)

</div>

---

## ✦ Overview

> **BackupSync Pro** is a lightweight, always-on backup daemon that runs silently in your system tray.  
> Schedule incremental backups, monitor external drives, and get instant desktop notifications — all from a sleek, dark-mode native UI.

No cloud. No subscriptions. No bloat. Just your files, always safe.

---

## 🔥 Key Features

| Feature | Description |
|---|---|
| 🛡️ **System Tray Daemon** | Runs silently in the background — Mac menu bar, Linux tray, Windows notification area |
| 🔄 **Scheduled Backups** | Cron-style scheduler with per-job configuration |
| 💾 **HDD Auto-Detection** | Monitors hot-plugged external drives and triggers auto-backup on connect |
| 🚀 **Backup Now** | One-click instant backup directly from the tray context menu |
| 📋 **Exclude Lists** | GUI folder picker to exclude directories from any backup job |
| 🌑 **Dark-First UI** | Matte black + electric cyan design — easy on the eyes, always |
| 📦 **No Install Required** | Distributed as a single self-contained binary via GitHub Releases |

---

## 🖥️ Supported Platforms

<div align="center">

| Platform | Status | Binary |
|:---:|:---:|:---:|
| 🪟 **Windows 10 / 11** | ✅ Stable | `.exe` (single file) |
| 🍎 **macOS 12+ (Arm & Intel)** | ✅ Stable | `.app` / `.dmg` |
| 🐧 **Linux (Ubuntu / Debian)** | ✅ Stable | ELF binary |

</div>

> [!NOTE]
> All three binaries are compiled automatically on every tagged release via GitHub Actions.  
> No Python installation required to run the app on any platform.

---

## 📥 Installation

### Option 1 — Pre-built Binary (Recommended)

1. Go to the [**Releases**](https://github.com/YOUR_USERNAME/BackupSyncPro/releases) page.
2. Download the binary for your platform:
   - **Windows** → `BackupSyncPro.exe`
   - **macOS** → `BackupSyncPro.dmg` or `BackupSyncPro-macOS.zip`
   - **Linux** → `BackupSyncPro` (mark executable: `chmod +x BackupSyncPro`)
3. Run it. No installer needed.

### Option 2 — Run from Source

```bash
# 1. Clone the repository
git clone https://github.com/YOUR_USERNAME/BackupSyncPro.git
cd BackupSyncPro

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate.bat     # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Launch
python main.py
```

> [!TIP]
> Requires **Python 3.11+**. On Linux, you may also need `libxcb-xinerama0` and `libgl1` for PyQt6:  
> `sudo apt-get install libxcb-xinerama0 libxcb-cursor0 libgl1`

---

## 🏗️ Project Structure

```
BackupSyncPro/
│
├── .github/
│   └── workflows/
│       └── release.yml         ← Multi-platform CI/CD (Windows · macOS · Linux)
│
├── assets/
│   ├── icon.icns               ← macOS icon
│   ├── icon.ico                ← Windows icon
│   └── icon.png                ← Linux / fallback icon
│
├── scripts/
│   └── fix_icon.py             ← Icon pre-processing utility
│
├── src/                        ← Core library package
│   ├── __init__.py
│   ├── backup_engine.py        ← Backup worker thread (rsync / shutil)
│   ├── config.py               ← Config load / save / validation
│   ├── hdd_manager.py          ← External drive detection & monitoring
│   ├── scheduler.py            ← Cron-style job scheduler
│   └── tray_icon.py            ← System tray / menu bar widget
│
├── main.py                     ← Application entry point
├── config.json                 ← User configuration (auto-generated)
└── requirements.txt            ← Python dependencies
```

---

## ⚙️ CI/CD Pipeline

Every push of a version tag (e.g. `v1.2.0`) automatically:

```bash
git tag v1.2.0
git push origin v1.2.0
```

1. 🔨 Triggers three parallel GitHub Actions runners (Windows, macOS, Linux)
2. 📦 Each runner installs dependencies and compiles a native binary via PyInstaller
3. 🚀 All three binaries are attached to a new GitHub Release automatically

> [!IMPORTANT]
> Pre-release builds are tagged automatically when the version contains `-beta` or `-rc`  
> (e.g., `v2.0.0-beta.1` → marked as **Pre-release** on GitHub).

---

## 🤝 Contributing

Pull requests are welcome. For major changes, please open an issue first to discuss what you would like to change.

---

<div align="center">

Made with ⚡ by [YOUR_USERNAME](https://github.com/YOUR_USERNAME)

*BackupSync Pro is not affiliated with any cloud backup provider.*

</div>
