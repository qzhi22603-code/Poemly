#!/bin/bash
# v2.4 环境段（无卡模式可跑，¥0.1/h）：torch → 依赖（钉版本）→ 校验 → 代码+数据 → 底模 → llama.cpp
# 与训练段 bootstrap_v24_train.sh 配套；直接有卡连跑两段也可以。
# 用法：wget 本文件到 /root/b24env.sh && nohup bash /root/b24env.sh > /dev/null 2>&1 & && tail -f /root/autodl-tmp/t24env.log
# ★v2.3 排雷沉淀：transformers 必须钉 4.56.2（4.57 会拉 kernels-community/rotary 离线崩训练）；
#   peft 必须钉 0.15.2（0.22 梯度链错位 no-grad）；datasets 必须钉 3.6.0（5.x 让 trainer import 崩）
{
echo "[0] env start $(date)"
unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY
cd /root/autodl-tmp || exit 1

echo "[1] torch $(date)"
# AutoDL PyTorch 镜像自带 torch（2.3.0+cu128 等），不带 -U 防止触发无谓的大版本升级下载
pip install -q torch -i https://mirrors.aliyun.com/pypi/simple/
pip uninstall -y torchvision torchaudio 2>/dev/null
echo "[2] deps $(date)"
# ★版本矩阵钉死：transformers 4.56.2 + peft 0.15.2 + datasets 3.6.0（v2.3 验证可行组合）
pip install -q transformers==4.56.2 peft==0.15.2 datasets==3.6.0 accelerate gguf modelscope bitsandbytes sentencepiece opencc-python-reimplemented -i https://mirrors.aliyun.com/pypi/simple/

echo "[3] verify $(date)"
python - <<'PY'
import torch
print("torch", torch.__version__, "| cuda", torch.version.cuda, "| avail", torch.cuda.is_available())
if torch.cuda.is_available():
    print("dev", torch.cuda.get_device_name(0), "| cap", torch.cuda.get_device_capability(0))
import transformers, peft, datasets
print("imports OK | transformers", transformers.__version__, "| peft", peft.__version__, "| datasets", datasets.__version__)
from transformers import AutoTokenizer, AutoModelForCausalLM, TrainingArguments, Trainer
print("transformers imports OK")
PY

echo "[4] repo+data $(date)"
source /etc/network_turbo 2>/dev/null || true
rm -rf /root/autodl-tmp/Poemly
git clone --depth 1 https://github.com/qzhi22603-code/Poemly /root/autodl-tmp/Poemly
python - <<'PY'
import glob, shutil
s = glob.glob('/root/autodl-tmp/Poemly/**/poemly_sft_v24.json', recursive=True)
print("data found:", s)
shutil.copy(s[0], '/root/autodl-tmp/poemly_sft_v24.json')
print("copied")
PY
cp /root/autodl-tmp/Poemly/cloud_v15/train_v24.py /root/autodl-tmp/Poemly/cloud_v15/merge_v24.py /root/autodl-tmp/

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
} > /root/autodl-tmp/t24env.log 2>&1
