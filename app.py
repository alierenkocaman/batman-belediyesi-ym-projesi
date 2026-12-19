"""
Batman Belediyesi Yalın Kurumsal Web Portalı — Ana Uygulama ve Güvenlik Katmanı
Sorumlular:
  - Elif İşcan: Temel Uygulama Rotaları (/, /duyurular, /talep-olustur, /talep-sorgula, /panel güncelleme/duyuru)
  - Muhammed Sefa Şimşek: Güvenlik Mimarisi (PBKDF2, CSRF, Rate-Limit, RBAC, Magic-Byte, CSV Injection, ProxyFix, Audit Logs) ve Takip Kodu Algoritması
  - Berat Şahinalp: İstatistik Görselleştirme (Inline SVG) ve CSV Dışa Aktarım/UX
  - Ali Eren Kocaman: Akademik Uyarı/robots.txt Politikası ve Canlı Yayın (PaaS/Render) Koordinasyonu
"""

import csv
import hmac
import io
import os
import secrets
import time
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Flask,
    Response,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash

from database import BASE_DIR, get_connection, init_db

app = Flask(__name__)


def _load_or_create_secret_key() -> str:
    """
    FLASK_SECRET_KEY ortam değişkeni tanımlıysa onu kullanır;
    yerel geliştirme ortamında tanımlı değilse proje dizininde kalıcı bir
    gizli anahtar dosyası (.local_secret_key) oluşturarak oturum tutarlılığını korur.
    """
    env_key = os.environ.get("FLASK_SECRET_KEY", "").strip()
    if env_key:
        return env_key

    key_file = os.path.join(BASE_DIR, ".local_secret_key")
    if os.path.isfile(key_file):
        try:
            with open(key_file, "r", encoding="utf-8") as fh:
                stored = fh.read().strip()
                if len(stored) >= 32:
                    return stored
        except OSError:
            pass

    generated = secrets.token_hex(32)
    try:
        with open(key_file, "w", encoding="utf-8") as fh:
            fh.write(generated)
    except OSError:
        pass
    return generated


# Canlı ortamda FLASK_SECRET_KEY ortam değişkeninden, localde kalıcı yerel anahtardan okunur.
app.config["SECRET_KEY"] = _load_or_create_secret_key()

# Oturum çerezi güvenlik bayrakları (HTTPS canlı ortamda SESSION_COOKIE_SECURE=1 yapılır)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(minutes=30)

# Güvenli saha fotoğrafı yükleme yapılandırması (FR-12 — Maksimum 2 MB)
MAX_PHOTO_BYTES = 2 * 1024 * 1024
app.config["MAX_CONTENT_LENGTH"] = MAX_PHOTO_BYTES
app.config["UPLOAD_FOLDER"] = os.path.join(BASE_DIR, "static", "uploads")
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

# Nginx / Cloudflare reverse proxy arkasında gerçek istemci IP ve protokol bilgisini çöz
if os.environ.get("BEHIND_PROXY") == "1":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

# Form seçim listeleri (Beyaz liste doğrulaması / Whitelist Validation için kullanılır)
NEIGHBORHOODS = [
    "Bahçelievler Mahallesi",
    "Bayındır Mahallesi",
    "Belde Mahallesi",
    "Çamlıtepe Mahallesi",
    "Fatih Mahallesi",
    "Gültepe Mahallesi",
    "Hürriyet Mahallesi",
    "Kültür Mahallesi",
    "Pınarbaşı Mahallesi",
    "Sağlık Mahallesi",
    "Tilmerç Mahallesi",
    "Yenişehir Mahallesi",
    "Ziya Gökalp Mahallesi",
]

REQUEST_CATEGORIES = ["Altyapı", "Temizlik", "Ulaşım", "Park/Bahçe", "Diğer"]
ANNOUNCEMENT_CATEGORIES = ["Duyuru", "İhale", "Etkinlik", "Acil"]
REQUEST_STATUSES = ["Alındı", "İnceleniyor", "Çözüldü"]

# In-memory Sabit Pencereli (Fixed-Window) IP Bazlı Brute-Force Koruması
# Kural: 300 saniye (5 dk) içinde 5 hatalı giriş olursa ilgili IP 300 saniye kilitlenir.
LOGIN_ATTEMPTS: dict[str, dict[str, float | int]] = {}
MAX_FAILED_ATTEMPTS = 5
WINDOW_SECONDS = 300
BLOCK_SECONDS = 300


def get_client_ip() -> str:
    """
    İstemcinin IP adresini güvenli şekilde döndürür.
    BEHIND_PROXY=1 etkinleştirildiğinde ProxyFix middleware'i X-Forwarded-For
    başlığını doğrulayarak `request.remote_addr` alanını gerçek istemci IP'sine günceller.
    """
    return request.remote_addr or "127.0.0.1"


def is_ip_blocked(ip: str) -> tuple[bool, int]:
    """
    Sabit pencereli rate-limit algoritması: IP adresinin şu an engelli olup
    olmadığını ve engelli ise kalan bekleme süresini (saniye) döndürür.
    """
    record = LOGIN_ATTEMPTS.get(ip)
    if not record:
        return False, 0

    now = time.time()
    blocked_until = float(record.get("blocked_until", 0))
    if blocked_until > now:
        return True, int(blocked_until - now) + 1

    # Kilit veya zaman penceresi dolduysa eski sayacı sıfırla
    window_start = float(record.get("window_start", 0))
    if now - window_start > WINDOW_SECONDS:
        LOGIN_ATTEMPTS.pop(ip, None)

    return False, 0


def record_failed_login(ip: str) -> tuple[bool, int]:
    """
    Başarısız giriş denemesini kaydeder.
    Eşik (5 deneme) aşılırsa IP'yi geçici olarak kilitler.
    """
    now = time.time()
    record = LOGIN_ATTEMPTS.get(ip)

    if not record or (now - float(record["window_start"]) > WINDOW_SECONDS):
        LOGIN_ATTEMPTS[ip] = {
            "count": 1,
            "window_start": now,
            "blocked_until": 0.0,
        }
        return False, MAX_FAILED_ATTEMPTS - 1

    record["count"] = int(record["count"]) + 1
    if int(record["count"]) >= MAX_FAILED_ATTEMPTS:
        record["blocked_until"] = now + BLOCK_SECONDS
        return True, 0

    return False, MAX_FAILED_ATTEMPTS - int(record["count"])


def reset_login_attempts(ip: str) -> None:
    """Başarılı giriş sonrasında IP için hatalı deneme sayacını temizler."""
    LOGIN_ATTEMPTS.pop(ip, None)


def generate_csrf_token() -> str:
    """
    Her kullanıcı oturumu için kriptografik olarak rastgele CSRF token üretir.
    Tüm HTML formları bu gizli tokenı sunucuya geri göndermek zorundadır.
    """
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_hex(32)
    return session["_csrf_token"]


# Jinja2 şablonlarında {{ csrf_token() }} olarak doğrudan çağrılabilmesi için kaydedilir
app.jinja_env.globals["csrf_token"] = generate_csrf_token


def validate_csrf() -> None:
    """
    POST isteklerinde formdan gelen CSRF token ile oturumdaki tokenı
    zamanlama saldırısına dayanıklı (`hmac.compare_digest`) şekilde karşılaştırır.
    Eşleşmezse isteği 403 Forbidden ile reddeder.
    """
    session_token = session.get("_csrf_token", "")
    form_token = request.form.get("csrf_token", "")
    if not session_token or not form_token or not hmac.compare_digest(session_token, form_token):
        abort(403, description="Güvenlik doğrulaması (CSRF) başarısız oldu.")


@app.after_request
def apply_security_headers(response):
    """
    Her HTTP yanıtına temel tarayıcı güvenlik başlıklarını ekler:
    - X-Frame-Options: Clickjacking saldırılarını engeller.
    - X-Content-Type-Options: MIME type sniffing saldırılarını önler.
    - Content-Security-Policy: Harici/yetkisiz script ve stil yüklenmesini engeller.
    """
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self'; script-src 'self'; "
        "img-src 'self' data:; frame-ancestors 'none';"
    )
    return response


def login_required(view_func):
    """Yalnızca oturum açmış (admin veya personel) kullanıcıların erişebileceği rotalar için dekoratör."""

    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if "user_id" not in session:
            flash("Bu sayfayı görüntülemek için lütfen kurumsal giriş yapın.", "warning")
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)

    return wrapped_view


def admin_required(view_func):
    """Yalnızca 'admin' rolüne sahip yöneticilerin erişebileceği kritik rotalar için RBAC dekoratörü."""

    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        if session.get("role") != "admin":
            abort(403, description="Bu işlem için Sistem Yöneticisi (admin) yetkisi gereklidir.")
        return view_func(*args, **kwargs)

    return wrapped_view


def log_audit_event(
    conn,
    actor_username: str,
    actor_role: str,
    action_type: str,
    target_ref: str,
    details: str,
) -> None:
    """
    Kritik sistem olaylarını (giriş denemeleri, talep durumu güncelleme,
    duyuru yayınlama, rate-limit engellemeleri) değişmez denetim günlüğüne yazar.
    """
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        """
        INSERT INTO audit_logs (
            actor_username, actor_role, action_type, target_ref, ip_address, details, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?);
        """,
        (actor_username, actor_role, action_type, target_ref, get_client_ip(), details, now_str),
    )


def generate_unique_tracking_code(conn) -> str:
    """
    Vatandaş başvuruları için benzersiz takip kodu üretme algoritması (Örn: BTM-2026-4821).
    Üretilen kodun veritabanında daha önce kullanılıp kullanılmadığını kontrol eder;
    çakışma olursa yeni rastgele 4 haneli sayı üretir.
    """
    year = datetime.now().year
    for _ in range(25):
        random_digits = secrets.randbelow(9000) + 1000
        candidate = f"BTM-{year}-{random_digits}"
        exists = conn.execute(
            "SELECT 1 FROM requests WHERE tracking_code = ?;",
            (candidate,),
        ).fetchone()
        if not exists:
            return candidate

    # Çok nadir çakışma durumunda 6 haneli güvenli yedek kod üret
    return f"BTM-{year}-{secrets.randbelow(900000) + 100000}"


def sanitize_csv_cell(value) -> str:
    """
    CSV Injection (Formula Injection) koruması:
    Excel/Calc tarafından formül olarak yorumlanabilecek '=', '+', '-', '@',
    TAB veya CR karakterleriyle başlayan hücre değerlerinin başına güvenli
    tek tırnak (') karakteri ekler.
    """
    text = "" if value is None else str(value)
    if text and text[0] in CSV_FORMULA_PREFIXES:
        return "'" + text
    return text


def detect_magic_image_type(data: bytes) -> str | None:
    """
    Dosyanın ilk baytlarını (magic bytes) inceleyerek gerçek görsel türünü doğrular.
    Sahte uzantılı .php, .html, .exe veya metin dosyalarını reddeder.
    - JPEG: FF D8 FF
    - PNG : 89 50 4E 47
    - WEBP: RIFF....WEBP
    """
    if len(data) < 12:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:4] == b"\x89PNG":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def validate_and_save_photo(file_storage) -> tuple[str | None, str | None]:
    """
    Opsiyonel saha fotoğrafını uzantı beyaz listesi, 2 MB boyut sınırı ve
    magic-byte içerik doğrulamasıyla kontrol eder; geçerliyse rastgele
    `secrets.token_hex(12)` dosya adıyla UPLOAD_FOLDER içine kaydeder.
    """
    if not file_storage or not file_storage.filename:
        return "", None

    original_name = file_storage.filename.strip()
    _, ext = os.path.splitext(original_name.lower())
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        return None, "Yalnızca .jpg, .jpeg, .png veya .webp formatında görsel yükleyebilirsiniz."

    file_bytes = file_storage.read(MAX_PHOTO_BYTES + 1)
    if len(file_bytes) == 0:
        return None, "Yüklenen dosya boş olamaz."
    if len(file_bytes) > MAX_PHOTO_BYTES:
        return None, "Saha fotoğrafı boyutu en fazla 2 MB olabilir."

    detected_type = detect_magic_image_type(file_bytes)
    expected_map = {
        ".jpg": "jpeg",
        ".jpeg": "jpeg",
        ".png": "png",
        ".webp": "webp",
    }
    if detected_type is None or detected_type != expected_map.get(ext):
        return (
            None,
            "Dosya içeriği geçerli bir JPEG, PNG veya WEBP görseli değil (güvenlik nedeniyle reddedildi).",
        )

    safe_ext = ".jpg" if detected_type == "jpeg" else f".{detected_type}"
    safe_filename = f"{secrets.token_hex(12)}{safe_ext}"
    upload_dir = app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)
    target_path = os.path.join(upload_dir, safe_filename)

    with open(target_path, "wb") as out_fh:
        out_fh.write(file_bytes)

    return safe_filename, None


@app.errorhandler(413)
def request_entity_too_large(_err):
    """2 MB (MAX_CONTENT_LENGTH) sınırı aşıldığında güvenli HTTP 413 yanıtı döndürür."""
    flash("Yüklenen dosya boyutu en fazla 2 MB olabilir.", "danger")
    return (
        render_template(
            "create_request.html",
            neighborhoods=NEIGHBORHOODS,
            categories=REQUEST_CATEGORIES,
            form_data={
                "citizen_name": "",
                "citizen_phone": "",
                "neighborhood": "",
                "category": "",
                "subject": "",
                "description": "",
            },
            created_code=None,
        ),
        413,
    )


@app.route("/robots.txt")
def robots_txt():
    """Arama motoru botlarının akademik demo prototipini indekslemesini engeller."""
    return Response("User-agent: *\nDisallow: /\n", mimetype="text/plain")


# Uygulama başlatıldığında veritabanı ve demo verileri otomatik hazırlanır
init_db()


@app.route("/")
def index():
    """Ana Sayfa: Kurumsal özet istatistikleri, son duyuruları ve hızlı başvuru bağlantısını sunar."""
    conn = get_connection()
    try:
        total_requests = conn.execute("SELECT COUNT(*) FROM requests;").fetchone()[0]
        solved_requests = conn.execute(
            "SELECT COUNT(*) FROM requests WHERE status = 'Çözüldü';"
        ).fetchone()[0]
        active_announcements = conn.execute("SELECT COUNT(*) FROM announcements;").fetchone()[0]

        latest_announcements = conn.execute(
            """
            SELECT id, title, category, summary, published_by, created_at
            FROM announcements
            ORDER BY created_at DESC, id DESC
            LIMIT 4;
            """
        ).fetchall()
    finally:
        conn.close()

    return render_template(
        "index.html",
        stats={
            "total_requests": total_requests,
            "solved_requests": solved_requests,
            "active_announcements": active_announcements,
        },
        latest_announcements=latest_announcements,
    )


@app.route("/duyurular")
def announcements():
    """
    Duyurular ve İhaleler Sayfası:
    Kategori filtresi ve anahtar kelime aramasını SQL Injection'a karşı tamamen
    parametreli SQL (`?`) ve `LIKE` operatörü kullanarak gerçekleştirir.
    """
    selected_category = request.args.get("kategori", "").strip()
    search_query = request.args.get("q", "").strip()

    sql = "SELECT id, title, category, summary, content, published_by, created_at FROM announcements WHERE 1=1"
    params: list[str] = []

    if selected_category in ANNOUNCEMENT_CATEGORIES:
        sql += " AND category = ?"
        params.append(selected_category)
    else:
        selected_category = ""

    if search_query:
        sql += " AND (title LIKE ? OR summary LIKE ? OR content LIKE ?)"
        like_pattern = f"%{search_query}%"
        params.extend([like_pattern, like_pattern, like_pattern])

    sql += " ORDER BY created_at DESC, id DESC;"

    conn = get_connection()
    try:
        items = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    return render_template(
        "announcements.html",
        announcements=items,
        categories=ANNOUNCEMENT_CATEGORIES,
        selected_category=selected_category,
        search_query=search_query,
    )


@app.route("/talep-olustur", methods=["GET", "POST"])
def create_request():
    """
    Vatandaş Talep / Şikayet Oluşturma Sayfası:
    Vatandaş giriş yapmadan mahalle ve kategori seçerek başvuru oluşturabilir.
    """
    created_code = None
    form_data = {
        "citizen_name": "",
        "citizen_phone": "",
        "neighborhood": "",
        "category": "",
        "subject": "",
        "description": "",
    }

    if request.method == "POST":
        validate_csrf()

        form_data = {
            "citizen_name": request.form.get("citizen_name", "").strip(),
            "citizen_phone": request.form.get("citizen_phone", "").strip(),
            "neighborhood": request.form.get("neighborhood", "").strip(),
            "category": request.form.get("category", "").strip(),
            "subject": request.form.get("subject", "").strip(),
            "description": request.form.get("description", "").strip(),
        }

        errors = []
        if len(form_data["citizen_name"]) < 3:
            errors.append("Ad Soyad en az 3 karakter olmalıdır.")
        if len(form_data["citizen_phone"]) < 10:
            errors.append("Geçerli bir telefon numarası giriniz (en az 10 hane).")
        if form_data["neighborhood"] not in NEIGHBORHOODS:
            errors.append("Lütfen listeden geçerli bir mahalle seçiniz.")
        if form_data["category"] not in REQUEST_CATEGORIES:
            errors.append("Lütfen geçerli bir talep kategorisi seçiniz.")
        if len(form_data["subject"]) < 5:
            errors.append("Talep konusu en az 5 karakter olmalıdır.")
        if len(form_data["description"]) < 10:
            errors.append("Açıklama alanı en az 10 karakter olmalıdır.")

        photo_filename = ""
        photo_file = request.files.get("photo")
        if not errors and photo_file and photo_file.filename:
            saved_name, photo_err = validate_and_save_photo(photo_file)
            if photo_err:
                errors.append(photo_err)
            else:
                photo_filename = saved_name or ""

        if errors:
            for err in errors:
                flash(err, "danger")
        else:
            conn = get_connection()
            try:
                tracking_code = generate_unique_tracking_code(conn)
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

                conn.execute(
                    """
                    INSERT INTO requests (
                        tracking_code, citizen_name, citizen_phone, neighborhood,
                        category, subject, description, status, response_note,
                        updated_by, photo_filename, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'Alındı', ?, '', ?, ?, ?);
                    """,
                    (
                        tracking_code,
                        form_data["citizen_name"],
                        form_data["citizen_phone"],
                        form_data["neighborhood"],
                        form_data["category"],
                        form_data["subject"],
                        form_data["description"],
                        "Başvurunuz sisteme alınmıştır. İlgili müdürlük incelemesi beklenmektedir.",
                        photo_filename,
                        now_str,
                        now_str,
                    ),
                )
                photo_detail = " (Saha fotoğrafı eklendi)" if photo_filename else ""
                log_audit_event(
                    conn,
                    "vatandas",
                    "citizen",
                    "REQUEST_CREATED",
                    tracking_code,
                    f"Yeni vatandaş başvurusu: {form_data['neighborhood']} / {form_data['category']}{photo_detail}",
                )
                conn.commit()
                created_code = tracking_code
                flash(f"Başvurunuz başarıyla alındı. Takip Kodunuz: {tracking_code}", "success")
                form_data = {k: "" for k in form_data}
            finally:
                conn.close()

    return render_template(
        "create_request.html",
        neighborhoods=NEIGHBORHOODS,
        categories=REQUEST_CATEGORIES,
        form_data=form_data,
        created_code=created_code,
    )


@app.route("/talep-sorgula", methods=["GET", "POST"])
def track_request():
    """
    Talep Durum Sorgulama Sayfası:
    Vatandaş takip kodunu girerek başvurunun güncel durumunu ve belediye yanıtını görür.
    """
    if request.method == "POST":
        validate_csrf()
        code = request.form.get("tracking_code", "").strip().upper()
    else:
        code = request.args.get("kod", "").strip().upper()

    req_item = None
    searched = bool(code)

    if searched:
        conn = get_connection()
        try:
            req_item = conn.execute(
                """
                SELECT tracking_code, citizen_name, neighborhood, category,
                       subject, description, status, response_note,
                       updated_by, photo_filename, created_at, updated_at
                FROM requests
                WHERE tracking_code = ?;
                """,
                (code,),
            ).fetchone()
        finally:
            conn.close()

    return render_template(
        "track_request.html",
        tracking_code=code,
        req_item=req_item,
        searched=searched,
    )


@app.route("/giris", methods=["GET", "POST"])
def login():
    """
    Personel / Yönetici Giriş Sayfası:
    CSRF koruması, sabit pencereli IP rate-limiting ve PBKDF2-SHA256 parola
    doğrulaması ile yetkisiz erişim ve brute-force saldırılarını engeller.
    """
    if "user_id" in session:
        return redirect(url_for("panel"))

    client_ip = get_client_ip()

    if request.method == "POST":
        validate_csrf()

        blocked, remaining_sec = is_ip_blocked(client_ip)
        if blocked:
            conn = get_connection()
            try:
                log_audit_event(
                    conn,
                    request.form.get("username", "unknown").strip() or "unknown",
                    "anonymous",
                    "RATE_LIMIT_BLOCK",
                    "login",
                    f"IP geçici olarak engellendi ({remaining_sec} sn kaldı).",
                )
                conn.commit()
            finally:
                conn.close()

            flash(
                f"Çok fazla hatalı giriş denemesi! Güvenlik nedeniyle {remaining_sec} saniye bekleyiniz.",
                "danger",
            )
            return render_template("login.html"), 429

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        conn = get_connection()
        try:
            user = conn.execute(
                "SELECT id, username, password_hash, full_name, role, department FROM users WHERE username = ?;",
                (username,),
            ).fetchone()

            if user and check_password_hash(user["password_hash"], password):
                reset_login_attempts(client_ip)
                session.clear()
                session.permanent = True
                session["user_id"] = user["id"]
                session["username"] = user["username"]
                session["full_name"] = user["full_name"]
                session["role"] = user["role"]
                session["department"] = user["department"]
                generate_csrf_token()

                log_audit_event(
                    conn,
                    user["username"],
                    user["role"],
                    "LOGIN_SUCCESS",
                    "auth",
                    f"{user['full_name']} ({user['department']}) sisteme giriş yaptı.",
                )
                conn.commit()
                flash(f"Hoş geldiniz, {user['full_name']}.", "success")
                return redirect(url_for("panel"))

            # Hatalı kullanıcı adı veya şifre durumunda deneme sayacını artır
            now_blocked, remaining_tries = record_failed_login(client_ip)
            log_audit_event(
                conn,
                username or "empty",
                "anonymous",
                "LOGIN_FAILED" if not now_blocked else "RATE_LIMIT_BLOCK",
                "auth",
                "Hatalı kullanıcı adı veya parola denemesi.",
            )
            conn.commit()

            if now_blocked:
                flash(
                    "5 hatalı giriş denemesi nedeniyle hesabınız güvenlik amacıyla 5 dakika kilitlendi.",
                    "danger",
                )
                return render_template("login.html"), 429

            flash(
                f"Kullanıcı adı veya parola hatalı. Kalan deneme hakkı: {remaining_tries}.",
                "danger",
            )
        finally:
            conn.close()

    return render_template("login.html")


@app.route("/cikis", methods=["POST"])
@login_required
def logout():
    """Aktif kullanıcı oturumunu CSRF kontrolü ile güvenli biçimde sonlandırır."""
    validate_csrf()
    username = session.get("username", "unknown")
    role = session.get("role", "unknown")

    conn = get_connection()
    try:
        log_audit_event(
            conn,
            username,
            role,
            "LOGOUT",
            "auth",
            "Kullanıcı güvenli çıkış yaptı.",
        )
        conn.commit()
    finally:
        conn.close()

    session.clear()
    flash("Oturumunuz güvenli şekilde kapatıldı.", "info")
    return redirect(url_for("index"))


@app.route("/panel")
@login_required
def panel():
    """
    Yönetim Paneli:
    - 'admin' ve 'personel': Gelen vatandaş taleplerini görür, durum/yanıt günceller,
      mahalle/kategori istatistiklerini inceler, CSV dışa aktarır ve duyuru ekler.
    - Sadece 'admin': Güvenlik Denetim Kayıtları (Audit Logs) sekmesini görüntüleyebilir (RBAC).
    """
    status_filter = request.args.get("durum", "").strip()
    active_tab = request.args.get("sekme", "talepler").strip()
    if active_tab not in ("talepler", "istatistikler", "duyurular", "denetim"):
        active_tab = "talepler"

    # RBAC zorlaması: personel rolü doğrudan ?sekme=denetim URL'si ile Audit Logs'a erişemez
    if active_tab == "denetim" and session.get("role") != "admin":
        abort(403, description="Güvenlik Denetim Kayıtları (Audit Logs) yalnızca Sistem Yöneticisi (admin) rolüne açıktır.")

    conn = get_connection()
    try:
        req_sql = "SELECT * FROM requests WHERE 1=1"
        req_params: list[str] = []
        if status_filter in REQUEST_STATUSES:
            req_sql += " AND status = ?"
            req_params.append(status_filter)
        else:
            status_filter = ""
        req_sql += " ORDER BY updated_at DESC, id DESC;"

        requests_list = conn.execute(req_sql, req_params).fetchall()
        announcements_list = conn.execute(
            "SELECT * FROM announcements ORDER BY created_at DESC, id DESC LIMIT 15;"
        ).fetchall()

        # İstatistik sekmesi için GROUP BY tabanlı mahalle, kategori ve çözüm oranı analizleri
        total_req_count = conn.execute("SELECT COUNT(*) FROM requests;").fetchone()[0]
        solved_req_count = conn.execute(
            "SELECT COUNT(*) FROM requests WHERE status = 'Çözüldü';"
        ).fetchone()[0]
        in_progress_count = conn.execute(
            "SELECT COUNT(*) FROM requests WHERE status = 'İnceleniyor';"
        ).fetchone()[0]
        received_count = conn.execute(
            "SELECT COUNT(*) FROM requests WHERE status = 'Alındı';"
        ).fetchone()[0]
        resolution_rate = round((solved_req_count / total_req_count) * 100, 1) if total_req_count else 0.0

        neighborhood_stats_rows = conn.execute(
            """
            SELECT neighborhood,
                   COUNT(*) AS total_count,
                   SUM(CASE WHEN status = 'Çözüldü' THEN 1 ELSE 0 END) AS solved_count
            FROM requests
            GROUP BY neighborhood
            ORDER BY total_count DESC, neighborhood ASC;
            """
        ).fetchall()
        max_neighborhood_count = max(
            (row["total_count"] for row in neighborhood_stats_rows), default=1
        )
        neighborhood_stats = [
            {
                "label": row["neighborhood"],
                "total": row["total_count"],
                "solved": row["solved_count"] or 0,
                "bar_width": max(18, int((row["total_count"] / max_neighborhood_count) * 340)),
            }
            for row in neighborhood_stats_rows
        ]

        category_stats_rows = conn.execute(
            """
            SELECT category,
                   COUNT(*) AS total_count,
                   SUM(CASE WHEN status = 'Çözüldü' THEN 1 ELSE 0 END) AS solved_count
            FROM requests
            GROUP BY category
            ORDER BY total_count DESC, category ASC;
            """
        ).fetchall()
        max_category_count = max(
            (row["total_count"] for row in category_stats_rows), default=1
        )
        category_stats = [
            {
                "label": row["category"],
                "total": row["total_count"],
                "solved": row["solved_count"] or 0,
                "bar_width": max(18, int((row["total_count"] / max_category_count) * 340)),
            }
            for row in category_stats_rows
        ]

        panel_summary = {
            "total": total_req_count,
            "solved": solved_req_count,
            "in_progress": in_progress_count,
            "received": received_count,
            "resolution_rate": resolution_rate,
        }

        audit_logs = []
        if session.get("role") == "admin":
            audit_logs = conn.execute(
                "SELECT * FROM audit_logs ORDER BY id DESC LIMIT 50;"
            ).fetchall()
    finally:
        conn.close()

    return render_template(
        "admin_panel.html",
        requests_list=requests_list,
        announcements_list=announcements_list,
        audit_logs=audit_logs,
        statuses=REQUEST_STATUSES,
        announcement_categories=ANNOUNCEMENT_CATEGORIES,
        status_filter=status_filter,
        active_tab=active_tab,
        panel_summary=panel_summary,
        neighborhood_stats=neighborhood_stats,
        category_stats=category_stats,
    )


@app.route("/panel/disa-aktar/csv")
@login_required
def export_requests_csv():
    """
    Tüm vatandaş taleplerini Excel uyumlu UTF-8 BOM (\\ufeff) formatında CSV olarak dışa aktarır.
    Her hücre CSV Injection saldırılarına karşı `sanitize_csv_cell()` ile temizlenir ve
    işlem `audit_logs` tablosuna `CSV_EXPORT` olarak kaydedilir.
    """
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT tracking_code, citizen_name, citizen_phone, neighborhood,
                   category, subject, description, status, response_note,
                   updated_by, photo_filename, created_at, updated_at
            FROM requests
            ORDER BY created_at DESC, id DESC;
            """
        ).fetchall()

        output = io.StringIO()
        # Excel'in Türkçe karakterleri (ğ, ş, ı, İ, ö, ü, ç) bozmadan açması için UTF-8 BOM eklenir
        output.write("\ufeff")
        writer = csv.writer(output, lineterminator="\r\n")
        writer.writerow(
            [
                "Takip Kodu",
                "Vatandaş Ad Soyad",
                "Telefon",
                "Mahalle",
                "Kategori",
                "Konu",
                "Açıklama",
                "Durum",
                "Belediye Yanıtı",
                "Güncelleyen",
                "Saha Fotoğrafı",
                "Oluşturma Tarihi",
                "Güncelleme Tarihi",
            ]
        )
        for row in rows:
            writer.writerow(
                [
                    sanitize_csv_cell(row["tracking_code"]),
                    sanitize_csv_cell(row["citizen_name"]),
                    sanitize_csv_cell(row["citizen_phone"]),
                    sanitize_csv_cell(row["neighborhood"]),
                    sanitize_csv_cell(row["category"]),
                    sanitize_csv_cell(row["subject"]),
                    sanitize_csv_cell(row["description"]),
                    sanitize_csv_cell(row["status"]),
                    sanitize_csv_cell(row["response_note"]),
                    sanitize_csv_cell(row["updated_by"]),
                    sanitize_csv_cell(row["photo_filename"]),
                    sanitize_csv_cell(row["created_at"]),
                    sanitize_csv_cell(row["updated_at"]),
                ]
            )

        log_audit_event(
            conn,
            session.get("username", "unknown"),
            session.get("role", "personel"),
            "CSV_EXPORT",
            "requests.csv",
            f"{len(rows)} adet vatandaş talebi CSV olarak dışa aktarıldı.",
        )
        conn.commit()
    finally:
        conn.close()

    filename = f"batman_belediyesi_talepler_{datetime.now().strftime('%Y%m%d')}.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.route("/panel/talep-guncelle/<int:req_id>", methods=["POST"])
@login_required
def update_request(req_id: int):
    """Vatandaş talebinin durumunu ve belediye yanıtını günceller ve denetim kaydı oluşturur."""
    validate_csrf()

    new_status = request.form.get("status", "").strip()
    response_note = request.form.get("response_note", "").strip()

    if new_status not in REQUEST_STATUSES:
        flash("Geçersiz talep durumu seçildi.", "danger")
        return redirect(url_for("panel"))

    if len(response_note) < 5:
        flash("Belediye yanıt notu en az 5 karakter olmalıdır.", "danger")
        return redirect(url_for("panel"))

    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT tracking_code, status FROM requests WHERE id = ?;",
            (req_id,),
        ).fetchone()

        if not existing:
            flash("Güncellenmek istenen talep bulunamadı.", "warning")
            return redirect(url_for("panel"))

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn.execute(
            """
            UPDATE requests
            SET status = ?, response_note = ?, updated_by = ?, updated_at = ?
            WHERE id = ?;
            """,
            (new_status, response_note, session.get("full_name", "Personel"), now_str, req_id),
        )
        log_audit_event(
            conn,
            session.get("username", "unknown"),
            session.get("role", "personel"),
            "REQUEST_STATUS_UPDATE",
            existing["tracking_code"],
            f"Durum '{existing['status']}' -> '{new_status}' olarak güncellendi.",
        )
        conn.commit()
        flash(f"{existing['tracking_code']} numaralı talep güncellendi.", "success")
    finally:
        conn.close()

    return redirect(url_for("panel"))


@app.route("/panel/duyuru-ekle", methods=["POST"])
@login_required
def add_announcement():
    """Yeni kurumsal duyuru/ihale/etkinlik/acil bildirimi yayınlar ve audit log kaydeder."""
    validate_csrf()

    title = request.form.get("title", "").strip()
    category = request.form.get("category", "").strip()
    summary = request.form.get("summary", "").strip()
    content = request.form.get("content", "").strip()

    if category not in ANNOUNCEMENT_CATEGORIES:
        flash("Geçersiz duyuru kategorisi.", "danger")
        return redirect(url_for("panel", sekme="duyurular"))

    if len(title) < 5 or len(summary) < 10 or len(content) < 15:
        flash("Başlık, özet ve içerik alanlarını eksiksiz doldurunuz.", "danger")
        return redirect(url_for("panel", sekme="duyurular"))

    conn = get_connection()
    try:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        cursor = conn.execute(
            """
            INSERT INTO announcements (title, category, summary, content, published_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (title, category, summary, content, session.get("full_name", "Personel"), now_str),
        )
        new_id = cursor.lastrowid
        log_audit_event(
            conn,
            session.get("username", "unknown"),
            session.get("role", "personel"),
            "ANNOUNCEMENT_CREATE",
            f"{category} #{new_id}",
            f"Yeni yayın: {title}",
        )
        conn.commit()
        flash("Yeni duyuru/ilan portalda başarıyla yayınlandı.", "success")
    finally:
        conn.close()

    return redirect(url_for("panel", sekme="duyurular"))


if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=False)
