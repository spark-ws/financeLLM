# to execute the script: torchrun --nproc_per_node=4 lora_multiple_gpus.py
from datasets import Dataset
from transformers import AutoTokenizer, AutoModelForCausalLM, DataCollatorForSeq2Seq, TrainingArguments, Trainer
import pandas as pd
import os
# Note: CUDA_VISIBLE_DEVICES is handled by torchrun launcher for multi-GPU training
# Remove the line below to allow torchrun to manage GPU visibility
# os.environ['CUDA_VISIBLE_DEVICES']='0'

# Load the tokenizer
# df = pd.read_json('../alpaca_data/shibing-642/alpaca_gpt4_data_zh.json')
data_path = "../alpaca_data/finance-alpaca/Cleaned_date.json"
if not os.path.exists(data_path):
    raise FileNotFoundError(f"Dataset not found: {data_path}")
df = pd.read_json(data_path)
# df = pd.read_json('../alpaca_data/smart_home/micro_sample.json')
ds = Dataset.from_pandas(df)

llm_path = "../llms/Qwen2-1.5B-Instruct/"
# tokenizer = AutoTokenizer.from_pretrained(llm_path, device_map="cuda:0")
tokenizer = AutoTokenizer.from_pretrained(llm_path)

print(tokenizer.pad_token)

def process_func(example):
    MAX_LENGTH = 256
    input_ids, attention_mask, labels = [], [], [] #输入id，注意力掩码，标签
    instruction = tokenizer("\n".join(['Human: ' + example['instruction'], example['input']]).strip() + "\n\nAssistant:", add_special_tokens=False)
    response = tokenizer(example['output'] + tokenizer.eos_token, add_special_tokens=False)
    
    input_ids = instruction['input_ids'] + response['input_ids']
    attention_mask = instruction['attention_mask'] + response['attention_mask']
    labels = [-100] * len(instruction['attention_mask']) + response['input_ids']
    
    
    if len(input_ids) > MAX_LENGTH:
        input_ids = input_ids[:MAX_LENGTH]
        attention_mask = attention_mask[:MAX_LENGTH]
        labels = labels[:MAX_LENGTH]
    
    pad_len = MAX_LENGTH - len(input_ids) 
    
    if pad_len > 0: ## 对token补全
        input_ids += [tokenizer.pad_token_id] * pad_len
        attention_mask += [0] * pad_len
        labels += [-100] * pad_len
    return {'input_ids': input_ids, 'attention_mask': attention_mask, 'labels': labels}
    

import time
start = time.time()
if tokenizer.pad_token is None:
    tokenizer.pad_token = tokenizer.eos_token
tokenized_ds = ds.map(process_func, remove_columns = ds.column_names)
end = time.time()
print(f'Time spent on tokenization mapping: {end - start} sec')

# model = AutoModelForCausalLM.from_pretrained(llm_path, device_map='cuda:0', torch_dtype=torch.float16)
# model = AutoModelForCausalLM.from_pretrained(llm_path)
model = AutoModelForCausalLM.from_pretrained(llm_path)
model.config.use_cache = False

from peft import LoraConfig, get_peft_model, TaskType

lora_config = LoraConfig(
    task_type=TaskType.CAUSAL_LM,
    r=8,
    lora_alpha=32,
    lora_dropout=0.1,
    target_modules=[
        "q_proj", "k_proj", "v_proj",
        "o_proj",
        "gate_proj", "up_proj", "down_proj"
    ],
    bias="none",
)

model = get_peft_model(model, lora_config)

print('---------Trainable Parameters-------------')
model.print_trainable_parameters()
model.enable_input_require_grads()

args = TrainingArguments(
    output_dir="./lora_finance",
    per_device_train_batch_size=1,
    gradient_accumulation_steps=8,
    fp16=True,
    num_train_epochs=3,
    gradient_checkpointing=True,
    no_cuda=False,
    report_to="none",
    ddp_find_unused_parameters=False,  # Essential for LoRA/PEFT models in multi-GPU training, ws: 核心就是这里
)

# args = TrainingArguments(
#     output_dir='./lora_results',
#     per_device_train_batch_size=1,
#     gradient_accumulation_steps=2,
#     logging_steps=10,
#     num_train_epochs=1,
#     fp16=True,
#     gradient_checkpointing=True, 
#     ddp_find_unused_parameters=False,
# )

from transformers import DataCollatorForLanguageModeling
data_collator = DataCollatorForLanguageModeling(
    tokenizer=tokenizer,
    mlm=False
)

from transformers import TrainerCallback

class LossPrinterCallback(TrainerCallback):
    def on_log(self, args, state, control, logs=None, **kwargs):
        if logs is not None and "loss" in logs:
            print(f"[step {state.global_step}] loss = {logs['loss']:.4f}")

trainer = Trainer(
    model=model,
    args=args,
    train_dataset=tokenized_ds,
    data_collator=data_collator,
    callbacks=[LossPrinterCallback()],
)

trainer.train()
