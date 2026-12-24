"""构建 Nexus 发行产物：分体式绿色包 + NSIS 安装包 + 双语 README。

用法（Windows）：
    python build\\build_release.py             # 全量：PyInstaller + 字节码外置 + 安装包
    python build\\build_release.py --skip-build  # 复用已有 dist\\Nexus，只重做产物
"""
from __future__ import annotations

import argparse
import ast
import compileall
import hashlib
import os
import re
import shutil
import subprocess
import sys
import zipfile
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist" / "Nexus"
WORK = ROOT / "build" / "work"
SPEC = ROOT / "build" / "spec" / "Nexus.spec"
LAUNCHER = ROOT / "build" / "launcher.py"
APP = ROOT / "app"
RELEASE = ROOT / "release"
INSTALLER = ROOT / "build" / "installer"
MAKENSIS = Path(
    os.environ.get("MAKENSIS")
    or shutil.which("makensis")
    or r"C:\Program Files (x86)\NSIS\makensis.exe"
)

# 仅用于开发/自检、不随发行版分发的内置插件
RELEASE_EXCLUDED_PLUGINS = ("core-usage",)


def version() -> str:
    text = (APP / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r'__version__\s*=\s*["\']([^"\']+)', text)
    return m.group(1) if m else "0.0.0"


def log(message: str) -> None:
    print(f"\n=== {message} ===", flush=True)


def run(cmd: list[str]) -> None:
    print(">", subprocess.list2cmdline(cmd), flush=True)
    subprocess.run(cmd, cwd=str(ROOT), check=True)


def reset(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)


def generate_bundle_imports() -> None:
    """扫描 app 源码里的 import，生成仅供 PyInstaller 收集依赖的清单。

    EXE 只分析 launcher.py，而业务代码在外部 lib\\app，PyInstaller 看不到
    app 用到的标准库/第三方模块；这里把清单生成成一个空调用模块，让
    PyInstaller 把 sqlite3、cryptography 等一并打进 _internal。
    """
    names: set[str] = set()
    for path in APP.rglob("*.py"):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.level or not node.module:
                    continue
                names.add(node.module)
                # from PIL import ImageGrab 这类子模块也要收集，
                # 否则分体式打包会漏掉 PIL.ImageGrab，截图接口返回“缺少截图组件”。
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    candidate = f"{node.module}.{alias.name}"
                    try:
                        if find_spec(candidate) is not None:
                            names.add(candidate)
                    except (ImportError, ModuleNotFoundError, ValueError):
                        pass
    top = {name for name in names
           if name.split(".")[0] not in ("app", "__future__")}
    lines = [
        '"""构建时自动生成：仅供 PyInstaller 收集依赖，运行时不执行。"""',
        "",
        "",
        "def collect() -> None:",
    ]
    for name in sorted(top):
        lines.append(f"    import {name}  # noqa: F401")
    target = ROOT / "build" / "bundle_imports.py"
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"依赖清单：{len(top)} 个模块 -> {target}", flush=True)


def write_version_info(ver: str) -> Path:
    """生成 PyInstaller 版本资源文件，让 Nexus.exe 的属性面板显示真实版本。"""
    parts = re.findall(r"\d+", ver)
    nums = [int(p) for p in parts[:4]] or [0]
    nums += [0] * (4 - len(nums))
    quad = ", ".join(str(n) for n in nums)
    target = ROOT / "build" / "spec" / "version_info.txt"
    target.write_text(
        "VSVersionInfo(\n"
        "  ffi=FixedFileInfo(\n"
        f"    filevers=({quad}),\n"
        f"    prodvers=({quad}),\n"
        "    mask=0x3f,\n"
        "    flags=0x0,\n"
        "    OS=0x40004,\n"
        "    fileType=0x1,\n"
        "    subtype=0x0,\n"
        "    date=(0, 0)\n"
        "  ),\n"
        "  kids=[\n"
        "    StringFileInfo([\n"
        "      StringTable('080404B0', [\n"
        "        StringStruct('CompanyName', 'donghai'),\n"
        "        StringStruct('FileDescription', 'Nexus 桌面智能助手'),\n"
        f"        StringStruct('FileVersion', '{ver}'),\n"
        "        StringStruct('InternalName', 'Nexus'),\n"
        "        StringStruct('OriginalFilename', 'Nexus.exe'),\n"
        "        StringStruct('ProductName', 'Nexus'),\n"
        f"        StringStruct('ProductVersion', '{ver}'),\n"
        "        StringStruct('LegalCopyright', 'Copyright (c) 2026 donghai')])\n"
        "    ]),\n"
        "    VarFileInfo([VarStruct('Translation', [0x0804, 1200])])\n"
        "  ]\n"
        ")\n",
        encoding="utf-8",
    )
    print(f"版本资源：{ver} -> {target}", flush=True)
    return target


def build_pyinstaller() -> None:
    log("PyInstaller 分体式构建")
    write_version_info(version())
    generate_bundle_imports()
    run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "--distpath", str(ROOT / "dist"), "--workpath", str(WORK),
         str(SPEC)])


def prune_bundle() -> None:
    """删掉运行时用不到的数据，避免把整包体积撑大。

    - Pythonwin：pywin32 自带的 MFC 图形界面，附带 5.4MB mfc140u.dll，未被使用；
    - pypinyin / Cython / gevent：本机其它项目带入的间接依赖；
    - tcl/tk 的时区库、示例与消息目录：Nexus 只用 tkinter 画一次框选蒙层。
    """
    targets = [
        "_internal/Pythonwin",
        "_internal/pypinyin",
        "_internal/Cython",
        "_internal/gevent",
        "_internal/_tcl_data/tzdata",
        "_internal/_tcl_data/msgs",
        "_internal/_tcl_data/opt0.4",
        "_internal/_tcl_data/http1.0",
        "_internal/_tk_data/msgs",
    ]
    saved = 0
    for rel in targets:
        path = DIST / rel
        if not path.exists():
            continue
        if path.is_dir():
            saved += sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
            shutil.rmtree(path, ignore_errors=True)
        else:
            saved += path.stat().st_size
            path.unlink()
    if saved:
        print(f"已裁剪无用数据：{saved / 1048576:.1f} MB", flush=True)


def stage_bytecode() -> None:
    """把 app 源码编译成 .pyc 放到 lib/app，并删除 .py，确保不随包分发源码。"""
    log("外置业务字节码 lib\\app")
    lib_app = DIST / "lib" / "app"
    reset(DIST / "lib")
    shutil.copytree(
        APP, lib_app,
        ignore=shutil.ignore_patterns("__pycache__", "web", "*.pyc"),
    )
    ok = compileall.compile_dir(str(lib_app), legacy=True, force=True, quiet=1)
    if not ok:
        raise SystemExit("字节码编译失败")
    removed = 0
    for path in lib_app.rglob("*.py"):
        path.unlink()
        removed += 1
    pyc = list(lib_app.rglob("*.pyc"))
    if not pyc:
        raise SystemExit("lib\\app 中没有生成任何 .pyc")
    if list(lib_app.rglob("*.py")):
        raise SystemExit("lib\\app 中仍残留 .py 源码")
    print(f"已编译 {len(pyc)} 个 .pyc，删除 {removed} 个 .py", flush=True)


def sync_web_assets() -> None:
    """把最新前端资源同步进 dist，保证 --skip-build 也不会漏掉前端改动。"""
    src = APP / "web"
    dest = DIST / "_internal" / "app" / "web"
    if not src.is_dir():
        return
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    print(f"已同步前端资源：{dest}", flush=True)


def sync_skill_assets() -> None:
    """把最新内置技能同步进 dist，保证 --skip-build 也不会漏掉技能改动。"""
    src = APP / "skills"
    dest = DIST / "_internal" / "app" / "skills"
    if not src.is_dir():
        return
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    print(f"已同步内置技能：{dest}", flush=True)


def drop_release_excluded_plugins() -> None:
    """发行版不打包仅用于测试的内置插件（如成本审计）。"""
    base = DIST / "lib" / "app" / "plugins"
    for name in RELEASE_EXCLUDED_PLUGINS:
        target = base / name
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
            print(f"已排除仅测试用途的插件：{name}", flush=True)


def render_readme(ver: str) -> None:
    log("生成双语 README.html")
    import markdown

    md_path = ROOT / "README.md"
    body = markdown.markdown(
        md_path.read_text(encoding="utf-8"),
        extensions=["tables", "fenced_code", "sane_lists"],
    )
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Nexus {ver} - 使用说明 / Read Me</title>
<style>
  :root {{ color-scheme: light; }}
  body {{
    margin: 0; padding: 40px 24px 64px;
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", system-ui, sans-serif;
    font-size: 15px; line-height: 1.75; color: #1f2328; background: #f6f8fb;
  }}
  main {{ max-width: 900px; margin: 0 auto; background: #fff; border-radius: 14px;
         padding: 40px 48px; box-shadow: 0 8px 32px rgba(20, 40, 80, .08); }}
  h1 {{ font-size: 30px; margin: 0 0 8px; color: #0b2a5b; }}
  h2 {{ font-size: 22px; margin: 36px 0 12px; padding-bottom: 8px;
        border-bottom: 1px solid #e6ebf2; color: #123a77; }}
  h3 {{ font-size: 17px; margin: 24px 0 8px; }}
  a {{ color: #1a63c9; }}
  code {{ font-family: Consolas, "Cascadia Mono", monospace; background: #f0f3f8;
          padding: 2px 6px; border-radius: 4px; font-size: 13px; }}
  pre {{ background: #0f172a; color: #e6edf7; padding: 16px 18px; border-radius: 10px;
         overflow: auto; }}
  pre code {{ background: none; color: inherit; padding: 0; }}
  table {{ width: 100%; border-collapse: collapse; margin: 12px 0 20px; }}
  th, td {{ border: 1px solid #e2e8f0; padding: 8px 12px; text-align: left; }}
  th {{ background: #f2f6fc; }}
  blockquote {{ margin: 12px 0; padding: 10px 16px; background: #f3f8ff;
                border-left: 4px solid #4b8bf4; color: #33475f; }}
  hr {{ border: none; border-top: 1px solid #e6ebf2; margin: 28px 0; }}
  .lang {{ display: inline-block; margin-right: 10px; }}
</style>
</head>
<body><main>
{body}
</main></body>
</html>
"""
    (ROOT / "README.html").write_text(html, encoding="utf-8")


def copy_docs() -> None:
    """把发行必需的说明与许可证文件放进产物根目录（MITNC-1.0 要求随附版权与许可声明）。"""
    for name in ("README.md", "README.html", "LICENSE", "THIRD_PARTY_NOTICES.md"):
        src = ROOT / name
        if src.is_file():
            shutil.copy2(src, DIST / name)


def _user_data_files(out_dir: Path) -> int:
    total = 0
    for name in ("data", "Plugins", "GameData"):
        path = out_dir / name
        if path.exists():
            total += sum(1 for p in path.rglob("*") if p.is_file())
    return total


def validate_dist(root: Path | None = None) -> None:
    """验证分体式入口与关键字节码；发布目录复制完成后也必须复验。"""
    base = root or DIST
    required = [
        base / "Nexus.exe",
        base / "lib" / "app" / "main.pyc",
        base / "lib" / "app" / "core" / "sandbox.pyc",
        base / "lib" / "app" / "core" / "sandbox_agent.pyc",
        base / "lib" / "app" / "core" / "cdp.pyc",
        base / "lib" / "app" / "core" / "sandbox_browser.pyc",
        base / "lib" / "app" / "core" / "sandbox_input.pyc",
        base / "lib" / "app" / "core" / "sandbox_view.pyc",
        base / "lib" / "app" / "core" / "sandbox_stream.pyc",
        base / "lib" / "app" / "core" / "sandbox_video.pyc",
        base / "lib" / "app" / "core" / "window_diagnostics.pyc",
        base / "lib" / "app" / "core" / "computer_runtime.pyc",
        base / "lib" / "app" / "core" / "tools" / "sandbox_tools.pyc",
        base / "_internal" / "app" / "web" / "index.html",
    ]
    missing = [str(path.relative_to(base)) for path in required if not path.is_file()]
    if missing:
        raise SystemExit("构建产物不完整，已停止继续发布：" + "；".join(missing))
    pyc_count = len(list((base / "lib" / "app").rglob("*.pyc")))
    if pyc_count < 60:
        raise SystemExit(f"业务字节码数量异常：{pyc_count}，已停止继续发布")
    print(f"产物完整性校验通过：{pyc_count} 个 pyc（{base}）", flush=True)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _copy_if_changed(src: Path, dest: Path) -> bool:
    """内容相同的锁定文件跳过；否则复制。不在复制前删除目标目录。"""
    if dest.is_file() and dest.stat().st_size == src.stat().st_size:
        try:
            if _sha256_file(src) == _sha256_file(dest):
                return False
        except OSError:
            pass
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return True


def _sync_release_tree(src: Path, dest: Path) -> None:
    """先完整复制新文件，再删除源中已不存在的旧文件，避免中途清空 lib。"""
    source_files = {p.relative_to(src): p for p in src.rglob("*") if p.is_file()}
    for rel, path in sorted(source_files.items(), key=lambda item: str(item[0])):
        _copy_if_changed(path, dest / rel)
    source_rels = set(source_files)
    if dest.exists():
        for path in sorted(dest.rglob("*"), key=lambda p: len(p.parts), reverse=True):
            if path.is_file() and path.relative_to(dest) not in source_rels:
                path.unlink()
        for path in sorted(dest.rglob("*"), key=lambda p: len(p.parts), reverse=True):
            if path.is_dir() and not any(path.iterdir()):
                path.rmdir()


def build_portable(ver: str) -> Path:
    """就地更新绿色包，data 与 Plugins 原地不动（绝不删除用户数据）。"""
    log("生成绿色包")
    out_dir = RELEASE / f"Nexus-Portable-{ver}"
    out_dir.mkdir(parents=True, exist_ok=True)
    kept = _user_data_files(out_dir)
    expected: set[str] = {"portable.flag"}
    try:
        for src in DIST.iterdir():
            if src.name in ("data", "Plugins", "GameData"):
                continue
            expected.add(src.name)
            dest = out_dir / src.name
            if src.is_dir():
                _sync_release_tree(src, dest)
            else:
                _copy_if_changed(src, dest)
        # 仅清理本次发行目录中已被移除的顶层条目；用户目录永不参与。
        for entry in out_dir.iterdir():
            if entry.name in ("data", "Plugins", "GameData") or entry.name in expected:
                continue
            if entry.is_dir():
                shutil.rmtree(entry)
            else:
                entry.unlink()
    except OSError as e:
        raise SystemExit(
            f"无法更新绿色包文件，请关闭正在运行的 Nexus 后重试：{e}") from e
    (out_dir / "portable.flag").write_text("", encoding="utf-8")
    zip_path = RELEASE / f"Nexus-Portable-{ver}.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in sorted(out_dir.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(out_dir)
            if rel.parts and rel.parts[0] in ("data", "Plugins", "GameData"):
                continue
            zf.write(path, path.relative_to(out_dir.parent))
    print(f"绿色包：{out_dir}\n压缩包：{zip_path}", flush=True)
    if kept:
        after = _user_data_files(out_dir)
        print(f"已保留用户数据：{after}/{kept} 个文件（配置、密钥、会话与插件仍可继续使用）", flush=True)
    return zip_path


def build_installer(ver: str) -> Path:
    log("生成 NSIS 安装包")
    if not MAKENSIS.exists():
        raise SystemExit(f"找不到 NSIS：{MAKENSIS}")
    nsi = INSTALLER / "Nexus.nsi"
    data = nsi.read_bytes()
    if not data.startswith(b"\xef\xbb\xbf"):
        nsi.write_bytes(b"\xef\xbb\xbf" + data)
    stage = INSTALLER / "files"
    reset(stage)
    shutil.copytree(DIST, stage / "Nexus")
    # version.txt 只由 NSIS 最后一个 Section 写入，作为“全部文件已落盘”的完成标记；
    # 若随 File /r 一起复制，它会在文件还没拷完时提前出现，导致更新器过早重启。
    (stage / "Nexus" / "version.txt").unlink(missing_ok=True)
    out = RELEASE / f"Nexus-Setup-{ver}.exe"
    if out.exists():
        out.unlink()
    run([str(MAKENSIS), "/V2",
         f"/DSTAGE={stage}", f"/DVERSION={ver}", f"/DOUTFILE={out}",
         str(INSTALLER / "Nexus.nsi")])
    print(f"安装包：{out}", flush=True)
    return out


def write_checksums(paths: list[Path]) -> None:
    lines = []
    for path in paths:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {path.name}")
    (RELEASE / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="构建 Nexus 发行产物")
    parser.add_argument("--skip-build", action="store_true",
                        help="跳过 PyInstaller，复用 dist\\Nexus")
    args = parser.parse_args()
    ver = version()
    RELEASE.mkdir(parents=True, exist_ok=True)
    if not args.skip_build:
        build_pyinstaller()
    if not DIST.exists():
        raise SystemExit("dist\\Nexus 不存在，请先运行完整构建")
    prune_bundle()
    stage_bytecode()
    sync_web_assets()
    sync_skill_assets()
    drop_release_excluded_plugins()
    render_readme(ver)
    copy_docs()
    # 更新器靠这个文件判断安装是否完成（绿色版原地升级没有注册表版本号）。
    (DIST / "version.txt").write_text(f"{ver}\n", encoding="utf-8")
    validate_dist()
    zip_path = build_portable(ver)
    setup = build_installer(ver)
    write_checksums([setup, zip_path])
    log("完成")
    print(f"版本：{ver}\n安装包：{setup}\n绿色包：{zip_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
