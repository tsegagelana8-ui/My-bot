import html
import json
import os
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID", "").strip()
PORT = int(os.getenv("PORT", "10000"))

API_BASE = f"https://api.telegram.org/bot{BOT_TOKEN}"


def send_message(chat_id, text, parse_mode="HTML"):
    if not BOT_TOKEN:
        return
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": parse_mode,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{API_BASE}/sendMessage",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            resp.read()
    except Exception as exc:
        print(f"send_message error: {exc}")


def handle_message(message):
    chat = message.get("chat", {})
    from_user = message.get("from", {})
    chat_id = chat.get("id")
    if chat_id is None:
        return

    text = (message.get("text") or "").strip()
    first_name = html.escape(from_user.get("first_name") or "User")
    username = html.escape(from_user.get("username") or "no_username")

    if text == "/start":
        send_message(
            chat_id,
            "Welcome. Use /collect to submit information or send a message.",
        )
    elif text == "/id":
        send_message(chat_id, f"Your chat ID is <code>{chat_id}</code>.")
    elif text == "/collect":
        send_message(
            chat_id,
            "Send the details you want to submit in your next message.",
        )
    else:
        if ADMIN_CHAT_ID and str(chat_id) != str(ADMIN_CHAT_ID):
            safe_text = html.escape(text or "[non-text message]")
            send_message(
                ADMIN_CHAT_ID,
                f"✉️ <b>Forwarded Message</b>\n"
                f"<b>From:</b> {first_name} (@{username}, ID: <code>{chat_id}</code>)\n"
                f"<b>Message:</b> {safe_text}",
            )
        send_message(
            chat_id,
            "Use /start for the menu or /collect to submit information.",
        )


class WebhookHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"Bot is running")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length) if length > 0 else b"{}"

        try:
            update = json.loads(raw_body.decode("utf-8"))
        except Exception:
            self.send_response(400)
            self.end_headers()
            return

        if "message" in update:
            handle_message(update["message"])
        elif "edited_message" in update:
            handle_message(update["edited_message"])

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok":true}')

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    server = HTTPServer(("0.0.0.0", PORT), WebhookHandler)
    print(f"Listening on port {PORT}")
    server.serve_forever()
