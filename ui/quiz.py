"""答题工具：老师建题、组卷、发布，学生作答与查看结果。"""

from __future__ import annotations

import base64
import mimetypes
from pathlib import Path

import flet as ft

import db
from .common import DIALOG_WIDTH, _stored_name, _tf
from .files import _shrink_photo


class QuizMixin:
    """答题工具（ClassHoursApp 的一部分）。"""

    # ------------------------------------------------------------ 共用界面

    def _quiz_dialog_width(self) -> int:
        available = max(280, int(self.page.width or 420) - 32)
        return min(570, available)

    def _quiz_dialog_height(self) -> int:
        available = max(380, int(self.page.height or 760) - 130)
        return min(690, available)

    def _quiz_body_width(self) -> int:
        return min(900, max(280, int(self.page.width or 900) - 40))

    def _quiz_large_dialog(self, title: str, body, actions) -> ft.AlertDialog:
        return ft.AlertDialog(
            modal=True,
            title=ft.Text(title),
            content=ft.Container(
                body,
                width=self._quiz_dialog_width(),
                height=self._quiz_dialog_height(),
            ),
            actions=actions,
            scrollable=False,
        )

    def _quiz_image(
        self,
        file_id,
        *,
        width=None,
        height=160,
    ) -> ft.Control:
        if not file_id:
            return ft.Container()
        row = db.get_file(int(file_id))
        if row is None:
            return ft.Text(
                "图片不可用",
                size=12,
                color=ft.Colors.RED_700,
            )
        return ft.Image(
            src=db.file_url(row),
            width=width,
            height=height,
            fit=ft.BoxFit.CONTAIN,
        )

    def _quiz_answer_text(self, keys: list[str]) -> str:
        return "、".join(keys) if keys else "未答"

    def _quiz_question_preview(self, question: dict) -> str:
        text = (question.get("stem_text") or "").strip()
        if text:
            return text.replace("\n", " ")[:90]
        return "图片题干"

    def _quiz_type_chip(self, question_type: str) -> ft.Container:
        colors = {
            "单选题": (ft.Colors.BLUE_50, ft.Colors.BLUE_800),
            "多选题": (ft.Colors.INDIGO_50, ft.Colors.INDIGO_700),
            "判断题": (ft.Colors.TEAL_50, ft.Colors.TEAL_700),
        }
        bgcolor, color = colors.get(
            question_type, (ft.Colors.GREY_100, ft.Colors.GREY_700)
        )
        return ft.Container(
            ft.Text(
                question_type,
                size=11,
                weight=ft.FontWeight.W_600,
                color=color,
            ),
            padding=ft.Padding.symmetric(horizontal=8, vertical=4),
            border_radius=6,
            bgcolor=bgcolor,
        )

    def _quiz_status_color(self, status: str):
        if status == "已交卷":
            return ft.Colors.GREEN_700
        if status == "进行中":
            return ft.Colors.ORANGE_800
        return ft.Colors.GREY_700

    def _quiz_clear_picker_callback(self) -> None:
        self._files_callback = None

    # ------------------------------------------------------------ 老师端

    def _quiz_question_row(self, question: dict) -> ft.Container:
        stem = self._quiz_question_preview(question)
        option_bits = []
        for option in question.get("options", [])[:4]:
            text = (option.get("text") or "").strip()
            label = text[:24] if text else "图片选项"
            option_bits.append(
                ft.Text(f"{option['key']}. {label}", size=12, color=ft.Colors.GREY_700)
            )
        if len(question.get("options", [])) > 4:
            option_bits.append(
                ft.Text(
                    f"另有 {len(question['options']) - 4} 项",
                    size=12,
                    color=ft.Colors.GREY_600,
                )
            )
        image_count = int(bool(question.get("stem_image_file_id"))) + sum(
            1 for option in question.get("options", []) if option.get("image_file_id")
        )
        details = [
            ft.Row(
                [
                    self._quiz_type_chip(question["question_type"]),
                    ft.Text(
                        f"答案 {self._quiz_answer_text(question['correct_keys'])}",
                        size=11,
                        color=ft.Colors.GREY_600,
                    ),
                    *(
                        [
                            ft.Text(
                                f"{image_count} 张图片",
                                size=11,
                                color=ft.Colors.GREY_600,
                            )
                        ]
                        if image_count
                        else []
                    ),
                ],
                spacing=8,
                wrap=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Text(
                stem,
                size=14,
                weight=ft.FontWeight.W_600,
                color=ft.Colors.GREY_900,
                max_lines=2,
                overflow=ft.TextOverflow.ELLIPSIS,
            ),
            ft.Row(option_bits, spacing=10, wrap=True),
        ]
        return ft.Container(
            ft.Row(
                [
                    ft.Column(details, spacing=6, expand=True, tight=True),
                    ft.Row(
                        [
                            ft.IconButton(
                                ft.Icons.EDIT_OUTLINED,
                                tooltip="编辑题目",
                                on_click=lambda e, row=question: self._open_quiz_question_editor(
                                    row
                                ),
                            ),
                            ft.IconButton(
                                ft.Icons.DELETE_OUTLINE,
                                tooltip="删除题目",
                                on_click=lambda e, row=question: self._confirm(
                                    "删除题目",
                                    f"确定删除「{self._quiz_question_preview(row)}」吗？"
                                    "已发布任务里的历史题目不会改变。",
                                    lambda: db.delete_quiz_question(
                                        self._my_user_id() or 0, row["id"]
                                    ),
                                    done_text="题目已删除",
                                ),
                            ),
                        ],
                        spacing=0,
                    ),
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
            padding=12,
            border_radius=10,
            bgcolor=ft.Colors.GREY_50,
        )

    def _quiz_paper_row(self, paper: dict) -> ft.Container:
        published = int(paper.get("published_count") or 0)
        return ft.Container(
            ft.Row(
                [
                    ft.Column(
                        [
                            ft.Text(
                                paper["title"],
                                size=15,
                                weight=ft.FontWeight.W_600,
                            ),
                            ft.Text(
                                f"{paper['question_count']} 道题 · "
                                f"{db.num_text(paper['total_points'])} 分 · "
                                f"已发 {published} 人",
                                size=12,
                                color=ft.Colors.GREY_600,
                            ),
                            *(
                                [
                                    ft.Text(
                                        paper["note"],
                                        size=12,
                                        color=ft.Colors.GREY_700,
                                        max_lines=2,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    )
                                ]
                                if (paper.get("note") or "").strip()
                                else []
                            ),
                        ],
                        spacing=3,
                        expand=True,
                        tight=True,
                    ),
                    ft.Row(
                        [
                            ft.Button(
                                "发布",
                                icon=ft.Icons.SEND_OUTLINED,
                                disabled=not int(paper.get("question_count") or 0),
                                on_click=lambda e, row=paper: self._open_quiz_publish_dialog(
                                    row
                                ),
                            ),
                            ft.IconButton(
                                ft.Icons.DELETE_OUTLINE,
                                tooltip="删除试卷",
                                on_click=lambda e, row=paper: self._confirm(
                                    "删除试卷",
                                    f"确定删除「{row['title']}」吗？已经发布给学生的任务仍会保留。",
                                    lambda: db.delete_quiz_paper(
                                        self._my_user_id() or 0, row["id"]
                                    ),
                                    done_text="试卷已删除",
                                ),
                            ),
                        ],
                        spacing=4,
                    ),
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=12,
            border_radius=10,
            bgcolor=ft.Colors.GREY_50,
        )

    def _quiz_attempt_row(self, attempt: dict) -> ft.Container:
        status = attempt["status"]
        if status == "已交卷":
            score_text = (
                f"{db.num_text(attempt.get('score') or 0)} / "
                f"{db.num_text(attempt.get('max_score') or 0)} 分"
            )
        else:
            score_text = "作答中"
        return ft.Container(
            ft.Row(
                [
                    ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Text(
                                        attempt["student_name"],
                                        size=14,
                                        weight=ft.FontWeight.W_600,
                                    ),
                                    ft.Text(
                                        status,
                                        size=11,
                                        weight=ft.FontWeight.W_600,
                                        color=self._quiz_status_color(status),
                                    ),
                                ],
                                spacing=8,
                            ),
                            ft.Text(
                                attempt["title_snapshot"],
                                size=12,
                                color=ft.Colors.GREY_700,
                            ),
                            ft.Text(
                                score_text
                                + (
                                    f" · {attempt['submitted_at']}"
                                    if attempt.get("submitted_at")
                                    else ""
                                ),
                                size=11,
                                color=ft.Colors.GREY_600,
                            ),
                        ],
                        spacing=2,
                        expand=True,
                        tight=True,
                    ),
                    ft.TextButton(
                        "查看",
                        on_click=lambda e, row=attempt: self._open_quiz_attempt_result(
                            row
                        ),
                    ),
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=10,
            border_radius=10,
            bgcolor=ft.Colors.GREY_50,
        )

    def _quiz_tools_view(self, *, show_heading: bool = True) -> ft.Control:
        if self.is_student() or not self.user:
            return ft.Column()
        user_id = self._my_user_id() or 0
        questions = db.list_quiz_questions(user_id)
        papers = db.list_quiz_papers(user_id)
        attempts = db.list_quiz_attempts(user_id, limit=12)
        question_body: ft.Control
        if questions:
            question_body = ft.Column(
                [self._quiz_question_row(row) for row in questions[:30]],
                spacing=8,
            )
        else:
            question_body = ft.Container(
                ft.Text(
                    "还没有题目。先新建一道题，再从题库选择题目组成试卷。",
                    size=12,
                    color=ft.Colors.GREY_600,
                ),
                padding=14,
                border_radius=10,
                bgcolor=ft.Colors.GREY_50,
            )
        paper_body: ft.Control
        if papers:
            paper_body = ft.Column(
                [self._quiz_paper_row(row) for row in papers],
                spacing=8,
            )
        else:
            paper_body = ft.Container(
                ft.Text(
                    "还没有试卷。题库准备好后，点「新建试卷」选择题目。",
                    size=12,
                    color=ft.Colors.GREY_600,
                ),
                padding=14,
                border_radius=10,
                bgcolor=ft.Colors.GREY_50,
            )
        attempt_body: ft.Control
        if attempts:
            attempt_body = ft.Column(
                [self._quiz_attempt_row(row) for row in attempts],
                spacing=8,
            )
        else:
            attempt_body = ft.Container(
                ft.Text(
                    "还没有学生开始作答。发布试卷后，这里会显示作答和成绩。",
                    size=12,
                    color=ft.Colors.GREY_600,
                ),
                padding=14,
                border_radius=10,
                bgcolor=ft.Colors.GREY_50,
            )
        controls: list[ft.Control] = []
        if show_heading:
            controls.append(
                ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text(
                                    "答题工具",
                                    size=18,
                                    weight=ft.FontWeight.BOLD,
                                ),
                                ft.Text(
                                    "题库、客观题自动判分与发布记录。",
                                    size=12,
                                    color=ft.Colors.GREY_600,
                                ),
                            ],
                            spacing=2,
                            expand=True,
                        ),
                        ft.Row(
                            [
                                ft.TextButton(
                                    "新建试卷",
                                    icon=ft.Icons.ARTICLE_OUTLINED,
                                    on_click=lambda e: self._open_quiz_paper_dialog(),
                                ),
                                ft.Button(
                                    "新建题目",
                                    icon=ft.Icons.ADD,
                                    on_click=lambda e: self._open_quiz_question_editor(),
                                ),
                            ],
                            spacing=4,
                        ),
                    ],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
            )
        controls.extend(
            [
                self._section(
                    f"题库（{len(questions)}）",
                    question_body,
                    action=ft.Text(
                        "单选题 · 多选题 · 判断题",
                        size=11,
                        color=ft.Colors.GREY_500,
                    ),
                ),
                self._section(f"试卷（{len(papers)}）", paper_body),
                self._section("近期作答", attempt_body),
            ]
        )
        return ft.Column(controls, spacing=12)

    # ------------------------------------------------------------ 老师建题

    def _open_quiz_question_editor(self, question: dict | None = None) -> None:
        if self.is_student():
            return
        field_width = self._quiz_dialog_width() - 48
        existing = None
        if question is not None:
            existing = db.get_quiz_question(
                self._my_user_id() or 0, question["id"]
            )
        if existing:
            state = {
                "type": existing["question_type"],
                "stem_text": existing["stem_text"],
                "stem_image_file_id": existing["stem_image_file_id"],
                "stem_pending": None,
                "options": [
                    {
                        "key": option["key"],
                        "text": option.get("text") or "",
                        "image_file_id": option.get("image_file_id"),
                        "pending": None,
                    }
                    for option in existing["options"]
                ],
                "correct": set(existing["correct_keys"]),
            }
        else:
            state = {
                "type": "单选题",
                "stem_text": "",
                "stem_image_file_id": None,
                "stem_pending": None,
                "options": [
                    {
                        "key": key,
                        "text": "",
                        "image_file_id": None,
                        "pending": None,
                    }
                    for key in "ABCD"
                ],
                "correct": set(),
            }

        question_type = ft.Dropdown(
            label="题型",
            value=state["type"],
            options=[
                ft.DropdownOption(key=kind, text=kind)
                for kind in db.QUIZ_TYPES
            ],
            dense=True,
            width=field_width,
        )
        stem = ft.TextField(
            label="题干文字",
            value=state["stem_text"],
            multiline=True,
            min_lines=3,
            max_lines=7,
            hint_text="可以只上传图片，文字和图片至少填写一项",
            width=field_width,
        )
        explanation = ft.TextField(
            label="答案解析",
            value=(existing or {}).get("explanation", ""),
            multiline=True,
            min_lines=2,
            max_lines=5,
            hint_text="交卷后向学生展示，可不填",
            width=field_width,
        )
        stem_image_holder = ft.Column([], spacing=6, tight=True)
        options_holder = ft.Column([], spacing=8, tight=True)
        feedback = ft.Text("", size=12, color=ft.Colors.RED_700)

        def data_url(source) -> str:
            name = getattr(source, "name", "") or "image.jpg"
            mime = mimetypes.guess_type(name)[0] or "image/jpeg"
            data = bytes(getattr(source, "bytes", b"") or b"")
            return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"

        def preview_for(file_id, pending) -> ft.Control:
            if pending is not None:
                return ft.Image(
                    src=data_url(pending),
                    height=150,
                    fit=ft.BoxFit.CONTAIN,
                )
            image = self._quiz_image(file_id, height=150)
            return image

        def render_stem_image() -> None:
            pending = state["stem_pending"]
            file_id = state["stem_image_file_id"]
            has_image = bool(pending or file_id)
            preview = preview_for(file_id, pending)
            controls: list[ft.Control] = []
            if has_image and not (
                isinstance(preview, ft.Container) and preview.content is None
            ):
                controls.append(preview)
                controls.append(
                    ft.TextButton(
                        "移除题干图片",
                        icon=ft.Icons.CLOSE,
                        on_click=remove_stem_image,
                    )
                )
            stem_image_holder.controls = controls

        def choose_stem_image(e=None) -> None:
            def picked(files: list) -> None:
                if not files:
                    return
                state["stem_pending"] = files[0]
                render_stem_image()
                stem_image_holder.update()

            picked._keep_after_pick = True
            self._files_callback = picked

        def remove_stem_image(e=None) -> None:
            state["stem_image_file_id"] = None
            state["stem_pending"] = None
            render_stem_image()
            stem_image_holder.update()

        def set_correct(key: str, checked: bool) -> None:
            if checked:
                if state["type"] in ("单选题", "判断题"):
                    state["correct"] = {key}
                else:
                    state["correct"].add(key)
            else:
                state["correct"].discard(key)

        def choose_option_image(index: int):
            def prepare(e=None) -> None:
                def picked(files: list) -> None:
                    if not files:
                        return
                    state["options"][index]["pending"] = files[0]
                    render_options()
                    options_holder.update()

                picked._keep_after_pick = True
                self._files_callback = picked

            return prepare

        def remove_option_image(index: int, e=None) -> None:
            state["options"][index]["image_file_id"] = None
            state["options"][index]["pending"] = None
            render_options()
            options_holder.update()

        def option_row(index: int, option: dict) -> ft.Control:
            key = option["key"]
            judgement = state["type"] == "判断题"
            text_field = ft.TextField(
                value=option.get("text") or "",
                dense=True,
                read_only=judgement,
                hint_text="选项文字",
                expand=True,
                on_change=lambda e, i=index: state["options"][i].__setitem__(
                    "text", e.control.value or ""
                ),
            )
            correct_box = ft.Checkbox(
                label="正确答案",
                value=key in state["correct"],
                on_change=lambda e, k=key: (
                    set_correct(k, bool(e.control.value)),
                    render_options(),
                    options_holder.update(),
                ),
            )
            image_button = ft.Button(
                "图片",
                icon=ft.Icons.ADD_PHOTO_ALTERNATE,
                on_click=choose_option_image(index),
                action=ft.PickFiles(
                    self.picker,
                    allow_multiple=False,
                    with_data=True,
                    compression_quality=0,
                    file_type=ft.FilePickerFileType.IMAGE,
                ),
            )
            preview = preview_for(
                option.get("image_file_id"), option.get("pending")
            )
            image_controls = []
            if not (
                isinstance(preview, ft.Container) and preview.content is None
            ):
                image_controls = [
                    preview,
                    ft.TextButton(
                        "移除图片",
                        icon=ft.Icons.CLOSE,
                        on_click=lambda e, i=index: remove_option_image(i),
                    ),
                ]
            delete_button = (
                ft.IconButton(
                    ft.Icons.REMOVE_CIRCLE_OUTLINE,
                    tooltip="删除这个选项",
                    on_click=lambda e, i=index: remove_option(i),
                )
                if not judgement and len(state["options"]) > 2
                else ft.Container()
            )
            return ft.Container(
                ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Container(
                                    ft.Text(
                                        key,
                                        size=13,
                                        weight=ft.FontWeight.W_600,
                                        color=ft.Colors.BLUE_800,
                                    ),
                                    width=28,
                                    height=28,
                                    bgcolor=ft.Colors.BLUE_50,
                                    border_radius=6,
                                    alignment=ft.Alignment.CENTER,
                                ),
                                text_field,
                                delete_button,
                            ],
                            spacing=6,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        ft.Row(
                            [correct_box, image_button, *image_controls],
                            spacing=8,
                            wrap=True,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    ],
                    spacing=6,
                    tight=True,
                ),
                padding=10,
                bgcolor=ft.Colors.GREY_50,
                border_radius=10,
            )

        def remove_option(index: int) -> None:
            if len(state["options"]) <= 2:
                return
            removed_key = state["options"][index]["key"]
            state["correct"].discard(removed_key)
            state["options"].pop(index)
            for position, item in enumerate(state["options"]):
                new_key = "ABCDEFGH"[position]
                old_key = item["key"]
                if old_key != new_key:
                    if old_key in state["correct"]:
                        state["correct"].discard(old_key)
                        state["correct"].add(new_key)
                    item["key"] = new_key
            render_options()
            options_holder.update()

        def add_option(e=None) -> None:
            if len(state["options"]) >= 8:
                return
            key = "ABCDEFGH"[len(state["options"])]
            state["options"].append(
                {
                    "key": key,
                    "text": "",
                    "image_file_id": None,
                    "pending": None,
                }
            )
            render_options()
            options_holder.update()

        def render_options() -> None:
            if state["type"] == "判断题":
                if len(state["options"]) != 2:
                    state["options"] = [
                        {
                            "key": "A",
                            "text": "正确",
                            "image_file_id": None,
                            "pending": None,
                        },
                        {
                            "key": "B",
                            "text": "错误",
                            "image_file_id": None,
                            "pending": None,
                        },
                    ]
                for index, label in enumerate(("正确", "错误")):
                    state["options"][index]["text"] = label
                    state["options"][index]["key"] = "AB"[index]
                state["correct"] &= {"A", "B"}
            options_holder.controls = [
                option_row(index, option)
                for index, option in enumerate(state["options"])
            ]
            add_option_button.visible = state["type"] != "判断题"

        def change_type(e=None) -> None:
            new_type = question_type.value or "单选题"
            state["type"] = new_type
            if new_type == "判断题":
                render_options()
            elif len(state["options"]) < 2:
                state["options"] = [
                    {
                        "key": key,
                        "text": "",
                        "image_file_id": None,
                        "pending": None,
                    }
                    for key in "ABCD"
                ]
                render_options()
            else:
                render_options()
            options_holder.update()

        question_type.on_change = change_type

        def close_editor(e=None) -> None:
            self._files_callback = None
            self._close()

        def upload_image(question_id: int, kind: str, source) -> int:
            name = getattr(source, "name", "") or "图片"
            data = bytes(getattr(source, "bytes", b"") or b"")
            if not data:
                raise ValueError("图片内容为空")
            suffix = Path(name).suffix.lower()[:10]
            data, suffix = _shrink_photo(data, suffix)
            stored = _stored_name(
                name,
                prefix=f"quiz_q{question_id}" if question_id else "quiz_draft",
            )
            if suffix:
                stored = f"{Path(stored).stem}{suffix}"
            (db.UPLOAD_DIR / stored).write_bytes(data)
            return db.add_file(
                "quiz_question",
                question_id,
                kind,
                name,
                stored,
                len(data),
                uploaded_by_user_id=self._my_user_id(),
            )

        def save(e=None) -> None:
            feedback.value = ""
            temp_file_ids: list[int] = []
            question_id: int | None = None
            save_stem_image_id = state["stem_image_file_id"]
            save_options = [
                {
                    "key": option["key"],
                    "text": option.get("text") or "",
                    "image_file_id": option.get("image_file_id"),
                }
                for option in state["options"]
            ]
            try:
                upload_owner_id = int(existing["id"]) if existing else 0
                if state["stem_pending"] is not None:
                    save_stem_image_id = upload_image(
                        upload_owner_id,
                        "题干图片",
                        state["stem_pending"],
                    )
                    temp_file_ids.append(save_stem_image_id)
                for index, option in enumerate(state["options"]):
                    if option.get("pending") is None:
                        continue
                    save_options[index]["image_file_id"] = upload_image(
                        upload_owner_id,
                        f"选项图片:{option['key']}",
                        option["pending"],
                    )
                    temp_file_ids.append(save_options[index]["image_file_id"])
                question_id = db.save_quiz_question(
                    self._my_user_id() or 0,
                    existing["id"] if existing else None,
                    state["type"],
                    stem.value or "",
                    save_stem_image_id,
                    save_options,
                    sorted(state["correct"]),
                    explanation.value or "",
                )
                if not existing:
                    for file_id in temp_file_ids:
                        db.set_file_owner(
                            file_id,
                            "quiz_question",
                            question_id,
                        )
                state["stem_image_file_id"] = save_stem_image_id
                if state["stem_pending"] is not None:
                    state["stem_pending"] = None
                for index, option in enumerate(state["options"]):
                    option["image_file_id"] = save_options[index]["image_file_id"]
                    if option.get("pending") is not None:
                        option["pending"] = None
            except (PermissionError, ValueError, OSError) as err:
                if question_id is None:
                    for file_id in temp_file_ids:
                        db.delete_file(file_id)
                feedback.value = str(err)
                feedback.update()
                return
            self._files_callback = None
            self.page.pop_dialog()
            self.render()
            self._toast("题目已更新" if existing else "题目已添加")

        add_option_button = ft.TextButton(
            "添加选项",
            icon=ft.Icons.ADD,
            on_click=add_option,
        )
        stem_image_button = ft.Button(
            "选择题干图片",
            icon=ft.Icons.ADD_PHOTO_ALTERNATE,
            on_click=choose_stem_image,
            action=ft.PickFiles(
                self.picker,
                allow_multiple=False,
                with_data=True,
                compression_quality=0,
                file_type=ft.FilePickerFileType.IMAGE,
            ),
        )
        render_stem_image()
        render_options()
        body = ft.Column(
            [
                question_type,
                stem,
                ft.Row([stem_image_button], spacing=6),
                stem_image_holder,
                ft.Divider(height=1, color=ft.Colors.GREY_200),
                ft.Row(
                    [
                        ft.Text(
                            "选项与答案",
                            size=14,
                            weight=ft.FontWeight.W_600,
                            expand=True,
                        ),
                        add_option_button,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                options_holder,
                explanation,
                feedback,
            ],
            spacing=10,
            scroll=ft.ScrollMode.AUTO,
        )
        self._show(
            self._quiz_large_dialog(
                "编辑题目" if existing else "新建题目",
                body,
                [
                    ft.TextButton("取消", on_click=close_editor),
                    ft.Button(
                        "保存修改" if existing else "添加题目",
                        on_click=save,
                    ),
                ],
            )
        )

    # ------------------------------------------------------------ 组卷发布

    def _open_quiz_paper_dialog(self) -> None:
        if self.is_student():
            return
        questions = db.list_quiz_questions(self._my_user_id() or 0)
        if not questions:
            self._toast("请先添加题目")
            return
        title = _tf("试卷名称 *", hint_text="例如 循环结构周末练习")
        title.width = self._quiz_dialog_width() - 48
        note = ft.TextField(
            label="说明",
            value="",
            multiline=True,
            min_lines=2,
            max_lines=4,
            hint_text="例如：先独立完成，再检查错题",
            width=self._quiz_dialog_width() - 48,
        )
        boxes: list[tuple[dict, ft.Checkbox]] = []
        rows = []
        for question in questions:
            box = ft.Checkbox(
                value=True,
                label=self._quiz_question_preview(question),
            )
            boxes.append((question, box))
            rows.append(
                ft.Column(
                    [
                        ft.Row(
                            [
                                self._quiz_type_chip(question["question_type"]),
                                box,
                            ],
                            spacing=6,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            wrap=True,
                        )
                    ],
                    spacing=0,
                    tight=True,
                )
            )
        feedback = ft.Text("", size=12, color=ft.Colors.RED_700)

        def save(e=None) -> None:
            selected = [q["id"] for q, box in boxes if box.value]
            try:
                db.create_quiz_paper(
                    self._my_user_id() or 0,
                    title.value or "",
                    note.value or "",
                    selected,
                )
            except (PermissionError, ValueError) as err:
                feedback.value = str(err)
                feedback.update()
                return
            self._close()
            self.render()
            self._toast("试卷已创建，可以发布给学生")

        self._show(
            self._quiz_large_dialog(
                "新建试卷",
                ft.Column(
                    [
                        title,
                        note,
                        ft.Text(
                            "选择题目（每题默认 10 分）",
                            size=13,
                            weight=ft.FontWeight.W_600,
                        ),
                        ft.Column(rows, spacing=6, scroll=ft.ScrollMode.AUTO),
                        feedback,
                    ],
                    spacing=10,
                    scroll=ft.ScrollMode.AUTO,
                ),
                [
                    ft.TextButton("取消", on_click=self._close),
                    ft.Button("创建试卷", on_click=save),
                ],
            )
        )

    def _open_quiz_publish_dialog(self, paper: dict) -> None:
        students = [
            dict(row)
            for row in db.list_students(status="在读")
            if self.is_admin()
            or int(row["owner_teacher_id"] or 0) == (self._my_user_id() or 0)
            or self._can_manage_student(row["id"])
        ]
        if not students:
            self._toast("没有可发布的在读学员")
            return
        boxes: list[tuple[dict, ft.Checkbox]] = []
        rows = []
        for student in students:
            box = ft.Checkbox(
                value=False,
                label=f"{student['name']} · {student['grade'] or '未填年级'}",
            )
            boxes.append((student, box))
            rows.append(box)
        feedback = ft.Text("", size=12, color=ft.Colors.RED_700)

        def publish(e=None) -> None:
            selected = [student["id"] for student, box in boxes if box.value]
            try:
                result = db.publish_quiz_paper(
                    self._my_user_id() or 0,
                    paper["id"],
                    selected,
                )
            except (PermissionError, ValueError) as err:
                feedback.value = str(err)
                feedback.update()
                return
            self._close()
            self.render()
            skipped = len(result["skipped"])
            message = f"已发布给 {result['created']} 名学生"
            if skipped:
                message += f"，{skipped} 人之前已经收到"
            self._toast(message)

        self._show(
            self._quiz_large_dialog(
                "发布试卷",
                ft.Column(
                    [
                        ft.Text(
                            f"{paper['title']} · {paper['question_count']} 题 · "
                            f"{db.num_text(paper['total_points'])} 分",
                            size=13,
                            weight=ft.FontWeight.W_600,
                        ),
                        ft.Text(
                            "每位学生的题目、选项顺序和分数会在发布这一刻固定下来。"
                            "单选、多选选项按学生打乱，判断题保持正确／错误顺序。",
                            size=11,
                            color=ft.Colors.GREY_600,
                        ),
                        ft.Column(rows, spacing=4, scroll=ft.ScrollMode.AUTO),
                        feedback,
                    ],
                    spacing=10,
                    scroll=ft.ScrollMode.AUTO,
                ),
                [
                    ft.TextButton("取消", on_click=self._close),
                    ft.Button("发布", icon=ft.Icons.SEND, on_click=publish),
                ],
            )
        )

    def _open_quiz_attempt_result(self, attempt: dict) -> None:
        detail = db.get_quiz_attempt_for_author(
            self._my_user_id() or 0, attempt["id"]
        )
        if detail is None:
            self._toast("找不到这次作答")
            return
        if detail.get("status") != "已交卷":
            self._show(
                self._dialog(
                    f"{detail['student_name']} · 正在作答",
                    ft.Column(
                        [
                            self._quiz_score_summary(detail),
                            ft.Text(
                                "学生还没有交卷，暂不判分。现在只能看到作答进度。",
                                size=12,
                                color=ft.Colors.GREY_700,
                            ),
                        ],
                        spacing=10,
                        tight=True,
                    ),
                    [ft.TextButton("关闭", on_click=self._close)],
                )
            )
            return
        questions = {int(q["id"]): q for q in detail["questions"]}
        results = {int(r["question_id"]): r for r in detail["results"]}
        cards = []
        for index, question in enumerate(detail["questions"], start=1):
            result = results.get(int(question["id"]), {})
            correct = bool(result.get("correct"))
            cards.append(
                self._quiz_result_question_card(
                    index,
                    question,
                    result,
                    student_view=False,
                    width=self._quiz_dialog_width() - 48,
                )
            )
        self._show(
            self._quiz_large_dialog(
                f"{detail['student_name']} · 作答结果",
                ft.Column(
                    [
                        self._quiz_score_summary(detail),
                        *cards,
                    ],
                    spacing=10,
                    scroll=ft.ScrollMode.AUTO,
                ),
                [ft.TextButton("关闭", on_click=self._close)],
            )
        )

    # ------------------------------------------------------------ 结果展示

    def _quiz_score_summary(self, attempt: dict) -> ft.Container:
        status = attempt.get("status") or ""
        score = float(attempt.get("score") or 0)
        max_score = float(attempt.get("max_score") or 0)
        if status == "已交卷":
            value = f"{db.num_text(score)} / {db.num_text(max_score)}"
            caption = "本次得分"
        else:
            value = f"{len(attempt.get('answers', {}))} 题已答"
            caption = "作答进度"
        return ft.Container(
            ft.Row(
                [
                    ft.Column(
                        [
                            ft.Text(caption, size=11, color=ft.Colors.BLUE_800),
                            ft.Text(
                                value,
                                size=24,
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.BLUE_800,
                            ),
                        ],
                        spacing=1,
                        tight=True,
                        expand=True,
                    ),
                    ft.Column(
                        [
                            ft.Text(
                                attempt.get("title_snapshot") or "答题",
                                size=13,
                                weight=ft.FontWeight.W_600,
                            ),
                            ft.Text(
                                (
                                    f"{attempt.get('student_name')} · "
                                    if attempt.get("student_name")
                                    else ""
                                )
                                + status
                                + (
                                    f" · {attempt['submitted_at']}"
                                    if attempt.get("submitted_at")
                                    else ""
                                ),
                                size=11,
                                color=ft.Colors.GREY_700,
                            ),
                        ],
                        spacing=2,
                        horizontal_alignment=ft.CrossAxisAlignment.END,
                        tight=True,
                    ),
                ],
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=14,
            border_radius=10,
            bgcolor=ft.Colors.BLUE_50,
        )

    def _quiz_result_question_card(
        self,
        index: int,
        question: dict,
        result: dict,
        *,
        student_view: bool,
        width: int | None = None,
    ) -> ft.Container:
        card_width = width or self._quiz_body_width()
        selected = [str(key) for key in result.get("selected", [])]
        correct_keys = [str(key) for key in result.get("correct_keys", [])]
        correct = bool(result.get("correct"))
        points = float(result.get("points") or question.get("points") or 0)
        earned = float(result.get("earned") or 0)
        status_color = ft.Colors.GREEN_700 if correct else ft.Colors.RED_700
        status_text = "答对" if correct else "未答对"
        controls: list[ft.Control] = [
            ft.Text(
                f"第 {index} 题 · {question['question_type']} · {status_text} · "
                f"{db.num_text(earned)} / {db.num_text(points)} 分",
                size=13,
                weight=ft.FontWeight.W_600,
                color=status_color,
            )
        ]
        if (question.get("stem_text") or "").strip():
            controls.append(
                ft.Text(
                    question["stem_text"],
                    size=(16 if student_view else 14),
                )
            )
        if question.get("stem_image_file_id"):
            controls.append(
                ft.Container(
                    self._quiz_image(
                        question["stem_image_file_id"],
                        width=max(220, card_width - 48),
                        height=220,
                    ),
                    padding=8,
                    border_radius=8,
                    bgcolor=ft.Colors.GREY_50,
                )
            )
        for option in question.get("options", []):
            parts = [option.get("text") or "图片选项"]
            if option["key"] in correct_keys:
                parts.append("正确答案")
            if option["key"] in selected:
                parts.append("你的选择")
            controls.append(
                ft.Text(
                    f"{option['key']}. " + " · ".join(parts),
                    size=13,
                    color=(
                        ft.Colors.GREEN_800
                        if option["key"] in correct_keys
                        else ft.Colors.RED_700
                        if option["key"] in selected
                        else ft.Colors.GREY_800
                    ),
                )
            )
            if option.get("image_file_id"):
                controls.append(
                    ft.Container(
                        self._quiz_image(
                            option["image_file_id"],
                            width=max(180, card_width - 84),
                            height=160,
                        ),
                        padding=6,
                        margin=ft.Margin.only(left=22),
                        border_radius=8,
                        bgcolor=ft.Colors.GREY_50,
                    )
                )
        controls.append(
            ft.Text(
                f"你的答案：{self._quiz_answer_text(selected)} · "
                f"正确答案：{self._quiz_answer_text(correct_keys)}",
                size=12,
                color=ft.Colors.GREY_700,
            )
        )
        if (question.get("explanation") or "").strip():
            controls.append(
                ft.Text(
                    "解析：" + question["explanation"],
                    size=12,
                    color=ft.Colors.BLUE_800,
                )
            )
        return self._card(
            ft.Column(controls, spacing=7),
            width=card_width,
        )

    # ------------------------------------------------------------ 学生端

    def _student_quiz_row(self, assignment: dict) -> ft.Container:
        status = assignment.get("status") or "待作答"
        action_text = "查看结果" if status == "已交卷" else (
            "继续作答" if status == "进行中" else "开始答题"
        )
        return ft.Container(
            ft.Row(
                [
                    ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Text(
                                        assignment["title_snapshot"],
                                        size=15,
                                        weight=ft.FontWeight.W_600,
                                        expand=True,
                                    ),
                                    ft.Text(
                                        status,
                                        size=11,
                                        weight=ft.FontWeight.W_600,
                                        color=self._quiz_status_color(status),
                                    ),
                                ],
                                spacing=8,
                            ),
                            ft.Text(
                                f"{assignment['question_count']} 道题 · "
                                f"{db.num_text(assignment['max_score'])} 分"
                                + (
                                    f" · {db.num_text(assignment['score'])} 分"
                                    if status == "已交卷"
                                    else ""
                                ),
                                size=12,
                                color=ft.Colors.GREY_600,
                            ),
                        ],
                        spacing=3,
                        expand=True,
                        tight=True,
                    ),
                    ft.Button(
                        action_text,
                        icon=ft.Icons.ARROW_FORWARD,
                        on_click=lambda e, row=assignment: self._start_student_quiz(
                            row["id"]
                        ),
                    ),
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=12,
            border_radius=10,
            bgcolor=ft.Colors.GREY_50,
        )

    def _student_quiz_card(self, student: dict) -> ft.Container | None:
        assignments = db.list_student_quiz_assignments(student["id"])
        if not assignments:
            return None
        pending = sum(
            1 for row in assignments if row.get("status") != "已交卷"
        )
        rows = [self._student_quiz_row(row) for row in assignments[:8]]
        return self._section(
            f"答题任务（待完成 {pending}）",
            ft.Column(rows, spacing=8),
            action=ft.Text(
                "完成后自动判分" if pending else "已完成",
                size=11,
                color=ft.Colors.GREY_500,
            ),
        )

    def _start_student_quiz(self, assignment_id: int) -> None:
        student_id = int((self.user or {}).get("student_id") or 0)
        if not student_id:
            self._toast("账号没有绑定学员")
            return
        try:
            attempt_id = db.start_quiz_attempt(assignment_id, student_id)
            attempt = db.get_quiz_attempt(student_id, attempt_id)
        except (PermissionError, ValueError) as err:
            self._toast(str(err))
            return
        if attempt is None:
            self._toast("找不到这次作答")
            return
        self.quiz_attempt_id = attempt_id
        self.quiz_question_index = 0
        self.quiz_draft = {
            str(qid): list(keys)
            for qid, keys in (attempt.get("answers") or {}).items()
        }
        self.render()

    def _close_student_quiz(self) -> None:
        self.quiz_attempt_id = None
        self.quiz_question_index = 0
        self.quiz_draft = {}
        self.tab = 0
        self.render()

    def _quiz_answer_controls(
        self,
        question: dict,
        attempt_id: int,
        saved_text: ft.Text,
        on_saved=None,
    ) -> tuple[ft.Control, ft.Text]:
        qid = str(question["id"])
        selected = list(self.quiz_draft.get(qid, []))
        note = ft.Text(
            "可多选，答完可继续下一题" if question["question_type"] == "多选题"
            else "",
            size=11,
            color=ft.Colors.GREY_600,
            visible=question["question_type"] == "多选题",
        )

        def persist(values: list[str]) -> None:
            self.quiz_draft[qid] = list(dict.fromkeys(values))
            try:
                db.save_quiz_answers(
                    attempt_id,
                    int((self.user or {}).get("student_id") or 0),
                    self.quiz_draft,
                )
            except (PermissionError, ValueError) as err:
                saved_text.value = f"保存失败：{err}"
                saved_text.color = ft.Colors.RED_700
                saved_text.update()
                return
            saved_text.value = "答案已保存"
            saved_text.color = ft.Colors.GREEN_700
            saved_text.update()
            if on_saved is not None:
                on_saved()

        if question["question_type"] == "多选题":
            rows = []
            for option in question.get("options", []):
                box = ft.Checkbox(
                    value=option["key"] in selected,
                    label=f"{option['key']}. "
                    + ((option.get("text") or "").strip() or "图片选项"),
                    on_change=lambda e, key=option["key"]: persist(
                        (
                            list(self.quiz_draft.get(qid, []))
                            + [key]
                        )
                        if e.control.value
                        else [
                            value
                            for value in self.quiz_draft.get(qid, [])
                            if value != key
                        ]
                    ),
                )
                rows.append(
                    ft.Container(
                        ft.Column(
                            [
                                box,
                                *(
                                    [
                                        self._quiz_image(
                                            option.get("image_file_id"),
                                            height=180,
                                        )
                                    ]
                                    if option.get("image_file_id")
                                    else []
                                ),
                            ],
                            spacing=6,
                            tight=True,
                        ),
                        padding=10,
                        border=ft.Border.all(1, ft.Colors.GREY_300),
                        border_radius=9,
                        bgcolor=ft.Colors.WHITE,
                    )
                )
            return ft.Column(rows, spacing=8), note

        radios = []
        for option in question.get("options", []):
            radios.append(
                ft.Container(
                    ft.Column(
                        [
                            ft.Radio(
                                value=option["key"],
                                label=f"{option['key']}. "
                                + (
                                    (option.get("text") or "").strip()
                                    or "图片选项"
                                ),
                            ),
                            *(
                                [
                                    self._quiz_image(
                                        option.get("image_file_id"),
                                        height=180,
                                    )
                                ]
                                if option.get("image_file_id")
                                else []
                            ),
                        ],
                        spacing=6,
                        tight=True,
                    ),
                    padding=8,
                    border=ft.Border.all(1, ft.Colors.GREY_300),
                    border_radius=9,
                    bgcolor=ft.Colors.WHITE,
                )
            )
        group = ft.RadioGroup(
            content=ft.Column(radios, spacing=8),
            value=selected[0] if selected else None,
            on_change=lambda e: persist(
                [e.control.value] if e.control.value else []
            ),
        )
        return group, note

    def _quiz_attempt_view(self) -> ft.Control:
        student_id = int((self.user or {}).get("student_id") or 0)
        attempt = (
            db.get_quiz_attempt(student_id, self.quiz_attempt_id)
            if self.quiz_attempt_id and student_id
            else None
        )
        if attempt is None:
            self.quiz_attempt_id = None
            return self._section(
                "答题",
                ft.Text("找不到这次作答，请返回重新开始。", color=ft.Colors.RED_700),
            )
        if attempt["status"] == "已交卷":
            return self._quiz_student_result_view(attempt)
        if not self.quiz_draft:
            self.quiz_draft = {
                str(qid): list(keys)
                for qid, keys in (attempt.get("answers") or {}).items()
            }
        questions = attempt.get("questions") or []
        if not questions:
            return self._section(
                "答题",
                ft.Text("这份任务没有题目，请联系老师。", color=ft.Colors.RED_700),
            )
        index = min(max(0, int(self.quiz_question_index or 0)), len(questions) - 1)
        self.quiz_question_index = index
        question = questions[index]
        saved_text = ft.Text(
            "答案已保存",
            size=11,
            color=ft.Colors.GREEN_700,
        )
        answered_text = ft.Text(
            f"已答 {sum(1 for item in questions if self.quiz_draft.get(str(item['id'])))} "
            f"/ {len(questions)}",
            size=11,
            color=ft.Colors.GREY_600,
        )
        number_row = ft.Row([], spacing=6, wrap=True)
        number_entries: list[tuple[dict, int, ft.Container, ft.Text]] = []

        def refresh_progress() -> None:
            answered = sum(
                1
                for item in questions
                if self.quiz_draft.get(str(item["id"]))
            )
            answered_text.value = f"已答 {answered} / {len(questions)}"
            for item, number, box, label in number_entries:
                item_answered = bool(self.quiz_draft.get(str(item["id"])))
                is_current = number - 1 == index
                box.bgcolor = (
                    ft.Colors.BLUE_700
                    if is_current
                    else ft.Colors.BLUE_50
                    if item_answered
                    else ft.Colors.GREY_100
                )
                label.color = (
                    ft.Colors.WHITE
                    if is_current
                    else ft.Colors.BLUE_800
                    if item_answered
                    else ft.Colors.GREY_700
                )
                box.tooltip = (
                    f"第 {number} 题，"
                    + ("当前题" if is_current else "已答" if item_answered else "未答")
                )
            answered_text.update()
            number_row.update()

        choices, note = self._quiz_answer_controls(
            question,
            int(attempt["id"]),
            saved_text,
            refresh_progress,
        )

        number_buttons = []
        for number, item in enumerate(questions, start=1):
            item_answered = bool(self.quiz_draft.get(str(item["id"])))
            is_current = number - 1 == index
            label = ft.Text(
                str(number),
                size=12,
                weight=ft.FontWeight.W_600,
                color=(
                    ft.Colors.WHITE
                    if is_current
                    else ft.Colors.BLUE_800
                    if item_answered
                    else ft.Colors.GREY_700
                ),
            )
            box = ft.Container(
                label,
                width=38,
                height=38,
                border_radius=8,
                bgcolor=(
                    ft.Colors.BLUE_700
                    if is_current
                    else ft.Colors.BLUE_50
                    if item_answered
                    else ft.Colors.GREY_100
                ),
                alignment=ft.Alignment.CENTER,
                ink=True,
                tooltip=(
                    f"第 {number} 题，"
                    + ("当前题" if is_current else "已答" if item_answered else "未答")
                ),
                on_click=lambda e, target=number - 1: self._quiz_move_question(
                    target
                ),
            )
            number_buttons.append(box)
            number_entries.append((item, number, box, label))
        number_row.controls = number_buttons

        def move(delta: int) -> None:
            self._quiz_move_question(index + delta)

        def confirm_submit(e=None) -> None:
            missing = [
                number
                for number, item in enumerate(questions, start=1)
                if not self.quiz_draft.get(str(item["id"]))
            ]
            message = (
                f"还有 {len(missing)} 题未答："
                + "、".join(str(number) for number in missing)
                + "。仍然交卷吗？"
                if missing
                else "交卷后不能修改答案，确定交卷吗？"
            )

            def do_submit(event=None) -> None:
                try:
                    db.submit_quiz_attempt(
                        int(attempt["id"]),
                        student_id,
                        self.quiz_draft,
                    )
                except (PermissionError, ValueError) as err:
                    self._toast(str(err))
                    return
                self.page.pop_dialog()
                self.page.update()
                self.render()

            self._show(
                self._dialog(
                    "确认交卷",
                    ft.Text(message, size=13),
                    [
                        ft.TextButton("继续答题", on_click=self._close),
                        ft.Button(
                            "仍然交卷" if missing else "交卷",
                            on_click=do_submit,
                        ),
                    ],
                )
            )

        stem_controls: list[ft.Control] = []
        if (question.get("stem_text") or "").strip():
            stem_controls.append(
                ft.Text(
                    question["stem_text"],
                    size=18,
                    color=ft.Colors.GREY_900,
                    selectable=True,
                )
            )
        if question.get("stem_image_file_id"):
            stem_controls.append(
                self._quiz_image(
                    question["stem_image_file_id"],
                    width=self._quiz_body_width(),
                    height=280,
                )
            )
        question_card = ft.Container(
            ft.Column(
                [
                    ft.Row(
                        [
                            ft.Text(
                                f"第 {index + 1} 题",
                                size=14,
                                weight=ft.FontWeight.W_600,
                                expand=True,
                            ),
                            self._quiz_type_chip(question["question_type"]),
                            ft.Text(
                                f"{db.num_text(question.get('points') or 0)} 分",
                                size=11,
                                color=ft.Colors.GREY_600,
                            ),
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    *stem_controls,
                    note,
                    choices,
                ],
                spacing=14,
            ),
            padding=18,
            border_radius=12,
            bgcolor=ft.Colors.WHITE,
            border=ft.Border.all(1, ft.Colors.GREY_300),
            width=self._quiz_body_width(),
        )
        return ft.Column(
            [
                ft.Row(
                    [
                        ft.TextButton(
                            "返回我的",
                            icon=ft.Icons.ARROW_BACK,
                            on_click=lambda e: self._close_student_quiz(),
                        ),
                        ft.Column(
                            [
                                ft.Text(
                                    attempt["title_snapshot"],
                                    size=18,
                                    weight=ft.FontWeight.BOLD,
                                ),
                                answered_text,
                            ],
                            spacing=1,
                            expand=True,
                            tight=True,
                        ),
                        saved_text,
                    ],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    width=self._quiz_body_width(),
                ),
                ft.Container(
                    number_row,
                    padding=10,
                    border_radius=10,
                    bgcolor=ft.Colors.GREY_50,
                    width=self._quiz_body_width(),
                ),
                question_card,
                ft.Row(
                    [
                        ft.TextButton(
                            "上一题",
                            icon=ft.Icons.CHEVRON_LEFT,
                            disabled=index == 0,
                            on_click=lambda e: move(-1),
                        ),
                        ft.Container(expand=True),
                        ft.TextButton(
                            "下一题",
                            icon=ft.Icons.CHEVRON_RIGHT,
                            disabled=index == len(questions) - 1,
                            on_click=lambda e: move(1),
                        ),
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    width=self._quiz_body_width(),
                ),
                ft.Row(
                    [
                        ft.Text(
                            f"共 {len(questions)} 题 · {db.num_text(attempt['max_score'])} 分",
                            size=11,
                            color=ft.Colors.GREY_600,
                            expand=True,
                        ),
                        ft.Button(
                            "交卷",
                            icon=ft.Icons.TASK_ALT,
                            on_click=confirm_submit,
                        ),
                    ],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    width=self._quiz_body_width(),
                ),
                ft.Container(height=8),
            ],
            spacing=12,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )
    def _quiz_move_question(self, index: int) -> None:
        self.quiz_question_index = max(0, int(index))
        self.render()

    def _quiz_student_result_view(self, attempt: dict) -> ft.Control:
        results = {
            int(result["question_id"]): result
            for result in attempt.get("results", [])
        }
        cards = [
            self._quiz_result_question_card(
                index,
                question,
                results.get(int(question["id"]), {}),
                student_view=True,
                width=self._quiz_body_width(),
            )
            for index, question in enumerate(attempt.get("questions", []), start=1)
        ]
        return ft.Column(
            [
                ft.Row(
                    [
                        ft.TextButton(
                            "返回我的",
                            icon=ft.Icons.ARROW_BACK,
                            on_click=lambda e: self._close_student_quiz(),
                        ),
                        ft.Text(
                            "答题结果",
                            size=20,
                            weight=ft.FontWeight.BOLD,
                            expand=True,
                        ),
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    width=self._quiz_body_width(),
                ),
                ft.Container(
                    self._quiz_score_summary(attempt),
                    width=self._quiz_body_width(),
                ),
                *cards,
                ft.Container(height=8),
            ],
            spacing=12,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )
