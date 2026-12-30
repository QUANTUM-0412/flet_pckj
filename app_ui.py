"""课时记录平台 —— 界面层（组合入口）。

一套界面同时适配电脑浏览器和手机：屏幕窄就用底部导航，屏幕宽就用左侧导航。
界面代码按功能拆在 ui/ 包里，这里把各部分拼成一个完整的 ClassHoursApp。
"""

from __future__ import annotations

from datetime import date

import flet as ft

from ui.auth import AuthMixin
from ui.shell import ShellMixin
from ui.dashboard import DashboardMixin
from ui.widgets import WidgetsMixin
from ui.students import StudentsMixin
from ui.schedule import ScheduleMixin
from ui.lessons import LessonsMixin
from ui.lesson_detail import LessonDetailMixin
from ui.lesson_dialogs import LessonDialogsMixin
from ui.payments import PaymentsMixin
from ui.points import PointsMixin
from ui.trials import TrialsMixin
from ui.reports import ReportsMixin
from ui.files import FilesMixin
from ui.hours import HoursMixin
from ui.enrollment import EnrollmentMixin
from ui.settings import SettingsMixin
from ui.forum import ForumMixin
from ui.student_portal import StudentPortalMixin
from ui.badges import BadgesMixin
from ui.tools import ToolsMixin
from ui.chat import ChatMixin
from ui.quiz import QuizMixin


class ClassHoursApp(
    AuthMixin,
    ShellMixin,
    DashboardMixin,
    WidgetsMixin,
    StudentsMixin,
    ScheduleMixin,
    LessonsMixin,
    LessonDetailMixin,
    LessonDialogsMixin,
    PaymentsMixin,
    PointsMixin,
    TrialsMixin,
    ReportsMixin,
    FilesMixin,
    HoursMixin,
    EnrollmentMixin,
    SettingsMixin,
    ForumMixin,
    StudentPortalMixin,
    BadgesMixin,
    ToolsMixin,
    ChatMixin,
    QuizMixin,
):
    """整个应用的界面，由 ui/ 里各个功能模块拼成。"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.tab = 0
        self.student_id: int | None = None
        self._student_edit_id: int | None = None
        self.lesson_id: int | None = None
        self.show_schedule = False
        self.schedule_date = date.today().isoformat()
        self.report_month = date.today().strftime("%Y-%m")
        self.keyword = ""
        self.filter_name = ""
        self.filter_phone = ""
        self.filter_grade = ""
        self.filter_school = ""
        self.filter_owner: str | None = None
        self.lesson_keyword = ""
        self.forum_keyword = ""
        self.quiz_attempt_id: int | None = None
        self.quiz_question_index = 0
        self.quiz_draft: dict[str, list[str]] = {}
        self.tools_section = "答题"
        self.lesson_week = ""  # 空着就是本周；否则存那一周的周一（YYYY-MM-DD）
        self.course_month = date.today().strftime("%Y-%m")
        self.course_status_filter = "unclosed"
        self.course_teacher_filter = ""  # 空着按身份：老师看自己，管理员看全部
        self.course_category_filter = ""
        self.course_subject_filter = ""
        self.status_filter = "在读"
        self.trial_filter = ""
        self.trial_follow_filter = ""
        self.trial_editor_open = False
        self.trial_editor_id: int | None = None
        self.trial_editor_prefill: dict | None = None
        self.trial_editor_return_tab = 2
        self.trial_schedule_day = date.today().isoformat()
        self.trial_schedule_teacher_id = ""
        self.payment_month = ""  # 空着就是本月；否则 YYYY-MM
        self._last_wide: bool | None = None
        self._row_refs: dict[int, dict] = {}
        self._upload_target: tuple[str, int, str] | None = None
        self._files_callback = None
        self.user: dict | None = None
        self._init_chat_state()
        self._payment_items_map: dict[int, list[dict]] = {}
        self._poster_edit = False
        self._pending_student_credentials: tuple[dict, str | None] | None = None

        self.picker = ft.FilePicker(on_result=self._on_files_picked)
        self.launcher = ft.UrlLauncher()
        self.clipboard = ft.Clipboard()
        page.services.append(self.picker)
        page.services.append(self.launcher)
        page.services.append(self.clipboard)
        # 记住登录：把"上次登录的账号"存在浏览器本地，刷新／重启不用再输密码
        self.prefs = ft.SharedPreferences()
        page.services.append(self.prefs)
        self._restore_started = False

        page.title = "课时记录"
        page.theme_mode = ft.ThemeMode.LIGHT
        page.bgcolor = ft.Colors.GREY_100
        page.padding = 0
        page.on_resize = self._on_resize


__all__ = ["ClassHoursApp"]
