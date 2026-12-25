---
name: daily-publish-shorts
description: >-
  Publishes a verified Day XX prototype into games/dayXX-<slug>/, generates the
  1200x630 OGP image and 60fps 1080x1920 Shorts script/metadata (with Section 8
  zero-cutoff narration and 4-expression Genkai-kun mascot switching), updates
  catalog/portal/README, pushes to main, runs GitHub Actions youtube_upload.yml
  (unlisted + auto comment), uploads the MP4 to Google Drive, records the video ID
  in shorts/ANALYTICS_LOG.md, and delivers actionable URL cards. Use when the user
  says "動画上げといて送っといて", "本番反映してアップして", or "Shorts公開して".
---

# Daily Publish & Shorts Upload Runbook

Day 40 で検証済みの6ステップ本番公開＆動画アップロード＆Drive送付ワークフローです。

## Steps

1. **本番ゲーム反映＆`DEMO_MODE` フック追加**
   - 試遊HTMLを `games/dayXX-<slug>/index.html` へコピーし、以下を追加：
     - `const DEMO_MODE = new URLSearchParams(window.location.search).get('demo') === '1';`
     - `DEMO_MODE` 時は `pixelRatio = 1.25`、`THREE.BasicShadowMap`、影マップ `512×512`、`fxCanvas.width/height = glCanvas.width/height`。
     - 物理・2D FX（フラッシュ減衰・飛沫・紙吹雪）を `stepSim(dt, tNow)` / `step2DFX(dt)` に分離し、`renderFrame(dt, tNow)` は描画のみにする（`DEMO_MODE` 時は自動 rAF 停止）。
     - `showResultScreen()` 先頭で `if (DEMO_MODE) return;`。
     - `window.__DAYXX_DEMO__`（`startStage`, シーン操作, GOD演出, 崩壊演出, `advance`, `stepOnly`, `getState`）を公開。
   - `node --check` と Playwright `?demo=1` でエラー 0 件を確認する。

2. **OGP 画像生成（`games/dayXX-<slug>/ogp.png`・1200×630 RGB PNG）**
   - Playwright（`1200×630`）で `?demo=1` の一番映える瞬間を撮影し、PIL（`NotoSansCJK-Bold.ttc`）で以下を合成：
     - 上端 14px 赤→黄帯、左上 `DAY XX | ...` バッジ、下部ビネット＋タイトル＋サブタイトル。
   - `view_file` で文字切れ・被りが無いことを目視確認する。

3. **Shorts メタデータ＆生成スクリプト作成（`shorts/dayXX/`）**
   - `shorts/dayXX/youtube_metadata.txt` を `SHORTS_RULES.md` §3 準拠で作成（タイトル100文字以内・ハッシュタグ最大3個・固定コメント案に同じ二択問いかけ＆ゲームURL）。
   - `shorts/dayXX/generate_shorts.py`（参考：`shorts/day40/generate_shorts.py`）を作成：
     - `numpy` と `find_ffmpeg()` は遅延インポート／遅延呼び出し（VM上で `--preview-frames` を動かすため）。
     - **セクション8厳守**：`silenceremove`/`areverse` 禁止、NumPy `-55dB` 無音カット（頭25ms/尾90ms保持）、2パス実測配置（`gap >= 0.15s`, `tail_margin >= 0.45s`, `atempo <= 1.18x`）、最大4セリフ・絵文字/ｗ/…禁止、BGM `-7dB` & SFX `-4dB` 同時ダッキング、`apad,atrim=0:TOTAL_DUR`、ビルド時 assert。
     - **限界くん固定4表情パックの切替**（`shorts/assets/genkaikun*.png` を再利用、新規生成禁止）：
       - 0.00s 大惨事フック＆終盤崩壊オチ → `genkaikun_shock.png`
       - GOD 成功演出 → `genkaikun_smug.png`
       - 中盤ハラハラ＆二択問いかけ → `genkaikun_panic.png`
       - その他・デフォルト → `genkaikun.png`
   - `python3 -m py_compile`、`validate_narration_texts()`、`--preview-frames` を実行し、5枚のプレビュー画像を `view_file` で目視確認後、`rm -rf shorts/dayXX/render_cache`。

4. **カタログ・ポータル更新＆プッシュ**
   - `CATALOG.md` / `CATALOG.json`（JSONパース確認）/ `index.html` / `README.md` を更新。
   - `git status -s` でちょうど8ファイル（`games/dayXX-<slug>/{index.html,ogp.png}`, `shorts/dayXX/{generate_shorts.py,youtube_metadata.txt}`, `CATALOG.md`, `CATALOG.json`, `index.html`, `README.md`）のみ確認し、`git pull --rebase origin main` → commit → push。

5. **GitHub Actions 実行＆ログ検証**
   - `gh workflow run youtube_upload.yml -f day=XX -f privacy=unlisted -f post_comment=true`
   - 新規 `<RUN_ID>` を取得して完了待機（`gh run watch` は 10m タイムアウトがあり得るため、タイムアウト時は `gh run view <RUN_ID> --json status,conclusion,jobs` で確認）。
   - ログで `[VO ASSERT OK]`（`overlap=0 truncated_samples=0`）、`[AUDIO CHECK]`、`Uploaded as 'unlisted'`（`<VIDEO_ID>`）、`Posted comment`（`<COMMENT_ID>`）を確認。

6. **Google Drive 送付・`ANALYTICS_LOG.md` 記録・URLカード配信**
   - `gh run download <RUN_ID> -n dayXX-short-video -D <scratch>/dayXX_artifact` → ファイルサイズ確認。
   - `gdrive mutate upload <scratch>/dayXX_artifact/dayXX_short.mp4`（**`--type anyone` での一般公開はしない**）→ `gdrive readonly url <DRIVE_FILE_ID>` で URL 取得。
   - `git pull --rebase origin main` → `shorts/ANALYTICS_LOG.md` の Day XX 行へ `<VIDEO_ID>` 記録 → commit & push (`docs(dayXX): record YouTube video ID <VIDEO_ID> in ANALYTICS_LOG.md`)。
   - 4つの `UserFacing: true` `.url.json` カードを作成（YouTube Studio / YouTube Shorts / Google Drive MP4 / GitHub Pages 本番ゲーム）し、公開切替＆コメント固定案内を添えて報告する。
