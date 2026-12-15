// evo-pack | speed, autocraft, buildstorage, autobuild, novo, weather | main@facbad8 | 2026/12/15 20:40:51
// 由 tools/pack.mjs 產生，請勿手改。貼到遊戲分頁主控台執行即可；重複貼上會先清掉舊版。
{
const __evoPack = { ok: [], fail: [] };

// ===== speed.js =====
try {
// 選用：evolve-game-speed（github.com/julesferreira/evolve-game-speed，MIT）的主控台版本。
// 只在使用者要求加速、或 localStorage 已有 customSpeed 但畫面上沒有 #customSpeed 時才注入。
// 倍率存在 localStorage 'customSpeed'。不要點畫面上的「speed ×N」，它會開 prompt() 對話框。
(() => {
  if (document.getElementById('customSpeed')) return 'speed already active';
  const initialSpeed = JSON.parse(localStorage.getItem('customSpeed')) || 1;
  const script = document.createElement('script');
  script.textContent = `(() => {
    let customSpeed = ${initialSpeed}; let fromScript = false; let vueMethod;
    const oldPost = Worker.prototype.postMessage;
    Worker.prototype.postMessage = function(...args) {
      if (args[0].period) { args[0].period = args[0].period / customSpeed; }
      oldPost.apply(this, args);
      if (fromScript) { setTimeout(() => { if (vueMethod) vueMethod.pause(); }, 0); fromScript = false; }
    };
    const hijackWorker = () => { if (vueMethod && !vueMethod._data.s.pause) { fromScript = true; vueMethod.pause(); } };
    const timer = setInterval(() => {
      const versionLog = document.getElementById('versionLog'); if (!versionLog) return; clearInterval(timer);
      const s = document.createElement('span'); s.id = 'customSpeed'; s.className = 'version'; s.style.cursor = 'pointer';
      s.textContent = 'speed ×' + customSpeed;
      s.addEventListener('click', () => {
        customSpeed = Math.max(Number(prompt('multiply default game speed by:', customSpeed)) || 1, 1);
        document.dispatchEvent(new CustomEvent('speedChanged', { detail: customSpeed }));
        s.textContent = 'speed ×' + customSpeed; hijackWorker();
      });
      versionLog.parentNode.insertBefore(s, versionLog);
      vueMethod = document.querySelector('#topBar').__vue__; hijackWorker();
    }, 100);
  })();`;
  document.documentElement.appendChild(script); script.remove();
  document.addEventListener('speedChanged', e => localStorage.setItem('customSpeed', JSON.stringify(e.detail)));
  return 'speed injected ×' + initialSpeed;
})();

;__evoPack.ok.push("speed");
} catch (e) { __evoPack.fail.push("speed"); console.error('[evo-pack] speed 載入失敗', e); }

// ===== autocraft.js =====
try {
// ==UserScript==
// @name         Evolve Auto Craft
// @namespace    evolve-autocraft
// @version      1.3.0
// @description  在資源列每個鑄造品（膠合板、砌磚、鍛鐵、鈑金…）旁加入「開關 + 每秒點幾下 +1」的自動製作。新解鎖的鑄造品會自動出現，樣式跟著遊戲主題。
// @match        https://pmotschmann.github.io/Evolve/*
// @grant        none
// @run-at       document-idle
// ==/UserScript==
//
// 用法
//   - Tampermonkey：直接安裝這個檔案。
//   - 或在遊戲分頁的主控台（F12 → Console）貼上整段執行。重複執行沒關係：
//     會先清掉舊版的介面與計時器再載入新版，設定沿用（方便更新）。
//
// 每一列鑄造品左側會多出：
//   [開關]  開／關這一列的自動製作（關掉時保留數字）。
//   [數字]  每秒按幾下該列的「+1」；可填小數（0.5 = 每 2 秒一下）。
//
// 主控台 / 其他自動化可用：
//   AutoCraft.set('Plywood', 5)        // 膠合板每秒 5 下並開啟
//   AutoCraft.set('Plywood', 5, 10)    // 同上，每下 ×10（模擬按住遊戲乘數鍵；遊戲設定須開啟乘數鍵）
//   AutoCraft.toggle('Brick', false)   // 關閉砌磚（保留速率）
//   AutoCraft.list()                   // 目前設定與可製作的項目
//   AutoCraft.stopAll()                // 全部關閉
//   AutoCraft.destroy()                // 移除介面與計時器
//
// 設定存在 localStorage 'evolveAutoCraft'，重新整理後會沿用。
(() => {
  'use strict';
  const VERSION = '1.3.0';
  const GLOBAL = '__evolveAutoCraft';
  const STORE_KEY = 'evolveAutoCraft';
  const STYLE_ID = 'ac-style';
  const TICK_MS = 100;      // 排程精度
  const SCAN_MS = 1000;     // 多久掃描一次新的鑄造品
  const MAX_RATE = 100;     // 每列每秒最多點幾下（避免卡頓）

  // ---------- 清掉先前載入的任何版本（可重複執行） ----------
  const cleanup = () => {
    const prev = window[GLOBAL];
    if (prev && Array.isArray(prev.timers)) prev.timers.forEach(t => clearInterval(t));
    if (prev && prev.ro) prev.ro.disconnect();
    if (prev && prev.onResize) window.removeEventListener('resize', prev.onResize);
    if (window.AutoCraft && window.AutoCraft !== (prev && prev.api) && typeof window.AutoCraft.destroy === 'function') {
      try { window.AutoCraft.destroy(); } catch (e) { /* 舊版可能已半毀 */ }
    }
    document.querySelectorAll('.ac-box').forEach(b => b.remove());
    document.querySelectorAll('.ac-host').forEach(h => h.classList.remove('ac-host', 'ac-compact'));
    const st = document.getElementById(STYLE_ID); if (st) st.remove();
    delete window[GLOBAL];
    delete window.AutoCraft;
  };
  cleanup();

  // ---------- 設定 ----------
  // cfg[name] = { rate, on, mult }
  let cfg = {};
  try { cfg = JSON.parse(localStorage.getItem(STORE_KEY)) || {}; } catch (e) { cfg = {}; }
  for (const n of Object.keys(cfg)) {           // 相容 1.0（沒有 on 欄位）
    const c = cfg[n] || {};
    cfg[n] = { rate: Number(c.rate) || 0, on: c.on !== undefined ? !!c.on : (Number(c.rate) || 0) > 0, mult: Number(c.mult) || 1 };
  }
  const saveCfg = () => { try { localStorage.setItem(STORE_KEY, JSON.stringify(cfg)); } catch (e) {} };
  const get = (name) => cfg[name] || { rate: 0, on: false, mult: 1 };
  const credit = {}; // 累積的點擊額度（處理小數速率）

  // ---------- 讀遊戲設定（乘數鍵，給 API 的 mult 用） ----------
  // 要解壓整份存檔才讀得到，所以只在真的需要乘數鍵時讀，而且 30 秒內只讀一次
  const SETTINGS_TTL = 30000;
  let gameSettings = { mKeys: true, keyMap: { x10: 'Control', x25: 'Shift', x100: 'Alt' } };
  let settingsAt = -Infinity;
  const readGameSettings = () => {
    if (performance.now() - settingsAt < SETTINGS_TTL) return;
    settingsAt = performance.now();
    try {
      if (typeof LZString === 'undefined') return;
      const raw = localStorage.getItem('evolved');
      if (!raw) return;
      const s = JSON.parse(LZString.decompressFromUTF16(raw)).settings || {};
      gameSettings = { mKeys: s.mKeys !== false, keyMap: Object.assign({ x10: 'Control', x25: 'Shift', x100: 'Alt' }, s.keyMap || {}) };
    } catch (e) { /* 讀不到就用預設 */ }
  };
  const MULT_KEYS = {
    1: [], 10: ['x10'], 25: ['x25'], 100: ['x100'],
    250: ['x10', 'x25'], 1000: ['x10', 'x100'], 2500: ['x25', 'x100'], 25000: ['x10', 'x25', 'x100'],
  };
  const QUICK_KEYS = ['showCiv', 'showCivic', 'showResearch', 'showResources', 'showGenetics', 'showAchieve', 'settings'];
  const keysFor = (mult) => {
    if (!(mult > 1)) return [];
    readGameSettings();
    if (!gameSettings.mKeys) return [];
    const quick = QUICK_KEYS.map(k => gameSettings.keyMap[k]);
    return (MULT_KEYS[mult] || []).map(k => gameSettings.keyMap[k]).filter(k => k && !quick.includes(k));
  };
  const keyEvent = (type, key) => {
    const init = { key, bubbles: true, cancelable: true };
    if (key === 'Control') init.ctrlKey = type === 'keydown';
    if (key === 'Shift') init.shiftKey = type === 'keydown';
    if (key === 'Alt') init.altKey = type === 'keydown';
    document.dispatchEvent(new KeyboardEvent(type, init));
  };

  // ---------- 點擊 ----------
  const plusOne = (name) => document.querySelector(`#inc${name}1 > a`);
  const clickCraft = (name, times, mult) => {
    const a = plusOne(name);
    if (!a || times <= 0) return 0;
    const keys = keysFor(mult);
    keys.forEach(k => keyEvent('keydown', k));
    try { for (let i = 0; i < times; i++) a.click(); }
    finally { keys.slice().reverse().forEach(k => keyEvent('keyup', k)); }
    return times;
  };

  // ---------- 介面（沿用遊戲的 Bulma/Buefy 元件 class，顏色由遊戲主題決定） ----------
  const injectStyle = () => {
    if (document.getElementById(STYLE_ID)) return;
    const st = document.createElement('style');
    st.id = STYLE_ID;
    // 只控制尺寸與排版；顏色、底色、開關啟用色全部交給遊戲主題（html.dark / light / night / gruvbox… ）
    st.textContent = `
      #resources .resource .craftable.ac-host { display:flex; align-items:center; justify-content:flex-end; }
      #resources .resource .craftable.ac-host > span.ac-box {
        display:inline-flex; align-items:center; gap:.3rem; margin:0 auto 0 .3rem;
      }
      .ac-box label.switch { margin:0; font-size:.6rem; }
      .ac-box label.switch .check { margin:0; }
      .ac-box input.input {
        width:2.9rem; height:1.15rem; min-height:0; padding:0 .25rem; font-size:.75rem; line-height:1;
        text-align:right; box-shadow:none; color:#000; -moz-appearance:textfield;
      }
      .ac-box input.input::placeholder { color:#555; }
      .ac-box input.input::-webkit-outer-spin-button,
      .ac-box input.input::-webkit-inner-spin-button { -webkit-appearance:none; margin:0; }
      .ac-box:not(.ac-on) input.input { opacity:.55; }
      /* RWD：同一行放不下時（由 fitRow 量測後加上 ac-compact），按鈕恢復遊戲原本的排法，控制項移到下一行靠右，不再蓋住數量 */
      #resources .resource .craftable.ac-host.ac-compact { display:block; text-align:right; }
      #resources .resource .craftable.ac-host.ac-compact > span.ac-box { display:flex; justify-content:flex-end; margin:.1rem 0 0 0; }
    `;
    document.head.appendChild(st);
  };

  const boxOf = (name) => document.querySelector(`.ac-box[data-res="${name}"]`);

  const buildBox = (name) => {
    const box = document.createElement('span');
    box.className = 'ac-box';
    box.dataset.res = name;

    // Buefy b-switch 的 DOM 結構，讓遊戲主題的 .switch 樣式直接套用
    const sw = document.createElement('label');
    sw.className = 'switch is-small';
    sw.title = '開／關自動製作';
    const cb = document.createElement('input');
    cb.type = 'checkbox';
    const check = document.createElement('span');
    check.className = 'check';
    sw.append(cb, check);

    const input = document.createElement('input');
    input.className = 'input is-small';
    input.type = 'number';
    input.min = '0';
    input.step = 'any';
    input.placeholder = '0';
    input.title = '每秒按幾下 +1';

    cb.addEventListener('change', () => api.toggle(name, cb.checked));
    const commitRate = () => {
      let rate = parseFloat(input.value);
      if (!isFinite(rate) || rate < 0) rate = 0;
      const c = get(name);
      cfg[name] = { rate: Math.min(rate, MAX_RATE), on: c.on, mult: c.mult };
      saveCfg();
      refreshBox(name, true);
    };
    input.addEventListener('input', commitRate);
    input.addEventListener('change', commitRate);
    // 輸入時的按鍵／點擊不要冒泡到遊戲（避免觸發快捷鍵）
    ['keydown', 'keyup', 'click', 'mousedown'].forEach(ev => box.addEventListener(ev, e => e.stopPropagation()));

    box.append(sw, input);
    return box;
  };

  const refreshBox = (name, keepInput = false) => {
    const box = boxOf(name);
    if (!box) return;
    const c = get(name);
    const cb = box.querySelector('input[type=checkbox]');
    const input = box.querySelector('input.input');
    cb.checked = !!c.on;
    if (!keepInput && document.activeElement !== input) input.value = c.rate ? c.rate : '';
    box.classList.toggle('ac-on', !!c.on && c.rate > 0);
    input.title = '每秒按幾下 +1' + (c.mult > 1 ? `（每下 ×${c.mult}）` : '');
  };

  const craftRows = () => Array.from(document.querySelectorAll('#resources .resource .craftable'))
    .map(el => {
      const row = el.closest('.resource');
      return row && row.id && row.id.startsWith('res') ? { name: row.id.slice(3), row, host: el } : null;
    })
    .filter(Boolean);

  // ---------- RWD：量測這一列放不放得下，放不下就切換成兩行 ----------
  const BOX_GAP = 6; // 控制項左側預留的間距（px）
  const fitRow = (host) => {
    const box = host.querySelector('.ac-box');
    const avail = host.clientWidth;
    if (!box || !avail) return; // 隱藏中的列量不到，下次掃描再算
    // 只量元素本身寬度＋按鈕固定的左邊距；控制項的 auto 邊距會吃掉剩餘空間，不能算進去
    // 控制項本身在窄版會撐滿整行，所以用它內部元素（開關＋輸入框＋間距）的寬度
    let need = BOX_GAP + (parseFloat(getComputedStyle(box).columnGap) || 0) * (box.children.length - 1);
    for (const el of box.children) need += el.getBoundingClientRect().width;
    for (const el of host.children) {
      if (el === box) continue;
      need += el.getBoundingClientRect().width + (parseFloat(getComputedStyle(el).marginLeft) || 0);
    }
    const compact = need > avail + 0.5;
    host.classList.toggle('ac-compact', compact);
    // 寬版放最前面（+1 左邊），窄版放最後面（下一行）；位置已對就不動，避免打字時失去焦點
    if (compact && host.lastElementChild !== box) host.append(box);
    if (!compact && host.firstElementChild !== box) host.prepend(box);
  };
  const fitAll = () => document.querySelectorAll('.craftable.ac-host').forEach(fitRow);
  const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(entries => entries.forEach(e => fitRow(e.target))) : null;
  let resizeRaf = 0;
  const onResize = () => { cancelAnimationFrame(resizeRaf); resizeRaf = requestAnimationFrame(fitAll); };
  window.addEventListener('resize', onResize);

  const isShown = (row) => row.style.display !== 'none' && row.offsetParent !== null;

  // 寬度變化（視窗縮放、隱藏的列顯示出來）由 ResizeObserver 與 resize 事件處理；
  // 這裡只補新出現的列，另外每 10 次掃描整體重算一次當保險
  let scanCount = 0;
  const scan = () => {
    if (document.hidden) return; // 分頁在背景時不掃描（自動製作照常進行）
    injectStyle();
    craftRows().forEach(({ name, host }) => {
      if (!host.querySelector('.ac-box')) {
        host.classList.add('ac-host');
        host.prepend(buildBox(name));
        refreshBox(name);
        if (ro) ro.observe(host);
        fitRow(host);
      }
    });
    if (++scanCount % 10 === 0) fitAll();
  };
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => fitAll());

  // ---------- 排程 ----------
  let last = performance.now();
  const tick = () => {
    const now = performance.now();
    const dt = Math.min((now - last) / 1000, 2); // 分頁在背景被節流時，最多補 2 秒
    last = now;
    for (const name of Object.keys(cfg)) {
      const c = cfg[name];
      if (!c || !c.on || !(c.rate > 0)) { credit[name] = 0; continue; }
      const a = plusOne(name);
      if (!a) continue;
      const row = a.closest('.resource');
      if (row && !isShown(row)) continue;
      credit[name] = (credit[name] || 0) + c.rate * dt;
      const n = Math.floor(credit[name]);
      if (n > 0) { credit[name] -= n; clickCraft(name, n, c.mult || 1); }
    }
  };

  // ---------- 對外 API ----------
  const api = {
    version: VERSION,
    set(name, rate, mult) {
      const c = get(name);
      rate = Math.max(0, Math.min(Number(rate) || 0, MAX_RATE));
      mult = MULT_KEYS[Number(mult)] ? Number(mult) : (c.mult || 1);
      cfg[name] = { rate, on: rate > 0, mult };
      saveCfg(); refreshBox(name);
      return cfg[name];
    },
    toggle(name, on) {
      const c = get(name);
      cfg[name] = { rate: c.rate, on: on === undefined ? !c.on : !!on, mult: c.mult };
      saveCfg(); refreshBox(name, true);
      return cfg[name];
    },
    list() {
      return {
        version: VERSION,
        available: craftRows().map(r => r.name),
        settings: JSON.parse(JSON.stringify(cfg)),
      };
    },
    stopAll() {
      Object.keys(cfg).forEach(n => { cfg[n].on = false; refreshBox(n, true); });
      saveCfg();
      return 'stopped';
    },
    destroy() { cleanup(); return 'removed'; },
  };

  const timers = [setInterval(tick, TICK_MS), setInterval(scan, SCAN_MS)];
  window[GLOBAL] = { version: VERSION, timers, api, ro, onResize };
  window.AutoCraft = api;
  scan();
  console.log(`[AutoCraft ${VERSION}] ready`, api.list());
})();

;__evoPack.ok.push("autocraft");
} catch (e) { __evoPack.fail.push("autocraft"); console.error('[evo-pack] autocraft 載入失敗', e); }

// ===== buildstorage.js =====
try {
// ==UserScript==
// @name         Evolve Build Storage
// @namespace    evolve-buildstorage
// @version      1.1.1
// @description  在「資源 → 存儲」的「構建板箱／構建貨櫃」按鈕下方加一行數量輸入框，一次建造指定數量；每個資源的板箱／貨櫃分配多一組 −10／+10 按鈕。之後才解鎖的貨櫃會在出現時自動補上。
// @match        https://pmotschmann.github.io/Evolve/*
// @grant        none
// @run-at       document-idle
// ==/UserScript==
//
// 用法
//   - Tampermonkey：直接安裝這個檔案。
//   - 或在遊戲分頁的主控台（F12 → Console）貼上整段執行。可重複執行（會先清掉舊版），方便更新。
//
// 每個「構建…」按鈕下方會多出：[數量] [建造]
//   輸入數量後按「建造」或 Enter，就建造這麼多個。超過上限或材料不夠時，遊戲會自動只做得出來的數量，
//   旁邊會顯示實際做了幾個。
//   遊戲設定開啟乘數鍵時，會用 ×100／×25／×10 拆成很少次點擊；關閉時就逐個點。
//
// 每個資源的分配列會變成：板箱 -10 « [數量] » +10　貨櫃 -10 « [數量] » +10
//   −10／+10 一次移除／分配 10 個（不夠時遊戲會自動只做得到的數量）；原本的 « » 不變。
//
// 主控台 / 其他自動化可用：
//   await BuildStorage.build('crate', 50)      // 建 50 個板箱，回傳實際建了幾個
//   await BuildStorage.build('container', 20)  // 建 20 個貨櫃
//   BuildStorage.assign('Stone', 'container', 10)   // 石頭多分配 10 個貨櫃（負數 = 移除）
//   BuildStorage.assign('Wood', 'crate', -20)       // 木材移除 20 個板箱
//   BuildStorage.status()                      // 目前數量／上限、哪些可以建
//   BuildStorage.destroy()                     // 移除介面
//
// 遊戲的存儲頁只有板箱（Crates）與貨櫃（Containers）兩種；倉庫、貨櫃港等是建築，不在這裡。
// 依原始碼 resources.js initStorage()；若之後遊戲新增別的「構建」按鈕，在 TYPES 加一筆即可。
(() => {
  'use strict';
  const VERSION = '1.1.1';
  const GLOBAL = '__evolveBuildStorage';
  const STORE_KEY = 'evolveBuildStorage';
  const STYLE_ID = 'bs-style';
  const ROW_ID = 'bs-row';
  const SCAN_MS = 1000;
  const MAX_QTY = 100000;
  const STEP = 10; // 分配列的 −N／+N 按鈕一次幾個

  // 存儲類型：按鈕所在的 b-tooltip class、底部總計的 class
  const TYPES = [
    { id: 'crate', btn: '#createHead .crate button', total: '#crateTotal .crtTotal' },
    { id: 'container', btn: '#createHead .container button', total: '#crateTotal .cntTotal' },
  ];

  // ---------- 清掉先前載入的版本（可重複執行） ----------
  const cleanup = () => {
    const prev = window[GLOBAL];
    if (prev) {
      (prev.timers || []).forEach(t => clearInterval(t));
      if (prev.onResize) window.removeEventListener('resize', prev.onResize);
    }
    const row = document.getElementById(ROW_ID); if (row) row.remove();
    document.querySelectorAll('.bs-step').forEach(el => el.remove());
    document.querySelectorAll('.trade[data-bs-step]').forEach(el => el.removeAttribute('data-bs-step'));
    const st = document.getElementById(STYLE_ID); if (st) st.remove();
    delete window[GLOBAL];
    delete window.BuildStorage;
  };
  cleanup();

  // ---------- 設定（記住上次輸入的數量） ----------
  let cfg = {};
  try { cfg = JSON.parse(localStorage.getItem(STORE_KEY)) || {}; } catch (e) { cfg = {}; }
  const saveCfg = () => { try { localStorage.setItem(STORE_KEY, JSON.stringify(cfg)); } catch (e) {} };

  // ---------- 遊戲乘數鍵 ----------
  let gameSettings = { mKeys: true, keyMap: { x10: 'Control', x25: 'Shift', x100: 'Alt' } };
  const readGameSettings = () => {
    try {
      if (typeof LZString === 'undefined') return;
      const raw = localStorage.getItem('evolved');
      if (!raw) return;
      const s = JSON.parse(LZString.decompressFromUTF16(raw)).settings || {};
      gameSettings = { mKeys: s.mKeys !== false, keyMap: Object.assign({ x10: 'Control', x25: 'Shift', x100: 'Alt' }, s.keyMap || {}) };
    } catch (e) { /* 用預設 */ }
  };
  const QUICK_KEYS = ['showCiv', 'showCivic', 'showResearch', 'showResources', 'showGenetics', 'showAchieve', 'settings'];
  // 可用的單位（大到小）：[每下數量, 要按住的鍵]
  const units = () => {
    const list = [];
    if (gameSettings.mKeys) {
      const quick = QUICK_KEYS.map(k => gameSettings.keyMap[k]);
      [[100, 'x100'], [25, 'x25'], [10, 'x10']].forEach(([n, k]) => {
        const key = gameSettings.keyMap[k];
        if (key && !quick.includes(key)) list.push([n, key]);
      });
    }
    list.push([1, null]);
    return list;
  };
  const keyEvent = (type, key) => {
    const init = { key, bubbles: true, cancelable: true };
    if (key === 'Control') init.ctrlKey = type === 'keydown';
    if (key === 'Shift') init.shiftKey = type === 'keydown';
    if (key === 'Alt') init.altKey = type === 'keydown';
    document.dispatchEvent(new KeyboardEvent(type, init));
  };

  // ---------- 讀數量 ----------
  const parseNum = (t) => {
    t = (t || '').trim();
    const m = parseFloat(t.replace(/,/g, ''));
    return /K/.test(t) ? m * 1e3 : /M/.test(t) ? m * 1e6 : m || 0;
  };
  const readTotal = (type) => {
    const el = document.querySelector(type.total + ' span:last-child');
    if (!el) return null;
    const [a, b] = el.textContent.split('/');
    return { amount: parseNum(a), max: parseNum(b) };
  };
  const btnOf = (type) => document.querySelector(type.btn);
  const isShown = (el) => !!el && el.offsetParent !== null && getComputedStyle(el).display !== 'none';
  const nextFrame = () => new Promise(r => setTimeout(r, 60)); // 等 Vue 更新畫面

  // 呼叫 fn 共 qty 次的效果：按住乘數鍵拆成最少次呼叫（遊戲在每次點擊時才讀乘數鍵）
  const repeat = (fn, qty) => {
    readGameSettings();
    let left = qty;
    for (const [n, key] of units()) {
      const times = Math.floor(left / n);
      if (!times) continue;
      if (key) keyEvent('keydown', key);
      try { for (let i = 0; i < times; i++) fn(); }
      finally { if (key) keyEvent('keyup', key); }
      left -= times * n;
    }
  };

  // ---------- 分配板箱／貨櫃到資源 ----------
  // 資源列 #stack-<資源> 的 Vue 元件有 addCrate／subCrate／addCon／subCon（resources.js containerItem）
  const assign = (res, id, qty) => {
    const vm = document.getElementById('stack-' + res)?.__vue__;
    const n = Math.floor(Number(qty) || 0);
    if (!vm || !n) return false;
    const name = id === 'crate' ? (n > 0 ? 'addCrate' : 'subCrate') : id === 'container' ? (n > 0 ? 'addCon' : 'subCon') : null;
    if (!name || typeof vm[name] !== 'function') return false;
    repeat(() => vm[name](res), Math.min(Math.abs(n), MAX_QTY));
    return true;
  };

  // 在每個 .trade 的 « 前面加 -10、» 後面加 +10（點擊時代按原本的 « »）
  const stepBtn = (cls, text, target) => {
    const b = document.createElement('span');
    b.setAttribute('role', 'button');
    b.className = `${cls} bs-step bs-step-${cls}`;
    b.textContent = text;
    b.title = text + '（一次 ' + STEP + ' 個）';
    b.addEventListener('click', (e) => { e.stopPropagation(); repeat(() => target.click(), STEP); });
    return b;
  };
  const addSteps = () => {
    document.querySelectorAll('[id^="stack-"] .trade:not([data-bs-step])').forEach(trade => {
      const sub = trade.querySelector(':scope > .sub:not(.bs-step)');
      const add = trade.querySelector(':scope > .add:not(.bs-step)');
      if (!sub || !add) return;
      sub.before(stepBtn('sub has-text-danger', '-' + STEP, sub));
      add.after(stepBtn('add has-text-success', '+' + STEP, add));
      trade.setAttribute('data-bs-step', '1');
    });
  };

  // ---------- 建造 ----------
  const busy = {};
  const build = async (id, qty) => {
    const type = TYPES.find(t => t.id === id);
    if (!type) throw new Error('unknown type: ' + id);
    qty = Math.floor(Math.min(Math.max(Number(qty) || 0, 0), MAX_QTY));
    const btn = btnOf(type);
    if (!btn || !isShown(btn) || qty <= 0 || busy[id]) return 0;
    busy[id] = true;
    try {
      readGameSettings();
      const before = readTotal(type);
      // 已知上限時先扣掉放不下的部分，省得白點
      if (before && before.max > 0) qty = Math.min(qty, Math.max(before.max - before.amount, 0));
      repeat(() => btn.click(), qty);
      await nextFrame();
      const after = readTotal(type);
      return before && after ? after.amount - before.amount : qty;
    } finally {
      busy[id] = false;
    }
  };

  // ---------- 介面 ----------
  const injectStyle = () => {
    if (document.getElementById(STYLE_ID)) return;
    const st = document.createElement('style');
    st.id = STYLE_ID;
    // 顏色交給遊戲主題（Bulma 的 .input／.button），只固定輸入文字為黑色以免看不見
    st.textContent = `
      #${ROW_ID} { position:relative; height:1.75rem; margin:0 0 .25rem 0; }
      #${ROW_ID} .bs-cell { position:absolute; top:0; display:flex; align-items:center; gap:.25rem; white-space:nowrap; }
      #${ROW_ID} .bs-cell.bs-hidden { display:none; }
      #${ROW_ID} input.input {
        width:4rem; height:1.5rem; min-height:0; padding:0 .3rem; font-size:.8rem; text-align:right;
        box-shadow:none; color:#000; -moz-appearance:textfield;
      }
      #${ROW_ID} input.input::placeholder { color:#555; }
      #${ROW_ID} input.input::-webkit-outer-spin-button,
      #${ROW_ID} input.input::-webkit-inner-spin-button { -webkit-appearance:none; margin:0; }
      #${ROW_ID} button.button { height:1.5rem; padding:0 .5rem; font-size:.8rem; }
      #${ROW_ID} .bs-msg { font-size:.75rem; }
      /* 分配列的 −10／+10：沿用遊戲 .sub／.add 的顏色與主題，只調字級與圓角 */
      .trade .bs-step { font-size:.75rem; margin:0 .125rem; border-radius:.375rem; }
    `;
    document.head.appendChild(st);
  };

  const buildCell = (type) => {
    const cell = document.createElement('span');
    cell.className = 'bs-cell';
    cell.dataset.type = type.id;

    const input = document.createElement('input');
    input.className = 'input is-small';
    input.type = 'number';
    input.min = '1';
    input.step = '1';
    input.placeholder = '數量';
    input.value = cfg[type.id] || '';
    const go = document.createElement('button');
    go.className = 'button is-small';
    go.textContent = '建造';
    const msg = document.createElement('span');
    msg.className = 'bs-msg';

    let msgTimer = 0;
    const run = async () => {
      const qty = Math.floor(parseFloat(input.value) || 0);
      cfg[type.id] = qty || '';
      saveCfg();
      if (qty <= 0) return;
      go.disabled = true;
      try {
        const made = await build(type.id, qty);
        msg.textContent = made > 0 ? `+${made}` : '0';
        msg.className = 'bs-msg ' + (made >= qty ? 'has-text-success' : made > 0 ? 'has-text-warning' : 'has-text-danger');
        msg.title = made >= qty ? '' : '已達上限或材料不足';
      } finally {
        go.disabled = false;
        clearTimeout(msgTimer);
        msgTimer = setTimeout(() => { msg.textContent = ''; }, 3000);
      }
    };
    go.addEventListener('click', (e) => { e.stopPropagation(); run(); });
    input.addEventListener('keydown', (e) => { e.stopPropagation(); if (e.key === 'Enter') run(); });
    input.addEventListener('change', () => { cfg[type.id] = Math.floor(parseFloat(input.value) || 0) || ''; saveCfg(); });
    ['keyup', 'click', 'mousedown'].forEach(ev => cell.addEventListener(ev, e => e.stopPropagation()));

    cell.append(input, go, msg);
    return cell;
  };

  // 把每格對齊到它的按鈕正下方；按鈕沒顯示（例如貨櫃尚未解鎖）就隱藏那格
  const layout = () => {
    const row = document.getElementById(ROW_ID);
    if (!row) return;
    const base = row.getBoundingClientRect().left;
    let anyShown = false;
    TYPES.forEach(type => {
      const cell = row.querySelector(`.bs-cell[data-type="${type.id}"]`);
      const btn = btnOf(type);
      const shown = isShown(btn);
      cell.classList.toggle('bs-hidden', !shown);
      if (shown) {
        anyShown = true;
        cell.style.left = (btn.getBoundingClientRect().left - base) + 'px';
      }
    });
    row.style.display = anyShown ? '' : 'none';
  };

  const scan = () => {
    if (document.hidden) return; // 分頁在背景時不掃描
    const head = document.getElementById('createHead');
    if (!head) return; // 存儲頁尚未解鎖或沒載入
    injectStyle();
    addSteps(); // 新解鎖的資源列、或剛出現的貨櫃欄也會補上
    let row = document.getElementById(ROW_ID);
    if (!row || row.previousElementSibling !== head) {
      if (row) row.remove();
      row = document.createElement('div');
      row.id = ROW_ID;
      TYPES.forEach(t => row.appendChild(buildCell(t)));
      head.after(row);
    }
    layout();
  };

  let raf = 0;
  const onResize = () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(layout); };
  window.addEventListener('resize', onResize);

  // ---------- 對外 API ----------
  const api = {
    version: VERSION,
    build,
    assign,
    status() {
      return TYPES.map(t => Object.assign({ id: t.id, available: isShown(btnOf(t)) }, readTotal(t) || {}));
    },
    destroy() { cleanup(); return 'removed'; },
  };

  const timers = [setInterval(scan, SCAN_MS)];
  window[GLOBAL] = { version: VERSION, timers, onResize, api };
  window.BuildStorage = api;
  scan();
  console.log(`[BuildStorage ${VERSION}] ready`, api.status());
})();

;__evoPack.ok.push("buildstorage");
} catch (e) { __evoPack.fail.push("buildstorage"); console.error('[evo-pack] buildstorage 載入失敗', e); }

// ===== autobuild.js =====
try {
// ==UserScript==
// @name         Evolve Auto Build
// @namespace    evolve-autobuild
// @version      1.3.0
// @description  自動點擊清單中的建築（例如世界對撞機的 1859 段），每個項目可設次數，每個間隔把建得起的項目各點一下。資源不足時等待、不會被加進建造佇列；成功建造才算一次。
// @match        https://pmotschmann.github.io/Evolve/*
// @grant        none
// @run-at       document-idle
// ==/UserScript==
//
// 用法
//   - Tampermonkey：直接安裝這個檔案。
//   - 或在遊戲分頁的主控台（F12 → Console）貼上整段執行。可重複執行（會先清掉舊版），方便更新。
//
// 畫面左下角會出現「自動建造」面板：
//   ＋新增  按下後點畫面上任何一個建築，就加進清單（這一下不會真的建造）。可加多個。
//   每一列  [建築名稱] [次數] [狀態] [×]：次數 = 還要成功建造幾次，留空 = 建到不能建為止；× 移除這一列。
//           開始後次數欄鎖住，每成功建造一次就減 1；停止後可以再改。
//   間隔    每隔幾毫秒跑一輪：清單裡每個建得起的項目各點一下（預設 100 = 每個項目每秒最多 10 次）。
//   開始／停止。清單與剩餘次數會記住，重新整理後再貼一次、按「開始」就接著建。
//
// 規則
//   - 每一輪依清單順序，把「現在建得起」的項目各點一下；買不起（.cna）的跳過，所以不會被加進建造佇列。
//   - 項目達到上限（.cnam）、次數用完、或建造後從畫面消失（例如世界對撞機完成）就算完成，直接從清單移除；
//     清單空了就停止。
//   - 點擊後確認數量有變化才算成功一次，避免多算。
//   - 遊戲設定若關閉「預先載入分頁內容」，項目所在的分頁沒打開時找不到建築，會跳過、等你切過去。
//   - 每秒點擊數 ≈ 建得起的項目數 × (1000 / 間隔)；清單長、又開了遊戲加速時，覺得卡就把間隔調大。
//
// 主控台 / 其他自動化可用：
//   AutoBuild.add('<建築元素 id>', 900)   // 加入或更新一個項目（執行中只能加新的）；次數 0／省略 = 不限
//   AutoBuild.remove('<建築元素 id>')
//   AutoBuild.start({ interval: 100 })    // 開始（可順便改間隔）
//   AutoBuild.stop()
//   AutoBuild.status()                     // 每個項目的 id、名稱、剩餘次數、狀態，以及最近完成移除的項目
//   AutoBuild.clear()                      // 清空清單
//   AutoBuild.destroy()                    // 移除介面
// 建築元素 id 的格式是 <頁籤>-<建築>，例如 city-farm、space-satellite。
(() => {
  'use strict';
  const VERSION = '1.3.0';
  const GLOBAL = '__evolveAutoBuild';
  const STORE_KEY = 'evolveAutoBuild';
  const PANEL_ID = 'ab-panel';
  const STYLE_ID = 'ab-style';
  const CONFIRM_MS = 1500; // 點擊後最多等多久確認數量變化，超過就當這下沒成功

  // ---------- 清掉先前載入的版本（可重複執行） ----------
  const cleanup = () => {
    const prev = window[GLOBAL];
    if (prev) {
      if (typeof prev.clear === 'function') prev.clear();
      if (prev.onPick) window.removeEventListener('click', prev.onPick, true);
      if (prev.onKey) window.removeEventListener('keydown', prev.onKey, true);
    }
    const p = document.getElementById(PANEL_ID); if (p) p.remove();
    const st = document.getElementById(STYLE_ID); if (st) st.remove();
    document.querySelectorAll('.ab-target').forEach(el => el.classList.remove('ab-target'));
    delete window[GLOBAL];
    delete window.AutoBuild;
  };
  cleanup();

  // ---------- 設定 ----------
  // items[i] = { target, name, times }；times = 還要建幾次，'' = 不限
  let cfg = { items: [], interval: 100, collapsed: false };
  try {
    const saved = JSON.parse(localStorage.getItem(STORE_KEY)) || {};
    if (!Array.isArray(saved.items) && saved.target) { // 相容 1.0（單一目標）
      saved.items = [{ target: saved.target, name: saved.targetName || '', times: saved.times || '', left: saved.left ?? null }];
    }
    const posInt = (v) => (Number(v) > 0 ? Math.floor(Number(v)) : 0);
    cfg = {
      // 1.0／1.1 有 left（剩餘）與 times（設定）兩個欄位：left 是 0 代表已完成，丟掉；有剩餘就用剩餘
      items: (saved.items || []).filter(it => it && it.target && !(Number.isFinite(it.left) && it.left <= 0)).map(it => ({
        target: String(it.target), name: it.name || '', times: posInt(it.left) || posInt(it.times) || '',
      })),
      interval: Math.max(Number(saved.interval) || 100, 20),
      collapsed: !!saved.collapsed,
    };
  } catch (e) {}
  const saveCfg = () => {
    try {
      localStorage.setItem(STORE_KEY, JSON.stringify({
        items: cfg.items.map(({ target, name, times }) => ({ target, name, times })),
        interval: cfg.interval, collapsed: cfg.collapsed,
      }));
    } catch (e) {}
  };

  // ---------- 讀畫面 ----------
  const elOf = (it) => document.getElementById(it.target);
  const clickable = (el) => el && (el.querySelector(':scope > a') || el.querySelector('a.button, a, button'));
  const titleOf = (el) => ((el && el.querySelector('.aTitle')?.textContent) || '').trim();
  const countOf = (el) => ((el && el.querySelector('.count')?.textContent) || '').trim();
  const sigOf = (el) => (el ? el.textContent : '');
  const nameOf = (it) => titleOf(elOf(it)) || it.name || it.target;
  const findItem = (target) => cfg.items.find(it => it.target === target);

  // ---------- 執行 ----------
  // 執行期狀態（不存檔）：每個項目目前的狀態文字
  const rt = new Map(); // target -> { state }
  const rtOf = (it) => { if (!rt.has(it.target)) rt.set(it.target, { state: '' }); return rt.get(it.target); };
  // pending：每個項目上一下點擊還沒確認的結果（target -> { sig, at }）
  const run = { on: false, timer: 0, pending: new Map(), built: 0, state: '閒置' };

  const finishAll = (state) => {
    run.on = false;
    clearTimeout(run.timer);
    run.pending.clear();
    run.state = state;
    saveCfg();
    render();
  };

  // 完成的項目直接從清單移除
  const doneMsgs = [];
  const retire = (it, why) => {
    const i = cfg.items.indexOf(it);
    if (i < 0) return;
    const name = nameOf(it);
    cfg.items.splice(i, 1);
    rt.delete(it.target);
    run.pending.delete(it.target);
    doneMsgs.push(`${name}${why}`);
    if (doneMsgs.length > 3) doneMsgs.shift();
    saveCfg(); rebuildList();
  };
  const markBuilt = (it) => {
    run.built++;
    if (it.times !== '') {
      it.times = Math.max(Number(it.times) - 1, 0);
      if (it.times <= 0) return retire(it, ' 完成');
    }
    saveCfg();
  };

  const allDone = () => cfg.items.length === 0;

  // 每個間隔一輪：清單裡每個現在建得起的項目各點一下
  const step = () => {
    if (!run.on) return;
    run.timer = setTimeout(step, cfg.interval);
    const now = performance.now();

    // 1. 確認上一輪各項目的點擊結果
    cfg.items.slice().forEach(it => {
      const p = run.pending.get(it.target);
      if (!p) return;
      const el = elOf(it);
      if (!el) { run.pending.delete(it.target); run.built++; retire(it, ' 完成（已消失）'); } // 建完後消失（例如世界對撞機完成）
      else if (sigOf(el) !== p.sig) { run.pending.delete(it.target); markBuilt(it); }
      else if (now - p.at > CONFIRM_MS) run.pending.delete(it.target); // 沒建成，下一輪重試
    });

    // 2. 已達上限的移除
    cfg.items.slice().forEach(it => { const el = elOf(it); if (el && el.classList.contains('cnam')) retire(it, ' 已達上限'); });
    if (allDone()) return finishAll(`全部完成，本次建了 ${run.built}`);

    // 3. 這一輪：每個建得起、而且上一下已確認的項目各點一下
    const clicked = [];
    cfg.items.forEach(it => {
      const r = rtOf(it);
      if (run.pending.has(it.target)) return; // 上一下還在等畫面更新
      const el = elOf(it);
      if (!el) { r.state = '找不到（切到它的頁籤）'; return; }
      if (el.classList.contains('cna')) { r.state = '等待資源'; return; }
      const a = clickable(el);
      if (!a) { r.state = '找不到按鈕'; return; }
      run.pending.set(it.target, { sig: sigOf(el), at: now });
      r.state = '建造中';
      a.click();
      clicked.push(nameOf(it));
    });
    run.state = clicked.length ? '這一輪點了：' + clicked.join('、') : (run.pending.size ? '建造中' : '等待資源');
    render();
  };

  const add = (target, times) => {
    if (!target) return null;
    target = String(target);
    const n = Math.floor(Number(times) || 0);
    let it = findItem(target);
    if (!it) { it = { target, name: '', times: '' }; cfg.items.push(it); }
    if (!run.on || !findItem(target)) it.times = n > 0 ? n : ''; // 執行中不改已在清單裡的次數
    it.name = titleOf(elOf(it)) || it.name;
    rt.set(target, { state: '' });
    saveCfg(); rebuildList();
    return it;
  };
  const remove = (target) => {
    cfg.items = cfg.items.filter(it => it.target !== target);
    rt.delete(target);
    run.pending.delete(target);
    saveCfg(); rebuildList();
    if (run.on && (!cfg.items.length || allDone())) finishAll(`已停止，本次建了 ${run.built}`);
    return status();
  };

  const start = (opt = {}) => {
    if ('interval' in opt) cfg.interval = Math.max(Number(opt.interval) || 100, 20);
    if (opt.target) add(opt.target, opt.times); // 相容 1.0 的 start({target, times})
    if (!cfg.items.length) { run.state = '請先按「＋新增」加入建築'; render(); return status(); }
    if (document.activeElement && ui.list && ui.list.contains(document.activeElement)) document.activeElement.blur(); // 先套用正在輸入的次數
    cfg.items.forEach(it => {
      const el = elOf(it); if (el && titleOf(el)) it.name = titleOf(el);
      rt.set(it.target, { state: '' });
    });
    picking = false;
    doneMsgs.length = 0;
    saveCfg();
    clearTimeout(run.timer);
    run.on = true; run.pending.clear(); run.built = 0; run.state = '建造中';
    syncInputs(); rebuildList();
    step();
    return status();
  };
  const stop = () => {
    if (run.on) finishAll(`已停止，本次建了 ${run.built}`);
    return status();
  };
  const clear = () => { stop(); cfg.items = []; rt.clear(); saveCfg(); rebuildList(); return status(); };
  const status = () => ({
    running: run.on,
    interval: cfg.interval,
    builtThisRun: run.built,
    state: run.state,
    finished: doneMsgs.slice(),
    items: cfg.items.map(it => ({
      target: it.target, name: nameOf(it), count: countOf(elOf(it)) || null,
      times: it.times === '' ? null : it.times, state: rtOf(it).state,
    })),
  });

  // ---------- 選取目標 ----------
  let picking = false;
  const onPick = (e) => {
    if (!picking) return;
    const panel = document.getElementById(PANEL_ID);
    if (panel && panel.contains(e.target)) return;
    const el = e.target.closest && e.target.closest('.action[id]');
    e.preventDefault(); e.stopPropagation(); e.stopImmediatePropagation(); // 這一下不要真的建造
    if (!el) return; // 點到不是建築的地方，繼續等
    picking = false;
    if (!findItem(el.id)) add(el.id, 0);
    else render();
  };
  const onKey = (e) => { if (picking && e.key === 'Escape') { picking = false; render(); } };
  window.addEventListener('click', onPick, true);
  window.addEventListener('keydown', onKey, true);

  // ---------- 介面 ----------
  const injectStyle = () => {
    if (document.getElementById(STYLE_ID)) return;
    const st = document.createElement('style');
    st.id = STYLE_ID;
    st.textContent = `
      #${PANEL_ID} { position:fixed; left:12px; bottom:24px; z-index:9999; font-size:12px; line-height:1.4;
        border:1px solid #6b7c93; border-radius:6px; padding:6px 8px; max-width:calc(100vw - 24px);
        max-height:60vh; overflow:auto; box-shadow:0 2px 8px rgba(0,0,0,.35); }
      #${PANEL_ID} .ab-head { display:flex; align-items:center; gap:6px; font-weight:bold; }
      #${PANEL_ID} .ab-head .ab-min { margin-left:auto; cursor:pointer; padding:0 4px; opacity:.7; }
      #${PANEL_ID}.ab-collapsed .ab-body { display:none; }
      #${PANEL_ID} .ab-row { display:flex; align-items:center; gap:4px; margin-top:4px; flex-wrap:wrap; }
      #${PANEL_ID} .ab-list { display:grid; grid-template-columns:auto auto auto auto; gap:3px 6px; align-items:center; margin-top:4px; }
      #${PANEL_ID} .ab-list:empty { display:none; }
      #${PANEL_ID} .ab-name { max-width:11rem; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
      #${PANEL_ID} .ab-st { opacity:.85; white-space:nowrap; min-width:7rem; }
      #${PANEL_ID} input.input:disabled { opacity:.75; cursor:not-allowed; }
      #${PANEL_ID} .ab-donemsg { opacity:.65; }
      #${PANEL_ID} .ab-donemsg:empty { display:none; }
      #${PANEL_ID} .ab-del { cursor:pointer; opacity:.6; padding:0 4px; }
      #${PANEL_ID} .ab-del:hover { opacity:1; }
      #${PANEL_ID} input.input { width:4.5rem; height:1.5rem; min-height:0; padding:0 .3rem; font-size:12px;
        text-align:right; box-shadow:none; color:#000; -moz-appearance:textfield; }
      #${PANEL_ID} input.input::placeholder { color:#777; }
      #${PANEL_ID} input.input::-webkit-outer-spin-button,
      #${PANEL_ID} input.input::-webkit-inner-spin-button { -webkit-appearance:none; margin:0; }
      #${PANEL_ID} button.button { height:1.5rem; padding:0 .5rem; font-size:12px; }
      #${PANEL_ID} .ab-status { margin-top:4px; opacity:.9; }
      #${PANEL_ID}.ab-picking { outline:2px dashed #f0ad4e; }
      .ab-target { outline:2px solid #2e7d32 !important; outline-offset:-2px; }
    `;
    document.head.appendChild(st);
  };

  const ui = {};
  const buildPanel = () => {
    const p = document.createElement('div');
    p.id = PANEL_ID;
    const bodyBg = getComputedStyle(document.body).backgroundColor;
    p.style.background = bodyBg && bodyBg !== 'rgba(0, 0, 0, 0)' ? bodyBg : '#222';
    p.style.color = getComputedStyle(document.body).color || '#fff';
    p.innerHTML = `
      <div class="ab-head"><span>自動建造</span><span class="ab-dot"></span><span class="ab-min" title="收合／展開">–</span></div>
      <div class="ab-body">
        <div class="ab-list"></div>
        <div class="ab-row">
          <button type="button" class="button is-small ab-pick" title="按下後點畫面上任一個建築，加進清單">＋新增</button>
          間隔 <input class="input is-small ab-interval" type="number" min="20" step="10" title="每隔幾毫秒，清單裡建得起的項目各點一下">ms
          <button type="button" class="button is-small ab-go"></button>
        </div>
        <div class="ab-status"></div>
        <div class="ab-status ab-donemsg"></div>
      </div>`;
    ui.panel = p;
    ui.dot = p.querySelector('.ab-dot');
    ui.list = p.querySelector('.ab-list');
    ui.pick = p.querySelector('.ab-pick');
    ui.interval = p.querySelector('.ab-interval');
    ui.go = p.querySelector('.ab-go');
    ui.status = p.querySelector('.ab-status');
    ui.done = p.querySelector('.ab-donemsg');
    ui.rows = new Map(); // target -> { name, st }

    p.querySelector('.ab-min').addEventListener('click', () => {
      p.classList.toggle('ab-collapsed');
      cfg.collapsed = p.classList.contains('ab-collapsed'); saveCfg();
    });
    if (cfg.collapsed) p.classList.add('ab-collapsed');
    ui.pick.addEventListener('click', (e) => { e.stopPropagation(); picking = !picking; render(); });
    ui.interval.addEventListener('change', () => {
      cfg.interval = Math.max(Math.floor(parseFloat(ui.interval.value) || 100), 20);
      saveCfg(); syncInputs();
    });
    ui.go.addEventListener('click', (e) => { e.stopPropagation(); run.on ? stop() : start(); });
    // 輸入時不要觸發遊戲快捷鍵
    ['keydown', 'keyup', 'mousedown'].forEach(ev => p.addEventListener(ev, e => e.stopPropagation()));
    return p;
  };

  // 清單結構（新增／移除）改變時才重建，平常只更新文字，避免打字時失去焦點
  const rebuildList = () => {
    if (!ui.list) return;
    ui.list.textContent = '';
    ui.rows.clear();
    cfg.items.forEach(it => {
      const name = document.createElement('span'); name.className = 'ab-name';
      const times = document.createElement('input');
      times.className = 'input is-small'; times.type = 'number'; times.min = '1'; times.step = '1';
      times.placeholder = '不限'; times.title = '還要成功建造幾次；留空 = 建到不能建為止。開始後鎖住，每建一次減 1';
      times.value = it.times || '';
      const commit = () => {
        if (run.on) return;
        const n = Math.floor(parseFloat(times.value) || 0);
        it.times = n > 0 ? n : '';
        saveCfg(); render();
      };
      times.addEventListener('change', commit);
      times.addEventListener('keydown', e => { if (e.key === 'Enter') times.blur(); });
      const st = document.createElement('span'); st.className = 'ab-st';
      const del = document.createElement('span'); del.className = 'ab-del'; del.textContent = '×'; del.title = '從清單移除';
      del.addEventListener('click', (e) => { e.stopPropagation(); remove(it.target); });
      ui.list.append(name, times, st, del);
      ui.rows.set(it.target, { name, st, times });
    });
    render();
  };

  const syncInputs = () => {
    if (ui.interval && document.activeElement !== ui.interval) ui.interval.value = cfg.interval;
  };

  const highlighted = new Set();
  const render = () => {
    if (!ui.panel) return;
    // 執行中或選取中時，把清單裡的建築加上綠框
    const want = new Set();
    if (run.on || picking) cfg.items.forEach(it => { const el = elOf(it); if (el) want.add(el); });
    highlighted.forEach(el => { if (!want.has(el)) { el.classList.remove('ab-target'); highlighted.delete(el); } });
    want.forEach(el => { el.classList.add('ab-target'); highlighted.add(el); });

    cfg.items.forEach(it => {
      const row = ui.rows.get(it.target); if (!row) return;
      row.name.textContent = nameOf(it);
      row.name.title = it.target;
      row.times.disabled = run.on;
      if (run.on || document.activeElement !== row.times) row.times.value = it.times || '';
      const parts = [];
      const cnt = countOf(elOf(it));
      if (cnt) parts.push('目前 ' + cnt);
      if (run.on && rtOf(it).state) parts.push(rtOf(it).state);
      row.st.textContent = parts.join(' · ');
    });

    ui.pick.textContent = picking ? '點一個建築…（Esc 取消）' : '＋新增';
    ui.panel.classList.toggle('ab-picking', picking);
    ui.go.textContent = run.on ? '停止' : '開始';
    ui.go.className = 'button is-small ab-go ' + (run.on ? 'is-danger' : 'is-success');
    ui.dot.textContent = run.on ? '● ON' : '';
    ui.dot.style.color = '#4caf50';
    let s = run.state;
    if (!cfg.items.length && !run.on && !doneMsgs.length) s = '按「＋新增」再點畫面上的建築，加進清單';
    ui.status.textContent = s;
    ui.done.textContent = doneMsgs.length ? '已移除：' + doneMsgs.join('、') : '';
  };

  const mount = () => {
    if (document.getElementById(PANEL_ID) || !document.body) return;
    injectStyle();
    document.body.appendChild(buildPanel());
    syncInputs();
    rebuildList();
  };

  // 沒在跑的時候也定期更新面板（目前數量、名稱）
  const refresh = () => {
    if (document.hidden) return;
    mount();
    if (!run.on) {
      let changed = false;
      cfg.items.forEach(it => { const t = titleOf(elOf(it)); if (t && it.name !== t) { it.name = t; changed = true; } });
      if (changed) saveCfg();
      render();
    }
  };
  const refreshTimer = setInterval(refresh, 1000);

  const api = { version: VERSION, add, remove, start, stop, status, clear, destroy() { stop(); cleanup(); return 'removed'; } };
  window[GLOBAL] = {
    version: VERSION, api, onPick, onKey,
    clear() { clearInterval(refreshTimer); clearTimeout(run.timer); run.on = false; },
  };
  window.AutoBuild = api;
  mount();
  console.log(`[AutoBuild ${VERSION}] ready`, status());
})();

;__evoPack.ok.push("autobuild");
} catch (e) { __evoPack.fail.push("autobuild"); console.error('[evo-pack] autobuild 載入失敗', e); }

// ===== novo.js =====
try {
// 選用：單獨的自動組裝基因（novo，不需要 evo.min.js）。從 gene.js 拆出來，可和 gene.js（自動定序）各自使用。
// 用法：把整段當作 javascript_tool 的程式碼執行一次（可重複執行），然後
//   await EVONOVO.start({minCap:200000, minRate:0, keep:0})
//   EVONOVO.status()   EVONOVO.stop()
// 執行完 script 後，畫面右下角會出現「組裝基因：OFF」按鈕，點一下就用預設值（或上次 start 的參數）開始，再點一下停止。
// 規則：知識上限 ≥ minCap、知識速率 > minRate、沒有研究在排隊，而且花掉 200K 後仍 ≥ keep 才按一次「組裝基因」。
(() => {
  const q = s => document.querySelector(s), qa = s => [...document.querySelectorAll(s)];
  const W = ms => new Promise(r => setTimeout(r, ms));
  const parse = t => { t = (t || '').trim(); const m = parseFloat(t.replace(/,/g, '')); return /K/.test(t) ? m * 1e3 : /M/.test(t) ? m * 1e6 : /G|B/.test(t) ? m * 1e9 : m || 0; };
  const kn = () => parse((q('#cntKnowledge')?.textContent || '').split('/')[0]);
  const kcap = () => parse((q('#cntKnowledge')?.textContent || '').split('/')[1]);
  const krate = () => parseFloat(q('#incKnowledge')?.textContent) || 0;
  const save = () => { try { return JSON.parse(LZString.decompressFromUTF16(localStorage.getItem('evolved'))); } catch (e) { return null; } };
  const rqLen = () => save()?.r_queue?.queue?.length || 0;
  // 切到 A.R.P.A. → 基因（主頁籤 5、子頁籤 1）拿元件，再切回原本的頁籤
  const grab = async () => {
    const main = qa('#mainTabs > .tabs li a'), back = qa('#mainTabs > .tabs li').findIndex(li => li.classList.contains('is-active'));
    main[5]?.click(); await W(400);
    qa('#apra > .tabs li a')[1]?.click() || qa('#apra .tabs li a')[1]?.click(); await W(400);
    const vm = q('#arpaSequence')?.__vue__;
    main[back >= 0 ? back : 1]?.click(); await W(300);
    return vm;
  };
  const NOVO_COST = 200000;
  const G = window.EVONOVO || (window.EVONOVO = {});
  if (G.timer) clearInterval(G.timer);
  G.timer = null;
  G.last = 'stopped';
  G.stats = G.stats || { novo: 0 };
  G.start = async (opt = {}) => {
    if (G.timer) clearInterval(G.timer);
    G.timer = null;
    const o = G.o = { every: 2, minCap: 200000, minRate: 0, keep: 0, ...opt };
    // 還沒解鎖基因定序（新一局初期）：每 10 秒看一次存檔，解鎖後自動接上，不切頁籤
    if (!save()?.arpa?.sequence) {
      G.last = '等待解鎖基因定序';
      G.timer = setInterval(() => { if (save()?.arpa?.sequence) { clearInterval(G.timer); G.timer = null; G.start(opt); } }, 10000);
      G.chip();
      return 'novo: 基因定序尚未解鎖，解鎖後自動開始';
    }
    const vm = await grab();
    if (!vm || typeof vm.novo !== 'function') return 'novo: 找不到組裝基因（novo）元件';
    let tick = 0, rq = 0;
    G.timer = setInterval(() => {
      try {
        if (tick++ % 3 === 0) rq = rqLen();
        const k = kn(), c = kcap();
        let why;
        if (rq) why = '研究排隊中';
        else if (c < o.minCap) why = `上限 ${Math.round(c / 1e3)}K < ${o.minCap / 1e3}K`;
        else if (krate() <= o.minRate) why = '知識速率 ≤ ' + o.minRate;
        else if (k >= NOVO_COST && k - NOVO_COST >= o.keep) { vm.novo(); G.stats.novo++; why = '組裝 +1'; }
        else why = `知識 ${Math.round(k / 1e3)}K`;
        G.last = `${why} | 已組裝 ${G.stats.novo}`;
      } catch (e) { G.last = 'error ' + e.message; }
    }, o.every * 1000);
    G.chip();
    return 'novo started ' + JSON.stringify(o);
  };
  G.stop = () => { if (G.timer) clearInterval(G.timer); G.timer = null; G.last = 'stopped'; G.chip(); return 'novo stopped'; };
  G.status = () => `${G.timer ? 'running' : 'stopped'} | ${G.last}`;
  G.chip = () => {
    let b = q('#evoNovoChip');
    if (!b) {
      b = document.createElement('button'); b.id = 'evoNovoChip'; b.type = 'button';
      b.style.cssText = 'position:fixed;right:12px;z-index:9999;cursor:pointer;border:1px solid #6b7c93;border-radius:4px;padding:2px 8px;font-size:12px;color:#fff;max-width:60vw;white-space:nowrap;overflow:hidden;text-overflow:ellipsis';
      document.body.appendChild(b);
    }
    b.onclick = () => G.timer ? G.stop() : G.start(G.o || {});
    if (!G.chipTimer) G.chipTimer = setInterval(() => G.chip(), 2000);
    b.style.background = G.timer ? '#2e7d32' : '#555';
    b.textContent = `組裝基因：${G.timer ? 'ON' : 'OFF'}　${G.timer ? G.last : ''}`;
    // 疊在 gene.js 的定序按鈕、evo 面板之上，不互相蓋住
    b.style.bottom = (24 + (q('#evoPanel') ? 40 : 0) + (q('#evoGeneChip') ? 28 : 0)) + 'px';
    b.title = G.last;
  };
  G.chip(); // 載入後就顯示按鈕（OFF），不必先在主控台呼叫 start()
  return 'EVONOVO ready';
})();

;__evoPack.ok.push("novo");
} catch (e) { __evoPack.fail.push("novo"); console.error('[evo-pack] novo 載入失敗', e); }

// ===== weather.js =====
try {
// ==UserScript==
// @name         Evolve Weather Control
// @namespace    evolve-weather
// @version      1.2.0
// @description  在頂部列的天氣圖示旁加上「天空／氣溫／風」選單，每天自動把天氣設回你選的狀態（遊戲本身沒有這個功能，屬於修改）。
// @match        https://pmotschmann.github.io/Evolve/*
// @grant        none
// @run-at       document-idle
// ==/UserScript==
//
// 注意：遊戲原本沒有控制天氣的機制，這支腳本是直接改遊戲狀態（calendar.weather／temp／wind），屬於作弊性質，
// 改過的天氣會跟著存檔保存。
//
// 用法
//   - Tampermonkey：直接安裝這個檔案。
//   - 或在遊戲分頁的主控台（F12 → Console）貼上整段執行。可重複執行（會先清掉舊版），方便更新。
//
// 頂部列天氣圖示旁會多出三個選單，選「自然」就是不控制、照遊戲隨機：
//   天空：自然／晴／陰／雨      氣溫：自然／寒冷／正常／炎熱      風：自然／無風／有風
//   「季節限制」勾選時（預設），照遊戲的規則：夏天不會「轉為」寒冷、冬天不會「轉為」炎熱（已經是寒冷則可延續過夏天）。
//
// 做法：攔截遊戲寫入 calendar.weather／temp／wind 的那一刻，直接換成設定值，所以遊戲同一步計算的
// 連續天數（寒冷 city.cold、炎熱 city.hot、晴天 city.sun）會照設定累積，例如「酷寒」特質的加成會一直疊上去。
// 「熱浪」「寒流」等隨機事件會直接把連續天數歸零（events.js），所以也攔截 city.cold／hot／sun：
// 天氣正被鎖定成寒冷／炎熱／晴天時，忽略把對應連續天數歸零的寫入（事件訊息仍會出現在日誌，但天氣與天數都不受影響）。
//
// 主控台 / 其他自動化可用：
//   EvoWeather.set({sky:'sunny', temp:'normal', wind:'calm'})   // null 或 'auto' = 不控制
//   EvoWeather.set({legal:false})                               // 關閉季節限制
//   EvoWeather.get()       // 目前設定與實際天氣
//   EvoWeather.destroy()   // 移除介面、停止控制
//
// 天氣的影響（依原始碼 main.js，一般種族；部分種族特質會改變）：
//   士氣：晴天且（無風且不熱，或有風且炎熱）+2；雨 −2；雷雨（雨＋有風、不冷）−5；下雪（雨＋寒冷）0
//   農業：寒冷 ×0.85（下雪 ×0.7）；晴天 ×1.1
//   → 一般建議：晴／正常／無風（士氣 +2、農業 ×1.1）
//   → 極地類（雪怪等，有「酷寒」）：雨／寒冷（下雪），連續寒冷天數會讓全體產量持續上升，下雪糧食也有加成
(() => {
  'use strict';
  const VERSION = '1.2.0';
  const GLOBAL = '__evolveWeather';
  const STORE_KEY = 'evolveWeather';
  const STYLE_ID = 'ew-style';
  const BOX_ID = 'ew-box';
  const TICK_MS = 1000; // 只負責掛上攔截、套用剛改的設定；平常的改寫在攔截器裡即時完成
  const KEYS = { weather: 'sky', temp: 'temp', wind: 'wind' }; // calendar 欄位 → 設定欄位

  const SKY = { rain: 0, cloudy: 1, sunny: 2 };
  const TEMP = { cold: 0, normal: 1, hot: 2 };
  const WIND = { calm: 0, windy: 1 };
  const LABELS = {
    sky: [['auto', '天空：自然'], ['sunny', '晴'], ['cloudy', '陰'], ['rain', '雨']],
    temp: [['auto', '氣溫：自然'], ['cold', '寒冷'], ['normal', '正常'], ['hot', '炎熱']],
    wind: [['auto', '風：自然'], ['calm', '無風'], ['windy', '有風']],
  };

  // ---------- 清掉先前載入的版本（可重複執行） ----------
  const cleanup = () => {
    const prev = window[GLOBAL];
    if (prev) {
      (prev.timers || []).forEach(t => clearInterval(t));
      if (typeof prev.unhook === 'function') prev.unhook();
    }
    const box = document.getElementById(BOX_ID); if (box) box.remove();
    const st = document.getElementById(STYLE_ID); if (st) st.remove();
    delete window[GLOBAL];
    delete window.EvoWeather;
  };
  cleanup();

  // ---------- 設定 ----------
  let cfg = { sky: 'auto', temp: 'auto', wind: 'auto', legal: true };
  try { Object.assign(cfg, JSON.parse(localStorage.getItem(STORE_KEY)) || {}); } catch (e) {}
  const saveCfg = () => { try { localStorage.setItem(STORE_KEY, JSON.stringify(cfg)); } catch (e) {} };

  // ---------- 取得遊戲狀態：頂部列的 Vue 元件直接綁著 global.city 與 global.race ----------
  const state = () => {
    const vm = document.getElementById('topBar')?.__vue__;
    const city = vm?.$data?.city;
    return city && city.calendar ? { city, cal: city.calendar, race: vm.$data.race || {} } : null;
  };

  // 遊戲本身的氣溫限制（main.js 每日天氣計算）；季節 0 春、1 夏、2 秋、3 冬
  // 規則只限制「轉為」寒冷／炎熱，已經是寒冷／炎熱的可以延續
  const legalTemp = (t, city, cur) => {
    const season = city.calendar.season;
    const ptrait = city.ptrait || [];
    if (t === 0 && cur !== 0) {
      if (season === 1) return 1;
      if (city.biome === 'hellscape' && !ptrait.includes('permafrost')) return 1;
      if (city.biome === 'eden' && season !== 3) return 1;
    }
    if (t === 2 && cur !== 2) {
      if (season === 3) return 1;
      if (city.biome === 'eden' && season !== 1) return 1;
    }
    return t;
  };

  // 依設定決定某個欄位最後要寫入的值；v 是遊戲想寫入的值，cur 是目前的值
  const MAPS = { sky: SKY, temp: TEMP, wind: WIND };
  const forced = (key, v, cur, s) => {
    if (!s || s.race.cataclysm || s.race.orbit_decayed || v === -1) return v; // 這兩種挑戰天氣固定，不動
    const c = cfg[KEYS[key]];
    const map = MAPS[KEYS[key]];
    if (!(c in map)) return v; // 自然
    const want = map[c];
    return key === 'temp' && cfg.legal ? legalTemp(want, s.city, cur) : want;
  };

  // ---------- 攔截：遊戲一寫入天氣就換成設定值 ----------
  // calendar 已被 Vue 轉成 getter/setter；包一層 setter，保留 Vue 原本的 getter/setter 以維持畫面更新
  const hooked = []; // { obj, key, desc }
  // 在 obj 的 keys 外包一層 setter：寫入值先經過 transform(key, 新值, 目前值) 再交給原本的 setter
  const hookObj = (obj, keys, transform) => {
    if (!obj || Object.prototype.hasOwnProperty.call(obj, '__ewHooked')) return;
    keys.forEach(key => {
      const desc = Object.getOwnPropertyDescriptor(obj, key);
      if (!desc || desc.configurable === false) return;
      let store = desc.value;
      const get = desc.get ? () => desc.get.call(obj) : () => store;
      const set = desc.set ? (v) => desc.set.call(obj, v) : (v) => { store = v; };
      Object.defineProperty(obj, key, {
        configurable: true,
        enumerable: true,
        get,
        set(v) { set(transform(key, v, get())); },
      });
      hooked.push({ obj, key, desc, get });
    });
    Object.defineProperty(obj, '__ewHooked', { value: true, configurable: true, enumerable: false });
  };

  // 連續天數：天氣正被鎖定成對應狀態時，不讓事件把天數歸零
  const STREAKS = {
    cold: (cal) => cfg.temp === 'cold' && cal.temp === 0,
    hot: (cal) => cfg.temp === 'hot' && cal.temp === 2,
    sun: (cal) => cfg.sky === 'sunny' && cal.weather === 2,
  };
  const guardStreak = (key, v, cur) => {
    const s = state();
    if (!s || s.race.cataclysm || s.race.orbit_decayed) return v;
    return v === 0 && cur > 0 && STREAKS[key](s.cal) ? cur : v;
  };

  const install = (s) => {
    hookObj(s.cal, Object.keys(KEYS), (key, v, cur) => forced(key, v, cur, state()));
    hookObj(s.city, Object.keys(STREAKS), guardStreak);
  };
  const unhook = () => {
    const objs = new Set();
    hooked.splice(0).forEach(({ obj, key, desc, get }) => {
      const now = get();
      Object.defineProperty(obj, key, desc);
      if (!desc.get) obj[key] = now; // 一般屬性：寫回目前的值
      objs.add(obj);
    });
    objs.forEach(obj => { delete obj.__ewHooked; });
  };

  // 讓圖示立即反映（同 seasons.js setWeather）
  const refreshIcons = (cal) => {
    const w = document.getElementById('weather');
    const t = document.getElementById('temp');
    if (t) {
      t.classList.remove('wi-thermometer', 'wi-thermometer-exterior');
      if (cal.temp === 0) t.classList.add('wi-thermometer-exterior');
      else if (cal.temp === 2) t.classList.add('wi-thermometer');
    }
    if (w) {
      w.classList.remove('wi-day-sunny', 'wi-day-windy', 'wi-cloud', 'wi-cloudy-gusts', 'wi-rain', 'wi-storm-showers', 'wi-snow', 'wi-snow-wind');
      const calm = cal.wind === 0;
      let c = null;
      if (cal.weather === 0) c = cal.temp === 0 ? (calm ? 'wi-snow' : 'wi-snow-wind') : (calm ? 'wi-rain' : 'wi-storm-showers');
      else if (cal.weather === 1) c = calm ? 'wi-cloud' : 'wi-cloudy-gusts';
      else if (cal.weather === 2) c = calm ? 'wi-day-sunny' : 'wi-day-windy';
      if (c) w.classList.add(c);
    }
  };

  // ---------- 套用 ----------
  // 掛上攔截，並把目前的天氣立即改成設定值（設定剛改、或剛載入時）
  const apply = () => {
    const s = state();
    if (!s) return false;
    const { cal } = s;
    install(s); // calendar／city 物件換掉（例如重置）時會重新掛上
    let changed = false;
    Object.keys(KEYS).forEach(key => {
      const cur = cal[key];
      const v = forced(key, cur, cur, s);
      if (v !== cur) { cal[key] = v; changed = true; }
    });
    if (changed) refreshIcons(cal);
    return changed;
  };

  // ---------- 介面 ----------
  const injectStyle = () => {
    if (document.getElementById(STYLE_ID)) return;
    const st = document.createElement('style');
    st.id = STYLE_ID;
    // 顏色跟著頂部列（currentColor）；下拉清單本身由系統繪製，固定黑字避免看不見
    st.textContent = `
      #${BOX_ID} { display:inline-flex; align-items:center; gap:.25rem; margin-left:.5rem; vertical-align:middle; font-size:.75rem; }
      #${BOX_ID} select {
        font-size:.75rem; height:1.3rem; padding:0 .15rem; border-radius:3px; cursor:pointer;
        color:inherit; background:transparent; border:1px solid currentColor; opacity:.85;
      }
      #${BOX_ID} select.ew-on { opacity:1; font-weight:bold; }
      #${BOX_ID} select option { color:#000; background:#fff; }
      #${BOX_ID} label { display:inline-flex; align-items:center; gap:.15rem; cursor:pointer; opacity:.85; white-space:nowrap; }
      @media (max-width: 768px) { #${BOX_ID} { display:flex; flex-wrap:wrap; margin:.2rem 0 0 0; } }
    `;
    document.head.appendChild(st);
  };

  const buildBox = () => {
    const box = document.createElement('span');
    box.id = BOX_ID;
    box.title = '天氣控制（非遊戲內建功能）';
    ['sky', 'temp', 'wind'].forEach(key => {
      const sel = document.createElement('select');
      sel.dataset.key = key;
      LABELS[key].forEach(([v, text]) => {
        const o = document.createElement('option');
        o.value = v; o.textContent = text;
        sel.appendChild(o);
      });
      sel.addEventListener('change', () => api.set({ [key]: sel.value }));
      box.appendChild(sel);
    });
    const lab = document.createElement('label');
    lab.title = '不設出遊戲本身不可能的組合（例如夏天寒冷、冬天炎熱）';
    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.addEventListener('change', () => api.set({ legal: cb.checked }));
    lab.append(cb, document.createTextNode('季節限制'));
    box.appendChild(lab);
    ['keydown', 'keyup', 'click', 'mousedown'].forEach(ev => box.addEventListener(ev, e => e.stopPropagation()));
    return box;
  };

  const refreshBox = () => {
    const box = document.getElementById(BOX_ID);
    if (!box) return;
    box.querySelectorAll('select').forEach(sel => {
      const v = cfg[sel.dataset.key];
      sel.value = LABELS[sel.dataset.key].some(([k]) => k === v) ? v : 'auto';
      sel.classList.toggle('ew-on', sel.value !== 'auto');
    });
    box.querySelector('input[type=checkbox]').checked = !!cfg.legal;
  };

  const mount = () => {
    if (document.getElementById(BOX_ID)) return;
    const anchor = document.getElementById('temp')?.closest('.b-tooltip, span') || document.querySelector('#topBar .calendar');
    if (!anchor) return;
    injectStyle();
    anchor.after(buildBox());
    refreshBox();
  };

  const tick = () => { mount(); apply(); };

  // ---------- 對外 API ----------
  const norm = (map, v) => (v == null || v === 'auto' ? 'auto' : (v in map ? v : undefined));
  const api = {
    version: VERSION,
    set(opt = {}) {
      if ('sky' in opt) { const v = norm(SKY, opt.sky); if (v) cfg.sky = v; }
      if ('temp' in opt) { const v = norm(TEMP, opt.temp); if (v) cfg.temp = v; }
      if ('wind' in opt) { const v = norm(WIND, opt.wind); if (v) cfg.wind = v; }
      if ('legal' in opt) cfg.legal = !!opt.legal;
      saveCfg(); refreshBox(); apply();
      return api.get();
    },
    get() {
      const s = state();
      const cal = s ? s.cal : {};
      const name = (map, n) => Object.keys(map).find(k => map[k] === n) || n;
      return {
        settings: Object.assign({}, cfg),
        now: s ? { sky: name(SKY, cal.weather), temp: name(TEMP, cal.temp), wind: name(WIND, cal.wind), season: cal.season } : 'game not ready',
      };
    },
    destroy() { cleanup(); return 'removed'; },
  };

  const timers = [setInterval(tick, TICK_MS)];
  window[GLOBAL] = { version: VERSION, timers, api, unhook };
  window.EvoWeather = api;
  tick();
  console.log(`[EvoWeather ${VERSION}] ready`, api.get());
})();

;__evoPack.ok.push("weather");
} catch (e) { __evoPack.fail.push("weather"); console.error('[evo-pack] weather 載入失敗', e); }

console.info('[evo-pack] ✓ ' + __evoPack.ok.join(', ') + (__evoPack.fail.length ? '  ✗ ' + __evoPack.fail.join(', ') : '') + '  (main@facbad8)');
}
