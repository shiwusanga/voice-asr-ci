#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对一批音频做 ASR：复用 voice-asr-ci 的 faster-whisper 引擎 + 词库层，
模型只加载一次，输出汇总 JSON 便于 artifact / 回写。"""
from __future__ import annotations

import json
import os
import platform
import sys
import time
from pathlib import Path

from faster_whisper import WhisperModel
from lexicon import apply_lexicon, load_lexicon


def main():
    files = [x.strip() for x in os.environ.get("SHARD_FILES", "").split(",") if x.strip()]
    # upload-artifact 上传的是目录内容，download-artifact 到 pulled/ 后文件直接在 pulled/ 下
    pulled = Path(os.environ.get("PULLED", "pulled"))
    model_name = os.environ.get("MODEL", "small")
    quant = os.environ.get("QUANT", "int8")
    out = Path(os.environ.get("OUT", "out/shard.json"))
    shard = os.environ.get("SHARD", "0")
    out.parent.mkdir(parents=True, exist_ok=True)

    mapping, aliases, hotwords = load_lexicon("lexicon.json")
    t0 = time.time()
    model = WhisperModel(model_name, device="cpu", compute_type=quant, cpu_threads=4)
    load_s = time.time() - t0

    rows = []
    for i, f in enumerate(files, 1):
        audio = pulled / f
        rec = {"file": f, "ok": False}
        try:
            t1 = time.time()
            segs, info = model.transcribe(
                str(audio), beam_size=5, language=None, vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 500},
            )
            segs = list(segs)
            raw = "".join(s.text for s in segs).strip()
            cost = time.time() - t1
            final, detail = apply_lexicon(raw, mapping, aliases, hotwords)
            dur = float(info.duration or 0)
            rec.update({
                "ok": True, "duration_s": round(dur, 2), "transcribe_s": round(cost, 2),
                "rtf": round(cost / dur, 3) if dur else None,
                "language": info.language, "segments": len(segs),
                "text": final, "raw": raw, "fuzzy": detail["fuzzy"], "exact": detail["exact"],
            })
            print(f"[{shard}:{i}/{len(files)}] {f} {dur:.0f}s → {cost:.1f}s RTF {rec['rtf']} | {final[:60]}",
                  flush=True)
        except Exception as e:
            rec["err"] = repr(e)[:250]
            print(f"[{shard}:{i}/{len(files)}] {f} FAIL {rec['err']}", flush=True)
        rows.append(rec)

    payload = {
        "shard": shard, "engine": "faster-whisper (CTranslate2)", "model": model_name,
        "quant": quant, "model_load_s": round(load_s, 2),
        "machine": {"python": platform.python_version(), "cpu_count": os.cpu_count()},
        "total": len(rows), "ok": sum(1 for r in rows if r["ok"]),
        "audio_s": round(sum(r.get("duration_s", 0) for r in rows if r["ok"]), 1),
        "transcribe_s": round(sum(r.get("transcribe_s", 0) for r in rows if r["ok"]), 1),
        "items": rows,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"SHARD {shard} DONE {payload['ok']}/{payload['total']} | "
          f"音频 {payload['audio_s']}s | 转写 {payload['transcribe_s']}s", flush=True)
    sys.exit(0 if payload["ok"] > 0 else 1)


if __name__ == "__main__":
    main()
