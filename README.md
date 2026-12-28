# Анализатор собственного движения цены ETH/USDT в реальном времени <img width="137" height="41" alt="Skypro" src="https://github.com/user-attachments/assets/ac708293-d4d3-4222-980d-a89643052ae0" />

Программный комплекс на базе Python для выявления независимых ценовых движений `ETHUSDT` в реальном времени с математическим исключением рыночного влияния `BTCUSDT`, сохранением истории в PostgreSQL и интерактивной веб-визуализацией.

---

## 1. Назначение и решаемая задача

На криптовалютном рынке динамика альткоинов (включая `ETHUSDT`) обладает высокой корреляцией с движением `BTCUSDT`. При резких колебаниях биткоина стандартные ценовые индикаторы `ETHUSDT` генерируют ложные сигналы, вызванные общим рыночным импульсом, а не собственными факторами актива.

**Цель системы:** в реальном времени очищать ценовой поток `ETHUSDT` от влияния `BTCUSDT` с помощью скользящей линейной регрессии, формировать уведомления (алерты) при достижении собственного накопленного изменения цены $\ge 1\%$ за последние 60 минут и отображать данные на интерактивном веб-дашборде.

---

## 2. Математическая модель

### 2.1. Переход к стационарным рядам (логарифмические доходности)
Прямая регрессия по абсолютным ценам нестационарных временных рядов приводит к эффекту ложной корреляции (*spurious regression*). Для корректной статистической оценки используются логарифмические доходности на каждом секундном срезе $t$:

$$r_{BTC, t} = \ln\left(\frac{P_{BTC, t}}{P_{BTC, t-1}}\right), \quad r_{ETH, t} = \ln\left(\frac{P_{ETH, t}}{P_{ETH, t-1}}\right)$$

### 2.2. Оценка скользящего коэффициента чувствительности ($\beta$)
Коэффициент $\beta$ оценивается методом наименьших квадратов (OLS) на скользящем окне длиной $N = 3600$ секунд (60 минут):

$$\beta_t = \frac{\text{Cov}(r_{ETH}, r_{BTC})}{\text{Var}(r_{BTC})} = \frac{\sum x_i y_i - \frac{1}{N}\sum x_i \sum y_i}{\sum x_i^2 - \frac{1}{N}\left(\sum x_i\right)^2}$$

где $x_i = r_{BTC, i}$, $y_i = r_{ETH, i}$.

### 2.3. Выделение собственного движения (без Look-Ahead Bias)
Для исключения утечки данных из будущего (*look-ahead bias*) доходность шага $t$ очищается с использованием коэффициента $\beta_{t-1}$, рассчитанного строго по предшествующим точкам окна:

$$r^{own}_{ETH, t} = r_{ETH, t} - \beta_{t-1} \cdot r_{BTC, t}$$

Накопленное собственное процентное изменение цены `ETHUSDT` за скользящее окно 60 минут:

$$\Delta P^{own}_{60m} = \exp\left(\sum_{i=t-N+1}^{t} r^{own}_{ETH, i}\right) - 1$$

При выполнении условия $|\Delta P^{own}_{60m}| \ge 0.01$ ($1\%$) после прогрева окна система выводит предупреждение в лог и сохраняет событие в таблицу `price_alerts`.

---

## 3. Архитектура и алгоритмическая оптимизация

Проект построен по принципам **Clean Architecture** и **SOLID**: доменная логика полностью изолирована от сетевого транспорта и СУБД.

### Алгоритмическая сложность $O(1)$
Пересчёт ковариации и дисперсии перебором массива из 3600 элементов на каждом тике имеет сложность $O(N)$. В модуле `RollingBetaAnalyzer` реализован кольцевой буфер фиксированной длины (`collections.deque(maxlen=3600)`) с поддержанием 5 бегущих сумм ($\sum x$, $\sum y$, $\sum x^2$, $\sum xy$, $\sum r^{own}$). При поступлении нового среза вытесняемый элемент вычитается из сумм, а новый прибавляется, что обеспечивает **константное время расчёта $O(1)$** и минимальную задержку.

### Структура репозитория

```text
thesis_eth_futures_analyzer/
├── src/
│   ├── __init__.py
│   ├── config.py              # Валидируемая конфигурация через Pydantic Settings (.env)
│   ├── dashboard.py           # Веб-дашборд (FastAPI + Chart.js): 3 живых графика и журнал алертов
│   ├── domain/                # Слой бизнес-логики (не зависит от БД, сети и веб-интерфейса)
│   │   ├── __init__.py
│   │   ├── models.py          # Иммутабельные структуры: SyncedPricePoint, AnalysisResult
│   │   └── analyzer.py        # Математическое ядро: расчёт β, остатков и окна 60 мин за O(1)
│   ├── infrastructure/        # Слой внешних интеграций и хранения данных
│   │   ├── __init__.py
│   │   ├── database.py        # Асинхронный движок SQLAlchemy 2.0 и ORM-модели таблиц
│   │   ├── repository.py      # Запись метрик/алертов и выборка последних данных для дашборда
│   │   └── ws_client.py       # Асинхронный WebSocket-клиент Binance с реконнектом и Pydantic-валидацией
│   └── main.py                # Точка входа сборщика, оркестратор пайплайна и Graceful Shutdown
├── tests/                     # Автотесты pytest (итоговое покрытие 85.89% при пороге ≥ 75%)
│   ├── __init__.py
│   ├── test_analyzer.py       # Юнит-тесты математики, фильтрации влияния BTC и срабатывания алертов
│   ├── test_config.py         # Тесты Fail-Fast валидации переменных окружения
│   ├── test_dashboard.py      # Тесты HTML-интерфейса и REST API (/api/metrics, /api/alerts, DELETE)
│   ├── test_main.py           # Интеграционный тест жизненного цикла сервиса и закрытия соединений
│   ├── test_repository.py     # Тесты транзакционного сохранения метрик и алертов в БД
│   └── test_ws_client.py      # Тесты парсинга, отбраковки битых и аномально больших пакетов
├── .dockerignore              # Исключение секретов (.env), .venv и тестов из Docker-образа
├── .env.example               # Шаблон переменных окружения без реальных паролей
├── .gitignore                 # Исключение локальных секретов, кэша и виртуального окружения
├── Dockerfile                 # Сборка образа от непривилегированного пользователя (appuser)
├── docker-compose.yml         # Оркестрация сервисов analyzer и PostgreSQL 16 с healthcheck
├── poetry.lock                # Зафиксированные версии и хеши зависимостей
├── pyproject.toml             # Конфигурация Poetry, ruff (PEP 8 + bandit), mypy --strict и pytest
└── README.md                  # Математическое обоснование, архитектура и инструкция по запуску

```

---

## 4. Реализованные меры безопасности кода

1. **Защита от утечки секретов:** параметры подключения к СУБД и настройки вынесены в переменные окружения (`.env`), исключены из Git и контекста сборки Docker (`.dockerignore`).
2. **Fail-Fast валидация конфигурации:** `pydantic-settings` проверяет формат DSN, URL сокета, допустимые границы параметров и белый список уровней логирования (защита от *Log Injection*) при старте сервиса.
3. **Защита от некорректных и вредоносных сетевых пакетов:** входящие WebSocket-сообщения ограничены по размеру (`max_size=16_384` байт, защита от исчерпания памяти / DoS) и проходят строгую валидацию схемы Pydantic (`price > 0`, `event_time_ms > 0`).
4. **Иммутабельность доменных данных:** модели `SyncedPricePoint` и `AnalysisResult` объявлены с `frozen=True, slots=True`, что исключает несанкционированную модификацию данных между слоями.
5. **Численная устойчивость:** проверка входных котировок на конечность (`math.isfinite`) и отсечение деления на ноль при нулевой дисперсии `BTCUSDT` (`variance_num <= 1e-18`).
6. **Защита от SQL-инъекций и целостность данных:** взаимодействие с PostgreSQL реализовано исключительно через параметризованные запросы SQLAlchemy 2.0 ORM в рамках атомарных транзакций (`async with session.begin()`).
7. **Принцип минимальных привилегий в Docker:** приложение внутри контейнера запускается от непривилегированного системного пользователя `appuser` (UID `10001`) без интерактивной оболочки (`/bin/false`).
8. **Статический анализ и аудит:** код проверен линтером `ruff` (включая правила безопасности `S`), строгим анализатором типов `mypy --strict` и сканером уязвимостей `bandit`.

---

## 5. Технологический стек

* **Язык и среда выполнения:** Python 3.11+, `asyncio`
* **Сеть и валидация:** `websockets`, `pydantic` v2, `pydantic-settings`
* **База данных:** PostgreSQL 16, `SQLAlchemy` 2.0 (async), `asyncpg`
* **Веб-визуализация:** `FastAPI`, `Uvicorn`, `Chart.js`
* **Контейнеризация:** Docker, Docker Compose
* **Инструменты качества и тестирования:** Poetry, `pytest`, `pytest-asyncio`, `pytest-cov`, `httpx`, `ruff`, `mypy`, `bandit`


---

## 6. Схема базы данных

Сервис автоматически инициализирует две таблицы при запуске:

* **`market_metrics`** — история ежесекундных расчётных срезов:
  * `id` (`SERIAL PRIMARY KEY`)
  * `timestamp` (`TIMESTAMPTZ`, индексированное биржевое время среза)
  * `eth_price` (`DOUBLE PRECISION`)
  * `btc_price` (`DOUBLE PRECISION`)
  * `beta` (`DOUBLE PRECISION`, текущий коэффициент чувствительности)
  * `own_window_return` (`DOUBLE PRECISION`, накопленная собственная доходность за окно)
* **`price_alerts`** — журнал сработавших сигналов при $|\Delta P^{own}_{60m}| \ge 1\%$:
  * `id` (`SERIAL PRIMARY KEY`)
  * `created_at` (`TIMESTAMPTZ`, индексированное время фиксации)
  * `eth_price` (`DOUBLE PRECISION`)
  * `own_change_pct` (`DOUBLE PRECISION`, величина собственного отклонения в %)
  * `message` (`VARCHAR(255)`, текстовое описание события)

---

## 7. Инструкция по запуску

### Запуск (Docker Compose + веб-дашборд)
1. Создайте `.env` на основе `.env.example` (актуальный URL потока: `wss://stream.binance.com:9443/stream?streams=btcusdt@miniTicker/ethusdt@miniTicker`)
2. Запустите базу данных PostgreSQL и сборщик котировок в фоне:
   ```bash
   docker compose up --build -d
   ```
3. Запустите веб-дашборд визуализации:
   ```bash
   poetry run python -m src.dashboard
   ```
4. Откройте в браузере: **`http://127.0.0.1:8000`**

5. Просмотр логов работы в реальном времени:
   ```bash
   docker compose logs -f analyzer
   ```
   
### Остановка
1. Остановите веб-сервер в терминале нажатием **`Ctrl + C`**.
2. Остановите фоновые контейнеры:
   ```bash
   docker compose down
   ```

### Локальный запуск для разработки и тестирования

1. Установите зависимости через Poetry
   ```bash
   poetry install
   ```
2. Запускаем в фоновом режиме один сервис (контейнер) с именем db, по файлу docker-compose.yml
    ```bash
    docker compose up -d db
    ```
3. Запускаем приложение
    ```bash
    poetry run python -m src.main
    ```
4. Вкладка терминала 2 — запускаем веб-сервер графиков
    ```bash
    poetry run python -m src.dashboard
    ```
5. Откройте в браузере: **`http://127.0.0.1:8000`**
#### Остановка
1. Остановите в обеих вкладках терминала нажатием **`Ctrl + C`**.
2. Остановливаем контейнер базы данных
    ```bash
    docker compose down
    ```

#### Каманды корректного перезапуска
1. Пересоздть контейнер, чтобы он подхватил новый порог ALERT_THRESHOLD
    ```bash
    docker compose up -d --force-recreate analyzer
    ```
2. Очистить старые алерты
    ```bash
    docker exec -it eth_analyzer_db psql -U eth_user -d eth_analyzer -c "TRUNCATE TABLE price_alerts;"
    ```

---

## 8. Тестирование и проверка качества кода

Запуск модульных и интеграционных тестов с расчётом покрытия (установлен порог `--cov-fail-under=75`, фактическое покрытие — **84.15%**):
```bash
poetry run pytest          # Юнит- и интеграционные тесты (покрытие 84.15% при пороге >= 75%)
poetry run ruff check .    # Проверка стиля кода (PEP 8) и базовых правил безопасности
poetry run mypy src        # Строгая статическая проверка типов
poetry run bandit -r src   # Аудит безопасности исходного кода
```

---
## Основные команды

####	Установим Git-репозиторий для проекта
```bash 
git init
```
####	Добавьте файлы проекта под контроль Git
```bash
git add .
```
#### Работает точечно: берёт изменения только из repository.py, а остальные изменённые файлы пока не комитит
```bash
git add src/dashboard.py
```
####	Сделайте самый первый коммит
```bash
git commit -m "Initial commit"
```
####	Назовите главную ветку main
```bash
git branch -M main
```
#### Связываем локальный репозиторий с удаленным на GitHub
```bash
git remote add origin https://github.com/konstantin-X-42/thesis_eth_futures_analyzer.git
```
#### Отправьте основную ветку в удаленный репозиторий GitHub
```bash
git push -u origin main
```
#### Создаём рабочую ветку feature
```bash
git checkout -b develop
```
#### Отправить ветку на GitHub
```bash
git push origin develop
```


#### Установка линтеров и форматеров
```bash
poetry add --group dev ruff mypy bandit pytest pytest-asyncio pytest-cov
```
#### Установка рабочих библиотек для проекта
```bash
poetry add pydantic pydantic-settings websockets sqlalchemy asyncpg
```
#### Библиотека greenlet для асинхронной работы SQLAlchemy
```bash
poetry add greenlet
```

#### Запуск автоформатера ruff
```bash
poetry run ruff format .
```

#### Проверка порта 5433
```bash
Test-NetConnection -ComputerName 127.0.0.1 -Port 5433
```

#### Создать базу данных thesis_eth_futures_analyzer
```bash
psql -U postgres -h 127.0.0.1 -p 5433 -c "CREATE DATABASE thesis_eth_futures_analyzer;"
```

#### Запусти контейнер с базой данной одной командой
```bash
docker compose up -d db
```

#### Вычисляет версии всех зависимостей Python-проекта по файлу pyproject.toml и записывает их в файл poetry.lock
```bash
poetry lock
```

#### Пересобираем образы сервисов из docker-compose.yml и запускаем все контейнеры проекта в фоновом режиме
```bash
docker compose up --build -d
```
---

---
#### Запускаем линтер ruff для проверки качества, стиля и поиска потенциальных ошибок во всех Python-файлах проекта
```bash
poetry run ruff check .
```
#### Проверяем код в проекте с помощью линтера ruff и автоматически исправляет все безопасные стилистические и синтаксические ошибки
poetry run ruff check --fix .

#### Запускаем статический анализатор типов mypy проверки кода внутри папки src (внутри виртуального окружения Poetry)
```bash
poetry run mypy src
```
#### Запускаем проверку безопасности Python-кода в папке src внутри виртуального окружения Poetry
```bash
poetry run bandit -r src
```
#### Запускаем тестирование проекта (через библиотеку pytest) внутри изолированного виртуального окружения
```bash
poetry run pytest
```
#### Пересобираем Docker-образы «с чистого листа», игнорируя сохраненный кэш предыдущих сборок, не запускает сами контейнеры
```bash
docker compose build --no-cache
```
---
### Вариант 1. Запустить всё в Docker 

---

#### Запустить все сервисы (контейнеры), описанные в файле docker-compose.yml, в фоновом режиме
```bash
docker compose up -d
```
#### Выводим в терминал журнал работы (логи) конкретного контейнера с именем analyzer в режиме реального времени
```bash
docker compose logs -f analyzer
```
#### Запускаем приложение
```bash
poetry run python -m src.main
```
#### Остановить приложение контейнеры работают в фоне
```bash
Ctr + C
```
#### Остановить Docker Compose и удалить контейнеры
```bash
docker compose down
```

---
### Вариант 2. Запустить локально через Poetry

---
#### Запускаем в фоновом режиме один сервис (контейнер) с именем db, по файлу docker-compose.yml
```bash
docker compose up -d db
```
#### Запускаем приложение
```bash
poetry run python -m src.main
```
#### Остановить приложения
```bash
Ctr + C
```
#### Остановить контейнер с базой данных PostgreSQL
```bash
docker compose stop db
```



---
Вариант 2. Полностью локальный запуск через Poetry (для отладки в PyCharm)

---
#### Запускаем в фоновом режиме один сервис (контейнер) с именем db, по файлу docker-compose.yml
```bash
docker compose up -d db
```
#### Запускаем приложение
```bash
poetry run python -m src.main
```
#### 2. Вкладка терминала 2 — запусти веб-сервер графиков
```bash
poetry run python -m src.dashboard
```
#### Остановка в обеих вкладках терминала
```bash
Ctr + C
```
#### 2. Остановливаем контейнер базы данных
```bash
docker compose down
```

#### Принудительно пересобирает образ только для сервиса analyzer и запускает его в фоновом режиме
```bash
docker compose up --build -d analyzer
```
#### Перезапуск дашборд
```bash
poetry run python -m src.dashboard
```

#### Пересоздть контейнер, чтобы он подхватил новый порог ALERT_THRESHOLD
```bash
docker compose up -d --force-recreate analyzer
```
#### Очистить старые алерты
```bash
docker exec -it eth_analyzer_db psql -U eth_user -d eth_analyzer -c "TRUNCATE TABLE price_alerts;"
```



#### Устанавливаем веб-фреймворк fastapi и сервер uvicorn
```bash
poetry add fastapi uvicorn
```
#### Запускаем веб-сервер визуализации
```bash
poetry run python -m src.dashboard
```
#### Установливаем httpx в dev-зависимости
```bash
poetry add --group dev httpx
```


### Запуск и остановка с вебкой

---
Вариант 1. Гибридный запуск (рекомендуемый)

---
#### Запусти базу данных и анализатор цен в фоне
docker compose up -d
#### Запусти веб-сервер с графиками
poetry run python -m src.dashboard
#### Выводим в терминал журнал работы (логи) конкретного контейнера с именем analyzer в режиме реального времени
```bash
docker compose logs -f analyzer
```
#### Остановить Docker Compose и удалить контейнеры
```bash
docker compose down
```
---
Вариант 2. Полностью локальный запуск через Poetry (для отладки в PyCharm)

---
#### 1. Вкладка терминала 1 — запусти только базу PostgreSQL и анализатор
docker compose up -d db
poetry run python -m src.main
#### 2. Вкладка терминала 2 — запусти веб-сервер графиков
poetry run python -m src.dashboard
#### Остановка в обеих вкладках терминала нажми
Ctrl + C.
#### 2. Останови контейнер базы данных
docker compose down

#### Пересоздть контейнер, чтобы он подхватил новый порог ALERT_THRESHOLD
docker compose up -d --force-recreate analyzer
#### Очистить старые алерты
docker exec -it eth_analyzer_db psql -U eth_user -d eth_analyzer -c "TRUNCATE TABLE price_alerts;"