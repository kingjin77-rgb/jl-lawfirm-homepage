# -*- coding: utf-8 -*-
"""CSS/JS 참조에 버전 쿼리를 붙여 배포 후 브라우저 캐시가 남지 않게 한다.

사용법:
    python tools/bump_assets.py 4

스타일이나 스크립트를 고쳤는데 화면에 반영되지 않으면 이 스크립트로 숫자를 올리고
다시 배포하세요.
"""
import glob
import io
import os
import re
import sys

# Windows 콘솔(cp949)에서도 한글 로그가 깨지지 않도록
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ver = sys.argv[1] if len(sys.argv) > 1 else None
    if not ver:
        print("사용법: python tools/bump_assets.py <버전>  (예: 4)")
        return 1

    os.chdir(BASE)
    changed = 0
    # 직원용 admin 페이지도 함께 올린다 — 안 올리면 고친 등기업무 스크립트가 옛 캐시로 뜬다
    for p in sorted(glob.glob('*.html') + glob.glob('lawyers/*.html') + glob.glob('magazine/*.html') + glob.glob('cases/*.html')
                    + glob.glob('admin/*.html')):
        s = io.open(p, encoding='utf-8').read()
        orig = s
        s = re.sub(r'(href="(?:\.\./)?assets/css/(?:style|office)\.css)(\?v=[^"]*)?"', r'\1?v=%s"' % ver, s)
        s = re.sub(r'(src="(?:\.\./)?assets/js/(?:office/)?([a-z-]+)\.js)(\?v=[^"]*)?"', r'\1?v=%s"' % ver, s)
        if s != orig:
            io.open(p, 'w', encoding='utf-8').write(s)
            print('갱신', p)
            changed += 1

    # 배포된 화면이 스스로 최신본을 알아채도록 현재 번호를 파일로 남긴다 (assets/js/fresh.js 가 읽는다)
    io.open('version.json', 'w', encoding='utf-8').write('{ "build": "%s" }\n' % ver)

    print('완료 — %d개 파일을 v=%s 로 올렸습니다.' % (changed, ver))
    return 0


if __name__ == '__main__':
    sys.exit(main())
