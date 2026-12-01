"""Read-only local telemetry with explicit measurement scope and sample ages."""

import copy
import ctypes
import json
import os
from pathlib import Path
import platform
import re
import resource
import shutil
import stat
import subprocess
import threading
import time

from .store import timestamp


def workspace_root(application_root, runtime_dir):
    root = Path(application_root).resolve()
    metadata = Path(runtime_dir) / "instance.json"
    if metadata.is_file() and not metadata.is_symlink():
        try:
            declared = json.loads(metadata.read_text(encoding="utf-8")).get("project_root")
            if isinstance(declared, str) and Path(declared).is_absolute() and Path(declared).is_dir():
                return Path(declared).resolve()
        except (OSError, ValueError, AttributeError):
            pass
    return root


DIRECTORY_SCOPE = (
    "Allocated file and directory blocks beneath the project root, with hard links counted once. "
    "Includes hidden files, dependencies, build outputs and local research data. "
    "Excludes symbolic links, nested filesystems and special files. Logical bytes count regular file lengths."
)


def scan_directory_usage(path, max_entries=100000, max_seconds=2.0):
    """Bounded metadata-only traversal using directory descriptors and no-follow opens."""
    started = time.monotonic()
    result = {"path": str(path), "scope": DIRECTORY_SCOPE, "allocated_bytes": 0, "logical_bytes": 0,
              "observed_at": None, "status": "ready", "scanned_entries": 0,
              "excluded_paths": [], "excluded_count": 0, "limitations": []}
    stack = []
    seen = set()
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        root_fd = os.open(path, flags)
        try:
            root_stat = os.fstat(root_fd)
            root_entries = os.scandir(root_fd)
        except Exception:
            os.close(root_fd)
            raise
        stack.append((root_fd, root_entries, ""))
        seen.add((root_stat.st_dev, root_stat.st_ino))
        result["allocated_bytes"] += root_stat.st_blocks * 512
        while stack:
            if result["scanned_entries"] >= max_entries or time.monotonic() - started >= max_seconds:
                result["status"] = "partial"
                result["limitations"].append("Scan budget reached; byte counts are a measured lower bound.")
                break
            directory_fd, entries, relative = stack[-1]
            try:
                entry = next(entries)
            except StopIteration:
                entries.close()
                os.close(directory_fd)
                stack.pop()
                continue
            name = relative + "/" + entry.name if relative else entry.name
            result["scanned_entries"] += 1
            try:
                details = entry.stat(follow_symlinks=False)
                identity = (details.st_dev, details.st_ino)
                if identity in seen:
                    continue
                seen.add(identity)
                if details.st_dev != root_stat.st_dev or not (stat.S_ISREG(details.st_mode) or stat.S_ISDIR(details.st_mode)):
                    result["excluded_count"] += 1
                    if len(result["excluded_paths"]) < 20:
                        result["excluded_paths"].append(name)
                    continue
                if stat.S_ISDIR(details.st_mode):
                    if len(stack) >= 128:
                        result["status"] = "partial"
                        result["limitations"].append("Directory depth budget reached; byte counts are a measured lower bound.")
                        break
                    child_fd = os.open(entry.name, flags, dir_fd=directory_fd)
                    try:
                        opened = os.fstat(child_fd)
                        if (opened.st_dev, opened.st_ino) != identity:
                            raise OSError("Directory changed during measurement")
                        children = os.scandir(child_fd)
                    except Exception:
                        os.close(child_fd)
                        raise
                    stack.append((child_fd, children, name))
                else:
                    result["logical_bytes"] += details.st_size
                result["allocated_bytes"] += details.st_blocks * 512
            except OSError:
                result["status"] = "partial"
                if "Some entries were unavailable; byte counts are a measured lower bound." not in result["limitations"]:
                    result["limitations"].append("Some entries were unavailable; byte counts are a measured lower bound.")
    except (OSError, AttributeError):
        result.update(status="unavailable", allocated_bytes=None, logical_bytes=None)
        result["limitations"].append("Repository allocated disk usage is unavailable.")
    finally:
        for directory_fd, entries, relative in reversed(stack):
            entries.close()
            os.close(directory_fd)
    result["observed_at"] = timestamp()
    result["scan_duration_seconds"] = round(time.monotonic() - started, 3)
    return result


class DirectoryUsageMonitor:
    """Serve the latest measured size while one bounded background scan refreshes it."""

    def __init__(self, path, refresh_seconds=60):
        self.path = Path(path)
        self.refresh_seconds = refresh_seconds
        self.lock = threading.Lock()
        self.worker = None
        self.cached = None
        self.last_scan = 0

    def _refresh(self):
        result = scan_directory_usage(self.path)
        with self.lock:
            self.cached = result
            self.last_scan = time.monotonic()

    def sample(self):
        with self.lock:
            if (self.worker is None or not self.worker.is_alive()) and (self.cached is None or time.monotonic() - self.last_scan >= self.refresh_seconds):
                self.worker = threading.Thread(target=self._refresh, name="repository-disk-usage", daemon=True)
                self.worker.start()
            result = copy.deepcopy(self.cached) if self.cached is not None else {
                "path": str(self.path), "scope": DIRECTORY_SCOPE, "allocated_bytes": None, "logical_bytes": None,
                "observed_at": None, "status": "scanning", "scanned_entries": 0,
                "excluded_paths": [], "excluded_count": 0, "limitations": [],
            }
            result["scan_in_progress"] = self.worker is not None and self.worker.is_alive()
            return result


def filesystem_usage(path):
    result = {"path": str(path), "scope": "Filesystem containing the project root; free bytes are available to this user.",
              "total_bytes": None, "used_bytes": None, "free_bytes": None,
              "observed_at": timestamp(), "limitations": []}
    try:
        usage = shutil.disk_usage(path)
        result.update(total_bytes=usage.total, used_bytes=usage.used, free_bytes=usage.free)
    except OSError:
        result["limitations"].append("Filesystem disk capacity is unavailable.")
    return result


def command_output(arguments):
    result = subprocess.run(arguments, capture_output=True, text=True, timeout=2, check=False)
    if result.returncode:
        raise OSError("Local measurement command failed")
    return result.stdout


class LocalResourceMonitor:
    def __init__(self, application_root=None, runtime_dir=None):
        self.lock = threading.Lock()
        self.previous = None
        self.cached = None
        self.last_sample = 0
        self.mach = None
        self.host_port = None
        application_root = Path(application_root or Path(__file__).resolve().parent.parent)
        self.project_root = workspace_root(application_root, runtime_dir or application_root / "local")
        self.directory_usage = DirectoryUsageMonitor(self.project_root)
        if platform.system() == "Darwin":
            try:
                self.mach = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
                self.mach.mach_host_self.restype = ctypes.c_uint
                self.mach.host_statistics.argtypes = [ctypes.c_uint, ctypes.c_int,
                                                      ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_uint)]
                self.host_port = self.mach.mach_host_self()
            except (OSError, AttributeError):
                self.mach = None

    def _cpu_ticks(self):
        if self.mach is not None:
            ticks = (ctypes.c_int * 4)()
            count = ctypes.c_uint(4)
            if self.mach.host_statistics(self.host_port, 3, ticks, ctypes.byref(count)) == 0:
                return [value & 0xffffffff for value in ticks], 2
        if platform.system() == "Linux":
            with open("/proc/stat", encoding="utf-8") as source:
                values = [int(value) for value in source.readline().split()[1:9]]
            return values, 3
        return None, None

    @staticmethod
    def _memory():
        if platform.system() == "Darwin":
            total = int(command_output(["/usr/sbin/sysctl", "-n", "hw.memsize"]).strip())
            output = command_output(["/usr/bin/vm_stat"])
            page = re.search(r"page size of (\d+) bytes", output)
            if page is None:
                raise OSError("Virtual memory page size is unavailable")
            counts = {label.strip(): int(value) for label, value in re.findall(r"^([^:\n]+):\s*(\d+)\.", output, re.MULTILINE)}
            used_pages = sum(counts.get(label, 0) for label in
                             ("Pages active", "Pages wired down", "Pages occupied by compressor"))
            return total, used_pages * int(page.group(1)), "Active, wired and compressed pages from vm_stat"
        if platform.system() == "Linux":
            with open("/proc/meminfo", encoding="utf-8") as source:
                values = {key: int(value) * 1024 for key, value in re.findall(r"^(\w+):\s+(\d+)", source.read(), re.MULTILINE)}
            total = values["MemTotal"]
            return total, total - values.get("MemAvailable", values.get("MemFree", 0)), "Total minus available physical memory"
        raise OSError("Physical memory measurement is unavailable on this platform")

    @staticmethod
    def _resident_memory():
        return int(command_output(["/bin/ps", "-o", "rss=", "-p", str(os.getpid())]).strip()) * 1024

    def sample(self):
        with self.lock:
            now = time.monotonic()
            if self.cached is not None and now - self.last_sample < 2:
                result = copy.deepcopy(self.cached)
                result["repository"] = self.directory_usage.sample()
                return result
            usage = resource.getrusage(resource.RUSAGE_SELF)
            process_cpu = usage.ru_utime + usage.ru_stime
            ticks, idle_index = self._cpu_ticks()
            host_percent = process_percent = None
            interval = None
            if self.previous is not None:
                previous_time, previous_cpu, previous_ticks = self.previous
                interval = now - previous_time
                process_percent = round(max(0, process_cpu - previous_cpu) / interval * 100, 2)
                if ticks and previous_ticks and len(ticks) == len(previous_ticks):
                    deltas = [(current - prior) % 2**32 for current, prior in zip(ticks, previous_ticks)]
                    total = sum(deltas)
                    if total:
                        idle = deltas[idle_index] + (deltas[4] if idle_index == 3 and len(deltas) > 4 else 0)
                        host_percent = round(100 * (total - idle) / total, 2)
            machine = {"name": platform.node(), "platform": platform.system(), "cpu_count": os.cpu_count(),
                       "cpu_percent": host_percent, "memory_total_bytes": None, "memory_used_bytes": None,
                       "cpu_scope": "All logical CPUs, sampled between observations", "limitations": []}
            try:
                total, used, scope = self._memory()
                machine.update(memory_total_bytes=total, memory_used_bytes=used, memory_scope=scope)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                machine["limitations"].append(str(error))
            server = {"pid": os.getpid(), "cpu_percent": process_percent, "memory_rss_bytes": None,
                      "cpu_scope": "Dashboard Python process; 100% is one logical CPU",
                      "memory_scope": "Current resident memory of the dashboard Python process"}
            try:
                server["memory_rss_bytes"] = self._resident_memory()
            except (OSError, ValueError, subprocess.SubprocessError):
                server["memory_scope"] = "Current resident memory is unavailable"
            if host_percent is None:
                machine["limitations"].append("CPU usage requires two successful local observations")
            result = {"observed_at": timestamp(), "sample_interval_seconds": interval, "machine": machine,
                      "dashboard": server,
                      "browser": {"available": False, "cpu_percent": None, "memory_bytes": None,
                                  "reason": "The local server cannot attribute shared browser processes to this dashboard tab"},
                      "scope": "This Mac and the dashboard server process. Remote resources require agent observations."}
            machine["disk"] = filesystem_usage(self.project_root)
            result["repository"] = self.directory_usage.sample()
            self.previous = (now, process_cpu, ticks)
            self.last_sample = now
            self.cached = result
            return copy.deepcopy(result)
