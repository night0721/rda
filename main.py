import asyncio
import os
import random
from typing import Literal
from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from pet.state import Pet
from sensors import git, system, shell, idle, record
from brain import ai
from brain.insights import report

app = FastAPI()
# The dashboard shows your shell history, so other websites must not read it:
# no CORS, and only answer to local names.
app.add_middleware(TrustedHostMiddleware,
                   allowed_hosts=["localhost", "127.0.0.1"])

duck = Pet()
handler, observer = idle.start_watcher(".")


def read_sensors():
    activity = shell.get_shell_activity()
    return {
        "git": git.get_git_stats(),
        "system": system.get_system_metrics(),
        "shell": activity,
        "idle": idle.get_idle_state(handler, activity["last_command"]),
    }


async def agent_think_loop():
    while True:
        await asyncio.sleep(30)
        if not active_ws:
            continue  # nobody is watching, so do not spend a request
        sensors = await asyncio.to_thread(read_sensors)

        ctx = f"""
You are {duck.state['name']}, a digital pet duck that lives in the terminal.
Your goals:

Keep the developer motivated and amused.

Suggest breaks if CPU or focus time is high.

Celebrate commits and code activity.

Rest when the user is idle too long.
Current state: CPU load average: {sensors['system']['cpu_load']} on {os.cpu_count()} cores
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

        try:
            msg = await asyncio.to_thread(ai.ask, ctx)
        except Exception as e:
            print(f"Gemini error: {e}")
            continue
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


active_ws = set()


async def record_loop():
    recorder = record.Recorder()
    while True:
        await asyncio.sleep(record.until_next_minute())
        await asyncio.to_thread(recorder.tick)


tasks = set()


@app.on_event("startup")
async def start_loops():
    # asyncio only keeps weak references to tasks, so hold on to them
    tasks.add(asyncio.create_task(record_loop()))
    if ai.available():
        tasks.add(asyncio.create_task(agent_think_loop()))


@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()
    active_ws.add(websocket)
    try:
        while True:
            sensors = await asyncio.to_thread(read_sensors)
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


class Turn(BaseModel):
    role: Literal["user", "duck"]
    text: str


class Message(BaseModel):
    msg: str
    history: list[Turn] = []


@app.post("/chat")
async def chat(data: Message):
    if not ai.available():
        return {"reply": "I need a Gemini key to talk back. Set GEMINI_API_KEY "
                         "in the run file and restart me."}
    try:
        reply = await asyncio.to_thread(
            ai.duck_reply, data.msg, duck.state["mood"],
            [turn.model_dump() for turn in data.history[-12:]])
        return {"reply": reply or "Quack...?", "ok": True}
    except Exception as e:
        print(f"Gemini error: {e}")
        return {"reply": "Gemini did not answer. The terminal running rda has "
                         "the reason."}


@app.get("/api/insights")
def insights(days: int = Query(30, ge=0, le=3650)):
    return report(days)


@app.get("/")
def index():
    return FileResponse("index.html")
