# ASR Benchmark on GitHub Actions

在 GitHub 托管 runner 上跑**开源权重里转写准确率标杆**的语音识别，并接上词库替换。

## 为什么选这个模型

公开仓库的 `ubuntu-latest` 解析为 **4 vCPU / 16 GB RAM / 14 GB SSD**，无 GPU，
作业上限 6 小时，分钟数免费。在这台 CPU 机器上：

- **主选 `large-v3`**（Whisper large-v3，1550M 参数）经 **faster-whisper / CTranslate2**
  以 `int8` 量化推理 —— CTranslate2 是 CPU 上优化最充分的 Whisper 推理后端，
  同等硬件下比 PyTorch / ONNX 版本快数倍，正好是"在这台设备上跑得最好"的高精度档。
- 备选 `large-v3-turbo`（809M，速度约 5-8 倍，准确率接近）、`distil-large-v3`、`medium`、`small`
  可在 Actions 页面手动选。
- 词库层是纯标准库实现，与本地 sherpa-onnx + SenseVoiceSmall 方案共用同一套 `lexicon.py`。

## 缓存（失败也会保存已下好的）

模型下载被拆成独立的「预下载权重」步骤，紧跟着一个
`if: always()` 的 `actions/cache/save@v4`：**即使后面的转写步骤失败，
已经下载到 `~/.cache/huggingface` 的权重照样打包进缓存**，
下次同模型命中后不再下载。恢复用 `actions/cache/restore@v4`，
key 为 `fw-<模型>-v1`；保存前会删掉 `*.incomplete`，避免半截文件污染缓存。

实测：

| 缓存 key | 体积 |
|---|---|
| `fw-large-v3-v1` | 2709 MB |
| `fw-small-v1` | 424 MB |

`fw-small-v1` 是在一次**故意让 job 失败**的验证运行里保存下来的（转写步骤失败，
缓存保存步骤仍 success），证明失败兜底生效。命中缓存后「预下载权重」与
「保存模型缓存」两步会被跳过。

每仓库缓存配额 10 GB；缓存 7 天未访问会被自动清理；公开仓库的缓存与分钟数免费。
`requirements.txt` 也接了 `actions/setup-python` 的 pip 缓存。

## 实测（4 vCPU / 15.6 GB / Ubuntu 26.04）

`large-v3` + `int8`，3.72 秒中文音频：模型加载 4.86 秒，转写 11.85 秒，
**RTF ≈ 3.19**（比实时慢约 3 倍），检测语言 zh（p=0.969）。
这是"精度最高"档在纯 CPU 上的代价；本地 SenseVoiceSmall int8 的 RTF 是 0.034，
快约 94 倍。想兼顾速度可在手动触发时选 `large-v3-turbo` 或 `distil-large-v3`。

依赖做了三处锁定：`faster-whisper==1.2.1`、`huggingface-hub==0.36.0`
（避开过新主版本）、`av==16.1.0`（PyAV 19.x 移除了
`av.open(..., metadata_errors=...)`，会让 1.2.1 直接崩在解码音频那一步）。
模型下载主站失败时自动回退 `hf-mirror.com`。

## 运行

Actions → **ASR Benchmark** → Run workflow，选模型和量化精度即可。
结果写进 Job Summary，并作为 `asr-result-<model>` artifact 上传。

输出字段：机型、音频时长、模型加载耗时、转写耗时、RTF、检测语言、
原始文本、词库纠偏/命中明细、最终文本。

## 词库

`lexicon.json` 控制"识别到这个词 → 输出成这个东西"：

```json
{ "人工智能": "AI",
  "元宝": { "to": "Yuanbao", "aliases": ["元保", "元包"] },
  "呃": "" }
```

最长优先一次性替换；`aliases` 做易错写法归一；对 ≥4 字符 ASCII 专名
另有一层保守的相似度纠偏（如 `S G Long` → `SGLang`），中文不做模糊匹配。

## 本地等价方案

本地 CPU 沙箱用 `sherpa-onnx` + `SenseVoiceSmall int8`（229 MB，RTF ≈ 0.034），
适合随手调试词库；本仓库走高精度 CI 档，两者词库格式完全一致。
