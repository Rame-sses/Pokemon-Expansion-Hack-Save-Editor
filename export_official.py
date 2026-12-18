# -*- coding: utf-8 -*-
"""从 expansion 源码导出「官方」种族值 + 成长曲线，作为所有改版的兜底。

产出：
    profiles/_official/base_stats.json   {"<物种ID>": [HP,ATK,DEF,SPE,SPA,SPD]}
    profiles/_official/growth.json       {"<物种ID>": 曲线编号}
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "pokeemerald-expansion-expansion-1.7.4")
INFO_DIR = os.path.join(SRC, "src", "data", "pokemon", "species_info")
SPECIES_H = os.path.join(SRC, "include", "constants", "species.h")

GROWTH_INDEX = {
    "MEDIUM_FAST": 0, "ERRATIC": 1, "FLUCTUATING": 2,
    "MEDIUM_SLOW": 3, "FAST": 4, "SLOW": 5,
}
DEFINE = re.compile(r'^#define\s+SPECIES_([A-Z0-9_]+)\s+(\d+)\s*(?://.*)?$', re.M)
ENTRY = re.compile(r'\[SPECIES_([A-Z0-9_]+)\]\s*=\s*\{')
FIELDS = {
    "hp": re.compile(r'\.baseHP\s*=\s*(\d+)'),
    "atk": re.compile(r'\.baseAttack\s*=\s*(\d+)'),
    "def": re.compile(r'\.baseDefense\s*=\s*(\d+)'),
    "spe": re.compile(r'\.baseSpeed\s*=\s*(\d+)'),
    "spa": re.compile(r'\.baseSpAttack\s*=\s*(\d+)'),
    "spd": re.compile(r'\.baseSpDefense\s*=\s*(\d+)'),
}
GROWTH = re.compile(r'\.growthRate\s*=\s*GROWTH_([A-Z_]+)')


def species_ids():
    txt = open(SPECIES_H, encoding="utf-8", errors="ignore").read()
    out = {}
    for m in DEFINE.finditer(txt):
        n = int(m.group(2))
        if 1 <= n <= 1025:
            out[m.group(1)] = n
    return out


def main():
    ids = species_ids()
    stats, curves = {}, {}
    for fn in sorted(os.listdir(INFO_DIR)):
        if not fn.endswith(".h"):
            continue
        txt = open(os.path.join(INFO_DIR, fn), encoding="utf-8", errors="ignore").read()
        marks = [(m.start(), m.group(1)) for m in ENTRY.finditer(txt)]
        for i, (pos, key) in enumerate(marks):
            if key not in ids:
                continue
            end = marks[i + 1][0] if i + 1 < len(marks) else len(txt)
            block = txt[pos:end]
            vals = []
            for f in ("hp", "atk", "def", "spe", "spa", "spd"):
                m = FIELDS[f].search(block)
                if not m:
                    vals = []
                    break
                vals.append(int(m.group(1)))
            sid = ids[key]
            if vals and sid not in stats:
                stats[sid] = vals
            g = GROWTH.search(block)
            if g and GROWTH_INDEX.get(g.group(1)) is not None and sid not in curves:
                curves[sid] = GROWTH_INDEX[g.group(1)]

    out_dir = os.path.join(ROOT, "profiles", "_official")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "base_stats.json"), "w", encoding="utf-8") as f:
        json.dump({str(k): v for k, v in sorted(stats.items())}, f,
                  separators=(",", ":"))
    with open(os.path.join(out_dir, "growth.json"), "w", encoding="utf-8") as f:
        json.dump({str(k): v for k, v in sorted(curves.items())}, f,
                  separators=(",", ":"))
    print("官方种族值:", len(stats), " 官方曲线:", len(curves))
    for probe in (1, 254, 531, 969):
        print("   %d stats=%s curve=%s" % (probe, stats.get(probe), curves.get(probe)))


if __name__ == "__main__":
    main()
