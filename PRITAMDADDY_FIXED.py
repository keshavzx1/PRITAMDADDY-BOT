"""
PRITAMDADDY Telegram Bot - cleaned and repaired version.

Setup:
  pip install httpx
  Set BOT_TOKEN to your BotFather token.
  Set ADMIN_IDS to comma-separated numeric Telegram user IDs.
  python PRITAMDADDY.py

This version removes the obfuscated anti-tamper/forced-exit code from the
uploaded file. It keeps welcome messages, channel buttons, media settings,
key/verify/bypass links, and basic admin management.
"""

import asyncio
import json
import os
import re
from pathlib import Path
from urllib.parse import urlparse

import httpx


BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_IDS_RAW = os.getenv("ADMIN_IDS", "").strip()
ADMIN_IDS = []
for item in ADMIN_IDS_RAW.split(","):
    item = item.strip()
    if item.isdigit():
        ADMIN_IDS.append(int(item))

OWNER_LINK = os.getenv("OWNER_LINK", "https://t.me/").strip()
DATA_FILE = Path("bot_data.json")


def clean_telegram_url(value):
    value = (value or "").strip()
    if value.startswith("@"):
        value = "https://t.me/" + value[1:]
    elif value.startswith(("t.me/", "telegram.me/")):
        value = "https://" + value
    parsed = urlparse(value)
    if (
        parsed.scheme not in ("http", "https")
        or parsed.netloc.lower() not in ("t.me", "www.t.me", "telegram.me", "www.telegram.me")
        or not parsed.path.strip("/")
    ):
        raise ValueError("Valid Telegram link bhejo, jaise https://t.me/channel")
    return value


class BotApp:
    def __init__(self, token):
        self.token = token
        self.api_url = f"https://api.telegram.org/bot{token}"
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(40.0, connect=15.0))
        self.offset = 0
        self.state = {}
        self.data = self.load_data()

    def load_data(self):
        defaults = {
            "channels": [],
            "image": None,
            "video": None,
            "voice": None,
            "owner_link": OWNER_LINK,
            "verify_link": None,
            "bypass_link": None,
            "users": [],
            "admins": list(ADMIN_IDS),
        }
        if DATA_FILE.exists():
            try:
                saved = json.loads(DATA_FILE.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    defaults.update(saved)
            except (OSError, json.JSONDecodeError) as exc:
                print("Data file read error:", exc)
        admins = defaults.get("admins", [])
        if not isinstance(admins, list):
            admins = []
        defaults["admins"] = sorted(set(
            [int(x) for x in admins if str(x).isdigit()] + ADMIN_IDS
        ))
        return defaults

    def save(self):
        temp = DATA_FILE.with_suffix(".tmp")
        temp.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        temp.replace(DATA_FILE)

    def is_admin(self, user_id):
        try:
            return int(user_id) in self.data["admins"]
        except (TypeError, ValueError):
            return False

    async def api(self, method, **params):
        try:
            response = await self.client.post(f"{self.api_url}/{method}", json=params)
            result = response.json()
            if not result.get("ok"):
                print(f"Telegram API error ({method}):", result.get("description"))
            return result
        except (httpx.HTTPError, ValueError) as exc:
            print(f"Network/API error ({method}):", exc)
            return {"ok": False, "description": str(exc)}

    def main_keyboard(self):
        rows = []
        channel_row = []
        for channel in self.data["channels"]:
            try:
                link = clean_telegram_url(channel.get("link", ""))
            except (ValueError, AttributeError):
                continue
            title = channel.get("title") or "JOIN CHANNEL"
            channel_row.append({"text": title[:32], "url": link})
            if len(channel_row) == 2:
                rows.append(channel_row)
                channel_row = []
        if channel_row:
            rows.append(channel_row)

        verify = self.data.get("verify_link")
        if verify:
            try:
                rows.append([{"text": "✅ VERIFY", "url": clean_telegram_url(verify)}])
            except ValueError:
                rows.append([{"text": "✅ VERIFY", "callback_data": "verify"}])
        else:
            rows.append([{"text": "✅ VERIFY", "callback_data": "verify"}])

        bypass = self.data.get("bypass_link")
        if bypass:
            try:
                rows.append([{"text": "🚀 GET KEY / BYPASS", "url": clean_telegram_url(bypass)}])
            except ValueError:
                pass
        owner = self.data.get("owner_link")
        if owner:
            try:
                rows.append([{"text": "🔑 GET KEY", "url": clean_telegram_url(owner)}])
            except ValueError:
                pass
        return {"inline_keyboard": rows}

    def admin_keyboard(self):
        return {"inline_keyboard": [
            [{"text": "➕ Add Channel", "callback_data": "adm:add"},
             {"text": "📋 Channels List", "callback_data": "adm:list"}],
            [{"text": "🖼 Set Image", "callback_data": "adm:image"},
             {"text": "🎬 Set Video", "callback_data": "adm:video"}],
            [{"text": "🎤 Set Voice", "callback_data": "adm:voice"},
             {"text": "🔑 Set Get Key Link", "callback_data": "adm:owner"}],
            [{"text": "✅ Set Verify Link", "callback_data": "adm:verify"},
             {"text": "🚀 Set Bypass Link", "callback_data": "adm:bypass"}],
            [{"text": "➕ Add Admin", "callback_data": "adm:addadmin"},
             {"text": "➖ Remove Admin", "callback_data": "adm:deladmin"}],
            [{"text": "📊 Stats", "callback_data": "adm:stats"}],
        ]}

    async def send_welcome(self, chat_id, user):
        name = user.get("first_name") or "User"
        message = (
            f"🔥 Welcome {name} ❤️\n\n"
            "🚫 Join all channels to unlock.\n\n"
            "🍃 How to get key:\n"
            "Use the buttons below and follow the instructions."
        )
        keyboard = self.main_keyboard()
        sent = {"ok": False}
        if self.data.get("video"):
            sent = await self.api(
                "sendVideo", chat_id=chat_id, video=self.data["video"],
                caption=message, reply_markup=keyboard
            )
        elif self.data.get("image"):
            sent = await self.api(
                "sendPhoto", chat_id=chat_id, photo=self.data["image"],
                caption=message, reply_markup=keyboard
            )
        if not sent.get("ok"):
            await self.api(
                "sendMessage", chat_id=chat_id, text=message,
                reply_markup=keyboard, disable_web_page_preview=True
            )
        if self.data.get("voice"):
            await self.api("sendVoice", chat_id=chat_id, voice=self.data["voice"])

    async def ask(self, chat_id, user_id, state, prompt):
        self.state[user_id] = state
        await self.api("sendMessage", chat_id=chat_id, text=prompt + "\n/cancel to cancel.")

    async def on_message(self, message):
        if message.get("chat", {}).get("type") != "private":
            return
        chat_id = message["chat"]["id"]
        user = message.get("from", {})
        user_id = user.get("id")
        text = (message.get("text") or "").strip()

        if text.startswith("/start"):
            if user_id not in self.data["users"]:
                self.data["users"].append(user_id)
                self.save()
            await self.send_welcome(chat_id, user)
            return
        if text.startswith("/help"):
            await self.api("sendMessage", chat_id=chat_id,
                           text="Commands:\n/start - Welcome\n/id - Your ID\n/admin - Admin panel\n/cancel - Cancel current action")
            return
        if text.startswith("/id"):
            await self.api("sendMessage", chat_id=chat_id, text=f"Your Telegram ID: {user_id}")
            return
        if text.startswith("/cancel"):
            self.state.pop(user_id, None)
            await self.api("sendMessage", chat_id=chat_id, text="Cancelled.")
            return
        if text.startswith("/admin"):
            if not self.is_admin(user_id):
                await self.api("sendMessage", chat_id=chat_id, text="⛔ Admin access nahi hai.")
                return
            self.state.pop(user_id, None)
            await self.api("sendMessage", chat_id=chat_id, text="🛠 Admin Panel",
                           reply_markup=self.admin_keyboard())
            return

        if not self.is_admin(user_id):
            return
        action = self.state.get(user_id)
        if not action:
            return

        if action == "add_channel" and text:
            title, link = None, text
            if "|" in text:
                title, link = [part.strip() for part in text.split("|", 1)]
            try:
                link = clean_telegram_url(link)
            except ValueError as exc:
                await self.api("sendMessage", chat_id=chat_id, text=str(exc))
                return
            self.data["channels"].append({"title": (title or "JOIN CHANNEL")[:32], "link": link})
            self.save()
            self.state.pop(user_id, None)
            await self.api("sendMessage", chat_id=chat_id, text="✅ Channel add ho gaya.",
                           reply_markup=self.admin_keyboard())
            return

        if action in ("owner", "verify", "bypass") and text:
            try:
                link = clean_telegram_url(text)
            except ValueError as exc:
                await self.api("sendMessage", chat_id=chat_id, text=str(exc))
                return
            field = {"owner": "owner_link", "verify": "verify_link", "bypass": "bypass_link"}[action]
            self.data[field] = link
            self.save()
            self.state.pop(user_id, None)
            await self.api("sendMessage", chat_id=chat_id, text="✅ Link save ho gaya.",
                           reply_markup=self.admin_keyboard())
            return

        if action in ("image", "video", "voice"):
            media = message.get("photo", []) if action == "image" else message.get(action)
            if action == "image" and media:
                file_id = media[-1]["file_id"]
            elif isinstance(media, dict):
                file_id = media.get("file_id")
            else:
                await self.api("sendMessage", chat_id=chat_id,
                               text=f"{action.title()} bhejo, phir se try karo.")
                return
            self.data[action] = file_id
            if action == "image":
                self.data["video"] = None
            elif action == "video":
                self.data["image"] = None
            self.save()
            self.state.pop(user_id, None)
            await self.api("sendMessage", chat_id=chat_id, text=f"✅ {action.title()} set ho gaya.",
                           reply_markup=self.admin_keyboard())
            return

        if action in ("addadmin", "deladmin") and text:
            try:
                target = int(text)
                if target <= 0:
                    raise ValueError
            except ValueError:
                await self.api("sendMessage", chat_id=chat_id,
                               text="Numeric Telegram user ID bhejo.")
                return
            admins = set(self.data["admins"])
            if action == "addadmin":
                admins.add(target)
                result_text = "✅ Admin add ho gaya."
            else:
                if target in ADMIN_IDS:
                    await self.api("sendMessage", chat_id=chat_id,
                                   text="Configured ADMIN_IDS admin ko yahan se remove nahi kar sakte.")
                    return
                admins.discard(target)
                result_text = "✅ Admin remove ho gaya."
            self.data["admins"] = sorted(admins)
            self.save()
            self.state.pop(user_id, None)
            await self.api("sendMessage", chat_id=chat_id, text=result_text,
                           reply_markup=self.admin_keyboard())

    async def on_callback(self, query):
        query_id = query["id"]
        user = query.get("from", {})
        user_id = user.get("id")
        message = query.get("message", {})
        chat_id = message.get("chat", {}).get("id")
        message_id = message.get("message_id")
        data = query.get("data", "")
        await self.api("answerCallbackQuery", callback_query_id=query_id)

        if data == "verify":
            await self.api("sendMessage", chat_id=chat_id,
                           text="✅ Verification instructions follow karo, phir /start dabao.")
            return
        if not data.startswith("adm:"):
            return
        if not self.is_admin(user_id):
            await self.api("sendMessage", chat_id=chat_id, text="⛔ Admin access nahi hai.")
            return

        action = data.split(":")[1]
        prompts = {
            "add": ("add_channel", "Channel bhejo: Title | https://t.me/channel"),
            "image": ("image", "Welcome image bhejo."),
            "video": ("video", "Welcome video bhejo."),
            "voice": ("voice", "Welcome voice message bhejo."),
            "owner": ("owner", "Get Key Telegram link bhejo."),
            "verify": ("verify", "Verify Telegram link bhejo."),
            "bypass": ("bypass", "Bypass Telegram link bhejo."),
            "addadmin": ("addadmin", "New admin ka numeric Telegram ID bhejo."),
            "deladmin": ("deladmin", "Remove karne ke liye admin ka numeric ID bhejo."),
        }
        if action in prompts:
            state, prompt = prompts[action]
            await self.ask(chat_id, user_id, state, prompt)
        elif action == "stats":
            await self.api("sendMessage", chat_id=chat_id,
                           text=f"👥 Users: {len(self.data['users'])}\n📢 Channels: {len(self.data['channels'])}\n🛡 Admins: {len(self.data['admins'])}",
                           reply_markup=self.admin_keyboard())
        elif action == "list":
            channels = self.data["channels"]
            if not channels:
                await self.api("sendMessage", chat_id=chat_id, text="Abhi koi channel add nahi hai.")
                return
            rows = []
            for index, channel in enumerate(channels):
                rows.append([{"text": f"❌ Delete {channel.get('title') or index + 1}",
                              "callback_data": f"adm:delete:{index}"}])
            rows.append([{"text": "⬅️ Admin Panel", "callback_data": "adm:home"}])
            await self.api("sendMessage", chat_id=chat_id, text="Channel list:",
                           reply_markup={"inline_keyboard": rows})
        elif action == "delete" and len(data.split(":")) == 3:
            try:
                index = int(data.split(":")[2])
                removed = self.data["channels"].pop(index)
                self.save()
                msg = f"✅ Deleted: {removed.get('title') or 'Channel'}"
            except (ValueError, IndexError):
                msg = "Channel nahi mila."
            await self.api("sendMessage", chat_id=chat_id, text=msg,
                           reply_markup=self.admin_keyboard())
        elif action == "home":
            await self.api("sendMessage", chat_id=chat_id, text="🛠 Admin Panel",
                           reply_markup=self.admin_keyboard())

    async def run(self):
        print("Bot started. Waiting for Telegram updates...")
        while True:
            result = await self.api(
                "getUpdates", offset=self.offset, timeout=25,
                allowed_updates=["message", "callback_query"]
            )
            if not result.get("ok"):
                await asyncio.sleep(3)
                continue
            for update in result.get("result", []):
                self.offset = update["update_id"] + 1
                if "message" in update:
                    asyncio.create_task(self.on_message(update["message"]))
                elif "callback_query" in update:
                    asyncio.create_task(self.on_callback(update["callback_query"]))

    async def close(self):
        await self.client.aclose()


async def main():
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN environment variable set karo.")
    if not ADMIN_IDS:
        raise SystemExit("ADMIN_IDS mein apna numeric Telegram ID set karo.")
    app = BotApp(BOT_TOKEN)
    try:
        await app.run()
    finally:
        await app.close()


if __name__ == "__main__":
    asyncio.run(main())
