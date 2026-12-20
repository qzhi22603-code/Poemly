# -*- coding: utf-8 -*-
# =====================================================================
# 【本文件在管线中的作用】
#   poemly 本地格律引擎：确定性平仄/韵脚校验器（v2.3 教育版的数据底座）。
#   从 gen_v22.py 的骨架自检器抽成独立模块——诗阁 D3 的"模型自评平仄"
#   升级为本引擎逐字校验（概率行为→确定性判定）。
#   三大能力：
#     ① 平仄判定：平水韵字表（上平/下平=平，上声/去声/入声=仄）
#        + 多音字 TONE_OVERRIDE 补丁表（依词中实际读音）
#     ② 词牌谱库：gen_v22 的 8 牌全谱（句式/平仄谱/韵脚位/换韵规则）
#     ③ 校验输出：逐字平仄标注 + 失律/出韵定位 + 可读性报告
#   独立使用：python meter_engine.py "银汉无声玉露凉，一庭桂影湿苍茫……"
#   服务使用：from meter_engine import check_shi, check_ci, meter_report
# 【执行前提】知识库 平水韵字表.txt、词林正韵字表.txt；pip install opencc-python-reimplemented
# =====================================================================
"""poemly 本地格律引擎：确定性平仄与韵脚校验。"""
import os, re, sys, json
from opencc import OpenCC

# ---------------- 韵制开关：True=中华新韵（普通话声韵，默认） / False=平水韵·词林正韵（古韵） ----------------
USE_XINYUN = True
_XY = None
def _xinyun():
    global _XY
    if _XY is None:
        p = os.path.join(KB, "中华新韵字表.json")
        _XY = json.load(open(p, encoding="utf-8"))
    return _XY

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass  # pythonw 无控制台，stdout 为 None——跳过即可
KB = r"C:\Users\38107\Desktop\ai\知识库"
cc = OpenCC("t2s")

# ---------------- 韵表加载 ----------------
char2rhyme = {}
for line in open(os.path.join(KB, "平水韵字表.txt"), encoding="utf-8"):
    m = re.match(r"平水韵·(上平|下平|上声|去声|入声)声?([一二三四五六七八九十]+)(.)（韵部收字", line)
    if not m:
        continue
    name = f"{m.group(1)}{m.group(2)}{m.group(3)}"
    chars = re.split(r"【词】|【詞】", re.sub(r"（[^（）]*）", "", line.split("：", 1)[1]))[0]
    for c in chars:
        if "\u4e00" <= c <= "\u9fff":
            char2rhyme.setdefault(cc.convert(c), set()).add(name)

CIYUN = {}
for line in open(os.path.join(KB, "词林正韵字表.txt"), encoding="utf-8"):
    m = re.match(r"词林正韵·第([一二三四五六七八九十]+)部(平聲|仄聲|去聲|入聲)", line)
    if not m:
        continue
    part = m.group(1)
    kind = "平" if "平聲" in line[:20] else "仄"
    seg = re.split(r"韵字：", line)
    if len(seg) < 2:
        continue
    for c in re.sub(r"（[^（）]*）", "", seg[1]):
        if "\u4e00" <= c <= "\u9fff":
            CIYUN.setdefault(part, {"平": set(), "仄": set()})[kind].add(cc.convert(c))

# 多音字/字表漏收补丁（gen_v22 实战验证过的读音）
TONE_OVERRIDE = {
    "雁": "仄", "蕊": "仄", "杆": "平", "咽": "仄", "诉": "仄", "共": "仄",
    "思": "仄", "怨": "仄", "纵": "仄", "梦": "仄", "卷": "仄", "望": "仄",
    "醒": "仄", "与": "仄", "旆": "仄", "棹": "仄", "堤": "平", "底": "仄",
    "绪": "仄", "睡": "仄", "听": "仄", "看": "平", "过": "仄",
    # 多韵部误收字：诗词中读音固定（不=bù 入声五物；折=zhé 入声九屑）
    "不": "仄", "折": "仄",
}

# 两读字豁免表：平仄两用字（看/听/思/更…）在谱位比对时视为合规，
# 只照常标注不判"应X实Y"——gen_fix v1 实测 override 单值化会把正确
# 作品锁死在失律误报里，模型怎么修都过不了检。
TONE_FLEX = {"看", "听", "更", "凭", "了", "他", "思", "望", "醒",
             "过", "纵", "共", "兴", "令", "教"}

def tone(ch):
    """单字平仄：'平'/'仄'/None（韵表未收）。新韵=普通话声韵（阴平阳平为平，上去为仄）。"""
    if USE_XINYUN:
        e = _xinyun().get(ch)
        return e["tone"] if e else None
    if ch in TONE_OVERRIDE:
        return TONE_OVERRIDE[ch]
    rs = char2rhyme.get(ch)
    if not rs:
        return None
    return "平" if any(r.startswith(("上平", "下平")) for r in rs) else "仄"

def ci_rhyme_part(ch, kind="平"):
    """查字所属词林正韵部号集合（kind='平'/'仄'）。"""
    s = CIYUN.get(kind, {}).get(kind) if False else None
    return None

def same_ci_part(parts):
    """多韵脚字是否同属某韵部（取各字所有可能部号的交集）。新韵=中华新韵十四部。"""
    if USE_XINYUN:
        xy = _xinyun()
        sets = []
        for ch, kind in parts:
            e = xy.get(ch)
            sets.append({e["part"]} if e else None)
        if not sets or any(s is None for s in sets):
            return None
        inter = set.intersection(*sets)
        return sorted(inter)[0] if inter else None
    sets = []
    for ch, kind in parts:
        cand = []
        for part, table in CIYUN.items():
            if ch in table.get(kind, set()):
                cand.append(part)
        sets.append(set(cand) or None)
    if not sets or any(s is None for s in sets):
        return None
    inter = set.intersection(*sets)
    return sorted(inter)[0] if inter else None

# ---------------- 词牌谱库（与 gen_v22 完全一致） ----------------
CI_PU = {
    "十六字令": {"pattern": ["平", "仄仄平平仄仄平", "平平仄", "平平仄仄平"],
                 "rhyme_lines": [0, 1, 3], "kind": "平", "len": 16, "read": ["1", "7", "3", "5"]},
    "忆江南":   {"pattern": ["平中仄", "中仄仄平平", "中仄中平平仄仄", "中平中仄仄平平", "中仄仄平平"],
                 "rhyme_lines": [1, 3, 4], "kind": "平", "len": 27, "read": ["3", "5", "7", "7", "5"]},
    "如梦令":   {"pattern": ["中仄中平平仄", "中仄中平平仄", "中仄仄平平", "中仄中平平仄", "平仄", "平仄", "中仄中平平仄"],
                 "rhyme_lines": [0, 1, 3, 4, 5, 6], "kind": "仄", "len": 33, "read": ["6", "6", "5", "6", "2", "2", "6"], "repeat": (4, 5)},
    "浣溪沙":   {"pattern": ["中仄中平中仄平", "中平中仄仄平平", "中平中仄仄平平", "中仄中平平仄仄", "中平中仄仄平平", "中平中仄仄平平"],
                 "rhyme_lines": [0, 1, 2, 4, 5], "kind": "平", "len": 42, "read": ["7", "7", "7", "7", "7", "7"], "shang": 3},
    "卜算子":   {"pattern": ["中仄仄平平", "中仄平平仄", "中仄平平仄仄平", "中仄平平仄",
                             "中仄仄平平", "中仄平平仄", "中仄平平仄仄平", "中仄平平仄"],
                 "rhyme_lines": [1, 3, 5, 7], "kind": "仄", "len": 44, "read": ["5", "5", "7", "5", "5", "5", "7", "5"], "shang": 4},
    "菩萨蛮":   {"pattern": ["中平中仄平平仄", "中平中仄平平仄", "中仄仄平平", "中平中仄平",
                             "中平平仄仄", "中仄中平仄", "中仄仄平平", "中平中仄平"],
                 "rhyme_lines": [0, 1, 2, 3, 4, 5, 6, 7], "kind": "换", "len": 44, "read": ["7", "7", "5", "5", "5", "5", "5", "5"], "shang": 2, "switch": [(0, 1, "仄"), (2, 3, "平"), (4, 5, "仄"), (6, 7, "平")]},
    "清平乐":   {"pattern": ["中平中仄", "中仄平平仄", "中仄中平平仄仄", "中仄中平中仄",
                             "中平中仄平平", "中平中仄平平", "中仄中平中仄", "中平中仄平平"],
                 "rhyme_lines": [0, 1, 2, 3, 4, 5, 7], "kind": "换", "len": 46, "read": ["4", "5", "7", "6", "6", "6", "6", "6"], "shang": 4, "switch": [(0, 3, "仄"), (4, 7, "平")]},
    "采桑子":   {"pattern": ["中平中仄平平仄", "中仄平平", "中仄平平", "中仄平平中仄平",
                             "中平中仄平平仄", "中仄平平", "中仄平平", "中仄平平中仄平"],
                 "rhyme_lines": [1, 2, 3, 5, 6, 7], "kind": "平", "len": 44, "read": ["7", "4", "4", "7", "7", "4", "4", "7"], "shang": 4},
    # ---- v2.3 扩容：12 个新牌（谱式依《钦定词谱》通行格一） ----
    "点绛唇":   {"pattern": ["中仄平平", "中平中仄平平仄", "中平平仄", "中仄平平仄",
                             "中仄仄平平", "中仄平平仄", "中平平仄", "中仄平平仄"],
                 "rhyme_lines": [1, 3, 5, 7], "kind": "仄", "len": 41, "read": ["4", "7", "4", "5", "5", "5", "4", "5"], "shang": 4},
    "临江仙":   {"pattern": ["中仄中平平仄仄", "中平中仄平平", "中平中仄仄平平", "中平平仄仄", "中仄仄平平",
                             "中仄中平平仄仄", "中平中仄平平", "中平中仄仄平平", "中平平仄仄", "中仄仄平平"],
                 "rhyme_lines": [1, 2, 4, 6, 7, 9], "kind": "平", "len": 60, "read": ["7", "6", "7", "5", "5", "7", "6", "7", "5", "5"], "shang": 5},
    "蝶恋花":   {"pattern": ["中仄中平平仄仄", "中仄平平", "中仄平平仄", "中仄中平平仄仄", "中仄中平平仄仄",
                             "中仄中平平仄仄", "中仄平平", "中仄平平仄", "中仄中平平仄仄", "中仄中平平仄仄"],
                 "rhyme_lines": [0, 2, 3, 4, 5, 7, 8, 9], "kind": "仄", "len": 60, "read": ["7", "4", "5", "7", "7", "7", "4", "5", "7", "7"], "shang": 5},
    "渔家傲":   {"pattern": ["中仄中平平仄仄", "中仄中平平仄仄", "中仄中平平仄仄", "中仄仄", "中仄中平平仄仄",
                             "中仄中平平仄仄", "中仄中平平仄仄", "中仄中平平仄仄", "中仄仄", "中仄中平平仄仄"],
                 "rhyme_lines": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], "kind": "仄", "len": 62, "read": ["7", "7", "7", "3", "7", "7", "7", "7", "3", "7"], "shang": 5},
    "鹧鸪天":   {"pattern": ["中仄平平中仄平", "中平中仄仄平平", "中平中仄平平仄", "中仄平平中仄平",
                             "平仄仄", "仄平平", "中平中仄仄平平", "中平中仄平平仄", "中仄平平中仄平"],
                 "rhyme_lines": [0, 1, 3, 6, 8], "kind": "平", "len": 55, "read": ["7", "7", "7", "7", "3", "3", "7", "7", "7"], "shang": 4},
    "玉楼春":   {"pattern": ["中平中仄平平仄", "中仄中平平仄仄", "中平中仄仄平平", "中仄中平平仄仄",
                             "中平中仄平平仄", "中仄中平平仄仄", "中平中仄仄平平", "中仄中平平仄仄"],
                 "rhyme_lines": [0, 1, 3, 4, 5, 7], "kind": "仄", "len": 56, "read": ["7", "7", "7", "7", "7", "7", "7", "7"], "shang": 4},
    "阮郎归":   {"pattern": ["中平平仄仄平平", "中平中仄平", "中平平仄仄平平", "中平中仄平",
                             "平中仄", "仄平平", "中平中仄平", "中平平仄仄平平", "中平中仄平"],
                 "rhyme_lines": [0, 1, 2, 3, 5, 6, 7, 8], "kind": "平", "len": 47, "read": ["7", "5", "7", "5", "3", "3", "5", "7", "5"], "shang": 4},
    "生查子":   {"pattern": ["中仄仄平平", "中仄平平仄", "中仄仄平平", "中仄平平仄",
                             "中仄仄平平", "中仄平平仄", "中仄仄平平", "中仄平平仄"],
                 "rhyme_lines": [1, 3, 5, 7], "kind": "仄", "len": 40, "read": ["5", "5", "5", "5", "5", "5", "5", "5"], "shang": 4},
    "乌夜啼":   {"pattern": ["中平中仄平平", "仄平平", "中仄中平中仄仄平平", "中仄中平平仄仄", "中平中仄平平",
                             "中仄中平中仄", "中平中仄平平", "中仄中平平仄仄", "中仄仄平平"],
                 "rhyme_lines": [0, 1, 2, 4, 6, 8], "kind": "平", "len": 48, "read": ["6", "3", "9", "7", "6", "6", "6", "7", "5"], "shang": 3},
    "长相思":   {"pattern": ["平中平", "仄中平", "中仄平平中仄平", "中平中仄平",
                             "平中平", "仄中平", "中仄平平中仄平", "中平中仄平"],
                 "rhyme_lines": [0, 1, 2, 3, 4, 5, 6, 7], "kind": "平", "len": 36, "read": ["3", "3", "7", "5", "3", "3", "7", "5"], "shang": 4},
    "望江南":   {"pattern": ["平中仄", "中仄仄平平", "中仄中平平仄仄", "中平中仄仄平平", "中仄仄平平"],
                 "rhyme_lines": [1, 3, 4], "kind": "平", "len": 27, "read": ["3", "5", "7", "7", "5"]},
    "捣练子":   {"pattern": ["平仄仄", "仄平平", "中仄平平中仄平", "中仄中平平仄仄", "中仄平平中仄平"],
                 "rhyme_lines": [1, 2, 4], "kind": "平", "len": 27, "read": ["3", "3", "7", "7", "7"]},
}
CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
          "十一": 11, "十二": 12, "十三": 13, "十四": 14, "十五": 15, "十六": 16, "十七": 17, "十八": 18, "十九": 19}

def split_units(text):
    """按标点断句（兼容中英文标点与换行）。"""
    return [u for u in re.split(r"[，。？！;；\n]", text) if u.strip()]

def hanzi(s):
    return re.sub(r"[^\u4e00-\u9fff]", "", s)

# ---------------- 诗校验 ----------------
def check_shi(text):
    """近体诗校验。返回 dict：ok / problems / marks（逐句平仄串）/ feet。"""
    text = re.sub(r"《[^》]*》", "", text)
    units = split_units(text)
    n = len(units)
    if n not in (4, 8):
        return {"ok": False, "kind": "诗", "problems": [f"句数{n}≠4(绝)/8(律)"], "marks": [], "feet": []}
    lens = [len(hanzi(u)) for u in units]
    if len(set(lens)) != 1 or lens[0] not in (5, 7):
        return {"ok": False, "kind": "诗", "problems": [f"句长{lens}不齐或非五七言"], "marks": [], "feet": []}
    problems, marks, feet = [], [], []
    for i, u in enumerate(units):
        chars = hanzi(u)
        mark = []
        for ch in chars:
            t = tone(ch)
            mark.append({"平": "○", "仄": "●", None: "□"}[t])
        marks.append("".join(mark))
        # 韵脚：近体诗偶数句必押；首句入韵式（首句平收）也入韵
        if i % 2 == 1 or (i == 0 and tone(chars[-1]) == "平"):
            feet.append(chars[-1])
    # 韵脚同部（新韵=中华新韵十四部；古韵=平水韵）
    if USE_XINYUN:
        xy = _xinyun()
        feet_sets = []
        for f in feet:
            e = xy.get(f)
            feet_sets.append({e["part"]} if e else None)
        if any(s is None for s in feet_sets):
            problems.append(f"韵脚{feet}有字不在新韵字表")
        else:
            inter = set.intersection(*feet_sets)
            if not inter:
                problems.append(f"韵脚{feet}不同部（中华新韵）")
    else:
        feet_sets = []
        for f in feet:
            rs = char2rhyme.get(f)
            feet_sets.append(set(rs) if rs else None)
        if any(s is None for s in feet_sets):
            problems.append(f"韵脚{feet}有字不在平水韵表")
        else:
            inter = set.intersection(*feet_sets)
            if not inter:
                problems.append(f"韵脚{feet}不同部（平水韵）")
    # 律诗联内平仄相对（二四六位；五言无第六字，越界位跳过）
    if n == 8:
        for li in range(3):
            a, b = marks[li * 2], marks[li * 2 + 1]
            for pos in (1, 3, 5):
                if pos >= len(a) or pos >= len(b):
                    continue
                if a[pos] != "□" and b[pos] != "□" and a[pos] == b[pos]:
                    problems.append(f"第{li + 1}联第{pos + 1}字平仄未对（{a}/{b}）")
                    break
        # 粘：邻联出句第二字与上联对句第二字平仄相同（失粘检查）
        for li in range(1, 4):
            prev_dui, cur_chu = marks[li * 2 - 1], marks[li * 2]
            if prev_dui[1] != "□" and cur_chu[1] != "□" and prev_dui[1] != cur_chu[1]:
                problems.append(f"第{li + 1}联失粘（第2字应{'平' if prev_dui[1] == '○' else '仄'}粘上联）")
    return {"ok": not problems, "kind": "诗", "problems": problems, "marks": marks, "feet": feet}

# ---------------- 逐联评语（教育版：检查器→讲解器） ----------------
ROLE_JUE = ["起句", "承句", "转句", "结句"]
ROLE_LV = ["首联", "颔联", "颈联", "尾联"]

def line_comment(unit, role, marks_line=""):
    """单句/单联评语：结合平仄标注与意象生成一句话讲评。"""
    chars = hanzi(unit)
    imgs = [w for w in sorted(IMAGERY_KEYS, key=len, reverse=True) if w in unit]
    ping = sum(1 for c in marks_line if c == "○")
    ze = sum(1 for c in marks_line if c == "●")
    base = f"此{role}「{unit}」平仄{'平声稍多、音调舒展' if ping > ze else '仄声见功、顿挫有力'}"
    if imgs:
        return base + f"；{imgs[0]}为眼，意象着落在{('句首' if unit.find(imgs[0]) < len(unit) // 2 else '句尾')}，情景相生。"
    return base + "；不假雕饰，语淡而味长。"

def annotate_poem(text):
    """教育版：给整首诗逐句标注平仄+评语。返回可读文本。"""
    r = check_shi(text)
    units = split_units(text)
    out = []
    roles = ROLE_JUE if len(units) == 4 else ROLE_LV
    for i, (u, mk) in enumerate(zip(units, r["marks"])):
        role = roles[i] if i < len(roles) else f"第{i + 1}句"
        if len(units) == 8:  # 律诗按联讲
            if i % 2 == 0:
                pair = units[i] + "，" + units[i + 1] + "。"
                out.append(f"【{roles[i]}】{pair}  平仄：{mk} / {r['marks'][i + 1] if i + 1 < len(r['marks']) else ''}")
                out.append("  " + line_comment(pair, roles[i], mk))
        else:
            out.append(f"【{role}】{u}  平仄：{mk}")
            out.append("  " + line_comment(u, role, mk))
    out.append("韵脚：" + "、".join(r["feet"]) if r["feet"] else "")
    out.append("总评：格律无误 ✓" if r["ok"] else "总评：存在失律 ——\n  · " + "\n  · ".join(r["problems"]))
    return "\n".join(s for s in out if s), r

# 意象词表（从 imagery.py 惰性导入，教育评语用）
try:
    from imagery import IMAGERY as _IM
    IMAGERY_KEYS = list(_IM.keys())
except Exception:
    IMAGERY_KEYS = []

# ---------------- 词校验 ----------------
def check_ci(text, tune=None):
    """词校验：tune 缺省时从《牌名·题》标题推断。返回同 check_shi 结构 + tune。"""
    m = re.search(r"《\s*([一二三四五六七八九十]{1,2}[\u4e00-\u9fff]{1,4}|[平仄中]{0,10}[\u4e00-\u9fff]{1,6})\s*[·•・]", text)
    title_m = re.search(r"《(.+?)》", text)
    if tune is None and title_m:
        head = title_m.group(1).split("·")[0]
        if head in CI_PU:
            tune = head
    if tune is None:
        return {"ok": False, "kind": "词", "tune": None, "problems": ["未识别词牌名"], "marks": [], "feet": []}
    pu = CI_PU[tune]
    body = re.sub(r"《.+?》", "", text)
    lines = split_units(body)
    # 如梦令叠句行："叠字，叠字，尾句。" 拆回三句
    if "repeat" in pu and len(lines) == 5:
        seg = [u.strip() for u in re.split(r"[，。]", lines[pu["repeat"][0]]) if u.strip()]
        lines = lines[:pu["repeat"][0]] + seg + lines[pu["repeat"][0] + 1:]
    problems = []
    if len(lines) != len(pu["pattern"]):
        return {"ok": False, "kind": "词", "tune": tune,
                "problems": [f"句数{len(lines)}≠谱{len(pu['pattern'])}（{('、'.join(pu['read']))}）"],
                "marks": [], "feet": []}
    marks, feet = [], []
    for i, (u, pat) in enumerate(zip(lines, pu["pattern"])):
        chars = hanzi(u)
        if len(chars) != len(pat):
            problems.append(f"句{i + 1}『{u}』{len(chars)}字≠谱{len(pat)}字")
            marks.append("")
            continue
        mark = []
        for j, (ch, p) in enumerate(zip(chars, pat)):
            t = tone(ch)
            mark.append({"平": "○", "仄": "●", None: "□"}[t])
            if p == "中" or ch in TONE_FLEX:
                continue
            if t is None:
                problems.append(f"句{i + 1}第{j + 1}字「{ch}」韵表未收")
            elif t != p:
                problems.append(f"句{i + 1}第{j + 1}字「{ch}」应{('平' if p == '平' else '仄')}实{('平' if t == '平' else '仄')}")
        marks.append("".join(mark))
    # 韵脚校验
    kind = pu["kind"]
    if kind in ("平", "仄"):
        parts = [(hanzi(lines[i])[-1], kind) for i in pu["rhyme_lines"]]
        feet = [p[0] for p in parts]
        part = same_ci_part(parts)
        _sysname = "中华新韵" if USE_XINYUN else "词林正韵"
        if part is None:
            problems.append(f"韵脚{feet}不同属{_sysname}同部（{kind}声）")
    else:  # 换韵：逐段查
        for a, b, kk in pu.get("switch", []):
            seg_parts = [(hanzi(lines[i])[-1], kk) for i in range(a, b + 1) if i in pu["rhyme_lines"]]
            seg_feet = [p[0] for p in seg_parts]
            feet.extend(seg_feet)
            part = same_ci_part(seg_parts)
            if part is None:
                _sysname = "中华新韵" if USE_XINYUN else "词林正韵"
                problems.append(f"句{a + 1}-{b + 1}韵脚{seg_feet}不同部（{_sysname}，{kk}声）")
    return {"ok": not problems, "kind": "词", "tune": tune, "problems": problems,
            "marks": marks, "feet": feet}

def meter_report(text, kind=None):
    """生成可读报告（诗阁/教育版直接展示）。kind='诗'/'词'/None(自动)。"""
    if kind is None:
        kind = "词" if ("词：" in text or "《如梦令》" in text or re.search(r"《.+?·.+?》", text)) else "诗"
    r = check_ci(text) if kind == "词" else check_shi(text)
    lines = []
    # 词的体裁展示以引擎实际识别为准（check_ci 会回填 tune）
    if kind == "词" and not r.get("tune") and r.get("problems") == ["未识别词牌名"]:
        lines.append("体裁：词（未识别词牌）")
    else:
        lines.append(f"体裁：{r['kind']}" + (f"《{r['tune']}》" if r.get("tune") else ""))
    units = split_units(re.sub(r"《.+?》", "", text))
    for u, mk in zip(units, r["marks"]):
        if mk:
            lines.append(f"{u}  {mk}")
    if r["feet"]:
        lines.append("韵脚：" + "、".join(r["feet"]))
    if r["ok"]:
        lines.append("结论：格律无误 ✓")
    else:
        lines.append("结论：存在失律 ——")
        for p in r["problems"]:
            lines.append("  · " + p)
    return "\n".join(lines), r

if __name__ == "__main__":
    # 自检一：v2.2 验收实测的七绝（应为平仄无误样本）
    demo_shi = "银汉无声玉露凉，一庭桂影湿苍茫。砧声渐急秋风起，吹皱离愁天一方。"
    report, r = meter_report(demo_shi, "诗")
    print("== 诗校验演示 ==")
    print(report)
    print()
    # 自检二：v2.2 实测如梦令（含叠句）
    demo_ci = "《如梦令·雪夜访梅》\n踏雪小园清晓，折得寒香多少。插向胆瓶中，伴我一帘烟雾。知妙，知妙，春信暗随风透。"
    report, r = meter_report(demo_ci, "词")
    print("== 词校验演示 ==")
    print(report)
