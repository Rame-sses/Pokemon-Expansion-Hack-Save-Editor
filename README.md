# Pokémon Expansion 存档编辑器

一个基于 PyQt5 的 Gen3 存档编辑器，支持三个 pokeemerald-expansion 改版：

| 改版 | 存档结构 | 备注 |
|---|---|---|
| Lucid 1.2.14 | BoxMon 80 / PartyMon 100 | 性格存于独立字段（只读） |
| Run & Bun 1.07 | BoxMon 80 / PartyMon 100 | 性格在 `hiddenNature`（26 = 按 PID%25） |
| Null 1.0 / 1.2.6 | BoxMon 84 / PartyMon 104 | 名字可能带 0x7D 前缀 |

## 功能

- 自动识别改版并加载对应名称表、种族值、成长曲线
- 队伍 / 箱子：查看、编辑、拖拽调序（插入式移动 + 交换预览）
  - 队伍 ↔ 箱子互拖
  - 拖到边缘平滑滚动
  - 上一箱 / 下一箱按钮
- 宝可梦详情：昵称、等级、物种、招式、特性、性格、IV/EV、球种、标记、缎带
  - 能力值自动计算（种族值来自各改版 ROM）
  - 箱子里的宝可梦也能显示能力值（等级按经验与曲线反推）
- 训练家页：名字（可修改，英文/中文混排）、性别、ID、游戏时间、金钱
- 背包页：各口袋物品
- 汉化版支持：中文昵称 / 中文训练家名（区/位 两字节码表），生僻字不可表示时给出提示而不是写坏
- 保存：双槽写入、写后磁盘校验、自动备份 `.bak`

## 运行

需要 Python 3.7+（建议 3.7）、PyQt5。

```bash
pip install PyQt5
python Edit.py
```

数据文件位于 `names/` 和 `profiles/`，`resource_path()` 会按打包/源码两种模式定位。

## 数据来源

`profiles/<改版>/base_stats.json` 与 `growth.json` 通过 `extract_from_rom.py`
从各自 ROM 的 `gSpeciesInfo` 表直接读取（种族值 6 字节 + 成长曲线位于记录 +21）。
因此使用本工具需要自备对应改版 ROM；仓库内不包含 ROM 和任何存档。

其它生成脚本：

- `export_base_stats.py`：从离线 Showdown 图鉴导出种族值
- `export_forms.py`：按中文名前缀补充形态
- `export_growth.py` / `export_official.py`：成长曲线与官方兜底
- `extract_from_rom.py`：从 ROM 提取（推荐）

## 打包

```bash
pip install pyinstaller
pyinstaller expansion_editor.spec
python make_payload.py
csc /target:winexe ... setup_sfx.cs     # 生成单文件启动器（Windows）
```

## 致谢

- pokeemerald-expansion 改版作者
- 三个整合包及汉化组
- 作者：Rame

## 许可

未指定。若要公开分发，请自行选择许可证（如 MIT）。
