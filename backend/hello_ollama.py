
import requests

url = "http://localhost:11434/api/chat"

payload = {
    "model": "qwen3.5:2b",
    "messages": [
        {
            "role": "user",
            "content": "Explain what Django REST Framework is in simple words."
        }
    ],
    "stream": False
}

response = requests.post(url, json=payload)

data = response.json()

print(data["message"]["content"])
