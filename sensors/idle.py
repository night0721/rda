import time
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler


class FileWatcher(FileSystemEventHandler):
    def __init__(self):
        self.last_change = time.time()

    def on_any_event(self, event):
        if not event.is_directory:
            if not event.src_path.endswith(('.json', '.log')):
                self.last_change = time.time()


def start_watcher(path="."):
    handler = FileWatcher()
    observer = Observer()
    observer.schedule(handler, path=path, recursive=True)
    observer.start()
    return handler, observer


def get_idle_state(handler, last_command=0):
    last_active = max(handler.last_change, last_command)
    idle_minutes = (time.time() - last_active) / 60
    return {
        "idle_minutes": round(idle_minutes, 2),
        "status": "active" if idle_minutes < 2 else "idle"
        if idle_minutes < 20 else "asleep"
    }
