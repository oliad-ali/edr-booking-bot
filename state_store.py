import json
import os
import shutil
import sys

STATE_ROOT = "sessions"


def session_dir(session_id: str) -> str:
    safe = "".join(c for c in session_id if c.isalnum() or c in ("_", "-"))
    return os.path.join(STATE_ROOT, safe or "default")


def restore(session_id: str):
    src = session_dir(session_id)
    os.makedirs("work", exist_ok=True)
    if os.path.isdir(src):
        for name in os.listdir(src):
            s = os.path.join(src, name)
            d = os.path.join("work", name)
            if os.path.isdir(s):
                shutil.copytree(s, d, dirs_exist_ok=True)
            else:
                shutil.copy2(s, d)
    state_path = os.path.join("work", "state.json")
    if not os.path.exists(state_path):
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump({"session_id": session_id, "step": "init"}, f, indent=2)


def save(session_id: str):
    dst = session_dir(session_id)
    os.makedirs(dst, exist_ok=True)
    if os.path.isdir("work"):
        for name in os.listdir("work"):
            s = os.path.join("work", name)
            d = os.path.join(dst, name)
            if os.path.isdir(s):
                shutil.copytree(s, d, dirs_exist_ok=True)
            else:
                shutil.copy2(s, d)


if __name__ == "__main__":
    cmd = sys.argv[1]
    sid = sys.argv[2] if len(sys.argv) > 2 else "manual_run"
    if cmd == "restore":
        restore(sid)
    elif cmd == "save":
        save(sid)
