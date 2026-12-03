# Установка и запуск «Чудо Обувь»

Для сдачи ПП.02 используйте PostgreSQL. Сервер можно запустить через Docker Compose или подключить уже установленный PostgreSQL. Если нужно только посмотреть интерфейс, доступен отдельный режим SQLite.

## 1. Подготовьте Python

Понадобится компьютер с графическим интерфейсом и Python версии 3.10 или выше. Для установки подойдёт Python 3.12. Распакуйте архив целиком и откройте терминал в папке, где лежит `requirements.txt`. Все команды ниже выполняются из этой папки.

**Windows · PowerShell**

```powershell
py -3 --version
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Если PowerShell не находит `py`, попробуйте `python` вместо `py -3`. Виртуальное окружение активировать не требуется.

**Linux и macOS**

```sh
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

В Ubuntu и Debian для создания окружения может понадобиться пакет `python3-venv`.

## 2. Настройте подключение к PostgreSQL

Для нового сервера Docker придумайте пароль и сохраните его в менеджере паролей. Для уже установленного сервера введите пароль существующей роли PostgreSQL. Команды запросят его без отображения на экране. В файлы проекта пароль записывать не нужно.

**Windows · PowerShell**

```powershell
$env:PGHOST = "127.0.0.1"
$env:PGPORT = "5432"
$env:PGDATABASE = "chudo_obuv"
$env:PGUSER = "postgres"
$secret = Read-Host "Пароль PostgreSQL" -AsSecureString
$env:PGPASSWORD = [System.Net.NetworkCredential]::new("", $secret).Password
```

**Linux и macOS**

```sh
export PGHOST=127.0.0.1
export PGPORT=5432
export PGDATABASE=chudo_obuv
export PGUSER=postgres
PGPASSWORD=$(.venv/bin/python -c 'import getpass
print(getpass.getpass("Пароль PostgreSQL: "))')
export PGPASSWORD
```

При необходимости укажите свои порт, базу и роль. Приложение по умолчанию использует `localhost`, порт `5432`, базу `chudo_obuv` и роль `postgres`. В примерах задан адрес `127.0.0.1`, на котором доступен локальный контейнер. Для работы в новом терминале повторите этот шаг.

## 3. Подготовьте базу одним из двух способов

### Вариант А. Docker Compose

Запустите Docker Desktop или Docker Engine с Docker Compose v2. В том же терминале выполните команду, одинаковую для Windows, Linux и macOS.

```sh
docker compose up -d --wait db
```

При первом запуске на пустом томе сервер сам создаёт базу и выполняет `db/init.sql`. Когда сервер будет готов, перейдите к шагу 4. Ключ `--init` в этом варианте не нужен.

Данные сохраняются в томе `pg_data`. Для остановки выполните `docker compose stop db`. Для следующего запуска повторите шаг 2 с прежним паролем и команду `docker compose up -d --wait db`. Изменение `PGPASSWORD` в терминале не меняет пароль уже созданной роли.

Если порт 5432 занят, задайте в шаге 2 порт 55432. Команда `docker compose logs db` покажет причину ошибки запуска. Том с заказами не удаляйте.

### Вариант Б. Установленный PostgreSQL

Запустите службу PostgreSQL. В pgAdmin подключитесь к служебной базе `postgres`, откройте Query Tool и выполните команду от имени роли с правом создавать базы.

```sql
CREATE DATABASE chudo_obuv WITH ENCODING 'UTF8' TEMPLATE template0;
```

Если используете другое имя базы, замените `chudo_obuv` здесь и в шаге 2. Роль из `PGUSER` должна иметь права на создание таблиц в этой базе. Для практики выделите отдельную пустую базу.

**Один раз** выполните команду для своей системы. Она создаст таблицы и загрузит тестовые данные из `db/init.sql`.

| Система | Инициализация |
| --- | --- |
| Windows · PowerShell | `.\.venv\Scripts\python.exe -m src --init` |
| Linux и macOS | `.venv/bin/python -m src --init` |

Если скрипт уже выполнен вручную в pgAdmin, пропустите инициализацию.

## 4. Откройте приложение

| Система | Обычный запуск |
| --- | --- |
| Windows · PowerShell | `.\.venv\Scripts\python.exe -m src` |
| Linux и macOS | `.venv/bin/python -m src` |

При входе в приложение укажите логин `admin`, `manager` или `user`. Пароль PostgreSQL нужен только для соединения программы с сервером. После работы закройте терминал, чтобы завершить сеанс с заданными переменными.

## Просмотр без сервера

После шага 1 запустите приложение с ключом `--offline`.

| Система | Запуск с SQLite |
| --- | --- |
| Windows · PowerShell | `.\.venv\Scripts\python.exe -m src --offline` |
| Linux и macOS | `.venv/bin/python -m src --offline` |

При первом запуске создаётся файл `data/local.sqlite3`. Повторный запуск использует этот же файл. SQLite и PostgreSQL хранят заказы независимо.

## Проверка на PostgreSQL

После шагов 1–3 можно запустить тесты в том же терминале. Нужны права создавать схемы в выбранной учебной базе. Тесты хранилища работают в отдельных временных схемах.

**Windows · PowerShell**

```powershell
$env:CHUDO_TEST_POSTGRES = "1"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Remove-Item Env:CHUDO_TEST_POSTGRES
```

**Linux и macOS**

```sh
CHUDO_TEST_POSTGRES=1 .venv/bin/python -m unittest discover -s tests -v
```

Без переменной `CHUDO_TEST_POSTGRES` тесты хранилища используют временную SQLite. При загрузке проекта на GitHub включите в репозиторий папку `.github`. Если GitHub Actions разрешены, результаты проверки обеих СУБД появятся на вкладке **Actions**.
