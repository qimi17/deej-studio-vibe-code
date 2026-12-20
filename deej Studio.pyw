"""
deej Studio  —  a clean hardware volume mixer for your Arduino Nano.

Matches your Arduino sketch:
    Knob 1..5  ->  pins A0, A1, A2, A3, A7
    250000 baud (115200 / 9600 also work), one line per reading:  v|v|v|v|v   (each 0..1023)
    Buttons on D2..D12 send B<pin>:1 / B<pin>:0

Runs without a console window (.pyw). Closing the window keeps it in the tray.
"""
import sys, os, json, time, threading, traceback, ctypes
from pathlib import Path

APP_NAME    = "deej Studio"
APP_VERSION = "2.3"
GITHUB_REPO = "qimi17/deej-studio-vibe-code"
APP_ID      = "deej.studio.mixer"
FROZEN      = getattr(sys, "frozen", False)          # True when running as "deej Studio.exe"
APP_DIR     = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent
DATA_DIR    = Path.home() / ".deej_studio"
DATA_DIR.mkdir(exist_ok=True)
CONFIG_PATH = DATA_DIR / "config.json"
LOG_PATH    = DATA_DIR / "log.txt"
ICON_PATH   = APP_DIR / "icon.ico"
IS_WIN      = sys.platform == "win32"

# ── Your hardware (same as the Arduino code) ─────────────────────────────────
PINS         = ["A0", "A1", "A2", "A3", "A7"]
N            = len(PINS)
DEFAULT_BAUD = 9600

# Smoothing: (how much to smooth while the knob is still, ignore changes smaller than N raw steps)
# Any real movement bypasses the smoothing, so turning always feels instant.
FILTERS  = {"low": (0.60, 1.0), "medium": (0.35, 2.0), "high": (0.18, 3.5)}
JUMP_RAW = 40.0     # a change this big (out of 1023) is applied immediately
HOLD_MS  = 600      # press a mixer button this long for its "hold" action
# Left-to-right order of the knobs on the real mixer (by pin): A3, A0, A7, A1, A2
DEFAULT_ORDER = [3, 0, 4, 1, 2]
MIN_SKETCH = 6      # mixer sketch version this app needs for the GIF
EDGE     = 0.03     # the last 3% at each end snaps to exactly 0% / 100%


def log(msg):
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(msg) + "\n")
    except Exception:
        pass


def fatal_box(text):
    log("FATAL: " + text)
    if IS_WIN:
        ctypes.windll.user32.MessageBoxW(0, text, APP_NAME, 0x10)
    else:
        print(text)


# ── Qt ────────────────────────────────────────────────────────────────────────
try:
    from PyQt6.QtCore import (Qt, QTimer, QThread, QObject, pyqtSignal, QRectF, QPointF, QSize,
                              QVariantAnimation, QEasingCurve, QMimeData)
    from PyQt6.QtGui import (QColor, QFont, QFontMetricsF, QIcon, QPainter, QPen, QPixmap,
                             QAction, QCursor, QLinearGradient, QPalette, QDrag, QPainterPath,
                             QKeySequence, QGuiApplication)
    from PyQt6.QtWidgets import (QApplication, QWidget, QDialog, QFrame, QLabel, QPushButton,
                                 QLineEdit, QComboBox, QVBoxLayout, QHBoxLayout, QStackedWidget,
                                 QListWidget, QListWidgetItem, QSystemTrayIcon, QMenu, QMessageBox,
                                 QGraphicsDropShadowEffect, QAbstractButton, QScrollArea,
                                 QButtonGroup, QSizePolicy, QKeySequenceEdit, QFileDialog, QSpinBox)
    from PyQt6.QtNetwork import QLocalServer, QLocalSocket
except ImportError as e:
    fatal_box(f"PyQt6 is not installed ({e}).\n\nDouble-click 'Install deej Studio.bat' first.")
    sys.exit(1)

# ── Optional packages ─────────────────────────────────────────────────────────
MISSING = []
try:
    import serial, serial.tools.list_ports
    SERIAL_OK = True
except ImportError:
    SERIAL_OK = False; MISSING.append("pyserial")

try:
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume, ISimpleAudioVolume
    from comtypes import CLSCTX_ALL
    AUDIO_OK = True
except Exception:
    AUDIO_OK = False; MISSING.append("pycaw")

try:
    import screen_brightness_control as sbc
    BRIGHTNESS_OK = True
except Exception:
    BRIGHTNESS_OK = False

try:
    import psutil
except Exception:
    psutil = None


def com_init():
    """Each thread that talks to Windows audio needs COM switched on."""
    if not IS_WIN: return
    try:
        import comtypes; comtypes.CoInitialize(); return
    except Exception:
        pass
    try: ctypes.windll.ole32.CoInitialize(None)
    except Exception: pass


# ─────────────────────────────────────────────────────────────────────────────
#  Themes (Apple light / dark)
# ─────────────────────────────────────────────────────────────────────────────
THEMES = {
    "light": dict(
        dark=False, bg="#F5F5F7", card="#FFFFFF", text="#1D1D1F", sub="#6E6E73", ter="#AEAEB2",
        sep="#E5E5EA", fill="#F2F2F7", seg="#E9E9EB", seg_on="#FFFFFF", btn2="#E9E9EB",
        btn2_hover="#DEDEE3", border_hover="#C7C7CC", blue="#007AFF", blue_hover="#0066D6",
        green="#34C759", red="#FF3B30", orange="#FF9500", toggle_off="#E9E9EB", scroll="#C7C7CC",
        shadow=20, warn_bg="#FFF4E5", warn_fg="#8A5300", warn_border="#FFD8A8",
        knobs=["#007AFF", "#AF52DE", "#FF2D55", "#FF9500", "#34C759"]),
    "dark": dict(
        dark=True, bg="#1C1C1E", card="#2C2C2E", text="#F5F5F7", sub="#98989D", ter="#636366",
        sep="#3A3A3C", fill="#3A3A3C", seg="#3A3A3C", seg_on="#636366", btn2="#3A3A3C",
        btn2_hover="#48484A", border_hover="#545458", blue="#0A84FF", blue_hover="#409CFF",
        green="#30D158", red="#FF453A", orange="#FF9F0A", toggle_off="#48484A", scroll="#545458",
        shadow=90, warn_bg="#3A2A12", warn_fg="#FFC56B", warn_border="#5C4218",
        knobs=["#0A84FF", "#BF5AF2", "#FF375F", "#FF9F0A", "#30D158"]),
}
C = dict(THEMES["light"])
FONTS    = ["Segoe UI Variable Text", "Segoe UI", "SF Pro Text", "Helvetica Neue", "Arial"]
FONT_CSS = ", ".join(f'"{f}"' for f in FONTS)


def system_is_dark():
    if IS_WIN:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
                return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
        except Exception:
            return False
    try: return QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception: return False


def use_theme(pref):
    name = pref if pref in THEMES else ("dark" if system_is_dark() else "light")
    C.clear(); C.update(THEMES[name]); C["name"] = name


def dark_titlebar(w):
    """Make the Windows title bar match the theme."""
    if not IS_WIN: return
    try:
        val = ctypes.c_int(1 if C["dark"] else 0)
        for attr in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(int(w.winId()), attr, ctypes.byref(val), 4) == 0:
                break
    except Exception:
        pass


# ── Targets ──────────────────────────────────────────────────────────────────
SYSTEM_TARGETS = {
    "master":        ("Master volume",     "Everything from your speakers"),
    "mic":           ("Microphone",        "Your default mic level"),
    "deej.unmapped": ("Everything else",   "Apps not on another knob"),
    "deej.current":  ("Active window",     "Whichever app you're using"),
    "system":        ("System sounds",     "Windows alerts and notifications"),
    "brightness":    ("Screen brightness", "All monitors that support it"),
}

POPULAR_APPS = [
    ("chrome.exe", "Google Chrome"), ("msedge.exe", "Microsoft Edge"), ("firefox.exe", "Firefox"),
    ("brave.exe", "Brave"), ("opera.exe", "Opera"), ("spotify.exe", "Spotify"),
    ("vlc.exe", "VLC"), ("discord.exe", "Discord"), ("ms-teams.exe", "Microsoft Teams"),
    ("teams.exe", "Teams (classic)"), ("zoom.exe", "Zoom"), ("slack.exe", "Slack"),
    ("whatsapp.exe", "WhatsApp"), ("telegram.exe", "Telegram"), ("steam.exe", "Steam"),
    ("obs64.exe", "OBS Studio"), ("musicbee.exe", "MusicBee"), ("foobar2000.exe", "foobar2000"),
]
APP_NAMES = {exe: name for exe, name in POPULAR_APPS}


def target_name(t):
    if t in SYSTEM_TARGETS:
        return SYSTEM_TARGETS[t][0]
    if t.startswith("out:"): return DEVICE_NAMES.get(t[4:], "Output device")
    if t.startswith("in:"): return DEVICE_NAMES.get(t[3:], "Input device")
    return APP_NAMES.get(t.lower(), t)


# ─────────────────────────────────────────────────────────────────────────────
#  Button actions + simulated keys
# ─────────────────────────────────────────────────────────────────────────────
ACTIONS = [
    ("none",        "Do nothing"),
    ("mute_mic",    "Mute / unmute microphone"),
    ("mute_master", "Mute / unmute speakers"),
    ("mute_system", "Mute / unmute system sounds"),
    ("mute_knob",   "Mute / unmute a knob"),
    ("play_pause",  "Play / pause"),
    ("next",        "Next track"),
    ("prev",        "Previous track"),
    ("keys",        "Keyboard shortcut"),
    ("open",        "Open an app or website"),
    ("switch_output", "Switch output (speaker / headphone)"),
]
ACTION_NAMES = dict(ACTIONS)

VK_VOLUME_MUTE, VK_VOLUME_DOWN, VK_VOLUME_UP = 0xAD, 0xAE, 0xAF
VK_NEXT, VK_PREV, VK_PLAY_PAUSE = 0xB0, 0xB1, 0xB3
EXTENDED_VKS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B}


def press_vk(vk, extended=None):
    if not IS_WIN: return
    u = ctypes.windll.user32
    if extended is None: extended = vk in EXTENDED_VKS or 0xA6 <= vk <= 0xB7   # media/volume keys
    sc = u.MapVirtualKeyW(vk, 0) & 0xFF
    flag = 1 if extended else 0
    u.keybd_event(vk, sc, flag, 0)
    u.keybd_event(vk, sc, flag | 2, 0)


def qt_key_to_vk(key):
    K = Qt.Key
    if K.Key_A.value <= key <= K.Key_Z.value: return key
    if K.Key_0.value <= key <= K.Key_9.value: return key
    if K.Key_F1.value <= key <= K.Key_F24.value: return 0x70 + key - K.Key_F1.value
    table = {K.Key_Space: 0x20, K.Key_Return: 0x0D, K.Key_Enter: 0x0D, K.Key_Escape: 0x1B,
             K.Key_Tab: 0x09, K.Key_Backspace: 0x08, K.Key_Delete: 0x2E, K.Key_Insert: 0x2D,
             K.Key_Home: 0x24, K.Key_End: 0x23, K.Key_PageUp: 0x21, K.Key_PageDown: 0x22,
             K.Key_Left: 0x25, K.Key_Up: 0x26, K.Key_Right: 0x27, K.Key_Down: 0x28,
             K.Key_Print: 0x2C, K.Key_Pause: 0x13, K.Key_MediaPlay: VK_PLAY_PAUSE,
             K.Key_MediaTogglePlayPause: VK_PLAY_PAUSE, K.Key_MediaNext: VK_NEXT,
             K.Key_MediaPrevious: VK_PREV, K.Key_VolumeMute: VK_VOLUME_MUTE}
    for k, vk in table.items():
        if k.value == key: return vk
    if IS_WIN and 0x20 <= key < 0x7F:   # punctuation: ask Windows which key makes this character
        r = ctypes.windll.user32.VkKeyScanW(ctypes.c_wchar(chr(key)))
        if r != -1: return r & 0xFF
    return None


def send_shortcut(text):
    """Press a shortcut like 'Ctrl+Shift+M' in whatever app is in front."""
    if not IS_WIN or not text: return False
    seq = QKeySequence.fromString(text, QKeySequence.SequenceFormat.PortableText)
    if seq.isEmpty(): return False
    combo = seq[0]
    mods, key = combo.keyboardModifiers(), combo.key().value
    vk = qt_key_to_vk(key)
    if vk is None: return False
    held = [vk_ for flag, vk_ in ((Qt.KeyboardModifier.ControlModifier, 0x11),
                                  (Qt.KeyboardModifier.ShiftModifier, 0x10),
                                  (Qt.KeyboardModifier.AltModifier, 0x12),
                                  (Qt.KeyboardModifier.MetaModifier, 0x5B)) if mods & flag]
    u = ctypes.windll.user32
    for m in held: u.keybd_event(m, 0, 1 if m == 0x5B else 0, 0)
    press_vk(vk, vk in EXTENDED_VKS)
    for m in reversed(held): u.keybd_event(m, 0, (1 if m == 0x5B else 0) | 2, 0)
    return True


def describe_action(a, channels):
    if not a or a.get("type", "none") == "none": return "Nothing"
    t = a["type"]
    if t == "mute_knob":
        i = a.get("knob", 0)
        return f"Mute {channels[i]['name'] if 0 <= i < len(channels) else 'knob'}"
    if t == "keys": return f"Shortcut {a.get('keys') or '(not set)'}"
    if t == "open":
        tgt = a.get("target", "")
        return f"Open {Path(tgt).name if tgt and not tgt.startswith('http') else tgt or '(not set)'}"
    if t == "switch_output":
        n = len(a.get("outputs", []))
        return f"Switch output ({n} device{'s' if n != 1 else ''})"
    return ACTION_NAMES.get(t, t).replace("Mute / unmute", "Mute")


# ─────────────────────────────────────────────────────────────────────────────
#  Config
# ─────────────────────────────────────────────────────────────────────────────
DEFAULT_CHANNELS = [
    {"name": "Master",  "targets": ["master"]},
    {"name": "Browser", "targets": ["chrome.exe"]},
    {"name": "Music",   "targets": ["spotify.exe"]},
    {"name": "Chat",    "targets": ["discord.exe"]},
    {"name": "Others",  "targets": ["deej.unmapped"]},
]


def load_config():
    cfg = {"port": "auto", "baud": "auto", "cfg_version": 5,
           "out_device": "", "in_device": "", "device_names": {},
           "gif_enabled": False, "gif_path": "", "gif_name": "", "gif_style": "smooth",
           "gif_fit": "fit", "gif_invert": False, "gif_budget": 11000, "invert": False, "smoothing": "medium",
           "theme": "system", "order": list(DEFAULT_ORDER), "popup": "windows", "buttons": {},
           "calibration": [[0, 1023] for _ in range(N)],
           "channels": [dict(c, targets=list(c["targets"])) for c in DEFAULT_CHANNELS],
           "tray_hint_shown": False}
    try:
        if CONFIG_PATH.exists():
            old = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if "channels" in old:
                cfg.update({k: v for k, v in old.items() if k in cfg})
                if old.get("cfg_version", 1) < 3:            # upgrading to the GIF-capable sketch
                    cfg["baud"] = "auto"
                    if old.get("order", list(range(N))) == list(range(N)):
                        cfg["order"] = list(DEFAULT_ORDER)
                    cfg["cfg_version"] = 3
                if cfg.get("cfg_version", 1) < 4:
                    cfg["baud"] = "auto"
                if cfg.get("cfg_version", 1) < 5:            # set the real knob order once: A3, A0, A7, A1, A2
                    cfg["order"] = list(DEFAULT_ORDER)
                    cfg["cfg_version"] = 5
            else:  # migrate from the first version of deej Studio
                if old.get("com_port"): cfg["port"] = old["com_port"]
                cfg["invert"] = bool(old.get("invert_sliders", False))
                cfg["smoothing"] = {"low": "low", "high": "high"}.get(old.get("noise_reduction"), "medium")
                for i, s in enumerate(old.get("sliders", [])[:N]):
                    cfg["channels"][i] = {"name": s.get("label") or f"Knob {i+1}",
                                          "targets": list(s.get("assignments", []))}
    except Exception as e:
        log(f"config load failed: {e}")
    # sanity checks
    chans = cfg["channels"][:N]
    while len(chans) < N: chans.append({"name": f"Knob {len(chans)+1}", "targets": []})
    cfg["channels"] = chans
    if cfg["smoothing"] not in FILTERS: cfg["smoothing"] = "medium"
    if cfg["theme"] not in ("system", "light", "dark"): cfg["theme"] = "system"
    if sorted(cfg["order"]) != list(range(N)): cfg["order"] = list(range(N))
    if cfg["popup"] not in ("off", "windows", "floating"): cfg["popup"] = "windows"
    if not isinstance(cfg["buttons"], dict): cfg["buttons"] = {}
    cal = cfg["calibration"]
    if not (isinstance(cal, list) and len(cal) == N and all(isinstance(c, list) and len(c) == 2 for c in cal)):
        cfg["calibration"] = [[0, 1023] for _ in range(N)]
    return cfg


def save_config(cfg):
    try:
        tmp = CONFIG_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        os.replace(tmp, CONFIG_PATH)
    except Exception as e:
        log(f"config save failed: {e}")


# ── Start with Windows ────────────────────────────────────────────────────────
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def pythonw_exe():
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    return str(w if w.exists() else exe)


def startup_enabled():
    if not IS_WIN: return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, "DeejStudio"); return True
    except Exception:
        return False


def set_startup(on):
    if not IS_WIN: return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, "DeejStudio", 0, winreg.REG_SZ,
                              f'"{sys.executable}" --tray' if FROZEN else
                              f'"{pythonw_exe()}" "{Path(__file__).resolve()}" --tray')
        else:
            try: winreg.DeleteValue(k, "DeejStudio")
            except FileNotFoundError: pass


# ─────────────────────────────────────────────────────────────────────────────
#  Audio (runs on its own thread so the window never waits on Windows audio)
# ─────────────────────────────────────────────────────────────────────────────
class BrightnessWorker(threading.Thread):
    """Monitor brightness is slow (DDC/CI), so it runs on its own thread."""
    def __init__(self):
        super().__init__(daemon=True)
        self._want = None; self._last = None; self._ev = threading.Event()
        self.start()

    def set(self, level):
        self._want = int(round(level * 100)); self._ev.set()

    def run(self):
        com_init()
        while True:
            self._ev.wait(); self._ev.clear()
            v = self._want
            if v is None or v == self._last: continue
            try:
                sbc.set_brightness(v); self._last = v
            except Exception as e:
                log(f"brightness: {e}")
            time.sleep(0.08)


# ── Audio devices (speakers, headsets, mics) ────────────────────────────────
E_RENDER, E_CAPTURE, DEVICE_ACTIVE = 0, 1, 1
DEVICE_NAMES = {}          # device id -> friendly name (filled as devices are seen)


def _enumerator():
    return AudioUtilities.GetDeviceEnumerator()


def _activate(dev, iface):
    raw = dev.Activate(iface._iid_, CLSCTX_ALL, None)
    try: return raw.QueryInterface(iface)
    except Exception: return ctypes.cast(raw, ctypes.POINTER(iface))


def list_devices(flow):
    """[(id, name, is_default)] for active outputs (flow 0) or inputs (flow 1)."""
    if not AUDIO_OK: return []
    out = []
    try:
        en = _enumerator()
        try: default_id = en.GetDefaultAudioEndpoint(flow, 1).GetId()
        except Exception: default_id = None
        coll = en.EnumAudioEndpoints(flow, DEVICE_ACTIVE)
        for i in range(coll.GetCount()):
            d = coll.Item(i); did = d.GetId()
            try: name = AudioUtilities.CreateDevice(d).FriendlyName
            except Exception: name = None
            name = name or f"{'Speaker' if flow == E_RENDER else 'Microphone'} {i + 1}"
            DEVICE_NAMES[did] = name
            out.append((did, name, did == default_id))
    except Exception as e:
        log(f"list devices: {e}")
    return out


# ── Switch the default output device (speaker <-> headphone) ────────────────
# Windows has no public API for this, so we use the well-known (undocumented)
# IPolicyConfig COM interface — the same method SoundVolumeView and others use.
_policy_config = None


def _get_policy_config():
    global _policy_config
    if _policy_config is not None:
        return _policy_config
    from ctypes import HRESULT, POINTER, c_void_p
    from ctypes.wintypes import LPCWSTR, BOOL, DWORD
    from comtypes import IUnknown, GUID, COMMETHOD, CoCreateInstance

    class IPolicyConfig(IUnknown):
        _iid_ = GUID("{f8679f50-850a-41cf-9c72-430f290290c8}")
        _methods_ = (
            COMMETHOD([], HRESULT, "GetMixFormat", (['in'], LPCWSTR, 'id'), (['out'], POINTER(c_void_p), 'f')),
            COMMETHOD([], HRESULT, "GetDeviceFormat", (['in'], LPCWSTR, 'id'), (['in'], BOOL, 'd'), (['out'], POINTER(c_void_p), 'f')),
            COMMETHOD([], HRESULT, "ResetDeviceFormat", (['in'], LPCWSTR, 'id')),
            COMMETHOD([], HRESULT, "SetDeviceFormat", (['in'], LPCWSTR, 'id'), (['in'], c_void_p, 'e'), (['in'], c_void_p, 'm')),
            COMMETHOD([], HRESULT, "GetProcessingPeriod", (['in'], LPCWSTR, 'id'), (['in'], BOOL, 'd'), (['out'], POINTER(c_void_p), 'a'), (['out'], POINTER(c_void_p), 'b')),
            COMMETHOD([], HRESULT, "SetProcessingPeriod", (['in'], LPCWSTR, 'id'), (['in'], c_void_p, 'p')),
            COMMETHOD([], HRESULT, "GetShareMode", (['in'], LPCWSTR, 'id'), (['out'], POINTER(c_void_p), 'm')),
            COMMETHOD([], HRESULT, "SetShareMode", (['in'], LPCWSTR, 'id'), (['in'], c_void_p, 'm')),
            COMMETHOD([], HRESULT, "GetPropertyValue", (['in'], LPCWSTR, 'id'), (['in'], BOOL, 'x'), (['in'], c_void_p, 'k'), (['out'], POINTER(c_void_p), 'v')),
            COMMETHOD([], HRESULT, "SetPropertyValue", (['in'], LPCWSTR, 'id'), (['in'], BOOL, 'x'), (['in'], c_void_p, 'k'), (['in'], c_void_p, 'v')),
            COMMETHOD([], HRESULT, "SetDefaultEndpoint", (['in'], LPCWSTR, 'id'), (['in'], DWORD, 'role')),
            COMMETHOD([], HRESULT, "SetEndpointVisibility", (['in'], LPCWSTR, 'id'), (['in'], BOOL, 'v')),
        )
    CLSID_PolicyConfigClient = GUID("{870af99c-171d-4f9e-af0d-e63df40c2bc9}")
    _policy_config = CoCreateInstance(CLSID_PolicyConfigClient, interface=IPolicyConfig, clsctx=CLSCTX_ALL)
    return _policy_config


def set_default_output(device_id):
    """Make this endpoint the default playback device (console, multimedia, communications)."""
    pc = _get_policy_config()
    for role in (0, 1, 2):
        pc.SetDefaultEndpoint(device_id, role)


def current_default_output():
    if not AUDIO_OK: return None
    try:
        return _enumerator().GetDefaultAudioEndpoint(E_RENDER, 1).GetId()
    except Exception:
        return None


def get_all_sessions():
    """App audio sessions on EVERY output device (pycaw's own only looks at the default one)."""
    try:
        from pycaw.pycaw import IAudioSessionManager2, IAudioSessionControl2
        try: from pycaw.utils import AudioSession
        except ImportError: from pycaw.pycaw import AudioSession
        coll = _enumerator().EnumAudioEndpoints(E_RENDER, DEVICE_ACTIVE)
        sessions = []
        for i in range(coll.GetCount()):
            try:
                mgr = _activate(coll.Item(i), IAudioSessionManager2)
                se = mgr.GetSessionEnumerator()
                for j in range(se.GetCount()):
                    ctl = se.GetSession(j)
                    if ctl is None: continue
                    c2 = ctl.QueryInterface(IAudioSessionControl2)
                    if c2 is not None: sessions.append(AudioSession(c2))
            except Exception as e:
                log(f"sessions on device {i}: {e}")
        return sessions
    except Exception as e:
        log(f"all sessions (falling back to default device): {e}")
        return AudioUtilities.GetAllSessions()


class AudioEngine:
    def __init__(self, prefs=None):
        self._sessions, self._sess_t = [], 0.0
        self._ep = {}
        self.prefs = prefs if prefs is not None else {}   # {"master": device id or "", "mic": ...}
        self._bright = BrightnessWorker() if BRIGHTNESS_OK else None

    def _sess(self, max_age=2.0):
        now = time.monotonic()
        if now - self._sess_t > max_age:
            try: self._sessions = get_all_sessions()
            except Exception: self._sessions = []
            self._sess_t = now
        return self._sessions

    def _device_endpoint(self, dev_id):
        key = ("id", dev_id)
        cached = self._ep.get(key)
        if cached and time.monotonic() - cached[1] < 5.0:
            return cached[0]
        try:
            ep = _activate(_enumerator().GetDevice(dev_id), IAudioEndpointVolume)
            self._ep[key] = (ep, time.monotonic()); return ep
        except Exception:
            self._ep.pop(key, None); return None

    def _endpoint(self, kind):
        """'master' / 'mic' -> the device chosen in Settings, or the Windows default."""
        chosen = self.prefs.get(kind) or ""
        if chosen:
            ep = self._device_endpoint(chosen)
            if ep: return ep            # chosen device unplugged? fall back to the default
        cached = self._ep.get(kind)
        if cached and time.monotonic() - cached[1] < 5.0:
            return cached[0]
        try:
            dev = AudioUtilities.GetSpeakers() if kind == "master" else AudioUtilities.GetMicrophone()
            ep = getattr(dev, "EndpointVolume", None)
            if ep is None:
                ep = _activate(dev, IAudioEndpointVolume)
            self._ep[kind] = (ep, time.monotonic())
            return ep
        except Exception:
            self._ep.pop(kind, None); return None

    def _target_endpoint(self, raw):
        """Endpoint for master/mic or a specific device target (out:<id> / in:<id>), else None."""
        low = raw.lower()
        if low in ("master", "mic"): return self._endpoint(low)
        if low.startswith(("out:", "in:")): return self._device_endpoint(raw.split(":", 1)[1])
        return None

    @staticmethod
    def _vol(s):
        return getattr(s, "SimpleAudioVolume", None) or s._ctl.QueryInterface(ISimpleAudioVolume)

    @staticmethod
    def _foreground_name():
        if not IS_WIN or psutil is None: return None
        try:
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            pid = ctypes.c_ulong()
            ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            return psutil.Process(pid.value).name().lower()
        except Exception:
            return None

    def _sessions_for(self, t, assigned_apps):
        """Audio sessions (apps) that a target like 'spotify.exe' or 'deej.unmapped' points at."""
        if t == "system":
            return [s for s in self._sess() if s.Process is None]
        if t == "deej.current":
            name = self._foreground_name()
            return [s for s in self._sess(max_age=0.5) if name and s.Process and s.Process.name().lower() == name]
        if t == "deej.unmapped":
            return [s for s in self._sess() if s.Process and s.Process.name().lower() not in assigned_apps]
        return [s for s in self._sess() if s.Process and s.Process.name().lower() == t]

    def set_volume(self, targets, level, assigned_apps):
        level = max(0.0, min(1.0, level))
        if "brightness" in targets and self._bright:
            self._bright.set(level)
        if not AUDIO_OK: return
        try:
            for raw in targets:
                raw = raw.strip(); t = raw.lower()
                if t in ("master", "mic") or t.startswith(("out:", "in:")):
                    ep = self._target_endpoint(raw)
                    if ep:
                        try: ep.SetMasterVolumeLevelScalar(level, None)
                        except Exception: self._ep.clear()
                elif t != "brightness":
                    for s in self._sessions_for(t, assigned_apps):
                        try: self._vol(s).SetMasterVolume(level, None)
                        except Exception: pass
        except Exception as e:
            log(f"audio: {e}")

    def set_mute(self, targets, mute, assigned_apps):
        if not AUDIO_OK: return
        try:
            for raw in targets:
                raw = raw.strip(); t = raw.lower()
                if t in ("master", "mic") or t.startswith(("out:", "in:")):
                    ep = self._target_endpoint(raw)
                    if ep:
                        try: ep.SetMute(mute, None)
                        except Exception: pass
                elif t != "brightness":
                    for s in self._sessions_for(t, assigned_apps):
                        try: self._vol(s).SetMute(mute, None)
                        except Exception: pass
        except Exception as e:
            log(f"mute: {e}")

    def endpoint_muted(self, kind):
        ep = self._endpoint(kind)
        try: return bool(ep.GetMute()) if ep else False
        except Exception: return False

    def toggle_endpoint(self, kind):
        ep = self._endpoint(kind)
        if not ep: return None
        try:
            m = not bool(ep.GetMute()); ep.SetMute(m, None); return m
        except Exception:
            return None

    def toggle_system(self):
        sess = [s for s in self._sess(max_age=0) if s.Process is None]
        if not sess: return None
        try:
            m = not bool(self._vol(sess[0]).GetMute())
            for s in sess: self._vol(s).SetMute(m, None)
            return m
        except Exception:
            return None


class AudioBridge(QObject):
    toggled = pyqtSignal(str, object)   # "mic"/"master"/"system", new mute state (or None)


class AudioWorker(threading.Thread):
    """Only the newest level per knob is applied, so changes never pile up.
    Also runs mute toggles, and pokes the Windows volume popup when asked."""
    def __init__(self):
        super().__init__(daemon=True)
        self.bridge = AudioBridge()
        self._pending = {}; self._cmds = []
        self.prefs = {"master": "", "mic": ""}     # chosen devices, edited from the window
        self._lock = threading.Lock(); self._ev = threading.Event()
        self._osd_t = 0.0; self._master_level = None
        self.start()

    def set(self, idx, targets, level, assigned, osd=False):
        with self._lock:
            self._pending[idx] = (list(targets), level, frozenset(assigned), osd)
            if "master" in targets: self._master_level = level
        self._ev.set()

    def command(self, *cmd):
        with self._lock: self._cmds.append(cmd)
        self._ev.set()

    def run(self):
        com_init()
        engine = AudioEngine(self.prefs)
        while True:
            self._ev.wait(); self._ev.clear()
            with self._lock:
                jobs, self._pending = self._pending, {}
                cmds, self._cmds = self._cmds, []
            for cmd in cmds:
                try:
                    if cmd[0] == "toggle":
                        kind = cmd[1]
                        state = engine.toggle_system() if kind == "system" else engine.toggle_endpoint(kind)
                        self.bridge.toggled.emit(kind, state)
                    elif cmd[0] == "mute":
                        engine.set_mute(cmd[1], cmd[2], cmd[3])
                    elif cmd[0] == "set_output":
                        set_default_output(cmd[1])
                except Exception as e:
                    log(f"audio command {cmd[0]}: {e}")
            for targets, level, assigned, osd in jobs.values():
                engine.set_volume(targets, level, assigned)
                if osd and "master" in targets:
                    self._windows_popup(engine, assigned)

    def _windows_popup(self, engine, assigned):
        """Windows only shows its volume popup for volume keys, so tap Up then Down,
        then put our level back. Skipped while muted (Volume Up would unmute)."""
        now = time.monotonic()
        if now - self._osd_t < 0.35 or engine.endpoint_muted("master"): return
        self._osd_t = now
        press_vk(VK_VOLUME_UP); press_vk(VK_VOLUME_DOWN)
        time.sleep(0.06)
        if self._master_level is not None:
            engine.set_volume(["master"], self._master_level, assigned)

def list_running_apps():
    if not AUDIO_OK: return []
    try:
        return sorted({s.Process.name().lower() for s in get_all_sessions() if s.Process})
    except Exception:
        return []


# ─────────────────────────────────────────────────────────────────────────────
#  Serial (auto-detects the Nano, reconnects by itself)
# ─────────────────────────────────────────────────────────────────────────────
KNOWN_VIDS = {0x1A86, 0x2341, 0x2A03, 0x0403, 0x10C4}  # CH340, Arduino, FTDI, CP210x


def list_ports():
    if not SERIAL_OK: return []
    try: return list(serial.tools.list_ports.comports())
    except Exception: return []


def find_mixer_port():
    ports = list_ports()
    for p in ports:
        if p.vid in KNOWN_VIDS: return p.device
    for p in ports:
        d = (p.description or "").lower()
        if any(k in d for k in ("ch340", "arduino", "usb-serial", "usb serial", "cp210")):
            return p.device
    return None


FRAME_HEADER = b"\xA5\x5A"


class GifPlayer:
    """Holds a converted GIF and picks the right frame for 'now', so it plays at the real
    speed even if the serial link can't send every frame."""
    def __init__(self, frames, durations):
        # each frame goes out as: A5 5A + 1024 bytes + checksum (sum of the bytes, low 8 bits)
        self.frames = [FRAME_HEADER + f + bytes([sum(f) & 0xFF]) for f in frames]
        self.durations = durations
        self.total = max(1, sum(durations)); self.t0 = time.monotonic()

    def current(self):
        if len(self.frames) == 1: return 0, self.frames[0]
        t = ((time.monotonic() - self.t0) * 1000) % self.total
        acc = 0
        for i, d in enumerate(self.durations):
            acc += d
            if t < acc: return i, self.frames[i]
        return 0, self.frames[0]


BAUDS = [250000, 115200, 9600]  # tried in this order when Speed is Automatic


class SerialReader(QThread):
    """Reads the mixer and keeps only the latest (filtered) raw reading per knob.
    The window picks it up ~60 times a second, so nothing ever queues up.
    Also sends settings to the mixer and streams sleep-GIF frames when it asks."""
    status = pyqtSignal(str, str)   # state, detail
    button = pyqtSignal(int, bool)  # pin, pressed
    ready = pyqtSignal(int)         # mixer is talking at this baud -> send it our settings
    firmware = pyqtSignal(str)      # the mixer answered "V3" -> which sketch it runs
    stored = pyqtSignal(int)        # "Q12": the mixer has a 12-frame GIF in its own memory

    def __init__(self):
        super().__init__()
        self._port, self._baud = "auto", "auto"
        self._alpha, self._dead = FILTERS["medium"]
        self._stop = False; self._restart = False
        self._out = []; self._olock = threading.Lock()
        self.gif = None            # GifPlayer while the sleep animation is on
        self.raw = [None] * N      # filtered raw value 0..1023 per knob
        self.seq = 0               # bumps every time something changes
        self.baud_in_use = None
        self.sent_times = []       # when GIF frames went out (for the fps readout)
        self.bad_frames = 0        # frames the mixer reported as damaged
        self.last_request = 0.0    # when the mixer last asked for a frame

    def configure(self, port, baud, smoothing):
        self._port = port or "auto"
        self._baud = "auto" if baud in (None, "auto") else int(baud)
        self._alpha, self._dead = FILTERS.get(smoothing, FILTERS["medium"])
        self._restart = True

    def send(self, text):
        with self._olock: self._out.append(text.encode("ascii", "ignore") + b"\n")

    def stop(self):
        self._stop = True; self.wait(2500)

    def run(self):
        if not SERIAL_OK:
            self.status.emit("error", "pyserial is not installed"); return
        while not self._stop:
            self._restart = False
            port = find_mixer_port() if self._port == "auto" else self._port
            if not port:
                self.status.emit("searching", ""); self._sleep(1.5); continue
            try:
                bauds = list(BAUDS) if self._baud == "auto" else [self._baud]
                talked = False
                for b in bauds:
                    if self._stop or self._restart: break
                    if self._session(port, b, quiet_limit=4.0):
                        talked = True; break
                if not talked and not (self._stop or self._restart):
                    self.status.emit("silent", port); self._sleep(1.0)
            except Exception as e:
                msg = str(e)
                if "PermissionError" in msg or "Access is denied" in msg or "busy" in msg.lower():
                    self.status.emit("busy", port)
                elif self._port == "auto" or "FileNotFound" in msg or "could not open" in msg:
                    self.status.emit("searching", port)
                else:
                    self.status.emit("error", msg)
                self._sleep(2)

    def _session(self, port, baud, quiet_limit):
        """Talk to the mixer at one speed. Returns False if it stayed silent (wrong speed)."""
        ser = serial.Serial(port, baud, timeout=0.02)
        try:
            ser.reset_input_buffer()
            self.status.emit("connecting", port)
            with self._olock: self._out = []
            y = [None] * N
            buf = b""; talked = False; opened = time.monotonic()
            want_frame = False; retry = False; last_frame = (-1, 0.0)
            while not self._stop and not self._restart:
                # 1) send anything queued (settings for the mixer)
                if talked:
                    with self._olock: out, self._out = self._out, []
                    for o in out: ser.write(o)
                # 2) the mixer asked for the next GIF frame
                if want_frame:
                    g = self.gif
                    if g is None:
                        want_frame = False
                    else:
                        idx, data = g.current(); now = time.monotonic()
                        if idx != last_frame[0] or now - last_frame[1] > 0.8 or retry:
                            ser.write(data); ser.flush()
                            last_frame = (idx, now); want_frame = False; retry = False
                            self.sent_times = [t for t in self.sent_times if now - t < 2.0] + [now]
                # 3) read
                chunk = ser.read(ser.in_waiting or 1)
                if not chunk:
                    if not talked and time.monotonic() - opened > quiet_limit: return False
                    continue
                buf += chunk
                if b"\n" not in buf:
                    if len(buf) > 512: buf = b""
                    continue
                *lines, buf = buf.split(b"\n")
                knob_line = None
                for l in lines:
                    t = l.decode("ascii", errors="ignore").strip()
                    if t == "N":
                        want_frame = True                # mixer is asleep and wants a frame
                        self.last_request = time.monotonic()
                    elif t == "E":
                        self.bad_frames += 1; retry = True   # damaged frame: resend straight away
                    elif len(t) >= 2 and t[0] == "V" and t[1:].isdigit():
                        self.firmware.emit(t[1:])
                    elif len(t) >= 2 and t[0] == "Q" and t[1:].isdigit():
                        self.stored.emit(int(t[1:]))
                    elif t.startswith("B") and ":" in t:  # buttons: every event counts
                        try:
                            pin, st = t[1:].split(":", 1)
                            self.button.emit(int(pin), st.strip() == "1")
                        except ValueError:
                            pass
                    elif "|" in t:
                        knob_line = t                     # knobs: only the newest reading matters
                if knob_line is None: continue
                parts = knob_line.split("|")
                if len(parts) < 2: continue
                try: nums = [int(p) for p in parts[:N]]
                except ValueError: continue
                if not talked:
                    talked = True; self.baud_in_use = baud
                    self.status.emit("connected", port); self.ready.emit(baud)
                changed = False
                for i, n in enumerate(nums):
                    n = float(max(0, min(1023, n)))
                    if y[i] is None:
                        y[i] = n
                    else:
                        d = n - y[i]
                        a = min(1.0, self._alpha + abs(d) / JUMP_RAW)   # moving = fast, still = smooth
                        y[i] = n if abs(d) < 0.6 else y[i] + d * a
                    out_v = self.raw[i]
                    if out_v is None or abs(y[i] - out_v) >= self._dead or n in (0.0, 1023.0) and y[i] != out_v:
                        self.raw[i] = y[i]; changed = True
                if changed: self.seq += 1
            return True
        finally:
            try: ser.close()
            except Exception: pass

    def _sleep(self, s):
        end = time.monotonic() + s
        while time.monotonic() < end and not self._stop and not self._restart:
            time.sleep(0.1)


# ─────────────────────────────────────────────────────────────────────────────
#  Small UI building blocks
# ─────────────────────────────────────────────────────────────────────────────
def font(px, weight=QFont.Weight.Normal):
    f = QFont(); f.setFamilies(FONTS); f.setPixelSize(px); f.setWeight(weight); return f


def label(text, px=14, color=None, weight=400, wrap=False):
    l = QLabel(text)
    l.setStyleSheet(f"color:{color or C['text']};font-size:{px}px;font-weight:{weight};background:transparent;")
    l.setWordWrap(wrap); return l


def button(text, kind="secondary"):
    b = QPushButton(text); b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
    if kind == "primary":
        css = (f"QPushButton{{background:{C['blue']};color:white;border:none;border-radius:8px;padding:7px 20px;"
               f"font-size:13px;font-weight:600;}} QPushButton:hover{{background:{C['blue_hover']};}}")
    elif kind == "link":
        css = (f"QPushButton{{background:transparent;color:{C['blue']};border:none;padding:4px 6px;"
               f"font-size:13px;font-weight:500;}} QPushButton:hover{{text-decoration:underline;}}")
    else:
        css = (f"QPushButton{{background:{C['btn2']};color:{C['text']};border:none;border-radius:8px;"
               f"padding:7px 16px;font-size:13px;font-weight:500;}} QPushButton:hover{{background:{C['btn2_hover']};}}"
               f"QPushButton:disabled{{color:{C['ter']};}}")
    b.setStyleSheet(css); return b


def section_title(text):
    l = label(text.upper(), 11, C["sub"], 600)
    l.setStyleSheet(l.styleSheet() + "letter-spacing:0.6px;padding-left:4px;")
    return l


def hline():
    f = QFrame(); f.setFixedHeight(1); f.setStyleSheet(f"background:{C['sep']};border:none;"); return f


class Card(QFrame):
    def __init__(self, radius=12):
        super().__init__()
        self.setObjectName("card")
        self.setStyleSheet(f"QFrame#card{{background:{C['card']};border-radius:{radius}px;border:1px solid {C['sep']};}}")


def blend(a, b, t):
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t))


class Toggle(QAbstractButton):
    """iOS-style switch."""
    def __init__(self, checked=False):
        super().__init__()
        self.setCheckable(True); self.setChecked(checked)
        self.setFixedSize(46, 28); self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._pos = 1.0 if checked else 0.0
        self._anim = QVariantAnimation(self); self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._moved)
        self.toggled.connect(self._animate)

    def _moved(self, v): self._pos = float(v); self.update()

    def _animate(self, on):
        self._anim.stop(); self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0); self._anim.start()

    def sizeHint(self): return QSize(46, 28)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        track = blend(QColor(C["toggle_off"]), QColor(C["green"]), self._pos)
        if not self.isEnabled(): track.setAlpha(110)
        p.setBrush(track); p.drawRoundedRect(QRectF(0, 0, 46, 28), 14, 14)
        x = 2 + self._pos * 18
        p.setBrush(QColor(0, 0, 0, 40)); p.drawEllipse(QRectF(x, 3, 24, 24))
        p.setBrush(QColor("white")); p.drawEllipse(QRectF(x, 2, 24, 24))
        p.end()


class Segmented(QFrame):
    """macOS-style segmented control."""
    changed = pyqtSignal(int)

    def __init__(self, labels, index=0):
        super().__init__()
        self.setObjectName("seg")
        self.setStyleSheet(f"QFrame#seg{{background:{C['seg']};border-radius:9px;}}")
        lay = QHBoxLayout(self); lay.setContentsMargins(2, 2, 2, 2); lay.setSpacing(2)
        self._g = QButtonGroup(self); self._g.setExclusive(True)
        for i, t in enumerate(labels):
            b = QPushButton(t); b.setCheckable(True); b.setMinimumHeight(28)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.setStyleSheet(
                f"QPushButton{{background:transparent;border:none;border-radius:7px;padding:3px 12px;"
                f"font-size:13px;color:{C['text']};}}"
                f"QPushButton:checked{{background:{C['seg_on']};font-weight:600;}}")
            self._g.addButton(b, i); lay.addWidget(b)
        self._g.button(index).setChecked(True)
        self._g.idClicked.connect(self.changed.emit)

    def index(self): return self._g.checkedId()

    def set_index(self, i): self._g.button(i).setChecked(True)


class KnobRing(QWidget):
    """Apple-Watch-style ring that shows how far a knob is turned."""
    SIZE = 132

    def __init__(self, idx):
        super().__init__()
        self.idx = idx; self._v = 0.0; self._t = 0.0; self.live = False; self.muted = False
        self.setFixedSize(self.SIZE, self.SIZE)
        t = QTimer(self); t.timeout.connect(self._tick); t.start(16)

    def set_value(self, v): self._t = max(0.0, min(1.0, v))

    def set_live(self, live): self.live = live; self.update()

    def _tick(self):
        d = self._t - self._v
        if abs(d) > 0.002: self._v += d * 0.55; self.update()   # quick catch-up, still smooth
        elif d: self._v = self._t; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self.SIZE; r = QRectF(11, 11, s - 22, s - 22)
        pen = QPen(QColor(C["fill"]), 11); pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen); p.drawArc(r, 225 * 16, -270 * 16)
        if self._v > 0.003:
            pen.setColor(QColor(C["knobs"][self.idx % 5] if self.live and not self.muted else C["ter"])); p.setPen(pen)
            p.drawArc(r, 225 * 16, int(-270 * 16 * self._v))
        num = str(int(round(self._t * 100)))   # number always shows the real value
        f1 = font(32, QFont.Weight.DemiBold); f2 = font(14, QFont.Weight.Medium)
        w1 = QFontMetricsF(f1).horizontalAdvance(num); w2 = QFontMetricsF(f2).horizontalAdvance("%")
        x0 = (s - w1 - w2 - 1) / 2; base = s / 2 + 11
        p.setPen(QColor(C["text"] if self.live else C["ter"])); p.setFont(f1); p.drawText(QPointF(x0, base), num)
        p.setPen(QColor(C["sub"] if self.live else C["ter"])); p.setFont(f2); p.drawText(QPointF(x0 + w1 + 1, base), "%")
        if self.muted:
            p.setPen(QColor(C["red"])); p.setFont(font(10, QFont.Weight.Bold))
            p.drawText(QRectF(0, base + 6, s, 16), Qt.AlignmentFlag.AlignHCenter, "MUTED")
        p.end()


class MiniBar(QWidget):
    """Thin live bar used on the calibration screen."""
    def __init__(self, idx):
        super().__init__(); self.idx = idx; self.v = 0.0; self.setFixedSize(70, 6)

    def set_value(self, v): self.v = max(0.0, min(1.0, v)); self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(C["fill"])); p.drawRoundedRect(QRectF(0, 0, 70, 6), 3, 3)
        p.setBrush(QColor(C["knobs"][self.idx % 5])); p.drawRoundedRect(QRectF(0, 0, max(6, 70 * self.v), 6), 3, 3)
        p.end()


class Sheet(QDialog):
    def __init__(self, parent, title, w, h):
        super().__init__(parent)
        self.setWindowTitle(title); self.setFixedSize(w, h)
        self.setStyleSheet(f"QDialog{{background:{C['bg']};}}")

    def showEvent(self, e):
        super().showEvent(e); dark_titlebar(self)


# ─────────────────────────────────────────────────────────────────────────────
#  Knob card (click to edit, drag to rearrange)
# ─────────────────────────────────────────────────────────────────────────────
MIME = "application/x-deej-knob"


class KnobCard(QFrame):
    clicked = pyqtSignal(int)
    dropped = pyqtSignal(int, int)   # moved knob, onto knob

    def __init__(self, idx, ch):
        super().__init__()
        self.idx = idx; self._press = None; self._dragged = False
        self.setObjectName("knob"); self.setAcceptDrops(True)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._style(False)
        fx = QGraphicsDropShadowEffect(self); fx.setBlurRadius(30); fx.setOffset(0, 6)
        fx.setColor(QColor(0, 0, 0, C["shadow"])); self.setGraphicsEffect(fx)
        self.setMinimumWidth(170)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        v = QVBoxLayout(self); v.setContentsMargins(16, 14, 16, 14); v.setSpacing(6)
        top = QHBoxLayout()
        pin = QLabel(PINS[idx])
        pin.setStyleSheet(f"background:{C['fill']};color:{C['sub']};border-radius:6px;padding:2px 8px;"
                          f"font-size:11px;font-weight:700;font-family:Consolas,Menlo,monospace;")
        pin.setToolTip(f"Arduino pin {PINS[idx]}")
        top.addWidget(pin); top.addStretch()
        grip = label("⠿", 14, C["ter"]); grip.setToolTip("Drag to move")
        self.num_lbl = label(f"Knob {idx + 1}", 11, C["ter"], 500)
        top.addWidget(self.num_lbl); top.addSpacing(4); top.addWidget(grip)
        v.addLayout(top)

        self.ring = KnobRing(idx)
        rr = QHBoxLayout(); rr.addStretch(); rr.addWidget(self.ring); rr.addStretch()
        v.addLayout(rr)

        self.name = label("", 16, C["text"], 600); self.name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.name)
        self.targets = label("", 12, C["sub"], 400, wrap=True)
        self.targets.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.targets.setFixedHeight(34)
        v.addWidget(self.targets)

        eb = button("Edit", "link"); eb.clicked.connect(lambda: self.clicked.emit(self.idx))
        er = QHBoxLayout(); er.addStretch(); er.addWidget(eb); er.addStretch()
        v.addLayout(er)
        self.refresh(ch)

    def set_position(self, n): self.num_lbl.setText(f"Knob {n}")

    def _style(self, highlight):
        if highlight:
            c = QColor(C["blue"])
            bg, border = f"rgba({c.red()},{c.green()},{c.blue()},0.10)", C["blue"]
        else:
            bg, border = C["card"], C["sep"]
        self.setStyleSheet(f"QFrame#knob{{background:{bg};border-radius:18px;border:1px solid {border};}}"
                           + ("" if highlight else f"QFrame#knob:hover{{border:1px solid {C['border_hover']};}}"))

    def refresh(self, ch):
        self.name.setText(ch.get("name") or f"Knob {self.idx + 1}")
        t = ch.get("targets", [])
        if t:
            self.targets.setText(", ".join(target_name(x) for x in t))
            self.targets.setStyleSheet(f"color:{C['sub']};font-size:12px;background:transparent;")
        else:
            self.targets.setText("Not assigned")
            self.targets.setStyleSheet(f"color:{C['ter']};font-size:12px;font-style:italic;background:transparent;")

    # --- click vs drag
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press = e.position().toPoint(); self._dragged = False
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if (self._press is not None and e.buttons() & Qt.MouseButton.LeftButton and
                (e.position().toPoint() - self._press).manhattanLength() > QApplication.startDragDistance()):
            self._dragged = True
            drag = QDrag(self); mime = QMimeData(); mime.setData(MIME, str(self.idx).encode())
            drag.setMimeData(mime)
            pm = self.grab(); dpr = pm.devicePixelRatio()
            faded = QPixmap(pm.size()); faded.setDevicePixelRatio(dpr); faded.fill(Qt.GlobalColor.transparent)
            p = QPainter(faded); p.setOpacity(0.85); p.drawPixmap(0, 0, pm); p.end()
            drag.setPixmap(faded); drag.setHotSpot(self._press)
            self._press = None
            drag.exec(Qt.DropAction.MoveAction)
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self._press is not None and not self._dragged:
            self.clicked.emit(self.idx)
        self._press = None
        super().mouseReleaseEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(MIME) and int(bytes(e.mimeData().data(MIME)).decode()) != self.idx:
            e.acceptProposedAction(); self._style(True)

    def dragLeaveEvent(self, e):
        self._style(False)

    def dropEvent(self, e):
        self._style(False)
        src = int(bytes(e.mimeData().data(MIME)).decode())
        e.acceptProposedAction()
        QTimer.singleShot(0, lambda: self.dropped.emit(src, self.idx))


# ─────────────────────────────────────────────────────────────────────────────
#  Edit a knob
# ─────────────────────────────────────────────────────────────────────────────
class KnobEditor(Sheet):
    def __init__(self, idx, ch, parent=None, number=None):
        number = number or idx + 1
        super().__init__(parent, f"Knob {number}", 480, 690)
        self.idx = idx
        self.targets = list(ch.get("targets", []))
        self.running = list_running_apps()

        root = QVBoxLayout(self); root.setContentsMargins(24, 22, 24, 20); root.setSpacing(8)
        hdr = QHBoxLayout()
        dot = QLabel(); dot.setFixedSize(14, 14)
        dot.setStyleSheet(f"background:{C['knobs'][idx % 5]};border-radius:7px;")
        hdr.addWidget(dot); hdr.addSpacing(4)
        hdr.addWidget(label(f"Knob {number}", 22, C["text"], 700)); hdr.addStretch()
        root.addLayout(hdr)
        root.addWidget(label(f"Connected to pin {PINS[idx]} on your Arduino.", 13, C["sub"]))
        root.addSpacing(10)

        root.addWidget(section_title("Name"))
        self.name_edit = QLineEdit(ch.get("name", "")); self.name_edit.setPlaceholderText("e.g. Music")
        root.addWidget(self.name_edit); root.addSpacing(8)

        root.addWidget(section_title("This knob controls"))
        self.ctrl_card = Card()
        self.ctrl_lay = QVBoxLayout(self.ctrl_card); self.ctrl_lay.setContentsMargins(0, 2, 0, 2)
        self.ctrl_lay.setSpacing(0)
        sc = QScrollArea(); sc.setWidget(self.ctrl_card); sc.setWidgetResizable(True)
        sc.setFixedHeight(150); sc.setStyleSheet("QScrollArea{border:none;background:transparent;}")
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        root.addWidget(sc); root.addSpacing(8)

        root.addWidget(section_title("Add"))
        self.seg = Segmented(["Playing now", "Popular", "System", "Devices", "Other"])
        root.addWidget(self.seg)
        self.stack = QStackedWidget()
        self.lists = []
        self.outs, self.ins = list_devices(E_RENDER), list_devices(E_CAPTURE)
        for _ in range(4):
            c = Card(); cl = QVBoxLayout(c); cl.setContentsMargins(4, 4, 4, 4)
            lw = QListWidget(); lw.itemClicked.connect(self._list_clicked)
            lw.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
            cl.addWidget(lw); self.lists.append(lw); self.stack.addWidget(c)
        other = QWidget(); ol = QVBoxLayout(other); ol.setContentsMargins(0, 6, 0, 0); ol.setSpacing(8)
        row = QHBoxLayout()
        self.custom = QLineEdit(); self.custom.setPlaceholderText("App file name, e.g. valorant.exe")
        self.custom.returnPressed.connect(self._add_custom)
        ab = button("Add", "primary"); ab.clicked.connect(self._add_custom)
        row.addWidget(self.custom, 1); row.addWidget(ab); ol.addLayout(row)
        ol.addWidget(label("Tip: open Task Manager → Details to see an app's .exe name.", 12, C["sub"], wrap=True))
        ol.addStretch()
        self.stack.addWidget(other)
        self.stack.setFixedHeight(200)
        self.seg.changed.connect(self._page)
        root.addWidget(self.stack)

        root.addStretch()
        br = QHBoxLayout(); br.addStretch()
        cancel = button("Cancel"); cancel.clicked.connect(self.reject)
        done = button("Done", "primary"); done.clicked.connect(self.accept); done.setDefault(True)
        br.addWidget(cancel); br.addWidget(done)
        root.addLayout(br)

        self._rebuild()
        if not self.running:
            self.seg.set_index(1); self._page(1)

    def _rebuild(self):
        while self.ctrl_lay.count():
            it = self.ctrl_lay.takeAt(0)
            if it.widget(): it.widget().hide(); it.widget().deleteLater()
        if not self.targets:
            e = label("Nothing yet — pick something below.", 13, C["ter"])
            e.setContentsMargins(16, 14, 16, 14); self.ctrl_lay.addWidget(e)
        for i, t in enumerate(self.targets):
            if i: self.ctrl_lay.addWidget(hline())
            r = QWidget(); h = QHBoxLayout(r); h.setContentsMargins(12, 8, 14, 8); h.setSpacing(10)
            rm = QPushButton("−"); rm.setFixedSize(22, 22); rm.setToolTip("Remove")
            rm.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            rm.setStyleSheet(f"QPushButton{{background:{C['red']};color:white;border:none;border-radius:11px;"
                             f"font-size:16px;font-weight:700;padding-bottom:2px;}}")
            rm.clicked.connect(lambda _, x=t: self._toggle(x))
            h.addWidget(rm)
            h.addWidget(label(target_name(t), 14, C["text"], 500))
            h.addStretch()
            kind = ("System" if t in SYSTEM_TARGETS else "Output device" if t.startswith("out:")
                    else "Input device" if t.startswith("in:") else t)
            h.addWidget(label(kind, 12, C["sub"]))
            self.ctrl_lay.addWidget(r)
        self.ctrl_lay.addStretch()
        self._fill_lists()

    def _fill_lists(self):
        sources = [
            [(n, APP_NAMES.get(n, n)) for n in self.running],
            [(e, n) for e, n in POPULAR_APPS],
            [(k, f"{v[0]}  —  {v[1]}") for k, v in SYSTEM_TARGETS.items()],
            [(f"out:{d}", f"{n}  —  speaker / headset") for d, n, _ in self.outs] +
            [(f"in:{d}", f"{n}  —  microphone") for d, n, _ in self.ins],
        ]
        for lw, items in zip(self.lists, sources):
            lw.clear()
            if not items:
                it = QListWidgetItem("No apps are playing sound right now." if lw is self.lists[0]
                                     else "No audio devices found.")
                it.setFlags(Qt.ItemFlag.NoItemFlags); it.setForeground(QColor(C["ter"])); lw.addItem(it)
                continue
            for key, text in items:
                if key == "brightness" and not BRIGHTNESS_OK:
                    text += "  (needs screen-brightness-control)"
                on = key in self.targets
                it = QListWidgetItem(("✓  " if on else "＋  ") + text)
                it.setData(Qt.ItemDataRole.UserRole, key)
                it.setForeground(QColor(C["blue"] if on else C["text"]))
                lw.addItem(it)

    def _page(self, i):
        self.stack.setCurrentIndex(i)
        if i == 0:
            self.running = list_running_apps(); self._fill_lists()

    def _list_clicked(self, it):
        key = it.data(Qt.ItemDataRole.UserRole)
        if key: self._toggle(key)

    def _toggle(self, key):
        if key in self.targets: self.targets.remove(key)
        else: self.targets.append(key)
        self._rebuild()

    def _add_custom(self):
        v = self.custom.text().strip().lower()
        if not v: return
        if "." not in v: v += ".exe"
        if v not in self.targets: self.targets.append(v)
        self.custom.clear(); self._rebuild()

    def result_channel(self):
        return {"name": self.name_edit.text().strip() or f"Knob {self.idx + 1}", "targets": self.targets}


# ─────────────────────────────────────────────────────────────────────────────
#  Little icons (drawn, so they look the same everywhere)
# ─────────────────────────────────────────────────────────────────────────────
def draw_icon(p, kind, r, color, level=1.0, muted=False):
    """kind: speaker, mic, sun, play, next, prev, key, open, dot"""
    p.save(); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = QColor(color)
    pen = QPen(c, max(2.0, r.width() / 14)); pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    x, y, w, h = r.x(), r.y(), r.width(), r.height()
    cx, cy = x + w / 2, y + h / 2
    if kind == "speaker":
        path = QPainterPath()
        path.moveTo(x + w * .08, cy - h * .14); path.lineTo(x + w * .26, cy - h * .14)
        path.lineTo(x + w * .48, cy - h * .34); path.lineTo(x + w * .48, cy + h * .34)
        path.lineTo(x + w * .26, cy + h * .14); path.lineTo(x + w * .08, cy + h * .14); path.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(c); p.drawPath(path)
        p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
        if muted:
            p.drawLine(QPointF(x + w * .62, cy - h * .14), QPointF(x + w * .9, cy + h * .14))
            p.drawLine(QPointF(x + w * .62, cy + h * .14), QPointF(x + w * .9, cy - h * .14))
        else:
            waves = 0 if level <= 0 else 1 if level < .34 else 2 if level < .67 else 3
            for i in range(waves):
                rr = w * (.16 + .14 * i)
                p.drawArc(QRectF(x + w * .48 - rr, cy - rr, rr * 2, rr * 2), -45 * 16, 90 * 16)
    elif kind == "mic":
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(c)
        p.drawRoundedRect(QRectF(cx - w * .13, y + h * .08, w * .26, h * .46), w * .13, w * .13)
        p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(cx - w * .26, y + h * .2, w * .52, h * .48), 180 * 16, 180 * 16)
        p.drawLine(QPointF(cx, y + h * .68), QPointF(cx, y + h * .86))
        p.drawLine(QPointF(cx - w * .14, y + h * .88), QPointF(cx + w * .14, y + h * .88))
        if muted:
            p.setPen(QPen(QColor(C["red"]), pen.widthF() * 1.1, cap=Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(x + w * .18, y + h * .12), QPointF(x + w * .82, y + h * .88))
    elif kind == "sun":
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(c); p.drawEllipse(QPointF(cx, cy), w * .17, w * .17)
        p.setPen(pen)
        import math
        for i in range(8):
            a = i * math.pi / 4
            p.drawLine(QPointF(cx + math.cos(a) * w * .29, cy + math.sin(a) * w * .29),
                       QPointF(cx + math.cos(a) * w * .42, cy + math.sin(a) * w * .42))
    elif kind in ("play", "next", "prev"):
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(c)
        def tri(x0, flip=False):
            path = QPainterPath()
            if flip:
                path.moveTo(x0 + w * .3, cy - h * .28); path.lineTo(x0, cy); path.lineTo(x0 + w * .3, cy + h * .28)
            else:
                path.moveTo(x0, cy - h * .28); path.lineTo(x0 + w * .3, cy); path.lineTo(x0, cy + h * .28)
            path.closeSubpath(); p.drawPath(path)
        if kind == "play":
            tri(x + w * .14)
            p.drawRoundedRect(QRectF(x + w * .56, cy - h * .26, w * .1, h * .52), 2, 2)
            p.drawRoundedRect(QRectF(x + w * .74, cy - h * .26, w * .1, h * .52), 2, 2)
        elif kind == "next":
            tri(x + w * .14); tri(x + w * .44); p.drawRect(QRectF(x + w * .76, cy - h * .26, w * .08, h * .52))
        else:
            p.drawRect(QRectF(x + w * .16, cy - h * .26, w * .08, h * .52)); tri(x + w * .26, True); tri(x + w * .56, True)
    elif kind == "key":
        p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(x + w * .08, y + h * .24, w * .84, h * .52), w * .1, w * .1)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(c)
        for i in range(4):
            p.drawRect(QRectF(x + w * (.2 + i * .17), y + h * .36, w * .08, h * .08))
        p.drawRect(QRectF(x + w * .28, y + h * .56, w * .44, h * .08))
    elif kind == "open":
        p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(x + w * .14, y + h * .26, w * .6, h * .6), w * .1, w * .1)
        p.drawLine(QPointF(x + w * .46, y + h * .54), QPointF(x + w * .86, y + h * .14))
        p.drawLine(QPointF(x + w * .6, y + h * .14), QPointF(x + w * .86, y + h * .14))
        p.drawLine(QPointF(x + w * .86, y + h * .14), QPointF(x + w * .86, y + h * .4))
    else:
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(c); p.drawEllipse(QPointF(cx, cy), w * .22, w * .22)
    p.restore()


def icon_for_targets(targets):
    t = set(targets)
    if t == {"brightness"}: return "sun"
    if t and all(x == "mic" or x.startswith("in:") for x in t): return "mic"
    return "speaker"


# ─────────────────────────────────────────────────────────────────────────────
#  Floating volume popup (Apple style)
# ─────────────────────────────────────────────────────────────────────────────
class Hud(QWidget):
    W, H = 300, 86

    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus |
                         Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(self.W, self.H)
        self.icon, self.title, self.level, self.muted, self.color = "speaker", "", None, False, C["blue"]
        self._hide = QTimer(self); self._hide.setSingleShot(True); self._hide.timeout.connect(self._fade_out)
        self._fade = QVariantAnimation(self); self._fade.setDuration(260)
        self._fade.valueChanged.connect(lambda v: self.setWindowOpacity(float(v)))
        self._fade.finished.connect(lambda: self.hide() if self.windowOpacity() < 0.05 else None)

    def show_level(self, icon, title, level, color, muted=False):
        self.icon, self.title, self.level, self.color, self.muted = icon, title, level, color, muted
        self._present()

    def show_message(self, icon, title, muted=False, color=None):
        self.icon, self.title, self.level, self.muted = icon, title, None, muted
        self.color = color or C["blue"]; self._present()

    def _present(self):
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.move(scr.x() + (scr.width() - self.W) // 2, scr.y() + scr.height() - self.H - 70)
        self._fade.stop(); self.setWindowOpacity(1.0)
        if not self.isVisible(): self.show()
        self.update(); self._hide.start(1300)

    def _fade_out(self):
        self._fade.setStartValue(1.0); self._fade.setEndValue(0.0); self._fade.start()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QColor(C["card"]); bg.setAlpha(242)
        p.setPen(QPen(QColor(C["sep"]), 1)); p.setBrush(bg)
        p.drawRoundedRect(QRectF(0.5, 0.5, self.W - 1, self.H - 1), 20, 20)
        draw_icon(p, self.icon, QRectF(20, 22, 42, 42), C["text"], self.level or 0, self.muted)
        p.setPen(QColor(C["text"])); p.setFont(font(15, QFont.Weight.DemiBold))
        ty = 38 if self.level is not None else 49
        p.drawText(QRectF(76, ty - 18, 160, 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   QFontMetricsF(p.font()).elidedText(self.title, Qt.TextElideMode.ElideRight, 160))
        if self.level is not None:
            p.setPen(QColor(C["red"] if self.muted else C["sub"])); p.setFont(font(13, QFont.Weight.Medium))
            p.drawText(QRectF(236, ty - 18, 46, 22), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       "Muted" if self.muted else f"{int(round(self.level * 100))}%")
            track = QRectF(76, 52, 206, 7)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(C["fill"])); p.drawRoundedRect(track, 3.5, 3.5)
            if self.level > 0:
                p.setBrush(QColor(C["ter"] if self.muted else self.color))
                p.drawRoundedRect(QRectF(76, 52, max(7, 206 * self.level), 7), 3.5, 3.5)
        p.end()


# ─────────────────────────────────────────────────────────────────────────────
#  Mixer buttons
# ─────────────────────────────────────────────────────────────────────────────
class ActionPicker(QWidget):
    """Choose what a button does: a drop-down plus whatever extra detail that action needs."""
    def __init__(self, action, channels, order=None):
        super().__init__()
        action = action or {"type": "none"}
        order = order or list(range(len(channels)))
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        self.kind = QComboBox()
        for key, name in ACTIONS: self.kind.addItem(name, key)
        v.addWidget(self.kind)

        self.extra = QStackedWidget(); v.addWidget(self.extra)
        self.extra.addWidget(QWidget())                                   # 0: nothing
        self.knob = QComboBox()                                           # 1: which knob
        for pos, i in enumerate(order): self.knob.addItem(f"Knob {pos + 1} · {channels[i]['name']}  ({PINS[i]})", i)
        self.extra.addWidget(self.knob)
        kw = QWidget(); kl = QHBoxLayout(kw); kl.setContentsMargins(0, 0, 0, 0)   # 2: shortcut
        self.keys = QKeySequenceEdit()
        try: self.keys.setMaximumSequenceLength(1)
        except Exception: pass
        try: self.keys.setClearButtonEnabled(True)
        except Exception: pass
        kl.addWidget(label("Press keys:", 13, C["sub"])); kl.addWidget(self.keys, 1)
        self.extra.addWidget(kw)
        ow = QWidget(); ol = QHBoxLayout(ow); ol.setContentsMargins(0, 0, 0, 0)  # 3: open
        self.target = QLineEdit(); self.target.setPlaceholderText("C:\\...\\app.exe  or  https://…")
        browse = button("Browse…"); browse.clicked.connect(self._browse)
        ol.addWidget(self.target, 1); ol.addWidget(browse)
        self.extra.addWidget(ow)
        dw = QWidget(); dl = QVBoxLayout(dw); dl.setContentsMargins(0, 0, 0, 0); dl.setSpacing(6)  # 4: outputs
        dl.addWidget(label("Tick the outputs to cycle. Each press jumps to the next one.", 12, C["sub"], wrap=True))
        self.outlist = QListWidget(); self.outlist.setFixedHeight(118)
        dl.addWidget(self.outlist)
        self.extra.addWidget(dw)
        self._fill_outputs(action.get("outputs", []) if action.get("type") == "switch_output" else [])

        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.kind.setCurrentIndex(max(0, self.kind.findData(action.get("type", "none"))))
        self.knob.setCurrentIndex(max(0, self.knob.findData(action.get("knob", 0))))
        if action.get("keys"): self.keys.setKeySequence(QKeySequence.fromString(action["keys"],
                                                         QKeySequence.SequenceFormat.PortableText))
        self.target.setText(action.get("target", ""))
        self._kind_changed()

    def _kind_changed(self, *_):
        self.extra.setCurrentIndex({"mute_knob": 1, "keys": 2, "open": 3, "switch_output": 4}.get(self.kind.currentData(), 0))
        self.extra.setVisible(self.extra.currentIndex() != 0)

    def _fill_outputs(self, selected):
        self.outlist.clear(); seen = set()
        for did, name, is_def in list_devices(E_RENDER):
            it = QListWidgetItem(name + ("   ·  current" if is_def else ""))
            it.setData(Qt.ItemDataRole.UserRole, did)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if did in selected else Qt.CheckState.Unchecked)
            self.outlist.addItem(it); seen.add(did)
        for did in selected:
            if did not in seen:
                it = QListWidgetItem(DEVICE_NAMES.get(did, "Output") + "   ·  not connected")
                it.setData(Qt.ItemDataRole.UserRole, did)
                it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                it.setCheckState(Qt.CheckState.Checked); self.outlist.addItem(it)

    def _browse(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose an app", "C:\\Program Files" if IS_WIN else "",
                                           "Apps (*.exe *.lnk *.bat);;All files (*)")
        if f: self.target.setText(f)

    def value(self):
        t = self.kind.currentData()
        a = {"type": t}
        if t == "mute_knob": a["knob"] = self.knob.currentData()
        if t == "keys": a["keys"] = self.keys.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
        if t == "open": a["target"] = self.target.text().strip()
        if t == "switch_output":
            a["outputs"] = [self.outlist.item(i).data(Qt.ItemDataRole.UserRole)
                            for i in range(self.outlist.count())
                            if self.outlist.item(i).checkState() == Qt.CheckState.Checked]
        return a


class ButtonCard(QFrame):
    clicked = pyqtSignal(int)

    def __init__(self, pin, data, channels):
        super().__init__()
        self.pin = pin
        self.setObjectName("btncard"); self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setMinimumWidth(240); self.setFixedHeight(92)
        h = QHBoxLayout(self); h.setContentsMargins(16, 12, 14, 12); h.setSpacing(12)
        self.led = QLabel(); self.led.setFixedSize(12, 12); h.addWidget(self.led, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout(); col.setSpacing(3)
        top = QHBoxLayout(); top.setSpacing(8)
        pl = QLabel(f"D{pin}")
        pl.setStyleSheet(f"background:{C['fill']};color:{C['sub']};border-radius:6px;padding:1px 7px;"
                         f"font-size:11px;font-weight:700;font-family:Consolas,Menlo,monospace;")
        top.addWidget(label(data.get("name", f"Button D{pin}"), 14, C["text"], 600)); top.addWidget(pl)
        top.addStretch(); col.addLayout(top)
        col.addWidget(label("Press:  " + describe_action(data.get("press"), channels), 12, C["sub"]))
        col.addWidget(label("Hold:   " + describe_action(data.get("hold"), channels), 12, C["sub"]))
        h.addLayout(col, 1)
        eb = button("Edit", "link"); eb.clicked.connect(lambda: self.clicked.emit(self.pin))
        h.addWidget(eb, 0, Qt.AlignmentFlag.AlignVCenter)
        self.set_pressed(False)

    def set_pressed(self, on):
        if on:
            c = QColor(C["blue"]); bg = f"rgba({c.red()},{c.green()},{c.blue()},0.12)"; border = C["blue"]
        else:
            bg, border = C["card"], C["sep"]
        self.setStyleSheet(f"QFrame#btncard{{background:{bg};border-radius:14px;border:1px solid {border};}}")
        self.led.setStyleSheet(f"background:{C['blue'] if on else C['fill']};border-radius:6px;")

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton: self.clicked.emit(self.pin)
        super().mouseReleaseEvent(e)


class ButtonEditor(Sheet):
    def __init__(self, pin, data, channels, parent=None, order=None):
        super().__init__(parent, f"Button D{pin}", 480, 600)
        self.pin, self.forget = pin, False
        root = QVBoxLayout(self); root.setContentsMargins(24, 22, 24, 20); root.setSpacing(8)
        root.addWidget(label(f"Button on D{pin}", 22, C["text"], 700))
        root.addWidget(label("Choose what happens when you press it, or hold it for a moment.", 13, C["sub"], wrap=True))
        root.addSpacing(10)
        root.addWidget(section_title("Name"))
        self.name = QLineEdit(data.get("name", f"Button D{pin}")); root.addWidget(self.name)
        root.addSpacing(8)
        root.addWidget(section_title("When pressed"))
        self.press = ActionPicker(data.get("press"), channels, order); root.addWidget(self.press)
        root.addSpacing(8)
        root.addWidget(section_title("When held"))
        self.hold = ActionPicker(data.get("hold"), channels, order); root.addWidget(self.hold)
        root.addStretch()
        br = QHBoxLayout()
        fg = button("Forget this button", "link")
        fg.setStyleSheet(fg.styleSheet().replace(C["blue"], C["red"]))
        fg.clicked.connect(self._forget); br.addWidget(fg); br.addStretch()
        cancel = button("Cancel"); cancel.clicked.connect(self.reject)
        done = button("Done", "primary"); done.clicked.connect(self.accept); done.setDefault(True)
        br.addWidget(cancel); br.addWidget(done); root.addLayout(br)

    def _forget(self):
        self.forget = True; self.accept()

    def result_button(self):
        return {"name": self.name.text().strip() or f"Button D{self.pin}",
                "press": self.press.value(), "hold": self.hold.value()}


# ─────────────────────────────────────────────────────────────────────────────
#  Sleep GIF for the mixer's OLED (128 x 64, black and white)
# ─────────────────────────────────────────────────────────────────────────────
try:
    from PIL import Image, ImageSequence, ImageOps
    PIL_OK = True
except Exception:
    PIL_OK = False

OLED_W, OLED_H = 128, 64
MAX_GIF_FRAMES = 200


def pack_ssd1306(bw):
    """Turn a 128x64 black/white image into the SSD1306 screen's byte layout."""
    data = bw.convert("L").tobytes()
    out = bytearray(OLED_W * OLED_H // 8)
    for y in range(OLED_H):
        row, page, bit = y * OLED_W, (y >> 3) * OLED_W, 1 << (y & 7)
        for x in range(OLED_W):
            if data[row + x]: out[page + x] |= bit
    return bytes(out)


def convert_gif(path, style="smooth", invert=False, fit="fit"):
    """Returns (frames for the mixer, durations in ms, grayscale previews)."""
    im = Image.open(path)
    packed, durs, previews = [], [], []
    for i, fr in enumerate(ImageSequence.Iterator(im)):
        if i >= MAX_GIF_FRAMES: break
        d = int(fr.info.get("duration", 100) or 100)
        rgba = fr.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (0, 0, 0, 255)); bg.alpha_composite(rgba)
        g = bg.convert("L")
        if fit == "fill": g = ImageOps.fit(g, (OLED_W, OLED_H), Image.LANCZOS)
        else: g = ImageOps.contain(g, (OLED_W, OLED_H), Image.LANCZOS)
        if invert: g = ImageOps.invert(g)
        canvas = Image.new("L", (OLED_W, OLED_H), 0)
        canvas.paste(g, ((OLED_W - g.width) // 2, (OLED_H - g.height) // 2))
        bw = canvas.convert("1") if style == "smooth" else canvas.point(lambda v: 255 if v >= 128 else 0, mode="1")
        packed.append(pack_ssd1306(bw)); durs.append(max(20, d)); previews.append(bw.convert("L").tobytes())
    if not packed: raise ValueError("That file has no pictures in it.")
    return packed, durs, previews


# ── Storing the GIF on the Nano itself (flash memory) ────────────────────────
#  Nano: 2 KB RAM (the screen already uses 1 KB of it), ~30 KB flash for program + data.
#  A raw 128x64 frame is 1024 bytes, so frames are compressed:
#    * RLE:  0x80|(n-1), value  = repeat value n times   |  (n-1), n bytes  = n literal bytes
#    * delta: a frame may store only what changed since the previous frame (XOR), then RLE
#  The Nano unpacks each frame straight into the screen buffer, so it needs no extra RAM.
NANO_FLASH_MAX = 30720          # usable flash with the standard Nano bootloader
DEFAULT_GIF_BUDGET = 11000      # free flash after the sketch (Arduino IDE tells you the exact number)
TABLE_BYTES_PER_FRAME = 4       # 2 bytes offset + 1 byte kind + 1 byte duration


def rle_encode(data):
    out = bytearray(); i = 0; n = len(data)
    while i < n:
        j = i + 1
        while j < n and data[j] == data[i] and j - i < 128: j += 1
        if j - i >= 3:                                   # a run
            out.append(0x80 | (j - i - 1)); out.append(data[i]); i = j
            continue
        j = i                                            # literal bytes until the next run
        while j < n and j - i < 128:
            if j + 2 < n and data[j] == data[j + 1] == data[j + 2]: break
            j += 1
        j = max(j, i + 1)
        out.append(j - i - 1); out.extend(data[i:j]); i = j
    return bytes(out)


def rle_decode(enc, prev=None):
    buf = bytearray(prev) if prev is not None else bytearray(1024)
    n = p = 0
    while n < 1024:
        c = enc[p]; p += 1
        if c & 0x80:
            v = enc[p]; p += 1
            for _ in range((c & 0x7F) + 1):
                buf[n] = (buf[n] ^ v) if prev is not None else v; n += 1
        else:
            for _ in range(c + 1):
                v = enc[p]; p += 1
                buf[n] = (buf[n] ^ v) if prev is not None else v; n += 1
    return bytes(buf)


def _encode_frames(frames):
    enc, prev = [], None
    for i, f in enumerate(frames):
        key = rle_encode(f)
        if prev is not None:
            delta = rle_encode(bytes(a ^ b for a, b in zip(f, prev)))
            if len(delta) < len(key):
                enc.append((1, delta)); prev = f; continue
        enc.append((0, key)); prev = f
    return enc


def plan_device_gif(packed, durs, budget):
    """Fit the GIF into `budget` bytes of flash. Keeps every Nth frame if needed
    (longer frame times, so it still plays at the same speed)."""
    step = 1
    while True:
        frames = packed[::step]
        times = [sum(durs[k:k + step]) for k in range(0, len(packed), step)]
        enc = _encode_frames(frames)
        data = sum(len(e) for _, e in enc)
        total = data + TABLE_BYTES_PER_FRAME * len(enc)
        if total <= budget or len(frames) <= 1:
            return {"step": step, "frames": frames, "times": times, "enc": enc,
                    "data_bytes": data, "total": total, "fits": total <= budget,
                    "original": len(packed), "budget": budget}
        step += 1


def make_gif_header(plan, name="", size_note=""):
    """C header for the sketch: sleep_gif.h (all data lives in flash via PROGMEM)."""
    n = len(plan["enc"]) if plan else 0
    lines = ["// sleep_gif.h — made by deej Studio. Put it next to deej_studio_mixer.ino and upload.",
             f"// GIF: {name or '(none)'}   {size_note}", "#pragma once", "#include <avr/pgmspace.h>", "",
             f"#define SLEEP_GIF_FRAMES {n}", ""]
    if not n:
        lines += ["const uint8_t  SLEEP_GIF_DATA[1]   PROGMEM = {0};",
                  "const uint16_t SLEEP_GIF_OFFSET[1] PROGMEM = {0};",
                  "const uint8_t  SLEEP_GIF_KIND[1]   PROGMEM = {0};",
                  "const uint8_t  SLEEP_GIF_TIME[1]   PROGMEM = {10};", ""]
        return "\n".join(lines)
    data = bytearray(); offsets = []
    for _, e in plan["enc"]:
        offsets.append(len(data)); data.extend(e)
    def rows(vals, per=20):
        return ",\n".join("  " + ", ".join(vals[i:i + per]) for i in range(0, len(vals), per))
    lines.append(f"// {len(data)} bytes of frame data")
    lines.append(f"const uint8_t SLEEP_GIF_DATA[{len(data)}] PROGMEM = {{")
    lines.append(rows([f"0x{b:02X}" for b in data], 16)); lines.append("};")
    lines.append(f"const uint16_t SLEEP_GIF_OFFSET[{n}] PROGMEM = {{")
    lines.append(rows([str(o) for o in offsets])); lines.append("};")
    lines.append(f"// 0 = full frame, 1 = only the changes from the previous frame")
    lines.append(f"const uint8_t SLEEP_GIF_KIND[{n}] PROGMEM = {{")
    lines.append(rows([str(k) for k, _ in plan["enc"]])); lines.append("};")
    lines.append(f"// how long each frame stays on screen, in 10 ms steps")
    lines.append(f"const uint8_t SLEEP_GIF_TIME[{n}] PROGMEM = {{")
    lines.append(rows([str(max(2, min(255, round(t / 10)))) for t in plan["times"]]))
    lines.append("};"); lines.append("")
    return "\n".join(lines)


class MemBar(QWidget):
    """How much of the Nano's free flash the GIF takes."""
    def __init__(self):
        super().__init__(); self.setFixedHeight(10); self.used, self.total = 0, 1

    def set(self, used, total): self.used, self.total = used, max(1, total); self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(C["fill"])); p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 5, 5)
        f = self.used / self.total
        if f > 0:
            p.setBrush(QColor(C["red"] if f > 1 else C["orange"] if f > 0.9 else C["blue"]))
            p.drawRoundedRect(QRectF(0, 0, max(10, self.width() * min(1, f)), self.height()), 5, 5)
        p.end()


class OledPreview(QWidget):
    """Shows the GIF the way the mixer's screen will."""
    SCALE = 3

    def __init__(self):
        super().__init__()
        self.setFixedSize(OLED_W * self.SCALE + 24, OLED_H * self.SCALE + 24)
        self.images, self.durs, self.i = [], [], 0
        self.t = QTimer(self); self.t.setSingleShot(True); self.t.timeout.connect(self._next)
        self.message = "No animation chosen"

    def set_frames(self, previews, durs, message=""):
        from PyQt6.QtGui import QImage
        self.images = [QImage(b, OLED_W, OLED_H, OLED_W, QImage.Format.Format_Grayscale8).copy() for b in previews]
        self.durs, self.i, self.message = durs, 0, message
        self.t.stop()
        if len(self.images) > 1: self.t.start(self.durs[0])
        self.update()

    def _next(self):
        if not self.images: return
        self.i = (self.i + 1) % len(self.images); self.update()
        if len(self.images) > 1: self.t.start(self.durs[self.i])

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("#0B0B0C"))
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 14, 14)
        r = QRectF(12, 12, OLED_W * self.SCALE, OLED_H * self.SCALE)
        if self.images:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
            p.drawImage(r, self.images[self.i])
        else:
            p.setPen(QColor("#8E8E93")); p.setFont(font(13))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.message)
        p.end()


class ScreenDialog(Sheet):
    def __init__(self, win):
        super().__init__(win, "Mixer screen", 580, 780)
        self.win = win; cfg = win.cfg; self.plan = None
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 16); outer.setSpacing(10)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sc.setStyleSheet(f"QScrollArea{{background:{C['bg']};border:none;}}")
        inner = QWidget(); inner.setObjectName("inner"); inner.setStyleSheet(f"QWidget#inner{{background:{C['bg']};}}")
        sc.setWidget(inner); outer.addWidget(sc, 1)
        root = QVBoxLayout(inner); root.setContentsMargins(24, 22, 24, 8); root.setSpacing(8)
        root.addWidget(label("Mixer screen", 22, C["text"], 700))
        root.addWidget(label("Play a GIF on the mixer's screen while you're not using it.", 13, C["sub"], wrap=True))
        self.fw_note = label("", 12, C["sub"], wrap=True); root.addWidget(self.fw_note)
        root.addSpacing(4)
        self.preview = OledPreview()
        pr = QHBoxLayout(); pr.addStretch(); pr.addWidget(self.preview); pr.addStretch(); root.addLayout(pr)
        self.info = label("", 12, C["sub"], wrap=True); self.info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.info)
        br = QHBoxLayout(); br.addStretch()
        self.choose = button("Choose GIF…", "primary"); self.choose.clicked.connect(self._choose)
        self.remove = button("Remove"); self.remove.clicked.connect(self._remove)
        self.test = button("Show on mixer now"); self.test.clicked.connect(self._test)
        br.addWidget(self.remove); br.addWidget(self.test); br.addWidget(self.choose); br.addStretch()
        root.addLayout(br)
        root.addSpacing(8)

        self.enabled = Toggle(cfg.get("gif_enabled", False)); self.enabled.toggled.connect(self._changed)
        self.style_ = Segmented(["Smooth", "Sharp"], 0 if cfg.get("gif_style", "smooth") == "smooth" else 1)
        self.style_.changed.connect(self._changed)
        self.fit = Segmented(["Fit", "Fill"], 0 if cfg.get("gif_fit", "fit") == "fit" else 1)
        self.fit.changed.connect(self._changed)
        self.invert = Toggle(cfg.get("gif_invert", False)); self.invert.toggled.connect(self._changed)
        root.addWidget(SettingsDialog._group(self, [
            ("Play when the mixer is asleep", "Starts 5 s after you stop touching it. Off = screen turns off.", self.enabled),
            ("Look", "Smooth keeps shading, Sharp is crisper", self.style_),
            ("Size", "Fit shows it all, Fill crops to the screen", self.fit),
            ("Invert colors", None, self.invert),
        ]))
        root.addSpacing(4)
        root.addWidget(label("The bars on the screen follow the knob order in the app. "
                             "Drag the knob cards to change it.", 12, C["sub"], wrap=True))
        if not PIL_OK:
            root.addWidget(label("GIF support needs one more part. Run “Install deej Studio.bat” again.",
                                 12, C["red"], wrap=True))
            self.choose.setEnabled(False)

        # ── Store the GIF on the mixer itself ──
        root.addSpacing(10)
        root.addWidget(section_title("Store on the mixer"))
        root.addWidget(label("Save the GIF into the Nano's own memory so it plays even when this app is "
                             "closed. The app squeezes it to fit and shows exactly how much space it takes.",
                             12, C["sub"], wrap=True))
        self.budget = QSpinBox(); self.budget.setRange(1000, 30000); self.budget.setSingleStep(500)
        self.budget.setSuffix(" bytes"); self.budget.setGroupSeparatorShown(True); self.budget.setFixedWidth(150)
        self.budget.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons); self.budget.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.budget.setValue(int(cfg.get("gif_budget", DEFAULT_GIF_BUDGET)))
        self._calc_t = QTimer(self); self._calc_t.setSingleShot(True); self._calc_t.timeout.connect(self._recalc)
        self.budget.valueChanged.connect(lambda _: self._calc_t.start(300))
        root.addWidget(SettingsDialog._group(self, [
            ("Free space on the Nano", "Arduino IDE shows it after uploading: Maximum − “Sketch uses”. "
                                       "About 11,000 is typical.", self.budget),
        ]))
        calc = Card(14); cv = QVBoxLayout(calc); cv.setContentsMargins(18, 14, 18, 14); cv.setSpacing(8)
        self.membar = MemBar(); cv.addWidget(self.membar)
        self.calc = QLabel(); self.calc.setTextFormat(Qt.TextFormat.RichText); self.calc.setWordWrap(True)
        cv.addWidget(self.calc)
        root.addWidget(calc)
        self.sketch_lbl = QLabel(); self.sketch_lbl.setTextFormat(Qt.TextFormat.RichText)
        self.sketch_lbl.setWordWrap(True)
        self.sketch_lbl.setStyleSheet(f"color:{C['sub']};font-size:12px;background:transparent;")
        chg = button("Change…", "link"); chg.clicked.connect(self._pick_sketch)
        skr = QHBoxLayout(); skr.addWidget(self.sketch_lbl, 1); skr.addWidget(chg, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(skr); self._show_sketch()
        sr = QHBoxLayout(); sr.addStretch()
        self.clear_dev = button("Clear mixer GIF"); self.clear_dev.clicked.connect(lambda: self._save_header(clear=True))
        self.save_dev = button("Save to Arduino sketch…", "primary"); self.save_dev.clicked.connect(lambda: self._save_header())
        sr.addWidget(self.clear_dev); sr.addWidget(self.save_dev); root.addLayout(sr)
        root.addStretch()

        dr = QHBoxLayout(); dr.setContentsMargins(24, 0, 24, 0); dr.addStretch()
        done = button("Done", "primary"); done.clicked.connect(self.accept); dr.addWidget(done)
        outer.addLayout(dr)
        self._refresh()
        nt = QTimer(self); nt.timeout.connect(self._update_note); nt.start(1000)

    def _refresh(self):
        w = self.win
        if w.gif_data:
            packed, durs, previews = w.gif_data
            self.preview.set_frames(previews, durs)
            secs = sum(durs) / 1000
            self.info.setText(f"{Path(w.cfg.get('gif_name', 'GIF')).name} · {len(packed)} frame"
                              f"{'s' if len(packed) != 1 else ''} · {secs:.1f} s")
        else:
            self.preview.set_frames([], [], w.gif_error or "No animation chosen")
            self.info.setText("")
        self.remove.setEnabled(bool(w.cfg.get("gif_path")))
        self._update_note()
        self._recalc()

    def _recalc(self):
        w = self.win; budget = self.budget.value()
        w.cfg["gif_budget"] = budget; w.schedule_save()
        if not w.gif_data:
            self.plan = None; self.membar.set(0, budget)
            self.calc.setText(f"<span style='color:{C['sub']};font-size:13px'>Choose a GIF above to see how it fits.</span>")
            self.save_dev.setEnabled(False); return
        packed, durs, _ = w.gif_data
        self.plan = p = plan_device_gif(packed, durs, budget)
        n, total = len(p["frames"]), p["total"]
        self.membar.set(total, budget)
        fps = 1000 * n / max(1, sum(p["times"]))
        sub = C["sub"]
        if p["step"] > 1:
            nth = {2: "2nd", 3: "3rd"}.get(p["step"], f"{p['step']}th")
            kept = (f"{n} of {p['original']} &nbsp;<span style='color:{sub}'>(every {nth} frame kept, "
                    f"so it still plays at the same speed)</span>")
        else:
            kept = f"{n} of {p['original']} &nbsp;<span style='color:{sub}'>(all of them)</span>"
        size_col = C["text"] if p["fits"] else C["red"]
        rows = [
            ("Frames", kept),
            ("Flash", f"<span style='color:{size_col}'><b>{total:,}</b> of {budget:,} bytes "
                      f"({100 * total / budget:.0f}%)</span><br><span style='color:{sub}'>"
                      f"≈ {p['data_bytes'] / n:,.0f} bytes per frame (a raw frame is 1,024)</span>"),
            ("Speed", f"{fps:.1f} frames per second &nbsp;<span style='color:{sub}'>"
                      f"· {sum(p['times']) / 1000:.1f} s loop</span>"),
            ("RAM", f"no extra<br><span style='color:{sub}'>frames unpack straight into the "
                    f"screen's own 1 KB buffer (the Nano has 2 KB)</span>"),
        ]
        html = "<table cellspacing='0' cellpadding='3' style='font-size:13px'>" + "".join(
            f"<tr><td style='color:{sub};padding-right:14px' valign='top'><b>{a}</b></td>"
            f"<td style='color:{C['text']}'>{b}</td></tr>" for a, b in rows) + "</table>"
        if not p["fits"]:
            html += (f"<p style='color:{C['red']};font-size:12px'>Even one frame is too big for this much space. "
                     f"Try the Sharp look, or a simpler GIF.</p>")
        self.calc.setText(html)
        self.save_dev.setEnabled(p["fits"])

    def _pick_sketch(self):
        start = self.win.cfg.get("sketch_path") or str(APP_DIR / "deej_studio_mixer" / "deej_studio_mixer.ino")
        f, _ = QFileDialog.getOpenFileName(self, "Pick the deej_studio_mixer.ino you upload from the Arduino IDE",
                                           start, "Arduino sketch (*.ino)")
        if f:
            self.win.cfg["sketch_path"] = f; self.win.schedule_save(); self._show_sketch()
        return f

    def _show_sketch(self):
        sp = self.win.cfg.get("sketch_path", "")
        if sp and Path(sp).exists():
            self.sketch_lbl.setText(f"Saves sleep_gif.h next to:<br><b>{sp}</b>")
        else:
            self.sketch_lbl.setText("You'll be asked which deej_studio_mixer.ino you upload from.")

    def _save_header(self, clear=False):
        sp = self.win.cfg.get("sketch_path", "")
        if not (sp and Path(sp).exists()):
            sp = self._pick_sketch()
            if not sp: return
        folder = str(Path(sp).parent)
        if clear:
            text = make_gif_header(None)
        else:
            p = self.plan
            text = make_gif_header(p, self.win.cfg.get("gif_name", ""),
                                   f"{len(p['frames'])} frames, {p['total']} bytes of flash")
        try:
            (Path(folder) / "sleep_gif.h").write_text(text, encoding="utf-8")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Couldn't save:\n{e}"); return
        QMessageBox.information(self, APP_NAME,
            ("Cleared the mixer GIF." if clear else "Saved sleep_gif.h") + f" in:\n{folder}\n\n"
            "Next:\n1. Quit deej Studio from the tray icon.\n"
            f"2. In the Arduino IDE open {Path(sp).name} from that same folder (close and reopen it if it "
            "was already open — you should see a sleep_gif.h tab).\n3. Upload.\n\n"
            "If the IDE says the sketch is too big, lower “Free space on the Nano” and save again.")

    def _update_note(self):
        w = self.win
        ok = w.connected and w.fw not in (None, "old")
        self.test.setEnabled(bool(ok and w.serial.gif))
        if not w.connected:
            self.fw_note.setText("The mixer isn't connected, so the GIF can't be sent to it right now.")
            self.fw_note.setStyleSheet(f"color:{C['orange']};font-size:12px;background:transparent;")
        elif w.fw == "old":
            self.fw_note.setText("⚠  Your mixer is still running the old sketch, which can't show GIFs. "
                                 "Upload deej_studio_mixer.ino with the Arduino IDE — you'll see NANARI when it starts.")
            self.fw_note.setStyleSheet(f"color:{C['red']};font-size:12px;font-weight:600;background:transparent;")
        elif w.fw is None:
            self.fw_note.setText("Checking the mixer…")
            self.fw_note.setStyleSheet(f"color:{C['sub']};font-size:12px;background:transparent;")
        else:
            sr = w.serial; now = time.monotonic()
            fps = len([t for t in sr.sent_times if now - t < 1.0])
            if fps and now - sr.last_request < 1.5:
                msg = f"✓  Playing on the mixer · {fps} frames per second"
            elif w.serial.gif:
                msg = "✓  Mixer is ready — the GIF starts 5 s after you stop touching it"
            else:
                msg = "✓  Mixer is ready for GIFs (switch on “Play when the mixer is asleep”)"
            if w.stored_frames:
                msg = (f"✓  The mixer has its own GIF stored ({w.stored_frames} frames) — "
                       f"it plays even when this app is closed")
                if not w.cfg.get("gif_enabled"):
                    msg = (f"The mixer has a stored GIF ({w.stored_frames} frames) but “Play when the mixer "
                           f"is asleep” is off, so the screen just turns off")
            elif w.fw not in (None, "old"):
                msg += ("<br><span style='color:" + C["orange"] + "'>No GIF is stored on the mixer yet — "
                        "the sleep_gif.h it was uploaded with is empty. Save it below, then upload from "
                        "that same folder.</span>")
            if sr.bad_frames:
                msg += f" · {sr.bad_frames} damaged frame{'s' if sr.bad_frames != 1 else ''} re-sent"
            self.fw_note.setText(msg)
            self.fw_note.setStyleSheet(f"color:{C['green']};font-size:12px;font-weight:600;background:transparent;")

    def _choose(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose a GIF", "", "Animations and pictures (*.gif *.png *.jpg *.jpeg *.webp *.bmp)")
        if not f: return
        try:
            import shutil
            dest = DATA_DIR / ("sleep" + Path(f).suffix.lower())
            for old in DATA_DIR.glob("sleep.*"):
                try: old.unlink()
                except Exception: pass
            shutil.copyfile(f, dest)
            self.win.cfg.update(gif_path=str(dest), gif_name=Path(f).name, gif_enabled=True)
            self.enabled.blockSignals(True); self.enabled.setChecked(True); self.enabled.blockSignals(False)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Couldn't use that file:\n{e}"); return
        self.win.reload_gif(); self.win.schedule_save(); self._refresh()

    def _test(self):
        self.win.serial.send("S")        # mixer: go to sleep now and start the GIF

    def _remove(self):
        self.win.cfg.update(gif_path="", gif_name="", gif_enabled=False)
        self.enabled.blockSignals(True); self.enabled.setChecked(False); self.enabled.blockSignals(False)
        self.win.reload_gif(); self.win.schedule_save(); self._refresh()

    def _changed(self, *_):
        cfg = self.win.cfg
        cfg["gif_enabled"] = self.enabled.isChecked()
        cfg["gif_style"] = ["smooth", "sharp"][self.style_.index()]
        cfg["gif_fit"] = ["fit", "fill"][self.fit.index()]
        cfg["gif_invert"] = self.invert.isChecked()
        self.win.reload_gif(); self.win.schedule_save(); self._refresh()


# ─────────────────────────────────────────────────────────────────────────────
#  Calibration
# ─────────────────────────────────────────────────────────────────────────────
class CalibrateDialog(Sheet):
    MIN_TRAVEL = 150   # a knob must move at least this much (out of 1023) to count

    def __init__(self, win, parent=None):
        super().__init__(parent or win, "Calibrate knobs", 560, 430)
        self.win = win; self.step = 0; self.lo = None

        root = QVBoxLayout(self); root.setContentsMargins(26, 22, 26, 20); root.setSpacing(8)
        root.addWidget(label("Calibrate knobs", 22, C["text"], 700))
        root.addWidget(label("Shows the app exactly where each knob's 0% and 100% are, "
                             "so the ends always reach 0 and 100.", 13, C["sub"], wrap=True))
        root.addSpacing(10)

        card = Card(14); cv = QVBoxLayout(card); cv.setContentsMargins(20, 16, 20, 18); cv.setSpacing(6)
        self.step_lbl = label("", 12, C["blue"], 600)
        self.instr = label("", 18, C["text"], 600, wrap=True)
        cv.addWidget(self.step_lbl); cv.addWidget(self.instr); cv.addSpacing(10)
        row = QHBoxLayout(); row.setSpacing(10)
        self.nums, self.bars = [], []
        for i in range(N):
            col = QVBoxLayout(); col.setSpacing(4); col.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            col.addWidget(label(PINS[i], 11, C["sub"], 700), 0, Qt.AlignmentFlag.AlignHCenter)
            n = label("—", 20, C["text"], 600); n.setMinimumWidth(70)
            n.setAlignment(Qt.AlignmentFlag.AlignCenter); col.addWidget(n, 0, Qt.AlignmentFlag.AlignHCenter)
            b = MiniBar(i); col.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
            self.nums.append(n); self.bars.append(b); row.addLayout(col)
        cv.addLayout(row)
        cv.addSpacing(4)
        cv.addWidget(label("Live reading from each pin (0–1023).", 11, C["ter"]))
        root.addWidget(card)

        self.note = label("", 12, C["sub"], wrap=True); root.addWidget(self.note)
        root.addStretch()

        br = QHBoxLayout()
        reset = button("Reset to default", "link"); reset.clicked.connect(self._reset)
        br.addWidget(reset); br.addStretch()
        cancel = button("Cancel"); cancel.clicked.connect(self.reject)
        self.go = button("", "primary"); self.go.clicked.connect(self._next); self.go.setDefault(True)
        br.addWidget(cancel); br.addWidget(self.go)
        root.addLayout(br)

        self._show_step()
        t = QTimer(self); t.timeout.connect(self._live); t.start(40)

    def _show_step(self):
        if self.step == 0:
            self.step_lbl.setText("STEP 1 OF 2")
            self.instr.setText("Turn every knob all the way down (fully left), then click Set 0%.")
            self.go.setText("Set 0%")
        else:
            self.step_lbl.setText("STEP 2 OF 2")
            self.instr.setText("Now turn every knob all the way up (fully right), then click Set 100%.")
            self.go.setText("Set 100%")

    def _live(self):
        for i, r in enumerate(self.win.serial.raw):
            if r is None: continue
            self.nums[i].setText(str(int(round(r)))); self.bars[i].set_value(r / 1023.0)

    def _next(self):
        raw = list(self.win.serial.raw)
        if any(r is None for r in raw) or not self.win.connected:
            self.note.setText("The mixer isn't sending readings. Make sure it's plugged in and says Connected.")
            self.note.setStyleSheet(f"color:{C['red']};font-size:12px;background:transparent;"); return
        if self.step == 0:
            self.lo = raw; self.step = 1; self._show_step()
            self.note.setText(""); return
        cal = self.win.cfg["calibration"]; skipped = []
        for i in range(N):
            lo, hi = self.lo[i], raw[i]
            if abs(hi - lo) < self.MIN_TRAVEL:
                skipped.append(f"Knob {i + 1} ({PINS[i]})")
            else:
                cal[i] = [int(round(lo)), int(round(hi))]
        self.win.schedule_save()
        if skipped:
            QMessageBox.information(self, APP_NAME,
                                    "Calibrated! These didn't move, so they kept their old setting:\n\n"
                                    + "\n".join(skipped))
        self.accept()

    def _reset(self):
        self.win.cfg["calibration"] = [[0, 1023] for _ in range(N)]
        self.win.schedule_save()
        self.step = 0; self._show_step()
        self.note.setText("Calibration reset to default.")
        self.note.setStyleSheet(f"color:{C['sub']};font-size:12px;background:transparent;")


# ─────────────────────────────────────────────────────────────────────────────
#  Settings
# ─────────────────────────────────────────────────────────────────────────────
THEME_KEYS = ["system", "light", "dark"]


class SettingsDialog(Sheet):
    def __init__(self, win):
        super().__init__(win, "Settings", 560, 700)
        self.win = win
        self.outer = QVBoxLayout(self); self.outer.setContentsMargins(0, 0, 0, 0)
        self.body = None; self._build()

    def _rebuild(self):
        self.setStyleSheet(f"QDialog{{background:{C['bg']};}}")
        old = self.body; self.outer.removeWidget(old); old.hide(); old.deleteLater()
        self._build(); dark_titlebar(self)

    def _build(self):
        cfg = self.win.cfg
        self.body = QScrollArea(); self.body.setWidgetResizable(True)
        self.body.setFrameShape(QFrame.Shape.NoFrame)
        self.body.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body.setStyleSheet(f"QScrollArea{{background:{C['bg']};border:none;}}")
        inner = QWidget(); inner.setObjectName("inner")
        inner.setStyleSheet(f"QWidget#inner{{background:{C['bg']};}}")
        self.body.setWidget(inner); self.outer.addWidget(self.body)
        root = QVBoxLayout(inner); root.setContentsMargins(24, 22, 24, 20); root.setSpacing(8)
        root.addWidget(label("Settings", 22, C["text"], 700)); root.addSpacing(6)

        # Connection
        root.addWidget(section_title("Mixer connection"))
        self.port = QComboBox(); self.port.setFixedWidth(170)
        self.baud = QComboBox(); self.baud.setFixedWidth(170)
        self.baud.addItem("Automatic", "auto")
        for b in [250000, 115200, 57600, 9600]: self.baud.addItem(f"{b} baud", b)
        self.baud.setCurrentIndex(max(0, self.baud.findData(cfg.get("baud", "auto"))))
        self._fill_ports()
        self.popup = None
        self.port.currentIndexChanged.connect(self._changed)
        self.baud.currentIndexChanged.connect(self._changed)
        rescan = button("Scan again", "link"); rescan.clicked.connect(self._fill_ports)
        root.addWidget(self._group([
            ("Port", "Automatic finds your Arduino Nano", self.port),
            ("Speed", "Automatic works with any sketch", self.baud),
        ]))
        rr = QHBoxLayout(); rr.addStretch(); rr.addWidget(rescan); root.addLayout(rr)

        # Audio devices
        root.addWidget(section_title("Audio devices"))
        self.out_dev = QComboBox(); self.out_dev.setFixedWidth(230)
        self.in_dev = QComboBox(); self.in_dev.setFixedWidth(230)
        self._fill_devices()
        self.out_dev.currentIndexChanged.connect(self._devices_changed)
        self.in_dev.currentIndexChanged.connect(self._devices_changed)
        root.addWidget(self._group([
            ("Master volume", "Which speaker or headset the Master knob controls", self.out_dev),
            ("Microphone", "Which mic the Microphone knob and mute button control", self.in_dev),
        ]))
        root.addWidget(label("Tip: to give a headset and speakers their own knobs, edit a knob → Devices.",
                             12, C["sub"], wrap=True))
        root.addSpacing(8)

        # Knobs
        root.addWidget(section_title("Knobs"))
        cal_btn = button("Calibrate…"); cal_btn.clicked.connect(lambda: CalibrateDialog(self.win, self).exec())
        self.invert = Toggle(cfg.get("invert", False)); self.invert.toggled.connect(self._changed)
        self.smooth = Segmented(["Low", "Medium", "High"],
                                ["low", "medium", "high"].index(cfg.get("smoothing", "medium")))
        self.smooth.changed.connect(self._changed)
        root.addWidget(self._group([
            ("Calibrate", "Fix knobs that don't reach 0% or 100%", cal_btn),
            ("Reverse direction", "Turn on if turning right makes it quieter", self.invert),
            ("Smoothing", "Higher stops jitter when a knob is still", self.smooth),
        ]))
        root.addSpacing(8)

        # General
        root.addWidget(section_title("General"))
        self.theme = Segmented(["System", "Light", "Dark"], THEME_KEYS.index(cfg.get("theme", "system")))
        self.theme.changed.connect(self._theme)
        self.startup = Toggle(startup_enabled()); self.startup.setEnabled(IS_WIN)
        self.startup.toggled.connect(self._startup)
        self.popup = Segmented(["Off", "Windows", "Floating"],
                               ["off", "windows", "floating"].index(cfg.get("popup", "windows")))
        self.popup.changed.connect(self._changed)
        self.upd_btn = button("Check now"); self.upd_btn.clicked.connect(self._check_updates)
        root.addWidget(self._group([
            ("Volume popup", "Windows: the normal Windows popup for the master knob. "
                             "Floating: a clean popup for every knob.", self.popup),
            ("Appearance", None, self.theme),
            ("Open at login", "Starts quietly in the tray when Windows starts", self.startup),
            ("Updates", f"You have version {APP_VERSION}", self.upd_btn),
        ]))
        root.addSpacing(6)
        root.addWidget(label("Knobs read pins A0, A1, A2, A3 and A7 — the same as your Arduino sketch. "
                             "Drag the knob cards to match their order on your mixer.", 12, C["sub"], wrap=True))
        root.addStretch()
        br = QHBoxLayout(); br.addStretch()
        done = button("Done", "primary"); done.clicked.connect(self.accept); br.addWidget(done)
        root.addLayout(br)

    def _check_updates(self):
        self.upd_btn.setEnabled(False); self.upd_btn.setText("Checking…")
        self._uchk = UpdateChecker(); self._uchk.result.connect(self._upd_result); self._uchk.start()

    def _upd_result(self, info):
        self.upd_btn.setEnabled(True); self.upd_btn.setText("Check now")
        if isinstance(info, dict) and info.get("url"):
            self.win._update_info = info; self.win._rebuild()
            QMessageBox.information(self, APP_NAME,
                f"Version {info['version']} is available.\n\nClose Settings and click “Update now” at the top.")
        elif info is None:
            QMessageBox.information(self, APP_NAME, f"You're up to date (version {APP_VERSION}).")
        else:
            QMessageBox.warning(self, APP_NAME, "Couldn't check for updates. Check your internet connection.")

    def _group(self, rows):
        card = Card(); v = QVBoxLayout(card); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        for i, (title, sub, w) in enumerate(rows):
            if i:
                line = QHBoxLayout(); line.setContentsMargins(16, 0, 0, 0); line.addWidget(hline())
                v.addLayout(line)
            r = QWidget(); h = QHBoxLayout(r); h.setContentsMargins(16, 10, 14, 10)
            col = QVBoxLayout(); col.setSpacing(1)
            col.addWidget(label(title, 14, C["text"], 500))
            if sub: col.addWidget(label(sub, 12, C["sub"], wrap=True))
            h.addLayout(col, 1); h.addWidget(w, 0, Qt.AlignmentFlag.AlignVCenter)
            v.addWidget(r)
        return card

    def _fill_devices(self):
        cfg = self.win.cfg
        for combo, flow, key in ((self.out_dev, E_RENDER, "out_device"), (self.in_dev, E_CAPTURE, "in_device")):
            combo.blockSignals(True); combo.clear()
            devs = list_devices(flow)
            combo.view().setMinimumWidth(360)
            combo.addItem("Windows default", "")
            for did, name, is_def in devs: combo.addItem(name + ("   (current default)" if is_def else ""), did)
            cur = cfg.get(key, "")
            i = combo.findData(cur)
            if i < 0 and cur:
                combo.addItem(f"{cfg['device_names'].get(cur, 'Device')}  ·  not connected", cur)
                i = combo.count() - 1
            combo.setCurrentIndex(max(0, i)); combo.blockSignals(False)

    def _devices_changed(self, *_):
        self.win.cfg["out_device"] = self.out_dev.currentData() or ""
        self.win.cfg["in_device"] = self.in_dev.currentData() or ""
        self.win.apply_devices(); self.win.schedule_save()

    def _fill_ports(self):
        self.port.blockSignals(True); self.port.clear()
        found = find_mixer_port()
        self.port.addItem(f"Automatic{f' ({found})' if found else ''}", "auto")
        for p in list_ports():
            desc = (p.description or "").replace(f"({p.device})", "").strip()
            self.port.addItem(f"{p.device}  ·  {desc}" if desc else p.device, p.device)
        cur = self.win.cfg.get("port", "auto")
        i = self.port.findData(cur)
        if i < 0: self.port.addItem(f"{cur}  ·  not plugged in", cur); i = self.port.count() - 1
        self.port.setCurrentIndex(i); self.port.blockSignals(False)

    def _changed(self, *_):
        cfg = self.win.cfg
        cfg["port"] = self.port.currentData() or "auto"
        cfg["baud"] = self.baud.currentData() or "auto"
        cfg["invert"] = self.invert.isChecked()
        cfg["smoothing"] = ["low", "medium", "high"][self.smooth.index()]
        if self.popup is not None: cfg["popup"] = ["off", "windows", "floating"][self.popup.index()]
        self.win.apply_connection(); self.win.schedule_save()

    def _theme(self, i):
        self.win.cfg["theme"] = THEME_KEYS[i]; self.win.schedule_save()
        self.win.set_theme()
        QTimer.singleShot(0, self._rebuild)

    def _startup(self, on):
        try: set_startup(on)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Couldn't change this setting:\n{e}")


# ─────────────────────────────────────────────────────────────────────────────
#  Main window
# ─────────────────────────────────────────────────────────────────────────────
def app_icon():
    if ICON_PATH.exists():
        return QIcon(str(ICON_PATH))
    px = QPixmap(64, 64); px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g = QLinearGradient(0, 0, 64, 64); g.setColorAt(0, QColor("#2F8BFF")); g.setColorAt(1, QColor("#6E5BFF"))
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(g); p.drawRoundedRect(QRectF(2, 2, 60, 60), 14, 14)
    p.setPen(QPen(QColor(255, 255, 255, 140), 4, cap=Qt.PenCapStyle.RoundCap))
    for x in (20, 32, 44): p.drawLine(x, 16, x, 48)
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("white"))
    for x, y in ((20, 38), (32, 24), (44, 32)): p.drawEllipse(QPointF(x, y), 6, 6)
    p.end(); return QIcon(px)


# ─────────────────────────────────────────────────────────────────────────────
#  Updates (checks GitHub releases; downloads + runs the new installer)
# ─────────────────────────────────────────────────────────────────────────────
def _ver_tuple(v):
    v = (v or "").lower().lstrip("v").strip()
    out = []
    for part in v.split("."):
        digits = "".join(c for c in part if c.isdigit())
        out.append(int(digits) if digits else 0)
    return tuple(out) or (0,)


class UpdateChecker(QThread):
    result = pyqtSignal(object)    # dict (update), None (up to date), or False (error)

    def run(self):
        try:
            import urllib.request, json
            req = urllib.request.Request(
                f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
                headers={"User-Agent": "deej-studio", "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=12) as r:
                data = json.loads(r.read().decode("utf-8"))
            tag = data.get("tag_name", "")
            if _ver_tuple(tag) <= _ver_tuple(APP_VERSION):
                self.result.emit(None); return
            url = None
            for a in data.get("assets", []):
                if a.get("name", "").lower().endswith(".exe"):
                    url = a.get("browser_download_url"); break
            self.result.emit({"version": tag.lstrip("vV"), "url": url,
                              "page": data.get("html_url", f"https://github.com/{GITHUB_REPO}/releases/latest")})
        except Exception as e:
            log(f"update check: {e}"); self.result.emit(False)


class UpdateDownloader(QThread):
    progress = pyqtSignal(int)
    done = pyqtSignal(object)      # path to installer, or None on failure

    def __init__(self, url):
        super().__init__(); self.url = url

    def run(self):
        try:
            import urllib.request, tempfile
            dest = os.path.join(tempfile.gettempdir(), "deej Studio Setup.exe")
            req = urllib.request.Request(self.url, headers={"User-Agent": "deej-studio"})
            with urllib.request.urlopen(req, timeout=30) as r:
                total = int(r.headers.get("Content-Length", 0)); got = 0
                with open(dest, "wb") as f:
                    while True:
                        chunk = r.read(65536)
                        if not chunk: break
                        f.write(chunk); got += len(chunk)
                        if total: self.progress.emit(min(100, int(got * 100 / total)))
            self.done.emit(dest)
        except Exception as e:
            log(f"update download: {e}"); self.done.emit(None)


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        use_theme(self.cfg["theme"]); apply_app_theme()
        self.audio = AudioWorker()
        self.audio.bridge.toggled.connect(self._on_toggled)
        self.hud = Hud()
        self.muted = [False] * N
        self._hold = {}            # pin -> [timer, hold_fired]
        self.btn_cards = {}
        self._osd_t = 0.0
        self.gif_data, self.gif_error = None, ""
        self.fw = None             # None = unknown yet, "3" = current sketch, "old" = needs upload
        self.stored_frames = 0     # GIF frames saved in the Nano's own flash
        DEVICE_NAMES.update(self.cfg.get("device_names", {}))
        self.apply_devices()
        self._last = [None] * N
        self._seen = -1
        self._status = ("searching", "")
        self.connected = False
        self._update_assigned()
        self._update_info = None; self._update_dl = None

        self._save_t = QTimer(self); self._save_t.setSingleShot(True)
        self._save_t.timeout.connect(lambda: save_config(self.cfg))

        self.setObjectName("root"); self.setWindowTitle(APP_NAME); self.setWindowIcon(app_icon())
        self.setMinimumSize(1000, 600); self.resize(1100, 640)
        self.outer = QVBoxLayout(self); self.outer.setContentsMargins(0, 0, 0, 0)
        self.body = None
        self._build()

        self.serial = SerialReader()
        self.serial.status.connect(self._on_status)
        self.serial.button.connect(self._on_button)
        self.serial.ready.connect(self._on_ready)
        self.serial.firmware.connect(self._on_firmware)
        self.serial.stored.connect(lambda n: setattr(self, "stored_frames", n))
        self.reload_gif()
        self.apply_connection()
        self.serial.start()

        self._poll_t = QTimer(self); self._poll_t.timeout.connect(self._poll); self._poll_t.start(15)
        self._setup_tray()
        self._chk = UpdateChecker(); self._chk.result.connect(self._on_update_result)
        QTimer.singleShot(2500, self._chk.start)
        try:
            QApplication.styleHints().colorSchemeChanged.connect(self._system_theme_changed)
        except Exception:
            pass

    # --- layout
    def _build(self):
        self.update()
        self.body = QWidget(); self.outer.addWidget(self.body)
        root = QVBoxLayout(self.body); root.setContentsMargins(32, 26, 32, 22); root.setSpacing(18)

        hdr = QHBoxLayout()
        title = QVBoxLayout(); title.setSpacing(4)
        title.addWidget(label("deej Studio", 28, C["text"], 700))
        st = QHBoxLayout(); st.setSpacing(7)
        self.dot = QLabel(); self.dot.setFixedSize(9, 9)
        self.status = label("", 13, C["sub"])
        st.addWidget(self.dot); st.addWidget(self.status); st.addStretch()
        title.addLayout(st)
        hdr.addLayout(title); hdr.addStretch()
        cb = button("Calibrate"); cb.clicked.connect(lambda: CalibrateDialog(self).exec())
        scr = button("Mixer screen"); scr.clicked.connect(lambda: ScreenDialog(self).exec())
        sb = button("Settings"); sb.clicked.connect(self.open_settings)
        hdr.addWidget(cb, 0, Qt.AlignmentFlag.AlignTop); hdr.addSpacing(4)
        hdr.addWidget(scr, 0, Qt.AlignmentFlag.AlignTop); hdr.addSpacing(4)
        hdr.addWidget(sb, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(hdr)

        if MISSING:
            warn = QLabel(f"Some parts are missing ({', '.join(MISSING)}), so volume control is off. "
                          f"Run “Install deej Studio.bat” again to fix it.")
            warn.setWordWrap(True)
            warn.setStyleSheet(f"background:{C['warn_bg']};color:{C['warn_fg']};border:1px solid {C['warn_border']};"
                               "border-radius:10px;padding:10px 14px;font-size:13px;")
            root.addWidget(warn)

        if self._update_info:
            self._add_update_banner(root)

        self.row = QHBoxLayout(); self.row.setSpacing(16)
        self.cards = []
        for i, ch in enumerate(self.cfg["channels"]):
            c = KnobCard(i, ch); c.clicked.connect(self.edit_knob); c.dropped.connect(self.move_knob)
            self.cards.append(c)
        self._place_cards()
        for i, c in enumerate(self.cards): c.ring.muted = self.muted[i]
        root.addLayout(self.row)
        root.addSpacing(6)
        root.addWidget(section_title("Buttons"))
        self.btn_row = QHBoxLayout(); self.btn_row.setSpacing(16)
        root.addLayout(self.btn_row)
        self._rebuild_buttons()
        root.addStretch()
        hint = label("Click a knob or button to set it up  ·  Drag knobs to match your mixer's layout", 12, C["ter"])
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter); root.addWidget(hint)
        self._on_status(*self._status)
        for i, v in enumerate(self._last):
            if v is not None: self.cards[i].ring.set_value(v)

    def _place_cards(self):
        while self.row.count(): self.row.takeAt(0)
        for pos, i in enumerate(self.cfg["order"]):
            self.row.addWidget(self.cards[i]); self.cards[i].set_position(pos + 1)

    def _rebuild(self):
        old = self.body; self.outer.removeWidget(old); old.hide(); old.deleteLater()
        self._build()

    # --- theme
    def set_theme(self):
        use_theme(self.cfg["theme"]); apply_app_theme()
        self._rebuild(); dark_titlebar(self)
        self.tray.setContextMenu(self._tray_menu())

    def _system_theme_changed(self, *_):
        if self.cfg.get("theme") == "system":
            QTimer.singleShot(300, self.set_theme)

    def showEvent(self, e):
        super().showEvent(e); dark_titlebar(self)

    def paintEvent(self, e):
        p = QPainter(self); p.fillRect(self.rect(), QColor(C["bg"])); p.end()

    # --- arrange
    def move_knob(self, src, dst):
        order = self.cfg["order"]
        if src == dst or src not in order or dst not in order: return
        pd = order.index(dst)
        order.remove(src); order.insert(pd, src)
        self._place_cards(); self.schedule_save(); self.send_order()

    # --- connection
    def apply_connection(self):
        if hasattr(self, "serial"):
            self.serial.configure(self.cfg["port"], self.cfg["baud"], self.cfg["smoothing"])
            self._last = [None] * N

    def _on_status(self, state, detail):
        self._status = (state, detail)
        if state != "connected": self.fw = None
        self.connected = state == "connected"
        text, color = {
            "connected": (f"Connected · {detail}", C["green"]),
            "searching": ("Looking for your mixer… plug in the Arduino", C["orange"]),
            "connecting": (f"Connecting to {detail}…", C["orange"]),
            "silent":    (f"Found {detail}, but no knob readings yet — is the new sketch uploaded?", C["orange"]),
            "busy":      (f"{detail} is being used by another app — close deej.exe or the Arduino IDE", C["red"]),
            "error":     (f"Problem: {detail}", C["red"]),
        }.get(state, (detail, C["sub"]))
        if state == "connected" and self.fw == "old":
            text += "  ·  old sketch on the mixer — upload deej_studio_mixer.ino"; color = C["orange"]
        self.status.setText(text)
        self.dot.setStyleSheet(f"background:{color};border-radius:4px;")
        for c in self.cards: c.ring.set_live(self.connected)
        if hasattr(self, "tray"): self.tray.setToolTip(f"{APP_NAME} — {text}")

    def level(self, i, raw):
        lo, hi = self.cfg["calibration"][i]
        v = raw / 1023.0 if hi == lo else (raw - lo) / (hi - lo)   # works even if wired backwards
        v = max(0.0, min(1.0, v))
        v = 0.0 if v <= EDGE else 1.0 if v >= 1 - EDGE else (v - EDGE) / (1 - 2 * EDGE)
        return 1.0 - v if self.cfg.get("invert") else v

    def _poll(self):
        seq = self.serial.seq
        if seq == self._seen: return
        self._seen = seq
        for i, r in enumerate(list(self.serial.raw)):
            if r is None: continue
            v = self.level(i, r)
            self.cards[i].ring.set_value(v)
            last = self._last[i]
            if last is None or abs(v - last) >= 0.003 or (v in (0.0, 1.0) and v != last):
                self._last[i] = v
                ch = self.cfg["channels"][i]; popup = self.cfg.get("popup", "windows")
                moved = last is not None          # no popups on connect or after changing settings
                self.audio.set(i, ch["targets"], v, self._assigned)
                if moved and popup == "windows" and "master" in ch["targets"]:
                    self._windows_popup(i)
                if moved and popup == "floating" and ch["targets"]:
                    self.hud.show_level(icon_for_targets(ch["targets"]), ch["name"], v,
                                        C["knobs"][i % 5], self.muted[i])

    def _update_assigned(self):
        self._assigned = {t.lower() for ch in self.cfg["channels"] for t in ch["targets"]
                          if t not in SYSTEM_TARGETS}

    # --- actions
    def edit_knob(self, idx):
        dlg = KnobEditor(idx, self.cfg["channels"][idx], self, self.cfg["order"].index(idx) + 1)
        if dlg.exec():
            self.cfg["channels"][idx] = dlg.result_channel()
            self.cards[idx].refresh(self.cfg["channels"][idx])
            self._update_assigned(); self._last[idx] = None; self._seen = -1
            self._rebuild_buttons()
            self.schedule_save()

    # --- Windows volume popup
    def _windows_popup(self, i):
        """Windows only shows its volume popup for the volume keys, so tap Volume Up then
        Volume Down, then put the knob's level back a moment later."""
        now = time.monotonic()
        if now - self._osd_t < 0.3 or self.muted[i]: return
        self._osd_t = now
        press_vk(VK_VOLUME_UP); press_vk(VK_VOLUME_DOWN)
        QTimer.singleShot(90, lambda: self._reassert(i))
        QTimer.singleShot(400, lambda: self._reassert(i))

    def _reassert(self, i):
        v = self._last[i]
        if v is not None:
            self.audio.set(i, self.cfg["channels"][i]["targets"], v, self._assigned)

    # --- mixer screen (order + sleep GIF)
    def send_order(self):
        self.serial.send("O" + ",".join(str(i) for i in self.cfg["order"]))

    def _on_ready(self, baud):
        self.fw = None; self.stored_frames = 0
        self.serial.send("V")                       # which sketch are you running?
        self.send_order()
        self.send_gif_flags()
        QTimer.singleShot(2500, self._firmware_timeout)

    def send_gif_flags(self):
        """L = the GIF stored in the Nano (follows the 'Play when asleep' switch only),
        G = streaming from this app (needs a GIF loaded here too)."""
        self.serial.send("L1" if self.cfg.get("gif_enabled") else "L0")
        self.serial.send("G1" if self.serial.gif else "G0")

    def _on_firmware(self, version):
        self.fw = version if int(version) >= MIN_SKETCH else "old"
        self._on_status(*self._status)

    def _firmware_timeout(self):
        if self.fw is None and self.connected:
            self.fw = "old"; self._on_status(*self._status)

    def apply_devices(self):
        """Tell the audio thread which devices Master and Microphone mean, and remember names."""
        self.audio.prefs["master"] = self.cfg.get("out_device", "")
        self.audio.prefs["mic"] = self.cfg.get("in_device", "")
        list_devices(E_RENDER); list_devices(E_CAPTURE)
        self.cfg.setdefault("device_names", {}).update(DEVICE_NAMES)

    def reload_gif(self):
        self.gif_data, self.gif_error = None, ""
        path = self.cfg.get("gif_path", "")
        if path and PIL_OK and Path(path).exists():
            try:
                self.gif_data = convert_gif(path, self.cfg.get("gif_style", "smooth"),
                                            self.cfg.get("gif_invert", False), self.cfg.get("gif_fit", "fit"))
            except Exception as e:
                self.gif_error = f"Couldn't read that file: {e}"; log(self.gif_error)
        elif path and not PIL_OK:
            self.gif_error = "GIF support isn't installed"
        on = bool(self.cfg.get("gif_enabled") and self.gif_data)
        self.serial.gif = GifPlayer(self.gif_data[0], self.gif_data[1]) if on else None
        if self.connected: self.send_gif_flags()

    # --- mixer buttons
    def _rebuild_buttons(self):
        while self.btn_row.count():
            it = self.btn_row.takeAt(0)
            if it.widget(): it.widget().hide(); it.widget().deleteLater()
        self.btn_cards = {}
        btns = self.cfg["buttons"]
        for key in sorted(btns, key=lambda k: int(k)):
            pin = int(key)
            c = ButtonCard(pin, btns[key], self.cfg["channels"]); c.clicked.connect(self.edit_button)
            self.btn_cards[pin] = c; self.btn_row.addWidget(c)
        if not btns:
            card = Card(14); cl = QVBoxLayout(card); cl.setContentsMargins(18, 14, 18, 14); cl.setSpacing(2)
            cl.addWidget(label("No buttons found yet", 14, C["text"], 600))
            cl.addWidget(label("Press a button on your mixer and it will appear here with its pin. "
                               "(Needs the updated Arduino sketch, deej_studio_mixer.ino.)", 12, C["sub"], wrap=True))
            card.setFixedHeight(92); self.btn_row.addWidget(card, 1)
        else:
            self.btn_row.addStretch()

    def edit_button(self, pin):
        key = str(pin)
        if key not in self.cfg["buttons"]: return
        dlg = ButtonEditor(pin, self.cfg["buttons"][key], self.cfg["channels"], self, self.cfg["order"])
        if dlg.exec():
            if dlg.forget: self.cfg["buttons"].pop(key, None)
            else: self.cfg["buttons"][key] = dlg.result_button()
            self._rebuild_buttons(); self.schedule_save()

    def _on_button(self, pin, pressed):
        key, btns = str(pin), self.cfg["buttons"]
        if key not in btns:                        # a button we haven't seen: add it
            if not pressed: return
            n = len(btns)
            first = [{"type": "mute_mic"}, {"type": "play_pause"}]
            btns[key] = {"name": f"Button {n + 1}", "press": first[n] if n < 2 else {"type": "none"},
                         "hold": {"type": "none"}}
            self._rebuild_buttons(); self.schedule_save()
            self._toast("dot", f"Found a button on D{pin}")
            return
        card = self.btn_cards.get(pin)
        if card: card.set_pressed(pressed)
        data = btns[key]
        has_hold = (data.get("hold") or {}).get("type", "none") != "none"
        if pressed:
            if not has_hold:
                self.run_action(data.get("press")); return
            t = QTimer(self); t.setSingleShot(True); t.timeout.connect(lambda: self._hold_fire(pin))
            t.start(HOLD_MS); self._hold[pin] = [t, False]
        else:
            st = self._hold.pop(pin, None)
            if st:
                st[0].stop()
                if not st[1]: self.run_action(data.get("press"))

    def _hold_fire(self, pin):
        st = self._hold.get(pin)
        if st and not st[1]:
            st[1] = True
            self.run_action(self.cfg["buttons"].get(str(pin), {}).get("hold"))

    def run_action(self, a):
        t = (a or {}).get("type", "none")
        if t == "none": return
        if t == "mute_master" and self.cfg.get("popup") == "windows":
            press_vk(VK_VOLUME_MUTE)          # Windows shows its own mute popup
        elif t in ("mute_mic", "mute_master", "mute_system"):
            self.audio.command("toggle", {"mute_mic": "mic", "mute_master": "master", "mute_system": "system"}[t])
        elif t == "mute_knob":
            i = a.get("knob", 0)
            if not 0 <= i < N: return
            ch = self.cfg["channels"][i]
            m = not self.muted[i]; self.muted[i] = m
            self.cards[i].ring.muted = m; self.cards[i].ring.update()
            self.audio.command("mute", list(ch["targets"]), m, frozenset(self._assigned))
            self._toast(icon_for_targets(ch["targets"]), f"{ch['name']} {'muted' if m else 'on'}", m)
        elif t in ("play_pause", "next", "prev"):
            press_vk({"play_pause": VK_PLAY_PAUSE, "next": VK_NEXT, "prev": VK_PREV}[t])
            self._toast({"play_pause": "play", "next": "next", "prev": "prev"}[t], ACTION_NAMES[t])
        elif t == "keys":
            ok = send_shortcut(a.get("keys", ""))
            self._toast("key", a.get("keys") if ok else "No shortcut set")
        elif t == "open":
            tgt = a.get("target", "")
            try:
                if not tgt: raise ValueError("nothing chosen")
                if IS_WIN: os.startfile(tgt)
                self._toast("open", f"Opening {Path(tgt).stem if not tgt.startswith('http') else tgt}")
            except Exception as e:
                log(f"open {tgt}: {e}"); self._toast("open", "Couldn't open it")
        elif t == "switch_output":
            devs = list_devices(E_RENDER); names = {d[0]: d[1] for d in devs}
            sel = [i for i in a.get("outputs", []) if i in names]
            if not sel:
                self._toast("speaker", "No selected output is plugged in"); return
            cur = current_default_output()
            nxt = sel[(sel.index(cur) + 1) % len(sel)] if cur in sel else sel[0]
            self.audio.command("set_output", nxt)
            self._toast("speaker", f"Output → {names.get(nxt, 'device')}")

    def _on_toggled(self, kind, state):
        icon, name = {"mic": ("mic", "Microphone"), "master": ("speaker", "Speakers"),
                      "system": ("speaker", "System sounds")}[kind]
        if state is None: self._toast(icon, f"{name} not found"); return
        self._toast(icon, f"{name} {'muted' if state else 'on'}", bool(state))

    def _toast(self, icon, text, muted=False):
        if self.cfg.get("popup", "windows") != "off":
            self.hud.show_message(icon, text, muted)

    # --- updates
    def _on_update_result(self, info):
        if isinstance(info, dict) and info.get("url"):
            self._update_info = info
            self._rebuild()                       # re-render so the banner shows

    def _add_update_banner(self, root):
        info = self._update_info
        bar = QFrame()
        c = QColor(C["blue"])
        bar.setStyleSheet(f"QFrame{{background:rgba({c.red()},{c.green()},{c.blue()},0.10);"
                          f"border:1px solid rgba({c.red()},{c.green()},{c.blue()},0.40);border-radius:10px;}}")
        h = QHBoxLayout(bar); h.setContentsMargins(16, 10, 12, 10); h.setSpacing(10)
        dot = QLabel("↑"); dot.setStyleSheet(f"color:{C['blue']};font-size:16px;font-weight:800;background:transparent;")
        h.addWidget(dot)
        self._upd_label = label(f"Update available — version {info['version']}", 13, C["text"], 600)
        h.addWidget(self._upd_label); h.addStretch()
        wn = button("What's new", "link"); wn.clicked.connect(lambda: self._open_url(info.get("page")))
        self._upd_btn = button("Update now", "primary"); self._upd_btn.clicked.connect(self._start_update)
        h.addWidget(wn); h.addWidget(self._upd_btn)
        root.addWidget(bar)

    def _start_update(self):
        info = self._update_info or {}
        if not info.get("url"):
            self._open_url(info.get("page")); return
        self._upd_btn.setEnabled(False); self._upd_btn.setText("Downloading… 0%")
        self._update_dl = UpdateDownloader(info["url"])
        self._update_dl.progress.connect(lambda pct: self._upd_btn.setText(f"Downloading… {pct}%"))
        self._update_dl.done.connect(self._update_ready)
        self._update_dl.start()

    def _update_ready(self, path):
        if not path:
            self._upd_btn.setEnabled(True); self._upd_btn.setText("Retry")
            self._upd_label.setText("Download failed — check your connection, or use “What's new”.")
            return
        try:
            if IS_WIN: os.startfile(path)
            self.quit()                           # let the installer replace us
        except Exception as e:
            log(f"launch installer: {e}")
            self._upd_btn.setEnabled(True); self._upd_btn.setText("Open page")
            self._open_url((self._update_info or {}).get("page"))

    def _open_url(self, url):
        if not url: return
        try:
            if IS_WIN: os.startfile(url)
            else:
                import webbrowser; webbrowser.open(url)
        except Exception as e:
            log(f"open url: {e}")

    def open_settings(self):
        SettingsDialog(self).exec()

    def schedule_save(self):
        self._seen = -1          # re-apply levels with the new settings
        self._save_t.start(400)

    # --- tray
    def _tray_menu(self):
        m = QMenu()
        a1 = QAction("Open deej Studio", m); a1.triggered.connect(self.bring_front)
        a2 = QAction("Settings…", m); a2.triggered.connect(lambda: (self.bring_front(), self.open_settings()))
        a3 = QAction("Quit", m); a3.triggered.connect(self.quit)
        m.addAction(a1); m.addAction(a2); m.addSeparator(); m.addAction(a3)
        self._menu = m
        return m

    def _setup_tray(self):
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setContextMenu(self._tray_menu())
        self.tray.activated.connect(lambda r: self.bring_front()
                                    if r in (QSystemTrayIcon.ActivationReason.Trigger,
                                             QSystemTrayIcon.ActivationReason.DoubleClick) else None)
        self.tray.setToolTip(APP_NAME)
        self.tray.show()

    def bring_front(self):
        self.showNormal(); self.raise_(); self.activateWindow()

    def closeEvent(self, e):
        if getattr(self, "_quitting", False):
            e.accept(); return
        e.ignore(); self.hide()
        if not self.cfg.get("tray_hint_shown"):
            self.tray.showMessage(APP_NAME, "Still running in the tray. Click the icon to open it again.",
                                  QSystemTrayIcon.MessageIcon.Information, 3000)
            self.cfg["tray_hint_shown"] = True; self.schedule_save()

    def quit(self):
        self._quitting = True
        self.serial.stop(); save_config(self.cfg)
        self.hud.hide(); self.tray.hide(); self.close()
        QApplication.quit()


# ─────────────────────────────────────────────────────────────────────────────
#  App-wide look
# ─────────────────────────────────────────────────────────────────────────────
def make_chevron():
    """Small macOS-style chevron used by drop-down menus."""
    path = DATA_DIR / f"chevron_{C['name']}.png"
    px = QPixmap(24, 24); px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(C["sub"]), 2.4); pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin); p.setPen(pen)
    p.drawPolyline([QPointF(6, 9), QPointF(12, 15), QPointF(18, 9)]); p.end()
    px.save(str(path))
    return path.as_posix()


def build_css():
    return f"""
* {{ font-family: {FONT_CSS}; }}
QLabel {{ background: transparent; }}
QLineEdit {{ background:{C['card']}; color:{C['text']}; border:1px solid {C['sep']}; border-radius:10px;
            padding:8px 12px; font-size:14px; selection-background-color:{C['blue']}; }}
QLineEdit:focus {{ border:2px solid {C['blue']}; padding:7px 11px; }}
QSpinBox {{ background:{C['card']}; color:{C['text']}; border:1px solid {C['sep']}; border-radius:8px;
            padding:5px 8px; font-size:13px; }}
QComboBox {{ background:{C['card']}; color:{C['text']}; border:1px solid {C['sep']}; border-radius:8px;
            padding:5px 10px; font-size:13px; }}
QComboBox::drop-down {{ border:none; width:24px; }}
QComboBox::down-arrow {{ image:url({make_chevron()}); width:12px; height:12px; }}
QComboBox QAbstractItemView {{ background:{C['card']}; color:{C['text']}; border:1px solid {C['sep']};
            selection-background-color:{C['blue']}; selection-color:white; outline:none; padding:4px; }}
QListWidget {{ background:transparent; border:none; outline:none; font-size:14px; color:{C['text']}; }}
QListWidget::item {{ padding:9px 10px; border-radius:7px; }}
QListWidget::item:hover {{ background:{C['fill']}; }}
QListWidget::item:selected {{ background:{C['fill']}; }}
QScrollArea {{ background:transparent; }}
QScrollArea > QWidget > QWidget {{ background:transparent; }}
QScrollBar:vertical {{ background:transparent; width:8px; margin:2px; }}
QScrollBar::handle:vertical {{ background:{C['scroll']}; border-radius:3px; min-height:30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background:transparent; }}
QToolTip {{ background:{C['card']}; color:{C['text']}; border:1px solid {C['sep']}; padding:4px 8px; }}
QMenu {{ background:{C['card']}; color:{C['text']}; border:1px solid {C['sep']}; padding:4px; }}
QMenu::item {{ padding:6px 22px; border-radius:5px; }}
QMenu::item:selected {{ background:{C['blue']}; color:white; }}
QMenu::separator {{ height:1px; background:{C['sep']}; margin:4px 8px; }}
QMessageBox {{ background:{C['bg']}; }}
QMessageBox QLabel {{ color:{C['text']}; }}
"""


def apply_app_theme():
    app = QApplication.instance()
    pal = QPalette()
    for role, col in [(QPalette.ColorRole.Window, C["bg"]), (QPalette.ColorRole.WindowText, C["text"]),
                      (QPalette.ColorRole.Base, C["card"]), (QPalette.ColorRole.AlternateBase, C["fill"]),
                      (QPalette.ColorRole.Text, C["text"]), (QPalette.ColorRole.Button, C["btn2"]),
                      (QPalette.ColorRole.ButtonText, C["text"]), (QPalette.ColorRole.Highlight, C["blue"]),
                      (QPalette.ColorRole.HighlightedText, "#FFFFFF"),
                      (QPalette.ColorRole.ToolTipBase, C["card"]), (QPalette.ColorRole.ToolTipText, C["text"]),
                      (QPalette.ColorRole.PlaceholderText, C["ter"])]:
        pal.setColor(role, QColor(col))
    app.setPalette(pal)
    app.setStyleSheet(build_css())


SERVER_NAME = "deej-studio-single-instance"


def main():
    if IS_WIN:
        try: ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception: pass
        # lets the installer see that deej Studio is running and close it before updating
        global _MUTEX
        try: _MUTEX = ctypes.windll.kernel32.CreateMutexW(None, False, "deejStudioMutex")
        except Exception: pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME); app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion"); app.setFont(font(13)); app.setWindowIcon(app_icon())

    # Only one copy at a time — opening it again just shows the existing window.
    sock = QLocalSocket(); sock.connectToServer(SERVER_NAME)
    if sock.waitForConnected(300):
        sock.write(b"show"); sock.flush(); sock.waitForBytesWritten(300); return 0
    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer(); server.listen(SERVER_NAME)

    def excepthook(t, v, tb):
        text = "".join(traceback.format_exception(t, v, tb)); log(text)
        QMessageBox.critical(None, APP_NAME, f"Something went wrong:\n\n{v}\n\nDetails were saved to:\n{LOG_PATH}")
    sys.excepthook = excepthook

    win = MainWindow()
    server.newConnection.connect(lambda: (server.nextPendingConnection(), win.bring_front()))
    if "--tray" not in sys.argv:
        win.show()
    return app.exec()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        fatal_box("deej Studio couldn't start:\n\n" + traceback.format_exc()[-1500:])
        sys.exit(1)
