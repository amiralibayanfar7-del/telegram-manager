import os
import sys
import tempfile
import unittest

APP_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
sys.path.insert(0, APP_DIR)

from core_bridge import CORE, to_tg_deep_link
from i18n import t
from storage import AppStore


class TelegramManagerTests(unittest.TestCase):
    def test_encryption_roundtrip(self):
        secret = "sk-test-1234567890-bot-token"
        enc = CORE.encrypt_secret(secret, "my-passphrase")
        self.assertTrue(len(enc) > 10)
        self.assertNotEqual(enc, secret)
        dec = CORE.decrypt_secret(enc, "my-passphrase")
        self.assertEqual(dec, secret)

    def test_link_normalization_and_deeplink(self):
        self.assertEqual(CORE.normalize_link("@openai_news"), "https://t.me/openai_news")
        self.assertEqual(to_tg_deep_link("@openai_news"), "tg://resolve?domain=openai_news")
        self.assertEqual(to_tg_deep_link("https://t.me/+AbCdEf123"), "tg://join?invite=AbCdEf123")

    def test_unlimited_channels_and_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = AppStore(data_dir=tmp)
            cat = store.add_category("هوش مصنوعی", "🤖")
            for i in range(150):
                store.add_channel(f"Channel {i}", f"@chan_{i}", cat["id"], "note")
            self.assertEqual(len(store.data["channels"]), 150)

            store.set_ai_api_key("sk-custom-key")
            store.set_bot_token("123456:ABC-DEF")
            self.assertEqual(store.get_ai_api_key(), "sk-custom-key")
            self.assertEqual(store.get_bot_token(), "123456:ABC-DEF")

            backup_file = os.path.join(tmp, "backup.json")
            store.export_backup(backup_file)

            store2 = AppStore(data_dir=os.path.join(tmp, "other"))
            added = store2.import_backup(backup_file)
            self.assertEqual(added, 150)

    def test_bilingual_keys(self):
        self.assertEqual(t("fa", "app_title"), "مدیریت تلگرام")
        self.assertEqual(t("en", "app_title"), "Telegram Manager")


if __name__ == "__main__":
    unittest.main()
