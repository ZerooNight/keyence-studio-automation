"""python -X utf8 tests/test_vfx.py   （不需要 KV STUDIO、VT STUDIO；存檔那一項要 Node.js）

裡面的檔都是當場做的假檔，沒有真的專案。"""
import os, shutil, struct, sys, tempfile, unittest, zlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'vtstudio')]
import pair
from vfx import BOOL, DINT, STRING, STRUCT, UINT, Vfx

I = lambda *n: struct.pack('<%dI' % len(n), *n)
H = lambda *n: struct.pack('<%dH' % len(n), *n)
S = lambda s: I(len(s) + 1) + (s + '\0').encode('utf-16le') if s else I(0)


def var(name, number, type, struct_no=0, strlen=0, dims='', owner=None):
    return S(name) + I(number) + H(type, struct_no, strlen) + (b'' if owner is None else H(owner)) + S(dims) + S('')


def table(globals, structs=(), members=()):
    x = I(len(globals)) + b''.join(globals) + I(len(structs)) + b''.join(S(n) + H(i) + I(size) for n, i, size in structs)
    return x + I(len(members)) + b''.join(members)


def text(s, x=10, y=20, size=24):
    w = sum(1 if ord(c) < 0x2000 else 2 for c in s) * (size * 2 // 3) + 1
    b = (s + '\0').encode('utf-16le')
    return H(0x86, x, y, w, size) + b'\0' * 4 + H(size * 4) + b'\0' * 20 + H(0x30, len(b)) + b'\0' * 4 + b


def link(plc, type, number):
    b = bytes([0, plc, 0, 0]) + H(type, number >> 16, number & 0xFFFF) + b'\0\0\0\0\1\0'
    return H(8, 0, 7, len(b)) + b


def panel(pages, *tables):
    """pages：{頁號: [元件…]}"""
    pg = b''.join(('頁%d' % no).encode('utf-16le').ljust(66, b'\0') + H(0, slot, 0, 0, 0, no, 0, 0) for slot, no in enumerate(pages))
    sc = b''
    for slot, items in enumerate(pages.values()):
        c = b'IDID' + b'\0' * 128 + b''.join(items) + b'\2\0'
        sc += I(slot, len(c) - 4) + c
    va = b''
    for x in tables:
        z = zlib.compress(x)
        pad = b'\0' * (len(z) % 2)                       # VT STUDIO 補成雙數
        va += I(4 + len(z) + len(pad), 1, len(z)) + z + pad
    return b'\0' * 5000 + b'PG\0\4' + I(16 + len(pg)) + b'\0' * 16 + pg + b'\0' * 4 + b'SC\0\4' + I(len(pages)) + sc + b'VA\0\4' + va + I(0, 0, 0) + b'\0' * 16


TABLE = table([var('Count', 0, UINT), var('Motor', 16, STRUCT, 1, dims='2'), var('Name', 82, STRING, strlen=10)],
              [('MOTOR', 1, 33)], [var('Run', 0, BOOL, owner=1), var('Speed', 1, DINT, owner=1)])
PLC = {'Count': 'UINT', 'Motor[0].Run': 'BOOL', 'Motor[0].Speed': 'DINT', 'Motor[1].Run': 'BOOL', 'Motor[1].Speed': 'DINT', 'Name': 'STRING[10]'}
SPEED1 = 16 + 33 + 1                                  # Motor[1].Speed 的號


class Read(unittest.TestCase):
    def test_leaves_are_named_like_kv_studio_exports_them(self):
        t = Vfx(panel({1: []}, TABLE)).variables()[0]
        self.assertEqual({n: k for n, k, _ in t.leaves()}, PLC)

    def test_find_and_leaves_agree_on_numbers(self):
        t = Vfx(panel({1: []}, TABLE)).variables()[0]
        for name, kind, number in t.leaves():
            self.assertEqual(t.find(name)[1], number, name)

    def test_table_of_odd_and_even_length(self):
        seen = set()
        for i in range(40):
            x = table([var('V%d' % (i * i * 7919), 0, UINT)])
            seen.add(len(zlib.compress(x)) % 2)
            self.assertEqual([len(t.globals) for t in Vfx(panel({1: []}, x, TABLE)).variables()], [1, 3], i)
        self.assertEqual(seen, {0, 1})

    def test_links_say_page_and_plc(self):
        d = Vfx(panel({1: [], 100: [text('速度'), link(0, DINT, SPEED1)]}, TABLE))
        self.assertEqual([(x.page, x.plc, x.type, x.number) for x in d.links()], [(100, 0, DINT, SPEED1)])


class Pair(unittest.TestCase):
    def report(self, links, plc=PLC, tables=(TABLE,), **more):
        return pair.compare(Vfx(panel({100: links}, *tables)), {'plc': {**plc, **more}})

    def test_same_program_has_nothing_to_say(self):
        r = self.report([link(0, DINT, SPEED1)])
        self.assertEqual((r.errors, r.notes, r.checked), ([], [], 1))

    def test_variable_used_on_a_page_but_gone_from_the_plc(self):
        r = self.report([link(0, DINT, SPEED1)], {k: v for k, v in PLC.items() if k != 'Motor[1].Speed'})
        self.assertEqual(len(r.errors), 1)
        self.assertIn('Motor[1].Speed', r.errors[0])
        self.assertIn('100', r.errors[0])

    def test_variable_used_on_a_page_changed_type(self):
        r = self.report([link(0, DINT, SPEED1)], **{'Motor[1].Speed': 'UINT'})
        self.assertEqual(len(r.errors), 1)
        self.assertIn('DINT', r.errors[0])
        self.assertIn('UINT', r.errors[0])

    def test_unused_difference_is_only_a_note(self):
        r = self.report([link(0, DINT, SPEED1)], NewOne='BOOL')
        self.assertEqual(r.errors, [])
        self.assertIn('NewOne', ''.join(r.notes))

    def test_new_variable_in_front_shifts_everything_behind_it(self):
        r = self.report([link(0, DINT, SPEED1)], Alpha='BOOL')            # 全域照名稱排，Alpha 會插到最前面
        self.assertEqual(len(r.errors), 1)
        self.assertIn('Motor[1].Speed', r.errors[0])

    def test_new_member_in_the_middle_shifts_the_ones_behind_it(self):
        plc = {}
        for name, kind in PLC.items():
            if name.endswith('.Speed'):
                plc[name.replace('Speed', 'Alarm')] = 'BOOL'
            plc[name] = kind
        self.assertEqual(len(self.report([link(0, DINT, SPEED1)], plc).errors), 1)
        self.assertEqual(self.report([link(0, UINT, 0)], plc).errors, [])      # Count 在前面，沒有移位

    def test_link_that_points_at_nothing(self):
        r = self.report([link(0, DINT, 9999)])
        self.assertIn('9999', ''.join(r.errors))

    def test_bit_zero_of_a_uint_counts_as_that_uint(self):
        self.assertEqual(self.report([link(0, 0x142, 0)]).errors, [])

    def test_table_not_sorted_by_name(self):
        t = table([var('Zeta', 0, UINT), var('Alpha', 16, UINT)])
        r = self.report([], {'Alpha': 'UINT', 'Zeta': 'UINT'}, (t,))
        self.assertIn('Alpha', ''.join(r.errors))

    def test_two_plcs_each_finds_its_own_table(self):
        other = table([var('Door', 0, BOOL), var('Lamp', 1, BOOL)])
        d = Vfx(panel({100: [link(1, DINT, SPEED1), link(0, BOOL, 1)]}, other, TABLE))
        r = pair.compare(d, {'a': PLC, 'b': {'Door': 'BOOL', 'Lamp': 'BOOL'}})
        self.assertEqual((r.errors, r.matched), ([], {'a': 1, 'b': 0}))

    def test_plc_nobody_gave_is_reported_not_silently_passed(self):
        other = table([var('Door', 0, BOOL)])
        d = Vfx(panel({100: [link(0, DINT, SPEED1), link(1, BOOL, 0)]}, TABLE, other))
        r = pair.compare(d, {'a': PLC})
        self.assertEqual((r.errors, r.checked), ([], 1))
        self.assertIn('[01]', ''.join(r.notes))

    def test_completely_different_program(self):
        r = self.report([link(0, DINT, SPEED1)], {'Other': 'BOOL'})
        self.assertTrue(r.errors)


def crc16(b):
    r = 0
    for x in b:
        r ^= x
        for _ in range(8):
            r = r >> 1 ^ 0xA001 if r & 1 else r >> 1
    return r


def header():
    b = bytearray(H(0) + b'-lh5-' + I(0, 0, 0) + b'\x20\2' + H(0) + b'\0' + H(5) + b'\0' + H(0) + H(8) + b'\1' + b'~VT.t' + H(0))
    b[:2] = H(len(b))
    b[27:29] = H(crc16(b))
    return bytes(b)


@unittest.skipUnless(shutil.which('node'), '沒有 Node.js')
class Save(unittest.TestCase):
    def test_change_one_text_and_nothing_else(self):
        raw = panel({1: [text('不動')], 100: [text('啟動'), link(0, DINT, SPEED1)]}, TABLE)
        with tempfile.TemporaryDirectory() as d:
            ref, out = Path(d, 'ref.vfx'), Path(d, 'out.vfx')
            ref.write_bytes(header())
            doc = Vfx(raw, str(ref))
            doc.retext(100, '啟動', '開始跑')
            doc.save(str(out))
            got = Vfx.open(str(out))
            self.assertEqual([t.text for t in got.texts(100)], ['開始跑'])
            self.assertEqual(got.texts(100)[0].w, 6 * 16 + 1)
            self.assertEqual(got.page(1), doc.page(1))
            self.assertEqual([x.number for x in got.links()], [SPEED1])
            with self.assertRaises(AssertionError):
                doc.save(str(out))                       # 不覆蓋


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    unittest.main()
