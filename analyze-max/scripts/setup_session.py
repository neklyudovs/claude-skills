#!/usr/bin/env python3
"""
Первоначальная авторизация в мессенджере Макс.
Запускать один раз — сохраняет сессию в ~/.config/max-analyze/

Сессия хранится в SQLite-файле session.db (не строка).
При повторных запусках fetch_messages.py авторизация не нужна.
"""
import os
import stat
import subprocess
import sys
from pathlib import Path

CONFIG_DIR = Path.home() / ".config" / "max-analyze"
VENV_DIR = CONFIG_DIR / "venv"
ENV_PATH = CONFIG_DIR / ".env"
SESSION_DB = CONFIG_DIR / "session.db"
VENV_PYTHON = VENV_DIR / "bin" / "python3"

# requests — не указана как зависимость в pymax, но нужна
PACKAGES = ["maxapi-python", "python-dotenv", "requests"]


def bootstrap_venv():
    """Создать venv и установить зависимости, если ещё не сделано."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)

    if not VENV_PYTHON.exists():
        print("Создаю виртуальное окружение...")
        subprocess.run([sys.executable, "-m", "venv", str(VENV_DIR)], check=True)
        print(f"✓ venv: {VENV_DIR}")

    # Проверяем, нужна ли установка
    pip = VENV_DIR / "bin" / "pip"
    result = subprocess.run(
        [str(pip), "show", "maxapi-python"],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        print("Устанавливаю зависимости...")
        subprocess.run(
            [str(pip), "install", "--quiet", "--upgrade"] + PACKAGES,
            check=True,
        )
        print(f"✓ Установлено: {', '.join(PACKAGES)}")
    else:
        # Убедимся что requests есть
        r2 = subprocess.run(
            [str(pip), "show", "requests"], capture_output=True, text=True
        )
        if r2.returncode != 0:
            subprocess.run(
                [str(pip), "install", "--quiet", "requests"],
                check=True,
            )


def re_exec_in_venv():
    """Перезапустить этот скрипт в venv, если сейчас системный Python."""
    if str(VENV_PYTHON) in sys.executable:
        return  # уже в venv
    if VENV_PYTHON.exists():
        os.execv(str(VENV_PYTHON), [str(VENV_PYTHON)] + sys.argv)
    else:
        print("ERROR: venv не создан")
        sys.exit(1)


def main():
    bootstrap_venv()
    re_exec_in_venv()

    # --- После этой точки: venv Python ---
    import asyncio

    try:
        from pymax import MaxClient
        from pymax.payloads import UserAgentPayload
    except ImportError as e:
        print(f"ERROR: не удалось импортировать pymax: {e}")
        sys.exit(1)

    def make_user_agent() -> "UserAgentPayload":
        # Сервер Макс принимает только deviceType из MaxClient.allowed_device_types
        # (на момент написания — {'WEB'}). По умолчанию payload выставляет 'DESKTOP'
        # и получает 1008 "deviceType forbidden" на handshake.
        return UserAgentPayload(
            deviceType="WEB",
            locale="ru",
            deviceLocale="ru",
            osVersion="macOS 14",
            deviceName="Chrome on macOS",
            headerUserAgent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            timezone="Asia/Vladivostok",
        )

    if SESSION_DB.exists():
        answer = input(
            f"Сессия уже существует ({SESSION_DB}).\n"
            "Перезаписать? (нужно только если токен устарел) [y/N]: "
        ).strip().lower()
        if answer != "y":
            print("Отменено. Текущая сессия активна.")
            return

    async def do_auth():
        print()
        print("=== Авторизация в мессенджере Макс (QR-логин) ===")
        print()
        print("Сервер Макс для десктоп-клиентов использует QR-код")
        print("(SMS-авторизация отключена сервером).")
        print()
        print("Что сейчас произойдёт:")
        print("  1. В терминале появится ASCII QR-код.")
        print("  2. Открой приложение Макс на телефоне.")
        print("  3. Настройки → Подключённые устройства → Добавить устройство.")
        print("  4. Наведи камеру на QR-код в терминале.")
        print("  5. Сессия сохранится автоматически.")
        print()
        phone = input("Введи номер телефона (+79001234567, для записи в .env): ").strip()

        user_agent = make_user_agent()
        client = MaxClient(
            phone=phone,
            session_name="session.db",
            work_dir=str(CONFIG_DIR),
            headers=user_agent,
            reconnect=False,  # без бесконечного reconnect-loop
        )

        # start() сам подключится, покажет QR, дождётся подтверждения,
        # сохранит токен в session.db, а потом уйдёт в _wait_forever().
        # Нам _wait_forever не нужен — останавливаем клиент сразу после
        # появления токена.
        start_task = asyncio.create_task(client.start())

        print("Ожидаю сканирование QR-кода с телефона...")
        print("(если QR не появился в течение 10 секунд — Ctrl+C)")
        print()

        # Ждём пока client._token не появится — это значит QR отсканирован
        while client._token is None:
            if start_task.done():
                # start() упал с ошибкой
                exc = start_task.exception()
                if exc:
                    raise exc
                break
            await asyncio.sleep(0.5)

        print()
        print("✓ QR подтверждён, токен получен. Останавливаю клиент...")

        # Мягкая остановка
        client._stop_event.set()
        try:
            await asyncio.wait_for(start_task, timeout=10)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            start_task.cancel()
        try:
            await client.close()
        except Exception:
            pass

        # Сохраняем только телефон — сессия в session.db
        with open(ENV_PATH, "w") as f:
            f.write(f"MAX_PHONE={phone}\n")
        os.chmod(ENV_PATH, stat.S_IRUSR | stat.S_IWUSR)

        print()
        print(f"✅ Сессия сохранена: {SESSION_DB}")
        print(f"✅ Конфиг: {ENV_PATH}")
        print()
        print("Теперь используй скилл: /analyze-max max.ru/chatname 200")

    asyncio.run(do_auth())


if __name__ == "__main__":
    main()
