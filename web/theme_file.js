// A theme in the browser: the starter theme from Python plus what the person changed, written as the same .zip a person
// could make by hand (theme.json and PNG pictures) and read back from it. Python checks both kinds the same way
// (nbte.theme_editor), so nothing here has to be trusted. Two pages use this file: "Build your theme" of the App
// Installer (theme_editor.js) and /themes/new of nbte.online (cloud/web-src/src/themeFile.js is a link to it).

const CRC = Array.from({ length: 256 }, (_, n) => {
  for (let k = 0; k < 8; k++) n = n & 1 ? 0xEDB88320 ^ (n >>> 1) : n >>> 1;
  return n >>> 0;
});
function crc32(data) {
  let c = 0xFFFFFFFF;
  for (const b of data) c = CRC[(c ^ b) & 255] ^ (c >>> 8);
  return (c ^ 0xFFFFFFFF) >>> 0;
}

/** {name: bytes} -> a zip without compression (PNG pictures are compressed already) */
export function zip(files) {
  const parts = [], index = [];
  let at = 0;
  for (const [name, data] of Object.entries(files)) {
    const title = new TextEncoder().encode(name), sum = crc32(data);
    const common = [20, 0x800, 0, 0, 0x21, sum & 0xFFFF, sum >>> 16, data.length & 0xFFFF, data.length >>> 16,
      data.length & 0xFFFF, data.length >>> 16, title.length, 0];
    const local = new Uint8Array(new Uint16Array([0x4B50, 0x0403, ...common]).buffer);
    const entry = new Uint8Array(new Uint16Array(
      [0x4B50, 0x0201, 20, ...common, 0, 0, 0, 0, 0, at & 0xFFFF, at >>> 16]).buffer);
    parts.push(local, title, data);
    index.push(entry, title);
    at += local.length + title.length + data.length;
  }
  const count = Object.keys(files).length, size = index.reduce((n, x) => n + x.length, 0);
  const end = new Uint8Array(new Uint16Array(
    [0x4B50, 0x0605, 0, 0, count, count, size & 0xFFFF, size >>> 16, at & 0xFFFF, at >>> 16, 0]).buffer);
  return new Blob([...parts, ...index, end], { type: "application/zip" });
}

/** a zip -> {name without the folder: bytes}, only theme.json and the pictures */
export async function unzip(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.length), files = {};
  let end = bytes.length - 22;
  while (end >= 0 && view.getUint32(end, true) !== 0x06054B50) end--;
  if (end < 0) throw new Error("not a zip");
  let at = view.getUint32(end + 16, true);
  for (let n = view.getUint16(end + 10, true); n > 0; n--) {
    const method = view.getUint16(at + 10, true), packed = view.getUint32(at + 20, true);
    const length = view.getUint16(at + 28, true);
    const name = new TextDecoder().decode(bytes.subarray(at + 46, at + 46 + length));
    const local = view.getUint32(at + 42, true);
    const from = local + 30 + view.getUint16(local + 26, true) + view.getUint16(local + 28, true);
    at += 46 + length + view.getUint16(at + 30, true) + view.getUint16(at + 32, true);
    if (!/(^|\/)theme\.json$|\.png$/i.test(name)) continue;
    const data = bytes.subarray(from, from + packed);
    files[name] = method ? new Uint8Array(await new Response(new Blob([data]).stream()
      .pipeThrough(new DecompressionStream("deflate-raw"))).arrayBuffer()) : data;
  }
  const folder = (Object.keys(files).find((name) => /(^|\/)theme\.json$/.test(name)) || "").replace(/theme\.json$/, "");
  return Object.fromEntries(Object.entries(files).filter(([name]) => name.startsWith(folder))
    .map(([name, data]) => [name.slice(folder.length), data]));
}

/** the answer of /api/theme-starter with its pictures as bytes */
export function starterOf(answer) {
  const files = Object.fromEntries(Object.entries(answer.files)
    .map(([name, text]) => [name, Uint8Array.from(atob(text), (c) => c.charCodeAt(0))]));
  return { theme: answer.theme, files, roles: answer.roles };
}

const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);

/**
 * What a saved theme has of its own compared with a starter theme in the same colours: the rest follows the two main
 * colours when they change. null = the starter has it, this theme does not.
 */
export function ownParts(theme, files, starter) {
  const own = { colours: {}, pictures: {}, extra: {}, files: {} }, used = new Set(["theme.json", theme.preview]);
  const names = (part) => new Set([...Object.keys(theme[part] || {}), ...Object.keys(starter.theme[part])]);
  for (const name of names("colours")) {
    const mine = (theme.colours || {})[name], base = starter.theme.colours[name];
    if (!mine || !base || mine.toUpperCase() !== base.toUpperCase()) own.colours[name] = mine || null;
  }
  for (const role of names("pictures")) {
    const mine = (theme.pictures || {})[role], base = starter.theme.pictures[role], data = files[mine];
    used.add(mine);
    if (!mine) own.pictures[role] = null;
    else if (!data) { if (!base || mine.toUpperCase() !== base.toUpperCase()) own.pictures[role] = mine; }
    else if (!starter.files[base] || !same(data, starter.files[base])) own.pictures[role] = { name: mine, data };
  }
  if (theme.variants) own.extra.variants = theme.variants;
  for (const [name, data] of Object.entries(files)) if (!used.has(name)) own.files[name] = data;
  return own;
}

/** the starter with the person's own parts over it -> {theme, files}, only the files the theme uses */
export function assemble(starter, about, own) {
  const theme = {
    ...starter.theme, ...about, ...own.extra,
    colours: { ...starter.theme.colours }, pictures: { ...starter.theme.pictures },
  };
  const files = { ...own.files };
  for (const [name, value] of Object.entries(own.colours)) {
    if (value) theme.colours[name] = value;
    else delete theme.colours[name];
  }
  for (const [role, value] of Object.entries(own.pictures)) {
    if (!value) delete theme.pictures[role];
    else if (typeof value === "string") theme.pictures[role] = value;
    else { theme.pictures[role] = value.name; files[value.name] = value.data; }
  }
  for (const name of Object.values(theme.pictures))
    if (starter.files[name] && !files[name]) files[name] = starter.files[name];
  return { theme, files };
}

/** {theme, files} -> the zip to upload or to keep */
export const themeZip = ({ theme, files }) =>
  zip({ "theme.json": new TextEncoder().encode(JSON.stringify(theme, null, 2) + "\n"), ...files });

const canvasOf = (width, height) => Object.assign(document.createElement("canvas"), { width, height });
const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];

/** fewer shades of every colour, with a fine pattern instead of visible bands: a photo becomes a smaller PNG */
function fewerShades(canvas, bits) {
  const pen = canvas.getContext("2d"), image = pen.getImageData(0, 0, canvas.width, canvas.height), px = image.data;
  const step = 1 << (8 - bits);
  for (let i = 0, n = 0; i < px.length; i += 4, n++) {
    const shift = (BAYER[(n % canvas.width & 3) + ((n / canvas.width & 3) << 2)] / 16 - 0.5) * step;
    for (let c = 0; c < 3; c++) px[i + c] = Math.min(255, Math.round((px[i + c] + shift) / step) * step);
  }
  pen.putImageData(image, 0, 0);
}

/** a canvas -> PNG bytes that fit the limit of the car */
async function png(canvas, limit) {
  let data;
  for (const bits of [8, 6, 5, 4, 3]) {
    if (bits < 8) fewerShades(canvas, bits);
    data = new Uint8Array(await (await new Promise((done) => canvas.toBlob(done, "image/png"))).arrayBuffer());
    if (data.length <= limit) break;
  }
  return data;
}

/** a picture scaled to fill width x height; across and down (0..1) say which part stays when the shape differs */
function filled(picture, width, height, down = 0.5) {
  const canvas = canvasOf(width, height), pen = canvas.getContext("2d");
  const scale = Math.max(width / picture.width, height / picture.height);
  const w = picture.width * scale, h = picture.height * scale;
  pen.imageSmoothingQuality = "high";
  pen.drawImage(picture, (width - w) / 2, (height - h) * down, w, h);
  return canvas;
}

/** one picture for one place of the car, in its exact size */
export const pictureFor = (picture, role) => png(filled(picture, ...role.size), role.limit);

/** the whole background from one picture: the car keeps it as an upper and a lower part */
export async function background(picture, roles, down, dark) {
  const sky = roles["background.sky"], floor = roles["background.floor"];
  const [width, top] = sky.size, height = top + floor.size[1];
  const whole = filled(picture, width, height, down), pen = whole.getContext("2d");
  pen.fillStyle = `rgba(0,0,0,${dark})`;
  pen.fillRect(0, 0, width, height);
  const cut = (y, role) => {
    const part = canvasOf(...role.size);
    part.getContext("2d").drawImage(whole, 0, -y);
    return png(part, role.limit);
  };
  return { sky: await cut(0, sky), floor: await cut(top, floor) };
}

const pictures = new WeakMap();      // bytes -> the decoded picture, so typing a name decodes nothing again
function decoded(data) {
  if (!pictures.has(data)) pictures.set(data, createImageBitmap(new Blob([data], { type: "image/png" })));
  return pictures.get(data);
}

const CARDS = [["Media/Radio", "icon.media", ["Radio", "104.6"]],
  ["Communication", "icon.communication", ["Phone", "Messages"]],
  ["Notifications", "icon.notifications", ["No notifications"]]];

/** the home screen of the car, drawn close to how the car shows this theme (1440x540) */
export async function drawHome(canvas, { theme, files }) {
  const of = async (role) => {
    const data = files[theme.pictures[role]];
    return data ? decoded(data).catch(() => null) : null;
  };
  const [sky, floor, card, cover] = await Promise.all(
    ["background.sky", "background.floor", "tile.card", "picture.cover"].map(of));
  const icons = await Promise.all(CARDS.map(([, icon]) => of(icon)));
  const colour = (name, usual) => (theme.colours[name] || usual).slice(0, 7), pen = canvas.getContext("2d");
  const text = (words, x, y, size, fill, align = "left") => {
    pen.font = `${size}px Roboto, "Segoe UI", sans-serif`;
    pen.fillStyle = fill;
    pen.textAlign = align;
    pen.fillText(words, x, y);
  };
  pen.fillStyle = "#000"; pen.fillRect(0, 0, 1440, 540);
  if (sky) pen.drawImage(sky, 0, 0);
  if (floor) pen.drawImage(floor, 0, 354);
  CARDS.forEach(([title, icon, lines], n) => {
    const x = 108 + n * 423, tint = theme.pictures[icon];
    if (card) {
      for (const side of [1, -1]) {                // the car mirrors the left half
        pen.save(); pen.beginPath(); pen.rect(side > 0 ? x : x + 189, 48, 189, 480); pen.clip();
        pen.translate(side > 0 ? x - 67 : x + 445, 48); pen.scale(side, 1); pen.drawImage(card, 0, 0); pen.restore();
      }
    } else { pen.fillStyle = "rgba(20,22,26,.8)"; pen.fillRect(x, 64, 378, 449); }
    pen.strokeStyle = tint && tint[0] === "#" ? tint.slice(0, 7) : "#C8CDD0"; pen.lineWidth = 4;
    if (icons[n]) pen.drawImage(icons[n], x + 10, 73, 60, 51);
    else { pen.beginPath(); pen.arc(x + 40, 99, 13, 0, 7); pen.stroke(); }
    text(title, x + 70, 110, 30, colour("Focusable_Active", "#FFFFFF"));
    if (n === 0) {
      if (cover) pen.drawImage(cover, x + 79, 180, 220, 220);
      else { pen.fillStyle = "rgba(255,255,255,.08)"; pen.fillRect(x + 79, 180, 220, 220); }
    }
    lines.forEach((line, i) => text(line, x + 189, (n === 0 ? 440 : n === 1 ? 260 : 484) + i * 42, 27,
      colour(n === 1 && i === 0 ? "Highlighted_Active" : i ? "Info_Active" : "Headline_Active", "#97B6BF"), "center"));
  });
  text("12:46", 1424, 42, 32, colour("Status_Time_Active/1", "#FFFFFF"), "right");
}

/** the theme with a picture of its home screen, which the list on the car and the catalog show (480x280) */
export async function withPreview(built) {
  const whole = canvasOf(1440, 540), small = canvasOf(480, 280);
  await drawHome(whole, built);
  const pen = small.getContext("2d");
  pen.imageSmoothingQuality = "high";
  pen.drawImage(whole, 60, 0, 926, 540, 0, 0, 480, 280);
  return { theme: { ...built.theme, preview: "theme-preview.png" },
    files: { ...built.files, "theme-preview.png": await png(small, 400 * 1024) } };
}
