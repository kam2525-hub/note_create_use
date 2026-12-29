# AGENTS.md — `note_create_use` 運用指針

毎日1本、**スマホで0.3秒で理解できるブラウザゲーム**＋**YouTube Shorts（1080×1920・60fps・14.4s）**を制作するリポジトリです（100日チャレンジ）。

## 正本ドキュメント（詳細は必要時のみ参照）
- ゲーム制作ルール: [GAME_RULES.md](GAME_RULES.md)
- Shorts制作・音声ルール: [shorts/SHORTS_RULES.md](shorts/SHORTS_RULES.md)
- 重複防止カタログ: [CATALOG.md](CATALOG.md) / [CATALOG.json](CATALOG.json)
- 実測ログ: [shorts/ANALYTICS_LOG.md](shorts/ANALYTICS_LOG.md) / `shorts/analytics.json`
- ネタ帳＆外部プロンプト集: [shorts/IDEA_BACKLOG.md](shorts/IDEA_BACKLOG.md)

## ワークスペース・スキル（`.agents/skills/`）
タスクに応じて該当スキルを起動してください。
- 題材相談（「今日のゲーム何がいい？」等）→ `daily-topic-ideation`
- 試遊プロトタイプ作成（「○番作って」等）→ `daily-game-prototype`
- 本番反映・OGP・Shorts・YouTubeアップ・Drive送付（「動画上げといて送っといて」等）→ `daily-publish-shorts`
- Google製品・クラウド技術選定や設定ガイド（`google/skills` オンデマンド検索ルーター）→ `finding-google-skills`
- Web UIアニメーション実装・調整（`motiondivision/motion` 公式ガイド。ローカル同梱 `lib/motion.min.js` / `lib/motion.esm.min.js` 利用可）→ `motion-animate`
- `.agents/plugins/stitch-{design,build,utilities}`（`google-labs-code/stitch-skills` 公式プラグイン3種：UIデザイン・`DESIGN.md`抽出・コード生成）

## 必須ガードレール（Day 32–40 実践知）
1. **試遊プレビュー最優先**: 新規ゲームはまず1ファイル完結 HTML アーティファクト（Three.js インライン同梱・外部CDNゼロ・ローカルサーバー不使用）で提示し、確認前に本番コミットしない。
2. **本番ゲーム標準フック**: `games/dayXX-<slug>/index.html` には `DEMO_MODE`（`?demo=1`, DPR `1.25`, `BasicShadowMap`, 512px影, `fxCanvas = glCanvas`, `stepSim`＋`step2DFX`＋`renderFrame` 分離, `showResultScreen` 抑止, `window.__DAYXX_DEMO__`）を必ず組み込む。
3. **プレビュー先行確認**: `shorts/dayXX/generate_shorts.py` では `numpy` / `find_ffmpeg()` を遅延ロードし、プッシュ前に `--preview-frames` の5枚を目視確認してから `render_cache/` を削除する。
4. **ナレーション途切れゼロ（SHORTS_RULES §8）**: `silenceremove` / `areverse` 全面禁止。2パス実測配置・最小余白 `0.15s`・末尾余白 `0.45s`・`atempo <= 1.18`・BGM/SFX 同時ダッキング・`apad,atrim=0:TOTAL_DUR`・ビルド時 assert 必須。
5. **限界くん固定パック再利用**: 左上120pxのマスコットは `shorts/assets/genkaikun*.png` の4表情パックを再利用する（毎日新規生成しない）。
6. **競合防止**: `shorts/ANALYTICS_LOG.md` 更新前は定期ワークフロー（`update_analytics.yml`）との衝突を防ぐため必ず `git pull --rebase origin main` を実行する。
7. **除外＆プライバシー**: MP4・`render_cache/`・`shorts/dayXX/output/` はコミット禁止。Google Drive への動画アップロード時は `--type anyone` で一般公開しない。
