# Ventry — единое актуальное состояние
Снимок 01.12.2026. Для продолжения сверить `main`, рабочий PR, CI его SHA и фактически поставленную версию нужного компонента. Обновлять только изменившиеся факты. Этот документ ведёт общую очередь работ.

## Архитектура
| Компонент | Источник истины | Назначение |
|---|---|---|
| Сайт | site/, deploy/Caddyfile, compose.yaml | Корпоративный каталог, вымышленное демо |
| Delivery | delivery/service, migrations 001–007, deploy, public | Rust/Axum, PostgreSQL, Go gateway, выдача APK, Ed25519 лицензии, зашифрованные копии |
| Admin | Исходники `0.9.0-alpha.1` / 9, #102 merge `97259dfc`, [PR staging CI](https://github.com/lolokeksu09/Ventry/actions/runs/46153374616) success, staging artifact `15266926265`; job owner-signed skipped | Реальный restricted SSH / приватный HTTPS, owner-signed APK, совместимость фактического API и физическая приёмка отдельно; прежний staging не коммерческий выпуск |
| Расчёт | [dolg-book](https://github.com/lolokeksu09/dolg-book), android/, rust-core/ | Offline-first SQLite, Java/Kotlin/Compose, частичная MVVM, Rust JNI release |
| История | dolg-book/dist, server, deploy, Amvera | Прототипы; не действующая общая книга, не Delivery |

Публичное лицензирование: license.ventrylab.top → Caddy сайта → ventry-delivery-public → Go gateway → private TLS edge → loopback Rust API → PostgreSQL. Admin: отдельный private TLS/WireGuard, порт 18443. Private download 18444. Public download и admin закрыты Caddy. Delivery state /opt/ventry-delivery-state. Site deploy не обновляет Delivery.

## Подтверждённое состояние
| Компонент | Доказательство | Остаток |
|---|---|---|
| Ventry main | `10f7ea35bb6626f37edf8c7582f02ae40a5b2d0c` (#48, на момент сверки V-08), [production CI](https://github.com/lolokeksu09/Ventry/actions/runs/46630445482) 3/3 PASS | Delivery и Admin развёртываются отдельно |
| Production сайта | `10f7ea35bb6626f37edf8c7582f02ae40a5b2d0c` — [production deploy](https://github.com/lolokeksu09/Ventry/actions/runs/46630445482) 01.12.2026 10:54 UTC PASS: restricted V2, VENTRY_DEPLOY_OK, точное сравнение version.json и assets, LICENSE_PUBLIC_HTTPS_OK | Реальное восстановление резервов VDS отдельно |
| Delivery VDS | Владелец подтвердил schema cloud_backup, DELIVERY_CLOUD_PRIVATE_READY, DELIVERY_PRIVATE_TLS_STAGING_OK, DELIVERY_PUBLIC_CLOUD_GATEWAY_READY; синтетические POST 404 activation_unavailable / backup_unavailable | Не новая SSH-проверка; реальная авторизация и запись не приняты |
| Расчёт main | `963c22079775a13dbd17fcab3237a968dafd3b3c`, профиль `0.31.0-beta.11` / 46 | Подписанный артефакт code46 не подтверждён этой сверкой; физическая приёмка отдельно |
| Единый подписанный кандидат «Расчёта» | `0.31.0-beta.10` / `45`, revision `0b56d0d1fbec1665b2e50814332ae0c77131e6d3`, [signed CI](https://github.com/lolokeksu09/dolg-book/actions/runs/46182208794) success, [ZIP](https://github.com/lolokeksu09/dolg-book/actions/runs/46182208794/artifacts/15278445452) | 01.12 независимо скачан и проверен ZIP/APK SHA-256, сертификат в V2 и RSA-SHA256 подпись/хэш содержимого; детали V-08 ниже. Физическая приёмка и active APK отдельно |
| Зарегистрированная выдача | delivery/service/release.json: code35 0.30.0-beta.1, sha 02ae25ba938e103574ce2b5234a292b5787fc22e382797e228f4f30abeb2d8dc | Старый нелицензируемый RC; фактический mount отдельно проверить; не продавать как licensed |
| Витрина релизов | #99 обновил проверенный снимок до публичного `0.30.0-beta.1-rc.1`; [visual QA](https://github.com/lolokeksu09/Ventry/actions/runs/46142738858) success и production deploy выше | Остальные E-06 UX/справка/доступность независимо |
| Admin | `0.8.0-alpha.1`, #95, [main CI](https://github.com/lolokeksu09/Ventry/actions/runs/46146951636) success; [staging ZIP](https://github.com/lolokeksu09/Ventry/actions/runs/46146951636/artifacts/15264147104) до 12.12.2026 15:58 МСК | Staging package dev.ventry.admin.staging, debug signer; сначала rollout API; физическая приёмка отдельно |

## Единый план
| ID | Приоритет | Следующее действие | Критерий |
|---|---|---|---|
| E-01 | P0 | Код переключения active APK/manifest с журналом и откатом слит #100; [изолированная проверка](https://github.com/lolokeksu09/Ventry/actions/runs/46143191717) success. Осталось испытание двух реальных подписанных APK и owner-run rollout | Изолированный тест смены, сбоя, возврата; старые grant не подменяют новую версию |
| E-02 | P0 | Принять единый подписанный APK с локальной книгой и облаком | Точный SHA и подпись, физическое обновление, активация, истечение, перенос, восстановление, JobScheduler после перезагрузки |
| E-03 | P0 | Обновление Delivery #95/#100 и Admin | Postmerge CI success; owner-run rollout, private TLS, внешний HTTPS, Admin совместимость остаются |
| E-04 | P0 | Сроки хранения и удаление, перенос после истечения, защищённая копия вне VDS, коммерческая приёмка | Решение владельца, ёмкость, [приёмка восстановления Delivery](DELIVERY-RECOVERY.md), правовая проверка фактических потоков и оплаты, отдельное включение выдачи |
| E-05 | P1 | Разделить MainActivity и состояние; точная причина превышения лимита автокопии реализована #37, физическая проверка в E-02 | Проверки lifecycle и SAF. На книге сверх облачного лимита предыдущая копия сохраняется, интерфейс сообщает причину и предлагает экспорт JSON |
| E-06 | P1 | Сайт: согласованность, доступность, актуальные релизы и справка, производительность | Проверенный снимок релизов, реальные действия в браузере, снимки, Lighthouse точной ревизии |
| E-07 | P2 | Общая книга/сотрудники | Отдельный утверждённый контракт: tenant isolation, роли, журнал, idempotency, offline conflicts |

E-01/E-02 независимы до поставки; E-03 после CI; E-04 блокирует коммерческую выдачу. E-05/E-06 независимы. E-07 не означает подключение старого server pilot к реальным данным.

## E-06 — масштабная модернизация сайта Ventry (01.12.2026)

Аудит исходников `29c55469dbb530cbed24d2d82891683225b616cb` и ранее выполненных проверок. Этот раздел детализирует E-06 и координирует E-01–E-04, не создавая независимого roadmap. Issues содержат исполняемые критерии и зависимости.

### Подтверждённые результаты и остаток

- [Lighthouse 28.11](https://github.com/lolokeksu09/Ventry/actions/runs/46142738861): mobile performance/CLS: главная 99/0.0174, продукт 99/0, docs 90/0.1868, demo 82/0.2878, contact 81/0.3925. Автоматические accessibility/SEO проверки успешны; performance gate не блокирует плохой CLS. Причина смещений ещё не установлена. Лабораторные метрики не являются полевыми CWV.
- [Visual QA 28.11](https://github.com/lolokeksu09/Ventry/actions/runs/46142738858): PASS 14 маршрутов, 13 корпоративных страниц, 9 viewport, 24 записи discovery, resource budgets; browser сценарии, focus, clipboard, no-JS. Артефакты скриншотов не просмотрены вручную. Полная визуальная/WCAG приёмка не завершена.
- [Public HTTPS 29.11](https://github.com/lolokeksu09/Ventry/actions/runs/46264234579): 5/5, healthz 200 ok, version.json 200 с SHA `97259dfc6c8f597f65fee59c9835f1980dbbba2a`, корень license API ожидаемо 404, два engineering endpoint 200. Историческое наблюдение внешнего runner, не текущее состояние VDS.
- В `main` витрина 0.30.0-beta.1 RC1; docs явно привязаны к 0.29.0-beta.1 RC2; галерея от 25.11.2026. Согласовать статусы публичного релиза, кандидата, физической приёмки и active Delivery; не объявлять неподтверждённые возможности.
- `site/company-nav.js` совмещает навигацию, email и форму обращения; `site/raschet/app.js` содержит значительный слой событий и отрисовки. Проверить реальные границы ответственности, не переписывать существующие ledger/history/analytics модули без причины.
- Caddy/Compose: строгий CSP, allowlist, ограничения размеров запросов, read-only, ограниченные capabilities. Полный runtime-аудит Delivery, Admin, VDS, recovery и ручная проверка UI не выполнены. `/privacy/` оставляет открытые вопросы идентификации оператора, хранения и фактических потоков данных; коммерческий gate сохраняется.

### Последовательность крупных патчей

| ID | Приоритет | Issue | Этап / приёмка | Зависимости |
|---|---|---|---|---|
| V-01 | P1 | [#107](https://github.com/lolokeksu09/Ventry/issues/107) | Код слит [#115](https://github.com/lolokeksu09/Ventry/pull/115) (`82965ea`), [Lighthouse](https://github.com/lolokeksu09/Ventry/actions/runs/46517633418): все 5 мобильных gates PASS, CLS 0 на contact/docs/demo; 3/3 workflow PASS | Production SHA и ручная приёмка отдельно |
| V-02 | P1 | [#108](https://github.com/lolokeksu09/Ventry/issues/108) | Слит [#116](https://github.com/lolokeksu09/Ventry/pull/116) (`2edcfc8`), [Lighthouse](https://github.com/lolokeksu09/Ventry/actions/runs/46587884838) 5/5 mobile gates, demo 98/CLS 0, все 3 workflow PASS | Production SHA отдельно |
| V-03 | P1 | [#109](https://github.com/lolokeksu09/Ventry/issues/109) | Слит [#117](https://github.com/lolokeksu09/Ventry/pull/117) (`95f51cc`); [visual QA](https://github.com/lolokeksu09/Ventry/actions/runs/46590350482) 9 viewport, matched 390/1440 screenshots просмотрены; [Lighthouse](https://github.com/lolokeksu09/Ventry/actions/runs/46590350757) 5/5 mobile gates PASS | Production, физическое устройство и screen reader отдельно |
| V-04 | P1 | [#110](https://github.com/lolokeksu09/Ventry/issues/110) | Слит [#118](https://github.com/lolokeksu09/Ventry/pull/118) (`06f0992`), 4/4 CI PASS, 7 catalog/9 release tests, 8 reviewed fragments, 5/5 mobile gates | Production и физическая приёмка отдельно |
| V-05 | P1 | [#111](https://github.com/lolokeksu09/Ventry/issues/111) | Слит [#119](https://github.com/lolokeksu09/Ventry/pull/119) (`c20630a`), 3/3 CI PASS, 3 новых теста, 9 viewport, demo 97/CLS 0 | Production отдельно |
| V-06 | P2 | [#112](https://github.com/lolokeksu09/Ventry/issues/112) | Слит [#120](https://github.com/lolokeksu09/Ventry/pull/120) (`0acd8db`), 3/3 CI PASS, 27 discovery entries, 5/5 mobile gates | Production отдельно |
| V-07 | P0 | [#113](https://github.com/lolokeksu09/Ventry/issues/113) | Реализация слита #53 (`447a40b`) и #48 (`10f7ea35`); точный [main CI](https://github.com/lolokeksu09/Ventry/actions/runs/46630445482) 3/3, production smoke PASS, isolated rollback/volume/neighbor/recovery guard PASS | Реальное восстановление вне VDS и эксплуатационные ресурсы NOT RUN |
| V-08 | P0 | [#114](https://github.com/lolokeksu09/Ventry/issues/114) | Проверка кандидата и координация E-01–E-04, #75/#82/#89/#92/#94; матрица допуска ниже | NOT READY; физическая приёмка, rollout, recovery и решение владельца |

V-01–V-06 реализованы и опубликованы; V-07 реализация опубликована, эксплуатационная приёмка восстановления остаётся. V-08 в работе; коммерческий допуск не получен. P0 можно выполнять независимо, коммерческая выдача заблокирована до отдельной приёмки и решения владельца. Сначала функциональность, затем дизайн/UX; сохранять существующий стек HTML/CSS/JS, Caddy, Docker, публичные маршруты, изоляцию демо, CSP и генераторы.

Контракт продукта V-04 (слит после CI): `data/projects.json` содержит reviewed evidence (baseline инструкции, minSdk, дата снимков, доказанный signed candidate, закрытые статусы). `tools/build-catalog.py --write` генерирует восемь фрагментов карточки, docs, support, releases; `--check` и тесты fail closed. Публичная история по-прежнему принадлежит `data/raschet-releases.json` и `tools/sync-releases.py`. Кандидат не означает физическую приёмку или действующую выдачу. Не публиковать пути к APK, внутренние SHA или ссылки на приватные артефакты на сайте. Владелец отдельно утверждает изменение availability.

V-05 (слит после CI): единый cent-based preview/submit в ledger; ограничение 30 клиентов/100 операций сохранено; счётчик остатка лимитов, быстрые действия показывают остатки, поиск клиентов обновляет только список, отмена вложенной операции возвращает карточку. Общий localDay для истории, календаря, месячных оплат; не читать и не изменять legacy storage в сценариях демо. Приёмка после CI конкретного head.

Контракт frontend V-02 (слит после CI): `frontend/company/` — ранний bootstrap, навигация, копирование адреса, модель и контроллер обращения; `frontend/resources/` — share, gallery, knowledge, availability. `tools/build-frontend.py` детерминированно генерирует прежние classic entrypoints `site/company-nav.js`, `site/app.js`; редактировать исходники, затем выполнить генератор и `--check`. Сохраняются синхронный shell bootstrap, defer ресурса, отсутствие новых сетевых запросов для корпоративных страниц. Демо: `demo-export.js`, `legacy-export.js`, `statistics-view.js` — отдельные native modules, single ledger state в `app.js`, существующая analytics/ledger логика без изменения. Production-публикация подтверждается отдельно.

Цели: mobile Lighthouse performance ≥95, CLS ≤0.1, LCP ≤2.5s (воспроизводимые лабораторные условия, не полевые гарантии); automated accessibility без замечаний плюс ручные проверки; 14/14 маршрутов, 320–1920px. Для каждого патча: точный head SHA, source checks, affected browser/negative tests, не ослаблять gates, PR и merge только после релевантных проверок; для поставки сверить фактический production SHA. Для непроверенных областей записывать NOT RUN и конкретную причину.

### V-08 — коммерческий допуск (01.12.2026)

**NOT READY.** Сайт не является магазином; активный release, выдача APK, тарифы, ключи и данные не изменяются. Существующие #75/#82/#89/#92/#94 и E-01–E-04 не закрываются автоматически. Правило допуска: все применимые проверки PASS и отдельное решение владельца, иначе коммерческая выдача не открывается.

| Gate | Результат | Доказательство / блокер |
|---|---|---|
| V-04, V-01–V-06 | PASS для опубликованной витрины | #118–120 и production `10f7ea35`; review metadata сохраняет physical_acceptance/distribution=unconfirmed, cloud_backup=closed_test, book_sync=not_available |
| V-07, сайт | PASS для поставки и изолированного отката | [main CI 46630445482](https://github.com/lolokeksu09/Ventry/actions/runs/46630445482), реальная VDS поставка, smoke; восстановление рабочей копии вне VDS ещё не подтверждено |
| E-02, идентичность кандидата code45 | PASS ограниченной проверки артефакта | [signed run 46182208794](https://github.com/lolokeksu09/dolg-book/actions/runs/46182208794), архив 15278445452 скачан 01.12; SHA-256 ZIP и APK сверены, CRC без ошибок, сертификат V2 совпадает с закреплённым, проверены RSA PKCS#1 v1.5 SHA-256 подпись signed data, chunked SHA-256 содержимого и отказ при изменении байта. CI apksigner ранее PASS; независимая узкая проверка не заменяет штатный verify-candidate.py/SDK badging |
| E-02, актуальный выпуск code46 | NOT RUN | Подписанный архив для текущего профиля beta.11/46 не установлен этой сверкой. Сначала получить exact main signed run; не выдавать предыдущий кандидат за актуальный |
| E-02, физическое устройство | NOT RUN | [Сценарии](https://github.com/lolokeksu09/dolg-book/blob/main/docs/RASCHET-ACCEPTANCE.md): обновление и остаток, activation/offline/expiry, transfer, restore, JobScheduler/reboot; синтетическая книга, JSON до обновления |
| E-01, active APK | NOT RUN | #100 isolated switch PASS, но `delivery/service/release.json` в repo code35. Фактический active mount/manifest и две реальные подписанные версии не проверены; переключение только после E-02 и owner approval |
| E-03, Delivery/Admin | NOT RUN | #102 staging CI и изолированный Deployment PASS, Admin 0.9 исходники, owner-signed job skipped; нет новой проверки фактической private API/SSH/лицензии и owner rollout |
| E-04, резерв и восстановление | NOT RUN | Нужен фактический recovery вне VDS: [DELIVERY-RECOVERY.md](DELIVERY-RECOVERY.md), не только локальный dump/sha256 или isolated Docker rollback сайта |
| E-04, коммерческое решение | REQUIRED | Согласованные условия, фактические потоки данных, хранение/удаление, перенос после истечения, расчёты и правовая проверка. Не публиковать коммерческие обещания до решения владельца |

**Идентичность проверенного кандидата (не утверждение выдачи):** versionName `0.31.0-beta.10`, versionCode 45, package `dev.ventry.raschet` (CI badging), revision `0b56d0d1fbec1665b2e50814332ae0c77131e6d3`. ZIP SHA-256 `6784a601426815e8eae18baa134a8059413f9bb3f14ee645d2c1d8f19da9eef4`; APK 11617795 bytes, SHA-256 `3e0cf05c9fb862725e2e3a869d4c92d309f0c784c9ef1b77e6dfddb9f4d9a161`; сертификат `293a4796216cb392f84ea39e03a40d8281fec4bd654a1ebfb8e9c5399e53d215`. Четыре Rust JNI ABI в архиве (arm64-v8a, armeabi-v7a, x86, x86_64). LICENSE_PUBLIC_KEY из артефакта совпадает с текущим публичным профилем, но фактический серверный публичный ключ и pin в исполняемом коде отдельно. ZIP доступен до 05.12.2026 22:41 МСК.

**Порядок:** 1) read-only owner smoke по [DELIVERY-OPERATIONS.md](DELIVERY-OPERATIONS.md), проверить live SHA, schema, markers, место и текущий active APK; 2) получить signed run текущего профиля и использовать существующий verify-candidate.py; 3) синтетическая физическая приёмка и staging двух подписанных APK; 4) отдельно согласовать и выполнить owner-run rollout/recovery в безопасном окне; 5) принять политику E-04 и только затем решать коммерческий запуск. Не менять production Delivery, секреты, данные или активный APK в этом PR.

## Контракт продукта
Модель разработки: trial 7 дней, 299 ₽/месяц, 799 ₽/3 месяца, 2490 ₽/год; источник реализации delivery.plan. Не оферта. Истечение блокирует новые долги, не чтение/оплату/экспорт. Cloud: три слота до 16 МиБ каждый, 1/2 ручные, 3 opt-in автоматический. Пароль восстановления вне сервера; при утрате сервер не расшифрует книгу. Новая запись требует активного доступа; чтение прежней — при сохранённой привязке. Cloud backup не синхронизация. Не обещать бессрочное хранение.

## Навигация
[Аудит](ECOSYSTEM-AUDIT-2026-11-28.md) · [Эксплуатация](DELIVERY-OPERATIONS.md) · [Восстановление Delivery](DELIVERY-RECOVERY.md) · [Готовность к выдаче](RASCHET-DISTRIBUTION-READINESS.md) · [Облачные копии](VENTRY-CLOUD-BACKUPS.md) · [Admin](VENTRY-ADMIN-ANDROID.md) · [Расчёт: локальный статус](https://github.com/lolokeksu09/dolg-book/blob/main/docs/CONTINUATION.md).

[Планы, исследование дизайна и отчёты 2.0–4.0 в истории Git](https://github.com/lolokeksu09/Ventry/tree/a6878a804f3773aa226ae725691df0b6d0789589/docs).

V-06 (слит после CI): единая нормализация и фильтры локального поиска, 27 записей discovery, шаблоны диагностики по фиксированным route tokens, ручной просмотр письма без Clipboard API. Поисковые запросы и произвольный текст не переносятся в URL и не хранятся. Приёмка после CI конкретного head.

V-07: #53 слит `447a40b`, site-only (5 GET) каждые 15 минут, полный (7) ежедневно/вручную, до 3 попыток только для failed checks. #48 слит `10f7ea35`, владелец подтвердил установку проверенного entrypoint V2 и резерв прежнего entrypoint; [production run](https://github.com/lolokeksu09/Ventry/actions/runs/46630445482) подтвердил restricted capability, точный revision, HTML/assets, CSP и expected denial. Реальный автоматический откат испытан на изолированном GitHub-hosted Docker runner; принудительный отказ на рабочем VDS не выполнялся. Реальное восстановление резервов, ресурсная приёмка и независимая копия вне VDS остаются NOT RUN.
