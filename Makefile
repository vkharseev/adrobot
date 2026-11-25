.PHONY: help env-check deploy build up db-up migrate migrate-status migration restart rebuild stop down down-clear logs status

# Отключить вывод "Entering/Leaving directory" при вложенных вызовах
MAKEFLAGS += --no-print-directory

COMPOSE := docker compose
ALEMBIC_MOUNT := $(CURDIR)/backend/alembic:/app/alembic

.DEFAULT_GOAL := help

help: ## Показать доступные команды
	@echo "Adrobot — управление Docker Compose"
	@echo ""
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

env-check:
	@test -f .env || ( \
		echo "Ошибка: .env не найден."; \
		echo "Скопируйте .env.example в .env и заполните значения:"; \
		echo "  cp .env.example .env"; \
		exit 1; \
	)

deploy: env-check build ## Развернуть проект: собрать образы, применить миграции, запустить
	$(MAKE) migrate
	$(MAKE) up

build: ## Собрать Docker-образы
	$(COMPOSE) build

up: ## Запустить сервисы и дождаться healthy
	$(COMPOSE) up -d --wait

db-up:
	$(COMPOSE) up -d --wait postgres

migrate: db-up ## Применить миграции Alembic
	$(COMPOSE) run --rm -v "$(ALEMBIC_MOUNT)" backend alembic upgrade head

migrate-status: db-up ## Показать текущую ревизию Alembic
	$(COMPOSE) run --rm -v "$(ALEMBIC_MOUNT)" backend alembic current

migration: ## Создать миграцию: make migration m="описание"
	@test -n "$(m)" || (echo 'Укажите описание: make migration m="описание"'; exit 1)
	$(COMPOSE) run --rm -v "$(ALEMBIC_MOUNT)" backend alembic revision -m "$(m)"

restart: ## Пересоздать контейнеры (применить изменения .env)
	$(COMPOSE) up -d --force-recreate --wait

rebuild: build ## Пересобрать образы, применить миграции, пересоздать контейнеры
	$(MAKE) migrate
	$(COMPOSE) up -d --force-recreate --wait

stop: ## Остановить контейнеры (данные сохраняются)
	$(COMPOSE) stop

down: ## Удалить контейнеры (volume с БД сохраняется)
	$(COMPOSE) down

down-clear: ## Удалить контейнеры и volume с БД (ВСЕ ДАННЫЕ БУДУТ УДАЛЕНЫ)
	@echo "ВНИМАНИЕ: volume PostgreSQL будет удалён."
	$(COMPOSE) down -v

logs: ## Следить за логами всех сервисов
	$(COMPOSE) logs -f

status: ## Показать статус контейнеров
	$(COMPOSE) ps
