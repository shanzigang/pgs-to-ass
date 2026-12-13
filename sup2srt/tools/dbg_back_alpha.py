"""调试: 与 test_back_alpha.py 相同运行方式下检查模块与输出。"""
import os
import sys
import tempfile

import src.ass_writer as m
print("module file:", m.__file__)
print("cwd:", os.getcwd())
print("sys.path[0:3]:", sys.path[0:3])

import inspect
src_txt = inspect.getsource(m.write_ass)
print("has flatten code:", "flat.extend" in src_txt)

from src.ass_writer import AssStyle, AssEvent, write_ass

st = AssStyle(name="S0", fontname="Microsoft YaHei", fontsize=40,
              primary=(255, 255, 255), outline=(0, 0, 0),
              back=(232, 232, 232), back_alpha=131, border_style=4)
ev = AssEvent(start_ms=0, end_ms=1000, text="t", style="S0", cx=960, cy=540)
p = os.path.join(tempfile.gettempdir(), "t_dbg2.ass")
write_ass([ev], [st], p, 1920, 1080)
raw = open(p, "rb").read()
print("CRLF count:", raw.count(b"\r\n"),
      "LF-only:", raw.count(b"\n") - raw.count(b"\r\n"))
txt = raw.decode("utf-8-sig")
lines = txt.split("\r\n")
print("n lines:", len(lines))
print("has [Events] element:", "[Events]" in lines)
for i, l in enumerate(lines[:14]):
    print(i, repr(l[:80]))