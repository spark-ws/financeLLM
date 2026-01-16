# Fine-tuning Guide

This directory contains scripts for fine-tuning language models using LoRA (Low-Rank Adaptation) and serving them with vLLM.

## Overview

The fine-tuning workflow consists of three main steps:

1. **Training**: Fine-tune a base model using LoRA on your dataset
2. **Merging**: Merge the LoRA adapter weights into the base model
3. **Serving**: Serve the merged model using vLLM for inference

## Files

### `lora_multiple_gpus.py`
Multi-GPU LoRA fine-tuning script using PyTorch's `torchrun` for distributed training.

**Features:**
- Supports multi-GPU training with tensor parallelism
- Uses Qwen2 models as base models
- Processes Alpaca-format datasets
- Configurable LoRA parameters (rank, alpha, dropout)
- Gradient checkpointing for memory efficiency

**Usage:**
```bash
# Train on 4 GPUs
torchrun --nproc_per_node=4 lora_multiple_gpus.py
```

**Configuration:**
- Dataset path: `../alpaca_data/finance-alpaca/Cleaned_date.json`
- Base model: `../llms/Qwen2-1.5B-Instruct/`
- Output directory: `./lora_finance`
- LoRA rank: 8, alpha: 32, dropout: 0.1
- Training epochs: 3
- Batch size: 1 per device, gradient accumulation: 8

**Important Notes:**
- Set `ddp_find_unused_parameters=False` for LoRA/PEFT models in multi-GPU training
- The script automatically handles tokenization and data collation
- Training progress and loss are printed during training

### `merge_checkpoint.py`
Merges LoRA adapter weights into the base model to create a standalone model.

**Usage:**
1. Update the paths in the script:
   - `base_model`: Path to the base model (e.g., `../llms/Qwen2-0.5B-Instruct`)
   - `adapter`: Path to the LoRA checkpoint directory (e.g., `./lora_results2/checkpoint-XXXX`)
   - `out_dir`: Output directory for the merged model

2. Run the script:
```bash
python merge_checkpoint.py
```

**What it does:**
- Loads the base model and LoRA adapter
- Merges the adapter weights into the base model
- Saves the merged model and tokenizer to the output directory
- The merged model can be used without the PEFT library

### `vllm_serve.sh`
Bash script to serve a merged model using vLLM with tensor parallelism.

**Usage:**
1. Update the model path in the script to point to your merged model
2. Adjust `--tensor-parallel-size` based on your GPU count
3. Run:
```bash
bash vllm_serve.sh
```

**Configuration:**
- Model path: `/home/goolton/G/ws/Ravine/finetune/qwen0.5_tuning/qwen2-0.5b-lora-merged`
- Tensor parallel size: 2 (for 2 GPUs)
- Port: 8000

The server will start and listen on `http://localhost:8000`

### `vllm_request.py`
Test script to make streaming requests to the vLLM server.

**Usage:**
1. Ensure the vLLM server is running (see `vllm_serve.sh`)
2. Update `MODEL_NAME` if your model name differs
3. Run:
```bash
python vllm_request.py
```

**Features:**
- Streaming response support using SSE (Server-Sent Events)
- Configurable temperature and max tokens
- Displays response chunks as they arrive

## Workflow Example

### Step 1: Prepare Dataset
Ensure your dataset is in Alpaca format (JSON with `instruction`, `input`, `output` fields) and placed at:
```
../alpaca_data/finance-alpaca/Cleaned_date.json
```

### Step 2: Train LoRA Adapter
```bash
# Train on 4 GPUs
torchrun --nproc_per_node=4 lora_multiple_gpus.py
```

This will create checkpoints in `./lora_finance/checkpoint-XXXX/`

### Step 3: Merge Adapter
Edit `merge_checkpoint.py` to set:
- `base_model`: Your base model path
- `adapter`: Path to the checkpoint (e.g., `./lora_finance/checkpoint-1000`)
- `out_dir`: Where to save the merged model

Then run:
```bash
python merge_checkpoint.py
```

### Step 4: Serve Model
Edit `vllm_serve.sh` to point to your merged model, then:
```bash
bash vllm_serve.sh
```

### Step 5: Test the Server
```bash
python vllm_request.py
```

## Requirements

- PyTorch with CUDA support
- transformers
- peft
- datasets
- pandas
- vllm (for serving)
- requests
- sseclient (for streaming requests)

## Tips

1. **Memory Optimization**: Use gradient checkpointing and smaller batch sizes if you run out of memory
2. **Multi-GPU Training**: Always use `torchrun` for distributed training, not manual CUDA_VISIBLE_DEVICES
3. **Checkpoint Selection**: Choose the best checkpoint based on validation loss, not necessarily the last one
4. **Model Size**: Larger models require more GPU memory; adjust tensor parallel size accordingly
5. **Dataset Format**: Ensure your dataset follows the Alpaca format for compatibility

## Troubleshooting

- **Out of Memory**: Reduce `per_device_train_batch_size` or increase `gradient_accumulation_steps`
- **Multi-GPU Issues**: Ensure `ddp_find_unused_parameters=False` is set in TrainingArguments
- **Tokenization Errors**: Check that your dataset has the required fields (`instruction`, `input`, `output`)
- **vLLM Server Won't Start**: Verify the model path and that you have enough GPU memory
