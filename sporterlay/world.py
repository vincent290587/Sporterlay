"""Power out to a virtual world (the Godot project in `world/godot`) over UDP.

Every tick (4 Hz) one JSON datagram goes to 127.0.0.1:<world_port>:
    {"v": 1, "power": 245, "mark": 2}
`power` is the raw trainer power in W (0 when stale or not pedaling). `mark` counts
the "mark this spot" presses (a Click button) since Sporterlay started, left out
while 0; the world saves a mark each time it goes up, so a lost datagram loses
nothing (the next one carries the same count). It's one way:
nothing comes back, and Sporterlay's own riding (ERG, gears, speed) doesn't change.
The world turns power into speed with its own physics. Sending to a port nobody
listens on is harmless: Sporterlay never depends on the world running.

`WorldProcess` starts the world from the tray with `--world=`, `--seed=` and `--port=`.
The program is `settings.world_program` if set, else the exported
`world/godot/build/SporterlayWorld.exe`, else a Godot 4 binary found in the usual
places and run with `--path world/godot`. A fresh checkout has no `.godot/` cache, so
the project is imported once first (headless), otherwise the window stays black.

The Unreal levels (`world/unreal`, keys `unreal:<level>`) run with `<map> -game -port=`:
`settings.world_unreal_program` if set, else a packaged `world/unreal/build/.../SporterlayWorld`,
else an Unreal editor (Epic's install on Windows, ~/UnrealEngine on Linux) given the
`.uproject`; the launcher's manifests say where Epic put each engine. Their seed is the one they were built from, so the tray's seed doesn't apply,
except for the Endless level, which is generated while riding and gets `-seed=`.
"""

from __future__ import annotations

import json
import logging
import os
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Optional

log = logging.getLogger(__name__)

_FRAME = re.compile(r"^\[[^\]]*\]\[\s*(\d+)\]")   # Unreal log lines: [time][frame]


class WorldLink:
    def __init__(self, port: int):
        self.addr = ("127.0.0.1", port)
        self._sock: Optional[socket.socket] = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setblocking(False)
        self.marks = 0
        log.info("Sending power to udp://%s:%d", *self.addr)

    def send(self, power: Optional[int]) -> None:
        if self._sock is None:
            return
        data = {"v": 1, "power": power or 0}
        if self.marks:
            data["mark"] = self.marks
        msg = json.dumps(data, separators=(",", ":")).encode()
        try:
            self._sock.sendto(msg, self.addr)
        except OSError as e:  # Windows: ICMP port unreachable from an earlier send, buffer full
            log.debug("World link send: %s", e)

    def mark(self) -> None:
        """Ask the world to mark the rider's spot (sent with the next tick)."""
        self.marks += 1

    def close(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None


# worlds offered in the tray (the world's `gallery` is a test bench, left out)
WORLDS = {"valley": "Valley", "riverlands": "Riverlands", "transylvania": "Transylvania", "canyon": "Canyon", "endless": "Endless", "giant": "Giant Wetland", "painted": "Painted Fields",
          "unreal:riverlands": "Riverlands (Unreal)", "unreal:transylvania": "Transylvania (Unreal)",
          "unreal:giant": "Giant Wetland (Unreal)", "unreal:endless": "Endless (Unreal)"}
UNREAL_MAPS = {"unreal:riverlands": "/Game/Riverlands/Riverlands", "unreal:transylvania": "/Game/Transylvania/Transylvania",
               "unreal:giant": "/Game/Giant/Giant", "unreal:endless": "/Game/Endless/Endless"}
UNREAL_SEEDED = {"unreal:endless"}   # generated while riding: the seed applies

PROJECT = Path(__file__).resolve().parent.parent / "world" / "godot"   # only in a source checkout
UNREAL = Path(__file__).resolve().parent.parent / "world" / "unreal"
UPROJECT = UNREAL / "SporterlayWorld" / "SporterlayWorld.uproject"


def is_unreal(world: str) -> bool:
    return world.startswith("unreal:")


def takes_seed(world: str) -> bool:
    return not is_unreal(world) or world in UNREAL_SEEDED


def worlds_for(unreal: bool) -> dict[str, str]:
    """The tray's worlds for one engine."""
    return {k: v for k, v in WORLDS.items() if is_unreal(k) == unreal}


def switch_engine(world: str, unreal: bool) -> str:
    """The same world on the other engine when it has one (riverlands <-> unreal:riverlands),
    else that engine's first world."""
    base = world.split(":", 1)[-1]
    twin = f"unreal:{base}" if unreal else base
    return twin if twin in WORLDS else next(iter(worlds_for(unreal)))


def is_unreal_editor(program: Path) -> bool:
    return program.name.lower().startswith("unrealeditor")


def find_unreal(configured: str) -> Optional[Path]:
    """The program for the Unreal levels: a packaged build, or an editor (run with the .uproject,
    -game), the engine version the project was built with first."""
    if configured and Path(configured).is_file():
        return Path(configured)
    exe = "SporterlayWorld.exe" if sys.platform == "win32" else "SporterlayWorld.sh"
    packaged = sorted((UNREAL / "build").glob(f"*/{exe}")) if (UNREAL / "build").is_dir() else []
    if packaged:
        return packaged[0]
    if not UPROJECT.is_file():
        return None
    try:
        want = json.loads(UPROJECT.read_text(encoding="utf-8")).get("EngineAssociation", "")
    except (OSError, ValueError):
        want = ""
    if sys.platform == "win32":
        roots = sorted(set(_epic_engines()) | set(Path(os.environ.get("ProgramFiles", "C:/Program Files"), "Epic Games").glob("UE_5.*")),
                       key=lambda r: (r.name != f"UE_{want}", r.name))
        found = [r / "Engine/Binaries/Win64/UnrealEditor.exe" for r in roots]
    else:
        found = [Path.home() / "UnrealEngine/Engine/Binaries/Linux/UnrealEditor"]
    return next((p for p in found if p.is_file()), None)


def _epic_engines() -> list[Path]:
    """Engines the Epic launcher installed, wherever they went (e.g. G:/Games/Epic/UE_5.9): its
    per-app manifests record the install folder."""
    manifests = Path(os.environ.get("ProgramData", "C:/ProgramData"), "Epic/EpicGamesLauncher/Data/Manifests")
    found = []
    for m in manifests.glob("*.item") if manifests.is_dir() else []:
        try:
            item = json.loads(m.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if str(item.get("AppName", "")).startswith("UE_") and item.get("InstallLocation"):
            found.append(Path(item["InstallLocation"]))
    return found


def program_for(world: str, settings) -> Optional[Path]:
    return find_unreal(settings.world_unreal_program) if is_unreal(world) else find_program(settings.world_program)


def _godot_candidates() -> list[Path]:
    home = Path.home()
    roots = [Path("C:/Tools/Godot"), home / "Downloads", home / "Desktop", home / "Apps",
             Path(os.environ.get("LOCALAPPDATA", home)) / "Programs", Path("C:/Program Files/Godot")]
    pats = ["Godot_v4*.exe", "*/Godot_v4*.exe"] if sys.platform == "win32" else ["Godot_v4*", "*/Godot_v4*"]
    found = []
    for r in roots:
        if r.is_dir():
            for pat in pats:
                found += [p for p in r.glob(pat) if p.is_file() and "console" not in p.name.lower()
                          and (sys.platform == "win32" or os.access(p, os.X_OK))]  # not the downloaded .zip
    found.sort(key=lambda p: p.name, reverse=True)   # newest version first
    return found


def is_godot(program: Path) -> bool:
    return program.name.lower().startswith("godot")


def find_program(configured: str) -> Optional[Path]:
    """The world program to run, or None. A Godot binary needs the project (`PROJECT`)."""
    if configured and Path(configured).is_file():
        return Path(configured)
    exported = PROJECT / "build" / ("SporterlayWorld.exe" if sys.platform == "win32" else "SporterlayWorld")
    if exported.is_file():
        return exported
    if (PROJECT / "project.godot").is_file():
        c = _godot_candidates()
        return c[0] if c else None
    return None


class WorldProcess:
    """The world program started from the tray. `status` is a short line for the menu."""

    def __init__(self, on_status: Callable[[str], None] = lambda _s: None):
        self._proc: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()
        self._on_status = on_status
        self.status = ""

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def start(self, program: Path, world: str, seed: int, port: int) -> None:
        self.stop()
        self.status = "Starting…"
        threading.Thread(target=self._start, args=(program, world, seed, port),
                         daemon=True, name="world-start").start()

    def _start(self, program: Path, world: str, seed: int, port: int) -> None:
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        argv = [str(program)]
        if is_unreal(world):
            if is_unreal_editor(program):
                argv.append(str(UPROJECT))
            argv += [UNREAL_MAPS[world], "-game", f"-port={port}"] + ([f"-seed={seed}"] if takes_seed(world) else [])
            proc = self._launch(argv, f"{WORLDS.get(world, world)}: starting Unreal")
            if proc is not None:
                logs = (UPROJECT.parent if is_unreal_editor(program) else program.parent / "SporterlayWorld") / "Saved" / "Logs"
                self._watch_unreal(proc, logs / "SporterlayWorld.log", WORLDS.get(world, world))
            return
        if is_godot(program):
            if not (PROJECT / "project.godot").is_file():
                return self._set("Godot needs the world/godot project (run from source)")
            argv += ["--path", str(PROJECT)]
            if not (PROJECT / ".godot").is_dir():
                self._set("Importing the world project (first start)…")
                log.info("World: importing %s", PROJECT)
                try:
                    subprocess.run(argv + ["--headless", "--import"], timeout=600, creationflags=flags,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except (OSError, subprocess.SubprocessError) as e:
                    return self._set(f"Import failed: {e}")
        argv += ["--", f"--world={world}", f"--seed={seed}", f"--port={port}"]
        self._launch(argv, f"{WORLDS.get(world, world)}, seed {seed}")

    def _launch(self, argv: list[str], status: str) -> Optional[subprocess.Popen]:
        log.info("World: starting %s", " ".join(argv))
        try:
            proc = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            self._set(f"Couldn't start: {e}")
            return None
        with self._lock:
            self._proc = proc
        self._set(status)
        return proc

    def _watch_unreal(self, proc: subprocess.Popen, path: Path, name: str) -> None:
        """Unreal draws nothing (a black, "not responding" window) until its first frame, and on a
        PC without its derived-data cache that takes many minutes of texture, mesh and shader
        builds. Reads its log while it starts and reports the stage every few seconds until a
        frame number other than 0 shows up (or the process ends)."""
        t0 = time.time()
        counts = {"textures": 0, "meshes": 0, "shaders": 0}
        stage, sent, pos, last = "starting", "", 0, 0.0
        while proc.poll() is None and self._proc is proc:
            try:
                fresh = path.stat().st_mtime >= t0 - 1   # Unreal renames the last run's log at start
            except OSError:
                fresh = False
            if fresh:
                try:
                    with open(path, "r", encoding="utf-8", errors="replace") as f:
                        if f.seek(0, 2) < pos:
                            pos = 0
                        f.seek(pos)
                        chunk = f.read()
                        pos = f.tell()
                except OSError:
                    chunk = ""
                for line in chunk.splitlines():
                    m = _FRAME.match(line)
                    if m and int(m.group(1)) > 0:
                        return self._set(f"{name} ready ({time.time() - t0:.0f} s)")
                    if "Building texture" in line:
                        counts["textures"] += 1
                    elif "LogStaticMesh: Building" in line or "NaniteAssemblyBuild" in line:
                        counts["meshes"] += 1
                    elif "Missing cached shadermap" in line:
                        counts["shaders"] += 1
                    elif "LogLoad: LoadMap:" in line:
                        stage = "loading the level"
                    elif "Load map complete" in line:
                        stage = "level loaded, preparing the first frame"
            built = ", ".join(f"{k} {v}" for k, v in counts.items() if v)
            status = f"{name}: {stage}" + (f" (preparing {built}; first start only)" if built else "")
            now = time.time()
            if status != sent or now - last > 4:   # the HUD flash lasts ~2 s: keep it up while busy
                sent, last = status, now
                self._set(f"{status}, {now - t0:.0f} s")
            time.sleep(2)
        if proc.poll() is not None and self._proc is proc:
            self._set(f"{name} closed (exit {proc.returncode})")

    def _set(self, status: str) -> None:
        self.status = status
        self._on_status(status)

    def stop(self) -> None:
        with self._lock:
            proc, self._proc = self._proc, None
        if proc is not None and proc.poll() is None:
            log.info("World: stopping")
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
        self.status = ""
