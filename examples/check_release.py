"""燒之前跑這一個：PLC 和人機一起查，有什麼就查什麼，沒查的會說。

    PLC 和人機都有    check_release.py 結果 --plc 新專案 --old-plc 放舊版的資料夾 --panel 新.vfx --old-panel 舊.vfx
    沒有人機          check_release.py 結果 --plc 新專案 --old-plc 放舊版的資料夾
    只改了人機        check_release.py 結果 --panel 新.vfx --old-panel 舊.vfx
    人機接兩台 PLC    --plc 寫兩次

PLC：轉換有沒有錯誤、跟舊版有沒有撞名（撞名會傳不進去）。
人機：打得開、数据校验、每一頁跟舊的差在哪。
兩個都有：人機用到的每個變數，這份 PLC 裡都有、型別也一樣。
有一項沒過，結束代碼是 1；沒查的不算沒過，要自己看。全部過了也不代表程式是對的，還是要在機台上照順序試。
"""
import argparse, os, subprocess, sys
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
KV, VT = (os.path.join(HERE, '..', d) for d in ('kvstudio', 'vtstudio'))
Job = namedtuple('Job', 'name commands after')           # after：要等 PLC 的變數表匯出來才能做


def arguments(argv):
    p = argparse.ArgumentParser(usage=__doc__)
    p.add_argument('out')
    p.add_argument('--plc', action='append', default=[])
    p.add_argument('--old-plc', action='append', default=[])
    p.add_argument('--panel')
    p.add_argument('--old-panel')
    a = p.parse_args(argv)
    if not a.plc and not a.panel:
        p.error('--plc 和 --panel 至少要給一個')
    return a


def plan(a):
    """(要做的, 沒查的)"""
    jobs, skipped = [], []
    vars = [os.path.join(a.out, '變數表_%d' % (i + 1)) for i in range(len(a.plc))]
    for project, out in zip(a.plc, vars):
        jobs.append(Job('PLC 轉換：' + project, [(KV, 'kvcheck.py', project, *([out] if a.panel else []))], False))
        if a.old_plc:
            jobs.append(Job('撞名：' + project, [(KV, 'nameclash.py', project, *a.old_plc)], False))
    if a.plc and not a.old_plc:
        skipped.append('撞名：沒有給舊版（--old-plc）。PLC 裡如果燒過別的版本，可能會傳不進去')
    if a.panel and a.old_panel:
        jobs.append(Job('人機打開、校驗、擷圖比對', [(HERE, 'check_panel.py', a.old_panel, a.panel, os.path.join(a.out, '人機'))], False))
    elif a.panel:
        jobs.append(Job('人機打開、校驗', [(VT, 'vtstudio.py', m, a.panel) for m in ('open', 'check')], False))
        skipped.append('畫面有沒有變：沒有給舊的人機（--old-panel）')
    if a.plc and a.panel:
        jobs.append(Job('配不配', [(VT, 'pair.py', a.panel, *(os.path.join(v, 'Variable.txt') for v in vars))], True))
    elif a.plc:
        skipped.append('人機：沒有給（--panel）。這台沒有人機的話不用管；有的話，變數改過要連人機一起查')
    else:
        skipped.append('PLC、人機跟 PLC 配不配：沒有給 PLC（--plc）')
    return jobs, skipped


def run(job):
    """(過了嗎, 說了什麼)。沒辦法查的是 None，不算過"""
    if job.after:
        missing = [f for f in job.commands[0][3:] if not os.path.exists(f)]
        if missing:
            return None, '沒有變數表，不能比：' + '、'.join(missing)
    said = []
    for folder, script, *args in job.commands:
        p = subprocess.run([sys.executable, '-X', 'utf8', os.path.join(folder, script), *args], capture_output=True, text=True, encoding='utf-8')
        said.append((p.stdout + p.stderr).strip())
        if p.returncode:
            return False, '\n'.join(said)
    return True, '\n'.join(said)


def main(argv):
    a = arguments(argv)
    if os.path.exists(a.out) and os.listdir(a.out):
        sys.exit('結果資料夾要是空的：' + a.out)
    os.makedirs(a.out, exist_ok=True)
    jobs, skipped = plan(a)
    results = []
    with ThreadPoolExecutor(2) as pool:                  # 同時開兩個最穩
        for later in (False, True):
            part = [j for j in jobs if j.after == later]
            for job, (ok, said) in zip(part, pool.map(run, part)):
                print('==', job.name, '\n' + said, flush=True)
                results.append((ok, job.name))
    print('\n== 結果')
    for ok, name in results:
        print({True: '過　　', False: '沒過　', None: '沒查　'}[ok], name)
    for s in skipped:
        print('沒查　', s)
    return 1 if any(ok is False for ok, _ in results) else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main(sys.argv[1:]))
