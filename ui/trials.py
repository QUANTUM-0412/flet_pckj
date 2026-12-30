"""试听记录。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import flet as ft

import db
import keywords
import poster
import trial_times
from .common import (
    DIALOG_WIDTH,
    _chip,
    _date_text,
    _dd,
    _grade_opts,
    _opts,
    _school_inputs,
    _stored_name,
    _teacher_opts,
    _tf,
)


class TrialsMixin:
    """试听记录（ClassHoursApp 的一部分）。"""

    def _trials_view(self) -> ft.Column:
        if self.trial_editor_open:
            return self._trial_editor_view()
        all_trials = db.list_trials()
        trials = db.list_trials(self.trial_filter)
        today_iso = date.today().isoformat()

        def active(row: dict) -> bool:
            return row.get("status") not in {"已报名", "没意向"}

        today_count = sum(
            1
            for row in all_trials
            if active(row) and row.get("next_follow_up_on") == today_iso
        )
        overdue_count = sum(
            1
            for row in all_trials
            if active(row)
            and row.get("next_follow_up_on")
            and str(row["next_follow_up_on"]) < today_iso
        )
        if self.trial_follow_filter == "today":
            trials = [
                row
                for row in trials
                if active(row) and row.get("next_follow_up_on") == today_iso
            ]
        elif self.trial_follow_filter == "overdue":
            trials = [
                row
                for row in trials
                if active(row)
                and row.get("next_follow_up_on")
                and str(row["next_follow_up_on"]) < today_iso
            ]
        elif self.trial_follow_filter == "high":
            trials = [
                row
                for row in trials
                if active(row) and row.get("intent_level") == "高"
            ]
        counts = db.trial_counts()
        cards = [self._trial_card(t) for t in trials]
        if not cards:
            cards = [
                self._card(
                    ft.Column(
                        [
                            ft.Icon(ft.Icons.PERSON_SEARCH, size=36, color=ft.Colors.GREY_400),
                            ft.Text(
                                (
                                    "还没有试听记录"
                                    if not self.trial_filter
                                    and not self.trial_follow_filter
                                    else "当前筛选下还没有人"
                                ),
                                color=ft.Colors.GREY_600,
                            ),
                            ft.Text(
                                "来试听的孩子记在这里，方便后面跟进；试听不扣课时。",
                                size=12,
                                color=ft.Colors.GREY_500,
                            ),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=8,
                    )
                )
            ]
        return ft.Column(
            [
                self._header(
                    "试听跟进",
                    f"待试听 {counts.get('待试听', 0)} 人 · 已试听 {counts.get('已试听', 0)} 人"
                    f" · 已报名 {counts.get('已报名', 0)} 人"
                    f" · 今日跟进 {today_count} · 已逾期 {overdue_count}",
                    [
                        ft.Button(
                            "新增试听",
                            icon=ft.Icons.PERSON_ADD,
                            on_click=lambda e: self._open_trial_dialog(),
                        )
                    ],
                ),
                ft.Row(
                    [
                        _dd(
                            "状态",
                            _opts(
                                [("", "全部")]
                                + [(s, s) for s in db.TRIAL_STATUS]
                            ),
                            value=self.trial_filter or "",
                            width=140,
                            on_select=lambda e: self._set_trial_filter(
                                e.control.value or ""
                            ),
                        ),
                        _dd(
                            "跟进重点",
                            _opts(
                                [
                                    ("", "全部"),
                                    ("today", f"今日待跟进（{today_count}）"),
                                    ("overdue", f"已逾期（{overdue_count}）"),
                                    ("high", "高意向"),
                                ]
                            ),
                            value=self.trial_follow_filter or "",
                            width=190,
                            on_select=lambda e: self._set_trial_follow_filter(
                                e.control.value or ""
                            ),
                        ),
                    ],
                    spacing=8,
                    run_spacing=8,
                    wrap=True,
                ),
                self._trial_schedule_card(),
                *cards,
                ft.Container(height=8),
            ],
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
        )

    def _set_trial_filter(self, status: str) -> None:
        self.trial_filter = status
        self.render()

    def _set_trial_follow_filter(self, value: str) -> None:
        self.trial_follow_filter = value
        self.render()

    def _trial_selected_teacher_id(self) -> int:
        teachers = db.list_teachers()
        if not teachers:
            self.trial_schedule_teacher_id = ""
            return 0
        allowed = {str(item["id"]) for item in teachers}
        selected = str(self.trial_schedule_teacher_id or "")
        if selected not in allowed:
            selected = self._default_teacher_id()
        if selected not in allowed:
            selected = str(teachers[0]["id"])
        self.trial_schedule_teacher_id = selected
        return int(selected)

    def _set_trial_schedule_teacher(self, teacher_id: str) -> None:
        self.trial_schedule_teacher_id = (teacher_id or "").strip()
        self.render()

    def _shift_trial_week(self, delta: int) -> None:
        try:
            current = date.fromisoformat(self.trial_schedule_day)
        except ValueError:
            current = date.today()
        self.trial_schedule_day = (current + timedelta(days=7 * delta)).isoformat()
        self.render()

    def _select_trial_day(self, day: str) -> None:
        self.trial_schedule_day = day
        self.render()

    def _trial_schedule_card(self) -> ft.Container:
        teachers = db.list_teachers()
        if not teachers:
            return self._section(
                "试听时间表",
                ft.Text(
                    "还没有可排试听的老师，请先在设置里添加并勾选「上课老师」。",
                    size=12,
                    color=ft.Colors.GREY_600,
                ),
            )
        teacher_id = self._trial_selected_teacher_id()
        teacher_name = next(
            (
                item["display_name"] or item["username"]
                for item in teachers
                if int(item["id"]) == teacher_id
            ),
            "",
        )
        try:
            anchor = date.fromisoformat(self.trial_schedule_day)
        except ValueError:
            anchor = date.today()
            self.trial_schedule_day = anchor.isoformat()
        monday = anchor - timedelta(days=anchor.weekday())
        days = [monday + timedelta(days=index) for index in range(7)]
        day_infos = [db.trial_calendar_day(day.isoformat()) for day in days]
        wide = self.is_wide()
        teacher_filter = _dd(
            "试听老师",
            _opts(
                [
                    (item["id"], item["display_name"] or item["username"])
                    for item in teachers
                ]
            ),
            value=str(teacher_id),
            width=180,
            on_select=lambda e: self._set_trial_schedule_teacher(
                e.control.value or ""
            ),
        )
        week_start = days[0]
        week_end = days[-1]
        range_text = (
            f"{week_start.month}月{week_start.day}日 ~ "
            f"{week_end.month}月{week_end.day}日"
        )
        head = ft.Row(
            [
                ft.IconButton(
                    ft.Icons.CHEVRON_LEFT,
                    tooltip="上一周",
                    on_click=lambda e: self._shift_trial_week(-1),
                ),
                ft.Text(
                    range_text,
                    size=14,
                    weight=ft.FontWeight.W_600,
                    expand=True,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.IconButton(
                    ft.Icons.CHEVRON_RIGHT,
                    tooltip="下一周",
                    on_click=lambda e: self._shift_trial_week(1),
                ),
            ],
            spacing=2,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        if wide:
            column_width = max(
                84,
                min(
                    168,
                    ((self.page.width or 1200) - 260) // 7,
                ),
            )
            timeline: ft.Control = ft.Row(
                [
                    self._trial_day_column(
                        info,
                        teacher_id,
                        expand=False,
                        width=column_width,
                    )
                    for info in day_infos
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.START,
            )
        else:
            selected_day = self.trial_schedule_day
            date_buttons = []
            for info in day_infos:
                active = info["date"] == selected_day
                current = date.fromisoformat(info["date"])
                date_buttons.append(
                    ft.Container(
                        content=ft.Column(
                            [
                                ft.Text(
                                    ("一", "二", "三", "四", "五", "六", "日")[
                                        current.weekday()
                                    ],
                                    size=11,
                                    color=(
                                        ft.Colors.BLUE_700
                                        if active
                                        else ft.Colors.GREY_600
                                    ),
                                ),
                                ft.Text(
                                    str(current.day),
                                    size=15,
                                    weight=ft.FontWeight.W_600,
                                    color=(
                                        ft.Colors.BLUE_700
                                        if active
                                        else ft.Colors.GREY_800
                                    ),
                                ),
                            ],
                            spacing=0,
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            tight=True,
                        ),
                        width=44,
                        height=52,
                        alignment=ft.Alignment.CENTER,
                        border_radius=10,
                        bgcolor=ft.Colors.BLUE_50 if active else ft.Colors.GREY_50,
                        ink=True,
                        on_click=lambda e, value=info["date"]: (
                            self._select_trial_day(value)
                        ),
                    )
                )
            selected_info = next(
                item
                for item in day_infos
                if item["date"] == self.trial_schedule_day
            )
            timeline = ft.Column(
                [
                    ft.Row(date_buttons, spacing=6, scroll=ft.ScrollMode.AUTO),
                    self._trial_day_column(
                        selected_info,
                        teacher_id,
                        expand=False,
                    ),
                ],
                spacing=8,
            )
        generate_button = ft.Button(
            "生成家长时段图",
            icon=ft.Icons.IMAGE_OUTLINED,
            on_click=lambda e: self._generate_trial_times_image(teacher_id),
        )
        teacher_summary = f"{teacher_name} · 每次 1 小时"
        teacher_controls: ft.Control
        if wide:
            teacher_controls = ft.Row(
                [
                    ft.Text(
                        teacher_summary,
                        size=12,
                        color=ft.Colors.GREY_600,
                        expand=True,
                    ),
                    teacher_filter,
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        else:
            teacher_controls = ft.Column(
                [
                    ft.Text(
                        teacher_summary,
                        size=12,
                        color=ft.Colors.GREY_600,
                    ),
                    teacher_filter,
                ],
                spacing=6,
                tight=True,
            )
        return self._section(
            "试听时间表",
            ft.Column(
                [
                    teacher_controls,
                    head,
                    timeline,
                ],
                spacing=10,
            ),
            action=generate_button,
        )

    def _trial_day_column(
        self,
        info: dict,
        teacher_id: int,
        *,
        expand: bool,
        width: int | None = None,
    ) -> ft.Container:
        current = date.fromisoformat(info["date"])
        weekday = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")[
            current.weekday()
        ]
        trials = [
            row
            for row in db.trials_for_day(info["date"])
            if int(row.get("trial_teacher_id") or 0) == int(teacher_id)
            and (row.get("trial_start_time") or "").strip()
        ]
        busy = [
            item
            for item in db.trial_busy_intervals(info["date"], teacher_id)
            if item["kind"] == "课程"
        ]
        slots = db.trial_slot_candidates(
            info["date"],
            teacher_id,
            include_past=info["date"] < date.today().isoformat(),
        )
        entries: list[tuple[int, ft.Control]] = []
        for item in busy:
            entries.append(
                (
                    int(item["start"]),
                    ft.Container(
                        ft.Text(
                            f"{item['start'] // 60:02d}:{item['start'] % 60:02d}"
                            f"–{item['end'] // 60:02d}:{item['end'] % 60:02d}"
                            f" 课程",
                            size=10,
                            color=ft.Colors.GREY_600,
                            max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                        padding=ft.Padding.symmetric(horizontal=7, vertical=5),
                        border_radius=7,
                        bgcolor=ft.Colors.GREY_100,
                    ),
                )
            )
        terminal = {"爽约", "已取消"}
        for trial in trials:
            try:
                start = db._time_minutes(trial["trial_start_time"])
            except ValueError:
                continue
            status = str(trial.get("appointment_status") or "已预约")
            color = (
                ft.Colors.GREY_500
                if status in terminal
                else ft.Colors.ORANGE_700
                if trial.get("status") == "待试听"
                else ft.Colors.GREEN_700
            )
            entries.append(
                (
                    start,
                    ft.Container(
                        ft.Column(
                            [
                                ft.Text(
                                    f"{trial['trial_start_time']} {trial['name']}",
                                    size=11,
                                    weight=ft.FontWeight.W_600,
                                    color=color,
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                                ft.Text(
                                    f"试听 · {status}",
                                    size=10,
                                    color=color,
                                ),
                            ],
                            spacing=0,
                            tight=True,
                        ),
                        padding=7,
                        border_radius=8,
                        bgcolor=ft.Colors.WHITE,
                        border=ft.Border.all(1, ft.Colors.GREY_300),
                        ink=True,
                        on_click=lambda e, row=trial: self._open_trial_dialog(row),
                    ),
                )
            )
        for start_time in slots:
            entries.append(
                (
                    db._time_minutes(start_time),
                    ft.Container(
                        ft.Text(
                            f"可约 {start_time}",
                            size=10,
                            color=ft.Colors.BLUE_700,
                        ),
                        height=34,
                        padding=ft.Padding.symmetric(horizontal=7, vertical=5),
                        border_radius=7,
                        bgcolor=ft.Colors.BLUE_50,
                        ink=True,
                        on_click=lambda e, day=info["date"], start=start_time: (
                            self._open_trial_dialog(
                                None,
                                prefill={
                                    "trial_on": day,
                                    "trial_start_time": start,
                                    "trial_teacher_id": str(teacher_id),
                                },
                            )
                        ),
                    ),
                )
            )
        if info["is_open"] and not slots:
            empty = ft.Text(
                "没有可约时段",
                size=11,
                color=ft.Colors.GREY_500,
            )
        elif not info["is_open"]:
            empty = ft.Text(
                info.get("warning")
                or info.get("note")
                or "机构休息",
                size=11,
                color=(
                    ft.Colors.ORANGE_700
                    if info.get("warning")
                    else ft.Colors.GREY_500
                ),
            )
        else:
            empty = None
        body: list[ft.Control] = [
            ft.Text(
                f"{weekday} {current.month}/{current.day}",
                size=13,
                weight=ft.FontWeight.W_600,
                color=(
                    ft.Colors.BLUE_700
                    if info["date"] == date.today().isoformat()
                    else ft.Colors.GREY_800
                ),
            ),
            ft.Text(
                info["label"],
                size=10,
                color=ft.Colors.GREY_600,
            ),
            *([empty] if empty is not None else []),
            *[control for _start, control in sorted(entries, key=lambda row: row[0])],
        ]
        if info.get("warning"):
            body.append(
                ft.Text(
                    "节假日数据待更新",
                    size=10,
                    color=ft.Colors.ORANGE_700,
                    tooltip=info["warning"],
                )
            )
        return ft.Container(
            ft.Column(body, spacing=5, tight=True),
            expand=expand,
            width=width,
            padding=8,
            border_radius=10,
            bgcolor=(
                ft.Colors.BLUE_50
                if info["date"] == date.today().isoformat()
                else ft.Colors.GREY_50
            ),
            border=ft.Border.all(1, ft.Colors.GREY_200),
        )

    def _trial_image_dir(self) -> Path:
        path = db.UPLOAD_DIR / "trial_times"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _generate_trial_times_image(self, teacher_id: int) -> None:
        """直接用时间表当前显示的一周生成家长图，不再让用户二次选周。"""
        try:
            anchor = date.fromisoformat(self.trial_schedule_day)
        except ValueError:
            anchor = date.today()
        first = anchor - timedelta(days=anchor.weekday())
        last = first + timedelta(days=6)
        teachers = db.list_teachers()
        selected_name = next(
            (
                item["display_name"] or item["username"]
                for item in teachers
                if int(item["id"]) == int(teacher_id)
            ),
            "",
        )
        if not selected_name:
            self._toast("请先选择试听老师")
            return
        days = []
        missing_calendar_days = []
        current = first
        while current <= last:
            info = db.trial_calendar_day(current.isoformat())
            if info.get("warning"):
                missing_calendar_days.append(current.isoformat())
            days.append(
                {
                    **info,
                    "slots": db.trial_slot_candidates(
                        current.isoformat(), int(teacher_id)
                    ),
                }
            )
            current += timedelta(days=1)
        if missing_calendar_days:
            self._toast(
                f"节假日库还没有 {missing_calendar_days[0][:4]} 年数据，"
                "请更新节假日库，或先在试听日历里设置这段日期"
            )
            return
        blob = trial_times.build_trial_times_image(
            first.isoformat(),
            last.isoformat(),
            selected_name,
            days,
            brand=db.get_meta("poster_brand"),
            contact=db.get_meta("poster_contact"),
            qr_code=self._poster_qr_bytes(),
            logo=self._poster_logo_bytes(),
        )
        stored = _stored_name(
            "trial_times.jpg",
            suffix=".jpg",
            prefix=f"trial_times_t{int(teacher_id)}",
        )
        target = self._trial_image_dir() / stored
        try:
            target.write_bytes(blob)
        except OSError:
            self._toast("试听时段图存不下来，检查 data 文件夹权限")
            return
        self._show_trial_times_image(target, first, last)

    def _show_trial_times_image(
        self, path: Path, first: date, last: date
    ) -> None:
        width = min(560, (self.page.width or 900) - 80)
        url = f"/trial_times/{path.name}"
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("试听可约时段"),
            scrollable=True,
            content=ft.Container(
                ft.Column(
                    [
                        ft.Image(src=url, width=width, fit=ft.BoxFit.CONTAIN),
                        ft.Text(
                            f"已按时间表当前显示的一周生成："
                            f"{first.month}月{first.day}日 周一 ~ "
                            f"{last.month}月{last.day}日 周日。"
                            "手机可长按保存，电脑可用「在新窗口打开」后保存。",
                            size=12,
                            color=ft.Colors.GREY_600,
                        ),
                    ],
                    spacing=8,
                    tight=True,
                ),
                width=width,
            ),
            actions=[
                ft.TextButton(
                    "在新窗口打开",
                    icon=ft.Icons.OPEN_IN_NEW,
                    on_click=lambda e: self.page.run_task(
                        self._open_url, url
                    ),
                ),
                ft.TextButton("关闭", on_click=self._close),
            ],
        )
        self._show(dlg)

    def _trial_card(self, t: dict) -> ft.Container:
        colors = {
            "待试听": ft.Colors.ORANGE_700,
            "已试听": ft.Colors.BLUE_600,
            "已报名": ft.Colors.GREEN_700,
            "没意向": ft.Colors.GREY_500,
        }
        nickname = str(t.get("nickname") or "").strip()
        subject = str(t.get("trial_subject") or "").strip()
        display_name = t["name"] + (
            f"（{nickname}）"
            if nickname and nickname != t["name"]
            else ""
        )
        lines = [
            ft.Row(
                [
                    ft.Text(
                        display_name,
                        size=15,
                        weight=ft.FontWeight.W_600,
                        expand=True,
                    ),
                    _chip(
                        f"试听 {subject}" if subject else "试听科目未填",
                        ft.Colors.INDIGO_600 if subject else ft.Colors.GREY_500,
                    ),
                    _chip(t["status"], colors.get(t["status"], ft.Colors.GREY_500)),
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        ]
        meta = " · ".join(
            x
            for x in [
                t["grade"],
                t["school"],
                f"家长：{t['parent_name']}" if t["parent_name"] else "",
                t["phone"],
                f"跟进：{t['owner_teacher_name']}" if t.get("owner_teacher_name") else "",
                t["source"],
            ]
            if x
        )
        if meta:
            lines.append(ft.Text(meta, size=12, color=ft.Colors.GREY_600))
        if t["trial_on"]:
            slot = ""
            if t.get("trial_start_time"):
                try:
                    start = db._time_minutes(t["trial_start_time"])
                    slot = (
                        f" {t['trial_start_time']}–"
                        f"{db._minutes_time(start + int(t.get('trial_minutes') or 60))}"
                    )
                except ValueError:
                    slot = f" {t['trial_start_time']}"
            lines.append(
                ft.Text(
                    f"试听时间：{_date_text(t['trial_on'])}{slot}"
                    + (
                        f" · {t['trial_teacher_name']}"
                        if t.get("trial_teacher_name")
                        else ""
                    )
                    + (
                        f" · {t.get('appointment_status')}"
                        if t.get("appointment_status")
                        else ""
                    ),
                    size=12,
                    color=ft.Colors.GREY_600,
                )
            )
        other_classes_text = str(t.get("other_classes") or "")
        other_note = str(t.get("other_classes_note") or "").strip()
        if "其他" in other_classes_text and other_note:
            other_classes_text = other_classes_text.replace(
                "其他",
                f"其他（{other_note}）",
            )
        profile_bits = [
            "已加微信" if t.get("wechat_added") else "",
            (
                f"编程经历：{t['experience_level']}"
                if t.get("experience_level")
                else ""
            ),
            (
                f"在读课外班：{other_classes_text}"
                if other_classes_text
                else ""
            ),
            f"片区：{t['area']}" if t.get("area") else "",
            f"意向校区：{t['campus']}" if t.get("campus") else "",
            (
                f"学习接送：{t['pickup_caregiver']}"
                if t.get("pickup_caregiver")
                else ""
            ),
            (
                f"参赛态度：{t['competition_attitude']}"
                if t.get("competition_attitude")
                else ""
            ),
            (
                f"家长期待：{t['learning_goals']}"
                if t.get("learning_goals")
                else ""
            ),
        ]
        profile_text = " · ".join(item for item in profile_bits if item)
        if profile_text:
            lines.append(
                ft.Container(
                    ft.Text(
                        "试听前沟通：" + profile_text,
                        size=12,
                        color=ft.Colors.GREY_800,
                    ),
                    padding=ft.Padding.symmetric(horizontal=10, vertical=7),
                    border_radius=9,
                    bgcolor=ft.Colors.GREY_50,
                )
            )
        if (t.get("main_concern") or "").strip():
            lines.append(
                ft.Text(
                    "最希望先解决：" + str(t["main_concern"]),
                    size=12,
                    color=ft.Colors.PURPLE_800,
                    weight=ft.FontWeight.W_500,
                )
            )
        recommended = " · ".join(
            item
            for item in (
                str(t.get("recommended_subject") or "").strip(),
                str(t.get("recommended_level_name") or "").strip(),
                str(t.get("recommended_level_type") or "").strip(),
            )
            if item
        )
        lost_reason_text = str(t.get("lost_reason") or "").strip()
        lost_note = str(t.get("lost_reason_note") or "").strip()
        if lost_reason_text and lost_note:
            lost_reason_text += f"（{lost_note}）"
        follow_parts = [
            f"意向：{t['intent_level']}" if t.get("intent_level") else "",
            f"推荐：{recommended}" if recommended else "",
            (
                f"下次跟进：{_date_text(str(t['next_follow_up_on']))}"
                if t.get("next_follow_up_on")
                else ""
            ),
            (
                f"下一步：{t['next_action']}"
                if (t.get("next_action") or "").strip()
                else ""
            ),
            (
                f"未报名原因：{lost_reason_text}"
                if lost_reason_text
                else ""
            ),
        ]
        follow_text = " · ".join(item for item in follow_parts if item)
        if follow_text:
            next_day = str(t.get("next_follow_up_on") or "")
            overdue = bool(
                next_day
                and next_day < date.today().isoformat()
                and t.get("status") not in {"已报名", "没意向"}
            )
            lines.append(
                ft.Container(
                    ft.Text(
                        "试听后建议：" + follow_text,
                        size=12,
                        color=ft.Colors.RED_800 if overdue else ft.Colors.BLUE_800,
                        weight=ft.FontWeight.W_500,
                    ),
                    padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                    border_radius=9,
                    bgcolor=ft.Colors.RED_50 if overdue else ft.Colors.ORANGE_50,
                )
            )
        if t["note"]:
            lines.append(ft.Text(t["note"], size=12, color=ft.Colors.GREY_700))
        buttons = []
        if t["student_id"]:
            buttons.append(
                ft.TextButton(
                    "看学员",
                    icon=ft.Icons.OPEN_IN_NEW,
                    on_click=lambda e, sid=t["student_id"]: self._goto_student(sid),
                )
            )
        elif self.is_admin():
            buttons.append(
                ft.TextButton(
                    "转正式学员",
                    icon=ft.Icons.PERSON_ADD,
                    on_click=lambda e, row=t: self._confirm(
                        "转成正式学员",
                        f"把「{row['name']}」转成正式学员？会建一份正式档案，"
                        "然后你可以去他的档案里报名课程、记缴费。",
                        lambda: self._convert_trial_with_account(row),
                        ok_text="转正式",
                        done_text="已转成正式学员，去他的档案里报名和缴费",
                    ),
                )
            )
        else:
            buttons.append(
                ft.Text("已跟进，等管理员转正式", size=11, color=ft.Colors.GREY_500)
            )
        buttons.append(
            ft.TextButton(
                "做海报",
                icon=ft.Icons.AUTO_AWESOME,
                on_click=lambda e, row=t: self._open_trial_poster_direct(row),
            )
        )
        buttons.append(
            ft.TextButton("编辑", icon=ft.Icons.EDIT, on_click=lambda e, row=t: self._open_trial_dialog(row))
        )
        if (
            t.get("trial_start_time")
            and t.get("appointment_status") == "已预约"
            and not t.get("student_id")
        ):
            buttons.append(
                ft.TextButton(
                    "标记到访",
                    icon=ft.Icons.HOW_TO_REG,
                    on_click=lambda e, row=t: self._confirm(
                        "确认孩子已到访",
                        f"「{row['name']}」已经完成这次试听了吗？"
                        "确认后跟进状态会改成「已试听」。",
                        lambda: db.set_trial_appointment_status(
                            row["id"], "已到访"
                        ),
                        ok_text="已到访",
                        done_text="已标记到访",
                    ),
                )
            )
            buttons.append(
                ft.TextButton(
                    "爽约",
                    on_click=lambda e, row=t: self._confirm(
                        "标记爽约",
                        f"「{row['name']}」这次没有来试听吗？"
                        "这条预约会保留，但不再占用可约时段。",
                        lambda: db.set_trial_appointment_status(
                            row["id"], "爽约"
                        ),
                        ok_text="确认爽约",
                        done_text="已标记爽约",
                    ),
                )
            )
        if self.is_admin():
            buttons.append(
                ft.TextButton(
                    "删除",
                    icon=ft.Icons.DELETE_OUTLINE,
                    on_click=lambda e, row=t: self._confirm(
                        "删除试听记录",
                        f"确定删除「{row['name']}」这条试听记录吗？",
                        lambda: db.delete_trial(row["id"]),
                    ),
                )
            )
        lines.append(ft.Row(buttons, spacing=4, wrap=True, alignment=ft.MainAxisAlignment.END))
        return self._card(ft.Column(lines, spacing=6))

    def _open_trial_poster_for_saved_photos(
        self,
        trial: dict,
        rows: list[dict],
        main_photo_id: int | None = None,
    ) -> None:
        """用已保存的试听课评和课堂照片直接出图，流程和正式课程海报一致。"""
        current = db.get_trial(int(trial["id"])) or dict(trial)
        ordered = sorted(
            rows,
            key=lambda row: (
                0
                if main_photo_id is not None
                and int(row["id"]) == int(main_photo_id)
                else 1
            ),
        )
        photo_bytes: list[bytes] = []
        for row in ordered[:4]:
            try:
                photo_bytes.append(
                    (db.UPLOAD_DIR / row["stored_name"]).read_bytes()
                )
            except OSError:
                continue
        self._open_trial_poster(
            current,
            str(current.get("trial_review") or "").strip(),
            photo_bytes,
        )

    def _open_trial_poster_direct(self, trial: dict) -> None:
        """点击「做海报」直接生成；照片多张时先像正式课一样选照片。"""
        current = db.get_trial(int(trial["id"])) or dict(trial)
        photos = db.list_files("trial", int(current["id"]), "照片")
        if len(photos) > 1:
            self._choose_poster_photos(
                photos,
                lambda chosen, main_id: self._open_trial_poster_for_saved_photos(
                    current,
                    chosen,
                    main_id,
                ),
            )
            return
        self._open_trial_poster_for_saved_photos(current, photos)

    def _open_trial_poster_dialog(self, trial: dict) -> None:
        """试听没有点名和作业，单独选照片、写课堂亮点也能做成长图。"""
        current = db.get_trial(int(trial["id"])) or dict(trial)
        selected_photos: list[bytes] = []
        selected_names: list[str] = []
        for photo in db.list_files("trial", int(current["id"]), "照片")[:4]:
            try:
                raw = (db.UPLOAD_DIR / photo["stored_name"]).read_bytes()
            except OSError:
                continue
            selected_photos.append(raw)
            selected_names.append(str(photo.get("filename") or "试听照片"))
        highlight = _tf(
            "试听课评／老师寄语",
            current.get("trial_review") or "",
            width=DIALOG_WIDTH,
            multiline=True,
            min_lines=3,
            max_lines=6,
            max_length=db.TRIAL_REVIEW_MAX_CHARS,
            hint_text="例如：第一次体验图形化编程，能认真观察、勇敢动手尝试。",
        )
        trial_subject = str(current.get("trial_subject") or "").strip()
        photo_note = ft.Text(
            (
                f"已使用试听课堂照片 {len(selected_photos)} 张："
                + "、".join(selected_names)
            )
            if selected_photos
            else "还没选照片。可在试听编辑页长期保存课堂照片，也可以这次临时选择。",
            size=11,
            color=ft.Colors.BLUE_700 if selected_photos else ft.Colors.GREY_600,
        )

        def picked(files: list) -> None:
            selected_photos.clear()
            selected_names.clear()
            rejected = 0
            for item in files:
                raw = getattr(item, "bytes", None)
                name = str(getattr(item, "name", "") or "照片")
                if not raw:
                    continue
                if len(selected_photos) >= 4:
                    rejected += 1
                    continue
                selected_photos.append(bytes(raw))
                selected_names.append(name)
            if selected_photos:
                photo_note.value = (
                    f"已选 {len(selected_photos)} 张："
                    + "、".join(selected_names)
                    + ("（超过 4 张的没有加入）" if rejected else "")
                )
                photo_note.color = ft.Colors.BLUE_700
            else:
                photo_note.value = "还没有选到可用照片。"
                photo_note.color = ft.Colors.GREY_600
            photo_note.update()

        def prepare_picker(e=None) -> None:
            self._files_callback = picked

        def clear_photos(e=None) -> None:
            selected_photos.clear()
            selected_names.clear()
            photo_note.value = (
                "照片已清空；不选照片也能生成纯文字试听海报。"
            )
            photo_note.color = ft.Colors.GREY_600
            photo_note.update()

        def generate(e=None) -> None:
            highlight.error = None
            comment = (highlight.value or "").strip()
            photos = list(selected_photos)
            try:
                saved_review = db.save_trial_review(int(current["id"]), comment)
            except ValueError as err:
                highlight.error = str(err)
                highlight.update()
                return
            current["trial_review"] = saved_review
            self.page.pop_dialog()
            self._open_trial_poster(
                current,
                saved_review,
                photos,
            )

        def save_review(e=None) -> None:
            highlight.error = None
            try:
                db.save_trial_review(
                    int(current["id"]),
                    highlight.value or "",
                )
            except ValueError as err:
                highlight.error = str(err)
                highlight.update()
                return
            self._finish("试听课评已保存")

        trial_when = ""
        if current.get("trial_on"):
            trial_when = _date_text(current["trial_on"])
            if current.get("trial_start_time"):
                trial_when += f" {current['trial_start_time']}"
        teacher_name = (
            current.get("trial_teacher_name")
            or current.get("owner_teacher_name")
            or "待定"
        )
        info = " · ".join(
            item
            for item in (
                trial_when or "还没排试听时间",
                current.get("grade") or "",
                (
                    f"试听科目：{trial_subject}"
                    if trial_subject
                    else "试听科目未填，将使用通用科创风"
                ),
                f"试听老师：{teacher_name}",
            )
            if item
        )
        self._show(
            self._dialog(
                "做试听体验海报",
                self._form_column(
                    [
                        ft.Text(
                            info,
                            size=12,
                            color=ft.Colors.GREY_700,
                        ),
                        highlight,
                        ft.Row(
                            [
                                ft.Button(
                                    "选择照片",
                                    icon=ft.Icons.ADD_PHOTO_ALTERNATE_OUTLINED,
                                    on_click=prepare_picker,
                                    action=ft.PickFiles(
                                        self.picker,
                                        allow_multiple=True,
                                        with_data=True,
                                        compression_quality=0,
                                        file_type=ft.FilePickerFileType.IMAGE,
                                    ),
                                ),
                                ft.TextButton(
                                    "清空照片",
                                    on_click=clear_photos,
                                ),
                            ],
                            spacing=4,
                            wrap=True,
                        ),
                        photo_note,
                        ft.Text(
                            "课评可以单独保存，生成海报时也会自动保存；"
                            "海报自动跟随试听科目配色；这里不会改掉内部跟进备注。",
                            size=11,
                            color=ft.Colors.GREY_600,
                        ),
                    ]
                ),
                [
                    ft.TextButton("取消", on_click=self._close),
                    ft.TextButton(
                        "保存课评",
                        icon=ft.Icons.SAVE_OUTLINED,
                        on_click=save_review,
                    ),
                    ft.Button(
                        "生成试听海报",
                        icon=ft.Icons.AUTO_AWESOME,
                        on_click=generate,
                    ),
                ],
            )
        )

    def _trial_poster_data(
        self,
        trial: dict,
        comment: str = "",
        photos: list[bytes] | None = None,
        *,
        subject: str = "",
    ) -> poster.PosterData:
        minutes = int(trial.get("trial_minutes") or db.TRIAL_MINUTES)
        date_line = " ".join(
            item
            for item in (
                _date_text(str(trial.get("trial_on") or "")),
                str(trial.get("trial_start_time") or ""),
            )
            if item
        )
        highlight = (
            (comment or "").strip()
            or str(trial.get("trial_review") or "").strip()
            or (
                "第一次来到试听课堂，认真观察、勇敢尝试，"
                "留下了属于自己的课堂足迹。"
            )
        )
        class_bits = [
            "试听体验",
            str(trial.get("grade") or "").strip(),
            f"{minutes} 分钟",
        ]
        teacher = (
            trial.get("trial_teacher_name")
            or trial.get("owner_teacher_name")
            or ""
        )
        tags = ["试听体验", f"{minutes} 分钟"]
        if str(trial.get("grade") or "").strip():
            tags.insert(1, str(trial["grade"]).strip())
        photos = list(photos or [])
        return poster.PosterData(
            student_name="试听体验",
            date_line=date_line,
            class_line=" · ".join(item for item in class_bits if item),
            subject=(
                (subject or "").strip()
                or str(trial.get("trial_subject") or "").strip()
            ),
            brand=db.get_meta("poster_brand"),
            logo=self._poster_logo_bytes(),
            contact=db.get_meta("poster_contact"),
            qr_code=self._poster_qr_bytes(),
            lesson_comment=highlight,
            student_comment="",
            teacher_name=poster.teacher_label(str(teacher)),
            tags=tuple(tags),
            keywords=tuple(keywords.extract_keywords(highlight)),
            portrait_photo=photos[0] if photos else b"",
            work_photos=tuple(photos[1:4]),
            seed="|".join(
                (
                    "trial",
                    str(trial.get("id") or ""),
                    str(trial.get("trial_on") or ""),
                    str(trial.get("trial_start_time") or ""),
                )
            ),
        )

    def _make_trial_poster(
        self,
        trial: dict,
        comment: str,
        photos: list[bytes],
        *,
        subject: str = "",
        include_qr: bool = True,
    ) -> Path:
        data = self._trial_poster_data(
            trial,
            comment,
            photos,
            subject=subject,
        )
        blob = poster.build_poster(data, include_qr=include_qr)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = (
            self._poster_dir()
            / f"poster_t{int(trial['id'])}_{trial.get('trial_on') or 'nodate'}_"
            f"{stamp}{'' if include_qr else '_noqr'}.jpg"
        )
        path.write_bytes(blob)
        return path

    def _open_trial_poster(
        self,
        trial: dict,
        comment: str,
        photos: list[bytes],
        *,
        subject: str = "",
        include_qr: bool = True,
    ) -> None:
        def show_variant(want_qr: bool) -> None:
            try:
                path = self._make_trial_poster(
                    trial,
                    comment,
                    photos,
                    subject=subject,
                    include_qr=want_qr,
                )
            except poster.PosterError as err:
                self._toast(str(err))
                return
            except OSError:
                self._toast("海报存不下来，检查一下 data 文件夹的权限")
                return
            title = "试听体验海报"
            if not want_qr and self._poster_qr_bytes():
                title += "（无二维码版）"
            self._show_poster_dialog(
                path,
                title,
                include_qr=want_qr,
                on_toggle_variant=lambda: show_variant(not want_qr),
            )

        show_variant(include_qr)

    def _convert_trial_with_account(self, trial: dict) -> int:
        """试听本身不建账号；转成正式学员时建档并自动生成账号。"""
        student_id = db.convert_trial_to_student(trial["id"])
        account, password = db.ensure_student_account(student_id)
        self._pending_student_credentials = (account, password)
        return student_id

    def _goto_student(self, student_id: int) -> None:
        self.tab = 0
        self.student_id = student_id
        self.render()

    def _open_trial_dialog(
        self,
        trial: dict | None = None,
        *,
        prefill: dict | None = None,
    ) -> None:
        """打开独立的试听编辑页；从课程点进来时，返回仍回课程。"""
        self.trial_editor_return_tab = self.tab
        self.trial_editor_open = True
        self.trial_editor_id = int(trial["id"]) if trial is not None else None
        self.trial_editor_prefill = dict(prefill or {})
        self.tab = 2
        self.render()

    def _close_trial_page(self, e=None) -> None:
        return_tab = self.trial_editor_return_tab
        self.trial_editor_open = False
        self.trial_editor_id = None
        self.trial_editor_prefill = None
        self.tab = return_tab
        self.render()

    def _trial_editor_view(self) -> ft.Column:
        trial = (
            db.get_trial(self.trial_editor_id)
            if self.trial_editor_id is not None
            else None
        )
        if self.trial_editor_id is not None and trial is None:
            self._toast("这条试听记录找不到了")
            self._close_trial_page()
            return self._trials_view()
        prefill = dict(self.trial_editor_prefill or {})
        editing = trial is not None
        seed = dict(trial or prefill)
        name = _tf(
            "孩子姓名 *",
            trial["name"] if editing else "",
            width=DIALOG_WIDTH,
        )
        grade = _dd(
            "年级",
            _grade_opts(),
            value=(trial["grade"] if editing else "") or None,
            width=DIALOG_WIDTH,
        )
        school_box, school_field = _school_inputs(
            trial["school"] if editing else "", DIALOG_WIDTH
        )
        gender = _dd(
            "性别",
            _opts([(g, g) for g in db.GENDER_OPTIONS]),
            value=(trial["gender"] if editing else "") or None,
            width=DIALOG_WIDTH,
        )
        parent = _tf("家长称呼（妈妈／爸爸）", trial["parent_name"] if editing else "", width=DIALOG_WIDTH)
        phone = _tf("联系电话", trial["phone"] if editing else "", width=DIALOG_WIDTH)
        source = _tf(
            "来源",
            trial["source"] if editing else "",
            width=DIALOG_WIDTH,
            hint_text="朋友介绍／路过／抖音…",
        )
        status = _dd(
            "跟进状态",
            _opts([(s, s) for s in db.TRIAL_STATUS]),
            value=trial["status"] if editing else "待试听",
            width=DIALOG_WIDTH,
        )
        owner = _dd(
            "跟进老师（算谁的客户）",
            _teacher_opts("不指定"),
            value=(
                str(trial["owner_teacher_id"])
                if editing and trial["owner_teacher_id"]
                else self._default_teacher_id()
            ),
            width=DIALOG_WIDTH,
        )
        trial_on = _tf(
            "试听日期 *",
            str(seed.get("trial_on") or ""),
            width=DIALOG_WIDTH,
            hint_text="2026-09-30",
        )
        trial_teacher = _dd(
            "试听老师 *",
            _teacher_opts("请选择"),
            value=(
                str(seed.get("trial_teacher_id") or "")
                or (
                    str(trial["owner_teacher_id"])
                    if editing and trial.get("owner_teacher_id")
                    else self._default_teacher_id()
                )
            ),
            width=DIALOG_WIDTH,
        )
        trial_time = _dd(
            "试听开始时间 *",
            [],
            value=str(seed.get("trial_start_time") or "") or None,
            width=DIALOG_WIDTH,
            hint_text="先选老师和日期",
        )
        appointment = _dd(
            "预约状态",
            _opts([(value, value) for value in db.TRIAL_APPOINTMENT_STATUS]),
            value=str(seed.get("appointment_status") or "已预约"),
            width=DIALOG_WIDTH,
            visible=editing,
        )
        subjects = sorted(
            {
                str(level["subject"] or "").strip()
                for level in db.list_levels(active_only=True)
                if str(level["subject"] or "").strip()
            }
        )
        current_subject = str(seed.get("trial_subject") or "").strip()
        if current_subject and current_subject not in subjects:
            subjects.append(current_subject)
        trial_subject = _dd(
            "试听科目 *",
            _opts([("", "请选择")] + [(name, name) for name in subjects]),
            value=current_subject or None,
            width=DIALOG_WIDTH,
            hint_text="决定试听海报的配色和课程背景",
        )
        nickname = _tf(
            "孩子小名",
            seed.get("nickname") or "",
            width=DIALOG_WIDTH,
        )
        wechat_added = ft.Checkbox(
            label="已加微信",
            value=bool(seed.get("wechat_added")),
        )
        experience = _dd(
            "编程经历",
            _opts([("", "未填写")] + [(v, v) for v in db.TRIAL_EXPERIENCE_LEVELS]),
            value=str(seed.get("experience_level") or ""),
            width=DIALOG_WIDTH,
        )
        current_classes = {
            item
            for item in str(seed.get("other_classes") or "").split("、")
            if item
        }
        class_checks = [
            (name, ft.Checkbox(label=name, value=name in current_classes))
            for name in db.TRIAL_OTHER_CLASSES
        ]
        other_class_box = next(
            (
                box
                for label, box in class_checks
                if label == "其他"
            ),
            None,
        )
        other_classes_note = _tf(
            "其他课外班是什么",
            seed.get("other_classes_note") or "",
            width=DIALOG_WIDTH,
            visible=bool(
                seed.get("other_classes_note")
                or (other_class_box is not None and other_class_box.value)
            ),
            hint_text="例如：围棋、机器人搭建、书法",
            max_length=100,
        )

        def refresh_other_class_note(e=None) -> None:
            if other_class_box is None:
                return
            other_classes_note.visible = bool(other_class_box.value)
            if e is not None:
                other_classes_note.update()

        if other_class_box is not None:
            other_class_box.on_change = refresh_other_class_note
        area = _tf(
            "居住片区／方便区域",
            seed.get("area") or "",
            width=DIALOG_WIDTH,
        )
        campus = _tf(
            "意向校区",
            seed.get("campus") or "",
            width=DIALOG_WIDTH,
        )
        caregiver = _dd(
            "主要学习安排和接送人",
            _opts([("", "未填写")] + [(v, v) for v in db.TRIAL_CAREGIVERS]),
            value=str(seed.get("pickup_caregiver") or ""),
            width=DIALOG_WIDTH,
        )
        competition = _dd(
            "参赛态度",
            _opts(
                [("", "未填写")]
                + [(v, v) for v in db.TRIAL_COMPETITION_ATTITUDES]
            ),
            value=str(seed.get("competition_attitude") or ""),
            width=DIALOG_WIDTH,
        )
        current_goals = {
            item
            for item in str(seed.get("learning_goals") or "").split("、")
            if item
        }
        goal_checks = [
            (name, ft.Checkbox(label=name, value=name in current_goals))
            for name in db.TRIAL_LEARNING_GOALS
        ]
        main_concern = _tf(
            "最希望先解决的问题",
            seed.get("main_concern") or "",
            width=DIALOG_WIDTH,
            multiline=True,
            min_lines=2,
            max_lines=4,
            max_length=500,
        )
        intent = _dd(
            "试听后意向",
            _opts([("", "未评估")] + [(v, v) for v in db.TRIAL_INTENT_LEVELS]),
            value=str(seed.get("intent_level") or ""),
            width=DIALOG_WIDTH,
        )
        levels = db.list_levels(active_only=True)
        recommended_level = _dd(
            "推荐课程／级别",
            [ft.DropdownOption(key="", text="暂不推荐")]
            + _opts(
                [
                    (str(level["id"]), db.level_full_name(level))
                    for level in levels
                ]
            ),
            value=(
                str(seed.get("recommended_level_id"))
                if seed.get("recommended_level_id")
                else ""
            ),
            width=DIALOG_WIDTH,
            hint_text="试听后建议从哪里开始",
        )
        next_follow_up = _tf(
            "下次跟进日期",
            seed.get("next_follow_up_on") or "",
            width=DIALOG_WIDTH,
            hint_text="2026-09-30（可不填）",
        )
        next_action = _tf(
            "下一步行动",
            seed.get("next_action") or "",
            width=DIALOG_WIDTH,
            multiline=True,
            min_lines=2,
            max_lines=3,
            max_length=300,
            hint_text="发体验报告／邀约下一课／确认报名时间…",
        )
        lost_reason = _dd(
            "未报名原因",
            _opts([("", "未填写")] + [(v, v) for v in db.TRIAL_LOST_REASONS]),
            value=str(seed.get("lost_reason") or ""),
            width=DIALOG_WIDTH,
        )
        lost_reason_note = _tf(
            "未报名原因补充说明",
            seed.get("lost_reason_note") or "",
            width=DIALOG_WIDTH,
            multiline=True,
            min_lines=2,
            max_lines=4,
            max_length=300,
            visible=bool(seed.get("lost_reason") or seed.get("lost_reason_note")),
            hint_text="例如：正在学的课程预计 6 月结课；或其他原因的具体情况",
        )

        def refresh_lost_reason_note(e=None) -> None:
            lost_reason_note.visible = bool((lost_reason.value or "").strip())
            if e is not None:
                lost_reason_note.update()

        lost_reason.on_select = refresh_lost_reason_note
        note = _tf(
            "备注（孩子情况、家长想法…）",
            trial["note"] if editing else "",
            width=DIALOG_WIDTH,
            multiline=True,
            min_lines=3,
            max_lines=6,
        )
        trial_review = _tf(
            "试听课评／老师寄语",
            trial.get("trial_review") if editing else "",
            width=DIALOG_WIDTH,
            multiline=True,
            min_lines=4,
            max_lines=8,
            max_length=db.TRIAL_REVIEW_MAX_CHARS,
            hint_text="填写观察到的课堂表现、亮点和给家长的建议；内容用于试听海报。",
        )

        def refresh_slots(update: bool = False, reset: bool = False) -> None:
            day = (trial_on.value or "").strip()
            try:
                date.fromisoformat(day)
            except ValueError:
                trial_time.options = []
                trial_time.value = None
                trial_time.hint_text = "先填正确的试听日期"
                if update:
                    trial_time.update()
                return
            teacher_value = (trial_teacher.value or "").strip()
            if not teacher_value:
                trial_time.options = []
                trial_time.value = None
                trial_time.hint_text = "先选试听老师"
                if update:
                    trial_time.update()
                return
            current = None if reset else (trial_time.value or "").strip()
            slots = db.trial_slot_candidates(
                day,
                int(teacher_value),
                exclude_trial_id=int(trial["id"]) if editing else None,
                include_past=editing or day < date.today().isoformat(),
            )
            if current and current not in slots:
                slots.insert(0, current)
            trial_time.options = _opts(
                [
                    (
                        value,
                        value
                        + (
                            f"–{db._minutes_time(db._time_minutes(value) + 60)}"
                        ),
                    )
                    for value in slots
                ]
            )
            trial_time.value = (
                current if current in slots else (slots[0] if slots else None)
            )
            trial_time.hint_text = (
                "每次固定 1 小时"
                if slots
                else "这天没有可约时段"
            )
            trial_time.disabled = not bool(slots)
            if update:
                trial_time.update()

        trial_on.on_change = lambda e: refresh_slots(update=True, reset=True)
        trial_teacher.on_select = lambda e: refresh_slots(update=True, reset=True)
        refresh_slots(update=False)

        def save(e, auto: bool = False):
            if not (name.value or "").strip():
                name.error = "请填姓名"
                name.update()
                return
            trial_subject.error = None
            if not (trial_subject.value or "").strip():
                trial_subject.error = "请选择这次试听的科目"
                trial_subject.update()
                return
            other_classes_note.error = None
            other_selected = bool(
                other_class_box is not None and other_class_box.value
            )
            if other_selected and not (
                other_classes_note.value or ""
            ).strip():
                other_classes_note.visible = True
                other_classes_note.error = "请填写其他课外班是什么"
                other_classes_note.update()
                return
            follow_day = (next_follow_up.value or "").strip()
            if follow_day:
                try:
                    date.fromisoformat(follow_day)
                except ValueError:
                    next_follow_up.error = "日期写成 2026-09-30 这样"
                    next_follow_up.update()
                    return
            lost_reason.error = None
            lost_reason_note.error = None
            reason_value = (lost_reason.value or "").strip()
            if reason_value in {"其他", "等待其他课程结课"} and not (
                lost_reason_note.value or ""
            ).strip():
                lost_reason_note.visible = True
                lost_reason_note.error = (
                    "请填写正在等待的课程和预计结课时间"
                    if reason_value == "等待其他课程结课"
                    else "请填写具体的未报名原因"
                )
                lost_reason_note.update()
                return
            day = (trial_on.value or "").strip()
            if day:
                try:
                    date.fromisoformat(day)
                except ValueError:
                    trial_on.error = "日期写成 2026-09-30 这样"
                    trial_on.update()
                    return
            if not day:
                trial_on.error = "请选择试听日期"
                trial_on.update()
                return
            if not (trial_teacher.value or "").strip():
                trial_teacher.error = "请选择试听老师"
                trial_teacher.update()
                return
            refresh_slots(update=False, reset=False)
            if not (trial_time.value or "").strip():
                trial_time.error = "请选择试听开始时间"
                trial_time.update()
                return
            data = {
                "name": name.value,
                "gender": gender.value or "",
                "grade": grade.value or "",
                "school": (school_field.value or "").strip(),
                "parent_name": parent.value or "",
                "phone": phone.value or "",
                "source": source.value or "",
                "status": status.value or "待试听",
                "trial_on": day,
                "trial_start_time": (trial_time.value or "").strip(),
                "trial_teacher_id": int(trial_teacher.value),
                "appointment_status": (
                    "已预约"
                    if editing
                    and (trial_time.value or "").strip()
                    and appointment.value in (None, "", "未安排")
                    else appointment.value
                    if editing and appointment.value
                    else "已预约"
                ),
                "note": note.value or "",
                "owner_teacher_id": (
                    int(owner.value) if (owner.value or "").strip() else None
                ),
                "trial_subject": (trial_subject.value or "").strip(),
                "nickname": nickname.value or "",
                "wechat_added": bool(wechat_added.value),
                "experience_level": experience.value or "",
                "other_classes": "、".join(
                    label for label, box in class_checks if box.value
                ),
                "other_classes_note": (
                    (other_classes_note.value or "").strip()
                    if other_selected
                    else ""
                ),
                "area": area.value or "",
                "campus": campus.value or "",
                "pickup_caregiver": caregiver.value or "",
                "competition_attitude": competition.value or "",
                "learning_goals": "、".join(
                    label for label, box in goal_checks if box.value
                ),
                "main_concern": main_concern.value or "",
                "intent_level": intent.value or "",
                "recommended_level_id": (
                    int(recommended_level.value)
                    if (recommended_level.value or "").strip()
                    else None
                ),
                "next_action": next_action.value or "",
                "next_follow_up_on": follow_day,
                "lost_reason": lost_reason.value or "",
                "lost_reason_note": (
                    (lost_reason_note.value or "").strip()
                    if (lost_reason.value or "").strip()
                    else ""
                ),
            }
            try:
                if editing:
                    db.update_trial(trial["id"], data)
                    db.save_trial_review(
                        int(trial["id"]),
                        trial_review.value or "",
                    )
                    if auto:
                        autosave_status.value = (
                            "已自动保存 "
                            + datetime.now().strftime("%H:%M:%S")
                        )
                        autosave_status.color = ft.Colors.GREEN_700
                        autosave_status.update()
                        return
                    done_message = "试听记录已更新"
                else:
                    new_trial_id = db.create_trial(data)
                    db.save_trial_review(
                        new_trial_id,
                        trial_review.value or "",
                    )
                    done_message = "试听已经排好，时间是 1 小时"
            except ValueError as err:
                trial_time.error = str(err)
                trial_time.update()
                if auto:
                    autosave_status.value = "有内容未保存，请检查标红项"
                    autosave_status.color = ft.Colors.RED_700
                    autosave_status.update()
                return
            self._close_trial_page()
            self._toast(done_message)

        autosave_status = ft.Text(
            (
                "修改离开输入框或切换选项后会自动保存"
                if editing
                else "新试听先点右上角「保存试听」，保存后的修改会自动保存"
            ),
            size=11,
            color=ft.Colors.GREEN_700 if editing else ft.Colors.GREY_600,
        )
        if editing:
            for field in (
                name,
                nickname,
                school_field,
                parent,
                phone,
                source,
                trial_on,
                other_classes_note,
                area,
                campus,
                main_concern,
                next_follow_up,
                next_action,
                lost_reason_note,
                trial_review,
                note,
            ):
                field.on_blur = lambda e: save(e, auto=True)

            def also_autosave(control: ft.Control, event_name: str) -> None:
                previous = getattr(control, event_name, None)

                def chained(e) -> None:
                    if previous is not None:
                        previous(e)
                    save(e, auto=True)

                setattr(control, event_name, chained)

            for dropdown in (
                grade,
                gender,
                status,
                owner,
                trial_subject,
                trial_teacher,
                trial_time,
                appointment,
                experience,
                caregiver,
                competition,
                intent,
                recommended_level,
                lost_reason,
            ):
                also_autosave(dropdown, "on_select")
            for checkbox in [
                wechat_added,
                *[box for _label, box in class_checks],
                *[box for _label, box in goal_checks],
            ]:
                also_autosave(checkbox, "on_change")

        def grid(controls: list[ft.Control]) -> ft.ResponsiveRow:
            return ft.ResponsiveRow(
                [
                    ft.Container(
                        control,
                        col={"xs": 12, "sm": 6, "lg": 4},
                    )
                    for control in controls
                ],
                spacing=12,
                run_spacing=12,
            )

        title = (
            f"编辑试听记录 · {trial['name']}"
            if editing
            else "新增试听"
        )
        subtitle = (
            "基本信息、试听安排、家长沟通和试后跟进都在这一个页面维护。"
            if editing
            else "先把试听排好，也可以同时补充家长需求；保存后自动进入试听列表和课程。"
        )
        page_head = ft.Row(
            [
                ft.TextButton(
                    "返回",
                    icon=ft.Icons.ARROW_BACK,
                    on_click=self._close_trial_page,
                ),
                ft.Column(
                    [
                        ft.Text(
                            title,
                            size=20,
                            weight=ft.FontWeight.BOLD,
                        ),
                        ft.Text(
                            subtitle,
                            size=12,
                            color=ft.Colors.GREY_600,
                        ),
                        autosave_status,
                    ],
                    spacing=2,
                    expand=True,
                ),
                ft.Button(
                    "保存试听",
                    icon=ft.Icons.SAVE_OUTLINED,
                    on_click=save,
                ),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        basic_section = self._section(
            "基本信息",
            grid(
                [
                    name,
                    nickname,
                    grade,
                    school_box,
                    gender,
                    parent,
                    phone,
                    wechat_added,
                    source,
                    status,
                    owner,
                    trial_subject,
                ]
            ),
        )
        schedule_fields = [
            trial_on,
            trial_teacher,
            trial_time,
        ]
        if editing:
            schedule_fields.append(appointment)
        schedule_section = self._section(
            "试听安排",
            ft.Column(
                [
                    grid(schedule_fields),
                    ft.Text(
                        "试听固定 1 小时；工作日从 16:30 开始，周末和假期按试听日历判断。",
                        size=11,
                        color=ft.Colors.GREY_600,
                    ),
                ],
                spacing=8,
            ),
        )
        if editing:
            trial_photos = db.list_files(
                "trial",
                int(trial["id"]),
                "照片",
            )
            photo_section = self._section(
                f"试听课堂照片（{len(trial_photos)} 张）",
                ft.Column(
                    [
                        self._photo_strip(
                            int(trial["id"]),
                            trial_photos,
                            owner_type="trial",
                            add_label="加试听照片",
                            editable=True,
                            action=ft.Button(
                                "做试听海报",
                                icon=ft.Icons.AUTO_AWESOME,
                                on_click=lambda e, row=trial: (
                                    self._open_trial_poster_direct(row)
                                ),
                            ),
                        ),
                        ft.Text(
                            "照片会长期保存在这条试听记录里，自动压缩并显示缩略图；"
                            "点缩略图可以看大图或删除，做海报时自动使用前 4 张。",
                            size=11,
                            color=ft.Colors.GREY_600,
                        ),
                    ],
                    spacing=8,
                ),
            )
        else:
            photo_section = self._section(
                "试听课堂照片",
                ft.Text(
                    "先保存这条试听记录，再回到编辑页就能上传孩子的试听课堂照片。",
                    size=12,
                    color=ft.Colors.GREY_600,
                ),
            )
        intake_section = self._section(
            "试听前沟通",
            ft.Column(
                [
                    grid(
                        [
                            experience,
                            area,
                            campus,
                            caregiver,
                            competition,
                        ]
                    ),
                    ft.Column(
                        [
                            ft.Text(
                                "现在上的课外班（可多选）",
                                size=12,
                                color=ft.Colors.GREY_700,
                            ),
                            ft.Row(
                                [
                                    ft.Container(
                                        box,
                                        width=124,
                                    )
                                    for _label, box in class_checks
                                ],
                                spacing=4,
                                run_spacing=2,
                                wrap=True,
                            ),
                        ],
                        spacing=3,
                        tight=True,
                    ),
                    ft.Column(
                        [
                            ft.Text(
                                "希望孩子获得什么（可多选）",
                                size=12,
                                color=ft.Colors.GREY_700,
                            ),
                            ft.Row(
                                [
                                    ft.Container(
                                        box,
                                        width=148,
                                    )
                                    for _label, box in goal_checks
                                ],
                                spacing=4,
                                run_spacing=2,
                                wrap=True,
                            ),
                        ],
                        spacing=3,
                        tight=True,
                    ),
                    grid([other_classes_note, main_concern]),
                ],
                spacing=10,
            ),
        )
        follow_section = self._section(
            "试听后建议与下一步",
            ft.Column(
                [
                    grid(
                        [
                            intent,
                            recommended_level,
                            next_follow_up,
                            lost_reason,
                            lost_reason_note,
                            next_action,
                        ]
                    ),
                    ft.Text(
                        "推荐级别告诉家长从哪里开始；下次跟进日期会进入今日、逾期和高意向筛选。",
                        size=11,
                        color=ft.Colors.GREY_600,
                    ),
                ],
                spacing=8,
            ),
        )
        review_section = self._section(
            "试听课评（对外）",
            ft.Column(
                [
                    grid([trial_review]),
                    ft.Text(
                        "课评平时不在试听列表里展开，只在这里和试听海报中查看、修改。",
                        size=11,
                        color=ft.Colors.GREY_600,
                    ),
                ],
                spacing=8,
            ),
        )
        note_section = self._section(
            "内部备注",
            ft.Column(
                [
                    grid([note]),
                    ft.Text(
                        "备注只给内部跟进使用，不会印到试听海报。",
                        size=11,
                        color=ft.Colors.GREY_600,
                    ),
                ],
                spacing=8,
            ),
        )
        content = ft.Column(
            [
                basic_section,
                schedule_section,
                photo_section,
                intake_section,
                follow_section,
                review_section,
                note_section,
                ft.Container(height=8),
            ],
            spacing=12,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )
        return ft.Column(
            [page_head, content],
            spacing=12,
            expand=True,
        )
