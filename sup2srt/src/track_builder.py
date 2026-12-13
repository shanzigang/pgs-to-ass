"""
track_builder.py — 重叠感知的"轨道"提取 (ASS 特效还原输出专用)。

SRT 管线 (converter.group_cues) 把显示流串行化为不重叠的 Cue, 无法表达
特效字幕中常见的同屏多对象与时间轴重叠 (实测《黄海》样例: 974 条轨道,
最大同屏 2 对象, 213 个显示集含 >=2 对象)。本模块改为按 object_id 追踪
每条字幕对象的生存期 (轨道):

  - 轨道之间天然允许时间重叠;
  - 轨道内位置/裁剪跳变拆分为多个片段 (Segment), 每段独立输出事件;
  - 对象内容 (RLE) 按 MD5 判定: 相同内容重复下发不打断轨道;
    **同尺寸**重定义视为淡入/淡出或动画 (保持轨道打开, 逐帧记录内容),
    **变尺寸**重定义才视为内容被替换 (旧轨道关闭, 下次列出时重开);
  - 每个片段记录 frames=[(ds_idx, defn)] —— 该片段覆盖的每个显示集上
    实际生效的对象定义, 供下游逐帧取调色板算平均 alpha, 还原淡入淡出。

只读解析结果, 不修改 display_sets。
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Optional

MIN_DURATION_MS = 200      # 与 SRT 管线一致的最短显示时长
UNCLOSED_TAIL_MS = 2000    # 文件结束仍未关闭的轨道: 尾部宽限


@dataclass
class Segment:
    """轨道内位置不变的一段连续显示。"""
    start_ms: int
    end_ms: Optional[int]        # None = 文件结束仍未关闭
    x: int
    y: int
    crop: Optional[tuple]        # (x, y, w, h) 或 None
    set_idxs: list = field(default_factory=list)   # 覆盖的显示集下标
    frames: list = field(default_factory=list)     # [(ds_idx, defn)] 逐显示集内容


@dataclass
class Track:
    """一个字幕对象 (object_id) 的完整生存期。"""
    obj_id: int
    start_ms: int
    end_ms: Optional[int]
    width: int
    height: int
    rle_md5: str
    defn: dict                   # {"w","h","rle":bytes,"md5","dsi"} 引用 (代表帧)
    def_dsi: int = -1            # 对象定义 (ODS) 所在的显示集下标
    segments: list = field(default_factory=list)   # list[Segment]


class _OpenTrack:
    """构建中的轨道 (内部用)。"""
    __slots__ = ("obj_id", "start_ms", "last_ms", "width", "height",
                 "md5", "defn", "def_dsi", "segments")

    def __init__(self, obj_id, start_ms, defn):
        self.obj_id = obj_id
        self.start_ms = start_ms
        self.last_ms = start_ms
        self.width = defn["w"]
        self.height = defn["h"]
        self.md5 = defn["md5"]
        self.defn = defn
        self.def_dsi = defn.get("dsi", -1)
        self.segments = []   # list[dict]: start_ms/x/y/crop/set_idxs/frames/end_ms


def build_tracks(display_sets: list) -> tuple:
    """显示集流 -> (tracks, defs)。

    tracks: list[Track], 按首次出现排序 (含 EOF 未关闭轨道)。
    defs:   dict[object_id] -> {"w","h","rle":bytes,"md5","dsi"} 最终对象定义。
    """
    defs: dict = {}
    active: dict = {}
    tracks: list = []

    def _finish(st: _OpenTrack, end_ms: Optional[int]):
        segs = st.segments
        for i, s in enumerate(segs):
            s["end_ms"] = (segs[i + 1]["start_ms"] if i + 1 < len(segs)
                           else end_ms)
        tracks.append(Track(
            obj_id=st.obj_id, start_ms=st.start_ms, end_ms=end_ms,
            width=st.width, height=st.height, rle_md5=st.md5, defn=st.defn,
            def_dsi=st.def_dsi,
            segments=[Segment(start_ms=s["start_ms"], end_ms=s["end_ms"],
                              x=s["x"], y=s["y"], crop=s["crop"],
                              set_idxs=s["set_idxs"], frames=s["frames"])
                      for s in segs],
        ))

    for di, ds in enumerate(display_sets):
        # 1) 对象定义更新 (ODS; 解析器已合并同 ds 内分片)
        for ods in ds.objects:
            rid = ods.object_id
            if ods.is_first:
                blob = bytes(ods.rle)
                md5 = hashlib.md5(blob).hexdigest()
                old = defs.get(rid)
                if old is not None and old["md5"] != md5:
                    st = active.get(rid)
                    if st is not None:
                        if (ods.width, ods.height) == (st.width, st.height):
                            # 同尺寸重定义 = 淡入/淡出/动画: 保持轨道打开,
                            # 仅切换内容指针 (逐帧 frames 会记录新定义)。
                            pass
                        else:
                            # 尺寸变化 = 内容被替换: 旧轨道终止于重定义时刻
                            active.pop(rid, None)
                            _finish(st, max(ds.pts // 90,
                                            st.start_ms + MIN_DURATION_MS))
                defs[rid] = {"w": ods.width, "h": ods.height,
                             "rle": blob, "md5": md5, "dsi": di}
                # 打开中的轨道切换到新定义 (若有)
                st = active.get(rid)
                if st is not None:
                    st.defn = defs[rid]
            else:
                old = defs.get(rid)
                if old is not None:
                    old["rle"] += bytes(ods.rle)

        # 2) PCS: 列出即显示, 未列出即关闭
        pcs = ds.pcs
        if pcs is None:
            continue
        t_ms = ds.pts // 90
        listed: dict = {}
        for o in pcs.objects:
            if o.object_id not in listed:
                listed[o.object_id] = o

        for rid in list(active.keys()):
            if rid not in listed:
                st = active.pop(rid)
                _finish(st, max(t_ms, st.start_ms + MIN_DURATION_MS))

        for rid, o in listed.items():
            d = defs.get(rid)
            if d is None or d["w"] <= 0 or d["h"] <= 0:
                continue
            st = active.get(rid)
            if st is None:
                st = _OpenTrack(rid, t_ms, d)
                active[rid] = st
            # 位置或裁剪跳变 -> 新片段
            last = st.segments[-1] if st.segments else None
            if (last is not None
                    and (last["x"], last["y"], last["crop"]) == (o.x, o.y, o.crop)):
                last["set_idxs"].append(di)
                last["frames"].append((di, st.defn))
            else:
                st.segments.append({"start_ms": t_ms, "x": o.x, "y": o.y,
                                    "crop": o.crop, "set_idxs": [di],
                                    "frames": [(di, st.defn)]})
            st.last_ms = t_ms

    # EOF: 关闭所有未闭合轨道
    for st in list(active.values()):
        _finish(st, max(st.last_ms + UNCLOSED_TAIL_MS,
                        st.start_ms + MIN_DURATION_MS))
    active.clear()
    return tracks, defs