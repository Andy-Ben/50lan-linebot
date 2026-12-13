"""把呼叫模型的結果錄下來、重播：CI 跑 score.py 就不用呼叫 LLM、不用金鑰、不花錢。

在你的零件（adapter）裡，每一次呼叫模型（LLM、語音轉文字、看圖）都這樣包起來：

    from contract.llm_cache import cached

    def nlu_parse(text, summary):
        prompt = build_prompt(text, summary)
        return cached(["nlu", MODEL, prompt], lambda: call_gemini(prompt))

第一個參數：能完全決定答案的東西（模型名稱＋提示詞；語音就用 ["asr", MODEL, 檔案的 sha256]），
要能轉成 JSON。第二個參數：真的去呼叫模型的函式。回傳值也要能轉成 JSON（字串最簡單）。

模式由環境變數決定（score.py --cache 會幫你設好）：
    ORDER_BOT_LLM_CACHE       off（預設）| record | replay
    ORDER_BOT_LLM_CACHE_FILE  錄音檔的路徑（預設 llm_cache.jsonl）

    off     每次都真的呼叫模型
    record  沒錄過的才呼叫，結果加到檔案裡；錄過的直接拿
    replay  一律不呼叫模型；沒錄過的會丟出 CacheMiss（score.py 把那一則記成「跳過」，不算錯）

在筆電或 Colab 用 --cache record 跑一次，把 llm_cache.jsonl commit 進 repo；CI 用 --cache replay。
改了提示詞，key 就變了：要重錄。
"""
import hashlib
import json
import os
import pathlib
import threading

_lock = threading.Lock()
_loaded = {}          # path -> {key: value}


class CacheMiss(Exception):
    """Replay mode, and this call was never recorded."""


def _key(parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _table(path):
    if path not in _loaded:
        table = {}
        p = pathlib.Path(path)
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rec = json.loads(line)
                    table[rec["key"]] = rec["value"]
        _loaded[path] = table
    return _loaded[path]


def cached(parts, call):
    mode = os.environ.get("ORDER_BOT_LLM_CACHE", "off")
    if mode == "off":
        return call()
    path = os.environ.get("ORDER_BOT_LLM_CACHE_FILE", "llm_cache.jsonl")
    key = _key(parts)
    with _lock:
        table = _table(path)
        if key in table:
            return table[key]
    if mode == "replay":
        raise CacheMiss(key[:12])
    value = call()
    with _lock:
        table[key] = value
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"key": key, "value": value}, ensure_ascii=False) + "\n")
    return value
