# -*- coding: utf-8 -*-
"""对考核结果中的词身截取后重新过格律引擎"""
import json, re, sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"C:\Users\38107\Desktop\ai\RAG")
from meter_engine import meter_report

path = r"C:\Users\38107\Desktop\ai\训练数据\exam_v23_round2.json"
items = json.load(open(path, encoding="utf-8"))

STOP = re.compile(r"(意象|逐句|解析|创作|说明|注[:：]|立意|——)")
for it in items:
    if "meter" not in it:
        continue
    resp = it["response"]
    m = re.search(r"《[^》]+》", resp)
    if not m:
        it["meter"] = {"ok": None, "problems": ["未找到词牌标题"]}
        continue
    start = m.start()
    nxt = STOP.search(resp, m.end())
    body = resp[start: nxt.start() if nxt else min(len(resp), start + 400)]
    body = body.strip()
    try:
        rep, r = meter_report(body, "词")
        it["meter"] = {"ok": r.get("ok"), "tune": r.get("tune"),
                       "problems": (r.get("problems") or [])[:6], "body": body}
    except Exception as e:
        it["meter"] = {"ok": None, "problems": [f"引擎异常 {str(e)[:80]}"], "body": body}
    m_ = it["meter"]
    print(f"[{it['id']:02d}] {it['prompt'][3:14]} → {'✓' if m_['ok'] else '✗'} 《{m_.get('tune')}》 {'; '.join((m_.get('problems') or [])[:3])}")

json.dump(items, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("--- 重新校验完成 ---")
