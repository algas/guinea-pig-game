# CLAUDE.md

モルモット（三毛のイングリッシュ系）を主役にした Web ゲームのプロジェクト。
今は「ゲーム本体」の前段階で、**3Dモデル・毛並み・待機/歩行アニメーション・鳴き声**が Babylon.js 上で動くデモまでできている。
これまでの経緯と判断の理由は `docs/HISTORY.md` にある。

- 画面の文言（index.html の表示・aria-label、エラーメッセージ）と README は英語で書く。コード内のコメントと CLAUDE.md・docs/ は日本語
- 見た目の基準は `docs/reference/guinea-pig-photo.jpg`（白い鼻筋、目のまわりと頬がオレンジ、左耳側の頭頂に黒ぶち、白い首、オレンジの背中、白い帯、黒いお尻）

## コマンド

```bash
npm install            # 初回のみ
npm run dev            # 開発サーバー（http://localhost:5173）
npm run build          # dist/ に書き出し
npm run check          # GLB 検証 + スモークテスト（先に build が必要）
npm run voices         # 鳴き声を .artifacts/voice-*.wav に書き出す（先に build が必要）
npm run model          # 3Dモデルを再生成（Python。下記参照）
```

モデル生成の準備（Python 3.10+）:
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r tools/model/requirements.txt
```

## ファイル構成

```
index.html                 画面の骨組み（タイトル、操作ボタン、canvas）
src/main.js                シーン・ライト・床・モデル読み込み・シェルファー・アニメーション・UI（すべてここ）
src/voice.js               鳴き声の合成（Web Audio。外部音源なし）
src/room.js                部屋の背景（オンのときだけ遅延読み込み）
src/style.css              画面のスタイル（ライト/ダーク対応）
src/model/landmarks.json   目と鼻の位置（generate_model.py が出力。毛を短くする場所に使う）
public/models/guinea_pig.glb  3Dモデル（generate_model.py が出力）
tools/model/generate_model.py モデル生成（SDF → マーチングキューブ → 頂点カラー → ボーン/ウェイト → GLB）
tools/check/*.mjs          検証（GLB 検証、ヘッドレス Chrome でのスモークテスト、WAV 書き出し）
docs/                      経緯と参照写真
```

## ダウンロードサイズ

- 初回の読み込みは約 2.8MB（gzip で約 0.9MB）。内訳は JS 約 1.3MB ＋ 遅延読み込みの小さな JS（部屋 `room.js` は約 19KB）、モデル約 1.1MB
- Babylon は `@babylonjs/core` などの ES モジュール版を**ファイル単位で import** している（`main.js` 冒頭）。新しいクラスを使うときは、そのファイルを import して `BABYLON` オブジェクトに足す。パッケージの入口（`@babylonjs/core` や `@babylonjs/loaders/glTF/2.0`）から読むと、使わない機能まで入って数 MB 増える
- `scene.createPickingRay` は `@babylonjs/core/Culling/ray`、影は `shadowGeneratorSceneComponent` の副作用 import が必要。足りないと実行時エラーになるので `npm run check` で確かめる
- glTF の拡張機能（Draco など）は読み込んでいない。モデルで拡張を使うならローダーの import も見直す

## 座標系・単位

- 単位 m（実寸。全長約 31cm）、**Y-up、前方 +Z**、原点は足元中央
- Babylon は左手系だが、glTF ローダーが `__root__` で反転を吸収している。ボーン操作はボーンのローカル空間で行うので意識しなくてよい

## 3Dモデル（public/models/guinea_pig.glb）

- メッシュは 3 つ：`fur_body`（胴〜頭〜口元の一体メッシュ、毛を生やす）、`skin_parts`（耳・鼻・足と爪）、`eyes`
- 模様は**頂点カラー COLOR_0（リニア値）**。StandardMaterial に渡すため `main.js` で読み込み後にガンマ補正している。テクスチャは使っていない
- 容量を減らすため、属性は整数に詰めている（色・ウェイトは 16bit 正規化、ジョイントは 8bit、インデックスは 16bit）。色は RGBA（A=1）なので、`main.js` で `hasVertexAlpha = false` にしている（しないと半透明扱いになり、足が透けて影も消える）
- 約 4 万三角形。glTF 公式バリデーターでエラー・警告 0 を維持すること（`npm run check:glb`）
- `generate_model.py` は乱数シード固定なので、同じコード・同じライブラリなら**バイト単位で同じ GLB** が出る（numpy などのバージョンが違うと浮動小数の末尾が少し変わる）。形や模様を変えたら `npm run model` で GLB と landmarks.json を一緒に更新する
- 形状は `body_sdf()` の楕円体の組み合わせ（smooth-min で融合）。模様は `coat()`、耳は `petal_ear()`、足は `paw_mesh()`
- 足は 1 本ずつ小さな SDF（`paw_sdf()`：手のひら/足裏の楕円体＋指の先細りカプセル）をマーチングキューブにしたもの。前足は指 4 本、後ろ足はかかとまで接地する細長い足裏に指 3 本、それぞれ爪付き。形は `PAW` の数値、位置は `FRONT_LEG` / `BACK_LEG`
- 前脚は `body_sdf()` に短い脚として足してあり、手首まで毛が生える。足の甲〜手首の頂点カラーはその場所の毛色に寄せ、ピンクは指先と足裏だけ

### ボーン（11 本）

```
root ─ hips ─┬ leg_back.L / leg_back.R
             └ chest ─┬ leg_front.L / leg_front.R
                      └ head ─┬ nose
                              ├ ear.L
                              └ ear.R
```
- `root` を動かすと全体が移動・回転する（歩行の移動は root の位置と向き）
- 胴体のウェイトは hips → chest → head → nose へ z 方向になめらかに移る。前脚の部分はほぼ前足ボーンに乗り、後ろ足の付け根まわりは後ろ足ボーンにも少し乗る
- 耳・鼻・足・目は対応するボーンに 100% 固定

## 毛並み（シェルファー）

- `fur_body` を `SHELLS` 枚複製し、各層を `CustomMaterial` で法線方向に押し出して、ハッシュノイズで毛の断面以外を `discard` している（`main.js` の `furMaterial(h)`）
- 層の数：PC 30 / タッチ端末 18。URL の `?shells=N` で上書きできる（0 で毛なし）。描画負荷は層の数にほぼ比例する
- 毛の長さは場所で変えている：鼻先・口元は短く、目のまわり（landmarks.eye）と鼻（landmarks.nose）の近くはほぼ 0、お腹側も短い。毛は後ろ下方向に寝かせている（`comb`）
- **毛は Babylon のシェーダーなので GLB 単体には入っていない**。別のエンジンでは毛のない体として表示される

## アニメーション（すべて手続き的。キーフレームなし）

`scene.onBeforeRenderObservable` の中で毎フレーム計算している。状態は `g` オブジェクトにまとまっている。

- 状態は `idle`（待機）と `walk`（歩行）。`w`（歩いている度合い 0..1）で 2 つの動きをなめらかに混ぜる
- 歩行：今いる場所から 10〜28cm 先のランダムな目的地（半径 `ROAM_RADIUS` 内）へ向かう。着いたら 6 割の確率で立ち止まり（1〜5 秒、ときどき 4〜7 秒）、休まず歩くのは最大 2 区間。止まっている間は `w` が 0 に近づくので待機の動きが自然に出る。walk に切り替えた直後はすぐ歩き出す。対角の足が同時に出るトロット風。`WALK_SPEED`（m/s）と `STEP_FREQ`（歩/秒）で調整
- 待機：呼吸（chest/hips のスケール）、見回し、鼻ひくひく、耳ぴくっ
- ボーン操作は `setRot(name, x, y, z)` / `setPos` / `setScale`。いずれも**休止姿勢からの差分**
- ⚠️ `head` の回転 x（ピッチ）は**正で鼻先が下がる、負で上がる**（実測済み）
- `dt` は 0.05 秒で頭打ちにしている（タブ復帰時の飛び防止）。そのため低フレームレートでは時間がゆっくり進む
- カメラと接地影（`contactAO`）は root に追従する
- 影を落とすライト（`sun`）も root に追従する。スキンメッシュのバウンディングは休止姿勢のままで自動の影範囲が使えないため、範囲は `shadowFrustumSize` で固定している

## 部屋の背景（src/room.js）

- モルモットを飼っている家庭のリビング。フローリング・壁・天井、丸いラグとサークル（柵）、サークルの中に木のハウス・牧草・えさ皿・にんじん、部屋に窓とカーテン・飼育ケージ・ソファ・観葉植物・本棚・テレビ台・ドア
- 「Room」ボタンでオンオフ。初期値はオンで、`?room=0` でオフから始める。**オフにすると従来の表示（フェードする床だけ）に戻る**。オンでは `ground` を隠し、`body` に `room-on` クラスを付けてタイトルに下地を敷く
- `room.js` は最初にオンにしたときだけ `import()` で読み込む。Babylon のビルダーなどはこのファイルで個別に import している
- 実寸（m）で、部屋は 4.6m 四方・天井 2.4m。カメラが最も離れても（半径 1.2m＋歩く範囲 0.32m）壁や家具に入らない大きさにしてある
- 小物はモルモットの歩く範囲（半径 `ROAM_RADIUS` 0.32m）の外、サークル（半径 0.7m）の内側に置く。当たり判定はないので、近づくと体がハウスにめり込むことがある
- テクスチャ（木目・壁紙・ラグ・牧草・カーテン・窓の外）は外部の画像を使わず canvas に描く。乱数はシード固定
- ⚠️ `DynamicTexture` は初期値が CLAMP。`uScale` で繰り返し貼るなら `wrapU/wrapV` を WRAP にする（しないと 1 枚目の外は端の色が伸びる。`canvasTex()` で設定済み）
- 金網・牧草・ペレットのような細かい部品は `Mesh.MergeMeshes` で 1 つにまとめる。金網を透過テクスチャで作ると、遠くで縮小されたときに棒が消える
- 影はラグにだけ落とす（床は影を受けない）。動かないので行列と材質は freeze している

## 鳴き声（src/voice.js）

- 3 種類を合成：`wheek`（ウィーク。高く上がる声を 2〜5 回）、`purr`（グルグル。約 20Hz で震える低い声）、`chut`（クックッ。短いつぶやき）
- `pattern(kind)` がイベント列（各音の開始時刻・長さ・音程）を作り、**音とアニメーションが同じ列を見て動く**（鳴くと頭を上げる、グルグルで体が震える）
- ブラウザの自動再生制限のため、操作で `GPVoice.unlock()` するまで音は出ない。`pointerup` / `touchend` / `click` / `keydown` を capture で受け、鳴らせる状態（`running`）になるまで操作のたびに試す
  - ⚠️ タッチの `pointerdown` は Android の Chrome などで「ユーザー操作」に数えられないので、音の有効化に使わない
  - `resume()` は非同期なので、再開待ちの間に鳴いた声は再開後に鳴らす（0.4 秒以上かかったら捨てる）。状態は `guineaPig.sound.state` で読める
  - ヘッドレス Chrome は自動再生制限を再現しないので、スマホで音が出ない問題は実機で確かめる
- 画面上の左右位置とカメラからの距離で、パンと音量を変えている
- Claude は音を聞けないので、**音を変えたら `npm run voices` で WAV を書き出し、利用者に聞いてもらう**。スペクトログラムで形を確認するのは有効

## ゲームから使う API（window.guineaPig）

```js
guineaPig.setState("walk");      // "idle" | "walk"
guineaPig.say("wheek");          // "wheek" | "purr" | "chut"
guineaPig.state;                 // 現在の状態
guineaPig.calling;               // 鳴いている最中の種類（なければ null）
guineaPig.position;              // { x, z, heading }
guineaPig.moving;                // 実際に歩いて（向きを変えて）いるか。walk 中も立ち止まると false
guineaPig.time;                  // アニメーション上の経過秒
guineaPig.sound.setMuted(true);  // setVolume(0..1) も可。sound.state で音声の状態
```
UI 操作：本体をタップすると「なでる」扱いでグルグル（たまにウィーク）。歩行中はときどきクックッ、待機中もたまに自分から鳴く。

## 検証のしかた

変更したら最低でも `npm run build && npm run check` を通す。見た目に関わる変更では、**`.artifacts/` のスクリーンショットを実際に見て確認する**（desktop-idle / desktop-walk / desktop-wheek / desktop-room-off / mobile）。

- スモークテストはヘッドレス Chrome で、歩行で前進する・walk 中に歩いたり止まったりする・待機で止まる・鳴くと頭が上がる・床のタップでは鳴かず本体のタップで鳴く・部屋のオンオフ（オフで元の床に戻る、`?room=0` では読み込まない）・エラーがない、を確認する
- 動きの検証は `?shells=6` で軽くし、**実時間ではなく `guineaPig.time`（アニメーション時間）で待つ**。GPU のない環境では毎秒数コマしか出ないため、実時間で待つと失敗する
- GPU のない Linux などでは WebGL を SwiftShader で動かす設定にしてある。手元の Chrome を使う場合は `CHROME_PATH=/path/to/chrome npm run check:smoke`
- 外部サイト（Google Fonts）の読み込み失敗はエラーとして数えない

## 既知の課題・次にやりそうなこと

- `main.js` が 1 ファイルに全部入っている。ゲームを作り始めたら、シーン / 毛 / モルモット（アニメ・状態）/ UI に分けるとよい
- 歩行は足の接地を計算していない（IK なし）ので、旋回時などに足が少し滑って見える
- 当たり判定・障害物・地形はない。移動範囲は半径 `ROAM_RADIUS` の円
- 模様は頂点カラーなので細かい柄は描けない。細部を描き込むならテクスチャ（UV）方式への変更が必要
- 古いスマホではシェルファーが重い可能性がある（`?shells=` で調整）

## 公開版

claude.ai 上の公開デモ（このリポジトリと同じ内容の 1 ファイル版）：
https://claude.ai/artifact/B2VCUKWvdykHMDEhqWcZ4D
