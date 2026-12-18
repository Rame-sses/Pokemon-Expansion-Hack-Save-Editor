import sys, os, struct, shutil, csv, re, stat, tempfile, subprocess
import time
import json
import sys
from theme import apply_theme, make_pokeball_icon, app_icon
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem,
    QTabWidget, QHeaderView, QMessageBox, QFileDialog, QComboBox,
    QFormLayout, QSpinBox, QTextEdit, QDialog, QListWidget,
    QListWidgetItem, QInputDialog, QMenu, QCheckBox,
    QGroupBox, QGridLayout, QSplitter, QScrollArea, QAbstractItemView,
    QSizePolicy, QFrame, QAbstractSpinBox, QSlider, QLayout
)
from PyQt5.QtCore import QObject, QEvent


class WheelGuard(QObject):
    """滚轮一律不改 QSpinBox / QComboBox / QSlider 的值（只能点箭头或键入）。"""
    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Wheel and isinstance(
                obj, (QAbstractSpinBox, QComboBox, QSlider)):
            return True
        return False
from PyQt5.QtGui import (QKeySequence, QFont, QPainter, QColor, QBrush,
                         QPainterPath)
from PyQt5.QtWidgets import QStyledItemDelegate


_C_SEL = QColor("#DCEFD6")
_C_ALT = QColor("#F6FBF3")
_C_BG = QColor("#FFFFFF")


class RowCardDelegate(QStyledItemDelegate):
    """把每一行画成一张圆角卡片（首尾列各自只圆外侧角）。"""

    def __init__(self, cols, parent=None):
        super().__init__(parent)
        self.cols = cols
        self.radius = 12
        self.gap = 4

    def paint(self, painter, option, index):
        r = option.rect.adjusted(0, self.gap, 0, -self.gap)
        selected = bool(option.state & 0x00008000)   # QStyle.State_Selected
        col0 = index.column()
        if col0 != 0 and col0 != self.cols - 1:
            # 中间列只填色，不做圆角路径/抗锯齿，滚动时快很多
            painter.fillRect(r, _C_SEL if selected else
                             (_C_ALT if index.row() % 2 else _C_BG))
            opt = option
            opt.rect = r.adjusted(4, 0, -4, 0)
            super().paint(painter, opt, index)
            return

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        path = QPainterPath()
        rad = self.radius
        col = index.column()
        left_round = (col == 0)
        right_round = (col == self.cols - 1)
        x0, y0, x1, y1 = r.left(), r.top(), r.right(), r.bottom()
        path.moveTo(x0 + (rad if left_round else 0), y0)
        path.lineTo(x1 - (rad if right_round else 0), y0)
        if right_round:
            path.quadTo(x1, y0, x1, y0 + rad)
        path.lineTo(x1, y1 - (rad if right_round else 0))
        if right_round:
            path.quadTo(x1, y1, x1 - rad, y1)
        path.lineTo(x0 + (rad if left_round else 0), y1)
        if left_round:
            path.quadTo(x0, y1, x0, y1 - rad)
        path.lineTo(x0, y0 + (rad if left_round else 0))
        if left_round:
            path.quadTo(x0, y0, x0 + rad, y0)
        path.closeSubpath()

        if selected:
            fill, border = QColor("#DCEFD6"), QColor("#7CBE8F")
        elif index.row() % 2:
            fill, border = QColor("#F6FBF3"), QColor("#E2F0DE")
        else:
            fill, border = QColor("#FFFFFF"), QColor("#E2F0DE")
        painter.setBrush(QBrush(fill))
        painter.setPen(border)
        painter.drawPath(path)

        opt = option
        opt.rect = r.adjusted(10 if left_round else 4, 0, -10 if right_round else -4, 0)
        painter.restore()
        super().paint(painter, opt, index)


from PyQt5.QtWidgets import QShortcut
from PyQt5.QtCore import Qt, QSettings, QTimer, pyqtSignal
from data_names import MONS_LIST, MOVE_LIST, ABILITY_LIST, ITEM_LIST


class SwapTable(QTableWidget):
    """拖拽 = 交换两行；从另一张表拖过来 = 跨表转移。

    QTableWidget 自带的 InternalMove 是“插入式移动”，它会先搬 item 再让我们
    按“槽”列反推顺序，空行、隐藏行一混进来就自相矛盾，存档结构直接被搅乱。
    这里干脆不搬 item，只发出信号，由界面层交换/转移存档里的数据块。
    """
    swapRequested = pyqtSignal(int, int)
    transferRequested = pyqtSignal(str, int)   # (MIME 内容, 目标行)
    dragHover = pyqtSignal(int, int)           # (源行, 悬停行)
    dragLeft = pyqtSignal()
    MIME = "application/x-pese-mon"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._drag_row = -1
        self.drag_kind = "party"

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            idx = self.indexAt(ev.pos())
            self._drag_row = idx.row() if idx.isValid() else -1
        super().mousePressEvent(ev)

    def mimeData(self, items):
        from PyQt5.QtCore import QMimeData
        md = QMimeData()
        if items:
            md.setData(self.MIME, ("%s:%d" % (self.drag_kind, items[0].row())).encode())
        return md

    def dragEnterEvent(self, ev):
        if ev.mimeData().hasFormat(self.MIME):
            ev.setDropAction(Qt.MoveAction)
            ev.accept()
            return
        super().dragEnterEvent(ev)

    def dragMoveEvent(self, ev):
        if ev.mimeData().hasFormat(self.MIME):
            idx = self.indexAt(ev.pos())
            if (ev.source() is self and idx.isValid()
                    and self._drag_row >= 0 and idx.row() != self._drag_row):
                self.dragHover.emit(self._drag_row, idx.row())
            self._auto_scroll(ev.pos())
            ev.setDropAction(Qt.MoveAction)
            ev.accept()
            return
        super().dragMoveEvent(ev)

    def dragLeaveEvent(self, ev):
        self._stop_scroll()
        self.dragLeft.emit()
        super().dragLeaveEvent(ev)

    def _auto_scroll(self, pos):
        """拖动时靠近上下边缘才滚；用定时器小步连续滚，不会一顿一顿的。"""
        bar = self.verticalScrollBar()
        if not hasattr(self, "_scroll_timer"):
            self._scroll_timer = QTimer(self)
            self._scroll_timer.setInterval(30)
            self._scroll_timer.timeout.connect(self._scroll_tick)
            self._scroll_dir = 0
            self._scroll_depth = 0.0
        if bar.maximum() <= bar.minimum():
            return
        h = self.viewport().height()
        y = pos.y()
        margin = 46
        if y > h - margin:
            self._scroll_dir = 1
            self._scroll_depth = min(1.0, (y - (h - margin)) / float(margin))
        elif y < margin:
            self._scroll_dir = -1
            self._scroll_depth = min(1.0, (margin - y) / float(margin))
        else:
            self._scroll_dir = 0
            self._scroll_timer.stop()
            return
        if not self._scroll_timer.isActive():
            self._scroll_timer.start()

    def _scroll_tick(self):
        bar = self.verticalScrollBar()
        if not getattr(self, "_scroll_dir", 0):
            self._scroll_timer.stop()
            return
        step = max(1, int(1 + 2 * getattr(self, "_scroll_depth", 0.0)))
        bar.setValue(bar.value() + self._scroll_dir * step)

    def _stop_scroll(self):
        if hasattr(self, "_scroll_timer") and self._scroll_timer.isActive():
            self._scroll_timer.stop()
        self._scroll_dir = 0

    def dropEvent(self, ev):
        self._stop_scroll()
        md = ev.mimeData()
        idx = self.indexAt(ev.pos())
        if md.hasFormat(self.MIME) and ev.source() is not self:
            ev.setDropAction(Qt.IgnoreAction)
            ev.accept()
            if idx.isValid():
                self.transferRequested.emit(
                    bytes(md.data(self.MIME)).decode("utf-8", "ignore"), idx.row())
            return
        src = self._drag_row
        self._drag_row = -1
        if src < 0 or not idx.isValid():
            ev.ignore()
            return
        dst = idx.row()
        # 关键：把 drop 动作改成 IgnoreAction，Qt 才不会在拖拽结束后再自作主张
        # 地"移动/删除"源行（那正是之前结构被搅乱的原因）。
        ev.setDropAction(Qt.IgnoreAction)
        ev.accept()
        self.dragLeft.emit()          # 先撤掉拖动时的临时预览
        if dst != src:
            self.swapRequested.emit(src, dst)

# 经验曲线表（0=MediumFast,1=Erratic,2=Fluctuating,3=MediumSlow,4=Fast,5=Slow），
# 来自 Lucid/RnB Lua 的 curve 表，按物种 ID 索引。
_GROWTH = []
try:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "growth_curves.json"), encoding="utf-8") as _f:
        _GROWTH = json.load(_f)
except Exception:
    _GROWTH = []


def exp_required(curve, level):
    """与 Lucid/RnB Lua 的 expRequired 一致。"""
    n = max(1, int(level))
    if curve == 1:      # erratic
        if n <= 50:
            return (100 - n) * n ** 3 // 50
        if n <= 68:
            return (150 - n) * n ** 3 // 100
        if n <= 98:
            return ((1911 - 10 * n) // 3) * n ** 3 // 500
        return (160 - n) * n ** 3 // 100
    if curve == 2:      # fluctuating
        if n < 15:
            return (((n + 1) // 3) + 24) * n ** 3 // 50
        if n <= 36:
            return (n + 14) * n ** 3 // 50
        return ((n // 2) + 32) * n ** 3 // 50
    if curve == 3:      # medium slow
        return (6 * n ** 3) // 5 - 15 * n ** 2 + 100 * n - 140
    if curve == 4:      # fast
        return (4 * n ** 3) // 5
    if curve == 5:      # slow
        return (5 * n ** 3) // 4
    return n ** 3       # medium fast

from profile import (
    load_profile, read_nature, write_nature,
    read_ability_slot, write_ability_slot,
    get_ivs, set_ivs,
    read_moves, write_move,
)

def resource_path(rel):
    """兼容 PyInstaller 打包后的路径"""
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, rel)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), rel)


def _diag_writable(folder):
    """写不进去时收集一份诊断信息，方便定位到底是权限、沙箱还是杀软。"""
    lines = []
    try:
        lines.append("时间: " + time.strftime("%Y-%m-%d %H:%M:%S"))
        lines.append("程序: " + sys.executable)
        lines.append("打包运行: %s" % getattr(sys, "frozen", False))
        lines.append("工作目录: " + os.getcwd())
        lines.append("命令行: " + " ".join(sys.argv))
        lines.append("管理员: %s" % is_admin())
        try:
            import getpass
            lines.append("用户: " + getpass.getuser())
        except Exception:
            pass
        try:
            out = subprocess.run(["whoami", "/groups"], capture_output=True,
                                 creationflags=0x08000000)
            txt = out.stdout.decode("mbcs", "ignore")
            for ln in txt.splitlines():
                if ("S-1-16" in ln) or ("强制" in ln) or ("Mandatory" in ln):
                    lines.append("令牌级别: " + " ".join(ln.split()))
        except Exception as e:
            lines.append("令牌查询失败: %s" % e)
        try:
            import ctypes
            in_job = ctypes.c_int(0)
            ctypes.windll.kernel32.IsProcessInJob(
                ctypes.windll.kernel32.GetCurrentProcess(), None,
                ctypes.byref(in_job))
            lines.append("处于作业对象(沙箱): %s" % bool(in_job.value))
        except Exception as e:
            lines.append("作业查询失败: %s" % e)

        probes = [("存档目录", folder),
                  ("系统临时目录", tempfile.gettempdir()),
                  ("程序目录", os.path.dirname(os.path.abspath(sys.executable)))]
        for label, p in probes:
            f = os.path.join(p, ".pese_probe")
            try:
                with open(f, "wb") as fh:
                    fh.write(b"x")
                os.remove(f)
                lines.append("%s 可写: 是  (%s)" % (label, p))
            except OSError as e:
                lines.append("%s 不可写: %s  (%s)" % (label, e, p))

        try:
            out = subprocess.run(["tasklist", "/fo", "csv", "/nh"],
                                 capture_output=True, creationflags=0x08000000)
            txt = out.stdout.decode("mbcs", "ignore")
            keys = ("hips", "huorong", "360", "qqpc", "avp", "kxe", "ekrn",
                    "avast", "avg", "baidusd", "usrn", "mcafee", "norton")
            hits = []
            for ln in txt.splitlines():
                low = ln.lower()
                if any(k in low for k in keys):
                    hits.append(ln.split(",")[0].strip('"'))
            lines.append("安全软件进程: " + (", ".join(hits) if hits else "未发现"))
        except Exception:
            pass
    except Exception as e:
        lines.append("诊断过程出错: %s" % e)

    try:
        path = os.path.join(tempfile.gettempdir(), "pese_diag.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return path
    except Exception:
        return None


def relaunch_as_admin(save_path=None):
    """用 UAC 提权重开本程序（并带上要打开的存档），成功返回 True。"""
    try:
        import ctypes
        quoted = '"%s"' % save_path if save_path else ""
        if getattr(sys, "frozen", False):
            exe = sys.executable
            params = quoted
            workdir = os.path.dirname(exe)
        else:
            exe = sys.executable
            params = '"%s"' % os.path.abspath(__file__)
            if quoted:
                params += " " + quoted
            workdir = os.path.dirname(os.path.abspath(__file__))
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, workdir, 1)
        return rc > 32
    except Exception:
        return False


def is_admin():
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def cleanup_legacy_task():
    """旧版本登记过「管理员计划任务」的话，这里顺手清掉。"""
    try:
        qs = QSettings("MyTools", "SaveEditor")
        if not qs.contains("elevate_mode"):
            return
        qs.remove("elevate_mode")
        subprocess.run(["schtasks", "/Delete", "/F", "/TN",
                        "PokemonExpansionSaveEditor"],
                       capture_output=True, creationflags=0x08000000)
    except Exception:
        pass

# ---------- profile 驱动加载 ----------
PROFILE = None
SPECIES_NAMES = {}
ITEM_NAMES = {}
MOVE_NAMES = {}
ABILITY_NAMES = {}
BAG_POCKETS = []
BASE_STATS = {}      # 物种 ID -> [HP, 攻击, 防御, 速度, 特攻, 特防]
GROWTH_MAP = {}      # 物种 ID -> 成长曲线编号（按改版）

# 能力值相关：性格加成（0=攻击 1=防御 2=速度 3=特攻 4=特防）
def nature_multipliers(nature_idx):
    m = [10, 10, 10, 10, 10]
    if nature_idx is not None and 0 <= nature_idx < 25:
        up, down = nature_idx // 5, nature_idx % 5
        if up != down:
            m[up] = 11
            m[down] = 9
    return m


def calc_stats(species_id, level, ivs, evs, nature_idx):
    """按三代公式算能力值，返回 [HP上限, 攻击, 防御, 速度, 特攻, 特防]；没有种族值返回 None。"""
    base = BASE_STATS.get(species_id)
    if not base or not (1 <= int(level) <= 100):
        return None
    if PROFILE is not None and PROFILE.ev_ignored:
        evs = [0] * 6
    lv = int(level)
    hp = ((2 * base[0] + ivs[0] + evs[0] // 4) * lv) // 100 + lv + 10
    out = [hp]
    m = nature_multipliers(nature_idx)
    for k in range(5):
        v = ((2 * base[k + 1] + ivs[k + 1] + evs[k + 1] // 4) * lv) // 100 + 5
        out.append((v * m[k]) // 10)
    return out


def list_profiles():
    """扫描 profiles/ 目录，返回 [(显示名, 文件名不含.json), ...]"""
    d = resource_path("profiles")
    if not os.path.isdir(d):
        return []
    result = []
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".json"):
            continue
        path = os.path.join(d, fn)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            result.append((data.get("name", fn[:-5]), fn[:-5]))
        except Exception:
            continue
    return result


def _load_json_intkeys(path):
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return {int(k): v for k, v in json.load(f).items()}
    except Exception as e:
        print(f"加载 {os.path.basename(path)} 失败: {e}")
        return {}

_CURRENT_PROFILE_ID = None

def _current_profile_id():          # ← 放这里
    return _CURRENT_PROFILE_ID

def _load_names(key, fallback="species_names.json"):
    rel = PROFILE.name_path(key)
    if not rel:
        rel = fallback
    full = resource_path(os.path.join("names", rel))
    if not os.path.exists(full):
        print(f"警告：names/{rel} 不存在")
        return {}
    return _load_json_intkeys(full)


def _load_map(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return {int(k): v for k, v in json.load(f).items()}
    except Exception:
        return {}


def _load_growth(profile_id):
    """官方曲线打底，改版的覆盖在上面。"""
    out = _load_map(resource_path(os.path.join("profiles", "_official", "growth.json")))
    out.update(_load_map(resource_path(os.path.join("profiles", profile_id, "growth.json"))))
    return out


def _load_base_stats(profile_id):
    """官方种族值打底，改版的覆盖在上面。"""
    out = _load_map(resource_path(os.path.join("profiles", "_official", "base_stats.json")))
    out.update(_load_map(resource_path(os.path.join("profiles", profile_id, "base_stats.json"))))
    return out


def load_profile_data(profile_id, light=False):
    """light=True 只加载改版参数（识别改版时用），跳过几百 KB 的名称/种族值表。"""
    global PROFILE, SPECIES_NAMES, ITEM_NAMES, MOVE_NAMES, ABILITY_NAMES, BAG_POCKETS, _CURRENT_PROFILE_ID
    _CURRENT_PROFILE_ID = profile_id

    PROFILE = load_profile(resource_path(f"profiles/{profile_id}.json"))
    BAG_POCKETS = PROFILE.bag_pockets

    if light:
        return

    SPECIES_NAMES = _load_names("species")
    ITEM_NAMES = _load_names("item")
    MOVE_NAMES = _load_names("move")
    ABILITY_NAMES = _load_names("ability")

    global BASE_STATS, GROWTH_MAP
    BASE_STATS = _load_base_stats(profile_id)
    GROWTH_MAP = _load_growth(profile_id)

    print(f"当前改版: {PROFILE.name}")
    print(f"  物种: {len(SPECIES_NAMES)}  物品: {len(ITEM_NAMES)}  "
          f"招式: {len(MOVE_NAMES)}  特性: {len(ABILITY_NAMES)}  "
          f"种族值: {len(BASE_STATS)}")


_profiles = list_profiles()
if _profiles:
    load_profile_data(_profiles[0][1])
else:
    print("警告：profiles/ 目录为空，未加载任何改版配置")

SECTOR_SIZE = 0x1000
SECTOR_DATA_SIZE = 0xF80
SECTOR_SIGNATURE = 0x08012025

S2_PLAYER_NAME = 0x00
S2_GENDER = 0x08
S2_TRAINER_ID = 0x0A
S2_PLAYTIME_HOURS = 0x0E
S2_PLAYTIME_MINUTES = 0x10
S2_PLAYTIME_SECONDS = 0x11

S1_PARTY_COUNT = 0x234
S1_PARTY = 0x238
S1_MONEY = 0x490
S1_COINS = 0x494
S1_FLAGS = 0x1270
S1_BAG_ITEMS = 0x560
S1_BAG_KEYITEMS = 0x5D8
S1_BAG_POKEBALLS = 0x650
S1_BAG_TMHM = 0x690
S1_BAG_BERRIES = 0x790

STORAGE_BOXES = 0x04
BOX_COUNT = 14
BOX_SLOTS = 30
BOX_MON_SIZE = 80
BOX_NAMES = 0x8344
BOX_WALLPAPERS = 0x83C2

PARTY_SIZE = 6
PARTY_MON_SIZE = 100
PLAYER_NAME_LEN = 7
POKEMON_NAME_LEN = 10
OT_NAME_LEN = 7

NATURES_EN = [
    "Hardy", "Lonely", "Brave", "Adamant", "Naughty",
    "Bold", "Docile", "Relaxed", "Impish", "Lax",
    "Timid", "Hasty", "Serious", "Jolly", "Naive",
    "Modest", "Mild", "Quiet", "Bashful", "Rash",
    "Calm", "Gentle", "Sassy", "Careful", "Quirky",
]

IV_NAMES_EN = ["HP", "Atk", "Def", "SpA", "SpD", "Spe"]

SUBSTRUCT_ORDER = [
    (0,1,2,3),(0,1,3,2),(0,2,1,3),(0,3,1,2),(0,2,3,1),(0,3,2,1),
    (1,0,2,3),(1,0,3,2),(2,0,1,3),(3,0,1,2),(2,0,3,1),(3,0,2,1),
    (1,2,0,3),(1,3,0,2),(2,1,0,3),(3,1,0,2),(2,3,0,1),(3,2,0,1),
    (1,2,3,0),(1,3,2,0),(2,1,3,0),(3,1,2,0),(2,3,1,0),(3,2,1,0),
]

def u16(d,o): return struct.unpack_from('<H',d,o)[0]
def u32(d,o): return struct.unpack_from('<I',d,o)[0]
def put_u16(d,o,v): struct.pack_into('<H',d,o,v&0xFFFF)
def put_u32(d,o,v): struct.pack_into('<I',d,o,v&0xFFFFFFFF)

def calc_cs(data, size):
    s = 0
    for i in range(0, size, 4):
        chunk = data[i:i+4]
        if len(chunk) < 4:
            chunk += b'\x00'*(4-len(chunk))
        s = (s + struct.unpack('<I', chunk)[0]) & 0xFFFFFFFF
    return ((s>>16)+(s&0xFFFF))&0xFFFF

def get_species_name(species_id):
    if species_id == 0:
        return ""
    return SPECIES_NAMES.get(species_id, f"未知物种({species_id})")

def get_item_name(item_id):
    if item_id == 0:
        return ""
    return ITEM_NAMES.get(item_id, f"未知物品({item_id})")

def _load_json_intkeys(name):
    path = resource_path(name)
    if not os.path.exists(path):
        print(f"未找到 {name}")
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return {int(k): v for k, v in json.load(f).items()}
    except Exception as e:
        print(f"加载 {name} 失败: {e}")
        return {}

def get_move_name(mid):
    if not mid:
        return ""
    return MOVE_NAMES.get(mid, f"未知招式({mid})")

def get_ability_name(species_id, slot):
    if species_id <= 0:
        return "无"
    # names/*/ability_names.json 是按 species*3+slot 展平的（每个物种 3 个槽）
    idx = species_id * 3 + slot
    return ABILITY_NAMES.get(idx, "无")

def _calc_level_from_exp(species_id, exp):
    """用 Medium Fast 曲线 n^3 粗略反算等级，用于箱子导出"""
    exp &= 0x1FFFFF   # 1.2.14 的 exp 只有 21 位，高位是第 11/12 个昵称字符
    for level in range(100, 0, -1):
        if exp >= level ** 3:
            return level
    return 1

def format_mon_showdown(mon, level):
    species_id = u16(mon['subs'][0], 0x00) & 0x7FF
    item_id = u16(mon['subs'][0], 0x02)

    # 性格
    nature_idx = read_nature(mon['subs'], PROFILE)
    if nature_idx is None or (nature_idx == 0 and PROFILE.nature.get('zero_means_pid', False)):
        # 字段为 0 = 没有薄荷覆盖，游戏按 PID%25 显示
        nature_idx = mon['pid'] % 25

    # 特性槽
    ability_slot = read_ability_slot(mon['subs'], PROFILE)

    # 物种英文名
    if 0 < species_id <= len(MONS_LIST):
        species_name = MONS_LIST[species_id - 1]
    else:
        species_name = f"UnknownSpecies({species_id})"

    # 道具
    item_name = ""
    if item_id and ITEM_LIST and 0 < item_id <= len(ITEM_LIST):
        cand = ITEM_LIST[item_id - 1]
        if cand and cand != "Poke Ball":
            item_name = cand

    # 特性英文名
    ability_name = ""
    ab_idx = species_id * 3 + ability_slot
    if 0 <= ab_idx < len(ABILITY_LIST):
        cand = ABILITY_LIST[ab_idx]
        if cand and cand.lower() != "none":
            ability_name = cand

    # 性格英文
    nature_name = NATURES_EN[nature_idx] if 0 <= nature_idx < 25 else "Hardy"

    # IV
    ivs_raw = get_ivs(mon['subs'], PROFILE)
    ivs = [ivs_raw[0], ivs_raw[1], ivs_raw[2], ivs_raw[4], ivs_raw[5], ivs_raw[3]]

    # 招式
    move_ids = read_moves(mon['subs'], PROFILE)
    moves = []
    for mid in move_ids:
        if mid == 0:
            continue
        if 0 <= mid < len(MOVE_LIST):
            mname = MOVE_LIST[mid]
            if mname:
                moves.append(mname)
        else:
            moves.append(f"UnknownMove({mid})")

    header = species_name
    if item_name:
        header += f" @ {item_name}"

    lines = [header]
    if ability_name:
        lines.append(f"Ability: {ability_name}")
    lines.append(f"Level: {level}")
    lines.append(f"{nature_name} Nature")

    if any(iv != 31 for iv in ivs):
        iv_str = " / ".join(f"{iv} {n}" for iv, n in zip(ivs, IV_NAMES_EN))
        lines.append(f"IVs: {iv_str}")

    for m in moves:
        lines.append(f"- {m}")

    return "\n".join(lines)

# ==================== 码表 ====================
GEN3_DECODE = {}
GEN3_ENCODE = {}
for i,c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ"):
    GEN3_DECODE[0xBB+i]=c; GEN3_ENCODE[c]=0xBB+i
for i,c in enumerate("abcdefghijklmnopqrstuvwxyz"):
    GEN3_DECODE[0xD5+i]=c; GEN3_ENCODE[c]=0xD5+i
for i,c in enumerate("0123456789"):
    GEN3_DECODE[0xA1+i]=c; GEN3_ENCODE[c]=0xA1+i
GEN3_DECODE[0x00]=' '; GEN3_DECODE[0x1B]='é'
GEN3_DECODE[0xAB]='!'; GEN3_DECODE[0xAC]='?'
GEN3_DECODE[0xAD]='.'; GEN3_DECODE[0xB8]=','
GEN3_ENCODE['é']=0x1B; GEN3_ENCODE['!']=0xAB
GEN3_ENCODE['?']=0xAC; GEN3_ENCODE['.']=0xAD; GEN3_ENCODE[',']=0xB8

# Gen3 25 种性格
NATURES = [
    "勤奋", "怕寂寞", "勇敢", "固执", "顽皮",
    "大胆", "坦率", "悠闲", "淘气", "乐天",
    "胆小", "急躁", "认真", "爽朗", "天真",
    "内敛", "慢吞吞", "冷静", "害羞", "马虎",
    "温和", "温顺", "狂妄", "慎重", "浮躁",
]
NATURE_EFFECTS = [
    "", "  +攻击 / -防御", "  +攻击 / -速度", "  +攻击 / -特攻", "  +攻击 / -特防",
    "  +防御 / -攻击", "", "  +防御 / -速度", "  +防御 / -特攻", "  +防御 / -特防",
    "  +速度 / -攻击", "  +速度 / -防御", "", "  +速度 / -特攻", "  +速度 / -特防",
    "  +特攻 / -攻击", "  +特攻 / -防御", "  +特攻 / -速度", "", "  +特攻 / -特防",
    "  +特防 / -攻击", "  +特防 / -防御", "  +特防 / -速度", "  +特防 / -特攻", "",
]


def nature_label(i):
    return NATURES[i] + NATURE_EFFECTS[i]

class JiulvCodec:
    VALID_QU = [q for q in range(0x01,0x12) if q!=0x06]
    WEI_COUNT = 0xF7
    def __init__(self):
        self.h2c={}; self.c2h={}
        count=0; max_slots=len(self.VALID_QU)*self.WEI_COUNT
        for hi in range(0xB0,0xD8):
            for lo in range(0xA1,0xFF):
                try: ch=bytes([hi,lo]).decode('gbk')
                except: continue
                if count>=max_slots: break
                qu=self.VALID_QU[count//self.WEI_COUNT]
                wei=count%self.WEI_COUNT
                self.h2c[ch]=(qu,wei); self.c2h[(qu,wei)]=ch
                count+=1
    def is_cn(self,b): return 0x01<=b<=0x11 and b!=0x06
    def decode(self,data,max_len):
        out=[]; i=0
        while i<len(data) and len(out)<max_len:
            b=data[i]
            if b==0xFF: break
            if b==0x00: out.append(' '); i+=1; continue
            if self.is_cn(b) and i+1<len(data):
                ch=self.c2h.get((b,data[i+1]))
                if ch: out.append(ch); i+=2; continue
            eng=GEN3_DECODE.get(b)
            out.append(eng if eng else f'<{b:02X}>'); i+=1
        return ''.join(out).rstrip()
    def encode(self,text,max_bytes):
        out=bytearray()
        for ch in text:
            if ch==' ': b=b'\x00'
            elif ch in self.h2c:
                qu,wei=self.h2c[ch]; b=bytes([qu,wei])
            elif ch in GEN3_ENCODE: b=bytes([GEN3_ENCODE[ch]])
            else: raise ValueError(f'无法编码: {ch!r}')
            if len(out)+len(b)>max_bytes: break
            out.extend(b)
        if len(out)<max_bytes: out.append(0xFF)
        return bytes(out)

# ==================== 宝可梦解析 ====================
def parse_box_mon(data, off=0):
    pid = u32(data, off)
    otid = u32(data, off + 4)
    nlen = PROFILE.nickname_len
    _raw = bytes(data[off + 8:off + 8 + nlen])
    _p7d = _raw[:1] == b'\x7d'
    nick = _raw[1:] if _p7d else _raw
    sec = PROFILE.secure_offset
    secure = bytes(data[off + sec:off + sec + 48])
    key = pid ^ otid
    dec = bytearray(48)
    for i in range(0, 48, 4):
        put_u32(dec, i, u32(secure, i) ^ key)

    order = SUBSTRUCT_ORDER[pid % 24]  # (p0, p1, p2, p3)
    subs = [None] * 4
    for type_id, pos in enumerate(order):
        subs[type_id] = bytes(dec[pos * 12:(pos + 1) * 12])

    return {'pid': pid, 'otid': otid, 'nick': nick, 'nick7d': _p7d,
            'secure': secure, 'subs': subs}

def get_species(mon):
    if mon['pid']==0 or mon['subs'][0] is None: return 0
    return u16(mon['subs'][0], 0) & PROFILE.species_mask

# ==================== 存档 ====================
class SaveFile:
    def __init__(self, path):
        self.path = path
        with open(path, 'rb') as f:
            self.raw = bytearray(f.read())
        self.file_size = len(self.raw)

        self.sectors = []
        for i in range(32):
            st = i * 0x1000
            if st + 0x1000 > len(self.raw):
                break
            sec = self.raw[st:st+0x1000]
            self.sectors.append({
                'phys': i, 'start': st,
                'id': u16(sec, 0xFF4),
                'checksum': u16(sec, 0xFF6),
                'signature': u32(sec, 0xFF8),
                'counter': u32(sec, 0xFFC),
                'valid': u32(sec, 0xFF8) == SECTOR_SIGNATURE,
            })
        for s in self.sectors:
            sec = self.raw[s['start']:s['start']+0x1000]
            s['size'] = self._detect_size(sec, s['checksum'])

        # 两个槽各自按 id 建立映射
        self.by_id_A = {s['id']: s for s in self.sectors[0:14] if s['valid']}
        self.by_id_B = {s['id']: s for s in self.sectors[14:28] if s['valid']}

        # 当前加载用的槽（优先 A，counter 大的赢）
        self.base = self._select_slot()
        self.slot_name = 'A' if self.base == 0 else ('B' if self.base == 14 else '?')
        self.by_id = self.by_id_A if self.base == 0 else self.by_id_B

        # 缓冲区
        self.sb2 = bytearray(0xF80)
        self.sb1 = bytearray(4 * 0xF80)
        self.storage = bytearray(9 * 0xF80)
        self._load_blocks()

    def set_pokemon_species(self, data, off, new_species):
        """修改指定宝可梦的物种，自动重加密 + 重算宝可梦 checksum"""
        pid = u32(data, off)
        otid = u32(data, off + 4)
        key = pid ^ otid

        secure = bytearray(data[off + PROFILE.secure_offset:
                                off + PROFILE.secure_offset + 48])
        dec = bytearray(48)
        for i in range(0, 48, 4):
            put_u32(dec, i, u32(secure, i) ^ key)

        order = SUBSTRUCT_ORDER[pid % 24]
        growth_pos = order[0]  # type0(Growth) 所在物理位置
        put_u16(dec, growth_pos * 12, new_species)

        for i in range(0, 48, 4):
            put_u32(secure, i, u32(dec, i) ^ key)
        data[off + PROFILE.secure_offset:
             off + PROFILE.secure_offset + 48] = secure

        checksum = 0
        for i in range(0, 48, 2):
            checksum = (checksum + u16(dec, i)) & 0xFFFF
        put_u16(data, off + PROFILE.checksum_offset, checksum)

    def get_pokemon_species(self, data, off):
        mon = parse_box_mon(data, off)
        if not mon['subs'][0]:
            return 0
        return u16(mon['subs'][0], 0) & PROFILE.species_mask

    def _detect_size(self, sec, expected):
        if expected == 0:
            return 0xF80
        # 前缀和（按 u32 字累加，和 calc_cs 的算法一致），一次遍历判断所有候选长度
        words = 0xF80 // 4
        prefix = [0] * (words + 1)
        acc = 0
        for i in range(words):
            acc = (acc + u32(sec, i * 4)) & 0xFFFFFFFF
            prefix[i + 1] = acc
        for size in range(0xF80, 0, -4):
            s = prefix[size // 4]
            if (((s >> 16) + (s & 0xFFFF)) & 0xFFFF) == expected:
                return size
        return 0xF80

    def _select_slot(self):
        def ok(base):
            return all(self.sectors[base+i]['valid'] for i in range(14))
        def cnt(base):
            return max(self.sectors[base+i]['counter'] for i in range(14))
        ao, bo = ok(0), ok(14)
        ac, bc = cnt(0), cnt(14)
        if ao and bo:
            return 0 if ac >= bc else 14
        if ao:
            return 0
        if bo:
            return 14
        return None

    def _load_blocks(self):
        s = self.by_id.get(0)
        if s:
            self.sb2[:] = self.raw[s['start']:s['start']+0xF80]
        for i in range(1, 5):
            s = self.by_id.get(i)
            if s:
                off = (i-1) * 0xF80
                self.sb1[off:off+0xF80] = self.raw[s['start']:s['start']+0xF80]
        for i in range(5, 14):
            s = self.by_id.get(i)
            if s:
                off = (i-5) * 0xF80
                self.storage[off:off+0xF80] = self.raw[s['start']:s['start']+0xF80]

    # ---------- 字段访问 ----------
    @property
    def key(self):
        return u32(self.sb2, PROFILE.encryption_key_offset)

    def get_money(self): return u32(self.sb1, PROFILE.money_offset) ^ self.key
    def set_money(self, v): put_u32(self.sb1, PROFILE.money_offset, v ^ self.key)

    def get_coins(self): return u16(self.sb1, PROFILE.coins_offset) ^ (self.key & 0xFFFF)
    def set_coins(self, v): put_u16(self.sb1, PROFILE.coins_offset, v ^ (self.key & 0xFFFF))

    def get_flag(self, fid):
        return (self.sb1[PROFILE.flags_offset + fid // 8] >> (fid & 7)) & 1

    def set_flag(self, fid, value):
        off = PROFILE.flags_offset + fid // 8
        if value:
            self.sb1[off] |= (1 << (fid & 7))
        else:
            self.sb1[off] &= ~(1 << (fid & 7))

    def get_bag(self, pocket_off, slot):
        off = pocket_off + slot * 4
        item = u16(self.sb1, off)
        qty = u16(self.sb1, off + 2) ^ (self.key & 0xFFFF) if item else 0
        return item, qty

    def set_bag(self, pocket_off, slot, item, qty):
        off = pocket_off + slot * 4
        put_u16(self.sb1, off, item)
        if item:
            put_u16(self.sb1, off + 2, qty ^ (self.key & 0xFFFF))
        else:
            put_u16(self.sb1, off + 2, 0)

    def get_party_count(self): return self.sb1[S1_PARTY_COUNT]

    def get_party_mon(self, idx):
        off = S1_PARTY + idx * PROFILE.party_mon_size
        return parse_box_mon(self.sb1, off), self.sb1[off + PROFILE.level_offset]

    def get_box_mon(self, box, slot):
        off = STORAGE_BOXES + (box * BOX_SLOTS + slot) * PROFILE.box_mon_size
        return parse_box_mon(self.storage, off)

    def set_party_nick(self, idx, nick):
        off = S1_PARTY + idx * PROFILE.party_mon_size + 8
        n = PROFILE.nickname_len
        self.sb1[off:off+n] = nick[:n].ljust(n, b'\xFF')

    def set_box_nick(self, box, slot, nick):
        off = STORAGE_BOXES + (box * BOX_SLOTS + slot) * PROFILE.box_mon_size + 8
        n = PROFILE.nickname_len
        self.storage[off:off+n] = nick[:n].ljust(n, b'\xFF')

    def set_party_level(self, idx, level):
        self.sb1[S1_PARTY + idx * PROFILE.party_mon_size + PROFILE.level_offset] = level & 0xFF

    def heal_party(self):
        """清零状态、满 HP"""
        if not PROFILE.heal_supported:
            return
        count = self.get_party_count()
        for i in range(count):
            off = S1_PARTY + i * PROFILE.party_mon_size
            # status (0x50) 清零
            put_u32(self.sb1, off + 0x50, 0)
            # hp = maxHP（0x56 / 0x58）
            max_hp = u16(self.sb1, off + 0x58)
            put_u16(self.sb1, off + 0x56, max_hp)

    def write_substruct(self, data, off, subs, new_pid=None):
        """把逻辑子块 subs[0..3] 写回 secure 区，重算宝可梦 checksum。
           如果 new_pid 不为空，先改 PID，再按新 PID 的子块顺序重排、重新加密。"""
        old_pid = u32(data, off)
        otid = u32(data, off + 4)

        if new_pid is not None and new_pid != old_pid:
            put_u32(data, off, new_pid)
            pid = new_pid
        else:
            pid = old_pid

        key = pid ^ otid
        order = SUBSTRUCT_ORDER[pid % 24]
        dec = bytearray(48)
        for type_id, pos in enumerate(order):
            dec[pos * 12:(pos + 1) * 12] = bytes(subs[type_id])

        secure = bytearray(48)
        for i in range(0, 48, 4):
            put_u32(secure, i, u32(dec, i) ^ key)
        sec = PROFILE.secure_offset
        data[off + sec:off + sec + 48] = secure

        checksum = 0
        for i in range(0, 48, 2):
            checksum = (checksum + u16(dec, i)) & 0xFFFF
        put_u16(data, off + PROFILE.checksum_offset, checksum)

    def adjust_pid_for_nature(self, pid, target_nature):
        """改 PID 使 PID % 25 = target_nature，保持性别位(bit0)不变，闪光状态可能变"""
        base = pid & ~0xFFFF
        want_gender = pid & 1
        for low in range(0x10000):
            cand = (base | low) & 0xFFFFFFFF
            if cand % 25 == target_nature and (cand & 1) == want_gender:
                return cand
        return pid

    @staticmethod
    def shiny_value(pid, otid):
        """Gen3/expansion 闪光值：TID ^ SID ^ PID_hi ^ PID_lo，< 8 即闪光"""
        return ((pid >> 16) ^ (pid & 0xFFFF) ^
                (otid >> 16) ^ (otid & 0xFFFF)) & 0xFFFF

    def is_shiny_pid(self, pid, otid):
        return self.shiny_value(pid, otid) < PROFILE.shiny_max

    def make_pid(self, pid, otid, shiny=None, nature=None, keep_low_byte=False):
        """按需修改闪光状态 / 性格(PID%25)。
        keep_low_byte=True 时保留整个低字节（性别、特性位都不变）。
        shiny=None 保持当前闪光状态；nature=None 保持当前性格。"""
        target_nature = (pid % 25) if nature is None else (nature % 25)
        want_shiny = self.is_shiny_pid(pid, otid) if shiny is None else bool(shiny)
        ot_xor = (otid >> 16) ^ (otid & 0xFFFF)
        low_byte = pid & 0xFF
        want_bit = pid & 1
        hi0 = (pid >> 16) & 0xFFFF

        for dh in range(0x8000):
            his = [hi0] if dh == 0 else [(hi0 + dh) & 0xFFFF,
                                          (hi0 - dh) & 0xFFFF]
            for hi in his:
                base = hi ^ ot_xor
                if want_shiny:
                    lows = [base ^ k for k in range(PROFILE.shiny_max)]
                else:
                    lows = range(0x10000)
                for low in lows:
                    if keep_low_byte:
                        if (low & 0xFF) != low_byte:
                            continue
                    elif (low & 1) != want_bit:
                        continue
                    cand = (hi << 16) | low
                    if (self.shiny_value(cand, otid) < PROFILE.shiny_max) != want_shiny:
                        continue
                    if cand % 25 != target_nature:
                        continue
                    return cand
        return pid

    def make_shiny_pid(self, pid, otid, shiny=True):
        # 闪光同时也保留 PID%25（摘要性格）和低字节（性别/特性）
        return self.make_pid(pid, otid, shiny=shiny,
                             nature=pid % 25, keep_low_byte=True)

    # ---------- 写回 ----------
    def _write_blocks_to_slot(self, by_id):
        s = by_id.get(0)
        if s:
            self.raw[s['start']:s['start']+0xF80] = self.sb2
        for i in range(1, 5):
            s = by_id.get(i)
            if s:
                off = (i-1) * 0xF80
                self.raw[s['start']:s['start']+0xF80] = self.sb1[off:off+0xF80]
        for i in range(5, 14):
            s = by_id.get(i)
            if s:
                off = (i-5) * 0xF80
                self.raw[s['start']:s['start']+0xF80] = self.storage[off:off+0xF80]

    def save(self, path=None, dual_write=True):
        if path is None:
            path = self.path

        valid_counters = [s['counter'] for s in self.sectors if s['valid']]
        new_counter = (max(valid_counters) + 1) if valid_counters else 1

        # 游戏用 gSaveCounter % 2 决定写到哪个槽：
        #   偶数 → 槽 A（物理 0），奇数 → 槽 B（物理 14）。
        # 计数器的奇偶必须和目标槽一致，否则游戏会判定该槽无效，
        # 回退到另一个旧槽——这正是“改了存档但游戏不读”的原因。
        target_base = 0 if (new_counter % 2) == 0 else 14
        other_base = 14 - target_base

        # 两个槽都写入新数据（防止游戏回退到另一个槽时读到旧数据）；
        # 只有 target 槽拿到新计数器，另一个槽保留旧计数器作为“较旧备份”。
        for base in (target_base, other_base):
            byid = self.by_id_A if base == 0 else self.by_id_B
            if byid:
                self._write_blocks_to_slot(byid)

        for base in (target_base, other_base):
            for i in range(14):
                if base + i >= len(self.sectors):
                    continue
                s = self.sectors[base + i]
                if not s['valid']:
                    continue
                sec = self.raw[s['start']:s['start'] + 0x1000]
                put_u16(self.raw, s['start'] + 0xFF6, calc_cs(sec, s['size']))
                if base == target_base:
                    put_u32(self.raw, s['start'] + 0xFFC, new_counter)
                    s['counter'] = new_counter

        self.base = target_base
        self.slot_name = 'A' if target_base == 0 else 'B'
        self.by_id = self.by_id_A if target_base == 0 else self.by_id_B

        # 2. 只读属性自动去掉；真被占用/没权限再报错
        if not os.access(path, os.W_OK):
            try:
                os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
            except OSError:
                pass
        if not os.access(path, os.W_OK):
            raise PermissionError(
                f"文件不可写，检查是否只读或被模拟器占用: {path}")

        # 3. 备份（同目录建不了文件就退到系统临时目录）
        bak = path + ".bak"
        bak_path = bak
        try:
            if not os.path.exists(bak):
                shutil.copy2(path, bak)
        except OSError:
            try:
                alt_bak = os.path.join(
                    tempfile.gettempdir(), os.path.basename(path) + ".bak")
                shutil.copy2(path, alt_bak)
                bak_path = alt_bak
            except OSError:
                bak_path = None

        # 4. 三种写法依次尝试
        tmp = path + ".tmp"
        written = False
        errs = []

        # 4.1 同目录临时文件 + 原子替换（首选）
        try:
            with open(tmp, "wb") as f:
                f.write(self.raw)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
            written = True
        except OSError as e:
            errs.append(("同目录临时文件", e))
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass

        # 4.2 直接覆盖原文件（有些目录只允许改文件、不允许新建文件）
        if not written:
            try:
                try:
                    os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
                except OSError:
                    pass
                with open(path, "wb") as f:
                    f.write(self.raw)
                    f.flush()
                    os.fsync(f.fileno())
                # 非原子写入必须回读校验，确认没有写坏
                with open(path, "rb") as f:
                    back = f.read()
                if back != bytes(self.raw):
                    raise OSError(
                        "直接覆盖后回读校验不一致，存档可能已损坏！\n"
                        f"备份在：{bak_path}")
                written = True
            except OSError as e:
                errs.append(("直接覆盖", e))

        # 4.3 写到系统临时目录，让用户自己拷回去
        if not written:
            alt = os.path.join(tempfile.gettempdir(), os.path.basename(path))
            try:
                with open(alt, "wb") as f:
                    f.write(self.raw)
                    f.flush()
                    os.fsync(f.fileno())
            except OSError as e:
                errs.append(("系统临时目录", e))
                alt = None
            msg = ["写入失败：这个文件夹不允许新建/修改文件。",
                   f"存档：{path}"]
            for name, e in errs:
                msg.append(f"  · {name}：{e}")
            if alt:
                msg.append("")
                msg.append("已经把你改好的存档写好一份，手动复制回原位置即可：")
                msg.append(f"  {alt}")
            msg.append("")
            msg.append("建议：1) 完全关闭模拟器；2) 右键 .sav → 属性 → 取消「只读」；")
            msg.append("      3) 把存档复制到 C:\\\\temp\\\\ 再打开编辑（那里一定能写）。")
            msg.append("")
            msg.append("另外：如果本程序是从聊天窗口/其他程序的「打开文件」启动的，")
            msg.append("那个环境可能禁掉了对这个盘的写入——请到资源管理器里双击 exe 再试。")
            raise OSError("\n".join(msg))

        self.__init__(path)
        return self.verify_money()

    def verify_money(self):
        """重新读文件，返回 (槽A money, 槽B money, keyA, keyB)"""
        result = []
        with open(self.path, 'rb') as f:
            data = f.read()
        for base in (0, 14):
            by_id = {}
            for i in range(14):
                st = (base+i)*0x1000
                sec = data[st:st+0x1000]
                if u32(sec, 0xFF8) == SECTOR_SIGNATURE:
                    by_id[u16(sec, 0xFF4)] = sec
            if 0 in by_id and 1 in by_id:
                sb2 = by_id[0]
                sb1 = b''.join(by_id.get(i, b'\x00'*0xF80) for i in range(1, 5))
                key = u32(sb2, PROFILE.encryption_key_offset)
                money = u32(sb1, S1_MONEY) ^ key
                result.append((money, key))
            else:
                result.append((None, None))
        return result

# ==================== GUI ====================
class SpeciesPicker(QDialog):
    def __init__(self, current_species, parent=None):
        super().__init__(parent)
        self.setWindowTitle("选择物种")
        self.resize(400, 500)
        self.selected_species = current_species

        layout = QVBoxLayout(self)
        cur_name = get_species_name(current_species) if current_species else "无"
        layout.addWidget(QLabel(f"当前: {current_species} - {cur_name}"))

        self.search = QLineEdit()
        self.search.setPlaceholderText("输入中文名或编号搜索，双击选中")
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)

        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(self._accept)
        layout.addWidget(self.list)

        btns = QHBoxLayout()
        btn_ok = QPushButton("确定")
        btn_ok.clicked.connect(self._accept)
        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(self.reject)
        btns.addWidget(btn_ok)
        btns.addWidget(btn_cancel)
        layout.addLayout(btns)

        self._populate()

    def _populate(self):
        self.list.clear()
        for sid in sorted(SPECIES_NAMES.keys()):
            if sid == 0:
                continue
            name = SPECIES_NAMES[sid]
            item = QListWidgetItem(f"{sid}: {name}")
            item.setData(Qt.UserRole, sid)
            self.list.addItem(item)

    def _filter(self, text):
        text = text.strip().lower()
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(text not in item.text().lower())

    def _accept(self):
        item = self.list.currentItem()
        if item:
            self.selected_species = item.data(Qt.UserRole)
            self.accept()

class ItemPicker(QDialog):
    def __init__(self, current_item, parent=None):
        super().__init__(parent)
        self.setWindowTitle("选择物品")
        self.resize(420, 520)
        self.selected_item = current_item

        layout = QVBoxLayout(self)
        cur_name = get_item_name(current_item) if current_item else "空"
        layout.addWidget(QLabel(f"当前: {current_item} - {cur_name}"))

        self.search = QLineEdit()
        self.search.setPlaceholderText("输入中文名或编号搜索，双击选中")
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)

        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(self._accept)
        layout.addWidget(self.list)

        btns = QHBoxLayout()
        ok = QPushButton("确定"); ok.clicked.connect(self._accept)
        cancel = QPushButton("取消"); cancel.clicked.connect(self.reject)
        btns.addWidget(ok); btns.addWidget(cancel)
        layout.addLayout(btns)

        self._populate()

    def _populate(self):
        self.list.clear()
        # 第一项：清空
        empty = QListWidgetItem("0: （空）")
        empty.setData(Qt.UserRole, 0)
        self.list.addItem(empty)

        for idx in sorted(ITEM_NAMES.keys()):
            if idx < 0:
                continue
            actual_id = idx + 1
            name = ITEM_NAMES[idx]
            if not name:
                continue
            item = QListWidgetItem(f"{actual_id}: {name}")
            item.setData(Qt.UserRole, actual_id)
            self.list.addItem(item)

    def _filter(self, text):
        text = text.strip().lower()
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(text not in item.text().lower())

    def _accept(self):
        item = self.list.currentItem()
        if item:
            self.selected_item = item.data(Qt.UserRole)
            self.accept()

class MovePicker(QDialog):
    def __init__(self, current_move, parent=None):
        super().__init__(parent)
        self.setWindowTitle("选择招式")
        self.resize(400, 500)
        self.selected_move = current_move

        layout = QVBoxLayout(self)
        cur_name = get_move_name(current_move) if current_move else "无"
        layout.addWidget(QLabel(f"当前: {current_move} - {cur_name}"))

        self.search = QLineEdit()
        self.search.setPlaceholderText("输入招式名或编号搜索，双击选中")
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)

        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(self._accept)
        layout.addWidget(self.list)

        btns = QHBoxLayout()
        ok = QPushButton("确定"); ok.clicked.connect(self._accept)
        cancel = QPushButton("取消"); cancel.clicked.connect(self.reject)
        btns.addWidget(ok); btns.addWidget(cancel)
        layout.addLayout(btns)

        self._populate()

    def _populate(self):
        self.list.clear()
        empty = QListWidgetItem("0: （无）")
        empty.setData(Qt.UserRole, 0)
        self.list.addItem(empty)
        for mid in sorted(MOVE_NAMES.keys()):
            if mid == 0:
                continue
            name = MOVE_NAMES[mid]
            if not name:
                continue
            item = QListWidgetItem(f"{mid}: {name}")
            item.setData(Qt.UserRole, mid)
            self.list.addItem(item)

    def _filter(self, text):
        text = text.strip().lower()
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(text not in item.text().lower())

    def _accept(self):
        item = self.list.currentItem()
        if item:
            self.selected_move = item.data(Qt.UserRole)
            self.accept()


class BoxPickDialog(QDialog):
    """把队伍里的宝可梦放进箱子：选箱子 + 选一个空格子。"""

    def __init__(self, save, mon_name, parent=None):
        super().__init__(parent)
        self.save = save
        self.setWindowTitle("放进箱子")
        self.setMinimumWidth(380)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        tip = QLabel(f"要存放的宝可梦：{mon_name}")
        tip.setStyleSheet("color:#1B5E35; font-weight:600;")
        lay.addWidget(tip)

        form = QFormLayout()
        form.setVerticalSpacing(10)
        self.box_combo = QComboBox()
        for b in range(BOX_COUNT):
            free = self._free_slots(b)
            self.box_combo.addItem(f"箱子 {b + 1}（空位 {len(free)} 个）", b)
        self.box_combo.currentIndexChanged.connect(self._reload_slots)
        form.addRow("箱子:", self.box_combo)

        self.slot_combo = QComboBox()
        form.addRow("空位:", self.slot_combo)
        lay.addLayout(form)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        btns = QHBoxLayout()
        btns.addStretch()
        self.ok_btn = QPushButton("放进箱子")
        self.ok_btn.clicked.connect(self.accept)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        btns.addWidget(self.ok_btn)
        btns.addWidget(cancel)
        lay.addLayout(btns)

        # 默认选第一个有空位的箱子
        for b in range(BOX_COUNT):
            if self._free_slots(b):
                self.box_combo.setCurrentIndex(b)
                break
        self._reload_slots()

    def _free_slots(self, box):
        out = []
        for slot in range(BOX_SLOTS):
            try:
                if not self.save.get_box_mon(box, slot)['pid']:
                    out.append(slot)
            except Exception:
                pass
        return out

    def _reload_slots(self):
        box = self.box_combo.currentData()
        free = self._free_slots(box)
        self.slot_combo.clear()
        for slot in free:
            self.slot_combo.addItem(f"第 {slot + 1} 格", slot)
        if free:
            self.status.setText("会放进选中的空格子，队伍里这只同时移出（后面的往前补一格）。")
            self.status.setStyleSheet("color:#5D7A63;")
            self.ok_btn.setEnabled(True)
        else:
            self.status.setText("这个箱子已经满了，换一个箱子。")
            self.status.setStyleSheet("color:#B4552D;")
            self.ok_btn.setEnabled(False)

    def selected(self):
        return self.box_combo.currentData(), self.slot_combo.currentData()


def _get_nature_from_subs(subs):
    """RnB: 性格存在 subs[0] 偏移 0x08 的 bit 16-20"""
    val = u32(subs[0], 0x08)
    return (val >> 16) & 0x1F

def _set_nature_to_subs(subs, nature_idx):
    val = u32(subs[0], 0x08)
    val = (val & ~(0x1F << 16)) | ((nature_idx & 0x1F) << 16)
    put_u32(subs[0], 0x08, val)

def _get_ev_from_subs(subs):
    s = subs[2]
    return [s[0], s[1], s[2], s[3], s[4], s[5]]

def _set_ev_to_subs(subs, evs):
    s = subs[2]
    for i in range(6):
        s[i] = evs[i] & 0xFF


BALL_NAMES = ["大师球", "高级球", "超级球", "精灵球", "狩猎球", "捕网球",
              "潜水球", "巢穴球", "重复球", "计时球", "豪华球", "纪念球",
              "黑暗球", "治愈球", "先机球", "珍贵球"]


class PokemonDetailDialog(QDialog):
    def __init__(self, save, data, off, title, is_party=False, parent=None, embedded=False):
        super().__init__(parent)
        self.embedded = embedded
        if embedded:
            self.setWindowFlags(Qt.Widget)
        else:
            self.setWindowTitle(f"宝可梦详情 - {title}")
            self.resize(720, 600)
        self.save = save
        self.data = data
        self.off = off
        self.is_party = is_party
        self.codec = HybridCodec()

        mon = parse_box_mon(data, off)
        self.pid = mon['pid']
        self.otid = mon['otid']
        if any(s is None for s in mon['subs']):
            raise ValueError("子块解析失败，subs 含 None")
        self.subs = [bytearray(s) for s in mon['subs']]
        self.species_id = u16(self.subs[0], 0x00) & 0x7FF
        self.item_id = u16(self.subs[0], 0x02)

        self._init_ui()
        self._load()

    def _init_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(4)
        columns = QHBoxLayout()
        columns.setSpacing(8)

        # ---------- 左栏：基础信息 + 招式 ----------
        left = QVBoxLayout()
        left.setSpacing(6)

        info = QGroupBox("基础信息")
        form = QFormLayout()
        form.setVerticalSpacing(4)
        form.setHorizontalSpacing(8)
        form.setContentsMargins(10, 10, 10, 10)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.pid_label = QLabel()
        self.otid_label = QLabel()
        self.gender_label = QLabel()
        self.shiny_check = QCheckBox("")
        for _lbl in (self.pid_label, self.otid_label):
            _lbl.setStyleSheet("font-family: Consolas, monospace; color:#666; font-size:8pt;")
        self.shiny_check.setMinimumHeight(24)
        self.shiny_check.setStyleSheet("color:#2E7D4F; font-weight:600;")
        gl = QHBoxLayout()
        gl.setContentsMargins(0, 0, 0, 0)
        gl.setSpacing(6)
        gl.addWidget(QLabel("性别:"))
        gl.addWidget(self.gender_label)
        gl.addSpacing(18)
        gl.addWidget(QLabel("闪光:"))
        gl.addWidget(self.shiny_check)
        gl.addStretch()
        form.addRow(gl)

        self.nick_edit = QLineEdit()
        self.nick_edit.setMaximumWidth(230)
        self.nick_edit.setMinimumHeight(24)
        self.nick_edit.setStyleSheet("font-size:10pt; font-weight:600;")
        self.level_spin = None
        if self.is_party:
            self.level_spin = QSpinBox()
            self.level_spin.setRange(1, 100)
            self.level_spin.setFixedWidth(72)
            self.level_spin.setMinimumHeight(24)
        nick_row = QHBoxLayout()
        nick_row.setContentsMargins(0, 0, 0, 0)
        nick_row.setSpacing(6)
        nick_row.addWidget(self.nick_edit, 1)
        if self.level_spin is not None:
            nick_row.addWidget(QLabel("等级:"))
            nick_row.addWidget(self.level_spin)
        form.addRow("昵称:", nick_row)

        self.species_btn = QPushButton()
        self.species_btn.setMinimumWidth(0)
        self.species_btn.setMaximumWidth(250)
        self.species_btn.setMinimumHeight(26)
        self.species_btn.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.species_btn.setStyleSheet(
            "QPushButton{background:#EFF7EC;color:#1B5E35;border:1px solid #BFDCC0;"
            "border-radius:6px;padding:3px 10px;text-align:left;font-weight:600;font-size:9pt;}"
            "QPushButton:hover{background:#DDF0D9;border-color:#8ED0A8;}")
        self.species_btn.clicked.connect(self._pick_species)
        form.addRow("物种:", self.species_btn)

        self.item_btn = QPushButton()
        self.item_btn.setMinimumWidth(0)
        self.item_btn.setMaximumWidth(250)
        self.item_btn.setMinimumHeight(26)
        self.item_btn.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.item_btn.setStyleSheet(
            "QPushButton{background:#EFF7EC;color:#1B5E35;border:1px solid #BFDCC0;"
            "border-radius:6px;padding:3px 10px;text-align:left;font-weight:600;font-size:9pt;}"
            "QPushButton:hover{background:#DDF0D9;border-color:#8ED0A8;}")
        self.item_btn.clicked.connect(self._pick_item)
        form.addRow("道具:", self.item_btn)

        self.ability_combo = QComboBox()
        self.ability_combo.setMaximumWidth(290)
        self.ability_combo.setMinimumHeight(24)
        self.ability_combo.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.ability_combo.setMinimumContentsLength(10)
        form.addRow("特性:", self.ability_combo)

        self.nature_combo = None
        self.mint_combo = None
        self.nature_value = None
        self.mint_value = None
        if PROFILE.nature_readonly:
            self.nature_value = QLabel("—")
            self.mint_value = QLabel("—")
            form.addRow("原性格:", self.nature_value)
            form.addRow("薄荷性格:", self.mint_value)
            hint = QLabel("Lucid 性格只读，改性格请用薄荷。")
            hint.setWordWrap(True)
            hint.setStyleSheet("color:#6B7A3A; font-size:9pt;")
            form.addRow(hint)
        else:
            self.nature_combo = QComboBox()
            self.nature_combo.addItems([nature_label(i) for i in range(25)])
            form.addRow("性格:", self.nature_combo)
            if PROFILE.has_mint:
                self.mint_combo = QComboBox()
                self.mint_combo.addItems([nature_label(i) for i in range(25)]
                                         + ["无（不使用薄荷）"])
                self.mint_combo.currentIndexChanged.connect(self._on_mint_changed)
                form.addRow("薄荷(move3):", self.mint_combo)

        for _row in range(form.rowCount()):
            _item = form.itemAt(_row, QFormLayout.LabelRole)
            if _item is not None and _item.widget() is not None and isinstance(_item.widget(), QLabel):
                _item.widget().setStyleSheet("color:#2F4A38; font-size:10pt;")

        info.setLayout(form)
        info.setMaximumWidth(400)
        left.addWidget(info)

        # ---------- 能力值（自动计算，紧凑一行） ----------
        self.stats_group = QGroupBox("能力值")
        stats_group = self.stats_group
        sg = QGridLayout()
        sg.setContentsMargins(8, 6, 8, 8)
        sg.setHorizontalSpacing(8)
        sg.setVerticalSpacing(4)
        self.stat_values = []
        for i, n in enumerate(["HP", "攻击", "防御", "速度", "特攻", "特防"]):
            card = QWidget()
            card.setObjectName("StatCard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(2, 2, 2, 2)
            cl.setSpacing(0)
            cap = QLabel(n)
            cap.setAlignment(Qt.AlignCenter)
            cap.setStyleSheet("color:#6B8A74; font-size:8.5pt; background:transparent;")
            val = QLabel("—")
            val.setAlignment(Qt.AlignCenter)
            val.setStyleSheet(
                "color:#1B5E35; font-size:13pt; font-weight:800; background:transparent;")
            cl.addWidget(cap)
            cl.addWidget(val)
            sg.addWidget(card, 0, i)
            self.stat_values.append(val)
        stats_group.setLayout(sg)
        stats_group.setMaximumWidth(400)

        moves_group = QGroupBox("招式")
        mg = QGridLayout()
        mg.setContentsMargins(6, 2, 6, 4)
        mg.setHorizontalSpacing(8)
        mg.setVerticalSpacing(2)
        mg.setColumnMinimumWidth(0, 24)
        mg.setColumnStretch(1, 1)
        self.move_buttons = []
        self.pp_spins = []
        for i in range(4):
            mb = QPushButton("（无）")
            mb.setFixedHeight(26)
            mb.setMinimumWidth(0)
            mb.setMaximumWidth(200)
            mb.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
            mb.setObjectName("MoveBtn")
            mb.setStyleSheet(
                "QPushButton#MoveBtn{background:#F4FAF1;color:#1B5E35;"
                "border:1px solid #CFE3CB;border-radius:7px;text-align:left;"
                "padding-left:10px;font-weight:600;}"
                "QPushButton#MoveBtn:hover{background:#E3F3DC;border-color:#7CBE8F;}")
            mb.clicked.connect(lambda _, idx=i: self._pick_move(idx))
            ps = QSpinBox()
            ps.setRange(0, 99)
            ps.setMaximumWidth(70)

            mg.addWidget(QLabel(str(i + 1)), i, 0)
            mg.addWidget(mb, i, 1)
            mg.addWidget(QLabel("PP:"), i, 2)
            mg.addWidget(ps, i, 3)

            self.move_buttons.append(mb)
            self.pp_spins.append(ps)
        moves_group.setLayout(mg)
        moves_group.setMaximumWidth(400)
        left.addWidget(moves_group)
        left.addWidget(stats_group)
        left.addStretch()

        columns.addLayout(left, 0)

        # ---------- 右栏：IV + EV ----------
        right = QVBoxLayout()
        right.setSpacing(6)

        iv_names = ["HP", "攻击", "防御", "速度", "特攻", "特防"]

        iv_group = QGroupBox("IV（0–31）")
        ivg = QGridLayout()
        ivg.setContentsMargins(8, 8, 8, 8)
        ivg.setVerticalSpacing(5)
        ivg.setHorizontalSpacing(12)
        self.iv_spins = []
        for i, n in enumerate(iv_names):
            lb = QLabel(n); lb.setMinimumWidth(34); ivg.addWidget(lb, i // 3, (i % 3) * 2)
            s = QSpinBox()
            s.setRange(0, 31)
            s.setFixedWidth(58)
            ivg.addWidget(s, i // 3, (i % 3) * 2 + 1)
            self.iv_spins.append(s)
        sixv = QPushButton("全 31（6V）")
        sixv.setMaximumWidth(300)
        sixv.clicked.connect(lambda: [s.setValue(31) for s in self.iv_spins])
        ivg.addWidget(sixv, 2, 0, 1, 6)
        iv_group.setLayout(ivg)
        iv_group.setMaximumWidth(400)
        right.addWidget(iv_group)

        ev_group = QGroupBox("EV（0–255，总和 ≤ 510）")
        evg = QGridLayout()
        evg.setContentsMargins(8, 8, 8, 8)
        evg.setVerticalSpacing(5)
        evg.setHorizontalSpacing(12)
        self.ev_spins = []
        for i, n in enumerate(iv_names):
            lb = QLabel(n); lb.setMinimumWidth(34); evg.addWidget(lb, i // 3, (i % 3) * 2)
            s = QSpinBox()
            s.setRange(0, 255)
            s.setFixedWidth(74)
            evg.addWidget(s, i // 3, (i % 3) * 2 + 1)
            self.ev_spins.append(s)
        ev_group.setLayout(evg)
        ev_group.setMaximumWidth(400)
        if PROFILE.ev_ignored:
            ev_group.setTitle("EV（该改版能力值不计算 EV）")
        right.addWidget(ev_group)

        extra = QGroupBox("球种 / 标记 / 缎带")
        eg = QFormLayout()
        eg.setVerticalSpacing(4)
        eg.setHorizontalSpacing(8)
        eg.setContentsMargins(8, 8, 8, 8)
        self.ball_combo = QComboBox()
        self.ball_combo.addItems(BALL_NAMES)
        self.ball_combo.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.ball_combo.setMinimumContentsLength(6)
        self.ball_combo.setMaximumWidth(210)
        eg.addRow("球种:", self.ball_combo)

        marks = QHBoxLayout()
        self.mark_checks = []
        for sym in ("●", "▲", "■", "♥"):
            cb = QCheckBox(sym)
            marks.addWidget(cb)
            self.mark_checks.append(cb)
        marks.addStretch(1)
        eg.addRow("标记:", marks)

        ribbon_row = QHBoxLayout()
        self.ribbon_spins = []
        for nm in ("帅气", "美丽", "可爱", "聪明", "强壮"):
            sp = QSpinBox()
            sp.setRange(0, 7)
            sp.setFixedWidth(56)
            sp.setToolTip(nm)
            ribbon_row.addWidget(sp)
            self.ribbon_spins.append(sp)
        eg.addRow("大赛:", ribbon_row)

        checks = QGridLayout()
        checks.setHorizontalSpacing(6)
        checks.setVerticalSpacing(4)
        self.ribbon_checks = []
        for i, (label, bit) in enumerate((("冠军", 15), ("胜利", 16), ("凯旋", 17),
                                          ("艺术家", 18), ("努力", 19), ("海洋", 20),
                                          ("陆地", 21), ("天空", 22), ("国家", 23),
                                          ("全国", 24), ("地球", 25), ("世界", 26))):
            cb = QCheckBox(label)
            cb.setMinimumHeight(22)
            checks.addWidget(cb, i // 4, i % 4)
            self.ribbon_checks.append((bit, cb))
        checks.setColumnStretch(4, 1)
        eg.addRow("缎带:", checks)
        extra.setLayout(eg)
        extra.setMaximumWidth(400)
        right.addWidget(extra)
        right.addStretch()

        columns.addLayout(right, 0)
        root.addLayout(columns)
        for _s in self.iv_spins + self.ev_spins:
            _s.valueChanged.connect(self._refresh_stats)
        if self.level_spin is not None:
            self.level_spin.valueChanged.connect(self._refresh_stats)
        if self.nature_combo is not None:
            self.nature_combo.currentIndexChanged.connect(self._refresh_stats)
        if self.mint_combo is not None:
            self.mint_combo.currentIndexChanged.connect(self._refresh_stats)
        root.setSizeConstraint(QLayout.SetMinimumSize)

        # ---------- 底部按钮 ----------
        if not self.embedded:
            btns = QHBoxLayout()
            btns.addStretch()
            ok = QPushButton("保存修改")
            ok.clicked.connect(self._save)
            cancel = QPushButton("取消")
            cancel.clicked.connect(self.reject)
            btns.addWidget(ok)
            btns.addWidget(cancel)
            root.addLayout(btns)

    def _refresh_ability_combo(self, keep_index=None):
        old = keep_index if keep_index is not None else self.ability_combo.currentIndex()
        self.ability_combo.blockSignals(True)
        self.ability_combo.clear()
        for slot in range(3):
            self.ability_combo.addItem(f"槽{slot}: {get_ability_name(self.species_id, slot)}")
        self.ability_combo.blockSignals(False)
        if 0 <= old < self.ability_combo.count():
            self.ability_combo.setCurrentIndex(old)

    def _load(self):
        n = self.pid % 25
        move3 = (u32(self.subs[1], 4) >> 11) & 0x1F
        self.pid_label.setText(
            f"{self.pid:08X}   [摘要 PID%25={n}  薄荷 move3={move3}]")
        self.otid_label.setText(f"{self.otid:08X}")
        self.gender_label.setText("♂" if (self.pid & 1) else "♀")
        shiny = self.save.is_shiny_pid(self.pid, self.otid)
        self.shiny_check.setChecked(shiny)

        _pm = parse_box_mon(self.data, self.off)
        self._nick7d = bool(_pm.get('nick7d'))
        nick = _pm['nick']
        _nd = self.codec.decode(nick, PROFILE.nickname_len)
        if "<" in _nd:
            # 码表里没有这些字符（汉化版生僻字），先显示物种名，但允许用户改名
            _nd = get_species_name(get_species(parse_box_mon(self.data, self.off)))
            self._nick_replaced = True
            self.nick_edit.setToolTip(
                "这个名字含有当前码表不认识的字符，暂时用物种名显示。\n"
                "你可以直接改成码表能表示的名字。")
        self.nick_edit.setText(_nd)
        self.nick_edit.setMaxLength(PROFILE.nickname_len)

        if self.level_spin is not None:
            self.level_spin.setValue(self.data[self.off + PROFILE.level_offset] or 1)

        self.species_btn.setText(f"{self.species_id}: {get_species_name(self.species_id)}")
        self.item_btn.setText(f"{self.item_id}: {get_item_name(self.item_id)}")

        # 特性
        ability_slot = read_ability_slot(self.subs, PROFILE)
        self._refresh_ability_combo(keep_index=min(ability_slot, 2))
        self.ability_combo.setCurrentIndex(min(ability_slot, 2))

        # 性格
        if PROFILE.nature_readonly:
            self.nature_value.setText(nature_label(self.pid % 25))
            mint_idx = read_nature(self.subs, PROFILE,
                                   plain=self.data[self.off:self.off + 80],
                                   use_pid=False)
            self.mint_value.setText(
                "无（未使用薄荷）" if not mint_idx else nature_label(mint_idx))
        else:
            nature_idx = read_nature(self.subs, PROFILE, plain=self.data[self.off:self.off + 80])
            if nature_idx is None or (nature_idx == 0 and PROFILE.nature.get("zero_means_pid", False)):
                # 性格字段为 0 = 没有覆盖，游戏按 PID%25 显示（否则会显示成“勤奋”）
                nature_idx = self.pid % 25
            self.nature_combo.setCurrentIndex(nature_idx if nature_idx < 25 else 0)
            self._orig_nature = self.nature_combo.currentIndex()

        # 薄荷（Lucid 的 move3，0 = 不使用薄荷；和原性格相同也视为没使用）
        if self.mint_combo is not None:
            mint_idx = read_nature(self.subs, PROFILE,
                                   plain=self.data[self.off:self.off + 80],
                                   use_pid=False)
            if mint_idx is None or mint_idx == self.pid % 25:
                mint_idx = 25
            self.mint_combo.blockSignals(True)
            self.mint_combo.setCurrentIndex(mint_idx)
            self.mint_combo.blockSignals(False)

        # 招式（新增）
        move_ids = read_moves(self.subs, PROFILE)
        for i in range(4):
            self.move_buttons[i].setText(get_move_name(move_ids[i]) or "（无）")
            self.pp_spins[i].setValue(self.subs[1][0x08 + i])

        # IV
        ivs = get_ivs(self.subs, PROFILE)
        for i, v in enumerate(ivs):
            self.iv_spins[i].setValue(v)
        evs = _get_ev_from_subs(self.subs)
        for i, v in enumerate(evs):
            self.ev_spins[i].setValue(v)

        ball = (u16(self.subs[3], 0x02) >> 11) & 0xF
        self.ball_combo.setCurrentIndex(ball)
        mark = self.data[self.off + PROFILE.markings_offset]
        for i, cb in enumerate(self.mark_checks):
            cb.setChecked(bool(mark & (1 << i)))
        rib = u32(self.subs[3], 0x08)
        for i, sp in enumerate(self.ribbon_spins):
            sp.setValue((rib >> (i * 3)) & 0x7)
        for bit, cb in self.ribbon_checks:
            cb.setChecked(bool(rib & (1 << bit)))

        # 记录打开时的原始值：保存时只写真正改动过的字段，
        # 避免“一次改多个字段”时把没改的字段也用控件里的值重写一遍。
        self.orig_nick = self.nick_edit.text()
        self.orig_level = self.level_spin.value() if self.level_spin is not None else None
        self.orig_species = self.species_id
        self.orig_item = self.item_id
        self.orig_ability = self.ability_combo.currentIndex()
        self.orig_ivs = [s.value() for s in self.iv_spins]
        self.orig_pp = [self.pp_spins[i].value() for i in range(4)]
        self._refresh_stats()

        # 记录「这只宝可梦的存档数值是否和种族值表算出来的一致」：
        # 一致才允许保存时回写，避免映射/形态没对上时把能力值写坏。
        self._stats_trusted = False
        if self.is_party and self.level_spin is not None:
            try:
                nat0 = self._effective_nature()
                calc0 = calc_stats(self.species_id, self.level_spin.value(),
                                   [s.value() for s in self.iv_spins],
                                   [s.value() for s in self.ev_spins], nat0)
                if calc0:
                    hp_off = PROFILE.level_offset + 2
                    stored0 = [u16(self.data, self.off + hp_off + 2),
                               u16(self.data, self.off + hp_off + 4),
                               u16(self.data, self.off + hp_off + 6),
                               u16(self.data, self.off + hp_off + 8),
                               u16(self.data, self.off + hp_off + 10),
                               u16(self.data, self.off + hp_off + 12)]
                    self._stats_trusted = (calc0 == stored0)
            except Exception:
                self._stats_trusted = False

    def _effective_nature(self):
        """游戏实际使用的性格：薄荷优先，其次下拉框，最后 PID%25。"""
        if self.mint_combo is not None and self.mint_combo.currentIndex() < 25:
            return self.mint_combo.currentIndex()
        if self.nature_combo is not None:
            return self.nature_combo.currentIndex()
        if PROFILE is not None and PROFILE.nature_readonly:
            try:
                mint = read_nature(self.subs, PROFILE,
                                   plain=self.data[self.off:self.off + 80],
                                   use_pid=False)
                if mint:
                    return mint
            except Exception:
                pass
        return self.pid % 25

    def _derived_level(self):
        """箱子里的宝可梦没有等级字段，用经验值按本改版曲线反推。"""
        try:
            exp = u32(self.subs[0], 0x04) & 0x1FFFFF
            curve = GROWTH_MAP.get(self.species_id)
            if curve is None:
                curve = (_GROWTH[self.species_id]
                         if 0 <= self.species_id < len(_GROWTH) else 0)
            lv = 1
            for cand in range(2, 101):
                if exp_required(curve, cand) <= exp:
                    lv = cand
                else:
                    break
            return lv
        except Exception:
            return None

    def _refresh_stats(self, *_):
        """根据当前界面上的等级/IV/EV/性格实时算能力值。"""
        labels = getattr(self, "stat_values", None)
        if not labels:
            return
        lv = None
        if self.level_spin is not None:
            lv = self.level_spin.value()
        else:
            lv = self._derived_level()
            grp = getattr(self, "stats_group", None)
            if grp is not None:
                grp.setTitle("能力值（等级 %s，按经验推算）" % (lv if lv else "?"))
        if not lv:
            for lb in labels:
                lb.setText("—")
            return
        try:
            st = calc_stats(self.species_id, lv,
                            [s.value() for s in self.iv_spins],
                            [s.value() for s in self.ev_spins],
                            self._effective_nature())
        except Exception:
            st = None
        if not st:
            for lb in labels:
                lb.setText("—")
            return
        for lb, v in zip(labels, st):
            lb.setText(str(v))

    def _pick_species(self):
        picker = SpeciesPicker(self.species_id, self)
        if picker.exec_() == QDialog.Accepted:
            self.species_id = picker.selected_species
            self.species_btn.setText(f"{self.species_id}: {get_species_name(self.species_id)}")
            self._refresh_ability_combo()
            self._refresh_stats()

    def _pick_item(self):
        picker = ItemPicker(self.item_id, self)
        if picker.exec_() == QDialog.Accepted:
            self.item_id = picker.selected_item
            self.item_btn.setText(f"{self.item_id}: {get_item_name(self.item_id)}")

    def _on_mint_changed(self, idx):
        """选薄荷时自动把摘要(PID%25)也同步成同一个；选“无”则不动。"""
        if idx < 25:
            self.nature_combo.setCurrentIndex(idx)

    def _pick_move(self, idx):
        cur = read_moves(self.subs, PROFILE)[idx]
        picker = MovePicker(cur, self)
        if picker.exec_() == QDialog.Accepted:
            write_move(self.subs, PROFILE, idx, picker.selected_move)
            self.move_buttons[idx].setText(
                get_move_name(picker.selected_move) or "（无）")

    def _save(self):
        try:
            # ---------- 新增：闪光处理 ----------
            want_shiny = self.shiny_check.isChecked()
            is_shiny = self.save.is_shiny_pid(self.pid, self.otid)
            nature_idx = (self.nature_combo.currentIndex()
                          if self.nature_combo is not None
                          else (self.pid % 25))

            # 有薄荷时，薄荷优先：保存时自动把摘要(PID%25)同步成薄荷的性格。
            # 这样即使薄荷本来就是同一个值（没触发下拉框信号），保存也会同步。
            if self.mint_combo is not None:
                mint_sel = self.mint_combo.currentIndex()
                if mint_sel < 25:
                    nature_idx = mint_sel

            need_shiny = want_shiny != is_shiny
            need_nature = (not PROFILE.nature_readonly and
                           getattr(self, "_orig_nature", None) != nature_idx and
                           PROFILE.nature_sync_pid and
                           nature_idx != self.pid % 25)

            new_pid = None
            if need_shiny and need_nature:
                new_pid = self.save.make_pid(
                    self.pid, self.otid, shiny=want_shiny,
                    nature=nature_idx, keep_low_byte=True)
            elif need_shiny:
                new_pid = self.save.make_shiny_pid(
                    self.pid, self.otid, shiny=want_shiny)
            elif need_nature:
                new_pid = self.save.make_pid(
                    self.pid, self.otid, nature=nature_idx, keep_low_byte=True)

            # ---------- 原有逻辑 ----------
            if self.nick_edit.text() != self.orig_nick:
                n = PROFILE.nickname_len
                new_nick = self.codec.encode(self.nick_edit.text(), n)
                if self.codec.decode(new_nick[:n], n) != self.nick_edit.text()[:n]:
                    QMessageBox.warning(self, "名字无法保存",
                        "这个名字里有当前码表表示不了的字符，\n"
                        "请换用码表里已有的字（否则写进去会乱码）。")
                    raise ValueError("名字含码表不支持的字符")
                if getattr(self, '_nick7d', False):
                    self.data[self.off + 8] = 0x7D
                    self.data[self.off + 9:self.off + 8 + n] = new_nick[:n - 1].ljust(n - 1, b'\xFF')
                else:
                    self.data[self.off + 8:self.off + 8 + n] = new_nick[:n].ljust(n, b'\xFF')

            if (self.level_spin is not None and
                    self.level_spin.value() != self.orig_level):
                lv = self.level_spin.value()
                self.data[self.off + PROFILE.level_offset] = lv
                # 等级和经验必须同步：只改等级会让经验条进度溢出，退出摘要黑屏。
                curve = (_GROWTH[self.species_id]
                         if 0 <= self.species_id < len(_GROWTH) else 0)
                exp = min(exp_required(curve, lv), 0x1FFFFF)
                old_exp = u32(self.subs[0], 0x04)
                put_u32(self.subs[0], 0x04,
                        (old_exp & ~0x1FFFFF) | exp)

            if self.species_id != self.orig_species:
                old_sp = u16(self.subs[0], 0x00)
                put_u16(self.subs[0], 0x00,
                        (old_sp & 0xF800) | (self.species_id & 0x7FF))
            if self.item_id != self.orig_item:
                put_u16(self.subs[0], 0x02, self.item_id)

            if self.ability_combo.currentIndex() != self.orig_ability:
                write_ability_slot(self.subs, PROFILE, self.ability_combo.currentIndex())
            plain = bytearray(self.data[self.off:self.off + 80])
            if self.nature_combo is not None:
                if self.mint_combo is not None:
                    # Lucid：move3 是独立的薄荷字段，0 = 不使用。
                    mint_idx = self.mint_combo.currentIndex()
                    base_nature = (new_pid % 25) if new_pid else (self.pid % 25)
                    if mint_idx >= 25 or mint_idx == base_nature:
                        mint_idx = 0
                    write_nature(self.subs, PROFILE, mint_idx,
                                 plain=plain, force=True)
                elif getattr(self, "_orig_nature", None) == nature_idx:
                    # 用户没动过性格下拉框 → 不写这个字段，避免改名时把性格写成勤奋
                    pass
                elif not write_nature(self.subs, PROFILE, nature_idx, plain=plain,
                                      force=PROFILE.nature_sync_pid):
                    QMessageBox.information(
                        self, "提示",
                        f"当前改版（{PROFILE.name}）无法强制「{NATURES[self.nature_combo.currentIndex()]}」，\n"
                        "这个性格只能通过 PID 自然获得。")
            self.data[self.off:self.off + 80] = plain
            new_ivs = [s.value() for s in self.iv_spins]
            if new_ivs != self.orig_ivs:
                set_ivs(self.subs, PROFILE, new_ivs)

            # 0x12 是 language(bit0-2) + hiddenNature(bit3-7)，不能拿来写性格。
            # 性格由 write_nature() 按 profile 写入，这里不要动 0x12。

            # 招式 ID 已在 _pick_move 时写入 self.subs[1]，这里只写 PP
            new_pp = [self.pp_spins[i].value() for i in range(4)]
            if new_pp != self.orig_pp:
                for i in range(4):
                    self.subs[1][0x08 + i] = new_pp[i]

            # 球种
            bv = u16(self.subs[3], 0x02)
            put_u16(self.subs[3], 0x02,
                    (bv & ~(0xF << 11)) |
                    ((self.ball_combo.currentIndex() & 0xF) << 11))
            # 标记（0x1B 的 bit0-3）
            mv = 0
            for i, cb in enumerate(self.mark_checks):
                if cb.isChecked():
                    mv |= 1 << i
            self.data[self.off + PROFILE.markings_offset] = mv
            # 缎带（subs3 0x08 的 bit0-26，保留特性/命运相遇位）
            rv = u32(self.subs[3], 0x08) & ~0x07FFFFFF
            for i, sp in enumerate(self.ribbon_spins):
                rv |= (sp.value() & 0x7) << (i * 3)
            for bit, cb in self.ribbon_checks:
                if cb.isChecked():
                    rv |= 1 << bit
            put_u32(self.subs[3], 0x08, rv)

            if new_pid:
                print(f"[SAVE] new shiny value = 0x{self.save.shiny_value(new_pid, self.otid):04X}  "
                      f"(<8 才闪)  nature {self.pid % 25} -> {new_pid % 25}")

            # ---------- 写入能力值（只有队伍里的宝可梦有这部分字段） ----------
            if self.is_party and self.level_spin is not None and getattr(self, "_stats_trusted", False):
                try:
                    _st = calc_stats(
                        self.species_id, self.level_spin.value(),
                        [s.value() for s in self.iv_spins],
                        [s.value() for s in self.ev_spins], self._effective_nature())
                    if _st:
                        _hp_off = PROFILE.level_offset + 2
                        _old_max = u16(self.data, self.off + _hp_off + 2)
                        _old_hp = u16(self.data, self.off + _hp_off)
                        _new_hp = _st[0] if _old_hp >= _old_max else min(_old_hp, _st[0])
                        put_u16(self.data, self.off + _hp_off, _new_hp)
                        put_u16(self.data, self.off + _hp_off + 2, _st[0])   # 最大 HP
                        for _k in range(5):
                            put_u16(self.data, self.off + _hp_off + 4 + _k * 2,
                                    _st[_k + 1])
                except Exception:
                    pass

            # ---------- 改这里：new_pid=None → new_pid=new_pid ----------
            self.save.write_substruct(self.data, self.off, self.subs, new_pid=new_pid)

            if not self.embedded:
                self.accept()
        except Exception as e:
            QMessageBox.critical(self, "保存失败", str(e))

def looks_chinese_nick(raw):
    """汉化 ROM 的昵称是「区/位」两字节编码，用来判断该用中文码表还是英文码表。"""
    b = [x for x in raw[:12] if x != 0xFF]
    if len(b) < 4:
        return False
    qu = sum(1 for i, x in enumerate(b) if i % 2 == 0 and 0x01 <= x <= 0x11)
    return qu >= max(2, len(b) // 3)


class HybridCodec:
    """逐字符串判断：全 ASCII 用 Gen3 字符集，含中文用汉化「区/位」码表。

    同一份存档里，训练家名可能是英文、队伍昵称却是中文，所以不能按存档一刀切。
    """

    def __init__(self):
        self.g = Gen3Codec()
        self.j = JiulvCodec()

    def decode(self, data, max_len):
        # 中文码表的解码器本来就能处理 ASCII 字节，直接用它，避免「中英混排」被误判成纯英文
        return self.j.decode(data, max_len)

    def encode(self, text, max_bytes):
        try:
            return self.j.encode(text, max_bytes)
        except Exception:
            return self.g.encode(text, max_bytes)


class Gen3Codec:
    """英文 Gen3 字符集（Lucid / RnB / 原版绿宝石）。JiulvCodec 是给中文改版用的，
    不能拿来解英文存档，否则昵称会被改坏。"""

    def decode(self, data, n=None):
        out = []
        for b in data[:n]:
            if b == 0xFF:
                break
            if b == 0x00:
                out.append(' ')
            elif 0xBB <= b <= 0xD4:
                out.append(chr(ord('A') + b - 0xBB))
            elif 0xD5 <= b <= 0xEE:
                out.append(chr(ord('a') + b - 0xD5))
            elif 0xA1 <= b <= 0xAA:
                out.append(chr(ord('0') + b - 0xA1))
            elif b == 0xAB:
                out.append('?')
            elif b == 0xAC:
                out.append('!')
            elif b == 0xAD:
                out.append('.')
            elif b == 0xAE:
                out.append('-')
            else:
                out.append('')
        return ''.join(out)

    def encode(self, text, n=None):
        out = bytearray()
        for ch in text:
            if ch == ' ':
                out.append(0x00)
            elif 'A' <= ch <= 'Z':
                out.append(0xBB + ord(ch) - ord('A'))
            elif 'a' <= ch <= 'z':
                out.append(0xD5 + ord(ch) - ord('a'))
            elif '0' <= ch <= '9':
                out.append(0xA1 + ord(ch) - ord('0'))
            elif ch == '?':
                out.append(0xAB)
            elif ch == '!':
                out.append(0xAC)
            elif ch == '.':
                out.append(0xAD)
            elif ch == '-':
                out.append(0xAE)
            else:
                out.append(0x00)
            if n and len(out) >= n:
                break
        return bytes(out)


def detect_profile(path):
    """根据存档内容自动判断改版（Lucid / RnB）。返回 profile id 或 None。"""
    best, best_score, second = None, -1, -1
    for _display, pid in list_profiles():
        try:
            load_profile_data(pid, light=True)
            s = SaveFile(path)
        except Exception:
            continue
        score = 0
        # 0) 队伍宝可梦的 checksum 是否对得上（最强的结构识别信号）
        try:
            for i in range(s.get_party_count()):
                off = 0x238 + i * PROFILE.party_mon_size
                mon = parse_box_mon(s.sb1, off)
                if mon['subs'][0] is None:
                    continue
                dec = bytearray(48)
                for t, pos in enumerate(SUBSTRUCT_ORDER[mon['pid'] % 24]):
                    dec[pos * 12:(pos + 1) * 12] = mon['subs'][t]
                calc = sum(u16(dec, j) for j in range(0, 48, 2)) & 0xFFFF
                if calc == u16(s.sb1, off + PROFILE.checksum_offset):
                    score += 30
        except Exception:
            pass
        # 1) 1.2.14 的 species 高 5 位是 Tera 属性；只有 Lucid 有这个特征
        if PROFILE.tera:
            try:
                for i in range(s.get_party_count()):
                    mon = parse_box_mon(s.sb1, 0x238 + i * PROFILE.party_mon_size)
                    if mon['subs'][0] is not None and (u16(mon['subs'][0], 0) & 0xF800):
                        score += 20
            except Exception:
                pass
        # 2) 该 profile 的 TM 口袋里是否真的有招式学习器
        try:
            for name, off, cap in BAG_POCKETS:
                off = off if isinstance(off, int) else int(off, 16)
                first = 0
                for i in range(min(cap, 80)):
                    item = u16(s.sb1, off + i * 4)
                    if item:
                        if first == 0:
                            first = item
                        if 582 <= item <= 700:   # TM/HM 物品 ID 段
                            score += 3
                if first:
                    lname = name.lower()
                    if "ball" in lname and 1 <= first <= 30:
                        score += 6
                    elif "medicine" in lname and 20 <= first <= 80:
                        score += 4
                    elif "berr" in lname and 514 <= first <= 600:
                        score += 4
        except Exception:
            pass
        if score > best_score:
            second, best_score, best = best_score, score, pid
        elif score > second:
            second = score
    if best is not None and best_score > 0 and best_score > second:
        return best
    return None


class SaveEditor(QMainWindow):
    def __init__(self):
        super().__init__()
        self.save = None
        self.codec = Gen3Codec() if PROFILE.codec == "gen3" else JiulvCodec()
        self.settings = QSettings("MyTools", "SaveEditor")  # 新增
        self._wheel_guard = WheelGuard(self)
        QApplication.instance().installEventFilter(self._wheel_guard)
        self.setWindowTitle("Pokémon Expansion 存档编辑器")
        self.setWindowIcon(app_icon())
        self.resize(1366, 840)
        self.setMinimumSize(1100, 720)
        self._init_ui()
        self._add_watermark()

    def _learn_growth_from_party(self):
        """种族值表里没覆盖的物种，用队伍里现成的「等级+经验」反推它的成长曲线。"""
        s = self.save
        if not s:
            return
        try:
            for i in range(s.get_party_count()):
                mon, lv = s.get_party_mon(i)
                sp = get_species(mon)
                if sp in GROWTH_MAP:
                    continue
                exp = u32(mon['subs'][0], 0x04) & 0x1FFFFF
                for cand in range(6):
                    lo = exp_required(cand, lv)
                    hi = exp_required(cand, lv + 1)
                    if lo <= exp < hi:
                        GROWTH_MAP[sp] = cand
                        break
        except Exception:
            pass

    def _check_writable(self, path):
        """打开存档后先探一下这个文件夹能不能写，免得改半天最后保存失败。"""
        folder = os.path.dirname(os.path.abspath(path)) or "."
        probe = os.path.join(folder, ".pese_write_test")
        try:
            with open(probe, "wb") as f:
                f.write(b"x")
            os.remove(probe)
            return
        except OSError:
            pass

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("这个文件夹不能写入")
        diag = _diag_writable(folder)
        hint = f"\n\n诊断文件：{diag}" if diag else ""
        box.setText(f"当前程序没有权限往这里写文件：\n{folder}\n\n"
                    "改完点保存会失败。可以让程序以管理员身份重新打开。" + hint)
        box.setInformativeText(
            "如果是因为火绒/360 等安全软件拦截，提权也绕不过去，\n"
            "需要把程序和存档目录加进安全软件的信任区。")
        retry = box.addButton("以管理员身份重试", QMessageBox.AcceptRole)
        box.addButton("先只读打开", QMessageBox.RejectRole)
        box.exec_()
        if box.clickedButton() is not retry:
            return
        if relaunch_as_admin(path):
            QApplication.instance().quit()
        else:
            QMessageBox.information(self, "没有提权",
                                    "提权被取消或被系统拒绝，继续以当前权限运行。")

    def eventFilter(self, obj, ev):
        # 拖拽时把鼠标停在「上一箱 / 下一箱」按钮上会自动翻箱（下拉框不再响应悬停）
        box_nav = (getattr(self, "box_prev_btn", None),
                   getattr(self, "box_next_btn", None))
        if any(obj is w for w in box_nav if w is not None) and \
                ev.type() in (QEvent.DragEnter, QEvent.DragMove):
            now = time.time()
            if not getattr(self, "_combo_hover_at", 0):
                self._combo_hover_at = now
            elif now - self._combo_hover_at > 0.8:
                self._step_box(-1 if obj is self.box_prev_btn else 1)
                self._combo_hover_at = now
            ev.accept()
            return True
        if any(obj is w for w in box_nav if w is not None) and \
                ev.type() == QEvent.DragLeave:
            self._combo_hover_at = 0
            ev.accept()
            return True
        if obj is getattr(self, "tabbar", None) and ev.type() in (QEvent.DragEnter,
                                                                  QEvent.DragMove):
            idx = self.tabbar.tabAt(ev.pos())
            now = time.time()
            if idx != getattr(self, "_hover_tab", -1):
                self._hover_tab = idx
                self._hover_time = now
            elif (idx >= 0 and idx != self.tabs.currentIndex()
                  and now - getattr(self, "_hover_time", now) > 0.6):
                self.tabs.setCurrentIndex(idx)
                self._hover_tab = -1
            ev.accept()
            return True
        return super().eventFilter(obj, ev)

    def _on_profile_changed(self, idx):
        pid = self.profile_combo.itemData(idx)
        if not pid or pid == _current_profile_id():
            return
        load_profile_data(pid)

        # 关闭当前存档，避免用旧 profile 解析过的数据继续操作
        self.save = None
        self.info.setText("已切换改版，请重新打开存档")
        self.party.setRowCount(6)
        self.box_table.setRowCount(BOX_SLOTS)
        self.bag_table.setRowCount(0)
        self.t_name.clear()
        self.t_gender.clear()
        self.t_id.clear()
        self.t_time.clear()
        self.t_money.setValue(0)
        self.t_coins.setValue(0)

        QMessageBox.information(
            self, "已切换",
            f"当前改版：{PROFILE.name}\n请重新打开 .sav 存档。")

    def _add_watermark(self):
        from PyQt5.QtWidgets import QLabel
        self.author_label = QLabel("作者：Rame")
        self.author_label.setStyleSheet(
            "color: #E8F5E5; font-size: 10pt; font-weight: 600;"
            "background: transparent; padding: 0px 10px 0px 0px;"
        )
        self.statusBar().addPermanentWidget(self.author_label)

    def _init_ui(self):
        cw = QWidget()
        layout = QVBoxLayout(cw)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QWidget()
        header.setObjectName("Header")
        header.setAttribute(Qt.WA_StyledBackground, True)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(16, 10, 16, 10)
        icon = QLabel()
        icon.setPixmap(make_pokeball_icon(52).pixmap(52, 52))
        hl.addWidget(icon)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        t1 = QLabel("Pokémon Expansion 存档编辑器")
        t1.setObjectName("HeaderTitle")
        t2 = QLabel("Lucid / Run & Bun / Null · 队伍 · 箱子 · 背包 · 训练家")
        t2.setObjectName("HeaderSub")
        titles.addWidget(t1)
        titles.addWidget(t2)
        hl.addLayout(titles)
        hl.addStretch()
        layout.addWidget(header)

        bar = QWidget()
        bar.setObjectName("Toolbar")
        bar.setAttribute(Qt.WA_StyledBackground, True)
        top = QHBoxLayout(bar)
        top.setContentsMargins(12, 7, 12, 7)
        b1 = QPushButton("打开 .sav")
        b1.clicked.connect(self.open_file)
        b2 = QPushButton("保存")
        b2.clicked.connect(self.save_file)
        top.addWidget(QLabel("改版:"))
        self.profile_label = QLabel("未打开")
        top.addWidget(self.profile_label)
        b3 = QPushButton("📤 导出到 Showdown")
        b3.clicked.connect(self._export_all_showdown)
        top.addWidget(b1)
        top.addWidget(b2)
        top.addWidget(b3)
        self.info = QLabel("未打开文件")
        top.addWidget(self.info)
        top.addStretch()
        layout.addWidget(bar)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._make_trainer(), "训练家")
        self.tabs.addTab(self._make_party(), "队伍")
        self.tabs.addTab(self._make_box(), "箱子")
        self.tabs.addTab(self._make_bag(), "背包")
        # 拖拽时把鼠标移到另一个标签上就自动切页（跨页拖拽用）
        self.tabbar = self.tabs.tabBar()
        self.tabbar.setAcceptDrops(True)
        self.tabbar.installEventFilter(self)
        if hasattr(self, "box_combo"):
            self.box_combo.setAcceptDrops(True)
            self.box_combo.installEventFilter(self)
        for _w in (getattr(self, "box_prev_btn", None),
                   getattr(self, "box_next_btn", None)):
            if _w is not None:
                _w.setAcceptDrops(True)
                _w.installEventFilter(self)
        layout.addWidget(self.tabs, 1)
        self.setCentralWidget(cw)

    def _make_trainer(self):
        w = QWidget()
        w.setObjectName("Page")
        v = QVBoxLayout(w)
        v.setContentsMargins(14, 14, 14, 14)
        v.setSpacing(12)

        card = QGroupBox("训练家")
        g = QGridLayout(card)
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(10)
        g.setColumnStretch(1, 1)
        g.setColumnStretch(3, 1)
        self.t_name = QLineEdit()
        self.t_name.setMaxLength(7)
        self.t_name.setToolTip("训练家名字（英文最多 7 字符 / 中文最多 3 个汉字）")
        self.t_name.setStyleSheet("font-size:12pt; font-weight:700;")
        self.t_gender = QLineEdit(); self.t_gender.setReadOnly(True)
        self.t_id = QLineEdit(); self.t_id.setReadOnly(True)
        self.t_time = QLineEdit(); self.t_time.setReadOnly(True)
        self.t_money = QSpinBox(); self.t_money.setRange(0, 9999999)
        self.t_coins = QSpinBox(); self.t_coins.setRange(0, 99999)
        g.addWidget(QLabel("名字:"), 0, 0)
        g.addWidget(self.t_name, 0, 1, 1, 3)
        g.addWidget(QLabel("性别:"), 1, 0); g.addWidget(self.t_gender, 1, 1)
        g.addWidget(QLabel("ID:"), 1, 2); g.addWidget(self.t_id, 1, 3)
        g.addWidget(QLabel("游戏时间:"), 2, 0); g.addWidget(self.t_time, 2, 1)
        g.addWidget(QLabel("金钱:"), 2, 2); g.addWidget(self.t_money, 2, 3)
        g.addWidget(QLabel("硬币:"), 3, 0); g.addWidget(self.t_coins, 3, 1)
        v.addWidget(card)

        mid = QHBoxLayout()
        mid.setSpacing(12)

        badges = QGroupBox("徽章")
        bg = QGridLayout(badges)
        bg.setContentsMargins(12, 8, 12, 12)
        bg.setHorizontalSpacing(10)
        bg.setVerticalSpacing(10)
        self.badge_checks = []
        for i, name in enumerate(("岩石", "格斗", "电力", "烈焰",
                                  "平衡", "羽翼", "心灵", "雨滴")):
            cb = QCheckBox(name + "徽章")
            cb.setObjectName("Badge")
            cb.setFixedSize(132, 34)
            cb.setEnabled(False)
            cb.setToolTip("徽章目前只读")
            cb.stateChanged.connect(lambda st, idx=i: self._on_badge(idx, st))
            bg.addWidget(cb, i // 4, i % 4)
            self.badge_checks.append(cb)
        badges.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        mid.addWidget(badges, 0, Qt.AlignTop)

        info = QGroupBox("存档信息")
        ig = QGridLayout(info)
        ig.setHorizontalSpacing(12)
        ig.setVerticalSpacing(10)
        ig.setColumnStretch(1, 1)
        ig.setColumnStretch(3, 1)
        self.t_file = QLabel("—")
        self.t_profile = QLabel("—")
        self.t_slot = QLabel("—")
        self.t_size = QLabel("—")
        self.t_mod = QLabel("—")
        self.t_file.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        ig.addWidget(QLabel("文件:"), 0, 0); ig.addWidget(self.t_file, 0, 1, 1, 3)
        ig.addWidget(QLabel("改版:"), 1, 0); ig.addWidget(self.t_profile, 1, 1)
        ig.addWidget(QLabel("槽位:"), 1, 2); ig.addWidget(self.t_slot, 1, 3)
        ig.addWidget(QLabel("大小:"), 2, 0); ig.addWidget(self.t_size, 2, 1)
        ig.addWidget(QLabel("修改时间:"), 2, 2); ig.addWidget(self.t_mod, 2, 3)
        mid.addWidget(info, 1)
        v.addLayout(mid)

        overview = QGroupBox("队伍概览")
        ov = QHBoxLayout(overview)
        ov.setContentsMargins(12, 6, 12, 12)
        ov.setSpacing(10)
        self.ov_labels = []
        for _ in range(6):
            lb = QLabel("空")
            lb.setObjectName("OvChip")
            lb.setAlignment(Qt.AlignCenter)
            lb.setMinimumHeight(66)
            lb.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            ov.addWidget(lb)
            self.ov_labels.append(lb)
        v.addWidget(overview)

        v.addStretch()
        return w

    def _make_party(self):
        w = QWidget()
        w.setObjectName("Page")
        v = QVBoxLayout()
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(4)

        toolbar = QHBoxLayout()
        drag_hint = QLabel("💡 拖动行可调整顺序（其余自动顺移）；拖到「箱子」标签的表格上 = 存进箱子")
        drag_hint.setStyleSheet(
            "color:#5D7A63; background:#F4FAF1; border:1px solid #D9E8D6;"
            "border-radius:8px; padding:5px 10px;")
        toolbar.addWidget(drag_hint)
        toolbar.addStretch()
        v.addLayout(toolbar)

        self.party = SwapTable(6, 4)
        self.party.setHorizontalHeaderLabels(["槽", "昵称", "等级", "物种"])
        hh = self.party.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        self.party.setSelectionBehavior(QTableWidget.SelectRows)
        self.party.verticalHeader().setVisible(False)
        self.party.verticalHeader().setDefaultSectionSize(62)
        self.party.setShowGrid(False)
        self.party.setAlternatingRowColors(True)
        self.party.setWordWrap(False)
        self.party.setItemDelegate(RowCardDelegate(4, self.party))
        self.party.setSelectionMode(QTableWidget.SingleSelection)
        self.party.cellDoubleClicked.connect(self.edit_party)
        self.party.setDragEnabled(True)
        self.party.setAcceptDrops(True)
        self.party.setDropIndicatorShown(True)
        self.party.setDragDropMode(QAbstractItemView.InternalMove)
        self.party.swapRequested.connect(self._move_party_row)
        self.party.drag_kind = "party"
        self.party.dragHover.connect(lambda a, b: self._preview_swap("party", a, b))
        self.party.dragLeft.connect(self._clear_preview)
        self.party.transferRequested.connect(
            lambda payload, row: self._transfer_mon(payload, row, "party"))

        # 右键菜单
        self.party.setContextMenuPolicy(Qt.CustomContextMenu)
        self.party.customContextMenuRequested.connect(
            lambda pos: self._row_context_menu(self.party, pos, self.edit_party))

        # 回车编辑
        QShortcut(QKeySequence("Return"), self.party, self._edit_selected_party)
        QShortcut(QKeySequence("Enter"), self.party, self._edit_selected_party)

        split = QSplitter(Qt.Horizontal)
        split.addWidget(self.party)
        self.party.setMinimumWidth(430)
        self.party_detail_holder = QWidget()
        self.party_detail_layout = QVBoxLayout(self.party_detail_holder)
        self.party_detail_layout.setContentsMargins(0, 0, 0, 0)
        self.party_detail_hint = QLabel("点击左侧任意宝可梦，在这里直接编辑\n右侧改完点顶部『保存』统一写入 .sav")
        self.party_detail_hint.setAlignment(Qt.AlignCenter)
        self.party_detail_hint.setStyleSheet("color:#999; padding:20px;")
        self.party_detail_layout.addWidget(self.party_detail_hint)
        self.party_detail_layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(self.party_detail_holder)
        self.party_scroll = scroll
        split.addWidget(scroll)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 3)
        v.addWidget(split)
        v.setStretch(1, 1)
        self.party_detail = None
        self.party_detail_row = -1
        self.party.itemSelectionChanged.connect(self._on_party_selected)
        w.setLayout(v)
        return w

    def _make_box(self):
        w = QWidget()
        w.setObjectName("Page")
        v = QVBoxLayout()
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(4)

        top = QHBoxLayout()
        top.addWidget(QLabel("箱子:"))
        self.box_combo = QComboBox()
        for i in range(BOX_COUNT):
            self.box_combo.addItem(f"箱子 {i + 1}")
        self.box_combo.currentIndexChanged.connect(self.refresh_box)
        top.addWidget(self.box_combo)
        self.box_prev_btn = QPushButton("◀ 上一箱")
        self.box_prev_btn.setFixedHeight(30)
        self.box_prev_btn.clicked.connect(lambda: self._step_box(-1))
        top.addWidget(self.box_prev_btn)
        self.box_next_btn = QPushButton("下一箱 ▶")
        self.box_next_btn.setFixedHeight(30)
        self.box_next_btn.clicked.connect(lambda: self._step_box(1))
        top.addWidget(self.box_next_btn)

        self.box_search = QLineEdit()
        self.box_search.setPlaceholderText("搜索昵称 / 物种 / PID")
        self.box_search.setMaximumWidth(240)
        self.box_search.textChanged.connect(self._filter_box)
        top.addWidget(self.box_search)
        box_hint = QLabel("💡 拖动格子可调整顺序（其余自动顺移）；拖到「队伍」标签的表格上 = 取到队伍")
        box_hint.setStyleSheet(
            "color:#5D7A63; background:#F4FAF1; border:1px solid #D9E8D6;"
            "border-radius:8px; padding:5px 10px;")
        top.addWidget(box_hint)
        top.addStretch()
        v.addLayout(top)

        self.box_table = SwapTable(BOX_SLOTS, 3)
        self.box_table.setHorizontalHeaderLabels(["槽", "昵称", "物种"])
        hh = self.box_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        self.box_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.box_table.verticalHeader().setVisible(False)
        self.box_table.verticalHeader().setDefaultSectionSize(44)
        self.box_table.setShowGrid(False)
        self.box_table.setAlternatingRowColors(True)
        self.box_table.setItemDelegate(RowCardDelegate(3, self.box_table))
        self.box_table.setAutoScroll(False)
        self.box_table.setSelectionMode(QTableWidget.SingleSelection)
        self.box_table.cellDoubleClicked.connect(self.edit_box)
        self.box_table.setDragEnabled(True)
        self.box_table.setAcceptDrops(True)
        self.box_table.setDropIndicatorShown(True)
        self.box_table.setDragDropMode(QAbstractItemView.InternalMove)
        self.box_table.swapRequested.connect(self._move_box_slot)
        self.box_table.drag_kind = "box"
        self.box_table.dragHover.connect(lambda a, b: self._preview_swap("box", a, b))
        self.box_table.dragLeft.connect(self._clear_preview)
        self.box_table.transferRequested.connect(
            lambda payload, row: self._transfer_mon(payload, row, "box"))

        self.box_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.box_table.customContextMenuRequested.connect(
            lambda pos: self._row_context_menu(self.box_table, pos, self.edit_box))

        QShortcut(QKeySequence("Return"), self.box_table, self._edit_selected_box)
        QShortcut(QKeySequence("Enter"), self.box_table, self._edit_selected_box)

        split = QSplitter(Qt.Horizontal)
        split.addWidget(self.box_table)
        self.box_table.setMinimumWidth(430)
        self.box_detail_holder = QWidget()
        self.box_detail_layout = QVBoxLayout(self.box_detail_holder)
        self.box_detail_layout.setContentsMargins(0, 0, 0, 0)
        self.box_detail_hint = QLabel("点击左侧任意宝可梦，在这里直接编辑\n右侧改完点顶部『保存』统一写入 .sav")
        self.box_detail_hint.setAlignment(Qt.AlignCenter)
        self.box_detail_hint.setStyleSheet("color:#999; padding:20px;")
        self.box_detail_layout.addWidget(self.box_detail_hint)
        self.box_detail_layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(self.box_detail_holder)
        self.box_scroll = scroll
        split.addWidget(scroll)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 3)
        v.addWidget(split)
        v.setStretch(1, 1)
        self.box_detail = None
        self.box_detail_row = -1
        self.box_table.itemSelectionChanged.connect(self._on_box_selected)
        w.setLayout(v)
        return w

    def _apply_party_detail(self):
        dlg = getattr(self, "party_detail", None)
        if dlg is not None:
            try:
                # 面板可能还挂在旧的存档对象/旧的缓冲上，保存前重新绑定
                dlg.save = self.save
                dlg.data = self.save.sb1
                dlg._save()
            except Exception as e:
                QMessageBox.warning(self, "应用修改失败", str(e))
                return
            self._sync_party_row()

    def _sync_party_row(self, row=None):
        """详情面板保存后，把表格里这一行 + 队伍概览一起刷新，避免显示旧数据。"""
        if not self.save:
            return
        row = self.party_detail_row if row is None else row
        n = self.save.get_party_count()
        if not (0 <= row < min(6, n)):
            return
        mon, lv = self.save.get_party_mon(row)
        nick = self.codec.decode(mon['nick'], PROFILE.nickname_len)
        species_id = get_species(mon)
        for c, txt in enumerate((str(row + 1), nick, str(lv),
                                 get_species_name(species_id))):
            it = self.party.item(row, c)
            if it is None:
                it = QTableWidgetItem()
                self.party.setItem(row, c, it)
            it.setText(txt)
        self._refresh_party_overview()

    def _on_party_selected(self):
        if not self.save:
            return
        row = self.party.currentRow()
        if row < 0 or row >= self.save.get_party_count():
            return
        if row == self.party_detail_row and self.party_detail is not None:
            return
        self._apply_party_detail()
        old = self.party_detail
        if old is not None:
            self.party_detail_layout.removeWidget(old)
            old.setParent(None)
            old.deleteLater()
            self.party_detail = None
        self.party_detail_hint.hide()
        self.party_detail = PokemonDetailDialog(
            self.save, self.save.sb1, S1_PARTY + row * PROFILE.party_mon_size,
            f"队伍 #{row + 1}", is_party=True, parent=self, embedded=True)
        self.party_detail.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.party_detail_layout.insertWidget(0, self.party_detail)
        self.party_detail_row = row

    def _apply_box_detail(self):
        dlg = getattr(self, "box_detail", None)
        if dlg is not None:
            try:
                dlg.save = self.save
                dlg.data = self.save.storage
                dlg._save()
            except Exception as e:
                QMessageBox.warning(self, "应用修改失败", str(e))
                return
            self._sync_box_row()

    def _sync_box_row(self, row=None):
        """箱子详情保存后同步表格这一行。"""
        if not self.save:
            return
        row = self.box_detail_row if row is None else row
        if not (0 <= row < BOX_SLOTS):
            return
        mon = self.save.get_box_mon(self.box_combo.currentIndex(), row)
        if not mon['pid']:
            return
        nick = self.codec.decode(mon['nick'], PROFILE.nickname_len)
        species_id = get_species(mon)
        for c, txt in enumerate((str(row + 1), nick,
                                 get_species_name(species_id))):
            it = self.box_table.item(row, c)
            if it is None:
                it = QTableWidgetItem()
                self.box_table.setItem(row, c, it)
            it.setText(txt)

    def _on_box_selected(self):
        if not self.save:
            return
        row = self.box_table.currentRow()
        if row < 0:
            return
        box = self.box_combo.currentIndex()
        mon = self.save.get_box_mon(box, row)
        if not mon['pid']:
            return
        if row == self.box_detail_row and self.box_detail is not None:
            return
        self._apply_box_detail()
        old = self.box_detail
        if old is not None:
            self.box_detail_layout.removeWidget(old)
            old.setParent(None)
            old.deleteLater()
            self.box_detail = None
        self.box_detail_hint.hide()
        off = STORAGE_BOXES + (box * BOX_SLOTS + row) * PROFILE.box_mon_size
        self.box_detail = PokemonDetailDialog(
            self.save, self.save.storage, off,
            f"箱子{box + 1} 槽{row + 1}", is_party=False, parent=self, embedded=True)
        self.box_detail.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.box_detail_layout.insertWidget(0, self.box_detail)
        self.box_detail_row = row

    def _deposit_selected_party(self):
        """把队伍里选中的宝可梦放进箱子（箱子只存 80/84 字节基础结构，安全）。"""
        if not self.save:
            return
        row = self.party.currentRow()
        if row < 0:
            row = self.party_detail_row
        n = self.save.get_party_count()
        if not (0 <= row < n):
            QMessageBox.information(self, "提示", "先在左边选中一只队伍里的宝可梦。")
            return
        mon, lv = self.save.get_party_mon(row)
        nick = self.codec.decode(mon['nick'], PROFILE.nickname_len)
        sp = get_species_name(get_species(mon))
        if n <= 1:
            QMessageBox.information(
                self, "不能存",
                f"队伍里只剩「{nick}」这一只，至少要留一只在身边，不能存进箱子。")
            return
        dlg = BoxPickDialog(self.save, f"Lv{lv} {nick}（{sp}）", self)
        if dlg.exec_() != QDialog.Accepted:
            return
        box, slot = dlg.selected()
        if box is None or slot is None:
            return
        self._apply_party_detail()
        self._deposit_mon(row, box, slot)
        self.statusBar().showMessage(
            f"已把「{nick}」放进 箱子{box + 1} 第{slot + 1}格（记得点顶部『保存』写回 .sav）", 8000)

    def _deposit_mon(self, idx, box, slot):
        """把队伍第 idx 只整块写进箱子空格，再把队伍后面的往前补一格。"""
        s = self.save
        ps = PROFILE.party_mon_size
        bs = PROFILE.box_mon_size
        n = s.get_party_count()
        poff = S1_PARTY + idx * ps
        blk = bytes(s.sb1[poff:poff + ps])
        boff = STORAGE_BOXES + (box * BOX_SLOTS + slot) * bs
        s.storage[boff:boff + bs] = blk[:bs]
        for i in range(idx, n - 1):
            s.sb1[S1_PARTY + i * ps:S1_PARTY + (i + 1) * ps] = \
                s.sb1[S1_PARTY + (i + 1) * ps:S1_PARTY + (i + 2) * ps]
        s.sb1[S1_PARTY + (n - 1) * ps:S1_PARTY + n * ps] = b'\x00' * ps
        s.sb1[S1_PARTY_COUNT] = n - 1
        self._drop_party_detail()
        self.refresh_party()
        self.refresh_box()
        self._refresh_party_overview()

    # ---------- 队伍 ↔ 箱子 互相拖拽 ----------
    def _level_from_exp(self, species_id, exp):
        curve = GROWTH_MAP.get(species_id)
        if curve is None:
            curve = _GROWTH[species_id] if 0 <= species_id < len(_GROWTH) else 0
        lv = 1
        for cand in range(2, 101):
            if exp_required(curve, cand) <= exp:
                lv = cand
            else:
                break
        return lv

    def _box_block_to_party(self, blk):
        """箱子里的 80/84 字节 → 队伍结构（补上等级、状态、六项能力值）。"""
        ps, bs = PROFILE.party_mon_size, PROFILE.box_mon_size
        buf = bytearray(ps)
        buf[:bs] = blk[:bs]
        mon = parse_box_mon(buf, 0)
        sp = get_species(mon)
        ivs = get_ivs(mon['subs'], PROFILE)
        evs = _get_ev_from_subs(mon['subs'])
        nat = read_nature(mon['subs'], PROFILE, plain=bytes(buf[:80]))
        if nat is None:
            nat = mon['pid'] % 25
        exp = u32(mon['subs'][0], 0x04) & 0x1FFFFF
        lv = self._level_from_exp(sp, exp)
        if sp not in GROWTH_MAP:
            # 这只物种没有可靠的成长曲线，经验反推的等级可能不准，问一下更保险
            guess, ok = QInputDialog.getInt(
                self, "确认等级",
                f"「{get_species_name(sp)}」没有可靠的成长曲线，\n"
                f"按经验推算的等级是 {lv}，请确认实际等级：",
                lv, 1, 100, 1)
            if not ok:
                return None
            lv = guess
        st = calc_stats(sp, lv, ivs, evs, nat)
        off = PROFILE.level_offset
        buf[off - 4:off] = (0).to_bytes(4, "little")   # 状态清空
        buf[off] = lv & 0xFF
        buf[off + 1] = 0xFF                            # 无邮件
        if st:
            put_u16(buf, off + 2, st[0])               # 当前 HP
            put_u16(buf, off + 4, st[0])               # 最大 HP
            for k in range(5):
                put_u16(buf, off + 6 + k * 2, st[k + 1])
        return bytes(buf)

    def _transfer_mon(self, payload, dst_row, target_kind=None):
        if not self.save:
            return
        try:
            kind, idx = payload.split(":")
            idx = int(idx)
        except Exception:
            return
        if kind == target_kind:
            # 同一张表内部拖动 = 移动，不能当成跨表转移
            if kind == "party":
                self._move_party_row(idx, dst_row)
            else:
                self._move_box_slot(idx, dst_row)
        elif kind == "party":
            self._party_to_box(idx, dst_row)
        elif kind == "box":
            self._box_to_party(idx, dst_row)

    def _party_to_box(self, pidx, slot):
        s = self.save
        ps, bs = PROFILE.party_mon_size, PROFILE.box_mon_size
        n = s.get_party_count()
        if not (0 <= pidx < n):
            return
        self._apply_party_detail()
        poff = S1_PARTY + pidx * ps
        boff = STORAGE_BOXES + (self.box_combo.currentIndex() * BOX_SLOTS + slot) * bs
        pblk = bytes(s.sb1[poff:poff + ps])
        bblk = bytes(s.storage[boff:boff + bs])
        s.storage[boff:boff + bs] = pblk[:bs]
        if any(bblk):
            _nb = self._box_block_to_party(bblk)
            if _nb is None:
                return
            s.sb1[poff:poff + ps] = _nb
        else:
            for k in range(pidx, n - 1):
                s.sb1[S1_PARTY + k * ps:S1_PARTY + (k + 1) * ps] = \
                    s.sb1[S1_PARTY + (k + 1) * ps:S1_PARTY + (k + 2) * ps]
            s.sb1[S1_PARTY + (n - 1) * ps:S1_PARTY + n * ps] = b'\x00' * ps
            s.sb1[S1_PARTY_COUNT] = n - 1
        self._drop_party_detail()
        self.refresh_party()
        self.refresh_box()
        self.statusBar().showMessage("已放进箱子（记得点『保存』）", 6000)

    def _box_to_party(self, slot, prow):
        s = self.save
        ps, bs = PROFILE.party_mon_size, PROFILE.box_mon_size
        boff = STORAGE_BOXES + (self.box_combo.currentIndex() * BOX_SLOTS + slot) * bs
        bblk = bytes(s.storage[boff:boff + bs])
        if not any(bblk):
            return
        n = s.get_party_count()
        if prow >= n:
            if n >= 6:
                self.statusBar().showMessage("队伍满了，先把一只放回箱子", 5000)
                return
            prow = n
            s.sb1[S1_PARTY_COUNT] = n + 1
        else:
            poff = S1_PARTY + prow * ps
            back = bytes(s.sb1[poff:poff + ps])
            s.storage[boff:boff + bs] = back[:bs]
        poff = S1_PARTY + prow * ps
        _nb2 = self._box_block_to_party(bblk)
        if _nb2 is None:
            return
        s.sb1[poff:poff + ps] = _nb2
        self._drop_party_detail()
        self.refresh_party()
        self.refresh_box()
        self.statusBar().showMessage("已放进队伍（记得点『保存』）", 6000)

    def _step_box(self, delta):
        if not hasattr(self, "box_combo"):
            return
        n = self.box_combo.count()
        if n:
            self.box_combo.setCurrentIndex((self.box_combo.currentIndex() + delta) % n)

    def _pick_codec(self):
        """逐字符串自动选码表：英文名走 Gen3，中文名走汉化码表。"""
        return HybridCodec() if PROFILE.codec == "gen3" else JiulvCodec()

    def _preview_swap(self, kind, a, b):
        """拖到某一行上时先把两行对调显示，松手前就能看到效果。"""
        tbl = self.party if kind == "party" else self.box_table
        if getattr(self, "_preview_pair", None) == (tbl, a, b):
            return
        self._clear_preview()
        cells = []
        for r in (a, b):
            cells.append([(tbl.item(r, c).text() if tbl.item(r, c) else "")
                          for c in range(tbl.columnCount())])
        for c in range(tbl.columnCount()):
            for r, src in ((a, cells[1]), (b, cells[0])):
                it = tbl.item(r, c)
                if it is not None:
                    it.setText(src[c])
        self._preview_pair = (tbl, a, b)

    def _clear_preview(self):
        pair = getattr(self, "_preview_pair", None)
        if not pair:
            return
        self._preview_pair = None
        if pair[0] is self.party:
            self.refresh_party()
        else:
            self.refresh_box()

    def _move_party_row(self, a, b):
        """把队伍第 a 只插到第 b 位（其余依次上移/下移，不是互换）。"""
        if getattr(self, "_preview_pair", None):
            self._clear_preview()
        if not self.save:
            return
        n = self.save.get_party_count()
        if not (0 <= a < n and 0 <= b < n) or a == b:
            return
        self._apply_party_detail()
        ps = PROFILE.party_mon_size
        blk = bytes(self.save.sb1[S1_PARTY + a * ps:S1_PARTY + (a + 1) * ps])
        if a < b:
            for k in range(a, b):
                self.save.sb1[S1_PARTY + k * ps:S1_PARTY + (k + 1) * ps] = \
                    self.save.sb1[S1_PARTY + (k + 1) * ps:S1_PARTY + (k + 2) * ps]
        else:
            for k in range(a, b, -1):
                self.save.sb1[S1_PARTY + k * ps:S1_PARTY + (k + 1) * ps] = \
                    self.save.sb1[S1_PARTY + (k - 1) * ps:S1_PARTY + k * ps]
        self.save.sb1[S1_PARTY + b * ps:S1_PARTY + (b + 1) * ps] = blk
        self._drop_party_detail()
        self.refresh_party()
        self.party.setCurrentCell(b, 0)
        self.statusBar().showMessage("已移动位置（记得点『保存』）", 5000)

    def _move_box_slot(self, a, b):
        """箱子内把 a 格插到 b 格，其余格子顺移。"""
        if getattr(self, "_preview_pair", None):
            self._clear_preview()
        if not self.save or a == b:
            return
        bs = PROFILE.box_mon_size
        base = STORAGE_BOXES + self.box_combo.currentIndex() * BOX_SLOTS * bs
        if not (0 <= a < BOX_SLOTS and 0 <= b < BOX_SLOTS):
            return
        self._apply_box_detail()
        blk = bytes(self.save.storage[base + a * bs:base + (a + 1) * bs])
        if a < b:
            for k in range(a, b):
                self.save.storage[base + k * bs:base + (k + 1) * bs] = \
                    self.save.storage[base + (k + 1) * bs:base + (k + 2) * bs]
        else:
            for k in range(a, b, -1):
                self.save.storage[base + k * bs:base + (k + 1) * bs] = \
                    self.save.storage[base + (k - 1) * bs:base + k * bs]
        self.save.storage[base + b * bs:base + (b + 1) * bs] = blk
        self._drop_box_detail()
        self.refresh_box()
        self.box_table.setCurrentCell(b, 0)
        self.statusBar().showMessage("已移动格子（记得点『保存』）", 5000)

    def _swap_party_rows(self, a, b):
        """队伍里把 a、b 两格的宝可梦整块对调（不是插入移动）。"""
        if not self.save:
            return
        n = self.save.get_party_count()
        if a == b or not (0 <= a < n and 0 <= b < n):
            if a != b:
                self.statusBar().showMessage("只能和队伍里已有的宝可梦交换位置", 4000)
            return
        self._apply_party_detail()
        size = PROFILE.party_mon_size
        off_a = S1_PARTY + a * size
        off_b = S1_PARTY + b * size
        blk_a = bytes(self.save.sb1[off_a:off_a + size])
        blk_b = bytes(self.save.sb1[off_b:off_b + size])
        self.save.sb1[off_a:off_a + size] = blk_b
        self.save.sb1[off_b:off_b + size] = blk_a
        self._drop_party_detail()
        self.refresh_party()
        self.party.setCurrentCell(a, 0)
        self.statusBar().showMessage(
            f"已交换第 {a + 1} 位和第 {b + 1} 位（记得点顶部『保存』写回 .sav）", 6000)

    def _drop_party_detail(self):
        old = getattr(self, "party_detail", None)
        if old is not None:
            self.party_detail_layout.removeWidget(old)
            old.setParent(None)
            old.deleteLater()
            self.party_detail = None
        self.party_detail_row = -1
        self.party_detail_hint.show()

    def _swap_box_slots(self, a, b):
        """箱子里把 a、b 两格整块对调。"""
        if not self.save:
            return
        if a == b or not (0 <= a < BOX_SLOTS and 0 <= b < BOX_SLOTS):
            return
        self._apply_box_detail()
        size = PROFILE.box_mon_size
        base = STORAGE_BOXES + self.box_combo.currentIndex() * BOX_SLOTS * size
        off_a = base + a * size
        off_b = base + b * size
        blk_a = bytes(self.save.storage[off_a:off_a + size])
        blk_b = bytes(self.save.storage[off_b:off_b + size])
        self.save.storage[off_a:off_a + size] = blk_b
        self.save.storage[off_b:off_b + size] = blk_a
        self._drop_box_detail()
        self.refresh_box()
        self.box_table.setCurrentCell(a, 0)
        self.statusBar().showMessage(
            f"已交换箱子第 {a + 1} 格和第 {b + 1} 格（记得点顶部『保存』写回 .sav）", 6000)

    def _drop_box_detail(self):
        old = getattr(self, "box_detail", None)
        if old is not None:
            self.box_detail_layout.removeWidget(old)
            old.setParent(None)
            old.deleteLater()
            self.box_detail = None
        self.box_detail_row = -1
        self.box_detail_hint.show()

    def _make_bag(self):
        w=QWidget(); w.setObjectName("Page"); v=QVBoxLayout()
        top=QHBoxLayout(); top.addWidget(QLabel("口袋:"))
        self.pocket_combo=QComboBox()
        for name,_,_ in BAG_POCKETS: self.pocket_combo.addItem(name)
        self.pocket_combo.currentIndexChanged.connect(self.refresh_bag)
        top.addWidget(self.pocket_combo); top.addStretch()
        self.bag_nonempty = QCheckBox("只看非空")
        self.bag_nonempty.setChecked(True)
        self.bag_nonempty.stateChanged.connect(self.refresh_bag)
        top.addWidget(self.bag_nonempty)
        v.addLayout(top)
        self.bag_table=QTableWidget(0,3)
        hh = self.bag_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.bag_table.setHorizontalHeaderLabels(["槽", "物品", "数量"])
        self.bag_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.bag_table.cellDoubleClicked.connect(self.edit_bag)
        v.addWidget(self.bag_table); w.setLayout(v); return w

    def _reset_ui(self):
        """加载新存档前清空旧界面，避免残留上一份存档的数据"""
        for attr in ("party_detail", "box_detail"):
            d = getattr(self, attr, None)
            if d is not None:
                d.setParent(None)
                d.deleteLater()
                setattr(self, attr, None)
        self.party_detail_row = -1
        self.box_detail_row = -1
        if getattr(self, "party_detail_hint", None) is not None:
            self.party_detail_hint.show()
        if getattr(self, "box_detail_hint", None) is not None:
            self.box_detail_hint.show()
        for r in range(6):
            for c in range(5):
                self.party.setItem(r, c, QTableWidgetItem(""))
        for r in range(BOX_SLOTS):
            for c in range(4):
                self.box_table.setItem(r, c, QTableWidgetItem(""))
        self.bag_table.setRowCount(0)
        self.t_name.clear()
        self.t_gender.clear()
        self.t_id.clear()
        self.t_time.clear()
        self.t_money.setValue(0)
        self.t_coins.setValue(0)
        for cb in getattr(self, "badge_checks", []):
            cb.blockSignals(True)
            cb.setChecked(False)
            cb.blockSignals(False)
        for lbl in (getattr(self, "t_file", None), getattr(self, "t_profile", None),
                    getattr(self, "t_slot", None), getattr(self, "t_size", None),
                    getattr(self, "t_mod", None)):
            if lbl is not None:
                lbl.setText("—")
        self.save = None

    def open_file(self):
        last_dir = self.settings.value("last_dir", "", type=str)
        path, _ = QFileDialog.getOpenFileName(
            self, "打开存档", last_dir, "Save (*.sav);;All (*)")
        if not path:
            return
        self.open_path(path)

    def open_path(self, path):
        detected = detect_profile(path)
        if not detected:
            QMessageBox.critical(
                self, "无法识别",
                "这个存档不是 Lucid / RnB（或已知改版）的存档，已拒绝打开。\n"
                "如果这是新改版，请先在 profiles/ 里添加对应 profile。")
            return
        self._apply_detected_profile(detected)
        self._reset_ui()
        try:
            self.save = SaveFile(path)
            self.codec = self._pick_codec()
            if PROFILE.money_supported:
                try:
                    _m = self.save.get_money()
                    if not (0 <= _m <= 9999999):
                        QMessageBox.warning(
                            self, "profile 提示",
                            f"金钱读出异常（{_m}），当前 profile 的 "
                            f"encryptionKey 偏移 0x{PROFILE.encryption_key_offset:X} 可能不对。")
                except Exception:
                    pass
            self.settings.setValue("last_dir", os.path.dirname(path))  # 记住目录
            self._update_info(path)
            self.refresh_all()
            self._learn_growth_from_party()
            self._check_writable(path)
        except Exception as e:
            QMessageBox.critical(self, "错误", str(e))

    def _apply_detected_profile(self, pid):
        load_profile_data(pid)
        if hasattr(self, "profile_label"):
            self.profile_label.setText(f"{PROFILE.name}（自动识别）")
        # 背包口袋配置随改版变化，重建背包页
        if hasattr(self, "tabs") and self.tabs.count() >= 4:
            self.tabs.removeTab(3)
            self.tabs.insertTab(3, self._make_bag(), "背包")

    def save_file(self):
        if not self.save:
            return
        try:
            self._apply_party_detail()
            self._apply_box_detail()
            if PROFILE.money_supported:
                self.save.set_money(self.t_money.value())
            if PROFILE.coins_supported:
                self.save.set_coins(self.t_coins.value())
            if getattr(self, "t_name", None) is not None and self.save:
                _nm = self.t_name.text().strip()
                if _nm and _nm != getattr(self, "_orig_trainer_name", None):
                    _b = self.codec.encode(_nm, 7)
                    _off = getattr(self, "_pname_off", S2_PLAYER_NAME)
                    self.save.sb2[_off:_off + 7] = _b[:7].ljust(7, b"\xFF")
            a_money, b_money = self.save.save(dual_write=True)
            # 写完立刻核对磁盘：如果和内存不一致，说明被占用或写回失败，必须提示
            try:
                with open(self.save.path, "rb") as _f:
                    _disk = _f.read()
                if _disk != bytes(self.save.raw):
                    QMessageBox.warning(
                        self, "保存校验失败",
                        "磁盘上的内容和编辑器内存不一致，这次修改可能没真正写入。\n\n"
                        "常见原因：mGBA 还开着这个存档（文件被占用）。\n"
                        "请关闭模拟器后再保存一次。")
            except Exception:
                pass
            # 保存后写诊断日志（内存值 vs 磁盘值），方便定位“改了没保存”
            try:
                import time as _t
                _lg = os.path.join(tempfile.gettempdir(), "pese_save.log")
                _disk = SaveFile(self.save.path)
                with open(_lg, "a", encoding="utf-8") as _f:
                    _f.write("[%s] %s\n" % (_t.strftime("%H:%M:%S"), self.save.path))
                    for _i in range(self.save.get_party_count()):
                        _m, _lv = self.save.get_party_mon(_i)
                        _mn = (int.from_bytes(_m["subs"][0][0x08:0x0C], "little") >> 16) & 0x1F
                        try:
                            _dm, _dv = _disk.get_party_mon(_i)
                            _dn = (int.from_bytes(_dm["subs"][0][0x08:0x0C], "little") >> 16) & 0x1F
                        except Exception:
                            _dn = -1
                        _f.write("  mon%d mem=%d disk=%d %s\n" % (
                            _i + 1, _mn, _dn, "OK" if _mn == _dn else "MISMATCH"))
            except Exception:
                pass
            self._update_info()
            QMessageBox.information(
                self, "成功",
                f"已保存到：\n{self.save.path}\n\n"
                f"槽A money = {a_money}\n槽B money = {b_money}\n"
                f"原文件备份为 .bak"
            )
            self.refresh_all()
        except PermissionError as e:
            QMessageBox.critical(self, "权限错误",
                                 f"{e}\n\n请完全关闭模拟器，或把 .sav 复制到 C:\\temp\\ 再试。")
        except OSError as e:
            QMessageBox.critical(self, "写入失败", str(e))
        except Exception as e:
            QMessageBox.critical(self, "错误", str(e))

    def _update_info(self, path=None):
        """刷新顶部信息栏，显示文件修改时间，方便确认到底有没有写进 .sav"""
        if not self.save:
            return
        path = path or self.save.path
        try:
            mt = time.strftime("%H:%M:%S", time.localtime(os.path.getmtime(path)))
        except OSError:
            mt = "?"
        self.info.setText(
            f"{os.path.basename(path)} | 大小 {self.save.file_size} | "
            f"槽 {self.save.slot_name} | 文件修改 {mt}")

    def refresh_all(self):
        if not self.save: return
        self.refresh_trainer(); self.refresh_party()
        self.refresh_box(); self.refresh_bag()

    def refresh_trainer(self):
        s=self.save
        self._pname_off = int(PROFILE.data.get("player_name_offset", 0))
        if PROFILE.data.get("name_offset_auto") and s.sb2[0] != 0x7D:
            self._pname_off = 0
        self.t_name.setText(self.codec.decode(
            s.sb2[self._pname_off:self._pname_off + 7], 7))
        self._orig_trainer_name = self.t_name.text()
        self.t_gender.setText("男" if s.sb2[S2_GENDER]==0 else "女")
        tid=u32(s.sb2,S2_TRAINER_ID)
        self.t_id.setText(f"{tid&0xFFFF:05d}/{(tid>>16)&0xFFFF:05d}")
        h=u16(s.sb2,S2_PLAYTIME_HOURS); m=s.sb2[S2_PLAYTIME_MINUTES]; sec=s.sb2[S2_PLAYTIME_SECONDS]
        self.t_time.setText(f"{h}:{m:02d}:{sec:02d}")
        if PROFILE.money_supported:
            self.t_money.setValue(s.get_money())
            self.t_money.setEnabled(True)
            self.t_money.setToolTip("")
        else:
            self.t_money.setValue(0)
            self.t_money.setEnabled(False)
            self.t_money.setToolTip("这个改版暂未定位金钱偏移，保存时不会写")
        if PROFILE.coins_supported:
            self.t_coins.setValue(s.get_coins())
            self.t_coins.setEnabled(True)
            self.t_coins.setToolTip("")
        else:
            self.t_coins.setValue(0)
            self.t_coins.setEnabled(False)
            self.t_coins.setToolTip("硬币偏移未定位，只读且保存时不会写")

        for i, cb in enumerate(getattr(self, "badge_checks", [])):
            cb.blockSignals(True)
            cb.setChecked(bool(s.get_flag(0x867 + i)))
            cb.blockSignals(False)

        self._refresh_party_overview()
        self.t_file.setText(s.path)
        self.t_profile.setText(PROFILE.name)
        self.t_slot.setText(s.slot_name)
        self.t_size.setText(f"{s.file_size} 字节")
        try:
            import datetime
            self.t_mod.setText(datetime.datetime.fromtimestamp(
                os.path.getmtime(s.path)).strftime("%Y-%m-%d %H:%M:%S"))
        except Exception:
            self.t_mod.setText("—")

    def _refresh_party_overview(self):
        """训练家页的『队伍概览』胶囊，任何改动队伍顺序/内容的地方都要顺带刷它。"""
        labels = getattr(self, "ov_labels", [])
        if not labels or not self.save:
            return
        s = self.save
        for i, lb in enumerate(labels):
            try:
                if i < s.get_party_count():
                    mon, lv = s.get_party_mon(i)
                    nm = self.codec.decode(mon['nick'], PROFILE.nickname_len)
                    sp = get_species_name(get_species(mon))
                    nm = (nm.replace("&", "&amp;").replace("<", "&lt;")
                            .replace(">", "&gt;"))
                    sp = (sp.replace("&", "&amp;").replace("<", "&lt;")
                            .replace(">", "&gt;"))
                    lb.setText(
                        f"{nm} <span style='color:#6B8A74;font-weight:400'>Lv{lv}</span>"
                        f"<br><span style='color:#3E6B4D;font-size:9pt;font-weight:400'>{sp}</span>")
                    lb.setToolTip(f"{sp} · Lv{lv} · {nm}")
                else:
                    lb.setText("<span style='color:#9DB3A3'>空</span>")
                    lb.setToolTip("")
            except Exception:
                lb.setText("空")
                lb.setToolTip("")

    def _on_badge(self, idx, state):
        if not self.save:
            return
        self.save.set_flag(0x867 + idx, 1 if state else 0)
        self.statusBar().showMessage("徽章已改到内存，点顶部『保存』写回 .sav", 6000)

    def refresh_party(self):
        if not self.save:
            return
        cnt = self.save.get_party_count()
        self.party.setRowCount(6)
        for i in range(6):
            if i < cnt:
                mon, lv = self.save.get_party_mon(i)
                nick = self.codec.decode(mon['nick'], PROFILE.nickname_len)
                species_id = get_species(mon)
                self.party.setItem(i, 0, QTableWidgetItem(str(i + 1)))
                self.party.setItem(i, 1, QTableWidgetItem(nick))
                self.party.setItem(i, 2, QTableWidgetItem(str(lv)))
                self.party.setItem(i, 3, QTableWidgetItem(get_species_name(species_id)))
                _it = self.party.item(i, 1)
                _f = _it.font(); _f.setBold(True); _f.setPointSize(11); _it.setFont(_f)
                self.party.item(i, 1).setToolTip(nick)
                self.party.item(i, 3).setToolTip(get_species_name(species_id))
            else:
                for c in range(4):
                    self.party.setItem(i, c, QTableWidgetItem(""))
        self._refresh_party_overview()

    def refresh_box(self):
        if not self.save:
            return
        box = self.box_combo.currentIndex()
        self.box_table.setRowCount(BOX_SLOTS)
        for slot in range(BOX_SLOTS):
            mon = self.save.get_box_mon(box, slot)
            if mon['pid']:
                nick = self.codec.decode(mon['nick'], PROFILE.nickname_len)
                species_id = get_species(mon)
                species_text = get_species_name(species_id)
            else:
                nick = ""
                species_text = ""

            self.box_table.setItem(slot, 0, QTableWidgetItem(str(slot + 1)))
            self.box_table.setItem(slot, 1, QTableWidgetItem(nick))
            self.box_table.setItem(slot, 2, QTableWidgetItem(species_text))
            _it2 = self.box_table.item(slot, 1)
            _f2 = _it2.font(); _f2.setBold(True); _f2.setPointSize(10); _it2.setFont(_f2)
            self.box_table.item(slot, 1).setToolTip(nick)
            self.box_table.item(slot, 2).setToolTip(species_text)

        self._filter_box(self.box_search.text())

    def _filter_box(self, text):
        text = text.strip().lower()
        if not self.save:
            return
        box = self.box_combo.currentIndex()
        for slot in range(BOX_SLOTS):
            if not text:
                self.box_table.setRowHidden(slot, False)
                continue
            mon = self.save.get_box_mon(box, slot)
            if not mon['pid']:
                self.box_table.setRowHidden(slot, True)
                continue
            nick = self.codec.decode(mon['nick'], PROFILE.nickname_len).lower()
            species = get_species_name(get_species(mon)).lower()
            pid = f"{mon['pid']:08x}"
            match = text in nick or text in species or text in pid
            self.box_table.setRowHidden(slot, not match)

    def refresh_bag(self):
        if not self.save:
            return
        idx = self.pocket_combo.currentIndex()
        _, off, cnt = BAG_POCKETS[idx]
        only_nonempty = self.bag_nonempty.isChecked()

        rows = []
        for slot in range(cnt):
            item, qty = self.save.get_bag(off, slot)
            if only_nonempty and not item:
                continue
            rows.append((slot, item, qty))

        self.bag_table.setRowCount(len(rows))
        for row, (slot, item, qty) in enumerate(rows):
            self.bag_table.setItem(row, 0, QTableWidgetItem(str(slot + 1)))
            self.bag_table.setItem(row, 1, QTableWidgetItem(get_item_name(item)))
            self.bag_table.setItem(row, 2, QTableWidgetItem(str(qty) if item else ""))
            self.bag_table.item(row, 1).setToolTip(get_item_name(item))

    def _heal_party(self):
        if not self.save:
            return
        if not PROFILE.heal_supported:
            QMessageBox.information(self, "提示",
                                    "这个改版暂未支持一键治疗（队伍结构不同）")
            return
        if self.save.get_party_count() == 0:
            QMessageBox.information(self, "提示", "队伍是空的")
            return
        if QMessageBox.question(self, "确认", "清零状态并回满 HP？") != QMessageBox.Yes:
            return
        self.save.heal_party()
        self.refresh_party()
        QMessageBox.information(self, "完成", "队伍已治疗，记得点主窗口「保存」写回 .sav")

    def _edit_selected_party(self):
        row = self.party.currentRow()
        if row < 0 or row >= self.save.get_party_count() if self.save else True:
            QMessageBox.information(self, "提示", "请先选中一只有效的宝可梦")
            return
        self.edit_party(row, 0)

    def _edit_selected_box(self):
        if not self.save:
            return
        row = self.box_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "提示", "请先选中一只宝可梦")
            return
        box = self.box_combo.currentIndex()
        mon = self.save.get_box_mon(box, row)
        if not mon['pid']:
            QMessageBox.information(self, "提示", "该槽位是空的")
            return
        self.edit_box(row, 0)

    def _clear_box_slot(self, row):
        if not self.save:
            return
        box = self.box_combo.currentIndex()
        off = STORAGE_BOXES + (box * BOX_SLOTS + row) * PROFILE.box_mon_size
        mon = self.save.get_box_mon(box, row)
        if not mon['pid']:
            return
        if QMessageBox.question(self, "确认", "确定清空该槽位的宝可梦？") != QMessageBox.Yes:
            return
        self.save.storage[off:off + PROFILE.box_mon_size] = b'\x00' * PROFILE.box_mon_size
        self.refresh_box()

    def _row_context_menu(self, table, pos, handler):
        row = table.rowAt(pos.y())
        if row < 0:
            return
        menu = QMenu(self)
        act_edit = menu.addAction("✏️ 编辑详情")
        act_deposit = None
        act_clear = None
        if table is self.party:
            act_deposit = menu.addAction("📦 放进箱子…")
        if table is self.box_table:
            act_clear = menu.addAction("🗑 清空该槽")
        action = menu.exec_(table.viewport().mapToGlobal(pos))
        if action == act_edit:
            handler(row, 0)
        elif act_deposit is not None and action == act_deposit:
            self.party.selectRow(row)
            self._deposit_selected_party()
        elif act_clear is not None and action == act_clear:
            self._clear_box_slot(row)

    def edit_party(self, row, col):
        if not self.save or row >= self.save.get_party_count():
            return
        self.party.selectRow(row)
        self._on_party_selected()

    def edit_box(self, row, col):
        if not self.save:
            return
        box = self.box_combo.currentIndex()
        mon = self.save.get_box_mon(box, row)
        if not mon['pid']:
            return
        self.box_table.selectRow(row)
        self._on_box_selected()

    def edit_bag(self, row, col):
        if not self.save:
            return
        idx = self.pocket_combo.currentIndex()
        _, off, cnt = BAG_POCKETS[idx]

        # 从第一列反查真实槽位号（显示的是 slot+1）
        slot_item = self.bag_table.item(row, 0)
        if not slot_item:
            return
        try:
            real_slot = int(slot_item.text()) - 1
        except ValueError:
            return

        item, qty = self.save.get_bag(off, real_slot)

        if col == 1:  # 物品列
            picker = ItemPicker(item, self)
            if picker.exec_() == QDialog.Accepted and picker.selected_item != item:
                new_item = picker.selected_item
                new_qty = qty if qty else (1 if new_item else 0)
                self.save.set_bag(off, real_slot, new_item, new_qty)
                self.refresh_bag()
        elif col == 2:  # 数量列
            if not item:
                return
            v, ok = QInputDialog.getInt(
                self, "编辑数量",
                f"{get_item_name(item)} 数量:", qty, 0, 999)
            if ok:
                self.save.set_bag(off, real_slot, item, v)
                self.refresh_bag()

    def _show_export_dialog(self, text, title):
        dlg = QDialog(self)
        dlg.setWindowTitle(f"导出 Showdown - {title}")
        dlg.resize(640, 560)
        layout = QVBoxLayout(dlg)

        te = QTextEdit()
        te.setPlainText(text)
        te.setFont(QFont("Consolas", 10))
        te.setReadOnly(True)
        layout.addWidget(te)

        btns = QHBoxLayout()
        btns.addStretch()

        copy_btn = QPushButton("📋 复制到剪贴板")
        copy_btn.clicked.connect(
            lambda: QApplication.clipboard().setText(text))
        btns.addWidget(copy_btn)

        save_btn = QPushButton("💾 保存为 .txt")

        def _save_txt():
            path, _ = QFileDialog.getSaveFileName(
                dlg, "保存 Showdown 文本", f"{title}.txt", "Text (*.txt)")
            if path:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
                QMessageBox.information(dlg, "完成", f"已保存到 {path}")

        save_btn.clicked.connect(_save_txt)
        btns.addWidget(save_btn)

        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(dlg.accept)
        btns.addWidget(close_btn)

        layout.addLayout(btns)
        dlg.exec_()

    def _export_all_showdown(self):
        if not self.save:
            return

        blocks = []

        # 队伍
        party_count = self.save.get_party_count()
        for i in range(party_count):
            mon, level = self.save.get_party_mon(i)
            if not mon['pid']:
                continue
            blocks.append(format_mon_showdown(mon, level))

        # 14 个箱子
        for box in range(BOX_COUNT):
            for slot in range(BOX_SLOTS):
                mon = self.save.get_box_mon(box, slot)
                if not mon['pid']:
                    continue
                exp = u32(mon['subs'][0], 0x04) & 0x1FFFFF
                species_id = u16(mon['subs'][0], 0x00) & 0x7FF
                level = _calc_level_from_exp(species_id, exp)
                blocks.append(format_mon_showdown(mon, level))

        if not blocks:
            QMessageBox.information(self, "提示", "没有可导出的宝可梦")
            return

        text = "\n\n".join(blocks)
        self._show_export_dialog(text, f"全部宝可梦（{len(blocks)} 只）")


if __name__=="__main__":
    _save_arg = None
    for _a in sys.argv[1:]:
        if _a.lower().endswith(".sav") and os.path.isfile(_a):
            _save_arg = _a
            break

    cleanup_legacy_task()

    app = QApplication(sys.argv)
    apply_theme(app, dark=False)  # 改成 True 就是深色主题
    w = SaveEditor()
    w.show()
    if _save_arg:
        QTimer.singleShot(0, lambda: w.open_path(_save_arg))
    sys.exit(app.exec_())


