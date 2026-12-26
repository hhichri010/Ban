
import asyncio
import time
import sys
import os
try:
    from cfonts import render
except ImportError:
    def render(text, **kwargs):
        return str(text)

import core
import bot_core

from bot_core import (
    TcPOnLine, TcPChaT,
    build_ob56_online_auth, create_auth_token_chat,
    bot_uid, ToKen, region
)
import random

def get_random_color():
    colors = [
        "FF0000",
        "00FF00",
        "0000FF",
        "FFFF00",
        "FF00FF",
        "00FFFF",
        "FF66CC",
        "FFD700"
    ]
    return random.choice(colors)


async def MaiiiinE():
    global bot_uid, ToKen, region
    Uid = os.getenv("FF_UID", "").strip()
    Pw = os.getenv("FF_PW", "").strip()
    REGION_PREF = os.getenv("FF_REGION", "ME").strip().upper()

    print_banner()
    log("INFO", "جاري بدء تسجيل الدخول ...")
    log("INFO", f"السيرفر المستهدف: {REGION_PREF}")

    try:
        result = await core.do_login(Uid, Pw, REGION_PREF)
    except Exception as e:
        log("ERROR", f"خطأ في تسجيل الدخول: {e}")
        return

    if not result:
        log("ERROR", "فشل تسجيل الدخول.")
        await asyncio.sleep(10)
        return

    bot_core.bot_uid = result["bot_uid"]
    bot_core.ToKen = result["token"]
    bot_core.region = result["region"]

    key = result["key"]
    iv = result["iv"]
    timestamp = result["timestamp"]
    online_ip = result["online_ip"]
    online_port = result["online_port"]
    chat_ip = result["chat_ip"]
    chat_port = result["chat_port"]
    acc_name = result["account_name"]
    clan_id = result.get("clan_id")
    clan_data = result.get("clan_data")

    # FINAL PREMIUM STATUS DISPLAY
    os.system("clear")

    RESET = "\033[0m"
    CYAN = "\033[1;36m"
    GREEN = "\033[1;32m"
    PURPLE = "\033[1;35m"

    print(PURPLE + "╔" + "═" * 58 + "╗" + RESET)
    print(CYAN + r"""SHAKIB-YT""" + RESET)
    print(PURPLE + "╚" + "═" * 58 + "╝" + RESET)

    print_box("ACCOUNT INFORMATION", [
        f"UID          : {result['bot_uid']}",
        f"NAME         : {acc_name}",
        f"REGION       : {result['region']}",
        f"CLAN ID      : {clan_id or 'None'}",
        f"CHAT SERVER  : {chat_ip}:{chat_port}",
        f"GAME SERVER  : {online_ip}:{online_port}",
    ], GREEN)

    print_box("BOT STATUS", [
        "LOGIN SUCCESSFUL",
        "SERVER F*CKED",
        "TCP CONNECTION INITIALIZING",
    ], PURPLE)

    log("INFO", "جاري إنشاء توكن المصادقة ...")

    ChatAutH = create_auth_token_chat(
        int(result["bot_uid"]), result["token"],
        int(timestamp), key, iv
    )
    OnlineAutH, _ = build_ob56_online_auth(
        int(result["bot_uid"]), result["token"],
        int(timestamp), key, iv
    )

    log("OK", "تم إنشاء توكن المصادقة بنجاح.")

    log("WAIT", "جاري الاتصال بسيرفر الشات ...")
    ready_event = asyncio.Event()

    t1 = asyncio.create_task(
        TcPChaT(
            chat_ip, chat_port, ChatAutH, key, iv,
            ready_event, result["region"],
            clan_id=clan_id,
            clan_data=clan_data,
        )
    )

    await ready_event.wait()
    log("OK", "تم الاتصال بسيرفر الشات بنجاح.")

    await asyncio.sleep(1)

    log("WAIT", "جاري الاتصال بالسيرفر ...")

    t2 = asyncio.create_task(
        TcPOnLine(online_ip, online_port, key, iv, OnlineAutH)
    )

    print()
    print("═" * 70)
    print(render('TCP STARTING', colors=['green', 'white'], align='center'))
    print("═" * 70)
    print_line("Owner", "—͞SHAKIB-YT友")
    print_line("Region", result['region'])
    print_line("Bot UID", result['bot_uid'])
    print_line("Name", acc_name)
    print_line("Clan", str(clan_id) if clan_id else "None")
    print_line("Status", "\033[1;33m● TCP CONNECTED ✅— SERVER ACCEPTANCE CONFIRMED\033[0m")
    print("═" * 70)

    await asyncio.gather(t1, t2)
    
    
def log(level, message):
    icons = {
        "INFO":  ("\033[1;36m", "ℹ"),
        "OK":    ("\033[1;32m", "✔"),
        "WAIT":  ("\033[1;33m", "⏳"),
        "WARN":  ("\033[1;33m", "⚠"),
        "ERROR": ("\033[1;31m", "✘"),
        "BOT":   ("\033[1;35m", "★"),
    }

    color, icon = icons.get(
        level,
        ("\033[1;37m", "•")
    )

    reset = "\033[0m"
    timestamp = time.strftime("%H:%M:%S")

    print(
        f"\033[1;90m[{timestamp}]{reset} "
        f"{color}{icon} {level:<5}{reset} │ {message}"
    )
#________________________________________________________SHAKIB UI________________#


def log(level, message):
    icons = {
        "INFO": ("\033[1;36m", "ℹ"),
        "OK": ("\033[1;32m", "✔"),
        "WAIT": ("\033[1;33m", "⏳"),
        "WARN": ("\033[1;33m", "⚠"),
        "ERROR": ("\033[1;31m", "✘"),
        "BOT": ("\033[1;35m", "★"),
    }

    color, icon = icons.get(level, ("\033[1;37m", "•"))
    reset = "\033[0m"
    ts = time.strftime("%H:%M:%S")

    print(f"\033[1;90m[{ts}]{reset} {color}{icon} {level:<5}{reset} │ {message}")



def print_banner():
    color = get_random_color()

    print(f"\033[1;35m{'═' * 60}\033[0m")
    print(render("💎 SHAKIB-Tᴄᴩ 💎", colors=["red", "white"], align="center"))
    print(render("PREMIUM TCP BOT", colors=["red", "white"], align="center"))
    print(f"\033[1;35m{'═' * 60}\033[0m")
    print(render("★ EVO • TEAM • MATCH ★", colors=["cyan", "white"], align="center"))
    print(render("© SHAKIB BOT PREMIUM", colors=["yellow", "white"], align="center"))
    print(f"\033[1;35m{'═' * 60}\033[0m")

def print_box(title, lines, color="\033[1;35m"):
    width = 60
    reset = "\033[0m"

    print(f"\n{color}┌{'─' * width}┐{reset}")
    print(f"{color}│{reset} {title.center(width - 1)}{color}│{reset}")
    print(f"{color}├{'─' * width}┤{reset}")

    for line in lines:
        print(f"{color}│{reset} {line:<{width - 1}}{color}│{reset}")

    print(f"{color}└{'─' * width}┘{reset}")


def print_line(title, value, icon="➤"):
    print(
        f"  {icon} \033[1;36m{title:<14}\033[0m : "
        f"\033[1;33m{value}\033[0m"
    )



async def StarTinG():
    attempt = 0

    while True:
        attempt += 1

        try:
            log("BOT", f"بدء الجلسة #{attempt}")
            await asyncio.wait_for(MaiiiinE(), timeout=7 * 60 * 60)

        except asyncio.TimeoutError:
            log("WARN", "انتهت الجلسة. جاري إعادة التشغيل ...")
            await asyncio.sleep(3)

        except KeyboardInterrupt:
            log("WARN", "تم إيقاف البوت.")
            sys.exit(0)

        except Exception as e:
            log("ERROR", f"مشكلة: {e}")
            await asyncio.sleep(5)


if __name__ == '__main__':
    try:
        asyncio.run(StarTinG())
    except KeyboardInterrupt:
        print("\nتم إيقاف البوت.")