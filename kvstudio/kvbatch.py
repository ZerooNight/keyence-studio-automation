"""開一次 KV STUDIO，連續做一版或好幾版。每一版：改 → 轉換 → 存檔 → 匯出 → 列出跟上一版差在哪 → 存成新資料夾。

用法：python -X utf8 kvbatch.py <來源專案> <結果資料夾> <名稱=改法.py>…

改法.py 裡要有 edit(kv)，寫法看 examples/edit_ladder.py。
有錯誤就停下來，那一版不會存，前面做好的都在。結果資料夾裡：

    v2/              改好的專案，可以直接用 KV STUDIO 打開
    text/v2/         匯出的文字，下一次比對、模擬都用這個
    v2_錯誤.png      停下來時的畫面
"""
import importlib.util, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kvdiff, nameclash
from kvstudio import KvStudio, screenshot


def load(path):
    spec = importlib.util.spec_from_file_location('edit', path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.edit


def main(project, out, *steps):
    steps = [(name, load(path)) for name, path in (s.split('=', 1) for s in steps)]      # 先載入，寫錯字才不會做到一半才發現
    p = lambda *a: os.path.join(out, *a)
    for name in ['原本'] + [n for n, _ in steps]:
        for f in (p(name), p('text', name)):
            if os.path.exists(f):
                sys.exit('已經有了，換一個結果資料夾：' + f)
    os.makedirs(p('text'), exist_ok=True)
    start = time.time()
    say = lambda *a: print('%4d 秒' % (time.time() - start), *a, flush=True)
    with KvStudio(project) as kv:
        r = kv.convert()                          # 還沒轉換過的 ST 框只算一行，行號會跟匯出的對不上
        if not r.ok:
            sys.exit('來源本來就轉換不過：\n' + '\n'.join(r.messages))
        kv.save()
        skipped = kv.export_text(p('text', '原本'))
        say('原本的匯出好了。有密碼、跳過的功能塊：', skipped or '沒有')
        old, known = '原本', set(r.messages)
        for name, edit in steps:
            try:
                edit(kv)
                r = kv.convert()
            except BaseException:
                screenshot(kv.main, p(name + '_錯誤.png'))
                raise
            fresh = [m for m in r.messages if m not in known]
            say(name, '轉換', '沒有錯誤' if r.ok else '失敗', '，多出來的錯誤和警告：', fresh or '沒有')
            if not r.ok:
                screenshot(kv.main, p(name + '_錯誤.png'))
                sys.exit('這一版沒有存')
            kv.save()
            kv.export_text(p('text', name))
            gone, added, _, changed = kvdiff.compare(p('text', old), p('text', name))
            for what, L in (('少了', gone), ('多了', added)):
                if L:
                    print('##', what, '、'.join(L))
            for f, lines in changed.items():
                print('##', f)
                for sign, line in lines:
                    print('  ' + sign, line)
            kv.copy_to(p(name))
            say('存成', p(name))
            for (n, a, b) in nameclash.clashes(p(name), [project]):
                print('!! 「%s」現在是%s，來源裡是%s。舊的還在 PLC 裡的話會傳不進去' % (n, a, b))
            old, known = name, known | set(r.messages)
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) < 4 or not all('=' in s for s in sys.argv[3:]):
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
