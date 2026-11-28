# Ventry Admin

Приватный клиент Ventry Delivery для работы с проектами, подписками, оплатами и выдачей APK. Kotlin, Jetpack Compose, AndroidViewModel и StateFlow. Текущая версия в исходниках — `0.9.0-alpha.1`. Развёрнутую ревизию API и установленный APK сверять отдельно по [статусу экосистемы](ECOSYSTEM-STATUS.md).

## Подключение и сеанс

- При первом подключении указать приватный HTTPS origin, ключ администратора и, если требуется, сертификат CA. Для доступа с телефона использовать настроенный частный канал из [инструкции Delivery](VENTRY-DELIVERY-PRIVATE-DEPLOY.md). Системная проверка имени хоста сохраняется. HTTP разрешён только для debug loopback.
- Сохранение подключения включается явно. После успешного входа и загрузки проектов Android Keystore защищает сохранённый ключ и параметры подключения зашифрованным файлом с подтверждением учётными данными телефона. При смене CA или недоступном ключе возможен ручной вход.
- Серверная сессия действует 15 минут. Клиент блокирует экран через 14 минут. Выход отзывает сессию и сохраняет подключение, если оно было запомнено. Действие «Забыть подключение» удаляет локальный файл и ключ, сохраняя серверные данные и запись ожидающей оплаты.

## Подписки и выдача

- Поиск и очередь продлений используют серверный список проекта. Для старого API предусмотрен явно обозначенный режим совместимости. Локальное имя можно вручную перенести в пустую серверную карточку. Изменения имени используют ревизию карточки и обрабатывают конфликт.
- История содержит подтверждённые платные события с пагинацией. Итог проекта берётся из серверного агрегата за 7, 30, 90 дней или всё время. Подтверждение оплаты в Admin не является фискальным чеком. После обрыва сети повтор подтверждения использует прежний ID события и параметры.
- Выдача APK привязана к ранее показанному SHA-256 через `expected_release_sha256`. При смене активного APK оператор должен снова проверить карточку версии. На VDS сначала обновляется Delivery, затем Admin. Порядок — в [эксплуатации](DELIVERY-OPERATIONS.md).

| Приватный API | Контракт |
|---|---|
| `GET/POST /api/v1/customers/{id}` | Имя и ревизия. Конфликт правки возвращает `409`. |
| `GET /api/v1/projects/{code}/desk` | Поиск и фильтр по проекту, пагинация через `after`. После мутации список обновляется. |
| `GET /api/v1/projects/{code}/revenue` | Положительные подтверждённые начисления за скользящий период. Без `days` берётся весь срок. |
| `GET /api/v1/subscriptions/{id}/payments` | Платные события подписки с курсором `after`. |

## Сборка и проверка

```bash
gradle -p admin-android testDebugUnitTest lintDebug assembleDebug --no-daemon
```

Debug APK находится в `admin-android/app/build/outputs/apk/debug/app-debug.apk`. [CI Admin](../.github/workflows/ventry-admin-android.yml) запускает изолированную интеграцию с тестовой PostgreSQL и Delivery. Подтверждение сохранения подключения, смена учётных данных и работу на приватном HTTPS проверить на физическом Android с тестовыми данными.

[История ранних итераций Admin](https://github.com/lolokeksu09/Ventry/blob/a6878a804f3773aa226ae725691df0b6d0789589/docs/VENTRY-ADMIN-ANDROID.md).

## Встроенный SSH (однократная настройка владельцем)

Не импортировать root/owner SSH-ключ. Требуется отдельный пользователь `ventry-tunnel`, разрешающий только локальные TCP-forward к 127.0.0.1:18443 и 18444. Сервер не открывает новые публичные порты. Настройка SSH на VDS — отдельное действие владельца; CI не меняет sshd.
Профиль JSON: version=1, host (DNS или IPv4, порт 22), host_key (точная строка ECDSA P-256 из доверенного SSH-сеанса, без имени хоста), private_key (отдельный RSA PEM, без пароля; хранится только в зашифрованном vault после импорта). Не передавать профиль в чат. Сверить host key по существующему доверенному owner SSH. Удалить временный профиль после успешного сохранения. Прежний Termux forwarding на 18443/18444 следует закрыть перед входом. Никаких auto-accept host keys, паролей SSH, shell, agent forwarding или отключения HTTPS hostname verification.
В сохранённом входе импортировать профиль и нажать «Сохранить SSH и войти»; требуется сохранённый HTTPS loopback origin и CA. При новом входе импортировать CA и ввести ключ Admin один раз; сохранение обязательно с SSH. Последующие входы поднимают туннель после подтверждения блокировки телефона; logout/expiry закрывают его. Смена сервера не является переносом журнала незавершённых оплат; сначала разрешить pending payment на исходном сервере.
Прямой HTTPS/Termux остаётся fallback. Приложение не устанавливает SSH-пользователя и не импортирует root-ключ. Проверить на физическом устройстве правильный pin, отказ при другом pin, занятый порт, отзыв ключа, закрытие при выходе, повторный вход и сохранённый vault. До физической проверки встроенный транспорт staging.

CI: отдельный OpenSSH fixture с синтетическим аккаунтом, ключами и двумя loopback TCP endpoints; instrumentation проверяет реальный SSH, оба порта, отказ при другом host pin, занятый порт, закрытие и повторное подключение. Это не проверка production SSH или TLS через него.

### Owner-run: dedicated account and profile

After CI, use the exact reviewed revision. Generate a new RSA key on the phone (not the existing owner key): `ssh-keygen -t rsa -b 3072 -m PEM -N '' -f ~/.ssh/ventry_tunnel`. Transfer only its .pub to the VDS with the existing authenticated owner SSH. On the VDS run `bash admin-android/provision-admin-tunnel.sh /absolute/path/to/ventry_tunnel.pub` from a reviewed checkout as root. This creates a separate account, checks the effective forwarding restriction, validates sshd and reloads it; does not replace existing accounts or keys. Keep the owner SSH connection open while verifying a second connection. If an account already exists the script stops; inspect it rather than replace it. Verify public ECDSA host key from /etc/ssh/ssh_host_ecdsa_key.pub via the established owner connection; do not use untrusted ssh-keyscan output.
On the phone use Python to write a private profile (version, host, host_key, private_key), then copy to the document picker accessible location only for import. Delete the temporary JSON and dedicated private key file after the app successfully stores the profile; keep the public key for revocation. Never copy the root key into this profile. To revoke access disable the dedicated account's authorized_keys and terminate its existing sessions; no Delivery database change needed.
