"""Main.py – Pyvelution: Nargle Evolution Simulator
Pygame-based UI with input screen, live simulation view, and end-of-run summary.

Controls (during simulation)
-----------------------------
Space       – pause / resume
+ / =       – increase simulation speed (doubles: 1x → 2x → 4x → 8x → 16x → 32x)
-           – decrease simulation speed
R           – restart (return to parameter screen)
Q / Escape  – quit
"""

import json
import os
import sys
import time
import traceback
import pygame

from simulation import Simulation

# ── Layout ────────────────────────────────────────────────────────────────────
WINDOW_W  = 1060   # initial width
WINDOW_H  = 680    # initial height

DEFAULT_STEP_S = 0.25   # real-time seconds per simulation step
FAST_FORWARD_PLOT_UPDATE_SEASONS = 1
SEASON_RES_OPTIONS = ("ALL", "EVERY 5", "EVERY 10", "EVERY 50")
ENV_SIZE_OPTIONS = ("Small", "Medium", "Large")
SEASON_LENGTH_OPTIONS = ("Short", "Medium", "Long")
INHERITANCE_OPTIONS = ("Gaussian", "Uniform")
SETTINGS_FILE = os.path.join(os.path.dirname(__file__), "pyvelution_settings.json")
CORE_DEFAULTS = ["5", "2.5", "3.0", "1000", "75", "200"]
ADV_DEFAULTS = ["6", "100", "4", "25", "1000", "5", "2.0", "50", "25", "50", "50", "10", "Gaussian", "Small", "Short", "50", "40", "1.5"]
MODE_DEFAULT = "EVERY 5"


def get_layout(w: int, h: int, grid_size: int = 50) -> dict:
    """Compute all layout values from the current window dimensions."""
    # Grid occupies the left portion; cell size fills available height or ~60% width
    grid_max_px = min(int(w * 0.60) - 20, h - 20)
    cell        = max(2, grid_max_px // max(grid_size, 1))
    grid_px     = grid_size * cell
    grid_ox     = 10
    grid_oy     = max(5, (h - grid_px) // 2)
    stats_x     = grid_ox + grid_px + 10
    stats_w     = max(180, w - stats_x - 10)
    return {
        "cell":    cell,
        "grid_px": grid_px,
        "grid_ox": grid_ox,
        "grid_oy": grid_oy,
        "stats_x": stats_x,
        "stats_w": stats_w,
        "w":       w,
        "h":       h,
    }

# ── Colour palette ────────────────────────────────────────────────────────────
C_BG       = ( 12,  12,  28)
C_GRID_BG  = ( 18,  18,  40)
C_GRIDLINE = ( 30,  30,  58)
C_MALE     = ( 70, 130, 245)
C_FEMALE   = (240,  80, 140)
C_FOOD     = ( 80, 210, 110)
C_TEXT     = (210, 210, 230)
C_DIM      = (130, 130, 160)
C_ACCENT   = (120, 180, 255)
C_PANEL    = ( 20,  20,  45)
C_IN_BG    = ( 30,  30,  60)
C_IN_ACT   = ( 50,  50,  90)
C_IN_BDR   = ( 80,  80, 120)
C_IN_ABDR  = (120, 150, 255)
C_WARN     = (255, 100, 100)
C_SPEED    = (200, 150,  80)
C_GOLD     = (255, 220,  80)
C_POP_LINE = (120, 180, 255)
C_GREEN    = (120, 220, 120)
C_SMELL    = (100, 220, 210)
C_COURT    = (255, 170, 100)
C_STRENGTH = (255, 110, 110)
C_AGGRO    = (255, 120, 220)
C_SELECT   = (170, 220, 120)
C_BLUFF    = (255, 160,  50)   # amber  – Bluff Wager
C_DETECT   = (160,  80, 255)   # violet – Detect Bluff
C_UNMATED_M = (255,  80, 140)  # rose   – unmated males %
C_SPARK    = (255, 210, 120)

# ── Fonts (populated after pygame.init) ───────────────────────────────────────
FONTS: dict = {}


def _init_fonts() -> None:
    FONTS["title"] = pygame.font.SysFont("Segoe UI", 32, bold=True)
    FONTS["head"]  = pygame.font.SysFont("Segoe UI", 20, bold=True)
    FONTS["body"]  = pygame.font.SysFont("Segoe UI", 16)
    FONTS["small"] = pygame.font.SysFont("Segoe UI", 13)
    FONTS["tiny"]  = pygame.font.SysFont("Segoe UI", 11)


# ── Drawing utilities ─────────────────────────────────────────────────────────

def blit_text(
    surf: pygame.Surface,
    text: str,
    font: str,
    color: tuple,
    x: int,
    y: int,
    align: str = "left",
) -> int:
    """Render text and return its pixel height."""
    s = FONTS[font].render(text, True, color)
    if align == "center":
        x -= s.get_width() // 2
    elif align == "right":
        x -= s.get_width()
    surf.blit(s, (x, y))
    return s.get_height()


def draw_bar(
    surf: pygame.Surface,
    x: int, y: int, w: int, h: int,
    value: float, max_val: float,
    color: tuple,
    bg: tuple = (40, 40, 70),
) -> None:
    pygame.draw.rect(surf, bg, (x, y, w, h), border_radius=4)
    fill = int(w * min(max(value / max(max_val, 1), 0.0), 1.0))
    if fill > 0:
        pygame.draw.rect(surf, color, (x, y, fill, h), border_radius=4)


# ── Input box widget ──────────────────────────────────────────────────────────

class InputBox:
    def __init__(
        self,
        x: int, y: int, w: int, h: int,
        label: str,
        default: str,
        validator=None,
        hint: str = "",
    ) -> None:
        self.rect      = pygame.Rect(x, y, w, h)
        self.label     = label
        self.hint      = hint
        self.text      = default
        self.active    = False
        self.validator = validator

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.MOUSEBUTTONDOWN:
            self.active = self.rect.collidepoint(event.pos)
        elif event.type == pygame.KEYDOWN and self.active:
            if event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
            elif event.key not in (
                pygame.K_RETURN, pygame.K_TAB, pygame.K_ESCAPE
            ):
                if len(self.text) < 14:
                    self.text += event.unicode

    def is_valid(self) -> bool:
        return self.validator(self.text) if self.validator else True

    def draw(self, surf: pygame.Surface) -> None:
        # Label
        lbl = FONTS["body"].render(self.label, True, C_TEXT)
        surf.blit(lbl, (self.rect.x, self.rect.y - 22))

        # Box
        bg     = C_IN_ACT if self.active else C_IN_BG
        border = C_IN_ABDR if self.active else C_IN_BDR
        pygame.draw.rect(surf, bg,     self.rect, border_radius=6)
        pygame.draw.rect(surf, border, self.rect, 2, border_radius=6)

        # Value text
        color = C_TEXT if self.is_valid() else C_WARN
        txt = FONTS["body"].render(self.text, True, color)
        surf.blit(
            txt,
            (self.rect.x + 8, self.rect.y + (self.rect.h - txt.get_height()) // 2),
        )

        # Hint
        if self.hint:
            h_surf = FONTS["tiny"].render(self.hint, True, C_DIM)


# ── Validators ────────────────────────────────────────────────────────────────

def _v_pos_float(s: str) -> bool:
    try:
        return float(s) > 0
    except ValueError:
        return False


def _v_speed(s: str) -> bool:
    try:
        v = float(s)
        return 1.0 <= v <= 5.0
    except ValueError:
        return False


def _v_mult(s: str) -> bool:
    try:
        return float(s) >= 1.0
    except ValueError:
        return False


def _v_pos_int(s: str) -> bool:
    try:
        return int(s) >= 1
    except ValueError:
        return False


def _v_smell_range(s: str) -> bool:
    try:
        v = float(s)
        return 2.0 <= v <= 15.0
    except ValueError:
        return False


def _v_court_range(s: str) -> bool:
    try:
        v = float(s)
        return 10.0 <= v <= 100.0
    except ValueError:
        return False


def _core_texts_valid(core_texts: list[str]) -> bool:
    core_validators = [_v_pos_float, _v_speed, _v_mult, _v_pos_int, _v_pos_int, _v_pos_float]
    return len(core_texts) == len(core_validators) and all(v(t) for v, t in zip(core_validators, core_texts))


def _env_size_value(mode: str) -> int:
    return {"Small": 50, "Medium": 100, "Large": 150}.get(mode, 50)


def _season_length_value(mode: str) -> int:
    return {"Short": 400, "Medium": 800, "Long": 1200}.get(mode, 400)


def _settings_payload(core_texts: list[str], adv_texts: list[str], season_mode: str) -> dict:
    return {
        "core": list(core_texts),
        "advanced": list(adv_texts),
        "season_resolution": season_mode,
    }


def _sanitize_payload(payload: dict | None) -> tuple[list[str], list[str], str]:
    if not isinstance(payload, dict):
        return list(CORE_DEFAULTS), list(ADV_DEFAULTS), MODE_DEFAULT
    core = payload.get("core", CORE_DEFAULTS)
    adv = payload.get("advanced", ADV_DEFAULTS)
    mode = payload.get("season_resolution", MODE_DEFAULT)
    if not isinstance(core, list) or len(core) != len(CORE_DEFAULTS):
        core = list(CORE_DEFAULTS)
    else:
        core = [str(v) for v in core]
    if not isinstance(adv, list):
        adv = list(ADV_DEFAULTS)
    else:
        adv = [str(v) for v in adv]
        # Legacy layout (< mate selectivity era)
        if len(adv) == 7:
            adv = adv[:5] + [ADV_DEFAULTS[5]] + adv[5:]
        # Legacy layout (< strength/aggression/selectivity era)
        if len(adv) == 8:
            adv = adv[:6] + [ADV_DEFAULTS[6], ADV_DEFAULTS[7], ADV_DEFAULTS[8], ADV_DEFAULTS[9], ADV_DEFAULTS[10], ADV_DEFAULTS[11]] + adv[6:]
        # Legacy layout where court was an inheritable trait at index 2.
        if len(adv) == 14:
            try:
                old_court = float(adv[2])
            except ValueError:
                old_court = None
            if old_court is not None and old_court > 12.0:
                court_pct = max(10.0, min(100.0, old_court * 2.0))
                adv = [
                    adv[0], adv[1], adv[3], adv[4], adv[5], adv[6], adv[7], adv[8], adv[9], adv[10], adv[11],
                    f"{court_pct:.0f}", adv[12], adv[13],
                ]
        # Add inheritance settings to current-schema saves made before these fields existed.
        if len(adv) == 14:
            adv = adv[:12] + [ADV_DEFAULTS[12], ADV_DEFAULTS[13]] + adv[12:]
        if len(adv) == 12:
            adv = adv[:9] + [ADV_DEFAULTS[9]] + [adv[9], ADV_DEFAULTS[11]] + adv[10:]
        # Add bluff/detect traits to saves made before these traits existed.
        if len(adv) == 16:
            adv = adv + [ADV_DEFAULTS[16], ADV_DEFAULTS[17]]
        # Legacy schema with aggression still present: drop aggression field.
        if len(adv) == 19:
            adv = adv[:7] + adv[8:]
        # Add detect_bluff_mult_max cost to saves made before this cost existed.
        if len(adv) == 17:
            adv = adv + [ADV_DEFAULTS[17]]
        if len(adv) != len(ADV_DEFAULTS):
            adv = list(ADV_DEFAULTS)
        if adv[12] not in INHERITANCE_OPTIONS:
            adv[12] = ADV_DEFAULTS[12]
        if adv[13] not in ENV_SIZE_OPTIONS:
            adv[13] = ADV_DEFAULTS[13]
        if adv[14] not in SEASON_LENGTH_OPTIONS:
            adv[14] = ADV_DEFAULTS[14]
    if mode not in SEASON_RES_OPTIONS:
        mode = MODE_DEFAULT
    return core, adv, mode


def _load_settings_store() -> dict:
    if not os.path.exists(SETTINGS_FILE):
        return {"default": _settings_payload(CORE_DEFAULTS, ADV_DEFAULTS, MODE_DEFAULT), "presets": {}}
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {"default": _settings_payload(CORE_DEFAULTS, ADV_DEFAULTS, MODE_DEFAULT), "presets": {}}
    if not isinstance(data, dict):
        return {"default": _settings_payload(CORE_DEFAULTS, ADV_DEFAULTS, MODE_DEFAULT), "presets": {}}
    presets = data.get("presets", {})
    if not isinstance(presets, dict):
        presets = {}
    clean_presets = {}
    for name, payload in presets.items():
        if isinstance(name, str) and name.strip():
            core, adv, mode = _sanitize_payload(payload)
            clean_presets[name] = _settings_payload(core, adv, mode)
    core, adv, mode = _sanitize_payload(data.get("default"))
    return {"default": _settings_payload(core, adv, mode), "presets": clean_presets}


def _save_settings_store(store: dict) -> None:
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=2)


def _load_default_form_state() -> tuple[list[str], list[str], str]:
    store = _load_settings_store()
    return _sanitize_payload(store.get("default"))


def _save_default_form_state(core_texts: list[str], adv_texts: list[str], season_mode: str) -> None:
    store = _load_settings_store()
    store["default"] = _settings_payload(core_texts, adv_texts, season_mode)
    _save_settings_store(store)


def _save_named_preset(name: str, core_texts: list[str], adv_texts: list[str], season_mode: str) -> None:
    store = _load_settings_store()
    store.setdefault("presets", {})[name] = _settings_payload(core_texts, adv_texts, season_mode)
    _save_settings_store(store)


def _load_named_preset(name: str) -> tuple[list[str], list[str], str] | None:
    store = _load_settings_store()
    payload = store.get("presets", {}).get(name)
    if payload is None:
        return None
    return _sanitize_payload(payload)


def _list_preset_names() -> list[str]:
    store = _load_settings_store()
    return sorted(store.get("presets", {}).keys(), key=str.lower)


def screen_name_dialog(
    surf: pygame.Surface,
    clock: pygame.time.Clock,
    title: str,
    prompt: str,
    default_text: str = "",
) -> str | None:
    text = default_text
    err_msg = ""
    while True:
        surf = pygame.display.get_surface()
        w, h = surf.get_size()
        box = pygame.Rect(w // 2 - 220, h // 2 - 18, 440, 38)
        ok_btn = pygame.Rect(w // 2 - 155, h // 2 + 44, 140, 38)
        cancel_btn = pygame.Rect(w // 2 + 15, h // 2 + 44, 140, 38)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F11:
                    pygame.display.toggle_fullscreen()
                elif event.key == pygame.K_ESCAPE:
                    return None
                elif event.key == pygame.K_RETURN:
                    if text.strip():
                        return text.strip()
                    err_msg = "Name cannot be empty."
                elif event.key == pygame.K_BACKSPACE:
                    text = text[:-1]
                elif len(text) < 32 and event.unicode.isprintable():
                    text += event.unicode
            if event.type == pygame.MOUSEBUTTONDOWN:
                if ok_btn.collidepoint(event.pos):
                    if text.strip():
                        return text.strip()
                    err_msg = "Name cannot be empty."
                if cancel_btn.collidepoint(event.pos):
                    return None

        surf.fill(C_BG)
        blit_text(surf, title, "title", C_ACCENT, w // 2, h // 2 - 110, "center")
        blit_text(surf, prompt, "small", C_DIM, w // 2, h // 2 - 72, "center")
        pygame.draw.rect(surf, C_IN_BG, box, border_radius=6)
        pygame.draw.rect(surf, C_IN_ABDR, box, 2, border_radius=6)
        txt_s = FONTS["body"].render(text, True, C_TEXT)
        surf.blit(txt_s, (box.x + 8, box.y + (box.h - txt_s.get_height()) // 2))
        if err_msg:
            blit_text(surf, err_msg, "small", C_WARN, w // 2, h // 2 + 92, "center")
        for btn, label, base in [(ok_btn, "Save", (42, 95, 42)), (cancel_btn, "Cancel", (80, 45, 45))]:
            hov = btn.collidepoint(pygame.mouse.get_pos())
            col = tuple(min(255, v + 25) for v in base) if hov else base
            pygame.draw.rect(surf, col, btn, border_radius=8)
            blit_text(surf, label, "body", C_TEXT, btn.centerx, btn.y + 10, "center")
        pygame.display.flip()
        clock.tick(30)


def screen_load_settings_dialog(
    surf: pygame.Surface,
    clock: pygame.time.Clock,
) -> str | None:
    names = _list_preset_names()
    if not names:
        return None
    idx = 0
    scroll = 0
    while True:
        surf = pygame.display.get_surface()
        w, h = surf.get_size()
        rows_fit = max(4, min(len(names), (h - 220) // 34))
        scroll = max(0, min(scroll, max(0, len(names) - rows_fit)))
        idx = max(scroll, min(idx, min(len(names) - 1, scroll + rows_fit - 1)))
        ok_btn = pygame.Rect(w // 2 - 155, h - 74, 140, 38)
        cancel_btn = pygame.Rect(w // 2 + 15, h - 74, 140, 38)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F11:
                    pygame.display.toggle_fullscreen()
                elif event.key == pygame.K_ESCAPE:
                    return None
                elif event.key == pygame.K_UP:
                    idx = max(0, idx - 1)
                    scroll = min(scroll, idx)
                elif event.key == pygame.K_DOWN:
                    idx = min(len(names) - 1, idx + 1)
                    if idx >= scroll + rows_fit:
                        scroll = idx - rows_fit + 1
                elif event.key == pygame.K_RETURN:
                    return names[idx]
            if event.type == pygame.MOUSEBUTTONDOWN:
                if ok_btn.collidepoint(event.pos):
                    return names[idx]
                if cancel_btn.collidepoint(event.pos):
                    return None
                if event.button == 4:
                    scroll = max(0, scroll - 1)
                    idx = max(scroll, idx - 1)
                if event.button == 5:
                    scroll = min(max(0, len(names) - rows_fit), scroll + 1)
                    idx = min(len(names) - 1, idx + 1)
                y0 = 120
                for row_i, name in enumerate(names[scroll:scroll + rows_fit]):
                    rect = pygame.Rect(w // 2 - 260, y0 + row_i * 34, 520, 28)
                    if rect.collidepoint(event.pos):
                        idx = scroll + row_i
            if event.type == pygame.MOUSEWHEEL:
                scroll = max(0, min(max(0, len(names) - rows_fit), scroll - event.y))

        surf.fill(C_BG)
        blit_text(surf, "LOAD SETTINGS", "title", C_ACCENT, w // 2, 30, "center")
        blit_text(surf, "Choose a saved preset", "small", C_DIM, w // 2, 66, "center")
        y0 = 120
        for row_i, name in enumerate(names[scroll:scroll + rows_fit]):
            abs_i = scroll + row_i
            rect = pygame.Rect(w // 2 - 260, y0 + row_i * 34, 520, 28)
            sel = abs_i == idx
            pygame.draw.rect(surf, C_IN_ACT if sel else C_IN_BG, rect, border_radius=6)
            pygame.draw.rect(surf, C_IN_ABDR if sel else C_IN_BDR, rect, 2, border_radius=6)
            blit_text(surf, name, "body", C_TEXT, rect.x + 10, rect.y + 5)
        blit_text(surf, "[Up/Down] select   [Enter] load   [Esc] cancel", "tiny", C_DIM, w // 2, h - 110, "center")
        for btn, label, base in [(ok_btn, "Load", (42, 95, 42)), (cancel_btn, "Cancel", (80, 45, 45))]:
            hov = btn.collidepoint(pygame.mouse.get_pos())
            col = tuple(min(255, v + 25) for v in base) if hov else base
            pygame.draw.rect(surf, col, btn, border_radius=8)
            blit_text(surf, label, "body", C_TEXT, btn.centerx, btn.y + 10, "center")
        pygame.display.flip()
        clock.tick(30)


def _season_resolution_stride(mode: str) -> int:
    m = mode.strip().upper()
    if m == "EVERY 5":
        return 5
    if m == "EVERY 10":
        return 10
    if m == "EVERY 50":
        return 50
    return 1


def _is_visible_season(season: int, stride: int) -> bool:
    return stride == 1 or season == 1 or (season % stride == 0)


def _next_visible_season(season: int, stride: int, num_seasons: int) -> int:
    if stride == 1 or season <= 1:
        return min(season, num_seasons)
    if season < stride:
        return min(stride, num_seasons)
    nxt = ((season + stride - 1) // stride) * stride
    return min(nxt, num_seasons)


def screen_settings(
    surf: pygame.Surface,
    clock: pygame.time.Clock,
    core_texts: list[str],
    adv_texts: list[str],
    season_mode: str,
) -> tuple[list[str], list[str], str]:
    """Advanced settings screen for evolved trait defaults and season resolution."""
    LABELS = [
        "Smell range (static, 2.0 - 15.0)",
        "Smell energy cost per unit range",
        "Court range (% of map edge, 10 - 100)",
        "Litter size",
        "Initial population size",
    ]
    HINTS = [
        "Applies to all Nargles (not inherited)",
        "Upfront deduction = cost x smell range",
        "Gen-1 varies around this average",
        "Offspring produced per mated female",
        "Generation-1 Nargle count",
    ]
    VALIDATORS = [_v_smell_range, _v_pos_float, _v_court_range, _v_pos_int, _v_pos_int]

    texts = list(adv_texts[:5])
    env_mode = adv_texts[14] if len(adv_texts) > 14 and adv_texts[14] in ENV_SIZE_OPTIONS else ADV_DEFAULTS[14]
    season_len_mode = adv_texts[15] if len(adv_texts) > 15 and adv_texts[15] in SEASON_LENGTH_OPTIONS else ADV_DEFAULTS[15]
    mode = season_mode if season_mode in SEASON_RES_OPTIONS else MODE_DEFAULT
    active = 0
    err_msg = ""
    scroll = 0

    def _layout(w: int, h: int) -> dict:
        pad = max(18, int(w * 0.035))
        top = 108
        col_gap = max(18, int(w * 0.025))
        col_w = max(260, (w - pad * 2 - col_gap) // 2)
        left_x = pad
        right_x = left_x + col_w + col_gap
        row_gap = 82
        box_h = 34

        # Text fields in two columns: 3 on the left, 2 on the right.
        rows = []
        field_positions = [
            (left_x, top + 0 * row_gap),
            (left_x, top + 1 * row_gap),
            (left_x, top + 2 * row_gap),
            (right_x, top + 0 * row_gap),
            (right_x, top + 1 * row_gap),
        ]
        for x, y_lbl in field_positions:
            y_box = y_lbl + 20
            rows.append((x, y_lbl, y_box, col_w, box_h))

        # Choice groups arranged in a compact grid below the text fields.
        group_top = top + 3 * row_gap + 8

        opt4_w = min(112, (w - pad * 2 - 24) // 4)
        opt4_total = opt4_w * 4 + 8 * 3
        opt4_x = w // 2 - opt4_total // 2
        res_opts = [
            pygame.Rect(opt4_x + i * (opt4_w + 8), group_top + 26, opt4_w, 34)
            for i in range(4)
        ]

        env_top = group_top + 74
        opt3_w = min(132, (w - pad * 2 - 16) // 3)
        left_total = opt3_w * 3 + 8 * 2
        left_group_x = left_x + max(0, (col_w - left_total) // 2)
        env_opts = [
            pygame.Rect(left_group_x + i * (opt3_w + 8), env_top + 26, opt3_w, 34)
            for i in range(3)
        ]

        right_total = opt3_w * 3 + 8 * 2
        right_group_x = right_x + max(0, (col_w - right_total) // 2)
        len_opts = [
            pygame.Rect(right_group_x + i * (opt3_w + 8), env_top + 26, opt3_w, 34)
            for i in range(3)
        ]

        # Buttons wrap to two rows to avoid horizontal overflow.
        btn_w = min(156, max(120, (w - pad * 2 - 24) // 3))
        btn_h = 38
        btn_gap = 12
        btn_top = env_top + 88
        row1_total = btn_w * 3 + btn_gap * 2
        row1_x = w // 2 - row1_total // 2
        save_default = pygame.Rect(row1_x, btn_top, btn_w, btn_h)
        save_as = pygame.Rect(row1_x + btn_w + btn_gap, btn_top, btn_w, btn_h)
        load_btn = pygame.Rect(row1_x + 2 * (btn_w + btn_gap), btn_top, btn_w, btn_h)

        row2_total = btn_w * 2 + btn_gap
        row2_x = w // 2 - row2_total // 2
        save = pygame.Rect(row2_x, btn_top + btn_h + 10, btn_w, btn_h)
        cancel = pygame.Rect(row2_x + btn_w + btn_gap, btn_top + btn_h + 10, btn_w, btn_h)
        return {
            "rows": rows,
            "res_opts": res_opts,
            "env_opts": env_opts,
            "len_opts": len_opts,
            "save_default": save_default,
            "save_as": save_as,
            "load": load_btn,
            "save": save,
            "cancel": cancel,
            "cx": w // 2,
            "group_top": group_top,
            "env_top": env_top,
            "buttons_bottom": btn_top + btn_h * 2 + 10,
        }

    last_size = surf.get_size()
    L = _layout(*last_size)

    while True:
        surf = pygame.display.get_surface()
        w, h = surf.get_size()
        if (w, h) != last_size:
            L = _layout(w, h)
            last_size = (w, h)

        max_scroll = max(0, L["buttons_bottom"] + 48 - h)
        scroll = max(0, min(scroll, max_scroll))

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F11:
                    pygame.display.toggle_fullscreen()
                if event.key in (pygame.K_ESCAPE,):
                    return core_texts, adv_texts, season_mode
                if event.key == pygame.K_TAB:
                    active = (active + 1) % 8
                elif event.key == pygame.K_LEFT and active == 5:
                    idx = max(0, SEASON_RES_OPTIONS.index(mode) - 1)
                    mode = SEASON_RES_OPTIONS[idx]
                elif event.key == pygame.K_RIGHT and active == 5:
                    idx = min(len(SEASON_RES_OPTIONS) - 1, SEASON_RES_OPTIONS.index(mode) + 1)
                    mode = SEASON_RES_OPTIONS[idx]
                elif event.key == pygame.K_LEFT and active == 6:
                    idx = max(0, ENV_SIZE_OPTIONS.index(env_mode) - 1)
                    env_mode = ENV_SIZE_OPTIONS[idx]
                elif event.key == pygame.K_RIGHT and active == 6:
                    idx = min(len(ENV_SIZE_OPTIONS) - 1, ENV_SIZE_OPTIONS.index(env_mode) + 1)
                    env_mode = ENV_SIZE_OPTIONS[idx]
                elif event.key == pygame.K_LEFT and active == 7:
                    idx = max(0, SEASON_LENGTH_OPTIONS.index(season_len_mode) - 1)
                    season_len_mode = SEASON_LENGTH_OPTIONS[idx]
                elif event.key == pygame.K_RIGHT and active == 7:
                    idx = min(len(SEASON_LENGTH_OPTIONS) - 1, SEASON_LENGTH_OPTIONS.index(season_len_mode) + 1)
                    season_len_mode = SEASON_LENGTH_OPTIONS[idx]
                elif event.key == pygame.K_PAGEUP:
                    scroll = max(0, scroll - 120)
                elif event.key == pygame.K_PAGEDOWN:
                    scroll = min(max_scroll, scroll + 120)
                elif event.key == pygame.K_RETURN:
                    if all(v(t) for v, t in zip(VALIDATORS, texts)):
                        return core_texts, texts + [env_mode, season_len_mode], mode
                    err_msg = "Please fix highlighted settings fields."
                elif event.key == pygame.K_BACKSPACE and active < 5:
                    texts[active] = texts[active][:-1]
                elif active < 5 and event.key not in (pygame.K_F11,):
                    if len(texts[active]) < 14:
                        texts[active] += event.unicode
            if event.type == pygame.MOUSEBUTTONDOWN:
                pos = (event.pos[0], event.pos[1] + scroll)
                for i, (fx, _yl, yb, fw, fh) in enumerate(L["rows"]):
                    if pygame.Rect(fx, yb, fw, fh).collidepoint(pos):
                        active = i
                for i, rect in enumerate(L["res_opts"]):
                    if rect.collidepoint(pos):
                        active = 5
                        mode = SEASON_RES_OPTIONS[i]
                for i, rect in enumerate(L["env_opts"]):
                    if rect.collidepoint(pos):
                        active = 6
                        env_mode = ENV_SIZE_OPTIONS[i]
                for i, rect in enumerate(L["len_opts"]):
                    if rect.collidepoint(pos):
                        active = 7
                        season_len_mode = SEASON_LENGTH_OPTIONS[i]
                if event.button == 4:
                    scroll = max(0, scroll - 24)
                if event.button == 5:
                    scroll = min(max_scroll, scroll + 24)
                if L["save_default"].collidepoint(pos):
                    if _core_texts_valid(core_texts) and all(v(t) for v, t in zip(VALIDATORS, texts)):
                        _save_default_form_state(core_texts, texts + [env_mode, season_len_mode], mode)
                        err_msg = "Saved as startup defaults."
                    else:
                        err_msg = "Please fix invalid main or settings fields."
                if L["save_as"].collidepoint(pos):
                    if _core_texts_valid(core_texts) and all(v(t) for v, t in zip(VALIDATORS, texts)):
                        name = screen_name_dialog(surf, clock, "SAVE SETTINGS AS", "Enter a preset name")
                        if name:
                            _save_named_preset(name, core_texts, texts + [env_mode, season_len_mode], mode)
                            err_msg = f"Saved preset: {name}"
                    else:
                        err_msg = "Please fix invalid main or settings fields."
                if L["load"].collidepoint(pos):
                    name = screen_load_settings_dialog(surf, clock)
                    if name:
                        loaded = _load_named_preset(name)
                        if loaded is not None:
                            core_texts, loaded_adv, mode = loaded
                            texts = list(loaded_adv[:5])
                            env_mode = loaded_adv[5]
                            season_len_mode = loaded_adv[6]
                            err_msg = f"Loaded preset: {name}"
                    else:
                        err_msg = "No preset loaded."
                if L["save"].collidepoint(pos):
                    if all(v(t) for v, t in zip(VALIDATORS, texts)):
                        return core_texts, texts + [env_mode, season_len_mode], mode
                    err_msg = "Please fix highlighted settings fields."
                if L["cancel"].collidepoint(pos):
                    return core_texts, adv_texts, season_mode
            if event.type == pygame.MOUSEWHEEL:
                scroll = max(0, min(max_scroll, scroll - event.y * 28))

        surf.fill(C_BG)
        cx = L["cx"]
        blit_text(surf, "ADVANCED SETTINGS", "title", C_ACCENT, cx, 24, "center")
        blit_text(surf, "Simulation traits, world settings, and saved presets", "small", C_DIM, cx, 62, "center")
        blit_text(surf, "[Mouse wheel / PgUp-PgDn] scroll", "tiny", C_DIM, cx, 78, "center")

        blit_text(surf, "Trait Inputs", "head", C_ACCENT, L["rows"][0][0], 86 - scroll)
        blit_text(surf, "World Options", "head", C_ACCENT, cx, L["group_top"] - 26 - scroll, "center")

        for i, (fx, y_lbl, y_box, fw, fh) in enumerate(L["rows"]):
            is_act = (i == active)
            is_ok = VALIDATORS[i](texts[i])
            bg = C_IN_ACT if is_act else C_IN_BG
            border = C_IN_ABDR if is_act else (C_IN_BDR if is_ok else C_WARN)
            surf.blit(FONTS["small"].render(LABELS[i], True, C_TEXT), (fx, y_lbl - scroll))
            pygame.draw.rect(surf, bg, (fx, y_box - scroll, fw, fh), border_radius=6)
            pygame.draw.rect(surf, border, (fx, y_box - scroll, fw, fh), 2, border_radius=6)
            txt_s = FONTS["body"].render(texts[i], True, C_TEXT if is_ok else C_WARN)
            surf.blit(txt_s, (fx + 8, y_box - scroll + (fh - txt_s.get_height()) // 2))
            surf.blit(FONTS["tiny"].render(HINTS[i], True, C_DIM), (fx, y_box - scroll + fh + 3))

        res_y = L["res_opts"][0].y - 24
        blit_text(surf, "Season resolution", "small", C_TEXT, cx, res_y - scroll, "center")
        for i, rect in enumerate(L["res_opts"]):
            opt = SEASON_RES_OPTIONS[i]
            is_sel = (opt == mode)
            col = (70, 120, 70) if is_sel else C_IN_BG
            bdr = C_GREEN if is_sel else C_IN_BDR
            draw_r = rect.move(0, -scroll)
            pygame.draw.rect(surf, col, draw_r, border_radius=7)
            pygame.draw.rect(surf, bdr, draw_r, 2, border_radius=7)
            blit_text(surf, opt, "small", C_TEXT, draw_r.centerx, draw_r.y + 9, "center")

        env_y = L["env_opts"][0].y - 24
        env_center = L["env_opts"][1].centerx
        blit_text(surf, "Environment size", "small", C_TEXT, env_center, env_y - scroll, "center")
        for i, rect in enumerate(L["env_opts"]):
            opt = ENV_SIZE_OPTIONS[i]
            is_sel = (opt == env_mode)
            col = (70, 120, 70) if is_sel else C_IN_BG
            bdr = C_GREEN if is_sel else C_IN_BDR
            draw_r = rect.move(0, -scroll)
            pygame.draw.rect(surf, col, draw_r, border_radius=7)
            pygame.draw.rect(surf, bdr, draw_r, 2, border_radius=7)
            blit_text(surf, opt, "small", C_TEXT, draw_r.centerx, draw_r.y + 9, "center")

        len_y = L["len_opts"][0].y - 24
        len_center = L["len_opts"][1].centerx
        blit_text(surf, "Season length", "small", C_TEXT, len_center, len_y - scroll, "center")
        for i, rect in enumerate(L["len_opts"]):
            opt = SEASON_LENGTH_OPTIONS[i]
            is_sel = (opt == season_len_mode)
            col = (70, 120, 70) if is_sel else C_IN_BG
            bdr = C_GREEN if is_sel else C_IN_BDR
            draw_r = rect.move(0, -scroll)
            pygame.draw.rect(surf, col, draw_r, border_radius=7)
            pygame.draw.rect(surf, bdr, draw_r, 2, border_radius=7)
            blit_text(surf, opt, "small", C_TEXT, draw_r.centerx, draw_r.y + 9, "center")

        for key, label, base in [
            ("save_default", "Set Default", (55, 105, 90)),
            ("save_as", "Save As", (55, 85, 120)),
            ("load", "Load", (115, 95, 55)),
            ("save", "Apply", (42, 95, 42)),
            ("cancel", "Cancel", (80, 45, 45)),
        ]:
            btn = L[key]
            draw_btn = btn.move(0, -scroll)
            hov = draw_btn.collidepoint(pygame.mouse.get_pos())
            c = tuple(min(255, v + 25) for v in base) if hov else base
            pygame.draw.rect(surf, c, draw_btn, border_radius=8)
            blit_text(surf, label, "body", C_TEXT, draw_btn.centerx, draw_btn.y + 10, "center")

        if max_scroll > 0:
            bar_h = max(30, int((h - 100) * (h / (L["buttons_bottom"] + 48))))
            bar_h = min(h - 100, bar_h)
            bar_y = 90 + int((h - 100 - bar_h) * (scroll / max(max_scroll, 1)))
            track = pygame.Rect(w - 12, 90, 6, h - 100)
            handle = pygame.Rect(w - 12, bar_y, 6, bar_h)
            pygame.draw.rect(surf, (35, 35, 60), track, border_radius=4)
            pygame.draw.rect(surf, C_IN_ABDR, handle, border_radius=4)

        if err_msg:
            blit_text(surf, err_msg, "small", C_WARN, cx, h - 22, "center")

        pygame.display.flip()
        clock.tick(30)


# ─────────────────────────────────────────────────────────────────────────────
# Screen: Parameter input
# ─────────────────────────────────────────────────────────────────────────────

def screen_input(
    surf: pygame.Surface,
    clock: pygame.time.Clock,
    last_params: tuple | None = None,
) -> tuple:
    """Category-based parameter screen with slider editor sub-pages."""

    def _clamp(v: float, lo: float, hi: float) -> float:
        return max(lo, min(hi, v))

    def _snap(v: float, step: float) -> float:
        if step <= 0:
            return v
        return round(v / step) * step

    def _set_slider(state: dict, key: str, spec: dict, raw_value: float) -> None:
        lo, hi = spec["min"], spec["max"]
        step = spec["step"]
        v = _snap(_clamp(raw_value, lo, hi), step)
        if spec.get("type") == int:
            state[key] = int(round(v))
        else:
            digits = 1 if step < 1.0 else 0
            state[key] = round(float(v), digits)

    def _fmt_value(value, spec: dict) -> str:
        if "format" in spec:
            return spec["format"](value)
        if spec.get("type") == int:
            return str(int(value))
        step = spec.get("step", 1.0)
        return f"{float(value):.1f}" if step < 1.0 else f"{float(value):.0f}"

    def _build_param_tuple(state: dict) -> tuple:
        return (
            float(state["base_rate"]),
            float(state["init_speed"]),
            float(state["speed_mult_max"]),
            int(state["num_seasons"]),
            int(state["food_per_season"]),
            float(state["food_energy"]),
            float(state["initial_smell_range"]),
            float(state["smell_energy_cost"]),
            float(state["court_range_pct"]),
            float(state["initial_strength"]),
            float(state["strength_mult_max"]),
            float(state["initial_mate_selectivity"]),
            float(state["stand_down_energy_pct"]),
            float(state["breeding_season_pct"]),
            float(state["inheritance_sigma_pct"]),
            str(state["inheritance_mode"]),
            int(state["litter_size"]),
            int(state["initial_population"]),
            float(state["starting_energy"]),
            str(state["environment_size"]),
            str(state["season_length_mode"]),
            str(state["season_mode"]),
            float(state["initial_bluff_threshold"]),
            float(state["initial_detect_bluff"]),
            float(state.get("detect_bluff_mult_max", 1.5)),
        )

    def _state_from_saved(core_texts: list[str], adv_texts: list[str], season_mode: str) -> dict:
        return {
            "base_rate": float(core_texts[0]),
            "init_speed": float(core_texts[1]),
            "speed_mult_max": float(core_texts[2]),
            "num_seasons": int(core_texts[3]),
            "food_per_season": int(core_texts[4]),
            "food_energy": float(core_texts[5]),
            "initial_smell_range": float(adv_texts[0]),
            "smell_energy_cost": float(adv_texts[1]),
            "litter_size": int(adv_texts[2]),
            "initial_population": int(adv_texts[3]),
            "starting_energy": float(adv_texts[4]),
            "initial_strength": float(adv_texts[5]),
            "strength_mult_max": float(adv_texts[6]),
            "initial_mate_selectivity": float(adv_texts[7]),
            "stand_down_energy_pct": float(adv_texts[8]),
            "breeding_season_pct": float(adv_texts[9]),
            "court_range_pct": float(adv_texts[10]),
            "inheritance_sigma_pct": float(adv_texts[11]),
            "inheritance_mode": str(adv_texts[12]),
            "environment_size": adv_texts[13],
            "season_length_mode": adv_texts[14],
            "initial_bluff_threshold": float(adv_texts[15]),
            "initial_detect_bluff": float(adv_texts[16]),
            "detect_bluff_mult_max": float(adv_texts[17]) if len(adv_texts) > 17 else 1.5,
            "season_mode": season_mode,
        }

    def _saved_from_state(state: dict) -> tuple[list[str], list[str], str]:
        core = [
            str(float(state["base_rate"])),
            str(float(state["init_speed"])),
            str(float(state["speed_mult_max"])),
            str(int(state["num_seasons"])),
            str(int(state["food_per_season"])),
            str(float(state["food_energy"])),
        ]
        adv = [
            str(float(state["initial_smell_range"])),
            str(float(state["smell_energy_cost"])),
            str(int(state["litter_size"])),
            str(int(state["initial_population"])),
            str(float(state["starting_energy"])),
            str(float(state["initial_strength"])),
            str(float(state["strength_mult_max"])),
            str(float(state["initial_mate_selectivity"])),
            str(float(state["stand_down_energy_pct"])),
            str(float(state["breeding_season_pct"])),
            str(float(state["court_range_pct"])),
            str(float(state["inheritance_sigma_pct"])),
            str(state["inheritance_mode"]),
            str(state["environment_size"]),
            str(state["season_length_mode"]),
            str(float(state["initial_bluff_threshold"])),
            str(float(state["initial_detect_bluff"])),
            str(float(state.get("detect_bluff_mult_max", 1.5))),
        ]
        return core, adv, str(state["season_mode"])

    def _layout_main(w: int, h: int) -> dict:
        cx = w // 2
        top = 112
        bw = min(360, max(250, w - 80))
        bh = 48
        gap = 12
        cat_buttons = {
            "traits": pygame.Rect(cx - bw // 2, top, bw, bh),
            "costs": pygame.Rect(cx - bw // 2, top + (bh + gap) * 1, bw, bh),
            "rules": pygame.Rect(cx - bw // 2, top + (bh + gap) * 2, bw, bh),
            "world": pygame.Rect(cx - bw // 2, top + (bh + gap) * 3, bw, bh),
        }
        utility_y = cat_buttons["world"].bottom + 20
        util_w = min(170, max(120, (bw - 24) // 3))
        util_gap = 12
        util_x = cx - (util_w * 3 + util_gap * 2) // 2
        save_default = pygame.Rect(util_x, utility_y, util_w, 36)
        save_as = pygame.Rect(util_x + util_w + util_gap, utility_y, util_w, 36)
        load_btn = pygame.Rect(util_x + 2 * (util_w + util_gap), utility_y, util_w, 36)

        special_btn = pygame.Rect(cx - bw // 2, save_default.bottom + 18, bw, 40)

        start_w = min(300, max(220, bw))
        start_btn = pygame.Rect(cx - start_w // 2, special_btn.bottom + 22, start_w, 48)

        return {
            "cat_buttons": cat_buttons,
            "save_default": save_default,
            "save_as": save_as,
            "load": load_btn,
            "special": special_btn,
            "start": start_btn,
            "cx": cx,
        }

    def _draw_slider_row(surf: pygame.Surface, rect: pygame.Rect, label: str, value_text: str, active: bool) -> tuple[pygame.Rect, pygame.Rect]:
        line_y = rect.y + rect.h - 14
        left = rect.x + 16
        right = rect.right - 16
        bg = C_IN_ACT if active else C_IN_BG
        border = C_IN_ABDR if active else C_IN_BDR
        pygame.draw.rect(surf, bg, rect, border_radius=8)
        pygame.draw.rect(surf, border, rect, 2, border_radius=8)
        blit_text(surf, label, "small", C_TEXT, rect.x + 12, rect.y + 8)
        blit_text(surf, value_text, "small", C_ACCENT, rect.right - 12, rect.y + 8, "right")
        track = pygame.Rect(left, line_y, right - left, 4)
        pygame.draw.rect(surf, (55, 55, 92), track, border_radius=3)
        return track, pygame.Rect(left, line_y - 8, right - left, 20)

    def _slider_screen(
        surf: pygame.Surface,
        clock: pygame.time.Clock,
        title: str,
        state: dict,
        slider_specs: list[tuple[str, dict]],
        option_groups: list[tuple[str, tuple[str, ...], str]] | None = None,
    ) -> None:
        active = 0
        drag_key = None
        scroll_y = 0
        option_groups = option_groups or []
        while True:
            surf = pygame.display.get_surface()
            w, h = surf.get_size()
            cx = w // 2
            pad = max(18, int(w * 0.04))
            top = 118
            row_h = 74
            row_w = max(320, w - pad * 2)
            slider_rows = [
                pygame.Rect(cx - row_w // 2, top + i * row_h, row_w, 62)
                for i in range(len(slider_specs))
            ]
            options_top = (slider_rows[-1].bottom + 18) if slider_rows else top
            option_rects: list[tuple[str, int, pygame.Rect]] = []
            for g_i, (state_key, opts, label) in enumerate(option_groups):
                oy = options_top + g_i * 84
                ow = min(132, max(90, (row_w - 20) // max(1, len(opts))))
                total = ow * len(opts) + 10 * (len(opts) - 1)
                ox = cx - total // 2
                for i, _opt in enumerate(opts):
                    option_rects.append((state_key, i, pygame.Rect(ox + i * (ow + 10), oy + 26, ow, 34)))

            # Scrollable content region between header and fixed bottom buttons.
            view_top = 98
            view_bottom = h - 82
            view_h = max(80, view_bottom - view_top)
            content_bottom = options_top + len(option_groups) * 84 + 10
            if slider_rows:
                content_bottom = max(content_bottom, slider_rows[-1].bottom + 10)
            max_scroll = max(0, content_bottom - view_bottom)
            scroll_y = max(0, min(scroll_y, max_scroll))

            save_btn = pygame.Rect(cx - 166, h - 66, 150, 40)
            cancel_btn = pygame.Rect(cx + 16, h - 66, 150, 40)

            def _to_content_pos(pos: tuple[int, int]) -> tuple[int, int]:
                return (pos[0], pos[1] + scroll_y)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit(); sys.exit()
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_F11:
                        pygame.display.toggle_fullscreen()
                    elif event.key == pygame.K_ESCAPE:
                        return
                    elif event.key == pygame.K_UP:
                        active = max(0, active - 1)
                    elif event.key == pygame.K_DOWN:
                        active = min(len(slider_specs) - 1, active + 1)
                    elif event.key == pygame.K_PAGEUP:
                        scroll_y = max(0, scroll_y - max(40, view_h // 2))
                    elif event.key == pygame.K_PAGEDOWN:
                        scroll_y = min(max_scroll, scroll_y + max(40, view_h // 2))
                    elif event.key == pygame.K_HOME:
                        scroll_y = 0
                    elif event.key == pygame.K_END:
                        scroll_y = max_scroll
                    elif event.key == pygame.K_LEFT and slider_specs:
                        k, spec = slider_specs[active]
                        _set_slider(state, k, spec, float(state[k]) - spec["step"])
                    elif event.key == pygame.K_RIGHT and slider_specs:
                        k, spec = slider_specs[active]
                        _set_slider(state, k, spec, float(state[k]) + spec["step"])
                    elif event.key == pygame.K_RETURN:
                        return
                if event.type == pygame.MOUSEBUTTONDOWN:
                    if event.button == 1:
                        content_pos = _to_content_pos(event.pos)
                        for i, row in enumerate(slider_rows):
                            if row.collidepoint(content_pos):
                                active = i
                        if save_btn.collidepoint(event.pos) or cancel_btn.collidepoint(event.pos):
                            return

                        for i, row in enumerate(slider_rows):
                            k, spec = slider_specs[i]
                            track = pygame.Rect(row.x + 16, row.y + row.h - 14, row.w - 32, 4)
                            hit = pygame.Rect(track.x, track.y - 10, track.w, 24)
                            if hit.collidepoint(content_pos):
                                ratio = (content_pos[0] - track.x) / max(1, track.w)
                                v = spec["min"] + _clamp(ratio, 0.0, 1.0) * (spec["max"] - spec["min"])
                                _set_slider(state, k, spec, v)
                                drag_key = k

                        for state_key, idx, rect in option_rects:
                            if rect.collidepoint(content_pos):
                                state[state_key] = option_groups[[g[0] for g in option_groups].index(state_key)][1][idx]
                    if event.button == 4:
                        scroll_y = max(0, scroll_y - 28)
                    if event.button == 5:
                        scroll_y = min(max_scroll, scroll_y + 28)
                if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                    drag_key = None
                if event.type == pygame.MOUSEMOTION and drag_key is not None:
                    content_pos = _to_content_pos(event.pos)
                    for k, spec in slider_specs:
                        if k == drag_key:
                            row = slider_rows[[kk for kk, _ in slider_specs].index(k)]
                            track = pygame.Rect(row.x + 16, row.y + row.h - 14, row.w - 32, 4)
                            ratio = (content_pos[0] - track.x) / max(1, track.w)
                            v = spec["min"] + _clamp(ratio, 0.0, 1.0) * (spec["max"] - spec["min"])
                            _set_slider(state, k, spec, v)
                            break
                if event.type == pygame.MOUSEWHEEL:
                    scroll_y = max(0, min(max_scroll, scroll_y - event.y * 28))

            # Keep selected row in view while navigating with keyboard.
            if slider_rows:
                active_row = slider_rows[active]
                if active_row.top - scroll_y < view_top:
                    scroll_y = max(0, active_row.top - view_top)
                elif active_row.bottom - scroll_y > view_bottom:
                    scroll_y = min(max_scroll, active_row.bottom - view_bottom)

            surf.fill(C_BG)
            blit_text(surf, title, "title", C_ACCENT, cx, 24, "center")
            blit_text(surf, "Use mouse drag or left/right arrows to tune values", "small", C_DIM, cx, 62, "center")

            content_clip = pygame.Rect(0, view_top, w, view_h)
            prev_clip = surf.get_clip()
            surf.set_clip(content_clip)

            for i, row in enumerate(slider_rows):
                key, spec = slider_specs[i]
                draw_row = row.move(0, -scroll_y)
                track, _hit = _draw_slider_row(surf, draw_row, spec["label"], _fmt_value(state[key], spec), i == active)
                ratio = (float(state[key]) - spec["min"]) / max(1e-9, (spec["max"] - spec["min"]))
                knob_x = track.x + int(_clamp(ratio, 0.0, 1.0) * track.w)
                pygame.draw.circle(surf, C_ACCENT, (knob_x, track.y + track.h // 2), 7)

            for g_i, (state_key, opts, label) in enumerate(option_groups):
                oy = options_top + g_i * 84
                blit_text(surf, label, "small", C_TEXT, cx, oy - scroll_y, "center")
                ow = min(132, max(90, (row_w - 20) // max(1, len(opts))))
                total = ow * len(opts) + 10 * (len(opts) - 1)
                ox = cx - total // 2
                for i, opt in enumerate(opts):
                    rect = pygame.Rect(ox + i * (ow + 10), oy + 26 - scroll_y, ow, 34)
                    sel = state[state_key] == opt
                    pygame.draw.rect(surf, (70, 120, 70) if sel else C_IN_BG, rect, border_radius=7)
                    pygame.draw.rect(surf, C_GREEN if sel else C_IN_BDR, rect, 2, border_radius=7)
                    blit_text(surf, opt, "small", C_TEXT, rect.centerx, rect.y + 9, "center")

            surf.set_clip(prev_clip)

            # Scrollbar for long pages.
            if max_scroll > 0:
                track = pygame.Rect(w - 12, view_top, 6, view_h)
                handle_h = max(24, int(view_h * (view_h / max(content_bottom - view_top, 1))))
                handle_h = min(view_h, handle_h)
                handle_y = view_top + int((view_h - handle_h) * (scroll_y / max(1, max_scroll)))
                handle = pygame.Rect(w - 12, handle_y, 6, handle_h)
                pygame.draw.rect(surf, (35, 35, 60), track, border_radius=4)
                pygame.draw.rect(surf, C_IN_ABDR, handle, border_radius=4)

            for btn, label, base in [(save_btn, "Apply", (42, 95, 42)), (cancel_btn, "Back", (80, 45, 45))]:
                hov = btn.collidepoint(pygame.mouse.get_pos())
                col = tuple(min(255, v + 25) for v in base) if hov else base
                pygame.draw.rect(surf, col, btn, border_radius=8)
                blit_text(surf, label, "body", C_TEXT, btn.centerx, btn.y + 10, "center")

            blit_text(surf, "Wheel/PgUp/PgDn to scroll", "tiny", C_DIM, cx, h - 86, "center")

            pygame.display.flip()
            clock.tick(30)

    def _special_options_screen(surf: pygame.Surface, clock: pygame.time.Clock, state: dict) -> None:
        while True:
            surf = pygame.display.get_surface()
            w, h = surf.get_size()
            cx = w // 2
            opt_w = min(130, max(90, (w - 80) // 4))
            gap = 10
            total = opt_w * 4 + gap * 3
            start_x = cx - total // 2
            option_rects = [
                pygame.Rect(start_x + i * (opt_w + gap), 170, opt_w, 36)
                for i in range(4)
            ]
            back_btn = pygame.Rect(cx - 90, h - 66, 180, 40)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit(); sys.exit()
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_F11:
                        pygame.display.toggle_fullscreen()
                    elif event.key == pygame.K_ESCAPE or event.key == pygame.K_RETURN:
                        return
                    elif event.key == pygame.K_LEFT:
                        idx = max(0, SEASON_RES_OPTIONS.index(state["season_mode"]) - 1)
                        state["season_mode"] = SEASON_RES_OPTIONS[idx]
                    elif event.key == pygame.K_RIGHT:
                        idx = min(len(SEASON_RES_OPTIONS) - 1, SEASON_RES_OPTIONS.index(state["season_mode"]) + 1)
                        state["season_mode"] = SEASON_RES_OPTIONS[idx]
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if back_btn.collidepoint(event.pos):
                        return
                    for i, rect in enumerate(option_rects):
                        if rect.collidepoint(event.pos):
                            state["season_mode"] = SEASON_RES_OPTIONS[i]

            surf.fill(C_BG)
            blit_text(surf, "SPECIAL OPTIONS", "title", C_ACCENT, cx, 30, "center")
            blit_text(surf, "Season resolution for visible rendering", "small", C_DIM, cx, 74, "center")
            blit_text(surf, "Hidden seasons still fast-forward in the background", "tiny", C_DIM, cx, 94, "center")

            blit_text(surf, "Season resolution", "head", C_TEXT, cx, 130, "center")
            for i, rect in enumerate(option_rects):
                opt = SEASON_RES_OPTIONS[i]
                sel = state["season_mode"] == opt
                pygame.draw.rect(surf, (70, 120, 70) if sel else C_IN_BG, rect, border_radius=7)
                pygame.draw.rect(surf, C_GREEN if sel else C_IN_BDR, rect, 2, border_radius=7)
                blit_text(surf, opt, "small", C_TEXT, rect.centerx, rect.y + 10, "center")

            hov = back_btn.collidepoint(pygame.mouse.get_pos())
            col = (105, 70, 70) if hov else (80, 45, 45)
            pygame.draw.rect(surf, col, back_btn, border_radius=8)
            blit_text(surf, "Back", "body", C_TEXT, back_btn.centerx, back_btn.y + 10, "center")

            pygame.display.flip()
            clock.tick(30)

    if last_params:
        if len(last_params) >= 23:
            base = {
                "base_rate": float(last_params[0]),
                "init_speed": float(last_params[1]),
                "speed_mult_max": float(last_params[2]),
                "num_seasons": int(last_params[3]),
                "food_per_season": int(last_params[4]),
                "food_energy": float(last_params[5]),
                "initial_smell_range": float(last_params[6]),
                "smell_energy_cost": float(last_params[7]),
                "court_range_pct": float(last_params[8]),
                "initial_strength": float(last_params[9]),
                "strength_mult_max": float(last_params[10]),
                "initial_mate_selectivity": float(last_params[11]),
                "stand_down_energy_pct": float(last_params[12]),
                "breeding_season_pct": float(last_params[13]),
                "inheritance_sigma_pct": float(last_params[14]),
                "inheritance_mode": str(last_params[15]),
                "litter_size": int(last_params[16]),
                "initial_population": int(last_params[17]),
                "starting_energy": float(last_params[18]),
                "environment_size": str(last_params[19]),
                "season_length_mode": str(last_params[20]),
                "season_mode": str(last_params[21]),
                "initial_bluff_threshold": float(last_params[22]) if len(last_params) >= 24 else float(ADV_DEFAULTS[15]),
                "initial_detect_bluff": float(last_params[23]) if len(last_params) >= 24 else float(ADV_DEFAULTS[16]),
                "detect_bluff_mult_max": float(last_params[24]) if len(last_params) >= 25 else float(ADV_DEFAULTS[17]),
            }
        else:
            core_texts, adv_texts, season_mode = _load_default_form_state()
            base = _state_from_saved(core_texts, adv_texts, season_mode)
            if len(last_params) >= 15:
                base.update({
                    "base_rate": float(last_params[0]),
                    "init_speed": float(last_params[1]),
                    "speed_mult_max": float(last_params[2]),
                    "num_seasons": int(last_params[3]),
                    "food_per_season": int(last_params[4]),
                    "food_energy": float(last_params[5]),
                    "initial_smell_range": float(last_params[6]),
                    "smell_energy_cost": float(last_params[7]),
                    "court_range_pct": float(ADV_DEFAULTS[10]),
                    "initial_mate_selectivity": float(ADV_DEFAULTS[7]),
                    "stand_down_energy_pct": float(ADV_DEFAULTS[8]),
                    "breeding_season_pct": float(ADV_DEFAULTS[9]),
                    "inheritance_sigma_pct": float(ADV_DEFAULTS[11]),
                    "inheritance_mode": str(ADV_DEFAULTS[12]),
                    "litter_size": int(last_params[9]),
                    "initial_population": int(last_params[10]),
                    "starting_energy": float(last_params[11]),
                    "environment_size": str(last_params[12]),
                    "season_length_mode": str(last_params[13]),
                    "season_mode": str(last_params[14]),
                    "initial_bluff_threshold": float(ADV_DEFAULTS[15]),
                    "initial_detect_bluff": float(ADV_DEFAULTS[16]),
                    "detect_bluff_mult_max": float(ADV_DEFAULTS[17]),
                })
    else:
        core_texts, adv_texts, season_mode = _load_default_form_state()
        base = _state_from_saved(core_texts, adv_texts, season_mode)

    if base["season_mode"] not in SEASON_RES_OPTIONS:
        base["season_mode"] = MODE_DEFAULT

    trait_sliders = [
        ("init_speed", {"label": "Initial avg speed", "min": 1.0, "max": 5.0, "step": 0.1, "type": float}),
        ("initial_strength", {"label": "Initial avg strength", "min": 1.0, "max": 10.0, "step": 0.1, "type": float}),
        ("initial_mate_selectivity", {"label": "Initial avg mate selectivity", "min": 0.0, "max": 150.0, "step": 1.0, "type": float, "format": lambda v: f"{v:.0f}%"}),
        ("initial_bluff_threshold", {"label": "Initial avg bluff threshold (% energy) (male)", "min": 0.0, "max": 100.0, "step": 1.0, "type": float, "format": lambda v: f"{v:.0f}%"}),
        ("initial_detect_bluff", {"label": "Initial avg detect bluff (female)", "min": 0.0, "max": 80.0, "step": 1.0, "type": float, "format": lambda v: f"{v:.0f}%"}),
    ]
    cost_sliders = [
        ("smell_energy_cost", {"label": "Smell cost per range unit", "min": 0.0, "max": 250.0, "step": 1.0, "type": float}),
        ("speed_mult_max", {"label": "Max-speed metabolism multiplier", "min": 1.0, "max": 8.0, "step": 0.1, "type": float}),
        ("strength_mult_max", {"label": "Strength metabolism multiplier @ 10", "min": 1.0, "max": 5.0, "step": 0.1, "type": float}),
        ("detect_bluff_mult_max", {"label": "Detect bluff cost @ 80%", "min": 1.0, "max": 5.0, "step": 0.1, "type": float}),
    ]
    rules_sliders = [
        ("base_rate", {"label": "Energy spend per step", "min": 0.1, "max": 20.0, "step": 0.1, "type": float}),
        ("starting_energy", {"label": "Starting energy", "min": 100.0, "max": 5000.0, "step": 10.0, "type": float}),
        ("initial_smell_range", {"label": "Smell range (static)", "min": 2.0, "max": 15.0, "step": 0.1, "type": float}),
        ("court_range_pct", {"label": "Court range (% of map edge)", "min": 10.0, "max": 100.0, "step": 1.0, "type": float, "format": lambda v: f"{v:.0f}%"}),
        ("stand_down_energy_pct", {"label": "Stand-down energy surrender", "min": 0.0, "max": 100.0, "step": 1.0, "type": float, "format": lambda v: f"{v:.0f}%"}),
        ("breeding_season_pct", {"label": "Breeding season duration", "min": 0.0, "max": 100.0, "step": 1.0, "type": float, "format": lambda v: f"Last {v:.0f}%"}),
        ("inheritance_sigma_pct", {"label": "Gaussian sigma (% trait range)", "min": 1.0, "max": 30.0, "step": 1.0, "type": float, "format": lambda v: f"{v:.0f}%"}),
        ("litter_size", {"label": "Litter size", "min": 1, "max": 12, "step": 1, "type": int}),
        ("initial_population", {"label": "Initial population", "min": 2, "max": 250, "step": 1, "type": int}),
    ]
    world_sliders = [
        ("num_seasons", {"label": "Number of seasons", "min": 10, "max": 2000, "step": 10, "type": int}),
        ("food_per_season", {"label": "Number of food", "min": 1, "max": 600, "step": 1, "type": int}),
        ("food_energy", {"label": "Food energy", "min": 10.0, "max": 1500.0, "step": 10.0, "type": float}),
    ]

    err_msg = ""
    while True:
        surf = pygame.display.get_surface()
        w, h = surf.get_size()
        L = _layout_main(w, h)
        cx = L["cx"]

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_q, pygame.K_ESCAPE):
                    pygame.quit(); sys.exit()
                if event.key == pygame.K_F11:
                    pygame.display.toggle_fullscreen()
                if event.key == pygame.K_RETURN:
                    return _build_param_tuple(base)
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                # Check explainer button first
                w, h = pygame.display.get_surface().get_size()
                btn_text = "Simulation Explainer"
                btn_w = FONTS["small"].size(btn_text)[0] + 16
                btn_h = 32
                explainer_btn_rect = pygame.Rect(w - btn_w - 12, 12, btn_w, btn_h)
                if explainer_btn_rect.collidepoint(event.pos):
                    show_simulation_explainer(pygame.display.get_surface(), clock)
                # Handle category buttons
                elif L["cat_buttons"]["traits"].collidepoint(event.pos):
                    _slider_screen(surf, clock, "INITIAL POPULATION TRAITS", base, trait_sliders)
                elif L["cat_buttons"]["costs"].collidepoint(event.pos):
                    _slider_screen(surf, clock, "TRAIT COSTS", base, cost_sliders)
                elif L["cat_buttons"]["rules"].collidepoint(event.pos):
                    _slider_screen(
                        surf,
                        clock,
                        "NARGLE RULES",
                        base,
                        rules_sliders,
                        [("inheritance_mode", INHERITANCE_OPTIONS, "Offspring Inheritance Model")],
                    )
                elif L["cat_buttons"]["world"].collidepoint(event.pos):
                    _slider_screen(
                        surf,
                        clock,
                        "WORLD OPTIONS",
                        base,
                        world_sliders,
                        [
                            ("environment_size", ENV_SIZE_OPTIONS, "Environment Size"),
                            ("season_length_mode", SEASON_LENGTH_OPTIONS, "Season Length"),
                        ],
                    )
                elif L["save_default"].collidepoint(event.pos):
                    core, adv, mode = _saved_from_state(base)
                    _save_default_form_state(core, adv, mode)
                    err_msg = "Saved as startup defaults."
                elif L["save_as"].collidepoint(event.pos):
                    name = screen_name_dialog(surf, clock, "SAVE SETTINGS AS", "Enter a preset name")
                    if name:
                        core, adv, mode = _saved_from_state(base)
                        _save_named_preset(name, core, adv, mode)
                        err_msg = f"Saved preset: {name}"
                elif L["load"].collidepoint(event.pos):
                    name = screen_load_settings_dialog(surf, clock)
                    if name:
                        loaded = _load_named_preset(name)
                        if loaded is not None:
                            core, adv, mode = loaded
                            base = _state_from_saved(core, adv, mode)
                            err_msg = f"Loaded preset: {name}"
                elif L["special"].collidepoint(event.pos):
                    _special_options_screen(surf, clock, base)
                elif L["start"].collidepoint(event.pos):
                    return _build_param_tuple(base)

        surf.fill(C_BG)
        blit_text(surf, "PYVELUTION", "title", C_ACCENT, cx, 18, "center")
        blit_text(surf, "Nargle Evolution Simulator", "head", C_DIM, cx, 54, "center")
        blit_text(surf, "Configure categories, then start simulation", "small", C_DIM, cx, 78, "center")

        btn_styles = {
            "traits": ((48, 74, 112), "Initial Population Traits"),
            "costs": ((88, 70, 42), "Trait Costs"),
            "rules": ((60, 95, 72), "Nargle Rules"),
            "world": ((76, 60, 108), "World Options"),
        }
        for key, rect in L["cat_buttons"].items():
            base_col, label = btn_styles[key]
            hov = rect.collidepoint(pygame.mouse.get_pos())
            col = tuple(min(255, c + 20) for c in base_col) if hov else base_col
            pygame.draw.rect(surf, col, rect, border_radius=10)
            blit_text(surf, label, "head", C_TEXT, rect.centerx, rect.y + 13, "center")

        for key, label, base_col in [
            ("save_default", "Set Default", (55, 105, 90)),
            ("save_as", "Save As", (55, 85, 120)),
            ("load", "Load", (115, 95, 55)),
        ]:
            btn = L[key]
            hov = btn.collidepoint(pygame.mouse.get_pos())
            col = tuple(min(255, c + 25) for c in base_col) if hov else base_col
            pygame.draw.rect(surf, col, btn, border_radius=8)
            blit_text(surf, label, "small", C_TEXT, btn.centerx, btn.y + 10, "center")

        special_btn = L["special"]
        hov = special_btn.collidepoint(pygame.mouse.get_pos())
        pygame.draw.rect(surf, (58, 58, 112) if hov else (40, 40, 86), special_btn, border_radius=8)
        blit_text(surf, f"Special Options  ({base['season_mode']})", "small", C_TEXT, special_btn.centerx, special_btn.y + 11, "center")

        start_btn = L["start"]
        hov = start_btn.collidepoint(pygame.mouse.get_pos())
        pygame.draw.rect(surf, (65, 130, 65) if hov else (42, 95, 42), start_btn, border_radius=10)
        blit_text(surf, "Start Simulation", "head", (200, 255, 200), start_btn.centerx, start_btn.y + 13, "center")

        # Simulation Explainer button (top-right)
        w, h = pygame.display.get_surface().get_size()
        btn_text = "Simulation Explainer"
        btn_w = FONTS["small"].size(btn_text)[0] + 16
        btn_h = 32
        explainer_btn_rect = pygame.Rect(w - btn_w - 12, 12, btn_w, btn_h)
        btn_hov = explainer_btn_rect.collidepoint(pygame.mouse.get_pos())
        btn_fill = tuple(min(255, c + 30) for c in (60, 90, 140)) if btn_hov else (60, 90, 140)
        pygame.draw.rect(surf, btn_fill, explainer_btn_rect, border_radius=8)
        pygame.draw.rect(surf, C_ACCENT, explainer_btn_rect, 2 if btn_hov else 1, border_radius=8)
        blit_text(surf, btn_text, "small", C_TEXT, explainer_btn_rect.centerx, explainer_btn_rect.centery, "center")

        summary_lines = [
            f"Traits: speed {base['init_speed']:.1f}, strength {base['initial_strength']:.1f}, selectivity {base['initial_mate_selectivity']:.0f}%, bluff {base['initial_bluff_threshold']:.0f}%, detect {base['initial_detect_bluff']:.0f}%",
            f"Costs/Rules: speed mult {base['speed_mult_max']:.1f}, strength mult {base['strength_mult_max']:.1f}, energy/step {base['base_rate']:.1f}, court {base['court_range_pct']:.0f}%, stand-down {base['stand_down_energy_pct']:.0f}%, breeding last {base['breeding_season_pct']:.0f}%",
            f"Static smell range: {base['initial_smell_range']:.1f}",
            f"Inheritance: {base['inheritance_mode']} (sigma {base['inheritance_sigma_pct']:.0f}%)",
            f"Run: start energy {base['starting_energy']:.0f}, litter {base['litter_size']}, pop {base['initial_population']}, food {base['food_per_season']}, food energy {base['food_energy']:.0f}, env {base['environment_size']}, season {base['season_length_mode']}, runs {base['num_seasons']}",
        ]
        summary_top = start_btn.bottom + 12
        summary_box = pygame.Rect(cx - 315, summary_top, 630, 84)
        pygame.draw.rect(surf, (18, 18, 38), summary_box, border_radius=8)
        pygame.draw.rect(surf, C_IN_BDR, summary_box, 1, border_radius=8)
        blit_text(surf, "Current Settings", "tiny", C_ACCENT, summary_box.x + 10, summary_box.y + 5)
        for i, line in enumerate(summary_lines):
            blit_text(surf, line, "tiny", C_DIM, cx, summary_box.y + 18 + i * 12, "center")

        if err_msg:
            blit_text(surf, err_msg, "small", C_WARN, cx, min(h - 20, summary_box.bottom + 8), "center")

        pygame.display.flip()
        clock.tick(30)


def _extract_params(fields) -> tuple:
    return (
        float(fields[0].text),
        float(fields[1].text),
        float(fields[2].text),
        int(fields[3].text),
        int(fields[4].text),
        float(fields[5].text),
        float(fields[6].text),
        float(fields[7].text),
        float(fields[8].text),
        int(fields[9].text),
        25,
        "Small",
        "Short",
        "ALL",
    )


def _pct_change(final_value: float, start_value: float) -> float:
    if start_value == 0:
        return 0.0
    return (final_value - start_value) / start_value * 100.0


# ─────────────────────────────────────────────────────────────────────────────
# Screen: End-of-simulation summary
# ─────────────────────────────────────────────────────────────────────────────

def screen_summary(
    surf: pygame.Surface,
    clock: pygame.time.Clock,
    sim: Simulation,
) -> str:
    """Season-history table + mini population graph. Returns 'restart' or exits."""
    history = sim.season_history
    scroll_idx = max(0, len(history) - 1)

    while True:
        surf = pygame.display.get_surface()
        w, h = surf.get_size()
        cx   = w // 2
        rbtn = pygame.Rect(cx - 215, h - 72, 195, 44)
        qbtn = pygame.Rect(cx + 20,  h - 72, 195, 44)

        row_y0 = 96
        row_h = 17
        row_limit = h - 130
        rows_fit = max(1, ((row_limit - row_y0) // row_h) + 1)
        max_scroll = max(0, len(history) - rows_fit)
        scroll_idx = max(0, min(scroll_idx, max_scroll))

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_q, pygame.K_ESCAPE):
                    pygame.quit(); sys.exit()
                if event.key == pygame.K_r:
                    return "restart"
                if event.key == pygame.K_F11:
                    pygame.display.toggle_fullscreen()
                if event.key == pygame.K_UP:
                    scroll_idx = max(0, scroll_idx - 1)
                if event.key == pygame.K_DOWN:
                    scroll_idx = min(max_scroll, scroll_idx + 1)
                if event.key == pygame.K_PAGEUP:
                    scroll_idx = max(0, scroll_idx - rows_fit)
                if event.key == pygame.K_PAGEDOWN:
                    scroll_idx = min(max_scroll, scroll_idx + rows_fit)
                if event.key == pygame.K_HOME:
                    scroll_idx = 0
                if event.key == pygame.K_END:
                    scroll_idx = max_scroll
            if event.type == pygame.MOUSEBUTTONDOWN:
                if rbtn.collidepoint(event.pos):
                    return "restart"
                if qbtn.collidepoint(event.pos):
                    pygame.quit(); sys.exit()
                if event.button == 4:
                    scroll_idx = max(0, scroll_idx - 1)
                if event.button == 5:
                    scroll_idx = min(max_scroll, scroll_idx + 1)
            if event.type == pygame.MOUSEWHEEL:
                scroll_idx = max(0, min(max_scroll, scroll_idx - event.y))

        surf.fill(C_BG)

        blit_text(surf, "SIMULATION COMPLETE", "title", C_ACCENT, cx, 18, "center")

        # Table header
        col_x  = [24, 84, 142, 200, 262, 328, 424, 524, 618]
        y = 72
        cols = ["Season", "Pop.", "Males", "Females", "Mated", "Avg Speed", "Food", "Avg Str", "Avg Sel"]
        for i, hdr in enumerate(cols):
            blit_text(surf, hdr, "small", C_ACCENT, col_x[i], y)
        y += 19
        pygame.draw.line(surf, C_DIM, (28, y), (w - 28, y))
        y += 5

        # Table rows (scrollable)
        y = row_y0
        shown = history[scroll_idx:scroll_idx + rows_fit]
        for s in shown:
            row    = [
                str(s["season"]),
                str(s["population"]),
                str(s["males"]),
                str(s["females"]),
                str(s["mated_females"]),
                f"{s['avg_speed']:.2f}",
                str(s.get("food_consumed", "-")),
            ]
            row += [
                f"{s.get('avg_strength', 0.0):.1f}",
                f"{s.get('avg_mate_selectivity', 0.0):.0f}%",
            ]
            colors = [C_TEXT, C_TEXT, C_MALE, C_FEMALE, C_GOLD, C_SPEED, C_FOOD, C_STRENGTH, C_SELECT]
            for i, (v, c) in enumerate(zip(row, colors)):
                blit_text(surf, v, "small", c, col_x[i], y)
            y += row_h

        if history:
            first_row = scroll_idx + 1
            last_row = min(len(history), scroll_idx + len(shown))
            blit_text(
                surf,
                f"Rows {first_row}-{last_row} of {len(history)}   [Mouse wheel / Up-Down / PgUp-PgDn]",
                "tiny",
                C_DIM,
                28,
                max(74, row_y0 - 14),
            )
            if scroll_idx > 0:
                blit_text(surf, "^ more", "tiny", C_DIM, w - 80, row_y0 - 10)
            if scroll_idx < max_scroll:
                blit_text(surf, "v more", "tiny", C_DIM, w - 80, min(h - 140, y + 2))

        # Population history mini-graph
        if history:
            pops  = [s["population"] for s in history]
            mp    = max(pops) or 1
            gx, gy, gw, gh = 28, y + 6, w - 56, 55
            if gy + gh < h - 86:
                pygame.draw.rect(surf, (15, 15, 35), (gx, gy, gw, gh), border_radius=4)
                pygame.draw.rect(surf, C_DIM,        (gx, gy, gw, gh), 1, border_radius=4)
                blit_text(surf, "Population history", "tiny", C_DIM, gx + 4, gy + 2)
                if len(pops) > 1:
                    pts = [
                        (gx + int(i / (len(pops) - 1) * gw),
                         gy + gh - 4 - int(p / mp * (gh - 10)))
                        for i, p in enumerate(pops)
                    ]
                    pygame.draw.lines(surf, C_POP_LINE, False, pts, 2)
                elif pops:
                    pygame.draw.circle(surf, C_POP_LINE,
                                       (gx + 4, gy + gh - 4 - int(pops[0] / mp * (gh - 10))), 3)

        # Trait change summary relative to generation-1 averages entered by user.
        if history:
            last = history[-1]
            bx, by, bw, bh = 28, h - 126, min(380, w - 320), 42
            box = pygame.Rect(bx, by, bw, bh)
            pygame.draw.rect(surf, (15, 15, 35), box, border_radius=6)
            pygame.draw.rect(surf, C_IN_BDR, box, 1, border_radius=6)
            blit_text(surf, "Trait Change vs Start", "tiny", C_DIM, bx + 8, by + 4)

            items = [
                ("Speed", _pct_change(last.get("avg_speed", 0.0), sim.initial_speed), C_SPEED),
            ]
            items += [
                ("Str", _pct_change(last.get("avg_strength", 0.0), sim.initial_strength), C_STRENGTH),
                ("Sel", _pct_change(last.get("avg_mate_selectivity", 0.0), sim.initial_mate_selectivity), C_SELECT),
            ]
            tx = bx + 8
            ty = by + 21
            for label, pct, color in items:
                sign = "+" if pct >= 0 else ""
                blit_text(surf, f"{label} {sign}{pct:.1f}%", "small", color, tx, ty)
                tx += max(110, FONTS["small"].size(f"{label} {sign}{pct:.1f}%")[0] + 18)

        # Buttons
        for btn, label, bc in [
            (rbtn, "[R]  New Simulation", (42, 95, 42)),
            (qbtn, "[Q]  Quit",           (95, 42, 42)),
        ]:
            hov = btn.collidepoint(pygame.mouse.get_pos())
            c   = tuple(min(255, v + 25) for v in bc) if hov else bc
            pygame.draw.rect(surf, c, btn, border_radius=9)
            blit_text(surf, label, "body", C_TEXT, btn.centerx, btn.y + 12, "center")

        pygame.display.flip()
        clock.tick(30)


# ─────────────────────────────────────────────────────────────────────────────
# Live simulation rendering
# ─────────────────────────────────────────────────────────────────────────────

def _draw_grid(
    surf: pygame.Surface,
    sim: Simulation,
    L: dict,
    alpha: float = 1.0,
    effects: list[dict] | None = None,
) -> None:
    """Render the grid. alpha is the interpolation fraction between the previous
    simulation step (0.0) and the current one (1.0), used for smooth animation."""
    grid_ox, grid_oy, grid_px, cell = L["grid_ox"], L["grid_oy"], L["grid_px"], L["cell"]
    rect = pygame.Rect(grid_ox, grid_oy, grid_px, grid_px)
    pygame.draw.rect(surf, C_GRID_BG, rect)

    # Grid lines every 10 cells
    for i in range(0, sim.GRID_SIZE + 1, 10):
        gx = grid_ox + i * cell
        gy = grid_oy + i * cell
        pygame.draw.line(surf, C_GRIDLINE, (gx, grid_oy), (gx, grid_oy + grid_px))
        pygame.draw.line(surf, C_GRIDLINE, (grid_ox, gy), (grid_ox + grid_px, gy))

    pygame.draw.rect(surf, C_IN_BDR, rect, 2)

    dot_r   = max(2, cell // 4)
    ring_r  = max(3, cell // 3)

    # Food dots
    for f in sim.food:
        if not f.consumed:
            px = grid_ox + int(f.x * cell) + cell // 2
            py = grid_oy + int(f.y * cell) + cell // 2
            pygame.draw.circle(surf, C_FOOD, (px, py), dot_r)

    # Nargle dots – position interpolated between prev and current for smooth motion
    for n in sim.nargles:
        rx  = n.prev_x + alpha * (n.x - n.prev_x)
        ry  = n.prev_y + alpha * (n.y - n.prev_y)
        px  = grid_ox + int(rx * cell) + cell // 2
        py  = grid_oy + int(ry * cell) + cell // 2
        col = C_MALE if n.sex == "M" else C_FEMALE
        pygame.draw.circle(surf, col, (px, py), dot_r + 1)
        if n.sex == "F" and n.mated:
            pygame.draw.circle(surf, C_GOLD, (px, py), ring_r, 1)

    if effects:
        effect_layer = pygame.Surface((grid_px, grid_px), pygame.SRCALPHA)
        for effect in effects:
            px = int(effect["x"] * cell) + cell // 2
            py = int(effect["y"] * cell) + cell // 2
            t = max(0.0, min(1.0, 1.0 - (effect["age"] / max(effect["duration"], 1))))
            fade = max(0, min(255, int(255 * t)))
            if effect["kind"] == "mate":
                radius = max(3, int(cell * (0.35 + 0.18 * (1.0 - t))))
                offset = max(2, radius // 2)
                color = (255, 120, 170, fade)
                pygame.draw.circle(effect_layer, color, (px - offset, py - offset // 2), radius)
                pygame.draw.circle(effect_layer, color, (px + offset, py - offset // 2), radius)
                pygame.draw.polygon(effect_layer, color, [(px - radius - 1, py), (px + radius + 1, py), (px, py + radius * 2)])
            else:
                spark_len = max(5, int(cell * 0.9 * t + 3))
                spark_color = (255, 210, 120, fade)
                core_color = (255, 170, 80, fade)
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1)):
                    pygame.draw.line(effect_layer, spark_color, (px, py), (px + dx * spark_len, py + dy * spark_len), 2)
                pygame.draw.circle(effect_layer, core_color, (px, py), max(2, int(cell * 0.2)))
        surf.blit(effect_layer, (grid_ox, grid_oy))


def _draw_stats(
    surf: pygame.Surface,
    sim: Simulation,
    paused: bool,
    step_rate: int,
    L: dict,
    scroll_y: int = 0,
) -> tuple[dict[str, pygame.Rect], int]:
    stats_x, stats_w, h = L["stats_x"], L["stats_w"], L["h"]
    panel = pygame.Rect(stats_x, 5, stats_w, h - 10)
    pygame.draw.rect(surf, C_PANEL, panel, border_radius=8)

    old_clip = surf.get_clip()
    surf.set_clip(panel)

    x  = stats_x + 12
    y  = 14 - scroll_y
    rw = stats_w - 24   # usable bar width

    # ── Title
    blit_text(surf, "PYVELUTION", "title", C_ACCENT,
              stats_x + stats_w // 2, y, "center")
    y += 44

    # ── Season / step progress
    s = sim.get_current_stats()
    blit_text(surf, f"Season  {s['season']} / {sim.num_seasons}", "head", C_TEXT, x, y)
    y += 24
    draw_bar(surf, x, y, rw, 9, s["time_step"], sim.SEASON_LENGTH, C_ACCENT)
    y += 14
    rate_txt = f"Step {s['time_step']} / {sim.SEASON_LENGTH}    {step_rate}x speed"
    blit_text(surf, rate_txt, "small", C_DIM, x, y)
    y += 24

    # ── Population
    blit_text(surf, "Population", "head", C_ACCENT, x, y);  y += 22
    blit_text(surf, f"Total   {s['population']}", "body", C_TEXT, x, y);  y += 18
    blit_text(surf, "Male",   "body", C_TEXT,   x, y)
    blit_text(surf, str(s["males"]),   "body", C_MALE,   x + 72, y);  y += 18
    blit_text(surf, "Female", "body", C_TEXT,   x, y)
    blit_text(surf, str(s["females"]), "body", C_FEMALE, x + 72, y);  y += 18
    blit_text(surf, "Mated",  "body", C_TEXT,   x, y)
    blit_text(surf, str(s["mated_females"]), "body", C_GOLD, x + 72, y);  y += 26
    blit_text(surf, "Males mated >1", "body", C_TEXT, x, y)
    blit_text(surf, str(s.get("multi_mated_males", 0)), "body", C_GOLD, x + 122, y);  y += 26

    # ── Traits
    blit_text(surf, "Traits", "head", C_ACCENT, x, y);  y += 22
    avg_spd = s["avg_speed"]
    blit_text(surf, f"Avg Speed   {avg_spd:.2f}", "body", C_TEXT, x, y);  y += 18
    draw_bar(surf, x, y, rw, 7, avg_spd - 1.0, 4.0, C_SPEED);  y += 20
    blit_text(surf, f"Smell Range (static)   {sim.smell_range:.2f}", "body", C_TEXT, x, y);  y += 22
    avg_strength = s.get("avg_strength", 0.0)
    blit_text(surf, f"Avg Strength   {avg_strength:.2f}", "body", C_TEXT, x, y);  y += 18
    draw_bar(surf, x, y, rw, 7, avg_strength - 1.0, 9.0, C_STRENGTH);  y += 20
    avg_selectivity = s.get("avg_mate_selectivity", 0.0)
    blit_text(surf, f"Avg Selectivity   {avg_selectivity:.0f}%", "body", C_TEXT, x, y);  y += 18
    draw_bar(surf, x, y, rw, 7, avg_selectivity, 150.0, C_SELECT);  y += 20
    avg_bluff = s.get("avg_bluff_threshold", 0.0)
    blit_text(surf, f"Avg Bluff Threshold   {avg_bluff:.0f}%", "body", C_TEXT, x, y);  y += 18
    draw_bar(surf, x, y, rw, 7, avg_bluff, 100.0, C_BLUFF);  y += 20
    avg_detect = s.get("avg_detect_bluff", 0.0)
    blit_text(surf, f"Avg Detect Bluff   {avg_detect:.0f}%", "body", C_TEXT, x, y);  y += 18
    draw_bar(surf, x, y, rw, 7, avg_detect, 80.0, C_DETECT);  y += 20

    # ── Combat
    blit_text(surf, "Combat This Season", "head", C_ACCENT, x, y);  y += 22
    blit_text(surf, f"Encounters   {s.get('encounters', 0)}", "body", C_TEXT, x, y); y += 18
    blit_text(surf, f"Deaths from fights   {s.get('fight_deaths', 0)}", "body", C_WARN, x, y); y += 18
    blit_text(surf, f"Deaths from starvation   {s.get('starvation_deaths', 0)}", "body", C_WARN, x, y); y += 24

    # ── Season phase
    phase = "Breeding Season" if s.get("breeding_season") else "Foraging Season"
    phase_color = C_GOLD if s.get("breeding_season") else C_DIM
    blit_text(surf, "Season Phase", "head", C_ACCENT, x, y); y += 22
    blit_text(surf, phase, "body", phase_color, x, y); y += 22
    blit_text(surf, f"Court range   {sim.court_range_pct:.0f}% ({sim.court_range_units():.1f} units)", "small", C_DIM, x, y); y += 18

    # ── Resources
    blit_text(surf, "Resources", "head", C_ACCENT, x, y);  y += 22
    blit_text(surf, f"Food left   {s['food_remaining']}", "body", C_FOOD, x, y);  y += 18
    draw_bar(surf, x, y, rw, 7, s["food_remaining"], sim.FOOD_PER_SEASON, C_FOOD);  y += 24

    # ── Population history graph
    toggle_rects: dict[str, pygame.Rect] = {}
    plot_series = getattr(sim, "plot_series", {
        "population": True,
        "speed": True,
        "strength": True,
        "selectivity": True,
        "bluff_threshold": True,
        "detect_bluff": True,
        "unmated_males_pct": True,
    })
    if sim.season_history:
        blit_text(surf, "Population History", "head", C_ACCENT, x, y);  y += 22
        gh    = 90
        grect = pygame.Rect(x, y, rw, gh)
        pygame.draw.rect(surf, (15, 15, 35), grect, border_radius=4)
        pygame.draw.rect(surf, C_IN_BDR,    grect, 1, border_radius=4)

        pops = [h["population"] for h in sim.season_history]
        mp   = max(pops) or 1
        n_seasons = sim.num_seasons
        series_defs = [
            ("population", "Pop", C_POP_LINE, [p / mp for p in pops]),
            ("speed", "Speed", C_SPEED, [h.get("speed_norm", 0.0) for h in sim.season_history]),
            ("strength", "Strength", C_STRENGTH, [h.get("strength_norm", 0.0) for h in sim.season_history]),
            ("selectivity", "Select", C_SELECT, [h.get("mate_selectivity_norm", 0.0) for h in sim.season_history]),
            ("bluff_threshold", "Bluff", C_BLUFF, [h.get("bluff_threshold_norm", 0.0) for h in sim.season_history]),
            ("detect_bluff", "Detect Bluff", C_DETECT, [h.get("detect_bluff_norm", 0.0) for h in sim.season_history]),
            ("unmated_males_pct", "Unmated M%", C_UNMATED_M, [h.get("unmated_males_pct", 0.0) / 100.0 for h in sim.season_history]),
        ]
        if len(pops) > 1:
            step_w = rw / max(n_seasons - 1, 1)
            for key, _label, color, vals in series_defs:
                if not plot_series.get(key, True):
                    continue
                pts = [
                    (x + int(i * step_w), y + gh - 4 - int(max(0.0, min(1.0, v)) * (gh - 8)))
                    for i, v in enumerate(vals)
                ]
                pygame.draw.lines(surf, color, False, pts, 2)
        elif pops:
            for key, _label, color, vals in series_defs:
                if not plot_series.get(key, True):
                    continue
                py_i = y + gh - 4 - int(max(0.0, min(1.0, vals[0])) * (gh - 8))
                pygame.draw.circle(surf, color, (x + 4, py_i), 3)
        y += gh + 10

        toggle_y = y
        toggle_x = x
        toggle_h = 22
        for key, label, color, _vals in series_defs:
            tw = max(58, FONTS["tiny"].size(label)[0] + 22)
            rect = pygame.Rect(toggle_x, toggle_y, tw, toggle_h)
            toggle_rects[key] = rect
            enabled = plot_series.get(key, True)
            fill_col = color if enabled else C_IN_BG
            border_col = (30, 30, 50) if enabled else C_IN_BDR
            label_col = (20, 20, 28) if enabled else C_DIM
            pygame.draw.rect(surf, fill_col, rect, border_radius=7)
            pygame.draw.rect(surf, border_col, rect, 2, border_radius=7)
            blit_text(surf, label, "tiny", label_col, rect.centerx, rect.y + 6, "center")
            toggle_x += tw + 8
        y += toggle_h + 8

    # ── Legend
    pygame.draw.circle(surf, C_MALE,   (x + 6,   y + 6), 5)
    blit_text(surf, "Male",   "small", C_DIM, x + 16,  y + 1)
    pygame.draw.circle(surf, C_FEMALE, (x + 75,  y + 6), 5)
    blit_text(surf, "Female", "small", C_DIM, x + 85,  y + 1)
    pygame.draw.circle(surf, C_FOOD,   (x + 154, y + 6), 3)
    blit_text(surf, "Food",   "small", C_DIM, x + 162, y + 1)
    y += 22

    # ── Controls
    ctrl = (
        "[Space] Resume  [R] Restart  [Q] Quit"
        if paused
        else "[Space] Pause  [+/-] Speed  [R] Restart  [Q] Quit"
    )
    blit_text(surf, ctrl, "tiny", C_DIM, x, y)
    y += 18

    total_content_h = y + scroll_y

    surf.set_clip(old_clip)
    pygame.draw.rect(surf, C_IN_BDR, panel, 1, border_radius=8)

    # Scroll indicator bar
    panel_h = h - 10
    if total_content_h > panel_h:
        bar_h = max(30, int(panel_h * panel_h / total_content_h))
        bar_y = 5 + int(scroll_y / max(1, total_content_h - panel_h) * (panel_h - bar_h))
        pygame.draw.rect(surf, C_DIM,
                         pygame.Rect(stats_x + stats_w - 6, bar_y, 4, bar_h),
                         border_radius=2)

    # ── State badge (always visible at bottom of panel, outside clip)
    if paused:
        blit_text(surf, "PAUSED", "head", C_GOLD,
                  L["stats_x"] + L["stats_w"] // 2, L["h"] - 42, "center")
    return toggle_rects, total_content_h


# ─────────────────────────────────────────────────────────────────────────────
# Simulation Explainer Window
# ─────────────────────────────────────────────────────────────────────────────

def show_simulation_explainer(surf: pygame.Surface, clock: pygame.time.Clock) -> None:
    """Display a comprehensive, scrollable explanation of the simulation mechanics."""
    explainer_text = """
PYVELUTION – SIMULATION EXPLAINER
═══════════════════════════════════════════════════════════════════════════════

SEASONS & TIME
──────────────
A simulation consists of multiple seasons. Each season has a fixed length 
(number of time steps). Within each season:

  • Creatures move, search for food, and interact
  • Breeding only occurs during the breeding season (final % of season)
  • Food spawns at the start of each season
  • End-of-season stats are recorded

Season Resolution modes (EVERY 5/10/50) control when the grid is visually 
updated. Fast-forwarding shows only the trend plot, updating every season.

TRAITS & INHERITANCE
────────────────────
Each Nargle has inheritable traits including:

  SPEED (1.0–5.0): How many cells moved per step. Higher speed costs more 
  energy but allows faster movement and is useful for competition.

    SMELL RANGE (2.0–15.0): Static rules parameter, not an evolving trait.
  
  STRENGTH (1.0–10.0): Combat and metabolism trait. In fights, higher strength 
  increases win probability. Also multiplies energy cost (females: half effect).

    FIGHT CHOICE: Derived from strength. Per encounter, fight chance is
    strength × 10% (e.g., strength 5.0 -> 50% fight chance).

  MATE SELECTIVITY (0–150%): Females only. Threshold for accepting a mate, 
  as a % of the male's starting energy. Lower = less picky, higher = very selective.

  BLUFF THRESHOLD (0–100%): Males only. Energy threshold (% of starting energy) 
  below which a male will bluff during courtship.

  DETECT BLUFF (0–80%): Females only. Chance (%) to detect if a male is bluffing 
  and reject/penalize him if detected. Higher values cost more energy to maintain.

Offspring inherit traits from parents using Gaussian (bell curve) or Uniform 
(flat range) inheritance. Inheritance sigma controls variance as a % of trait range.


MATING MECHANICS
────────────────
Breeding occurs during the breeding season. When a female and male meet:

  1. Female evaluates: Is his energy ≥ her selectivity threshold?
     If no → they go their separate ways
     If yes → proceed to courtship

  2. Male courtship decision: Does his energy fall below his bluff threshold 
     (as % of starting energy)?
     If no (high energy) → present true energy
     If yes (low energy) → present 100× starting energy (bluff)

  3. Female detection: If male bluffed, female rolls chance to detect based 
     on detect_bluff trait.
     If detected → female rejects & blacklists male (won't mate this season)
     If not detected → female accepts the bluff

  4. Mating: Couple produces offspring. Children inherit from both parents 
     with random variance.


COMBAT SYSTEM
─────────────
When two males meet near a female and neither backs down:

  • Both compare strength values (plus random noise)
  • Loser takes damage and flees; winner may mate with female
  • Stronger males have advantage but aren't guaranteed to win
  • Loser loses energy; if energy drops to 0, creature dies


ENERGY & METABOLISM
───────────────────
All creatures burn energy each time step:

  Base Cost = base_rate × metabolism_multiplier

The multiplier is calculated from:

  • SPEED: 1.0 at speed=1, up to speed_mult_max at speed=5
  • STRENGTH (females half effect): 1.0 at strength=1, up to strength_mult_max at strength=10
  • DETECT BLUFF (females only): 1.0 at 0%, up to detect_bluff_mult_max at 80%

Example: A fast, strong female with high detect_bluff pays much higher energy cost.

Energy sources:
  • Food items: Each consumed food grants food_energy
  • Bluffing cost: Presenting false energy (100× starting) is expensive
  • Detection penalty: If female detects bluff, she takes a penalty

When energy reaches 0, creature dies (starvation).


POPULATION DYNAMICS
───────────────────
Population changes due to:

  • BIRTHS: Mated females produce litter_size offspring
  • DEATHS: Starvation, combat, or old age
  • SEX RATIO: Offspring randomly Male or Female
  • UNMATED MALES: Tracked as % of males who didn't reproduce

The plots show:

  • POPULATION: Total number alive
    • TRAIT AVERAGES: Average speed, strength, selectivity, bluff, detect
  • UNMATED M%: % of males who found no mate (breeding competition)
  • BLUFF THRESHOLD & DETECT BLUFF: Evolution of mating strategy traits


STARTING CONDITIONS
───────────────────
Initial Nargles spawn with:

  • Random positions on a 50×50 grid
  • Traits sampled around the specified averages
  • Equal starting energy (configurable)
  • Energy cost: smell_energy_cost × smell_range is deducted from initial energy


SIMULATION RULES (CONFIGURABLE)
────────────────────────────────
  • Base rate: Energy burned per step at neutral metabolism
  • Court range: Distance (% of grid) where mating can occur
  • Breeding season %: What % of each season is breeding-active
  • Stand-down energy: % of energy below which a male surrenders fights
  • Inheritance sigma: Variance in offspring trait values (% of range)
  • Season length: Number of time steps per season


PLOT SERIES
───────────
The trend plot displays multiple series over seasons:

  Population: Total creatures alive
  Speed: Average speed trait
  Strength: Average strength trait
  Select: Average mate selectivity (females)
  Bluff: Average bluff threshold (males)
  Detect Bluff: Average detect bluff (females)
  Unmated M%: % of males with 0 mates

Click series labels to toggle visibility. Use the rolling-average slider 
(top-right of plot) to smooth the trend.


KEYBOARD SHORTCUTS (During Simulation)
──────────────────────────────────────
  SPACE       Pause / Resume
  + or =      Increase speed (1x → 2x → 4x → 8x → 16x → 32x)
  -           Decrease speed
  R           Restart (return to settings)
  Q / Esc     Quit
  F11         Toggle fullscreen


NOTES ON EVOLUTION
──────────────────
Watch for:

  • Selection pressure: Do creatures evolve higher speed to compete for food?
  • Sexual selection: Do males evolve bluffing; females evolve detect_bluff?
  • Energy trade-offs: Higher speed/strength/selectivity = higher energy cost
  • Population crashes: If breeding falls too low, population may collapse
  • Local optima: Evolution can get stuck at strategies that aren't globally optimal

Experiment with different trait costs, inheritance modes, and population 
sizes to see how evolution responds!

═══════════════════════════════════════════════════════════════════════════════
"""
    
    # Layout
    w, h = pygame.display.get_surface().get_size()
    pad = 20
    panel_w = min(900, w - pad * 2)
    panel_h = h - pad * 2
    panel_x = (w - panel_w) // 2
    panel_y = pad
    panel_rect = pygame.Rect(panel_x, panel_y, panel_w, panel_h)
    
    scroll_y = 0
    lines = explainer_text.strip().split('\n')
    
    done = False
    while not done:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_q):
                    done = True
            if event.type == pygame.MOUSEWHEEL:
                mx, my = pygame.mouse.get_pos()
                if panel_rect.collidepoint(mx, my):
                    scroll_y = max(0, scroll_y - event.y * 15)
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                # Close on click outside panel
                if not panel_rect.collidepoint(event.pos):
                    done = True
        
        # Draw background
        surf.fill(C_BG)
        
        # Draw panel background
        pygame.draw.rect(surf, C_PANEL, panel_rect, border_radius=12)
        pygame.draw.rect(surf, C_ACCENT, panel_rect, 2, border_radius=12)
        
        # Clipping for scrollable text
        old_clip = surf.get_clip()
        text_rect = panel_rect.inflate(-pad, -pad)
        text_rect.y += 8
        text_rect.h -= 40
        surf.set_clip(text_rect)
        
        y = text_rect.y - scroll_y
        for line in lines:
            if y > text_rect.bottom:
                break
            if y + 20 > text_rect.top:
                if line.startswith("═"):
                    pygame.draw.line(surf, C_DIM, (text_rect.x, y + 10), (text_rect.right, y + 10), 1)
                    y += 20
                else:
                    color = C_ACCENT if line.startswith("PYVELUTION") else (C_GOLD if (line.endswith(":") and line[0].isupper()) else C_TEXT)
                    fs = "head" if line.isupper() and len(line) < 50 else ("small" if line.startswith("  ") else "body")
                    rendered = FONTS[fs].render(line, True, color)
                    surf.blit(rendered, (text_rect.x + (10 if line.startswith("  ") else 0), y))
                    y += 18 if fs == "body" else (22 if fs == "small" else 24)
            else:
                y += 20
        
        total_h = y + scroll_y - text_rect.y
        surf.set_clip(old_clip)
        
        # Scrollbar
        if total_h > text_rect.h:
            bar_h = max(20, int(text_rect.h * text_rect.h / total_h))
            bar_y = text_rect.y + int(scroll_y / max(1, total_h - text_rect.h) * (text_rect.h - bar_h))
            pygame.draw.rect(surf, C_DIM, pygame.Rect(panel_rect.right - 12, bar_y, 6, bar_h), border_radius=3)
        
        # Instructions at bottom
        pygame.draw.rect(surf, (40, 40, 60), pygame.Rect(panel_x, panel_y + panel_h - 32, panel_w, 32))
        blit_text(surf, "[ESC] or [Q] Close  |  Scroll: Mouse Wheel", "small", C_DIM, 
                  panel_x + panel_w // 2, panel_y + panel_h - 16, "center")
        
        pygame.display.flip()
        clock.tick(60)


# ─────────────────────────────────────────────────────────────────────────────
# Main simulation loop
# ─────────────────────────────────────────────────────────────────────────────

def run_simulation(
    surf: pygame.Surface,
    clock: pygame.time.Clock,
    params: tuple,
) -> str:
    """Run one complete simulation. Returns 'restart' or exits."""
    (
        base_rate,
        init_speed,
        speed_mult_max,
        num_seasons,
        food_per_season,
        food_energy,
        initial_smell_range,
        smell_energy_cost,
        court_range_pct,
        initial_strength,
        strength_mult_max,
        initial_mate_selectivity,
        stand_down_energy_pct,
        breeding_season_pct,
        inheritance_sigma_pct,
        inheritance_mode,
        litter_size,
        initial_population,
        starting_energy,
        environment_size,
        season_length_mode,
        season_resolution,
        initial_bluff_threshold,
        initial_detect_bluff,
        detect_bluff_mult_max,
    ) = params
    sim = Simulation(
        base_energy_rate=base_rate,
        initial_speed=init_speed,
        speed_mult_max=speed_mult_max,
        num_seasons=num_seasons,
        food_per_season=food_per_season,
        food_energy=food_energy,
        smell_energy_cost=smell_energy_cost,
        smell_range=initial_smell_range,
        court_range_pct=court_range_pct,
        initial_strength=initial_strength,
        strength_mult_max=strength_mult_max,
        initial_mate_selectivity=initial_mate_selectivity,
        initial_bluff_threshold=initial_bluff_threshold,
        initial_detect_bluff=initial_detect_bluff,
        detect_bluff_mult_max=detect_bluff_mult_max,
        stand_down_energy_pct=stand_down_energy_pct,
        breeding_season_pct=breeding_season_pct,
        inheritance_sigma_pct=inheritance_sigma_pct,
        inheritance_mode=inheritance_mode,
        litter_size=litter_size,
        grid_size=_env_size_value(environment_size),
        season_length=_season_length_value(season_length_mode),
        initial_population=initial_population,
        starting_energy=starting_energy,
    )
    sim.plot_series = {
        "population": True,
        "speed": True,
        "strength": True,
        "selectivity": True,
        "bluff_threshold": True,
        "detect_bluff": True,
        "unmated_males_pct": True,
    }
    paused       = False
    speed_exp    = 0          # playback speed = 2 ** speed_exp  (1x, 2x, 4x, …)
    last_t       = time.perf_counter()
    flash_timer  = 0          # countdown frames for season-end overlay
    season_stride = _season_resolution_stride(season_resolution)
    plot_toggle_rects: dict[str, pygame.Rect] = {}
    render_effects: list[dict] = []
    stats_scroll_y   = 0
    total_stats_h    = 800   # updated each frame after first render
    ff_roll_window   = 1     # rolling-average window for fast-forward graph
    ff_roll_dragging = False # True while dragging the rolling-average slider
    ff_hovered_series: str | None = None   # key of the series label under cursor
    explainer_btn_rect: pygame.Rect | None = None   # button rect for Simulation Explainer

    while True:
        # ── Events
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_q, pygame.K_ESCAPE):
                    pygame.quit(); sys.exit()
                if event.key == pygame.K_r:
                    return "restart"
                if event.key == pygame.K_SPACE:
                    paused = not paused
                if event.key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
                    speed_exp = min(speed_exp + 1, 5)   # up to 32x
                if event.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                    speed_exp = max(speed_exp - 1, 0)   # down to 1x
                if event.key == pygame.K_F11:
                    pygame.display.toggle_fullscreen()
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                for key, rect in plot_toggle_rects.items():
                    if rect.collidepoint(event.pos):
                        sim.plot_series[key] = not sim.plot_series.get(key, True)
                # Fast-forward rolling-average slider drag start
                if hasattr(sim, "_ff_roll_rect") and sim._ff_roll_rect.collidepoint(event.pos):
                    ff_roll_dragging = True
                # Simulation Explainer button
                if explainer_btn_rect and explainer_btn_rect.collidepoint(event.pos):
                    show_simulation_explainer(pygame.display.get_surface(), clock)
            if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                ff_roll_dragging = False
            if event.type == pygame.MOUSEMOTION:
                if ff_roll_dragging and hasattr(sim, "_ff_roll_rect"):
                    rel_x = event.pos[0] - sim._ff_roll_rect.x
                    frac = max(0.0, min(1.0, rel_x / max(1, sim._ff_roll_rect.width)))
                    ff_roll_window = max(1, min(10, round(1 + frac * 9)))
                # Track which series label the cursor hovers over
                ff_hovered_series = None
                if hasattr(sim, "_ff_label_rects"):
                    for skey, srect in sim._ff_label_rects.items():
                        if srect.collidepoint(event.pos):
                            ff_hovered_series = skey
                            break
            if event.type == pygame.MOUSEWHEEL:
                mx, my = pygame.mouse.get_pos()
                _L = get_layout(*pygame.display.get_surface().get_size(), sim.GRID_SIZE)
                if mx >= _L["stats_x"]:
                    panel_h = _L["h"] - 10
                    stats_scroll_y = max(0, min(
                        total_stats_h - panel_h,
                        stats_scroll_y - event.y * 20,
                    ))

        # ── Advance simulation
        step_mult     = 2 ** speed_exp
        step_interval = DEFAULT_STEP_S / step_mult

        now     = time.perf_counter()
        elapsed = now - last_t
        visible_season = _is_visible_season(sim.season, season_stride)

        if not paused and not sim.finished:
            full_grid_mode = visible_season
            if full_grid_mode:
                steps_due = int(elapsed / step_interval)
                if steps_due > 0:
                    last_t += steps_due * step_interval
                    # Cap steps per frame to avoid a freeze if the window was
                    # minimised or the loop stalled
                    for _ in range(min(steps_due, step_mult * 4)):
                        season_ended = sim.step()
                        for event_data in sim.pop_visual_events():
                            render_effects.append({**event_data, "age": 0, "duration": 28 if event_data["kind"] == "fight" else 34})
                        if season_ended:
                            flash_timer = 90   # ~1.5 s at 60 FPS
                        if sim.finished:
                            break
            else:
                # Hidden seasons run in batches. This keeps all per-season
                # history, but redraws fast-forward trends every N seasons.
                next_visible = _next_visible_season(sim.season, season_stride, sim.num_seasons)
                next_plot_update = min(sim.num_seasons, sim.season + FAST_FORWARD_PLOT_UPDATE_SEASONS)
                batch_target = min(next_visible, next_plot_update)
                bg_steps = 0
                max_bg_steps = (sim.SEASON_LENGTH * max(1, FAST_FORWARD_PLOT_UPDATE_SEASONS)) + 8
                while (
                    not sim.finished
                    and sim.season < batch_target
                    and bg_steps < max_bg_steps
                ):
                    sim.step()
                    sim.pop_visual_events()
                    bg_steps += 1
                # Reset timer so we do not accumulate stale elapsed time.
                last_t = time.perf_counter()

        # ── Finished?
        if sim.finished:
            return screen_summary(surf, clock, sim)

        # ── Render
        surf = pygame.display.get_surface()
        L    = get_layout(*surf.get_size(), sim.GRID_SIZE)
        visible_season = _is_visible_season(sim.season, season_stride)
        show_fast_forward = not visible_season
        surf.fill(C_BG)
        for effect in render_effects:
            effect["age"] += 1
        render_effects = [effect for effect in render_effects if effect["age"] < effect["duration"]]
        if not show_fast_forward:
            # Interpolation alpha: fraction of the way from last step to next step.
            # Gives smooth sub-frame motion at normal speed (0 → 1 over 250 ms at 1×).
            render_alpha = min(1.0, (time.perf_counter() - last_t) / step_interval)
            _draw_grid(surf, sim, L, render_alpha, render_effects)
            plot_toggle_rects, total_stats_h = _draw_stats(surf, sim, paused, step_mult, L, stats_scroll_y)
            stats_scroll_y = min(stats_scroll_y, max(0, total_stats_h - (L["h"] - 10)))
            current_stats = sim.get_current_stats()

            gox, goy, gpx = L["grid_ox"], L["grid_oy"], L["grid_px"]
            phase_text = "BREEDING SEASON" if current_stats.get("breeding_season") else "FORAGING SEASON"
            phase_col = C_GOLD if current_stats.get("breeding_season") else C_DIM
            blit_text(surf, phase_text, "small", phase_col, gox + 8, goy + 6)

            if current_stats.get("breeding_transition_steps", 0) > 0:
                alpha = min(180, current_stats["breeding_transition_steps"] * 3)
                overlay = pygame.Surface((gpx, gpx), pygame.SRCALPHA)
                overlay.fill((255, 210, 120, max(0, alpha // 10)))
                surf.blit(overlay, (gox, goy))
                blit_text(surf, "BREEDING SEASON STARTED", "head", C_GOLD,
                          gox + gpx // 2, goy + gpx // 2 - 10, "center")
                blit_text(surf, "Courtship and mating now active", "small", C_TEXT,
                          gox + gpx // 2, goy + gpx // 2 + 14, "center")

            # Season-end flash overlay
            if flash_timer > 0:
                alpha   = min(160, flash_timer * 4)
                overlay = pygame.Surface((gpx, gpx), pygame.SRCALPHA)
                overlay.fill((255, 255, 255, max(0, alpha // 6)))
                surf.blit(overlay, (gox, goy))

                season_num = sim.season - 1
                blit_text(
                    surf, f"Season {season_num} complete!", "head", C_GOLD,
                    gox + gpx // 2, goy + gpx // 2 - 16, "center",
                )
                child_count = len(sim.nargles)
                blit_text(
                    surf, f"{child_count} Nargles entering next season", "body", C_TEXT,
                    gox + gpx // 2, goy + gpx // 2 + 10, "center",
                )
                flash_timer -= 1
        else:
            plot_toggle_rects = {}
            w, h = L["w"], L["h"]
            cx = w // 2
            cy = h // 2
            next_vis = _next_visible_season(sim.season, season_stride, sim.num_seasons)
            blit_text(surf, "FAST-FORWARDING HIDDEN SEASONS", "head", C_ACCENT, cx, 18, "center")
            blit_text(surf, f"Resolution: {season_resolution}", "small", C_TEXT, cx, 42, "center")
            blit_text(surf, f"Current internal season: {sim.season}    Next visible season: {next_vis}", "small", C_DIM, cx, 62, "center")

            graph_rect = pygame.Rect(24, 88, w - 48, max(220, h - 188))
            pygame.draw.rect(surf, (15, 15, 35), graph_rect, border_radius=8)
            pygame.draw.rect(surf, C_IN_BDR, graph_rect, 2, border_radius=8)
            blit_text(surf, "Hidden Season Trends (Population + Traits)", "small", C_ACCENT, graph_rect.x + 12, graph_rect.y + 8)

            # Rolling-average slider (top-right corner of graph card)
            _roll_label = f"Rolling Avg: {ff_roll_window}"
            _rl_w = 160
            _rl_x = graph_rect.right - _rl_w - 12
            _rl_y = graph_rect.y + 6
            blit_text(surf, _roll_label, "tiny", C_DIM, _rl_x, _rl_y)
            _sl_y = _rl_y + 14
            _sl_rect = pygame.Rect(_rl_x, _sl_y, _rl_w, 8)
            sim._ff_roll_rect = _sl_rect
            pygame.draw.rect(surf, C_IN_BG, _sl_rect, border_radius=4)
            pygame.draw.rect(surf, C_IN_BDR, _sl_rect, 1, border_radius=4)
            _knob_frac = (ff_roll_window - 1) / 9.0
            _knob_x = _sl_rect.x + int(_knob_frac * _sl_rect.width)
            pygame.draw.circle(surf, C_ACCENT, (_knob_x, _sl_rect.centery), 7)

            history = sim.season_history

            # Helper: apply rolling average to a value list
            def _roll_avg(vals: list[float], w: int) -> list[float]:
                if w <= 1 or len(vals) < 2:
                    return vals
                result = []
                for i in range(len(vals)):
                    lo = max(0, i - w + 1)
                    chunk = vals[lo : i + 1]
                    result.append(sum(chunk) / len(chunk))
                return result

            if history:
                inset = 16
                gx = graph_rect.x + inset
                gy = graph_rect.y + 34
                gw = graph_rect.w - inset * 2
                gh = graph_rect.h - 88
                pygame.draw.rect(surf, (20, 20, 42), (gx, gy, gw, gh), border_radius=6)
                pygame.draw.rect(surf, (55, 55, 85), (gx, gy, gw, gh), 1, border_radius=6)

                season_vals = [int(hrow.get("season", i + 1)) for i, hrow in enumerate(history)]
                pops = [hrow["population"] for hrow in history]
                mp = max(pops) or 1
                n_seasons = max(sim.num_seasons, 1)
                series_defs = [
                    ("population", "Pop", C_POP_LINE, _roll_avg([p / mp for p in pops], ff_roll_window)),
                    ("speed", "Speed", C_SPEED, _roll_avg([hrow.get("speed_norm", 0.0) for hrow in history], ff_roll_window)),
                    ("strength", "Strength", C_STRENGTH, _roll_avg([hrow.get("strength_norm", 0.0) for hrow in history], ff_roll_window)),
                    ("selectivity", "Select", C_SELECT, _roll_avg([hrow.get("mate_selectivity_norm", 0.0) for hrow in history], ff_roll_window)),
                    ("bluff_threshold", "Bluff", C_BLUFF, _roll_avg([hrow.get("bluff_threshold_norm", 0.0) for hrow in history], ff_roll_window)),
                    ("detect_bluff", "Detect Bluff", C_DETECT, _roll_avg([hrow.get("detect_bluff_norm", 0.0) for hrow in history], ff_roll_window)),
                    ("unmated_males_pct", "Unmated M%", C_UNMATED_M, _roll_avg([hrow.get("unmated_males_pct", 0.0) / 100.0 for hrow in history], ff_roll_window)),
                ]

                if len(history) > 1:
                    season_span = max(n_seasons - 1, 1)
                    for key, _label, color, vals in series_defs:
                        if not sim.plot_series.get(key, True):
                            continue
                        # Dim non-hovered lines when something is hovered
                        if ff_hovered_series is not None and key != ff_hovered_series:
                            draw_color = tuple(max(0, c // 4) for c in color)
                            line_w = 1
                        else:
                            draw_color = color
                            line_w = 3 if ff_hovered_series == key else 2
                        pts = []
                        for i, v in enumerate(vals):
                            season_i = season_vals[i]
                            x = gx + int(((season_i - 1) / season_span) * gw)
                            y = gy + gh - 4 - int(max(0.0, min(1.0, v)) * (gh - 8))
                            pts.append((x, y))
                        pygame.draw.lines(surf, draw_color, False, pts, line_w)
                else:
                    for key, _label, color, vals in series_defs:
                        if not sim.plot_series.get(key, True):
                            continue
                        py_i = gy + gh - 4 - int(max(0.0, min(1.0, vals[0])) * (gh - 8))
                        pygame.draw.circle(surf, color, (gx + 4, py_i), 3)

                sim._ff_label_rects: dict[str, pygame.Rect] = {}
                lx = gx
                ly = gy + gh + 10
                for key, label, color, _vals in series_defs:
                    if not sim.plot_series.get(key, True):
                        continue
                    tw = max(64, FONTS["tiny"].size(label)[0] + 26)
                    tag = pygame.Rect(lx, ly, tw, 22)
                    sim._ff_label_rects[key] = tag
                    hov = (ff_hovered_series == key)
                    fill_col = color if not (ff_hovered_series and not hov) else tuple(max(0, c // 3) for c in color)
                    border_col = (30, 30, 50)
                    pygame.draw.rect(surf, fill_col, tag, border_radius=7)
                    pygame.draw.rect(surf, border_col, tag, 2, border_radius=7)
                    label_col = (20, 20, 28) if not (ff_hovered_series and not hov) else (80, 80, 80)
                    blit_text(surf, label, "tiny", label_col, tag.centerx, tag.y + 6, "center")
                    lx += tw + 8
                    if lx + 110 > gx + gw:
                        lx = gx
                        ly += 26

                blit_text(surf, f"Seasons completed: {len(history)} / {sim.num_seasons}", "tiny", C_DIM, graph_rect.right - 12, graph_rect.y + 10, "right")
            else:
                blit_text(surf, "Waiting for first season to complete...", "body", C_DIM, cx, graph_rect.centery, "center")

            blit_text(surf, "[R] Restart  [Q] Quit", "small", C_DIM, cx, h - 28, "center")

        pygame.display.flip()
        clock.tick(60)


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    pygame.init()
    surf = pygame.display.set_mode((WINDOW_W, WINDOW_H), pygame.RESIZABLE)
    pygame.display.set_caption("Pyvelution – Nargle Evolution Simulator")
    clock = pygame.time.Clock()
    _init_fonts()

    last_params: tuple | None = None

    while True:
        try:
            surf = pygame.display.get_surface()
            params = screen_input(surf, clock, last_params)
            last_params = params
            surf = pygame.display.get_surface()
            result = run_simulation(surf, clock, params)
            if result != "restart":
                break
        except Exception:
            crash_path = os.path.join(os.path.dirname(__file__), "pyvelution_crash.log")
            with open(crash_path, "w", encoding="utf-8") as f:
                f.write(traceback.format_exc())
            raise


if __name__ == "__main__":
    main()
