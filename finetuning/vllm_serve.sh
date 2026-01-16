#!/bin/bash
vllm serve /home/goolton/G/ws/Ravine/finetune/qwen0.5_tuning/qwen2-0.5b-lora-merged \
  --tensor-parallel-size 2 --port 8000