# tapo-wifi-migrate

TP-Link Tapo kameraları reset tuşuna basmadan ve yeniden kurmadan, yerel API
üzerinden başka bir Wi-Fi ağına taşır.

[English](README.md)

Yöntem C310 (firmware 1.9.2) ve C320WS (firmware 1.6.6) üzerinde kullanıldı.
Diğer model ve sürümler farklı davranabilir. Resmî değildir, TP-Link ile ilgisi
yoktur. Yalnızca kendi kameralarınızda kullanın.

## Başlamadan önce

- Python 3.11 veya üstü.
- Bilgisayar **kameralarla aynı ağda** olmalı.
- Eski ve yeni ağ aynı anda açık, yeni ağ kapsama alanında olmalı.
- Tapo uygulamasında **Third-Party Compatibility** açık olmalı.
- Tapo hesabının e-postası ve şifresi gerekli.
- Kameralara fiziksel erişiminiz olsun. Yeni Wi-Fi şifresi yanlışsa kamera
  çevrimdışı kalabilir ve elle reset gerekebilir.

## Kurulum

```bash
git clone https://github.com/myagizmaktav/tapo-wifi-migrate.git
cd tapo-wifi-migrate
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Kullanım

1. Ayar dosyasını oluşturup düzenleyin. Git `.env` dosyasını yok sayar.

   ```bash
   cp .env.example .env
   chmod 600 .env
   ```

2. Ayarları kabuğa yükleyin:

   ```bash
   set -a; source .env; set +a
   ```

3. Kamera IP'lerini bulun, `TAPO_HOSTS` içine yazın ve `.env`'i yeniden yükleyin:

   ```bash
   .venv/bin/python list_devices.py
   ```

4. Kameraların yeni ağı gördüğünü kontrol edin. Hiçbir şeyi değiştirmez:

   ```bash
   .venv/bin/python migrate.py --scan-only
   ```

5. Önce **tek** kamerayı taşıyın:

   ```bash
   .venv/bin/python migrate.py 192.0.2.10
   ```

6. Bilgisayarı yeni ağa bağlayıp `list_devices.py`'yi tekrar çalıştırın. Kamera
   yeni IP ile görünmeli. Eski adresten ayrılması, yeni ağa bağlandığını tek
   başına kanıtlamaz.

7. Eski ağa dönüp kalanları taşıyın:

   ```bash
   .venv/bin/python migrate.py
   ```

`.env` yoksa hesap ve Wi-Fi bilgileri sorulur. `--yes` onayı atlar.

## Sorun giderme

| Sorun | Çözüm |
|---|---|
| Giriş reddedildi | Hesap bilgilerini ve Third-Party Compatibility ayarını kontrol edin. Üst üste denemeyin; kamera girişi bir süre kilitleyebilir. |
| `401` / oturum düştü | Script yeniden bağlanıp dener. Sürerse bekleyip tekrar çalıştırın. |
| Hedef ağ görünmüyor | Ağ adını, mesafeyi ve 2.4 GHz bandının açık olduğunu kontrol edin. |
| Taşınan kamera listede yok | Bir dakika bekleyin, modemin istemci listesine bakın, istemci/AP izolasyonunu kapatın. |
| IP sonradan değişiyor | Modemde DHCP rezervasyonu yapın. |

## Gizlilik

`.env` dosyasını commit etmeyin. Script çıktısında kamera adları ve yerel IP'ler
bulunur; paylaşmadan önce silin.
