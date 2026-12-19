"""
Batman Belediyesi Yalın Kurumsal Web Portalı — Veritabanı Katmanı (SQLite)
Sorumlu: Elif İşcan (Sistem Çözümleme, Veritabanı Mimarisi & Yedekleme) & Muhammed Sefa Şimşek (PBKDF2 Güvenlik Hashleme)

Bu modül, harici ağır bir ORM (SQLAlchemy vb.) kullanmadan doğrudan Python'un
dahili `sqlite3` kütüphanesiyle güvenli, parametreli ve okunabilir SQL sorguları
üzerinden veritabanı bağlantısını, güvenli şema migrasyonlarını ve ilk kurulum
(seed) verilerini yönetir.
"""

import os
import sqlite3
from datetime import datetime
from werkzeug.security import generate_password_hash

# Veritabanı dosyasının proje kök dizininde oluşturulmasını sağlayan mutlak yol
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("BELEDIYE_DB_PATH") or os.path.join(BASE_DIR, "belediye.db")


def get_connection() -> sqlite3.Connection:
    """
    SQLite veritabanına yeni bir bağlantı açar.
    - `sqlite3.Row`: Sütunlara indeks yerine isimle (`row["title"]`) erişim sağlar.
    - `PRAGMA foreign_keys = ON`: İlişkisel bütünlük kurallarını aktif eder.
    """
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    """
    Veritabanı tablolarını ve indekslerini oluşturur.
    Eğer veritabanı ilk kez oluşturuluyorsa, Batman Belediyesi'ne ait
    örnek yönetici/personel hesaplarını, duyuruları, vatandaş taleplerini
    ve başlangıç güvenlik denetim kayıtlarını (audit_logs) otomatik ekler.
    """
    conn = get_connection()
    cursor = conn.cursor()

    # 1. Kullanıcılar Tablosu (RBAC için admin ve personel rolleri)
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            full_name TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'personel')),
            department TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )

    # 2. Duyurular, İhaleler, Etkinlikler ve Acil Bildirimler Tablosu
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS announcements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL CHECK(category IN ('Duyuru', 'İhale', 'Etkinlik', 'Acil')),
            summary TEXT NOT NULL,
            content TEXT NOT NULL,
            published_by TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )

    # 3. Vatandaş Talep / Şikayet Başvuruları Tablosu
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tracking_code TEXT NOT NULL UNIQUE,
            citizen_name TEXT NOT NULL,
            citizen_phone TEXT NOT NULL,
            neighborhood TEXT NOT NULL,
            category TEXT NOT NULL CHECK(category IN ('Altyapı', 'Temizlik', 'Ulaşım', 'Park/Bahçe', 'Diğer')),
            subject TEXT NOT NULL,
            description TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Alındı' CHECK(status IN ('Alındı', 'İnceleniyor', 'Çözüldü')),
            response_note TEXT NOT NULL DEFAULT '',
            updated_by TEXT NOT NULL DEFAULT '',
            photo_filename TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """
    )

    # Güvenli şema migrasyonu: Mevcut belediye.db'de photo_filename sütunu yoksa veri kaybı olmadan ekle (FR-12)
    existing_request_cols = {
        row[1] for row in cursor.execute("PRAGMA table_info(requests);").fetchall()
    }
    if "photo_filename" not in existing_request_cols:
        cursor.execute("ALTER TABLE requests ADD COLUMN photo_filename TEXT NOT NULL DEFAULT '';")

    # 4. Güvenlik Denetim Kayıtları (Audit Logs) Tablosu
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_username TEXT NOT NULL,
            actor_role TEXT NOT NULL,
            action_type TEXT NOT NULL,
            target_ref TEXT NOT NULL,
            ip_address TEXT NOT NULL,
            details TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )

    # Sorgu performansını artırmak için sık kullanılan sütunlara indeks tanımlanır
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_announcements_category ON announcements(category);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_requests_tracking ON requests(tracking_code);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_requests_status ON requests(status);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_requests_neighborhood ON requests(neighborhood);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_requests_category ON requests(category);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at DESC);")

    # İlk kurulum kontrolü: Kullanıcı tablosu boşsa demo verilerini yükle
    user_count = cursor.execute("SELECT COUNT(*) FROM users;").fetchone()[0]
    if user_count == 0:
        _seed_demo_data(cursor)

    conn.commit()
    conn.close()


def _seed_demo_data(cursor: sqlite3.Cursor) -> None:
    """
    Sunum ve ilk yarı testi için gerçekçi Batman Belediyesi demo verilerini ekler.
    Şifreler kesinlikle düz metin olarak değil, PBKDF2-SHA256 algoritması ve
    rastgele tuz (salt) ile hashlenerek saklanır.
    """
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    # Demo hesaplar (Sunum ve test için kullanıcı adları README.md içinde belgelenmiştir)
    admin_hash = generate_password_hash("Batman2026!Admin", method="pbkdf2:sha256", salt_length=16)
    personel_hash = generate_password_hash("Batman2026!Pers", method="pbkdf2:sha256", salt_length=16)

    users_data = [
        (
            "admin",
            admin_hash,
            "Ali Eren Kocaman",
            "admin",
            "Bilgi İşlem Dairesi Başkanlığı",
            now_str,
        ),
        (
            "personel",
            personel_hash,
            "Elif İşcan",
            "personel",
            "Beyaz Masa ve Halkla İlişkiler Müdürlüğü",
            now_str,
        ),
    ]
    cursor.executemany(
        """
        INSERT INTO users (username, password_hash, full_name, role, department, created_at)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        users_data,
    )

    # Gerçekçi Batman Belediyesi duyuru, ihale, etkinlik ve acil bildirim kayıtları
    announcements_data = [
        (
            "Gültepe Mahallesi İçme Suyu Şebeke Hattı Yenileme İhalesi",
            "İhale",
            "Gültepe Mahallesi 4500 metre içme suyu hattı yenileme yapım işi açık ihale ilanıdır.",
            "4734 sayılı Kamu İhale Kanunu'nun 19. maddesine göre açık ihale usulü ile ihale edilecektir. İhale dokümanı Batman Belediyesi Destek Hizmetleri Müdürlüğü'nden incelenebilir. Son teklif verme tarihi: 15 Aralık 2026 saat 10:30.",
            "Ali Eren Kocaman",
            "2026-11-26 09:30",
        ),
        (
            "Çamlıtepe ve Tilmerç Mahalleleri Planlı Su Kesintisi Bildirimi",
            "Acil",
            "Ana isale hattı vana değişimi nedeniyle 30 Kasım günü 08:00-14:00 arası su kesintisi uygulanacaktır.",
            "BASKİ Genel Müdürlüğü ekiplerince yürütülecek ana hat bakım çalışması kapsamında Çamlıtepe ve Tilmerç mahallelerinin üst kotlarında basınç düşüklüğü ve planlı su kesintisi yaşanacaktır. Vatandaşlarımızın tedbirli olması rica olunur.",
            "Elif İşcan",
            "2026-11-28 16:15",
        ),
        (
            "Batman Belediyesi Yalın E-Portal ve Beyaz Masa Sistemi Devreye Alındı",
            "Duyuru",
            "Vatandaşlarımız artık kayıt olmadan mahalle bazlı talep oluşturup takip koduyla sonuç sorgulayabilmektedir.",
            "Dijital dönüşüm ve şeffaf belediyecilik vizyonu doğrultusunda geliştirilen yeni Beyaz Masa Talep Portalı ile Altyapı, Temizlik, Ulaşım ve Park/Bahçe başvuruları doğrudan ilgili müdürlüklere yönlendirilmektedir.",
            "Ali Eren Kocaman",
            "2026-11-25 11:00",
        ),
        (
            "Hasankeyf ve Batman Kültür Sanat Günleri Başlıyor",
            "Etkinlik",
            "Ahmet Güneştekin Kültür ve Sanat Merkezi'nde 3 gün sürecek sergi ve söyleşi programı düzenleniyor.",
            "Tüm halkımızın davetli olduğu Batman Kültür ve Sanat Günleri kapsamında yerel zanaat sergileri, fotoğraf sunumları ve çocuk tiyatrosu etkinlikleri ücretsiz olarak gerçekleştirilecektir.",
            "Elif İşcan",
            "2026-11-24 14:20",
        ),
        (
            "Belde ve Bayındır Mahalleleri Kış Dönemi Sıcak Asfalt Yama İhalesi",
            "İhale",
            "2026-2027 kış dönemi yol bakım ve asfalt yama malzeme alım ihalesi ilanıdır.",
            "Fen İşleri Müdürlüğü koordinesinde şehir içi arterlerde kullanılmak üzere 6.500 ton sıcak asfalt temini ve serim işi ihale edilecektir. Şartname Belediye Ek Hizmet Binası'nda görülebilir.",
            "Ali Eren Kocaman",
            "2026-11-22 10:00",
        ),
        (
            "Belediye Otobüs Hatlarında Kış Tarifesi Düzenlemesi",
            "Duyuru",
            "1 Aralık itibarıyla üniversite ve hastane güzergahlarında sabah ek seferleri başlatılacaktır.",
            "Batman Üniversitesi Batı Raman Kampüsü ile Eğitim ve Araştırma Hastanesi hatlarında artan yolcu yoğunluğu nedeniyle 07:15 ve 07:45 saatlerine ek körüklü otobüs seferleri eklenmiştir.",
            "Elif İşcan",
            "2026-11-21 15:40",
        ),
    ]
    cursor.executemany(
        """
        INSERT INTO announcements (title, category, summary, content, published_by, created_at)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        announcements_data,
    )

    # Sabit takip kodlarına sahip gerçekçi vatandaş talepleri
    requests_data = [
        (
            "BTM-2026-4821",
            "Mehmet Yılmaz",
            "0532 555 12 34",
            "Gültepe Mahallesi",
            "Altyapı",
            "Yağmur suyu mazgalı tıkanıklığı",
            "Demokrasi Bulvarı üzerindeki okul geçidi yanında bulunan yağmur suyu mazgalı yaprak ve çamur nedeniyle tıkanmış durumdadır.",
            "İnceleniyor",
            "BASKİ ve Fen İşleri kanal temizleme ekibine iş emri (İE-2026-891) açılmıştır. Saha kontrolü yarın sabah yapılacaktır.",
            "Elif İşcan",
            "2026-11-25 10:12",
            "2026-11-27 14:05",
        ),
        (
            "BTM-2026-3190",
            "Ayşe Demir",
            "0544 555 48 90",
            "Belde Mahallesi",
            "Park/Bahçe",
            "Çocuk oyun grubu aydınlatma arızası",
            "Belde Parkı içerisindeki yürüyüş yolu ve çocuk oyun alanı çevresindeki iki aydınlatma direği akşam saatlerinde yanmamaktadır.",
            "Çözüldü",
            "Park ve Bahçeler Müdürlüğü elektrik bakım ekibi arızalı LED projektörleri yenilemiştir. Alan aydınlatması normale dönmüştür.",
            "Ali Eren Kocaman",
            "2026-11-20 17:45",
            "2026-11-23 11:30",
        ),
        (
            "BTM-2026-5504",
            "Hasan Kaya",
            "0505 555 77 19",
            "Kültür Mahallesi",
            "Temizlik",
            "Geri dönüşüm konteyneri talebi",
            "2604. Sokak girişindeki mevcut atık noktasının yanına plastik ve kağıt ayrıştırma için ek geri dönüşüm konteyneri konulmasını talep ediyoruz.",
            "Alındı",
            "Başvurunuz Temizlik İşleri Müdürlüğü planlama birimine iletilmiştir.",
            "",
            "2026-11-28 09:20",
            "2026-11-28 09:20",
        ),
        (
            "BTM-2026-7128",
            "Zeynep Arslan",
            "0533 555 61 02",
            "Pınarbaşı Mahallesi",
            "Ulaşım",
            "Durak tabelası ve gölgelik yenileme",
            "Turgut Özal Bulvarı yan yolundaki otobüs durağının cam paneli kırılmış olup durak hat çizelgesi okunamamaktadır.",
            "İnceleniyor",
            "Ulaşım Hizmetleri Müdürlüğü saha keşfi tamamladı; yeni durak paneli montaj listesine alındı.",
            "Elif İşcan",
            "2026-11-26 13:10",
            "2026-11-28 10:00",
        ),
        (
            "BTM-2026-8412",
            "Ömer Faruk Çelik",
            "0551 555 39 85",
            "Bahçelievler Mahallesi",
            "Diğer",
            "Sokak hayvanları beslenme noktası talebi",
            "1618. Sokak park kenarına kış ayları için düzenli mama ve su kabı istasyonu kurulmasını rica ederiz.",
            "Çözüldü",
            "Veteriner İşleri Müdürlüğümüz tarafından belirtilen noktaya korumalı beslenme odağı yerleştirilmiştir.",
            "Ali Eren Kocaman",
            "2026-11-18 11:50",
            "2026-11-22 16:15",
        ),
    ]
    cursor.executemany(
        """
        INSERT INTO requests (
            tracking_code, citizen_name, citizen_phone, neighborhood, category,
            subject, description, status, response_note, updated_by, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        requests_data,
    )

    # Başlangıç güvenlik denetim kayıtları (Audit Logs)
    audit_data = [
        (
            "system",
            "admin",
            "SYSTEM_INIT",
            "belediye.db",
            "127.0.0.1",
            "Veritabanı şeması oluşturuldu ve başlangıç demo kayıtları yüklendi.",
            "2026-11-25 09:00",
        ),
        (
            "admin",
            "admin",
            "ANNOUNCEMENT_CREATE",
            "İhale #1",
            "127.0.0.1",
            "Gültepe Mahallesi İçme Suyu Şebeke Hattı Yenileme İhalesi yayınlandı.",
            "2026-11-26 09:30",
        ),
        (
            "personel",
            "personel",
            "REQUEST_STATUS_UPDATE",
            "BTM-2026-4821",
            "127.0.0.1",
            "Talep durumu 'Alındı' -> 'İnceleniyor' olarak güncellendi.",
            "2026-11-27 14:05",
        ),
    ]
    cursor.executemany(
        """
        INSERT INTO audit_logs (
            actor_username, actor_role, action_type, target_ref, ip_address, details, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?);
        """,
        audit_data,
    )


if __name__ == "__main__":
    init_db()
    print(f"Veritabanı başarıyla hazırlandı: {DB_PATH}")
