# -*- coding: utf-8 -*-
"""poemly 自动 RAG 代理 v5：检索注入 + 创作意图气象注入 + 韵书意图过滤
+ 流式哨兵截停 + max_tokens 钳制 + 【格式净化器：乱输出重排为标准三段式】。
监听 127.0.0.1:11499，上游 127.0.0.1:11434。fail-open。"""
import json, os, re, time, urllib.request, urllib.error
import numpy as np
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RAG = os.path.dirname(os.path.abspath(__file__))
UPSTREAM = "http://127.0.0.1:11434"
EMBED_URL = UPSTREAM + "/api/embed"
PORT = 11499
TOP_K = 3
CHAR_LIMIT = 320
MAX_TOKENS_CAP = 896

CHUNKS = json.load(open(os.path.join(RAG, "chunks.json"), encoding="utf-8"))
VECS = np.fromfile(os.path.join(RAG, "vectors.f32"), dtype=np.float32).reshape(-1, 1024)
VECS = VECS / np.maximum(np.linalg.norm(VECS, axis=1, keepdims=True), 1e-10)


def embed(text):
    req = urllib.request.Request(
        EMBED_URL,
        data=json.dumps({"model": "bge-m3-cpu", "input": [text]}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        v = np.array(json.load(r)["embeddings"][0], dtype=np.float32)
    return v / (np.linalg.norm(v) + 1e-10)


def bigrams(s):
    s = re.sub(r"[^\u4e00-\u9fff]", "", s)
    return {s[i:i + 2] for i in range(len(s) - 1)} or {s} if s else set()


def retrieve(query):
    v = embed(query)
    score = 0.8 * (VECS @ v)
    bg = bigrams(query)
    if bg:
        kw = np.zeros(len(CHUNKS), dtype=np.float32)
        for i, c in enumerate(CHUNKS):
            kw[i] = len(bg & bigrams(c[:400])) / len(bg)
        score = score + 0.2 * kw
    order = np.argsort(score)[::-1]
    intent = "平水韵" if "平水韵" in query else ("词林正韵" if "词林正韵" in query else None)
    top = []
    for i in order:
        c = CHUNKS[i][:20]
        if intent is None or (intent in c) or ("韵" not in c):
            top.append(i)
        if len(top) >= TOP_K:
            break
    parts = []
    for i in top:
        t = CHUNKS[i]
        if ("韵部收字" in t[:30] or "韵字：" in t[:30]) and len(t) > 170:
            t = t[:170] + "……（余字略）"
        parts.append(t[:CHAR_LIMIT])
    return "\n---\n".join(parts)


def last_user_text(messages):
    for m in reversed(messages or []):
        if m.get("role") == "user":
            c = m.get("content")
            if isinstance(c, str):
                return c
            if isinstance(c, list):
                return "".join(x.get("text", "") for x in c if isinstance(x, dict))
    return ""


INJECT_HEADER = (
    "【知识库检索结果】以下是针对用户本轮问题自动检索到的相关资料（韵表/诗词/典故原文），"
    "作答时优先依据这些资料；资料中没有时，若问题关于你自己（身份、创始人Quanzhi、能力边界）"
    "或诗词创作本身，可依据你已学到的东西如实作答；其余事实性内容不要编造，可说明\"知识库未收录\"。"
    "这与你的创作准则一致。\n\n"
)

# 创作气象注入头（2026-12-06 意象库检索增强）：创作类请求不再跳过注入，
# 而是按题目检索相关意象名句，供开扩气象、借鉴章法。反抄袭铁律不变——
# 注入内容只可借鉴气象，严禁抄录化用成句，与 Modelfile/AGENTS 的原创规则一致。
CREATE_HEADER = (
    "【创作气象参考】以下是与你所咏题目相关的古人名句片段，只供开扩气象、"
    "借鉴章法与意象经营之法；严禁抄录、化用或拼贴其中任何成句，"
    "你的每一句都必须独立原创，题目与立意紧扣用户的请求。创作准则不变。\n\n"
)

# ---------------- 格式净化器 ----------------
COUPLET = re.compile(r"^([\u4e00-\u9fff]{5,7})[，,]([\u4e00-\u9fff]{5,7})[。.]$")
SINGLE = re.compile(r"^([\u4e00-\u9fff]{5,7})[，,。.]?$")


def _clean_line(l):
    l = l.strip().strip(">").strip()
    l = re.sub(r"^[\"「'\-—*\d\.\s]+", "", l).strip()
    return l.rstrip("\"'」").strip()


def _parse_poem_lines(lines):
    """返回 (成对句列表, 起始索引)——最长连续诗句段；诗句间的解释行（含——）视为透明。"""
    best, best_start = [], -1
    cur, cur_start = [], -1
    for i, l in enumerate(lines):
        l2 = _clean_line(l)
        if "——" in l2 and len(l2) > 8:  # 解释行：跳过但不断诗句链
            continue
        m = COUPLET.match(l2)
        ok = bool(m) or (SINGLE.match(l2) and len(l2) in (5, 7))
        if ok:
            if cur_start == -1:
                cur_start = i
            if m:
                cur.append((m.group(1), m.group(2)))
            else:
                cur.append((l2, None))
        elif l2 and not ok:
            if len(cur) >= 2 and len(cur) > len(best):
                best, best_start = cur[:], cur_start
            cur, cur_start = [], -1
    if len(cur) >= 2 and len(cur) > len(best):
        best, best_start = cur[:], cur_start
    units = []
    for a, b in best:
        units.append(a)
        if b:
            units.append(b)
    if len(units) % 2 == 1:
        units = units[:-1]
    return units, best_start


def purify(text):
    """把混乱输出重排为标准三段式；识别不了则原样返回。"""
    if "诗" not in text and "《" not in text:
        return text
    lines = text.splitlines()
    units, pstart = _parse_poem_lines(lines)
    if len(units) < 4 or len(units) % 2 != 0:
        return text
    per = len(units[0])
    if per not in (5, 7) or any(len(u) != per for u in units):
        return text
    # 标题
    tm = re.search(r"《([^《》\n]{1,12})》", text)
    title = tm.group(1) if tm else "无题"
    # 立意
    lm = re.search(r"立意[：:]\s*([^\n]{4,60})", text)
    liyi = lm.group(1).strip().rstrip("。") + "。" if lm else f"以《{title}》为题，即景生情，托物见志。"
    # 意象解释：收集含"——"的行（按引句去重）
    seen, explains = set(), []
    for l in lines:
        l = _clean_line(l)
        if "——" in l and len(l) > 8:
            key = re.sub(r"[^\u4e00-\u9fff]", "", l)[:8]
            if key not in seen:
                seen.add(key)
                # 统一解释行格式："句"——解释
                l = re.sub(r"^([^\"']{1,14}?)——", r'"\1"——', l) if not l.startswith('"') else l
                explains.append(l)
    body = "\n".join(units[i] + "，" + units[i + 1] + "。" for i in range(0, len(units), 2))
    out = f"立意：{liyi}\n\n诗：\n《{title}》\n{body}\n\n意象解释：\n" + "\n".join(explains[:8])
    return out


class Proxy(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, x-api-key, anthropic-version")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def _upstream(self, method, body=None, headers=None, retry=True):
        req = urllib.request.Request(UPSTREAM + self.path, data=body, method=method)
        for k, v in (headers or {}).items():
            if k.lower() not in ("host", "content-length", "connection", "accept-encoding", "origin", "access-control-request-method", "access-control-request-headers"):
                req.add_header(k, v)
        try:
            return urllib.request.urlopen(req, timeout=900)
        except urllib.error.HTTPError as e:
            if retry and e.code >= 500:
                print(f"[warn] 上游 {e.code}，8秒后重试（模型加载中）", flush=True)
                time.sleep(8)
                return self._upstream(method, body, headers, retry=False)
            return e

    def do_GET(self):
        self._relay("GET", None)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n)
        # 本地格律引擎端点：/v1/meter  {text: ..., kind: "诗"/"词"/null}
        if self.path.rstrip("/") == "/v1/meter":
            self._handle_meter(raw)
            return
        if self.path.rstrip("/") == "/v1/messages":
            raw = self._prepare(raw)
        resp = self._upstream("POST", raw, dict(self.headers))
        ctype = resp.headers.get("Content-Type", "application/json")
        if "event-stream" in ctype:
            self._relay_stream(resp, raw)
            return
        self._relay_response(resp)

    def _handle_meter(self, raw):
        """本地格律引擎校验：确定性平仄/韵脚判定（教育版数据底座）。"""
        try:
            global _meter_engine
            try:
                _meter_engine
            except NameError:
                import meter_engine
                _meter_engine = meter_engine
            body = json.loads(raw)
            text = body.get("text", "")
            kind = body.get("kind")
            report, detail = _meter_engine.meter_report(text, kind)
            out = json.dumps({"ok": detail["ok"], "kind": detail["kind"],
                              "tune": detail.get("tune"), "problems": detail["problems"],
                              "marks": detail["marks"], "feet": detail["feet"],
                              "report": report}, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
        except Exception as e:
            print("[meter] 校验失败(fail-open):", e, flush=True)
            out = json.dumps({"ok": None, "report": "校验暂不可用", "error": str(e)},
                             ensure_ascii=False).encode("utf-8")
            self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def _relay_response(self, resp):
        self.send_response(resp.code if hasattr(resp, "code") else 200)
        data = resp.read()
        self.send_header("Content-Type", resp.headers.get("Content-Type", "application/json"))
        self.send_header("Content-Length", str(len(data)))
        self._cors()
        self.end_headers()
        self.wfile.write(data)

    def _prepare(self, raw):
        try:
            body = json.loads(raw)
            if body.get("max_tokens"):
                body["max_tokens"] = min(int(body["max_tokens"]), MAX_TOKENS_CAP)
            q = last_user_text(body.get("messages"))
            q = re.sub(r"\s+", " ", q).strip()[:200]
            creation = ((("写" in q or "作一" in q or "赋" in q or "吟" in q or "填" in q or "来一" in q)
                         and re.search(r"诗|词|绝句|律诗", q))
                        and not re.search(r"查|出处|哪首|谁写|什么意思|介绍|评价|韵|典故|范|赏析|格式|怎么", q))
            if creation:
                # 意象库检索增强：按题目/主题检索名句，注入"创作气象参考"。
                # 有《题目》用题目检索，否则用整句用户输入；检索失败由外层 fail-open 兜底。
                tm = re.search(r"《([^《》]{1,20})》", q)
                topic = tm.group(1) if tm else q
                hits = retrieve(topic)
                if hits:
                    block = {"type": "text", "text": CREATE_HEADER + hits}
                    sysf = body.get("system")
                    if isinstance(sysf, list):
                        body["system"] = sysf + [block]
                    elif isinstance(sysf, str) and sysf:
                        body["system"] = [{"type": "text", "text": sysf}, block]
                    else:
                        body["system"] = [block]
                    print(f"[rag] 创作气象注入: 《{topic[:12]}》", flush=True)
                else:
                    print(f"[rag] 创作意图，气象参考为空: {q[:40]}", flush=True)
                return json.dumps(body, ensure_ascii=False).encode("utf-8")
            if len(q) >= 4:
                hits = retrieve(q)
                sysf = body.get("system")
                block = {"type": "text", "text": INJECT_HEADER + hits}
                if isinstance(sysf, list):
                    body["system"] = sysf + [block]
                elif isinstance(sysf, str) and sysf:
                    body["system"] = [{"type": "text", "text": sysf}, block]
                else:
                    body["system"] = [block]
                print(f"[rag] q={q[:40]} 注入{TOP_K}条", flush=True)
            return json.dumps(body, ensure_ascii=False).encode("utf-8")
        except Exception as e:
            print("[rag] 注入失败(fail-open):", e, flush=True)
            return raw

    def _should_cut(self, acc):
        if len(acc) > 1300:
            return "硬顶"
        tail80 = acc[-80:]
        if len(acc) > 300 and len(tail80[-30:]) >= 12 and acc.count(tail80[-30:]) >= 2:
            return "复读"
        # 状态机：先有真诗节头（诗：\n《题》），其后的"意象解释："才算章节标记
        m_shi = re.search(r"诗[：:]\s*\n\s*《", acc)
        if not m_shi:
            return None
        after = acc[m_shi.end():]
        m_yi = re.search(r"意象解释[：:]", after)
        if not m_yi:
            return None
        tail = after[m_yi.end():]
        if re.search(r"\n\s*立意[：:]", tail) or re.search(r"诗[：:]\s*\n\s*《", tail):
            return "开新篇"
        if tail.count("《") >= 1 and len(re.sub(r"[^\u4e00-\u9fff]", "", tail)) > 260:
            return "疑似新诗"
        return None

    def _emit_text_events(self, text, model="poemly", in_tok=1):
        out_tok = max(1, len(text) // 2)
        evs = []
        evs.append("event: message_start\ndata: " + json.dumps({
            "type": "message_start",
            "message": {"id": "msg_proxy_" + str(os.getpid()), "type": "message",
                        "role": "assistant", "model": model, "content": [],
                        "stop_reason": None, "stop_sequence": None,
                        "usage": {"input_tokens": in_tok, "output_tokens": 1}}}, ensure_ascii=False) + "\n")
        evs.append("event: content_block_start\ndata: " + json.dumps({
            "type": "content_block_start", "index": 0,
            "content_block": {"type": "text", "text": ""}}, ensure_ascii=False) + "\n")
        for j in range(0, len(text), 240):
            evs.append("event: content_block_delta\ndata: " + json.dumps({
                "type": "content_block_delta", "index": 0,
                "delta": {"type": "text_delta", "text": text[j:j + 240]}}, ensure_ascii=False) + "\n")
        evs.append("event: content_block_stop\ndata: " + json.dumps({
            "type": "content_block_stop", "index": 0}, ensure_ascii=False) + "\n")
        evs.append("event: message_delta\ndata: " + json.dumps({
            "type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
            "usage": {"input_tokens": in_tok, "output_tokens": out_tok}}, ensure_ascii=False) + "\n")
        evs.append("event: message_stop\ndata: " + json.dumps({
            "type": "message_stop"}, ensure_ascii=False) + "\n")
        payload = ("\n".join(evs) + "\n").encode("utf-8")
        self.wfile.write(payload)

    def _buffer_stream(self, resp):
        """读完整条上游流（哨兵限流），返回文本。"""
        import socket as _s
        try:
            resp.fp.raw._sock.settimeout(5)
        except Exception:
            pass
        acc = ""
        try:
            while True:
                try:
                    raw = resp.readline()
                except _s.timeout:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    continue
                if not raw:
                    break
                line = raw.decode("utf-8", "replace")
                if line.startswith("data:"):
                    try:
                        ev = json.loads(line[5:].strip())
                    except Exception:
                        continue
                    if ev.get("type") == "content_block_delta" and ev.get("delta", {}).get("type") == "text_delta":
                        acc += ev["delta"].get("text", "")
                        why = self._should_cut(acc)
                        if why:
                            print(f"[stop] 哨兵截停（{why}），已输出{len(acc)}字", flush=True)
                            break
        except Exception:
            pass
        finally:
            try:
                resp.close()
            except Exception:
                pass
        return acc

    def _quality_gate(self, text):
        """质量闸门：只有含真诗节头（诗：\n《题》）的创作类回答才检查诗句完整。"""
        if not text.strip():
            return False
        # 必须有真诗节头才算创作类；否则是问答/聊天，直接放行
        if not re.search(r"诗[：:]\s*\n\s*《", text):
            return True
        units, _ = _parse_poem_lines(text.splitlines())
        return len(units) >= 4

    def _relay_stream(self, resp, raw_body=None):
        """心跳保活 → 缓冲 → 净化 → 质量闸门（不合格自动重写一次）→ 下发。"""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")  # 载荷发完即断流，前端 reader 才能收到 done
        self._cors()
        self.end_headers()
        acc = self._buffer_stream(resp)
        purified = purify(acc) if acc.strip() else ""
        if not acc.strip():
            print("[warn] 上游无输出（可能模型加载中）", flush=True)
        if acc.strip() and not self._quality_gate(purified):
            print("[gate] 质量闸门未过，自动重写一次", flush=True)
            try:
                body = json.loads(raw_body)
                strict = {"type": "text", "text":
                          "【格式硬性要求】必须严格按以下三段格式输出，不得增删、不得夹注：\n"
                          "立意：（一两句话）\n\n诗：\n《题目》\n诗句（两句一行，每句字数严格依体裁）\n\n"
                          "意象解释：\n逐句解释（每句一行）。写完立即停止。"}
                if isinstance(body.get("system"), list):
                    body["system"] = body["system"] + [strict]
                resp2 = self._upstream("POST", json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                       {"Content-Type": "application/json"})
                acc2 = self._buffer_stream(resp2)
                if acc2.strip():
                    purified2 = purify(acc2)
                    if self._quality_gate(purified2):
                        print("[gate] 重写通过", flush=True)
                        acc, purified = acc2, purified2
            except Exception as e:
                print("[gate] 重写失败:", e, flush=True)
        if purified != acc:
            print(f"[fmt] 净化重排：{len(acc)}字 → {len(purified)}字", flush=True)
        if not purified.strip():
            purified = "（模型刚刚换装完毕，请把上一条消息重发一次。）"
        try:
            self._emit_text_events(purified)
        except Exception:
            pass
        self.close_connection = True  # P1 修复：确保连接关闭，诗阁按钮不再卡死

    def _relay(self, method, body):
        try:
            resp = self._upstream(method, body, dict(self.headers))
        except Exception as e:
            self.send_response(502)
            msg = json.dumps({"error": str(e)}).encode()
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            self.wfile.write(msg)
            return
        ctype = resp.headers.get("Content-Type", "application/json")
        if "event-stream" in ctype:
            if self.path.rstrip("/") == "/v1/messages":
                self._relay_stream(resp)
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self._cors()
            self.end_headers()
            try:
                while True:
                    chunk = resp.read(4096)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    self.wfile.flush()
            except Exception:
                pass
            finally:
                try:
                    resp.close()
                except Exception:
                    pass
            return
        self.send_response(resp.code if hasattr(resp, "code") else 200)
        data = resp.read()
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self._cors()
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    print(f"poemly RAG proxy v6 (心跳+净化) on 127.0.0.1:{PORT} -> {UPSTREAM}", flush=True)
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Proxy)
    srv.daemon_threads = True
    srv.serve_forever()
