---
name: apple-music
description: |
  Куратор Apple Music. Создаёт плейлисты, ищет треки с Dolby Atmos / Lossless,
  управляет библиотекой через AppleScript. Используй когда пользователь говорит:
  "настрой Apple Music", "создай плейлист", "найди треки для полёта",
  "добавь в Apple Music", "подбери музыку".
---

# Apple Music — куратор и менеджер

## Данные аккаунта

- Apple ID: связан с устройством (не требует отдельного токена)
- Подписка: Apple Music Individual (оформлена апрель 2026)
- Устройство: Mac (приложение "Музыка") + iPhone 16 Pro
- Управление: через AppleScript (`osascript`) или computer-use

## Принципы подбора музыки

1. **Dolby Atmos / Spatial Audio в приоритете** — треки, которые звучат в 3D.
   Apple Music отмечает их значком Atmos. Это главный аргумент платформы.
2. **Mastering важнее жанра** — плохо сведённый трек в lossless звучит хуже
   хорошо сведённого в 256kbps. Приоритет — профессиональный продакшн.
3. **Динамический диапазон** — избегать "loudness war" треков (сплющенные
   в компрессоре). Искать записи с DR > 8 (база TBD).
4. **Контекст прослушивания** — самолёт, работа, фон или активное внимание.
   Для полёта: баланс энергии, без резких перепадов громкости.

## Категории треков для плейлиста-витрины

### Dolby Atmos / Пространственный звук (обязательно)
Треки, которые ДЕМОНСТРИРУЮТ формат:
- Pink Floyd — Comfortably Numb (Atmos 2023 mix) ← вау-эффект
- The Beatles — Come Together (Giles Martin Atmos mix)
- Fleetwood Mac — The Chain (Atmos)
- Eagles — Hotel California (Atmos 2023)
- Billie Eilish — bad guy (Spatial Audio)
- The Weeknd — Blinding Lights (Spatial Audio)

### Современный поп с отличным продакшном (2024-2026)
- Sabrina Carpenter — Espresso / Manchild (Amy Allen/Joel Little prod.)
- Chappell Roan — Good Luck, Babe!
- Lady Gaga — Abracadabra (2025)
- Kendrick Lamar — Not Like Us (рекордный хит 2025)
- FKA twigs — Eusexua (2025)
- Lorde — Hammer / Shapeshifter (2025)
- SZA — Kill Bill / Snooze
- Doechii — Anxiety

### Электронная / неоклассика (демонстрация lossless)
- Nils Frahm — Says (пространство, тишина, детали)
- Ólafur Arnalds — Near Light
- Hania Rani — Movement I (рояль в lossless — эталон)
- Max Richter — On the Nature of Daylight
- Brian Eno — Another Green World
- Massive Attack — Teardrop / Unfinished Sympathy
- Portishead — Glory Box

### Рок-классика в Atmos (вау-момент для друзей)
- Radiohead — Karma Police / No Surprises
- Nick Cave — Into My Arms
- Björk — Jóga / Human Behaviour
- Talk Talk — Such a Shame
- Scott Walker — Jackie

### Российская музыка (для совместного прослушивания)
- Shortparis — Родная земля / Стыд / Страшно
- IC3PEAK — Где мой дом? / Смерти больше нет
- Земфира — ХОЧЕШЬ? / Прогулка / Искала
- Хаски — Пуля-дура
- AY YOLA — Homay

## Доступ через MusicKit JS (основной метод)

**Работает прямо в браузере на music.apple.com — не требует авторизации отдельно.**

```javascript
const mk = MusicKit.getInstance();
const devToken = mk.developerToken;   // для поиска каталога
const userToken = mk.musicUserToken;  // для создания плейлистов / добавления

// Поиск трека в каталоге US
const r = await fetch(`https://api.music.apple.com/v1/catalog/us/search?term=Radiohead+Karma+Police&types=songs&limit=1`, {
  headers: { Authorization: `Bearer ${devToken}` }
});
const song = (await r.json()).results.songs.data[0];
// song.id, song.attributes.name, song.attributes.artistName

// Создать плейлист с треками
const resp = await fetch('https://api.music.apple.com/v1/me/library/playlists', {
  method: 'POST',
  headers: {
    'Authorization': `Bearer ${devToken}`,
    'Music-User-Token': userToken,
    'Content-Type': 'application/json'
  },
  body: JSON.stringify({
    attributes: { name: "Название", description: "Описание" },
    relationships: { tracks: { data: [{ id: "1097861836", type: "songs" }] } }
  })
});
```

**Важно:** выполнять через `mcp__Claude_in_Chrome__javascript_tool` на вкладке music.apple.com. Обёртывать в `(async () => { ... })()`. Результат читать отдельным вызовом через `window._variable`.

**Лимит запросов:** не более 20 треков за один поисковый цикл, иначе timeout 45 сек.

## Созданный плейлист "✈ Полёт — 8 часов"

- **ID плейлиста:** `p.RbKh753mpG` (актуальный, 120 треков)
- **Старый ID (удалить вручную):** `p.DqpfWZ5289` (94 трека, устаревший)

## Плейлист "🚗 В дорогу"
- **ID:** `p.XbmCKE1qgo` | ~117 треков | для машины
- Блок A: Классика в Atmos — Queen, Bowie, AC/DC, MJ, Prince, Daft Punk, ABBA, Toto
- Блок B: Современный поп + инди-рок — Dua Lipa, Arctic Monkeys, Strokes, Killers, MGMT
- Блок C: Hip-hop + R&B с басом — Kendrick, Drake, Travis, Tyler, Glass Animals, Tame Impala
- Блок D: Electronic/dance — Daft Punk, Justice, Calvin Harris, Foals, LCD Soundsystem, Khruangbin
- Блок E: Guilty pleasures — Coldplay, Hozier, Billie Eilish, Ed Sheeran, Black Keys, Royal Blood
- Блок F: Русский — Земфира, Ленинград, Shortparis, IC3PEAK, Miyagi, Баста, Звери, Би-2

## Плейлист "🌍 Чарт 2026 — реальный топ (v2)"
- **ID:** `p.DNAiWZ5289` | 99 треков | АКТУАЛЬНЫЙ верифицированный чарт
- **Старый ID (удалить):** `p.41GsWVL9Eq` (v1 — устарел, был построен на прогнозе без проверки)
- **Источники верификации:** Billboard Hot 100, UK Official Singles Chart, Spotify Global Weekly (April 2026)
- **#1-10 (фактические лидеры 2026):**
  - #1 Ella Langley — Choosin' Texas (7 недель #1 США — рекорд года)
  - #2 Taylor Swift — The Fate of Ophelia (10 недель в топе)
  - #3 Olivia Rodrigo — drop dead (debut #1 США + UK)
  - #4 Bruno Mars — I Just Might (#1 США)
  - #5 BTS — SWIM (#1 США)
  - #6 Harry Styles — Aperture (#1 США + UK)
  - #7 Sabrina Carpenter — Manchild
  - #8 Bad Bunny — DtMF
  - #9 Justin Bieber — Beauty and a Beat (#1 Spotify Global)
  - #10 Lady Gaga & Bruno Mars — Die With A Smile
- Включены: Olivia Dean (UK прорыв), sombr, Alex Warren, Raye, Tame Impala, HUNTR/X (KPop Demon Hunters), KATSEYE, Bella Kay, Malcolm Todd, Bad Bunny ×3, Tate McRae, BTS, Justin Bieber возрождение
- K-pop блок: ROSÉ, LISA, JENNIE, NewJeans, aespa, ILLIT, LE SSERAFIM
- Latin: Karol G, Fuerza Regida, Peso Pluma, Shakira, Manuel Turizo
- Afrobeats: Tyla, Burna Boy, Asake, Tems, Ayra Starr, Rema
- Country: Ella Langley, Shaboozey, Morgan Wallen, Zach Bryan, Beyoncé

## Плейлист "🎉 Вечеринка 2 часа — от старта к пику"
- **ID:** `p.RMBC753mpG` | 35 треков | 2 часа | КРИТИЧЕСКИ ВАЖНО играть по порядку
- **Принцип:** не плейлист, а сценарий вечеринки с дугой энергии
- **Структура:**
  - 0:00-0:30 **Прибытие** (8 треков, 95-110 BPM): Save Your Tears, Die With A Smile, Olivia Dean, Espresso, Blinding Lights, Levitating, Tame Impala, Doja Cat
  - 0:30-1:00 **Разогрев** (9 треков, 110-120 BPM): APT, Manchild, 24K Magic, DAISIES, 360, Tate McRae, Beauty and a Beat, Anxiety, Happy
  - 1:00-1:30 **Пик 1** (8 треков, 120-128 BPM): Abracadabra, DtMF, Water, squabble up, Houdini, 365, CUFF IT, I Wanna Dance with Somebody
  - 1:30-1:50 **Кульминация** (7 треков, классика): Uptown Funk, Billie Jean, Don't Stop Me Now, Dancing Queen, Get Lucky, One More Time, Dance Yrself Clean
  - 1:50-2:00 **Спуск** (3 трека): Heat Waves, Pyramids, Take Me to Church

## Плейлист "📄 Работа с бумагами"
- **ID:** `p.W9Kh9oa3K1` | ~118 треков | для концентрации и вдохновения
- Блок A: Ambient/неоклассика — Nils Frahm, Ólafur Arnalds, Max Richter, Brian Eno, Tim Hecker
- Блок B: Deep electronic — Jon Hopkins, Four Tet, Floating Points, Burial, Bonobo, Thom Yorke, Aphex Twin
- Блок C: Cinematic classical — Hania Rani, Agnes Obel, Dustin O'Halloran, Satie, Chopin, Bach
- Блок D: Jazz/lo-fi — Khruangbin, Thundercat, Kamasi Washington, Nujabes, J Dilla, Tycho
- Блок E: Post-rock/atmospheric — Sigur Rós, Mogwai, Explosions in the Sky, Radiohead, Portishead
- Блок F: Dream pop/indie — Beach House, Cigarettes After Sex, Daughter, Novo Amor, Nick Drake, Bon Iver
- **Треков:** 117 добавлено из 120 (3 недоступны в регионе KG/RU)
- **Длительность:** ~8 часов
- **Создан:** апрель 2026 для рейса KHV→BKK→HKT (1 мая 2026)
- **Hania Rani:** заменено Morning → Esja (заглавный трек, атмосферный фортепианный амбиент)
- **Приоритет:** Dolby Atmos + lossless мастеринг

### Состав (все 119 найденных, 94 добавлены):
Pink Floyd (Comfortably Numb, Wish You Were Here), The Beatles (Come Together), Fleetwood Mac (The Chain), Eagles (Hotel California), Billie Eilish (bad guy), The Weeknd (Blinding Lights), Kendrick Lamar (Not Like Us), Sabrina Carpenter (Espresso, Manchild), Chappell Roan (Good Luck Babe), Lady Gaga (Abracadabra), Dua Lipa (Levitating), SZA (Kill Bill, Snooze), FKA twigs (Eusexua), Nils Frahm (Says, All Melody), Ólafur Arnalds (Near Light), Max Richter (On the Nature of Daylight), Brian Eno (Another Green World), Massive Attack (Teardrop, Unfinished Sympathy), Portishead (Glory Box), James Blake (Limit to Your Love, The Wilhelm Scream, Retrograde, Overgrown), Jon Hopkins (Breathe This Air, Open Eye Signal), Four Tet (She Moves She), Moderat (Bad Kingdom), Bonobo (Kong), Radiohead (Karma Police, No Surprises, Exit Music, All I Need, Pyramid Song, Street Spirit, Fake Plastic Trees), Nick Cave (Into My Arms, The Ship Song), Björk (Jóga, Human Behaviour), Talk Talk (Such a Shame), The National (Bloodbuzz Ohio, Vanderlyle Crybaby Geeks), Fleet Foxes (White Winter Hymnal, Helplessness Blues), Weyes Blood (Andromeda, Grapevine), Perfume Genius (Slip Away, On the Floor), Mitski (Nobody, My Love Mine All Mine), Angel Olsen (Shut Up Kiss Me), Snail Mail (Valentine), Bon Iver (Holocene), Sufjan Stevens (Death with Dignity, Casimir Pulaski Day), Beirut (Nantes), Stromae (Papaoutai, Formidable), London Grammar (Strong, Hey Now), Frank Ocean (Thinkin Bout You, Nights), Tyler the Creator (See You Again), Solange (Cranes in the Sky), Lana Del Rey (Video Games, Young and Beautiful), The xx (Intro, Islands), Sigur Rós (Hoppípolla), Beach House (Space Song, Myth), Cigarettes After Sex (Each Time You Fall in Love), Daughter (Youth), alt-J (Something Good), Nicolas Jaar (Space Is Only Noise), Burial (Archangel, Near Dark), Aphex Twin (Avril 14th), Thom Yorke (Dawn Chorus), Agnes Obel (Fuel to Fire), Scott Walker (Jackie), Pulp (Common People), Hania Rani (Glass), Grouper (Alien Observer), Apparat (Goodbye), Arcade Fire (Wake Up, Rebellion Lies), LCD Soundsystem (All My Friends, Someone Great), Slowdive (Alison), My Bloody Valentine (Only Shallow), José González (Heartbeats, Crosses), Feist (1234, Mushaboom), Animal Collective (My Girls), Cocteau Twins (Iceblink Luck), Arthur Russell (A Little Lost), Doechii (Anxiety), ROSALÍA (Malamente), Blood Orange (Chamakay), Zemfira (Прогулка, Искала), Shortparis (Страшно, Стыд), IC3PEAK (Грустная сука, Смерти Больше Нет), Husky (Пуля-дура), AY YOLA (Homay), Дайте Танк! (Слова-паразиты), Rushana (Вот-вот), Zventa Sventana (Мужа дома нету), Kate NV (Telefon)

## Управление через AppleScript

```bash
# Создать плейлист
osascript -e 'tell application "Music" to make new playlist with properties {name:"Playlist Name"}'

# Найти трек в библиотеке
osascript -e 'tell application "Music" to search library playlist 1 for "Radiohead Karma Police"'

# Получить список плейлистов
osascript -e 'tell application "Music" to get name of every playlist'

# Добавить трек в плейлист (трек должен быть в библиотеке)
osascript << 'EOF'
tell application "Music"
  set myPlaylist to playlist "My Playlist"
  set foundTracks to search library playlist 1 for "Radiohead"
  if (count of foundTracks) > 0 then
    duplicate (item 1 of foundTracks) to myPlaylist
  end if
end tell
EOF
```

## Алгоритм создания плейлиста

1. Создать пустой плейлист через osascript
2. Искать каждый трек через AppleScript search
3. Добавлять найденные треки в плейлист
4. Треки, которые не в библиотеке — добавлять вручную через UI или
   попросить пользователя их "добавить в медиатеку" в приложении

## Ограничения AppleScript + Apple Music

- AppleScript может работать ТОЛЬКО с треками, уже добавленными в медиатеку
- Поиск по каталогу Apple Music напрямую через скрипт невозможен
- Для добавления из каталога: нужно использовать computer-use (кликать по UI)
  или попросить пользователя сначала добавить треки в "Медиатеку" в приложении
- Альтернатива: MusicKit JS API (требует Apple Developer токен)

## Лайфхак для автономной работы (самолёт)

1. Создать плейлист
2. Нажать "..." → "Скачать" на плейлисте в iPhone
3. Убедиться что в настройках Apple Music включён "Lossless" и "Dolby Atmos"
   Настройки → Музыка → Качество звука
4. Скачать до посадки в самолёт

## Связанные данные

- Яндекс.Музыка: UID 257209445, токен в music-curator-SKILL.md
- Бэкап старой библиотеки: ~/Desktop/код/music_backup/liked_tracks_backup.json
