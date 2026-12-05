# Student Planner API

Учебный API для личного расписания и задач. Пользователи регистрируются, входят по JWT и управляют своими задачами. Из внешних источников можно импортировать праздники, погодные напоминания и новости.

**Стек:** Python 3.10+, FastAPI, MongoDB, Motor, Pydantic, HTTPX.

## Запуск

Нужны Python и доступная MongoDB. Для локального запуска базы можно использовать Docker:

```powershell
docker run --name student-planner-mongo -d -p 127.0.0.1:27017:27017 -v student-planner-data:/data/db mongo:7
```

В PowerShell из корня проекта:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item example.env .env
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

Запиши сгенерированное значение в `JWT_SECRET` в файле `.env`. Если MongoDB запущена на другом адресе, укажи его в `MONGO_DSN`. Затем запусти API:

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.app.main:app --reload
```

Открой [Swagger UI](http://127.0.0.1:8000/docs). Создай пользователя через `POST /auth/register`, войди через `POST /auth/jwt/login` и вставь `access_token` в **Authorize**. В форме входа поле `username` принимает email.

## API

| Метод | Путь | Назначение |
| --- | --- | --- |
| POST | `/auth/register` | Регистрация |
| POST | `/auth/jwt/login` | Получить JWT |
| GET, POST | `/tasks` | Список и создание задач |
| GET, PATCH, DELETE | `/tasks/{task_id}` | Просмотр, изменение и удаление задачи |
| POST | `/import/nager` | Праздники по стране и году из Nager.Date |
| POST | `/import/weather` | Напоминания по прогнозу Open-Meteo |
| POST | `/import/news` | Новости по запросу из Spaceflight News API |

Список задач поддерживает фильтры `date`, `type` и поиск по заголовку `q`. Импорт повторно пропускает записи с уже сохранённым идентификатором источника того же пользователя.

## Тесты

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Тесты API используют репозитории в памяти и подменяют ответы внешних сервисов. Для их запуска не нужна отдельная MongoDB.
