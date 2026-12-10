# CLAUDE.md — evolve-tools

這份檔案給在這個 repo 工作的 Claude 看：專案結構、建置方式、慣例，以及下一個要做的功能規劃。

## 專案是什麼

給放置遊戲 [Evolve](https://pmotschmann.github.io/Evolve/)（pmotschmann/Evolve）玩家的繁中輔助工具，部署在 GitHub Pages：
https://shiangyuan.github.io/evolve-tools/

| 檔案 | 內容 | 怎麼產生 |
|---|---|---|
| `index.html` | 入口頁 | 手寫 |
| `resources.html` | 資源百科＋成本計算器＋「資源運用建議」 | **產生檔**：`tools/build.sh` |
| `progress.html` | 進度健檢（到下一種重置的步驟、資源缺口、時間、預估收益） | **產生檔**：同一份樣板，`MODE='progress'` |
| `races.html` | 種族進化路線表＋「依未完成成就推薦星球與種族」（`genPlanets()` 照搬遊戲用 `race.seed` 重算可選星球） | 手寫為主，`build.sh` 只會覆寫其中內嵌的特質資料（`const DATA = …`） |
| `daily.html` | 主控台工具包下載頁（複製／下載 `daily.js`＋使用說明）；**入口頁刻意不放連結** | 手寫；執行時讀同資料夾的 `daily.js`、`daily.md`，用頁內的小型 Markdown 轉換 `md2html` 顯示（只支援 daily.md 用到的語法：標題、段落、清單含一層巢狀、表格含 `\|`、程式碼區塊、引言、粗體、行內程式碼、連結） |
| `daily.js`、`daily.md` | 主控台貼上包與使用說明 | **自動同步，不要手改**：私人 repo evolve-claude-skills 的 Action 在 main 打包後推過來（來源是 `dist` 分支的 `main/daily.js` 與 `docs/daily.md`），要改就改那邊 |

## ⚠ 省 token 的重要規則

- **不要用 Read 讀 `resources.html`、`progress.html`**（各約 500KB，幾乎全是內嵌資料）。要改這兩頁，改 `tools/resources/template.html` 再跑建置。
- `races.html` 也有一行很長的 `const DATA = {...}`，讀檔時用 offset/limit 跳過，或用 Grep 找要改的位置。
- 想查遊戲原始碼時，用 Grep 找關鍵字再讀局部，不要整檔讀（`main.js` 超過一萬行）。

## 建置

```bash
tools/build.sh                               # 第一次會 clone 遊戲原始碼到 .cache/Evolve
EVOLVE_DIR=/path/to/Evolve tools/build.sh    # 或指定已有的原始碼
```

流程（所有中間檔在 `.cache/work/`，`.cache/` 已 gitignore）：
1. `tools/races/parse_traits.py` → `.cache/race_traits.json`；`tools/races/update_races.py` 寫回 `races.html`
2. `tools/resources/extract.py` → `out.json`：建築（地表 city、太陽系 space、星際 interstellar、仙女座 galaxy、星際船塢 starDock）與研究的成本公式、前置、grant
   `tools/resources/storage.py` → `stor.json`：從 `main.js` 的 caps 區塊抽「哪座建築給哪種資源多少上限」、初始上限、箱子成本（讀 `out.json` 的 `fn.val`）
3. `tools/resources/prod.py` → `prod.json`：從 `main.js` 的 `breakdown.p[...]` 抽產量來源、加成、條件
4. `tools/resources/effects.py` → `eff.json`：效果文字（目前頁面只用來做關鍵字比對）
5. `tools/resources/build_data.py` → `data.json`：彙整、分類、wiki 連結
6. 樣板 `tools/resources/template.html` 填入 `__DATA__`、`__LZ__`、`__DATE__`、`__MODE__`，輸出 `resources.html` 和 `progress.html`

**原則：只靜態解析遊戲原始碼，不執行它。** `tools/resources/jsmini.py` 是小型 JS 子集解析器（含寬鬆模式 `Lenient`），用來在 Python 裡「讀」成本函式等。

建置是可重現的：同一份遊戲原始碼跑兩次輸出相同，改動後可以 `git diff --stat` 確認影響範圍。

## 樣板（template.html）裡的重要東西

- `D`：資料。`D.stor` 倉儲來源（`base` 初始上限、`src[]` = `{uid,res,v,sr,m,wc,bh,pw,req}`、`crate`/`container` 成本）、`D.b` 建築（`uid` = `sec:id`、`c` 成本、`reqs`、`g` grant、`sets`、`u` wiki 連結）、`D.t` 研究、`D.res` 資源、`D.prod` 產量來源、`D.tv` 成本相關特質數值。
- 成本項格式：`{f:{k,s,b,m,sec,cmin?,x?,a?,mm?}}` 公式（base × mult^count）、`{v}` 固定值、`z` 前幾座免費、`cf` 特定條件才需要、`cond`、`unk`、`n` 基礎值修正標籤（fuel/house/swarm…）。
- 成本計算：`effMult`（倍率修正）→ `baseMod` → `rawCost` → `costsAt(obj, count, notes)`（套用遊戲 `adjustCosts` 管線）→ `cumCost(obj, from, k)`。
- 存檔：`decodeSave`（LZString）→ `digest(g)` → `SV`（存 localStorage `evolve-res-wiki-v1`）。`SV.res[r] = {a 庫存, m 上限, d 每秒淨變化, v 是否顯示}`、`SV.counts[uid]`、`SV.tech`、`SV.race`、`SV.flags`、`SV.stor`（每種資源分配的箱子 `cr/co`、可放箱子的資源 `stack`、`Crates/Containers` 的空箱 `a` 與上限 `m`）等。`digest` 加欄位後，舊的 SV 沒有新欄位：開頁時若有共用存檔字串會自動重新解析，否則畫面提示重新匯入。
- 跨頁共用存檔：localStorage `evolve-tools-save`（`getShared/putShared/dropShared`），任一頁匯入，另一頁開啟時自動套用。
- 頁面模式：`MODE === 'resources'` 顯示資源百科與「資源運用建議」（`CUR === 'advice'`）；`MODE === 'progress'` 顯示 `renderProgress()`。

## 慣例

- 介面文字一律繁體中文；遊戲名詞用遊戲繁中語系檔 `strings.zh-TW.json` 的譯名。
- 範圍：**一般路線**（地表、太陽系、星際、仙女座、星際船塢）。不含地獄維度、真實之路、伊甸、ARPA 成本。
- 項目名稱連到遊戲 wiki：`https://pmotschmann.github.io/Evolve/wiki.html#<sub>-<main>-<id>`，例如 `#planetary-structures-smelter`、`#civilized-tech-steel`、`#traits-species-major_tough`。
- **不要要求使用者開遊戲的「開發人員模式」或在主控台貼程式碼**（對一般使用者有風險）；功能只能依賴「設定 → 匯出」的存檔字串。唯一例外是 `daily.html`（使用者明確要求）：頁首必須保留風險說明，入口頁 `index.html` 與 README 都不放它的連結，其他頁面也不要連過去。
- 數值算不準的地方要在頁面上誠實註明；寧可給相對比較，不給看似精確卻不可靠的絕對數字。
- 測試：`python3 -m http.server` 起本機伺服器，用 Playwright（已預裝時 `require('playwright')`）開頁面、匯入用 LZString 壓縮的假存檔，檢查 `pageerror` 與畫面。
- 工作方式：**動手前先規劃，有疑慮的細節先跟使用者確認，再實作。**
- commit 訊息用中文；推到 `main` 後 GitHub Pages 會自動更新。

## 功能：上限不夠時，要蓋什麼來擴倉（已實作）

位置：進度健檢頁資源表下方「上限不足的補救」；資源運用建議第 3 區（用進度健檢目前選的目標）。程式在樣板 `/* ---------- 擴倉補救 ---------- */` 區塊。

和使用者確認過的範圍：
- 兩種都處理：「單次成本 > 上限」列在「必須擴倉」；「總需求 > 上限」列在「可選（分批買也行）」。
- 箱子方案包含「從其他資源挪過來」，並標出挪走後那些資源的上限、是否低於目前庫存（會損失）或低於計畫需求。
- 兩頁都放，共用 `renderCapFix(tot, big, linkAttr)`。
- 校正後誤差仍大時照樣顯示數字，但標「模型和存檔差距較大，數字僅供參考」。

做法：
- 遊戲公式移植：`storMult`（storageMultipler）、`garMult`、`gwMult`、`crateBase`／`contBase`（crateValue／containerValue 不含 spatialReasoning）、`srcVal`。
- 校正（`storModel()`）：spatialReasoning 不移植，改從存檔反推倉儲係數 S＝（實際上限 − 初始上限）÷ 模型中乘 S 的部分，取各資源中位數；再算每種資源的 ρ＝實際 ÷ 模型，用來縮放每座建築的增加量，|ρ−1|>15% 就標誤差大。知識、資金的來源公式依狀態而定，只抓得到基礎值，ρ 通常偏離 → 會被標註。
- 方案（`capOptions`）：分配空箱 → 打造新箱子（箱子上限不夠時併入儲存場／貨櫃倉成本）→ 從其他資源挪箱子 → 蓋倉儲建築（最多 4 個，超過 100 座或成本為上限百倍以上的不列，但至少留最便宜的）→ 研究（提高倉儲倍率、滿足來源的 req、解鎖倉儲建築）。排序：補得足 > 不冒險 > 買得起 > 成本占上限比例小。
- 測試：假存檔照遊戲公式（S=1）設定上限，例：鈾上限 760（3 座燃料庫）、MAD 要 1,250 → 建議再蓋 2 座燃料庫；鈾存儲還沒研究時（上限 10）→ 建議研究鈾存儲。
