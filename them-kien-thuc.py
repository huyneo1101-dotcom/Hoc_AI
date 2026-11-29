#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Nạp kiến thức YouTube vào app AI Guide (Hoc_AI) — cổng duy nhất cho routine 19:00 (QD-387).

VÌ SAO LÀ SCRIPT: Huy chốt 26/11/2026 (QD-387) video YouTube dạy cách dùng AI phải tự vào app
mỗi ngày. Phiên routine `tom-tat-youtube` chạy trong vỏ khoá công cụ (`dontAsk`, chỉ ghi được
`TomTatYouTube/ket-qua/**`, cấm git). Nên phiên chỉ VIẾT DỮ LIỆU (`kien-thuc-<ngày>.json`),
còn việc dựng HTML, kiểm, lưu và đẩy nằm hết ở đây. Rào thành mã, không nằm trong prompt.

Ba lối hỏng câm mà script chặn trước khi đẩy:
  (i)   mục lục trỏ sai chỗ, id trùng, tab con thiếu khoá trong bảng `subs` ⇒ bấm không có gì
        xảy ra, không lỗi nào phát ra;
  (ii)  từ điển bị sửa tay ⇒ mục từ mất `data-cat`/`data-k` mà trang vẫn hiện bình thường.
        Thuật ngữ mới chỉ đi qua `them-tu.py::them_mot`, và khối từ điển sau khi nạp phải
        bằng ĐÚNG bản HEAD cộng các mục vừa thêm;
  (iii) mục thiếu dòng nguồn YouTube, hoặc dẫn video chưa từng được tóm tắt (id phải có trong
        một `ban-tin-*.md`) ⇒ chặn nội dung bịa từ tiêu đề.
Thêm 03 tiêu chí "dễ hiểu, dễ nắm bắt, dễ thực hiện" của QD-387 thành khuôn bắt buộc: dòng mở
`Giúp gì`, khung `Làm thử ngay` có 02-07 bước, và phép dò chữ nghề tiếng Anh để trần.

Mã thoát:
    0  nạp xong, hoặc file đã nạp rồi, hoặc file khai không có mục nào
    2  file dữ liệu sai khuôn / trượt cổng / commit, push trượt  ⇒ KÊU, đừng đẩy
    3  index.html hoặc cây làm việc có thay đổi chưa lưu ⇒ việc của phiên khác, để lượt sau

Dùng:
    them-kien-thuc.py --muc-luc                 # các tab kiến thức và mục đang có
    them-kien-thuc.py --thu  <kien-thuc.json>   # kiểm + dựng trong bộ nhớ, không ghi
    them-kien-thuc.py --nap  <kien-thuc.json>   # kiểm + ghi + commit + push
    them-kien-thuc.py --kiem-trang              # chỉ kiểm toàn trang hiện tại (khoe.py gọi)
    them-kien-thuc.py --tu-kiem [--im]          # bộ ca, gồm ca PHẢI CHẶN
    them-kien-thuc.py --ban-hong                # gỡ từng phép kiểm, bộ ca phải bắt được

⛔ KHÔNG dùng `git add` (index của git dùng chung giữa các phiên, mục 9b): `git commit index.html`.
"""

import argparse
import html
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

GOC = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(GOC, 'index.html')
KQ = '/Users/Huy/Claude/TomTatYouTube/ket-qua'

# Tab con không nhận mục kiến thức: quiz là bài kiểm tra, thuatngu là từ điển (chỉ qua
# them-tu.py), toolsdeep là trang chi tiết từng công cụ có khuôn riêng.
TAB_CAM = {'quiz', 'thuatngu', 'toolsdeep'}
# Tab mới tạo tự động vào dãy nút có tab này.
TAB_NEO_NHOM = 'multiai'

MAU_ID_VIDEO = re.compile(r'^[A-Za-z0-9_-]{11}$')
MAU_ID_MUC = re.compile(r'^[a-z][a-z0-9-]{2,40}$')
MAU_ID_TAB = re.compile(r'^[a-z]{3,20}$')
MAU_NGAY = re.compile(r'^\d{2}/\d{2}/\d{4}$')

# Ngưỡng của 03 tiêu chí QD-387. Ngưỡng chỉ chặn mục cụt, không thay được việc viết tử tế.
GIUP_GI = (30, 240)
BUOC = (2, 7)
TRAN_CON_SO = 10      # quá chừng này nhóm chữ số trong phần thân là còn nặng số liệu tác giả
# Mở bằng chuyện video thay vì việc giúp được gì là trượt tiêu chí (ii).
MO_CAM = ('theo video', 'video ', 'trong video', 'kênh ', 'tác giả')

# Chữ tiếng Anh viết thường mà người Việt đọc là hiểu, không cần dịch.
CHU_QUEN = {
    'app', 'web', 'email', 'file', 'online', 'offline', 'video', 'laptop', 'link', 'mini',
    'like', 'share', 'comment', 'livestream', 'website', 'internet', 'wifi', 'menu', 'logo',
    'slide', 'font', 'icon', 'chat', 'chatbot', 'tiktok', 'youtube', 'facebook', 'zalo',
    'shopee', 'admin', 'password', 'game', 'pdf', 'excel', 'word', 'https', 'http', 'www',
    'marketing', 'online', 'camera', 'clip', 'video', 'free',
}

# Âm tiết tiếng Việt viết không dấu vẫn là chữ ASCII ("trong", "theo", "nhanh"), nên phép dò
# chữ tiếng Anh phải loại chúng ra bằng hình dạng âm tiết, không bằng danh sách.
AM_TIET_VIET = re.compile(
    r'^(ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|b|c|d|g|h|k|l|m|n|p|r|s|t|v|x)?'
    r'[aeiouy]{1,3}(ng|nh|ch|c|m|n|p|t)?$')


class Chan(Exception):
    pass


def nfc(s):
    return unicodedata.normalize('NFC', s or '')


def _nap_them_tu():
    duong = os.path.join(GOC, 'them-tu.py')
    spec = importlib.util.spec_from_file_location('them_tu_hocai', duong)
    if spec is None or spec.loader is None:
        raise Chan('không nạp được %s' % duong)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ── đọc cấu trúc trang ────────────────────────────────────────────────────────────────────

def cac_tab(s):
    """[(tên, đầu, cuối)] của mọi khối subwrap, theo thứ tự trong file."""
    mo = [(m.start(), m.group(1)) for m in
          re.finditer(r'<div class="subwrap" id="sub-([a-z]+)"', s)]
    ra = []
    for i, (a, ten) in enumerate(mo):
        b = mo[i + 1][0] if i + 1 < len(mo) else s.find('</script>', a)
        if ten == mo[-1][1]:
            b = s.find('\n  </div>', s.find('<footer', a)) + len('\n  </div>')
        ra.append((ten, a, b))
    return ra


def tab_kien_thuc(s):
    """Tab nhận mục kiến thức: có mục lục và chân trang, không nằm trong TAB_CAM."""
    ra = {}
    for ten, a, b in cac_tab(s):
        khoi = s[a:b]
        if ten in TAB_CAM:
            continue
        if '<nav class="toc"' in khoi and '<footer' in khoi:
            ra[ten] = (a, b)
    return ra


def muc_trong_tab(khoi):
    """[(id, số, tiêu đề)] các section đánh số trong một tab."""
    return [(m.group(1), int(m.group(2)), re.sub(r'<[^>]+>', '', m.group(3)).strip())
            for m in re.finditer(r'<section id="([^"]+)">\s*<h2><span class="num">(\d+)</span>\s*'
                                 r'([^\n]*?)</h2>', khoi)]


def ten_tab(s, ten):
    m = re.search(r'data-subtab="%s"[^>]*>.*?<span class="st-name">(.*?)</span>' % ten, s)
    return html.unescape(m.group(1)) if m else ten


# ── kiểm nội dung ─────────────────────────────────────────────────────────────────────────

def khoa_tu_dien(s):
    ra = set()
    for k in re.findall(r'<div class="term"[^>]*data-k="([^"]*)"', s):
        ra.update(k.split())
    return ra


def chu_tran(chu, khoa):
    """Chữ nghề tiếng Anh để trần trong một đoạn: viết thường, không có giải thích trong ngoặc
    ngay sau, không nằm trong ngoặc, không có trong từ điển."""
    chu = nfc(chu)
    ra = []
    for m in re.finditer(r'[^\W\d_]+', chu):
        w = m.group(0)
        if not w.isascii() or not w[0].islower() or len(w) < 3 or not w[1:].islower():
            continue                                       # tên riêng kiểu iPhone, macOS
        lw = w.lower()
        if lw in CHU_QUEN or lw in khoa or AM_TIET_VIET.match(lw):
            continue
        truoc, sau = chu[max(0, m.start() - 1):m.start()], chu[m.end():m.end() + 1]
        if truoc in '/.@#-_' and truoc or sau in '.-_' and sau:   # lệnh, tên file, đường dẫn
            continue
        if re.match(r'\s*\(', chu[m.end():]):                    # "plan mode (lập kế hoạch)"
            continue
        if chu[:m.start()].count('(') > chu[:m.start()].count(')'):   # nằm trong ngoặc
            continue
        if chu[:m.start()].count('“') > chu[:m.start()].count('”'):   # nhãn nút trong ngoặc kép
            continue
        if re.search(r'\b[A-Z][A-Za-z]+ $', chu[:m.start()]):          # vế sau tên riêng: Split view
            continue
        ra.append(w)
    return ra


def _cac_chuoi(m):
    ra = [m.get('tieu_de', ''), m.get('giup_gi', ''), m.get('luu_y', '')]
    for k in ('noi_dung', 'y_chinh', 'buoc'):
        ra += [x for x in (m.get(k) or []) if isinstance(x, str)]
    return [x for x in ra if x]


def kiem_mot_muc(m, i, khoa, ids_tom_tat, s):
    ten = 'mục %d' % (i + 1)
    loi = []
    if not isinstance(m, dict):
        return ['%s không phải object' % ten]
    for k, kieu in (('tab', str), ('tieu_de', str), ('giup_gi', str), ('buoc', list),
                    ('nguon', list)):
        if not isinstance(m.get(k), kieu) or not m.get(k):
            loi.append('%s thiếu "%s"' % (ten, k))
    for k in ('noi_dung', 'y_chinh'):
        if k in m and not (isinstance(m[k], list) and all(isinstance(x, str) for x in m[k])):
            loi.append('%s: "%s" phải là danh sách chuỗi' % (ten, k))
    if loi:
        return loi
    if m.get('vao_muc'):
        if 'id' in m:
            loi.append('%s: mục ghép vào "vao_muc" không mang "id" riêng' % ten)
    elif not MAU_ID_MUC.match(str(m.get('id') or '')):
        loi.append('%s: "id" phải là chữ thường không dấu nối gạch, 3-41 ký tự' % ten)
    elif re.search(r'\bid="%s"' % re.escape(m['id']), s):          # NEO-ID-TRUNG
        loi.append('%s: id "%s" đã có trên trang' % (ten, m['id']))

    for chuoi in _cac_chuoi(m):
        if '<' in chuoi or '>' in chuoi:                               # NEO-THE-HTML
            loi.append('%s chứa dấu < hoặc >: chỉ viết chữ, in đậm bằng **...**' % ten)
            break
    td = nfc(m['tieu_de']).strip()
    if not 8 <= len(td) <= 90:
        loi.append('%s: tiêu đề dài %d ký tự, phải 8-90' % (ten, len(td)))
    gg = nfc(m['giup_gi']).strip()
    if not GIUP_GI[0] <= len(gg) <= GIUP_GI[1]:                       # NEO-GIUP-GI
        loi.append('%s: "giup_gi" dài %d ký tự, phải %d-%d' % ((ten, len(gg)) + GIUP_GI))
    if gg.lower().startswith(MO_CAM):
        loi.append('%s: "giup_gi" phải nói việc này giúp được gì, không kể chuyện video' % ten)
    buoc = m['buoc']
    buoc_hong = not BUOC[0] <= len(buoc) <= BUOC[1] or not all(
        isinstance(x, str) and len(nfc(x).strip()) >= 10 for x in buoc)
    if buoc_hong:                                                       # NEO-BUOC
        loi.append('%s: "buoc" phải có %d-%d bước, mỗi bước từ 10 ký tự' % ((ten,) + BUOC))
    so = sum(len(re.findall(r'\d+(?:[.,]\d+)*', nfc(x)))
             for x in (m.get('noi_dung') or []) + (m.get('y_chinh') or []) + [m.get('luu_y', '')])
    if so > TRAN_CON_SO:
        loi.append('%s: phần thân có %d con số, trần %d — bớt số liệu của tác giả video'
                   % (ten, so, TRAN_CON_SO))
    tran = []
    for chuoi in _cac_chuoi(m):                                         # NEO-CHU-TRAN
        tran += chu_tran(chuoi, khoa)
    if tran:
        loi.append('%s có chữ nghề để trần: %s — dịch ngay sau trong ngoặc, hoặc thêm vào '
                   '"thuat_ngu"' % (ten, ', '.join(sorted(set(tran)))))

    nguon = m['nguon']
    if not 1 <= len(nguon) <= 6:
        loi.append('%s: "nguon" phải có 1-6 video' % ten)
    for n in nguon:
        if not isinstance(n, dict):
            loi.append('%s: nguồn phải là object' % ten)
            continue
        vid = str(n.get('id') or '')
        if not MAU_ID_VIDEO.match(vid):                                 # NEO-NGUON
            loi.append('%s: id video "%s" sai khuôn YouTube' % (ten, vid))
            continue
        if vid not in ids_tom_tat:                                      # NEO-DA-TOM-TAT
            loi.append('%s: video %s chưa có trong bản tin nào — chỉ dẫn video đã đọc lời thoại'
                       % (ten, vid))
        if 'watch?v=%s' % vid in s:                                     # NEO-VIDEO-CU
            loi.append('%s: video %s đã có trên trang' % (ten, vid))
        if not (n.get('kenh') or '').strip() or not MAU_NGAY.match(str(n.get('ngay') or '')):
            loi.append('%s: nguồn %s thiếu "kenh" hoặc "ngay" dd/mm/yyyy' % (ten, vid))
        for k in ('kenh', 'ten'):
            if '<' in str(n.get(k) or '') or '>' in str(n.get(k) or ''):
                loi.append('%s: nguồn %s chứa dấu < hoặc >' % (ten, vid))
    return loi


# ── dựng HTML ─────────────────────────────────────────────────────────────────────────────

def chu(x):
    t = html.escape(nfc(x).strip(), quote=False)
    return re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', t)


def dong_nguon(nguon):
    the = []
    for n in nguon:
        nhan = ', '.join(x for x in (n.get('kenh', '').strip(), (n.get('ten') or '').strip(),
                                     n['ngay']) if x)
        the.append('<a href="https://www.youtube.com/watch?v=%s" target="_blank" rel="noopener">'
                   '%s</a>' % (n['id'], chu(nhan)))
    return '    <div class="source-note">Theo video: %s</div>\n' % ' ·\n      '.join(the)


def dung_than(m):
    ra = '    <p class="giup-gi"><b>Giúp gì:</b> %s</p>\n' % chu(m['giup_gi'])
    for p in m.get('noi_dung') or []:
        ra += '    <p>%s</p>\n' % chu(p)
    if m.get('y_chinh'):
        ra += '    <ul class="checklist">\n%s    </ul>\n' % ''.join(
            '      <li>%s</li>\n' % chu(x) for x in m['y_chinh'])
    if (m.get('luu_y') or '').strip():
        ra += '    <div class="tip">⚠️ %s</div>\n' % chu(m['luu_y'])
    ra += ('    <div class="lam-ngay"><b>Làm thử ngay</b>\n      <ol class="steps">\n%s'
           '      </ol>\n    </div>\n') % ''.join('        <li>%s</li>\n' % chu(x) for x in m['buoc'])
    return ra + dong_nguon(m['nguon'])


def tao_tab(s, tm):
    ten_id, ten = tm['id'], nfc(tm['ten']).strip()
    nut = s.find('data-subtab="%s"' % TAB_NEO_NHOM)
    het_hang = s.find('\n      </div>', nut)
    if nut < 0 or het_hang < 0:
        raise Chan('không thấy dãy nút của tab %s để gắn tab mới' % TAB_NEO_NHOM)
    dong_nut = ('\n        <button class="subtab-btn" data-subtab="%s" role="tab" aria-selected='
                '"false" onclick="showSubTab(\'%s\')"><span class="st-num">00</span>'
                '<span class="st-name">%s</span></button>' % (ten_id, ten_id, chu(ten)))
    s = s[:het_hang] + dong_nut + s[het_hang:]
    dem = iter(range(1, 100))
    s = re.sub(r'<span class="st-num">\d+</span>',
               lambda _m: '<span class="st-num">%02d</span>' % next(dem), s)
    khoi = ('  <div class="subwrap" id="sub-%s" hidden>\n\n'
            '  <p class="lead-note"><b>%s.</b> %s</p>\n\n'
            '  <nav class="toc" aria-label="Mục lục">\n    <h2>Mục lục</h2>\n    <ol>\n    </ol>\n'
            '  </nav>\n\n  <footer>\n    Trang cá nhân · Tổng hợp từ video hướng dẫn trên YouTube, '
            'chưa kiểm độc lập từng con số.\n  </footer>\n  </div>\n\n'
            % (ten_id, chu(ten), chu(tm.get('gioi_thieu') or '')))
    neo = s.find('  <div class="subwrap" id="sub-quiz"')
    if neo < 0:
        raise Chan('không thấy tab quiz để đặt tab mới phía trước')
    s = s[:neo] + khoi + s[neo:]
    dong_js = "      quiz: document.getElementById('sub-quiz'),"
    if s.count(dong_js) != 1:
        raise Chan('không thấy đúng một dòng quiz trong bảng subs của showSubTab()')
    s = s.replace(dong_js, "      %s: document.getElementById('sub-%s'),\n%s"
                  % (ten_id, ten_id, dong_js))
    return s


def them_muc(s, m):
    tabs = tab_kien_thuc(s)
    if m['tab'] not in tabs:
        raise Chan('tab "%s" không nhận mục kiến thức (nhận: %s)'
                   % (m['tab'], ', '.join(sorted(tabs))))
    a, b = tabs[m['tab']]
    khoi = s[a:b]
    if m.get('vao_muc'):
        mo = khoi.find('<section id="%s">' % m['vao_muc'])
        if mo < 0:
            raise Chan('mục "%s" không nằm trong tab %s' % (m['vao_muc'], m['tab']))
        dong = khoi.find('</section>', mo)
        chen = '    <h3>%s</h3>\n%s' % (chu(m['tieu_de']), dung_than(m))
        vt = a + dong
        while s[vt - 1] == ' ':          # chèn trước phần thụt lề của thẻ đóng
            vt -= 1
        return s[:vt] + chen + s[vt:]
    muc = muc_trong_tab(khoi)
    so = (max(x[1] for x in muc) + 1) if muc else 1
    sec = ('  <section id="%s">\n    <h2><span class="num">%d</span> %s</h2>\n%s  </section>\n\n'
           % (m['id'], so, chu(m['tieu_de']), dung_than(m)))
    chan = khoi.rfind('\n  <footer>')
    if chan < 0:
        raise Chan('tab %s không có chân trang để chèn mục phía trước' % m['tab'])
    toc_a = khoi.find('<nav class="toc"')
    toc_b = khoi.find('    </ol>', toc_a)
    if toc_a < 0 or toc_b < 0:
        raise Chan('tab %s không có mục lục' % m['tab'])
    li = '      <li><a href="#%s">%s</a></li>\n' % (m['id'], chu(m['tieu_de']))
    khoi = khoi[:toc_b] + li + khoi[toc_b:]
    chan = khoi.rfind('\n  <footer>')
    khoi = khoi[:chan + 1] + sec + khoi[chan + 1:]
    return s[:a] + khoi + s[b:]


# ── kiểm toàn trang ───────────────────────────────────────────────────────────────────────

def khoi_tu_dien(s):
    a = s.find('<div class="subwrap" id="sub-thuatngu"')
    if a < 0:
        raise Chan('mất tab từ điển')
    # Cắt tới thẻ <script đầu tiên sau tab: phía sau là bảng subs của showSubTab(), tạo tab mới
    # sẽ chạm vào đó mà không chạm từ điển. Mọi mục từ phải nằm gọn trong vùng này.
    b = s.find('<script', a)
    vung = s[a:b]
    if b < 0 or vung.count('<div class="term"') != s.count('<div class="term"'):
        raise Chan('vùng từ điển đo lệch: mục từ nằm ngoài tab thuatngu')
    return vung


def kiem_trang(s, goc_tu_dien=None, slug_moi=()):
    """Phép kiểm toàn trang. Trả danh sách lỗi; rỗng là đạt."""
    loi = []
    ids = re.findall(r'\bid="([^"]+)"', s)
    trung = sorted({i for i in ids if ids.count(i) > 1})
    if trung:                                                           # NEO-TRANG-ID
        loi.append('id trùng trên trang: %s' % ', '.join(trung[:6]))

    nut = re.findall(r'data-subtab="([a-z]+)"', s)
    wrap = [t for t, _, _ in cac_tab(s)]
    m_subs = re.search(r'var subs = \{(.*?)\};', s, re.S)
    khoa_subs = re.findall(r'^\s*([a-z]+):', m_subs.group(1), re.M) if m_subs else []
    for t in nut:                                                       # NEO-TAB-CAM
        if t not in wrap:
            loi.append('nút tab "%s" không có khối sub-%s' % (t, t))
        if t not in khoa_subs:
            loi.append('tab "%s" thiếu khoá trong bảng subs của showSubTab() — bấm không có gì '
                       'xảy ra' % t)
    for t in wrap:
        if t not in nut:
            loi.append('khối sub-%s không có nút' % t)
    so_nut = [int(x) for x in re.findall(r'<span class="st-num">(\d+)</span>', s)]
    if so_nut != list(range(1, len(so_nut) + 1)):
        loi.append('số thứ tự tab không liền mạch: %s' % so_nut)

    for t, (a, b) in tab_kien_thuc(s).items():                          # NEO-MUC-LUC
        khoi = s[a:b]
        toc = re.search(r'<nav class="toc".*?</nav>', khoi, re.S)
        href = re.findall(r'href="#([^"]+)"', toc.group(0)) if toc else []
        id_tab = set(re.findall(r'\bid="([^"]+)"', khoi))
        for h in href:
            if h not in id_tab:
                loi.append('mục lục tab %s trỏ tới #%s, không có trong tab' % (t, h))
        muc = muc_trong_tab(khoi)
        id_muc = [x[0] for x in muc]
        if href and id_muc and href != id_muc:
            loi.append('mục lục tab %s lệch thứ tự hoặc thiếu mục so với các section' % t)
        if [x[1] for x in muc] != list(range(1, len(muc) + 1)):
            loi.append('số mục tab %s không liền mạch: %s' % (t, [x[1] for x in muc]))

    for mm in re.finditer(r'<section id="([^"]+)">(.*?)</section>', s, re.S):   # NEO-KHUON
        than = mm.group(2)
        if 'Theo video:' in than and ('class="giup-gi"' not in than or 'class="lam-ngay"' not in than):
            loi.append('mục #%s dẫn video mà thiếu dòng "Giúp gì" hoặc khung "Làm thử ngay"'
                       % mm.group(1))

    if goc_tu_dien is not None:                                         # NEO-TU-DIEN
        moi = khoi_tu_dien(s)
        for slug in slug_moi:
            moi = re.sub(r'\n\n      <div class="term" id="%s".*?</p></div>' % re.escape(slug),
                         '', moi, count=1, flags=re.S)
        if moi != goc_tu_dien:
            loi.append('khối từ điển khác bản đã lưu ngoài các mục vừa thêm — có người sửa tay; '
                       'thuật ngữ chỉ thêm qua them-tu.py')
    return loi


# ── nạp ───────────────────────────────────────────────────────────────────────────────────

def ids_da_tom_tat(thu_muc=KQ):
    ra = set()
    if not os.path.isdir(thu_muc):
        return ra
    for f in os.listdir(thu_muc):
        if f.startswith('ban-tin-') and f.endswith('.md'):
            with open(os.path.join(thu_muc, f), encoding='utf-8') as fh:
                ra.update(re.findall(r'watch\?v=([A-Za-z0-9_-]{11})', fh.read()))
    return ra


def nap_vao(s, d, ids_tom_tat, goc_tu_dien):
    """Hàm thuần: trả (trang mới, tóm tắt). Ném Chan khi trượt bất kỳ phép kiểm nào."""
    if not isinstance(d, dict) or not isinstance(d.get('muc'), list):
        raise Chan('file phải là object có mảng "muc"')
    tt = _nap_them_tu()
    loi = []
    tu_moi = d.get('thuat_ngu') or []
    if not isinstance(tu_moi, list):
        raise Chan('"thuat_ngu" phải là danh sách')
    slug_moi = []
    for t in tu_moi:
        try:
            s, slug = tt.them_mot(s, t.get('tu', ''), t.get('nghia', ''), t.get('giai', ''),
                                  t.get('nhom', ''), t.get('khoa', ''))
            slug_moi.append(slug)
        except tt.Chan as e:
            loi.append('thuật ngữ «%s»: %s' % (t.get('tu'), e))
        except AttributeError:
            loi.append('thuật ngữ phải là object có tu/nghia/giai/nhom')
    khoa = khoa_tu_dien(s)

    tab_da_tao = set()
    for i, m in enumerate(d['muc']):
        tm = m.get('tab_moi') if isinstance(m, dict) else None
        if tm:
            if not isinstance(tm, dict) or not MAU_ID_TAB.match(str(tm.get('id') or '')):
                loi.append('mục %d: "tab_moi.id" phải là 3-20 chữ thường' % (i + 1))
                continue
            if tm['id'] in [t for t, _, _ in cac_tab(s)] or tm['id'] in tab_da_tao:
                loi.append('mục %d: tab "%s" đã có' % (i + 1, tm['id']))
                continue
            if m.get('tab') != tm['id'] or not (tm.get('ten') or '').strip():
                loi.append('mục %d: tab mới phải có "ten" và "tab" trùng "tab_moi.id"' % (i + 1))
                continue
            s = tao_tab(s, tm)
            tab_da_tao.add(tm['id'])
        loi += kiem_mot_muc(m, i, khoa, ids_tom_tat, s)
    if loi:
        raise Chan('\n'.join(loi))

    da_them = []
    for m in d['muc']:
        s = them_muc(s, m)
        for n in m['nguon']:                                            # NEO-LINK-MOI
            if 'href="https://www.youtube.com/watch?v=%s"' % n['id'] not in s:
                raise Chan('mục «%s» dựng xong mà không có link video %s' % (m['tieu_de'], n['id']))
        da_them.append('%s → tab %s%s' % (m['tieu_de'], m['tab'],
                                           (' (ghép vào #%s)' % m['vao_muc']) if m.get('vao_muc')
                                           else ' #%s' % m['id']))
    loi = kiem_trang(s, goc_tu_dien, slug_moi)
    if loi:
        raise Chan('trang sau khi nạp trượt phép kiểm:\n' + '\n'.join(loi))
    return s, da_them + ['thuật ngữ: %s' % t.get('tu') for t in tu_moi]


def git(*args):
    r = subprocess.run(['git', '-C', GOC] + list(args), capture_output=True, text=True)
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def lenh_nap(duong, ghi_that):
    duong = os.path.abspath(duong)
    dau = duong[:-5] + '.da-nap' if duong.endswith('.json') else duong + '.da-nap'
    if ghi_that and os.path.exists(dau):
        print('đã nạp từ trước (%s) — không làm lại' % os.path.basename(dau))
        return 0
    try:
        with open(duong, encoding='utf-8') as f:
            d = json.load(f)
    except Exception as e:
        print('KHÔNG đọc được %s: %r' % (duong, e), file=sys.stderr)
        return 2
    if isinstance(d, dict) and d.get('muc') == [] and not d.get('thuat_ngu'):
        print('file khai không có mục nào: %s' % (d.get('ly_do') or 'không ghi lý do'))
        if ghi_that:
            with open(dau, 'w', encoding='utf-8') as f:
                f.write('rỗng\n')
        return 0

    ma, ra = git('status', '--porcelain')
    # Đọc CẢ mã thoát: `git status` lỗi tạm cũng trả đầu ra rỗng, mà rỗng là tín hiệu "cây sạch".
    if ma != 0:
        print('không đọc được trạng thái git: %s' % ra.strip(), file=sys.stderr)
        return 2
    ban = [x for x in ra.splitlines() if x.strip()]
    if ghi_that and ban:
        print('cây làm việc của Hoc_AI còn thay đổi chưa lưu — dừng, việc của phiên khác:',
              file=sys.stderr)
        for x in ban:
            print('  %s' % x, file=sys.stderr)
        return 3
    ma, goc = git('show', 'HEAD:index.html')
    if ma != 0:
        print('không đọc được index.html ở HEAD: %s' % goc.strip()[-200:], file=sys.stderr)
        return 2
    with open(INDEX, encoding='utf-8') as f:
        s = f.read()
    try:
        moi, tom = nap_vao(s, d, ids_da_tom_tat(), khoi_tu_dien(goc))
    except Chan as e:
        print('CHẶN:\n%s' % e, file=sys.stderr)
        return 2
    for x in tom:
        print('  + %s' % x)
    if not ghi_that:
        print('thử xong, chưa ghi.')
        return 0
    tam = INDEX + '.dangghi'
    with open(tam, 'w', encoding='utf-8') as f:
        f.write(moi)
    os.replace(tam, INDEX)
    ngay = os.path.basename(duong).replace('kien-thuc-', '').replace('.json', '')
    ma, ra = git('commit', 'index.html', '-m',
                 'Kiến thức YouTube %s: thêm %d mục vào AI Guide' % (ngay, len(d['muc'])))
    if ma != 0:
        print('commit trượt: %s' % ra.strip(), file=sys.stderr)
        return 2
    with open(dau, 'w', encoding='utf-8') as f:
        f.write(git('rev-parse', 'HEAD')[1].strip() + '\n')
    ma, ra = git('push', 'origin', 'main')
    if ma != 0:
        print('push trượt (đã commit, lượt đẩy sau sẽ mang theo): %s' % ra.strip(), file=sys.stderr)
        return 2
    print('đã nạp và đẩy — GitHub Pages dựng lại trong khoảng 01 phút')
    return 0


def lenh_muc_luc():
    with open(INDEX, encoding='utf-8') as f:
        s = f.read()
    for t, (a, b) in tab_kien_thuc(s).items():
        print('[%s] %s' % (t, ten_tab(s, t)))
        for i, so, td in muc_trong_tab(s[a:b]):
            print('    %2d · #%s · %s' % (so, i, html.unescape(td)))
    return 0


def lenh_kiem_trang():
    with open(INDEX, encoding='utf-8') as f:
        s = f.read()
    loi = kiem_trang(s)
    for x in loi:
        print('  ✗ %s' % x)
    print('trang AI Guide: %s' % ('ĐẠT' if not loi else '%d lỗi' % len(loi)))
    return 0 if not loi else 1


# ── bộ ca ─────────────────────────────────────────────────────────────────────────────────

ID_GIA = 'AbCdEfGhIj0'
ID_GIA2 = 'ZyXwVuTsRq9'
CA = []


def ca(ten, phai_chan=False):
    def bao(f):
        CA.append((ten, phai_chan, f))
        return f
    return bao


def muc_mau(**doi):
    m = {
        'tab': 'claude', 'id': 'yt-thu-nghiem',
        'tieu_de': 'Mục thử nghiệm dựng trong bộ ca',
        'giup_gi': 'Biết cách giao một việc nhỏ cho AI mà không phải dặn lại nhiều lần.',
        'noi_dung': ['Đoạn mở đầu ngắn, có chữ **in đậm** để đo phép đổi.'],
        'y_chinh': ['Ý thứ nhất viết bằng lời thường.'],
        'buoc': ['Mở cuộc chat mới và dán yêu cầu.', 'Đọc kết quả rồi sửa một lượt.'],
        'nguon': [{'id': ID_GIA, 'kenh': 'Kênh thử', 'ten': 'Video thử', 'ngay': '30/11/2026'}],
    }
    m.update(doi)
    return m


def chay(s, goc, *muc, thuat_ngu=None, ids=None):
    d = {'muc': list(muc)}
    if thuat_ngu:
        d['thuat_ngu'] = thuat_ngu
    return nap_vao(s, d, ids if ids is not None else {ID_GIA, ID_GIA2}, goc)


@ca('01 mục hợp lệ: section mới, mục lục, dòng nguồn, Giúp gì, Làm thử ngay')
def _c01(s, goc):
    moi, _ = chay(s, goc, muc_mau())
    a, b = tab_kien_thuc(moi)['claude']
    khoi = moi[a:b]
    assert '<section id="yt-thu-nghiem">' in khoi
    assert 'href="#yt-thu-nghiem"' in khoi
    assert 'watch?v=%s' % ID_GIA in khoi
    assert '<strong>in đậm</strong>' in khoi
    muc = muc_trong_tab(khoi)
    assert muc[-1][0] == 'yt-thu-nghiem' and muc[-1][1] == len(muc), muc[-1]
    return moi


@ca('02 thiếu nguồn', phai_chan=True)
def _c02(s, goc):
    chay(s, goc, muc_mau(nguon=[]))


@ca('03 id video sai khuôn', phai_chan=True)
def _c03(s, goc):
    chay(s, goc, muc_mau(nguon=[{'id': 'javascript:x', 'kenh': 'K', 'ngay': '30/11/2026'}]),
         ids={'javascript:x'})


@ca('04 video chưa có trong bản tin nào', phai_chan=True)
def _c04(s, goc):
    chay(s, goc, muc_mau(), ids=set())


@ca('05 id mục trùng với id đã có trên trang', phai_chan=True)
def _c05(s, goc):
    chay(s, goc, muc_mau(id='claude-app-moi'))


@ca('06 tab không nhận mục (quiz)', phai_chan=True)
def _c06(s, goc):
    chay(s, goc, muc_mau(tab='quiz'))


@ca('07 Giúp gì cụt', phai_chan=True)
def _c07(s, goc):
    chay(s, goc, muc_mau(giup_gi='Ngắn quá.'))


@ca('08 Giúp gì kể chuyện video', phai_chan=True)
def _c08(s, goc):
    chay(s, goc, muc_mau(giup_gi='Theo video của kênh thử, tác giả dùng AI làm rất nhiều việc.'))


@ca('09 chỉ một bước làm', phai_chan=True)
def _c09(s, goc):
    chay(s, goc, muc_mau(buoc=['Mở cuộc chat mới và dán yêu cầu.']))


@ca('10 chữ nghề để trần', phai_chan=True)
def _c10(s, goc):
    chay(s, goc, muc_mau(y_chinh=['Dựng một funnel cho việc trả lời khách.']))


@ca('11 chữ nghề có giải thích trong ngoặc, chữ đã có trong từ điển, tên riêng: cho qua')
def _c11(s, goc):
    chay(s, goc, muc_mau(y_chinh=['Dựng một workflow (chuỗi bước làm) bằng Claude Code.',
                                  'Viết prompt ngắn, dùng chế độ lập kế hoạch (plan mode).',
                                  'Gõ /context, mở CLAUDE.md, trong trang theo nhanh.',
                                  'Bấm “move from standalone” trên iPhone, mở Split view.']))


@ca('12 chèn thẻ HTML', phai_chan=True)
def _c12(s, goc):
    chay(s, goc, muc_mau(noi_dung=['Bấm vào <b>đây</b> để xem.']))


@ca('13 khối từ điển bị sửa tay', phai_chan=True)
def _c13(s, goc):
    s2 = s.replace('data-cat="ai"', 'data-cat="ai" ', 1)
    chay(s2, goc, muc_mau())


@ca('14 mục lục trỏ tới id không có', phai_chan=True)
def _c14(s, goc):
    s2 = s.replace('<li><a href="#claude-app-moi">', '<li><a href="#khong-co-dau">', 1)
    assert s2 != s
    loi = kiem_trang(s2)
    if loi:
        raise Chan('; '.join(loi))


@ca('15 tab có nút mà thiếu khoá trong bảng subs', phai_chan=True)
def _c15(s, goc):
    s2 = s.replace("      noidung: document.getElementById('sub-noidung'),\n", '', 1)
    assert s2 != s
    loi = kiem_trang(s2)
    if loi:
        raise Chan('; '.join(loi))


@ca('16 ghép vào mục có sẵn: không đổi mục lục, khối nằm trong section')
def _c16(s, goc):
    m = muc_mau(vao_muc='claude-app-moi', tieu_de='Khối ghép thử vào mục sáu')
    del m['id']
    moi, _ = chay(s, goc, m)
    a = moi.find('<section id="claude-app-moi">')
    b = moi.find('</section>', a)
    assert 0 <= moi.find('<h3>Khối ghép thử vào mục sáu</h3>', a) < b
    assert moi.count('<li><a href=') == s.count('<li><a href=')


@ca('17 tạo tab mới: đủ 03 chỗ, số thứ tự tab đánh lại liền mạch')
def _c17(s, goc):
    m = muc_mau(tab='thumoi', tab_moi={'id': 'thumoi', 'ten': 'Tab thử', 'gioi_thieu': 'Giới thiệu.'})
    moi, _ = chay(s, goc, m)
    assert 'data-subtab="thumoi"' in moi and 'id="sub-thumoi"' in moi
    assert "thumoi: document.getElementById('sub-thumoi')" in moi
    so = [int(x) for x in re.findall(r'<span class="st-num">(\d+)</span>', moi)]
    assert so == list(range(1, len(so) + 1)), so
    assert 'yt-thu-nghiem' in moi[moi.find('id="sub-thumoi"'):moi.find('id="sub-quiz"')]


@ca('18 video đã có trên trang', phai_chan=True)
def _c18(s, goc):
    moi, _ = chay(s, goc, muc_mau())
    chay(moi, khoi_tu_dien(moi), muc_mau(id='yt-thu-lan-hai'))


@ca('19 thuật ngữ đi qua them-tu.py, chữ mới thành chữ đã giải nghĩa')
def _c19(s, goc):
    moi, _ = chay(s, goc, muc_mau(y_chinh=['Dựng một zzworkflowthu cho việc trả lời khách.']),
                  thuat_ngu=[{'tu': 'zzworkflowthu', 'nghia': 'chuỗi bước', 'nhom': 'ai',
                              'giai': 'Một chuỗi bước làm lặp lại, dựng ra chỉ để đo bộ ca.'}])
    assert 'id="tu-zzworkflowthu"' in moi


@ca('20 thuật ngữ trùng mục đã có', phai_chan=True)
def _c20(s, goc):
    chay(s, goc, muc_mau(), thuat_ngu=[{'tu': 'token', 'nghia': 'x', 'nhom': 'ai',
                                        'giai': 'Giải nghĩa đủ dài để qua ngưỡng ký tự.'}])


@ca('21 phần thân quá nặng số liệu', phai_chan=True)
def _c21(s, goc):
    chay(s, goc, muc_mau(noi_dung=['Tăng 12%, giảm 34%, 56 người, 78 giờ, 90 ngày, 11 lần, '
                                   '22 tỷ, 33 video, 44 kênh, 55 phút, 66 lượt.']))


@ca('22 mục dẫn video thiếu khung Làm thử ngay', phai_chan=True)
def _c22(s, goc):
    a = s.find('<section id="duong-lui">')
    b = s.find('</section>', a)
    s2 = s[:a] + s[a:b].replace('class="lam-ngay"', 'class="tip"') + s[b:]
    assert s2 != s
    loi = kiem_trang(s2)
    if loi:
        raise Chan('; '.join(loi))


@ca('24 id trùng trên trang', phai_chan=True)
def _c24(s, goc):
    s2 = s.replace('<section id="thoi-quen-ai">', '<span id="duong-lui"></span>\n  <section id="thoi-quen-ai">', 1)
    assert s2 != s
    loi = kiem_trang(s2)
    if loi:
        raise Chan('; '.join(loi))


@ca('23 trang hiện tại đạt phép kiểm toàn trang (đối chứng)')
def _c23(s, goc):
    loi = kiem_trang(s, goc)
    assert not loi, loi


def chay_tu_kiem(im=False):
    with open(INDEX, encoding='utf-8') as f:
        s = f.read()
    goc = khoi_tu_dien(s)
    dat = truot = 0
    for ten, phai_chan, f in CA:
        try:
            f(s, goc)
            if phai_chan:
                print('  ✗ %s — LỌT: đáng lẽ phải bị chặn' % ten)
                truot += 1
            else:
                if not im:
                    print('  ✓ %s' % ten)
                dat += 1
        except Chan as e:
            if phai_chan:
                if not im:
                    print('  ✓ %s — chặn đúng: %s' % (ten, str(e).splitlines()[-1][:110]))
                dat += 1
            else:
                print('  ✗ %s — chặn oan: %s' % (ten, e))
                truot += 1
        except AssertionError as e:
            print('  ✗ %s — sai kết quả: %s' % (ten, e))
            truot += 1
    print('%d/%d ca đạt (%d PHẢI CHẶN).' % (dat, dat + truot, sum(1 for c in CA if c[1])))
    return 0 if truot == 0 else 1


def chay_ban_hong():
    """Gỡ từng phép kiểm (dòng mang nhãn NEO-...) rồi chạy lại bộ ca — bộ ca phải trượt."""
    with open(os.path.abspath(__file__), encoding='utf-8') as f:
        goc = f.read()

    def go(neo):
        dong = [x for x in goc.splitlines(True) if '# ' + neo in x]
        if len(dong) != 1:
            return goc
        d = dong[0]
        thut, than = d[:len(d) - len(d.lstrip())], d.lstrip()
        if than.startswith(('if ', 'elif ')):
            moi = thut + than.split(' ', 1)[0] + ' False:  # gỡ\n'
        elif than.startswith('for '):
            moi = thut + re.match(r'for .+? in ', than).group(0) + '():  # gỡ\n'
        else:
            return goc
        return goc.replace(d, moi, 1)

    # NEO-ID-TRUNG cố ý vắng: id trùng còn bị NEO-TRANG-ID chặn ở phép kiểm toàn trang, nên gỡ
    # riêng nó thì bộ ca vẫn chặn đúng (hai lớp), không phải ca hỏng.
    hong = [(n, go(n)) for n in ('NEO-THE-HTML', 'NEO-GIUP-GI', 'NEO-BUOC',
                                 'NEO-CHU-TRAN', 'NEO-NGUON', 'NEO-DA-TOM-TAT', 'NEO-VIDEO-CU',
                                 'NEO-TRANG-ID', 'NEO-TAB-CAM', 'NEO-MUC-LUC', 'NEO-KHUON',
                                 'NEO-TU-DIEN')]
    thu = tempfile.mkdtemp(prefix='hocai-kt-hong-')
    truot = 0
    try:
        for f in ('them-tu.py', 'index.html'):
            shutil.copy(os.path.join(GOC, f), os.path.join(thu, f))
        for ten, ma in hong:
            if ma == goc:
                print('  ✗ bản hỏng «%s» không khác bản gốc — phép gỡ đã lệch' % ten)
                truot += 1
                continue
            duong = os.path.join(thu, 'hong.py')
            with open(duong, 'w', encoding='utf-8') as f:
                f.write(ma)
            r = subprocess.run([sys.executable, duong, '--tu-kiem', '--im'],
                               capture_output=True, text=True, cwd=thu)
            if r.returncode == 0:
                print('  ✗ bản hỏng «%s» vẫn báo đạt — bộ ca không bắt được lỗi này' % ten)
                truot += 1
            else:
                print('  ✓ bản hỏng «%s» bị bắt' % ten)
    finally:
        shutil.rmtree(thu, ignore_errors=True)
    print('%d/%d bản hỏng đều bị bắt.' % (len(hong) - truot, len(hong)))
    return 0 if truot == 0 else 1


def main():
    p = argparse.ArgumentParser(description='Nạp kiến thức YouTube vào app AI Guide')
    p.add_argument('--nap', metavar='JSON', help='kiểm + ghi + commit + push')
    p.add_argument('--thu', metavar='JSON', help='kiểm + dựng trong bộ nhớ, không ghi')
    p.add_argument('--muc-luc', action='store_true', help='in các tab kiến thức và mục đang có')
    p.add_argument('--kiem-trang', action='store_true', help='chỉ kiểm toàn trang hiện tại')
    p.add_argument('--tu-kiem', action='store_true', help='chạy bộ ca test')
    p.add_argument('--ban-hong', action='store_true', help='gỡ từng phép kiểm, bộ ca phải bắt')
    p.add_argument('--im', action='store_true', help='chỉ in ca trượt')
    a = p.parse_args()
    if a.ban_hong:
        return chay_ban_hong()
    if a.tu_kiem:
        return chay_tu_kiem(im=a.im)
    if a.muc_luc:
        return lenh_muc_luc()
    if a.kiem_trang:
        return lenh_kiem_trang()
    if a.nap or a.thu:
        return lenh_nap(a.nap or a.thu, ghi_that=bool(a.nap))
    p.print_help()
    return 2


if __name__ == '__main__':
    sys.exit(main())
