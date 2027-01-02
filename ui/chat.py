"""局域网教室聊天：发文字、问题截图和附件，老师同学都能在课堂频道回复。"""

from __future__ import annotations

import asyncio
import re
import secrets
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import flet as ft
from flet.controls.context import _context_page

import db
from .common import DIALOG_WIDTH, _tf


IMAGE_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".bmp",
    ".heic",
    ".heif",
}


def chat_time_text(stamp: str) -> str:
    """今天只显示时分；更早的消息带上月日。"""
    try:
        moment = datetime.strptime(str(stamp or ""), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return str(stamp or "")
    if moment.date() == datetime.now().date():
        return moment.strftime("%H:%M")
    return moment.strftime("%m-%d %H:%M")


def chat_attachment_kind(filename: str, images_only: bool = False) -> str:
    suffix = Path(str(filename or "")).suffix.lower()
    return "图片" if images_only or suffix in IMAGE_SUFFIXES else "文件"


class ChatMixin:
    """工具栏里的局域网教室聊天（ClassHoursApp 的一部分）。"""

    def _init_chat_state(self) -> None:
        self.chat_device_id = secrets.token_hex(6)
        self.chat_device_name = ""
        self._chat_device_owner_id: int | None = None
        self._chat_task_started = False
        self._chat_view_active = False
        self._chat_messages_ref: ft.ListView | None = None
        self._chat_online_ref: ft.Text | None = None
        self._chat_pending_ref: ft.Column | None = None
        self._chat_input: ft.TextField | None = None
        self._chat_signature: tuple | None = None
        self._chat_pending_attachments: list[dict] = []

    def _chat_name_base(self) -> str:
        user = self.user or {}
        if user.get("role") == db.ROLE_STUDENT:
            return str(
                user.get("forum_nickname")
                or user.get("display_name")
                or user.get("username")
                or "同学"
            )
        return str(user.get("display_name") or user.get("username") or "设备")

    def _ensure_chat_device_name(self) -> str:
        if not self.chat_device_name:
            self.chat_device_name = (
                f"{self._chat_name_base()} · {self.chat_device_id[-4:].upper()}"
            )
        return self.chat_device_name

    def _chat_heartbeat(self) -> None:
        user_id = self._my_user_id()
        if not user_id:
            return
        if (
            self._chat_device_owner_id is not None
            and self._chat_device_owner_id != user_id
        ):
            # 同一个浏览器退出后换了账号登录，换一张新设备身份再上线。
            self.chat_device_id = secrets.token_hex(6)
            self.chat_device_name = ""
            self._chat_pending_attachments.clear()
        self._chat_device_owner_id = user_id
        name = self._ensure_chat_device_name()
        saved = db.touch_chat_device(
            self.chat_device_id,
            user_id,
            name,
        )
        if saved:
            self.chat_device_name = saved

    def _ensure_chat_polling(self) -> None:
        if self._chat_task_started or self.user is None:
            return
        self._chat_task_started = True
        self.page.run_task(self._chat_poll_loop)

    async def _chat_poll_loop(self) -> None:
        try:
            while self.user is not None:
                if self._chat_view_active:
                    try:
                        self._chat_heartbeat()
                        self._refresh_chat_live()
                    except Exception:
                        # 页面刚好切换或浏览器正在断线时，下一轮再试。
                        pass
                await asyncio.sleep(1.8)
        except asyncio.CancelledError:
            raise
        finally:
            self._chat_task_started = False

    def _chat_online_text(self, devices: list[dict]) -> str:
        total = len(devices) + 1
        others = [str(row.get("name") or "在线设备") for row in devices]
        if not others:
            return f"在线 {total} 台 · 等同学打开聊天页后会显示在这里"
        shown = "、".join(others[:3])
        more = f" 等 {len(others)} 台" if len(others) > 3 else ""
        return f"在线 {total} 台 · 还有 {shown}{more}"

    def _refresh_chat_live(self, *, force: bool = False) -> None:
        if not self._chat_view_active:
            return
        user_id = self._my_user_id()
        if not user_id:
            return
        messages = db.list_chat_messages(200)
        devices = db.list_chat_devices(self.chat_device_id)
        signature = (
            tuple(
                (
                    int(row["id"]),
                    int(row.get("user_id") or 0),
                    row.get("body") or "",
                    tuple(int(a["id"]) for a in row.get("attachments", [])),
                )
                for row in messages
            ),
            tuple((str(row["id"]), str(row["name"])) for row in devices),
        )
        if not force and signature == self._chat_signature:
            return
        self._chat_signature = signature
        if self._chat_messages_ref is not None:
            self._chat_messages_ref.controls = self._chat_message_controls(messages)
            try:
                self._chat_messages_ref.update()
            except Exception:
                pass
        if self._chat_online_ref is not None:
            self._chat_online_ref.value = self._chat_online_text(devices)
            try:
                self._chat_online_ref.update()
            except Exception:
                pass

    def _chat_can_delete(self, message: dict) -> bool:
        user = self.user or {}
        role = user.get("role")
        if role in {db.ROLE_ROOT, db.ROLE_TEACHER}:
            return True
        return bool(
            message.get("user_id")
            and int(message["user_id"]) == int(user.get("id") or 0)
        )

    def _copy_message_action(self, text: str) -> ft.CopyToClipboard:
        """在真实 Flet 页面的上下文里建客户端复制动作，避免 HTTP 下被拦截。"""
        token = _context_page.set(self.page)
        try:
            return ft.CopyToClipboard(str(text or ""))
        finally:
            _context_page.reset(token)

    def _chat_image_tile(self, attachment: dict, width: int) -> ft.Control:
        image_width = max(180, min(300, width - 32))
        return ft.Column(
            [
                ft.Container(
                    ft.Image(
                        src=db.chat_attachment_url(attachment),
                        width=image_width,
                        height=min(240, int(image_width * 0.75)),
                        fit=ft.BoxFit.CONTAIN,
                        border_radius=8,
                    ),
                    bgcolor=ft.Colors.GREY_100,
                    border_radius=10,
                    clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                    on_click=lambda e, row=attachment: self.page.run_task(
                        self._open_chat_image, row
                    ),
                    tooltip="点开看大图",
                ),
                ft.Text(
                    attachment["filename"],
                    size=10,
                    color=ft.Colors.GREY_600,
                    max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS,
                    width=image_width,
                ),
            ],
            spacing=3,
            tight=True,
        )

    def _chat_file_tile(self, attachment: dict) -> ft.Control:
        return ft.Container(
            ft.Row(
                [
                    ft.Icon(
                        ft.Icons.INSERT_DRIVE_FILE_OUTLINED,
                        size=26,
                        color=ft.Colors.BLUE_700,
                    ),
                    ft.Column(
                        [
                            ft.Text(
                                attachment["filename"],
                                size=12,
                                weight=ft.FontWeight.W_500,
                                max_lines=2,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                            ft.Text(
                                db.human_size(int(attachment["size"] or 0)),
                                size=10,
                                color=ft.Colors.GREY_600,
                            ),
                        ],
                        spacing=1,
                        tight=True,
                        expand=True,
                    ),
                    ft.IconButton(
                        ft.Icons.DOWNLOAD,
                        tooltip="下载附件",
                        icon_size=19,
                        on_click=lambda e, row=attachment: self.page.run_task(
                            self._download_chat_attachment, row
                        ),
                    ),
                ],
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding.symmetric(horizontal=8, vertical=6),
            border_radius=9,
            bgcolor=ft.Colors.WHITE,
            border=ft.Border.all(1, ft.Colors.GREY_300),
        )

    def _chat_message_bubble(self, message: dict) -> ft.Control:
        body = str(message.get("body") or "")
        mine = bool(
            message.get("user_id")
            and int(message["user_id"]) == int((self.user or {}).get("id") or 0)
        )
        width = min(
            560,
            max(220, int(self.page.width or 900) - (190 if self.is_wide() else 84)),
        )
        role = str(message.get("sender_role") or "")
        role_label = {
            db.ROLE_ROOT: "管理员",
            db.ROLE_TEACHER: "老师",
        }.get(role, "")
        header: list[ft.Control] = [
            ft.Text(
                str(message.get("sender_name") or "访客"),
                size=12,
                weight=ft.FontWeight.W_600,
                color=ft.Colors.BLUE_800 if mine else ft.Colors.GREY_900,
                max_lines=1,
                overflow=ft.TextOverflow.ELLIPSIS,
                expand=True,
            )
        ]
        if role_label:
            header.append(
                ft.Container(
                    ft.Text(role_label, size=9, color=ft.Colors.INDIGO_700),
                    padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                    border_radius=8,
                    bgcolor=ft.Colors.INDIGO_50,
                )
            )
        header.append(
            ft.Text(
                chat_time_text(str(message.get("created_at") or "")),
                size=10,
                color=ft.Colors.GREY_500,
            )
        )
        if body:
            header.append(
                ft.IconButton(
                    ft.Icons.CONTENT_COPY,
                    tooltip="复制消息",
                    icon_size=15,
                    width=28,
                    height=28,
                    padding=0,
                    action=self._copy_message_action(body),
                    on_click=lambda e: self._toast("已复制消息"),
                )
            )
        if self._chat_can_delete(message):
            header.append(
                ft.IconButton(
                    ft.Icons.DELETE_OUTLINE,
                    tooltip="撤回消息" if mine else "删除消息",
                    icon_size=16,
                    width=28,
                    height=28,
                    padding=0,
                    on_click=lambda e, row=message: self._confirm(
                        "撤回消息" if mine else "删除消息",
                        f"确定{'撤回' if mine else '删除'}「{row.get('sender_name', '')}」"
                        "的这条消息吗？图片和附件也会一起删除。",
                        lambda row=row: db.delete_chat_message(
                            int(row["id"]), self._my_user_id() or 0
                        ),
                        ok_text="撤回" if mine else "删除",
                        done_text="消息已撤回" if mine else "消息已删除",
                    ),
                )
            )
        content: list[ft.Control] = [
            ft.Row(
                header,
                spacing=5,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        ]
        if body:
            content.append(
                ft.Text(
                    body,
                    size=14,
                    color=ft.Colors.GREY_900,
                    selectable=True,
                )
            )
        attachments = list(message.get("attachments") or [])
        if attachments:
            content.append(
                ft.Column(
                    [
                        self._chat_image_tile(attachment, width)
                        if attachment.get("kind") == "图片"
                        else self._chat_file_tile(attachment)
                        for attachment in attachments
                    ],
                    spacing=7,
                    tight=True,
                )
            )
        bubble = ft.Container(
            ft.Column(content, spacing=7, tight=True),
            width=width,
            padding=10,
            border_radius=12,
            bgcolor=ft.Colors.BLUE_50 if mine else ft.Colors.WHITE,
            border=ft.Border.all(
                1,
                ft.Colors.BLUE_200 if mine else ft.Colors.GREY_300,
            ),
        )
        return ft.Row(
            [bubble],
            alignment=ft.MainAxisAlignment.END if mine else ft.MainAxisAlignment.START,
        )

    def _chat_message_controls(self, messages: list[dict]) -> list[ft.Control]:
        if not messages:
            return [
                ft.Container(
                    ft.Column(
                        [
                            ft.Icon(
                                ft.Icons.FORUM_OUTLINED,
                                size=36,
                                color=ft.Colors.GREY_400,
                            ),
                            ft.Text(
                                "还没有消息",
                                size=14,
                                weight=ft.FontWeight.W_600,
                                color=ft.Colors.GREY_700,
                            ),
                            ft.Text(
                                "拍下题目或选择问题截图，直接发到这里问老师和同学。",
                                size=12,
                                color=ft.Colors.GREY_600,
                                text_align=ft.TextAlign.CENTER,
                            ),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=5,
                        tight=True,
                    ),
                    padding=28,
                    alignment=ft.Alignment.CENTER,
                )
            ]
        # 倒序列表从底部开始排：最新消息始终贴在输入区上方，新消息来了也不用追滚动条。
        return [
            self._chat_message_bubble(message) for message in reversed(messages)
        ]

    def _chat_pending_controls(self) -> list[ft.Control]:
        controls: list[ft.Control] = []
        for item in self._chat_pending_attachments:
            def remove(e, target=item) -> None:
                self._chat_pending_attachments = [
                    row for row in self._chat_pending_attachments if row is not target
                ]
                self._chat_update_pending()

            controls.append(
                ft.Container(
                    ft.Row(
                        [
                            ft.Icon(
                                ft.Icons.IMAGE_OUTLINED
                                if item["kind"] == "图片"
                                else ft.Icons.ATTACH_FILE,
                                size=18,
                                color=ft.Colors.BLUE_700,
                            ),
                            ft.Column(
                                [
                                    ft.Text(
                                        item["filename"],
                                        size=11,
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                    ft.Text(
                                        db.human_size(item["size"]),
                                        size=9,
                                        color=ft.Colors.GREY_600,
                                    ),
                                ],
                                spacing=0,
                                tight=True,
                            ),
                            ft.IconButton(
                                ft.Icons.CLOSE,
                                tooltip="不发了",
                                icon_size=16,
                                width=28,
                                height=28,
                                padding=0,
                                on_click=remove,
                            ),
                        ],
                        spacing=5,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                    border_radius=9,
                    bgcolor=ft.Colors.BLUE_50,
                )
            )
        return controls

    def _chat_update_pending(self) -> None:
        if self._chat_pending_ref is None:
            return
        self._chat_pending_ref.controls = self._chat_pending_controls()
        self._chat_pending_ref.visible = bool(self._chat_pending_attachments)
        try:
            self._chat_pending_ref.update()
        except Exception:
            pass

    def _prepare_chat_picker(self, *, images_only: bool) -> None:
        def picked(files) -> None:
            self._stage_chat_attachments(files, images_only=images_only)

        self._files_callback = picked

    def _on_chat_paste_files(self, e) -> None:
        """输入框里直接粘贴截图时，图片会作为文件事件送进来。"""
        files = [
            item
            for item in list(getattr(e, "files", None) or [])
            if str(getattr(item, "mime_type", "") or "").lower().startswith(
                "image/"
            )
            or chat_attachment_kind(
                str(getattr(item, "name", "") or "")
            )
            == "图片"
        ]
        if not files:
            self._toast("粘贴的内容里没有可发送的图片")
            return
        self._stage_chat_attachments(files, images_only=True)

    async def _paste_chat_clipboard_image(self) -> None:
        """「粘贴截图」按钮：直接读取剪贴板图片，不需要先保存文件。"""
        try:
            raw = await self.clipboard.get_image()
        except Exception:
            raw = None
        if not raw:
            self._toast(
                "剪贴板里没有图片。请先截图或复制图片；"
                "也可以点输入框后直接按 Ctrl+V／⌘V"
            )
            return
        pasted = SimpleNamespace(
            name=f"粘贴截图_{datetime.now().strftime('%H%M%S')}.png",
            mime_type="image/png",
            bytes=bytes(raw),
        )
        self._stage_chat_attachments([pasted], images_only=True)

    def _stage_chat_attachments(self, files: list, *, images_only: bool) -> None:
        added = 0
        rejected_big = 0
        rejected_full = 0
        for picked in files:
            name = str(getattr(picked, "name", "") or "截图")
            raw = getattr(picked, "bytes", None)
            if not raw:
                continue
            data = bytes(raw)
            if len(data) > db.CHAT_MAX_ATTACHMENT_BYTES:
                rejected_big += 1
                continue
            if len(self._chat_pending_attachments) >= db.CHAT_MAX_ATTACHMENTS:
                rejected_full += 1
                continue
            self._chat_pending_attachments.append(
                {
                    "filename": Path(name).name,
                    "data": data,
                    "size": len(data),
                    "kind": chat_attachment_kind(name, images_only=images_only),
                }
            )
            added += 1
        self._chat_update_pending()
        limit_mb = db.CHAT_MAX_ATTACHMENT_BYTES // (1024 * 1024)
        if rejected_big:
            self._toast(f"有 {rejected_big} 个附件超过 {limit_mb} MB，没有加入")
        elif rejected_full:
            self._toast(f"一条消息最多带 {db.CHAT_MAX_ATTACHMENTS} 个附件")
        elif added:
            self._toast(f"已选好 {added} 个附件，点「发送」发到课堂频道")

    def _send_chat_message(self, e=None) -> None:
        user_id = self._my_user_id()
        if not user_id or self._chat_input is None:
            return
        body = str(self._chat_input.value or "").strip()
        pending = list(self._chat_pending_attachments)
        if not body and not pending:
            self._toast("请先写点内容，或者选择一张问题截图")
            return
        if len(body) > db.CHAT_MESSAGE_MAX_CHARS:
            self._toast(f"消息最多 {db.CHAT_MESSAGE_MAX_CHARS} 个字")
            return
        written: list[Path] = []
        attachments: list[dict] = []
        try:
            db.CHAT_DIR.mkdir(parents=True, exist_ok=True)
            for item in pending:
                suffix = re.sub(
                    r"[^a-z0-9.]",
                    "",
                    Path(item["filename"]).suffix.lower(),
                )[:10]
                if suffix == ".":
                    suffix = ""
                stored_name = f"chat_{secrets.token_hex(16)}{suffix}"
                path = db.CHAT_DIR / stored_name
                path.write_bytes(item["data"])
                written.append(path)
                attachments.append(
                    {
                        "stored_name": stored_name,
                        "filename": item["filename"],
                        "size": item["size"],
                        "kind": item["kind"],
                    }
                )
            db.add_chat_message(user_id, body, attachments)
        except (OSError, ValueError, PermissionError) as err:
            for path in written:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
            self._toast(str(err) or "发送失败，请再试一次")
            return
        self._chat_pending_attachments.clear()
        self._chat_signature = None
        self.render()
        self._toast("已发到课堂频道")

    def _open_chat_name_dialog(self) -> None:
        if not self._my_user_id():
            return
        name = _tf(
            "设备名称 *",
            self._ensure_chat_device_name(),
            width=DIALOG_WIDTH,
            hint_text="例如 讲台电脑、小王老师",
        )

        def save(e=None) -> None:
            name.error = None
            try:
                db.rename_chat_device(
                    self.chat_device_id,
                    self._my_user_id() or 0,
                    name.value or "",
                )
            except ValueError as err:
                name.error = str(err)
                name.update()
                return
            self.chat_device_name = (name.value or "").strip()
            self._finish("本机名称已修改")

        self._show(
            self._dialog(
                "修改本机名称",
                self._form_column(
                    [
                        name,
                        ft.Text(
                            "只用在这台设备上显示，方便同学认出是谁在发言。",
                            size=11,
                            color=ft.Colors.GREY_600,
                        ),
                    ]
                ),
                [
                    ft.TextButton("取消", on_click=self._close),
                    ft.Button("保存", on_click=save),
                ],
            )
        )

    async def _open_chat_image(self, attachment: dict) -> None:
        await self.launcher.launch_url(
            db.chat_attachment_url(attachment),
            web_only_window_name="_blank",
        )

    async def _download_chat_attachment(self, attachment: dict) -> None:
        await self.launcher.launch_url(
            db.chat_download_url(attachment),
            web_only_window_name="_blank",
        )

    def _chat_view(self) -> ft.Control:
        self._chat_view_active = True
        self._chat_heartbeat()
        self._ensure_chat_polling()
        messages = db.list_chat_messages(200)
        devices = db.list_chat_devices(self.chat_device_id)
        self._chat_signature = (
            tuple(
                (
                    int(row["id"]),
                    int(row.get("user_id") or 0),
                    row.get("body") or "",
                    tuple(int(a["id"]) for a in row.get("attachments", [])),
                )
                for row in messages
            ),
            tuple((str(row["id"]), str(row["name"])) for row in devices),
        )
        self._chat_messages_ref = ft.ListView(
            controls=self._chat_message_controls(messages),
            spacing=10,
            padding=12,
            reverse=True,
            build_controls_on_demand=False,
            expand=True,
        )
        self._chat_online_ref = ft.Text(
            self._chat_online_text(devices),
            size=11,
            color=ft.Colors.GREEN_700,
            max_lines=2,
            overflow=ft.TextOverflow.ELLIPSIS,
        )
        self._chat_pending_ref = ft.Column(
            self._chat_pending_controls(),
            visible=bool(self._chat_pending_attachments),
            spacing=5,
            tight=True,
            scroll=ft.ScrollMode.AUTO,
        )
        self._chat_input = ft.TextField(
            value="",
            hint_text="输入问题或回复；截图后可直接按 Ctrl+V／⌘V 粘贴",
            multiline=True,
            min_lines=2,
            max_lines=4,
            max_length=db.CHAT_MESSAGE_MAX_CHARS,
            dense=True,
            filled=True,
            fill_color=ft.Colors.GREY_50,
            border_radius=12,
            expand=True,
            on_paste_files=self._on_chat_paste_files,
        )
        limit_mb = db.CHAT_MAX_ATTACHMENT_BYTES // (1024 * 1024)
        composer = ft.Column(
            [
                self._chat_pending_ref,
                ft.Row(
                    [
                        ft.Button(
                            "粘贴截图",
                            icon=ft.Icons.CONTENT_PASTE,
                            on_click=lambda e: self.page.run_task(
                                self._paste_chat_clipboard_image
                            ),
                        ),
                        ft.TextButton(
                            "选图片或文件",
                            icon=ft.Icons.FOLDER_OPEN_OUTLINED,
                            on_click=lambda e: self._prepare_chat_picker(
                                images_only=False
                            ),
                            action=ft.PickFiles(
                                self.picker,
                                allow_multiple=True,
                                with_data=True,
                                compression_quality=0,
                                file_type=ft.FilePickerFileType.ANY,
                            ),
                        ),
                    ],
                    spacing=6,
                    wrap=True,
                    run_spacing=4,
                ),
                ft.Row(
                    [
                        self._chat_input,
                        ft.Button(
                            "发送",
                            icon=ft.Icons.SEND_ROUNDED,
                            on_click=self._send_chat_message,
                        ),
                    ],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.END,
                ),
                ft.Text(
                    f"仅登录本校系统的设备可见 · 一条消息最多 "
                    f"{db.CHAT_MAX_ATTACHMENTS} 个附件 · 单个不超过 {limit_mb} MB",
                    size=10,
                    color=ft.Colors.GREY_500,
                ),
            ],
            spacing=7,
            tight=True,
        )
        message_height = max(
            300,
            min(520, int((self.page.height or 800) - 390)),
        )
        wide = self.is_wide()
        header = ft.Row(
            [
                ft.Container(
                    ft.Icon(
                        ft.Icons.FORUM_OUTLINED,
                        size=21,
                        color=ft.Colors.BLUE_700,
                    ),
                    width=38,
                    height=38,
                    border_radius=10,
                    bgcolor=ft.Colors.BLUE_50,
                    alignment=ft.Alignment.CENTER,
                ),
                ft.Column(
                    [
                        ft.Text(
                            "课堂频道",
                            size=15,
                            weight=ft.FontWeight.W_600,
                        ),
                        self._chat_online_ref,
                    ],
                    spacing=1,
                    tight=True,
                    expand=True,
                ),
                ft.TextButton(
                    "改设备名" if wide else "本机名",
                    icon=ft.Icons.EDIT_OUTLINED,
                    tooltip=f"本机：{self.chat_device_name}",
                    on_click=lambda e: self._open_chat_name_dialog(),
                ),
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        return ft.Container(
            ft.Column(
                [
                    header,
                    ft.Container(
                        self._chat_messages_ref,
                        height=message_height,
                        border_radius=12,
                        bgcolor=ft.Colors.GREY_100,
                        border=ft.Border.all(1, ft.Colors.GREY_300),
                        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                    ),
                    composer,
                ],
                spacing=10,
                tight=True,
            ),
            padding=14,
            border_radius=12,
            bgcolor=ft.Colors.WHITE,
            border=ft.Border.all(1, ft.Colors.GREY_300),
        )


__all__ = [
    "ChatMixin",
    "chat_attachment_kind",
    "chat_time_text",
]
