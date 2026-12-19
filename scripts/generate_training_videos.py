"""
Batman Belediyesi Yalın Kurumsal Web Portalı — 1080p Sesli Kod Eğitim Videosu Üretici
Sorumlu: Ekip Ortak Eğitim Altyapısı

Her ekip üyesi için projenin GERÇEK kaynak dosyalarından birebir satır numaralı
kod kesitlerini ekrandaki koyu VS Code paneline çizen, sağ tarafta açıklamalar
ve jüri soru-cevap kutularını sunan, edge-tts Türkçe seslendirmeli 1920x1080
MP4 eğitim videoları üretir.

Çıktılar (EGITIM_VIDEOLARI/):
  1. 01_Ali_Eren_Kocaman_Egitim_Videosu.mp4   (8 Sahne)
  2. 02_Elif_Iscan_Egitim_Videosu.mp4         (9 Sahne)
  3. 03_Berat_Sahinalp_Egitim_Videosu.mp4     (9 Sahne)
  4. 04_Muhammed_Sefa_Simsek_Egitim_Videosu.mp4 (10 Sahne)
"""

import asyncio
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field

import edge_tts
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(PROJECT_ROOT, "EGITIM_VIDEOLARI")
FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()

WIDTH = 1920
HEIGHT = 1080

# Kurumsal Renk Paleti
C_NAVY = (15, 42, 68)
C_NAVY_DEEP = (9, 27, 45)
C_BLUE = (29, 78, 137)
C_GOLD = (201, 158, 50)
C_GOLD_LIGHT = (255, 217, 102)
C_BG_PAGE = (241, 245, 249)
C_WHITE = (255, 255, 255)
C_TEXT = (30, 41, 59)
C_MUTED = (71, 85, 105)
C_BORDER = (203, 213, 225)

# VS Code Koyu Editör Renkleri
C_CODE_BG = (15, 23, 42)
C_CODE_TOP = (30, 41, 59)
C_CODE_GUTTER = (20, 30, 50)
C_CODE_LINENO = (100, 116, 139)
C_CODE_TEXT = (226, 232, 240)
C_CODE_HL_BG = (48, 58, 28)
C_CODE_HL_BORDER = (234, 179, 8)
C_CODE_HL_TEXT = (254, 249, 195)
C_CODE_COMMENT = (148, 163, 184)
C_CODE_KW = (125, 211, 252)

# Uyarı / Soru Kutusu Renkleri
C_AMBER_BG = (254, 243, 199)
C_AMBER_BORDER = (217, 119, 6)
C_AMBER_TEXT = (120, 53, 15)
C_GREEN_BG = (220, 252, 231)
C_GREEN_TEXT = (22, 101, 52)


def load_font(filename: str, size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        os.path.join(r"C:\Windows\Fonts", filename),
        os.path.join(r"C:\Windows\Fonts", "segoeui.ttf"),
        os.path.join(r"C:\Windows\Fonts", "arial.ttf"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


FONT_TITLE = load_font("segoeuib.ttf", 32)
FONT_SUBTITLE = load_font("segoeui.ttf", 20)
FONT_BADGE = load_font("segoeuib.ttf", 19)
FONT_CARD_H = load_font("segoeuib.ttf", 23)
FONT_BODY = load_font("segoeui.ttf", 20)
FONT_BODY_B = load_font("segoeuib.ttf", 20)
FONT_SMALL = load_font("segoeui.ttf", 17)
FONT_SMALL_B = load_font("segoeuib.ttf", 17)
FONT_CODE = load_font("consola.ttf", 17)
FONT_CODE_B = load_font("consolab.ttf", 17)
FONT_CODE_SM = load_font("consola.ttf", 15)
FONT_CODE_SM_B = load_font("consolab.ttf", 15)


@dataclass
class CodeExcerpt:
    rel_path: str
    start_line: int
    end_line: int
    highlight_lines: list[int] = field(default_factory=list)


@dataclass
class SceneSpec:
    title: str
    subtitle: str
    narration: str
    what_it_does: list[str]
    how_to_explain: str
    jury_q: str
    jury_a: str
    code_excerpts: list[CodeExcerpt] = field(default_factory=list)
    overview_cards: list[tuple[str, list[str]]] = field(default_factory=list)


@dataclass
class MemberVideoSpec:
    output_filename: str
    member_name: str
    role_title: str
    voice: str
    scenes: list[SceneSpec]


def read_real_code_lines(excerpts: list[CodeExcerpt]) -> tuple[str, list[tuple[int | None, str, bool]]]:
    """Projenin gerçek kaynak dosyalarından satır numaralı kesitleri okur."""
    header_parts = []
    combined: list[tuple[int | None, str, bool]] = []

    for idx, ex in enumerate(excerpts):
        abs_path = os.path.join(PROJECT_ROOT, ex.rel_path)
        with open(abs_path, "r", encoding="utf-8") as fh:
            all_lines = fh.read().splitlines()

        start = max(1, ex.start_line)
        end = min(len(all_lines), ex.end_line)
        header_parts.append(f"{ex.rel_path} (L{start}–L{end})")

        if idx > 0:
            combined.append((None, f"--- {ex.rel_path} (Satır {start}–{end}) ---", False))

        hl_set = set(ex.highlight_lines)
        for lineno in range(start, end + 1):
            text = all_lines[lineno - 1].replace("\t", "    ")
            combined.append((lineno, text, lineno in hl_set))

    return "  |  ".join(header_parts), combined


def wrap_text_pixels(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int
) -> list[str]:
    """Metni piksel genişliğine göre taşmadan satırlara böler."""
    words = text.split()
    if not words:
        return [""]
    lines = []
    current = words[0]
    for word in words[1:]:
        trial = current + " " + word
        bbox = draw.textbbox((0, 0), trial, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def draw_rounded_box(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int, int, int],
    fill: tuple[int, int, int],
    outline: tuple[int, int, int] | None = None,
    radius: int = 10,
    width: int = 1,
) -> None:
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def render_slide_png(
    member: MemberVideoSpec, scene: SceneSpec, scene_idx: int, total_scenes: int, out_png: str
) -> None:
    img = Image.new("RGB", (WIDTH, HEIGHT), C_BG_PAGE)
    draw = ImageDraw.Draw(img)

    # 1. Üst Kurumsal Başlık Bandı (0..112)
    draw.rectangle((0, 0, WIDTH, 106), fill=C_NAVY)
    draw.rectangle((0, 106, WIDTH, 112), fill=C_GOLD)

    draw.text((38, 16), scene.title, font=FONT_TITLE, fill=C_WHITE)
    draw.text((38, 60), f"{member.member_name}  •  {scene.subtitle}", font=FONT_SUBTITLE, fill=C_GOLD_LIGHT)

    # Sağ üst sahne rozeti
    badge_text = f"Sahne {scene_idx} / {total_scenes}"
    bb = draw.textbbox((0, 0), badge_text, font=FONT_BADGE)
    bw = (bb[2] - bb[0]) + 34
    draw_rounded_box(
        draw,
        (WIDTH - bw - 38, 28, WIDTH - 38, 76),
        fill=C_BLUE,
        outline=C_GOLD,
        radius=8,
        width=2,
    )
    draw.text((WIDTH - bw - 21, 40), badge_text, font=FONT_BADGE, fill=C_WHITE)

    # 2. Sol Panel (x=36..1068, y=132..1018)
    left_x1, left_y1, left_x2, left_y2 = 36, 132, 1068, 1018
    if scene.code_excerpts:
        file_header, code_rows = read_real_code_lines(scene.code_excerpts)
        draw_rounded_box(draw, (left_x1, left_y1, left_x2, left_y2), fill=C_CODE_BG, outline=(51, 65, 85), radius=12, width=2)
        # VS Code Başlık Çubuğu
        draw.rounded_rectangle((left_x1, left_y1, left_x2, left_y1 + 44), radius=12, fill=C_CODE_TOP)
        draw.rectangle((left_x1, left_y1 + 24, left_x2, left_y1 + 44), fill=C_CODE_TOP)
        draw.ellipse((left_x1 + 16, left_y1 + 15, left_x1 + 29, left_y1 + 28), fill=(239, 68, 68))
        draw.ellipse((left_x1 + 36, left_y1 + 15, left_x1 + 49, left_y1 + 28), fill=(245, 158, 11))
        draw.ellipse((left_x1 + 56, left_y1 + 15, left_x1 + 69, left_y1 + 28), fill=(34, 197, 94))
        draw.text((left_x1 + 88, left_y1 + 11), f"GERÇEK PROJE KODU — {file_header}", font=FONT_SMALL_B, fill=C_GOLD_LIGHT)

        # Gutter
        gutter_x2 = left_x1 + 66
        draw.rectangle((left_x1 + 2, left_y1 + 44, gutter_x2, left_y2 - 2), fill=C_CODE_GUTTER)

        # Dinamik font seçimi (çok satır varsa 15px, değilse 17px)
        n_rows = len(code_rows)
        if n_rows > 34:
            c_font, c_font_b, line_h, max_chars = FONT_CODE_SM, FONT_CODE_SM_B, 21, 95
        elif n_rows > 28:
            c_font, c_font_b, line_h, max_chars = FONT_CODE_SM, FONT_CODE_SM_B, 24, 95
        else:
            c_font, c_font_b, line_h, max_chars = FONT_CODE, FONT_CODE_B, 26, 86

        y_cur = left_y1 + 54
        for lineno, text, is_hl in code_rows:
            if y_cur + line_h > left_y2 - 8:
                break
            display_txt = text if len(text) <= max_chars else (text[: max_chars - 3] + "...")
            if lineno is None:
                draw.rectangle((left_x1 + 2, y_cur - 1, left_x2 - 2, y_cur + line_h - 3), fill=(30, 41, 59))
                draw.text((gutter_x2 + 12, y_cur + 2), display_txt, font=c_font_b, fill=C_GOLD_LIGHT)
                y_cur += line_h
                continue

            if is_hl:
                draw.rectangle((left_x1 + 2, y_cur - 2, left_x2 - 2, y_cur + line_h - 3), fill=C_CODE_HL_BG)
                draw.rectangle((left_x1 + 2, y_cur - 2, left_x1 + 7, y_cur + line_h - 3), fill=C_CODE_HL_BORDER)

            ln_str = f"{lineno:>4}"
            draw.text((left_x1 + 12, y_cur + 1), ln_str, font=c_font, fill=C_GOLD_LIGHT if is_hl else C_CODE_LINENO)

            stripped = display_txt.lstrip()
            if is_hl:
                t_color = C_CODE_HL_TEXT
                use_font = c_font_b
            elif stripped.startswith("#") or stripped.startswith("<!--") or stripped.startswith("/*"):
                t_color = C_CODE_COMMENT
                use_font = c_font
            elif stripped.startswith(("def ", "class ", "@app.", "if ", "elif ", "else:", "return ", "for ", "try:", "finally:")):
                t_color = C_CODE_KW
                use_font = c_font_b
            else:
                t_color = C_CODE_TEXT
                use_font = c_font

            draw.text((gutter_x2 + 12, y_cur + 1), display_txt, font=use_font, fill=t_color)
            y_cur += line_h
    else:
        # Kavramsal / Yönetim / Demo / Soru-Cevap Sol Paneli
        draw_rounded_box(draw, (left_x1, left_y1, left_x2, left_y2), fill=C_WHITE, outline=C_BORDER, radius=12, width=2)
        draw.rectangle((left_x1, left_y1, left_x2, left_y1 + 8), fill=C_NAVY)

        y_cur = left_y1 + 26
        card_inner_w = (left_x2 - left_x1) - 56
        for c_idx, (c_title, c_bullets) in enumerate(scene.overview_cards):
            # Kart başlık kutusu
            accent = C_NAVY if c_idx % 2 == 0 else C_BLUE
            draw_rounded_box(
                draw,
                (left_x1 + 24, y_cur, left_x2 - 24, y_cur + 40),
                fill=(238, 243, 249),
                outline=C_BORDER,
                radius=6,
            )
            draw.rectangle((left_x1 + 24, y_cur, left_x1 + 31, y_cur + 40), fill=accent)
            draw.text((left_x1 + 42, y_cur + 8), c_title, font=FONT_CARD_H, fill=C_NAVY)
            y_cur += 50

            for b in c_bullets:
                wrapped = wrap_text_pixels(draw, f"•  {b}", FONT_BODY, card_inner_w - 16)
                for w_idx, wline in enumerate(wrapped):
                    if y_cur > left_y2 - 28:
                        break
                    x_off = left_x1 + 34 if w_idx == 0 else left_x1 + 54
                    draw.text((x_off, y_cur), wline, font=FONT_BODY, fill=C_TEXT)
                    y_cur += 28
                y_cur += 6
            y_cur += 12

    # 3. Sağ Panel (x=1092..1884, y=132..1018) — 3 Yapılandırılmış Eğitim Kartı
    rx1, rx2 = 1092, 1884
    r_inner_w = (rx2 - rx1) - 44

    # Kart 1: Bu Kod / Bölüm Ne İşe Yarıyor? (y=132..526)
    c1_y1, c1_y2 = 132, 526
    draw_rounded_box(draw, (rx1, c1_y1, rx2, c1_y2), fill=C_WHITE, outline=C_BORDER, radius=12, width=2)
    draw.rectangle((rx1, c1_y1, rx2, c1_y1 + 7), fill=C_NAVY)
    c1_heading = "Bu Kod Ne İşe Yarıyor?" if scene.code_excerpts else "Bu Bölümde Neleri Vurgulayacaksın?"
    draw.text((rx1 + 22, c1_y1 + 18), c1_heading, font=FONT_CARD_H, fill=C_NAVY)

    y_r = c1_y1 + 56
    for item in scene.what_it_does:
        wrapped = wrap_text_pixels(draw, f"▸  {item}", FONT_BODY, r_inner_w)
        for w_idx, line in enumerate(wrapped):
            if y_r > c1_y2 - 26:
                break
            draw.text((rx1 + (22 if w_idx == 0 else 42), y_r), line, font=FONT_BODY, fill=C_TEXT)
            y_r += 27
        y_r += 8

    # Kart 2: Hocaya Nasıl Anlatacaksın? (y=544..756)
    c2_y1, c2_y2 = 544, 756
    draw_rounded_box(draw, (rx1, c2_y1, rx2, c2_y2), fill=(240, 249, 255), outline=(147, 197, 253), radius=12, width=2)
    draw.rectangle((rx1, c2_y1, rx2, c2_y1 + 7), fill=C_BLUE)
    draw.text((rx1 + 22, c2_y1 + 16), "Hocaya Nasıl Anlatacaksın?", font=FONT_CARD_H, fill=C_BLUE)

    y_r = c2_y1 + 52
    for line in wrap_text_pixels(draw, scene.how_to_explain, FONT_BODY, r_inner_w):
        if y_r > c2_y2 - 22:
            break
        draw.text((rx1 + 22, y_r), line, font=FONT_BODY, fill=C_TEXT)
        y_r += 27

    # Kart 3: Hoca Şunu Sorarsa Cevabın (y=774..1018)
    c3_y1, c3_y2 = 774, 1018
    draw_rounded_box(draw, (rx1, c3_y1, rx2, c3_y2), fill=C_AMBER_BG, outline=C_AMBER_BORDER, radius=12, width=2)
    draw.rectangle((rx1, c3_y1, rx2, c3_y1 + 7), fill=C_AMBER_BORDER)
    draw.text((rx1 + 22, c3_y1 + 16), "Hoca Şunu Sorarsa Cevabın:", font=FONT_CARD_H, fill=C_AMBER_TEXT)

    y_r = c3_y1 + 50
    for line in wrap_text_pixels(draw, f"Soru: {scene.jury_q}", FONT_SMALL_B, r_inner_w):
        if y_r > c3_y2 - 22:
            break
        draw.text((rx1 + 22, y_r), line, font=FONT_SMALL_B, fill=C_AMBER_TEXT)
        y_r += 24
    y_r += 6
    for line in wrap_text_pixels(draw, f"Cevap: {scene.jury_a}", FONT_SMALL, r_inner_w):
        if y_r > c3_y2 - 18:
            break
        draw.text((rx1 + 22, y_r), line, font=FONT_SMALL, fill=C_TEXT)
        y_r += 24

    # 4. Alt Bilgi Şeridi (1036..1080)
    draw.rectangle((0, 1036, WIDTH, HEIGHT), fill=C_NAVY_DEEP)
    draw.text(
        (38, 1048),
        f"Batman Belediyesi Yalın Kurumsal Web Portalı  •  {member.role_title}",
        font=FONT_SMALL,
        fill=(203, 213, 225),
    )
    draw.text(
        (WIDTH - 510, 1048),
        "Canlı Demo: https://batman-belediyesi-portal.onrender.com",
        font=FONT_SMALL_B,
        fill=C_GOLD_LIGHT,
    )

    img.save(out_png, format="PNG", optimize=True)


async def synthesize_mp3(text: str, voice: str, out_mp3: str) -> None:
    communicate = edge_tts.Communicate(text=text, voice=voice, rate="-3%")
    await communicate.save(out_mp3)


def probe_duration_seconds(media_path: str) -> float:
    proc = subprocess.run(
        [FFMPEG_EXE, "-i", media_path],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
    if not m:
        return 0.0
    hours, mins, secs = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return hours * 3600 + mins * 60 + secs


def build_member_video(spec: MemberVideoSpec) -> tuple[str, int, float, float]:
    os.makedirs(OUT_DIR, exist_ok=True)
    final_mp4 = os.path.join(OUT_DIR, spec.output_filename)
    total_scenes = len(spec.scenes)
    temp_dir = tempfile.mkdtemp(prefix="btm_vid_")

    try:
        segment_paths: list[str] = []
        for idx, scene in enumerate(spec.scenes, 1):
            png_path = os.path.join(temp_dir, f"slide_{idx:02d}.png")
            mp3_path = os.path.join(temp_dir, f"audio_{idx:02d}.mp3")
            seg_path = os.path.join(temp_dir, f"seg_{idx:02d}.mp4")

            render_slide_png(spec, scene, idx, total_scenes, png_path)
            asyncio.run(synthesize_mp3(scene.narration, spec.voice, mp3_path))

            # Her sahnenin sonuna 0.6 sn sakin geçiş sessizliği ekleyerek keskin 1080p MP4 üret
            cmd = [
                FFMPEG_EXE,
                "-y",
                "-loop", "1",
                "-framerate", "15",
                "-i", png_path,
                "-i", mp3_path,
                "-af", "apad=pad_dur=0.6",
                "-c:v", "libx264",
                "-tune", "stillimage",
                "-pix_fmt", "yuv420p",
                "-r", "15",
                "-c:a", "aac",
                "-b:a", "128k",
                "-shortest",
                seg_path,
            ]
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if res.returncode != 0:
                raise RuntimeError(f"FFmpeg sahne hatası ({spec.member_name} S{idx}): {res.stderr.decode('utf-8', 'ignore')[-400:]}")
            segment_paths.append(seg_path)
            print(f"  [{spec.member_name}] Sahne {idx}/{total_scenes} hazırlandı.", flush=True)

        concat_txt = os.path.join(temp_dir, "concat.txt")
        with open(concat_txt, "w", encoding="utf-8") as fh:
            for sp in segment_paths:
                escaped = sp.replace("\\", "/").replace("'", "'\\''")
                fh.write(f"file '{escaped}'\n")

        concat_cmd = [
            FFMPEG_EXE,
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", concat_txt,
            "-c", "copy",
            "-movflags", "+faststart",
            final_mp4,
        ]
        res = subprocess.run(concat_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if res.returncode != 0:
            raise RuntimeError(f"FFmpeg birleştirme hatası ({spec.member_name}): {res.stderr.decode('utf-8', 'ignore')[-400:]}")

        duration_sec = probe_duration_seconds(final_mp4)
        size_mb = os.path.getsize(final_mp4) / (1024 * 1024)
        return final_mp4, total_scenes, duration_sec, size_mb
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def get_all_video_specs() -> list[MemberVideoSpec]:
    # =========================================================================
    # 1. ALİ EREN KOCAMAN (8 Sahne — Yönetim, Planlama, Sözleşme & Render)
    # =========================================================================
    ali_spec = MemberVideoSpec(
        output_filename="01_Ali_Eren_Kocaman_Egitim_Videosu.mp4",
        member_name="Ali Eren Kocaman",
        role_title="Takım Lideri, Planlama, Bütçe/Risk, Sözleşme & Canlı Yayın (Render)",
        voice="tr-TR-AhmetNeural",
        scenes=[
            SceneSpec(
                title="1. Rolün, Sorumlulukların ve Sunum Akışın",
                subtitle="Takım Lideri Yol Haritası — Neden Yönetim & Yayın Sende?",
                overview_cards=[
                    ("Yeni Görev Dağılımındaki Net Rolün", [
                        "Takım Lideri, Proje Planlama, Süreç, Bütçe ve Risk Yönetimi koordinatörüsün.",
                        "Akademik formalite şerhli 9 maddelik Yazılım Geliştirme Sözleşmesinin sorumlusuyuz.",
                        "Canlı yayın (Render PaaS Blueprint: render.yaml, wsgi.py), akademik uyarı bandı ve robots.txt politikası sende.",
                        "Ağır backend güvenliği Muhammed Sefa'da, veritabanı ve temel rotalar Elif'te, arayüz/SVG/CSV Berat'ta."
                    ]),
                    ("Final Sunumundaki Konuşma Sıran (Slayt 1–4 ve 11–12)", [
                        "Açılışta Slayt 1, 2, 3 ve 4'ü anlatıp sözü Elif'e devrediyorsun.",
                        "Elif (SRS/DB), Berat (Arayüz/SVG/CSV) ve Sefa (Güvenlik/21 Test) bitirince Slayt 11 ve 12 için tekrar sahneye geliyorsun.",
                        "Canlı demoyu Render linki üzerinden açıp kapanışı ve jüri soru-cevap yönlendirmesini yapıyorsun."
                    ]),
                ],
                what_it_does=[
                    "Hocanın gözünde takım lideri, projenin büyük resmine, takvimine, bütçesine ve canlı yayınına hakim olan kişidir.",
                    "Ağır kodları ekip arkadaşların savunurken sen sadece kendi 2 hafif yapılandırma dosyanı (base.html uyarı bandı + robots.txt ve wsgi.py + render.yaml) bileceksin.",
                    "Soru geldiğinde kendi alanını net yanıtlayıp ağır kod sorularını doğru ekip arkadaşına paslaman liderlik puanı kazandırır."
                ],
                how_to_explain="Merhaba hocam, ben Ali Eren Kocaman, takım lideriyim. Projemizin planlama, bütçe, risk, sözleşme ve Render canlı yayın süreçlerini yönettim; bugün açılışı ve canlı demo kapanışını ben gerçekleştireceğim.",
                jury_q="Takım lideri olarak kodun hangi kısmına doğrudan dokundun?",
                jury_a="Canlı yayın güvenliği için base.html uyarı bandı, /robots.txt rotası, wsgi.py giriş noktası ve render.yaml Blueprint yapılandırmasını hazırladım; ağır modülleri ekip içinde net sınırlarla paylaştırdık.",
                narration=(
                    "Merhaba Ali Eren. Bu kişisel eğitim videosunda, final sunumunda ve jüri savunmasında tam olarak "
                    "neleri anlatacağını adım adım ve hiç ezber yapmadan öğreneceksin. Öncelikle yeni görev dağılımındaki "
                    "konumunu çok net oturtalım. Sen bu projenin takım lideri, proje planlama, süreç, bütçe, risk yönetimi, "
                    "sözleşme ve Render canlı yayın koordinatörüsün. Ağır güvenlik kodları Muhammed Sefa'da, veritabanı ve "
                    "temel rotalar Elif'te, arayüz ile SVG grafikler ise Berat'ta. Senin kod tarafındaki sorumluluğun çok "
                    "hafif, net ve kolayca savunulabilir iki noktadan ibaret: Birincisi canlı yayın etik koruması olan "
                    "akademik uyarı bandı ve robots nokta txt rotası; ikincisi ise Render canlı yayınını ayağa kaldıran "
                    "wsgi nokta py ve render nokta yaml dosyaları. Sunumda açılışı Slayt 1, 2, 3 ve 4 ile sen yapacaksın, "
                    "sonra sözü Elif'e bırakacaksın. Tüm ekip bitirince Slayt 11 ve 12'de tekrar söz alıp canlı yayını "
                    "ve kapanışı yöneteceksin."
                ),
            ),
            SceneSpec(
                title="2. Problem, Yalın Yaklaşım ve Hibrit Yaşam Döngüsü",
                subtitle="Slayt 2 ve Slayt 3 — Neden Bu Mimari ve Neden Bu Süreç?",
                overview_cards=[
                    ("Belediye Portallarında Tespit Edilen 3 Temel Sorun", [
                        "Ağır CMS ve dış CDN yükü yüzünden düşük bant genişliğinde geç açılma ve bakım zorluğu.",
                        "Vatandaş talep formlarında zorunlu üyelik ve karmaşık adımların erişimi zorlaştırması.",
                        "Başvuru sonrası hangi müdürlükte hangi aşamada olunduğunun şeffaf izlenememesi."
                    ]),
                    ("Artımlı + Çevik (Incremental & Agile) Hibrit Yaşam Döngüsü", [
                        "Kamu güvenliği ve veritabanı şeması baştan net olmalı -> Planlı analiz & SRS.",
                        "Dönem 2 teslime bölündüğü için geliştirme 2 haftalık artımlı sprintlere ayrıldı.",
                        "İlk 7 hafta: Çekirdek prototip (İlk Yarı). 8–14. hafta: Fotoğraf, SVG, CSV, 21 test ve Render yayını (Final).",
                        "6 yaşam döngüsü adımının tamamı %100 tamamlandı ve 3 yazılı gözden geçirme tutanağıyla belgelendi."
                    ]),
                ],
                what_it_does=[
                    "Yalın yığın (Python 3 + Flask + dahili SQLite3 + Saf HTML5/CSS3) sayesinde internet kesilse bile laboratuvarda sıfır hatayla çalışır.",
                    "Harici ORM veya ağır framework gizlemediğimiz için her güvenlik kuralı satır bazında denetlenebilir.",
                    "4 kişilik rol dağılımında çakışma olmaması için herkesin dosya sınırı baştan netleştirildi."
                ],
                how_to_explain="Kamu sistemlerinde gereksinim ve güvenlik baştan net olmalı ama erken çalışan ürün de şart; bu yüzden Artımlı ve Çevik hibrit modelle 14 haftada iki eksiksiz teslim ürettik.",
                jury_q="Neden Şelale (Waterfall) yerine Artımlı ve Çevik hibrit modeli seçtiniz?",
                jury_a="Şelale modelinde çalışan yazılım ancak dönemin en sonunda görülür; biz ilk yarıda çalışan çekirdek prototipi teslim edip ikinci yarıda geri bildirimlerle fotoğraf, SVG, CSV ve testleri güvenle ekledik.",
                narration=(
                    "Şimdi Slayt 2 ve Slayt 3'te anlatacağın hikayeye bakalım. Jüriye projemizin neden var olduğunu çok "
                    "sade bir dille anlatacaksın. Mevcut belediye sitelerinde üç temel problem gözlemledik: Birincisi ağır "
                    "içerik yönetim sistemleri ve harici kütüphaneler yüzünden yavaş açılma. İkincisi vatandaşın basit bir "
                    "kaldırım arızası bildirmek için bile uzun üyelik süreçlerine zorlanması. Üçüncüsü ise yapılan başvurunun "
                    "sonucunun şeffaf takip edilememesi. Biz buna karşılık sıfır CDN ve sıfır ağır ORM ile Python, Flask, "
                    "dahili SQLite ve saf HTML CSS yalın mimarisini kurduk. Yaşam döngüsü olarak da Artımlı ve Çevik hibrit "
                    "modeli benimsedik. Çünkü kamu projelerinde SRS ve güvenlik tasarımı baştan sağlam olmalı, öte yandan "
                    "iki dönem teslimi olduğu için geliştirmeyi 2 haftalık çalışan artımlara böldük. Böylece ilk 7 haftada "
                    "çekirdek prototipi, ikinci 7 haftada ise tüm ileri modülleri, 21 testi ve canlı yayını tamamlayarak "
                    "6 yaşam döngüsü adımının tamamını bitirdik."
                ),
            ),
            SceneSpec(
                title="3. Bütçe (132.000 TL), Risk ve Formalite Sözleşme",
                subtitle="Slayt 4 ve 07_Yazilim_Gelistirme_ve_Ekip_Sozlesmesi.html",
                overview_cards=[
                    ("560 Adam-Saat / 132.000 TL Bütçe Hesabı (Lisans: 0 TL)", [
                        "İnsan Kaynağı: 4 mühendis × 14 hafta × 10 saat = 560 adam-saat (≈ 3,5 adam-ay) × 220 TL = 123.200 TL.",
                        "Yazılım Lisansı: Python, Flask, SQLite, Gunicorn, Render Free -> 0 TL (tamamen açık kaynak).",
                        "Donanım Amortismanı (4 bilgisayar, 3,5 ay): 7.200 TL | Test ve Dokümantasyon: 1.600 TL.",
                        "Toplam Temsili Mühendislik Bütçesi: 132.000 TL (planlanan ve gerçekleşen %100 uyumlu)."
                    ]),
                    ("Kapatılan 5 Risk ve Formalite Şerhli Sözleşme (9 Madde)", [
                        "R-01 SQLi/XSS/CSV, R-02 Sahte dosya (Magic-Byte), R-03 CDN kesintisi, R-04 ProxyFix, R-05 Resmi site karışması -> Hepsi kapalı.",
                        "Sözleşmenin EN ÜSTÜNDE ve EN ALTINDA açık akademik formalite bildirimi bulunur (hukuki/mali bağlayıcılık yok).",
                        "Madde 8'de kriz yönetimi: 48 saati aşan gecikmede en yakın modül sorumlusu çapraz destek verir."
                    ]),
                ],
                what_it_does=[
                    "Yazılım mühendisliğinde yalnızca kod yazmak değil, maliyet kestirimi, risk azaltma ve sözleşme disiplini de zorunludur.",
                    "Açık kaynak yığın seçimiyle kamu kurumunu lisans maliyetinden kurtardığımızı rakamla kanıtlıyoruz.",
                    "Formalite şerhi sayesinde hem ders gerekliliği olan sözleşme örneği sunuluyor hem de resmi Batman Belediyesi ile hukuki bir iddia oluşturulmamış oluyor."
                ],
                how_to_explain="560 adam-saat emeği ve 0 TL açık kaynak lisans avantajıyla 132.000 TL temsili bütçe hesapladık; tüm kapsamı, SLA sürelerini ve 48 saatlik kriz kuralını formalite şerhli 9 maddelik sözleşmeye bağladık.",
                jury_q="Sözleşme belgesinde gerçek Batman Belediyesi yazıyor, bunun hukuki sorumluluğu yok mu?",
                jury_a="Hayır hocam; sözleşmenin hem 1. sayfasının en üstünde hem de imza bloğunun hemen altında kalın çerçeveli Akademik Formalite Bildirimi bulunuyor. Tamamen ders içi simülasyon amaçlıdır.",
                narration=(
                    "Slayt 4'te proje yönetimi profesyonelliğimizi göstereceksin. Hoca bütçeyi nasıl çıkardınız diye "
                    "sorarsa şu hesabı tek nefeste söyle: Dört mühendis adayı, on dört hafta boyunca haftada ortalama "
                    "on saat çalıştı; bu da toplam beş yüz altmış adam saat, yani yaklaşık üç buçuk adam ay eder. "
                    "Saatlik iki yüz yirmi liradan yüz yirmi üç bin iki yüz lira iş gücü, yedi bin iki yüz lira donanım "
                    "amortismanı ve bin altı yüz lira dokümantasyon gideriyle toplam yüz otuz iki bin lira temsili bütçe "
                    "hesapladık. Python, Flask, SQLite ve Render ücretsiz katmanı sayesinde yazılım lisans maliyetimiz "
                    "sıfır liradır. Risk tablomuzdaki beş büyük riskin tamamını ikinci yarıda kapattık. Ayrıca teslim "
                    "paketimize dokuz maddelik Yazılım Geliştirme ve Ekip Sözleşmesi ekledik. Bu belgenin hem en tepesinde "
                    "hem en altında kırmızı ve amber çerçeveli Akademik Formalite Bildirimi var; yani tamamen eğitim amaçlı "
                    "bir simülasyon olup hiçbir gerçek hukuki ya da mali bağlayıcılığı olmadığını açıkça vurguladık."
                ),
            ),
            SceneSpec(
                title="4. Kod İnceleme 1: Akademik Uyarı Bandı ve /robots.txt",
                subtitle="templates/base.html (L4–L19) & app.py (L394–L398)",
                code_excerpts=[
                    CodeExcerpt("templates/base.html", 4, 19, highlight_lines=[6, 12, 14]),
                    CodeExcerpt("app.py", 394, 398, highlight_lines=[394, 397]),
                ],
                what_it_does=[
                    "base.html 6. satırdaki <meta name='robots' content='noindex, nofollow'> etiketi Google ve diğer botlara bu sayfayı arama sonuçlarına ekleme talimatı verir.",
                    "base.html 12–16. satırlar her sayfanın EN ÜSTÜNDE sabit amber renkli Akademik Dönem Projesi Demosu bandını gösterir.",
                    "app.py 394–398. satırlardaki /robots.txt rotası text/plain olarak Disallow: / döndürerek tüm siteyi botlara kapatır.",
                    "Bu iki dosya sayesinde canlı demo sitesi kesinlikle resmi Batman Belediyesi sitesi ile karıştırılmaz."
                ],
                how_to_explain="Sitemizi Render'da canlıya aldığımız için etik koruma şarttı: base.html'de 6. satırda noindex, 12. satırda sabit uyarı bandı ve app.py 394. satırda /robots.txt rotasıyla 3 katmanlı koruma sağladık.",
                jury_q="Sadece uyarı bandı yetmez miydi, neden ayrıca /robots.txt ve meta noindex eklediniz?",
                jury_a="Uyarı bandı siteye giren insanları uyarır; meta noindex ve /robots.txt ise Google gibi arama motorlarının demo sayfalarını indeksleyip vatandaşların önüne resmi belediye sonucu gibi çıkarmasını engeller.",
                narration=(
                    "Şimdi sol tarafta gerçek proje kodumuza bakalım. Göreceğin gibi bu kod son derece sade ve okunaklı. "
                    "Üstte templates klasöründeki base nokta html dosyasının 4 ile 19. satırları görünüyor. 6. satıra "
                    "dikkat et: meta name eşittir robots, content eşittir noindex, nofollow yazıyor. Bu etiket Google gibi "
                    "arama motorlarına bu sayfayı indeksleme diyor. Hemen altında 12. satırda ise academic disclaimer bar "
                    "div bloğu var. Bu blok navbarın da üzerinde, her sayfada sabit amber şerit olarak görünüyor ve sitenin "
                    "resmi Batman Belediyesi olmadığını, Batman Üniversitesi eğitim prototipi olduğunu açıkça belirtiyor. "
                    "Sol panelin alt kısmında ise app nokta py dosyasının 394 ile 398. satırları yer alıyor. Sadece beş "
                    "satırlık bu robots txt rotası, tarayıcı botlarına düz metin olarak User-agent yıldız ve Disallow taksim "
                    "yanıtı döndürüyor. Hoca canlı yayın etik güvenliğini sorarsa doğrudan bu iki noktayı göstereceksin."
                ),
            ),
            SceneSpec(
                title="5. Kod İnceleme 2: wsgi.py ve render.yaml (Canlı Yayın)",
                subtitle="wsgi.py (L1–L18) & render.yaml (L1–L16)",
                code_excerpts=[
                    CodeExcerpt("wsgi.py", 1, 18, highlight_lines=[10, 13, 15]),
                    CodeExcerpt("render.yaml", 1, 16, highlight_lines=[6, 7, 9, 11, 13]),
                ],
                what_it_does=[
                    "wsgi.py 10 ve 13. satırlarda init_db() çağrılır; Render.com'da taze sunucu açıldığında belediye.db yoksa tablolar ve demo verileri otomatik kurulur.",
                    "wsgi.py 15. satır Flask uygulamasını Gunicorn WSGI sunucusunun kullanacağı app nesnesi olarak dışa aktarır.",
                    "render.yaml 6–7. satırlar kurulum (pip install) ve başlatma (gunicorn wsgi:app) komutlarını tek tıkla Blueprint olarak tanımlar.",
                    "render.yaml 9–15. satırlar güvenli ortam değişkenlerini (otomatik FLASK_SECRET_KEY, BEHIND_PROXY=1, SESSION_COOKIE_SECURE=1) ayarlar."
                ],
                how_to_explain="Localde python app.py ile çalışırken, bulutta Render.com render.yaml dosyasını okuyup Gunicorn üzerinden wsgi:app başlatır; wsgi.py de açılışta init_db() ile veritabanını kendiliğinden kurar.",
                jury_q="Render'da neden python app.py değil de gunicorn wsgi:app çalıştırıyorsunuz?",
                jury_a="Flask'ın kendi app.run() sunucusu yalnızca geliştirme içindir ve eşzamanlı trafik için güvenli değildir. Gunicorn üretim sınıfı bir WSGI sunucusudur; wsgi.py de açılışta veritabanını garantiye alır.",
                narration=(
                    "Şimdi senin diğer kod sorumluluğun olan canlı yayın dosyalarına bakalım. Sol tarafta üstte wsgi nokta "
                    "py dosyasının tamamını, altta ise render nokta yaml dosyasının tamamını görüyorsun. wsgi nokta py'nin "
                    "10 ve 13. satırlarına bak: database modülünden init db fonksiyonunu çağırıyor. Neden? Çünkü Render "
                    "gibi bulut platformlarında sunucu ilk kez ayağa kalktığında belediye nokta db dosyası henüz yoktur. "
                    "Bu tek satır sayesinde uygulama başlarken 4 tablo ve Batman demo kayıtları otomatik oluşturulur. "
                    "Alttaki render nokta yaml ise Render Blueprint dosyasıdır. 6. satırda bağımlılıkları kurar, 7. satırda "
                    "gunicorn wsgi iki nokta app komutuyla üretim sunucusunu başlatır. 9 ile 14. satırlarda ise kritik "
                    "ortam değişkenlerini tanımlar: FLASK SECRET KEY otomatik rastgele üretilir, BEHIND PROXY bir yapılarak "
                    "gerçek kullanıcı IP'si korunur ve SESSION COOKIE SECURE bir yapılarak oturum çerezi sadece HTTPS "
                    "üzerinden iletilir."
                ),
            ),
            SceneSpec(
                title="6. Canlı Demo Akışı ve Yönetim Koordinasyonu",
                subtitle="Slayt 11–12 • Render Linki + Local Yedek + Demo Hesapları",
                overview_cards=[
                    ("Çift Ortam Güvencesi (İnternet Varsa Render, Yoksa Local)", [
                        "Canlı Bulut Adresi: https://batman-belediyesi-portal.onrender.com",
                        "Yerel Sıfır-Konfigürasyon Yedeği: python app.py -> http://127.0.0.1:5000",
                        "Admin Hesabı: admin / Batman2026!Admin (Tüm yetkiler + Audit Logs)",
                        "Personel Hesabı: personel / Batman2026!Pers (Audit Logs'ta HTTP 403)"
                    ]),
                    ("6 Adımlı Canlı Demo Senaryosu (Ekipçe Eşgüdümlü)", [
                        "1. Ali Eren: Ana sayfa, sabit amber Akademik Uyarı Bandı ve /robots.txt gösterimi.",
                        "2. Berat: /talep-olustur ile gerçek PNG fotoğraf yükleme, takip kodu alma ve /talep-sorgula yazdırma önizlemesi.",
                        "3. Elif: admin ile talep durumunu 'Çözüldü' yapma, duyuru ekleme ve backup_db.py çalıştırma.",
                        "4. Berat: İstatistikler sekmesinde saf inline SVG grafikler ve CSV Dışa Aktar.",
                        "5. Sefa: Sahte shell.php.jpg reddi, personel rolünde /panel?sekme=denetim 403 engeli ve unittest 21/21."
                    ]),
                ],
                what_it_does=[
                    "Laboratuvar interneti yavaşlasa bile 5 saniyede local 127.0.0.1:5000'e geçerek sunumu hiç aksatmadan sürdürebilirsin.",
                    "Hazır demo takip kodları (BTM-2026-4821, BTM-2026-3190, BTM-2026-5504) sayesinde anında sorgulama gösterebilirsin.",
                    "Her adım ilgili ekip üyesinin uzmanlığıyla eşleştiği için jüri önünde güçlü bir ekip disiplini görünür."
                ],
                how_to_explain="Canlı sitemiz Render.com üzerinde aktif; şimdi önce akademik uyarı bandımızı ve robots.txt korumamızı gösterip ardından ekip arkadaşlarımla uçtan uca canlı demoyu yürüteceğiz.",
                jury_q="Render ücretsiz planında uygulama uyku moduna geçerse sunumda yavaş açılmaz mı?",
                jury_a="Evet, ücretsiz plan 15 dakika hareketsizlikte uyuyabilir; bu yüzden sunumdan 2 dakika önce linki bir kez açıp ısıtıyoruz ve ayrıca bilgisayarda local 127.0.0.1:5000 yedeğimiz hazır bekliyor.",
                narration=(
                    "Altıncı sahnede canlı demo yönetimini planlayalım. Takım lideri olarak sunumdan beş dakika önce iki "
                    "şeyi hazırlayacaksın: Birincisi tarayıcıda https batman belediyesi portal nokta onrender nokta com "
                    "linkini bir kez açıp Render sunucusunu uyandırmak. İkincisi ise laboratuvar interneti kesilirse diye "
                    "terminalde python app nokta py komutunun hazır olması. Demo sırasında açılışı sen yapıyorsun: Önce "
                    "en üstteki sarı akademik uyarı şeridini, sonra adres çubuğuna taksim robots nokta txt yazarak arama "
                    "motoru engelini gösteriyorsun. Sonra Berat vatandaş olarak fotoğraflı talep oluşturup yazdırma "
                    "önizlemesini, Elif admin panelinden talep güncellemeyi ve yedeklemeyi, Berat SVG grafikleri ve CSV "
                    "indirmeyi, Muhammed Sefa ise sahte php dosyası reddini, personel 403 engelini ve 21 testin terminalde "
                    "geçişini gösteriyor. Böylece 3–4 dakikada kusursuz bir canlı demo sergiliyorsunuz."
                ),
            ),
            SceneSpec(
                title="7. Takım Lideri Jüri Savunması (Kritik Sorular 1–3)",
                subtitle="Mimari Seçim, Bütçe Mantığı ve Takım Kriz Yönetimi",
                overview_cards=[
                    ("Soru 1: Neden Django / React yerine Flask + SQLite + Saf HTML/CSS?", [
                        "Gereksiz soyutlama ve dış CDN olmadan her katmanı satır bazında açıklayabilmek için.",
                        "Sıfır lisans maliyeti (0 TL), 10 saniyede kurulum ve laboratuvarda tamamen çevrimdışı çalışabilme."
                    ]),
                    ("Soru 2: 132.000 TL bütçeyi gerçekçi yapan kalemler neler?", [
                        "4 kişi × 14 hafta × 10 saat = 560 adam-saat (3,5 adam-ay) × 220 TL/sa = 123.200 TL.",
                        "Donanım amortismanı 7.200 TL + test/baskı 1.600 TL + açık kaynak lisans 0 TL = 132.000 TL."
                    ]),
                    ("Soru 3: 4 kişilik ekipte anlaşmazlık veya gecikme krizi çıkarsa?", [
                        "Haftada 2 kısa senkronizasyon toplantısı + 3 yazılı Teknik Gözden Geçirme Tutanağı.",
                        "Teknik anlaşmazlıkta performans/güvenlik/sadelik kriteriyle takım lideri hakemliği.",
                        "48 saati aşan gecikmede en yakın modül sorumlusunun çapraz destek vermesi (Sözleşme Madde 8)."
                    ]),
                ],
                what_it_does=[
                    "Bu üç soru Yazılım Mühendisliği dersinde takım liderine neredeyse kesin sorulan klasik sorulardır.",
                    "Cevapların kısa, rakamlı (560 saat, 0 TL, 48 saat, 3 tutanak) olması jüriye somut mühendislik güveni verir.",
                    "Ağır bir güvenlik veya SQL sorusu doğrudan sana gelirse, özetleyip 'detay kodunu Sefa/Elif arkadaşım göstersin' diyebilirsin."
                ],
                how_to_explain="Sayılarla konuş: 560 adam-saat, 0 TL yazılım lisansı, 48 saatlik çapraz destek kuralı ve 3 yazılı teknik gözden geçirme tutanağı.",
                jury_q="Ekibinizde kimin hangi kodu yazdığını nasıl garanti ediyorsunuz?",
                jury_a="Her dosyanın sorumluluk sınırları hem sözleşmede hem iş akışı raporlarında hem de kaynak kod başlıklarında nettir; ayrıca her arkadaşımız kendi modülünün kodunu canlı savunmaya hazırdır.",
                narration=(
                    "Yedinci sahnede sana en sık gelebilecek ilk üç jüri sorusunu pekiştirelim. Birinci soru: Neden Django "
                    "veya React değil de Flask, SQLite ve saf CSS seçtiniz? Cevabın şu: Ağır soyutlamaların arkasına "
                    "saklanmadan tüm güvenliği satır bazında denetleyebilmek, sıfır lisans maliyetiyle internetsiz ortamda "
                    "dahi on saniyede kurulum yapabilmek için. İkinci soru: Yüz otuz iki bin lira bütçe nereden geldi? "
                    "Dört kişi, on dört hafta, haftada on saat eşittir beş yüz altmış adam saat, iki yüz yirmi liradan "
                    "iş gücü artı donanım ve dokümantasyon; yazılım lisansımız sıfır lira. Üçüncü soru: Ekipte gecikme "
                    "veya anlaşmazlık çıkarsa nasıl yönetiyorsunuz? Haftada iki toplantı, üç yazılı gözden geçirme tutanağı "
                    "ve sözleşmemizin sekizinci maddesindeki kırk sekiz saatlik çapraz destek kuralıyla yönetiyoruz."
                ),
            ),
            SceneSpec(
                title="8. Jüri Savunması (Sorular 4–5) ve Elif'e Geçiş",
                subtitle="Sözleşme, Canlı Yayın Etiği ve Akıcı Söz Devri",
                overview_cards=[
                    ("Soru 4: Sözleşme neden teslim paketinde yer alıyor?", [
                        "Yazılım mühendisliğinde kapsam, teslimat, kabul kriteri (21/21 test) ve bakım SLA'sı sözleşmeye bağlanır.",
                        "En üstte ve en altta kalın çerçeveli Akademik Formalite Bildirimi ile hukuki bağlayıcılık olmadığı açıkça şerh düşüldü."
                    ]),
                    ("Soru 5: Canlı yayında güvenlik ve arama motoru koruması nasıl?", [
                        "HTTPS (Render TLS), SESSION_COOKIE_SECURE=1, BEHIND_PROXY=1 (ProxyFix) ve otomatik FLASK_SECRET_KEY.",
                        "Sabit amber Akademik Uyarı Bandı + meta noindex, nofollow + /robots.txt (Disallow: /)."
                    ]),
                    ("Açılış Sonunda Elif'e Akıcı Geçiş Cümlesi", [
                        "\"Planlama, bütçe, risk ve sözleşme yapımızın ardından; sistem çözümleme (SRS), SQLite veritabanı mimarimiz ve temel uygulama rotalarımızı anlatması için sözü Elif İşcan arkadaşıma bırakıyorum.\""
                    ]),
                ],
                what_it_does=[
                    "Sunumun başında güven veren bir açılış ve sonunda toparlayıcı bir kapanış takımın tüm puanını yükseltir.",
                    "Kapanışta Slayt 12'de 'Dinlediğiniz için teşekkür ederiz, sorularınızı almaktan memnuniyet duyarız' diyerek jüriye pas atarsın.",
                    "Ağır kod soruları geldiğinde göz temasıyla ilgili arkadaşa (Elif, Berat veya Sefa) sözü vermen ekip uyumunu gösterir."
                ],
                how_to_explain="Planlama, bütçe ve sözleşme süreçlerimizi özetledim; şimdi SRS, veritabanı mimarimiz ve temel uygulama rotalarımız için sözü Elif İşcan arkadaşıma bırakıyorum.",
                jury_q="İlk yarıda söz verdiğiniz tüm özellikler finalde tamamlandı mı?",
                jury_a="Evet hocam; FR-01'den FR-12'ye tüm gereksinimler, magic-byte saha fotoğrafı, inline SVG grafikler, CSV Injection korumalı dışa aktarım, 21/21 test, backup_db.py ve Render canlı yayını %100 tamamlandı.",
                narration=(
                    "Son sahnende kalan iki kritik soruyu ve geçiş cümleni tamamlayalım. Hoca sözleşme neden var diye "
                    "sorarsa, yazılım mühendisliği yaşam döngüsünde kapsam, 21 testlik kabul kriteri ve bakım hizmet "
                    "düzeyi sözleşmeye bağlanır; bizimki de en üstte ve en altta açık uyarı kutulu akademik formalite "
                    "sözleşmesidir diyeceksin. Canlı yayında güvenlik ve arama motoru koruması sorulursa; Render üzerinde "
                    "HTTPS, güvenli çerez bayrağı, ProxyFix, otomatik gizli anahtar ve üç katmanlı akademik uyarı artı "
                    "noindex artı robots txt korumasını sayacaksın. Slayt 4'ü bitirirken Elif'e şu cümleyle sözü devret: "
                    "Planlama, bütçe ve süreç yapımızın ardından sistem çözümleme, veritabanı mimarimiz ve temel rotalarımızı "
                    "anlatması için sözü Elif İşcan arkadaşıma bırakıyorum. Başarılar Ali Eren, harika bir sunum olacak!"
                ),
            ),
        ],
    )

    # =========================================================================
    # 2. ELİF İŞCAN (9 Sahne — SRS, Veritabanı, Temel Rotalar & Yedekleme)
    # =========================================================================
    elif_spec = MemberVideoSpec(
        output_filename="02_Elif_Iscan_Egitim_Videosu.mp4",
        member_name="Elif İşcan",
        role_title="SRS, Veritabanı Mimarisi (database.py), Temel Rotalar & Yedekleme",
        voice="tr-TR-EmelNeural",
        scenes=[
            SceneSpec(
                title="1. Rolün, SRS (FR-01..12 / NFR-01..08) ve Use-Case",
                subtitle="Slayt 5 — Sistem Çözümleme ve Gereksinim Mühendisliği",
                overview_cards=[
                    ("Yeni Görev Dağılımındaki Kapsamın", [
                        "Sistem Çözümleme (SRS): 3 kullanıcı rolü, 12 Fonksiyonel (FR-01..12) ve 8 Fonksiyonel Olmayan (NFR-01..08) gereksinim.",
                        "Veritabanı Mimarisi: database.py (4 tablo, CHECK/UNIQUE, indeksler, seed verileri ve photo_filename migrasyonu).",
                        "Temel Uygulama Rotaları: app.py içinde /, /duyurular, /talep-olustur, /talep-sorgula, /panel güncelleme & duyuru ekleme.",
                        "Veritabanı Yedekleme: scripts/backup_db.py çevrimiçi yedekleme ve 7 günlük rotasyon."
                    ]),
                    ("Sistemdeki 3 Rol ve Use-Case Sınırları", [
                        "Vatandaş (Girişsiz): Duyuru arama, fotoğraflı talep oluşturma, takip kodu sorgulama ve özet yazdırma.",
                        "Belediye Personeli: Talepleri güncelleme, yanıt yazma, duyuru ekleme, SVG istatistik & CSV (Audit Logs: 403).",
                        "Sistem Yöneticisi (Admin): Tüm personel yetkileri + yalnızca kendisine açık Güvenlik Denetim Kayıtları."
                    ]),
                ],
                what_it_does=[
                    "SRS dokümanı, yazılımın ne yapacağını (FR) ve hangi kalite/güvenlik kriterleriyle yapacağını (NFR) ölçülebilir hale getirir.",
                    "İlk yarıda 2. yarıya bırakılan FR-12 (saha fotoğrafı, grafikler, CSV) final sürümde %100 tamamlandı.",
                    "Use-Case ve İş Akışı diyagramları doğrudan yazdığın veritabanı tabloları ve Flask rotalarıyla birebir örtüşür."
                ],
                how_to_explain="Sistem çözümlemede Vatandaş, Personel ve Admin rollerini ayırıp FR-01'den FR-12'ye ve NFR-01'den NFR-08'e tüm gereksinimleri tanımladık; finalde tamamını koda ve veritabanına birebir aktardık.",
                jury_q="Fonksiyonel (FR) ve Fonksiyonel Olmayan (NFR) gereksinim farkına projeden örnek ver.",
                jury_a="FR-04 'Vatandaşın girişsiz talep oluşturabilmesi' sistemin işlevidir; NFR-01 'Sayfa yanıtının ortalama 150 ms altında olması' veya NFR-02 'Parolaların PBKDF2-SHA256 ile hashlenmesi' ise kalite ve güvenlik kriteridir.",
                narration=(
                    "Merhaba Elif. Bu eğitim videosunda senin sorumlu olduğun sistem çözümleme, database nokta py "
                    "veritabanı mimarisi, app nokta py içindeki temel uygulama rotaları ve backup db nokta py yedekleme "
                    "betiğinin gerçek kod satırlarını tek tek inceleyeceğiz. Sunumda Ali Eren'den sözü alıp Slayt 5 ve "
                    "Slayt 6'nın veri ile rota kısmını anlatacaksın. İlk olarak SRS özetinde üç rolü vurgula: Girişsiz "
                    "Vatandaş, Belediye Personeli ve Sistem Yöneticisi. On iki fonksiyonel gereksinimimiz FR-01'den FR-12'ye "
                    "ve sekiz fonksiyonel olmayan gereksinimimiz NFR-01'den NFR-08'e kadar yüzde yüz tamamlandı. Özellikle "
                    "ilk yarıda ikinci yarıya planlanan FR-12'nin yani fotoğraflı talep, istatistik ve CSV özelliklerinin "
                    "finalde eksiksiz hayata geçtiğini belirtmen jüriye çok güçlü bir mesaj verir."
                ),
            ),
            SceneSpec(
                title="2. Kod: database.py — Bağlantı ve 4 Tablo Şeması",
                subtitle="database.py (L21–L60 & L74–L95) — CHECK, UNIQUE ve timeout=15",
                code_excerpts=[
                    CodeExcerpt("database.py", 21, 56, highlight_lines=[27, 28, 29, 48, 51]),
                    CodeExcerpt("database.py", 75, 95, highlight_lines=[78, 82, 85, 88]),
                ],
                what_it_does=[
                    "27. satırda timeout=15 parametresi Gunicorn'da eşzamanlı isteklerde 'database is locked' hatasını önler.",
                    "28. satırda sqlite3.Row ile sütunlara sayısal indeks yerine isimle (row['tracking_code']) okunabilir erişim sağlanır.",
                    "29. satırda PRAGMA foreign_keys = ON ile ilişkisel bütünlük açılır.",
                    "48, 51, 78, 82 ve 85. satırlardaki UNIQUE ve CHECK kısıtları veritabanı seviyesinde geçersiz rol, kategori veya durum kaydını engeller."
                ],
                how_to_explain="Ağır bir ORM yerine Python dahili sqlite3 ile 4 tablo tasarladım: users, announcements, requests ve audit_logs. CHECK ve UNIQUE kısıtlarıyla veri tutarlılığını doğrudan DB seviyesinde garanti altına aldık.",
                jury_q="Neden SQLAlchemy gibi bir ORM yerine doğrudan sqlite3 kullandınız?",
                jury_a="Harici ORM gizli sorgular üretebilir; doğrudan sqlite3 ve parametreli SQL (?) kullanarak hem sıfır dış bağımlılık sağladık hem de her sorgunun performansını ve SQLi güvenliğini satır bazında denetledik.",
                narration=(
                    "Şimdi sol tarafta senin ana dosyan olan database nokta py'ye bakalım. 21. satırdaki get connection "
                    "fonksiyonu veritabanı bağlantısını yönetiyor. 27. satırda timeout eşittir 15 yazdık; çünkü canlı "
                    "sunucuda Gunicorn birden fazla işlemle aynı anda bağlandığında veritabanı kilitli hatası almamak "
                    "için SQLite'ın beklemesini sağlıyoruz. 28. satırdaki sqlite3 nokta Row satırı çok önemli; bu sayede "
                    "kodun geri kalanında sütunlara row sıfır gibi karmaşık indekslerle değil, row tracking code gibi "
                    "isimle erişiyoruz. 46. satırda users, 75. satırda ise requests tablosunu görüyorsun. Özellikle 51, "
                    "82 ve 85. satırlardaki CHECK kısıtlarına dikkat et: Sadece tanımlı rollerin, kategorilerin ve "
                    "durumların yazılmasına izin veriyoruz. 78. satırdaki UNIQUE kısıtı ise aynı takip kodunun ikinci "
                    "kez kaydedilmesini veritabanı düzeyinde imkansız kılar."
                ),
            ),
            SceneSpec(
                title="3. Kod: database.py — Güvenli Migrasyon ve Demo Seed",
                subtitle="database.py (L96–L148) — Veri Kayıpsız ALTER TABLE",
                code_excerpts=[
                    CodeExcerpt("database.py", 96, 148, highlight_lines=[97, 99, 100, 121, 122, 123, 127, 128]),
                ],
                what_it_does=[
                    "96–100. satırlar PRAGMA table_info(requests) ile mevcut sütunları okur; photo_filename yoksa mevcut ilk yarı veritabanını silmeden ALTER TABLE ile sütunu ekler.",
                    "121–124. satırlar sık sorgulanan tracking_code, status, neighborhood ve category sütunlarına B-Tree indeks oluşturur.",
                    "127–129. satırlar users tablosu boşsa _seed_demo_data() çağırarak Batman demo duyuru, talep ve hesaplarını otomatik yükler.",
                    "Bu yapı sayesinde proje sıfır bilgisayarda veya Render'da tek tıkla çalışır."
                ],
                how_to_explain="İlk yarıdaki belediye.db dosyasını bozmadan 2. yarıya geçmek için PRAGMA table_info kontrolüyle güvenli ALTER TABLE migrasyonu yazdım; ayrıca neighborhood ve category indeksleriyle istatistik sorgularını hızlandırdım.",
                jury_q="Mevcut veritabanında photo_filename sütunu zaten varsa init_db() tekrar çalışınca hata vermez mi?",
                jury_a="Hayır hocam; 97–99. satırlarda PRAGMA table_info(requests) çıktısını küme olarak kontrol ediyoruz, sütun zaten mevcutsa ALTER TABLE bloğu hiç çalışmıyor (idempotent migrasyon).",
                narration=(
                    "Üçüncü sahnede database nokta py'nin 96 ile 148. satırlarına bakalım. Burası hocanın çok beğeneceği "
                    "bir mühendislik detayı içeriyor: Veri kayıpsız şema migrasyonu. İlk yarıda oluşturduğumuz belediye "
                    "nokta db dosyasında fotoğraf sütunu yoktu. 97. satırda PRAGMA table info requests sorgusuyla tablodaki "
                    "mevcut sütun isimlerini çekiyoruz. 99. satırda eğer photo filename sütunu yoksa, 100. satırdaki "
                    "ALTER TABLE komutuyla mevcut vatandaş kayıtlarını hiç silmeden yeni sütunu ekliyoruz. Eğer zaten "
                    "varsa atlıyor, yani uygulama her açıldığında güvenle tekrar çalışabiliyor. 121 ile 124. satırlarda "
                    "ise mahalle, kategori ve takip kodu sütunlarına indeks koyduk ki arama ve grafik sorguları "
                    "milisaniyeler içinde dönsün. 127. satırda da kullanıcı tablosu boşsa demo verilerini otomatik yüklüyoruz."
                ),
            ),
            SceneSpec(
                title="4. Kod: app.py — Ana Sayfa ve /duyurular Parametreli Arama",
                subtitle="app.py (L404–L475) — Özet Sorgular ve SQLi Korumalı Filtre",
                code_excerpts=[
                    CodeExcerpt("app.py", 404, 427, highlight_lines=[404, 409, 410, 413]),
                    CodeExcerpt("app.py", 437, 471, highlight_lines=[445, 446, 451, 452, 457, 458, 466]),
                ],
                what_it_does=[
                    "404–427. satırlar (index) ana sayfadaki toplam başvuru, çözülen talep, aktif duyuru sayılarını ve son 4 duyuruyu çeker.",
                    "445–454. satırlar (announcements) kategori parametresini ANNOUNCEMENT_CATEGORIES beyaz listesinde doğrular.",
                    "457–460. satırlar başlık, özet ve içerikte arama yaparken f-string yerine ? yer tutucusu ve params listesi kullanır.",
                    "try...finally: conn.close() kalıbı hata olsa bile SQLite bağlantısının sızıntı yapmadan kapanmasını garanti eder."
                ],
                how_to_explain="Ana sayfa ve duyuru arama rotalarında tüm verileri parametreli SQL (?) ile çekiyorum; kategori değerini beyaz listeden geçirip bağlantıları mutlaka try-finally bloğunda kapatıyorum.",
                jury_q="Duyurular aramasında WHERE 1=1 neden yazdınız, bir güvenlik açığı oluşturur mu?",
                jury_a="Hayır, 1=1 tamamen dinamik AND koşullarını temiz eklemek için klasik SQL kalıbıdır; kullanıcıdan gelen hiçbir değer SQL metnine doğrudan eklenmez, tamamı ? parametresiyle bağlanır.",
                narration=(
                    "Şimdi app nokta py içindeki temel uygulama rotalarına geçelim. Sol üstte 404. satırdaki ana sayfa "
                    "rotasını görüyorsun. Burada COUNT sorgularıyla toplam talep, çözülen talep ve aktif duyuru sayılarını "
                    "çekiyoruz. Sol altta ise 437. satırdaki duyurular rotası yer alıyor. 451. satıra dikkat et: Kullanıcının "
                    "seçtiği kategori önce bizim tanımladığımız ANNOUNCEMENT CATEGORIES beyaz listesinde var mı diye "
                    "kontrol ediliyor; listede değilse sorguya hiç eklenmiyor. 457. satırda arama kelimesi varsa başlık, "
                    "özet ve içerikte LIKE soru işareti kalıbı kullanılıyor ve değerler 466. satırda params listesiyle "
                    "SQLite'a güvenli biçimde bağlanıyor. Ayrıca tüm rotalarımızda try finally içinde conn nokta close "
                    "çağırarak veritabanı bağlantı sızıntısını önlüyoruz."
                ),
            ),
            SceneSpec(
                title="5. Kod: app.py — /talep-olustur ve /talep-sorgula Rotaları",
                subtitle="app.py (L492–L568 & L586–L620) — Doğrulama, Kayıt ve Takip",
                code_excerpts=[
                    CodeExcerpt("app.py", 505, 558, highlight_lines=[510, 512, 518, 520, 533, 537]),
                    CodeExcerpt("app.py", 586, 616, highlight_lines=[592, 595, 603, 606]),
                ],
                what_it_does=[
                    "505–516. satırlar vatandaşın girdiği ad, telefon, mahalle, kategori, konu ve açıklamayı sunucu tarafında doğrular (HTML required tek başına yetmez!).",
                    "518–524. satırlar isteğe bağlı fotoğraf varsa Sefa'nın yazdığı validate_and_save_photo() fonksiyonunu çağırır; hata varsa kayıt açılmaz.",
                    "533–558. satırlar benzersiz takip kodu üretip requests tablosuna photo_filename ile birlikte kaydeder ve audit_logs kaydı düşer.",
                    "586–616. satırlar hem GET (?kod=) hem POST ile takip kodunu büyük harfe çevirip tek sorguda sonuç döndürür."
                ],
                how_to_explain="Talep oluşturmada mahalle ve kategoriyi sunucu tarafında beyaz listeyle doğrulayıp fotoğraf kontrolünden sonra veritabanına kaydediyoruz; sorgulamada ise indeksli tracking_code ile anında sonuç getiriyoruz.",
                jury_q="HTML formunda zaten required var, neden Python tarafında 505–516. satırlarda tekrar kontrol ettiniz?",
                jury_a="Tarayıcıdaki HTML doğrulaması Geliştirici Araçları veya curl ile saniyeler içinde atlatılabilir; gerçek veri güvenliği için sunucu tarafında uzunluk ve beyaz liste doğrulaması zorunludur.",
                narration=(
                    "Beşinci sahnede vatandaşın en çok kullandığı iki rotayı inceliyoruz: talep oluştur ve talep sorgula. "
                    "Sol üstte 505 ile 558. satırlar arasında vatandaş formunun sunucu tarafı doğrulamalarını görüyorsun. "
                    "Mahalle ve kategori değerlerinin gerçekten bizim tanımlı listelerimizde olup olmadığını kontrol "
                    "ediyoruz. 518. satırda eğer vatandaş saha fotoğrafı eklediyse, Muhammed Sefa'nın yazdığı magic byte "
                    "doğrulayıcısını çağırıyoruz; dosya geçersizse veritabanına kesinlikle kayıt yapılmıyor. Her şey "
                    "geçerliyse 533. satırda benzersiz takip kodu üretiliyor, 537. satırda parametreli INSERT ile requests "
                    "tablosuna photo filename sütunuyla birlikte kaydediliyor. Sol altta 586. satırdaki talep sorgula "
                    "rotası ise hem ana sayfadaki hızlı GET kutusunu hem de POST formunu destekleyerek takip kodunu büyük "
                    "harfe çevirip indeksli sorguyla sonucu ekrana getiriyor."
                ),
            ),
            SceneSpec(
                title="6. Kod: app.py — Panelde Talep Güncelleme ve Duyuru Ekleme",
                subtitle="app.py (L955–L1048) — Yetkili İşlemler ve Denetim İzi",
                code_excerpts=[
                    CodeExcerpt("app.py", 955, 999, highlight_lines=[956, 959, 964, 984, 992]),
                    CodeExcerpt("app.py", 1008, 1044, highlight_lines=[1009, 1012, 1029, 1037]),
                ],
                what_it_does=[
                    "956 ve 1009. satırlardaki @login_required dekoratörü giriş yapmamış kişilerin bu POST uç noktalarına ulaşmasını engeller.",
                    "959 ve 1012. satırlardaki validate_csrf() her değişiklikte CSRF token kontrolü yapar.",
                    "984–990. satırlar talebin durumunu (Alındı/İnceleniyor/Çözüldü), belediye yanıtını ve güncelleyen personel adını kaydeder.",
                    "992 ve 1037. satırlarda yapılan her değişiklik log_audit_event() ile değişmez denetim günlüğüne işlenir."
                ],
                how_to_explain="Yönetim panelindeki tüm veri yazma işlemleri @login_required ve CSRF kontrolünden geçer; talep durumu veya yeni duyuru veritabanına yazılırken aynı transaction içinde audit_logs kaydı da oluşturulur.",
                jury_q="Durum güncellerken aynı anda hem requests hem audit_logs yazılıyor, biri hata verirse ne olur?",
                jury_a="İki işlem aynı SQLite bağlantısı üzerinde tek conn.commit() ile tamamlanır; arada bir hata çıkarsa commit çalışmaz ve veritabanı tutarsız kalmaz (atomik işlem).",
                narration=(
                    "Altıncı sahnede yönetim panelindeki iki temel veri güncelleme rotasına bakıyoruz. 955. satırda "
                    "talep güncelle, 1008. satırda ise duyuru ekle rotası bulunuyor. İkisinin de en başında login required "
                    "dekoratörü ve hemen altında validate csrf çağrısı var; yani oturum açmamış veya geçerli CSRF tokenı "
                    "olmayan kimse bu rotaları tetikleyemez. 964. satırda yeni durumun yine beyaz listede olduğunu ve "
                    "yanıt notunun en az 5 karakter olduğunu denetliyoruz. Ardından 984. satırda UPDATE sorgusuyla talebi "
                    "güncelleyip 992. satırda log audit event ile bu değişikliği kim, hangi IP'den, hangi durumdan hangi "
                    "duruma çektiyse audit logs tablosuna işliyoruz. Benzer şekilde 1029. satırda yeni duyuru eklendiğinde "
                    "hem duyurular sayfasında anında yayınlanıyor hem de denetim kaydı düşülüyor."
                ),
            ),
            SceneSpec(
                title="7. Kod: scripts/backup_db.py — Çevrimiçi SQLite Yedekleme",
                subtitle="scripts/backup_db.py (L30–L76) — Connection.backup() & 7 Yedek Rotasyonu",
                code_excerpts=[
                    CodeExcerpt("scripts/backup_db.py", 30, 78, highlight_lines=[46, 47, 48, 50, 56, 57, 60, 62]),
                ],
                what_it_does=[
                    "46–51. satırlar normal dosya kopyalama (cp) yerine SQLite'ın kendi çevrimiçi yedekleme API'si olan src_conn.backup(dst_conn) metodunu kullanır.",
                    "42–43. satırlar her yedeği tarih-saat damgalı belediye_YYYYMMDD_HHMMSS.db adıyla backups/ klasörüne kaydeder.",
                    "56–65. satırlar mevcut yedekleri en yeniden eskiye sıralayıp en son 7 yedeği korur, daha eski dosyaları otomatik siler (disk taşmasını önler).",
                    "Linux sunucuda Cron ile her gece 23:59'da otomatik çalışacak biçimde belgelenmiştir."
                ],
                how_to_explain="Veritabanı çalışırken kopyalama yapmak dosya bozulmasına yol açabilir; bu yüzden sqlite3.Connection.backup() ile tutarlı çevrimiçi yedek alıp son 7 yedeği koruyan otomatik rotasyon yazdım.",
                jury_q="backups/ klasörü neden GitHub'a gönderilmiyor?",
                jury_a="Yedek dosyaları çalışma anı verisi ve ikili (binary) veritabanı kopyasıdır; .gitignore içine backups/ ve belediye.db ekleyerek hem veri gizliliğini koruduk hem de git deposunun şişmesini önledik.",
                narration=(
                    "Yedinci sahnede senin geliştirdiğin yedekleme betiğine, scripts klasöründeki backup db nokta py "
                    "dosyasına bakalım. 30. satırdaki run backup fonksiyonu üç kritik mühendislik problemini çözüyor. "
                    "Birincisi: 46 ile 51. satırlar arasında basit bir dosya kopyalama komutu kullanmadık, doğrudan Python "
                    "sqlite3 kütüphanesinin Connection backup metodunu kullandık. Bu sayede site aktif olarak çalışırken "
                    "ve vatandaşlar yeni talep gönderirken bile veritabanı kilitlenmeden ve bozulmadan tutarlı bir kopya "
                    "alınıyor. İkincisi: 42. satırda dosya adına yıl, ay, gün ve saat damgası ekleniyor. Üçüncüsü ise "
                    "56 ile 63. satırlardaki rotasyon algoritması: backups klasöründeki yedekleri en yeniden eskiye sıralayıp "
                    "yalnızca son 7 yedeği tutuyor, eskilerini otomatik temizleyerek sunucu diskinin dolmasını engelliyor."
                ),
            ),
            SceneSpec(
                title="8. Elif İçin Jüri Savunma Soruları (1–3)",
                subtitle="Veritabanı Tasarımı, Migrasyon ve SQLi Koruması",
                overview_cards=[
                    ("Soru 1: 4 tablonuz birbirleriyle nasıl ilişkili?", [
                        "users.full_name -> announcements.published_by ve requests.updated_by ile mantıksal 1:N ilişki kurar.",
                        "users.username -> audit_logs.actor_username ile tüm işlem izlerini kullanıcıya bağlar (1:N)."
                    ]),
                    ("Soru 2: İlk yarıdaki belediye.db dosyasına yeni sütunu nasıl zarar vermeden eklediniz?", [
                        "database.py L97–L100'de PRAGMA table_info(requests) kontrolü yapıp photo_filename yoksa ALTER TABLE çalıştırdık.",
                        "Bu davranış tests/test_portal.py içindeki test_06 ile eski şema simüle edilerek doğrulandı."
                    ]),
                    ("Soru 3: /duyurular aramasında birisi ' OR 1=1 -- yazarsa kodunuzda ne olur?", [
                        "app.py L458–L466'da sorgu LIKE ? yer tutucusuyla çalıştığı için payload SQL komutu değil düz arama metni sayılır; hiçbir kayıt sızdırılmaz."
                    ]),
                ],
                what_it_does=[
                    "Hoca veritabanını sorduğunda doğrudan database.py satır 27 (timeout=15), 28 (sqlite3.Row), 97 (PRAGMA table_info) ve 100 (ALTER TABLE) numaralarını gösterebilirsin.",
                    "Veritabanı ve temel rotaları savunurken hem analiz (SRS) hem kod hakimiyeti gösterdiğin için çok yüksek etki bırakırsın."
                ],
                how_to_explain="Veri bütünlüğünü CHECK ve UNIQUE kısıtlarıyla, geriye dönük uyumluluğu PRAGMA table_info + ALTER TABLE ile, arama güvenliğini ise beyaz liste + ? parametreli sorguyla sağladım.",
                jury_q="İndeksleri hangi sütunlara neden koydunuz?",
                jury_a="announcements.category, requests.tracking_code, requests.status, requests.neighborhood ve requests.category sütunlarına indeks koyduk; çünkü arama, takip sorgusu, panel filtresi ve SVG GROUP BY grafikleri en çok bu sütunları tarıyor.",
                narration=(
                    "Sekizinci sahnede hocanın sana doğrudan kod açtırıp sorabileceği ilk üç teknik soruyu tekrar edelim. "
                    "Birinci soru: Dört tablonuz birbirine nasıl bağlı? Cevabın: users tablosu duyuruları yayınlayan, "
                    "talepleri güncelleyen ve audit log üreten aktörlerle bire çok mantıksal ilişki kuruyor. İkinci soru: "
                    "İlk yarı veritabanını bozmadan fotoğraf sütununu nasıl ekledin? Cevabın: database nokta py 97. satırda "
                    "PRAGMA table info requests ile mevcut sütunları okudum, photo filename yoksa 100. satırda ALTER TABLE "
                    "çalıştırdım. Üçüncü soru: Duyurularda SQL enjeksiyonu denersem ne olur? app nokta py 458. satırda "
                    "LIKE soru işareti parametreli bağlama kullandığımız için girilen ifade SQL kodu olarak değil sıradan "
                    "bir metin olarak aranır ve sıfır kayıt sızdırılır."
                ),
            ),
            SceneSpec(
                title="9. Elif İçin Jüri Soruları (4–5) ve Berat'a Geçiş",
                subtitle="Yedekleme, SRS İzlenebilirliği ve Söz Devri",
                overview_cards=[
                    ("Soru 4: backup_db.py neden normal dosya kopyalamadan üstündür?", [
                        "Dosya kopyalama (shutil.copy/cp) aktif yazma anında veritabanını bozabilir.",
                        "sqlite3.Connection.backup() sayfa düzeyinde kilitli ve tutarlı çevrimiçi yedek alır; ayrıca son 7 yedeği koruyup eskileri temizler."
                    ]),
                    ("Soru 5: SRS'deki gereksinimlerin kodda gerçekten yapıldığını nasıl kanıtlıyorsunuz?", [
                        "FR-01..FR-12'nin tamamı Final Raporunda kod dosyalarıyla eşleştirildi ve 21/21 otomatik test + 4 UAT senaryosuyla doğrulandı."
                    ]),
                    ("Sunumda Berat'a Akıcı Geçiş Cümlesi", [
                        "\"Veritabanı şemamız, temel uygulama rotalarımız ve çevrimiçi yedekleme altyapımızın ardından; kullanıcı arayüzü, saf inline SVG istatistik grafiklerimiz ve CSV dışa aktarım modüllerimizi anlatması için sözü Berat Şahinalp'e bırakıyorum.\""
                    ]),
                ],
                what_it_does=[
                    "Canlı demoda admin ile giriş yapıp bir talebi 'Çözüldü' durumuna çekmeyi ve terminalde python scripts/backup_db.py komutunu çalıştırmayı sen gösterebilirsin.",
                    "Geçiş cümleni söyleyip sözü Berat'a devrettiğinde sunum akışı hiç kopmadan devam eder."
                ],
                how_to_explain="Veritabanı, temel rotalar ve 7 günlük çevrimiçi yedekleme yapımızı özetledim; şimdi arayüz, inline SVG grafikler ve CSV dışa aktarım için sözü Berat Şahinalp arkadaşıma bırakıyorum.",
                jury_q="Veritabanı yedeğinden geri dönmek gerekirse ne yaparsınız?",
                jury_a="Uygulama servisini durdurup backups/ klasöründeki en son sağlam belediye_YYYYMMDD_HHMMSS.db dosyasını belediye.db üzerine kopyalayıp servisi yeniden başlatıyoruz.",
                narration=(
                    "Dokuzuncu ve son sahnende kalan iki soruyu ve Berat'a geçiş cümleni pekiştirelim. Hoca yedekleme "
                    "betiğinde neden normal kopyalama yerine Connection backup kullandığını sorarsa, çalışan bir SQLite "
                    "dosyasını düz kopyalamanın yarım kalmış işlemler yüzünden dosyayı bozabileceğini, Connection backup'ın "
                    "ise çevrimiçi tutarlı kopya aldığını ve 7 yedeklik rotasyon yaptığını söyle. SRS izlenebilirliği "
                    "sorulursa da on iki fonksiyonel gereksinimin tamamının hem kodla hem de 21 otomatik testle "
                    "doğrulandığını vurgula. Bölümünü bitirirken Berat'a şu cümleyle pas at: Veritabanı şemamız, temel "
                    "uygulama rotalarımız ve yedekleme altyapımızın ardından kullanıcı arayüzü, saf inline SVG istatistik "
                    "grafiklerimiz ve CSV dışa aktarım modüllerimizi anlatması için sözü Berat Şahinalp'e bırakıyorum. "
                    "Harika bir sunum olacak Elif, başarılar!"
                ),
            ),
        ],
    )

    # =========================================================================
    # 3. BERAT ŞAHİNALP (9 Sahne — HTML5/CSS3/JS, Inline SVG, CSV & UX)
    # =========================================================================
    berat_spec = MemberVideoSpec(
        output_filename="03_Berat_Sahinalp_Egitim_Videosu.mp4",
        member_name="Berat Şahinalp",
        role_title="Arayüz (Saf HTML5/CSS3/JS), Inline SVG İstatistik & CSV/UX",
        voice="tr-TR-AhmetNeural",
        scenes=[
            SceneSpec(
                title="1. Rolün, Sıfır CDN Felsefesi ve 7 Şablon Mimarisi",
                subtitle="Slayt 6 (Sunum Katmanı) & Slayt 9 — Neden Bootstrap/Tailwind Yok?",
                overview_cards=[
                    ("Yeni Görev Dağılımındaki Kapsamın", [
                        "templates/base.html ve 7 adet Jinja2 HTML5 şablonu (auto-escaping XSS koruması + ortak layout).",
                        "static/style.css (tek dosya saf CSS3 kurumsal lacivert-beyaz-altın tasarım, responsive + @media print).",
                        "static/app.js (minimal Vanilla JS: takip kodu kopyalama ve CSP uyumlu yazdırma).",
                        "/panel?sekme=istatistikler saf inline SVG mahalle/kategori yoğunluk grafikleri.",
                        "/panel/disa-aktar/csv (UTF-8 BOM Excel uyumu) ve canlı demoda vatandaş talep/fotoğraf/sorgulama akışı."
                    ]),
                    ("Neden Harici CDN, Bootstrap, Tailwind veya Chart.js Kullanmadık?", [
                        "Laboratuvarda internet kesilse bile tasarım, ikonlar ve grafikler %100 eksiksiz çalışır.",
                        "Sayfa boyutu çok küçüktür; harici script/CSS engellendiği için CSP güvenlik politikası en katı düzeyde kalır."
                    ]),
                ],
                what_it_does=[
                    "7 şablonun tamamı base.html'den {% extends 'base.html' %} ile kalıtım alır; üst şerit, navbar ve footer tek yerden yönetilir.",
                    "Kurumsal arma bile harici resim değil inline SVG'dir; grafikler de harici JS değil saf inline SVG'dir.",
                    "Kullanıcı deneyimi (UX) odağında vatandaş üyeliksiz 30 saniyede talep oluşturup yazdırılabilir özet alabilir."
                ],
                how_to_explain="Harici CDN, Bootstrap veya Chart.js kullanmadan saf HTML5, saf CSS3 ve inline SVG ile internetsiz ortamda dahi bozulmayan, katı CSP uyumlu ve mobil duyarlı bir kurumsal arayüz geliştirdim.",
                jury_q="Bootstrap kullansaydınız daha hızlı olmaz mıydı, neden saf CSS3 yazdınız?",
                jury_a="Bootstrap dış CDN gerektirir veya yüzlerce KB kullanılmayan CSS taşır; saf CSS3 ile hem sıfır bağımlılık sağladık hem de kurumsal belediye kimliğini ve @media print yazdırma kurallarını tam kontrol ettik.",
                narration=(
                    "Merhaba Berat. Bu eğitim videosunda senin sorumlu olduğun arayüz mimarisini, Jinja2 şablonlarını, "
                    "saf CSS3 ve print kurallarını, Vanilla JS yardımcısını, saf inline SVG grafiklerini ve CSV dışa "
                    "aktarım modülünü gerçek kod satırları üzerinden öğreneceksin. Sunumda Elif'ten sözü alıp Slayt 6'nın "
                    "sunum katmanını ve Slayt 9'u anlatacaksın; canlı demoda da vatandaş talep oluşturma, fotoğraf yükleme, "
                    "yazdırma önizlemesi, SVG grafikler ve CSV indirme adımlarını göstereceksin. İlk vurgulayacağın nokta "
                    "şu: Projemizde Bootstrap, Tailwind, jQuery veya Chart js gibi hiçbir harici kütüphane ve CDN yok. "
                    "Bu sayede internetsiz laboratuvar ortamında bile ne arma, ne stil ne de grafikler bozuluyor; ayrıca "
                    "katı Content Security Policy kuralımız hiç delinmiyor."
                ),
            ),
            SceneSpec(
                title="2. Kod: templates/base.html — Kalıtım, Auto-Escape ve CSRF",
                subtitle="templates/base.html (L40–L88) — Jinja2 Güvenli Şablon Deseni",
                code_excerpts=[
                    CodeExcerpt("templates/base.html", 40, 88, highlight_lines=[49, 51, 52, 65, 68, 75, 87]),
                ],
                what_it_does=[
                    "75. satırdaki {% block content %}{% endblock %} tüm alt sayfaların ana içeriğini ortak kurumsal çerçeveye yerleştirir.",
                    "65–72. satırlar Flask flash mesajlarını rol/durum rengine göre (success, warning, danger) ekrana basar; Jinja2 {{ message }} ifadesini otomatik HTML kaçışından (auto-escaping) geçirir.",
                    "51–54. satırlar çıkış işleminin bile GET linki değil CSRF tokenlı POST formu olmasını sağlar.",
                    "87. satır tek minimal JS dosyamız olan static/app.js'yi harici dosya olarak yükler."
                ],
                how_to_explain="Tüm 7 sayfamız base.html'den kalıtım alıyor. Jinja2'nin varsayılan auto-escaping özelliği sayesinde kullanıcı girdilerindeki script etiketleri tarayıcıda çalışmadan metne dönüşüyor; çıkış butonu bile CSRF korumalı POST formudur.",
                jury_q="Çıkış (Logout) butonunu neden normal <a href='/cikis'> linki yerine <form method='post'> yaptınız?",
                jury_a="GET ile logout yapılırsa zararlı bir site içine gizlenen resim etiketiyle kullanıcının oturumu bilgisi dışında kapatılabilir (Login/Logout CSRF); bu yüzden 51–53. satırlarda CSRF tokenlı POST formu kullandık.",
                narration=(
                    "İkinci sahnede sol tarafta templates klasöründeki base nokta html dosyasının 40 ile 88. satırlarına "
                    "bakalım. Projemizdeki yedi HTML sayfasının tamamı bu ana şablondan kalıtım alıyor. 75. satırdaki "
                    "block content alanı her sayfanın kendi içeriğini yerleştirdiği yerdir. 65 ile 72. satırlarda ise "
                    "sunucudan gelen başarı ve hata bildirimleri ekrana basılıyor. Burada çok önemli bir güvenlik detayı "
                    "var: Jinja2'de çift süslü parantez ile yazılan her veri otomatik olarak HTML kaçışından yani "
                    "auto-escaping mekanizmasından geçer; bu da XSS saldırılarının arayüzdeki ilk savunma hattıdır. "
                    "Bir de 51 ve 52. satırlara dikkat et: Personel çıkış butonu bile sıradan bir link değil, gizli CSRF "
                    "tokenı içeren bir POST formudur."
                ),
            ),
            SceneSpec(
                title="3. Kod: Fotoğraflı Talep Formu ve Takip / Yazdırma Kartı",
                subtitle="create_request.html (L26–32, L98–112) & track_request.html (L52–98)",
                code_excerpts=[
                    CodeExcerpt("templates/create_request.html", 26, 31, highlight_lines=[27, 28]),
                    CodeExcerpt("templates/create_request.html", 98, 112, highlight_lines=[100, 104]),
                    CodeExcerpt("templates/track_request.html", 52, 65, highlight_lines=[52, 56]),
                    CodeExcerpt("templates/track_request.html", 90, 99, highlight_lines=[94]),
                ],
                what_it_does=[
                    "create_request.html 27. satırdaki enctype='multipart/form-data' tarayıcının dosya baytlarını sunucuya göndermesi için zorunludur.",
                    "100–106. satırlar kullanıcıya yalnızca .jpg, .jpeg, .png ve .webp seçtiren opsiyonel dosya alanını sunar.",
                    "track_request.html 52–65. satırlar başvuruda fotoğraf varsa güvenli static/uploads/ yolundan önizleme ve yeni sekmede büyütme linki gösterir.",
                    "94. satırdaki data-print-summary butonu inline onclick kullanmadan başvuru özetini yazdırır."
                ],
                how_to_explain="Talep formuna multipart/form-data ve accept kısıtlı dosya alanı ekledim; takip ekranında hem saha fotoğrafı hem de inline JS kullanmadan çalışan Başvuru Özetini Yazdır butonu yer alıyor.",
                jury_q="Formda accept='.jpg,.png,.webp' yazdınız, bu tek başına dosya yükleme güvenliği için yeterli mi?",
                jury_a="Hayır hocam, accept sadece kullanıcı deneyimi için dosya penceresini filtreler; gerçek güvenlik sunucu tarafında Muhammed Sefa'nın yazdığı 2 MB limit ve magic-byte doğrulamasıyla sağlanır.",
                narration=(
                    "Üçüncü sahnede vatandaşın etkileşime girdiği iki şablonu inceliyoruz. Sol üstte create request nokta "
                    "html'in 27. satırına bak: Form etiketinde enctype eşittir multipart slash form-data tanımlı. Bu "
                    "öznitelik olmazsa tarayıcı fotoğrafın kendisini değil sadece dosya adını yollar. 100 ile 106. satırlarda "
                    "ise opsiyonel saha fotoğrafı input alanımız var ve accept özniteliğiyle yalnızca geçerli görsel "
                    "uzantılarını öneriyor. Sol altta ise track request nokta html'i görüyorsun. 52. satırda eğer talebin "
                    "bir fotoğrafı varsa img etiketiyle ekranda gösteriliyor ve tıklandığında tam boyut açılıyor. En altta "
                    "94. satırda ise Başvuru Özetini Yazdır butonu var; dikkat edersen üzerinde onclick yazmıyor, yerine "
                    "data print summary özniteliği kullandık ki katı CSP politikamızı bozmayalım."
                ),
            ),
            SceneSpec(
                title="4. Kod: static/style.css — Kurumsal Tema ve @media print",
                subtitle="static/style.css (L8–L26 & L824–L868)",
                code_excerpts=[
                    CodeExcerpt("static/style.css", 8, 26, highlight_lines=[9, 11, 12]),
                    CodeExcerpt("static/style.css", 824, 868, highlight_lines=[825, 832, 840, 855, 863]),
                ],
                what_it_does=[
                    "8–26. satırlar CSS özel değişkenleriyle (:root) kurumsal renk paletini (koyu lacivert #0f2a44, mavi #1d4e89, altın #c99e32) tek noktadan yönetir.",
                    "824–868. satırlardaki @media print bloğu vatandaş 'Başvuru Özetini Yazdır' butonuna bastığında devreye girer.",
                    "832–842. satırlar baskıda gereksiz olan uyarı bandını, üst menüyü, arama kutusunu, butonları ve footer'ı gizler (display: none).",
                    "855–865. satırlar sadece resmi başvuru özetini temiz A4 çerçevesi ve resmi başlıkla kağıda/PDF'e basar."
                ],
                how_to_explain="CSS değişkenleriyle tutarlı kurumsal tema kurdum; @media print kuralları sayesinde vatandaş sorgulama sayfasını yazdırdığında navigasyon ve butonlar kaybolur, sadece temiz bir resmi başvuru özeti çıkar.",
                jury_q="Yazdırırken renkli durum adımlarının beyaz çıkmasını CSS'te nasıl engellediniz?",
                jury_a="864–865. satırlarda .status-step.active sınıfına print-color-adjust: exact ve -webkit-print-color-adjust: exact ile koyu kenarlık ekleyerek baskıda aşamaların net görünmesini sağladık.",
                narration=(
                    "Dördüncü sahnede static klasöründeki style nokta css dosyamıza bakalım. 8 ile 26. satırlar arasında "
                    "CSS custom properties yani kök renk değişkenlerimiz var. Kurumsal Batman Belediyesi tonları olan koyu "
                    "lacivert, mavi ve altın rengi tek noktadan yönetiliyor. Alt kısımda ise 824 ile 868. satırlar "
                    "arasındaki media print kurallarını görüyorsun. Vatandaş takip ekranında Başvuru Özetini Yazdır "
                    "butonuna bastığında bu blok devreye giriyor. 832 ile 842. satırlar arasındaki seçiciler; üstteki "
                    "uyarı şeridini, site başlığını, arama formunu, butonları ve alt bilgiyi baskıda tamamen gizliyor. "
                    "855. satırdaki print only header ise sadece yazdırırken görünür olup kağıdın tepesine resmi başvuru "
                    "özeti başlığını koyuyor. Böylece harici bir PDF kütüphanesine gerek kalmadan tertemiz çıktı alınıyor."
                ),
            ),
            SceneSpec(
                title="5. Kod: static/app.js — Katı CSP Uyumlu Minimal Vanilla JS",
                subtitle="static/app.js (L1–L30) — Sıfır Inline Script",
                code_excerpts=[
                    CodeExcerpt("static/app.js", 1, 30, highlight_lines=[3, 4, 12, 24, 26, 27]),
                ],
                what_it_does=[
                    "Tüm portalın JavaScript kodu harici kütüphane olmadan sadece 30 satır saf Vanilla JS'dir.",
                    "4–22. satırlar [data-copy-target] butonlarına tıklandığında üretilen BTM-2026-XXXX takip kodunu navigator.clipboard ile tek tıkla panoya kopyalar.",
                    "24–29. satırlar [data-print-summary] butonlarına tıklandığında window.print() çağırır.",
                    "HTML içine onclick=... yazılmadığı için Content-Security-Policy (script-src 'self') başlığıyla %100 uyumludur."
                ],
                how_to_explain="Sadece 30 satırlık saf Vanilla JS ile takip kodu kopyalama ve yazdırma işlevlerini harici dosyadan bağladım; HTML içinde hiç inline JavaScript kullanmadığımız için katı CSP kuralımız hiç kırılmıyor.",
                jury_q="Neden HTML içine direkt onclick='window.print()' yazmadınız da ayrı JS dosyası oluşturdunuz?",
                jury_a="Güvenlik politikamızda Content-Security-Policy: script-src 'self' başlığı aktif. Inline onclick yazsaydık tarayıcı CSP nedeniyle kodu engellerdi; data-print-summary + app.js yaklaşımı hem temiz hem güvenlidir.",
                narration=(
                    "Beşinci sahnede static klasöründeki app nokta js dosyasının tamamını, yani sadece 30 satırlık "
                    "JavaScript kodumuzu görüyorsun. İlk bölüm olan 4 ile 22. satırlar arasında takip kodu kopyalama "
                    "yardımcısı var. Vatandaş yeni talep oluşturduğunda karşısına çıkan BTM-2026 kodunu tek tıkla "
                    "kopyalayabiliyor ve buton 1.8 saniyeliğine Kopyalandı yazısına dönüyor. 24 ile 29. satırlarda ise "
                    "data print summary özniteliğine sahip yazdırma butonlarını dinleyip tarayıcının window nokta print "
                    "penceresini açıyoruz. Hoca neden butonun içine direkt onclick yazmadınız diye sorarsa cevabın hazır: "
                    "Çünkü katı Content Security Policy kuralımız olan script src self inline JavaScript'i güvenlik "
                    "nedeniyle engeller; bu yöntemle hem UX hem güvenlik aynı anda sağlanmış olur."
                ),
            ),
            SceneSpec(
                title="6. Kod: GROUP BY ve Saf Inline SVG İstatistik Grafikleri",
                subtitle="app.py (L792–L817) & templates/admin_panel.html (L152–L189)",
                code_excerpts=[
                    CodeExcerpt("app.py", 792, 816, highlight_lines=[794, 796, 798, 810, 811]),
                    CodeExcerpt("templates/admin_panel.html", 154, 188, highlight_lines=[158, 162, 177, 181]),
                ],
                what_it_does=[
                    "app.py 792–800. satırlar SQLite GROUP BY neighborhood sorgusuyla her mahallenin toplam ve çözülen talep sayısını tek sorguda hesaplar.",
                    "810–811. satırlar en yoğun mahalleye göre her çubuğun piksel genişliğini (max 340 px) sunucu tarafında orantılar.",
                    "admin_panel.html 158–166 ve 177–185. satırlar harici JS olmadan saf inline <svg> içindeki <rect> ve <text> elemanlarıyla yatay çubuk grafikleri çizer.",
                    "Inline style='width:...' yerine SVG width='{{ item.bar_width }}' özniteliği kullanıldığı için katı style-src 'self' CSP kuralını ihlal etmez!"
                ],
                how_to_explain="Yönetim panelindeki İstatistikler sekmesinde SQLite GROUP BY verilerini sunucuda 340 piksele ölçekleyip harici grafik kütüphanesi olmadan saf inline SVG ile çizdik; böylece katı CSP altında dahi kusursuz çalışıyor.",
                jury_q="Çubuk genişliğini neden HTML <div style='width:60%'> yerine SVG <rect width='...'> ile yaptınız?",
                jury_a="Çünkü CSP başlığımız style-src 'self' kuralına sahip; HTML üzerinde inline style özniteliği tarayıcı tarafından engellenir. SVG'nin kendi geometrik width özniteliği ise CSP'yi ihlal etmeden çizilir.",
                narration=(
                    "Altıncı sahne ikinci yarıdaki en havalı mühendislik çözümlerimizden biri: Harici grafik kütüphanesi "
                    "olmadan saf inline SVG istatistik grafikleri. Sol üstte app nokta py'nin 792 ile 816. satırlarını "
                    "görüyorsun. SQLite üzerinde GROUP BY neighborhood sorgusuyla her mahalledeki toplam ve çözülen "
                    "başvuru sayılarını hesaplıyoruz. 811. satırda ise en yüksek değere oranlayarak her çubuğun genişliğini "
                    "340 piksel üzerinden hesaplıyoruz. Sol altta admin panel nokta html'in 158 ve 177. satırlarına bak: "
                    "Hiç JavaScript yok! Sadece saf inline SVG etiketi içinde gri arka plan çubuğu ve onun üstüne binen "
                    "lacivert veri çubuğu var. Burada müthiş bir CSP detayı da var: HTML div üzerinde inline style width "
                    "yazsaydık style src self kuralına takılırdı; SVG rect width özniteliği sayesinde güvenlik başlığını "
                    "hiç gevşetmeden tertemiz vektör grafikler ürettik."
                ),
            ),
            SceneSpec(
                title="7. Kod: /panel/disa-aktar/csv — UTF-8 BOM Excel Dışa Aktarım",
                subtitle="app.py (L875–L952) — Türkçe Karakter Uyumu ve Audit Kaydı",
                code_excerpts=[
                    CodeExcerpt("app.py", 875, 952, highlight_lines=[876, 898, 900, 922, 938, 949]),
                ],
                what_it_does=[
                    "876. satır @login_required ile CSV indirmeyi sadece yetkili personel ve admin ile sınırlar.",
                    "898. satırda output.write('\\ufeff') ile dosya başına UTF-8 BOM eklenir; bu sayede Microsoft Excel ğ, ş, ı, İ, ö, ü, ç harflerini bozmadan açar.",
                    "920–934. satırlarda her hücre Sefa'nın yazdığı sanitize_csv_cell() fonksiyonundan geçirilerek CSV Injection engellenir.",
                    "938–945. satırlar indirilen satır sayısını audit_logs tablosuna CSV_EXPORT olarak kaydeder; 949. satır indirilebilir dosya başlığıyla yanıt döner."
                ],
                how_to_explain="Yönetim panelinden tek tıkla indirilen CSV raporu, başına UTF-8 BOM eklediğimiz için Excel'de Türkçe karakterleri bozmaz; her hücre formül enjeksiyonuna karşı temizlenir ve işlem audit_logs'a yazılır.",
                jury_q="Excel'de açılan CSV dosyasında Türkçe karakterler normalde neden bozulur, siz nasıl çözdünüz?",
                jury_a="Excel, BOM işareti olmayan UTF-8 CSV dosyalarını varsayılan olarak Windows-1254/ANSI kodlamasıyla açmaya çalışır; 898. satırda \\ufeff (UTF-8 BOM) ekleyerek Excel'in dosyayı doğrudan UTF-8 tanımasını sağladık.",
                narration=(
                    "Yedinci sahnede app nokta py'nin 875 ile 952. satırları arasındaki CSV dışa aktarım rotasına bakalım. "
                    "Belediye yöneticisi veya personeli tüm talepleri tek tıkla Excel raporu olarak indirebiliyor. 898. "
                    "satıra özellikle dikkat et: output nokta write ters bölü u f e f f, yani UTF-8 BOM karakteri yazıyoruz. "
                    "Bunu koymasaydık Microsoft Excel dosyayı açarken ş, ğ, ı, İ gibi Türkçe karakterleri bozuk gösterecekti. "
                    "920 ile 934. satırlar arasında ise her bir hücre Muhammed Sefa'nın yazdığı sanitize csv cell "
                    "fonksiyonundan geçiriliyor ki kötü niyetli bir vatandaşın yazdığı Excel formülü çalışmasın. 938. "
                    "satırda bu dışa aktarım işlemi CSV EXPORT adıyla denetim günlüğüne kaydediliyor ve 949. satırda "
                    "tarih damgalı bir dosya olarak tarayıcıya indiriliyor."
                ),
            ),
            SceneSpec(
                title="8. Berat İçin Jüri Savunma Soruları (1–3)",
                subtitle="CSP Uyumu, Inline SVG, UTF-8 BOM ve Jinja2 XSS",
                overview_cards=[
                    ("Soru 1: Neden Chart.js veya Bootstrap CDN kullanmadınız?", [
                        "İnternetsiz laboratuvarda sıfır bozulma, çok düşük sayfa boyutu ve harici script/CSS yüklenmediği için maksimum CSP güvenliği."
                    ]),
                    ("Soru 2: Katı CSP (style-src 'self', script-src 'self') arayüz tasarımınızı nasıl etkiledi?", [
                        "HTML içine hiç onclick veya style=... yazmadık. Olayları static/app.js'de data-* öznitelikleriyle, grafikleri ise SVG width özniteliğiyle kurguladık."
                    ]),
                    ("Soru 3: Jinja2 şablonlarında XSS nasıl engelleniyor, test edildi mi?", [
                        "{{ degisken }} ifadeleri varsayılan auto-escaping ile <script> etiketini &lt;script&gt; metnine çevirir; test_15 bunu otomatik doğrular."
                    ]),
                ],
                what_it_does=[
                    "Arayüz sorumlusu olarak sadece 'renk seçtim' değil, 'CSP uyumlu SVG, data-* JS ve auto-escaping UX tasarladım' demek hocadan çok yüksek mühendislik puanı getirir.",
                    "Canlı demoda /talep-olustur, /talep-sorgula (yazdırma), /panel?sekme=istatistikler ve CSV indirme adımlarını bizzat sen yöneteceksin."
                ],
                how_to_explain="Arayüz katmanında hem mobil duyarlılık ve yazdırma kolaylığı sağladım hem de sıfır inline JS / sıfır inline CSS yaklaşımıyla güvenlik politikamıza %100 uyum korudum.",
                jury_q="Sayfalarınız mobil telefonda nasıl görünüyor?",
                jury_a="static/style.css 807. satırdaki @media (max-width: 768px) kuralıyla tüm ızgaralar (hero-box, stats-grid, form-grid, status-steps) tek sütuna düşer ve tablolar yatay kaydırılabilir wrapper içindedir.",
                narration=(
                    "Sekizinci sahnede sana gelebilecek en kritik üç teknik soruyu netleştirelim. Birinci soru: Neden "
                    "Chart js veya Bootstrap kullanmadınız? Cevabın: Çevrimdışı ortamda sıfır kırılma, hafif sayfa boyutu "
                    "ve dış kütüphane kaynaklı CSP gevşetmesi yapmamak için. İkinci soru: Katı CSP politikası senin arayüz "
                    "kodunu nasıl etkiledi? Cevabın çok güçlü: HTML içine hiçbir inline onclick veya inline style "
                    "yazmadık; butonları static app js içinde data öznitelikleriyle, çubuk grafikleri ise inline SVG "
                    "geometrisiyle çözdük. Üçüncü soru: Arayüzde XSS koruması nerede? Jinja2 şablonlarının varsayılan "
                    "auto-escaping mekanizması tüm kullanıcı girdilerini kaçırıyor ve bu test 15 ile kanıtlanmış durumda."
                ),
            ),
            SceneSpec(
                title="9. Canlı Demo Akışın ve Muhammed Sefa'ya Geçiş",
                subtitle="Vatandaş Akışı + SVG/CSV Gösterimi ve Söz Devri",
                overview_cards=[
                    ("Canlı Demoda Senin Göstereceğin 4 Net Adım", [
                        "1. /talep-olustur: Mahalle ve kategori seçip gerçek bir PNG/JPG saha fotoğrafıyla başvuru gönder, kodu Kopyala butonuyla kopyala.",
                        "2. /talep-sorgula: Kodu yapıştır, yüklenen fotoğrafı ve 'Başvuru Özetini Yazdır' (Ctrl+P) temiz önizlemesini göster.",
                        "3. /panel?sekme=istatistikler: Mahalle ve kategori yoğunluk SVG grafiklerini ve genel çözüm oranını göster.",
                        "4. 'CSV Dışa Aktar' butonuna basıp UTF-8 BOM'lu Türkçe karakter destekli dosyanın indiğini göster."
                    ]),
                    ("Sunumda Muhammed Sefa'ya Akıcı Geçiş Cümlesi", [
                        "\"Arayüz, saf inline SVG istatistikler ve CSV dışa aktarım modüllerimizin arkasındaki OWASP güvenlik katmanını, temel algoritmalarımızı ve 21/21 otomatik sızma testi sonuçlarımızı anlatması için sözü Muhammed Sefa Şimşek'e bırakıyorum.\""
                    ]),
                ],
                what_it_does=[
                    "Soru 4 & 5 hatırlatması: enctype='multipart/form-data' dosya baytlarını taşımak için, \\ufeff UTF-8 BOM ise Excel'de Türkçe karakterleri korumak için zorunludur.",
                    "Canlı demoda yazdırma önizlemesini 3 saniye açıp kapatman jürinin çok ilgisini çeker."
                ],
                how_to_explain="Arayüz, inline SVG grafikler ve CSV dışa aktarım katmanımızı özetledim; şimdi tüm bunları koruyan OWASP güvenlik katmanı ve 21/21 test sonuçlarımız için sözü Muhammed Sefa Şimşek'e bırakıyorum.",
                jury_q="Panelde çok fazla mahalle olursa SVG grafiğiniz taşar mı?",
                jury_a="Hayır hocam; admin_panel.html 157. satırda n_height = 30 + (neighborhood_stats|length * 36) formülüyle SVG yüksekliği mahalle sayısına göre dinamik hesaplanır, asla taşmaz.",
                narration=(
                    "Dokuzuncu ve son sahnende canlı demoda göstereceğin akışı ve geçiş cümleni özetleyelim. Canlı demoda "
                    "dört net hareketin var: Önce talep oluştur sayfasında gerçek bir görsel seçip başvuru oluşturacak ve "
                    "Kopyala butonunu göstereceksin. Sonra talep sorgula ekranında fotoğrafı ve Başvuru Özetini Yazdır "
                    "butonunun temiz baskı önizlemesini açacaksın. Ardından yönetim panelinde İstatistikler sekmesine "
                    "tıklayıp saf inline SVG mahalle ve kategori grafiklerini, son olarak da CSV Dışa Aktar butonunu "
                    "göstereceksin. Unutma, SVG yüksekliğimiz de mahalle sayısına göre dinamik hesaplandığı için hiç "
                    "taşmıyor. Slayt 9'u bitirirken sözü şöyle devret: Arayüz, inline SVG grafikler ve dışa aktarım "
                    "modüllerimizin arkasındaki OWASP güvenlik katmanını, algoritmaları ve 21 test sonuçlarımızı anlatması "
                    "için sözü Muhammed Sefa Şimşek'e bırakıyorum. Başarılar Berat!"
                ),
            ),
        ],
    )

    # =========================================================================
    # 4. MUHAMMED SEFA ŞİMŞEK (10 Sahne — OWASP Güvenlik, Algoritmalar & 21 Test)
    # =========================================================================
    sefa_spec = MemberVideoSpec(
        output_filename="04_Muhammed_Sefa_Simsek_Egitim_Videosu.mp4",
        member_name="Muhammed Sefa Şimşek",
        role_title="Güvenlik Mimarisi (OWASP), Algoritmalar & Otomatik/Sızma Testi",
        voice="tr-TR-AhmetNeural",
        scenes=[
            SceneSpec(
                title="1. Rolün ve OWASP Top 10 Güvenlik Mimarisi Haritası",
                subtitle="Slayt 7, 8 ve 10 — Savunma Derinliği (Defense in Depth)",
                overview_cards=[
                    ("Yeni Görev Dağılımındaki Kapsamın (En Güçlü Teknik Savunma)", [
                        "app.py Güvenlik Katmanı: PBKDF2-SHA256, HMAC CSRF, Fixed-Window IP Rate-Limiting, RBAC, Magic-Byte doğrulama, CSV Injection, ProxyFix, CSP/güvenlik başlıkları ve audit_logs.",
                        "Temel Algoritmalar: Çakışma kontrollü benzersiz takip kodu, sabit pencereli rate-limit ve magic-byte algılama.",
                        "Otomatik Doğrulama & Sızma Testleri: tests/test_portal.py (izole geçici DB üzerinde 21/21 test — %100 OK)."
                    ]),
                    ("OWASP Top 10 Eşleştirmesi (Ekstra Puan Katmanı)", [
                        "A01 Broken Access Control -> RBAC (@login_required, @admin_required, personel Audit 403).",
                        "A02 Cryptographic Failures -> PBKDF2-SHA256 + 16B Salt, ortam değişkenli FLASK_SECRET_KEY.",
                        "A03 Injection (SQLi/XSS/CSV) & A04 Insecure Upload (Magic-Byte) & A05 Misconfig (CSP/ProxyFix) & A07 Auth (CSRF/Rate-Limit) & A09 Logging (audit_logs)."
                    ]),
                ],
                what_it_does=[
                    "Derste ekstra puan getiren tüm OWASP güvenlik prosedürleri ve bunu kanıtlayan 21 maddelik otomatik sızma testi senin alanında.",
                    "Her güvenlik iddiasını sadece teoride anlatmıyor, app.py'deki gerçek satırla ve test_portal.py'deki gerçek testle kanıtlıyorsun.",
                    "Sunumda Berat'tan sözü alıp Slayt 7, Slayt 8 ve Slayt 10'u anlatacak, sonra kapanış için Ali Eren'e devredeceksin."
                ],
                how_to_explain="Güvenliği sonradan yama olarak değil, OWASP Top 10 standartlarına göre uygulamanın çekirdeğine yerleştirdim ve her bir önlemi 21 maddelik otomatik birim, entegrasyon ve sızma testiyle doğruladım.",
                jury_q="Savunma derinliği (Defense in Depth) kavramını bu projede nasıl uyguladınız?",
                jury_a="Hiçbir korumayı tek katmana bırakmadık: Örneğin XSS'e karşı hem Jinja2 auto-escaping hem katı CSP başlığı hem de HttpOnly çerez var; dosya yüklemede hem 2 MB limit hem uzantı beyaz listesi hem magic-byte hem rastgele dosya adı var.",
                narration=(
                    "Merhaba Muhammed Sefa. Bu kapsamlı kod eğitim videosunda senin sorumlu olduğun OWASP güvenlik "
                    "katmanının, temel algoritmaların ve 21 maddelik otomatik sızma testi paketinin tamamını gerçek kod "
                    "satırlarıyla inceleyeceğiz. Projemizde jüriyi en çok etkileyecek teknik ve ekstra puanlık kısım "
                    "senin elinde. Sunumda Berat'tan sözü alıp Slayt 7'deki algoritmaları, Slayt 8'deki OWASP Top 10 "
                    "güvenlik prosedürlerini ve Slayt 10'daki 21'de 21 test sonuçlarımızı anlatacaksın. Önemli bir "
                    "strateji: Güvenlikten bahsederken hep savunma derinliği yani Defense in Depth vurgusu yap. Çünkü "
                    "biz hiçbir saldırıyı tek bir kontrole bırakmadık; her tehdit için birden fazla katman kurduk ve "
                    "hepsini otomatik sızma testleriyle kanıtladık."
                ),
            ),
            SceneSpec(
                title="2. Kod: PBKDF2-SHA256 + 16 Bayt Salt Parola Güvenliği",
                subtitle="database.py (L142–L150) & app.py (L668–L695)",
                code_excerpts=[
                    CodeExcerpt("database.py", 142, 150, highlight_lines=[144, 145]),
                    CodeExcerpt("app.py", 666, 694, highlight_lines=[672, 674, 675, 676]),
                ],
                what_it_does=[
                    "database.py 144–145. satırlar parolaları asla düz metin veya zayıf MD5/SHA1 ile değil, PBKDF2-SHA256 ve her kullanıcıya özel 16 bayt rastgele tuz (salt) ile hashler.",
                    "app.py 672. satır giriş sırasında check_password_hash() ile sabit zamanlı doğrulama yapar.",
                    "674. satırda session.clear() çağrılarak Session Fixation (oturum sabitleme) saldırısı önlenir ve oturum yeniden başlatılır.",
                    "675. satırda session.permanent = True ile 30 dakikalık oturum zaman aşımı aktif edilir."
                ],
                how_to_explain="Parolalar PBKDF2-SHA256 + 16 bayt salt ile hashlenerek saklanır; başarılı girişte session.clear() ile oturum yenilenir ve 30 dakikalık süre tanımlanır.",
                jury_q="Neden düz SHA-256 değil de PBKDF2-SHA256 ve salt kullandınız?",
                jury_a="Düz SHA-256 çok hızlı olduğu için GPU ile saniyede milyarlarca deneme yapılabilir ve aynı parolalar aynı hashi üretir. PBKDF2 yüz binlerce iterasyonla kaba kuvveti yavaşlatır, 16 bayt rastgele salt ise gökkuşağı tablosu (rainbow table) saldırısını imkansız kılar.",
                narration=(
                    "İkinci sahnede parola güvenliği ve oturum başlatma koduna bakalım. Sol üstte database nokta py'nin "
                    "144 ve 145. satırlarında generate password hash çağrısını görüyorsun. Yöntem olarak pbkdf2 sha256 "
                    "ve 16 baytlık rastgele salt kullanıyoruz. Hoca neden düz SHA-256 veya MD5 kullanmadınız diye "
                    "sorarsa cevabın net: Düz SHA-256 çok hızlıdır ve brute-force saldırılarına açıktır; PBKDF2 ise "
                    "yüz binlerce iterasyonla hesaplamayı kasıtlı yavaşlatır, salt ise aynı parolaya sahip iki kullanıcının "
                    "bile tamamen farklı hash üretmesini sağlar. Sol altta app nokta py 672. satırda check password hash "
                    "ile doğrulama yapıyoruz. 674. satırdaki session nokta clear satırını da mutlaka vurgula: Başarılı "
                    "girişte eski oturumu temizleyerek Session Fixation saldırısını engelliyoruz."
                ),
            ),
            SceneSpec(
                title="3. Kod: Sabit Zamanlı HMAC CSRF Koruması",
                subtitle="app.py (L178–L202) — generate_csrf_token & validate_csrf",
                code_excerpts=[
                    CodeExcerpt("app.py", 178, 202, highlight_lines=[183, 184, 189, 198, 200, 201]),
                ],
                what_it_does=[
                    "183–184. satırlar her oturum için kriptografik olarak güvenli 32 baytlık (64 hex karakter) rastgele CSRF token üretir.",
                    "189. satır fonksiyonu Jinja2 global alanına kaydeder; tüm HTML formlarında {{ csrf_token() }} olarak gizli alana basılır.",
                    "198–201. satırlar her POST isteğinde oturumdaki token ile formdan gelen tokenı hmac.compare_digest() ile karşılaştırır.",
                    "Token eksik veya hatalıysa abort(403) ile istek anında reddedilir (test_16 ile kanıtlı)."
                ],
                how_to_explain="Her oturuma secrets.token_hex(32) ile tahmin edilemez CSRF token üretip tüm POST rotalarında zamanlama saldırısına dayanıklı hmac.compare_digest ile doğruluyoruz; geçersiz istekler HTTP 403 alır.",
                jury_q="CSRF karşılaştırmasında normal == operatörü yerine neden hmac.compare_digest() kullandınız?",
                jury_a="Normal == operatörü ilk eşleşmeyen karakterde döngüden çıkar; bu mikrosaniye farkı zamanlama saldırısına (timing attack) kapı aralar. hmac.compare_digest() tüm baytları sabit sürede karşılaştırır.",
                narration=(
                    "Üçüncü sahnede app nokta py'nin 178 ile 202. satırları arasındaki CSRF koruma katmanını inceliyoruz. "
                    "184. satırda secrets nokta token hex 32 ile kriptografik olarak tahmin edilemez bir oturum jetonu "
                    "üretiyoruz. 189. satırda bunu Jinja2'ye global fonksiyon olarak tanımlıyoruz ki Berat'ın yazdığı tüm "
                    "HTML formları bu tokenı gizli alan olarak sunucuya geri gönderebilsin. 192. satırdaki validate csrf "
                    "fonksiyonu tüm POST rotalarının ilk satırında çalışır. 200. satıra dikkat et: İki tokenı normal "
                    "çift eşittir ile değil, hmac nokta compare digest ile karşılaştırıyoruz. Bunun sebebi zamanlama "
                    "saldırılarını yani timing attack sızıntısını önlemektir. Token yoksa veya uyuşmuyorsa 201. satır "
                    "doğrudan HTTP 403 Forbidden döndürür."
                ),
            ),
            SceneSpec(
                title="4. Kod: Sabit Pencereli IP Rate-Limiting ve ProxyFix",
                subtitle="app.py (L85–L90 & L118–L175) — Brute-Force 429 & Gerçek IP",
                code_excerpts=[
                    CodeExcerpt("app.py", 85, 89, highlight_lines=[86, 87]),
                    CodeExcerpt("app.py", 127, 174, highlight_lines=[135, 137, 157, 165, 166, 167]),
                ],
                what_it_does=[
                    "86–87. satırlar BEHIND_PROXY=1 ortamında Werkzeug ProxyFix(x_for=1, x_proto=1, x_host=1) uygulayarak Nginx/Render arkasında gerçek istemci IP'sini request.remote_addr'a taşır.",
                    "127–146. satırlar (is_ip_blocked) IP'nin aktif kilidi varsa kalan saniyeyi döndürür; 300 sn penceresi dolduysa sayacı sıfırlar.",
                    "149–170. satırlar (record_failed_login) 300 sn içinde 5 hatalı giriş olursa IP'yi 300 sn kilitler ve login rotasında HTTP 429 + RATE_LIMIT_BLOCK audit kaydı üretir.",
                    "Karmaşıklığı O(1) zaman, O(aktif IP) bellektir; harici Redis olmadan çalışır."
                ],
                how_to_explain="Kaba kuvvet saldırısına karşı bellek içi O(1) sabit pencereli rate-limiter yazdık (5 hata / 5 dk kilit / HTTP 429). Bulut veya Nginx arkasında herkesin 127.0.0.1 görünmemesi için de ProxyFix ekledik.",
                jury_q="Neden request.headers.get('X-Forwarded-For') diyerek doğrudan başlığı okumadınız da ProxyFix kullandınız?",
                jury_a="Ham X-Forwarded-For başlığına doğrudan güvenilirse saldırgan her istekte sahte başlık yollayıp rate-limit'i aşabilir. ProxyFix(x_for=1) yalnızca güvenilen tek reverse proxy'nin eklediği gerçek istemci IP'sini çözer.",
                narration=(
                    "Dördüncü sahnede brute-force korumamızı ve canlı yayındaki kritik ProxyFix çözümümüzü görüyoruz. "
                    "Sol üstte 86 ve 87. satırlarda BEHIND PROXY bir ise ProxyFix middleware'i devreye giriyor. Bu çok "
                    "önemli: Render veya Nginx arkasında tüm bağlantılar sunucuya yerel proxy üzerinden gelir. ProxyFix "
                    "olmazsa rate-limiter herkesi tek bir IP sanır ve bir kişinin hatasında tüm belediyeyi kilitler. "
                    "Öte yandan ham X-Forwarded-For başlığına körü körüne güvenmek de IP sahteciliğine yol açar; ProxyFix "
                    "bu sorunu güvenli şekilde çözer. Sol altta 127 ile 174. satırlar arasında sabit pencereli algoritmamız "
                    "var: Aynı IP'den 300 saniye içinde 5 hatalı giriş olursa 166. satırda kilit zamanı atanır, sistem HTTP "
                    "429 döndürür ve audit logs tablosuna RATE LIMIT BLOCK kaydı düşer."
                ),
            ),
            SceneSpec(
                title="5. Kod: Güvenlik Başlıkları (CSP), RBAC ve Audit Logs",
                subtitle="app.py (L204–L270) — apply_security_headers, @admin_required & Audit",
                code_excerpts=[
                    CodeExcerpt("app.py", 204, 270, highlight_lines=[212, 213, 215, 222, 235, 242, 243, 261]),
                ],
                what_it_does=[
                    "204–219. satırlar (@app.after_request) her HTTP yanıtına X-Frame-Options: DENY (Clickjacking), X-Content-Type-Options: nosniff ve katı Content-Security-Policy (img-src 'self' data:) ekler.",
                    "222–246. satırlar @login_required ve @admin_required RBAC dekoratörlerini tanımlar; yetkisiz rol HTTP 403 alır.",
                    "panel() içinde ayrıca personel rolü URL'den ?sekme=denetim yazsa dahi HTTP 403 döndürülür (test_20 ile kanıtlı).",
                    "249–270. satırlar tüm kritik olayları (giriş, hata, kilit, değişiklik, CSV_EXPORT) değişmez audit_logs tablosuna kaydeder."
                ],
                how_to_explain="Her yanıtta clickjacking ve MIME sniffing başlıkları ile katı CSP ekleniyor; admin/personel ayrımı sunucu tarafında RBAC ile zorlanıyor ve tüm kritik olaylar IP damgalı audit_logs'a yazılıyor.",
                jury_q="Personel rolündeki bir kullanıcı arayüzde gizli olan Denetim sekmesine URL'yi elle yazarak girebilir mi?",
                jury_a="Hayır hocam; arayüzden gizlemek güvenlik değildir (security through obscurity). Sunucu tarafında panel() rotasında rol kontrolü yapılır ve personel /panel?sekme=denetim isterse doğrudan HTTP 403 Forbidden döner.",
                narration=(
                    "Beşinci sahnede app nokta py'nin 204 ile 270. satırları arasındaki üç kritik savunma mekanizmasını "
                    "görüyoruz. Birincisi 205. satırdaki apply security headers: Her HTTP yanıtına X-Frame-Options DENY "
                    "ekleyerek sitenin başka bir sitede iframe içine alınıp clickjacking yapılmasını önlüyoruz. nosniff "
                    "ile tarayıcının dosya türünü tahmin etmesini kapatıyoruz. 215. satırdaki Content Security Policy "
                    "ise yalnızca kendi sunucumuzdan gelen stil, script ve görsellere izin veriyor. İkincisi 222 ve 235. "
                    "satırlardaki RBAC dekoratörleri: Personel rolü adres çubuğuna elle sekme eşittir denetim yazsa bile "
                    "sunucu 403 Forbidden döndürüyor. Üçüncüsü 249. satırdaki log audit event fonksiyonu: Tüm girişleri, "
                    "kilitlenmeleri, talep güncellemelerini ve CSV indirmelerini IP adresiyle birlikte kayıt altına alıyor."
                ),
            ),
            SceneSpec(
                title="6. Kod: Magic-Byte Saha Fotoğrafı Güvenlik Algoritması",
                subtitle="app.py (L307–L369) — Sahte .php.jpg Reddi ve token_hex(12)",
                code_excerpts=[
                    CodeExcerpt("app.py", 307, 369, highlight_lines=[317, 319, 321, 336, 340, 344, 353, 360]),
                ],
                what_it_does=[
                    "336–338. satırlar uzantı beyaz listesi kontrolü (.jpg, .jpeg, .png, .webp) yapar.",
                    "340–345. satırlar 2 MB (MAX_PHOTO_BYTES) sınırı ve boş dosya kontrolü uygular; üstü HTTP 413 ile reddedilir.",
                    "307–323. satırlar (detect_magic_image_type) dosyanın ilk baytlarını okur: JPEG FF D8 FF, PNG 89 50 4E 47, WEBP RIFF....WEBP.",
                    "353. satır beyan edilen uzantı ile gerçek magic-byte tipinin eşleşmesini zorunlu kılar; 360. satır dosya adını secrets.token_hex(12) ile tamamen rastgele yeniden adlandırır."
                ],
                how_to_explain="Dosya yüklemede asla uzantıya güvenmiyoruz: Önce 2 MB sınır ve beyaz liste, sonra ilk baytlardan JPEG/PNG/WEBP magic-byte doğrulaması, son olarak da path traversal riskini yok etmek için secrets.token_hex(12) ile yeniden adlandırma uyguluyoruz.",
                jury_q="Dosya adını neden orijinal haliyle kaydetmeyip secrets.token_hex(12) ile değiştirdiniz?",
                jury_a="Kullanıcının gönderdiği dosya adı ../../app.py gibi path traversal karakterleri, Türkçe/boşluk sorunları veya aynı isimle başka vatandaşın fotoğrafını ezme riski taşıyabilir; 24 karakterlik rastgele hex ad tüm bu riskleri sıfırlar.",
                narration=(
                    "Altıncı sahne ikinci yarıdaki en kritik güvenlik kodumuz: app nokta py 307 ile 369. satırlar "
                    "arasındaki Magic-Byte görsel doğrulama algoritması. Bir saldırgan zararlı bir PHP betiğinin sonuna "
                    "nokta jpg ekleyip shell nokta php nokta jpg adıyla yüklemeye çalışırsa ne olur? 336. satırdaki "
                    "uzantı beyaz listesini geçse bile, 307. satırdaki detect magic image type fonksiyonuna takılır. "
                    "Çünkü bu fonksiyon dosyanın ilk baytlarına bakar: Gerçek bir JPEG mutlaka FF D8 FF ile, gerçek bir "
                    "PNG 89 50 4E 47 ile, gerçek bir WEBP ise RIFF ve WEBP imzasıyla başlamak zorundadır. PHP kodu bu "
                    "baytları taşımadığı için 353. satırda anında reddedilir. Geçerli görseller ise 360. satırda orijinal "
                    "dosya adı tamamen çöpe atılarak secrets token hex 12 ile rastgele yeniden adlandırılır."
                ),
            ),
            SceneSpec(
                title="7. Kod: Benzersiz Takip Kodu ve CSV Injection Sterilizasyonu",
                subtitle="app.py (L273–L305) — O(1) Takip Kodu & Formül Enjeksiyonu",
                code_excerpts=[
                    CodeExcerpt("app.py", 273, 305, highlight_lines=[280, 281, 283, 287, 291, 302, 303]),
                ],
                what_it_does=[
                    "273–291. satırlar (generate_unique_tracking_code) kriptografik secrets.randbelow(9000) + 1000 ile BTM-2026-XXXX üretir.",
                    "283–288. satırlar indeksli tracking_code sütununda O(1) çakışma kontrolü yapar; 25 denemede çakışma olursa 291. satır 6 haneli yedek koda geçer.",
                    "294–304. satırlar (sanitize_csv_cell) Excel'in formül olarak çalıştırabileceği =, +, -, @, \\t, \\r ile başlayan her hücrenin başına tek tırnak (') ekler.",
                    "Böylece bir vatandaş ad alanına =CMD|' /C calc'!A0 yazsa bile belediye personelinin bilgisayarında komut çalışmaz."
                ],
                how_to_explain="Takip kodunda random yerine kriptografik secrets modülü ve indeksli DB çakışma döngüsü kullandım; CSV çıktısında ise formül tetikleyen 6 karakteri tek tırnakla etkisizleştiren sanitize_csv_cell fonksiyonunu yazdım.",
                jury_q="Takip kodu üretirken neden Python'un standart random.randint yerine secrets.randbelow kullandınız?",
                jury_a="random modülü deterministik Mersenne Twister kullanır ve önceki kodlardan sonraki kodlar tahmin edilebilir; secrets işletim sisteminin kriptografik rastgele kaynağını kullanarak başka vatandaşların kodlarının tahmin edilmesini zorlaştırır.",
                narration=(
                    "Yedinci sahnede app nokta py'nin 273 ile 305. satırlarındaki iki temel algoritmamıza bakalım. "
                    "Üstte 273. satırdaki benzersiz takip kodu üretici var. Standart random yerine kriptografik secrets "
                    "modülüyle dört haneli sayı üretip BTM-2026 formatına sokuyoruz ve 283. satırda indeksli veritabanında "
                    "daha önce var mı diye O(1) hızında kontrol ediyoruz. 25 denemede çok nadir çakışma olursa 291. satır "
                    "otomatik 6 haneli yedek koda geçiyor. Altta 294. satırda ise CSV Injection yani formül enjeksiyonu "
                    "korumamız yer alıyor. Kötü niyetli biri talep konusuna eşittir, artı, eksi veya et işaretiyle "
                    "başlayan bir Excel formülü yazarsa, 302 ve 303. satırlar bu metnin başına tek tırnak koyarak "
                    "Excel'de formül çalışmasını tamamen engelliyor."
                ),
            ),
            SceneSpec(
                title="8. Kod: tests/test_portal.py — 21/21 Otomatik & Sızma Testi",
                subtitle="tests/test_portal.py (L42–69 & L423–502) — İzole DB ile Sızma Doğrulaması",
                code_excerpts=[
                    CodeExcerpt("tests/test_portal.py", 42, 60, highlight_lines=[46, 52, 53, 58]),
                    CodeExcerpt("tests/test_portal.py", 446, 502, highlight_lines=[446, 449, 466, 492, 501]),
                ],
                what_it_does=[
                    "42–60. satırlar (BasePortalTestCase) her test öncesi tempfile.TemporaryDirectory ile izole geçici SQLite DB ve geçici upload klasörü açar; gerçek belediye.db'ye hiç dokunmaz.",
                    "Paket 3 sınıftan oluşur: 6 Birim testi (UnitTests), 7 Entegrasyon testi (IntegrationTests) ve 8 Güvenlik/Sızma testi (SecurityPenetrationTests).",
                    "446–468. satırlar (test_18) <?php kodlu sahte shell.php.jpg dosyasının magic-byte ile reddedildiğini ve klasöre hiç yazılmadığını doğrular.",
                    "492–502. satırlar (test_20) personel rolünün /panel?sekme=denetim isteğinde HTTP 403 aldığını doğrular. Toplam sonuç: 21 / 21 OK (%100)."
                ],
                how_to_explain="Tüm güvenlik iddialarımızı izole geçici veritabanında çalışan 21 maddelik unittest paketiyle kanıtladık: SQLi, XSS, CSRF 403, Brute-Force 429, sahte PHP.jpg reddi ve personel Audit 403 dahil 21'de 21 geçti.",
                jury_q="Testleri çalıştırınca canlı demo veritabanımız veya yüklenen gerçek fotoğraflar bozulmuyor mu?",
                jury_a="Kesinlikle hayır; BasePortalTestCase.setUp() her testte geçici klasörde sıfır bir test_belediye.db oluşturup database.DB_PATH ve UPLOAD_FOLDER'ı oraya yönlendirir, tearDown() bitince eski yolları geri yükleyip geçici klasörü siler.",
                narration=(
                    "Sekizinci sahnede tüm güvenlik ve işlevsellik iddialarımızın bilimsel kanıtı olan tests klasöründeki "
                    "test portal nokta py dosyasına bakalım. 46 ile 58. satırlar arasındaki setUp metoduna dikkat et: "
                    "Her test çalışmadan önce geçici bir dizinde tamamen izole bir test veritabanı ve geçici upload "
                    "klasörü açıyoruz. Yani testleri laboratuvarda hocanın önünde çalıştırdığımızda gerçek demo "
                    "verilerimiz asla bozulmuyor. Alt kısımda sızma testlerimizden iki çarpıcı örnek görüyorsun: 446. "
                    "satırdaki test 18 gerçek bir PHP shell metnini shell nokta php nokta jpg adıyla yüklemeye çalışıyor "
                    "ve sunucunun reddedip klasörü boş bıraktığını doğruluyor. 492. satırdaki test 20 ise personel "
                    "hesabıyla giriş yapıp Audit Logs sekmesine gitmeye çalışıyor ve HTTP 403 aldığını kanıtlıyor. "
                    "Toplamda 6 birim, 7 entegrasyon ve 8 güvenlik testi olmak üzere 21 testin tamamı yüzde yüz geçiyor."
                ),
            ),
            SceneSpec(
                title="9. Muhammed Sefa İçin Jüri Savunma Soruları (1–3)",
                subtitle="SQLi, XSS, CSRF, Brute-Force ve Magic-Byte Derin Savunma",
                overview_cards=[
                    ("Soru 1: Saldırgan 5 kez hatalı şifre deneyip 6. denemede DOĞRU şifreyi girerse ne olur?", [
                        "Kilit süresi (300 sn) dolmadığı için 6. denemede doğru şifre girilse bile is_ip_blocked() engeller ve HTTP 429 döner (test_17 doğrular)."
                    ]),
                    ("Soru 2: Dosya yüklemede 5 MB boyutunda gerçek bir PNG gönderilirse ne olur?", [
                        "Flask MAX_CONTENT_LENGTH (2 MB) sınırı devreye girer, @app.errorhandler(413) kullanıcı dostu hata mesajıyla HTTP 413 döndürür ve dosya kaydedilmez (test_19)."
                    ]),
                    ("Soru 3: Sitede hem GET hem POST istekleri var, neden sadece POST'ta CSRF kontrolü yapıyorsunuz?", [
                        "GET istekleri yalnızca veri okur (durum değiştirmez). Veri yazan/değiştiren tüm rotalar (/talep-olustur, /giris, /cikis, /panel/talep-guncelle, /panel/duyuru-ekle) POST olup tamamı validate_csrf() ile korunur."
                    ]),
                ],
                what_it_does=[
                    "Her soruya 'app.py'de şu fonksiyonla çözdük ve test_portal.py'de test_XX ile kanıtladık' biçiminde cevap vermen seni jürinin gözünde çok öne çıkarır.",
                    "Canlı demoda personel hesabıyla /panel?sekme=denetim açıp 403 göstermek ve terminalde unittest çalıştırmak senin imza anın olacak."
                ],
                how_to_explain="Her saldırı vektörü için hem kod düzeyinde önlemimiz hem de bunu otomatik doğrulayan bir testimiz var: Brute-Force için test_17, sahte PHP.jpg için test_18, 2 MB üstü için test_19, RBAC 403 için test_20.",
                jury_q="Bellek içi LOGIN_ATTEMPTS sözlüğü çok fazla farklı IP gelirse şişmez mi?",
                jury_a="Güzel bir üretim noktası: is_ip_blocked() süresi dolan kayıtları temizliyor; çok yüksek trafikte ise aynı sabit pencereli mantık dışarıya Redis veya SQLite tablosuna taşınabilir. Ölçek ve yalınlık dengesi için bellek içi O(1) seçildi.",
                narration=(
                    "Dokuzuncu sahnede hocanın sana sorabileceği ilk üç zor güvenlik sorusunu çalışalım. Birinci soru: "
                    "Beş hatalı denemeden sonra altıncıda doğru şifre girilirse giriş açılır mı? Cevabın: Hayır, kilit "
                    "süresi dolmadığı için is ip blocked fonksiyonu daha parolaya bakmadan isteği keser ve HTTP 429 "
                    "döndürür; bunu test 17 ile doğruladık. İkinci soru: İki megabayttan büyük gerçek bir resim yüklenirse "
                    "ne olur? Flask'ın MAX CONTENT LENGTH ayarı ve 413 hata yakalayıcımız dosyayı belleğe almadan reddeder, "
                    "bunu da test 19 kanıtlar. Üçüncü soru: Neden sadece POST isteklerinde CSRF var? Çünkü GET istekleri "
                    "sunucuda hiçbir veri değiştirmez; durum değiştiren çıkış dahil tüm rotalarımız POST'tur ve hepsinde "
                    "validate csrf zorunludur."
                ),
            ),
            SceneSpec(
                title="10. Jüri Savunması (Sorular 4–6) ve Ali Eren'e Kapanış Devri",
                subtitle="ProxyFix, CSV Injection, İzole Test ve Final Geçişi",
                overview_cards=[
                    ("Soru 4: ProxyFix olmadan canlıda ne olurdu?", [
                        "Nginx/Render arkasında tüm kullanıcılar tek IP görünür, rate-limit tüm sistemi kilitler ve audit_logs gerçek IP tutamazdı."
                    ]),
                    ("Soru 5: CSV Injection saldırısı neden tehlikelidir ve nasıl önlediniz?", [
                        "=HYPERLINK veya =CMD| ile başlayan metinler Excel'de formül/komut çalıştırabilir; sanitize_csv_cell() başlarına ' ekleyerek etkisizleştirir (test_04 ve test_13)."
                    ]),
                    ("Soru 6: Testler neden ~98 saniye sürüyor, uygulama mı yavaş?", [
                        "Hayır! Her izole testte PBKDF2-SHA256 kriptografik hash üretimi (kasıtlı güvenlik yavaşlatması) sıfırdan yapıldığı için; normal sayfa yanıtı 150 ms altındadır."
                    ]),
                    ("Sunumda Ali Eren'e Kapanış Geçiş Cümlesi", [
                        "\"Güvenlik mimarimiz, algoritmalarımız ve 21/21 otomatik test sonuçlarımızın ardından; canlı yayın dağıtım mimarimiz ve canlı demo kapanışı için sözü tekrar takım liderimiz Ali Eren Kocaman'a bırakıyorum.\""
                    ]),
                ],
                what_it_does=[
                    "Özellikle Soru 6 ('Testler neden 98 sn sürüyor?') çok akıllıca bir detaydır: PBKDF2'nin brute-force'a karşı kasıtlı ağır çalıştığının canlı kanıtıdır!",
                    "Sözü Ali Eren'e devrettikten sonra canlı demoda terminalde python -m unittest discover -s tests -v çıktısını göstermeye hazır ol."
                ],
                how_to_explain="Güvenlik mimarimiz ve 21/21 otomatik test sonuçlarımızı tamamladım; şimdi canlı yayın dağıtım şeması ve canlı demo akışı için sözü tekrar takım liderimiz Ali Eren Kocaman'a bırakıyorum.",
                jury_q="Bu projedeki en güçlü güvenlik özelliği hangisidir?",
                jury_a="Tek bir özellik değil, bütünleşik OWASP savunma derinliğimiz ve her bir güvenlik maddesinin 8 ayrı otomatik sızma testiyle (SQLi, XSS, CSRF, Brute-Force, Magic-Byte, 2 MB, RBAC, CSP) kanıtlanmış olmasıdır.",
                narration=(
                    "Onuncu ve son sahnende son üç teknik soruyu ve kapanış devrini tamamlayalım. Dördüncü soru ProxyFix "
                    "olmasa ne olurdu: Canlıda herkes aynı proxy IP'siyle görünür, rate-limiter tüm kullanıcıları kilitlerdi. "
                    "Beşinci soru CSV Injection: Eşittir, artı, eksi, et işareti, tab veya satır başıyla başlayan hücrelerin "
                    "başına tek tırnak ekleyerek Excel'de formül çalışmasını engelledik ve bunu test 4 ile test 13'te "
                    "doğruladık. Altıncı soru ise harika bir detay: Hoca 21 test neden yaklaşık 98 saniye sürüyor, sistem "
                    "yavaş mı diye sorarsa gülümseyerek şöyle cevapla: Hayır hocam, normal sayfa yanıtımız 150 milisaniyenin "
                    "altında; o süre her izole testte PBKDF2 SHA-256 parola hashinin güvenlik gereği yüz binlerce iterasyonla "
                    "kasıtlı olarak yavaş üretilmesinden kaynaklanıyor, yani parola korumamızın çalıştığının kanıtıdır! "
                    "Slayt 10'u bitirirken sözü şu cümleyle devret: Güvenlik mimarimiz ve 21 test sonuçlarımızın ardından "
                    "canlı yayın dağıtım şeması ve canlı demo için sözü tekrar takım liderimiz Ali Eren Kocaman'a bırakıyorum. "
                    "Başarılar Muhammed Sefa, süper bir savunma olacak!"
                ),
            ),
        ],
    )

    return [ali_spec, elif_spec, berat_spec, sefa_spec]


def main() -> int:
    specs = get_all_video_specs()
    results = []
    print(f"FFmpeg: {FFMPEG_EXE}")
    print(f"Çıktı klasörü: {OUT_DIR}\n")

    for spec in specs:
        print(f"==> Üretiliyor: {spec.output_filename} ({len(spec.scenes)} sahne, ses: {spec.voice})", flush=True)
        path, n_scenes, dur_sec, size_mb = build_member_video(spec)
        mins = int(dur_sec // 60)
        secs = int(round(dur_sec % 60))
        if secs == 60:
            mins += 1
            secs = 0
        results.append((spec.member_name, spec.output_filename, n_scenes, f"{mins:02d}:{secs:02d}", f"{size_mb:.2f} MB"))
        print(f"  [TAMAM] {spec.output_filename} | {n_scenes} sahne | {mins:02d}:{secs:02d} | {size_mb:.2f} MB\n", flush=True)

    print("=== ÖZET TABLO ===")
    for r in results:
        print(f"{r[0]:<24} | {r[1]:<46} | {r[2]} sahne | {r[3]} | {r[4]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
