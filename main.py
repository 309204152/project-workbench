"""程序入口：应用生命周期、登录态切换、主题重建。"""
from __future__ import annotations

import datetime as dt
import os
import sys
import tkinter as tk
import traceback

from app.config import APP_NAME, APP_VERSION, CONFIG, asset_path, user_config_dir
from app.db import DB, DatabaseError
from app.theme import THEME
from app.tray import TrayIcon
from app.ui.login import LoginView
from app.ui.main_window import MainWindow
from app.widgets import alert, confirm, toast


def _enable_dpi_awareness() -> None:
    """Windows 高分屏下避免界面模糊。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def _center(window: tk.Tk, width: int, height: int) -> None:
    sw, sh = window.winfo_screenwidth(), window.winfo_screenheight()
    x = max(0, (sw - width) // 2)
    y = max(0, (sh - height) // 2 - 20)
    window.geometry(f"{width}x{height}+{x}+{y}")


class App:
    def __init__(self) -> None:
        _enable_dpi_awareness()
        self.root = tk.Tk()
        self.root.title(f"{APP_NAME} v{APP_VERSION}")
        self.root.configure(bg="#F4F5F9")
        self.root.minsize(1160, 720)
        try:
            self.root.state("zoomed")
        except tk.TclError:
            _center(self.root, 1360, 860)

        # 图标
        try:
            from app.config import asset_path
            ico = asset_path("app.ico")
            if ico.exists():
                self.root.iconbitmap(default=str(ico))
        except Exception:
            pass

        self.theme = THEME
        self.theme.set(CONFIG.get("theme", "light"))
        self.current_user: dict | None = None
        self.main: MainWindow | None = None
        self.login: LoginView | None = None
        self.tray: TrayIcon | None = None

        self.root.report_callback_exception = self._on_error
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # 启动阶段先把主窗口藏起来：首次运行要弹数据库位置向导，
        # 若主窗口已最大化显示，会把无边框向导盖在下面（旧版本的空白窗问题）。
        self.root.withdraw()
        self._init_db()
        self.show_login()
        self._init_tray()
        self._reveal_window()

    def _reveal_window(self) -> None:
        """初始化完成后显示主窗口并恢复最大化。"""
        try:
            self.root.deiconify()
            self.root.state("zoomed")
        except tk.TclError:
            _center(self.root, 1360, 860)
        try:
            self.root.lift()
            self.root.focus_force()
        except tk.TclError:
            pass

    # ------------------------------------------------------------ 系统托盘
    @property
    def tray_ready(self) -> bool:
        return bool(self.tray and self.tray.ok)

    def _init_tray(self) -> None:
        """创建托盘图标；失败时静默降级为普通窗口。"""
        try:
            ico = asset_path("app.ico")
            tray = TrayIcon(
                f"{APP_NAME} v{APP_VERSION}",
                str(ico) if ico.exists() else None,
            )
            if tray.start():
                self.tray = tray
                self.root.after(200, self._poll_tray)
            else:
                self.tray = None
        except Exception:
            self.tray = None

    def _poll_tray(self) -> None:
        """主线程轮询托盘事件（托盘在自己的线程里跑消息循环）。"""
        if not self.tray_ready:
            return
        for ev in self.tray.pop_events():
            act = ev[0]
            if act == "show":
                self.show_from_tray()
            elif act == "open_folder":
                self._open_data_folder()
            elif act == "quit":
                self.quit_app()
                return
        try:
            self.root.after(150, self._poll_tray)
        except tk.TclError:
            pass

    def hide_to_tray(self) -> None:
        """隐藏主窗口，只留托盘图标继续运行。"""
        if not self.tray_ready:
            # 没有托盘图标就绝不能藏窗口，否则用户找不回来
            alert(self.root, "系统托盘图标未能创建，无法最小化到托盘。",
                  "提示", self.theme)
            return
        self._remember_geometry()
        try:
            self.root.withdraw()
        except tk.TclError:
            pass
        if not CONFIG.get("tray_hint_shown"):
            try:
                self.tray.notify(
                    f"{APP_NAME} 仍在后台运行",
                    "已最小化到系统托盘：双击图标恢复窗口，右键图标可退出程序。"
                    "若任务栏看不到图标，点右下角的 ^ 展开区即可找到。",
                )
                CONFIG.set("tray_hint_shown", True)
            except Exception:
                pass

    def show_from_tray(self) -> None:
        """从托盘恢复主窗口。"""
        try:
            self.root.deiconify()
        except tk.TclError:
            pass
        try:
            self.root.state("zoomed")
        except tk.TclError:
            _center(self.root, 1360, 860)
        try:
            self.root.lift()
            self.root.focus_force()
        except tk.TclError:
            pass

    def _open_data_folder(self) -> None:
        try:
            folder = os.path.dirname(os.path.abspath(str(DB.path)))
            os.startfile(folder)      # type: ignore[attr-defined]
        except Exception as exc:      # noqa: BLE001
            self.show_from_tray()
            alert(self.root, f"无法打开数据文件夹：{exc}", "提示", self.theme)

    def _remember_geometry(self) -> None:
        try:
            if self.root.state() != "zoomed" and self.root.winfo_viewable():
                CONFIG.set("window_geometry", self.root.geometry())
        except Exception:
            pass

    # ------------------------------------------------------------ 启动
    def _ensure_db_config(self):
        """首次启动时引导用户指定数据库位置。"""
        if CONFIG.get("db_configured"):
            return
        try:
            from app.ui.first_run import DatabaseSetupDialog
            self.root.update_idletasks()
            dlg = DatabaseSetupDialog(self.root, self.theme, str(CONFIG.db_path))
            path = dlg.show()
        except Exception:
            path = None
        if path:
            CONFIG.set("db_path", path)
        CONFIG.set("db_configured", True)

    def _init_db(self):
        self._ensure_db_config()
        target = str(CONFIG.db_path)
        try:
            DB.connect(target)
            DB.seed_admin()
        except DatabaseError as exc:
            from app.widgets import alert
            alert(self.root, f"数据库初始化失败：{exc}\n\n程序将尝试使用本机默认位置。",
                  "启动异常", self.theme, "error")
            try:
                DB.connect(str(user_config_dir() / "data.db"))
                DB.seed_admin()
                CONFIG.set("db_path", "")
            except Exception as exc2:
                alert(self.root, f"无法创建数据库：{exc2}\n请检查磁盘权限。",
                      "启动失败", self.theme, "error")
                self.root.destroy()
                raise SystemExit(1)

    # ------------------------------------------------------------ 视图
    def _clear(self):
        for w in self.root.winfo_children():
            try:
                w.destroy()
            except Exception:
                pass

    def show_login(self):
        self.current_user = None
        self.main = None
        self._clear()
        self.theme.set(CONFIG.get("theme", "light"))
        self.theme.apply(self.root)
        self.root.configure(bg=self.theme.c["bg"])
        self.login = LoginView(self.root, self)
        self.login.pack(fill="both", expand=True)

    def on_login(self, user: dict):
        self.current_user = user
        self._clear()
        self.login = None
        self.theme.apply(self.root)
        self.root.configure(bg=self.theme.c["bg"])
        self.main = MainWindow(self.root, self)
        self.main.pack(fill="both", expand=True)
        self.root.title(
            f"{APP_NAME} v{APP_VERSION} — {user.get('display_name') or user.get('username')}"
        )
        toast(self.root, f"欢迎回来，{user.get('display_name') or user.get('username')}",
              "success", self.theme)
        if self.tray_ready:
            self.tray.set_tooltip(
                f"{APP_NAME} v{APP_VERSION} — "
                f"{user.get('display_name') or user.get('username')}")

    def logout(self):
        try:
            DB.log(self.username, "退出登录")
        except Exception:
            pass
        self.current_user = None
        self.show_login()
        self.root.title(f"{APP_NAME} v{APP_VERSION}")
        if self.tray_ready:
            self.tray.set_tooltip(f"{APP_NAME} v{APP_VERSION}")

    def toggle_theme(self, name: str | None = None):
        """切换深色 / 浅色主题并重建界面。"""
        current = CONFIG.get("theme", "light") or "light"
        target = name or ("dark" if current == "light" else "light")
        if target == current:
            return
        CONFIG.set("theme", target)
        self.theme.set(target)
        self.rebuild(toast_msg="已切换为深色主题" if target == "dark" else "已切换为浅色主题")

    def rebuild(self, toast_msg: str | None = None):
        """主题或数据源变更后重建整个界面。"""
        key = self.main.current_key if self.main else "dashboard"
        logged = self.current_user is not None
        self._clear()
        self.theme.set(CONFIG.get("theme", "light"))
        self.theme.apply(self.root)
        self.root.configure(bg=self.theme.c["bg"])
        if logged:
            self.main = MainWindow(self.root, self)
            self.main.pack(fill="both", expand=True)
            self.main.navigate(key)
            if toast_msg:
                toast(self.root, toast_msg, "success", self.theme)
        else:
            self.show_login()

    # ------------------------------------------------------------ 代理
    @property
    def uid(self) -> int:
        return int((self.current_user or {}).get("id") or 0)

    @property
    def username(self) -> str:
        return (self.current_user or {}).get("username") or ""

    @property
    def is_admin(self) -> bool:
        return (self.current_user or {}).get("role") == "admin"

    def navigate(self, key: str):
        if self.main:
            self.main.navigate(key)

    def notify_data_changed(self):
        """数据变动后让仪表盘等页面下次进入时刷新。"""
        if not self.main:
            return
        for key in ("dashboard",):
            page = self.main._pages.get(key)
            if page and key != self.main.current_key:
                try:
                    page.refresh()
                except Exception:
                    pass

    # ------------------------------------------------------------ 异常
    def _on_error(self, exc_type, exc_value, exc_tb):
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            log = user_config_dir() / "error.log"
            with open(log, "a", encoding="utf-8") as f:
                f.write(f"\n[{dt.datetime.now():%Y-%m-%d %H:%M:%S}]\n{text}\n")
        except Exception:
            pass
        from app.widgets import alert
        try:
            alert(self.root, f"操作出现异常：{exc_value}", "程序异常", self.theme, "error")
        except Exception:
            pass

    def _on_close(self):
        """点窗口关闭按钮：默认收进托盘，可在设置里改为直接退出。"""
        if self.tray_ready and CONFIG.get("minimize_to_tray", True):
            self.hide_to_tray()
            return
        self.quit_app()

    def quit_app(self, ask: bool = False):
        """真正退出程序：移除托盘图标、关闭数据库、销毁窗口。"""
        if ask:
            self.show_from_tray()
            if not confirm(self.root, "退出程序", "确定要退出程序吗？",
                           self.theme, "退出"):
                return
        self._remember_geometry()
        try:
            DB.close()
        except Exception:
            pass
        try:
            if self.tray:
                self.tray.stop()
        except Exception:
            pass
        self.tray = None
        try:
            self.root.destroy()
        except Exception:
            pass


def main():
    try:
        app = App()
    except SystemExit:
        raise
    except Exception:
        # mainloop 之前的异常不会走 report_callback_exception，这里兜底写日志
        text = traceback.format_exc()
        log = user_config_dir() / "error.log"
        try:
            with open(log, "a", encoding="utf-8") as f:
                f.write(f"\n[{dt.datetime.now():%Y-%m-%d %H:%M:%S}] 启动失败\n{text}\n")
        except Exception:
            pass
        try:
            import tkinter.messagebox as mb
            mb.showerror(
                "启动失败",
                f"程序启动时出错，详细信息已写入日志：\n{log}\n\n"
                f"{text.strip().splitlines()[-1]}",
            )
        except Exception:
            pass
        raise SystemExit(1)
    app.root.mainloop()


if __name__ == "__main__":
    main()
