"""打包环境自检：确认 PyInstaller 打出的 EXE 里 openpyxl / Pillow 可用。

仅用于发布前验证，不参与主程序。
"""
import tempfile
from pathlib import Path

OUT = Path(tempfile.gettempdir()) / "pm_pack_result.txt"

lines = []
try:
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill

    wb = Workbook()
    ws = wb.active
    ws["A1"] = "中文标题"
    ws["B2"] = 12345.67
    ws["C3"] = "已完成"
    ws["C3"].fill = PatternFill("solid", fgColor="FF5B5BD6")
    xlsx = Path(tempfile.gettempdir()) / "pm_pack_test.xlsx"
    wb.save(xlsx)
    lines.append(f"openpyxl OK {xlsx.stat().st_size}")

    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (600, 200), "#FFFFFF")
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 28)
    d.text((20, 40), "甘特图导出测试 中文", font=font, fill="#1B1F2A")
    d.rounded_rectangle([20, 120, 400, 160], radius=8, fill="#5B5BD6")
    png = Path(tempfile.gettempdir()) / "pm_pack_test.png"
    img.save(png)
    pdf = Path(tempfile.gettempdir()) / "pm_pack_test.pdf"
    img.save(pdf, "PDF", resolution=200.0)
    lines.append(f"PIL OK png={png.stat().st_size} pdf={pdf.stat().st_size}")
except Exception as exc:  # noqa: BLE001
    import traceback
    lines.append("FAIL " + repr(exc))
    lines.append(traceback.format_exc())

OUT.write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
