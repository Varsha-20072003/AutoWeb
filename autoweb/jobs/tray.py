"""User-session tray menu, explicit capture hotkey and emergency stop."""
import ctypes as c
from ctypes import wintypes as w
import os

from .model import ROOT


def startup(enabled=None):
    if os.name != "nt":
        return False
    import winreg
    path = ROOT/"tools"/"Start-AutoWeb.bat"
    key = r"Software\Microsoft\Windows\CurrentVersion\Run"
    entry = "AutoWebRunner"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key,0,winreg.KEY_READ | (winreg.KEY_SET_VALUE if enabled is not None else 0)) as handle:
        command = f'"{path}" --background'
        if enabled is True:
            winreg.SetValueEx(handle,entry,0,winreg.REG_SZ,command)
        elif enabled is False and startup():
            winreg.DeleteValue(handle,entry)
        try:
            return winreg.QueryValueEx(handle,entry)[0] == command
        except FileNotFoundError:
            return False


def tray(runner):
    from .desktop import user,check
    shell = c.windll.shell32
    ptr = c.c_void_p
    word = c.c_size_t
    result = c.c_ssize_t

    class Icon(c.Structure):
        _fields_ = [("cbSize",w.DWORD),("hwnd",w.HWND),("id",w.UINT),("flags",w.UINT),
                    ("callback",w.UINT),("icon",w.HICON),("tip",c.c_wchar*128),
                    ("state",w.DWORD),("mask",w.DWORD),("info",c.c_wchar*256),
                    ("version",w.UINT),("title",c.c_wchar*64),("kind",w.DWORD),
                    ("guid",c.c_byte*16),("balloon",w.HICON)]

    user.CreateWindowExW.restype = w.HWND
    user.LoadIconW.restype = w.HICON
    user.CreatePopupMenu.restype = w.HMENU
    user.CallWindowProcW.restype = result
    setter = getattr(user,"SetWindowLongPtrW",user.SetWindowLongW)
    setter.restype = ptr
    created = user.RegisterWindowMessageW("TaskbarCreated")
    import time
    from .console import notice
    boot=time.time()-3
    next_notice=0
    actions = ("open","run","pause","resume","stop","exit")

    @c.WINFUNCTYPE(result,w.HWND,w.UINT,word,result)
    def proc(handle,msg,wp,lp):
        if msg==0x312:  # WM_HOTKEY
            runner.command("stop" if wp==1 else "capture")
            return 0
        if msg==created:
            shell.Shell_NotifyIconW(0,c.byref(icon))
            return 0
        if msg==0x8050 and lp in (0x205,0x203,0x405):
            if lp in (0x203,0x405):
                runner.command("open")
                return 0
            menu = w.HMENU(user.CreatePopupMenu())
            for i,label in enumerate(("Open Studio","Check queue now","Pause queue","Resume","Emergency stop","Exit"),1):
                user.AppendMenuW(menu,0,i,label)
            pt = w.POINT()
            user.GetCursorPos(c.byref(pt))
            user.SetForegroundWindow(hwnd)
            selected = user.TrackPopupMenu(menu,0x102,pt.x,pt.y,0,hwnd,None)
            user.DestroyMenu(menu)
            if 1<=selected<=len(actions):
                runner.command(actions[selected-1])
            return 0
        return user.CallWindowProcW(ptr(previous),w.HWND(handle),msg,word(wp),result(lp))

    hwnd = w.HWND(user.CreateWindowExW(0,"STATIC","AutoWeb",0,0,0,0,0,None,None,None,None))
    check(hwnd)
    previous = setter(hwnd,-4,c.cast(proc,ptr))
    check(previous)
    icon = Icon(c.sizeof(Icon),hwnd,1,7,0x8050,user.LoadIconW(None,32512),"AutoWeb • Ctrl+Alt+F10 to stop")
    try:
        check(shell.Shell_NotifyIconW(0,c.byref(icon)))
        runner.hotkey = bool(user.RegisterHotKey(hwnd,1,0x4003,0x79))
        runner.capture_key = bool(user.RegisterHotKey(hwnd,2,0x4003,0x77))
        runner.has_tray = True
        runner.tray_ready.set()
        msg = w.MSG()
        while not runner.closing.wait(.03):
            if time.monotonic()>=next_notice and runner.interactive:
                next_notice=time.monotonic()+5
                try:
                    body=notice(runner.store,boot)
                    if body:
                        icon.flags=16
                        icon.title="AutoWeb"
                        icon.info=body
                        icon.kind=1
                        shell.Shell_NotifyIconW(1,c.byref(icon))
                        icon.flags=7
                except Exception:
                    runner.alert="Notification unavailable. Check Activity."
            while user.PeekMessageW(c.byref(msg),None,0,0,1):
                user.TranslateMessage(c.byref(msg))
                user.DispatchMessageW(c.byref(msg))
    finally:
        runner.has_tray = runner.hotkey = runner.capture_key = False
        shell.Shell_NotifyIconW(2,c.byref(icon))
        for key in (1,2):
            user.UnregisterHotKey(hwnd,key)
        setter(hwnd,-4,ptr(previous))
        user.DestroyWindow(hwnd)
