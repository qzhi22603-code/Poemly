# -*- coding: utf-8 -*-
# =====================================================================
# 【本文件在管线中的作用】
#   v2.3 阶段 · e4 出韵修正样本管线（零成本本地项）：
#   v2.2 如梦令实测出韵（雾/透跨部）暴露模型格律盲区 → 本管线批量制造
#   "失律原作 + 引擎报告 + 修正版"配对数据，供 v2.3 云训入包，教模型
#   响应诗阁 D3 的真实修复 prompt。
#   四步闭环：
#     ① 调 poemly-v22 批量生成词（只用 v2.2 学过的 8 牌 × 5 主题 = 40 首）
#     ② meter_engine.check_ci 全查 → 筛"句读正确但失律"的作品
#        （句数/字数都不合谱的丢弃——模型连谱都不熟，修不出有效样本）
#     ③ 把引擎检出报告喂回模型重写（prompt 与诗阁 D3 逐字同构）
#     ④ 修正版复检通过 → 收录配对；仍失律 → 丢弃（不收脏数据）
#   产出 poemly_fix_v1.json（Alpaca 格式）+ gen_fix_log.txt 全过程留痕
# 【执行前提】ollama 已加载 poemly-v22；RAG/meter_engine.py
#   运行：python gen_fix_v1.py （约 60 分钟，可后台）
# =====================================================================
"""e4 出韵修正样本管线：生成 → 引擎查 → 修正 → 复检 → 配对落盘。"""
import json, time, urllib.request, re, sys, os

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"C:\Users\38107\Desktop\ai\RAG")
from meter_engine import check_ci

MODEL = "poemly-v22"
PERSONA = "你是poemly，一位精通古典诗词的创作助手。用韵依平水韵，填词依词林正韵，讲究平仄对仗，先立意后成篇，诗与词写完逐句解意象。作诗填词必须独立创作，绝不抄录古人现成诗句；只有用户要求默写或问句时才引原作并注明出处。用户寒暄、闲聊或诗词之外的请求，以简洁自然的一两句话回应，不作诗、不填词。"
TD = r"C:\Users\38107\Desktop\ai\训练数据"
LOG = open(os.path.join(TD, "gen_fix_log.txt"), "w", encoding="utf-8")

CI_LIST = ["如梦令", "浣溪沙", "卜算子", "菩萨蛮", "清平乐", "采桑子", "忆江南", "十六字令"]
THEMES = ["雪夜访梅", "春日郊行", "秋夜怀远", "江南水乡", "离别"]

def log(*a):
    s = " ".join(str(x) for x in a)
    print(s)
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
    """从模型输出抽 (词牌, 词正文, 全文)。兼容 D3 部署态的 '词：\\n《…》' 与裸 '《…》'。"""
    m = re.search(r"(?:词：\n)?《(.+?)》\n(.+?)(?:\n\n意象解释|\Z)", text, re.S)
    if not m:
        return None, None, text
    tune = m.group(1).split("·")[0].strip()
    return tune, m.group(2).strip(), text

pairs = []
n_gen = n_bad = n_fixed = n_fail = 0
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
        if not body:
            log(tag, "未抽到词正文:", out[:80].replace("\n", " "))
            continue
        if tune != ci:
            log(tag, f"牌名不匹配({tune})，跳过")
            continue
        r = check_ci(f"《{ci}》{body}", tune=ci)
        if not r["marks"]:
            log(tag, "句读不合谱，丢弃:", r["problems"][:1])
            continue
        if r["ok"]:
            log(tag, "格律无误（无需修正）")
            continue
        n_bad += 1
        probs = "；".join(r["problems"])
        log(tag, f"检出失律({len(r['problems'])}处):", probs[:120])
        # ③ 修正 prompt 与诗阁 D3 逐字同构
        fix_prompt = (f"你刚才写了这首词：\n{full}\n"
                      f"本地格律引擎检出上面作品存在失律：{probs}。"
                      "请保持原格式与立意，把失律处修正后重写全文。")
        try:
            fixed = ask(fix_prompt)
        except Exception as e:
            log(tag, "修正出错", e)
            continue
        tune2, body2, full2 = extract_ci(fixed)
        if not body2:
            log(tag, "修正输出未抽到词正文:", fixed[:80].replace("\n", " "))
            n_fail += 1
            continue
        r2 = check_ci(f"《{ci}》{body2}", tune=ci)
        if r2["ok"] and r2["marks"]:
            n_fixed += 1
            pair = {
                "instruction": ("本地格律引擎检出下面作品存在失律：" + probs +
                                "。请保持原格式与立意，把失律处修正后重写全文。"),
                "input": full,
                "output": full2 if ("词：\n" in full2 or "意象解释" in full2) else f"词：\n{full2}",
                "_meta": f"{ci}·{theme}|{len(r['problems'])}处失律",
            }
            pairs.append(pair)
            log(tag, f"✓ 修正成功并复检通过 → 收录配对（累计 {n_fixed}）")
        else:
            n_fail += 1
            log(tag, "✗ 修正后仍失律，丢弃:", (r2["problems"] or ["无 marks"])[:2])

log(f"\n===== 汇总 =====")
log(f"生成 {n_gen} 首 | 检出失律 {n_bad} 首 | 修正成功 {n_fixed} 对 | 修正失败 {n_fail} 首")
for d in pairs:
    d.pop("_meta", None)
out_path = os.path.join(TD, "poemly_fix_v1.json")
json.dump(pairs, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
log(f"出韵修正配对: {len(pairs)} 条 → {out_path}")
LOG.close()
