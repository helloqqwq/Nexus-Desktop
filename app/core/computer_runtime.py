"""模型电脑的可选开发工具链。

Node.js 与 Python 使用官方/独立构建的固定版本，下载后校验 SHA256，解压到
Nexus 数据目录下的公共缓存。它们不是用户数据，不含配置或密钥；缓存跨会话
复用，不复制进每次运行的一次性目录，也不放进安装包。
"""
from __future__ import annotations

import hashlib
import logging
import os
import shutil
import tarfile
import threading
import time
import urllib.request
import uuid
import zipfile
from pathlib import Path

log = logging.getLogger("nexus.runtime")

NODE_VERSION = "26.14.0"
NODE_SHA256 = "3a86e25cddbf8d669289f91130c59ba6b0d4a0f4726a5a1d85f26ea50806920c"
NODE_URL = (
    f"https://nodejs.org/dist/v{NODE_VERSION}/"
    f"node-v{NODE_VERSION}-win-x64.zip"
)

PYTHON_VERSION = "3.11.18"
PYTHON_RELEASE = "20261124"
PYTHON_SHA256 = "3e4a35e3c238e5090d36bf95c041d9052bc82d6e298cb912ba7f70f6c66cf81a"
PYTHON_URL = (
    "https://github.com/astral-sh/python-build-standalone/releases/download/"
    f"{PYTHON_RELEASE}/cpython-{PYTHON_VERSION}%2B{PYTHON_RELEASE}-"
    "x86_64-pc-windows-msvc-install_only.tar.gz"
)

GUEST_ROOT = r"C:\NexusTools"
GUEST_PATH = (
    rf"{GUEST_ROOT}\node;{GUEST_ROOT}\node\node_modules\npm\bin;"
    rf"{GUEST_ROOT}\python;{GUEST_ROOT}\python\Scripts;%PATH%"
)

# PyAV 16.1.0 CPython 3.11 Windows x64 wheel。视频编码运行时仅在用户首次
# 打开模型电脑画面时按需下载，不进入安装包。官网通道优先，PyPI 固定地址
# 仅作备用；两者都必须通过同一 SHA256 校验。
AV_VERSION = "16.1.0"
AV_WHEEL = f"av-{AV_VERSION}-cp311-cp311-win_amd64.whl"
AV_SHA256 = "273a3e32de64819e4a1cd96341824299fe06f70c46f2288b5dc4173944f0fd62"
AV_OFFICIAL_BASE = "https://37jmt4lc56smldk1fs2.traesite.cn"
AV_OFFICIAL_URL = f"{AV_OFFICIAL_BASE}/runtime/{AV_WHEEL}"
AV_FALLBACK_URL = (
    "https://files.pythonhosted.org/packages/2f/4a/"
    "fa2a38ee9306bf4579f556f94ecbc757520652eb91294d2a99c7cf7623b9/"
    + AV_WHEEL
)
AV_URLS = (AV_OFFICIAL_URL, AV_FALLBACK_URL)
AV_DOWNLOAD_TIMEOUT = 180
GUEST_VIDEO = rf"{GUEST_ROOT}\video-versions\{AV_VERSION}"


class RuntimeManager:
    def __init__(self, config):
        self.root = Path(config.dir) / "computer-tools"
        self.downloads = self.root / "downloads"
        self.node_dir = self.root / "node"
        self.python_dir = self.root / "python"
        # 不能把暂存目录整体改名为 video：Windows Sandbox 会锁定映射根目录
        # 下的目录项，改名常以 WinError 32 失败。版本化目录可直接写入，
        # 客户机通过 video-current.json 找到完整运行时。
        self.video_dir = self.root / "video"
        self.video_version_dir = self.root / "video-versions" / AV_VERSION
        self.video_ready_file = self.video_version_dir / ".nexus-ready"
        self._lock = threading.RLock()
        self._progress: dict[str, str] = {}
        self._detail: dict[str, str] = {}
        self._error: dict[str, str] = {}
        self._legacy_checked = False
        self._installing: set[str] = set()

    def status(self) -> dict:
        return {
            "root": str(self.root),
            "guest_root": GUEST_ROOT,
            "node": {
                "ready": (self.node_dir / "node.exe").is_file(),
                "version": NODE_VERSION,
            },
            "python": {
                "ready": (self.python_dir / "python.exe").is_file(),
                "version": PYTHON_VERSION,
            },
            "video": {
                "ready": self._video_ready(),
                "version": AV_VERSION,
                "guest_root": GUEST_VIDEO,
                "progress": self._progress.get("video", ""),
                "detail": self._detail.get("video", ""),
                "error": self._error.get("video", ""),
                "official_url": AV_OFFICIAL_URL,
            },
            "progress": dict(self._progress),
            "errors": dict(self._error),
        }

    def _archive_valid(self, archive: Path, expected: str) -> bool:
        if not archive.is_file():
            return False
        digest = hashlib.sha256()
        try:
            with archive.open("rb") as stream:
                while True:
                    chunk = stream.read(1024 * 1024)
                    if not chunk:
                        break
                    digest.update(chunk)
            return digest.hexdigest().lower() == expected.lower()
        except OSError:
            return False

    def _download(self, url: str, target: Path, expected: str, kind: str,
                  timeout: int = 90) -> Path:
        self.downloads.mkdir(parents=True, exist_ok=True)
        # 每次尝试使用唯一文件，避免上次崩溃留下的 .part 被另一个线程或
        # 安全软件占用后，open("wb") / os.replace 再次失败。
        tmp = target.with_name(f"{target.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.part")
        self._progress[kind] = "正在下载…"
        self._detail[kind] = url
        req = urllib.request.Request(url, headers={
            "User-Agent": "Nexus-Desktop",
            "Cache-Control": "no-cache",
        })
        digest = hashlib.sha256()
        result_path: Path | None = None
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                total = int(response.headers.get("Content-Length") or 0)
                if total and total < 1024 * 1024:
                    raise RuntimeError("下载地址返回的文件大小异常")
                received = 0
                with tmp.open("wb") as out:
                    while True:
                        chunk = response.read(1024 * 512)
                        if not chunk:
                            break
                        out.write(chunk)
                        digest.update(chunk)
                        received += len(chunk)
                        if total:
                            percent = min(99, round(received * 100 / total))
                            self._progress[kind] = f"正在下载… {percent}%"
                        elif received % (8 * 1024 * 1024) < 1024 * 512:
                            self._progress[kind] = f"正在下载… {received // (1024 * 1024)} MB"
                    out.flush()
                    os.fsync(out.fileno())
            actual = digest.hexdigest()
            if actual.lower() != expected.lower():
                raise RuntimeError(
                    f"{kind} 组件 SHA256 校验失败（期望 {expected[:12]}，实际 {actual[:12]}）")
            # 已存在的旧包可能正被扫描；replace 失败时保留已校验的临时包，
            # 下次可直接复用，不把环境安装误判为网络失败。
            result_path = tmp
            try:
                os.replace(str(tmp), str(target))
                result_path = target
            except OSError as exc:
                # 目标包被占用不等于本次下载失败。旧包有效则复用旧包，
                # 否则直接使用刚下载并校验通过的唯一临时包。
                log.warning("下载包改名失败，改用本次临时文件：%s", exc)
                if self._archive_valid(target, expected):
                    result_path = target
            self._progress[kind] = "下载完成，正在解压…"
            return result_path
        finally:
            if result_path is None or result_path == target:
                try:
                    tmp.unlink()
                except OSError:
                    pass

    def _download_first(self, urls: tuple[str, ...], target: Path, expected: str,
                        kind: str, timeout: int = 90) -> Path:
        if self._archive_valid(target, expected):
            return target
        errors: list[str] = []
        for index, url in enumerate(urls):
            try:
                archive = self._download(url, target, expected, kind, timeout=timeout)
                self._error.pop(kind, None)
                return archive
            except Exception as exc:
                errors.append(f"通道 {index + 1}：{type(exc).__name__}: {exc}")
                log.warning("组件下载失败 kind=%s url=%s: %s", kind, url, exc)
        raise RuntimeError("；".join(errors))

    @staticmethod
    def _safe_zip_extract(archive: Path, dest: Path, label: str = "Node.js",
                          strip_top: bool = False) -> None:
        base = dest.resolve()
        with zipfile.ZipFile(archive) as zf:
            infos = zf.infolist()
            for info in infos:
                normalized = info.filename.replace("\\", "/")
                parts = [part for part in normalized.split("/") if part not in ("", ".")]
                if not parts or ".." in parts or normalized.startswith("/"):
                    raise RuntimeError(f"{label} 压缩包包含越界路径")
                target = (base.joinpath(*parts)).resolve()
                if not target.is_relative_to(base):
                    raise RuntimeError(f"{label} 压缩包包含越界路径")
            dest.mkdir(parents=True, exist_ok=True)
            for info in infos:
                normalized = info.filename.replace("\\", "/")
                parts = [part for part in normalized.split("/") if part not in ("", ".")]
                if strip_top:
                    parts = parts[1:]
                if not parts:
                    continue
                target = base.joinpath(*parts)
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as source, target.open("wb") as out:
                    shutil.copyfileobj(source, out, length=1024 * 1024)

    @staticmethod
    def _safe_tar_extract(archive: Path, dest: Path, label: str = "Python",
                          strip_top: bool = False) -> None:
        base = dest.resolve()
        with tarfile.open(archive, "r:gz") as tf:
            members = tf.getmembers()
            for member in members:
                normalized = member.name.replace("\\", "/")
                parts = [part for part in normalized.split("/") if part not in ("", ".")]
                if not parts or ".." in parts or normalized.startswith("/"):
                    raise RuntimeError(f"{label} 压缩包包含越界路径")
                target = base.joinpath(*parts).resolve()
                if not target.is_relative_to(base):
                    raise RuntimeError(f"{label} 压缩包包含越界路径")
                if member.issym() or member.islnk():
                    raise RuntimeError(f"{label} 压缩包包含不允许的链接")
                if strip_top:
                    member.name = "/".join(parts[1:])
            dest.mkdir(parents=True, exist_ok=True)
            tf.extractall(dest)

    def _install_node(self) -> None:
        if (self.node_dir / "node.exe").is_file():
            return
        with self._lock:
            if (self.node_dir / "node.exe").is_file():
                return
            archive = self.downloads / f"node-{NODE_VERSION}-win-x64.zip"
            self._download_first((NODE_URL,), archive, NODE_SHA256, "node")
            self._progress["node"] = "正在解压 Node.js…"
            # 直接解压到最终目录。沙箱可能锁定映射目录的目录项，不能依赖改名发布。
            self._safe_zip_extract(archive, self.node_dir, strip_top=True)
            if not (self.node_dir / "node.exe").is_file():
                raise RuntimeError("Node.js 压缩包结构异常，未找到 node.exe")
            try:
                archive.unlink()
            except OSError:
                pass
            self._progress["node"] = "就绪"

    def _install_python(self) -> None:
        if (self.python_dir / "python.exe").is_file():
            return
        with self._lock:
            if (self.python_dir / "python.exe").is_file():
                return
            archive = self.downloads / f"python-{PYTHON_VERSION}.tar.gz"
            self._download_first((PYTHON_URL,), archive, PYTHON_SHA256, "python")
            self._progress["python"] = "正在解压 Python…"
            self._safe_tar_extract(archive, self.python_dir, strip_top=True)
            if not (self.python_dir / "python.exe").is_file():
                raise RuntimeError("Python 压缩包结构异常，未找到 python.exe")
            try:
                archive.unlink()
            except OSError:
                pass
            self._progress["python"] = "就绪"

    @staticmethod
    def _video_tree_ready(root: Path) -> bool:
        av_dir = root / "av"
        libs_dir = root / "av.libs"
        return (av_dir.is_dir() and bool(list(av_dir.glob("_core*.pyd")))
                and libs_dir.is_dir() and any(libs_dir.glob("avcodec-*.dll")))

    def _video_ready(self, repair: bool = False) -> bool:
        # 新版使用带完成标记的版本目录；旧版 video 目录只在结构完整时兼容。
        if (self.video_ready_file.is_file()
                and self._video_tree_ready(self.video_version_dir)):
            return True
        if repair and not self._legacy_checked and not self.video_version_dir.exists():
            self._legacy_checked = True
            try:
                self.repair_legacy_video()
            except Exception:
                pass
        return (self.video_ready_file.is_file()
                and self._video_tree_ready(self.video_version_dir)) or (
                    not self.video_ready_file.exists()
                    and self._video_tree_ready(self.video_dir))

    def guest_video_dir(self) -> Path:
        if self.video_ready_file.is_file() and self._video_tree_ready(self.video_version_dir):
            return self.video_version_dir
        return self.video_dir

    def _install_video(self) -> None:
        if self._video_ready(repair=True):
            return
        with self._lock:
            if self._video_ready(repair=True):
                return
            if "video" in self._installing:
                return
            self._installing.add("video")
            self._error.pop("video", None)
            archive = self.downloads / AV_WHEEL
            try:
                archive = self._download_first(
                    AV_URLS, archive, AV_SHA256, "video", timeout=AV_DOWNLOAD_TIMEOUT)
                target = self.video_version_dir
                target.mkdir(parents=True, exist_ok=True)
                self._progress["video"] = "正在解压视频组件…"
                self._detail["video"] = str(target)
                self._safe_zip_extract(archive, target, label="视频组件")
                if not self._video_tree_ready(target):
                    raise RuntimeError("视频组件结构异常，未找到 av/_core*.pyd 或 avcodec DLL")
                # 标记最后写入；客户机只加载有完整标记的版本目录。
                self.video_ready_file.write_text(
                    f"{AV_VERSION}\n{AV_SHA256}\n", encoding="ascii")
                self._progress["video"] = "就绪"
                self._detail["video"] = ""
                log.info("视频组件已就绪：%s", target)
                if archive != self.downloads / AV_WHEEL:
                    try:
                        archive.unlink()
                    except OSError:
                        pass
                try:
                    (self.downloads / AV_WHEEL).unlink()
                except OSError:
                    pass
            except Exception as exc:
                self._error["video"] = f"{type(exc).__name__}: {exc}"
                self._progress["video"] = "安装失败"
                raise
            finally:
                self._installing.discard("video")

    def mirror_legacy_video(self) -> bool:
        """供仍在运行的旧版代理使用；文件优先硬链接，不做目录改名。"""
        source = self.video_version_dir
        if not (self.video_ready_file.is_file() and self._video_tree_ready(source)):
            return False
        if self._video_tree_ready(self.video_dir):
            return True
        try:
            self.video_dir.mkdir(parents=True, exist_ok=True)
            for item in source.iterdir():
                dest = self.video_dir / item.name
                if dest.exists():
                    continue
                if item.is_dir():
                    shutil.copytree(item, dest, dirs_exist_ok=True)
                else:
                    try:
                        os.link(item, dest)
                    except OSError:
                        shutil.copy2(item, dest)
            return self._video_tree_ready(self.video_dir)
        except OSError:
            log.warning("建立旧视频运行时兼容镜像失败", exc_info=True)
            return False

    def repair_legacy_video(self) -> bool:
        """复用上次已完整解压但未能改名的 .video-staging，避免重复下载。"""
        legacy = self.root / ".video-staging"
        if not self._video_tree_ready(legacy):
            return False
        target = self.video_version_dir
        try:
            target.mkdir(parents=True, exist_ok=True)
            for item in legacy.iterdir():
                dest = target / item.name
                if dest.exists():
                    continue
                if item.is_dir():
                    shutil.copytree(item, dest, dirs_exist_ok=True)
                else:
                    shutil.copy2(item, dest)
            if self._video_tree_ready(target):
                self.video_ready_file.write_text(
                    f"{AV_VERSION}\n{AV_SHA256}\n", encoding="ascii")
                return True
        except OSError:
            log.warning("复用旧视频组件失败", exc_info=True)
        return False

    def prepare(self, tools: list[str] | None = None) -> dict:
        wanted = {str(item).lower() for item in (tools or ["node", "python"])}
        errors: list[str] = []
        if "video" in wanted:
            try:
                self._install_video()
            except Exception as exc:
                errors.append(f"视频组件准备失败：{exc}")
        if "node" in wanted:
            try:
                self._install_node()
            except Exception as exc:
                errors.append(f"Node.js 准备失败：{exc}")
        if "python" in wanted:
            try:
                self._install_python()
            except Exception as exc:
                errors.append(f"Python 准备失败：{exc}")
        result = {"ok": not errors, **self.status(), "errors": errors}
        result["message"] = "Node.js 与 Python 已就绪" if not errors else "；".join(errors)
        return result
