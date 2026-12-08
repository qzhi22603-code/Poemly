# -*- coding: utf-8 -*-
# =====================================================================
# 【本文件在管线中的作用】
#   v2.3 数据合成器：v2.2 全量保留（防遗忘铁律）+ 五路增量合成
#   poemly_sft_v23.json，供 v2.3 云训（词牌扩容 + 出韵修正 + 文笔提升
#   三线合并训练）。
#   ① 词牌扩容：12 个新牌 × 2 首手写骨架词（check_ci 自检违谱即停）
#      → 创作 A 池 120 + 无题 B 池 8 + 新牌规格问答 60
#   ② 出韵修正：poemly_fix_v2.json 5 对（失律原作+修正版配对）
#   ③ 教育数据：poemly_edu_v1.json 145 条直接入池
#   ④ 金标准扩产：originals_v15.json 的 71 首新诗 × 自由措辞指令外衣
#      （A 池 355 + 无题 B 池 40；v14 老 35 首已有同款外衣，不再重复）
#   ⑤ 炼字对比：lianzi_pilot.json 42 对（教"什么是好"）
# 【执行前提】RAG/meter_engine.py（含渔家傲三字句谱修正）；训练数据/
#   originals_v15.json、lianzi_pilot.json、poemly_sft_v22.json、
#   poemly_fix_v2.json、poemly_edu_v1.json；同目录 imagery.py
#   运行：python gen_v23.py
# =====================================================================
"""v2.3：词牌扩容 + 出韵修正 + 教育数据 + 金标准扩产 + 炼字对比，五线合一。"""
import json, os, random, sys

sys.path.insert(0, r"C:\Users\38107\Desktop\ai\RAG")
sys.stdout.reconfigure(encoding="utf-8")
from meter_engine import check_ci, CI_PU

from imagery import (LIYI_PLAIN, EMO_BY_KEY, EMO_DEFAULT, ROLE_JUE, ROLE_LV,
                     ADJ, LINE_PATTERNS, IMAGERY)

random.seed(23)
TD = r"C:\Users\38107\Desktop\ai\训练数据"

# ---------------- 24 首手写骨架词（12 个 v2.3 新牌 × 2，原创合律） ----------------
# 自检：check_ci 逐字对谱，违谱直接报错退出，先修骨架再生成
SKELETONS23 = [
    {"tune": "点绛唇", "part": "第四部", "kw": "秋暮", "lines": ["叶坠寒塘", "西风摇落江天暮", "苍烟垂野", "雁字书孤楚",
                                                       "独倚小红楼", "望断归鸿处", "寒烟笼月", "寂寂谁同语"]},
    {"tune": "点绛唇", "part": "第四部", "kw": "春夜", "lines": ["烛冷帘垂", "东风不管春归去", "香凝罗幕", "独对梨花雨",
                                                       "心事上眉弯", "愁绪如丝缕", "更阑人静", "梦断江南浦"]},
    {"tune": "临江仙", "part": "第十一部", "kw": "夜泊", "lines": ["夜泊枫桥闻雁过", "渔灯隔岸青青", "橹声摇碎一江星",
                                                     "客怀谁与共", "乡梦逐流萤", "遥想故园篱下菊", "犹怜小院苔生",
                                                     "此身纵在未归程", "待谁传尺素", "双鲤寄深情"]},
    {"tune": "临江仙", "part": "第十一部", "kw": "送春", "lines": ["门掩残红莺去尽", "绿阴初结帘旌", "韶光弹指不须惊",
                                                     "絮飞留不住", "春去太无情", "记得去年今日路", "垂杨深处人行",
                                                     "踏歌犹有旧时声", "而今花似雪", "独自听鸣莺"]},
    {"tune": "蝶恋花", "part": "第四部", "kw": "秋夜怀远", "lines": ["帘外西风吹碧树", "又到黄昏", "落叶堆无数",
                                                     "读罢南华灯一炷", "窗外芭蕉听夜雨", "滴碎乡心千万缕",
                                                     "泪湿青绫", "独赋相思苦", "欲倩南飞传尺素", "寄与天涯同望处"]},
    {"tune": "蝶恋花", "part": "第四部", "kw": "春暮", "lines": ["红雨飞残春又暮", "燕子归迟", "帘额添愁绪",
                                                     "满地落花谁作主", "独倚阑干愁不语", "望断天涯无雁去",
                                                     "锦字初裁", "惆怅凭谁诉", "纵有青鸾传尺素", "奈此江山千万阻"]},
    {"tune": "渔家傲", "part": "第三部", "kw": "塞上", "lines": ["大漠孤城斜日坠", "沙卷黄云迷四际", "夜半貂裘寒彻髓",
                                                     "刁斗厉", "多少征人归未遂", "何日楼台歌管沸", "尊酒论兵人尽醉",
                                                     "梦绕秦关清渭水", "风又起", "雁字不来书不寄"]},
    {"tune": "渔家傲", "part": "第三部", "kw": "秋江晚眺", "lines": ["江上西风秋满地", "枫叶芦花霜信至", "一棹冲开千嶂翠",
                                                     "云影碎", "白鹭成双穿雾起", "欸乃数声惊梦寐", "残照满江天似醉",
                                                     "为问渔翁何所寄", "家万里", "归梦遥随流水逝"]},
    {"tune": "鹧鸪天", "part": "第七部", "kw": "中秋", "lines": ["桂影婆娑月满廊", "清辉如水洗秋光", "人间天上同今夜",
                                                     "把酒虔祈旧友康", "圆复缺", "短还长", "悲欢聚散付思量",
                                                     "但期皓魄当空夜", "遥寄相思一瓣香"]},
    {"tune": "鹧鸪天", "part": "第七部", "kw": "旅夜", "lines": ["驿馆寒灯照独眠", "半窗风雨送流年", "家书未至愁偏早",
                                                     "归梦无凭夜屡迁", "香欲烬", "漏将残", "明朝依旧向他山",
                                                     "几多心事凭谁诉", "付与征鸿寄一笺"]},
    {"tune": "玉楼春", "part": "第十八部", "kw": "春信", "lines": ["东风解冻消冰雪", "柳眼梅须相映发", "溪桥信步觉春生",
                                                     "记得当年伤远别", "春风纵旧情难说", "拾得残红书小叶",
                                                     "重题一揖付流莺", "料得韶光浑未歇"]},
    {"tune": "玉楼春", "part": "第十八部", "kw": "冬夜", "lines": ["拥衾夜听窗前雪", "炭火初红汤乍热", "残编读罢意悠然",
                                                     "且把新诗评旧阕", "檐冰垂箸寒威烈", "烫酒分茶邀朗月",
                                                     "剪灯夜话到天明", "自诩浮生风雅绝"]},
    {"tune": "阮郎归", "part": "第七部", "kw": "归乡", "lines": ["天涯游子赋归田", "霜华两鬓残", "柴门闻犬喜相看",
                                                     "灯前笑语欢", "儿时伴", "各苍颜", "殷勤具晚餐",
                                                     "乡心长逐柳条还", "依依杨柳湾"]},
    {"tune": "阮郎归", "part": "第十一部", "kw": "闺思", "lines": ["碧纱窗外月如钩", "清辉冷画楼", "更深无寐倚香篝",
                                                     "虫声绕砌秋", "人独立", "泪双流", "当年同棹舟",
                                                     "而今人隔一方洲", "此情何处收"]},
    {"tune": "生查子", "part": "第四部", "kw": "别意", "lines": ["一别又经秋", "落叶西风路", "鸿雁杳难期", "望断天涯暮",
                                                     "月下独盘桓", "心事凭谁诉", "酒薄不成欢", "肠断黄昏雨"]},
    {"tune": "生查子", "part": "第四部", "kw": "村居", "lines": ["溪上小桥斜", "掩映桃千树", "篱畔豆苗肥", "蛱蝶双双舞",
                                                     "深树有鸣莺", "陌上风如许", "茅舍起炊烟", "鸡犬声相语"]},
    {"tune": "乌夜啼", "part": "第十一部", "kw": "边秋", "lines": ["角声吹彻边城", "月华明", "万里关山飞不到归程",
                                                     "剑靖胡尘心未老", "貂裘半掩云横", "壮志蹉跎未竟",
                                                     "何年赋得归耕", "帐外朔风鸣铁马", "清泪湿霜缨"]},
    {"tune": "乌夜啼", "part": "第七部", "kw": "春夜", "lines": ["小庭花底春寒", "夜将阑", "燕子归来相与话华年",
                                                     "半卷疏帘香细度", "天涯锦字谁传", "陌上柳绵吹少",
                                                     "归期又误灯前", "纵有千般幽怨在", "付与暮云边"]},
    {"tune": "长相思", "part": "第十二部", "kw": "水程", "lines": ["山悠悠", "水悠悠", "两岸芦花秋满洲", "征帆天际收",
                                                     "魂悠悠", "泪空流", "何日扁舟赋壮游", "归心夜未休"]},
    {"tune": "长相思", "part": "第七部", "kw": "边旅", "lines": ["云影长", "夜正央", "露冷疏桐叶满廊", "貂裘扑面霜",
                                                     "山苍苍", "水茫茫", "古戍烟寒笳咽凉", "离情暗自藏"]},
    {"tune": "望江南", "part": "第八部", "kw": "江南夏", "lines": ["江南岸", "烟水绿迢迢", "十里荷风香不断",
                                                     "小桥飞雨湿轻绡", "人在木兰桡"]},
    {"tune": "望江南", "part": "第八部", "kw": "秋怀", "lines": ["秋声急", "落木满庭皋", "雁字不来书信断",
                                                     "西风一夜满蓬蒿", "归思寄云涛"]},
    {"tune": "捣练子", "part": "第十三部", "kw": "捣衣", "lines": ["秋漏永", "夜方深", "月下谁家捣素心",
                                                     "声到三更霜气冷", "多少离情付苦吟"]},
    {"tune": "捣练子", "part": "第十一部", "kw": "雪霁", "lines": ["灯影乱", "雪初晴", "纸帐梅花梦不成",
                                                     "窗隙透光寒鹊起", "一树横斜浸月明"]},
]

def _check_skeleton(sk):
    """骨架自检：组装全词文本交引擎逐字对谱。"""
    body = "\n".join(sk["lines"])
    r = check_ci("《%s·%s》\n%s" % (sk["tune"], sk["kw"], body), tune=sk["tune"])
    return r

print("---- 骨架自检（12 新牌 × 2）----", flush=True)
all_bad = []
for sk in SKELETONS23:
    r = _check_skeleton(sk)
    if not r["ok"]:
        all_bad.append((sk["tune"] + "·" + sk["kw"], r["problems"]))
for name, pr in all_bad:
    print("违谱:", name, "→", "；".join(pr), flush=True)
print(f"骨架 {len(SKELETONS23)} 首，违谱 {len(all_bad)} 处", flush=True)
if all_bad:
    sys.exit("骨架违谱，先修骨架再跑生成")

# ---------------- 词牌三段式 output 组装（沿用 gen_v22 方案） ----------------
CI_ROLE = ["起句", "承句", "转句", "结句"]

def find_img(line):
    for w, imps in sorted(IMAGERY.items(), key=lambda x: -len(x[0])):
        if w in line:
            return w, random.choice(imps if isinstance(imps, list) else [imps])
    return None, None

NOIMG = ["\"{line}\"——{role}，写景如画，情在言外。",
         "\"{line}\"——句意{adj}，不假雕饰而韵味自出。",
         "\"{line}\"——此句{role}，平平道来，自有深致。"]

def ci_explain(lines, shang):
    out = []
    zones = [(0, shang), (shang, len(lines))] if shang else [(0, len(lines))]
    zone_roles = [["起句", "承句", "转句", "结句"], ["过片", "承句", "转句", "结句"]]
    for zi, (a, b) in enumerate(zones):
        seg = lines[a:b]
        roles = zone_roles[min(zi, 1)]
        for k, u in enumerate(seg):
            role = roles[min(k, 3)] if len(seg) >= 4 else (roles[k] if k < len(roles) else "结句")
            img, imp = find_img(u)
            if img is None:
                out.append(random.choice(NOIMG).format(line=u, role=role, adj=random.choice(ADJ)))
            else:
                out.append(random.choice(LINE_PATTERNS).format(
                    line=u, img=img, imp=imp, imp2=imp, role=role, adj=random.choice(ADJ)))
    return "\n".join(out)

def ci_liyi(kw):
    key = next((k for k in EMO_BY_KEY if k in kw), None)
    pool = EMO_BY_KEY.get(key, EMO_DEFAULT)
    emo = random.choice(pool) if isinstance(pool, list) else pool
    kw2 = {"送": "送别", "思": "思念", "怀": "怀远", "别": "离别", "愁": "愁绪",
           "秋": "秋思", "春": "春怀", "孤": "孤高", "征": "羁旅"}.get(key, kw[:2])
    return random.choice(LIYI_PLAIN).format(kw=kw2, emo=emo)

def layout_two(lis):
    rows = []
    for i in range(0, len(lis), 2):
        if i + 1 < len(lis):
            rows.append(lis[i] + "，" + lis[i + 1] + "。")
        else:
            rows.append(lis[i] + "。")
    return rows

def ci_layout(lines, shang):
    if not shang:
        return "\n".join(layout_two(lines))
    return "\n\n".join("\n".join(layout_two(lines[a:b])) for a, b in [(0, shang), (shang, len(lines))])

def build_ci(sk):
    pu = CI_PU[sk["tune"]]
    body = ci_layout(sk["lines"], pu.get("shang"))
    title = f"{sk['tune']}·{sk['kw']}"
    return (f"立意：{ci_liyi(sk['kw'])}\n\n词：\n《{title}》\n{body}\n\n"
            f"意象解释：\n{ci_explain(sk['lines'], pu.get('shang'))}")

# A 池：有牌有题指令（24 首骨架 × 5 句式）
CI_INSTR = [
    "请以《{kw}》为题，填一阕《{tune}》",
    "填一阕《{tune}》，就写《{kw}》",
    "以《{tune}》的格律填一首《{kw}》",
    "《{kw}》这个主题，用《{tune}》来写",
    "帮我填一阕《{tune}》，题目定为《{kw}》",
]
patch = []
for sk in SKELETONS23:
    out = build_ci(sk)
    for tpl in CI_INSTR:
        patch.append({"instruction": tpl.format(kw=sk["kw"], tune=sk["tune"]), "input": "", "output": out})
# B 池：无题自选牌（8 条，轮转骨架）
B_CI = ["写一阕词吧，词牌你定", "来一阕小令", "填一首词给我看看", "随意填一阕词",
        "想读首词，你填来", "来一阕词，越自然越好", "给我填一阕词", "填一阕词，牌自选"]
rot = SKELETONS23[:]
random.shuffle(rot)
for i, tpl in enumerate(B_CI):
    sk = rot[i % len(rot)]
    patch.append({"instruction": tpl, "input": "", "output": build_ci(sk)})
print("① 词牌创作池:", len(patch), flush=True)

# 词牌知识问答池：12 个新牌 × 5 条（按唯一牌名遍历，避免同牌重复出题）
ci_qa = []
for tune in dict.fromkeys(sk["tune"] for sk in SKELETONS23):
    pu = CI_PU[tune]
    n = pu["len"]
    rd = "、".join(pu["read"])
    if "shang" in pu:
        shang = pu["shang"]; xia = len(pu["read"]) - shang
        structure = (f"《{tune}》双调，共{n}字，上下两片：上片{shang}句（{('、'.join(pu['read'][:shang]))}），"
                     f"下片{xia}句（{('、'.join(pu['read'][shang:]))}）。填此调时上下片句式对称，不可增减字。")
    else:
        structure = f"《{tune}》单调小令，共{n}字，{len(pu['read'])}句，句读为{rd}。填此调时字句不可增减。"
    for qi in [f"《{tune}》一共多少字？分几片？", f"《{tune}》的句读是怎样的？", f"我想填《{tune}》，先讲讲它的规格。"]:
        ci_qa.append({"instruction": qi, "input": "", "output": structure})
    if pu["kind"] == "换":
        sw = pu.get("switch", [])
        desc = "；".join(f"第{a + 1}至{b + 1}句押{kk}声韵" for a, b, kk in sw)
        ao = f"填词依《词林正韵》。《{tune}》{desc}，逐片换韵、平仄递转，不可一韵到底。"
    else:
        ao = f"填词依《词林正韵》。《{tune}》押{'平' if pu['kind'] == '平' else '仄'}声韵，一韵到底，不可中途换韵。"
    for qi2 in [f"填《{tune}》用什么韵书？怎么押韵？", f"《{tune}》的用韵规则是什么？"]:
        ci_qa.append({"instruction": qi2, "input": "", "output": ao})
patch.extend(ci_qa)
print("   新牌规格问答:", len(ci_qa), flush=True)

# ---------------- ② 出韵修正池 ----------------
fix = json.load(open(os.path.join(TD, "poemly_fix_v2.json"), encoding="utf-8"))
patch.extend([d for d in fix if d.get("instruction") and d.get("output")])
print("② 出韵修正池:", len(fix), flush=True)

# ---------------- ③ 教育数据池 ----------------
edu = json.load(open(os.path.join(TD, "poemly_edu_v1.json"), encoding="utf-8"))
patch.extend(edu)
print("③ 教育数据池:", len(edu), flush=True)

# ---------------- ④ 金标准扩产池（v15 新增 71 首 × 自由措辞外衣） ----------------
poems_v15 = json.load(open(os.path.join(TD, "originals_v15.json"), encoding="utf-8"))
poems_v14 = json.load(open(os.path.join(TD, "originals_v14.json"), encoding="utf-8"))
old_titles = {p["t"] for p in poems_v14}
poems_new = [p for p in poems_v15 if p["t"] not in old_titles]
print(f"金标准 v15 共 {len(poems_v15)} 首，其中 v2.3 新增 {len(poems_new)} 首", flush=True)

def liyi(title):
    key = next((k for k in EMO_BY_KEY if k in title), None)
    kw = {"送": "送别", "思": "思念", "怀": "怀远", "咏": "咏物", "登": "登临",
          "侠": "侠气", "剑": "剑气", "酒": "酒意"}.get(key, title[:2])
    pool = EMO_BY_KEY.get(key, EMO_DEFAULT)
    emo = random.choice(pool) if isinstance(pool, list) else pool
    return random.choice(LIYI_PLAIN).format(kw=kw, emo=emo)

def explain(units):
    seq = units if len(units) == 4 else [units[i * 2] + "，" + units[i * 2 + 1] + "。" for i in range(4)]
    roles = ROLE_JUE if len(units) == 4 else ROLE_LV
    out = []
    for u, r in zip(seq, roles):
        img, imp = find_img(u)
        out.append(random.choice(NOIMG).format(line=u, role=r, adj=random.choice(ADJ)) if img is None
                   else random.choice(LINE_PATTERNS).format(line=u, img=img, imp=imp, imp2=imp, role=r, adj=random.choice(ADJ)))
    return "\n".join(out)

def build_output(p):
    units = p["u"]
    body = "\n".join(units[i] + "，" + units[i + 1] + "。" for i in range(0, len(units), 2))
    return f"立意：{liyi(p['t'])}\n\n诗：\n《{p['t']}》\n{body}\n\n意象解释：\n{explain(units)}"

A_TPL = [
    "帮我写一首《{t}》吧",
    "以《{t}》为题赋诗一首",
    "我想读《{t}》，你替我写一首",
    "以《{t}》为题写首诗，体裁你定",
    "来一首《{t}》，越自然越好",
]
n_gold = 0
for p in poems_new:
    out = build_output(p)
    for tpl in A_TPL:
        patch.append({"instruction": tpl.format(t=p["t"]), "input": "", "output": out})
        n_gold += 1
B_TPL = ["写一首咏物诗", "随便来一首诗", "帮我写首诗吧", "来一首即景的小诗", "写一首诗，题目你来定",
         "来一首", "给我作一首诗", "今晚想读首诗，你写来", "来一首诗吧", "写首诗，题材你定"]
rot2 = poems_new[:]
random.shuffle(rot2)
for i, tpl in enumerate(B_TPL):
    for j in range(4):
        p = rot2[(i * 4 + j) % len(rot2)]
        patch.append({"instruction": tpl, "input": "", "output": build_output(p)})
        n_gold += 1
print("④ 金标准扩产池:", n_gold, flush=True)

# ---------------- ⑤ 炼字对比池 ----------------
lianzi = json.load(open(os.path.join(TD, "lianzi_pilot.json"), encoding="utf-8"))
patch.extend(lianzi)
print("⑤ 炼字对比池:", len(lianzi), flush=True)

# ---------------- 合入 v2.2 全量并去重 ----------------
base = json.load(open(os.path.join(TD, "poemly_sft_v22.json"), encoding="utf-8"))
print("v2.2 全量:", len(base), flush=True)
seen = set((d["instruction"], d["output"][:60]) for d in base)
n_dup = 0
for d in patch:
    k = (d["instruction"], d["output"][:60])
    if k in seen:
        n_dup += 1
        continue
    seen.add(k)
    base.append(d)
print("补丁去重剔除:", n_dup, flush=True)

random.shuffle(base)
out_path = os.path.join(TD, "poemly_sft_v23.json")
json.dump(base, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"v2.3 数据集: {len(base)} 条 → {out_path}")
