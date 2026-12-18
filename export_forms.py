# -*- coding: utf-8 -*-
"""在 base_stats.json 里补上形态（阿罗拉/伽勒尔/洗翠/帕底亚/超级…）。

思路：游戏内 ID 只保证前 1025 个是图鉴顺序；形态 ID 各改版不同，
所以按「中文名」匹配：
    中文名 → 去掉形态前缀得到基础名字 → 查 PokeAPI 中文名表得到图鉴编号
    → 找到该编号的基础形态英文 id → 拼上形态后缀 → 在图鉴里查 stats
"""
import csv
import io
import json
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))

PREFIX = {
    "阿罗拉": "alola",
    "伽勒尔": "galar",
    "洗翠": "hisui",
    "帕底亚": "paldea",
    "超级": "mega",
    "超极巨": "gmax",
}

DEX_FILES = {
    "rnb": r"C:\Users\Zhangzh\Downloads\Run&Bun 1.07 整合包 6.14"
           r"\RB 1.07 整合包 6.13\ROM&工具\离线计算器&图鉴\离线图鉴\pokedex.js",
    "lucid": r"C:\Users\Zhangzh\Downloads\Lucid 1.2.14 整合包·武"
             r"\1.2.14 整合包·武\ROM&工具\离线计算器&图鉴"
             r"\离线图鉴(以游戏内为准)\data\species.js",
    "null": r"C:\Users\Zhangzh\Downloads\Null 1.2.6 整合包·神\Null 1.2.6"
            r"\ROM&工具\1.2.6 离线计算器&图鉴\1.2.6 离线计算器&图鉴"
            r"\离线图鉴\data\species.js",
}

ENTRY_RE = re.compile(r'^\s*"?([a-z0-9]+)"?\s*:\s*\{', re.M)
NUM_RE = re.compile(r'"?num"?\s*:\s*(\d+)')
NAME_RE = re.compile(r'"?name"?\s*:\s*"([^"]+)"')
BS_RE = re.compile(r'"?baseStats"?\s*:\s*\{([^}]*)\}')
STAT_RE = re.compile(r'"?\b(hp|atk|def|spa|spd|spe)\b"?\s*:\s*(\d+)')


def parse_dex(path):
    txt = open(path, encoding="utf-8", errors="ignore").read()
    out = {}
    for m in ENTRY_RE.finditer(txt):
        key = m.group(1)
        seg = txt[m.end():m.end() + 3000]
        num = NUM_RE.search(seg[:200])
        bs = BS_RE.search(seg)
        if not (num and bs):
            continue
        vals = dict(STAT_RE.findall(bs.group(1)))
        if len(vals) != 6:
            continue
        nm = NAME_RE.search(seg)
        out[key] = {
            "num": int(num.group(1)),
            "name": nm.group(1) if nm else key,
            "stats": [int(vals["hp"]), int(vals["atk"]), int(vals["def"]),
                      int(vals["spe"]), int(vals["spa"]), int(vals["spd"])],
        }
    return out


def zh_names():
    path = os.path.join(ROOT, "pokemon_species_names.csv")
    out = {}
    with io.open(path, encoding="utf-8") as f:
        for row in csv.reader(f):
            if len(row) < 3 or row[1] != "12":
                continue
            try:
                out[row[2]] = int(row[0])
            except ValueError:
                pass
    return out


def main():
    zh = zh_names()
    print("中文名表:", len(zh))
    for pid, dexfile in DEX_FILES.items():
        if not os.path.exists(dexfile):
            print("!! 找不到图鉴", pid)
            continue
        dex = parse_dex(dexfile)
        by_num = {}
        for k, e in dex.items():
            by_num.setdefault(e["num"], k)
        names = json.load(open(os.path.join(ROOT, "names", pid, "species_names.json"),
                               encoding="utf-8"))
        table = json.load(open(os.path.join(ROOT, "profiles", pid, "base_stats.json"),
                               encoding="utf-8"))
        before = len(table)
        added = 0
        for sid, zhname in names.items():
            sid = str(sid)
            if sid in table:
                continue
            num = zh.get(zhname)
            form = None
            if num is None:
                for pre, suf in PREFIX.items():
                    if zhname.startswith(pre):
                        base = zhname[len(pre):]
                        num = zh.get(base)
                        form = suf
                        break
            if num is None:
                continue
            key = by_num.get(num)
            if key is None:
                continue
            cand = None
            if form is None:
                cand = key
            else:
                suffix_variants = [form]
                if form == "mega":
                    if zhname.rstrip().endswith("X"):
                        suffix_variants = ["megax"]
                    elif zhname.rstrip().endswith("Y"):
                        suffix_variants = ["megay"]
                for suf in suffix_variants:
                    if key + suf in dex:
                        cand = key + suf
                        break
            if cand is None:
                continue
            table[sid] = dex[cand]["stats"]
            added += 1
        out = os.path.join(ROOT, "profiles", pid, "base_stats.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(table, f, ensure_ascii=False, separators=(",", ":"))
        print("%-6s 形态补 %d 条，共 %d 条" % (pid, added, len(table)))
        for probe in ("969", "1080"):
            if probe in table:
                print("   %s -> %s" % (probe, table[probe]))


if __name__ == "__main__":
    main()
