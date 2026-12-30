"""外壳与导航。"""

from __future__ import annotations

import flet as ft

import db

TAB_DASHBOARD = 9


class ShellMixin:
    """外壳与导航（ClassHoursApp 的一部分）。"""

    def is_wide(self) -> bool:
        return (self.page.width or 1000) >= 820

    def _nav_items(self):
        if self.is_student():
            return [
                (ft.Icons.HOME_OUTLINED, ft.Icons.HOME, "我的"),
                (ft.Icons.SCHOOL_OUTLINED, ft.Icons.SCHOOL, "课程"),
                (ft.Icons.FORUM_OUTLINED, ft.Icons.FORUM, "论坛"),
                (ft.Icons.CALCULATE_OUTLINED, ft.Icons.CALCULATE, "工具"),
            ]
        return [
            (ft.Icons.TODAY_OUTLINED, ft.Icons.TODAY, "今天"),
            (ft.Icons.PEOPLE_OUTLINE, ft.Icons.PEOPLE, "学员"),
            (ft.Icons.SCHOOL_OUTLINED, ft.Icons.SCHOOL, "课程"),
            (ft.Icons.PERSON_SEARCH, ft.Icons.PERSON_SEARCH, "试听"),
            (ft.Icons.PAYMENTS_OUTLINED, ft.Icons.PAYMENTS, "缴费"),
            (ft.Icons.FORUM_OUTLINED, ft.Icons.FORUM, "论坛"),
            (ft.Icons.CALCULATE_OUTLINED, ft.Icons.CALCULATE, "工具"),
            (ft.Icons.INSIGHTS_OUTLINED, ft.Icons.INSIGHTS, "报表"),
            (
                ft.Icons.WORKSPACE_PREMIUM_OUTLINED,
                ft.Icons.WORKSPACE_PREMIUM,
                "竞技",
            ),
            (ft.Icons.SETTINGS_OUTLINED, ft.Icons.SETTINGS, "设置"),
        ]

    def _nav_tab_indices(self) -> list[int]:
        """导航顺序和页签编号分开，新增工具时不打乱已有页面。"""
        if self.is_student():
            return [0, 1, 2, 3]
        return [TAB_DASHBOARD, 0, 1, 2, 3, 4, 8, 5, 6, 7]

    def _mobile_primary_indices(self) -> list[int]:
        """手机底栏只放每天最常用的入口，其余收进「更多」。"""
        if self.is_student():
            return self._nav_tab_indices()
        return [TAB_DASHBOARD, 0, 1]

    def _mobile_more_indices(self) -> list[int]:
        if self.is_student():
            return []
        primary = set(self._mobile_primary_indices())
        return [i for i in self._nav_tab_indices() if i not in primary]

    def _nav_item(self, index: int) -> tuple:
        for item_index, item in zip(self._nav_tab_indices(), self._nav_items()):
            if item_index == index:
                return item
        raise KeyError(index)

    def render(self) -> None:
        self.page.clean()
        if self.user is None:
            self.page.add(self._login_view())
            self.page.update()
            self._start_restore_login()  # 浏览器里记着账号就直接进去，不用再输密码
            return
        wide = self.is_wide()
        self._last_wide = wide
        body = ft.Container(
            content=ft.Column(
                [self._account_bar(), self._body()],
                expand=True,
                spacing=8,
            ),
            expand=True,
            padding=ft.Padding.symmetric(horizontal=14, vertical=12),
        )
        if wide:
            self.page.add(
                ft.Row(
                    [self._rail(), ft.VerticalDivider(width=1), body],
                    expand=True,
                    spacing=0,
                    vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                )
            )
        else:
            self.page.add(
                ft.Column(
                    [body, ft.Divider(height=1, thickness=1), self._bottom_bar()],
                    expand=True,
                    spacing=0,
                )
            )
        self.page.update()
        pending = self._pending_student_credentials
        if pending is not None:
            self._pending_student_credentials = None
            self._show_student_credentials(*pending)

    def _account_bar(self) -> ft.Row:
        role = (self.user or {}).get("role")
        role_label = db.ROLE_NAMES.get(role, "账号")
        scope_label = {
            db.ROLE_ROOT: "全部数据与权限",
            db.ROLE_TEACHER: "可编辑本人负责的记录",
            db.ROLE_STUDENT: "仅查看本人信息",
        }.get(role, "")
        display_name = (
            (self.user or {}).get("forum_nickname") or ""
            if self.is_student()
            else self._whoami()
        )
        identity = (
            role_label
            if not display_name or display_name == role_label
            else f"{display_name} · {role_label}"
        )
        account_button = ft.PopupMenuButton(
            content=ft.Container(
                content=ft.Row(
                    [
                        ft.Icon(
                            ft.Icons.ACCOUNT_CIRCLE_OUTLINED,
                            size=18,
                            color=ft.Colors.BLUE_700,
                        ),
                        ft.Text(
                            identity,
                            size=12,
                            weight=ft.FontWeight.W_600,
                            color=ft.Colors.GREY_800,
                        ),
                        ft.Text(
                            scope_label,
                            size=11,
                            color=ft.Colors.GREY_600,
                        ),
                        ft.Icon(
                            ft.Icons.KEYBOARD_ARROW_DOWN,
                            size=18,
                            color=ft.Colors.GREY_500,
                        ),
                    ],
                    spacing=6,
                    tight=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                border=ft.Border.all(1, ft.Colors.GREY_300),
                border_radius=18,
                bgcolor=ft.Colors.WHITE,
            ),
            items=[
                ft.PopupMenuItem(
                    content="修改密码",
                    icon=ft.Icons.KEY_OUTLINED,
                    on_click=lambda e: self._open_change_password(),
                ),
                ft.PopupMenuItem(
                    content="退出登录",
                    icon=ft.Icons.LOGOUT,
                    on_click=lambda e: self.logout(),
                ),
            ],
            tooltip="当前账号",
        )
        return ft.Row(
            [account_button],
            alignment=ft.MainAxisAlignment.END,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _on_resize(self, e) -> None:
        if self.is_wide() != self._last_wide:
            self.render()

    def _goto(self, index: int) -> None:
        """切换页面。用明确的点击事件，避免控件自己乱跳。"""
        if (
            index == self.tab
            and self.student_id is None
            and self.lesson_id is None
            and not self.show_schedule
            and self.quiz_attempt_id is None
            and not self.trial_editor_open
        ):
            return
        self.trial_editor_open = False
        self.trial_editor_id = None
        self.trial_editor_prefill = None
        self.tab = index
        self.student_id = None
        self.lesson_id = None
        self.show_schedule = False
        self.quiz_attempt_id = None
        self.quiz_question_index = 0
        self.quiz_draft = {}
        self.render()

    def _nav_button(self, index: int, icon, selected_icon, label: str, wide: bool) -> ft.Container:
        active = self.tab == index
        color = ft.Colors.BLUE_700 if active else ft.Colors.GREY_600
        content = ft.Column(
            [
                ft.Icon(selected_icon if active else icon, color=color, size=24),
                ft.Text(
                    label,
                    size=11 if wide else 12,
                    color=color,
                    weight=ft.FontWeight.W_600 if active else ft.FontWeight.NORMAL,
                ),
            ],
            spacing=3,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER,
        )
        return ft.Container(
            content=content,
            width=72 if wide else None,
            height=64 if wide else 56,
            expand=None if wide else True,
            border_radius=16 if wide else 12,
            bgcolor=ft.Colors.BLUE_50 if active else None,
            ink=True,
            alignment=ft.Alignment.CENTER,
            on_click=lambda e, i=index: self._goto(i),
        )

    def _rail(self) -> ft.Container:
        items = list(zip(self._nav_tab_indices(), self._nav_items()))
        return ft.Container(
            content=ft.Column(
                [
                    self._nav_button(i, ic, sic, lb, True)
                    for i, (ic, sic, lb) in items
                ],
                spacing=8,
                scroll=ft.ScrollMode.AUTO,
                expand=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            width=96,
            padding=ft.Padding.symmetric(horizontal=6, vertical=12),
            bgcolor=ft.Colors.WHITE,
        )

    def _bottom_bar(self) -> ft.Container:
        primary = self._mobile_primary_indices()
        buttons = [
            self._nav_button(index, *self._nav_item(index), False)
            for index in primary
        ]
        if self._mobile_more_indices():
            buttons.append(self._mobile_more_button())
        return ft.Container(
            content=ft.Row(
                buttons,
                spacing=4,
            ),
            padding=ft.Padding.symmetric(horizontal=6, vertical=4),
            bgcolor=ft.Colors.WHITE,
        )

    def _mobile_more_button(self) -> ft.Container:
        active = self.tab in self._mobile_more_indices()
        color = ft.Colors.BLUE_700 if active else ft.Colors.GREY_600
        return ft.Container(
            content=ft.Column(
                [
                    ft.Icon(
                        ft.Icons.APPS if active else ft.Icons.APPS_OUTLINED,
                        color=color,
                        size=24,
                    ),
                    ft.Text(
                        "更多",
                        size=12,
                        color=color,
                        weight=ft.FontWeight.W_600 if active else ft.FontWeight.NORMAL,
                    ),
                ],
                spacing=3,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
            ),
            height=56,
            expand=True,
            border_radius=12,
            bgcolor=ft.Colors.BLUE_50 if active else None,
            ink=True,
            alignment=ft.Alignment.CENTER,
            on_click=lambda e: self._open_more_menu(),
        )

    def _open_more_menu(self) -> None:
        rows = []
        for index in self._mobile_more_indices():
            icon, selected_icon, label = self._nav_item(index)
            active = self.tab == index
            color = ft.Colors.BLUE_700 if active else ft.Colors.GREY_800

            def open_page(e, page_index=index) -> None:
                self.page.pop_dialog()
                self._goto(page_index)

            rows.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Icon(
                                selected_icon if active else icon,
                                size=22,
                                color=color,
                            ),
                            ft.Text(
                                label,
                                size=15,
                                weight=ft.FontWeight.W_600 if active else ft.FontWeight.NORMAL,
                                color=color,
                                expand=True,
                            ),
                            ft.Icon(
                                ft.Icons.CHEVRON_RIGHT,
                                size=18,
                                color=ft.Colors.GREY_400,
                            ),
                        ],
                        spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    height=56,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=6),
                    border_radius=10,
                    bgcolor=ft.Colors.BLUE_50 if active else ft.Colors.GREY_50,
                    ink=True,
                    on_click=open_page,
                )
            )

        sheet = ft.BottomSheet(
            content=ft.Container(
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Text(
                                    "更多功能",
                                    size=20,
                                    weight=ft.FontWeight.BOLD,
                                    expand=True,
                                ),
                                ft.IconButton(
                                    ft.Icons.CLOSE,
                                    tooltip="关闭",
                                    on_click=self._close,
                                ),
                            ],
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        ft.Column(rows, spacing=6, tight=True),
                        ft.Container(height=8),
                    ],
                    spacing=12,
                    tight=True,
                ),
                padding=ft.Padding(left=16, top=8, right=16, bottom=20),
            ),
            show_drag_handle=True,
            use_safe_area=True,
            scrollable=True,
        )
        self._show(sheet)

    def _body(self) -> ft.Control:
        # 只有真正渲染聊天页时才保持在线心跳；离开工具页就停止刷新消息。
        self._chat_view_active = False
        if self.is_student():
            if self.quiz_attempt_id is not None:
                return self._quiz_attempt_view()
            if self.tab == 1:
                return self._student_course_view()
            if self.tab == 2:
                return self._forum_view()
            if self.tab == 3:
                return self._tools_view()
            return self._student_portal_view()
        if self.tab == TAB_DASHBOARD:
            return self._dashboard_view()
        if self.tab == 0:
            # 从学员页点进某节课，看课次详情；返回就回到这个学员
            if self.lesson_id is not None:
                return self._lesson_detail_view(self.lesson_id)
            return (
                self._students_view()
                if self.student_id is None
                else self._student_detail_view(self.student_id)
            )
        if self.tab == 1:
            # 课程：课程列表 + 排课表 + 上课记录（待补课、搜课次）
            if self.lesson_id is not None:
                return self._lesson_detail_view(self.lesson_id)
            return self._schedule_view()
        if self.tab == 2:
            return self._trials_view()
        if self.tab == 3:
            return self._payments_view()
        if self.tab == 4:
            return self._forum_view()
        if self.tab == 5:
            return self._reports_view()
        if self.tab == 6:
            return self._badge_directory_view()
        if self.tab == 7:
            return self._settings_view()
        return self._tools_view()

    def open_lesson(self, lesson_id: int | None) -> None:
        self.lesson_id = lesson_id
        self.render()

    def open_schedule(self, show: bool = True) -> None:
        """去「课程」栏目。"""
        self.show_schedule = show
        self.tab = 1
        self.lesson_id = None
        self.student_id = None
        self.render()

    def open_student(self, student_id: int | None) -> None:
        db.advance_student_grades()
        if student_id != self.student_id:
            self._student_edit_id = None
        self.student_id = student_id
        self.lesson_id = None
        self.render()
