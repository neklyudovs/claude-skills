---
name: youtube-video-downloader
description: |
  Скачивание видео с YouTube, TikTok, Instagram, VK, RuTube и 1000+
  других сайтов через yt-dlp. Умеет скачивать плейлисты, выбирать
  качество (4K, 1080p, 720p, аудио mp3), резать фрагменты по таймкодам,
  извлекать только аудио, обходить возрастные/региональные ограничения
  через cookies браузера. Сохраняет в папку по умолчанию ~/Downloads/
  или куда укажет пользователь.
  ОБЯЗАТЕЛЬНО используй этот скилл всегда, когда пользователь просит
  "скачай видео", "загрузи это видео", "сохрани ютуб", "вытащи аудио",
  "скачать плейлист", или присылает ссылку на youtube.com, youtu.be,
  tiktok.com, vk.com/video, rutube.ru, instagram.com/reel, bilibili.com,
  dzen.ru/video и говорит что-то вроде "сохрани", "скачай", "нужно это
  видео себе".
  Триггеры: "скачай видео", "сохрани ролик", "выкачай", "скачай аудио",
  "загрузи плейлист", "вытащи mp3 из видео", "обрежь фрагмент видео".
---

# YouTube Video Downloader

Обёртка над `yt-dlp` для скачивания видео/аудио с YouTube и других платформ.

## Предварительная проверка

```bash
which yt-dlp && yt-dlp --version
```

Если yt-dlp нет — установить через Homebrew:
```bash
brew install yt-dlp
```

## Поддерживаемые платформы

YouTube (включая Shorts, плейлисты, каналы), TikTok, Instagram (Reels, IGTV),
VK Видео, RuTube, Bilibili, Яндекс.Дзен Видео, Vimeo, Twitch, Twitter/X,
1000+ других — полный список: `yt-dlp --list-extractors`.

## Когда запускать

- Пользователь прислал ссылку и просит скачать
- Нужно извлечь аудио из видео (mp3, m4a)
- Нужен фрагмент видео по таймкодам
- Плейлист или канал целиком

## Стандартные сценарии

### 1. Скачать видео в лучшем качестве (по умолчанию)

```bash
yt-dlp -o "~/Downloads/%(title)s.%(ext)s" \
       --cookies-from-browser chrome \
       "<URL>"
```

По умолчанию yt-dlp берёт лучшее качество с аудио.

### 2. Скачать в конкретном качестве

```bash
# 1080p max
yt-dlp -f "bv*[height<=1080]+ba/b[height<=1080]" \
       -o "~/Downloads/%(title)s.%(ext)s" \
       --cookies-from-browser chrome \
       "<URL>"

# 4K
yt-dlp -f "bv*[height<=2160]+ba/b[height<=2160]" \
       --cookies-from-browser chrome \
       "<URL>"

# 720p для экономии места
yt-dlp -f "bv*[height<=720]+ba/b[height<=720]" \
       --cookies-from-browser chrome \
       "<URL>"
```

### 3. Только аудио (mp3 / m4a)

```bash
# MP3 320kbps
yt-dlp -x --audio-format mp3 --audio-quality 0 \
       -o "~/Downloads/%(title)s.%(ext)s" \
       --cookies-from-browser chrome \
       "<URL>"

# M4A (быстрее, без перекодирования если возможно)
yt-dlp -x --audio-format m4a \
       -o "~/Downloads/%(title)s.%(ext)s" \
       --cookies-from-browser chrome \
       "<URL>"
```

### 4. Фрагмент по таймкодам

```bash
# С 00:02:30 до 00:05:00
yt-dlp --download-sections "*00:02:30-00:05:00" \
       -o "~/Downloads/%(title)s_clip.%(ext)s" \
       --cookies-from-browser chrome \
       "<URL>"
```

### 5. Плейлист

```bash
# Весь плейлист, нумерация файлов
yt-dlp -o "~/Downloads/%(playlist_title)s/%(playlist_index)03d - %(title)s.%(ext)s" \
       --cookies-from-browser chrome \
       "<PLAYLIST_URL>"

# Только первые N видео
yt-dlp --playlist-end 10 \
       -o "~/Downloads/%(playlist_title)s/%(playlist_index)03d - %(title)s.%(ext)s" \
       "<PLAYLIST_URL>"
```

### 6. С субтитрами

```bash
yt-dlp --write-subs --write-auto-subs \
       --sub-langs "ru,en" \
       --embed-subs \
       -o "~/Downloads/%(title)s.%(ext)s" \
       --cookies-from-browser chrome \
       "<URL>"
```

### 7. Информация без скачивания

```bash
# Доступные форматы
yt-dlp -F "<URL>"

# JSON с метаданными
yt-dlp --dump-json "<URL>" | jq '.'

# Длительность + размер
yt-dlp --print "%(title)s | %(duration_string)s | %(filesize_approx)s" "<URL>"
```

## Обход ограничений

### Авторизация через Chrome

Почти всегда нужна, иначе YouTube ругается "Sign in to confirm you're not a bot":

```bash
--cookies-from-browser chrome
```

Альтернативы: `safari`, `firefox`, `edge`, `brave`.

### Возрастные ограничения

Решается теми же cookies авторизованного пользователя.

### Геоблок

```bash
# Proxy через SOCKS
yt-dlp --proxy socks5://127.0.0.1:1080 "<URL>"
```

Либо использовать тот же VPN, что и в системе (у пользователя настроен Red
Shield split-tunneling — см. memory).

## Имена файлов: чистые и безопасные

По умолчанию yt-dlp может создавать файлы с emoji и длинными названиями.
Для безопасности:

```bash
--restrict-filenames        # только ASCII
--trim-filenames 150         # обрезать до 150 символов
--replace-in-metadata title "[^\w\s-]" ""  # убрать спецсимволы
```

## Параллельные скачивания (быстро)

```bash
yt-dlp -N 8 "<URL>"    # 8 фрагментов параллельно
```

## Интеграция с другими скилами

После скачивания часто нужно:
- **youtube-transcript / anthropic-skills:youtube-transcript** — извлечь текст
- **video-editor / video-editing** — обрезать, смонтировать
- **anthropic-skills:transcript-analyzer** — проанализировать содержание
- **markitdown** — конвертировать в текст с таймкодами

## Обновление yt-dlp

yt-dlp сам часто ломается когда YouTube меняет API. Если видишь ошибку:

```bash
brew upgrade yt-dlp
# или
pip install -U yt-dlp
```

## Типичные ошибки и решения

| Ошибка | Решение |
|---|---|
| `Sign in to confirm you're not a bot` | `--cookies-from-browser chrome` |
| `Video unavailable` | Гео-блок → VPN / proxy |
| `HTTP Error 403` | Обновить yt-dlp |
| `requested format not available` | Убрать `-f`, взять default |
| `No videos found in playlist` | Плейлист приватный, нужны cookies |
| `Unable to extract uploader id` | Обновить yt-dlp |

## Типовой workflow

1. Получил URL
2. Уточни если нужно: качество, только аудио/видео, куда сохранять
3. Собери команду с нужными флагами
4. Запусти через Bash с `--cookies-from-browser chrome` по умолчанию
5. Сообщи путь к файлу и размер
6. Если пользователь уточнил — перекодируй / обрежь

## Примеры запросов и ответов

**"Скачай это видео"** → 1080p с cookies Chrome в `~/Downloads/`
**"Только аудио"** → mp3 320kbps
**"Нужен фрагмент с 2:30 по 5:00"** → --download-sections
**"Скачай весь плейлист"** → с нумерацией в подпапку
**"В 4K"** → -f с height<=2160
