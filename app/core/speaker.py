"""本地声纹识别：sherpa-onnx + 3D-Speaker CAM++（中文 16k）。

用于「只识别核心用户声音」：录入核心用户声纹指纹后，唤醒监听、语音指令与打断控制
都会先做声纹比对，非核心用户的说话直接忽略；模型按需下载到本地，不依赖云端。
"""
from __future__ import annotations

import base64
import logging
import threading
import urllib.request
from pathlib import Path
from typing import Callable

log = logging.getLogger("nexus.speaker")

MODEL_NAME = "3dspeaker_speech_campplus_sv_zh-cn_16k-common.onnx"
MODEL_URLS = (
    "https://hf-mirror.com/csukuangfj/speaker-embedding-models/resolve/main/" + MODEL_NAME,
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/" + MODEL_NAME,
)
SAMPLE_RATE = 16000
DEFAULT_THRESHOLD = 0.50


def encode_fingerprint(vec) -> str:
    """把声纹向量归一化后编码为 base64 字符串（写入加密配置，不落明文文件）。"""
    import numpy as np

    arr = np.asarray(vec, dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(arr))
    if norm > 0:
        arr = arr / norm
    return base64.b64encode(arr.tobytes()).decode("ascii")


def decode_fingerprint(text) -> "np.ndarray | None":
    """解码声纹指纹；格式或内容无效时返回 None。"""
    raw = str(text or "").strip()
    if not raw:
        return None
    try:
        import numpy as np

        data = base64.b64decode(raw.encode("ascii"), validate=True)
        if not data or len(data) % 4:
            return None
        arr = np.frombuffer(data, dtype=np.float32).copy()
        norm = float(np.linalg.norm(arr))
        if arr.size < 32 or norm <= 0:
            return None
        return arr / norm
    except Exception:
        return None


class SpeakerVerifier:
    """声纹模型下载、加载、声纹嵌入与相似度比对。"""

    def __init__(self, data_dir: Path,
                 on_progress: Callable[[int, str], None] | None = None):
        self.root = Path(data_dir) / "models"
        self.model_path = self.root / MODEL_NAME
        self.on_progress = on_progress
        self._extractor = None
        self._lock = threading.Lock()
        self._downloading = False

    def ready(self) -> bool:
        try:
            return self.model_path.is_file() and self.model_path.stat().st_size > 1024 * 1024
        except OSError:
            return False

    def downloading(self) -> bool:
        return self._downloading

    def _report(self, percent: int, text: str) -> None:
        if self.on_progress:
            try:
                self.on_progress(max(0, min(100, int(percent))), text)
            except Exception:
                pass

    def _fetch(self, url: str, dest: Path, on_ratio) -> None:
        req = urllib.request.Request(url, headers={"User-Agent": "Nexus/1.0"})
        with urllib.request.urlopen(req, timeout=120) as resp, open(dest, "wb") as fh:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = resp.read(1024 * 256)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                if total:
                    on_ratio(min(1.0, done / total))

    def ensure_model(self) -> bool:
        """下载声纹模型；已存在时直接返回。"""
        if self.ready():
            return True
        if self._downloading:
            return False
        self._downloading = True
        part = self.model_path.with_name(self.model_path.name + ".part")
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            for url in MODEL_URLS:
                try:
                    self._report(0, "正在下载声纹模型")
                    self._fetch(url, part,
                                lambda r: self._report(int(r * 96), "正在下载声纹模型"))
                    if part.stat().st_size <= 1024 * 1024:
                        raise OSError("模型文件不完整")
                    part.replace(self.model_path)
                    self._report(100, "声纹模型已就绪")
                    return True
                except Exception:
                    log.warning("声纹模型下载失败：%s", url, exc_info=True)
                    try:
                        part.unlink(missing_ok=True)
                    except OSError:
                        pass
            self._report(0, "声纹模型下载失败")
            return False
        finally:
            self._downloading = False

    def _ensure_extractor(self):
        """按需加载 CAM++ 声纹模型（调用方需持有 self._lock）。"""
        if self._extractor is None:
            import sherpa_onnx

            cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(
                model=str(self.model_path),
                num_threads=2,
                debug=False,
            )
            self._extractor = sherpa_onnx.SpeakerEmbeddingExtractor(cfg)
        return self._extractor

    def warmup(self) -> bool:
        if not self.ready():
            return False
        try:
            with self._lock:
                self._ensure_extractor()
            return True
        except Exception:
            log.debug("声纹模型预热失败", exc_info=True)
            return False

    @staticmethod
    def _prepare(samples):
        import numpy as np

        arr = np.asarray(samples, dtype=np.float32).reshape(-1)
        if arr.size < 1600:
            return None
        rms = float(np.sqrt(np.mean(arr * arr)))
        if rms > 1e-4:
            gain = min(6.0, 0.06 / rms)
            if gain > 1.0:
                arr = np.clip(arr * gain, -1.0, 1.0).astype(np.float32)
        return arr

    def embed(self, samples):
        """计算归一化声纹向量；模型未就绪或音频无效时返回 None。"""
        if not self.ready():
            return None
        try:
            import numpy as np

            arr = self._prepare(samples)
            if arr is None:
                return None
            with self._lock:
                extractor = self._ensure_extractor()
                stream = extractor.create_stream()
                stream.accept_waveform(SAMPLE_RATE, arr)
                stream.input_finished()
                if not extractor.is_ready(stream):
                    return None
                vec = np.asarray(extractor.compute(stream), dtype=np.float32).reshape(-1)
            norm = float(np.linalg.norm(vec))
            if vec.size < 32 or norm <= 0:
                return None
            return vec / norm
        except Exception:
            log.debug("声纹提取失败", exc_info=True)
            return None

    def similarity(self, samples, fingerprint) -> float | None:
        """返回候选语音与声纹指纹的余弦相似度；无法判定返回 None。"""
        import numpy as np

        vec = self.embed(samples)
        fp = fingerprint if hasattr(fingerprint, "shape") else decode_fingerprint(fingerprint)
        if vec is None or fp is None or vec.shape != fp.shape:
            return None
        try:
            return float(np.dot(vec, fp))
        except Exception:
            return None

    def verify(self, samples, fingerprint, threshold: float = DEFAULT_THRESHOLD) -> tuple[bool, float]:
        """声纹比对：返回 (是否通过, 相似度)。无法判定时放行，避免声纹组件异常导致完全听不到。"""
        sim = self.similarity(samples, fingerprint)
        if sim is None:
            return True, 0.0
        return sim >= float(threshold), sim

    def enroll(self, samples):
        """从一段录音生成声纹指纹：按多个时间窗取嵌入求平均，减少单段偶然性。"""
        import numpy as np

        arr = np.asarray(samples, dtype=np.float32).reshape(-1)
        if arr.size < SAMPLE_RATE:
            return None
        win = int(1.6 * SAMPLE_RATE)
        hop = int(0.8 * SAMPLE_RATE)
        vecs = []
        if len(arr) >= win:
            for start in range(0, len(arr) - win + 1, hop):
                chunk = arr[start:start + win]
                rms = float(np.sqrt(np.mean(chunk * chunk)))
                if rms < 0.004:
                    continue
                vec = self.embed(chunk)
                if vec is not None:
                    vecs.append(vec)
        if not vecs:
            vec = self.embed(arr)
            if vec is None:
                return None
            vecs = [vec]
        avg = np.mean(np.stack(vecs), axis=0)
        norm = float(np.linalg.norm(avg))
        if norm <= 0:
            return None
        return avg / norm
