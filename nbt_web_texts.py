"""nbt_web_texts.py - the texts of the web installer (nbt_web.py, nbt_eco.py) in English and Russian.

Ukrainian is the source language: a text stands in the code as it was written and is its own key here.
    source text: (English, Russian)
The %s / %d / %r places keep their order in every language (tests/test_web_lang.py checks it, and that no text of
the code is missing here). A text without Cyrillic letters (a name like "ESP32") needs no entry.
"""

_TEXTS = {
    "Застосунки з %s: %s": ("Apps from %s: %s", "Приложения с %s: %s"),
    "Застосунки з %s": ("Apps from %s", "Приложения с %s"),
    "Рушій браузера %s встановлено.": ("The browser engine %s is installed.", "Движок браузера %s установлен."),
    "Рушій браузера через SSH на %s": ("Browser engine over SSH to %s", "Движок браузера по SSH на %s"),
    "Застосунок спільноти %s": ("Community app %s", "Приложение сообщества %s"),
    "%s встановлено.": ("%s is installed.", "%s установлено."),
    "%s немає в списку спільноти": ("%s is not in the community list", "%s нет в списке сообщества"),
    "(не завантажилось: %s)": (
        "(not downloaded: %s)",
        "(не загрузилось: %s)"),
    "(застосунки спільноти недоступні: %s)": (
        "(community apps are not available: %s)", "(приложения сообщества недоступны: %s)"),
    "усе вже є": ("all here already", "всё уже есть"),
    # ---- the steps ----
    "Кабель до блоку": ("Cable to the unit", "Кабель к блоку"),
    "Адаптер кабелю: «Використовувати DHCP» (адреса 169.254.x.x сама). Зачекай ~30 с.": (
        "Cable adapter: \"Use DHCP\" (the 169.254.x.x address comes by itself). Wait ~30 s.",
        "Адаптер кабеля: «Использовать DHCP» (адрес 169.254.x.x сам). Подожди ~30 с."),
    "«Перевірити»: інсталер сам знайде блок на кабелі.": (
        "\"Check\": the installer finds the unit on the cable by itself.",
        "«Проверить»: инсталлер сам найдёт блок на кабеле."),
    "SSH на блоці має бути відкритий (це робить власник авто, інсталер його не відкриває).": (
        "SSH must be open on the unit (the car owner does that, the installer does not open it).",
        "SSH на блоке должен быть открыт (это делает владелец авто, инсталлер его не открывает)."),
    "Логін і пароль за замовчуванням уже вписані; якщо міняв — впиши свої.": (
        "The default login and password are filled in; if you changed them, enter yours.",
        "Логин и пароль по умолчанию уже вписаны; если менял — впиши свои."),
    "«Перевірити»: інсталер зайде на блок і прочитає версію QNX.": (
        "\"Check\": the installer logs in to the unit and reads the QNX version.",
        "«Проверить»: инсталлер зайдёт на блок и прочитает версию QNX."),
    "Встановити App Installer + NetLink": ("Install App Installer + NetLink", "Установить App Installer + NetLink"),
    "Назва і пароль Wi-Fi авто: на iDrive ConnectedDrive → NetLink, рядок «Car Wi-Fi».": (
        "The car Wi-Fi name and password: on iDrive ConnectedDrive → NetLink, the \"Car Wi-Fi\" line.",
        "Название и пароль Wi-Fi авто: на iDrive ConnectedDrive → NetLink, строка «Car Wi-Fi»."),
    "Підключи ноутбук до цього Wi-Fi. ENET-кабель можна лишити.": (
        "Connect the laptop to this Wi-Fi. The ENET cable can stay.",
        "Подключи ноутбук к этому Wi-Fi. ENET-кабель можно оставить."),
    "Ставимо застосунки: через App Installer (по Wi-Fi, з Approve) або напряму по SSH (з бекапом).": (
        "Install apps: through App Installer (over Wi-Fi, with Approve) or directly over SSH (with a backup).",
        "Ставим приложения: через App Installer (по Wi-Fi, с Approve) или напрямую по SSH (с бэкапом)."),
    # ---- all paths to the car ----
    "SSH-вхід %s": ("SSH login %s", "SSH-вход %s"),
    "не відповідає": ("does not answer", "не отвечает"),
    "ще не сполучено": ("not paired yet", "ещё не сопряжено"),
    "сполучено": ("paired", "сопряжено"),
    "Wi-Fi авто": ("Car Wi-Fi", "Wi-Fi авто"),

    # ---- backup, survey, base set ----
    "немає в %s: %s (зібрати застосунки)": ("missing in %s: %s (build the apps)", "нет в %s: %s (собрать приложения)"),
    "Підготовку зроблено: %s встановлено через SSH.": (
        "Preparation done: %s installed over SSH.", "Подготовка сделана: %s установлено через SSH."),
    "App Installer %s на авто, застосунків: %d": ("App Installer %s on the car, apps: %d", "App Installer %s на авто, приложений: %d"),
    " Щоб зміни підхопились, перезапусти iDrive: утримуй ручку гучності ~30 с.": (
        " To apply the changes restart iDrive: hold the volume knob for ~30 s.",
        " Чтобы изменения применились, перезапусти iDrive: удерживай ручку громкости ~30 с."),
    "(не вдалося оновити список: %s)": ("(could not refresh the list: %s)", "(не удалось обновить список: %s)"),

    # ---- apps ----
    "немає в каталозі": ("not in the catalog", "нет в каталоге"),
    "%s потребує: %s - спершу встанови це": ("%s needs: %s - install that first", "%s требует: %s - сначала установи это"),
    "Увага: %s працює лише коли є %s": ("Note: %s works only when there is %s", "Внимание: %s работает только когда есть %s"),
    "Увага: від %s залежать %s - вони перестануть працювати": (
        "Note: %s is needed by %s - they will stop working", "Внимание: от %s зависят %s - они перестанут работать"),
    "Усі теми через SSH на %s": ("All themes over SSH to %s", "Все темы через SSH на %s"),
    "Усі теми вже на авто.": ("All themes are already on the car.", "Все темы уже на авто."),
    "Теми встановлено: %d. Відкрий Themes на iDrive і вибери.": (
        "Themes installed: %d. Open Themes on iDrive and pick one.",
        "Установлено тем: %d. Открой Themes на iDrive и выбери."),
    "Спершу встанови або онови застосунок Themes: ці теми працюють у ньому": (
        "Install or update the Themes app first: these themes work inside it",
        "Сначала установи или обнови приложение Themes: эти темы работают в нём"),
    "Мало місця на блоці: треба %d МБ, вільно %d МБ": (
        "Not enough room on the unit: %d MB needed, %d MB free",
        "Мало места на блоке: нужно %d МБ, свободно %d МБ"),
    "%s немає в %s": ("%s is missing in %s", "%s нет в %s"),
    "через SSH можна лише встановити або видалити (відкат = встановити папку з бекапу)": (
        "over SSH only install or remove is possible (rollback = install the folder from the backup)",
        "через SSH можно только установить или удалить (откат = установить папку из бэкапа)"),
    "%s: %s через SSH готово.": ("%s: %s over SSH done.", "%s: %s через SSH готово."),
    "%s: %s готово.": ("%s: %s done.", "%s: %s готово."),
    "Видалення": ("Removal", "Удаление"),
    "Відкат": ("Rollback", "Откат"),
    "невідома дія %s": ("unknown action %s", "неизвестное действие %s"),
    "встановлення": ("installation", "установка"),
    "видалення": ("removal", "удаление"),
    "відкат": ("rollback", "откат"),
    "потрібно: %s%s": ("needs: %s%s", "нужно: %s%s"),
    " (встановити %s)": (" (install %s)", " (установить %s)"),
    "потрібно на місці: %s%s": ("needs on site: %s%s", "нужно на месте: %s%s"),
    " — зараз немає": (" — not there now", " — сейчас нет"),
    "краще з: %s%s": ("better with: %s%s", "лучше с: %s%s"),
    "від нього залежать: ": ("needed by: ", "от него зависят: "),
    "інтернет у блоці": ("internet in the head unit", "интернет в блоке"),
    "позиція GPS": ("GPS position", "позиция GPS"),

    # ---- ESP32 ----

    # ---- step checks ----
    "блок знайдено: %s %s": ("head unit found: %s %s", "блок найден: %s %s"),
    "блок живий, але SSH закритий (порт 22 refused)": (
        "the head unit is alive, but SSH is closed (port 22 refused)", "блок жив, но SSH закрыт (порт 22 refused)"),
    "порт 22 приймає і одразу рве з'єднання (sshd не стартує)": (
        "port 22 accepts and drops the connection at once (sshd does not start)",
        "порт 22 принимает и сразу рвёт соединение (sshd не стартует)"),
    "шлюз авто є, блок не відповідає": (
        "the car gateway is there, the head unit does not answer", "шлюз авто есть, блок не отвечает"),
    "шлюз за адаптером, потрібна друга адреса 169.254.10.10": (
        "the gateway is behind an adapter, a second address 169.254.10.10 is needed",
        "шлюз за адаптером, нужен второй адрес 169.254.10.10"),
    "адаптер не знайдено: спершу «Перевірити»": (
        "no adapter found: press \"Check\" first", "адаптер не найден: сначала «Проверить»"),
    "адресу не додано: система не дала прав адміністратора": (
        "the address was not added: the system gave no administrator rights",
        "адрес не добавлен: система не дала прав администратора"),
    "адресу не прибрано: система не дала прав адміністратора": (
        "the address was not removed: the system gave no administrator rights",
        "адрес не убран: система не дала прав администратора"),
    "Друга адреса %s додана на %s": ("Second address %s added on %s", "Второй адрес %s добавлен на %s"),
    "Коли закінчиш роботу з блоком, прибери її.": (
        "Remove it when you are done with the unit.", "Когда закончишь работу с блоком, убери его."),
    "Прибрати адресу": ("Remove the address", "Убрать адрес"),
    "Додати адресу": ("Add the address", "Добавить адрес"),
    "Блок за адаптером (%s, %s)": ("The unit is behind an adapter (%s, %s)", "Блок за адаптером (%s, %s)"),
    "Адаптер має власну мережу, а блок сидить на 169.254.199.x. Комп'ютеру потрібна друга адреса "
    "%s: інсталер додасть її сам (система спитає пароль адміністратора) або введи команду.": (
        "The adapter has a network of its own, and the unit sits on 169.254.199.x. This computer needs a second "
        "address, %s: the installer adds it (the system asks for the administrator password), or type the command.",
        "У адаптера своя сеть, а блок сидит на 169.254.199.x. Компьютеру нужен второй адрес %s: инсталлер добавит "
        "его сам (система спросит пароль администратора) или введи команду."),
    "Win+R → ncpa.cpl → Enter. Адаптер → правою кнопкою → «Властивості».": (
        "Win+R → ncpa.cpl → Enter. Right-click the adapter → Properties.",
        "Win+R → ncpa.cpl → Enter. Адаптер → правой кнопкой → «Свойства»."),
    "«IP версії 4 (TCP/IPv4)» → «Властивості». Обери «Використовувати таку IP-адресу».": (
        "Internet Protocol Version 4 (TCP/IPv4) → Properties. Choose \"Use the following IP address\".",
        "«IP версии 4 (TCP/IPv4)» → «Свойства». Выбери «Использовать следующий IP-адрес»."),
    "Впиши адресу, яку комп'ютер уже має: %s, маска %s. Без цього зв'язок з адаптером зникне.": (
        "Enter the address this computer already has: %s, mask %s. Without it the adapter is lost.",
        "Впиши адрес, который у компьютера уже есть: %s, маска %s. Без него связь с адаптером пропадёт."),
    "«Додатково» → «IP-адреси» → «Додати»: %s, маска %s. Закрий усі вікна через OK.": (
        "Advanced → IP Settings → Add: %s, mask %s. Close every window with OK.",
        "«Дополнительно» → «Параметры IP» → «Добавить»: %s, маска %s. Закрой все окна через OK."),
    "Після роботи: «Властивості» TCP/IPv4 → «Отримати IP-адресу автоматично».": (
        "When done: TCP/IPv4 Properties → \"Obtain an IP address automatically\".",
        "После работы: «Свойства» TCP/IPv4 → «Получить IP-адрес автоматически»."),
    "авто не відповідає": ("the car does not answer", "авто не отвечает"),
    " (шлюз: %s)": (" (gateway: %s)", " (шлюз: %s)"),
    "на блоці є: %s": ("on the head unit: %s", "на блоке есть: %s"),
    "; немає: %s": ("; missing: %s", "; нет: %s"),
    "App Installer працює": ("App Installer is running", "App Installer работает"),
    "App Installer не запущений: відкрий на iDrive My Vehicle → App Installer і перевір ще раз": (
        "App Installer is not running: open My Vehicle → App Installer on iDrive and check again",
        "App Installer не запущен: открой на iDrive My Vehicle → App Installer и проверь ещё раз"),
    "NetLink працює": ("NetLink is running", "NetLink работает"),
    "NetLink не запущений (iDrive перезапущено?)": (
        "NetLink is not running (was iDrive restarted?)", "NetLink не запущен (iDrive перезапущен?)"),
    "App Installer на %s відповідає (%s); SSH по Wi-Fi: %s": (
        "App Installer at %s answers (%s); SSH over Wi-Fi: %s", "App Installer на %s отвечает (%s); SSH по Wi-Fi: %s"),
    "App Installer на %s:%d %s; SSH по Wi-Fi: %s. Ноутбук у Wi-Fi авто?": (
        "App Installer at %s:%d %s; SSH over Wi-Fi: %s. Is the laptop on the car Wi-Fi?",
        "App Installer на %s:%d %s; SSH по Wi-Fi: %s. Ноутбук в Wi-Fi авто?"),
    "є": ("yes", "есть"),
    "немає": ("no", "нет"),
    "з %s:%s ще не сполучено": ("not paired with %s:%s yet", "с %s:%s ещё не сопряжено"),
    "сполучено як «%s»; App Installer %s, застосунків %d": (
        "paired as \"%s\"; App Installer %s, apps: %d", "сопряжено как «%s»; App Installer %s, приложений %d"),
    "App Installer не сполучено — застосунки тільки через SSH": (
        "App Installer is not paired — apps only over SSH", "App Installer не сопряжён — приложения только через SSH"),
    "App Installer %s, застосунків на блоці %d": (
        "App Installer %s, apps on the head unit: %d", "App Installer %s, приложений на блоке %d"),
    "%s: не працює в емуляторі — %s": ("%s: does not work in the emulator — %s", "%s: не работает в эмуляторе — %s"),
    "ГОТОВО": ("DONE", "ГОТОВО"),
    "ще ні": ("not yet", "ещё нет"),
    "не зроблено": ("not built", "не сделано"),
    "дія %s": ("action %s", "действие %s"),

    # ---- job titles, the program itself ----
    "Підготовка: %s через SSH на %s": ("Preparation: %s over SSH to %s", "Подготовка: %s через SSH на %s"),
    "Читаю встановлені застосунки (%s)": ("Reading installed apps (%s)", "Читаю установленные приложения (%s)"),
    "Сполучення з %s": ("Pairing with %s", "Сопряжение с %s"),
    "Забути %s": ("Forget %s", "Забыть %s"),
    "Код сполучення %s: тисни Approve на iDrive, тільки якщо там той самий код": (
        "Pairing code %s: press Approve on iDrive only if it shows the same code",
        "Код сопряжения %s: нажимай Approve на iDrive, только если там тот же код"),
    "ПОМИЛКА: %s": ("ERROR: %s", "ОШИБКА: %s"),
    "ПОМИЛКА (баг у програмі, збережи лог): %r\n%s": (
        "ERROR (a bug in the program, save the log): %r\n%s", "ОШИБКА (баг в программе, сохрани лог): %r\n%s"),
    "заборонено": ("forbidden", "запрещено"),
    "не знайдено": ("not found", "не найдено"),
    "невірний ключ: відкрий адресу, яку надрукував nbt_web.py": (
        "wrong key: open the address nbt_web.py printed", "неверный ключ: открой адрес, который напечатал nbt_web.py"),
    "зайнято: %s": ("busy: %s", "занято: %s"),
    "невірний запит: %s": ("bad request: %s", "неверный запрос: %s"),
    "NBT App Installer (web): %s\n(не закривай це вікно; Ctrl+C зупиняє)": (
        "NBT App Installer (web): %s\n(keep this window open; Ctrl+C stops it)",
        "NBT App Installer (web): %s\n(не закрывай это окно; Ctrl+C останавливает)"),

    # ---- the steps: titles, buttons, what to do ----
    "Запалювання ввімкнене, двигун працює або на АКБ зарядний. ENET-кабель: OBD авто → ноутбук.": (
        "Ignition on, engine running or a charger on the battery. ENET cable: the car's OBD → laptop.",
        "Зажигание включено, двигатель работает или на АКБ зарядное. ENET-кабель: OBD авто → ноутбук."),
    "Вхід по SSH": ("SSH login", "Вход по SSH"),
    "Встановити": ("Install", "Установить"),
    "Через SSH ставимо два застосунки: App Installer (далі ним ставимо решту без кабелю) і NetLink (інтернет, погода, "
    "назва й пароль Wi-Fi авто).": (
        "Over SSH we install two apps: App Installer (it installs the rest without the cable) and NetLink (internet, "
        "weather, the car Wi-Fi name and password).",
        "Через SSH ставим два приложения: App Installer (дальше им ставим остальное без кабеля) и NetLink (интернет, "
        "погода, название и пароль Wi-Fi авто)."),
    "Кожен файл: бекап старого → запис → перевірка sha256. Бекап у ~/nbt-backup/car-plugins.": (
        "Every file: backup of the old one → write → sha256 check. The backup is in ~/nbt-backup/car-plugins.",
        "Каждый файл: бэкап старого → запись → проверка sha256. Бэкап в ~/nbt-backup/car-plugins."),
    "Перезапуск iDrive": ("iDrive restart", "Перезапуск iDrive"),
    "Утримуй ручку гучності ~30 с, поки екран не згасне і не завантажиться знову. Живлення не знімай.": (
        "Hold the volume knob for ~30 s until the screen goes dark and boots again. Do not cut the power.",
        "Удерживай ручку громкости ~30 с, пока экран не погаснет и не загрузится снова. Питание не снимай."),
    "Коли з'явиться головне меню — відкрий My Vehicle → App Installer (так він запускається), потім «Перевірити».": (
        "When the main menu is back — open My Vehicle → App Installer (that starts it), then \"Check\".",
        "Когда появится главное меню — открой My Vehicle → App Installer (так он запускается), потом «Проверить»."),
    "NetLink стартує сам; його екран: ConnectedDrive → NetLink. Кабель лишається.": (
        "NetLink starts by itself; its screen: ConnectedDrive → NetLink. The cable stays.",
        "NetLink стартует сам; его экран: ConnectedDrive → NetLink. Кабель остаётся."),
    "Ноутбук → Wi-Fi авто": ("Laptop → car Wi-Fi", "Ноутбук → Wi-Fi авто"),
    "«Перевірити»: App Installer має відповісти на %s:%d.": (
        "\"Check\": App Installer has to answer at %s:%d.", "«Проверить»: App Installer должен ответить на %s:%d."),
    "Сполучити з App Installer": ("Pair with App Installer", "Сопрячь с App Installer"),
    "Сполучити": ("Pair", "Сопрячь"),
    "На iDrive: ConnectedDrive → App Installer → Pair new device.": (
        "On iDrive: ConnectedDrive → App Installer → Pair new device.",
        "На iDrive: ConnectedDrive → App Installer → Pair new device."),
    "Тут «Сполучити»: на сторінці і на екрані авто з'явиться 6 цифр. Однакові — Approve колесом.": (
        "Here \"Pair\": 6 digits appear on this page and on the car's screen. The same — Approve with the wheel.",
        "Здесь «Сопрячь»: на странице и на экране авто появится 6 цифр. Одинаковые — Approve колесом."),
    "Після цього застосунки ставляться по Wi-Fi, кожна зміна з Approve на iDrive.": (
        "After that apps are installed over Wi-Fi, every change with an Approve on iDrive.",
        "После этого приложения ставятся по Wi-Fi, каждое изменение с Approve на iDrive."),
    "Застосунки": ("Apps", "Приложения"),
    "Після встановлення — перезапуск iDrive (ручка гучності ~30 с).": (
        "After installing — an iDrive restart (the volume knob, ~30 s).",
        "После установки — перезапуск iDrive (ручка громкости ~30 с)."),

    # ---- the emulator as the target ----
    "в емуляторі кабелю немає: SSH іде на %s:%d (проброс портів)": (
        "the emulator has no cable: SSH goes to %s:%d (port forwarding)",
        "в эмуляторе кабеля нет: SSH идёт на %s:%d (проброс портов)"),
    "в емуляторі немає Wi-Fi: App Installer відповідає на %s:%d (проброс портів)": (
        "the emulator has no Wi-Fi: App Installer answers at %s:%d (port forwarding)",
        "в эмуляторе нет Wi-Fi: App Installer отвечает на %s:%d (проброс портов)"),
    "Ручки гучності в емуляторі немає. Встановлене лежить у /var (RAM-диск) і живе до перезапуску емулятора.": (
        "The emulator has no volume knob. What is installed lies in /var (a RAM disk) and lives until the emulator "
        "restarts.",
        "Ручки громкости в эмуляторе нет. Установленное лежит в /var (RAM-диск) и живёт до перезапуска эмулятора."),
    "Щоб набір застосунків пережив перезапуск: вкладка «Інсталятор» → «Зберегти встановлений набір», потім "
    "tools/emu.py restart.": (
        "To keep the set of apps over a restart: the Installer tab → \"Save installed set\", then tools/emu.py restart.",
        "Чтобы набор приложений пережил перезапуск: вкладка «Установщик» → «Сохранить установленный набор», потом "
        "tools/emu.py restart."),
    "На екрані емулятора відкрий My Vehicle → App Installer (так він запускається), потім «Перевірити».": (
        "On the emulator's screen open My Vehicle → App Installer (that starts it), then \"Check\".",
        "На экране эмулятора открой My Vehicle → App Installer (так он запускается), потом «Проверить»."),
    "На екрані емулятора: ConnectedDrive → App Installer → Pair new device.": (
        "On the emulator's screen: ConnectedDrive → App Installer → Pair new device.",
        "На экране эмулятора: ConnectedDrive → App Installer → Pair new device."),
    "Тут «Сполучити»: на сторінці і на екрані емулятора з'явиться 6 цифр. Однакові — Approve колесом.": (
        "Here \"Pair\": 6 digits appear on this page and on the emulator's screen. The same — Approve with the wheel.",
        "Здесь «Сопрячь»: на странице и на экране эмулятора появится 6 цифр. Одинаковые — Approve колесом."),
    "Після цього застосунки ставляться через App Installer на %s:%d, кожна зміна з Approve.": (
        "After that apps are installed through App Installer at %s:%d, every change with an Approve.",
        "После этого приложения ставятся через App Installer на %s:%d, каждое изменение с Approve."),
    # themes built on the page (nbt_mytheme.py)
    "У назві теми потрібна хоч одна латинська чи українська літера або цифра.": (
        "The name of the theme needs at least one Latin or Ukrainian letter or a digit.",
        "В названии темы нужна хотя бы одна латинская или украинская буква или цифра."),
    "Назва теми задовга: до %d знаків латиницею (ж, х, ц, ч, ш - це два знаки, щ - чотири).": (
        "The name of the theme is too long: up to %d Latin characters.",
        "Название темы слишком длинное: до %d знаков латиницей (ж, х, ц, ч, ш - это два знака, щ - четыре)."),
    "Тема не пройшла перевірку: %s": ("The theme did not pass the check: %s", "Тема не прошла проверку: %s"),
    "Тема з назвою «%s» вже є серед наших. Назви свою інакше.": (
        "A theme called \"%s\" is already among ours. Give yours another name.",
        "Тема с названием «%s» уже есть среди наших. Назови свою иначе."),
    "Тема завелика: %d МБ, а можна до %d МБ.": (
        "The theme is too large: %d MB, the limit is %d MB.", "Тема слишком большая: %d МБ, а можно до %d МБ."),
}

TEXTS = {"en": {source: pair[0] for source, pair in _TEXTS.items()},
         "ru": {source: pair[1] for source, pair in _TEXTS.items()}}
