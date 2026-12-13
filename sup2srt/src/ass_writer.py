r"""
ass_writer.py — ASS (SubStation Alpha v4+) 文档写出。

sup2srt 的 ASS 输出使用 V4+ 风格库 + 逐事件 \pos/\an5/\fad 覆盖标签:
  - PlayRes 固定为字幕源帧尺寸 (如 1920x1080), 坐标即像素坐标;
  - 每事件一个 Style (字号/颜色/底色按内容定制), 事件用 \an5 (中心对齐)
    + \pos(cx,cy) 精确定位, 还原 PGS 的绝对位置;
  - BorderStyle=4 + BackColour 还原底块 (背景框), BackColour 的 AA 字节
    携带 PGS 调色板 alpha (半透明底块);
  - \fad(t1,t2,t3) 还原淡入淡出。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class AssStyle:
    name: str
    fontname: str
    fontsize: int
    primary: tuple          # (r, g, b) 文字颜色
    outline: tuple          # (r, g, b) 描边颜色
    back: Optional[tuple]   # (r, g, b) 底色; None = 无底块
    back_alpha: int = 0     # BackColour 的 AA 字节 (ASS: 0=不透明, 255=全透明)
    border_style: int = 1   # 1 = 描边+阴影, 4 = 背景框
    outline_w: float = 1.5
    shadow: float = 0.0
    primary_alpha: int = 0  # PrimaryColour 的 AA 字节 (0=不透明, 255=全透明);
                            # \p1 矢量填充用它还原 PGS 调色板 alpha
    angle: float = 0.0      # Style 级倾角 (度, 逆时针为正); 兼容不认 \frz 的渲染器


@dataclass
class AssEvent:
    start_ms: int
    end_ms: int
    text: str               # 可含 "\n" (写出时转 \N)
    style: str              # Style 名
    cx: int                 # \an5 中心坐标 (画面像素)
    cy: int
    fade: Optional[tuple] = None   # (t1, t2, t3) 毫秒; None = 无淡变
    layer: int = 0
    tags: Optional[str] = None     # 覆盖默认 "\an5\pos(cx,cy)";
                                   # \p1 绘图事件用 "\an7\pos(x,y)\p1" 等


def fmt_ass_time(ms: int) -> str:
    if ms < 0:
        ms = 0
    h = ms // 3_600_000
    ms %= 3_600_000
    m = ms // 60_000
    ms %= 60_000
    s = ms // 1000
    cs = (ms % 1000) // 10
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def ass_color(rgb, alpha: int = 0) -> str:
    """(r,g,b) -> ASS &HAABBGGRR 格式 (默认不透明)。"""
    r, g, b = (max(0, min(255, int(v))) for v in rgb)
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"


def sanitize_text(text: str) -> str:
    r"""OCR 文本里的 {} 会被 ASS 当作覆盖标签, 替换为圆括号; 换行转 \N。"""
    return (text.replace("{", "(").replace("}", ")")
                .replace("\r\n", "\n").replace("\r", "\n")
                .replace("\n", "\\N"))


_STYLE_FORMAT = ("Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
                 "OutlineColour, BackColour, Bold, Italic, Underline, "
                 "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, "
                 "Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding")

_HEADER = """[Script Info]
Title: {title}
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
PlayResX: {play_x}
PlayResY: {play_y}

[V4+ Styles]
Format: {_style_format}"""

_EVENTS_HEADER = """[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"""


def write_ass(events: list, styles: list, path: str,
              play_x: int, play_y: int, title: str = "sup2srt ASS") -> None:
    """写出 ASS 文档 (utf-8-sig + CRLF, 与 SRT 写出保持一致的编码策略)。"""
    lines = [_HEADER.format(title=title, play_x=play_x, play_y=play_y,
                            _style_format=_STYLE_FORMAT)]
    for st in styles:
        back = (ass_color(st.back, st.back_alpha) if st.back
                else "&H00000000")
        lines.append(
            f"Style: {st.name},{st.fontname},{st.fontsize},"
            f"{ass_color(st.primary, st.primary_alpha)},"
            f"{ass_color(st.primary, st.primary_alpha)},"
            f"{ass_color(st.outline)},{back},0,0,0,0,100,100,0,{st.angle:g},"
            f"{st.border_style},{st.outline_w:g},{st.shadow:g},2,0,0,0,1")
    lines.append("")
    lines.append(_EVENTS_HEADER)
    for ev in events:
        tags = ev.tags if ev.tags is not None else f"\\an5\\pos({ev.cx},{ev.cy})"
        if ev.fade:
            t1, t2, t3 = ev.fade
            tags += f"\\fad({int(t1)},{int(t2)},{int(t3)})"
        lines.append(
            f"Dialogue: {ev.layer},{fmt_ass_time(ev.start_ms)},"
            f"{fmt_ass_time(ev.end_ms)},{ev.style},,0,0,0,,"
            f"{{{tags}}}{sanitize_text(ev.text)}")
    # 模板 (_HEADER/_EVENTS_HEADER) 内嵌 \n: 先展平再统一 CRLF,
    # 避免生成 LF/CRLF 混合行尾的文件 (部分播放器解析异常)。
    flat: list = []
    for part in lines:
        flat.extend(part.split("\n"))
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        f.write("\r\n".join(flat) + "\r\n")