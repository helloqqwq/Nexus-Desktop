# -*- mode: python ; coding: utf-8 -*-
import os

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

_CONSOLE = bool(os.environ.get("NEXUS_CONSOLE"))
_NAME = "NexusDebug" if _CONSOLE else "Nexus"

# PyInstaller 在 spec 命名空间里注入 SPECPATH（本文件所在目录）。
# 从 build/spec 回到仓库根目录，保证换机器、换盘符也能直接构建。
_SPEC_DIR = globals().get("SPECPATH") or os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(_SPEC_DIR, "..", ".."))

# 版本资源由 build_release.py 在构建前生成；直接跑 PyInstaller 时缺省不写。
_VERSION_FILE = os.path.join(_SPEC_DIR, "version_info.txt")
if not os.path.exists(_VERSION_FILE):
    _VERSION_FILE = None

hiddenimports = ['uiautomation', 'comtypes.gen', 'tkinter', '_tkinter', 'tkinter.constants',
                 'webview.platforms.winforms', 'pystray._win32',
                 'cryptography.hazmat.primitives.ciphers.aead']
hiddenimports += collect_submodules('uiautomation')
# Argon2 的 CFFI 后端与 ABI 扩展不能只靠业务代码里的延迟导入扫描。
hiddenimports += collect_submodules('argon2')
hiddenimports += collect_submodules('argon2_cffi_bindings')
_argon_datas, _argon_binaries, _argon_imports = collect_all('argon2_cffi_bindings')

datas = [(os.path.join(ROOT, 'app', 'web'), 'app/web'),
         (os.path.join(ROOT, 'app', 'skills'), 'app/skills')]
binaries = []
datas += _argon_datas
binaries += _argon_binaries
hiddenimports += _argon_imports
for pkg in ('sherpa_onnx', 'sounddevice', '_sounddevice_data', 'winpty'):
    pkg_datas, pkg_binaries, pkg_imports = collect_all(pkg)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_imports

# 办公文档依赖：只收模板等数据文件，不要 collect_all（会扫到 pandas/表提取，
# 进而把 matplotlib / torch 整条依赖链拖进包里）。
for pkg in ('docx', 'pptx', 'openpyxl'):
    datas += collect_data_files(pkg)

# PDF：pypdfium2 依赖包内的 pdfium.dll，必须显式收集二进制。
_pdfium_datas, _pdfium_binaries, _pdfium_imports = collect_all('pypdfium2_raw')
datas += _pdfium_datas
binaries += _pdfium_binaries
hiddenimports += _pdfium_imports + ['pypdfium2', 'pypdfium2_raw']


a = Analysis(
    [os.path.join(ROOT, 'build', 'launcher.py')],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'pandas', 'matplotlib', 'scipy', 'torch', 'torchvision', 'tensorflow',
        'triton', 'IPython', 'pygments', 'jedi', 'parso', 'nbformat',
        'nbconvert', 'jupyter', 'jupyter_client', 'jupyter_core', 'notebook',
        # Pythonwin 只带一个 5.4MB 的 mfc140u.dll，Nexus 完全不用 win32ui；
        # pypinyin 只被 sherpa-onnx 的可选关键字检索函数引用；
        # Cython / gevent 是本机其它项目带入的间接依赖，运行时不会用到。
        'win32ui', 'Pythonwin', 'pypinyin', 'Cython', 'gevent',
        'av', 'pyarrow', 'polars', 'flask', 'pyximport',
        'tkinter.test', 'test', 'unittest.test',
        # 运行时不使用 setuptools/pkg_resources；带上它们会让 PyInstaller
        # 注入 pkg_resources 运行时钩子，启动即多占约 10MB 内存。
        'pkg_resources', 'setuptools', '_distutils_hack', 'distutils',
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=_CONSOLE,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version=_VERSION_FILE,
    icon=os.path.join(ROOT, 'app', 'web', 'assets', 'nexus.ico'),
)
# 常驻进程加载的大 DLL 不做 UPX：UPX 在加载时会把整个镜像解压到私有内存，
# 例如 python311.dll 5.8MB、libcrypto 5.2MB，常驻工作集会白白多出 10MB。
_UPX_EXCLUDE = [
    'python311.dll', 'libcrypto-3.dll', 'libssl-3.dll',
    'sqlite3.dll', 'unicodedata.pyd', 'python3.dll',
]
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=_UPX_EXCLUDE,
    name=_NAME,
)
