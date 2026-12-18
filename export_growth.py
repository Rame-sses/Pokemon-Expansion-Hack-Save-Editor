# -*- coding: utf-8 -*-
"""从 expansion 源码导出「物种 → 成长曲线」，按 SPECIES_ 编号定位（不依赖名字）。

产出 profiles/<改版>/growth.json：{"<物种ID>": 曲线编号}
0=MediumFast 1=Erratic 2=Fluctuating 3=MediumSlow 4=Fast 5=Slow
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

DEFINE = re.compile(r'^#define\s+SPECIES_([A-Z0-9_]+)\s+(.+?)\s*(?://.*)?$', re.M)
ENTRY = re.compile(r'\[SPECIES_([A-Z0-9_]+)\]\s*=\s*\{')
GROWTH = re.compile(r'\.growthRate\s*=\s*GROWTH_([A-Z_]+)')


def species_ids():
    """SPECIES_X -> 数字 ID"""
    txt = open(SPECIES_H, encoding="utf-8", errors="ignore").read()
    forms_start = 0
    m = re.search(r'#define\s+FORMS_START\s+(\d+)', txt)
    if m:
        forms_start = int(m.group(1))
    out = {}
    for m in DEFINE.finditer(txt):
        key, val = m.group(1), m.group(2).strip()
        if val.isdigit():
            n = int(val)
            if n <= 1025:
                out[key] = n
    return out


def main():
    ids = species_ids()
    print("species.h 里的物种:", len(ids), " FORMS_START =",
          ids.get("GOLEM_ALOLAN", "?"))
    curves = {}
    for fn in sorted(os.listdir(INFO_DIR)):
        if not fn.endswith(".h"):
            continue
        txt = open(os.path.join(INFO_DIR, fn), encoding="utf-8", errors="ignore").read()
        marks = [(m.start(), m.group(1)) for m in ENTRY.finditer(txt)]
        for i, (pos, key) in enumerate(marks):
            end = marks[i + 1][0] if i + 1 < len(marks) else len(txt)
            g = GROWTH.search(txt[pos:end])
            if not g:
                continue
            idx = GROWTH_INDEX.get(g.group(1))
            if idx is None or key not in ids:
                continue
            curves.setdefault(ids[key], idx)
    print("拿到成长曲线的物种:", len(curves))

    for pid in ("rnb", "lucid", "null"):
        table = {str(k): v for k, v in sorted(curves.items())}
        out = os.path.join(ROOT, "profiles", pid, "growth.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(table, f, separators=(",", ":"))
        print("%-6s -> %d 条" % (pid, len(table)))
        for probe in (254, 531, 181, 334, 969):
            if str(probe) in table:
                print("   %d -> %d" % (probe, table[str(probe)]))


if __name__ == "__main__":
    main()
