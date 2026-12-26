"""交人機檔之前跑這一個：打得開嗎、VT STUDIO 自己的校驗過不過、哪些頁的樣子變了。

用法：python -X utf8 check_panel.py <舊.vfx> <新.vfx> <結果資料夾> [頁…]

<舊> 也可以給上次擷好的資料夾，就不用再擷一次舊的。不給頁號就看全部。
結果資料夾裡會有 old、new 兩批圖，和一頁「前後對照.html」。
有任何一項沒過，結束代碼是 1。變數接得對不對，這裡看不出來，要另外用 vtstudio.py props 看屬性視窗。
"""
import os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'vtstudio')


def run(script, *args):
    p = subprocess.run([sys.executable, '-X', 'utf8', os.path.join(TOOLS, script), *args], capture_output=True, text=True, encoding='utf-8')
    return p.returncode, (p.stdout + p.stderr).strip()


def main(old, new, out, *pages):
    p = lambda s: os.path.join(out, s)
    jobs = {'校驗新的': ('vtstudio.py', 'check', new), '擷新的': ('vtstudio.py', 'sweep', new, p('new'), *pages)}
    if not os.path.isdir(old):
        jobs['擷舊的'] = ('vtstudio.py', 'sweep', old, p('old'), *pages)
    bad = 0
    code, said = run('vtstudio.py', 'open', new)
    print('== 打開\n' + said, flush=True)
    if code:
        return 1
    with ThreadPoolExecutor(2) as pool:                  # 同時開兩個最穩，三個以上會漏畫面
        for name, r in [(n, pool.submit(run, *a)) for n, a in jobs.items()]:
            code, said = r.result()
            print('==', name, '沒過' if code else '好了', '\n' + said, flush=True)
            bad += bool(code)
    code, said = run('imgdiff.py', old if os.path.isdir(old) else p('old'), p('new'), p('前後對照.html'))
    print('== 比對\n' + said)
    return 1 if bad or code else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
