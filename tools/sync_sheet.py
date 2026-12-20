#!/usr/bin/env python3
"""구글 시트의 첫 화면 사진(홈_메인사진)과 문구 탭(…_기본정보, 연구소소개_연락처)을 읽어 tools/sheet-cache.json에 적습니다.
build.py는 이 내용으로 페이지를 만들어, 시트를 읽기 전에 먼저 보이는 화면도 시트와 같게 합니다.
GitHub Actions(.github/workflows/refresh.yml)가 매시간 실행합니다. 읽지 못한 탭은 이전 내용을 그대로 둡니다.
Usage:  python3 tools/sync_sheet.py            (시험용: --local DIR 이면 DIR/탭이름.csv를 읽음)"""
import csv, io, json, pathlib, sys, urllib.parse, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from content import SHEET_ID

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / 'tools' / 'sheet-cache.json'
SEED = ROOT / 'tools' / 'sheet-seed.json'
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
    return list(csv.reader(io.StringIO(text)))


def main():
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


if __name__ == '__main__':
    main()
