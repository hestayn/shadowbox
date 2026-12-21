#!/usr/bin/env python3
"""Shadowbox Studio: yerel uygulama. `python3 app.py` -> tarayicida acilir.
Komut satiri: python3 app.py --golge cizim.png [--resim ic.png] --cikti klasor
"""
import argparse, base64, io, json, os, shutil, sys, tempfile, threading, time, urllib.request, webbrowser, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import motor as m

KOK = os.path.dirname(os.path.abspath(__file__))
SON = {'dir': None}                      # son uretilen paket
KILIT = threading.Lock()


def veri(url):
    """data: URL -> dosya nesnesi"""
    return io.BytesIO(base64.b64decode(url.split(',', 1)[1])) if url else None


def png(im):
    b = io.BytesIO(); im.save(b, 'PNG')
    return 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()


def onizle(q):
    a = m.Ayar(**q.get('ayar', {}))
    ciz = m.hazirla(veri(q['golge']), a)
    masks = m.all_masks(ciz, a)
    wall, mm = m.preview(ciz, a, masks, 900, ic=veri(q.get('resim')))
    return {'duvar': png(wall), 'mm': mm, 'paneller': png(m.panel_sheet(masks)), **m.rapor(ciz, a, masks)}


def uret(q):
    a = m.Ayar(**q.get('ayar', {}))
    out = tempfile.mkdtemp(prefix='shadowbox-')
    r = m.build(veri(q['golge']), veri(q.get('resim')), a, out)
    with zipfile.ZipFile(f'{out}/shadowbox.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        for base, _, files in os.walk(out):
            for f in files:
                p = os.path.join(base, f)
                rel = os.path.relpath(p, out)
                if f != 'shadowbox.zip' and not rel.startswith('montaj'):
                    z.write(p, rel)
    if SON['dir']:
        shutil.rmtree(SON['dir'], ignore_errors=True)
    SON['dir'] = out
    parts = sorted(f[:-4] for f in os.listdir(f'{out}/montaj') if f.endswith('.stl'))
    return {'parcalar': parts, **r}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, kind='application/json', code=200, name=None):
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        if name:
            self.send_header('Content-Disposition', f'attachment; filename="{name}"')
        self.end_headers()
        self.wfile.write(body)

    def local(self):                      # yalnizca bu bilgisayardan, DNS rebinding'e karsi
        return self.headers.get('Host', '').split(':')[0] in ('127.0.0.1', 'localhost')

    def do_GET(self):
        if not self.local():
            return self.send(b'', code=403)
        path = self.path.split('?')[0]
        if path == '/':
            with open(f'{KOK}/web/index.html', 'rb') as f:
                return self.send(f.read(), 'text/html; charset=utf-8')
        if path == '/api/surum':
            return self.send(SURUM.encode(), 'text/plain')
        if path == '/ornek.png':
            with open(f'{KOK}/ornek/spiderman.png', 'rb') as f:
                return self.send(f.read(), 'image/png')
        if path == '/paket.zip' and SON['dir']:
            with open(f"{SON['dir']}/shadowbox.zip", 'rb') as f:
                return self.send(f.read(), 'application/zip', name='shadowbox.zip')
        if path.startswith('/parca/') and SON['dir']:
            name = os.path.basename(path)
            p = f"{SON['dir']}/montaj/{name}.stl"
            if name.replace('_', '').isalnum() and os.path.isfile(p):
                with open(p, 'rb') as f:
                    return self.send(f.read(), 'model/stl')
        self.send(b'', code=404)

    def do_POST(self):
        if not self.local() or self.headers.get('Content-Type') != 'application/json':
            return self.send(b'', code=403)
        try:
            n = int(self.headers['Content-Length'])
            if n > 60_000_000:
                raise ValueError('Dosya cok buyuk')
            q = json.loads(self.rfile.read(n))
            with KILIT:
                if self.path == '/api/kapat':
                    threading.Thread(target=self.server.shutdown).start()
                    r = {}
                elif self.path == '/api/onizle':
                    r = onizle(q)
                elif self.path == '/api/uret':
                    r = uret(q)
                elif self.path == '/api/sablon':
                    r = {k: png(v) for k, v in m.sablonlar(m.Ayar(**q.get('ayar', {}))).items()}
                else:
                    return self.send(b'', code=404)
            self.send(json.dumps(r).encode())
        except Exception as e:
            self.send(json.dumps({'hata': str(e)}).encode(), code=400)


def surum():
    """programin dosyalari degistiyse degisir"""
    d = os.path.dirname(os.path.abspath(__file__))
    return str(max(os.path.getmtime(os.path.join(d, f)) for f in ('app.py', 'motor.py')))


SURUM = surum()


def ac_url(url, veri=None):
    ac = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    r = urllib.request.Request(url, veri, {'Content-Type': 'application/json'} if veri else {})
    return ac.open(r, timeout=2).read(2000)


def eskiyse_kapat(url):
    """acik olan program eski dosyalarla calisiyorsa kapatir; kapattiysa True"""
    try:
        if ac_url(url + 'api/surum').decode() == SURUM:
            return False
    except OSError:
        pass                                            # surum sormayi bilmeyen daha eski program
    try:
        ac_url(url + 'api/kapat', b'{}')
    except OSError:
        return False
    for _ in range(30):
        if not acik_mi(url):
            return True
        time.sleep(.2)
    return False


def acik_mi(url):
    """bu adreste program zaten calisiyor mu"""
    try:
        ac = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return b'<title>Shadowbox Studio</title>' in ac.open(url, timeout=1).read(2000)
    except OSError:
        return False


def main():
    if sys.stdout is None:                     # pythonw (Windows): konsol yok
        sys.stdout = sys.stderr = open(os.devnull, 'w')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--golge'); ap.add_argument('--resim'); ap.add_argument('--cikti', default='cikti')
    ap.add_argument('--port', type=int, default=8765); ap.add_argument('--tarayici-acma', action='store_true')
    for k, v in m.VARSAYILAN.items():
        if k != 'ters':
            ap.add_argument('--' + k, type=type(v) if isinstance(v, str) else float, default=v)
    ap.add_argument('--ters', action='store_true')
    A = ap.parse_args()
    if A.golge:
        r = m.build(A.golge, A.resim, m.Ayar(**vars(A)), A.cikti, log=print)
        for k, v in r['stats']:
            print(f'  {k}: {v}')
        for w in r['warnings']:
            print('UYARI:', w)
        return
    url = f'http://127.0.0.1:{A.port}/'
    if acik_mi(url) and not eskiyse_kapat(url):  # ikinci cift tiklama: yalnizca sayfayi ac
        print(f'Zaten acik: {url}')
        if not A.tarayici_acma:
            webbrowser.open(url)
        return
    try:
        srv = ThreadingHTTPServer(('127.0.0.1', A.port), H)
    except OSError:
        srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
    url = f'http://127.0.0.1:{srv.server_port}/'
    print(f'Shadowbox Studio: {url}   (kapatmak icin Ctrl+C)')
    if not A.tarayici_acma:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if SON['dir']:
            shutil.rmtree(SON['dir'], ignore_errors=True)


if __name__ == '__main__':
    main()
