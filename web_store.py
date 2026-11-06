"""Disk-backed uploads, jobs, and cancellation for the local studio."""
from __future__ import annotations

import json
import os
from pathlib import Path
import queue
import re
import signal
import subprocess
import sys
import threading
import time
import uuid

from config import ROOT

ID_PATTERN = r"[a-f0-9]{32}"
TERMINAL = {"completed", "failed", "cancelled", "interrupted"}


def valid_id(value: str) -> str:
    if not re.fullmatch(ID_PATTERN, value):
        raise ValueError("Mã tệp hoặc bản dựng không hợp lệ.")
    return value


def read_json(path: Path) -> dict:
    # A Windows scanner can briefly hold the state file during atomic replace.
    for attempt in range(8):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except PermissionError:
            if attempt == 7:
                raise
            time.sleep(.025 * (attempt + 1))


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    # Windows antivirus/readers can briefly hold a file handle during polling.
    for attempt in range(8):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 7:
                temporary.unlink(missing_ok=True)
                raise
            time.sleep(.025 * (attempt + 1))


def clean_name(value: str) -> str:
    value = value.replace("\\", "/").rsplit("/", 1)[-1]
    value = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", value).strip(" .")
    return value[:180] or "untitled"


def read_progress(path: Path) -> dict:
    if not path.is_file():
        return {}
    with path.open("rb") as source:
        source.seek(max(0, path.stat().st_size - 8192))
        text = source.read().decode("utf-8", errors="replace")
    result = {}
    for line in text.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            result[key] = value
    return result


class ChildProcessGroup:
    """Windows closes this handle even if the server console is closed abruptly.

    KILL_ON_JOB_CLOSE then stops the owned workers and their FFmpeg children.
    Other applications and unrelated render processes are never included.
    """

    def __init__(self):
        self.handle = None
        if os.name != "nt":
            return
        import ctypes
        from ctypes import wintypes

        class BasicLimits(ctypes.Structure):
            _fields_ = [("process_time", ctypes.c_longlong), ("job_time", ctypes.c_longlong),
                        ("flags", wintypes.DWORD), ("min_working_set", ctypes.c_size_t),
                        ("max_working_set", ctypes.c_size_t), ("active_processes", wintypes.DWORD),
                        ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD),
                        ("scheduling", wintypes.DWORD)]

        class IoCounters(ctypes.Structure):
            _fields_ = [(name, ctypes.c_ulonglong) for name in
                        ("reads", "writes", "other", "read_bytes", "write_bytes", "other_bytes")]

        class ExtendedLimits(ctypes.Structure):
            _fields_ = [("basic", BasicLimits), ("io", IoCounters),
                        ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
                        ("peak_process_memory", ctypes.c_size_t), ("peak_job_memory", ctypes.c_size_t)]

        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        self.kernel.CreateJobObjectW.restype = wintypes.HANDLE
        self.kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        self.kernel.SetInformationJobObject.restype = wintypes.BOOL
        self.kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self.kernel.AssignProcessToJobObject.restype = wintypes.BOOL
        self.kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self.kernel.CloseHandle.restype = wintypes.BOOL
        self.handle = self.kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = ExtendedLimits()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.kernel.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            error = ctypes.WinError(ctypes.get_last_error())
            self.close()
            raise error

    def add(self, process: subprocess.Popen) -> None:
        if self.handle and not self.kernel.AssignProcessToJobObject(self.handle, int(process._handle)):
            import ctypes
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self) -> None:
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None

    def terminate(self) -> None:
        if not self.handle:
            return
        import ctypes
        from ctypes import wintypes
        self.kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        self.kernel.TerminateJobObject.restype = wintypes.BOOL
        if not self.kernel.TerminateJobObject(self.handle, 1):
            raise ctypes.WinError(ctypes.get_last_error())
        # Termination is asynchronous; wait for descendants to release files.
        class Accounting(ctypes.Structure):
            _fields_ = [(name, ctypes.c_longlong) for name in ('user', 'kernel', 'period_user', 'period_kernel')]
            _fields_ += [(name, wintypes.DWORD) for name in ('faults', 'total', 'active', 'terminated')]
        self.kernel.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                          wintypes.DWORD, ctypes.c_void_p]
        self.kernel.QueryInformationJobObject.restype = wintypes.BOOL
        deadline = time.monotonic() + 5
        while True:
            counts = Accounting()
            if not self.kernel.QueryInformationJobObject(self.handle, 1, ctypes.byref(counts),
                                                         ctypes.sizeof(counts), None):
                raise ctypes.WinError(ctypes.get_last_error())
            if not counts.active:
                return
            if time.monotonic() >= deadline:
                raise TimeoutError('Render processes did not stop')
            time.sleep(.01)


class StudioStore:
    def __init__(self, data: Path):
        self.data = data.resolve()
        self.uploads = self.data / "uploads"
        self.jobs = self.data / "jobs"
        self.previews = self.data / "previews"
        self.subjects = self.data / "subjects"
        for path in (self.uploads, self.jobs, self.previews, self.subjects):
            path.mkdir(parents=True, exist_ok=True)

    def upload(self, upload_id: str, kind: str | None = None) -> dict:
        path = self.uploads / (valid_id(upload_id) + ".json")
        if not path.is_file():
            raise ValueError("Tệp đã tải lên không còn tồn tại. Vui lòng chọn lại tệp.")
        metadata = read_json(path)
        if kind and metadata["kind"] != kind:
            raise ValueError("Loại tệp không phù hợp.")
        return metadata

    def upload_path(self, upload_id: str, kind: str | None = None) -> Path:
        metadata = self.upload(upload_id, kind)
        path = (self.uploads / metadata["stored"]).resolve()
        if path.parent != self.uploads or not path.is_file():
            raise ValueError("Không tìm thấy dữ liệu tệp đã tải lên.")
        return path

    def public_upload(self, upload_id: str) -> dict:
        metadata = self.upload(upload_id)
        return {**{key: value for key, value in metadata.items() if key != "stored"},
                "url": f"/api/uploads/{upload_id}/file"}

    def job_dir(self, job_id: str) -> Path:
        path = self.jobs / valid_id(job_id)
        if not (path / "request.json").is_file():
            raise ValueError("Không tìm thấy bản dựng.")
        return path


class JobManager:
    """One render at a time; the render subprocess owns FFmpeg descendants."""

    def __init__(self, store: StudioStore, ffmpeg: str, ffprobe: str):
        self.store, self.ffmpeg, self.ffprobe = store, ffmpeg, ffprobe
        self.pending: queue.Queue[str | None] = queue.Queue()
        self.lock = threading.RLock()
        self.stopping = threading.Event()
        self.processes: dict[str, subprocess.Popen] = {}
        self.groups: dict[str, ChildProcessGroup] = {}
        self.thread: threading.Thread | None = None
        self.children: ChildProcessGroup | None = None

    def start(self) -> None:
        self.children = ChildProcessGroup()
        for request in sorted(self.store.jobs.glob("*/request.json")):
            state_path = request.parent / "state.json"
            if not state_path.is_file():
                continue
            state = read_json(state_path)
            if state["status"] == "queued":
                self.pending.put(request.parent.name)
            elif state["status"] not in TERMINAL:
                write_json(state_path, {"status": "interrupted", "stage": "interrupted",
                                       "progress": 0, "message": "Máy chủ đã dừng giữa chừng. Bạn có thể dựng lại.",
                                       "updated": time.time()})
        self.thread = threading.Thread(target=self._loop, name="aura-render-queue", daemon=True)
        self.thread.start()

    def create(self, payload: dict) -> dict:
        job_id = uuid.uuid4().hex
        path = self.store.jobs / job_id
        path.mkdir()
        write_json(path / "request.json", {"id": job_id, "created": time.time(), **payload})
        write_json(path / "state.json", {"status": "queued", "stage": "queued", "progress": 0,
                                        "message": "Đang chờ đến lượt dựng video…", "updated": time.time()})
        self.pending.put(job_id)
        return self.snapshot(job_id)

    def snapshot(self, job_id: str) -> dict:
        path = self.store.job_dir(job_id)
        manifest = read_json(path / "request.json")
        state = read_json(path / "state.json")
        if state.get("stage") == "render" and state["status"] == "running":
            progress = read_progress(path / "render-progress.txt")
            try:
                seconds = max(0, int(progress.get("out_time_us", "0")) / 1e6)
                duration = state["render_duration"]
                speed = float(progress.get("speed", "0").rstrip("x"))
                state["progress"] = min(.99, .45 + .54 * seconds / duration)
                state["rendered_seconds"] = min(seconds, duration)
                state["speed"] = speed
                if speed > 0:
                    state["eta_seconds"] = max(0, (duration - seconds) / speed)
            except (TypeError, ValueError, ZeroDivisionError):
                pass
        result = {"id": job_id, "created": manifest["created"], "mode": manifest["mode"],
                  "settings": manifest["settings"], "image_id": manifest["image_id"],
                  "audio_ids": manifest["audio_ids"], **state}
        if (path / "work/temp_base_layout.png").is_file():
            result["thumbnail_url"] = f"/api/jobs/{job_id}/files/layout"
        if state["status"] == "completed":
            result["video_url"] = f"/api/jobs/{job_id}/files/video"
            result["download_url"] = result["video_url"] + "?download=1"
            result["tracklist_url"] = f"/api/jobs/{job_id}/files/tracklist?download=1"
        return result

    @staticmethod
    def terminate(process: subprocess.Popen) -> None:
        if process.poll() is not None:
            return
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=subprocess.CREATE_NO_WINDOW, timeout=15)
        else:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            if os.name != "nt":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
            process.wait(timeout=5)

    def cancel(self, job_id: str, *, interrupted: bool = False) -> dict:
        with self.lock:
            path = self.store.job_dir(job_id)
            current = read_json(path / "state.json")
            if current["status"] in TERMINAL:
                return self.snapshot(job_id)
            process = self.processes.get(job_id)
            if process:
                group = self.groups.get(job_id)
                if group:
                    group.terminate()
                self.terminate(process)
            write_json(path / "state.json", {"status": "interrupted" if interrupted else "cancelled",
                                             "stage": "cancelled", "progress": current.get("progress", 0),
                                             "message": "Máy chủ đã dừng. Có thể dựng lại." if interrupted else "Đã hủy bản dựng.",
                                             "updated": time.time()})
        return self.snapshot(job_id)

    def _loop(self) -> None:
        while not self.stopping.is_set():
            try:
                job_id = self.pending.get(timeout=.5)
            except queue.Empty:
                continue
            if job_id is None:
                return
            path = self.store.jobs / job_id
            try:
                with self.lock:
                    # Cancelled queued jobs may have been deleted before dequeue.
                    if not (path / "request.json").is_file():
                        continue
                    state = read_json(path / "state.json")
                    if state["status"] != "queued" or self.stopping.is_set():
                        continue
                    options = ({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt"
                               else {"start_new_session": True})
                    with (path / "pipeline.log").open("wb") as log:
                        process = subprocess.Popen(
                            [sys.executable, str(ROOT / "web_worker.py"), "--job-dir", str(path),
                             "--ffmpeg", self.ffmpeg, "--ffprobe", self.ffprobe],
                            cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                            env={**os.environ, "PYTHONUTF8": "1"}, **options)
                    try:
                        if self.children:
                            self.children.add(process)
                        group = ChildProcessGroup()
                        self.groups[job_id] = group
                        group.add(process)
                    except OSError:
                        self.terminate(process)
                        raise
                    self.processes[job_id] = process
                process.wait()
                with self.lock:
                    self.processes.pop(job_id, None)
                    group = self.groups.pop(job_id, None)
                    if group:
                        group.close()
                    state = read_json(path / "state.json")
                    if state["status"] not in TERMINAL:
                        write_json(path / "state.json", {"status": "failed", "stage": "failed", "progress": 0,
                                                         "message": "Tiến trình dựng video đã dừng bất ngờ.",
                                                         "error": f"Mã thoát: {process.returncode}", "updated": time.time()})
            except Exception as exc:
                with self.lock:
                    self.processes.pop(job_id, None)
                    group = self.groups.pop(job_id, None)
                    if group:
                        group.close()
                    write_json(path / "state.json", {"status": "failed", "stage": "failed", "progress": 0,
                                                     "message": "Không thể khởi chạy bản dựng.",
                                                     "error": str(exc), "updated": time.time()})

    def close(self) -> None:
        self.stopping.set()
        with self.lock:
            for job_id in list(self.processes):
                self.cancel(job_id, interrupted=True)
        self.pending.put(None)
        if self.thread:
            self.thread.join(timeout=5)
        if self.children:
            self.children.close()
