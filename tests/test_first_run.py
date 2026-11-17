"""首次启动向导与数据库路径处理测试。"""
from __future__ import annotations

import os
import sys
import tempfile
import tkinter as tk
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.theme import THEME
from app.ui.first_run import DatabaseSetupDialog, default_db_path, portable_db_path


class TestDatabaseSetupDialog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()
        THEME.set("light")
        THEME.apply(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def _dialog(self, current: str = "") -> DatabaseSetupDialog:
        return DatabaseSetupDialog(self.root, THEME, current)

    def test_default_and_portable_paths(self):
        self.assertTrue(default_db_path().endswith("data.db"))
        self.assertTrue(portable_db_path().endswith(os.path.join("data", "data.db")))

    def test_folder_input_becomes_db_file(self):
        tmp = tempfile.mkdtemp()
        dlg = self._dialog()
        dlg.path_var.set(tmp)
        dlg._confirm()
        self.assertEqual(dlg.result, os.path.join(tmp, "data.db"))
        self.assertTrue(os.path.isdir(tmp))

    def test_existing_file_kept(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "shared.db")
        with open(path, "wb") as f:
            f.write(b"SQLite format 3\x00")
        dlg = self._dialog()
        dlg.path_var.set(path)
        dlg._confirm()
        self.assertEqual(dlg.result, path)

    def test_cancel_falls_back_to_default(self):
        dlg = self._dialog()
        dlg.path_var.set(r"\\server\share\pm\data.db")
        dlg.cancel()
        self.assertEqual(dlg.result, default_db_path())

    def test_hint_reflects_existing_db(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "data.db")
        with open(path, "wb") as f:
            f.write(b"x" * 2048)
        dlg = self._dialog()
        dlg.path_var.set(path)
        dlg._update_hint()
        self.assertIn("已有数据库", dlg.hint.cget("text"))
        dlg.destroy()

    def test_quoted_path_stripped(self):
        tmp = tempfile.mkdtemp()
        dlg = self._dialog()
        dlg.path_var.set(f'"{os.path.join(tmp, "data.db")}"')
        dlg._confirm()
        self.assertEqual(dlg.result, os.path.join(tmp, "data.db"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
