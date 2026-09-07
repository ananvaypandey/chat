import requests
from voka.config.settings import MODEL_NAME, OLLAMA_URL
from voka.llm.response import clean_response


def generate_response(prompt: str) -> str:
    response = requests.post(OLLAMA_URL, json={"model": MODEL_NAME, "prompt": prompt, "stream": False}, timeout=120)
    response.raise_for_status()
    return clean_response(response.json()["response"])
