#!/usr/bin/env python3
"""
Генерация изображений: Gemini улучшает промпт → FLUX.1-schnell (бесплатно, HuggingFace).

Использование:
  python generate_image.py "красный яблоко на столе"
  python generate_image.py "закат над горами" --output sunset.png
  python generate_image.py "prompt" --no-enhance  # без улучшения промпта
  python generate_image.py "prompt" --backend openrouter  # через OpenRouter (платно)

Переменные окружения:
  HF_TOKEN           - Hugging Face токен (бесплатно: huggingface.co/settings/tokens)
  GEMINI_API_KEY     - для улучшения промпта
  OPENROUTER_API_KEY - запасной вариант генерации
"""

import argparse
import base64
import io
import json
import os
import sys
import urllib.request
import urllib.error

GEMINI_TEXT_API = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"

HF_MODEL = "black-forest-labs/FLUX.1-schnell"
HF_API_URL = f"https://router.huggingface.co/hf-inference/models/{HF_MODEL}"

OPENROUTER_MODEL = os.environ.get("IMAGE_MODEL", "google/gemini-3.1-flash-image-preview")


def enhance_prompt(prompt: str, gemini_key: str) -> str:
    """Улучшает промпт через Gemini 2.5 Flash."""
    system = """You are an expert at writing image generation prompts.
Improve the user's prompt for FLUX image generation:
- Add style, lighting, composition details
- Use specific visual descriptions
- Keep the user's core idea
- Reply ONLY with the improved prompt, no explanations
- Prompt must be in English"""

    payload = json.dumps({
        "contents": [
            {"role": "user", "parts": [{"text": f"{system}\n\nUser prompt: {prompt}"}]}
        ],
        "generationConfig": {"temperature": 0.7, "maxOutputTokens": 500}
    }).encode("utf-8")

    url = f"{GEMINI_TEXT_API}?key={gemini_key}"
    req = urllib.request.Request(url, data=payload,
                                  headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            d = json.loads(resp.read().decode("utf-8"))
            enhanced = d["candidates"][0]["content"]["parts"][0]["text"].strip()
            print(f"Улучшенный промпт: {enhanced[:120]}...", file=sys.stderr)
            return enhanced
    except Exception as e:
        print(f"Не удалось улучшить промпт ({e}), используем оригинал", file=sys.stderr)
        return prompt


def generate_via_huggingface(prompt: str, hf_token: str) -> bytes:
    """Генерирует изображение через HuggingFace Inference API (FLUX.1-schnell, бесплатно)."""
    payload = json.dumps({"inputs": prompt}).encode("utf-8")
    req = urllib.request.Request(
        HF_API_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {hf_token}"
        },
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
    # HF возвращает сырые байты PNG/JPEG
    if data[:4] in (b'\x89PNG', b'\xff\xd8\xff\xe0', b'\xff\xd8\xff\xe1', b'\xff\xd8\xff\xdb'):
        return data
    # Проверяем не JSON ли с ошибкой
    try:
        err = json.loads(data.decode("utf-8"))
        raise RuntimeError(f"HuggingFace вернул ошибку: {err}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return data


def generate_via_openrouter(prompt: str, openrouter_key: str, input_image: str = None) -> bytes:
    """Генерирует изображение через OpenRouter (Nano Banana 2, платно)."""
    messages = []
    if input_image:
        with open(input_image, "rb") as f:
            img_data = base64.b64encode(f.read()).decode("utf-8")
        ext = input_image.rsplit(".", 1)[-1].lower()
        mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
                "gif": "image/gif", "webp": "image/webp"}.get(ext, "image/png")
        messages.append({"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{img_data}"}},
            {"type": "text", "text": prompt}
        ]})
    else:
        messages.append({"role": "user", "content": prompt})

    payload = json.dumps({"model": OPENROUTER_MODEL, "messages": messages}).encode("utf-8")
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {openrouter_key}",
                 "HTTP-Referer": "https://claude.ai"},
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        d = json.loads(resp.read().decode("utf-8"))

    message = d.get("choices", [{}])[0].get("message", {})
    for img in message.get("images", []):
        url = img.get("image_url", {}).get("url", "") if isinstance(img, dict) else ""
        if url.startswith("data:image"):
            return base64.b64decode(url.split(",", 1)[1])
    content = message.get("content", "")
    if isinstance(content, str) and content.startswith("data:image"):
        return base64.b64decode(content.split(",", 1)[1])

    raise RuntimeError(f"Не удалось извлечь изображение: {str(d)[:300]}")


def add_cyrillic_text(img_bytes: bytes, text: str, position: str = "center",
                       font_size: int = 0, color: str = "white", shadow: bool = True) -> bytes:
    """Накладывает кириллический текст на изображение через Pillow."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("Pillow не установлен. Установите: pip install Pillow", file=sys.stderr)
        return img_bytes

    img = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
    W, H = img.size

    # Авторазмер шрифта
    if font_size == 0:
        font_size = max(40, H // 8)

    draw = ImageDraw.Draw(img)

    # Пробуем системные шрифты с поддержкой кириллицы
    font = None
    cyrillic_fonts = [
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Geneva.ttf",
        "/Library/Fonts/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for fp in cyrillic_fonts:
        if os.path.exists(fp):
            try:
                font = ImageFont.truetype(fp, font_size)
                break
            except Exception:
                continue

    if font is None:
        font = ImageFont.load_default()

    # Перенос длинного текста
    words = text.split()
    lines = []
    current = ""
    for word in words:
        test = (current + " " + word).strip()
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] > W * 0.85 and current:
            lines.append(current)
            current = word
        else:
            current = test
    if current:
        lines.append(current)

    # Вычисляем размеры блока текста
    line_height = font_size + 10
    total_h = line_height * len(lines)

    # Позиция
    if position == "top":
        start_y = H // 10
    elif position == "bottom":
        start_y = H - total_h - H // 10
    else:  # center
        start_y = (H - total_h) // 2

    # Цвет текста
    color_map = {"white": (255, 255, 255, 255), "black": (0, 0, 0, 255),
                 "yellow": (255, 220, 0, 255), "red": (220, 50, 50, 255),
                 "gold": (255, 200, 0, 255)}
    text_color = color_map.get(color.lower(), (255, 255, 255, 255))

    for i, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=font)
        tw = bbox[2] - bbox[0]
        x = (W - tw) // 2
        y = start_y + i * line_height

        # Тень/обводка
        if shadow:
            for dx, dy in [(-2, -2), (2, -2), (-2, 2), (2, 2), (0, 3), (3, 0)]:
                draw.text((x + dx, y + dy), line, font=font, fill=(0, 0, 0, 180))

        draw.text((x, y), line, font=font, fill=text_color)

    # Сохраняем обратно в PNG
    out = io.BytesIO()
    img.convert("RGB").save(out, format="PNG")
    return out.getvalue()


def main():
    parser = argparse.ArgumentParser(description="Генерация изображений: Gemini промпт → FLUX (бесплатно)")
    parser.add_argument("prompt", help="Описание изображения")
    parser.add_argument("--input", "-i", help="Входное изображение (только OpenRouter)")
    parser.add_argument("--output", "-o", default="generated_image.png", help="Путь для сохранения")
    parser.add_argument("--no-enhance", action="store_true", help="Не улучшать промпт через Gemini")
    parser.add_argument("--backend", choices=["huggingface", "openrouter", "auto"],
                        default="auto", help="Бэкенд (auto = HuggingFace если есть токен)")
    parser.add_argument("--text", "-t", help="Кириллический текст для наложения на изображение (для HuggingFace)")
    parser.add_argument("--text-pos", choices=["top", "center", "bottom"], default="center",
                        help="Позиция текста (default: center)")
    parser.add_argument("--text-size", type=int, default=0, help="Размер шрифта (0 = авто)")
    parser.add_argument("--text-color", default="white", help="Цвет текста: white, black, yellow, gold, red")
    args = parser.parse_args()

    hf_token = os.environ.get("HF_TOKEN")
    openrouter_key = os.environ.get("OPENROUTER_API_KEY")
    gemini_key = os.environ.get("GEMINI_API_KEY")

    backend = args.backend
    if backend == "auto":
        if hf_token:
            backend = "huggingface"
        elif openrouter_key:
            backend = "openrouter"
        else:
            print("Ошибка: нужен HF_TOKEN или OPENROUTER_API_KEY", file=sys.stderr)
            sys.exit(1)

    prompt = args.prompt

    # Улучшаем промпт через Gemini
    if not args.no_enhance and gemini_key:
        print("Улучшаю промпт через Gemini 2.5 Flash...", file=sys.stderr)
        prompt = enhance_prompt(prompt, gemini_key)
    else:
        print(f"Промпт: {prompt}", file=sys.stderr)

    # Генерируем изображение
    img_bytes = None
    if backend == "huggingface":
        print(f"Генерирую через HuggingFace FLUX.1-schnell (бесплатно)...", file=sys.stderr)
        try:
            img_bytes = generate_via_huggingface(prompt, hf_token)
        except Exception as e:
            if openrouter_key:
                print(f"HuggingFace недоступен ({e}), пробую OpenRouter...", file=sys.stderr)
                img_bytes = generate_via_openrouter(prompt, openrouter_key, args.input)
            else:
                print(f"Ошибка: {e}", file=sys.stderr)
                sys.exit(1)
    else:
        print(f"Генерирую через OpenRouter ({OPENROUTER_MODEL})...", file=sys.stderr)
        try:
            img_bytes = generate_via_openrouter(prompt, openrouter_key, args.input)
        except Exception as e:
            print(f"Ошибка: {e}", file=sys.stderr)
            sys.exit(1)

    # Накладываем кириллический текст если задан (для HuggingFace FLUX)
    if args.text and backend == "huggingface":
        print(f"Накладываю текст: {args.text}", file=sys.stderr)
        img_bytes = add_cyrillic_text(img_bytes, args.text, args.text_pos,
                                      args.text_size, args.text_color)

    with open(args.output, "wb") as f:
        f.write(img_bytes)

    used = "FLUX.1-schnell (HuggingFace, бесплатно)" if backend == "huggingface" else OPENROUTER_MODEL
    print(f"Изображение сохранено: {args.output} ({len(img_bytes)//1024}KB)", file=sys.stderr)
    print(json.dumps({"status": "ok", "output": args.output, "backend": used}))


if __name__ == "__main__":
    main()
