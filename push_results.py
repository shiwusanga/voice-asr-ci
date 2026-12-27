#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把本次结果/日志写回仓库。

用 Contents API 逐文件 PUT，文件名带 run id，天然避开并发 job 之间
git push 的 rebase / non-fast-forward 冲突；重跑时带 sha 覆盖。
"""
from __future__ import annotations

import base64
import glob
import json
import os
import sys
import time
import urllib.error
import urllib.request

TOKEN = os.environ["GH_TOKEN"]
REPO = os.environ["GITHUB_REPOSITORY"]
RUN = os.environ["GITHUB_RUN_ID"]
ATTEMPT = os.environ["GITHUB_RUN_ATTEMPT"]
API = "https://api.github.com"
H = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json",
     "Content-Type": "application/json", "User-Agent": "yuanbao-asr-ci"}


def req(method: str, path: str, data=None):
    body = json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(API + path, method=method, headers=H, data=body)
    try:
        with urllib.request.urlopen(r, timeout=90) as f:
            raw = f.read()
            return f.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")
    except Exception as e:
        return -1, {"message": str(e)}


def upload(path: str, content: bytes):
    payload = {"message": f"asr results: run {RUN}", "branch": "main",
               "content": base64.b64encode(content).decode()}
    for i in range(3):
        s, d = req("GET", f"/repos/{REPO}/contents/{path}?ref=main")
        if s == 200 and d.get("sha"):
            payload["sha"] = d["sha"]
        s, d = req("PUT", f"/repos/{REPO}/contents/{path}", payload)
        if s in (200, 201):
            print(f"  OK  {path} ({len(content)} B)")
            return True
        print(f"  重试 {i+1}/3 {path}: {s} {str(d.get('message',''))[:200]}")
        time.sleep(2)
    return False


def main():
    files = []
    if os.path.exists("asr.log"):
        files.append((f"logs/{RUN}-{ATTEMPT}.log", open("asr.log", "rb").read()))
    for p in sorted(glob.glob("out/*.json")):
        name = os.path.basename(p)[:-5] + f"-{RUN}.json"
        files.append((f"results/{name}", open(p, "rb").read()))
    if os.path.exists("batch-summary.json"):
        files.append((f"results/batch-summary-{RUN}.json",
                      open("batch-summary.json", "rb").read()))
    print(f"待回写 {len(files)} 个文件")
    ok = all(upload(p, c) for p, c in files)
    print("全部回写完成" if ok else "部分文件回写失败")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
