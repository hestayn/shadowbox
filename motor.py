"""Shadowbox motoru: golge cizimi + ic resim -> 3D baski parcalari.

Koordinatlar (mm): x saga, y yukari, z duvardan disari. LED (0,0,h), yuzu duvara (plakaya) bakar.
Yan paneller kisa ve ust kenari sekillidir: isik ustlerinden/aralarindan tasar, golgeyi cizer.
Paneller resim plakasindaki yuvalara SIKI GECER. LED ortadaki ince ayak (veya kenar koluyla) tasinir.
"""
import io, json, os
import numpy as np
from PIL import Image, ImageDraw, ImageOps, ImageFont
from scipy import ndimage as nd

TH, CELL, PL = 1.6, 0.2, 2.0       # panel kalinligi, cozunurluk, plaka kalinligi
EDGE = 1.2                         # yuvanin disinda kalan plaka payi
BZ = 15.0                          # kutu derinligi (duvar -> plaka arkasi)
USB_EN, USB_BOY = 15.0, 15.0       # Type-C disi soket karti (CC pinlerinde 5.1k direncli)
DIE = 2.0                          # LED isik yuzeyi capi
RIM = 4.0                          # panel tabani
TAB = 12.0                         # gecme dili genisligi
SABLON, SABLON_MM = (2400, 3200), 0.25
PANELS = (('sag', 0, 1), ('sol', 0, -1), ('ust', 1, 1), ('alt', 1, -1))
ARM_W = 3.0                        # LED ayaginin genisligi (duvarda tek ince iz)
YON = {'sag': 0.0, 'ust': np.pi / 2, 'sol': np.pi, 'alt': -np.pi / 2}

PAY, KOSE, PAH, DUVAR = 4.0, 12.0, 3.0, 6.0   # kutu: panel disi pay, kose yaricapi, arka pah, duvar
LED_H = 50.0                                   # LED isik yuzeyi - plaka: SABIT
BORU_R = 7.0                                   # ayak taban yaricapi
GAP = 6.5                                      # ayak govdesinin ucu - LED (buradan tek ince kol cikar)
AYAK_PROFIL = ((0, BORU_R), (1, 6.6), (3, 4.8), (6, 3.6), (10, 3.0), (LED_H - GAP, 3.0))   # (yukseklik, yaricap)
VARSAYILAN = dict(olcek=100, dx=0, dy=0, esik=128, en=100, boy=150, ters=False,
                  bosluk=0.10, tabla=220, ayak='orta')
YUVA_RI, YUVA_RD, DELIK_R = 4.2, 5.4, 3.2      # LED yuvasi ic/dis yaricap, mercek deligi
YARIK = .55                                    # yan yariklarin yarim acisi (rad)


class Ayar:
    def __init__(self, **kw):
        p = {**VARSAYILAN, **{k: v for k, v in kw.items() if k in VARSAYILAN}}
        num = lambda k, lo, hi: float(min(hi, max(lo, float(p[k]))))
        self.olcek, self.dx, self.dy = num('olcek', 25, 300), num('dx', -400, 400), num('dy', -500, 500)
        self.esik, self.led, self.ters = num('esik', 5, 250), LED_H, bool(p['ters'])
        self.W, self.H = num('en', 100, 220), num('boy', 150, 260)        # elektronik daha kucuge sigmaz
        self.bosluk, self.tabla = num('bosluk', 0.0, 0.5), num('tabla', 100, 500)
        self.ayak = p['ayak'] if p['ayak'] in YON else 'orta'
        self.Wd, self.Hd = self.W + 2 * PAY, self.H + 2 * PAY            # kutunun dis olcusu
        self.IX, self.IY = self.W / 2 - EDGE - TH, self.H / 2 - EDGE - TH   # panel ic yuzleri
        self.z0 = BZ + PL
        self.h = self.z0 + self.led
        self.params = dict(olcek=self.olcek, dx=self.dx, dy=self.dy, esik=self.esik,
                           en=self.W, boy=self.H, ters=self.ters, bosluk=self.bosluk, tabla=self.tabla, ayak=self.ayak)

    def screws(self):
        return [(sx * (self.IX - 8), sy * (self.IY - 8)) for sx in (-1, 1) for sy in (-1, 1)]

    def arm(self):
        """kenar kolu: yonu (rad) ve merkezden uzakligi"""
        rs = (self.IY if self.ayak in ('ust', 'alt') else self.IX) - 5
        return YON.get(self.ayak, 0.0), float(rs)

    def yerel(self, s0, s1, t0, t1):
        """kol eksenindeki (s, t) dikdortgeninin (x0, x1, y0, y1) karsiligi"""
        ang = YON[self.ayak]
        c, n = np.round([np.cos(ang), np.sin(ang)]), np.round([-np.sin(ang), np.cos(ang)])
        p = np.array([c * s_ + n * t_ for s_ in (s0, s1) for t_ in (t0, t1)])
        return (p[:, 0].min(), p[:, 0].max(), p[:, 1].min(), p[:, 1].max())

    def delikler(self):
        """plakada LED icin acilan delikler (kablo / gecme yuvasi)"""
        g = self.bosluk / 2
        if self.ayak == 'orta':
            return [sq(0, 0, 10 + 2 * g)]
        _, rs = self.arm()
        return [self.yerel(rs - 4, rs + 1, 5, 9),
                self.yerel(rs - 2.5 - g, rs + 2.5 + g, -ARM_W / 2 - g, ARM_W / 2 + g)]


# ------------------------------------------------------------ mesh yardimcilari
def stl_bytes(tris):
    t = np.asarray(tris, np.float32).reshape(-1, 3, 3)
    rec = np.zeros(len(t), dtype=[('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')])
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    rec['n'] = n / np.maximum(np.linalg.norm(n, axis=1)[:, None], 1e-9)
    rec['v'] = t
    return b'\0' * 80 + np.uint32(len(t)).tobytes() + rec.tobytes()


def box(x0, x1, y0, y1, z0, z1):
    v = np.array([[x, y, z] for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)], float)
    q = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return [v[[a, b, c]] for a, b, c, d in q] + [v[[a, c, d]] for a, b, c, d in q]


def slab(u, v, w, holes=(), axes=(0, 1, 2)):
    """dikdortgen delikli levha. u,v: levha duzlemi, w: kalinlik; axes: u,v,w -> x,y,z"""
    us = sorted({u[0], u[1], *[e for h in holes for e in h[:2] if u[0] < e < u[1]]})
    vs = sorted({v[0], v[1], *[e for h in holes for e in h[2:] if v[0] < e < v[1]]})
    dolu = np.array([[not any(h[0] < (a + b) / 2 < h[1] and h[2] < (c + d) / 2 < h[3] for h in holes)
                      for a, b in zip(us, us[1:])] for c, d in zip(vs, vs[1:])], bool)
    # tek parca kapali yuzey: komsu hucreler koseleri paylasir, ic duvar yoktur (goruntude ek yeri cikmaz)
    nv, nu = dolu.shape
    n = (nv + 1) * (nu + 1)
    idx = np.arange(n).reshape(nv + 1, nu + 1)
    P = np.zeros((2 * n, 3))
    U, V = np.meshgrid(us, vs)
    P[:, axes[0]], P[:, axes[1]], P[:, axes[2]] = np.tile(U.ravel(), 2), np.tile(V.ravel(), 2), np.repeat(w, n)
    J, I = np.nonzero(dolu)
    k00, k10, k11, k01 = idx[J, I], idx[J, I + 1], idx[J + 1, I + 1], idx[J + 1, I]
    Q = [np.stack([k00, k01, k11, k10], 1), np.stack([k00, k10, k11, k01], 1) + n]
    pad = np.pad(dolu, 1)
    for dj, di, p, q in ((-1, 0, k00, k10), (0, 1, k10, k11), (1, 0, k11, k01), (0, -1, k01, k00)):
        e = ~pad[J + 1 + dj, I + 1 + di]
        Q.append(np.stack([p[e], q[e], q[e] + n, p[e] + n], 1))
    Q = np.concatenate(Q)
    F = np.concatenate([Q[:, [0, 1, 2]], Q[:, [0, 2, 3]]])
    if (axes[1] - axes[0]) % 3 != 1:                     # eksen sirasi tek permutasyonsa yuzleri cevir
        F = F[:, ::-1]
    return list(P[F])


def sq(x, y, s):
    return (x - s / 2, x + s / 2, y - s / 2, y + s / 2)


def ring(ro, ri, z0, z1, n=72):
    """halka (boru dilimi)"""
    t = np.linspace(0, 2 * np.pi, n + 1)
    o = [(ro * np.cos(a), ro * np.sin(a)) for a in t]
    i = [(ri * np.cos(a), ri * np.sin(a)) for a in t]
    out = []
    for k in range(n):
        A, B, C, D = (*o[k], z0), (*o[k + 1], z0), (*o[k + 1], z1), (*o[k], z1)
        E, F, G, H = (*i[k], z0), (*i[k + 1], z0), (*i[k + 1], z1), (*i[k], z1)
        for q in ((A, B, C, D), (F, E, H, G), (D, C, G, H), (B, A, E, F)):
            out += [np.array([q[0], q[1], q[2]]), np.array([q[0], q[2], q[3]])]
    return out


def torna(dis, ic, n=96):
    """donel kati: dis ve ic [(z, r)] profilleri (ikisi de ayni z'de baslayip biter)"""
    zs = sorted({z for z, _ in dis} | {z for z, _ in ic})
    ro = np.interp(zs, *zip(*dis))
    # ic profilde basamak olabilir (ayni z iki kez): oldugu gibi kullan
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    halka = lambda z, r: np.stack([r * np.cos(t), r * np.sin(t), np.full(n, z)], 1)
    yol = [halka(z, r) for z, r in zip(zs, ro)] + [halka(z, r) for z, r in reversed(ic)]
    yol.append(yol[0])
    out = []
    for A, B in zip(yol, yol[1:]):
        for k in range(n):
            m = (k + 1) % n
            out += [np.array([A[k], A[m], B[m]]), np.array([A[k], B[m], B[k]])]
    return out


def cevre(hx, hy, d, r, ek, n=10):
    """yuvarlak kosel dikdortgenin d kadar iceri alinmis hatti.
    ek: {'sag'|'ust'|'sol'|'alt': [(koordinat, bu noktadaki d), ...]} duz kenara eklenen kirik noktalar."""
    x, y = hx - d, hy - d
    cx, cy = x - r, y - r
    pts = []
    for yan, aci, merkez in (('sag', 0, (cx, -cy)), ('ust', 90, (cx, cy)), ('sol', 180, (-cx, cy)), ('alt', 270, (-cx, -cy))):
        # kose yayi (bu kenardan once gelen)
        for a in np.radians(np.linspace(aci - 90, aci, n)):
            pts.append((merkez[0] + r * np.cos(a), merkez[1] + r * np.sin(a)))
        ters = yan in ('ust', 'sol')
        for c, dd in sorted(ek.get(yan, []), reverse=ters):
            pts.append({'sag': (hx - dd, c), 'sol': (-(hx - dd), c), 'ust': (c, hy - dd), 'alt': (c, -(hy - dd))}[yan])
    return pts


def govde(hx, hy, profil, ic, r_dis, r_ic, delik=(), cep=()):
    """kapali yuvarlak halka. profil: [(z, dis iceri alma)], ic: ic duvarin iceri alinmasi.
    delik: (kenar, u0, u1, z0, z1)   cep: (kenar, u0, u1, d) duvarin inceltildigi yer"""
    zs = sorted({z for z, _ in profil} | {z for h in delik for z in h[3:]})
    dis_d = lambda z: float(np.interp(z, *zip(*profil)))
    O, I = [], []
    for z in zs:
        d = dis_d(z)
        eo, ei = {}, {}
        for yan, u0, u1 in [h[:3] for h in delik]:
            eo.setdefault(yan, []).extend([(u0, d), (u1, d)])
        for yan, u0, u1, dc in cep:
            eo.setdefault(yan, []).extend([(u0 - .5, d), (u0, d), (u1, d), (u1 + .5, d)])
        for yan, lst in eo.items():
            for u, _ in lst:
                di = ic
                for cy, u0, u1, dc in cep:
                    if cy == yan and u0 - 1e-6 <= u <= u1 + 1e-6:
                        di = max(dc, d + 1.2)
                ei.setdefault(yan, []).append((u, di))
        O.append([(*p, z) for p in cevre(hx, hy, d, r_dis - d, eo)])
        I.append([(*p, z) for p in cevre(hx, hy, ic, r_ic, ei)])
    O, I = np.array(O), np.array(I)
    nj, ni = O.shape[0] - 1, O.shape[1]
    solid = np.ones((nj, ni), bool)
    for yan, u0, u1, z0, z1 in delik:
        k = 0 if yan in ('ust', 'alt') else 1
        sec = {'sag': lambda p: p[0] > hx / 2, 'sol': lambda p: p[0] < -hx / 2,
               'ust': lambda p: p[1] > hy / 2, 'alt': lambda p: p[1] < -hy / 2}[yan]
        for j in range(nj):
            for i in range(ni):
                m = (O[j, i] + O[j, (i + 1) % ni]) / 2
                if sec(m) and u0 < m[k] < u1 and z0 < (zs[j] + zs[j + 1]) / 2 < z1:
                    solid[j, i] = False
    T = []
    def q(a, b, c, d):
        T.extend([np.array([a, b, c]), np.array([a, c, d])])
    for j in range(nj):
        for i in range(ni):
            n = (i + 1) % ni
            if not solid[j, i]:
                continue
            q(O[j, i], O[j, n], O[j + 1, n], O[j + 1, i])
            q(I[j, n], I[j, i], I[j + 1, i], I[j + 1, n])
            if j == 0 or not solid[j - 1, i]:
                q(O[j, n], O[j, i], I[j, i], I[j, n])
            if j == nj - 1 or not solid[j + 1, i]:
                q(O[j + 1, i], O[j + 1, n], I[j + 1, n], I[j + 1, i])
            if not solid[j, i - 1]:
                q(O[j, i], O[j + 1, i], I[j + 1, i], I[j, i])
            if not solid[j, n]:
                q(O[j + 1, n], O[j, n], I[j, n], I[j + 1, n])
    return T


def fill_diagonals(s):
    while True:
        a, b, c, d = s[:-1, :-1], s[1:, :-1], s[:-1, 1:], s[1:, 1:]
        k1, k2 = a & d & ~b & ~c, b & c & ~a & ~d
        if not (k1.any() or k2.any()):
            return s
        s[1:, :-1] |= k1
        s[:-1, :-1] |= k2


def yumusak_kati(f, us, zs, ic, dis):
    """Alan f'nin >0.5 oldugu bolgeyi yumusak kenarli (marching squares) kapali mesh yapar.
    f: (len(zs), len(us)) dugum degerleri, dis cercevesi 0 olmali. ic/dis: (u, z) -> iki yuzun 3B noktalari.
    Ic bolgedeki dolu kareler buyuk bloklara birlestirilir (dosya kucuk kalsin)."""
    nz, nu = f.shape
    ins = f > .5
    U, Z = np.meshgrid(us, zs)
    def kesis(a, b):                                        # iki dugum arasinda 0.5'i gecen oran
        d = np.where(f[b] == f[a], 1, f[b] - f[a])
        return np.clip((.5 - f[a]) / d, .02, .98)
    yatay = (slice(None), slice(None, -1)), (slice(None), slice(1, None))
    dikey = (slice(None, -1), slice(None)), (slice(1, None), slice(None))
    pts = [np.stack([U, Z], -1).reshape(-1, 2)]
    for a, b in (yatay, dikey):
        t = kesis(a, b)
        pts.append(np.stack([U[a] + (U[b] - U[a]) * t, Z[a] + (Z[b] - Z[a]) * t], -1).reshape(-1, 2))
    node = np.arange(nz * nu).reshape(nz, nu)
    he = nz * nu + np.arange(nz * (nu - 1)).reshape(nz, nu - 1)
    ve = nz * nu + he.size + np.arange((nz - 1) * nu).reshape(nz - 1, nu)
    koseler = [node[:-1, :-1], node[:-1, 1:], node[1:, 1:], node[1:, :-1],
               he[:-1], ve[:, 1:], he[1:], ve[:, :-1]]      # 4 kose + 4 kenar kesisimi (saat tersi)
    ck = [ins[:-1, :-1], ins[:-1, 1:], ins[1:, 1:], ins[1:, :-1]]
    durum = ck[0] + 2 * ck[1] + 4 * ck[2] + 8 * ck[3]
    ust, duvar, ek = [], [], []
    # buyuk dolu bloklar: merkezden cevredeki butun dugumlere yelpaze
    bos = durum == 15
    toplam = len(pts[0]) + len(pts[1]) + len(pts[2])
    for K in (32, 16, 8, 4):
        for j in range(0, nz - K, K):
            for i in range(0, nu - K, K):
                if bos[j:j + K, i:i + K].all():
                    bos[j:j + K, i:i + K] = False
                    durum[j:j + K, i:i + K] = 0
                    cevre_ = np.concatenate([node[j, i:i + K], node[j:j + K, i + K],
                                             node[j + K, i + K:i:-1], node[j + K:j:-1, i]])
                    m_ = toplam + len(ek)
                    ek.append(((us[i] + us[i + K]) / 2, (zs[j] + zs[j + K]) / 2))
                    ust.append(np.stack([np.full(len(cevre_), m_), cevre_, np.roll(cevre_, -1)], 1))
    for d in range(1, 16):
        J, I = np.nonzero(durum == d)
        if not len(J):
            continue
        cok = []
        for k in range(4):
            if d >> k & 1:
                cok.append(k)
            if (d >> k & 1) != (d >> (k + 1) % 4 & 1):
                cok.append(4 + k)
        v = np.stack([koseler[k][J, I] for k in cok], 1)
        for t in range(1, len(cok) - 1):
            ust.append(v[:, [0, t, t + 1]])
        for n, k in enumerate(cok):                          # iki kesisim arasi = dik duvar
            if k >= 4 and cok[(n + 1) % len(cok)] >= 4:
                duvar.append(v[:, [n, (n + 1) % len(cok)]])
    P = np.concatenate(pts + ([np.array(ek)] if ek else []))
    T, W = np.concatenate(ust), np.concatenate(duvar)
    used, ters = np.unique(T, return_inverse=True)
    yeni = np.zeros(len(P), int); yeni[used] = np.arange(len(used))
    T, W, P, n = yeni[T], yeni[W], P[used], len(used)
    V = np.concatenate([ic(P[:, 0], P[:, 1]), dis(P[:, 0], P[:, 1])])
    p, q = W[:, 0], W[:, 1]
    F = np.concatenate([T[:, ::-1], T + n, np.stack([p, q, q + n], 1), np.stack([p, q + n, p + n], 1)])
    return V, F


def alan(mask, sigma=1.0):
    """hucre maskesi -> yumusatilmis dugum alani (cevresine bir sira bos eklenir)"""
    return nd.gaussian_filter(np.pad(mask, 1).astype(float), sigma, mode='constant')


def kalin(solid):
    """ince yerleri kalinlastirir: yumusatinca kopmasin, basilabilsin"""
    kare = np.ones((3, 3), bool)
    return solid | nd.binary_dilation(solid & ~nd.binary_opening(solid, kare), kare)


# ------------------------------------------------------------ cizim
def load_gray(src):
    if hasattr(src, 'seek'):
        src.seek(0)
    im = Image.open(src).convert('RGBA')
    if max(im.size) > 5000:
        im.thumbnail((5000, 5000))
    bg = Image.new('RGBA', im.size, 'white')       # saydam zemin = isik
    return Image.alpha_composite(bg, im).convert('L')


def hazirla(src, a):
    """(gri dizi, 1 piksel kac mm, mod). Sablon boyutundaysa birebir; degilse kirpilip sigdirilir."""
    g = load_gray(src)
    if a.ters:
        g = ImageOps.invert(g)
    olcek = a.olcek / 100
    if g.width == SABLON[0] and g.height >= SABLON[1]:      # sablon (uzun olani da: ortasi ayni yerde)
        return kutuya_bagli(np.array(g, float), SABLON_MM * olcek, a), SABLON_MM * olcek, 'sablon'
    bb = g.point(lambda v: 255 if v < a.esik else 0).getbbox()
    if bb is None:
        raise ValueError('Cizimde siyah bolge yok. Esigi degistir veya "renkleri ters cevir"i dene.')
    g = ImageOps.expand(g.crop(bb), border=2, fill=255)
    uzun = 800 * olcek                                   # %100 = uzun kenar 80 cm
    mm = uzun / max(g.size)
    if mm < 0.25:
        g = g.resize((max(1, round(g.width * mm / 0.25)), max(1, round(g.height * mm / 0.25))), Image.LANCZOS)
        mm = uzun / max(g.size)
    return kutuya_bagli(np.array(g, float), mm, a), mm, 'otomatik'


def kutuya_bagli(img, mm, a):
    """Buyutunce kutuya degen cizgiler kutudan kopar. Acilan bosluk, cizgiler kutuya dogru isinsal
    uzatilarak doldurulur; boylece %100'de bagli olan her sey bagli kalir."""
    s = a.olcek / 100
    if s <= 1:
        return img
    k = a.h / a.led
    bx, by = a.Wd / 2 * k, a.Hd / 2 * k                      # kutunun duvardaki golgesi (yari olculer)
    cy, cx = (img.shape[0] - 1) / 2, (img.shape[1] - 1) / 2
    r0, r1 = max(0, int(cy - (by * (s + 1) + abs(a.dy)) / mm)), min(img.shape[0], int(cy + (by * (s + 1) + abs(a.dy)) / mm) + 2)
    c0, c1 = max(0, int(cx - (bx * (s + 1) + abs(a.dx)) / mm)), min(img.shape[1], int(cx + (bx * (s + 1) + abs(a.dx)) / mm) + 2)
    r, c = np.mgrid[r0:r1, c0:c1]
    X, Y = (c - cx) * mm + a.dx, (cy - r) * mm + a.dy        # duvardaki yer
    qx, qy = (X - a.dx) / s + a.dx, (Y - a.dy) / s + a.dy    # ayni noktanin %100'deki karsiligi
    q = np.maximum(np.abs(qx) / bx, np.abs(qy) / by)
    sec = (q < 1) & ((np.abs(X) > .95 * bx) | (np.abs(Y) > .95 * by))
    t = 1.04 / np.maximum(q[sec], .05)                       # %100'de kutu kenarinin hemen disindaki nokta
    sx, sy = (qx[sec] * t - a.dx) * s, (qy[sec] * t - a.dy) * s
    out = img.copy()
    out[r[sec], c[sec]] = np.minimum(out[r[sec], c[sec]],
                                     nd.map_coordinates(img, [cy - sy / mm, cx + sx / mm], order=1, cval=255))
    return out


# ------------------------------------------------------------ paneller
def connect_islands(s, anchor):
    """tabana bagli olmayan parcalari en yakin bagli noktaya koprule"""
    bridges = 0
    while True:
        s = fill_diagonals(s)
        lab, _ = nd.label(s)
        main = np.isin(lab, np.unique(lab[anchor & s]))
        loose = s & ~main
        if not loose.any():
            return s, bridges
        lab2, n = nd.label(loose)
        sizes = nd.sum(loose, lab2, range(1, n + 1))
        tiny = np.isin(lab2, 1 + np.where(sizes * CELL * CELL < 6)[0])
        s[tiny] = False
        if not (loose & ~tiny).any():
            continue
        dist, ind = nd.distance_transform_edt(~main, return_indices=True)
        line = Image.new('1', (s.shape[1], s.shape[0]))
        dr = ImageDraw.Draw(line)
        for k in np.where(sizes * CELL * CELL >= 6)[0]:
            pts = np.argwhere(lab2 == k + 1)
            p = pts[np.argmin(dist[pts[:, 0], pts[:, 1]])]
            q = ind[:, p[0], p[1]]
            dr.line([(int(p[1]), int(p[0])), (int(q[1]), int(q[0]))], fill=1, width=round(1.2 / CELL))
            bridges += 1
        s |= np.array(line, bool)


def geom(a, axis):
    inner = a.IX if axis == 0 else a.IY
    span = 2 * (a.IY + TH) if axis == 0 else 2 * a.IX
    return inner, span


def tabs(span):
    return [(c - TAB / 2, c + TAB / 2) for c in (-span * 0.28, span * 0.28)]


def panel_mask(ciz, a, axis, sign):
    img, mm, _ = ciz
    inner, span = geom(a, axis)
    nu = round(span / CELL)
    ue = np.linspace(-span / 2, span / 2, nu + 1)
    nz = int((a.h - 1.5 - a.z0) / CELL)
    ze = a.z0 + CELL * np.arange(nz + 1)
    U, Z = np.meshgrid((ue[:-1] + ue[1:]) / 2, (ze[:-1] + ze[1:]) / 2)
    k = a.h / (a.h - Z)
    p, q = sign * inner * k, U * k                       # isinin duvara dustugu nokta
    X, Y = (p, q) if axis == 0 else (q, p)
    val = nd.map_coordinates(img, [(img.shape[0] - 1) / 2 - (Y - a.dy) / mm,
                                   (img.shape[1] - 1) / 2 + (X - a.dx) / mm], order=1, cval=255)
    rim = Z < a.z0 + RIM
    solid, bridges = connect_islands((val < a.esik) | rim, rim)
    used = np.nonzero(solid.any(1))[0].max() + 1
    return solid[:used], ue, ze[:used + 1], inner, bridges


def all_masks(ciz, a):
    return {n: panel_mask(ciz, a, ax, s) for n, ax, s in PANELS}


def mirrored(axis, sign):
    """(u, z, kalinlik) -> dunya donusumu yansima mi?"""
    return (axis == 0) != (sign > 0)


def panel_mesh(a, mask, axis, sign):
    """(baski STL'i, montaj STL'i). Delik duvarlari LED'e bakacak sekilde egimli."""
    solid, ue, ze, inner, _ = mask
    span = ue[-1] - ue[0]
    nd_tab = round(PL / CELL)                        # gecme dilleri: plakanin icine PL kadar iner
    us = ue[0] + CELL * (np.arange(solid.shape[1] + 2) - .5)
    zs = a.z0 - PL + CELL * (np.arange(nd_tab + solid.shape[0] + 2) - .5)
    f = alan(np.vstack([np.zeros((nd_tab, solid.shape[1]), bool), kalin(solid)]))
    dil = np.max([np.clip(.5 + ((hi - lo) / 2 - np.abs(us - (lo + hi) / 2)) / CELL, 0, 1)
                  for lo, hi in tabs(span)], axis=0)  # dil kenarlari yumusatilmaz: olcu tam kalir
    f[1:nd_tab + 1] = dil
    f[0] = f[-1] = 0
    f[:, 0] = f[:, -1] = 0
    s = (inner + TH) / inner

    def dis_yuz(u, z):
        wu = np.clip((span / 2 - np.abs(u)) / 2, 0, 1)
        wz = np.clip((z - a.z0 - 1) / 2, 0, 1)
        return np.stack([u + (u * s - u) * wu * wz, z + (a.h + (z - a.h) * s - z) * wz, 0 * u + TH], -1)
    V, F = yumusak_kati(f, us, zs, lambda u, z: np.stack([u, z, 0 * u], -1), dis_yuz)
    u, z, d = V.T
    mir = mirrored(axis, sign)
    printed = np.stack([-u if mir else u, z - (a.z0 - PL), d], 1)[F[:, ::-1] if mir else F]
    n = sign * (inner + d)
    world = np.stack([n, u, z] if axis == 0 else [u, n, z], 1)[F[:, ::-1] if mir else F]
    return printed, world


# ------------------------------------------------------------ plaka ve sabit parcalar
def slots(a):
    out, g = [], a.bosluk
    for _, axis, sign in PANELS:
        inner, span = geom(a, axis)
        n = sorted((sign * (inner - g / 2), sign * (inner + TH + g / 2)))
        for lo, hi in tabs(span):
            u = (lo - g / 2, hi + g / 2)
            out.append((*n, *u) if axis == 0 else (*u, *n))
    return out


def logo(size):
    son, size = size, (size[0] * 2, size[1] * 2)          # 2x cizip kucult: kenarlar duzgun
    g = Image.new('L', size, 255); dr = ImageDraw.Draw(g); S = size[0] / 100
    P = lambda pts: [(size[0] / 2 + x * S, size[1] / 2 + y * S) for x, y in pts]
    dr.ellipse(P([(-7, -20), (7, 2)]), fill=0); dr.ellipse(P([(-10, -2), (10, 34)]), fill=0)
    dr.ellipse(P([(-9.5, -10), (9.5, 10)]), fill=0)          # gogus: LED ayaginin cevresi bos kalmasin
    for m in (-1, 1):
        for leg in ([(5, -10), (20, -22), (26, -52)], [(6, -6), (32, -12), (40, -34)],
                    [(6, 0), (32, 8), (38, 36)], [(5, 4), (20, 20), (24, 54)]):
            dr.line(P([(m * x, y) for x, y in leg]), fill=0, width=int(4 * S), joint='curve')
    return g.resize(son, Image.LANCZOS)


def ic_resim(src, a):
    pw, ph = 2 * a.IX - 4, 2 * a.IY - 4
    size = (round(pw / CELL), round(ph / CELL))
    if src is None:
        return logo(size), pw, ph
    return ImageOps.pad(load_gray(src), size, color=255), pw, ph      # kirpmadan sigdir


def resim_plakasi(src, a):
    """(levha, kabartma). Koyu yerler 0.8 mm kabarik; 2.0 mm'de SIYAH filamente gec."""
    holes = [sq(px, py, 2.8) for px, py in a.screws()] + a.delikler() + slots(a)
    hx, hy = a.Wd / 2, a.Hd / 2
    base = slab((-hx + 4.3, hx - 4.3), (-hy + 4.3, hy - 4.3), (0, PL), holes)
    base += govde(hx, hy, [(0, 0), (PL, 0)], 4.5, KOSE, 2)
    g, pw, ph = ic_resim(src, a)
    dark = (np.array(g) < 128)[::-1].copy()
    ny, nx = dark.shape
    xs, ys = np.linspace(-pw / 2, pw / 2, nx + 1), np.linspace(-ph / 2, ph / 2, ny + 1)
    GX, GY = np.meshgrid((xs[:-1] + xs[1:]) / 2, (ys[:-1] + ys[1:]) / 2)
    orta = sq(0, 0, 10 + a.bosluk) if a.ayak == 'orta' else None
    if orta:                                              # LED ayaginin oturdugu daire duz olmali:
        d_ = np.hypot(GX, GY) <= BORU_R + .5              # figur buradan geciyorsa devam etsin (tam dolu), yoksa bos
        dark[d_] = dark[d_].mean() > .5
    for x0, x1, y0, y1 in holes:
        p = 0 if (x0, x1, y0, y1) == orta else 1.5        # orta delik flansin altinda: cevresinde pay birakma
        dark &= ~((GX > x0 - p) & (GX < x1 + p) & (GY > y0 - p) & (GY < y1 + p))
    if not orta:
        _, rs = a.arm()
        x0, x1, y0, y1 = a.yerel(rs - 7, rs + 4, -3, 3)
        dark &= ~((GX > x0) & (GX < x1) & (GY > y0) & (GY < y1))
    f = alan(dark)
    V, F = yumusak_kati(f, xs[0] + (xs[1] - xs[0]) * (np.arange(nx + 2) - .5), ys[0] + (ys[1] - ys[0]) * (np.arange(ny + 2) - .5),
                        lambda x, y: np.stack([x, y, 0 * x + PL], -1), lambda x, y: np.stack([x, y, 0 * x + PL + .8], -1))
    cerceve = np.asarray(govde(hx, hy, [(PL, 0), (PL + .6, 0), (PL + 1.2, .8)], 3.4, KOSE, 2.5))   # siyah on cerceve
    return np.asarray(base), np.concatenate([cerceve, V[F]]) if len(F) else cerceve


def yerlesim_kutu(a):
    """kutunun yan deliklerinin yerleri"""
    return {'anahtar_y': -30.0, 'anahtar_z': 8.0, 'usb_x': -22.3,
            'usb_y': -a.Hd / 2 + 4.2, 'askı_y': a.H / 2 - 17}


def kutu(a):
    """yuvarlak koseli, arkasi pahli, ustte golge fugali govde. Sag yanda anahtar, altta Type-C girisi,
    arkada tek aski deligi."""
    hx, hy = a.Wd / 2, a.Hd / 2
    Y = yerlesim_kutu(a)
    sy, sz, k = Y['anahtar_y'], Y['anahtar_z'], Y['askı_y']
    ux, uy = Y['usb_x'], Y['usb_y']
    yk = USB_EN / 2 + .15                                               # kart yuvasinin yari eni
    profil = [(0, PAH), (PAH, 0), (BZ - 1.4, 0), (BZ - 1.39, .8), (BZ, .8)]
    delik = [('sag', sy - 6.6, sy + 6.6, sz - 4.4, sz + 4.4),          # KCD11 anahtar
             ('alt', ux - 6.25, ux + 6.25, 1.8, 8.8)]                  # USB Type-C fisi
    cep = [('sag', sy - 8.5, sy + 8.5, 1.6), ('alt', ux - 10.7, ux + 10.7, 4.2)]
    t = govde(hx, hy, profil, DUVAR, KOSE, 2, delik, cep)
    t += slab((-hx + 5.8, hx - 5.8), (-hy + 5.8, hy - 5.8), (0, 2), [sq(0, k, 8), (-2, 2, k + 3, k + 11)])  # arka
    t += box(hx - 5.9, hx - 3.1, sy - 8.5, sy + 8.5, 0, 1.4)           # cep tabanlari
    t += box(ux - 10.7, ux + 10.7, -hy + 4.0, -hy + 5.9, 0, 2)
    for m_ in (-1, 1):                                                  # Type-C kartinin yan raylari
        x0, x1 = sorted((ux + m_ * yk, ux + m_ * (yk + 1.4)))
        t += box(x0, x1, uy, uy + USB_BOY, 2, 5)
    t += box(ux - yk - 1.4, ux + yk + 1.4, uy + USB_BOY + .2, uy + USB_BOY + 2.2, 2, 5)   # arka dayama: fis takarken kart kaymasin
    for px, py in a.screws():                                           # plaka vida direkleri
        t += slab((px - 4, px + 4), (py - 4, py + 4), (2, BZ), [sq(px, py, 2.1)])
    return t


def led_kolu(a):
    """yerel eksen: s = merkezden disa, t = genislik, z = plaka yuzunden yukari. Plakaya sikica gecer."""
    _, rs = a.arm()
    zl = a.led + 3.6 + 2          # baslik LED yildizinin ustunde, kol basligin ustunde
    w = ARM_W / 2
    t = box(rs - 2.5, rs + 2.5, -w, w, -PL, 0)                            # gecme dili
    t += box(rs - 6, rs + 3.5, -w, w, 0, 3)                               # omuz
    t += box(rs - 2.5, rs + 2.5, -w, w, 3, zl + 3)                        # dikme
    t += box(-12, rs - 2.5, -w, w, zl, zl + 3)                            # kol
    return t


def yay(ri, ro, z0, z1, a0, a1):
    """a0..a1 (rad) arasinda halka parcasi"""
    ang = np.linspace(a0, a1, 49)
    c = np.stack([np.cos(ang), np.sin(ang)], -1)
    t = []
    for p, q in zip(c[:-1], c[1:]):
        alt = [(*(p * ri), z0), (*(p * ro), z0), (*(q * ro), z0), (*(q * ri), z0)]
        t += prizma(alt, [(x, y, z1) for x, y, _ in alt])
    return t


def led_basligi(a):
    """Orta ayak: z=0 LED isik yuzeyi, kubbeli kapak. Kenar kolu: z=0 LED kartinin arka yuzu, kanalli kapak."""
    if a.ayak == 'orta':                       # LED'in arkasina, yuvanin ustune sikica gecen kapak
        r = YUVA_RD + max(a.bosluk, .1)        # etek altta kol ve kablo icin acik
        t = yay(r, r + 1.0, .4, 3.2, -np.pi / 2 + .6, 3 * np.pi / 2 - .6)
        return t + torna([(3.2, r + 1.0), (4.8, r + 1.0), (5.6, r + .2)], [(3.2, r), (4.6, r), (4.6, .02), (5.6, .02)])
    c = ARM_W / 2 + a.bosluk / 2
    t = slab((-12, 12), (-12, 12), (0, 2), [sq(-8.5, 7, 2.5), sq(8.5, 7, 2.5)])
    for s in (-1, 1):
        t += box(-12, 12, *sorted((s * c, s * (c + 2))), 2, 5)
    return t


def prizma(alt, ust):
    """iki dortgen arasinda kapali govde (koseler saat yonu tersine, +z'den bakinca)"""
    p = [*alt, *ust]
    yuz = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return [t for i, j, k, l in yuz for t in ((p[i], p[j], p[k]), (p[i], p[k], p[l]))]


def orta_boru(a):
    """plakanin ortasina gecen ince ayak + tek ince kol + ciplak LED yuvasi (z=0 plaka yuzu). Tek parca.
    Kablolar (2 x 22 AWG) govdenin icinden cikar, kolun ic yuzunden yuvaya girer; biri LED'in arkasindan ust bacaga gecer.
    Olculeri tasarimdan bagimsiz, hep ayni."""
    zt, zc = LED_H - GAP, LED_H - .6
    t = slab((-5, 5), (-5, 5), (-PL, 0), [sq(0, 0, 3.6)])
    t += torna(list(AYAK_PROFIL), [(0, 1.8), (zt, 1.8)])
    def kesit(r0, r1, z):                        # TEK kol, asagi (-y) bakar: dar (iz az), derin (saglam)
        return [(-.8, -r1, z), (.8, -r1, z), (.8, -r0, z), (-.8, -r0, z)]
    t += prizma(kesit(1.85, 4.2, zt - 1.5), kesit(3.2, YUVA_RD + .5, zc + .1))
    # yuva: onde mercek delikli tam halka dudak, ustunde bacak/kablo icin alt-ust yarikli duvar
    t += ring(YUVA_RD, DELIK_R, zc, LED_H)
    for orta in (0, np.pi):                      # iki yan duvar; bosluklar altta ve ustte
        t += yay(YUVA_RI, YUVA_RD, LED_H, LED_H + 2.8, orta - np.pi / 2 + YARIK, orta + np.pi / 2 - YARIK)
    return t


def rotate(tris, ang, z):
    c, s = np.cos(ang), np.sin(ang)
    return np.asarray(tris, float) @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]]) + [0, 0, z]


def kupon(a):
    """sikilik denemesi: 3 farkli bosluklu yuva + dilli bir deneme parcasi"""
    holes = []
    for i, g in enumerate((0.05, 0.12, 0.22)):
        y = -8 + i * 8
        holes.append((-TAB / 2 - g / 2, TAB / 2 + g / 2, y - TH / 2 - g / 2, y + TH / 2 + g / 2))
    t = slab((-11, 11), (-13, 13), (0, PL), holes)
    t += box(16, 36, -10, 10, 0, TH) + box(36, 36 + PL, -TAB / 2, TAB / 2, 0, TH)
    return t


# ------------------------------------------------------------ onizleme ve rapor
def preview(ciz, a, masks, size=720, color=(255, 40, 20), ic=None):
    img, pmm, mod = ciz
    ext = 1200.0                                         # duvar penceresi HEP 120 cm: buyutme gozle gorulur
    ny, nx = size, int(size * 0.72)
    mm = ext / ny
    X, Y = np.meshgrid((np.arange(nx) + .5 - nx / 2) * mm, (ny / 2 - np.arange(ny) - .5) * mm)
    lit = np.zeros(X.shape, bool)
    tx, ty = a.IX / np.maximum(np.abs(X), 1e-6), a.IY / np.maximum(np.abs(Y), 1e-6)
    for name, axis, sign in PANELS:
        solid, ue, ze, inner, _ = masks[name]
        side = (tx < ty) if axis == 0 else (ty <= tx)
        main, other = (X, Y) if axis == 0 else (Y, X)
        sel = side & (np.sign(main) == sign) & (np.abs(main) > inner)
        t = inner / np.abs(main[sel])
        u, z = other[sel] * t, a.h * (1 - t)
        i = np.clip(((u - ue[0]) / (ue[1] - ue[0])).astype(int), 0, solid.shape[1] - 1)
        j = np.floor((z - a.z0) / CELL).astype(int)
        v = j >= solid.shape[0]                          # isin panelin ustunden gecer
        ok = (j >= 0) & ~v
        v[ok] = ~solid[j[ok], i[ok]]
        lit[sel] = v
    if a.ayak != 'orta':                                 # kenar kolunun izi
        ang, rs = a.arm()
        s = X * np.cos(ang) + Y * np.sin(ang)
        t = np.abs(-X * np.sin(ang) + Y * np.cos(ang))
        lit &= ~((s > rs) & (t < s * (ARM_W / 2) / rs))
    kb = a.h / a.led                                     # kutu govdesinin golgesi
    lit &= ~((np.abs(X) < a.Wd / 2 * kb) & (np.abs(Y) < a.Hd / 2 * kb))
    I = a.h ** 2 / (X ** 2 + Y ** 2 + a.h ** 2)
    I = np.where(lit, I, 0.025 * I)
    blur = DIE * 3 / mm * 0.35
    I = np.clip(nd.gaussian_filter(I, max(0.6, blur)), 0, 1) ** 0.5
    rgb = np.dstack([I * c for c in color]).astype(np.uint8)
    out = Image.fromarray(rgb)
    # onden bakinca gorunen kutu: arka plakadaki resim + LED basligi
    P = lambda x, y: (round(nx / 2 + x / mm), round(ny / 2 - y / mm))
    d = ImageDraw.Draw(out)
    d.rounded_rectangle([P(-a.Wd / 2, a.Hd / 2), P(a.Wd / 2, -a.Hd / 2)], radius=KOSE / mm, fill=(14, 6, 5))
    g, pw, ph = ic_resim(ic, a)
    x0, y0 = P(-pw / 2, ph / 2); x1, y1 = P(pw / 2, -ph / 2)
    if x1 > x0 and y1 > y0:
        g = np.array(g.resize((x1 - x0, y1 - y0), Image.LANCZOS), float)[..., None] / 255
        face = g * np.array([255, 120, 60]) + (1 - g) * np.array([70, 8, 6])
        out.paste(Image.fromarray(face.astype(np.uint8)), (x0, y0))
    d.ellipse([P(-YUVA_RD - 1.2, YUVA_RD + 1.2), P(YUVA_RD + 1.2, -YUVA_RD - 1.2)], fill=(10, 4, 4))
    y_ = size - 24                                       # olcek cubugu
    d.line([(20, y_), (20 + 200 / mm, y_)], fill=(255, 220, 210), width=2)
    d.text((20, y_ - 16), '20 cm', fill=(255, 220, 210))
    return out, mm


def rapor(ciz, a, masks):
    img, mm, mod = ciz
    r, c = np.nonzero(img < a.esik)
    warn = []
    if len(r) == 0:
        return {'stats': [], 'warnings': ['Cizimde golge (siyah) yok.']}
    X = (c - (img.shape[1] - 1) / 2) * mm + a.dx
    Y = ((img.shape[0] - 1) / 2 - r) * mm + a.dy
    k = a.h / a.led
    hidden = float(np.mean((np.abs(X) < a.Wd / 2 * k) & (np.abs(Y) < a.Hd / 2 * k)))
    bridges = sum(m[4] for m in masks.values())
    far = np.percentile(np.hypot(X, Y), 80)
    blur = DIE * max(far - a.IX, 0) / a.IX
    tall = {n: float(m[2][-1] - a.z0) for n, m in masks.items()}
    size = {n: (float(m[1][-1] - m[1][0]), tall[n] + PL) for n, m in masks.items()}
    fits = max(a.Hd, max(max(v) for v in size.values())) <= a.tabla
    w = max(1, round(2.0 / mm))
    dark = img < a.esik
    thin = 1 - nd.binary_opening(dark, np.ones((w, w))).sum() / dark.sum()
    if np.abs(X).max() > 432 or np.abs(Y).max() > 600:
        warn.append('Golge onizleme duvarindan (86 x 120 cm) tasiyor.')
    if hidden > 0.2:
        warn.append(f'Cizimin %{100 * hidden:.0f} kadari kutunun arkasinda kaliyor: buyut veya kaydir.')
    if thin > 0.12:
        warn.append('Cok ince cizgiler var (duvarda 2 mm alti); bulanik cikabilir.')
    if bridges:
        warn.append(f'{bridges} bosta parca otomatik kopruyle baglandi (golgede ince iz gorunur).')
    if not fits:
        warn.append(f'Parcalar {a.tabla:.0f} mm tablaya sigmiyor.')
    stats = [('Golge boyutu', f'{np.ptp(X) / 10:.0f} x {np.ptp(Y) / 10:.0f} cm'),
             ('Kutu', f'{a.Wd:.0f} x {a.Hd:.0f} x {a.h + 6:.0f} mm'),
             ('Panel yuksekligi', f'{min(tall.values()):.0f}-{max(tall.values()):.0f} mm'),
             ('Kutu arkasinda', f'%{100 * hidden:.0f}'),
             ('Kenar bulanikligi', f'~{blur:.0f} mm'),
             ('Kopru', str(bridges)),
             ('LED ayagi', 'ortada' if a.ayak == 'orta' else 'kol: ' + a.ayak),
             ('Tablaya sigar', 'evet' if fits else 'HAYIR')]
    return {'stats': stats, 'warnings': warn}


def panel_sheet(masks):
    """paneller baskidaki gibi (dis yuz yukari), 2x2, buyuk cozunurlukte (ekranda tirtiklanmasin)"""
    K = 2                                                    # hucre basina piksel
    yazi = ImageFont.load_default(size=30)
    ims = []
    for name, axis, sign in PANELS:
        mir = mirrored(axis, sign)
        m = kalin(masks[name][0])[::-1, ::-1 if mir else 1]
        f = Image.fromarray(nd.gaussian_filter(np.pad(m, 2).astype(np.float32), 1.0))
        f = np.asarray(f.resize((f.width * K, f.height * K), Image.BICUBIC))
        g = np.clip((f - .5) * 5 + .5, 0, 1)                 # yumusak kenar
        im = Image.fromarray((245 - 215 * g).astype(np.uint8))
        c = Image.new('L', (max(im.width, 700) + 40, im.height + 110), 245)
        c.paste(im, ((c.width - im.width) // 2, 50))
        d = ImageDraw.Draw(c)
        end = (('ALT' if mir else 'UST') if axis == 0 else ('SOL' if mir else 'SAG'))
        d.text((20, 10), f'{name.upper()}  (tabla yuzu ICE)', fill=0, font=yazi)
        d.text((20, im.height + 62), f'sagdaki uc kutunun {end} tarafi', fill=0, font=yazi)
        ims.append(c)
    w = max(i.width for i in ims)
    hs = [max(i.height for i in ims[k:k + 2]) for k in (0, 2)]
    out = Image.new('L', (2 * w, sum(hs)), 245)
    for n, i in enumerate(ims):
        out.paste(i, (n % 2 * w, (n // 2) * hs[0] + hs[n // 2] - i.height))
    return out


def sablonlar(a):
    """{'golge_sablonu.png': Image, 'ic_resim_sablonu.png': Image}"""
    w, h = SABLON
    im = Image.new('RGB', SABLON, 'white'); d = ImageDraw.Draw(im)
    P = lambda x, y: (w / 2 + x / SABLON_MM, h / 2 - y / SABLON_MM)
    R = lambda hx, hy: [P(-hx, hy), P(hx, -hy)]
    k = a.h / a.led
    d.rectangle(R(a.Wd / 2 * k, a.Hd / 2 * k), fill=(222, 228, 245))
    d.rectangle(R(a.Wd / 2, a.Hd / 2), fill=(205, 212, 238))
    d.text(P(-a.Wd / 2 + 4, a.Hd / 2 - 4), 'KUTU', fill=(140, 150, 200))
    d.text((20, 20), f'SABLON {w}x{h} px = 60 x 80 cm duvar (olcek %100). Siyah = golge. Boyutu degistirme.', fill=(150, 150, 150))
    pw, ph = round((2 * a.IX - 4) * 10), round((2 * a.IY - 4) * 10)
    ic = Image.new('RGB', (pw, ph), 'white'); d = ImageDraw.Draw(ic)
    d.ellipse([pw / 2 - 120, ph / 2 - 120, pw / 2 + 120, ph / 2 + 120], outline=(215, 215, 235), width=6)
    d.text((20, 20), f'IC RESIM {pw}x{ph} px. Siyah = kabartma. Daire: LED onu.', fill=(150, 150, 150))
    return {'golge_sablonu.png': im, 'ic_resim_sablonu.png': ic}


KILAVUZ = """<!doctype html><meta charset="utf-8"><title>Montaj kilavuzu</title>
<style>body{{font:15px/1.5 system-ui;max-width:760px;margin:30px auto;padding:0 16px}}
td,th{{border:1px solid #ccc;padding:4px 10px;text-align:left}}table{{border-collapse:collapse}}img{{max-width:100%}}pre{{background:#f4f4f4;padding:10px;overflow:auto}}</style>
<h1>Shadowbox montaj kilavuzu</h1>
<p>Kutu {W:.0f} x {H:.0f} mm. LED isik yuzeyi plakadan {led:.0f} mm.</p>
<h2>Baski</h2><table><tr><th>Dosya</th><th>Renk / malzeme</th><th>Not</th></tr>
<tr><td>degisen/sag, sol, ust, alt</td><td>mat siyah</td><td>yatik, %100 dolgu, 0.16 mm</td></tr>
<tr><td>degisen/resim_plakasi</td><td>beyaz + 2.0 mm'de SIYAH (kirmizi LED altinda kirmizi gorunmez)</td><td>yuzu yukari</td></tr>
<tr><td>sabit/kutu</td><td>siyah</td><td>arkasi tablada</td></tr>
<tr><td>sabit/{ayak_dosya}</td><td>siyah PETG</td><td>{ayak_not}</td></tr>
<tr><td>sabit/led_basligi</td><td>siyah PETG</td><td>duz yuzu tablada</td></tr>
<tr><td>sabit/gecme_kuponu</td><td>siyah</td><td><b>once bunu bas</b></td></tr></table>
<h2>Sira</h2><ol>
<li>Gecme kuponunu bas; dilin sikica oturdugu yuva hangisiyse bosluk degerini ona ayarla (0.05 / 0.12 / 0.22).</li>
<li>Type-C kartini kutunun altindaki raylarin arasina, soketi alttaki delige bakacak sekilde oturt; arka dayamaya yaslanip
bir damla sicak silikonla sabitle. Anahtari sag yandaki deligine yerlestir.</li>
<li>Kartin VCC ve GND uclarini kullanarak devreyi lehimle (asagida). D+ ve D- bos kalir. Direnci makaronla kapla, plastige degdirme.</li>
{led_adim}
<li>Resim plakasini kutuya koy; 4 adet M2.5x12 ile vidala.</li>
<li>Panelleri plakadaki yuvalara bastirarak gecir (yerlesim asagida).</li>
<li>Telefon adaptorunu (5 V) Type-C kabloyla alttaki girise tak.</li>
<li>Duvara tek vida tak (bas capi 7.5 mm altinda), kutunun arkasindaki deligi gecirip asagi birak.</li></ol>
<h2>Panel yerlesimi</h2><img src="yerlesim.png">
<h2>Devre ve malzeme</h2><pre>{devre}</pre>
"""

DEVRE = """ Type-C karti VCC (5V) -> ANAHTAR -> 18 ohm 2W direnc -> LED (+)
 Type-C karti GND      -----------------------------> LED (-)

 * Karta 5V'tan baska bir sey gelmez; 5V'luk herhangi bir telefon adaptoru olur (500 mA yeter).
 * Direnc SART: LED'i 5V'a direncsiz baglarsan yanar. 18 ohm ile akim yaklasik 0.16 A.
   (LED ileri gerilimi ~2.2 V VARSAYIMI: R = (5 - Vf) / 0.15. Olcup dogrula.)
 * Direnc yaklasik 0.45 W isinir: 2W sec, havada kalsin.
 * Kartin CC1/CC2 pinlerinde 5.1k direnc olmali; yoksa iki ucu Type-C olan kabloyla calismaz.

 1 x Type-C disi soket karti, yaklasik 15 x 15 mm, CC 5.1k direncli
 1 x KCD11 mini anahtar (13 x 8.5 mm)
 1 x 1W kirmizi CIPLAK LED (kartsiz)     1 x 18 ohm 2W direnc
 4 x M2.5x12 vida, 1 x duvar vidasi
 2 x ince kablo (22 AWG veya daha ince), Type-C kablo + telefon adaptoru
"""


def build(golge, resim, a, out, log=lambda m: None):
    ciz = hazirla(golge, a)
    masks = all_masks(ciz, a)
    for d in ('sabit', 'degisen', 'montaj'):
        os.makedirs(f'{out}/{d}', exist_ok=True)

    def save(path, tris):
        with open(f'{out}/{path}.stl', 'wb') as f:
            f.write(stl_bytes(tris))

    for name, axis, sign in PANELS:
        printed, world = panel_mesh(a, masks[name], axis, sign)
        save(f'degisen/{name}', printed); save(f'montaj/{name}', world)
        log(f'{name} paneli hazir')
    base, relief = resim_plakasi(resim, a)
    save('degisen/resim_plakasi', np.concatenate([base, relief]))
    save('montaj/resim_zemin', base + [0, 0, BZ]); save('montaj/resim_kabartma', relief + [0, 0, BZ])

    if hasattr(resim, 'seek'):
        resim.seek(0)
    bas = np.asarray(led_basligi(a))
    if a.ayak == 'orta':
        boru = np.asarray(orta_boru(a))
        save('sabit/led_borusu', (boru * [1, 1, -1])[:, ::-1] + [0, 0, LED_H + 2.8]); save('montaj/led_borusu', boru + [0, 0, a.z0])
        save('sabit/led_basligi', (bas * [1, 1, -1])[:, ::-1] + [0, 0, 5.6])
    else:
        ang, _ = a.arm()
        kol = led_kolu(a)
        k = np.asarray(kol, float)                       # baski icin yan yatirilir
        save('sabit/led_kolu', np.stack([k[..., 0], k[..., 2], ARM_W / 2 - k[..., 1]], -1))
        save('montaj/led_kolu', rotate(kol, ang, a.z0))
        save('sabit/led_basligi', bas)
    save('montaj/led_basligi', bas + [0, 0, a.h + (0 if a.ayak == 'orta' else 3.6)])
    govde_ = kutu(a)
    save('sabit/kutu', govde_); save('montaj/kutu', govde_)
    save('sabit/gecme_kuponu', kupon(a))

    preview(ciz, a, masks, 1200, ic=resim)[0].save(f'{out}/onizleme.png')
    panel_sheet(masks).save(f'{out}/yerlesim.png')
    devre = DEVRE
    if a.ayak != 'orta':                        # kenar kolunun basligi kartli LED icin
        devre = devre.replace('1 x 1W kirmizi CIPLAK LED (kartsiz)', '1 x 1W kirmizi LED, yildiz kartli (20 mm)')
    with open(f'{out}/devre.txt', 'w', encoding='utf-8') as f:
        f.write(devre)
    if a.ayak == 'orta':
        dosya, notu = 'led_borusu', 'LED yuvasi tablada (dosya hazir cevrilmis), kenarlik (brim) ac'
        adim = ('<li>LED bacaklarini arkaya dogru buk (gerekirse kisalt). Iki 22 AWG kabloyu siyah ayagin icinden gecirip '
                'uclarini bacaklara lehimle (bacaklar alt ve ust yariga gelir; ust bacagin kablosu LED in arkasindan gecer) (+ ve - isaretine dikkat). LED i yuvaya arkadan oturt '
                '(mercek one, plakaya bakar), kablolari kolun ic yuzune bir damla yapistiriciyla tuttur, kapagi bastir. '
                'Ayagin alt dilini plakanin ortasindaki delige bastir.</li>')
    else:
        dosya, notu = 'led_kolu', 'yan yatirarak'
        adim = ('<li>LED kartini basligin duz yuzune isil bantla yapistir, basligi kolun ucuna gecir, '
                f'kolun alt dilini plakadaki yuvaya bastir ({a.ayak} kenar).</li>')
    with open(f'{out}/kilavuz.html', 'w', encoding='utf-8') as f:
        f.write(KILAVUZ.format(ayak_dosya=dosya, ayak_not=notu, led_adim=adim, W=a.Wd, H=a.Hd, led=a.led,
                               devre=devre.replace('>', '&gt;')))
    json.dump({'W': a.W, 'H': a.H, 'h': a.h, 'z0': a.z0, 'BZ': BZ, 'IX': a.IX, 'IY': a.IY,
               'screws': a.screws(), 'arm': a.arm(), 'ayak': a.ayak, 'Wd': a.Wd, 'Hd': a.Hd,
               'bosluk_boyu': GAP, **yerlesim_kutu(a)},
              open(f'{out}/montaj/olculer.json', 'w', encoding='utf-8'))
    return rapor(ciz, a, masks)
