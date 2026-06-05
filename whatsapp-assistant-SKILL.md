---
name: whatsapp-assistant
description: |
  Анализ чатов и документов в WhatsApp Web (web.whatsapp.com) через Chrome MCP.
  Читает текущий открытый чат, анализирует контекст переписки, предлагает ответы.
  Используй когда: "посмотри чат в WhatsApp", "предложи ответ в WhatsApp",
  "прочитай переписку", "помоги ответить в WA", "анализ документа в WhatsApp",
  "что пишут в чате", "whatsapp ответ", "WA чат".
---

# WhatsApp Web Assistant

## Среда

- **Доступ**: через `mcp__Claude_in_Chrome__*` инструменты
- **Цель**: web.whatsapp.com открыт в Chrome
- **Ограничения WhatsApp**: нет официального API для личных чатов;
  автоматическая отправка сообщений — нарушение ToS, только ЧТЕНИЕ и ПОДСКАЗКИ

## ОБЯЗАТЕЛЬНЫЙ ПОРЯДОК РАБОТЫ

### Шаг 1 — Подключиться к браузеру

```
mcp__Claude_in_Chrome__list_connected_browsers → выбрать нужный
mcp__Claude_in_Chrome__select_browser(browserId)
```

### Шаг 2 — Проверить, что открыт WhatsApp Web

```
mcp__Claude_in_Chrome__tabs_context_mcp → проверить URL содержит "web.whatsapp.com"
```

Если не открыт — попросить пользователя открыть https://web.whatsapp.com/ и авторизоваться.

### Шаг 3 — Прочитать список чатов (если нужно)

```javascript
// mcp__Claude_in_Chrome__javascript_tool
document.querySelectorAll('[data-testid="cell-frame-title"]')
  .forEach(el => console.log(el.innerText))
```

Или через get_page_text — получить весь текст страницы.

### Шаг 4 — Прочитать текущую переписку

```javascript
// mcp__Claude_in_Chrome__javascript_tool — извлечь сообщения из DOM
const msgs = [];
document.querySelectorAll('[data-testid="msg-container"]').forEach(el => {
  const out = el.querySelector('[data-testid="msg-meta"]');
  const text = el.querySelector('.selectable-text');
  const time = el.querySelector('[data-testid="msg-meta"] span');
  if (text) msgs.push({
    direction: out ? 'out' : 'in',
    text: text.innerText,
    time: time ? time.innerText : ''
  });
});
return JSON.stringify(msgs.slice(-30));
```

Если JS не работает (CORS/CSP) — использовать `get_page_text` для получения текста.

### Шаг 5 — Прочитать документ/медиа (если прислан файл)

```javascript
// Найти ссылки на документы в чате
document.querySelectorAll('[data-testid="document-thumb"]').forEach(el => {
  console.log(el.closest('[data-testid="msg-container"]').innerText);
});
```

Для PDF — пользователь должен скачать и передать путь вручную (WhatsApp не даёт прямой URL).

### Шаг 6 — Сформировать ответ

После анализа переписки:
1. Определить **контекст** (деловой/личный/групповой)
2. Определить **тон** собеседника
3. Предложить **2-3 варианта ответа** разной длины и тональности
4. Указать, какой вариант оптимален и почему

### Шаг 7 — Вставить ответ (ТОЛЬКО по явному запросу пользователя)

```
mcp__Claude_in_Chrome__find('[data-testid="conversation-compose-box-input"]')
mcp__Claude_in_Chrome__form_input(selector, текст)
```

**НЕ отправлять автоматически** — только заполнить поле ввода.
Пользователь нажимает Enter/кнопку отправки сам.

## Анализ документов из чата

Если в чате есть документы (PDF, DOCX, таблицы):
1. Попросить пользователя скачать файл
2. Указать путь к файлу
3. Использовать `Read` tool для анализа (PDF через Read с pages параметром)
4. Дать структурированное резюме + ответ на вопрос по документу

## Форматы подсказок ответа

### Деловой чат
```
ВАРИАНТ 1 (кратко): ...
ВАРИАНТ 2 (развёрнуто): ...
ВАРИАНТ 3 (нейтральный): ...
```

### Личный чат
```
ВАРИАНТ 1 (тепло): ...
ВАРИАНТ 2 (по делу): ...
```

### Групповой чат
```
КОНТЕКСТ: [о чём говорят]
ТВОЯ РЕПЛИКА: ...
```

## Важные ограничения

- **Не читать личные данные** без явного запроса пользователя
- **Не отправлять сообщения** автоматически — только предлагать текст
- WhatsApp может обнаружить автоматизацию и заблокировать аккаунт
- Для бизнес-автоматизации использовать **WhatsApp Business API** (официальный)

## Команды запуска скилла

- `/whatsapp-assistant` — анализ текущего открытого чата
- `/whatsapp-assistant ответ` — только предложить ответ
- `/whatsapp-assistant список` — показать список чатов
- `/whatsapp-assistant документ` — помочь разобрать присланный файл
