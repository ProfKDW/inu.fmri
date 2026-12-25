#!/usr/bin/env python3
"""구글 시트를 읽어 홈페이지가 쓰는 자료로 옮깁니다. 방문자의 브라우저는 구글 시트에 접속하지 않고 이 자료만 읽습니다.
 1) 모든 탭 → assets/data/<탭 열쇠>.csv  (게시하지 않은 줄, 안내·작성자 칸은 빼고 저장)
 2) 첫 화면 사진(홈_메인사진)과 문구 탭(…_기본정보, 연구소소개_연락처) → tools/sheet-cache.json (build.py가 페이지에 미리 넣음)
GitHub Actions(.github/workflows/refresh.yml)가 매시간 실행합니다. 읽지 못한 탭은 이전 내용을 그대로 둡니다.
시트 주소는 저장소에 적지 않고 환경 변수 SHEET_ID로 받습니다 (GitHub 저장소 Settings > Secrets and variables > Actions의 SHEET_ID).
드라이브 사진 링크는 사진을 내려받아 assets/img/sheet-….로 옮기고 파일 이름으로 바꿉니다 (tools/drive_images.py).
Usage:  python3 tools/sync_sheet.py            (시험용: --local DIR 이면 DIR/탭이름.csv를 읽음)"""
import csv, io, json, os, pathlib, re, sys, urllib.parse, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from content import SHEET_ID
import drive_images as DI
ID_SOURCE = 'secret' if os.environ.get('SHEET_ID', '').strip() else 'file'
SHEET_ID = os.environ.get('SHEET_ID', '').strip() or SHEET_ID

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / 'tools' / 'sheet-cache.json'
SEED = ROOT / 'tools' / 'sheet-seed.json'
DATA = ROOT / 'assets' / 'data'
SITECFG = ROOT / 'assets' / 'js' / 'site-config.js'
DROP_COLS = {'안내', '작성자'}            # 관리자용 칸: 홈페이지 자료에 넣지 않음
KEEP_UNPUBLISHED = {'전환 간격(초)'}      # 게시하지 않은 줄에서도 남기는 칸(설정값)
LOCAL = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[1] == '--local' else None
KV = ['항목', '내용', '내용(영문)']
# 탭: (꼭 있어야 하는 열, 이 열이 빈 줄은 메모로 보고 뺌)
TABS = {'홈_메인사진': (['사진 링크', '게시'], '사진 링크')}
for tab, d in json.loads(SEED.read_text(encoding='utf-8')).items():
    if isinstance(d, dict) and d.get('head') == KV:
        TABS[tab] = (KV[:2], '항목')


def fetch(tab):
    if LOCAL:
        text = (LOCAL / (tab + '.csv')).read_text(encoding='utf-8')
    else:
        url = (f'https://docs.google.com/spreadsheets/d/{SHEET_ID}/gviz/tq?tqx=out:csv&headers=1&sheet='
               + urllib.parse.quote(tab))
        req = urllib.request.Request(url, headers={'User-Agent': 'fmri-site-refresh'})
        text = urllib.request.urlopen(req, timeout=60).read().decode('utf-8')
    return localize_rows(list(csv.reader(io.StringIO(text))))


def _yes(v):
    return bool(re.fullmatch(r'(true|y|yes|o|1|예|게시|v|✓|✔)', str(v or '').strip(), re.I))


def localize_rows(rows):
    """게시된 줄의 드라이브 사진 링크를 홈페이지 안의 파일 이름으로 바꿈 (사진은 assets/img에 내려받음)."""
    if not rows:
        return rows
    head = [h.strip() for h in rows[0]]
    pub = head.index('게시') if '게시' in head else -1
    for r in rows[1:]:
        if pub < 0 or (pub < len(r) and _yes(r[pub])):
            r[:] = [DI.localize(c, head[i] if i < len(head) else '') for i, c in enumerate(r)]
    return rows


STATUS = {'source': ID_SOURCE, 'tabs_read': 0, 'tabs_failed': 0}


def export_data():
    """모든 탭을 assets/data/<열쇠>.csv로 저장. 홈페이지(live.js)가 구글 대신 이 파일을 읽음."""
    cfg = json.loads(SITECFG.read_text(encoding='utf-8').split('=', 1)[1].rstrip().rstrip(';'))
    DATA.mkdir(parents=True, exist_ok=True)
    for key, tab in cfg['tabs'].items():
        try:
            rows = fetch(tab)
        except Exception as ex:
            print(f'::warning::{tab}: 시트를 읽지 못해 이전 자료를 유지합니다 ({ex})')
            STATUS['tabs_failed'] += 1
            continue
        head = [h.strip() for h in (rows[0] if rows else [])]
        cols = [i for i, h in enumerate(head) if h and h not in DROP_COLS]
        if not cols:
            print(f'::warning::{tab}: 1행 제목이 없어 이전 자료를 유지합니다')
            continue
        pub = head.index('게시') if '게시' in head else -1
        out = [[head[i] for i in cols]]
        for r in rows[1:]:
            r = [c.replace('\r\n', '\n').strip() for c in r] + [''] * (len(head) - len(r))
            if pub >= 0 and not _yes(r[pub]):
                r = [c if head[i] in KEEP_UNPUBLISHED else '' for i, c in enumerate(r[:len(head)])]
            vals = [r[i] for i in cols]
            if any(vals):
                out.append(vals)
        buf = io.StringIO()
        csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator='\n').writerows(out)
        (DATA / f'{key}.csv').write_text(buf.getvalue(), encoding='utf-8')
        STATUS['tabs_read'] += 1
        print(f'{tab} → assets/data/{key}.csv: {len(out) - 1}줄')


def main():
    if not SHEET_ID and not LOCAL:
        sys.exit('::error::SHEET_ID가 없습니다. GitHub 저장소 Settings > Secrets and variables > Actions에 SHEET_ID를 등록하세요.')
    export_data()
    cache = json.loads(CACHE.read_text(encoding='utf-8')) if CACHE.exists() else {}
    for tab, (need, must) in TABS.items():
        try:
            rows = fetch(tab)
        except Exception as ex:
            print(f'::warning::{tab}: 시트를 읽지 못해 이전 내용을 유지합니다 ({ex})')
            continue
        head = [h.strip() for h in (rows[0] if rows else [])]
        miss = [n for n in need if n not in head]
        if miss:
            print(f'::warning::{tab}: {", ".join(miss)} 열이 없어 이전 내용을 유지합니다')
            continue
        keep = [i for i, h in enumerate(head) if h]
        out = []
        for r in rows[1:]:
            r = r + [''] * (len(head) - len(r))
            d = {head[i]: r[i].replace('\r\n', '\n').strip() for i in keep}
            if d.get(must):
                out.append(d)
        cache[tab] = out
        print(f'{tab}: {len(out)}줄')
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')

    if not STATUS['tabs_failed']:
        DI.prune()
    # 어느 주소 설정으로 읽었는지, 읽은 탭 수, 옮긴 사진 수만 기록 (주소 자체는 적지 않음)
    STATUS.update(DI.STATS)
    (ROOT / 'tools' / 'sync-status.json').write_text(json.dumps(STATUS) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
