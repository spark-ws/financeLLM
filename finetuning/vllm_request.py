import requests
import sseclient

API_URL = "http://localhost:8000/v1/chat/completions"
MODEL_NAME = "qwen2-0.5b-lora-merged"  # replace if different

payload = {
    "model": MODEL_NAME,
    "stream": True,
    "messages": [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Explain LoRA in one sentence."},
    ],
    "max_tokens": 128,
    "temperature": 0.2,
}

# make the request with stream=True
with requests.post(API_URL, json=payload, stream=True) as resp:
    resp.raise_for_status()
    client = sseclient.SSEClient(resp)
    for event in client.events():
        if event.data == "[DONE]":
            break
        print(event.data)