import os
import sys
import glob
import copy
import json
import math
import time
import ctypes


def apply_launcher_native_frame(hwnd):
    """Включает аппаратное скругление и тень Win11 без медленного WA_TranslucentBackground."""
    try:
        dwmapi = ctypes.windll.dwmapi
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(ctypes.c_int(1)), 4)
        res = dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)
        return res == 0
    except Exception:
        return False

from PySide6.QtCore import (
    Qt, QRect, QRectF, QPoint, QPointF, QTimer, Signal,
    QPropertyAnimation, QEasingCurve
)
from PySide6.QtGui import (
    QPainter, QPainterPath, QPixmap, QImage, QBitmap, QRegion,
    QColor, QFont, QCursor, QPen, QLinearGradient, QRadialGradient, QTransform
)
from PySide6.QtWidgets import (
    QWidget, QPushButton, QLabel, QHBoxLayout, QVBoxLayout, QGridLayout,
    QGraphicsBlurEffect, QGraphicsOpacityEffect, QGraphicsScene, QGraphicsPixmapItem,
    QApplication, QListWidget, QListWidgetItem, QDoubleSpinBox, QFrame, QPlainTextEdit
)

# Скрытый вызов редактора слоёв: 15 нажатий F4 подряд
EDITOR_SECRET_TAPS = 15

# ============================================================================
# === НАЧАЛО БЛОКА ДЛЯ ЗАМЕНЫ: LAYOUT_PRESET (копируется из редактора) ===
# ============================================================================
LAYOUT_PRESET = {
    "bg":           {"x": 0.500, "y": 0.500, "w": 1.000, "h": 1.000, "flip_x": False, "flip_y": False, "opacity": 1.00, "visible": True , "z": 0},
    "radar":        {"x": 0.689, "y": 0.524, "w": 0.900, "h": 0.930, "flip_x": False, "flip_y": False, "opacity": 1.00, "visible": True , "z": 1},
    "character":    {"x": 0.489, "y": 0.526, "w": 1.000, "h": 1.000, "flip_x": False, "flip_y": False, "opacity": 1.00, "visible": True , "z": 2},
    "frame":        {"x": 0.507, "y": 0.515, "w": 1.000, "h": 1.000, "flip_x": False, "flip_y": False, "opacity": 1.00, "visible": False, "z": 3},
    "hazard":       {"x": 0.500, "y": 0.500, "w": 1.000, "h": 1.000, "flip_x": False, "flip_y": False, "opacity": 1.00, "visible": False, "z": 4},
    "reticles":     {"x": 0.503, "y": 0.495, "w": 1.000, "h": 1.000, "flip_x": False, "flip_y": False, "opacity": 1.00, "visible": True , "z": 2},
    "dust":         {"x": 0.500, "y": 0.500, "w": 1.000, "h": 1.000, "flip_x": False, "flip_y": False, "opacity": 1.00, "visible": True , "z": 6},
    "online_pill":  {"x": 0.124, "y": 0.965, "w": 0.230, "h": 0.022, "flip_x": False, "flip_y": False, "opacity": 1.00, "visible": True , "z": 10},
    "logo":         {"x": 0.288, "y": 0.403, "w": 0.280, "h": 0.255, "flip_x": False, "flip_y": False, "opacity": 1.00, "visible": True , "z": 11},
    "play_btn":     {"x": 0.294, "y": 0.514, "w": 0.430, "h": 0.365, "flip_x": False, "flip_y": False, "opacity": 1.00, "visible": True , "z": 12},
    "profile_btn":  {"x": 0.297, "y": 0.641, "w": 0.365, "h": 0.182, "flip_x": False, "flip_y": False, "opacity": 1.00, "visible": True , "z": 13},
    "opt_btn":      {"x": 0.805, "y": 0.058, "w": 0.195, "h": 0.052, "flip_x": False, "flip_y": False, "opacity": 1.00, "visible": True , "z": 14},
}
# ============================================================================
# === КОНЕЦ БЛОКА ДЛЯ ЗАМЕНЫ: LAYOUT_PRESET ===
# ============================================================================

LAYER_META = [
    ("bg",          "Фон (background_layer)",          "image"),
    ("radar",       "Радар-кольца (01_hud_radar)",     "image"),
    ("character",   "Персонаж (character_layer)",      "image"),
    ("frame",       "Рамка HUD (02_hud_frame)",        "image"),
    ("hazard",      "Полосы (03_hud_hazard)",          "image"),
    ("reticles",    "Метки/прицелы (04_hud_reticles)", "image"),
    ("dust",        "Пыль/царапины (05_hud_dust)",     "image"),
    ("online_pill", "Плашка ОНЛАЙН",                   "ui"),
    ("logo",        "Логотип AFTERLIGHT",              "ui"),
    ("play_btn",    "Кнопка ИГРАТЬ",                   "ui"),
    ("profile_btn", "Кнопка НАСТРОИТЬ ПРОФИЛЬ",        "ui"),
    ("opt_btn",     "Кнопка ОТКРЫТЬ ОПТИМИЗАТОР",      "ui"),
]

IMAGE_LAYER_FILES = {
    "bg":        "bg.png",
    "radar":     "hud_radar.png",
    "character": "character.png",
    "frame":     "hud_frame.png",
    "hazard":    "hud_hazard.png",
    "reticles":  "hud_reticles.png",
    "dust":      "hud_dust.png",
}


def find_launcher_asset(name_or_prefix):
    """Ищет PNG в launcher_assets/ или в корне рядом со скриптом / _MEIPASS."""
    bases = []
    if getattr(sys, "_MEIPASS", None):
        bases.append(os.path.join(sys._MEIPASS, "launcher_assets"))
        bases.append(sys._MEIPASS)
    app_dir = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
    bases.append(os.path.join(app_dir, "launcher_assets"))
    bases.append(app_dir)

    for base in bases:
        if not os.path.isdir(base):
            continue
        exact = os.path.join(base, name_or_prefix)
        if os.path.isfile(exact):
            return exact
        matches = glob.glob(os.path.join(base, f"{name_or_prefix}*"))
        for m in matches:
            if os.path.isfile(m) and m.lower().endswith((".png", ".webp", ".jpg")):
                return m
    return None


def flip_pixmap(pix, flip_x=False, flip_y=False):
    if pix is None or pix.isNull() or (not flip_x and not flip_y):
        return pix
    tr = QTransform().scale(-1.0 if flip_x else 1.0, -1.0 if flip_y else 1.0)
    return pix.transformed(tr, Qt.SmoothTransformation)


def format_layout_preset_code(layout_dict):
    """Формирует готовый Python-блок для вставки в afterlight_launcher.py."""
    lines = ["LAYOUT_PRESET = {"]
    for key, _title, kind in LAYER_META:
        if key not in layout_dict:
            continue
        d = layout_dict[key]
        pad = " " * max(1, 13 - len(key))
        lines.append(
            f'    "{key}":{pad}'
            f'{{"x": {d["x"]:.3f}, "y": {d["y"]:.3f}, '
            f'"w": {d["w"]:.3f}, "h": {d["h"]:.3f}, '
            f'"flip_x": {bool(d["flip_x"])!s:<5}, "flip_y": {bool(d["flip_y"])!s:<5}, '
            f'"opacity": {d["opacity"]:.2f}, "visible": {bool(d["visible"])!s:<5}, "z": {int(d["z"])}}},'
        )
    lines.append("}")
    return "\n".join(lines)


def build_gaussian_blur_pixmap(source_pix, radius=9):
    """Строит мягкое гауссово размытие фона для центра линзы Liquid Glass."""
    if source_pix is None or source_pix.isNull():
        return None
    w, h = source_pix.width(), source_pix.height()
    if w < 16 or h < 16:
        return source_pix
    half = source_pix.scaled(
        max(1, w // 2), max(1, h // 2),
        Qt.IgnoreAspectRatio, Qt.SmoothTransformation
    )
    scene = QGraphicsScene()
    scene.setSceneRect(QRectF(half.rect()))
    item = QGraphicsPixmapItem(half)
    blur = QGraphicsBlurEffect()
    blur.setBlurRadius(radius)
    blur.setBlurHints(QGraphicsBlurEffect.PerformanceHint)
    item.setGraphicsEffect(blur)
    scene.addItem(item)

    out = QPixmap(half.size())
    out.fill(Qt.transparent)
    p = QPainter(out)
    scene.render(p, QRectF(out.rect()), QRectF(half.rect()))
    p.end()
    return out.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def render_liquid_glass_lens(sharp_raw, blur_raw, img_w, img_h, bpl, geom, is_circle=False):
    """
    Генерирует оптически преломлённую линзу Liquid Glass с хроматической дисперсией
    на скруглённых краях (как в iOS / visionOS).
    """
    gw, gh = geom.width(), geom.height()
    if not sharp_raw or not blur_raw or gw < 4 or gh < 4 or img_w < 4 or img_h < 4:
        return None

    # Рендерим карту преломления в 1/2 разрешения и плавно масштабируем — быстро и шелковисто гладко
    sw = max(18, gw // 2)
    sh = max(14, gh // 2)
    out = bytearray(sw * sh * 4)

    gx = float(geom.x())
    gy = float(geom.y())
    sx_ratio = gw / float(sw)
    sy_ratio = gh / float(sh)
    rad = min(gw, gh) * 0.5
    inv_rad = 1.0 / max(1.0, rad)
    max_x = img_w - 1
    max_y = img_h - 1
    half_h = gh * 0.5
    half_w = gw * 0.5
    seg_left = rad
    seg_right = gw - rad

    hypot = math.hypot
    idx = 0
    for py in range(sh):
        fy = (py + 0.5) * sy_ratio
        vy = fy - half_h
        for px in range(sw):
            fx = (px + 0.5) * sx_ratio
            if is_circle or gw <= gh:
                cx = half_w
            elif fx < seg_left:
                cx = seg_left
            elif fx > seg_right:
                cx = seg_right
            else:
                cx = fx
            vx = fx - cx
            dist = hypot(vx, vy)
            u = dist * inv_rad
            if u > 1.0:
                u = 1.0

            if dist > 1e-4:
                nx = vx / dist
                ny = vy / dist
            else:
                nx = 0.0
                ny = 0.0

            # В центре — лёгкое увеличение, на краю капсулы — сильное преломление толстого стекла
            if u > 0.40:
                bevel = (u - 0.40) / 0.60
                b2 = bevel * bevel
                edge_pull = (b2 * bevel) * (rad * 0.88)
            else:
                bevel = 0.0
                b2 = 0.0
                edge_pull = 0.0

            center_mag = u * (rad * 0.14)
            disp_base = edge_pull - center_mag

            # Деликатная дисперсия на матовой кромке без яркого цветного ореола
            ca = b2 * 1.1
            base_x = gx + fx
            base_y = gy + fy

            rx = int(base_x + nx * (disp_base + ca))
            ry = int(base_y + ny * (disp_base + ca))
            gx_i = int(base_x + nx * disp_base)
            gy_i = int(base_y + ny * disp_base)
            bx = int(base_x + nx * (disp_base - ca))
            by = int(base_y + ny * (disp_base - ca))

            if rx < 0: rx = 0
            elif rx > max_x: rx = max_x
            if ry < 0: ry = 0
            elif ry > max_y: ry = max_y

            if gx_i < 0: gx_i = 0
            elif gx_i > max_x: gx_i = max_x
            if gy_i < 0: gy_i = 0
            elif gy_i > max_y: gy_i = max_y

            if bx < 0: bx = 0
            elif bx > max_x: bx = max_x
            if by < 0: by = 0
            elif by > max_y: by = max_y

            ir = ry * bpl + rx * 4
            ig = gy_i * bpl + gx_i * 4
            ib = by * bpl + bx * 4

            # Матовый центр (blur_raw) и мягкая дымчатая кромка без глянцевого пересвета
            sharp_w = min(0.32, b2 * 0.38)
            blur_w = 1.0 - sharp_w
            boost = 0.94 + b2 * 0.10

            r_val = (blur_raw[ir] * blur_w + sharp_raw[ir] * sharp_w) * boost
            g_val = (blur_raw[ig + 1] * blur_w + sharp_raw[ig + 1] * sharp_w) * boost
            b_val = (blur_raw[ib + 2] * blur_w + sharp_raw[ib + 2] * sharp_w) * boost

            out[idx] = 255 if r_val >= 255.0 else int(r_val)
            out[idx + 1] = 255 if g_val >= 255.0 else int(g_val)
            out[idx + 2] = 255 if b_val >= 255.0 else int(b_val)
            out[idx + 3] = 255
            idx += 4

    qimg = QImage(out, sw, sh, sw * 4, QImage.Format_RGBA8888).copy()
    return QPixmap.fromImage(qimg).scaled(gw, gh, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def paint_liquid_glass_shell(painter, rect, lens_pix, pressed=False, is_circle=False):
    """Рисует многослойный корпус Liquid Glass: линза + каустики + зеркальный ободок."""
    w, h = rect.width(), rect.height()
    r = (min(w, h) / 2.0) - 0.6
    rf = QRectF(rect).adjusted(0.6, 0.6, -0.6, -0.6)
    path = QPainterPath()
    if is_circle:
        path.addEllipse(rf)
    else:
        path.addRoundedRect(rf, r, r)

    painter.save()
    painter.setClipPath(path)

    # 1. Оптически преломлённый фон
    if lens_pix is not None and not lens_pix.isNull():
        painter.drawPixmap(rect.topLeft(), lens_pix)
    else:
        painter.fillRect(rect, QColor(18, 22, 32, 195))

    # 2. Более прозрачная серо-тёмная матовая тонировка (нейтральный графит без синевы)
    body_grad = QLinearGradient(0, 0, 0, h)
    if pressed:
        body_grad.setColorAt(0.0, QColor(14, 15, 17, 124))
        body_grad.setColorAt(0.5, QColor(10, 11, 13, 144))
        body_grad.setColorAt(1.0, QColor(16, 17, 20, 128))
    else:
        body_grad.setColorAt(0.0, QColor(26, 27, 30, 58))
        body_grad.setColorAt(0.5, QColor(14, 15, 17, 78))
        body_grad.setColorAt(1.0, QColor(20, 21, 24, 66))
    painter.fillRect(rect, body_grad)

    # 3. Мягкий матовый верхний градиент (без яркого глянца)
    top_h = h * 0.42
    top_sheen = QLinearGradient(0, 0, 0, top_h)
    top_sheen.setColorAt(0.0, QColor(255, 255, 255, 26 if not pressed else 12))
    top_sheen.setColorAt(0.45, QColor(255, 255, 255, 7 if not pressed else 3))
    top_sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.fillRect(QRectF(0, 0, w, top_h), top_sheen)

    # 4. Деликатное нижнее матовое отражение
    bot_y = h * 0.68
    bot_sheen = QLinearGradient(0, bot_y, 0, h)
    bot_sheen.setColorAt(0.0, QColor(255, 255, 255, 0))
    bot_sheen.setColorAt(1.0, QColor(235, 238, 242, 22))
    painter.fillRect(QRectF(0, bot_y, w, h - bot_y), bot_sheen)

    # 5. Тонкий внутренний матовый кант
    inner_rf = rf.adjusted(1.2, 1.2, -1.2, -1.2)
    inner_r = max(1.0, r - 1.2)
    inner_path = QPainterPath()
    if is_circle:
        inner_path.addEllipse(inner_rf)
    else:
        inner_path.addRoundedRect(inner_rf, inner_r, inner_r)
    inner_grad = QLinearGradient(0, 0, 0, h)
    inner_grad.setColorAt(0.0, QColor(255, 255, 255, 30))
    inner_grad.setColorAt(0.5, QColor(255, 255, 255, 6))
    inner_grad.setColorAt(1.0, QColor(255, 255, 255, 18))
    painter.setPen(QPen(inner_grad, 1.0))
    painter.setBrush(Qt.NoBrush)
    painter.drawPath(inner_path)

    painter.restore()

    # 6. Тонкая тёмная контактная тень снаружи для отделения от фона
    painter.setPen(QPen(QColor(0, 0, 0, 105), 1.4))
    painter.setBrush(Qt.NoBrush)
    painter.drawPath(path)

    # 7. Спокойная матовая графитово-серебристая окантовка
    rim_grad = QLinearGradient(0, 0, w, h)
    rim_grad.setColorAt(0.00, QColor(255, 255, 255, 112))
    rim_grad.setColorAt(0.28, QColor(195, 198, 204, 48))
    rim_grad.setColorAt(0.55, QColor(255, 255, 255, 24))
    rim_grad.setColorAt(1.00, QColor(205, 208, 214, 82))
    painter.setPen(QPen(rim_grad, 1.15))
    painter.drawPath(path)

    # 8. Главная зеркальная стеклянная кромка (диагональные блики сверху-слева и снизу-справа)
    rim_grad = QLinearGradient(0, 0, w, h)
    rim_grad.setColorAt(0.00, QColor(255, 255, 255, 240))
    rim_grad.setColorAt(0.22, QColor(220, 238, 255, 120))
    rim_grad.setColorAt(0.50, QColor(255, 255, 255, 52))
    rim_grad.setColorAt(0.78, QColor(200, 228, 255, 130))
    rim_grad.setColorAt(1.00, QColor(255, 255, 255, 225))
    painter.setPen(QPen(rim_grad, 1.25))
    painter.drawPath(path)


def hit_in_capsule(rect, pos, is_circle=False):
    """Точная математическая проверка попадания клика внутрь капсулы/сферы без jagged setMask."""
    w, h = rect.width(), rect.height()
    if w <= 0 or h <= 0 or not rect.contains(pos):
        return False
    r = min(w, h) * 0.5
    x, y = float(pos.x()), float(pos.y())
    if is_circle or w <= h:
        cx, cy = w * 0.5, h * 0.5
    else:
        cx = r if x < r else (w - r if x > w - r else x)
        cy = h * 0.5
    return math.hypot(x - cx, y - cy) <= r


class ImageHoverButton(QPushButton):
    """PNG-кнопка: клик и курсор строго по непрозрачной фигуре, без увеличения и подсветки."""
    def __init__(self, pixmap, fallback_text="", parent=None):
        super().__init__(parent)
        self._orig_pix = pixmap if (pixmap and not pixmap.isNull()) else None
        self._render_pix = self._orig_pix
        self._scaled_pix = None
        self._pressed_pix = None
        self._hit_image = None
        self._draw_offset = QPoint(0, 0)
        self._flip_state = (False, False)
        self._opacity = 1.0
        self._fallback = fallback_text
        self._pressed = False

        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFocusPolicy(Qt.NoFocus)
        self.setFlat(True)
        self.setStyleSheet("background: transparent; border: none; outline: none;")

    def apply_visual_props(self, flip_x=False, flip_y=False, opacity=1.0):
        new_flip = (bool(flip_x), bool(flip_y))
        changed = (new_flip != self._flip_state)
        if changed:
            self._flip_state = new_flip
            self._render_pix = flip_pixmap(self._orig_pix, *new_flip)
        self._opacity = max(0.0, min(1.0, float(opacity)))
        if changed or self._scaled_pix is None:
            self._rebuild_scaled_and_mask()
        self.update()

    def _rebuild_scaled_and_mask(self):
        w, h = self.width(), self.height()
        if self._render_pix is None or w <= 0 or h <= 0:
            self._scaled_pix = None
            self._pressed_pix = None
            self._hit_image = None
            self.clearMask()
            return

        scaled = self._render_pix.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        ox = (w - scaled.width()) // 2
        oy = (h - scaled.height()) // 2
        self._scaled_pix = scaled
        self._draw_offset = QPoint(ox, oy)

        img = scaled.toImage().convertToFormat(QImage.Format_ARGB32)
        self._hit_image = img

        # Маска строго по непрозрачной фигуре (прозрачные углы пропускают клики насквозь)
        alpha_mask = img.createAlphaMask(Qt.ThresholdAlphaDither)
        region = QRegion(QBitmap.fromImage(alpha_mask))
        region.translate(ox, oy)
        if region.isEmpty():
            region = QRegion(QRect(ox, oy, scaled.width(), scaled.height()))
        self.setMask(region)

        # Лёгкое тактильное затемнение самой фигуры при нажатии (без подсветки и увеличения)
        pressed = QPixmap(scaled.size())
        pressed.fill(Qt.transparent)
        pp = QPainter(pressed)
        pp.drawPixmap(0, 0, scaled)
        pp.setCompositionMode(QPainter.CompositionMode_SourceAtop)
        pp.fillRect(pressed.rect(), QColor(0, 0, 0, 58))
        pp.end()
        self._pressed_pix = pressed

    def hitButton(self, pos):
        if not self.rect().contains(pos):
            return False
        if self._hit_image is not None:
            ix = pos.x() - self._draw_offset.x()
            iy = pos.y() - self._draw_offset.y()
            if 0 <= ix < self._hit_image.width() and 0 <= iy < self._hit_image.height():
                return QColor.fromRgba(self._hit_image.pixel(ix, iy)).alpha() >= 60
            return False
        return True

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._rebuild_scaled_and_mask()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.hitButton(event.position().toPoint()):
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self._pressed:
            self._pressed = False
            self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setOpacity(self._opacity)

        if self._scaled_pix is not None:
            pix = self._pressed_pix if (self._pressed and self._pressed_pix is not None) else self._scaled_pix
            p.drawPixmap(self._draw_offset, pix)
        else:
            rect = self.rect()
            p.setBrush(QColor(22, 24, 30, 225 if self._pressed else 205))
            p.setPen(QPen(QColor(255, 255, 255, 45), 1))
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 12, 12)
            p.setPen(QColor("#FFFFFF"))
            p.setFont(QFont("Segoe UI", 11, QFont.Bold))
            p.drawText(rect, Qt.AlignCenter, self._fallback)


class LiquidGlassOnlinePill(QWidget):
    """Премиальная капсула ОНЛАЙН в стиле Apple Liquid Glass (с реальным преломлением фона)."""
    def __init__(self, launcher, text="ПРОВЕРКА ОНЛАЙНА..."):
        super().__init__(launcher)
        self._launcher = launcher
        self._text = text
        self._dot_color = QColor("#A1A1AA")
        self._text_color = QColor("#FFFFFF")
        self._opacity = 1.0
        self._lens_pix = None
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def set_status(self, text, dot_hex, text_hex="#FFFFFF"):
        self._text = text
        self._dot_color = QColor(dot_hex)
        self._text_color = QColor(text_hex)
        self.update()

    def set_opacity(self, value):
        self._opacity = max(0.0, min(1.0, float(value)))
        self.update()

    def rebuild_glass(self):
        self._lens_pix = self._launcher.build_glass_lens_for(self.geometry(), is_circle=False)
        self.update()

    def paintEvent(self, event):
        rect = self.rect()
        if rect.width() <= 4 or rect.height() <= 4:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setOpacity(self._opacity)

        paint_liquid_glass_shell(p, rect, self._lens_pix, pressed=False, is_circle=False)

        # Чёткий крупный шрифт с мягкой тенью для 100% читаемости
        font = QFont("Segoe UI")
        font.setBold(True)
        font.setPixelSize(max(10, min(13, int(rect.height() * 0.42))))
        font.setLetterSpacing(QFont.AbsoluteSpacing, 0.4)
        p.setFont(font)
        fm = p.fontMetrics()

        dot_r = max(3.5, min(4.8, rect.height() * 0.155))
        gap = 8.0
        text_w = fm.horizontalAdvance(self._text)
        total_w = dot_r * 2.0 + gap + text_w
        start_x = max(12.0, (rect.width() - total_w) * 0.5)
        cy = rect.height() * 0.5
        dot_center = QPointF(start_x + dot_r, cy)

        # Светящаяся стеклянная капля статуса
        p.setPen(Qt.NoPen)
        glow = QRadialGradient(dot_center, dot_r * 2.3)
        c_mid = QColor(self._dot_color)
        c_mid.setAlpha(155)
        c_out = QColor(self._dot_color)
        c_out.setAlpha(0)
        glow.setColorAt(0.0, c_mid)
        glow.setColorAt(1.0, c_out)
        p.setBrush(glow)
        p.drawEllipse(dot_center, dot_r * 2.3, dot_r * 2.3)

        p.setBrush(self._dot_color)
        p.drawEllipse(dot_center, dot_r, dot_r)
        # Мини-блик на точке
        p.setBrush(QColor(255, 255, 255, 190))
        p.drawEllipse(QPointF(dot_center.x() - dot_r * 0.3, dot_center.y() - dot_r * 0.3), dot_r * 0.32, dot_r * 0.32)

        text_rect = QRectF(start_x + dot_r * 2.0 + gap, 0.0, rect.width() - (start_x + dot_r * 2.0 + gap) - 10.0, float(rect.height()))
        # Контрастная тень под текстом
        p.setPen(QColor(0, 0, 0, 185))
        p.drawText(text_rect.translated(0.0, 1.0), Qt.AlignVCenter | Qt.AlignLeft, self._text)
        p.setPen(self._text_color)
        p.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, self._text)


class LiquidGlassButton(QPushButton):
    """
    Премиальная кнопка Liquid Glass (как в iOS / visionOS):
    • kind="pill_action" — стеклянная капсула с иконкой слева и объёмной стеклянной сферой справа (как на референсе);
    • kind="circle_min" / "circle_close" — стеклянные круглые кнопки управления окном.
    Без увеличения и подсветки при выделении/наведении, клик строго по фигуре.
    """
    def __init__(self, launcher, text="", kind="pill_action"):
        super().__init__(text, launcher)
        self._launcher = launcher
        self._kind = kind
        self._is_circle = (kind != "pill_action")
        self._opacity = 1.0
        self._pressed = False
        self._lens_pix = None

        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFocusPolicy(Qt.NoFocus)
        self.setFlat(True)
        self.setStyleSheet("background: transparent; border: none; outline: none;")

    def set_opacity(self, value):
        self._opacity = max(0.0, min(1.0, float(value)))
        self.update()

    def rebuild_glass(self):
        self._lens_pix = self._launcher.build_glass_lens_for(self.geometry(), is_circle=self._is_circle)
        self.update()

    def hitButton(self, pos):
        return hit_in_capsule(self.rect(), pos, is_circle=self._is_circle)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.hitButton(event.position().toPoint()):
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self._pressed:
            self._pressed = False
            self.update()
        super().mouseReleaseEvent(event)

    def _draw_sliders_icon(self, p, cx, cy, size):
        """Чистая векторная иконка ползунков (настройки оптимизатора)."""
        half = size * 0.5
        for dy, knob_frac in (-size * 0.28, 0.65), (0.0, 0.30), (size * 0.28, 0.72):
            y = cy + dy
            x1 = cx - half
            x2 = cx + half
            kx = x1 + size * knob_frac
            p.setPen(QPen(QColor(255, 255, 255, 225), 1.4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x1, y), QPointF(x2, y))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(kx, y), 2.1, 2.1)

    def _draw_inner_glass_orb(self, p, cx, cy, radius):
        """Внутренняя стеклянная кнопка-сфера справа (прямая отсылка к референсу)."""
        orb_rect = QRectF(cx - radius, cy - radius, radius * 2.0, radius * 2.0)

        # Мягкая тень под сферой
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 75))
        p.drawEllipse(orb_rect.translated(0.0, 1.0))

        # Объёмная матовая серо-тёмная сфера
        dome = QRadialGradient(QPointF(cx - radius * 0.25, cy - radius * 0.28), radius * 1.45)
        if self._pressed:
            dome.setColorAt(0.0, QColor(58, 60, 66, 92))
            dome.setColorAt(0.65, QColor(18, 19, 22, 118))
            dome.setColorAt(1.0, QColor(42, 44, 48, 86))
        else:
            dome.setColorAt(0.0, QColor(255, 255, 255, 38))
            dome.setColorAt(0.48, QColor(34, 36, 40, 64))
            dome.setColorAt(0.86, QColor(16, 17, 20, 82))
            dome.setColorAt(1.0, QColor(255, 255, 255, 32))
        p.setBrush(dome)
        p.drawEllipse(orb_rect)

        # Тонкий матовый контур сферы
        rim = QLinearGradient(orb_rect.topLeft(), orb_rect.bottomRight())
        rim.setColorAt(0.0, QColor(255, 255, 255, 112))
        rim.setColorAt(0.50, QColor(255, 255, 255, 26))
        rim.setColorAt(1.0, QColor(215, 218, 224, 78))
        p.setPen(QPen(rim, 1.05))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(orb_rect)

        # Верхний световой блик сферы
        rim = QLinearGradient(orb_rect.topLeft(), orb_rect.bottomRight())
        rim.setColorAt(0.0, QColor(255, 255, 255, 235))
        rim.setColorAt(0.48, QColor(255, 255, 255, 55))
        rim.setColorAt(1.0, QColor(220, 238, 255, 185))
        p.setPen(QPen(rim, 1.15))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(orb_rect)

        # Векторная стрелка → внутри сферы
        ar = radius * 0.38
        pen = QPen(QColor("#FFFFFF"), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.drawLine(QPointF(cx - ar, cy), QPointF(cx + ar, cy))
        p.drawLine(QPointF(cx + ar * 0.15, cy - ar * 0.85), QPointF(cx + ar, cy))
        p.drawLine(QPointF(cx + ar * 0.15, cy + ar * 0.85), QPointF(cx + ar, cy))

    def paintEvent(self, event):
        rect = self.rect()
        if rect.width() <= 4 or rect.height() <= 4:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setOpacity(self._opacity)

        paint_liquid_glass_shell(p, rect, self._lens_pix, pressed=self._pressed, is_circle=self._is_circle)

        w, h = float(rect.width()), float(rect.height())
        cy = h * 0.5

        if self._kind == "circle_min":
            hw = min(w, h) * 0.22
            p.setPen(QPen(QColor("#F4F4F5"), 1.8, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(w * 0.5 - hw, cy), QPointF(w * 0.5 + hw, cy))
            return

        if self._kind == "circle_close":
            d = min(w, h) * 0.19
            cx = w * 0.5
            p.setPen(QPen(QColor("#F4F4F5"), 1.8, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(cx - d, cy - d), QPointF(cx + d, cy + d))
            p.drawLine(QPointF(cx + d, cy - d), QPointF(cx - d, cy + d))
            return

        # pill_action: иконка слева + чёткий текст в центре + стеклянная сфера справа
        orb_r = max(8.0, (h - 7.0) * 0.5)
        orb_cx = w - orb_r - 3.5
        self._draw_inner_glass_orb(p, orb_cx, cy, orb_r)

        icon_sz = max(10.0, min(14.0, h * 0.36))
        icon_cx = max(16.0, h * 0.52)
        self._draw_sliders_icon(p, icon_cx, cy, icon_sz)

        text_left = icon_cx + icon_sz * 0.5 + 8.0
        text_right = orb_cx - orb_r - 8.0
        avail_w = max(20.0, text_right - text_left)

        font = QFont("Segoe UI")
        font.setBold(True)
        font.setPixelSize(max(10, min(12, int(h * 0.34))))
        font.setLetterSpacing(QFont.AbsoluteSpacing, 0.5)
        p.setFont(font)

        label = self.text()
        if p.fontMetrics().horizontalAdvance(label) > avail_w:
            label = "ОПТИМИЗАТОР"

        t_rect = QRectF(text_left, 0.0, avail_w, h)
        p.setPen(QColor(0, 0, 0, 175))
        p.drawText(t_rect.translated(0.0, 1.0), Qt.AlignCenter, label)
        p.setPen(QColor("#E4E4E7" if self._pressed else "#FFFFFF"))
        p.drawText(t_rect, Qt.AlignCenter, label)


class EditorCanvasOverlay(QWidget):
    """Прозрачный слой поверх лаунчера в режиме редактора: рисует рамку выделения и ловит мышь/колесо."""
    def __init__(self, launcher):
        super().__init__(launcher)
        self.launcher = launcher
        self._dragging = False
        self._drag_start_mouse = QPoint()
        self._drag_start_xy = (0.5, 0.5)
        self.setCursor(QCursor(Qt.SizeAllCursor))
        self.setMouseTracking(True)
        self.hide()

    def paintEvent(self, event):
        key = self.launcher.selected_layer_key
        if not key or key not in self.launcher.layout_cfg:
            return
        rect = self.launcher.get_layer_rect(key)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        # Пунктирная рамка выделенного слоя
        p.setPen(QPen(QColor("#A3E635"), 2, Qt.DashLine))
        p.setBrush(QColor(163, 230, 53, 22))
        p.drawRect(rect)

        # Перекрестие центра
        cx, cy = rect.center().x(), rect.center().y()
        p.setPen(QPen(QColor("#FACC15"), 1.5))
        p.drawLine(cx - 10, cy, cx + 10, cy)
        p.drawLine(cx, cy - 10, cx, cy + 10)

        # Бейдж с именем и координатами слоя
        d = self.launcher.layout_cfg[key]
        flip_tag = (" [⇄X]" if d["flip_x"] else "") + (" [⇅Y]" if d["flip_y"] else "")
        badge = f"{key}  |  x={d['x']:.3f}  y={d['y']:.3f}  w={d['w']:.3f}  h={d['h']:.3f}{flip_tag}"
        p.setFont(QFont("Consolas", 9, QFont.Bold))
        fm = p.fontMetrics()
        bw = fm.horizontalAdvance(badge) + 18
        bh = 24
        bx = max(8, min(self.width() - bw - 8, rect.left()))
        by = rect.top() - bh - 4 if rect.top() > bh + 8 else rect.top() + 8
        p.setPen(QPen(QColor("#A3E635"), 1))
        p.setBrush(QColor(14, 14, 18, 230))
        p.drawRoundedRect(bx, by, bw, bh, 6, 6)
        p.setPen(QColor("#A3E635"))
        p.drawText(QRect(bx, by, bw, bh), Qt.AlignCenter, badge)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.launcher.selected_layer_key:
            key = self.launcher.selected_layer_key
            d = self.launcher.layout_cfg[key]
            self._dragging = True
            self._drag_start_mouse = event.position().toPoint()
            self._drag_start_xy = (d["x"], d["y"])
            event.accept()

    def mouseMoveEvent(self, event):
        if self._dragging and self.launcher.selected_layer_key:
            key = self.launcher.selected_layer_key
            delta = event.position().toPoint() - self._drag_start_mouse
            nx = self._drag_start_xy[0] + delta.x() / max(1.0, float(self.width()))
            ny = self._drag_start_xy[1] + delta.y() / max(1.0, float(self.height()))
            self.launcher.set_layer_props(key, x=round(nx, 3), y=round(ny, 3))
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._dragging = False
            event.accept()

    def wheelEvent(self, event):
        key = self.launcher.selected_layer_key
        if not key:
            return
        d = self.launcher.layout_cfg[key]
        step = 0.025 if event.angleDelta().y() > 0 else -0.025
        if event.modifiers() & Qt.ShiftModifier:
            step *= 0.25
        factor = max(0.05, 1.0 + step)
        nw = max(0.02, min(3.0, round(d["w"] * factor, 3)))
        nh = max(0.02, min(3.0, round(d["h"] * factor, 3)))
        self.launcher.set_layer_props(key, w=nw, h=nh)
        event.accept()


class LayerEditorPanel(QWidget):
    """Плавающая панель настройки всех слоёв лаунчера с экспортом готового кода."""
    def __init__(self, launcher):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.launcher = launcher
        self._syncing = False
        self.setWindowTitle("Редактор слоёв AFTERLIGHT")
        self.setFixedWidth(365)
        self.setStyleSheet("""
            QWidget { background-color: #141418; color: #FFFFFF; font-family: 'Segoe UI'; }
            QListWidget {
                background-color: #1C1C22; border: 1px solid #32323D; border-radius: 10px;
                padding: 4px; font-size: 11px; outline: none;
            }
            QListWidget::item { padding: 5px 8px; border-radius: 6px; }
            QListWidget::item:selected { background-color: rgba(163, 230, 53, 45); color: #A3E635; font-weight: 700; }
            QDoubleSpinBox {
                background-color: #1C1C22; color: #FFFFFF; border: 1px solid #3A3A46;
                border-radius: 7px; padding: 3px 6px; font-family: Consolas; font-size: 11px;
            }
            QPushButton {
                background-color: #272730; color: #FFFFFF; border: 1px solid #3A3A46;
                border-radius: 8px; padding: 6px 8px; font-size: 11px; font-weight: 600;
            }
            QPushButton:hover { background-color: #363642; }
            QPushButton:checked {
                background-color: rgba(163, 230, 53, 45); color: #A3E635; border-color: #A3E635;
            }
            QPlainTextEdit {
                background-color: #0E0E12; color: #D4D4D8; border: 1px solid #32323D;
                border-radius: 8px; font-family: Consolas; font-size: 9px; padding: 6px;
            }
        """)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)

        hint = QLabel(
            "Тяни мышкой по лаунчеру = двигать слой\n"
            "Колесо мыши = масштаб  |  Стрелки = точный сдвиг"
        )
        hint.setStyleSheet("color: #A1A1AA; font-size: 10px; background: #1C1C22; border-radius: 8px; padding: 6px 8px;")
        lay.addWidget(hint)

        self.layer_list = QListWidget()
        self.layer_list.setFixedHeight(185)
        for key, title, _kind in LAYER_META:
            it = QListWidgetItem(title)
            it.setData(Qt.UserRole, key)
            self.layer_list.addItem(it)
        self.layer_list.currentItemChanged.connect(self._on_list_changed)
        lay.addWidget(self.layer_list)

        # Сетка X / Y / W / H / Прозрачность
        grid = QGridLayout()
        grid.setSpacing(6)
        self.sp_x = self._make_spin(-1.0, 2.0, 0.005, 3)
        self.sp_y = self._make_spin(-1.0, 2.0, 0.005, 3)
        self.sp_w = self._make_spin(0.02, 3.0, 0.010, 3)
        self.sp_h = self._make_spin(0.02, 3.0, 0.010, 3)
        self.sp_op = self._make_spin(0.0, 1.0, 0.05, 2)

        for row, (lbl1, w1, lbl2, w2) in enumerate([
            ("X:", self.sp_x, "Y:", self.sp_y),
            ("Шир W:", self.sp_w, "Выс H:", self.sp_h),
        ]):
            grid.addWidget(QLabel(lbl1), row, 0)
            grid.addWidget(w1, row, 1)
            grid.addWidget(QLabel(lbl2), row, 2)
            grid.addWidget(w2, row, 3)
        grid.addWidget(QLabel("Прозр.:"), 2, 0)
        grid.addWidget(self.sp_op, 2, 1)

        self.btn_vis = QPushButton("👁 Видим")
        self.btn_vis.setCheckable(True)
        self.btn_vis.clicked.connect(self._on_controls_edited)
        grid.addWidget(self.btn_vis, 2, 2, 1, 2)
        lay.addLayout(grid)

        # Кнопки отзеркаливания и порядка слоёв
        row_t = QHBoxLayout()
        row_t.setSpacing(6)
        self.btn_fx = QPushButton("⇄ Зеркало X")
        self.btn_fx.setCheckable(True)
        self.btn_fx.clicked.connect(self._on_controls_edited)

        self.btn_fy = QPushButton("⇅ Зеркало Y")
        self.btn_fy.setCheckable(True)
        self.btn_fy.clicked.connect(self._on_controls_edited)

        btn_z_up = QPushButton("↑ Слой")
        btn_z_up.clicked.connect(lambda: self._shift_z(1))
        btn_z_dn = QPushButton("↓ Слой")
        btn_z_dn.clicked.connect(lambda: self._shift_z(-1))

        row_t.addWidget(self.btn_fx, 1)
        row_t.addWidget(self.btn_fy, 1)
        row_t.addWidget(btn_z_up)
        row_t.addWidget(btn_z_dn)
        lay.addLayout(row_t)

        # Подсказка, где именно менять код
        where_lbl = QLabel(
            "Где заменять:\n"
            "Файл: afterlight_launcher.py\n"
            "Блок: LAYOUT_PRESET = { ... } (строки ~25–42)"
        )
        where_lbl.setStyleSheet(
            "color: #FACC15; background: rgba(250, 204, 21, 18); "
            "border: 1px solid rgba(250, 204, 21, 70); border-radius: 8px; padding: 6px 8px; font-size: 10px;"
        )
        lay.addWidget(where_lbl)

        self.code_preview = QPlainTextEdit()
        self.code_preview.setReadOnly(True)
        self.code_preview.setFixedHeight(115)
        lay.addWidget(self.code_preview)

        # Нижние кнопки действий
        btn_copy = QPushButton("📋  Скопировать готовый код LAYOUT_PRESET")
        btn_copy.setStyleSheet(
            "QPushButton { background-color: #A3E635; color: #141416; border: none; font-weight: 700; padding: 9px; }"
            "QPushButton:hover { background-color: #BEF264; }"
        )
        btn_copy.clicked.connect(self._copy_code)
        lay.addWidget(btn_copy)

        row_bot = QHBoxLayout()
        row_bot.setSpacing(6)
        btn_reset = QPushButton("↺ Сброс слоя")
        btn_reset.clicked.connect(self._reset_current_layer)
        btn_done = QPushButton("✓ Закрыть редактор (Esc)")
        btn_done.clicked.connect(lambda: self.launcher.set_editor_mode(False))
        row_bot.addWidget(btn_reset, 1)
        row_bot.addWidget(btn_done, 1)
        lay.addLayout(row_bot)

        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet("color: #34D399; font-size: 10px; font-weight: 600;")
        lay.addWidget(self.status_lbl)

        # Выбираем сразу персонажа, чтобы можно было двигать его с первой секунды
        for i in range(self.layer_list.count()):
            if self.layer_list.item(i).data(Qt.UserRole) == "character":
                self.layer_list.setCurrentRow(i)
                break

    def _make_spin(self, mn, mx, step, dec):
        sp = QDoubleSpinBox()
        sp.setRange(mn, mx)
        sp.setSingleStep(step)
        sp.setDecimals(dec)
        sp.valueChanged.connect(self._on_controls_edited)
        return sp

    def _on_list_changed(self, curr, _prev):
        if not curr:
            return
        key = curr.data(Qt.UserRole)
        self.launcher.selected_layer_key = key
        self.sync_from_launcher()
        self.launcher.editor_overlay.update()

    def sync_from_launcher(self):
        key = self.launcher.selected_layer_key
        if not key or key not in self.launcher.layout_cfg:
            return
        d = self.launcher.layout_cfg[key]
        self._syncing = True
        self.sp_x.setValue(d["x"])
        self.sp_y.setValue(d["y"])
        self.sp_w.setValue(d["w"])
        self.sp_h.setValue(d["h"])
        self.sp_op.setValue(d["opacity"])
        self.btn_fx.setChecked(bool(d["flip_x"]))
        self.btn_fy.setChecked(bool(d["flip_y"]))
        self.btn_vis.setChecked(bool(d["visible"]))
        self.btn_vis.setText("👁 Видим" if d["visible"] else "🚫 Скрыт")
        self.code_preview.setPlainText(format_layout_preset_code(self.launcher.layout_cfg))
        self._syncing = False

    def _on_controls_edited(self, *_args):
        if self._syncing or not self.launcher.selected_layer_key:
            return
        key = self.launcher.selected_layer_key
        self.launcher.set_layer_props(
            key,
            x=round(self.sp_x.value(), 3),
            y=round(self.sp_y.value(), 3),
            w=round(self.sp_w.value(), 3),
            h=round(self.sp_h.value(), 3),
            opacity=round(self.sp_op.value(), 2),
            flip_x=self.btn_fx.isChecked(),
            flip_y=self.btn_fy.isChecked(),
            visible=self.btn_vis.isChecked(),
        )

    def _shift_z(self, delta):
        key = self.launcher.selected_layer_key
        if not key:
            return
        d = self.launcher.layout_cfg[key]
        self.launcher.set_layer_props(key, z=int(d["z"]) + delta)

    def _reset_current_layer(self):
        key = self.launcher.selected_layer_key
        if key and key in LAYOUT_PRESET:
            self.launcher.set_layer_props(key, **copy.deepcopy(LAYOUT_PRESET[key]))
            self.status_lbl.setText(f"Слой «{key}» сброшен к значениям из кода")

    def _copy_code(self):
        code = format_layout_preset_code(self.launcher.layout_cfg)
        QApplication.clipboard().setText(code)
        self.status_lbl.setText("✓ Скопировано! Замени LAYOUT_PRESET в afterlight_launcher.py")

    def keyPressEvent(self, event):
        if self.launcher.handle_editor_key(event):
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        self.launcher.set_editor_mode(False)
        event.accept()


class AfterlightLauncherWindow(QWidget):
    """Полноценный графический лаунчер AFTERLIGHT, собранный по PNG-слоям."""
    def __init__(self, optimizer_app):
        super().__init__()
        self.app = optimizer_app
        self._drag_pos = None
        self.layout_cfg = copy.deepcopy(LAYOUT_PRESET)
        self._flip_cache = {}
        self.selected_layer_key = "character"
        self.editor_mode = False
        self.editor_panel = None

        # Кэш предварительно сведённых слоёв и фона под Liquid Glass
        self._static_below_char = None
        self._static_above_char = None
        self._char_crop_img = None
        self._char_base_pos = QPointF(0.0, 0.0)
        self._char_dst_size = QPointF(0.0, 0.0)
        self._char_opacity = 1.0
        self._char_dirty_rect = QRect()
        self._native_rounded = False
        self._sharp_bg_raw = None
        self._blur_bg_raw = None
        self._bg_img_w = 0
        self._bg_img_h = 0
        self._bg_bpl = 0

        # Скрытый вызов редактора (15 нажатий F4)
        self._f4_taps = 0
        self._f4_last_ts = 0.0

        # Плавная горизонтальная анимация персонажа под реальную герцовку монитора
        self._anim_t0 = time.perf_counter()
        self._char_dx = 0.0
        self._char_amp = 8.0
        self._char_speed = 0.36
        scr_obj = QApplication.primaryScreen()
        mon_hz = int(round(scr_obj.refreshRate())) if scr_obj else 60
        mon_hz = max(60, min(144, mon_hz))
        self._anim_timer = QTimer(self)
        self._anim_timer.setTimerType(Qt.PreciseTimer)
        self._anim_timer.setInterval(max(6, int(1000 // mon_hz)))
        self._anim_timer.timeout.connect(self._tick_character_anim)

        self._fade_anim = None

        self.setWindowTitle("AFTERLIGHT Launcher — HATElove")
        if self.app.windowIcon() and not self.app.windowIcon().isNull():
            self.setWindowIcon(self.app.windowIcon())

        self.setFocusPolicy(Qt.StrongFocus)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)

        scr = QApplication.primaryScreen().availableGeometry()
        target_w = min(1160, int(scr.width() * 0.82))
        target_h = int(target_w * 9 / 16)
        if target_h > int(scr.height() * 0.86):
            target_h = int(scr.height() * 0.86)
            target_w = int(target_h * 16 / 9)
        self.resize(target_w, target_h)
        self.move(
            scr.x() + (scr.width() - target_w) // 2,
            scr.y() + (scr.height() - target_h) // 2,
        )

        self._load_assets()
        self._build_controls()

        self.editor_overlay = EditorCanvasOverlay(self)
        self._rebuild_layer_caches()
        self._layout_controls()
        self.refresh_account_ui()

    def _load_pix(self, name_or_prefix):
        path = find_launcher_asset(name_or_prefix)
        if path:
            pix = QPixmap(path)
            if not pix.isNull():
                return pix
        return None

    def _load_assets(self):
        self.layer_pixmaps = {
            key: self._load_pix(fname)
            for key, fname in IMAGE_LAYER_FILES.items()
        }
        self.logo_pix = self._load_pix("logo.png")
        self.play_pix = self._load_pix("btn_play.png")
        self.profile_pix = self._load_pix("btn_profile.png")

    def _get_transformed_layer_pix(self, key, flip_x, flip_y):
        orig = self.layer_pixmaps.get(key)
        if orig is None:
            return None
        ck = (key, bool(flip_x), bool(flip_y))
        if ck not in self._flip_cache:
            self._flip_cache[ck] = flip_pixmap(orig, flip_x, flip_y)
        return self._flip_cache[ck]

    def _rebuild_layer_caches(self):
        """
        Сводит статичные слои в 2 быстрых буфера (под и над персонажем),
        вырезает плотный bbox персонажа для плавной анимации и готовит буферы для Liquid Glass.
        """
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return

        below = QPixmap(w, h)
        below.fill(QColor("#0B0D14"))
        p_below = QPainter(below)
        p_below.setRenderHint(QPainter.Antialiasing)
        p_below.setRenderHint(QPainter.SmoothPixmapTransform)

        above = QPixmap(w, h)
        above.fill(Qt.transparent)
        p_above = QPainter(above)
        p_above.setRenderHint(QPainter.Antialiasing)
        p_above.setRenderHint(QPainter.SmoothPixmapTransform)

        self._char_crop_img = None
        self._char_base_pos = QPointF(0.0, 0.0)
        self._char_dst_size = QPointF(0.0, 0.0)
        self._char_opacity = 1.0
        self._char_dirty_rect = QRect()

        char_z = int(self.layout_cfg["character"]["z"])
        img_keys = sorted(IMAGE_LAYER_FILES.keys(), key=lambda k: self.layout_cfg[k]["z"])
        has_above = False

        for key in img_keys:
            d = self.layout_cfg[key]
            if not d["visible"] or d["opacity"] <= 0:
                continue
            pix = self._get_transformed_layer_pix(key, d["flip_x"], d["flip_y"])
            if pix is None:
                continue
            rect = self.get_layer_rect(key)
            if key == "character":
                scaled = pix.scaled(rect.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
                off_x = rect.x() + (rect.width() - scaled.width()) // 2
                off_y = rect.y() + (rect.height() - scaled.height()) // 2
                rect = QRect(off_x, off_y, scaled.width(), scaled.height())
            else:
                scaled = pix.scaled(rect.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)

            if key == "character":
                # Плотная область в координатах окна (расположение остаётся 1-в-1)
                mask_img = scaled.toImage().convertToFormat(QImage.Format_ARGB32_Premultiplied).createAlphaMask()
                crop = QRegion(QBitmap.fromImage(mask_img)).boundingRect()
                if crop.isEmpty():
                    crop = QRect(0, 0, scaled.width(), scaled.height())
                crop = crop.adjusted(-2, -2, 2, 2).intersected(QRect(0, 0, scaled.width(), scaled.height()))

                # Берём кроп из исходника высокого разрешения (до 2x от окна) — без двойного мыла
                dpr = max(1.0, float(self.devicePixelRatioF()))
                max_w = int(round(rect.width() * 2.0 * dpr))
                max_h = int(round(rect.height() * 2.0 * dpr))
                if pix.width() > max_w or pix.height() > max_h:
                    hi_pix = pix.scaled(max_w, max_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                else:
                    hi_pix = pix

                sx = hi_pix.width() / max(1.0, float(rect.width()))
                sy = hi_pix.height() / max(1.0, float(rect.height()))
                src_crop = QRect(
                    max(0, int(math.floor(crop.x() * sx))),
                    max(0, int(math.floor(crop.y() * sy))),
                    max(1, int(math.ceil(crop.width() * sx))),
                    max(1, int(math.ceil(crop.height() * sy))),
                ).intersected(QRect(0, 0, hi_pix.width(), hi_pix.height()))

                self._char_crop_img = hi_pix.toImage().convertToFormat(QImage.Format_ARGB32_Premultiplied).copy(src_crop)
                self._char_base_pos = QPointF(rect.x() + src_crop.x() / sx, rect.y() + src_crop.y() / sy)
                self._char_dst_size = QPointF(src_crop.width() / sx, src_crop.height() / sy)
                self._char_opacity = float(d["opacity"])
                pad_x = int(math.ceil(self._char_amp)) + 6
                dirty = QRect(
                    int(math.floor(self._char_base_pos.x())) - pad_x,
                    int(math.floor(self._char_base_pos.y())) - 4,
                    int(math.ceil(self._char_dst_size.x())) + pad_x * 2,
                    int(math.ceil(self._char_dst_size.y())) + 8,
                )
                self._char_dirty_rect = dirty.intersected(QRect(0, 0, w, h))
            elif int(d["z"]) <= char_z:
                p_below.save()
                p_below.setOpacity(d["opacity"])
                p_below.drawPixmap(rect.topLeft(), scaled)
                p_below.restore()
            else:
                has_above = True
                p_above.save()
                p_above.setOpacity(d["opacity"])
                p_above.drawPixmap(rect.topLeft(), scaled)
                p_above.restore()

        p_below.end()
        p_above.end()

        self._static_below_char = below
        self._static_above_char = above if has_above else None

        # Собираем эталонный снимок сцены для оптического преломления Liquid Glass
        comp = QPixmap(below)
        pc = QPainter(comp)
        pc.setRenderHint(QPainter.Antialiasing)
        pc.setRenderHint(QPainter.SmoothPixmapTransform)
        if self._char_crop_img is not None:
            pc.save()
            pc.setOpacity(self._char_opacity)
            pc.drawImage(
                QRectF(self._char_base_pos.x(), self._char_base_pos.y(), self._char_dst_size.x(), self._char_dst_size.y()),
                self._char_crop_img,
                QRectF(0.0, 0.0, float(self._char_crop_img.width()), float(self._char_crop_img.height())),
            )
            pc.restore()
        if self._static_above_char is not None:
            pc.drawPixmap(0, 0, self._static_above_char)
        pc.end()

        blur_pix = build_gaussian_blur_pixmap(comp, radius=16)
        sharp_img = comp.toImage().convertToFormat(QImage.Format_RGBA8888)
        blur_img = blur_pix.toImage().convertToFormat(QImage.Format_RGBA8888) if blur_pix else sharp_img

        self._bg_img_w = sharp_img.width()
        self._bg_img_h = sharp_img.height()
        self._bg_bpl = sharp_img.bytesPerLine()
        self._sharp_bg_raw = bytes(sharp_img.constBits())
        self._blur_bg_raw = bytes(blur_img.constBits())

    def build_glass_lens_for(self, geom, is_circle=False):
        return render_liquid_glass_lens(
            self._sharp_bg_raw,
            self._blur_bg_raw,
            self._bg_img_w,
            self._bg_img_h,
            self._bg_bpl,
            geom,
            is_circle=is_circle,
        )

    def _tick_character_anim(self):
        if self.editor_mode:
            if self._char_dx != 0.0:
                self._char_dx = 0.0
                self.update(self._char_dirty_rect if not self._char_dirty_rect.isEmpty() else self.rect())
            return
        if self._char_crop_img is None:
            return
        elapsed = time.perf_counter() - self._anim_t0
        self._char_dx = math.sin(elapsed * self._char_speed) * self._char_amp
        self.update(self._char_dirty_rect if not self._char_dirty_rect.isEmpty() else self.rect())

    def _build_controls(self):
        self.opt_btn = LiquidGlassButton(self, "ОТКРЫТЬ ОПТИМИЗАТОР", kind="pill_action")
        self.opt_btn.clicked.connect(self.app.open_optimizer_from_launcher)

        self.min_btn = LiquidGlassButton(self, "", kind="circle_min")
        self.min_btn.clicked.connect(self.showMinimized)

        self.cls_btn = LiquidGlassButton(self, "", kind="circle_close")
        self.cls_btn.clicked.connect(self.close)

        self.online_pill = LiquidGlassOnlinePill(self, "ПРОВЕРКА ОНЛАЙНА...")

        self.logo_lbl = QLabel(self)
        self.logo_lbl.setAlignment(Qt.AlignCenter)
        self.logo_lbl.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.logo_lbl.setStyleSheet("background: transparent; border: none;")
        self._logo_opacity_fx = QGraphicsOpacityEffect(self.logo_lbl)
        self.logo_lbl.setGraphicsEffect(self._logo_opacity_fx)

        self.play_btn = ImageHoverButton(self.play_pix, "▶  ИГРАТЬ", self)
        self.play_btn.clicked.connect(self.app.launch_afterlight_autoconnect)

        self.profile_btn = ImageHoverButton(self.profile_pix, "⚙  НАСТРОИТЬ ПРОФИЛЬ", self)
        self.profile_btn.clicked.connect(lambda: self.app.edit_afterlight_creds(launch_after=False))

        self.ui_widgets = {
            "online_pill": self.online_pill,
            "logo":        self.logo_lbl,
            "play_btn":    self.play_btn,
            "profile_btn": self.profile_btn,
            "opt_btn":     self.opt_btn,
        }

    def refresh_account_ui(self):
        """Обновляет подсказки кнопок именем активного аккаунта."""
        user = str(self.app.cfg.get("afterlight_user", "")).strip()
        accs = self.app.cfg.get("afterlight_accounts") or []
        cnt = len(accs) if isinstance(accs, list) and accs else (1 if user else 0)
        if user:
            self.play_btn.setToolTip(f"Войти на AFTERLIGHT под аккаунтом: {user}")
            extra = f" (всего профилей: {cnt})" if cnt > 1 else ""
            self.profile_btn.setToolTip(f"Активный аккаунт: {user}{extra}")
        else:
            self.play_btn.setToolTip("Нажмите «Играть» — предложит создать профиль для входа")
            self.profile_btn.setToolTip("Создать и настроить профили AFTERLIGHT")

    def update_live_status(self, info):
        if info and info.get("online"):
            self.online_pill.set_status(
                f"ОНЛАЙН  {info['players']}/{info['max_players']}   ·   {info['ping_ms']} мс",
                "#4ADE80",
                "#FFFFFF",
            )
        else:
            self.online_pill.set_status(
                "СЕРВЕР ОФЛАЙН / НЕДОСТУПЕН",
                "#F87171",
                "#FEE2E2",
            )

    def get_layer_rect(self, key):
        d = self.layout_cfg[key]
        w, h = self.width(), self.height()
        rw = max(16, int(round(w * d["w"])))
        rh = max(16, int(round(h * d["h"])))
        cx = int(round(w * d["x"]))
        cy = int(round(h * d["y"]))

        # Плавное масштабирование стеклянных капсул без наезда на системные кнопки
        if key == "online_pill":
            rh = max(24, rh)
            top = min(cy - rh // 2, h - rh - 6)
            top = max(6, top)
            return QRect(cx - rw // 2, top, rw, rh)
        if key == "opt_btn":
            rh = max(24, rh)

        return QRect(cx - rw // 2, cy - rh // 2, rw, rh)

    def set_layer_props(self, key, **kwargs):
        if key not in self.layout_cfg:
            return
        self.layout_cfg[key].update(kwargs)
        if key in IMAGE_LAYER_FILES:
            self._rebuild_layer_caches()
        self._layout_controls()
        self.update()
        if self.editor_overlay.isVisible():
            self.editor_overlay.update()
        if self.editor_panel is not None and self.editor_panel.isVisible():
            self.editor_panel.sync_from_launcher()

    def set_editor_mode(self, enabled):
        self.editor_mode = bool(enabled)
        if self.editor_mode:
            self._char_dx = 0.0
            if self.editor_panel is None:
                self.editor_panel = LayerEditorPanel(self)
            self.editor_overlay.setGeometry(self.rect())
            self.editor_overlay.show()
            self.editor_overlay.raise_()
            self.cls_btn.raise_()
            self.min_btn.raise_()

            # Ставим панель справа от окна лаунчера (или у правого края экрана)
            scr = QApplication.primaryScreen().availableGeometry()
            px = min(self.x() + self.width() + 12, scr.right() - self.editor_panel.width() - 8)
            py = max(scr.top() + 12, self.y())
            self.editor_panel.move(px, py)
            self.editor_panel.sync_from_launcher()
            self.editor_panel.show()
            self.editor_panel.raise_()
            self.update()
        else:
            self.editor_overlay.hide()
            if self.editor_panel is not None:
                self.editor_panel.hide()

    def handle_editor_key(self, event):
        if event.key() == Qt.Key_F4 and not event.isAutoRepeat():
            now = time.monotonic()
            if now - self._f4_last_ts > 3.5:
                self._f4_taps = 0
            self._f4_last_ts = now
            self._f4_taps += 1
            if self._f4_taps >= EDITOR_SECRET_TAPS:
                self._f4_taps = 0
                self.set_editor_mode(not self.editor_mode)
            return True

        if not self.editor_mode or not self.selected_layer_key:
            return False
        step = 0.010 if (event.modifiers() & Qt.ShiftModifier) else 0.002
        d = self.layout_cfg[self.selected_layer_key]
        if event.key() == Qt.Key_Left:
            self.set_layer_props(self.selected_layer_key, x=round(d["x"] - step, 3))
            return True
        if event.key() == Qt.Key_Right:
            self.set_layer_props(self.selected_layer_key, x=round(d["x"] + step, 3))
            return True
        if event.key() == Qt.Key_Up:
            self.set_layer_props(self.selected_layer_key, y=round(d["y"] - step, 3))
            return True
        if event.key() == Qt.Key_Down:
            self.set_layer_props(self.selected_layer_key, y=round(d["y"] + step, 3))
            return True
        if event.key() == Qt.Key_Escape:
            self.set_editor_mode(False)
            return True
        return False

    def _layout_controls(self):
        w, h = self.width(), self.height()

        # Системные стеклянные кнопки окна (свернуть / закрыть) в правом верхнем углу
        btn_h = max(24, int(h * 0.052))
        ctrl_w = btn_h
        top_y = int(h * 0.032)
        right_m = int(w * 0.025)
        gap_sys = max(6, int(w * 0.007))
        min_x = w - right_m - ctrl_w * 2 - gap_sys
        self.cls_btn.setGeometry(w - right_m - ctrl_w, top_y, ctrl_w, btn_h)
        self.min_btn.setGeometry(min_x, top_y, ctrl_w, btn_h)

        # Раскладка всех UI-виджетов из LAYOUT_PRESET с учётом z-порядка
        ui_ordered = sorted(self.ui_widgets.keys(), key=lambda k: self.layout_cfg[k]["z"])
        for key in ui_ordered:
            widget = self.ui_widgets[key]
            d = self.layout_cfg[key]
            rect = self.get_layer_rect(key)
            # Не даём кнопке оптимизатора наехать на кнопку "—" при сжатии окна
            if key == "opt_btn" and not self.editor_mode:
                max_right = min_x - gap_sys
                if rect.right() > max_right:
                    rect.moveRight(max_right)
            widget.setGeometry(rect)
            widget.setVisible(bool(d["visible"]))
            widget.raise_()

            if key == "logo":
                self._logo_opacity_fx.setOpacity(d["opacity"])
                if self.logo_pix:
                    pix = flip_pixmap(self.logo_pix, d["flip_x"], d["flip_y"])
                    self.logo_lbl.setPixmap(pix.scaled(rect.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
                else:
                    self.logo_lbl.setText("AFTERLIGHT")
                    self.logo_lbl.setFont(QFont("Segoe UI", 24, QFont.Bold))
                    self.logo_lbl.setStyleSheet("color: #FACC15; background: transparent;")
            elif isinstance(widget, (LiquidGlassOnlinePill, LiquidGlassButton)):
                widget.set_opacity(d["opacity"])
                widget.rebuild_glass()
            elif isinstance(widget, ImageHoverButton):
                widget.apply_visual_props(d["flip_x"], d["flip_y"], d["opacity"])

        self.min_btn.rebuild_glass()
        self.cls_btn.rebuild_glass()
        self.min_btn.raise_()
        self.cls_btn.raise_()
        if self.editor_mode:
            self.editor_overlay.setGeometry(self.rect())
            self.editor_overlay.raise_()

    def _apply_win10_mask_if_needed(self):
        if self._native_rounded or self.width() <= 0 or self.height() <= 0:
            self.clearMask()
            return
        path = QPainterPath()
        path.addRoundedRect(0, 0, self.width(), self.height(), 16, 16)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply_win10_mask_if_needed()
        self._rebuild_layer_caches()
        self._layout_controls()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        rect = self.rect()
        upd = event.rect().intersected(rect)

        # 1. Быстрый срез статичного фона под персонажем
        if self._static_below_char is not None:
            p.drawPixmap(upd, self._static_below_char, upd)
        else:
            p.fillRect(upd, QColor("#0B0D14"))

        # 2. Персонаж: рендер напрямую из hi-res исходника без сдвига по Y и без двойного мыла
        if self._char_crop_img is not None:
            sw = float(self._char_crop_img.width())
            sh = float(self._char_crop_img.height())
            dw = self._char_dst_size.x()
            dh = self._char_dst_size.y()
            # Если исходник ровно 1:1 с окном, микро-разница 0.05 px по X сохраняет плавность без мыла по Y
            if abs(sw - dw) < 0.05:
                dw += 0.05
            dst = QRectF(self._char_base_pos.x() + self._char_dx, self._char_base_pos.y(), dw, dh)
            if dst.intersects(QRectF(upd)):
                p.save()
                p.setOpacity(self._char_opacity)
                p.drawImage(dst, self._char_crop_img, QRectF(0.0, 0.0, sw, sh))
                p.restore()

        # 3. Быстрый срез верхних HUD-слоёв (метки, пыль)
        if self._static_above_char is not None:
            p.drawPixmap(upd, self._static_above_char, upd)

    def _on_fade_in_done(self):
        self.setWindowOpacity(1.0)
        self._anim_t0 = time.perf_counter()
        self._char_dx = 0.0
        if self.isVisible() and not self._anim_timer.isActive():
            self._anim_timer.start()

    def showEvent(self, event):
        super().showEvent(event)
        self._native_rounded = apply_launcher_native_frame(int(self.winId()))
        self._apply_win10_mask_if_needed()
        self.setFocus()
        self.refresh_account_ui()
        self._anim_timer.stop()
        self._char_dx = 0.0
        if self._fade_anim is not None:
            self._fade_anim.stop()
        self.setWindowOpacity(0.0)
        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setDuration(380)
        self._fade_anim.setStartValue(0.0)
        self._fade_anim.setEndValue(1.0)
        self._fade_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._fade_anim.finished.connect(self._on_fade_in_done)
        self._fade_anim.start()

    def keyPressEvent(self, event):
        if self.handle_editor_key(event):
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if not self.editor_mode and event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if not self.editor_mode and self._drag_pos and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None

    def hideEvent(self, event):
        self._anim_timer.stop()
        if self._fade_anim is not None:
            self._fade_anim.stop()
        if self.editor_panel is not None:
            self.editor_panel.hide()
        super().hideEvent(event)

    def closeEvent(self, event):
        self._anim_timer.stop()
        if self.editor_panel is not None:
            self.editor_panel.hide()
        if (
            not getattr(self.app, "_force_quit", False)
            and self.app.cfg.get("minimize_to_tray", False)
            and self.app.tray_icon
            and self.app.tray_icon.isVisible()
        ):
            event.ignore()
            self.hide()
            if not self.app._tray_notified:
                self.app._tray_notified = True
                self.app.tray_icon.showMessage(
                    "HATElove_optimizator работает в фоне",
                    "Свёрнуто в трей. Нажмите ПКМ по иконке для выхода или запуска игры.",
                    self.app.tray_icon.MessageIcon.Information,
                    3000,
                )
            return
        event.accept()
        self.app._quit_from_tray()
