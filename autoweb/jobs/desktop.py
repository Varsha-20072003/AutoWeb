"""Windows interactive desktop. Only act on a unique, explicitly selected window."""
from contextlib import contextmanager
import ctypes as c
from ctypes import wintypes as w
import getpass
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

if os.name == "nt":
    user = c.WinDLL("user32",use_last_error=True)
    kernel = c.WinDLL("kernel32",use_last_error=True)
    ole = c.OleDLL("ole32")
    # These functions return void, so they must not be interpreted as HRESULTs.
    cleanup = c.WinDLL("ole32")
    cleanup.CoUninitialize.restype = cleanup.CoTaskMemFree.restype = None
    cleanup.CoTaskMemFree.argtypes = [c.c_void_p]
    user.GetForegroundWindow.restype = w.HWND
    user.OpenInputDesktop.restype = w.HANDLE
    user.GetAncestor.restype = w.HWND
    user.WindowFromPoint.restype = w.HWND
    kernel.OpenProcess.restype = w.HANDLE
    try:
        user.SetThreadDpiAwarenessContext(c.c_void_p(-4))
    except AttributeError:
        pass


def check(ok, message="Check Windows policy, focus and the selected control."):
    if not ok:
        raise ValueError(message)


def choose(kind):
    """Use the system common dialog, including on Python builds without Tk."""
    check(kind in ("file","folder"))
    ole.CoInitializeEx(None,2)
    dialog = P()
    item = P()
    try:
        ole.CoCreateInstance(c.byref(guid("dc1c5a9c-e88a-4dde-a5a1-60f82a20aef7")),None,1,
                             c.byref(guid("d57c7288-d4ad-4768-be02-9d969532d960")),c.byref(dialog))
        call(dialog,9,w.DWORD(0x40 | 0x1000 | 0x02000000 | (0x20 if kind=="folder" else 0)))
        try:
            call(dialog,3,w.HWND())
        except ValueError:
            return ""
        item = output(dialog,20)
        path = output(item,5,w.DWORD(0x80058000))
        try:
            return c.wstring_at(path)
        finally:
            cleanup.CoTaskMemFree(path)
    finally:
        for ref in (item,dialog):
            if ref.value:
                call(ref,2)
        cleanup.CoUninitialize()


def unlocked():
    if os.name != "nt":
        return False
    handle = user.OpenInputDesktop(0,False,0x0001)
    if not handle:
        return False
    try:
        name = c.create_unicode_buffer(256)
        size = w.DWORD()
        return bool(user.GetUserObjectInformationW(w.HANDLE(handle), 2, name, c.sizeof(name),
                                                    c.byref(size))) and name.value.lower()=="default"
    finally:
        user.CloseDesktop(w.HANDLE(handle))


def info(hwnd):
    handle = w.HWND(hwnd)
    title = c.create_unicode_buffer(2048)
    user.GetWindowTextW(handle,title,len(title))
    pid = w.DWORD()
    user.GetWindowThreadProcessId(handle,c.byref(pid))
    proc = kernel.OpenProcess(0x1000,False,pid)
    check(proc)
    try:
        length = w.DWORD(32768)
        path = c.create_unicode_buffer(length.value)
        check(kernel.QueryFullProcessImageNameW(w.HANDLE(proc),0,path,c.byref(length)))
    finally:
        kernel.CloseHandle(w.HANDLE(proc))
    rect = w.RECT()
    check(user.GetWindowRect(handle,c.byref(rect)))
    return dict(hwnd=hwnd,title=title.value,app=path.value,x=rect.left,y=rect.top,
                width=rect.right-rect.left,height=rect.bottom-rect.top,dpi=user.GetDpiForWindow(handle))


def windows():
    check(os.name=="nt","Windows desktop features need Windows 11.")
    user.SetThreadDpiAwarenessContext(c.c_void_p(-4))
    entries = []

    @c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    def visit(hwnd, _):
        if user.IsWindowVisible(w.HWND(hwnd)) and user.GetWindowTextLengthW(w.HWND(hwnd)):
            try:
                entries.append(info(hwnd))
            except (ValueError,OSError):
                pass
        return True
    check(user.EnumWindows(visit,0))
    return entries


def match(items, spec):
    return [item for item in items if item["title"]==spec["title"] and
            item["app"].casefold()==spec["app"].casefold()]


def coordinates(item,spec,x,y):
    check(all(spec[k]==item[k] for k in ("width","height","dpi")),
          "Display scaling or window size changed. Record this step again.")
    check(type(x) is int and type(y) is int and 0<=x<item["width"] and 0<=y<item["height"],
          "Point lies outside the selected window.")
    return item["x"]+x,item["y"]+y


# IUIAutomation and IUIAutomationElement slots from the Windows SDK UIAutomationClient.h.
P = c.c_void_p
I = c.c_int


def guid(value):
    return c.create_string_buffer(uuid.UUID(value).bytes_le,16)


def call(obj, slot, *args):
    check(obj and obj.value, "Windows accessibility control unavailable.")
    address = c.cast(obj,c.POINTER(c.POINTER(P)))[0][slot]
    method = c.WINFUNCTYPE(c.c_long, P, *(type(arg) for arg in args))(address)
    result = method(obj,*args)
    if slot!=2:
        check(result>=0,"Windows accessibility operation failed.")


def output(obj,slot,*args,kind=P):
    result = kind()
    call(obj,slot,*args,c.pointer(result))
    return result


def name(obj,slot):
    value = output(obj,slot)
    if not value.value:
        return ""
    try:
        return c.wstring_at(value)
    finally:
        c.windll.oleaut32.SysFreeString(value)


@contextmanager
def automation():
    check(os.name=="nt" and unlocked(),"Unlock the Windows session first.")
    ole.CoInitializeEx(None,0)
    objects = []
    try:
        api = P()
        ole.CoCreateInstance(c.byref(guid("ff48dba4-60ef-4201-aa87-54103eef594e")), None, 1,
                             c.byref(guid("30cbe57d-d9d0-452a-ab13-7ac5ac4825ee")), c.byref(api))
        objects.append(api)

        def keep(obj):
            check(obj.value)
            objects.append(obj)
            return obj
        yield api,keep
    finally:
        for obj in reversed(objects):
            if obj.value:
                call(obj,2)
        cleanup.CoUninitialize()


def safe_element(obj):
    return (output(obj,28,kind=I).value and not output(obj,35,kind=I).value
            and not output(obj,38,kind=I).value)


def control(hwnd, target, action="find", value=None, document=False):
    with automation() as (api,keep):
        root = keep(output(api,6,w.HWND(hwnd)))
        condition = keep(output(api,21))

        def elements(parent):
            array = keep(output(parent,6,I(4),condition))
            count = output(array,3,kind=I).value
            check(count<=5000,"Too many controls. Choose a smaller window.")
            for i in range(count):
                yield keep(output(array,4,I(i)))

        if document:
            docs = [el for el in elements(root) if output(el,21,kind=I).value==50030 and safe_element(el)]
            check(len(docs)==1)
            root = docs[0]
        found = []
        check(target)
        for el in elements(root):
            if (name(el,29)==target[1:] if target.startswith("#") else name(el,23)==target) and safe_element(el):
                found.append(el)
        if not found and action=="wait":
            return {"found":False}
        check(len(found)==1,"Choose one unique visible, enabled, non-password control.")
        if action in ("invoke","fill","check-invoke"):
            fill = action=="fill"
            iid = guid("a94cd8b1-0844-4cd6-9d2d-640537ab39e9" if fill else "fb377fbe-8ea6-46d5-9c73-6499642d3059")
            pattern = keep(output(found[0],14,I(10002 if fill else 10000),c.pointer(iid)))
            check(user.GetForegroundWindow()==hwnd and unlocked() and safe_element(found[0]))
            if action=="check-invoke":
                return {"found":True}
            if fill:
                call(pattern,3,c.c_wchar_p(str(value)))
            else:
                call(pattern,3)
    return {"found":True}


def legacy(action="probe", title=None, name=None, approved=False):
    if action=="probe":
        with automation():
            return {"available":True}
    check(action=="find" or action=="invoke" and approved is True)
    selected = [item for item in windows() if item["title"]==title and
                Path(item["app"]).name.lower() in ("chrome.exe","msedge.exe")]
    check(len(selected)==1)
    return control(selected[0]["hwnd"],name,action,document=True)


def foreground(item):
    check(unlocked() and user.GetForegroundWindow()==item["hwnd"] and
          match([info(item["hwnd"])],item),"The selected window lost focus.")


def input_stamp():
    check(os.name=="nt" and unlocked())
    last=(c.c_uint32*2)(8,0)
    check(user.GetLastInputInfo(last))
    return last[1]


def wait_control(hwnd,spec):
    target=spec.get("control")
    if not target or control(hwnd,target,"wait")["found"]:
        return True
    matches=[v for v in spec.get("alternatives",[]) if control(hwnd,v,"wait")["found"]]
    check(len(matches)<=1,"More than one alternative is available. Review this wait.")
    return bool(matches)


def sequence(steps):
    """Record explicit window switches. Never synthesize an unrecorded click."""
    result=[]
    prior=None
    for step in steps:
        window=(step["app"],step["title"])
        if prior!=window:
            result.append(dict(op="desktop",action="focus",app=window[0],title=window[1]))
        if step.get("control"):
            result.append(dict(step,action="wait"))
        result.append(step)
        prior=window
    return result


def act(spec):
    check(os.name=="nt" and unlocked(),"Sign in and unlock the Windows desktop.")
    action = spec["action"]
    if action=="launch":
        app = Path(spec["app"])
        check(app.is_absolute() and app.is_file() and app.suffix.lower()==".exe")
        subprocess.Popen([str(app)],close_fds=True)
        return
    end = time.monotonic()+spec.get("seconds",15)
    while True:
        matches = match(windows(),spec)
        check(len(matches)<=1,"Choose exactly one matching window.")
        if action!="wait":
            break
        if matches and wait_control(matches[0]["hwnd"],spec):
            return
        check(time.monotonic()<end,"Timed out waiting for the selected window or control.")
        check(unlocked(),"Unlock the desktop before waiting for a control.")
        time.sleep(.25)
    check(len(matches)==1,"Choose exactly one matching window.")
    item = matches[0]
    hwnd = w.HWND(item["hwnd"])
    if action=="focus":
        # SW_RESTORE unmaximizes a maximized window, invalidating recorded points.
        if user.IsIconic(hwnd):
            user.ShowWindow(hwnd,9)
        user.SetForegroundWindow(hwnd)
        deadline = time.monotonic()+1
        while user.GetForegroundWindow()!=item["hwnd"] and time.monotonic()<deadline:
            time.sleep(.05)
    foreground(item)
    if action=="focus":
        return
    if action in ("minimize","maximize","restore"):
        user.ShowWindow(hwnd,{"minimize":6,"maximize":3,"restore":9}[action])
    elif action=="move":
        check(user.MoveWindow(hwnd,spec["x"],spec["y"],spec["width"],spec["height"],True))
    elif action=="close":
        check(user.PostMessageW(hwnd,0x0010,0,0))
    elif action in ("invoke","fill"):
        control(item["hwnd"],spec["control"],action,spec.get("value",""))
    elif action in ("shortcut","copy","paste","excelRefresh"):
        key = {"excelRefresh":"RefreshAll","copy":"Ctrl+C","paste":"Ctrl+V"}.get(action,spec.get("value"))
        keys = {"RefreshAll":[17,18,116],"Ctrl+C":[17,67],"Ctrl+V":[17,86],"Ctrl+A":[17,65],"Ctrl+S":[17,83],
                "Ctrl+O":[17,79],"Enter":[13],"Tab":[9],"Escape":[27],"Down":[40],"Up":[38]}
        check(key in keys,"Choose a supported shortcut.")
        with automation() as (api,keep):
            check(safe_element(keep(output(api,8))))
        pressed = []
        try:
            for code in keys[key]:
                foreground(item)
                user.keybd_event(code,0,0,0)
                pressed.append(code)
        finally:
            for code in reversed(pressed):
                user.keybd_event(code,0,2,0)
    else:
        check(action in ("click","double","drag","scroll"))
        def move(x,y):
            foreground(item)
            point = w.POINT(*coordinates(info(item["hwnd"]),spec,x,y))
            hit = user.WindowFromPoint(point)
            check(hit and user.GetAncestor(w.HWND(hit),2)==item["hwnd"])
            check(user.SetCursorPos(point.x,point.y))
            actual = w.POINT()
            check(user.GetCursorPos(c.byref(actual)) and (actual.x,actual.y)==(point.x,point.y),
                  "Cursor moved or was clipped. Check the selected monitor.")
            foreground(item)
            check(coordinates(info(item["hwnd"]),spec,x,y)==(actual.x,actual.y),
                  "The window moved. Check the selected position.")
            hit = user.WindowFromPoint(actual)
            check(hit and user.GetAncestor(w.HWND(hit),2)==item["hwnd"])
        for _ in range(2 if action=="double" else 1):
            move(spec["x"],spec["y"])
            if action=="scroll":
                user.mouse_event(0x800,0,0,int(spec.get("value",120)),0)
                return
            user.mouse_event(2,0,0,0,0)
            try:
                if action=="drag":
                    for n in range(1,13):
                        move(*(round(spec[k]+(spec[e]-spec[k])*n/12) for k,e in (("x","endX"),("y","endY"))))
                        time.sleep(.02)
            finally:
                user.mouse_event(4,0,0,0,0)


def capture(item,named=True):
    """Capture only on the user's explicit hotkey. No keyboard or text hook."""
    user.SetThreadDpiAwarenessContext(c.c_void_p(-4))
    if isinstance(item,list):
        hwnd=user.GetForegroundWindow()
        allowed=[w for w in item if w["hwnd"]==hwnd]
        check(len(allowed)==1,"Switch to one selected window before capture.")
        item=allowed[0]
    foreground(item)
    point = w.POINT()
    check(user.GetCursorPos(c.byref(point)))
    check(user.GetAncestor(w.HWND(user.WindowFromPoint(point)),2)==item["hwnd"])
    step = dict(op="desktop",app=item["app"],title=item["title"])
    with automation() as (api,keep):
        el = keep(output(api,7,point))
        check(safe_element(el))
        if named:
            key = name(el,29)
            target = "#"+key if key else name(el,23)
            control(item["hwnd"],target,"check-invoke")
            return dict(step,action="invoke",control=target)
    frame = info(item["hwnd"])
    return dict(step,action="click",x=point.x-frame["x"],y=point.y-frame["y"],
                width=frame["width"],height=frame["height"],dpi=frame["dpi"])


class Blob(c.Structure):
    _fields_ = [("size",w.DWORD),("data",P)]


def secret(action,key):
    import re
    check(os.name=="nt" and re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,47}",key))
    folder = Path(os.environ["LOCALAPPDATA"])/"AutoWeb"/"protected"
    path = folder/("input-"+key+".dpapi")
    if action=="delete":
        path.unlink()
        return
    check(action in ("set","read"))
    encrypt = action=="set"
    data = (getpass.getpass("Protected input: ").encode("utf-16-le") if encrypt
            else bytes.fromhex(path.read_text(encoding="ascii")))
    check(0<len(data)<=32768)
    buffer = c.create_string_buffer(data)
    src = Blob(len(data),c.cast(buffer,P))
    result = Blob()
    fn = c.windll.crypt32.CryptProtectData if encrypt else c.windll.crypt32.CryptUnprotectData
    check(fn(c.byref(src),None,None,None,None,1,c.byref(result)))
    try:
        raw = c.string_at(result.data,result.size)
        if encrypt:
            folder.mkdir(parents=True,exist_ok=True)
            with path.open("x",encoding="ascii") as stream:
                stream.write(raw.hex())
        else:
            sys.stdout.buffer.write(raw.decode("utf-16-le").encode())
    finally:
        c.memset(result.data,0,result.size)
        kernel.LocalFree(P(result.data))


if __name__=="__main__":
    if len(sys.argv)==3:
        secret(*sys.argv[1:])
    else:
        print(json.dumps(legacy(**json.load(sys.stdin))))
