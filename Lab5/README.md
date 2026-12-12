# Розгортання програмної системи

Лабораторна робота № 5: розгортання серверної частини (код лабораторної роботи № 3 у
теці `Lab3/`) та взаємодія з нею IoT-клієнта (прошивка лабораторної роботи № 4 у теці
`Lab4/`). Код попередніх робіт не змінюється: образ API описано в цій теці.

## Склад

```
                 HTTPS :8443, HTTP :8080 (перенаправлення)
браузер, вузол  ─────────────►  proxy (nginx)  ──►  api (FastAPI)  ──►  db (PostgreSQL 16)
                                     ▲                   ▲
                       certs (openssl)            worker (фонова обробка)
```

| Сервіс | Образ | Призначення |
|---|---|---|
| `proxy` | `nginx:1.27-alpine` | єдина точка входу: HTTPS (TLS 1.2 і 1.3), перенаправлення HTTP→HTTPS, обмеження частоти запитів, заголовки безпеки |
| `certs` | `alpine/openssl:3.5.4` | локальний центр сертифікації та сертифікат сервера на 90 діб з автоматичним перевипуском за 30 діб до закінчення |
| `api` | `lozalab-api` (`deploy/api.Dockerfile`) | Web API; порт відкритий лише у внутрішній мережі Docker |
| `worker` | `lozalab-api` | агрегати, правила, завдання, щоденна резервна копія |
| `db` | `postgres:16` | база даних; порт не публікується |

Секрети (пароль бази даних і ключ підпису JWT) зберігаються лише в локальному файлі
`deploy/.env`, якого немає в репозиторії. Ключі й сертифікати лежать у `deploy/pki/`,
теж поза репозиторієм. Усі сервіси мають перевірку стану й перезапускаються після збою.

## Розгортання

Потрібен Docker Desktop. У PowerShell:

```powershell
cd Lab5\deploy
.\deploy.ps1
```

Сценарій під час першого запуску створює `.env` з випадковими секретами, збирає образ,
запускає сервіси й чекає, доки всі вони не стануть справними. API доступний за адресою
`https://localhost:8443/api/v1`, Swagger UI — `https://localhost:8443/docs`.

Сертифікат видано локальним центром сертифікації, тому браузер попередить про
незнайомого видавця. Щоб попередження зникло, імпортуйте `deploy/pki/ca.crt` у сховище
«Довірені кореневі центри сертифікації» Windows. У публічному розгортанні з доменом
сертифікат видав би Let's Encrypt.

Для порожньої бази можна завантажити демонстраційні дані:

```powershell
docker compose exec api python -m scripts.seed_demo
```

## Перенесення даних із попереднього сервера

Дані сервера лабораторної роботи № 3 (користувачі, вузли з їхніми ключами, вимірювання,
події, завдання) переносяться дампом PostgreSQL. Сервіси, що пишуть у базу, на цей час
зупиняються:

```powershell
docker compose stop api worker proxy
docker exec lab3-db-1 pg_dump -U vcms -d vcms -Fc -f /tmp/vcms.dump
docker cp lab3-db-1:/tmp/vcms.dump vcms.dump
docker cp vcms.dump lozalab-db-1:/tmp/vcms.dump
docker exec lozalab-db-1 pg_restore -U vcms -d vcms --clean --if-exists --no-owner /tmp/vcms.dump
docker compose up --detach --wait
Remove-Item vcms.dump
```

Фотографії лежать у томі `media` і, якщо вони є, копіюються так само через `docker cp`.
Відновлення через `POST /api/v1/admin/backups/{name}:restore` для цього не підходить: якщо
адміністратора, який виконує відновлення, немає в архіві, сервер повертає помилку 500.
У межах одного розгортання резервне копіювання й відновлення працюють.

## IoT-клієнт через HTTPS

Прошивка лабораторної роботи № 4 підтримує HTTPS із перевіркою сертифіката. У локальному
файлі `Lab4/firmware/include/provisioning.h` (його немає в репозиторії) задаються:

- `kServerUrl` — `https://host.wokwi.internal:8443`: шлюз Wokwi перенаправляє
  `host.wokwi.internal` на цей комп'ютер, а сертифікат сервера містить це ім'я;
- `kServerCaPem` — вміст `Lab5/deploy/pki/ca.crt` у вигляді рядка
  `R"PEM(-----BEGIN CERTIFICATE----- … -----END CERTIFICATE-----)PEM"`.

Після цього прошивку збирають (`pio run -e esp32dev` у `Lab4/firmware`) і запускають
симуляцію `Wokwi: Start Simulator`. Ключ пристрою не змінюється: він переноситься разом із
базою даних. Що вузол дістався саме до цього розгортання, видно з бази даних: порт API не
опублікований, тому нові записи вузла можуть прийти лише через HTTPS-проксі.

```powershell
docker compose exec db psql -U vcms -d vcms -c "select serial_number, last_seq_no, last_seen_at from sensor_nodes"
```

## Перевірка

`check.py` перевіряє розгорнуту систему ззовні, як її бачать браузер і сенсорний вузол
(лише стандартна бібліотека Python):

```powershell
python check.py
```

| Перевірка | Що означає PASS |
|---|---|
| TLS certificate | сертифікат довірений, містить імена `localhost` і `host.wokwi.internal` |
| TLS 1.2 for the node | працює TLS 1.2, який використовує ESP32 |
| TLS 1.1 refused | застарілу версію сервер відхиляє |
| HTTP redirected to HTTPS | `http://…:8080` перенаправляється на `https://…:8443` |
| health through the proxy | API й база даних працюють через проксі |
| security headers | є HSTS, `nosniff`, `X-Frame-Options`; версія nginx не розкривається |
| database not published | контейнер бази не публікує порт |
| login and data access | вхід демонстраційного користувача й читання даних |
| device key required | пакет вимірювань без ключа пристрою відхиляється (401) |
| login rate limit | серія неправильних входів отримує 429 |

Остання перевірка навмисно перевищує ліміт входів, тому наступну хвилину вхід з цього
комп'ютера відхиляється.

## Керування

| Дія | Команда (у теці `Lab5\deploy`) |
|---|---|
| стан сервісів | `docker compose ps` |
| журнали | `docker compose logs -f api proxy` |
| оновлення після зміни коду | `.\deploy.ps1` |
| зупинка без втрати даних | `docker compose down` |
