# -*- coding: utf-8 -*-
"""从三个整合包的离线图鉴里导出种族值表。

产出 profiles/<id>/base_stats.json：
    {"1": [HP, ATK, DEF, SPE, SPA, SPD], ...}
键是游戏内部物种 ID；1~1025 与国家图鉴编号一致。
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))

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
STAT_RE = re.compile(r'"(hp|atk|def|spa|spd|spe)"\s*:\s*(\d+)')
STAT_RE2 = re.compile(r'\b(hp|atk|def|spa|spd|spe)\s*:\s*(\d+)')


def parse_stats(block):
    vals = dict(STAT_RE.findall(block))
    if len(vals) != 6:
        vals = dict(STAT_RE2.findall(block))
    return vals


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
        vals = parse_stats(bs.group(1))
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


def main():
    for pid, path in DEX_FILES.items():
        if not os.path.exists(path):
            print("!! 找不到图鉴:", pid, path)
            continue
        dex = parse_dex(path)
        by_num = {}
        for key, ent in dex.items():
            n = ent["num"]
            if 1 <= n <= 1025 and n not in by_num:
                by_num[n] = ent
        table = {str(n): by_num[n]["stats"] for n in sorted(by_num)}
        out = os.path.join(ROOT, "profiles", pid, "base_stats.json")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(table, f, ensure_ascii=False, separators=(",", ":"))
        print("%-6s 图鉴条目=%d 收录=%d -> %s" % (pid, len(dex), len(table), out))
        for n in (1, 531, 650, 836):
            if str(n) in table:
                print("   #%d %-12s %s" % (n, by_num[n]["name"], table[str(n)]))
        missing = [n for n in range(1, 1026) if str(n) not in table]
        print("   缺号 %d 个，例如 %s" % (len(missing), missing[:8]))


if __name__ == "__main__":
    main()
