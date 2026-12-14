"use strict";

const roles = [
  ["front", "正面"],
  ["back", "背面"],
  ["left", "左向き"],
  ["right", "右向き"],
  ["expression-1", "表情 1"],
  ["expression-2", "表情 2"],
  ["expression-3", "表情 3"],
];
const app = {
  project: document.querySelector("#project"),
  files: document.querySelector("#files"),
  demo: document.querySelector("#demo"),
  clear: document.querySelector("#clear"),
  notice: document.querySelector("#notice"),
  progress: document.querySelector("#progress"),
  slots: document.querySelector("#slots"),
  export: document.querySelector("#export"),
  reference: document.querySelector("#reference"),
};
const assets = [];
const cards = [];
const imageExtensions = new Map([["png", "png"], ["jpg", "jpg"], ["jpeg", "jpg"], ["webp", "webp"]]);
let busy = false;

function addCard(id, label) {
  const card = document.createElement("div");
  card.className = "card";
  const title = document.createElement("label");
  title.htmlFor = id;
  title.textContent = label;
  const preview = document.createElement("div");
  preview.className = "preview";
  const select = document.createElement("select");
  select.id = id;
  select.addEventListener("change", () => {
    updatePreview(cards.find(item => item.id === id));
    updateProgress();
  });
  card.append(title, preview, select);
  app.slots.append(card);
  cards.push({ id, label, preview, select });
}

for (const [id, label] of roles) addCard(id, label);

function selectedAsset(card) {
  const index = card.select.value;
  return index === "" ? undefined : assets[Number(index)];
}

function updatePreview(card) {
  const asset = selectedAsset(card);
  if (!asset) {
    card.preview.textContent = "未選定";
    return;
  }
  const image = document.createElement("img");
  image.alt = card.label + "の採用画像";
  image.addEventListener("error", () => {
    if (card.preview.contains(image)) card.preview.textContent = "プレビューを表示できません";
  });
  image.src = asset.url;
  card.preview.replaceChildren(image);
}

function updateProgress() {
  const count = cards.filter(selectedAsset).length;
  app.progress.textContent = count + " / " + cards.length + " 枠を選定";
  app.export.disabled = busy || count === 0;
  app.clear.disabled = busy || assets.length === 0;
}

function updateOptions() {
  for (const card of cards) {
    const previous = card.select.value;
    card.select.replaceChildren(new Option("未選定", ""));
    assets.forEach((asset, index) => card.select.add(new Option(asset.file.name, String(index))));
    card.select.value = Number(previous) < assets.length ? previous : "";
    card.select.disabled = assets.length === 0;
    updatePreview(card);
  }
  const reference = app.reference.value;
  app.reference.replaceChildren(new Option("参照画像を選択", ""));
  assets.forEach((asset, index) => app.reference.add(new Option(asset.file.name, String(index))));
  app.reference.value = reference !== "" && Number(reference) < assets.length ? reference : "";
  app.reference.dispatchEvent(new Event("change"));
  updateProgress();
}

function addAssets(files) {
  for (const file of files) {
    const extension = imageExtensions.get(file.name.split(".").pop().toLowerCase());
    if (file.name.includes(".") && extension && file.size) {
      assets.push({ file, extension, url: URL.createObjectURL(file) });
    }
  }
  updateOptions();
}

app.files.addEventListener("change", () => {
  const before = assets.length;
  const requested = app.files.files.length;
  addAssets(app.files.files);
  const added = assets.length - before;
  const skipped = requested - added;
  app.notice.textContent = "画像を " + added + " 枚追加しました。" +
    (skipped ? " 非対応または空のファイル " + skipped + " 件を除外しました。" : "");
  app.files.value = "";
});

app.clear.addEventListener("click", () => {
  for (const { url } of assets) URL.revokeObjectURL(url);
  assets.length = 0;
  updateOptions();
  app.demo.disabled = false;
  app.notice.textContent = "画像の読み込みを解除しました。";
});

async function loadSample() {
  const image = new Image();
  image.src = minatoSample;
  await image.decode();
  const png = atob(minatoSample.split(",")[1]);
  const original = new File([Uint8Array.from(png, byte => byte.charCodeAt(0))],
    "minato-turnaround.png", { type: "image/png" });
  const centers = [0.145, 0.385, 0.616, 0.847];
  const views = centers.map((center, index) => {
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(image.naturalWidth * 0.20);
    canvas.height = image.naturalHeight;
    const x = Math.round(center * image.naturalWidth - canvas.width / 2);
    canvas.getContext("2d").drawImage(image, x, 0, canvas.width, canvas.height,
      0, 0, canvas.width, canvas.height);
    return new Promise((resolve, reject) => canvas.toBlob(blob => {
      if (!blob) { reject(new Error("Sample crop failed")); return; }
      resolve(new File([blob], "minato-" + roles[index][0] + ".png", { type: "image/png" }));
    }, "image/png"));
  });
  return [original, ...await Promise.all(views)];
}

app.demo.addEventListener("click", async () => {
  app.demo.disabled = true;
  app.clear.disabled = true;
  try {
    const files = await loadSample();
    const start = assets.length;
    addAssets(files);
    if (!app.project.value.trim()) app.project.value = "ミナト（サンプル）";
    app.reference.value = String(start);
    app.reference.dispatchEvent(new Event("change"));
    for (const [index, card] of cards.slice(0, 4).entries()) {
      if (!selectedAsset(card)) {
        card.select.value = String(start + index + 1);
        updatePreview(card);
      }
    }
    app.notice.textContent = "ミナトの参照シートと全身4方向を読み込みました。";
  } catch {
    app.demo.disabled = false;
    app.notice.textContent = "サンプル画像を読み込めませんでした。";
  } finally {
    updateProgress();
  }
});

app.export.addEventListener("click", async () => {
  const project = app.project.value.trim() || "character";
  const entries = [];
  const slots = cards.map(card => {
    const asset = selectedAsset(card);
    const path = asset ? "images/" + card.id + "." + asset.extension : null;
    if (asset) entries.push({ path, blob: asset.file });
    return { id: card.id, label: card.label, file: path, originalName: asset?.file.name ?? null };
  });
  const total = entries.reduce((size, entry) => size + entry.blob.size, 0);
  if (total > 100 * 1024 * 1024) {
    app.notice.textContent = "採用画像の合計が100 MiBを超えています。画像を減らすか縮小してください。";
    return;
  }
  const manifest = { version: 1, character: project, slots };
  entries.push({
    path: "manifest.json",
    blob: new Blob([JSON.stringify(manifest, null, 2) + "\n"], { type: "application/json" }),
  });
  busy = true;
  updateProgress();
  try {
    const archive = await createSheetZip(entries);
    const url = URL.createObjectURL(archive);
    const link = document.createElement("a");
    link.href = url;
    const filename = project.replace(/[<>:"/\\|?*\x00-\x1f]/g, "_").replace(/[. ]+$/, "");
    link.download = (filename || "character") + "-sheet.zip";
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    app.notice.textContent = "ZIPのダウンロードを開始しました。";
  } catch {
    app.notice.textContent = "ZIPを作成できませんでした。もう一度お試しください。";
  } finally {
    busy = false;
    updateProgress();
  }
});

updateOptions();
