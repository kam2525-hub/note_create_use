# note_create_use — 1日1ゲーム＋ショート動画ラボ

毎日1本、遊べるブラウザゲームを作成し、以下をワンセットで生成するリポジトリです（Day 14以降はゲーム本体＋Shorts動画に集中し、note記事・コピペ画面・サムネ生成は廃止）。

1. **Webゲーム本体**（`games/`）
2. **YouTube Shorts / TikTok / Reels 用 縦型ショート動画（1080×1920 60fps MP4）＆ メタデータ**（`shorts/`）

## 制作ルール・カタログ
- エージェント運用指針: [AGENTS.md](AGENTS.md)（ワークスペース・スキル: `.agents/skills/`）
- ゲーム制作方針（方針B）: [GAME_RULES.md](GAME_RULES.md)
- Shorts制作ルール: [shorts/SHORTS_RULES.md](shorts/SHORTS_RULES.md)
- 重複防止カタログ: [CATALOG.md](CATALOG.md) / [CATALOG.json](CATALOG.json)
- 限界くん固定4表情パック: `shorts/assets/genkaikun.png` / `genkaikun_panic.png` / `genkaikun_shock.png` / `genkaikun_smug.png`
- Day 41〜50 ネタ帳＆外部AIプロンプト集: [shorts/IDEA_BACKLOG.md](shorts/IDEA_BACKLOG.md)

## Day 48: 限界お餅のばし 3D（MOCHI STRETCH 3D｜お正月スペシャル）
- ゲーム本体（Three.js リアルタイム36段弾性お餅メッシュ＆糸引き・親指1本「長押し＝箸で引き上げ／離す＝寸止め回復／左右ドラッグ＝横風＆熱気泡中央キープ」・緑帯黄金超加速＆GOD LIFT・張力100%超過で「ブチィィッ!!」反動大暴発し純白セーター/障子/訪問着/振袖/国宝金屏風/8Kカメラ＆レンズ直撃ベチャァ全損最大¥4,800,000・こたつ焼き餅〜お雑煮〜浅草きな粉〜京都白味噌いくら〜8K生放送10kg大鏡餅の全5舞台＋限界エンドレス＋30秒入門＋粘着伸び/反動ASMR＋結果PNG保存＆Xシェア＆OGP対応）: [games/day48-mochi-stretch-3d/index.html](games/day48-mochi-stretch-3d/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・限界くん固定4表情パック切替＋上端12px赤→黄帯＋[SHORTS_RULES.md](shorts/SHORTS_RULES.md) セクション8「ナレーション途切れゼロ」完全準拠・148 BPM琴×太鼓お正月グルーヴBGM＆リアル粘着伸び/ブチィッ大暴発ASMR・-14 LUFSマスタリング）: [shorts/day48/generate_shorts.py](shorts/day48/generate_shorts.py)
- YouTube メタデータ: [shorts/day48/youtube_metadata.txt](shorts/day48/youtube_metadata.txt)

## Day 47: 限界書き初め一筆 3D（KAKIZOME BRUSH 3D｜元日スペシャル）
- ゲーム本体（Three.js 書き初め筆圧一筆書き＆和紙擦れ/琴ASMR・親指1本「長押し＝運筆＆筆圧UP／左右ドラッグ＝新春の突風＆芯合わせ／離す＝寸止め回復」・神筆完遂＆落款印・筆圧100%超過で墨汁大爆発し純白の障子/道着/振袖/国宝金屏風/8Kカメラ＆レンズ真っ黒全損最大¥3,800,000・自宅和室「一」〜書道教室「福」〜京都料亭「寿」〜初詣神社「龍」〜8K生放送「謹賀新年」の全5舞台＋限界エンドレス＋30秒入門＋結果PNG保存＆Xシェア＆OGP対応）: [games/day47-kakizome-brush-3d/index.html](games/day47-kakizome-brush-3d/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・限界くん固定4表情パック切替＋上端12px赤→黄帯＋[SHORTS_RULES.md](shorts/SHORTS_RULES.md) セクション8「ナレーション途切れゼロ」完全準拠・148 BPM琴×太鼓お正月グルーヴBGM＆リアル和紙擦れ/落款印/墨汁大爆発ASMR・-14 LUFSマスタリング）: [shorts/day47/generate_shorts.py](shorts/day47/generate_shorts.py)
- YouTube メタデータ: [shorts/day47/youtube_metadata.txt](shorts/day47/youtube_metadata.txt)

## Day 46: 限界ラーメン湯切り 3D（RAMEN YUGIRI 3D｜Day 13 湯切り続編）
- ゲーム本体（Three.js ラーメンテボ上下スナップ＆多層メッシュ水切り/Minnaert水滴ASMR・親指1本「長押し＝溜める／左右ドラッグ＝換気ダクト風＆芯合わせ／離す＝チャッ!!」・GOD チャッ!! 残湯0.00mL・94%超過で熱々麺/チャーシュー/味玉が天井フードに張り付き純白スーツ/振袖＆8K放送カメラ＆レンズ全損最大¥1,200,000・町中華〜深夜屋台〜爆盛二郎〜銀座ミシュラン〜8K生放送純金の全5コース＋限界エンドレス＋30秒入門＋結果PNG保存＆Xシェア＆OGP対応）: [games/day46-ramen-yugiri-3d/index.html](games/day46-ramen-yugiri-3d/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・限界くん固定4表情パック切替＋上端12px赤→黄帯＋[SHORTS_RULES.md](shorts/SHORTS_RULES.md) セクション8「ナレーション途切れゼロ」完全準拠・148 BPM太鼓×三味線グルーヴBGM＆リアル湯切りチャッ!!/天井ベチャァASMR・-14 LUFSマスタリング）: [shorts/day46/generate_shorts.py](shorts/day46/generate_shorts.py)
- YouTube メタデータ: [shorts/day46/youtube_metadata.txt](shorts/day46/youtube_metadata.txt)

## Day 45: 限界除夜の鐘（JOYA BELL 3D）
- ゲーム本体（Three.js 大晦日鐘楼＆非整数倍音うなり梵鐘ASMR・親指1本「長押し＝撞木を引く／左右ドラッグ＝突風＆共振芯合わせ／離す＝撞く」・GOD GONG 108.0dB・100%超過で2トンの梵鐘吹っ飛び五重塔/金屏風/8K中継カメラ/蜘蛛の巣レンズヒビ全損最大¥88,000,000・全5コース＋限界108連エンドレス＋30秒入門＋結果PNG保存＆Xシェア＆OGP対応）: [games/day45-joya-bell-3d/index.html](games/day45-joya-bell-3d/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・限界くん固定4表情パック切替＋上端12px赤→黄帯＋[SHORTS_RULES.md](shorts/SHORTS_RULES.md) セクション8「ナレーション途切れゼロ」完全準拠・太鼓×琴BGM＆リアル梵鐘うなり/崩壊ASMR・-14 LUFSマスタリング）: [shorts/day45/generate_shorts.py](shorts/day45/generate_shorts.py)
- YouTube メタデータ: [shorts/day45/youtube_metadata.txt](shorts/day45/youtube_metadata.txt)

## Day 44: 限界ジェンガ抜き（JENGA PULL 3D）
- ゲーム本体（Three.js 54本面取り木製ブロック＆シーム線＋4色木目プロシージャルテクスチャ・親指1本「長押し＝引き抜く／離す＝揺れ鎮静＆寸止めセーブ／左右ドラッグ＝角度キープ」・節引っ掛かり予告＆摩擦スパイク・54本雪崩崩壊＆ワイングラス/ノートPC/九谷焼大壺/シャンパンタワー全損・弁償最大¥4,800,000＆レンズヒビオチ・全5コース＋限界エンドレス＋30秒入門＋リアル木製摩擦/崩壊/ガラス破砕ASMR＋結果PNG保存＆Xシェア＆OGP対応）: [games/day44-jenga-pull-3d/index.html](games/day44-jenga-pull-3d/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・限界くん固定4表情パック切替＋上端12px赤→黄帯＋[SHORTS_RULES.md](shorts/SHORTS_RULES.md) セクション8「ナレーション途切れゼロ」完全準拠・木製マリンバBGM＆雪崩クラッシュASMR・-14 LUFSマスタリング）: [shorts/day44/generate_shorts.py](shorts/day44/generate_shorts.py)
- YouTube メタデータ: [shorts/day44/youtube_metadata.txt](shorts/day44/youtube_metadata.txt)

## Day 43: 限界高飛び込み 3D（NO-SPLASH DIVE 3D｜水しぶき0.00mL×腹打ち津波大惨事）
- Blender 4.5 3Dアセット生成スクリプト（競技用プール・多段タワー・関節分離ダイバー・審判席・8K中継カメラ・4K電光掲示板・VIPシャンパン席 PBR GLB出力）: [scripts/blender/day43_dive_assets.py](scripts/blender/day43_dive_assets.py)
- ゲーム本体（親指1本「長押し＝タック高速回転／離す＝伸身垂直0.00°ロック」・水面直前バレットタイム・Minnaert気泡共振リアル「ぽちゃん♪」ASMR・GOD無飛沫10.0満点・腹打ち巨大津波ドミノ全損最大弁償¥15,000,000＆レンズ水滴ヒビオチ・全5コース10m〜100m＋限界エンドレス＋30秒入門＋結果PNG保存＆Xシェア＆OGP対応）: [games/day43-no-splash-dive-3d/index.html](games/day43-no-splash-dive-3d/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・限界くん固定4表情パック切替＋上端12px赤→黄帯＋[SHORTS_RULES.md](shorts/SHORTS_RULES.md) セクション8「ナレーション途切れゼロ」完全準拠・リアル水音ASMR・-14 LUFSマスタリング）: [shorts/day43/generate_shorts.py](shorts/day43/generate_shorts.py)
- YouTube メタデータ: [shorts/day43/youtube_metadata.txt](shorts/day43/youtube_metadata.txt)

## Day 42: 限界ケチャップ出し（KETCHUP POP 3D）
- ゲーム本体（Three.js 逆さボトル実頂点スクイッシュ変形＆追従ラベル＆内部気泡・親指1本「長押し＝絞る／離す＝空気抜きセーブ／左右ドラッグ＝中央キープ」・動的染みキャンバス・町の洋食屋／銀座ビストロ／ホテル晩餐／チャペル披露宴（純白ドレス）／8K生放送（純白振袖＆カメラ）全5コース＋限界エンドレス＋30秒入門・圧力100%キャップ飛び＆レンズ直撃大暴発・弁償最大¥3,800,000・結果PNG保存＆Xシェア＆OGP対応）: [games/day42-ketchup-pop-3d/index.html](games/day42-ketchup-pop-3d/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・固定マスコット[限界くん4表情パック](shorts/assets/genkaikun.png)切替＋上端12px赤→黄帯・[SHORTS_RULES.md](shorts/SHORTS_RULES.md) セクション8「ナレーション途切れゼロ」完全準拠・-14 LUFSマスタリング）: [shorts/day42/generate_shorts.py](shorts/day42/generate_shorts.py)
- YouTube メタデータ: [shorts/day42/youtube_metadata.txt](shorts/day42/youtube_metadata.txt)

## Day 41: 限界スキージャンプ 3D（SKY JUMP BREAK 3D｜一人称3D・0.00m神踏切×実況ブース大粉砕）
- Blender 4.5 3Dアセット生成スクリプト（ナイタージャンプ台・双溝アイスレール・K-120/HS-145圧雪斜面・照明塔・カービングスキー板・巨大雪だるま・ガラス張り実況ブース・4K電光掲示板 PBR GLB出力）: [scripts/blender/day41_skijump_assets.py](scripts/blender/day41_skijump_assets.py)
- ゲーム本体（親指1本タップ＆ドラッグで0.00m GOD TAKEOFF・空中V字バランス＆黄金リング加速・GOD TELEMARK着地・踏切ミス巨大雪だるま化＆実況ブース/電光掲示板ドミノ全損弁償¥8,500,000＆レンズ割れオチ・結果PNG保存＆Xシェア＆OGP対応）: [games/day41-ski-jump-3d/index.html](games/day41-ski-jump-3d/index.html)
- Shorts 生成スクリプト（60fps・14.6s・Blender 4.5 RTX冒頭0.00s雪だるま実況ブース粉砕フック＋共通固定マスコット[限界くん](shorts/assets/genkaikun.png) 120px＋上端12px赤→黄帯＋[SHORTS_RULES.md](shorts/SHORTS_RULES.md) セクション8「ナレーション途切れゼロ」完全準拠・-14 LUFSマスタリング）: [shorts/day41/generate_shorts.py](shorts/day41/generate_shorts.py) / [shorts/day41/blender_hook_render.py](shorts/day41/blender_hook_render.py)
- YouTube メタデータ: [shorts/day41/youtube_metadata.txt](shorts/day41/youtube_metadata.txt)

## Day 40: 限界シャンパン注ぎ（CHAMPAGNE POUR 3D｜CHRISTMAS SPECIAL）
- ゲーム本体（Three.js 内側曲線フィット14段階Lathe液面＆表面張力ドーム・親指1本「長押し＝注ぐ／離す＝泡を落ち着かせる／左右ドラッグ＝傾き中央キープ」・炭酸スパイク物理・自宅クリスマス／銀座ビストロ／東京夜景VIP／京都ロゼ晩餐／モナコ純金王宮5段55脚タワーの全5コース＋限界エンドレス＋30秒入門・全段ドミノ崩壊＆ガラス粉砕＆泡レンズ直撃・弁償最大¥10,000,000・結果PNG保存＆Xシェア＆OGP対応）: [games/day40-champagne-pour-3d/index.html](games/day40-champagne-pour-3d/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・共通固定マスコット[限界くん](shorts/assets/genkaikun.png) 120px＋上端12px赤→黄帯・[SHORTS_RULES.md](shorts/SHORTS_RULES.md) セクション8「ナレーション途切れゼロ」完全準拠・-14 LUFSマスタリング）: [shorts/day40/generate_shorts.py](shorts/day40/generate_shorts.py)
- YouTube メタデータ: [shorts/day40/youtube_metadata.txt](shorts/day40/youtube_metadata.txt)

## Day 39: 限界ケーキ切り（CAKE CUT 3D｜CHRISTMAS EVE SPECIAL）
- ゲーム本体（Three.js リアルタイム3D二分割ホールケーキ＆層状苺断面・親指1本「①左右ドラッグで50.00%位置合わせ＆ロック → ②長押し＝押し切る／離す＝力抜き」・圧力弾力変形＆硬質チョコ急抜けスパイク・自宅イブ／銀座VIP／氷結苺／京都晩餐／8K生放送純金箔3段特大の全5コース＋限界エンドレス＋30秒入門・クリーム＆苺ソース飛沫レンズ直撃＆高級皿3D破片18枚大粉砕・弁償最大¥3,800,000・結果PNG保存＆Xシェア＆OGP対応）: [games/day39-cake-cut-3d/index.html](games/day39-cake-cut-3d/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・共通固定マスコット[限界くん](shorts/assets/genkaikun.png) 120px＋上端12px赤→黄帯・[SHORTS_RULES.md](shorts/SHORTS_RULES.md) セクション8「ナレーション途切れゼロ」完全準拠・-14 LUFSマスタリング）: [shorts/day39/generate_shorts.py](shorts/day39/generate_shorts.py)
- YouTube メタデータ: [shorts/day39/youtube_metadata.txt](shorts/day39/youtube_metadata.txt)

## Day 38: 限界ドア開け（DOOR PUNCH 3D｜Day 29 続編）
- ゲーム本体（Three.js 3Dドアパンチ0.00mm回避物理・親指1本「長押し＝押し開ける／離す＝手ブレーキ」・段階ストッパーノッチ「ガコンッ！」＋突風＋急坂傾斜・スーパー屋上／銀座VIP地下／横浜強風岸壁／京都急坂石畳／モナコ超VIP3台玉突き全5コース＋限界エンドレス＋30秒教習・リアルタイムmmレーザー計測・サイドミラー吹き飛び＆レンズヒビ＆激怒オーナー・弁償最大¥150,000,000・結果PNG保存＆Xシェア＆OGP対応）: [games/day38-door-punch-3d/index.html](games/day38-door-punch-3d/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・共通固定マスコット[限界くん](shorts/assets/genkaikun.png) 120px＋上端12px赤→黄帯・[SHORTS_RULES.md](shorts/SHORTS_RULES.md) セクション8「ナレーション途切れゼロ」完全準拠・-14 LUFSマスタリング）: [shorts/day38/generate_shorts.py](shorts/day38/generate_shorts.py)
- YouTube メタデータ: [shorts/day38/youtube_metadata.txt](shorts/day38/youtube_metadata.txt)

## Day 37: 限界たまご割り（EGG CRACK 3D）
- ゲーム本体（Three.js カスタムヒンジ開閉3D卵殻・丸みのある両手・青海波茶碗TKG／中華鍋／コック服／そば猪口／有田焼＆純白着物＆8Kカメラ全5コース＋限界エンドレス＋30秒入門・①長押し／下スワイプ「コンッ！」＆②左右ドラッグ「パカッ！」・握り潰し大爆散＆弁償最大¥3,200,000・結果PNG保存＆Xシェア＆OGP対応）: [games/day37-egg-crack-3d/index.html](games/day37-egg-crack-3d/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・共通固定マスコット[限界くん](shorts/assets/genkaikun.png) 120px＋上端12px赤→黄帯・[SHORTS_RULES.md](shorts/SHORTS_RULES.md) セクション8「ナレーション途切れゼロ」完全準拠・-14 LUFSマスタリング）: [shorts/day37/generate_shorts.py](shorts/day37/generate_shorts.py)
- YouTube メタデータ: [shorts/day37/youtube_metadata.txt](shorts/day37/youtube_metadata.txt)

## Day 36: 限界ポテチ袋あけ（POTECHI POP 3D）
- ゲーム本体（Three.js 28×36カスタム変形3Dピロー袋＆ギザギザ銀ヒートシール・1024×1024高精細5フレーバーパッケージ・120枚InstancedMesh鞍型ポテチ＆200粒粉塵・頑固シール急抜けスパイク物理・緑帯58〜84%✨GOD PEEL・100%超過バァァンッ大爆発＆弁償最大¥3,800,000・結果PNG保存＆Xシェア＆OGP対応）: [games/day36-potechi-pop/index.html](games/day36-potechi-pop/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・共通固定マスコット[限界くん](shorts/assets/genkaikun.png) 120px＋上端12px赤→黄帯・冒頭0.00s爆発フック＋中盤二択＋100日カウントダウン＆ループ構成・-14 LUFSマスタリング）: [shorts/day36/generate_shorts.py](shorts/day36/generate_shorts.py)
- YouTube メタデータ: [shorts/day36/youtube_metadata.txt](shorts/day36/youtube_metadata.txt)

## Day 35: 限界スウィッシュ 3D（SWISH BREAK 3D｜一人称3D・0.00mm神スウィッシュ＆10連バスケゴール貫通）
- Blender 4.5 3Dアセット生成スクリプト（シボ革＆8パネル溝スカルプト球・強化ガラスバックボード＆3Dシューター枠・オレンジ＆黄金リム・ハードウッドアリーナ・頭上4Kビジョン・巨大赤BLOCKハンド・8K放送カメラ＆VIPシャンパン席 PBR GLB出力）: [scripts/blender/day35_basketball_assets.py](scripts/blender/day35_basketball_assets.py)
- ゲーム本体（親指1本スワイプ魔球スピン＆スマホ実機振り・立体編み目ナイロン布ネット揺れ物理・多層ネットASMR「シュパァァッ!!」・0.00mm GOD SWISHヒットストップ・縦10連ゴール一気貫通・バックボード強化ガラス大粉砕弁償148万＆頭上4Kビジョン撃墜280万＆レンズ粉砕オチ・結果PNG保存＆Xシェア＆OGP対応）: [games/day35-swish-break-3d/index.html](games/day35-swish-break-3d/index.html)
- Shorts 生成スクリプト（60fps・14.6s・Blender 4.5 RTX冒頭0.00sガラス大粉砕フック＋共通固定マスコット[限界くん](shorts/assets/genkaikun.png) 120px＋上端12px赤→黄帯＋中盤二択＋100日カウントダウン＆-14 LUFSマスタリング）: [shorts/day35/generate_shorts.py](shorts/day35/generate_shorts.py) / [shorts/day35/blender_hook_render.py](shorts/day35/blender_hook_render.py)
- YouTube メタデータ: [shorts/day35/youtube_metadata.txt](shorts/day35/youtube_metadata.txt)

## Day 34: STRIKE BREAK 3D（一人称3D・バナナ魔球＆100本ピン爆砕ボウリング）
- Blender 4.5 3Dアセット生成スクリプト（鏡面メイプルレーン・ネオンアーチ・頭上4Kテレビ・3穴マーブル球・USBC/クリスタルピン・赤い障害物バンパー・VIPシャンパンタワー PBR GLB出力）: [scripts/blender/day34_bowling_assets.py](scripts/blender/day34_bowling_assets.py)
- ゲーム本体（親指スワイプ魔球カーブ＆スマホ実機ブン振り・60fps HOOK-SCOPE・オイル/ドライ3段階物理・0.00mm GOD POCKETヒットストップ・100本ピンFEVERメテオ大爆砕・4Kテレビ粉砕弁償58万＆レンズ粉砕オチ・LV.1〜6+＆100本ピンモード＆3段入門）: [games/day34-strike-break-3d/index.html](games/day34-strike-break-3d/index.html)
- Shorts 生成スクリプト（60fps・14.6s・Blender 4.5 RTX冒頭フック＋共通固定マスコット[限界くん](shorts/assets/genkaikun.png) 120px＋上端12px赤→黄帯＋中盤二択＋100日カウントダウン＆-14 LUFSマスタリング）: [shorts/day34/generate_shorts.py](shorts/day34/generate_shorts.py) / [shorts/day34/blender_hook_render.py](shorts/day34/blender_hook_render.py)
- YouTube メタデータ: [shorts/day34/youtube_metadata.txt](shorts/day34/youtube_metadata.txt)

## Day 33: 限界ロウソク吹き消し（CANDLE BLOWOUT 3D）
- ゲーム本体（Three.js 3Dクリスマスケーキ一息吹き消し物理・InstancedMesh 100本ロウソク＆砂糖サンタ＆苺シード造形・62〜88% GOD BREATH・100%超過でサンタごとレンズ直撃ベチャァ＆時間切れ大炎上オチ・10〜100本5大クリスマス＋限界エンドレス＋3ステップ入門＋結果画像保存＆Xシェア＆OGP対応）: [games/day33-candle-blowout/index.html](games/day33-candle-blowout/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・共通固定マスコット[限界くん](shorts/assets/genkaikun.png) 120px＋上端12px赤→黄帯・冒頭0.00s爆散フック＋中盤二択＋100日カウントダウン＆ループ構成・-14 LUFSマスタリング）: [shorts/day33/generate_shorts.py](shorts/day33/generate_shorts.py)
- YouTube メタデータ: [shorts/day33/youtube_metadata.txt](shorts/day33/youtube_metadata.txt)

## Day 32: 限界プリンタワー（PUDDING TOWER 3D）
- ゲーム本体（Three.js 3D多段プリン積み上げ物理・Day 14続編・12溝リブ＆艶カラメルドリップ造形・1.10mm以内✨GOD FIT揺れ鎮静・カラメル滑り＆累積重心崩壊カメラ直撃ベチャァオチ・限界タワー＋5大喫茶コース＋3ステップ入門＋結果画像保存＆Xシェア＆OGP対応）: [games/day32-pudding-tower/index.html](games/day32-pudding-tower/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・冒頭0.00s崩壊フック＋中盤二択＋100日カウントダウン＆ループ構成・-14 LUFSマスタリング）: [shorts/day32/generate_shorts.py](shorts/day32/generate_shorts.py)
- YouTube メタデータ: [shorts/day32/youtube_metadata.txt](shorts/day32/youtube_metadata.txt)

## Day 31: 限界カレーうどん（NO-SPLASH SLURP 3D）
- ゲーム本体（Three.js 3D Verlet麺ロープ物理・長押しすすり＆離して鎮静＆左右ドラッグ箸相殺で純白衣装を0滴防衛・ムチ暴発＆ポチャン落下で白シャツ染み＋カメラレンズ直撃弁償最大¥1,200,000オチ・醤油ラーメン〜イカスミ×純白ウェディングドレス全5コース＋無限おかわり＋3ステップ入門＋Web AudioすすりASMR）: [games/day31-curry-udon/index.html](games/day31-curry-udon/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・-14 LUFSマスタリング）: [shorts/day31/generate_shorts.py](shorts/day31/generate_shorts.py)
- YouTube メタデータ: [shorts/day31/youtube_metadata.txt](shorts/day31/youtube_metadata.txt)

## Day 30: 限界出前（GENKAI DEMAE 3D）
- ゲーム本体（WebGL 3D多段剛体物理・ジャンプ完全廃止の左右ステア＆加減速でS字カーブと遠心力を操り10〜16段独立剛体ラーメンタワーを配達・ズレ限界を超えた上段から1段ずつ落下バウンド＆残段続行・コーン＆段ボール3D衝突物理・全5ステージ＋無限16段チャレンジ＋12段ゆる散歩）: [games/day30-demae/index.html](games/day30-demae/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・-14 LUFSマスタリング）: [shorts/day30/generate_shorts.py](shorts/day30/generate_shorts.py)
- YouTube メタデータ: [shorts/day30/youtube_metadata.txt](shorts/day30/youtube_metadata.txt)

## Day 29: 限界すき間駐車（GAP PARK 3D）
- ゲーム本体（Three.js 3D極限バック駐車物理・親指1本押しっぱなし＆左右操舵＆離して急ブレーキ・2D OBB最近接レーザーで0.01mm神ピタ止め＆オーナー土下座称賛・岸壁東京湾ダイブ＆高級車玉突き全損＆シャンパン/九谷焼/メガヨット大惨事オチ・全5ステージ＋隙間鬼狭化エンドレス＋3ステップ教習）: [games/day29-gap-parking/index.html](games/day29-gap-parking/index.html)
- Shorts 生成スクリプト（60fps・14.4s・1080×1920・-14 LUFSマスタリング）: [shorts/day29/generate_shorts.py](shorts/day29/generate_shorts.py)
- YouTube メタデータ: [shorts/day29/youtube_metadata.txt](shorts/day29/youtube_metadata.txt)

## Day 28: 限界餅つき（HYPER MOCHI RUSH 3D）
- ゲーム本体（Three.js 3D超高速リズム物理・指1本タップで返し手が引いた0.00s隙に杵を叩き込む・BPM無限加速＆5コンボHYPER FEVER・ダブル返しフェイント＆水入れ・臼粉砕カメラ餅直撃¥480,000＆餅爆弾九谷焼大壺粉砕¥2,800,000オチ・全5ステージ＋BPM260超HYPER RUSH＋3ステップ実践入門）: [games/day28-hyper-mochi/index.html](games/day28-hyper-mochi/index.html)
- Shorts 生成スクリプト（60fps・14.4s・Google Flow Music「Hyper Rush」自動ハイライト解析＆-14 LUFSマスタリング）: [shorts/day28/generate_shorts.py](shorts/day28/generate_shorts.py)
- YouTube メタデータ: [shorts/day28/youtube_metadata.txt](shorts/day28/youtube_metadata.txt)

## Day 27: スライディング土下座（DOGEZA SLIDE 3D）
- ゲーム本体（Three.js 3D極限摩擦アクション・親指1本で下に引っ張り5〜100%発射＆左右避け＆長押し額ブレーキで0.00m神ピタ止め・摩擦HEAT100%炎上＆九谷焼大壺・5段シャンパン・3段ケーキ粉砕弁償オチ・全5ステージ制覇＋限界エンドレス廊下＋3ステップ実践入門）: [games/day27-dogeza-slide/index.html](games/day27-dogeza-slide/index.html)
- Shorts 生成スクリプト（60fps・14.4s）: [shorts/day27/generate_shorts.py](shorts/day27/generate_shorts.py)
- YouTube メタデータ: [shorts/day27/youtube_metadata.txt](shorts/day27/youtube_metadata.txt)

## Day 26: 限界水切り（水面100回バウンド・神の石投げ）
- ゲーム本体（WebGL 3D水切り物理・親指1本で18.0°発射＆着水タップ⚡GOD SKIP＆左右カーブ＆上フリックハイジャンプ・平石〜銀色冷蔵庫全5種＆全5ステージ＋エンドレス100回・ハスの葉＆黄金コイFEVER・リアル川のせせらぎ＆バブル着水音＋3ステップ実践入門）: [games/day26-mizukiri/index.html](games/day26-mizukiri/index.html)
- Shorts 生成スクリプト（60fps・14.4s）: [shorts/day26/generate_shorts.py](shorts/day26/generate_shorts.py)
- YouTube メタデータ: [shorts/day26/youtube_metadata.txt](shorts/day26/youtube_metadata.txt)

## Day 25: 限界早弁（授業中の限界早弁 / HAYABEN）
- ゲーム本体（アニメセル画風教室ステルスアクション・親指1本長押し爆食い＆教科書早隠し＋上スワイプ✏️消しゴム陽動・全5限＋エンドレス＋3ステップ入門）: [games/day25-hayaben/index.html](games/day25-hayaben/index.html)
- Shorts 生成スクリプト（60fps・14.4s）: [shorts/day25/generate_shorts.py](shorts/day25/generate_shorts.py)
- YouTube メタデータ: [shorts/day25/youtube_metadata.txt](shorts/day25/youtube_metadata.txt)

## Day 24: CROSSING GOD（信号ゼロ交差点・極限ニアミス神さばき）
- ゲーム本体（2.5D東京ミニチュアジオラマ・指1本タップ急ブレーキ＆前スワイプニトロ加速・8車種＆止められない救急車・0.0Xm神ニアミスFEVER・スイカ24個爆発玉突きオチ・全5都市ラッシュ＋LV加速＆同時クロス波エンドレス＋30秒入門）: [games/day24-crossing-god/index.html](games/day24-crossing-god/index.html)
- Shorts 生成スクリプト（60fps・14.4s）: [shorts/day24/generate_shorts.py](shorts/day24/generate_shorts.py)
- YouTube メタデータ: [shorts/day24/youtube_metadata.txt](shorts/day24/youtube_metadata.txt)

## Day 23: RUSH PACKER 3D（満員電車・伝説の押し屋）
- ゲーム本体（3D満員電車ソフトボディ物理・8種乗客＆大荷物・指1本スワイプ＆長押しスーパープッシュ・乗車中いつでも定刻発車・圧力100%ポップコーン大噴射オチ・乗客/VIP手動召喚付き限界300%チャレンジ＆朝ラッシュ制覇モード）: [games/day23-rush-packer-3d/index.html](games/day23-rush-packer-3d/index.html)
- Shorts 生成スクリプト（60fps・14.4s）: [shorts/day23/generate_shorts.py](shorts/day23/generate_shorts.py)
- YouTube メタデータ: [shorts/day23/youtube_metadata.txt](shorts/day23/youtube_metadata.txt)

## Day 22: FILM MASTER 3D（極限・スマホ保護フィルム 気泡ゼロ一発貼り）
- ゲーム本体（ホコリ回避＆0.00mmドロップ・リアルタイム粘着ウェーブ＆気泡押し出しASMR・ストレス100%画面粉砕＆弁償¥1,200,000オチ・折りたたみFOLD＆純金VIP昇格）: [games/day22-film-master-3d/index.html](games/day22-film-master-3d/index.html)
- Shorts 生成スクリプト（60fps・14.4s）: [shorts/day22/generate_shorts.py](shorts/day22/generate_shorts.py)
- YouTube メタデータ: [shorts/day22/youtube_metadata.txt](shorts/day22/youtube_metadata.txt)

## Day 21: HOMERUN DERBY 3D（一人称3D・165km/h魔球ぶっ飛ばしホームランダービー）
- Blender 4.5 3Dアセット生成スクリプト（ナイター球場・電光掲示板・巨大看板・投球フォーム付き投手・プロバット＆縫い目入りボール PBR GLB出力）: [scripts/blender/day21_homerun_assets.py](scripts/blender/day21_homerun_assets.py)
- ゲーム本体（スマホ実機ブン振りジャイロ連動＆1:1高速スワイプ振り・60fps G-Scope・6種魔球・0.18秒GOD BARRELヒットストップ＆確信バットフリップ＆電光掲示板爆破・場外ファウル弁償48万＆危険球レンズ粉砕オチ）: [games/day21-homerun-derby-3d/index.html](games/day21-homerun-derby-3d/index.html)
- Shorts 生成スクリプト（60fps・14.4s・Blender 4.5 3Dシネマティック冒頭フック対応）: [shorts/day21/generate_shorts.py](shorts/day21/generate_shorts.py) / [shorts/day21/blender_hook_render.py](shorts/day21/blender_hook_render.py)
- YouTube メタデータ: [shorts/day21/youtube_metadata.txt](shorts/day21/youtube_metadata.txt)

## Day 20: SWIRL MASTER 3D（極限・ソフトクリーム限界巻き）
- Blender 4.5 3Dアセット生成スクリプト（ワッフルコーン・星口金ディスペンサー・カフェカウンター・豪華トッピング5種 PBR GLB出力）: [scripts/blender/day20_build_assets.py](scripts/blender/day20_build_assets.py)
- ゲーム本体（8溝星口金リアルタイム押し出し・0.00mm GOD SWIRL＆PERFECT PEAK・重心崩壊カメラ直撃ベチャァ＆弁償オチ・LV.1〜LV.6+オーダー昇格＆限界メガタワー測定）: [games/day20-soft-swirl-3d/index.html](games/day20-soft-swirl-3d/index.html)
- Shorts 生成スクリプト（60fps・14.6s・Blender 4.5 3Dシネマティック冒頭フック対応）: [shorts/day20/generate_shorts.py](shorts/day20/generate_shorts.py) / [shorts/day20/blender_hook_render.py](shorts/day20/blender_hook_render.py)
- YouTube メタデータ: [shorts/day20/youtube_metadata.txt](shorts/day20/youtube_metadata.txt)

## Day 19: CLOTH SNAP 3D（リアル引き抜き測定・極限テーブルクロス引き）
- ゲーム本体（動く-8°角度ロック・適正Gスパイク測定・60fps摩擦波形スコープ・熱々ラーメン〜1000万円の壺0.00mm GOD SNAP＆顔面直撃弁償オチ・24品限界測定モード）: [games/day19-cloth-snap-3d/index.html](games/day19-cloth-snap-3d/index.html)
- Shorts 生成スクリプト（60fps・14.4s）: [shorts/day19/generate_shorts.py](shorts/day19/generate_shorts.py)
- YouTube メタデータ: [shorts/day19/youtube_metadata.txt](shorts/day19/youtube_metadata.txt)

## Day 18: IMPACT MASTER 3D（リアル振り下ろし＆衝撃測定 瓦割り）
- ゲーム本体（自動ゲージ廃止・スマホ実測振り下ろしG＆ジャイロ傾き＆60fps波形モニター・全6種タワー×お宝0.00mm寸止め＆貫通弁償オチ）: [games/day18-impact-3d/index.html](games/day18-impact-3d/index.html)
- Shorts 生成スクリプト（60fps・14.2s）: [shorts/day18/generate_shorts.py](shorts/day18/generate_shorts.py)
- YouTube メタデータ: [shorts/day18/youtube_metadata.txt](shorts/day18/youtube_metadata.txt)

## Day 17: CAN CRASH 3D（物理崩壊パズル）
- ゲーム本体（印＆名称なしの純粋思考パズル・36種立体オブジェクト×全36ステージ昇格・シーソー重心＆反射壁＆スロープ＆¥98,000 NGワイン弁償オチ）: [games/day17-can-crash-3d/index.html](games/day17-can-crash-3d/index.html)
- Shorts 生成スクリプト（60fps・14.0s）: [shorts/day17/generate_shorts.py](shorts/day17/generate_shorts.py)
- YouTube メタデータ: [shorts/day17/youtube_metadata.txt](shorts/day17/youtube_metadata.txt)

## Day 16: FLIP MASTER 3D（極限・フライパン限界返し）
- ゲーム本体（エンドレス自動昇格・3ステップ実践チュートリアル・5大ドーパミン要素搭載）: [games/day16-flip-3d/index.html](games/day16-flip-3d/index.html)
- Shorts 生成スクリプト（60fps・13.5s）: [shorts/day16/generate_shorts.py](shorts/day16/generate_shorts.py)
- YouTube メタデータ: [shorts/day16/youtube_metadata.txt](shorts/day16/youtube_metadata.txt)

## Day 15: FIZZ MASTER 3D（極限・振った炭酸ペットボトル限界開栓）
- ゲーム本体（エンドレス自動昇格・3ステップ実践チュートリアル・5大ドーパミン要素搭載）: [games/day15-fizz-3d/index.html](games/day15-fizz-3d/index.html)
- Shorts 生成スクリプト（60fps・12.0s）: [shorts/day15/generate_shorts.py](shorts/day15/generate_shorts.py)
- YouTube メタデータ: [shorts/day15/youtube_metadata.txt](shorts/day15/youtube_metadata.txt)

## Day 14: PUTCHIN MASTER 3D（極限・一人称3D プリンのプッチン着地）
- ゲーム本体: [games/day14-pudding-3d/index.html](games/day14-pudding-3d/index.html)
- Shorts 生成スクリプト（60fps・14.5s）: [shorts/day14/generate_shorts.py](shorts/day14/generate_shorts.py)
- YouTube メタデータ: [shorts/day14/youtube_metadata.txt](shorts/day14/youtube_metadata.txt)

## Day 13: YUGIRI MASTER 3D（極限・一人称3Dカップ焼きそば湯切り）
- ゲーム本体: [games/day13-yugiri-3d/index.html](games/day13-yugiri-3d/index.html)
- スプレッドシート全国ランキングGAS: [games/day13-yugiri-3d/gas_ranking.gs](games/day13-yugiri-3d/gas_ranking.gs) / [設定手順](games/day13-yugiri-3d/RANKING_SETUP.md)
- YouTube メタデータ: [shorts/day13/youtube_metadata.txt](shorts/day13/youtube_metadata.txt)
- サムネ／Shorts スクリプト: [shorts/day13/generate_shorts.py](shorts/day13/generate_shorts.py)

## Day 12: WARIBASHI MASTER 3D（極限・一人称3D割り箸割り）
- ゲーム本体: [games/day12-waribashi-3d/index.html](games/day12-waribashi-3d/index.html)
- スプレッドシート全国ランキングGAS: [games/day12-waribashi-3d/gas_ranking.gs](games/day12-waribashi-3d/gas_ranking.gs) / [設定手順](games/day12-waribashi-3d/RANKING_SETUP.md)
- YouTube メタデータ: [shorts/day12/youtube_metadata.txt](shorts/day12/youtube_metadata.txt)
- サムネ／Shorts スクリプト: [shorts/day12/generate_shorts.py](shorts/day12/generate_shorts.py)

## Day 11: SKY SMASH 3D（一人称3Dバドミントン・スマッシュ×ヘアピン×ハイクリア）
- ゲーム本体: [games/day11-sky-smash-3d/index.html](games/day11-sky-smash-3d/index.html)
- YouTube メタデータ: [shorts/day11/youtube_metadata.txt](shorts/day11/youtube_metadata.txt)

## Day 10: おなら立ち幅跳び 999（ONARA LONG JUMP 999）
- ゲーム本体: [games/day10-onara-long-jump/index.html](games/day10-onara-long-jump/index.html)
- YouTube メタデータ: [shorts/day10/youtube_metadata.txt](shorts/day10/youtube_metadata.txt)
- ショート動画生成スクリプト（1080×1920・`DAY 10` サムネ＆チャンネル登録＆リクエストCTA込み）: [shorts/day10/generate_shorts.py](shorts/day10/generate_shorts.py)

## Day 09: OVERCLOCK GUNNER 3D（全20種ランダム武器切替×本格一人称3Dシューティング）
- ゲーム本体: [games/day09-overclock-gunner-3d/index.html](games/day09-overclock-gunner-3d/index.html)
- YouTube メタデータ: [shorts/day09/youtube_metadata.txt](shorts/day09/youtube_metadata.txt)
- ショート動画生成スクリプト（1080×1920・全20種武器ルーレット＆チャンネル登録＆リクエストCTA込み）: [shorts/day09/generate_shorts.py](shorts/day09/generate_shorts.py)

## Day 08: ACE SPIKE 3D（一人称3Dバレーボール・トス×スパイク×レシーブ）
- ゲーム本体: [games/day08-ace-spike-3d/index.html](games/day08-ace-spike-3d/index.html)
- ショート動画生成スクリプト（1080×1920・チャンネル登録＆リクエストCTA込み）: [shorts/day08/generate_shorts.py](shorts/day08/generate_shorts.py)

## Day 07: PHANTOM RUSH 3D（一人称パルクール斬撃×異界ボス決戦）
- ゲーム本体: [games/day07-phantom-rush-3d/index.html](games/day07-phantom-rush-3d/index.html)
- ショート動画生成スクリプト（1080×1920・チャンネル登録＆リクエストCTA込み）: [shorts/day07/generate_shorts.py](shorts/day07/generate_shorts.py)
- ショート動画 毎回必須CTAルール: [shorts/SHORTS_RULES.md](shorts/SHORTS_RULES.md)

## Day 06: COUNTER KO 3D（Three.js 一人称ネオン3Dボクシング・全4難度×5試合）
- ゲーム本体: [games/day06-counter-ko-3d/index.html](games/day06-counter-ko-3d/index.html)
- ショート動画生成スクリプト（1080×1920 60fps・新テイスト Fight-Night バズ編集）: [shorts/day06/generate_shorts.py](shorts/day06/generate_shorts.py)

## Day 05: CROWD ×999（あの広告の増殖ゲートをガチ神ゲー化）
- ゲーム本体: [games/day05-crowd-999/index.html](games/day05-crowd-999/index.html)
- ショート動画生成スクリプト（1080×1920 フルスクリーン60fps）: [shorts/day05/generate_shorts.py](shorts/day05/generate_shorts.py)

## Day 04: ELEVEN DRIBBLE（一人称3D・11人抜きドリブルサッカー）
- ゲーム本体: [games/day04-eleven-dribble/index.html](games/day04-eleven-dribble/index.html)
- ショート動画生成スクリプト（1080×1920 フルスクリーン60fps＋音声ナレーション）: [shorts/day04/generate_shorts.py](shorts/day04/generate_shorts.py)

## Day 03: BLINK SLASH 99（時間停止ワープ斬り×刀スタイル解放）
- ゲーム本体: [games/day03-blink-slash/index.html](games/day03-blink-slash/index.html)
- ショート動画生成スクリプト（60fps＋音声ナレーション）: [shorts/day03/generate_shorts.py](shorts/day03/generate_shorts.py)

## Day 02: ANGLE BREAKER 99（無限反射×3択スキルビルド）
- ゲーム本体: [games/day02-angle-breaker/index.html](games/day02-angle-breaker/index.html)
- ショート動画生成スクリプト（60fps＋音声ナレーション）: [shorts/day02/generate_shorts.py](shorts/day02/generate_shorts.py)

## Day 01: JUST SLASH 99（神速0.01秒ジャスト斬り）
- ゲーム本体: [games/day01-just-slash/index.html](games/day01-just-slash/index.html)
- ショート動画生成スクリプト: [shorts/day01/generate_shorts.py](shorts/day01/generate_shorts.py)
- YouTube Studio 自動下書きアップロード（任意）: [scripts/YOUTUBE_SETUP.md](scripts/YOUTUBE_SETUP.md)
