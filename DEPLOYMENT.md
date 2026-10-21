# Полная установка Id Compass на двух Ubuntu-серверах

Инструкция предполагает, что оба сервера работают на Ubuntu 22.04/24.04 и доступны по SSH. Бот работает на сервере приложения, PostgreSQL — отдельно на сервере БД. В примерах замените значения в `UPPER_CASE` своими данными. Не отправляйте пароль, токен или готовую строку подключения в чат.

## Имена проекта

| Назначение | Имя |
|---|---|
| Папка приложения | `/opt/id-compass` |
| Контейнер бота | `id-compass-bot` |
| База PostgreSQL | `id_compass` |
| Роль PostgreSQL для бота | `id_compass_user` |
| Порт PostgreSQL | `5432` |
| Telegram-бот | `Id Compass`; username должен заканчиваться на `bot` |

Нужны два IP-адреса: `BOT_PRIVATE_IP` — адрес сервера бота внутри приватной сети провайдера, `DB_PRIVATE_IP` — адрес сервера БД в этой же сети. Если такой сети нет, соедините серверы через VPN. Не открывайте TCP/5432 для всех IP (`0.0.0.0/0`).

## 1. Создайте Telegram-бота

1. Откройте официальный аккаунт `@BotFather` в Telegram.
2. Отправьте `/newbot`.
3. Имя укажите `Id Compass`.
4. Придумайте свободный username, например `id_compass_helper_bot`.
5. Сохраните выданный token в менеджере паролей. Никому его не отправляйте и не вставляйте в исходный код.

## 2. Установите PostgreSQL на сервере БД

Подключитесь по SSH к серверу БД и установите PostgreSQL и клиент:

```bash
sudo apt update
sudo apt install -y postgresql postgresql-client
sudo systemctl enable --now postgresql
sudo systemctl status postgresql --no-pager
```

Создайте отдельную роль. Это не суперпользователь и не роль `postgres`:

```bash
sudo -u postgres psql
```

В открывшемся приглашении `psql` выполните:

```sql
CREATE ROLE id_compass_user LOGIN;
\password id_compass_user
CREATE DATABASE id_compass OWNER id_compass_user ENCODING 'UTF8';
\q
```

Команда `\password` дважды запросит пароль и не поместит его в команду или историю SQL. Сгенерируйте уникальный длинный пароль и сохраните его в менеджере паролей.

## 3. Разрешите соединение только от сервера бота

Узнайте точные файлы конфигурации PostgreSQL:

```bash
sudo -u postgres psql -Atc "SHOW config_file;"
sudo -u postgres psql -Atc "SHOW hba_file;"
```

Откройте показанный `postgresql.conf` через `sudo nano`. Установите `listen_addresses` на частный IP сервера БД, например:

```conf
listen_addresses = 'DB_PRIVATE_IP'
```

Откройте файл `pg_hba.conf` и добавьте в конец, заменив IP сервера бота:

```conf
hostssl id_compass    id_compass_user    BOT_PRIVATE_IP/32    scram-sha-256
```

Это правило разрешает этой роли подключаться к базе `id_compass` только по TLS и только с указанного адреса. Ubuntu обычно включает SSL по умолчанию. Для публичной сети дополнительно настройте проверку сертификата сервера по доверенному CA или соедините машины через VPN. В конфигурации ниже `sslmode=require` требует шифрование, но само по себе не проверяет личность сервера.

Перезапустите службу, чтобы применился `listen_addresses`, и проверьте статус:

```bash
sudo systemctl restart postgresql
sudo systemctl status postgresql --no-pager
sudo ss -ltnp | awk '$4 ~ /:5432$/ {print}'
```

Разрешите TCP/5432 в UFW только от `BOT_PRIVATE_IP`:

```bash
sudo ufw allow from BOT_PRIVATE_IP to any port 5432 proto tcp
sudo ufw status
```

Если у хостинг-провайдера есть отдельный cloud firewall/security group, добавьте такое же входящее правило: порт `5432`, источник `BOT_PRIVATE_IP/32`. Не добавляйте правило для `Anywhere` или `0.0.0.0/0`.

## 4. Проверьте путь от сервера бота к БД

С сервера бота установите только клиент PostgreSQL:

```bash
sudo apt update
sudo apt install -y postgresql-client
```

Проверьте соединение. Команда запросит пароль интерактивно:

```bash
psql "host=DB_PRIVATE_IP port=5432 user=id_compass_user dbname=id_compass sslmode=require" -W
```

Внутри `psql` проверьте выбранные базу и роль, затем выйдите:

```sql
SELECT current_database(), current_user;
\q
```

Ожидаемый результат: база `id_compass`, роль `id_compass_user`. Если подключение не проходит, проверьте приватный маршрут, UFW и cloud firewall, `listen_addresses` и самое первое подходящее правило в `pg_hba.conf`.

## 5. Подготовьте сервер бота

### Установите Docker Engine и Compose Plugin

Для Ubuntu Docker публикует актуальные команды установки в [официальной инструкции](https://docs.docker.com/engine/install/ubuntu/). После настройки их APT-репозитория устанавливаются Engine и Compose Plugin:

```bash
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
docker compose version
```

### Скопируйте исходники

Скопируйте папку `C:\id-compass` на сервер бота в `/opt/id-compass` через WinSCP или `scp`. Переносите `.env.example`, исходники и Docker-файлы; настоящий `.env` создайте сразу на сервере и не отправляйте его в чат.

На сервере бота проверьте, что в `/opt/id-compass` находятся `Dockerfile`, `docker-compose.yml`, `requirements.txt`, `.env.example` и папка `id_compass`.

## 6. Создайте настройки приложения

На сервере бота:

```bash
cd /opt/id-compass
cp .env.example .env
nano .env
chmod 600 .env
```

Заполните файл так:

```dotenv
BOT_TOKEN=TOKEN_ИЗ_BOTFATHER
DATABASE_URL=postgresql+asyncpg://id_compass_user:DB_PASSWORD@DB_PRIVATE_IP:5432/id_compass?sslmode=require
ADMIN_IDS=
LOG_LEVEL=INFO
```

- `BOT_TOKEN` — token от BotFather.
- `DATABASE_URL` — имя пользователя, пароль и частный IP сервера БД. Параметр `sslmode=require` запрещает незашифрованное соединение. Если пароль включает `@`, `:`, `/`, `#`, `?` или другие URL-символы, закодируйте их как URL-компоненты. `+` в пароле тоже кодируется как `%2B`.
- `ADMIN_IDS` сначала можно оставить пустым. Позже туда вписывается ваш числовой Telegram ID.

Не запускайте `docker compose config` с реальным `.env` в записи экрана или в сообщении: эта команда может показать итоговые настройки.

## 7. Запустите бота

```bash
cd /opt/id-compass
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose logs --tail=100 id-compass-bot
```

При первом старте приложение подключится к `id_compass` и создаст таблицы: `users`, `chats`, `events`, `consents`, `subscription_channels`, `app_settings`, `broadcasts`. Если контейнер не остаётся запущенным, проверьте сообщения об ошибках в логах; не публикуйте строки подключения целиком.

## 8. Добавьте себя администратором

1. Откройте бота в Telegram и отправьте `/start`.
2. После согласия на сбор минимальной статистики отправьте `/myid` и скопируйте числовой ID.
3. На сервере бота откройте `/opt/id-compass/.env`, задайте `ADMIN_IDS=ВАШ_ЧИСЛОВОЙ_ID`, сохраните.
4. Пересоздайте контейнер, чтобы он получил новую переменную:

   ```bash
   cd /opt/id-compass
   sudo docker compose up -d --force-recreate id-compass-bot
   ```

5. Отправьте боту `/admin`. Можно указать несколько ID через запятую: `ADMIN_IDS=123456789,987654321`.

## 9. Настройте обязательную подписку

1. Добавьте бота администратором в каждый нужный канал/супергруппу.
2. В личном чате с ботом откройте `/admin` → «Каналы» → «Добавить канал».
3. Отправьте публичный username и ссылку в формате `@channelname | https://t.me/channelname`.
4. Для приватного канала отправьте его числовой ID и ссылку-приглашение: `-1001234567890 | https://t.me/+INVITE`.
5. Включите проверку канала кнопкой с его названием. На главном экране админки включите «Обязательная подписка» и подтвердите действие.

Проверьте поток на тестовом аккаунте: бот показывает ссылку вступления, затем пользователь нажимает «Я подписался — проверить».

## 10. Обновление и остановка

Чтобы обновить код, скопируйте новые файлы на сервер бота, затем выполните:

```bash
cd /opt/id-compass
sudo docker compose up -d --build
sudo docker compose logs --tail=100 id-compass-bot
```

Для остановки бота:

```bash
cd /opt/id-compass
sudo docker compose down
```

Не удаляйте сервер БД или его каталог данных при остановке контейнера бота. Настройте отдельные регулярные резервные копии PostgreSQL и проверьте восстановление резервной копии до публичного запуска.
