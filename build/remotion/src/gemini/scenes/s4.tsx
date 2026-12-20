import React from "react";
import { AbsoluteFill, random, spring, useCurrentFrame, useVideoConfig } from "remotion";
import {
  DriveIcon, GmailIcon, DocsIcon, SheetsIcon, YoutubeIcon, MapsIcon,
} from "../bits";
import { MeshBg } from "../meshbg";
import { Grad } from "../fx";
import { GeminiHomeWindow, Hamburger, PlusBadge } from "../ui";
import { FONT, easeIn, easeInOut, easeOut, ramp } from "../theme";

/**
 * S4 — 全局 519–809 帧（17.30s–27.00s）
 * 局部帧 local = global - 519
 *   0–104   Gemini 首页窗口（缩小并左移出场）
 *   103–139 “It's everything” 字墙
 *   134–172 图标云 + “you know and love”
 *   163–214 白色背景大输入框逐字输入
 *   211–290 Gemini 对话界面（流式回答，25s 之后为排除区间）
 */
const kf = (f: number, pts: [number, number][]) => {
  if (f <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) {
    if (f <= pts[i][0]) {
      const [f0, v0] = pts[i - 1];
      const [f1, v1] = pts[i];
      return v0 + ((v1 - v0) * (f - f0)) / (f1 - f0);
    }
  }
  return pts[pts.length - 1][1];
};

const DISCLAIMER =
  "Sequences shortened and simulated. With Google Workspace extension enabled. Check the responses for accuracy. Availability varies by country.";

const Disclaimer: React.FC<{ full?: boolean }> = ({ full = false }) => (
  <div
    style={{
      position: "absolute",
      left: 25,
      top: 524,
      fontFamily: FONT,
      fontSize: 13,
      fontWeight: 400,
      letterSpacing: "-0.002em",
      color: "#5f6368",
      whiteSpace: "nowrap",
    }}
  >
    {full ? DISCLAIMER : "Sequences shortened and simulated."}
  </div>
);

/* ------------------------------------------------------------------ */
/* 图标云：7 个应用图标沿环绕轨迹掠过的运动数据（每帧实测 x,y,size）      */
/* ------------------------------------------------------------------ */
const AirplaneIcon: React.FC<{ size?: number }> = ({ size = 74 }) => (
  <svg width={size} height={size * (68 / 74)} viewBox="0 0 74 68" style={{ display: "block" }}>
    <ellipse cx="37" cy="34" rx="36" ry="33" fill="#4a9ae4" />
    <g transform="translate(37, 34) rotate(-42)">
      <path
        d="M0 -27 C3.2 -27 4.4 -21 4.4 -15 L4.4 -4 L23 8 L23 13.5 L4.4 6.5 L4.4 17 L13 24 L13 28 L0 24 L-13 28 L-13 24 L-4.4 17 L-4.4 6.5 L-23 13.5 L-23 8 L-4.4 -4 L-4.4 -15 C-4.4 -21 -3.2 -27 0 -27 Z"
        fill="#fff"
      />
    </g>
  </svg>
);

type TrackKey = [number, number, number, number]; // [globalFrame, x, y, size]
type IconTrack = { Comp: React.FC<{ size?: number }>; keys: TrackKey[] };

const trackAt = (keys: TrackKey[], g: number): [number, number, number] => {
  const n = keys.length;
  let a: TrackKey, b: TrackKey;
  if (g <= keys[0][0]) {
    a = keys[0]; b = keys[1];
  } else if (g >= keys[n - 1][0]) {
    a = keys[n - 2]; b = keys[n - 1];
  } else {
    let i = 0;
    while (i < n - 2 && keys[i + 1][0] < g) i++;
    a = keys[i]; b = keys[i + 1];
  }
  const t = (g - a[0]) / (b[0] - a[0]);
  return [a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t, a[3] + (b[3] - a[3]) * t];
};

const ICONS: IconTrack[] = [
  {
    Comp: DocsIcon,
    keys: [[648,266.5,526.3,98.8],[649,250.5,450.5,89.9],[650,243.5,389.0,82.2],[651,245.0,338.5,76.2],[652,251.5,295.5,73.0],[653,262.5,259.0,68.6],[654,277.5,229.0,66.1],[655,295.0,205.0,62.9],[656,314.0,185.5,60.9],[657,333.5,170.0,58.2],[658,354.0,157.0,56.4],[659,374.0,148.0,53.9],[660,394.0,140.5,52.0],[661,414.0,136.0,51.4],[662,433.0,132.5,49.5],[663,451.5,130.5,47.7],[664,469.5,129.5,47.7],[665,487.0,130.0,46.4],[666,504.0,130.5,45.9],[667,520.0,131.5,45.9],[668,535.0,133.5,45.9],[669,549.5,136.5,46.6],[670,563.0,139.0,46.4],[671,575.5,141.5,46.6],[672,587.5,143.5,46.6],[673,597.5,145.0,47.1],[674,608.5,146.5,47.7],[675,619.5,148.5,47.7],[676,631.0,150.0,48.9],[677,643.5,152.0,49.6],[678,656.5,153.5,50.2],[679,671.5,155.5,51.6],[680,689.0,158.5,53.4],[681,710.0,161.5,55.9],[682,735.0,164.5,58.4],[683,768.5,169.5,63.0],[684,815.5,174.5,70.5],[685,900.5,180.0,89.2]],
  },
  {
    Comp: SheetsIcon,
    keys: [[649,514.5,594.4,70.6],[650,453.5,572.2,79.1],[651,399.0,542.9,80.5],[652,354.5,516.0,88.4],[653,319.0,478.0,86.9],[654,292.5,439.5,83.5],[655,274.5,401.5,80.2],[656,263.5,365.0,77.2],[657,258.5,331.5,73.0],[658,259.5,300.5,70.5],[659,265.0,273.5,66.2],[660,273.0,250.0,64.3],[661,284.0,230.0,61.8],[662,296.5,212.5,59.1],[663,310.0,198.0,57.9],[664,324.5,185.5,55.2],[665,339.5,175.5,52.7],[666,355.0,167.0,51.4],[667,369.5,160.5,50.2],[668,384.0,154.5,48.4],[669,398.5,150.0,47.1],[670,412.0,146.5,45.9],[671,424.5,143.5,45.2],[672,435.5,141.5,45.2],[673,445.0,138.5,43.4],[674,455.0,135.5,43.4],[675,465.0,133.0,42.8],[676,475.5,131.0,42.1],[677,486.5,128.0,42.1],[678,497.5,125.0,42.1],[679,510.5,121.5,41.6],[680,524.5,118.0,42.1],[681,541.0,114.0,42.8],[682,559.5,108.5,42.7],[683,583.0,103.0,43.9],[684,612.5,94.5,46.3],[685,656.5,79.0,50.7],[686,745.0,36.5,65.3]],
  },
  {
    Comp: DriveIcon,
    keys: [[647,900.5,348.0,113.3],[648,835.5,407.0,104.4],[649,787.5,450.5,104.2],[650,743.0,484.5,105.0],[651,699.0,510.0,105.8],[652,652.5,521.9,98.2],[653,604.5,530.9,98.2],[654,556.5,533.7,100.4],[655,507.5,529.7,100.4],[656,460.5,520.6,102.5],[657,416.5,511.0,111.3],[658,377.5,490.0,111.1],[659,343.5,466.5,109.2],[660,315.5,439.0,106.0],[661,294.5,411.5,103.1],[662,277.5,384.5,99.4],[663,266.5,358.0,95.2],[664,260.5,333.0,90.5],[665,257.5,310.5,87.5],[666,259.5,289.0,83.4],[667,261.5,270.5,79.3],[668,267.5,254.0,76.5],[669,274.5,239.5,73.6],[670,281.5,227.5,72.5],[671,289.0,216.5,69.6],[672,296.5,207.5,66.7],[673,303.0,199.5,66.1],[674,309.5,192.0,64.9],[675,316.5,185.0,63.8],[676,323.5,178.0,61.5],[677,330.5,170.0,60.4],[678,338.5,162.5,59.8],[679,347.5,153.5,58.7],[680,356.5,145.0,57.0],[681,367.0,135.0,56.4],[682,379.5,123.5,55.2],[683,393.5,110.5,55.2],[684,410.5,94.5,54.1],[685,432.5,69.0,54.8],[686,461.0,21.0,55.6]],
  },
  {
    Comp: GmailIcon,
    keys: [[647,228.0,105.5,90.6],[648,311.0,90.0,75.0],[649,367.5,80.5,67.5],[650,413.0,76.5,65.7],[651,451.0,78.0,59.9],[652,484.5,80.5,60.0],[653,514.5,86.0,58.1],[654,542.5,93.0,59.5],[655,568.0,101.5,60.8],[656,591.5,111.5,61.4],[657,613.0,122.5,62.0],[658,633.0,133.5,62.0],[659,652.0,146.0,63.9],[660,669.0,158.5,65.7],[661,685.0,171.0,67.6],[662,700.0,184.5,68.1],[663,713.5,198.0,70.6],[664,726.0,212.0,73.8],[665,736.5,226.5,76.3],[666,745.5,240.5,77.5],[667,753.5,255.0,80.6],[668,760.0,269.5,83.1],[669,764.5,284.0,85.5],[670,768.0,298.5,89.4],[671,769.5,312.5,92.6],[672,771.0,325.5,95.7],[673,771.0,338.0,97.6],[674,771.0,351.5,102.1],[675,770.0,366.5,104.7],[676,768.5,380.5,111.9],[677,766.0,396.5,117.7],[678,762.0,417.5,121.5],[679,757.5,438.5,131.3],[680,750.5,467.5,137.7],[681,740.5,502.0,151.2],[682,724.5,554.1,170.4]],
  },
  {
    Comp: MapsIcon,
    keys: [[647,124.5,328.0,102.7],[648,191.5,252.0,82.6],[649,237.5,203.5,73.9],[650,275.5,169.5,68.7],[651,310.5,146.5,63.1],[652,342.0,130.5,62.4],[653,372.5,119.0,59.6],[654,401.5,111.0,57.0],[655,429.0,106.5,55.7],[656,454.5,105.0,54.4],[657,479.5,105.5,52.4],[658,502.0,108.0,52.6],[659,525.0,111.0,51.1],[660,545.5,116.0,51.8],[661,566.0,121.5,50.5],[662,584.5,127.5,52.8],[663,602.5,134.5,52.8],[664,620.0,142.0,52.6],[665,636.0,149.0,54.1],[666,651.5,157.5,55.4],[667,666.0,165.5,56.1],[668,680.0,174.0,56.7],[669,692.5,182.5,58.0],[670,704.0,191.0,60.8],[671,715.0,199.0,63.3],[672,725.5,206.5,64.6],[673,734.5,213.5,67.2],[674,744.5,220.5,67.2],[675,754.0,228.5,70.6],[676,764.5,236.5,72.4],[677,775.5,245.5,75.0],[678,788.5,256.0,77.0],[679,802.5,268.0,81.1],[680,819.0,282.5,87.6],[681,840.0,300.5,92.8],[682,867.0,325.0,104.1],[683,905.0,358.0,118.6],[684,955.8,413.0,125.5]],
  },
  {
    Comp: YoutubeIcon,
    keys: [[647,765.0,72.0,103.1],[648,771.5,142.5,90.9],[649,777.5,194.5,87.4],[650,781.0,237.5,86.3],[651,781.5,276.0,88.9],[652,779.0,311.5,91.4],[653,772.0,344.5,96.0],[654,761.0,375.0,102.6],[655,745.5,403.0,106.6],[656,725.5,428.0,111.1],[657,701.0,450.0,115.1],[658,672.0,468.5,118.9],[659,638.5,482.0,122.0],[660,602.5,491.0,122.0],[661,564.0,496.0,122.6],[662,524.5,495.5,121.1],[663,485.0,492.0,122.6],[664,447.0,483.5,124.6],[665,411.0,472.5,124.6],[666,378.5,458.0,124.3],[667,350.0,441.5,124.0],[668,326.0,424.5,122.3],[669,305.5,406.5,118.3],[670,288.5,389.5,116.6],[671,275.5,373.0,112.9],[672,265.0,358.5,109.7],[673,256.5,347.0,108.3],[674,249.5,335.0,105.4],[675,243.0,324.0,103.1],[676,237.5,311.5,101.7],[677,232.5,299.5,98.9],[678,227.0,286.0,97.4],[679,222.5,271.5,94.9],[680,218.0,257.0,93.4],[681,213.5,240.0,91.7],[682,210.0,220.5,90.3],[683,206.5,198.5,89.7],[684,202.5,171.5,91.4],[685,192.0,134.5,95.4],[686,150.5,62.5,117.7]],
  },
  {
    Comp: AirplaneIcon,
    keys: [[647,478.5,-11.9,59.6],[648,536.5,20.1,63.7],[649,578.5,50.0,59.2],[650,613.0,74.5,57.1],[651,641.0,98.5,55.0],[652,665.0,120.5,55.0],[653,686.5,143.0,55.0],[654,704.5,165.5,54.5],[655,720.0,186.5,57.1],[656,733.5,208.5,58.6],[657,744.5,230.5,59.7],[658,753.0,253.0,61.7],[659,758.0,274.5,64.3],[660,762.0,296.5,67.4],[661,762.0,317.5,69.4],[662,759.0,339.0,73.0],[663,752.5,359.5,76.1],[664,743.0,379.0,79.2],[665,729.5,397.0,81.8],[666,712.5,414.0,83.9],[667,692.5,428.5,87.5],[668,670.0,441.5,89.0],[669,645.0,452.0,90.5],[670,619.0,460.5,93.1],[671,593.5,467.0,95.2],[672,568.5,471.0,97.2],[673,544.5,477.0,98.3],[674,520.5,482.0,100.3],[675,495.0,486.0,102.9],[676,468.0,488.5,105.5],[677,439.0,491.5,108.6],[678,407.0,493.5,112.7],[679,371.5,494.5,118.3],[680,330.0,494.5,125.0],[681,283.0,492.5,133.2],[682,226.5,488.5,146.1],[683,155.5,481.5,164.6],[684,97.8,471.5,154.5],[685,-9.7,441.0,130.8]],
  },
];

/* ------------------------------------------------------------------ */
/* 字墙：摄影机推拉（推近→拉远）下的平铺文字阵列                        */
/* 世界模型：行距 205.5、列周期 805、字号 128；轨道按全局帧标定          */
/* ------------------------------------------------------------------ */
const WALL_FS = 129;
// 参考字距与本字体的度量差补偿：It’s 比 Figtree 默认宽约 4px/字，everything 窄约 1px/字
const IS_LS = "-0.036em";
const EV_LS = "-0.0577em";
const SPACE_W = 25; // 词间距补偿 px
// 三种由参考逐列采样归纳的渐变变体（文字按 (列+行) 奇偶交替取用）
const GRAD_P =
  "linear-gradient(90deg,#9b96da 0%,#9490d8 18%,#8380d4 28%,#a35697 36%,#aa4f86 48%,#a05888 64%,#6f6bc4 74%,#3b5abe 84%,#4a62c4 100%)";
const GRAD_M =
  "linear-gradient(90deg,#5f63bc 0%,#6f69b8 10%,#95558f 18%,#a34a7a 33%,#964f80 47%,#7a52a0 58%,#5f51b8 68%,#5d5fbe 80%,#6360bc 100%)";
const GRAD_Q =
  "linear-gradient(90deg,#3f56c6 0%,#5268c8 8%,#7b6cc0 16%,#b98cbc 24%,#c9a2c8 36%,#c9a6ce 55%,#c6acde 100%)";
const CY = 287; // 画面纵向中心（黑字中心恒定）
// 背景层横向缩放（1.0 @ f630，由 "everything" 墨宽标定）
const WKX: [number, number][] = [
  [622, 1.045], [623, 1.053], [624, 1.053], [625, 1.049], [626, 1.043], [627, 1.034],
  [628, 1.024], [629, 1.013], [630, 1.0], [631, 0.986], [632, 0.971], [633, 0.951],
  [634, 0.936], [635, 0.917], [636, 0.896], [637, 0.873], [638, 0.85], [639, 0.819],
  [640, 0.787], [641, 0.748], [642, 0.72], [643, 0.639], [644, 0.611], [645, 0.442],
  [646, 0.3],
];
// 背景层纵向缩放（行距相对 205.5，由相邻行中心距标定）
const WKY: [number, number][] = [
  [622, 0.95], [624, 0.98], [627, 0.998], [630, 1.0], [633, 1.0], [636, 0.977],
  [638, 0.945], [640, 0.89], [641, 0.835], [642, 0.781], [643, 0.708], [644, 0.56],
  [645, 0.442], [646, 0.3],
];
// 奇数行主列 "everything" 左缘的屏幕 x
const WXE: [number, number][] = [
  [622, 327], [623, 281], [624, 242], [625, 209], [626, 181], [627, 155], [628, 132],
  [629, 111], [630, 93], [631, 75], [632, 60], [633, 47], [634, 34], [635, 24], [636, 16],
  [637, 10], [638, 6], [639, 5], [640, 5], [641, 8], [642, 5], [643, 37], [644, 72],
  [645, 100], [646, 140],
];
// 列周期（屏幕像素，随透视缩短）
const WPS: [number, number][] = [
  [622, 800], [624, 802], [626, 800], [628, 790], [630, 805], [632, 800], [634, 791],
  [636, 773], [638, 743], [639, 720], [640, 696], [641, 666], [642, 613], [643, 567],
  [644, 488], [645, 360], [646, 280],
];
// 前景黑字：缩放 / 中心 x / 模糊
const WFS: [number, number][] = [
  [622, 0.85], [623, 0.855], [624, 0.87], [625, 0.935], [626, 0.978], [627, 0.99],
  [628, 0.995], [629, 0.997], [630, 0.998], [631, 0.999], [632, 1.0], [633, 1.001],
  [634, 0.999], [635, 0.995], [636, 0.985], [637, 0.973], [638, 0.957], [639, 0.939],
  [640, 0.911], [641, 0.875], [642, 0.82], [643, 0.744], [644, 0.607], [645, 0.468],
  [646, 0.3],
];
const WXC: [number, number][] = [
  [622, 606], [623, 609], [624, 612], [625, 617], [626, 618], [627, 609.5], [628, 599.5],
  [629, 591], [630, 582], [631, 570.5], [632, 565], [633, 559.5], [634, 549.5],
  [635, 545.5], [636, 541], [637, 535.5], [638, 530], [639, 524], [640, 518.5], [641, 512],
  [642, 505.5], [643, 498.5], [644, 491], [645, 483], [646, 475],
];
const WBLUR: [number, number][] = [
  [622, 5.5], [623, 4.2], [624, 3.2], [625, 2.4], [626, 1.8], [627, 1.3], [628, 0.9],
  [629, 0.5], [630, 0.25], [631, 0.15], [637, 0.15], [639, 0.35], [641, 0.6], [643, 1.1],
  [644, 1.6], [645, 2.4], [646, 3.5],
];
// 中行左侧残列（"everything" 右缘屏幕 x）
const W0L: [number, number][] = [
  [622, 202], [623, 182], [624, 168], [625, 155], [626, 144], [627, 133], [628, 124],
  [629, 116], [630, 108], [631, 100], [632, 93], [633, 88], [634, 84], [635, 81], [636, 80],
  [637, 80], [638, 81], [639, 85], [640, 92], [641, 102], [642, 118], [643, 146],
  [644, 200], [645, 255],
];
// 文案到 "everything" 起点的墨距（It’s 宽 128 + 词距 32）
const COPY_GAP = 160;
const COPY_DX = 691; // 整条文案墨宽（128+32+531）
const WALL_W = 400; // 字重（Figtree 变量字重，匹配参考笔画厚度）
const WALL_LSB = 4; // 行首左侧留白（实测，未缩放）
const INK_CY = 80; // 字号 129 时行盒内墨心 y（实测校准）
const WK_NORM = 0.983; // 背景行相对前景的基准比例（f630 实测）
const WB_BLUR: [number, number][] = [
  [622, 5.5], [623, 4.2], [624, 3.2], [625, 2.6], [626, 2.4], [630, 2.4], [640, 2.4],
  [643, 2.2], [644, 2.1], [645, 2.3],
];

const WallCopy: React.FC<{ x: number; y?: number; kx: number; ky?: number; grad: string }> = ({
  x, y = 0, kx, ky = kx, grad,
}) => (
  <div
    style={{
      position: "absolute",
      left: x - WALL_LSB * kx,
      top: y - INK_CY,
      transform: `scale(${kx}, ${ky})`,
      transformOrigin: `0px ${INK_CY}px`,
      whiteSpace: "nowrap",
      lineHeight: 1,
    }}
  >
    <span
      style={{
        fontFamily: FONT,
        fontSize: WALL_FS,
        fontWeight: WALL_W,
        backgroundImage: grad,
        WebkitBackgroundClip: "text",
        backgroundClip: "text",
        color: "transparent",
      }}
    >
      <span style={{ letterSpacing: IS_LS }}>It’s</span>
      <span style={{ letterSpacing: EV_LS, marginLeft: SPACE_W }}>everything</span>
    </span>
  </div>
);

const Heart: React.FC<{ x: number; y: number; s: number }> = ({ x, y, s }) => (
  <svg
    width={s}
    height={s}
    viewBox="0 0 24 24"
    style={{
      position: "absolute",
      left: x - s / 2,
      top: y - s / 2,
      opacity: Math.min(1, s / 6),
      display: "block",
    }}
  >
    <path
      d="M12 21 C12 21 3 14.5 3 8.5 C3 5 5.6 2.5 8.6 2.5 C10.3 2.5 11.5 3.3 12 4.6 C12.5 3.3 13.7 2.5 15.4 2.5 C18.4 2.5 21 5 21 8.5 C21 14.5 12 21 12 21 Z"
      fill="#e85c8a"
    />
  </svg>
);

/* ------------------------------------------------------------------ */
export const S4AppUI: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const L = frame;

  /* ---------------- A. 首页窗口：缩小、左移出场 ---------------- */
  const winScale = kf(L, [
    [60, 1.06], [77, 1.028], [81, 0.95], [86, 0.905], [91, 0.884],
    [96, 0.871], [100, 0.75], [102, 0.52], [104, 0.3],
  ]);
  const winDx = kf(L, [
    [60, 0], [77, 6], [81, 16], [86, 16], [91, 12], [96, -28], [100, -191], [102, -290], [104, -360],
  ]);
  const winDy = kf(L, [[60, 10], [77, 8], [86, 0], [104, 0]]);
  const winOp = L <= 104 ? ramp(L, 0, 6) * (1 - ramp(L, 101, 105)) : 0;
  const winVisible = L <= 105;

  /* ---------------- B. 字墙（全局帧 G 轨道） ---------------- */
  const G = 519 + L;
  const wallVisible = G >= 622 && G <= 645; // f646 起为图标云
  const wKx = kf(G, WKX) * WK_NORM;
  const wKy = kf(G, WKY);
  const wXe = kf(G, WXE);
  const wPs = kf(G, WPS);
  const wFs = kf(G, WFS);
  const wXc = kf(G, WXC);
  const wBlur = kf(G, WBLUR);
  const rowY = (r: number) => CY + r * 205.5 * wKy;
  // 各背景行（不含中行）的 "everything" 左缘基准 + 列索引
  const bgRows: { r: number; base: number }[] = [];
  for (let r = -3; r <= 3; r++) {
    if (r === 0) continue;
    bgRows.push({ r, base: r % 2 === 0 ? wXe - 300 * wKx : wXe });
  }
  const wallCols: { x: number; y: number; grad: string }[] = [];
  for (const row of bgRows) {
    for (let k = -4; k <= 4; k++) {
      const x = row.base - COPY_GAP * wKx + k * wPs;
      if (x > -700 * wKx - 80 && x < 1024 + 160) {
        wallCols.push({ x, y: rowY(row.r), grad: (k + row.r) & 1 ? GRAD_P : GRAD_Q });
      }
    }
  }
  // 中行（第 0 行）两侧残列（x 为 "It's" 墨左缘）
  const w0l = kf(G, W0L);
  const midLeftX = w0l - COPY_DX * wKx;
  const midRightX = 512 + 445 * wKx;
  const wbBlur = kf(G, WB_BLUR);

  /* ---------------- C. 图标云（G646–687） ---------------- */
  const cloudVisible = G >= 646 && G <= 687;
  const isPush = G === 687; // 最后一帧：图标已消失，短语推近放大虚焦
  // 中央短语 "you know and love"：逐词入场轨道（实测）
  const pScale = kf(G, [[646, 1.42], [647, 1.15], [648, 1.07], [649, 1.02], [650, 1]]);
  const pBlur = kf(G, [[646, 2.6], [647, 1.2], [648, 0.5], [649, 0.15], [650, 0]]);
  const youX = kf(G, [[646, 349], [647, 345], [649, 345], [650, 344], [653, 342]]);
  const knowX = kf(G, [[646, 485], [647, 480], [648, 452], [649, 437], [650, 430], [651, 426], [652, 424], [653, 422.5], [654, 421]]);
  const andDy = kf(G, [[649, 26], [650, 18], [651, 8], [652, 2], [653, 0]]);
  const andOp = ramp(G, 649, 651, easeOut);
  const loveOp = ramp(G, 652, 654, easeOut);
  const heartSK = kf(G, [[654, 0], [657, 1], [685, 1], [686, 1.25]]);
  const heartAX = kf(G, [[655, 617.5], [666, 621], [680, 625.5], [685, 641]]);
  const heartAY = kf(G, [[655, 278.5], [666, 247], [680, 236.5], [685, 229]]);
  const heartBX = kf(G, [[657, 632], [666, 635.5], [680, 635.5], [685, 652]]);
  const heartBY = kf(G, [[657, 283], [666, 259], [680, 251], [685, 244]]);

  /* ---------------- D. 输入框（G688–735） ---------------- */
  const PROMPT = "Summarize my recent emails from Harper Elementary School";
  // 打字节奏：由参考逐帧文字宽度反推的已输入字符数
  const TYPED: [number, number][] = [
    [688, 3], [689, 5], [690, 6], [691, 8], [692, 9], [693, 11], [694, 12], [695, 15],
    [696, 17], [697, 18], [698, 20], [702, 20], [703, 23], [704, 26], [705, 29], [706, 31],
    [707, 33], [708, 35], [711, 38], [712, 40], [713, 42], [714, 44], [715, 46], [716, 48],
    [717, 50], [718, 52], [719, 54], [720, 56],
  ];
  const typed =
    G >= 688 && G <= 720
      ? Math.min(PROMPT.length, Math.round(kf(G, TYPED)))
      : G > 720
        ? PROMPT.length
        : 0;
  const inputVisible = G >= 688 && G <= 735;
  const inputOut = ramp(G, 724, 732, easeInOut);
  const pillOp = kf(G, [[688, 0.5], [689, 0.68], [690, 0.8], [691, 0.9], [692, 0.96], [693, 1]]);
  // 胶囊左缘轨道（实测）
  const PILL_L: [number, number][] = [
    [688, 566], [689, 546], [690, 526], [691, 502], [692, 480], [693, 456], [694, 432],
    [695, 408], [696, 386], [697, 364], [698, 342], [699, 322], [700, 304], [701, 284],
    [702, 266], [703, 250], [704, 234], [705, 220], [706, 206], [707, 194], [708, 184],
    [709, 174], [710, 164], [711, 154], [712, 147], [713, 141], [714, 137], [715, 133],
    [716, 130], [717, 128], [718, 126], [719, 124], [720, 123], [721, 122], [722, 122],
    [724, 124], [726, 132],
  ];
  const pillLeft = kf(G, PILL_L);

  /* ---------------- E. 对话界面（G721 起） ---------------- */
  const uiVisible = G >= 721;
  const uiIn = ramp(G, 721, 733, easeOut);
  const streamP = ramp(G, 735, 810, (t) => t);
  const streamChars = Math.floor(streamP * 330);

  return (
    <AbsoluteFill style={{ fontFamily: FONT, overflow: "hidden", backgroundColor: "#fdfdfd" }}>
      {/* 浅色网格背景（窗口 / 字墙 / 图标云阶段），f688 硬切到白底 */}
      {L <= 168 ? (
        <AbsoluteFill>
          <MeshBg time={(519 + L) / 30} />
        </AbsoluteFill>
      ) : null}

      {/* A. Gemini 首页窗口 */}
      {winVisible ? (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
          <div
            style={{
              opacity: winOp,
              transform: `translate(${winDx}px, ${winDy}px) scale(${winScale})`,
              filter: `blur(${L >= 99 ? (L - 98) * 0.8 : 0}px)`,
            }}
          >
            <GeminiHomeWindow />
          </div>
        </AbsoluteFill>
      ) : null}
      {L <= 101 && L >= 20 ? <Disclaimer /> : null}

      {/* B. It's everything 字墙 */}
      {wallVisible ? (
        <AbsoluteFill>
          {/* 背景平铺层（虚焦） */}
          <AbsoluteFill style={{ filter: `blur(${wbBlur}px)` }}>
            {wallCols.map((c, i) => (
              <WallCopy key={i} x={c.x} y={c.y} kx={wKx} ky={wKy} grad={c.grad} />
            ))}
            {/* 中行两侧残列 */}
            <WallCopy x={midLeftX} y={CY} kx={wKx} ky={wKy} grad={GRAD_P} />
            <WallCopy x={midRightX} y={CY} kx={wKx} ky={wKy} grad={GRAD_Q} />
          </AbsoluteFill>
          {/* 前景黑字 */}
          <AbsoluteFill style={{ filter: `blur(${wBlur}px)` }}>
            <div
              style={{
                position: "absolute",
                left: wXc,
                top: CY,
                transform: `translate(-50%, -50%) translate(${-4 * wFs}px, ${-13.5 * wFs}px) scale(${wFs})`,
                fontFamily: FONT,
                fontSize: WALL_FS,
                fontWeight: WALL_W,
                lineHeight: 1,
                color: "#17161a",
                textShadow: "1.5px 2px 2.5px rgba(40,38,64,0.22)",
                whiteSpace: "nowrap",
              }}
            >
              <span style={{ letterSpacing: IS_LS }}>It’s</span>
              <span style={{ letterSpacing: EV_LS, marginLeft: SPACE_W }}>everything</span>
            </div>
          </AbsoluteFill>
        </AbsoluteFill>
      ) : null}

      {/* C. 图标云 */}
      {cloudVisible ? (
        <AbsoluteFill>
          {/* 图标（实测逐帧轨迹，G646–686） */}
          {!isPush
            ? ICONS.map((ic, i) => {
                const [x, y, size] = trackAt(ic.keys, G);
                const Icon = ic.Comp;
                return (
                  <div
                    key={i}
                    style={{
                      position: "absolute",
                      left: x,
                      top: y,
                      transform: "translate(-50%, -50%)",
                      filter: "drop-shadow(0 4px 10px rgba(70,60,130,0.10))",
                    }}
                  >
                    <Icon size={Math.round(size * 10) / 10} />
                  </div>
                );
              })
            : null}
          {/* 中央短语：你 know and love 分词组入场；G687 推近放大虚焦 */}
          <AbsoluteFill
            style={{
              transformOrigin: "510px 287px",
              transform: isPush ? "scale(2.28)" : undefined,
              filter: isPush ? "blur(3.2px)" : `blur(${pBlur}px)`,
              opacity: isPush ? 0.85 : 1,
            }}
          >
            {(
              [
                { t: "you", x: youX, op: 1, dy: 0 },
                { t: "know", x: knowX, op: 1, dy: 0 },
                { t: "and", x: 529, op: andOp, dy: andDy },
                { t: "love", x: 609, op: loveOp, dy: 0 },
              ] as { t: string; x: number; op: number; dy: number }[]
            ).map((w, i) => (
              <div
                key={i}
                style={{
                  position: "absolute",
                  left: w.x,
                  top: 287 + w.dy,
                  transform: `translateY(-50%) translateY(${-4 * pScale}px) scale(${pScale})`,
                  transformOrigin: "left center",
                  opacity: w.op,
                  fontFamily: FONT,
                  fontSize: 42.5,
                  fontWeight: 500,
                  letterSpacing: "-0.015em",
                  color: "#2c2c30",
                  whiteSpace: "nowrap",
                  lineHeight: 1,
                }}
              >
                {w.t}
              </div>
            ))}
            {/* 两颗粉色爱心 */}
            <Heart x={heartAX} y={heartAY} s={15 * heartSK} />
            <Heart x={heartBX} y={heartBY} s={9.5 * heartSK} />
          </AbsoluteFill>
        </AbsoluteFill>
      ) : null}

      {/* D. 大输入框 */}
      {inputVisible ? (
        <AbsoluteFill style={{ opacity: 1 }}>
          {G >= 688 ? <Disclaimer full /> : null}
          <div
            style={{
              position: "absolute",
              left: pillLeft,
              top: 239,
              width: 1400,
              height: 100,
              borderRadius: 50,
              background: "linear-gradient(180deg, #eef0fa 0%, #e9ecf8 100%)",
              boxShadow: "0 4px 18px rgba(80,90,140,0.06)",
              opacity: pillOp * (1 - inputOut),
              transform: `scale(${1 + inputOut * 0.35})`,
              transformOrigin: "200px 50px",
              filter: `blur(${inputOut * 4}px)`,
            }}
          >
            <div
              style={{
                position: "absolute",
                left: 32,
                top: 0,
                height: 100,
                display: "flex",
                alignItems: "center",
                fontFamily: FONT,
                fontSize: 28,
                fontWeight: 400,
                letterSpacing: "-0.012em",
                color: "#3c3c43",
                whiteSpace: "pre",
              }}
            >
              {PROMPT.slice(0, typed)}
              <span
                style={{
                  display: "inline-block",
                  width: 2.2,
                  height: 34,
                  marginLeft: 3,
                  background: "#2c2c34",
                  opacity: Math.floor(G / 13) % 2 === 0 ? 1 : 0.25,
                }}
              />
            </div>
          </div>
        </AbsoluteFill>
      ) : null}

      {/* E. Gemini 对话界面 */}
      {uiVisible ? (
        <AbsoluteFill
          style={{
            opacity: uiIn,
            transform: `scale(${1 + (1 - uiIn) * 0.08})`,
            filter: `blur(${(1 - uiIn) * 6}px)`,
            background: "#f7f8fd",
          }}
        >
          {/* 顶部 / 左侧装饰飘带 */}
          <div
            style={{
              position: "absolute",
              left: -40,
              top: -26,
              width: 520,
              height: 46,
              borderRadius: 30,
              background: "linear-gradient(90deg, rgba(120,130,245,0.8), rgba(235,150,220,0.75))",
              filter: "blur(10px)",
              transform: "rotate(-3deg)",
            }}
          />
          <div
            style={{
              position: "absolute",
              left: -34,
              top: 60,
              width: 40,
              height: 380,
              borderRadius: 24,
              background: "linear-gradient(180deg, rgba(150,140,246,0.75), rgba(120,160,250,0.5))",
              filter: "blur(8px)",
            }}
          />
          {/* 左侧栏 */}
          <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: 104, background: "#eef0fa" }}>
            <div style={{ position: "absolute", left: 62, top: 22, transform: "translate(-50%, -50%)" }}>
              <Hamburger />
            </div>
            <div style={{ position: "absolute", left: 62, top: 118, transform: "translate(-50%, -50%)" }}>
              <PlusBadge />
            </div>
          </div>
          {/* 顶栏 */}
          <div
            style={{
              position: "absolute",
              left: 160,
              top: 10,
              fontSize: 21,
              fontWeight: 500,
              color: "#3c3f4a",
              letterSpacing: "-0.01em",
            }}
          >
            Gemini <span style={{ fontSize: 11, color: "#7a7d88" }}>▾</span>
          </div>
          {/* 用户提问 */}
          <div
            style={{
              position: "absolute",
              left: 268,
              top: 101,
              width: 34,
              height: 34,
              borderRadius: 17,
              background: "radial-gradient(circle at 45% 38%, #e8b294 0%, #c98f74 46%, #6d5a52 47%, #4d4039 100%)",
              overflow: "hidden",
            }}
          >
            <div
              style={{
                position: "absolute",
                left: 7,
                top: 15,
                width: 20,
                height: 26,
                borderRadius: "10px 10px 14px 14px",
                background: "#f2f2f6",
              }}
            />
          </div>
          <div
            style={{
              position: "absolute",
              left: 320,
              top: 109,
              fontSize: 20.5,
              fontWeight: 400,
              letterSpacing: "-0.01em",
              color: "#3f3f46",
              whiteSpace: "nowrap",
            }}
          >
            {PROMPT}
          </div>
          {/* 回答区 */}
          <div style={{ position: "absolute", left: 303, top: 237, transform: "translateY(-50%)" }}>
            <svg width="18" height="18" viewBox="0 0 24 24">
              <path
                d="M12 1 C13 8.5 15.5 11 23 12 C15.5 13 13 15.5 12 23 C11 15.5 8.5 13 1 12 C8.5 11 11 8.5 12 1 Z"
                fill="#5b7bef"
              />
            </svg>
          </div>
          <div
            style={{
              position: "absolute",
              left: 343,
              top: 215,
              width: 278,
              height: 58,
              borderRadius: 29,
              background: "#eef0fa",
              display: "flex",
              alignItems: "center",
              paddingLeft: 26,
              boxSizing: "border-box",
              gap: 34,
            }}
          >
            <span style={{ fontSize: 23, fontWeight: 500, letterSpacing: "-0.015em", color: "#1b1b20" }}>
              Google Workspace
            </span>
            <span style={{ fontSize: 12, color: "#3c3c46" }}>▾</span>
          </div>
          {/* 流式回答（极小字） */}
          <div
            style={{
              position: "absolute",
              left: 358,
              top: 296,
              width: 420,
              fontSize: 10,
              lineHeight: 1.6,
              color: "#5f6368",
              whiteSpace: "pre-wrap",
            }}
          >
            {streamChars > 0 ? "You have two recent emails from Harper Elementary. ".slice(0, Math.min(48, streamChars)) : ""}
          </div>
          <Disclaimer />
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
