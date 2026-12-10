# Ventry — карта репозитория

Корпоративный сайт, Delivery и Android-приложение администратора. Карта охватывает основные точки входа ветки `main`.

## Где искать по задаче

| Задача | С чего начать |
|---|---|
| Публичный сайт и навигация | [company/](frontend/company) → [site/](site) → [navigation.json](data/navigation.json) → [build-navigation.py](tools/build-navigation.py) |
| Демо «Расчёта» | [raschet/](site/raschet) → [raschet-export.mjs](tests/raschet-export.mjs) |
| Сервер общей книги | [service/](delivery/service) → [shared-book/](delivery/shared-book) → [tests/](delivery/tests) → [RASCHET-SHARED-BOOK.md](docs/RASCHET-SHARED-BOOK.md) |
| Администратор и состояние поставки | [admin-android/](admin-android) → [VENTRY-ADMIN-ANDROID.md](docs/VENTRY-ADMIN-ANDROID.md) → [ECOSYSTEM-STATUS.md](docs/ECOSYSTEM-STATUS.md) |

## Дерево ключевых файлов

- [.github/workflows/](.github/workflows)
- [admin-android/](admin-android)
- [data/navigation.json](data/navigation.json)
- [delivery/](delivery)
  - [service/](delivery/service)
  - [shared-book/](delivery/shared-book)
  - [tests/](delivery/tests)
- [docs/](docs)
  - [ECOSYSTEM-STATUS.md](docs/ECOSYSTEM-STATUS.md)
  - [RASCHET-SHARED-BOOK.md](docs/RASCHET-SHARED-BOOK.md)
  - [VENTRY-ADMIN-ANDROID.md](docs/VENTRY-ADMIN-ANDROID.md)
- [frontend/company/](frontend/company)
- [PROJECT.md](PROJECT.md)
- [README.md](README.md)
- [site/](site)
  - [raschet/](site/raschet)
- [tests/raschet-export.mjs](tests/raschet-export.mjs)
- [tools/build-navigation.py](tools/build-navigation.py)

## Как продолжить работу

Чтобы посмотреть остальные отслеживаемые файлы выбранной части проекта, выполните из корня:

```sh
git ls-files -- frontend
```

Структура сверена с коммитом `043f83ac50f0`. При продолжении в другой ревизии проверьте, какие пути добавились, исчезли или переехали:

```sh
git diff --name-status --diff-filter=ADR -M 043f83ac50f0 HEAD
```

При переносе указанного файла или появлении нового основного модуля обновите его маршрут в этой карте вместе с изменением.
