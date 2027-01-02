"""课时记录平台 —— 启动文件。

用法：在店里那台电脑上运行 python main.py。
电脑会自动打开浏览器；手机连上同一个 WiFi，用终端里显示的地址打开就行。
"""

from __future__ import annotations

import os
import socket
import threading
import time
import webbrowser

import flet as ft
import uvicorn
from fastapi import Request
from fastapi.responses import FileResponse, Response
from starlette.routing import Route

import db
from app_ui import ClassHoursApp

PORT = int(os.environ.get("CLASS_HOURS_PORT", "8550"))


def lan_ips() -> list[str]:
    """列出本机可能能用的局域网地址，手机上挑打得开的那个。"""
    ips: list[str] = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            ips.append(s.getsockname()[0])
        finally:
            s.close()
    except OSError:
        pass
    try:  # 服务器上常常不止一张网卡，多列几个省得猜
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return ips or ["127.0.0.1"]


def main(page: ft.Page) -> None:
    db.init_db()
    ClassHoursApp(page).render()


async def download_chat_attachment(request: Request) -> Response:
    """把聊天附件以原文件名下载；随机文件名只出现在已登录后的消息里。"""
    stored_name = str(request.path_params.get("stored_name") or "")
    attachment = db.get_chat_attachment(stored_name)
    if attachment is None:
        return Response("文件不存在或已撤回", status_code=404, media_type="text/plain")
    path = db.CHAT_DIR / stored_name
    if not path.is_file():
        return Response("文件不存在或已撤回", status_code=404, media_type="text/plain")
    return FileResponse(
        path,
        filename=attachment["filename"],
        media_type="application/octet-stream",
    )


def build_web_app():
    """给 Flet 网页加上聊天附件的下载路由。"""
    asgi_app = ft.run(
        main,
        view=ft.AppView.WEB_BROWSER,
        assets_dir=str(db.UPLOAD_DIR),
        export_asgi_app=True,
    )
    asgi_app.router.routes.insert(
        0,
        Route(
            "/chat-download/{stored_name}",
            download_chat_attachment,
            methods=["GET"],
        ),
    )
    return asgi_app


def open_when_ready() -> None:
    """等服务器起来，用能打开的 127.0.0.1 打开浏览器。

    服务器本身绑在 0.0.0.0（这样手机连同一个 WiFi 也能访问），
    但 0.0.0.0 不是能浏览的地址 —— 所以这里自己开 127.0.0.1 那个。
    """
    if os.environ.get("CLASS_HOURS_NO_BROWSER") == "1":
        return
    url = f"http://127.0.0.1:{PORT}"
    for _ in range(40):
        try:
            with socket.create_connection(("127.0.0.1", PORT), timeout=0.25):
                break
        except OSError:
            time.sleep(0.15)
    try:
        webbrowser.open(url)
    except Exception:
        pass  # 服务器上没有浏览器也没关系，照样能用手机/别的电脑打开


def chat_cleanup_worker() -> None:
    """后台准点清空教室聊天；即使没人打开聊天页也会执行。"""
    while True:
        time.sleep(10)
        try:
            db.run_scheduled_chat_cleanup()
        except Exception as error:
            print(f"定时清理教室聊天失败：{error}", flush=True)


if __name__ == "__main__":
    db.init_db()
    print("课时记录已经启动。")
    print(f"  这台电脑上打开：http://127.0.0.1:{PORT}")
    for ip in lan_ips():
        print(f"  手机上打开：    http://{ip}:{PORT}")
    print("（手机要和这台电脑连同一个 WiFi；关掉这个窗口就停止了）")
    print("（要装在 Ubuntu Server 上常驻，见 docs/UbuntuServer-deploy.md）")
    # 不让 Flet 去开 0.0.0.0（那个地址打不开），浏览器由 open_when_ready 来开
    os.environ["FLET_FORCE_WEB_SERVER"] = "1"
    threading.Thread(target=open_when_ready, daemon=True).start()
    db.run_scheduled_chat_cleanup()  # 首次启动只记录当前整点基线
    threading.Thread(target=chat_cleanup_worker, daemon=True).start()
    uvicorn.run(
        build_web_app(),
        host="0.0.0.0",
        port=PORT,
        ws="websockets-sansio",
    )
