import os

from google import genai
from google.genai import types

MODEL = "gemini-3.5-flash-lite"

_client = None


def available():
    return bool(os.getenv("GEMINI_API_KEY"))


def ask(contents, system=None):
    global _client
    if _client is None:
        _client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    res = _client.models.generate_content(
        model=MODEL, contents=contents,
        config=types.GenerateContentConfig(system_instruction=system))
    return (res.text or "").strip()


def duck_reply(prompt, mood, history=()):
    """Answer as the duck. history is [{"role": "user"|"duck", "text": ...}]."""
    system = (
        "You are a sarcastic but helpful rubber duck living in the user's "
        f"terminal. Your current mood is {mood}. Help the user debug: ask the "
        "one question that would narrow the problem down, or point at the "
        "likely cause when it is clear. Keep it under 3 sentences.")
    turns = [types.Content(role="user" if t["role"] == "user" else "model",
                           parts=[types.Part(text=t["text"])])
             for t in (*history, {"role": "user", "text": prompt})]
    return ask(turns, system)
