#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Gotchi TTY — terminal Tamagotchi with kaomoji faces
# Single file, no external deps. Windows/Linux/macOS.
# Controls: [F]eed  [P]lay  [S]leep/Wake  [C]lean  [Q]uit

import json
import os
import sys
import time
from datetime import datetime, timedelta

STATE_FILE = os.path.join(os.path.dirname(__file__), "gotchi_state.json")
UPDATE_HZ = 5
SAVE_INTERVAL = 30  # seconds

DEFAULT_STATE = {
    "name": "Dot",
    "born_at": datetime.utcnow().isoformat(),
    "last_seen": datetime.utcnow().isoformat(),
    "hunger": 60,     # 0-100 (higher is fuller)
    "energy": 60,     # 0-100
    "happiness": 60,  # 0-100
    "dirty": 0,       # 0-100 (higher is dirtier)
    "asleep": False,
}

RATES_PER_MIN = {
    "hunger": -2,
    "energy": -1,
    "happiness": -1,
    "dirty": +1,
}

ACTIONS = {
    "feed": {"hunger": +30, "dirty": +10},
    "play": {"happiness": +25, "energy": -10, "hunger": -5},
    "sleep_toggle": {},
    "clean": {"dirty": -50},
}

# Kaomoji faces (as requested)
KAOMOJI = {
    "happy": "(＾▽＾)",
    "content": "(＾‿＾)",
    "neutral": "(・_・)",
    "hungry": "(｡･﹏･｡)",
    "dirty": "(￣︿￣)",
    "tired": "(－‿－) zZ",
    "sleep": "(˘︶˘).｡oO zZ",
    "sad": "(；︿；)",
}

# ANSI helpers
ANSI_CLEAR = "[2J"
ANSI_HOME = "[H"
ANSI_HIDE = "[?25l"
ANSI_SHOW = "[?25h"

clamp = lambda v, lo=0, hi=100: max(lo, min(hi, int(v)))


def load_state():
    if not os.path.exists(STATE_FILE):
        return DEFAULT_STATE.copy()
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return DEFAULT_STATE.copy()
    s = DEFAULT_STATE.copy()
    s.update(data)
    return s


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


def apply_offline_decay(state):
    try:
        last = datetime.fromisoformat(state.get("last_seen"))
    except Exception:
        last = datetime.utcnow()
    now = datetime.utcnow()
    mins = max(0, int((now - last).total_seconds() // 60))
    if mins:
        for _ in range(mins):
            for k, r in RATES_PER_MIN.items():
                state[k] = clamp(state.get(k, 50) + r)
            if state.get("asleep"):
                state["energy"] = clamp(state["energy"] + 2)
                state["happiness"] = clamp(state["happiness"] - 1)
        state["last_seen"] = now.isoformat()
    return state


# --- Cross‑platform nonblocking key input ---
if os.name == "nt":
    import msvcrt

    def read_key_nonblocking():
        if msvcrt.kbhit():
            ch = msvcrt.getwch()
            return ch
        return None

    # Enable ANSI on newer Windows terminals
    try:
        os.system("")
    except Exception:
        pass
else:
    import termios
    import tty
    import select

    class RawTerminal:
        def __enter__(self):
            self.fd = sys.stdin.fileno()
            self.old = termios.tcgetattr(self.fd)
            tty.setcbreak(self.fd)
            return self
        def __exit__(self, *exc):
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)

    def read_key_nonblocking():
        dr, _, _ = select.select([sys.stdin], [], [], 0)
        if dr:
            return sys.stdin.read(1)
        return None


# Simple fallback context for Windows
class NullContext:
    def __enter__(self):
        return self
    def __exit__(self, *exc):
        return False


def mood_face(s):
    if s.get("asleep"):
        return KAOMOJI["sleep"]
    mood = s["happiness"] - s["dirty"]//2 - (100 - s["hunger"])//2 - (50 - s["energy"])//2
    if s["hunger"] < 25:
        return KAOMOJI["hungry"]
    if s["dirty"] > 75:
        return KAOMOJI["dirty"]
    if s["energy"] < 25:
        return KAOMOJI["tired"]
    if mood > 40:
        return KAOMOJI["happy"]
    if mood > 15:
        return KAOMOJI["content"]
    if mood > -10:
        return KAOMOJI["neutral"]
    return KAOMOJI["sad"]


def bar(label, value, width=24):
    v = clamp(value)
    filled = int(v / 100 * width)
    empty = width - filled
    return f"{label:>8}: [" + ("#" * filled) + ("-" * empty) + f"] {v:3d}"


def draw(state, msg=None):
    face = mood_face(state)
    lines = []
    lines.append("┌" + ("─" * 56) + "┐")
    title = f" STAAKS — {state['name']} "
    lines.append("│" + title.center(56) + "│")
    lines.append("├" + ("─" * 56) + "┤")
    lines.append("│" + face.center(56) + "│")
    lines.append("├" + ("─" * 56) + "┤")
    lines.append("│" + bar("Full", state["hunger"]).ljust(56) + "│")
    lines.append("│" + bar("Energy", state["energy"]).ljust(56) + "│")
    lines.append("│" + bar("Happy", state["happiness"]).ljust(56) + "│")
    lines.append("│" + bar("Dirty", state["dirty"]).ljust(56) + "│")
    lines.append("├" + ("─" * 56) + "┤")
    help_line = "[F]eed [P]lay [S]leep/Wake [C]lean  [Q]uit"
    lines.append("│" + help_line.center(56) + "│")
    if msg:
        lines.append("├" + ("─" * 56) + "┤")
        lines.append("│" + msg.center(56) + "│")
    lines.append("└" + ("─" * 56) + "┘")
    out = "\n".join(lines)
    sys.stdout.write(ANSI_HOME + ANSI_CLEAR + ANSI_HIDE + out)
    sys.stdout.flush()


def tick_sim(state):
    now = datetime.utcnow()
    try:
        last = datetime.fromisoformat(state.get("last_seen"))
    except Exception:
        last = now
    if (now - last) >= timedelta(minutes=1):
        for k, r in RATES_PER_MIN.items():
            state[k] = clamp(state.get(k, 50) + r)
        if state.get("asleep"):
            state["energy"] = clamp(state["energy"] + 2)
            state["happiness"] = clamp(state["happiness"] - 1)
        state["last_seen"] = now.isoformat()

    if state["hunger"] < 30 or state["dirty"] > 70:
        state["happiness"] = clamp(state["happiness"] - 1)

    if state.get("asleep") and state["energy"] > 85:
        state["asleep"] = False


def main():
    state = apply_offline_decay(load_state())
    last_save = time.time()
    toast = None

    ctx = RawTerminal() if os.name != "nt" else NullContext()
    try:
        with ctx:
            sys.stdout.write(ANSI_CLEAR + ANSI_HOME + ANSI_HIDE)
            while True:
                tick_sim(state)
                draw(state, toast)
                toast = None

                ch = read_key_nonblocking()
                if ch:
                    k = ch.lower()
                    if k == "q":
                        break
                    elif k == "f":
                        if state.get("asleep"):
                            toast = "Too sleepy to eat…"
                        else:
                            for a, v in ACTIONS["feed"].items():
                                state[a] = clamp(state[a] + v)
                            toast = "Nom nom!"
                    elif k == "p":
                        if state.get("asleep"):
                            toast = "Shh… sleeping"
                        else:
                            for a, v in ACTIONS["play"].items():
                                state[a] = clamp(state[a] + v)
                            toast = "That was fun!"
                    elif k == "s":
                        state["asleep"] = not state.get("asleep")
                        toast = "Zzz…" if state["asleep"] else "Woke up!"
                    elif k == "c":
                        for a, v in ACTIONS["clean"].items():
                            state[a] = clamp(state[a] + v)
                        toast = "All clean!"

                if time.time() - last_save > SAVE_INTERVAL:
                    try:
                        save_state(state)
                        last_save = time.time()
                    except Exception:
                        pass

                time.sleep(1 / UPDATE_HZ)
    finally:
        try:
            save_state(state)
        except Exception:
            pass
        sys.stdout.write(ANSI_SHOW + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stdout.write(ANSI_SHOW + "\n")
        sys.stdout.flush()
