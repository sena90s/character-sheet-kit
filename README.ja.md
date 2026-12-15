# silhouette-light-engine

光源連動型・増光帯／減光帯エンジン。キャラクター本体を再生成・再描画せず、
人物マスクから作った半透明シルエットを平行移動して合成することで、
毎回安定した輪郭演出を付けるための画像処理エンジンです。

## イラストでの比較

![左から元画像、黒帯70%、黒帯100%、白フチ発光](examples/illustration-comparison.jpg)

処理後の3枚で人物マスクと右上の光源角度（−30°）を揃えています。黒帯70%では背景の質感が透け、100%では帯の内側が黒くなります。発光例は黒帯を30%にし、細い白フチと幅広くぼかした白フチを重ねています。

## 合成図形で試す

![元画像と光源方向の比較](examples/comparison.png)

Python 3.12推奨。リポジトリ直下で以下を実行します。見本の再生成には空の examples/output を使ってください。

```bash
python -m pip install .
python examples/demo.py
silhouette-light apply examples/output/shape.png --background examples/output/grid.png --out result.png
```

## できること

3種類の輪郭装飾を、背景の質感が透ける半透明レイヤーとして合成します。

| 装飾 | 色 | 標準不透明度 | 配置 |
|---|---|---|---|
| 白フチ | #FFFFFF | 55%（幅は画像幅の0.45%） | 人物の外部輪郭全周 |
| 増光帯 | #FFFFFF | 60%（移動量は画像幅の1.2%） | シルエットを光源方向へ平行移動し背面へ |
| 減光帯 | #000000 | 50%（移動量は画像幅の5.2%） | シルエットを投影影方向へ平行移動し背面へ |

光源は既定で右上（-30°）。不透明度は0～1です。プリセットは presets/ にあります。

レイヤー順序（上から）: キャラクター本体 → 白フチ → 増光帯 → 減光帯 →
床への投影影（任意）→ 背景画像。増光帯と減光帯の重なりは
`normal`（合成順どおり）/ `dark-on-top` / `bright-only` / `dark-only`
から選べます。ぼかしは原則なしで、各帯に個別指定できます。

## 光源を動かす

透過の立ち絵1枚、または同じサイズの透過PNG連番に対応します。連番はファイル名順です。JSONに0始まりのフレーム番号と光源角度を書き、指定点の間を短い回転方向で補間します。立ち絵は既定で48フレーム、`--frames` で変更できます。

```sh
python examples/animate_demo.py demo-input
silhouette-light animate demo-input/character.png --timeline demo-input/light.json --out-dir demo-frames
# MP4も必要なら、新しい出力先で --preview demo.mp4 を追加します。
# MP4には背景色が付き、libx264対応のFFmpegが必要です。
```

JSONでは `keyframes` に例として `[{"frame":0,"angle":-135},{"frame":47,"angle":45}]` を指定します。`easing` は `smooth`（既定）または `linear`。内側の影は任意で、`shadows` に影を落とす `caster`、受ける `receiver` のグレースケール画像（JSONからの相対パス）、ずらす `distance`（px）、必要に応じて `opacity`（0〜1）と `blur`（px）を指定します。マスクの白を有効、黒を無効として使います。前髪→額、あご→首、裾→脚などを別々に設定できます。光源と逆方向に影をずらし、受け側のマスク内かつ人物が不透明な画素だけを暗くします。

内側の影と `--neutral-base` は**立ち絵1枚向け**です。方向性の強い影を弱めた下地は事前に別ファイルとして作り、元の立ち絵と同じサイズ・透明度にしてください。エンジンは描き込み影の自動除去・立体推定・マスク追跡はしません。透過の出力はPNG連番です。MP4の確認用背景色は `--matte '#d0d1d9'` などで変更できます。既存ファイルは上書きしません。

### 足元から伸びる床影

タイムラインに `floor_shadow` を加えると、透過の立ち絵やPNG連番から
光源と反対方向へ、足元を起点に影を伸ばせます。省略時は無効です。
影は人物や輪郭の演出より下に重ね、プリセットの簡易床影とは二重に描きません。
`apply --shadow` は従来の動作のままです。

```json
{
  "keyframes": [{"frame": 0, "angle": -145}, {"frame": 20, "angle": -35}],
  "floor_shadow": {
    "length_keyframes": [{"frame": 0, "length": 0.30}, {"frame": 47, "length": 0.80}],
    "opacity": 0.36,
    "blur": 2
  }
}
```

光の向きとは別に、固定の `length`（既定0.45）か
`length_keyframes` のどちらかで長さを指定します。人物の高さを1とする
0〜3の比率で、0は非表示です。画面上の奥行き方向は短めになります。
`opacity` は0〜1（既定0.27）、`blur` は0〜50px（既定2）。
既定では各コマの人物の下端を起点にします。高さを固定したい場合は
`contact_y` に画像内の0始まりの行を指定してください。画像の外の影は切れます。

```sh
python examples/floor_demo.py floor-input
silhouette-light animate floor-input/character.png --timeline floor-input/floor.json --preset floor-input/floor-only.json --out-dir floor-frames
```

透過素材に対する平らな床の投影です。動画からの人物抽出・元の影の消去・階段や
壁、家具への投影は含みません。

## 入力

- 背景透過PNG / WebP（キー色未指定時はアルファを使用）
- 人物マスク画像（`--mask`、最優先）
- 白背景・クロマキー背景（`--key white` / `--key '#00ff00'`）
- 独立した背景画像（`--background`、サイズが違えばリサイズ）

合成済み画像（透過もマスクも無い画像）は、そのままでは画像全体が
人物として扱われ、帯が枠の外に隠れて効きません。任意依存の前段
`--auto-mask` を付けると、rembg の `isnet-anime` モデル（アニメ・
イラスト人物向け）で人物マスクを自動抽出してから合成します。
`--background` を省略した場合は元画像自体が背景になります。

```bash
pip install "rembg[cpu]"   # 任意依存。コアは Pillow + NumPy のみ
python3 -m silhouette_light.cli apply composited.png \
  --auto-mask --save-mask mask.png --out output.png
```

- モデル重み（約170MB）は同梱されず、初回実行時に rembg が
  ユーザーキャッシュへダウンロードします。
- 依存が無い環境で `--auto-mask` を付けると、インストール方法を
  示すエラーで終了します（コア機能には影響しません）。
- 標準措置として、抽出マスクの小さい誤判定の塊（画像の0.1%未満かつ
  最大の塊の2%未満。山や看板の一部など）は自動で除去します。最大の
  塊と、離れた別の人物のような大きい塊は残ります。生のマスクが
  要る場合は `--no-mask-cleanup` を付けます。
- アニメ人物以外（メカ・実写・3DCG等）は `--auto-mask-model
  isnet-general-use` が向きます。
- 抽出品質はモデル次第です。細い髪束・鎖・持ち物・人物に似た色の
  背景は欠けたり取り込まれたりします。`--save-mask` でマスクを
  目視確認してから使うのが安全です。確実さが要る場合は従来どおり
  透過素材か明示マスク（`--mask`、最優先）を推奨します。
- 複数人は一つのマスクになります。既存の帯が取り込まれる場合もあります。

## 使い方（CLI）

依存は Pillow と NumPy のみ。インストールしなくても、リポジトリ直下で
`python3 -m silhouette_light.cli` として実行できます。

```bash
python3 -m silhouette_light.cli apply character.png \
  --background background.png \
  --light-angle -45 \
  --out output.png \
  --layers-dir layers/
```

- `--light-angle`: 光源へ向かう方向（度、画像座標系）。`-45` は右上光源で、
  増光帯は右上、減光帯は左下へ動きます。`0`=右、`90`=下、`180`=左。
- `--bright-xy 12,-8` / `--dark-xy=-18,12`: ピクセル単位の個別オフセット。
- `--bright-offset-ratio` / `--dark-offset-ratio`: 画像幅に対する割合。
  減光帯は 0.03〜0.04 程度も試せます。
- `--outline-opacity` / `--bright-opacity` / `--dark-opacity`: 0〜1。
- `--dark-color`: 減光帯の色。既定は黒 `#000000`。`#rrggbb` で指定色、
  `auto` でキャラ全体で最も多く占める色を抽出してそのまま使います
  。
- `--no-outline` / `--no-bright` / `--no-dark`: 各装飾のOFF。
- `--outline-variable`: 白フチの幅を曲率で強弱させます。凹んだ所は
  最大+60%太く、凸の先端は最大-40%細くなります。
- `--outline-dark-side`: 黒帯側の白フチを強くします。
  `--outline-variable` と併用すると曲率＋黒帯側の両方になります。
- `--shadow`: 柔らかい床影シルエットを有効化。
- `--preset presets/default.json`: プリセット読込。
  `--save-preset out.json` で実効設定を保存できます。

出力先を `result.jpg` または `result.jpeg` にすると、合成結果をJPEGで保存します。

```bash
silhouette-light apply character.webp --dark-opacity 0.5 --out result.jpg
```

JPEGでは残った透明部分を白で埋めます。透過や画素の保持にはPNGを使用してください。
すでに背景が入ったWebPには `--mask mask.png` または `--auto-mask` を指定します。

`--layers-dir` を付けると
`character / outline / bright / dark / shadow / transparent / composite`
の各レイヤーPNGも書き出します（`transparent` は透過PNG出力として使えます）。

## 使い方（Python）

このフォルダを置き、CLI か Python モジュールとして直接呼びます。
常駐APIには依存しません。

```python
from silhouette_light import Settings, render

layers = render("character.png", background="background.png",
                settings=Settings(light_angle=-45))
layers["composite"].save("output.png")
```

## テスト

```bash
python3 -m unittest discover -v
```

合成図形のみで、方向連動・質感透過・本体画素不変・マスク優先・
キーカラー・重なり処理・高解像度・CLI・プリセット往復を検証します。

## 注意

CLIの出力には未使用のパスを指定します。人物レイヤーのRGBを保ち、透過部分は背面と合成します。
明示マスクは白が人物、黒が背景の濃淡画像です。キー色抽出では白い衣装なども抜けるため、マスクを推奨します。

[旧版のブラウザツール](https://github.com/sena90s/character-sheet-kit/tree/archive/character-sheet-kit) · [MIT](LICENSE)
