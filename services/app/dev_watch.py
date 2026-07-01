"""Dev-mode loop: regenerates gRPC stubs, then restarts grpc_server.py whenever
app/ or protos/ change. Full-process restart, not in-process reload -- gRPC
servers aren't designed to be torn down and rebuilt in-process the way Flask's
WSGI reloader handles it. If this proves flaky, `docker compose restart app`
is the fallback dev loop.

Uses PollingObserver, not the default inotify-based Observer: Docker Desktop's
bind-mount implementation (Windows/Mac) does not reliably propagate host-side
filesystem events into the container, so inotify-based watching silently misses
changes. Polling is slightly less efficient but actually works across platforms.
"""

import subprocess
import sys
import time
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers.polling import PollingObserver

ROOT = Path(__file__).resolve().parent  # /app in the dev container
PROTO_DIR = ROOT / "protos"
GENERATED_DIR = ROOT / "app" / "grpc_api" / "generated"
WATCH_DIRS = [ROOT / "app", PROTO_DIR]
DEBOUNCE_SECONDS = 0.5


def generate_stubs():
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    (GENERATED_DIR / "__init__.py").touch(exist_ok=True)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "grpc_tools.protoc",
            f"-I{PROTO_DIR}",
            f"--python_out={GENERATED_DIR}",
            f"--grpc_python_out={GENERATED_DIR}",
            str(PROTO_DIR / "app.proto"),
        ],
        check=True,
        cwd=ROOT,
    )


class RestartHandler(FileSystemEventHandler):
    def __init__(self):
        self.process = None
        self.last_restart = 0.0
        self.start()

    def start(self):
        if self.process:
            self.process.terminate()
            self.process.wait()
        generate_stubs()
        self.process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "debugpy",
                "--listen",
                "0.0.0.0:5678",
                "grpc_server.py",
            ],
            cwd=ROOT,
        )

    def on_any_event(self, event):
        if event.is_directory or not event.src_path.endswith((".py", ".proto")):
            return
        if Path(event.src_path).resolve().is_relative_to(GENERATED_DIR):
            return  # codegen writes here -- watching it would self-trigger forever
        now = time.time()
        if now - self.last_restart < DEBOUNCE_SECONDS:
            return
        self.last_restart = now
        print(
            f"[dev_watch] change detected ({event.src_path}), restarting grpc_server.py"
        )
        self.start()


def main():
    handler = RestartHandler()
    observer = PollingObserver(timeout=1)
    for path in WATCH_DIRS:
        observer.schedule(handler, str(path), recursive=True)
    observer.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()
    if handler.process:
        handler.process.terminate()


if __name__ == "__main__":
    main()
