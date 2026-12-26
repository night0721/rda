"""Record the machine once a minute.

The web server does this while it runs. To record without it, start
`python -m sensors.record` with your session. Both at once is fine.
"""
import time

from sensors import signs, store, system


class Recorder:
    def __init__(self):
        self.meter = system.Meter()

    def tick(self):
        try:
            store.add_sample(time.time(), self.meter.read())
            store.remember("save", signs.nvim_saves())
            store.remember("prompt", signs.claude_prompts())
        except Exception as e:  # a bad minute must not end the recording
            print(f"Could not record this minute: {e}")


def until_next_minute():
    return 60 - time.time() % 60


if __name__ == "__main__":
    recorder = Recorder()
    try:
        while True:
            time.sleep(until_next_minute())
            recorder.tick()
    except KeyboardInterrupt:
        pass
