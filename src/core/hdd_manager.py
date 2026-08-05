"""
hdd_manager.py — Detects and verifies the correct portable HDD.

Strategy: The HDD is identified by a hidden file `.backup_identity.json`
placed at its root during first-time setup. This file contains a UUID
that is also stored in config.json. On every run, the app checks that:
  1. The UUID on the HDD matches the one in config.
  2. The destination subfolder exists (or can be created).

This is OS-agnostic — works on Mac, Linux, Windows.
"""
from __future__ import annotations

import json
import os
import platform
import subprocess
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple


IDENTITY_FILENAME = ".backup_identity.json"
SYSTEM = platform.system()


def _normalize_path(p: str) -> str:
    """Normalize a path string to use the OS-correct separator and resolve it."""
    return str(Path(p).resolve()) if p else ""


def _get_candidate_roots() -> List[str]:
    """Return all currently mounted removable-drive root paths using psutil."""
    roots = []
    try:
        import psutil
        for part in psutil.disk_partitions(all=False):
            if not part.mountpoint:
                continue

            if SYSTEM == "Windows":
                # Only include drives flagged as removable by the OS
                if "removable" in part.opts.lower():
                    # Use str(Path()) to normalize Windows backslashes
                    roots.append(str(Path(part.mountpoint)))
            else:
                mp = part.mountpoint
                # Skip system mounts
                system_mounts = {"/", "/boot", "/home", "/System/Volumes/Data"}
                if mp in system_mounts or mp.startswith("/private"):
                    continue
                if SYSTEM == "Darwin" and mp == "/Volumes/Macintosh HD":
                    continue
                roots.append(str(Path(mp)))
    except Exception as e:
        print(f"[hdd_manager] Error scanning partitions: {e}")

    return roots


def get_native_uuid(root_path: str) -> Optional[str]:
    """
    Get the hardware/native Volume UUID or Serial Number of a drive.
    This requires zero write access to the drive.
    """
    try:
        if SYSTEM == "Darwin":
            import plistlib
            result = subprocess.run(["diskutil", "info", "-plist", root_path], capture_output=True, text=True)
            if result.returncode == 0:
                try:
                    plist = plistlib.loads(result.stdout.encode('utf-8'))
                    return plist.get("VolumeUUID") or plist.get("DeviceIdentifier")
                except Exception:
                    pass
        elif SYSTEM == "Windows":
            # Extract drive letter carefully, e.g., "D:\" -> "D:"
            drive_letter = root_path.strip("\\/")[:2]
            
            # Using 'vol' command which is built into cmd.exe and very robust
            # Output looks like: "Volume Serial Number is 1E4D-8A99"
            result = subprocess.run(["cmd", "/c", "vol", drive_letter], capture_output=True, text=True)
            if result.returncode == 0:
                for line in result.stdout.splitlines():
                    if "Serial Number is" in line:
                        return line.split("is")[-1].strip()
                        
            # Fallback to wmic just in case
            result = subprocess.run(["wmic", "logicaldisk", "where", f'name="{drive_letter}"', "get", "VolumeSerialNumber"], capture_output=True, text=True)
            if result.returncode == 0:
                lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
                if len(lines) > 1:
                    return lines[1]
                    
        elif SYSTEM == "Linux":
            dev_node = get_device_node(root_path)
            if dev_node:
                # lsblk is highly reliable on Linux
                result = subprocess.run(["lsblk", "-no", "UUID", dev_node], capture_output=True, text=True)
                if result.returncode == 0 and result.stdout.strip():
                    return result.stdout.strip()
    except Exception:
        pass
    return None


def get_all_connected_hdds() -> List[Tuple[str, str]]:
    """
    Scan all removable drives. Return a list of (root_path, native_uuid).
    """
    connected = []
    for root in _get_candidate_roots():
        try:
            uid = get_native_uuid(root)
            if uid:
                connected.append((root, uid))
        except Exception as e:
            print(f"[hdd_manager] Error scanning drive {root}: {e}")
    return connected


def initialise_hdd(root_path: str, label: str) -> Optional[Dict]:
    """
    Return the identity dict containing the drive's Native UUID.
    (No files are written to the HDD anymore, fixing Read-Only NTFS issues)
    """
    uid = get_native_uuid(root_path)
    if not uid:
        return None
        
    return {
        "id": uid,
        "label": label,
    }


_device_cache = {}
_device_cache_time = 0

def find_device_by_uuid(target_uuid: str) -> Optional[str]:
    """
    Scan the system for a physically connected but unmounted drive with the given UUID.
    Returns the device node (e.g. /dev/disk4s1) if found, else None.
    Uses a 5-second cache to avoid hanging the UI on multiple calls.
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
                import json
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
            print(f"Error finding device by UUID: {e}")
        
        _device_cache_time = current_time

    return _device_cache.get(target_uuid)

# ══════════════════════════════════════════════════════════════
#  HDD Eject & Mount
# ══════════════════════════════════════════════════════════════

def get_device_node(root_path: str) -> Optional[str]:
    """
    Return the underlying block device for a mounted volume.
    e.g. '/Volumes/MyDrive' → '/dev/disk4s1'  (macOS)
         '/media/user/drive' → '/dev/sdb1'     (Linux)
    Returns None if it cannot be determined.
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
                # Fallback to lsblk
                result = subprocess.run(["lsblk", "-no", "NAME,MOUNTPOINT"], capture_output=True, text=True, timeout=10)
                if result.returncode == 0:
                    for line in result.stdout.splitlines():
                        parts = line.split()
                        if len(parts) >= 2 and parts[1] == root_path:
                            return f"/dev/{parts[0]}"
            except Exception as e:
                print(f"[hdd_manager] lsblk fallback failed: {e}")

        else:  # Windows — drive letter is the "device"
            return root_path.rstrip("\\/")

    except Exception as e:
        print(f"[hdd_manager] Critical failure in get_device_node: {e}")
        
    return None


def eject_hdd(root_path: str) -> Tuple[bool, str, Optional[str]]:
    """
    Safely unmount the HDD at `root_path`.
    Returns (success: bool, message: str, device_node: Optional[str]).
    device_node is needed to remount later.

    - macOS  : diskutil unmount <volume>  (soft unmount — remountable)
    - Linux  : udisksctl unmount (no power-off so we can remount)
    - Windows: PowerShell Eject verb
    """
    device = get_device_node(root_path)

    try:
        if SYSTEM == "Darwin":
            result = subprocess.run(
                ["diskutil", "unmount", root_path],
                capture_output=True, text=True, timeout=15
            )
            if result.returncode == 0:
                return True, "HDD unmounted. Safe to unplug, or click Mount to reconnect.", device
            else:
                return False, result.stderr.strip() or "diskutil unmount failed.", None

        elif SYSTEM == "Linux":
            if not device:
                return False, "Could not find device for mount point.", None
            result = subprocess.run(
                ["udisksctl", "unmount", "-b", device],
                capture_output=True, text=True, timeout=15
            )
            if result.returncode == 0:
                return True, "HDD unmounted. Safe to unplug, or click Mount to reconnect.", device
            else:
                return False, result.stderr.strip() or "udisksctl unmount failed.", None

        else:  # Windows
            drive_letter = root_path.rstrip("\\/")
            ps_script = (
                f"$shell = New-Object -ComObject Shell.Application; "
                f"$folder = $shell.Namespace(17).ParseName('{drive_letter}'); "
                f"if ($folder) {{ $folder.InvokeVerb('Eject') }}"
            )
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                capture_output=True, text=True, timeout=15
            )
            return True, "Eject signal sent. To reconnect, replug the drive and click Scan.", drive_letter

    except subprocess.TimeoutExpired:
        return False, "Unmount timed out. Try ejecting manually.", None
    except Exception as exc:
        return False, f"Unmount failed: {exc}", None


def mount_hdd(device_node: str) -> Tuple[bool, str, Optional[str]]:
    """
    Remount a previously unmounted HDD by its device node.
    Returns (success: bool, message: str, mount_path: Optional[str]).
    mount_path is the new filesystem path where the drive is mounted.

    - macOS  : diskutil mount <device_node>  (e.g. /dev/disk4s1)
    - Linux  : udisksctl mount -b <device>
    - Windows: Drive reconnects automatically after replug; show guidance.
    """
    try:
        if SYSTEM == "Darwin":
            result = subprocess.run(
                ["diskutil", "mount", device_node],
                capture_output=True, text=True, timeout=15
            )
            if result.returncode == 0:
                # Parse mount point from output like:
                # "Volume MyDrive on disk4s1 mounted"
                # or use diskutil info to get the mount point
                mount_path = None
                out = result.stdout.strip()
                # Try to parse "Volume X on Y mounted at Z"
                if " mounted" in out:
                    # Fallback: query diskutil for the new mount point
                    info_result = subprocess.run(
                        ["diskutil", "info", "-plist", device_node],
                        capture_output=True, text=True, timeout=10
                    )
                    if info_result.returncode == 0:
                        import plistlib
                        info = plistlib.loads(info_result.stdout.encode())
                        mount_path = info.get("MountPoint") or None
                return True, f"HDD mounted at {mount_path or 'unknown path'}.", mount_path
            else:
                err = result.stderr.strip() or result.stdout.strip() or "diskutil mount failed."
                return False, err, None

        elif SYSTEM == "Linux":
            result = subprocess.run(
                ["udisksctl", "mount", "-b", device_node],
                capture_output=True, text=True, timeout=15
            )
            if result.returncode == 0:
                # udisksctl output: "Mounted /dev/sdb1 at /media/user/drive"
                mount_path = None
                out = result.stdout.strip()
                if " at " in out:
                    mount_path = out.split(" at ")[-1].strip().rstrip(".")
                return True, f"HDD mounted at {mount_path or 'unknown path'}.", mount_path
            else:
                err = result.stderr.strip() or "udisksctl mount failed."
                return False, err, None

        else:  # Windows
            return False, "On Windows, replug the drive and click 'Scan HDD' to reconnect.", None

    except subprocess.TimeoutExpired:
        return False, "Mount timed out. Try replugging the drive.", None
    except Exception as exc:
        return False, f"Mount failed: {exc}", None


# ══════════════════════════════════════════════════════════════
#  Filesystem / Partition Type Detection
# ══════════════════════════════════════════════════════════════

def get_filesystem_type(root_path: str) -> str:
    """
    Return the filesystem type (e.g. "NTFS", "exFAT", "APFS", "ext4") of the
    volume mounted at `root_path`.

    Strategy (cross-platform, no third-party deps required):
      - macOS  : `diskutil info -plist <path>`  → FilesystemType key
      - Linux  : `findmnt -no FSTYPE <path>`
      - Windows: `wmic logicaldisk where name="<drive>:" get FileSystem`
      - Fallback: psutil.disk_partitions() scan (if psutil is installed)

    Returns "Unknown" if detection fails.
    """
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
                    info.get("FilesystemType")           # e.g. "apfs", "exfat"
                    or info.get("FileSystemPersonality")  # fallback key
                    or info.get("Content")                # e.g. "Apple_APFS"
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

        else:  # Windows
            drive_letter = root_path.rstrip("\\/")[:2]  # e.g. "D:"
            result = subprocess.run(
                [
                    "wmic", "logicaldisk",
                    "where", f'name="{drive_letter}"',
                    "get", "FileSystem",
                ],
                capture_output=True, text=True, timeout=10,
            )
            if result.returncode == 0:
                lines = [l.strip() for l in result.stdout.splitlines() if l.strip()]
                # lines[0] == "FileSystem", lines[1] == "NTFS" / "FAT32" / etc.
                if len(lines) > 1:
                    return lines[1].upper()

    except Exception:
        pass

    # ── Universal fallback: psutil (optional, but usually installed) ──────────
    try:
        import psutil
        for part in psutil.disk_partitions(all=True):
            if os.path.normcase(os.path.normpath(part.mountpoint)) == \
               os.path.normcase(os.path.normpath(root_path)):
                if part.fstype:
                    return part.fstype.upper()
    except Exception:
        pass

    return "Unknown"
