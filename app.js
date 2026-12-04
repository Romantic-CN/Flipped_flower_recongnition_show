/* 张涛：云端静态版前端 —— 直接从 GitHub 读索引，图片走 CDN，没有后端 */
(function () {
  'use strict';

  var CFG = window.FLOWER || { repo: '', branch: 'main', cdn: 'jsdelivr' };
  var INLINE = window.__INDEX__ || null;      // 离线预览用：数据内联时不发请求
  var THUMBS = window.__THUMBS__ || null;

  var state = { cat: 'ok', page: 1, size: 24, pages: 0, total: 0, items: [] };
  var viewer = { open: false, item: null, prevId: null, nextId: null };
  var DATA = null;
  var DATA_AT = 0;

  var PLACEHOLDER = 'data:image/svg+xml;utf8,' + encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" width="160" height="120">' +
    '<rect width="160" height="120" fill="#1a1d23"/>' +
    '<text x="80" y="66" font-size="13" fill="#5b6675" text-anchor="middle">图片缺失</text></svg>');

  function $(id) { return document.getElementById(id); }
  function encPath(p) { return String(p).split('/').map(encodeURIComponent).join('/'); }

  function jsdBase() { return 'https://cdn.jsdelivr.net/gh/' + CFG.repo + '@' + CFG.branch + '/'; }
  function rawBase() { return 'https://raw.githubusercontent.com/' + CFG.repo + '/' + CFG.branch + '/'; }

  /* auto：页面就在图片仓库的 GitHub Pages 上时，图片走同源 —— 全程只有一个域名 */
  function cdnBase() {
    if (CFG.cdn === 'raw') return rawBase();
    if (CFG.cdn === 'jsdelivr') return jsdBase();
    if (CFG.cdn === 'same') return './';
    if (/\.github\.io$/.test(location.hostname)) return './';
    return jsdBase();
  }
  function cdnBaseFallback() {
    return (cdnBase() === jsdBase()) ? rawBase() : jsdBase();
  }
  function thumbUrl(it) {
    if (THUMBS && THUMBS[it.path]) return THUMBS[it.path];
    return cdnBase() + 'thumbs/' + encPath(it.path) + '.jpg';
  }
  function thumbUrlFallback(it) {
    return cdnBaseFallback() + 'thumbs/' + encPath(it.path) + '.jpg';
  }
  function fullUrl(it) { return cdnBase() + encPath(it.path); }
  function fullUrlFallback(it) { return cdnBaseFallback() + encPath(it.path); }
  function shortTime(iso) { return iso ? iso.slice(5, 16) : ''; }
  function pct(v) { return (Math.round((v || 0) * 1000) / 10) + '%'; }

  /* ---------- 数据：三级回退 ----------
     raw 最新但偶尔抽风；jsDelivr 稳但分支缓存最长 12 小时；API 最新但限 60 次/时 */
  function sources() {
    var repo = CFG.repo, br = CFG.branch, ts = '?t=' + Date.now();
    return [
      './index.json' + ts,                       // 同源优先：GitHub Pages 里就在旁边
      'https://raw.githubusercontent.com/' + repo + '/' + br + '/index.json' + ts,
      'https://cdn.jsdelivr.net/gh/' + repo + '@' + br + '/index.json' + ts,
      'https://api.github.com/repos/' + repo + '/contents/index.json' + ts
    ];
  }

  function fetchWithTimeout(url, ms) {
    var ctrl = ('AbortController' in window) ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctrl) ctrl.abort(); }, ms || 6000);
    var opt = { cache: 'no-store' };
    if (ctrl) opt.signal = ctrl.signal;
    return fetch(url, opt).then(function (r) {
      clearTimeout(timer);
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }, function (e) { clearTimeout(timer); throw e; });
  }

  function loadIndex(force) {
    if (INLINE) { DATA = INLINE; return Promise.resolve(DATA); }
    if (DATA && !force && Date.now() - DATA_AT < 30000) return Promise.resolve(DATA);
    var list = sources(), i = 0;
    function step() {
      if (i >= list.length) return Promise.reject(new Error('三个数据源都失败了'));
      return fetchWithTimeout(list[i++], 6000).then(function (d) {
        if (d && d.content && d.encoding === 'base64') {
          var bin = atob(d.content.replace(/\n/g, ''));
          var bytes = new Uint8Array(bin.length);
          for (var k = 0; k < bin.length; k++) bytes[k] = bin.charCodeAt(k);
          d = JSON.parse(new TextDecoder('utf-8').decode(bytes));
        }
        if (!d || !d.items) throw new Error('索引格式不对');
        DATA = d; DATA_AT = Date.now();
        return d;
      }, function () { return step(); });
    }
    return step();
  }

  function apiList(cat, page) {
    return loadIndex().then(function (d) {
      var real = (cat === 'ok') ? 'recognized' : cat;
      var arr = d.items.filter(function (x) { return x.cat === real; });
      var start = (page - 1) * state.size;
      return {
        cat: cat, page: page, size: state.size, total: arr.length,
        pages: Math.max(1, Math.ceil(arr.length / state.size)),
        items: arr.slice(start, start + state.size)
      };
    });
  }

  function apiStats() {
    return loadIndex().then(function (d) {
      var ok = 0;
      d.items.forEach(function (x) { if (x.cat === 'recognized') ok++; });
      return {
        recognized: { count: ok },
        unknown: { count: d.items.length - ok },
        generated: d.generated_iso || ''
      };
    });
  }

  function apiItem(id) {
    return loadIndex().then(function (d) {
      for (var i = 0; i < d.items.length; i++) {
        if (d.items[i].id === id) {
          return {
            item: d.items[i],
            prev_id: i > 0 ? d.items[i - 1].id : null,
            next_id: i < d.items.length - 1 ? d.items[i + 1].id : null
          };
        }
      }
      throw new Error('这条记录不在了');
    });
  }

  /* ---------- 渲染 ---------- */
  function cardOf(it) {
    var card = document.createElement('div');
    card.className = 'card' + (it.cat === 'unknown' ? ' bad' : '');

    var img = document.createElement('img');
    img.loading = 'lazy';
    img.alt = it.label_cn || '未识别';
    img.src = thumbUrl(it);
    img.setAttribute('data-fallback', thumbUrlFallback(it));
    img.onerror = function () {
      var fb = img.getAttribute('data-fallback');
      if (fb && img.src !== fb) { img.src = fb; return; }
      img.onerror = null;
      img.src = PLACEHOLDER;
    };
    card.appendChild(img);

    if (it.cat === 'unknown') {
      var tag = document.createElement('div');
      tag.className = 'tag';
      tag.textContent = '待标注';
      card.appendChild(tag);
    }

    var cap = document.createElement('div');
    cap.className = 'cap';
    var b = document.createElement('b');
    b.textContent = it.label_cn || '未识别';
    var sp = document.createElement('span');
    sp.textContent = ' ' + pct(it.conf);
    cap.appendChild(b);
    cap.appendChild(sp);
    var t = document.createElement('div');
    t.style.color = '#8b97a7';
    t.style.fontSize = '11px';
    t.textContent = shortTime(it.ts_iso);
    cap.appendChild(t);
    card.appendChild(cap);

    card.onclick = function () { openViewer(it.id); };
    return card;
  }

  function metaText(s) {
    var parts = ['当前分类 ' + state.items.length + ' / ' + state.total + ' 张',
                 '第 ' + state.page + ' / ' + Math.max(1, state.pages) + ' 页'];
    if (s) {
      parts.push('已识别 ' + (s.recognized.count || 0) + ' 张');
      parts.push('未识别 ' + (s.unknown.count || 0) + ' 张');
      if (s.generated) parts.push('更新于 ' + s.generated);
    }
    return parts.join(' · ');
  }

  function loadStats() {
    return apiStats().then(function (s) {
      $('cnt-ok').textContent = s.recognized.count || 0;
      $('cnt-unknown').textContent = s.unknown.count || 0;
      $('meta').textContent = metaText(s);
    }).catch(function () {});
  }

  function loadList(reset) {
    if (reset) { state.page = 1; state.items = []; $('grid').innerHTML = ''; }
    var more = $('btn-more');
    more.disabled = true;
    more.textContent = '加载中…';
    return apiList(state.cat, state.page).then(function (d) {
      state.pages = d.pages || 1;
      state.total = d.total || 0;
      state.items = state.items.concat(d.items);
      d.items.forEach(function (it) { $('grid').appendChild(cardOf(it)); });
      $('empty').hidden = state.items.length > 0;
      more.hidden = state.page >= state.pages;
      more.disabled = false;
      more.textContent = '加载更多';
      $('meta').textContent = metaText();
      loadStats();
    }).catch(function (e) {
      more.disabled = false;
      more.textContent = '重新加载';
      $('meta').textContent = '加载失败：' + e.message + '（检查 config.js 里的 repo）';
    });
  }

  /* ---------- 大图 ---------- */
  function setInfo(item) {
    var box = $('v-info');
    box.innerHTML = '';
    function line(label, val) {
      var d = document.createElement('div');
      var l = document.createElement('span');
      l.style.color = '#7f8b9c';
      l.textContent = label + '：';
      var v = document.createElement('span');
      v.textContent = val;
      d.appendChild(l); d.appendChild(v);
      box.appendChild(d);
    }
    line('拍摄时间', item.ts_iso || '');
    line('置信度', pct(item.conf));
    line('类别', item.cat === 'unknown' ? '未识别（待标注）' : (item.label_cn || '已识别'));
    line('触发方式', item.mode || '');
    line('文件', item.path || '');
  }

  function showItem(id) {
    return apiItem(id).then(function (d) {
      viewer.item = d.item;
      viewer.prevId = d.prev_id;
      viewer.nextId = d.next_id;
      var img = $('v-img');
      img.setAttribute('data-fallback', fullUrlFallback(d.item));
      img.onerror = function () {
        var fb = img.getAttribute('data-fallback');
        if (fb && img.src !== fb) { img.src = fb; return; }
        img.src = thumbUrl(d.item);
      };
      img.src = fullUrl(d.item);
      $('v-title').textContent = d.item.label_cn || '未识别';
      $('v-prev').disabled = !d.prev_id;
      $('v-next').disabled = !d.next_id;
      setInfo(d.item);
    }).catch(function (e) { $('v-info').textContent = '读取失败：' + e.message; });
  }

  function openViewer(id) {
    viewer.open = true;
    $('viewer').hidden = false;
    document.body.style.overflow = 'hidden';
    showItem(id);
  }
  function closeViewer() {
    viewer.open = false; viewer.item = null;
    $('viewer').hidden = true;
    document.body.style.overflow = '';
  }
  function nav(dir) {
    if (!viewer.open) return;
    var target = dir < 0 ? viewer.prevId : viewer.nextId;
    if (target) showItem(target);
  }

  /* ---------- 事件 ---------- */
  function bind() {
    var tabs = document.querySelectorAll('.tab');
    for (var i = 0; i < tabs.length; i++) {
      (function (tab) {
        tab.onclick = function () {
          for (var k = 0; k < tabs.length; k++) tabs[k].classList.remove('active');
          tab.classList.add('active');
          state.cat = tab.getAttribute('data-cat');
          loadList(true);
        };
      })(tabs[i]);
    }
    $('btn-more').onclick = function () { state.page += 1; loadList(false); };
    $('btn-refresh').onclick = function () { loadIndex(true).then(function () { loadList(true); }); };
    $('v-close').onclick = closeViewer;
    $('v-prev').onclick = function () { nav(-1); };
    $('v-next').onclick = function () { nav(1); };

    document.addEventListener('keydown', function (e) {
      if (!viewer.open) return;
      if (e.key === 'ArrowLeft') { nav(-1); e.preventDefault(); }
      else if (e.key === 'ArrowRight') { nav(1); e.preventDefault(); }
      else if (e.key === 'Escape') { closeViewer(); }
    });

    var body = $('v-body'), x0 = null, y0 = null;
    body.addEventListener('touchstart', function (e) {
      if (e.touches.length !== 1) return;
      x0 = e.touches[0].clientX; y0 = e.touches[0].clientY;
    }, { passive: true });
    body.addEventListener('touchend', function (e) {
      if (x0 === null) return;
      var t = e.changedTouches[0];
      var dx = t.clientX - x0, dy = t.clientY - y0;
      x0 = null;
      if (Math.abs(dx) > 45 && Math.abs(dx) > Math.abs(dy)) nav(dx < 0 ? 1 : -1);
    }, { passive: true });
  }

  bind();
  if (!CFG.repo) {
    $('meta').textContent = '请先在 config.js 里填写你的 GitHub 仓库（用户名/仓库名）';
    return;
  }
  loadList(true).then(function () {
    if (window.__AUTO_OPEN__) openViewer(window.__AUTO_OPEN__);
  });

  window.__app = { openViewer: openViewer, closeViewer: closeViewer, nav: nav, state: state };
})();
