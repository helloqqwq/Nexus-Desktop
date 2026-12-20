import React from "react";
import { AbsoluteFill, Sequence, staticFile } from "remotion";
import { Audio } from "@remotion/media";
import { FONT_CN, TOTAL, usePromoFonts } from "./lib";
import { OpenScene } from "./scenes/open";
import { ComputerScene } from "./scenes/computer-scene";
import { LineCircle } from "./scenes/line-circle";

// Beat map — 150 BPM, one beat = 0.4s = 12f.
// 当前成片：
//   0.0– 6.8   Code. Work. Design. Done with → NEXUS 图标
//   6.8– 8.4   Building projects + 终端绿色日志
//   8.4–10.4   词云寻词 → Design Amzing page
//  10.4–14.0   build everything → i 无限复制 → 运动模糊转场
//  14.0–27.6   线头入场 → 拐弯成圆 → 圆内 Nexus 徽标与 Agent V4 → 节拍环与子 Agent 环绕旋转
//              → 20.0s 圆环收回核心、Agent V4 缩至左上角 → 五步流程介绍 → 自主规划任务列表 → 淡出
//  27.6–43.6   艺术过场 → 32.0s 平板弹性弹入（屏内 1:1 代码复刻 Nexus 主界面）→ 鼠标秒接操控，
//              运镜跟随 → 点击侧边栏启动模型电脑 → 全屏 → 模型快速操控界面 → 三拍三段缩小露出超大量
//              独立设计页面阵列 → 38.4s 撕页转场 → 39.6s 安全防护介绍（12 位密码 → 高斯模糊 → 文件夹锁上
//              → 带箭头的线头引导离开）→ 45.2s 主标收尾动画（V 4.1）→ 47.6s 独立二维码尾页 → 50.6s 结束；
//              46.6s 起压低音乐，47.6s 之后只留一丢丢声音
/* 以下帧号均为 60fps 下的输出帧（原 30fps 编排 × 2） */
const SCENES: Array<{ from: number; dur: number; C: React.FC }> = [
  { from: 0, dur: 840, C: OpenScene },
  { from: 840, dur: 816, C: LineCircle },
  { from: 1656, dur: 1380, C: ComputerScene },
];

/* 46.6s（2796）起压低；47.6s（2856）后保留 0.2 倍的一丢丢声音缓慢衰减，至 50.6s（3036）归零 */
const MUSIC_FADE_START = 2796;
const MUSIC_LOW_AT = 2856;
const MUSIC_LOW_LEVEL = 0.2;
const MUSIC_END = 3036;

/**
 * Nexus launch film — 50.6s, 2560×1440 (2K) @ 60fps.
 * 场景内容在 1920×1080 舞台内编排，外层整体放大 4/3 输出 2K；
 * 场景内部帧号以 30fps 帧为单位（60fps 下每帧取半帧），所有节拍与动效时长保持不变。
 */
export const NexusPromo: React.FC = () => {
  usePromoFonts();
  return (
    <AbsoluteFill
      style={{
        background: "#f6f8fd",
        fontFamily: FONT_CN,
        overflow: "hidden",
        width: 2560,
        height: 1440,
      }}
    >
      <Audio
        src={staticFile("promo/beat-track.wav")}
        volume={(fr) => {
          if (fr < MUSIC_FADE_START) return 1;
          if (fr < MUSIC_LOW_AT) {
            const u = (fr - MUSIC_FADE_START) / (MUSIC_LOW_AT - MUSIC_FADE_START);
            return MUSIC_LOW_LEVEL + (1 - MUSIC_LOW_LEVEL) * Math.pow(1 - u, 1.6);
          }
          const u = Math.min(1, (fr - MUSIC_LOW_AT) / (MUSIC_END - MUSIC_LOW_AT));
          return MUSIC_LOW_LEVEL * Math.pow(1 - u, 1.25);
        }}
      />
      <div
        style={{
          position: "absolute",
          left: 0,
          top: 0,
          width: 1920,
          height: 1080,
          transform: "scale(1.3333333333)",
          transformOrigin: "0 0",
        }}
      >
        {SCENES.map(({ from, dur, C }, i) => (
          <Sequence key={i} from={from} durationInFrames={dur} name={`scene-${i}`}>
            <C />
          </Sequence>
        ))}
      </div>
      <AbsoluteFill style={{ pointerEvents: "none", opacity: 0 }}>
        {TOTAL}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
