# shadowbox-windows.zip uretir. windows/indirilen/ icinde gomulu Python + wheel dosyalari varsa
# kurulum istemeyen paket, yoksa bilgisayarda Python isteyen kucuk paket cikar.
import glob, os, zipfile
KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOSYA = ['app.py', 'motor.py', 'web/index.html', 'ornek/spiderman.png', 'simge.ico', 'README.md']
gom = glob.glob(f'{KOK}/windows/indirilen/python-*-embed-amd64.zip')
teker = glob.glob(f'{KOK}/windows/indirilen/*.whl')
with zipfile.ZipFile(f'{KOK}/shadowbox-windows.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    for f in DOSYA:
        z.write(f'{KOK}/{f}', f'Shadowbox/{f}')
    z.write(f'{KOK}/windows/Baslat.bat', 'Shadowbox/Baslat.bat')
    if gom and len(teker) >= 3:
        with zipfile.ZipFile(gom[0]) as p:
            for n in p.namelist():
                veri = p.read(n)
                if n.endswith('._pth'):            # paketler ve program klasoru bulunsun
                    veri += b'\r\nLib\\site-packages\r\n..\r\n'
                z.writestr(f'Shadowbox/python/{n}', veri)
        for w in teker:
            with zipfile.ZipFile(w) as p:
                for n in p.namelist():
                    z.writestr(f'Shadowbox/python/Lib/site-packages/{n}', p.read(n))
print('shadowbox-windows.zip', round(os.path.getsize(f'{KOK}/shadowbox-windows.zip') / 1e6, 1), 'MB',
      '(kurulumsuz)' if gom and len(teker) >= 3 else '(Python kurulu olmali)')
