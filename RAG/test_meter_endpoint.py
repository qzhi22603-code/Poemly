# -*- coding: utf-8 -*-
"""验证 /v1/meter 端点：已知失律的望江南 + 已知合规的鹧鸪天骨架"""
import json, sys, urllib.request

sys.stdout.reconfigure(encoding="utf-8")

def meter(text, kind):
    req = urllib.request.Request(
        "http://127.0.0.1:11499/v1/meter",
        data=json.dumps({"text": text, "kind": kind}).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))

bad = "《望江南·忆西湖》\n湖上好，烟水绿沉沉。\n白鸟一双临水面，画船数点夕阳边。\n人在月明深。"
good = ("《鹧鸪天·中秋》\n桂影婆娑月满廊，清辉如水洗秋光。人间天上同今夜，举杯虔祈旧友康。"
        "圆复缺，短还长。悲欢聚散付思量。但期皓魄当空夜，遥寄相思一瓣香。")

for name, text in [("已知失律·望江南", bad), ("已知合规·鹧鸪天", good)]:
    d = meter(text, "词")
    print(f"[{name}] ok={d['ok']} 《{d.get('tune')}》")
    for p in (d.get("problems") or [])[:4]:
        print("   ·", p)
    if d["ok"]:
        print("   · 格律无误 ✓")
