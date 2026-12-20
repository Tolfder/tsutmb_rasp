# Архитектура

## Поток данных

```text
опубликованные PDF и таблицы ТГУ
        -> однократный сбор
        -> разбор и отчёт качества
        -> нормализованные записи расписания
        -> API
        -> React-экраны
```

Парсер не должен молча исправлять неоднозначные ячейки. Бэкенд получает только подготовленные записи и отдаёт отчёт о пропусках отдельным ответом для QA.

Серверная часть находится в одном каталоге `/backend`. Парсер, API, доменная модель и доступ к БД разделяются вложенными пакетами, но собираются и тестируются как единое приложение. Docker Compose и настройки развёртывания находятся в корне проекта.

## Сущности

- `source_file` — исходный PDF, URL, факультет, checksum и статус обработки.
- `schedule_cell` — напечатанная ячейка и результат разбора.
- `lesson` — занятие с группой, подгруппой, предметом, видом, преподавателем, аудиторией и половиной недели.
- `week_interval` — опубликованный интервал с понедельника по воскресенье и его чётность.
- `room` — исходный код аудитории, корпус и адрес.
- `bell_schedule` — время семи пар.

## Модуль парсинга (`/backend/parser`)

### Выбор инструмента извлечения PDF

После проверки исходных PDF обоих факультетов института экономики, информационных технологий и креативных индустрий (ФМКиКИ и ФИТиЭ) выбран `PyMuPDF` (`pymupdf`):

- корректно читает повёрнутые вертикальные заголовки дней недели и дат в левой колонке (без разворота текста задом наперёд);
- извлекает геометрию объединённых ячеек и подгрупповых колонок через `page.find_tables()`;
- обрабатывает многостраничные PDF (17–21 страница на группу) существенно быстрее `pdfplumber` и поставляется с типизацией `py.typed`.

### Размещение локальных данных

Исходные файлы и подготовленные результаты хранятся в `/data` и не перечитываются с сайта ТГУ во время пользовательских запросов:

- `data/raw/pdfs/` — скачанные без изменения PDF очных групп института;
- `data/raw/pages/` — сохранённые HTML-снимки страниц расписания, сетки недель (института и других подразделений университета для сверки), звонков и корпусов;
- `data/processed/source_files.json` — метаданные всех обнаруженных очных PDF (`collected_at`, `source_url`, `local_filename`, `status`, `sha256`, `page_count`);
- `data/processed/rejected_files.json` — отдельный список «файл не взят» для битых, не открывшихся и не содержащих текстового слоя PDF;
- `data/processed/week_grid.json` — опубликованная сетка недель института (`odd` для числителя, `even` для знаменателя), аномалии исходной таблицы и список расхождений с сетками других подразделений ТГУ;
- `data/processed/bell_schedule.json` — 7 пар звонков высшего образования;
- `data/processed/buildings.json` — таблица корпусов и адресов университета;
- `data/processed/groups.json` — сводный перечень очных групп института с факультетом, уровнем обучения и ссылкой на исходный PDF;
- `data/processed/lessons.json` — нормализованные записи занятий без отложенных ячеек;
- `data/processed/qa_report.json` — отчёт для QA и преподавателя с отложенными спорными и нечитаемыми ячейками отдельно от списка «файл не взят»;
- `data/processed/summary.json` — итоговая сводка прогона парсера.

### Правила нормализации и откладывания

- В рабочую сетку попадает только сетка недель института; воскресенье закрывает текущий интервал; для дат вне опубликованных интервалов возвращается статус `undefined` («неделя не определена»).
- Пары с номером вне диапазона `1–7` откладываются в отчёт QA без подстановки времени.
- Код аудитории нормализуется без учёта пробелов и дефисов (`501 - К9` и `501-К9` совпадают); код вида `К9` сопоставляется с `№ 9` таблицы корпусов; при пустом адресе в строке таблицы указывается «адрес на сайте корпусов не найден»; если номер корпуса отсутствует в таблице, сохраняется исходный текст кода без подстановки корпуса.
- Спорные ячейки (слэш внутри названия предмета, две дроби, подгруппа смешанная с дробью, нечитаемый текст) попадают только в `qa_report.json` и не попадают в `lessons.json`.

## Схема БД (PostgreSQL)

Таблицы создаются по моделям `backend/storage/models.py`:

- `source_files` — метаданные PDF: `file_id` (PK), `faculty`, `faculty_slug`, `education_level`, `group_code`, `source_url`, `local_filename`, `collected_at`, `status`, `error_reason`, `sha256`, `file_size_bytes`, `page_count`.
- `groups` — очные группы: `group_code` (PK), `faculty`, `faculty_slug`, `education_level`, `source_file_id` (FK), `source_url`, `lessons_count`, `deferred_cells_count`.
- `lessons` — занятия: `lesson_id` (PK), `source_file_id` (FK), `source_url`, `faculty`, `education_level`, `group_code` (FK), `day_of_week`, `weekday_index`, `lesson_date`, `week_parity` (`odd`/`even`/`both`), `pair_number`, `start_time`, `end_time`, `subject`, `lesson_type`, `teacher`, `subgroup`, `room_raw_code`, `room_normalized_code`, `room_number`, `building_number`, `building_label`, `building_address`, `address_status`, `building_matched`, `raw_cell_text`.
- `week_intervals` — опубликованная сетка недель института: `id` (PK), `start_date`, `end_date`, `parity` (`odd`/`even`), `raw_text`, `source_url`.
- `bell_slots` — 7 пар звонков: `pair_number` (PK), `start_time`, `end_time`, `raw_text`.
- `buildings` — корпуса и адреса: `building_number` (PK), `label`, `address`, `address_status`, `department_name`, `raw_building`, `raw_address`.
- `deferred_cells` — отложенные спорные и нечитаемые ячейки: `id` (PK), `source_file_id`, `source_url`, `faculty`, `group_code`, `page_number`, `row_index`, `day_of_week`, `lesson_date`, `pair_number_raw`, `raw_text`, `raw_room`, `reason`, `details`.
- `rejected_files` — список «файл не взят»: `file_id` (PK), `faculty`, `group_code`, `source_url`, `local_filename`, `collected_at`, `status`, `reason`, `sha256`.

Индексы: `lessons(group_code, weekday_index, week_parity)`, `lessons(subject)`, `lessons(teacher)`, `lessons(room_normalized_code)`, `lessons(room_number)`.

## Контракт API

Базовый URL: `http://<host>:8000`. Формат: JSON, UTF-8. Даты — `YYYY-MM-DD`, время — `HH:MM`. Ошибки: `{"detail": "..."}` с кодами 404 (не найдено) и 422 (неверный параметр).

### GET /health

Проверка состояния.

200: `{"status": "ok"}`

### GET /groups

Список очных групп института с факультетом и ссылкой на исходный PDF.

200: массив объектов
```json
[
  {
    "group_code": "0401/1003",
    "faculty": "Факультет информационных технологий и экономики",
    "faculty_slug": "fakultet-informatsionnykh-tekhnologiy-i-ekonomiki",
    "education_level": "БАКАЛАВРИАТ, СПЕЦИАЛИТЕТ",
    "source_url": "https://tsutmb.ru/files/FITE/.../0401-1003.pdf",
    "lessons_count": 619,
    "deferred_cells_count": 2
  }
]
```
### GET /groups/{group_code}

Экран группы: обе половины ячейки (чётная и нечётная неделя), все подгруппы, ссылка на исходный файл.

404: группа не найдена.

200:
```json
{
  "group_code": "0401/1003",
  "faculty": "Факультет информационных технологий и экономики",
  "source_url": "https://tsutmb.ru/files/FITE/.../0401-1003.pdf",
  "cells": [
    {
      "weekday_index": 1,
      "day_of_week": "Понедельник",
      "pair_number": 1,
      "odd": {
        "subject": "Язык эффективной коммуникации",
        "lesson_type": "Лекции",
        "teacher": "Доцент, к.н., Косенкова И. А.",
        "subgroup": null,
        "room": {
          "raw_code": "308 - К4",
          "normalized_code": "308к4",
          "room_number": "308",
          "building_number": 4,
          "building_label": "№ 4",
          "building_address": "ул. Советская, д.6",
          "address_status": "found",
          "building_matched": true
        }
      },
      "even": null,
      "both": null
    }
  ]
} 
```
Поля `odd`, `even`, `both` равны `null`, если в этой половине занятия нет. `both` — занятие каждую неделю. Фильтра по одной подгруппе нет.

### GET /groups/{group_code}/day

Экран дня и недели: выбранный день, следующий день и неделя понедельник–суббота.

Query:
- `date_str` — дата `YYYY-MM-DD`; если не указана — сегодня.

404: группа не найдена.
422: неверная дата.

200:
```json
{
  "group_code": "0401/1003",
  "faculty": "Факультет информационных технологий и экономики",
  "source_url": "https://tsutmb.ru/files/FITE/.../0401-1003.pdf",
  "selected_date": "2026-11-10",
  "parity": "even",
  "parity_label": "чётная неделя",
  "today": {
    "date": "2026-11-10",
    "weekday_index": 2,
    "day_of_week": "Вторник",
    "parity": "even",
    "parity_label": "чётная неделя",
    "lessons": [
      {
        "lesson_id": "…",
        "day_of_week": "Вторник",
        "weekday_index": 2,
        "week_parity": "both",
        "pair_number": 1,
        "start_time": "09:00",
        "end_time": "10:30",
        "subject": "История России",
        "lesson_type": "Практ. раб.",
        "teacher": "Доцент, к.н., Топильский А. Г.",
        "subgroup": null,
        "room": {
          "raw_code": "417 - К4",
          "normalized_code": "417к4",
          "room_number": "417",
          "building_number": 4,
          "building_label": "№ 4",
          "building_address": "ул. Советская, д.6",
          "address_status": "found",
          "building_matched": true
        }
      }
    ],
    "note": null
  },
  "tomorrow": { "…": "DayOut" },
  "week": [ "6 элементов: понедельник–суббота" ]
}
```

Правила:
- `parity` — `"odd"` / `"even"` / `null`; `parity_label` — `"нечётная неделя"` / `"чётная неделя"` / `"неделя не определена"`.
- В каждый день попадает только половина ячейки, идущая на неделе этой даты (`odd`/`even` + `both`).
- `tomorrow` после субботы или воскресенья — понедельник следующей недели со своей чётностью.
- Воскресенье — `lessons: []`, `note: "пар нет"`, `parity` по интервалу (воскресенье закрывает интервал).
- Дата вне сетки — `parity: null`, `parity_label: "неделя не определена"`, половину ячейки не выбираем, `lessons: []`.
- `note`: `null` | `"пар нет"` | `"две пары в одно время"`. Подпись `"две пары в одно время"` ставится только если после выбора половины ячейки у одной группы в одном слоте стоят два занятия, не разведённые по подгруппам.
- `week` — всегда понедельник–суббота недели выбранной даты (6 элементов).

### GET /search

Поиск по всему институту по одному выбранному полю.

Query:
- `field` — `subject` | `teacher` | `room`;
- `q` — подстрока; пустой `q` даёт пустой список.

200:
```json
{
  "field": "subject",
  "query": "программирование",
  "results": [
    {
      "group_code": "0401/1003",
      "day_of_week": "Понедельник",
      "weekday_index": 1,
      "week_parity": "both",
      "pair_number": 2,
      "start_time": "10:40",
      "end_time": "12:10",
      "subject": "Программирование на языке Python",
      "teacher": "Доцент, д.н., Шестаков К. В.",
      "room_raw_code": "412 - К4"
    }
  ]
}
```
Совпадение — часть напечатанного текста в любом месте поля без учёта регистра. При пустом запросе или отсутствии совпадений — `results: []`.

### GET /rooms/occupancy

Занятость аудитории на выбранную дату.

Query:
- `code` — код аудитории из файла (пробел и дефис не различаются: `501 - К9` и `501-К9`);
- `date_str` — дата `YYYY-MM-DD`; если не указана — сегодня.

422: неверная дата.

200:
```json
{
  "input": "501 - К9",
  "normalized": "501К9",
  "matches": [
    {
      "room_normalized_code": "501К9",
      "building_number": 9,
      "building_label": "№ 9",
      "building_address": "ул. Советская, д.181и",
      "address_status": "found",
      "lessons": [
        {
          "group_code": "0401/1003",
          "pair_number": 2,
          "start_time": "10:40",
          "end_time": "12:10",
          "subject": "Программирование"
        }
      ]
    }
  ]
}
```
Правила:
- при вводе только номера аудитории (`501`) возвращаются совпадения по всем корпусам, где есть этот номер;
- при полном коде — совпадение по нормализованному коду аудитории и корпуса;
- нет совпадений — `matches: []`;
- воскресенье или дата вне сетки — `matches: []`.

### GET /qa/report

Отчёт для QA и преподавателя: отложенные ячейки отдельно от списка «файл не взят».

200:
```json
{
  "rejected_files_count": 0,
  "deferred_cells_count": 230,
  "deferred_by_reason": {
    "pair_number_out_of_range": 20,
    "slash_in_subject": 32,
    "two_fractions": 6,
    "unknown_pair_number": 11,
    "unreadable_text": 161
  },
  "deferred_cells": [ "…" ],
  "rejected_files": [ "…" ]
}
```
Отложенные ячейки и список «файл не взят» не попадают в `/groups/{group_code}/day`, `/search` и `/rooms/occupancy`.

### GET /calendar

Календарь на диапазон дат с подписью чётности недели.

Query:
- `from_date` — `YYYY-MM-DD`;
- `to_date` — `YYYY-MM-DD`.

422: неверная дата или `to_date` раньше `from_date`.

200:
```json
[
  {
    "date": "2026-11-01",
    "weekday_index": 7,
    "parity": "odd",
    "parity_label": "нечётная неделя"
  }
]
```
Для дат вне сетки — `parity: null`, `parity_label: "неделя не определена"`.