# Развёртывание Id Compass на Ubuntu

Боту нужен только доступ в интернет к Telegram Bot API. PostgreSQL, SQLite, админский ID, подписки и каталоги данных не используются.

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

Создайте `.env` на сервере и вставьте токен, полученный у `@BotFather`:

```bash
cp .env.example .env
nano .env
chmod 600 .env
```

```dotenv
BOT_TOKEN=токен_от_BotFather
LOG_LEVEL=INFO
```

Соберите и запустите контейнер:

```bash
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose logs --tail=100 id-compass-bot
```

## Обновление

```bash
cd ~/id-compass
git pull --ff-only
sudo docker compose up -d --build
sudo docker compose logs --tail=100 id-compass-bot
```

Если Git отказывается обновлять файлы из-за серверных правок, сохраните их через `git stash push -m "server edits" -- путь/к/файлу`, затем повторите `git pull --ff-only`. Токен в `.env` не добавляйте в Git и никому не отправляйте.
