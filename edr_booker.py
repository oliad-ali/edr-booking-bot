import os
import re
import time
import requests
from playwright.sync_api import sync_playwright

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = str(os.environ["TELEGRAM_CHAT_ID"]).strip()
SCHEDULE_URL = (os.environ.get("SCHEDULE_URL") or "").strip()
EDR_BASE_URL = (os.environ.get("EDR_URL") or "").strip()
TARGET_URL = SCHEDULE_URL or EDR_BASE_URL
COACH_CLASS = os.environ.get("COACH_CLASS", "Regular Seat").strip()
BERTH_PREF = os.environ.get("BERTH_PREF", "").strip()
FAN_NUMBER = re.sub(r"\s+", "", os.environ["FAN_NUMBER"])

API_BASE = f"https://api.telegram.org/bot{BOT_TOKEN}"


def tg_send(text: str):
    requests.post(
        f"{API_BASE}/sendMessage",
        json={"chat_id": CHAT_ID, "text": text, "parse_mode": "Markdown"},
        timeout=20,
    )


def tg_send_photo(path: str, caption: str = ""):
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
    """Flushes old updates, sends prompt, and waits for a reply from CHAT_ID."""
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
                if str(msg.get("chat", {}).get("id")) == CHAT_ID:
                    text = (msg.get("text") or "").strip()
                    if text:
                        return text
        except Exception:
            pass
        time.sleep(2)

    raise TimeoutError("Timed out waiting for your reply on Telegram.")


def has_available_tickets(page) -> bool:
    body_text = page.inner_text("body")
    if re.search(r"\b\d+\s+(seat|seats|ticket|tickets)\s+left\b", body_text, re.I):
        return True
    if re.search(r"\b\d+\s+of\s+\d+\s+seats\s+available\b", body_text, re.I):
        return True
    select_buttons = page.get_by_role("button", name=re.compile("^Select$", re.I))
    return select_buttons.count() > 0


def run():
    if not TARGET_URL:
        raise ValueError("Missing SCHEDULE_URL input and EDR_URL secret.")

    tg_send(
        f"🚆 Starting booking from Available Schedules page\n"
        f"• Preferred Class: *{COACH_CLASS}*" + (f" ({BERTH_PREF})" if BERTH_PREF else "")
    )

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()

        try:
            # --- Step 1: Open Available Schedules / ticket page directly ---
            page.goto(TARGET_URL, wait_until="networkidle", timeout=60000)
            page.get_by_text("Available schedules").wait_for(timeout=30000)
            page.screenshot(path="step1_schedules.png")

            if not has_available_tickets(page):
                tg_send_photo(
                    "step1_schedules.png",
                    "⛔ No available tickets on this schedule page (fully booked). Stopping.",
                )
                return

            page.get_by_role("button", name=re.compile("^Select$", re.I)).first.click()

            # --- Step 2: Choose Your Coach ---
            page.get_by_text("Choose Your Coach").wait_for(timeout=20000)
            page.screenshot(path="step2_coaches.png")
            tg_send_photo("step2_coaches.png", "Coach options on portal")

            coach_choice = tg_wait_reply(
                f"🎟️ Default from workflow: *{COACH_CLASS}*\n"
                "Reply with `1` (Regular Seat), `2` (Economy Bed), `3` (VIP Bed), or `OK` to keep default:",
                timeout_sec=120,
            ).strip().lower()

            coach_map = {
                "1": "Regular Seat",
                "regular": "Regular Seat",
                "regular seat": "Regular Seat",
                "2": "Economy Bed",
                "economy": "Economy Bed",
                "economy bed": "Economy Bed",
                "3": "VIP Bed",
                "vip": "VIP Bed",
                "vip bed": "VIP Bed",
            }
            selected_coach_class = coach_map.get(coach_choice, COACH_CLASS)

            page.get_by_text(selected_coach_class, exact=False).first.click()
            if BERTH_PREF and selected_coach_class in ("Economy Bed", "VIP Bed"):
                page.get_by_text(BERTH_PREF, exact=False).first.click()
            page.get_by_role("button", name=re.compile("Continue to Passenger Details", re.I)).click()

            # --- Step 3: Continue as guest ---
            page.get_by_role("button", name=re.compile("Continue as guest", re.I)).click()

            # --- Step 4: Verify with Fayda (handles popup tab OR same tab) ---
            fayda_page = page
            try:
                with context.expect_page(timeout=8000) as fayda_info:
                    page.get_by_role("button", name=re.compile("Verify with Fayda", re.I)).click()
                fayda_page = fayda_info.value
                fayda_page.wait_for_load_state("domcontentloaded")
            except Exception:
                fayda_page.wait_for_load_state("domcontentloaded")

            # --- Step 5: Enter FAN/FCN & request OTP ---
            fan_input = fayda_page.locator("input").first
            fan_input.wait_for(timeout=20000)
            fan_input.fill(FAN_NUMBER)
            fayda_page.get_by_role("button", name=re.compile("Get One-Time Code", re.I)).click()

            # --- Step 6: Wait for OTP from Telegram & Verify ---
            otp_raw = tg_wait_reply(
                "🔐 *Fayda OTP sent!*\nReply with the *6-digit code* sent to your phone/email:",
                timeout_sec=270,
            )
            otp_digits = re.sub(r"\D", "", otp_raw)
            if len(otp_digits) != 6:
                raise ValueError(f"Expected 6 digits, got: {otp_raw}")

            otp_inputs = fayda_page.locator("input[type='text'], input[type='tel'], input[type='number']")
            if otp_inputs.count() >= 6:
                start_idx = otp_inputs.count() - 6
                for i, ch in enumerate(otp_digits):
                    otp_inputs.nth(start_idx + i).fill(ch)
            else:
                fayda_page.keyboard.type(otp_digits)

            fayda_page.get_by_role("button", name=re.compile("Verify & Sign In", re.I)).click()

            # --- Step 7: Auto-filled Passenger Details -> Continue to seat selection ---
            page.get_by_text("Verified with Fayda").wait_for(timeout=30000)
            page.get_by_role("button", name=re.compile("Continue to seat selection", re.I)).click()

            # --- Step 8: Coach & Seat Selection ---
            page.wait_for_timeout(2000)
            page.screenshot(path="coaches.png")
            coach_nodes = page.locator("text=/RS-\d+|EB-\d+|VB-\d+/")
            coaches = []
            for i in range(coach_nodes.count()):
                txt = coach_nodes.nth(i).inner_text().strip()
                if txt not in coaches:
                    coaches.append(txt)

            coach_list = "\n".join(f"• `{c}`" for c in coaches) or "• No codes parsed—check screenshot"
            tg_send_photo("coaches.png", "Available coaches")
            chosen_coach = tg_wait_reply(
                f"🚃 *Select a Coach:*\n{coach_list}\n\n"
                "Reply with the coach code (e.g. `RS-0012`) or `AUTO` for Auto Assign Seats:",
                timeout_sec=180,
            ).strip().upper()

            if chosen_coach == "AUTO":
                page.get_by_role("button", name=re.compile("Auto Assign Seats", re.I)).click()
            else:
                page.get_by_text(chosen_coach, exact=False).first.click()
                page.wait_for_timeout(1500)
                page.screenshot(path="seat_map.png")
                tg_send_photo("seat_map.png", f"Seat map for {chosen_coach}. Green seats are available.")
                chosen_seat = tg_wait_reply(
                    f"💺 Reply with the *seat number* in `{chosen_coach}` (e.g. `64`):",
                    timeout_sec=180,
                ).strip()
                page.get_by_text(re.compile(rf"^{re.escape(chosen_seat)}$")).first.click()

            page.wait_for_timeout(1000)
            page.get_by_role("button", name=re.compile("^Continue$", re.I)).click()

            # --- Step 9: Review your booking -> Confirm and pay ---
            page.get_by_text("Review your booking").wait_for(timeout=20000)
            page.screenshot(path="review.png")
            tg_send_photo("review.png", "Reviewing booking — clicking Confirm and pay...")
            page.get_by_role("button", name=re.compile("Confirm and pay", re.I)).click()
            page.wait_for_timeout(4000)
            page.screenshot(path="confirmed.png")

            tg_send_photo(
                "confirmed.png",
                "✅ *Booking confirmed!* Check your SMS for the payment link to complete payment.",
            )

        except Exception as e:
            try:
                page.screenshot(path="error.png")
                tg_send_photo("error.png", f"❌ Booking stopped: `{e}`")
            except Exception:
                tg_send(f"❌ Booking stopped: `{e}`")
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    run()
