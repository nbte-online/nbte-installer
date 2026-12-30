// theme_editor.js - the page "Build your theme": two colours make a whole theme, pictures are optional. Works without
// internet: the starter theme and the check come from nbt_web.py (nbt_mytheme.py), the pictures are cut to size here.
// Everything the person changes lives in `own`; the theme is put together from the starter and `own` (theme_file.js).
import {
    assemble, background, drawHome, ownParts, pictureFor, starterOf, themeZip, unzip, withPreview,
} from "./theme_file.js";

// English: [Ukrainian, Russian]
const TEXTS = {
    "Build your theme": ["Збери свою тему", "Собери свою тему"],
    "Two colours are enough for a whole theme. Pictures are optional: a place without one stays as the preview shows it.": [
        "Двох кольорів досить для цілої теми. Картинки за бажанням: місце без картинки лишається таким, як на прев'ю.",
        "Двух цветов хватит на целую тему. Картинки по желанию: место без картинки остаётся таким, как на превью."],
    "The preview is approximate: the car draws its own icons and pictures in the cards.": [
        "Вигляд приблизний: значки й картинки в картках авто малює своє.",
        "Вид приблизительный: значки и картинки в карточках авто рисует своё."],
    "Colours": ["Кольори", "Цвета"],
    "Main colour": ["Головний колір", "Главный цвет"],
    "Second colour": ["Другий колір", "Второй цвет"],
    "Background": ["Фон", "Фон"],
    "One picture for the whole screen, best 1440 × 540 or larger. PNG, JPEG or WebP; it is cut to size here.": [
        "Одна картинка на весь екран, найкраще 1440 × 540 або більша. PNG, JPEG чи WebP; до розміру її обріже програма.",
        "Одна картинка на весь экран, лучше всего 1440 × 540 или больше. PNG, JPEG или WebP; до размера её обрежет программа."],
    "Position": ["Положення", "Положение"],
    "Darkening": ["Затемнення", "Затемнение"],
    "About the theme": ["Про тему", "О теме"],
    "Name": ["Назва", "Название"],
    "Version": ["Версія", "Версия"],
    "Author": ["Автор", "Автор"],
    "Description": ["Опис", "Описание"],
    "My theme": ["Моя тема", "Моя тема"],
    "Pictures": ["Картинки", "Картинки"],
    "Any size will do, the program cuts it. Icons need a transparent background.": [
        "Підійде будь-який розмір, програма обріже сама. Значкам потрібне прозоре тло.",
        "Подойдёт любой размер, программа обрежет сама. Значкам нужен прозрачный фон."],
    "Icons": ["Значки", "Значки"],
    "Pictures in the cards": ["Картинки в картках", "Картинки в карточках"],
    "Cards and buttons": ["Картки й кнопки", "Карточки и кнопки"],
    "Lines and light": ["Лінії та світло", "Линии и свет"],
    "Choose": ["Вибрати", "Выбрать"],
    "Reset": ["Скинути", "Сбросить"],
    "{w} × {h}": ["{w} × {h}", "{w} × {h}"],
    "{w} × {h}, transparent background": ["{w} × {h}, прозоре тло", "{w} × {h}, прозрачный фон"],
    "The car's own picture in this colour.": [
        "Рідна картинка авто цього кольору.", "Родная картинка авто этого цвета."],
    "This file is not a picture the browser can open.": [
        "Цей файл не є картинкою, яку може відкрити браузер.", "Этот файл не картинка, которую может открыть браузер."],
    "{file}: {w} × {h}, smaller than needed, it will look blurred.": [
        "{file}: {w} × {h}, менша, ніж треба, буде розмита.", "{file}: {w} × {h}, меньше, чем нужно, будет размыта."],
    "{file}: no transparent background, it will show as a rectangle.": [
        "{file}: нема прозорого тла, буде видно прямокутник.",
        "{file}: нет прозрачного фона, будет виден прямоугольник."],
    "{file}: fits.": ["{file}: підходить.", "{file}: подходит."],
    "Install through App Installer": ["Поставити через App Installer", "Установить через App Installer"],
    "Install over SSH": ["Поставити по SSH", "Установить по SSH"],
    "Save as a file": ["Зберегти файлом", "Сохранить файлом"],
    "Keep in my themes": ["Додати в мої теми", "Добавить в мои темы"],
    "The car needs the Themes app 0.3.4 or newer. After the install open Themes on iDrive and pick your theme. The file can be passed on or uploaded to nbte.online later.": [
        "У машині має бути застосунок Themes 0.3.4 або новіший. Після встановлення відкрий Themes на iDrive і вибери свою тему. Файл можна передати комусь або згодом завантажити на nbte.online.",
        "В машине должно быть приложение Themes 0.3.4 или новее. После установки открой Themes на iDrive и выбери свою тему. Файл можно передать кому-то или позже загрузить на nbte.online."],
    "Installing through App Installer needs a pairing with the car first.": [
        "Для встановлення через App Installer спершу спаруй комп'ютер з машиною.",
        "Для установки через App Installer сначала сопряги компьютер с машиной."],
    "Give the theme a name first.": ["Спершу дай темі назву.", "Сначала дай теме название."],
    "Kept in my themes.": ["Додано в мої теми.", "Добавлено в мои темы."],
    "The file is in the downloads of the browser.": ["Файл у завантаженнях браузера.", "Файл в загрузках браузера."],
    "The install has started, the result is in the log below.": [
        "Встановлення почалося, результат буде в журналі нижче.",
        "Установка началась, результат будет в журнале ниже."],
    "Install the theme \"{what}\" through App Installer": [
        "Поставити тему «{what}» через App Installer", "Установить тему «{what}» через App Installer"],
    "Install the theme \"{what}\" over SSH to {host}": [
        "Поставити тему «{what}» по SSH на {host}", "Установить тему «{what}» по SSH на {host}"],
    "My themes": ["Мої теми", "Мои темы"],
    "Kept on this computer.": ["Зберігаються на цьому комп'ютері.", "Хранятся на этом компьютере."],
    "Open": ["Відкрити", "Открыть"],
    "Delete": ["Видалити", "Удалить"],
    "Open a file": ["Відкрити файл", "Открыть файл"],
    "Start a new one": ["Почати нову", "Начать новую"],
    "Delete the theme \"{what}\" from this computer? It cannot be restored. The car keeps it if it is installed there.": [
        "Видалити тему «{what}» з цього комп'ютера? Відновити її не можна. Якщо вона стоїть у машині, там вона лишиться.",
        "Удалить тему «{what}» с этого компьютера? Восстановить её нельзя. Если она стоит в машине, там она останется."],
    "You already have a theme called \"{what}\". Replace it?": [
        "Тема «{what}» у тебе вже є. Замінити її?", "Тема «{what}» у тебя уже есть. Заменить её?"],
    "The changes are not saved. Leave this theme?": [
        "Зміни не збережені. Покинути цю тему?", "Изменения не сохранены. Оставить эту тему?"],
    "This file is not a theme: a .zip with theme.json inside is needed.": [
        "Цей файл не є темою: потрібен .zip, у якому є theme.json.",
        "Этот файл не тема: нужен .zip, в котором есть theme.json."],
    "The installer program did not answer.": [
        "Програма інсталятора не відповіла.", "Программа установщика не ответила."],
    "Media card": ["Картка Media", "Карточка Media"],
    "Communication card": ["Картка Communication", "Карточка Communication"],
    "ConnectedDrive card": ["Картка ConnectedDrive", "Карточка ConnectedDrive"],
    "My Vehicle card": ["Картка My Vehicle", "Карточка My Vehicle"],
    "Notifications card": ["Картка Notifications", "Карточка Notifications"],
    "Navigation card": ["Картка Navigation", "Карточка Navigation"],
    "Fuel, on the My Vehicle card": ["Пальне, на картці My Vehicle", "Топливо, на карточке My Vehicle"],
    "Average speed, on the My Vehicle card": [
        "Середня швидкість, на картці My Vehicle", "Средняя скорость, на карточке My Vehicle"],
    "Home button, left of the cards": ["Кнопка «додому», зліва від карток", "Кнопка «домой», слева от карточек"],
    "Overview button, left of the first card": [
        "Кнопка огляду, зліва від першої картки", "Кнопка обзора, слева от первой карточки"],
    "Shadow behind the home button": ["Тінь за кнопкою «додому»", "Тень за кнопкой «домой»"],
    "Media without a cover": ["Media без обкладинки", "Media без обложки"],
    "Frame around the cover": ["Рамка навколо обкладинки", "Рамка вокруг обложки"],
    "ConnectedDrive, the globe": ["ConnectedDrive, глобус", "ConnectedDrive, глобус"],
    "Notifications, the number is drawn over it": [
        "Notifications, поверх малюється число", "Notifications, поверх рисуется число"],
    "Card, left half (the car mirrors it)": [
        "Картка, ліва половина (авто її віддзеркалює)", "Карточка, левая половина (авто её отражает)"],
    "Small arrow on a card": ["Мала стрілка на картці", "Маленькая стрелка на карточке"],
    "Arrow at the edge of the screen": ["Стрілка на краю екрана", "Стрелка на краю экрана"],
    "Arrow at the edge, pressed": ["Стрілка на краю, натиснута", "Стрелка на краю, нажатая"],
    "Line on the Notifications card": ["Лінія на картці Notifications", "Линия на карточке Notifications"],
    "Horizon line": ["Лінія горизонту", "Линия горизонта"],
    "Horizon line, soft": ["Лінія горизонту, м'яка", "Линия горизонта, мягкая"],
    "Light on the horizon (black hides it)": [
        "Світло на горизонті (чорне його ховає)", "Свет на горизонте (чёрное его прячет)"],
    "Glow in the background (black hides it)": ["Сяйво у фоні (чорне його ховає)", "Сияние в фоне (чёрное его прячет)"],
    "Glow around the selected card": ["Сяйво навколо вибраної картки", "Сияние вокруг выбранной карточки"],
    "Reflection under a card": ["Відбиття під карткою", "Отражение под карточкой"],
    "Reflection under the selected card": ["Відбиття під вибраною карткою", "Отражение под выбранной карточкой"],
};
const ROLES = [
    ["Icons", {
        "icon.media": "Media card", "icon.communication": "Communication card", "icon.navigation": "Navigation card",
        "icon.connecteddrive": "ConnectedDrive card", "icon.myvehicle": "My Vehicle card",
        "icon.notifications": "Notifications card", "icon.fuel": "Fuel, on the My Vehicle card",
        "icon.speed": "Average speed, on the My Vehicle card" }],
    ["Pictures in the cards", {
        "picture.cover": "Media without a cover", "picture.coverframe": "Frame around the cover",
        "picture.connecteddrive": "ConnectedDrive, the globe",
        "picture.notifications": "Notifications, the number is drawn over it" }],
    ["Cards and buttons", {
        "tile.card": "Card, left half (the car mirrors it)", "tile.arrow": "Small arrow on a card",
        "button.home": "Home button, left of the cards", "button.overview": "Overview button, left of the first card",
        "button.backdrop": "Shadow behind the home button", "button.arrow": "Arrow at the edge of the screen",
        "button.arrow.pressed": "Arrow at the edge, pressed" }],
    ["Lines and light", {
        "line.notifications": "Line on the Notifications card", "line.horizon": "Horizon line",
        "line.horizon.soft": "Horizon line, soft", "line.horizon.light": "Light on the horizon (black hides it)",
        "background.glow": "Glow in the background (black hides it)", "tile.glow": "Glow around the selected card",
        "tile.reflection": "Reflection under a card", "tile.reflection.focus": "Reflection under the selected card" }],
];
["uk", "ru"].forEach((code, n) => Object.assign(NBT.TEXTS[code],
    Object.fromEntries(Object.entries(TEXTS).map(([text, words]) => [text, words[n]]))));

const { t, el } = NBT, page = NBT.$("my-theme"), HEX = /^#[0-9a-f]{6}$/i;
const PAGE = "theme", ACCENT = "#4FA8FF", SECOND = "#38E1FF";
const fresh = () => ({ about: { name: "", version: "1.0", author: "", about: "" }, accent: ACCENT, second: SECOND,
                       own: { colours: {}, pictures: {}, extra: {}, files: {} }, notes: {} });
let work = fresh(), starter = null, photo = null, down = 50, dark = 35;    // photo: the chosen background, not yet cut
let changed = false, keptAs = "", says = ["", ""], shownLang = "", ui = {};

// ---- one thing at a time: colours, pictures and saving wait for each other in the order they were asked for ----
let queue = Promise.resolve();
const waiting = new Map();      // what a slider or a colour field will ask for in a moment
const inTurn = (job) => { const run = queue.then(job); queue = run.catch(() => {}); return run; };
function soon(what, ms, job) {
    if (waiting.has(what)) clearTimeout(waiting.get(what).timer);
    const go = () => { waiting.delete(what); return inTurn(job).catch(tell); };
    waiting.set(what, { go, timer: setTimeout(go, ms) });
}
async function settled() {
    for (const { go, timer } of [...waiting.values()]) { clearTimeout(timer); go(); }
    await queue;
}

const say = (kind, text) => { says = [kind, text]; showState(); };
const tell = (error) =>
    say("bad", error instanceof TypeError ? t("The installer program did not answer.") : error.message);

async function ask(path, body) {
    const headers = { "X-Token": NBT.token, "X-Lang": NBT.lang() };
    const answer = await fetch(path, body
        ? { method: "POST", headers: { ...headers, "Content-Type": "application/zip" }, body }
        : { headers });
    if (!answer.ok) throw new Error((await answer.json().catch(() => ({}))).error || String(answer.status));
    return answer;
}
async function loadStarter() {
    const { accent, second } = work;
    const answer = await ask(`/api/theme-starter?accent=${accent.slice(1)}&second=${second.slice(1)}`);
    starter = starterOf(await answer.json());
}
const name = () => work.about.name.trim();
const built = () => assemble(starter, { ...work.about, name: name() || t("My theme"), marker: work.accent }, work.own);

function touched() {
    changed = true;
    if (says[1]) say("", "");
    refresh();
}
function refresh() {
    if (!starter) return;
    drawHome(ui.canvas, built()).catch(tell);
    for (const [role, row] of Object.entries(ui.rows)) row(role);
    ui.photoReset.hidden = !work.own.pictures["background.sky"];
    ui.photoMore.hidden = !photo;
}

// ---- pictures ----
const openPicture = (file) => createImageBitmap(file).catch(() => {
    throw new Error(t("This file is not a picture the browser can open."));
});

function transparent(bitmap) {
    const canvas = Object.assign(document.createElement("canvas"), { width: 64, height: 64 });
    const pen = canvas.getContext("2d");
    pen.drawImage(bitmap, 0, 0, 64, 64);
    const { data } = pen.getImageData(0, 0, 64, 64);
    for (let i = 3; i < data.length; i += 4) if (data[i] < 250) return true;
    return false;
}
// What the row of a picture says about the chosen file: [class, English text, values]. A warning does not stop it.
function verdict(file, bitmap, role) {
    const values = { file: file.name, w: bitmap.width, h: bitmap.height };
    if (role.alpha && !transparent(bitmap))
        return ["warn", "{file}: no transparent background, it will show as a rectangle.", values];
    if (bitmap.width < role.size[0] || bitmap.height < role.size[1])
        return ["warn", "{file}: {w} × {h}, smaller than needed, it will look blurred.", values];
    return ["ok", "{file}: fits.", values];
}
async function choosePicture(role, file) {
    try {
        const bitmap = await openPicture(file), place = starter.roles[role];
        const data = await pictureFor(bitmap, place);
        work.own.pictures[role] = { name: `my-${role.replaceAll(".", "-")}.png`, data };
        work.notes[role] = verdict(file, bitmap, place);
        touched();
    } catch (error) {
        work.notes[role] = ["bad", "This file is not a picture the browser can open.", {}];   // the old choice stays
        refresh();
    }
}
async function chooseBackground(file) {
    photo = await openPicture(file);
    work.notes.background = verdict(file, photo, { size: [1440, 540] });
    await cutBackground();
}
async function cutBackground() {
    if (!photo) return;
    const { sky, floor } = await background(photo, starter.roles, down / 100, dark / 100);
    work.own.pictures["background.sky"] = { name: "my-sky.png", data: sky };
    work.own.pictures["background.floor"] = { name: "my-floor.png", data: floor };
    touched();
}
function resetBackground() {
    photo = null;
    for (const key of ["background.sky", "background.floor"]) delete work.own.pictures[key];
    delete work.notes.background;
    touched();
}

// ---- opening, keeping, installing ----
const mayLeave = () => !changed || confirm(t("The changes are not saved. Leave this theme?"));

async function begin(next, kept) {
    work = next; photo = null; down = 50; dark = 35; changed = false; keptAs = kept; says = ["", ""];
    await loadStarter();
}
async function openZip(blob, kept) {
    let theme, files;
    try {
        files = await unzip(new Uint8Array(await blob.arrayBuffer()));
        theme = JSON.parse(new TextDecoder().decode(files["theme.json"]));
        if (!theme || typeof theme !== "object" || !files["theme.json"]) throw new Error();
    } catch (error) {
        throw new Error(t("This file is not a theme: a .zip with theme.json inside is needed."));
    }
    const colours = theme.colours || {}, next = fresh(), word = (value) => (typeof value === "string" ? value : "");
    next.accent = [colours.Highlighted_Active, theme.marker].find((c) => HEX.test(c)) || ACCENT;
    next.second = [colours["Status_Time_Active/2"]].find((c) => HEX.test(c)) || SECOND;
    // The next version of a theme of one's own: the car then shows that it is a new one.
    const version = word(theme.version) || "1.0";
    next.about = { name: word(theme.name), author: word(theme.author), about: word(theme.about),
                   version: kept ? version.replace(/\d+$/, (n) => +n + 1) : version };
    await begin(next, kept ? next.about.name : "");
    work.own = ownParts(theme, files, starter);
    draw();
}
async function pack() {
    await settled();
    return themeZip(await withPreview(built()));
}
// Checks the theme and puts it among the packages of this computer; its package name, "" when the person said no.
async function keep() {
    if (!name()) {
        ui.name.focus();
        throw new Error(t("Give the theme a name first."));
    }
    const taken = NBT.state().my_themes.some((row) => row.title.toLowerCase() === name().toLowerCase());
    if (taken && keptAs !== name()
        && !confirm(t("You already have a theme called \"{what}\". Replace it?", { what: name() }))) return "";
    const { app } = await (await ask("/api/my-theme", await pack())).json();
    changed = false; keptAs = name();
    return app;
}
async function install(via) {
    const what = { what: name() || t("My theme"), host: NBT.state().ssh.host };
    if (name() && !NBT.confirmWrite(via ? t("Install the theme \"{what}\" over SSH to {host}", what)
        : t("Install the theme \"{what}\" through App Installer", what))) return;
    const app = await keep();
    if (!app) return;
    const answer = await NBT.api("/api/app", { action: "install", name: app, ...(via ? { via } : {}) });
    if (answer.error) throw new Error(answer.error);
    say("ok", t("The install has started, the result is in the log below."));
}
async function download() {
    const file = (name() || "my-theme").replace(/[\\/:*?"<>|]/g, "-") + ".zip";
    const link = el("a", { href: URL.createObjectURL(await pack()), download: file });
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    changed = false;
    say("ok", t("The file is in the downloads of the browser."));
}

// ---- the page ----
const act = (job) => () => { Promise.resolve().then(job).catch(tell); };
const button = (label, job, quiet) => el("button", { onclick: act(job), ...(quiet ? { class: "quiet" } : {}) }, label);

function filePicker(label, accept, take) {
    const input = el("input", { type: "file", accept, hidden: "" });
    input.onchange = () => {
        const [file] = input.files;
        input.value = "";
        if (file) act(() => inTurn(() => take(file)))();
    };
    const open = el("button", { class: "quiet", onclick: () => input.click() }, label);
    return el("span", {}, open, input);
}
function field(label, key, size) {
    const input = el("input", { maxlength: size });
    input.value = work.about[key];
    input.oninput = () => { work.about[key] = input.value; changed = true; };
    if (key === "name") ui.name = input;
    return el("label", { class: "field " + key }, label, input);
}
function colourField(label, key) {
    const input = el("input", { type: "color" });
    input.value = work[key].toLowerCase();
    input.oninput = () => {
        work[key] = input.value.toUpperCase();
        changed = true;
        soon("colours", 200, async () => { await loadStarter(); touched(); });
    };
    return el("label", {}, input, label);
}
function slider(label, max, value, set) {
    const input = el("input", { type: "range", min: 0, max });
    input.value = value;
    input.oninput = () => { set(+input.value); soon("background", 150, cutBackground); };
    return el("label", { class: "field" }, label, input);
}
function showNote(place, note) {
    place.className = "note " + (note ? note[0] : "");
    place.textContent = note ? t(note[1], note[2]) : "";
}
function pictureRow(role, label) {
    const { size: [w, h], alpha } = starter.roles[role], thumb = el("span", { class: "thumb" }), note = el("div");
    const reset = button(t("Reset"), () => {
        delete work.own.pictures[role];
        delete work.notes[role];
        touched();
    }, true);
    let shown = null, address = "";
    ui.rows[role] = () => {
        const { theme, files } = built(), value = theme.pictures[role], data = files[value];
        if ((data || value) !== shown) {                        // a new address only for a new picture
            shown = data || value;
            URL.revokeObjectURL(address);
            address = data ? URL.createObjectURL(new Blob([data], { type: "image/png" })) : "";
            thumb.style.background = !data && value ? value : "";
            thumb.replaceChildren(...(data ? [el("img", { src: address, alt: "" })] : []));
        }
        reset.hidden = !(role in work.own.pictures);
        showNote(note, work.notes[role] || (data || !value ? null : ["", "The car's own picture in this colour.", {}]));
    };
    return el("div", { class: "picture" }, thumb,
        el("div", { class: "what" }, t(label), el("div", { class: "hint" },
            t(alpha ? "{w} × {h}, transparent background" : "{w} × {h}", { w, h })), note),
        filePicker(t("Choose"), "image/*", (file) => choosePicture(role, file)), reset);
}
function backgroundPart() {
    ui.photoReset = button(t("Reset"), resetBackground, true);
    ui.photoMore = el("div", { class: "row" }, slider(t("Position"), 100, down, (n) => { down = n; }),
                      slider(t("Darkening"), 80, dark, (n) => { dark = n; }));
    const note = el("div");
    ui.rows.background = () => showNote(note, work.notes.background);
    return [el("h3", {}, t("Background")),
        el("p", { class: "hint" },
            t("One picture for the whole screen, best 1440 × 540 or larger. PNG, JPEG or WebP; it is cut to size here.")),
        el("div", { class: "row" }, filePicker(t("Choose"), "image/*", chooseBackground), ui.photoReset),
        note, ui.photoMore];
}
function finishPart() {
    ui.deck = button(t("Install through App Installer"), () => install(""));
    ui.ssh = button(t("Install over SSH"), () => install("ssh"));
    ui.keep = button(t("Keep in my themes"), async () => {
        if (await keep()) say("ok", t("Kept in my themes."));
    }, true);
    ui.needs = el("p", { class: "hint" }, t("Installing through App Installer needs a pairing with the car first."));
    ui.says = el("div", { class: "result", role: "status" });
    return [el("div", { class: "row finish" }, ui.deck, ui.ssh, ui.keep, button(t("Save as a file"), download, true)),
        ui.says, ui.needs,
        el("p", { class: "hint" }, t("The car needs the Themes app 0.3.4 or newer. After the install open Themes on iDrive and pick your theme. The file can be passed on or uploaded to nbte.online later."))];
}
function draw() {
    if (!starter) return;
    shownLang = NBT.lang();
    ui = { rows: {}, canvas: el("canvas", { width: 1440, height: 540 }), mine: el("div") };
    page.replaceChildren(el("h2", {}, t("Build your theme")),
        el("p", { class: "hint" },
            t("Two colours are enough for a whole theme. Pictures are optional: a place without one stays as the preview shows it.")),
        ui.mine, ui.canvas,
        el("p", { class: "hint" }, t("The preview is approximate: the car draws its own icons and pictures in the cards.")),
        el("h3", {}, t("Colours")),
        el("div", { class: "row" }, colourField(t("Main colour"), "accent"), colourField(t("Second colour"), "second")),
        ...backgroundPart(), el("h3", {}, t("About the theme")),
        el("div", { class: "row" }, field(t("Name"), "name", 32), field(t("Version"), "version", 16),
            field(t("Author"), "author", 40),
           field(t("Description"), "about", 120)),
        el("h3", {}, t("Pictures")),
        el("p", { class: "hint" }, t("Any size will do, the program cuts it. Icons need a transparent background.")),
        ...ROLES.map(([title, roles], n) => el("details", n ? {} : { open: "" }, el("summary", {}, t(title)),
            ...Object.entries(roles).map(([role, label]) => pictureRow(role, label)))),
        ...finishPart());
    refresh();
    showState();
}
function myThemes(rows) {
    const key = JSON.stringify([shownLang, rows]);
    if (ui.mine.dataset.k === key) return;
    ui.mine.dataset.k = key;
    ui.mine.replaceChildren(el("div", { class: "row" },
        filePicker(t("Open a file"), ".zip", (file) => mayLeave() && openZip(file, false)),
        button(t("Start a new one"), () => mayLeave() && inTurn(async () => {
                await begin(fresh(), "");
                draw();
            }), true)),
        ...(rows.length ? [el("h3", {}, t("My themes")), el("p", { class: "hint" }, t("Kept on this computer.")),
            el("div", { class: "mine" }, ...rows.map(myTheme))] : []));
}
function myTheme(row) {
    const open = () => mayLeave() && inTurn(async () =>
        openZip(await (await ask("/api/my-theme?app=" + row.name)).blob(), true));
    const drop = async () => {
        if (!confirm(t(
            "Delete the theme \"{what}\" from this computer? It cannot be restored. The car keeps it if it is installed there.",
            { what: row.title }))) return;
        const answer = await NBT.api("/api/my-theme/remove", { name: row.name });
        if (answer.error) throw new Error(answer.error);
    };
    return el("div", {}, el("img", { src: `/look/${row.name}/${row.preview}?${row.changed}`, alt: "" }),
        el("div", {}, row.title, " ", el("span", { class: "hint" }, row.version)),
        el("div", { class: "row" }, button(t("Open"), open, true), button(t("Delete"), drop, true)));
}
function showState() {
    const st = NBT.state();
    if (!ui.says || !st) return;
    ui.says.className = "result " + says[0];
    ui.says.textContent = says[1];
    ui.needs.hidden = !!st.deck;
    ui.deck.disabled = !!st.busy || !st.deck;
    ui.ssh.disabled = ui.keep.disabled = !!st.busy;
    myThemes(st.my_themes);
}

const tab = NBT.$("my-theme-open");
tab.onclick = () => {
    NBT.page = PAGE;
    NBT.render();
    page.scrollIntoView({ block: "nearest" });
    if (!starter) act(() => inTurn(async () => { await loadStarter(); draw(); }))();
};
NBT.hooks.push({ render: () => {
    tab.hidden = false;
    tab.textContent = t("Build your theme");
    tab.classList.toggle("cur", NBT.page === PAGE);
    page.hidden = NBT.page !== PAGE;
    if (page.hidden || !starter) return;
    if (shownLang !== NBT.lang()) draw(); else showState();
} });
window.addEventListener("beforeunload", (event) => { if (changed) event.preventDefault(); });
NBT.render();
