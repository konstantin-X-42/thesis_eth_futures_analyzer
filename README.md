


### - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
### Основные команды

####	Установим Git-репозиторий для проекта
git init
####	Добавьте файлы проекта под контроль Git
git add .
####	Сделайте самый первый коммит
git commit -m "Initial commit"
####	Назовите главную ветку main
git branch -M main

#### Связываем локальный репозиторий с удаленным на GitHub
git remote add origin https://github.com/konstantin-X-42/thesis_eth_futures_analyzer.git

#### Отправьте основную ветку в удаленный репозиторий GitHub
git push -u origin main

#### Создаём рабочую ветку feature
git checkout -b develop

#### Отправить ветку на GitHub
git push origin develop


#### Оптимальный набор линтеров и форматеров (без лишнего)
poetry add --group dev ruff mypy bandit pytest pytest-asyncio pytest-cov

#### Сейчас секция dependencies в файле пустая — установи рабочие библиотеки для проекта
poetry add pydantic pydantic-settings websockets sqlalchemy asyncpg

#### Библиотека greenlet для асинхронной работы SQLAlchemy
poetry add greenlet


#### Запусти автоформатер ruff
poetry run ruff format .

#### Выполни в терминале проверку порта 5433:
Test-NetConnection -ComputerName 127.0.0.1 -Port 5433

#### Создаём базу данных thesis_eth_futures_analyzer
psql -U postgres -h 127.0.0.1 -p 5433 -c "CREATE DATABASE thesis_eth_futures_analyzer;"

#### Запусти приложение
poetry run python -m src.main

#### Остановить приложение
Ctr + C

#### Запусти контейнер с базой данной одной командой
docker compose up -d db


#### Вычисляет версии всех зависимостей Python-проекта по файлу pyproject.toml и записывает их в файл poetry.lock
poetry lock

#### Пересобираем образы сервисов из docker-compose.yml и запускаем все контейнеры проекта в фоновом режиме
docker compose up --build -d

#### Пересобираем Docker-образы «с чистого листа», игнорируя сохраненный кэш предыдущих сборок, не запускает сами контейнеры
docker compose build --no-cache
#### Запусти все сервисы (контейнеры), описанные в файле docker-compose.yml, в фоновом режиме
docker compose up -d
#### Выводим в терминал журнал работы (логи) конкретного контейнера с именем analyzer в режиме реального времени
docker compose logs -f analyzer



#### Запускает линтер ruff для проверки качества, стиля и поиска потенциальных ошибок во всех Python-файлах проекта
poetry run ruff check .
#### Запускает статический анализатор типов mypy проверки кода внутри папки src (внутри виртуального окружения Poetry)
poetry run mypy src
#### Запускаем проверку безопасности Python-кода в папке src внутри виртуального окружения Poetry
poetry run bandit -r src
#### Запускаем тестирование проекта (через библиотеку pytest) внутри изолированного виртуального окружения
poetry run pytest