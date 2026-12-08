#!/bin/bash
# v2.3 环境段（无卡模式可跑，¥0.1/h）：torch → 依赖 → 校验 → 代码+数据 → 底模 → llama.cpp
# 与训练段 bootstrap_v23_train.sh 配套；直接有卡连跑两段也可以。
# 用法：wget 本文件到 /root/b23env.sh && nohup bash /root/b23env.sh > /dev/null 2>&1 & && tail -f /root/autodl-tmp/t23env.log
{
echo "[0] env start $(date)"
unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY
cd /root/autodl-tmp || exit 1

echo "[1] torch $(date)"
# AutoDL PyTorch 镜像自带 torch（2.3.0+cu128 等），不带 -U 防止触发无谓的大版本升级下载
pip install -q torch -i https://mirrors.aliyun.com/pypi/simple/
pip uninstall -y torchvision torchaudio 2>/dev/null
echo "[2] deps $(date)"
pip install -q -U transformers peft accelerate datasets gguf modelscope bitsandbytes sentencepiece opencc-python-reimplemented -i https://mirrors.aliyun.com/pypi/simple/

echo "[3] verify $(date)"
python - <<'PY'
import torch
print("torch", torch.__version__, "| cuda", torch.version.cuda, "| avail", torch.cuda.is_available())
if torch.cuda.is_available():
    print("dev", torch.cuda.get_device_name(0), "| cap", torch.cuda.get_device_capability(0))
import transformers, peft
from transformers import AutoTokenizer, AutoModelForCausalLM, TrainingArguments, Trainer
print("imports OK |", transformers.__version__, peft.__version__)
PY

echo "[4] repo+data $(date)"
source /etc/network_turbo 2>/dev/null || true
rm -rf /root/autodl-tmp/Poemly
git clone --depth 1 https://github.com/qzhi22603-code/Poemly /root/autodl-tmp/Poemly
python - <<'PY'
import glob, shutil
s = glob.glob('/root/autodl-tmp/Poemly/**/poemly_sft_v23.json', recursive=True)
print("data found:", s)
shutil.copy(s[0], '/root/autodl-tmp/poemly_sft_v23.json')
print("copied")
PY
cp /root/autodl-tmp/Poemly/cloud_v15/train_v23.py /root/autodl-tmp/Poemly/cloud_v15/merge_v23.py /root/autodl-tmp/

echo "[5] model $(date)"
unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY
python -c "from modelscope import snapshot_download; snapshot_download('Qwen/Qwen2.5-7B-Instruct', local_dir='/root/autodl-tmp/Qwen2.5-7B-Instruct')"
du -sh /root/autodl-tmp/Qwen2.5-7B-Instruct

echo "[6] llama.cpp $(date)"
source /etc/network_turbo 2>/dev/null || true
git clone --depth 1 https://github.com/ggerganov/llama.cpp /root/autodl-tmp/llama.cpp
cd /root/autodl-tmp/llama.cpp
cmake -B build -DGGML_CUDA=OFF
cmake --build build --target llama-quantize -j 2>/dev/null || cmake --build build -j
find . -name "llama-quantize" -type f

echo "ENV_DONE $(date)"
} > /root/autodl-tmp/t23env.log 2>&1
