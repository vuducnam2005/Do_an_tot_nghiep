# whichllm on PAC-PC

Installed: whichllm 0.6.10 (CLI; upstream has no SKILL.md).
Source commit: 0ef6bb9b155d8f45f710b2cf670cff856c00639d
Python and dependencies are isolated here. No global PATH or Python registry changes.

PowerShell usage:

    D:\AI-Tools\whichllm\.venv\Scripts\whichllm.exe --version
    D:\AI-Tools\whichllm\.venv\Scripts\whichllm.exe hardware --json
    D:\AI-Tools\whichllm\.venv\Scripts\whichllm.exe --profile general --gpu-only --evidence strict --quant Q4_K_M --context-length 4096 --vram-headroom 1GB --ram-budget 8GB --bandwidth 168.024 --ram-bandwidth 28.6 --speed usable --top 8

Reports: reports/. Source/download checksums: downloads/install-source-manifest.json.

GPU: RTX 3050 6 GiB, 96-bit memory bus, max memory clock 7001 MHz.
NVML-derived theoretical bandwidth: 7001*2*96/8/1000 = 168.024 GB/s.
Tool's generic 224 GB/s detection is too high for this variant; use the override.
RAM copy bandwidth measured by whichllm: approximately 28.6 GB/s.

Recommended first inference candidate: unsloth/Qwen3.5-4B-GGUF Q4_K_M,
context 4096, one request at a time. Q6_K is an alternative with less VRAM headroom.
Generation speed/fit are estimates, not measured LLM inference on this PC.

Excluded default top row: kaitchup/Qwen4-35B-A3B-chimachima-kaiPTQ.
It reports a GGUF over 14 GB but full-GPU placement below 5 GB. This inconsistency
needs independent verification; strict benchmark-evidence filtering excludes it.

No model weights or inference engine installed. No whichllm run/bench executed.
No API keys, 9router configuration, project environments or services modified.

PowerShell file execution is disabled on this server; invoke the exe directly.
The execution policy was left unchanged.
