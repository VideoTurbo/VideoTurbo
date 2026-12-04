"""Install the isolated, pinned ASR backend. Invoked by deploy/worker/linux/worker.sh and the desktop installer (tools/desktop_worker.py)."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

VERSION = "1.9.5"
REVISION = "8917f5a9ec5f63884827ed6bbda00bdb16e056cd"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import select_sources

# 没有测速结果时的地址；main() 会先测速，把选中的地址写进 VIDEO_TURBO_* 环境变量。
DEFAULT_PYPI_INDEX_URL = select_sources.SOURCES["pypi"].candidates[0][1]
DEFAULT_TORCH_INDEX_BASE_URL = select_sources.SOURCES["torch"].candidates[0][1]


def pypi_index_url() -> str:
    return os.environ.get("VIDEO_TURBO_PYPI_INDEX_URL") or DEFAULT_PYPI_INDEX_URL


def torch_index_base_url() -> str:
    return (os.environ.get("VIDEO_TURBO_TORCH_INDEX_URL") or DEFAULT_TORCH_INDEX_BASE_URL).rstrip("/")


# 所有平台的字幕环境都按 Jasna 的 PyTorch 基线安装：NVIDIA 显卡用 CUDA 13.0，CPU 和 Mac 用同版本的 CPU 包。
# TorchAudio 2.11 使用稳定 ABI，可与 PyTorch 2.12 搭配。
TORCH_VERSIONS = (("torch", "2.12.1"), ("torchvision", "0.27.1"), ("torchaudio", "2.11.0"))
# torchaudio.load 在 2.11 通过 TorchCodec 读取音频，TorchCodec 要 FFmpeg 共享库。Linux 安装脚本会装好
# 这些库；桌面版只带静态 ffmpeg，WhisperJAV 读音频也不经过 torchaudio.load，所以只在 Linux NVIDIA 上安装。
TORCHCODEC_VERSION = "0.14.0"
CUDA_INDEX = "cu130"
CUDA_MIN_DRIVER = 580
# PyTorch 2.12 的 Mac 包只支持 macOS 14 及以上。
MACOS_MIN_MAJOR = 14


def macos_major(version: str) -> int:
    head = version.split(".", 1)[0]
    return int(head) if head.isdigit() else 0


def torch_pins(system: str, cuda: bool) -> list[str]:
    """PyTorch 相关包的精确版本；local 标签决定是 CUDA 版还是 CPU 版。"""
    local = f"+{CUDA_INDEX}" if cuda else ("" if system == "Darwin" else "+cpu")
    pins = [f"{name}=={version}{local}" for name, version in TORCH_VERSIONS]
    if cuda and system == "Linux":
        pins.append(f"torchcodec=={TORCHCODEC_VERSION}{local}")
    return pins


def torch_packages(system: str, device: str, has_nvidia: bool) -> list[str]:
    """pip install 的参数：精确版本加下载源。最后一个元素是 PyTorch 的下载源。"""
    if system == "Darwin":
        return [*torch_pins(system, False), "--index-url", pypi_index_url()]
    cuda = device in {"auto", "cuda"} and has_nvidia
    index = CUDA_INDEX if cuda else "cpu"
    # 部分 PyTorch 镜像没有 sympy、numpy 等普通依赖，从 PyPI 补齐。
    return [*torch_pins(system, cuda), "--extra-index-url", pypi_index_url(),
            "--index-url", f"{torch_index_base_url()}/{index}"]


def _driver_major(version: str) -> int | None:
    head = version.strip().split(".", 1)[0]
    return int(head) if head.isdigit() else None


def query_nvidia_gpus() -> list[tuple[str, str]]:
    """Return (driver_version, compute_cap) per GPU; compute_cap may be empty."""

    def query(fields: str) -> list[list[str]] | None:
        try:
            completed = subprocess.run(
                ["nvidia-smi", f"--query-gpu={fields}", "--format=csv,noheader"],
                capture_output=True, text=True, timeout=30, check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if completed.returncode:
            return None
        rows = [[cell.strip() for cell in line.split(",")]
                for line in completed.stdout.splitlines() if line.strip()]
        return rows or None

    rows = query("driver_version,compute_cap")
    if rows and all(len(row) == 2 for row in rows):
        return [(row[0], row[1]) for row in rows]
    # 较旧驱动不支持 compute_cap 字段，此时只读取驱动版本。
    rows = query("driver_version")
    return [(row[0], "") for row in rows] if rows else []


def check_cuda_driver(gpus: list[tuple[str, str]]) -> str:
    """确认 NVIDIA 驱动能跑 CUDA 13.0，返回说明；不满足时退出。"""
    override = (os.environ.get("VIDEO_TURBO_TORCH_CUDA") or "").strip().lower()
    if override and override != CUDA_INDEX:
        raise SystemExit(
            f"字幕与影片修复统一使用 {CUDA_INDEX}，请取消 VIDEO_TURBO_TORCH_CUDA 或将它设为 {CUDA_INDEX}。"
        )
    drivers = [major for major in (_driver_major(driver) for driver, _ in gpus) if major]
    if not drivers:
        raise SystemExit(
            f"无法读取 NVIDIA 驱动版本。字幕使用 CUDA 13.0，需要 {CUDA_MIN_DRIVER} 或更高版本的驱动。"
        )
    driver = min(drivers)
    if driver < CUDA_MIN_DRIVER:
        raise SystemExit(
            f"NVIDIA 驱动 {driver} 过旧。字幕与影片修复统一使用 CUDA 13.0，"
            f"需要 {CUDA_MIN_DRIVER} 或更高版本的驱动；请更新驱动，或改用 CPU 识别。"
        )
    return f"驱动 {driver}，使用与 Jasna 相同的 PyTorch 2.12.1 + {CUDA_INDEX}"


PROBE_RUNTIME = """\
import sys
from importlib.metadata import version
try:
    torch = version("torch")
except Exception:
    torch = ""
print("{}.{}".format(*sys.version_info[:2]), torch)
"""


def installed_runtime(python: Path) -> tuple[str, str] | None:
    """已有环境的 Python 主次版本和 torch 版本（没装 torch 时为空串）；环境不可用时返回 None。"""
    probe = subprocess.run(
        [str(python), "-I", "-c", PROBE_RUNTIME],
        capture_output=True, text=True, check=False,
    )
    if probe.returncode:
        return None
    parts = probe.stdout.split()
    return (parts[0], parts[1] if len(parts) > 1 else "") if parts else None


def needs_fresh_venv(runtime: tuple[str, str] | None, python_version: str, torch_pin: str) -> bool:
    """Python 或 torch 版本变了就重建环境：原地升级会留下旧 CUDA 运行库（数 GB）。"""
    if runtime is None:
        return True
    current_python, current_torch = runtime
    return current_python != python_version or bool(current_torch) and current_torch != torch_pin


def main() -> None:
    parser = argparse.ArgumentParser(description="安装 WhisperJAV 独立环境")
    parser.add_argument("--venv", type=Path)
    parser.add_argument("--device", choices=["auto", "cuda", "mps", "cpu"], default="auto")
    parser.add_argument(
        "--check-cuda", action="store_true",
        help="只检测 NVIDIA 驱动并输出将使用的 PyTorch CUDA 版本，不安装",
    )
    args = parser.parse_args()
    system = platform.system()
    has_nvidia = bool(shutil.which("nvidia-smi"))
    if system == "Linux" and args.device == "cuda" and not has_nvidia:
        raise SystemExit("Linux CUDA 字幕安装需要通过 nvidia-smi 检测 NVIDIA 驱动。")
    if system == "Darwin" and macos_major(platform.mac_ver()[0]) < MACOS_MIN_MAJOR:
        raise SystemExit(
            f"本机识别需要 macOS {MACOS_MIN_MAJOR} 或更高版本（PyTorch 2.12 的要求），"
            f"当前为 {platform.mac_ver()[0] or '未知'}。"
        )
    cuda = system != "Darwin" and args.device in {"auto", "cuda"} and has_nvidia
    if cuda:
        print(f"PyTorch CUDA 版本：{check_cuda_driver(query_nvidia_gpus())}。", flush=True)
    if args.check_cuda:
        return
    project = Path(__file__).resolve().parents[1]
    venv = (args.venv or project / ".venv-whisperjav").resolve()
    if not (3, 11) <= sys.version_info[:2] < (3, 13):
        raise SystemExit("请使用 Python 3.11 或 3.12 安装。")
    missing = [name for name in ("git", "ffmpeg", "ffprobe") if not shutil.which(name)]
    if missing:
        raise SystemExit("缺少安装依赖，请先安装并加入 PATH：" + ", ".join(missing))
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    # 测速选出 PyPI、PyTorch、GitHub 的地址；安装脚本已选过时这里直接沿用。
    os.environ.update(select_sources.select(["pypi", "torch", "github"]))
    marker = venv / "video-turbo-whisperjav.json"
    marker.unlink(missing_ok=True)
    env = dict(os.environ)
    # Never resolve PyTorch from a CUDA index inherited from another environment.
    for key in (
        "PIP_EXTRA_INDEX_URL", "UV_EXTRA_INDEX_URL", "UV_INDEX",
        "PIP_CONSTRAINT", "PYTHONPATH", "PYTHONHOME",
    ):
        env.pop(key, None)
    env["PIP_INDEX_URL"] = pypi_index_url()
    env["UV_DEFAULT_INDEX"] = env["PIP_INDEX_URL"]
    # CUDA 版 PyTorch 及其 nvidia-* 依赖的 wheel 缓存会额外占用数 GB，不保留。
    env["PIP_NO_CACHE_DIR"] = "1"
    env["UV_NO_CACHE"] = "1"
    env["PYTHONUTF8"] = "1"

    def run(*command: str) -> None:
        subprocess.run(command, env=env, check=True)

    def check_runtime(interpreter: str, check: str) -> None:
        # Match the Worker subprocess environment: system libraries must load
        # without LD_LIBRARY_PATH inherited from the cloud image.
        runtime_env = {key: value for key, value in env.items() if key != "LD_LIBRARY_PATH"}
        check_script = project / "src/video_turbo/worker/whisperjav_self_test.py"
        subprocess.run(
            [interpreter, "-I", "-c",
             f"import runpy, sys; runpy.run_path(sys.argv[1])[{check!r}]()",
             str(check_script)],
            env=runtime_env,
            check=True,
        )

    if platform.system() == "Linux":
        check_runtime(sys.executable, "check_ten_vad_runtime")
    pins = torch_pins(system, cuda)
    torch_version = pins[0].split("==", 1)[1]
    python_version = "{}.{}".format(*sys.version_info[:2])
    if python.is_file() and needs_fresh_venv(installed_runtime(python), python_version, torch_version):
        print(f"字幕环境的 Python 或 PyTorch 版本有变化，重建 {venv}（Python {python_version}，"
              f"PyTorch {torch_version}）。", flush=True)
        shutil.rmtree(venv)
    if not python.is_file():
        run(sys.executable, "-m", "venv", str(venv))
    probe = subprocess.run(
        [str(python), "-m", "pip", "--version"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if probe.returncode:
        run(str(python), "-m", "ensurepip", "--upgrade")
    run(str(python), "-m", "pip", "install", "--upgrade", "pip", "wheel")
    print("安装 WhisperJAV 的 PyTorch 环境（按平台选择，首次下载较大）…", flush=True)
    torch_args = torch_packages(system, args.device, has_nvidia)
    print(f"PyTorch / torchaudio 依赖源：{torch_args[-1]}", flush=True)
    run(
        str(python),
        "-m",
        "pip",
        "install",
        *torch_args,
    )
    run(
        str(python),
        "-m",
        "pip",
        "install",
        f"whisperjav[cli,qwen] @ git+{select_sources.github_prefix()}"
        f"https://github.com/meizhong986/WhisperJAV.git@{REVISION}",
        "qwen-asr==0.0.6",
        # 再带上精确版本，防止 WhisperJAV 的依赖把 PyTorch 换成 PyPI 上的其他构建。
        *pins,
    )
    run(str(python), "-m", "pip", "check")
    run(
        str(python),
        "-c",
        "from importlib.metadata import version; from importlib.util import find_spec; "
        f"assert version('whisperjav') == {VERSION!r}; "
        "assert all(find_spec(name) for name in ('qwen_asr', 'fireredvad', 'ten_vad', 'transformers'))",
    )
    if cuda and system == "Linux":
        check_runtime(str(python), "check_linux_cuda_audio")
    elif cuda:
        check_runtime(str(python), "check_cuda_runtime")
    marker.write_text(json.dumps({"version": VERSION, "revision": REVISION, "ensemble": True}), encoding="utf-8")
    print("WhisperJAV 独立环境安装完成。运行自检即可下载并验证双遍模型、VAD 和合并。")


if __name__ == "__main__":
    main()
