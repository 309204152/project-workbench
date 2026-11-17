"""Windows 系统托盘图标。

用 ctypes 直接调用 Shell_NotifyIcon，不引入额外第三方依赖，
打包体积不变、不会有隐藏依赖的问题。

托盘线程自己跑一套 Win32 消息循环，点击事件放进队列，
由主线程（Tk）用 after 轮询取出执行，避免跨线程操作 Tk 控件。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import queue
import threading
from pathlib import Path

# ------------------------------------------------------------------ 常量
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_APP = 0x8000
WM_TRAY = WM_APP + 20

WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205

NIM_ADD = 0
NIM_MODIFY = 1
NIM_DELETE = 2

NIF_MESSAGE = 0x01
NIF_ICON = 0x02
NIF_TIP = 0x04
NIF_INFO = 0x10

MF_STRING = 0x0000
MF_SEPARATOR = 0x0800
MF_GRAYED = 0x0001
TPM_RETURNCMD = 0x0100
TPM_RIGHTBUTTON = 0x0002

NIIF_INFO = 0x00000001
NIIF_NOSOUND = 0x00000010

IDI_APPLICATION = 32512
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
LR_DEFAULTSIZE = 0x0040

CS_VREDRAW = 0x0001
CS_HREDRAW = 0x0002

CMD_SHOW = 1
CMD_OPEN_FOLDER = 2
CMD_LOGOUT = 3
CMD_QUIT = 4

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(
    LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM
)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wt.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE),
        ("hIcon", wt.HICON),
        ("hCursor", wt.HANDLE),
        ("hbrBackground", wt.HBRUSH),
        ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR),
    ]


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wt.DWORD),
        ("Data2", wt.WORD),
        ("Data3", wt.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class NOTIFYICONDATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("hWnd", wt.HWND),
        ("uID", wt.UINT),
        ("uFlags", wt.UINT),
        ("uCallbackMessage", wt.UINT),
        ("hIcon", wt.HICON),
        ("szTip", wt.WCHAR * 128),
        ("dwState", wt.DWORD),
        ("dwStateMask", wt.DWORD),
        ("szInfo", wt.WCHAR * 256),
        ("uVersion", wt.UINT),
        ("szInfoTitle", wt.WCHAR * 64),
        ("dwInfoFlags", wt.DWORD),
        ("guidItem", GUID),
        ("hBalloonIcon", wt.HICON),
    ]


def _declare_prototypes() -> None:
    """声明 Win32 函数原型。

    64 位下句柄是 8 字节，若不声明 argtypes，ctypes 会按 c_int(4 字节)
    传参导致句柄被截断；DefWindowProcW 的 LPARAM 是无符号大数，声明成
    有符号整数会抛 OverflowError。
    """
    u = ctypes.windll.user32
    u.DefWindowProcW.argtypes = [ctypes.c_void_p, wt.UINT,
                                 ctypes.c_void_p, ctypes.c_void_p]
    u.DefWindowProcW.restype = LRESULT
    u.CreateWindowExW.argtypes = [
        wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ]
    u.CreateWindowExW.restype = ctypes.c_void_p
    u.DestroyWindow.argtypes = [ctypes.c_void_p]
    u.DestroyIcon.argtypes = [ctypes.c_void_p]
    u.PostMessageW.argtypes = [ctypes.c_void_p, wt.UINT,
                               ctypes.c_void_p, ctypes.c_void_p]
    u.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    u.LoadImageW.argtypes = [ctypes.c_void_p, wt.LPCWSTR, wt.UINT,
                             ctypes.c_int, ctypes.c_int, wt.UINT]
    u.LoadImageW.restype = ctypes.c_void_p
    u.LoadIconW.argtypes = [ctypes.c_void_p, wt.LPCWSTR]
    u.LoadIconW.restype = ctypes.c_void_p
    u.TrackPopupMenu.argtypes = [ctypes.c_void_p, wt.UINT, ctypes.c_int,
                                 ctypes.c_int, ctypes.c_int,
                                 ctypes.c_void_p, ctypes.c_void_p]
    u.TrackPopupMenu.restype = ctypes.c_int
    u.AppendMenuW.argtypes = [ctypes.c_void_p, wt.UINT, ctypes.c_void_p,
                              wt.LPCWSTR]
    u.CreatePopupMenu.restype = ctypes.c_void_p
    u.DestroyMenu.argtypes = [ctypes.c_void_p]
    u.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), ctypes.c_void_p,
                              wt.UINT, wt.UINT]
    u.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
    u.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
    u.DispatchMessageW.restype = LRESULT
    s = ctypes.windll.shell32
    s.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.POINTER(NOTIFYICONDATA)]
    s.Shell_NotifyIconW.restype = wt.BOOL


try:
    _declare_prototypes()
except Exception:      # 非 Windows 环境仅用于导入时不报错
    pass


class TrayIcon:
    """系统托盘图标。

    events: 主线程用 pop_events() 取出的事件，元素形如
            ("show",) / ("open_folder",) / ("logout",) / ("quit",)
    """
    def __init__(self, tooltip: str = "", icon_path: str | Path | None = None):
        self.tooltip = tooltip[:120]
        self.icon_path = str(icon_path) if icon_path else ""
        self._events: queue.Queue = queue.Queue()
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None
        self._hwnd: int = 0
        self._hicon: int = 0
        self._nid: NOTIFYICONDATA | None = None
        self._menu_items: list[tuple[int, str]] = []
        self.ok = False
        self.error = ""

    # -------------------------------------------------------------- 生命周期
    def start(self, menu_items: list[tuple[int, str]] | None = None) -> bool:
        """创建托盘图标。menu_items 为 [(命令 ID, 文字)]，None 表示分隔线。"""
        self._menu_items = menu_items or [
            (CMD_SHOW, "显示主界面"),
            (CMD_OPEN_FOLDER, "打开数据文件夹"),
            (CMD_LOGOUT, "退出登录"),
            (-1, ""),
            (CMD_QUIT, "退出程序"),
        ]
        self._thread = threading.Thread(target=self._run, name="tray", daemon=True)
        self._thread.start()
        self._ready.wait(2.0)
        return self.ok

    def stop(self) -> None:
        """移除图标并结束托盘线程。"""
        try:
            if self._hwnd:
                ctypes.windll.user32.PostMessageW(self._hwnd, WM_CLOSE, 0, 0)
        except Exception:
            pass
        th = self._thread
        if th is not None and th.is_alive():
            th.join(1.5)
        self.ok = False

    # -------------------------------------------------------------- 事件
    def pop_events(self) -> list[tuple]:
        out = []
        while True:
            try:
                out.append(self._events.get_nowait())
            except queue.Empty:
                break
        return out

    def notify(self, title: str, text: str, info_flags: int = NIIF_INFO) -> None:
        """弹出气泡通知（Win10+ 会显示为通知卡片）。"""
        if not self.ok or self._nid is None:
            return
        try:
            nid = NOTIFYICONDATA()
            ctypes.memmove(ctypes.byref(nid), ctypes.byref(self._nid),
                           ctypes.sizeof(NOTIFYICONDATA))
            nid.uFlags = NIF_INFO
            nid.szInfo = text[:250]
            nid.szInfoTitle = title[:60]
            nid.dwInfoFlags = info_flags
            nid.uVersion = 6000          # 气泡停留 6 秒
            ctypes.windll.shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))
        except Exception:
            pass

    def set_tooltip(self, text: str) -> None:
        self.tooltip = text[:120]
        if not self.ok or self._nid is None:
            return
        try:
            nid = NOTIFYICONDATA()
            ctypes.memmove(ctypes.byref(nid), ctypes.byref(self._nid),
                           ctypes.sizeof(NOTIFYICONDATA))
            nid.uFlags = NIF_TIP
            nid.szTip = self.tooltip
            ctypes.windll.shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))
        except Exception:
            pass

    # -------------------------------------------------------------- 内部
    def _load_icon(self) -> int:
        user32 = ctypes.windll.user32
        if self.icon_path and Path(self.icon_path).exists():
            h = user32.LoadImageW(None, self.icon_path, IMAGE_ICON, 0, 0,
                                  LR_LOADFROMFILE | LR_DEFAULTSIZE)
            if h:
                return h
        res = ctypes.cast(ctypes.c_void_p(IDI_APPLICATION), wt.LPCWSTR)
        return user32.LoadIconW(None, res)

    def _run(self) -> None:
        try:
            self._create_window()
        except Exception as exc:                      # noqa: BLE001
            self.error = str(exc)
            self._ready.set()
            return
        self._ready.set()
        try:
            self._message_loop()
        finally:
            self._cleanup()

    def _create_window(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        hinst = kernel32.GetModuleHandleW(None)

        self._proc = WNDPROC(self._wnd_proc)          # 必须持有引用，防止被回收
        cls_name = f"PMTrayWnd_{id(self)}"
        wc = WNDCLASSW()
        wc.style = CS_VREDRAW | CS_HREDRAW
        wc.lpfnWndProc = self._proc
        wc.hInstance = hinst
        wc.hIcon = 0
        wc.hCursor = 0
        wc.hbrBackground = 0
        wc.lpszMenuName = None
        wc.lpszClassName = cls_name
        if not user32.RegisterClassW(ctypes.byref(wc)):
            err = kernel32.GetLastError()
            if err not in (1410,):                    # 1410 = 类已存在
                raise OSError(f"RegisterClass 失败，错误码 {err}")

        hwnd = user32.CreateWindowExW(
            0, cls_name, "PMTray", 0, 0, 0, 0, 0, 0, 0, hinst, None
        )
        if not hwnd:
            raise OSError("创建托盘消息窗口失败")
        self._hwnd = hwnd

        self._hicon = self._load_icon()
        nid = NOTIFYICONDATA()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATA)
        nid.hWnd = hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self._hicon
        nid.szTip = self.tooltip
        if not ctypes.windll.shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)):
            raise OSError("无法在托盘创建图标（可能被系统策略禁用）")
        self._nid = nid
        self.ok = True

    def _message_loop(self) -> None:
        msg = wt.MSG()
        user32 = ctypes.windll.user32
        while True:
            ret = user32.GetMessageW(ctypes.byref(msg), 0, 0, 0)
            if ret in (0, -1):
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _cleanup(self) -> None:
        try:
            if self._nid is not None:
                ctypes.windll.shell32.Shell_NotifyIconW(
                    NIM_DELETE, ctypes.byref(self._nid))
        except Exception:
            pass
        try:
            if self._hicon:
                ctypes.windll.user32.DestroyIcon(self._hicon)
        except Exception:
            pass
        try:
            if self._hwnd:
                ctypes.windll.user32.DestroyWindow(self._hwnd)
        except Exception:
            pass
        self.ok = False

    # -------------------------------------------------------------- 窗口过程
    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_TRAY:
                event = (lparam & 0xFFFF)
                if event in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                    self._events.put(("show",))
                elif event == WM_RBUTTONUP:
                    self._show_menu(hwnd)
                return 0
            if msg == WM_CLOSE:
                ctypes.windll.user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                ctypes.windll.user32.PostQuitMessage(0)
                return 0
        except Exception:
            pass
        return ctypes.windll.user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _show_menu(self, hwnd: int) -> None:
        """弹出原生右键菜单；TrackPopupMenu 会阻塞到菜单关闭，此时在托盘线程里。"""
        user32 = ctypes.windll.user32
        menu = user32.CreatePopupMenu()
        if not menu:
            return
        try:
            for cmd, text in self._menu_items:
                if cmd < 0:
                    user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
                else:
                    user32.AppendMenuW(menu, MF_STRING, cmd, text)
            pt = wt.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            # 必须先置前台，否则菜单点外面不会消失（Win32 已知行为）
            user32.SetForegroundWindow(hwnd)
            cmd = user32.TrackPopupMenu(
                menu, TPM_RETURNCMD | TPM_RIGHTBUTTON,
                pt.x, pt.y, 0, hwnd, None,
            )
            if cmd:
                names = {
                    CMD_SHOW: "show",
                    CMD_OPEN_FOLDER: "open_folder",
                    CMD_LOGOUT: "logout",
                    CMD_QUIT: "quit",
                }
                ev = names.get(cmd)
                if ev:
                    self._events.put((ev,))
            user32.PostMessageW(hwnd, 0, 0, 0)        # 让菜单残影正确刷新
        finally:
            user32.DestroyMenu(menu)
