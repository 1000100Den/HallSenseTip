#!/usr/bin/env python3
"""HallSenseTip フェーズ1: 有限円柱磁石での磁場再計算と配置掃引。

前提（KICKOFF.md §4、調査レポート tmag-flexure-poc-design-20261218-0727）:
- 磁石: 軸方向着磁の円柱ネオジム、N42級 Br=1.3T
- センサー中心はペン軸から径方向 rho オフセット、軸ギャップ z（磁石中心〜センサーダイ）
- 筆圧 FS=2.0N、Flexure剛性目安 8N/mm → FS変位 0.25mm（磁石がセンサーへ近づく向き）
- 読む量は Bx/Bz 比

計算は Magpylib（有限円柱の解析解）。双極子近似との差も併記する。
ノイズ換算は平均32回時の XY約23uT RMS / Z約11uT RMS（調査値）を使う。
"""
import csv
import itertools
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".pylibs"))
import magpylib as magpy  # noqa: E402

BR = 1.3          # T, N42級
FS_DISP = 0.25    # mm
S_XY = 23e-6      # T RMS, 平均32回
S_Z = 11e-6       # T RMS, 平均32回


def field(d_mm, h_mm, rho, z, tilt_deg=0.0):
    """センサー位置 (rho, 0, z) での B [T]。磁石中心が原点、着磁 +Z。"""
    src = magpy.magnet.Cylinder(dimension=(d_mm, h_mm), polarization=(0, 0, BR))
    if tilt_deg:
        src.rotate_from_angax(tilt_deg, "y")
    return src.getB((rho, 0.0, z))


def dipole_field(d_mm, h_mm, rho, z):
    """双極子近似。モーメント m = (Br/mu0)*V、軸上成分の解析式。"""
    vol = math.pi * (d_mm / 2) ** 2 * h_mm * 1e-9  # m^3
    m = BR / (4 * math.pi * 1e-7) * vol            # A m^2
    r = math.hypot(rho, z) * 1e-3
    c = 1e-7 * m / r ** 3
    # 位置ベクトル (rho,0,z) mm、モーメント +Z
    bx = c * 3 * (rho * 1e-3) * (z * 1e-3) / r ** 2
    bz = c * (3 * (z * 1e-3) ** 2 / r ** 2 - 1)
    return bx, 0.0, bz


def evaluate(d_mm, h_mm, rho, z0):
    b0 = field(d_mm, h_mm, rho, z0)
    b1 = field(d_mm, h_mm, rho, z0 - FS_DISP)
    r0, r1 = b0[0] / b0[2], b1[0] / b1[2]
    dr_rel = (r1 - r0) / r0                     # FSあたりの比変化率
    # 比ノイズ（無荷重時、平均32回・1サンプル）→ %FS
    sig_rel = math.hypot(S_XY / abs(b0[0]), S_Z / abs(b0[2]))
    noise_pct_fs = sig_rel / abs(dr_rel) * 100
    # 比-変位の生の非線形性: 0〜FS の弦からの最大偏差 %FS（線形化前）
    dev = 0.0
    for i in range(11):
        zz = z0 - FS_DISP * i / 10
        bb = field(d_mm, h_mm, rho, zz)
        chord = r0 + (r1 - r0) * i / 10
        dev = max(dev, abs(bb[0] / bb[2] - chord))
    nonlin_pct_fs = dev / abs(r1 - r0) * 100
    # 磁石傾斜 1deg あたりの比ずれ → %FS換算（中心固定、無荷重位置）
    bt = field(d_mm, h_mm, rho, z0, tilt_deg=1.0)
    tilt_pct_fs = abs(bt[0] / bt[2] - r0) / abs(r1 - r0) * 100
    # 位置公差感度: rho +0.1mm / z0 +0.1mm での比ずれ %FS換算（ゼロ校正で吸収される静的ずれ）
    bp = field(d_mm, h_mm, rho + 0.1, z0)
    rho_sens = abs(bp[0] / bp[2] - r0) / abs(r1 - r0) * 100
    bz_ = field(d_mm, h_mm, rho, z0 + 0.1)
    z_sens = abs(bz_[0] / bz_[2] - r0) / abs(r1 - r0) * 100
    return {
        "d": d_mm, "h": h_mm, "rho": rho, "z0": z0,
        "Bx0_mT": b0[0] * 1e3, "Bz0_mT": b0[2] * 1e3,
        "Bx1_mT": b1[0] * 1e3, "Bz1_mT": b1[2] * 1e3,
        "ratio0": r0, "ratio1": r1, "dr_pct": dr_rel * 100,
        "max_comp_mT": max(abs(b0[0]), abs(b0[2]), abs(b1[0]), abs(b1[2])) * 1e3,
        "noise_pct_fs": noise_pct_fs,
        "nonlin_pct_fs": nonlin_pct_fs,
        "tilt_pct_fs_per_deg": tilt_pct_fs,
        "rho_sens_pct_fs_per_0.1mm": rho_sens,
        "z_sens_pct_fs_per_0.1mm": z_sens,
    }


def main():
    # まず調査の2案を有限形状で再計算し、双極子近似と比較
    print("=== 調査案の有限形状再計算（Br=1.3T） ===")
    for name, (d, h, rho, z0) in {
        "保守案 φ3x2 rho2.0 z4.0": (3.0, 2.0, 2.0, 4.0),
        "目標案 φ3.5x2 rho2.5 z3.5": (3.5, 2.0, 2.5, 3.5),
    }.items():
        ev = evaluate(d, h, rho, z0)
        db0 = dipole_field(d, h, rho, z0)
        db1 = dipole_field(d, h, rho, z0 - FS_DISP)
        print(f"{name}: Bx {ev['Bx0_mT']:.1f}->{ev['Bx1_mT']:.1f} mT, "
              f"Bz {ev['Bz0_mT']:.1f}->{ev['Bz1_mT']:.1f} mT, "
              f"比 {ev['ratio0']:.3f}->{ev['ratio1']:.3f} ({ev['dr_pct']:+.1f}%/FS), "
              f"ノイズ {ev['noise_pct_fs']:.2f}%FS/サンプル, "
              f"生非線形 {ev['nonlin_pct_fs']:.2f}%FS, "
              f"傾斜感度 {ev['tilt_pct_fs_per_deg']:.1f}%FS/deg")
        print(f"  双極子近似: Bx {db0[0]*1e3:.1f}->{db1[0]*1e3:.1f} mT, "
              f"Bz {db0[2]*1e3:.1f}->{db1[2]*1e3:.1f} mT, "
              f"比 {db0[0]/db0[2]:.3f}->{db1[0]/db1[2]:.3f}")

    # 掃引
    rows = []
    for d, h in [(3.0, 2.0), (3.5, 2.0), (4.0, 2.0), (3.5, 3.0), (4.0, 3.0), (3.0, 3.0)]:
        for rho in [1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.25, 3.5]:
            for z0 in [3.0, 3.25, 3.5, 3.75, 4.0, 4.25, 4.5, 4.75, 5.0]:
                rows.append(evaluate(d, h, rho, z0))

    out = os.path.join(os.path.dirname(__file__), "magnet_sweep.csv")
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"\n掃引 {len(rows)} 点を {out} に保存")

    def show(title, cands, n=8):
        print(f"\n=== {title}（{len(cands)}件中上位{n}） ===")
        for r in cands[:n]:
            print(f"φ{r['d']}x{r['h']} rho{r['rho']} z{r['z0']}: "
                  f"Bx{r['Bx0_mT']:.0f} Bz{r['Bz0_mT']:.0f} mT, 比変化{r['dr_pct']:+.1f}%/FS, "
                  f"最大成分{r['max_comp_mT']:.0f}mT, ノイズ{r['noise_pct_fs']:.2f}%FS, "
                  f"生非線形{r['nonlin_pct_fs']:.2f}%FS, 傾斜{r['tilt_pct_fs_per_deg']:.1f}%FS/deg, "
                  f"rho感度{r['rho_sens_pct_fs_per_0.1mm']:.0f}%FS/0.1mm")

    # 5273 ±40mTレンジ内、比変化10%以上、ノイズ小さい順
    c40 = [r for r in rows if r["max_comp_mT"] <= 40 and abs(r["dr_pct"]) >= 10]
    show("5273 ±40mT内・比変化>=10%/FS、ノイズ昇順",
         sorted(c40, key=lambda r: r["noise_pct_fs"]))
    # 5170 ±50mTレンジ内
    c50 = [r for r in rows if r["max_comp_mT"] <= 50 and abs(r["dr_pct"]) >= 10]
    show("5170 ±50mT内・比変化>=10%/FS、ノイズ昇順",
         sorted(c50, key=lambda r: r["noise_pct_fs"]))
    # 傾斜感度が小さい順（±50mT内、比変化>=10%、ノイズ<=1%FS）
    ct = [r for r in c50 if r["noise_pct_fs"] <= 1.0]
    show("±50mT内・比変化>=10%・ノイズ<=1%FS、傾斜感度昇順",
         sorted(ct, key=lambda r: r["tilt_pct_fs_per_deg"]))


if __name__ == "__main__":
    main()
