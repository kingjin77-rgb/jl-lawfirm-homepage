/* 주간 판례 브리핑 — data/briefs.json (매주 월요일 tools/make_weekly_brief.py 가 발행)
   최신 호는 펼쳐 보이고, 지난 호는 접이식(.fold)으로 둔다. 발행 전이면 섹션을 숨긴 채 둔다. */
(function () {
  'use strict';
  var sec = document.querySelector('[data-brief]');
  if (!sec) return;
  var esc = function (s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  };
  function rows(items) {
    return items.map(function (x, i) {
      // 판례 요지 기사가 있으면 우리 기사로, 없으면 법제처 원문으로
      var a = x.article ? '<a href="' + esc(x.article) + '">'
                        : '<a href="' + esc(x.link) + '" target="_blank" rel="noopener">';
      return '<article class="board-item is-prec">' + a +
          '<span class="board-no">' + String(i + 1).padStart(2, '0') + '</span>' +
          '<span class="board-cate">' + esc(x.category) + '</span>' +
          '<span class="board-tit"><strong>' + esc(x.title) + '</strong>' +
            (x.article ? '<em class="brief-tag">요지 보기</em>' : '') +
            '<p>' + esc(x.court) + ' · ' + esc(x.caseNo) + '</p></span>' +
          '<span class="board-date">' + esc(x.date) + '</span>' +
          '<span class="board-go">&#8594;</span>' +
        '</a></article>';
    }).join('');
  }
  fetch('data/briefs.json', { cache: 'no-cache' })
    .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
    .then(function (d) {
      var all = d.issues || [];
      if (!all.length) return;
      var cur = all[0];
      sec.querySelector('[data-brief-head]').innerHTML =
        '<strong>제' + esc(cur.no) + '호</strong>' +
        '<span>' + esc(cur.date) + ' 발행</span>' +
        '<span>' + esc(cur.summary) + '</span>';
      sec.querySelector('[data-brief-list]').innerHTML = rows(cur.items);
      sec.querySelector('[data-brief-past]').innerHTML = all.slice(1, 12).map(function (s) {
        return '<details class="fold">' +
          '<summary>제' + esc(s.no) + '호 · ' + esc(s.date) + ' · ' + esc(s.summary) + '</summary>' +
          '<div class="fold__body"><div class="board-list">' + rows(s.items) + '</div></div>' +
        '</details>';
      }).join('');
      sec.hidden = false;
    })
    .catch(function (err) { console.error('[brief]', err); });
})();
