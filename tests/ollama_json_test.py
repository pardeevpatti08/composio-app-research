import json
import os
import re
import ollama


def extract_json(text: str):
    cleaned = text.strip()
    if cleaned.startswith('```'):
        cleaned = re.sub(r'^```(?:json)?\s*', '', cleaned)
        cleaned = re.sub(r'\s*```$', '', cleaned)
    match = re.search(r'\{.*\}', cleaned, re.S)
    if match:
        cleaned = match.group(0)
    else:
        match = re.search(r'\[.*\]', cleaned, re.S)
        if match:
            cleaned = match.group(0)
    return json.loads(cleaned)

if __name__ == '__main__':
    client = ollama.Client()
    prompt = 'Return ONLY valid JSON for this schema: {"name": "string"}'
    response = client.chat(model='llama3.2:latest', messages=[{'role':'user','content':prompt}])
    content = response.get('message', {}).get('content', '')
    print(content)
    try:
        print(extract_json(content))
    except Exception as exc:
        print(type(exc).__name__, exc)
