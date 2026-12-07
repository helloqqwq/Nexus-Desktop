"""沙箱客户机内的连续屏幕编码。

只在用户打开模型电脑画面时运行。采集真实桌面并编码为 H.264/fMP4 短片段，
不把每一帧保存成 PNG/JPEG，也不生成完整录像。播放列表只保留最近几段。
"""
from __future__ import annotations

import fractions
import os
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path


class GuestVideoStreamer:
    def __init__(self, control: Path, log):
        self.root = Path(control) / "video"
        self.root.mkdir(parents=True, exist_ok=True)
        self._log = log
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.status = {
            "running": False, "ready": False, "codec": "", "error": "",
            "frames": 0, "width": 0, "height": 0, "fps": 0,
            "started_at": 0, "video_root": "", "stage": "", "restart": False,
        }

    def start(self, params: dict | None = None) -> dict:
        params = params or {}
        with self._lock:
            if self._thread and self._thread.is_alive():
                return {"ok": True, **self.status, "already": True}
            self._stop.clear()
            self.status.update({
                "running": True, "ready": False, "error": "", "frames": 0,
                "width": 0, "height": 0, "fps": 0, "codec": "",
                "started_at": time.time(),
            })
            self._thread = threading.Thread(
                target=self._run, args=(params,), daemon=True,
                name="sandbox-video-encoder")
            self._thread.start()
        return {"ok": True, **self.status}

    def stop(self) -> dict:
        self._stop.set()
        thread = self._thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=4)
        with self._lock:
            self.status["running"] = False
        return {"ok": True, **self.status}

    def info(self) -> dict:
        with self._lock:
            return dict(self.status)

    def _set(self, **values) -> None:
        with self._lock:
            self.status.update(values)

    @staticmethod
    def _select_video_root() -> str:
        """选择宿主已完整落盘的版本化运行时，兼容旧版 video 目录。"""
        versions = Path(r"C:\NexusTools\video-versions")
        candidates: list[Path] = []
        try:
            for path in versions.iterdir():
                if path.is_dir() and (path / ".nexus-ready").is_file():
                    candidates.append(path)
        except OSError:
            pass
        if candidates:
            candidates.sort(key=lambda p: p.name, reverse=True)
            return str(candidates[0])
        return r"C:\NexusTools\video"

    @staticmethod
    def _grab(ImageGrab):
        """抓取整屏；桌面会话短暂不可用时重试，并退回主屏抓取。"""
        last: Exception | None = None
        for _ in range(4):
            try:
                return ImageGrab.grab(all_screens=True)
            except OSError as exc:
                last = exc
                try:
                    return ImageGrab.grab()
                except OSError as exc2:
                    last = exc2
                time.sleep(0.6)
        raise last or OSError("screen grab failed")

    def _run(self, params: dict) -> None:
        """分辨率变化时自动重建编码器，避免画面停在旧尺寸。"""
        try:
            while not self._stop.is_set():
                self._run_once(params)
                if self._stop.is_set():
                    break
                info = self.info()
                if not info.get("restart"):
                    break
                self._set(
                    running=True, ready=False, error="", frames=0,
                    width=0, height=0, fps=0, codec="", stage="restart",
                    restart=False, started_at=time.time(),
                )
                self._log("display changed; restarting video encoder")
                self._stop.wait(0.8)
        finally:
            self._set(running=False)

    def _run_once(self, params: dict) -> None:
        container = None
        local: Path | None = None
        playlist: Path | None = None
        stage = "import"
        video_root = self._select_video_root()
        stage = "select_runtime"
        self._set(video_root=video_root, stage=stage)
        try:
            import sys
            # 视频运行时由宿主按需准备，位于只读 C:\NexusTools。
            if video_root not in sys.path:
                sys.path.insert(0, video_root)
            # wheel 的 av/__init__.py 只在源码父目录存在 av.libs 时添加 DLL
            # 目录；这里路径布局相同，但显式添加可兼容外部 pyc 启动方式。
            libs_dir = os.path.join(video_root, "av.libs")
            if os.path.isdir(libs_dir):
                try:
                    os.add_dll_directory(libs_dir)
                except (OSError, AttributeError):
                    os.environ["PATH"] = libs_dir + os.pathsep + os.environ.get("PATH", "")
            import av
            from PIL import ImageGrab
            stage = "capture"
            self._set(stage=stage)

            fps = max(8, min(30, int(params.get("fps") or 18)))
            bit_rate = max(1_500_000, min(20_000_000,
                                          int(params.get("bit_rate") or 8_000_000)))
            # 清理上一轮保留的短片段；播放列表和初始化文件会重新生成。
            for path in self.root.iterdir():
                try:
                    if path.is_file():
                        path.unlink()
                except OSError:
                    pass

            probe = self._grab(ImageGrab)
            width = probe.width & ~1
            height = probe.height & ~1
            if width < 320 or height < 200:
                raise RuntimeError(f"桌面分辨率无效：{probe.width}x{probe.height}")
            self._set(width=width, height=height, fps=fps)

            # 共享映射目录由 Windows 沙箱的虚拟网络重定向实现，FFmpeg 的 HLS
            # 封装器在其中重写播放列表会偶发 [Errno 22]（原子替换/截断不被支持）。
            # 因此先在客户机本地临时目录完整封装，再把完成的分片和播放列表
            # 以普通覆盖写的方式发布到 control/video。
            local = Path(tempfile.gettempdir()) / "nexus-video-source"
            try:
                shutil.rmtree(local, ignore_errors=True)
            except OSError:
                pass
            local.mkdir(parents=True, exist_ok=True)
            playlist = local / "index.m3u8"
            # MPEG-TS 分片自带 codec 参数，不依赖单独 init.mp4；Media
            # Foundation 编码器在 HLS/fMP4 下不会生成独立初始化段。
            segment_pattern = str(local / "seg-%05d.ts")
            # 分片时长直接决定预览延迟：发布时会丢弃仍在写入的最后一个分片，
            # 播放器还要再落后一个同步窗口。1 秒分片下稳态延迟约 4–5 秒，
            # 缩短到 0.5 秒可把它压到 2–3 秒；关键帧间隔同步缩短以保证
            # 每个分片都能独立解码。
            segment_seconds = 0.5
            options = {
                "hls_time": str(segment_seconds),
                "hls_list_size": "6",
                "hls_flags": "independent_segments+omit_endlist",
                "hls_segment_filename": segment_pattern,
            }
            stage = "open_hls"
            container = av.open(str(playlist), "w", format="hls", options=options)
            stage = "add_stream"
            stream = container.add_stream("h264_mf", rate=fps)
            stream.width = width
            stream.height = height
            stream.pix_fmt = "yuv420p"
            stream.bit_rate = bit_rate
            try:
                stream.codec_context.gop_size = max(1, int(fps * segment_seconds))
                stream.codec_context.max_b_frames = 0
            except Exception:
                pass
            self._set(codec="h264_mf", ready=True, stage="encoding")
            self._log(f"video encoder started {width}x{height}@{fps} root={video_root}")
            published: tuple[int, int] | None = None

            started = time.monotonic()
            next_frame = started
            frame_index = 0
            last_tick = -1
            while not self._stop.is_set():
                stage = "capture"
                loop_start = time.monotonic()
                # 按目标帧率切时间刻度。采集偶尔会在同一刻度内完成两帧，
                # 重复时间戳会让 Media Foundation 编码器报
                # "non monotonically increasing dts"，表面错误却是播放列表
                # 路径的 [Errno 22]。重复刻度直接丢弃这一帧。
                tick = int((loop_start - started) * fps)
                if tick <= last_tick:
                    wait = (last_tick + 1) / fps - (loop_start - started)
                    if wait > 0.001:
                        self._stop.wait(min(wait, 0.05))
                    continue
                last_tick = tick
                image = self._grab(ImageGrab)
                if image.width != width or image.height != height:
                    # RDP 窗口/全屏切换会动态改变桌面尺寸。置 restart 后由外层
                    # 重建编码器，不能继续向旧尺寸流写帧，也不需要用户重开。
                    self._set(restart=True, error="", ready=False)
                    self._log(
                        f"display changed {width}x{height} -> "
                        f"{image.width}x{image.height}; restarting")
                    return
                if image.mode != "RGB":
                    image = image.convert("RGB")
                stage = "convert"
                frame = av.VideoFrame.from_image(image)
                frame = frame.reformat(format="yuv420p")
                frame.pts = int(round(tick * 1000 / fps))
                frame.time_base = fractions.Fraction(1, 1000)
                stage = "encode"
                packets = stream.encode(frame)
                stage = "mux"
                for packet in packets:
                    container.mux(packet)
                stage = "publish"
                published = self._publish_video(local, playlist, published)
                stage = "sleep"
                frame_index += 1
                if frame_index % fps == 0:
                    self._set(frames=frame_index)
                    try:
                        from .sandbox_agent import _atomic_json
                        _atomic_json(self.root / "status.json", {
                            **self.info(), "time": time.time(),
                        })
                    except Exception:
                        pass
                next_frame += 1.0 / fps
                delay = next_frame - time.monotonic()
                if delay > 0:
                    self._stop.wait(min(delay, 0.2))
                elif delay < -1.0:
                    # 编码暂时跟不上时重置节拍，避免连续补帧造成延迟累积。
                    next_frame = time.monotonic()
            self._log("video encoder stop requested")
        except Exception as exc:
            self._set(error=f"{stage}: {exc}"[:500], last_stage=stage,
                      ready=False)
            self._log(f"video encoder failed at {stage}: {exc}")
        finally:
            if container is not None:
                try:
                    for packet in stream.encode():
                        container.mux(packet)
                except Exception:
                    pass
                try:
                    container.close()
                except Exception:
                    pass
            if local is not None and playlist is not None:
                # 关闭时再发布一次，把最后已经完成的分片交给宿主。
                try:
                    self._publish_video(local, playlist, None)
                except Exception:
                    pass
            self._set(running=False)
            self._log("video encoder stopped")

    def _publish_bytes(self, dest: Path, data: bytes) -> bool:
        """把内容发布到共享目录，尽量避免宿主读到半截数据。

        共享目录由虚拟网络重定向实现，重命名不一定被支持；失败时退回直接覆盖写，
        宿主侧另有完整性校验与重试兜底。
        """
        tmp = dest.with_name("." + dest.name + ".part")
        try:
            with open(tmp, "wb") as handle:
                handle.write(data)
                handle.flush()
            os.replace(str(tmp), str(dest))
            return True
        except OSError:
            try:
                tmp.unlink()
            except OSError:
                pass
            try:
                with open(dest, "wb") as handle:
                    handle.write(data)
                    handle.flush()
                return True
            except OSError:
                return False

    def _publish_video(self, local: Path, playlist: Path,
                       published: tuple[int, int] | None) -> tuple[int, int] | None:
        """把客户机本地封装好的分片与播放列表发布到共享目录。

        只发布已经写完的分片：播放列表里的最后一条通常是正在写入的分片，
        先跳过，等下一次列表更新后再发。发布失败只记录并等待下一轮，
        不让共享目录的瞬时占用中断编码。
        """
        try:
            stat = playlist.stat()
        except OSError:
            return published
        signature = (int(stat.st_mtime_ns), int(stat.st_size))
        if signature == published:
            return published
        try:
            text = playlist.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return published
        lines = text.replace("\r\n", "\n").split("\n")
        segment_rows = [i for i, line in enumerate(lines)
                        if line.strip().endswith(".ts")]
        if len(segment_rows) < 2:
            return published
        ready_rows = segment_rows[:-1]
        pending = segment_rows[-1]
        names = [lines[i].strip() for i in ready_rows]
        for name in names:
            if not re.match(r"^[A-Za-z0-9_.-]+$", name):
                return published
            dest = self.root / name
            if dest.is_file():
                continue
            try:
                data = (local / name).read_bytes()
            except OSError:
                # 共享目录暂时拒绝写入时保留原签名，下一轮继续尝试。
                return published
            if not self._publish_bytes(dest, data):
                return published
        # 去掉最后一个尚未写完的分片条目。
        drop = {pending}
        if pending > 0 and lines[pending - 1].startswith("#EXTINF"):
            drop.add(pending - 1)
        out = [line for i, line in enumerate(lines) if i not in drop]
        payload = ("\n".join(out).rstrip("\n") + "\n").encode("utf-8")
        if not self._publish_bytes(self.root / "index.m3u8", payload):
            self._log("video playlist publish failed")
            return published
        keep = set(names) | {"index.m3u8", "status.json"}
        # 播放列表只引用最新几个分片，但已发布的分片多留 30 秒，避免播放器
        # 稍慢一步或重试时拿到 404。
        cutoff = time.time() - 30
        for path in self.root.iterdir():
            if not path.is_file() or path.name in keep:
                continue
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink()
            except OSError:
                pass
        local_keep = set(names) | {lines[pending].strip()}
        for path in local.iterdir():
            if path.is_file() and path.name not in local_keep and path.name != "index.m3u8":
                try:
                    path.unlink()
                except OSError:
                    pass
        return signature
