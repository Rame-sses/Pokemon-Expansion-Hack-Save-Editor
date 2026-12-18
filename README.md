# Pokémon Expansion 存档编辑器

[English](#english) | 简体中文

一个基于 PyQt5 的 Gen3 存档编辑器，面向三个基于 **pokeemerald-expansion** 的改版：

| 改版 | BoxMon / PartyMon 大小 | 性格存储 |
|---|---|---|
| Lucid 1.2.14 | 80 / 100 | 独立字段（只读）+ 薄荷字段 |
| Run & Bun 1.07 | 80 / 100 | `hiddenNature`（26 时按 `PID % 25`） |
| Null 1.0 / 1.2.6 | 84 / 104 | `hiddenNature`（同上） |

本仓库是纯源码 + 数据文件，**不包含任何 ROM、存档或打包后的可执行文件**。

![队伍页](docs/shot_party_sel.png)

## 功能

- **自动识别改版**：打开 `.sav` 时自动判断是哪个改版并加载对应的名称、种族值、成长曲线
- **队伍页**
  - 卡片式行列表，选中后右侧即时编辑
  - 拖拽调序（插入式移动，同时显示交换预览）
  - 拖到列表上下边缘平滑滚动（速度可控）
  - 上一箱 / 下一箱按钮，拖拽时可悬停翻页
- **宝可梦详情**
  - 昵称（支持中英混排，汉化版用「区/位」码表）、等级、物种、道具、特性、性格
  - 可学招式与 PP、IV / EV、球种、标记、缎带
  - 能力值自动计算，数据来自改版 ROM 的种族值
  - 箱子里的宝可梦也能显示能力值（等级按经验值与成长曲线反推）
- **训练家页**：名字（可修改，英文/中文均可）、性别、训练家 ID、游戏时间、金钱
- **背包页**：各口袋物品
- **箱子页**：与队伍互拖（取出 / 存入），跨箱翻页
- **保存**
  - 同时写入两个槽（槽 A / 槽 B），避免游戏回退到旧数据
  - 写入后回读磁盘校验，不一致会提示
  - 自动备份为 `.bak`

## 运行

要求 Python 3.7+（推荐 3.7）与 PyQt5：

```bash
pip install PyQt5
python Edit.py
```

数据文件位于 `names/` 与 `profiles/`，程序通过 `resource_path()` 兼容源码运行与 PyInstaller 打包两种方式。

## 打包

```bash
pip install pyinstaller
pyinstaller expansion_editor.spec        # 生成 dist/ 文件夹版
python make_payload.py                   # 打包成 payload.zip
csc /target:winexe ... setup_sfx.cs      # 生成单文件启动器（Windows）
```

`setup_sfx.cs` 是一个 C# 自解压启动器，把 `payload.zip` 释放到
`%LOCALAPPDATA%\Programs\...` 并创建快捷方式。

## 数据来源与生成

`profiles/<改版>/base_stats.json` 与 `growth.json` 由 `extract_from_rom.py`
从各自 ROM 的 `gSpeciesInfo` 表直接读取：

- 表基址 / 步长来自各改版 Lua 脚本中的 `gSpeciesInfo` 地址
  （Run & Bun `0x3B7CE0` stride 36，Null `0x3E4BF0` stride 36，Lucid `0xDA91E0` stride 256）
- 记录前 6 字节为 `HP/ATK/DEF/SPE/SPA/SPD`，`+21` 为成长曲线编号
- 索引 0 是空物种，物种 `n` 位于 `base + n * stride`

其它脚本：

- `export_base_stats.py`：从离线 Showdown 格式图鉴导出种族值
- `export_forms.py`：按中文名前缀补齐形态
- `export_growth.py` / `export_official.py`：成长曲线与官方兜底

## 存档格式要点

- 128 KB，32 个 4 KB 扇区，逻辑扇区 0–13 为槽 A、14–27 为槽 B，取计数器较大的槽
- 宝可梦 80/84（BoxMon）与 100/104（PartyMon），加密 key = `PID ^ OTID`，子块顺序由 `PID % 24` 决定
- 性格：RnB/Null 存在 `substruct0` 的 `0x08` 第 16–20 位，值 26 时使用 `PID % 25`；Lucid 为独立字段（只读）+ 薄荷字段
- 汉化版昵称使用「区/位」两字节编码；生僻字可能不在码表内，编辑器会用物种名代替显示并允许改名（写不进去的字符会被拦截提示）

## 已知限制

- 汉化码表只覆盖部分汉字（GBK 一级字库左右），生僻字无法编码时会提示而不是写坏
- 部分改版对训练家名有前置 `0x7D` 字节（Null），已自动兼容
- 修改性格会按改版规则重算 PID 或写 `hiddenNature`

## 致谢

- pokeemerald-expansion 改版作者
- Lucid / Run & Bun / Null 整合包与汉化组
- 作者：Rame

## 许可

未指定。若要公开分发，请自行选择许可证（如 MIT）。

---

<a id="english"></a>

## English

A PyQt5 save editor for Gen3 ROM hacks based on **pokeemerald-expansion**:

- **Lucid 1.2.14**, **Run & Bun 1.07**, **Null 1.0 / 1.2.6**
- BoxMon 80 / PartyMon 100 for Lucid and RnB; 84 / 104 for Null

### Features

- Auto-detect hack profile and load matching names, base stats, growth curves
- Party / box tables with card-style rows and drag-to-reorder (insert semantics + swap preview)
- Smooth auto-scroll while dragging, previous/next box buttons
- Pokémon detail panel: nickname, level, species, moves & PP, ability, nature, IV/EV, ball, markings, ribbons
- Stat calculation using species base stats extracted from each hack's ROM
- Boxed Pokémon also show calculated stats (level inferred from EXP and growth curve)
- Trainer page: editable nickname/name (English or Chinese), gender, ID, playtime, money
- Bag page: all pockets
- Safe saving: writes both save slots, verifies the file after writing, keeps a `.bak`

### Run

```bash
pip install PyQt5
python Edit.py
```

### Data

`profiles/<hack>/base_stats.json` and `growth.json` are extracted directly from
each ROM's `gSpeciesInfo` table by `extract_from_rom.py` (6 base-stat bytes at
record start, growth-curve byte at offset +21; index 0 is the empty species).

### Notes

- Chinese fan-translated ROMs use a two-byte "区/位" charset. Rare characters
  outside the table are displayed with the species name instead; the field stays
  editable and unencodable characters are rejected with a warning.
- No ROMs, saves or built binaries are included in this repository.

### License

Not specified. Choose a license (e.g. MIT) before distributing.
