"""
Batman Belediyesi Yalın Kurumsal Web Portalı — Kapsamlı Otomatik Test ve Sızma Testi Paketi
Sorumlu: Muhammed Sefa Şimşek (Güvenlik Mimarisi [OWASP], Algoritmalar ve Otomatik Doğrulama/Sızma Testi Sorumlusu)

Çalıştırma komutu:
    python -m unittest discover -s tests -v

Tüm testler gerçek `belediye.db` ve `static/uploads/` klasörüne dokunmadan,
izole geçici (temporary) SQLite veritabanı ve geçici yükleme dizini üzerinde çalışır.
"""

import io
import os
import re
import sqlite3
import sys
import tempfile
import unittest

from werkzeug.security import check_password_hash, generate_password_hash

# Proje kök dizinini Python import yoluna ekle
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import app as portal_app  # noqa: E402
import database  # noqa: E402


# Testlerde kullanılacak geçerli minimum görsel bayt dizileri (Magic Bytes)
VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc```\x00\x00\x00\x04\x00\x01\xf6\x178U"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)
VALID_JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
VALID_WEBP_BYTES = b"RIFF\x1a\x00\x00\x00WEBPVP8 \x0e\x00\x00\x00\x30\x01\x00\x9d\x01\x2a\x01\x00\x01\x00"


class BasePortalTestCase(unittest.TestCase):
    """Her test için izole geçici SQLite veritabanı ve geçici upload dizini hazırlar."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.orig_db_path = database.DB_PATH
        self.orig_upload_folder = portal_app.app.config["UPLOAD_FOLDER"]
        self.orig_testing = portal_app.app.config.get("TESTING", False)
        self.orig_cookie_secure = portal_app.app.config.get("SESSION_COOKIE_SECURE", False)

        database.DB_PATH = os.path.join(self.temp_dir.name, "test_belediye.db")
        portal_app.app.config["UPLOAD_FOLDER"] = os.path.join(self.temp_dir.name, "uploads")
        portal_app.app.config["TESTING"] = True
        portal_app.app.config["SESSION_COOKIE_SECURE"] = False
        os.makedirs(portal_app.app.config["UPLOAD_FOLDER"], exist_ok=True)

        portal_app.LOGIN_ATTEMPTS.clear()
        database.init_db()
        self.client = portal_app.app.test_client()

    def tearDown(self):
        portal_app.LOGIN_ATTEMPTS.clear()
        database.DB_PATH = self.orig_db_path
        portal_app.app.config["UPLOAD_FOLDER"] = self.orig_upload_folder
        portal_app.app.config["TESTING"] = self.orig_testing
        portal_app.app.config["SESSION_COOKIE_SECURE"] = self.orig_cookie_secure
        self.temp_dir.cleanup()

    def _extract_csrf(self, html_text: str) -> str:
        match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html_text)
        self.assertIsNotNone(match, "HTML yanıtında CSRF token bulunamadı.")
        return match.group(1)

    def _login_as(self, username: str, password: str):
        get_resp = self.client.get("/giris")
        csrf_token = self._extract_csrf(get_resp.get_data(as_text=True))
        return self.client.post(
            "/giris",
            data={"csrf_token": csrf_token, "username": username, "password": password},
            follow_redirects=False,
        )


class UnitTests(BasePortalTestCase):
    """1. Birim Testleri (Unit Tests): Çekirdek algoritmalar ve güvenlik yardımcıları."""

    def test_01_unique_tracking_code_generation(self):
        conn = database.get_connection()
        try:
            generated = set()
            for _ in range(30):
                code = portal_app.generate_unique_tracking_code(conn)
                self.assertRegex(code, r"^BTM-\d{4}-\d{4,6}$")
                generated.add(code)
            self.assertGreaterEqual(len(generated), 25)
        finally:
            conn.close()

    def test_02_pbkdf2_sha256_password_hash_verification(self):
        raw_pw = "Batman2026!Guvenli"
        hashed = generate_password_hash(raw_pw, method="pbkdf2:sha256", salt_length=16)
        self.assertTrue(hashed.startswith("pbkdf2:sha256:"))
        self.assertNotIn(raw_pw, hashed)
        self.assertTrue(check_password_hash(hashed, raw_pw))
        self.assertFalse(check_password_hash(hashed, "YanlisParola123"))

    def test_03_fixed_window_rate_limiter_locks_after_5_attempts(self):
        ip = "198.51.100.42"
        for expected_remaining in (4, 3, 2, 1):
            blocked, remaining = portal_app.record_failed_login(ip)
            self.assertFalse(blocked)
            self.assertEqual(remaining, expected_remaining)

        blocked, remaining = portal_app.record_failed_login(ip)
        self.assertTrue(blocked)
        self.assertEqual(remaining, 0)

        is_blocked, wait_sec = portal_app.is_ip_blocked(ip)
        self.assertTrue(is_blocked)
        self.assertGreater(wait_sec, 0)

        portal_app.reset_login_attempts(ip)
        is_blocked_after, _ = portal_app.is_ip_blocked(ip)
        self.assertFalse(is_blocked_after)

    def test_04_csv_injection_sanitization(self):
        self.assertEqual(portal_app.sanitize_csv_cell("=CMD|' /C calc'!A0"), "'=CMD|' /C calc'!A0")
        self.assertEqual(portal_app.sanitize_csv_cell("+1+1"), "'+1+1")
        self.assertEqual(portal_app.sanitize_csv_cell("-2+3"), "'-2+3")
        self.assertEqual(portal_app.sanitize_csv_cell("@SUM(A1:A5)"), "'@SUM(A1:A5)")
        self.assertEqual(portal_app.sanitize_csv_cell("\t=1+1"), "'\t=1+1")
        self.assertEqual(portal_app.sanitize_csv_cell("\r=1+1"), "'\r=1+1")
        self.assertEqual(portal_app.sanitize_csv_cell("Gültepe Mahallesi"), "Gültepe Mahallesi")
        self.assertEqual(portal_app.sanitize_csv_cell(None), "")

    def test_05_magic_bytes_image_detection(self):
        self.assertEqual(portal_app.detect_magic_image_type(VALID_JPEG_BYTES), "jpeg")
        self.assertEqual(portal_app.detect_magic_image_type(VALID_PNG_BYTES), "png")
        self.assertEqual(portal_app.detect_magic_image_type(VALID_WEBP_BYTES), "webp")
        self.assertIsNone(portal_app.detect_magic_image_type(b"<?php system($_GET['cmd']); ?>"))
        self.assertIsNone(portal_app.detect_magic_image_type(b"<html><body>XSS</body></html>"))
        self.assertIsNone(portal_app.detect_magic_image_type(b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00"))

    def test_06_database_migration_adds_photo_filename_to_legacy_db(self):
        legacy_db = os.path.join(self.temp_dir.name, "legacy_v1.db")
        conn = sqlite3.connect(legacy_db)
        conn.execute(
            """
            CREATE TABLE requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tracking_code TEXT NOT NULL UNIQUE,
                citizen_name TEXT NOT NULL,
                citizen_phone TEXT NOT NULL,
                neighborhood TEXT NOT NULL,
                category TEXT NOT NULL,
                subject TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Alındı',
                response_note TEXT NOT NULL DEFAULT '',
                updated_by TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.commit()
        conn.close()

        database.DB_PATH = legacy_db
        database.init_db()

        conn = sqlite3.connect(legacy_db)
        cols = {row[1] for row in conn.execute("PRAGMA table_info(requests);").fetchall()}
        conn.close()
        self.assertIn("photo_filename", cols)


class IntegrationTests(BasePortalTestCase):
    """2. Entegrasyon Testleri: Sayfalar, fotoğraf yükleme, panel, grafikler ve CSV."""

    def test_07_public_pages_return_200_with_academic_banner_and_noindex(self):
        for path in ("/", "/duyurular", "/talep-olustur", "/talep-sorgula", "/giris"):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200, f"{path} 200 OK döndürmedi.")
            html = resp.get_data(as_text=True)
            self.assertIn("AKADEMİK DÖNEM PROJESİ DEMOSU", html)
            self.assertIn('<meta name="robots" content="noindex, nofollow">', html)

    def test_08_robots_txt_disallows_all_crawlers(self):
        resp = self.client.get("/robots.txt")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.mimetype, "text/plain")
        body = resp.get_data(as_text=True)
        self.assertIn("User-agent: *", body)
        self.assertIn("Disallow: /", body)

    def test_09_create_request_with_valid_png_photo_and_track_it(self):
        get_resp = self.client.get("/talep-olustur")
        csrf_token = self._extract_csrf(get_resp.get_data(as_text=True))

        post_resp = self.client.post(
            "/talep-olustur",
            data={
                "csrf_token": csrf_token,
                "citizen_name": "Murat Aydın",
                "citizen_phone": "0532 111 22 33",
                "neighborhood": "Gültepe Mahallesi",
                "category": "Altyapı",
                "subject": "Kaldırım taşı çökmesi",
                "description": "Gültepe bulvar girişinde yürüyüş yolunda taşlar çökmüştür.",
                "photo": (io.BytesIO(VALID_PNG_BYTES), "saha_foto.png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(post_resp.status_code, 200)
        html = post_resp.get_data(as_text=True)
        code_match = re.search(r"BTM-\d{4}-\d{4,6}", html)
        self.assertIsNotNone(code_match)
        tracking_code = code_match.group(0)

        conn = database.get_connection()
        try:
            row = conn.execute(
                "SELECT photo_filename FROM requests WHERE tracking_code = ?;",
                (tracking_code,),
            ).fetchone()
        finally:
            conn.close()

        self.assertIsNotNone(row)
        self.assertRegex(row["photo_filename"], r"^[0-9a-f]{24}\.png$")
        saved_path = os.path.join(portal_app.app.config["UPLOAD_FOLDER"], row["photo_filename"])
        self.assertTrue(os.path.isfile(saved_path))

        # Takip ekranında fotoğraf ve yazdırma butonu görünmeli
        track_resp = self.client.get(f"/talep-sorgula?kod={tracking_code}")
        self.assertEqual(track_resp.status_code, 200)
        track_html = track_resp.get_data(as_text=True)
        self.assertIn(row["photo_filename"], track_html)
        self.assertIn("Başvuru Özetini Yazdır", track_html)

    def test_10_create_request_with_valid_jpeg_and_webp_photos(self):
        for filename, payload, ext in (
            ("ariza.jpeg", VALID_JPEG_BYTES, ".jpg"),
            ("park.webp", VALID_WEBP_BYTES, ".webp"),
        ):
            get_resp = self.client.get("/talep-olustur")
            csrf_token = self._extract_csrf(get_resp.get_data(as_text=True))
            resp = self.client.post(
                "/talep-olustur",
                data={
                    "csrf_token": csrf_token,
                    "citizen_name": "Selin Kaya",
                    "citizen_phone": "0542 222 33 44",
                    "neighborhood": "Belde Mahallesi",
                    "category": "Park/Bahçe",
                    "subject": f"Görsel yükleme testi ({filename})",
                    "description": "Saha fotoğrafı format kontrolü için oluşturulan test başvurusu.",
                    "photo": (io.BytesIO(payload), filename),
                },
                content_type="multipart/form-data",
            )
            self.assertEqual(resp.status_code, 200)
            html = resp.get_data(as_text=True)
            self.assertIn("Başvurunuz Kayıt Altına Alındı!", html)
            uploaded_files = os.listdir(portal_app.app.config["UPLOAD_FOLDER"])
            self.assertTrue(any(f.endswith(ext) for f in uploaded_files))

    def test_11_admin_panel_update_request_and_statistics_svg_charts(self):
        login_resp = self._login_as("admin", "Batman2026!Admin")
        self.assertEqual(login_resp.status_code, 302)

        panel_resp = self.client.get("/panel?sekme=talepler")
        self.assertEqual(panel_resp.status_code, 200)
        panel_html = panel_resp.get_data(as_text=True)
        csrf_token = self._extract_csrf(panel_html)

        # İlk talebin durumunu Çözüldü olarak güncelle
        update_resp = self.client.post(
            "/panel/talep-guncelle/1",
            data={
                "csrf_token": csrf_token,
                "status": "Çözüldü",
                "response_note": "Saha ekibi mazgal temizliğini tamamladı.",
            },
            follow_redirects=True,
        )
        self.assertEqual(update_resp.status_code, 200)
        self.assertIn("güncellendi", update_resp.get_data(as_text=True))

        # İstatistikler sekmesinde inline SVG grafikler üretilmeli
        stats_resp = self.client.get("/panel?sekme=istatistikler")
        self.assertEqual(stats_resp.status_code, 200)
        stats_html = stats_resp.get_data(as_text=True)
        self.assertIn("<svg class=\"svg-chart\"", stats_html)
        self.assertIn("Mahallelere Göre Talep Yoğunluğu", stats_html)
        self.assertIn("Kategorilere Göre Talep Dağılımı", stats_html)
        self.assertIn("Genel Çözüm Oranı", stats_html)

    def test_12_admin_add_announcement_and_search_filter(self):
        self._login_as("admin", "Batman2026!Admin")
        panel_resp = self.client.get("/panel?sekme=duyurular")
        csrf_token = self._extract_csrf(panel_resp.get_data(as_text=True))

        add_resp = self.client.post(
            "/panel/duyuru-ekle",
            data={
                "csrf_token": csrf_token,
                "title": "Tilmerç Spor Tesisi Bakım İhalesi",
                "category": "İhale",
                "summary": "Tilmerç Mahallesi spor kompleksi zemin yenileme ihalesi.",
                "content": "4734 sayılı kanun kapsamında açık ihale usulüyle gerçekleştirilecektir.",
            },
            follow_redirects=True,
        )
        self.assertEqual(add_resp.status_code, 200)
        self.assertIn("Tilmerç Spor Tesisi Bakım İhalesi", add_resp.get_data(as_text=True))

        search_resp = self.client.get("/duyurular?kategori=%C4%B0hale&q=Tilmer%C3%A7")
        self.assertEqual(search_resp.status_code, 200)
        self.assertIn("Tilmerç Spor Tesisi Bakım İhalesi", search_resp.get_data(as_text=True))

    def test_13_csv_export_utf8_bom_formula_protection_and_audit_log(self):
        # CSV injection içeren bir vatandaş talebi ekle
        get_resp = self.client.get("/talep-olustur")
        csrf_token = self._extract_csrf(get_resp.get_data(as_text=True))
        self.client.post(
            "/talep-olustur",
            data={
                "csrf_token": csrf_token,
                "citizen_name": "=HYPERLINK(\"http://evil.test\",\"Tikla\")",
                "citizen_phone": "0532 999 88 77",
                "neighborhood": "Kültür Mahallesi",
                "category": "Diğer",
                "subject": "+SUM(A1:A9) testi",
                "description": "CSV formül enjeksiyonu test açıklamasıdır.",
            },
        )

        self._login_as("admin", "Batman2026!Admin")
        csv_resp = self.client.get("/panel/disa-aktar/csv")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("text/csv", csv_resp.content_type)
        raw_bytes = csv_resp.get_data()
        # UTF-8 BOM (EF BB BF) doğrula
        self.assertTrue(raw_bytes.startswith(b"\xef\xbb\xbf"))
        csv_text = raw_bytes.decode("utf-8-sig")
        self.assertIn("'=HYPERLINK", csv_text)
        self.assertIn("'+SUM(A1:A9) testi", csv_text)

        # Audit logs tablosunda CSV_EXPORT kaydı oluşmalı
        conn = database.get_connection()
        try:
            audit_row = conn.execute(
                "SELECT action_type, actor_username FROM audit_logs WHERE action_type = 'CSV_EXPORT' ORDER BY id DESC LIMIT 1;"
            ).fetchone()
        finally:
            conn.close()
        self.assertIsNotNone(audit_row)
        self.assertEqual(audit_row["actor_username"], "admin")


class SecurityPenetrationTests(BasePortalTestCase):
    """3. Güvenlik ve Sızma Testleri (OWASP Top 10 & Dosya Güvenliği)."""

    def test_14_sql_injection_payload_blocked_in_search_and_tracking(self):
        sqli_payload = "' OR 1=1 --"
        resp_ann = self.client.get("/duyurular", query_string={"q": sqli_payload})
        self.assertEqual(resp_ann.status_code, 200)
        # Parametreli sorgu yüzünden payload normal metin olarak aranır, hiçbir duyuru sızdırılmaz
        self.assertIn("bulunamadı", resp_ann.get_data(as_text=True).lower())

        resp_track = self.client.get("/talep-sorgula", query_string={"kod": sqli_payload})
        self.assertEqual(resp_track.status_code, 200)
        self.assertIn("bulunamadı", resp_track.get_data(as_text=True).lower())

    def test_15_xss_payload_escaped_in_rendered_html(self):
        xss_payload = "<script>alert(1)</script>"
        get_resp = self.client.get("/talep-olustur")
        csrf_token = self._extract_csrf(get_resp.get_data(as_text=True))

        post_resp = self.client.post(
            "/talep-olustur",
            data={
                "csrf_token": csrf_token,
                "citizen_name": f"Test {xss_payload}",
                "citizen_phone": "0532 000 11 22",
                "neighborhood": "Fatih Mahallesi",
                "category": "Temizlik",
                "subject": f"Konu {xss_payload}",
                "description": f"Açıklama metni {xss_payload} kontrolü.",
            },
        )
        code_match = re.search(r"BTM-\d{4}-\d{4,6}", post_resp.get_data(as_text=True))
        self.assertIsNotNone(code_match)

        track_resp = self.client.get(f"/talep-sorgula?kod={code_match.group(0)}")
        html = track_resp.get_data(as_text=True)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)

    def test_16_csrf_missing_post_returns_403(self):
        resp_login = self.client.post(
            "/giris",
            data={"username": "admin", "password": "Batman2026!Admin"},
        )
        self.assertEqual(resp_login.status_code, 403)

        resp_req = self.client.post(
            "/talep-olustur",
            data={
                "citizen_name": "Ali Veli",
                "citizen_phone": "0532 111 22 33",
                "neighborhood": "Gültepe Mahallesi",
                "category": "Altyapı",
                "subject": "CSRF testi",
                "description": "Token olmadan gönderilen istek reddedilmelidir.",
            },
        )
        self.assertEqual(resp_req.status_code, 403)

    def test_17_brute_force_5_failed_logins_returns_429(self):
        get_resp = self.client.get("/giris")
        csrf_token = self._extract_csrf(get_resp.get_data(as_text=True))

        for attempt in range(1, 5):
            resp = self.client.post(
                "/giris",
                data={"csrf_token": csrf_token, "username": "admin", "password": f"Yanlis{attempt}!"},
            )
            self.assertEqual(resp.status_code, 200)

        fifth_resp = self.client.post(
            "/giris",
            data={"csrf_token": csrf_token, "username": "admin", "password": "Yanlis5!"},
        )
        self.assertEqual(fifth_resp.status_code, 429)

        sixth_resp = self.client.post(
            "/giris",
            data={"csrf_token": csrf_token, "username": "admin", "password": "Batman2026!Admin"},
        )
        self.assertEqual(sixth_resp.status_code, 429)

    def test_18_fake_php_file_with_jpg_extension_rejected_by_magic_bytes(self):
        get_resp = self.client.get("/talep-olustur")
        csrf_token = self._extract_csrf(get_resp.get_data(as_text=True))
        php_shell = b"<?php echo shell_exec($_GET['cmd']); ?>"

        resp = self.client.post(
            "/talep-olustur",
            data={
                "csrf_token": csrf_token,
                "citizen_name": "Saldırgan Testi",
                "citizen_phone": "0532 333 44 55",
                "neighborhood": "Gültepe Mahallesi",
                "category": "Altyapı",
                "subject": "Sahte uzantılı dosya testi",
                "description": "PHP betiği .jpg uzantısıyla yüklenmeye çalışılmaktadır.",
                "photo": (io.BytesIO(php_shell), "shell.php.jpg"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("güvenlik nedeniyle reddedildi", html)
        self.assertEqual(os.listdir(portal_app.app.config["UPLOAD_FOLDER"]), [])

    def test_19_oversized_photo_over_2mb_rejected(self):
        get_resp = self.client.get("/talep-olustur")
        csrf_token = self._extract_csrf(get_resp.get_data(as_text=True))
        oversized_png = VALID_PNG_BYTES + (b"\x00" * (2 * 1024 * 1024 + 1024))

        resp = self.client.post(
            "/talep-olustur",
            data={
                "csrf_token": csrf_token,
                "citizen_name": "Büyük Dosya Testi",
                "citizen_phone": "0532 444 55 66",
                "neighborhood": "Belde Mahallesi",
                "category": "Altyapı",
                "subject": "2 MB üstü görsel reddi",
                "description": "Maksimum dosya boyutu sınırının aşıldığı sızma testi.",
                "photo": (io.BytesIO(oversized_png), "devariza.png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 413)
        self.assertEqual(os.listdir(portal_app.app.config["UPLOAD_FOLDER"]), [])

    def test_20_personel_role_audit_logs_access_returns_403(self):
        login_resp = self._login_as("personel", "Batman2026!Pers")
        self.assertEqual(login_resp.status_code, 302)

        # Personel normal panel ve istatistikleri görebilir
        self.assertEqual(self.client.get("/panel?sekme=talepler").status_code, 200)
        self.assertEqual(self.client.get("/panel?sekme=istatistikler").status_code, 200)

        # Ancak Audit Logs sekmesine erişim 403 Forbidden döndürmelidir
        audit_resp = self.client.get("/panel?sekme=denetim")
        self.assertEqual(audit_resp.status_code, 403)

    def test_21_security_headers_and_csp_img_src_verified(self):
        resp = self.client.get("/")
        self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(resp.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        csp = resp.headers.get("Content-Security-Policy", "")
        self.assertIn("default-src 'self'", csp)
        self.assertIn("img-src 'self' data:", csp)
        self.assertIn("frame-ancestors 'none'", csp)


if __name__ == "__main__":
    unittest.main(verbosity=2)
