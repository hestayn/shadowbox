# Shadowbox Studio

> **Test edilmedi.** Hiçbir parça fiziksel olarak basılmadı, devre kurulmadı, Windows paketi Windows'ta çalıştırılmadı.
> Ölçüler (Type-C kartı, anahtar, LED) satıcı sayfalarındaki yaklaşık değerlere ve varsayımlara dayanıyor; ilk baskıda doğrula.

Kendi çiziminden duvara gölge yansıtan, tek LED'li, telefon adaptörüyle (Type-C, 5 V) çalışan bir kutu üretir (3D baskı).

## Çalıştırma
Masaüstündeki ya da uygulama menüsündeki **Shadowbox Studio** simgesine çift tıkla. Kapatmak için sağ üstteki "Kapat".

**Windows:** `python3 windows/paketle.py` ile `shadowbox-windows.zip` üretilir; Windows'ta zip'i açıp `Shadowbox/Baslat.bat`
dosyasına çift tıkla. Küçük pakette bilgisayarda Python kurulu olmalı. (Henüz Windows'ta denenmedi.)

Terminalden:
    ./baslat.sh
Tarayıcıda açılır (`web/index.html` dosyasını doğrudan açmak yetmez, hesapları program yapar). Program yalnızca bu bilgisayarda çalışır, internete bir şey göndermez.
Gerekenler: Python 3, numpy, scipy, Pillow.

1. Gölge çizimini bırak (siyah = gölge), ya da "Spider-Man örneği" / yazıdan üret.
2. İstersen iç resmi ekle (boşsa örümcek logosu).
3. "Gölge büyüklüğü" ve kaydırma ile yerleştir; önizlemede sürükleyebilirsin. Önizleme duvarı hep 86 × 120 cm (sol altta 20 cm çubuğu); büyütünce kutuya değen çizgiler kutuya kadar uzatılır. Uyarılara bak.
4. "STL paketi oluştur" → 3D montajı incele (ayar değiştikçe kendini yeniler) → "ZIP indir".

Komut satırından:

    python3 app.py --golge cizim.png --resim ic.png --cikti klasor

## Çizim kuralları
- Beyaz zemin, siyah şekil. Yüksek çözünürlük (uzun kenar 2000 px ve üstü) daha temiz sonuç verir.
- Herhangi bir en-boy oranı olur; şekil otomatik kırpılıp ölçeklenir.
- Birebir yerleşim istiyorsan "Boş şablon indir" ile gelen 2400×3200 şablona çiz (1 px = 0,25 mm duvar).
- Çok ince çizgiler bulanıklaşır; birkaç mm'den kalın tut (kenar bulanıklığı değeri programda yazar).
- Boşta kalan parçalar ince köprüyle bağlanır; köprü gölgede ince bir iz olarak görünür.

## Baskı
ZIP içindeki `kilavuz.html` sırayı, `devre.txt` kablolamayı ve malzeme listesini anlatır.
- `sabit/` tüm tasarımlarda aynı parçalar (kutu boyu değişmedikçe), `degisen/` her çizimde yeniden basılır.
- **Önce `gecme_kuponu.stl` bas.** Panel hangi yuvaya sıkıca giriyorsa "Geçme boşluğu" değerini ona göre ayarla.
- `resim_plakasi`: 2,0 mm yükseklikte siyah filamente geç.

## Dosyalar
- `motor.py` geometri ve STL üretimi
- `app.py`, `web/index.html` arayüz
- `ornek/` örnek çizim, `sablon/` boş şablonlar
- `video.py`, `videoyap.py`, `video/render.sh` tanıtım videosu (`shadowbox_tanitim.mp4`)
- `eski/` önceki denemeler

## Elektrik
5 V telefon adaptörü → Type-C soket kartı (yaklaşık 15×15 mm, CC pinlerinde 5,1 kΩ dirençli) → anahtar → 18 Ω 2 W → 1 W kırmızı LED.
Pil yoktur. Direnç olmadan bağlanırsa LED yanar.

## LED ayağı
- **Ortada ince ayak (varsayılan):** tek parça basılır: Ø6 ayak (iki 22 AWG kablo içinden geçer) + tek ince alt kol +
  çıplak 1W LED yuvası, arkasında küçük kapak. Satın alınan boru ya da LED kartı yok.
- LED plakadan hep 50 mm uzaktadır; ayak her tasarımda aynıdır.
- LED: kartsız 1W kırmızı (gövde Ø8, mercek Ø5,75, bacak ucundan uca 14,2, yükseklik 5,5 mm; bacaklar arkaya bükülür).
  Kırmızı modellerde alttaki metal taban + ucuna bağlıdır, metale değdirme.
- Kol duvarda yalnızca aşağıya doğru soluk bir iz bırakır. Parçayı yuva tablada, yavaş ve kenarlıkla bas.
- **Kenar kolu:** tamamen basılır, gölgede tek ince bir çizgi bırakır; çıplak LED yerine yıldız kartlı 1W LED ister.

## Bilinen sınırlar
- Henüz fiziksel baskı denenmedi. Geçme boşluğu, anahtar ve Type-C kart yuvası ilk baskıda doğrulanmalı.
- LED soğutucusuz: 18 Ω ile yaklaşık 0,16 A. İlk denemede 20 dakika yakıp yuvanın yumuşayıp yumuşamadığını yokla
  (ayak ve kapağı PETG basmak daha güvenli).
- Direnç değeri kırmızı LED için yaklaşık 2,2 V ileri gerilim varsayımıyla seçildi; aldığın LED'i ölçüp doğrula.
