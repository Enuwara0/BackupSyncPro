"""
hdd_manager.py — Detects and verifies portable HDDs across macOS, Windows, and Linux.

Strategy:
  • Scans mounted volumes using psutil + OS-specific tools.
  • Hardware Volume UUID / Serial Number is extracted natively without writing to drive.
  • Robust error handling ensures polling threads never crash even if a drive fails.
"""
from __future__ import annotations

import json
import os
import platform
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

IDENTITY_FILENAME = ".backup_identity.json"
SYSTEM = platform.system()


def _normalize_path(p: str) -> str:
    """Normalize a path string to use the OS-correct separator and resolve it."""
    try:
        return str(Path(p).resolve()) if p else ""
    except Exception:
        return str(p) if p else ""


def _get_candidate_roots() -> List[str]:
    """
    Return all currently mounted candidate removable/external drive root paths using psutil.
    Safely filters out OS system partitions across Windows, Linux, and macOS.
    """
    roots = []
    try:
        import psutil
        system_drive = os.getenv("SystemDrive", "C:").upper() if SYSTEM == "Windows" else ""

        for part in psutil.disk_partitions(all=False):
            mount = part.mountpoint
            if not mount:
                continue

            try:
                p = Path(mount)
                mount_str = str(p)
            except Exception:
                mount_str = str(mount)

            if SYSTEM == "Windows":
                # Exclude cdrom drives
                opts = getattr(part, "opts", "").lower()
                if "cdrom" in opts:
                    continue

                # Compare drive letter (e.g. C:) with system drive
                try:
                    drive_letter = p.drive.upper() if p.drive else mount_str[:2].upper()
                except Exception:
                    drive_letter = mount_str[:2].upper()

                if drive_letter and drive_letter == system_drive:
                    continue

                # Format Windows root path safely (e.g., "D:\")
                formatted = mount_str if mount_str.endswith("\\") else mount_str + "\\"
                roots.append(formatted)

            elif SYSTEM == "Linux":
                # Exclude core system mount points
                system_prefixes = (
                    "/proc", "/sys", "/dev", "/snap", "/var", "/tmp",
                    "/usr", "/etc", "/boot", "/root", "/run/user"
                )
                if mount_str in ("/", "/boot", "/home") or mount_str.startswith(system_prefixes):
                    continue

                # Accept /media/..., /run/media/..., /mnt/... or any non-system mount point
                roots.append(mount_str)

            elif SYSTEM == "Darwin":
                system_mounts = {"/", "/boot", "/home", "/System/Volumes/Data", "/Volumes/Macintosh HD"}
                if mount_str in system_mounts or mount_str.startswith("/private"):
                    continue
                if mount_str.startswith("/Volumes/"):
                    roots.append(mount_str)

            else:
                roots.append(mount_str)

    except Exception as e:
        print(f"[hdd_manager] Error scanning partitions: {e}")

    # Preserve order while removing duplicates
    unique_roots = []
    for r in roots:
        if r not in unique_roots:
            unique_roots.append(r)

    return unique_roots


def get_native_uuid(root_path: str) -> Optional[str]:
    """
    Get the hardware/native Volume UUID or Serial Number of a drive.
    Wrapped in strict try-except to guarantee background thread stability.
    """
    if not root_path:
        return None

    try:
        if SYSTEM == "Darwin":
            try:
                import plistlib
                result = subprocess.run(
                    ["diskutil", "info", "-plist", root_path],
                    capture_output=True, text=True, timeout=5
                )
                if result.returncode == 0:
                    plist = plistlib.loads(result.stdout.encode('utf-8'))
                    return plist.get("VolumeUUID") or plist.get("DeviceIdentifier")
            except Exception:
                pass

        elif SYSTEM == "Windows":
            try:
                drive_letter = str(Path(root_path).drive) or root_path.strip("\\/")[:2]
            except Exception:
                drive_letter = root_path.strip("\\/")[:2]

            if not drive_letter:
                return None

            # Fallback 1: Win32 API via ctypes (fastest direct OS call)
            try:
                import ctypes
                volume_serial = ctypes.c_ulong()
                root_dir = drive_letter + "\\" if not drive_letter.endswith("\\") else drive_letter
                res = ctypes.windll.kernel32.GetVolumeInformationW(
                    ctypes.c_wchar_p(root_dir),
                    None, 0,
                    ctypes.byref(volume_serial),
                    None, None, None, 0
                )
                if res != 0 and volume_serial.value != 0:
                    val = f"{volume_serial.value:08X}"
                    return f"{val[:4]}-{val[4:]}"
            except Exception:
                pass

            # Fallback 2: 'vol' command built into cmd.exe
            try:
                result = subprocess.run(
                    ["cmd", "/c", "vol", drive_letter],
                    capture_output=True, text=True, timeout=5
                )
                if result.returncode == 0:
                    for line in result.stdout.splitlines():
                        if "Serial Number is" in line:
                            return line.split("is")[-1].strip()
            except Exception:
                pass

            # Fallback 3: WMIC logicaldisk query
            try:
                result = subprocess.run(
                    ["wmic", "logicaldisk", "where", f'name="{drive_letter}"', "get", "VolumeSerialNumber"],
                    capture_output=True, text=True, timeout=5
                )
                if result.returncode == 0:
                    lines = [l.strip() for l in result.stdout.splitlines() if l.strip()]
                    if len(lines) > 1 and lines[1]:
                        return lines[1]
            except Exception:
                pass

            # Fallback 4: PowerShell Get-Volume query
            try:
                clean_letter = drive_letter.rstrip(":")
                ps_cmd = f"(Get-Volume -DriveLetter {clean_letter}).SerialNumber"
                result = subprocess.run(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
                    capture_output=True, text=True, timeout=5
                )
                if result.returncode == 0 and result.stdout.strip():
                    return result.stdout.strip()
            except Exception:
                pass

        elif SYSTEM == "Linux":
            # Strategy 1: lsblk with root_path
            try:
                result = subprocess.run(
                    ["lsblk", "-no", "UUID", root_path],
                    capture_output=True, text=True, timeout=5
                )
                if result.returncode == 0 and result.stdout.strip():
                    return result.stdout.strip().splitlines()[0]
            except Exception:
                pass

            dev_node = get_device_node(root_path)
            if dev_node:
                # Strategy 2: lsblk with dev_node
                try:
                    result = subprocess.run(
                        ["lsblk", "-no", "UUID", dev_node],
                        capture_output=True, text=True, timeout=5
                    )
                    if result.returncode == 0 and result.stdout.strip():
                        return result.stdout.strip().splitlines()[0]
                except Exception:
                    pass

                # Strategy 3: blkid
                try:
                    result = subprocess.run(
                        ["blkid", "-s", "UUID", "-o", "value", dev_node],
                        capture_output=True, text=True, timeout=5
                    )
                    if result.returncode == 0 and result.stdout.strip():
                        return result.stdout.strip()
                except Exception:
                    pass

                # Strategy 4: udevadm
                try:
                    result = subprocess.run(
                        ["udevadm", "info", "-q", "property", "-n", dev_node],
                        capture_output=True, text=True, timeout=5
                    )
                    if result.returncode == 0:
                        for line in result.stdout.splitlines():
                            if line.startswith("ID_FS_UUID="):
                                return line.split("=", 1)[1].strip()
                except Exception:
                    pass

            # Strategy 5: findmnt
            try:
                result = subprocess.run(
                    ["findmnt", "-n", "-o", "UUID", root_path],
                    capture_output=True, text=True, timeout=5
                )
                if result.returncode == 0 and result.stdout.strip():
                    return result.stdout.strip()
            except Exception:
                pass

    except Exception as e:
        print(f"[hdd_manager] Error getting native UUID for {root_path}: {e}")

    return None


def get_all_connected_hdds() -> List[Tuple[str, str]]:
    """
    Scan all removable drives. Return a list of (root_path, native_uuid).
    Guaranteed not to break or raise exceptions in background threads.
    """
    connected = []
    try:
        for root in _get_candidate_roots():
            try:
                uid = get_native_uuid(root)
                if uid:
                    connected.append((root, uid))
            except Exception as e:
                print(f"[hdd_manager] Error scanning drive {root}: {e}")
    except Exception as e:
        print(f"[hdd_manager] Critical failure scanning drives: {e}")

    return connected


def scan_for_hdd(target_uuid: str) -> Optional[str]:
    """Return the root path of the connected HDD matching target_uuid, or None."""
    if not target_uuid:
        return None
    try:
        for root, uid in get_all_connected_hdds():
            if uid == target_uuid:
                return root
    except Exception:
        pass
    return None


def read_hdd_identity(root_path: str) -> Optional[Dict]:
    """Read native UUID for root_path and return identity dict."""
    try:
        uid = get_native_uuid(root_path)
        if uid:
            return {"id": uid, "label": Path(root_path).name or root_path}
    except Exception:
        pass
    return None


def initialise_hdd(root_path: str, label: str) -> Optional[Dict]:
    """
    Return the identity dict containing the drive's Native UUID.
    (No files written to HDD — read-only NTFS safe)
    """
    try:
        uid = get_native_uuid(root_path)
        if not uid:
            return None
        return {
            "id": uid,
            "label": label,
        }
    except Exception:
        return None


_device_cache: Dict[str, str] = {}
_device_cache_time = 0.0


def find_device_by_uuid(target_uuid: str) -> Optional[str]:
    """
    Scan system for a physically connected drive with given UUID.
    Returns device node (e.g. /dev/disk4s1) if found, else None.
    Uses a 5-second cache to prevent UI hangs.
    """
    global _device_cache, _device_cache_time
    import time

    current_time = time.time()
    if current_time - _device_cache_time > 5:
        _device_cache = {}
        try:
            if SYSTEM == "Darwin":
                import plistlib
                result = subprocess.run(["diskutil", "list", "-plist"], capture_output=True, timeout=10)
                if result.returncode == 0:
                    data = plistlib.loads(result.stdout)
                    for disk in data.get("AllDisksAndPartitions", []):
                        for part in disk.get("Partitions", []):
                            vol_uuid = part.get("VolumeUUID")
                            dev = part.get("DeviceIdentifier")
                            if vol_uuid and dev:
                                _device_cache[vol_uuid] = f"/dev/{dev}"
            elif SYSTEM == "Linux":
                result = subprocess.run(["lsblk", "-o", "NAME,UUID", "-J"], capture_output=True, timeout=10)
                if result.returncode == 0:
                    data = json.loads(result.stdout)
                    for bd in data.get("blockdevices", []):
                        for part in bd.get("children", []):
                            vol_uuid = part.get("uuid")
                            name = part.get("name")
                            if vol_uuid and name:
                                _device_cache[vol_uuid] = f"/dev/{name}"
        except Exception as e:
            print(f"[hdd_manager] Error finding device by UUID: {e}")

        _device_cache_time = current_time

    return _device_cache.get(target_uuid)


def get_device_node(root_path: str) -> Optional[str]:
    """
    Return the underlying block device for a mounted volume.
    e.g. '/Volumes/MyDrive' → '/dev/disk4s1' (macOS)
         '/media/user/drive' → '/dev/sdb1' (Linux)
         'D:\' → 'D:' (Windows)
    """
    try:
        if SYSTEM == "Darwin":
            try:
                result = subprocess.run(
                    ["diskutil", "info", "-plist", root_path],
                    capture_output=True, text=True, timeout=10
                )
                if result.returncode == 0:
                    import plistlib
                    info = plistlib.loads(result.stdout.encode())
                    return info.get("DeviceNode")
            except Exception as e:
                print(f"[hdd_manager] diskutil failed: {e}")

        elif SYSTEM == "Linux":
            try:
                result = subprocess.run(
                    ["findmnt", "-n", "-o", "SOURCE", root_path],
                    capture_output=True, text=True, timeout=10
                )
                if result.returncode == 0 and result.stdout.strip():
                    return result.stdout.strip()
            except Exception as e:
                print(f"[hdd_manager] findmnt failed: {e}")

            try:
                result = subprocess.run(["lsblk", "-no", "NAME,MOUNTPOINT"], capture_output=True, text=True, timeout=10)
                if result.returncode == 0:
                    for line in result.stdout.splitlines():
                        parts = line.split()
                        if len(parts) >= 2 and parts[1] == root_path:
                            dev = parts[0]
                            return dev if dev.startswith("/dev/") else f"/dev/{dev}"
            except Exception as e:
                print(f"[hdd_manager] lsblk fallback failed: {e}")

        else:  # Windows — drive letter & Volume GUID pair
            try:
                drive_letter = str(Path(root_path).drive) if root_path else root_path.rstrip("\\/")
                if drive_letter and not drive_letter.endswith(":"):
                    drive_letter = drive_letter.rstrip("\\/") + ":"
                vol_guid = _get_win_volume_guid(drive_letter)
                return f"{drive_letter}|{vol_guid}" if (drive_letter and vol_guid) else drive_letter
            except Exception:
                return root_path.rstrip("\\/")

    except Exception as e:
        print(f"[hdd_manager] Critical failure in get_device_node: {e}")

    return None


def _get_win_volume_guid(drive_letter: str) -> Optional[str]:
    """Get Windows Volume GUID (e.g. \\?\\Volume{12345678-1234-1234-1234-123456789abc}\\) for a drive letter."""
    if not drive_letter:
        return None
    try:
        drive = drive_letter.rstrip("\\/")
        if not drive.endswith(":"):
            drive = drive + ":"
        drive_slash = drive + "\\"

        # Method 1: Win32 API GetVolumeNameForVolumeMountPointW
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.kernel32.GetVolumeNameForVolumeMountPointW(drive_slash, buf, 260):
                return buf.value
        except Exception:
            pass

        # Method 2: mountvol command output
        try:
            res = subprocess.run(["mountvol", drive_slash, "/L"], capture_output=True, text=True, timeout=5)
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
        except Exception:
            pass

        # Method 3: PowerShell Get-Volume
        try:
            clean_letter = drive.rstrip(":")
            ps_cmd = f"(Get-Volume -DriveLetter {clean_letter}).UniqueId"
            res = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd], capture_output=True, text=True, timeout=5)
            if res.returncode == 0 and res.stdout.strip():
                guid = res.stdout.strip()
                if not guid.endswith("\\"):
                    guid += "\\"
                return guid
        except Exception:
            pass
    except Exception:
        pass

    return None


def _run_diskpart_script(script_content: str) -> Tuple[bool, str]:
    """
    Execute a diskpart script file safely on Windows.
    Handles WinError 740 (Elevation Required) by attempting elevated execution via PowerShell RunAs.
    Returns (success: bool, output_or_error_msg: str).
    """
    import tempfile
    script_file = ""
    try:
        with tempfile.NamedTemporaryFile("w", delete=False, suffix=".txt") as tf:
            tf.write(script_content)
            script_file = tf.name

        # Direct execution attempt
        try:
            res = subprocess.run(
                ["diskpart", "/s", script_file],
                capture_output=True, text=True, timeout=15
            )
            if res.returncode == 0:
                return True, res.stdout
            if "Access is denied" not in res.stdout and "Access is denied" not in res.stderr:
                return False, res.stderr.strip() or res.stdout.strip() or "diskpart execution failed."
        except OSError as oe:
            if getattr(oe, 'winerror', 0) != 740 and "elevation" not in str(oe).lower():
                return False, f"diskpart error: {oe}"

        # UAC Elevation Fallback: Run diskpart elevated using PowerShell Start-Process -Verb RunAs
        try:
            ps_cmd = f"Start-Process diskpart -ArgumentList '/s \"{script_file}\"' -Verb RunAs -Wait"
            res = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
                capture_output=True, text=True, timeout=30
            )
            if res.returncode == 0:
                return True, "Elevated diskpart executed successfully."
            else:
                return False, "Administrator elevation prompt was declined or failed."
        except Exception as pe:
            return False, f"Elevated execution failed: {pe}"

    except Exception as exc:
        return False, f"diskpart script execution failed: {exc}"
    finally:
        if script_file and os.path.exists(script_file):
            try:
                os.remove(script_file)
            except Exception:
                pass


import time
import psutil
from PyQt6.QtCore import QThread, pyqtSignal


def spindown_hdd(root_path: str) -> Tuple[bool, str]:
    """
    Spin down / unmount the HDD at `root_path` so it enters low-power sleep mode.
    Returns (success: bool, message: str).
    """
    if not root_path:
        return False, "No drive path specified for spin down."

    device = get_device_node(root_path)

    try:
        if SYSTEM == "Darwin":
            result = subprocess.run(
                ["diskutil", "unmount", root_path],
                capture_output=True, text=True, timeout=15
            )
            if result.returncode == 0:
                return True, f"HDD at {root_path} unmounted safely (APM spin down active)."
            else:
                return False, result.stderr.strip() or "diskutil unmount failed."

        elif SYSTEM == "Linux":
            target_device = device if (device and device.startswith("/dev/")) else None

            if target_device:
                try:
                    result = subprocess.run(
                        ["udisksctl", "unmount", "-b", target_device],
                        capture_output=True, text=True, timeout=15
                    )
                    if result.returncode == 0:
                        return True, f"HDD at {root_path} unmounted safely."
                except Exception:
                    pass

            try:
                result = subprocess.run(
                    ["umount", root_path],
                    capture_output=True, text=True, timeout=15
                )
                if result.returncode == 0:
                    return True, f"HDD at {root_path} unmounted safely."
                else:
                    return False, result.stderr.strip() or "umount failed."
            except Exception as exc:
                return False, f"Unmount failed: {exc}"

        else:  # Windows
            try:
                drive_letter = str(Path(root_path).drive) if root_path else root_path.rstrip("\\/")
            except Exception:
                drive_letter = root_path.rstrip("\\/")

            if drive_letter and not drive_letter.endswith(":"):
                drive_letter = drive_letter.rstrip("\\/") + ":"
            drive_slash = drive_letter + "\\" if drive_letter else root_path

            # Attempt 1: mountvol drive /P (Dismount volume & flush cache without UAC)
            try:
                res = subprocess.run(["mountvol", drive_slash, "/P"], capture_output=True, text=True, timeout=10)
                if res.returncode == 0 and not os.path.exists(drive_slash):
                    return True, f"HDD ({drive_letter}) unmounted and cache flushed. Safe to unplug."
            except Exception:
                pass

            # Attempt 2: mountvol drive /D (Dismount volume & remove drive letter)
            try:
                res = subprocess.run(["mountvol", drive_slash, "/D"], capture_output=True, text=True, timeout=10)
                if res.returncode == 0 and not os.path.exists(drive_slash):
                    return True, f"HDD ({drive_letter}) unmounted and cache flushed. Safe to unplug."
            except Exception:
                pass

            if not os.path.exists(drive_slash):
                return True, f"HDD ({drive_letter}) unmounted safely."

            return False, f"Spin down failed: Drive {drive_letter} is still mounted or files are in use."

    except subprocess.TimeoutExpired:
        return False, "Spin down timed out."
    except Exception as exc:
        return False, f"Spin down failed: {exc}"


class StorageActivityMonitor(QThread):
    """
    Background thread that monitors per-disk I/O activity using psutil.
    Emits status_changed(hdd_id, status_label, color_hex).
    """
    status_changed = pyqtSignal(str, str, str)  # (hdd_id_or_path, status_text, color)

    def __init__(self, root_path: str, hdd_id: str = "", check_interval_sec: int = 4, parent=None):
        super().__init__(parent)
        self.root_path = root_path
        self.hdd_id = hdd_id or root_path
        self.check_interval_sec = check_interval_sec
        self._running = True
        self._spun_down = False
        self._idle_seconds = 0

    def mark_spun_down(self):
        """Mark the drive as manually spun down."""
        self._spun_down = True
        self.status_changed.emit(self.hdd_id, "Spun Down (Safe to unplug)", "#94A3B8")

    def mark_active(self):
        """Reset spun down status."""
        self._spun_down = False
        self._idle_seconds = 0
        self.status_changed.emit(self.hdd_id, "Active", "#10B981")

    def stop(self):
        """Stop thread execution cleanly."""
        self._running = False
        self.wait()

    def run(self):
        last_bytes = self._get_io_bytes()

        while self._running:
            time.sleep(self.check_interval_sec)
            if not self._running:
                break

            if self._spun_down:
                continue

            if not os.path.exists(self.root_path):
                self.status_changed.emit(self.hdd_id, "Disconnected", "#EF4444")
                continue

            current_bytes = self._get_io_bytes()
            if current_bytes is not None and last_bytes is not None:
                diff = current_bytes - last_bytes
                last_bytes = current_bytes

                if diff > 0:
                    self._idle_seconds = 0
                    self.status_changed.emit(self.hdd_id, "Active", "#10B981")
                else:
                    self._idle_seconds += self.check_interval_sec
                    idle_mins = self._idle_seconds // 60
                    if idle_mins >= 1:
                        idle_str = f"Idle ({idle_mins} min)"
                    else:
                        idle_str = "Idle"
                    self.status_changed.emit(self.hdd_id, idle_str, "#F59E0B")
            else:
                self.status_changed.emit(self.hdd_id, "Idle", "#F59E0B")

    def _get_io_bytes(self) -> Optional[int]:
        try:
            counters = psutil.disk_io_counters(perdisk=True)
            if not counters:
                return None

            clean_path = os.path.abspath(self.root_path).upper()
            for disk_key, c in counters.items():
                dk_upper = disk_key.upper()
                if dk_upper in clean_path or clean_path.startswith(dk_upper):
                    return c.read_bytes + c.write_bytes

            tot = psutil.disk_io_counters(perdisk=False)
            return (tot.read_bytes + tot.write_bytes) if tot else None
        except Exception:
            return None


def get_filesystem_type(root_path: str) -> str:
    """
    Return the filesystem type (e.g. "NTFS", "exFAT", "APFS", "ext4") of the volume at root_path.
    Returns "Unknown" if detection fails.
    """
    if not root_path:
        return "Unknown"

    try:
        if SYSTEM == "Darwin":
            import plistlib
            result = subprocess.run(
                ["diskutil", "info", "-plist", root_path],
                capture_output=True, text=True, timeout=10,
            )
            if result.returncode == 0:
                info = plistlib.loads(result.stdout.encode("utf-8"))
                fs = (
                    info.get("FilesystemType")
                    or info.get("FileSystemPersonality")
                    or info.get("Content")
                )
                if fs:
                    return fs.upper()

        elif SYSTEM == "Linux":
            result = subprocess.run(
                ["findmnt", "-no", "FSTYPE", root_path],
                capture_output=True, text=True, timeout=10,
            )
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.strip().upper()

        elif SYSTEM == "Windows":
            drive_letter = str(Path(root_path).drive) or root_path.strip("\\/")[:2]
            result = subprocess.run(
                ["wmic", "logicaldisk", "where", f'name="{drive_letter}"', "get", "FileSystem"],
                capture_output=True, text=True, timeout=10,
            )
            if result.returncode == 0:
                lines = [l.strip() for l in result.stdout.splitlines() if l.strip()]
                if len(lines) > 1 and lines[1]:
                    return lines[1].upper()

    except Exception:
        pass

    # Universal fallback: psutil
    try:
        import psutil
        norm_target = os.path.normcase(os.path.normpath(root_path))
        for part in psutil.disk_partitions(all=True):
            if os.path.normcase(os.path.normpath(part.mountpoint)) == norm_target:
                if part.fstype:
                    return part.fstype.upper()
    except Exception:
        pass

    return "Unknown"
