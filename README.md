# Loyo

[![CI](https://github.com/Echways/Loyo/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Echways/Loyo/actions/workflows/ci.yml)

**Бонусная карта магазина в Telegram.** Покупатель выбирает товар и списание. Кассир принимает оплату в магазине. Loyo обновляет баланс и историю одной транзакцией.

[Покупателю](docs/customer.md) · [Кассиру](docs/cashier.md) · [Администратору](docs/operations.md) · [Чеки](docs/receipts.md) · [Изменения](docs/CHANGELOG.md)

| Выбор | Проверка | Касса |
| --- | --- | --- |
| ![Товар и списание](docs/images/product.png) | ![Проверка суммы](docs/images/review.png) | ![Оплата](docs/images/approval.png) |

Предпросмотр на демоданных. Оформление зависит от клиента Telegram.

## Запуск через Docker Compose

Для нового магазина нужны Docker Compose v2, Make и токен от [BotFather](https://t.me/BotFather). Для действующего магазина сначала прочитайте [порядок обновления](docs/operations.md).

```sh
git clone git@github.com:Echways/Loyo.git
cd Loyo
make create-env
```

Заполните три поля в локальном файле `.env`.

| Поле | Значение |
| --- | --- |
| BOT_TOKEN | Токен бота |
| POSTGRES_PASSWORD | Уникальный пароль. Для шаблона DSN подойдёт результат `openssl rand -hex 32` |
| ADMINS | Telegram ID администраторов через запятую. Каждый получает права на кассу, рассылки и изменение баланса. Пустое поле отключает управление и приём заявок |

```sh
make start
make ps
make logs-bot
```

Compose запускает PostgreSQL 19 и Redis 8.12, применяет миграции и запускает один экземпляр бота. Каждый кассир должен первым отправить боту `/start`, затем проверить `/health`. Команда `make down` останавливает сервисы с сохранением томов.

## Первая покупка

На тестовом боте откройте «Каталог» со второго аккаунта. Выберите товар, проверьте сумму и нажмите «Создать заявку». Сверьте номер и сумму на обоих устройствах. Подтвердите тестовую оплату. В профиле появится покупка, а номер исчезнет из ожидающих заявок.

[Разработка и тесты](docs/operations.md#разработка) · [Лицензия](LICENSE)

## Структура проекта

- [loyo](loyo) — запуск и конфигурация бота. Интерфейс Telegram находится в [telegram](loyo/telegram), бизнес-логика в [services](loyo/services), модели и запросы к БД в [storage](loyo/storage).
- [db](db) — конфигурация и миграции Alembic.
- [deploy](deploy) — сборка образа и шаблон окружения. Compose запускается из корня.
- [data](data) — каталог и ранги магазина.
- [tests](tests) — тесты приложения и интеграций.
