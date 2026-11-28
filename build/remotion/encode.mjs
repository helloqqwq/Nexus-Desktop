import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";

const LANG = (process.env.NEXUS_LANG || "zh").toLowerCase() === "en" ? "en" : "zh";
const SUFFIX = LANG === "en" ? "-en" : "";
const REC = path.resolve(LANG === "en" ? "rec-en" : "rec");
const FRAMES = path.join(REC, "frames");
const CFR = path.join(REC, "cfr");
const META = JSON.parse(fs.readFileSync(path.join(REC, "timeline.json"), "utf8"));
const FPS = 30;
const HOLD = 2.0;

fs.rmSync(CFR, { recursive: true, force: true });
fs.mkdirSync(CFR, { recursive: true });

const total = Math.ceil((META.duration + HOLD) * FPS);
let idx = 0;
for (let i = 0; i < total; i++) {
  const t = i / FPS;
  while (idx + 1 < META.frames.length && META.frames[idx + 1].t <= t) idx++;
  const src = path.join(FRAMES, META.frames[idx].file);
  const dst = path.join(CFR, `f_${String(i + 1).padStart(4, "0")}.png`);
  try {
    fs.linkSync(src, dst);
  } catch (e) {
    fs.copyFileSync(src, dst);
  }
}
console.log("cfr frames:", total);

const out = path.resolve(`public/demo${SUFFIX}.mp4`);
const args = [
  "-hide_banner",
  "-loglevel",
  "error",
  "-y",
  "-framerate",
  String(FPS),
  "-i",
  path.join(CFR, "f_%04d.png"),
  "-c:v",
  "libx264",
  "-preset",
  "slow",
  "-crf",
  "18",
  "-pix_fmt",
  "yuv420p",
  "-movflags",
  "+faststart",
  out,
];
const r = spawnSync("G:\\opengame\\tools\\bin\\ffmpeg.exe", args, { stdio: "inherit" });
if (r.status !== 0) process.exit(r.status || 1);
console.log("mp4:", out, (fs.statSync(out).size / 1024 / 1024).toFixed(2) + "MB");

const meta = {
  fps: FPS,
  frames: total,
  duration: total / FPS,
  marks: META.marks,
  width: META.width,
  height: META.height,
};
fs.writeFileSync(
  path.join("src", `demo-meta${SUFFIX}.ts`),
  "// 由 encode.mjs 生成，请勿手改\nexport const DEMO" +
    (LANG === "en" ? "_EN" : "") +
    " = " +
    JSON.stringify(meta, null, 2) +
    " as const;\n"
);
console.log("lang:", LANG, "meta:", meta.frames + " frames /", meta.duration.toFixed(2) + "s");
