# Claude Skills Collection

Коллекция переиспользуемых скилов для Claude Code. Все скилы — generic, без личных данных.

## Установка

```bash
git clone https://github.com/neklyudovs/claude-skills ~/.claude/skills-shared
# Симлинком вмержить с локальными скилами:
ln -s ~/.claude/skills-shared/* ~/.claude/skills/
```

Или скопировать конкретные:
```bash
cp -R ~/.claude/skills-shared/cookbook-prompt-caching ~/.claude/skills/
```

## Категории

- **`cookbook-*`** — обёртки над [anthropics/claude-cookbooks](https://github.com/anthropics/claude-cookbooks)
- **`scientific-*`, `*-database`** — био/научные базы данных
- **`*-patterns`, `*-testing`, `*-security`** — code patterns по языкам
- **`mcp-*`, `skill-*`, `agent-*`** — инструменты для построения агентов и MCP-серверов

## Лицензия

MIT — используй, форкай, делись.

## Контрибьют

PR welcome. Каждый скил = папка с `SKILL.md` (frontmatter `name` + `description`).
