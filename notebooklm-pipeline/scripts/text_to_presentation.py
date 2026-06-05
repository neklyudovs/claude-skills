#!/usr/bin/env python3
"""
Пайплайн: текст → структурирование → графики → изображения → PPTX презентация.

Использование:
  python text_to_presentation.py --input текст.txt --output презентация.pptx
  python text_to_presentation.py --text "ваш текст здесь" --output out.pptx

Переменные окружения:
  ANTHROPIC_API_KEY  — Claude для humanizer и улучшения промптов (приоритет)
  GEMINI_API_KEY     — для структурирования JSON (обязательно)
  HF_TOKEN           — для генерации изображений (бесплатно)
  OPENROUTER_API_KEY — резервный вариант генерации изображений
"""

import argparse
import base64
import io
import json
import os
import re
import sys
import urllib.request
import urllib.error
from pathlib import Path

# ─── Конфигурация ───────────────────────────────────────────────────────────
GEMINI_TEXT_API = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_MODEL = "claude-sonnet-4-5"
HF_API_URL = "https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell"
OPENROUTER_MODEL = "google/gemini-3.1-flash-image-preview"

# Цветовая схема презентации
THEME = {
    "bg": (15, 23, 42),          # тёмно-синий фон
    "accent": (99, 179, 237),    # голубой акцент
    "accent2": (236, 201, 75),   # золотой акцент
    "text": (241, 245, 249),     # белый текст
    "text_dim": (148, 163, 184), # приглушённый текст
    "card": (30, 41, 59),        # карточки
    "green": (74, 222, 128),     # зелёный
    "red": (248, 113, 113),      # красный
}

# ─── Claude API (humanizer + prompt enhancement) ─────────────────────────────

def call_claude(api_key: str, prompt: str, max_tokens: int = 4096,
                temperature: float = 0.7) -> str:
    """Вызов Claude через Anthropic API."""
    payload = json.dumps({
        "model": ANTHROPIC_MODEL,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": [{"role": "user", "content": prompt}]
    }).encode("utf-8")
    req = urllib.request.Request(
        ANTHROPIC_API_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01"
        },
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            d = json.loads(resp.read().decode("utf-8"))
            return d["content"][0]["text"]
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print(f"Ошибка Claude API {e.code}: {body[:300]}", file=sys.stderr)
        raise


# ─── Gemini API (структурирование JSON) ──────────────────────────────────────

def call_gemini(api_key: str, prompt: str, max_tokens: int = 8192) -> str | None:
    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": max_tokens}
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{GEMINI_TEXT_API}?key={api_key}",
        data=payload, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            d = json.loads(resp.read().decode("utf-8"))
            return d["candidates"][0]["content"]["parts"][0]["text"]
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        if e.code == 429:
            print(f"Gemini 429: превышен лимит запросов. {body[:200]}", file=sys.stderr)
            return None
        print(f"Ошибка Gemini {e.code}: {body[:300]}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"Gemini недоступен: {e}", file=sys.stderr)
        return None


def parse_json_from_response(raw: str) -> dict:
    cleaned = re.sub(r'```(?:json)?\s*', '', raw).strip().rstrip('`').strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r'\{[\s\S]*\}', cleaned)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
        # Попытка взять подстроку от первого { до последнего }
        first = cleaned.find('{')
        last = cleaned.rfind('}')
        if first != -1 and last != -1 and last > first:
            try:
                return json.loads(cleaned[first:last+1])
            except json.JSONDecodeError:
                pass
        # Возвращаем заглушку вместо краша
        print(f"Не удалось распарсить JSON, использую заглушку. Ответ: {cleaned[:300]}", file=sys.stderr)
        return {
            "title": "Презентация",
            "subtitle": "",
            "author": "",
            "summary": "",
            "conclusion": "",
            "slides": [
                {"type": "title", "title": "Презентация", "content": "", "key_points": [], "visual": "none"}
            ]
        }


# ─── Шаг 1: Claude редактирует и структурирует текст ────────────────────────
# Этот промпт выполняет сам Claude (вызывается из SKILL.md инструкции для Claude)
# Результат сохраняется в edited_text перед передачей в Gemini

EDIT_PROMPT_FOR_CLAUDE = """
ТЫ ВЫПОЛНЯЕШЬ РОЛЬ РЕДАКТОРА. Обработай текст пользователя перед созданием презентации:

1. ИСПРАВЬ ошибки: орфография, пунктуация, грамматика
2. УЛУЧШИ стиль: убери канцеляризмы, сделай живым и понятным
3. ВЫДЕЛИ смыслы: определи главную идею каждого абзаца
4. СТРУКТУРИРУЙ: расставь логические блоки
5. HUMANIZE: текст должен звучать как написанный живым человеком — с мыслями, акцентами, живыми формулировками

Верни исправленный текст с пометками [КЛЮЧЕВАЯ МЫСЛЬ: ...] перед каждым смысловым блоком.
"""

# ─── Промпт humanizer — делает текст живым ──────────────────────────────────

HUMANIZER_PROMPT = """Ты мастер живого русского языка. Перепиши тексты слайдов так, чтобы они звучали как написанные живым человеком — не роботом, не ChatGPT.

ПРАВИЛА HUMANIZER:
- Используй разговорные, но профессиональные формулировки
- Добавляй лёгкую интонацию, акценты ("именно здесь", "важно понимать", "на деле")
- Избегай казённых слов: "осуществляется", "является", "в рамках", "посредством"
- Предпочитай короткие предложения длинным
- Ключевые пункты — конкретные, с глаголами действия
- Сохраняй все факты и цифры из оригинала

Тебе передаётся JSON структуры презентации. Перепиши поля "content" и "key_points" каждого слайда.
Верни ТОЛЬКО валидный JSON той же структуры с изменёнными текстами (без markdown):

{structure_json}"""

# ─── Промпт Gemini для структурирования ─────────────────────────────────────

STRUCTURE_PROMPT = """Ты аналитик данных и дизайнер презентаций. Получи отредактированный текст и создай структуру для профессиональной презентации.

ЗАДАЧИ:
1. Структурируй в логичные слайды на основе смысловых блоков
2. Для каждого слайда определи: нужен ли график (chart) или иллюстрация (image)
3. Для слайдов с данными/цифрами — сформируй данные для графика
4. Для слайдов с иллюстрацией — напиши промпт на английском для генерации

ТЕКСТ (уже отредактированный):
{text}

Верни ТОЛЬКО валидный JSON (без markdown):
{{
  "title": "Заголовок презентации",
  "subtitle": "Подзаголовок или краткая аннотация",
  "author": "",
  "summary": "Краткое резюме всей презентации в 2-3 предложениях",
  "slides": [
    {{
      "type": "title",
      "title": "Заголовок слайда",
      "content": "Основной текст слайда (чёткий, ёмкий, живым языком)",
      "key_points": ["конкретный пункт 1", "конкретный пункт 2", "конкретный пункт 3"],
      "visual": "none|chart|image",
      "chart": {{
        "type": "bar|line|pie|horizontal_bar",
        "title": "Заголовок графика",
        "labels": ["метка1", "метка2", "метка3"],
        "values": [10, 20, 30],
        "unit": "%, млн руб, шт и т.д."
      }},
      "image_prompt": "English prompt for FLUX image generation, photorealistic style, detailed"
    }}
  ],
  "conclusion": "Главный вывод — живым языком, с акцентом на действие"
}}

ПРАВИЛА:
- Создай 6-10 слайдов (включая титульный и заключение)
- Первый слайд всегда type="title"
- Последний слайд всегда type="conclusion"
- visual="chart" только если есть данные/цифры/сравнения
- visual="image" для концептуальных, вводных, описательных слайдов
- visual="none" для текстовых слайдов
- chart заполняй только если visual="chart", иначе null
- image_prompt заполняй только если visual="image", иначе null
- key_points: 3-5 коротких живых пунктов с глаголами действия
- Весь текст на русском языке, image_prompt только на английском"""

# Тот же промпт для Claude (структурирование при недоступности Gemini)
STRUCTURE_PROMPT_CLAUDE = STRUCTURE_PROMPT


def humanize_structure(structure: dict, gemini_key: str,
                        anthropic_key: str = None) -> dict:
    """Прогоняет тексты слайдов через humanizer.
    Использует Claude (приоритет) или Gemini как запасной вариант."""
    slim = {
        "title": structure.get("title", ""),
        "subtitle": structure.get("subtitle", ""),
        "summary": structure.get("summary", ""),
        "conclusion": structure.get("conclusion", ""),
        "slides": [
            {
                "title": s.get("title", ""),
                "content": s.get("content", ""),
                "key_points": s.get("key_points", [])
            }
            for s in structure.get("slides", [])
        ]
    }

    prompt = HUMANIZER_PROMPT.format(
        structure_json=json.dumps(slim, ensure_ascii=False, indent=2)
    )
    print("Humanizer (Claude): делаю тексты живыми...", file=sys.stderr)

    raw = None
    if anthropic_key:
        try:
            raw = call_claude(anthropic_key, prompt, max_tokens=6000, temperature=0.7)
            print("  ✓ Humanizer: Claude Sonnet", file=sys.stderr)
        except Exception as e:
            print(f"  Claude недоступен ({e}), пробую Gemini...", file=sys.stderr)

    if raw is None:
        raw = call_gemini(gemini_key, prompt, max_tokens=6000)
        print("  ✓ Humanizer: Gemini (fallback)", file=sys.stderr)

    try:
        humanized = parse_json_from_response(raw)
    except Exception as e:
        print(f"Humanizer не смог распарсить JSON ({e}), используем оригинал", file=sys.stderr)
        return structure

    # Мёрджим humanized тексты обратно (сохраняем chart/image данные)
    orig_slides = structure.get("slides", [])
    hum_slides = humanized.get("slides", [])
    for i, orig in enumerate(orig_slides):
        if i < len(hum_slides):
            hum = hum_slides[i]
            if hum.get("content"):
                orig["content"] = hum["content"]
            if hum.get("key_points"):
                orig["key_points"] = hum["key_points"]
            if hum.get("title"):
                orig["title"] = hum["title"]

    structure["title"] = humanized.get("title", structure.get("title", ""))
    structure["subtitle"] = humanized.get("subtitle", structure.get("subtitle", ""))
    structure["summary"] = humanized.get("summary", structure.get("summary", ""))
    structure["conclusion"] = humanized.get("conclusion", structure.get("conclusion", ""))

    return structure


# ─── Генерация графиков ──────────────────────────────────────────────────────

def generate_chart(chart_data: dict, output_path: str) -> bool:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import matplotlib.patches as mpatches
    except ImportError:
        print("matplotlib не установлен", file=sys.stderr)
        return False

    chart_type = chart_data.get("type", "bar")
    labels = chart_data.get("labels", [])
    values = chart_data.get("values", [])
    title = chart_data.get("title", "")
    unit = chart_data.get("unit", "")

    if not labels or not values:
        return False

    # Тёмная тема графика
    bg = tuple(c/255 for c in THEME["bg"])
    accent = tuple(c/255 for c in THEME["accent"])
    accent2 = tuple(c/255 for c in THEME["accent2"])
    text_color = tuple(c/255 for c in THEME["text"])
    dim_color = tuple(c/255 for c in THEME["text_dim"])

    colors_list = [
        tuple(c/255 for c in THEME["accent"]),
        tuple(c/255 for c in THEME["accent2"]),
        tuple(c/255 for c in THEME["green"]),
        tuple(c/255 for c in THEME["red"]),
        (167/255, 139/255, 250/255),
        (251/255, 146/255, 60/255),
    ]

    fig, ax = plt.subplots(figsize=(10, 5.5))
    fig.patch.set_facecolor(bg)
    ax.set_facecolor(tuple(c/255 for c in THEME["card"]))

    if chart_type == "pie":
        wedges, texts, autotexts = ax.pie(
            values, labels=labels,
            colors=colors_list[:len(values)],
            autopct="%1.1f%%", startangle=90,
            textprops={"color": text_color, "fontsize": 11},
            wedgeprops={"edgecolor": bg, "linewidth": 2}
        )
        for at in autotexts:
            at.set_color(bg)
            at.set_fontweight("bold")

    elif chart_type == "line":
        x = range(len(labels))
        ax.plot(x, values, color=accent, linewidth=2.5, marker="o",
                markersize=8, markerfacecolor=accent2, markeredgecolor=bg, markeredgewidth=2)
        ax.fill_between(x, values, alpha=0.15, color=accent)
        ax.set_xticks(x)
        ax.set_xticklabels(labels, color=dim_color, fontsize=10)
        ax.tick_params(colors=dim_color)
        ax.spines["bottom"].set_color(dim_color)
        ax.spines["left"].set_color(dim_color)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.yaxis.label.set_color(dim_color)
        ax.grid(axis="y", color=dim_color, alpha=0.2, linestyle="--")
        for i, (xi, yi) in enumerate(zip(x, values)):
            ax.annotate(f"{yi}{unit}", (xi, yi), textcoords="offset points",
                       xytext=(0, 10), ha="center", color=text_color, fontsize=10)

    elif chart_type == "horizontal_bar":
        bars = ax.barh(labels, values, color=colors_list[:len(values)],
                       height=0.55, edgecolor=bg, linewidth=1.5)
        ax.tick_params(colors=dim_color, labelsize=10)
        ax.spines["bottom"].set_color(dim_color)
        ax.spines["left"].set_color(dim_color)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="x", color=dim_color, alpha=0.2, linestyle="--")
        for bar in bars:
            w = bar.get_width()
            ax.text(w + max(values)*0.01, bar.get_y() + bar.get_height()/2,
                   f"{w}{unit}", va="center", color=text_color, fontsize=10)

    else:  # bar
        x = range(len(labels))
        bars = ax.bar(x, values, color=colors_list[:len(values)],
                      width=0.6, edgecolor=bg, linewidth=1.5)
        ax.set_xticks(x)
        ax.set_xticklabels(labels, color=dim_color, fontsize=10)
        ax.tick_params(colors=dim_color)
        ax.spines["bottom"].set_color(dim_color)
        ax.spines["left"].set_color(dim_color)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="y", color=dim_color, alpha=0.2, linestyle="--")
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width()/2, h + max(values)*0.01,
                   f"{h}{unit}", ha="center", va="bottom", color=text_color, fontsize=10)

    ax.set_title(title, color=text_color, fontsize=13, fontweight="bold", pad=15)
    plt.tight_layout(pad=1.5)
    plt.savefig(output_path, dpi=150, bbox_inches="tight",
                facecolor=bg, edgecolor="none")
    plt.close()
    return True


# ─── Генерация изображений ───────────────────────────────────────────────────

def generate_image_hf(prompt: str, hf_token: str) -> bytes | None:
    payload = json.dumps({"inputs": prompt}).encode("utf-8")
    req = urllib.request.Request(
        HF_API_URL, data=payload,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {hf_token}"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = resp.read()
        if data[:4] in (b'\x89PNG', b'\xff\xd8\xff\xe0', b'\xff\xd8\xff\xe1', b'\xff\xd8\xff\xdb'):
            return data
        try:
            err = json.loads(data.decode())
            print(f"HF ошибка: {err}", file=sys.stderr)
        except Exception:
            pass
        return None
    except Exception as e:
        print(f"HF недоступен: {e}", file=sys.stderr)
        return None


def generate_image_openrouter(prompt: str, key: str) -> bytes | None:
    payload = json.dumps({
        "model": OPENROUTER_MODEL,
        "messages": [{"role": "user", "content": prompt}]
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions", data=payload,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {key}",
                 "HTTP-Referer": "https://claude.ai"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            d = json.loads(resp.read().decode())
        message = d.get("choices", [{}])[0].get("message", {})
        for img in message.get("images", []):
            url = img.get("image_url", {}).get("url", "") if isinstance(img, dict) else ""
            if url.startswith("data:image"):
                return base64.b64decode(url.split(",", 1)[1])
        content = message.get("content", "")
        if isinstance(content, str) and content.startswith("data:image"):
            return base64.b64decode(content.split(",", 1)[1])
    except Exception as e:
        print(f"OpenRouter ошибка: {e}", file=sys.stderr)
    return None


def generate_slide_image(prompt: str, output_path: str, hf_token: str = None,
                          or_key: str = None, gemini_key: str = None,
                          anthropic_key: str = None) -> bool:
    # Улучшаем промпт через Claude (приоритет) или Gemini
    enhance_text = (
        "Improve this image generation prompt for FLUX model. "
        "Add lighting, composition, atmosphere, style details. "
        "Reply ONLY with the improved prompt in English (max 100 words):\n" + prompt
    )
    if anthropic_key:
        try:
            prompt = call_claude(anthropic_key, enhance_text, max_tokens=200, temperature=0.7).strip()
        except Exception:
            pass
    elif gemini_key:
        try:
            prompt = call_gemini(gemini_key, enhance_text, max_tokens=300).strip()
        except Exception:
            pass

    img_bytes = None
    if hf_token:
        print(f"  Генерирую изображение (HuggingFace, бесплатно)...", file=sys.stderr)
        img_bytes = generate_image_hf(prompt, hf_token)

    if img_bytes is None and or_key:
        print(f"  Генерирую изображение (OpenRouter)...", file=sys.stderr)
        img_bytes = generate_image_openrouter(prompt, or_key)

    if img_bytes:
        with open(output_path, "wb") as f:
            f.write(img_bytes)
        return True
    return False


# ─── Создание PPTX ──────────────────────────────────────────────────────────

def rgb(r, g, b):
    from pptx.util import Pt
    from pptx.dml.color import RGBColor
    return RGBColor(r, g, b)


def add_text_run(para, text, bold=False, size=18, color=None):
    from pptx.util import Pt
    from pptx.dml.color import RGBColor
    run = para.add_run()
    run.text = text
    run.font.bold = bold
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = RGBColor(*color)
    return run


def set_shape_bg(shape, color_tuple):
    from pptx.dml.color import RGBColor
    from pptx.util import Pt
    fill = shape.fill
    fill.solid()
    fill.fore_color.rgb = RGBColor(*color_tuple)


def build_pptx(structure: dict, output_path: str, assets_dir: str,
               gemini_key: str = None, hf_token: str = None, or_key: str = None,
               anthropic_key: str = None):
    from pptx import Presentation
    from pptx.util import Inches, Pt, Emu
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN

    prs = Presentation()
    prs.slide_width = Inches(13.33)
    prs.slide_height = Inches(7.5)
    W = prs.slide_width
    H = prs.slide_height

    slides_data = structure.get("slides", [])
    total = len(slides_data)

    for idx, slide_data in enumerate(slides_data):
        print(f"Слайд {idx+1}/{total}: {slide_data.get('title', '')}", file=sys.stderr)

        blank_layout = prs.slide_layouts[6]  # Blank
        slide = prs.slides.add_slide(blank_layout)

        # ── Фон ──────────────────────────────────────────────────────────────
        bg_shape = slide.shapes.add_shape(1, 0, 0, W, H)  # rectangle
        set_shape_bg(bg_shape, THEME["bg"])
        bg_shape.line.fill.background()

        slide_type = slide_data.get("type", "content")
        visual = slide_data.get("visual", "none")
        title_text = slide_data.get("title", "") or ""
        _raw_content = slide_data.get("content", "")
        if isinstance(_raw_content, list):
            key_points_from_content = _raw_content
            content_text = ""
        else:
            key_points_from_content = []
            content_text = _raw_content if isinstance(_raw_content, str) else ""
        key_points = slide_data.get("key_points", []) or key_points_from_content
        if isinstance(key_points, str):
            key_points = [key_points]
        elif not isinstance(key_points, list):
            key_points = []
        # Убедимся, что все элементы key_points — строки
        key_points = [str(kp) for kp in key_points if kp is not None]
        # Валидация img_prompt
        img_prompt_raw = slide_data.get("image_prompt", "") or slide_data.get("img_prompt", "")
        if not isinstance(img_prompt_raw, str):
            img_prompt_raw = ""
        slide_data["image_prompt"] = img_prompt_raw
        # Валидация chart_data
        _chart = slide_data.get("chart")
        if _chart is not None:
            if not isinstance(_chart, dict):
                slide_data["chart"] = None
            else:
                if not isinstance(_chart.get("labels"), list):
                    _chart["labels"] = []
                if not isinstance(_chart.get("values"), list):
                    _chart["values"] = []

        # ── Верхняя акцентная полоса ──────────────────────────────────────────
        stripe = slide.shapes.add_shape(1, 0, 0, W, Inches(0.08))
        set_shape_bg(stripe, THEME["accent"])
        stripe.line.fill.background()

        # ── Номер слайда (кроме титульного) ──────────────────────────────────
        if slide_type != "title" and total > 1:
            num_box = slide.shapes.add_textbox(W - Inches(1.2), H - Inches(0.45), Inches(1.1), Inches(0.35))
            tf = num_box.text_frame
            tf.text = f"{idx+1} / {total}"
            for run in tf.paragraphs[0].runs:
                run.font.size = Pt(10)
                run.font.color.rgb = RGBColor(*THEME["text_dim"])
            tf.paragraphs[0].alignment = PP_ALIGN.RIGHT

        # ════════════════════════════════════════════════════════════════════
        if slide_type == "title":
            # ── Титульный слайд ───────────────────────────────────────────

            # Декоративный прямоугольник слева
            deco = slide.shapes.add_shape(1, 0, Inches(1.5), Inches(0.12), Inches(4.5))
            set_shape_bg(deco, THEME["accent2"])
            deco.line.fill.background()

            # Заголовок
            title_box = slide.shapes.add_textbox(Inches(0.6), Inches(1.8), Inches(8), Inches(2.5))
            tf = title_box.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            add_text_run(p, structure.get("title", title_text), bold=True,
                        size=40, color=THEME["text"])

            # Подзаголовок
            sub = structure.get("subtitle", "")
            if sub:
                sub_box = slide.shapes.add_textbox(Inches(0.6), Inches(4.0), Inches(8), Inches(1.2))
                tf2 = sub_box.text_frame
                tf2.word_wrap = True
                p2 = tf2.paragraphs[0]
                add_text_run(p2, sub, size=20, color=THEME["text_dim"])

            # Автор
            author = structure.get("author", "")
            if author:
                auth_box = slide.shapes.add_textbox(Inches(0.6), Inches(5.5), Inches(8), Inches(0.5))
                tf3 = auth_box.text_frame
                p3 = tf3.paragraphs[0]
                add_text_run(p3, author, size=14, color=THEME["accent"])

        # ════════════════════════════════════════════════════════════════════
        elif slide_type == "conclusion":
            # ── Слайд заключения ─────────────────────────────────────────

            # Акцентная карточка
            card = slide.shapes.add_shape(1, Inches(0.5), Inches(0.9), W - Inches(1), Inches(1.2))
            set_shape_bg(card, THEME["card"])
            card.line.fill.background()

            title_box = slide.shapes.add_textbox(Inches(0.8), Inches(1.0), W - Inches(1.6), Inches(1.0))
            tf = title_box.text_frame
            p = tf.paragraphs[0]
            add_text_run(p, title_text, bold=True, size=28, color=THEME["accent"])

            # Вывод
            conclusion = structure.get("conclusion", content_text)
            conc_box = slide.shapes.add_textbox(Inches(0.8), Inches(2.3), W - Inches(1.6), Inches(1.5))
            tf2 = conc_box.text_frame
            tf2.word_wrap = True
            p2 = tf2.paragraphs[0]
            add_text_run(p2, conclusion, size=18, color=THEME["text"])

            # Ключевые пункты
            if key_points:
                kp_box = slide.shapes.add_textbox(Inches(0.8), Inches(4.0), W - Inches(1.6), Inches(3.0))
                tf3 = kp_box.text_frame
                tf3.word_wrap = True
                for i, kp in enumerate(key_points):
                    p3 = tf3.paragraphs[0] if i == 0 else tf3.add_paragraph()
                    add_text_run(p3, f"✓  {kp}", size=16, color=THEME["green"])
                    p3.space_after = Pt(6)

        # ════════════════════════════════════════════════════════════════════
        else:
            # ── Обычный слайд контента ────────────────────────────────────

            # Разбиваем на колонки если есть визуал
            has_visual = visual in ("chart", "image")
            content_w = W * 0.54 if has_visual else W - Inches(1.0)
            visual_x = W * 0.54 + Inches(0.2)
            visual_w = W * 0.42

            # Заголовок слайда
            title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.2), content_w, Inches(1.0))
            tf = title_box.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            add_text_run(p, title_text, bold=True, size=24, color=THEME["accent"])

            # Разделитель под заголовком
            line = slide.shapes.add_shape(1, Inches(0.5), Inches(1.15), content_w - Inches(0.3), Inches(0.03))
            set_shape_bg(line, THEME["accent"])
            line.line.fill.background()

            # Основной текст
            if content_text:
                content_box = slide.shapes.add_textbox(Inches(0.5), Inches(1.3), content_w - Inches(0.3), Inches(1.8))
                tf2 = content_box.text_frame
                tf2.word_wrap = True
                p2 = tf2.paragraphs[0]
                add_text_run(p2, content_text, size=15, color=THEME["text"])

            # Ключевые пункты
            if key_points:
                kp_y = Inches(3.1) if content_text else Inches(1.4)
                kp_box = slide.shapes.add_textbox(Inches(0.5), kp_y, content_w - Inches(0.3), Inches(3.8))
                tf3 = kp_box.text_frame
                tf3.word_wrap = True
                for i, kp in enumerate(key_points):
                    p3 = tf3.paragraphs[0] if i == 0 else tf3.add_paragraph()
                    # Акцент на первом слове
                    run_bullet = p3.add_run()
                    run_bullet.text = "▸  "
                    run_bullet.font.size = Pt(15)
                    run_bullet.font.color.rgb = RGBColor(*THEME["accent2"])
                    run_text = p3.add_run()
                    run_text.text = kp
                    run_text.font.size = Pt(15)
                    run_text.font.color.rgb = RGBColor(*THEME["text"])
                    p3.space_after = Pt(8)

            # ── Визуальный элемент (график или изображение) ───────────────
            if has_visual:
                visual_y = Inches(0.4)
                visual_h = H - Inches(0.9)

                if visual == "chart":
                    chart_data = slide_data.get("chart")
                    if chart_data:
                        chart_path = os.path.join(assets_dir, f"chart_{idx}.png")
                        ok = generate_chart(chart_data, chart_path)
                        if ok:
                            slide.shapes.add_picture(
                                chart_path, visual_x, visual_y, visual_w, visual_h
                            )

                elif visual == "image":
                    img_prompt = slide_data.get("image_prompt", "")
                    if img_prompt:
                        img_path = os.path.join(assets_dir, f"slide_img_{idx}.png")
                        ok = generate_slide_image(img_prompt, img_path, hf_token, or_key, gemini_key, anthropic_key)
                        if ok:
                            # Скругляем изображение через PIL
                            try:
                                from PIL import Image, ImageDraw
                                img = Image.open(img_path).convert("RGBA")
                                # Обрезаем до нужного соотношения
                                target_w = int(visual_w.inches * 150)
                                target_h = int(visual_h.inches * 150)
                                img = img.resize((target_w, target_h), Image.LANCZOS)
                                # Скруглённые углы
                                mask = Image.new("L", (target_w, target_h), 0)
                                draw = ImageDraw.Draw(mask)
                                draw.rounded_rectangle([(0, 0), (target_w, target_h)], radius=20, fill=255)
                                img.putalpha(mask)
                                img.save(img_path, "PNG")
                            except Exception:
                                pass
                            slide.shapes.add_picture(
                                img_path, visual_x, visual_y, visual_w, visual_h
                            )

    # Сохраняем
    prs.save(output_path)
    print(f"Презентация сохранена: {output_path}", file=sys.stderr)


# ─── Главная функция ─────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Текст → Структура → Графики → Изображения → PPTX")
    parser.add_argument("--input", "-i", help="Файл с текстом")
    parser.add_argument("--text", "-t", help="Текст напрямую")
    parser.add_argument("--output", "-o", required=True, help="Путь для PPTX")
    parser.add_argument("--no-images", action="store_true", help="Не генерировать изображения")
    parser.add_argument("--skip-humanize", action="store_true", help="Пропустить humanizer (если текст уже обработан Claude)")
    parser.add_argument("--assets-dir", default="/tmp/pptx_assets", help="Директория для временных файлов")
    parser.add_argument("--structure-file", help="Использовать готовый JSON структуры (пропустить анализ)")
    args = parser.parse_args()

    gemini_key = os.environ.get("GEMINI_API_KEY")
    hf_token = os.environ.get("HF_TOKEN")
    or_key = os.environ.get("OPENROUTER_API_KEY")
    anthropic_key = os.environ.get("ANTHROPIC_API_KEY")

    if not gemini_key and not anthropic_key:
        print("Ошибка: нужен GEMINI_API_KEY или ANTHROPIC_API_KEY для структурирования", file=sys.stderr)
        sys.exit(1)

    # Читаем текст
    if args.structure_file:
        with open(args.structure_file, "r", encoding="utf-8") as f:
            structure = json.load(f)
        print("Используем готовую структуру из файла", file=sys.stderr)
    else:
        if args.input:
            if not os.path.exists(args.input):
                print(f"Ошибка: файл не найден: {args.input}", file=sys.stderr)
                sys.exit(1)
            with open(args.input, "r", encoding="utf-8") as f:
                text = f.read()
        elif args.text:
            text = args.text
        else:
            # Читаем из stdin
            print("Введите текст (Ctrl+D для завершения):", file=sys.stderr)
            text = sys.stdin.read()

        if not text.strip():
            print("Ошибка: текст пустой", file=sys.stderr)
            sys.exit(1)

        # Анализируем: сначала Gemini, при 429/ошибке — Claude
        raw = None
        if gemini_key:
            print(f"Анализирую текст через Gemini 2.5 Flash ({len(text)} символов)...", file=sys.stderr)
            prompt = STRUCTURE_PROMPT.format(text=text[:15000])
            raw = call_gemini(gemini_key, prompt)
            if raw is not None:
                print("  Структурирование: Gemini", file=sys.stderr)
            else:
                print("  Gemini недоступен (429 или ошибка), переключаюсь на Claude...", file=sys.stderr)

        if raw is None:
            if not anthropic_key:
                print("Ошибка: нет доступных API для структурирования (Gemini недоступен, ANTHROPIC_API_KEY не задан)", file=sys.stderr)
                sys.exit(1)
            print(f"Анализирую текст через Claude ({len(text)} символов)...", file=sys.stderr)
            prompt_claude = STRUCTURE_PROMPT_CLAUDE.format(text=text[:15000])
            raw = call_claude(anthropic_key, prompt_claude, max_tokens=8192, temperature=0.3)
            print("  Структурирование: Claude (fallback)", file=sys.stderr)

        structure = parse_json_from_response(raw)

        # Humanizer через Claude (если не пропускаем)
        if not args.skip_humanize:
            structure = humanize_structure(structure, gemini_key, anthropic_key)

        # Сохраняем структуру для отладки
        struct_path = args.output.replace(".pptx", "_structure.json")
        with open(struct_path, "w", encoding="utf-8") as f:
            json.dump(structure, f, ensure_ascii=False, indent=2)
        print(f"Структура сохранена: {struct_path}", file=sys.stderr)

    # Создаём директорию для ассетов
    os.makedirs(args.assets_dir, exist_ok=True)

    # Если --no-images, убираем все visual=image
    if args.no_images:
        for slide in structure.get("slides", []):
            if slide.get("visual") == "image":
                slide["visual"] = "none"

    # Создаём директорию для output если нужно
    _output_dir = os.path.dirname(args.output)
    if _output_dir:
        os.makedirs(_output_dir, exist_ok=True)

    # Строим PPTX
    print(f"\nСоздаю презентацию: {structure.get('title', 'Презентация')}", file=sys.stderr)
    print(f"Слайдов: {len(structure.get('slides', []))}", file=sys.stderr)

    build_pptx(
        structure, args.output, args.assets_dir,
        gemini_key=gemini_key,
        hf_token=None if args.no_images else hf_token,
        or_key=None if args.no_images else or_key,
        anthropic_key=None if args.no_images else anthropic_key
    )

    slides = structure.get("slides", [])
    charts_count = sum(1 for s in slides if s.get("visual") == "chart")
    images_count = sum(1 for s in slides if s.get("visual") == "image")

    print(json.dumps({
        "status": "ok",
        "output": args.output,
        "title": structure.get("title"),
        "slides": len(slides),
        "charts": charts_count,
        "images": images_count
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
