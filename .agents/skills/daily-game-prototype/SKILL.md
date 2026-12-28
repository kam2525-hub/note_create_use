---
name: daily-game-prototype
description: >-
  Builds a self-contained single-file HTML Three.js playable prototype artifact
  for note_create_use (zero external CDN, one-thumb controls, 5 stages + endless +
  30s tutorial + Web Audio ASMR + result PNG/X share), validates JS syntax and
  headless Playwright screenshots, and delivers it for play-testing before repo commit.
  Use when the user selects a game idea to build (e.g., "1番作って", "○○の試遊版作って").
---

# Daily Game Prototype

`GAME_RULES.md` §1–4 に従い、ローカルサーバー不要の1ファイル完結 HTML 試遊版を最優先で作成・検証する手順です。

## Steps

1. **Three.js バンドルの抽出**
   - 直近の本番ゲーム（例：`games/day40-champagne-pour-3d/index.html` または最新 `dayXX-*`）の最初の `<script>...</script>` ブロックから `three.min.js` を抽出し、会話の `scratch/three.min.js` に保存する。
2. **単一 HTML アーティファクト作成**
   - 会話のアーティファクトディレクトリ直下に `dayXX-<slug>.html`（`UserFacing: true`, `RequestFeedback: false`）を作成する。
   - 必須要件：
     - **外部CDN・別ファイル参照ゼロ**（Three.js は `/*__THREE_JS_INLINE__*/` プレースホルダ経由でインライン注入）。
     - **0.3秒ルール＆親指1本操作**（タップ／長押し／左右ドラッグの1〜2動作）。
     - **全5コース＋🔥限界エンドレス＋30秒入門**、コースごとにテーマ色・演出・弁償額を拡張。
     - **成功快感×ド派手な失敗オチ**（`0.00mm` / GOD 演出、崩壊・飛散・レンズヒビ／直撃、ヒットストップ）。
     - **Web Audio ASMR 合成音**（ミュート切替付き）。単純な電子音にせず、題材・物理現象に合わせた現実的な音（例：水なら気泡共振の「ぽちゃん」＋飛沫ノイズ＋余韻など多層合成）を主役に設計する（`GAME_RULES.md §1-8`）。
     - **結果画面**：大きくスコア／弁償額、`📸 画像を保存`（1200×630 PNG / Web Share API対応）、`𝕏 シェア` ボタン、OGP メタタグ。
   - 造形品質は固有シルエット・質感（`LatheGeometry` / テクスチャ / `MeshPhysicalMaterial`）でアニメ水準約80%以上を目指す。
3. **構文＆目視検証**
   - 2番目の `<script>` ブロックを `node --check` で構文チェック（終了コード 0）。
   - HTML 内に外部 `<script src>`, `<link href="http...">`, `<img src="http...">` が無いことを確認。
   - Playwright（`--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader`）で以下を撮影し、`view_file` で目視確認：
     - モバイル縦 `420×820`：タイトル、中盤／高レベル、プレイ中、失敗オチ瞬間、リザルトカード
     - デスクトップ横 `960×640`：見切れ・重なりがないこと
     - コンソールエラー 0件・外部リクエスト 0件
   - 問題（被り・白飛び・中文字折り返し・カメラ見切れ等）があれば修正し、該当フレームを再撮影して確認する。
4. **試遊引き渡し**
   - リポジトリはまだ変更せず（`git status` クリーン確認）、アーティファクトリンクと操作方法・動作確認結果を簡潔に提示して試遊フィードバックを待つ。
