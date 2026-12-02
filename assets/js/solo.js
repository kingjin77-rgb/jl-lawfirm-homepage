/* 변호사 개인 홈페이지 모드 — 같은 페이지가 링크에 따라 모습을 바꾼다.
   lawyers/<slug>.html?solo  → 개인 홈페이지 (이름 머리·개인 메뉴·다른 구성원 숨김)
   lawyers/<slug>.html       → 법인 구성원 페이지 (같은 큰 첫 화면 + 법인 메뉴 · 다른 구성원)
   짧은 주소 /<slug>/ 는 ?solo 로 연다.
   내용(사진·경력·업무)은 페이지에 이미 있는 것만 쓴다. */
(function () {
  'use strict';
  var root = document.documentElement;
  var profile = document.querySelector('.lwp-profile');
  if (!profile) return;

  var q = function (s) { var e = profile.querySelector(s); return e ? e.textContent.trim() : ''; };
  var nameEl = profile.querySelector('.lwp-profile__name');
  var name = nameEl ? nameEl.firstChild.textContent.trim() : '';
  var en = q('.lwp-profile__name .en');
  var roleEl = profile.querySelector('.lwp-profile__role');
  var role = roleEl ? [].map.call(roleEl.children.length ? roleEl.children : [roleEl], function (e) { return e.textContent.trim(); }).filter(Boolean).join(' · ') : '';
  var img = profile.querySelector('img');
  var tagline = profile.querySelector('.lwp-profile__tagline');
  var tel = profile.querySelector('a[href^="tel:"]');

  /* 섹션마다 이동용 id (영문 소제목 기준) */
  var ids = { 'WORK AREAS': 'work', 'PRACTICE FOCUS': 'work', 'CAREER': 'career', 'COLUMNS': 'columns', 'MEMBERS': 'members' };
  document.querySelectorAll('.sec-title .en').forEach(function (e) {
    var id = ids[e.textContent.trim()];
    var sec = e.closest('section');
    if (id && sec && !document.getElementById(id)) sec.id = id;
  });
  var cta = document.querySelector('main .cta');
  if (cta) cta.id = 'consult';

  /* 개인 히어로 */
  var hero = document.createElement('section');
  hero.className = 'solo-hero';
  hero.innerHTML =
    '<div class="container solo-hero__in">' +
      '<div class="solo-hero__txt">' +
        '<p class="solo-hero__kicker">ATTORNEY AT LAW</p>' +
        '<h1 class="solo-hero__name"></h1>' +
        '<p class="solo-hero__en"></p>' +
        '<p class="solo-hero__role"></p>' +
        '<div class="solo-hero__tag"></div>' +
        '<div class="solo-hero__acts"></div>' +
      '</div>' +
      '<div class="solo-hero__photo"></div>' +
    '</div>';
  var lead = /대표변호사/.test(role);   // 대표변호사는 직함을 앞에 두고 화면을 더 무게 있게
  if (lead) hero.classList.add('is-lead');
  hero.querySelector('.solo-hero__name').textContent = lead ? '대표변호사 ' + name : name + ' 변호사';
  hero.querySelector('.solo-hero__en').textContent = en;
  hero.querySelector('.solo-hero__role').textContent = '법무법인 제이엘 · ' + role;
  if (tagline) hero.querySelector('.solo-hero__tag').innerHTML = tagline.innerHTML;
  var acts = hero.querySelector('.solo-hero__acts');
  if (tel) {
    var a = document.createElement('a');
    a.className = 'btn btn--fill';
    a.href = tel.getAttribute('href');
    a.textContent = '상담 전화 ' + tel.getAttribute('href').replace('tel:', '').replace(/^(02)(\d{3,4})(\d{4})$/, '$1-$2-$3');
    acts.appendChild(a);
  }
  var b = document.createElement('a');
  b.className = 'btn';
  b.href = '#work';
  b.textContent = '업무 분야 보기';
  acts.appendChild(b);
  if (img) {
    var pi = img.cloneNode();
    var full = img.getAttribute('data-full');   // 개인 홈페이지는 전신 사진
    if (full) { pi.src = full; pi.removeAttribute('data-full'); hero.classList.add('is-full'); }
    pi.removeAttribute('loading');
    pi.removeAttribute('width');
    pi.removeAttribute('height');
    var box = hero.querySelector('.solo-hero__photo');
    box.appendChild(pi);
    var full2 = img.getAttribute('data-full2');   // 두 번째 사진이 있으면 천천히 번갈아 보여준다
    pi.removeAttribute('data-full2');
    if (full2 && full && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
      var alt = pi.cloneNode();
      alt.src = full2;
      alt.className = 'solo-alt';
      alt.alt = '';
      alt.setAttribute('aria-hidden', 'true');
      box.appendChild(alt);
      setInterval(function () { box.classList.toggle('show-alt'); }, 5000);
    }
  }
  var main = document.querySelector('main');
  main.insertBefore(hero, main.firstChild);

  /* 개인 메뉴 — 헤더 메뉴 대신 */
  var gnb = document.querySelector('.gnb');
  if (gnb) {
    var nav = document.createElement('nav');
    nav.className = 'gnb solo-gnb';
    nav.setAttribute('aria-label', name + ' 변호사 메뉴');
    [['#work', '업무 분야'], ['#career', '경력'], ['#columns', '글'], ['#consult', '상담']].forEach(function (m) {
      if (!document.querySelector(m[0])) return;
      var l = document.createElement('a');
      l.href = m[0];
      l.textContent = m[1];
      nav.appendChild(l);
    });
    gnb.parentNode.insertBefore(nav, gnb.nextSibling);
  }
  var logo = document.querySelector('.header .logo');
  if (logo) {
    var tag = document.createElement('span');
    tag.className = 'solo-brand';
    tag.textContent = name + ' 변호사';
    logo.appendChild(tag);
  }

  /* 구성원 페이지도 개인 홈페이지처럼 첫 화면을 크게 (김앤장식) — ?solo 는 메뉴까지 개인용으로 */
  root.classList.add('has-lwhero');
  if (/[?&]solo\b/.test(location.search)) {
    root.classList.add('is-solo');
    document.title = (lead ? '대표변호사 ' + name : name + ' 변호사') + ' | 법무법인 제이엘';
  }
})();
