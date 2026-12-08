import zipfile
import xml.etree.ElementTree as ET
import re
import json
import os
import tempfile
import urllib.request
from datetime import datetime, timedelta

SHEET_ID = '1S2F_UVc9uJRlBMkhPRLO4T3VftW2T6_E1HlNkTVWznA'
EXPORT_URL = f'https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=xlsx'
OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')
os.makedirs(OUT_DIR, exist_ok=True)
XLSX_PATH = os.path.join(tempfile.gettempdir(), 'qlkt_binhluc_latest.xlsx')

NS_MAIN = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
NS_REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
NS_PKG = 'http://schemas.openxmlformats.org/package/2006/relationships'


def col_to_idx(col_str):
    idx = 0
    for ch in col_str:
        idx = idx * 26 + (ord(ch.upper()) - ord('A') + 1)
    return idx - 1


def excel_serial_to_date(serial, fmt_code=''):
    try:
        v = float(serial)
        if 20000 <= v <= 65000:
            dt = datetime(1899, 12, 30) + timedelta(days=v)
            fl = (fmt_code or '').lower()
            if ('m/yyyy' in fl or 'mm/yyyy' in fl) and 'd' not in fl:
                return dt.strftime('%m/%Y')
            return dt.strftime('%d/%m/%Y')
    except Exception:
        pass
    return str(serial)


def clean_num_str(val):
    if val is None:
        return ''
    s = str(val).strip()
    if re.match(r'^-?\d+\.0$', s):
        return s[:-2]
    return s


def to_float(val):
    if val is None or val == '':
        return None
    s = str(val).strip().replace(',', '').replace(' ', '')
    try:
        return float(s)
    except Exception:
        return None


def load_xlsx_sheets(path):
    with zipfile.ZipFile(path) as z:
        style_fmt = {}
        date_styles = set()
        if 'xl/styles.xml' in z.namelist():
            st_root = ET.fromstring(z.read('xl/styles.xml'))
            custom_fmts = {}
            for nf in st_root.findall(f'.//{{{NS_MAIN}}}numFmts/{{{NS_MAIN}}}numFmt'):
                custom_fmts[int(nf.attrib['numFmtId'])] = nf.attrib.get('formatCode', '')
            cell_xfs = st_root.findall(f'.//{{{NS_MAIN}}}cellXfs/{{{NS_MAIN}}}xf')
            for idx, xf in enumerate(cell_xfs):
                nfid = int(xf.attrib.get('numFmtId', 0))
                code = custom_fmts.get(nfid, '')
                cl = code.lower()
                if nfid in (14, 15, 16, 17, 18, 19, 20, 21, 22, 27, 30, 36, 45, 46, 47, 50, 57) or (
                    any(tok in cl for tok in ['yy', 'mm', 'dd']) and '#' not in cl and '0.00' not in cl
                ):
                    date_styles.add(idx)
                    style_fmt[idx] = code

        shared = []
        if 'xl/sharedStrings.xml' in z.namelist():
            ss_root = ET.fromstring(z.read('xl/sharedStrings.xml'))
            for si in ss_root.findall(f'{{{NS_MAIN}}}si'):
                shared.append(''.join(t.text or '' for t in si.iter(f'{{{NS_MAIN}}}t')))

        rels = {}
        rels_root = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
        for rel in rels_root.findall(f'{{{NS_PKG}}}Relationship'):
            rels[rel.attrib['Id']] = rel.attrib['Target']

        wb_root = ET.fromstring(z.read('xl/workbook.xml'))
        result = {}
        for s in wb_root.findall(f'.//{{{NS_MAIN}}}sheet'):
            name = s.attrib['name']
            state = s.attrib.get('state', 'visible')
            if state == 'hidden':
                continue
            rid = s.attrib[f'{{{NS_REL}}}id']
            target = rels[rid]
            if not target.startswith('xl/'):
                target = 'xl/' + target.lstrip('/')
            s_root = ET.fromstring(z.read(target))
            rows = {}
            for row_el in s_root.findall(f'.//{{{NS_MAIN}}}sheetData/{{{NS_MAIN}}}row'):
                r_idx = int(row_el.attrib.get('r', len(rows) + 1))
                rdict = {}
                for c_el in row_el.findall(f'{{{NS_MAIN}}}c'):
                    ref = c_el.attrib.get('r', '')
                    m = re.match(r'^([A-Z]+)(\d+)$', ref)
                    c_idx = col_to_idx(m.group(1)) if m else len(rdict)
                    t = c_el.attrib.get('t', '')
                    s_id = int(c_el.attrib.get('s', -1))
                    v_el = c_el.find(f'{{{NS_MAIN}}}v')
                    is_el = c_el.find(f'{{{NS_MAIN}}}is')
                    val = ''
                    if t == 's' and v_el is not None and v_el.text is not None:
                        val = shared[int(v_el.text)]
                    elif t == 'inlineStr' and is_el is not None:
                        val = ''.join(x.text or '' for x in is_el.iter(f'{{{NS_MAIN}}}t'))
                    elif t == 'b' and v_el is not None:
                        val = 'TRUE' if v_el.text == '1' else 'FALSE'
                    elif v_el is not None and v_el.text is not None:
                        if s_id in date_styles:
                            val = excel_serial_to_date(v_el.text, style_fmt.get(s_id, ''))
                        else:
                            val = v_el.text
                    if val != '':
                        rdict[c_idx] = re.sub(r'\s+', ' ', str(val).replace('\r', ' ').replace('\n', ' ')).strip()
                if rdict:
                    rows[r_idx] = rdict
            result[name] = rows
        return result


def get_c(rd, idx, default=''):
    return rd.get(idx, default).strip() if isinstance(rd.get(idx, default), str) else str(rd.get(idx, default))


def parse_all(sheets):
    data = {
        'meta': {
            'spreadsheetId': SHEET_ID,
            'sourceUrl': f'https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit?gid=2017234728#gid=2017234728',
            'unitName': 'Đội Quản lý Điện lực khu vực Bình Lục',
            'generatedAt': datetime.now().strftime('%d/%m/%Y %H:%M'),
            'sheetsCount': len(sheets),
        }
    }

    # 1. MBA-2025
    mba_rows = []
    for r_idx, rd in sorted(sheets.get('MBA-2025', {}).items()):
        if r_idx < 4:
            continue
        ten_tba = get_c(rd, 8)
        loai_tram = get_c(rd, 1)
        if not ten_tba and not loai_tram:
            continue
        mba_rows.append({
            'stt': clean_num_str(get_c(rd, 0)),
            'loaiTram': loai_tram,
            'capDienAp': clean_num_str(get_c(rd, 2)),
            'loCapDien': get_c(rd, 3),
            'taiSanMBA': get_c(rd, 4),
            'taiSanTBA': get_c(rd, 5),
            'htx': get_c(rd, 6),
            'xaMoi': get_c(rd, 7),
            'tenTBA': ten_tba,
            'maTBA': get_c(rd, 9),
            'tinhTrangVH': get_c(rd, 10),
            'doiQLVH': clean_num_str(get_c(rd, 11)),
            'maCMIS': get_c(rd, 12),
            'tenKHCD': get_c(rd, 13),
            'tenMBA': get_c(rd, 14),
            'chongSetVan': get_c(rd, 15),
            'viTriCSV': get_c(rd, 16),
            'cotDiemDau': get_c(rd, 17),
            'loaiTBA': get_c(rd, 19),
            'maCongTo': get_c(rd, 20),
            'namVH': clean_num_str(get_c(rd, 21)),
            'maTS': get_c(rd, 22),
            'ngayKD': get_c(rd, 23),
            'hanKD': get_c(rd, 24),
            'hsn': clean_num_str(get_c(rd, 25)),
            'soCheTao': get_c(rd, 26),
            'congSuat': to_float(get_c(rd, 27)) or 0,
            'hangSX': get_c(rd, 28) or get_c(rd, 29),
            'kieuMBA': get_c(rd, 30),
            'capDienApMBA': get_c(rd, 31),
            'namSX': clean_num_str(get_c(rd, 32)),
            'soNamVH': clean_num_str(get_c(rd, 33)),
            'toDauDay': get_c(rd, 34),
            'soNac': clean_num_str(get_c(rd, 35)),
            'nacVH': clean_num_str(get_c(rd, 36)),
            'tinhTrangNgoai': get_c(rd, 37),
            'tenKhac': get_c(rd, 38),
            'dcl': get_c(rd, 39),
            'ghiChu': get_c(rd, 40),
            'ngayDuaVH': get_c(rd, 41),
            'suaChua': get_c(rd, 42),
        })
    data['mba'] = mba_rows

    # 2. Recloser
    recloser_rows = []
    for r_idx, rd in sorted(sheets.get('Recloser', {}).items()):
        if r_idx < 3:
            continue
        loai = get_c(rd, 4)
        lo = get_c(rd, 5)
        ten_new = get_c(rd, 9) or get_c(rd, 8) or get_c(rd, 7) or get_c(rd, 0)
        if not loai and not lo:
            continue
        recloser_rows.append({
            'tenCu': get_c(rd, 0),
            'dvql': get_c(rd, 1),
            'trucNhanh': get_c(rd, 2),
            'taiSan': get_c(rd, 3),
            'loaiTB': loai,
            'loCapDien': lo,
            'capDienAp': clean_num_str(get_c(rd, 6)),
            'tenMoi': get_c(rd, 7),
            'ten2025': get_c(rd, 8),
            'ten2026': get_c(rd, 9),
            'tenHienThi': ten_new,
            'viTri': get_c(rd, 10),
            'ngayTN': get_c(rd, 11),
            'hangSX': get_c(rd, 12),
            'serial': get_c(rd, 13),
            'tuDK': get_c(rd, 14),
            'ngayVH': get_c(rd, 15),
            'namSX': get_c(rd, 16),
            'keHoachTN': get_c(rd, 17),
            'capQuang': get_c(rd, 18),
            'ketNoi4G': get_c(rd, 19),
            'nguonTU': clean_num_str(get_c(rd, 20)),
            'diemKetNoiCQ': get_c(rd, 21),
            'phuongThucKN': get_c(rd, 22),
            'duAn': get_c(rd, 23),
            'ghiChu': get_c(rd, 24),
            'tinhTrangVH': get_c(rd, 25),
        })
    data['recloser'] = recloser_rows

    # 3. Thiết bị đóng cắt (has GPS POINT(lng lat)!)
    switchgear_rows = []
    for r_idx, rd in sorted(sheets.get('Thiết bị đóng cắt', {}).items()):
        if r_idx < 2:
            continue
        ten = get_c(rd, 2) or get_c(rd, 10)
        if not ten:
            continue
        geom = get_c(rd, 7)
        lat, lng = None, None
        m = re.search(r'POINT\s*\(\s*([0-9.\-]+)\s+([0-9.\-]+)\s*\)', geom)
        if m:
            lng = float(m.group(1))
            lat = float(m.group(2))
        switchgear_rows.append({
            'loCapDien': clean_num_str(get_c(rd, 0)),
            'capDienAp': clean_num_str(get_c(rd, 1)),
            'tenDoiTuong': ten,
            'loaiTB': get_c(rd, 3),
            'taiSan': get_c(rd, 4),
            'lat': lat,
            'lng': lng,
            'trangThai': clean_num_str(get_c(rd, 8)),
            'maThietBi': get_c(rd, 9),
            'chungLoai': get_c(rd, 11),
            'hangSX': get_c(rd, 12),
            'donViQL': get_c(rd, 13),
            'viTriCot': get_c(rd, 14),
            'diaChi': get_c(rd, 15),
            'phanLoai': get_c(rd, 16),
        })
    data['switchgear'] = switchgear_rows

    # 4. ĐZ (Feeders + Loss + Recloser summary + LV lines)
    dz_feeders = []
    dz_fault_summary = []
    dz_lv = {}
    for r_idx, rd in sorted(sheets.get('ĐZ', {}).items()):
        if 2 <= r_idx <= 12:
            ten_lo = get_c(rd, 1)
            if not ten_lo:
                continue
            dz_feeders.append({
                'stt': clean_num_str(get_c(rd, 0)),
                'tenLo': ten_lo,
                'namVH': get_c(rd, 2),
                'cbm': clean_num_str(get_c(rd, 3)),
                'tongDZ': to_float(get_c(rd, 4)) or 0,
                'trucChinh': to_float(get_c(rd, 5)) or 0,
                'khachHang': to_float(get_c(rd, 6)) or 0,
                'nhanhRe': to_float(get_c(rd, 7)) or 0,
                'tenDuongDay': get_c(rd, 8),
                'tongMBA': int(to_float(get_c(rd, 9)) or 0),
                'dienNhanNemo': to_float(get_c(rd, 10)) or 0,
                'ttDuongDay': to_float(get_c(rd, 11)) or 0,
                'ttMangTaiTBA': to_float(get_c(rd, 12)) or 0,
                'ttKhongTaiTBA': to_float(get_c(rd, 13)) or 0,
                'tongTTDN': to_float(get_c(rd, 14)) or 0,
                'ttNemoPct': to_float(get_c(rd, 15)) or 0,
                'ttThucPct': to_float(get_c(rd, 16)) or 0,
                'dienNhanCMIS': to_float(get_c(rd, 17)) or 0,
                'soSanh': to_float(get_c(rd, 18)) or 0,
            })
        elif 21 <= r_idx <= 30:
            lo = get_c(rd, 2)
            if not lo:
                continue
            dz_fault_summary.append({
                'lo': lo,
                'rclTrucBT': int(to_float(get_c(rd, 5)) or 0),
                'rclTrucHong': int(to_float(get_c(rd, 6)) or 0),
                'rclNhanhBT': int(to_float(get_c(rd, 10)) or 0),
                'rclNhanhHong': int(to_float(get_c(rd, 11)) or 0),
                'viTriHong': get_c(rd, 7) or get_c(rd, 12),
                'duAnSC': get_c(rd, 8) or get_c(rd, 13),
                'tienDoSC': get_c(rd, 9) or get_c(rd, 14),
                'lbsNhanhBT': int(to_float(get_c(rd, 20)) or 0),
                'ghiChu': get_c(rd, 25),
            })
        elif r_idx == 45:
            dz_lv = {
                'trucDayTran': to_float(get_c(rd, 4)) or 0,
                'trucCapBoc': to_float(get_c(rd, 5)) or 0,
                'trucCapNgam': to_float(get_c(rd, 6)) or 0,
                'nhanh3PhaCapBoc': to_float(get_c(rd, 8)) or 0,
                'nhanh1PhaCapBoc': to_float(get_c(rd, 11)) or 0,
            }
            dz_lv['tongHaThe'] = round(
                dz_lv['trucDayTran'] + dz_lv['trucCapBoc'] + dz_lv['trucCapNgam']
                + dz_lv['nhanh3PhaCapBoc'] + dz_lv['nhanh1PhaCapBoc'], 3
            )
    data['dz'] = {'feeders': dz_feeders, 'recloserFaults': dz_fault_summary, 'haThe': dz_lv}

    # 5. Cáp ngầm
    cable_rows = []
    for r_idx, rd in sorted(sheets.get('Cáp ngầm', {}).items()):
        if r_idx < 2:
            continue
        ten = get_c(rd, 4)
        lo = get_c(rd, 1)
        if not ten and not lo:
            continue
        cable_rows.append({
            'stt': clean_num_str(get_c(rd, 0)),
            'lo': lo,
            'capDienAp': clean_num_str(get_c(rd, 2)),
            'maDoanCap': get_c(rd, 3),
            'tenDoanCap': ten,
            'ngayVH': get_c(rd, 5),
            'chungLoaiDauCap': get_c(rd, 6),
            'ngayLamDauCap': get_c(rd, 7),
            'ngayTN': get_c(rd, 8),
            'donViQL': get_c(rd, 9),
            'keHoachTN': get_c(rd, 10),
        })
    data['capNgam'] = cable_rows

    # 6. Ti & Tu
    titu_rows = []
    for sname in ('Ti', 'Tu'):
        for r_idx, rd in sorted(sheets.get(sname, {}).items()):
            if r_idx < 2:
                continue
            ten = get_c(rd, 1)
            cap = clean_num_str(get_c(rd, 2))
            if not ten or not cap:
                continue
            titu_rows.append({
                'loai': sname,
                'stt': clean_num_str(get_c(rd, 0)),
                'tenTB': ten,
                'capDienAp': cap,
                'namSX': clean_num_str(get_c(rd, 3)),
                'namVH': get_c(rd, 4),
                'nhaSX': get_c(rd, 5),
                'lyDo': get_c(rd, 6),
                'duKien': get_c(rd, 7),
            })
    data['titu'] = titu_rows

    # 7. Tụ Bù TA
    tubu_ta = []
    for r_idx, rd in sorted(sheets.get('Tụ Bù TA', {}).items()):
        if r_idx < 5:
            continue
        duong_day = get_c(rd, 1)
        vi_tri = get_c(rd, 3) or get_c(rd, 2)
        if not duong_day and not vi_tri:
            continue
        if 'tổng' in (get_c(rd, 0) + duong_day).lower():
            continue
        tubu_ta.append({
            'stt': clean_num_str(get_c(rd, 0)),
            'duongDay': duong_day,
            'tenThietBi': get_c(rd, 2),
            'viTri': vi_tri,
            'soBoVH': to_float(get_c(rd, 4)) or 0,
            'soBinhVH': to_float(get_c(rd, 5)) or 0,
            'dungLuongBinh': to_float(get_c(rd, 6)) or 0,
            'tongDungLuong': to_float(get_c(rd, 7)) or (to_float(get_c(rd, 22)) or 0),
            'cbm': clean_num_str(get_c(rd, 8)),
            'ngayVH': get_c(rd, 9),
            'soBoHong': to_float(get_c(rd, 10)) or 0,
            'soBoTach': to_float(get_c(rd, 15)) or 0,
            'kieuBu': get_c(rd, 23) or get_c(rd, 24) or 'Cố định',
            'thongSo': get_c(rd, 25),
            'duAn': get_c(rd, 27),
            'tinhTrangTu': get_c(rd, 28),
            'lyDoLoai': get_c(rd, 40),
            'ghiChu': get_c(rd, 41),
        })
    data['tuBuTA'] = tubu_ta

    # 8. Tụ bù KH
    tubu_kh = []
    for r_idx, rd in sorted(sheets.get('Tụ bù KH', {}).items()):
        if r_idx < 6:
            continue
        lo = get_c(rd, 1)
        vi_tri = get_c(rd, 2)
        if not lo and not vi_tri:
            continue
        tubu_kh.append({
            'stt': clean_num_str(get_c(rd, 0)),
            'lo': lo,
            'viTri': vi_tri,
            'soBoVH': to_float(get_c(rd, 3)) or 0,
            'soBinhVH': to_float(get_c(rd, 4)) or 0,
            'dungLuongBinh': to_float(get_c(rd, 5)) or 0,
            'tongDungLuong': to_float(get_c(rd, 6)) or (to_float(get_c(rd, 20)) or 0),
            'ngayVH': clean_num_str(get_c(rd, 7)),
            'soBoHong': to_float(get_c(rd, 8)) or 0,
            'soBoTach': to_float(get_c(rd, 13)) or 0,
            'kieuBu': 'Tự động' if get_c(rd, 22) else ('Không tự động' if get_c(rd, 21) else ''),
            'hangSX': get_c(rd, 23),
            'namLD': clean_num_str(get_c(rd, 26)),
            'duAn': get_c(rd, 28),
            'tinhTrang': get_c(rd, 30) or get_c(rd, 29),
            'ghiChu': get_c(rd, 41) or get_c(rd, 40),
        })
    data['tuBuKH'] = tubu_kh

    # 9. Tụ Bù HA
    tubu_ha = []
    for r_idx, rd in sorted(sheets.get('Tụ Bù HA', {}).items()):
        if r_idx < 4:
            continue
        tba = get_c(rd, 2)
        if not tba:
            continue
        tubu_ha.append({
            'stt': clean_num_str(get_c(rd, 0)),
            'cot': clean_num_str(get_c(rd, 1)),
            'tba': tba,
            'dungLuong': to_float(get_c(rd, 3)) or 0,
            'tinhTrangVH': get_c(rd, 4),
            'tinhTrangTB': get_c(rd, 5),
            'loi': get_c(rd, 6),
            'ghiChu1': get_c(rd, 7),
            'xa': get_c(rd, 8),
            'toQL': clean_num_str(get_c(rd, 9)),
            'danhGiaTT': get_c(rd, 10),
            'danhGiaTH': get_c(rd, 11),
            'ghiChu2': get_c(rd, 12),
        })
    data['tuBuHA'] = tubu_ha

    # 10. Mối nguy TT (forward-fill Lộ)
    mn_tt = []
    last_lo = ''
    for r_idx, rd in sorted(sheets.get('Mối nguy TT', {}).items()):
        if r_idx < 4:
            continue
        lo = get_c(rd, 1)
        if lo:
            last_lo = lo
        vi_tri = get_c(rd, 2)
        giao_cheo = get_c(rd, 3)
        song_song = get_c(rd, 4)
        dau_chap = get_c(rd, 5)
        hai_nguon = get_c(rd, 6)
        may_phat = get_c(rd, 7)
        ghi_chu = get_c(rd, 8)
        if not any([vi_tri, giao_cheo, song_song, dau_chap, hai_nguon, may_phat]):
            continue
        tags = []
        if giao_cheo: tags.append('Giao chéo')
        if song_song: tags.append('Song song')
        if dau_chap: tags.append('Đấu chập/tắt')
        if hai_nguon: tags.append('2 nguồn')
        if may_phat: tags.append('Máy phát')
        mn_tt.append({
            'stt': len(mn_tt) + 1,
            'lo': last_lo,
            'viTri': vi_tri,
            'giaoCheo': giao_cheo,
            'songSong': song_song,
            'dauChap': dau_chap,
            'haiNguon': hai_nguon,
            'mayPhat': may_phat,
            'ghiChu': ghi_chu,
            'loaiNguy': tags,
        })
    data['moiNguyTT'] = mn_tt

    # 11. Mối nguy HT (skip blank rows)
    mn_ht = []
    for r_idx, rd in sorted(sheets.get('Mối nguy HT', {}).items()):
        if r_idx < 4:
            continue
        lo = get_c(rd, 1)
        tba = get_c(rd, 2)
        giao_cheo = get_c(rd, 3)
        song_song = get_c(rd, 4)
        dau_chap = get_c(rd, 5)
        hai_nguon = get_c(rd, 6)
        may_phat = get_c(rd, 7)
        ghi_chu = get_c(rd, 8)
        if not any([tba, giao_cheo, song_song, dau_chap, hai_nguon, may_phat]):
            continue
        tags = []
        if giao_cheo: tags.append('Giao chéo')
        if song_song: tags.append('Song song')
        if dau_chap: tags.append('Đấu chập/tắt')
        if hai_nguon: tags.append('2 nguồn')
        if may_phat: tags.append('Máy phát')
        mn_ht.append({
            'stt': len(mn_ht) + 1,
            'lo': lo,
            'tba': tba,
            'giaoCheo': giao_cheo,
            'songSong': song_song,
            'dauChap': dau_chap,
            'haiNguon': hai_nguon,
            'mayPhat': may_phat,
            'ghiChu': ghi_chu,
            'loaiNguy': tags,
        })
    data['moiNguyHT'] = mn_ht

    # 12. Cột BTS (merge R2-R11 + R30-R39 clean coords + R43-R47 violations)
    bts_sheet = sheets.get('Cột BTS', {})
    # Build violation map by position substring
    violations = []
    for r_idx in range(43, 49):
        rd = bts_sheet.get(r_idx)
        if not rd:
            continue
        vt = get_c(rd, 1)
        if not vt:
            continue
        violations.append({
            'viTri': vt,
            'capDienAp': get_c(rd, 2).replace('□', '').strip(),
            'khoangCachText': get_c(rd, 3),
            'mucDo': get_c(rd, 6).replace('□', '').strip(),
            'nhaMang': get_c(rd, 8),
        })
    bts_rows = []
    for i, r_idx in enumerate(range(2, 12)):
        rd = bts_sheet.get(r_idx)
        if not rd:
            continue
        rd_clean = bts_sheet.get(30 + i, {})
        coord_str = get_c(rd_clean, 3) or get_c(rd, 4)
        if coord_str.startswith('0,'):
            coord_str = get_c(rd_clean, 3)
        lat, lng = None, None
        m = re.match(r'\s*([0-9.\-]+)\s*,\s*([0-9.\-]+)', coord_str)
        if m:
            la, lo_g = float(m.group(1)), float(m.group(2))
            if la > 10 and lo_g > 90:
                lat, lng = la, lo_g
        kc = to_float(get_c(rd, 6)) or 0
        cc = to_float(get_c(rd, 7)) or 0
        vi_tri = get_c(rd, 5)
        # Match violation accurately using normalized location prefix
        vp_info = None
        vt_norm = re.sub(r'\s+', ' ', vi_tri).lower()
        for v in violations:
            v_norm = re.sub(r'\s+', ' ', v['viTri']).lower()
            prefix = vt_norm[:20]
            if prefix and prefix in v_norm:
                vp_info = v
                break
        is_vp = vp_info is not None
        canh_bao_kc = (not is_vp) and (kc > 0 and cc > 0 and kc <= cc)
        bts_rows.append({
            'stt': clean_num_str(get_c(rd, 0)),
            'nhaMang': get_c(rd, 1),
            'xa': get_c(rd, 2),
            'tenCot': get_c(rd, 3) or f'BTS-{i+1}',
            'lat': lat,
            'lng': lng,
            'viTri': vi_tri,
            'khoangCach': kc,
            'chieuCao': cc,
            'viPham': is_vp,
            'mucDoVP': vp_info['mucDo'] if vp_info else ('Cảnh báo KC≤CC' if canh_bao_kc else 'An toàn'),
            'capDienAp': vp_info['capDienAp'] if vp_info else '',
            'tinhTrangXL': 'Đang chờ xử lý' if is_vp else ('Theo dõi' if canh_bao_kc else 'Đạt chuẩn'),
        })
    data['cotBTS'] = bts_rows

    # 13. TĐLL (Tiếp địa lặp lại)
    tdll_rows = []
    for r_idx, rd in sorted(sheets.get('TĐLL', {}).items()):
        if r_idx < 3:
            continue
        cot = get_c(rd, 1)
        tba = get_c(rd, 2)
        if not cot and not tba:
            continue
        tdll_rows.append({
            'stt': clean_num_str(get_c(rd, 0)),
            'cot': cot,
            'tba': tba,
            'xa': get_c(rd, 3),
            'toQL': clean_num_str(get_c(rd, 4)),
            'ghiChu': get_c(rd, 5),
        })
    data['tdll'] = tdll_rows

    # 14. Mã TS (Tài sản cố định)
    mats_rows = []
    for r_idx, rd in sorted(sheets.get('Mã TS', {}).items()):
        if r_idx < 2:
            continue
        so_the = get_c(rd, 1)
        ten_ts = get_c(rd, 3)
        if not so_the and not ten_ts:
            continue
        mats_rows.append({
            'stt': clean_num_str(get_c(rd, 0)),
            'soThe': so_the,
            'maTS': clean_num_str(get_c(rd, 2)),
            'tenTS': ten_ts,
            'tenDZ_TBA': get_c(rd, 4),
            'nguonVon': get_c(rd, 5),
            'soLuong': to_float(get_c(rd, 6)) or 1,
            'nguyenGia': round(to_float(get_c(rd, 7)) or 0),
            'daHaoMon': round(to_float(get_c(rd, 8)) or 0),
            'giaTriConLai': round(to_float(get_c(rd, 9)) or 0),
            'taiKhoan': clean_num_str(get_c(rd, 11)),
            'thoiGianSD': clean_num_str(get_c(rd, 12)),
            'khauHaoThang': round(to_float(get_c(rd, 13)) or 0),
        })
    data['maTS'] = mats_rows

    # 15. Báo cáo định kỳ
    bc_rows = []
    for r_idx, rd in sorted(sheets.get('Báo cáo', {}).items()):
        if r_idx < 2:
            continue
        loai = get_c(rd, 1)
        if not loai:
            continue
        bc_rows.append({
            'stt': clean_num_str(get_c(rd, 0)),
            'loaiBaoCao': loai,
            'ngayBaoCao': clean_num_str(get_c(rd, 2)),
            'trangThai': get_c(rd, 3) or 'Chưa thực hiện',
        })
    data['baoCao'] = bc_rows

    return data


def main():
    print('Downloading latest workbook from Google Sheets...')
    urllib.request.urlretrieve(EXPORT_URL, XLSX_PATH)
    sheets = load_xlsx_sheets(XLSX_PATH)
    data = parse_all(sheets)

    # Save snapshot.json and snapshot.js (works even on file:// without CORS)
    json_path = os.path.join(OUT_DIR, 'snapshot.json')
    js_path = os.path.join(OUT_DIR, 'snapshot.js')
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    with open(js_path, 'w', encoding='utf-8') as f:
        f.write('window.__QLKT_SNAPSHOT__ = ')
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
        f.write(';\n')

    print('=== EXTRACTION SUMMARY ===')
    for k, v in data.items():
        if k == 'meta':
            continue
        if isinstance(v, list):
            print(f'  {k:15s}: {len(v)} records')
        elif isinstance(v, dict):
            print(f'  {k:15s}: ' + ', '.join(f'{sk}={len(sv) if isinstance(sv, list) else sv}' for sk, sv in v.items()))
    print(f'Snapshot JS size: {os.path.getsize(js_path)/1024:.1f} KB')


if __name__ == '__main__':
    main()
