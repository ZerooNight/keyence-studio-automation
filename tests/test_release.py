"""python -X utf8 tests/test_release.py   （不需要 KV STUDIO、VT STUDIO）"""
import sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'examples')]
import check_release as cr


def plan(*args):
    jobs, skipped = cr.plan(cr.arguments(['out', *args]))
    return {j.name.split('：')[0] for j in jobs}, ' '.join(skipped)


class Plan(unittest.TestCase):
    def test_everything(self):
        jobs, skipped = plan('--plc', 'P', '--old-plc', 'O', '--panel', 'n.vfx', '--old-panel', 'o.vfx')
        self.assertEqual(jobs, {'PLC 轉換', '撞名', '人機打開、校驗、擷圖比對', '配不配'})
        self.assertEqual(skipped, '')

    def test_machine_without_a_panel(self):
        jobs, skipped = plan('--plc', 'P', '--old-plc', 'O')
        self.assertEqual(jobs, {'PLC 轉換', '撞名'})
        self.assertIn('人機', skipped)

    def test_panel_without_a_program(self):
        jobs, skipped = plan('--panel', 'n.vfx')
        self.assertEqual(jobs, {'人機打開、校驗'})
        self.assertIn('PLC', skipped)
        self.assertIn('配不配', skipped)
        self.assertIn('舊的人機', skipped)

    def test_no_old_program_means_name_clash_was_not_checked(self):
        jobs, skipped = plan('--plc', 'P')
        self.assertNotIn('撞名', jobs)
        self.assertIn('撞名', skipped)

    def test_two_plcs_one_panel(self):
        jobs, _ = cr.plan(cr.arguments(['out', '--plc', 'A', '--plc', 'B', '--panel', 'n.vfx']))
        self.assertEqual(sum(j.name.startswith('PLC 轉換') for j in jobs), 2)
        self.assertEqual(sum(j.name.startswith('配不配') for j in jobs), 1)

    def test_variable_table_is_only_exported_for_a_panel(self):
        export = lambda *a: [len(c) for j in cr.plan(cr.arguments(['out', '--plc', 'P', *a]))[0] if j.name.startswith('PLC') for c in j.commands]
        self.assertEqual(export(), [3])
        self.assertEqual(export('--panel', 'n.vfx'), [4])

    def test_pairing_without_a_variable_table_is_not_a_pass(self):
        jobs, _ = cr.plan(cr.arguments(['沒有這個資料夾', '--plc', 'P', '--panel', 'n.vfx']))
        ok, said = cr.run(next(j for j in jobs if j.name == '配不配'))
        self.assertIsNone(ok)

    def test_nothing_given(self):
        with self.assertRaises(SystemExit):
            cr.arguments(['out'])


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    unittest.main()
