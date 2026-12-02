# -*- coding: utf-8 -*-
# =====================================================================
# 【本文件在管线中的作用】
#   v2.3 阶段 · e4 出韵修正样本管线 v2（迭代修正版）。
#   v1 实测 40 首只收 2 对——模型重写时经常改坏句读/字数，且 prompt
#   缺少"只换失律字"的约束。v2 三处升级：
#     ① 修正 prompt 明确"保持句读字数、只替换失律字"（诗阁 D3 prompt
#        同步升级，训练分布与部署分布保持一致）
#     ② 最多 2 轮迭代：修正失败后带最新引擎报告再修一轮
#     ③ 配对取最后成功轮：instruction=该轮修复请求，input=上一轮残作，
#        output=过检成品——教模型"迭代修复"能力
#   产出 poemly_fix_v2.json + gen_fix_v2_log.txt
# 【执行前提】ollama 已加载 poemly-v22；RAG/meter_engine.py
#   运行：python gen_fix_v2.py （约 70 分钟，可后台）
# =====================================================================
"""e4 出韵修正样本管线 v2：迭代修正，配对取最后成功轮。"""
import json, time, urllib.request, re, sys, os

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"C:\Users\38107\Desktop\ai\RAG")
from meter_engine import check_ci

MODEL = "poemly-v22"
PERSONA = "你是poemly，一位精通古典诗词的创作助手。用韵依平水韵，填词依词林正韵，讲究平仄对仗，先立意后成篇，诗与词写完逐句解意象。作诗填词必须独立创作，绝不抄录古人现成诗句；只有用户要求默写或问句时才引原作并注明出处。用户寒暄、闲聊或诗词之外的请求，以简洁自然的一两句话回应，不作诗、不填词。"
TD = r"C:\Users\38107\Desktop\ai\训练数据"
LOG = open(os.path.join(TD, "gen_fix_v2_log.txt"), "w", encoding="utf-8")

CI_LIST = ["如梦令", "浣溪沙", "卜算子", "菩萨蛮", "清平乐", "采桑子", "忆江南", "十六字令"]
THEMES = ["雪夜访梅", "春日郊行", "秋夜怀远", "江南水乡", "离别"]
FIX_INSTR = ("本地格律引擎检出下面作品存在失律：{probs}。"
             "请保持原词牌、原句读与字数、原立意不变，只替换造成失律的字，把失律处修正后重写全文。")

def log(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    LOG.write(s + "\n")
    LOG.flush()

def ask(prompt, max_tokens=896):
    body = json.dumps({"model": MODEL, "prompt": prompt, "system": PERSONA,
                       "stream": False, "options": {"num_ctx": 4096, "num_predict": max_tokens}}).encode("utf-8")
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        data = json.loads(r.read().decode("utf-8"))
    return data.get("response", "").strip()

def extract_ci(text):
    """抽 (词牌, 词正文, 全文)。兼容 '词：\\n《…》' 与裸 '《…》'。"""
    m = re.search(r"(?:词：\n)?《(.+?)》\n(.+?)(?:\n\n意象解释|\Z)", text, re.S)
    if not m:
        return None, None, text
    return m.group(1).split("·")[0].strip(), m.group(2).strip(), text

def norm(text, ci):
    """输出规整：确保含 '词：\\n' 前缀（与部署态作品格式一致）。"""
    return text if ("词：\n" in text or "诗：\n" in text) else f"词：\n{text}"

pairs = []
n_gen = n_bad = n_fixed = n_giveup = 0
for i, ci in enumerate(CI_LIST):
    for j, theme in enumerate(THEMES):
        n_gen += 1
        tag = f"[{n_gen:02d}] {ci}·{theme}"
        try:
            out = ask(f"请以《{theme}》为题，填一阕《{ci}》")
        except Exception as e:
            log(tag, "生成出错", e)
            continue
        tune, body, full = extract_ci(out)
        if not body or tune != ci:
            log(tag, "未抽到正文或牌名不匹配，跳过")
            continue
        r = check_ci(f"《{ci}》{body}", tune=ci)
        if not r["marks"]:
            log(tag, "句读不合谱，丢弃:", r["problems"][:1])
            continue
        if r["ok"]:
            log(tag, "格律无误（无需修正）")
            continue
        n_bad += 1
        log(tag, f"检出失律({len(r['problems'])}处)")
        # 迭代修正：最多 2 轮，每轮带最新引擎报告 + 当前残作全文
        cur_full, cur_r = full, r
        for attempt in (1, 2):
            instr = FIX_INSTR.format(probs="；".join(cur_r["problems"]))
            try:
                fixed = ask(f"{cur_full}\n{instr}")
            except Exception as e:
                log(tag, f"第{attempt}轮修正出错", e)
                break
            tune2, body2, full2 = extract_ci(fixed)
            if not body2:
                log(tag, f"第{attempt}轮修正输出未抽到正文")
                break
            r2 = check_ci(f"《{ci}》{body2}", tune=ci)
            if r2["ok"] and r2["marks"]:
                n_fixed += 1
                pair = {
                    "instruction": instr,
                    "input": norm(cur_full, ci),
                    "output": norm(full2, ci),
                }
                pairs.append(pair)
                log(tag, f"✓ 第{attempt}轮修正过检 → 收录配对（累计 {n_fixed}）")
                break
            log(tag, f"第{attempt}轮仍失律({len(r2['problems'])}处):", r2["problems"][:2])
            cur_full, cur_r = norm(full2, ci), r2
        else:
            n_giveup += 1

log("===== 汇总 =====")
log(f"生成 {n_gen} | 检出失律 {n_bad} | 修正过检 {n_fixed} | 两轮未过 {n_giveup}")
out_path = os.path.join(TD, "poemly_fix_v2.json")
json.dump(pairs, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
log(f"出韵修正配对: {len(pairs)} 条 → {out_path}")
LOG.close()
