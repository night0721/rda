import json
import os
import time
import random
from rich.console import Console
from rich.panel import Panel

console = Console()

SAVE_PATH = "storage/memory.json"
VERSION = 2  # XP was random before this

FORMS = {
    "happy": [
        r"""
   __
 __(o )>  Quack! I'm feeling great!
 \___)
""",
        r"""
    _
 __(o )>  Waddle waddle~
 \___)
""",
        r"""
   __
 __(o )>  Life is good and code runs!
 \___)
"""
    ],
    "excited": [
        r"""
   __
 __(O )>>>  LET’S GOOOO!
 \___)
""",
        r"""
   __
 __(o)>==>  Deploy time!!
 \___)
""",
        r"""
   __
 __(°)>🔥  I'm built different!
 \___)
"""
    ],
    "bored": [
        r"""
   _
 __( - )>  ...
 \___)
""",
        r"""
   __
 __( . )>  nothing’s happening…
 \___)
""",
        r"""
   __
 __( - )>  maybe time for a snack.
 \___)
"""
    ],
    "tired": [
        r"""
   __
 __( - )>  zzZz...
 \___)
""",
        r"""
   __
 __(~ )>  running on 1% caffeine
 \___)
""",
        r"""
   __
 __(x )>  so… sleepy…
 \___)
"""
    ],
    "focused": [
        r"""
   __
 __(• )>  compiling… stay still.
 \___)
""",
        r"""
   __
 __(•)>   one more function…
 \___)
""",
        r"""
   __
 __(•_•)>  almost done fixing this bug.
 \___)
"""
    ],
    "asleep": [
        r"""
   __
 __( - )>  zZz...
 \___)
""",
        r"""
   __
 __(– )>  goodnight world
 \___)
""",
        r"""
   __
 __(~ )>  dream.log writing...
 \___)
"""
    ]
}


def xp_for(level):
    """XP a level starts at. Each one takes 50 more than the one before."""
    return 25 * level * (level - 1)


class Pet:
    def __init__(self, name="Quackster"):
        self.state = {
            "version": VERSION,
            "name": name,
            "xp": 0,
            "level": 1,
            "form": "Apprentice",
            "mood": "neutral",
            "last_update": time.time(),
            "last_seen": time.time(),
        }
        self.load()

    # ---------------------- Level + XP ----------------------

    def set_xp(self, xp):
        # Hands-on time is an estimate that can shift, but a duck never shrinks
        self.state["xp"] = max(self.state["xp"], xp)
        new_level = self.state["level"]
        while self.state["xp"] >= xp_for(new_level + 1):
            new_level += 1
        leveled_up = new_level > self.state["level"]
        if leveled_up:
            self.state["level"] = new_level
            self.check_evolution()
            console.print(f"[yellow bold]⭐ Level up! Now lvl {new_level}![/yellow bold]")
        return leveled_up

    def xp_to_next(self):
        base = xp_for(self.state["level"])
        next_lv = xp_for(self.state["level"] + 1)
        return self.state["xp"] - base, next_lv - base

    def check_evolution(self):
        lvl = self.state["level"]
        if lvl >= 10:
            self.state["form"] = "Elder"
            console.print("[cyan]🦆 Your duck has reached Elder form![/cyan]")
        elif lvl >= 5:
            self.state["form"] = "Awakened"
            console.print("[magenta]✨ Your duck awakened to a stronger form!" +
                "[/magenta]")
        else:
            self.state["form"] = "Apprentice"

    # ---------------------- Mood logic ----------------------

    def set_mood(self, sensors):
        sys_load = sensors["system"]["cpu_load"]
        mem_used = sensors["system"]["mem_used_percent"]
        idle_mins = sensors["idle"]["idle_minutes"]
        cmds = sensors["shell"]["commands_last_10min"]
        has_diff = sensors["git"]["has_unstaged_changes"]

        if idle_mins > 30:
            mood = "asleep"
        elif sys_load > 6.0 or mem_used > 85:
            mood = "tired"
        elif cmds > 10 or has_diff:
            mood = random.choice(["excited", "focused"])
        elif idle_mins > 1:
            mood = "bored"
        else:
            mood = "happy"

        self.state["mood"] = mood
        return mood

    def get_ascii(self):
        mood = self.state.get("mood", "happy")
        if mood not in FORMS:
            mood = "happy"
        return random.choice(FORMS[mood])

    # ---------------------- Rendering ----------------------

    def render(self):
        os.system("clear")
        name = self.state["name"]
        form = self.state["form"]
        lvl = self.state["level"]
        mood = self.state["mood"]

        current, total = self.xp_to_next()
        bar_len = 20
        filled = int((current / total) * bar_len)
        bar = "█" * filled + "░" * (bar_len - filled)
        percent = int((current / total) * 100)

        ascii_art = FORMS.get(form, FORMS["Apprentice"]).get(mood, "(•_•)")

        console.print(Panel.fit(
            f"[bold yellow]🐤 {name}[/bold yellow] ({form} Lv.{lvl})\n"
            f"Mood: [bold cyan]{mood}[/bold cyan]\n\n"
            f"[green]{ascii_art}[/green]\n"
            f"[bold white]XP:[/bold white] {bar} [cyan]{percent}%[/cyan]\n",
            border_style="yellow",
            title="RubberDuckAgent",
            subtitle="Live coding companion"
        ))

    def get_render_panel(self, extra_msgs=None):
        name = self.state["name"]
        form = self.state["form"]
        lvl = self.state["level"]
        mood = self.state["mood"]

        cur, total = self.xp_to_next()
        bar_len = 20
        filled = int((cur / total) * bar_len) if total else 0
        bar = "█" * filled + "░" * (bar_len - filled)
        pct = int((cur / total) * 100) if total else 0
        ascii_art = FORMS.get(form, FORMS["Apprentice"]).get(mood, "(•_•)")

        log = "\n".join(extra_msgs or [])
        footer = "[dim]Type 'exit' or 'quit' to stop.[/dim]"

        content = (
            f"[bold yellow]🐤 {name}[/bold yellow] ({form} Lv.{lvl})\n"
            f"Mood: [bold cyan]{mood}[/bold cyan]\n\n"
            f"[green]{ascii_art}[/green]\n"
            f"[bold white]XP:[/bold white] {bar} [cyan]{pct}%[/cyan]\n"
            f"{log}\n{footer}"
        )
        return Panel.fit(content, border_style="yellow",
                         title="RubberDuckAgent",
                         subtitle="Live coding companion")
    # ---------------------- Save/Load ----------------------

    def save(self):
        os.makedirs(os.path.dirname(SAVE_PATH), exist_ok=True)
        with open(SAVE_PATH, "w") as f:
            json.dump(self.state, f, indent=2)

    def load(self):
        if os.path.exists(SAVE_PATH):
            try:
                with open(SAVE_PATH) as f:
                    saved = json.load(f)
                if saved.get("version", 1) < VERSION:
                    for key in ("xp", "level", "form"):
                        saved.pop(key, None)
                    saved["version"] = VERSION
                self.state.update(saved)
            except Exception:
                pass
        else:
            console.print("[bold green]🐣 A new duck is born![/bold green]")
