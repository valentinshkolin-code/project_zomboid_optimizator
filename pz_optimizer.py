import os
import re
import sys
import csv
import json
import time
import glob
import socket
import struct
import base64
import ctypes
from ctypes import wintypes
import shutil
import zipfile
import ssl
import urllib.request
import urllib.error
import tempfile


def _build_smart_ssl_context():
    ctx = ssl.create_default_context()
    if hasattr(ssl, "VERIFY_X509_STRICT"):
        ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
    try:
        import certifi
        ca_path = certifi.where()
        if ca_path and os.path.isfile(ca_path):
            ctx.load_verify_locations(cafile=ca_path)
    except Exception:
        pass
    return ctx


_SMART_SSL_CTX = _build_smart_ssl_context()
_ORIG_URLOPEN = urllib.request.urlopen


def _smart_urlopen(url, *args, **kwargs):
    if "context" not in kwargs:
        kwargs["context"] = _SMART_SSL_CTX
    try:
        return _ORIG_URLOPEN(url, *args, **kwargs)
    except (urllib.error.URLError, ssl.SSLCertVerificationError) as exc:
        if (
            isinstance(exc, ssl.SSLCertVerificationError)
            or isinstance(getattr(exc, "reason", None), ssl.SSLCertVerificationError)
            or "CERTIFICATE_VERIFY_FAILED" in str(exc)
        ):
            kwargs["context"] = ssl._create_unverified_context()
            return _ORIG_URLOPEN(url, *args, **kwargs)
        raise


urllib.request.urlopen = _smart_urlopen
import winreg
import threading
import subprocess
import webbrowser
from collections import deque, Counter
import psutil

from PySide6.QtCore import Qt, QTimer, Signal, QObject, QRectF, QPointF, QThread, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import (
    QPainter, QPen, QColor, QFont, QLinearGradient, QPainterPath,
    QBrush, QCursor, QPixmap, QIcon, QAction
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QDialog, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QPushButton, QLineEdit, QFrame, QStackedWidget,
    QScrollArea, QPlainTextEdit, QFileDialog, QGraphicsDropShadowEffect, QGraphicsBlurEffect, QSizePolicy,
    QSizeGrip, QProgressBar, QSystemTrayIcon, QMenu, QComboBox, QTextBrowser
)

# ===================== CONSTANTS & PATHS =====================

APP_VERSION = "0.3.6"
APP_GITHUB_REPO = "valentinshkolin-code/project_zomboid_optimizator"
APP_GITHUB_ASSET_NAME = "HATElove_optimizator.exe"
IS_COMPILED = bool(getattr(sys, "frozen", False) or "__compiled__" in globals())


def get_app_exe_path():
    if getattr(sys, "frozen", False):
        return os.path.abspath(sys.executable)
    if "__compiled__" in globals():
        raw = sys.argv[0]
        if not os.path.isfile(raw):
            resolved = shutil.which(raw)
            if resolved:
                raw = resolved
        return os.path.abspath(raw)
    return os.path.abspath(__file__)


APP_DIR = os.path.dirname(get_app_exe_path())

if IS_COMPILED:
    _old_upd_exe = get_app_exe_path() + ".old"
    if os.path.isfile(_old_upd_exe):
        try:
            os.remove(_old_upd_exe)
        except Exception:
            pass
SINGLE_INSTANCE_MUTEX_NAME = "Local\\HATElove_Optimizator_GUI_SingleInstance_v1"
SINGLE_INSTANCE_IPC_PATH = os.path.join(tempfile.gettempdir(), "hatelove_optimizator_ipc.json")
_SINGLE_INSTANCE_MUTEX = None


def acquire_single_instance_or_activate(cmd="SHOW"):
    """
    Если GUI уже запущен — пробуждает его актуальное окно и возвращает False.
    Если это первый экземпляр — удерживает системный мьютекс и возвращает True.
    """
    global _SINGLE_INSTANCE_MUTEX
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE

    handle = kernel32.CreateMutexW(None, False, SINGLE_INSTANCE_MUTEX_NAME)
    err = ctypes.get_last_error()
    if handle and err == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        if cmd != "TRAY_ONLY":
            for _ in range(12):
                try:
                    if os.path.isfile(SINGLE_INSTANCE_IPC_PATH):
                        with open(SINGLE_INSTANCE_IPC_PATH, "r", encoding="utf-8") as f:
                            info = json.load(f)
                        pid = int(info.get("pid") or 0)
                        port = int(info.get("port") or 0)
                        if pid > 0:
                            try:
                                ctypes.windll.user32.AllowSetForegroundWindow(pid)
                            except Exception:
                                pass
                        if port > 0:
                            with socket.create_connection(("127.0.0.1", port), timeout=0.6) as s:
                                s.sendall((cmd + "\n").encode("utf-8"))
                                s.recv(16)
                            break
                except Exception:
                    time.sleep(0.15)
        return False

    _SINGLE_INSTANCE_MUTEX = handle
    return True


def release_single_instance_lock():
    global _SINGLE_INSTANCE_MUTEX
    if _SINGLE_INSTANCE_MUTEX:
        try:
            ctypes.windll.kernel32.CloseHandle(_SINGLE_INSTANCE_MUTEX)
        except Exception:
            pass
        _SINGLE_INSTANCE_MUTEX = None
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
SESSION_LOG_PATH = os.path.join(APP_DIR, "last_session.log")
PERF_LOG_PATH = os.path.join(APP_DIR, "perf_log.csv")
ZOMBOID_USER_DIR = os.path.join(os.path.expanduser("~"), "Zomboid")
OPTIONS_PATH = os.path.join(ZOMBOID_USER_DIR, "options.ini")
CONSOLE_LOG_PATH = os.path.join(ZOMBOID_USER_DIR, "console.txt")
HATELOVE_AGENT_ARG = "-javaagent:hatelove/hatelove-agent.jar"
HATELOVE_AGENT_ASSET = "hatelove-agent.jar"
HATELOVE_AGENT_LOG_PATH = os.path.join(ZOMBOID_USER_DIR, "hatelove_agent.log")
HATELOVE_TELEMETRY_PATH = os.path.join(tempfile.gettempdir(), "hatelove_vram_telemetry.json")
HATELOVE_CRASH_STATE_PATH = os.path.join(APP_DIR, "agent_crash_guard.json")

HIGH_PERF_GUID = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
ULTIMATE_BASE_GUID = "e9a42b02-d5df-448d-aa00-03f14749eb61"
CREATE_NO_WINDOW = 0x08000000

THROTTLE_TARGETS = {
    "opera.exe", "chrome.exe", "msedge.exe", "firefox.exe",
    "browser.exe", "brave.exe", "vivaldi.exe", "yandex.exe",
    "epicgameslauncher.exe", "battlenet.exe",
    "onedrive.exe", "dropbox.exe"
}
PROTECTED_PROCS = {
    "projectzomboid64.exe", "obs64.exe", "obs32.exe", "discord.exe",
    "steam.exe", "explorer.exe", "dwm.exe", "csrss.exe", "system"
}

# Палитра Matte Graphite
BG_OUTER = "#232327"
BG_RAIL = "#141416"
BG_CARD = "#323237"
BG_OUTER_GLASS = "rgba(10, 10, 13, 234)"
BG_CARD_GLASS = "rgba(24, 24, 29, 222)"
BG_CARD_ALT = "#3B3B41"
BG_INPUT = "#1C1C20"
BORDER_SOFT = "rgba(255, 255, 255, 20)"
BORDER_LIGHT = "rgba(255, 255, 255, 40)"

ACCENT_YELLOW = "#A3E635"
ACCENT_ORANGE = "#F97316"
ACCENT_MINT = "#34D399"
ACCENT_BLUE = "#60A5FA"
ACCENT_RED = "#F87171"

TEXT_MAIN = "#FFFFFF"
TEXT_SUB = "#A1A1AA"
TEXT_DIM = "#71717A"

DEFAULT_CONFIG = {
    "pz_dir": "",
    "ram": "10G",
    "gc": "G1GC",
    "gc_pause": "10",
    "disable_perf_shm": True,
    "limit_gc_threads": True,
    "zgc_no_uncommit": True,
    "expand_code_cache": True,
    "fps_mode": "ultra_fps",
    "fps_cap": "90",
    "menu_fps": "60",
    "vsync": False,
    "display_mode": "borderless",
    "smooth_light": True,
    "ui_fps": "45",
    "ui_size": "mini",     # mini = маленький, default = стандарт, keep = не трогать
    "ui_offscreen": True,
    "melee_outline": True,
    "disable_corpse_shadows": True,
    "limit_ragdolls": True,
    "tiered_zombie_updates": True,
    "disable_blood_decals": True,
    "gl_threaded": False,
    "jvm_pretouch": True,
    "deep_cpu_opt": True,
    "disable_rain_all": True,
    "disable_wind": True,
    "disable_lightning": True,
    "disable_camera_pan": False,
    "world_tex": "1",      # 1=256, 2=512, 3=1024, 4=2048
    "vehicle_tex": "4",    # 1=256, 2=512, 3=1024, 4=2048
    "tex_compression": True,
    "enable_mipmaps": True,
    "items_3d": True,
    "high_res_items": False,
    "no_precip_indoors": True,
    "limit_max_zoom": False,
    "max_zoom": "250",
    "turbo_cpu": True,
    "pin_cores": False,
    "high_power": True,
    "timer_1ms": True,
    "force_gpu": True,
    "disable_fso": False,
    "disable_gamedvr": True,
    "win11_windowed_opt": True,
    "nv_opengl_dxgi": True,
    "throttle_browsers": True,
    "trim_bg_ram": True,
    "periodic_ram_trim": True,
    "viewpoint_mode": False,
    "ultra_stability": False,
    "pzopt_fsr1": False,
    "chunk_grid": "auto",          # auto, 7, 9, 11, 13
    "chunk_follow_view": True,     # сдвигать сетку чанков по направлению камеры
    "show_hud": False,
    "hud_corner": "top_left",
    "desktop_shortcut_asked": False,
    "desktop_shortcut_declined": False,
    "desktop_shortcut_path": "",
    "sync_options_on_launch": False,
    "auto_update_mods_bg": True,
    "minimize_to_tray": False,
    "autostart_tray": False,
    "afterlight_user": "",
    "afterlight_pass_enc": "",
    "afterlight_srv_pass_enc": "",
    "afterlight_steam_relay": False,
    "afterlight_accounts": [],
    "afterlight_active_account": "",
    "launcher_priority": False,
    "autostart_launcher": False,
    "hatelove_agent_enabled": True,
    "hatelove_vram_steady": True,
    "hatelove_gl_state_shadow": False,
    "hatelove_gl_uniform_shadow": False,
    "hatelove_gl_error_filter": True,
    "hatelove_auto_tex_compress": "auto",
    "hatelove_tex_downscale": "auto",
    "hatelove_tex_disk_cache": True,
    "hatelove_direct_ram_guard": True,
    "hatelove_async_console": True,
    "hatelove_thread_sculpt": True,
    "hatelove_font_cache": True,
    "hatelove_fmod_voice_cap": True,
    "hatelove_vram_telemetry": True,
    "hatelove_safe_mode": False,
}

MODE_LABELS = {
    "potato": "Минимальный",
    "ultra_fps": "Производительный",
    "stream_balance": "Сбалансированный",
    "cpu_only": "Только CPU",
    "off": "По умолчанию",
}


def is_windows_11():
    try:
        v = sys.getwindowsversion()
        return (v.major > 10) or (v.major == 10 and v.build >= 22000)
    except Exception:
        return False

FALLBACK_SHADER = (
    "PreprocessorDefinitions=\n"
    "Techniques=LumaSharpen@LumaSharpen.fx,Curves@Curves.fx,Tonemap@Tonemap.fx,Vignette@Vignette.fx\n"
    "TechniqueSorting=LumaSharpen@LumaSharpen.fx,Curves@Curves.fx,Tonemap@Tonemap.fx,Vignette@Vignette.fx\n\n"
    "[LumaSharpen.fx]\nsharp_strength=0.650000\n\n"
    "[Curves.fx]\nMode=2\nFormula=5\nContrast=0.220000\n\n"
    "[Tonemap.fx]\nGamma=1.040000\nExposure=0.020000\nSaturation=-0.100000\n\n"
    "[Vignette.fx]\nAmount=-0.350000\nRadius=1.850000\n"
)


def check_install_path_issue(force_demo=False):
    """Проверяет, не запущен ли .exe из архива, Temp, папки без прав записи, Downloads/OneDrive или пути с кириллицей."""
    if force_demo:
        return {
            "kind": "archive",
            "critical": True,
            "title": "Файл запущен прямо из архива",
            "reason": (
                "Вы открыли HATElove_optimizator.exe внутри архива или временной папки Windows (Temp).\n"
                "После закрытия архива файл исчезнет, и Steam вообще не сможет запустить Project Zomboid."
            ),
            "path": r"C:\Users\Player\AppData\Local\Temp\Rar$EXa0.123\HATElove_optimizator.exe",
        }

    if not IS_COMPILED:
        return None

    exe_path = get_app_exe_path()
    exe_dir = os.path.normpath(os.path.dirname(exe_path))
    low = exe_dir.lower()

    temp_roots = set()
    for env_k in ("TEMP", "TMP"):
        v = os.environ.get(env_k)
        if v:
            temp_roots.add(os.path.normpath(v).lower())
    try:
        temp_roots.add(os.path.normpath(tempfile.gettempdir()).lower())
    except Exception:
        pass

    archive_markers = (
        "\\appdata\\local\\temp", "\\rar$", "\\7zo", "\\temp1_", "\\temp2_",
        "\\temp3_", "\\wzse", "\\bandizip", "\\peazip", ".zip\\", ".rar\\",
        ".7z\\", "\\inetcache\\", "\\content.outlook\\"
    )
    in_temp = any(low == t or low.startswith(t + os.sep) for t in temp_roots)
    if in_temp or any(m in low for m in archive_markers):
        return {
            "kind": "archive",
            "critical": True,
            "title": "Файл запущен прямо из архива",
            "reason": (
                "Вы открыли HATElove_optimizator.exe внутри архива или временной папки Windows (Temp).\n"
                "После закрытия архива файл исчезнет, и Steam вообще не сможет запустить Project Zomboid."
            ),
            "path": exe_dir,
        }

    writable = False
    try:
        test_file = os.path.join(exe_dir, f".pz_write_test_{os.getpid()}.tmp")
        with open(test_file, "w", encoding="utf-8") as tf:
            tf.write("ok")
        os.remove(test_file)
        writable = True
    except Exception:
        writable = False

    if not writable:
        return {
            "kind": "readonly",
            "critical": True,
            "title": "В этой папке нет прав на запись",
            "reason": (
                "Оптимизатор не может сохранить config.json и логи в текущую папку.\n"
                "Из-за этого настройки не сохранятся и не сработают при запуске игры."
            ),
            "path": exe_dir,
        }

    try:
        exe_path.encode("ascii")
        has_non_ascii = False
    except UnicodeEncodeError:
        has_non_ascii = True

    if has_non_ascii:
        return {
            "kind": "non_ascii",
            "critical": False,
            "title": "В пути к папке есть русские буквы",
            "reason": (
                "Steam на Windows часто ломает параметры запуска (%command%), если в пути есть кириллица "
                "(например, «Рабочий стол», «Загрузки» или русское имя пользователя).\n"
                "Перенесите программу в короткую папку на английском, чтобы игра запускалась стабильно."
            ),
            "path": exe_dir,
        }

    parts = [p.lower() for p in exe_dir.split(os.sep) if p]
    if any(p in ("downloads", "onedrive", "desktop") for p in parts):
        return {
            "kind": "risky_folder",
            "critical": False,
            "title": "Нежелательная папка (Загрузки / OneDrive / Рабочий стол)",
            "reason": (
                "Файлы в Downloads, Desktop или OneDrive часто случайно удаляются или синхронизируются облаком, "
                "из-за чего Steam теряет оптимизатор при запуске игры.\n"
                "Лучше перенести файл в постоянную папку в корне диска."
            ),
            "path": exe_dir,
        }

    return None

def relocate_optimizer_to(target_dir):
    target_dir = os.path.normpath(target_dir)
    low = target_dir.lower()
    if "\\appdata\\local\\temp" in low or "\\rar$" in low or "\\7zo" in low or ".zip\\" in low:
        return False, "Нельзя выбрать временную папку или архив. Укажите обычную папку (например, C:\\HATElove_optimizator)."
    try:
        target_dir.encode("ascii")
    except UnicodeEncodeError:
        return False, "В выбранном пути есть русские буквы. Выберите папку только на английском (например, C:\\HATElove_optimizator)."

    try:
        os.makedirs(target_dir, exist_ok=True)
        src_exe = get_app_exe_path()
        dst_exe = os.path.join(target_dir, os.path.basename(src_exe))
        if os.path.normcase(src_exe) != os.path.normcase(dst_exe):
            shutil.copy2(src_exe, dst_exe)
        if os.path.exists(CONFIG_PATH):
            dst_cfg = os.path.join(target_dir, "config.json")
            if not os.path.exists(dst_cfg):
                shutil.copy2(CONFIG_PATH, dst_cfg)
        release_single_instance_lock()
        if IS_COMPILED:
            subprocess.Popen([dst_exe], cwd=target_dir)
        else:
            subprocess.Popen([sys.executable, dst_exe], cwd=target_dir)
        return True, dst_exe
    except Exception as e:
        return False, f"Не удалось перенести в {target_dir} ({e}). Нажмите «Выбрать свою папку» и укажите другой диск (например, D:\\HATElove_optimizator)."


def get_resource_path(filename):
    for base in (getattr(sys, "_MEIPASS", None), os.path.dirname(os.path.abspath(__file__)), APP_DIR):
        if not base:
            continue
        p = os.path.join(base, filename)
        if os.path.exists(p):
            return p
    return None


def load_valentin_shader_text():
    p = get_resource_path("valentin_shader.ini")
    if p:
        try:
            with open(p, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()
        except Exception:
            pass
    return FALLBACK_SHADER


def _parse_version_tuple(ver_str):
    nums = [int(x) for x in re.findall(r"\d+", str(ver_str or ""))]
    return tuple(nums) if nums else (0,)


def check_app_github_update(timeout=6):
    """Проверяет последний GitHub Release для HATElove_optimizator. Возвращает dict или None."""
    repo = str(APP_GITHUB_REPO or "").strip().strip("/")
    if not repo:
        return None
    try:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{repo}/releases/latest",
            headers={"Accept": "application/vnd.github+json", "User-Agent": f"HATElove-Optimizator/{APP_VERSION}"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            rel = json.loads(resp.read().decode("utf-8"))
        if rel.get("draft"):
            return None

        tag = str(rel.get("tag_name") or rel.get("name") or "").strip()
        if _parse_version_tuple(tag) <= _parse_version_tuple(APP_VERSION):
            return {"available": False, "version": tag or APP_VERSION}

        dl_url = ""
        target_low = APP_GITHUB_ASSET_NAME.lower()
        for asset in rel.get("assets", []):
            name_low = str(asset.get("name") or "").lower()
            if name_low == target_low or name_low.endswith(".exe"):
                dl_url = asset.get("browser_download_url") or ""
                if name_low == target_low:
                    break

        return {
            "available": True,
            "version": tag,
            "notes": str(rel.get("body") or "").strip(),
            "download_url": dl_url,
            "html_url": str(rel.get("html_url") or f"https://github.com/{repo}/releases/latest"),
        }
    except Exception:
        return None


def download_and_apply_app_update(download_url, stage_cb=None):
    """Скачивает новый .exe и безопасно подменяет текущий переименованием в .old без .bat и cmd.exe."""
    if not IS_COMPILED:
        return False, "Самообновление работает только в собранном .exe."
    if not download_url:
        return False, "В релизе не найден .exe файл для скачивания."

    def _emit(txt):
        if callable(stage_cb):
            try:
                stage_cb(txt)
            except Exception:
                pass

    cur_exe = get_app_exe_path()
    old_exe = cur_exe + ".old"
    new_exe = os.path.join(APP_DIR, "HATElove_optimizator_update.exe")

    try:
        _emit("Скачивание обновления HATElove_optimizator с GitHub...")
        req = urllib.request.Request(download_url, headers={"User-Agent": f"HATElove-Optimizator/{APP_VERSION}"})
        with urllib.request.urlopen(req, timeout=45) as r_in, open(new_exe, "wb") as f_out:
            total = int(r_in.headers.get("Content-Length") or 0)
            done = 0
            last_pct = -1
            while True:
                chunk = r_in.read(65536)
                if not chunk:
                    break
                f_out.write(chunk)
                done += len(chunk)
                if total > 0:
                    pct = min(100, int(done * 100 / total))
                    if pct != last_pct:
                        last_pct = pct
                        _emit(f"Скачивание обновления HATElove_optimizator с GitHub ({pct}%)...")

        if (total > 0 and done != total) or os.path.getsize(new_exe) < 1024 * 512:
            os.remove(new_exe)
            return False, "Скачивание прервалось — файл неполный. Повторите попытку."

        if os.path.exists(old_exe):
            try:
                os.remove(old_exe)
            except Exception:
                pass

        os.rename(cur_exe, old_exe)
        try:
            os.rename(new_exe, cur_exe)
        except Exception:
            os.rename(old_exe, cur_exe)
            raise

        release_single_instance_lock()
        clean_env = os.environ.copy()
        clean_env.pop("_MEIPASS2", None)
        clean_env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        subprocess.Popen([cur_exe], cwd=APP_DIR, env=clean_env)
        return True, "Обновление загружено — перезапуск оптимизатора..."
    except Exception as e:
        if os.path.exists(new_exe):
            try:
                os.remove(new_exe)
            except Exception:
                pass
        return False, f"Ошибка загрузки обновления: {e}"


# ===================== STEAM & HARDWARE DETECTION =====================

def auto_detect_pz():
    """Поиск Project Zomboid через реестр Steam и libraryfolders.vdf."""
    steam_roots = []
    for root_key, sub_key, val_name in (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
    ):
        try:
            with winreg.OpenKey(root_key, sub_key) as k:
                path = os.path.normpath(str(winreg.QueryValueEx(k, val_name)[0]))
                if os.path.exists(path) and path not in steam_roots:
                    steam_roots.append(path)
        except Exception:
            pass

    libraries = list(steam_roots)
    for s_root in steam_roots:
        vdf = os.path.join(s_root, "steamapps", "libraryfolders.vdf")
        if os.path.exists(vdf):
            try:
                with open(vdf, "r", encoding="utf-8", errors="ignore") as f:
                    for m in re.findall(r'"path"\s+"([^"]+)"', f.read()):
                        lib = os.path.normpath(m.replace("\\\\", "\\"))
                        if os.path.exists(lib) and lib not in libraries:
                            libraries.append(lib)
            except Exception:
                pass

    for lib in libraries:
        candidate = os.path.join(lib, "steamapps", "common", "ProjectZomboid")
        if os.path.exists(os.path.join(candidate, "ProjectZomboid64.json")):
            return candidate

    for d in ("C", "D", "E", "F", "G", "H"):
        for sub in (
            r"SteamLibrary\steamapps\common\ProjectZomboid",
            r"Steam\steamapps\common\ProjectZomboid",
            r"Program Files (x86)\Steam\steamapps\common\ProjectZomboid",
            r"Games\ProjectZomboid",
        ):
            candidate = f"{d}:\\{sub}"
            if os.path.exists(os.path.join(candidate, "ProjectZomboid64.json")):
                return candidate
    return ""



class FloatingHintPopup(QFrame):
    _instance = None

    @classmethod
    def show_above(cls, anchor_widget, text):
        if not text or anchor_widget is None:
            return
        if cls._instance is None:
            cls._instance = cls()
        popup = cls._instance
        popup.lbl.setText(text)
        popup.lbl.adjustSize()
        popup.adjustSize()

        top_left = anchor_widget.mapToGlobal(anchor_widget.rect().topLeft())
        x = top_left.x() + (anchor_widget.width() - popup.width()) // 2
        y = top_left.y() - popup.height() - 6

        app = QApplication.instance()
        scr = app.screenAt(top_left) if app else None
        if scr is None and app:
            scr = app.primaryScreen()
        if scr:
            g = scr.availableGeometry()
            x = max(g.x() + 8, min(x, g.x() + g.width() - popup.width() - 8))
            if y < g.y() + 8:
                y = top_left.y() + anchor_widget.height() + 6

        popup.move(x, y)
        popup.show()
        popup.raise_()

    @classmethod
    def hide_popup(cls):
        if cls._instance is not None:
            cls._instance.hide()

    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setStyleSheet(
            "QFrame { background-color: #111114; border: 1px solid #A3E635; border-radius: 8px; }"
            "QLabel { color: #F4F4F5; font-size: 11px; background: transparent; border: none; }"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        self.lbl = QLabel("")
        self.lbl.setWordWrap(True)
        self.lbl.setMaximumWidth(300)
        lay.addWidget(self.lbl)


class HelpBadge(QLabel):
    def __init__(self, hint_text, anchor=None, parent=None):
        super().__init__("?", parent)
        self.hint_text = hint_text
        self.anchor = anchor
        self.setFixedSize(16, 16)
        self.setAlignment(Qt.AlignCenter)
        self.setCursor(QCursor(Qt.WhatsThisCursor))
        self.setStyleSheet(
            "QLabel { background-color: #27272A; color: #D4D4D8; border: 1px solid #52525B; "
            "border-radius: 8px; font-size: 10px; font-weight: 700; }"
            "QLabel:hover { background-color: #365314; color: #ECFCCB; border: 1px solid #A3E635; }"
        )

    def enterEvent(self, event):
        FloatingHintPopup.show_above(self.anchor if self.anchor is not None else self, self.hint_text)
        super().enterEvent(event)

    def leaveEvent(self, event):
        FloatingHintPopup.hide_popup()
        super().leaveEvent(event)


class DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", ctypes.c_wchar * 32), ("dmSpecVersion", ctypes.c_ushort),
        ("dmDriverVersion", ctypes.c_ushort), ("dmSize", ctypes.c_ushort),
        ("dmDriverExtra", ctypes.c_ushort), ("dmFields", ctypes.c_ulong),
        ("dmPositionX", ctypes.c_long), ("dmPositionY", ctypes.c_long),
        ("dmDisplayOrientation", ctypes.c_ulong), ("dmDisplayFixedOutput", ctypes.c_ulong),
        ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short),
        ("dmYResolution", ctypes.c_short), ("dmTTOption", ctypes.c_short),
        ("dmCollate", ctypes.c_short), ("dmFormName", ctypes.c_wchar * 32),
        ("dmLogPixels", ctypes.c_ushort), ("dmBitsPerPel", ctypes.c_ulong),
        ("dmPelsWidth", ctypes.c_ulong), ("dmPelsHeight", ctypes.c_ulong),
        ("dmDisplayFlags", ctypes.c_ulong), ("dmDisplayFrequency", ctypes.c_ulong),
    ]


def get_primary_monitor_hz():
    try:
        dm = DEVMODEW()
        dm.dmSize = ctypes.sizeof(DEVMODEW)
        if ctypes.windll.user32.EnumDisplaySettingsW(None, -1, ctypes.byref(dm)):
            if 30 <= dm.dmDisplayFrequency <= 500:
                return int(dm.dmDisplayFrequency)
    except Exception:
        pass
    return 60


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("DeviceName", ctypes.c_wchar * 32),
        ("DeviceString", ctypes.c_wchar * 128),
        ("StateFlags", ctypes.c_ulong),
        ("DeviceID", ctypes.c_wchar * 128),
        ("DeviceKey", ctypes.c_wchar * 128),
    ]


def get_all_monitors_hz():
    """Возвращает список (is_primary, hz) для всех активных мониторов."""
    rates = []
    try:
        user32 = ctypes.windll.user32
        dd = DISPLAY_DEVICEW()
        dd.cb = ctypes.sizeof(DISPLAY_DEVICEW)
        i = 0
        while user32.EnumDisplayDevicesW(None, i, ctypes.byref(dd), 0):
            if dd.StateFlags & 0x1:
                dm = DEVMODEW()
                dm.dmSize = ctypes.sizeof(DEVMODEW)
                if user32.EnumDisplaySettingsW(ctypes.c_wchar_p(dd.DeviceName), -1, ctypes.byref(dm)):
                    if 30 <= dm.dmDisplayFrequency <= 500:
                        rates.append((bool(dd.StateFlags & 0x4), int(dm.dmDisplayFrequency)))
            i += 1
            dd.cb = ctypes.sizeof(DISPLAY_DEVICEW)
    except Exception:
        pass
    return rates


def get_gpu_vram_gb():
    max_bytes = 0
    try:
        base_key = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_key) as root:
            for i in range(16):
                try:
                    sub = winreg.EnumKey(root, i)
                    with winreg.OpenKey(root, sub) as k:
                        for val_name in ("HardwareInformation.qwMemorySize", "HardwareInformation.MemorySize"):
                            try:
                                val, _ = winreg.QueryValueEx(k, val_name)
                                if isinstance(val, bytes):
                                    val = int.from_bytes(val, "little")
                                if isinstance(val, int) and val > max_bytes:
                                    max_bytes = val
                            except Exception:
                                pass
                except OSError:
                    break
    except Exception:
        pass
    if max_bytes > 0:
        return max(1, round(max_bytes / (1024 ** 3)))
    return 0


def detect_system_specs():
    cpu_name = "Unknown CPU"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            cpu_name = str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
    except Exception:
        pass

    phys_cores = psutil.cpu_count(logical=False) or 4
    log_threads = psutil.cpu_count(logical=True) or 8
    ram_gb = round(psutil.virtual_memory().total / (1024 ** 3))
    hz = get_primary_monitor_hz()
    vram_gb = get_gpu_vram_gb()

    # Оценка CPU (для PZ решают однопоток и L3-кэш, а не число потоков)
    cpu_up = cpu_name.upper()
    weak_cpu_kw = ("CELERON", "PENTIUM", "ATHLON", "FX-", "A4-", "A6-", "A8-", "A10-", "CORE(TM) I3", "I3-", "RYZEN 3")
    is_x3d = "X3D" in cpu_up
    is_apu_g = bool(re.search(r"RYZEN\s+[3579]\s+\d{4}G\b", cpu_up))
    is_mobile_u = bool(re.search(r"\d{4}U\b", cpu_up))
    is_modern_high_cpu = bool(
        (re.search(r"RYZEN\s+[79]\s+[5789]\d{3}", cpu_up) and not is_apu_g)
        or re.search(r"(I[79]-1[234]\d{2}|ULTRA\s+[79])", cpu_up)
    )

    if phys_cores <= 4 or any(x in cpu_up for x in weak_cpu_kw) or is_mobile_u:
        cpu_tier = "low"
    elif is_x3d or (phys_cores >= 8 and is_modern_high_cpu):
        cpu_tier = "high"
    elif phys_cores >= 6:
        cpu_tier = "mid"
    else:
        cpu_tier = "low"

    # Оценка GPU
    gpu_name = "Встроенная графика"
    has_discrete_gpu = False
    gpu_vendor = "igpu"
    gpu_tier = "low"
    try:
        gpus = []
        base_key = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_key) as root:
            for i in range(16):
                try:
                    sub = winreg.EnumKey(root, i)
                    if not sub.isdigit():
                        continue
                    with winreg.OpenKey(root, sub) as k:
                        val, _ = winreg.QueryValueEx(k, "DriverDesc")
                        name = str(val).strip()
                        if name and name not in gpus:
                            gpus.append(name)
                except OSError:
                    continue
        if len(gpus) > 1:
            gpus = [g for g in gpus if "BASIC DISPLAY" not in g.upper() and "PARSEC" not in g.upper()] or gpus
        if gpus:
            discrete = [
                g for g in gpus
                if any(x in g.upper() for x in ("NVIDIA", "RTX", "GTX", "RADEON RX", "RX ", "RADEON PRO", "ARC "))
                and "RADEON(TM) GRAPHICS" not in g.upper()
            ]
            if discrete:
                nv = [g for g in discrete if any(x in g.upper() for x in ("NVIDIA", "RTX", "GTX"))]
                gpu_name = nv[0] if nv else discrete[0]
                has_discrete_gpu = True
            else:
                gpu_name = gpus[0]

            up = gpu_name.upper()
            if any(x in up for x in ("NVIDIA", "RTX", "GTX")):
                gpu_vendor = "nvidia"
            elif any(x in up for x in ("AMD", "RADEON")):
                gpu_vendor = "amd"
            elif "INTEL" in up or "ARC" in up:
                gpu_vendor = "intel"

            is_laptop_gpu = any(x in up for x in ("LAPTOP", "MAX-Q", "MOBILE"))
            if has_discrete_gpu and not (vram_gb and vram_gb <= 2):
                high_gpu = bool(
                    re.search(r"RTX\s*(30[789]0|40[789]0|50[789]0|2080\s*TI)", up)
                    or re.search(r"RX\s*(6[89]\d{2}|7[89]\d{2}|90[789]\d)", up)
                )
                if is_laptop_gpu and not re.search(r"RTX\s*(40[89]0|50[89]0)", up):
                    high_gpu = False
                mid_gpu = bool(
                    re.search(r"RTX\s*(20[678]0|30[56]0|4060|5060)", up)
                    or re.search(r"GTX\s*(10[678]0|16[56]\d)", up)
                    or re.search(r"RX\s*(5[789]0|5[567]\d{2}|6[67]\d{2}|7[67]\d{2}|906\d)", up)
                    or re.search(r"ARC\s*[AB][57]\d{2}", up)
                )
                if high_gpu and (vram_gb == 0 or vram_gb >= 8):
                    gpu_tier = "high"
                elif mid_gpu or (vram_gb and vram_gb >= 4):
                    gpu_tier = "mid"
                else:
                    gpu_tier = "low"
    except Exception:
        pass

    # ОЗУ и VRAM работают только как ограничители снизу
    if ram_gb < 12 or (vram_gb and vram_gb < 4):
        mem_rank = 0
    elif ram_gb < 16 or (vram_gb and vram_gb < 6):
        mem_rank = 1
    else:
        mem_rank = 2

    rank_map = {"low": 0, "mid": 1, "high": 2}
    overall_rank = min(rank_map[cpu_tier], rank_map[gpu_tier], mem_rank)
    tier = {0: "Слабый ПК", 1: "Средний ПК", 2: "Мощный ПК"}[overall_rank]

    return {
        "cpu_name": cpu_name, "phys_cores": phys_cores, "log_threads": log_threads,
        "ram_gb": ram_gb, "hz": hz, "gpu_name": gpu_name,
        "has_discrete_gpu": has_discrete_gpu, "gpu_vendor": gpu_vendor,
        "cpu_tier": cpu_tier, "gpu_tier": gpu_tier, "vram_gb": vram_gb, "tier": tier,
    }

_JAVA_MAJOR_CACHE = {}

def get_pz_java_major(pz_dir):
    """Определяет мажорную версию jre64\\bin\\java.exe (17, 21, 25...) с кэшированием."""
    key = os.path.normcase(os.path.normpath(pz_dir or ""))
    if key in _JAVA_MAJOR_CACHE:
        return _JAVA_MAJOR_CACHE[key]
    java_exe = os.path.join(pz_dir, "jre64", "bin", "java.exe") if pz_dir else ""
    major = 17
    if java_exe and os.path.isfile(java_exe):
        try:
            res = subprocess.run(
                [java_exe, "-version"],
                capture_output=True, text=True, timeout=5, creationflags=CREATE_NO_WINDOW
            )
            out = (res.stderr or "") + "\n" + (res.stdout or "")
            m = re.search(r'version\s+"(\d+)(?:\.(\d+))?', out)
            if m:
                v1 = int(m.group(1))
                major = int(m.group(2)) if (v1 == 1 and m.group(2)) else v1
        except Exception:
            pass
    _JAVA_MAJOR_CACHE[key] = major
    return major

def build_preset_config(mode, base_cfg, specs=None):
    """Единая матрица настроек для карточек пресетов и автонастройки с учётом слабого звена и серверных сборок."""
    cfg = base_cfg.copy()
    cfg["fps_mode"] = mode
    if mode == "off":
        return cfg

    ram = (specs or {}).get("ram_gb", 16)
    cores = (specs or {}).get("phys_cores", 6)
    threads = (specs or {}).get("log_threads", cores * 2)
    is_4t = (threads <= 4)
    hz = (specs or {}).get("hz", 90)
    vram = (specs or {}).get("vram_gb", 0)
    has_dgpu = (specs or {}).get("has_discrete_gpu", True)
    gpu_vendor = (specs or {}).get("gpu_vendor", "nvidia" if has_dgpu else "igpu")
    cpu_tier = (specs or {}).get("cpu_tier", "mid" if cores <= 6 else "high")
    gpu_tier = (specs or {}).get("gpu_tier", "mid" if has_dgpu else "low")
    weak_pc = (specs or {}).get("tier") == "Слабый ПК" or cores <= 4 or ram < 12 or not has_dgpu or (0 < vram < 4)

    # 1. База Java / CPU (3G для 8 ГБ ОЗУ; 4G без PreTouch для <=4 потоков при 11-23 ГБ ОЗУ)
    if ram >= 30:
        cfg["ram"] = "10G"
    elif ram >= 20:
        cfg["ram"] = "8G"
    elif ram >= 14:
        cfg["ram"] = "4G" if is_4t else "6G"
    elif ram >= 11:
        cfg["ram"] = "4G"
    else:
        cfg["ram"] = "3G"

    low_gpu = (not has_dgpu) or (gpu_tier == "low") or (0 < vram <= 2)
    cfg["pzopt_fsr1"] = bool(low_gpu)
    cfg["ultra_stability"] = is_4t
    cfg["chunk_grid"] = "auto"
    cfg["gc"] = "G1GC"
    cfg["gc_pause"] = "20" if weak_pc else str(cfg.get("gc_pause", "10"))
    cfg["disable_perf_shm"] = True
    cfg["limit_gc_threads"] = True
    cfg["expand_code_cache"] = True
    cfg["zgc_no_uncommit"] = True
    cfg["jvm_pretouch"] = (ram >= 16 and not is_4t)
    cfg["deep_cpu_opt"] = (cpu_tier != "high")
    cfg["smooth_light"] = (not weak_pc)

    # 2. База GPU / OpenGL
    cfg["vsync"] = False
    cfg["display_mode"] = "fullscreen" if weak_pc else "borderless"
    cfg["tex_compression"] = True
    cfg["enable_mipmaps"] = True
    cfg["items_3d"] = True
    cfg["high_res_items"] = bool(has_dgpu and gpu_tier != "low" and ram >= 12 and (vram == 0 or vram >= 6))
    cfg["disable_lightning"] = True
    cfg["ui_offscreen"] = True
    cfg["gl_threaded"] = False

    if weak_pc:
        cfg["fps_cap"] = "60"
    elif hz <= 65:
        cfg["fps_cap"] = "90"
    elif hz <= 78:
        cfg["fps_cap"] = "75"
    elif hz <= 95:
        cfg["fps_cap"] = "90"
    elif hz <= 125:
        cfg["fps_cap"] = "120"
    else:
        cfg["fps_cap"] = "120" if cpu_tier != "high" else "144"
    cfg["menu_fps"] = cfg["fps_cap"]

    # 3. Индивидуальные параметры каждой карточки
    if mode == "potato":
        cfg["gc"] = "G1GC"
        cfg["world_tex"] = "1"
        # autotune_weak_pc_zoom_75
        if not has_dgpu or (0 < vram <= 2):
            cfg["vehicle_tex"] = "1"   # 256px (VRAM <= 2 ГБ и встройки)
            cfg["max_zoom"] = "75" if weak_pc else "125"
        elif ram < 12:
            cfg["vehicle_tex"] = "2"   # 512px
            cfg["max_zoom"] = "75" if weak_pc else "125"
        elif 0 < vram <= 4:
            cfg["vehicle_tex"] = "3"   # 1024px
            cfg["max_zoom"] = "75" if weak_pc else "150"
        else:
            cfg["vehicle_tex"] = "4"   # 2048px
            cfg["max_zoom"] = "75" if weak_pc else ("125" if cpu_tier != "high" else "175")
        cfg["limit_max_zoom"] = True
        cfg["deep_cpu_opt"] = True
        cfg["ui_fps"] = "30"
        cfg["disable_rain_all"] = True
        cfg["disable_wind"] = True
        cfg["disable_camera_pan"] = True
        cfg["show_hud"] = False
        cfg["items_3d"] = bool(has_dgpu and gpu_tier != "low" and (vram == 0 or vram >= 4))
        cfg["high_res_items"] = bool(has_dgpu and gpu_tier != "low" and ram >= 12 and (vram == 0 or vram >= 6))
    elif mode == "ultra_fps":
        cfg["world_tex"] = "2" if (gpu_tier in ("mid", "high") and ram >= 12 and (vram == 0 or vram >= 4)) else "1"
        cfg["vehicle_tex"] = "2" if ram < 12 else ("4" if (has_dgpu and (vram == 0 or vram > 4)) else "3")
        cfg["max_zoom"] = "200" if cpu_tier == "high" else "175"
        cfg["limit_max_zoom"] = True
        cfg["ui_fps"] = "30" if weak_pc else "45"
        cfg["disable_rain_all"] = True
        cfg["disable_wind"] = True
        cfg["disable_camera_pan"] = False
    elif mode == "stream_balance":
        cfg["world_tex"] = "3" if (gpu_tier == "high" and (vram == 0 or vram >= 6)) else "2"
        cfg["vehicle_tex"] = "4" if (has_dgpu and (vram == 0 or vram > 4)) else "3"
        cfg["max_zoom"] = "250" if cpu_tier == "high" else "200"
        cfg["limit_max_zoom"] = (cfg["max_zoom"] != "250")
        cfg["ui_fps"] = "60" if cpu_tier == "high" else "45"
        cfg["disable_rain_all"] = False
        cfg["disable_wind"] = False
        cfg["disable_camera_pan"] = False
    elif mode == "cpu_only":
        cfg["world_tex"] = "3" if (gpu_tier == "high" and (vram == 0 or vram >= 6)) else "2"
        cfg["vehicle_tex"] = "4" if (has_dgpu and (vram == 0 or vram > 4)) else "3"
        cfg["max_zoom"] = "250"
        cfg["limit_max_zoom"] = False
        cfg["ui_fps"] = "45"
        cfg["disable_rain_all"] = False
        cfg["disable_wind"] = False
        cfg["disable_camera_pan"] = False

    return cfg

def compute_optimal_config(specs, base_cfg, style="max_fps"):
    cores = specs["phys_cores"]
    has_dgpu = specs["has_discrete_gpu"]
    weak_pc = (specs.get("tier") == "Слабый ПК")
    strong_pc = (specs.get("tier") == "Мощный ПК")

    if weak_pc or style == "max_fps":
        target_mode = "potato"
    else:
        target_mode = "stream_balance" if strong_pc else "ultra_fps"

    cfg = build_preset_config(target_mode, base_cfg, specs)

    # Системные настройки Windows
    cfg["show_hud"] = (target_mode != "potato")
    cfg["hud_corner"] = cfg.get("hud_corner", "top_left")
    cfg["turbo_cpu"] = True
    cfg["pin_cores"] = (cores >= 8)
    cfg["high_power"] = True
    cfg["timer_1ms"] = True
    cfg["force_gpu"] = has_dgpu
    cfg["disable_fso"] = not is_windows_11()
    cfg["disable_gamedvr"] = True
    cfg["win11_windowed_opt"] = is_windows_11()
    cfg["nv_opengl_dxgi"] = (has_dgpu and specs.get("gpu_vendor") == "nvidia")
    cfg["throttle_browsers"] = True
    cfg["trim_bg_ram"] = True
    cfg["periodic_ram_trim"] = True

    pzopt_on = is_pzopt_present(cfg.get("pz_dir", ""))
    cfg["hatelove_agent_enabled"] = True
    cfg["hatelove_vram_steady"] = not pzopt_on
    cfg["hatelove_gl_state_shadow"] = not pzopt_on
    cfg["hatelove_gl_uniform_shadow"] = not pzopt_on
    cfg["hatelove_gl_error_filter"] = not pzopt_on
    cfg["hatelove_direct_ram_guard"] = True
    cfg["hatelove_async_console"] = True
    cfg["hatelove_thread_sculpt"] = not pzopt_on
    cfg["hatelove_font_cache"] = True
    cfg["hatelove_fmod_voice_cap"] = True
    cfg["hatelove_vram_telemetry"] = True
    cfg["hatelove_safe_mode"] = False
    return cfg

# ===================== CORE ENGINE =====================

def load_config():
    cfg = DEFAULT_CONFIG.copy()
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if str(loaded.get("world_tex", "")) == "0":
                    loaded["world_tex"] = "1"
                cfg.update(loaded)
                if "smooth_light" not in loaded and "smooth_frametime" in loaded:
                    cfg["smooth_light"] = bool(loaded["smooth_frametime"])
                if "ui_fps" not in loaded:
                    if loaded.get("smooth_ui"):
                        cfg["ui_fps"] = "60"
                    elif cfg.get("fps_mode") == "potato" or cfg.get("ultra_stability"):
                        cfg["ui_fps"] = "30"
                    else:
                        cfg["ui_fps"] = "45"
        except Exception:
            pass
    cfg["menu_fps"] = cfg.get("fps_cap", "90")
    if not cfg.get("pz_dir") or not os.path.exists(os.path.join(cfg["pz_dir"], "ProjectZomboid64.json")):
        detected = auto_detect_pz()
        if detected:
            cfg["pz_dir"] = detected
    return cfg


def sync_cfg_from_game_options(cfg):
    """Подхватывает ручные изменения игрока из Zomboid/options.ini, чтобы лаунчер не откатывал их."""
    if not os.path.isfile(OPTIONS_PATH):
        return False
    raw = {}
    try:
        with open(OPTIONS_PATH, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.split("=", 1)
                    raw[k.strip()] = v.strip()
    except Exception:
        return False

    pzo_game_fps = 0
    fc_pzo = os.path.join(ZOMBOID_USER_DIR, "pzopt", "framecap.ini")
    if os.path.isfile(fc_pzo):
        try:
            with open(fc_pzo, "r", encoding="utf-8", errors="ignore") as f:
                for ln in f:
                    if ln.strip().startswith("gameFps="):
                        val = ln.split("=", 1)[1].strip()
                        if val.isdigit():
                            pzo_game_fps = int(val)
        except Exception:
            pass

    if raw.get("uncappedFPS", "").lower() == "true":
        cfg["fps_cap"] = "uncapped"
    elif pzo_game_fps > 244:
        cfg["fps_cap"] = "240"
    elif raw.get("frameRate", "").isdigit():
        fr_val = int(raw["frameRate"])
        valid_caps = (60, 75, 90, 120, 144, 240)
        cfg["fps_cap"] = str(min(valid_caps, key=lambda c: abs(c - fr_val)))
    cfg["menu_fps"] = cfg.get("fps_cap", "90")

    if "vsync" in raw:
        cfg["vsync"] = (raw["vsync"].lower() == "true")
    if raw.get("fullScreen", "").lower() == "true":
        cfg["display_mode"] = "fullscreen"
    elif raw.get("borderless", "").lower() == "true":
        cfg["display_mode"] = "borderless"

    if raw.get("uiRenderFPS", "") in ("20", "30", "45", "60"):
        cfg["ui_fps"] = raw["uiRenderFPS"]
    if "uiRenderOffscreen" in raw:
        cfg["ui_offscreen"] = (raw["uiRenderOffscreen"].lower() == "true")
    if raw.get("maxTextureSize", "") in ("1", "2", "3", "4"):
        cfg["world_tex"] = raw["maxTextureSize"]
    if raw.get("maxVehicleTextureSize", "") in ("1", "2", "3", "4"):
        cfg["vehicle_tex"] = raw["maxVehicleTextureSize"]
    if "textureCompression" in raw:
        cfg["tex_compression"] = (raw["textureCompression"].lower() == "true")
    if "modelTextureMipmaps" in raw:
        cfg["enable_mipmaps"] = (raw["modelTextureMipmaps"].lower() == "true")
    if "doWindSpriteEffects" in raw:
        cfg["disable_wind"] = (raw["doWindSpriteEffects"].lower() == "false")
    if "renderPrecipitation" in raw:
        cfg["disable_rain_all"] = (raw["renderPrecipitation"] == "3")
    if "renderPrecipIndoors" in raw:
        cfg["no_precip_indoors"] = (raw["renderPrecipIndoors"].lower() == "false")
    if "disableLightningDuringStorms" in raw:
        cfg["disable_lightning"] = (raw["disableLightningDuringStorms"].lower() == "true")
    if "panCameraWhileDriving" in raw:
        cfg["disable_camera_pan"] = (raw["panCameraWhileDriving"].lower() == "false")
    if raw.get("lightFPS", "").isdigit():
        light_thr = 20 if cfg.get("deep_cpu_opt", True) else 25
        cfg["smooth_light"] = (int(raw["lightFPS"]) >= light_thr)
    if "meleeOutline" in raw:
        cfg["melee_outline"] = (raw["meleeOutline"].lower() == "true")
    if "3DGroundItem" in raw:
        cfg["items_3d"] = (raw["3DGroundItem"].lower() == "true")
    if "highResPlacedItems" in raw:
        cfg["high_res_items"] = (raw["highResPlacedItems"].lower() == "true")
    if "corpseShadows" in raw:
        cfg["disable_corpse_shadows"] = (raw["corpseShadows"].lower() == "false")
    if raw.get("maxActiveRagdolls", "").isdigit():
        cfg["limit_ragdolls"] = (int(raw["maxActiveRagdolls"]) <= 8)
    if "tieredZombieUpdates" in raw:
        cfg["tiered_zombie_updates"] = (raw["tieredZombieUpdates"].lower() == "true")
    if "bloodDecals" in raw:
        cfg["disable_blood_decals"] = (raw["bloodDecals"] == "0")

    if "fontSize" in raw:
        if raw.get("fontSize") == "1" and raw.get("inventoryFont") == "Small":
            cfg["ui_size"] = "mini"
        elif raw.get("fontSize") == "2" and raw.get("inventoryFont") == "Medium":
            cfg["ui_size"] = "default"
        else:
            cfg["ui_size"] = "keep"

    if "zoomLevels2x" in raw or "zoomLevels1x" in raw:
        z_raw = raw.get("zoomLevels2x") or raw.get("zoomLevels1x") or ""
        try:
            nums = [int(x) for x in z_raw.split(";") if x.strip().isdigit()]
            if not nums:
                top_z = "100"
            else:
                max_z = max(nums)
                if max_z <= 50:
                    top_z = "75"
                elif max_z <= 100:
                    top_z = "100"
                else:
                    valid_out = (125, 150, 175, 200, 250)
                    top_z = str(min(valid_out, key=lambda s: abs(s - max_z)))
            cfg["max_zoom"] = top_z
            cfg["limit_max_zoom"] = (top_z != "250")
        except Exception:
            pass
    return True


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=4, ensure_ascii=False)
    except Exception:
        pass


def write_session_log(lines):
    try:
        with open(SESSION_LOG_PATH, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    except Exception:
        pass


def read_options_status():
    res = {
        "exists": False, "frameRate": "?", "uncappedFPS": "?",
        "renderPrecipitation": "?", "doWindSpriteEffects": "?",
        "maxTextureSize": "?", "maxVehicleTextureSize": "?",
    }
    if not os.path.exists(OPTIONS_PATH):
        return res
    res["exists"] = True
    try:
        with open(OPTIONS_PATH, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                if k in res:
                    res[k] = v.strip()
    except Exception:
        pass
    return res


def get_active_power_guid():
    try:
        res = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
        m = re.search(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})", res.stdout)
        return m.group(1) if m else None
    except Exception:
        return None


def find_or_create_ultimate_power_guid():
    try:
        res = subprocess.run(["powercfg", "/list"], capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
        for line in res.stdout.splitlines():
            low = line.lower()
            if "ultimate performance" in low or "максимальная производительность" in low:
                m = re.search(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})", line)
                if m:
                    return m.group(1)
        dup = subprocess.run(["powercfg", "-duplicatescheme", ULTIMATE_BASE_GUID], capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
        m = re.search(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})", dup.stdout)
        if m:
            return m.group(1)
    except Exception:
        pass
    return HIGH_PERF_GUID


def set_power_guid(guid):
    if guid:
        try:
            subprocess.run(["powercfg", "/setactive", guid], creationflags=CREATE_NO_WINDOW)
        except Exception:
            pass


def enforce_dedicated_gpu(pz_dir, enable=True):
    exe_path = os.path.normpath(os.path.join(pz_dir, "ProjectZomboid64.exe"))
    if not os.path.exists(exe_path):
        return False
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\DirectX\UserGpuPreferences") as key:
            if enable:
                winreg.SetValueEx(key, exe_path, 0, winreg.REG_SZ, "GpuPreference=2;")
            else:
                try:
                    winreg.DeleteValue(key, exe_path)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


def set_disable_fso(pz_dir, enable=True):
    exe_path = os.path.normpath(os.path.join(pz_dir, "ProjectZomboid64.exe"))
    if not os.path.exists(exe_path):
        return False
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers") as key:
            if enable:
                winreg.SetValueEx(key, exe_path, 0, winreg.REG_SZ, "~ DISABLEDXMAXIMIZEDWINDOWEDMODE")
            else:
                try:
                    winreg.DeleteValue(key, exe_path)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


def set_disable_gamedvr(disable=True):
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"System\GameConfigStore") as k:
            winreg.SetValueEx(k, "GameDVR_Enabled", 0, winreg.REG_DWORD, 0 if disable else 1)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\GameDVR") as k:
            winreg.SetValueEx(k, "AppCaptureEnabled", 0, winreg.REG_DWORD, 0 if disable else 1)
        return True
    except Exception:
        return False


def set_win11_windowed_opt(enable=True):
    """Включает/отключает «Оптимизации для игр в оконном режиме» (Win11), не затирая остальные флаги DirectX."""
    if not is_windows_11():
        return False
    try:
        key_path = r"Software\Microsoft\DirectX\UserGpuPreferences"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as k:
            try:
                cur_val, _ = winreg.QueryValueEx(k, "DirectXUserGlobalSettings")
                cur_val = str(cur_val)
            except FileNotFoundError:
                cur_val = ""
            parts = [p.strip() for p in cur_val.split(";") if p.strip()]
            new_parts, found = [], False
            for p in parts:
                if p.lower().startswith("swapeffectupgradeenable="):
                    new_parts.append(f"SwapEffectUpgradeEnable={'1' if enable else '0'}")
                    found = True
                else:
                    new_parts.append(p)
            if not found:
                new_parts.append(f"SwapEffectUpgradeEnable={'1' if enable else '0'}")
            winreg.SetValueEx(k, "DirectXUserGlobalSettings", 0, winreg.REG_SZ, ";".join(new_parts) + ";")
        return True
    except Exception:
        return False


_NVAPI_LOCK = threading.Lock()


class _NVDRS_BINARY_SETTING(ctypes.Structure):
    _fields_ = [
        ("valueLength", ctypes.c_uint32),
        ("valueData", ctypes.c_uint8 * 4096),
    ]


class _NVDRS_VALUE_UNION(ctypes.Union):
    _fields_ = [
        ("u32Value", ctypes.c_uint32),
        ("binaryValue", _NVDRS_BINARY_SETTING),
        ("wszValue", ctypes.c_uint16 * 2048),
    ]


class _NVDRS_SETTING(ctypes.Structure):
    _fields_ = [
        ("version", ctypes.c_uint32),
        ("settingName", ctypes.c_uint16 * 2048),
        ("settingId", ctypes.c_uint32),
        ("settingType", ctypes.c_uint32),
        ("settingLocation", ctypes.c_uint32),
        ("isCurrentPredefined", ctypes.c_uint32),
        ("isPredefinedValid", ctypes.c_uint32),
        ("predefinedValue", _NVDRS_VALUE_UNION),
        ("currentValue", _NVDRS_VALUE_UNION),
    ]


class _NVDRS_PROFILE(ctypes.Structure):
    _fields_ = [
        ("version", ctypes.c_uint32),
        ("profileName", ctypes.c_uint16 * 2048),
        ("gpuSupport", ctypes.c_uint32),
        ("isPredefined", ctypes.c_uint32),
        ("numOfApps", ctypes.c_uint32),
        ("numOfSettings", ctypes.c_uint32),
    ]


class _NVDRS_APPLICATION_V1(ctypes.Structure):
    _fields_ = [
        ("version", ctypes.c_uint32),
        ("isPredefined", ctypes.c_uint32),
        ("appName", ctypes.c_uint16 * 2048),
        ("userFriendlyName", ctypes.c_uint16 * 2048),
        ("launcher", ctypes.c_uint16 * 2048),
    ]


def _nv_unicode_buf(text):
    buf = (ctypes.c_uint16 * 2048)()
    raw = str(text).encode("utf-16-le")[:4094]
    ctypes.memmove(buf, raw, len(raw))
    return buf


def apply_nvidia_opengl_profile(pz_dir="", enable=True, vsync=False, gl_threaded=None):
    """Настраивает профиль ProjectZomboid64.exe в драйвере NVIDIA через nvapi64.dll (OpenGL → DXGI Swapchain)."""
    with _NVAPI_LOCK:
        try:
            nvapi = ctypes.WinDLL("nvapi64.dll")
            qi = nvapi.nvapi_QueryInterface
            qi.argtypes = [ctypes.c_uint32]
            qi.restype = ctypes.c_void_p
        except Exception:
            return False, "NVIDIA драйвер не обнаружен"

        def _fn(fid, *sig):
            addr = qi(fid)
            if not addr:
                return None
            return ctypes.CFUNCTYPE(ctypes.c_int32, *sig)(addr)

        nv_init = _fn(0x0150E828)
        nv_unload = _fn(0xD22BDD7E)
        drs_create_sess = _fn(0x0694D52E, ctypes.POINTER(ctypes.c_void_p))
        drs_destroy_sess = _fn(0xDAD9CFF8, ctypes.c_void_p)
        drs_load = _fn(0x375DBD6B, ctypes.c_void_p)
        drs_save = _fn(0xFCBC7E14, ctypes.c_void_p)
        drs_find_prof = _fn(0x7E4A9A0B, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
        drs_create_prof = _fn(0xCC176068, ctypes.c_void_p, ctypes.POINTER(_NVDRS_PROFILE), ctypes.POINTER(ctypes.c_void_p))
        drs_find_app = _fn(0xEEE566B2, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(_NVDRS_APPLICATION_V1))
        drs_create_app = _fn(0x4347A9DE, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_NVDRS_APPLICATION_V1))
        drs_set = _fn(0x577DD202, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_NVDRS_SETTING))

        if not all((nv_init, nv_unload, drs_create_sess, drs_destroy_sess, drs_load, drs_save, drs_find_prof, drs_create_prof, drs_find_app, drs_create_app, drs_set)):
            return False, "NVAPI DRS недоступен"

        inited = False
        sess = ctypes.c_void_p()
        try:
            if nv_init() != 0:
                return False, "Ошибка NvAPI_Initialize"
            inited = True
            if drs_create_sess(ctypes.byref(sess)) != 0 or not sess.value:
                return False, "Ошибка создания сессии NVAPI"
            if drs_load(sess) != 0:
                return False, "Ошибка загрузки профилей NVIDIA"

            h_prof = ctypes.c_void_p()
            app_name = _nv_unicode_buf("projectzomboid64.exe")
            app_info = _NVDRS_APPLICATION_V1()
            app_info.version = (1 << 16) | ctypes.sizeof(_NVDRS_APPLICATION_V1)

            if drs_find_app(sess, ctypes.byref(app_name), ctypes.byref(h_prof), ctypes.byref(app_info)) != 0 or not h_prof.value:
                prof_name = _nv_unicode_buf("Project Zomboid")
                if drs_find_prof(sess, ctypes.byref(prof_name), ctypes.byref(h_prof)) != 0 or not h_prof.value:
                    prof = _NVDRS_PROFILE()
                    prof.version = (1 << 16) | ctypes.sizeof(_NVDRS_PROFILE)
                    ctypes.memmove(prof.profileName, prof_name, ctypes.sizeof(prof_name))
                    if drs_create_prof(sess, ctypes.byref(prof), ctypes.byref(h_prof)) != 0 or not h_prof.value:
                        return False, "Не удалось создать профиль NVIDIA"

                new_app = _NVDRS_APPLICATION_V1()
                new_app.version = (1 << 16) | ctypes.sizeof(_NVDRS_APPLICATION_V1)
                ctypes.memmove(new_app.appName, app_name, ctypes.sizeof(app_name))
                uf = _nv_unicode_buf("Project Zomboid")
                ctypes.memmove(new_app.userFriendlyName, uf, ctypes.sizeof(uf))
                drs_create_app(sess, h_prof, ctypes.byref(new_app))

            def _set_dword(setting_id, val):
                st = _NVDRS_SETTING()
                st.version = (1 << 16) | ctypes.sizeof(_NVDRS_SETTING)
                st.settingId = setting_id
                st.settingType = 0  # NVDRS_DWORD_TYPE
                st.currentValue.u32Value = val
                return drs_set(sess, h_prof, ctypes.byref(st)) == 0

            if enable:
                _set_dword(0x20D690F8, 2)  # OGL_CPL_PREFER_DXPRESENT = Prefer layered on DXGI Swapchain
                _set_dword(0x1057EB71, 1)  # PREFERRED_PSTATE = Prefer Maximum Performance
                _set_dword(0x64B54170, 1)  # PREFERRED_REFRESH_RATE = Highest Available
                _set_dword(0x00A879CF, 0x60925292 if vsync else 0x08416747)  # VSYNC = App / Force Off
                _set_dword(0x007BA09E, 1)  # PRERENDERLIMIT = 1 (минимум инпут-лага)
                _set_dword(0x00198FFF, 1)  # PS_SHADERDISKCACHE = Enable
                _set_dword(0x00AC8497, 0x2800)  # PS_SHADERDISKCACHE_MAX_SIZE = 10 GB
            else:
                _set_dword(0x20D690F8, 0)  # OGL_CPL_PREFER_DXPRESENT = Auto
                _set_dword(0x007BA09E, 0)  # PRERENDERLIMIT = App controlled

            if gl_threaded is None:
                _set_dword(0x20C1221E, 0)  # OGL_THREAD_CONTROL = Auto
            else:
                _set_dword(0x20C1221E, 1 if gl_threaded else 2)  # 1 = Enable, 2 = Disable

            if drs_save(sess) != 0:
                return False, "Не удалось сохранить профиль NVIDIA"
            mt_lbl = "" if gl_threaded is None else (" + OpenGL MT ВКЛ" if gl_threaded else " + OpenGL MT ВЫКЛ")
            return True, (("DXGI Swapchain + Макс. Гц + PreRender=1 + Кэш шейдеров 10ГБ" if enable else "OpenGL DXGI сброшен на Авто") + mt_lbl)
        except Exception as e:
            return False, f"NVAPI ошибка: {e}"
        finally:
            if sess.value:
                try:
                    drs_destroy_sess(sess)
                except Exception:
                    pass
            if inited:
                try:
                    nv_unload()
                except Exception:
                    pass


class SHELLEXECUTEINFOW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("fMask", ctypes.c_ulong),
        ("hwnd", wintypes.HWND),
        ("lpVerb", wintypes.LPCWSTR),
        ("lpFile", wintypes.LPCWSTR),
        ("lpParameters", wintypes.LPCWSTR),
        ("lpDirectory", wintypes.LPCWSTR),
        ("nShow", ctypes.c_int),
        ("hInstApp", wintypes.HINSTANCE),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", wintypes.LPCWSTR),
        ("hkeyClass", wintypes.HKEY),
        ("dwHotKey", wintypes.DWORD),
        ("hIconOrMonitor", wintypes.HANDLE),
        ("hProcess", wintypes.HANDLE),
    ]


def run_elevated_cmd(exe_file, params, hwnd=None):
    """Запускает системную утилиту от имени администратора через ShellExecuteExW (UAC) и ждёт завершения."""
    try:
        sei = SHELLEXECUTEINFOW()
        sei.cbSize = ctypes.sizeof(SHELLEXECUTEINFOW)
        sei.fMask = 0x00000040  # SEE_MASK_NOCLOSEPROCESS
        sei.hwnd = wintypes.HWND(hwnd) if hwnd else None
        sei.lpVerb = "runas"
        sei.lpFile = exe_file
        sei.lpParameters = params
        sei.nShow = 0  # SW_HIDE

        shell32 = ctypes.windll.shell32
        shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
        shell32.ShellExecuteExW.restype = wintypes.BOOL

        if not shell32.ShellExecuteExW(ctypes.byref(sei)):
            err = ctypes.get_last_error() or ctypes.windll.kernel32.GetLastError()
            if err == 1223:
                return False, "Запрос прав администратора отменён пользователем."
            return False, f"Не удалось вызвать окно UAC (код ошибки Windows: {err})."

        if sei.hProcess:
            ctypes.windll.kernel32.WaitForSingleObject(sei.hProcess, 20000)
            exit_code = wintypes.DWORD(0)
            ctypes.windll.kernel32.GetExitCodeProcess(sei.hProcess, ctypes.byref(exit_code))
            ctypes.windll.kernel32.CloseHandle(sei.hProcess)
            return (exit_code.value == 0), f"Код завершения: {exit_code.value}"
        return True, "Выполнено"
    except Exception as e:
        return False, f"Ошибка запуска UAC: {e}"


def is_win11_global_timer_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\kernel") as k:
            val, _ = winreg.QueryValueEx(k, "GlobalTimerResolutionRequests")
            return int(val) == 1
    except Exception:
        return False


def enable_win11_global_timer(hwnd=None):
    ok, msg = run_elevated_cmd(
        "reg.exe",
        r'add "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\kernel" /v GlobalTimerResolutionRequests /t REG_DWORD /d 1 /f',
        hwnd=hwnd,
    )
    if ok and is_win11_global_timer_enabled():
        return True, "Подтверждено! Глобальный таймер Windows 11 включён (GlobalTimerResolutionRequests=1).\nПерезагрузите ПК один раз, чтобы таймер 1 мс начал работать внутри игры."
    if not ok:
        return False, msg
    return False, "Команда выполнена, но параметр в реестре не подтвердился."


def add_defender_exclusions(pz_dir, hwnd=None):
    paths = [pz_dir, ZOMBOID_USER_DIR, APP_DIR]
    if pz_dir:
        steamapps = os.path.dirname(os.path.dirname(os.path.normpath(pz_dir)))
        ws_path = os.path.join(steamapps, "workshop", "content", "108600")
        if os.path.exists(ws_path):
            paths.append(ws_path)

    valid_paths = [os.path.normpath(p) for p in paths if p and os.path.exists(p)]
    if not valid_paths:
        return False, "Папки игры не найдены. Сначала укажите путь к ProjectZomboid на главном экране."

    try:
        app = QApplication.instance()
        if app:
            app.clipboard().setText(valid_paths[0])
    except Exception:
        pass

    try:
        os.startfile("windowsdefender://threatsettings")
    except Exception:
        pass

    bullet_list = "\n".join(f"• {p}" for p in valid_paths)
    return True, (
        "Открыт раздел «Безопасность Windows → Параметры защиты от вирусов».\n\n"
        "Пролистайте вниз до «Исключения → Добавление или удаление исключений» и добавьте папки:\n"
        f"{bullet_list}\n\n"
        f"Путь к папке игры уже скопирован в буфер обмена ({valid_paths[0]})."
    )


def clean_nvidia_glcache():
    gl_dir = os.path.join(os.environ.get("LOCALAPPDATA", ""), "NVIDIA", "GLCache")
    freed, count = 0, 0
    if os.path.exists(gl_dir):
        for root_d, _, files in os.walk(gl_dir):
            for fname in files:
                fpath = os.path.join(root_d, fname)
                try:
                    freed += os.path.getsize(fpath)
                    os.remove(fpath)
                    count += 1
                except Exception:
                    pass
    return count, freed / (1024 * 1024)


def reset_mp_server_cache():
    mp_dir = os.path.join(ZOMBOID_USER_DIR, "Saves", "Multiplayer")
    if not os.path.exists(mp_dir):
        return 0
    stamp = time.strftime("%H%M%S")
    renamed = 0
    for entry in os.listdir(mp_dir):
        full = os.path.join(mp_dir, entry)
        if os.path.isdir(full) and not entry.endswith("_old") and "_bak_" not in entry:
            try:
                os.rename(full, f"{full}_bak_{stamp}")
                renamed += 1
            except Exception:
                pass
    return renamed


def trim_background_memory():
    PROCESS_SET_QUOTA = 0x0100
    PROCESS_QUERY_INFORMATION = 0x0400
    trimmed = 0
    my_pid = os.getpid()
    for p in psutil.process_iter(["pid", "name"]):
        try:
            pid = p.info["pid"]
            name = (p.info["name"] or "").lower()
            if pid == my_pid or name in PROTECTED_PROCS or not name:
                continue
            if name in THROTTLE_TARGETS:
                handle = ctypes.windll.kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_QUERY_INFORMATION, False, pid)
                if handle:
                    ctypes.windll.psapi.EmptyWorkingSet(handle)
                    ctypes.windll.kernel32.CloseHandle(handle)
                    trimmed += 1
        except Exception:
            pass
    return trimmed


def install_valentin_shader(pz_dir):
    if not pz_dir or not os.path.exists(pz_dir):
        return False, "Сначала укажите папку с Project Zomboid."

    preset_file = "Valentin_Shader.ini"
    preset_path = os.path.join(pz_dir, preset_file)
    try:
        with open(preset_path, "w", encoding="utf-8") as f:
            f.write(load_valentin_shader_text())
    except Exception as e:
        return False, f"Не удалось записать файл пресета: {e}"

    reshade_ini = os.path.join(pz_dir, "ReShade.ini")
    reshade_dll = os.path.join(pz_dir, "opengl32.dll")
    linked = False
    if os.path.exists(reshade_ini):
        try:
            with open(reshade_ini, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.read().splitlines()
            out, replaced = [], False
            for line in lines:
                if line.strip().startswith("PresetPath="):
                    out.append(f"PresetPath=.\\{preset_file}")
                    replaced = True
                else:
                    out.append(line)
            if not replaced:
                out.append(f"PresetPath=.\\{preset_file}")
            with open(reshade_ini, "w", encoding="utf-8") as f:
                f.write("\n".join(out) + "\n")
            linked = True
        except Exception:
            pass

    if os.path.exists(reshade_dll):
        msg = f"«Шейдер от Валентина» установлен:\n{preset_path}\n\n"
        msg += "ReShade найден, пресет подключён автоматически." if linked else "Выберите Valentin_Shader.ini в меню ReShade (клавиша Home в игре)."
        return True, msg
    return True, (
        f"Файл пресета создан:\n{preset_path}\n\n"
        "ReShade пока не установлен. Нажмите «Установить ReShade», выберите папку игры и файл ProjectZomboid64.exe → OpenGL → SweetFX."
    )



# ===================== HATELOVE CLIENT AGENT & SMART AFFINITY =====================

def get_hatelove_agent_path(pz_dir):
    if not pz_dir:
        return ""
    return os.path.join(os.path.normpath(pz_dir), "hatelove", "hatelove-agent.jar")


def is_hatelove_agent_present(pz_dir):
    p = get_hatelove_agent_path(pz_dir)
    try:
        return bool(p and os.path.isfile(p) and os.path.getsize(p) >= 4096)
    except Exception:
        return False


def find_local_hatelove_agent():
    """Ищет локально собранный или лежащий рядом hatelove-agent.jar (fallback без GitHub)."""
    candidates = [
        os.path.join(APP_DIR, HATELOVE_AGENT_ASSET),
        os.path.join(APP_DIR, "hatelove", HATELOVE_AGENT_ASSET),
        get_resource_path(HATELOVE_AGENT_ASSET),
        r"C:\hatelove-agent\hatelove-agent.jar",
    ]
    for p in candidates:
        try:
            if p and os.path.isfile(p) and os.path.getsize(p) >= 4096:
                return os.path.normpath(p)
        except Exception:
            pass
    return ""


def _get_installed_hatelove_agent_meta(pz_dir):
    meta = {"tag": "", "asset_updated": "", "source": ""}
    if not pz_dir:
        return meta
    vp = os.path.join(pz_dir, "hatelove", "hatelove-agent-version.txt")
    if os.path.isfile(vp):
        try:
            with open(vp, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if "=" in line:
                        k, v = line.split("=", 1)
                        meta[k.strip()] = v.strip()
        except Exception:
            pass
    return meta


def install_or_update_hatelove_agent(pz_dir, stage_cb=None, timeout=15):
    """Скачивает hatelove-agent.jar из GitHub Releases (или копирует локальный fallback) в <pz_dir>\\hatelove."""
    def _emit(txt):
        if callable(stage_cb):
            try:
                stage_cb(txt)
            except Exception:
                pass

    if not pz_dir or not os.path.isdir(pz_dir):
        return False, "Папка Project Zomboid не указана."

    dest_dir = os.path.join(os.path.normpath(pz_dir), "hatelove")
    dest_jar = os.path.join(dest_dir, HATELOVE_AGENT_ASSET)
    meta = _get_installed_hatelove_agent_meta(pz_dir)
    already = is_hatelove_agent_present(pz_dir)

    repo = str(APP_GITHUB_REPO or "").strip().strip("/")
    gh_url, gh_tag, gh_upd = "", "", ""
    if repo:
        try:
            _emit("Проверка актуального hatelove-agent.jar на GitHub...")
            req = urllib.request.Request(
                f"https://api.github.com/repos/{repo}/releases?per_page=10",
                headers={"Accept": "application/vnd.github+json", "User-Agent": f"HATElove-Optimizator/{APP_VERSION}"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                releases = json.loads(resp.read().decode("utf-8"))
            for rel in releases:
                if rel.get("draft"):
                    continue
                tag = str(rel.get("tag_name") or rel.get("name") or "").strip()
                for asset in rel.get("assets", []):
                    if str(asset.get("name") or "").lower() == HATELOVE_AGENT_ASSET.lower():
                        gh_url = asset.get("browser_download_url") or ""
                        gh_tag = tag
                        gh_upd = str(asset.get("updated_at") or rel.get("published_at") or "").strip()
                        break
                if gh_url:
                    break
        except Exception:
            gh_url = ""

    if gh_url:
        if already and gh_upd and meta.get("asset_updated") == gh_upd:
            return True, f"актуальная версия ({gh_tag or 'GitHub'})"
        try:
            os.makedirs(dest_dir, exist_ok=True)
            tmp_jar = dest_jar + ".tmp"
            _emit(f"Скачивание hatelove-agent.jar ({gh_tag or 'latest'})...")
            dl_req = urllib.request.Request(gh_url, headers={"User-Agent": f"HATElove-Optimizator/{APP_VERSION}"})
            with urllib.request.urlopen(dl_req, timeout=max(15, timeout)) as r_in, open(tmp_jar, "wb") as f_out:
                total = int(r_in.headers.get("Content-Length") or 0)
                done = 0
                last_pct = -1
                while True:
                    chunk = r_in.read(65536)
                    if not chunk:
                        break
                    f_out.write(chunk)
                    done += len(chunk)
                    if total > 0:
                        pct = min(100, int(done * 100 / total))
                        if pct != last_pct:
                            last_pct = pct
                            _emit(f"Скачивание hatelove-agent.jar ({gh_tag or 'latest'}) ({pct}%)...")
            if os.path.getsize(tmp_jar) < 4096:
                os.remove(tmp_jar)
                raise RuntimeError("скачанный JAR слишком мал")
            os.replace(tmp_jar, dest_jar)
            with open(os.path.join(dest_dir, "hatelove-agent-version.txt"), "w", encoding="utf-8") as vf:
                vf.write(f"source=GitHub\ntag={gh_tag}\nasset_updated={gh_upd}\n")
            return True, f"установлен с GitHub ({gh_tag or 'latest'})"
        except Exception as e:
            if os.path.exists(dest_jar + ".tmp"):
                try:
                    os.remove(dest_jar + ".tmp")
                except Exception:
                    pass
            if already:
                return True, f"оставлена текущая версия (ошибка загрузки: {e})"

    local_jar = find_local_hatelove_agent()
    if local_jar:
        try:
            os.makedirs(dest_dir, exist_ok=True)
            need_copy = (not already) or (
                os.path.normcase(local_jar) != os.path.normcase(dest_jar)
                and (
                    os.path.getsize(local_jar) != os.path.getsize(dest_jar)
                    or int(os.path.getmtime(local_jar)) > int(os.path.getmtime(dest_jar)) + 2
                )
            )
            if need_copy:
                _emit("Копирование локальной сборки hatelove-agent.jar...")
                shutil.copy2(local_jar, dest_jar)
                with open(os.path.join(dest_dir, "hatelove-agent-version.txt"), "w", encoding="utf-8") as vf:
                    vf.write(f"source=local\npath={local_jar}\n")
                return True, "установлен из локальной сборки"
            return True, "актуальная локальная версия"
        except Exception as e:
            if already:
                return True, "установлен (уже в папке игры)"
            return False, f"Ошибка копирования локального агента: {e}"

    if already:
        return True, "установлен (локально в папке игры)"
    return False, "hatelove-agent.jar пока не опубликован в GitHub Releases и не найден локально"


def remove_hatelove_agent(pz_dir, clear_cache=True):
    """Удаляет hatelove-agent.jar, очищает аргументы из ProjectZomboid64.json, удаляет лог, телеметрию и кэш."""
    removed = []
    if pz_dir:
        json_path = os.path.join(pz_dir, "ProjectZomboid64.json")
        if os.path.isfile(json_path):
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                old_args = data.get("vmArgs", [])
                new_args = [
                    a for a in old_args
                    if a != HATELOVE_AGENT_ARG
                    and "hatelove-agent.jar" not in str(a).lower()
                    and not str(a).startswith("-Dhatelove.")
                ]
                if len(new_args) != len(old_args):
                    data["vmArgs"] = new_args
                    with open(json_path, "w", encoding="utf-8") as f:
                        json.dump(data, f, indent=4)
                    removed.append("ProjectZomboid64.json")
            except Exception as e:
                return False, f"Не удалось очистить ProjectZomboid64.json: {e}"

        hl_dir = os.path.join(pz_dir, "hatelove")
        if os.path.isdir(hl_dir):
            try:
                shutil.rmtree(hl_dir)
                removed.append("папка hatelove/")
            except Exception as e:
                return False, f"Не удалось удалить папку hatelove (закройте игру): {e}"

    for fp, lbl in (
        (HATELOVE_AGENT_LOG_PATH, "hatelove_agent.log"),
        (HATELOVE_TELEMETRY_PATH, "hatelove_vram_telemetry.json"),
        (HATELOVE_CRASH_STATE_PATH, "agent_crash_guard.json"),
    ):
        if fp and os.path.isfile(fp):
            try:
                os.remove(fp)
                removed.append(lbl)
            except Exception:
                pass

    if clear_cache:
        tex_cache = os.path.join(os.environ.get("LOCALAPPDATA", ""), "HATElove_Optimizator", "texcache")
        if os.path.isdir(tex_cache):
            shutil.rmtree(tex_cache, ignore_errors=True)
            removed.append("кэш DXT")

    if not removed:
        return True, "следов hatelove-agent не найдено"
    return True, "удалено: " + ", ".join(removed)


def read_hatelove_telemetry(max_age_sec=10):
    """Читает JSON телеметрии VRAM и шипов 1%-low от hatelove-agent.jar."""
    if not os.path.isfile(HATELOVE_TELEMETRY_PATH):
        return None
    try:
        if max_age_sec is not None and (time.time() - os.path.getmtime(HATELOVE_TELEMETRY_PATH)) > max_age_sec:
            return None
        with open(HATELOVE_TELEMETRY_PATH, "r", encoding="utf-8", errors="ignore") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _load_agent_crash_state():
    if not os.path.isfile(HATELOVE_CRASH_STATE_PATH):
        return {}
    try:
        with open(HATELOVE_CRASH_STATE_PATH, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save_agent_crash_state(state):
    try:
        with open(HATELOVE_CRASH_STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


def compute_smart_cpu_affinity():
    """
    Определяет топологию CPU через WinAPI GetLogicalProcessorInformationEx (без прав администратора):
    - Гибридные CPU (P/E-ядра): игра -> P-ядра, фоновые процессы -> E-ядра.
    - Много-CCD Ryzen (несколько L3-кэшей >= 6 потоков): игра -> 1-й L3-кластер (CCD0), фон -> остальные.
    - Обычный CPU: игра -> потоки 2..N-1 (оставляя 0-1 системе/OBS), фон -> 0-1.
    """
    total = psutil.cpu_count(logical=True) or 0
    if total <= 4:
        return None, None, "стандарт (≤4 потоков)"

    def _mask_to_cpus(mask):
        return [bit for bit in range(64) if (mask >> bit) & 1]

    try:
        kernel32 = ctypes.windll.kernel32
        get_info = kernel32.GetLogicalProcessorInformationEx
        get_info.argtypes = [wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
        get_info.restype = wintypes.BOOL

        def _query_raw(rel):
            size = wintypes.DWORD(0)
            get_info(rel, None, ctypes.byref(size))
            if size.value == 0:
                return b""
            buf = ctypes.create_string_buffer(size.value)
            if not get_info(rel, buf, ctypes.byref(size)):
                return b""
            return buf.raw[:size.value]

        raw_cores = _query_raw(0)
        eff_groups = {}
        off = 0
        while off + 8 <= len(raw_cores):
            rel, rec_size = struct.unpack_from("<II", raw_cores, off)
            if rec_size < 48 or off + rec_size > len(raw_cores):
                break
            if rel == 0:
                eff_cls = raw_cores[off + 9]
                group_cnt = struct.unpack_from("<H", raw_cores, off + 30)[0]
                if group_cnt >= 1 and off + 48 <= len(raw_cores):
                    mask, grp = struct.unpack_from("<QH", raw_cores, off + 32)
                    if grp == 0 and mask:
                        eff_groups.setdefault(eff_cls, []).extend(_mask_to_cpus(mask))
            off += rec_size

        if len(eff_groups) >= 2:
            max_eff = max(eff_groups.keys())
            p_cpus = sorted(set(eff_groups[max_eff]))
            e_cpus = sorted({c for k, v in eff_groups.items() if k != max_eff for c in v})
            if len(p_cpus) >= 4 and e_cpus:
                return p_cpus, e_cpus, f"Гибридный CPU: P-ядра ({len(p_cpus)} пот.) / фон на E-ядра ({len(e_cpus)} пот.)"

        raw_cache = _query_raw(2)
        l3_clusters = []
        off = 0
        while off + 56 <= len(raw_cache):
            rel, rec_size = struct.unpack_from("<II", raw_cache, off)
            if rec_size < 56 or off + rec_size > len(raw_cache):
                break
            if rel == 2:
                level = raw_cache[off + 8]
                if level == 3:
                    mask, grp = struct.unpack_from("<QH", raw_cache, off + 40)
                    if grp == 0 and mask:
                        cpus = sorted(_mask_to_cpus(mask))
                        if cpus and cpus not in l3_clusters:
                            l3_clusters.append(cpus)
            off += rec_size

        if len(l3_clusters) >= 2:
            primary_ccd = max(l3_clusters, key=len)
            other_cpus = sorted({c for cl in l3_clusters if cl is not primary_ccd for c in cl})
            if len(primary_ccd) >= 6 and other_cpus:
                return primary_ccd, other_cpus, f"Multi-CCD: 1-й L3-кластер ({len(primary_ccd)} пот.) / фон ({len(other_cpus)} пот.)"
    except Exception:
        pass

    return list(range(2, total)), [0, 1], f"Стандартный L3: потоки 2..{total - 1} (0–1 для ОС/OBS)"


PZOPT_JIT_FLAGS = (
    "-Dpzopt.jit=steady",
    "-XX:PerMethodTrapLimit=0",
    "-XX:PerBytecodeTrapLimit=0",
    "-XX:-UseTypeSpeculation",
)


def _order_java_agents(vm_args, pz_dir, cfg=None, bypass_hatelove=False, restore_pzopt=True):
    """Строгий порядок Java-агентов: 1) pzopt-agent.jar, 2) hatelove-agent.jar, 3) zbNative."""
    has_pzopt = any(a == PZOPT_AGENT_ARG for a in vm_args)
    if (not has_pzopt) and restore_pzopt and pz_dir and is_pzopt_installed_current(pz_dir):
        has_pzopt = True
    has_zb = any(a == "-agentlib:zbNative" for a in vm_args)
    if cfg is not None:
        want_hl = (
            bool(cfg.get("hatelove_agent_enabled", True))
            and (not bypass_hatelove)
            and is_hatelove_agent_present(pz_dir)
        )
    else:
        want_hl = any(a == HATELOVE_AGENT_ARG for a in vm_args) and is_hatelove_agent_present(pz_dir)

    rest = [
        a for a in vm_args
        if a not in (PZOPT_AGENT_ARG, HATELOVE_AGENT_ARG, "-agentlib:zbNative")
        and "hatelove-agent.jar" not in str(a).lower()
    ]
    ordered = []
    if has_pzopt:
        ordered.append(PZOPT_AGENT_ARG)
    if want_hl:
        ordered.append(HATELOVE_AGENT_ARG)
    if has_zb:
        ordered.append("-agentlib:zbNative")
    ordered.extend(rest)
    return ordered

def verify_jvm_args(pz_dir, vm_args):
    java_exe = os.path.join(pz_dir, "jre64", "bin", "java.exe")
    if not os.path.exists(java_exe):
        return True, "проверка пропущена"
    test_flags = [
        a for a in vm_args
        if a.startswith("-X")
        and not a.startswith(("-Xms", "-Xmx"))
        and a != "-XX:+AlwaysPreTouch"
    ]
    test_flags = ["-Xms64m", "-Xmx64m"] + test_flags
    try:
        res = subprocess.run([java_exe] + test_flags + ["-version"], capture_output=True, text=True, timeout=10, creationflags=CREATE_NO_WINDOW)
        if res.returncode == 0:
            return True, "OK"
        err = (res.stderr or res.stdout or "JVM error").strip().splitlines()
        return False, err[0] if err else "JVM error"
    except Exception as e:
        return False, str(e)


def apply_jvm_patch(cfg, specs=None, bypass_hatelove_agent=False):
    json_path = os.path.join(cfg["pz_dir"], "ProjectZomboid64.json")
    if not os.path.exists(json_path):
        return False, "ProjectZomboid64.json не найден"
    bak_path = json_path + ".bak"
    if not os.path.exists(bak_path):
        shutil.copy2(json_path, bak_path)

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    drop_prefixes = (
        "-Xms", "-Xmx", "-XX:+UseZGC", "-XX:+UseG1GC", "-XX:+UseParallelGC",
        "-XX:+AlwaysPreTouch", "-XX:MaxGCPauseMillis",
        "-XX:+DisableExplicitGC", "-XX:+ExplicitGCInvokesConcurrent",
        "-XX:+PerfDisableSharedMem", "-XX:+UseStringDeduplication",
        "-XX:+ZGenerational", "-XX:SoftMaxHeapSize",
        "-XX:ConcGCThreads", "-XX:ParallelGCThreads",
        "-XX:-ZUncommit", "-XX:+ZUncommit", "-XX:ZAllocationSpikeTolerance=",
        "-XX:ReservedCodeCacheSize",
        "-XX:+UseCompressedOops", "-XX:+TieredCompilation",
        "-XX:G1HeapRegionSize", "-XX:InitiatingHeapOccupancyPercent",
        "-XX:G1ReservePercent", "-XX:+UnlockExperimentalVMOptions",
        "-XX:G1NewSizePercent", "-XX:G1MaxNewSizePercent",
        "-XX:MaxDirectMemorySize=", "-XX:FreqInlineSize=", "-XX:MaxInlineSize=",
        "-XX:G1MixedGCCountTarget=", "-XX:G1MixedGCLiveThresholdPercent=",
        "-Dhatelove.",
    )

    def _is_gc_or_managed_arg(arg):
        s = str(arg or "").strip()
        if s.startswith(drop_prefixes):
            return True
        if s == HATELOVE_AGENT_ARG or "hatelove-agent.jar" in s.lower():
            return True
        if re.match(r"^-XX:[+-]Use[A-Za-z0-9]+GC$", s):
            return True
        if s.startswith("-XX:Shenandoah"):
            return True
        return False

    def _ensure_jre_bin_in_lib_path(args_list):
        out = []
        found = False
        for a in args_list:
            if isinstance(a, str) and a.startswith("-Djava.library.path="):
                found = True
                val = a.split("=", 1)[1]
                parts = [p for p in val.split(";") if p]
                if not any(p.replace("\\", "/").lower().rstrip("/") == "jre64/bin" for p in parts):
                    parts.append("jre64/bin")
                out.append("-Djava.library.path=" + ";".join(parts))
            else:
                out.append(a)
        if not found:
            out.append("-Djava.library.path=natives/;natives/win64/;.;jre64/bin")
        return out

    vm_args = [a for a in data.get("vmArgs", []) if not _is_gc_or_managed_arg(a)]
    ram_num = int(re.sub(r"\D", "", str(cfg.get("ram", "10G"))) or "8")
    total_ram_gb = round(psutil.virtual_memory().total / (1024 ** 3))
    pretouch = cfg.get("jvm_pretouch", True)
    xms_num = ram_num if pretouch else min(4, max(2, ram_num // 2))
    direct_mem = "1024m" if total_ram_gb <= 10 else ("2048m" if total_ram_gb <= 20 else "4096m")

    vm_args.extend([
        f"-Xms{xms_num}G", f"-Xmx{ram_num}G",
        f"-XX:MaxDirectMemorySize={direct_mem}",
        "-XX:+ExplicitGCInvokesConcurrent", "-XX:+UseCompressedOops", "-XX:+TieredCompilation",
    ])
    if pretouch:
        vm_args.append("-XX:+AlwaysPreTouch")
    if cfg.get("disable_perf_shm", True):
        vm_args.append("-XX:+PerfDisableSharedMem")
    if cfg.get("expand_code_cache", True):
        cc_size = "256m" if total_ram_gb < 12 else "512m"
        vm_args.append(f"-XX:ReservedCodeCacheSize={cc_size}")
    if cfg.get("limit_gc_threads", True):
        cores = psutil.cpu_count(logical=False) or 4
        vm_args.extend([f"-XX:ConcGCThreads={max(1, min(3, cores // 3))}", f"-XX:ParallelGCThreads={max(2, min(6, cores - 2))}"])

    if cfg["gc"] == "ZGC":
        vm_args.extend([
            "-XX:+UseZGC",
            "-XX:ZAllocationSpikeTolerance=4",
        ])
        if 21 <= get_pz_java_major(cfg["pz_dir"]) <= 22:
            vm_args.append("-XX:+ZGenerational")
        if cfg.get("zgc_no_uncommit", True):
            vm_args.append("-XX:-ZUncommit")
    else:
        gc_pause = str(cfg.get("gc_pause", "15"))
        g1_region = "8m" if ram_num <= 4 else "16m"
        vm_args.extend([
            "-XX:+UseG1GC",
            f"-XX:MaxGCPauseMillis={gc_pause}",
            f"-XX:G1HeapRegionSize={g1_region}",
            "-XX:InitiatingHeapOccupancyPercent=35",
            "-XX:G1ReservePercent=15",
            "-XX:+UnlockExperimentalVMOptions",
            "-XX:G1MixedGCCountTarget=8",
            "-XX:G1MixedGCLiveThresholdPercent=85",
        ])

    hl_active = (
        bool(cfg.get("hatelove_agent_enabled", True))
        and (not bypass_hatelove_agent)
        and is_hatelove_agent_present(cfg["pz_dir"])
    )
    if hl_active:
        def _b(k, d=True):
            return "true" if cfg.get(k, d) else "false"
        pzopt_active = is_pzopt_installed_current(cfg["pz_dir"])
        vram_steady_on = False if pzopt_active else bool(cfg.get("hatelove_vram_steady", True))
        gl_state_on = False if pzopt_active else bool(cfg.get("hatelove_gl_state_shadow", False))
        gl_uniform_on = False if pzopt_active else bool(cfg.get("hatelove_gl_uniform_shadow", False))
        gl_err_on = False if pzopt_active else bool(cfg.get("hatelove_gl_error_filter", True))
        thread_sculpt_on = False if pzopt_active else bool(cfg.get("hatelove_thread_sculpt", True))
        vram_tele_on = bool(cfg.get("hatelove_vram_telemetry", True))
        fmod_cap_on = bool(cfg.get("hatelove_fmod_voice_cap", True))
        font_cache_on = bool(cfg.get("hatelove_font_cache", True))

        vram_gb = int((specs or {}).get("vram_gb") or get_gpu_vram_gb() or 0)
        auto_tex = str(cfg.get("hatelove_auto_tex_compress", "auto"))
        tex_down = str(cfg.get("hatelove_tex_downscale", "auto"))
        if vram_gb > 4:
            if auto_tex == "auto":
                auto_tex = "off"
            if tex_down == "auto":
                tex_down = "off"

        if vram_gb > 0:
            vm_args.append(f"-Dhatelove.vramGb={vram_gb}")
        vm_args.extend([
            f"-Dhatelove.ramGb={total_ram_gb}",
            f"-Dhatelove.vramSteady={'true' if vram_steady_on else 'false'}",
            f"-Dhatelove.glStateShadow={'true' if gl_state_on else 'false'}",
            f"-Dhatelove.glUniformShadow={'true' if gl_uniform_on else 'false'}",
            f"-Dhatelove.glErrorFilter={'true' if gl_err_on else 'false'}",
            f"-Dhatelove.autoTexCompress={auto_tex}",
            f"-Dhatelove.texDownscale={tex_down}",
            f"-Dhatelove.texDiskCache={'false' if auto_tex == 'off' else _b('hatelove_tex_disk_cache', True)}",
            f"-Dhatelove.directRamGuard={_b('hatelove_direct_ram_guard', True)}",
            f"-Dhatelove.asyncConsole={_b('hatelove_async_console', True)}",
            f"-Dhatelove.threadSculpt={'true' if thread_sculpt_on else 'false'}",
            f"-Dhatelove.fontCache={'true' if font_cache_on else 'false'}",
            f"-Dhatelove.fmodVoiceCap={'true' if fmod_cap_on else 'false'}",
            f"-Dhatelove.vramTelemetry={'true' if vram_tele_on else 'false'}",
            f"-Dhatelove.safeMode={_b('hatelove_safe_mode', False)}",
            f"-Dhatelove.telemetryPath={HATELOVE_TELEMETRY_PATH}",
        ])

    vm_args = _ensure_jre_bin_in_lib_path(vm_args)
    vm_args = _order_java_agents(vm_args, cfg["pz_dir"], cfg=cfg, bypass_hatelove=bypass_hatelove_agent)
    data["vmArgs"] = vm_args
    if PZOPT_AGENT_ARG in vm_args:
        cp = data.get("classpath", [])
        if "." not in cp:
            data["classpath"] = ["."] + cp
    if isinstance(data.get("windows"), dict):
        for ver_obj in data["windows"].values():
            if isinstance(ver_obj, dict) and isinstance(ver_obj.get("vmArgs"), list):
                ver_obj["vmArgs"] = [a for a in ver_obj["vmArgs"] if not _is_gc_or_managed_arg(a)]

    ok, check_msg = verify_jvm_args(cfg["pz_dir"], vm_args)
    if not ok:
        opt_flags = (
            "-XX:FreqInlineSize=", "-XX:MaxInlineSize=",
            "-XX:G1MixedGCCountTarget=", "-XX:G1MixedGCLiveThresholdPercent=",
        )
        vm_args_core = [a for a in vm_args if not str(a).startswith(opt_flags)]
        ok2, check_msg2 = verify_jvm_args(cfg["pz_dir"], vm_args_core)
        if ok2:
            vm_args = vm_args_core
            data["vmArgs"] = vm_args
            ok, check_msg = True, f"{check_msg2} (базовые флаги)"
        else:
            return False, f"Отменено: {check_msg}"

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)
    hl_tag = " + HATElove Agent" if hl_active else (" [Agent bypass]" if bypass_hatelove_agent else "")
    return True, f"Xms={xms_num}G, Xmx={ram_num}G, Direct={direct_mem}, {cfg['gc']}{hl_tag} ({check_msg})"


def apply_options_patch(cfg):
    mode = cfg.get("fps_mode", "ultra_fps")
    if not os.path.exists(OPTIONS_PATH) or mode == "off":
        return False, "Без изменений"
    bak_path = OPTIONS_PATH + ".bak"
    if not os.path.exists(bak_path):
        shutil.copy2(OPTIONS_PATH, bak_path)

    if mode == "potato":
        tweaks = {
            "vsync": "false", "lightFPS": "10", "bloodDecals": "0", "corpseShadows": "false",
            "simpleClothingTextures": "3", "simpleWeaponTextures": "true", "perfPuddles": "3",
            "puddles": "2", "perfSkybox": "2", "water": "2", "fogQuality": "2",
            "uiRenderFPS": "30", "uiRenderOffscreen": "true", "modelTextureMipmaps": "false",
            "usePhysicsHitReaction": "false", "panCameraWhileDriving": "false", "panCameraWhileAiming": "true",
        }
    elif mode == "ultra_fps":
        tweaks = {
            "vsync": "false", "lightFPS": "15", "bloodDecals": "0", "corpseShadows": "false",
            "simpleClothingTextures": "3", "simpleWeaponTextures": "true", "perfPuddles": "3",
            "puddles": "2", "perfSkybox": "2", "water": "2", "fogQuality": "2",
            "uiRenderFPS": "45", "uiRenderOffscreen": "true", "modelTextureMipmaps": "false",
        }
    elif mode == "stream_balance":
        tweaks = {
            "vsync": "false", "lightFPS": "20", "bloodDecals": "1", "corpseShadows": "false",
            "simpleClothingTextures": "2", "simpleWeaponTextures": "false", "perfPuddles": "2",
            "puddles": "1", "perfSkybox": "1", "water": "1", "fogQuality": "1",
            "uiRenderFPS": "60", "uiRenderOffscreen": "true", "modelTextureMipmaps": "false",
        }
    else:
        tweaks = {"vsync": "false", "lightFPS": "20", "corpseShadows": "false", "uiRenderFPS": "45", "uiRenderOffscreen": "true"}

    if cfg.get("deep_cpu_opt", True):
        tweaks["lightFPS"] = "10"
        tweaks["usePhysicsHitReaction"] = "false"

    if cfg.get("disable_rain_all", True):
        tweaks["renderPrecipitation"] = "3"
        tweaks["renderPrecipIndoors"] = "false"
    else:
        tweaks["renderPrecipitation"] = "2"
        tweaks["renderPrecipIndoors"] = "false" if cfg.get("no_precip_indoors", True) else "true"

    tweaks["doWindSpriteEffects"] = "false" if cfg.get("disable_wind", True) else "true"
    tweaks["doDoorSpriteEffects"] = "false" if cfg.get("disable_wind", True) else "true"

    if cfg.get("disable_camera_pan", False):
        tweaks["panCameraWhileDriving"] = "false"
        tweaks["panCameraWhileAiming"] = "true"
    else:
        tweaks["panCameraWhileDriving"] = "true"
        tweaks["panCameraWhileAiming"] = "true"

    if cfg.get("smooth_light", cfg.get("smooth_frametime", True)):
        tweaks["lightFPS"] = "20" if cfg.get("deep_cpu_opt", True) else "30"

    tweaks["uiRenderOffscreen"] = "true" if cfg.get("ui_offscreen", True) else "false"
    ui_fps_val = str(cfg.get("ui_fps", tweaks.get("uiRenderFPS", "45")))
    tweaks["uiRenderFPS"] = ui_fps_val if ui_fps_val in ("20", "30", "45", "60") else "45"

    # Классический размер интерфейса (по умолчанию маленький)
    ui_size = str(cfg.get("ui_size", "mini"))
    if ui_size == "mini":
        tweaks.update({
            "fontSize": "1",
            "inventoryFont": "Small",
            "contextMenuFont": "Small",
            "tooltipFont": "Small",
            "chatFontSize": "small",
            "clockSize": "1",
            "inventoryContainerSize": "1",
            "moodleSize": "1",
            "sidebarSize": "1",
        })
    elif ui_size == "default":
        tweaks.update({
            "fontSize": "2",
            "inventoryFont": "Medium",
            "contextMenuFont": "Medium",
            "tooltipFont": "Small",
            "chatFontSize": "medium",
            "clockSize": "2",
            "inventoryContainerSize": "2",
            "moodleSize": "7",
            "sidebarSize": "6",
        })

    # Подсветка зомби в ближнем бою (Пользовательский интерфейс -> Курсор -> Цели ближнего боя)
    tweaks["meleeOutline"] = "true" if cfg.get("melee_outline", True) else "false"

    # В профиле Viewpoint фиксируем контуры; uiRenderOffscreen берётся из тумблера ui_offscreen, чтобы не перетирать ручной выбор
    if cfg.get("viewpoint_mode", False):
        tweaks["doContainerOutline"] = "true"

    tweaks["vsync"] = "true" if cfg.get("vsync", False) else "false"
    if cfg.get("display_mode", "borderless") == "fullscreen":
        tweaks["fullScreen"] = "true"
        tweaks["borderless"] = "false"
    else:
        tweaks["fullScreen"] = "false"
        tweaks["borderless"] = "true"

    fps_cap = str(cfg.get("fps_cap", "90"))
    if fps_cap == "uncapped":
        tweaks["frameRate"] = "240"
        tweaks["uncappedFPS"] = "true"
    else:
        tweaks["frameRate"] = fps_cap
        tweaks["uncappedFPS"] = "false"

    w_tex_val = str(cfg.get("world_tex", "1"))
    if w_tex_val == "0":
        w_tex_val = "1"
    tweaks["maxTextureSize"] = w_tex_val
    tweaks["maxVehicleTextureSize"] = str(cfg.get("vehicle_tex", "4"))
    tweaks["textureCompression"] = "true" if cfg.get("tex_compression", True) else "false"
    tweaks["modelTextureMipmaps"] = "true" if cfg.get("enable_mipmaps", True) else "false"
    tweaks["disableLightningDuringStorms"] = "true" if cfg.get("disable_lightning", True) else "false"

    zoom_map = {
        "25": "25",
        "50": "50;25",
        "75": "75;50;25",
        "100": "75;50;25",
        "125": "125;75;50;25",
        "150": "150;125;75;50;25",
        "175": "175;150;125;75;50;25",
        "200": "200;175;150;125;75;50;25",
        "250": "250;225;200;175;150;125;75;50;25",
    }
    max_zoom = str(cfg.get("max_zoom", "175" if cfg.get("limit_max_zoom", False) else "250"))
    zoom_str = zoom_map.get(max_zoom, zoom_map["100"])
    tweaks["zoom"] = "true"
    tweaks["zoomLevels2x"] = zoom_str
    tweaks["zoomLevels1x"] = zoom_str

    legacy_drop = {"lightingFPS", "puddlesQuality", "waterQuality", "skybox", "fps"}
    with open(OPTIONS_PATH, "r", encoding="utf-8", errors="ignore") as f:
        raw_lines = f.read().splitlines()

    new_lines, applied = [], set()
    for line in raw_lines:
        if line.startswith("zoomLevels2x=") and "lightingFPS=" in line:
            line = line.split("lightingFPS=")[0]
        if "=" not in line:
            new_lines.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in legacy_drop:
            continue
        if key in tweaks:
            new_lines.append(f"{key}={tweaks[key]}")
            applied.add(key)
        else:
            new_lines.append(line)

    for k, v in tweaks.items():
        if k not in applied:
            new_lines.append(f"{k}={v}")

    with open(OPTIONS_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(new_lines) + "\n")

    w_lbl = {"1": "256", "2": "512", "3": "1024", "4": "2048"}.get(tweaks["maxTextureSize"], tweaks["maxTextureSize"])
    v_lbl = {"1": "256", "2": "512", "3": "1024", "4": "2048"}.get(tweaks["maxVehicleTextureSize"], tweaks["maxVehicleTextureSize"])
    cap_txt = "Без лимита" if fps_cap == "uncapped" else fps_cap
    return True, f"Профиль: {MODE_LABELS.get(mode, mode)} | FPS: {cap_txt} | Мир: {w_lbl}px | Авто: {v_lbl}px"

def apply_b42_fps_boost_options(cfg=None):
    """Дополнительные настройки Build 42 (version=8) в %USERPROFILE%\\Zomboid\\options.ini, стакающиеся с PZ_Optimization."""
    opt_path = os.path.join(ZOMBOID_USER_DIR, "options.ini")
    if not os.path.exists(opt_path):
        return False

    mode = str((cfg or {}).get("fps_mode", "ultra_fps")).strip().lower()
    if mode == "off":
        return False

    if mode == "potato":
        updates = {
            "tieredZombieUpdates": "true",
            "simpleClothingTextures": "3",
            "simpleWeaponTextures": "true",
            "maxActiveRagdolls": "5",
            "3DGroundItem": "false",
            "highResPlacedItems": "false",
            "bPerfReflections": "false",
            "perfPuddles": "3",
            "puddles": "2",
            "water": "2",
            "fogQuality": "2",
            "perfSkybox": "2",
            "corpseShadows": "false",
            "bloodDecals": "0",
        }
    elif mode == "ultra_fps":
        updates = {
            "tieredZombieUpdates": "true",
            "simpleClothingTextures": "3",
            "simpleWeaponTextures": "true",
            "maxActiveRagdolls": "5",
            "3DGroundItem": "true",
            "highResPlacedItems": "false",
            "bPerfReflections": "false",
            "perfPuddles": "3",
            "puddles": "2",
            "water": "2",
            "fogQuality": "2",
            "perfSkybox": "2",
            "corpseShadows": "false",
            "bloodDecals": "0",
        }
    elif mode == "stream_balance":
        updates = {
            "tieredZombieUpdates": "true",
            "simpleClothingTextures": "2",
            "simpleWeaponTextures": "false",
            "maxActiveRagdolls": "5",
            "3DGroundItem": "true",
            "highResPlacedItems": "false",
            "bPerfReflections": "false",
            "perfPuddles": "2",
            "puddles": "1",
            "water": "1",
            "fogQuality": "1",
            "perfSkybox": "1",
            "corpseShadows": "false",
            "bloodDecals": "1",
        }
    elif mode == "cpu_only":
        updates = {
            "tieredZombieUpdates": "true",
            "maxActiveRagdolls": "5",
            "corpseShadows": "false",
        }
    else:
        return False
    if cfg is not None and "items_3d" in cfg:
        updates["3DGroundItem"] = "true" if cfg.get("items_3d", True) else "false"
    if cfg is not None and "high_res_items" in cfg:
        use_3d = cfg.get("items_3d", updates.get("3DGroundItem") == "true")
        updates["highResPlacedItems"] = "true" if (use_3d and cfg.get("high_res_items", False)) else "false"
    if cfg is not None:
        if "disable_corpse_shadows" in cfg:
            off_cs = bool(cfg.get("disable_corpse_shadows", True))
            updates["corpseShadows"] = "false" if off_cs else "true"
            updates["bPerfReflections"] = "false" if off_cs else "true"
        if "limit_ragdolls" in cfg:
            updates["maxActiveRagdolls"] = "5" if cfg.get("limit_ragdolls", True) else "20"
        if "tiered_zombie_updates" in cfg:
            updates["tieredZombieUpdates"] = "true" if cfg.get("tiered_zombie_updates", True) else "false"
        if "disable_blood_decals" in cfg:
            updates["bloodDecals"] = "0" if cfg.get("disable_blood_decals", True) else "1"
    with open(opt_path, "r", encoding="utf-8", errors="ignore") as f:
        lines = f.read().splitlines()

    seen = set()
    out_lines = []
    for line in lines:
        if "=" in line and not line.lstrip().startswith("#"):
            k, _ = line.split("=", 1)
            k_clean = k.strip()
            if k_clean in updates:
                out_lines.append(f"{k_clean}={updates[k_clean]}")
                seen.add(k_clean)
                continue
        out_lines.append(line)

    for k, v in updates.items():
        if k not in seen:
            out_lines.append(f"{k}={v}")

    with open(opt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(out_lines) + "\n")
    return True


_orig_apply_options_patch_b42 = apply_options_patch
_LAST_WRITTEN_OPTIONS_MTIME = 0.0


def apply_options_patch(cfg, *args, sync_pzopt=True, force_pzopt_reset=False, **kwargs):
    global _LAST_WRITTEN_OPTIONS_MTIME
    res = _orig_apply_options_patch_b42(cfg, *args, **kwargs)
    try:
        apply_b42_fps_boost_options(cfg)
    except Exception:
        pass
    if os.path.isfile(OPTIONS_PATH):
        try:
            _LAST_WRITTEN_OPTIONS_MTIME = os.path.getmtime(OPTIONS_PATH)
        except OSError:
            pass
    fc_vp = os.path.join(ZOMBOID_USER_DIR, "viewpoint-frame-caps.properties")
    if os.path.isfile(fc_vp):
        try:
            raw_cap = str((cfg or {}).get("fps_cap", "uncapped")).strip().lower()
            val = "uncapped" if raw_cap in ("", "0", "uncapped", "none") else re.sub(r"\D", "", raw_cap) or "uncapped"
            with open(fc_vp, "w", encoding="utf-8") as f:
                f.write(
                    "#Viewpoint's frame rate caps (synced by HATElove_optimizator)\n"
                    f"game={val}\n"
                    f"menu={val}\n"
                    "version=2\n"
                )
        except Exception:
            pass
    pz_dir = (cfg or {}).get("pz_dir", "")
    if sync_pzopt and (("is_pzopt_present" in globals() and is_pzopt_present(pz_dir)) or ("is_pzopt_installed_current" in globals() and is_pzopt_installed_current(pz_dir))):
        try:
            apply_pzopt_recommended_preset(detect_system_specs(), cfg, force_reset=force_pzopt_reset)
        except Exception:
            pass
    elif os.path.isdir(os.path.join(ZOMBOID_USER_DIR, "pzopt")):
        try:
            fc_pzo = os.path.join(ZOMBOID_USER_DIR, "pzopt", "framecap.ini")
            with open(fc_pzo, "w", encoding="utf-8") as f:
                f.write(
                    "# Preset: HATELOVE_OPTIMIZATION\n"
                    f"menuFramerateIndex={parse_menu_framerate_index(cfg)}\n"
                    f"gameFps={parse_synced_game_fps(cfg)}\n"
                )
        except Exception:
            pass
    return res

def set_browsers_priority(low=True, bg_cpus=None):
    changed = 0
    target_cpu = psutil.BELOW_NORMAL_PRIORITY_CLASS if low else psutil.NORMAL_PRIORITY_CLASS
    target_io = psutil.IOPRIO_VERYLOW if low else psutil.IOPRIO_NORMAL
    all_cpus = list(range(psutil.cpu_count(logical=True) or 1)) if not low else None
    for p in psutil.process_iter(["name"]):
        try:
            name = (p.info["name"] or "").lower()
            if name in THROTTLE_TARGETS:
                if p.nice() != target_cpu:
                    p.nice(target_cpu)
                    changed += 1
                try:
                    p.ionice(target_io)
                except Exception:
                    pass
                if low and bg_cpus:
                    try:
                        p.cpu_affinity(bg_cpus)
                    except Exception:
                        pass
                elif (not low) and all_cpus:
                    try:
                        p.cpu_affinity(all_cpus)
                    except Exception:
                        pass
        except Exception:
            pass
    return changed


def apply_normal_profile_cfg(cfg, specs=None):
    out = cfg.copy()
    cores = (specs or {}).get("phys_cores", 6)
    threads = (specs or {}).get("log_threads", cores * 2)
    is_4t = (threads <= 4)
    ram = (specs or {}).get("ram_gb", 16)
    vram = (specs or {}).get("vram_gb", 0)
    has_gpu = (specs or {}).get("has_discrete_gpu", True)
    gpu_vendor = (specs or {}).get("gpu_vendor", "nvidia" if has_gpu else "igpu")
    cpu_tier = (specs or {}).get("cpu_tier", "mid" if cores <= 6 else "high")
    weak_pc = (specs or {}).get("tier") == "Слабый ПК" or cores <= 4 or ram < 12 or not has_gpu or (0 < vram < 4)

    if ram >= 30:
        out["ram"] = "10G"
    elif ram >= 20:
        out["ram"] = "8G"
    elif ram >= 14:
        out["ram"] = "4G" if is_4t else "6G"
    elif ram >= 11:
        out["ram"] = "4G"
    else:
        out["ram"] = "3G"

    out["pzopt_fsr1"] = bool((not has_gpu) or (0 < vram <= 2))
    out["ultra_stability"] = is_4t
    out["chunk_grid"] = "auto"
    out["chunk_follow_view"] = True
    out["gc"] = "G1GC"
    out["gc_pause"] = "20" if weak_pc else str(out.get("gc_pause", "10"))
    out["disable_perf_shm"] = True
    out["limit_gc_threads"] = True
    out["expand_code_cache"] = True
    out["jvm_pretouch"] = (ram >= 16 and not is_4t)
    out["fps_mode"] = "potato" if cpu_tier != "high" else "stream_balance"
    out["fps_cap"] = "60" if weak_pc else ("120" if cpu_tier != "high" else "144")
    out["vsync"] = False
    out["menu_fps"] = out["fps_cap"]
    out["display_mode"] = "fullscreen" if weak_pc else "borderless"
    out["smooth_light"] = (not weak_pc)
    out["ui_fps"] = "30" if weak_pc else ("60" if cpu_tier == "high" else "45")
    out["ui_offscreen"] = True
    out["gl_threaded"] = False
    out["deep_cpu_opt"] = (cpu_tier != "high")
    out["disable_rain_all"] = True
    out["disable_wind"] = True
    out["disable_lightning"] = True
    out["disable_camera_pan"] = True
    out["limit_max_zoom"] = True
    out["max_zoom"] = "125" if weak_pc else "175"
    out["tex_compression"] = True
    out["enable_mipmaps"] = True
    out["items_3d"] = bool(has_gpu and (vram == 0 or vram >= 4))
    out["high_res_items"] = bool(has_gpu and ram >= 12 and (vram == 0 or vram >= 6))
    out["no_precip_indoors"] = True
    out["world_tex"] = "1"
    out["vehicle_tex"] = "1" if (not has_gpu or (0 < vram <= 2)) else ("2" if ram < 12 else ("4" if (vram == 0 or vram > 4) else "3"))
    out["show_hud"] = False
    out["ui_size"] = str(out.get("ui_size", "mini"))
    out["melee_outline"] = True
    out["disable_corpse_shadows"] = True
    out["limit_ragdolls"] = True
    out["tiered_zombie_updates"] = True
    out["disable_blood_decals"] = True
    out["turbo_cpu"] = True
    out["high_power"] = True
    out["timer_1ms"] = True
    out["force_gpu"] = has_gpu
    out["disable_fso"] = not is_windows_11()
    out["disable_gamedvr"] = True
    out["win11_windowed_opt"] = is_windows_11()
    out["nv_opengl_dxgi"] = (has_gpu and gpu_vendor == "nvidia")
    out["throttle_browsers"] = True
    out["trim_bg_ram"] = True
    out["periodic_ram_trim"] = True
    out["viewpoint_mode"] = False
    return out


def apply_viewpoint_profile_cfg(cfg, specs=None):
    out = apply_normal_profile_cfg(cfg, specs)
    out["disable_camera_pan"] = False
    out["limit_max_zoom"] = False
    out["max_zoom"] = "250"
    out["show_hud"] = False
    out["ui_offscreen"] = False   # Offscreen FBO в Viewpoint часто прячет/мерцает иконки поверх 3D-рендера
    out["ui_size"] = "mini"       # Компактные иконки, мудлы и боковая панель, чтобы всё гарантированно влезало на экран
    out["melee_outline"] = True
    out["viewpoint_mode"] = True
    return out


def tune_viewpoint_config_files(specs=None, cfg=None):
    z_root = os.path.join(os.path.expanduser("~"), "Zomboid")
    if not os.path.exists(z_root):
        return []
    replacements = {
        r'("sunShadows"\s*:\s*)true': r'\1false',
        r'("flashlightShadows"\s*:\s*)true': r'\1false',
        r'("farWorldShadows"\s*:\s*)true': r'\1false',
        r'("farLamps"\s*:\s*)true': r'\1false',
        r'("volumetricLight"\s*:\s*)true': r'\1false',
        r'("godRays"\s*:\s*)true': r'\1false',
        r'("clouds"\s*:\s*)true': r'\1false',
        r'("globalIllumination"\s*:\s*)true': r'\1false',
        r'("bloom"\s*:\s*)true': r'\1false',
        r'("puddles"\s*:\s*)true': r'\1false',
    }
    tuned = []
    for r_dir, _, files in os.walk(z_root):
        for fn in files:
            low = fn.lower()
            if "viewpoint" in low and low.endswith((".json", ".cfg", ".ini", ".txt")):
                fp = os.path.join(r_dir, fn)
                try:
                    with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                        src = f.read()
                    dst = src
                    for pat, rep in replacements.items():
                        dst = re.sub(pat, rep, dst, flags=re.IGNORECASE)
                    if dst != src:
                        bak = fp + ".bak"
                        if not os.path.exists(bak):
                            shutil.copy2(fp, bak)
                        with open(fp, "w", encoding="utf-8") as wf:
                            wf.write(dst)
                        tuned.append(fn)
                except Exception:
                    pass

    try:
        vp_msg = apply_valentin_viewpoint_preset(specs, cfg)
        tuned.append(f"viewpoint-live.properties ({vp_msg})")
    except Exception:
        pass

    for ini_rel, label in (
        (os.path.join("pzopt", "options.ini"), "pzopt/options.ini (modCompat=auto)"),
        (os.path.join("Lua", "pzopt-presets.ini"), "pzopt-presets.ini (modCompat=auto)"),
    ):
        ini_p = os.path.join(z_root, ini_rel)
        if os.path.exists(ini_p):
            try:
                with open(ini_p, "r", encoding="utf-8", errors="ignore") as f:
                    src = f.read()
                if re.search(r"(?m)^modCompat\s*=", src):
                    dst = re.sub(r"(?m)^modCompat\s*=.*$", "modCompat=auto", src)
                else:
                    dst = src.rstrip() + "\nmodCompat=auto\n"
                if dst != src:
                    bak = ini_p + ".bak"
                    if not os.path.exists(bak):
                        shutil.copy2(ini_p, bak)
                    with open(ini_p, "w", encoding="utf-8") as wf:
                        wf.write(dst)
                    if label not in tuned:
                        tuned.append(label)
            except Exception:
                pass
    return tuned

def restore_viewpoint_backup_files(delete_bak=False):
    z_root = os.path.join(os.path.expanduser("~"), "Zomboid")
    if not os.path.exists(z_root):
        return []
    restored = []
    for r_dir, _, files in os.walk(z_root):
        for fn in files:
            low = fn.lower()
            if "viewpoint" in low and low.endswith(".bak"):
                bak_p = os.path.join(r_dir, fn)
                orig_p = bak_p[:-4]
                try:
                    shutil.copy2(bak_p, orig_p)
                    if delete_bak:
                        os.remove(bak_p)
                    restored.append(os.path.basename(orig_p))
                except Exception:
                    pass

    for ini_rel in (os.path.join("pzopt", "options.ini"), os.path.join("Lua", "pzopt-presets.ini")):
        ini_p = os.path.join(z_root, ini_rel)
        if os.path.exists(ini_p):
            try:
                with open(ini_p, "r", encoding="utf-8", errors="ignore") as f:
                    src = f.read()
                dst = re.sub(r"(?m)^modCompat\s*=\s*auto\s*$", "modCompat=report", src)
                if dst != src:
                    with open(ini_p, "w", encoding="utf-8") as wf:
                        wf.write(dst)
            except Exception:
                pass
    return restored


VIEWPOINT_WORKSHOP_ID = "3809306528"
ZOMBIEBUDDY_WORKSHOP_ID = "3619862853"


def set_windows_autostart_tray(enable=False):
    """Включает или убирает автозапуск HATElove_optimizator в трее при входе в Windows."""
    run_key = r"Software\Microsoft\Windows\CurrentVersion\Run"
    val_name = "HATElove_optimizator"
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, run_key) as k:
            if enable:
                if IS_COMPILED:
                    cmd = f'"{get_app_exe_path()}" --tray'
                else:
                    cmd = f'"{os.path.abspath(sys.executable)}" "{os.path.abspath(__file__)}" --tray'
                winreg.SetValueEx(k, val_name, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(k, val_name)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


def set_windows_autostart_launcher(enable=False):
    """Включает или убирает автозапуск лаунчера AFTERLIGHT при входе в Windows (--launcher)."""
    run_key = r"Software\Microsoft\Windows\CurrentVersion\Run"
    val_name = "HATElove_optimizator"
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, run_key) as k:
            if enable:
                if IS_COMPILED:
                    cmd = f'"{get_app_exe_path()}" --launcher'
                else:
                    cmd = f'"{os.path.abspath(sys.executable)}" "{os.path.abspath(__file__)}" --launcher'
                winreg.SetValueEx(k, val_name, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(k, val_name)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


def _iter_workshop_mod_dirs(pz_dir, workshop_id, mod_folder_names):
    """Ищет папку мода (с mod.info) во всех библиотеках Steam Workshop и Zomboid/mods."""
    roots = []
    if pz_dir:
        steamapps = os.path.dirname(os.path.dirname(os.path.normpath(pz_dir)))
        roots.append(os.path.join(steamapps, "workshop", "content", "108600", workshop_id))
    for root_key, sub_key, val_name in (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
    ):
        try:
            with winreg.OpenKey(root_key, sub_key) as k:
                s_root = os.path.normpath(str(winreg.QueryValueEx(k, val_name)[0]))
                roots.append(os.path.join(s_root, "steamapps", "workshop", "content", "108600", workshop_id))
                vdf = os.path.join(s_root, "steamapps", "libraryfolders.vdf")
                if os.path.exists(vdf):
                    with open(vdf, "r", encoding="utf-8", errors="ignore") as f:
                        for m in re.findall(r'"path"\s+"([^"]+)"', f.read()):
                            lib = os.path.normpath(m.replace("\\\\", "\\"))
                            roots.append(os.path.join(lib, "steamapps", "workshop", "content", "108600", workshop_id))
        except Exception:
            pass

    for mf in mod_folder_names:
        cand = os.path.join(ZOMBOID_USER_DIR, "mods", mf)
        if os.path.isfile(os.path.join(cand, "mod.info")):
            return cand

    seen = set()
    for base in roots:
        if not base or not os.path.isdir(base):
            continue
        norm = os.path.normcase(os.path.normpath(base))
        if norm in seen:
            continue
        seen.add(norm)
        for r_dir, _, files in os.walk(base):
            if "mod.info" in files:
                return r_dir
    return ""


def find_viewpoint_workshop_mod_dir(pz_dir=""):
    return _iter_workshop_mod_dirs(pz_dir, VIEWPOINT_WORKSHOP_ID, ("Viewpoint", "ProjectViewpoint"))


def find_zombiebuddy_workshop_mod_dir(pz_dir=""):
    return _iter_workshop_mod_dirs(pz_dir, ZOMBIEBUDDY_WORKSHOP_ID, ("ZombieBuddy",))


def ensure_mods_enabled_in_default_txt(mod_ids):
    """Добавляет указанные Mod ID (в нужном порядке, с префиксом \) в Zomboid/mods/default.txt."""
    mods_dir = os.path.join(ZOMBOID_USER_DIR, "mods")
    default_txt = os.path.join(mods_dir, "default.txt")
    os.makedirs(mods_dir, exist_ok=True)

    normalized = [m if m.startswith("\\") else f"\\{m}" for m in mod_ids if m]
    if not normalized:
        return False

    if not os.path.exists(default_txt):
        body = "".join(f"\tmod = {m},\n" for m in normalized)
        with open(default_txt, "w", encoding="utf-8") as f:
            f.write(f"VERSION = 1\n\nmods\n{{\n{body}}}\n\nmaps\n{{\n}}\n")
        return True

    try:
        with open(default_txt, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        for m in reversed(normalized):
            bare = m.lstrip("\\")
            if re.search(rf"mod\s*=\s*\\?{re.escape(bare)}\b", content):
                continue
            if re.search(r"mods\s*\{", content):
                content = re.sub(r"(mods\s*\{\s*\r?\n)", lambda match, mod_val=m: f"{match.group(1)}\tmod = {mod_val},\n", content, count=1)
            else:
                content = content.rstrip() + f"\n\nmods\n{{\n\tmod = {m},\n}}\n"
        with open(default_txt, "w", encoding="utf-8") as f:
            f.write(content)
        return True
    except Exception:
        return False


# ===================== AFTERLIGHT LAUNCHER & AUTO-LOGIN =====================

class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def dpapi_encrypt(plain_text):
    """Шифрует строку через Windows DPAPI (привязка к текущему ПК и пользователю Windows)."""
    if not plain_text:
        return ""
    raw = str(plain_text).encode("utf-8")
    buf = ctypes.create_string_buffer(raw, len(raw))
    in_blob = _DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out_blob = _DATA_BLOB()
    if ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(in_blob), "HATElovePZ", None, None, None, 0x01, ctypes.byref(out_blob)
    ):
        try:
            enc = ctypes.string_at(out_blob.pbData, out_blob.cbData)
            return "dpapi:" + base64.b64encode(enc).decode("ascii")
        finally:
            ctypes.windll.kernel32.LocalFree(out_blob.pbData)
    return ""


def dpapi_decrypt(enc_text):
    if not enc_text or not str(enc_text).startswith("dpapi:"):
        return ""
    try:
        raw = base64.b64decode(str(enc_text)[6:])
        buf = ctypes.create_string_buffer(raw, len(raw))
        in_blob = _DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        out_blob = _DATA_BLOB()
        if ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(in_blob), None, None, None, None, 0x01, ctypes.byref(out_blob)
        ):
            try:
                return ctypes.string_at(out_blob.pbData, out_blob.cbData).decode("utf-8", errors="ignore")
            finally:
                ctypes.windll.kernel32.LocalFree(out_blob.pbData)
    except Exception:
        pass
    return ""

def get_afterlight_accounts(cfg):
    """Возвращает список аккаунтов AFTERLIGHT (автоматически мигрирует одиночный профиль)."""
    raw = cfg.get("afterlight_accounts")
    accounts = []
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict) and str(item.get("user", "")).strip():
                accounts.append({
                    "user": str(item.get("user", "")).strip(),
                    "pass_enc": str(item.get("pass_enc", "")),
                    "srv_pass_enc": str(item.get("srv_pass_enc", "")),
                    "relay": bool(item.get("relay", False)),
                })
    if not accounts and str(cfg.get("afterlight_user", "")).strip():
        accounts.append({
            "user": str(cfg.get("afterlight_user", "")).strip(),
            "pass_enc": str(cfg.get("afterlight_pass_enc", "")),
            "srv_pass_enc": str(cfg.get("afterlight_srv_pass_enc", "")),
            "relay": bool(cfg.get("afterlight_steam_relay", False)),
        })
    return accounts


def get_active_afterlight_account(cfg):
    """Возвращает активный аккаунт AFTERLIGHT или None, если профилей нет."""
    accounts = get_afterlight_accounts(cfg)
    if not accounts:
        return None
    target = str(cfg.get("afterlight_active_account") or cfg.get("afterlight_user") or "").strip().lower()
    if target:
        for acc in accounts:
            if acc["user"].lower() == target:
                return acc
    return accounts[0]


def find_steam_exe():
    """Ищет исполняемый файл steam.exe через реестр Windows и стандартные пути."""
    candidates = []
    for root_key, sub_key, val_name, is_exe in (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamExe", True),
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath", False),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath", False),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath", False),
    ):
        try:
            with winreg.OpenKey(root_key, sub_key) as k:
                raw = os.path.normpath(str(winreg.QueryValueEx(k, val_name)[0]))
                p = raw if is_exe else os.path.join(raw, "steam.exe")
                if p not in candidates:
                    candidates.append(p)
        except Exception:
            pass
    for fallback in (
        r"C:\Program Files (x86)\Steam\steam.exe",
        r"C:\Program Files\Steam\steam.exe",
    ):
        if fallback not in candidates:
            candidates.append(fallback)
    for p in candidates:
        if p and os.path.isfile(p):
            return p
    return ""


def _get_live_steam_pids():
    pids = set()
    for p in psutil.process_iter(["pid", "name"]):
        try:
            if (p.info["name"] or "").lower() == "steam.exe":
                pids.add(int(p.info["pid"]))
        except Exception:
            pass
    return pids


def is_steam_logged_in():
    """Проверяет, что живой steam.exe совпадает с ActiveProcess\\pid и вошёл в аккаунт."""
    live_pids = _get_live_steam_pids()
    if not live_pids:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam\ActiveProcess") as k:
            pid = int(winreg.QueryValueEx(k, "pid")[0])
            active_user = int(winreg.QueryValueEx(k, "ActiveUser")[0])
            if pid not in live_pids or active_user <= 0:
                return False
            try:
                dll_path = str(winreg.QueryValueEx(k, "SteamClientDll64")[0] or "").strip()
                if not dll_path or not os.path.isfile(dll_path):
                    return False
            except FileNotFoundError:
                pass
            return True
    except Exception:
        return False


def ensure_steam_running(stage_cb=None, timeout_sec=60):
    """Если Steam не запущен или ещё не залогинился — запускает его и ждёт готовности Steam API."""
    def _emit(txt):
        if callable(stage_cb):
            try:
                stage_cb(txt)
            except Exception:
                pass

    if is_steam_logged_in():
        return True, "Steam уже запущен и авторизован."

    if not _get_live_steam_pids():
        steam_exe = find_steam_exe()
        if not steam_exe:
            return False, "Не удалось автоматически найти steam.exe. Запустите Steam вручную и повторите вход."

        _emit("Запуск клиента Steam...")
        try:
            subprocess.Popen([steam_exe, "-silent"], cwd=os.path.dirname(steam_exe))
        except Exception as e:
            return False, f"Не удалось запустить Steam ({e}). Запустите клиент вручную."

    deadline = time.time() + timeout_sec
    _emit("Ожидание входа в аккаунт Steam...")
    while time.time() < deadline:
        if is_steam_logged_in():
            # Пауза для гарантированного поднятия IPC-канала steamclient64.dll на холодном старте
            time.sleep(3.5)
            return True, "Steam запущен и готов."
        time.sleep(0.5)

    return False, "Steam не успел авторизоваться за 60 сек. Войдите в аккаунт Steam и нажмите «Играть» снова."


def query_a2s_info(ip, port, timeout=2.0):
    """Запрашивает живой онлайн, слоты и пинг сервера по протоколу Steam A2S_INFO."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        req = b"\xff\xff\xff\xffTSource Engine Query\x00"
        t0 = time.perf_counter()
        s.sendto(req, (str(ip), int(port)))
        data, _ = s.recvfrom(4096)
        if len(data) >= 9 and data[4] == 0x41:
            t0 = time.perf_counter()
            s.sendto(req + data[5:9], (str(ip), int(port)))
            data, _ = s.recvfrom(4096)
        ping_ms = max(1, int((time.perf_counter() - t0) * 1000))
        if len(data) < 7 or data[4] != 0x49:
            return None
        pos = 6
        strings = []
        for _ in range(4):
            end = data.find(b"\x00", pos)
            if end == -1:
                return None
            strings.append(data[pos:end].decode("utf-8", errors="ignore"))
            pos = end + 1
        if pos + 5 > len(data):
            return None
        _app_id, players, max_players, _bots = struct.unpack_from("<HBBB", data, pos)
        return {
            "online": True,
            "name": strings[0],
            "players": int(players),
            "max_players": int(max_players),
            "ping_ms": ping_ms,
        }
    except Exception:
        return None
    finally:
        s.close()


AUTOCONNECT_MOD_ID = "HATEloveAutoConnect"
AUTOCONNECT_TOKEN_NAME = "hatelove_autoconnect.txt"

AUTOCONNECT_LUA_CODE = r"""if _G.__HATEloveAutoConnectLoaded then return end
_G.__HATEloveAutoConnectLoaded = true
print("[HATEloveAutoConnect] v2 loaded")

require "OptionScreens/ServerConnectPopup"
require "OptionScreens/ConnectToServer"

local TOKEN_FILE = "hatelove_autoconnect.txt"
local consumed = false
local bootMs = (getTimestampMs and getTimestampMs()) or 0
local visibleSinceMs = nil

local MOD_STORAGE = nil
if type(getModStorage) == "function" then
    local ok, st = pcall(getModStorage)
    if ok and st then MOD_STORAGE = st end
end

local function getStorage()
    if MOD_STORAGE then return MOD_STORAGE end
    if type(getModStorage) == "function" then
        local ok, st = pcall(getModStorage)
        if ok and st then
            MOD_STORAGE = st
            return st
        end
    end
    return nil
end

local function nowMs()
    return (getTimestampMs and getTimestampMs()) or 0
end

local function peekToken()
    local reader = nil
    local st = getStorage()
    if st and st.reader then
        local ok, r = pcall(function() return st:reader(TOKEN_FILE) end)
        if ok and r then reader = r end
    end
    if not reader and not st and type(getFileReader) == "function" then
        local ok, r = pcall(function() return getFileReader(TOKEN_FILE, false) end)
        if ok and r then reader = r end
    end
    if not reader then return nil end

    local cfg = {}
    while true do
        local line = reader:readLine()
        if not line then break end
        line = string.gsub(line, "\r", "")
        local k, v = string.match(line, "^([^=]+)=(.*)$")
        if k then cfg[k] = v end
    end
    reader:close()
    if not cfg.user or cfg.user == "" then return nil end
    return cfg
end

local function clearToken()
    local st = getStorage()
    if st then
        local deleted = false
        if st.delete then
            local ok, res = pcall(function() return st:delete(TOKEN_FILE) end)
            if ok and res ~= false then deleted = true end
        end
        if not deleted and st.writer then
            local ok, w = pcall(function() return st:writer(TOKEN_FILE) end)
            if not ok or not w then
                ok, w = pcall(function() return st:writer(TOKEN_FILE, true, false) end)
            end
            if ok and w then
                w:write("")
                w:close()
            end
        end
    elseif type(getFileWriter) == "function" then
        pcall(function()
            local writer = getFileWriter(TOKEN_FILE, true, false)
            if writer then
                writer:write("")
                writer:close()
            end
        end)
    end
end

local function getPopup()
    if ServerConnectPopup and ServerConnectPopup.instance then
        return ServerConnectPopup.instance
    end
    if MainScreen and MainScreen.instance and MainScreen.instance.serverConnectPopup then
        return MainScreen.instance.serverConnectPopup
    end
    return nil
end

local function tryAutoConnect(popup)
    if consumed then return true end
    if not popup or not popup:isVisible() then return false end
    if not popup.ip or tostring(popup.ip) == "" then return false end

    local cfg = peekToken()
    if not cfg then
        print("[HATEloveAutoConnect] No active token on popup show")
        consumed = true
        return true
    end

    local pIp = tostring(popup.ip)
    local pPort = tostring(popup.port or "")
    if tostring(cfg.ip or "") ~= pIp then
        print("[HATEloveAutoConnect] IP mismatch: token=" .. tostring(cfg.ip) .. " popup=" .. pIp)
        return false
    end
    if cfg.port and cfg.port ~= "" and tostring(cfg.port) ~= pPort then
        print("[HATEloveAutoConnect] Port mismatch: token=" .. tostring(cfg.port) .. " popup=" .. pPort)
        return false
    end

    local t = nowMs()
    if not visibleSinceMs then
        visibleSinceMs = t
        return false
    end
    -- Ждём 200 мс реального времени (не зависит от FPS в меню)
    if t > 0 and (t - visibleSinceMs) < 200 then
        return false
    end

    consumed = true
    clearToken()

    local user = cfg.user
    local pass = cfg.pass or ""
    local srvpass = cfg.srvpass or ""
    local useRelay = (cfg.relay == "1")

    if popup.usernameEntry then popup.usernameEntry:setText(user) end
    if popup.passwordEntry then popup.passwordEntry:setText(pass) end
    if popup.serverPasswordEntry and srvpass ~= "" then
        popup.serverPasswordEntry:setText(srvpass)
    end
    if getSteamModeActive() and popup.connectTypeEntry and popup.connectTypeEntry.selected then
        popup.connectTypeEntry.selected[1] = useRelay
    end
    if popup.checkFields then popup:checkFields() end

    print("[HATEloveAutoConnect] Connecting user=" .. tostring(user) .. " passLen=" .. tostring(#pass) .. " to " .. pIp .. ":" .. pPort)
    ConnectToServer.instance:connect(
        popup, "", user, pass,
        pIp, "", pPort, srvpass,
        useRelay, true, 1
    )
    return true
end

local function onTickWatcher()
    if consumed then
        Events.OnFETick.Remove(onTickWatcher)
        return
    end
    local t = nowMs()
    if bootMs > 0 and t > 0 and (t - bootMs) > 45000 then
        Events.OnFETick.Remove(onTickWatcher)
        return
    end
    local popup = getPopup()
    if popup and tryAutoConnect(popup) then
        Events.OnFETick.Remove(onTickWatcher)
    end
end
Events.OnFETick.Add(onTickWatcher)

if ServerConnectPopup and ServerConnectPopup.setServer then
    local _origSetServer = ServerConnectPopup.setServer
    function ServerConnectPopup:setServer(ip, port, passwordStr)
        print("[HATEloveAutoConnect] setServer hook: " .. tostring(ip) .. ":" .. tostring(port))
        _origSetServer(self, ip, port, passwordStr)
        visibleSinceMs = nil
    end
end

if MainScreen and MainScreen.presentServerConnectPopup then
    local _origPresent = MainScreen.presentServerConnectPopup
    function MainScreen:presentServerConnectPopup(...)
        print("[HATEloveAutoConnect] presentServerConnectPopup hook")
        _origPresent(self, ...)
        visibleSinceMs = nil
    end
end
"""


def ensure_autoconnect_mod_installed():
    """Создаёт локальный B42 микро-мод для пропуска окна логина и включает его в default.txt."""
    mod_root = os.path.join(ZOMBOID_USER_DIR, "mods", AUTOCONNECT_MOD_ID)
    b42_dir = os.path.join(mod_root, "42")
    lua_dir = os.path.join(b42_dir, "media", "lua", "client")
    os.makedirs(os.path.join(mod_root, "common"), exist_ok=True)
    os.makedirs(lua_dir, exist_ok=True)

    root_info = os.path.join(mod_root, "mod.info")
    if os.path.isfile(root_info):
        try:
            os.remove(root_info)
        except Exception:
            pass

    mod_info = (
        "name=HATElove AutoConnect\n"
        f"id={AUTOCONNECT_MOD_ID}\n"
        "description=Auto-login helper for HATElove_optimizator\n"
    )
    with open(os.path.join(b42_dir, "mod.info"), "w", encoding="utf-8") as f:
        f.write(mod_info)

    with open(os.path.join(lua_dir, "HATEloveAutoConnect.lua"), "w", encoding="utf-8") as f:
        f.write(AUTOCONNECT_LUA_CODE)

    ensure_mods_enabled_in_default_txt([AUTOCONNECT_MOD_ID])
    return True


def _autoconnect_token_paths():
    return [
        os.path.join(ZOMBOID_USER_DIR, "mod_storage", AUTOCONNECT_MOD_ID, AUTOCONNECT_TOKEN_NAME),
        os.path.join(ZOMBOID_USER_DIR, "Lua", AUTOCONNECT_TOKEN_NAME),
    ]


def cleanup_autoconnect_tokens():
    """Удаляет временные файлы токена автовхода с диска."""
    for p in _autoconnect_token_paths():
        if os.path.isfile(p):
            try:
                os.remove(p)
            except Exception:
                pass


def write_autoconnect_token(ip, port, username, password, server_password="", use_steam_relay=False):
    """Пишет одноразовый токен в mod_storage (Build 42.23+) и Lua (42.22); Lua-хук и обёртчик сразу его сотрут."""
    def _clean(s):
        return str(s or "").replace("\r", "").replace("\n", "")

    payload = "\n".join([
        f"ip={_clean(ip)}",
        f"port={_clean(port)}",
        f"user={_clean(username)}",
        f"pass={_clean(password)}",
        f"srvpass={_clean(server_password)}",
        f"relay={'1' if use_steam_relay else '0'}",
    ]) + "\n"

    paths = _autoconnect_token_paths()
    for p in paths:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(payload)
    return paths[0]


def apply_valentin_viewpoint_preset(specs=None, cfg=None):
    """Устанавливает вшитый viewpoint-live.properties с автоподстройкой под ОЗУ/CPU/GPU и синхронизирует frame-caps."""
    os.makedirs(ZOMBOID_USER_DIR, exist_ok=True)
    dst_live = os.path.join(ZOMBOID_USER_DIR, "viewpoint-live.properties")
    src_bundled = get_resource_path("viewpoint-live.properties")

    if os.path.isfile(dst_live) and not os.path.isfile(dst_live + ".bak"):
        try:
            shutil.copy2(dst_live, dst_live + ".bak")
        except Exception:
            pass

    if src_bundled and os.path.isfile(src_bundled):
        with open(src_bundled, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.read().splitlines()
        src_label = "пресет от Валентина"
    elif os.path.isfile(dst_live):
        with open(dst_live, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.read().splitlines()
        src_label = "текущий конфиг адаптирован"
    else:
        lines = ["#Viewpoint's live settings (HATElove_optimizator)"]
        src_label = "базовый конфиг"

    cores = (specs or {}).get("phys_cores", 6)
    threads = (specs or {}).get("log_threads", cores * 2)
    ram_gb = (specs or {}).get("ram_gb", 16)
    vram_gb = (specs or {}).get("vram_gb", 0)
    has_dgpu = (specs or {}).get("has_discrete_gpu", True)
    weak_pc = (specs or {}).get("tier") == "Слабый ПК" or cores <= 4 or ram_gb < 12 or (not has_dgpu) or (0 < vram_gb < 4)

    ram_cfg = int(re.sub(r"\D", "", str((cfg or {}).get("ram", "8G"))) or "8")
    soft_heap_gb = max(3, min(12, ram_cfg - 2 if ram_cfg >= 8 else ram_cfg))
    cook_threads = 2 if threads <= 4 else (3 if threads <= 8 else 4)
    far_workers = 1 if threads <= 4 else (2 if threads <= 8 else 3)

    overrides = {
        "graphics.preset": "Custom",
        "packPreset.default": "Custom",
        "onboarding.finished": "true",
        "memory.softHeap": f"{soft_heap_gb} GiB",
        "chunks.cookThreads": str(cook_threads),
        "far.workers": str(far_workers),
        "pack.default.farShadows": "false",
    }
    if weak_pc:
        overrides.update({
            "memory.minecraftMiB": "1024",
            "memory.farMiB": "320",
            "memory.shellMiB": "192",
            "memory.corpseMiB": "128",
            "pack.default.sunShadows": "false",
            "pack.default.flashlightShadow": "false",
            "pack.default.puddles": "false",
            "pack.default.bloom": "false",
            "pack.default.shadowResolution": "1024",
            "pack.default.antialiasing": "fxaa",
        })

    out_lines, seen = [], set()
    for ln in lines:
        if "=" in ln and not ln.lstrip().startswith("#"):
            k, _ = ln.split("=", 1)
            k_clean = k.strip()
            if k_clean in overrides:
                out_lines.append(f"{k_clean}={overrides[k_clean]}")
                seen.add(k_clean)
                continue
        out_lines.append(ln)
    for k, v in overrides.items():
        if k not in seen:
            out_lines.append(f"{k}={v}")

    with open(dst_live, "w", encoding="utf-8") as f:
        f.write("\n".join(out_lines) + "\n")

    # Синхронизация viewpoint-frame-caps.properties с лимитом FPS из лаунчера (меню = игре)
    fps_cap = str((cfg or {}).get("fps_cap", "uncapped")).strip().lower()
    game_val = "uncapped" if fps_cap in ("", "0", "uncapped", "none") else re.sub(r"\D", "", fps_cap) or "uncapped"
    menu_val = game_val
    fc_path = os.path.join(ZOMBOID_USER_DIR, "viewpoint-frame-caps.properties")
    with open(fc_path, "w", encoding="utf-8") as f:
        f.write(
            "#Viewpoint's frame rate caps (synced by HATElove_optimizator)\n"
            f"game={game_val}\n"
            f"menu={menu_val}\n"
            "version=2\n"
        )

    return f"{src_label} (softHeap {soft_heap_gb} GiB, потоки {cook_threads}/{far_workers})"


PZOPT_WORKSHOP_ID = "3805285544"
PZOPT_AGENT_ARG = "-javaagent:pzopt/agent/pzopt-agent.jar"


def get_pz_jar_revision(pz_dir):
    jar_p = os.path.join(pz_dir, "projectzomboid.jar")
    if not os.path.exists(jar_p):
        return None
    try:
        with zipfile.ZipFile(jar_p, "r") as zf:
            data = zf.read("zombie/GitVersion.class").decode("ascii", errors="ignore")
            m = re.search(r"\b[0-9a-f]{10}\b", data)
            return m.group(0) if m else None
    except Exception:
        return None


def find_pzopt_workshop_dir(pz_dir, target_rev=None):
    roots = []
    if pz_dir:
        steamapps = os.path.dirname(os.path.dirname(os.path.normpath(pz_dir)))
        roots.append(os.path.join(steamapps, "workshop", "content", "108600", PZOPT_WORKSHOP_ID, "mods", "PZ_Optimization"))

    for root_key, sub_key, val_name in (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
    ):
        try:
            with winreg.OpenKey(root_key, sub_key) as k:
                s_root = os.path.normpath(str(winreg.QueryValueEx(k, val_name)[0]))
                roots.append(os.path.join(s_root, "steamapps", "workshop", "content", "108600", PZOPT_WORKSHOP_ID, "mods", "PZ_Optimization"))
                vdf = os.path.join(s_root, "steamapps", "libraryfolders.vdf")
                if os.path.exists(vdf):
                    with open(vdf, "r", encoding="utf-8", errors="ignore") as f:
                        for m in re.findall(r'"path"\s+"([^"]+)"', f.read()):
                            lib = os.path.normpath(m.replace("\\\\", "\\"))
                            roots.append(os.path.join(lib, "steamapps", "workshop", "content", "108600", PZOPT_WORKSHOP_ID, "mods", "PZ_Optimization"))
        except Exception:
            pass

    best_dir, best_built = None, -1
    seen = set()
    for mod_root in roots:
        if not mod_root or mod_root in seen or not os.path.exists(mod_root):
            continue
        seen.add(mod_root)
        for ver_name in os.listdir(mod_root):
            c_dir = os.path.join(mod_root, ver_name, "pzopt-classes")
            info_p = os.path.join(c_dir, "pzopt", "build-info.properties")
            list_p = os.path.join(c_dir, "pzopt-files.txt")
            if not (os.path.exists(info_p) and os.path.exists(list_p)):
                continue
            props = {}
            try:
                with open(info_p, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        if "=" in line and not line.lstrip().startswith("#"):
                            k, v = line.split("=", 1)
                            props[k.strip()] = v.strip()
            except Exception:
                continue
            if target_rev and props.get("revision") != target_rev:
                continue
            built = int(props.get("built", "0") or "0")
            if built > best_built:
                best_built = built
                best_dir = c_dir
    return best_dir


def download_pzopt_release_zip(rev, dest_zip, stage_cb=None, meta_out=None):
    def _emit(txt):
        if callable(stage_cb):
            try:
                stage_cb(txt)
            except Exception:
                pass

    _emit("Этап 2/4: Запрос списка релизов PZ_Optimization с GitHub (таймаут 20 с)...")
    req = urllib.request.Request(
        "https://api.github.com/repos/xD3I/PZ_Optimization/releases?per_page=30",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "HATElove-Optimizator"}
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            releases = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(
            "Не удалось подключиться к GitHub (таймаут или нет доступа к сети).\n\n"
            "Проверьте интернет, системную дату или временно переключите VPN и повторите установку.\n"
            f"Детали: {exc}"
        ) from exc

    target_name = f"pzopt-{rev}-classes.zip"
    best_url, best_ts, best_tag = None, "", ""
    for rel in releases:
        if rel.get("draft"):
            continue
        tag = rel.get("tag_name") or rel.get("name") or ""
        for asset in rel.get("assets", []):
            if asset.get("name") == target_name and asset.get("browser_download_url"):
                ts = str(asset.get("updated_at") or rel.get("published_at") or "")
                if not best_url or ts > best_ts:
                    best_url, best_ts, best_tag = asset["browser_download_url"], ts, tag

    if best_url:
        if isinstance(meta_out, dict):
            meta_out["tag"] = best_tag
            meta_out["asset_updated"] = best_ts
        _emit(f"Этап 3/4: Скачивание {target_name} с GitHub...")
        dl_req = urllib.request.Request(best_url, headers={"User-Agent": "HATElove-Optimizator"})
        try:
            with urllib.request.urlopen(dl_req, timeout=25) as r_in, open(dest_zip, "wb") as f_out:
                total = int(r_in.headers.get("Content-Length") or 0)
                done = 0
                last_pct = -1
                while True:
                    chunk = r_in.read(65536)
                    if not chunk:
                        break
                    f_out.write(chunk)
                    done += len(chunk)
                    if total > 0:
                        pct = min(100, int(done * 100 / total))
                        if pct != last_pct:
                            last_pct = pct
                            _emit(f"Этап 3/4: Скачивание {target_name} с GitHub ({pct}%)...")
            return True
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(
                "Обрыв загрузки архива PZ_Optimization с GitHub.\n\n"
                "Проверьте соединение с интернетом и повторите попытку.\n"
                f"Детали: {exc}"
            ) from exc
    return False


def ensure_pzopt_agent_first(pz_dir, enable=True):
    json_path = os.path.join(pz_dir, "ProjectZomboid64.json")
    if not os.path.exists(json_path):
        return False
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    vm_args = [a for a in data.get("vmArgs", []) if a != PZOPT_AGENT_ARG]
    if enable:
        vm_args.insert(0, PZOPT_AGENT_ARG)
    else:
        vm_args = [a for a in vm_args if a not in PZOPT_JIT_FLAGS]
    vm_args = _order_java_agents(vm_args, pz_dir, restore_pzopt=enable)
    data["vmArgs"] = vm_args

    cp = data.get("classpath", [])
    if enable and "." not in cp:
        data["classpath"] = ["."] + cp

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)
    return True


def is_pzopt_present(pz_dir):
    # pzopt_installed_check_v4
    if not pz_dir:
        return False
    if not os.path.isfile(os.path.join(pz_dir, "pzopt", "agent", "pzopt-agent.jar")):
        return False
    json_path = os.path.join(pz_dir, "ProjectZomboid64.json")
    if os.path.isfile(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                vm_args = json.load(f).get("vmArgs", [])
                if any("pzopt-agent.jar" in str(a).replace("\\", "/").lower() for a in vm_args):
                    return True
        except Exception:
            pass
    return (
        os.path.isfile(os.path.join(pz_dir, "pzopt", "Config.class"))
        or os.path.isfile(os.path.join(ZOMBOID_USER_DIR, "pzopt", "options.ini"))
    )


def is_pzopt_installed_current(pz_dir):
    if not pz_dir or not os.path.exists(os.path.join(pz_dir, "pzopt", "agent", "pzopt-agent.jar")):
        return False
    rev = get_pz_jar_revision(pz_dir)
    if not rev:
        return False
    for check_path in (
        os.path.join(pz_dir, "pzopt-installed.txt"),
        os.path.join(pz_dir, "pzopt", "build-info.properties"),
    ):
        if os.path.exists(check_path):
            try:
                with open(check_path, "r", encoding="utf-8", errors="ignore") as f:
                    txt = f.read()
                    if f"revision={rev}" in txt or rev in txt:
                        return True
            except Exception:
                pass
    agent_jar = os.path.join(pz_dir, "pzopt", "agent", "pzopt-agent.jar")
    try:
        with zipfile.ZipFile(agent_jar, "r") as zf:
            for name in zf.namelist():
                if name.endswith("build-info.properties"):
                    if rev in zf.read(name).decode("utf-8", errors="ignore"):
                        return True
    except Exception:
        pass
    return False

def parse_menu_framerate_index(cfg=None):
    """Сохраняет выбранный в игре menuFramerateIndex из framecap.ini; если файла нет — 1 (Uncapped)."""
    fc_path = os.path.join(ZOMBOID_USER_DIR, "pzopt", "framecap.ini")
    if os.path.isfile(fc_path):
        try:
            with open(fc_path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if line.strip().startswith("menuFramerateIndex="):
                        val = line.split("=", 1)[1].strip()
                        if val.isdigit():
                            return int(val)
        except Exception:
            pass
    return 1

def parse_synced_game_fps(cfg=None):
    """Возвращает gameFps для framecap.ini: 0 = брать из options.ini (до 244 и uncapped), >244 = прямой лимит."""
    raw = str((cfg or {}).get("fps_cap", "90")).strip().lower()
    if raw in ("", "0", "uncapped", "none", "unlimited", "без лимита"):
        return 0
    digits = re.sub(r"\D", "", raw)
    val = int(digits) if digits else 0
    return val if val > 244 else 0


def build_pzopt_preset_dict(specs=None, cfg=None):
    """Единый словарь ключей для Zomboid/Lua/pzopt-presets.ini и Zomboid/pzopt/options.ini."""
    # HATELOVE_PZOPT_MAX_V4
    cores = (specs or {}).get("phys_cores", 6)
    log_threads = (specs or {}).get("log_threads", cores * 2)
    ram = (specs or {}).get("ram_gb", 16)
    cpu_tier = (specs or {}).get("cpu_tier", "mid" if cores <= 6 else "high")
    gpu_vendor = (specs or {}).get("gpu_vendor", "nvidia")
    weak_pc = (specs or {}).get("tier") == "Слабый ПК" or cores <= 4 or ram < 12
    max_zoom = int(re.sub(r"\D", "", str((cfg or {}).get("max_zoom", "175"))) or "175")
    use_vsync = bool((cfg or {}).get("vsync", False))
    disable_wind = bool((cfg or {}).get("disable_wind", True))

    settings = {
        "actionEvalChange": "2",
        "actionEvalParallel": "true",
        "allocBoxing": "true",
        "allocItemWeight": "true",
        "allocOwn": "true",
        "allocScratch": "true",
        "allocStreams": "true",
        "allocStrings": "true",
        "animBatchAsync": "true",
        "animBonesParallel": "true",
        "animalLosSnapshotExact": "true",
        "bakeAheadMs": "750",
        "batchInline": "true",
        "bloodAppendVegetation": "true",
        "bloodFadeFix": "true",
        "boneMathFast": "true",
        "bootParseAsync": "true",
        "bootSpecsAsync": "true",
        "borderlessFullscreen": "false",
        "branches": "checked",
        "burstGovernor": "true",
        "catImageEnabled": "false",
        "checkLightsSet": "true",
        "compositeCull": "mdisc",
        "cursorLatch": "true",
        "dlssWaterCurrent": "false",
        "driveCameraLate": "true",
        "dsFast": "true",
        "ecsLookupFast": "true",
        "edgeTestFast": "true",
        "emptyLevelSkip": "true",
        "enhancementsEnabled": "false",
        "exactFramebuffers": "true",
        "ferriteKeyframeShare": "true",
        "ferriteSlotKeys": "true",
        "fireLampShare": "1",
        "floorDecalsDry": "true",
        "focusEvents": "true",
        "fogPass": "true",
        "fogScalePct": "25",
        "frameClockSmooth": "false",
        "frameQueue": "false",
        "frameStartGate": "true",
        "gcSlack": "true",
        "genFastSimplex": "true",
        "genNoiseAheadCpu": "true",
        "genNoiseMemo": "true",
        "genRegexCache": "true",
        "genSkipLater": "true",
        "glNoError": "true",
        "gpuMaxFrames": "2",
        "handoffBudgetPct": "10",
        "handoffChunkRand": "true",
        "handoffMidSplit": "true",
        "limiterSleep": "true",
        "loops": "exact",
        "luaCollideDedupe": "true",
        "luaEventDispatchFast": "true",
        "luaEventSkipEmpty": "true",
        "luaFastTable": "true",
        "luaIndexCache": "true",
        "luaInternConstants": "true",
        "luaJavaFast": "true",
        "luaJit": "true",
        "luaJitContain": "true",
        "luaLoadBatch": "true",
        "luaLoadNearestFirst": "true",
        "luaLoadNoopSkip": "true",
        "luaPatternFast": "true",
        "luaSilentCombined": "true",
        "luaSkipEmpty": "true",
        "luaStringFast": "true",
        "luaTickAdaptive": "budget",
        "luaTickInputWake": "true",
        "luaZombieBatchApi": "true",
        "luaZombieCostShare": "true",
        "luaZombieDirtySkip": "true",
        "mapObjectsFast": "true",
        "modCompat": "auto",
        "modProfile": "performance",
        "playerLosFast": "true",
        "playerLosParallel": "true",
        "postupdateEligibleOnWorker": "true",
        "postupdateFuse": "true",
        "postupdateNoopSkip": "true",
        "postupdateParallel": "true",
        "postupdateVehicleOnWorker": "true",
        "preloadAnimSets": "true",
        "profilerOffSkip": "true",
        "programCache": "true",
        "reflexBoost": "true" if gpu_vendor == "nvidia" else "false",
        "reflexSleep": "true",
        "renderPrewarm": "true",
        "ringSharedIndex": "true",
        "separateMemo": "true",
        "shaderCache": "true",
        "shaderParallelCompile": "true",
        "shaderWarmup": "true",
        "spriteFilterSprites": "false",
        "treeBakeMaxChunksPerSec": "24",
        "uiAnimate": "false",
        "uiHoverHz": "30",
        "uiLuaFast": "true",
        "uiRetainedMods": "true",
        "uiSlack": "true",
        "uiTickStagger": "true",
        "unseenNoBones": "true",
        "unseenNoDraw": "true",
        "upscalerObjectMv": "false",
        "visItemMinPx": "6",
        "visSplashBatch": "true",
        "visSplashCull": "true",
        "visSplashIdle": "true",
        "visSquareCull": "true",
        "visTreeCull": "6",
        "vrr": "off",
        "weatherFxScalePct": "33",
        "windSpriteSway": "false" if disable_wind else "true",
        "windowsInChunkTexture": "true",
        "worldSoundFast": "true",
        "zombieCameraCull": "true",
        "zombieCheckSpread": "4",
        "zombieCullSortFast": "true",
        "zombieFirstSightSprite": "true",
        "zombieGroupTick": "true",
        "zombieLadder": "true",
        "zombieLodDynamic": "true",
        "zombieOffscreenMin": "true",
        "zombieOffscreenTier": "2",
        "zombieUnseenMin": "true",
        "zombieUnseenTier": "2",
    }

    if use_vsync:
        settings["vblankLock"] = "true"
    fps_cap_raw = str((cfg or {}).get("fps_cap", "90")).strip().lower()
    if fps_cap_raw in ("", "0", "uncapped", "none"):
        settings["presentPacing"] = "off"

    ultra_stab = bool((cfg or {}).get("ultra_stability", False)) or (cfg is None and log_threads <= 4)
    use_fsr1 = bool((cfg or {}).get("pzopt_fsr1", False))

    chunk_mode = str((cfg or {}).get("chunk_grid", "auto")).strip().lower()
    if chunk_mode == "0":
        chosen_grid = "0"
        grid_txt = "сетка сток (19×19)"
    elif chunk_mode in ("7", "9", "11", "13", "15", "19"):
        chosen_grid = chunk_mode
        grid_txt = f"сетка {chunk_mode}×{chunk_mode}"
    else:
        # Автоматика под железо и зум (база 11×11 по правилам PZ_Optimization: без лимита авто 90 км/ч)
        if weak_pc:
            chosen_grid = "9" if ultra_stab else "11"
        elif cpu_tier != "high":
            chosen_grid = "11" if max_zoom <= 150 else "13"
        else:
            chosen_grid = "13" if max_zoom <= 175 else "15"
        grid_txt = f"сетка {chosen_grid}×{chosen_grid}"

    if chosen_grid != "0":
        settings["chunkGridWidth"] = chosen_grid
    # chunkGridFollowView работает только в одиночке и только на сетках шире ваниллы (>19)
    if chosen_grid.isdigit() and int(chosen_grid) > 19:
        settings["chunkGridFollowView"] = "true" if (cfg or {}).get("chunk_follow_view", True) else "false"

    if weak_pc:
        settings["fileThreads"] = "2"
        settings["charDrawThreads"] = "4" if log_threads >= 8 else "2"
        if log_threads > 4:
            settings["loadWorkers"] = "2"
            settings["workers"] = "1"
        settings["zombieLodMin3d"] = "64"
        settings["zombieOffscreenTier"] = "3"
        settings["zombieUnseenTier"] = "3"
        settings["zombieRateFloor"] = "true"
        settings["zombieRateFloorHz"] = "30"
        settings["zombieSimLodTiles"] = "12"
        settings["zombieCheckSpread"] = "6"
        settings["luaTickHz"] = "30"
        settings["luaZombieLodNear"] = "6"
        settings["luaZombieLodHz1"] = "10"
        settings["luaZombieLodHz2"] = "2"
        settings["weatherFxScalePct"] = "25"
        settings["renderChunkTopUp"] = "16"
        settings["farLod"] = "true"
        settings["farLodZoomPct"] = "150"
        settings["farLodConvert"] = "true"
        settings["farLodPoolMax"] = "8"
        profile_label = f"HATELOVE_OPTIMIZATION MAX — {grid_txt}, потоки 2/{settings['charDrawThreads']}, Lua 30Hz, 3D-зомби 64"
    elif cpu_tier != "high" or max_zoom <= 175:
        settings["fileThreads"] = "4"
        settings["charDrawThreads"] = "6" if cores >= 6 else "4"
        settings["zombieLodMin3d"] = "64"
        profile_label = f"HATELOVE_OPTIMIZATION MAX — All Opt + LuaJIT + Sim60 + {grid_txt}, потоки 4/{settings['charDrawThreads']}"
    else:
        settings["fileThreads"] = "6"
        settings["charDrawThreads"] = "8"
        settings["zombieLodMin3d"] = "64"
        profile_label = f"HATELOVE_OPTIMIZATION MAX — All Opt + LuaJIT + Sim60 + {grid_txt}, все потоки"

    if ultra_stab:
        settings["frameThreads"] = "2"
        settings["soundTickHz"] = "30"
        settings["audioLimiter"] = "false"
        settings["bakeFrameBudget"] = "4"
        settings["bakeBudget"] = "4"
        settings["lightingBudget"] = "4"
        settings["treeBakeMaxChunksPerSec"] = "12"
        settings["zombieLodMin3d"] = "64"
        settings["zombieSimLodTiles"] = "8"
        settings["zombieRateFloor"] = "true"
        settings["zombieRateFloorHz"] = "30"
        settings["luaTickHz"] = "30"
        settings["renderChunkTopUp"] = "0"
        settings["weatherFxScalePct"] = "25"
        settings["uiHoverHz"] = "30"
        settings["loops"] = "all"
        profile_label += " + Ультра-стабильность"

    if use_fsr1:
        settings["enhancementsEnabled"] = "true"
        settings["upscaler"] = "fsr1"
        settings["upscalerQuality"] = "quality"
        settings["dynRes"] = "true"
        settings["dynResMinPct"] = "50"
        settings["perPixelLighting"] = "false"
        settings["voxelLighting"] = "false"
        settings["torchShadows"] = "false"
        settings["sunShadows"] = "false"
        settings["ambientOcclusion"] = "false"
        settings["godRays"] = "false"
        settings["waterReflections"] = "false"
        settings["dlssWaterCurrent"] = "false"
        settings["upscalerObjectMv"] = "false"
        profile_label += " + FSR 1.0 (50–67%)"

    if bool((cfg or {}).get("viewpoint_mode", False)):
        settings["modCompat"] = "auto"
        profile_label += " + Viewpoint (modCompat=auto)"

    return "HATELOVE_OPTIMIZATION", settings, profile_label

def find_pzopt_workshop_mod_dir(pz_dir=""):
    """Проверяет наличие скачанного мода PZ_Optimization (3805285544) в Steam Workshop или Zomboid/mods."""
    candidates = []
    if pz_dir:
        steamapps_dir = os.path.abspath(os.path.join(pz_dir, "..", ".."))
        candidates.append(os.path.join(steamapps_dir, "workshop", "content", "108600", "3805285544", "mods", "PZ_Optimization"))

    candidates.append(os.path.join(ZOMBOID_USER_DIR, "mods", "PZ_Optimization"))

    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            steam_path, _ = winreg.QueryValueEx(k, "SteamPath")
        if steam_path:
            steam_path = os.path.normpath(steam_path)
            candidates.append(os.path.join(steam_path, "steamapps", "workshop", "content", "108600", "3805285544", "mods", "PZ_Optimization"))
            vdf_path = os.path.join(steam_path, "steamapps", "libraryfolders.vdf")
            if os.path.exists(vdf_path):
                with open(vdf_path, "r", encoding="utf-8", errors="ignore") as f:
                    vdf_txt = f.read()
                for m in re.finditer(r'"path"\s+"([^"]+)"', vdf_txt):
                    lib_dir = m.group(1).replace("\\\\", "\\")
                    candidates.append(os.path.join(lib_dir, "steamapps", "workshop", "content", "108600", "3805285544", "mods", "PZ_Optimization"))
    except Exception:
        pass

    seen = set()
    for path in candidates:
        norm = os.path.normcase(os.path.normpath(path))
        if norm in seen:
            continue
        seen.add(norm)
        if os.path.isfile(os.path.join(path, "mod.info")):
            return path
    return ""


def ensure_pzopt_mod_enabled_in_default_txt(pz_dir=""):
    """Включает \\PZ_Optimization в Zomboid/mods/default.txt только если мод реально найден в Workshop/mods."""
    if not find_pzopt_workshop_mod_dir(pz_dir):
        return False

    mods_dir = os.path.join(ZOMBOID_USER_DIR, "mods")
    default_txt = os.path.join(mods_dir, "default.txt")
    os.makedirs(mods_dir, exist_ok=True)
    mod_entry = r"\PZ_Optimization"

    if not os.path.exists(default_txt):
        with open(default_txt, "w", encoding="utf-8") as f:
            f.write(f"VERSION = 1\n\nmods\n{{\n\tmod = {mod_entry},\n}}\n\nmaps\n{{\n}}\n")
        return True

    try:
        with open(default_txt, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        if re.search(r"mod\s*=\s*\\?PZ_Optimization\b", content):
            return True
        if re.search(r"mods\s*\{", content):
            updated = re.sub(
                r"(mods\s*\{\s*\r?\n)",
                lambda match: f"{match.group(1)}\tmod = {mod_entry},\n",
                content,
                count=1,
            )
        else:
            updated = content.rstrip() + f"\n\nmods\n{{\n\tmod = {mod_entry},\n}}\n"
        with open(default_txt, "w", encoding="utf-8") as f:
            f.write(updated)
        return True
    except Exception:
        return False

def get_pzopt_lua_keys(pz_dir):
    """Читает все объявленные ключи настроек из pzopt_optimizations_options.lua установленного билда."""
    if not pz_dir or not os.path.isdir(pz_dir):
        return set()
    lua_path = os.path.join(pz_dir, "media", "lua", "client", "pzopt", "pzopt_optimizations_options.lua")
    if not os.path.isfile(lua_path):
        lua_root = os.path.join(pz_dir, "media", "lua")
        if os.path.isdir(lua_root):
            for r_dir, _, files in os.walk(lua_root):
                if "pzopt_optimizations_options.lua" in files:
                    lua_path = os.path.join(r_dir, "pzopt_optimizations_options.lua")
                    break
    if not os.path.isfile(lua_path):
        return set()
    try:
        with open(lua_path, "r", encoding="utf-8", errors="ignore") as f:
            txt = f.read()
        keys = set(re.findall(r'\bkey\s*=\s*"([a-zA-Z0-9_.\-]+)"', txt))
        keys.update(re.findall(r'"([a-z][a-zA-Z0-9_.\-]{1,48})"', txt))
        return keys
    except Exception:
        return set()


def _is_valid_java_class_file(path):
    """Проверяет, что .class не пустой и начинается с Java-заголовка 0xCAFEBABE."""
    try:
        if not path or not os.path.isfile(path) or os.path.getsize(path) < 256:
            return False
        with open(path, "rb") as f:
            return f.read(4) == b"\xCA\xFE\xBA\xBE"
    except Exception:
        return False


PZOPT_PROBE_B64 = "yv66vgAAAD0AlAoAAgADBwAEDAAFAAYBABBqYXZhL2xhbmcvT2JqZWN0AQAGPGluaXQ+AQADKClWCgAIAAkHAAoMAAsADAEAD2phdmEvbGFuZy9DbGFzcwEAB2Zvck5hbWUBACUoTGphdmEvbGFuZy9TdHJpbmc7KUxqYXZhL2xhbmcvQ2xhc3M7BwAOAQAQamF2YS9sYW5nL1N0cmluZwoACAAQDAARABIBAAlnZXRNZXRob2QBAEAoTGphdmEvbGFuZy9TdHJpbmc7W0xqYXZhL2xhbmcvQ2xhc3M7KUxqYXZhL2xhbmcvcmVmbGVjdC9NZXRob2Q7CgAUABUHABYMABcAGAEAGGphdmEvbGFuZy9yZWZsZWN0L01ldGhvZAEADXNldEFjY2Vzc2libGUBAAQoWilWCAAaAQAGc3RhdGljCgANABwMAB0AHgEABmVxdWFscwEAFShMamF2YS9sYW5nL09iamVjdDspWgoACAAgDAAhACIBABZnZXREZWNsYXJlZENvbnN0cnVjdG9yAQAzKFtMamF2YS9sYW5nL0NsYXNzOylMamF2YS9sYW5nL3JlZmxlY3QvQ29uc3RydWN0b3I7CgAkACUHACYMACcAKAEAHWphdmEvbGFuZy9yZWZsZWN0L0NvbnN0cnVjdG9yAQALbmV3SW5zdGFuY2UBACcoW0xqYXZhL2xhbmcvT2JqZWN0OylMamF2YS9sYW5nL09iamVjdDsKACoAKwcALAwALQAuAQATamF2YS9uaW8vZmlsZS9QYXRocwEAA2dldAEAOyhMamF2YS9sYW5nL1N0cmluZztbTGphdmEvbGFuZy9TdHJpbmc7KUxqYXZhL25pby9maWxlL1BhdGg7CQAwADEHADIMADMANAEAIWphdmEvbmlvL2NoYXJzZXQvU3RhbmRhcmRDaGFyc2V0cwEABVVURl84AQAaTGphdmEvbmlvL2NoYXJzZXQvQ2hhcnNldDsKADYANwcAOAwAOQA6AQATamF2YS9uaW8vZmlsZS9GaWxlcwEADHJlYWRBbGxMaW5lcwEAQChMamF2YS9uaW8vZmlsZS9QYXRoO0xqYXZhL25pby9jaGFyc2V0L0NoYXJzZXQ7KUxqYXZhL3V0aWwvTGlzdDsLADwAPQcAPgwAPwBAAQAOamF2YS91dGlsL0xpc3QBAAhpdGVyYXRvcgEAFigpTGphdmEvdXRpbC9JdGVyYXRvcjsLAEIAQwcARAwARQBGAQASamF2YS91dGlsL0l0ZXJhdG9yAQAHaGFzTmV4dAEAAygpWgsAQgBIDABJAEoBAARuZXh0AQAUKClMamF2YS9sYW5nL09iamVjdDsKAA0ATAwATQBOAQAEdHJpbQEAFCgpTGphdmEvbGFuZy9TdHJpbmc7CgANAFAMAFEARgEAB2lzRW1wdHkKABQAUwwAVABVAQAGaW52b2tlAQA5KExqYXZhL2xhbmcvT2JqZWN0O1tMamF2YS9sYW5nL09iamVjdDspTGphdmEvbGFuZy9PYmplY3Q7CQBXAFgHAFkMAFoAWwEAEGphdmEvbGFuZy9TeXN0ZW0BAANvdXQBABVMamF2YS9pby9QcmludFN0cmVhbTsIAF0BAARudWxsCgACAF8MAGAATgEACHRvU3RyaW5nEgAAAGIMAGMAZAEAF21ha2VDb25jYXRXaXRoQ29uc3RhbnRzAQA4KExqYXZhL2xhbmcvU3RyaW5nO0xqYXZhL2xhbmcvU3RyaW5nOylMamF2YS9sYW5nL1N0cmluZzsKAGYAZwcAaAwAaQBqAQATamF2YS9pby9QcmludFN0cmVhbQEAB3ByaW50bG4BABUoTGphdmEvbGFuZy9TdHJpbmc7KVYHAGwBABNqYXZhL2xhbmcvVGhyb3dhYmxlCgACAG4MAG8AcAEACGdldENsYXNzAQATKClMamF2YS9sYW5nL0NsYXNzOwoACAByDABzAE4BAA1nZXRTaW1wbGVOYW1lEgABAGIHAHYBAApQem9wdFByb2JlAQAEQ29kZQEAD0xpbmVOdW1iZXJUYWJsZQEABG1haW4BABYoW0xqYXZhL2xhbmcvU3RyaW5nOylWAQANU3RhY2tNYXBUYWJsZQcAfQEAE1tMamF2YS9sYW5nL1N0cmluZzsBAApFeGNlcHRpb25zBwCAAQATamF2YS9sYW5nL0V4Y2VwdGlvbgEAClNvdXJjZUZpbGUBAA9Qem9wdFByb2JlLmphdmEBABBCb290c3RyYXBNZXRob2RzDwYAhQoAhgCHBwCIDABjAIkBACRqYXZhL2xhbmcvaW52b2tlL1N0cmluZ0NvbmNhdEZhY3RvcnkBAJgoTGphdmEvbGFuZy9pbnZva2UvTWV0aG9kSGFuZGxlcyRMb29rdXA7TGphdmEvbGFuZy9TdHJpbmc7TGphdmEvbGFuZy9pbnZva2UvTWV0aG9kVHlwZTtMamF2YS9sYW5nL1N0cmluZztbTGphdmEvbGFuZy9PYmplY3Q7KUxqYXZhL2xhbmcvaW52b2tlL0NhbGxTaXRlOwgAiwEABk9LfAF8AQgAjQEAB0VSUnwBfAEBAAxJbm5lckNsYXNzZXMHAJABACVqYXZhL2xhbmcvaW52b2tlL01ldGhvZEhhbmRsZXMkTG9va3VwBwCSAQAeamF2YS9sYW5nL2ludm9rZS9NZXRob2RIYW5kbGVzAQAGTG9va3VwACEAdQACAAAAAAACAAEABQAGAAEAdwAAAB0AAQABAAAABSq3AAGxAAAAAQB4AAAABgABAAAABwAJAHkAegACAHcAAAHSAAYACQAAANAqvgeiAASxKgMyuAAHTCsqBDIEvQAIWQMSDVO2AA9NLAS2ABMSGSoFMrYAG5kABwGnABIrA70ACLYAHwO9AAK2ACNOKgYyA70ADbgAKbIAL7gANToEGQS5ADsBADoFGQW5AEEBAJkAahkFuQBHAQDAAA06BhkGtgBLOgcZB7YAT5kABqf/2ywtBL0AAlkDGQdTtgBSOgiyAFYZBxkIxwAIElynAAgZCLYAXroAYQAAtgBlpwAaOgiyAFYZBxkItgBttgBxugB0AAC2AGWn/5KxAAEAhgCyALUAawACAHgAAABCABAAAAAJAAcACgAOAAsAHwAMACQADQBDAA4AVQAPAHQAEAB7ABEAhgATAJYAFACyABcAtQAVALcAFgDMABgAzwAZAHsAAACgAAoH/QArBwAIBwAUTgcAAv4AGwcAAgcAPAcAQv0AJwcADQcADf8AHgAJBwB8BwAIBwAUBwACBwA8BwBCBwANBwANBwACAAIHAGYHAA3/AAQACQcAfAcACAcAFAcAAgcAPAcAQgcADQcADQcAAgADBwBmBwANBwAN/wAKAAgHAHwHAAgHABQHAAIHADwHAEIHAA0HAA0AAQcAa/kAFvoAAgB+AAAABAABAH8AAwCBAAAAAgCCAIMAAAAOAAIAhAABAIoAhAABAIwAjgAAAAoAAQCPAJEAkwAZ"


def query_pzopt_java_defaults(pz_dir, keys):
    """Запрашивает реальные дефолты текущего билда и CPU через jre64 -> pzopt.Config.defaultOf(String)."""
    if not pz_dir or not keys:
        return None
    java_exe = os.path.join(pz_dir, "jre64", "bin", "java.exe")
    if not os.path.isfile(java_exe):
        return None
    if not os.path.isfile(os.path.join(pz_dir, "pzopt", "Config.class")) and not os.path.isfile(
        os.path.join(pz_dir, "pzopt", "agent", "pzopt-agent.jar")
    ):
        return None

    cp_items = [pz_dir]
    json_path = os.path.join(pz_dir, "ProjectZomboid64.json")
    if os.path.isfile(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                jdata = json.load(f)
            for entry in jdata.get("classpath", []):
                if entry in (".", "./", ".\\"):
                    continue
                full = entry if os.path.isabs(entry) else os.path.join(pz_dir, entry)
                if os.path.exists(full) and full not in cp_items:
                    cp_items.append(full)
        except Exception:
            pass
    for extra in (
        os.path.join(pz_dir, "projectzomboid.jar"),
        os.path.join(pz_dir, "pzopt", "agent", "pzopt-agent.jar"),
    ):
        if os.path.exists(extra) and extra not in cp_items:
            cp_items.append(extra)

    probe_bytes = b""
    if PZOPT_PROBE_B64:
        try:
            raw_b = base64.b64decode(PZOPT_PROBE_B64)
            if len(raw_b) >= 256 and raw_b[:4] == b"\xCA\xFE\xBA\xBE":
                probe_bytes = raw_b
        except Exception:
            pass
    if not probe_bytes:
        probe_src = get_resource_path("PzoptProbe.class")
        if probe_src and os.path.isfile(probe_src) and os.path.getsize(probe_src) >= 256:
            try:
                with open(probe_src, "rb") as pf:
                    raw_b = pf.read()
                if raw_b[:4] == b"\xCA\xFE\xBA\xBE":
                    probe_bytes = raw_b
            except Exception:
                pass
    if not probe_bytes:
        return None

    try:
        with tempfile.TemporaryDirectory(prefix="pzopt_probe_") as tmp_dir:
            probe_path = os.path.join(tmp_dir, "PzoptProbe.class")
            keys_path = os.path.join(tmp_dir, "keys.txt")
            with open(probe_path, "wb") as pf:
                pf.write(probe_bytes)
            with open(keys_path, "w", encoding="utf-8") as kf:
                kf.write("\n".join(sorted(set(keys))) + "\n")

            cp_str = os.pathsep.join([tmp_dir] + cp_items)
            env = os.environ.copy()
            jre_bin = os.path.dirname(java_exe)
            env["PATH"] = jre_bin + os.pathsep + pz_dir + os.pathsep + env.get("PATH", "")
            lib_path = ";".join([
                pz_dir,
                os.path.join(pz_dir, "natives"),
                os.path.join(pz_dir, "natives", "win64"),
                jre_bin,
            ])

            res = subprocess.run(
                [
                    java_exe,
                    f"-Djava.library.path={lib_path}",
                    "-cp", cp_str,
                    "PzoptProbe",
                    "pzopt.Config",
                    "defaultOf",
                    "static",
                    keys_path,
                ],
                cwd=pz_dir,
                env=env,
                capture_output=True,
                text=True,
                timeout=12,
                creationflags=CREATE_NO_WINDOW,
            )
            defaults = {}
            for ln in (res.stdout or "").splitlines():
                if ln.startswith("OK|"):
                    parts = ln.split("|", 2)
                    if len(parts) == 3:
                        k, v = parts[1], parts[2]
                        defaults[k] = None if v in ("null", "") else v
            return defaults if defaults else None
    except Exception:
        return None


def filter_pzopt_settings_for_build(pz_dir, settings):
    """Автоматически убирает отсутствующие в билде ключи и совпадения с дефолтом, чтобы исключить Preset: Custom."""
    cleaned = {str(k): str(v) for k, v in settings.items()}
    lua_keys = get_pzopt_lua_keys(pz_dir)
    if lua_keys:
        cleaned = {k: v for k, v in cleaned.items() if k in lua_keys}

    java_defaults = query_pzopt_java_defaults(pz_dir, list(cleaned.keys()))
    if java_defaults is not None:
        filtered = {}
        for k, v in cleaned.items():
            def_val = java_defaults.get(k)
            if def_val is None or str(v) == str(def_val):
                continue
            filtered[k] = v
        cleaned = filtered

    # Сортировка по коду символов (1:1 с Lua table.sort)
    return dict(sorted(cleaned.items(), key=lambda kv: kv[0]))


def sync_pzopt_preset_after_game(preset_id="HATELOVE_OPTIMIZATION"):
    """После закрытия игры обновляет рабочий бэкап options.ini.bak, если файл сохранён самой игрой."""
    opt_path = os.path.join(ZOMBOID_USER_DIR, "pzopt", "options.ini")
    if os.path.isfile(opt_path):
        try:
            with open(opt_path, "r", encoding="utf-8", errors="ignore") as f:
                first_line = f.readline().strip()
            if first_line.startswith("# PZ Optimization settings"):
                shutil.copy2(opt_path, opt_path + ".bak")
        except Exception:
            pass


def write_pzopt_presets_ini(specs=None, cfg=None, settings=None, preset_id=None):
    """Создаёт или обновляет секцию [HATELOVE_OPTIMIZATION] в Zomboid\Lua\pzopt-presets.ini (1:1 без дефолтов)."""
    # pzopt_presets_sync_v4_autofilt
    lua_dir = os.path.join(ZOMBOID_USER_DIR, "Lua")
    os.makedirs(lua_dir, exist_ok=True)
    targets = [os.path.join(lua_dir, "pzopt-presets.ini")]
    alt_presets = os.path.join(ZOMBOID_USER_DIR, "pzopt", "presets.ini")
    if os.path.exists(alt_presets):
        targets.append(alt_presets)

    if settings is None or preset_id is None:
        preset_id, raw_settings, _ = build_pzopt_preset_dict(specs, cfg)
        settings = filter_pzopt_settings_for_build((cfg or {}).get("pz_dir", ""), raw_settings)

    sec_lines = [f"[{preset_id}]"] + [f"{k}={settings[k]}" for k in sorted(settings)]
    new_section_text = "\n".join(sec_lines) + "\n"

    for presets_path in targets:
        if os.path.exists(presets_path):
            with open(presets_path, "r", encoding="utf-8", errors="ignore") as f:
                existing = f.read()
            cleaned = re.sub(
                rf"(?ms)^\[{re.escape(preset_id)}\][ \t]*\r?\n.*?(?=^\[|\Z)",
                "",
                existing,
            ).strip()
            final_text = (new_section_text.strip() + ("\n\n" + cleaned if cleaned else "")) + "\n"
        else:
            final_text = new_section_text

        with open(presets_path, "w", encoding="utf-8") as f:
            f.write(final_text)
    return preset_id


PZOPT_USER_FREEDOM_KEYS = {
    "enhancementsEnabled", "catImageEnabled",
    "upscaler", "upscalerQuality", "upscalerScalePct", "fsrSharpnessPct", "upscalerObjectMv",
    "fogPass", "fogScalePct", "weatherFxScalePct", "windSpriteSway",
    "chunkGridWidth", "chunkGridFollowView",
    "presentPacing", "frameClockSmooth", "vrr", "vrrCap", "vblankLock", "borderlessFullscreen",
    "uiAnimate", "uiHoverHz", "uiRetainedMods",
    "simRateHz", "simInterp", "simSlice", "simLockFps", "luaTickHz",
    "soundTickHz", "audioLimiter", "audioLimiterCeilingDb", "audioLimiterStereoFold",
    "zombieLodMin3d", "zombieRateFloor", "zombieRateFloorHz", "zombieSimLodTiles",
    "perPixelLighting", "voxelLighting", "torchShadows", "waterReflections",
    "gameThreadProfileHz",
}

PZOPT_USER_FREEDOM_PREFIXES = (
    "overlay", "hdr", "colorGrading", "darknessFloor", "memoryTint",
    "pixelLight", "ppl", "voxelLight", "torchSource",
    "sunShadow", "moonShadow", "cloud", "entityShadow", "ambientOcclusion",
    "aoStrength", "aoRadius", "aoScale",
    "godRays", "reflection", "ripples", "carGlass", "carOccupant", "mirrors",
    "bloodWet", "foliageSway", "ground", "glint", "grassBlade", "relief",
    "occluded", "ragdollMelee", "ragdollForce", "ragdollShove", "ragdollLimbs",
    "ragdollDrag", "ragdollPile", "ragdollSolid", "ragdollJoints", "ragdollMuscles",
    "ragdollSettle", "ragdollStairs", "glassShatter", "sound3d", "spriteFilter",
    "dlss", "dynRes", "frameQueue", "farLod", "lod",
)


def _is_pzopt_user_freedom_key(key):
    return (key in PZOPT_USER_FREEDOM_KEYS) or key.startswith(PZOPT_USER_FREEDOM_PREFIXES)


def _read_pzopt_ini_dict(ini_path):
    data = {}
    if not os.path.isfile(ini_path):
        return data
    try:
        with open(ini_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#") or s.startswith("!") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                k = k.strip()
                if k:
                    data[k] = v.strip()
    except Exception:
        pass
    return data


def apply_pzopt_recommended_preset(specs=None, cfg=None, force_reset=False):
    """Синхронизирует pzopt/options.ini и [HATELOVE_OPTIMIZATION] в pzopt-presets.ini 1:1 (без сброса в Custom)."""
    pzopt_user_dir = os.path.join(ZOMBOID_USER_DIR, "pzopt")
    os.makedirs(pzopt_user_dir, exist_ok=True)

    pz_dir = (cfg or {}).get("pz_dir", "")
    preset_id, raw_settings, profile_label = build_pzopt_preset_dict(specs, cfg)
    ensure_pzopt_mod_enabled_in_default_txt(pz_dir)

    opt_path = os.path.join(pzopt_user_dir, "options.ini")
    opt_exists = os.path.isfile(opt_path)
    if opt_exists and not os.path.isfile(opt_path + ".bak"):
        try:
            shutil.copy2(opt_path, opt_path + ".bak")
        except Exception:
            pass

    existing = _read_pzopt_ini_dict(opt_path) if opt_exists else {}
    if force_reset or not opt_exists or len(existing) > 100:
        final_settings = filter_pzopt_settings_for_build(pz_dir, raw_settings)
        header_tag = preset_id
        mode_note = f"1:1 filtered, {len(final_settings)} non-default keys"
        ret_note = f"{len(final_settings)} ключей без дефолтов"
    else:
        final_settings = dict(existing)
        managed_keys = {
            "chunkGridWidth", "chunkGridFollowView",
            "windSpriteSway", "vblankLock", "presentPacing",
            "enhancementsEnabled", "upscaler", "upscalerQuality",
            "dynRes", "dynResMinPct", "upscalerObjectMv", "dlssWaterCurrent",
            "perPixelLighting", "voxelLighting", "torchShadows", "sunShadows",
            "ambientOcclusion", "godRays", "waterReflections",
            "frameThreads", "soundTickHz", "audioLimiter",
            "bakeFrameBudget", "bakeBudget", "lightingBudget",
            "treeBakeMaxChunksPerSec", "luaTickHz", "renderChunkTopUp",
            "zombieLodMin3d", "zombieSimLodTiles", "zombieRateFloor",
            "zombieRateFloorHz", "weatherFxScalePct", "uiHoverHz", "loops",
        }
        for mk in managed_keys:
            if mk not in raw_settings:
                final_settings.pop(mk, None)
        for k, v in raw_settings.items():
            if _is_pzopt_user_freedom_key(k) and k not in managed_keys:
                continue
            final_settings[k] = v
        # Фильтруем итоговый словарь один раз (убираем дефолты и лишние ключи из existing)
        final_settings = filter_pzopt_settings_for_build(pz_dir, final_settings)
        header_tag = preset_id
        mode_note = f"1:1 synced Smart Merge, {len(final_settings)} keys"
        ret_note = f"Smart Merge 1:1: {len(final_settings)} ключей, личные настройки игрока сохранены"

    # Пишем эталон в pzopt-presets.ini строго из final_settings — оба файла совпадают 1:1
    write_pzopt_presets_ini(specs, cfg, settings=final_settings, preset_id=preset_id)

    opt_entries = dict(final_settings)
    if opt_entries.get("chunkGridWidth") in ("7", "9"):
        opt_entries["lowEndGridConverted"] = "true"

    lines = [
        f"# Preset: {header_tag}",
        f"# Auto-configured by HATElove_optimizator ({mode_note})",
    ] + [f"{k}={opt_entries[k]}" for k in sorted(opt_entries)]

    with open(opt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    game_fps = parse_synced_game_fps(cfg)
    fc_path = os.path.join(pzopt_user_dir, "framecap.ini")
    with open(fc_path, "w", encoding="utf-8") as f:
        menu_idx = parse_menu_framerate_index(cfg)
        f.write(f"# Preset: {preset_id}\nmenuFramerateIndex={menu_idx}\ngameFps={game_fps}\n")

    return f"{profile_label} ({ret_note})"

def install_pz_optimization(pz_dir, specs=None, cfg=None, stage_cb=None, release_tag="", prefer_github=True, asset_updated=""):
    def _emit(txt):
        if callable(stage_cb):
            try:
                stage_cb(txt)
            except Exception:
                pass

    def _skip_helper_script(rel_path):
        return os.path.basename(rel_path.replace("\\", "/")).lower().endswith(
            (".cmd", ".bat", ".bash", ".sh", ".ps1")
        )

    if not pz_dir or not os.path.exists(os.path.join(pz_dir, "ProjectZomboid64.json")):
        return False, "Сначала укажите правильную папку с Project Zomboid на главном экране."

    _emit("Этап 1/4: Проверка ревизии projectzomboid.jar...")
    rev = get_pz_jar_revision(pz_dir)
    if not rev:
        return False, "Не удалось определить ревизию projectzomboid.jar."

    json_path = os.path.join(pz_dir, "ProjectZomboid64.json")
    bak_path = json_path + ".bak"
    if not os.path.exists(bak_path):
        shutil.copy2(json_path, bak_path)

    _emit(f"Этап 2/4: Поиск PZ_Optimization (ревизия {rev})...")
    ws_dir = None if prefer_github else find_pzopt_workshop_dir(pz_dir, target_rev=rev)
    installed_files = []
    source_label = ""
    tmp_zip = None

    try:
        if ws_dir:
            _emit("Этап 3/4: Копирование файлов PZ_Optimization из Steam Workshop...")
            source_label = f"Steam Workshop (ревизия {rev})"
            for r_dir, _, files in os.walk(ws_dir):
                for fn in files:
                    src = os.path.join(r_dir, fn)
                    rel = os.path.relpath(src, ws_dir).replace("\\", "/")
                    if _skip_helper_script(rel):
                        continue
                    installed_files.append(rel)
            installed_files.sort(key=lambda x: (0 if x.startswith("pzopt/") else 1, x))
            # Удаляем старые классы только когда новый источник уже готов (не трогая конфиги в Zomboid\pzopt)
            remove_pz_optimization(pz_dir, silent=True, keep_user_data=True)
            for rel in installed_files:
                dst = os.path.join(pz_dir, rel.replace("/", os.sep))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(os.path.join(ws_dir, rel.replace("/", os.sep)), dst)
        else:
            fd, tmp_zip = tempfile.mkstemp(prefix="pzopt_", suffix=".zip")
            os.close(fd)
            dl_meta = {}
            if not download_pzopt_release_zip(rev, tmp_zip, stage_cb=stage_cb, meta_out=dl_meta):
                return False, (
                    f"Не найден релиз PZ_Optimization на GitHub для ревизии игры {rev}.\n\n"
                    "Проверьте обновления Project Zomboid в Steam или дождитесь выхода сборки на github.com/xD3I/PZ_Optimization/releases."
                )
            if not release_tag and dl_meta.get("tag"):
                release_tag = dl_meta["tag"]
            if not asset_updated and dl_meta.get("asset_updated"):
                asset_updated = dl_meta["asset_updated"]
            _emit("Этап 3/4: Проверка и распаковка архива классов в папку игры...")
            source_label = f"GitHub Release (ревизия {rev})"
            with zipfile.ZipFile(tmp_zip, "r") as zf:
                entries = [
                    e for e in zf.namelist()
                    if not e.endswith("/") and not _skip_helper_script(e)
                ]
                if not entries:
                    return False, "Скачанный архив PZ_Optimization пуст — текущая версия сохранена."
                entries.sort(key=lambda x: (0 if x.startswith("pzopt/") else 1, x))
                # Старые классы чистим только после успешной загрузки и валидации ZIP
                remove_pz_optimization(pz_dir, silent=True, keep_user_data=True)
                for rel in entries:
                    dst = os.path.join(pz_dir, rel.replace("/", os.sep))
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    with zf.open(rel) as z_in, open(dst, "wb") as f_out:
                        shutil.copyfileobj(z_in, f_out)
                    installed_files.append(rel)

        _emit("Этап 4/4: Запись агента и пресета HATELOVE_OPTIMIZATION...")
        manifest_path = os.path.join(pz_dir, "pzopt-installed.txt")
        with open(manifest_path, "w", encoding="utf-8") as mf:
            mf.write("# installed by HATElove_optimizator\n")
            mf.write(f"# revision={rev}\n")
            if release_tag:
                mf.write(f"# release_tag={release_tag}\n")
            if asset_updated:
                mf.write(f"# asset_updated={asset_updated}\n")
            for rel in installed_files:
                mf.write(f"{rel} -\n")

        ensure_pzopt_agent_first(pz_dir, enable=True)
        pzopt_preset_lbl = apply_pzopt_recommended_preset(specs, cfg, force_reset=False)
    except Exception as e:
        return False, f"Ошибка установки PZ_Optimization (убедитесь, что игра закрыта):\n{e}"
    finally:
        if tmp_zip and os.path.exists(tmp_zip):
            try:
                os.remove(tmp_zip)
            except Exception:
                pass

    raw_cap = str((cfg or {}).get("fps_cap", "90"))
    menu_lbl = "Без лимита" if raw_cap == "uncapped" else f"{raw_cap} FPS"
    return True, (
        f"PZ_Optimization успешно установлен!\n\n"
        f"• Источник: {source_label}\n"
        f"• Скопировано файлов: {len(installed_files)}\n"
        f"• Агент {PZOPT_AGENT_ARG} добавлен первым в ProjectZomboid64.json\n"
        f"• Пресет конфига: {pzopt_preset_lbl}\n"
        f"• Лимит меню: равен игровому ({menu_lbl}, framecap.ini)\n\n"
        "В главном меню игры появится пункт «PZ OPTIMIZATION». Если запускаете игру через Steam-параметры оптимизатора, поддержка jre64\\bin подхватится автоматически."
    )


def remove_pz_optimization(pz_dir, silent=False, keep_user_data=False):
    if not pz_dir or not os.path.exists(pz_dir):
        return False, "Папка игры не указана."

    ensure_pzopt_agent_first(pz_dir, enable=False)

    targets = set()
    for list_name in ("pzopt-installed.txt", "pzopt-files.txt"):
        lp = os.path.join(pz_dir, list_name)
        if os.path.exists(lp):
            try:
                with open(lp, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#"):
                            targets.add(line.split(" ")[0])
            except Exception:
                pass

    for extra in ("Uninstall-PZ-Optimization.cmd", "uninstall-pz-optimization.bash", "pzopt-launch.cmd", "pzopt-installed.txt", "pzopt-files.txt"):
        if os.path.exists(os.path.join(pz_dir, extra)):
            targets.add(extra)

    removed = 0
    for rel in sorted(targets, key=lambda x: (1 if x.startswith("pzopt/") else 0, x)):
        fp = os.path.join(pz_dir, rel.replace("/", os.sep))
        if os.path.isfile(fp):
            try:
                os.remove(fp)
                removed += 1
            except Exception:
                pass

    pzopt_dir = os.path.join(pz_dir, "pzopt")
    if os.path.isdir(pzopt_dir):
        shutil.rmtree(pzopt_dir, ignore_errors=True)

    for top in ("zombie", "org", "se", "fmod", "media", "natives"):
        t_dir = os.path.join(pz_dir, top)
        if os.path.isdir(t_dir):
            for r_dir, dirs, files in os.walk(t_dir, topdown=False):
                if not dirs and not files:
                    try:
                        os.rmdir(r_dir)
                    except Exception:
                        pass

    if not keep_user_data:
        # Полная зачистка пользовательских конфигов, кэша и пресетов PZ_Optimization
        user_pzopt_dir = os.path.join(ZOMBOID_USER_DIR, "pzopt")
        if os.path.isdir(user_pzopt_dir):
            shutil.rmtree(user_pzopt_dir, ignore_errors=True)

        remove_hatelove_section_from_presets_ini()

    if not silent and removed == 0:
        return True, "Файлы PZ_Optimization не найдены, конфиги, кэш и пресеты полностью очищены."
    return True, f"PZ_Optimization удалён (очищено файлов: {removed}), конфиги, кэш и пресеты зачищены. Оригинальный projectzomboid.jar не затрагивался."


def get_pzopt_status_text(pz_dir):
    if not pz_dir or not os.path.exists(pz_dir):
        return "Папка игры не выбрана."
    rev = get_pz_jar_revision(pz_dir) or "неизвестна"
    agent_jar = os.path.exists(os.path.join(pz_dir, "pzopt", "agent", "pzopt-agent.jar"))
    in_json = False
    json_path = os.path.join(pz_dir, "ProjectZomboid64.json")
    if os.path.exists(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                in_json = PZOPT_AGENT_ARG in json.load(f).get("vmArgs", [])
        except Exception:
            pass
    preset_line = "не задан (стандарт)"
    opt_ini = os.path.join(ZOMBOID_USER_DIR, "pzopt", "options.ini")
    if os.path.exists(opt_ini):
        try:
            with open(opt_ini, "r", encoding="utf-8", errors="ignore") as f:
                first = f.readline().strip()
                if first.startswith("# Preset:"):
                    preset_line = first.split(":", 1)[1].strip()
        except Exception:
            pass
    agent_log = os.path.join(ZOMBOID_USER_DIR, "pzopt", "agent.log")
    last_line = "нет записей"
    if os.path.exists(agent_log):
        try:
            with open(agent_log, "r", encoding="utf-8", errors="ignore") as f:
                lines = [l.strip() for l in f.read().splitlines() if l.strip()]
                if lines:
                    last_line = lines[-1]
        except Exception:
            pass
    return (
        f"Ревизия игры (jar): {rev}\n"
        f"Файл pzopt-agent.jar: {'найден' if agent_jar else 'отсутствует'}\n"
        f"Аргумент в ProjectZomboid64.json: {'прописан' if in_json else 'отсутствует'}\n"
        f"Пресет конфига: {preset_line}\n\n"
        f"Последняя запись agent.log:\n{last_line}"
    )

ZOMBIEBUDDY_GITHUB_REPO = "zed-0xff/ZombieBuddy"


def is_zombiebuddy_present(pz_dir):
    if not pz_dir:
        return False
    jar_ok = os.path.exists(os.path.join(pz_dir, "ZombieBuddy.jar"))
    dll_ok = os.path.exists(os.path.join(pz_dir, "zbNative.dll"))
    if jar_ok and dll_ok:
        return True
    json_path = os.path.join(pz_dir, "ProjectZomboid64.json")
    if os.path.exists(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                if "-agentlib:zbNative" in json.load(f).get("vmArgs", []) and (jar_ok or dll_ok):
                    return True
        except Exception:
            pass
    return False


def _parse_iso_utc_ts(iso_str):
    if not iso_str:
        return 0
    from datetime import datetime, timezone
    s = str(iso_str).strip()
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        return int(datetime.fromisoformat(s).timestamp())
    except Exception:
        try:
            dt = datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")
            return int(dt.replace(tzinfo=timezone.utc).timestamp())
        except Exception:
            return 0


def _read_pzopt_build_info_dict(txt):
    out = {}
    for line in (txt or "").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if k in ("revision", "version", "commit", "release") and v:
                out[k] = v
            elif k == "built" and v.isdigit():
                out["built"] = int(v)
    return out


def _get_pzopt_workshop_meta(pz_dir, rev):
    ws_dir = find_pzopt_workshop_dir(pz_dir, target_rev=rev)
    if not ws_dir:
        return None, {}
    info_p = os.path.join(ws_dir, "pzopt", "build-info.properties")
    if not os.path.isfile(info_p):
        return ws_dir, {}
    try:
        with open(info_p, "r", encoding="utf-8", errors="ignore") as f:
            return ws_dir, _read_pzopt_build_info_dict(f.read())
    except Exception:
        return ws_dir, {}


def _fetch_pzopt_github_latest(rev, timeout=15):
    """Ищет самый свежий ассет pzopt-{rev}-classes.zip на GitHub по updated_at (ловит перезаливки в тот же тег)."""
    req = urllib.request.Request(
        "https://api.github.com/repos/xD3I/PZ_Optimization/releases?per_page=15",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "HATElove-Optimizator"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        releases = json.loads(resp.read().decode("utf-8"))

    target_name = f"pzopt-{rev}-classes.zip"
    best = None
    for rel in releases:
        if rel.get("draft"):
            continue
        tag = rel.get("tag_name") or rel.get("name") or ""
        pub_ts = _parse_iso_utc_ts(rel.get("published_at", ""))
        for asset in rel.get("assets", []):
            if asset.get("name") == target_name:
                upd_iso = asset.get("updated_at") or rel.get("published_at") or ""
                upd_ts = _parse_iso_utc_ts(upd_iso) or pub_ts
                cand = {
                    "tag": tag or "latest",
                    "asset_updated": upd_iso,
                    "asset_ts": upd_ts,
                    "size": int(asset.get("size") or 0),
                }
                if best is None or cand["asset_ts"] > best["asset_ts"]:
                    best = cand
    return best


def _get_installed_pzopt_meta(pz_dir):
    meta = {
        "revision": "", "release_tag": "", "version": "",
        "commit": "", "release": "", "built": 0, "asset_updated": "",
    }
    manifest_p = os.path.join(pz_dir, "pzopt-installed.txt")
    if os.path.exists(manifest_p):
        try:
            with open(manifest_p, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    s = line.strip()
                    if s.startswith("# revision="):
                        meta["revision"] = s.split("=", 1)[1].strip()
                    elif s.startswith("# release_tag="):
                        meta["release_tag"] = s.split("=", 1)[1].strip()
                    elif s.startswith("# asset_updated="):
                        meta["asset_updated"] = s.split("=", 1)[1].strip()
        except Exception:
            pass

    def _merge(txt):
        for k, v in _read_pzopt_build_info_dict(txt).items():
            meta[k] = v

    info_p = os.path.join(pz_dir, "pzopt", "build-info.properties")
    if os.path.exists(info_p):
        try:
            with open(info_p, "r", encoding="utf-8", errors="ignore") as f:
                _merge(f.read())
        except Exception:
            pass

    agent_jar = os.path.join(pz_dir, "pzopt", "agent", "pzopt-agent.jar")
    if os.path.exists(agent_jar):
        try:
            with zipfile.ZipFile(agent_jar, "r") as zf:
                for name in zf.namelist():
                    if name.endswith("build-info.properties"):
                        _merge(zf.read(name).decode("utf-8", errors="ignore"))
                        break
        except Exception:
            pass
    return meta


def _is_pzopt_github_newer(meta, gh_tag="", gh_asset_updated="", gh_asset_ts=0):
    """Сравнивает установленный PZ_Optimization с GitHub-релизом по дате ассета, тегу и коммиту."""
    if not gh_tag and not gh_asset_updated and not gh_asset_ts:
        return False

    inst_asset_upd = str((meta or {}).get("asset_updated", "") or "").strip()
    inst_tag = str((meta or {}).get("release_tag", "") or "").strip()
    inst_commit = str((meta or {}).get("commit", "") or "").strip().lower()
    inst_built = int((meta or {}).get("built", 0) or 0)
    gh_tag_s = str(gh_tag or "").strip()
    gh_upd_s = str(gh_asset_updated or "").strip()
    gh_ts_i = int(gh_asset_ts or 0)

    # 1. Точное совпадение даты загруженного ассета GitHub
    if inst_asset_upd and gh_upd_s:
        return inst_asset_upd != gh_upd_s

    # 2. Точное совпадение тега релиза
    if inst_tag and gh_tag_s and inst_tag == gh_tag_s:
        return False

    # 3. Коммит из build-info.properties совпадает с хвостом тега GitHub (например, ...-b14d4982)
    if inst_commit and len(inst_commit) >= 6 and gh_tag_s:
        low_tag = gh_tag_s.lower()
        if low_tag.endswith(inst_commit) or f"-{inst_commit}" in low_tag:
            return False
        if re.search(r"-[0-9a-f]{7,10}$", low_tag):
            return True

    # 4. Разные теги, если сохранённый тег есть
    if inst_tag and gh_tag_s and inst_tag != gh_tag_s:
        return True

    # 5. Запасной вариант по времени (только если ни дата ассета, ни тег, ни коммит не определены)
    if inst_built > 0 and gh_ts_i > inst_built + 1800:
        return True
    return False


def check_pzopt_update(pz_dir, specs=None, cfg=None, stage_cb=None):
    def _emit(txt):
        if callable(stage_cb):
            try:
                stage_cb(txt)
            except Exception:
                pass

    if not pz_dir or not os.path.exists(os.path.join(pz_dir, "ProjectZomboid64.json")):
        return False, "Сначала укажите папку с Project Zomboid."

    _emit("Проверка ревизии игры...")
    rev = get_pz_jar_revision(pz_dir)
    if not rev:
        return False, "Не удалось определить ревизию projectzomboid.jar."

    is_curr = is_pzopt_installed_current(pz_dir)
    meta = _get_installed_pzopt_meta(pz_dir) if is_curr else {}
    inst_built = int(meta.get("built", 0) or 0)
    inst_commit = meta.get("commit", "").strip()
    inst_tag = meta.get("release_tag", "").strip()
    inst_asset_upd = meta.get("asset_updated", "").strip()

    ws_dir, ws_meta = _get_pzopt_workshop_meta(pz_dir, rev)
    ws_built = int(ws_meta.get("built", 0) or 0)
    ws_commit = ws_meta.get("commit", "").strip()

    _emit("Проверка обновлений PZ_Optimization (GitHub + Steam Workshop)...")
    gh = None
    gh_err = None
    try:
        gh = _fetch_pzopt_github_latest(rev, timeout=20)
    except Exception as exc:
        gh_err = exc

    ws_newer = bool(
        ws_dir and is_curr and (
            (ws_built > inst_built)
            or (ws_commit and inst_commit and ws_commit != inst_commit and ws_built >= inst_built)
        )
    )
    gh_newer = bool(
        gh and is_curr and _is_pzopt_github_newer(
            meta,
            gh_tag=gh.get("tag", ""),
            gh_asset_updated=gh.get("asset_updated", ""),
            gh_asset_ts=gh.get("asset_ts", 0),
        )
    )

    if is_curr and not ws_newer and not gh_newer:
        if not gh and not ws_dir and gh_err is not None:
            return False, f"GitHub недоступен ({gh_err}). Проверьте интернет или VPN и повторите позже."
        ver_str = inst_commit or inst_tag or (f"r{meta['release']}" if meta.get("release") else rev[:7])
        return True, f"PZ_Optimization уже обновлён до актуальной версии ({ver_str}, ревизия {rev}).\n\nСкачивание не требуется."

    # Выбираем строго более свежий источник (GitHub или Workshop)
    use_github = False
    if gh and (not ws_dir or int(gh.get("asset_ts", 0) or 0) > ws_built + 180):
        use_github = True
    elif not ws_dir and not gh:
        if gh_err is not None:
            return False, f"GitHub недоступен ({gh_err}). Проверьте интернет, системную дату или VPN и повторите позже."
        return False, f"Для вашей ревизии игры ({rev}) пока нет релиза PZ_Optimization на GitHub."

    if use_github:
        _emit(f"Найдена свежая сборка на GitHub ({gh['tag']}) — скачивание...")
        return install_pz_optimization(
            pz_dir, specs=specs, cfg=cfg, stage_cb=stage_cb,
            release_tag=gh["tag"], prefer_github=True, asset_updated=gh.get("asset_updated", ""),
        )
    _emit(f"Найдена свежая сборка в Steam Workshop ({ws_commit or 'new'}) — установка...")
    return install_pz_optimization(pz_dir, specs=specs, cfg=cfg, stage_cb=stage_cb, prefer_github=False)


def _resolve_zombiebuddy_github_repo(stage_cb=None):
    if ZOMBIEBUDDY_GITHUB_REPO:
        return ZOMBIEBUDDY_GITHUB_REPO
    if callable(stage_cb):
        stage_cb("Поиск репозитория ZombieBuddy на GitHub...")
    req = urllib.request.Request(
        "https://api.github.com/search/repositories?q=ZombieBuddy+in:name&sort=stars&order=desc&per_page=5",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "HATElove-Optimizator"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        items = json.loads(resp.read().decode("utf-8")).get("items", [])
    for it in items:
        full = it.get("full_name", "")
        if "zombiebuddy" in full.lower():
            return full
    return ""


def download_zombiebuddy_from_github(dest_dir, stage_cb=None):
    def _emit(txt):
        if callable(stage_cb):
            try:
                stage_cb(txt)
            except Exception:
                pass

    repo = _resolve_zombiebuddy_github_repo(stage_cb=_emit)
    if not repo:
        return False, None, None, "Репозиторий ZombieBuddy не найден на GitHub."

    _emit(f"Запрос релизов {repo} с GitHub...")
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/releases?per_page=10",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "HATElove-Optimizator"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        releases = json.loads(resp.read().decode("utf-8"))

    jar_out, dll_out = None, None
    for rel in releases:
        assets = rel.get("assets", [])
        tag = rel.get("tag_name") or "latest"
        for a in assets:
            name = (a.get("name") or "").lower()
            url = a.get("browser_download_url")
            if not url:
                continue
            if name == "zombiebuddy.jar":
                _emit(f"Скачивание ZombieBuddy.jar ({tag})...")
                jar_out = os.path.join(dest_dir, "ZombieBuddy.jar")
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "HATElove-Optimizator"}), timeout=25) as r_in, open(jar_out, "wb") as f_out:
                    shutil.copyfileobj(r_in, f_out)
            elif name == "zbnative.dll":
                _emit(f"Скачивание zbNative.dll ({tag})...")
                dll_out = os.path.join(dest_dir, "zbNative.dll")
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "HATElove-Optimizator"}), timeout=25) as r_in, open(dll_out, "wb") as f_out:
                    shutil.copyfileobj(r_in, f_out)
        if jar_out and dll_out:
            return True, jar_out, dll_out, f"GitHub ({repo} {tag})"

        for a in assets:
            name = (a.get("name") or "").lower()
            url = a.get("browser_download_url")
            if url and name.endswith(".zip"):
                _emit(f"Скачивание архива {a.get('name')} ({tag})...")
                zp = os.path.join(dest_dir, "zb_rel.zip")
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "HATElove-Optimizator"}), timeout=25) as r_in, open(zp, "wb") as f_out:
                    shutil.copyfileobj(r_in, f_out)
                with zipfile.ZipFile(zp, "r") as zf:
                    for member in zf.namelist():
                        base = os.path.basename(member).lower()
                        if base == "zombiebuddy.jar":
                            jar_out = os.path.join(dest_dir, "ZombieBuddy.jar")
                            with zf.open(member) as z_in, open(jar_out, "wb") as f_out:
                                shutil.copyfileobj(z_in, f_out)
                        elif base == "zbnative.dll":
                            dll_out = os.path.join(dest_dir, "zbNative.dll")
                            with zf.open(member) as z_in, open(dll_out, "wb") as f_out:
                                shutil.copyfileobj(z_in, f_out)
                if jar_out and dll_out:
                    return True, jar_out, dll_out, f"GitHub ({repo} {tag})"

    return False, None, None, f"В релизах {repo} не найдены ZombieBuddy.jar и zbNative.dll."


def find_zombiebuddy_files(pz_dir):
    """Ищет ZombieBuddy.jar и zbNative.dll в папке Мастерской Steam (ID 3619862853)."""
    roots = []
    if pz_dir:
        steamapps = os.path.dirname(os.path.dirname(os.path.normpath(pz_dir)))
        roots.append(os.path.join(steamapps, "workshop", "content", "108600", "3619862853"))

    for root_key, sub_key, val_name in (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
    ):
        try:
            with winreg.OpenKey(root_key, sub_key) as k:
                s_root = os.path.normpath(str(winreg.QueryValueEx(k, val_name)[0]))
                roots.append(os.path.join(s_root, "steamapps", "workshop", "content", "108600", "3619862853"))
                vdf = os.path.join(s_root, "steamapps", "libraryfolders.vdf")
                if os.path.exists(vdf):
                    with open(vdf, "r", encoding="utf-8", errors="ignore") as f:
                        for m in re.findall(r'"path"\s+"([^"]+)"', f.read()):
                            lib = os.path.normpath(m.replace("\\\\", "\\"))
                            roots.append(os.path.join(lib, "steamapps", "workshop", "content", "108600", "3619862853"))
        except Exception:
            pass

    seen = set()
    for base in roots:
        if not base or base in seen or not os.path.exists(base):
            continue
        seen.add(base)
        jar_p, dll_p = None, None
        for r, _, files in os.walk(base):
            for fname in files:
                low = fname.lower()
                if low == "zombiebuddy.jar":
                    jar_p = os.path.join(r, fname)
                elif low == "zbnative.dll":
                    dll_p = os.path.join(r, fname)
        if jar_p and dll_p:
            return jar_p, dll_p
    return None, None


def install_zombiebuddy(pz_dir, stage_cb=None, prefer_github=False):
    def _emit(txt):
        if callable(stage_cb):
            try:
                stage_cb(txt)
            except Exception:
                pass

    if not pz_dir or not os.path.exists(os.path.join(pz_dir, "ProjectZomboid64.json")):
        return False, "Сначала укажите правильную папку с Project Zomboid на главном экране."

    tmp_dir = None
    source_label = "Steam Workshop (3619862853)"
    jar_src, dll_src = (None, None)

    try:
        if not prefer_github:
            _emit("Поиск ZombieBuddy в Steam Workshop (3619862853)...")
            jar_src, dll_src = find_zombiebuddy_files(pz_dir)

        if not jar_src or not dll_src:
            tmp_dir = tempfile.mkdtemp(prefix="zb_gh_")
            try:
                ok_gh, gh_jar, gh_dll, gh_src = download_zombiebuddy_from_github(tmp_dir, stage_cb=_emit)
                if ok_gh and gh_jar and gh_dll:
                    jar_src, dll_src, source_label = gh_jar, gh_dll, gh_src
                else:
                    if prefer_github:
                        jar_src, dll_src = find_zombiebuddy_files(pz_dir)
                    if not jar_src or not dll_src:
                        return False, (
                            f"Не удалось скачать ZombieBuddy с GitHub ({gh_src}).\n\n"
                            "Подпишитесь на мод ZombieBuddy (ID 3619862853) в Steam Workshop, дождитесь загрузки и повторите."
                        )
            except Exception as exc:
                if prefer_github:
                    jar_src, dll_src = find_zombiebuddy_files(pz_dir)
                if not jar_src or not dll_src:
                    return False, (
                        f"Файлы ZombieBuddy не найдены в Workshop, а GitHub недоступен ({exc}).\n\n"
                        "Подпишитесь на мод ZombieBuddy (ID 3619862853) в Steam Workshop и повторите."
                    )

        _emit("Копирование ZombieBuddy.jar и zbNative.dll в папку игры...")
        shutil.copy2(jar_src, os.path.join(pz_dir, "ZombieBuddy.jar"))
        shutil.copy2(dll_src, os.path.join(pz_dir, "zbNative.dll"))

        _emit("Обновление ProjectZomboid64.json...")
        json_path = os.path.join(pz_dir, "ProjectZomboid64.json")
        bak_path = json_path + ".bak"
        if not os.path.exists(bak_path):
            shutil.copy2(json_path, bak_path)

        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        vm_args = data.get("vmArgs", [])
        if "-agentlib:zbNative" not in vm_args:
            vm_args.insert(0, "-agentlib:zbNative")
            data["vmArgs"] = _order_java_agents(vm_args, pz_dir)
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
    except Exception as e:
        return False, f"Ошибка установки ZombieBuddy (убедитесь, что игра закрыта): {e}"
    finally:
        if tmp_dir and os.path.exists(tmp_dir):
            shutil.rmtree(tmp_dir, ignore_errors=True)

    try:
        ver_val = _read_zombiebuddy_jar_version(os.path.join(pz_dir, "ZombieBuddy.jar"))
        with open(os.path.join(pz_dir, "zombiebuddy-version.txt"), "w", encoding="utf-8") as vf:
            vf.write(f"source={source_label}\n")
            if ver_val:
                vf.write(f"version={ver_val}\n")
            m_tag = re.search(r"GitHub\s*\([^)\s]+\s+([^)]+)\)", source_label)
            if m_tag:
                vf.write(f"tag={m_tag.group(1).strip()}\n")
    except Exception:
        pass

    return True, (
        "ZombieBuddy успешно установлен!\n\n"
        f"• Источник: {source_label}\n"
        "• ZombieBuddy.jar и zbNative.dll скопированы в папку игры\n"
        "• Флаг -agentlib:zbNative добавлен в ProjectZomboid64.json\n\n"
        "Запустите игру через Steam и включите ZombieBuddy в меню «Моды»."
    )


def _read_zombiebuddy_jar_version(jar_path):
    if not jar_path or not os.path.exists(jar_path):
        return ""
    try:
        with zipfile.ZipFile(jar_path, "r") as zf:
            if "META-INF/MANIFEST.MF" in zf.namelist():
                mf = zf.read("META-INF/MANIFEST.MF").decode("utf-8", errors="ignore")
                for key in ("Implementation-Version:", "Bundle-Version:", "Specification-Version:"):
                    for line in mf.splitlines():
                        if line.startswith(key):
                            return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return ""


def _get_installed_zombiebuddy_meta(pz_dir):
    meta = {"tag": "", "version": "", "source": ""}
    vp = os.path.join(pz_dir, "zombiebuddy-version.txt")
    if os.path.exists(vp):
        try:
            with open(vp, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if "=" in line:
                        k, v = line.split("=", 1)
                        meta[k.strip()] = v.strip()
        except Exception:
            pass
    if not meta["version"]:
        meta["version"] = _read_zombiebuddy_jar_version(os.path.join(pz_dir, "ZombieBuddy.jar"))
    return meta


def check_zombiebuddy_update(pz_dir, stage_cb=None):
    def _emit(txt):
        if callable(stage_cb):
            try:
                stage_cb(txt)
            except Exception:
                pass

    if not pz_dir or not os.path.exists(os.path.join(pz_dir, "ProjectZomboid64.json")):
        return False, "Сначала укажите правильную папку с Project Zomboid на главном экране."

    installed = is_zombiebuddy_present(pz_dir)
    meta = _get_installed_zombiebuddy_meta(pz_dir) if installed else {}

    _emit("Проверка актуальной версии ZombieBuddy на GitHub...")
    repo = ZOMBIEBUDDY_GITHUB_REPO or "zed-0xff/ZombieBuddy"
    latest_tag = ""
    has_direct_files = False
    try:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{repo}/releases?per_page=10",
            headers={"Accept": "application/vnd.github+json", "User-Agent": "HATElove-Optimizator"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            releases = json.loads(resp.read().decode("utf-8"))
        for rel in releases:
            if rel.get("draft"):
                continue
            latest_tag = rel.get("tag_name") or rel.get("name") or ""
            assets = rel.get("assets", [])
            names = [(a.get("name") or "").lower() for a in assets]
            if ("zombiebuddy.jar" in names and "zbnative.dll" in names) or any(n.endswith(".zip") for n in names):
                has_direct_files = True
            break
    except Exception:
        latest_tag = ""

    if installed:
        norm_latest = re.sub(r"^[^0-9]*", "", latest_tag).strip()
        norm_inst = re.sub(r"^[^0-9]*", "", meta.get("version") or meta.get("tag") or "").strip()
        if latest_tag and ((meta.get("tag") and meta["tag"] == latest_tag) or (norm_inst and norm_latest and norm_inst == norm_latest)):
            return True, f"ZombieBuddy уже обновлён до актуальной версии ({latest_tag}).\n\nСкачивание не требуется."

        if not has_direct_files:
            ws_jar, ws_dll = find_zombiebuddy_files(pz_dir)
            cur_jar = os.path.join(pz_dir, "ZombieBuddy.jar")
            cur_dll = os.path.join(pz_dir, "zbNative.dll")
            if ws_jar and ws_dll and os.path.exists(cur_jar) and os.path.exists(cur_dll):
                same_jar = os.path.getsize(ws_jar) == os.path.getsize(cur_jar) and int(os.path.getmtime(ws_jar)) <= int(os.path.getmtime(cur_jar))
                same_dll = os.path.getsize(ws_dll) == os.path.getsize(cur_dll) and int(os.path.getmtime(ws_dll)) <= int(os.path.getmtime(cur_dll))
                if same_jar and same_dll:
                    ver_lbl = f"v{meta['version']}" if meta.get("version") else (latest_tag or "актуальная")
                    return True, (
                        f"ZombieBuddy уже актуален ({ver_lbl}, совпадает с последней версией в Steam Workshop).\n\n"
                        "Скачивание не требуется."
                    )

    return install_zombiebuddy(pz_dir, stage_cb=stage_cb, prefer_github=has_direct_files)

# ===================== DESKTOP SHORTCUT & FULL RESTORE =====================

SHORTCUT_NAME = "HATElove Оптимизатор.lnk"


def is_process_running(proc_names):
    targets = {n.lower() for n in proc_names}
    for p in psutil.process_iter(["name"]):
        try:
            nm = (p.info["name"] or "").lower()
            if nm in targets:
                return True
        except Exception:
            pass
    return False


def get_desktop_dir():
    """Возвращает реальный путь к Рабочему столу Windows (учитывает OneDrive и перенос папки Desktop)."""
    try:
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, buf) == 0 and buf.value:
            if os.path.isdir(buf.value):
                return os.path.normpath(buf.value)
    except Exception:
        pass
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            val = os.path.expandvars(str(winreg.QueryValueEx(k, "Desktop")[0]))
            if os.path.isdir(val):
                return os.path.normpath(val)
    except Exception:
        pass
    return os.path.normpath(os.path.join(os.path.expanduser("~"), "Desktop"))


def get_default_shortcut_path():
    return os.path.join(get_desktop_dir(), SHORTCUT_NAME)


def find_existing_desktop_shortcut(cfg=None):
    candidates = []
    saved = (cfg or {}).get("desktop_shortcut_path", "").strip()
    if saved:
        candidates.append(saved)
    candidates.append(get_default_shortcut_path())
    for p in candidates:
        if p and os.path.isfile(p):
            return os.path.normpath(p)
    return ""


def create_desktop_shortcut():
    """Создаёт ярлык HATElove_optimizator на Рабочем столе нативно через Windows Shell COM (IShellLinkW)."""
    import uuid

    shortcut_path = get_default_shortcut_path()
    target = get_app_exe_path() if IS_COMPILED else os.path.abspath(sys.executable)
    args = "" if IS_COMPILED else f'"{os.path.abspath(__file__)}"'
    ico_path = os.path.join(APP_DIR, "app.ico")
    if IS_COMPILED:
        icon_path = target
    elif os.path.isfile(ico_path):
        icon_path = ico_path
    else:
        icon_path = ""

    class _GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", ctypes.c_ulong),
            ("Data2", ctypes.c_ushort),
            ("Data3", ctypes.c_ushort),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    def _guid(s):
        return _GUID.from_buffer_copy(uuid.UUID(s).bytes_le)

    def _com_call(ptr, idx, restype, *arg_specs):
        vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        fn = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *[t for t, _ in arg_specs])(vtbl[idx])
        return fn(ptr, *[v for _, v in arg_specs])

    ole32 = ctypes.windll.ole32
    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoCreateInstance.argtypes = [
        ctypes.POINTER(_GUID), ctypes.c_void_p, wintypes.DWORD,
        ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p),
    ]
    ole32.CoCreateInstance.restype = ctypes.c_long

    hr_init = ole32.CoInitializeEx(None, 0x2)
    need_uninit = hr_init in (0, 1)
    sl_ptr = ctypes.c_void_p()
    pf_ptr = ctypes.c_void_p()
    try:
        clsid_sl = _guid("{00021401-0000-0000-C000-000000000046}")
        iid_slw = _guid("{000214F9-0000-0000-C000-000000000046}")
        iid_pf = _guid("{0000010B-0000-0000-C000-000000000046}")

        hr = ole32.CoCreateInstance(ctypes.byref(clsid_sl), None, 1, ctypes.byref(iid_slw), ctypes.byref(sl_ptr))
        if hr != 0 or not sl_ptr.value:
            return False, f"CoCreateInstance error: 0x{hr & 0xFFFFFFFF:08X}"

        _com_call(sl_ptr, 20, ctypes.c_long, (wintypes.LPCWSTR, target))
        _com_call(sl_ptr, 9, ctypes.c_long, (wintypes.LPCWSTR, APP_DIR))
        _com_call(sl_ptr, 7, ctypes.c_long, (wintypes.LPCWSTR, "HATElove_optimizator для Project Zomboid"))
        if args:
            _com_call(sl_ptr, 11, ctypes.c_long, (wintypes.LPCWSTR, args))
        if icon_path:
            _com_call(sl_ptr, 17, ctypes.c_long, (wintypes.LPCWSTR, icon_path), (ctypes.c_int, 0))

        hr = _com_call(
            sl_ptr, 0, ctypes.c_long,
            (ctypes.POINTER(_GUID), ctypes.byref(iid_pf)),
            (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(pf_ptr)),
        )
        if hr != 0 or not pf_ptr.value:
            return False, f"QueryInterface(IPersistFile) error: 0x{hr & 0xFFFFFFFF:08X}"

        hr = _com_call(pf_ptr, 6, ctypes.c_long, (wintypes.LPCWSTR, shortcut_path), (wintypes.BOOL, True))
        if hr == 0 and os.path.isfile(shortcut_path):
            return True, shortcut_path
        return False, f"IPersistFile.Save error: 0x{hr & 0xFFFFFFFF:08X}"
    except Exception as e:
        return False, str(e)
    finally:
        if pf_ptr.value:
            try:
                _com_call(pf_ptr, 2, ctypes.c_ulong)
            except Exception:
                pass
        if sl_ptr.value:
            try:
                _com_call(sl_ptr, 2, ctypes.c_ulong)
            except Exception:
                pass
        if need_uninit:
            try:
                ole32.CoUninitialize()
            except Exception:
                pass


def remove_desktop_shortcut(cfg=None):
    removed = False
    for p in {
        (cfg or {}).get("desktop_shortcut_path", "").strip(),
        get_default_shortcut_path(),
    }:
        if p and os.path.isfile(p):
            try:
                os.remove(p)
                removed = True
            except Exception:
                pass
    return removed


def remove_hatelove_section_from_presets_ini(preset_id="HATELOVE_OPTIMIZATION"):
    """Удаляет ТОЛЬКО секцию [HATELOVE_OPTIMIZATION] из pzopt-presets.ini, сохраняя пользовательские пресеты."""
    lua_dir = os.path.join(ZOMBOID_USER_DIR, "Lua")
    targets = [
        os.path.join(lua_dir, "pzopt-presets.ini"),
        os.path.join(ZOMBOID_USER_DIR, "pzopt", "presets.ini"),
    ]
    changed = False
    for presets_path in targets:
        if not os.path.isfile(presets_path):
            continue
        try:
            with open(presets_path, "r", encoding="utf-8", errors="ignore") as f:
                existing = f.read()
            cleaned = re.sub(
                rf"(?ms)^\[{re.escape(preset_id)}\][ \t]*\r?\n.*?(?=^\[|\Z)",
                "",
                existing,
            ).strip()
            if cleaned != existing.strip():
                changed = True
                if cleaned:
                    with open(presets_path, "w", encoding="utf-8") as f:
                        f.write(cleaned + "\n")
                else:
                    os.remove(presets_path)
        except Exception:
            pass
    return changed


def find_steam_localconfig_files():
    roots = []
    for root_key, sub_key, val_name in (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
    ):
        try:
            with winreg.OpenKey(root_key, sub_key) as k:
                p = os.path.normpath(str(winreg.QueryValueEx(k, val_name)[0]))
                if os.path.isdir(p) and p not in roots:
                    roots.append(p)
        except Exception:
            pass
    vdfs = []
    for r in roots:
        ud = os.path.join(r, "userdata")
        if os.path.isdir(ud):
            for hit in glob.glob(os.path.join(ud, "*", "config", "localconfig.vdf")):
                if hit not in vdfs:
                    vdfs.append(hit)
    return vdfs


def has_hatelove_in_steam_launch():
    for vdf in find_steam_localconfig_files():
        try:
            with open(vdf, "r", encoding="utf-8", errors="ignore") as f:
                txt = f.read()
            if re.search(r'"LaunchOptions"\s+"[^"]*HATElove_optimizator[^"]*"', txt, flags=re.IGNORECASE):
                return True
        except Exception:
            pass
    return False


def clean_steam_launch_options():
    """Удаляет упоминание HATElove_optimizator.exe из LaunchOptions в localconfig.vdf (с бэкапом .vdf.bak)."""
    cleaned_files = []
    pat = re.compile(r'("LaunchOptions"\s+")([^"]*HATElove_optimizator[^"]*)(")', flags=re.IGNORECASE)
    for vdf in find_steam_localconfig_files():
        try:
            with open(vdf, "r", encoding="utf-8", errors="ignore") as f:
                src = f.read()
            if not pat.search(src):
                continue
            bak = vdf + ".bak"
            if not os.path.exists(bak):
                shutil.copy2(vdf, bak)

            def _repl(m):
                val = m.group(2)
                val2 = re.sub(r'\\?"[^"]*HATElove_optimizator\.exe\\?"\s*', '', val, flags=re.IGNORECASE)
                val2 = re.sub(r'%command%', '', val2, flags=re.IGNORECASE).strip()
                return f'{m.group(1)}{val2}{m.group(3)}'

            dst = pat.sub(_repl, src)
            if dst != src:
                with open(vdf, "w", encoding="utf-8") as wf:
                    wf.write(dst)
                cleaned_files.append(vdf)
        except Exception:
            pass
    return cleaned_files


def has_java_agents_in_json(pz_dir):
    """Проверяет, остались ли Java-агенты (-javaagent:pzopt/... или -agentlib:zbNative) в ProjectZomboid64.json."""
    if not pz_dir:
        return []
    json_path = os.path.join(pz_dir, "ProjectZomboid64.json")
    if not os.path.isfile(json_path):
        return []
    found = []
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            vm_args = json.load(f).get("vmArgs", [])
        for a in vm_args:
            if a == PZOPT_AGENT_ARG or "pzopt-agent" in a:
                found.append("PZ_Optimization")
            elif a == HATELOVE_AGENT_ARG or "hatelove-agent" in str(a).lower():
                found.append("HATElove_Agent")
            elif a == "-agentlib:zbNative":
                found.append("ZombieBuddy")
    except Exception:
        pass
    return found


def _read_reg_value_safe(root, subkey, val_name):
    """Читает значение из реестра: возвращает (exists, value, reg_type)."""
    try:
        with winreg.OpenKey(root, subkey) as k:
            val, rtype = winreg.QueryValueEx(k, val_name)
            return True, val, rtype
    except Exception:
        return False, None, None


def _reg_escape(s):
    return str(s).replace("\\", "\\\\").replace('"', '\\"')


def create_autotune_rollback_bundle(pz_dir, force_overwrite=False, stage_cb=None):
    """
    Сохраняет исходное состояние файлов и реестра в APP_DIR\\rollback_backup
    и создаёт автономный Откат_автонастройки.bat + restore_registry.reg.
    Повторный вызов не перезаписывает уже существующий снимок.
    """
    def _emit(txt):
        if callable(stage_cb):
            try:
                stage_cb(txt)
            except Exception:
                pass

    _emit("Этап 1/4: Проверка существующей резервной копии...")
    pz_norm = os.path.normpath(pz_dir) if pz_dir else ""
    if not pz_norm or not os.path.isdir(pz_norm):
        return False, "Папка игры не указана."

    backup_dir = os.path.join(APP_DIR, "rollback_backup")
    flag_file = os.path.join(backup_dir, "snapshot.ok")
    reg_file = os.path.join(backup_dir, "restore_registry.reg")
    bat_path = os.path.join(APP_DIR, "Откат_автонастройки.bat")

    if not force_overwrite and os.path.isfile(flag_file) and os.path.isfile(bat_path):
        _emit("Резервная копия уже существует — переходим к автонастройке...")
        return True, bat_path

    if os.path.isdir(backup_dir):
        shutil.rmtree(backup_dir, ignore_errors=True)
    os.makedirs(backup_dir, exist_ok=True)

    _emit("Этап 1/4: Копирование конфигов игры (options.ini, ProjectZomboid64.json)...")
    # 1. Резервные копии файлов игры, конфигов и config.json
    tracked_files = [
        ("options.ini", OPTIONS_PATH),
        ("ProjectZomboid64.json", os.path.join(pz_norm, "ProjectZomboid64.json")),
        ("mods_default.txt", os.path.join(ZOMBOID_USER_DIR, "mods", "default.txt")),
        ("pzopt-presets.ini", os.path.join(ZOMBOID_USER_DIR, "Lua", "pzopt-presets.ini")),
        ("viewpoint-live.properties", os.path.join(ZOMBOID_USER_DIR, "viewpoint-live.properties")),
        ("viewpoint-frame-caps.properties", os.path.join(ZOMBOID_USER_DIR, "viewpoint-frame-caps.properties")),
        ("config.json", CONFIG_PATH),
    ]

    file_restore_lines = []
    for bk_name, target_path in tracked_files:
        bk_file = os.path.join(backup_dir, bk_name)
        if os.path.isfile(target_path):
            shutil.copy2(target_path, bk_file)
            parent_dir = os.path.dirname(target_path)
            file_restore_lines.append(f'if not exist "{parent_dir}" mkdir "{parent_dir}"')
            file_restore_lines.append(f'copy /y "%BK%\\{bk_name}" "{target_path}" >nul')
        else:
            file_restore_lines.append(f'if exist "{target_path}" del /q "{target_path}" >nul 2>&1')

    _emit("Этап 2/4: Сохранение папки Zomboid\pzopt и списка модов...")
    # 2. Резервная копия папки Zomboid\pzopt
    user_pzopt_dir = os.path.join(ZOMBOID_USER_DIR, "pzopt")
    bk_user_pzopt = os.path.join(backup_dir, "user_pzopt")
    if os.path.isdir(user_pzopt_dir):
        shutil.copytree(user_pzopt_dir, bk_user_pzopt, dirs_exist_ok=True)
        pzopt_user_restore = [
            f'if exist "{user_pzopt_dir}" rmdir /s /q "{user_pzopt_dir}"',
            f'xcopy "%BK%\\user_pzopt" "{user_pzopt_dir}\\" /e /i /h /y >nul',
        ]
    else:
        pzopt_user_restore = [
            f'if exist "{user_pzopt_dir}" rmdir /s /q "{user_pzopt_dir}"',
        ]

    # 3. Фиксируем, стояли ли моды движка ДО автонастройки
    had_pzopt = is_pzopt_present(pz_norm)
    had_zb = is_zombiebuddy_present(pz_norm)
    had_hl_agent = is_hatelove_agent_present(pz_norm)

    _emit("Этап 3/4: Экспорт исходных параметров реестра Windows...")
    # 4. Формируем стандартный .reg файл (UTF-16 LE) для восстановления реестра
    pz_exe = os.path.join(pz_norm, "ProjectZomboid64.exe")
    reg_groups = [
        (r"Software\Microsoft\DirectX\UserGpuPreferences", [pz_exe, "DirectXUserGlobalSettings"]),
        (r"Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers", [pz_exe]),
        (r"System\GameConfigStore", ["GameDVR_Enabled"]),
        (r"SOFTWARE\Microsoft\Windows\CurrentVersion\GameDVR", ["AppCaptureEnabled"]),
    ]

    reg_lines = ["Windows Registry Editor Version 5.00", ""]
    for subkey, value_names in reg_groups:
        reg_lines.append(f"[HKEY_CURRENT_USER\\{subkey}]")
        for vname in value_names:
            esc_name = _reg_escape(vname)
            exists, val, rtype = _read_reg_value_safe(winreg.HKEY_CURRENT_USER, subkey, vname)
            if exists:
                if rtype == winreg.REG_DWORD:
                    reg_lines.append(f'"{esc_name}"=dword:{int(val) & 0xFFFFFFFF:08x}')
                else:
                    reg_lines.append(f'"{esc_name}"="{_reg_escape(val)}"')
            else:
                reg_lines.append(f'"{esc_name}"=-')
        reg_lines.append("")

    with open(reg_file, "w", encoding="utf-16", newline="") as rf:
        rf.write("\r\n".join(reg_lines) + "\r\n")

    _emit("Этап 4/4: Создание скрипта Откат_автонастройки.bat...")
    # 5. Минимальный и прозрачный Откат_автонастройки.bat
    bat_lines = [
        "@echo off",
        "chcp 65001 >nul",
        "setlocal EnableExtensions",
        "title Откат автонастройки HATElove_optimizator",
        'set "BK=%~dp0rollback_backup"',
        f'set "PZ_DIR={pz_norm}"',
        "",
        "echo ============================================================",
        "echo   Откат настроек до состояния перед Автонастройкой",
        f"echo   Дата резервной копии: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        "echo ============================================================",
        "echo.",
        'if not exist "%BK%\\snapshot.ok" (',
        "  echo [ОШИБКА] Папка rollback_backup не найдена рядом с этим файлом.",
        "  pause",
        "  exit /b 1",
        ")",
        "",
        "echo Перед откатом убедитесь, что Project Zomboid полностью закрыт.",
        'set /p "ANS=Введите Y для восстановления настроек или Enter для отмены: "',
        'if /I not "%ANS%"=="Y" exit /b 0',
        "",
        "echo.",
        "echo [1/3] Восстановление файлов игры и конфигов...",
    ]
    bat_lines.extend(file_restore_lines)
    bat_lines.extend(pzopt_user_restore)

    bat_lines.append("")
    bat_lines.append("echo [2/3] Очистка модов, установленных автонастройкой...")
    if not had_pzopt:
        bat_lines.extend([
            'if exist "%PZ_DIR%\\pzopt-installed.txt" (',
            '  for /f "usebackq eol=# tokens=1 delims= " %%A in ("%PZ_DIR%\\pzopt-installed.txt") do call :del_rel "%%A"',
            '  del /q "%PZ_DIR%\\pzopt-installed.txt" >nul 2>&1',
            ")",
            'if exist "%PZ_DIR%\\pzopt-files.txt" del /q "%PZ_DIR%\\pzopt-files.txt" >nul 2>&1',
            'if exist "%PZ_DIR%\\pzopt" rmdir /s /q "%PZ_DIR%\\pzopt"',
        ])
    else:
        bat_lines.append("echo   PZ_Optimization уже был установлен до автонастройки — оставлен.")

    if not had_zb:
        bat_lines.extend([
            'if exist "%PZ_DIR%\\ZombieBuddy.jar" del /q "%PZ_DIR%\\ZombieBuddy.jar" >nul 2>&1',
            'if exist "%PZ_DIR%\\zbNative.dll" del /q "%PZ_DIR%\\zbNative.dll" >nul 2>&1',
            'if exist "%PZ_DIR%\\zombiebuddy-version.txt" del /q "%PZ_DIR%\\zombiebuddy-version.txt" >nul 2>&1',
        ])
    else:
        bat_lines.append("echo   ZombieBuddy уже был установлен до автонастройки — оставлен.")

    if not had_hl_agent:
        bat_lines.append('if exist "%PZ_DIR%\\hatelove" rmdir /s /q "%PZ_DIR%\\hatelove"')
    else:
        bat_lines.append("echo   HATElove Agent уже был установлен до автонастройки — оставлен.")

    bat_lines.extend([
        "",
        "echo [3/3] Восстановление параметров реестра Windows...",
        "echo Подтвердите импорт restore_registry.reg в появившемся окне Windows.",
        'if exist "%BK%\\restore_registry.reg" start "" /wait "%BK%\\restore_registry.reg"',
        "",
        "echo.",
        "echo Готово! Настройки возвращены к состоянию до автонастройки.",
        "echo Если вы добавляли строку в Steam (Свойства -^> Параметры запуска) — очистите её вручную.",
        "echo Если менялся профиль NVIDIA — при необходимости нажмите 'Восстановить' в Панели NVIDIA.",
        "echo.",
        "pause",
        "exit /b 0",
        "",
        ":del_rel",
        "setlocal EnableDelayedExpansion",
        'set "REL=%~1"',
        'set "REL=!REL:/=\\!"',
        'if exist "%PZ_DIR%\\!REL!" del /q "%PZ_DIR%\\!REL!" >nul 2>&1',
        "endlocal",
        "goto :eof",
    ])

    with open(bat_path, "wb") as f:
        f.write(("\r\n".join(bat_lines) + "\r\n").encode("utf-8"))

    with open(flag_file, "w", encoding="utf-8") as f:
        f.write(f"created={time.strftime('%Y-%m-%d %H:%M:%S')}\npz_dir={pz_norm}\n")

    return True, bat_path

def create_run_pz_clean_bat(target_dir, pz_dir):
    """Создаёт run_pz_clean.bat, который добавляет jre64\bin в PATH и запускает игру без HATElove_optimizator."""
    os.makedirs(target_dir, exist_ok=True)
    bat_path = os.path.join(target_dir, "run_pz_clean.bat")
    pz_norm = os.path.normpath(pz_dir) if pz_dir else ""
    content = (
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        "setlocal EnableExtensions\r\n"
        f'set "PZ_DIR={pz_norm}"\r\n'
        'if not exist "%PZ_DIR%\\ProjectZomboid64.exe" set "PZ_DIR=%~dp0"\r\n'
        'if "%PZ_DIR:~-1%"=="\\" set "PZ_DIR=%PZ_DIR:~0,-1%"\r\n'
        'if not exist "%PZ_DIR%\\ProjectZomboid64.exe" (\r\n'
        '  echo [ERROR] ProjectZomboid64.exe not found in %PZ_DIR%\r\n'
        "  pause\r\n"
        "  exit /b 1\r\n"
        ")\r\n"
        'set "PATH=%PZ_DIR%\\jre64\\bin;%PATH%"\r\n'
        'cd /d "%PZ_DIR%"\r\n'
        '"%PZ_DIR%\\ProjectZomboid64.exe"\r\n'
        'set "EC=%ERRORLEVEL%"\r\n'
        'if not "%EC%"=="0" (\r\n'
        "  echo.\r\n"
        "  echo [ERROR] ProjectZomboid64.exe exited with code %EC%\r\n"
        '  echo Check logs: %USERPROFILE%\\Zomboid\\console.txt and %USERPROFILE%\\Zomboid\\pzopt\\agent.log\r\n'
        "  pause\r\n"
        ")\r\n"
        "endlocal\r\n"
    )
    with open(bat_path, "wb") as f:
        f.write(content.encode("utf-8"))
    return bat_path


def remove_reshade_files(pz_dir):
    if not pz_dir or not os.path.isdir(pz_dir):
        return []
    removed = []
    dll_p = os.path.join(pz_dir, "opengl32.dll")
    dll_bak = dll_p + ".bak"
    if os.path.isfile(dll_bak):
        try:
            shutil.copy2(dll_bak, dll_p)
            os.remove(dll_bak)
            removed.append("opengl32.dll (восстановлен из .bak)")
        except Exception:
            pass
    elif os.path.isfile(dll_p):
        try:
            os.remove(dll_p)
            removed.append("opengl32.dll")
        except Exception:
            pass
    for fn in ("ReShade.ini", "Valentin_Shader.ini"):
        fp = os.path.join(pz_dir, fn)
        if os.path.isfile(fp):
            try:
                os.remove(fp)
                removed.append(fn)
            except Exception:
                pass
    return removed


def _find_latest_backup(base_path):
    if os.path.isfile(base_path + ".bak"):
        return base_path + ".bak"
    cands = sorted(glob.glob(base_path + ".bak_*"), key=os.path.getmtime, reverse=True)
    return cands[0] if cands else None


def execute_full_restore(pz_dir, cfg, opts, stage_cb=None):
    """Выполняет выборочный откат в сток по тумблерам и возвращает текстовый отчёт."""
    def _emit(txt):
        if callable(stage_cb):
            try:
                stage_cb(txt)
            except Exception:
                pass

    report = []

    if opts.get("restore_backups"):
        _emit("1/7: Восстановление options.ini, ProjectZomboid64.json и системных твиков...")
        opt_bak = _find_latest_backup(OPTIONS_PATH)
        if opt_bak:
            shutil.copy2(opt_bak, OPTIONS_PATH)
            report.append(f"✓ Восстановлен options.ini из {os.path.basename(opt_bak)}")
        else:
            report.append("• options.ini: резервная копия не найдена (пропущено)")

        if pz_dir:
            jvm_path = os.path.join(pz_dir, "ProjectZomboid64.json")
            jvm_bak = _find_latest_backup(jvm_path)
            if jvm_bak:
                shutil.copy2(jvm_bak, jvm_path)
                report.append(f"✓ Восстановлен ProjectZomboid64.json из {os.path.basename(jvm_bak)}")
            elif os.path.isfile(jvm_path):
                try:
                    with open(jvm_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    drop_pfx = (
                        "-Xms", "-Xmx", "-XX:+UseZGC", "-XX:+UseG1GC", "-XX:+AlwaysPreTouch",
                        "-XX:MaxGCPauseMillis", "-XX:+DisableExplicitGC", "-XX:+PerfDisableSharedMem",
                        "-XX:+UseStringDeduplication", "-XX:ConcGCThreads", "-XX:ParallelGCThreads",
                        "-XX:-ZUncommit", "-XX:ReservedCodeCacheSize", "-XX:+UseCompressedOops",
                        "-XX:+TieredCompilation",
                    )
                    data["vmArgs"] = [a for a in data.get("vmArgs", []) if not a.startswith(drop_pfx)]
                    if opts.get("remove_pzopt"):
                        data["vmArgs"] = [a for a in data["vmArgs"] if a != PZOPT_AGENT_ARG]
                        data["classpath"] = [c for c in data.get("classpath", []) if c != "."]
                    if opts.get("remove_viewpoint_zb"):
                        data["vmArgs"] = [a for a in data["vmArgs"] if a != "-agentlib:zbNative"]
                    if opts.get("remove_hatelove_agent"):
                        data["vmArgs"] = [
                            a for a in data["vmArgs"]
                            if a != HATELOVE_AGENT_ARG
                            and "hatelove-agent.jar" not in str(a).lower()
                            and not str(a).startswith("-Dhatelove.")
                        ]
                    with open(jvm_path, "w", encoding="utf-8") as f:
                        json.dump(data, f, indent=4)
                    report.append("✓ Очищены добавленные JVM-флаги в ProjectZomboid64.json")
                except Exception as e:
                    report.append(f"⚠ Ошибка очистки ProjectZomboid64.json: {e}")

        if pz_dir:
            set_disable_fso(pz_dir, enable=False)
            apply_nvidia_opengl_profile(pz_dir, enable=False)
        set_disable_gamedvr(False)
        set_browsers_priority(low=False)
        try:
            ctypes.windll.winmm.timeEndPeriod(1)
        except Exception:
            pass
        report.append("✓ Системные твики (FSO, Game DVR, приоритеты, профиль NVIDIA) сброшены")

    if opts.get("remove_pzopt"):
        _emit("2/7: Удаление PZ_Optimization и конфигов мода...")
        _, msg = remove_pz_optimization(pz_dir, silent=True)
        report.append(f"✓ PZ_Optimization: {msg}")
        report.append("✓ В Lua\\pzopt-presets.ini удалена только секция [HATELOVE_OPTIMIZATION]")

    if opts.get("remove_hatelove_agent"):
        _emit("3/7: Удаление HATElove Client Agent (hatelove-agent.jar, лог и кэш)...")
        ok_hl, msg_hl = remove_hatelove_agent(pz_dir, clear_cache=True)
        report.append(f"{'✓' if ok_hl else '⚠'} HATElove Agent: {msg_hl}")

    if opts.get("remove_viewpoint_zb"):
        _emit("4/7: Восстановление Viewpoint и удаление ZombieBuddy...")
        vp_rest = restore_viewpoint_backup_files(delete_bak=True)
        ok_zb, msg_zb = remove_zombiebuddy(pz_dir)
        if vp_rest:
            report.append(f"✓ Viewpoint восстановлен из .bak: {', '.join(vp_rest)}")
        else:
            report.append("• Viewpoint: .bak файлы не найдены")
        report.append(f"{'✓' if ok_zb else '⚠'} ZombieBuddy: {msg_zb}")

    if opts.get("remove_reshade"):
        _emit("5/7: Удаление ReShade и Valentin_Shader.ini...")
        r_list = remove_reshade_files(pz_dir)
        if r_list:
            report.append(f"✓ ReShade очищен: {', '.join(r_list)}")
        else:
            report.append("• ReShade: файлы не найдены")

    if opts.get("clean_steam"):
        _emit("6/7: Очистка параметров запуска Steam (localconfig.vdf)...")
        vdfs = clean_steam_launch_options()
        if vdfs:
            report.append(f"✓ Параметры запуска Steam очищены ({len(vdfs)} файл., бэкап .vdf.bak создан)")
        else:
            report.append("• Steam LaunchOptions: упоминание HATElove_optimizator не найдено")

    if opts.get("remove_shortcut"):
        _emit("7/7: Удаление ярлыка с Рабочего стола...")
        if remove_desktop_shortcut(cfg):
            cfg["desktop_shortcut_path"] = ""
            save_config(cfg)
            report.append("✓ Ярлык HATElove Оптимизатор удалён с Рабочего стола")
        else:
            report.append("• Ярлык на Рабочем столе не найден")

    if opts.get("create_clean_bat") and pz_dir:
        _emit("Создание run_pz_clean.bat для безопасного запуска с Java-агентами...")
        bat_p = create_run_pz_clean_bat(pz_dir, pz_dir)
        report.append(f"✓ Создан чистый лаунчер (с PATH для jre64\\bin): {bat_p}")

    return "\n".join(report)

def remove_zombiebuddy(pz_dir):
    if not pz_dir or not os.path.exists(pz_dir):
        return False, "Папка игры не указана."

    removed = []
    for fname in ("ZombieBuddy.jar", "zbNative.dll", "zombiebuddy-version.txt"):
        fp = os.path.join(pz_dir, fname)
        if os.path.exists(fp):
            try:
                os.remove(fp)
                removed.append(fname)
            except Exception as e:
                return False, f"Не удалось удалить {fname} (закройте игру): {e}"

    json_path = os.path.join(pz_dir, "ProjectZomboid64.json")
    if os.path.exists(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            vm_args = [a for a in data.get("vmArgs", []) if a != "-agentlib:zbNative"]
            vm_args = _order_java_agents(vm_args, pz_dir)
            data["vmArgs"] = vm_args
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
        except Exception as e:
            return False, f"Ошибка при очистке ProjectZomboid64.json: {e}"

    default_txt = os.path.join(ZOMBOID_USER_DIR, "mods", "default.txt")
    if os.path.isfile(default_txt):
        try:
            with open(default_txt, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.read().splitlines()
            cleaned = [
                ln for ln in lines
                if not re.search(r"^\s*mod\s*=\s*\\?(ZombieBuddy|Viewpoint|ProjectViewpoint)\s*,?\s*$", ln, re.IGNORECASE)
            ]
            if len(cleaned) != len(lines):
                with open(default_txt, "w", encoding="utf-8") as f:
                    f.write("\n".join(cleaned) + "\n")
        except Exception:
            pass

    return True, "ZombieBuddy отключён и удалён из папки игры и списка модов."


def analyze_perf_log():
    if not os.path.exists(PERF_LOG_PATH):
        return "Файл perf_log.csv ещё не создан (запустите игру через Steam хотя бы на 15 секунд)."
    try:
        with open(PERF_LOG_PATH, "r", encoding="utf-8-sig", errors="ignore") as f:
            rows = list(csv.DictReader(f))
    except Exception as e:
        return f"Не удалось прочитать perf_log.csv: {e}"

    if not rows:
        return "perf_log.csv пуст (сессия была слишком короткой)."

    cores = [float(r.get("max_core_pct", 0) or 0) for r in rows]
    rams = [float(r.get("pz_ram_gb", 0) or 0) for r in rows]
    disks = [float(r.get("disk_read_mb", 0) or 0) for r in rows]
    vrams_used = [int(float(r["vram_used_mb"])) for r in rows if r.get("vram_used_mb") not in (None, "", "-1", "N/A")]
    vrams_free = [int(float(r["vram_free_mb"])) for r in rows if r.get("vram_free_mb") not in (None, "", "-1", "N/A")]
    direct_rams = [int(float(r["direct_ram_mb"])) for r in rows if r.get("direct_ram_mb") not in (None, "", "-1", "N/A")]

    spikes = [r for r in rows if (r.get("reason") or "OK") != "OK"]
    c_core = sum(1 for r in spikes if "CORE_100%" in r["reason"])
    c_disk = sum(1 for r in spikes if "DISK_IO" in r["reason"])
    c_gc = sum(1 for r in spikes if "GC_RAM_SPIKE" in r["reason"])
    c_bg = sum(1 for r in spikes if "BG_LAG" in r["reason"])
    c_vram = sum(1 for r in spikes if "VRAM_SPIKE" in r["reason"])
    c_dram = sum(1 for r in spikes if "DIRECT_RAM_HIGH" in r["reason"])

    out = [
        f"Анализ perf_log.csv ({len(rows)} сек замеров):",
        f"  • Пик 1 ядра CPU : средн. {sum(cores)/len(cores):.1f}% | макс. {max(cores):.1f}%",
        f"  • Память PZ (RSS) : средн. {sum(rams)/len(rams):.2f} ГБ | макс. {max(rams):.2f} ГБ",
        f"  • Чтение с диска  : макс. {max(disks):.1f} МБ/с",
    ]
    if vrams_used:
        min_f = f" | мин. своб. {min(vrams_free)} МБ" if vrams_free else ""
        out.append(f"  • Видеопамять VRAM: средн. {sum(vrams_used)//len(vrams_used)} МБ | пик {max(vrams_used)} МБ{min_f}")
    if direct_rams:
        out.append(f"  • Direct RAM (Off-Heap): пик {max(direct_rams)} МБ")
    out.append(f"  • Секунд с аномалиями: {len(spikes)} из {len(rows)}")

    if spikes:
        out.append(f"    - Упор в 1 поток CPU (>=92%) : {c_core} с")
        out.append(f"    - Подгрузка чанков с диска   : {c_disk} с")
        out.append(f"    - Скачки памяти / Java GC    : {c_gc} с")
        out.append(f"    - Фоновые лаги / планировщик : {c_bg} с")
        if c_vram:
            out.append(f"    - Нехватка / скачок VRAM     : {c_vram} с")
        if c_dram:
            out.append(f"    - Высокий Direct RAM         : {c_dram} с")
        out.append("\nТоп-5 моментов просадок:")
        ranked = sorted(spikes, key=lambda x: (float(x.get("max_core_pct", 0) or 0), float(x.get("ram_delta_mb", 0) or 0)), reverse=True)[:5]
        for r in ranked:
            v_str = f", VRAM {r.get('vram_used_mb')} МБ" if r.get("vram_used_mb") not in (None, "", "-1", "N/A") else ""
            out.append(
                f"  [{r.get('timestamp', '').split(' ')[-1]}] {r.get('reason')} "
                f"(ядро {r.get('max_core_pct')}%, ΔОЗУ {r.get('ram_delta_mb')} МБ, диск {r.get('disk_read_mb')} МБ/с{v_str})"
            )
    else:
        out.append("  • Аномалий CPU/диска/памяти/VRAM не зафиксировано — если есть микрорывки, причина в V-Sync / свет / моды Lua.")

    tele = read_hatelove_telemetry(max_age_sec=None)
    if tele:
        out.append("\nПоследний снимок HATElove Agent (чёрный ящик 1%-low):")
        out.append(
            f"  • VRAM Steady: {tele.get('vram_steady_mode', '?')} | Датчик: {tele.get('vram_sensor', '?')} "
            f"| Сжато текстур: {tele.get('compressed_tex_count', 0)} (экономия {tele.get('saved_vram_mb', 0)} МБ)"
        )
        out.append(
            f"  • Шипы >30 мс: {tele.get('frame_spikes_count', 0)} | Последний шип: {tele.get('last_spike_ms', 0)} мс "
            f"({tele.get('last_spike_cause', 'NONE')})"
        )
    return "\n".join(out)


def analyze_pz_console():
    if not os.path.exists(CONSOLE_LOG_PATH):
        return "Файл console.txt пока не найден. Запустите Project Zomboid хотя бы один раз."
    try:
        with open(CONSOLE_LOG_PATH, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
    except Exception as e:
        return f"Не удалось прочитать console.txt: {e}"

    lines = text.splitlines()
    stack_traces = sum(1 for l in lines if "STACK TRACE" in l or "Exception thrown" in l)
    top_spam = Counter(re.findall(r"([A-Za-z0-9_\-]+\.lua:\d+)", text)).most_common(7)
    mods_loaded = sum(1 for l in lines if "loading " in l and "Mod" in l)

    report = [
        f"Размер лога : {os.path.getsize(CONSOLE_LOG_PATH) / 1024:.1f} КБ ({len(lines)} строк)",
        f"Модов       : {mods_loaded}",
        f"Ошибок Lua  : {stack_traces}",
        "-" * 58,
    ]
    if stack_traces == 0:
        report.append("Критических ошибок Lua не найдено.")
    elif stack_traces > 50:
        report.append("Обнаружено много исключений в логе — проверьте список файлов ниже.")
    else:
        report.append("Единичные ошибки — обычно не влияют на производительность.")

    if top_spam:
        report.append("\nЧастые файлы Lua в ошибках:")
        for fname, cnt in top_spam:
            report.append(f"  • {fname:<36} {cnt}")
    return "\n".join(report)


# ===================== HUD & STEAM WRAPPER =====================

class HudSignals(QObject):
    update_text = Signal(str)
    close_hud = Signal()


class ClickThroughHUD(QWidget):
    def __init__(self, cfg, demo_seconds=0):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)

        root_lay = QHBoxLayout(self)
        root_lay.setContentsMargins(0, 0, 0, 0)

        box = QFrame()
        box.setObjectName("hudBox")
        box.setStyleSheet(f"""
            QFrame#hudBox {{
                background-color: rgba(20, 20, 22, 225);
                border: 1px solid {BORDER_LIGHT};
                border-radius: 12px;
            }}
        """)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(14, 7, 14, 7)
        lay.setSpacing(2)

        cap_lbl = "∞" if cfg.get("fps_cap") == "uncapped" else f"{cfg.get('fps_cap', '90')} FPS"
        top = QLabel(f"<b style='color:{ACCENT_YELLOW};'>HATElove</b>  <span style='color:{TEXT_SUB};'>· {cfg.get('gc', 'G1GC')} · {cfg.get('ram', '10G')} · {cap_lbl}</span>")
        top.setFont(QFont("Segoe UI", 8))
        lay.addWidget(top)

        self.stats_lbl = QLabel("CPU  00%   |   PZ  0.0 GB   |   00:00")
        self.stats_lbl.setFont(QFont("Consolas", 9, QFont.Bold))
        self.stats_lbl.setStyleSheet(f"color: {TEXT_MAIN};")
        lay.addWidget(self.stats_lbl)

        root_lay.addWidget(box)
        self.adjustSize()

        screen = QApplication.primaryScreen().availableGeometry()
        w, h = self.width(), self.height()
        corner = cfg.get("hud_corner", "top_left")
        if corner == "top_right":
            x, y = screen.right() - w - 18, screen.top() + 18
        elif corner == "bottom_left":
            x, y = screen.left() + 18, screen.bottom() - h - 18
        elif corner == "bottom_right":
            x, y = screen.right() - w - 18, screen.bottom() - h - 18
        else:
            x, y = screen.left() + 18, screen.top() + 18
        self.move(x, y)

        if demo_seconds > 0:
            self.stats_lbl.setText(f"HUD тест ({demo_seconds}с)  |  Не перехватывает клики")
            self.adjustSize()
            QTimer.singleShot(demo_seconds * 1000, self.close)

    def showEvent(self, event):
        super().showEvent(event)
        try:
            hwnd = int(self.winId())
            style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
            ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x00080000 | 0x00000020)
        except Exception:
            pass


def disable_process_power_throttling(pid):
    """Отключает Windows 11 EcoQoS / Power Throttling для процесса игры."""
    try:
        class PROCESS_POWER_THROTTLING_STATE(ctypes.Structure):
            _fields_ = [("Version", ctypes.c_ulong), ("ControlMask", ctypes.c_ulong), ("StateMask", ctypes.c_ulong)]
        handle = ctypes.windll.kernel32.OpenProcess(0x0200 | 0x0400, False, pid)
        if not handle:
            return False
        state = PROCESS_POWER_THROTTLING_STATE(1, 1, 0)
        res = ctypes.windll.kernel32.SetProcessInformation(handle, 4, ctypes.byref(state), ctypes.sizeof(state))
        ctypes.windll.kernel32.CloseHandle(handle)
        return bool(res)
    except Exception:
        return False


def enable_windows_game_mode():
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\GameBar") as k:
            winreg.SetValueEx(k, "AutoGameModeEnabled", 0, winreg.REG_DWORD, 1)
        return True
    except Exception:
        return False


def quick_prelaunch_mod_update(cfg, logs, timeout=4):
    """Быстрая проверка и автообновление PZ_Optimization и ZombieBuddy перед стартом игры (таймаут 4 с)."""
    if not cfg.get("auto_update_mods_bg", True):
        return
    pz_dir = str(cfg.get("pz_dir", "")).strip()
    if not pz_dir or not os.path.isfile(os.path.join(pz_dir, "ProjectZomboid64.json")):
        return

    # 1. PZ_Optimization
    if is_pzopt_present(pz_dir):
        try:
            rev = get_pz_jar_revision(pz_dir)
            if rev:
                is_curr = is_pzopt_installed_current(pz_dir)
                meta = _get_installed_pzopt_meta(pz_dir) if is_curr else {}
                inst_built = int(meta.get("built", 0) or 0)
                inst_commit = meta.get("commit", "").strip()
                inst_tag = meta.get("release_tag", "").strip()
                inst_asset_upd = meta.get("asset_updated", "").strip()

                ws_dir, ws_meta = _get_pzopt_workshop_meta(pz_dir, rev)
                ws_built = int(ws_meta.get("built", 0) or 0)
                ws_commit = ws_meta.get("commit", "").strip()

                gh = None
                try:
                    gh = _fetch_pzopt_github_latest(rev, timeout=timeout)
                except Exception:
                    gh = None

                ws_newer = bool(
                    ws_dir and is_curr and (
                        (ws_built > inst_built)
                        or (ws_commit and inst_commit and ws_commit != inst_commit and ws_built >= inst_built)
                    )
                )
                gh_newer = bool(
                    gh and is_curr and _is_pzopt_github_newer(
                        meta,
                        gh_tag=gh.get("tag", ""),
                        gh_asset_updated=gh.get("asset_updated", ""),
                        gh_asset_ts=gh.get("asset_ts", 0),
                    )
                )

                if (not is_curr) or ws_newer or gh_newer:
                    use_gh = bool(gh and (not ws_dir or int(gh.get("asset_ts", 0) or 0) > ws_built + 180))
                    if use_gh:
                        ok, _ = install_pz_optimization(
                            pz_dir, specs=detect_system_specs(), cfg=cfg,
                            release_tag=gh["tag"], prefer_github=True, asset_updated=gh.get("asset_updated", ""),
                        )
                        if ok:
                            logs.append(f"[MODS] PZ_Optimization обновлён с GitHub ({gh['tag']}) перед запуском.")
                    elif ws_dir:
                        ok, _ = install_pz_optimization(
                            pz_dir, specs=detect_system_specs(), cfg=cfg, prefer_github=False,
                        )
                        if ok:
                            logs.append(f"[MODS] PZ_Optimization обновлён из Workshop ({ws_commit or rev[:7]}) перед запуском.")
        except Exception as e:
            logs.append(f"[MODS] Пропуск автообновления PZ_Optimization: {e}")

    # 2. ZombieBuddy
    if is_zombiebuddy_present(pz_dir):
        try:
            meta = _get_installed_zombiebuddy_meta(pz_dir)
            inst_ver = meta.get("version") or meta.get("tag") or ""
            latest_tag, has_direct = "", False
            try:
                repo = ZOMBIEBUDDY_GITHUB_REPO or "zed-0xff/ZombieBuddy"
                req = urllib.request.Request(
                    f"https://api.github.com/repos/{repo}/releases?per_page=5",
                    headers={"Accept": "application/vnd.github+json", "User-Agent": "HATElove-Optimizator"},
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    rels = json.loads(resp.read().decode("utf-8"))
                for rel in rels:
                    if rel.get("draft"):
                        continue
                    latest_tag = rel.get("tag_name") or rel.get("name") or ""
                    names = [(a.get("name") or "").lower() for a in rel.get("assets", [])]
                    if ("zombiebuddy.jar" in names and "zbnative.dll" in names) or any(n.endswith(".zip") for n in names):
                        has_direct = True
                    break
            except Exception:
                latest_tag = ""

            n_lat = re.sub(r"^[^0-9]*", "", latest_tag).strip()
            n_ins = re.sub(r"^[^0-9]*", "", inst_ver).strip()
            gh_newer = bool(has_direct and n_lat and n_ins and n_lat != n_ins)

            ws_newer = False
            ws_jar, _ = find_zombiebuddy_files(pz_dir)
            cur_jar = os.path.join(pz_dir, "ZombieBuddy.jar")
            if ws_jar and os.path.isfile(cur_jar):
                ws_newer = (
                    os.path.getsize(ws_jar) != os.path.getsize(cur_jar)
                    and int(os.path.getmtime(ws_jar)) > int(os.path.getmtime(cur_jar)) + 5
                )

            if gh_newer or ws_newer:
                ok, _ = install_zombiebuddy(pz_dir, prefer_github=gh_newer)
                if ok:
                    logs.append(f"[MODS] ZombieBuddy обновлён ({latest_tag or 'Workshop'}) перед запуском.")
        except Exception as e:
            logs.append(f"[MODS] Пропуск автообновления ZombieBuddy: {e}")

    # 3. HATElove Client Agent (hatelove-agent.jar)
    if cfg.get("hatelove_agent_enabled", True):
        try:
            ok_hl, hl_msg = install_or_update_hatelove_agent(pz_dir, timeout=timeout)
            if ok_hl and ("установлен" in hl_msg or "обновлён" in hl_msg):
                logs.append(f"[AGENT] HATElove Agent: {hl_msg}.")
        except Exception as e:
            logs.append(f"[AGENT] Пропуск автообновления hatelove-agent.jar: {e}")


def run_steam_wrapper(launch_args):
    cfg = load_config()
    logs = [f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Запуск HATElove_optimizator v{APP_VERSION}"]
    start_ts = time.time()
    prev_power, timer_set, throttled = None, False, False

    crash_state = _load_agent_crash_state()
    bypass_hl_agent = bool(crash_state.get("bypass_next_launch", False))
    hl_agent_active = False
    pz_seen_ts = None
    proc = None
    bg_cpus = None

    try:
        quick_prelaunch_mod_update(cfg, logs, timeout=4)

        pz_dir_now = str(cfg.get("pz_dir", "")).strip()
        if pz_dir_now and is_pzopt_present(pz_dir_now) and not is_pzopt_installed_current(pz_dir_now):
            ensure_pzopt_agent_first(pz_dir_now, enable=False)
            logs.append("[SAFETY] Обновилась ревизия игры, свежего PZ_Optimization ещё нет — pzopt временно снят, hatelove-agent продолжает работу.")

        if bypass_hl_agent:
            logs.append("[CRASH_WATCHDOG] Предыдущий запуск завершился аварийно (<15с) — hatelove-agent временно отключён на эту сессию.")
            crash_state["bypass_next_launch"] = False
            _save_agent_crash_state(crash_state)

        _, msg = apply_jvm_patch(cfg, bypass_hatelove_agent=bypass_hl_agent)
        hl_agent_active = (
            bool(cfg.get("hatelove_agent_enabled", True))
            and (not bypass_hl_agent)
            and is_hatelove_agent_present(pz_dir_now)
        )
        logs.append(f"[JVM] {msg}")
        pzopt_opt_exists = os.path.isfile(os.path.join(ZOMBOID_USER_DIR, "pzopt", "options.ini"))
        if cfg.get("sync_options_on_launch", False):
            _, msg = apply_options_patch(cfg, sync_pzopt=(not pzopt_opt_exists))
            logs.append(f"[OPTIONS] {msg}")
        else:
            if not pzopt_opt_exists and is_pzopt_present(cfg.get("pz_dir", "")):
                try:
                    apply_pzopt_recommended_preset(detect_system_specs(), cfg, force_reset=False)
                except Exception:
                    pass
            logs.append("[OPTIONS] Свободный режим: options.ini игры не перезаписывался.")

        if enforce_dedicated_gpu(cfg["pz_dir"], enable=cfg.get("force_gpu", True)):
            logs.append(f"[GPU] Дискретная видеокарта: {'вкл' if cfg.get('force_gpu') else 'стандарт'}.")
        if set_disable_fso(cfg["pz_dir"], enable=cfg.get("disable_fso", False)):
            logs.append(f"[FSO] Оптимизация во весь экран: {'выкл' if cfg.get('disable_fso') else 'стандарт'}.")
        if set_win11_windowed_opt(enable=cfg.get("win11_windowed_opt", True)):
            logs.append(f"[WIN11] Оптимизации оконных игр: {'вкл' if cfg.get('win11_windowed_opt', True) else 'выкл'}.")
        ok_nv, nv_msg = apply_nvidia_opengl_profile(
            cfg.get("pz_dir", ""),
            enable=cfg.get("nv_opengl_dxgi", True),
            vsync=cfg.get("vsync", False),
            gl_threaded=cfg.get("gl_threaded", False),
        )
        if ok_nv:
            logs.append(f"[NVIDIA] {nv_msg}.")
        set_disable_gamedvr(bool(cfg.get("disable_gamedvr", True)))
        logs.append(f"[DVR] Xbox Game DVR: {'отключён' if cfg.get('disable_gamedvr', True) else 'стандарт'}.")
        if cfg.get("high_power"):
            prev_power = get_active_power_guid()
            set_power_guid(find_or_create_ultimate_power_guid())
            logs.append("[POWER] Включена высокая производительность.")
        if cfg.get("timer_1ms"):
            try:
                ctypes.windll.winmm.timeBeginPeriod(1)
                try:
                    cur = ctypes.c_ulong()
                    ctypes.windll.ntdll.NtSetTimerResolution(5000, True, ctypes.byref(cur))
                except Exception:
                    pass
                timer_set = True
                logs.append("[TIMER] Таймер Windows: 0.5 мс.")
            except Exception:
                pass
        enable_windows_game_mode()
        game_cpus, bg_cpus, topo_label = (None, None, "")
        if cfg.get("pin_cores"):
            game_cpus, bg_cpus, topo_label = compute_smart_cpu_affinity()
        if cfg.get("throttle_browsers"):
            cnt = set_browsers_priority(low=True, bg_cpus=bg_cpus)
            throttled = True
            logs.append(f"[CPU+IO] Снижен приоритет фоновых процессов (браузеры/облака): {cnt}.")
        if cfg.get("trim_bg_ram"):
            logs.append(f"[RAM] Очищена фоновая память процессов: {trim_background_memory()}.")

        write_session_log(logs)
        launch_env = os.environ.copy()
        launch_env.setdefault("SteamAppId", "108600")
        launch_env.setdefault("SteamGameId", "108600")
        jre_bin = os.path.join(cfg.get("pz_dir", ""), "jre64", "bin")
        if os.path.isdir(jre_bin):
            launch_env["PATH"] = jre_bin + os.pathsep + launch_env.get("PATH", "")
        launch_env["__GL_THREADED_OPTIMIZATIONS"] = "1" if cfg.get("gl_threaded", False) else "0"
        proc = subprocess.Popen(launch_args, env=launch_env, cwd=cfg.get("pz_dir") or None)

        qt_app, hud, signals = None, None, None
        if cfg.get("show_hud"):
            try:
                qt_app = QApplication.instance() or QApplication(sys.argv)
                hud = ClickThroughHUD(cfg)
                signals = HudSignals()
                signals.update_text.connect(hud.stats_lbl.setText)
                signals.close_hud.connect(hud.close)
                hud.show()
            except Exception:
                qt_app, hud, signals = None, None, None

        def watchdog():
            pz_proc = None
            for _ in range(40):
                for p in psutil.process_iter(["pid", "name"]):
                    try:
                        if p.info["name"] and p.info["name"].lower() == "projectzomboid64.exe":
                            pz_proc = p
                            break
                    except Exception:
                        pass
                if pz_proc or proc.poll() is not None:
                    break
                time.sleep(1)

            nonlocal pz_seen_ts
            if pz_proc:
                pz_seen_ts = time.time()
            boosted, tick = False, 0
            psutil.cpu_percent(interval=None)
            psutil.cpu_percent(interval=None, percpu=True)
            prev_rss = 0
            prev_read_bytes = None
            prev_ctx_inv = None
            prev_vram_used = -1
            last_reactive_trim_ts = 0.0
            total_sys_ram_gb = round(psutil.virtual_memory().total / (1024 ** 3))
            direct_soft_limit_mb = 700 if total_sys_ram_gb <= 10 else (1500 if total_sys_ram_gb <= 20 else 3000)
            prev_loop_ts = time.perf_counter()
            pz_primed = False

            try:
                with open(PERF_LOG_PATH, "w", encoding="utf-8-sig") as pf:
                    pf.write(
                        "timestamp,elapsed_sec,total_cpu_pct,max_core_pct,pz_cpu_pct,"
                        "pz_ram_gb,ram_delta_mb,disk_read_mb,ctx_involuntary,sched_lag_ms,"
                        "reason,gc,fps_cap,profile,vram_used_mb,vram_free_mb,direct_ram_mb\n"
                    )
            except Exception:
                pass

            while True:
                loop_start = time.perf_counter()
                if pz_proc:
                    if not pz_proc.is_running():
                        break
                    if not pz_primed:
                        try:
                            pz_proc.cpu_percent(interval=None)
                            prev_rss = pz_proc.memory_info().rss
                            prev_read_bytes = pz_proc.io_counters().read_bytes
                            prev_ctx_inv = pz_proc.num_ctx_switches().involuntary
                        except Exception:
                            pass
                        pz_primed = True
                    if cfg.get("turbo_cpu") and not boosted:
                        try:
                            pz_proc.nice(psutil.ABOVE_NORMAL_PRIORITY_CLASS)
                            disable_process_power_throttling(pz_proc.pid)
                            aff_info = ""
                            if cfg.get("pin_cores") and game_cpus:
                                pz_proc.cpu_affinity(game_cpus)
                                aff_info = f" | {topo_label}"
                            logs.append(f"[CPU] Приоритет игры повышен (PID {pz_proc.pid}){aff_info}.")
                            write_session_log(logs)
                        except Exception:
                            pass
                        boosted = True
                elif proc.poll() is not None:
                    break

                if tick % 30 == 0 and tick > 0 and cfg.get("throttle_browsers"):
                    set_browsers_priority(low=True, bg_cpus=bg_cpus)
                if tick % 600 == 0 and tick > 0 and cfg.get("periodic_ram_trim"):
                    trim_background_memory()

                if (cfg.get("trim_bg_ram") or cfg.get("periodic_ram_trim")) and tick > 5:
                    try:
                        avail_bytes = psutil.virtual_memory().available
                        now_ts = time.time()
                        if avail_bytes < int(1.2 * (1024 ** 3)) and (now_ts - last_reactive_trim_ts) >= 60.0:
                            trimmed_cnt = trim_background_memory()
                            last_reactive_trim_ts = now_ts
                            logs.append(
                                f"[RAM] Реактивная очистка фоновой памяти: {trimmed_cnt} проц. "
                                f"(свободно {avail_bytes / (1024 ** 3):.2f} ГБ)."
                            )
                            write_session_log(logs)
                    except Exception:
                        pass

                try:
                    cpu_pct = psutil.cpu_percent(interval=None)
                    per_core = psutil.cpu_percent(interval=None, percpu=True) or [cpu_pct]
                    max_core = max(per_core)
                    elapsed = int(time.time() - start_ts)
                    sched_lag_ms = max(0.0, (loop_start - prev_loop_ts - 1.0) * 1000.0) if tick > 0 else 0.0
                    prev_loop_ts = loop_start

                    pz_gb = 0.0
                    pz_cpu = 0.0
                    ram_delta_mb = 0.0
                    disk_read_mb = 0.0
                    ctx_inv_delta = 0

                    if pz_proc and pz_proc.is_running():
                        rss = pz_proc.memory_info().rss
                        pz_gb = rss / (1024 ** 3)
                        if prev_rss > 0:
                            ram_delta_mb = abs(rss - prev_rss) / (1024 * 1024)
                        prev_rss = rss

                        pz_cpu = pz_proc.cpu_percent(interval=None)

                        try:
                            r_bytes = pz_proc.io_counters().read_bytes
                            if prev_read_bytes is not None:
                                disk_read_mb = max(0.0, (r_bytes - prev_read_bytes) / (1024 * 1024))
                            prev_read_bytes = r_bytes
                        except Exception:
                            pass

                        try:
                            c_inv = pz_proc.num_ctx_switches().involuntary
                            if prev_ctx_inv is not None:
                                ctx_inv_delta = max(0, c_inv - prev_ctx_inv)
                            prev_ctx_inv = c_inv
                        except Exception:
                            pass

                    tele = read_hatelove_telemetry(max_age_sec=8)
                    vram_used_mb = int(tele.get("vram_used_mb", -1)) if tele else -1
                    vram_free_mb = int(tele.get("vram_free_mb", -1)) if tele else -1
                    direct_ram_mb = int(tele.get("direct_ram_mb", -1)) if tele else -1
                    vram_delta_mb = (
                        abs(vram_used_mb - prev_vram_used)
                        if (vram_used_mb >= 0 and prev_vram_used >= 0) else 0
                    )
                    if vram_used_mb >= 0:
                        prev_vram_used = vram_used_mb

                    if signals:
                        mm, ss = divmod(elapsed, 60)
                        vram_seg = f"  |  VRAM {vram_used_mb} MB" if vram_used_mb >= 0 else ""
                        signals.update_text.emit(
                            f"CPU {cpu_pct:3.0f}% (ядро {max_core:2.0f}%)  |  PZ {pz_gb:4.1f} GB{vram_seg}  |  {mm:02d}:{ss:02d}"
                        )

                    if pz_proc and pz_proc.is_running() and tick > 2:
                        reasons = []
                        if max_core >= 92.0:
                            reasons.append("CORE_100%")
                        if disk_read_mb >= 25.0:
                            reasons.append("DISK_IO")
                        if ram_delta_mb >= 120.0:
                            reasons.append("GC_RAM_SPIKE")
                        if sched_lag_ms >= 80.0 or ctx_inv_delta >= 15000:
                            reasons.append("BG_LAG")
                        if (0 <= vram_free_mb < 350) or vram_delta_mb >= 250:
                            reasons.append("VRAM_SPIKE")
                        if direct_ram_mb >= direct_soft_limit_mb:
                            reasons.append("DIRECT_RAM_HIGH")
                        reason_str = "+".join(reasons) if reasons else "OK"

                        v_u_str = str(vram_used_mb) if vram_used_mb >= 0 else "N/A"
                        v_f_str = str(vram_free_mb) if vram_free_mb >= 0 else "N/A"
                        d_r_str = str(direct_ram_mb) if direct_ram_mb >= 0 else "N/A"

                        with open(PERF_LOG_PATH, "a", encoding="utf-8") as pf:
                            pf.write(
                                f"{time.strftime('%Y-%m-%d %H:%M:%S')},{elapsed},{cpu_pct:.1f},{max_core:.1f},{pz_cpu:.1f},"
                                f"{pz_gb:.2f},{ram_delta_mb:.1f},{disk_read_mb:.1f},{ctx_inv_delta},{sched_lag_ms:.0f},"
                                f"{reason_str},{cfg.get('gc', '')},{cfg.get('fps_cap', '')},{cfg.get('fps_mode', '')},"
                                f"{v_u_str},{v_f_str},{d_r_str}\n"
                            )
                except Exception:
                    pass

                tick += 1
                sleep_for = max(0.05, 1.0 - (time.perf_counter() - loop_start))
                time.sleep(sleep_for)

            if signals:
                signals.close_hud.emit()

        if qt_app and hud:
            threading.Thread(target=watchdog, daemon=True).start()
            qt_app.exec()
        else:
            watchdog()
    finally:
        if timer_set:
            try:
                ctypes.windll.winmm.timeEndPeriod(1)
            except Exception:
                pass
        if throttled:
            set_browsers_priority(low=False)
        if prev_power:
            set_power_guid(prev_power)
        if hl_agent_active and proc is not None:
            try:
                exit_code = proc.poll()
                run_sec = time.time() - (pz_seen_ts or start_ts)
                early_crash = (run_sec < 15.0) and (
                    (exit_code is not None and exit_code != 0) or (pz_seen_ts is None)
                )
                if early_crash:
                    _save_agent_crash_state({
                        "bypass_next_launch": True,
                        "pending_notice": True,
                        "crash_ts": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "duration_sec": round(run_sec, 1),
                        "exit_code": exit_code,
                    })
                    logs.append(
                        f"[CRASH_WATCHDOG] Ранний выход игры за {run_sec:.1f} с (код {exit_code}) — "
                        "при следующем запуске hatelove-agent будет автоматически пропущен."
                    )
                elif run_sec >= 20.0 and crash_state.get("pending_notice"):
                    crash_state["pending_notice"] = False
                    _save_agent_crash_state(crash_state)
            except Exception:
                pass

        cleanup_autoconnect_tokens()
        sync_pzopt_preset_after_game()
        if sync_cfg_from_game_options(cfg):
            save_config(cfg)
            logs.append("[SYNC] Изменения из options.ini игры синхронизированы в config.json.")
        logs.append(f"[{time.strftime('%H:%M:%S')}] Игра закрыта ({int((time.time() - start_ts) // 60)} мин). Настройки восстановлены.")
        write_session_log(logs)


# ===================== UI WIDGETS (MATTE GRAPHITE) =====================

class RightSideGuide(QWidget):
    def __init__(self, title, body):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        card = QFrame()
        card.setFixedWidth(360)
        card.setStyleSheet(f"""
            QFrame {{
                background-color: {BG_RAIL};
                border: 1px solid {ACCENT_YELLOW};
                border-radius: 18px;
            }}
        """)
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(20, 18, 20, 18)
        c_lay.setSpacing(10)
        t_lbl = QLabel(title)
        t_lbl.setFont(QFont("Segoe UI", 11, QFont.Bold))
        t_lbl.setStyleSheet(f"color: {ACCENT_YELLOW}; border: none;")
        t_lbl.setWordWrap(True)
        b_lbl = QLabel(body)
        b_lbl.setFont(QFont("Segoe UI", 9))
        b_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")
        b_lbl.setWordWrap(True)
        btn = QPushButton("Закрыть")
        btn.setFixedHeight(36)
        btn.setCursor(QCursor(Qt.PointingHandCursor))
        btn.setStyleSheet("QPushButton { background-color: #FFFFFF; color: #141416; border: none; border-radius: 10px; font-weight: 700; } QPushButton:hover { background-color: #E4E4E7; }")
        btn.clicked.connect(self.close)
        c_lay.addWidget(t_lbl)
        c_lay.addWidget(b_lbl)
        c_lay.addWidget(btn)
        lay.addWidget(card)
        self.adjustSize()
        scr = QApplication.primaryScreen().availableGeometry()
        self.move(scr.right() - self.width() - 24, scr.top() + max(40, (scr.height() - self.height()) // 2))


class CleanDialog(QDialog):
    def __init__(self, parent, title, body, ok_text="Понятно", cancel_text=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        card = QFrame()
        card.setMinimumWidth(420)
        card.setMaximumWidth(500)
        card.setStyleSheet(f"QFrame {{ background-color: {BG_RAIL}; border: 1px solid {BORDER_LIGHT}; border-radius: 18px; }}")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(30)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 190))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)

        t_lbl = QLabel(title)
        t_lbl.setFont(QFont("Segoe UI", 13, QFont.Bold))
        t_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")
        t_lbl.setWordWrap(True)
        lay.addWidget(t_lbl)

        b_lbl = QLabel(body)
        b_lbl.setFont(QFont("Segoe UI", 10))
        b_lbl.setStyleSheet(f"color: {TEXT_SUB}; border: none;")
        b_lbl.setWordWrap(True)
        lay.addWidget(b_lbl)

        btns = QHBoxLayout()
        btns.setSpacing(10)
        if cancel_text:
            c_btn = QPushButton(cancel_text)
            c_btn.setFixedHeight(38)
            c_btn.setCursor(QCursor(Qt.PointingHandCursor))
            c_btn.setStyleSheet(f"QPushButton {{ background-color: {BG_CARD}; color: {TEXT_MAIN}; border: none; border-radius: 10px; font-weight: 600; }} QPushButton:hover {{ background-color: {BG_CARD_ALT}; }}")
            c_btn.clicked.connect(self.reject)
            btns.addWidget(c_btn, 1)

        o_btn = QPushButton(ok_text)
        o_btn.setFixedHeight(38)
        o_btn.setCursor(QCursor(Qt.PointingHandCursor))
        o_btn.setStyleSheet("QPushButton { background-color: #FFFFFF; color: #141416; border: none; border-radius: 10px; font-weight: 700; } QPushButton:hover { background-color: #E4E4E7; }")
        o_btn.clicked.connect(self.accept)
        btns.addWidget(o_btn, 1)
        lay.addLayout(btns)

    def showEvent(self, event):
        super().showEvent(event)
        self.adjustSize()
        p = self.parentWidget()
        if p is not None and p.isVisible():
            geo = p.frameGeometry()
            x = geo.x() + (geo.width() - self.width()) // 2
            y = geo.y() + (geo.height() - self.height()) // 2
            self.move(x, y)
        else:
            scr = QApplication.primaryScreen().availableGeometry()
            self.move(
                scr.x() + (scr.width() - self.width()) // 2,
                scr.y() + (scr.height() - self.height()) // 2,
            )


class AppUpdateDialog(QDialog):
    """Окно обновления программы с полным чейнджлогом, кнопкой «Показать всё» и переходом на GitHub."""
    def __init__(self, parent, info):
        super().__init__(parent)
        self.info = info or {}
        self._expanded = False
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)

        ver = str(self.info.get("version") or "новая версия").strip()
        raw_notes = str(self.info.get("notes") or "").strip() or "Описание изменений не указано. Откройте страницу релиза на GitHub."
        self.html_url = str(
            self.info.get("html_url")
            or f"https://github.com/{APP_GITHUB_REPO}/releases/latest"
        ).strip()
        self.has_dl = bool(self.info.get("download_url"))

        # Делаем голые ссылки (VirusTotal, Telegram и т.д.) кликабельными в Markdown
        md_notes = re.sub(r'(?<![(<"\'])(https?://[^\s<>"\')]+)', r'[\1](\1)', raw_notes)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)

        self.card = QFrame()
        self.card.setFixedWidth(540)
        self.card.setStyleSheet(
            f"QFrame {{ background-color: {BG_RAIL}; border: 1.5px solid {BORDER_LIGHT}; border-radius: 18px; }}"
        )
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(32)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 200))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(10)

        hdr = QHBoxLayout()
        hdr_col = QVBoxLayout()
        hdr_col.setSpacing(2)

        badge = QLabel("ДОСТУПНО ОБНОВЛЕНИЕ")
        badge.setFont(QFont("Consolas", 8, QFont.Bold))
        badge.setStyleSheet(f"color: {ACCENT_YELLOW}; letter-spacing: 1.4px; border: none; background: transparent;")

        t_lbl = QLabel(f"HATElove_optimizator  v{APP_VERSION} → {ver}")
        t_lbl.setFont(QFont("Segoe UI", 13, QFont.Bold))
        t_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none; background: transparent;")
        t_lbl.setWordWrap(True)

        hdr_col.addWidget(badge)
        hdr_col.addWidget(t_lbl)
        hdr.addLayout(hdr_col, 1)

        x_btn = QPushButton("✕")
        x_btn.setFixedSize(28, 28)
        x_btn.setCursor(QCursor(Qt.PointingHandCursor))
        x_btn.setStyleSheet(
            f"QPushButton {{ background-color: {BG_CARD}; color: {TEXT_MAIN}; border: none; border-radius: 14px; font-weight: 700; }}"
            f"QPushButton:hover {{ background-color: {ACCENT_RED}; color: #141416; }}"
        )
        x_btn.clicked.connect(self.reject)
        hdr.addWidget(x_btn, 0, Qt.AlignTop)
        lay.addLayout(hdr)

        self.notes_box = QTextBrowser()
        self.notes_box.setOpenExternalLinks(True)
        self.notes_box.setMarkdown(md_notes)
        self.notes_box.setFont(QFont("Segoe UI", 9))
        self.notes_box.setStyleSheet(
            f"QTextBrowser {{ background-color: {BG_INPUT}; color: #E4E4E7; "
            f"border: 1px solid {BORDER_SOFT}; border-radius: 12px; padding: 12px; }}"
            "QScrollBar:vertical { background: transparent; width: 6px; }"
            "QScrollBar::handle:vertical { background: rgba(255,255,255,45); border-radius: 3px; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
        )
        self.notes_box.document().setDefaultStyleSheet(
            f"a {{ color: {ACCENT_YELLOW}; text-decoration: none; }} "
            f"h1, h2, h3 {{ color: {TEXT_MAIN}; margin-top: 6px; margin-bottom: 4px; }}"
        )
        self.notes_box.setFixedHeight(190)
        lay.addWidget(self.notes_box)

        # Строка быстрых действий: «Показать всё» и «Открыть на GitHub»
        tools_row = QHBoxLayout()
        tools_row.setSpacing(8)

        self.expand_btn = QPushButton("Показать всё ▾")
        self.expand_btn.setFixedHeight(32)
        self.expand_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.expand_btn.setStyleSheet(
            f"QPushButton {{ background-color: {BG_CARD}; color: {TEXT_MAIN}; border: 1px solid {BORDER_SOFT}; "
            "border-radius: 9px; font-weight: 600; font-size: 11px; padding: 0 12px; }"
            f"QPushButton:hover {{ background-color: {BG_CARD_ALT}; border: 1px solid {BORDER_LIGHT}; }}"
        )
        self.expand_btn.clicked.connect(self._toggle_expand)
        is_long = (len(raw_notes) > 280) or (raw_notes.count("\n") >= 6)
        self.expand_btn.setVisible(is_long)
        tools_row.addWidget(self.expand_btn)

        tools_row.addStretch(1)

        gh_btn = QPushButton("Открыть на GitHub ↗")
        gh_btn.setFixedHeight(32)
        gh_btn.setCursor(QCursor(Qt.PointingHandCursor))
        gh_btn.setStyleSheet(
            f"QPushButton {{ background-color: rgba(96, 165, 250, 22); color: {ACCENT_BLUE}; "
            "border: 1px solid rgba(96, 165, 250, 70); border-radius: 9px; font-weight: 700; font-size: 11px; padding: 0 12px; }"
            "QPushButton:hover { background-color: rgba(96, 165, 250, 45); color: #FFFFFF; }"
        )
        gh_btn.clicked.connect(lambda: webbrowser.open(self.html_url))
        tools_row.addWidget(gh_btn)
        lay.addLayout(tools_row)

        # Нижние основные кнопки
        btns = QHBoxLayout()
        btns.setSpacing(10)

        later_btn = QPushButton("Позже")
        later_btn.setFixedHeight(38)
        later_btn.setCursor(QCursor(Qt.PointingHandCursor))
        later_btn.setStyleSheet(
            f"QPushButton {{ background-color: {BG_CARD}; color: {TEXT_MAIN}; border: none; border-radius: 10px; font-weight: 600; }}"
            f"QPushButton:hover {{ background-color: {BG_CARD_ALT}; }}"
        )
        later_btn.clicked.connect(self.reject)
        btns.addWidget(later_btn, 1)

        upd_btn = QPushButton("⬇  Обновить сейчас" if self.has_dl else "Открыть релиз на GitHub")
        upd_btn.setFixedHeight(38)
        upd_btn.setCursor(QCursor(Qt.PointingHandCursor))
        upd_btn.setStyleSheet(
            f"QPushButton {{ background-color: {ACCENT_YELLOW}; color: #141416; border: none; border-radius: 10px; font-weight: 700; }}"
            "QPushButton:hover { background-color: #BEF264; }"
        )
        upd_btn.clicked.connect(self._on_primary_clicked)
        btns.addWidget(upd_btn, 1)
        lay.addLayout(btns)

    def _on_primary_clicked(self):
        if not self.has_dl:
            webbrowser.open(self.html_url)
            self.reject()
            return
        self.accept()

    def _toggle_expand(self):
        self._expanded = not self._expanded
        scr = QApplication.primaryScreen().availableGeometry()
        if self._expanded:
            max_box_h = max(340, min(500, int(scr.height() * 0.56)))
            self.card.setFixedWidth(min(680, int(scr.width() * 0.80)))
            self.notes_box.setFixedHeight(max_box_h)
            self.expand_btn.setText("Свернуть ▴")
        else:
            self.card.setFixedWidth(540)
            self.notes_box.setFixedHeight(190)
            self.expand_btn.setText("Показать всё ▾")
        self.adjustSize()
        self._center_window()

    def _center_window(self):
        scr = QApplication.primaryScreen().availableGeometry()
        p = self.parentWidget()
        if p is not None and p.isVisible():
            geo = p.frameGeometry()
            x = geo.x() + (geo.width() - self.width()) // 2
            y = geo.y() + (geo.height() - self.height()) // 2
        else:
            x = scr.x() + (scr.width() - self.width()) // 2
            y = scr.y() + (scr.height() - self.height()) // 2
        x = max(scr.x() + 12, min(x, scr.x() + scr.width() - self.width() - 12))
        y = max(scr.y() + 12, min(y, scr.y() + scr.height() - self.height() - 12))
        self.move(x, y)

    def showEvent(self, event):
        super().showEvent(event)
        self.adjustSize()
        self._center_window()


class ChevronComboBox(QComboBox):
    """QComboBox с чёткой векторной зелёной галочкой вниз у правого края."""
    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx = self.width() - 15.0
        cy = self.height() * 0.5 + 1.0
        pen = QPen(QColor(ACCENT_YELLOW), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.drawLine(QPointF(cx - 4.5, cy - 2.5), QPointF(cx, cy + 2.0))
        p.drawLine(QPointF(cx, cy + 2.0), QPointF(cx + 4.5, cy - 2.5))

class AfterlightLoginDialog(QDialog):
    """Премиальное glass-окно настройки профилей и дополнительных аккаунтов AFTERLIGHT."""
    def __init__(self, parent, cfg, launch_after=False):
        super().__init__(parent)
        self._launch_after = launch_after
        self._faded_in = False
        self._syncing = False
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)

        # Загружаем сохранённые аккаунты (расшифровываем только в памяти на время диалога)
        self._accounts = []
        for acc in get_afterlight_accounts(cfg):
            self._accounts.append({
                "user": acc["user"],
                "pass": dpapi_decrypt(acc.get("pass_enc", "")),
                "srv_pass": dpapi_decrypt(acc.get("srv_pass_enc", "")),
                "relay": bool(acc.get("relay", False)),
            })
        if not self._accounts:
            self._accounts.append({"user": "", "pass": "", "srv_pass": "", "relay": False})

        active_name = str(cfg.get("afterlight_active_account") or cfg.get("afterlight_user") or "").strip().lower()
        self._cur_idx = 0
        for idx, acc in enumerate(self._accounts):
            if active_name and acc["user"].lower() == active_name:
                self._cur_idx = idx
                break

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)

        card = QFrame()
        card.setObjectName("glassProfileCard")
        card.setMinimumWidth(450)
        card.setMaximumWidth(500)
        card.setStyleSheet("""
            QFrame#glassProfileCard {
                background-color: qlineargradient(
                    x1:0, y1:0, x2:1, y2:1,
                    stop:0 rgba(22, 24, 30, 238),
                    stop:0.55 rgba(14, 16, 20, 242),
                    stop:1 rgba(18, 22, 20, 238)
                );
                border: 1px solid rgba(255, 255, 255, 34);
                border-radius: 22px;
            }
        """)
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(36)
        shadow.setOffset(0, 12)
        shadow.setColor(QColor(0, 0, 0, 215))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)

        # Заголовок + крестик
        hdr = QHBoxLayout()
        hdr_col = QVBoxLayout()
        hdr_col.setSpacing(2)
        badge = QLabel("AFTERLIGHT · ПРОФИЛИ")
        badge.setFont(QFont("Consolas", 8, QFont.Bold))
        badge.setStyleSheet(f"color: {ACCENT_YELLOW}; letter-spacing: 1.5px; border: none; background: transparent;")
        t_lbl = QLabel("Настройка аккаунтов")
        t_lbl.setFont(QFont("Segoe UI", 14, QFont.Bold))
        t_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none; background: transparent;")
        hdr_col.addWidget(badge)
        hdr_col.addWidget(t_lbl)
        hdr.addLayout(hdr_col, 1)

        cls_btn = QPushButton("✕")
        cls_btn.setFixedSize(30, 30)
        cls_btn.setFocusPolicy(Qt.NoFocus)
        cls_btn.setCursor(QCursor(Qt.PointingHandCursor))
        cls_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 14);
                color: #D4D4D8;
                border: 1px solid rgba(255, 255, 255, 22);
                border-radius: 15px;
                font-weight: 700;
                outline: none;
            }
        """)
        cls_btn.clicked.connect(self.reject)
        hdr.addWidget(cls_btn, 0, Qt.AlignTop)
        lay.addLayout(hdr)

        sub = QLabel(
            "Пароли шифруются через Windows DPAPI (привязаны к этому ПК). "
            "Можно добавить несколько аккаунтов и быстро переключаться между ними."
        )
        sub.setFont(QFont("Segoe UI", 8))
        sub.setStyleSheet(f"color: {TEXT_SUB}; border: none; background: transparent;")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        # Glass-панель выбора / создания / удаления аккаунта
        acc_panel = QFrame()
        acc_panel.setStyleSheet("""
            QFrame {
                background-color: rgba(255, 255, 255, 10);
                border: 1px solid rgba(255, 255, 255, 20);
                border-radius: 14px;
            }
        """)
        acc_lay = QHBoxLayout(acc_panel)
        acc_lay.setContentsMargins(10, 8, 10, 8)
        acc_lay.setSpacing(8)

        self.acc_combo = ChevronComboBox()
        self.acc_combo.setFixedHeight(34)
        self.acc_combo.setFocusPolicy(Qt.NoFocus)
        self.acc_combo.setCursor(QCursor(Qt.PointingHandCursor))
        self.acc_combo.setStyleSheet("""
            QComboBox {
                background-color: rgba(12, 13, 17, 190);
                color: #FFFFFF;
                border: 1px solid rgba(255, 255, 255, 22);
                border-radius: 9px;
                padding: 0 28px 0 12px;
                font-family: Segoe UI;
                font-size: 12px;
                font-weight: 600;
            }
            QComboBox::drop-down {
                border: none;
                width: 26px;
            }
            QComboBox::down-arrow {
                image: none;
            }
            QComboBox QAbstractItemView {
                background-color: #16181E;
                color: #FFFFFF;
                border: 1px solid rgba(255, 255, 255, 30);
                selection-background-color: rgba(163, 230, 53, 45);
                selection-color: #FFFFFF;
                outline: none;
                padding: 4px;
            }
        """)
        self.acc_combo.currentIndexChanged.connect(self._on_account_selected)
        acc_lay.addWidget(self.acc_combo, 1)

        small_glass_btn = """
            QPushButton {
                background-color: rgba(255, 255, 255, 16);
                color: #FFFFFF;
                border: 1px solid rgba(255, 255, 255, 26);
                border-radius: 9px;
                font-size: 11px;
                font-weight: 700;
                padding: 0 10px;
                outline: none;
            }
        """
        self.add_acc_btn = QPushButton("+ Аккаунт")
        self.add_acc_btn.setFixedHeight(34)
        self.add_acc_btn.setFocusPolicy(Qt.NoFocus)
        self.add_acc_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.add_acc_btn.setStyleSheet(small_glass_btn)
        self.add_acc_btn.clicked.connect(self._add_account)
        acc_lay.addWidget(self.add_acc_btn)

        self.del_acc_btn = QPushButton("Удалить")
        self.del_acc_btn.setFixedHeight(34)
        self.del_acc_btn.setFocusPolicy(Qt.NoFocus)
        self.del_acc_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.del_acc_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(248, 113, 113, 24);
                color: #FCA5A5;
                border: 1px solid rgba(248, 113, 113, 55);
                border-radius: 9px;
                font-size: 11px;
                font-weight: 700;
                padding: 0 10px;
                outline: none;
            }
        """)
        self.del_acc_btn.clicked.connect(self._delete_account)
        acc_lay.addWidget(self.del_acc_btn)
        lay.addWidget(acc_panel)

        # Поля ввода в glass-стиле
        self._in_css = """
            QLineEdit {
                background-color: rgba(12, 13, 17, 195);
                color: #FFFFFF;
                border: 1px solid rgba(255, 255, 255, 22);
                border-radius: 11px;
                padding: 0 13px;
                font-family: Segoe UI;
                font-size: 12px;
            }
            QLineEdit:focus {
                border: 1px solid rgba(163, 230, 53, 150);
            }
        """
        self._in_err_css = """
            QLineEdit {
                background-color: rgba(12, 13, 17, 195);
                color: #FFFFFF;
                border: 1px solid #F87171;
                border-radius: 11px;
                padding: 0 13px;
                font-family: Segoe UI;
                font-size: 12px;
            }
        """

        self.user_ed = QLineEdit()
        self.user_ed.setPlaceholderText("Имя пользователя аккаунта (логин)")
        self.user_ed.setFixedHeight(38)
        self.user_ed.setStyleSheet(self._in_css)
        self.user_ed.textEdited.connect(self._on_user_edited)
        lay.addWidget(self.user_ed)

        self.pass_ed = QLineEdit()
        self.pass_ed.setPlaceholderText("Пароль аккаунта")
        self.pass_ed.setEchoMode(QLineEdit.Password)
        self.pass_ed.setFixedHeight(38)
        self.pass_ed.setStyleSheet(self._in_css)
        lay.addWidget(self.pass_ed)

        self.srv_pass_ed = QLineEdit()
        self.srv_pass_ed.setPlaceholderText("Пароль сервера (оставьте пустым, если не нужен)")
        self.srv_pass_ed.setEchoMode(QLineEdit.Password)
        self.srv_pass_ed.setFixedHeight(38)
        self.srv_pass_ed.setStyleSheet(self._in_css)
        lay.addWidget(self.srv_pass_ed)

        # Блок переключателей
        opts_box = QFrame()
        opts_box.setStyleSheet("""
            QFrame {
                background-color: rgba(255, 255, 255, 8);
                border: 1px solid rgba(255, 255, 255, 16);
                border-radius: 14px;
            }
        """)
        opts_lay = QVBoxLayout(opts_box)
        opts_lay.setContentsMargins(14, 10, 14, 10)
        opts_lay.setSpacing(8)

        r_row = QHBoxLayout()
        r_lbl = QLabel("Использовать Steam Relay (для текущего аккаунта)")
        r_lbl.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        r_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none; background: transparent;")
        self.relay_sw = MatteSwitch(False)
        r_row.addWidget(r_lbl, 1)
        r_row.addWidget(self.relay_sw)
        opts_lay.addLayout(r_row)

        p_row = QHBoxLayout()
        p_lbl = QLabel("Открывать лаунчер вместо оптимизатора")
        p_lbl.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        p_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none; background: transparent;")
        self.priority_sw = MatteSwitch(bool(cfg.get("launcher_priority", False)))
        p_row.addWidget(p_lbl, 1)
        p_row.addWidget(self.priority_sw)
        opts_lay.addLayout(p_row)

        a_row = QHBoxLayout()
        a_row = QHBoxLayout()
        a_lbl = QLabel("Автозапуск лаунчера при включении ПК")
        a_lbl.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        a_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none; background: transparent;")
        self.autostart_sw = MatteSwitch(bool(cfg.get("autostart_launcher", False)))
        a_row.addWidget(a_lbl, 1)
        a_row.addWidget(self.autostart_sw)
        opts_lay.addLayout(a_row)

        self._cfg_ref = cfg
        sc_row = QHBoxLayout()
        sc_lbl = QLabel("Ярлык на рабочем столе")
        sc_lbl.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        sc_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none; background: transparent;")
        self.shortcut_btn = QPushButton()
        self.shortcut_btn.setFixedHeight(28)
        self.shortcut_btn.setFocusPolicy(Qt.NoFocus)
        self.shortcut_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.shortcut_btn.clicked.connect(self._toggle_desktop_shortcut)
        sc_row.addWidget(sc_lbl, 1)
        sc_row.addWidget(self.shortcut_btn)
        opts_lay.addLayout(sc_row)
        self._refresh_shortcut_btn()

        lay.addWidget(opts_box)

        # Нижние кнопки (без увеличения и яркой подсветки при выделении)
        btns = QHBoxLayout()
        btns.setSpacing(10)

        b_cancel = QPushButton("Отмена")
        b_cancel.setFixedHeight(40)
        b_cancel.setFocusPolicy(Qt.NoFocus)
        b_cancel.setCursor(QCursor(Qt.PointingHandCursor))
        b_cancel.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 14);
                color: #E4E4E7;
                border: 1px solid rgba(255, 255, 255, 24);
                border-radius: 12px;
                font-weight: 600;
                outline: none;
            }
        """)
        b_cancel.clicked.connect(self.reject)

        b_ok = QPushButton("▶  Сохранить и войти" if launch_after else "✓  Сохранить")
        b_ok.setFixedHeight(40)
        b_ok.setFocusPolicy(Qt.NoFocus)
        b_ok.setCursor(QCursor(Qt.PointingHandCursor))
        b_ok.setStyleSheet(f"""
            QPushButton {{
                background-color: rgba(163, 230, 53, 215);
                color: #141416;
                border: 1px solid rgba(255, 255, 255, 45);
                border-radius: 12px;
                font-weight: 700;
                outline: none;
            }}
        """)
        b_ok.clicked.connect(self._save)

        btns.addWidget(b_cancel, 1)
        btns.addWidget(b_ok, 1)
        lay.addLayout(btns)

        self._rebuild_combo()
        self._load_fields_from_current()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._faded_in:
            self._faded_in = True
            self.setWindowOpacity(0.0)
            self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
            self._fade_anim.setDuration(220)
            self._fade_anim.setStartValue(0.0)
            self._fade_anim.setEndValue(1.0)
            self._fade_anim.setEasingCurve(QEasingCurve.OutCubic)
            self._fade_anim.start()

    def _sync_current_fields(self):
        if 0 <= self._cur_idx < len(self._accounts):
            self._accounts[self._cur_idx]["user"] = self.user_ed.text().strip()
            self._accounts[self._cur_idx]["pass"] = self.pass_ed.text()
            self._accounts[self._cur_idx]["srv_pass"] = self.srv_pass_ed.text()
            self._accounts[self._cur_idx]["relay"] = self.relay_sw.isChecked()

    def _load_fields_from_current(self):
        self._syncing = True
        acc = self._accounts[self._cur_idx]
        self.user_ed.setStyleSheet(self._in_css)
        self.user_ed.setText(acc["user"])
        self.pass_ed.setText(acc["pass"])
        self.srv_pass_ed.setText(acc["srv_pass"])
        self.relay_sw.setChecked(bool(acc["relay"]), emit=False)
        self._syncing = False

    def _rebuild_combo(self):
        self._syncing = True
        self.acc_combo.clear()
        for i, acc in enumerate(self._accounts):
            lbl = acc["user"] if acc["user"] else f"Новый аккаунт #{i + 1}"
            self.acc_combo.addItem(lbl)
        self.acc_combo.setCurrentIndex(self._cur_idx)
        self._syncing = False

    def _on_account_selected(self, idx):
        if self._syncing or idx < 0 or idx >= len(self._accounts):
            return
        self._sync_current_fields()
        self._cur_idx = idx
        self._load_fields_from_current()

    def _on_user_edited(self, text):
        if self._syncing:
            return
        self.user_ed.setStyleSheet(self._in_css)
        clean = text.strip()
        if 0 <= self._cur_idx < len(self._accounts):
            self._accounts[self._cur_idx]["user"] = clean
            self.acc_combo.setItemText(
                self._cur_idx,
                clean if clean else f"Новый аккаунт #{self._cur_idx + 1}",
            )

    def _add_account(self):
        self._sync_current_fields()
        self._accounts.append({"user": "", "pass": "", "srv_pass": "", "relay": False})
        self._cur_idx = len(self._accounts) - 1
        self._rebuild_combo()
        self._load_fields_from_current()
        self.user_ed.setFocus()

    def _delete_account(self):
        if len(self._accounts) <= 1:
            self._accounts = [{"user": "", "pass": "", "srv_pass": "", "relay": False}]
            self._cur_idx = 0
        else:
            self._accounts.pop(self._cur_idx)
            self._cur_idx = min(self._cur_idx, len(self._accounts) - 1)
        self._rebuild_combo()
        self._load_fields_from_current()

    def _refresh_shortcut_btn(self):
        exists = bool(find_existing_desktop_shortcut(self._cfg_ref))
        if exists:
            self.shortcut_btn.setText("✓ Создан · Удалить")
            self.shortcut_btn.setStyleSheet("""
                QPushButton {
                    background-color: rgba(52, 211, 153, 28);
                    color: #6EE7B7;
                    border: 1px solid rgba(52, 211, 153, 75);
                    border-radius: 8px;
                    font-size: 11px;
                    font-weight: 700;
                    padding: 0 10px;
                    outline: none;
                }
            """)
        else:
            self.shortcut_btn.setText("★ Создать ярлык")
            self.shortcut_btn.setStyleSheet("""
                QPushButton {
                    background-color: rgba(255, 255, 255, 16);
                    color: #FFFFFF;
                    border: 1px solid rgba(255, 255, 255, 28);
                    border-radius: 8px;
                    font-size: 11px;
                    font-weight: 700;
                    padding: 0 10px;
                    outline: none;
                }
            """)

    def _toggle_desktop_shortcut(self):
        if find_existing_desktop_shortcut(self._cfg_ref):
            remove_desktop_shortcut(self._cfg_ref)
            self._cfg_ref["desktop_shortcut_path"] = ""
            self._cfg_ref["desktop_shortcut_asked"] = True
            save_config(self._cfg_ref)
        else:
            ok, res = create_desktop_shortcut()
            self._cfg_ref["desktop_shortcut_asked"] = True
            self._cfg_ref["desktop_shortcut_declined"] = False
            if ok:
                self._cfg_ref["desktop_shortcut_path"] = res
                save_config(self._cfg_ref)
            else:
                CleanDialog(self, "Не удалось создать ярлык", str(res), ok_text="Понятно").exec()
        self._refresh_shortcut_btn()

    def _save(self):
        self._sync_current_fields()
        cur_user = self._accounts[self._cur_idx]["user"].strip()
        if self._launch_after and not cur_user:
            self.user_ed.setStyleSheet(self._in_err_css)
            self.user_ed.setFocus()
            return

        dedup = []
        seen = {}
        for acc in self._accounts:
            u = acc["user"].strip()
            if not u:
                continue
            key = u.lower()
            entry = {
                "user": u,
                "pass": acc["pass"],
                "srv_pass": acc["srv_pass"],
                "relay": bool(acc["relay"]),
            }
            if key in seen:
                dedup[seen[key]] = entry
            else:
                seen[key] = len(dedup)
                dedup.append(entry)

        active_user = cur_user if cur_user else (dedup[0]["user"] if dedup else "")
        self._result_values = {
            "accounts": dedup,
            "active_user": active_user,
            "launcher_priority": self.priority_sw.isChecked(),
            "autostart_launcher": self.autostart_sw.isChecked(),
        }
        self.accept()

    def get_values(self):
        return getattr(self, "_result_values", {
            "accounts": [],
            "active_user": "",
            "launcher_priority": self.priority_sw.isChecked(),
            "autostart_launcher": self.autostart_sw.isChecked(),
        })


class ProfileDetailsDialog(QDialog):
    """Окно полной сводки активных настроек текущего профиля."""
    def __init__(self, parent, report_text):
        super().__init__(parent)
        self.report_text = report_text
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        card = QFrame()
        card.setMinimumWidth(540)
        card.setMaximumWidth(640)
        card.setMinimumHeight(460)
        card.setStyleSheet(f"QFrame {{ background-color: {BG_RAIL}; border: 1.5px solid {BORDER_LIGHT}; border-radius: 18px; }}")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(30)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 195))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)

        hdr = QHBoxLayout()
        t_lbl = QLabel("Текущий профиль — все настройки")
        t_lbl.setFont(QFont("Segoe UI", 13, QFont.Bold))
        t_lbl.setStyleSheet(f"color: {ACCENT_YELLOW}; border: none; background: transparent;")
        hdr.addWidget(t_lbl, 1)

        x_btn = QPushButton("✕")
        x_btn.setFixedSize(28, 28)
        x_btn.setCursor(QCursor(Qt.PointingHandCursor))
        x_btn.setStyleSheet(
            f"QPushButton {{ background-color: {BG_CARD}; color: {TEXT_MAIN}; border: none; border-radius: 14px; font-weight: 700; }}"
            f"QPushButton:hover {{ background-color: {ACCENT_RED}; color: #141416; }}"
        )
        x_btn.clicked.connect(self.accept)
        hdr.addWidget(x_btn)
        lay.addLayout(hdr)

        box = QPlainTextEdit()
        box.setReadOnly(True)
        box.setPlainText(report_text)
        box.setFont(QFont("Consolas", 9))
        box.setStyleSheet(
            f"QPlainTextEdit {{ background-color: {BG_INPUT}; color: #E4E4E7; "
            f"border: 1px solid {BORDER_SOFT}; border-radius: 12px; padding: 12px; }}"
            "QScrollBar:vertical { background: transparent; width: 6px; }"
            "QScrollBar::handle:vertical { background: rgba(255,255,255,45); border-radius: 3px; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
        )
        lay.addWidget(box, 1)

        btns = QHBoxLayout()
        btns.setSpacing(10)

        self.copy_btn = QPushButton("Скопировать сводку")
        self.copy_btn.setFixedHeight(38)
        self.copy_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.copy_btn.setStyleSheet(
            f"QPushButton {{ background-color: {ACCENT_YELLOW}; color: #141416; border: none; border-radius: 10px; font-weight: 700; }}"
            "QPushButton:hover { background-color: #BEF264; }"
        )
        self.copy_btn.clicked.connect(self._copy)
        btns.addWidget(self.copy_btn, 1)

        ok_btn = QPushButton("Закрыть")
        ok_btn.setFixedHeight(38)
        ok_btn.setCursor(QCursor(Qt.PointingHandCursor))
        ok_btn.setStyleSheet(
            "QPushButton { background-color: #FFFFFF; color: #141416; border: none; border-radius: 10px; font-weight: 700; }"
            "QPushButton:hover { background-color: #E4E4E7; }"
        )
        ok_btn.clicked.connect(self.accept)
        btns.addWidget(ok_btn, 1)
        lay.addLayout(btns)

    def _copy(self):
        QApplication.clipboard().setText(self.report_text)
        self.copy_btn.setText("Скопировано ✓")
        QTimer.singleShot(1800, lambda: self.copy_btn.setText("Скопировать сводку"))


class DesktopShortcutDialog(QDialog):
    """Умный запрос ярлыка на Рабочий стол (1 раз или при пропаже, с кнопкой 'Мне не нужен значок')."""
    def __init__(self, parent, was_lost=False):
        super().__init__(parent)
        self.choice = "later"
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        card = QFrame()
        card.setMinimumWidth(440)
        card.setMaximumWidth(510)
        card.setStyleSheet(f"QFrame {{ background-color: {BG_RAIL}; border: 1px solid {BORDER_LIGHT}; border-radius: 18px; }}")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(30)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 190))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)

        t_lbl = QLabel("Восстановить ярлык на Рабочем столе?" if was_lost else "Создать ярлык на Рабочем столе?")
        t_lbl.setFont(QFont("Segoe UI", 13, QFont.Bold))
        t_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")
        lay.addWidget(t_lbl)

        desc = (
            "Ранее созданный ярлык HATElove_optimizator не найден на Рабочем столе.\n"
            f"Создать новый ярлык с иконкой приложения и рабочей папкой {APP_DIR}?"
            if was_lost else
            "Добавить удобный ярлык HATElove_optimizator.exe на Рабочий стол?\n"
            f"Ярлык будет запускать утилиту с иконкой приложения из папки:\n{APP_DIR}"
        )
        b_lbl = QLabel(desc)
        b_lbl.setFont(QFont("Segoe UI", 9))
        b_lbl.setStyleSheet(f"color: {TEXT_SUB}; border: none;")
        b_lbl.setWordWrap(True)
        lay.addWidget(b_lbl)

        btn_create = QPushButton("★  Создать ярлык")
        btn_create.setFixedHeight(40)
        btn_create.setCursor(QCursor(Qt.PointingHandCursor))
        btn_create.setStyleSheet(
            f"QPushButton {{ background-color: {ACCENT_YELLOW}; color: #141416; border: none; border-radius: 10px; font-weight: 700; font-size: 12px; }}"
            "QPushButton:hover { background-color: #BEF264; }"
        )
        btn_create.clicked.connect(lambda: self._pick("create"))
        lay.addWidget(btn_create)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        btn_later = QPushButton("Не сейчас")
        btn_later.setFixedHeight(36)
        btn_later.setCursor(QCursor(Qt.PointingHandCursor))
        btn_later.setStyleSheet(
            f"QPushButton {{ background-color: {BG_CARD}; color: {TEXT_MAIN}; border: none; border-radius: 10px; font-weight: 600; font-size: 11px; }}"
            f"QPushButton:hover {{ background-color: {BG_CARD_ALT}; }}"
        )
        btn_later.clicked.connect(lambda: self._pick("later"))

        btn_never = QPushButton("Мне не нужен значок")
        btn_never.setFixedHeight(36)
        btn_never.setCursor(QCursor(Qt.PointingHandCursor))
        btn_never.setStyleSheet(
            f"QPushButton {{ background-color: {BG_CARD}; color: {TEXT_SUB}; border: none; border-radius: 10px; font-weight: 600; font-size: 11px; }}"
            f"QPushButton:hover {{ background-color: {BG_CARD_ALT}; color: #FFFFFF; }}"
        )
        btn_never.clicked.connect(lambda: self._pick("decline"))

        row2.addWidget(btn_later, 1)
        row2.addWidget(btn_never, 1)
        lay.addLayout(row2)

    def _pick(self, mode):
        self.choice = mode
        self.accept()


class FullRestoreDialog(QDialog):
    """Окно полного восстановления («Откат в сток») с тумблерами выбора компонентов и защитой Steam/PATH."""
    def __init__(self, parent, pz_dir, cfg):
        super().__init__(parent)
        self.pz_dir = pz_dir
        self.cfg = cfg
        self.selected_opts = None
        self.switches = {}
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)

        has_opt_bak = bool(_find_latest_backup(OPTIONS_PATH))
        has_jvm_bak = bool(pz_dir and _find_latest_backup(os.path.join(pz_dir, "ProjectZomboid64.json")))
        has_pzo = is_pzopt_present(pz_dir) or os.path.isdir(os.path.join(ZOMBOID_USER_DIR, "pzopt"))
        has_hl = is_hatelove_agent_present(pz_dir) or os.path.isfile(HATELOVE_AGENT_LOG_PATH)
        has_zb = is_zombiebuddy_present(pz_dir)
        has_vp_bak = any(
            "viewpoint" in fn.lower() and fn.lower().endswith(".bak")
            for _, _, fs in os.walk(ZOMBOID_USER_DIR) for fn in fs
        ) if os.path.isdir(ZOMBOID_USER_DIR) else False
        has_reshade = bool(pz_dir and any(
            os.path.isfile(os.path.join(pz_dir, f)) for f in ("opengl32.dll", "ReShade.ini", "Valentin_Shader.ini")
        ))
        has_steam = has_hatelove_in_steam_launch()
        has_shortcut = bool(find_existing_desktop_shortcut(cfg))
        self._active_agents = has_java_agents_in_json(pz_dir)
        self._steam_running = is_process_running({"steam.exe"})

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        card = QFrame()
        card.setMinimumWidth(530)
        card.setMaximumWidth(610)
        card.setStyleSheet(f"QFrame {{ background-color: {BG_RAIL}; border: 1.5px solid {BORDER_LIGHT}; border-radius: 18px; }}")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(30)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 195))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(10)

        t_lbl = QLabel("Полное восстановление («Откат в сток»)")
        t_lbl.setFont(QFont("Segoe UI", 13, QFont.Bold))
        t_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")
        lay.addWidget(t_lbl)

        sub = QLabel("Выберите тумблерами, какие изменения и моды нужно откатить или удалить:")
        sub.setFont(QFont("Segoe UI", 9))
        sub.setStyleSheet(f"color: {TEXT_SUB}; border: none;")
        lay.addWidget(sub)

        rows_spec = [
            ("restore_backups", "Восстановить options.ini и ProjectZomboid64.json из .bak",
             "найдены .bak" if (has_opt_bak or has_jvm_bak) else "очистка JVM-флагов", True, True),
            ("remove_pzopt", "Удалить PZ_Optimization (агент, классы и конфиги)",
             "найдено" if has_pzo else "не найдено", has_pzo, False),
            ("remove_hatelove_agent", "Удалить HATElove Agent (hatelove-agent.jar, лог и DXT-кэш)",
             "найдено" if has_hl else "не найдено", has_hl, False),
            ("remove_viewpoint_zb", "Удалить Viewpoint (.bak) и ZombieBuddy",
             "найдено" if (has_zb or has_vp_bak) else "не найдено", (has_zb or has_vp_bak), False),
            ("remove_reshade", "Удалить ReShade и шейдер Valentin_Shader.ini",
             "найдено" if has_reshade else "не найдено", has_reshade, False),
            ("clean_steam", "Очистить параметры запуска HATElove_optimizator в Steam",
             "найдено в Steam" if has_steam else "не найдено", has_steam, False),
            ("remove_shortcut", "Удалить ярлык с Рабочего стола",
             "найдено" if has_shortcut else "не найдено", has_shortcut, False),
        ]

        for key, title, st_txt, found, default_on in rows_spec:
            row_box = QFrame()
            row_box.setStyleSheet(f"QFrame {{ background-color: {BG_CARD}; border: 1px solid {BORDER_SOFT}; border-radius: 12px; }}")
            rl = QHBoxLayout(row_box)
            rl.setContentsMargins(12, 8, 12, 8)
            rl.setSpacing(10)

            col = QVBoxLayout()
            col.setSpacing(1)
            tl = QLabel(title)
            tl.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
            tl.setStyleSheet(f"color: {TEXT_MAIN}; border: none; background: transparent;")
            sl = QLabel(f"Статус: {st_txt}")
            sl.setFont(QFont("Consolas", 8))
            sl.setStyleSheet(f"color: {ACCENT_MINT if found else TEXT_DIM}; border: none; background: transparent;")
            col.addWidget(tl)
            col.addWidget(sl)
            rl.addLayout(col, 1)

            sw = MatteSwitch(default_on)
            sw.setEnabled(found or key == "restore_backups")
            sw.toggled.connect(self._update_warnings)
            self.switches[key] = sw
            rl.addWidget(sw)
            lay.addWidget(row_box)

        self.steam_warn = QLabel(
            "⚠ Обнаружен запущенный Steam! Закройте Steam полностью перед очисткой localconfig.vdf, "
            "иначе клиент при выходе вернёт старые параметры запуска обратно."
        )
        self.steam_warn.setFont(QFont("Segoe UI", 8, QFont.Bold))
        self.steam_warn.setWordWrap(True)
        self.steam_warn.setStyleSheet(
            f"background-color: rgba(249, 115, 22, 30); color: {ACCENT_ORANGE}; "
            "border: 1px solid rgba(249, 115, 22, 95); border-radius: 10px; padding: 8px 10px;"
        )
        self.steam_warn.hide()
        lay.addWidget(self.steam_warn)

        self.bat_box = QFrame()
        self.bat_box.setStyleSheet(
            f"QFrame {{ background-color: rgba(248, 113, 113, 22); border: 1px solid {ACCENT_RED}; border-radius: 12px; }}"
        )
        bl = QHBoxLayout(self.bat_box)
        bl.setContentsMargins(12, 8, 12, 8)
        bl.setSpacing(10)
        self.bat_lbl = QLabel(
            "⚠ В ProjectZomboid64.json остаются Java-агенты — без обёртчика в Steam игра может не запуститься из-за PATH.\n"
            "Создать run_pz_clean.bat в папке игры (добавит jre64\\bin в PATH)?"
        )
        self.bat_lbl.setFont(QFont("Segoe UI", 8, QFont.DemiBold))
        self.bat_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none; background: transparent;")
        self.bat_lbl.setWordWrap(True)
        self.clean_bat_sw = MatteSwitch(True)
        bl.addWidget(self.bat_lbl, 1)
        bl.addWidget(self.clean_bat_sw)
        self.bat_box.hide()
        lay.addWidget(self.bat_box)

        btns = QHBoxLayout()
        btns.setSpacing(10)
        b_cancel = QPushButton("Отмена")
        b_cancel.setFixedHeight(38)
        b_cancel.setCursor(QCursor(Qt.PointingHandCursor))
        b_cancel.setStyleSheet(
            f"QPushButton {{ background-color: {BG_CARD}; color: {TEXT_MAIN}; border: none; border-radius: 10px; font-weight: 600; }}"
            f"QPushButton:hover {{ background-color: {BG_CARD_ALT}; }}"
        )
        b_cancel.clicked.connect(self.reject)

        b_go = QPushButton("Выполнить откат")
        b_go.setFixedHeight(38)
        b_go.setCursor(QCursor(Qt.PointingHandCursor))
        b_go.setStyleSheet(
            f"QPushButton {{ background-color: {ACCENT_RED}; color: #141416; border: none; border-radius: 10px; font-weight: 700; }}"
            "QPushButton:hover { background-color: #FCA5A5; }"
        )
        b_go.clicked.connect(self._confirm)
        btns.addWidget(b_cancel, 1)
        btns.addWidget(b_go, 1)
        lay.addLayout(btns)

        self._update_warnings()

    def _remaining_agents(self):
        rem = list(self._active_agents)
        if self.switches["remove_pzopt"].isChecked() and "PZ_Optimization" in rem:
            rem.remove("PZ_Optimization")
        if self.switches["remove_hatelove_agent"].isChecked() and "HATElove_Agent" in rem:
            rem.remove("HATElove_Agent")
        if self.switches["remove_viewpoint_zb"].isChecked() and "ZombieBuddy" in rem:
            rem.remove("ZombieBuddy")
        return rem

    def _update_warnings(self):
        clean_steam = self.switches["clean_steam"].isChecked()
        self.steam_warn.setVisible(clean_steam and self._steam_running)
        rem = self._remaining_agents()
        need_bat = bool(clean_steam and rem)
        self.bat_box.setVisible(need_bat)
        if need_bat:
            self.bat_lbl.setText(
                f"⚠ Остаются активные Java-агенты ({', '.join(rem)}) — без обёртчика в Steam игра может не запуститься из-за PATH.\n"
                "Создать run_pz_clean.bat в папке игры (добавит jre64\\bin в PATH)?"
            )
        self.adjustSize()

    def _confirm(self):
        self.selected_opts = {k: sw.isChecked() for k, sw in self.switches.items()}
        self.selected_opts["create_clean_bat"] = bool(self.bat_box.isVisible() and self.clean_bat_sw.isChecked())
        self.accept()


class ViewpointSubscribeDialog(QDialog):
    """Пошаговое окно для новичков: открывает Viewpoint/ZombieBuddy в Steam и само отслеживает скачивание."""
    def __init__(self, parent, pz_dir, need_vp=True, need_zb=False):
        super().__init__(parent)
        self.pz_dir = pz_dir
        self.need_vp = need_vp
        self.need_zb = need_zb
        self.vp_found = not need_vp
        self.zb_found = not need_zb
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        card = QFrame()
        card.setMinimumWidth(480)
        card.setMaximumWidth(560)
        card.setStyleSheet(f"QFrame {{ background-color: {BG_RAIL}; border: 1.5px solid {ACCENT_YELLOW}; border-radius: 18px; }}")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(30)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 195))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)

        t_lbl = QLabel("Подключение Project Viewpoint в Steam Workshop")
        t_lbl.setFont(QFont("Segoe UI", 13, QFont.Bold))
        t_lbl.setStyleSheet(f"color: {ACCENT_YELLOW}; border: none;")
        lay.addWidget(t_lbl)

        b_lbl = QLabel(
            "Движок ZombieBuddy уже установлен, но сам мод Project Viewpoint скачивается только из Steam Workshop.\n\n"
            "1. Нажмите кнопку ниже — откроется страница мода прямо в Steam.\n"
            "2. Нажмите там зелёную кнопку «Подписаться» и подождите 5–10 секунд.\n"
            "3. Лаунчер сам увидит скачанный мод, включит его в игре и накатит готовый пресет от Валентина."
        )
        b_lbl.setFont(QFont("Segoe UI", 9))
        b_lbl.setStyleSheet(f"color: {TEXT_SUB}; border: none;")
        b_lbl.setWordWrap(True)
        lay.addWidget(b_lbl)

        self.status_lbl = QLabel("Ожидание загрузки из Steam Workshop...")
        self.status_lbl.setFont(QFont("Consolas", 9, QFont.Bold))
        self.status_lbl.setStyleSheet(f"color: {ACCENT_ORANGE}; border: none;")
        lay.addWidget(self.status_lbl)

        if need_vp:
            btn_vp = QPushButton("★  Открыть Project Viewpoint в Steam (ID 3809306528)")
            btn_vp.setFixedHeight(40)
            btn_vp.setCursor(QCursor(Qt.PointingHandCursor))
            btn_vp.setStyleSheet(
                f"QPushButton {{ background-color: {ACCENT_YELLOW}; color: #141416; border: none; border-radius: 10px; font-weight: 700; font-size: 12px; }}"
                "QPushButton:hover { background-color: #BEF264; }"
            )
            btn_vp.clicked.connect(lambda: webbrowser.open(f"steam://url/CommunityFilePage/{VIEWPOINT_WORKSHOP_ID}"))
            lay.addWidget(btn_vp)

        if need_zb:
            btn_zb = QPushButton("Открыть ZombieBuddy в Steam (ID 3619862853)")
            btn_zb.setFixedHeight(36)
            btn_zb.setCursor(QCursor(Qt.PointingHandCursor))
            btn_zb.setStyleSheet(
                "QPushButton { background-color: #FFFFFF; color: #141416; border: none; border-radius: 10px; font-weight: 700; font-size: 11px; }"
                "QPushButton:hover { background-color: #E4E4E7; }"
            )
            btn_zb.clicked.connect(lambda: webbrowser.open(f"steam://url/CommunityFilePage/{ZOMBIEBUDDY_WORKSHOP_ID}"))
            lay.addWidget(btn_zb)

        row_end = QHBoxLayout()
        row_end.setSpacing(8)
        btn_chk = QPushButton("Проверить сейчас")
        btn_chk.setFixedHeight(36)
        btn_chk.setCursor(QCursor(Qt.PointingHandCursor))
        btn_chk.setStyleSheet(
            f"QPushButton {{ background-color: {BG_CARD}; color: {TEXT_MAIN}; border: none; border-radius: 10px; font-weight: 600; }}"
            f"QPushButton:hover {{ background-color: {BG_CARD_ALT}; }}"
        )
        btn_chk.clicked.connect(self._poll_mods)

        btn_skip = QPushButton("Продолжить без ожидания")
        btn_skip.setFixedHeight(36)
        btn_skip.setCursor(QCursor(Qt.PointingHandCursor))
        btn_skip.setStyleSheet(
            f"QPushButton {{ background-color: {BG_CARD}; color: {TEXT_SUB}; border: none; border-radius: 10px; font-weight: 600; }}"
            f"QPushButton:hover {{ background-color: {BG_CARD_ALT}; color: #FFFFFF; }}"
        )
        btn_skip.clicked.connect(self.reject)
        row_end.addWidget(btn_chk, 1)
        row_end.addWidget(btn_skip, 1)
        lay.addLayout(row_end)

        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll_mods)
        self._poll_timer.start(2000)

    def _poll_mods(self):
        if self.need_vp and find_viewpoint_workshop_mod_dir(self.pz_dir):
            self.vp_found = True
        if self.need_zb and find_zombiebuddy_workshop_mod_dir(self.pz_dir):
            self.zb_found = True
        if self.vp_found and self.zb_found:
            self._poll_timer.stop()
            self.status_lbl.setText("✓ Моды найдены! Продолжаем установку...")
            self.status_lbl.setStyleSheet(f"color: {ACCENT_MINT}; border: none;")
            QTimer.singleShot(500, self.accept)
        else:
            missing = []
            if not self.vp_found:
                missing.append("Viewpoint (3809306528)")
            if not self.zb_found:
                missing.append("ZombieBuddy (3619862853)")
            self.status_lbl.setText(f"Ожидаем загрузку из Steam: {', '.join(missing)}")

    def closeEvent(self, event):
        self._poll_timer.stop()
        super().closeEvent(event)


class AutoTuneDialog(QDialog):
    def __init__(self, parent, specs):
        super().__init__(parent)
        self.choice = None
        self.install_pzopt = True
        self.install_viewpoint_zb = False
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        card = QFrame()
        card.setMinimumWidth(470)
        card.setMaximumWidth(550)
        card.setStyleSheet(f"QFrame {{ background-color: {BG_RAIL}; border: 1px solid {BORDER_LIGHT}; border-radius: 18px; }}")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(30)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 190))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)

        t_lbl = QLabel("Автоматическая настройка")
        t_lbl.setFont(QFont("Segoe UI", 13, QFont.Bold))
        t_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")
        lay.addWidget(t_lbl)

        vram_txt = f" ({specs['vram_gb']} ГБ)" if specs.get("vram_gb") else ""
        hw_txt = (
            f"Система: {specs['tier']} ({specs['phys_cores']} ядер, {specs['ram_gb']} ГБ ОЗУ, {specs['hz']} Гц)\n"
            f"Видеокарта: {specs['gpu_name']}{vram_txt}\n\n"
            "Выберите стиль оптимизации:\n"
            "• Максимально-производительный — максимум FPS для серверных сборок, без лишних нагрузок и с автоподбором ОЗУ/текстур.\n"
            "• Комфортный — свободнее камера и зум, мягче графика и баланс под ваше железо."
        )
        b_lbl = QLabel(hw_txt)
        b_lbl.setFont(QFont("Segoe UI", 9))
        b_lbl.setStyleSheet(f"color: {TEXT_SUB}; border: none;")
        b_lbl.setWordWrap(True)
        lay.addWidget(b_lbl)

        pzo_box = QFrame()
        pzo_box.setStyleSheet(f"QFrame {{ background-color: {BG_CARD}; border: 1px solid {BORDER_SOFT}; border-radius: 12px; }}")
        pzo_row = QHBoxLayout(pzo_box)
        pzo_row.setContentsMargins(12, 8, 12, 8)
        pzo_row.setSpacing(8)
        pzo_lbl = QLabel("Установить / обновить PZ_Optimization\n(актуальная версия + пресет HATELOVE_OPTIMIZATION)")
        pzo_lbl.setFont(QFont("Segoe UI", 8, QFont.DemiBold))
        pzo_lbl.setStyleSheet(f"color: {ACCENT_MINT}; border: none; background: transparent;")
        self.pzopt_sw = MatteSwitch(True)
        pzo_row.addWidget(pzo_lbl, 1)
        pzo_row.addWidget(self.pzopt_sw)
        lay.addWidget(pzo_box)

        zb_box = QFrame()
        zb_box.setStyleSheet(f"QFrame {{ background-color: {BG_CARD}; border: 1px solid {BORDER_SOFT}; border-radius: 12px; }}")
        zb_row = QHBoxLayout(zb_box)
        zb_row.setContentsMargins(12, 8, 12, 8)
        zb_row.setSpacing(8)
        zb_lbl = QLabel("Установить / обновить ZombieBuddy + Viewpoint (нестабильно)\n(рекомендуется играть без них — возможны вылеты и просадки FPS)")
        zb_lbl.setFont(QFont("Segoe UI", 8, QFont.DemiBold))
        zb_lbl.setStyleSheet(f"color: {ACCENT_ORANGE}; border: none; background: transparent;")
        self.zb_vp_sw = MatteSwitch(False)
        zb_row.addWidget(zb_lbl, 1)
        zb_row.addWidget(self.zb_vp_sw)
        lay.addWidget(zb_box)

        self.zb_warn_lbl = QLabel(
            "⚠ Внимание: ZombieBuddy + Viewpoint работают экспериментально — система может работать нестабильно "
            "(вылеты, баги интерфейса, просадки FPS). Рекомендуется оставить выключенным."
        )
        self.zb_warn_lbl.setFont(QFont("Segoe UI", 8, QFont.Bold))
        self.zb_warn_lbl.setWordWrap(True)
        self.zb_warn_lbl.setStyleSheet(
            f"background-color: rgba(249, 115, 22, 28); color: {ACCENT_ORANGE}; "
            "border: 1px solid rgba(249, 115, 22, 95); border-radius: 10px; padding: 7px 10px;"
        )
        self.zb_warn_lbl.hide()
        self.zb_vp_sw.toggled.connect(self._on_zb_vp_toggled)
        lay.addWidget(self.zb_warn_lbl)

        btn_max = QPushButton("⚡  Максимально-производительный")
        btn_max.setFixedHeight(40)
        btn_max.setCursor(QCursor(Qt.PointingHandCursor))
        btn_max.setStyleSheet(f"QPushButton {{ background-color: {ACCENT_YELLOW}; color: #141416; border: none; border-radius: 10px; font-weight: 700; font-size: 12px; }} QPushButton:hover {{ background-color: #BEF264; }}")
        btn_max.clicked.connect(lambda: self._pick("max_fps"))
        lay.addWidget(btn_max)

        btn_comf = QPushButton("✦  Комфортный")
        btn_comf.setFixedHeight(40)
        btn_comf.setCursor(QCursor(Qt.PointingHandCursor))
        btn_comf.setStyleSheet("QPushButton { background-color: #FFFFFF; color: #141416; border: none; border-radius: 10px; font-weight: 700; font-size: 12px; } QPushButton:hover { background-color: #E4E4E7; }")
        btn_comf.clicked.connect(lambda: self._pick("comfort"))
        lay.addWidget(btn_comf)

        btn_cancel = QPushButton("Отмена")
        btn_cancel.setFixedHeight(34)
        btn_cancel.setCursor(QCursor(Qt.PointingHandCursor))
        btn_cancel.setStyleSheet(f"QPushButton {{ background-color: {BG_CARD}; color: {TEXT_SUB}; border: none; border-radius: 10px; font-weight: 600; }} QPushButton:hover {{ background-color: {BG_CARD_ALT}; color: #FFFFFF; }}")
        btn_cancel.clicked.connect(self.reject)
        lay.addWidget(btn_cancel)

    def _on_zb_vp_toggled(self, checked):
        self.zb_warn_lbl.setVisible(bool(checked))
        self.adjustSize()

    def _pick(self, mode):
        if self.zb_vp_sw.isChecked():
            warn = CleanDialog(
                self,
                "⚠ Предупреждение: ZombieBuddy + Viewpoint",
                "Связка ZombieBuddy и Project Viewpoint может работать нестабильно — возможны вылеты, "
                "просадки FPS и баги отображения интерфейса.\n\n"
                "Рекомендуется играть без неё. Всё равно установить Viewpoint?",
                ok_text="Всё равно установить",
                cancel_text="Отключить Viewpoint",
            )
            if warn.exec() != QDialog.Accepted:
                self.zb_vp_sw.setChecked(False, emit=True)
                return
        self.choice = mode
        self.install_pzopt = self.pzopt_sw.isChecked()
        self.install_viewpoint_zb = self.zb_vp_sw.isChecked()
        self.accept()

class MatteSwitch(QWidget):
    toggled = Signal(bool)

    def __init__(self, checked=False):
        super().__init__()
        self.setFixedSize(44, 24)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self._checked = bool(checked)

    def set_scale(self, scale):
        s = max(0.72, min(1.0, float(scale)))
        self.setFixedSize(max(32, int(round(44 * s))), max(18, int(round(24 * s))))
        self.update()

    def isChecked(self):
        return self._checked

    def setChecked(self, val, emit=False):
        val = bool(val)
        if self._checked != val:
            self._checked = val
            self.update()
            if emit:
                self.toggled.emit(val)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.isEnabled():
            self._checked = not self._checked
            self.update()
            self.toggled.emit(self._checked)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        if not self.isEnabled():
            p.setOpacity(0.38)
        w, h = self.width(), self.height()
        r = h / 2.0
        pad = max(2, int(round(h * 0.125)))
        knob = max(10, h - pad * 2)
        p.setBrush(QColor(ACCENT_YELLOW) if self._checked else QColor("#4A4A52"))
        p.drawRoundedRect(QRectF(0, 0, w, h), r, r)
        knob_x = w - knob - pad if self._checked else pad
        p.setBrush(QColor("#141416") if self._checked else QColor("#FFFFFF"))
        p.drawEllipse(QRectF(knob_x, pad, knob, knob))


_HL_SUBSWITCH_ATTRS = (
    "hl_vram_steady_sw",
    "hl_gl_shadow_sw",
    "hl_gl_uniform_sw",
    "hl_gl_err_sw",
    "hl_direct_ram_sw",
    "hl_async_con_sw",
    "hl_thread_sculpt_sw",
    "hl_font_cache_sw",
    "hl_fmod_cap_sw",
    "hl_vram_tele_sw",
    "hl_safe_mode_sw",
)


def bind_hatelove_master_switch(app, agent_on):
    """Синхронизирует дочерние тумблеры HATElove Agent с главным переключателем hl_agent_sw."""
    subs = [getattr(app, name, None) for name in _HL_SUBSWITCH_ATTRS]
    subs = [sw for sw in subs if sw is not None]

    for sw in subs:
        sw.setEnabled(bool(agent_on))
        if not agent_on:
            sw.setChecked(False, emit=False)

    if getattr(app, "_hl_master_wired", False):
        return
    master = getattr(app, "hl_agent_sw", None)
    if master is None:
        return
    app._hl_master_wired = True

    def _on_master_toggled(checked):
        if getattr(app, "_hl_master_syncing", False):
            return
        app._hl_master_syncing = True
        try:
            cur_subs = [(name, getattr(app, name, None)) for name in _HL_SUBSWITCH_ATTRS]
            cur_subs = [(name, sw) for name, sw in cur_subs if sw is not None]
            if not checked:
                prev = {name: sw.isChecked() for name, sw in cur_subs}
                if any(prev.values()):
                    app._hl_saved_substates = prev
                for _, sw in cur_subs:
                    sw.setChecked(False, emit=True)
                    sw.setEnabled(False)
            else:
                for _, sw in cur_subs:
                    sw.setEnabled(True)
                saved = getattr(app, "_hl_saved_substates", None)
                if not saved:
                    pzopt_on = is_pzopt_present((getattr(app, "cfg", None) or {}).get("pz_dir", ""))
                    saved = {
                        "hl_vram_steady_sw": not pzopt_on,
                        "hl_gl_shadow_sw": False,
                        "hl_gl_uniform_sw": False,
                        "hl_gl_err_sw": not pzopt_on,
                        "hl_direct_ram_sw": True,
                        "hl_async_con_sw": True,
                        "hl_thread_sculpt_sw": not pzopt_on,
                        "hl_font_cache_sw": True,
                        "hl_fmod_cap_sw": True,
                        "hl_vram_tele_sw": True,
                        "hl_safe_mode_sw": False,
                    }
                for name, sw in cur_subs:
                    sw.setChecked(bool(saved.get(name, False)), emit=True)
        finally:
            app._hl_master_syncing = False

    master.toggled.connect(_on_master_toggled)

class AutoTuneResultDialog(QDialog):
    def __init__(self, parent, title, summary_text, steam_cmd):
        super().__init__(parent)
        self.steam_cmd = steam_cmd
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        card = QFrame()
        card.setMinimumWidth(500)
        card.setMaximumWidth(580)
        card.setStyleSheet(f"QFrame {{ background-color: {BG_RAIL}; border: 1px solid {BORDER_LIGHT}; border-radius: 18px; }}")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(30)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 190))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)

        t_lbl = QLabel(title)
        t_lbl.setFont(QFont("Segoe UI", 13, QFont.Bold))
        t_lbl.setStyleSheet(f"color: {ACCENT_MINT}; border: none; background: transparent;")
        t_lbl.setWordWrap(True)
        lay.addWidget(t_lbl)

        s_lbl = QLabel(summary_text)
        s_lbl.setFont(QFont("Segoe UI", 9))
        s_lbl.setStyleSheet(f"color: {TEXT_SUB}; border: none; background: transparent;")
        s_lbl.setWordWrap(True)
        lay.addWidget(s_lbl)

        # Выделенный блок последнего шага для Steam
        step_box = QFrame()
        step_box.setStyleSheet(
            f"QFrame {{ background-color: {BG_CARD}; border: 1px solid {ACCENT_YELLOW}; border-radius: 14px; }}"
        )
        sb_lay = QVBoxLayout(step_box)
        sb_lay.setContentsMargins(14, 12, 14, 12)
        sb_lay.setSpacing(8)

        sb_title = QLabel("⚡  ПОСЛЕДНИЙ ШАГ — ПОДКЛЮЧИТЕ К STEAM")
        sb_title.setFont(QFont("Consolas", 9, QFont.Bold))
        sb_title.setStyleSheet(f"color: {ACCENT_YELLOW}; border: none; background: transparent;")
        sb_lay.addWidget(sb_title)

        guide = QLabel(
            f"<div style='line-height: 1.45;'>"
            f"<span style='color:{ACCENT_YELLOW}; font-weight:700;'>1.</span> Нажмите кнопку <b style='color:{TEXT_MAIN};'>«Скопировать строку»</b> ниже.<br>"
            f"<span style='color:{ACCENT_YELLOW}; font-weight:700;'>2.</span> Откройте <b style='color:{TEXT_MAIN};'>Steam → Библиотека</b>.<br>"
            f"<span style='color:{ACCENT_YELLOW}; font-weight:700;'>3.</span> Нажмите <b style='color:{TEXT_MAIN};'>ПКМ по Project Zomboid → Свойства...</b><br>"
            f"<span style='color:{ACCENT_YELLOW}; font-weight:700;'>4.</span> В разделе <b style='color:{TEXT_MAIN};'>Общие</b> найдите поле под надписью<br>"
            f"   <span style='color:{ACCENT_MINT}; font-weight:600;'>«Опытные пользователи могут модифицировать параметры запуска»</span><br>"
            f"<span style='color:{ACCENT_YELLOW}; font-weight:700;'>5.</span> Вставьте скопированную строку (<b style='color:{TEXT_MAIN};'>Ctrl+V</b>) и закройте окно свойств."
            f"</div>"
        )
        guide.setFont(QFont("Segoe UI", 9))
        guide.setStyleSheet("color: #E4E4E7; border: none; background: transparent;")
        guide.setWordWrap(True)
        sb_lay.addWidget(guide)

        cmd_row = QHBoxLayout()
        cmd_row.setSpacing(8)
        cmd_edit = QLineEdit(steam_cmd)
        cmd_edit.setReadOnly(True)
        cmd_edit.setFixedHeight(34)
        cmd_edit.setStyleSheet(
            f"background-color: {BG_INPUT}; color: {ACCENT_YELLOW}; border: none; "
            "border-radius: 8px; padding: 0 10px; font-family: Consolas; font-size: 10px;"
        )
        self.copy_btn = QPushButton("Скопировать строку")
        self.copy_btn.setFixedHeight(34)
        self.copy_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.copy_btn.setStyleSheet(
            f"QPushButton {{ background-color: {ACCENT_YELLOW}; color: #141416; border: none; "
            "border-radius: 8px; font-weight: 700; font-size: 11px; padding: 0 12px; }}"
            "QPushButton:hover { background-color: #BEF264; }"
        )
        self.copy_btn.clicked.connect(self._copy_cmd)
        cmd_row.addWidget(cmd_edit, 1)
        cmd_row.addWidget(self.copy_btn)
        sb_lay.addLayout(cmd_row)

        lay.addWidget(step_box)

        footer_row = QHBoxLayout()
        footer_row.setSpacing(10)

        steam_btn = QPushButton("Открыть в Steam")
        steam_btn.setFixedHeight(38)
        steam_btn.setCursor(QCursor(Qt.PointingHandCursor))
        steam_btn.setStyleSheet(
            f"QPushButton {{ background-color: {BG_CARD_ALT}; color: {TEXT_MAIN}; border: 1px solid {BORDER_LIGHT}; "
            "border-radius: 10px; font-weight: 700; padding: 0 14px; }"
            "QPushButton:hover { background-color: #4A4A52; }"
        )
        steam_btn.clicked.connect(self._open_steam_page)
        footer_row.addWidget(steam_btn, 1)

        ok_btn = QPushButton("Готово, всё понятно")
        ok_btn.setFixedHeight(38)
        ok_btn.setCursor(QCursor(Qt.PointingHandCursor))
        ok_btn.setStyleSheet(
            "QPushButton { background-color: #FFFFFF; color: #141416; border: none; border-radius: 10px; font-weight: 700; padding: 0 14px; }"
            "QPushButton:hover { background-color: #E4E4E7; }"
        )
        ok_btn.clicked.connect(self.accept)
        footer_row.addWidget(ok_btn, 1)

        lay.addLayout(footer_row)

    def _open_steam_page(self):
        webbrowser.open("steam://nav/games/details/108600")

    def _copy_cmd(self):
        QApplication.clipboard().setText(self.steam_cmd)
        self.copy_btn.setText("Скопировано ✓")
        QTimer.singleShot(2000, lambda: self.copy_btn.setText("Скопировать строку"))

class MatteSegmented(QFrame):
    changed = Signal(str)

    def __init__(self, options, initial):
        super().__init__()
        self._compact = len(options) >= 5
        self._font_px = 10 if self._compact else 11
        self._pad_x = 4 if self._compact else 6
        self._radius = 6 if self._compact else 7

        self.setStyleSheet(f"QFrame {{ background-color: {BG_INPUT}; border-radius: 9px; border: none; }}")
        self.value = str(initial)
        self.buttons = {}
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(1 if self._compact else 2)
        for opt in options:
            val, label = opt if isinstance(opt, tuple) else (str(opt), str(opt))
            btn = QPushButton(label)
            btn.setCursor(QCursor(Qt.PointingHandCursor))
            btn.setFixedHeight(22 if self._compact else 24)
            min_w = max(24, len(label) * 6 + 6) if self._compact else max(30, len(label) * 7 + 8)
            btn.setMinimumWidth(min_w)
            btn.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
            btn.clicked.connect(lambda _=False, v=val: self.select(v, emit=True))
            lay.addWidget(btn)
            self.buttons[str(val)] = btn
        self._refresh()

    def select(self, val, emit=False):
        val = str(val)
        if val not in self.buttons:
            return
        self.value = val
        self._refresh()
        if emit:
            self.changed.emit(val)

    def _refresh(self):
        r, fs, px = self._radius, self._font_px, self._pad_x
        for val, btn in self.buttons.items():
            if val == self.value:
                btn.setStyleSheet(
                    f"QPushButton {{ background-color: #FFFFFF; color: #141416; border: none; "
                    f"border-radius: {r}px; font-weight: 700; font-size: {fs}px; padding: 0 {px}px; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background-color: transparent; color: {TEXT_SUB}; border: none; "
                    f"border-radius: {r}px; font-weight: 600; font-size: {fs}px; padding: 0 {px}px; }} "
                    f"QPushButton:hover {{ color: #FFFFFF; }}"
                )


class SmoothWaveChart(QWidget):
    """Плавный волновой график нагрузки в стиле референса."""
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(90)
        self.cpu_data = deque([12.0] * 28, maxlen=28)
        self.ram_data = deque([35.0] * 28, maxlen=28)

    def push(self, cpu, ram):
        self.cpu_data.append(float(cpu))
        self.ram_data.append(float(ram))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        if w < 30 or h < 30:
            return

        p.setPen(QPen(QColor(255, 255, 255, 18), 1, Qt.DashLine))
        for pct in (25, 50, 75):
            y = h - (pct / 100.0) * (h - 24) - 12
            p.drawLine(0, int(y), w, int(y))

        def draw_smooth(data, color_hex, width_px, highlight_end=False):
            step = w / (len(data) - 1)
            pts = [QPointF(i * step, h - (max(2.0, min(98.0, v)) / 100.0) * (h - 28) - 14) for i, v in enumerate(data)]
            path = QPainterPath()
            path.moveTo(pts[0])
            for i in range(1, len(pts)):
                prev, curr = pts[i - 1], pts[i]
                mid_x = (prev.x() + curr.x()) / 2.0
                path.cubicTo(mid_x, prev.y(), mid_x, curr.y(), curr.x(), curr.y())

            p.setPen(QPen(QColor(color_hex), width_px, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)

            if highlight_end:
                last = pts[-1]
                p.setBrush(QColor(color_hex))
                p.setPen(QPen(QColor(BG_CARD), 2))
                p.drawEllipse(last, 4.5, 4.5)

        draw_smooth(self.ram_data, "#D4D4D8", 1.8, False)
        draw_smooth(self.cpu_data, ACCENT_YELLOW, 2.5, True)


class ServerVoteBanner(QFrame):
    """Компактный кликабельный баннер сервера в левой панели без рамок и без обрезки края."""
    VOTE_URL = "https://wargm.ru/server/82191"
    SERVER_IP = "91.214.70.118"
    SERVER_PORT = "16261"

    def __init__(self, on_open_launcher=None, on_open_vote=None, on_copy_ip=None, on_join_server=None, on_edit_creds=None):
        super().__init__()
        self.on_open_launcher = on_open_launcher
        self.on_open_vote = on_open_vote
        self.on_copy_ip = on_copy_ip
        self.on_join_server = on_join_server
        self.on_edit_creds = on_edit_creds
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setToolTip("Нажмите, чтобы открыть лаунчер AFTERLIGHT")
        self.setStyleSheet("ServerVoteBanner { background: transparent; border: none; }")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(5)

        self.srv_title_lbl = QLabel("AFTERLIGHT <span style='color:#A3E635;'>[PVE • Dynamic PVP]</span>")
        self.srv_title_lbl.setFont(QFont("Segoe UI", 8, QFont.Bold))
        self.srv_title_lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.srv_title_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none; background: transparent; padding-left: 2px;")
        outer.addWidget(self.srv_title_lbl)

        self.card = QFrame()
        self.card.setObjectName("serverBannerCard")
        self.card.setStyleSheet("""
            QFrame#serverBannerCard {
                background-color: rgba(255, 255, 255, 8);
                border: none;
                border-radius: 12px;
            }
            QFrame#serverBannerCard:hover {
                background-color: rgba(255, 255, 255, 14);
                border: none;
            }
        """)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(0, 0, 0, 8)
        lay.setSpacing(6)

        self.img_lbl = QLabel()
        self.img_lbl.setAlignment(Qt.AlignCenter)
        self.img_lbl.setStyleSheet("border: none; background: transparent;")
        self._orig_pix = None
        img_path = get_resource_path("fm02qaupic3.webp")
        if img_path:
            pix = QPixmap(img_path)
            if not pix.isNull():
                self._orig_pix = pix
        lay.addWidget(self.img_lbl)

        info_box = QVBoxLayout()
        info_box.setContentsMargins(9, 0, 8, 0)
        info_box.setSpacing(3)

        self.cta_lbl = QLabel("★ Рекомендуем ↗")
        self.cta_lbl.setFont(QFont("Segoe UI", 8, QFont.Bold))
        self.cta_lbl.setStyleSheet(f"color: {ACCENT_YELLOW}; border: none; background: transparent;")
        info_box.addWidget(self.cta_lbl)

        addr_row = QHBoxLayout()
        addr_row.setContentsMargins(0, 0, 0, 0)
        addr_row.setSpacing(4)

        addr_box = QFrame()
        addr_box.setCursor(QCursor(Qt.PointingHandCursor))
        addr_box.setToolTip(f"Нажмите, чтобы скопировать {self.SERVER_IP}:{self.SERVER_PORT}")
        addr_box.setStyleSheet(f"""
            QFrame {{
                background: transparent;
                border: none;
                border-radius: 6px;
            }}
            QFrame:hover QLabel#serverIpLbl {{
                color: {ACCENT_YELLOW};
            }}
        """)

        addr_col = QVBoxLayout(addr_box)
        addr_col.setContentsMargins(2, 1, 2, 1)
        addr_col.setSpacing(1)

        self.ip_lbl = QLabel(self.SERVER_IP)
        self.ip_lbl.setObjectName("serverIpLbl")
        self.ip_lbl.setFont(QFont("Consolas", 8, QFont.Bold))
        self.ip_lbl.setStyleSheet(f"QLabel#serverIpLbl {{ color: {TEXT_MAIN}; border: none; background: transparent; }} QLabel#serverIpLbl:hover {{ color: {ACCENT_YELLOW}; }}")

        self.port_lbl = QLabel(f"Порт: {self.SERVER_PORT}")
        self.port_lbl.setFont(QFont("Segoe UI", 7, QFont.DemiBold))
        self.port_lbl.setStyleSheet(f"color: {ACCENT_MINT}; border: none; background: transparent;")

        addr_col.addWidget(self.ip_lbl)
        addr_col.addWidget(self.port_lbl)

        def _on_addr_press(ev):
            if ev.button() == Qt.LeftButton:
                ev.accept()

        def _on_addr_release(ev):
            if ev.button() == Qt.LeftButton:
                self._copy_address()
                ev.accept()

        addr_box.mousePressEvent = _on_addr_press
        addr_box.mouseReleaseEvent = _on_addr_release
        addr_row.addWidget(addr_box, 1)

        self.copy_ip_btn = QPushButton("⧉")
        self.copy_ip_btn.setFixedSize(22, 22)
        self.copy_ip_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.copy_ip_btn.setToolTip(f"Скопировать адрес {self.SERVER_IP}:{self.SERVER_PORT}")
        self.copy_ip_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: rgba(255, 255, 255, 14);
                color: {TEXT_SUB};
                border: none;
                border-radius: 6px;
                font-size: 10px;
                font-weight: 700;
            }}
            QPushButton:hover {{
                background-color: rgba(163, 230, 53, 45);
                color: #FFFFFF;
                border: none;
            }}
        """)
        self.copy_ip_btn.clicked.connect(self._copy_address)
        addr_row.addWidget(self.copy_ip_btn, 0, Qt.AlignVCenter)

        info_box.addLayout(addr_row)

        self.status_lbl = QLabel("● Проверка онлайна...")
        self.status_lbl.setFont(QFont("Consolas", 7, QFont.Bold))
        self.status_lbl.setStyleSheet(f"color: {TEXT_SUB}; border: none; background: transparent;")
        info_box.addWidget(self.status_lbl)

        join_row = QHBoxLayout()
        join_row.setContentsMargins(0, 2, 0, 0)
        join_row.setSpacing(4)

        self.join_btn = QPushButton("▶  Лаунчер")
        self.join_btn.setFixedHeight(26)
        self.join_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.join_btn.setToolTip("Открыть лаунчер AFTERLIGHT")
        self.join_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: rgba(163, 230, 53, 30);
                color: {ACCENT_YELLOW};
                border: 1px solid rgba(163, 230, 53, 90);
                border-radius: 7px;
                font-size: 10px;
                font-weight: 700;
            }}
            QPushButton:hover {{
                background-color: {ACCENT_YELLOW};
                color: #141416;
            }}
        """)
        self.join_btn.clicked.connect(lambda: self.on_join_server() if callable(self.on_join_server) else None)

        self.creds_btn = QPushButton("⚙")
        self.creds_btn.setFixedSize(26, 26)
        self.creds_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.creds_btn.setToolTip("Настроить логин и пароль для автовхода")
        self.creds_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: rgba(255, 255, 255, 14);
                color: {TEXT_SUB};
                border: none;
                border-radius: 7px;
                font-size: 11px;
                font-weight: 700;
            }}
            QPushButton:hover {{
                background-color: rgba(255, 255, 255, 28);
                color: #FFFFFF;
            }}
        """)
        self.creds_btn.clicked.connect(lambda: self.on_edit_creds() if callable(self.on_edit_creds) else None)

        join_row.addWidget(self.join_btn, 1)
        join_row.addWidget(self.creds_btn)
        info_box.addLayout(join_row)

        lay.addLayout(info_box)
        outer.addWidget(self.card)
        self.set_scale(1.0, 174)

    def _copy_address(self):
        QApplication.clipboard().setText(f"{self.SERVER_IP}:{self.SERVER_PORT}")
        if callable(self.on_copy_ip):
            self.on_copy_ip()

    def update_live_status(self, info):
        if info and info.get("online"):
            self.status_lbl.setText(f"● {info['players']}/{info['max_players']}  ·  {info['ping_ms']} мс")
            self.status_lbl.setStyleSheet(f"color: {ACCENT_MINT}; border: none; background: transparent;")
        else:
            self.status_lbl.setText("● Офлайн / недоступен")
            self.status_lbl.setStyleSheet(f"color: {ACCENT_RED}; border: none; background: transparent;")

    def set_scale(self, scale, inner_w):
        w = max(124, int(inner_w))
        for lbl, base_pt in (
            (self.srv_title_lbl, 7.6),
            (self.cta_lbl, 8.0),
            (self.ip_lbl, 8.0),
            (self.port_lbl, 7.2),
            (self.status_lbl, 7.0),
        ):
            f = lbl.font()
            f.setPointSizeF(max(6.0, round(base_pt * scale, 1)))
            lbl.setFont(f)

        if self._orig_pix is not None and not self._orig_pix.isNull():
            aspect = self._orig_pix.height() / max(1.0, float(self._orig_pix.width()))
            h = max(44, int(round(w * aspect)))
            self.img_lbl.setFixedSize(w, h)
            scaled = self._orig_pix.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)

            rounded = QPixmap(w, h)
            rounded.fill(Qt.transparent)
            p = QPainter(rounded)
            p.setRenderHint(QPainter.Antialiasing)
            r = 12.0
            path = QPainterPath()
            path.moveTo(0, h)
            path.lineTo(0, r)
            path.quadTo(0, 0, r, 0)
            path.lineTo(w - r, 0)
            path.quadTo(w, 0, w, r)
            path.lineTo(w, h)
            path.closeSubpath()
            p.setClipPath(path)
            p.drawPixmap(0, 0, scaled)
            p.end()
            self.img_lbl.setPixmap(rounded)
        else:
            h = max(46, int(round(68 * scale)))
            self.img_lbl.setFixedSize(w, h)
            self.img_lbl.setText("AFTERLIGHT")
            self.img_lbl.setStyleSheet(
                f"background-color: #1C2418; color: {ACCENT_YELLOW}; font-weight: 700; "
                "border-top-left-radius: 12px; border-top-right-radius: 12px; border: none;"
            )

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            if callable(self.on_open_launcher):
                self.on_open_launcher()
            else:
                webbrowser.open(self.VOTE_URL)
                if callable(self.on_open_vote):
                    self.on_open_vote()

class PresetCard(QFrame):
    clicked = Signal(str)

    def __init__(self, key, title, desc):
        super().__init__()
        self.key = key
        self.setCursor(QCursor(Qt.PointingHandCursor))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 7, 12, 7)
        lay.setSpacing(6)
        self.title_lbl = QLabel(title)
        self.title_lbl.setFont(QFont("Segoe UI", 9, QFont.Bold))
        lay.addWidget(self.title_lbl)
        if desc:
            lay.addWidget(HelpBadge(desc, anchor=self.title_lbl))
        lay.addStretch(1)
        self.set_active(False)

    def set_active(self, active):
        if active:
            self.setStyleSheet(f"PresetCard {{ background-color: rgba(36, 46, 29, 195); border: 1.5px solid {ACCENT_YELLOW}; border-radius: 14px; }}")
            self.title_lbl.setStyleSheet(f"color: {ACCENT_YELLOW}; border: none; background: transparent;")
        else:
            self.setStyleSheet(f"PresetCard {{ background-color: {BG_CARD_GLASS}; border: 1px solid {BORDER_SOFT}; border-radius: 14px; }} PresetCard:hover {{ background-color: {BG_CARD_ALT}; }}")
            self.title_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none; background: transparent;")

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.key)


class TelemetrySignals(QObject):
    hw_ready = Signal(dict)
    stats_tick = Signal(float, float, float, float, object, str)
    mod_releases_ready = Signal(dict)
    mod_auto_updated = Signal(str)
    mod_update_state = Signal()
    auto_apply_done = Signal(bool, str, str)
    server_status_ready = Signal(object)
    activate_requested = Signal(str)


# ===================== MAIN WINDOW (v9.0) =====================

def apply_dark_acrylic_blur(hwnd):
    try:
        class MARGINS(ctypes.Structure):
            _fields_ = [
                ("cxLeftWidth", ctypes.c_int), ("cxRightWidth", ctypes.c_int),
                ("cyTopHeight", ctypes.c_int), ("cyBottomHeight", ctypes.c_int),
            ]
        dwmapi = ctypes.windll.dwmapi
        dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(MARGINS(-1, -1, -1, -1)))
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(ctypes.c_int(1)), 4)  # Dark mode
        dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)  # Native rounded corners (Win11)
        res = dwmapi.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(ctypes.c_int(3)), 4)  # Acrylic backdrop (Win11)
        if res != 0:
            class ACCENT_POLICY(ctypes.Structure):
                _fields_ = [
                    ("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int),
                    ("GradientColor", ctypes.c_uint32), ("AnimationId", ctypes.c_int),
                ]
            class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
                _fields_ = [
                    ("Attribute", ctypes.c_int), ("Data", ctypes.POINTER(ACCENT_POLICY)),
                    ("SizeOfData", ctypes.c_size_t),
                ]
            accent = ACCENT_POLICY(3, 2, 0xCC141418, 0)
            data = WINDOWCOMPOSITIONATTRIBDATA(19, ctypes.byref(accent), ctypes.sizeof(accent))
            ctypes.windll.user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))
    except Exception:
        pass


class SaveToastPopup(QFrame):
    """Неблокирующее всплывающее окошечко в правом нижнем углу о сохранении настроек."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setStyleSheet(
            f"SaveToastPopup {{ background-color: rgba(16, 20, 16, 244); "
            f"border: 1.5px solid {ACCENT_YELLOW}; border-radius: 14px; }}"
        )
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 195))
        self.setGraphicsEffect(shadow)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 16, 10)
        lay.setSpacing(10)

        ic = QLabel("✓")
        ic.setFixedSize(24, 24)
        ic.setAlignment(Qt.AlignCenter)
        ic.setFont(QFont("Segoe UI", 11, QFont.Bold))
        ic.setStyleSheet(
            f"background-color: {ACCENT_YELLOW}; color: #141416; border: none; border-radius: 12px;"
        )
        lay.addWidget(ic)

        txt_box = QVBoxLayout()
        txt_box.setContentsMargins(0, 0, 0, 0)
        txt_box.setSpacing(1)
        self.title_lbl = QLabel("Сохранено")
        self.title_lbl.setFont(QFont("Segoe UI", 9, QFont.Bold))
        self.title_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none; background: transparent;")
        self.sub_lbl = QLabel("Изменения записаны в config.json")
        self.sub_lbl.setFont(QFont("Segoe UI", 8))
        self.sub_lbl.setStyleSheet(f"color: {TEXT_SUB}; border: none; background: transparent;")
        txt_box.addWidget(self.title_lbl)
        txt_box.addWidget(self.sub_lbl)
        lay.addLayout(txt_box)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, title="Сохранено", sub="Изменения записаны в config.json", ms=1800):
        self.title_lbl.setText(title)
        self.sub_lbl.setText(sub)
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self._hide_timer.start(ms)

    def reposition(self):
        p = self.parentWidget()
        if not p:
            return
        x = max(12, p.width() - self.width() - 22)
        y = max(12, p.height() - self.height() - 20)
        self.move(x, y)


class PathGuardOverlay(QFrame):
    def __init__(self, parent, issue, on_dismiss=None):
        super().__init__(parent)
        self.issue = issue
        self.on_dismiss = on_dismiss
        self._drag_pos = None
        self.setStyleSheet(
            "PathGuardOverlay { background-color: rgba(8, 8, 11, 188); border-radius: 12px; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.addStretch(1)

        card = QFrame()
        card.setFixedWidth(560)
        accent = ACCENT_RED if issue.get("critical", True) else ACCENT_ORANGE
        card.setStyleSheet(
            f"QFrame {{ background-color: {BG_RAIL}; border: 1.5px solid {accent}; border-radius: 20px; }}"
        )
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(36)
        shadow.setOffset(0, 12)
        shadow.setColor(QColor(0, 0, 0, 210))
        card.setGraphicsEffect(shadow)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)

        top_row = QHBoxLayout()
        badge = QLabel("⚠  ЗАПУСК ИЗ НЕВЕРНОЙ ПАПКИ" if issue.get("critical", True) else "⚠  РЕКОМЕНДАЦИЯ ПО ПУТИ")
        badge.setFont(QFont("Consolas", 9, QFont.Bold))
        badge.setStyleSheet(f"color: {accent}; border: none; background: transparent; letter-spacing: 1px;")
        top_row.addWidget(badge)
        top_row.addStretch(1)

        x_btn = QPushButton("✕")
        x_btn.setFixedSize(28, 28)
        x_btn.setCursor(QCursor(Qt.PointingHandCursor))
        x_btn.setStyleSheet(
            f"QPushButton {{ background-color: {BG_CARD}; color: {TEXT_MAIN}; border: none; border-radius: 14px; font-weight: 700; }}"
            f"QPushButton:hover {{ background-color: {ACCENT_RED}; color: #141416; }}"
        )
        x_btn.clicked.connect(lambda: QApplication.instance().quit())
        top_row.addWidget(x_btn)
        lay.addLayout(top_row)

        t_lbl = QLabel(issue["title"])
        t_lbl.setFont(QFont("Segoe UI", 15, QFont.Bold))
        t_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none; background: transparent;")
        t_lbl.setWordWrap(True)
        lay.addWidget(t_lbl)

        r_lbl = QLabel(issue["reason"])
        r_lbl.setFont(QFont("Segoe UI", 9))
        r_lbl.setStyleSheet(f"color: {TEXT_SUB}; border: none; background: transparent;")
        r_lbl.setWordWrap(True)
        lay.addWidget(r_lbl)

        path_box = QLabel(f"Текущий путь:  {issue['path']}")
        path_box.setFont(QFont("Consolas", 8))
        path_box.setWordWrap(True)
        path_box.setStyleSheet(
            f"background-color: {BG_INPUT}; color: {ACCENT_RED}; border: 1px solid rgba(248, 113, 113, 70); "
            "border-radius: 10px; padding: 8px 10px;"
        )
        lay.addWidget(path_box)

        guide = QLabel(
            "<b>Как открыть правильно и какая папка лучше:</b><br>"
            "• Лучший вариант — короткий путь в корне диска <b>только на английском</b>:<br>"
            f"  <span style='color:{ACCENT_YELLOW};'>C:\\HATElove_optimizator</span> или "
            f"<span style='color:{ACCENT_YELLOW};'>D:\\Tools\\HATElove_optimizator</span><br>"
            "• Не запускайте файл из архива (.zip / .rar), «Загрузок» или «Рабочего стола».<br>"
            "• Нажмите кнопку ниже — программа сама скопирует себя в нужную папку и откроется оттуда."
        )
        guide.setFont(QFont("Segoe UI", 9))
        guide.setWordWrap(True)
        guide.setStyleSheet(
            f"background-color: {BG_CARD}; color: {TEXT_MAIN}; border: 1px solid {BORDER_SOFT}; "
            "border-radius: 12px; padding: 10px 12px;"
        )
        lay.addWidget(guide)

        self.err_lbl = QLabel("")
        self.err_lbl.setFont(QFont("Segoe UI", 8, QFont.Bold))
        self.err_lbl.setStyleSheet(f"color: {ACCENT_RED}; border: none; background: transparent;")
        self.err_lbl.setWordWrap(True)
        self.err_lbl.hide()
        lay.addWidget(self.err_lbl)

        btn_auto = QPushButton("⚡  Перенести в C:\\HATElove_optimizator и запустить")
        btn_auto.setFixedHeight(40)
        btn_auto.setCursor(QCursor(Qt.PointingHandCursor))
        btn_auto.setStyleSheet(
            f"QPushButton {{ background-color: {ACCENT_YELLOW}; color: #141416; border: none; border-radius: 10px; font-weight: 700; font-size: 12px; }}"
            "QPushButton:hover { background-color: #BEF264; }"
        )
        btn_auto.clicked.connect(lambda: self._move_to(r"C:\HATElove_optimizator"))
        lay.addWidget(btn_auto)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        btn_pick = QPushButton("Выбрать свою папку...")
        btn_pick.setFixedHeight(36)
        btn_pick.setCursor(QCursor(Qt.PointingHandCursor))
        btn_pick.setStyleSheet(
            "QPushButton { background-color: #FFFFFF; color: #141416; border: none; border-radius: 10px; font-weight: 700; font-size: 11px; }"
            "QPushButton:hover { background-color: #E4E4E7; }"
        )
        btn_pick.clicked.connect(self._pick_folder)
        row2.addWidget(btn_pick, 1)

        btn_exit = QPushButton("Закрыть")
        btn_exit.setFixedHeight(36)
        btn_exit.setCursor(QCursor(Qt.PointingHandCursor))
        btn_exit.setStyleSheet(
            f"QPushButton {{ background-color: {BG_CARD}; color: {TEXT_MAIN}; border: none; border-radius: 10px; font-weight: 600; font-size: 11px; }}"
            f"QPushButton:hover {{ background-color: {BG_CARD_ALT}; }}"
        )
        btn_exit.clicked.connect(lambda: QApplication.instance().quit())
        row2.addWidget(btn_exit, 1)
        lay.addLayout(row2)

        if not issue.get("critical", True) and on_dismiss is not None:
            btn_skip = QPushButton("Продолжить в текущей папке (на свой страх и риск)")
            btn_skip.setFixedHeight(28)
            btn_skip.setCursor(QCursor(Qt.PointingHandCursor))
            btn_skip.setStyleSheet(
                f"QPushButton {{ background: transparent; color: {TEXT_DIM}; border: none; font-size: 10px; }}"
                f"QPushButton:hover {{ color: {TEXT_SUB}; }}"
            )
            btn_skip.clicked.connect(self.on_dismiss)
            lay.addWidget(btn_skip)

        h_center = QHBoxLayout()
        h_center.addStretch(1)
        h_center.addWidget(card)
        h_center.addStretch(1)
        root.addLayout(h_center)
        root.addStretch(1)

    def _move_to(self, target_dir):
        ok, res = relocate_optimizer_to(target_dir)
        if ok:
            QApplication.instance().quit()
        else:
            self.err_lbl.setText(res)
            self.err_lbl.show()

    def _pick_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Выберите папку на английском (например, C:\\HATElove_optimizator)", "C:\\")
        if folder:
            self._move_to(folder)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_pos and event.buttons() & Qt.LeftButton:
            self.window().move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None


class AsyncTaskWorker(QThread):
    stage_changed = Signal(str)
    done = Signal(object, object)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.result = None
        self.error = None

    def run(self):
        try:
            self.result = self.fn(self.stage_changed.emit)
        except Exception as exc:
            self.error = exc
        self.done.emit(self.result, self.error)


class PzOptInstallWorker(QThread):
    stage_changed = Signal(str)
    done = Signal(bool, str)

    def __init__(self, pz_dir, specs=None, cfg=None):
        super().__init__()
        self.pz_dir = pz_dir
        self.specs = specs
        self.cfg = cfg
        self.ok = False
        self.msg = ""

    def run(self):
        try:
            self.ok, self.msg = install_pz_optimization(
                self.pz_dir,
                specs=self.specs,
                cfg=self.cfg,
                stage_cb=self.stage_changed.emit,
            )
        except Exception as exc:
            self.ok = False
            self.msg = f"Ошибка установки PZ_Optimization:\n{exc}"
        self.done.emit(self.ok, self.msg)


class PzOptProgressDialog(QDialog):
    def __init__(self, parent, title="Установка PZ_Optimization"):
        super().__init__(parent)
        self._can_close = False
        self._last_raw_stage = None
        self._last_clean_text = None
        self._last_pct = None
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        self.setFixedSize(612, 206)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)

        self.card = QFrame()
        self.card.setFixedSize(580, 174)
        self.card.setStyleSheet(f"QFrame {{ background-color: {BG_RAIL}; border: 1px solid {BORDER_LIGHT}; border-radius: 18px; }}")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(30)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 190))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(12)

        hdr = QHBoxLayout()
        hdr.setContentsMargins(0, 0, 0, 0)
        hdr.setSpacing(12)

        self.title_lbl = QLabel(title)
        self.title_lbl.setFont(QFont("Segoe UI", 13, QFont.Bold))
        self.title_lbl.setStyleSheet(f"color: {ACCENT_MINT}; border: none; background: transparent;")
        self.title_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        hdr.addWidget(self.title_lbl, 1)

        self.pct_lbl = QLabel("")
        self.pct_lbl.setFixedWidth(56)
        self.pct_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.pct_lbl.setFont(QFont("Consolas", 11, QFont.Bold))
        self.pct_lbl.setStyleSheet(f"color: {ACCENT_YELLOW}; border: none; background: transparent;")
        hdr.addWidget(self.pct_lbl)
        lay.addLayout(hdr)

        self.stage_lbl = QLabel("Подготовка...")
        self.stage_lbl.setFont(QFont("Segoe UI", 10))
        self.stage_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none; background: transparent;")
        self.stage_lbl.setWordWrap(True)
        self.stage_lbl.setFixedHeight(54)
        self.stage_lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        lay.addWidget(self.stage_lbl)

        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.bar.setStyleSheet(
            f"QProgressBar {{ background-color: {BG_INPUT}; border: none; border-radius: 4px; }}"
            f"QProgressBar::chunk {{ background-color: {ACCENT_MINT}; border-radius: 4px; }}"
        )
        lay.addWidget(self.bar)

    def showEvent(self, event):
        super().showEvent(event)
        p = self.parentWidget()
        if p is not None and p.isVisible():
            geo = p.frameGeometry()
            self.move(
                geo.x() + (geo.width() - self.width()) // 2,
                geo.y() + (geo.height() - self.height()) // 2,
            )
        else:
            scr = QApplication.primaryScreen().availableGeometry()
            self.move(
                scr.x() + (scr.width() - self.width()) // 2,
                scr.y() + (scr.height() - self.height()) // 2,
            )

    def set_stage(self, text):
        raw = str(text or "")
        if raw == self._last_raw_stage:
            return
        self._last_raw_stage = raw

        m = re.search(r"\s*\((\d{1,3})%\)", raw)
        if m:
            pct = max(0, min(100, int(m.group(1))))
            clean = re.sub(r"\s*\(\d{1,3}%\)", "", raw).strip()
            if clean != self._last_clean_text:
                self.stage_lbl.setText(clean)
                self._last_clean_text = clean
            if pct != self._last_pct:
                self.pct_lbl.setText(f"{pct}%")
                if self.bar.maximum() != 100:
                    self.bar.setRange(0, 100)
                self.bar.setValue(pct)
                self._last_pct = pct
        else:
            if raw != self._last_clean_text:
                self.stage_lbl.setText(raw)
                self._last_clean_text = raw
            if self._last_pct is not None:
                self.pct_lbl.setText("")
                self.bar.setRange(0, 0)
                self._last_pct = None

    def finish(self, _ok=True, _msg=""):
        self._can_close = True
        self.accept()

    def reject(self):
        if self._can_close:
            super().reject()

    def closeEvent(self, event):
        if self._can_close:
            super().closeEvent(event)
        else:
            event.ignore()


class SwitchesGridOverlay(QFrame):
    """Всплывающая сетка всех тумблеров (3 в ряд) поверх основного окна."""
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.setStyleSheet(
            "SwitchesGridOverlay { background-color: rgba(8, 8, 11, 188); border-radius: 12px; }"
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 18)
        outer.setSpacing(0)

        self.card = QFrame()
        self.card.setStyleSheet(
            f"QFrame {{ background-color: {BG_RAIL}; border: 1.5px solid {BORDER_LIGHT}; border-radius: 20px; }}"
        )
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(36)
        shadow.setOffset(0, 12)
        shadow.setColor(QColor(0, 0, 0, 215))
        self.card.setGraphicsEffect(shadow)

        c_lay = QVBoxLayout(self.card)
        c_lay.setContentsMargins(20, 16, 20, 16)
        c_lay.setSpacing(10)

        # Шапка
        hdr = QHBoxLayout()
        hdr.setSpacing(10)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        t_lbl = QLabel("⊞  Все тумблеры оптимизации")
        t_lbl.setFont(QFont("Segoe UI", 13, QFont.Bold))
        t_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none; background: transparent;")
        s_lbl = QLabel("Сетка 3 в ряд · Изменения сохраняются автоматически · Наведите на «?» для подсказки поверх")
        s_lbl.setFont(QFont("Segoe UI", 8))
        s_lbl.setStyleSheet(f"color: {TEXT_SUB}; border: none; background: transparent;")
        title_col.addWidget(t_lbl)
        title_col.addWidget(s_lbl)
        hdr.addLayout(title_col, 1)

        cls_btn = QPushButton("✕")
        cls_btn.setFixedSize(30, 30)
        cls_btn.setCursor(QCursor(Qt.PointingHandCursor))
        cls_btn.setStyleSheet(
            f"QPushButton {{ background-color: {BG_CARD}; color: {TEXT_MAIN}; border: none; border-radius: 15px; font-weight: 700; }}"
            f"QPushButton:hover {{ background-color: {ACCENT_RED}; color: #141416; }}"
        )
        cls_btn.clicked.connect(self.close_overlay)
        hdr.addWidget(cls_btn)
        c_lay.addLayout(hdr)

        # Прокручиваемая область внутри карточки на случай совсем маленьких экранов
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        sa.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollArea > QWidget > QWidget { background: transparent; }"
            "QScrollBar:vertical { background: transparent; width: 6px; }"
            "QScrollBar::handle:vertical { background: rgba(255,255,255,45); border-radius: 3px; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
        )
        body = QWidget()
        b_lay = QVBoxLayout(body)
        b_lay.setContentsMargins(0, 2, 4, 2)
        b_lay.setSpacing(10)

        sections = [
            (
                "ГРАФИКА, РЕНДЕР И ДВИЖОК",
                ACCENT_YELLOW,
                [
                    ("smooth_light_sw", "Плавный свет (20 / 30 FPS)", "Убирает рывки фонаря, фар и обзора (почти не ест FPS).", "smooth_light", True),
                    ("ui_offscreen_sw", "Буферизация UI (Offscreen FBO)", "Кэширует интерфейс в отдельный буфер с частотой UI — снижает нагрузку ui draw в game thread на модах.", "ui_offscreen", True),
                    ("gl_threaded_sw", "Многопоточный OpenGL (NVIDIA)", "Добавляет средний FPS, но может вызывать микрофризы при подгрузке чанков.", "gl_threaded", False),
                    ("vsync_sw", "Вертикальная синхронизация (V-Sync)", "Выравнивает кадры под герцовку монитора.", "vsync", False),
                    ("rain_all_sw", "Отключить дождь и снег", "Убирает просадки FPS в непогоду.", "disable_rain_all", True),
                    ("wind_sw", "Отключить анимацию ветра", "Снижает нагрузку на процессор в лесах и на трассе.", "disable_wind", True),
                    ("deep_cpu_sw", "Оптимизация света и физики ударов", "Снижает нагрузку CPU без потери плавности.", "deep_cpu_opt", True),
                    ("cam_pan_sw", "Отключить сдвиг камеры при езде", "Уменьшает подгрузку чанков на высокой скорости.", "disable_camera_pan", False),
                    ("lightning_sw", "Отключить вспышки молний", "Убирает резкие скачки нагрузки в грозу.", "disable_lightning", True),
                    ("tex_comp_sw", "Сжатие текстур", "Экономит видеопамять.", "tex_compression", True),
                    ("mipmaps_sw", "Мипмапы моделей (снижает нагрузку GPU)", "Срезает GPU time с ~11 до 4–5 мс при текстурах 1024–2048px.", "enable_mipmaps", True),
                    ("items_3d_sw", "3D-предметы на земле (Build 42)", "Оставляет объёмные 3D-модели предметов на полу и столах.", "items_3d", True),
                    ("high_res_items_sw", "Чёткие 3D-предметы (HighRes)", "Повышает чёткость текстур 3D-предметов на полу и столах.", "high_res_items", False),
                    ("melee_outline_sw", "Цели ближнего боя (красная подсветка)", "Включает красную обводку зомби при ударе в ближнем бою (meleeOutline=true).", "melee_outline", True),
                    ("corpse_shadows_sw", "Отключить тени трупов и отражения", "Снимает лишнюю нагрузку рендера на кучах зомби (corpseShadows / bPerfReflections).", "disable_corpse_shadows", True),
                    ("limit_ragdolls_sw", "Лимит физики трупов (Ragdolls = 5)", "Снижает нагрузку физики Bullet при массовых боях (maxActiveRagdolls=5 вместо 20).", "limit_ragdolls", True),
                    ("tiered_zombies_sw", "Упрощённый ИИ дальних зомби", "Уменьшает частоту обновлений дальних зомби в CPU (tieredZombieUpdates=true).", "tiered_zombie_updates", True),
                    ("blood_decals_sw", "Отключить кровь (Blood Decals)", "Убирает накопление брызг крови на стенах и полу, экономя FPS и VRAM.", "disable_blood_decals", True),
                ],
            ),
            (
                "JAVA (JVM) И ПАМЯТЬ",
                ACCENT_BLUE,
                [
                    ("shm_sw", "Отключить статистику JVM на диск", "Снижает микрофризы при обращении к диску.", "disable_perf_shm", True),
                    ("gc_threads_sw", "Ограничить потоки сборщика мусора", "Оставляет запас ядер для игры и OBS.", "limit_gc_threads", True),
                    ("jit_cache_sw", "Увеличенный кэш кода (512 МБ)", "Ускоряет серверы с большим числом модов.", "expand_code_cache", True),
                    ("zgc_uncommit_sw", "Удерживать память в ZGC", "Запрещает возвращать память Windows во время игры.", "zgc_no_uncommit", True),
                    ("pretouch_sw", "Предвыделение памяти (PreTouch)", "Убирает фризы при расширении кучи Java (Xms = Xmx).", "jvm_pretouch", True),
                ],
            ),
            (
                "PZ_OPTIMIZATION (МОД ДВИЖКА)",
                ACCENT_MINT,
                [
                    ("ultra_stab_sw", "Ультра-стабильность (≤4 потока CPU)", "Снижает frameThreads=2, soundTickHz=30, квоты запекания=4, zombieLod=28.", "ultra_stability", False),
                    ("pzopt_fsr1_sw", "FSR 1.0 (67%, для GTX 650 / встроек)", "Включает апскейлер fsr1 (67%) при выключенных тенях, воде и освещении.", "pzopt_fsr1", False),
                    ("chunk_follow_sw", "Сетка чанков за камерой", "Смещает центр прогрузки чанков по направлению камеры (chunkGridFollowView) — меньше чёрных краёв при езде.", "chunk_follow_view", True),
                ],
            ),
            (
                "HATELOVE AGENT (КЛИЕНТСКИЙ JAVA-АГЕНТ)",
                ACCENT_ORANGE,
                [
                    ("hl_agent_sw", "Включить HATElove Agent (v1.2)", "Подключает клиентский hatelove-agent.jar (кэш шрифтов, FMOD Cap, Async лог, VRAM/DirectRAM для слабых ПК).", "hatelove_agent_enabled", True),
                    ("hl_font_cache_sw", "LRU-кэш замера шрифтов UI", "Кэширует MeasureStringX/Y и AngelCodeFont.getWidth (до 99% попаданий, ускоряет инвентарь и меню).", "hatelove_font_cache", True),
                    ("hl_fmod_cap_sw", "FMOD 3D-Voice Cap (орды)", "Ограничивает лишние дальние 3D-звуки зомби в толпе, сохраняя звуки ближе 6 клеток, выстрелы и VOIP.", "hatelove_fmod_voice_cap", True),
                    ("hl_vram_steady_sw", "VRAM Steady (без PZ_Opt)", "Переиспользует буферы GL_STREAM_DRAW с авто-защитой LagGuard (автоматически уступает PZ_Optimization).", "hatelove_vram_steady", True),
                    ("hl_gl_shadow_sw", "OpenGL State Shadowing (без PZ_Opt)", "Отсекает дублирующие GL-вызовы со сбросом на FBO/SwapBuffers (автоматически уступает PZ_Optimization).", "hatelove_gl_state_shadow", False),
                    ("hl_gl_uniform_sw", "OpenGL Uniform Shadowing (без PZ_Opt)", "Фильтрует повторные glUniform* (автоматически уступает PZ_Optimization).", "hatelove_gl_uniform_shadow", False),
                    ("hl_gl_err_sw", "Фильтр glGetError / glFinish (без PZ_Opt)", "Убирает блокирующие опросы драйвера и меняет glFinish на glFlush.", "hatelove_gl_error_filter", True),
                    ("hl_direct_ram_sw", "Контроль Direct RAM (Off-Heap)", "Отслеживает нативную память DirectByteBuffer и мягко чистит её через concurrent GC на 8 ГБ ПК.", "hatelove_direct_ram_guard", True),
                    ("hl_async_con_sw", "Async анти-спам console.txt", "Выносит запись логов игры в фоновый поток и схлопывает повторяющиеся ошибки модов.", "hatelove_async_console", True),
                    ("hl_thread_sculpt_sw", "Скульптор приоритетов потоков (без PZ_Opt)", "Повышает главный поток рендера и снижает фоновые потоки очистки/сохранения.", "hatelove_thread_sculpt", True),
                    ("hl_vram_tele_sw", "Телеметрия VRAM и 1%-low", "Раз в секунду пишет VRAM и детектор шипов в фон без нагрузки на RenderThread.", "hatelove_vram_telemetry", True),
                    ("hl_safe_mode_sw", "Безопасный режим агента (Safe Mode)", "Временно отключает все хуки агента без удаления JAR (для быстрой диагностики).", "hatelove_safe_mode", False),
                ],
            ),
        ]

        for sec_title, sec_color, rows in sections:
            sec_lbl = QLabel(sec_title)
            sec_lbl.setFont(QFont("Consolas", 8, QFont.Bold))
            sec_lbl.setStyleSheet(f"color: {sec_color}; border: none; background: transparent; letter-spacing: 1px; padding-left: 2px;")
            b_lay.addWidget(sec_lbl)

            grid = QGridLayout()
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(8)
            grid.setVerticalSpacing(6)
            for col in range(3):
                grid.setColumnStretch(col, 1)

            for idx, (attr, title, sub, key, default) in enumerate(rows):
                cell, sw = app._grid_switch_cell(title, sub, app.cfg.get(key, default), app._on_setting_changed)
                setattr(app, attr, sw)
                grid.addWidget(cell, idx // 3, idx % 3)

            b_lay.addLayout(grid)

        b_lay.addStretch(1)
        sa.setWidget(body)
        c_lay.addWidget(sa, 1)

        # Нижняя панель
        ftr = QHBoxLayout()
        ftr.setSpacing(10)
        self.count_lbl = QLabel("Активно параметров: 0 из 25")
        self.count_lbl.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        self.count_lbl.setStyleSheet(f"color: {ACCENT_MINT}; border: none; background: transparent;")
        ftr.addWidget(self.count_lbl, 1)

        done_btn = QPushButton("✓  Готово")
        done_btn.setFixedSize(140, 36)
        done_btn.setCursor(QCursor(Qt.PointingHandCursor))
        done_btn.setStyleSheet(
            f"QPushButton {{ background-color: {ACCENT_YELLOW}; color: #141416; border: none; border-radius: 10px; font-weight: 700; font-size: 12px; }}"
            "QPushButton:hover { background-color: #BEF264; }"
        )
        done_btn.clicked.connect(self.close_overlay)
        ftr.addWidget(done_btn)
        c_lay.addLayout(ftr)

        outer.addWidget(self.card)
        self.hide()

    def open_overlay(self):
        p = self.parentWidget()
        if p:
            self.setGeometry(p.rect())
        self.update_counter()
        if getattr(self.app, "path_overlay", None) is None:
            blur = QGraphicsBlurEffect(self.app.shell)
            blur.setBlurRadius(12)
            self.app.shell.setGraphicsEffect(blur)
        self.show()
        self.raise_()
        if getattr(self.app, "save_popup", None) is not None and self.app.save_popup.isVisible():
            self.app.save_popup.raise_()

    def close_overlay(self):
        if getattr(self.app, "path_overlay", None) is None:
            self.app.shell.setGraphicsEffect(None)
        self.hide()

    def update_counter(self):
        attrs = (
            "smooth_light_sw", "ui_offscreen_sw", "gl_threaded_sw", "vsync_sw",
            "rain_all_sw", "wind_sw", "deep_cpu_sw", "cam_pan_sw", "lightning_sw",
            "tex_comp_sw", "mipmaps_sw", "items_3d_sw", "high_res_items_sw",
            "melee_outline_sw", "corpse_shadows_sw", "limit_ragdolls_sw",
            "tiered_zombies_sw", "blood_decals_sw",
            "shm_sw", "gc_threads_sw", "jit_cache_sw", "zgc_uncommit_sw", "pretouch_sw",
            "ultra_stab_sw", "pzopt_fsr1_sw", "chunk_follow_sw",
            "hl_agent_sw", "hl_vram_steady_sw", "hl_gl_shadow_sw", "hl_gl_uniform_sw",
            "hl_gl_err_sw", "hl_direct_ram_sw", "hl_async_con_sw", "hl_thread_sculpt_sw", "hl_safe_mode_sw",
        )
        total = len(attrs)
        active = sum(1 for a in attrs if hasattr(self.app, a) and getattr(self.app, a).isChecked())
        self.count_lbl.setText(f"Активно параметров: {active} из {total}")
        return active, total

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self.card.geometry().contains(event.position().toPoint()):
            self.close_overlay()
            return
        super().mousePressEvent(event)


class GlassCircleControlButton(QPushButton):
    """Круглая кнопка управления окном (свернуть / закрыть) 1-в-1 как в лаунчере AFTERLIGHT."""
    def __init__(self, kind="circle_close", parent=None):
        super().__init__("", parent)
        self._kind = kind
        self._pressed = False
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFocusPolicy(Qt.NoFocus)
        self.setFlat(True)
        self.setStyleSheet("background: transparent; border: none; outline: none;")

    def hitButton(self, pos):
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0 or not self.rect().contains(pos):
            return False
        r = min(w, h) * 0.5
        dx = float(pos.x()) - w * 0.5
        dy = float(pos.y()) - h * 0.5
        return (dx * dx + dy * dy) <= (r * r)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.hitButton(event.position().toPoint()):
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self._pressed:
            self._pressed = False
            self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        rect = self.rect()
        w, h = float(rect.width()), float(rect.height())
        if w <= 4 or h <= 4:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        rf = QRectF(rect).adjusted(0.6, 0.6, -0.6, -0.6)
        path = QPainterPath()
        path.addEllipse(rf)

        p.save()
        p.setClipPath(path)

        # Базовая подложка и матовая серо-тёмная тонировка
        p.fillRect(rect, QColor(18, 22, 32, 195))
        body_grad = QLinearGradient(0, 0, 0, h)
        if self._pressed:
            body_grad.setColorAt(0.0, QColor(14, 15, 17, 124))
            body_grad.setColorAt(0.5, QColor(10, 11, 13, 144))
            body_grad.setColorAt(1.0, QColor(16, 17, 20, 128))
        else:
            body_grad.setColorAt(0.0, QColor(26, 27, 30, 58))
            body_grad.setColorAt(0.5, QColor(14, 15, 17, 78))
            body_grad.setColorAt(1.0, QColor(20, 21, 24, 66))
        p.fillRect(rect, body_grad)

        # Верхний и нижний блики
        top_sheen = QLinearGradient(0, 0, 0, h * 0.42)
        top_sheen.setColorAt(0.0, QColor(255, 255, 255, 26 if not self._pressed else 12))
        top_sheen.setColorAt(0.45, QColor(255, 255, 255, 7 if not self._pressed else 3))
        top_sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(QRectF(0, 0, w, h * 0.42), top_sheen)

        bot_sheen = QLinearGradient(0, h * 0.68, 0, h)
        bot_sheen.setColorAt(0.0, QColor(255, 255, 255, 0))
        bot_sheen.setColorAt(1.0, QColor(235, 238, 242, 22))
        p.fillRect(QRectF(0, h * 0.68, w, h * 0.32), bot_sheen)

        # Внутренний кант
        inner_path = QPainterPath()
        inner_path.addEllipse(rf.adjusted(1.2, 1.2, -1.2, -1.2))
        inner_grad = QLinearGradient(0, 0, 0, h)
        inner_grad.setColorAt(0.0, QColor(255, 255, 255, 30))
        inner_grad.setColorAt(0.5, QColor(255, 255, 255, 6))
        inner_grad.setColorAt(1.0, QColor(255, 255, 255, 18))
        p.setPen(QPen(inner_grad, 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawPath(inner_path)
        p.restore()

        # Тень и зеркальная стеклянная кромка
        p.setPen(QPen(QColor(0, 0, 0, 105), 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

        rim_grad = QLinearGradient(0, 0, w, h)
        rim_grad.setColorAt(0.00, QColor(255, 255, 255, 240))
        rim_grad.setColorAt(0.22, QColor(220, 238, 255, 120))
        rim_grad.setColorAt(0.50, QColor(255, 255, 255, 52))
        rim_grad.setColorAt(0.78, QColor(200, 228, 255, 130))
        rim_grad.setColorAt(1.00, QColor(255, 255, 255, 225))
        p.setPen(QPen(rim_grad, 1.25))
        p.drawPath(path)

        # Векторная иконка (?, — или ✕)
        cx, cy = w * 0.5, h * 0.5
        p.setPen(QPen(QColor("#F4F4F5"), 1.8, Qt.SolidLine, Qt.RoundCap))
        if self._kind == "circle_min":
            hw = min(w, h) * 0.22
            p.drawLine(QPointF(cx - hw, cy), QPointF(cx + hw, cy))
        elif self._kind == "circle_help":
            font = QFont("Segoe UI")
            font.setBold(True)
            font.setPixelSize(max(12, int(min(w, h) * 0.46)))
            p.setFont(font)
            p.setPen(QColor("#F4F4F5"))
            p.drawText(rect, Qt.AlignCenter, "?")
        else:
            d = min(w, h) * 0.19
            p.drawLine(QPointF(cx - d, cy - d), QPointF(cx + d, cy + d))
            p.drawLine(QPointF(cx + d, cy - d), QPointF(cx - d, cy + d))


class LutyOptimizerApp(QMainWindow):
    def __init__(self, force_path_demo=False, start_in_tray=False):
        super().__init__()
        self.setWindowTitle(f"HATElove_optimizator v{APP_VERSION}")
        ico_path = get_resource_path("app.ico")
        if ico_path:
            self.setWindowIcon(QIcon(ico_path))
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self._apply_adaptive_geometry()

        # Размер и позиция 1-в-1 как у лаунчера AFTERLIGHT
        scr = QApplication.primaryScreen().availableGeometry()
        target_w = min(1160, int(scr.width() * 0.82))
        target_h = int(target_w * 9 / 16)
        if target_h > int(scr.height() * 0.86):
            target_h = int(scr.height() * 0.86)
            target_w = int(target_h * 16 / 9)
        self.setMinimumSize(min(960, target_w), min(540, target_h))
        self.resize(target_w, target_h)
        self.move(
            scr.x() + (scr.width() - target_w) // 2,
            scr.y() + (scr.height() - target_h) // 2,
        )

        has_cfg_file = os.path.isfile(CONFIG_PATH)
        self.cfg = load_config()
        opt_newer = (
            os.path.isfile(OPTIONS_PATH)
            and (
                (not has_cfg_file)
                or (os.path.getmtime(OPTIONS_PATH) > os.path.getmtime(CONFIG_PATH) + 1.0)
            )
        )
        if opt_newer and sync_cfg_from_game_options(self.cfg):
            save_config(self.cfg)
        self._last_options_mtime = os.path.getmtime(OPTIONS_PATH) if os.path.isfile(OPTIONS_PATH) else 0.0
        self.specs = None
        self.running = True
        self._drag_pos = None
        self.nav_buttons = {}
        self.preset_cards = {}
        self.sys_switches = {}
        self.path_overlay = None
        self.switches_overlay = None
        self.launcher_win = None
        self._fade_anim = None
        self._force_path_demo = force_path_demo
        self._start_in_tray = start_in_tray
        self._force_quit = False
        self._tray_notified = False
        self._mod_update_prompted = set()
        self._bg_mod_updating = False
        self._bg_updating_mods = set()
        self.tray_icon = None
        self.save_popup = None
        self._ui_ready = False

        self._latest_zb_tag = ""
        self._latest_zb_has_assets = False
        self._latest_pzo_tag = ""

        self.signals = TelemetrySignals()
        self.signals.hw_ready.connect(self._on_hw_ready)
        self.signals.stats_tick.connect(self._on_stats_tick)
        self.signals.mod_releases_ready.connect(self._on_mod_releases_ready)
        self.signals.mod_auto_updated.connect(self._on_mod_auto_updated)
        self.signals.mod_update_state.connect(self.refresh_mod_buttons)
        self.signals.auto_apply_done.connect(self._on_auto_apply_done)
        self.signals.server_status_ready.connect(self._on_server_status_ready)
        self.signals.activate_requested.connect(self._on_activate_requested)
        self._last_active_view = "launcher" if self.cfg.get("launcher_priority", False) else "optimizer"
        self._ipc_sock = None
        self._start_ipc_server()
        self._auto_apply_busy = False
        self._auto_apply_pending = False
        self._auto_apply_timer = QTimer(self)
        self._auto_apply_timer.setSingleShot(True)
        self._auto_apply_timer.timeout.connect(self._start_bg_auto_apply)

        self.build_ui()
        self.switches_overlay = SwitchesGridOverlay(self.centralWidget(), self)
        self.save_popup = SaveToastPopup(self.centralWidget())
        self.select_tab(0)
        self.refresh_summary()
        self._set_save_btn_mode("idle")
        self._ui_ready = True
        self._check_path_guard()

        self._setup_tray()
        self._mod_check_timer = QTimer(self)
        self._mod_check_timer.timeout.connect(
            lambda: threading.Thread(target=self._bg_check_mod_releases, daemon=True).start()
        )
        self._mod_check_timer.start(45 * 60 * 1000)

        self._srv_poll_timer = QTimer(self)
        self._srv_poll_timer.timeout.connect(self._refresh_afterlight_status)
        self._srv_poll_timer.start(30 * 1000)
        QTimer.singleShot(800, self._refresh_afterlight_status)
        QTimer.singleShot(1400, self._check_agent_crash_notice)

        threading.Thread(target=self._bg_detect_specs, daemon=True).start()
        threading.Thread(target=self._bg_telemetry_loop, daemon=True).start()
        threading.Thread(target=self._bg_check_mod_releases, daemon=True).start()

    def _active_modal_parent(self):
        if self.launcher_win is not None and self.launcher_win.isVisible():
            return self.launcher_win
        return self

    def show_info(self, title, body):
        CleanDialog(self._active_modal_parent(), title, body, ok_text="Понятно").exec()

    def _check_agent_crash_notice(self):
        st = _load_agent_crash_state()
        if not st.get("pending_notice"):
            return
        st["pending_notice"] = False
        _save_agent_crash_state(st)
        self.show_info(
            "Crash Watchdog: защита запуска",
            f"Последний запуск Project Zomboid завершился слишком быстро ({st.get('duration_sec', '?')} с, "
            f"код {st.get('exit_code', '?')}, {st.get('crash_ts', '')}).\n\n"
            "Для защиты игры HATElove Agent (hatelove-agent.jar) автоматически переведён в режим обхода "
            "на один следующий запуск.\n\n"
            f"Подробности можно посмотреть в {HATELOVE_AGENT_LOG_PATH} и во вкладке «Диагностика»."
        )

    def _on_server_status_ready(self, info):
        if hasattr(self, "server_banner"):
            self.server_banner.update_live_status(info)
        if self.launcher_win is not None:
            self.launcher_win.update_live_status(info)

    def _refresh_afterlight_status(self):
        def _worker():
            info = query_a2s_info(ServerVoteBanner.SERVER_IP, ServerVoteBanner.SERVER_PORT, timeout=2.0)
            self.signals.server_status_ready.emit(info)
        threading.Thread(target=_worker, daemon=True).start()

    def open_afterlight_launcher(self):
        from afterlight_launcher import AfterlightLauncherWindow
        self._last_active_view = "launcher"
        if self.launcher_win is None:
            self.launcher_win = AfterlightLauncherWindow(self)
        if self.isVisible():
            self.launcher_win.setGeometry(self.geometry())
        self.hide()
        self._bring_window_to_front(self.launcher_win)
        self._refresh_afterlight_status()

    def open_optimizer_from_launcher(self):
        self._last_active_view = "optimizer"
        if self.launcher_win is not None:
            if self.launcher_win.isVisible():
                self.setGeometry(self.launcher_win.geometry())
            self.launcher_win.hide()
        self._bring_window_to_front(self)

    def _start_ipc_server(self):
        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.bind(("127.0.0.1", 0))
            srv.listen(4)
            srv.settimeout(1.0)
            self._ipc_sock = srv
            port = srv.getsockname()[1]
            with open(SINGLE_INSTANCE_IPC_PATH, "w", encoding="utf-8") as f:
                json.dump({"pid": os.getpid(), "port": port}, f)

            def _loop():
                while self.running and self._ipc_sock is not None:
                    try:
                        conn, _ = srv.accept()
                    except socket.timeout:
                        continue
                    except OSError:
                        break
                    try:
                        data = conn.recv(64).decode("utf-8", errors="ignore").strip() or "SHOW"
                        conn.sendall(b"OK\n")
                    except Exception:
                        data = "SHOW"
                    finally:
                        try:
                            conn.close()
                        except Exception:
                            pass
                    if self.running:
                        self.signals.activate_requested.emit(data)

            threading.Thread(target=_loop, daemon=True).start()
        except Exception:
            self._ipc_sock = None

    def _stop_ipc_server(self):
        sock = getattr(self, "_ipc_sock", None)
        self._ipc_sock = None
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass
        try:
            if os.path.isfile(SINGLE_INSTANCE_IPC_PATH):
                with open(SINGLE_INSTANCE_IPC_PATH, "r", encoding="utf-8") as f:
                    info = json.load(f)
                if int(info.get("pid") or 0) == os.getpid():
                    os.remove(SINGLE_INSTANCE_IPC_PATH)
        except Exception:
            pass
        release_single_instance_lock()

    def _bring_window_to_front(self, win):
        if win is None:
            return
        if win.isMinimized():
            win.showNormal()
        else:
            win.show()
        win.raise_()
        win.activateWindow()
        try:
            hwnd = int(win.winId())
            if ctypes.windll.user32.IsIconic(hwnd):
                ctypes.windll.user32.ShowWindow(hwnd, 9)
            ctypes.windll.user32.SetForegroundWindow(hwnd)
        except Exception:
            pass
        modal = QApplication.activeModalWidget()
        if modal is not None and modal is not win:
            modal.raise_()
            modal.activateWindow()

    def _on_activate_requested(self, cmd):
        # 1. Если какое-то окно уже открыто (даже свёрнуто) — поднимаем именно его
        if self.launcher_win is not None and self.launcher_win.isVisible():
            self._bring_window_to_front(self.launcher_win)
            return
        if self.isVisible():
            self._bring_window_to_front(self)
            return
        # 2. Если программа в трее — восстанавливаем актуальное окно
        if cmd == "SHOW_LAUNCHER" or self._last_active_view == "launcher":
            self.open_afterlight_launcher()
        else:
            self.open_optimizer_from_launcher()
        self._refresh_afterlight_status()

    def edit_afterlight_creds(self, launch_after=False):
        dlg = AfterlightLoginDialog(self._active_modal_parent(), self.cfg, launch_after=launch_after)
        if dlg.exec() != QDialog.Accepted:
            return False
        vals = dlg.get_values()

        enc_accounts = []
        for acc in vals["accounts"]:
            enc_accounts.append({
                "user": acc["user"],
                "pass_enc": dpapi_encrypt(acc["pass"]),
                "srv_pass_enc": dpapi_encrypt(acc["srv_pass"]),
                "relay": bool(acc["relay"]),
            })

        self.cfg["afterlight_accounts"] = enc_accounts
        self.cfg["afterlight_active_account"] = vals["active_user"]

        active_acc = get_active_afterlight_account(self.cfg)
        if active_acc:
            self.cfg["afterlight_user"] = active_acc["user"]
            self.cfg["afterlight_pass_enc"] = active_acc["pass_enc"]
            self.cfg["afterlight_srv_pass_enc"] = active_acc["srv_pass_enc"]
            self.cfg["afterlight_steam_relay"] = active_acc["relay"]
        else:
            self.cfg["afterlight_user"] = ""
            self.cfg["afterlight_pass_enc"] = ""
            self.cfg["afterlight_srv_pass_enc"] = ""
            self.cfg["afterlight_steam_relay"] = False

        self.cfg["launcher_priority"] = vals["launcher_priority"]
        self.cfg["autostart_launcher"] = vals["autostart_launcher"]

        if vals["autostart_launcher"]:
            self.cfg["autostart_tray"] = False
            if "autostart_tray" in self.sys_switches:
                self.sys_switches["autostart_tray"].setChecked(False, emit=False)
            set_windows_autostart_launcher(True)
        elif not self.cfg.get("autostart_tray", False):
            set_windows_autostart_launcher(False)

        save_config(self.cfg)
        if self.launcher_win is not None and hasattr(self.launcher_win, "refresh_account_ui"):
            self.launcher_win.refresh_account_ui()
        if self.isVisible():
            sub_txt = f"Активный: {self.cfg['afterlight_user']}" if self.cfg["afterlight_user"] else "Настройки лаунчера обновлены"
            self._show_save_popup("Профили сохранены", sub_txt)
        if launch_after and self.cfg["afterlight_user"]:
            self.launch_afterlight_autoconnect()
        return True

    def launch_afterlight_autoconnect(self):
        pz_dir = self.path_entry.text().strip() or self.cfg.get("pz_dir", "")
        pz_exe = os.path.join(pz_dir, "ProjectZomboid64.exe") if pz_dir else ""
        if not pz_exe or not os.path.isfile(pz_exe):
            self.show_info("Папка игры не найдена", "Укажите правильную папку с Project Zomboid на главной вкладке.")
            return
        if is_process_running({"projectzomboid64.exe"}):
            self.show_info("Игра уже запущена", "Закройте текущее окно Project Zomboid перед повторным входом.")
            return

        active_acc = get_active_afterlight_account(self.cfg)
        if not active_acc or not active_acc.get("user"):
            ask = CleanDialog(
                self._active_modal_parent(),
                "Профиль не создан",
                "Для быстрого входа на AFTERLIGHT нужно создать профиль (логин и пароль аккаунта).\n\nСоздать профиль сейчас?",
                ok_text="Создать профиль",
                cancel_text="Отмена",
            )
            if ask.exec() == QDialog.Accepted:
                self.edit_afterlight_creds(launch_after=True)
            return

        pzo_present = is_pzopt_present(pz_dir)
        pzo_current = is_pzopt_installed_current(pz_dir) if pzo_present else False
        had_pzo_before = (
            pzo_present
            or os.path.isfile(os.path.join(pz_dir, "pzopt-installed.txt"))
            or os.path.isdir(os.path.join(ZOMBOID_USER_DIR, "pzopt"))
        )

        if (not pzo_present or not pzo_current) and not getattr(self, "_pzopt_prompted_session", False):
            self._pzopt_prompted_session = True
            if had_pzo_before:
                dlg_title = "Доступно обновление оптимизатора"
                dlg_body = (
                    "Вышло обновление Project Zomboid (или файлы модуля устарели).\n"
                    "Чтобы игра не вылетала и сохранила высокий FPS, нужно скачать новое обновление PZ_Optimization.\n\n"
                    "Обновить оптимизатор сейчас перед входом на сервер?"
                )
                dlg_ok = "Скачать обновление"
                dlg_cancel = "Запустить без обновления"
                loader_title = "Обновление PZ_Optimization"
            else:
                dlg_title = "Оптимизатор не установлен"
                dlg_body = (
                    "В папке Project Zomboid не найден модуль PZ_Optimization — он значительно повышает FPS "
                    "и убирает фризы на Build 42.\n\nУстановить его сейчас перед входом на сервер?"
                )
                dlg_ok = "Установить оптимизатор"
                dlg_cancel = "Запустить без него"
                loader_title = "Установка PZ_Optimization"

            ask_opt = CleanDialog(
                self._active_modal_parent(),
                dlg_title,
                dlg_body,
                ok_text=dlg_ok,
                cancel_text=dlg_cancel,
            )
            if ask_opt.exec() == QDialog.Accepted:
                specs = self.specs or detect_system_specs()
                self.specs = specs
                cfg_now = self.collect_config()
                ok_pzo, msg_pzo = self.run_with_loader(
                    loader_title,
                    "Скачивание и установка актуальной версии PZ_Optimization...",
                    lambda emit: install_pz_optimization(pz_dir, specs=specs, cfg=cfg_now, stage_cb=emit),
                )
                self.refresh_mod_buttons()
                if not ok_pzo:
                    self.show_info("Ошибка установки PZ_Optimization", msg_pzo)

        if not is_steam_logged_in():
            ok_steam, steam_msg = self.run_with_loader(
                "Запуск Steam",
                "Steam не запущен — пробуем запустить автоматически...",
                lambda emit: ensure_steam_running(stage_cb=emit),
            )
            if not ok_steam:
                self.show_info("Не удалось запустить Steam", steam_msg)
                return

        user = active_acc["user"]
        pwd = dpapi_decrypt(active_acc.get("pass_enc", ""))
        srv_pwd = dpapi_decrypt(active_acc.get("srv_pass_enc", ""))
        use_relay = bool(active_acc.get("relay", False))

        self.save_all(silent=True)
        ensure_autoconnect_mod_installed()
        write_autoconnect_token(
            ServerVoteBanner.SERVER_IP,
            ServerVoteBanner.SERVER_PORT,
            user, pwd, srv_pwd, use_relay,
        )

        target_addr = f"{ServerVoteBanner.SERVER_IP}:{ServerVoteBanner.SERVER_PORT}"
        if IS_COMPILED:
            cmd = [get_app_exe_path(), pz_exe, "+connect", target_addr]
        else:
            cmd = [sys.executable, os.path.abspath(__file__), pz_exe, "+connect", target_addr]

        subprocess.Popen(cmd, cwd=APP_DIR)
        self._show_save_popup("Вход на AFTERLIGHT", f"Запуск PZ · аккаунт {user}")

    def build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)

        self.shell = QFrame()
        self.shell.setObjectName("mainShell")
        self.shell.setStyleSheet(f"""
            QFrame#mainShell {{
                background-color: {BG_OUTER_GLASS};
                border: 1px solid {BORDER_SOFT};
                border-radius: 12px;
            }}
            QScrollArea {{ background: transparent; border: none; }}
            QScrollBar:vertical {{ background: transparent; width: 6px; }}
            QScrollBar::handle:vertical {{ background: rgba(255,255,255,45); border-radius: 3px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
        """)
        shadow = QGraphicsDropShadowEffect(self.shell)
        shadow.setBlurRadius(32)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 190))
        # Native DWM shadow used with blur
        outer.addWidget(self.shell)

        self.root_lay = QHBoxLayout(self.shell)
        self.root_lay.setContentsMargins(14, 14, 20, 14)
        self.root_lay.setSpacing(18)
        root_lay = self.root_lay

        # ---- LEFT SIDEBAR (PREMIUM ALIGNED) ----
        self.rail = QFrame()
        self.rail.setFixedWidth(202)
        self.rail.setStyleSheet("background-color: rgba(7, 8, 8, 242); border-radius: 16px; border: 1px solid rgba(255, 255, 255, 16);")
        rail = self.rail
        self.r_lay = QVBoxLayout(rail)
        self.r_lay.setContentsMargins(14, 22, 14, 16)
        self.r_lay.setSpacing(6)
        r_lay = self.r_lay

        brand_box = QVBoxLayout()
        brand_box.setSpacing(2)
        brand_box.setContentsMargins(10, 0, 8, 8)
        logo = QLabel("HATElove")
        logo.setFont(QFont("Segoe UI", 15, QFont.Bold))
        logo.setStyleSheet("color: #FFFFFF; letter-spacing: 0.5px; background: transparent; border: none;")
        sub_logo = QLabel("OPTIMIZATION")
        sub_logo.setFont(QFont("Consolas", 8, QFont.Bold))
        sub_logo.setStyleSheet("color: #A3E635; letter-spacing: 2.5px; background: transparent; border: none;")
        brand_box.addWidget(logo)
        brand_box.addWidget(sub_logo)
        r_lay.addLayout(brand_box)

        sep_top = QFrame()
        sep_top.setFixedHeight(1)
        sep_top.setStyleSheet("background-color: rgba(255, 255, 255, 14); border: none; margin: 4px 6px 10px 6px;")
        r_lay.addWidget(sep_top)

        nav_items = [
            (0, "⊞", "ГЛАВНАЯ"),
            (1, "⚡", "ГРАФИКА И JAVA"),
            (2, "⚙", "СИСТЕМА"),
            (3, "◈", "ШЕЙДЕР"),
            (4, "▣", "ДИАГНОСТИКА"),
        ]
        for idx, icon, label in nav_items:
            btn = QPushButton("")
            btn.setFixedHeight(42)
            btn.setCursor(QCursor(Qt.PointingHandCursor))
            bl = QHBoxLayout(btn)
            bl.setContentsMargins(14, 0, 12, 0)
            bl.setSpacing(12)

            ic_lbl = QLabel(icon)
            ic_lbl.setFixedWidth(20)
            ic_lbl.setAlignment(Qt.AlignCenter)
            ic_lbl.setFont(QFont("Segoe UI Symbol", 11))
            ic_lbl.setAttribute(Qt.WA_TransparentForMouseEvents)

            tx_lbl = QLabel(label)
            tx_lbl.setFont(QFont("Segoe UI", 9, QFont.Bold))
            tx_lbl.setAttribute(Qt.WA_TransparentForMouseEvents)

            bl.addWidget(ic_lbl)
            bl.addWidget(tx_lbl, 1)

            btn.clicked.connect(lambda _=False, i=idx: self.select_tab(i))
            r_lay.addWidget(btn)
            self.nav_buttons[idx] = btn

        r_lay.addStretch()

        self.server_banner = ServerVoteBanner(
            on_open_launcher=self.open_afterlight_launcher,
            on_open_vote=lambda: self._show_save_popup("WARGM", "Открыта страница сервера AFTERLIGHT"),
            on_copy_ip=lambda: self._show_save_popup("IP скопирован", "91.214.70.118:16261 в буфере обмена"),
            on_join_server=self.open_afterlight_launcher,
            on_edit_creds=lambda: self.edit_afterlight_creds(launch_after=False),
        )
        r_lay.addWidget(self.server_banner)
        r_lay.addSpacing(8)

        # Кнопки Telegram и Twitch
        soc_row = QHBoxLayout()
        soc_row.setSpacing(8)
        tg_btn = QPushButton("Telegram")
        tg_btn.setFixedHeight(32)
        tg_btn.setCursor(QCursor(Qt.PointingHandCursor))
        tg_btn.setFont(QFont("Segoe UI", 8, QFont.Bold))
        tg_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(34, 158, 217, 22);
                color: #38BDF8;
                border: 1px solid rgba(34, 158, 217, 55);
                border-radius: 9px;
            }
            QPushButton:hover {
                background-color: rgba(34, 158, 217, 45);
                color: #FFFFFF;
            }
        """)
        tg_btn.clicked.connect(lambda: webbrowser.open("https://t.me/hatelove_ttv"))

        tw_btn = QPushButton("Twitch")
        tw_btn.setFixedHeight(32)
        tw_btn.setCursor(QCursor(Qt.PointingHandCursor))
        tw_btn.setFont(QFont("Segoe UI", 8, QFont.Bold))
        tw_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(145, 70, 255, 22);
                color: #C084FC;
                border: 1px solid rgba(145, 70, 255, 55);
                border-radius: 9px;
            }
            QPushButton:hover {
                background-color: rgba(145, 70, 255, 45);
                color: #FFFFFF;
            }
        """)
        tw_btn.clicked.connect(lambda: webbrowser.open("https://www.twitch.tv/hatelove_ttv"))

        soc_row.addWidget(tg_btn, 1)
        soc_row.addWidget(tw_btn, 1)
        r_lay.addLayout(soc_row)
        r_lay.addSpacing(6)

        self.save_ic = QPushButton("✓  СОХРАНЕНО")
        self.save_ic.setFixedHeight(38)
        self.save_ic.setCursor(QCursor(Qt.PointingHandCursor))
        self.save_ic.setFont(QFont("Segoe UI", 9, QFont.Bold))
        self.save_ic.setStyleSheet("""
            QPushButton {
                background-color: rgba(163, 230, 53, 24);
                color: #A3E635;
                border: 1px solid rgba(163, 230, 53, 65);
                border-radius: 10px;
                letter-spacing: 0.5px;
            }
            QPushButton:hover {
                background-color: rgba(163, 230, 53, 45);
                color: #ECFCCB;
            }
        """)
        self.save_ic.clicked.connect(lambda: self.save_all(silent=False))
        r_lay.addWidget(self.save_ic)
        root_lay.addWidget(rail)

        # ---- RIGHT CONTENT AREA ----
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 4, 0, 4)
        right_col.setSpacing(14)

        # Top Header Bar
        hdr = QHBoxLayout()
        self.page_title = QLabel("HATELOVE OPTIMIZATION")
        self.page_title.setFont(QFont("Segoe UI", 20, QFont.Bold))
        self.page_title.setStyleSheet(f"color: {TEXT_MAIN};")
        hdr.addWidget(self.page_title)

        self.ver_lbl = QLabel(f"v{APP_VERSION}")
        self.ver_lbl.setFont(QFont("Consolas", 10, QFont.Bold))
        self.ver_lbl.setStyleSheet(f"color: {TEXT_SUB}; padding-left: 6px; padding-bottom: 4px; border: none; background: transparent;")
        hdr.addWidget(self.ver_lbl, 0, Qt.AlignBottom)
        hdr.addStretch()

        self.toast_lbl = QLabel("")
        self.toast_lbl.setFont(QFont("Segoe UI", 9, QFont.Bold))
        self.toast_lbl.setStyleSheet(f"color: {ACCENT_MINT}; padding-right: 8px;")
        hdr.addWidget(self.toast_lbl)

        self.pz_pill = QLabel("  ●  Игра не запущена  ")
        self.pz_pill.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        self.pz_pill.setFixedHeight(32)
        self.pz_pill.setStyleSheet(f"background-color: {BG_CARD}; color: {TEXT_SUB}; border-radius: 16px; padding: 0 10px;")
        hdr.addWidget(self.pz_pill)

        icon_btn_css = f"QPushButton {{ background-color: {BG_CARD}; color: {TEXT_MAIN}; border: none; border-radius: 16px; font-weight: 700; }} QPushButton:hover {{ background-color: {BG_CARD_ALT}; }}"

        ctrl_sz = max(32, int(self.height() * 0.052))

        help_b = GlassCircleControlButton("circle_help")
        help_b.setFixedSize(ctrl_sz, ctrl_sz)
        help_b.setToolTip("Справка")
        help_b.clicked.connect(lambda: self.show_info(
            "Как пользоваться программой",
            "1. Нажмите «Автонастройка» на главном экране — программа сама подберёт параметры под ваш ПК.\n\n"
            "2. Скопируйте строку «Параметры запуска Steam» и вставьте её в Steam: ПКМ по Project Zomboid → Свойства → Параметры запуска.\n\n"
            "3. Запускайте игру как обычно через Steam. После выхода из игры настройки Windows вернутся обратно."
        ))
        hdr.addWidget(help_b)

        min_b = GlassCircleControlButton("circle_min")
        min_b.setFixedSize(ctrl_sz, ctrl_sz)
        min_b.clicked.connect(self.showMinimized)
        hdr.addWidget(min_b)

        cls_b = GlassCircleControlButton("circle_close")
        cls_b.setFixedSize(ctrl_sz, ctrl_sz)
        cls_b.clicked.connect(self.close)
        hdr.addWidget(cls_b)
        right_col.addLayout(hdr)

        # Stack
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background: transparent;")
        right_col.addWidget(self.stack, 1)

        self.stack.addWidget(self._wrap_tab_scroll(self._build_home_tab()))
        self.stack.addWidget(self._wrap_tab_scroll(self._build_graphics_tab()))
        self.stack.addWidget(self._wrap_tab_scroll(self._build_system_tab()))
        self.stack.addWidget(self._wrap_tab_scroll(self._build_shader_tab()))
        self.stack.addWidget(self._wrap_tab_scroll(self._build_diag_tab()))

        root_lay.addLayout(right_col, 1)

        # Уголок ручного ресайза безрамочного окна + debounce-таймер масштабирования
        self._size_grip = QSizeGrip(self.shell)
        self._size_grip.setFixedSize(16, 16)
        self._size_grip.setToolTip("Потяните, чтобы изменить размер окна")
        self._size_grip.setStyleSheet(
            "QSizeGrip { background-color: rgba(163, 230, 53, 55); border-radius: 4px; }"
            "QSizeGrip:hover { background-color: rgba(163, 230, 53, 140); }"
        )
        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.timeout.connect(self._apply_responsive_scale)

    def _card(self, bg=BG_CARD_GLASS, radius=20):
        c = QFrame()
        c.setStyleSheet(f"QFrame {{ background-color: {bg}; border: 1px solid {BORDER_SOFT}; border-radius: {radius}px; }}")
        return c

    def _sep(self):
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background-color: {BORDER_SOFT}; border: none;")
        return line

    def _grid_switch_cell(self, title, sub, initial, callback=None):
        cell = QFrame()
        cell.setFixedHeight(46)
        cell.setStyleSheet(
            f"QFrame {{ background-color: rgba(36, 36, 42, 235); border: 1px solid {BORDER_SOFT}; border-radius: 11px; }}"
            f"QFrame:hover {{ background-color: rgba(44, 44, 52, 245); border: 1px solid {BORDER_LIGHT}; }}"
        )
        lay = QHBoxLayout(cell)
        lay.setContentsMargins(10, 5, 10, 5)
        lay.setSpacing(6)

        t = QLabel(title)
        t.setFont(QFont("Segoe UI", 8, QFont.DemiBold))
        t.setWordWrap(True)
        t.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        t.setStyleSheet(f"color: {TEXT_MAIN}; border: none; background: transparent;")
        lay.addWidget(t, 1)

        if sub:
            lay.addWidget(HelpBadge(sub, anchor=cell), 0, Qt.AlignVCenter)

        sw = MatteSwitch(initial)
        if callback:
            sw.toggled.connect(callback)
        lay.addWidget(sw, 0, Qt.AlignVCenter)
        return cell, sw

    def _switch_row(self, title, sub, initial, callback=None):
        row = QWidget()
        row.setStyleSheet("background: transparent; border: none;")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 1, 16, 1)
        lay.setSpacing(6)
        t = QLabel(title)
        t.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        t.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")
        lay.addWidget(t)
        if sub:
            lay.addWidget(HelpBadge(sub, anchor=t))
        lay.addStretch(1)
        sw = MatteSwitch(initial)
        if callback:
            sw.toggled.connect(callback)
        lay.addWidget(sw)
        return row, sw

    # -------------------- TAB 0: HOME (REFERENCE STYLE) --------------------

    def _build_home_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)

        top_row = QHBoxLayout()
        top_row.setSpacing(16)

        # ---- HERO CARD (LEFT, WITH RACCOON + 4 METRICS BAR) ----
        hero = QFrame()
        hero.setStyleSheet(f"""
            QFrame {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(40, 40, 46, 232), stop:0.6 rgba(28, 28, 33, 228), stop:1 rgba(20, 20, 24, 228));
                border: 1px solid {BORDER_LIGHT};
                border-radius: 22px;
            }}
        """)
        h_lay = QVBoxLayout(hero)
        h_lay.setContentsMargins(24, 22, 24, 18)
        h_lay.setSpacing(14)

        hero_mid = QHBoxLayout()
        hero_mid.setSpacing(12)

        left_txt = QVBoxLayout()
        left_txt.setSpacing(8)
        sub_tag = QLabel("Автоматическая настройка")
        sub_tag.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        sub_tag.setStyleSheet("color: #D4D4D8; border: none; background: transparent;")
        left_txt.addWidget(sub_tag)

        big_t = QLabel("Оптимизация\nProject Zomboid")
        big_t.setFont(QFont("Segoe UI", 22, QFont.Bold))
        big_t.setStyleSheet("color: #FFFFFF; border: none; background: transparent;")
        left_txt.addWidget(big_t)

        self.hw_lbl = QLabel("Определение параметров ПК...")
        self.hw_lbl.setFont(QFont("Segoe UI", 8))
        self.hw_lbl.setStyleSheet("color: #D4D4D8; border: none; background: transparent;")
        self.hw_lbl.setWordWrap(True)
        left_txt.addWidget(self.hw_lbl)
        left_txt.addSpacing(6)

        auto_btn = QPushButton("Автонастройка")
        auto_btn.setFixedSize(168, 42)
        auto_btn.setCursor(QCursor(Qt.PointingHandCursor))
        auto_btn.setStyleSheet("""
            QPushButton {
                background-color: #FFFFFF;
                color: #141416;
                border: none;
                border-radius: 12px;
                font-weight: 700;
                font-size: 13px;
            }
            QPushButton:hover { background-color: #E4E4E7; }
        """)
        auto_btn.clicked.connect(self.run_auto_tune)
        left_txt.addWidget(auto_btn)
        left_txt.addStretch()
        hero_mid.addLayout(left_txt, 1)

        # Raccoon mascot container
        self.mascot_lbl = QLabel()
        self.mascot_lbl.setFixedSize(190, 190)
        self.mascot_lbl.setAlignment(Qt.AlignCenter)
        self.mascot_lbl.setStyleSheet("border: none; background: transparent;")
        self._mascot_orig_pix = None
        r_path = get_resource_path("raccoon.png")
        if r_path:
            self._mascot_orig_pix = QPixmap(r_path)
            pix = self._mascot_orig_pix.scaled(190, 190, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.mascot_lbl.setPixmap(pix)
        else:
            self.mascot_lbl.setText("🦝")
            self.mascot_lbl.setFont(QFont("Segoe UI Emoji", 120))
        hero_mid.addWidget(self.mascot_lbl, 0, Qt.AlignBottom | Qt.AlignRight)
        h_lay.addLayout(hero_mid, 1)

        # Bottom Glass Metrics Strip (4 metrics + Launch button)
        strip = QFrame()
        strip.setFixedHeight(74)
        strip.setStyleSheet("""
            QFrame {
                background-color: rgba(14, 14, 17, 215);
                border: 1px solid rgba(255, 255, 255, 28);
                border-radius: 16px;
            }
        """)
        s_lay = QHBoxLayout(strip)
        s_lay.setContentsMargins(18, 8, 14, 8)
        s_lay.setSpacing(14)

        def make_metric(val_init, label, dot_col):
            box = QVBoxLayout()
            box.setSpacing(1)
            v = QLabel(val_init)
            v.setFont(QFont("Segoe UI", 16, QFont.Bold))
            v.setStyleSheet("color: #FFFFFF; border: none; background: transparent;")
            l = QLabel(f"<span style='color:{dot_col};'>●</span>  {label}")
            l.setFont(QFont("Segoe UI", 8))
            l.setStyleSheet("color: #D4D4D8; border: none; background: transparent;")
            box.addWidget(v)
            box.addWidget(l)
            return box, v

        b1, self.m_cpu = make_metric("0%", "CPU", ACCENT_BLUE)
        b2, self.m_ram = make_metric("0G", "ОЗУ", ACCENT_ORANGE)
        b3, self.m_fps = make_metric("90", "Лимит FPS", ACCENT_MINT)
        b4, self.m_boost = make_metric("90%", "Ускорение", ACCENT_YELLOW)
        for b in (b1, b2, b3, b4):
            s_lay.addLayout(b, 1)

        play_btn = QPushButton("▶")
        play_btn.setFixedSize(42, 42)
        play_btn.setToolTip("Запустить Project Zomboid")
        play_btn.setCursor(QCursor(Qt.PointingHandCursor))
        play_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {BG_RAIL};
                color: #FFFFFF;
                border: none;
                border-radius: 21px;
                font-size: 14px;
            }}
            QPushButton:hover {{ background-color: {ACCENT_YELLOW}; color: #141416; }}
        """)
        play_btn.clicked.connect(lambda: (self.save_all(silent=True), webbrowser.open("steam://rungameid/108600")))
        s_lay.addWidget(play_btn)
        h_lay.addWidget(strip)
        top_row.addWidget(hero, 15)

        # ---- RIGHT COLUMN (WAVE CHART + LIVE OPTIONS CARD) ----
        right_stack = QVBoxLayout()
        right_stack.setSpacing(16)

        chart_card = self._card()
        cc_lay = QVBoxLayout(chart_card)
        cc_lay.setContentsMargins(18, 16, 18, 14)
        cc_top = QHBoxLayout()
        ct = QLabel("Нагрузка в реальном времени")
        ct.setFont(QFont("Segoe UI", 10, QFont.Bold))
        ct.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")
        cc_top.addWidget(ct)
        cc_top.addStretch()
        cl = QLabel(f"<span style='color:{ACCENT_YELLOW};'>● CPU</span>  <span style='color:#D4D4D8;'>● RAM</span>")
        cl.setFont(QFont("Segoe UI", 8))
        cl.setStyleSheet("border: none;")
        cc_top.addWidget(cl)
        cc_lay.addLayout(cc_top)
        self.wave_chart = SmoothWaveChart()
        cc_lay.addWidget(self.wave_chart, 1)
        right_stack.addWidget(chart_card, 3)

        status_card = self._card()
        sc_lay = QVBoxLayout(status_card)
        sc_lay.setContentsMargins(18, 16, 18, 16)
        sc_lay.setSpacing(8)
        st_h = QLabel("Текущий профиль")
        st_h.setFont(QFont("Segoe UI", 10, QFont.Bold))
        st_h.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")
        sc_lay.addWidget(st_h)

        self.summary_lbl = QLabel("")
        self.summary_lbl.setFont(QFont("Segoe UI", 9))
        self.summary_lbl.setStyleSheet(f"color: {TEXT_SUB}; border: none;")
        self.summary_lbl.setWordWrap(True)
        sc_lay.addWidget(self.summary_lbl)

        self.options_live_lbl = QLabel("")
        self.options_live_lbl.setFont(QFont("Consolas", 9, QFont.Bold))
        self.options_live_lbl.setStyleSheet(f"color: {ACCENT_MINT}; border: none;")
        self.options_live_lbl.setWordWrap(True)
        sc_lay.addWidget(self.options_live_lbl)

        self.obs_warn_lbl = QLabel("")
        self.obs_warn_lbl.setFont(QFont("Segoe UI", 8, QFont.Bold))
        self.obs_warn_lbl.setStyleSheet(
            f"background-color: rgba(249, 115, 22, 26); color: {ACCENT_ORANGE}; "
            "border: 1px solid rgba(249, 115, 22, 85); border-radius: 8px; padding: 4px 8px;"
        )
        self.obs_warn_lbl.setWordWrap(True)
        self.obs_warn_lbl.hide()
        sc_lay.addWidget(self.obs_warn_lbl)

        sc_btns = QHBoxLayout()
        sc_btns.setSpacing(8)
        details_btn = QPushButton("Все настройки")
        details_btn.setFixedHeight(34)
        details_btn.setCursor(QCursor(Qt.PointingHandCursor))
        details_btn.setStyleSheet(
            f"QPushButton {{ background-color: rgba(163, 230, 53, 28); color: {ACCENT_YELLOW}; "
            "border: 1px solid rgba(163, 230, 53, 85); border-radius: 10px; font-weight: 700; font-size: 11px; }}"
            "QPushButton:hover { background-color: rgba(163, 230, 53, 50); color: #ECFCCB; }"
        )
        details_btn.clicked.connect(self.open_profile_details)
        sc_btns.addWidget(details_btn, 1)

        hud_btn = QPushButton("Тест HUD")
        hud_btn.setFixedHeight(34)
        hud_btn.setCursor(QCursor(Qt.PointingHandCursor))
        hud_btn.setStyleSheet(f"QPushButton {{ background-color: {BG_CARD_ALT}; color: {TEXT_MAIN}; border: none; border-radius: 10px; font-weight: 600; font-size: 11px; }} QPushButton:hover {{ background-color: #4A4A52; }}")
        hud_btn.clicked.connect(self.test_hud)
        sc_btns.addWidget(hud_btn, 1)
        sc_lay.addLayout(sc_btns)
        right_stack.addWidget(status_card, 2)

        top_row.addLayout(right_stack, 10)
        lay.addLayout(top_row, 1)

        # ---- BOTTOM CARD (STEAM CONNECTION) ----
        bot_card = self._card()
        b_lay = QVBoxLayout(bot_card)
        b_lay.setContentsMargins(20, 16, 20, 16)
        b_lay.setSpacing(10)

        bh = QLabel("Подключение к Steam")
        bh.setFont(QFont("Segoe UI", 11, QFont.Bold))
        bh.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")
        b_lay.addWidget(bh)

        in_css = f"background-color: {BG_INPUT}; color: {TEXT_MAIN}; border: none; border-radius: 10px; padding: 0 12px; font-family: Consolas; font-size: 11px;"
        btn_css = f"QPushButton {{ background-color: {BG_CARD_ALT}; color: {TEXT_MAIN}; border: none; border-radius: 10px; font-weight: 600; font-size: 11px; }} QPushButton:hover {{ background-color: #4A4A52; }}"

        r1 = QHBoxLayout()
        l1 = QLabel("Папка игры")
        l1.setFixedWidth(120)
        l1.setStyleSheet(f"color: {TEXT_SUB}; border: none;")
        self.path_entry = QLineEdit(self.cfg["pz_dir"])
        self.path_entry.editingFinished.connect(self._on_path_edited)
        self.path_entry.setPlaceholderText("Путь к папке ProjectZomboid...")
        self.path_entry.setFixedHeight(36)
        self.path_entry.setStyleSheet(in_css)
        b_find = QPushButton("Найти")
        b_find.setFixedSize(82, 36)
        b_find.setCursor(QCursor(Qt.PointingHandCursor))
        b_find.setStyleSheet(btn_css)
        b_find.clicked.connect(self.run_auto_find_pz)
        b_br = QPushButton("Обзор")
        b_br.setFixedSize(82, 36)
        b_br.setCursor(QCursor(Qt.PointingHandCursor))
        b_br.setStyleSheet(btn_css)
        b_br.clicked.connect(self.browse)
        r1.addWidget(l1)
        r1.addWidget(self.path_entry, 1)
        r1.addWidget(b_find)
        r1.addWidget(b_br)
        b_lay.addLayout(r1)

        exe_ref = get_app_exe_path()
        self.steam_cmd_str = f'"{exe_ref}" %command%'

        r2 = QHBoxLayout()
        l2 = QLabel("Параметры Steam")
        l2.setFixedWidth(120)
        l2.setStyleSheet(f"color: {TEXT_SUB}; border: none;")
        self.steam_entry = QLineEdit(self.steam_cmd_str)
        self.steam_entry.setReadOnly(True)
        self.steam_entry.setFixedHeight(36)
        self.steam_entry.setStyleSheet(in_css.replace(TEXT_MAIN, ACCENT_YELLOW))
        self.copy_btn = QPushButton("Копировать")
        self.copy_btn.setFixedSize(82, 36)
        self.copy_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.copy_btn.setStyleSheet(btn_css)
        self.copy_btn.clicked.connect(self.copy_steam_cmd)
        b_how = QPushButton("Куда?")
        b_how.setFixedSize(82, 36)
        b_how.setCursor(QCursor(Qt.PointingHandCursor))
        b_how.setStyleSheet(btn_css)
        b_how.clicked.connect(self.show_steam_arg_guide)
        r2.addWidget(l2)
        r2.addWidget(self.steam_entry, 1)
        r2.addWidget(self.copy_btn)
        r2.addWidget(b_how)
        b_lay.addLayout(r2)

        lay.addWidget(bot_card)
        return w

    # -------------------- TAB 1: GRAPHICS & JAVA (COMPACT + 3-COL OVERLAY) --------------------

    def _build_graphics_tab(self):
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        root = QVBoxLayout(w)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        # Верхний ряд: 2 выровненные колонки (слева Java + HUD, справа селекторы графики)
        top_cols = QHBoxLayout()
        top_cols.setSpacing(12)

        # Левая карточка: Java + HUD
        c1 = self._card(radius=16)
        c1_lay = QVBoxLayout(c1)
        c1_lay.setContentsMargins(14, 12, 14, 12)
        c1_lay.setSpacing(10)

        c1_hdr = QLabel("Память Java (JVM) и оверлей")
        c1_hdr.setFont(QFont("Segoe UI", 10, QFont.Bold))
        c1_hdr.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")
        c1_lay.addWidget(c1_hdr)

        r_jvm = QHBoxLayout()
        r_jvm.setSpacing(8)
        l_ram = QLabel("ОЗУ Java:")
        l_ram.setFixedWidth(92)
        l_ram.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        l_ram.setStyleSheet(f"color: {TEXT_MAIN}; font-weight: 600; border: none;")
        self.ram_selector = MatteSegmented(["3G", "4G", "6G", "8G", "10G", "12G", "16G"], self.cfg["ram"])
        self.ram_selector.changed.connect(self._on_setting_changed)
        r_jvm.addWidget(l_ram)
        r_jvm.addWidget(self.ram_selector)
        r_jvm.addStretch(1)
        c1_lay.addLayout(r_jvm)

        r_gc = QHBoxLayout()
        r_gc.setSpacing(8)
        l_gc = QLabel("Сборщик GC:")
        l_gc.setFixedWidth(92)
        l_gc.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        l_gc.setStyleSheet(f"color: {TEXT_MAIN}; font-weight: 600; border: none;")
        self.gc_selector = MatteSegmented(["G1GC", "ZGC"], self.cfg["gc"])
        for _b in self.gc_selector.buttons.values():
            _b.setMinimumWidth(52)
        self.gc_selector.changed.connect(self._on_setting_changed)
        r_gc.addWidget(l_gc)
        r_gc.addWidget(self.gc_selector)
        r_gc.addWidget(HelpBadge("G1GC — стандартный сборщик мусора (4–12 ГБ ОЗУ).\nZGC — без пауз остановки потоков (16–32 ГБ ОЗУ).", anchor=l_gc))
        r_gc.addStretch(1)
        c1_lay.addLayout(r_gc)

        r_pause = QHBoxLayout()
        r_pause.setSpacing(8)
        l_pause = QLabel("Пауза G1GC:")
        l_pause.setFixedWidth(92)
        l_pause.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        l_pause.setStyleSheet(f"color: {TEXT_MAIN}; font-weight: 600; border: none;")
        self.gc_pause_selector = MatteSegmented(
            [("5", "5 мс"), ("10", "10 мс"), ("15", "15 мс"), ("20", "20 мс"), ("50", "50 мс")],
            str(self.cfg.get("gc_pause", "10"))
        )
        self.gc_pause_selector.changed.connect(self._on_setting_changed)
        r_pause.addWidget(l_pause)
        r_pause.addWidget(self.gc_pause_selector)
        r_pause.addWidget(HelpBadge("MaxGCPauseMillis для G1GC.\n5–10 мс — меньше микрофризов, но выше нагрузка на CPU.\n15–20 мс — баланс FPS и плавности.\n50 мс — максимум среднего FPS.", anchor=l_pause))
        r_pause.addStretch(1)
        c1_lay.addLayout(r_pause)

        c1_lay.addWidget(self._sep())

        r_hud = QHBoxLayout()
        r_hud.setSpacing(8)
        hl = QLabel("Компактный HUD:")
        hl.setFixedWidth(112)
        hl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        hl.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        hl.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")
        self.hud_sw = MatteSwitch(self.cfg.get("show_hud", True))
        self.hud_sw.toggled.connect(self._on_setting_changed)
        self.corner_selector = MatteSegmented([("top_left", "↖"), ("top_right", "↗"), ("bottom_left", "↙"), ("bottom_right", "↘")], self.cfg.get("hud_corner", "top_left"))
        self.corner_selector.changed.connect(self._on_setting_changed)
        r_hud.addWidget(hl)
        r_hud.addWidget(self.hud_sw)
        r_hud.addStretch(1)
        r_hud.addWidget(self.corner_selector)
        c1_lay.addLayout(r_hud)
        c1_lay.addStretch(1)

        # Правая карточка: Параметры графики и экрана
        c2 = self._card(radius=16)
        c2_lay = QVBoxLayout(c2)
        c2_lay.setContentsMargins(14, 12, 14, 12)
        c2_lay.setSpacing(7)

        c2_hdr = QLabel("Кадры, текстуры и камера")
        c2_hdr.setFont(QFont("Segoe UI", 10, QFont.Bold))
        c2_hdr.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")
        c2_lay.addWidget(c2_hdr)

        for label_txt, attr_name, opts, cfg_key, default_v in [
            ("Лимит FPS:", "fps_cap_selector", [("60", "60"), ("75", "75"), ("90", "90"), ("120", "120"), ("144", "144"), ("240", "240"), ("uncapped", "∞")], "fps_cap", "90"),
            ("FPS интерфейса:", "ui_fps_selector", [("20", "20"), ("30", "30"), ("45", "45"), ("60", "60")], "ui_fps", "45"),
            ("Размер UI:", "ui_size_selector", [("mini", "Маленький"), ("default", "Стандарт"), ("keep", "Не трогать")], "ui_size", "mini"),
            ("Текстуры мира:", "world_tex_selector", [("1", "256px"), ("2", "512px"), ("3", "1024px"), ("4", "2048px")], "world_tex", "1"),
            ("Текстуры авто:", "vehicle_tex_selector", [("1", "256px"), ("2", "512px"), ("3", "1024px"), ("4", "2048px")], "vehicle_tex", "4"),
            ("Режим экрана:", "display_mode_selector", [("borderless", "Без рамок"), ("fullscreen", "Полный экран")], "display_mode", "borderless"),
            ("Макс. зум:", "max_zoom_selector", [("75", "75%"), ("100", "100%"), ("125", "125%"), ("150", "150%"), ("175", "175%"), ("200", "200%"), ("250", "∞")], "max_zoom", "250"),
            ("Прогрузка чанков:", "chunk_grid_selector", [("auto", "Авто"), ("9", "9×9"), ("11", "11×11"), ("13", "13×13"), ("15", "15×15"), ("0", "Сток")], "chunk_grid", "auto"),
        ]:
            r = QHBoxLayout()
            r.setSpacing(8)
            lb = QLabel(label_txt)
            lb.setFixedWidth(114)
            lb.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            lb.setStyleSheet(f"color: {TEXT_MAIN}; font-weight: 600; border: none;")
            seg = MatteSegmented(opts, str(self.cfg.get(cfg_key, default_v)))
            seg.changed.connect(self._on_setting_changed)
            setattr(self, attr_name, seg)
            r.addWidget(lb)
            r.addWidget(seg)
            r.addStretch(1)
            c2_lay.addLayout(r)

        top_cols.addWidget(c1, 1)
        top_cols.addWidget(c2, 1)
        root.addLayout(top_cols)

        # Средний ряд: ZombieBuddy и PZ_Optimization — строго 50/50 и зеркальная вёрстка
        mods_cols = QHBoxLayout()
        mods_cols.setSpacing(12)

        sec_btn_css = (
            f"QPushButton {{ background-color: {BG_CARD_ALT}; color: {TEXT_MAIN}; border: none; "
            "border-radius: 8px; font-weight: 600; font-size: 11px; padding: 0 8px; }"
            "QPushButton:hover { background-color: #4A4A52; }"
        )

        # --- Левая карточка: ZombieBuddy ---
        c_zb = self._card(radius=16)
        c_zb.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        zb_lay = QVBoxLayout(c_zb)
        zb_lay.setContentsMargins(14, 10, 14, 10)
        zb_lay.setSpacing(8)
        zb_hdr = QHBoxLayout()
        zb_hdr.setSpacing(6)
        zb_t = QLabel("ZombieBuddy (Build 42)")
        zb_t.setFont(QFont("Segoe UI", 9, QFont.Bold))
        zb_t.setStyleSheet(f"color: {ACCENT_YELLOW}; border: none;")
        zb_hdr.addWidget(zb_t)
        zb_hdr.addWidget(HelpBadge("Ставит ZombieBuddy из Workshop/GitHub и прописывает -agentlib:zbNative.\nПрофиль Viewpoint автоматически ставит modCompat=auto.", anchor=zb_t))
        zb_hdr.addStretch(1)
        self.zb_ver_badge = QLabel("Проверка...")
        self.zb_ver_badge.setFixedHeight(22)
        self.zb_ver_badge.setAlignment(Qt.AlignCenter)
        self.zb_ver_badge.setFont(QFont("Consolas", 8, QFont.Bold))
        zb_hdr.addWidget(self.zb_ver_badge)
        zb_lay.addLayout(zb_hdr)

        zb_warn = QLabel("⚠ Viewpoint / ZombieBuddy могут работать нестабильно — рекомендуется играть без них")
        zb_warn.setFixedHeight(38)
        zb_warn.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        zb_warn.setFont(QFont("Segoe UI", 7, QFont.Bold))
        zb_warn.setWordWrap(True)
        zb_warn.setStyleSheet(
            f"background-color: rgba(249, 115, 22, 24); color: {ACCENT_ORANGE}; "
            "border: 1px solid rgba(249, 115, 22, 85); border-radius: 7px; padding: 3px 8px;"
        )
        zb_lay.addWidget(zb_warn)

        zb_btns = QGridLayout()
        zb_btns.setHorizontalSpacing(8)
        zb_btns.setVerticalSpacing(6)
        zb_btns.setColumnStretch(0, 1)
        zb_btns.setColumnStretch(1, 1)

        self.zb_main_btn = QPushButton("Установить")
        self.zb_main_btn.setFixedHeight(31)
        self.zb_main_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.zb_main_btn.clicked.connect(self.run_toggle_zombiebuddy)

        self.zb_upd_btn = QPushButton("Проверить обновление")
        self.zb_upd_btn.setFixedHeight(31)
        self.zb_upd_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.zb_upd_btn.setStyleSheet(sec_btn_css)
        self.zb_upd_btn.clicked.connect(self.run_update_zombiebuddy)

        zb_vp_btn = QPushButton("Профиль Viewpoint")
        zb_vp_btn.setFixedHeight(31)
        zb_vp_btn.setCursor(QCursor(Qt.PointingHandCursor))
        zb_vp_btn.setStyleSheet(f"QPushButton {{ background-color: {ACCENT_YELLOW}; color: #141416; border: none; border-radius: 8px; font-weight: 700; font-size: 11px; padding: 0 8px; }} QPushButton:hover {{ background-color: #BEF264; }}")
        zb_vp_btn.clicked.connect(self.run_viewpoint_profile)

        zb_norm_btn = QPushButton("Обычный режим")
        zb_norm_btn.setFixedHeight(31)
        zb_norm_btn.setCursor(QCursor(Qt.PointingHandCursor))
        zb_norm_btn.setStyleSheet(sec_btn_css)
        zb_norm_btn.clicked.connect(self.run_normal_profile)

        zb_btns.addWidget(self.zb_main_btn, 0, 0)
        zb_btns.addWidget(self.zb_upd_btn, 0, 1)
        zb_btns.addWidget(zb_vp_btn, 1, 0)
        zb_btns.addWidget(zb_norm_btn, 1, 1)
        zb_lay.addLayout(zb_btns)

        # --- Правая карточка: PZ_Optimization ---
        c_pzo = self._card(radius=16)
        c_pzo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        pzo_lay = QVBoxLayout(c_pzo)
        pzo_lay.setContentsMargins(14, 10, 14, 10)
        pzo_lay.setSpacing(8)
        pzo_hdr = QHBoxLayout()
        pzo_hdr.setSpacing(6)
        pzo_t = QLabel("PZ_Optimization (Build 42.22+)")
        pzo_t.setFont(QFont("Segoe UI", 9, QFont.Bold))
        pzo_t.setStyleSheet(f"color: {ACCENT_MINT}; border: none;")
        pzo_hdr.addWidget(pzo_t)
        pzo_hdr.addWidget(HelpBadge("Патч движка PZ 42.22+ через Java-агент: ускоряет чанки, свет, зомби, загрузку и рендер. Скачивается и обновляется напрямую с GitHub (xD3I/PZ_Optimization).", anchor=pzo_t))
        pzo_hdr.addStretch(1)
        self.pzo_ver_badge = QLabel("Проверка...")
        self.pzo_ver_badge.setFixedHeight(22)
        self.pzo_ver_badge.setAlignment(Qt.AlignCenter)
        self.pzo_ver_badge.setFont(QFont("Consolas", 8, QFont.Bold))
        pzo_hdr.addWidget(self.pzo_ver_badge)
        pzo_lay.addLayout(pzo_hdr)

        pzo_info = QLabel("✓ Основной ускоритель FPS для Build 42 — рекомендуется держать установленным")
        pzo_info.setFixedHeight(38)
        pzo_info.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        pzo_info.setFont(QFont("Segoe UI", 7, QFont.Bold))
        pzo_info.setWordWrap(True)
        pzo_info.setStyleSheet(
            f"background-color: rgba(52, 211, 153, 20); color: {ACCENT_MINT}; "
            "border: 1px solid rgba(52, 211, 153, 75); border-radius: 7px; padding: 3px 8px;"
        )
        pzo_lay.addWidget(pzo_info)

        pzo_btns = QGridLayout()
        pzo_btns.setHorizontalSpacing(8)
        pzo_btns.setVerticalSpacing(6)
        pzo_btns.setColumnStretch(0, 1)
        pzo_btns.setColumnStretch(1, 1)

        self.pzo_main_btn = QPushButton("Установить")
        self.pzo_main_btn.setFixedHeight(31)
        self.pzo_main_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.pzo_main_btn.clicked.connect(self.run_toggle_pzopt)

        self.pzo_upd_btn = QPushButton("Проверить обновление")
        self.pzo_upd_btn.setFixedHeight(31)
        self.pzo_upd_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.pzo_upd_btn.setStyleSheet(sec_btn_css)
        self.pzo_upd_btn.clicked.connect(self.run_update_pzopt)

        pzo_preset_btn = QPushButton("Пресет HATELOVE")
        pzo_preset_btn.setFixedHeight(31)
        pzo_preset_btn.setCursor(QCursor(Qt.PointingHandCursor))
        pzo_preset_btn.setStyleSheet(f"QPushButton {{ background-color: {ACCENT_MINT}; color: #141416; border: none; border-radius: 8px; font-weight: 700; font-size: 11px; padding: 0 8px; }} QPushButton:hover {{ background-color: #6EE7B7; }}")
        pzo_preset_btn.clicked.connect(self.run_apply_pzopt_preset)

        pzo_st_btn = QPushButton("Статус и ревизия")
        pzo_st_btn.setFixedHeight(31)
        pzo_st_btn.setCursor(QCursor(Qt.PointingHandCursor))
        pzo_st_btn.setStyleSheet(sec_btn_css)
        pzo_st_btn.clicked.connect(self.run_status_pzopt)

        pzo_btns.addWidget(self.pzo_main_btn, 0, 0)
        pzo_btns.addWidget(self.pzo_upd_btn, 0, 1)
        pzo_btns.addWidget(pzo_preset_btn, 1, 0)
        pzo_btns.addWidget(pzo_st_btn, 1, 1)
        pzo_lay.addLayout(pzo_btns)

        mods_cols.addWidget(c_zb, 1)
        mods_cols.addWidget(c_pzo, 1)
        root.addLayout(mods_cols)

        # Карточка вызова сетки всех тумблеров (3 в ряд) поверх окна
        sw_banner = self._card(radius=16)
        sw_lay = QHBoxLayout(sw_banner)
        sw_lay.setContentsMargins(16, 11, 16, 11)
        sw_lay.setSpacing(12)

        sw_txt = QVBoxLayout()
        sw_txt.setSpacing(2)
        sw_t = QLabel("Тонкие настройки и тумблеры (сетка 3 в ряд)")
        sw_t.setFont(QFont("Segoe UI", 10, QFont.Bold))
        sw_t.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")
        self.tweaks_count_lbl = QLabel("Активно: 0 из 25 параметров (Java, свет, рендер, бой, погода, FSR 1.0, ультра-стабильность)")
        self.tweaks_count_lbl.setFont(QFont("Segoe UI", 8))
        self.tweaks_count_lbl.setStyleSheet(f"color: {TEXT_SUB}; border: none;")
        sw_txt.addWidget(sw_t)
        sw_txt.addWidget(self.tweaks_count_lbl)
        sw_lay.addLayout(sw_txt, 1)

        open_sw_btn = QPushButton("⊞  Открыть все тумблеры")
        open_sw_btn.setFixedSize(210, 38)
        open_sw_btn.setCursor(QCursor(Qt.PointingHandCursor))
        open_sw_btn.setStyleSheet(
            "QPushButton { background-color: #FFFFFF; color: #141416; border: none; border-radius: 11px; font-weight: 700; font-size: 12px; }"
            "QPushButton:hover { background-color: #E4E4E7; }"
        )
        open_sw_btn.clicked.connect(self.open_switches_overlay)
        sw_lay.addWidget(open_sw_btn)
        root.addWidget(sw_banner)

        # Нижний ряд: все 5 пресетов в одну ровную линию
        presets_row = QHBoxLayout()
        presets_row.setSpacing(8)
        self.selected_mode = self.cfg.get("fps_mode", "ultra_fps")
        for val, title, desc in [
            ("potato", "Минимальный", "Без луж, крови, теней, ветра и сдвига камеры."),
            ("ultra_fps", "Производительный", "Максимум стабильности для 6-ядерных CPU."),
            ("stream_balance", "Сбалансированный", "Аккуратная картинка для стримов и мощных ПК."),
            ("cpu_only", "Только CPU", "Сохраняет графику, снижает нагрузку на CPU."),
            ("off", "По умолчанию", "Не изменять файл options.ini."),
        ]:
            card = PresetCard(val, title, desc)
            card.clicked.connect(self.select_preset)
            presets_row.addWidget(card, 1)
            self.preset_cards[val] = card
        root.addLayout(presets_row)
        self._refresh_preset_cards()
        root.addStretch(1)
        return w

    # -------------------- TAB 2: SYSTEM (NO SCROLL 2-COL) --------------------

    def _build_system_tab(self):
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        items = [
            ("turbo_cpu", "Приоритет процесса игры: Выше обычного", "Выделяет больше ресурсов процессора без ущерба для OBS."),
            ("pin_cores", "Оставлять первые два потока системе", "Актуально для процессоров с 8 и более ядрами."),
            ("high_power", "Схема питания «Максимальная производительность»", "Включается на время игры и возвращается после выхода."),
            ("timer_1ms", "Таймер планировщика Windows 1 мс", "Уменьшает задержки вывода кадров."),
            ("force_gpu", "Использовать дискретную видеокарту", "Прописывает игру в настройках графики Windows."),
            ("disable_fso", "Отключить оптимизацию во весь экран (FSO)", "На Windows 11 держать ВЫКЛ — иначе ломается Direct Flip и возможен лок 60 FPS с OBS."),
            ("disable_gamedvr", "Отключить фоновую запись Xbox Game DVR", "Освобождает ресурсы видеокарты и процессора."),
            ("win11_windowed_opt", "Оптимизации оконных игр (Windows 11)", "Включает Direct Flip (SwapEffectUpgradeEnable=1) для безрамочного окна."),
            ("nv_opengl_dxgi", "NVIDIA OpenGL → DXGI Swapchain + Макс. Гц", "Через nvapi64.dll переводит OpenGL на DXGI Swapchain, держит макс. частоты и герцовку (на AMD/Intel пропускается)."),
            ("throttle_browsers", "Снижать приоритет фоновых браузеров", "Приглушает CPU и диск у браузеров (OBS и Discord не трогает)."),
            ("trim_bg_ram", "Очищать память браузеров перед запуском", "Освобождает ОЗУ до старта игры."),
            ("periodic_ram_trim", "Периодическая очистка фоновой ОЗУ (раз в 10 мин)", "Помогает на системах с 8–16 ГБ оперативной памяти."),
            ("sync_options_on_launch", "Перезаписывать options.ini при запуске Steam", "Если выкл (рекомендуется) — все настройки графики, зума и FPS, которые вы поменяли в игре, сохраняются навсегда."),
            ("auto_update_mods_bg", "Обновлять моды в фоне (PZ_Opt + ZombieBuddy)", "Автоматически скачивает свежие версии с GitHub/Workshop, пока игра закрыта."),
            ("minimize_to_tray", "Фоновый режим (сворачивать в трей)", "При нажатии «✕» лаунчер уходит в трей вместо закрытия и следит за обновлениями."),
            ("autostart_tray", "Автозапуск с Windows (в трей)", "Тихий старт лаунчера в трее при включении ПК."),
        ]

        sys_card = self._card(radius=18)
        sc_lay = QVBoxLayout(sys_card)
        sc_lay.setContentsMargins(14, 12, 14, 12)
        sc_lay.setSpacing(10)

        sc_hdr = QLabel("Оптимизация Windows и фоновых процессов (сетка 3 в ряд)")
        sc_hdr.setFont(QFont("Segoe UI", 10, QFont.Bold))
        sc_hdr.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")
        sc_lay.addWidget(sc_hdr)

        sys_grid = QGridLayout()
        sys_grid.setContentsMargins(0, 0, 0, 0)
        sys_grid.setHorizontalSpacing(8)
        sys_grid.setVerticalSpacing(8)
        for col in range(3):
            sys_grid.setColumnStretch(col, 1)

        for idx, (key, title, sub) in enumerate(items):
            cell, sw = self._grid_switch_cell(title, sub, self.cfg.get(key, DEFAULT_CONFIG.get(key, False)), self._on_setting_changed)
            sys_grid.addWidget(cell, idx // 3, idx % 3)
            self.sys_switches[key] = sw

        sc_lay.addLayout(sys_grid)
        sc_lay.addStretch(1)
        lay.addWidget(sys_card, 1)

        def_card = self._card(radius=18)
        d_lay = QHBoxLayout(def_card)
        d_lay.setContentsMargins(18, 14, 18, 14)
        dt = QHBoxLayout()
        dt.setSpacing(6)
        d1 = QLabel("Исключения Windows Defender")
        d1.setFont(QFont("Segoe UI", 10, QFont.Bold))
        d1.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")
        dt.addWidget(d1)
        dt.addWidget(HelpBadge("Убирает фоновую проверку файлов карты и модов во время игры.", anchor=d1))
        dt.addStretch(1)
        d_lay.addLayout(dt, 1)
        db = QPushButton("Добавить")
        db.setFixedSize(120, 36)
        db.setCursor(QCursor(Qt.PointingHandCursor))
        db.setStyleSheet("QPushButton { background-color: #FFFFFF; color: #141416; border: none; border-radius: 10px; font-weight: 700; } QPushButton:hover { background-color: #E4E4E7; }")
        db.clicked.connect(self.run_defender_exclusions)
        tb = QPushButton("Таймер Win11")
        tb.setFixedSize(130, 36)
        tb.setCursor(QCursor(Qt.PointingHandCursor))
        tb.setStyleSheet(f"QPushButton {{ background-color: {ACCENT_YELLOW}; color: #141416; border: none; border-radius: 10px; font-weight: 700; }} QPushButton:hover {{ background-color: #BEF264; }}")
        tb.clicked.connect(self.run_win11_global_timer)
        sc_b = QPushButton("Ярлык на стол")
        sc_b.setFixedSize(128, 36)
        sc_b.setCursor(QCursor(Qt.PointingHandCursor))
        sc_b.setStyleSheet(f"QPushButton {{ background-color: {BG_CARD_ALT}; color: {TEXT_MAIN}; border: none; border-radius: 10px; font-weight: 700; }} QPushButton:hover {{ background-color: #4A4A52; }}")
        sc_b.clicked.connect(self._create_shortcut_manual)
        d_lay.addWidget(sc_b)
        d_lay.addWidget(tb)
        d_lay.addWidget(db)
        lay.addWidget(def_card)
        return w

    # -------------------- TAB 3: VALENTIN SHADER ONLY --------------------

    def _build_shader_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        status_card = self._card()
        st_lay = QHBoxLayout(status_card)
        st_lay.setContentsMargins(20, 16, 20, 16)
        self.reshade_status_lbl = QLabel("")
        self.reshade_status_lbl.setFont(QFont("Segoe UI", 10, QFont.DemiBold))
        self.reshade_status_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")
        st_lay.addWidget(self.reshade_status_lbl, 1)

        dl_btn = QPushButton("Установить ReShade 6.8.0")
        dl_btn.setFixedSize(190, 38)
        dl_btn.setCursor(QCursor(Qt.PointingHandCursor))
        dl_btn.setStyleSheet(f"QPushButton {{ background-color: {BG_CARD_ALT}; color: {TEXT_MAIN}; border: none; border-radius: 10px; font-weight: 700; }} QPushButton:hover {{ background-color: #4A4A52; }}")
        dl_btn.clicked.connect(self.launch_reshade_setup)
        st_lay.addWidget(dl_btn)
        lay.addWidget(status_card)

        shader_card = self._card()
        s_lay = QHBoxLayout(shader_card)
        s_lay.setContentsMargins(20, 20, 20, 20)
        txt = QVBoxLayout()
        txt.setSpacing(4)
        t = QLabel("Шейдер от Валентина")
        t.setFont(QFont("Segoe UI", 14, QFont.Bold))
        t.setStyleSheet(f"color: {ACCENT_YELLOW}; border: none;")
        d = QLabel("Готовый профиль пост-обработки ReShade. Не изменяет файлы игры и безопасен для мультиплеера.")
        d.setWordWrap(True)
        d.setFont(QFont("Segoe UI", 9))
        d.setStyleSheet(f"color: {TEXT_SUB}; border: none;")
        txt.addWidget(t)
        txt.addWidget(d)
        s_lay.addLayout(txt, 1)

        apply_sh = QPushButton("Установить шейдер")
        apply_sh.setFixedSize(170, 42)
        apply_sh.setCursor(QCursor(Qt.PointingHandCursor))
        apply_sh.setStyleSheet("QPushButton { background-color: #FFFFFF; color: #141416; border: none; border-radius: 12px; font-weight: 700; font-size: 12px; } QPushButton:hover { background-color: #E4E4E7; }")
        apply_sh.clicked.connect(self.apply_valentin_shader)
        s_lay.addWidget(apply_sh)
        lay.addWidget(shader_card)

        note = self._card()
        n_lay = QVBoxLayout(note)
        n_lay.setContentsMargins(20, 16, 20, 16)
        n_lbl = QLabel(
            "Порядок установки:\n"
            "1. Нажмите «Установить ReShade 6.8.0» — путь к папке игры автоматически скопируется в буфер обмена.\n"
            "2. В окне установщика нажмите «Browse...», вставьте путь папки (Ctrl+V), откройте её и выберите ProjectZomboid64.exe.\n"
            "3. Выберите OpenGL и отметьте пакет «SweetFX by CeeJay.dk».\n"
            "4. После завершения нажмите «Установить шейдер» — он подключится автоматически (клавиша Home в игре)."
        )
        n_lbl.setFont(QFont("Segoe UI", 9))
        n_lbl.setStyleSheet(f"color: {TEXT_SUB}; border: none;")
        n_lbl.setWordWrap(True)
        n_lay.addWidget(n_lbl)
        lay.addWidget(note)
        lay.addStretch()
        return w

    # -------------------- TAB 4: DIAGNOSTICS & CLEANER --------------------

    def _build_diag_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        btn_css = f"QPushButton {{ background-color: {BG_CARD}; color: {TEXT_MAIN}; border: 1px solid {BORDER_SOFT}; border-radius: 12px; font-weight: 600; font-size: 11px; }} QPushButton:hover {{ background-color: {BG_CARD_ALT}; }}"
        red_css = f"QPushButton {{ background-color: rgba(248, 113, 113, 30); color: {ACCENT_RED}; border: none; border-radius: 12px; font-weight: 700; font-size: 11px; }} QPushButton:hover {{ background-color: rgba(248, 113, 113, 55); color: #FFFFFF; }}"

        r1 = QHBoxLayout()
        for txt, cb, css in [
            ("Очистить архивы логов", self.clean_pz_logs, btn_css),
            ("Очистить NVIDIA GLCache", self.run_clean_glcache, btn_css),
            ("Сбросить кэш серверов MP", self.run_reset_mp_cache, btn_css),
            ("Папка с perf_log.csv", self.open_perf_log_folder, btn_css),
            ("Полное восстановление…", self.open_full_restore_dialog, red_css),
        ]:
            b = QPushButton(txt)
            b.setFixedHeight(40)
            b.setCursor(QCursor(Qt.PointingHandCursor))
            b.setStyleSheet(css)
            b.clicked.connect(cb)
            r1.addWidget(b, 1)
        lay.addLayout(r1)

        split = QHBoxLayout()
        split.setSpacing(12)

        left_box = QVBoxLayout()
        lh = QHBoxLayout()
        lt = QLabel("Анализ console.txt (ошибки модов)")
        lt.setFont(QFont("Segoe UI", 10, QFont.Bold))
        lt.setStyleSheet(f"color: {TEXT_MAIN};")
        pb = QPushButton("perf_log / VRAM")
        pb.setFixedSize(118, 28)
        pb.setCursor(QCursor(Qt.PointingHandCursor))
        pb.setStyleSheet(btn_css)
        pb.clicked.connect(self.run_perf_scan)
        lb = QPushButton("console.txt")
        lb.setFixedSize(92, 28)
        lb.setCursor(QCursor(Qt.PointingHandCursor))
        lb.setStyleSheet(btn_css)
        lb.clicked.connect(self.run_console_scan)
        lh.addWidget(lt)
        lh.addStretch()
        lh.addWidget(pb)
        lh.addWidget(lb)
        left_box.addLayout(lh)

        self.diag_box = QPlainTextEdit()
        self.diag_box.setReadOnly(True)
        self.diag_box.setFont(QFont("Consolas", 9))
        self.diag_box.setStyleSheet(f"background-color: {BG_CARD}; color: #E4E4E7; border: 1px solid {BORDER_SOFT}; border-radius: 16px; padding: 12px;")
        left_box.addWidget(self.diag_box, 1)
        split.addLayout(left_box, 1)

        right_box = QVBoxLayout()
        rt = QLabel("Журнал последнего запуска")
        rt.setFont(QFont("Segoe UI", 10, QFont.Bold))
        rt.setStyleSheet(f"color: {TEXT_MAIN};")
        right_box.addWidget(rt)
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setFont(QFont("Consolas", 9))
        self.log_box.setStyleSheet(f"background-color: {BG_CARD}; color: #D4D4D8; border: 1px solid {BORDER_SOFT}; border-radius: 16px; padding: 12px;")
        right_box.addWidget(self.log_box, 1)
        split.addLayout(right_box, 1)

        lay.addLayout(split, 1)
        return w

    # -------------------- LOGIC & ACTIONS --------------------

    def select_tab(self, idx):
        self.stack.setCurrentIndex(idx)
        titles = {0: "HATELOVE OPTIMIZATION", 1: "Графика и Java", 2: "Система Windows", 3: "Шейдер от Валентина", 4: "Диагностика и очистка"}
        self.page_title.setText(titles.get(idx, "HATELOVE OPTIMIZATION"))
        if hasattr(self, "ver_lbl"):
            self.ver_lbl.setVisible(idx == 0)

        for i, btn in self.nav_buttons.items():
            if i == idx:
                btn.setStyleSheet("""
                    QPushButton {
                        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(163, 230, 53, 40), stop:1 rgba(163, 230, 53, 6));
                        border: none;
                        border-left: 3px solid #A3E635;
                        border-radius: 8px;
                    }
                    QPushButton QLabel {
                        color: #A3E635;
                        background: transparent;
                        border: none;
                        letter-spacing: 0.7px;
                    }
                """)
            else:
                btn.setStyleSheet("""
                    QPushButton {
                        background-color: transparent;
                        border: none;
                        border-left: 3px solid transparent;
                        border-radius: 8px;
                    }
                    QPushButton QLabel {
                        color: #71717A;
                        background: transparent;
                        border: none;
                        letter-spacing: 0.7px;
                    }
                    QPushButton:hover {
                        background-color: rgba(255, 255, 255, 10);
                    }
                    QPushButton:hover QLabel {
                        color: #E4E4E7;
                    }
                """)
        if idx == 0:
            self.refresh_summary()
        elif idx == 1:
            self.refresh_mod_buttons()
        elif idx == 3:
            self.refresh_reshade_status()
        elif idx == 4:
            self.run_console_scan()
            self.refresh_session_log()

    def refresh_reshade_status(self):
        pz_dir = self.path_entry.text().strip()
        if pz_dir and os.path.exists(os.path.join(pz_dir, "opengl32.dll")):
            self.reshade_status_lbl.setText("● ReShade установлен в папке игры")
            self.reshade_status_lbl.setStyleSheet(f"color: {ACCENT_MINT}; border: none;")
        else:
            self.reshade_status_lbl.setText("○ ReShade ещё не установлен")
            self.reshade_status_lbl.setStyleSheet(f"color: {TEXT_MAIN}; border: none;")

    def launch_reshade_setup(self):
        pz_dir = os.path.normpath(self.path_entry.text().strip())
        if pz_dir and os.path.exists(pz_dir):
            QApplication.clipboard().setText(pz_dir)

        setup_exe = get_resource_path("ReShade_Setup_6.8.0.exe")
        if not setup_exe:
            webbrowser.open("https://reshade.me/")
            self._side_guide = RightSideGuide(
                "Скачивание ReShade",
                "Открыт официальный сайт ReShade. Путь к папке игры уже скопирован в буфер обмена (если путь существует).\n\n"
                "1. Скачайте установщик ReShade с сайта и запустите его.\n"
                "2. Вставьте путь папки (Ctrl+V) и выберите ProjectZomboid64.exe.\n"
                "3. Выберите OpenGL и отметьте пакет «SweetFX by CeeJay.dk».\n"
                "4. После установки нажмите «Установить шейдер»."
            )
            self._side_guide.show()
            return

        subprocess.Popen([setup_exe])
        self._side_guide = RightSideGuide(
            "Установка ReShade 6.8.0",
            "Путь к папке игры скопирован в буфер обмена (без .exe).\n\n"
            "1. В окне ReShade нажмите «Browse...».\n"
            "2. Вставьте путь папки (Ctrl+V), нажмите Enter и вручную выберите файл ProjectZomboid64.exe.\n"
            "3. Выберите OpenGL и отметьте пакет «SweetFX by CeeJay.dk».\n"
            "4. После установки нажмите «Установить шейдер»."
        )
        self._side_guide.show()

    def run_with_loader(self, title, initial_text, fn):
        dlg = PzOptProgressDialog(self._active_modal_parent(), title)
        dlg.set_stage(initial_text)
        worker = AsyncTaskWorker(fn)
        worker.stage_changed.connect(dlg.set_stage)
        worker.done.connect(dlg.finish)
        worker.start()
        dlg.exec()
        worker.wait()
        if worker.error is not None:
            raise worker.error
        return worker.result

    def refresh_mod_buttons(self):
        pz_dir = self.path_entry.text().strip() if hasattr(self, "path_entry") else self.cfg.get("pz_dir", "")
        red_btn_css = (
            f"QPushButton {{ background-color: rgba(248, 113, 113, 38); color: {ACCENT_RED}; "
            "border: 1px solid rgba(248, 113, 113, 90); border-radius: 8px; font-weight: 700; font-size: 11px; }"
            "QPushButton:hover { background-color: rgba(248, 113, 113, 70); color: #FFFFFF; }"
        )
        badge_dim = (
            f"QLabel {{ background-color: rgba(255, 255, 255, 14); color: {TEXT_SUB}; "
            "border: 1px solid rgba(255, 255, 255, 24); border-radius: 7px; padding: 2px 7px; }}"
        )
        badge_ok = (
            f"QLabel {{ background-color: rgba(52, 211, 153, 28); color: {ACCENT_MINT}; "
            "border: 1px solid rgba(52, 211, 153, 85); border-radius: 7px; padding: 2px 7px; }}"
        )
        badge_warn = (
            f"QLabel {{ background-color: rgba(249, 115, 22, 32); color: {ACCENT_ORANGE}; "
            "border: 1px solid rgba(249, 115, 22, 95); border-radius: 7px; padding: 2px 7px; }}"
        )
        badge_err = (
            f"QLabel {{ background-color: rgba(248, 113, 113, 32); color: {ACCENT_RED}; "
            "border: 1px solid rgba(248, 113, 113, 95); border-radius: 7px; padding: 2px 7px; }}"
        )

        pzo_updating = "pzopt" in getattr(self, "_bg_updating_mods", set())
        pzo_installed = is_pzopt_present(pz_dir)
        if hasattr(self, "pzo_main_btn"):
            self.pzo_main_btn.setEnabled(not pzo_updating)
            if hasattr(self, "pzo_upd_btn"):
                self.pzo_upd_btn.setEnabled(not pzo_updating)
            if pzo_updating:
                self.pzo_main_btn.setText("Обновление...")
                self.pzo_main_btn.setStyleSheet(
                    f"QPushButton {{ background-color: rgba(249, 115, 22, 32); color: {ACCENT_ORANGE}; "
                    "border: 1px solid rgba(249, 115, 22, 95); border-radius: 8px; font-weight: 700; font-size: 11px; }"
                )
            elif pzo_installed:
                self.pzo_main_btn.setText("Удалить")
                self.pzo_main_btn.setStyleSheet(red_btn_css)
            else:
                self.pzo_main_btn.setText("Установить")
                self.pzo_main_btn.setStyleSheet(
                    f"QPushButton {{ background-color: {ACCENT_MINT}; color: #141416; border: none; border-radius: 8px; font-weight: 700; font-size: 11px; }}"
                    "QPushButton:hover { background-color: #6EE7B7; }"
                )

        if hasattr(self, "pzo_ver_badge"):
            if pzo_updating:
                self.pzo_ver_badge.setText("⟳ Обновляется...")
                self.pzo_ver_badge.setStyleSheet(badge_warn)
                self.pzo_ver_badge.setToolTip("Идёт фоновое обновление PZ_Optimization — дождитесь завершения.")
            elif not pzo_installed:
                self.pzo_ver_badge.setText("Не установлен")
                self.pzo_ver_badge.setStyleSheet(badge_dim)
                self.pzo_ver_badge.setToolTip("PZ_Optimization пока не установлен в папку игры.")
            else:
                jar_rev = get_pz_jar_revision(pz_dir) or ""
                meta = _get_installed_pzopt_meta(pz_dir)
                inst_rev = meta.get("revision", "")
                inst_commit = meta.get("commit", "")
                inst_built = int(meta.get("built", 0) or 0)
                inst_ver = inst_commit or meta.get("release_tag") or (f"r{meta['release']}" if meta.get("release") else "")
                latest_pzo = getattr(self, "_latest_pzo_tag", "")
                latest_pzo_ts = int(getattr(self, "_latest_pzo_asset_ts", 0) or 0)
                latest_pzo_upd = getattr(self, "_latest_pzo_asset_updated", "")

                ws_newer = False
                ws_commit = ""
                if jar_rev:
                    ws_dir, ws_meta = _get_pzopt_workshop_meta(pz_dir, jar_rev)
                    ws_built = int(ws_meta.get("built", 0) or 0)
                    ws_commit = ws_meta.get("commit", "")
                    if ws_dir and ((ws_built > inst_built) or (ws_commit and inst_commit and ws_commit != inst_commit and ws_built >= inst_built)):
                        ws_newer = True

                gh_newer = _is_pzopt_github_newer(
                    meta,
                    gh_tag=latest_pzo,
                    gh_asset_updated=latest_pzo_upd,
                    gh_asset_ts=latest_pzo_ts,
                )

                if inst_rev and jar_rev and inst_rev != jar_rev:
                    self.pzo_ver_badge.setText(f"rev {inst_rev[:7]} ≠ {jar_rev[:7]}")
                    self.pzo_ver_badge.setStyleSheet(badge_err)
                    self.pzo_ver_badge.setToolTip(
                        f"Ревизия мода ({inst_rev}) не совпадает с текущей ревизией игры ({jar_rev}).\nНажмите «Проверить обновление»."
                    )
                elif ws_newer:
                    self.pzo_ver_badge.setText("↻ Обновление (WS)")
                    self.pzo_ver_badge.setStyleSheet(badge_warn)
                    self.pzo_ver_badge.setToolTip(
                        f"В Steam Workshop доступна новая сборка PZ_Optimization ({inst_ver} → {ws_commit or 'новая'})."
                    )
                elif gh_newer:
                    self.pzo_ver_badge.setText("↻ Обновление")
                    self.pzo_ver_badge.setStyleSheet(badge_warn)
                    self.pzo_ver_badge.setToolTip(
                        f"На GitHub доступна новая сборка PZ_Optimization ({latest_pzo}, обновлено {latest_pzo_upd})."
                    )
                else:
                    short_v = (inst_commit or inst_ver or jar_rev or inst_rev)[:8]
                    self.pzo_ver_badge.setText(f"✓ {short_v}" if short_v else "✓ Установлен")
                    self.pzo_ver_badge.setStyleSheet(badge_ok)
                    self.pzo_ver_badge.setToolTip(
                        f"PZ_Optimization актуален (сборка: {inst_commit or inst_ver}, ревизия игры: {jar_rev or 'не определена'})."
                    )

        zb_updating = "zombiebuddy" in getattr(self, "_bg_updating_mods", set())
        zb_installed = is_zombiebuddy_present(pz_dir)
        if hasattr(self, "zb_main_btn"):
            self.zb_main_btn.setEnabled(not zb_updating)
            if hasattr(self, "zb_upd_btn"):
                self.zb_upd_btn.setEnabled(not zb_updating)
            if zb_updating:
                self.zb_main_btn.setText("Обновление...")
                self.zb_main_btn.setStyleSheet(
                    f"QPushButton {{ background-color: rgba(249, 115, 22, 32); color: {ACCENT_ORANGE}; "
                    "border: 1px solid rgba(249, 115, 22, 95); border-radius: 8px; font-weight: 700; font-size: 11px; }"
                )
            elif zb_installed:
                self.zb_main_btn.setText("Удалить")
                self.zb_main_btn.setStyleSheet(red_btn_css)
            else:
                self.zb_main_btn.setText("Установить")
                self.zb_main_btn.setStyleSheet(
                    "QPushButton { background-color: #FFFFFF; color: #141416; border: none; border-radius: 8px; font-weight: 700; font-size: 11px; }"
                    "QPushButton:hover { background-color: #E4E4E7; }"
                )

        if hasattr(self, "zb_ver_badge"):
            if zb_updating:
                self.zb_ver_badge.setText("⟳ Обновляется...")
                self.zb_ver_badge.setStyleSheet(badge_warn)
                self.zb_ver_badge.setToolTip("Идёт фоновое обновление ZombieBuddy — дождитесь завершения.")
            elif not zb_installed:
                self.zb_ver_badge.setText("Не установлен")
                self.zb_ver_badge.setStyleSheet(badge_dim)
                self.zb_ver_badge.setToolTip("ZombieBuddy пока не установлен в папку игры.")
            else:
                meta = _get_installed_zombiebuddy_meta(pz_dir)
                inst_ver = meta.get("version") or meta.get("tag") or ""
                latest_zb = getattr(self, "_latest_zb_tag", "")
                gh_direct = getattr(self, "_latest_zb_has_assets", False)

                ws_newer = False
                ws_jar, _ = find_zombiebuddy_files(pz_dir)
                cur_jar = os.path.join(pz_dir, "ZombieBuddy.jar")
                if ws_jar and os.path.exists(cur_jar):
                    try:
                        if os.path.getsize(ws_jar) != os.path.getsize(cur_jar) and int(os.path.getmtime(ws_jar)) > int(os.path.getmtime(cur_jar)) + 5:
                            ws_newer = True
                    except Exception:
                        pass

                norm_lat = re.sub(r"^[^0-9]*", "", latest_zb).strip()
                norm_ins = re.sub(r"^[^0-9]*", "", inst_ver).strip()
                gh_newer = bool(gh_direct and norm_lat and norm_ins and norm_lat != norm_ins)
                disp_ver = f"v{norm_ins}" if norm_ins else (inst_ver or "Установлен")

                if gh_newer:
                    self.zb_ver_badge.setText(f"{disp_ver} → {latest_zb}")
                    self.zb_ver_badge.setStyleSheet(badge_warn)
                    self.zb_ver_badge.setToolTip(
                        f"Доступна новая версия ZombieBuddy на GitHub: {latest_zb} (установлено {disp_ver})."
                    )
                elif ws_newer:
                    self.zb_ver_badge.setText(f"{disp_ver} · есть в WS")
                    self.zb_ver_badge.setStyleSheet(badge_warn)
                    self.zb_ver_badge.setToolTip(
                        "В Steam Workshop обновились файлы ZombieBuddy. Нажмите «Проверить обновление»."
                    )
                else:
                    self.zb_ver_badge.setText(f"✓ {disp_ver}")
                    self.zb_ver_badge.setStyleSheet(badge_ok)
                    self.zb_ver_badge.setToolTip(f"ZombieBuddy установлен и актуален ({disp_ver}).")

    def _confirm_viewpoint_warning(self, feature_name="ZombieBuddy / Viewpoint"):
        dlg = CleanDialog(
            self,
            f"⚠ Предупреждение: {feature_name}",
            "Связка ZombieBuddy и Project Viewpoint может работать нестабильно — возможны вылеты, "
            "артефакты интерфейса и просадки FPS.\n\n"
            "Рекомендуется играть без неё. Всё равно продолжить?",
            ok_text="Всё равно продолжить",
            cancel_text="Отмена",
        )
        return dlg.exec() == QDialog.Accepted

    def run_normal_profile(self):
        cfg_now = self.collect_config()
        specs_cur = self.specs

        def _work(emit):
            emit("Определение параметров системы...")
            sp = specs_cur or detect_system_specs()
            emit("Применение обычного профиля и восстановление бэкапов Viewpoint...")
            nc = apply_normal_profile_cfg(cfg_now, sp)
            restored = restore_viewpoint_backup_files()
            return sp, nc, restored

        specs, norm_cfg, restored = self.run_with_loader("Обычный режим", "Подготовка профиля...", _work)
        self.specs = specs
        self.cfg = norm_cfg
        self.apply_cfg_to_ui(norm_cfg)
        self.run_with_loader("Обычный режим", "Запись конфигов игры и Java...", lambda _e: self._apply_core())
        extra = f"\nВосстановлены из бэкапа: {', '.join(restored)}" if restored else ""
        self.show_info(
            "Обычный режим",
            "Возвращён обычный режим без профиля Viewpoint:\n"
            "• Компактный HUD поверх игры отключён (при желании включается вручную)\n"
            "• Сохранён осмотр вдаль при прицеливании и отключён сдвиг камеры при езде\n"
            "• Сохранены G1GC, подсветка ближнего боя и настройки под ваш ПК" + extra
        )


    def run_viewpoint_profile(self):
        cfg_now = self.collect_config()
        specs_cur = self.specs

        def _work(emit):
            emit("Определение параметров системы...")
            sp = specs_cur or detect_system_specs()
            emit("Настройка профиля Viewpoint...")
            vc = apply_viewpoint_profile_cfg(cfg_now, sp)
            tuned = tune_viewpoint_config_files()
            return sp, vc, tuned

        specs, vp_cfg, tuned = self.run_with_loader("Профиль Viewpoint", "Подготовка профиля...", _work)
        self.specs = specs
        self.cfg = vp_cfg
        self.apply_cfg_to_ui(vp_cfg)
        self.run_with_loader("Профиль Viewpoint", "Запись конфигов игры и Java...", lambda _e: self._apply_core())
        extra = f"\nОбновлены файлы Viewpoint: {', '.join(tuned)}" if tuned else "\nФайл настроек Viewpoint подтянется после первого открытия меню Delete в игре."
        self.show_info(
            "Профиль Viewpoint",
            "Применён щадящий профиль под Viewpoint:\n"
            "• Сохранён осмотр вдаль при прицеливании и снято жёсткое ограничение зума\n"
            "• Отключён компактный HUD поверх игры (чтобы не конфликтовал с мышью)\n"
            "• Включены G1GC и сжатие текстур" + extra
        )

    def _run_pzopt_install_async(self, pz_dir, specs=None, cfg=None):
        dlg = PzOptProgressDialog(self, "Установка PZ_Optimization")
        worker = PzOptInstallWorker(pz_dir, specs=specs, cfg=cfg)
        worker.stage_changed.connect(dlg.set_stage)
        worker.done.connect(dlg.finish)
        worker.start()
        dlg.exec()
        worker.wait()
        self.refresh_mod_buttons()
        return worker.ok, worker.msg

    def run_toggle_pzopt(self):
        pz_dir = self.path_entry.text().strip()
        if is_pzopt_present(pz_dir):
            self.run_remove_pzopt()
        else:
            self.run_install_pzopt()

    def run_install_pzopt(self):
        specs = self.specs or detect_system_specs()
        self.specs = specs
        _, msg = self._run_pzopt_install_async(self.path_entry.text().strip(), specs=specs, cfg=self.collect_config())
        self.show_info("PZ_Optimization", msg)

    def run_update_pzopt(self):
        pz_dir = self.path_entry.text().strip()
        specs = self.specs or detect_system_specs()
        self.specs = specs
        cfg_now = self.collect_config()
        _, msg = self.run_with_loader(
            "Обновление PZ_Optimization",
            "Проверка обновлений PZ_Optimization...",
            lambda emit: check_pzopt_update(pz_dir, specs=specs, cfg=cfg_now, stage_cb=emit),
        )
        self.refresh_mod_buttons()
        self.show_info("Обновление PZ_Optimization", msg)

    def run_status_pzopt(self):
        pz_dir = self.path_entry.text().strip()
        msg = self.run_with_loader("Статус PZ_Optimization", "Чтение файлов и agent.log...", lambda _e: get_pzopt_status_text(pz_dir))
        self.refresh_mod_buttons()
        self.show_info("Статус PZ_Optimization", msg)

    def run_apply_pzopt_preset(self):
        pz_dir = self.path_entry.text().strip()
        if not is_pzopt_present(pz_dir):
            self.show_info("PZ_Optimization", "Сначала установите PZ_Optimization кнопкой «Установить».")
            return
        specs = self.specs or detect_system_specs()
        self.specs = specs
        cfg_now = self.collect_config()
        lbl = self.run_with_loader(
            "Пресет HATELOVE_OPTIMIZATION",
            "Фильтрация ключей под ваш билд и запись конфига...",
            lambda _e: apply_pzopt_recommended_preset(specs, cfg_now, force_reset=True),
        )
        self.refresh_mod_buttons()
        self.show_info("Пресет применён", f"Записан актуальный пресет PZ_Optimization:\n\n• {lbl}")

    def run_remove_pzopt(self):
        pz_dir = self.path_entry.text().strip()
        _, msg = self.run_with_loader("Удаление PZ_Optimization", "Очистка файлов и конфига Java...", lambda _e: remove_pz_optimization(pz_dir))
        self.refresh_mod_buttons()
        self.show_info("PZ_Optimization", msg)

    def run_toggle_zombiebuddy(self):
        pz_dir = self.path_entry.text().strip()
        if is_zombiebuddy_present(pz_dir):
            self.run_remove_zombiebuddy()
        else:
            self.run_install_zombiebuddy()

    def run_install_zombiebuddy(self):
        if not self._confirm_viewpoint_warning("Установка ZombieBuddy"):
            return
        pz_dir = self.path_entry.text().strip()
        _, msg = self.run_with_loader(
            "Установка ZombieBuddy",
            "Поиск ZombieBuddy в Steam Workshop / GitHub...",
            lambda emit: install_zombiebuddy(pz_dir, stage_cb=emit, prefer_github=False),
        )
        self.refresh_mod_buttons()
        self.show_info("ZombieBuddy", msg)

    def run_update_zombiebuddy(self):
        pz_dir = self.path_entry.text().strip()
        _, msg = self.run_with_loader(
            "Обновление ZombieBuddy",
            "Проверка актуальной версии ZombieBuddy...",
            lambda emit: check_zombiebuddy_update(pz_dir, stage_cb=emit),
        )
        self.refresh_mod_buttons()
        self.show_info("Обновление ZombieBuddy", msg)

    def run_remove_zombiebuddy(self):
        pz_dir = self.path_entry.text().strip()
        _, msg = self.run_with_loader("Удаление ZombieBuddy", "Удаление ZombieBuddy из папки игры...", lambda _e: remove_zombiebuddy(pz_dir))
        self.refresh_mod_buttons()
        self.show_info("ZombieBuddy", msg)

    def apply_valentin_shader(self):
        _, msg = install_valentin_shader(self.path_entry.text().strip())
        self.refresh_reshade_status()
        self.show_info("Шейдер от Валентина", msg)

    def run_auto_find_pz(self):
        found = auto_detect_pz()
        if found:
            self.path_entry.setText(found)
            self.save_all()
            self.show_info("Папка найдена", f"Обнаружена папка игры:\n\n{found}")
        else:
            self.show_info("Папка не найдена", "Укажите папку с ProjectZomboid64.json через кнопку «Обзор».")

    def show_steam_arg_guide(self):
        self.show_info(
            "Параметры запуска Steam",
            "1. Нажмите «Копировать» рядом со строкой параметров.\n"
            "2. Откройте Steam → Библиотека → ПКМ по Project Zomboid → Свойства.\n"
            "3. В поле «Параметры запуска» вставьте скопированную строку (Ctrl+V)."
        )

    def select_preset(self, val):
        self.selected_mode = val
        if val != "off":
            specs = self.specs or detect_system_specs()
            self.specs = specs
            new_cfg = build_preset_config(val, self.collect_config(), specs)
            self.cfg = new_cfg
            self.apply_cfg_to_ui(new_cfg)
        else:
            self._refresh_preset_cards()
        self._schedule_auto_apply(f"Применение: {MODE_LABELS.get(val, val)}...")

    def _refresh_preset_cards(self):
        for val, card in self.preset_cards.items():
            card.set_active(val == self.selected_mode)

    def collect_config(self):
        self.cfg["pz_dir"] = self.path_entry.text().strip()
        self.cfg["ram"] = self.ram_selector.value
        self.cfg["gc"] = self.gc_selector.value
        self.cfg["gc_pause"] = self.gc_pause_selector.value
        self.cfg["disable_perf_shm"] = self.shm_sw.isChecked()
        self.cfg["limit_gc_threads"] = self.gc_threads_sw.isChecked()
        self.cfg["expand_code_cache"] = self.jit_cache_sw.isChecked()
        self.cfg["zgc_no_uncommit"] = self.zgc_uncommit_sw.isChecked()
        self.cfg["fps_mode"] = self.selected_mode
        self.cfg["fps_cap"] = self.fps_cap_selector.value
        self.cfg["menu_fps"] = self.fps_cap_selector.value
        self.cfg["vsync"] = self.vsync_sw.isChecked()
        self.cfg["display_mode"] = self.display_mode_selector.value
        self.cfg["smooth_light"] = self.smooth_light_sw.isChecked()
        self.cfg["ui_fps"] = self.ui_fps_selector.value
        self.cfg["ui_size"] = self.ui_size_selector.value
        self.cfg["ui_offscreen"] = self.ui_offscreen_sw.isChecked()
        self.cfg["melee_outline"] = self.melee_outline_sw.isChecked()
        self.cfg["disable_corpse_shadows"] = self.corpse_shadows_sw.isChecked()
        self.cfg["limit_ragdolls"] = self.limit_ragdolls_sw.isChecked()
        self.cfg["tiered_zombie_updates"] = self.tiered_zombies_sw.isChecked()
        self.cfg["disable_blood_decals"] = self.blood_decals_sw.isChecked()
        self.cfg["gl_threaded"] = self.gl_threaded_sw.isChecked()
        self.cfg["jvm_pretouch"] = self.pretouch_sw.isChecked()
        self.cfg["world_tex"] = self.world_tex_selector.value
        self.cfg["vehicle_tex"] = self.vehicle_tex_selector.value
        self.cfg["tex_compression"] = self.tex_comp_sw.isChecked()
        self.cfg["enable_mipmaps"] = self.mipmaps_sw.isChecked()
        self.cfg["items_3d"] = self.items_3d_sw.isChecked()
        self.cfg["high_res_items"] = self.high_res_items_sw.isChecked()
        self.cfg["deep_cpu_opt"] = self.deep_cpu_sw.isChecked()
        self.cfg["disable_rain_all"] = self.rain_all_sw.isChecked()
        self.cfg["disable_wind"] = self.wind_sw.isChecked()
        self.cfg["disable_camera_pan"] = self.cam_pan_sw.isChecked()
        self.cfg["disable_lightning"] = self.lightning_sw.isChecked()
        self.cfg["max_zoom"] = self.max_zoom_selector.value
        self.cfg["limit_max_zoom"] = (self.max_zoom_selector.value != "250")
        self.cfg["ultra_stability"] = self.ultra_stab_sw.isChecked()
        self.cfg["pzopt_fsr1"] = self.pzopt_fsr1_sw.isChecked()
        self.cfg["chunk_grid"] = self.chunk_grid_selector.value
        self.cfg["chunk_follow_view"] = self.chunk_follow_sw.isChecked()
        self.cfg["hatelove_agent_enabled"] = self.hl_agent_sw.isChecked()
        self.cfg["hatelove_vram_steady"] = self.hl_vram_steady_sw.isChecked()
        self.cfg["hatelove_gl_state_shadow"] = self.hl_gl_shadow_sw.isChecked()
        self.cfg["hatelove_gl_uniform_shadow"] = self.hl_gl_uniform_sw.isChecked()
        self.cfg["hatelove_gl_error_filter"] = self.hl_gl_err_sw.isChecked()
        self.cfg["hatelove_direct_ram_guard"] = self.hl_direct_ram_sw.isChecked()
        self.cfg["hatelove_async_console"] = self.hl_async_con_sw.isChecked()
        self.cfg["hatelove_thread_sculpt"] = self.hl_thread_sculpt_sw.isChecked()
        self.cfg["hatelove_font_cache"] = self.hl_font_cache_sw.isChecked()
        self.cfg["hatelove_fmod_voice_cap"] = self.hl_fmod_cap_sw.isChecked()
        self.cfg["hatelove_vram_telemetry"] = self.hl_vram_tele_sw.isChecked()
        self.cfg["hatelove_safe_mode"] = self.hl_safe_mode_sw.isChecked()
        self.cfg["show_hud"] = self.hud_sw.isChecked()
        self.cfg["hud_corner"] = self.corner_selector.value
        for k, sw in self.sys_switches.items():
            self.cfg[k] = sw.isChecked()
        if self.cfg.get("autostart_tray", False):
            self.cfg["autostart_launcher"] = False
        return self.cfg

    def apply_cfg_to_ui(self, cfg):
        self.ram_selector.select(cfg["ram"])
        self.gc_selector.select(cfg["gc"])
        self.gc_pause_selector.select(str(cfg.get("gc_pause", "10")))
        self.shm_sw.setChecked(cfg["disable_perf_shm"])
        self.gc_threads_sw.setChecked(cfg["limit_gc_threads"])
        self.jit_cache_sw.setChecked(cfg["expand_code_cache"])
        self.zgc_uncommit_sw.setChecked(cfg["zgc_no_uncommit"])
        self.fps_cap_selector.select(str(cfg["fps_cap"]))
        self.vsync_sw.setChecked(cfg.get("vsync", False))
        self.display_mode_selector.select(str(cfg.get("display_mode", "borderless")))
        self.smooth_light_sw.setChecked(cfg.get("smooth_light", cfg.get("smooth_frametime", True)))
        self.ui_fps_selector.select(str(cfg.get("ui_fps", "45")))
        self.ui_size_selector.select(str(cfg.get("ui_size", "mini")))
        self.ui_offscreen_sw.setChecked(cfg.get("ui_offscreen", True))
        self.melee_outline_sw.setChecked(cfg.get("melee_outline", True))
        self.corpse_shadows_sw.setChecked(cfg.get("disable_corpse_shadows", True))
        self.limit_ragdolls_sw.setChecked(cfg.get("limit_ragdolls", True))
        self.tiered_zombies_sw.setChecked(cfg.get("tiered_zombie_updates", True))
        self.blood_decals_sw.setChecked(cfg.get("disable_blood_decals", True))
        self.gl_threaded_sw.setChecked(cfg.get("gl_threaded", False))
        self.pretouch_sw.setChecked(cfg.get("jvm_pretouch", True))
        self.world_tex_selector.select(str(cfg["world_tex"]))
        self.vehicle_tex_selector.select(str(cfg["vehicle_tex"]))
        self.tex_comp_sw.setChecked(cfg["tex_compression"])
        self.mipmaps_sw.setChecked(cfg.get("enable_mipmaps", True))
        self.items_3d_sw.setChecked(cfg.get("items_3d", True))
        self.high_res_items_sw.setChecked(cfg.get("high_res_items", False))
        self.deep_cpu_sw.setChecked(cfg["deep_cpu_opt"])
        self.rain_all_sw.setChecked(cfg["disable_rain_all"])
        self.wind_sw.setChecked(cfg["disable_wind"])
        self.cam_pan_sw.setChecked(cfg["disable_camera_pan"])
        self.lightning_sw.setChecked(cfg["disable_lightning"])
        self.max_zoom_selector.select(str(cfg.get("max_zoom", "175" if cfg.get("limit_max_zoom", False) else "250")))
        self.ultra_stab_sw.setChecked(cfg.get("ultra_stability", False))
        self.pzopt_fsr1_sw.setChecked(cfg.get("pzopt_fsr1", False))
        self.chunk_grid_selector.select(str(cfg.get("chunk_grid", "auto")))
        self.chunk_follow_sw.setChecked(cfg.get("chunk_follow_view", True))
        agent_on = bool(cfg.get("hatelove_agent_enabled", True))
        self.hl_agent_sw.setChecked(agent_on)
        self.hl_vram_steady_sw.setChecked(agent_on and cfg.get("hatelove_vram_steady", True))
        self.hl_gl_shadow_sw.setChecked(agent_on and cfg.get("hatelove_gl_state_shadow", False))
        self.hl_gl_uniform_sw.setChecked(agent_on and cfg.get("hatelove_gl_uniform_shadow", False))
        self.hl_gl_err_sw.setChecked(agent_on and cfg.get("hatelove_gl_error_filter", True))
        self.hl_direct_ram_sw.setChecked(agent_on and cfg.get("hatelove_direct_ram_guard", True))
        self.hl_async_con_sw.setChecked(agent_on and cfg.get("hatelove_async_console", True))
        self.hl_thread_sculpt_sw.setChecked(agent_on and cfg.get("hatelove_thread_sculpt", True))
        self.hl_font_cache_sw.setChecked(agent_on and cfg.get("hatelove_font_cache", True))
        self.hl_fmod_cap_sw.setChecked(agent_on and cfg.get("hatelove_fmod_voice_cap", True))
        self.hl_vram_tele_sw.setChecked(agent_on and cfg.get("hatelove_vram_telemetry", True))
        self.hl_safe_mode_sw.setChecked(agent_on and cfg.get("hatelove_safe_mode", False))
        bind_hatelove_master_switch(self, agent_on)
        self.hud_sw.setChecked(cfg.get("show_hud", True))
        self.corner_selector.select(str(cfg.get("hud_corner", "top_left")))
        self.selected_mode = cfg["fps_mode"]
        self._refresh_preset_cards()
        for k, sw in self.sys_switches.items():
            sw.setChecked(cfg.get(k, False))

    def calc_boost_score(self):
        score = 10
        for k, w in [
            ("disable_perf_shm", 5), ("limit_gc_threads", 5), ("expand_code_cache", 5),
            ("deep_cpu_opt", 7), ("disable_rain_all", 6), ("disable_wind", 6),
            ("disable_lightning", 3), ("turbo_cpu", 8), ("high_power", 6),
            ("timer_1ms", 5), ("force_gpu", 5), ("win11_windowed_opt", 2),
            ("nv_opengl_dxgi", 2), ("disable_gamedvr", 4), ("throttle_browsers", 3), ("trim_bg_ram", 2),
            ("periodic_ram_trim", 3)
        ]:
            if self.cfg.get(k):
                score += w
        score += {"potato": 14, "ultra_fps": 12, "stream_balance": 8, "cpu_only": 5, "off": 0}.get(self.cfg.get("fps_mode", "ultra_fps"), 0)
        if str(self.cfg.get("world_tex", "0")) in ("0", "1"):
            score += 3
        return min(100, score)

    def open_switches_overlay(self):
        if getattr(self, "switches_overlay", None) is not None:
            self.switches_overlay.open_overlay()

    def open_profile_details(self):
        cfg = self.collect_config()
        sp = self.specs or {}
        on_off = lambda v: "ВКЛ" if v else "ВЫКЛ"
        tex_map = {"1": "256px", "2": "512px", "3": "1024px", "4": "2048px"}
        ui_sz_map = {"mini": "Маленький", "default": "Стандарт", "keep": "Не трогать"}
        disp_map = {"borderless": "Без рамок", "fullscreen": "Полный экран"}
        cap_txt = "Без лимита (∞)" if cfg.get("fps_cap") == "uncapped" else f"{cfg.get('fps_cap', '90')} FPS"
        zoom_txt = "∞ (250%)" if str(cfg.get("max_zoom", "250")) == "250" else f"{cfg.get('max_zoom')}%"

        pz_dir = cfg.get("pz_dir", "").strip()
        pzo_on = is_pzopt_present(pz_dir)
        zb_on = is_zombiebuddy_present(pz_dir)
        pzo_ini = os.path.join(ZOMBOID_USER_DIR, "pzopt", "options.ini")
        pzo_keys_cnt = len(_read_pzopt_ini_dict(pzo_ini)) if os.path.isfile(pzo_ini) else 0

        lines = [
            f"=== HATElove_optimizator v{APP_VERSION} ===",
            f"Профиль          : {MODE_LABELS.get(cfg.get('fps_mode'), cfg.get('fps_mode'))}",
            f"Папка игры       : {pz_dir or 'не указана'}",
        ]
        if sp:
            vram_s = f" ({sp['vram_gb']} ГБ)" if sp.get("vram_gb") else ""
            lines.append(
                f"Железо           : {sp.get('tier', '?')} | {sp.get('phys_cores', '?')}C/{sp.get('log_threads', '?')}T | "
                f"{sp.get('ram_gb', '?')} ГБ ОЗУ | {sp.get('hz', '?')} Гц | {sp.get('gpu_name', '?')}{vram_s}"
            )

        lines.extend([
            "",
            "[ JAVA / JVM ]",
            f"  ОЗУ Java       : {cfg.get('ram')} | Сборщик: {cfg.get('gc')} (пауза {cfg.get('gc_pause')} мс)",
            f"  PreTouch       : {on_off(cfg.get('jvm_pretouch'))} | Кэш кода: {on_off(cfg.get('expand_code_cache'))}",
            f"  Лимит GC-пот.  : {on_off(cfg.get('limit_gc_threads'))} | Без PerfSHM: {on_off(cfg.get('disable_perf_shm'))}",
            "",
            "[ ГРАФИКА И ЭКРАН ]",
            f"  Лимит FPS      : {cap_txt} | V-Sync: {on_off(cfg.get('vsync'))} | Экран: {disp_map.get(cfg.get('display_mode'), cfg.get('display_mode'))}",
            f"  Интерфейс      : {cfg.get('ui_fps')} FPS | Размер: {ui_sz_map.get(cfg.get('ui_size'), cfg.get('ui_size'))} | Offscreen FBO: {on_off(cfg.get('ui_offscreen'))}",
            f"  Текстуры       : Мир {tex_map.get(str(cfg.get('world_tex')), '?')} | Авто {tex_map.get(str(cfg.get('vehicle_tex')), '?')} | Сжатие: {on_off(cfg.get('tex_compression'))} | Мипмапы: {on_off(cfg.get('enable_mipmaps'))}",
            f"  Камера и свет  : Макс. зум {zoom_txt} | Плавный свет: {on_off(cfg.get('smooth_light'))} | Без сдвига при езде: {on_off(cfg.get('disable_camera_pan'))}",
            f"  Эффекты и бой  : Без дождя: {on_off(cfg.get('disable_rain_all'))} | Без ветра: {on_off(cfg.get('disable_wind'))} | Без крови: {on_off(cfg.get('disable_blood_decals'))}",
            f"  3D и трупы     : 3D-предметы: {on_off(cfg.get('items_3d'))} | HighRes: {on_off(cfg.get('high_res_items'))} | Без теней трупов: {on_off(cfg.get('disable_corpse_shadows'))} | Ragdolls=5: {on_off(cfg.get('limit_ragdolls'))}",
            f"  OpenGL MT (NV) : {on_off(cfg.get('gl_threaded'))} | Подсветка боя: {on_off(cfg.get('melee_outline'))}",
            "",
            "[ МОДЫ ДВИЖКА ]",
            f"  PZ_Optimization: {'Установлен' if pzo_on else 'Не установлен'} (ключей в options.ini: {pzo_keys_cnt})",
            f"  Ультра-стаб.   : {on_off(cfg.get('ultra_stability'))} | FSR 1.0 (50–67%): {on_off(cfg.get('pzopt_fsr1'))}",
            f"  Чанки (PZ_Opt) : {'Авто' if str(cfg.get('chunk_grid', 'auto')) == 'auto' else ('Сток (19×19)' if str(cfg.get('chunk_grid')) == '0' else str(cfg.get('chunk_grid')) + '×' + str(cfg.get('chunk_grid')))} | За камерой: {on_off(cfg.get('chunk_follow_view', True))}",
            f"  ZombieBuddy    : {'Установлен' if zb_on else 'Не установлен'} | Режим Viewpoint: {on_off(cfg.get('viewpoint_mode'))}",
            "",
            "[ СИСТЕМА WINDOWS ]",
            f"  Приоритет CPU  : {on_off(cfg.get('turbo_cpu'))} | Питание MAX: {on_off(cfg.get('high_power'))} | Таймер 1 мс: {on_off(cfg.get('timer_1ms'))}",
            f"  Видеокарта     : Дискретная: {on_off(cfg.get('force_gpu'))} | Win11 Direct Flip: {on_off(cfg.get('win11_windowed_opt'))} | NVIDIA DXGI: {on_off(cfg.get('nv_opengl_dxgi'))}",
            f"  Фон и память   : Приглуш. браузеров: {on_off(cfg.get('throttle_browsers'))} | Очистка ОЗУ: {on_off(cfg.get('trim_bg_ram'))} | Раз в 10 мин: {on_off(cfg.get('periodic_ram_trim'))}",
            f"  options.ini    : {'Перезаписывать при запуске' if cfg.get('sync_options_on_launch') else 'Свободный режим (сохраняет правки в игре)'}",
            f"  Автообнов. мод.: {on_off(cfg.get('auto_update_mods_bg'))} | Трей: {on_off(cfg.get('minimize_to_tray'))} | HUD: {on_off(cfg.get('show_hud'))}",
        ])

        ProfileDetailsDialog(self, "\n".join(lines)).exec()

    def _update_tweaks_counter(self):
        if getattr(self, "switches_overlay", None) is not None:
            active, total = self.switches_overlay.update_counter()
            if hasattr(self, "tweaks_count_lbl"):
                self.tweaks_count_lbl.setText(
                    f"Активно: {active} из {total} параметров (Java, свет, рендер, погода, FSR 1.0, ультра-стабильность)"
                )

    def refresh_summary(self):
        cfg = self.collect_config()
        cap_txt = "∞" if cfg["fps_cap"] == "uncapped" else cfg["fps_cap"]
        self.m_fps.setText(cap_txt)
        self.m_boost.setText(f"{self.calc_boost_score()}%")
        self.summary_lbl.setText(f"{MODE_LABELS.get(cfg['fps_mode'], cfg['fps_mode'])} · ОЗУ {cfg['ram']} · {cfg['gc']}")
        self.refresh_options_live()
        self._update_tweaks_counter()
        self.refresh_mod_buttons()

    def refresh_options_live(self):
        st = read_options_status()
        if not st["exists"]:
            self.options_live_lbl.setText("options.ini не найден")
            self.options_live_lbl.setStyleSheet(f"color: {ACCENT_RED}; border: none;")
            return
        fps_txt = "∞ FPS" if st["uncappedFPS"] == "true" else f"{st['frameRate']} FPS"
        w_tex = {"1": "256", "2": "512", "3": "1024", "4": "2048"}.get(st["maxTextureSize"], st["maxTextureSize"])
        v_tex = {"1": "256", "2": "512", "3": "1024", "4": "2048"}.get(st["maxVehicleTextureSize"], st["maxVehicleTextureSize"])
        self.options_live_lbl.setText(f"options.ini: {fps_txt} · Мир {w_tex}px · Авто {v_tex}px")
        self.options_live_lbl.setStyleSheet(f"color: {ACCENT_MINT}; border: none;")

    def _set_save_btn_mode(self, mode):
        btn = getattr(self, "save_ic", None)
        if btn is None:
            return
        if mode == "busy":
            btn.setEnabled(False)
            btn.setText("⟳  ПРИМЕНЕНИЕ...")
            btn.setStyleSheet("""
                QPushButton {
                    background-color: rgba(249, 115, 22, 38);
                    color: #FDBA74;
                    border: 1px solid rgba(249, 115, 22, 110);
                    border-radius: 10px;
                    letter-spacing: 0.5px;
                }
            """)
        else:
            btn.setEnabled(False)
            btn.setText("✓  ПРИМЕНЕНО")
            btn.setStyleSheet("""
                QPushButton {
                    background-color: rgba(255, 255, 255, 8);
                    color: #71717A;
                    border: 1px solid rgba(255, 255, 255, 16);
                    border-radius: 10px;
                    letter-spacing: 0.5px;
                }
            """)

    def _schedule_auto_apply(self, instant_title="Применение..."):
        cfg_now = self.collect_config()
        save_config(cfg_now)
        self._set_save_btn_mode("busy")
        self._toast(instant_title, 2000)
        if getattr(self, "_auto_apply_timer", None) is not None:
            self._auto_apply_timer.start(450)

    def _start_bg_auto_apply(self):
        if is_process_running({"projectzomboid64.exe", "projectzomboid32.exe"}):
            self.refresh_summary()
            self._set_save_btn_mode("idle")
            self._toast("Закройте игру для применения", 3000)
            self._show_save_popup(
                "Игра запущена",
                "Сохранено в config.json. Закройте PZ, чтобы применить options.ini",
                ms=3200,
            )
            return
        if getattr(self, "_auto_apply_busy", False):
            self._auto_apply_pending = True
            return
        self._auto_apply_busy = True
        self._auto_apply_pending = False
        self._set_save_btn_mode("busy")
        cfg_copy = dict(self.collect_config())

        def _worker():
            ok_jvm, msg_jvm, msg_opt = True, "", ""
            try:
                _, msg_opt = apply_options_patch(cfg_copy)
            except Exception as e:
                msg_opt = str(e)
            try:
                ok_jvm, msg_jvm = apply_jvm_patch(cfg_copy)
            except Exception as e:
                ok_jvm, msg_jvm = False, str(e)
            try:
                enforce_dedicated_gpu(cfg_copy.get("pz_dir", ""), enable=cfg_copy.get("force_gpu", True))
                set_disable_fso(cfg_copy.get("pz_dir", ""), enable=cfg_copy.get("disable_fso", False))
                set_win11_windowed_opt(enable=cfg_copy.get("win11_windowed_opt", True))
                apply_nvidia_opengl_profile(
                    cfg_copy.get("pz_dir", ""),
                    enable=cfg_copy.get("nv_opengl_dxgi", True),
                    vsync=cfg_copy.get("vsync", False),
                    gl_threaded=cfg_copy.get("gl_threaded", False),
                )
                set_disable_gamedvr(bool(cfg_copy.get("disable_gamedvr", True)))
                if cfg_copy.get("autostart_tray", False):
                    set_windows_autostart_tray(True)
                elif cfg_copy.get("autostart_launcher", False):
                    set_windows_autostart_launcher(True)
                else:
                    set_windows_autostart_tray(False)
            except Exception:
                pass
            if self.running:
                self.signals.auto_apply_done.emit(ok_jvm, msg_jvm, msg_opt)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_auto_apply_done(self, ok_jvm, msg_jvm, msg_opt):
        if os.path.isfile(OPTIONS_PATH):
            try:
                self._last_options_mtime = max(
                    getattr(self, "_last_options_mtime", 0.0),
                    os.path.getmtime(OPTIONS_PATH),
                )
            except OSError:
                pass
        self._auto_apply_busy = False
        if getattr(self, "_auto_apply_pending", False):
            self._start_bg_auto_apply()
            return
        self.refresh_summary()
        self._set_save_btn_mode("idle")
        if ok_jvm:
            self._toast("Применено ✓", 2000)
            self._show_save_popup("Применено ✓", "options.ini, Java и Windows обновлены")
        else:
            self._toast("Ошибка Java (откат)", 3500)
            self._show_save_popup("Ошибка Java (откат)", msg_jvm, ms=3500)

    def _on_setting_changed(self, _=None):
        if not getattr(self, "_ui_ready", False):
            return
        self._schedule_auto_apply("Применение настроек...")

    def _on_path_edited(self):
        if not getattr(self, "_ui_ready", False):
            return
        new_path = self.path_entry.text().strip()
        if new_path != self.cfg.get("pz_dir", ""):
            self._schedule_auto_apply("Обновление пути игры...")

    def _show_save_popup(self, title="Сохранено", sub="Изменения записаны в config.json", ms=1800):
        if getattr(self, "save_popup", None) is not None:
            self.save_popup.show_message(title, sub, ms=ms)
            if getattr(self, "switches_overlay", None) is not None and self.switches_overlay.isVisible():
                self.save_popup.raise_()

    def _toast(self, text, ms=2500):
        self.toast_lbl.setText(text)
        if not hasattr(self, "_toast_timer"):
            self._toast_timer = QTimer(self)
            self._toast_timer.setSingleShot(True)
            self._toast_timer.timeout.connect(lambda: self.toast_lbl.setText(""))
        if text:
            self._toast_timer.start(ms)
        else:
            self._toast_timer.stop()

    def browse(self):
        folder = QFileDialog.getExistingDirectory(self, "Выберите папку ProjectZomboid", self.path_entry.text())
        if folder:
            self.path_entry.setText(folder)
            self._on_setting_changed()

    def copy_steam_cmd(self):
        QApplication.clipboard().setText(self.steam_cmd_str)
        self.copy_btn.setText("Готово ✓")
        self._show_save_popup("Скопировано", "Строка параметров Steam в буфере обмена")
        QTimer.singleShot(1800, lambda: self.copy_btn.setText("Копировать"))

    def save_all(self, silent=False):
        if silent:
            self._apply_core(respect_sync_flag=True)
            return
        self.apply_now_dialog()

    def _apply_core(self, respect_sync_flag=False):
        cfg = self.collect_config()
        save_config(cfg)
        ok_jvm, msg_jvm = apply_jvm_patch(cfg)
        if (not respect_sync_flag) or cfg.get("sync_options_on_launch", False):
            _, msg_opt = apply_options_patch(cfg)
        else:
            msg_opt = "Свободный режим (options.ini не перезаписывался)"
        enforce_dedicated_gpu(cfg["pz_dir"], enable=cfg.get("force_gpu", True))
        set_disable_fso(cfg["pz_dir"], enable=cfg.get("disable_fso", False))
        set_win11_windowed_opt(enable=cfg.get("win11_windowed_opt", True))
        apply_nvidia_opengl_profile(
            cfg.get("pz_dir", ""),
            enable=cfg.get("nv_opengl_dxgi", True),
            vsync=cfg.get("vsync", False),
            gl_threaded=cfg.get("gl_threaded", False),
        )
        set_disable_gamedvr(bool(cfg.get("disable_gamedvr", True)))
        self.refresh_summary()
        return ok_jvm, msg_jvm, msg_opt

    def apply_now_dialog(self):
        cfg = self.collect_config()
        save_config(cfg)
        if is_process_running({"projectzomboid64.exe", "projectzomboid32.exe"}):
            self.show_info(
                "Игра запущена",
                "Настройки сохранены в config.json, но Project Zomboid сейчас открыт.\n\n"
                "Закройте игру полностью и примените настройки снова, иначе PZ перезапишет options.ini при выходе."
            )
            return

        def _work(emit):
            emit("Обновление ProjectZomboid64.json (проверка JVM)...")
            ok_jvm, msg_jvm = apply_jvm_patch(cfg)
            emit("Обновление options.ini и пресета PZ_Optimization...")
            _, msg_opt = apply_options_patch(cfg)
            emit("Применение параметров Windows и драйвера NVIDIA...")
            enforce_dedicated_gpu(cfg["pz_dir"], enable=cfg.get("force_gpu", True))
            set_disable_fso(cfg["pz_dir"], enable=cfg.get("disable_fso", False))
            set_win11_windowed_opt(enable=cfg.get("win11_windowed_opt", True))
            apply_nvidia_opengl_profile(
                cfg.get("pz_dir", ""),
                enable=cfg.get("nv_opengl_dxgi", True),
                vsync=cfg.get("vsync", False),
                gl_threaded=cfg.get("gl_threaded", False),
            )
            set_disable_gamedvr(bool(cfg.get("disable_gamedvr", True)))
            return ok_jvm, msg_jvm, msg_opt

        ok_jvm, msg_jvm, msg_opt = self.run_with_loader("Применение настроек", "Запись конфигов...", _work)
        self.refresh_summary()
        self.refresh_mod_buttons()
        if ok_jvm:
            self.show_info("Настройки применены", f"Java:\n{msg_jvm}\n\nГрафика:\n{msg_opt}")
        else:
            self.show_info("Ошибка Java (выполнен откат)", f"{msg_jvm}\n\nИсходный файл восстановлен из резервной копии.")

    def run_auto_tune(self):
        if is_process_running({"projectzomboid64.exe", "projectzomboid32.exe"}):
            self.show_info(
                "Игра запущена",
                "Закройте Project Zomboid полностью перед автонастройкой, иначе игра заблокирует файлы и перезапишет options.ini при выходе."
            )
            return

        specs = self.specs or detect_system_specs()
        self.specs = specs
        dlg = AutoTuneDialog(self, specs)
        if dlg.exec() == QDialog.Accepted and dlg.choice:
            cur_cfg = self.collect_config()
            pz_dir = cur_cfg.get("pz_dir", "").strip()
            ok_rb, rb_info = self.run_with_loader(
                "Резервная копия",
                "Создание точки отката перед автонастройкой...",
                lambda emit: create_autotune_rollback_bundle(pz_dir, stage_cb=emit),
            )

            opt_cfg = compute_optimal_config(specs, cur_cfg, style=dlg.choice)
            self.cfg = opt_cfg
            self.apply_cfg_to_ui(opt_cfg)
            save_config(opt_cfg)
            opt_cfg_snap = dict(opt_cfg)

            def _apply_opt_bg(emit):
                emit("Этап 1/3: Настройка и проверка параметров Java (JVM)...")
                ok_j, msg_j = apply_jvm_patch(opt_cfg_snap, specs=specs)
                emit("Этап 2/3: Запись оптимальных настроек графики (options.ini)...")
                _, msg_o = apply_options_patch(opt_cfg_snap)
                emit("Этап 3/3: Применение параметров Windows и профиля NVIDIA...")
                enforce_dedicated_gpu(opt_cfg_snap.get("pz_dir", ""), enable=opt_cfg_snap.get("force_gpu", True))
                set_disable_fso(opt_cfg_snap.get("pz_dir", ""), enable=opt_cfg_snap.get("disable_fso", False))
                set_win11_windowed_opt(enable=opt_cfg_snap.get("win11_windowed_opt", True))
                apply_nvidia_opengl_profile(
                    opt_cfg_snap.get("pz_dir", ""),
                    enable=opt_cfg_snap.get("nv_opengl_dxgi", True),
                    vsync=opt_cfg_snap.get("vsync", False),
                    gl_threaded=opt_cfg_snap.get("gl_threaded", False),
                )
                set_disable_gamedvr(bool(opt_cfg_snap.get("disable_gamedvr", True)))
                return ok_j, msg_j, msg_o

            ok_jvm, msg_jvm, msg_opt = self.run_with_loader(
                "Автонастройка",
                "Применение оптимальных параметров Java и графики...",
                _apply_opt_bg,
            )
            self.refresh_summary()

            pz_dir = opt_cfg.get("pz_dir", "").strip()
            pzopt_summary = "пропущено пользователем"
            if dlg.install_pzopt:
                if pz_dir and os.path.exists(os.path.join(pz_dir, "ProjectZomboid64.json")):
                    try:
                        def _pzo_bg(emit):
                            ok_p, msg_p = check_pzopt_update(pz_dir, specs=specs, cfg=opt_cfg_snap, stage_cb=emit)
                            preset_l = ""
                            if ok_p:
                                emit("Финализация: активация агента и пресета HATELOVE_OPTIMIZATION...")
                                ensure_pzopt_agent_first(pz_dir, enable=True)
                                preset_l = apply_pzopt_recommended_preset(specs, opt_cfg_snap, force_reset=True)
                            return ok_p, msg_p, preset_l

                        ok_pzo, msg_pzo, preset_lbl = self.run_with_loader(
                            "PZ_Optimization (актуальная версия)",
                            "Проверка и установка последней версии PZ_Optimization...",
                            _pzo_bg,
                        )
                        if ok_pzo:
                            pzopt_summary = f"актуальная версия!\nПресет: {preset_lbl}"
                        else:
                            short_err = msg_pzo.splitlines()[0] if msg_pzo else "ошибка установки"
                            pzopt_summary = f"не удалось установить ({short_err})"
                    except Exception as e:
                        pzopt_summary = f"ошибка ({e})"
                else:
                    pzopt_summary = "папка ProjectZomboid не указана"

            vp_summary = "пропущено пользователем"
            if dlg.install_viewpoint_zb:
                if pz_dir and os.path.exists(os.path.join(pz_dir, "ProjectZomboid64.json")):
                    try:
                        ok_zb, msg_zb = self.run_with_loader(
                            "ZombieBuddy + Viewpoint",
                            "Проверка и установка актуального ZombieBuddy...",
                            lambda emit: check_zombiebuddy_update(pz_dir, stage_cb=emit),
                        )
                        need_vp = not bool(find_viewpoint_workshop_mod_dir(pz_dir))
                        need_zb_ws = not bool(find_zombiebuddy_workshop_mod_dir(pz_dir))
                        if need_vp or need_zb_ws:
                            sub_dlg = ViewpointSubscribeDialog(self, pz_dir, need_vp=need_vp, need_zb=need_zb_ws)
                            sub_dlg.exec()

                        opt_cfg = apply_viewpoint_profile_cfg(opt_cfg, specs)
                        self.cfg = opt_cfg
                        self.apply_cfg_to_ui(opt_cfg)
                        save_config(opt_cfg)
                        apply_options_patch(opt_cfg, sync_pzopt=False)

                        mods_to_enable = ["ZombieBuddy", "Viewpoint"]
                        if find_pzopt_workshop_mod_dir(pz_dir):
                            mods_to_enable.append("PZ_Optimization")
                        ensure_mods_enabled_in_default_txt(mods_to_enable)

                        vp_preset_lbl = apply_valentin_viewpoint_preset(specs, opt_cfg)
                        if is_pzopt_present(pz_dir):
                            apply_pzopt_recommended_preset(specs, opt_cfg)

                        vp_ready = bool(find_viewpoint_workshop_mod_dir(pz_dir))
                        zb_txt = "обновлён ✓" if ok_zb else f"ошибка ({msg_zb.splitlines()[0]})"
                        vp_txt = "активирован ✓" if vp_ready else "подпишитесь в Steam (ID 3809306528)"
                        vp_summary = (
                            f"ZombieBuddy: {zb_txt} | Viewpoint: {vp_txt}\n"
                            f"  Конфиг: {vp_preset_lbl}\n"
                            "  (!) При 1-м запуске игры нажмите «Yes» в окне проверки JAR (Delete — меню, O — 1-е лицо)"
                        )
                    except Exception as e:
                        vp_summary = f"ошибка ({e})"
                else:
                    vp_summary = "папка ProjectZomboid не указана"

            hl_summary = "отключён"
            if opt_cfg.get("hatelove_agent_enabled", True):
                if pz_dir and os.path.exists(os.path.join(pz_dir, "ProjectZomboid64.json")):
                    try:
                        def _hl_bg(emit):
                            ok_h, msg_h = install_or_update_hatelove_agent(pz_dir, stage_cb=emit)
                            jvm_res = None
                            if ok_h:
                                emit("Подключение агента в ProjectZomboid64.json и проверка JVM...")
                                jvm_res = apply_jvm_patch(opt_cfg, specs=specs)
                            return ok_h, msg_h, jvm_res

                        ok_hl, msg_hl, hl_jvm = self.run_with_loader(
                            "HATElove Client Agent",
                            "Проверка и установка hatelove-agent.jar...",
                            _hl_bg,
                        )
                        if hl_jvm is not None:
                            ok_jvm, msg_jvm = hl_jvm
                        hl_summary = msg_hl
                    except Exception as e:
                        hl_summary = f"ошибка ({e})"
                else:
                    hl_summary = "папка ProjectZomboid не указана"

            self.refresh_mod_buttons()
            extra_flags = []
            if opt_cfg.get("pzopt_fsr1"):
                extra_flags.append("FSR 1.0 (67%)")
            if opt_cfg.get("ultra_stability"):
                extra_flags.append("Ультра-стабильность (≤4 потоков)")
            flags_line = f"• Доп. модули: {', '.join(extra_flags)}\n" if extra_flags else ""

            label = "Максимум FPS" if dlg.choice == "max_fps" else "Комфортный"
            self._toast(f"Автонастройка ({label}) применена ✓", 3500)
            rb_line = (
                f"\n• Резервный откат: {os.path.basename(rb_info)} (в папке программы)"
                if ok_rb else ""
            )
            summary_txt = (
                f"• Система: {specs['tier']} ({specs['phys_cores']} ядер, {specs['ram_gb']} ГБ ОЗУ)\n"
                f"• Java: {msg_jvm}\n"
                f"• Графика: {msg_opt}\n"
                f"{flags_line}"
                f"• PZ_Optimization: {pzopt_summary}\n"
                f"• HATElove Client Agent: {hl_summary}\n"
                f"• ZombieBuddy + Viewpoint: {vp_summary}"
                f"{rb_line}"
            )
            QApplication.clipboard().setText(self.steam_cmd_str)
            AutoTuneResultDialog(
                self,
                f"Автонастройка ({label}) завершена",
                summary_txt,
                self.steam_cmd_str,
            ).exec()

    def run_win11_global_timer(self):
        hwnd = int(self.winId())
        _, msg = self.run_with_loader("Таймер Win11", "Запрос прав администратора (UAC)...", lambda _e: enable_win11_global_timer(hwnd))
        self.show_info("Таймер планировщика Win11", msg)

    def run_defender_exclusions(self):
        pz_dir = self.collect_config()["pz_dir"]
        hwnd = int(self.winId())
        _, msg = add_defender_exclusions(pz_dir, hwnd)
        self.show_info("Windows Defender", msg)

    def _create_shortcut_manual(self):
        ok, res = create_desktop_shortcut()
        self.cfg["desktop_shortcut_asked"] = True
        self.cfg["desktop_shortcut_declined"] = False
        if ok:
            self.cfg["desktop_shortcut_path"] = res
            save_config(self.cfg)
            self._show_save_popup("Ярлык создан ✓", os.path.basename(res))
        else:
            self.show_info("Не удалось создать ярлык", str(res))

    def test_hud(self):
        save_config(self.collect_config())
        cmd = [get_app_exe_path(), "--hud-test"] if IS_COMPILED else [sys.executable, os.path.abspath(__file__), "--hud-test"]
        subprocess.Popen(cmd)

    def run_console_scan(self):
        self.diag_box.setPlainText(analyze_pz_console())

    def run_perf_scan(self):
        self.diag_box.setPlainText(analyze_perf_log())

    def clean_pz_logs(self):
        logs_dir = os.path.join(ZOMBOID_USER_DIR, "Logs")
        freed, count = 0, 0
        if os.path.exists(logs_dir):
            for path in glob.glob(os.path.join(logs_dir, "logs_*.zip")):
                try:
                    freed += os.path.getsize(path)
                    os.remove(path)
                    count += 1
                except Exception:
                    pass
        self.show_info("Очистка логов", f"Удалено архивов: {count} ({freed / (1024 * 1024):.1f} МБ).")

    def run_clean_glcache(self):
        count, mb = self.run_with_loader("Очистка NVIDIA GLCache", "Удаление кэша шейдеров...", lambda _e: clean_nvidia_glcache())
        self.show_info("Кэш OpenGL", f"Удалено файлов: {count} ({mb:.1f} МБ).")

    def run_reset_mp_cache(self):
        cnt = self.run_with_loader("Кэш серверов MP", "Переименование папок кэша...", lambda _e: reset_mp_server_cache())
        msg = f"Сброшено папок кэша: {cnt}." if cnt > 0 else "Активных папок кэша не найдено."
        self.show_info("Кэш серверов", msg)

    def restore_all_backups(self):
        self.open_full_restore_dialog()

    def open_full_restore_dialog(self):
        if is_process_running({"projectzomboid64.exe", "projectzomboid32.exe"}):
            self.show_info(
                "Игра сейчас запущена",
                "Сначала полностью закройте Project Zomboid, а затем повторите «Полное восстановление…»."
            )
            return
        pz_dir = self.path_entry.text().strip()
        dlg = FullRestoreDialog(self, pz_dir, self.cfg)
        if dlg.exec() != QDialog.Accepted or not dlg.selected_opts:
            return
        opts = dlg.selected_opts
        if not any(opts.values()):
            self.show_info("Полное восстановление", "Не выбран ни один пункт для отката.")
            return
        report = self.run_with_loader(
            "Полное восстановление",
            "Выполнение выбранного отката...",
            lambda emit: execute_full_restore(pz_dir, self.cfg, opts, stage_cb=emit),
        )
        self.refresh_summary()
        self.refresh_mod_buttons()
        self.refresh_reshade_status()
        self.show_info("Итог восстановления", report)

    def open_perf_log_folder(self):
        if os.path.exists(PERF_LOG_PATH):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(PERF_LOG_PATH)])
        else:
            os.startfile(APP_DIR)

    def refresh_session_log(self):
        if os.path.exists(SESSION_LOG_PATH):
            with open(SESSION_LOG_PATH, "r", encoding="utf-8") as f:
                self.log_box.setPlainText(f.read())
        else:
            self.log_box.setPlainText("Записей пока нет.")

    # -------------------- BACKGROUND THREADS & DRAG --------------------

    def _bg_detect_specs(self):
        specs = detect_system_specs()
        self.specs = specs
        self.signals.hw_ready.emit(specs)

    def _bg_check_mod_releases(self):
        info = {"zb_tag": "", "zb_assets": False, "pzo_tag": ""}
        pz_dir = self.cfg.get("pz_dir", "")
        rev = get_pz_jar_revision(pz_dir) if pz_dir else None

        try:
            repo = ZOMBIEBUDDY_GITHUB_REPO or "zed-0xff/ZombieBuddy"
            req = urllib.request.Request(
                f"https://api.github.com/repos/{repo}/releases?per_page=5",
                headers={"Accept": "application/vnd.github+json", "User-Agent": "HATElove-Optimizator"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                rels = json.loads(resp.read().decode("utf-8"))
            for rel in rels:
                if rel.get("draft"):
                    continue
                info["zb_tag"] = rel.get("tag_name") or rel.get("name") or ""
                names = [(a.get("name") or "").lower() for a in rel.get("assets", [])]
                if ("zombiebuddy.jar" in names and "zbnative.dll" in names) or any(n.endswith(".zip") for n in names):
                    info["zb_assets"] = True
                break
        except Exception:
            pass

        if rev:
            try:
                gh_pzo = _fetch_pzopt_github_latest(rev, timeout=10)
                if gh_pzo:
                    info["pzo_tag"] = gh_pzo.get("tag", "")
                    info["pzo_asset_ts"] = int(gh_pzo.get("asset_ts", 0) or 0)
                    info["pzo_asset_updated"] = gh_pzo.get("asset_updated", "")
            except Exception:
                pass

        if APP_GITHUB_REPO:
            info["app_update"] = check_app_github_update(timeout=8)

        if self.running:
            self.signals.mod_releases_ready.emit(info)

    def _detect_outdated_installed_mods(self):
        pz_dir = self.cfg.get("pz_dir", "").strip()
        if not pz_dir or not os.path.isdir(pz_dir):
            return []
        outdated = []

        if is_pzopt_present(pz_dir):
            jar_rev = get_pz_jar_revision(pz_dir) or ""
            meta = _get_installed_pzopt_meta(pz_dir)
            inst_rev = meta.get("revision", "")
            inst_commit = meta.get("commit", "")
            inst_built = int(meta.get("built", 0) or 0)
            ws_dir, ws_meta = _get_pzopt_workshop_meta(pz_dir, jar_rev) if jar_rev else (None, {})
            ws_built = int(ws_meta.get("built", 0) or 0)
            ws_commit = ws_meta.get("commit", "")
            lat_ts = int(getattr(self, "_latest_pzo_asset_ts", 0) or 0)
            lat_upd = getattr(self, "_latest_pzo_asset_updated", "")
            lat_tag = getattr(self, "_latest_pzo_tag", "")

            rev_mismatch = bool(inst_rev and jar_rev and inst_rev != jar_rev)
            ws_newer = bool(
                ws_dir and (
                    (ws_built > inst_built)
                    or (ws_commit and inst_commit and ws_commit != inst_commit and ws_built >= inst_built)
                )
            )
            gh_newer = _is_pzopt_github_newer(
                meta,
                gh_tag=lat_tag,
                gh_asset_updated=lat_upd,
                gh_asset_ts=lat_ts,
            )
            if rev_mismatch or ws_newer or gh_newer:
                new_lbl = ws_commit if ws_newer else (lat_tag or jar_rev[:7])
                outdated.append(("pzopt", f"PZ_Optimization ({inst_commit or inst_rev[:7]} → {new_lbl})"))

        if is_zombiebuddy_present(pz_dir):
            meta = _get_installed_zombiebuddy_meta(pz_dir)
            inst_ver = meta.get("version") or meta.get("tag") or ""
            lat = getattr(self, "_latest_zb_tag", "")
            gh_direct = getattr(self, "_latest_zb_has_assets", False)
            n_lat = re.sub(r"^[^0-9]*", "", lat).strip()
            n_ins = re.sub(r"^[^0-9]*", "", inst_ver).strip()
            gh_newer = bool(gh_direct and n_lat and n_ins and n_lat != n_ins)
            ws_newer = False
            ws_jar, _ = find_zombiebuddy_files(pz_dir)
            cur_jar = os.path.join(pz_dir, "ZombieBuddy.jar")
            if ws_jar and os.path.isfile(cur_jar):
                try:
                    ws_newer = os.path.getsize(ws_jar) != os.path.getsize(cur_jar) and int(os.path.getmtime(ws_jar)) > int(os.path.getmtime(cur_jar)) + 5
                except Exception:
                    pass
            if gh_newer or ws_newer:
                outdated.append(("zombiebuddy", f"ZombieBuddy ({inst_ver or 'старая'} → {lat or 'Workshop'})"))

        return outdated

    def _run_bg_mod_updates(self, outdated_list):
        if self._bg_mod_updating:
            return
        self._bg_mod_updating = True
        self._bg_updating_mods = {mod_key for mod_key, _ in outdated_list}
        self.refresh_mod_buttons()
        self._toast("Обновление модов в фоне...", 4000)
        pz_dir = self.cfg.get("pz_dir", "").strip()
        cfg_copy = dict(self.cfg)
        specs_copy = self.specs or detect_system_specs()

        def _worker():
            done_msgs = []
            try:
                for mod_key, label in outdated_list:
                    if is_process_running({"projectzomboid64.exe", "projectzomboid32.exe"}):
                        break
                    if mod_key == "pzopt":
                        ok, _ = check_pzopt_update(pz_dir, specs=specs_copy, cfg=cfg_copy)
                        if ok:
                            done_msgs.append(f"✓ {label}")
                    elif mod_key == "zombiebuddy":
                        ok, _ = check_zombiebuddy_update(pz_dir)
                        if ok:
                            done_msgs.append(f"✓ {label}")
            finally:
                self._bg_updating_mods.clear()
                self._bg_mod_updating = False
                if self.running:
                    self.signals.mod_update_state.emit()
            if done_msgs and self.running:
                self.signals.mod_auto_updated.emit("\n".join(done_msgs))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_mod_auto_updated(self, summary):
        self.refresh_mod_buttons()
        self._show_save_popup("Моды обновлены в фоне ✓", summary.replace("\n", " · "), ms=3500)
        if self.tray_icon and self.tray_icon.isVisible() and not self.isVisible():
            self.tray_icon.showMessage("HATElove_optimizator", f"Обновлены моды:\n{summary}", QSystemTrayIcon.Information, 4000)

    def _on_mod_releases_ready(self, info):
        if info.get("zb_tag"):
            self._latest_zb_tag = info["zb_tag"]
            self._latest_zb_has_assets = bool(info.get("zb_assets"))
        if info.get("pzo_tag"):
            self._latest_pzo_tag = info["pzo_tag"]
        if info.get("pzo_asset_ts"):
            self._latest_pzo_asset_ts = int(info["pzo_asset_ts"])
        if info.get("pzo_asset_updated"):
            self._latest_pzo_asset_updated = info["pzo_asset_updated"]
        self.refresh_mod_buttons()

        app_upd = info.get("app_update")
        if isinstance(app_upd, dict) and app_upd.get("available"):
            self._prompt_app_update(app_upd, force=False)

        outdated = self._detect_outdated_installed_mods()
        if not outdated:
            return

        game_running = is_process_running({"projectzomboid64.exe", "projectzomboid32.exe"})
        if self.cfg.get("auto_update_mods_bg", True) and not game_running:
            self._run_bg_mod_updates(outdated)
            return

        sig_key = tuple(lbl for _, lbl in outdated)
        if sig_key in self._mod_update_prompted:
            return
        self._mod_update_prompted.add(sig_key)

        names_str = "\n• ".join(lbl for _, lbl in outdated)
        any_visible = self.isVisible() or (self.launcher_win is not None and self.launcher_win.isVisible())
        if not any_visible:
            if self.tray_icon and self.tray_icon.isVisible():
                self.tray_icon.showMessage(
                    "Доступны обновления модов",
                    f"Вышли новые версии:\n• {names_str}",
                    QSystemTrayIcon.Information,
                    5000,
                )
            return

        if game_running:
            self._show_save_popup("Доступно обновление модов", "Закройте игру для обновления", ms=4000)
            return

        dlg = CleanDialog(
            self._active_modal_parent(),
            "Доступны обновления модов",
            f"Найдены более свежие версии установленных модов:\n\n• {names_str}\n\nОбновить сейчас? (Включите «Обновлять моды в фоне» во вкладке Система, чтобы обновлять автоматически.)",
            ok_text="Обновить сейчас",
            cancel_text="Позже",
        )
        if dlg.exec() == QDialog.Accepted:
            self._run_bg_mod_updates(outdated)

    def _prompt_app_update(self, upd, force=False):
        ver = str(upd.get("version") or "").strip()
        any_visible = self.isVisible() or (self.launcher_win is not None and self.launcher_win.isVisible())
        if not force:
            if getattr(self, "_app_update_prompted", "") == ver:
                return
            self._app_update_prompted = ver
            if not any_visible:
                if self.tray_icon and self.tray_icon.isVisible():
                    self.tray_icon.showMessage(
                        "Доступно обновление HATElove_optimizator",
                        f"Вышла версия {ver} (текущая v{APP_VERSION}). Откройте программу для обновления.",
                        QSystemTrayIcon.Information,
                        5000,
                    )
                return

        dlg = AppUpdateDialog(self._active_modal_parent(), upd)
        if dlg.exec() != QDialog.Accepted:
            return

        dl_url = upd.get("download_url", "")
        if dl_url and IS_COMPILED:
            ok, msg = self.run_with_loader(
                f"Обновление до {ver}",
                "Подготовка загрузки с GitHub...",
                lambda emit: download_and_apply_app_update(dl_url, stage_cb=emit),
            )
            if ok:
                self._quit_from_tray()
            else:
                self.show_info("Ошибка обновления", msg)
        else:
            webbrowser.open(upd.get("html_url") or f"https://github.com/{APP_GITHUB_REPO}/releases/latest")

    def run_check_app_update(self):
        if not str(APP_GITHUB_REPO or "").strip():
            self.show_info(
                "Обновление с GitHub",
                "Репозиторий GitHub ещё не подключён (переменная APP_GITHUB_REPO пустая).",
            )
            return
        res = self.run_with_loader(
            "Проверка обновлений",
            "Запрос последнего релиза с GitHub...",
            lambda _e: check_app_github_update(timeout=10),
        )
        if res is None:
            self.show_info("Ошибка сети", "Не удалось подключиться к GitHub. Проверьте интернет или VPN.")
        elif not res.get("available"):
            self.show_info("Актуальная версия", f"У вас уже установлена последняя версия HATElove_optimizator (v{APP_VERSION}).")
        else:
            self._prompt_app_update(res, force=True)

    def _on_hw_ready(self, specs):
        cpu = specs["cpu_name"].replace(" with Radeon Graphics", "").replace("(R)", "").replace("(TM)", "").strip()
        gpu = specs["gpu_name"].replace("NVIDIA GeForce ", "").strip()
        self.hw_lbl.setText(f"{specs['tier']} · {cpu} · {specs['ram_gb']} ГБ · {gpu} ({specs['hz']} Гц)")

    def _bg_telemetry_loop(self):
        psutil.cpu_percent(interval=None)
        tick_i = 0
        cached_hz = []
        while self.running:
            cpu = psutil.cpu_percent(interval=1 if self.isVisible() else 5)
            vm = psutil.virtual_memory()
            pz_ram = None
            obs_running = False
            for p in psutil.process_iter(["name"]):
                try:
                    nm = (p.info["name"] or "").lower()
                    if nm == "projectzomboid64.exe":
                        pz_ram = p.memory_info().rss / (1024 ** 3)
                    elif nm in ("obs64.exe", "obs32.exe"):
                        obs_running = True
                except Exception:
                    pass

            if tick_i % 5 == 0:
                cached_hz = get_all_monitors_hz()
            tick_i += 1

            warn_txt = ""
            if cached_hz:
                hz_vals = [h for _, h in cached_hz]
                prim_hz = next((h for is_p, h in cached_hz if is_p), hz_vals[0])
                exp_hz = (self.specs or {}).get("hz", 0)
                if exp_hz > 60 and prim_hz <= 60:
                    warn_txt = f"⚠ Экран сбросился на {prim_hz} Гц (было {exp_hz} Гц) — проверьте Дисплей"
                elif obs_running and len(set(hz_vals)) > 1:
                    hz_str = "/".join(str(x) for x in sorted(set(hz_vals), reverse=True))
                    warn_txt = f"⚠ OBS + разные Гц ({hz_str}): выключите предпросмотр в OBS"
            if not warn_txt and is_windows_11() and self.cfg.get("disable_fso", False):
                warn_txt = "⚠ Win11: выключите FSO во вкладке «Система» (риск лока 60 FPS)"

            if self.running:
                self.signals.stats_tick.emit(cpu, vm.percent, vm.used / (1024 ** 3), vm.total / (1024 ** 3), pz_ram, warn_txt)

    def _on_stats_tick(self, cpu, ram_pct, used_gb, total_gb, pz_ram, warn_txt=""):
        self.m_cpu.setText(f"{cpu:.0f}%")
        self.m_ram.setText(f"{used_gb:.1f}G")
        self.wave_chart.push(cpu, ram_pct)
        if pz_ram is not None:
            self.pz_pill.setText(f"  ●  Игра запущена · {pz_ram:.1f} ГБ  ")
            self.pz_pill.setStyleSheet(f"background-color: rgba(52, 211, 153, 35); color: {ACCENT_MINT}; border-radius: 16px; padding: 0 10px;")
        else:
            self.pz_pill.setText("  ●  Игра не запущена  ")
            self.pz_pill.setStyleSheet(f"background-color: {BG_CARD}; color: {TEXT_SUB}; border-radius: 16px; padding: 0 10px;")
        if hasattr(self, "obs_warn_lbl"):
            if warn_txt:
                if self.obs_warn_lbl.text() != warn_txt:
                    self.obs_warn_lbl.setText(warn_txt)
                if not self.obs_warn_lbl.isVisible():
                    self.obs_warn_lbl.show()
            elif self.obs_warn_lbl.isVisible():
                self.obs_warn_lbl.hide()
        self._check_external_options_sync()

    def _check_external_options_sync(self):
        """Автоматически подтягивает изменения из Zomboid/options.ini в открытый лаунчер."""
        if not getattr(self, "_ui_ready", False) or getattr(self, "_auto_apply_busy", False):
            return
        tmr = getattr(self, "_auto_apply_timer", None)
        if tmr is not None and tmr.isActive():
            return
        if not os.path.isfile(OPTIONS_PATH):
            return
        try:
            cur_mtime = os.path.getmtime(OPTIONS_PATH)
        except OSError:
            return
        known_mtime = max(getattr(self, "_last_options_mtime", 0.0), _LAST_WRITTEN_OPTIONS_MTIME)
        if cur_mtime <= known_mtime + 0.5:
            self._last_options_mtime = known_mtime
            return

        self._last_options_mtime = cur_mtime
        before = dict(self.cfg)
        if sync_cfg_from_game_options(self.cfg) and self.cfg != before:
            save_config(self.cfg)
            prev_ready = self._ui_ready
            self._ui_ready = False
            try:
                self.apply_cfg_to_ui(self.cfg)
            finally:
                self._ui_ready = prev_ready
            self.refresh_summary()
            self._toast("Синхронизировано с игрой ✓", 2200)
            self._show_save_popup(
                "Синхронизация с игрой",
                "Настройки из options.ini подтянуты в лаунчер",
                ms=2200,
            )

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() <= 60:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_pos and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None

    def _wrap_tab_scroll(self, widget):
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        sa.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        sa.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollArea > QWidget > QWidget { background: transparent; }"
            "QScrollBar:horizontal { background: transparent; height: 6px; }"
            "QScrollBar::handle:horizontal { background: rgba(255,255,255,45); border-radius: 3px; }"
            "QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }"
        )
        sa.setWidget(widget)
        return sa

    def _capture_scale_baselines(self):
        if getattr(self, "_scale_baselines_captured", False):
            return
        self._scale_baselines_captured = True
        self._base_fonts = []
        for w in self.findChildren(QWidget):
            if isinstance(w, (QLabel, QPushButton, QLineEdit, QPlainTextEdit)):
                f = w.font()
                pt = f.pointSizeF()
                if pt > 0:
                    self._base_fonts.append((w, pt))

    def _apply_responsive_scale(self):
        if not hasattr(self, "rail"):
            return
        self._capture_scale_baselines()
        scale = max(0.72, min(1.06, min(self.width() / 1080.0, self.height() / 680.0)))
        last = getattr(self, "_last_resp_scale", None)
        if last is not None and abs(scale - last) < 0.015:
            self._position_size_grip()
            return
        self._last_resp_scale = scale

        rail_w = max(168, int(round(202 * scale)))
        self.rail.setFixedWidth(rail_w)
        if hasattr(self, "root_lay"):
            m = max(8, int(round(14 * scale)))
            mr = max(10, int(round(20 * scale)))
            self.root_lay.setContentsMargins(m, m, mr, m)
            self.root_lay.setSpacing(max(8, int(round(18 * scale))))
        if hasattr(self, "r_lay"):
            rm = max(6, int(round(14 * scale)))
            rt = max(10, int(round(22 * scale)))
            self.r_lay.setContentsMargins(rm, rt, rm, rm)
            self.r_lay.setSpacing(max(4, int(round(6 * scale))))
            if hasattr(self, "server_banner"):
                self.server_banner.set_scale(scale, rail_w - 2 * rm)

        nav_h = max(32, int(round(40 * scale)))
        nav_pad = max(6, int(round(14 * scale)))
        nav_sp = max(6, int(round(12 * scale)))
        for btn in self.nav_buttons.values():
            btn.setFixedHeight(nav_h)
            bl = btn.layout()
            if bl is not None:
                bl.setContentsMargins(nav_pad, 0, nav_pad, 0)
                bl.setSpacing(nav_sp)

        for w, base_pt in getattr(self, "_base_fonts", []):
            try:
                f = w.font()
                f.setPointSizeF(max(6.8, round(base_pt * scale, 1)))
                w.setFont(f)
            except RuntimeError:
                pass

        if hasattr(self, "mascot_lbl"):
            ms = max(96, int(round(190 * scale)))
            self.mascot_lbl.setFixedSize(ms, ms)
            orig_pix = getattr(self, "_mascot_orig_pix", None)
            if orig_pix is not None and not orig_pix.isNull():
                self.mascot_lbl.setPixmap(orig_pix.scaled(ms, ms, Qt.KeepAspectRatio, Qt.SmoothTransformation))

        sw_scale = min(1.0, self.width() / 1160.0)
        for sw in self.findChildren(MatteSwitch):
            sw.set_scale(sw_scale)
        ctrl_sz = max(24, int(self.height() * 0.052))
        for btn in self.findChildren(GlassCircleControlButton):
            btn.setFixedSize(ctrl_sz, ctrl_sz)

        self.refresh_mod_buttons()
        self._position_size_grip()

    def _position_size_grip(self):
        grip = getattr(self, "_size_grip", None)
        shell = getattr(self, "shell", None)
        if grip is not None and shell is not None:
            grip.move(shell.width() - grip.width() - 4, shell.height() - grip.height() - 4)
            grip.raise_()

    def _apply_adaptive_geometry(self):
        app = QApplication.instance()
        scr = app.primaryScreen() if app else None
        if not scr:
            self.setMinimumSize(800, 540)
            self.resize(1040, 650)
            return
        g = scr.availableGeometry()
        aw, ah = g.width(), g.height()
        min_w = min(800, max(640, aw - 24))
        min_h = min(540, max(460, ah - 24))
        self.setMinimumSize(min_w, min_h)
        self.setMaximumSize(16777215, 16777215)

        aspect = aw / max(1.0, float(ah))
        if aspect >= 2.0:      # Ultrawide 21:9
            w = int(aw * 0.52)
            h = int(ah * 0.78)
        elif aw <= 1440 or ah <= 820:  # Компактные экраны (1366x768 и ноутбуки)
            w = int(aw * 0.90)
            h = int(ah * 0.88)
        elif aspect >= 1.65:   # Стандарт 16:9 (FullHD / QHD)
            w = int(aw * 0.68)
            h = int(ah * 0.78)
        else:                  # 16:10 или 4:3
            w = int(aw * 0.78)
            h = int(ah * 0.78)

        w = min(max(min_w, min(1140, w)), aw - 24)
        h = min(max(min_h, min(740, h)), ah - 24)
        self.resize(w, h)
        x = g.x() + max(8, (aw - self.width()) // 2)
        y = g.y() + max(8, (ah - self.height()) // 2)
        self.move(x, y)
        self._apply_responsive_scale()
        if getattr(self, "path_overlay", None) is not None and self.centralWidget():
            self.path_overlay.setGeometry(self.centralWidget().rect())
            self.path_overlay.raise_()

    def _check_path_guard(self):
        if self.path_overlay is not None:
            return
        issue = check_install_path_issue(force_demo=self._force_path_demo)
        if not issue:
            return
        blur = QGraphicsBlurEffect(self.shell)
        blur.setBlurRadius(14)
        self.shell.setGraphicsEffect(blur)
        self.path_overlay = PathGuardOverlay(self.centralWidget(), issue, on_dismiss=self._dismiss_path_guard)
        self.path_overlay.setGeometry(self.centralWidget().rect())
        self.path_overlay.show()
        self.path_overlay.raise_()

    def _dismiss_path_guard(self):
        self.shell.setGraphicsEffect(None)
        if self.path_overlay is not None:
            self.path_overlay.hide()
            self.path_overlay.deleteLater()
            self.path_overlay = None
        QTimer.singleShot(250, self._maybe_prompt_desktop_shortcut)

    def _maybe_prompt_desktop_shortcut(self):
        if getattr(self, "_shortcut_checked", False) or self._force_path_demo or self.path_overlay is not None:
            return
        self._shortcut_checked = True
        if self.cfg.get("desktop_shortcut_declined", False):
            return
        existing = find_existing_desktop_shortcut(self.cfg)
        if existing:
            if self.cfg.get("desktop_shortcut_path") != existing:
                self.cfg["desktop_shortcut_path"] = existing
                save_config(self.cfg)
            return
        asked = bool(self.cfg.get("desktop_shortcut_asked", False))
        had_saved = bool(self.cfg.get("desktop_shortcut_path", "").strip())
        if asked and not had_saved:
            return
        dlg = DesktopShortcutDialog(self, was_lost=had_saved)
        if dlg.exec() == QDialog.Accepted:
            if dlg.choice == "create":
                ok, res = create_desktop_shortcut()
                self.cfg["desktop_shortcut_asked"] = True
                if ok:
                    self.cfg["desktop_shortcut_path"] = res
                    save_config(self.cfg)
                    self._show_save_popup("Ярлык создан ✓", os.path.basename(res))
                else:
                    save_config(self.cfg)
                    self.show_info("Не удалось создать ярлык", res)
            elif dlg.choice == "decline":
                self.cfg["desktop_shortcut_asked"] = True
                self.cfg["desktop_shortcut_declined"] = True
                self.cfg["desktop_shortcut_path"] = ""
                save_config(self.cfg)
            else:
                self.cfg["desktop_shortcut_asked"] = True
                self.cfg["desktop_shortcut_path"] = ""
                save_config(self.cfg)

    def resizeEvent(self, event):
        super().resizeEvent(event)

        # Жёстко держим соотношение сторон 16:9 при ручном ресайзе
        if not getattr(self, "_aspect_resizing", False):
            w, h = self.width(), self.height()
            old = event.oldSize()
            dw = abs(w - old.width()) if old.isValid() else 1
            dh = abs(h - old.height()) if old.isValid() else 0

            if dw >= dh:
                target_w = max(self.minimumWidth(), w)
                target_h = max(self.minimumHeight(), int(round(target_w * 9.0 / 16.0)))
            else:
                target_h = max(self.minimumHeight(), h)
                target_w = max(self.minimumWidth(), int(round(target_h * 16.0 / 9.0)))

            if abs(w - target_w) > 1 or abs(h - target_h) > 1:
                self._aspect_resizing = True
                try:
                    self.resize(target_w, target_h)
                finally:
                    self._aspect_resizing = False
                return

        self._position_size_grip()
        if getattr(self, "_resize_timer", None) is not None:
            self._resize_timer.start(60)
        if getattr(self, "switches_overlay", None) is not None and self.centralWidget():
            self.switches_overlay.setGeometry(self.centralWidget().rect())
            if self.switches_overlay.isVisible():
                self.switches_overlay.raise_()
        if getattr(self, "path_overlay", None) is not None and self.centralWidget():
            self.path_overlay.setGeometry(self.centralWidget().rect())
            self.path_overlay.raise_()
        if getattr(self, "save_popup", None) is not None and self.save_popup.isVisible():
            self.save_popup.reposition()
            if getattr(self, "switches_overlay", None) is not None and self.switches_overlay.isVisible():
                self.save_popup.raise_()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and getattr(self, "switches_overlay", None) is not None and self.switches_overlay.isVisible():
            self.switches_overlay.close_overlay()
            return
        super().keyPressEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        apply_dark_acrylic_blur(int(self.winId()))
        if not getattr(self, "_centered_once", False):
            self._centered_once = True
            QTimer.singleShot(0, self._apply_responsive_scale)
            QTimer.singleShot(350, self._maybe_prompt_desktop_shortcut)

        if self._fade_anim is not None:
            self._fade_anim.stop()
        self.setWindowOpacity(0.0)
        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setDuration(380)
        self._fade_anim.setStartValue(0.0)
        self._fade_anim.setEndValue(1.0)
        self._fade_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._fade_anim.start()

    def hideEvent(self, event):
        if self._fade_anim is not None:
            self._fade_anim.stop()
        super().hideEvent(event)

    def _setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        ico_path = get_resource_path("app.ico")
        icon = QIcon(ico_path) if ico_path else self.windowIcon()
        self.tray_icon = QSystemTrayIcon(icon, self)
        self.tray_icon.setToolTip(f"HATElove_optimizator v{APP_VERSION}")

        menu = QMenu()
        act_launcher = QAction("Открыть лаунчер AFTERLIGHT", self)
        act_launcher.triggered.connect(self.open_afterlight_launcher)
        act_open = QAction("Открыть HATElove_optimizator", self)
        act_open.triggered.connect(self.open_optimizer_from_launcher)
        act_play = QAction("▶ Войти на AFTERLIGHT", self)
        act_play.triggered.connect(self.launch_afterlight_autoconnect)
        act_pz = QAction("▶ Запустить Project Zomboid", self)
        act_pz.triggered.connect(lambda: (self.save_all(silent=True), webbrowser.open("steam://rungameid/108600")))
        act_upd = QAction("Проверить обновления модов", self)
        act_upd.triggered.connect(lambda: (self._mod_update_prompted.clear(), threading.Thread(target=self._bg_check_mod_releases, daemon=True).start()))
        act_app_upd = QAction("Проверить обновление программы", self)
        act_app_upd.triggered.connect(self.run_check_app_update)
        act_quit = QAction("Выход", self)
        act_quit.triggered.connect(self._quit_from_tray)

        menu.addAction(act_launcher)
        menu.addAction(act_open)
        menu.addSeparator()
        menu.addAction(act_play)
        menu.addAction(act_pz)
        menu.addAction(act_upd)
        menu.addAction(act_app_upd)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray_icon.setContextMenu(menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._restore_from_tray()

    def _restore_from_tray(self):
        if self.cfg.get("launcher_priority", False):
            self.open_afterlight_launcher()
        else:
            self.open_optimizer_from_launcher()

    def _quit_from_tray(self):
        self._force_quit = True
        self.running = False
        self._stop_ipc_server()
        if self.launcher_win is not None:
            self.launcher_win.hide()
        if self.tray_icon:
            self.tray_icon.hide()
        self.close()
        QApplication.instance().quit()

    def closeEvent(self, event):
        if not self._force_quit and self.cfg.get("minimize_to_tray", False) and self.tray_icon and self.tray_icon.isVisible():
            event.ignore()
            self.hide()
            if not self._tray_notified:
                self._tray_notified = True
                self.tray_icon.showMessage(
                    "HATElove_optimizator работает в фоне",
                    "Свёрнуто в трей. Нажмите ПКМ по иконке для выхода или запуска игры.",
                    QSystemTrayIcon.Information,
                    3000,
                )
            return
        self.running = False
        self._stop_ipc_server()
        if self.launcher_win is not None:
            self.launcher_win.hide()
        if self.tray_icon:
            self.tray_icon.hide()
        super().closeEvent(event)
        QApplication.instance().quit()


def _init_windows_taskbar_id():
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("HATElove.Optimizator.App")
    except Exception:
        pass


def _apply_app_icon(app):
    ico_path = get_resource_path("app.ico")
    if ico_path:
        app.setWindowIcon(QIcon(ico_path))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--test-path-guard":
        _init_windows_taskbar_id()
        app = QApplication(sys.argv)
        _apply_app_icon(app)
        app.setFont(QFont("Segoe UI", 10))
        win = LutyOptimizerApp(force_path_demo=True)
        win.show()
        sys.exit(app.exec())
    elif len(sys.argv) > 1 and sys.argv[1] == "--hud-test":
        _init_windows_taskbar_id()
        app = QApplication(sys.argv)
        _apply_app_icon(app)
        hud = ClickThroughHUD(load_config(), demo_seconds=5)
        hud.show()
        sys.exit(app.exec())
    elif len(sys.argv) > 1 and sys.argv[1] == "--tray":
        if not acquire_single_instance_or_activate("TRAY_ONLY"):
            sys.exit(0)
        _init_windows_taskbar_id()
        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)
        _apply_app_icon(app)
        app.setFont(QFont("Segoe UI", 10))
        win = LutyOptimizerApp(start_in_tray=True)
        win.hide()
        sys.exit(app.exec())
    elif len(sys.argv) > 1 and sys.argv[1] == "--launcher":
        if not acquire_single_instance_or_activate("SHOW_LAUNCHER"):
            sys.exit(0)
        _init_windows_taskbar_id()
        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)
        _apply_app_icon(app)
        app.setFont(QFont("Segoe UI", 10))
        win = LutyOptimizerApp()
        if win.path_overlay is not None:
            win.show()
        else:
            win.open_afterlight_launcher()
        sys.exit(app.exec())
    elif len(sys.argv) > 1:
        run_steam_wrapper(sys.argv[1:])
    else:
        if not acquire_single_instance_or_activate("SHOW"):
            sys.exit(0)
        _init_windows_taskbar_id()
        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)
        _apply_app_icon(app)
        app.setFont(QFont("Segoe UI", 10))
        win = LutyOptimizerApp()
        if win.path_overlay is None and win.cfg.get("launcher_priority", False):
            win.open_afterlight_launcher()
        else:
            win.show()
        sys.exit(app.exec())












































