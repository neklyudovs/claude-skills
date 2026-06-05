---
name: cookbook-cma-iterate-tests
description: Итеративная починка падающих тестов: read failure → patch → run → repeat. Auto-debug loop.
---

# Cma Iterate Tests

Источник: `claude-cookbooks/managed_agents/CMA_iterate_fix_failing_tests.ipynb`

## Когда использовать

Итеративная починка падающих тестов: read failure → patch → run → repeat. Auto-debug loop.

## Как использовать

1. Открой ноутбук в Jupyter или прочитай через Read:
   `~/claude-cookbooks/managed_agents/CMA_iterate_fix_failing_tests.ipynb`
2. Изучи паттерн в первых markdown-ячейках
3. Адаптируй код к текущей задаче пользователя
4. Если нужен референс по структуре кода — смотри code-ячейки последовательно

## Связанные скилы

- `cookbook-audit` — если нужно отревьюить чужой ноутбук
- `claude-api` — если адаптация требует работы с Anthropic SDK
- `mcp-builder` — если паттерн переносится в MCP-сервер
