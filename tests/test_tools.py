"""python -X utf8 tests/test_tools.py   （不需要 KV STUDIO、VT STUDIO）"""
import os, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'kvstudio'), str(ROOT / 'vtstudio')]
import hiddenwin, imgdiff, kvdiff, kvparse
from kvstudio import KvStudio


def page(*rows):
    """照匯出的樣子排一條迴路。一格是 'LOAD X'、'LINE'、'BLANK'、'RLINE n'、'LLINE n'、'COIL X'，前面加 v／^ 是往下／往上的直線"""
    out = []
    for i, row in enumerate(rows):
        tds = ''
        for c in row + ['BLANK'] * (10 - len(row)):
            v = {'v': 'VlineDown', '^': 'VlineUp'}.get(c[0], '')
            k, _, op = c.lstrip('v^').partition(' ')
            tds += '<td class = "%s"><img src = "./Images/%s.png">' % (k, k)
            tds += '<img src = "./Images/VLINE.png" class = "%s">' % v if v else ''
            tds += '<div class = "Operand" title = "%s"></div></td>' % op if op else '</td>'
        out.append('<tr%s><td class = "HEADER LINENO"><span>%05d</span></td>%s<td class="BUSLINE"></td></tr>' % ('' if i else ' class = "BlockTop"', i + 1, tds))
    return '<table>%s</table>' % ''.join(out)


class Parse(unittest.TestCase):
    def folded(self, times):
        rows, n = [['LOAD A0'] + ['LINE'] * 8 + ['RLINE 0']], 0
        for n in range(1, times):
            rows.append(['LLINE %d' % (n - 1), 'LOAD A%d' % n] + ['LINE'] * 7 + ['RLINE %d' % n])
        rows.append(['LLINE %d' % n, 'LOAD Z'] + ['LINE'] * 7 + ['COIL OUT1'])
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, 'M.html')
            p.write_text(page(*rows), 'utf-8')
            return kvparse.to_text('M', kvparse.parse_file(p))

    def test_rung_folded_once(self):
        self.assertIn('IF A0 AND Z THEN OUT OUT1', self.folded(1))

    def test_rung_folded_several_times_keeps_every_condition(self):
        self.assertIn('IF A0 AND A1 AND A2 AND Z THEN OUT OUT1', self.folded(3))


class Plan(unittest.TestCase):
    """寫好的草稿和匯出的文字逐行比：轉換沒有錯誤，不代表打進去的字是對的"""
    def compare(self, a, b, **k):
        with tempfile.TemporaryDirectory() as d:
            for n, t in (('a', a), ('b', b)):
                os.mkdir(os.path.join(d, n))
                Path(d, n, 'M.txt').write_text(t, 'utf-8')
            return kvdiff.compare(os.path.join(d, 'a'), os.path.join(d, 'b'), **k)[3]

    def test_spacing_is_ignored_when_asked(self):
        a = '[00001] <ST>\n    | IF a THEN\n    |     b := 1;\n\n    </ST>'
        b = '[00007] <ST>\n    | IF a  THEN\n    | b := 1;\n    </ST>\n'
        self.assertEqual(self.compare(a, b, loose=True), {})
        self.assertIn('M.txt', self.compare(a, b))

    def test_a_lost_character_is_still_found(self):
        self.assertEqual(self.compare('[00001] IF A THEN MOV #10 B', '[00001] IF A THEN MOV #1 B', loose=True),
                         {'M.txt': [('-', '[00001] IF A THEN MOV #10 B'), ('+', '[00001] IF A THEN MOV #1 B')]})


class Names(unittest.TestCase):
    """普通傳送不會刪掉 PLC 裡的舊程式，新結構跟舊程式同名就傳不進去"""
    def project(self, d, *files):
        os.makedirs(d)
        for f in ('P.kpr', *files):
            Path(d, f).write_text('')
        return d

    def test_new_struct_named_like_an_old_program(self):
        import nameclash
        with tempfile.TemporaryDirectory() as d:
            old = self.project(os.path.join(d, 'old', 'v1'), 'Main.mod', 'Panel.mod', 'FB1.kfb', 'Data.kst')
            new = self.project(os.path.join(d, 'new'), 'Main.mod', 'FB1.kfb', 'PANEL.kst', 'Data.kst')
            self.assertEqual(nameclash.clashes(new, [old]), {('PANEL', '結構', '程式'): [old]})
            self.assertEqual(nameclash.projects(os.path.join(d, 'old')), [old])
            self.assertEqual(nameclash.main(new, os.path.join(d, 'old')), 1)
            self.project(os.path.join(d, 'old', 'v2'), 'Main.mod', 'Data.kst')
            self.assertEqual(nameclash.main(old, os.path.join(d, 'old')), 0)

    def test_full_width_letters_count_as_the_same_name(self):
        import nameclash
        with tempfile.TemporaryDirectory() as d:
            old, new = self.project(os.path.join(d, 'o'), 'ＨＭＩ１.kst'), self.project(os.path.join(d, 'n'), 'hmi1.mod')
            self.assertEqual(list(nameclash.clashes(new, [old])), [('hmi1', '程式', '結構')])


class Fake(KvStudio):
    """不開 KV STUDIO，只測「等到什麼時候才算好」"""
    def __init__(self, titles, project):
        self.titles, self.project, self.clicks = list(titles), project, 0

    def title(self):
        return self.titles.pop(0) if len(self.titles) > 1 else self.titles[0]

    def click(self, *a, **k):
        self.clicks += 1

    def wait(self, seconds, until=None):
        for _ in range(200 if until else 0):
            r = until()
            if r:
                return r

    main = popups = dialogs = lambda self, *a: []


class Save(unittest.TestCase):
    def test_blank_title_is_not_saved_yet(self):
        """存檔的瞬間標題是空白的，那時候檔案還是舊的"""
        with tempfile.TemporaryDirectory() as d:
            Path(d, 'P.kpr').write_text('')
            kv = Fake(['KV STUDIO -[P *]', '', '', 'KV STUDIO -[P *]', 'KV STUDIO -[P]'], d)
            kv.save()
            self.assertEqual(kv.titles, ['KV STUDIO -[P]'])

    def test_never_saved_is_an_error(self):
        with tempfile.TemporaryDirectory() as d, self.assertRaises(Exception):
            Fake(['KV STUDIO -[P *]'], d).save()


class Images(unittest.TestCase):
    def shot(self, path, *boxes):
        a = bytearray(b'\xff' * 200 * 100 * 3)
        for x, y, w, h, v in boxes:
            for j in range(y, y + h):
                a[(j * 200 + x) * 3:(j * 200 + x + w) * 3] = bytes([v]) * w * 3
        hiddenwin.write_png(path, 200, 100, bytes(a))
        return path

    def test_faint_edges_are_told_apart_from_real_changes(self):
        with tempfile.TemporaryDirectory() as d:
            p = lambda n: os.path.join(d, n)
            old = self.shot(p('a.png'), (10, 10, 50, 20, 0))
            self.assertIsNone(imgdiff.diff(old, self.shot(p('b.png'), (10, 10, 50, 20, 0))))
            self.assertEqual(imgdiff.diff(old, self.shot(p('c.png'), (10, 10, 50, 20, 8))), ((10, 10, 59, 29), 0))
            box, n = imgdiff.diff(old, self.shot(p('d.png'), (10, 10, 50, 20, 0), (100, 50, 20, 10, 0)))
            self.assertEqual((box, n), ((100, 50, 119, 59), 200))

    def test_missing_pages_are_reported(self):
        """同時開太多個會漏擷，沒算張數的話看起來像全部一樣"""
        with tempfile.TemporaryDirectory() as d:
            for n in ('old', 'new'):
                os.mkdir(os.path.join(d, n))
                self.shot(os.path.join(d, n, '00_1.png'))
            self.shot(os.path.join(d, 'old', '00_2.png'))
            r = imgdiff.compare(os.path.join(d, 'old'), os.path.join(d, 'new'))
            self.assertEqual((r.gone, r.added, r.same, r.changed), (['00_2.png'], [], 1, {}))

    def test_page_shows_only_what_changed(self):
        with tempfile.TemporaryDirectory() as d:
            for n, box in (('old', (10, 10, 50, 20, 0)), ('new', (10, 10, 50, 40, 0))):
                os.mkdir(os.path.join(d, n))
                self.shot(os.path.join(d, n, 'same.png'))
                self.shot(os.path.join(d, n, 'moved.png'), box)
            old, new, page = (os.path.join(d, n) for n in ('old', 'new', 'p.html'))
            imgdiff.write_page(page, old, new, imgdiff.compare(old, new))
            t = Path(page).read_text('utf-8')
            self.assertEqual((t.count('src="old/moved.png"'), t.count('src="new/moved.png"'), 'same.png' in t), (1, 1, False))
            self.assertIn('left:5.00%;top:30.00%;width:25.00%;height:20.00%', t)


class NothingToCompare(unittest.TestCase):
    def test_folder_without_old_projects_is_not_a_pass(self):
        import nameclash
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(nameclash.main(d, d), 1)


if __name__ == '__main__':
    unittest.main()
