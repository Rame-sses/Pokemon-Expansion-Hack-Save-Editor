# -*- coding: utf-8 -*-
"""把 dist 里的文件夹版打成 payload.zip（无外层目录，供单文件启动器内嵌）。"""
import os
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
BASE = "Pokémon Expansion 存档编辑器 V1.0.0"
SRC = os.path.join(ROOT, "dist", BASE)
OUT = os.path.join(ROOT, "payload.zip")

SKIP_NAMES = {"隐藏依赖文件.bat"}


def main():
    if os.path.exists(OUT):
        os.remove(OUT)
    n = 0
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for dirpath, dirnames, filenames in os.walk(SRC):
            dirnames[:] = [d for d in dirnames if d not in SKIP_NAMES]
            for d in dirnames:
                p = os.path.join(dirpath, d)
                rel = os.path.relpath(p, SRC).replace("\\", "/") + "/"
                zi = zipfile.ZipInfo(rel)
                zi.external_attr = 0x10 << 16
                z.writestr(zi, b"")
                n += 1
            for f in filenames:
                if f in SKIP_NAMES:
                    continue
                p = os.path.join(dirpath, f)
                rel = os.path.relpath(p, SRC).replace("\\", "/")
                z.write(p, rel, zipfile.ZIP_DEFLATED)
                n += 1
    print("payload entries:", n)
    print("payload size: %.1f MB" % (os.path.getsize(OUT) / 1024 / 1024))
    with zipfile.ZipFile(OUT) as z:
        exe = [i.filename for i in z.infolist() if i.filename.lower().endswith(".exe")]
        print("exe in payload:", exe)


if __name__ == "__main__":
    main()
