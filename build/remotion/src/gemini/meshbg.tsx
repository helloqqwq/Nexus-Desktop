import React from "react";
import { useCurrentFrame } from "remotion";
import { MESH_BASE, MESH_BLOBS, MESH_GX, MESH_GY } from "./meshparams";

/**
 * 程序化“动态网格渐变”背景：
 * 以线性渐变作底，叠加 5 个缓慢漂移的高斯色斑（中心按正弦轨迹运动，颜色偏移叠加）。
 * 每帧在低分辨率 canvas 上解析求值后由浏览器双线性放大，得到平滑的网格渐变。
 * 参数来自对参考片色板/漂移节奏的全局拟合（仅几十个常量，不存储任何帧数据）。
 */
export const sampleMesh = (
  xn: number,
  yn: number,
  tSec: number,
): [number, number, number] => {
  let r = MESH_BASE[0] + MESH_GX[0] * xn + MESH_GY[0] * yn;
  let g = MESH_BASE[1] + MESH_GX[1] * xn + MESH_GY[1] * yn;
  let b = MESH_BASE[2] + MESH_GX[2] * xn + MESH_GY[2] * yn;
  for (const blob of MESH_BLOBS) {
    const cx = blob.cx + blob.ax * Math.sin(blob.w * tSec + blob.px);
    const cy = blob.cy + blob.ay * Math.sin(blob.w * tSec + blob.py);
    const dx = (xn - cx) / blob.sx;
    const dy = (yn - cy) / blob.sy;
    const w = Math.exp(-0.5 * (dx * dx + dy * dy));
    r += blob.amp[0] * w;
    g += blob.amp[1] * w;
    b += blob.amp[2] * w;
  }
  return [r, g, b];
};

const RES_X = 192;
const RES_Y = 108;

export const MeshBg: React.FC<{
  /** 全局时间（秒）；缺省使用当前 Sequence 的本地帧 / 30 */
  time?: number;
  style?: React.CSSProperties;
}> = ({ time, style }) => {
  const frame = useCurrentFrame();
  const t = time ?? frame / 30;

  const draw = (canvas: HTMLCanvasElement | null) => {
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const img = ctx.createImageData(RES_X, RES_Y);
    const data = img.data;
    let p = 0;
    for (let iy = 0; iy < RES_Y; iy++) {
      const yn = (iy / (RES_Y - 1)) * 2 - 1;
      for (let ix = 0; ix < RES_X; ix++) {
        const xn = (ix / (RES_X - 1)) * 2 - 1;
        const [r, g, b] = sampleMesh(xn, yn, t);
        data[p++] = r < 0 ? 0 : r > 255 ? 255 : r;
        data[p++] = g < 0 ? 0 : g > 255 ? 255 : g;
        data[p++] = b < 0 ? 0 : b > 255 ? 255 : b;
        data[p++] = 255;
      }
    }
    ctx.putImageData(img, 0, 0);
  };

  return (
    <canvas
      ref={draw}
      width={RES_X}
      height={RES_Y}
      style={{
        position: "absolute",
        inset: 0,
        width: "100%",
        height: "100%",
        display: "block",
        ...style,
      }}
    />
  );
};
