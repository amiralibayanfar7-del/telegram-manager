import json
import os
import platform
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core_bridge import CORE


def _get_data_dir() -> str:
    if platform.system().lower() == "windows":
        base = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
    else:
        base = os.path.expanduser("~/.local/share")
    path = os.path.join(base, "TelegramManager")
    os.makedirs(path, exist_ok=True)
    return path


def _device_passphrase() -> str:
    user = os.environ.get("USERNAME") or os.environ.get("USER") or "tg_user"
    node = platform.node() or "tg_device"
    return f"{user}@{node}::WinAndroidTgVault"


class AppStore:
    def __init__(self, data_dir: Optional[str] = None) -> None:
        self.data_dir = data_dir or _get_data_dir()
        os.makedirs(self.data_dir, exist_ok=True)
        self.db_path = os.path.join(self.data_dir, "vault.json")
        self.data: Dict[str, Any] = self._load()

    def _default_data(self) -> Dict[str, Any]:
        return {
            "settings": {
                "lang": "fa",
                "dark_mode": True,
                "background": "velvet_indigo",
                "ai_base_url": "https://api.openai.com/v1",
                "ai_model": "gpt-4o-mini",
                "ai_api_key_enc": "",
                "bot_token_enc": "",
            },
            "categories": [
                {"id": "cat_tech", "name": "تکنولوژی و برنامه‌نویسی", "emoji": "💻"},
                {"id": "cat_news", "name": "اخبار و تحلیل", "emoji": "📰"},
                {"id": "cat_fun", "name": "سرگرمی و فیلم", "emoji": "🎬"},
            ],
            "channels": [],
        }

    def _load(self) -> Dict[str, Any]:
        if os.path.exists(self.db_path):
            try:
                with open(self.db_path, "r", encoding="utf-8") as f:
                    obj = json.load(f)
                if isinstance(obj, dict) and "settings" in obj and "categories" in obj and "channels" in obj:
                    return obj
            except Exception:
                pass
        data = self._default_data()
        self._save_raw(data)
        return data

    def _save_raw(self, data: Dict[str, Any]) -> None:
        tmp = self.db_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.db_path)

    def save(self) -> None:
        self._save_raw(self.data)

    def get_ai_api_key(self) -> str:
        enc = self.data["settings"].get("ai_api_key_enc", "")
        return CORE.decrypt_secret(enc, _device_passphrase())

    def set_ai_api_key(self, raw_key: str) -> None:
        self.data["settings"]["ai_api_key_enc"] = CORE.encrypt_secret(raw_key.strip(), _device_passphrase()) if raw_key.strip() else ""
        self.save()

    def get_bot_token(self) -> str:
        enc = self.data["settings"].get("bot_token_enc", "")
        return CORE.decrypt_secret(enc, _device_passphrase())

    def set_bot_token(self, raw_token: str) -> None:
        self.data["settings"]["bot_token_enc"] = CORE.encrypt_secret(raw_token.strip(), _device_passphrase()) if raw_token.strip() else ""
        self.save()

    def add_category(self, name: str, emoji: str = "📁") -> Dict[str, Any]:
        cat = {"id": "cat_" + uuid.uuid4().hex[:8], "name": name.strip(), "emoji": (emoji or "📁").strip()}
        self.data["categories"].append(cat)
        self.save()
        return cat

    def get_or_create_category(self, name: str, emoji: str = "📁") -> Dict[str, Any]:
        for c in self.data["categories"]:
            if c["name"].strip().lower() == name.strip().lower():
                return c
        return self.add_category(name, emoji)

    def delete_category(self, cat_id: str) -> None:
        self.data["categories"] = [c for c in self.data["categories"] if c["id"] != cat_id]
        for ch in self.data["channels"]:
            if ch.get("category_id") == cat_id:
                ch["category_id"] = ""
        self.save()

    def add_channel(self, title: str, link: str, category_id: str = "", notes: str = "") -> Dict[str, Any]:
        norm_link = CORE.normalize_link(link)
        ch = {
            "id": "ch_" + uuid.uuid4().hex[:10],
            "title": title.strip(),
            "link": norm_link,
            "category_id": category_id,
            "notes": notes.strip(),
            "pinned": False,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self.data["channels"].append(ch)
        self.save()
        return ch

    def update_channel_category(self, ch_id: str, category_id: str) -> None:
        for ch in self.data["channels"]:
            if ch["id"] == ch_id:
                ch["category_id"] = category_id
                break
        self.save()

    def toggle_pin(self, ch_id: str) -> None:
        for ch in self.data["channels"]:
            if ch["id"] == ch_id:
                ch["pinned"] = not ch.get("pinned", False)
                break
        self.save()

    def delete_channel(self, ch_id: str) -> None:
        self.data["channels"] = [c for c in self.data["channels"] if c["id"] != ch_id]
        self.save()

    def export_backup(self, out_path: str) -> None:
        payload = {
            "version": 1,
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "categories": self.data["categories"],
            "channels": self.data["channels"],
        }
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    def import_backup(self, in_path: str) -> int:
        with open(in_path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        cats: List[Dict[str, Any]] = payload.get("categories", [])
        chs: List[Dict[str, Any]] = payload.get("channels", [])

        existing_cat_ids = {c["id"] for c in self.data["categories"]}
        for c in cats:
            if c.get("id") and c["id"] not in existing_cat_ids:
                self.data["categories"].append(c)
                existing_cat_ids.add(c["id"])

        existing_links = {c["link"].lower() for c in self.data["channels"]}
        added = 0
        for ch in chs:
            link = CORE.normalize_link(ch.get("link", ""))
            if link and link.lower() not in existing_links:
                ch["link"] = link
                self.data["channels"].append(ch)
                existing_links.add(link.lower())
                added += 1
        self.save()
        return added
