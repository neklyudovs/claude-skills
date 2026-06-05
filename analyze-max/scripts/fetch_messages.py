#!/usr/bin/env python3
"""
Получить сообщения из чата мессенджера Макс → raw_data/max_export.json

Использование:
  python3 fetch_messages.py <chat_link> [count]

Примеры:
  python3 fetch_messages.py username 200
  python3 fetch_messages.py max.ru/username 100
  python3 fetch_messages.py https://max.ru/join/AbCdEf 300
"""
import os
import sys
from pathlib import Path

CONFIG_DIR = Path.home() / ".config" / "max-analyze"
VENV_PYTHON = CONFIG_DIR / "venv" / "bin" / "python3"
ENV_PATH = CONFIG_DIR / ".env"
SESSION_DB = CONFIG_DIR / "session.db"


def re_exec_in_venv():
    if str(VENV_PYTHON) in sys.executable:
        return
    if not VENV_PYTHON.exists():
        print("ERROR: venv не найден. Запусти:")
        print("  python3 ~/.claude/skills/analyze-max/scripts/setup_session.py")
        sys.exit(1)
    os.execv(str(VENV_PYTHON), [str(VENV_PYTHON)] + sys.argv)


re_exec_in_venv()

# --- Дальше: venv Python ---
import asyncio
import json
from datetime import datetime

try:
    from pymax import MaxClient
    from pymax.payloads import UserAgentPayload
    from dotenv import load_dotenv
except ImportError as e:
    print(f"ERROR: {e}")
    print("Запусти: python3 ~/.claude/skills/analyze-max/scripts/setup_session.py")
    sys.exit(1)


def make_user_agent() -> UserAgentPayload:
    # Сервер Макс разрешает только deviceType='WEB' (см. MaxClient.allowed_device_types).
    # Дефолтный payload ставит 'DESKTOP' и получает 1008 "deviceType forbidden".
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

OUTPUT_DIR = Path.cwd() / "raw_data"
OUTPUT_FILE = OUTPUT_DIR / "max_export.json"

QUESTION_PATTERNS = [
    "?", "как ", "когда ", "кто ", "что ", "где ", "зачем ",
    "почему ", "сколько ", "есть ли", "можно ли", "нужно ли",
    "когда будет", "решили ли", "договорились",
    "what ", "when ", "who ", "where ", "why ", "how ",
]


def has_question(text: str) -> bool:
    t = (text or "").lower()
    return any(p in t for p in QUESTION_PATTERNS)


def load_phone() -> str:
    if ENV_PATH.exists():
        load_dotenv(ENV_PATH)
    phone = os.getenv("MAX_PHONE", "")
    if not phone:
        print(f"ERROR: MAX_PHONE не найден в {ENV_PATH}")
        print("Запусти: python3 ~/.claude/skills/analyze-max/scripts/setup_session.py")
        sys.exit(1)
    return phone


def normalize_link(link: str) -> str:
    """Извлечь идентификатор из ссылки на чат."""
    link = link.strip().rstrip("/")
    for prefix in (
        "https://web.max.ru/", "http://web.max.ru/", "web.max.ru/",
        "https://max.ru/", "http://max.ru/", "max.ru/",
    ):
        if link.startswith(prefix):
            return link[len(prefix):].split("?")[0]
    return link


def unix_to_iso(ts: int | None) -> str:
    if ts is None:
        return ""
    try:
        return datetime.fromtimestamp(ts / 1000 if ts > 1e10 else ts).isoformat()
    except Exception:
        return str(ts)


async def resolve_chat(client: MaxClient, identifier: str):
    """Найти чат по ссылке/имени/ID. Возвращает (chat_id, title, type)."""
    # Прямой числовой chat_id (возможно с минусом): -69351274749953 / 12345
    stripped = identifier.lstrip("-")
    if stripped.isdigit():
        try:
            chat_id = int(identifier)
        except ValueError:
            chat_id = None
        if chat_id is not None:
            # Пробуем получить метаданные чата, но с жёстким таймаутом:
            # на некоторых чатах get_chat() висит и не возвращает управление,
            # из-за чего срабатывает внешний cleanup и ws закрывается до fetch_history.
            title = identifier
            chat_type = "chat"
            if hasattr(client, "get_chat"):
                try:
                    info = await asyncio.wait_for(client.get_chat(chat_id), timeout=5)
                    if info is not None:
                        title = getattr(info, "title", None) or title
                        chat_type = getattr(info, "type", None) or chat_type
                except (asyncio.TimeoutError, Exception):
                    pass
            return chat_id, title, chat_type

    # Инвайт-ссылка группы (join/...)
    if identifier.startswith("join/"):
        chat = await client.resolve_group_by_link(identifier.split("/", 1)[1])
        if chat:
            return chat.id_, chat.title or identifier, "group"

    # Канал по имени
    channel = await client.resolve_channel_by_name(identifier)
    if channel:
        return channel.id_, channel.title or identifier, "channel"

    # Группа по имени/ссылке
    chat = await client.resolve_group_by_link(identifier)
    if chat:
        return chat.id_, chat.title or identifier, "group"

    return None, None, None


async def get_sender_name(client: MaxClient, user_id: int, cache: dict) -> dict:
    if user_id in cache:
        return cache[user_id]
    try:
        user = await asyncio.wait_for(client.get_user(user_id), timeout=5)

        # Перебираем возможные источники имени (pymax возвращает разные поля
        # в зависимости от того, есть ли у нас контакт с пользователем).
        name = ""
        if user.names:
            first_name_obj = user.names[0]
            first = getattr(first_name_obj, "first", "") or ""
            last = getattr(first_name_obj, "last", "") or ""
            name = f"{first} {last}".strip()
            # Некоторые pymax-версии кладут полное имя в поле .name объекта Name
            if not name:
                name = getattr(first_name_obj, "name", "") or ""

        # Fallback-поля на самом объекте user
        for attr in ("account_name", "display_name", "first_name", "name", "nick"):
            if name:
                break
            val = getattr(user, attr, None)
            if val:
                name = str(val).strip()

        username = getattr(user, "link", "") or getattr(user, "username", "") or ""

        info = {
            "id": str(user_id),
            "name": name or (f"@{username}" if username else str(user_id)),
            "username": username,
        }
    except Exception:
        info = {"id": str(user_id), "name": str(user_id), "username": ""}
    cache[user_id] = info
    return info


async def fetch_chat(chat_identifier: str, count: int):
    if not SESSION_DB.exists():
        print(f"ERROR: Сессия не найдена: {SESSION_DB}")
        print("Запусти: python3 ~/.claude/skills/analyze-max/scripts/setup_session.py")
        sys.exit(1)

    phone = load_phone()

    print(f"Подключаюсь к Макс... (чат: {chat_identifier})")
    client = MaxClient(
        phone=phone,
        session_name="session.db",
        work_dir=str(CONFIG_DIR),
        headers=make_user_agent(),  # сервер Макс требует deviceType='WEB'
        reconnect=False,   # не зависать в бесконечном reconnect-loop
    )

    # client.start() блокирует в _wait_forever() — запускаем в фоне и
    # ждём пока sync завершится (тогда можно делать API-запросы).
    start_task = asyncio.create_task(client.start())

    # Ждём готовности клиента: is_connected=True И есть фоновые задачи
    # (ping/scheduled) — это значит _post_login_tasks отработал.
    for _ in range(60):  # до 30 секунд
        if start_task.done():
            exc = start_task.exception()
            if exc:
                raise exc
            break
        if client.is_connected and client._token and client._background_tasks:
            break
        await asyncio.sleep(0.5)
    else:
        print("ERROR: клиент не готов за 30 секунд")
        client._stop_event.set()
        await client.close()
        sys.exit(1)

    chat_id, title, chat_type = await resolve_chat(client, chat_identifier)

    if chat_id is None:
        print(f"ERROR: Чат '{chat_identifier}' не найден.")
        print("Проверь ссылку и убедись, что ты участник чата.")
        await client.close()
        sys.exit(1)

    print(f"Чат найден: «{title}» (id={chat_id}, тип={chat_type})")
    print(f"Загружаю последние {count} сообщений...")

    try:
        raw_msgs = await client.fetch_history(chat_id=chat_id, backward=count)
    except Exception as e:
        print(f"ERROR: Не удалось получить историю: {e}")
        await client.close()
        sys.exit(1)

    # Получаем имена участников (кэшируем)
    sender_cache = {}
    messages = []
    for msg in (raw_msgs or []):
        text = msg.text or ""
        if not text.strip():
            continue  # пропускаем медиа без подписи

        sender_info = {}
        if msg.sender:
            sender_info = await get_sender_name(client, msg.sender, sender_cache)

        reply_to = None
        if msg.link and msg.link.message:
            reply_to = msg.link.message.id

        messages.append({
            "id": msg.id,
            "date": unix_to_iso(msg.time),
            "text": text,
            "sender": sender_info,
            "reply_to_id": reply_to,
            "has_question": has_question(text),
        })

    # Мягко останавливаем клиент (прерывает _wait_forever)
    client._stop_event.set()
    try:
        await asyncio.wait_for(start_task, timeout=5)
    except (asyncio.TimeoutError, asyncio.CancelledError):
        start_task.cancel()
    try:
        await client.close()
    except Exception:
        pass

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    result = {
        "chat": {
            "id": str(chat_id),
            "title": title,
            "type": chat_type,
            "link": chat_identifier,
            "fetched_at": datetime.now().isoformat(),
        },
        "messages": messages,
        "total": len(messages),
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"✅ Сохранено {len(messages)} сообщений → {OUTPUT_FILE}")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    link = normalize_link(sys.argv[1])
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    asyncio.run(fetch_chat(link, count))


if __name__ == "__main__":
    main()
