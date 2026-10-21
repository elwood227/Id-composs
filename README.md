# Id Compass

Telegram-бот на Python для получения ID пользователей, чатов, каналов и ботов, просмотра доступных сведений о публичных чатах и работы с JSON-контекстом Telegram.

## Возможности

- `/start`, `/menu`, `/myid`, `/chatid`, `/resolve`, `/botinfo`, `/inspect`, `/json`, `/privacy`, `/delete_me`, `/help`.
- Закрытая панель `/admin`: список пользователей, блокировка и заметки, управление каналами и обязательной подпиской.
- Конструктор рассылки: HTML-текст, фото, до 8 URL-кнопок, предпросмотр и отчёт о доставке.
- Метаданные сохраняются после согласия пользователя; текст обычных сообщений не записывается.
- SQLite-файл `data/id_compass.db`; при работе в Docker он хранится в `./data` на сервере и переживает пересоздание контейнера.

Для проверки подписки добавьте бота администратором в соответствующий канал, затем зарегистрируйте канал в `/admin`.

## Локальный запуск

Нужен Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env       # Windows PowerShell: Copy-Item .env.example .env
```

Заполните в `.env` `BOT_TOKEN` и `ADMIN_IDS`. База создаётся автоматически в `data/id_compass.db`. Старый параметр `DATABASE_URL` от предыдущей PostgreSQL-конфигурации игнорируется.

```bash
python -m id_compass
```

## Запуск на Ubuntu через Docker

Установите Docker Engine и Docker Compose Plugin, скопируйте проект на сервер бота и выполните:

```bash
cd /opt/id-compass
cp .env.example .env
nano .env
chmod 600 .env
sudo docker compose up -d --build
sudo docker compose logs --tail=100 id-compass-bot
```

В `.env` укажите токен Telegram и числовой ID администратора. PostgreSQL, отдельный сервер БД и `DATABASE_URL` не требуются. Каталог `/opt/id-compass/data` содержит рабочую базу; включите его в резервное копирование.

Узнать свой ID можно через `/myid`. Добавьте его в `ADMIN_IDS` и пересоздайте контейнер:

```bash
sudo docker compose up -d --force-recreate id-compass-bot
```

Подробные команды развёртывания: [DEPLOYMENT.md](DEPLOYMENT.md).
