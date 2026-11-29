/* マスキング読書 — ビルド不要の素の JavaScript */
'use strict';

const STORE_KEY = 'maskread.v1';
const FONT_MIN = 14, FONT_MAX = 28;
const DENSITY_LABEL = { 1: '少なめ', 2: '普通', 3: '多め' };

/* ───────── 保存データ ─────────
  settings: { writing: 'vertical'|'horizontal', density: 1|2|3, fontSize: px }
  works[slug]: {
    pos: 段落ID（読書位置）,
    revealed: { maskId: lv },              めくった状態（読み直しで消える）
    grades:   { maskId: { r: 1|0, lv, t } } 自己採点（最後に押したもの。読み直しでは消えない）
  }
*/
const store = loadStore();

function loadStore() {
  let s = null;
  try { s = JSON.parse(localStorage.getItem(STORE_KEY)); } catch (e) { /* 読めなければ初期値 */ }
  s = s && typeof s === 'object' ? s : {};
  s.settings = Object.assign({ writing: 'vertical', density: 2, fontSize: 18 }, s.settings);
  s.works = s.works || {};
  return s;
}
let saveTimer = 0;
function save(now) {
  clearTimeout(saveTimer);
  const write = () => {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(store)); }
    catch (e) { toast('保存に失敗しました'); }
  };
  if (now) write(); else saveTimer = setTimeout(write, 200);
}
function workState(slug) {
  const w = store.works[slug] || (store.works[slug] = {});
  w.revealed = w.revealed || {};
  w.grades = w.grades || {};
  return w;
}

/* ───────── データ取得 ───────── */
const cache = {};
async function getJSON(path) {
  if (!cache[path]) {
    cache[path] = fetch(path).then(r => {
      if (!r.ok) throw new Error(`${path}: ${r.status}`);
      return r.json();
    }).catch(e => { delete cache[path]; throw e; });
  }
  return cache[path];
}
const getIndex = () => getJSON('works/index.json');
const getWork = slug => getJSON(`works/${encodeURIComponent(slug)}.json`);
const KIND_LABEL = { echo: '前後の語', infer: '推理', idiom: '慣用句' };

/* 作品の現在のマスク一覧（id → {lv, k}）。マスクを作り直して消えた語の記録は集計から外すために使う */
function maskMap(work) {
  const m = new Map();
  for (const p of work.paragraphs) for (const x of p.masks || []) m.set(x.id, x);
  return m;
}
/* 現存するマスクの採点だけを、現在のレベル・種類つきで返す */
function liveGrades(work, st) {
  const mm = maskMap(work);
  return Object.entries(st.grades).filter(([id]) => mm.has(id))
    .map(([id, g]) => ({ id, r: g.r, lv: mm.get(id).lv, k: mm.get(id).k }));
}

/* ───────── 小物 ───────── */
const $ = sel => document.querySelector(sel);
const view = $('#view');
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) el.append(k);
  return el;
}
function toast(msg) {
  const t = h('div', { class: 'toast', role: 'status' }, msg);
  document.body.append(t);
  setTimeout(() => t.remove(), 2200);
}
const pct = (a, b) => b ? Math.round(a / b * 100) + '%' : '—';

function setBar({ title, back, progress }) {
  $('#bar-title').textContent = title;
  $('#btn-back').hidden = !back;
  $('#bar-progress').textContent = progress || '';
}

/* ───────── ルーティング ───────── */
let leaveCurrent = null;
function route() {
  if (leaveCurrent) { leaveCurrent(); leaveCurrent = null; }
  hidePopover();
  const hash = location.hash.replace(/^#\/?/, '');
  const [name, arg] = hash.split('/');
  document.body.classList.toggle('in-work', name === 'read');
  view.replaceChildren();
  if (name === 'read' && arg) showReader(decodeURIComponent(arg));
  else if (name === 'stats') showStats();
  else showList();
}
window.addEventListener('hashchange', route);
$('#btn-back').addEventListener('click', () => { location.hash = '#/'; });
$('#btn-stats').addEventListener('click', () => { location.hash = '#/stats'; });

/* ───────── 作品一覧 ───────── */

/* 説明文の 3 パターンに、全作品・現在の密度でのおおよその割合を添える */
function showKindRatios(page, works, density) {
  const count = k => works.reduce((n, w) => n + (w.kinds ? w.kinds[k][density - 1] : 0), 0);
  const kinds = ['echo', 'infer', 'idiom'];
  const total = kinds.reduce((n, k) => n + count(k), 0);
  if (!total) return;
  for (const el of page.querySelectorAll('.ratio')) {
    const pct = count(el.dataset.kind) / total * 100;
    el.textContent = pct === 0 ? '（この密度ではなし）'
      : pct < 1 ? '（1%未満）' : `（約${Math.round(pct)}%）`;
  }
}

async function showList() {
  setBar({ title: 'マスキング読書' });
  const page = h('div', { class: 'page' },
    h('section', { class: 'intro' },
      h('h2', null, 'マスキング読書とは'),
      h('p', null, '名作の一部を隠した状態で読み、隠れた言葉を当てながら読み進める読書です。隠れている言葉は、主に次の3パターンです。'),
      h('ol', null,
        h('li', null, h('b', null, '作品内のどこかにある言葉'), h('span', { class: 'ratio', 'data-kind': 'echo' }),
          '　作品のどこかに、同じ言葉が使われています。'),
        h('li', null, h('b', null, '必然的にその表現になる言葉'), h('span', { class: 'ratio', 'data-kind': 'infer' }),
          '　当てるには、推論や文脈を読む力が必要です。'),
        h('li', null, h('b', null, '慣用句'), h('span', { class: 'ratio', 'data-kind': 'idiom' }),
          '　慣用句の知識が試されます。'))),
    h('h2', null, `作品（密度：${DENSITY_LABEL[store.settings.density]}）`));
  view.append(page);
  let index;
  try { index = await getIndex(); }
  catch (e) { page.append(h('p', null, '作品一覧を読み込めませんでした。')); return; }
  const d = store.settings.density;
  showKindRatios(page, index.works, d);
  for (const w of index.works) {
    const st = workState(w.slug);
    let work = null;
    try { work = await getWork(w.slug); } catch (e) { /* 一覧だけでも出す */ }
    const masks = work ? [...maskMap(work).values()].filter(m => m.lv <= d) : [];
    const total = w.masks[d - 1];
    const opened = masks.filter(m => m.id in st.revealed).length;
    const g = work ? liveGrades(work, st) : [];
    const hits = g.filter(x => x.r === 1).length;
    page.append(h('a', { class: 'work-card', href: `#/read/${encodeURIComponent(w.slug)}` },
      h('div', { class: 't' }, w.title),
      h('div', { class: 'a' }, w.author),
      h('div', { class: 'meter' }, h('i', { style: `width:${total ? opened / total * 100 : 0}%` })),
      h('div', { class: 'm' },
        h('span', null, `めくった ${opened} / ${total}`),
        h('span', null, `正答率 ${pct(hits, g.length)}（${hits}/${g.length}）`),
        h('span', null, `約${Math.round(w.chars / 100) / 10}千字`))));
  }
  page.append(h('p', { class: 'foot' },
    '本文は青空文庫（',
    h('a', { href: 'https://www.aozora.gr.jp/', target: '_blank', rel: 'noopener' }, 'https://www.aozora.gr.jp/'),
    '）のファイルを使用しています。底本・入力・校正の情報は各作品の末尾にあります。'));
}

/* ───────── 読書画面 ───────── */
let R = null; // 開いている作品の状態

async function showReader(slug) {
  setBar({ title: '読み込み中…', back: true });
  let work;
  try { work = await getWork(slug); }
  catch (e) { view.append(h('div', { class: 'page' }, h('p', null, '作品を読み込めませんでした。'))); setBar({ title: 'エラー', back: true }); return; }
  if (!location.hash.startsWith('#/read/')) return; // 読み込み中に移動した
  R = { slug, work, st: workState(slug), el: null, contents: new Map(), active: null };
  renderReader();
  leaveCurrent = () => { savePos(); save(true); R = null; };
}

function renderReader() {
  const { work, st } = R;
  const s = store.settings;
  const reader = h('div', { class: `reader ${s.writing}`, id: 'reader' });
  reader.style.setProperty('--font-size', s.fontSize + 'px');
  const text = h('article', { class: 'text' },
    h('h2', { class: 'work-title' }, work.title),
    h('p', { class: 'work-author' }, work.author));
  R.contents.clear();
  for (const p of work.paragraphs) text.append(renderPara(p, s.density));
  text.append(renderColophon(work));
  reader.append(text);
  view.replaceChildren(reader);
  R.el = reader;

  reader.addEventListener('click', onReaderClick);
  reader.addEventListener('keydown', e => {
    if ((e.key === 'Enter' || e.key === ' ') && e.target.classList.contains('mask')) {
      e.preventDefault(); onMask(e.target);
    }
  });
  reader.addEventListener('scroll', onReaderScroll, { passive: true });
  if (s.writing === 'vertical') {
    // PC のホイール（縦）を横スクロールに変換（スマホではスワイプで横に動く）
    reader.addEventListener('wheel', e => {
      if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) { reader.scrollLeft -= e.deltaY; e.preventDefault(); }
    }, { passive: false });
  }
  setBar({ title: work.title, back: true });
  updateProgress();
  requestAnimationFrame(() => restorePos());
}

/* 段落を DOM にする。マスクは親文字ごと隠す（検証済みなのでルビの途中で切れない） */
function renderPara(p, density) {
  const cls = [p.indent ? 'indent' : '', p.align === 'end' ? 'end' : '',
    p.heading ? `heading h${p.heading}` : '', p.box ? 'box' : ''].filter(Boolean).join(' ');
  // 罫囲みは枠の外側を字下げする（連続する段落で 1 つの枠に見せる）
  const indentProp = p.box ? 'margin-inline-start' : 'padding-inline-start';
  const el = h('p', { class: cls || null, 'data-p': p.id,
    style: p.blockIndent ? `${indentProp}:${p.blockIndent}em` : null });
  const masks = (p.masks || []).filter(m => m.lv <= density);
  const maskAt = pos => masks.find(m => m.s <= pos && pos < m.e);
  const emph = (seg, node) => seg.em ? h('span', { class: 'em' }, node) : node; // 傍点

  // セグメントを「マスクに属するか」で区切った単位に分ける
  const units = [];
  let pos = 0;
  for (const seg of p.segs) {
    if (seg.rb != null) {
      units.push({ node: () => emph(seg, h('ruby', null, seg.rb, h('rt', null, seg.rt))), mask: maskAt(pos), len: seg.rb.length });
      pos += seg.rb.length;
    } else {
      const t = seg.t;
      const cuts = new Set([0, t.length]);
      for (const m of masks) {
        if (m.s > pos && m.s < pos + t.length) cuts.add(m.s - pos);
        if (m.e > pos && m.e < pos + t.length) cuts.add(m.e - pos);
      }
      const c = [...cuts].sort((a, b) => a - b);
      for (let i = 0; i < c.length - 1; i++) {
        const piece = t.slice(c[i], c[i + 1]);
        units.push({ node: () => emph(seg, document.createTextNode(piece)), mask: maskAt(pos + c[i]), len: piece.length });
      }
      pos += t.length;
    }
  }

  for (let i = 0; i < units.length;) {
    const u = units[i];
    if (!u.mask) { el.append(u.node()); i++; continue; }
    const m = u.mask, group = [];
    while (i < units.length && units[i].mask === m) group.push(units[i++]);
    R.contents.set(m.id, () => group.map(g => g.node()));
    el.append(renderMask(m));
  }
  return el;
}

function renderMask(m) {
  const el = h('span', { class: 'mask', 'data-id': m.id, 'data-lv': m.lv, role: 'button', tabindex: 0 });
  setMaskState(el, m.e - m.s);
  return el;
}

function setMaskState(el, len) {
  const id = el.dataset.id;
  const revealed = id in R.st.revealed;
  const g = R.st.grades[id];
  el.className = 'mask ' + (revealed ? 'revealed' : 'hidden') +
    (revealed && g ? (g.r === 1 ? ' hit' : ' miss') : '');
  if (revealed) {
    el.replaceChildren(...R.contents.get(id)());
    el.setAttribute('aria-label', '答え（タップで採点）');
  } else {
    const n = len || el.querySelectorAll('.cell').length;
    el.replaceChildren(...Array.from({ length: n }, () => h('span', { class: 'cell' })));
    el.setAttribute('aria-label', `隠れた語（${n}文字）`);
  }
}

function onReaderClick(e) {
  const m = e.target.closest('.mask');
  if (m) { onMask(m); return; }
  hidePopover();
}

function onMask(el) {
  const id = el.dataset.id;
  if (!(id in R.st.revealed)) {
    R.st.revealed[id] = Number(el.dataset.lv);
    setMaskState(el);
    save();
    updateProgress();
  }
  showPopover(el);
}

/* 自己採点：同じボタンをもう一度押すと採点を取り消す。最後に押したものが有効 */
const pop = $('#popover');
pop.addEventListener('click', e => {
  const b = e.target.closest('.grade');
  if (!b || !R || !R.active) return;
  const el = R.active, id = el.dataset.id, r = Number(b.dataset.grade);
  const cur = R.st.grades[id];
  if (cur && cur.r === r) delete R.st.grades[id];
  else R.st.grades[id] = { r, lv: Number(el.dataset.lv), t: Date.now() };
  setMaskState(el);
  save();
  hidePopover();
});

function showPopover(el) {
  if (R.active) R.active.classList.remove('active');
  R.active = el;
  el.classList.add('active');
  const g = R.st.grades[el.dataset.id];
  pop.querySelector('.hit').classList.toggle('on', !!g && g.r === 1);
  pop.querySelector('.miss').classList.toggle('on', !!g && g.r === 0);
  pop.hidden = false;
  const r = el.getBoundingClientRect();
  const pw = pop.offsetWidth, ph = pop.offsetHeight;
  const vw = document.documentElement.clientWidth, vh = window.innerHeight;
  const top0 = $('#bar').getBoundingClientRect().bottom;
  let top = r.bottom + 8;
  if (top + ph > vh - 8) top = r.top - ph - 8;
  if (top < top0 + 4) top = Math.min(vh - ph - 8, r.bottom + 8);
  let left = r.left + r.width / 2 - pw / 2;
  if (store.settings.writing === 'vertical') {
    // 縦書きでは語の左側に出す（次に読む方向を隠さない）
    left = r.left - pw - 8;
    top = Math.max(top0 + 4, Math.min(vh - ph - 8, r.top + r.height / 2 - ph / 2));
    if (left < 8) left = r.right + 8;
  }
  pop.style.left = Math.max(8, Math.min(vw - pw - 8, left)) + 'px';
  pop.style.top = top + 'px';
}
function hidePopover() {
  pop.hidden = true;
  if (R && R.active) { R.active.classList.remove('active'); R.active = null; }
}

function updateProgress() {
  if (!R) return;
  const d = store.settings.density;
  const all = R.work.paragraphs.flatMap(p => p.masks || []).filter(m => m.lv <= d);
  const opened = all.filter(m => m.id in R.st.revealed).length;
  $('#bar-progress').textContent = `${opened}/${all.length}`;
}

/* 読書位置：最初に見えている段落の ID で保存する（文字サイズや組版を変えても戻れる） */
let scrollTimer = 0;
function onReaderScroll() {
  hidePopover();
  clearTimeout(scrollTimer);
  scrollTimer = setTimeout(() => { savePos(); save(); }, 300);
}
function firstVisiblePara() {
  if (!R || !R.el) return null;
  const box = R.el.getBoundingClientRect();
  const vertical = store.settings.writing === 'vertical';
  for (const p of R.el.querySelectorAll('p[data-p]')) {
    const r = p.getBoundingClientRect();
    if (vertical ? r.left < box.right - 4 : r.bottom > box.top + 4) return p;
  }
  return null;
}
function savePos() {
  const p = firstVisiblePara();
  if (p && R) R.st.pos = Number(p.dataset.p);
}
function restorePos() {
  if (!R || !R.st.pos) return;
  const p = R.el.querySelector(`p[data-p="${R.st.pos}"]`);
  if (p && R.st.pos > 1) p.scrollIntoView({ block: 'start', inline: 'start' });
}

function renderColophon(work) {
  const a = work.aozora || {};
  return h('aside', { class: 'colophon' },
    work.colophon.join('\n'),
    '\n',
    a.card ? h('a', { href: a.card, target: '_blank', rel: 'noopener' }, '図書カード（青空文庫）') : null,
    h('div', { class: 'reset-end' },
      h('button', { type: 'button', class: 'wide-btn', onclick: resetWork }, '最初から読み直す')));
}

function resetWork() {
  if (!R) return;
  if (!confirm('めくった状態を戻して、最初から読み直しますか？（採点の記録は残ります）')) return;
  R.st.revealed = {};
  R.st.pos = 1;
  save(true);
  $('#settings').close();
  renderReader();
  R.el.scrollTo({ left: 0, top: 0 });
  if (store.settings.writing === 'vertical') R.el.scrollLeft = R.el.scrollWidth; // 右端（冒頭）へ
  toast('最初からにしました');
}

/* ───────── 統計 ───────── */
async function showStats() {
  setBar({ title: '統計', back: true });
  const page = h('div', { class: 'page' });
  view.append(page);
  let index;
  try { index = await getIndex(); } catch (e) { page.append(h('p', null, '読み込めませんでした。')); return; }

  const cell = list => {
    const hit = list.filter(g => g.r === 1).length;
    return h('td', null, pct(hit, list.length), h('small', null, `${hit}/${list.length}`));
  };
  const rows = [], kindRows = [];
  const allG = [];
  const kinds = Object.keys(KIND_LABEL);
  for (const w of index.works) {
    let work;
    try { work = await getWork(w.slug); } catch (e) { continue; }
    const g = liveGrades(work, workState(w.slug));
    allG.push(...g);
    rows.push(h('tr', null, h('td', null, w.title),
      ...[1, 2, 3].map(lv => cell(g.filter(x => x.lv === lv))), cell(g)));
    kindRows.push(h('tr', null, h('td', null, w.title), ...kinds.map(k => cell(g.filter(x => x.k === k)))));
  }
  rows.push(h('tr', null, h('td', null, h('b', null, '合計')),
    ...[1, 2, 3].map(lv => cell(allG.filter(x => x.lv === lv))), cell(allG)));
  kindRows.push(h('tr', null, h('td', null, h('b', null, '合計')), ...kinds.map(k => cell(allG.filter(x => x.k === k)))));

  page.append(
    h('h2', null, '作品別・レベル別の正答率'),
    h('div', { class: 'stats-table-wrap' },
      h('table', { class: 'stats' },
        h('thead', null, h('tr', null, h('th', null, '作品'), h('th', null, 'Lv1'), h('th', null, 'Lv2'), h('th', null, 'Lv3'), h('th', null, '計'))),
        h('tbody', null, rows))),
    h('p', { class: 'foot' }, 'Lv はマスク自身の表示レベル（1＝少なめでも出る語、3＝多めの時だけ出る語）。採点した語だけを数えます。マスクを作り直して無くなった語の採点は数えません（書き出しには残ります）。'),
    h('h2', null, 'マスクの種類別の正答率'),
    h('div', { class: 'stats-table-wrap' },
      h('table', { class: 'stats' },
        h('thead', null, h('tr', null, h('th', null, '作品'), ...kinds.map(k => h('th', null, KIND_LABEL[k])))),
        h('tbody', null, kindRows))),
    h('p', { class: 'foot' }, '前後の語＝近くに出てくる語の再出、推理＝描写から推理できる表現、慣用句＝やや難しい慣用句。'),
    h('div', { class: 'btn-row' },
      h('button', { class: 'wide-btn', onclick: () => exportGrades('download') }, '採点結果を JSON で保存'),
      h('button', { class: 'wide-btn', onclick: () => exportGrades('copy') }, 'JSON をコピー')));
}

/* 採点結果の書き出し：マスク選定の見直し用に、答え・段落・前後の文脈も付ける */
async function exportGrades(mode) {
  const index = await getIndex();
  const out = { app: 'maskread', version: 1, exportedAt: new Date().toISOString(), settings: store.settings, works: {} };
  for (const w of index.works) {
    const st = workState(w.slug);
    const ids = Object.keys(st.grades);
    if (!ids.length) continue;
    let work = null;
    try { work = await getWork(w.slug); } catch (e) { /* 本文が取れなくても採点は出す */ }
    const info = {};
    if (work) {
      for (const p of work.paragraphs) {
        if (!p.masks) continue;
        const txt = p.segs.map(s => s.t != null ? s.t : s.rb).join('');
        for (const m of p.masks) {
          info[m.id] = { p: p.id, kind: m.k || null, currentLv: m.lv, ans: txt.slice(m.s, m.e),
            ctx: txt.slice(Math.max(0, m.s - 12), m.s) + '【' + txt.slice(m.s, m.e) + '】' + txt.slice(m.e, m.e + 12) };
        }
      }
    }
    out.works[w.slug] = {
      title: w.title,
      criteriaVersion: work ? work.criteriaVersion : null,
      grades: ids.map(id => Object.assign({ id, result: st.grades[id].r === 1 ? 'hit' : 'miss',
        lv: st.grades[id].lv, at: new Date(st.grades[id].t).toISOString() }, info[id] || { missing: true })),
    };
  }
  const json = JSON.stringify(out, null, 1);
  if (mode === 'copy') {
    try { await navigator.clipboard.writeText(json); toast('コピーしました'); }
    catch (e) { toast('コピーできませんでした'); }
    return;
  }
  const a = h('a', { href: URL.createObjectURL(new Blob([json], { type: 'application/json' })),
    download: `maskread-grades-${new Date().toISOString().slice(0, 10)}.json` });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

/* ───────── 設定 ───────── */
const dlg = $('#settings');
$('#btn-settings').addEventListener('click', () => { syncSettingsUI(); hidePopover(); dlg.showModal(); });
dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); }); // 背景タップで閉じる
for (const seg of dlg.querySelectorAll('.seg')) {
  seg.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    const key = seg.dataset.key;
    store.settings[key] = key === 'density' ? Number(b.dataset.value) : b.dataset.value;
    applySettings();
  });
}
$('#font-dec').addEventListener('click', () => { store.settings.fontSize = Math.max(FONT_MIN, store.settings.fontSize - 1); applySettings(); });
$('#font-inc').addEventListener('click', () => { store.settings.fontSize = Math.min(FONT_MAX, store.settings.fontSize + 1); applySettings(); });
$('#btn-reset').addEventListener('click', resetWork);

function syncSettingsUI() {
  for (const seg of dlg.querySelectorAll('.seg')) {
    const v = String(store.settings[seg.dataset.key]);
    for (const b of seg.querySelectorAll('button')) b.classList.toggle('on', b.dataset.value === v);
  }
  $('#font-val').textContent = store.settings.fontSize;
}
function applySettings() {
  syncSettingsUI();
  save();
  if (R) { savePos(); renderReader(); }
  else if (!location.hash.startsWith('#/stats')) { view.replaceChildren(); showList(); }
}

/* ───────── 起動 ───────── */
route();
if ('serviceWorker' in navigator && location.protocol !== 'file:') {
  navigator.serviceWorker.register('sw.js').catch(() => { /* オフライン非対応でも読める */ });
}
