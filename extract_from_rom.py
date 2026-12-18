# -*- coding: utf-8 -*-
"""从 ROM 直接读取 gSpeciesInfo：种族值(HP,ATK,DEF,SPE,SPA,SPD) + 成长曲线(+21)。

Null/Lucid 的表地址来自各自 Lua 脚本里的 gSpeciesInfo（ROM 地址 = 0x08000000+文件偏移）。
RnB 用已知物种当指纹搜索。
"""
import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))

ROM_RNB = r"C:\Users\Zhangzh\Downloads\Run&Bun 1.07 整合包 6.14" \
          r"\RB 1.07 整合包 6.13\ROM&工具\Pokemon Run&Bun 1.07.gba"
ROM_LUCID = r"C:\Users\Zhangzh\Downloads\Lucid 1.2.14 整合包·武" \
            r"\1.2.14 整合包·武\ROM&工具\Lucid 1.2.14.gba"
ROM_NULL = r"C:\Users\Zhangzh\Downloads\Null 1.2.6 整合包·神\Null 1.2.6" \
           r"\ROM&工具\Null 1.2.6.gba"

KNOWN = {
    1: [45, 49, 49, 45, 65, 65],
    2: [60, 62, 63, 60, 80, 80],
    3: [80, 82, 83, 80, 100, 100],
    4: [39, 52, 43, 65, 60, 50],
    6: [78, 84, 78, 100, 85, 109],
    25: [35, 55, 40, 90, 50, 50],
}


def find_table(rom):
    sig = bytes(KNOWN[1])
    start = 0
    while True:
        i = rom.find(sig, start)
        if i < 0:
            return None, None
        for stride in range(28, 300):
            if all(rom[i + (idx - 1) * stride:i + (idx - 1) * stride + 6] == bytes(st)
                   for idx, st in KNOWN.items()):
                return i, stride
        start = i + 1


def dump(pid, rom, off, stride, limit=1500):
    stats, curves = {}, {}
    for idx in range(1, limit):
        p = off + idx * stride
        if p + 24 > len(rom):
            break
        rec = rom[p:p + stride]
        s = list(rec[:6])
        if not any(s):
            continue
        stats[idx] = s
        curves[idx] = rec[21] if rec[21] <= 5 else 0
    out = os.path.join(ROOT, "profiles", pid)
    os.makedirs(out, exist_ok=True)
    json.dump({str(k): v for k, v in sorted(stats.items())},
              open(os.path.join(out, "base_stats.json"), "w", encoding="utf-8"),
              separators=(",", ":"))
    json.dump({str(k): v for k, v in sorted(curves.items())},
              open(os.path.join(out, "growth.json"), "w", encoding="utf-8"),
              separators=(",", ":"))
    print("%-6s 种族值 %d 条, 曲线 %d 条 (stride=%d)" %
          (pid, len(stats), len(curves), stride))
    for probe in (531, 952, 254):
        if probe in stats:
            print("   %d %s curve=%s" % (probe, stats[probe], curves[probe]))


def main():
    for pid, path, addr, stride in (
            ("null", ROM_NULL, 0x83E4BF0, 36),
            ("lucid", ROM_LUCID, 0x08DA91E0, 256)):
        if not os.path.exists(path):
            print("!! ROM 不存在", path)
            continue
        rom = open(path, "rb").read()
        dump(pid, rom, addr - 0x08000000, stride)

    if os.path.exists(ROM_RNB):
        rom = open(ROM_RNB, "rb").read()
        off, stride = find_table(rom)
        print("rnb 搜索: offset=%s stride=%s" % (hex(off) if off else None, stride))
        if off is not None:
            dump("rnb", rom, off, stride)


if __name__ == "__main__":
    main()
