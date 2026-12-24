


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

#### Оптимальный набор линтеров и форматеров (без лишнего)
poetry add --group dev ruff mypy bandit pytest pytest-asyncio pytest-cov

#### Сейчас секция dependencies в файле пустая — установи рабочие библиотеки для проекта
poetry add pydantic pydantic-settings websockets sqlalchemy asyncpg

#### После этого проверь, что все инструменты запускаются без ошибок:
poetry run ruff check .
poetry run mypy src