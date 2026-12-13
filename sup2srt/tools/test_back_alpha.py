"""单元测试: back_alpha 写入 BackColour 的 AA 字节 + 节顺序回归。"""
import os
import tempfile

from src.ass_writer import AssStyle, AssEvent, write_ass

st = AssStyle(name="S0", fontname="Microsoft YaHei", fontsize=40,
              primary=(255, 255, 255), outline=(0, 0, 0),
              back=(232, 232, 232), back_alpha=131, border_style=4)
st2 = AssStyle(name="S1", fontname="Arial", fontsize=30,
               primary=(255, 255, 0), outline=(0, 0, 0),
               back=(16, 16, 16), back_alpha=0, border_style=4)
ev = AssEvent(start_ms=0, end_ms=1000, text="测试\n第二行", style="S0",
              cx=960, cy=540)
ev2 = AssEvent(start_ms=1000, end_ms=2000, text="opaque box", style="S1",
               cx=100, cy=100)
p = os.path.join(tempfile.gettempdir(), "t_alpha.ass")
write_ass([ev, ev2], [st, st2], p, 1920, 1080)
lines = open(p, "rb").read().decode("utf-8-sig").split("\r\n")
style_lines = [l for l in lines if l.startswith("Style:")]
ev_idx = lines.index("[Events]")
st_idx = min(i for i, l in enumerate(lines) if l.startswith("Style:"))
print("节顺序: [V4+ Styles]@%d Style@%d [Events]@%d" % (
    lines.index("[V4+ Styles]"), st_idx, ev_idx))
assert lines.index("[V4+ Styles]") < st_idx < ev_idx
for l in style_lines:
    print(l)
assert "&H83E8E8E8" in style_lines[0], "半透明底块 AA 应为 0x83"
assert "&H00101010" in style_lines[1], "不透明底块 AA 应为 0x00"
print("PASS")