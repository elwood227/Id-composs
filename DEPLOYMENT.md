# Развёртывание Id Compass на Ubuntu

Для бота нужны доступ в интернет к Telegram Bot API и постоянный локальный каталог SQLite `./data`. PostgreSQL не нужен. База создаётся при старте контейнера и хранится в файле `./data/id_compass.db`.

## Приватный GitHub-репозиторий

Добавьте публичный SSH-ключ сервера в GitHub: репозиторий → **Settings → Deploy keys**. Затем настройте `~/.ssh/config`:

```sshconfig
Host github-id-compass
    HostName github.com
    User git
    IdentityFile ~/.ssh/id_compass_deploy
    IdentitiesOnly yes
```

Задайте права и проверьте соединение:

```bash
chmod 700 ~/.ssh
chmod 600 ~/.ssh/config
ssh -T git@github-id-compass
```

Склонируйте проект:

```bash
git clone git@github-id-compass:elwood227/Id-composs.git ~/id-compass
cd ~/id-compass
```

## Настройка и запуск

```bash
cp .env.example .env
nano .env
chmod 600 .env
```

Укажите `BOT_TOKEN` от `@BotFather` и свой числовой Telegram ID в `ADMIN_IDS`. Несколько администраторов перечисляются через запятую.

```bash
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose logs --tail=100 id-compass-bot
```

Compose монтирует `./data` в `/app/data`, поэтому SQLite-файл сохраняется при пересборке контейнера. Не удаляйте этот каталог при обновлении.

## Обновление

```bash
cd ~/id-compass
git pull --ff-only
sudo docker compose up -d --build
sudo docker compose logs --tail=100 id-compass-bot
```

Если Git отказывается обновлять файлы из-за серверных правок, сохраните их через `git stash push -m "server edits" -- путь/к/файлу`, затем повторите `git pull --ff-only`. Не добавляйте `.env` в Git.
