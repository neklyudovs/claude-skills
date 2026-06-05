---
name: synology-deploy
description: Деплой Docker-контейнеров на Synology DS223 (192.168.10.143) по SSH без пароля. Используй когда пользователь говорит «обнови джарвиса на synology», «перезапусти контейнер на nas», «задеплой на synology», «положи файл на нас», «посмотри логи контейнера на synology», «подключись к synology», или работает с контейнерами jarvis-bot / homeassistant / mosquitto и им подобными на NAS пользователя.
---

# Synology Deploy Skill

Скилл для быстрого деплоя кода в Docker-контейнеры на Synology DS223 пользователя через SSH-ключ.

## Когда использовать

- Развернуть новый контейнер на Synology
- Обновить app.py / compose.yaml существующего контейнера (например jarvis-bot)
- Перезапустить контейнер
- Посмотреть логи контейнера
- Скопировать файл на Synology

## Доступ

- **Host:** 192.168.10.143
- **User:** admin
- **Ключ:** `~/.ssh/synology_jarvis` (установлен 22.05.2026)
- **Пароль:** НЕ нужен. Если ключ не работает — попросить установить заново (см. ниже).
- **Архитектура:** ARM aarch64 (Realtek RTD1619B). Образы Docker — multi-arch.

## Основные пути

| Что | Где |
|---|---|
| Docker бинарь | `/var/packages/ContainerManager/target/usr/bin/docker` |
| Контейнеры | `/volume1/docker/<project>/` |
| jarvis-bot | `/volume1/docker/jarvis-bot/{app.py,compose.yaml}` |
| jarvis-ha | `/volume1/docker/jarvis-ha/` (HA + Mosquitto) |
| Home Assistant config | `/volume1/docker/homeassistant/config` |

## Базовые команды

### Подключиться
```bash
ssh -i ~/.ssh/synology_jarvis admin@192.168.10.143
```

### Запустить docker (всегда через sudo)
```bash
ssh -i ~/.ssh/synology_jarvis admin@192.168.10.143 \
  "sudo /var/packages/ContainerManager/target/usr/bin/docker ps"
```
Sudo всегда требует пароль. Для скриптов передавать через stdin (см. ниже) или попросить пользователя ввести пароль интерактивно.

### Скопировать файл (ВАЖНО: `-O`)
```bash
scp -O -i ~/.ssh/synology_jarvis localfile.py admin@192.168.10.143:/volume1/docker/proj/file.py
```
**Без `-O` SCP всегда падает** на Synology DSM 7.2 — урезанный SFTP-server конфликтует с OpenSSH 9+.

## Полный деплой контейнера (workflow)

### Шаг 1. Локально готовим файлы
В рабочей папке (например `~/Desktop/код/jarvis-synology/`):
- `app.py` — приложение
- `compose.yaml` — docker compose (НЕ использовать `configs.content` — DSM не понимает!)

### Шаг 2. Залить файлы
```bash
scp -O -i ~/.ssh/synology_jarvis \
  app.py compose.yaml \
  admin@192.168.10.143:/tmp/jarvis_tmp_*
# (если требует пароль admin для sudo — спрашиваем у пользователя один раз)
```

Или загружать в `/volume1/docker/PROJECT/` напрямую — тоже работает, но если папка имеет root-ownership, нужен sudo через ssh-stream.

### Шаг 3. Применить (sudo на удалённой стороне)

Если /volume1/docker/PROJECT/ принадлежит root и admin не может писать напрямую — заливаем в /tmp/, затем sudo копируем:

```bash
ssh -i ~/.ssh/synology_jarvis admin@192.168.10.143 \
  "sudo cp /tmp/jarvis_tmp_app.py /volume1/docker/jarvis-bot/app.py && \
   sudo /var/packages/ContainerManager/target/usr/bin/docker compose -f /volume1/docker/jarvis-bot/compose.yaml restart"
```

### Шаг 4. Проверить логи и health
```bash
ssh -i ~/.ssh/synology_jarvis admin@192.168.10.143 \
  "sudo /var/packages/ContainerManager/target/usr/bin/docker logs --tail 50 jarvis-bot"

# Health check с Mac (jarvis-bot:8765)
curl -sS http://192.168.10.143:8765/health
```

## Грабли DSM (запомни ОБЯЗАТЕЛЬНО)

1. **SCP без `-O` падает** → всегда `-O`
2. **compose `configs.content` не работает** → используй bind-mount: `volumes: - /volume1/docker/X/app.py:/app/app.py:ro`
3. **`$VAR` в compose `command:` экспандируется на хосте** → используй `$$VAR` или `entrypoint:` массив
4. **`/tmp` не writable через SCP** даже хоть `touch /tmp/x` работает через ssh → грузить в `/volume1/docker/PROJECT/` или `/volume1/homes/admin/`
5. **Admin не имеет NOPASSWD sudo** → каждое sudo требует пароль; для скриптов разделяй stdin
6. **Docker не в $PATH у admin** → полный путь `/var/packages/ContainerManager/target/usr/bin/docker`
7. **ACL `+` в правах поверх Unix** — `drwxrwxrwx+` не значит «всем можно писать»
8. **ARM aarch64**, не x86 — проверяй мульти-arch у образов
9. **Synology DS223** (не DS220+ как ошибочно в старой памяти)
10. **Нет kernel-модуля WireGuard** (`wg.ko`) в DSM 7.2 на DS223. `linuxserver/wireguard` падает с `Unable to access interface: Protocol not supported` без фоллбэка. Для VPN использовать только userspace-реализации: **qmcgaw/gluetun** (предпочтительно) или masipcat/wireguard-go.
11. **`-t` обязательно для sudo через SSH**: `ssh -t admin@... 'sudo ...'` иначе sudo не сможет прочитать пароль (`sudo: a terminal is required`).
12. **Героdoc + sudo + escape**: внутри `sudo sh -c "..."` все `$VAR` и `$(cmd)` нужно экранировать как `\$VAR` / `\$(cmd)`, иначе bash на Mac их подставит ДО передачи на NAS (классический случай — `\$(date +...)` иначе backup получает пустое имя).

## Восстановление SSH-ключа

Если ключ перестал работать (например NAS сбросили):

1. Сгенерировать новую пару если нет: `ssh-keygen -t ed25519 -f ~/.ssh/synology_jarvis -N ''`
2. Получить от пользователя пароль admin (НЕ записывать!)
3. Установить ключ:
   ```bash
   PUBKEY=$(cat ~/.ssh/synology_jarvis.pub)
   SSHPASS='ПАРОЛЬ' sshpass -e ssh -o StrictHostKeyChecking=no admin@192.168.10.143 \
     "echo 'ПАРОЛЬ' | sudo -S sh -c 'mkdir -p ~admin/.ssh && echo \"$PUBKEY\" >> ~admin/.ssh/authorized_keys && chmod 600 ~admin/.ssh/authorized_keys && chown -R admin ~admin/.ssh'"
   ```
4. Тест без пароля: `ssh -i ~/.ssh/synology_jarvis -o BatchMode=yes admin@192.168.10.143 whoami`
5. После: попросить пользователя сменить пароль через DSM → Personal → Change Password.

## Известные контейнеры

| Контейнер | Проект | Что делает |
|---|---|---|
| `homeassistant` | jarvis-ha | Home Assistant, порт 8123 |
| `mosquitto` | jarvis-ha | MQTT брокер |
| `jarvis-bot` | jarvis-bot | Yandex Dialogs webhook на :8765, тулзы для HA |

## VPN-sidecar для обхода блокировок (Claude API из РФ)

Если контейнер должен ходить во внешний API, который блокирует российские IP
(Anthropic, OpenAI и т.п.) — поднимаем VPN-sidecar и заворачиваем контейнер в его
network namespace.

**Рабочий стек (на jarvis-bot, 22.05.2026):**
- VPN: `qmcgaw/gluetun:latest` (userspace wireguard-go — kernel-модуль не требуется)
- WG-провайдер: Red Shield VPN, NY endpoint (`195.58.46.24:10001`)
- Клиент: `network_mode: "service:vpn"` + `depends_on: vpn`
- LAN-сохранение: `FIREWALL_OUTBOUND_SUBNETS: "192.168.0.0/16,10.0.0.0/8,172.16.0.0/12"`

**Грабли:**
- `VPN_ENDPOINT_IP` обязан быть IPv4, **не** доменом. Резолвить через `dig +short ... A` перед деплоем.
- Все `ports:` пробрасывать **на vpn-сервисе**, у клиента указывать `ports:` нельзя (ошибка).
- `linuxserver/wireguard` НЕ работает на DS223 → только gluetun (см. грабли #10 выше).
- HomeAssistant в VPN не заворачивать — сломает локальные интеграции и Алису.

Полные параметры — [[reference-jarvis-vpn]].

## Открытые задачи на Synology

См. [[project-jarvis-dual]]:
- ✅ ~~jarvis-bot получает 403 от Claude API~~ — решено через gluetun (22.05.2026)
- Не подключён Cloudflare Tunnel для публичного HTTPS
- Не создан навык в dialogs.yandex.ru

## Связано

- Память: [[reference-synology-access]], [[feedback-synology-quirks]], [[project-jarvis-dual]], [[reference-jarvis-config]]
- Правило: пароли в чате — [[feedback-no-passwords]] (не сохранять, использовать и просить сменить)
