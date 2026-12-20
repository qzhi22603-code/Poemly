# -*- coding: utf-8 -*-
# ============================================================================
# 【v2.4 云端合并导出脚本（训练完成后运行）】
# 由 merge_v23.py 改造：adapters_v24 → merged_v24，交由 llama.cpp 转 GGUF。
# ============================================================================
"""合并 LoRA → merged_v23（HF 全量），交由 llama.cpp 转 GGUF。"""
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM
from peft import PeftModel

# 基座：7B 本地目录
BASE = "/root/autodl-tmp/Qwen2.5-7B-Instruct"
# 训练产出的 LoRA adapter
ADP = "/root/autodl-tmp/adapters_v24/final"
# 合并输出目录
MERGED = "/root/autodl-tmp/merged_v24"

tok = AutoTokenizer.from_pretrained(BASE)
# 有 GPU 用 GPU 合并（快），否则退回 CPU
DEV = {"": 0} if torch.cuda.is_available() else "cpu"
model = AutoModelForCausalLM.from_pretrained(BASE, torch_dtype=torch.bfloat16, device_map=DEV)
model = PeftModel.from_pretrained(model, ADP)
# ★核心：增量 B·A 加进基座权重并卸载 LoRA 包装，得到纯 transformers 模型
model = model.merge_and_unload()
model.save_pretrained(MERGED, safe_serialization=True)
tok.save_pretrained(MERGED)
print("MERGE_DONE:", MERGED)
