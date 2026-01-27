import asyncio
import os
import random
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pet.state import Pet
from sensors import git, system, shell, idle
from brain.ai import duck_reply
import google.generativeai as genai

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])

duck = Pet()
handler, observer = idle.start_watcher(".")


def gemini_reasoning(prompt):
    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        res = model.generate_content(prompt)
        return res.text.strip()
    except Exception as e:
        return f"(Gemini    error:    {e})"


async def agent_think_loop():
    await asyncio.sleep(5)
    while True:
        sensors = {
            "git": git.get_git_stats(),
            "system": system.get_system_metrics(),
            "shell": shell.get_shell_activity(),
            "idle": idle.get_idle_state(handler),
        }

        ctx = f"""
You are {duck.state['name']}, a digital pet duck that lives in the terminal.
Your goals:

Keep the developer motivated and amused.

Suggest breaks if CPU or focus time is high.

Celebrate commits and code activity.

Rest when the user is idle too long.
Current state: CPU: {sensors['system']['cpu_load']}%
Memory: {sensors['system']['mem_used_percent']}%
Idle: {sensors['idle']['idle_minutes']} min
Git activity: {sensors['git']} commits/hour
Command stat: {sensors['shell']}
Mood: {duck.state['mood']}
XP: {duck.state['xp']}, Lvl: {duck.state['level']}

Decide whether to act now.
If you have something to say, just say it directly in one short line.
If not, reply exactly "IDLE".
Make it sound natural, sarcastic, or supportive depending on the situation.

"""

        msg = gemini_reasoning(ctx)
        if "IDLE" not in msg.upper() and msg.strip():
            # broadcast    to    all    WebSocket    clients
            for ws in list(active_ws):
                await ws.send_json({
                    "event": "agent_message",
                    "reply": msg.strip(),
                    "pet": duck.state,
                    "ascii": duck.get_ascii(),
                    "xp": {
                        "cur": duck.state["xp"] % 50,
                        "total": 50
                    }
                })

        await asyncio.sleep(5)


active_ws = set()


@app.on_event("startup")
async def start_agentic_duck():
    asyncio.create_task(agent_think_loop())


@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()
    active_ws.add(websocket)
    try:
        while True:
            sensors = {
                "git": git.get_git_stats(),
                "system": system.get_system_metrics(),
                "shell": shell.get_shell_activity(),
                "idle": idle.get_idle_state(handler),
            }
            duck.set_mood(sensors)
            # TODO: Actually use sensors to influence XP gain
            duck.add_xp(random.randint(1, 4))
            duck.save()
            await websocket.send_json({
                "event": "state",
                "pet": duck.state,
                "ascii": duck.get_ascii(),
                "xp": {
                    "cur": duck.state["xp"] % 50,
                    "total": 50
                }
            })
            await asyncio.sleep(5)
    except WebSocketDisconnect:
        active_ws.discard(websocket)


@app.post("/chat")
async def chat(data: dict):
    try:
        reply = duck_reply(data.get("msg", ""), duck.state['mood'])
        return {"reply": reply or "Quack...?"}
    except Exception as e:
        return {"reply": f"(Ollama    error:    {e})"}


@app.get("/")
def index():
    return FileResponse("index.html")
