"""python -X utf8 tests/test_sim.py   （不需要 KV STUDIO）"""
import os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'kvstudio'))
import kvdiff, kvparse
from ladder_sim import Ladder
from st_sim import Vars, run


class St(unittest.TestCase):
    def test_control_flow(self):
        v = run("""
            FOR i := 1 TO 5 DO 格[i] := i * i; END_FOR;
            CASE 格[2] OF
                1, 2: 名稱 := '小';
                3..9: 名稱 := '中'; 命中 := TRUE;
            ELSE 名稱 := '大';
            END_CASE;
            IF 名稱 = '中' AND NOT 停 THEN 結果 := 格[i - 1] MOD 7; ELSIF 停 THEN 結果 := 99; END_IF;
            WHILE 計數 < 4 DO 計數 := 計數 + 1; END_WHILE;   // 註解
        """, Vars())
        self.assertEqual((v['格[5]'], v['名稱'], v['命中'], v['結果'], v['計數']), (25, '中', True, 16 % 7, 4))

    def test_names_ignore_case(self):
        self.assertEqual(run('Lamp.On := TRUE;', Vars())['lamp.on'], True)

    def test_countdown(self):
        self.assertEqual(run('FOR i := 3 TO 1 BY -1 DO s := s * 10 + i; END_FOR;', Vars())['s'], 321)


class Rungs(unittest.TestCase):
    def test_edges_and_latch(self):
        s = Ladder('[00001] IF ↑按鈕 AND /停止 THEN SET 運轉\n[00002] IF 停止 THEN RES 運轉\n[00003] IF 運轉 THEN ↑INC 次數')
        s.V['按鈕'] = True
        s.run(3)
        self.assertEqual((s.V['運轉'], s.V['次數']), (True, 1))
        s.V['停止'] = True
        s.run(1)
        s.V['停止'] = False
        s.run(2)
        self.assertFalse(s.V['運轉'])          # 按鈕一直壓著，沒有新的上升沿

    def test_shot_keeps_running_but_ondl_stops(self):
        """拿 SHOT 當逾時會誤報的原因：條件沒了它還在走"""
        s = Ladder('[00001] IF 等待 THEN SHOT #10 脈波\n[00002] IF 等待 THEN ONDL #10 逾時')
        s.V['等待'] = True
        s.run(5)
        s.V['等待'] = False
        s.run(2)
        self.assertEqual((s.V['脈波'], s.V['逾時']), (True, False))
        s.run(10)
        self.assertFalse(s.V['脈波'])
        s.V['等待'] = True
        s.run(11)
        self.assertTrue(s.V['逾時'])

    def test_step_sequence_with_st(self):
        s = Ladder('[00001] IF [步 = #0] AND 啟動 THEN DW #10 步\n[00002] IF [步 >= #10] THEN <ST>\n        | 計 := 計 + 1;\n        | IF 計 >= 3 THEN 步 := 20; END_IF;\n        </ST>\n[00006] IF ([步 = #20] OR 手動) AND NOT(急停) THEN OUT 完成')
        s.V['啟動'] = True
        s.run(5)
        self.assertEqual((s.V['步'], s.V['完成']), (20, True))
        s.V['急停'] = True
        s.run(1)
        self.assertFalse(s.V['完成'])

    def test_unknown_instruction_is_not_silent(self):
        with self.assertRaises(NotImplementedError):
            Ladder('[00001] IF A THEN FROM #1 #2 DM0')
        self.assertEqual(Ladder('[00001] IF A THEN FROM #1 #2 DM0', strict=False).skipped, [(1, 'FROM #1 #2 DM0')])


class Text(unittest.TestCase):
    def test_diff_ignores_line_numbers(self):
        with tempfile.TemporaryDirectory() as d:
            for n, t in (('a', '[00001] IF A THEN OUT B\n[00002] IF C THEN OUT D'), ('b', '[00001] IF X THEN OUT Y\n[00002] IF A THEN OUT B\n[00003] IF C THEN SET D')):
                os.mkdir(os.path.join(d, n))
                Path(d, n, 'M.txt').write_text(t, 'utf-8')
            ch = kvdiff.compare(os.path.join(d, 'a'), os.path.join(d, 'b'))[3]['M.txt']
            self.assertEqual([s for s, _ in ch], ['+', '-', '+'])

    def test_st_blocks(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'M.txt')
            Path(p).write_text('##### M\n[00005] <ST>\n    | IF a THEN\n    |     b := 1;\n    | END_IF;\n    </ST>', 'utf-8')
            self.assertEqual(kvparse.st_blocks(p), {5: 'IF a THEN\n    b := 1;\nEND_IF;'})


if __name__ == '__main__':
    unittest.main()
