from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel
import torch, os

base_model = "../llms/Qwen2-0.5B-Instruct"
adapter = "./lora_results2/checkpoint-XXXX"  # replace with your checkpoint dir
out_dir = "./qwen2-0.5b-lora-merged"

# Load base and adapter
model = AutoModelForCausalLM.from_pretrained(base_model, torch_dtype=torch.float16)
model = PeftModel.from_pretrained(model, adapter)

# Merge LoRA weights into the base weights
merged = model.merge_and_unload()

# Save merged model + tokenizer
os.makedirs(out_dir, exist_ok=True)
merged.save_pretrained(out_dir, safe_serialization=True)
tok = AutoTokenizer.from_pretrained(base_model)
tok.save_pretrained(out_dir)