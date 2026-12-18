# profile.py
import json
import os


class Profile:
    def __init__(self, data):
        self.data = data

    @property
    def name(self):
        return self.data.get("name", "Unknown")

    @property
    def codec(self):
        return self.data.get("codec", "jiulv")

    @property
    def encryption_key_offset(self):
        return int(self.data.get("encryption_key_offset", "0xAC"), 16)

    @property
    def nature(self):
        return self.data.get("nature", {
            "source": "pid", "offset": "0x08", "shift": 0, "mask": "0x1F"
        })

    @property
    def nature_sync_pid(self):
        """True 表示改性格时还要把 PID%25 一起改掉（Lucid 的薄荷/原始性格同步）"""
        return bool(self.data.get("nature", {}).get("sync_pid", False))

    @property
    def has_mint(self):
        """True 表示这个改版有独立的薄荷性格字段（Lucid）"""
        return bool(self.data.get("has_mint", False))

    @property
    def nature_readonly(self):
        """True 表示性格只读：编辑器只显示原性格/薄荷，不写回（Lucid）"""
        return bool(self.data.get("nature_readonly", False))

    @property
    def ability(self):
        return self.data.get("ability", {
            "source": "subs3", "offset": "0x08", "shift": 30, "mask": "0x3"
        })

    @property
    def moves(self):
        return self.data.get("moves", {
            "move3_mask": "0xFFFF",
            "move3_keep": "0x0000",
        })

    @property
    def iv_shift(self):
        return self.data.get("iv_shift", 0)

    @property
    def bag_pockets(self):
        return [(p[0], int(p[1], 16), p[2])
                for p in self.data.get("bag_pockets", [])]

    # ---------- 宝可梦结构（不同改版可能不同） ----------
    @property
    def box_mon_size(self):
        return int(self.data.get("box_mon_size", 80))

    @property
    def party_mon_size(self):
        return int(self.data.get("party_mon_size", 100))

    @property
    def secure_offset(self):
        return int(self.data.get("secure_offset", "0x20"), 16)

    @property
    def checksum_offset(self):
        return int(self.data.get("checksum_offset", "0x1C"), 16)

    @property
    def level_offset(self):
        return int(self.data.get("level_offset", "0x54"), 16)

    @property
    def markings_offset(self):
        return int(self.data.get("markings_offset", "0x1B"), 16)

    @property
    def nickname_len(self):
        return int(self.data.get("nickname_len", 10))

    @property
    def species_mask(self):
        return int(self.data.get("species_mask", "0x7FF"), 16)

    @property
    def tera(self):
        """1.2.14 的 species 高 5 位是 Tera 属性（Lucid 专用识别信号）"""
        return bool(self.data.get("tera", False))

    @property
    def heal_supported(self):
        return bool(self.data.get("heal_supported", True))

    @property
    def money_supported(self):
        return bool(self.data.get("money_supported", True))

    @property
    def money_offset(self):
        return int(self.data.get("money_offset", "0x490"), 16)

    @property
    def coins_offset(self):
        return int(self.data.get("coins_offset", "0x494"), 16)

    @property
    def flags_offset(self):
        return int(self.data.get("flags_offset", "0x1270"), 16)

    @property
    def coins_supported(self):
        return bool(self.data.get("coins_supported", True))

    @property
    def shiny_max(self):
        """闪光值必须 < shiny_max。标准 8；Null 的 findShinyPersonality 生成 0，实际阈值是 1。"""
        return int(self.data.get("shiny_max", 8))

    @property
    def ev_ignored(self):
        """True 表示该改版能力值不计算 EV（Null），EV 仍可编辑。"""
        return bool(self.data.get("ev_ignored", False))

    def name_path(self, key):
        return self.data.get("names", {}).get(key)


def load_profile(path):
    with open(path, "r", encoding="utf-8") as f:
        return Profile(json.load(f))


# ---------- 性格 / 特性 / IV 的通用读写 ----------

@property
def moves(self):
    return self.data.get("moves", {
        "move3_mask": "0xFFFF",
        "move3_keep": "0x0000",
    })


def read_moves(subs, profile):
    cfg = profile.moves
    m3_mask = int(cfg.get("move3_mask", "0xFFFF"), 16)
    v0 = int.from_bytes(subs[1][0:4], "little")
    v1 = int.from_bytes(subs[1][4:8], "little")
    return [
        v0 & 0xFFFF,
        (v0 >> 16) & 0xFFFF,
        v1 & m3_mask,
        (v1 >> 16) & 0xFFFF,
    ]


def write_move(subs, profile, idx, move_id):
    cfg = profile.moves
    m3_mask = int(cfg.get("move3_mask", "0xFFFF"), 16)
    if idx == 0:
        v = int.from_bytes(subs[1][0:4], "little")
        v = (v & 0xFFFF0000) | (move_id & 0xFFFF)
        subs[1][0:4] = v.to_bytes(4, "little")
    elif idx == 1:
        v = int.from_bytes(subs[1][0:4], "little")
        v = (v & 0x0000FFFF) | ((move_id & 0xFFFF) << 16)
        subs[1][0:4] = v.to_bytes(4, "little")
    elif idx == 2:
        v = int.from_bytes(subs[1][4:8], "little")
        v = (v & ~m3_mask) | (move_id & m3_mask)
        subs[1][4:8] = v.to_bytes(4, "little")
    elif idx == 3:
        v = int.from_bytes(subs[1][4:8], "little")
        v = (v & 0x0000FFFF) | ((move_id & 0xFFFF) << 16)
        subs[1][4:8] = v.to_bytes(4, "little")


def _subs_get(subs, key):
    return {
        "subs0": subs[0], "subs1": subs[1],
        "subs2": subs[2], "subs3": subs[3],
    }.get(key)


def read_nature(subs, profile, plain=None, use_pid=True):
    """plain 是 boxpokemon 的明文区（含 0x12），用于读取 mirror。
    返回 None 表示回退到 PID % 25。
    use_pid=False 时忽略 read_pid，专门读薄荷字段。"""
    cfg = profile.nature
    if cfg["source"] == "pid" or (use_pid and cfg.get("read_pid")):
        return None
    src = _subs_get(subs, cfg["source"])
    if src is None:
        return None
    off = int(cfg["offset"], 16)
    val = (int.from_bytes(src[off:off+4], "little") >> cfg["shift"]) & int(cfg["mask"], 16)
    sentinel = cfg.get("sentinel")
    if sentinel is not None and val == sentinel:
        return None
    return val


def write_nature(subs, profile, idx, plain=None, force=False):
    """返回 False 表示当前改版不支持强制这个性格（比如 Lucid 的 Hardy）。
    force=True 时连 sentinel 也照写（配合 sync_pid，用 PID%25 实现 Hardy）。"""
    cfg = profile.nature
    if cfg["source"] == "pid":
        return False
    src = _subs_get(subs, cfg["source"])
    if src is None:
        return False
    sentinel = cfg.get("sentinel")
    if sentinel is not None and idx == sentinel and not force:
        return False  # 当前改版无法强制这个性格

    off = int(cfg["offset"], 16)
    mask = int(cfg["mask"], 16)
    shift = cfg["shift"]
    val = int.from_bytes(src[off:off+4], "little")
    val = (val & ~(mask << shift)) | ((idx & mask) << shift)
    src[off:off+4] = (val & 0xFFFFFFFF).to_bytes(4, "little")

    # 明文同步（Lucid 的 0x12：bit3-7 是摘要用的 hiddenNature，存的是 性格+10）
    mirror = cfg.get("mirror")
    if mirror and plain is not None:
        m_off = int(mirror["offset"], 16)
        m_mask = int(mirror["mask"], 16)
        m_shift = mirror.get("shift", 0)
        m_add = mirror.get("add", 0)
        keep = int(mirror.get("preserve", "0"), 16)
        pval = plain[m_off]
        lang = mirror.get("language")
        if lang is not None:
            pval = (lang & 0x07) | (((idx + m_add) & m_mask) << m_shift)
        else:
            pval = (pval & keep) | (((idx + m_add) & m_mask) << m_shift)
        plain[m_off] = pval & 0xFF
    return True


def read_ability_slot(subs, profile):
    cfg = profile.ability
    src = {"subs0": subs[0], "subs3": subs[3]}[cfg["source"]]
    off = int(cfg["offset"], 16)
    return (int.from_bytes(src[off:off+4], "little") >> cfg["shift"]) & int(cfg["mask"], 16)


def write_ability_slot(subs, profile, slot):
    cfg = profile.ability
    src = {"subs0": subs[0], "subs3": subs[3]}[cfg["source"]]
    off = int(cfg["offset"], 16)
    mask = int(cfg["mask"], 16)
    val = int.from_bytes(src[off:off+4], "little")
    val = (val & ~(mask << cfg["shift"])) | ((slot & mask) << cfg["shift"])
    src[off:off+4] = val.to_bytes(4, "little")


def get_ivs(subs, profile):
    shift = profile.iv_shift
    val = int.from_bytes(subs[3][0x04:0x08], "little")
    return [(val >> (shift + i * 5)) & 0x1F for i in range(6)]


def set_ivs(subs, profile, ivs):
    shift = profile.iv_shift
    keep = 0xFFFFFFFF
    for i in range(6):
        keep &= ~(0x1F << (shift + i * 5))
    val = int.from_bytes(subs[3][0x04:0x08], "little") & keep
    for i, v in enumerate(ivs):
        val |= (v & 0x1F) << (shift + i * 5)
    subs[3][0x04:0x08] = (val & 0xFFFFFFFF).to_bytes(4, "little")