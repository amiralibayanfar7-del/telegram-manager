import json
import re
from typing import Any, Dict, List, Tuple
import requests

from storage import AppStore


class TelegramBotClient:
    def __init__(self, token: str) -> None:
        self.token = token.strip()

    def _call(self, method: str, params: Dict[str, Any] = None) -> Dict[str, Any]:
        if not self.token:
            return {"ok": False, "description": "توکن ربات تنظیم نشده است / Bot token is empty."}
        url = f"https://api.telegram.org/bot{self.token}/{method}"
        try:
            resp = requests.post(url, json=params or {}, timeout=15)
            return resp.json()
        except Exception as ex:
            return {"ok": False, "description": str(ex)}

    def get_me(self) -> Dict[str, Any]:
        return self._call("getMe")

    def get_chat_info(self, chat_username_or_id: str) -> Dict[str, Any]:
        chat_id = self._extract_chat_id(chat_username_or_id)
        info = self._call("getChat", {"chat_id": chat_id})
        if info.get("ok"):
            cnt = self._call("getChatMemberCount", {"chat_id": chat_id})
            if cnt.get("ok"):
                info["member_count"] = cnt.get("result")
        return info

    def send_message(self, chat_username_or_id: str, text: str) -> Dict[str, Any]:
        chat_id = self._extract_chat_id(chat_username_or_id)
        return self._call("sendMessage", {"chat_id": chat_id, "text": text})

    @staticmethod
    def _extract_chat_id(raw: str) -> str:
        s = raw.strip()
        if s.startswith("https://t.me/"):
            s = "@" + s.removeprefix("https://t.me/").split("/")[0]
        elif not s.startswith("@") and not s.lstrip("-").isdigit():
            s = "@" + s
        return s


class AiAgentService:
    """Custom OpenAI-compatible AI Agent that can organize channels and call Telegram Bot actions."""

    SYSTEM_PROMPT = (
        "You are the AI Assistant inside 'Telegram Manager' (مدیریت تلگرام). "
        "Reply in the user's language (Persian or English). "
        "You receive the user's current categories and channels as JSON context. "
        "If the user asks you to organize/categorize channels, create categories, add channels, or send a message via the Telegram Bot, "
        "include a JSON block wrapped in ```actions ... ``` at the end of your reply with an array of actions. "
        "Supported actions:\n"
        '1. {"type": "create_category", "name": "...", "emoji": "..."}\n'
        '2. {"type": "assign_category", "channel_id": "...", "category_name": "..."}\n'
        '3. {"type": "add_channel", "title": "...", "link": "...", "category_name": "...", "notes": "..."}\n'
        '4. {"type": "bot_send_message", "chat": "@channel_or_id", "text": "..."}\n'
        "Only emit actions that the user asked for."
    )

    @staticmethod
    def run_command(store: AppStore, user_prompt: str) -> Tuple[str, List[str]]:
        api_key = store.get_ai_api_key()
        base_url = store.data["settings"].get("ai_base_url", "https://api.openai.com/v1").rstrip("/")
        model = store.data["settings"].get("ai_model", "gpt-4o-mini")

        if not api_key:
            return (
                "کلید API هوش مصنوعی تنظیم نشده است. لطفاً از بخش تنظیمات (Settings)، مقدار API Key و Base URL را وارد کنید.\n"
                "AI API Key is not configured. Please set API Key & Base URL in Settings.",
                [],
            )

        context = {
            "categories": store.data["categories"],
            "channels": [
                {"id": c["id"], "title": c["title"], "link": c["link"], "category_id": c.get("category_id", ""), "notes": c.get("notes", "")}
                for c in store.data["channels"]
            ],
            "bot_configured": bool(store.get_bot_token()),
        }

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": AiAgentService.SYSTEM_PROMPT},
                {"role": "user", "content": f"Current Data:\n{json.dumps(context, ensure_ascii=False)}\n\nUser Command:\n{user_prompt}"},
            ],
            "temperature": 0.3,
        }

        try:
            resp = requests.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json=payload,
                timeout=45,
            )
            if resp.status_code >= 400:
                return f"خطای سرویس هوش مصنوعی ({resp.status_code}): {resp.text[:300]}", []
            data = resp.json()
            reply = data["choices"][0]["message"]["content"]
        except Exception as ex:
            return f"خطا در ارتباط با سرویس هوش مصنوعی: {ex}", []

        logs = AiAgentService._execute_actions(store, reply)
        clean_reply = re.sub(r"```actions\s*[\s\S]*?```", "", reply).strip()
        return clean_reply, logs

    @staticmethod
    def _execute_actions(store: AppStore, reply: str) -> List[str]:
        logs: List[str] = []
        m = re.search(r"```actions\s*([\s\S]*?)```", reply)
        if not m:
            return logs
        try:
            actions = json.loads(m.group(1).strip())
            if not isinstance(actions, list):
                return logs
        except Exception:
            return logs

        for act in actions:
            if not isinstance(act, dict):
                continue
            atype = act.get("type")
            if atype == "create_category" and act.get("name"):
                cat = store.get_or_create_category(act["name"], act.get("emoji", "📁"))
                logs.append(f"دسته‌بندی ایجاد شد: {cat['emoji']} {cat['name']}")
            elif atype == "assign_category" and act.get("channel_id") and act.get("category_name"):
                cat = store.get_or_create_category(act["category_name"], "📁")
                store.update_channel_category(act["channel_id"], cat["id"])
                logs.append(f"کانال به دسته «{cat['name']}» منتقل شد.")
            elif atype == "add_channel" and act.get("title") and act.get("link"):
                cat_id = ""
                if act.get("category_name"):
                    cat_id = store.get_or_create_category(act["category_name"], "📁")["id"]
                store.add_channel(act["title"], act["link"], cat_id, act.get("notes", ""))
                logs.append(f"کانال «{act['title']}» اضافه شد.")
            elif atype == "bot_send_message" and act.get("chat") and act.get("text"):
                bot = TelegramBotClient(store.get_bot_token())
                res = bot.send_message(act["chat"], act["text"])
                if res.get("ok"):
                    logs.append(f"پیام از طریق ربات به {act['chat']} ارسال شد.")
                else:
                    logs.append(f"خطای ارسال ربات به {act['chat']}: {res.get('description')}")
        return logs
