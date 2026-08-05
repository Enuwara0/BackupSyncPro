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

        else:  # Windows — drive letter is device identifier
            try:
                return str(Path(root_path).drive) or root_path.rstrip("\\/")
            except Exception:
                return root_path.rstrip("\\/")

    except Exception as e:
        print(f"[hdd_manager] Critical failure in get_device_node: {e}")

    return None


def eject_hdd(root_path: str) -> Tuple[bool, str, Optional[str]]:
    """
    Safely unmount/eject the HDD at `root_path`.
    Returns (success: bool, message: str, device_node: Optional[str]).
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
            target_device = device if (device and device.startswith("/dev/")) else None

            # Attempt 1: udisksctl unmount
            if target_device:
                try:
                    result = subprocess.run(
                        ["udisksctl", "unmount", "-b", target_device],
                        capture_output=True, text=True, timeout=15
                    )
                    if result.returncode == 0:
                        return True, "HDD unmounted. Safe to unplug, or click Mount to reconnect.", target_device
                except Exception:
                    pass

            # Attempt 2: umount command fallback
            try:
                result = subprocess.run(
                    ["umount", root_path],
                    capture_output=True, text=True, timeout=15
                )
                if result.returncode == 0:
                    return True, "HDD unmounted. Safe to unplug, or click Mount to reconnect.", target_device
                else:
                    return False, result.stderr.strip() or "umount failed.", None
            except Exception as exc:
                return False, f"Unmount failed: {exc}", None

        else:  # Windows
            drive_letter = str(Path(root_path).drive) if root_path else root_path.rstrip("\\/")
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
    """
    try:
        if SYSTEM == "Darwin":
            if not device_node:
                return False, "No device node available to mount.", None
            result = subprocess.run(
                ["diskutil", "mount", device_node],
                capture_output=True, text=True, timeout=15
            )
            if result.returncode == 0:
                mount_path = None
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
            if not device_node:
                return False, "No device node available to mount.", None

            # Strategy 1: udisksctl mount
            try:
                result = subprocess.run(
                    ["udisksctl", "mount", "-b", device_node],
                    capture_output=True, text=True, timeout=15
                )
                if result.returncode == 0:
                    mount_path = None
                    out = result.stdout.strip()
                    if " at " in out:
                        mount_path = out.split(" at ")[-1].strip().rstrip(".")
                    return True, f"HDD mounted at {mount_path or 'unknown path'}.", mount_path
            except Exception:
                pass

            # Strategy 2: mount fallback
            try:
                result = subprocess.run(
                    ["mount", device_node],
                    capture_output=True, text=True, timeout=15
                )
                if result.returncode == 0:
                    find_res = subprocess.run(
                        ["findmnt", "-n", "-o", "TARGET", device_node],
                        capture_output=True, text=True, timeout=5
                    )
                    mp = find_res.stdout.strip() if find_res.returncode == 0 else None
                    return True, f"HDD mounted at {mp or 'unknown path'}.", mp
                else:
                    err = result.stderr.strip() or "mount failed."
                    return False, err, None
            except Exception as exc:
                return False, f"Mount failed: {exc}", None

        else:  # Windows
            return False, "On Windows, replug the drive and click 'Scan HDD' to reconnect.", None

    except subprocess.TimeoutExpired:
        return False, "Mount timed out. Try replugging the drive.", None
    except Exception as exc:
        return False, f"Mount failed: {exc}", None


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
