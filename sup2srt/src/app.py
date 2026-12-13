"""
app.py — SUP / VobSub → SRT / ASS 字幕转换工具入口 (GUI + CLI 二合一)。

支持格式:
  蓝光 PGS 字幕    .sup
  DVD VobSub 字幕  .idx + .sub (只给其中一个也可以: 有 .idx 时以索引时间为准;
                   仅有 .sub 时按 PES 时间戳分组字幕)

输出格式:
  SRT  纯文本字幕 (默认, 所有输入类型均支持)
  ASS  特效还原字幕 (位置/颜色/底块/淡入淡出; 仅 .sup, VobSub 自动回退 SRT)

用法:
  双击运行 / 无参数启动        -> 打开图形界面
  sup2srt.exe 文件.sup ...    -> 命令行模式 (支持多个输入文件或目录)

命令行选项:
  -o, --output PATH   输出 .srt/.ass 文件或目录 (默认与输入同名同目录)
  -f, --format FMT    输出格式: srt(默认) 或 ass (特效还原)
  --min-score F       OCR 置信度阈值 (0~1, 默认 0.5)
  --lang L            字幕语言: zh(中/英/日, 默认) latin(法/西/德/意/葡)
                      korean(韩); 亦接受 fr/es/de/it/pt/ko/ja/en 等别名
  --bilingual M       双语字幕处理: keep=双行都留(默认), top=只留上行, bottom=只留下行
"""
from __future__ import annotations

import argparse
import os
import sys
import threading
import traceback


# ---------------------------------------------------------------------------
# 核心转换任务 (CLI 与 GUI 共用)
# ---------------------------------------------------------------------------

def resolve_lang(value):
    """把用户输入的语言 (键或别名) 解析为内部语言键。无法识别时返回 None。"""
    from .ocr_engine import LANG_MODELS
    if not value:
        return None
    v = value.strip().lower()
    if v in LANG_MODELS:
        return v
    aliases = {
        "ch": "zh", "chi": "zh", "chinese": "zh", "zh-cn": "zh",
        "ja": "zh", "jp": "zh", "japanese": "zh", "日文": "zh", "日语": "zh",
        "en": "zh", "english": "zh", "英文": "zh",
        "fr": "latin", "fre": "latin", "french": "latin", "法语": "latin",
        "es": "latin", "spa": "latin", "spanish": "latin", "西班牙语": "latin",
        "de": "latin", "german": "latin", "德语": "latin",
        "it": "latin", "italian": "latin", "意大利语": "latin",
        "pt": "latin", "portuguese": "latin", "葡萄牙语": "latin",
        "latin": "latin", "latino": "latin",
        "ko": "korean", "kr": "korean", "kor": "korean",
        "korean": "korean", "한국어": "korean", "韩语": "korean", "韩文": "korean",
    }
    return aliases.get(v)


def run_conversion(inputs, out_dir, log=print,
                   progress=lambda *a: None, min_score=0.5, lang="zh",
                   bilingual="keep", fmt="srt"):
    """转换一批字幕文件 (.sup / .idx / .sub)。inputs: 文件路径列表。

    fmt: "srt" = 纯文本字幕 (默认); "ass" = 特效还原字幕 (位置/颜色/底块/
         淡入淡出), 仅 .sup 支持, VobSub 自动回退 SRT。
    progress 回调签名: (当前文件序号, 文件总数, 当前字幕序号, 字幕总数)。
    """
    from .converter import convert_sup_to_srt, write_srt
    from .ocr_engine import OcrEngine
    from .vobsub_parser import convert_vobsub_to_srt

    # lang 接受内部键或别名 (幂等: 内部键原样通过)
    lang = resolve_lang(lang) or "zh"
    ocr = OcrEngine(log=log, lang=lang)
    ok = fail = 0
    total = len(inputs)
    for idx, path in enumerate(inputs):
        name = os.path.basename(path)
        log(f"({idx + 1}/{total}) 处理 {name}")
        try:
            sub_progress = lambda a, b: progress(idx, total, a, b)
            stem = os.path.splitext(name)[0]
            if os.path.splitext(path)[1].lower() == ".sup":
                if fmt == "ass":
                    from .ass_pipeline import convert_sup_to_ass
                    from .ass_writer import write_ass
                    doc = convert_sup_to_ass(path, ocr, log=log,
                                             min_score=min_score,
                                             progress=sub_progress)
                    out_path = (os.path.join(out_dir, stem + ".ass") if out_dir
                                else os.path.splitext(path)[0] + ".ass")
                    write_ass(doc.events, doc.styles, out_path,
                              doc.play_x, doc.play_y,
                              title=f"{stem} (sup2srt ASS)")
                    log(f"  -> 已保存 {out_path} ({len(doc.events)} 条事件)")
                    ok += 1
                    continue
                entries = convert_sup_to_srt(path, ocr, log=log,
                                             min_score=min_score,
                                             progress=sub_progress,
                                             bilingual=bilingual)
            else:  # .idx / .sub -> VobSub
                if fmt == "ass":
                    log("  VobSub (.idx/.sub) 暂不支持 ASS 特效还原, 回退为 SRT 输出")
                sub_path, idx_path = _vobsub_pair(path)
                entries = convert_vobsub_to_srt(sub_path, idx_path, ocr, log=log,
                                                min_score=min_score,
                                                progress=sub_progress,
                                                bilingual=bilingual)
            if out_dir:
                base = os.path.splitext(name)[0] + ".srt"
                out_path = os.path.join(out_dir, base)
            else:
                out_path = os.path.splitext(path)[0] + ".srt"
            write_srt(entries, out_path)
            log(f"  -> 已保存 {out_path} ({len(entries)} 条)")
            ok += 1
        except Exception as exc:
            fail += 1
            log(f"  !! 失败: {exc}")
            if os.environ.get("SUP2SRT_DEBUG"):
                traceback.print_exc()
    ocr.close()
    return ok, fail


SUBTITLE_EXTS = (".sup", ".idx", ".sub")


def _vobsub_pair(path):
    """由 .idx 或 .sub 路径推出 (sub_path, idx_path 或 None) 配对。

    .sub 没有同名 .idx 时返回 idx_path=None -> 独立模式
    (按 PES 时间戳分组字幕, 调色板自动分配)。
    """
    base = os.path.splitext(path)[0]
    if os.path.splitext(path)[1].lower() == ".idx":
        if not os.path.isfile(base + ".sub"):
            raise FileNotFoundError(f"找不到配套的 .sub 文件: {base}.sub")
        return base + ".sub", base + ".idx"
    if os.path.isfile(base + ".idx"):
        return base + ".sub", base + ".idx"
    return path, None


def _dedupe_subtitle_list(candidates):
    """去重: 同名 .idx 与 .sub 同时存在时只保留 .idx (它会带着 .sub 一起处理);
    并移除完全重复的路径。保持原有顺序。"""
    idx_bases = {os.path.splitext(c)[0].lower() for c in candidates
                 if c.lower().endswith(".idx")}
    result, seen = [], set()
    for c in candidates:
        if c.lower().endswith(".sub") \
                and os.path.splitext(c)[0].lower() in idx_bases:
            continue
        if c in seen:
            continue
        seen.add(c)
        result.append(c)
    return result


def collect_inputs(paths):
    """展开文件/目录参数为字幕文件列表 (.sup / .idx / .sub)。"""
    candidates = []
    for p in paths:
        p = os.path.abspath(p)
        if os.path.isdir(p):
            for f in sorted(os.listdir(p)):
                if f.lower().endswith(SUBTITLE_EXTS):
                    candidates.append(os.path.join(p, f))
        elif os.path.isfile(p):
            if p.lower().endswith(SUBTITLE_EXTS):
                candidates.append(p)
            else:
                print(f"跳过不支持的文件类型: {p}")
        else:
            print(f"跳过不存在的路径: {p}")
    return _dedupe_subtitle_list(candidates)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main_cli(argv=None):
    parser = argparse.ArgumentParser(
        prog="sup2srt",
        description="将蓝光 PGS (.sup) 与 DVD VobSub (.idx+.sub) 图形字幕转换为 "
                    "SRT 或 ASS 字幕 (离线 PaddleOCR)")
    parser.add_argument("inputs", nargs="+",
                        help=".sup / .idx / .sub 文件或包含它们的目录")
    parser.add_argument("-o", "--output", default=None,
                        help="输出 .srt/.ass 文件或目录 (默认与输入文件同目录同名)")
    parser.add_argument("--min-score", type=float, default=0.5,
                        help="OCR 置信度阈值 0~1 (默认 0.5)")
    parser.add_argument("--lang", default="zh",
                        help="字幕语言: zh=中/英/日 (默认), latin=法/西/德/意/葡, "
                             "korean=韩语; 也接受 fr/es/de/it/pt/ko/ja/en 等别名")
    parser.add_argument("--bilingual", choices=["keep", "top", "bottom"], default="keep",
                        help="双语字幕 (同屏两行) 处理: keep=两行都保留 (默认), "
                             "top=只保留上行, bottom=只保留下行")
    parser.add_argument("-f", "--format", choices=["srt", "ass"], default="srt",
                        help="输出格式: srt=纯文本字幕 (默认); ass=特效还原字幕 "
                             "(位置/颜色/底块/淡入淡出, 仅 .sup, VobSub 自动回退 SRT)")
    args = parser.parse_args(argv)

    lang = resolve_lang(args.lang)
    if lang is None:
        print(f"无法识别的语言: {args.lang} (可用: zh / latin / korean 及常见别名)")
        return 2

    inputs = collect_inputs(args.inputs)
    if not inputs:
        print("没有找到任何字幕文件 (.sup / .idx / .sub)")
        return 2
    out_ext = ".ass" if args.format == "ass" else ".srt"
    out_dir = None
    out_single = None
    if args.output:
        if args.output.lower().endswith((".srt", ".ass")) and len(inputs) == 1:
            out_single = args.output
        else:
            out_dir = args.output
            os.makedirs(out_dir, exist_ok=True)

    if out_single:
        # 单文件直接指定输出路径: 借用 run_conversion 后改名
        ok, fail = run_conversion(inputs, None, min_score=args.min_score,
                                  lang=lang, bilingual=args.bilingual,
                                  fmt=args.format)
        default_out = os.path.splitext(inputs[0])[0] + out_ext
        if ok and os.path.abspath(default_out) != os.path.abspath(out_single):
            os.replace(default_out, out_single)
            print(f"已保存到 {out_single}")
        return 0 if ok else 1

    ok, fail = run_conversion(inputs, out_dir, min_score=args.min_score,
                              lang=lang, bilingual=args.bilingual,
                              fmt=args.format)
    print(f"\n完成: 成功 {ok} 个, 失败 {fail} 个")
    return 0 if fail == 0 else 1


# ---------------------------------------------------------------------------
# GUI (tkinter)
# ---------------------------------------------------------------------------

def main_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    try:
        from tkinterdnd2 import DND_FILES, TkinterDnD
        root = TkinterDnD.Tk()   # 支持把文件拖入窗口
        dnd_ok = True
    except Exception:
        root = tk.Tk()
        dnd_ok = False

    root.title("SUP / VobSub → SRT/ASS 字幕转换 (离线 PaddleOCR) · 作者: shan8901"
               + (" · 支持拖拽" if dnd_ok else ""))
    root.geometry("760x560")
    root.minsize(640, 460)

    files: list[str] = []

    frm_files = ttk.LabelFrame(root, text="字幕文件 (.sup / VobSub idx+sub)")
    frm_files.pack(fill="x", padx=10, pady=(10, 4))

    lst = tk.Listbox(frm_files, height=7, selectmode=tk.EXTENDED)
    lst.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
    sb = ttk.Scrollbar(frm_files, orient="vertical", command=lst.yview)
    sb.pack(side="right", fill="y", pady=8)
    lst.configure(yscrollcommand=sb.set)

    frm_btn = ttk.Frame(frm_files)
    frm_btn.pack(side="left", fill="y", padx=8, pady=8)

    def refresh():
        lst.delete(0, tk.END)
        for f in files:
            lst.insert(tk.END, f)

    def add_files():
        paths = filedialog.askopenfilenames(
            title="选择字幕文件 (SUP / VobSub)",
            filetypes=[("字幕文件 (SUP / VobSub)", "*.sup *.idx *.sub"),
                       ("所有文件", "*.*")])
        for p in paths:
            if p not in files:
                files.append(p)
        files[:] = _dedupe_subtitle_list(files)
        refresh()

    def add_dir():
        d = filedialog.askdirectory(title="选择包含字幕文件的目录")
        if not d:
            return
        cands = [os.path.join(d, f) for f in sorted(os.listdir(d))
                 if f.lower().endswith(SUBTITLE_EXTS)]
        for p in _dedupe_subtitle_list(cands):
            if p not in files:
                files.append(p)
        files[:] = _dedupe_subtitle_list(files)
        refresh()

    def remove_selected():
        for i in reversed(lst.curselection()):
            del files[i]
        refresh()

    def clear_all():
        files.clear()
        refresh()

    ttk.Button(frm_btn, text="添加文件…", command=add_files).pack(fill="x", pady=2)
    ttk.Button(frm_btn, text="添加目录…", command=add_dir).pack(fill="x", pady=2)
    ttk.Button(frm_btn, text="移除所选", command=remove_selected).pack(fill="x", pady=2)
    ttk.Button(frm_btn, text="清空列表", command=clear_all).pack(fill="x", pady=2)

    frm_opt = ttk.LabelFrame(root, text="选项")
    frm_opt.pack(fill="x", padx=10, pady=4)

    from .ocr_engine import LANG_OPTIONS, LANG_MODELS

    # 双语字幕处理: 界面标签 -> 内部键
    BI_OPTIONS = [("保留双行 (默认)", "keep"),
                  ("仅保留上行", "top"),
                  ("仅保留下行", "bottom")]

    frm_lang = ttk.Frame(frm_opt)
    frm_lang.pack(fill="x", padx=8, pady=(6, 0))
    ttk.Label(frm_lang, text="识别语言:").pack(side="left")
    lang_labels = [label for label, _key in LANG_OPTIONS]
    var_lang = tk.StringVar(value=lang_labels[0])
    cmb_lang = ttk.Combobox(frm_lang, textvariable=var_lang, state="readonly",
                            values=lang_labels, width=36)
    cmb_lang.pack(side="left", padx=6)

    frm_bi = ttk.Frame(frm_opt)
    frm_bi.pack(fill="x", padx=8, pady=(6, 0))
    ttk.Label(frm_bi, text="双语字幕:").pack(side="left")
    bi_labels = [label for label, _key in BI_OPTIONS]
    var_bi = tk.StringVar(value=bi_labels[0])
    ttk.Combobox(frm_bi, textvariable=var_bi, state="readonly",
                 values=bi_labels, width=20).pack(side="left", padx=6)
    ttk.Label(frm_bi, text="(同屏出现两行字幕时, 选择保留哪一行)").pack(side="left")

    # 输出格式: 界面标签 -> 内部键
    FMT_OPTIONS = [("SRT 纯文本字幕 (默认)", "srt"),
                   ("ASS 特效还原 (位置/颜色/底块/淡入淡出)", "ass")]

    frm_fmt = ttk.Frame(frm_opt)
    frm_fmt.pack(fill="x", padx=8, pady=(6, 0))
    ttk.Label(frm_fmt, text="输出格式:").pack(side="left")
    fmt_labels = [label for label, _key in FMT_OPTIONS]
    var_fmt = tk.StringVar(value=fmt_labels[0])
    ttk.Combobox(frm_fmt, textvariable=var_fmt, state="readonly",
                 values=fmt_labels, width=36).pack(side="left", padx=6)
    ttk.Label(frm_fmt, text="(ASS 仅 .sup; VobSub 自动回退 SRT)").pack(side="left")

    var_engine = tk.StringVar()

    def update_engine_label(*_args):
        label = var_lang.get()
        key = dict((l, k) for l, k in LANG_OPTIONS).get(label, "zh")
        rec_name = LANG_MODELS[key][0]
        var_engine.set(f"识别引擎: PP-OCRv5 mobile · {rec_name} · 离线")

    update_engine_label()
    cmb_lang.bind("<<ComboboxSelected>>", update_engine_label)
    ttk.Label(frm_opt, textvariable=var_engine).pack(
        anchor="w", padx=8, pady=(2, 8))

    frm_out = ttk.Frame(frm_opt)
    frm_out.pack(fill="x", padx=8, pady=6)
    ttk.Label(frm_out, text="输出目录:").pack(side="left")
    var_out = tk.StringVar(value="")
    ent_out = ttk.Entry(frm_out, textvariable=var_out)
    ent_out.pack(side="left", fill="x", expand=True, padx=6)

    def choose_out():
        d = filedialog.askdirectory(title="选择输出目录")
        if d:
            var_out.set(d)

    ttk.Button(frm_out, text="浏览…", command=choose_out).pack(side="left")
    ttk.Label(frm_out, text="(留空 = 与源文件同目录)").pack(side="left", padx=6)

    frm_run = ttk.Frame(root)
    frm_run.pack(fill="x", padx=10, pady=4)
    btn_start = ttk.Button(frm_run, text="开始转换")
    btn_start.pack(side="left")
    progress = ttk.Progressbar(frm_run, mode="determinate", length=300)
    progress.pack(side="left", padx=12)
    lbl_status = ttk.Label(frm_run, text="就绪")
    lbl_status.pack(side="left")

    # 作者签名 (右下角, 先于日志区 pack 以固定在窗口底部)
    ttk.Label(root, text="作者: shan8901").pack(
        side="bottom", anchor="e", padx=14, pady=(0, 6))

    txt_log = tk.Text(root, height=12, state="disabled", wrap="word",
                      bg="#1e1e1e", fg="#dddddd")
    txt_log.pack(fill="both", expand=True, padx=10, pady=(4, 10))

    def log(msg):
        # 若进程有控制台 (命令行方式启动) 则同步输出一份; 窗口模式无控制台, 自动忽略
        try:
            print(msg, flush=True)
        except Exception:
            pass
        def _append():
            txt_log.configure(state="normal")
            txt_log.insert(tk.END, str(msg) + "\n")
            txt_log.see(tk.END)
            txt_log.configure(state="disabled")
        root.after(0, _append)

    running = {"flag": False}
    _prog_last = {}

    def on_progress(cur_file_idx, total_files, sub_idx=0, total_subs=0):
        frac = (cur_file_idx / total_files) if total_files else 0.0
        if total_subs:
            frac += (sub_idx / max(total_subs, 1)) / max(total_files, 1)
        pct = min(frac * 100.0, 100.0)
        detail = f" · 字幕 {sub_idx}/{total_subs}" if total_subs else ""
        text = f"{pct:.0f}%  文件 {cur_file_idx + 1}/{total_files}{detail}"
        root.after(0, lambda: (progress.config(value=pct),
                               lbl_status.config(text=text)))
        # 界面日志区 (下方深色框) 每隔约 5% 写一行进度, 避免刷屏
        bucket = int(pct // 5)
        if (cur_file_idx, bucket) != _prog_last.get("key"):
            _prog_last["key"] = (cur_file_idx, bucket)
            log(f"  [进度] {pct:5.1f}%  文件 {cur_file_idx + 1}/{total_files}{detail}")
        # 有控制台时额外做单行滚动刷新
        try:
            print(f"\r[进度] {pct:5.1f}%  文件 {cur_file_idx + 1}/{total_files}{detail}    ",
                  end="", flush=True)
        except Exception:
            pass

    def worker(inputs, out_dir, lang, bilingual, fmt):
        try:
            ok, fail = run_conversion(inputs, out_dir, lang=lang,
                                      bilingual=bilingual, fmt=fmt,
                                      log=log, progress=on_progress)
            def done():
                lbl_status.config(text=f"完成: 成功 {ok}, 失败 {fail}")
                btn_start.config(state="normal")
                running["flag"] = False
                if ok:
                    messagebox.showinfo("转换完成",
                                        f"成功 {ok} 个文件\n失败 {fail} 个文件")
            root.after(0, done)
        except Exception as exc:
            log(f"致命错误: {exc}")
            log(traceback.format_exc())
            root.after(0, lambda: (lbl_status.config(text="出错"),
                                   btn_start.config(state="normal")))
            running["flag"] = False

    def start():
        if running["flag"]:
            return
        if not files:
            messagebox.showwarning("提示", "请先添加字幕文件 (.sup / .idx)")
            return
        inputs = list(files)
        out_dir = var_out.get().strip() or None
        label = var_lang.get()
        lang = dict((l, k) for l, k in LANG_OPTIONS).get(label, "zh")
        bilingual = dict((l, k) for l, k in BI_OPTIONS).get(var_bi.get(), "keep")
        fmt = dict((l, k) for l, k in FMT_OPTIONS).get(var_fmt.get(), "srt")
        btn_start.config(state="disabled")
        running["flag"] = True
        lbl_status.config(text="初始化…")
        threading.Thread(target=worker,
                         args=(inputs, out_dir, lang, bilingual, fmt),
                         daemon=True).start()

    btn_start.config(command=start)

    # 拖拽支持: .sup / .idx / .sub 文件、文件夹可直接拖入窗口任意区域
    if dnd_ok:
        def add_paths(paths):
            added = 0
            cands = []
            for p in paths:
                p = os.path.abspath(p)
                if os.path.isdir(p):
                    for f in sorted(os.listdir(p)):
                        if f.lower().endswith(SUBTITLE_EXTS):
                            cands.append(os.path.join(p, f))
                elif os.path.isfile(p) and p.lower().endswith(SUBTITLE_EXTS):
                    cands.append(p)
                else:
                    log(f"已跳过不支持的项目: {p}")
            for q in _dedupe_subtitle_list(cands):
                if q not in files:
                    files.append(q)
                    added += 1
            files[:] = _dedupe_subtitle_list(files)
            if added:
                refresh()
                log(f"拖拽添加了 {added} 个字幕文件")

        def on_drop(event):
            try:
                paths = root.splitlist(event.data)
            except Exception:
                paths = [event.data]
            add_paths(paths)

        def _register(w):
            try:
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", on_drop)
            except Exception:
                pass
            for c in w.winfo_children():
                _register(c)

        _register(root)

    root.mainloop()


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------

def main():
    if len(sys.argv) > 1:
        sys.exit(main_cli())
    try:
        main_gui()
    except Exception:
        # GUI 不可用 (如无人环境) 时回退到 CLI 帮助
        traceback.print_exc()
        print("\n图形界面启动失败, 可使用命令行模式: sup2srt.exe 文件.sup -o 输出.srt")
        sys.exit(1)


if __name__ == "__main__":
    main()