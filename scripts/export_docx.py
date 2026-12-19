"""
Batman Belediyesi Yalın Kurumsal Web Portalı — Word (.docx) Rapor Üretici
Sorumlu: Ali Eren Kocaman (Takım Lideri, Proje Planlama & Süreç Yönetimi) & Elif İşcan (SRS & Veritabanı)

Bu script, `CIKTI_ALINACAKLAR/` klasörüne:
1) `01_Arastirma_Uygulama_Raporu_Ilk_Yari.docx`
2) `02_Is_Akisi_Raporu_1.docx`
dosyalarını düzenlenebilir Word formatında üretir.
"""

import os
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(BASE_DIR, "CIKTI_ALINACAKLAR")

NAVY = RGBColor(15, 42, 68)
BLUE = RGBColor(29, 78, 137)


def _add_heading(doc: Document, text: str, level: int = 1) -> None:
    heading = doc.add_heading(text, level=level)
    for run in heading.runs:
        run.font.color.rgb = NAVY if level == 1 else BLUE
        run.font.name = "Calibri"


def _add_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    hdr_cells = table.rows[0].cells
    for idx, title in enumerate(headers):
        hdr_cells[idx].text = title
        for paragraph in hdr_cells[idx].paragraphs:
            for run in paragraph.runs:
                run.bold = True
                run.font.size = Pt(9.5)
    for row_data in rows:
        row_cells = table.add_row().cells
        for idx, val in enumerate(row_data):
            row_cells[idx].text = val
            for paragraph in row_cells[idx].paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(9.5)
    doc.add_paragraph("")


def build_main_report_docx() -> str:
    doc = Document()
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10.5)

    # Kapak Bilgileri
    p1 = doc.add_paragraph()
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r1 = p1.add_run("T.C. BATMAN ÜNİVERSİTESİ\nMÜHENDİSLİK-MİMARLIK FAKÜLTESİ\nBİLGİSAYAR MÜHENDİSLİĞİ BÖLÜMÜ\n")
    r1.bold = True
    r1.font.size = Pt(14)
    r1.font.color.rgb = NAVY

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r2 = p2.add_run("\nBATMAN BELEDİYESİ YALIN KURUMSAL WEB PORTALI VE VATANDAŞ TALEP SİSTEMİ\n")
    r2.bold = True
    r2.font.size = Pt(16)
    r2.font.color.rgb = BLUE

    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r3 = p3.add_run("Yazılım Mühendisliği Dersi Lab-Dönem Projesi — İlk Yarı Araştırma ve Uygulama Raporu\n")
    r3.font.size = Pt(11)

    _add_table(
        doc,
        ["Ekip Üyesi", "Rol ve Sorumluluk"],
        [
            ["Ali Eren Kocaman", "Takım Lideri, Proje Planlama, Süreç/Bütçe/Risk Yönetimi, Sözleşme ve Canlı Yayın (PaaS/Render) Koordinatörü"],
            ["Elif İşcan", "Sistem Çözümleme (SRS), Veritabanı Mimarisi (database.py), Temel Uygulama Rotaları ve Yedekleme Sorumlusu"],
            ["Berat Şahinalp", "Arayüz Geliştirme (Saf HTML5/CSS3/JS), İstatistik Görselleştirme (Inline SVG) ve Dışa Aktarım/UX Sorumlusu"],
            ["Muhammed Sefa Şimşek", "Güvenlik Mimarisi (OWASP), Algoritmalar ve Otomatik Doğrulama/Sızma Testi Sorumlusu"],
        ],
    )

    p4 = doc.add_paragraph()
    p4.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p4.add_run("Ders Sorumlusu: Dr. Hafzullah İŞ  |  Lab Asistanı: Araş. Gör. Mine Onat\nTarih: 30 Kasım 2026 (2026–2027 Güz Dönemi)")
    doc.add_page_break()

    # Bölüm 1
    _add_heading(doc, "1. BÖLÜM — PLANLAMA (TAMAMLANDI)", level=1)
    doc.add_paragraph(
        "Bu projenin amacı; karmaşık ve ağır içerik yönetim sistemleri yerine Batman Belediyesi için yalın, "
        "hızlı, harici CDN/internet bağımlılığı olmayan ve güvenliği çekirdekte barındıran bir kurumsal web portalı geliştirmektir."
    )
    _add_heading(doc, "1.1. Yaşam Döngüsü Modeli ve Ekip Yönetimi", level=2)
    doc.add_paragraph(
        "Projede Artımlı/Yinelemeli + Çevik (Incremental & Agile) Hibrit Model seçilmiştir. Gereksinimler (SRS) ve "
        "veritabanı tasarımı baştan netleştirilmiş, geliştirme süreci 2 haftalık artımlı sprintlere bölünmüştür. "
        "Ekip içi iletişim haftada 2 kısa senkronizasyon toplantısı ve yazılı tutanaklarla yürütülür; 48 saati aşan "
        "gecikmelerde en yakın modül sorumlusu çapraz destek verir."
    )
    _add_heading(doc, "1.2. Mali Kaynaklar, İnsan Kaynakları ve Bütçe Tablosu", level=2)
    _add_table(
        doc,
        ["Maliyet Kalemi", "Hesaplama Detayı", "Toplam (TL)"],
        [
            ["İnsan Kaynağı (560 Adam-Saat ≈ 3,5 Adam-Ay)", "4 Mühendis × 14 Hafta × 10 Saat × 220 TL/saat", "123.200 TL"],
            ["Yazılım ve Veritabanı Lisansları", "Python 3.11, Flask, SQLite3 (Açık Kaynak)", "0 TL"],
            ["Donanım Amortismanı ve Enerji", "4 Geliştirme Bilgisayarı (3,5 ay payı)", "7.200 TL"],
            ["Test ve Dokümantasyon Giderleri", "Localhost test ortamı ve baskı giderleri", "1.600 TL"],
            ["TOPLAM PROJE MALİYETİ", "İç geliştirme değeri dahil dönem bütçesi", "132.000 TL"],
        ],
    )
    _add_heading(doc, "1.3. Risk Analizi", level=2)
    _add_table(
        doc,
        ["Kod", "Risk", "Azaltma Stratejisi"],
        [
            ["R-01", "SQL Injection / XSS açığı", "Parametreli SQL (?) ve Jinja2 otomatik kaçış zorunluluğu"],
            ["R-02", "Takip kodu çakışması", "UNIQUE kısıtı ve DB varlık kontrol döngüsü"],
            ["R-03", "Laboratuvarda internet olmaması", "Harici CDN yok; saf CSS ve inline SVG kullanımı"],
            ["R-04", "Brute-force giriş saldırısı", "Sabit pencereli IP rate-limiting (5 deneme / 5 dk kilit)"],
        ],
    )

    # Bölüm 2
    _add_heading(doc, "2. BÖLÜM — SİSTEM ÇÖZÜMLEME / SRS (TAMAMLANDI)", level=1)
    doc.add_paragraph(
        "Sistemde üç kullanıcı rolü tanımlanmıştır: Vatandaş (üyeliksiz duyuru inceleme, talep oluşturma ve takip kodu sorgulama), "
        "Belediye Personeli (talep güncelleme, yanıt ekleme, duyuru yayınlama) ve Sistem Yöneticisi (tüm personel yetkileri + "
        "Güvenlik Denetim Kayıtları [Audit Logs] izleme)."
    )
    _add_table(
        doc,
        ["Kod", "Fonksiyonel Gereksinim", "Durum"],
        [
            ["FR-01", "Ana sayfada özet istatistikler ve son duyuruların listelenmesi", "Tamamlandı"],
            ["FR-02/03", "Duyurularda kategori filtresi ve anahtar kelime araması", "Tamamlandı"],
            ["FR-04/05", "Girişsiz vatandaş talep oluşturma ve benzersiz BTM-2026-XXXX kodu üretimi", "Tamamlandı"],
            ["FR-06", "Takip kodu ile başvuru durumu ve belediye yanıtı sorgulama", "Tamamlandı"],
            ["FR-07..10", "Personel/Admin girişi, talep güncelleme ve duyuru yayınlama", "Tamamlandı"],
            ["FR-11", "Sadece admin rolünün görebileceği Güvenlik Denetim Kayıtları (Audit Logs)", "Tamamlandı"],
            ["FR-12", "Saha fotoğrafı ekleme ve CSV/PDF dışa aktarım", "2. Yarı Planlı"],
        ],
    )

    # Bölüm 3
    _add_heading(doc, "3. BÖLÜM — TASARIM, ALGORİTMALAR VE GÜVENLİK (TAMAMLANDI)", level=1)
    doc.add_paragraph(
        "Mimari 3 katmanlıdır: Sunum Katmanı (Saf HTML5/CSS3/Jinja2), Uygulama ve Güvenlik Katmanı (app.py) ve "
        "Veri Katmanı (database.py & belediye.db). Veritabanında users, announcements, requests ve audit_logs tabloları yer alır."
    )
    _add_table(
        doc,
        ["Algoritma / Güvenlik Önlemi", "Açıklama ve Uygulama Yeri"],
        [
            ["Takip Kodu Üretimi", "app.py:generate_unique_tracking_code() — secrets.randbelow + UNIQUE DB kontrolü (O(1))"],
            ["Parametreli Arama", "app.py:announcements() — Beyaz liste kategori + ? parametreli LIKE sorgusu"],
            ["Fixed-Window Rate-Limit", "app.py:record_failed_login() — 300 sn içinde 5 hatalı denemede HTTP 429 ve 5 dk IP kilidi"],
            ["CSRF & Oturum Güvenliği", "HMAC tabanlı CSRF token, HttpOnly + SameSite=Lax çerez, CSP & X-Frame-Options: DENY"],
            ["Parola Hashleme", "database.py — PBKDF2-SHA256 + 16 bayt salt (werkzeug.security)"],
        ],
    )

    # Bölüm 4, 5, 6
    _add_heading(doc, "4. BÖLÜM — GERÇEKLEŞTİRİM (İLK YARI TAMAMLANDI)", level=1)
    doc.add_paragraph(
        "Çalışan ilk yarı prototipi pip install -r requirements.txt ve python app.py ile http://127.0.0.1:5000 üzerinde çalışır. "
        "Demo hesaplar: admin (Batman2026!Admin) ve personel (Batman2026!Pers). Örnek takip kodları: BTM-2026-4821, BTM-2026-3190."
    )
    _add_heading(doc, "5. VE 6. BÖLÜM — DOĞRULAMA PLANI VE KURULUM/BAKIM POLİTİKASI (2. YARI)", level=1)
    doc.add_paragraph(
        "İkinci yarıda unittest birim testleri, Flask test_client entegrasyon testleri, SQLi/XSS/CSRF/Brute-Force sızma testleri ve "
        "Kullanıcı Kabul Testi (UAT) uygulanacaktır. Bakım politikası kapsamında günlük saat 23:59'da sqlite3.Connection.backup() ile "
        "belediye.db yedeklemesi ve audit_logs üzerinden güvenlik izlemesi tanımlanmıştır."
    )

    out_path = os.path.join(OUT_DIR, "01_Arastirma_Uygulama_Raporu_Ilk_Yari.docx")
    doc.save(out_path)
    return out_path


def build_workflow_report_docx() -> str:
    doc = Document()
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10.5)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("T.C. BATMAN ÜNİVERSİTESİ — BİLGİSAYAR MÜHENDİSLİĞİ BÖLÜMÜ\n1. DÖNEM İŞ AKIŞI RAPORU (SON 2 HAFTA: 16–29 KASIM)\n")
    r.bold = True
    r.font.size = Pt(13)
    r.font.color.rgb = NAVY

    _add_table(
        doc,
        ["Alan", "Bilgi"],
        [
            ["Proje Adı", "Batman Belediyesi Yalın Kurumsal Web Portalı ve Vatandaş Talep Sistemi"],
            ["Dönem / Tarih", "16 Kasım 2026 – 29 Kasım 2026 (Rapor Tarihi: 29 Kasım 2026)"],
            ["Öğretim Üyesi / Lab", "Dr. Hafzullah İŞ / Araş. Gör. Mine Onat"],
        ],
    )

    _add_heading(doc, "1. Kişi Bazlı Tamamlanan Görevler", level=1)
    _add_table(
        doc,
        ["Ekip Üyesi", "Sorumluluk", "Tamamlanan İşler", "İlerleme"],
        [
            ["Ali Eren Kocaman", "Takım Lideri, Planlama, Bütçe/Risk & Yayın", "Proje planı, Hibrit yaşam döngüsü, 132.000 TL bütçe, risk analizi, Gantt, toplantı koordinasyonu ve dokümantasyon", "%100"],
            ["Elif İşcan", "SRS, Veritabanı & Temel Rotalar", "SRS (FR-01..12, NFR-01..08), Use-Case/İş Akışı, database.py 4 tablo/seed verisi ve Flask temel rotaları", "%100"],
            ["Berat Şahinalp", "Arayüz (HTML/CSS/JS), SVG & UX", "Saf CSS3 kurumsal tasarım, 7 Jinja2 HTML şablonu (auto-escaping) ve minimal app.js", "%100"],
            ["Muhammed Sefa Şimşek", "Güvenlik (OWASP), Algoritma & Test", "PBKDF2-SHA256, HMAC CSRF, Fixed-Window Rate-Limit, RBAC, audit_logs, takip kodu algoritması ve güvenlik testleri", "%100"],
        ],
    )

    _add_heading(doc, "2. Zorluklar, Çözümler ve Gelecek 2 Hafta Planı", level=1)
    doc.add_paragraph(
        "İnternetsiz laboratuvar ortamında stil/diyagram sorunu yaşamamak için tüm CSS yerel tutuldu ve diyagramlar inline SVG ile "
        "hazırlandı. Harici Redis yerine bellek içi sabit pencereli IP rate-limiting geliştirildi. Gelecek 2 haftada fotoğraf yükleme, "
        "CSV/PDF dışa aktarım, mahalle istatistik grafiği ve otomatik unittest paketi eklenecektir."
    )

    _add_heading(doc, "3. Ekip Üyesi İmzaları", level=1)
    _add_table(
        doc,
        ["Ali Eren Kocaman", "Elif İşcan", "Berat Şahinalp", "Muhammed Sefa Şimşek"],
        [["İmza: ________", "İmza: ________", "İmza: ________", "İmza: ________"]],
    )

    out_path = os.path.join(OUT_DIR, "02_Is_Akisi_Raporu_1.docx")
    doc.save(out_path)
    return out_path


if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    path1 = build_main_report_docx()
    path2 = build_workflow_report_docx()
    print(f"Oluşturuldu: {path1}")
    print(f"Oluşturuldu: {path2}")
