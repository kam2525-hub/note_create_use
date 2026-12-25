---
name: daily-topic-ideation
description: >-
  Proposes 4 non-duplicate daily game ideas for note_create_use using live analytics,
  30-point topic scoring (familiarity, failure visual impact, simplicity), seasonal hooks,
  and the weekly hit-sequel rule. Use when the user asks what game to make today
  (e.g., "今日のゲーム何がいい？", "次のネタ考えて", "おすすめ案出して").
---

# Daily Topic Ideation

`GAME_RULES.md` と `SHORTS_RULES.md` §0 に沿って、重複ゼロの当日ゲーム候補を4案提案する手順です。

## Steps

1. **実測・カタログ・ネタ帳の確認**
   - [shorts/ANALYTICS_LOG.md](../../../shorts/ANALYTICS_LOG.md)（直近7本・エンゲージド率・再生数・いいね数）を確認する。
   - [CATALOG.md](../../../CATALOG.md) と [CATALOG.json](../../../CATALOG.json) を読み、既出ジャンル・コアギミックとの重複を避ける。
   - [shorts/IDEA_BACKLOG.md](../../../shorts/IDEA_BACKLOG.md) の未制作ストックを参照する。
   - 実測ログが古い場合は、`gh workflow run update_analytics.yml`（認証があるローカルPCなら `python3 scripts/update_analytics.py`）で最新化できる旨も必要に応じて確認する。
2. **候補選定＆30点スコアリング**
   - 必ず3項目各10点（計30点満点）で採点し、**21点未満は不採用**とする。
     - 日常物の知名度 `/10`
     - 失敗オチの絵の強さ `/10`
     - 操作の単純さ `/10`
   - 以下をバランスよく織り交ぜる：
     - **季節イベント枠**（当日の日付に合わせた題材）
     - **週1本の当たり続編枠**（過去エンゲージド率45%超：Day 14 プリン／Day 29 駐車／Day 13 焼きそば湯切り）
     - **未開拓の物理ギミック**（注ぐ・絞る・振る・引く・剥がす等）
   - 禁止ジャンル（本格アクション・FPS・スポーツ再現・多ボタン操作）は除外する。
3. **4案を表形式で提示**
   - 冒頭に「直近データから見えたヒント」（1〜3行）を添える。
   - 4案それぞれの「タイトル案」「スコア内訳（知/絵/操）」「親指1本の操作」「失敗オチ（0.00sフック）」「イチオシ理由」を簡潔に示す。
   - ユーザーが番号等で選ぶまで本制作・コミットへ進まない。
