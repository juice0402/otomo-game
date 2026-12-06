# 同じ作り方で足す（キャラ・服・表情・季節・天気・場面）

12/3 しょーくん「この方法を再現できるように仕組みを確立してほしい」「そうしたらシーン別や人別も作品としてズレないから」。
12/2〜12/3 に しおりで決まった作り方（描きなおし → 光と動きはコード）を、だれがいつやっても同じになる手順にしたもの。くわしい技は `docs/art-pipeline.md`、固定文は `docs/art-direction.md`。

## 作り方のしん（変えない）
- **絵（Codex）は「形と色」だけ**：人は正面のやわらかい一様な光・はみ出した細い毛なし・緑の背景。**光（窓の光・夕方・夜）と動き（呼吸・瞬き・首・髪）は Claude がコードで足す**
- **前の承認済みの絵を元にした編集で頼む**（新しく描くと「変わりすぎ」になった＝12/2 の設定画3案）
- **数でそろえる**：作品の基準 `art/standard.json`（全キャラ・全場面）とキャラの基準 `chars/<キャラ>/look.json`。届いた絵は `check_look.py` で、しょーくんに見せる前に点検
- **承認の順番**（仕様書 §13）：完成画面 → 人だけ → （look.json を作る）→ 服・表情。基準の前に差分をたくさん作らない（`make_order.py` が止める）

## いつもの流れ（どの絵も）
1. **依頼のメモ**を書く：`art/orders/<名前>.json`（見本 `ch01-read-base2.json`＝人だけ・`ch01-read-winter2.json`＝服）。書くのは「何を変えるか」だけ：`name`・`kind`・`char`・`title`・`from`（元の絵）・`refs`・`change`（日本語ひとこと）・`english`（`Edit this image.` から始めて、変える所だけ）・足したい `check`・`avoid`・`memo`
2. **依頼書を作る**：`python3 tools/art/make_order.py art/orders/<名前>.json --to <art-irai>`（固定文・作品の見た目の決まり・発注票・点検・Avoid が自動で入る。元の絵も sources/otomo/ に写る）→ art-irai の PR（自動でマージ）→ issue #3 に `@codex`（パスを書く。`claude/game-art-rule.md` の流れ）
3. **届いたら点検**（依頼書の「届いたら」の行のとおり）：
   - 人・服：`python3 tools/check/check_look.py person <名前> --char <キャラ>`（服は `--from <元の絵>`）
   - 完成画面・部屋・窓：`python3 tools/check/check_look.py scene <名前> --from <元の絵>`
   - 表情：`python3 tools/art/measure.py face <名前>`（顔ぜんたいが少し描きなおされるので、目と口だけ使う＝art-pipeline の「表情の差分」）
   - ❌＝頼みなおし（`name` を `-2` にして english を直す）・⚠️＝並べた画像を目で見る・✅＝次へ
4. **組みこむ**：PNG を `art/source/` → `chars/<キャラ>/art.json`・`scene.json` → `python3 tools/art/make_layers.py` →（人を変えたら）`python3 tools/art/make_person_flex.py` → `node tools/build.mjs`
5. **ゲームで点検**：`python3 tools/check/check_art.py all --ref main`（faces 0・compare で変えていない所 0・light）。昼・夜 × いる・いない
6. **しょーくんに見せる**：check_look の並べた画像＋ゲームの画面（試作のページ）。大事な絵はしょーくんの OK で決まる
7. **残す**：素材台帳 `docs/asset-manifest.json` に1行・依頼書の「Claude の確認」・人だけの絵の OK のあとは `check_look.py save`（キャラの基準）

## 種類ごと
| kind | 何 | 元の絵 | 点検 | OK |
| --- | --- | --- | --- | --- |
| `kv` | 完成画面（新しいキャラ・新しい場面） | 承認済みの完成画面（部屋・カメラの正本） | scene（カメラ）＋目 | しょーくん |
| `person` | 人だけ（基準ポーズ） | 承認された完成画面 | person（机の線・頭・光・毛） | しょーくん → `save` |
| `outfit` | 服 | そのキャラの人だけの絵 | person `--from`（首から上が動いていない） | しょーくん |
| `expression` | 表情・瞬き | そのキャラの人だけの絵 | measure.py face → check_art faces 0 | 大事な表情はしょーくん |
| `bg` | 部屋・窓の外（季節・天気・時刻） | 承認済みの部屋・窓の絵 | scene（カメラ・色の強さ） | しょーくん |
種類ごとの決まった文は `art/order-kinds.json`（変えるときは、しょーくんの OK のあと。前の依頼書とくらべる）。

## 新しいキャラ（こはる・あおい）
1. `python3 tools/art/new_char.py ch02 --name こはる` → `chars/ch02/`（art.json・scene.json を ch01 から写す。測りなおす所は art.json の `todo`）と最初の依頼のメモ `art/orders/ch02-spring-kv.json`
2. 承認済みの設定画のそのキャラの列を `art/references/ch02_ref.png` に（しおりの `ch01_ref.png` と同じ切り方）
3. **完成画面**：依頼のメモの english を書く（設定画どおりの見た目を英語で。人だけ替えて、部屋・机・カメラ・机の線はしおりの完成画面のまま）→ 依頼 → `check_look.py scene ch02-spring-kv --from ch01-spring-kv3a`（カメラ）→ しょーくんの OK
4. **人だけ**：`kind person`・`from` は OK の出た完成画面 → `check_look.py person ch02-read-base --char ch02`（頭の高さ・はば・光・毛が作品の基準に入っているか）→ しょーくんの OK
5. **目を測る**：`measure.py grid ch02-read-base <顔の四角>` で目じり・目がしら・口の角 → art.json の face → もう一度 `check_look.py person`（目の高さ・はばが基準に入っているか）
6. **キャラの基準**：`python3 tools/check/check_look.py save ch02-read-base --char ch02 --name こはる --kv ch02-spring-kv` → `chars/ch02/look.json`（ここから服・表情が頼める）
7. **層と光と動き**：art.json の todo を測って書く → make_layers → `light_add` はしおりと同じ値から（同じ部屋なら窓の向き `dir` もそのまま）→ make_person_flex（髪の色がちがえば motion の hair_lum・hair_rb）→ 「人のキワ」「夜の版」の点検
8. **表情・服**：瞬き（半・閉）→ こっちを見る・話す → 気分（soft・shy・laugh）→ 部屋着・季節の服。どれもそのキャラの人だけの絵から
9. **生活と台本**：`chars/ch02/life.json`・`lines.json` は仕様書 §3 のそのキャラの設定から Claude が書く（形は `docs/lines.md`）。キャラの切りかえは build.mjs の SCENES に足すとき

### こはる（12/3 夜）で足したこと（あおいも同じ）
- **部屋もキャラごと**：`new_char.py ch02 --room bg02`・完成画面は kind `kv_room`（カメラの高さ・机のふちの線・人の大きさだけ元の絵のまま、部屋は構造から新しく）。部屋が新しいので完成画面は `check_look.py scene` の目印が使えない → 机のふち・目の高さ・頭のはばを数で見る
- **手は机のふちより上**（しおりの本と同じ）：持ち物が机に立つ物（タブレット）なら、机のふちより上は人の層・下は小物（`props` の `box` で1枚の絵から2つ切る）
- **席をはずしても机に残る物は、全部が小物の層に入っているか**（12/5 しょーくん「あおいの離席中、パソコンも切れてる」）：人の層にふくまれた所は、いなくなると一緒に消える。手が前にない物（ノートPC）は `box` を物の全体に・手が前にある物（こはるのタブレット）は `props.away`（いないときだけ出す層。手の下は小物の絵の色）＋ scene の層に `"away": true`。持って行く物（しおりの本）は人の層のまま。点検は `check_art.py away`（小物の形のうち、いないときも見える所が 98% 以上）
- 完成画面から切る最初の4枚：部屋だけ（`bg`・窓ガラスは緑）・窓の外だけ（`bg`・`fields.tail` で部屋をけして広げる）・人だけ（`person`）・小物（`bg`・`fields` で緑の背景）。依頼のメモの `fields` で種類の決まった文（tail・背景など）を変えられる
- 人だけの絵が机のふちより上で切れていたら：`person.extend_to`（机のふちの行）で下の数行の形をのばす（色は完成画面）
- 陽だまり・窓の外の木・人の動きの地図はキャラごと：`make_sun_mask.py ch02`・`make_tree_flex.py ch02`・`make_person_flex.py chars/ch02/art.json`（出力は scene の場所）。髪の色が服と近いときは `motion.hair_rb`・`hair_below` で服をはずす（`--show` で赤が髪だけか見る）
- 点検の道具は `--art chars/ch02/art.json`（ゲームは `index.html?check&char=ch02`）
- 部屋の絵が完成画面と少しちがう形（椅子など）になったら：人のまわりのふちどりに原画の椅子がにじむ → `person.halo.mismatch`（[70, 100]）で、原画と部屋の絵が大きくちがう所はふちどらない（`check_art.py rim` の肩の所で見る）
### あおい（12/4）で足したこと
- **顔と体は、設定画とほかのキャラとならべて見る**（数の点検は大きさだけ見る＝顔のつくりが前のキャラのままでも ✅ になる）。完成画面をしおりの絵から作ると、顔・髪・体がしおりのまま残る → 人だけを「顔・髪・体をまるごと描きなおす」で頼む（`art/orders/ch03-read-base-4b.json`）。参考の絵に設定画の顔のアップ（`art/references/ch03_face_ref.png`）
- 体つきのちがい（背の高さ＝座る高さ・肩はば・首）は人だけの絵で変えてよい。頭の高さが基準から外れて ❌ でも、しょーくんが OK したら、その数で `look.json` を作る
- 人だけを描きなおしたら：細い毛を消す `clean_strands.py <絵> <出す名前> 3 <髪の下の行>`（4つめの数で、残った毛先の灰色を髪の色に）→ 完成画面を合成 `compose_kv.py <OK の完成画面> <部屋だけ> <前の人だけ> <新しい人だけ> <出す名前>` → 目・口・あご・髪と服のさかい・動きの地図を測りなおす（motion の `still` に首にかけた物＝ヘッドホンを入れると、髪といっしょにゆれない）

- 表情（12/5）：依頼のメモはこはるの7つと同じ文で、「Keep everything else」にそのキャラの服・小物（あおいはニット・シャツ・ヘッドホン・ノートPC）。まつげが太い・前髪が目にかかるキャラは、art-pipeline の「表情の差分」の `eyes_inside`・`closed`・`"fit": "around"`。顔がずれた絵（こっちを見る）は、眉と鼻のずれ（よくなる 80% 以上）を目じり・目がしらにのせて `eyes_in_src`、前髪は `eye_core: lashes`

- 12/6 あおいの季節：部屋に陽だまりが描いてない（上の階・窓は背中がわ）→ `fx.suns` は空・くもりの部屋も作らない（しょーくん「足さない」「頼まない」）。窓の外の木は桜がビルの前にかかるので `make_tree_flex` の color `pink`（花と枝だけ）。窓の外の依頼は「同じ絵・重ねて交互に出しても動かない」を英文の頭に（夜の窓で構図がずれたため）。服は首にヘッドホン・上着のえりが髪の下にあるので `below` を上げる（art-pipeline の「服」）
- 部屋の色合わせ（make_layers）は、明るい部屋で赤がつぶれると（かたむき 0.75〜1.33 の外）ばらつきの比で合わせる（`lib.fit_ab`・しおりの絵は変わらない）

## 季節・天気（場面）
- 窓の外・部屋の季節や天気の絵は `kind bg`。元の絵は承認済みの春の絵（`bg01-window-spring-day` など）。変えるのは季節・天気のもの（葉・空・雪・ぬれた道）だけ。カメラは `check_look.py scene --boxes "<家や道の四角>"`（窓の外は部屋の目印が見えないので、変わらない家・塀・電柱の四角を書く）
- 時間の色（`src/data/daylight.js`）は場面ごとに変えない。くもり・雨は陽だまりと窓の光（`light_add`・時間の表の `rim`）を弱めるコード
- **くもりの部屋と机の手前は、晴れの日の明け方と夕方にも使う**（12/5）：日の出の前・日の入りのあとは、昼の部屋の絵に描いてある陽だまりを消すために、くもりの絵を「昼と同じ明るさにそろえて」まぜる（`src/bake.js` の `OT.sunOf`・`gainOf`）。陽だまりが描いてある部屋は、くもりの部屋がないとたそがれに陽だまりが残る
- 雨・雪・花びらは粒（コード）。夜の色は `measure.py night`
- 色の強さが元の絵より ±20% より大きいと ⚠️（ほかの絵とならべて浮かないか見る）
- 12/3 しおりの部屋で作った順（13 枚・依頼のメモは `art/orders/bg01-*.json`）：①季節の昼（春の昼から）＋くもりの部屋（昼の部屋から）→ ②季節の夜（**季節の昼から**・明かりは参考の絵に春の夜）＋冬のくもり → ③くもり（季節の昼から）＋雪の昼（冬のくもりから）→ ④雪の夜（冬の夜から・つもり方は参考の絵に雪の昼）。昼と夜・晴れとくもりはゲームの中でまぜるので、**木の形をそろえるために、いつも同じ季節の承認した絵から編集**する
- 窓の外の目印（check_look の `--boxes`）：`0,620,700,1000;680,440,1030,670;0,120,330,420;1250,250,1440,450`（石の塀・門柱・左の家・道の奥の家）。季節の夜は季節の昼と、くもり・雪はそのもとの絵とくらべる
- 組みこみ：art.json の `world`（make_layers が色を合わせる）→ scene.json の `world.layers`（どの層のどの季節・天気か）→ make_layers → build。人のまわりのふちどりは、うしろが自動で入れかわる（`_BACK`・`_BACKN`）
- 見る：設定「ためし」の季節・天気、または `index.html?check&season=winter&weather=rain`（点検の道具でも使える）

## 基準を変えるとき
- 基準（`art/standard.json`・`look.json`・`order-kinds.json`・art-direction の固定文）は、しょーくんが新しい見た目を OK したときだけ変える。変えたら、承認済みの絵がぜんぶ ✅ のままか `check_look.py` でたしかめる
- 12/3 の確かめ：描きなおしたしおり（人だけ・服3つ）は ✅、前の絵（窓の光のふち・細い毛）は ❌（光のふち 1.41〜1.54・細い毛 0.98〜1.01）。部屋の絵のカメラは 0〜0.5px
