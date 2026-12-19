import csv
import json
import os
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
ADMIN_CHAT_ID = os.environ.get("ADMIN_CHAT_ID", "").strip()
WEBSITE_URL = os.environ.get("WEBSITE_URL", "https://example.com").strip()
PORT = int(os.environ.get("PORT", "10000"))

if not BOT_TOKEN:
    raise SystemExit("ERROR: BOT_TOKEN environment variable is not set.")

BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"
SUBMISSIONS_FILE = "submissions.csv"
USER_STATE = {}


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"OK")

    def log_message(self, format, *args):
        return


def start_health_server():
    server = ThreadingHTTPServer(("0.0.0.0", PORT), HealthHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()


def api_call(method, payload=None):
    url = f"{BASE_URL}/{method}"
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=35) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_message(chat_id, text, reply_markup=None, parse_mode="HTML"):
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": parse_mode,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return api_call("sendMessage", payload)


def edit_message(chat_id, message_id, text, reply_markup=None, parse_mode="HTML"):
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": parse_mode,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return api_call("editMessageText", payload)


def answer_callback(callback_id, text=""):
    return api_call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text})


def save_submission(user_id, username, purpose, full_name, contact, details):
    file_exists = os.path.exists(SUBMISSIONS_FILE)
    with open(SUBMISSIONS_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["Timestamp", "User ID", "Username", "Purpose", "Name", "Contact", "Details"])
        writer.writerow([
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            user_id,
            username,
            purpose,
            full_name,
            contact,
            details,
        ])


def send_premium_greeting(chat_id, first_name):
    text = (
        f"✨ <b>Welcome, {first_name}!</b>\n\n"
        "You're connected to the official assistant.\n"
        "Choose an option below to get started:"
    )
    keyboard = {
        "inline_keyboard": [
            [{"text": "📝 Submit Information", "callback_data": "start_collect"}],
            [{"text": "🌐 Visit Website", "url": WEBSITE_URL}],
            [
                {"text": "ℹ️ Help", "callback_data": "show_help"},
                {"text": "🪪 My Chat ID", "callback_data": "show_id"},
            ],
        ]
    }
    send_message(chat_id, text, reply_markup=keyboard)


def send_purpose_menu(chat_id):
    keyboard = {
        "inline_keyboard": [
            [{"text": "👤 Registration Info", "callback_data": "purpose:Registration"}],
            [{"text": "💼 Project / Client Inquiry", "callback_data": "purpose:Client Inquiry"}],
            [{"text": "💬 Feedback / Support", "callback_data": "purpose:Feedback"}],
            [{"text": "❌ Cancel", "callback_data": "cancel_collect"}],
        ]
    }
    send_message(chat_id, "<b>What is this submission for?</b>\nPick a category:", reply_markup=keyboard)


def send_approval_card(target_chat_id, applicant_name, email, note):
    text = (
        "🔔 <b>New Website Registration</b>\n\n"
        f"<b>Name:</b> {applicant_name}\n"
        f"<b>Email:</b> {email}\n"
        f"<b>Note:</b> {note}\n\n"
        "<i>Status: Pending approval</i>"
    )
    keyboard = {
        "inline_keyboard": [
            [
                {"text": "✅ Approve", "callback_data": f"approve:{applicant_name}"},
                {"text": "❌ Reject", "callback_data": f"reject:{applicant_name}"},
            ]
        ]
    }
    send_message(target_chat_id, text, reply_markup=keyboard)


def handle_message(msg):
    chat_id = msg["chat"]["id"]
    user = msg.get("from", {})
    first_name = user.get("first_name", "there")
    username = user.get("username", "N/A")
    text = msg.get("text", "").strip()

    if chat_id in USER_STATE and not text.startswith("/"):
        state = USER_STATE[chat_id]
        step = state["step"]
        if step == "name":
            state["name"] = text
            state["step"] = "contact"
            send_message(chat_id, "Got it! Now send your <b>email or phone number</b>:")
            return
        if step == "contact":
            state["contact"] = text
            state["step"] = "details"
            send_message(chat_id, "Last step — send any <b>details or message</b>:")
            return
        if step == "details":
            state["details"] = text
            save_submission(
                chat_id, username, state["purpose"],
                state["name"], state["contact"], state["details"]
            )
            purpose = state["purpose"]
            name = state["name"]
            contact = state["contact"]
            details = state["details"]
            del USER_STATE[chat_id]
            send_message(
                chat_id,
                f"✅ <b>Saved!</b> Your <i>{purpose}</i> submission has been recorded.\n"
                "Send /collect anytime to submit again.",
            )
            if ADMIN_CHAT_ID:
                send_message(
                    ADMIN_CHAT_ID,
                    f"📥 <b>New {purpose} Submission</b>\n"
                    f"<b>Name:</b> {name}\n"
                    f"<b>Contact:</b> {contact}\n"
                    f"<b>Details:</b> {details}"
                )
            return

    if text.startswith("/start"):
        USER_STATE.pop(chat_id, None)
        send_premium_greeting(chat_id, first_name)
    elif text.startswith("/collect"):
        send_purpose_menu(chat_id)
    elif text.startswith("/id"):
        send_message(chat_id, f"Your numeric Chat ID is: <code>{chat_id}</code>")
    elif text.startswith("/test_approval"):
        target = ADMIN_CHAT_ID if ADMIN_CHAT_ID else chat_id
        send_approval_card(target, "Alex Demo", "alex@example.com", "Requested website access")
    elif text.startswith("/help"):
        send_message(
            chat_id,
            "<b>Available Commands</b>\n"
            "/start — Show the welcome menu\n"
            "/collect — Submit information (saved to CSV)\n"
            "/test_approval — Preview a website registration approval card\n"
            "/id — Get your Telegram Chat ID (needed for website alerts)",
        )
    else:
        send_message(chat_id, "Use /start for the menu or /collect to submit information.")


def handle_callback(cb):
    cb_id = cb["id"]
    chat_id = cb["message"]["chat"]["id"]
    message_id = cb["message"]["message_id"]
    data = cb.get("data", "")

    answer_callback(cb_id)

    if data == "start_collect":
        send_purpose_menu(chat_id)
    elif data == "show_help":
        send_message(
            chat_id,
            "Use /collect to submit information anytime, or /test_approval to preview website registration approvals.",
        )
    elif data == "show_id":
        send_message(chat_id, f"Your numeric Chat ID is: <code>{chat_id}</code>")
    elif data == "cancel_collect":
        USER_STATE.pop(chat_id, None)
        edit_message(chat_id, message_id, "Cancelled. Send /start whenever you're ready.")
    elif data.startswith("purpose:"):
        purpose = data.split(":", 1)[1]
        USER_STATE[chat_id] = {"purpose": purpose, "step": "name"}
        edit_message(
            chat_id,
            message_id,
            f"📝 <b>{purpose}</b>\n\nStep 1 of 3: Please reply with your <b>full name</b>:",
        )
    elif data.startswith("approve:"):
        name = data.split(":", 1)[1]
        edit_message(chat_id, message_id, f"✅ <b>APPROVED:</b> {name}\n<i>Processed {datetime.now().strftime('%H:%M')}</i>")
    elif data.startswith("reject:"):
        name = data.split(":", 1)[1]
        edit_message(chat_id, message_id, f"❌ <b>REJECTED:</b> {name}\n<i>Processed {datetime.now().strftime('%H:%M')}</i>")


def main():
    start_health_server()
    print(f"Health check listening on port {PORT}. Bot is running... Press Ctrl+C to stop.")
    offset = None
    while True:
        try:
            params = {"timeout": 30}
            if offset is not None:
                params["offset"] = offset
            url = f"{BASE_URL}/getUpdates?{urllib.parse.urlencode(params)}"
            with urllib.request.urlopen(url, timeout=35) as resp:
                result = json.loads(resp.read().decode("utf-8"))

            for update in result.get("result", []):
                offset = update["update_id"] + 1
                if "message" in update:
                    handle_message(update["message"])
                elif "callback_query" in update:
                    handle_callback(update["callback_query"])
        except Exception as e:
            print(f"Error: {e}")
            time.sleep(3)


if __name__ == "__main__":
    main()
