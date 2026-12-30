"""日常小工具：答题、3D 打印积分和分类整理过的网站工具。"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_CEILING

import flet as ft

import db
from .common import DIALOG_WIDTH, _tf


PRINT_POINTS_PER_GRAM = Decimal("4")
PRINT_POINTS_PER_HALF_HOUR = Decimal("20")


def print_half_hour_units(duration_hours) -> int:
    """每开始一个 30 分钟按一档，不足 30 分钟也按一档。"""
    try:
        duration = Decimal(str(duration_hours))
    except (InvalidOperation, TypeError, ValueError) as err:
        raise ValueError("请填写打印时长") from err
    if duration <= 0:
        raise ValueError("打印时长必须大于 0")
    return int(
        (duration / Decimal("0.5")).to_integral_value(rounding=ROUND_CEILING)
    )


def calculate_3d_print_points(weight_g, duration_hours) -> float:
    """按耗材重量和打印时长分别计分，避免连乘后消耗过高。"""
    try:
        weight = Decimal(str(weight_g))
    except (InvalidOperation, TypeError, ValueError) as err:
        raise ValueError("请填写耗材重量") from err
    if weight <= 0:
        raise ValueError("耗材重量必须大于 0")
    units = print_half_hour_units(duration_hours)
    raw_points = (
        weight * PRINT_POINTS_PER_GRAM
        + Decimal(units) * PRINT_POINTS_PER_HALF_HOUR
    )
    return float(raw_points.to_integral_value(rounding=ROUND_CEILING))


def format_print_hours(duration_hours) -> str:
    """把时长写成简洁的小时数字，例如 1.8 小时。"""
    hours = Decimal(str(duration_hours))
    return f"{hours.normalize():f} 小时"


def parse_print_hours(value) -> Decimal:
    """把 1.8 这样的小时数转成计算结果使用的数字。"""
    text = str(value or "").strip()
    if text.endswith("小时"):
        text = text[:-2].strip()
    try:
        hours = Decimal(text)
    except (InvalidOperation, TypeError, ValueError) as err:
        raise ValueError("请填写小时数，例如 1.8") from err
    if hours <= 0:
        raise ValueError("打印时长必须大于 0")
    return hours


WEB_TOOL_CATEGORY_STYLES = {
    "竞赛题库": (
        ft.Icons.QUIZ_OUTLINED,
        ft.Colors.DEEP_ORANGE_700,
        ft.Colors.ORANGE_50,
    ),
    "编程学习": (ft.Icons.CODE, ft.Colors.INDIGO_700, ft.Colors.INDIGO_50),
    "创意制作": (
        ft.Icons.PALETTE_OUTLINED,
        ft.Colors.TEAL_700,
        ft.Colors.TEAL_50,
    ),
    "课堂辅助": (
        ft.Icons.SCHOOL_OUTLINED,
        ft.Colors.PURPLE_700,
        ft.Colors.PURPLE_50,
    ),
}
DEFAULT_WEB_TOOL_CATEGORY_STYLE = (
    ft.Icons.FOLDER_OUTLINED,
    ft.Colors.BLUE_700,
    ft.Colors.BLUE_50,
)


def web_tool_category_style(category: str) -> tuple[object, str, str]:
    """分类标题和卡片共用同一套图标、文字色和浅底色。"""
    return WEB_TOOL_CATEGORY_STYLES.get(
        (category or "").strip() or "未分类",
        DEFAULT_WEB_TOOL_CATEGORY_STYLE,
    )


def group_web_tools_by_category(tools: list[dict]) -> list[tuple[str, list[dict]]]:
    """按分类聚合网站；建议分类优先，自定义分类随后，未分类放最后。"""
    grouped: dict[str, list[dict]] = {}
    for tool in tools:
        category = str(tool.get("category") or "").strip() or "未分类"
        grouped.setdefault(category, []).append(tool)
    preferred = {
        name: index for index, name in enumerate(db.WEB_TOOL_SUGGESTED_CATEGORIES)
    }

    def sort_key(item: tuple[str, list[dict]]) -> tuple[int, int, str]:
        category = item[0]
        if category in preferred:
            return (0, preferred[category], "")
        if category == "未分类":
            return (2, 0, "")
        return (1, 0, category)

    return sorted(grouped.items(), key=sort_key)


class ToolsMixin:
    """工具栏页面（ClassHoursApp 的一部分）。"""

    async def _open_web_tool(self, url: str) -> None:
        await self.launcher.launch_url(url, web_only_window_name="_blank")

    def _open_web_tool_dialog(self, tool: dict | None = None) -> None:
        if not self.is_admin():
            self._toast("只有管理员可以维护网站工具")
            return
        editing = tool is not None
        title = _tf(
            "网站名称 *",
            (tool or {}).get("title", ""),
            width=DIALOG_WIDTH,
            hint_text="例如 Scratch 官网",
        )
        url = _tf(
            "网址 *",
            (tool or {}).get("url", ""),
            width=DIALOG_WIDTH,
            hint_text="example.com 或 https://example.com",
        )
        category = _tf(
            "分类 *",
            (tool or {}).get("category", ""),
            width=DIALOG_WIDTH,
            hint_text="例如 竞赛题库",
        )
        known_categories = db.list_web_tool_categories()
        if known_categories:
            category.width = None
            category.expand = True
            picker = ft.Dropdown(
                label="已有分类",
                options=[
                    ft.DropdownOption(key=name, text=name)
                    for name in known_categories
                ],
                dense=True,
                width=112,
                hint_text="选一个",
                enable_filter=True,
            )

            def pick_category(e) -> None:
                name = (e.control.value or "").strip()
                if not name:
                    return
                category.value = name
                e.control.value = None
                category.update()

            picker.on_select = pick_category
            category_input: ft.Control = ft.Row(
                [category, picker],
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        else:
            category_input = category

        def save(e=None) -> None:
            title.error = None
            url.error = None
            category.error = None
            try:
                if editing:
                    db.update_web_tool(
                        tool["id"],
                        self._my_user_id() or 0,
                        title.value or "",
                        url.value or "",
                        category.value or "",
                    )
                else:
                    db.create_web_tool(
                        self._my_user_id() or 0,
                        title.value or "",
                        url.value or "",
                        category.value or "",
                    )
            except (PermissionError, ValueError) as err:
                message = str(err)
                if message == "只有管理员可以维护网站工具":
                    self._toast(message)
                elif "名称" in message:
                    title.error = message
                    title.update()
                elif "分类" in message:
                    category.error = message
                    category.update()
                else:
                    url.error = message
                    url.update()
                return
            self._finish("网站工具已更新" if editing else "网站工具已添加")

        self._show(
            self._dialog(
                "编辑网站工具" if editing else "添加网站工具",
                self._form_column(
                    [
                        title,
                        url,
                        category_input,
                        ft.Text(
                            "分类可手填，也可从「已有分类」里选；"
                            "同类网站会自动排在一起。",
                            size=11,
                            color=ft.Colors.GREY_600,
                        ),
                    ]
                ),
                [
                    ft.TextButton("取消", on_click=self._close),
                    ft.Button(
                        "保存修改" if editing else "添加网站",
                        on_click=save,
                    ),
                ],
            )
        )

    def _web_tool_card(self, tool: dict) -> ft.Container:
        category = str(tool.get("category") or "").strip() or "未分类"
        category_icon, category_color, category_bg = web_tool_category_style(category)
        admin_actions = (
            [
                ft.IconButton(
                    ft.Icons.EDIT_OUTLINED,
                    tooltip="编辑网站工具",
                    on_click=lambda e, row=tool: self._open_web_tool_dialog(row),
                ),
                ft.IconButton(
                    ft.Icons.DELETE_OUTLINE,
                    tooltip="删除网站工具",
                    on_click=lambda e, row=tool: self._confirm(
                        "删除网站工具",
                        f"确定删除「{row['title']}」吗？",
                        lambda: db.delete_web_tool(
                            row["id"], self._my_user_id() or 0
                        ),
                        done_text="网站工具已删除",
                    ),
                ),
            ]
            if self.is_admin()
            else []
        )
        return ft.Container(
            ft.Column(
                [
                    ft.Row(
                        [
                            ft.Container(
                                ft.Icon(
                                    category_icon,
                                    size=20,
                                    color=category_color,
                                ),
                                width=36,
                                height=36,
                                border_radius=8,
                                bgcolor=category_bg,
                                alignment=ft.Alignment.CENTER,
                            ),
                            ft.Text(
                                category,
                                size=11,
                                color=category_color,
                                expand=True,
                            ),
                            *admin_actions,
                        ],
                        spacing=4,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Text(
                        tool["title"],
                        size=16,
                        weight=ft.FontWeight.W_600,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                    ft.Text(
                        tool["url"],
                        size=11,
                        color=ft.Colors.GREY_600,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                    ft.Row(
                        [
                            ft.Button(
                                "打开网站",
                                icon=ft.Icons.OPEN_IN_NEW,
                                on_click=lambda e, row=tool: self.page.run_task(
                                    self._open_web_tool, row["url"]
                                ),
                            )
                        ],
                        alignment=ft.MainAxisAlignment.END,
                    ),
                ],
                spacing=8,
                tight=True,
            ),
            padding=12,
            border_radius=12,
            bgcolor=ft.Colors.WHITE,
            border=ft.Border.all(1, ft.Colors.GREY_300),
        )

    def _web_tool_group(self, category: str, tools: list[dict]) -> ft.Control:
        icon, color, bgcolor = web_tool_category_style(category)
        return ft.Column(
            [
                ft.Row(
                    [
                        ft.Container(
                            ft.Icon(icon, size=18, color=color),
                            width=30,
                            height=30,
                            border_radius=8,
                            bgcolor=bgcolor,
                            alignment=ft.Alignment.CENTER,
                        ),
                        ft.Text(
                            category,
                            size=14,
                            weight=ft.FontWeight.W_600,
                        ),
                        ft.Text(
                            f"{len(tools)} 个",
                            size=11,
                            color=ft.Colors.GREY_600,
                        ),
                    ],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.ResponsiveRow(
                    [
                        ft.Container(
                            self._web_tool_card(tool),
                            col={"xs": 12, "md": 6},
                        )
                        for tool in tools
                    ],
                    spacing=12,
                    run_spacing=12,
                ),
            ],
            spacing=8,
        )

    def _web_tools_view(self) -> ft.Control:
        tools = db.list_web_tools()
        if tools:
            groups = group_web_tools_by_category(tools)
            body: ft.Control = ft.Column(
                [self._web_tool_group(category, rows) for category, rows in groups],
                spacing=18,
            )
        else:
            body = ft.Container(
                ft.Text(
                    (
                        "还没有网站工具。点右上角「添加网站」，填写分类后，"
                        "同类网站会自动排在一起。"
                        if self.is_admin()
                        else "管理员还没有添加网站工具。"
                    ),
                    size=12,
                    color=ft.Colors.GREY_600,
                ),
                padding=14,
                border_radius=10,
                bgcolor=ft.Colors.GREY_50,
            )
        return ft.Column(
            [
                ft.Row(
                    [
                        ft.Text(
                            f"网站工具（{len(tools)}）",
                            size=15,
                            weight=ft.FontWeight.W_600,
                            expand=True,
                        ),
                        ft.Text("全机构共用 · 仅管理员可维护", size=11, color=ft.Colors.GREY_500),
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                body,
            ],
            spacing=8,
        )

    def _tool_sections(self) -> list[tuple[str, str, str, object]]:
        items = [
            ("答题", "答题工具", "答题", ft.Icons.QUIZ_OUTLINED),
            ("3D", "3D 打印积分", "3D 积分", ft.Icons.PRINT_OUTLINED),
            ("chat", "教室聊天", "聊天", ft.Icons.FORUM_OUTLINED),
            ("网站", "网站工具", "网站", ft.Icons.LANGUAGE),
        ]
        return items if not self.is_student() else items[1:]

    def _change_tools_section(self, e) -> None:
        selected = list(e.control.selected or [])
        if not selected:
            return
        self.tools_section = selected[0]
        self.render()

    def _tools_selector(
        self,
        sections: list[tuple[str, str, str, object]],
        selected: str,
    ) -> ft.Control:
        wide = self.is_wide()
        width = min(660, max(320, int(self.page.width or 900) - 48))
        segmented = ft.SegmentedButton(
            segments=[
                ft.Segment(
                    value=value,
                    label=label if wide else short_label,
                    icon=icon if wide else None,
                )
                for value, label, short_label, icon in sections
            ],
            selected=[selected],
            show_selected_icon=False,
            allow_empty_selection=False,
            width=width,
            on_change=self._change_tools_section,
        )
        return ft.Row(
            [
                ft.Container(
                    segmented,
                    padding=4,
                    border=ft.Border.all(1, ft.Colors.GREY_300),
                    border_radius=12,
                    bgcolor=ft.Colors.WHITE,
                )
            ]
        )

    def _tools_view(self) -> ft.Control:
        sections = self._tool_sections()
        allowed = {value for value, _label, _short, _icon in sections}
        selected = (
            self.tools_section
            if self.tools_section in allowed
            else sections[0][0]
        )
        self.tools_section = selected
        if selected != "chat":
            self._chat_messages_ref = None
            self._chat_online_ref = None
            self._chat_pending_ref = None
            self._chat_input = None
        weight = _tf(
            "耗材重量（克）",
            hint_text="例如 12.5",
            keyboard_type=ft.KeyboardType.NUMBER,
            expand=True,
        )
        duration = _tf(
            "打印时长（小时）",
            hint_text="例如 1.8",
            prefix_icon=ft.Icons.SCHEDULE,
            expand=True,
        )
        result = ft.Text(
            "等待计算",
            size=16,
            color=ft.Colors.GREY_600,
        )
        formula = ft.Text(
            "填写耗材重量和打印时长后，点「计算积分」。",
            size=12,
            color=ft.Colors.GREY_700,
        )

        def calculate(e=None) -> None:
            weight.error = None
            duration.error = None
            try:
                weight_value = float((weight.value or "").strip())
            except ValueError:
                weight.error = "请填写数字"
                weight.update()
                return
            try:
                duration_value = parse_print_hours(duration.value)
                units = print_half_hour_units(duration_value)
                points = calculate_3d_print_points(weight_value, duration_value)
            except ValueError as err:
                duration.error = str(err)
                duration.update()
                return

            weight.update()
            duration.update()
            result.value = f"{db.num_text(points)} 积分"
            result.size = 32
            result.weight = ft.FontWeight.BOLD
            result.color = ft.Colors.BLUE_700
            formula.value = (
                f"{format_print_hours(duration_value)} · "
                f"{db.num_text(weight_value)}g × "
                f"{db.num_text(float(PRINT_POINTS_PER_GRAM))} + {units} 档 × "
                f"{db.num_text(float(PRINT_POINTS_PER_HALF_HOUR))}"
                f" = {db.num_text(points)} 积分"
            )
            result.update()
            formula.update()

        def rule_chip(text: str) -> ft.Container:
            return ft.Container(
                ft.Text(text, size=12, color=ft.Colors.GREY_700),
                padding=ft.Padding.symmetric(horizontal=9, vertical=5),
                border_radius=16,
                bgcolor=ft.Colors.GREY_100,
            )

        rules = ft.Row(
            [
                rule_chip(
                    f"每克 {db.num_text(float(PRINT_POINTS_PER_GRAM))} 积分"
                ),
                rule_chip(
                    "每半小时 "
                    f"+{db.num_text(float(PRINT_POINTS_PER_HALF_HOUR))} 积分"
                ),
                rule_chip("不足半小时按 1 档"),
                rule_chip("结果向上取整"),
            ],
            spacing=8,
            run_spacing=8,
            wrap=True,
        )
        duration_help = ft.Text(
            "直接填小时数 · 例如 1.8、2.5；不足半小时也按半小时算。",
            size=12,
            color=ft.Colors.GREY_600,
        )
        form = ft.Column(
            [
                weight,
                duration,
                duration_help,
                ft.Row(
                    [
                        ft.Button(
                            "计算积分",
                            icon=ft.Icons.CALCULATE,
                            on_click=calculate,
                        )
                    ],
                    alignment=ft.MainAxisAlignment.END,
                ),
            ],
            spacing=10,
            tight=True,
        )
        result_panel = ft.Container(
            ft.Column(
                [
                    ft.Text("应扣积分", size=12, color=ft.Colors.BLUE_800),
                    result,
                    formula,
                ],
                spacing=5,
                tight=True,
            ),
            padding=16,
            border_radius=10,
            bgcolor=ft.Colors.BLUE_50,
            alignment=ft.Alignment.CENTER_LEFT,
        )

        print_tool = self._section(
            "3D 打印积分",
            ft.Column(
                [
                    rules,
                    ft.ResponsiveRow(
                        [
                            ft.Container(
                                form,
                                col={"xs": 12, "md": 7},
                            ),
                            ft.Container(
                                result_panel,
                                col={"xs": 12, "md": 5},
                            ),
                        ],
                        spacing=12,
                        run_spacing=12,
                    ),
                ],
                spacing=12,
            ),
            action=ft.Row(
                [
                    ft.Icon(ft.Icons.PRINT_OUTLINED, size=18),
                    ft.Text("工具 01", size=12, color=ft.Colors.BLUE_700),
                ],
                spacing=4,
            ),
        )
        if selected == "答题":
            active_tool = self._quiz_tools_view(show_heading=False)
            actions = ft.Row(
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
            )
        elif selected == "3D":
            active_tool = print_tool
            actions = None
        elif selected == "chat":
            active_tool = self._chat_view()
            actions = None
        else:
            active_tool = self._web_tools_view()
            actions = (
                ft.Button(
                    "添加网站",
                    icon=ft.Icons.ADD,
                    on_click=lambda e: self._open_web_tool_dialog(),
                )
                if self.is_admin()
                else None
            )
        content = ft.Column(
            [
                self._header(
                    "工具栏",
                    "答题、打印积分、教室聊天和网站链接分别进入各自工作区。",
                    [actions] if actions is not None else None,
                ),
                self._tools_selector(sections, selected),
                active_tool,
            ],
            spacing=12,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
        )
        return content
