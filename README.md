# rda
Rubber Duck Agent(rda) is an AI-powered coding companion that lives lives alongside your development environment.  

It watches your coding activity, system stats, and git commits — then reacts with real moods, evolution, and sarcastic commentary.

# Features
- Track coding activity via git commits, shell commands, idle time, CPU usage, files edited etc.
- Chat with the duck using Gemini
- Pet dialogue generation with Gemini
- Mood-based ASCII animations and messages
- Web dashboard with ASCII duck, XP bar and chat interface
- Insights from your shell history and git repositories (see below)
- XP & evolution system tied to actual activity
- Local JSON save of pet state

## Todo Features
- TTS with espeak
- Plugin for Neovim or VSCode that sync pet's state in a status bar
- Plugin system for custom behaviors

# Usage
## Recording
rda takes a reading of the machine every minute while it runs and keeps it in
`storage/rda.db`, along with the time and place of saves, prompts, commits and
crashes, since their own records expire. Shell and Firefox history are not
copied.

To record all day, start `./run` with your session. To record without the web
server, start this instead (it needs no packages, and running both is fine):
```sh
cd /path/to/rda && python -m sensors.record &
```

## Insights
rda reads the logs of the [90s](https://github.com/night0721/90s) shell, which
has the duration, exit code and directory of every command, then adds the git
state of your repositories, Neovim saves, Claude Code prompts, crash records and
Firefox history. The dashboard at
http://localhost:8000 then shows:

- What to act on: unpushed commits, forgotten changes, programs that keep
  crashing, dropped ssh sessions, and habits that cost you keystrokes
- Hands-on time per day and per project, next to commits and loose ends
- Which hours of the week you work
- Which commands fail most, and why
- Commands, web pages, commits and Claude prompts per hour, day or month
- CPU, memory, temperature and GPU over time, and which program was behind it

On a window of at least 1700x800 everything is on one screen. Smaller windows get
three tabs: Overview, Work and Graphs.

To get the last 30 days in the terminal instead:
```sh
python -m brain.insights
```

Hands-on time is an estimate. Every command start and finish, commit, save and
prompt counts as a sign of life, and the clock stops 15 minutes after the last
one. Parallel shells are not counted twice, and an editor left open overnight
counts for 15 minutes.

| File | Used for |
|------|----------|
| `~/.local/state/90s_runlog` | Commands, failures and time (required) |
| `~/.local/state/90s_cdhist` | Suggesting `j` queries that really resolve |
| `~/.rc` | Knowing what your aliases stand for |
| `~/.claude/history.jsonl` | When and where you prompted Claude Code, not what you wrote |
| `~/.local/state/nvim/undo` | When and where you last saved each file (needs `undofile`) |
| `coredumpctl` | Crashes, and whether a core dump is left to open |
| Firefox `places.sqlite` | Pages per day, and documentation you keep going back to |

These files are only read. Insights are worked out on your machine and are not
sent to Gemini. Page titles are only shown for documentation sites, and the
server only answers to `localhost`.

## Information
### XP System
Your actions directly affect the duck’s growth. XP is worked out from your history,
so what you do while rda is closed counts too:

| Event | XP Gain |
|-----|--------|
| Git commit | +5 |
| 10 shell commands | +2 |
| Hands-on minute | +1 |
| Coming back after 30 idle minutes | +1 |
| CPU spike handled (a calm minute after one above 60%) | +3 |

Level 2 takes 50 XP, and every level after it takes 50 more than the one before.
Hover over the XP bar to see what today brought in.

### Evolution System

| Level | Form | Description |
|------|------|------------|
| 1–4 | Apprentice | Cute newbie duck |
| 5–9 | Awakened | Smarter, sassier |
| 10+ | Elder | Enlightened quacker |

As the duck levels up:
- ASCII art changes
- Dialogue becomes more confident / sarcastic
- Agentic behavior becomes more frequent

### Agentic Behavior

Every 20–30 seconds, the duck:

- Observes current system state and activity
- Uses Gemini to reason about what’s happening
- Decides whether to:
  - Speak
  - Stay silent
  - Sleep
  - React emotionally

Example messages:

> "Idle 25 minutes? I was starting to think you forgot about me."
> "CPU spiked to 90%? Trying to cook me?"
> "Commit? Finally! I was getting bored watching you stare at that screen."

# Building
```sh
# Only if you do not use 90s: run this to start tracking your shell activity or add
# this to your rc file. It feeds the duck's mood, insights need 90s
export PROMPT_COMMAND='python3 -c "import sensors.shell as s; s.record_command_exec()"'
git clone https://github.com/night0721/rda
cd rda
python -m venv env
source env/bin/activate
pip install -r requirements.txt
# Set your GEMINI_API_KEY environment variable at "run" file (optional, lets the duck talk)
./run
```

# Contributions
Contributions are welcomed, feel free to open a pull request.

# License
This project is licensed under the GNU Public License v3.0. See [LICENSE](https://github.com/night0721/rda/blob/master/LICENSE) for more information.
