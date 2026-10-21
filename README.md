# Id Compass

Telegram-помощник для поиска и получения доступных Telegram ID. В личном чате кнопки открывают встроенные списки Telegram с поиском и фильтрами. Бот не использует базу данных и не сохраняет выбранные элементы.

## Списки

- **Пользователи** — выбрать до 10 доступных Telegram-пользователей.
- **Боты** — тот же список с фильтром «бот».
- **Premium** — список с фильтром Premium.
- **Группы**, **каналы** и **форумы** — выбрать подходящий чат и увидеть его ID.
- **Мои группы/каналы/форумы** — список чатов, созданных вашим аккаунтом.
- **Мой ID** — показать собственный ID.

Кнопки со списками доступны в личном чате с ботом. Telegram открывает системный список; бот получает выбранные ID только после выбора. Telegram ограничивает выбор пользователей десятью за раз. Список «Мои…» означает созданные аккаунтом чаты; бот не может просматривать все чаты, где пользователь состоит.

## Команды

- `/myid` — ваш ID.
- `/chatid` — ID текущего чата или группы.
- `/resolve @username` — найти публичный канал или группу.
- `/inspect` — ответьте командой на сообщение, чтобы увидеть доступный ID автора.
- `/botinfo` — ID и имя Id Compass.
- `/json` — показать сведения об отправителе и чате в JSON.
- `/help` — подсказки и ограничения Telegram.

Пользователей, личные аккаунты и ботов нельзя произвольно искать по username через Telegram Bot API. Чтобы узнать ID автора, ответьте `/inspect` на его сообщение в чате, где бот может его видеть.

## Локальный запуск

Нужен Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env       # Windows PowerShell: Copy-Item .env.example .env
```

Укажите в `.env` токен бота из BotFather:

```dotenv
BOT_TOKEN=ваш_токен
LOG_LEVEL=INFO
```

Запустите:

```bash
python -m id_compass
```

## Ubuntu / Docker

После клонирования проекта создайте `.env` из `.env.example`, задайте `BOT_TOKEN`, затем выполните:

```bash
sudo docker compose up -d --build
sudo docker compose logs --tail=100 id-compass-bot
```

Обновление:

```bash
git pull --ff-only
sudo docker compose up -d --build
```

Инструкция для приватного GitHub-репозитория находится в [DEPLOYMENT.md](DEPLOYMENT.md).
