# Ventry — единое актуальное состояние
Снимок 28.11.2026. Для продолжения сверить `main`, рабочий PR, CI его SHA и фактически поставленную версию нужного компонента. Обновлять только изменившиеся факты. Этот документ ведёт общую очередь работ.

## Архитектура
| Компонент | Источник истины | Назначение |
|---|---|---|
| Сайт | site/, deploy/Caddyfile, compose.yaml | Корпоративный каталог, вымышленное демо |
| Delivery | delivery/service, migrations 001–007, deploy, public | Rust/Axum, PostgreSQL, Go gateway, выдача APK, Ed25519 лицензии, зашифрованные копии |
| Admin | admin-android | Приватный Kotlin/Compose клиент: карточки, оплаты, продления, активация |
| Расчёт | [dolg-book](https://github.com/lolokeksu09/dolg-book), android/, rust-core/ | Offline-first SQLite, Java/Kotlin/Compose, частичная MVVM, Rust JNI release |
| История | dolg-book/dist, server, deploy, Amvera | Прототипы; не действующая общая книга, не Delivery |

Публичное лицензирование: license.ventrylab.top → Caddy сайта → ventry-delivery-public → Go gateway → private TLS edge → loopback Rust API → PostgreSQL. Admin: отдельный private TLS/WireGuard, порт 18443. Private download 18444. Public download и admin закрыты Caddy. Delivery state /opt/ventry-delivery-state. Site deploy не обновляет Delivery.

## Подтверждённое состояние
| Компонент | Доказательство | Остаток |
|---|---|---|
| Ventry main | `322ef66bd2fc1ff36a8c924a53673b18cd96fcac` (#122, beta.12 storefront) — 4/4 PR CI PASS | Delivery rollout отдельно |
| Production сайта | `322ef66bd2fc1ff36a8c924a53673b18cd96fcac` — [production deploy](https://github.com/lolokeksu09/Ventry/actions/runs/46686254929) 01.12.2026: VENTRY_DEPLOY_OK, LICENSE_PUBLIC_HTTPS_OK, 3/3 jobs PASS | Реальное восстановление из внешней копии не принято |
| Delivery VDS | Владелец подтвердил schema cloud_backup, DELIVERY_CLOUD_PRIVATE_READY, DELIVERY_PRIVATE_TLS_STAGING_OK, DELIVERY_PUBLIC_CLOUD_GATEWAY_READY; синтетические POST 404 activation_unavailable / backup_unavailable | Не новая SSH-проверка; реальная авторизация и запись не приняты |
| Расчёт main | `320795220b46839d89c98ec4099f0d008493e1b1` (#51, зелёная монограмма); 6/6 PR workflows PASS | Физическая приёмка отдельно |
| Единый подписанный кандидат «Расчёта» | `0.31.0-beta.12` / `47`, SHA `320795220b46839d89c98ec4099f0d008493e1b1`, [signed CI](https://github.com/lolokeksu09/dolg-book/actions/runs/46647818347) attempt 2 success, [ZIP](https://github.com/lolokeksu09/dolg-book/actions/runs/46647818347/artifacts/15489278025), ZIP SHA-256 `93464e30f2fbc3bc9f48c5e0064be502f56e3c03bb2fc1fed0555c3900a138eb`; CI badging и apksigner gate PASS | До 08.12.2026 15:51 МСК; физическая приёмка, независимый apksigner и active APK отдельно |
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
| V-07 | P0 | [#113](https://github.com/lolokeksu09/Ventry/issues/113) | Production Reliability: актуализировать #48/#53 с учётом #106; изолированный rollback, monitoring, recovery | Независимая инфраструктурная ветка |
| V-08 | P0 | [#114](https://github.com/lolokeksu09/Ventry/issues/114) | Commercial Readiness: координация существующих #75/#82/#89/#92/#94, E-01–E-04; без новой параллельной реализации | E-01–E-04, V-04, V-07 |

V-01–V-06 реализованы и слиты после CI; V-07 в работе. Остальные этапы запланированы; создание Issue не подтверждает реализацию. P0 можно выполнять независимо, коммерческая выдача заблокирована до отдельной приёмки и решения владельца. Сначала функциональность, затем дизайн/UX; сохранять существующий стек HTML/CSS/JS, Caddy, Docker, публичные маршруты, изоляцию демо, CSP и генераторы.

Контракт продукта V-04 (слит после CI): `data/projects.json` содержит reviewed evidence (baseline инструкции, minSdk, дата снимков, доказанный signed candidate, закрытые статусы). `tools/build-catalog.py --write` генерирует восемь фрагментов карточки, docs, support, releases; `--check` и тесты fail closed. Публичная история по-прежнему принадлежит `data/raschet-releases.json` и `tools/sync-releases.py`. Кандидат не означает физическую приёмку или действующую выдачу. Не публиковать пути к APK, внутренние SHA или ссылки на приватные артефакты на сайте. Владелец отдельно утверждает изменение availability.

V-05 (слит после CI): единый cent-based preview/submit в ledger; ограничение 30 клиентов/100 операций сохранено; счётчик остатка лимитов, быстрые действия показывают остатки, поиск клиентов обновляет только список, отмена вложенной операции возвращает карточку. Общий localDay для истории, календаря, месячных оплат; не читать и не изменять legacy storage в сценариях демо. Приёмка после CI конкретного head.

Контракт frontend V-02 (слит после CI): `frontend/company/` — ранний bootstrap, навигация, копирование адреса, модель и контроллер обращения; `frontend/resources/` — share, gallery, knowledge, availability. `tools/build-frontend.py` детерминированно генерирует прежние classic entrypoints `site/company-nav.js`, `site/app.js`; редактировать исходники, затем выполнить генератор и `--check`. Сохраняются синхронный shell bootstrap, defer ресурса, отсутствие новых сетевых запросов для корпоративных страниц. Демо: `demo-export.js`, `legacy-export.js`, `statistics-view.js` — отдельные native modules, single ledger state в `app.js`, существующая analytics/ledger логика без изменения. Production-публикация подтверждается отдельно.

Цели: mobile Lighthouse performance ≥95, CLS ≤0.1, LCP ≤2.5s (воспроизводимые лабораторные условия, не полевые гарантии); automated accessibility без замечаний плюс ручные проверки; 14/14 маршрутов, 320–1920px. Для каждого патча: точный head SHA, source checks, affected browser/negative tests, не ослаблять gates, PR и merge только после релевантных проверок; для поставки сверить фактический production SHA. Для непроверенных областей записывать NOT RUN и конкретную причину.

## Контракт продукта
Модель разработки: trial 7 дней, 299 ₽/месяц, 799 ₽/3 месяца, 2490 ₽/год; источник реализации delivery.plan. Не оферта. Истечение блокирует новые долги, не чтение/оплату/экспорт. Cloud: три слота до 16 МиБ каждый, 1/2 ручные, 3 opt-in автоматический. Пароль восстановления вне сервера; при утрате сервер не расшифрует книгу. Новая запись требует активного доступа; чтение прежней — при сохранённой привязке. Cloud backup не синхронизация. Не обещать бессрочное хранение.

## Навигация
[Аудит](ECOSYSTEM-AUDIT-2026-11-28.md) · [Эксплуатация](DELIVERY-OPERATIONS.md) · [Восстановление Delivery](DELIVERY-RECOVERY.md) · [Готовность к выдаче](RASCHET-DISTRIBUTION-READINESS.md) · [Облачные копии](VENTRY-CLOUD-BACKUPS.md) · [Admin](VENTRY-ADMIN-ANDROID.md) · [Расчёт: локальный статус](https://github.com/lolokeksu09/dolg-book/blob/main/docs/CONTINUATION.md).

[Планы, исследование дизайна и отчёты 2.0–4.0 в истории Git](https://github.com/lolokeksu09/Ventry/tree/a6878a804f3773aa226ae725691df0b6d0789589/docs).

V-06 (слит после CI): единая нормализация и фильтры локального поиска, 27 записей discovery, шаблоны диагностики по фиксированным route tokens, ручной просмотр письма без Clipboard API. Поисковые запросы и произвольный текст не переносятся в URL и не хранятся. Приёмка после CI конкретного head.

V-07: существующий PR #53 объединён с read-only observation #106 в кандидате; не создавать отдельный external-health workflow. Site-only (5 фиксированных GET) каждые 15 минут, полный (7) ежедневно/в PR/вручную, повторять только неуспешные проверки (до 3 попыток), проверять HTML-маркеры и фиксировать SHA. #48 staged deploy остаётся отдельной приёмкой и не может быть слит до изолированной репетиции и установленного restricted entrypoint. Production: [внешнее наблюдение 01.12.2026 09:00:55 UTC](https://github.com/lolokeksu09/Ventry/actions/runs/46612244191) 7/7 PASS, SHA `0acd8dbda3671e9bd71036d3dff97ac0678e27e1`, health ok, license root expected 404. Мониторинг #53 слит `447a40b`; #48 rehearsal на `720881d` FAIL при сборке Caddy, validate PASS, откат не испытан. Backup/restore VDS отдельно.

Синхронизация витрины 01.12: SVG переносит точные контуры, градиенты и масштаб `ic_book.xml` Android #51 (`3207952`), reviewed candidate beta.12/47 отдельно от публичной истории, совместимость по minSdk=26. Галерея остаётся архивом от 25.11.2026 до получения настоящих снимков новой сборки. Инструкции прежнего RC не объявляются проверенными на новом кандидате. Новый layout галереи и блока кандидата требует CI и сравнения снимков; коммерческая выдача, физическая приёмка и offsite recovery остаются открытыми.


V-09 — продуктовая презентация (утверждено владельцем после #122). Существующие маршруты и reviewed fragments сохраняются: первый экран с идентичностью продукта и статусом кандидата → иллюстрация частичной оплаты (отдельно помечена как вымышленная, не связана с состоянием демо) → шесть действующих сценариев → возможности Android → реальные архивные экраны с прежним просмотрщиком → сравнение и получение → условия доступа → FAQ. Этот порядок — шаблон для будущих продуктовых страниц; единый корпоративный shell и каталог остаются владельцами общих компонентов. Никаких новых сетевых запросов, JS, CDN, оплаты или выдачи. Галерея не выдается за beta.12. Добавлены браузерные assertions порядка, арифметики, переходов, таблицы и no-JS, новые снимки story/scenarios/comparison на 390/1440. CI, review, визуальная и production-приёмка кандидата отдельно. V-10 (пошаговое обучение), V-11 (обращения), V-12 (дизайн-система), V-13 (SEO/аналитика), V-14 (оптимизация) — очередь, не подтверждённая реализация.

V-10 — добровольное обучение демо: запуск с продуктовой страницы (`scenario=training`) или из существующей книги, 3 шага (подтверждённая оплата → точная запись истории → статистика того же клиента за день операции). Состояние только в памяти вкладки; подтверждение использует существующую форму и ledger validation, отмена/ошибка не продвигают шаг, отменённая операция сбрасывает учебный прогресс, закрытие не меняет книгу, сброс демо очищает обучение. Новых сетевых запросов, storage и публичных assets нет. CI browser проверяет отмену, ошибочную сумму, реальную запись/идентичность клиента, завершение, повторное открытие, изоляцию legacy и дублирующий query. Требуется exact-head CI/review и штатный deploy; физический Android и новые снимки не входят в этот срез.

V-10 regression дополнен фактической отменой учебной записи, отказом от сброса и подтверждённым сбросом; переход к статистике продублирован контекстной кнопкой существующего результата оплаты, общий обработчик один. При смене календарного дня выбран точный день операции.

V-11 — развитие существующего локального композитора обращения: подсказки, ссылки на точные инструкции и добровольные шаблоны зависят от фиксированной темы/цели; вставка только в пустое сообщение, смена темы и цели не перезаписывает текст. Отдельно обозначен получатель и отсутствие отправки. Единственный источник логики — request-model/controller, generated company-nav сохранён. Mailto и ручной clipboard fallback прежние; нет API, новой передачи, хранения, регистрации или покупки. Добавлены unit/browser проверки фиксированных маршрутов, шаблонов, сохранности сообщения, preview и mailto. Требуются CI, review, визуальная проверка и штатный деплой. V-10 слит 43f56d7 после 3/3 CI PASS, fresh review без замечаний, мобильные gates 5/5, демо performance 97/CLS 0; production отдельно.

V-12.1 — Ventry Design System 2.0, empirical component ownership. Базовый frontend #126, head 11e59100ed81a81dbb5c80c811656aa2adb6f6fb, [visual QA](https://github.com/lolokeksu09/Ventry/actions/runs/46706860946), ZIP artifact 15517797456 SHA256 c2d7fb66664b7f7e0d0cc701bbc5faf68be72f503b0c5993fe480672c0b33494 проверен. all-pages-QA.json: 13 corporate routes × 9 viewport = 117; 126 primary signatures и 45 field signatures; shared shell/action/field gates PASS, 24 именованных checks PASS (не полная WCAG/physical acceptance). Просмотрены реальные ui-390-contact и ui-390-demo. Primary baseline #f1f0e8/#143323, 46px, radius6, Golos14/600/19.6px; field #050907/#eef2e9 border #557662, 48px radius6 size16. Не менять доказанно согласованные параметры. Общие paint/metrics/field/focus правила перенесены в brand.css, локальные layout и отдельная graphite palette Расчёта сохранены; native selected-date selectors больше не подавляют :focus-visible. Preview aria-expanded синхронизирован с реальным состоянием. CSS исходники до→после (UTF-8 bytes): site/brand.css 8868→10571; site/home-company.css 21644→19859; site/styles.css 6178→5717; site/inner-pages.css 32578→31529; site/raschet/style.css 38339→38661. Это размеры исходников, не сетевые измерения. Новые browser assertions точного baseline, расширенных полей, hover/focus, выбранной даты, preview состояния; скриншоты 390/1440. CI и визуальное сравнение новой ревизии NOT RUN до получения результатов. Android UI kit / полная унификация всех native компонентов / пользовательские метрики не заявлены. #126 слит 305dbee, 3/3 CI PASS, #125 дублирует scope, не сливать оба. V-10 deploy 46706345627 остановлен до отправки архива (SSH connect timeout), validate/rehearsal PASS; production V-11 отдельно.
