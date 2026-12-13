"""
launcher.py — PyInstaller 打包入口。

根据可执行文件名决定运行模式:
  sup2srt-gui(.exe)  -> 图形界面
  sup2srt(.exe)      -> 有参数走 CLI, 无参数走 GUI
"""
import os
import sys


def _setup_console():
    """Windows 控制台切换 UTF-8 代码页, 保证中文日志不乱码。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        ctypes.windll.kernel32.SetConsoleCP(65001)
    except Exception:
        pass
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main():
    _setup_console()
    exe_name = os.path.basename(sys.executable).lower()
    has_args = len(sys.argv) > 1
    if has_args or "gui" not in exe_name:
        from src.app import main as entry
        entry()
    else:
        from src.app import main_gui
        main_gui()


if __name__ == "__main__":
    main()