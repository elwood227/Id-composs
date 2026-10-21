# Развёртывание Id Compass на Ubuntu

Бот и SQLite запускаются на одном сервере. Отдельный сервер PostgreSQL, создание роли и открытие порта 5432 больше не нужны.

## 1. Подготовьте сервер

Установите Git и Docker Engine с Compose Plugin по официальной инструкции Docker для Ubuntu. Затем проверьте:

```bash
docker --version
docker compose version
```

## 2. Склонируйте приватный репозиторий

Убедитесь, что SSH deploy key сервера добавлен в GitHub в **Settings → Deploy keys** репозитория. Склонируйте проект в домашний каталог:

```bash
git clone git@github-id-compass:elwood227/Id-composs.git ~/id-compass
cd ~/id-compass
```

Если SSH-алиас `github-id-compass` не настроен, создайте `~/.ssh/config`:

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

## 3. Настройте Telegram

```bash
cd ~/id-compass
cp .env.example .env
nano .env
chmod 600 .env
```

В `.env` задайте:

```dotenv
BOT_TOKEN=ТОКЕН_ОТ_BOTFATHER
ADMIN_IDS=ВАШ_ЧИСЛОВОЙ_TELEGRAM_ID
LOG_LEVEL=INFO
```

Не отправляйте токен в чат и не добавляйте `.env` в Git. Если пока не знаете свой Telegram ID, оставьте `ADMIN_IDS` пустым, запустите бота, отправьте `/myid`, затем заполните ID в `.env` и перезапустите контейнер.

## 4. Запустите

```bash
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose logs --tail=100 id-compass-bot
```

При первом запуске приложение создаст SQLite-файл `~/id-compass/data/id_compass.db` и таблицы автоматически. Docker Compose связывает `./data` с `/app/data`, поэтому БД сохраняется при обновлении и пересоздании контейнера.

Откройте бота, отправьте `/start`, затем `/admin`. Чтобы обновить проект:

```bash
cd ~/id-compass
git pull --ff-only
sudo docker compose up -d --build
```

Резервная копия SQLite должна включать каталог `data`. Для простого резервного копирования остановите бота, скопируйте файл, затем запустите его снова:

```bash
sudo docker compose stop id-compass-bot
cp data/id_compass.db data/id_compass.db.backup
sudo docker compose start id-compass-bot
```
