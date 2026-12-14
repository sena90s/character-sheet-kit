"use strict";

const cameraChoices = {
  angle: {
    "left-45": ["左斜め前45°", "キャラクター本人の左斜め前45度から。左側の頬がカメラに近い"],
    front: ["正面", "キャラクターの正面から"],
    "right-45": ["右斜め前45°", "キャラクター本人の右斜め前45度から。右側の頬がカメラに近い"],
    left: ["左側面90°", "キャラクター本人の左側から真横。右側の目は見せない"],
    right: ["右側面90°", "キャラクター本人の右側から真横。左側の目は見せない"],
    "rear-left-45": ["左斜め後ろ45°", "キャラクター本人の左斜め後ろから。背中と左側面が見える"],
    back: ["背面", "キャラクターの真後ろから。背中を全面に見せる"],
    "rear-right-45": ["右斜め後ろ45°", "キャラクター本人の右斜め後ろから。背中と右側面が見える"],
  },
  elevation: {
    level: ["アイレベル", "目の高さで水平に撮る"],
    "slightly-high": ["軽いハイアングル", "目線より少し高い位置から、浅い角度で見下ろす"],
    high: ["ハイアングル", "キャラクターより高い位置から明確に見下ろす"],
    "slightly-low": ["軽いローアングル", "目線より少し低い位置から、浅い角度で見上げる"],
    low: ["ローアングル", "腰より低い位置から明確に見上げる"],
  },
  framing: {
    full: ["全身", "頭頂から靴底まで画面に収める"],
    wide: ["引き・ロングショット", "全身を小さめに配置し、人物の上下左右に広い余白を残す"],
    knees: ["膝上", "頭頂からひざ付近まで収める"],
    waist: ["腰上", "頭頂から腰付近まで収める"],
    upper: ["バストアップ", "頭頂から胸まで画面に収める"],
    close: ["顔アップ", "顔を大きく写し、髪の上端からあごまで収める"],
    eyes: ["目元アップ", "見える側の目と眉を中心に画面いっぱいに収める"],
    feet: ["足元アップ", "すねから足元を写し、靴のデザインが分かるようにする"],
  },
  composition: {
    center: ["中央・水平", "人物を中央に置き、水平を保つ"],
    "third-left": ["左寄せ・右に余白", "人物を画面左の三分の一付近に置き、右側に余白を残す"],
    "third-right": ["右寄せ・左に余白", "人物を画面右の三分の一付近に置き、左側に余白を残す"],
    "dutch-left": ["ダッチアングル・左傾き", "人物は直立のまま、カメラを反時計回りに約15度傾ける"],
    "dutch-right": ["ダッチアングル・右傾き", "人物は直立のまま、カメラを時計回りに約15度傾ける"],
  },
};
const generation = Object.fromEntries([
  ...Object.keys(cameraChoices), "prompt", "copy-prompt", "generation-status",
  "save-reference", "add-angle-slot",
].map(id => [id, document.getElementById(id)]));

for (const [field, choices] of Object.entries(cameraChoices)) {
  for (const [id, [label]] of Object.entries(choices)) {
    generation[field].add(new Option(label, id));
  }
}

function cameraSettings() {
  return Object.fromEntries(Object.keys(cameraChoices).map(field => [field, generation[field].value]));
}

function updateInstruction() {
  const reference = app.reference.value !== "";
  const preview = document.getElementById("reference-preview");
  const save = generation["save-reference"];
  preview.hidden = !reference;
  save.hidden = !reference;
  if (reference) {
    const asset = assets[Number(app.reference.value)];
    preview.src = save.href = asset.url;
    save.download = asset.file.name;
  } else {
    preview.removeAttribute("src");
    save.removeAttribute("href");
  }
  const { angle, elevation, framing, composition } = cameraSettings();
  const instruction = (field, id) => cameraChoices[field][id][1];
  generation.prompt.value = [
    reference ? "添付の参照画像と同じキャラクターのイラストを1枚作成してください。" :
      "参照画像を添付し、そのキャラクターのイラストを1枚作成してください。",
    "向き — " + instruction("angle", angle) + "。",
    "高さ — " + instruction("elevation", elevation) + "。",
    "画角 — " + instruction("framing", framing) + "。",
    "構図 — " + instruction("composition", composition) + "。",
    "顔立ち、髪型、衣装、配色、体格を参照に揃えてください。指定した画角に入る部分だけを描き、無地の背景にしてください。",
  ].join("\n");
}

function viewSlot({ angle, framing, elevation, composition }) {
  const baseView = framing === "full" && elevation === "level" && composition === "center";
  const id = [angle, ...(baseView && roles.some(([role]) => role === angle) ? [] : [framing])];
  const labels = [cameraChoices.angle[angle][0], cameraChoices.framing[framing][0]];
  for (const [field, value, defaultValue] of [
    ["elevation", elevation, "level"], ["composition", composition, "center"],
  ]) {
    if (value !== defaultValue) {
      id.push(value);
      labels.push(cameraChoices[field][value][0]);
    }
  }
  return { id: id.join("-"), label: labels.join("・") };
}

// Only adopted assets for full-body, eye-level, centered views count.
function standardViewCoverage(slotCards = cards) {
  const standardSlots = Object.keys(cameraChoices.angle).map(angle => viewSlot({
    angle, framing: "full", elevation: "level", composition: "center",
  }));
  const adoptedIds = new Set(slotCards.filter(selectedAsset).map(card => card.id));
  const missing = standardSlots.filter(({ id }) => !adoptedIds.has(id));
  return { total: standardSlots.length, selected: standardSlots.length - missing.length, missing };
}

function ensureAngleSlot(settings) {
  const { id, label } = viewSlot(settings);
  if (!cards.some(card => card.id === id)) {
    addCard(id, label);
    updateOptions();
  }
  return id;
}

generation["add-angle-slot"].addEventListener("click", () => {
  const id = ensureAngleSlot(cameraSettings());
  generation["generation-status"].textContent =
    "「" + cards.find(card => card.id === id).label + "」を採用画像欄で選べます。";
});

for (const field of [app.reference, ...Object.keys(cameraChoices).map(id => generation[id])]) {
  field.addEventListener("change", updateInstruction);
}

generation["copy-prompt"].addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(generation.prompt.value);
    generation["generation-status"].textContent = "ChatGPT用の指示をコピーしました。";
  } catch {
    generation.prompt.focus();
    generation.prompt.select();
    generation["generation-status"].textContent = "指示を選択しました。Ctrl+Cでコピーできます。";
  }
});

updateInstruction();
