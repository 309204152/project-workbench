"""启动流程自检：跳首启向导自动确认，验证登录界面是否正常渲染。

用法：python scripts/verify_startup.py [--shot 输出图片路径]
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 自检脚本使用临时配置，避免覆盖用户真实的 config.json
os.environ.setdefault(
    "PM_CONFIG_FILE",
    str(Path(tempfile.mkdtemp(prefix="pm_cfg_")) / "config.json"),
)

from app.config import CONFIG  # noqa: E402

# 数据库也指向临时文件，绝不触碰用户真实 data.db
_TMP_DB = Path(tempfile.mkdtemp(prefix="pm_start_db_")) / "data.db"
CONFIG.set("db_path", str(_TMP_DB))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shot", default=str(ROOT / "_debug_login.png"))
    args = ap.parse_args()

    import app.ui.first_run as fr

    # 向导的「默认位置」也指向临时库，避免自检写入用户真实数据
    fr.default_db_path = lambda: _TMP_DB  # type: ignore[assignment]

    # 让向导自动选择默认位置，模拟用户点击「开始使用」
    def auto_show(self):
        self._fit_height()
        self._bring_to_front()
        self.update()
        time.sleep(0.4)
        path = str(fr.default_db_path())
        self.result = path
        self.destroy()
        return path

    fr.DatabaseSetupDialog.show = auto_show  # type: ignore[method-assign]

    import main as main_mod

    app = main_mod.App()
    report: dict[str, object] = {}

    def check():
        r = app.root
        report["state"] = r.state()
        report["viewable"] = r.winfo_viewable()
        report["size"] = f"{r.winfo_width()}x{r.winfo_height()}"
        report["children"] = [w.winfo_class() for w in r.winfo_children()]
        login = app.login
        report["login_mapped"] = bool(login and login.winfo_ismapped())
        report["login_size"] = f"{login.winfo_width()}x{login.winfo_height()}" if login else "-"
        report["login_children"] = len(login.winfo_children()) if login else 0
        report["db_path"] = str(main_mod.CONFIG.db_path)
        report["db_exists"] = main_mod.CONFIG.db_path.exists()
        try:
            report["user_count"] = main_mod.DB.user_count()
        except Exception as exc:  # noqa: BLE001
            report["user_count"] = f"ERR {exc}"

        try:
            from PIL import ImageGrab
            ImageGrab.grab(all_screens=True).save(args.shot)
            report["shot"] = args.shot
        except Exception as exc:  # noqa: BLE001
            report["shot"] = f"ERR {exc}"

        for k, v in report.items():
            print(f"{k}: {v}")
        r.after(300, r.destroy)

    app.root.after(1400, check)
    app.root.mainloop()

    ok = bool(report.get("login_mapped")) and int(report.get("login_children") or 0) >= 2
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
