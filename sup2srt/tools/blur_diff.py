"""低通分离: 对 sup/ass 各做盒式模糊 (滤掉文字高频), 再求差。
大块平滑差异 (如半透明面板) 会保留; 文字笔画差异被滤除。
若卡片区出现大块模糊差异 => 存在面板底; 否则两图大尺度结构一致。"""
import numpy as np
from PIL import Image, ImageFilter

WS = r"C:\Users\user\Documents\Strata\Workspace"


def load_blur(p, r):
    im = Image.open(p).convert("RGB").filter(ImageFilter.BoxBlur(r))
    return np.asarray(im).astype(int)


def main():
    for r in (9, 15):
        a = load_blur(WS + r"\sup.png", r)
        b = load_blur(WS + r"\ass.png", r)
        d = np.abs(a - b).max(axis=2)
        print(f"\n=== 模糊半径 {r} ===")
        print(f"全图模糊差: mean={d.mean():.1f} max={d.max()} "
              f">20的像素={(d>20).sum()} >40={(d>40).sum()}")
        # 分区统计
        regions = {
            "卡片区 y[95,265] x[70,880]": (95, 265, 70, 880),
            "底部区 y[715,790] x[670,1250]": (715, 790, 670, 1250),
            "对照区 y[400,600] x[700,1300]": (400, 600, 700, 1300),
        }
        for name, (y0, y1, x0, x1) in regions.items():
            sub = d[y0:y1, x0:x1]
            print(f"  {name}: mean={sub.mean():.1f} max={sub.max()} "
                  f">20={(sub>20).sum()} >40={(sub>40).sum()}")
        # 找最大模糊差异连通块 (粗略: 按 32x32 网格)
        grid = (d > 30)
        gh, gw = grid.shape[0]//32, grid.shape[1]//32
        cells = grid[:gh*32, :gw*32].reshape(gh, 32, gw, 32).mean(axis=(1, 3))
        hot = np.argwhere(cells > 0.5)
        if len(hot):
            print(f"  模糊差>30 占比>50% 的 32px 网格块: {len(hot)} 个, 例如:")
            for cy, cx in hot[:8]:
                print(f"    块 y[{cy*32},{cy*32+32}] x[{cx*32},{cx*32+32}]")
        else:
            print("  无 >50% 占比的 32px 网格块 (无大块平滑差异)")


if __name__ == "__main__":
    main()