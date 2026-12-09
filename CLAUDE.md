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
| `races.html` | 種族進化路線表 | 手寫為主，`build.sh` 只會覆寫其中內嵌的特質資料（`const DATA = …`） |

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
3. `tools/resources/prod.py` → `prod.json`：從 `main.js` 的 `breakdown.p[...]` 抽產量來源、加成、條件
4. `tools/resources/effects.py` → `eff.json`：效果文字（目前頁面只用來做關鍵字比對）
5. `tools/resources/build_data.py` → `data.json`：彙整、分類、wiki 連結
6. 樣板 `tools/resources/template.html` 填入 `__DATA__`、`__LZ__`、`__DATE__`、`__MODE__`，輸出 `resources.html` 和 `progress.html`

**原則：只靜態解析遊戲原始碼，不執行它。** `tools/resources/jsmini.py` 是小型 JS 子集解析器（含寬鬆模式 `Lenient`），用來在 Python 裡「讀」成本函式等。

建置是可重現的：同一份遊戲原始碼跑兩次輸出相同，改動後可以 `git diff --stat` 確認影響範圍。

## 樣板（template.html）裡的重要東西

- `D`：資料。`D.b` 建築（`uid` = `sec:id`、`c` 成本、`reqs`、`g` grant、`sets`、`u` wiki 連結）、`D.t` 研究、`D.res` 資源、`D.prod` 產量來源、`D.tv` 成本相關特質數值。
- 成本項格式：`{f:{k,s,b,m,sec,cmin?,x?,a?,mm?}}` 公式（base × mult^count）、`{v}` 固定值、`z` 前幾座免費、`cf` 特定條件才需要、`cond`、`unk`、`n` 基礎值修正標籤（fuel/house/swarm…）。
- 成本計算：`effMult`（倍率修正）→ `baseMod` → `rawCost` → `costsAt(obj, count, notes)`（套用遊戲 `adjustCosts` 管線）→ `cumCost(obj, from, k)`。
- 存檔：`decodeSave`（LZString）→ `digest(g)` → `SV`（存 localStorage `evolve-res-wiki-v1`）。`SV.res[r] = {a 庫存, m 上限, d 每秒淨變化, v 是否顯示}`、`SV.counts[uid]`、`SV.tech`、`SV.race`、`SV.flags` 等。
- 跨頁共用存檔：localStorage `evolve-tools-save`（`getShared/putShared/dropShared`），任一頁匯入，另一頁開啟時自動套用。
- 頁面模式：`MODE === 'resources'` 顯示資源百科與「資源運用建議」（`CUR === 'advice'`）；`MODE === 'progress'` 顯示 `renderProgress()`。

## 慣例

- 介面文字一律繁體中文；遊戲名詞用遊戲繁中語系檔 `strings.zh-TW.json` 的譯名。
- 範圍：**一般路線**（地表、太陽系、星際、仙女座、星際船塢）。不含地獄維度、真實之路、伊甸、ARPA 成本。
- 項目名稱連到遊戲 wiki：`https://pmotschmann.github.io/Evolve/wiki.html#<sub>-<main>-<id>`，例如 `#planetary-structures-smelter`、`#civilized-tech-steel`、`#traits-species-major_tough`。
- **不要要求使用者開遊戲的「開發人員模式」或在主控台貼程式碼**（對一般使用者有風險）；功能只能依賴「設定 → 匯出」的存檔字串。
- 數值算不準的地方要在頁面上誠實註明；寧可給相對比較，不給看似精確卻不可靠的絕對數字。
- 測試：`python3 -m http.server` 起本機伺服器，用 Playwright（已預裝時 `require('playwright')`）開頁面、匯入用 LZString 壓縮的假存檔，檢查 `pageerror` 與畫面。
- 工作方式：**動手前先規劃，有疑慮的細節先跟使用者確認，再實作。**
- commit 訊息用中文；推到 `main` 後 GitHub Pages 會自動更新。

## 下一個功能：上限不夠時，要蓋什麼來擴倉（規劃中，尚未實作）

### 背景
進度健檢頁已會標出「單次成本超過倉庫上限」的資源（`maxSingle()`）。使用者想知道：要補到夠，**加貨櫃行不行？不行的話要蓋哪些建築、幾座、花多少**。

討論過的結論：
- 不做「最短時間建造排程」（加產量的效果需要遊戲當下的乘數，存檔沒有，估不準）。
- 擴倉這部分可以只靠存檔＋原始碼做到大致準確，而且**存檔有實際上限 `SV.res[r].m`，可用來校正**。

### 遊戲機制（原始碼位置）
- 上限計算在 `main.js` 約 8188 行起的 `caps` 區塊，每個來源都會寫 `breakdown.c[res][label]`，可以用 Grep `breakdown.c\[` 找全部來源。
- 一般倉儲建築的寫法（例：棚屋，約 8944 行）：
  `gain = global.city.shed.count * spatialReasoning(actions.city.shed.val(res) * storageMultipler())`
  也就是 **每座增加 = spatialReasoning(val(res) × storageMultipler())**，`val(res)` 在 `actions.js` 該建築定義裡。星際倉庫（`interstellar.warehouse`）同樣寫法。
- 板條箱／鋼製貨櫃：每個箱子給指定資源 `crateValue()`／`containerValue()`（`resources.js` 約 2644、2669 行，依 `tech.container`、`tech.steel_container`、`pack_rat` 特質、黑洞成就等）。手上的箱子是資源 `Crates`、`Containers`（存檔 `global.resource.Crates.amount/max`），每種資源已分配的箱子數在 `global.resource[res].crates / .containers`。
- 箱子上限由建築提供：儲存場（`storage_yard`）加板條箱上限、貨櫃倉（`warehouse`）加鋼製貨櫃上限；箱子本身要用材料打造（成本在 `resources.js`，Grep `crateCost`／`Crates` 確認）。
- `spatialReasoning()`、`storageMultipler()` 在 `functions.js`／`main.js`，依研究與質粒等，需要移植或用存檔反推。

### 實作步驟（建議）
1. **抽資料**：在 `extract.py` 或新腳本，從 `main.js` 的 caps 區塊找出「哪些建築、對哪些資源、每座加多少（val 函式）」，以及箱子成本；`val(res)` 可用 `jsmini.Lenient` 在存檔狀態下求值，或在樣板裡用存檔研究等級計算。
2. **校正**：對每種資源，用「我算的各來源總和」對比 `SV.res[r].m`；差距大時，用比例把每座增加量縮放到符合實際上限，並在頁面標示「已依存檔校正」。
3. **補救方案**（對每個「單次成本 > 上限」的資源）：
   - 缺口 = 需要的單次成本 − 目前上限
   - 方案 A：分配手上空著的板條箱／鋼製貨櫃（需要幾個）
   - 方案 B：打造新箱子（材料、是否受箱子上限限制 → 要不要先蓋儲存場／貨櫃倉）
   - 方案 C：蓋倉儲建築，算出需要幾座、累計成本（用 `cumCost`）
   - 方案 D：能提高倉儲倍率的研究（若有）
   - 依「成本是否現在付得起」與「花費」排序呈現
4. **呈現**：放在進度健檢頁資源表下方「上限不足的補救」區塊；資源百科的「資源運用建議」也可沿用同一函式。
5. **測試**：用假存檔驗證（例：鈾上限 1,000、共同毀滅原則需 1,250 → 應建議分配箱子或蓋對應倉儲）。

### 開工前要先跟使用者確認的問題
- 只處理「單次成本超過上限」，還是也處理「總需求超過上限」（需要分批買時）？
- 箱子要不要算「從其他資源挪過來」的方案（會讓別的資源上限下降）？
- 放在進度健檢頁就好，還是資源運用建議也要？
- 校正後誤差仍大時，要顯示數字還是只列建築不給數量？
