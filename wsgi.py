"""
Batman Belediyesi Yalın Kurumsal Web Portalı — Production WSGI Giriş Noktası
Sorumlu: Ali Eren Kocaman (Takım Lideri, Proje Planlama ve Canlı Yayın [PaaS/Render] Koordinatörü)

Render.com veya Linux sunucuda Gunicorn tarafından çalıştırılır:
    gunicorn wsgi:app
    gunicorn -w 2 -b 127.0.0.1:5050 wsgi:app
"""

from database import init_db

# Gunicorn / Render.com açılışında belediye.db yoksa tablolar ve demo verileri otomatik oluşturulur
init_db()

from app import app  # noqa: E402

if __name__ == "__main__":
    app.run()
