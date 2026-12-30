# nbte-installer

App Installer для BMW NBT Evo (ID5/ID6): локальна вебсторінка, яка веде від ENET-кабелю до встановлених застосунків.

English: [README.md](README.md)

## Стан (2026-12-20)

- Емулятор: повний прогін на чистому образі блока (SSH, бекап, встановлення, сполучення, встановлення / видалення /
  відкат через App Installer з перевіркою sha256).
- На авто ще не перевірено: встановлення через Wi-Fi самого авто (ноутбук у Wi-Fi авто).

## Завантажити

| Система | Файл |
|---|---|
| Windows | [nbte-installer-windows.zip](https://github.com/nbte-online/nbte-installer/releases/latest/download/nbte-installer-windows.zip) |
| macOS, Apple silicon | [nbte-installer-macos-arm64.zip](https://github.com/nbte-online/nbte-installer/releases/latest/download/nbte-installer-macos-arm64.zip) |
| macOS, Intel | [nbte-installer-macos-x64.zip](https://github.com/nbte-online/nbte-installer/releases/latest/download/nbte-installer-macos-x64.zip) |
| Linux x64 | [nbte-installer-linux-x64.tar.gz](https://github.com/nbte-online/nbte-installer/releases/latest/download/nbte-installer-linux-x64.tar.gz) |

Розпакуй і запусти `nbte-installer`: він відкриє сторінку в браузері. Не закривай його вікно, поки працюєш.
macOS: файл не підписаний, тож уперше клацни правою кнопкою -> Відкрити. Контрольні суми: `SHA256SUMS.txt` у релізі.

## Запуск із вихідного коду

```sh
python3 -m pip install -r requirements.txt     # paramiko, certifi
python3 nbt_web.py                             # відкриє http://127.0.0.1:8790 у браузері
```

Показано всі застосунки, які є на сайті, навіть новіші за сам інсталер. Список читається на старті, кнопка
**Оновити список з nbte.online** на сторінці застосунків читає його ще раз. Якщо якийсь застосунок не скачався, його
названо в журналі, а решта приходить.
Застосунки інсталер сам скачує з nbte.online у `~/nbt-backup/packages` і звіряє sha256 кожного файлу. Тека
`packages/` поруч із `nbt_web.py` або `--catalog DIR` має перевагу.

## Кроки на сторінці

1. **Кабель до блоку**: запалювання ввімкнене, ENET-кабель з OBD у ноутбук, на адаптері DHCP.
   Якщо адаптер має власну мережу (modBM WIFI ENET тощо), сторінка показує картку: одна кнопка додає другу адресу
   169.254.10.10 і прибирає її назад, або скопіюй команду для macOS / Windows, або пройди кроки для Windows.
2. **Вхід по SSH**: SSH на блоці вже має бути відкритий (це справа власника, див. нижче).
3. **Встановити App Installer + NetLink** через SSH.
4. **Перезапуск iDrive**: утримати ручку гучності ~30 с.
5. **Ноутбук → Wi-Fi авто**: назва й пароль на iDrive, ConnectedDrive → NetLink.
6. **Сполучити з App Installer**: однакові 6 цифр на сторінці й на екрані авто, Approve колесом.
7. **Застосунки**: встановити, оновити, видалити, відкотити — по Wi-Fi (кожна зміна чекає Approve) або по SSH.
   У рядку Browser є ще **SSH: рушій браузера**: завантажує рушій із релізу автора і ставить його.
   Перед встановленням Themes по SSH сторінка питає, які теми поставити на блок; решта місця там не займає.
   **SSH: встановити всі теми** в рядку «Ще теми» додає всі окремі теми, яких на блоці ще немає.
   Нижче — **Застосунки спільноти (NBTFoundry)**: чужі, нами не перевірені, качаються з їхнього релізу (потрібен
   App Installer 1.4.0 або новіший; першим ставиться NBT Manager).

**Збери свою тему** (останній пункт меню, `nbt_mytheme.py`): двох кольорів досить для цілої теми, картинки за бажанням,
до розміру їх обрізає програма. Сторінка показує прев'ю, зберігає твої теми на цьому комп'ютері, ставить тему по SSH чи
через App Installer або зберігає файлом для nbte.online. На блоці потрібен Themes 0.3.4 або новіший.

Кожен запис по SSH: бекап старого файлу (`~/nbt-backup`) → запис → перевірка sha256 читанням назад → перейменування.

Частина [nbte.online](https://nbte.online). Відкрити SSH на блоці — справа власника: тут ніщо не обходить підписи BMW
і не робить та не патчить FSC-коди. Без авто: [nbte-emulator](https://github.com/nbte-online/nbte-emulator).

## Ліцензія

PolyForm Noncommercial 1.0.0 (див. LICENSE.md): вільно для особистого, хобі, дослідницького та іншого некомерційного
використання. Комерційне — окрема ліцензія: dev@nbte.online.

## Контакт

Питання, ідеї, помилки: info@nbte.online. Встановити застосунки в авто: [nbte.online](https://nbte.online).
