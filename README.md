# T.C. Batman Belediyesi — Yalın Kurumsal Web Portalı ve Vatandaş Talep Sistemi (Final & Production Sürümü)

> **AKADEMİK DÖNEM PROJESİ DEMOSU:** Bu uygulama resmi Batman Belediyesi platformu **DEĞİLDİR**. Batman Üniversitesi Mühendislik-Mimarlık Fakültesi Bilgisayar Mühendisliği Bölümü **Yazılım Mühendisliği Dersi** kapsamında geliştirilmiş eğitim amaçlı prototiptir.

- **Ders Sorumlusu:** Dr. Hafzullah İŞ
- **Laboratuvar Asistanı:** Araş. Gör. Mine Onat
- **Teslim Dönemi:** Aralık 2026 (Final Teslim & Canlı Yayın Sürümü)
- **Canlı Demo Alanı:** `https://belediye.alierenkocaman.tr` | **Yerel Adres:** `http://127.0.0.1:5000`

## Ekip Bilgileri ve Final Sorumluluk Dağılımı

1. **Ali Eren Kocaman** — Takım Lideri, Backend Geliştirme, Güvenlik Mimarisi ve Canlı Dağıtım (Deployment)
2. **Elif İşcan** — Sistem Çözümleme (SRS), Süreç Yönetimi, Raporlama ve Final Sunumu
3. **Berat Şahinalp** — Arayüz Tasarımı (Saf HTML5/CSS3/JS), İstatistik Görselleştirme ve UX
4. **Muhammed Sefa Şimşek** — Veritabanı (SQLite), Algoritmalar, Otomatik Test Paketi ve Yedekleme Betiği

## Teknoloji Yığını (Sıfır CDN, Sıfır Ağır ORM)

- **Backend & WSGI:** Python 3 + Flask + `wsgi.py` (Linux'ta Gunicorn + Nginx)
- **Veritabanı:** Python dahili `sqlite3` (parametreli sorgular, veri kayıpsız `ALTER TABLE` şema migrasyonu, otomatik demo verileri)
- **Frontend:** Saf HTML5 (Jinja2), Saf CSS3 (`static/style.css` + `@media print`), Saf Inline SVG grafikler ve minimal Vanilla JS (`static/app.js`)
- **Güvenlik & Etik:**
  - Tüm sayfalarda en üstte sabit amber **Akademik Uyarı Bandı**, `<meta name="robots" content="noindex, nofollow">` ve `/robots.txt` (`Disallow: /`)
  - PBKDF2-SHA256 + 16 bayt salt parola hashleme, `HttpOnly` + `SameSite=Lax` + canlıda `SESSION_COOKIE_SECURE=1`
  - Sabit zamanlı (`hmac.compare_digest`) CSRF token doğrulaması
  - Sabit pencereli IP brute-force rate-limiting (5 hata / 5 dk → HTTP `429`) + Nginx arkasında `BEHIND_PROXY=1` (`ProxyFix`)
  - **FR-12 Güvenli Saha Fotoğrafı Yükleme:** Maks. 2 MB (`MAX_CONTENT_LENGTH`), `.jpg/.jpeg/.png/.webp` beyaz listesi, JPEG/PNG/WEBP **magic-byte** doğrulaması ve `secrets.token_hex(12)` yeniden adlandırma
  - **CSV Injection Korumalı Dışa Aktarım:** UTF-8 BOM (`\ufeff`), formül ön eki (`= + - @ \t \r`) sterilizasyonu (`'`) ve `CSV_EXPORT` audit kaydı
  - **RBAC & Audit Logs:** `admin` / `personel` rol ayrımı (`personel` Audit Logs erişiminde HTTP `403`)

## Yerel Kurulum ve Çalıştırma (Sıfır Konfigürasyon)

```bash
cd batman-belediyesi-ym-projesi
pip install -r requirements.txt
python app.py
```

Tarayıcıda **`http://127.0.0.1:5000`** adresine gidiniz. Uygulama ilk açılışta `belediye.db` dosyasını oluşturur (mevcut ilk yarı veritabanı varsa veri kaybı olmadan `photo_filename` sütununu otomatik ekler).

## Otomatik Test Paketi ve Veritabanı Yedekleme

```bash
# 21 maddelik Birim, Entegrasyon ve OWASP Sızma Testi Paketi (izole geçici DB kullanır)
python -m unittest discover -s tests -v

# Çevrimiçi SQLite yedekleme (backups/belediye_YYYYMMDD_HHMMSS.db — son 7 yedeği korur)
python scripts/backup_db.py
```

## Linux Canlı Yayın (Production: Gunicorn + Systemd + Nginx)

`deploy/` klasöründe `belediye.alierenkocaman.tr` için hazır kurulum şablonları yer alır:

1. Projeyi `/opt/batman-belediyesi-ym-projesi` dizinine yerleştirin, sanal ortam oluşturup bağımlılıkları kurun (`requirements.txt` Linux ortamında `gunicorn>=21.2.0` paketini otomatik kurar).
2. `deploy/belediye-portal.service` dosyasında `FLASK_SECRET_KEY` değerini güçlü rastgele hex anahtarla güncelleyip `/etc/systemd/system/` içine kopyalayın ve servisi başlatın:
   ```bash
   sudo cp deploy/belediye-portal.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now belediye-portal.service
   ```
3. `deploy/nginx-belediye.conf` dosyasını Nginx'e bağlayıp HTTPS sertifikası alın:
   ```bash
   sudo cp deploy/nginx-belediye.conf /etc/nginx/sites-available/belediye.alierenkocaman.tr
   sudo ln -s /etc/nginx/sites-available/belediye.alierenkocaman.tr /etc/nginx/sites-enabled/
   sudo nginx -t && sudo systemctl reload nginx
   sudo certbot --nginx -d belediye.alierenkocaman.tr
   ```
4. Günlük otomatik yedekleme için cron ekleyin:
   ```cron
   59 23 * * * /opt/batman-belediyesi-ym-projesi/venv/bin/python /opt/batman-belediyesi-ym-projesi/scripts/backup_db.py
   ```

## Demo Hesapları ve Örnek Takip Kodları

| Rol | Kullanıcı Adı | Parola | Yetki Kapsamı |
| :--- | :--- | :--- | :--- |
| **Sistem Yöneticisi** | `admin` | `Batman2026!Admin` | Talep güncelleme, SVG istatistikler, CSV dışa aktarım, duyuru yayınlama ve **Audit Logs** |
| **Belediye Personeli** | `personel` | `Batman2026!Pers` | Talep güncelleme, SVG istatistikler, CSV dışa aktarım, duyuru yayınlama (Audit Logs → `403`) |

**Hazır Takip Kodları:** `BTM-2026-4821` (`İnceleniyor`), `BTM-2026-3190` (`Çözüldü`), `BTM-2026-5504` (`Alındı`), `BTM-2026-7128` (`İnceleniyor`), `BTM-2026-8412` (`Çözüldü`).

## Teslim Paketleri

- **`FINAL_TESLIM_PAKETI/` (Final Teslim Belgeleri — A4 Yazdırılabilir, CDN'siz):**
  - `00_FINAL_TESLIM_KONTROL_LISTESI.txt`: Yazdırma, imza, test ve canlı demo kontrol listesi
  - `01_Final_Arastirma_Uygulama_Raporu.html`: 6 adımı TAMAMLANDI nihai akademik rapor ve 21/21 test sonuçları
  - `02_Is_Akisi_Raporu_2_Final.html`: İkinci yarı iş akışı raporu (30 Kasım – 19 Aralık 2026) ve 4 imza kutusu
  - `03_Teknik_Gozden_Gecirme_Tutanagi_3_Final.html`: Toplantı #3 (Kod İnceleme, Sızma Testi & Canlı Yayın Kararı)
  - `04_Final_Sunum_Slaytlari.html`: F11 tam ekran klavye kontrollü ve yatay A4 PDF uyumlu 12 slaytlık final sunumu
  - `05_Final_Juri_Savunma_Karti.html`: 15 soruluk güncel final jüri savunma kartı
- **`CIKTI_ALINACAKLAR/`**: İlk yarı teslim arşivi (bozulmadan korunmuştur).
