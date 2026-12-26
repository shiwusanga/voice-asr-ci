#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitHub Actions 侧：faster-whisper 转写 + 词库替换 + 基准数据输出。"""
from __future__ import annotations

import argparse
import json
import os
import platform
import time
from pathlib import Path

from lexicon import apply_lexicon, load_lexicon


def machine_info():
    mem = None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                mem = f"{int(line.split()[1]) / 1048576:.1f} GB"
    except OSError:
        pass
    return {
        "python": platform.python_version(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "mem_total": mem,
        "runner_image": os.environ.get("ImageOS", ""),
        "runner_version": os.environ.get("ImageVersion", ""),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=os.environ.get("ASR_MODEL", "large-v3"))
    ap.add_argument("--audio", default="test.wav")
    ap.add_argument("--lexicon", default="lexicon.json")
    ap.add_argument("--quant", default=os.environ.get("ASR_QUANT", "int8"))
    ap.add_argument("--threads", type=int, default=int(os.environ.get("ASR_THREADS", "4")))
    ap.add_argument("--threshold", type=float, default=0.8)
    ap.add_argument("--out", default="result.json")
    args = ap.parse_args()

    from faster_whisper import WhisperModel

    mapping, aliases, hotwords = load_lexicon(args.lexicon)

    t0 = time.time()
    model = WhisperModel(args.model, device="cpu", compute_type=args.quant,
                         cpu_threads=args.threads)
    load_s = time.time() - t0

    t1 = time.time()
    segments, info = model.transcribe(
        args.audio, beam_size=5, language=None, vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
    )
    segs = list(segments)
    raw = "".join(s.text for s in segs).strip()
    cost = time.time() - t1
    dur = float(info.duration or 0)

    final, detail = apply_lexicon(raw, mapping, aliases, hotwords, args.threshold)

    payload = {
        "engine": "faster-whisper (CTranslate2)",
        "model": args.model,
        "quant": args.quant,
        "threads": args.threads,
        "machine": machine_info(),
        "audio": args.audio,
        "duration_s": round(dur, 2),
        "model_load_s": round(load_s, 2),
        "transcribe_s": round(cost, 2),
        "rtf": round(cost / dur, 3) if dur else None,
        "detected_language": info.language,
        "language_probability": round(float(info.language_probability or 0), 3),
        "segments": len(segs),
        "lexicon_entries": len(mapping),
        "text": final,
        **detail,
    }
    Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                             encoding="utf-8")

    print("=" * 60)
    print(f"机型      : {payload['machine']['cpu_count']} vCPU / "
          f"{payload['machine']['mem_total']} / {payload['machine']['runner_image']} "
          f"{payload['machine']['runner_version']}")
    print(f"模型      : {args.model} ({args.quant}), 加载 {load_s:.1f}s")
    print(f"音频      : {dur:.2f}s, 语言 {info.language} "
          f"(p={payload['language_probability']}), {len(segs)} 段")
    print(f"转写耗时  : {cost:.2f}s   RTF {payload['rtf']}")
    print(f"原始      : {raw}")
    if detail["fuzzy"]:
        print("纠偏      :", ", ".join(f"{x['from']}→{x['to']}" for x in detail["fuzzy"]))
    if detail["exact"]:
        print("命中      :", ", ".join(f"{x['word']}→{x['to']}" for x in detail["exact"]))
    print(f"结果      : {final}")
    print("=" * 60)


if __name__ == "__main__":
    main()
