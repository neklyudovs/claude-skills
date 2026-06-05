---
name: iphone-video-stabilize-grade
description: >
  Стабилизация, цветокоррекция и slow-mo вертикального iPhone-видео через Gyroflow + DaVinci Resolve.
  Используй когда пользователь даёт iPhone .MOV/.mp4 и просит: стабилизировать ("дрожит рука",
  "колеблется камера", "убрать тряску"), сделать цветокоррекцию ("цвет", "грейд", "колорист",
  "сделай красиво"), замедлить ("slow-mo", "замедли"), исправить ориентацию или формат
  ("вертикальное", "9:16"). Содержит проверенные решения багов Gyroflow (вертикаль, APAC audio)
  и DaVinci MCP (что работает/нет).
---

# iPhone video: стабилизация + цветокоррекция + slow-mo

Pipeline для обработки вертикального iPhone-видео. Все решения проверены (см. память
`reference_gyroflow_iphone_pipeline`).

## Инструменты
- **Gyroflow** CLI: `/Applications/Gyroflow.app/Contents/MacOS/gyroflow` (v1.6.3) — стабилизация по IMU
- **DaVinci Resolve Studio 21** через MCP `mcp__davinci-resolve__*` — грейд, optical стаб, рендер
- **ffmpeg** — slow-mo, обрезка, диагностика (fallback где DaVinci MCP не справляется)
- Python (numpy+PIL) — диагностика движения

## Порядок работы

### 0. Анализ исходника
```bash
ffprobe -v error -select_streams v -show_entries stream=width,height:side_data=rotation -of default=noprint_wrappers=1 in.MOV
```
iPhone обычно: 3840×2160 + rotation=-90 (=270) → при показе вертикаль 2160×3840.
Извлечь кадры для оценки: `ffmpeg -ss N -i in.MOV -vframes 1 frame.jpg` (ffmpeg авто-применяет rotation).

### 1. Стабилизация — Gyroflow CLI

**КРИТИЧНО:** для вертикали задать output в preset, иначе Gyroflow выдаст landscape (обрежет верх/низ):
```bash
/Applications/Gyroflow.app/Contents/MacOS/gyroflow \
  --suffix "_vstab" --overwrite \
  --out-params '{ "codec": "H.265/HEVC", "bitrate": 100, "use_gpu": true, "audio": false }' \
  --preset '{ "version": 2, "output": { "output_width": 2160, "output_height": 3840 }, "stabilization": { "smoothness": 0.65 } }' \
  --stdout-progress in.MOV
```
- `audio: false` ОБЯЗАТЕЛЬНО — новый iPhone кодек `apac` рушит рендер
- smoothness 0.5-0.7 = кинематографично; 0.85-0.95 = почти штатив (но больше кроп)
- Проверить что output вертикальный: `ffprobe ... stream=width,height`

### 2. Цветокоррекция — DaVinci CDL

```
mcp__davinci-resolve__resolve_control launch
media_pool import_media → folder get_clips → media_pool create_timeline_from_clips
resolve_control open_page color
timeline_item_color set_cdl {NodeIndex:1, Slope, Offset, Power, Saturation}
project_settings export_frame_as_still → Read → итеративно подстроить
```
Диагностика цвета: `ffmpeg -i in -vf signalstats,metadata=print:file=s.txt -frames:v 1 -f null -`
- UAVG<128 = жёлтый каст; VAVG>128 = красный; SATAVG<20 = пастель
- Убрать зелёный каст: Slope G↓, Power G↑. Тёплая кожа: Slope/Power R↑ B↓.
- **НЕ пережимать** — пользователь не любит избыточный grade. Натуральный кинолук.

### 3. Optical стабилизация (translation) — поверх Gyroflow
Gyroflow убирает ВРАЩЕНИЕ, но НЕ translation (сдвиг корпуса). Для остаточного
горизонтального «гуляния»: `timeline_item_color stabilize()` (DaVinci optical).

### 4. Slow-mo
DaVinci retime через MCP пока НЕ работает (`set Speed` → Failed). Fallback ffmpeg:
```bash
ffmpeg -i in.mov -vf "trim=0:7.5,setpts=PTS-STARTPTS,minterpolate=fps=60:mi_mode=mci:mc_mode=aobmc,setpts=1.67*PTS" -an -c:v libx265 -crf 16 -tag:v hvc1 out.mp4
```
- 0.6x = setpts*1.67; trim ДО slow-mo (иначе обрежет растянутое)
- Качество DaVinci Optical Flow > ffmpeg minterpolate — пробовать DaVinci когда retime заработает

### 5. Рендер
`render quick_export {preset:"H.265 Master", params:{TargetDir, CustomName}}`

## Диагностика движения (где дёргается)
```python
# cross-correlation межкадрового сдвига на кадрах 216px
# норма плавного пана ~10px/кадр @ 2160w; >30px = проблема
```

## Жёсткие правила (выучено на ошибках)
1. **НЕ кропать** вслепую — отрезает важное (художника/фон). Сначала Read кадр.
2. **НЕ transpose** iPhone исходник — ffmpeg уже авто-повернул; transpose даст бок/landscape.
3. **Резкий наезд (zoom+рывок) неспасаем** стабилизацией без разрушения кадра →
   ОБРЕЗАТЬ кривой хвост, закончить на плавном моменте. Это профессиональный выбор, не провал.
4. **Translation-only / similarity python-стаб НЕ для zoom-движения** — делает хуже.
5. После каждого шага — Read стоп-кадр, проверять глазами, итерировать.
6. Держать максимум в DaVinci+Gyroflow; ffmpeg только где MCP не справляется.

## Связанные ресурсы
- Память: `reference_gyroflow_iphone_pipeline`, `reference_davinci_setup`, `feedback_video_montage`
- Скиллы: `davinci-color-management` (глубокий color management), `travel-film-maker`, `video-analyst`
- AI-вставки: `fal-ai-media` + ключ в `~/.config/fal/credentials.json`
