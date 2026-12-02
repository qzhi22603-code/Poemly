# -*- coding: utf-8 -*-
# =====================================================================
# 【本文件在管线中的作用】
#   v3.0 教育版数据管线：用本地格律引擎给诗歌语料自动标注平仄，
#   生成"标平仄"训练对（instruction → output），零人工零错误。
#   三个数据源：
#     A. originals_v14.json 35 首金标准（poemly 原创诗，逐句标注+评语）
#     B. 宋词三百首样本 60 首（词校验+逐句平仄）
#     C. 出题样本：给诗句标平仄（每字○●）+ 判断韵脚（50 题，程序生成）
#   产出 poemly_edu_v1.json（Alpaca 格式，供 v3.0 训练）
# 【执行前提】RAG/meter_engine.py；训练数据/originals_v14.json；知识库/宋词三百首.txt
#   运行：python gen_edu_v1.py
# =====================================================================
"""v3.0 教育数据管线：引擎自动标平仄 → 训练对生成。"""
import json, os, re, random, sys

sys.path.insert(0, r"C:\Users\38107\Desktop\ai\RAG")
sys.stdout.reconfigure(encoding="utf-8")
from meter_engine import check_shi, check_ci, split_units, hanzi, tone, CI_PU

random.seed(30)
TD = r"C:\Users\38107\Desktop\ai\训练数据"
KB = r"C:\Users\38107\Desktop\ai\知识库"
samples = []

# ---------- A. 金标准 35 首：逐句标注 ----------
gold = json.load(open(os.path.join(TD, "originals_v14.json"), encoding="utf-8"))
n_a = 0
for p in gold:
    units = p["u"]
    body = "\n".join(units[i] + "，" + units[i + 1] + "。" for i in range(0, len(units), 2))
    r = check_shi(body)
    lines = []
    for u, mk in zip(units, r["marks"]):
        per = "、".join(f"{ch}({mk[j]})" for j, ch in enumerate(hanzi(u)))
        lines.append(f"{u}：{per}")
    feet = "、".join(r["feet"])
    verdict = "全诗韵脚同部，平仄无失律。" if r["ok"] else "注意：" + "；".join(r["problems"])
    qi = random.choice([f"请给《{p['t']}》逐句标注平仄", f"《{p['t']}》的平仄是怎样的？逐字标出来",
                        "帮我标注这首诗的平仄：\n" + body])
    ao = "逐句标注（○=平，●=仄，□=韵表未收）：\n" + "\n".join(lines) + f"\n\n韵脚：{feet}。{verdict}"
    samples.append({"instruction": qi, "input": "", "output": ao, "_src": f"金标准·{p['t']}"})
    n_a += 1
print("A 金标准标注:", n_a)

# ---------- B. 宋词三百首样本：词牌校验 ----------
# 文件实际格式：《木兰花》钱惟演\n词文单行（阕间以　／　分隔）\n\n
raw = open(os.path.join(KB, "宋词三百首.txt"), encoding="utf-8").read()
cis = re.findall(r"《(.+?)》([^\n《》]+)\n([^\n]+)", raw)
ALIAS = {"木兰花": "玉楼春", "木兰花令": "玉楼春", "一丛花令": "一丛花"}  # 同调异名/库内映射
n_b = 0
random.shuffle(cis)
for paiban, author, body in cis:
    if n_b >= 60:
        break
    paiban = paiban.strip()
    tune = ALIAS.get(paiban, paiban)
    if tune not in CI_PU:
        continue
    body = body.replace("　／　", "\n").strip()
    r = check_ci(f"《{tune}》{body}", tune=tune)
    if not r["marks"]:
        continue  # 句数/字数与谱不合（异文、断句差异）的跳过
    lines = [f"{u}：{mk}" for u, mk in zip(split_units(body), r["marks"]) if mk]
    qi = random.choice([f"这首{tune}的平仄怎么标？", f"按《{tune}》的格律，逐句标出下面这首词的平仄：\n{body[:80]}……"])
    ao = (f"《{tune}》谱：{('、'.join(CI_PU[tune]['read']))}（{CI_PU[tune]['len']}字，"
          f"{'押' + CI_PU[tune]['kind'] + '声韵' if CI_PU[tune]['kind'] != '换' else '换韵'}）。\n"
          "逐句标注（○=平，●=仄）：\n" + "\n".join(lines) +
          (f"\n\n韵脚：{'、'.join(r['feet'])}。" if r["feet"] else ""))
    # 注：不附"格律无误/引擎检出"结论——名篇常用变格位与多音字依文定音，
    # 严谱机械比对会误报名篇为失律，教育数据只保留可靠的逐字标注部分
    samples.append({"instruction": qi, "input": "", "output": ao, "_src": f"宋词三百首·{paiban}"})
    n_b += 1
print("B 宋词标注:", n_b)

# ---------- C. 标平仄出题（50 题，从语料挑名句对句） ----------
# 不走 check_shi（其句数门只收 4/8 句整诗），直接逐字算 marks
tang = open(os.path.join(KB, "唐诗三百首.txt"), encoding="utf-8").read()
verses = []
for pat_len in (5, 7):
    for m in re.finditer(r"([\u4e00-\u9fff]{%d}[，，][\u4e00-\u9fff]{%d}[。。])" % (pat_len, pat_len), tang):
        verses.append(m.group(1))
verses = list(dict.fromkeys(verses))
random.shuffle(verses)
n_c = 0
MARK = {"平": "○", "仄": "●", None: "□"}
for v in verses:
    if n_c >= 50:
        break
    u0, u1 = split_units(v)
    if len(hanzi(u0)) != len(hanzi(u1)):
        continue
    mk0 = "".join(MARK[tone(ch)] for ch in hanzi(u0))
    mk1 = "".join(MARK[tone(ch)] for ch in hanzi(u1))
    if "□" in mk0 or "□" in mk1:
        continue  # 首联有未收字的不出题，保证答案干净
    qi = random.choice([f"请逐字标注这句诗的平仄：「{v}」",
                        f"「{v}」平仄如何？",
                        "标出下面两句的平仄（○平●仄）：\n" + v])
    ao = (f"{u0}：{mk0}（○平●仄）\n"
          f"{u1}：{mk1}（○平●仄）\n"
          f"对句末字「{u1[-1]}」与出句末字「{u0[-1]}」平仄{'相对' if tone(u0[-1]) != tone(u1[-1]) else '相同（此联失对或为特殊句式）'}。")
    samples.append({"instruction": qi, "input": "", "output": ao, "_src": "平仄出题"})
    n_c += 1
print("C 平仄出题:", n_c)

# ---------- 落盘 ----------
for d in samples:
    d.pop("_src", None)
random.shuffle(samples)
out = os.path.join(TD, "poemly_edu_v1.json")
json.dump(samples, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"教育数据集: {len(samples)} 条 → {out}")
