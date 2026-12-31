import asyncio
import os
import sys
import flet as ft

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core_bridge import CORE, open_in_telegram, to_tg_deep_link
from i18n import t
from services import AiAgentService, TelegramBotClient
from storage import AppStore


BACKGROUNDS = {
    "velvet_indigo": {
        "name_fa": "مخمل نیلی (پیش‌فرض)",
        "name_en": "Velvet Indigo",
        "dark": ["#0F1021", "#1B1E3D", "#271F48"],
        "light": ["#E8ECFF", "#F2E9FF", "#E2F1FF"],
    },
    "ocean_breeze": {
        "name_fa": "نسیم اقیانوس",
        "name_en": "Ocean Breeze",
        "dark": ["#071928", "#0E344D", "#124E66"],
        "light": ["#E0F4FF", "#EBF9FF", "#D6EEFF"],
    },
    "lavender_plush": {
        "name_fa": "یاسی پاستیلی",
        "name_en": "Lavender Plush",
        "dark": ["#1E132B", "#311D47", "#432359"],
        "light": ["#F5EBFF", "#FCEBFF", "#EDE7FF"],
    },
    "sunset_glow": {
        "name_fa": "درخشش غروب",
        "name_en": "Sunset Glow",
        "dark": ["#24101B", "#3E1B26", "#4B261C"],
        "light": ["#FFF0E6", "#FFE8EE", "#FFF4DC"],
    },
    "emerald_glass": {
        "name_fa": "شیشه زمردی",
        "name_en": "Emerald Glass",
        "dark": ["#081F1C", "#0F3830", "#14493E"],
        "light": ["#E3FFF6", "#EBFFF9", "#DCF7EF"],
    },
}


def main(page: ft.Page) -> None:
    store = AppStore()
    state = {
        "tab": 0,
        "selected_cat": "ALL",
        "search": "",
        "chat_history": [],
        "ai_busy": False,
    }

    def lang() -> str:
        return store.data["settings"].get("lang", "fa")

    def is_dark() -> bool:
        return bool(store.data["settings"].get("dark_mode", True))

    def bg_key() -> str:
        k = store.data["settings"].get("background", "velvet_indigo")
        return k if k in BACKGROUNDS else "velvet_indigo"

    def card_bg() -> str:
        return "#1AFFFFFF" if is_dark() else "#CCFFFFFF"

    def border_col() -> str:
        return "#2EFFFFFF" if is_dark() else "#22000000"

    def text_primary() -> str:
        return "#F8FAFC" if is_dark() else "#111827"

    def text_secondary() -> str:
        return "#CBD5E1" if is_dark() else "#4B5563"

    def apply_page_theme() -> None:
        page.title = t(lang(), "app_title")
        page.rtl = lang() == "fa"
        page.theme_mode = ft.ThemeMode.DARK if is_dark() else ft.ThemeMode.LIGHT
        page.padding = 0
        if page.platform in (ft.PagePlatform.WINDOWS, ft.PagePlatform.MACOS, ft.PagePlatform.LINUX):
            page.window.width = 1040
            page.window.height = 740
            page.window.min_width = 380
            page.window.min_height = 600

    url_launcher = ft.UrlLauncher()

    async def launch_telegram_link(link: str) -> None:
        deep = to_tg_deep_link(link)
        try:
            await url_launcher.launch_url(deep)
        except Exception:
            open_in_telegram(link)

    def show_snack(msg: str) -> None:
        page.show_dialog(ft.SnackBar(content=ft.Text(msg, rtl=(lang() == "fa"))))

    # Dialogs
    def open_add_channel_dialog(_e=None) -> None:
        title_tf = ft.TextField(label=t(lang(), "channel_title"), autofocus=True)
        link_tf = ft.TextField(label=t(lang(), "channel_link"))
        notes_tf = ft.TextField(label=t(lang(), "channel_notes"), multiline=True, max_lines=2)

        cat_options = [ft.dropdown.Option(key="", text="---")] + [
            ft.dropdown.Option(key=c["id"], text=f"{c['emoji']} {c['name']}")
            for c in store.data["categories"]
        ]
        default_cat = state["selected_cat"] if state["selected_cat"] != "ALL" else ""
        cat_dd = ft.Dropdown(label=t(lang(), "channel_category"), options=cat_options, value=default_cat)

        def on_save(_ev):
            if not title_tf.value or not link_tf.value:
                return
            store.add_channel(title_tf.value, link_tf.value, cat_dd.value or "", notes_tf.value or "")
            page.pop_dialog()
            render()
            show_snack(t(lang(), "saved_ok"))

        dlg = ft.AlertDialog(
            title=ft.Text(t(lang(), "add_channel")),
            content=ft.Column([title_tf, link_tf, cat_dd, notes_tf], tight=True, width=380),
            actions=[
                ft.TextButton(t(lang(), "cancel"), on_click=lambda _: page.pop_dialog()),
                ft.Button(t(lang(), "save"), on_click=on_save),
            ],
        )
        page.show_dialog(dlg)

    def open_add_category_dialog(_e=None) -> None:
        name_tf = ft.TextField(label=t(lang(), "category_name"), autofocus=True)
        emoji_tf = ft.TextField(label=t(lang(), "category_emoji"), value="📁")

        def on_save(_ev):
            if not name_tf.value:
                return
            store.add_category(name_tf.value, emoji_tf.value or "📁")
            page.pop_dialog()
            render()
            show_snack(t(lang(), "saved_ok"))

        dlg = ft.AlertDialog(
            title=ft.Text(t(lang(), "add_category")),
            content=ft.Column([name_tf, emoji_tf], tight=True, width=340),
            actions=[
                ft.TextButton(t(lang(), "cancel"), on_click=lambda _: page.pop_dialog()),
                ft.Button(t(lang(), "save"), on_click=on_save),
            ],
        )
        page.show_dialog(dlg)

    # Views
    def build_channels_view() -> ft.Control:
        cat_map = {c["id"]: c for c in store.data["categories"]}

        chips = [
            ft.Chip(
                label=ft.Text(f"{t(lang(), 'all_categories')} ({len(store.data['channels'])})"),
                selected=(state["selected_cat"] == "ALL"),
                on_select=lambda _e: select_cat("ALL"),
            )
        ]
        for c in store.data["categories"]:
            cid = c["id"]
            cnt = sum(1 for ch in store.data["channels"] if ch.get("category_id") == cid)
            chips.append(
                ft.Chip(
                    label=ft.Text(f"{c['emoji']} {c['name']} ({cnt})"),
                    selected=(state["selected_cat"] == cid),
                    on_select=lambda _e, x=cid: select_cat(x),
                    on_delete=lambda _e, x=cid: delete_cat(x),
                )
            )

        search_box = ft.TextField(
            hint_text=t(lang(), "search_hint"),
            value=state["search"],
            prefix_icon=ft.Icons.SEARCH,
            expand=True,
            border_radius=14,
            on_change=lambda e: on_search(e.control.value),
        )

        top_actions = ft.Row(
            [
                search_box,
                ft.Button(
                    t(lang(), "add_channel"),
                    icon=ft.Icons.ADD_CIRCLE_OUTLINE,
                    on_click=open_add_channel_dialog,
                ),
                ft.OutlinedButton(
                    t(lang(), "add_category"),
                    icon=ft.Icons.CREATE_NEW_FOLDER_OUTLINED,
                    on_click=open_add_category_dialog,
                ),
            ],
            wrap=True,
            spacing=8,
        )

        # Filter & sort (pinned first)
        q = state["search"].strip().lower()
        filtered = []
        for ch in store.data["channels"]:
            if state["selected_cat"] != "ALL" and ch.get("category_id") != state["selected_cat"]:
                continue
            if q:
                hay = f"{ch.get('title', '')} {ch.get('link', '')} {ch.get('notes', '')}".lower()
                if q not in hay:
                    continue
            filtered.append(ch)
        filtered.sort(key=lambda x: (not x.get("pinned", False), x.get("title", "").lower()))

        cards = []
        for ch in filtered:
            cid = ch["id"]
            cat = cat_map.get(ch.get("category_id", ""))
            cat_badge = f"{cat['emoji']} {cat['name']}" if cat else ("بدون دسته" if lang() == "fa" else "Uncategorized")

            def check_bot_stats(_e, link=ch["link"], title=ch["title"]):
                token = store.get_bot_token()
                if not token:
                    show_snack("توکن ربات در تنظیمات وارد نشده است." if lang() == "fa" else "Set Bot Token in Settings first.")
                    return
                res = TelegramBotClient(token).get_chat_info(link)
                if res.get("ok"):
                    mc = res.get("member_count", "?")
                    show_snack(f"{title}: {mc} عضو / members")
                else:
                    show_snack(f"خطا / Error: {res.get('description', 'Unknown')}")

            card = ft.Container(
                bgcolor=card_bg(),
                border=ft.Border.all(1, border_col()),
                border_radius=16,
                padding=14,
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Icon(
                                    ft.Icons.PUSH_PIN if ch.get("pinned") else ft.Icons.SEND_ROUNDED,
                                    color=ft.Colors.CYAN_300 if is_dark() else ft.Colors.INDIGO_600,
                                    size=20,
                                ),
                                ft.Column(
                                    [
                                        ft.Text(ch["title"], size=15, weight=ft.FontWeight.BOLD, color=text_primary()),
                                        ft.Text(f"{ch['link']}  •  {cat_badge}", size=12, color=text_secondary()),
                                    ],
                                    spacing=2,
                                    expand=True,
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.PUSH_PIN if ch.get("pinned") else ft.Icons.PUSH_PIN_OUTLINED,
                                    tooltip=t(lang(), "unpin") if ch.get("pinned") else t(lang(), "pin"),
                                    on_click=lambda _e, x=cid: toggle_pin(x),
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.DELETE_OUTLINE,
                                    tooltip=t(lang(), "delete"),
                                    icon_color=ft.Colors.RED_300,
                                    on_click=lambda _e, x=cid: delete_ch(x),
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        ft.Text(ch.get("notes", ""), size=12, color=text_secondary()) if ch.get("notes") else ft.Container(),
                        ft.Row(
                            [
                                ft.Button(
                                    t(lang(), "open_tg"),
                                    icon=ft.Icons.OPEN_IN_NEW,
                                    on_click=lambda _e, lnk=ch["link"]: launch_telegram_link(lnk),
                                ),
                                ft.OutlinedButton(
                                    t(lang(), "bot_info"),
                                    icon=ft.Icons.ANALYTICS_OUTLINED,
                                    on_click=check_bot_stats,
                                ),
                            ],
                            spacing=8,
                        ),
                    ],
                    spacing=8,
                ),
            )
            cards.append(card)

        list_area = (
            ft.ListView(controls=cards, spacing=10, expand=True)
            if cards
            else ft.Container(
                expand=True,
                alignment=ft.Alignment.CENTER,
                content=ft.Text(t(lang(), "no_channels"), size=14, color=text_secondary()),
            )
        )

        return ft.Column(
            [
                top_actions,
                ft.Row(chips, scroll=ft.ScrollMode.AUTO, spacing=6),
                list_area,
            ],
            spacing=12,
            expand=True,
        )

    def select_cat(cid: str) -> None:
        state["selected_cat"] = cid
        render()

    def delete_cat(cid: str) -> None:
        store.delete_category(cid)
        if state["selected_cat"] == cid:
            state["selected_cat"] = "ALL"
        render()

    def on_search(val: str) -> None:
        state["search"] = val
        render()

    def toggle_pin(cid: str) -> None:
        store.toggle_pin(cid)
        render()

    def delete_ch(cid: str) -> None:
        store.delete_channel(cid)
        render()

    def build_ai_view() -> ft.Control:
        if not state["chat_history"]:
            state["chat_history"].append(("ai", t(lang(), "ai_welcome")))

        bubbles = []
        for role, msg in state["chat_history"]:
            is_user = role == "user"
            bubbles.append(
                ft.Row(
                    [
                        ft.Container(
                            bgcolor=(ft.Colors.INDIGO_600 if is_user else card_bg()),
                            border=ft.Border.all(1, border_col()),
                            border_radius=14,
                            padding=12,
                            expand=True,
                            content=ft.Text(
                                msg,
                                color=(ft.Colors.WHITE if is_user else text_primary()),
                                size=13.5,
                                selectable=True,
                            ),
                        )
                    ],
                    alignment=ft.MainAxisAlignment.END if is_user else ft.MainAxisAlignment.START,
                )
            )

        prompt_tf = ft.TextField(
            hint_text=t(lang(), "ai_hint"),
            expand=True,
            border_radius=14,
            disabled=state["ai_busy"],
        )

        def send_ai(text_override: str = "") -> None:
            txt = (text_override or prompt_tf.value or "").strip()
            if not txt or state["ai_busy"]:
                return
            state["chat_history"].append(("user", txt))
            state["ai_busy"] = True
            render()

            async def worker():
                try:
                    reply, logs = await asyncio.to_thread(AiAgentService.run_command, store, txt)
                    if logs:
                        reply = reply + "\n\n✅ " + "\n✅ ".join(logs)
                    state["chat_history"].append(("ai", reply))
                except Exception as ex:
                    state["chat_history"].append(("ai", f"❌ خطا / Error: {ex}"))
                finally:
                    state["ai_busy"] = False
                    render()

            page.run_task(worker)

        prompt_tf.on_submit = lambda _e: send_ai()

        quick_row = ft.Row(
            [
                ft.Chip(label=ft.Text(t(lang(), "ai_quick_categorize")), on_click=lambda _e: send_ai(t(lang(), "ai_quick_categorize"))),
                ft.Chip(label=ft.Text(t(lang(), "ai_quick_stats")), on_click=lambda _e: send_ai(t(lang(), "ai_quick_stats"))),
                ft.Chip(label=ft.Text(t(lang(), "ai_quick_suggest")), on_click=lambda _e: send_ai(t(lang(), "ai_quick_suggest"))),
            ],
            wrap=True,
            spacing=6,
        )

        return ft.Column(
            [
                ft.Text(t(lang(), "ai_title"), size=17, weight=ft.FontWeight.BOLD, color=text_primary()),
                quick_row,
                ft.Container(
                    expand=True,
                    bgcolor=card_bg(),
                    border=ft.Border.all(1, border_col()),
                    border_radius=16,
                    padding=12,
                    content=ft.ListView(controls=bubbles, spacing=10, auto_scroll=True, expand=True),
                ),
                ft.Row(
                    [
                        prompt_tf,
                        ft.Button(
                            t(lang(), "ai_send"),
                            icon=ft.Icons.SEND_ROUNDED,
                            disabled=state["ai_busy"],
                            on_click=lambda _e: send_ai(),
                        ),
                    ],
                    spacing=8,
                ),
            ],
            spacing=10,
            expand=True,
        )

    def build_settings_view() -> ft.Control:
        sec_text = t(lang(), "security_badge_rust") if CORE.using_rust else t(lang(), "security_badge_py")

        base_url_tf = ft.TextField(label=t(lang(), "base_url"), value=store.data["settings"].get("ai_base_url", "https://api.openai.com/v1"))
        api_key_tf = ft.TextField(label=t(lang(), "api_key"), value=store.get_ai_api_key(), password=True, can_reveal_password=True)
        model_tf = ft.TextField(label=t(lang(), "model_name"), value=store.data["settings"].get("ai_model", "gpt-4o-mini"))

        bot_token_tf = ft.TextField(label=t(lang(), "bot_token"), value=store.get_bot_token(), password=True, can_reveal_password=True)
        status_txt = ft.Text("", size=12.5, color=text_secondary(), selectable=True)

        def set_status(msg: str, ok: bool = True) -> None:
            status_txt.value = msg
            status_txt.color = ft.Colors.GREEN_400 if ok else ft.Colors.RED_300
            show_snack(msg)
            page.update()

        def save_providers(_e):
            store.data["settings"]["ai_base_url"] = (base_url_tf.value or "").strip()
            store.data["settings"]["ai_model"] = (model_tf.value or "").strip()
            store.set_ai_api_key(api_key_tf.value or "")
            store.set_bot_token(bot_token_tf.value or "")
            set_status(f"✅ {t(lang(), 'saved_ok')}", ok=True)

        def test_bot(_e):
            tok = (bot_token_tf.value or "").strip()
            if not tok:
                set_status("❌ توکن ربات خالی است / Bot token is empty.", ok=False)
                return
            status_txt.value = "⏳ در حال تست ربات... / Testing bot..."
            status_txt.color = text_secondary()
            page.update()

            async def worker():
                try:
                    res = await asyncio.to_thread(TelegramBotClient(tok).get_me)
                    if res.get("ok"):
                        uname = res["result"].get("username", "")
                        set_status(f"✅ ربات متصل شد / Connected: @{uname}", ok=True)
                    else:
                        set_status(f"❌ خطا / Error: {res.get('description', 'Failed')}", ok=False)
                except Exception as ex:
                    set_status(f"❌ خطا / Error: {ex}", ok=False)

            page.run_task(worker)

        def test_ai(_e):
            import requests as _req
            burl = (base_url_tf.value or "").strip().rstrip("/")
            key = (api_key_tf.value or "").strip()
            mdl = (model_tf.value or "").strip()
            if not burl or not key or not mdl:
                set_status("❌ Base URL، API Key و نام مدل را کامل وارد کنید.", ok=False)
                return
            status_txt.value = "⏳ در حال تست هوش مصنوعی... / Testing AI..."
            status_txt.color = text_secondary()
            page.update()

            async def worker():
                try:
                    r = await asyncio.to_thread(
                        lambda: _req.post(
                            f"{burl}/chat/completions",
                            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                            json={"model": mdl, "messages": [{"role": "user", "content": "Reply with OK"}], "max_tokens": 10},
                            timeout=20,
                        )
                    )
                    if r.status_code < 400:
                        set_status(f"✅ هوش مصنوعی متصل شد ({mdl})", ok=True)
                    else:
                        set_status(f"❌ خطا ({r.status_code}): {r.text[:220]}", ok=False)
                except Exception as ex:
                    set_status(f"❌ خطای اتصال: {ex}", ok=False)

            page.run_task(worker)

        def toggle_dark(e):
            store.data["settings"]["dark_mode"] = e.control.value
            store.save()
            apply_page_theme()
            render()

        def change_lang(e):
            store.data["settings"]["lang"] = e.control.value
            store.save()
            apply_page_theme()
            render()

        def change_bg(e):
            store.data["settings"]["background"] = e.control.value
            store.save()
            render()

        backup_path = os.path.join(os.path.expanduser("~"), "Downloads", "telegram_manager_backup.json")

        def do_export(_e):
            try:
                os.makedirs(os.path.dirname(backup_path), exist_ok=True)
                store.export_backup(backup_path)
                show_snack(f"✅ Exported: {backup_path}")
            except Exception as ex:
                show_snack(f"Error: {ex}")

        def do_import(_e):
            try:
                if not os.path.exists(backup_path):
                    show_snack(f"File not found: {backup_path}")
                    return
                cnt = store.import_backup(backup_path)
                render()
                show_snack(f"✅ Imported {cnt} channels.")
            except Exception as ex:
                show_snack(f"Error: {ex}")

        bg_options = [
            ft.dropdown.Option(key=k, text=v["name_fa"] if lang() == "fa" else v["name_en"])
            for k, v in BACKGROUNDS.items()
        ]

        return ft.ListView(
            controls=[
                ft.Container(
                    bgcolor=card_bg(),
                    border=ft.Border.all(1, border_col()),
                    border_radius=14,
                    padding=12,
                    content=ft.Row(
                        [
                            ft.Icon(ft.Icons.VERIFIED_USER, color=ft.Colors.GREEN_400),
                            ft.Text(sec_text, weight=ft.FontWeight.BOLD, color=text_primary()),
                        ],
                        spacing=8,
                    ),
                ),
                ft.Container(
                    bgcolor=card_bg(),
                    border=ft.Border.all(1, border_col()),
                    border_radius=14,
                    padding=14,
                    content=ft.Column(
                        [
                            ft.Text(t(lang(), "appearance"), size=15, weight=ft.FontWeight.BOLD, color=text_primary()),
                            ft.Switch(label=t(lang(), "dark_mode"), value=is_dark(), on_change=toggle_dark),
                            ft.Dropdown(label=t(lang(), "bg_style"), options=bg_options, value=bg_key(), on_select=change_bg),
                            ft.Dropdown(
                                label=t(lang(), "language"),
                                options=[
                                    ft.dropdown.Option(key="fa", text="فارسی (Persian)"),
                                    ft.dropdown.Option(key="en", text="English"),
                                ],
                                value=lang(),
                                on_select=change_lang,
                            ),
                        ],
                        spacing=10,
                    ),
                ),
                ft.Container(
                    bgcolor=card_bg(),
                    border=ft.Border.all(1, border_col()),
                    border_radius=14,
                    padding=14,
                    content=ft.Column(
                        [
                            ft.Text(t(lang(), "ai_provider_sec"), size=15, weight=ft.FontWeight.BOLD, color=text_primary()),
                            base_url_tf,
                            api_key_tf,
                            model_tf,
                            ft.Divider(),
                            ft.Text(t(lang(), "bot_sec"), size=15, weight=ft.FontWeight.BOLD, color=text_primary()),
                            bot_token_tf,
                            ft.Row(
                                [
                                    ft.Button(t(lang(), "save"), icon=ft.Icons.SAVE, on_click=save_providers),
                                    ft.OutlinedButton("تست هوش مصنوعی" if lang() == "fa" else "Test AI", icon=ft.Icons.AUTO_AWESOME, on_click=test_ai),
                                    ft.OutlinedButton(t(lang(), "test_bot"), icon=ft.Icons.SMART_TOY_OUTLINED, on_click=test_bot),
                                ],
                                wrap=True,
                                spacing=8,
                            ),
                            status_txt,
                        ],
                        spacing=10,
                    ),
                ),
                ft.Container(
                    bgcolor=card_bg(),
                    border=ft.Border.all(1, border_col()),
                    border_radius=14,
                    padding=14,
                    content=ft.Column(
                        [
                            ft.Text(t(lang(), "backup_sec"), size=15, weight=ft.FontWeight.BOLD, color=text_primary()),
                            ft.Text(backup_path, size=11.5, color=text_secondary()),
                            ft.Row(
                                [
                                    ft.Button(t(lang(), "export_btn"), icon=ft.Icons.UPLOAD_FILE, on_click=do_export),
                                    ft.OutlinedButton(t(lang(), "import_btn"), icon=ft.Icons.DOWNLOAD_FOR_OFFLINE_OUTLINED, on_click=do_import),
                                ],
                                spacing=8,
                            ),
                        ],
                        spacing=10,
                    ),
                ),
            ],
            spacing=12,
            expand=True,
        )

    def render() -> None:
        colors = BACKGROUNDS[bg_key()]["dark" if is_dark() else "light"]
        if state["tab"] == 0:
            body = build_channels_view()
        elif state["tab"] == 1:
            body = build_ai_view()
        else:
            body = build_settings_view()

        header = ft.Row(
            [
                ft.Row(
                    [
                        ft.Image(src="icon.png", width=36, height=36, border_radius=10, error_content=ft.Icon(ft.Icons.SEND_ROUNDED, size=28)),
                        ft.Text(t(lang(), "app_title"), size=20, weight=ft.FontWeight.BOLD, color=text_primary()),
                    ],
                    spacing=10,
                ),
                ft.Row(
                    [
                        ft.Text(
                            f"{t(lang(), 'total_channels')}: {len(store.data['channels'])}  |  {t(lang(), 'total_categories')}: {len(store.data['categories'])}",
                            size=12.5,
                            color=text_secondary(),
                        ),
                        ft.IconButton(
                            icon=ft.Icons.LIGHT_MODE if is_dark() else ft.Icons.DARK_MODE,
                            on_click=lambda _e: quick_toggle_dark(),
                        ),
                    ],
                    spacing=6,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        )

        nav = ft.NavigationBar(
            selected_index=state["tab"],
            bgcolor=card_bg(),
            on_change=lambda e: on_nav_change(e.control.selected_index),
            destinations=[
                ft.NavigationBarDestination(icon=ft.Icons.FOLDER_SPECIAL_OUTLINED, selected_icon=ft.Icons.FOLDER_SPECIAL, label=t(lang(), "nav_channels")),
                ft.NavigationBarDestination(icon=ft.Icons.AUTO_AWESOME_OUTLINED, selected_icon=ft.Icons.AUTO_AWESOME, label=t(lang(), "nav_ai")),
                ft.NavigationBarDestination(icon=ft.Icons.SETTINGS_OUTLINED, selected_icon=ft.Icons.SETTINGS, label=t(lang(), "nav_settings")),
            ],
        )

        root = ft.Container(
            expand=True,
            gradient=ft.LinearGradient(
                begin=ft.Alignment.TOP_LEFT,
                end=ft.Alignment.BOTTOM_RIGHT,
                colors=colors,
            ),
            padding=ft.Padding.only(left=16, right=16, top=14, bottom=0),
            content=ft.Column([header, ft.Container(content=body, expand=True), nav], spacing=12, expand=True),
        )

        page.controls.clear()
        page.controls.append(root)
        page.update()

    def quick_toggle_dark() -> None:
        store.data["settings"]["dark_mode"] = not is_dark()
        store.save()
        apply_page_theme()
        render()

    def on_nav_change(idx: int) -> None:
        state["tab"] = idx
        render()

    apply_page_theme()
    render()


if __name__ == "__main__":
    assets_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
    ft.run(main, assets_dir=assets_path)
