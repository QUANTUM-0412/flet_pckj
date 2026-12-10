"""答题工具的数据、权限、快照和学生界面的端到端自检。"""

from __future__ import annotations

import base64
import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP = pathlib.Path(tempfile.mkdtemp(prefix="class-hours-quiz-test-"))
os.environ["CLASS_HOURS_DB"] = str(TMP / "quiz.db")
os.environ["CLASS_HOURS_FILES"] = str(TMP / "files")

import flet as ft  # noqa: E402

import db  # noqa: E402
from app_ui import ClassHoursApp  # noqa: E402

ft.BaseControl.update = lambda self: None


class StubPage:
    def __init__(self, width: int = 1200, height: int = 900):
        self.width = width
        self.height = height
        self.controls = []
        self.dialogs = []
        self.overlay = []
        self.services = []
        self.theme_mode = None
        self.bgcolor = None
        self.padding = 0
        self.title = ""
        self.on_resize = None

    def clean(self):
        self.controls.clear()

    def add(self, *controls):
        self.controls.extend(controls)

    def update(self):
        pass

    def show_dialog(self, dialog):
        self.dialogs.append(dialog)

    def pop_dialog(self):
        if self.dialogs:
            self.dialogs.pop()

    def run_task(self, handler, *args):
        pass


def walk(control):
    yield control
    for attr in (
        "controls",
        "content",
        "columns",
        "rows",
        "cells",
        "actions",
        "title",
        "subtitle",
        "label",
        "leading",
        "trailing",
        "icon",
    ):
        value = getattr(control, attr, None)
        if isinstance(value, list):
            for item in value:
                if isinstance(item, ft.BaseControl):
                    yield from walk(item)
        elif isinstance(value, ft.BaseControl):
            yield from walk(value)


def find_text(control, needle: str) -> bool:
    return any(
        isinstance(
            item,
            (ft.Text, ft.TextField, ft.Markdown, ft.Checkbox, ft.Radio),
        )
        and needle in str(item.value or "")
        or isinstance(item, (ft.Checkbox, ft.Radio))
        and needle in str(item.label or "")
        for item in walk(control)
    )


def find_button(control, label: str):
    for item in walk(control):
        if isinstance(item, (ft.Button, ft.TextButton)) and item.content == label:
            return item
    raise AssertionError(f"找不到按钮：{label}")


def find_dropdown(control, label: str):
    for item in walk(control):
        if isinstance(item, ft.Dropdown) and item.label == label:
            return item
    raise AssertionError(f"找不到下拉框：{label}")


def find_field(control, label: str):
    for item in walk(control):
        if isinstance(item, ft.TextField) and item.label == label:
            return item
    raise AssertionError(f"找不到输入框：{label}")


def find_image(control, url_part: str):
    return next(
        (
            item
            for item in walk(control)
            if isinstance(item, ft.Image) and url_part in str(item.src or "")
        ),
        None,
    )


def check(condition, label: str) -> None:
    if not condition:
        raise AssertionError(label)
    print(f"  ✓ {label}")


def expect_error(kind, callback, label: str) -> None:
    try:
        callback()
    except kind:
        print(f"  ✓ {label}")
        return
    raise AssertionError(label)


class PickedFile:
    def __init__(self, name: str, data: bytes):
        self.name = name
        self.bytes = data


class FilePickEvent:
    def __init__(self, files: list[PickedFile]):
        self.files = files


class FieldEvent:
    def __init__(self, control):
        self.control = control


db.init_db()
root = next(user for user in db.list_users() if user["role"] == db.ROLE_ROOT)
teacher = db.create_user("quiz_teacher", "abcd1234", "王老师", db.ROLE_TEACHER)
other_teacher = db.create_user(
    "quiz_other", "abcd1234", "李老师", db.ROLE_TEACHER
)
student_id = db.create_student(
    {
        "name": "答题学生",
        "grade": "五年级",
        "status": "在读",
        "owner_teacher_id": teacher,
    }
)
other_student_id = db.create_student(
    {
        "name": "别的学生",
        "grade": "四年级",
        "status": "在读",
        "owner_teacher_id": other_teacher,
    }
)
student_account, student_password = db.ensure_student_account(student_id)

print("1. 题目校验与图片")
image_name = "quiz-stem.png"
(db.UPLOAD_DIR / image_name).write_bytes(
    base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl2nXQAAAAASUVORK5CYII="
    )
)
image_id = db.add_file(
    "quiz_question",
    0,
    "题干图片",
    "题干.png",
    image_name,
    (db.UPLOAD_DIR / image_name).stat().st_size,
    uploaded_by_user_id=teacher,
)
single_id = db.save_quiz_question(
    teacher,
    None,
    "单选题",
    "根据图片，结果是几？",
    image_id,
    [
        {"key": "A", "text": "2"},
        {"key": "B", "text": "4"},
        {"key": "C", "text": "6"},
    ],
    ["B"],
    "图中算式是 2 + 2。",
)
single = db.get_quiz_question(teacher, single_id)
check(single and single["correct_keys"] == ["B"], "单选题保存正确答案")
check(single["stem_image_file_id"] == image_id, "题干图片绑定成功")

multi_id = db.save_quiz_question(
    teacher,
    None,
    "多选题",
    "选出所有偶数。",
    None,
    [
        {"key": "A", "text": "2"},
        {"key": "B", "text": "3"},
        {"key": "C", "text": "4"},
        {"key": "D", "text": "5"},
    ],
    ["A", "C"],
    "2 和 4 是偶数。",
)
true_false_id = db.save_quiz_question(
    teacher,
    None,
    "判断题",
    "一个正方形有四条边。",
    None,
    [
        {"key": "A", "text": "正确"},
        {"key": "B", "text": "错误"},
    ],
    ["A"],
)
check(
    db.get_quiz_question(teacher, true_false_id)["options"][0]["text"] == "正确",
    "判断题固定正确／错误两个选项",
)
expect_error(
    ValueError,
    lambda: db.save_quiz_question(
        teacher,
        None,
        "单选题",
        "错误答案",
        None,
        [{"text": "A"}, {"text": "B"}],
        ["A", "B"],
    ),
    "单选题不能保存两个正确答案",
)
expect_error(
    PermissionError,
    lambda: db.get_quiz_question(other_teacher, single_id),
    "其他老师看不到不属于自己的题目",
)

print("2. 组卷、发布与历史快照")
paper_id = db.create_quiz_paper(
    teacher,
    "编程基础小测",
    "完成后检查错题。",
    [single_id, multi_id, true_false_id],
)
papers = db.list_quiz_papers(teacher)
check(
    papers[0]["question_count"] == 3 and papers[0]["total_points"] == 30,
    "试卷题数和总分自动汇总",
)
published = db.publish_quiz_paper(teacher, paper_id, [student_id])
check(
    published["created"] == 1 and not published["skipped"],
    "试卷可以发布给指定的在读学生",
)
published_again = db.publish_quiz_paper(teacher, paper_id, [student_id])
check(
    published_again["created"] == 0 and published_again["skipped"] == [student_id],
    "重复发布不会生成第二份任务",
)
expect_error(
    PermissionError,
    lambda: db.publish_quiz_paper(teacher, paper_id, [other_student_id]),
    "老师不能把试卷发给别的老师负责的学员",
)

# 发布后修改题目，学生任务仍然保持发布那一刻的内容。
db.save_quiz_question(
    teacher,
    single_id,
    "单选题",
    "题干已经被老师更新",
    None,
    [{"key": "A", "text": "选项一"}, {"key": "B", "text": "选项二"}],
    ["A"],
    "新解析",
)
assignment = db.list_student_quiz_assignments(student_id)[0]
assignment_detail = db.get_quiz_assignment(assignment["id"])
check(
    assignment_detail["questions"][0]["stem_text"] == "根据图片，结果是几？"
    and next(
        option["text"]
        for option in assignment_detail["questions"][0]["options"]
        if option["key"] in assignment_detail["questions"][0]["correct_keys"]
    )
    == "4",
    "发布后的题目和答案被冻结为快照",
)
single_snapshot = assignment_detail["questions"][0]
multi_snapshot = assignment_detail["questions"][1]
judgement_snapshot = assignment_detail["questions"][2]
check(
    [option["text"] for option in single_snapshot["options"]] != ["2", "4", "6"]
    and [option["text"] for option in multi_snapshot["options"]]
    != ["2", "3", "4", "5"],
    "发布时会打乱单选和多选选项",
)
single_correct_text = next(
    option["text"]
    for option in single_snapshot["options"]
    if option["key"] in single_snapshot["correct_keys"]
)
multi_correct_texts = sorted(
    option["text"]
    for option in multi_snapshot["options"]
    if option["key"] in multi_snapshot["correct_keys"]
)
check(
    single_correct_text == "4"
    and multi_correct_texts == ["2", "4"]
    and [option["key"] for option in single_snapshot["options"]]
    == ["A", "B", "C"],
    "打乱后正确答案同步重映射",
)
check(
    [option["text"] for option in judgement_snapshot["options"]]
    == ["正确", "错误"],
    "判断题保持正确／错误固定顺序",
)

print("3. 学生作答与自动判分")
attempt_id = db.start_quiz_attempt(assignment["id"], student_id)
db.save_quiz_answers(
    attempt_id,
    student_id,
    {
        str(single_id): ["B"],
        str(multi_id): ["A"],
        str(true_false_id): ["A"],
    },
)
result = db.submit_quiz_attempt(
    attempt_id,
    student_id,
    {
        str(single_id): ["B"],
        str(multi_id): ["A"],
        str(true_false_id): ["A"],
    },
)
check(
    result["status"] == "已交卷" and result["score"] == 20 and result["max_score"] == 30,
    "客观题自动判分且多选题漏选不得分",
)
check(
    result["results"][0]["correct"] and not result["results"][1]["correct"],
    "每题判题结果单独保存",
)
expect_error(
    ValueError,
    lambda: db.save_quiz_answers(attempt_id, student_id, {}),
    "交卷后不能再改答案",
)
attempts = db.list_quiz_attempts(teacher)
check(
    len(attempts) == 1 and attempts[0]["student_name"] == "答题学生",
    "老师能查看自己发布的作答记录",
)
check(
    db.get_quiz_attempt_for_author(other_teacher, attempt_id) is None,
    "其他老师不能查看这次作答",
)

print("4. 老师端与学生端界面")
app = ClassHoursApp(StubPage())
app.user = db.get_user(teacher)
app.tab = 8
app.tools_section = "答题"
app.render()
check(find_text(app.page.controls[0], "题库（3）"), "工具页有答题入口")
check(find_text(app.page.controls[0], "编程基础小测"), "工具页显示已创建的试卷")
check(find_button(app.page.controls[0], "新建题目"), "老师端有新建题目入口")
app._open_quiz_question_editor()
editor = app.page.dialogs[-1]
check(find_dropdown(editor, "题型") is not None, "建题框可以选择题型")

before_count = len(db.list_quiz_questions(teacher))
find_button(editor, "选择题干图片").on_click(None)
app._on_files_picked(
    FilePickEvent(
        [
            PickedFile(
                "stem-only.png",
                (db.UPLOAD_DIR / image_name).read_bytes(),
            )
        ]
    )
)
option_fields = [
    item
    for item in walk(editor)
    if isinstance(item, ft.TextField) and item.hint_text == "选项文字"
]
for field, text in zip(option_fields, ["甲", "乙", "丙", "丁"]):
    field.value = text
    field.on_change(FieldEvent(field))
answer_boxes = [
    item
    for item in walk(editor)
    if isinstance(item, ft.Checkbox) and item.label == "正确答案"
]
answer_boxes[0].value = True
answer_boxes[0].on_change(FieldEvent(answer_boxes[0]))
find_button(editor, "添加题目").on_click(None)
after_questions = db.list_quiz_questions(teacher)
check(
    len(after_questions) == before_count + 1
    and after_questions[0]["stem_image_file_id"] is not None
    and after_questions[0]["stem_text"] == "",
    "纯图片题干也能加入题库",
)

app._open_quiz_attempt_result(attempts[0])
result_dialog = app.page.dialogs[-1]
check(
    find_text(result_dialog, "答题学生")
    and find_text(result_dialog, "你的答案：B · 正确答案：B"),
    "老师能打开学生的逐题作答结果",
)
app._close()

app._open_quiz_publish_dialog(papers[0])
publish_dialog = app.page.dialogs[-1]
check(
    find_text(publish_dialog, "答题学生"),
    "发布框只列出当前老师可管理的学员",
)
app._close()

student_app = ClassHoursApp(StubPage(width=390, height=844))
student_app.user = db.get_user(student_account["id"])
student_app.tab = 0
student_app.render()
check(
    find_text(student_app.page.controls[0], "编程基础小测"),
    "学生首页显示答题任务",
)
ui_paper_id = db.create_quiz_paper(
    teacher,
    "界面重新作答",
    "",
    [single_id, multi_id, true_false_id],
)
db.publish_quiz_paper(teacher, ui_paper_id, [student_id])
ui_assignment = next(
    row
    for row in db.list_student_quiz_assignments(student_id)
    if row["title_snapshot"] == "界面重新作答"
)
student_app._start_student_quiz(ui_assignment["id"])
check(
    find_text(student_app.page.controls[0], "题干已经被老师更新"),
    "学生作答页显示当前任务的题目",
)
check(
    find_image(student_app.page.controls[0], image_name) is None,
    "老师替换图片后，新任务使用新题目内容",
)
check(
    any(isinstance(item, ft.RadioGroup) for item in walk(student_app.page.controls[0])),
    "单选题使用单选控件",
)
db.submit_quiz_attempt(
    student_app.quiz_attempt_id,
    student_id,
    {
        str(single_id): ["A"],
        str(multi_id): ["A", "C"],
        str(true_false_id): ["A"],
    },
)
student_app.render()
check(
    find_text(student_app.page.controls[0], "答题结果")
    and find_text(student_app.page.controls[0], "新解析"),
    "学生交卷后看到得分、逐题结果和当前解析",
)

student_app.quiz_attempt_id = attempt_id
student_app.render()
check(
    find_text(student_app.page.controls[0], "根据图片，结果是几？")
    and find_text(student_app.page.controls[0], "图中算式是 2 + 2。")
    and find_image(student_app.page.controls[0], image_name) is not None,
    "历史结果仍显示发布时的题干、图片和解析",
)

db.delete_quiz_question(teacher, single_id)
check(
    db.get_file(image_id) is not None
    and (db.UPLOAD_DIR / image_name).is_file(),
    "删除题目不会破坏已发布任务引用的历史图片",
)

print(f"全部通过：答题工具自检完成（学生初始密码 {student_password}）")
