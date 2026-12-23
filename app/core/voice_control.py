"""Windows 灵动岛语音控制：持续监听模式的麦克风采集与自动分句。

麦克风在一次会话内保持常开、不会自动结束：
- 监测态：持续保留一小段预录缓冲；检测到用户持续发声达到触发时长后回调
  on_speech_start（灵动岛切到聆听波浪、模型执行中则触发打断），进入录音态；
- 录音态：收集当前这一句，期间按固定间隔把新增音频交给 on_partial 做实时转写；
  用户停顿（静音达到 SILENCE_SECONDS）或手动 finish() 后回调 on_audio(samples)
  交给本地识别，随后自动回到监测态等待下一句指令；
- 会话只在 cancel() 时结束（用户点击结束/隐藏灵动岛/退出程序）。
"""
from __future__ import annotations

import logging
import math
import threading
import time
from collections import deque
from typing import Callable

log = logging.getLogger("nexus.voice_control")

SAMPLE_RATE = 16000
BLOCK = 1024
# 音量（0~1，沿用现有语音输入的 RMS 映射公式）与语音判定
SPEECH_ON = 0.06                # 电平绝对下限（只挡极弱声音，真正门限看相对底噪抬升）
SPEECH_TRIGGER_SECONDS = 0.22   # 监测态下累计发声达到该时长才判定开始说话，过滤短促杂音
SPEECH_RMS_MIN = 0.003          # RMS 绝对下限：挡掉数字静音与极微弱底噪
SPEECH_DECAY = 0.8              # 监测态非语音块对发声累计的衰减倍率（字间停顿不立刻清零）
NOISE_MARGIN_ON = 0.06          # 开口门限 = max(SPEECH_ON, 环境底噪 + 该余量)
PRE_ROLL_SECONDS = 0.40         # 语音起点前保留的音频，避免吃掉开头（同时保证打断时保留已说出的内容）
MIN_SPEECH_SECONDS = 0.12
SILENCE_SECONDS = 1.05          # 一句话后的静音停顿阈值：达到即判定这一句说完
BARGE_SILENCE_SECONDS = 0.42    # 模型思考/执行中（需要打断）：更短的停顿判定，让「停」等打断尽快生效
MAX_SECONDS = 18.0              # 单句话最长时长
COOLDOWN_SECONDS = 0.25         # 一句结束后短暂冷却，避免尾音再次触发
# 实时转写：录音期间每 0.85 秒把尚未识别的片段交给 on_partial，用于气泡实时显示
PARTIAL_INTERVAL = 0.85
PARTIAL_MIN_SAMPLES = 8000


class SpeechGate:
    """相对环境底噪的自适应语音门限。

    门限 = max(绝对下限, 最近窗口的环境底噪 + 余量)：低增益/远场小声说话只要明显高于当前
    底噪就能触发；持续的风扇/空调/键盘底噪会被自动纳入底噪估计，不会一直被当成说话。
    录音阶段调用方传 update=False 冻结底噪估计，避免说话本身抬高门限切断句子。
    """

    def __init__(self, speech_on: float = SPEECH_ON, rms_min: float = SPEECH_RMS_MIN,
                 margin: float = NOISE_MARGIN_ON, window_seconds: float = 1.5,
                 warmup_blocks: int = 2):
        self.speech_on = speech_on
        self.rms_min = rms_min
        self.margin = margin
        self._levels: deque = deque(maxlen=max(8, int(window_seconds * SAMPLE_RATE / BLOCK)))
        self._warmup = max(1, int(warmup_blocks))
        self._ready = False

    def observe(self, rms: float, update: bool = True) -> tuple[float, bool]:
        level = min(1.0, max(0.0, (float(rms) * 14.0) ** 0.8))
        if update:
            self._levels.append(level)
            if not self._ready and len(self._levels) >= self._warmup:
                self._ready = True
        if not self._levels:
            return level, False
        ordered = sorted(self._levels)
        cut = max(1, len(ordered) // 4)
        floor = sum(ordered[:cut]) / cut
        on_thr = max(self.speech_on, floor + self.margin)
        is_speech = bool(self._ready and level >= on_thr and rms >= self.rms_min)
        return level, is_speech


class VoiceControlCapture:
    """持续监听式语音控制会话：一台麦克风常开，自动切分每一句话。"""

    def __init__(self, on_level: Callable[[float], None],
                 on_audio: Callable[[object], None],
                 on_speech_start: Callable[[], None] | None = None,
                 on_error: Callable[[str], None] | None = None,
                 on_partial: Callable[[object], None] | None = None):
        self._on_level = on_level
        self._on_audio = on_audio
        self._on_speech_start = on_speech_start
        self._on_error = on_error
        self._on_partial = on_partial
        self._lock = threading.Lock()
        self._chunks: list = []          # 当前这句话的音频块
        self._recording = False          # 是否正处于录音态
        self._utter_gen = 0              # 句子代次：每次开始新句子递增，防止实时转写串句
        self._partial_done = 0
        self._stream = None
        self._thread: threading.Thread | None = None
        self._partial_thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._live_stop = threading.Event()
        self._cancelled = threading.Event()
        self._force_finish = threading.Event()
        self.last_speech_seconds = 0.0   # 上一句的有效发声时长（用于打断的多级门控）
        self._barge_mode = False         # 模型思考/执行中：更灵敏的门限与更短的句尾停顿

    def start(self) -> tuple[bool, str]:
        try:
            import sounddevice as sd
        except ImportError:
            return False, "缺少录音组件，无法使用语音控制"
        try:
            stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1,
                                    dtype="float32", blocksize=BLOCK)
            stream.start()
        except Exception as exc:
            log.warning("语音控制麦克风启动失败：%s", exc)
            return False, "无法启动麦克风，请检查系统麦克风权限"
        self._stream = stream
        self._chunks = []
        self._recording = False
        self._utter_gen = 0
        self._partial_done = 0
        self._stop.clear()
        self._cancelled.clear()
        self._force_finish.clear()
        self._live_stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name="nexus-voice-control")
        self._thread.start()
        if self._on_partial is not None:
            self._partial_thread = threading.Thread(target=self._partial_run, daemon=True,
                                                    name="nexus-voice-partial")
            self._partial_thread.start()
        return True, ""

    def finish(self) -> None:
        """手动结束当前这一句（录音态立即进入识别；监测态无效果，不会结束会话）。"""
        self._force_finish.set()

    def cancel(self) -> None:
        """结束整个持续监听会话，不触发任何识别回调。"""
        self._cancelled.set()
        self._force_finish.set()
        self._stop.set()

    def set_barge_mode(self, on: bool) -> None:
        """模型思考/执行中打开打断模式：句尾停顿更短、门限更灵敏，说话后尽快进入识别与打断。"""
        self._barge_mode = bool(on)

    @property
    def active(self) -> bool:
        t = self._thread
        return bool(t and t.is_alive() and not self._cancelled.is_set())

    @property
    def recording(self) -> bool:
        """当前是否正在录一句话（用于待命/唤醒聆听的超时收起判断，避免把正在说的话当成沉默）。"""
        return bool(self._recording)

    def _partial_run(self) -> None:
        """录音态下定时把当前句子新增音频交给 on_partial 做实时识别（不阻塞采集线程）。"""
        try:
            import numpy as np
        except ImportError:
            return
        while not self._live_stop.wait(PARTIAL_INTERVAL):
            if self._cancelled.is_set():
                break
            with self._lock:
                if not self._recording:
                    continue
                gen = self._utter_gen
                chunks = list(self._chunks)
                done = self._partial_done
            if not chunks:
                continue
            try:
                samples = np.concatenate(chunks).reshape(-1)
            except Exception:
                continue
            total = len(samples)
            if total - done < PARTIAL_MIN_SAMPLES:
                continue
            pending = samples[done:].copy()
            with self._lock:
                if gen != self._utter_gen or not self._recording:
                    continue
                self._partial_done = total
            try:
                self._on_partial(pending)
            except Exception:
                log.debug("实时语音片段回调失败", exc_info=True)

    def _run(self) -> None:
        try:
            import numpy as np
        except ImportError:
            self._emit_error("缺少音频处理组件")
            self._close()
            return
        stream = self._stream
        pre_blocks: deque = deque()
        pre_max = max(1, int(math.ceil(PRE_ROLL_SECONDS * SAMPLE_RATE / BLOCK)))
        monitoring = True                # True=监测态（持续聆听等待开口），False=录音态
        speech_run = 0.0                 # 监测态下连续发声累计时长
        cooldown = 0.0                   # 一句结束后的短暂冷却
        speech_time = 0.0                # 当前句有效发声时长
        silence = 0.0                    # 当前句尾部静音累计时长
        utt_start = 0.0
        gate = SpeechGate()
        # 打断模式专用：更灵敏的自适应门限，轻声/远场说「停」也能触发
        barge_gate = SpeechGate(speech_on=0.045, rms_min=0.002, margin=0.045)
        try:
            while not self._stop.is_set() and stream is not None:
                try:
                    data, _overflow = stream.read(BLOCK)
                except Exception as exc:
                    log.debug("语音控制读取失败：%s", exc)
                    break
                mono = np.asarray(data, dtype=np.float32).reshape(-1)
                try:
                    rms = float(np.sqrt(np.mean(mono * mono)))
                except Exception:
                    rms = 0.0
                # 监测态更新底噪估计；录音态冻结底噪，避免说话本身抬高门限
                active_gate = barge_gate if self._barge_mode else gate
                level, is_speech = active_gate.observe(rms, update=monitoring)
                try:
                    self._on_level(level)
                except Exception:
                    pass
                now = time.perf_counter()
                dur = len(mono) / float(SAMPLE_RATE)

                if monitoring:
                    # 监测态：维护预录缓冲，等待用户开口；非语音块只按较小系数衰减累计时长，
                    # 远场小声说话的字间停顿不会被立刻清零
                    pre_blocks.append(mono.copy())
                    if len(pre_blocks) > pre_max:
                        pre_blocks.popleft()
                    if cooldown > 0.0:
                        cooldown -= dur
                        speech_run = 0.0
                        continue
                    if is_speech:
                        speech_run += dur
                    else:
                        speech_run = max(0.0, speech_run - dur * SPEECH_DECAY)
                    if speech_run >= SPEECH_TRIGGER_SECONDS:
                        # 判定开口：预录 + 当前块作为这一句的开头
                        monitoring = False
                        speech_run = 0.0
                        # 触发前已经持续发声达到触发时长，计入本句有效发声，避免短词（如「小白」）末尾不足最小发声时长
                        speech_time = max(dur, SPEECH_TRIGGER_SECONDS)
                        silence = 0.0
                        utt_start = now
                        with self._lock:
                            self._chunks = list(pre_blocks)
                            self._recording = True
                            self._utter_gen += 1
                            self._partial_done = 0
                        self._force_finish.clear()
                        pre_blocks.clear()
                        if self._on_speech_start is not None:
                            try:
                                self._on_speech_start()
                            except Exception:
                                log.debug("语音开始回调失败", exc_info=True)
                    continue

                # 录音态：收集当前这一句，检测停顿结束；任何非语音块都累计停顿，
                # 确保环境底噪存在时一句话也能正常结束，而不是卡到最长时长
                with self._lock:
                    self._chunks.append(mono.copy())
                if is_speech:
                    speech_time += dur
                    silence = 0.0
                else:
                    silence += dur
                elapsed = now - utt_start
                forced = self._force_finish.is_set()
                need_silence = BARGE_SILENCE_SECONDS if self._barge_mode else SILENCE_SECONDS
                if not ((speech_time >= MIN_SPEECH_SECONDS and silence >= need_silence)
                        or elapsed >= MAX_SECONDS or forced):
                    continue
                # 这一句说完（停顿/超时/手动）：取出整句音频并回到监测态继续听下一句
                with self._lock:
                    chunks = list(self._chunks)
                    self._chunks = []
                    self._recording = False
                    self._partial_done = 0
                self._force_finish.clear()
                monitoring = True
                speech_run = 0.0
                cooldown = COOLDOWN_SECONDS
                if chunks:
                    samples = np.concatenate(chunks).reshape(-1)
                    if len(samples) >= int(0.10 * SAMPLE_RATE):
                        self.last_speech_seconds = float(speech_time)
                        try:
                            self._on_audio(samples)
                        except Exception:
                            log.exception("语音控制音频回调失败")
        finally:
            self._live_stop.set()
            with self._lock:
                self._recording = False
            self._close()

    def _emit_error(self, message: str) -> None:
        if self._on_error:
            try:
                self._on_error(message)
            except Exception:
                pass

    def _close(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass
