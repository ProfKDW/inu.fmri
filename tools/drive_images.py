#!/usr/bin/env python3
"""시트에 적힌 사진 링크를 홈페이지 안의 파일로 옮깁니다 (tools/sync_sheet.py가 씀).
구글 드라이브 링크가 든 칸은 사진을 내려받아 assets/img/sheet-<파일 ID>.<확장자>로 저장하고, 칸 내용을 그 파일 이름으로 바꿉니다.
사진·그림·로고 칸에 든 다른 사이트의 사진 주소(예: 예전 홈페이지)도 같은 방식으로 sheet-u<주소 해시>.<확장자>로 옮깁니다.
그래서 방문자의 브라우저는 구글에서 사진을 받지 않습니다. 내려받지 못한 사진은 링크를 그대로 두어 예전 방식(구글에서 직접)으로 보입니다.
한 번 받은 파일은 다시 받지 않습니다. 사진을 바꾸려면 드라이브에 새로 올리고 새 링크를 시트에 넣습니다."""
import hashlib, io, pathlib, re, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
IMG_DIR = ROOT / 'assets' / 'img'
PREFIX = 'sheet-'
MAX_SIDE = 1920
LINK = re.compile(r'^https?://(?:(?:drive|docs)\.google\.com/(?:file/d/|open\?id=|uc\?(?:export=\w+&)?id=|thumbnail\?id=)'
                  r'|lh3\.googleusercontent\.com/d/)([\w-]{20,})\S*$')
IMAGE_COL = re.compile(r'사진|그림|로고|이미지')          # 다른 사이트 주소는 이런 이름의 칸에서만 옮김
WEB = re.compile(r'^https?://[^\s"<>]+$')
EXT = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp', 'GIF': 'gif'}
STATS = {'images_ok': 0, 'images_failed': 0}
_done = {}          # 파일 ID -> 저장한 파일 이름 ('' = 실패)
used = set()        # 이번 실행에서 쓰인 파일 이름

try:
    from PIL import Image, ImageOps
except Exception:    # Pillow가 없으면 사진을 옮기지 않고 링크를 그대로 둠
    Image = None


def _get(url):
    url = urllib.parse.quote(url, safe=":/?&=%#+,;@!$'()*~-._")      # 주소에 한글·공백이 있어도 받을 수 있게
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (site-refresh)'})
    return urllib.request.urlopen(req, timeout=90).read()


def _sources(fid):
    return [f'https://drive.google.com/uc?export=download&id={fid}',
            f'https://lh3.googleusercontent.com/d/{fid}',
            f'https://drive.google.com/thumbnail?id={fid}&sz=w{MAX_SIDE}']


def _has_alpha(im):
    if im.mode in ('RGBA', 'LA'):
        return im.getchannel('A').getextrema()[0] < 255
    return im.mode == 'P' and 'transparency' in im.info


def _save(fid, data):
    """내려받은 내용이 사진이면 알맞은 크기로 저장하고 파일 이름을 돌려줌. 사진이 아니면 ''."""
    try:
        im = Image.open(io.BytesIO(data)); im.load()
    except Exception:
        return ''
    ext = EXT.get(im.format or '')
    if not ext:
        return ''
    if ext == 'png' and not _has_alpha(im):   # 투명한 곳이 없는 PNG(대개 사진)는 용량이 작은 JPEG로 저장
        ext = 'jpg'
    name = f'{PREFIX}{fid}.{ext}'
    out = IMG_DIR / name
    if ext == 'gif':                       # 움직이는 그림일 수 있어 그대로 저장
        out.write_bytes(data)
        return name
    icc = im.info.get('icc_profile')
    im = ImageOps.exif_transpose(im)       # 휴대전화 사진의 회전 정보 반영
    if max(im.size) > MAX_SIDE:
        im.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    kw = {'icc_profile': icc} if icc else {}
    if ext == 'jpg':
        if im.mode not in ('RGB', 'L'):
            im = im.convert('RGB')
        im.save(out, 'JPEG', quality=85, optimize=True, progressive=True, **kw)
    elif ext == 'png':
        im.save(out, 'PNG', **kw)          # 투명 배경 유지
    else:
        im.save(out, 'WEBP', quality=85, **kw)
    return name


def fetch_image(fid, urls=None):
    """사진을 assets/img에 두고 파일 이름을 돌려줌. 실패하면 ''. fid: 드라이브 파일 ID(또는 urls와 함께 쓰는 고유 이름)."""
    if fid in _done:
        return _done[fid]
    have = sorted(IMG_DIR.glob(f'{PREFIX}{fid}.*'))
    name = have[0].name if have else ''
    if not name and Image is not None:
        for url in (urls or _sources(fid)):
            try:
                name = _save(fid, _get(url))
            except Exception as ex:
                print(f'  {url.split("?")[0]}: {ex}')
                name = ''
            if name:
                break
        STATS['images_ok' if name else 'images_failed'] += 1
        print(f'사진 {fid}: ' + (f'{name} 저장' if name else '::warning::내려받지 못해 링크를 그대로 둡니다 (드라이브 공유 설정을 확인하세요)'))
    _done[fid] = name
    return name


def localize(cell, header=''):
    """칸 내용이 드라이브 사진 링크(또는 사진 칸의 다른 사이트 사진 주소)면 홈페이지 안의 파일 이름으로 바꿔 돌려줌 (아니면 그대로)."""
    raw = str(cell or '').strip()
    m = LINK.match(raw)
    if m:
        name = fetch_image(m.group(1))
    elif IMAGE_COL.search(header or '') and WEB.match(raw):
        name = fetch_image('u' + hashlib.sha1(raw.encode('utf-8')).hexdigest()[:16], [raw])
    else:
        return cell
    if name:
        used.add(name)
        return name
    return cell


def prune():
    """이번에 쓰이지 않은 예전 사진 파일을 지움 (모든 탭을 읽었을 때만 부를 것)."""
    for f in IMG_DIR.glob(f'{PREFIX}*'):
        if f.name not in used:
            f.unlink()
            print(f'쓰이지 않는 사진 삭제: {f.name}')
