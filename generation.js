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
  ...Object.keys(cameraChoices), "prompt", "copy-prompt", "generation-status", "workflow",
  "image-node", "text-node", "comfy-send", "comfy-check", "comfy-hint",
  "save-reference", "add-angle-slot",
].map(id => [id, document.getElementById(id)]));
const localServer = location.origin === "http://127.0.0.1:8765";
let currentJob = null;
let sending = false;
let submissionUnknown = false;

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
  generation["comfy-send"].disabled = !localServer || !reference || sending ||
    submissionUnknown || currentJob !== null || !generation.workflow.files.length;
  generation["comfy-check"].disabled = !currentJob || sending;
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

for (const field of [app.reference, generation.workflow, ...Object.keys(cameraChoices).map(id => generation[id])]) {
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

function dataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

generation["comfy-send"].addEventListener("click", async () => {
  const asset = assets[Number(app.reference.value)];
  const workflow = generation.workflow.files[0];
  const imageNode = generation["image-node"].value.trim();
  const textNode = generation["text-node"].value.trim();
  const target = {
    ...cameraSettings(),
    prompt: generation.prompt.value,
  };
  const status = generation["generation-status"];
  if (!asset || !workflow || !/^\d+$/.test(imageNode) || !/^\d+$/.test(textNode) ||
      asset.file.size > 16 * 1024 * 1024 || workflow.size > 1024 * 1024) {
    status.textContent = "参照画像（16 MiB以下）、API形式JSON（1 MiB以下）、2つのノードIDを確認してください。";
    return;
  }
  sending = true;
  updateInstruction();
  try {
    let graph;
    try { graph = JSON.parse(await workflow.text()); } catch {
      status.textContent = "ワークフローJSONを読み取れませんでした。";
      return;
    }
    const reference = await dataUrl(asset.file);
    submissionUnknown = true;
    const response = await fetch("/api/comfy/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ graph, imageNode, textNode, prompt: target.prompt, reference, extension: asset.extension }),
    });
    const body = await response.json();
    if (!response.ok) {
      submissionUnknown = response.status >= 500 && body.error !== "unreachable";
      status.textContent = submissionUnknown
        ? "送信結果が不明です。ComfyUIのキューを確認してください。"
        : body.error === "unreachable" ? "ローカルのComfyUIに接続できませんでした。"
        : "ComfyUIのワークフロー、参照画像、ノードIDを確認してください。";
      return;
    }
    currentJob = { ...target, id: body.id };
    submissionUnknown = false;
    status.textContent = "ComfyUIのキューに登録しました。「結果を確認」で候補を取り込めます。";
  } catch {
    status.textContent = submissionUnknown
      ? "送信結果が不明です。ComfyUIのキューを確認してください。"
      : "参照画像を読み取れませんでした。";
  } finally {
    sending = false;
    updateInstruction();
  }
});

generation["comfy-check"].addEventListener("click", async () => {
  sending = true;
  updateInstruction();
  const status = generation["generation-status"];
  try {
    const url = "/api/comfy/jobs/" + encodeURIComponent(currentJob.id);
    const response = await fetch(url);
    if (!response.ok) throw new Error("History unavailable");
    const result = await response.json();
    if (result.state === "pending") {
      status.textContent = "ComfyUIの出力はまだありません。時間をおいて結果を確認してください。";
      return;
    }
    if (result.state === "failed" || !result.images.length) {
      currentJob = null;
      status.textContent = "ComfyUIから画像が返りませんでした。実行履歴を確認してください。";
      return;
    }
    const { id } = viewSlot(currentJob);
    const files = await Promise.all(result.images.map(async (extension, i) => {
      const image = await fetch(url + "/" + i);
      if (!image.ok) throw new Error("Image unavailable");
      return new File([await image.blob()], id + "-" + (i + 1) + "." + extension,
        { type: image.headers.get("Content-Type") });
    }));
    ensureAngleSlot(currentJob);
    addAssets(files);
    currentJob = null;
    status.textContent = "生成候補を " + files.length + " 枚追加しました。採用画像欄で選んでください。";
  } catch {
    status.textContent = "結果を読み取れませんでした。再送信せず、もう一度「結果を確認」を押してください。";
  } finally {
    sending = false;
    updateInstruction();
  }
});

if (!localServer) generation["comfy-hint"].textContent += " READMEの手順で起動してください。";
updateInstruction();
