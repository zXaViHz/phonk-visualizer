"""Conservative resource inventory and deletion for the local studio."""
from __future__ import annotations

from pathlib import Path
import re
import stat

from web_store import ID_PATTERN, TERMINAL, read_json, valid_id


class ResourceBusy(ValueError):
    pass


class ResourceFailure(ValueError):
    pass


class Resources:
    def __init__(self, manager):
        self.manager = manager
        self.store = manager.store

    def checked(self, path: Path) -> Path:
        # Reject junctions as well as symlinks, including every ancestor below data.
        try:
            relative = path.relative_to(self.store.data)
        except ValueError as exc:
            raise ResourceFailure("Đường dẫn tài nguyên không an toàn.") from exc
        current = self.store.data
        for part in ("", *relative.parts):
            current = current / part
            if current.is_symlink() or (current.exists() and getattr(current.lstat(), "st_file_attributes", 0) & 0x400):
                raise ResourceFailure("Không thao tác trên liên kết hoặc thư mục chuyển hướng.")
        if path.resolve().is_relative_to(self.store.data) is False:
            raise ResourceFailure("Đường dẫn tài nguyên không an toàn.")
        return path

    def files(self, path: Path) -> list[Path]:
        self.checked(path)
        if not path.exists():
            return []
        if path.is_dir():
            result = []
            for child in path.iterdir():
                result.extend(self.files(child))
            return result
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ResourceFailure("Loại tệp không an toàn.")
        return [path]

    def active(self) -> tuple[set[str], set[str]]:
        jobs, uploads = set(self.manager.processes), set()
        self.checked(self.store.jobs)
        for path in self.store.jobs.iterdir():
            self.checked(path)
            if not path.is_dir() or not re.fullmatch(ID_PATTERN, path.name):
                continue
            try:
                self.files(path)
                state = read_json(path / "state.json")
                manifest = read_json(path / "request.json")
                if state.get("status") not in TERMINAL or path.name in jobs:
                    jobs.add(path.name)
                    uploads.add(valid_id(manifest["image_id"]))
                    uploads.update(valid_id(value) for value in manifest["audio_ids"])
                    aura = manifest.get("settings", {}).get("phonk_aura", {})
                    uploads.update(valid_id(aura[key]) for key in ("background_id", "artwork_id") if aura.get(key))
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise ResourceBusy("Không đọc được trạng thái bản dựng; tạm khóa xóa để bảo vệ dữ liệu.") from exc
        return jobs, uploads

    def inventory(self) -> list[dict]:
        active, used = self.active()
        result = []

        def add(kind, identifier, name, paths, locked=False):
            files = [file for path in paths for file in self.files(path)]
            result.append({"kind": kind, "id": identifier, "name": name,
                           "bytes": sum(file.stat().st_size for file in files),
                           "protected": locked,
                           "reason": "Đang được bản dựng chờ/chạy sử dụng." if locked else ""})

        for path in self.checked(self.store.uploads).glob("*.json"):
            identifier = valid_id(path.stem)
            self.checked(path)
            metadata = read_json(path)
            stored = metadata["stored"]
            if Path(stored).name != stored or "/" in stored or "\\" in stored:
                raise ResourceFailure("Đường dẫn tệp tải lên không an toàn.")
            add("upload", identifier, metadata["name"], [self.store.uploads / stored, path], identifier in used)
        for path in self.checked(self.store.jobs).iterdir():
            if not path.is_dir() or not re.fullmatch(ID_PATTERN, path.name):
                continue
            manifest = read_json(self.checked(path / "request.json"))
            name = manifest.get("settings", {}).get("video_name", path.name)
            add("job", path.name, name, [path], path.name in active)
            if (path / "work").exists():
                add("work", path.name, "Tệp dựng tạm · " + name, [path / "work"], path.name in active)
        for path in self.checked(self.store.subjects).iterdir():
            if path.suffix not in {".png", ".part"} or not re.fullmatch(ID_PATTERN, path.stem):
                continue
            identifier = path.stem
            # Combine the completed and interrupted background-removal files.
            if any(item["kind"] == "subject" and item["id"] == identifier for item in result):
                continue
            name = next((item["name"] for item in result if item["kind"] == "upload" and item["id"] == identifier), identifier)
            add("subject", identifier, "Ảnh tách nền · " + name,
                [self.store.subjects / (identifier + ext) for ext in (".png", ".part")], identifier in used)
        for path in self.checked(self.store.previews).iterdir():
            if path.is_dir() and re.fullmatch(ID_PATTERN, path.name):
                add("preview", path.name, "Xem trước · " + path.name, [path], bool(active))
        return result

    def delete(self, kind: str, identifier: str) -> dict:
        valid_id(identifier)
        with self.manager.lock:
            entries = self.inventory()
            item = next((item for item in entries if item["kind"] == kind and item["id"] == identifier), None)
            if item is None:
                raise FileNotFoundError
            return self._delete_entry(item)

    def _delete_entry(self, item: dict) -> dict:
        """Caller holds the manager lock from inventory through removal."""
        kind, identifier = item["kind"], valid_id(item["id"])
        if item["protected"]:
            raise ResourceBusy(item["reason"])
        if kind == "upload":
            metadata = self.store.upload(identifier)
            paths = [self.store.uploads / metadata["stored"], self.store.uploads / (identifier + ".json")]
        elif kind == "subject":
            paths = [self.store.subjects / (identifier + ext) for ext in (".png", ".part")]
        else:
            paths = [{"job": self.store.jobs / identifier, "work": self.store.jobs / identifier / "work",
                      "preview": self.store.previews / identifier}[kind]]
        # Preflight every descendant before deleting anything. Keep job metadata on partial failure.
        files = [file for path in paths for file in self.files(path)]
        if kind == "job":
            files.sort(key=lambda path: path.name in {"request.json", "state.json"})
        backups = {}
        if kind == "job":
            backups = {path: path.read_bytes() for path in files if path.name in {"request.json", "state.json"}}
        removed = 0
        try:
            for file in files:
                self.checked(file)
                size = file.stat().st_size
                file.unlink()
                removed += size
            for path in paths:
                if path.is_dir():
                    self.remove_empty(path)
        except OSError as exc:
            for path, content in backups.items():
                if not path.exists():
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(content)
            raise ResourceFailure(f"Chưa xóa hết tài nguyên (đã giải phóng {removed} byte). Đóng tệp đang mở rồi tải lại danh sách và thử lại.") from exc
        return {"deleted": True, "bytes": removed}

    def delete_all(self) -> dict:
        """Remove every inventoried resource that is not in use by an active job."""
        with self.manager.lock:
            entries = self.inventory()
            protected = [item for item in entries if item["protected"]]
            # Jobs own their work directory, so remove them before standalone work rows.
            order = {"job": 0, "upload": 1, "subject": 2, "preview": 3, "work": 4}
            entries.sort(key=lambda item: order[item["kind"]])
            removed_bytes = 0
            removed_count = 0
            upload_ids = []
            job_ids = []
            for item in entries:
                # Each work row belongs to a job already handled above.
                # Reuse the locked inventory, never rescan the entire cache per row.
                if item["protected"] or item["kind"] == "work":
                    continue
                try:
                    result = self._delete_entry(item)
                except FileNotFoundError:
                    continue
                removed_bytes += result["bytes"]
                removed_count += 1
                if item["kind"] == "upload":
                    upload_ids.append(item["id"])
                elif item["kind"] == "job":
                    job_ids.append(item["id"])
            return {"deleted": removed_count, "bytes": removed_bytes,
                    "protected": len(protected), "upload_ids": upload_ids, "job_ids": job_ids}

    def remove_empty(self, path: Path) -> None:
        self.checked(path)
        for child in path.iterdir():
            if child.is_dir():
                self.remove_empty(child)
        path.rmdir()
