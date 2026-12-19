"""
Batman Belediyesi Yalın Kurumsal Web Portalı — Otomatik SQLite Çevrimiçi Yedekleme Betiği
Sorumlu: Elif İşcan (Sistem Çözümleme, Veritabanı Mimarisi ve Yedekleme Sorumlusu)

Özellikler:
- `sqlite3.Connection.backup()` kullanarak aktif uygulama çalışırken kilitleme/bozulma
  olmadan tutarlı çevrimiçi (online) veritabanı yedeği alır.
- Yedekleri `backups/belediye_YYYYMMDD_HHMMSS.db` biçiminde saklar.
- Otomatik rotasyon politikası: En son 7 yedeği korur, daha eski yedekleri temizler.

Kullanım:
    python scripts/backup_db.py

Linux Cron örneği (Her gün 23:59):
    59 23 * * * /opt/batman-belediyesi-ym-projesi/venv/bin/python /opt/batman-belediyesi-ym-projesi/scripts/backup_db.py
"""

import glob
import os
import sqlite3
import sys
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "belediye.db")
DEFAULT_BACKUP_DIR = os.path.join(PROJECT_ROOT, "backups")
KEEP_LATEST_COUNT = 7


def run_backup(
    db_path: str = DEFAULT_DB_PATH,
    backup_dir: str = DEFAULT_BACKUP_DIR,
    keep_count: int = KEEP_LATEST_COUNT,
) -> tuple[str, list[str]]:
    """
    SQLite çevrimiçi yedekleme işlemini yürütür ve rotasyon temizliği yapar.
    Dönüş: (oluşturulan_yedek_yolu, silinen_eski_yedekler_listesi)
    """
    if not os.path.isfile(db_path):
        raise FileNotFoundError(f"Kaynak veritabanı bulunamadı: {db_path}")

    os.makedirs(backup_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_filename = f"belediye_{timestamp}.db"
    backup_path = os.path.join(backup_dir, backup_filename)

    src_conn = sqlite3.connect(db_path)
    dst_conn = sqlite3.connect(backup_path)
    try:
        with dst_conn:
            src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    # Rotasyon: En son `keep_count` yedeği koru, eskileri sil
    pattern = os.path.join(backup_dir, "belediye_*.db")
    all_backups = sorted(glob.glob(pattern), key=os.path.getmtime, reverse=True)
    removed_files: list[str] = []

    for old_file in all_backups[keep_count:]:
        try:
            os.remove(old_file)
            removed_files.append(old_file)
        except OSError as err:
            print(f"[UYARI] Eski yedek silinemedi ({old_file}): {err}", file=sys.stderr)

    return backup_path, removed_files


def main() -> int:
    try:
        backup_path, removed = run_backup()
        size_kb = os.path.getsize(backup_path) / 1024
        print(f"[BASARILI] Veritabani yedegi alindi: {backup_path} ({size_kb:.1f} KB)")
        if removed:
            print(f"[ROTASYON] {len(removed)} adet eski yedek temizlendi (son {KEEP_LATEST_COUNT} yedek korunuyor).")
        else:
            existing = glob.glob(os.path.join(DEFAULT_BACKUP_DIR, "belediye_*.db"))
            print(f"[ROTASYON] Mevcut yedek sayisi: {len(existing)} / {KEEP_LATEST_COUNT} (temizleme gerekmedi).")
        return 0
    except Exception as exc:
        print(f"[HATA] Yedekleme basarisiz: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
