"""比兩個人機檔：新的打得開嗎、哪些頁的樣子變了。

用法：python -X utf8 check_panel.py <舊.vfx> <新.vfx> <放擷圖的資料夾> [頁…]
不給頁號就看全部，一百頁的檔一份大約要 6 分鐘。
"""
import os, subprocess, sys
TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'vtstudio')


def run(script, *args):
    return subprocess.run([sys.executable, '-X', 'utf8', os.path.join(TOOLS, script), *args]).returncode


if __name__ == '__main__':
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    old, new, out, *pages = sys.argv[1:]
    if run('vtstudio.py', 'open', new):
        sys.exit(1)
    for f, d in ((old, 'old'), (new, 'new')):
        if run('vtstudio.py', 'sweep', f, os.path.join(out, d), *pages):
            sys.exit(1)
    run('imgdiff.py', os.path.join(out, 'old'), os.path.join(out, 'new'))
