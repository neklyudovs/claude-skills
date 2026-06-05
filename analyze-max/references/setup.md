# Настройка analyze-max

## Что нужно

- Python 3.9+
- Аккаунт в мессенджере Макс (max.ru / VK)
- Быть участником чатов, которые хочешь анализировать

## 1. Установка зависимостей

```bash
pip3 install pymax python-dotenv
```

> `pymax` — неофициальная библиотека userbot для Макс. Работает через внутренний API,
> аналогично тому, как Telethon работает с Telegram.
> Использование может нарушать ToS мессенджера — применяй только для своих чатов.

## 2. Первоначальная авторизация (QR-логин)

Сервер Макс для desktop-клиентов использует **только QR-авторизацию** —
SMS-коды отключены сервером (`phone-auth-enabled: False`).

```bash
python3 ~/.claude/skills/analyze-max/scripts/setup_session.py
```

Скрипт:
1. Попросит номер телефона (записывается в `.env` для идентификации).
2. Выведет ASCII QR-код прямо в терминал.
3. Открой Макс на телефоне → **Настройки → Подключённые устройства → Добавить**
   → наведи камеру на QR.
4. Сессия (токен) сохранится автоматически в SQLite-базу `session.db`.

### Где хранится сессия

```
~/.config/max-analyze/
├── .env            # только MAX_PHONE (права 0600)
├── session.db      # SQLite с токеном устройства
└── venv/           # Python venv с pymax
```

### Важно про VPN

Если у тебя включён VPN с выходом не в РФ (Red Shield и т.п.) — сервер Макс
может заблокировать handshake (`location` != RU).
В этом проекте уже добавлен CIDR `155.212.192.0/20` (LLC VK / oneme.ru)
в `~/Desktop/код/ru-cidrs.txt` — трафик к Макс идёт напрямую через домашний
шлюз. Проверить: `route -n get 155.212.204.70` должен показать
`interface: en0`, а не `utun*`.

## 3. Проверка

```bash
python3 ~/.claude/skills/analyze-max/scripts/fetch_messages.py max.ru/username 5
```

Должны появиться 5 сообщений в `./raw_data/max_export.json`.

## 4. Использование скилла

```
/analyze-max max.ru/chatname 200
/analyze-max max.ru/chatname 300 work
/analyze-max max.ru/chatname 100 questions
```

### Форматы ссылок

| Формат | Пример |
|--------|--------|
| Полная ссылка | `https://max.ru/username` |
| Короткая | `max.ru/username` |
| Только имя | `username` |
| Инвайт-ссылка | `https://max.ru/join/AbCdEf` |

## 5. Возможные проблемы

**`Auth error` / `Session expired`**
→ Запусти `setup_session.py` заново

**`Cannot access chat`**
→ Ты не участник этого чата, или ссылка неверна

**`RateLimit`**
→ Подожди 30–60 секунд и повтори

**`pip install pymax` не работает**
→ Попробуй: `pip3 install git+https://github.com/KayumovRu/maxgram.git`
→ Или: `pip3 install maxapi-python`
→ В fetch_messages.py замени импорт `from pymax import Client` на соответствующий

## 6. Безопасность

- `.env` с сессией = полный доступ к аккаунту. Никому не передавай.
- Не коммить `~/.config/max-analyze/.env` в git
- Добавь в `.gitignore`: `raw_data/` и `*.env`
