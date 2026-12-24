import json
import os
import re
import time
import requests
from playwright.sync_api import sync_playwright

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = (os.environ.get("CHAT_ID") or os.environ.get("TELEGRAM_CHAT_ID") or "").strip()
SESSION_ID = (os.environ.get("SESSION_ID") or "manual_run").strip()
STEP = (os.environ.get("STEP") or "scan_dates").strip()
EDR_URL = os.environ["EDR_URL"].strip()

ROUTE = (os.environ.get("ROUTE") or "ADM_DIR").strip()
TRAVEL_DATE = (os.environ.get("TRAVEL_DATE") or "").strip()
COACH_CLASS = (os.environ.get("COACH_CLASS") or "Regular Seat").strip()
BERTH_PREF = (os.environ.get("BERTH_PREF") or "").strip()
FAN_NUMBER = re.sub(r"\s+", "", os.environ.get("FAN_NUMBER") or "")
OTP_CODE = re.sub(r"\D", "", os.environ.get("OTP_CODE") or "")
COACH_CODE = (os.environ.get("COACH_CODE") or "").strip().upper()
SEAT_NUMBER = (os.environ.get("SEAT_NUMBER") or "").strip()

WORK_DIR = "work"
STATE_PATH = os.path.join(WORK_DIR, "state.json")
STORAGE_PATH = os.path.join(WORK_DIR, "storage_state.json")
API_BASE = f"https://api.telegram.org/bot{BOT_TOKEN}"


def load_state() -> dict:
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"session_id": SESSION_ID}


def save_state(state: dict):
    os.makedirs(WORK_DIR, exist_ok=True)
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def tg_send(text: str):
    if not CHAT_ID:
        return
    requests.post(
        f"{API_BASE}/sendMessage",
        json={"chat_id": CHAT_ID, "text": text, "parse_mode": "Markdown"},
        timeout=20,
    )


def tg_send_photo(path: str, caption: str = ""):
    if not CHAT_ID:
        return
    if not os.path.exists(path):
        tg_send(caption)
        return
    with open(path, "rb") as f:
        requests.post(
            f"{API_BASE}/sendPhoto",
            data={"chat_id": CHAT_ID, "caption": caption},
            files={"photo": f},
            timeout=30,
        )


def tg_wait_reply(prompt: str, timeout_sec: int = 240) -> str:
    if not CHAT_ID:
        raise ValueError("Missing CHAT_ID input and TELEGRAM_CHAT_ID secret.")
    last_id = 0
    try:
        r = requests.get(f"{API_BASE}/getUpdates", timeout=15).json()
        if r.get("result"):
            last_id = r["result"][-1]["update_id"]
    except Exception:
        pass
    tg_send(prompt)
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            r = requests.get(
                f"{API_BASE}/getUpdates",
                params={"offset": last_id + 1, "timeout": 10},
                timeout=15,
            ).json()
            for upd in r.get("result", []):
                last_id = upd["update_id"]
                msg = upd.get("message", {})
                if str(msg.get("chat", {}).get("id")) == str(CHAT_ID):
                    text = (msg.get("text") or "").strip()
                    if text:
                        return text
        except Exception:
            pass
        time.sleep(2)
    raise TimeoutError("Timed out waiting for your reply in Telegram.")


def open_context(p):
    browser = p.chromium.launch(headless=True)
    kwargs = {"viewport": {"width": 1280, "height": 900}}
    if os.path.exists(STORAGE_PATH):
        kwargs["storage_state"] = STORAGE_PATH
    context = browser.new_context(**kwargs)
    page = context.new_page()
    return browser, context, page


def persist_context(context, page, state: dict, shot_name: str):
    shot_path = os.path.join(WORK_DIR, shot_name)
    page.screenshot(path=shot_path, full_page=True)
    state["last_url"] = page.url
    state["last_shot"] = shot_name
    save_state(state)
    try:
        context.storage_state(path=STORAGE_PATH)
    except Exception:
        pass
    return shot_path


def fill_fayda_otp(fayda_page, otp_digits: str):
    fayda_page.bring_to_front()
    verify_btn = fayda_page.get_by_role("button", name=re.compile("Verify & Sign In", re.I))
    verify_btn.wait_for(timeout=20000)
    otp_boxes = fayda_page.locator(
        "input[maxlength='1'], input[inputmode='numeric'][maxlength='1'], "
        "input[autocomplete='one-time-code']"
    )
    if otp_boxes.count() == 6:
        for i, d in enumerate(otp_digits):
            b = otp_boxes.nth(i)
            b.click()
            b.fill(d)
    elif otp_boxes.count() == 1:
        b = otp_boxes.first
        b.click()
        b.fill(otp_digits)
    else:
        fayda_page.keyboard.type(otp_digits, delay=90)
    fayda_page.wait_for_timeout(300)
    try:
        verify_btn.click(timeout=10000)
    except Exception:
        pass


def step_scan_dates(page, context, state: dict):
    route = ROUTE
    if CHAT_ID and ROUTE not in ("ADM_DIR", "DIR_ADM"):
        reply = tg_wait_reply("Choose direction: reply `1` for Adama -> Dire Dawa or `2` for Dire Dawa -> Adama:", 120)
        route = "DIR_ADM" if reply.strip() == "2" else "ADM_DIR"
    origin, dest = ("Adama", "Dire Dawa") if route == "ADM_DIR" else ("Dire Dawa", "Adama")
    state.update({"route": route, "origin": origin, "dest": dest})
    page.goto(EDR_URL, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(2500)
    shot = persist_context(context, page, state, "dates.png")
    body = page.inner_text("body")
    dates = sorted(set(re.findall(r"\b202\d-\d{2}-\d{2}\b", body)))
    state["available_dates"] = dates
    save_state(state)
    if dates:
        listed = "\n".join(f"• `{d}`" for d in dates)
        tg_send_photo(
            shot,
            f"📅 *{origin} → {dest}* dates found:\n{listed}\nReply with the date (YYYY-MM-DD).",
        )
    else:
        tg_send_photo(
            shot,
            f"📅 *{origin} → {dest}* scan complete. Check screenshot for available seats.",
        )


def step_request_otp(page, context, state: dict):
    fan = FAN_NUMBER
    if len(fan) != 16 and CHAT_ID:
        raw = tg_wait_reply("🪪 Reply with your *16-digit Fayda FAN/FCN* number:", 240)
        fan = re.sub(r"\D", "", raw)
    if len(fan) != 16:
        raise ValueError("FAN_NUMBER must be 16 digits.")
    state.update({"travel_date": TRAVEL_DATE, "coach_class": COACH_CLASS, "berth_pref": BERTH_PREF, "fan": fan})
    page.goto(EDR_URL, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(1500)
    if TRAVEL_DATE:
        try:
            page.get_by_text(TRAVEL_DATE, exact=False).first.click(timeout=5000)
        except Exception:
            pass
    try:
        page.get_by_role("button", name=re.compile("^Select$", re.I)).first.click(timeout=10000)
    except Exception:
        pass
    try:
        page.get_by_text(COACH_CLASS, exact=False).first.click(timeout=8000)
        if BERTH_PREF and COACH_CLASS in ("Economy Bed", "VIP Bed"):
            page.get_by_text(BERTH_PREF, exact=False).first.click(timeout=5000)
        page.get_by_role("button", name=re.compile("Continue to Passenger Details", re.I)).click(timeout=8000)
        page.get_by_role("button", name=re.compile("Continue as guest", re.I)).click(timeout=8000)
    except Exception:
        pass
    fayda_page = page
    try:
        with context.expect_page(timeout=8000) as info:
            page.get_by_role("button", name=re.compile("Verify with Fayda", re.I)).click()
        fayda_page = info.value
        fayda_page.wait_for_load_state("domcontentloaded")
    except Exception:
        pass
    fan_input = fayda_page.locator("input").first
    fan_input.wait_for(timeout=20000)
    fan_input.fill(fan)
    fayda_page.get_by_role("button", name=re.compile("Get One-Time Code", re.I)).click()
    fayda_page.wait_for_timeout(1500)
    shot = persist_context(context, fayda_page, state, "fayda_otp.png")
    tg_send_photo(shot, "🔐 Fayda OTP requested. Reply with the 6-digit OTP code.")


def step_submit_otp(page, context, state: dict):
    otp = OTP_CODE
    if len(otp) != 6 and CHAT_ID:
        raw = tg_wait_reply("🔐 Reply with the *6-digit Fayda OTP* code:", 240)
        otp = re.sub(r"\D", "", raw)
    if len(otp) != 6:
        raise ValueError("OTP_CODE must be 6 digits.")
    url = state.get("last_url") or EDR_URL
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    fill_fayda_otp(page, otp)
    page.wait_for_timeout(2500)
    try:
        page.get_by_role("button", name=re.compile("Continue to seat selection", re.I)).click(timeout=15000)
        page.wait_for_timeout(2000)
    except Exception:
        pass
    shot = persist_context(context, page, state, "coaches.png")
    body = page.inner_text("body")
    coaches = sorted(set(re.findall(r"\b(?:RS|EB|VB)-\d+\b", body)))
    state["coaches"] = coaches
    save_state(state)
    coach_txt = "\n".join(f"• `{c}`" for c in coaches) or "• Check screenshot"
    tg_send_photo(shot, f"🚃 Coaches:\n{coach_txt}\nReply with coach code (e.g. RS-0012) or AUTO.")


def step_select_seat(page, context, state: dict):
    coach = COACH_CODE
    if not coach and CHAT_ID:
        coach = tg_wait_reply("🚃 Reply with coach code (e.g. RS-0012) or AUTO:", 180).upper()
    state["coach_code"] = coach
    url = state.get("last_url") or EDR_URL
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(1200)
    if coach == "AUTO":
        page.get_by_role("button", name=re.compile("Auto Assign Seats", re.I)).click()
        page.wait_for_timeout(1500)
        shot = persist_context(context, page, state, "review.png")
        tg_send_photo(shot, "📋 Review booking. Reply CONFIRM to pay.")
        return
    page.get_by_text(coach, exact=False).first.click()
    page.wait_for_timeout(1500)
    shot = persist_context(context, page, state, "seat_map.png")
    tg_send_photo(shot, f"💺 Seat map for {coach}. Reply with seat number (e.g. 64).")


def step_confirm_pay(page, context, state: dict):
    url = state.get("last_url") or EDR_URL
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(1200)
    seat = SEAT_NUMBER
    if not seat and CHAT_ID:
        seat = tg_wait_reply("💺 Reply with seat number (or OK if already auto-assigned):", 180)
    if seat and seat.upper() != "OK":
        try:
            page.get_by_text(re.compile(rf"^{re.escape(seat)}$")).first.click(timeout=8000)
            page.get_by_role("button", name=re.compile("^Continue$", re.I)).click(timeout=8000)
            page.wait_for_timeout(1500)
        except Exception:
            pass
    page.get_by_role("button", name=re.compile("Confirm and pay", re.I)).click(timeout=15000)
    page.wait_for_timeout(3500)
    shot = persist_context(context, page, state, "confirmed.png")
    tg_send_photo(shot, "✅ Booking confirmed! Complete payment using the link sent via SMS.")


def run():
    state = load_state()
    state["step"] = STEP
    save_state(state)
    with sync_playwright() as p:
        browser, context, page = open_context(p)
        try:
            if STEP == "scan_dates":
                step_scan_dates(page, context, state)
            elif STEP == "request_otp":
                step_request_otp(page, context, state)
            elif STEP == "submit_otp":
                step_submit_otp(page, context, state)
            elif STEP in ("select_coach", "select_seat"):
                step_select_seat(page, context, state)
            elif STEP == "confirm_pay":
                step_confirm_pay(page, context, state)
            else:
                raise ValueError(f"Unknown step: {STEP}")
        except Exception as e:
            shot = persist_context(context, page, state, "error.png")
            tg_send_photo(shot, f"❌ Step {STEP} failed: {e}")
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    run()
