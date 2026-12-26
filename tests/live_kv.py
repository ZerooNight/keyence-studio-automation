"""真的開 KV STUDIO，把每個動作做一次，再全部拆掉，確認專案跟原本一樣。

用法：python -X utf8 live_kv.py <專案資料夾>

只動複本，做完就丟。換了版本、語言、螢幕大小，先跑這個，哪個動作的位置不對就停在那裡。
KEYENCE 附的範例就能測一部分（階梯圖、注釋、模組、替換）。範例是用「標號」寫的，沒有 ST 也沒有結構；
要全部都測，給一個用「變數」寫的 KV-8000 專案。
範例大約 1 分半；大的專案要十幾分鐘，時間都花在匯出。
"""
import os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'kvstudio'))
import kvdiff, kvparse
from kvstudio import KvStudio, screenshot

M, FB, T, G = '工具測試程式', 'FB_TOOLTEST', '工具測試型', '工具測試'
ST = 'IF MR105 THEN\n    MR106 := TRUE;\nELSE\n    MR106 := FALSE;\nEND_IF;\nDM100 := 1;'
START = time.time()


def step(*a):
    print('%4d 秒' % (time.time() - START), *a, flush=True)


def converted(kv, known):
    r = kv.convert()
    assert r.ok, r.messages
    fresh = [m for m in r.messages if m not in known]
    kv.save()
    return fresh


def main(project):
    with tempfile.TemporaryDirectory() as tmp, KvStudio(project) as kv:
        p = lambda s: os.path.join(tmp, s)
        see = lambda name, f=M: Path(p(name), f + '.txt').read_text('utf-8')
        try:
            variables = '結構' in kv.names(0)
            first = kv.convert()
            assert first.ok, first.messages
            kv.save()
            skipped = kv.export_text(p('a'))
            step('打開、轉換、匯出。跳過的功能塊：', skipped or '沒有')

            kv.add_module(M)
            kv.open_module(M)
            kv.insert_rung(1, 'END\nENDH')
            kv.insert_rung(1, ';第一段注釋\nLD MR100\nOUT MR101\nLD MR102\nOUT MR103')
            n, now = kv.find_rung(3, 'OUT MR101')
            kv.replace_rung(n, now, now.replace('LD MR100', 'LD MR100\nANB MR104'))
            n, now = kv.find_rung(3, 'OUT MR103')
            kv.delete_rung(n, now)
            kv.set_comment(1, '第一段注釋', '換過的注釋')
            step('加模組、插入、換掉、刪掉、改注釋')
            if variables:
                line = kv.find_rung(3, 'END')[0]
                kv.insert_st(line, ST)
            converted(kv, first.messages)
            kv.export_text(p('b'))
            t = see('b')
            assert 'IF MR100 AND /MR104 THEN OUT MR101' in t and 'MR103' not in t, t
            assert '換過的注釋' in t and '第一段' not in t, t
            step('匯出的字跟打進去的一樣')

            if variables:
                (line, code), = kvparse.st_blocks(p('b') + '/%s.txt' % M).items()
                assert code == ST, code
                kv.open_module(M)
                kv.edit_st(line, code, [('before', 'IF MR105 THEN', 'DM101 := 2;'), ('replace', 'MR106 := TRUE;', 'MR106 := MR107;'),
                                        ('delete', 'DM100 := 1;', ''), ('append', 'END_IF;', '   // 結束')])
                converted(kv, first.messages)
                kv.export_text(p('c'))
                (line, code), = kvparse.st_blocks(p('c') + '/%s.txt' % M).items()
                want = 'DM101 := 2;\n' + ST.replace(':= TRUE', ':= MR107').replace('END_IF;\nDM100 := 1;', 'END_IF;   // 結束')
                assert code == want, code
                step('插入 ST、改 ST：前面加、換掉、刪掉、接在後面')

            kv.open_module(M)
            r = kv.replace_device([('MR101', 'MR111')]) + kv.replace_text([('換過的', '全部替換的')])
            assert len(r) == 2, r
            kv.rename_module(M, M + '2')
            step('整個專案替換元件和文字、模組改名', [x[2] for x in r])

            if variables:
                kv.add_struct(T, [('計數', 'INT'), ('開', 'BOOL')])
                kv.add_member(T, '名稱', 'STRING[20]')
                kv.add_global(G, T, retain=True)
                kv.add_global(G + '2', 'INT')
                kv.open_module(M + '2')
                kv.add_local('多的', 'BOOL')
                kv.add_local('區域', 'BOOL')
                kv.add_fb(FB, [('入', 'IN', 'BOOL'), ('出', 'OUT', 'BOOL')])
                kv.open_module(FB)
                kv.insert_rung(1, 'LD 入\nOUT 出\nEND\nENDH') if 'END' not in kv.read_rung(1) else kv.insert_rung(1, 'LD 入\nOUT 出')
                kv.add_local('裡面', 'BOOL', fb=True)
                kv.open_module(M + '2')
                kv.insert_rung(1, 'LD %s.開\nOUT 區域' % G)
                step('加結構、成員、全域變數、區域變數、功能塊')
                converted(kv, first.messages)
                kv.rename_member(T, '開', '打開')
                kv.rename_struct(T, T + '2')
                kv.open_module(M + '2')
                kv.delete_local('多的')
                kv.delete_member(T + '2', '名稱')
                kv.delete_global(G + '2')
                converted(kv, first.messages)
                files = kv.export_vars(p('vars'))
                rows = [l.split('\t') for l in Path(p('vars'), 'Variable.txt').read_text('utf-16').splitlines()]
                mine = {(r[0], r[1]): (r[2], r[5]) for r in rows if '工具測試' in r[0] + r[1] or r[0] == FB}
                assert T + '2.txt' in files, files
                want = {('全域', G + '.計數'): ('INT', 'TRUE'), ('全域', G + '.打開'): ('BOOL', 'TRUE')}      # 結構只列到最裡面的成員
                assert {k: v for k, v in mine.items() if k[0] == '全域'} == want, mine
                assert (M + '2', '區域') in mine and (M + '2', '多的') not in mine and (FB, '裡面') in mine, mine
                step('改名、刪掉、匯出變數，都對')
            converted(kv, first.messages)
            kv.export_text(p('d'))
            t = see('d', M + '2')
            assert 'OUT MR111' in t and '全部替換的注釋' in t, t
            if variables:
                assert 'IF %s.打開 THEN OUT 區域' % G in t, t
                assert 'IF 入 THEN OUT 出' in see('d', FB), see('d', FB)

            kv.delete_module(M + '2')
            if variables:
                kv.delete_module(FB)
                kv.delete_global(G)
                kv.delete_struct(T + '2')
            fresh = converted(kv, first.messages)
            kv.export_text(p('e'))
            gone, added, same, changed = kvdiff.compare(p('a'), p('e'))
            assert not (gone or added or changed or fresh), (gone, added, changed, fresh)
            kv.copy_to(p('copy'))
            step('全部拆掉，跟原本逐行一樣（%d 個模組）' % same)
        except BaseException:
            screenshot(kv.main, 'live_kv_錯誤.png')
            print('停在這裡，畫面存成 live_kv_錯誤.png。視窗：', [kv.describe(h) for h in kv.popups()])
            raise
    print('全部都對' + ('' if variables else '。這個專案是用「標號」寫的，ST、結構、變數沒有測'))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
