// app.js - the screen of nbt_web.py: one step at a time. The backend owns the steps (instructions, buttons, checks);
// this file only shows them, polls /api/state and sends button presses. No logic of its own.
"use strict";
const TOKEN = location.hash.slice(1);
const $ = (id) => document.getElementById(id);
let since = -1, st = null, formFilled = false;
// Add-ons (the lab's page) register here: body(action) -> extra fields of a step request, confirm(action) -> false
// to cancel, render(st) after every render.
// page: "" while a step is shown, else the name of the page that stands in its place (theme_editor.js).
const NBT = window.NBT = { hooks: [], page: "" };
let cur = +(localStorage.getItem("nbt-step") || 0);

// ---- languages ----
// English is the source: it stands in the markup and in this script, and TEXTS maps it to the others. The backend
// words its own texts (steps, checks, the log): every request names the language of the page in X-Lang.
const TEXTS = {
    uk: {
        "Copy": "Копіювати",
        "Copied": "Скопійовано",
        "macOS, Terminal": "macOS, Термінал",
        "Windows, PowerShell as administrator": "Windows, PowerShell від адміністратора",
        "Take it away again:": "Прибрати назад:",
        "Windows, by hand in the adapter settings": "Windows, вручну в параметрах адаптера",
        "The three Windows windows, in order": "Три вікна Windows по порядку",
        "The target is the running emulator, not a car. Steps it cannot do are marked.": "Ціль — запущений емулятор, не авто. Кроки, яких він не вміє, позначені.",
        "emulator": "емулятор",
        "Language": "Мова",
        "close": "закрити",
        "Pairing code": "Код сполучення",
        "Press Approve on iDrive only if it shows the same code.": "Тисни Approve на iDrive, тільки якщо там той самий код.",
        "Address": "Адреса",
        "User": "Користувач",
        "Password": "Пароль",
        "(unchanged)": "(без змін)",
        "Save": "Зберегти",
        "Read installed apps": "Прочитати встановлені застосунки",
        "Update the list from nbte.online": "Оновити список з nbte.online",
        "Community apps (NBTFoundry)": "Застосунки спільноти (NBTFoundry)",
        "Made by other people; we have not tested them.": "Їх зробили інші люди, ми не перевіряли.",
        "From the author's release, signature checked in the car.": "З релізу автора; підпис звіряє авто.",
        "Version": "Версія",
        "alpha": "альфа",
        "Forget this car": "Забути це авто",
        "App": "Застосунок",
        "Here": "Тут",
        "On the car": "На авто",
        "Backups": "Бекапи",
        "State": "Стан",
        "Through App Installer every change waits for an Approve on iDrive, and the previous version stays for \"Roll back\". The \"SSH: ...\" buttons write directly, with a backup in ~/nbt-backup/car-plugins.": "Через App Installer кожна зміна чекає Approve на iDrive, попередня версія лишається для «Відкотити». Кнопки «SSH: …» пишуть напряму, з бекапом у ~/nbt-backup/car-plugins.",
        "← Back": "← Назад",
        "Check": "Перевірити",
        "Next →": "Далі →",
        "Skip →": "Пропустити →",
        "Log": "Лог",
        "not installed": "не встановлено",
        "up to date": "актуальна",
        "update available": "є оновлення",
        "on car only": "тільки на авто",
        "installed": "встановлено",
        "removed (backup)": "видалено (є бекап)",
        "newer on car": "на авто новіша",
        "in development": "у розробці",
        "The target is the emulator, not a car.": "Ціль — емулятор, не авто.",
        "Before writing to the car: engine running or a charger on the battery; keep the ignition on while it writes.": "Перед записом в авто: двигун працює або на АКБ зарядка, не вимикай запалювання, поки йде запис.",
        "Install Browser and its engine (61 MB from GitHub) over SSH to {host}":
            "Встановити Browser і його рушій (61 МБ з GitHub) через SSH на {host}",
        "Install {what} over SSH to {host}": "Встановити {what} через SSH на {host}",
        "Remove {what} over SSH from {host}": "Видалити {what} через SSH з {host}",
        "Install {what}": "Встановити {what}",
        "Remove {what}": "Видалити {what}",
        "More themes ({n})": "Ще теми ({n})",
        "SSH: install all themes": "SSH: встановити всі теми",
        "Install all themes over SSH to {host}": "Встановити всі теми через SSH на {host}",
        "Themes to install over SSH: {n} of {all}, {mb} MB": "Теми для встановлення через SSH: {n} з {all}, {mb} МБ",
        "Select all": "Вибрати всі",
        "Clear all": "Зняти всі",
        "Unticked themes leave the car at the next SSH install.": "Теми без позначки зникнуть з авто.",
        "Roll back {what}": "Відкотити {what}",
        "A name for this computer on the car": "Як назвати цей комп'ютер на авто",
        "Does not work in the emulator: {why}": "Не працює в емуляторі: {why}",
        "Does not work in the emulator: {why}. This step is for the car only.": "Не працює в емуляторі: {why}. Цей крок — тільки на авто.",
        "Step {n} of {total}": "Крок {n} з {total}",
        " · does not work in the emulator": " · не працює в емуляторі",
        " · can be skipped": " · можна пропустити",
        "Not checked yet — press \"Check\".": "Ще не перевіряли — тисни «Перевірити».",
        "Update": "Оновити",
        "Install": "Встановити",
        "Remove": "Видалити",
        "Roll back": "Відкотити",
        "SSH: install": "SSH: встановити",
        "SSH: remove": "SSH: видалити",
        "SSH: browser engine": "SSH: рушій браузера",
        "Download the browser engine (61 MB, from its author's GitHub release) and write it to {host} over SSH": "Завантажити рушій браузера (61 МБ, з релізу автора на GitHub) і записати на {host} через SSH",
        "Paired with {host}:{port} as \"{name}\" ({when})": "Сполучено з {host}:{port} як «{name}» ({when})",
        "Not paired with {host}:{port} yet (the \"Pair with App Installer\" step) — the SSH buttons remain.": "З {host}:{port} ще не сполучено (крок «Сполучити з App Installer») — лишаються кнопки SSH.",
        "Open the address nbt_web.py printed (it carries the key after #).": "Відкрий адресу, яку надрукував nbt_web.py (у ній ключ після #).",
        "the installer program is not running (start nbt_web.py)": "програма інсталера не запущена (запусти nbt_web.py)",
        "Forget the pairing with this car?": "Забути сполучення з цим авто?",
    },
    ru: {
        "Copy": "Копировать",
        "Copied": "Скопировано",
        "macOS, Terminal": "macOS, Терминал",
        "Windows, PowerShell as administrator": "Windows, PowerShell от администратора",
        "Take it away again:": "Убрать обратно:",
        "Windows, by hand in the adapter settings": "Windows, вручную в параметрах адаптера",
        "The three Windows windows, in order": "Три окна Windows по порядку",
        "The target is the running emulator, not a car. Steps it cannot do are marked.": "Цель — запущенный эмулятор, не авто. Шаги, которых он не умеет, отмечены.",
        "emulator": "эмулятор",
        "Language": "Язык",
        "close": "закрыть",
        "Pairing code": "Код сопряжения",
        "Press Approve on iDrive only if it shows the same code.": "Нажимай Approve на iDrive, только если там тот же код.",
        "Address": "Адрес",
        "User": "Пользователь",
        "Password": "Пароль",
        "(unchanged)": "(без изменений)",
        "Save": "Сохранить",
        "Read installed apps": "Прочитать установленные приложения",
        "Update the list from nbte.online": "Обновить список с nbte.online",
        "Community apps (NBTFoundry)": "Приложения сообщества (NBTFoundry)",
        "Made by other people; we have not tested them.": "Их сделали другие люди, мы не проверяли.",
        "From the author's release, signature checked in the car.": "Из релиза автора; подпись сверяет авто.",
        "Version": "Версия",
        "alpha": "альфа",
        "Forget this car": "Забыть это авто",
        "App": "Приложение",
        "Here": "Здесь",
        "On the car": "На авто",
        "Backups": "Бэкапы",
        "State": "Состояние",
        "Through App Installer every change waits for an Approve on iDrive, and the previous version stays for \"Roll back\". The \"SSH: ...\" buttons write directly, with a backup in ~/nbt-backup/car-plugins.": "Через App Installer каждое изменение ждёт Approve на iDrive, предыдущая версия остаётся для «Откатить». Кнопки «SSH: …» пишут напрямую, с бэкапом в ~/nbt-backup/car-plugins.",
        "← Back": "← Назад",
        "Check": "Проверить",
        "Next →": "Далее →",
        "Skip →": "Пропустить →",
        "Log": "Лог",
        "not installed": "не установлено",
        "up to date": "актуальная",
        "update available": "есть обновление",
        "on car only": "только на авто",
        "installed": "установлено",
        "removed (backup)": "удалено (есть бэкап)",
        "newer on car": "на авто новее",
        "in development": "в разработке",
        "The target is the emulator, not a car.": "Цель — эмулятор, не авто.",
        "Before writing to the car: engine running or a charger on the battery; keep the ignition on while it writes.": "Перед записью в авто: двигатель работает или на АКБ зарядка, не выключай зажигание, пока идёт запись.",
        "Install Browser and its engine (61 MB from GitHub) over SSH to {host}":
            "Установить Browser и его движок (61 МБ с GitHub) через SSH на {host}",
        "Install {what} over SSH to {host}": "Установить {what} через SSH на {host}",
        "Remove {what} over SSH from {host}": "Удалить {what} через SSH с {host}",
        "Install {what}": "Установить {what}",
        "Remove {what}": "Удалить {what}",
        "More themes ({n})": "Ещё темы ({n})",
        "SSH: install all themes": "SSH: установить все темы",
        "Install all themes over SSH to {host}": "Установить все темы через SSH на {host}",
        "Themes to install over SSH: {n} of {all}, {mb} MB": "Темы для установки через SSH: {n} из {all}, {mb} МБ",
        "Select all": "Выбрать все",
        "Clear all": "Снять все",
        "Unticked themes leave the car at the next SSH install.": "Темы без отметки исчезнут из авто.",
        "Roll back {what}": "Откатить {what}",
        "A name for this computer on the car": "Как назвать этот компьютер на авто",
        "Does not work in the emulator: {why}": "Не работает в эмуляторе: {why}",
        "Does not work in the emulator: {why}. This step is for the car only.": "Не работает в эмуляторе: {why}. Этот шаг — только на авто.",
        "Step {n} of {total}": "Шаг {n} из {total}",
        " · does not work in the emulator": " · не работает в эмуляторе",
        " · can be skipped": " · можно пропустить",
        "Not checked yet — press \"Check\".": "Ещё не проверяли — нажми «Проверить».",
        "Update": "Обновить",
        "Install": "Установить",
        "Remove": "Удалить",
        "Roll back": "Откатить",
        "SSH: install": "SSH: установить",
        "SSH: remove": "SSH: удалить",
        "SSH: browser engine": "SSH: движок браузера",
        "Download the browser engine (61 MB, from its author's GitHub release) and write it to {host} over SSH": "Скачать движок браузера (61 МБ, из релиза автора на GitHub) и записать на {host} по SSH",
        "Paired with {host}:{port} as \"{name}\" ({when})": "Сопряжено с {host}:{port} как «{name}» ({when})",
        "Not paired with {host}:{port} yet (the \"Pair with App Installer\" step) — the SSH buttons remain.": "С {host}:{port} ещё не сопряжено (шаг «Сопрячь с App Installer») — остаются кнопки SSH.",
        "Open the address nbt_web.py printed (it carries the key after #).": "Открой адрес, который напечатал nbt_web.py (в нём ключ после #).",
        "the installer program is not running (start nbt_web.py)": "программа установщика не запущена (запусти nbt_web.py)",
        "Forget the pairing with this car?": "Забыть сопряжение с этим авто?",
    },
};
const LANGS = ["en", "uk", "ru"];
// The choice: ?lang= in the address, then the one saved under the key the emulator page uses, then the browser's.
let lang = new URLSearchParams(location.search).get("lang") || localStorage.getItem("idrive-lang");
if (!LANGS.includes(lang)) lang = LANGS.find((code) => (navigator.language || "").toLowerCase().startsWith(code)) || "en";
// t("Step {n} of {total}", { n: 1, total: 14 }): the text in the chosen language with its {names} filled in.
const t = (text, values) => {
    const found = (TEXTS[lang] && TEXTS[lang][text]) || text;
    return values ? found.replace(/\{(\w+)\}/g, (_, name) => values[name]) : found;
};
// The texts of the markup, collected once, before the script fills anything in: text nodes and the attributes
// people read.
const staticTexts = [];
{
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, { acceptNode: (node) =>
        !node.data.trim() || node.parentElement.closest("script, #lang") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT });
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const [, before, after] = node.data.match(/^(\s*)[\s\S]*?(\s*)$/), target = node;
        staticTexts.push({ text: node.data.replace(/\s+/g, " ").trim(), set: (text) => { target.data = before + text + after; } });
    }
    for (const name of ["title", "placeholder", "aria-label"])
        for (const element of document.querySelectorAll("[" + name + "]"))
            staticTexts.push({ text: element.getAttribute(name), set: (text) => element.setAttribute(name, text) });
}
function applyLang() {
    document.documentElement.lang = lang;
    staticTexts.forEach((entry) => entry.set(t(entry.text)));
    for (const button of $("lang").children) button.classList.toggle("on", button.dataset.lang === lang);
}
function setLang(code) {
    if (!LANGS.includes(code) || code === lang) return;
    lang = code;
    localStorage.setItem("idrive-lang", lang);
    applyLang();
    if (st) render();
    load();                                                     // the backend words the steps again
}
// The states of nbt_apps.merge as the table shows them.
const stateText = (state) => ({
    "not installed": t("not installed"), "up to date": t("up to date"), "update": t("update available"),
    "on car only": t("on car only"), "installed": t("installed"), "removed (backup)": t("removed (backup)"),
    "newer on car": t("newer on car"), "in development": t("in development"),
}[state] || state);

async function api(path, body) {
    const r = await fetch(path, { method: "POST", headers: { "X-Token": TOKEN, "X-Lang": lang, "Content-Type": "application/json" },
                                  body: JSON.stringify(body || {}) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) logLine("! " + (j.error || r.status));
    return j;
}
function logLine(text) {
    const el = $("log"), atEnd = el.scrollTop + el.clientHeight >= el.scrollHeight - 4;
    el.textContent += text + "\n";
    if (atEnd) el.scrollTop = el.scrollHeight;
}
function el(tag, attrs, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
        if (k === "onclick") e.onclick = v; else if (k === "class") e.className = v; else e.setAttribute(k, v);
    }
    for (const k of kids) e.append(k);
    return e;
}
function confirmWrite(what) {
    return confirm(what + "?\n\n" + (st.emulator ? t("The target is the emulator, not a car.")
        : t("Before writing to the car: engine running or a charger on the battery; keep the ignition on while it writes.")));
}
const NA = ["mute", "–"];                                       // a step the target cannot do (the emulator)
const mark = (c) => !c ? ["", "○"] : c.ok === true ? ["ok", "✓"] : c.ok === null ? ["mute", "–"] : ["bad", "✗"];

// ---- step actions: the backend runs them, then the step's own check ----
function stepAction(step, action) {
    const body = { id: step.id, action, ...extraBody() };
    if (action === "setup" && !confirmWrite(t("Install {what} over SSH to {host}", { what: st.base.join(" + "), host: st.ssh.host }))) return;
    if (!NBT.hooks.every((h) => !h.confirm || h.confirm(action) !== false)) return;
    if (action === "pair") body.name = prompt(t("A name for this computer on the car"), "Laptop") || "Laptop";
    api("/api/step", body);
}

const extraBody = () => Object.assign({}, ...NBT.hooks.map((h) => (h.body ? h.body() : {})));

function renderSteps() {
    const ol = $("steps");
    ol.replaceChildren();
    st.steps.forEach((s, i) => {
        const [cls, sym] = s.unavailable ? NA : mark(s.check);
        const li = el("li", {
            class: (i === cur && !NBT.page ? "cur " : "") + (s.optional || s.unavailable ? "mute" : "") },
                      el("span", { class: "mark " + cls }, sym), " ", s.title);
        if (s.unavailable) li.title = t("Does not work in the emulator: {why}", { why: s.unavailable });
        li.onclick = () => go(i);
        ol.append(li);
    });
}

// The card the backend adds to a step (the ENET adapter): a button, commands to copy, the Windows dialogs.
function commandRow(command) {
    const copy = el("button", { class: "quiet" }, t("Copy"));
    copy.onclick = async () => {
        await navigator.clipboard.writeText(command);
        copy.textContent = t("Copied");
        setTimeout(() => { copy.textContent = t("Copy"); }, 1500);
    };
    return el("div", { class: "command" }, el("code", {}, command), copy);
}
function renderCard(step, busy) {
    const card = step.card, box = $("card"), key = lang + JSON.stringify(card || null);
    box.hidden = !card;
    if (box.dataset.k !== key) {                                // redrawn only when it changes: the Windows part stays open
        box.dataset.k = key;
        box.replaceChildren();
        if (!card) return;
        const [action, label] = card.button;
        box.append(el("h3", {}, card.title), el("p", {}, card.text),
                   el("button", { onclick: () => stepAction(step, action) }, label));
        for (const c of card.commands || [])
            box.append(el("h3", {}, c.system === "Darwin" ? t("macOS, Terminal") : c.system === "Windows"
                              ? t("Windows, PowerShell as administrator") : c.system),
                       commandRow(c.add), el("p", { class: "hint" }, t("Take it away again:")), commandRow(c.remove));
        if (card.guide) {
            const guide = el("details", card.system === "Windows" ? { open: "" } : {},
                el("summary", {}, t("Windows, by hand in the adapter settings")),
                el("ol", { class: "todo" }, ...card.guide.map((line) => el("li", {}, line))),
                el("img", { src: card.picture, alt: t("The three Windows windows, in order") }));
            box.append(guide);
        }
    }
    const button = box.querySelector("button");
    if (button) button.disabled = busy;
}

function renderStep() {
    const s = st.steps[cur], busy = !!st.busy;
    const off = s.unavailable;
    $("step-n").textContent = t("Step {n} of {total}", { n: cur, total: st.steps.length - 1 }) +
        (off ? t(" · does not work in the emulator") : s.optional ? t(" · can be skipped") : "");
    $("step").classList.toggle("off", !!off);
    $("step-title").textContent = s.title;
    const todo = s.todo.join("\n");
    if ($("step-todo").dataset.t !== todo) {
        $("step-todo").replaceChildren(...s.todo.map((line) => el("li", {}, line)));
        $("step-todo").dataset.t = todo;
    }
    for (const f of document.querySelectorAll("[data-form]")) f.hidden = s.form !== f.dataset.form || !!off;
    renderCard(s, busy);
    const acts = $("step-actions");
    const key = s.id + "|" + s.actions.map((a) => a.join("=")).join(",");
    if (acts.dataset.k !== key) {
        acts.replaceChildren(...s.actions.map(([a, label]) => {
            const b = el("button", { onclick: () => stepAction(s, a) }, label);
            b.dataset.action = a;
            return b;
        }));
        acts.dataset.k = key;
    }
    for (const b of acts.querySelectorAll("button"))
        b.disabled = busy || !!off;
    const c = s.check, [cls, sym] = off ? NA : mark(c);
    $("step-result").className = "result " + cls;
    $("step-result").textContent = off ? t("Does not work in the emulator: {why}. This step is for the car only.", { why: off })
        : c ? sym + " " + c.detail + "  (" + c.when + ")" : t("Not checked yet — press \"Check\".");
    $("back").disabled = cur === 0;
    $("check").disabled = busy || !!off;
    const last = cur === st.steps.length - 1;
    $("next").disabled = last;
    const done = (c && c.ok === true) || !!off;
    $("next").textContent = done ? t("Next →") : t("Skip →");
    $("next").className = done ? "" : "quiet";
}

// The themes an app brings, folded, each with a tick: over SSH only the ticked ones go to the car. The choice is
// kept in this browser. The box is kept between the redraws of the table: pictures do not load
// again and an open list stays open.
const looksBoxes = new Map();
const skippedThemes = (name) => new Set(JSON.parse(localStorage.getItem("nbt-skip-" + name) || "[]"));
function chosenThemes(row) {
    const skipped = skippedThemes(row.name);
    return (row.looks || []).filter((look) => !skipped.has(look.id));
}
function looksOf(row) {
    if (!(row.looks || []).length) return "";
    const key = JSON.stringify([lang, row.name, row.local, row.looks]);
    if (!looksBoxes.has(key)) looksBoxes.set(key, looksBox(row));
    return looksBoxes.get(key);
}
function looksBox(row) {
    const summary = el("summary"), ticks = new Map();
    const keep = () => {
        const skipped = row.looks.filter((look) => !ticks.get(look.id).checked).map((look) => look.id);
        localStorage.setItem("nbt-skip-" + row.name, JSON.stringify(skipped));
        const chosen = chosenThemes(row), bytes = chosen.reduce((sum, look) => sum + look.bytes, 0);
        summary.textContent = t("Themes to install over SSH: {n} of {all}, {mb} MB",
            { n: chosen.length, all: row.looks.length, mb: (bytes / 1048576).toFixed(1) });
    };
    const setAll = (on) => { for (const tick of ticks.values()) tick.checked = on; keep(); };
    const figures = row.looks.map((look) => {
        const tick = el("input", { type: "checkbox" });
        tick.onchange = keep;
        tick.checked = !skippedThemes(row.name).has(look.id);
        ticks.set(look.id, tick);
        return el("label", { class: "look", title: look.about },
            el("img", { src: "/look/" + row.name + "/" + look.preview, alt: "" }), el("span", {}, tick, look.title));
    });
    keep();
    return el("details", { class: "looks" }, summary,
        el("div", { class: "acts" }, el("button", { class: "quiet", onclick: () => setAll(true) }, t("Select all")),
            el("button", { class: "quiet", onclick: () => setAll(false) }, t("Clear all"))),
        ...figures, el("div", { class: "hint" }, t("Unticked themes leave the car at the next SSH install.")));
}

// Our themes that are packages of their own come last in the list, folded: the row above them opens and closes them.
function themesRow(count) {
    const open = localStorage.getItem("nbt-themes-open") === "1";
    const toggle = () => { localStorage.setItem("nbt-themes-open", open ? "0" : "1"); renderApps(); };
    const all = el("button", { onclick: () => confirmWrite(
        t("Install all themes over SSH to {host}", { host: st.ssh.host })) && api("/api/themes", {}) },
        t("SSH: install all themes"));
    all.disabled = !!st.busy;
    return el("tr", {}, el("td", { colspan: "6" }, el("div", { class: "acts" },
        el("button", { class: "quiet", onclick: toggle },
            (open ? "▾ " : "▸ ") + t("More themes ({n})", { n: count })), all)));
}

function renderApps() {
    const tb = $("apps").tBodies[0];
    tb.replaceChildren();
    const busy = !!st.busy, themes = st.rows.filter((r) => r.theme);
    for (const r of st.rows) {
        if (r === themes[0]) tb.append(themesRow(themes.length));
        if (r.theme && !r.car && localStorage.getItem("nbt-themes-open") !== "1") continue;
        const btn = (label, fn, ok) => { const b = el("button", { onclick: fn }, label); b.disabled = busy || !ok; return b; };
        const what = { what: r.name, host: st.ssh.host };
        tb.append(el("tr", {},
            el("td", {}, r.name, r.title ? el("div", { class: "hint" }, r.title) : "",
               ...(r.needs || []).map((line) => el("div", { class: "hint" }, line)), looksOf(r)),
            el("td", {}, r.local || ""), el("td", {}, r.car || ""), el("td", {}, String(r.backups)),
            el("td", {}, stateText(r.state)),
            el("td", {}, el("div", { class: "acts" },
               btn(r.state === "update" ? t("Update") : t("Install"), () => confirmWrite(t("Install {what}", what)) &&
                   api("/api/app", { action: "install", name: r.name }), r.can_install && st.deck && r.deps_ok !== false),
               btn(t("Remove"), () => confirmWrite(t("Remove {what}", what)) && api("/api/app", { action: "remove", name: r.name }),
                   r.can_remove && st.deck),
               btn(t("Roll back"), () => confirmWrite(t("Roll back {what}", what)) && api("/api/app", { action: "rollback", name: r.name }),
                   r.can_rollback && st.deck),
               btn(t("SSH: install"), () => confirmWrite(t(r.name === "Browser"
                   ? "Install Browser and its engine (61 MB from GitHub) over SSH to {host}"
                   : "Install {what} over SSH to {host}", what)) &&
                   api("/api/app", {
                     action: "install", name: r.name, via: "ssh",
                     ...((r.looks || []).length ? { themes: chosenThemes(r).map((look) => look.id) } : {}),
                   }), r.via_ssh),
               btn(t("SSH: remove"), () => confirmWrite(t("Remove {what} over SSH from {host}", what)) &&
                   api("/api/app", { action: "remove", name: r.name, via: "ssh" }), true),
               r.name === "Browser" ? btn(t("SSH: browser engine"), () => confirmWrite(
                   t("Download the browser engine (61 MB, from its author's GitHub release) and write it to {host} over SSH", what)) &&
                   api("/api/engine", {}), true) : ""))));
    }
    const target = st.target, where = { host: target.host, port: target.port };
    $("paired").textContent = (st.paired ? t("Paired with {host}:{port} as \"{name}\" ({when})", { ...where, ...st.paired })
        : t("Not paired with {host}:{port} yet (the \"Pair with App Installer\" step) — the SSH buttons remain.", where)) +
        (st.deck ? " — App Installer " + st.deck : "");
    $("refresh").disabled = busy || !st.paired;
    $("fetch").hidden = !st.catalog_from;                   // a packages folder of one's own is not downloaded
    $("fetch").disabled = busy;
}

function renderFoundry() {
    $("foundry-box").hidden = !st.foundry.length;
    $("foundry").tBodies[0].replaceChildren(...st.foundry.map((r) => {
        const b = el("button", { onclick: () => confirmWrite(t("Install {what}", { what: r.title })) &&
                                                api("/api/foundry", { id: r.id }) }, t("Install"));
        b.disabled = !!st.busy;
        return el("tr", {},
            el("td", {}, r.title, el("div", { class: "hint" }, r.about),
               el("div", { class: "hint" }, r.author + " · " + r.license)),
            el("td", {}, r.version + (r.prerelease ? " (" + t("alpha") + ")" : "")),
            el("td", {}, r.car === null ? "" : r.car || "✓"), el("td", {}, el("div", { class: "acts" }, b)));
    }));
}

function render() {
    if (cur >= st.steps.length) cur = 0;
    $("target").hidden = !st.emulator;
    $("busy").hidden = !st.busy;
    $("busy").textContent = st.busy ? "● " + st.busy + " …" : "";
    $("banner").hidden = !st.banner;
    if (st.banner) { $("banner").className = "banner " + st.banner.kind; $("banner-text").textContent = st.banner.text; }
    $("code").hidden = !st.code;
    if (st.code) $("code-num").textContent = st.code;
    if (!formFilled) {
        $("ssh-host").value = st.ssh.host; $("ssh-user").value = st.ssh.user;
        formFilled = true;
    }
    if (document.activeElement !== $("ssh-host") && $("ssh-host").value !== st.ssh.host && !$("ssh-host").dataset.edited)
        $("ssh-host").value = st.ssh.host;                       // the ENET step fills the address in
    $("prog").hidden = !st.progress || !st.busy;
    if (st.progress) $("prog").value = (100 * st.progress[0]) / st.progress[1];
    $("step").hidden = !!NBT.page;
    renderSteps();
    renderStep();
    renderApps();
    renderFoundry();
    for (const h of NBT.hooks) if (h.render) h.render(st);
}

function go(i) {
    NBT.page = "";
    cur = Math.max(0, Math.min(st.steps.length - 1, i));
    localStorage.setItem("nbt-step", cur);
    render();
    window.scrollTo(0, 0);
}

// One reading of the state. false: the address has no valid key.
async function load() {
    const from = since;
    const r = await fetch("/api/state?since=" + from, { headers: { "X-Token": TOKEN, "X-Lang": lang } });
    if (r.status === 403) { $("log").textContent = t("Open the address nbt_web.py printed (it carries the key after #)."); return false; }
    const state = await r.json();
    if (from !== since) return true;                            // another reading got there first: its log lines are in
    st = state;
    if (st.addons && !NBT.addons) {                             // add-ons the backend names (the lab's page)
        NBT.addons = st.addons;
        for (const src of st.addons) document.head.append(el("script", { src }));
    }
    for (const line of st.log) logLine(line);
    since = st.log_next;
    render();
    return true;
}
async function poll() {
    let delay = 1200;
    try {
        if (!await load()) delay = 3000; else if (st.busy) delay = 400;
    } catch (e) {
        $("busy").hidden = false; $("busy").textContent = "● " + t("the installer program is not running (start nbt_web.py)");
    }
    setTimeout(poll, delay);
}

$("back").onclick = () => go(cur - 1);
$("next").onclick = () => go(cur + 1);
$("check").onclick = () => api("/api/step", { id: st.steps[cur].id, action: "check", ...extraBody() });
$("ssh-host").oninput = () => { $("ssh-host").dataset.edited = "1"; };
$("ssh-save").onclick = async () => {
    const b = { host: $("ssh-host").value, user: $("ssh-user").value };
    if ($("ssh-pass").value) b.password = $("ssh-pass").value;
    await api("/api/ssh", b);
    delete $("ssh-host").dataset.edited;
    api("/api/step", { id: "ssh", action: "check" });
};
$("refresh").onclick = () => api("/api/refresh");
$("fetch").onclick = () => api("/api/fetch");
$("unpair").onclick = () => confirm(t("Forget the pairing with this car?")) && api("/api/unpair");
$("banner-x").onclick = () => api("/api/clear");
$("lang").onclick = (e) => setLang(e.target.dataset.lang);
// Inside the emulator page (another origin, so its saved choice is not readable here) the frame is told the
// language: {type: "idrive-lang", lang} from a local page.
window.addEventListener("message", (e) => {
    const local = ["127.0.0.1", "localhost"].includes(new URL(e.origin).hostname);
    if (local && e.data && e.data.type === "idrive-lang") setLang(e.data.lang);
});
Object.assign(NBT, { TEXTS, $, el, t, api, applyLang, stepAction, confirmWrite, token: TOKEN, lang: () => lang,
                     render: () => st && render(), state: () => st });
applyLang();
poll();
