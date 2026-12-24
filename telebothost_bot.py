import json
import os
import re
import requests

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
GITHUB_TOKEN = os.environ["GITHUB_TOKEN"]
GITHUB_REPO = os.environ["GITHUB_REPO"]
WORKFLOW_FILE = os.environ.get("WORKFLOW_FILE", "edr-step-worker.yml")
DEFAULT_REF = os.environ.get("GITHUB_REF_NAME", "main")

TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}"
STATE_FILE = "tbh_sessions.json"


def load_sessions() -> dict:
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_sessions(data: dict):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def send_msg(chat_id: int, text: str, buttons=None):
    payload = {"chat_id": chat_id, "text": text}
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": buttons}
    requests.post(f"{TG_API}/sendMessage", json=payload, timeout=20)


def answer_callback(callback_id: str, text: str = ""):
    requests.post(f"{TG_API}/answerCallbackQuery", json={"callback_query_id": callback_id, "text": text}, timeout=15)


def dispatch_workflow(inputs: dict):
    url = f"https://api.github.com/repos/{GITHUB_REPO}/actions/workflows/{WORKFLOW_FILE}/dispatches"
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
    }
    clean_inputs = {k: "" if v is None else str(v) for k, v in inputs.items()}
    r = requests.post(url, headers=headers, json={"ref": DEFAULT_REF, "inputs": clean_inputs}, timeout=25)
    if r.status_code >= 300:
        raise RuntimeError(f"GitHub dispatch failed ({r.status_code}): {r.text}")


def handle_update(upd: dict):
    sessions = load_sessions()

    if "callback_query" in upd:
        cq = upd["callback_query"]
        chat_id = cq["message"]["chat"]["id"]
        data = cq.get("data", "")
        answer_callback(cq["id"], "Working...")
        s = sessions.setdefault(str(chat_id), {"session_id": f"tg_{chat_id}"})

        if data in ("route:ADM_DIR", "route:DIR_ADM"):
            route = data.split(":", 1)[1]
            s["route"] = route
            s["state"] = "WAIT_DATE"
            save_sessions(sessions)
            dispatch_workflow({
                "session_id": s["session_id"],
                "chat_id": str(chat_id),
                "step": "scan_dates",
                "route": route,
            })
            send_msg(chat_id, "Scanning available dates... reply with date YYYY-MM-DD once screenshot arrives.")

        elif data.startswith("class:"):
            coach_class = data.split(":", 1)[1]
            s["coach_class"] = coach_class
            if coach_class in ("Economy Bed", "VIP Bed"):
                s["state"] = "WAIT_BERTH"
                save_sessions(sessions)
                send_msg(
                    chat_id,
                    "Select berth preference:",
                    [[
                        {"text": "Upper", "callback_data": "berth:Upper"},
                        {"text": "Middle", "callback_data": "berth:Middle"},
                        {"text": "Lower", "callback_data": "berth:Lower"},
                    ]],
                )
            else:
                s["berth_pref"] = ""
                s["state"] = "WAIT_FAN"
                save_sessions(sessions)
                send_msg(chat_id, "Enter your 16-digit Fayda FAN/FCN number:")

        elif data.startswith("berth:"):
            s["berth_pref"] = data.split(":", 1)[1]
            s["state"] = "WAIT_FAN"
            save_sessions(sessions)
            send_msg(chat_id, "Enter your 16-digit Fayda FAN/FCN number:")
        return

    msg = upd.get("message")
    if not msg:
        return
    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()
    s = sessions.setdefault(str(chat_id), {"session_id": f"tg_{chat_id}"})

    if text == "/book":
        s["state"] = "WAIT_ROUTE"
        save_sessions(sessions)
        send_msg(
            chat_id,
            "Which way do you want to travel?",
            [[
                {"text": "Adama → Dire Dawa", "callback_data": "route:ADM_DIR"},
                {"text": "Dire Dawa → Adama", "callback_data": "route:DIR_ADM"},
            ]],
        )
        return

    state = s.get("state")
    if state == "WAIT_DATE" and re.fullmatch(r"202\d-\d{2}-\d{2}", text):
        s["travel_date"] = text
        s["state"] = "WAIT_CLASS"
        save_sessions(sessions)
        send_msg(
            chat_id,
            f"Date {text} selected. Choose class:",
            [[
                {"text": "Regular Seat", "callback_data": "class:Regular Seat"},
                {"text": "Economy Bed", "callback_data": "class:Economy Bed"},
                {"text": "VIP Bed", "callback_data": "class:VIP Bed"},
            ]],
        )
    elif state == "WAIT_FAN":
        fan = re.sub(r"\D", "", text)
        if len(fan) != 16:
            send_msg(chat_id, "Please send a valid 16-digit Fayda FAN/FCN.")
            return
        s["fan_number"] = fan
        s["state"] = "WAIT_OTP"
        save_sessions(sessions)
        dispatch_workflow({
            "session_id": s["session_id"],
            "chat_id": str(chat_id),
            "step": "request_otp",
            "route": s.get("route", "ADM_DIR"),
            "travel_date": s.get("travel_date", ""),
            "coach_class": s.get("coach_class", "Regular Seat"),
            "berth_pref": s.get("berth_pref", ""),
            "fan_number": fan,
        })
        send_msg(chat_id, "Requesting Fayda OTP... reply with the 6-digit code once received.")
    elif state == "WAIT_OTP":
        otp = re.sub(r"\D", "", text)
        if len(otp) != 6:
            send_msg(chat_id, "Please send the 6-digit OTP code.")
            return
        s["state"] = "WAIT_COACH"
        save_sessions(sessions)
        dispatch_workflow({
            "session_id": s["session_id"],
            "chat_id": str(chat_id),
            "step": "submit_otp",
            "otp_code": otp,
        })
        send_msg(chat_id, "Verifying OTP and loading coaches...")
    elif state == "WAIT_COACH":
        coach = text.upper()
        s["coach_code"] = coach
        s["state"] = "WAIT_SEAT"
        save_sessions(sessions)
        dispatch_workflow({
            "session_id": s["session_id"],
            "chat_id": str(chat_id),
            "step": "select_seat",
            "coach_code": coach,
        })
        send_msg(chat_id, f"Loading seat map for {coach}...")
    elif state == "WAIT_SEAT":
        if text.upper() == "CONFIRM":
            s["state"] = "DONE"
            save_sessions(sessions)
            dispatch_workflow({
                "session_id": s["session_id"],
                "chat_id": str(chat_id),
                "step": "confirm_pay",
            })
            send_msg(chat_id, "Confirming booking...")
            return
        s["seat_number"] = text
        s["state"] = "WAIT_CONFIRM"
        save_sessions(sessions)
        send_msg(chat_id, f"Seat {text} noted. Reply CONFIRM to click Confirm and pay.")
    elif state == "WAIT_CONFIRM" and text.upper() == "CONFIRM":
        s["state"] = "DONE"
        save_sessions(sessions)
        dispatch_workflow({
            "session_id": s["session_id"],
            "chat_id": str(chat_id),
            "step": "confirm_pay",
            "seat_number": s.get("seat_number", ""),
        })
        send_msg(chat_id, "Confirming booking... complete payment using the SMS link.")
