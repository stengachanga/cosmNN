# Деплой

Целевая конфигурация: VPS в РФ (данные средств храним локально), Ubuntu 22.04+,
PostgreSQL, nginx с HTTPS, приложение под systemd.

## 1. Сервер и зависимости

```bash
sudo apt update
sudo apt install -y python3.11-venv postgresql nginx certbot python3-certbot-nginx \
    tesseract-ocr tesseract-ocr-rus tesseract-ocr-eng
```

Создайте пользователя и БД PostgreSQL:

```bash
sudo -u postgres psql -c "CREATE USER cosmetolog WITH PASSWORD '<пароль>';"
sudo -u postgres psql -c "CREATE DATABASE cosmetolog OWNER cosmetolog;"
```

## 2. Приложение

```bash
git clone <репозиторий> /opt/cosmetolog && cd /opt/cosmetolog
python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt psycopg2-binary
cp .env.example .env   # DATABASE_URL=postgresql+psycopg2://cosmetolog:...@localhost/cosmetolog
.venv/bin/alembic revision --autogenerate -m "init schema"
.venv/bin/alembic upgrade head
.venv/bin/python scripts/seed.py
```

В `.env` обязательно: надёжные `SECRET_KEY`, `ADMIN_PASSWORD`, `BOT_TOKEN`,
`BOT_USERNAME`, `DOCTOR_CHAT_ID`, `PUBLIC_BASE_URL=https://<домен>`.

systemd-юнит `/etc/systemd/system/cosmetolog.service`:

```ini
[Unit]
Description=Cosmetolog site
After=network.target postgresql.service

[Service]
WorkingDirectory=/opt/cosmetolog
ExecStart=/opt/cosmetolog/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now cosmetolog
```

## 3. HTTPS и webhook бота

nginx-прокси на 127.0.0.1:8000 + сертификат:

```bash
sudo certbot --nginx -d <домен>
```

Webhook Telegram устанавливается автоматически при старте приложения
(`PUBLIC_BASE_URL` + `/telegram/webhook`). Проверка:
`https://api.telegram.org/bot<токен>/getWebhookInfo`.

## 4. Резервное копирование БД

Ежедневный дамп PostgreSQL (cron, хранение 14 дней):

```bash
sudo tee /etc/cron.daily/cosmetolog-backup <<'EOF'
#!/bin/sh
sudo -u postgres pg_dump cosmetolog | gzip > /var/backups/cosmetolog-$(date +%F).sql.gz
find /var/backups -name 'cosmetolog-*.sql.gz' -mtime +14 -delete
EOF
sudo chmod +x /etc/cron.daily/cosmetolog-backup
```

Также стоит бэкапить каталог `uploads/` (исходники брошюр для модерации).
В базе нет персональных данных пациентов, поэтому дампы не содержат ПДн.
