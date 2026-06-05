#!/usr/bin/env python3
"""
Анализ исследовательского материала через Gemini API.
Возвращает структурированный JSON с инсайтами для презентации и инфографики.

Использование:
  python gemini_analyze.py --topic "тема" --content "текст исследования" --output analysis.json
  python gemini_analyze.py --topic "тема" --content-file research.md --output analysis.json
"""

import argparse
import json
import os
import sys
import urllib.request
import urllib.error

# gemini-2.5-flash — бесплатный тариф
# gemini-2.5-pro   — платный тариф (Gemini 3 Pro)
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")


def call_gemini(api_key: str, prompt: str) -> str:
    model_url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 8192,
        }
    }).encode("utf-8")

    url = f"{model_url}?key={api_key}"
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            return result["candidates"][0]["content"]["parts"][0]["text"]
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        print(f"Ошибка Gemini API {e.code}: {body}", file=sys.stderr)
        sys.exit(1)


ANALYSIS_PROMPT = """Ты эксперт-аналитик. Проанализируй исследовательский материал по теме "{topic}" и верни ТОЛЬКО валидный JSON (без markdown, без пояснений).

Материал для анализа:
{content}

Верни JSON строго в этом формате:
{{
  "topic": "название темы",
  "summary": "краткое резюме в 2-3 предложениях",
  "key_facts": [
    "факт 1 с конкретными данными",
    "факт 2 с конкретными данными",
    "факт 3 с конкретными данными",
    "факт 4 с конкретными данными",
    "факт 5 с конкретными данными"
  ],
  "main_insights": [
    "главный инсайт 1",
    "главный инсайт 2",
    "главный инсайт 3"
  ],
  "trends": [
    "тренд 1",
    "тренд 2",
    "тренд 3"
  ],
  "recommendations": [
    "рекомендация 1",
    "рекомендация 2",
    "рекомендация 3"
  ],
  "presentation_slides": [
    {{
      "title": "название слайда",
      "content": "основное содержание слайда (2-3 предложения)",
      "key_points": ["пункт 1", "пункт 2", "пункт 3"]
    }}
  ],
  "infographic_prompt": "детальное описание инфографики: тип (statistical/timeline/process/comparison/list), ключевые данные для визуализации, что должно быть выделено крупно, цветовая схема",
  "infographic_type": "statistical|timeline|process|comparison|list|hierarchical",
  "infographic_style": "corporate|technology|marketing|education|healthcare|nature"
}}

Создай 6-8 слайдов для презентации, охватывающих: введение, контекст, ключевые данные, тренды, инсайты, выводы, рекомендации."""


def main():
    parser = argparse.ArgumentParser(description="Анализ через Gemini API")
    parser.add_argument("--topic", required=True, help="Тема исследования")
    parser.add_argument("--content", help="Текст для анализа")
    parser.add_argument("--content-file", help="Файл с текстом для анализа")
    parser.add_argument("--output", required=True, help="Путь для сохранения JSON результата")
    parser.add_argument("--api-key", help="Gemini API ключ (или переменная GEMINI_API_KEY)")
    args = parser.parse_args()

    api_key = args.api_key or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("Ошибка: укажите API ключ через --api-key или GEMINI_API_KEY", file=sys.stderr)
        sys.exit(1)

    if args.content_file:
        with open(args.content_file, "r", encoding="utf-8") as f:
            content = f.read()
    elif args.content:
        content = args.content
    else:
        print("Ошибка: укажите --content или --content-file", file=sys.stderr)
        sys.exit(1)

    print(f"Анализирую тему '{args.topic}' через Gemini...", file=sys.stderr)
    prompt = ANALYSIS_PROMPT.format(topic=args.topic, content=content[:12000])
    raw = call_gemini(api_key, prompt)

    # Gemini Pro может обернуть JSON в ```json ... ``` — чистим
    import re
    # Убираем markdown-блоки кода
    cleaned = re.sub(r'```(?:json)?\s*', '', raw).strip().rstrip('`').strip()
    try:
        analysis = json.loads(cleaned)
    except json.JSONDecodeError:
        # Ищем первый { ... } блок
        match = re.search(r'\{[\s\S]*\}', cleaned)
        if match:
            try:
                analysis = json.loads(match.group())
            except json.JSONDecodeError as e:
                print(f"Ошибка парсинга JSON: {e}", file=sys.stderr)
                print(f"Ответ (первые 500 символов):\n{cleaned[:500]}", file=sys.stderr)
                sys.exit(1)
        else:
            print(f"Ошибка: JSON не найден в ответе Gemini", file=sys.stderr)
            print(f"Ответ: {cleaned[:500]}", file=sys.stderr)
            sys.exit(1)

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(analysis, f, ensure_ascii=False, indent=2)

    print(f"Анализ сохранён в {args.output}", file=sys.stderr)
    print(json.dumps({"status": "ok", "output": args.output, "topic": analysis.get("topic", args.topic)}))


if __name__ == "__main__":
    main()
