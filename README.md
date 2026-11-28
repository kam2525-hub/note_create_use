# note_create_use — 1日1ゲーム＋ショート動画ラボ

毎日1本、遊べるブラウザゲームを作成し、以下をワンセットで生成するリポジトリです（Day 14以降はゲーム本体＋Shorts動画に集中し、note記事・コピペ画面・サムネ生成は廃止）。

1. **Webゲーム本体**（`games/`）
2. **YouTube Shorts / TikTok / Reels 用 縦型ショート動画（1080×1920 60fps MP4）＆ メタデータ**（`shorts/`）

## 制作ルール・カタログ
- ゲーム制作方針（方針B）: [GAME_RULES.md](GAME_RULES.md)
- Shorts制作ルール: [shorts/SHORTS_RULES.md](shorts/SHORTS_RULES.md)
- 重複防止カタログ: [CATALOG.md](CATALOG.md) / [CATALOG.json](CATALOG.json)

## Day 14: PUTCHIN MASTER 3D（極限・一人称3D プリンのプッチン着地）
- ゲーム本体: [games/day14-pudding-3d/index.html](games/day14-pudding-3d/index.html)
- Shorts 生成スクリプト（60fps・14.5s）: [shorts/day14/generate_shorts.py](shorts/day14/generate_shorts.py)
- YouTube メタデータ: [shorts/day14/youtube_metadata.txt](shorts/day14/youtube_metadata.txt)

## Day 13: YUGIRI MASTER 3D（極限・一人称3Dカップ焼きそば湯切り）
- ゲーム本体: [games/day13-yugiri-3d/index.html](games/day13-yugiri-3d/index.html)
- スプレッドシート全国ランキングGAS: [games/day13-yugiri-3d/gas_ranking.gs](games/day13-yugiri-3d/gas_ranking.gs) / [設定手順](games/day13-yugiri-3d/RANKING_SETUP.md)
- 1クリックコピペヘルパー: [notes/day13/copy_helper.html](notes/day13/copy_helper.html)
- note 記事原稿: [notes/day13/note_draft.md](notes/day13/note_draft.md)
- YouTube メタデータ: [notes/day13/youtube_metadata.txt](notes/day13/youtube_metadata.txt)
- サムネ／Shorts スクリプト: [shorts/day13/generate_shorts.py](shorts/day13/generate_shorts.py)

## Day 12: WARIBASHI MASTER 3D（極限・一人称3D割り箸割り）
- ゲーム本体: [games/day12-waribashi-3d/index.html](games/day12-waribashi-3d/index.html)
- スプレッドシート全国ランキングGAS: [games/day12-waribashi-3d/gas_ranking.gs](games/day12-waribashi-3d/gas_ranking.gs) / [設定手順](games/day12-waribashi-3d/RANKING_SETUP.md)
- 1クリックコピペヘルパー: [notes/day12/copy_helper.html](notes/day12/copy_helper.html)
- note 記事原稿: [notes/day12/note_draft.md](notes/day12/note_draft.md)
- YouTube メタデータ: [notes/day12/youtube_metadata.txt](notes/day12/youtube_metadata.txt)
- サムネ／Shorts スクリプト: [shorts/day12/generate_shorts.py](shorts/day12/generate_shorts.py)

## Day 11: SKY SMASH 3D（一人称3Dバドミントン・スマッシュ×ヘアピン×ハイクリア）
- ゲーム本体: [games/day11-sky-smash-3d/index.html](games/day11-sky-smash-3d/index.html)
- 1クリックコピペヘルパー: [notes/day11/copy_helper.html](notes/day11/copy_helper.html)
- note 記事原稿: [notes/day11/note_draft.md](notes/day11/note_draft.md)
- YouTube メタデータ: [notes/day11/youtube_metadata.txt](notes/day11/youtube_metadata.txt)

## Day 10: おなら立ち幅跳び 999（ONARA LONG JUMP 999）
- ゲーム本体: [games/day10-onara-long-jump/index.html](games/day10-onara-long-jump/index.html)
- 1クリックコピペヘルパー: [notes/day10/copy_helper.html](notes/day10/copy_helper.html)
- note 記事原稿: [notes/day10/note_draft.md](notes/day10/note_draft.md)
- YouTube メタデータ: [notes/day10/youtube_metadata.txt](notes/day10/youtube_metadata.txt)
- ショート動画生成スクリプト（1080×1920・`DAY 10` サムネ＆チャンネル登録＆リクエストCTA込み）: [shorts/day10/generate_shorts.py](shorts/day10/generate_shorts.py)

## Day 09: OVERCLOCK GUNNER 3D（全20種ランダム武器切替×本格一人称3Dシューティング）
- ゲーム本体: [games/day09-overclock-gunner-3d/index.html](games/day09-overclock-gunner-3d/index.html)
- 1クリックコピペヘルパー: [notes/day09/copy_helper.html](notes/day09/copy_helper.html)
- note 記事原稿: [notes/day09/note_draft.md](notes/day09/note_draft.md)
- YouTube メタデータ: [notes/day09/youtube_metadata.txt](notes/day09/youtube_metadata.txt)
- ショート動画生成スクリプト（1080×1920・全20種武器ルーレット＆チャンネル登録＆リクエストCTA込み）: [shorts/day09/generate_shorts.py](shorts/day09/generate_shorts.py)

## Day 08: ACE SPIKE 3D（一人称3Dバレーボール・トス×スパイク×レシーブ）
- ゲーム本体: [games/day08-ace-spike-3d/index.html](games/day08-ace-spike-3d/index.html)
- 1クリックコピペヘルパー: [notes/day08/copy_helper.html](notes/day08/copy_helper.html)
- note 記事原稿: [notes/day08/note_draft.md](notes/day08/note_draft.md)
- ショート動画生成スクリプト（1080×1920・チャンネル登録＆リクエストCTA込み）: [shorts/day08/generate_shorts.py](shorts/day08/generate_shorts.py)

## Day 07: PHANTOM RUSH 3D（一人称パルクール斬撃×異界ボス決戦）
- ゲーム本体: [games/day07-phantom-rush-3d/index.html](games/day07-phantom-rush-3d/index.html)
- 1クリックコピペヘルパー: [notes/day07/copy_helper.html](notes/day07/copy_helper.html)
- note 記事原稿: [notes/day07/note_draft.md](notes/day07/note_draft.md)
- ショート動画生成スクリプト（1080×1920・チャンネル登録＆リクエストCTA込み）: [shorts/day07/generate_shorts.py](shorts/day07/generate_shorts.py)
- ショート動画 毎回必須CTAルール: [shorts/SHORTS_RULES.md](shorts/SHORTS_RULES.md)

## Day 06: COUNTER KO 3D（Three.js 一人称ネオン3Dボクシング・全4難度×5試合）
- ゲーム本体: [games/day06-counter-ko-3d/index.html](games/day06-counter-ko-3d/index.html)
- 1クリックコピペヘルパー: [notes/day06/copy_helper.html](notes/day06/copy_helper.html)
- note 記事原稿: [notes/day06/note_draft.md](notes/day06/note_draft.md)
- ショート動画生成スクリプト（1080×1920 60fps・新テイスト Fight-Night バズ編集）: [shorts/day06/generate_shorts.py](shorts/day06/generate_shorts.py)

## Day 05: CROWD ×999（あの広告の増殖ゲートをガチ神ゲー化）
- ゲーム本体: [games/day05-crowd-999/index.html](games/day05-crowd-999/index.html)
- 1クリックコピペヘルパー: [notes/day05/copy_helper.html](notes/day05/copy_helper.html)
- note 記事原稿: [notes/day05/note_draft.md](notes/day05/note_draft.md)
- ショート動画生成スクリプト（1080×1920 フルスクリーン60fps）: [shorts/day05/generate_shorts.py](shorts/day05/generate_shorts.py)

## Day 04: ELEVEN DRIBBLE（一人称3D・11人抜きドリブルサッカー）
- ゲーム本体: [games/day04-eleven-dribble/index.html](games/day04-eleven-dribble/index.html)
- 1クリックコピペヘルパー: [notes/day04/copy_helper.html](notes/day04/copy_helper.html)
- note 記事原稿: [notes/day04/note_draft.md](notes/day04/note_draft.md)
- ショート動画生成スクリプト（1080×1920 フルスクリーン60fps＋音声ナレーション）: [shorts/day04/generate_shorts.py](shorts/day04/generate_shorts.py)

## Day 03: BLINK SLASH 99（時間停止ワープ斬り×刀スタイル解放）
- ゲーム本体: [games/day03-blink-slash/index.html](games/day03-blink-slash/index.html)
- 1クリックコピペヘルパー: [notes/day03/copy_helper.html](notes/day03/copy_helper.html)
- note 記事原稿: [notes/day03/note_draft.md](notes/day03/note_draft.md)
- ショート動画生成スクリプト（60fps＋音声ナレーション）: [shorts/day03/generate_shorts.py](shorts/day03/generate_shorts.py)

## Day 02: ANGLE BREAKER 99（無限反射×3択スキルビルド）
- ゲーム本体: [games/day02-angle-breaker/index.html](games/day02-angle-breaker/index.html)
- 1クリックコピペヘルパー: [notes/day02/copy_helper.html](notes/day02/copy_helper.html)
- note 記事原稿: [notes/day02/note_draft.md](notes/day02/note_draft.md)
- ショート動画生成スクリプト（60fps＋音声ナレーション）: [shorts/day02/generate_shorts.py](shorts/day02/generate_shorts.py)

## Day 01: JUST SLASH 99（神速0.01秒ジャスト斬り）
- ゲーム本体: [games/day01-just-slash/index.html](games/day01-just-slash/index.html)
- 1クリックコピペヘルパー: [notes/day01/copy_helper.html](notes/day01/copy_helper.html)
- note 記事原稿: [notes/day01/note_draft.md](notes/day01/note_draft.md)
- ショート動画生成スクリプト: [shorts/day01/generate_shorts.py](shorts/day01/generate_shorts.py)
- YouTube Studio 自動下書きアップロード（任意）: [scripts/YOUTUBE_SETUP.md](scripts/YOUTUBE_SETUP.md)