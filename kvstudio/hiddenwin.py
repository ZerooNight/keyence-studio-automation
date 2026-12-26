"""在另一個看不到的 Windows 桌面上開程式，用視窗訊息操作它。

- 不搶滑鼠、不搶焦點，使用者可以繼續用自己的電腦。
- 只會列出、點擊、關閉「自己開的那個程序」的視窗。
- 只用 Python 標準函式庫。
"""
import ctypes as C, os, shutil, struct, tempfile, time, zlib
from ctypes import wintypes as W

U = C.WinDLL('user32', use_last_error=True)
K = C.WinDLL('kernel32', use_last_error=True)
G = C.WinDLL('gdi32')
ENUM = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)

U.CreateDesktopW.restype = W.HANDLE
U.CreateDesktopW.argtypes = [W.LPCWSTR, W.LPCWSTR, C.c_void_p, W.DWORD, W.DWORD, C.c_void_p]
U.SetThreadDesktop.argtypes = [W.HANDLE]
U.EnumDesktopWindows.argtypes = [W.HANDLE, ENUM, W.LPARAM]
U.SendMessageTimeoutW.argtypes = [W.HWND, W.UINT, W.WPARAM, C.c_void_p, W.UINT, W.UINT, C.POINTER(C.c_size_t)]
U.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
U.GetWindowDC.restype = W.HDC
U.GetWindowDC.argtypes = [W.HWND]
U.ReleaseDC.argtypes = [W.HWND, W.HDC]
U.PrintWindow.argtypes = [W.HWND, W.HDC, W.UINT]
U.ScreenToClient.argtypes = U.ClientToScreen.argtypes = [W.HWND, C.c_void_p]
G.CreateCompatibleDC.restype = W.HDC
G.CreateCompatibleDC.argtypes = [W.HDC]
G.CreateCompatibleBitmap.restype = W.HANDLE
G.CreateCompatibleBitmap.argtypes = [W.HDC, C.c_int, C.c_int]
G.SelectObject.restype = W.HANDLE
G.SelectObject.argtypes = [W.HDC, W.HANDLE]
G.GetDIBits.argtypes = [W.HDC, W.HANDLE, W.UINT, W.UINT, C.c_void_p, C.c_void_p, W.UINT]
G.DeleteObject.argtypes = [W.HANDLE]
G.DeleteDC.argtypes = [W.HDC]
K.CreateProcessW.argtypes = [W.LPCWSTR, W.LPWSTR, C.c_void_p, C.c_void_p, W.BOOL, W.DWORD, C.c_void_p, W.LPCWSTR, C.c_void_p, C.c_void_p]
K.VirtualAllocEx.restype = C.c_void_p
K.VirtualAllocEx.argtypes = [W.HANDLE, C.c_void_p, C.c_size_t, W.DWORD, W.DWORD]
K.WriteProcessMemory.argtypes = [W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.c_void_p]
K.GetProcessTimes.argtypes = [W.HANDLE] + [C.c_void_p] * 4
K.ReadProcessMemory.argtypes = [W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.c_void_p]


def send(h, m, w=0, l=0, timeout=1500):
    """送訊息並等回應；對方沒回應時回傳 None，不會卡死。"""
    r = C.c_size_t()
    return r.value if U.SendMessageTimeoutW(h, m, w, l, 2, timeout, C.byref(r)) else None


def text(h, n=60000):
    b, r = C.create_unicode_buffer(n), C.c_size_t()
    return b.value if U.SendMessageTimeoutW(h, 0x0D, n, C.cast(b, C.c_void_p), 2, 500, C.byref(r)) else ''


def set_text(h, s):
    b, r = C.create_unicode_buffer(s), C.c_size_t()
    U.SendMessageTimeoutW(h, 0x0C, 0, C.cast(b, C.c_void_p), 2, 2000, C.byref(r))


def cls(h):
    b = C.create_unicode_buffer(256)
    U.GetClassNameW(h, b, 256)
    return b.value


def pid(h):
    p = W.DWORD()
    U.GetWindowThreadProcessId(h, C.byref(p))
    return p.value


def rect(h):
    r = W.RECT()
    U.GetWindowRect(h, C.byref(r))
    return r.left, r.top, r.right, r.bottom


def children(h, visible=True):
    out = []
    U.EnumChildWindows(h, ENUM(lambda c, _: (out.append(c) if not visible or U.IsWindowVisible(c) else None, True)[1]), 0)
    return out


VK = dict(enter=0x0D, esc=0x1B, back=8, space=0x20, pgup=0x21, pgdn=0x22, end=0x23, home=0x24, left=0x25, up=0x26, right=0x27, down=0x28,
          delete=0x2E, f2=0x71)
ARROWS = set(range(0x21, 0x29)) | {0x2E}


def key(h, vk, n=1, delay=.03):
    scan = U.MapVirtualKeyW(vk, 0)
    ext = 0x1000000 if vk in ARROWS else 0
    for _ in range(n):
        U.PostMessageW(h, 0x100, vk, 1 | scan << 16 | ext)
        U.PostMessageW(h, 0x101, vk, 1 | scan << 16 | ext | 0xC0000000)
        time.sleep(delay)


def type_chars(h, s, delay=.002):
    for ch in s:
        U.PostMessageW(h, 0x102, ord(ch), 1)
        time.sleep(delay)


def write_png(path, w, h, rgb):
    raw = b''.join(b'\0' + rgb[y * w * 3:(y + 1) * w * 3] for y in range(h))
    ck = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + ck(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + ck(b'IDAT', zlib.compress(raw, 6)) + ck(b'IEND', b''))


def pixels(h):
    """用 PrintWindow 擷取，視窗在看不到的桌面或被蓋住也可以。回傳 (寬, 高, RGB)，視窗沒有大小就是 None"""
    l, t, r, b = rect(h)
    w, hh = r - l, b - t
    if w <= 0 or hh <= 0:
        return None
    dc = U.GetWindowDC(h)
    m = G.CreateCompatibleDC(dc)
    bm = G.CreateCompatibleBitmap(dc, w, hh)
    old = G.SelectObject(m, bm)
    U.PrintWindow(h, m, 2)
    G.SelectObject(m, old)
    info = C.create_string_buffer(struct.pack('<IiiHHIIiiII', 40, w, -hh, 1, 32, 0, 0, 0, 0, 0, 0), 44)
    buf = C.create_string_buffer(w * hh * 4)
    G.GetDIBits(m, bm, 0, hh, buf, info, 0)
    G.DeleteObject(bm)
    G.DeleteDC(m)
    U.ReleaseDC(h, dc)
    a = buf.raw
    rgb = bytearray(w * hh * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = a[2::4], a[1::4], a[0::4]
    return w, hh, rgb


def ticked(h):
    """勾選格、圓點有沒有選上。.NET 做的按鈕問 BM_GETCHECK 永遠回 0，只好看格子左邊有沒有塗滿"""
    w, hh, rgb = pixels(h)
    i = (hh // 2 * w + 2) * 3
    return min(rgb[i:i + 3]) < 215


def screenshot(h, path, crop=None):
    """把視窗存成 PNG。crop＝(x, y, 寬, 高)"""
    got = pixels(h)
    if not got:
        return False
    w, hh, rgb = got
    if crop:
        x, y, cw, ch = crop
        cw, ch = min(cw, w - x), min(ch, hh - y)
        rgb = b''.join(rgb[((y + j) * w + x) * 3:((y + j) * w + x + cw) * 3] for j in range(ch))
        w, hh = cw, ch
    write_png(path, w, hh, bytes(rgb))
    return True


class HiddenApp:
    """把一個程式開在自己專用的桌面。用 with 包起來，離開時一定會關掉它。

    注意：建立這個物件的執行緒會換到那個桌面，之後就列不出原本桌面的視窗。
    """

    def __init__(self, exe, arg):
        self.name = 'auto%d_%d' % (os.getpid(), time.time_ns() % 10**6)
        self.desk = U.CreateDesktopW(self.name, None, None, 0, 0x1FF, None)
        if not self.desk or not U.SetThreadDesktop(self.desk):
            raise C.WinError(C.get_last_error())
        self.tmp = tempfile.mkdtemp(prefix='hiddenapp_')      # 每個程序自己的 TEMP，才不會跟使用者開的那個互相影響
        old = {k: os.environ.get(k) for k in ('TEMP', 'TMP')}
        os.environ['TEMP'] = os.environ['TMP'] = self.tmp

        class SI(C.Structure):
            _fields_ = [('cb', W.DWORD), ('r', W.LPWSTR), ('desk', W.LPWSTR), ('title', W.LPWSTR)] + [('a%d' % i, W.DWORD) for i in range(8)] + [
                ('show', W.WORD), ('c2', W.WORD), ('p2', C.c_void_p), ('h1', W.HANDLE), ('h2', W.HANDLE), ('h3', W.HANDLE)]

        class PI(C.Structure):
            _fields_ = [('hp', W.HANDLE), ('ht', W.HANDLE), ('pid', W.DWORD), ('tid', W.DWORD)]

        si, self.pi = SI(), PI()
        si.cb, si.desk, si.a7, si.show = C.sizeof(SI), 'WinSta0\\' + self.name, 1, 3      # 3＝最大化，座標才固定
        ok = K.CreateProcessW(exe, C.create_unicode_buffer('"%s" "%s"' % (exe, arg)), None, None, False, 0, None, None, C.byref(si), C.byref(self.pi))
        err = C.get_last_error()
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        if not ok:
            shutil.rmtree(self.tmp, ignore_errors=True)
            raise C.WinError(err)
        self.pid, self.hp = self.pi.pid, W.HANDLE(self.pi.hp)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def alive(self):
        return K.WaitForSingleObject(self.hp, 0) == 0x102

    def windows(self):
        """自己這個程序看得到的最上層視窗"""
        out = []
        U.EnumDesktopWindows(self.desk, ENUM(lambda h, _: (out.append(h) if U.IsWindowVisible(h) and pid(h) == self.pid else None, True)[1]), 0)
        return out

    def wait(self, seconds, until=None):
        """等到 until() 有東西就回傳它；沒給 until 就單純等。程式自己結束會丟例外。"""
        end = time.time() + seconds
        while time.time() < end:
            if not self.alive():
                raise RuntimeError('程式已經結束')
            if until:
                r = until()
                if r:
                    return r
            time.sleep(.03)
        return until() if until else None

    def cpu(self):
        """這個程序到現在用掉的 CPU 秒數"""
        t = [W.FILETIME() for _ in range(4)]
        K.GetProcessTimes(self.hp, *(C.byref(x) for x in t))
        return sum(x.dwHighDateTime << 32 | x.dwLowDateTime for x in t[2:]) / 1e7

    def idle(self, quiet=.3, timeout=600):
        """等它忙完：連續 quiet 秒幾乎沒有用 CPU。打很多字之後一定要等。

        不能用「送一個空訊息，有回就是好了」：SendMessage 會插隊，前面排隊的字還沒處理它就回來了。"""
        end = time.time() + timeout
        while time.time() < end:
            c = self.cpu()
            time.sleep(quiet)
            if self.cpu() - c < quiet * .1:
                return
        raise TimeoutError('一直在忙')

    def deepest(self, top, x, y, kind=''):
        """(x, y) 螢幕座標底下最小的子視窗；kind＝類別名稱的開頭"""
        best, area = top, 1e18
        for c in children(top):
            if not cls(c).startswith(kind):
                continue
            l, t, r, b = rect(c)
            if l <= x < r and t <= y < b and (r - l) * (b - t) <= area:
                best, area = c, (r - l) * (b - t)
        return best

    def click(self, top, x, y, double=False, kind=''):
        """點視窗裡的 (x, y)，座標從 top 的左上角算。點到別的控制項時，用 kind 限定類別"""
        l, t, _, _ = rect(top)
        h = self.deepest(top, l + x, t + y, kind)
        assert pid(h) == self.pid, '不是自己開的視窗'
        p = W.POINT(l + x, t + y)
        U.ScreenToClient(h, C.byref(p))
        lp = (p.y & 0xFFFF) << 16 | (p.x & 0xFFFF)
        for m, w in [(0x200, 0), (0x201, 1), (0x202, 0)] + ([(0x203, 1), (0x202, 0)] if double else []):
            U.PostMessageW(h, m, w, lp)
            time.sleep(.05)

    def close(self):
        """先請它正常關（WM_CLOSE＝取消／不存），不行才結束。只對自己開的程序。"""
        for _ in range(4):
            if not self.alive():
                break
            for h in self.windows():
                U.PostMessageW(h, 0x10, 0, 0)
            end = time.time() + 4
            while time.time() < end and self.alive():
                time.sleep(.1)
        if self.alive():
            K.TerminateProcess(self.hp, 1)
            K.WaitForSingleObject(self.hp, 5000)
        shutil.rmtree(self.tmp, ignore_errors=True)
