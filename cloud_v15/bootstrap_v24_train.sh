#!/bin/bash
# v2.4 训练段（必须有卡，¥2/h 级）：训练 → 合并 → GGUF → Q6_K 量化 → ALL_DONE
# 前置：bootstrap_v24_env.sh 已跑完（ENV_DONE）。切换有卡实例后执行本段。
# 用法：wget 本文件到 /root/b24train.sh && nohup bash /root/b24train.sh > /dev/null 2>&1 & && tail -f /root/autodl-tmp/t24.log
# ★ALL_DONE 出现后立刻下载 poemly-v24-Q6_K.gguf，下载完再关机，一分钟都别多挂。
{
echo "[7] train $(date)"
cd /root/autodl-tmp || exit 1
# 失败即停护栏：训练/合并任一步崩了立刻退出，绝不带病跑出假 ALL_DONE
python train_v24.py || exit 1

echo "[8] merge $(date)"
python merge_v24.py || exit 1

echo "[9] gguf $(date)"
python llama.cpp/convert_hf_to_gguf.py merged_v24 --outfile poemly-v24-f16.gguf --outtype f16
rm -rf merged_v24
Q=$(find /root/autodl-tmp/llama.cpp -name llama-quantize -type f | head -1)
echo "quantize bin: $Q"
"$Q" poemly-v24-f16.gguf poemly-v24-Q6_K.gguf q6_k
rm -f poemly-v24-f16.gguf

echo "[10] disk $(date)"
df -h /root/autodl-tmp
ls -la /root/autodl-tmp/poemly-v24-Q6_K.gguf
echo "ALL_DONE $(date)"
} > /root/autodl-tmp/t24.log 2>&1
