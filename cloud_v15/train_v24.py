# -*- coding: utf-8 -*-
# ============================================================================
# 【v2.4 云端训练脚本（AutoDL 4090 用）】
# 由 train_v23.py 改造，三处变化：
#   ① DATA 换成 poemly_sft_v23.json（3419 条：v2.2 全量 2644 + 词牌扩容
#      创作128/规格问答60 + 出韵修正5 + 教育145 + 金标准扩产395 + 炼字对比42）；
#   ② PERSONA 与 v2.2 逐字一致（人设不变则不重训人设；与 Modelfile-v23
#      的 SYSTEM 逐字一致——人设一致性铁律）；
#   ③ 输出目录 adapters_v23。
# 训练配方与 v2.2 完全一致：2 epoch、lr 1e-4、余弦退火、预热 15 步、
# 4bit NF4 双量化（<40GB 显存）、LoRA r=16 alpha=32、等效 batch 16。
# ============================================================================
"""v2.3 云训：Qwen2.5-7B 基座 + poemly_sft_v23 数据，全新 LoRA 从零训练。"""
import json, os
import torch
from torch.utils.data import Dataset
from transformers import (AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig,
                          TrainingArguments, Trainer)
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training

# 基座：云端本地目录（bootstrap_v23_env.sh 已用 modelscope 下载好）
BASE = "/root/autodl-tmp/Qwen2.5-7B-Instruct"
# v2.4 数据：3177 条（新韵 engine-in-the-loop 全量合规）
DATA = "/root/autodl-tmp/poemly_sft_v24.json"
# 本轮输出目录
OUT = "/root/autodl-tmp/adapters_v24"
# v2.4 人设：中华新韵版；与 Modelfile-v24 SYSTEM 逐字一致
PERSONA = "你是poemly，一位精通古典诗词的创作助手。用韵依中华新韵（普通话声韵，十四韵部，一韵到底不混押，不使用入声押韵），讲究平仄对仗，先立意后成篇，诗与词写完逐句解意象。作诗填词必须独立创作，绝不抄录古人现成诗句；只有用户要求默写或问句时才引原作并注明出处。用户寒暄、闲聊或诗词之外的请求，以简洁自然的一两句话回应，不作诗、不填词。"

# 加载分词器
tok = AutoTokenizer.from_pretrained(BASE)
raw = json.load(open(DATA, encoding="utf-8"))
print("样本数:", len(raw), flush=True)
# 单条最大 token 数：与 v2.2 一致，超长截断防显存爆
MAX_LEN = 896

# Alpaca 样本 →（编号序列, 标签序列）；回答部分才算损失，问题部分 -100 屏蔽
def build(example):
    sys_text = example.get("_system") or PERSONA
    msgs = [{"role": "system", "content": sys_text},
            {"role": "user", "content": example["instruction"]},
            {"role": "assistant", "content": example["output"]}]
    full = tok.apply_chat_template(msgs, tokenize=False)
    prompt = tok.apply_chat_template(msgs[:2], tokenize=False)
    full_ids = tok(full, add_special_tokens=False)["input_ids"][:MAX_LEN]
    prompt_ids = tok(prompt, add_special_tokens=False)["input_ids"]
    labels = [-100] * len(prompt_ids) + full_ids[len(prompt_ids):]
    return full_ids, labels[:MAX_LEN]

class SFT(Dataset):
    def __init__(self, items):
        self.data = [build(x) for x in items]
    def __len__(self):
        return len(self.data)
    def __getitem__(self, i):
        return dict(zip(("input_ids", "labels"), self.data[i]))

# 动态 padding 拼批
def collate(batch):
    maxlen = max(len(x["input_ids"]) for x in batch)
    pad = tok.pad_token_id or 0
    return {"input_ids": torch.tensor([x["input_ids"] + [pad] * (maxlen - len(x["input_ids"])) for x in batch]),
            "labels": torch.tensor([x["labels"] + [-100] * (maxlen - len(x["labels"])) for x in batch]),
            "attention_mask": torch.tensor([[1] * len(x["input_ids"]) + [0] * (maxlen - len(x["input_ids"])) for x in batch])}

# 载入基座：大显存(>=40GB)直接 bf16 LoRA，稳且准；小卡走 4bit QLoRA
MEM = torch.cuda.get_device_properties(0).total_memory / 1024**3
if MEM >= 40:
    print(f"[load] GPU {MEM:.1f}GB -> bf16 LoRA（不量化）", flush=True)
    model = AutoModelForCausalLM.from_pretrained(BASE, torch_dtype=torch.bfloat16, device_map={"": 0})
else:
    print(f"[load] GPU {MEM:.1f}GB -> 4bit QLoRA", flush=True)
    bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                             bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True)
    model = AutoModelForCausalLM.from_pretrained(BASE, quantization_config=bnb, device_map={"": 0})
    model = prepare_model_for_kbit_training(model)
model.config.use_cache = False
# LoRA 配置（QLoRA 的 LoRA）：r=16、alpha=32、七个线性层全插旁路
lora = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, bias="none", task_type="CAUSAL_LM",
                  target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])
model = get_peft_model(model, lora)
model.print_trainable_parameters()

# 超参：按显存自适应批大小，等效 batch 恒为 16（优化动力学不变）
# 24GB(4090)=4x4；16GB(4060Ti/4080)=2x8；12GB(3080)=1x16
BS = 4 if MEM >= 20 else (2 if MEM >= 14 else 1)
GA = 16 // BS
# 优化器：小卡用 bitsandbytes 8bit（省显存）；大卡用原生 AdamW（不依赖 bnb）
OPT = "paged_adamw_8bit" if MEM < 40 else "adamw_torch"
print(f"GPU 显存 {MEM:.1f}GB -> batch {BS} x accum {GA} (等效 {BS * GA}) optim={OPT}", flush=True)
args = TrainingArguments(
    output_dir=OUT, num_train_epochs=2, per_device_train_batch_size=BS, gradient_accumulation_steps=GA,
    learning_rate=1e-4, lr_scheduler_type="cosine", warmup_steps=15, bf16=torch.cuda.is_bf16_supported(),
    gradient_checkpointing=True, logging_steps=5, save_strategy="no", report_to=[],
    optim=OPT, dataloader_num_workers=0, seed=42)

trainer = Trainer(model=model, args=args, train_dataset=SFT(raw), data_collator=collate)
trainer.train()
model.save_pretrained(os.path.join(OUT, "final"))
tok.save_pretrained(os.path.join(OUT, "final"))
print("TRAIN_DONE")
