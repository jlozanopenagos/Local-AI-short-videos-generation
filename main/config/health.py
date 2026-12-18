"""
health.py — Centralized health check & connection verification for AI services (LLM & ComfyUI).

Provides standardized connection tests, structured status reporting, and assertions
for any workflow stage or interactive CLI tool that requires ComfyUI or LLM backends.
"""

from __future__ import annotations

import sys
import logging
from typing import Tuple, Dict, Any, Optional
# pyrefly: ignore [missing-import]
import requests
# pyrefly: ignore [missing-import]
from openai import OpenAI

from pathlib import Path

root_dir = Path(__file__).parent.parent.resolve()
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

try:
    from .settings import (
        COMFY_API_URL,
        LLM_API_BASE_URL,
        LLM_API_KEY,
        LLM_MODEL_NAME,
    )
except ImportError:
    from config.settings import (
        COMFY_API_URL,
        LLM_API_BASE_URL,
        LLM_API_KEY,
        LLM_MODEL_NAME,
    )

logger = logging.getLogger("config.health")


def check_comfy_connection(
    api_url: Optional[str] = None,
    timeout: float = 5.0,
    raise_on_error: bool = False
) -> Tuple[bool, str]:
    """
    Checks if the ComfyUI HTTP server is reachable and responding.

    Returns:
        (is_online: bool, message: str)
    """
    url = (api_url or COMFY_API_URL).rstrip("/")
    endpoint = f"{url}/system_stats"
    try:
        resp = requests.get(endpoint, timeout=timeout)
        resp.raise_for_status()
        return True, f"Reachable at {url}"
    except Exception as exc:
        msg = f"Cannot connect to ComfyUI at {url}: {exc}"
        if raise_on_error:
            raise ConnectionError(
                f"[ComfyUI Offline] {msg}\n"
                f"Please verify ComfyUI is started (e.g. run_nvidia_gpu.bat)."
            ) from exc
        return False, msg


def check_llm_connection(
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    timeout: float = 5.0,
    raise_on_error: bool = False
) -> Tuple[bool, str]:
    """
    Checks if the local LLM server (llama.cpp / Ollama / OpenAI-compatible) is reachable.

    Returns:
        (is_online: bool, message: str)
    """
    url = (base_url or LLM_API_BASE_URL).rstrip("/")
    key = api_key or LLM_API_KEY or "llama"
    try:
        client = OpenAI(base_url=url, api_key=key, timeout=timeout)
        client.models.list()
        return True, f"Reachable at {url}"
    except Exception as exc:
        msg = f"Cannot connect to LLM server at {url}: {exc}"
        if raise_on_error:
            raise ConnectionError(
                f"[LLM Offline] {msg}\n"
                f"Please verify your local LLM server (llama-server.exe) is running and responsive."
            ) from exc
        return False, msg


def check_all_services(timeout: float = 5.0) -> Dict[str, Dict[str, Any]]:
    """Runs connection checks for all configured external AI backends."""
    comfy_ok, comfy_msg = check_comfy_connection(timeout=timeout)
    llm_ok, llm_msg = check_llm_connection(timeout=timeout)

    return {
        "ComfyUI": {
            "online": comfy_ok,
            "url": COMFY_API_URL,
            "message": comfy_msg,
        },
        "LLM": {
            "online": llm_ok,
            "url": LLM_API_BASE_URL,
            "model": LLM_MODEL_NAME,
            "message": llm_msg,
        },
    }


def disable_process_power_throttling(pid: Optional[int] = None) -> bool:
    """
    On Windows, elevates a process to AboveNormal priority and opts it out of
    Windows 11 EcoQoS (Efficiency Mode / Power Throttling) so background or
    unfocused AI workers (ComfyUI, llama-server) run at full CPU/GPU speed.
    """
    if sys.platform != "win32":
        return False

    try:
        import ctypes
        from ctypes import wintypes

        class _PROCESS_POWER_THROTTLING_STATE(ctypes.Structure):
            _fields_ = [
                ("Version", wintypes.ULONG),
                ("ControlMask", wintypes.ULONG),
                ("StateMask", wintypes.ULONG),
            ]

        kernel32 = ctypes.windll.kernel32
        kernel32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.SetPriorityClass.restype = wintypes.BOOL
        if hasattr(kernel32, "SetProcessInformation"):
            kernel32.SetProcessInformation.argtypes = [
                wintypes.HANDLE,
                ctypes.c_int,
                ctypes.c_void_p,
                wintypes.DWORD,
            ]
            kernel32.SetProcessInformation.restype = wintypes.BOOL

        ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000
        PROCESS_SET_INFORMATION = 0x0200
        PROCESS_POWER_THROTTLING = 4
        PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1
        PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1

        close_needed = False
        if pid is None:
            h_proc = kernel32.GetCurrentProcess()
        elif int(pid) > 0:
            h_proc = kernel32.OpenProcess(PROCESS_SET_INFORMATION, False, int(pid))
            close_needed = True
        else:
            return False

        if not h_proc:
            return False

        try:
            prio_ok = bool(kernel32.SetPriorityClass(h_proc, ABOVE_NORMAL_PRIORITY_CLASS))
            eco_ok = False
            if hasattr(kernel32, "SetProcessInformation"):
                state = _PROCESS_POWER_THROTTLING_STATE(
                    Version=PROCESS_POWER_THROTTLING_CURRENT_VERSION,
                    ControlMask=PROCESS_POWER_THROTTLING_EXECUTION_SPEED,
                    StateMask=0,
                )
                eco_ok = bool(
                    kernel32.SetProcessInformation(
                        h_proc,
                        PROCESS_POWER_THROTTLING,
                        ctypes.byref(state),
                        ctypes.sizeof(state),
                    )
                )
            return prio_ok or eco_ok
        finally:
            if close_needed:
                kernel32.CloseHandle(h_proc)
    except Exception:
        return False


def prevent_windows_throttling(verbose: bool = False) -> None:
    """
    On Windows, sets the current process, ComfyUI, and LLM server processes
    to 'AboveNormal' priority and disables EcoQoS power throttling.
    """
    if sys.platform != "win32":
        return

    import subprocess

    # 1. Elevate & un-throttle current Python process
    disable_process_power_throttling(None)

    # 2. Elevate & un-throttle processes listening on AI service ports (8188 for ComfyUI, 8080 for LLM)
    for port, name in [(8188, "ComfyUI"), (8080, "LLM")]:
        try:
            cmd = f"(Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue).OwningProcess"
            pids = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", cmd],
                text=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).strip().split()
            for pid_str in pids:
                pid = int(pid_str)
                if pid > 0 and disable_process_power_throttling(pid) and verbose:
                    print(f"  [OK] {name} (PID {pid}) priority elevated & EcoQoS disabled.")
        except Exception:
            pass


def require_services(
    comfy: bool = False,
    llm: bool = False,
    timeout: float = 5.0,
    verbose: bool = True
) -> None:
    """
    Asserts that required backend services are active before running a workflow.
    Prints status and raises ConnectionError immediately if an expected service is down.
    Also protects AI backend processes from Windows minimization/background throttling.
    """
    failed = []

    if comfy:
        ok, msg = check_comfy_connection(timeout=timeout)
        if not ok:
            try:
                from core.comfy_manager import get_comfy_manager
                cm = get_comfy_manager()
                if verbose:
                    print(f"  [AutoStart] ComfyUI offline. Starting headless service...")
                if cm.start(timeout=60, wait=True):
                    ok, msg = check_comfy_connection(timeout=timeout)
            except Exception:
                pass

        if ok:
            if verbose:
                print(f"  [OK] ComfyUI reachable at {COMFY_API_URL}")
        else:
            if verbose:
                print(f"  [FAIL] ComfyUI is NOT reachable at {COMFY_API_URL}")
            failed.append(("ComfyUI", COMFY_API_URL, msg))

    if llm:
        ok, msg = check_llm_connection(timeout=timeout)
        if not ok:
            try:
                from core.llama_manager import get_llama_manager
                lm = get_llama_manager()
                if verbose:
                    print(f"  [AutoStart] LLM offline. Starting {LLM_MODEL_NAME} headless...")
                if lm.start(timeout=60, wait=True):
                    ok, msg = check_llm_connection(timeout=timeout)
            except Exception:
                pass

        if ok:
            if verbose:
                print(f"  [OK] LLM server responsive at {LLM_API_BASE_URL} ({LLM_MODEL_NAME})")
        else:
            if verbose:
                print(f"  [FAIL] LLM server is NOT reachable at {LLM_API_BASE_URL}")
            failed.append(("LLM", LLM_API_BASE_URL, msg))

    if failed:
        errors = "\n".join([f" - {name} ({url}): {msg}" for name, url, msg in failed])
        comfy_tip = ""
        if any(name == "ComfyUI" for name, _, _ in failed):
            comfy_script = root_dir / "tools" / "comfy.py"
            try:
                rel_cmd = comfy_script.relative_to(Path.cwd().resolve()).as_posix()
            except ValueError:
                rel_cmd = "tools/comfy.py"
            comfy_tip = f"\n💡 To start ComfyUI headless in the background (zero terminal windows), run:\n   py {rel_cmd} start\n"

        llm_tip = ""
        if any(name == "LLM" for name, _, _ in failed):
            llama_script = root_dir / "tools" / "llama.py"
            try:
                rel_cmd = llama_script.relative_to(Path.cwd().resolve()).as_posix()
            except ValueError:
                rel_cmd = "tools/llama.py"
            llm_tip = f"\n💡 To start llama.cpp headless in the background, run:\n   py {rel_cmd} start\n"

        raise ConnectionError(
            f"\nPre-flight service verification failed:\n{errors}\n"
            f"{comfy_tip}{llm_tip}"
            "Please ensure required background servers are running before executing this workflow."
        )

    # Protect active processes from EcoQoS minimization throttling
    prevent_windows_throttling(verbose=False)


def main() -> int:
    """CLI diagnostics runner."""
    print("=" * 60)
    print("          AI SERVICES HEALTH & DIAGNOSTICS")
    print("=" * 60)

    results = check_all_services()
    all_ok = True

    for name, info in results.items():
        status = "[ONLINE] " if info["online"] else "[OFFLINE]"
        print(f"\n{status} {name}:")
        print(f"  URL:     {info['url']}")
        if "model" in info:
            print(f"  Model:   {info['model']}")
        print(f"  Details: {info['message']}")
        if not info["online"]:
            all_ok = False

    print("\n" + "-" * 60)
    if all_ok:
        print("[SUCCESS] All required AI services are online and responsive.")
        return 0
    else:
        print("[ERROR] One or more services are OFFLINE. Please start them before continuing.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
