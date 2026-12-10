# Evolve 輔助工具

給放置遊戲 [Evolve](https://pmotschmann.github.io/Evolve/) 玩家的繁體中文查詢工具，全部是單一 HTML 檔、可離線開啟。

| 頁面 | 內容 |
|---|---|
| [`index.html`](index.html) | 入口頁 |
| [`resources.html`](resources.html) | **資源百科**：獲取渠道、增產方式（依建築／研究／特質／成就分類並連到遊戲 wiki）、使用該資源的建築與研究、成本計算器、資源運用建議 |
| [`progress.html`](progress.html) | **進度健檢**：到下一種重置還差的研究、建築、資源與預估時間，並估算重置收益 |
| [`races.html`](races.html) | **種族進化路線表**：進化路線、先決條件、完整特質與效果；匯入存檔後列出本輪可選星球，並依未完成成就推薦星球與種族 |

兩個頁面都能貼上遊戲「設定 → 匯出」的存檔字串。存檔只在瀏覽器內解析（LZString 解壓），不會上傳到任何地方。

## 資料怎麼來的

所有建築、研究、成本公式、產量來源、特質都是**靜態解析** Evolve 官方原始碼（不執行遊戲程式），名稱取自遊戲的繁中語系檔。範圍是一般路線（地表、太陽系、星際、仙女座），不含地獄維度、真實之路、伊甸與 ARPA。

## 遊戲改版時更新資料

需要 Python 3 與 git。

```bash
tools/build.sh                      # 自動 clone 遊戲原始碼到 .cache/Evolve 後重新產生
EVOLVE_DIR=/path/to/Evolve tools/build.sh   # 或指定已有的原始碼
```

會重新產生 `resources.html` 與 `progress.html`，並更新 `races.html` 內嵌的特質資料。比對報告在 `.cache/work/audit_report.txt`。

```
tools/
  build.sh              一鍵重建
  resources/            資源百科：extract.py（建築／研究成本）、prod.py（產量明細）、
                        effects.py（效果文字）、build_data.py（彙整）、template.html（頁面樣板）、
                        jsmini.py（讀取原始碼用的小型 JS 解析器）
  races/                種族表：parse_traits.py（特質）、update_races.py（寫回 races.html）
  vendor/               lz-string 1.5.0（MIT）
```

## 授權與來源

- 遊戲資料與數值來自 [pmotschmann/Evolve](https://github.com/pmotschmann/Evolve)，該專案以 Mozilla Public License 2.0 授權；本 repo 同樣採 [MPL-2.0](LICENSE)。
- `races.html` 改寫自他人分享的種族路線表（已取得同意），加入存檔匯入、特質說明等功能。
- `tools/vendor/lz-string.min.js` 來自 [pieroxy/lz-string](https://github.com/pieroxy/lz-string)（MIT）。
- 與遊戲實際數值若有出入，請以遊戲畫面為準。
