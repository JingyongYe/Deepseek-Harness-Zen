#!/usr/bin/env python3
"""Container-side Helper for `zen-ctl gui` / `domain_ctl gui`:
Code-First Live-Window Sync + Coordinate-Grid X11 Screenshot + On-Demand GUI Fallback + GIMP Script-Fu.

Drop into the container at `/usr/local/bin/zen-gui-helper` (and wired as `zen-ctl gui ...`).
Auto-detects active X11 display (`:99` or `:0`) and works with standard OSWorld container packages
(`pyautogui` / `xdotool` / `wmctrl` / `PIL` / `gimp`).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any


def _detect_display() -> str:
    env_disp = os.environ.get('DISPLAY', '').strip()
    if env_disp:
        num = env_disp.lstrip(':').split('.')[0]
        if Path(f'/tmp/.X11-unix/X{num}').exists():
            return env_disp
    for cand, num in ((':99', '99'), (':0', '0'), (':1', '1')):
        if Path(f'/tmp/.X11-unix/X{num}').exists():
            return cand
    return env_disp or ':99'


def _env_x11() -> dict[str, str]:
    env = dict(os.environ)
    env['DISPLAY'] = _detect_display()
    env.setdefault('HOME', '/home/user')
    if Path('/run/user/1000').is_dir():
        env.setdefault('XDG_RUNTIME_DIR', '/run/user/1000')
    if Path('/run/agentos/dbus.sock').exists():
        env.setdefault('DBUS_SESSION_BUS_ADDRESS', 'unix:path=/run/agentos/dbus.sock')
    return env


def _scan_libreoffice_locks() -> list[dict[str, Any]]:
    """Detect active LibreOffice `.~lock.<filename>#` files across common user workspace directories."""
    roots = [
        Path('/home/user'),
        Path('/home/user/Desktop'),
        Path('/home/user/Documents'),
        Path('/home/user/Downloads'),
        Path('/workspace'),
    ]
    seen_dirs: set[Path] = set()
    locks: list[dict[str, Any]] = []
    for base in roots:
        if not base.is_dir():
            continue
        dirs = [base]
        try:
            for sub in base.iterdir():
                if sub.is_dir() and not sub.name.startswith('.'):
                    dirs.append(sub)
        except OSError:
            pass
        for d in dirs[:25]:
            if d in seen_dirs:
                continue
            seen_dirs.add(d)
            try:
                for entry in d.iterdir():
                    nm = entry.name
                    if nm.startswith('.~lock.') and nm.endswith('#') and entry.is_file():
                        orig_name = nm[len('.~lock.'):-1]
                        orig_path = d / orig_name
                        locks.append({
                            'lock_path': str(entry),
                            'target_path': str(orig_path),
                            'lock_mtime': round(entry.stat().st_mtime, 2),
                            'target_exists': orig_path.is_file(),
                            'target_mtime': round(orig_path.stat().st_mtime, 2) if orig_path.is_file() else 0.0,
                        })
            except OSError:
                pass
    return locks


def cmd_live_apps() -> dict[str, Any]:
    """Detect running desktop GUI apps, process start times, LibreOffice lock files, and open workspace handles."""
    targets = (
        'soffice.bin', 'libreoffice', 'gimp', 'krita', 'audacity', 'shotcut', 'obs', 'zotero', 'obsidian',
        'freecad', 'mscore3', 'drawio', 'godot4', 'renderdoc', 'qrenderdoc', 'openboard', 'gedit', 'evince',
        'eog', 'zoom', 'chrome', 'chromium', 'brave', 'vlc', 'cvlc', 'thunderbird', 'code',
        'nautilus', 'gnome-terminal', 'xterm',
    )
    running: list[dict[str, Any]] = []
    lo_locks = _scan_libreoffice_locks()
    proc_root = Path('/proc')
    for p in proc_root.iterdir():
        if not p.name.isdigit():
            continue
        try:
            raw_bytes = (p / 'cmdline').read_bytes()
            argv_tokens = [x.decode('utf-8', 'replace').strip() for x in raw_bytes.split(b'\x00') if x]
            raw_cmd = ' '.join(argv_tokens).strip()
            if not raw_cmd or not any(t in raw_cmd.lower() for t in targets):
                continue
            if 'zen-gui-helper' in raw_cmd or 'pgrep' in raw_cmd:
                continue
            proc_mtime = p.stat().st_mtime
            open_files: list[str] = []
            fd_dir = p / 'fd'
            if fd_dir.is_dir():
                for fd in fd_dir.iterdir():
                    try:
                        target = os.readlink(fd)
                        if target.startswith(('/home/', '/workspace/', '/tmp/', '/var/')) and not any(
                            x in target for x in (
                                '.cache', '/proc/', 'socket:', 'pipe:', '.log', 'Singleton',
                                '/google-chrome/', '/.config/Code/', '/.local/share/', '.so', '/tmp/.X',
                                'xvfb', '_gui.log', '_setup.log',
                            )
                        ):
                            open_files.append(target)
                    except OSError:
                        pass
            # Preserve spaces in file paths using NUL-delimited argv tokens
            for tok in argv_tokens[1:]:
                clean_tok = tok.strip("'\"")
                if clean_tok.startswith('file://'):
                    from urllib.parse import unquote
                    clean_tok = unquote(clean_tok[len('file://'):])
                if clean_tok.startswith(('/home/user/', '/workspace/')) and Path(clean_tok).is_file():
                    open_files.append(clean_tok)
            if 'soffice.bin' in raw_cmd.lower() or 'libreoffice' in raw_cmd.lower():
                for lk in lo_locks:
                    if lk['target_exists']:
                        open_files.append(lk['target_path'])
            running.append({
                'pid': int(p.name),
                'started_epoch_s': round(proc_mtime, 2),
                'cmd': raw_cmd[:240],
                'open_files': sorted(set(open_files))[:15],
            })
        except OSError:
            continue

    windows = ''
    env = _env_x11()
    for wcmd in (['wmctrl', '-lG'], ['xdotool', 'search', '--onlyvisible', '--name', '.', 'getwindowname', '%@']):
        try:
            res = subprocess.run(wcmd, env=env, capture_output=True, text=True, timeout=3)
            if res.returncode == 0 and res.stdout.strip():
                windows = res.stdout.strip()[:2000]
                break
        except Exception:
            pass

    return {
        'ok': True,
        'display': env['DISPLAY'],
        'running_gui_processes': running,
        'libreoffice_locks': lo_locks,
        'visible_windows': windows,
    }


def capture_x11_screenshot(out_path: Path, draw_grid: bool = True, step_px: int = 100) -> dict[str, Any]:
    """Capture active X11 DISPLAY and overlay a crisp (x, y) pixel ruler grid for multimodal grounding."""
    env = _env_x11()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    raw_tmp = out_path.with_suffix('.raw.png')

    captured = False
    for sc_cmd in (
        ['scrot', '-o', str(raw_tmp)],
        ['import', '-window', 'root', str(raw_tmp)],
        ['python3', '-c', f"import pyautogui; pyautogui.screenshot({str(raw_tmp)!r})"],
    ):
        try:
            r = subprocess.run(sc_cmd, env=env, capture_output=True, text=True, timeout=10)
            if r.returncode == 0 and raw_tmp.is_file() and raw_tmp.stat().st_size > 0:
                captured = True
                break
        except Exception:
            continue

    if not captured:
        return {'ok': False, 'display': env['DISPLAY'], 'error': 'Failed to capture X11 screen via scrot, ImageMagick import, or pyautogui'}

    from PIL import Image, ImageDraw, ImageFont

    im = Image.open(raw_tmp).convert('RGBA')
    w, h = im.size
    if draw_grid:
        overlay = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        dr = ImageDraw.Draw(overlay)
        font = None
        for fp in (
            '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
            '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
        ):
            if Path(fp).is_file():
                try:
                    font = ImageFont.truetype(fp, 12)
                    break
                except Exception:
                    pass
        if font is None:
            font = ImageFont.load_default()
        for x in range(0, w, step_px):
            alpha = 125 if x % 200 == 0 else 70
            dr.line([(x, 0), (x, h)], fill=(220, 38, 38, alpha), width=1)
            if x > 0:
                dr.rectangle([(x + 2, 2), (x + 38, 16)], fill=(15, 23, 42, 200))
                dr.text((x + 4, 2), str(x), fill=(255, 255, 255, 245), font=font)
        for y in range(0, h, step_px):
            alpha = 125 if y % 200 == 0 else 70
            dr.line([(0, y), (w, y)], fill=(37, 99, 235, alpha), width=1)
            if y > 0:
                dr.rectangle([(2, y + 2), (38, y + 16)], fill=(15, 23, 42, 200))
                dr.text((4, y + 2), str(y), fill=(255, 255, 255, 245), font=font)
        im = Image.alpha_composite(im, overlay)

    im.convert('RGB').save(out_path)
    try:
        raw_tmp.unlink()
    except OSError:
        pass
    info = cmd_live_apps()
    return {
        'ok': True,
        'screenshot_path': str(out_path),
        'width': w,
        'height': h,
        'grid_step_px': step_px if draw_grid else 0,
        **info,
    }


def cmd_act(args: argparse.Namespace) -> dict[str, Any]:
    """Execute one atomic X11 GUI action via pyautogui/xdotool and auto-capture a post-action grid screenshot."""
    env = _env_x11()
    os.environ['DISPLAY'] = env['DISPLAY']
    import pyautogui

    pyautogui.FAILSAFE = False
    act = args.action
    if act == 'click':
        if args.x is None or args.y is None:
            return {'ok': False, 'error': 'click requires --x and --y'}
        pyautogui.click(x=args.x, y=args.y, clicks=args.clicks, button=args.button)
    elif act == 'double_click':
        if args.x is None or args.y is None:
            return {'ok': False, 'error': 'double_click requires --x and --y'}
        pyautogui.doubleClick(x=args.x, y=args.y, button=args.button)
    elif act == 'right_click':
        if args.x is None or args.y is None:
            return {'ok': False, 'error': 'right_click requires --x and --y'}
        pyautogui.rightClick(x=args.x, y=args.y)
    elif act == 'move':
        if args.x is None or args.y is None:
            return {'ok': False, 'error': 'move requires --x and --y'}
        pyautogui.moveTo(x=args.x, y=args.y, duration=0.12)
    elif act == 'drag':
        if None in (args.x, args.y, args.x2, args.y2):
            return {'ok': False, 'error': 'drag requires --x, --y, --x2, --y2'}
        pyautogui.moveTo(x=args.x, y=args.y, duration=0.1)
        pyautogui.dragTo(args.x2, args.y2, duration=0.35, button=args.button)
    elif act == 'type':
        if args.x is not None and args.y is not None:
            pyautogui.click(x=args.x, y=args.y)
            time.sleep(0.1)
        pyautogui.write(args.text, interval=0.015)
    elif act in ('press', 'key'):
        raw_k = args.keys or args.text or 'enter'
        if '+' in raw_k:
            keys = [k.strip() for k in raw_k.split('+') if k.strip()]
            pyautogui.hotkey(*keys)
        else:
            pyautogui.press(raw_k)
    elif act == 'hotkey':
        raw_k = args.keys or args.text
        keys = [k.strip() for k in raw_k.replace(',', '+').split('+') if k.strip()]
        if not keys:
            return {'ok': False, 'error': 'hotkey requires --keys (e.g. ctrl+s or alt+f4)'}
        pyautogui.hotkey(*keys)
    elif act == 'scroll':
        if args.x is not None and args.y is not None:
            pyautogui.moveTo(args.x, args.y)
        pyautogui.scroll(args.amount, x=args.x, y=args.y)
    elif act in ('focus', 'focus_window', 'activate'):
        title = (args.text or args.keys or '').strip()
        if title:
            flag = ['-i', '-a', title] if title.startswith('0x') else ['-a', title]
            subprocess.run(['wmctrl', *flag], env=env, capture_output=True, check=False, timeout=5)
    else:
        return {'ok': False, 'error': f'Unknown GUI action: {act}'}

    time.sleep(args.settle_s)
    snap = capture_x11_screenshot(Path(args.out), draw_grid=True)
    return {'action': act, **snap}


def cmd_gimp_batch(expr: str, timeout_s: int = 60) -> dict[str, Any]:
    """Run lossless native GIMP Script-Fu batch expression (never corrupts .xcf unlike Pillow)."""
    cmd = ['gimp', '-i', '-b', expr, '-b', '(gimp-quit 0)']
    r = subprocess.run(cmd, env=_env_x11(), capture_output=True, text=True, timeout=timeout_s)
    return {
        'ok': r.returncode == 0,
        'returncode': r.returncode,
        'stdout': r.stdout[-2500:],
        'stderr': r.stderr[-2500:],
    }


def cmd_script(code_str: str, out_path: str = '/tmp/_zen_screen_grid.png', settle_s: float = 0.6) -> dict[str, Any]:
    """Execute a multi-step pyautogui/time Python block on active DISPLAY and return updated grid screenshot."""
    env = _env_x11()
    os.environ['DISPLAY'] = env['DISPLAY']
    import pyautogui
    pyautogui.FAILSAFE = False
    ns: dict[str, Any] = {'pyautogui': pyautogui, 'time': time, 'os': os, 'subprocess': subprocess}
    try:
        exec(compile(code_str, '<zen_gui_script>', 'exec'), ns, ns)
    except Exception as exc:
        snap = capture_x11_screenshot(Path(out_path), draw_grid=True)
        return {'ok': False, 'error': f'{type(exc).__name__}: {exc}', **snap}
    if settle_s > 0:
        time.sleep(settle_s)
    snap = capture_x11_screenshot(Path(out_path), draw_grid=True)
    return {'action': 'script', **snap}


def cmd_reload(target: str, out_path: str = '/tmp/_zen_screen_grid.png') -> dict[str, Any]:
    """Atomically synchronize an edited disk file/profile with its open desktop GUI window."""
    env = _env_x11()
    t_str = target.strip()
    low = t_str.lower()
    p = Path(t_str).expanduser()

    if low == 'thunderbird' or '.thunderbird' in low or low.endswith(('prefs.js', 'abook.sqlite')):
        subprocess.run(['pkill', '-15', '-f', 'thunderbird'], capture_output=True, check=False)
        time.sleep(0.8)
        subprocess.run(['pkill', '-9', '-f', 'thunderbird'], capture_output=True, check=False)
        for lk in Path('/home/user/.thunderbird').glob('*/.parentlock'):
            lk.unlink(missing_ok=True)
        subprocess.Popen(['thunderbird'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        time.sleep(2.4)
    elif p.suffix.lower() in {'.xlsx', '.xls', '.ods', '.csv', '.pptx', '.ppt', '.odp', '.docx', '.doc', '.odt'}:
        if not p.is_file():
            return {'ok': False, 'error': f'Target file does not exist: {p}'}
        subprocess.run(['pkill', '-15', '-f', 'soffice.bin'], capture_output=True, check=False)
        time.sleep(0.6)
        subprocess.run(['pkill', '-9', '-f', 'soffice.bin'], capture_output=True, check=False)
        for lk in _scan_libreoffice_locks():
            Path(lk['lock_path']).unlink(missing_ok=True)
        subprocess.Popen(['/usr/bin/libreoffice', '--norestore', str(p)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        time.sleep(2.6)
    elif p.suffix.lower() in {'.xcf', '.png', '.jpg', '.jpeg', '.bmp', '.webp'}:
        if not p.is_file():
            return {'ok': False, 'error': f'Target image does not exist: {p}'}
        subprocess.run(['pkill', '-15', '-f', 'gimp'], capture_output=True, check=False)
        time.sleep(0.6)
        subprocess.Popen(['gimp', str(p)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        time.sleep(2.8)
    elif low == 'vlc' or p.suffix.lower() in {'.mp4', '.mkv', '.avi', '.mp3', '.wav', '.flac'}:
        subprocess.run(['pkill', '-15', '-x', 'vlc'], capture_output=True, check=False)
        time.sleep(0.5)
        cmd_v = ['vlc', str(p)] if p.is_file() else ['vlc']
        subprocess.Popen(cmd_v, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        time.sleep(2.0)
    else:
        return {'ok': False, 'error': f'Unsupported reload target: {target}'}

    subprocess.run(
        ['/bin/sh', '-c', "for wid in $(wmctrl -l 2>/dev/null | awk '{print $1}'); do wmctrl -ir \"$wid\" -b add,maximized_vert,maximized_horz 2>/dev/null || true; done"],
        env=env, capture_output=True, check=False, timeout=5,
    )
    snap = capture_x11_screenshot(Path(out_path), draw_grid=True)
    return {'action': 'reload', 'reloaded_target': str(target), **snap}


def cmd_recalc_xlsx(filepath: str, timeout_s: int = 90) -> dict[str, Any]:
    """Populate cached formula `<v>` values (and chart series `<c:numCache>` caches) in an `.xlsx` archive
    via isolated headless LibreOffice while preserving PivotTables (`xl/pivotTables/*`) when present."""
    import shutil
    import tempfile
    import zipfile

    p = Path(filepath).expanduser().resolve()
    if not p.is_file():
        return {'ok': False, 'error': f'File not found: {p}'}
    if not zipfile.is_zipfile(p):
        return {'ok': False, 'error': f'Not a valid .xlsx zip archive: {p}'}

    tmp_root = Path(tempfile.mkdtemp(prefix='zen-recalc-'))
    prof_dir = tmp_root / 'lo_profile'
    out_dir = tmp_root / 'out'
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(p, 'r') as zin:
            names = zin.namelist()
            has_pivots = any(n.startswith('xl/pivotTables/') for n in names)
            blobs = {n: zin.read(n) for n in names} if has_pivots else {}

        cmd = [
            '/usr/bin/libreoffice', '--headless', '--norestore',
            f'-env:UserInstallation=file://{prof_dir}',
            '--convert-to', 'xlsx', '--outdir', str(out_dir), str(p),
        ]
        r = subprocess.run(cmd, env=_env_x11(), capture_output=True, text=True, timeout=timeout_s)
        recalc_p = out_dir / p.name
        if r.returncode != 0 or not recalc_p.is_file():
            return {'ok': False, 'error': f'LibreOffice headless recalc failed: {(r.stderr or r.stdout)[-400:]}'}

        import openpyxl

        # When no PivotTables exist, LibreOffice's full recalculated .xlsx populates BOTH worksheet `<v>` caches
        # AND Chart `<c:numCache>` / `<c:strCache>` series caches cleanly.
        if not has_pivots:
            wb_f = openpyxl.load_workbook(recalc_p, data_only=False)
            wb_v = openpyxl.load_workbook(recalc_p, data_only=True)
            updated_cells = 0
            for sname in wb_f.sheetnames:
                ws_f, ws_v = wb_f[sname], wb_v[sname]
                for row_f, row_v in zip(ws_f.iter_rows(values_only=False), ws_v.iter_rows(values_only=False)):
                    for cf, cv in zip(row_f, row_v):
                        if isinstance(cf.value, str) and cf.value.startswith('=') and cv.value is not None:
                            updated_cells += 1
            shutil.move(str(recalc_p), str(p))
            return {'ok': True, 'path': str(p), 'mode': 'full_recalc', 'updated_formula_cells': updated_cells}

        from lxml import etree

        wb_val = openpyxl.load_workbook(recalc_p, data_only=True)

        # Resolve sheet_name -> zip member path via workbook.xml + workbook.xml.rels
        sheet_to_member: dict[str, str] = {}
        if 'xl/workbook.xml' in blobs and 'xl/_rels/workbook.xml.rels' in blobs:
            wb_root = etree.fromstring(blobs['xl/workbook.xml'])
            rels_root = etree.fromstring(blobs['xl/_rels/workbook.xml.rels'])
            rid_to_target: dict[str, str] = {}
            for rel in rels_root:
                rid = rel.get('Id') or ''
                tgt = rel.get('Target') or ''
                if rid and tgt:
                    norm = tgt.lstrip('/')
                    if not norm.startswith('xl/'):
                        norm = 'xl/' + norm
                    rid_to_target[rid] = norm
            for sh_el in wb_root.xpath('//*[local-name()="sheet"]'):
                sname = sh_el.get('name') or ''
                rid = ''
                for k, v in sh_el.attrib.items():
                    if k.endswith('}id') or k == 'r:id':
                        rid = v
                        break
                if sname and rid in rid_to_target and rid_to_target[rid] in blobs:
                    sheet_to_member[sname] = rid_to_target[rid]

        updated_cells = 0
        for sname in wb_val.sheetnames:
            member = sheet_to_member.get(sname)
            if not member or member not in blobs:
                continue
            ws_v = wb_val[sname]
            s_root = etree.fromstring(blobs[member])
            ns_uri = s_root.nsmap.get(None) or 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
            v_tag = f'{{{ns_uri}}}v'
            changed_sheet = False
            for c_el in s_root.xpath('//*[local-name()="c"]'):
                has_f = any(etree.QName(ch).localname == 'f' for ch in c_el)
                if not has_f:
                    continue
                coord = c_el.get('r')
                if not coord:
                    continue
                val = ws_v[coord].value
                if val is None:
                    continue
                v_el = None
                for ch in c_el:
                    if etree.QName(ch).localname == 'v':
                        v_el = ch
                        break
                if v_el is None:
                    v_el = etree.SubElement(c_el, v_tag)
                if isinstance(val, bool):
                    c_el.set('t', 'b')
                    v_el.text = '1' if val else '0'
                elif isinstance(val, (int, float)):
                    if c_el.get('t') in {'str', 's', 'e', 'inlineStr'}:
                        del c_el.attrib['t']
                    v_el.text = str(val)
                else:
                    sval = str(val)
                    c_el.set('t', 'e' if sval.startswith('#') else 'str')
                    v_el.text = sval
                updated_cells += 1
                changed_sheet = True
            if changed_sheet:
                blobs[member] = etree.tostring(s_root, xml_declaration=True, encoding='UTF-8')

        tmp_out = tmp_root / 'patched.xlsx'
        with zipfile.ZipFile(tmp_out, 'w', compression=zipfile.ZIP_DEFLATED) as zout:
            for n in names:
                zout.writestr(n, blobs[n])
        shutil.move(str(tmp_out), str(p))
        return {'ok': True, 'path': str(p), 'mode': 'pivot_preserving_patch', 'updated_formula_cells': updated_cells}
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


def _to_opt_int(v: Any) -> int | None:
    if v is None or v == '':
        return None
    try:
        return int(round(float(v)))
    except Exception:
        return None


def cmd_mut_json(payload_tokens: list[str]) -> dict[str, Any]:
    """Uniform Tier-2 mutation dispatcher for `zen_ctl mut display://active ...` (handles JSON or CLI flags safely)."""
    raw = ' '.join(t for t in payload_tokens if t != '--').strip()
    if not raw:
        return capture_x11_screenshot(Path('/tmp/_zen_screen_grid.png'), draw_grid=True)
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in {"'", '"'}:
        inner = raw[1:-1].strip()
        if inner.startswith('{'):
            raw = inner

    obj: dict[str, Any] | None = None
    if raw.startswith('{'):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                obj = parsed
        except Exception as exc:
            return {'ok': False, 'error': f'Invalid JSON payload for display://active: {exc}'}
    else:
        # Graceful fallback if caller passed CLI-style tokens e.g. `click --x 420 --y 180`
        toks = [t for t in payload_tokens if t != '--']
        if toks and toks[0] == 'act':
            toks = toks[1:]
        sub_ap = argparse.ArgumentParser(add_help=False)
        sub_ap.add_argument('action')
        sub_ap.add_argument('--x', type=float)
        sub_ap.add_argument('--y', type=float)
        sub_ap.add_argument('--x2', type=float)
        sub_ap.add_argument('--y2', type=float)
        sub_ap.add_argument('--clicks', type=int, default=1)
        sub_ap.add_argument('--button', default='left')
        sub_ap.add_argument('--text', default='')
        sub_ap.add_argument('--keys', default='')
        sub_ap.add_argument('--amount', type=int, default=-3)
        sub_ap.add_argument('--settle-s', type=float, default=0.6)
        sub_ap.add_argument('--out', default='/tmp/_zen_screen_grid.png')
        try:
            ns_cli, _ = sub_ap.parse_known_args(toks)
            ns_cli.x = _to_opt_int(ns_cli.x)
            ns_cli.y = _to_opt_int(ns_cli.y)
            ns_cli.x2 = _to_opt_int(ns_cli.x2)
            ns_cli.y2 = _to_opt_int(ns_cli.y2)
            return cmd_act(ns_cli)
        except SystemExit:
            return {'ok': False, 'error': f'Could not parse display://active payload: {raw[:200]}'}

    raw_act = str(obj.get('action') or obj.get('op') or 'click').strip()
    act_map = {
        'doubleclick': 'double_click',
        'double_click': 'double_click',
        'rightclick': 'right_click',
        'right_click': 'right_click',
        'moveto': 'move',
        'dragto': 'drag',
        'typewrite': 'type',
        'write': 'type',
    }
    act = act_map.get(raw_act.lower(), raw_act.lower())
    if act in {'obs', 'screenshot', 'capture'}:
        return capture_x11_screenshot(Path(obj.get('out') or '/tmp/_zen_screen_grid.png'), draw_grid=bool(obj.get('grid', True)))

    x = obj.get('x', obj.get('x1', obj.get('start_x')))
    y = obj.get('y', obj.get('y1', obj.get('start_y')))
    x2 = obj.get('x2', obj.get('to_x', obj.get('end_x')))
    y2 = obj.get('y2', obj.get('to_y', obj.get('end_y')))
    if isinstance(obj.get('from'), (list, tuple)) and len(obj['from']) >= 2:
        x, y = obj['from'][0], obj['from'][1]
    if isinstance(obj.get('to'), (list, tuple)) and len(obj['to']) >= 2:
        x2, y2 = obj['to'][0], obj['to'][1]

    raw_keys = obj.get('keys') if obj.get('keys') is not None else obj.get('key')
    if isinstance(raw_keys, (list, tuple)):
        keys_s = '+'.join(str(k).strip() for k in raw_keys if str(k).strip())
    else:
        keys_s = str(raw_keys or '')

    amt = obj.get('amount', obj.get('dy', obj.get('scroll_amount')))
    if amt is None and act == 'scroll':
        amt = obj.get('clicks', -3)

    ns = argparse.Namespace(
        action=act,
        x=_to_opt_int(x),
        y=_to_opt_int(y),
        x2=_to_opt_int(x2),
        y2=_to_opt_int(y2),
        clicks=int(obj.get('clicks') or 1) if act != 'scroll' else 1,
        button=str(obj.get('button') or 'left'),
        text=str(obj.get('text') or obj.get('title') or obj.get('win_id') or ''),
        keys=keys_s,
        amount=int(round(float(amt))) if amt is not None else -3,
        settle_s=float(obj.get('settle_s') or 0.6),
        out=str(obj.get('out') or '/tmp/_zen_screen_grid.png'),
    )
    return cmd_act(ns)


def main() -> int:
    ap = argparse.ArgumentParser(description='Zen Code-First Live-Window & X11 GUI Fallback Helper')
    sub = ap.add_subparsers(dest='sub', required=True)

    sub.add_parser('live-apps')

    p_sc = sub.add_parser('screenshot')
    p_sc.add_argument('--out', default='/tmp/_zen_screen_grid.png')
    p_sc.add_argument('--no-grid', action='store_true')
    p_sc.add_argument('--step', type=int, default=100)

    p_act = sub.add_parser('act')
    p_act.add_argument('action', choices=['click', 'double_click', 'right_click', 'move', 'drag', 'type', 'press', 'hotkey', 'scroll'])
    p_act.add_argument('pos', nargs='*', default=[], help='Optional positional X Y or key/text fallback')
    p_act.add_argument('--x', type=int)
    p_act.add_argument('--y', type=int)
    p_act.add_argument('--x2', type=int)
    p_act.add_argument('--y2', type=int)
    p_act.add_argument('--clicks', type=int, default=1)
    p_act.add_argument('--button', default='left')
    p_act.add_argument('--text', default='')
    p_act.add_argument('--keys', default='')
    p_act.add_argument('--amount', type=int, default=-3)
    p_act.add_argument('--settle-s', type=float, default=0.6)
    p_act.add_argument('--out', default='/tmp/_zen_screen_grid.png')

    p_script = sub.add_parser('script')
    p_script.add_argument('code', help='Python snippet using `pyautogui` and `time.sleep(...)`')
    p_script.add_argument('--settle-s', type=float, default=0.6)
    p_script.add_argument('--out', default='/tmp/_zen_screen_grid.png')

    p_reload = sub.add_parser('reload')
    p_reload.add_argument('target', help='File path (e.g. /home/user/Desktop/foo.xlsx) or app name (thunderbird, vlc)')
    p_reload.add_argument('--out', default='/tmp/_zen_screen_grid.png')

    p_gimp = sub.add_parser('gimp-batch')
    p_gimp.add_argument('expr', help='Script-Fu expression, e.g. "(let* ((img (car (gimp-file-load RUN-NONINTERACTIVE ...)))) ...)"')

    p_recalc = sub.add_parser('recalc-xlsx')
    p_recalc.add_argument('filepath', help='Path to .xlsx workbook to losslessly recalculate cached formula values')

    p_mut = sub.add_parser('mut-json')
    p_mut.add_argument('payload', nargs=argparse.REMAINDER, help='JSON or CLI action payload for display://active')

    args = ap.parse_args()
    if args.sub == 'live-apps':
        res = cmd_live_apps()
    elif args.sub == 'screenshot':
        res = capture_x11_screenshot(Path(args.out), draw_grid=not args.no_grid, step_px=args.step)
    elif args.sub == 'act':
        pos = list(getattr(args, 'pos', []) or [])
        if args.x is None and len(pos) >= 2 and pos[0].lstrip('-').isdigit() and pos[1].lstrip('-').isdigit():
            args.x, args.y = int(pos[0]), int(pos[1])
            if args.x2 is None and len(pos) >= 4 and pos[2].lstrip('-').isdigit() and pos[3].lstrip('-').isdigit():
                args.x2, args.y2 = int(pos[2]), int(pos[3])
        elif len(pos) >= 1:
            if args.action in ('hotkey', 'press') and not args.keys:
                args.keys = '+'.join(pos)
            elif args.action == 'type' and not args.text:
                args.text = ' '.join(pos)
        res = cmd_act(args)
    elif args.sub == 'script':
        res = cmd_script(args.code, out_path=args.out, settle_s=args.settle_s)
    elif args.sub == 'reload':
        res = cmd_reload(args.target, out_path=args.out)
    elif args.sub == 'gimp-batch':
        res = cmd_gimp_batch(args.expr)
    elif args.sub == 'recalc-xlsx':
        res = cmd_recalc_xlsx(args.filepath)
    elif args.sub == 'mut-json':
        res = cmd_mut_json(args.payload)
    else:
        res = {'ok': False, 'error': args.sub}

    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get('ok', True) else 1


if __name__ == '__main__':
    raise SystemExit(main())
