import requests
import json


def duck_reply(prompt, mood):
    """Query Ollama for a sarcastic rubber duck AI pet reply."""
    sys_prompt = f"""
    You are a sarcastic but helpful rubber duck AI pet,
    living at the user's terminal.
    Your current mood is {mood}. Keep responses under 2 sentences,
    but please try to help the user to debug their code.
    Respond briefly and with personality."
    """
    data = {
        "model": "phi3:mini",
        "prompt": f"{sys_prompt}\nUser: {prompt}\nDuck:",
        "stream": True
    }

    r = requests.post("http://localhost:11434/api/generate",
                      json=data, stream=True)
    reply = ""

    for line in r.iter_lines():
        # Skip empty lines
        if line:
            try:
                chunk = json.loads(line.decode('utf-8'))
                if 'response' in chunk:
                    reply += chunk['response']
                # Check if generation is done
                if chunk.get('done', False):
                    break
            except json.JSONDecodeError as e:
                print(f"Error decoding: {e}")
                continue

    return reply.strip()
