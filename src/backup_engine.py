"""
backup_engine.py — Runs the actual file-copy in a background QThread.

Uses OS-native tools for maximum performance:
  - macOS / Linux  →  rsync  (incremental, only copies changed files)
  - Windows        →  robocopy (built-in Windows mirroring tool)

Supports a 'dry_run' mode to collect a list of files that will be modified,
and checks for OS-level permissions (like Mac Full Disk Access).
"""
from __future__ import annotations

import os
import platform
import subprocess
import sys

from PyQt6.QtCore import QThread, pyqtSignal


class BackupWorker(QThread):
    """Background thread that runs the backup or dry-run."""

    # Signals — connected to UI slots
    log              = pyqtSignal(str)   # one line of text to append to the log
    progress         = pyqtSignal(int)   # 0-100 (best-effort estimate)
    finished         = pyqtSignal(bool)  # True = success, False = error
    dry_run_finished = pyqtSignal(list, str) # list of changed files, error message

    def __init__(self, sources: list[str], dest: str, excludes: list[str], dry_run: bool = False):
        super().__init__()
        self.sources  = sources
        self.dest     = dest
        self.excludes = excludes
        self.dry_run  = dry_run

    # ─────────────────────────────────────────
    def run(self):
        # 1. OS Permission Check
        for src in self.sources:
            try:
                if not os.access(src, os.R_OK):
                    raise PermissionError("Access Denied")
                if os.path.isdir(src):
                    os.listdir(src)
            except Exception as exc:
                if self.dry_run:
                    err = (f"Permission Denied: Cannot read the source '{src}'.\n\n"
                           "On Mac: Go to System Settings > Privacy & Security > Full Disk Access "
                           "and grant permission to your Terminal or BackupSync Pro.")
                    self.dry_run_finished.emit([], err)
                else:
                    self.log.emit(f"❌ Permission Error accessing source: {exc}")
                    self.finished.emit(False)
                return

        # 2. Run Backup or Dry Run
        all_changed_files = []
        try:
            os.makedirs(self.dest, exist_ok=True)
            system = platform.system()

            for src in self.sources:
                if system == "Windows":
                    changed = self._run_robocopy(src)
                else:
                    changed = self._run_rsync(src)
                if self.dry_run and changed:
                    all_changed_files.extend(changed)

            if self.dry_run:
                self.dry_run_finished.emit(all_changed_files, "")
            else:
                self.progress.emit(100)
                self.finished.emit(True)

        except Exception as exc:
            if self.dry_run:
                self.dry_run_finished.emit([], f"Error during dry run: {exc}")
            else:
                self.log.emit(f"❌ Error: {exc}")
                self.finished.emit(False)

    # ─────────────────────────────────────────
    def _run_rsync(self, src: str) -> list[str]:
        """Mac / Linux — rsync incremental copy."""
        # Ensure source ends with / if it's a directory, so rsync copies contents
        if os.path.isdir(src):
            src_path = src.rstrip("/") + "/"
            dest_path = os.path.join(self.dest, os.path.basename(src.rstrip("/")))
            os.makedirs(dest_path, exist_ok=True)
        else:
            src_path = src
            dest_path = self.dest

        cmd = ["rsync", "-avh", "--no-whole-file"]
        if self.dry_run:
            cmd += ["--dry-run", "-i"]  # -i itemizes changes
        else:
            cmd.append("--progress")

        for ex in self.excludes:
            cmd += ["--exclude", ex]
        cmd += [src_path, dest_path]

        if not self.dry_run:
            self.log.emit(f"▶ rsync  {src}  →  {dest_path}")
            
        return self._stream_subprocess(cmd)

    # ─────────────────────────────────────────
    def _run_robocopy(self, src: str) -> list[str]:
        """Windows — robocopy multi-threaded copy."""
        if os.path.isdir(src):
            dest_path = os.path.join(self.dest, os.path.basename(src.rstrip("\\/")))
            os.makedirs(dest_path, exist_ok=True)
            cmd = ["robocopy", src, dest_path, "/E"]
        else:
            # robocopy for a single file requires syntax: robocopy source_dir dest_dir filename
            dest_path = self.dest
            src_dir = os.path.dirname(src)
            filename = os.path.basename(src)
            cmd = ["robocopy", src_dir, dest_path, filename]

        cmd.extend([
            "/XO",       # exclude older
            "/MT:8",     # 8 parallel threads
            "/NP",       # no progress percentage
        ])

        if self.dry_run:
            cmd.extend(["/L", "/NJH", "/NJS"]) # List only, No headers, No summary

        for ex in self.excludes:
            cmd += ["/XD", ex]

        if not self.dry_run:
            self.log.emit(f"▶ robocopy  {src}  →  {dest_path}")
            
        return self._stream_subprocess(cmd)

    # ─────────────────────────────────────────
    def _stream_subprocess(self, cmd: list[str]) -> list[str]:
        """Run `cmd`, parse output for dry-run or stream to log."""
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        
        changed_files = []
        transferred = 0

        for line in proc.stdout:
            line = line.rstrip()
            if not line:
                continue

            if self.dry_run:
                # Parse dry-run output to collect files
                if platform.system() != "Windows":
                    # rsync -i parsing (format: >f+++++++++ filename.txt)
                    if len(line) > 11 and line[11] == ' ' and line[0] in ('>', '<', 'c', '*'):
                        changed_files.append(line[12:])
                else:
                    # robocopy with /NJH /NJS just outputs the files/folders being copied
                    cleaned = line.strip()
                    if cleaned and not cleaned.startswith("-"):
                        changed_files.append(cleaned)
            else:
                self.log.emit(line)
                if "/" in line or "\\" in line:
                    transferred += 1
                    self.progress.emit(min(98, transferred % 99))

        proc.wait()

        if not self.dry_run and proc.returncode not in (0, 1):
            raise RuntimeError(f"Backup command exited with code {proc.returncode}")
            
        return changed_files
