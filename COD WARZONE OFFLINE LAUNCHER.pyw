import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

APP_NAME = "COD Warzone Offline Launcher"
LAUNCHER_BYLINE = "Launcher by Azai"
SERVER_NAME = "Lumen"
SERVER_INVITE_URL = "https://discord.gg/MNwWMNRxV"

CONFIG_FILE = (
    Path(sys.executable).parent / "launcher_config.json"
    if getattr(sys, "frozen", False)
    else Path(__file__).with_name("launcher_config.json")
)

DEFAULT_OFFLINE_ZIP_URL = (
    "https://cdn.discordapp.com/attachments/1565420348084850698/1571984730386079755/"
    "Warzone_Offline_Plus_v1.5.zip?ex=6b298b5d&is=6b2839dd&hm=5d9c6e05a01aee8c79b58020c9132d2052b6036e49b8e32ce2f9a2b9a69ee828"
)

DEFAULT_CONFIG = {
    "github_zip_url": DEFAULT_OFFLINE_ZIP_URL,
    "expected_sha256": "",
    "server_name": SERVER_NAME,
    "server_invite_url": SERVER_INVITE_URL,
    "steam_dir": r"C:\Program Files (x86)\Steam",
    "install_base": r"E:\Call Of Duty Warzone",
    "stage_base": r"E:\Call Of Duty Warzone",
    "driver_name": "lumen_randgrid_sat",
    "launch_arg": "hdeyguxs3zaumvlgvybm2vyc",
    "url_init_srv": "https://drive.google.com/file/d/1wT1r3cSkDam2rdnHwXvJb1C6HwdsIDfN/view",
    "url_upd_srv": "https://gofile.io/d/Cb4cQUvP",
    "anime_banner_path": "",
    "glass_tint_strength": 0.32,
    "bg_fit_mode": "fill",
    "anime_api_urls": [
        "https://nekos.best/api/v2/neko",
        "https://api.waifu.pics/sfw/neko",
    ],
}

DEPOT_COMMANDS = [
    "download_depot 1938090 2228979 918398257014345317",
    "download_depot 1938090 2278285 2499679491458214946",
    "download_depot 1938090 2278284 6579020587238344657",
    "download_depot 1938090 3180215 240286625513333339",
]
DEPOT_DIRS = ["depot_2228979", "depot_2278285", "depot_2278284", "depot_3180215"]

TUTORIAL_TEXT = """ONE-CLICK INSTALL (AUTOMATED)
1. Click "One-Click Install (Download, Extract & Merge All Files)" on Setup & Launch.
   - Downloads Warzone_Offline_Plus_v1.5.zip automatically.
   - Checks 1_Initial_SRV and 2_Updated_BO7_Lumen folders (opens your links if empty).
   - Extracts & flattens archives into Call of Duty\\cod25 and merges any staged depots.
2. Click "Launch COD Offline" in the top bar whenever you want to play.

MANUAL / STEAM DEPOT STEPS
1. Link Steam & open Console (Win + R -> steam://open/console), run the 4 depot commands (~135 GB).
2. Extract BO7_srv_files_full.rar into Call of Duty\\cod25 FIRST.
3. Extract Updated BO7 Lumen files into Call of Duty\\cod25 SECOND and Replace.
4. Launch once so 'saturn' exists, apply Offline+ v1.5, then always use _StartGame.bat.
"""

ABOUT_TEXT = """COD Warzone Offline Launcher — Launcher by Azai
Community Server: Lumen (https://discord.gg/MNwWMNRxV)

CREDITS
- Launcher UI, Automation & Packaging: Azai
- Mod / Client (Warzone Offline+ / BO7 Offline+ 1.5): ElectroBro
- Platform / Community Hub: Lumen (#modding-releases)

Offline+ 1.5 Highlights & Fixes:
- 10-attachment debug option, 2nd loadout page (20 loadouts), match setting presets.
- Resurgence Loaded, vehicles & helicopters on Verdansk and Avalon, bot revives/finishes,
  grapple hooks, and bot/UI/frame-drop fixes.
- Note: bo7_ddm.7z is for MP, Zombies, and Campaign (not part of the Offline+ mod itself).
- Creator note: DO NOT DM ElectroBro for installation support; read the guide and server posts.
"""

ROADMAP_TEXT = """Next Update: BO7 Offline+ 1.6 (Roadmap)
Name shift: Moving from Warzone Offline+ to BO7 Offline+ (covers Multiplayer too).

Planned highlights:
1. Easier offline Multiplayer with bots.
2. One download combining Warzone & Multiplayer with install choices.
3. Bigger matches, more bots, and updated menus.
4. NVIDIA Reflex 2 Frame Warp support (for RTX GPUs).
5. Random operator skins in Warzone from BO7, BO6, MW2, and MW3.
"""


def is_admin() -> bool:
    if os.name != "nt":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin(root: tk.Tk | None = None):
    if os.name != "nt":
        return
    import ctypes
    target = sys.executable
    if getattr(sys, "frozen", False):
        params = " ".join(f'"{a}"' for a in sys.argv[1:])
    else:
        script = str(Path(__file__).resolve())
        rest = " ".join(f'"{a}"' for a in sys.argv[1:])
        params = f'"{script}" {rest}'.strip()
    rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", target, params, None, 1)
    if rc > 32:
        if root is not None:
            try:
                root.withdraw()
                root.destroy()
            except Exception:
                pass
        os._exit(0)


def safe_extract_archive(arc_path: Path, dest_dir: Path, log_fn):
    dest_dir.mkdir(parents=True, exist_ok=True)
    suffix = arc_path.suffix.lower()
    if suffix == ".zip":
        dest_resolved = dest_dir.resolve()
        with zipfile.ZipFile(arc_path, "r") as zf:
            for member in zf.infolist():
                target = (dest_dir / member.filename).resolve()
                if not str(target).startswith(str(dest_resolved) + os.sep) and target != dest_resolved:
                    raise RuntimeError(f"Blocked unsafe zip path: {member.filename}")
            zf.extractall(dest_dir)
        log_fn(f"Extracted ZIP: {arc_path.name}")
        return True

    seven_zip = Path(r"C:\Program Files\7-Zip\7z.exe")
    winrar = Path(r"C:\Program Files\WinRAR\WinRAR.exe")
    if seven_zip.exists():
        subprocess.run([str(seven_zip), "x", str(arc_path), f"-o{dest_dir}", "-aoa", "-y"], capture_output=True)
        log_fn(f"Extracted with 7-Zip: {arc_path.name}")
        return True
    if winrar.exists():
        subprocess.run([str(winrar), "x", "-o+", "-y", str(arc_path), f"{dest_dir}\\"], capture_output=True)
        log_fn(f"Extracted with WinRAR: {arc_path.name}")
        return True
    res = subprocess.run(["tar.exe", "-xf", str(arc_path), "-C", str(dest_dir)], capture_output=True)
    if res.returncode == 0:
        log_fn(f"Extracted with tar: {arc_path.name}")
        return True
    log_fn(f"Skipped {arc_path.name} (install 7-Zip or WinRAR for .rar/.7z)")
    return False


def flatten_mod_bundle(extracted_root: Path, cod25_dir: Path, log_fn):
    candidates = [extracted_root]
    for p in extracted_root.iterdir():
        if p.is_dir() and ((p / "Assets").exists() or (p / "cod25").exists() or (p / "INSTALL.bat").exists()):
            candidates.append(p)

    for src_root in candidates:
        for sub in ("Assets", "Optional extras"):
            src = src_root / sub
            if src.exists():
                dst = cod25_dir / sub if sub == "Optional extras" else cod25_dir
                shutil.copytree(src, dst, dirs_exist_ok=True)
                log_fn(f"Merged {sub} -> {dst}")

        nested_cod25 = src_root / "cod25"
        if nested_cod25.exists():
            shutil.copytree(nested_cod25, cod25_dir, dirs_exist_ok=True)
            log_fn(f"Merged cod25 -> {cod25_dir}")

        double_nested = cod25_dir / "cod25"
        if double_nested.exists() and (double_nested / "Randgrid.sys").exists():
            shutil.copytree(double_nested, cod25_dir, dirs_exist_ok=True)
            shutil.rmtree(double_nested, ignore_errors=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def fetch_random_anime_image_url(api_urls: list[str]) -> str | None:
    headers = {"User-Agent": "COD-Warzone-Offline-Launcher-Azai/1.8"}
    for api_url in api_urls:
        try:
            req = urllib.request.Request(api_url, headers=headers)
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
            if isinstance(data, dict):
                if isinstance(data.get("url"), str):
                    return data["url"]
                results = data.get("results")
                if isinstance(results, list) and results and isinstance(results[0], dict):
                    if isinstance(results[0].get("url"), str):
                        return results[0]["url"]
        except Exception:
            continue
    return None


def fit_image_to_box(img, target_w: int, target_h: int, mode: str):
    from PIL import Image

    src_w, src_h = img.size
    if src_w <= 0 or src_h <= 0:
        return img.resize((target_w, target_h), Image.Resampling.LANCZOS)

    mode = (mode or "fill").lower()
    if mode == "stretch":
        return img.resize((target_w, target_h), Image.Resampling.LANCZOS)

    if mode == "fit":
        scale = min(target_w / src_w, target_h / src_h)
        new_w = max(1, int(src_w * scale))
        new_h = max(1, int(src_h * scale))
        resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (target_w, target_h), (242, 245, 250, 255))
        canvas.paste(resized.convert("RGBA"), ((target_w - new_w) // 2, (target_h - new_h) // 2))
        return canvas

    scale = max(target_w / src_w, target_h / src_h)
    new_w = max(target_w, int(src_w * scale))
    new_h = max(target_h, int(src_h * scale))
    resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    left = max(0, (new_w - target_w) // 2)
    top = max(0, int((new_h - target_h) * 0.18))
    return resized.crop((left, top, left + target_w, top + target_h)).convert("RGBA")


class AnimeLauncherApp:
    # White glass frost palette
    GLASS_BASE = "#EEF2F7"
    GLASS_PANEL = "#F8FAFC"
    GLASS_CARD = "#FFFFFF"
    GLASS_EDGE = "#CBD5E1"
    ACCENT = "#D9468F"
    ACCENT_DEEP = "#C02674"
    ICE = "#DCEEFB"
    MINT = "#2E9E72"
    TEXT = "#0F172A"
    MUTED = "#475569"

    MASCOTS = [
        "(≧◡≦)♡",
        "(๑•̀ㅂ•́)و✧",
        "UwU ✨",
        "(｡♥‿♥｡)",
        "٩(ˊᗜˋ*)و",
    ]

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"{APP_NAME} — {LAUNCHER_BYLINE}")
        self.root.geometry("1080x815")
        self.root.configure(bg=self.GLASS_BASE)

        self.cfg = self.load_config()
        if os.name == "nt":
            try:
                self.root.attributes("-alpha", 1.0)
            except Exception:
                pass

        self.monitoring_depots = False
        self.raw_bg_image = None
        self.bg_photo_ref = None
        self.anim_tick = 0
        self.bar_pulse_pos = -60.0
        self.manual_progress = 0.0
        self.indeterminate_mode = False
        self.glow_phase = 0.0
        self._resize_job = None
        self._tab_flash_job = None

        self._setup_styles()
        self._build_ui()
        self._refresh_admin_badge()
        self._start_animations()
        self._run_bg(self.fetch_and_show_internet_anime)
        self.log(f"{APP_NAME} ({LAUNCHER_BYLINE}) ready — Server: {self.cfg['server_name']}")

    def load_config(self) -> dict:
        data = dict(DEFAULT_CONFIG)
        if CONFIG_FILE.exists():
            try:
                data.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
            except Exception:
                pass
        return data

    def save_config(self):
        self.cfg["github_zip_url"] = self.url_var.get().strip()
        self.cfg["expected_sha256"] = self.sha_var.get().strip().lower()
        self.cfg["steam_dir"] = self.steam_var.get().strip()
        self.cfg["install_base"] = self.install_var.get().strip()
        self.cfg["stage_base"] = self.stage_var.get().strip()
        self.cfg["anime_banner_path"] = self.banner_var.get().strip()
        self.cfg["glass_tint_strength"] = float(self.tint_scale.get())
        self.cfg["bg_fit_mode"] = self.fit_mode_var.get()
        CONFIG_FILE.write_text(json.dumps(self.cfg, indent=2), encoding="utf-8")
        self.log(f"Saved config to {CONFIG_FILE}")

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background=self.GLASS_PANEL, borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background="#E2E8F0",
            foreground=self.MUTED,
            padding=[14, 7],
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", self.GLASS_CARD)],
            foreground=[("selected", self.TEXT)],
        )

    def _build_ui(self):
        self.bg_canvas = tk.Canvas(self.root, bg=self.GLASS_BASE, highlightthickness=0)
        self.bg_canvas.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.bg_canvas_img_id = self.bg_canvas.create_image(0, 0, anchor="nw")
        self.bg_canvas.bind("<Configure>", self._on_canvas_resize)

        self.shell = tk.Frame(
            self.bg_canvas,
            bg=self.GLASS_PANEL,
            highlightbackground=self.GLASS_EDGE,
            highlightthickness=2,
        )
        self.shell.place(relx=0.025, rely=0.025, relwidth=0.95, relheight=0.95)

        header = tk.Frame(self.shell, bg=self.GLASS_CARD, highlightbackground=self.GLASS_EDGE, highlightthickness=1)
        header.pack(fill="x", padx=12, pady=(12, 8))

        left = tk.Frame(header, bg=self.GLASS_CARD)
        left.pack(side="left", padx=14, pady=8)

        self.mascot_lbl = tk.Label(left, text=self.MASCOTS[0], font=("Segoe UI", 22, "bold"), fg=self.ACCENT_DEEP, bg=self.GLASS_CARD)
        self.mascot_lbl.pack(anchor="w")
        tk.Label(left, text=APP_NAME, font=("Segoe UI", 11, "bold"), fg=self.TEXT, bg=self.GLASS_CARD).pack(anchor="w")
        tk.Label(
            left,
            text=f"{LAUNCHER_BYLINE}  •  Server: {self.cfg['server_name']}  •  Mod by ElectroBro",
            font=("Segoe UI", 9),
            fg=self.MUTED,
            bg=self.GLASS_CARD,
        ).pack(anchor="w")

        right = tk.Frame(header, bg=self.GLASS_CARD)
        right.pack(side="right", padx=14, pady=8)

        self.admin_badge = tk.Label(right, text="Admin: ...", font=("Segoe UI", 9, "bold"), bg="#E2E8F0", fg=self.TEXT, padx=8, pady=4)
        self.admin_badge.pack(anchor="e")

        btn_bar = tk.Frame(right, bg=self.GLASS_CARD)
        btn_bar.pack(anchor="e", pady=(6, 0))
        tk.Button(
            btn_bar,
            text="Launch COD Offline",
            bg=self.MINT,
            fg="white",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=12,
            pady=4,
            command=lambda: self._run_bg(self.launch_cod_offline),
        ).pack(side="left", padx=(0, 6))
        tk.Button(
            btn_bar,
            text=f"Join {self.cfg['server_name']}",
            bg="#5865F2",
            fg="white",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=4,
            command=self._open_server_invite,
        ).pack(side="left", padx=(0, 6))
        tk.Button(
            btn_bar,
            text="Elevate to Admin",
            bg="#E2E8F0",
            fg=self.TEXT,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=4,
            command=self._on_elevate,
        ).pack(side="left", padx=(0, 6))
        tk.Button(
            btn_bar,
            text="New Anime BG",
            bg=self.ACCENT_DEEP,
            fg="white",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=4,
            command=lambda: self._run_bg(self.fetch_and_show_internet_anime),
        ).pack(side="left")

        self.notebook = ttk.Notebook(self.shell)
        self.notebook.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        tab_setup = tk.Frame(self.notebook, bg=self.GLASS_PANEL)
        tab_github = tk.Frame(self.notebook, bg=self.GLASS_PANEL)
        tab_anime = tk.Frame(self.notebook, bg=self.GLASS_PANEL)
        tab_tutorials = tk.Frame(self.notebook, bg=self.GLASS_PANEL)
        tab_about = tk.Frame(self.notebook, bg=self.GLASS_PANEL)
        tab_roadmap = tk.Frame(self.notebook, bg=self.GLASS_PANEL)

        self.notebook.add(tab_setup, text="Setup & Launch")
        self.notebook.add(tab_github, text="GitHub Zip Download")
        self.notebook.add(tab_anime, text="Anime & Glass")
        self.notebook.add(tab_tutorials, text="Tutorials")
        self.notebook.add(tab_about, text="About & Credits")
        self.notebook.add(tab_roadmap, text="Roadmap (1.6)")

        self._build_setup_tab(tab_setup)
        self._build_github_tab(tab_github)
        self._build_anime_tab(tab_anime)
        self._build_text_tab(tab_tutorials, "Official Installation Tutorials", TUTORIAL_TEXT)
        self._build_about_tab(tab_about)
        self._build_text_tab(tab_roadmap, "Project Roadmap — Next Update (1.6)", ROADMAP_TEXT)

        bottom = tk.Frame(self.shell, bg=self.GLASS_CARD, highlightbackground=self.GLASS_EDGE, highlightthickness=1)
        bottom.pack(fill="both", expand=False, padx=12, pady=(0, 12))

        self.status_var = tk.StringVar(value="Idle ~ waiting for your command")
        tk.Label(bottom, textvariable=self.status_var, font=("Segoe UI", 9, "bold"), fg=self.TEXT, bg=self.GLASS_CARD).pack(anchor="w", padx=10, pady=(6, 3))

        self.bar_canvas = tk.Canvas(bottom, height=20, bg="#E2E8F0", highlightthickness=0)
        self.bar_canvas.pack(fill="x", padx=10, pady=(0, 6))
        self.bar_fill_id = self.bar_canvas.create_rectangle(0, 0, 0, 20, fill=self.ACCENT, outline="")
        self.bar_shine_id = self.bar_canvas.create_rectangle(0, 0, 60, 20, fill="#FFFFFF", stipple="gray50", outline="")

        self.log_box = scrolledtext.ScrolledText(bottom, height=7, bg="#F8FAFC", fg=self.TEXT, font=("Consolas", 9), relief="flat")
        self.log_box.pack(fill="both", expand=True, padx=10, pady=(0, 8))

    def _build_setup_tab(self, parent):
        paths_card = tk.Frame(parent, bg=self.GLASS_CARD, highlightbackground=self.GLASS_EDGE, highlightthickness=1)
        paths_card.pack(fill="x", padx=8, pady=8)

        self.steam_var = tk.StringVar(value=self.cfg["steam_dir"])
        self.install_var = tk.StringVar(value=self.cfg["install_base"])
        self.stage_var = tk.StringVar(value=self.cfg["stage_base"])

        self._path_row(paths_card, "Steam Folder:", self.steam_var, 0)
        self._path_row(paths_card, "Install Base:", self.install_var, 1)
        self._path_row(paths_card, "Staging Base:", self.stage_var, 2)

        hero = tk.Frame(parent, bg=self.GLASS_CARD, highlightbackground=self.ACCENT, highlightthickness=1)
        hero.pack(fill="x", padx=8, pady=(2, 6))
        tk.Button(
            hero,
            text="One-Click Install (Download, Extract & Merge All Files)",
            bg=self.ACCENT_DEEP,
            fg="white",
            relief="flat",
            font=("Segoe UI", 11, "bold"),
            padx=16,
            pady=11,
            command=lambda: self._run_bg(self.one_click_install_all),
        ).pack(fill="x", padx=10, pady=10)

        actions = tk.Frame(parent, bg=self.GLASS_PANEL)
        actions.pack(fill="x", padx=8, pady=4)

        btns = [
            ("1. Link Steam & Console", self.step1_steam),
            ("2. Toggle Depot Watch", self.toggle_depot_watch),
            ("3. Merge & Patch", self.step3_merge_and_patch),
            ("4. Driver Setup", self.step4_driver_setup),
            ("Copy Depot Cmds", self.copy_depot_cmds),
            ("Save Config", self.save_config),
        ]
        for idx, (label, cmd) in enumerate(btns):
            tk.Button(
                actions,
                text=label,
                bg=self.GLASS_CARD if idx < 4 else "#E2E8F0",
                fg=self.TEXT,
                relief="flat",
                font=("Segoe UI", 10, "bold"),
                padx=12,
                pady=8,
                command=cmd,
            ).grid(row=idx // 3, column=idx % 3, padx=6, pady=6, sticky="ew")
        for c in range(3):
            actions.columnconfigure(c, weight=1)

        links = tk.Frame(parent, bg=self.GLASS_CARD, highlightbackground=self.GLASS_EDGE, highlightthickness=1)
        links.pack(fill="x", padx=8, pady=6)
        tk.Button(links, text="Open Initial SRV Link", bg="#E2E8F0", fg=self.TEXT, relief="flat", padx=10, pady=6, command=lambda: os.startfile(self.cfg["url_init_srv"])).pack(side="left", padx=8, pady=8)
        tk.Button(links, text="Open Updated Lumen Link", bg="#E2E8F0", fg=self.TEXT, relief="flat", padx=10, pady=6, command=lambda: os.startfile(self.cfg["url_upd_srv"])).pack(side="left", padx=8, pady=8)

    def _build_github_tab(self, parent):
        card = tk.Frame(parent, bg=self.GLASS_CARD, highlightbackground=self.GLASS_EDGE, highlightthickness=1)
        card.pack(fill="x", padx=8, pady=10)

        tk.Label(card, text="GitHub Release / Direct Zip URL (Offline+ v1.5 bundle):", font=("Segoe UI", 10, "bold"), bg=self.GLASS_CARD, fg=self.TEXT).pack(anchor="w", padx=12, pady=(10, 2))
        self.url_var = tk.StringVar(value=self.cfg["github_zip_url"])
        tk.Entry(card, textvariable=self.url_var, font=("Consolas", 9), bg="#F8FAFC", fg=self.TEXT, insertbackground=self.ACCENT_DEEP).pack(fill="x", padx=12, pady=(0, 8))

        tk.Label(card, text="Optional Expected SHA-256 (leave blank to skip):", font=("Segoe UI", 9, "bold"), bg=self.GLASS_CARD, fg=self.TEXT).pack(anchor="w", padx=12, pady=(2, 2))
        self.sha_var = tk.StringVar(value=self.cfg["expected_sha256"])
        tk.Entry(card, textvariable=self.sha_var, font=("Consolas", 9), bg="#F8FAFC", fg=self.TEXT, insertbackground=self.ACCENT_DEEP).pack(fill="x", padx=12, pady=(0, 10))

        tk.Button(card, text="Download & Extract Zip", bg=self.ACCENT_DEEP, fg="white", relief="flat", font=("Segoe UI", 10, "bold"), padx=14, pady=9, command=lambda: self._run_bg(self.download_github_zip)).pack(anchor="w", padx=12, pady=(0, 12))

    def _build_anime_tab(self, parent):
        card = tk.Frame(parent, bg=self.GLASS_CARD, highlightbackground=self.GLASS_EDGE, highlightthickness=1)
        card.pack(fill="x", padx=8, pady=10)

        path_grid = tk.Frame(card, bg=self.GLASS_CARD)
        path_grid.pack(fill="x", padx=4, pady=(6, 0))

        self.banner_var = tk.StringVar(value=self.cfg["anime_banner_path"])
        self._path_row(path_grid, "Local BG Override:", self.banner_var, 0)

        fit_row = tk.Frame(card, bg=self.GLASS_CARD)
        fit_row.pack(fill="x", padx=12, pady=6)
        tk.Label(fit_row, text="Character / BG Fit Mode:", font=("Segoe UI", 9, "bold"), bg=self.GLASS_CARD, fg=self.TEXT).pack(side="left")
        self.fit_mode_var = tk.StringVar(value=self.cfg.get("bg_fit_mode", "fill"))
        for label, mode in [("Fill (Cover)", "fill"), ("Fit (Full Art)", "fit"), ("Stretch", "stretch")]:
            tk.Radiobutton(
                fit_row,
                text=label,
                variable=self.fit_mode_var,
                value=mode,
                bg=self.GLASS_CARD,
                fg=self.TEXT,
                selectcolor="#E2E8F0",
                activebackground=self.GLASS_CARD,
                activeforeground=self.ACCENT_DEEP,
                command=self._render_bg_image,
            ).pack(side="left", padx=10)

        tint_row = tk.Frame(card, bg=self.GLASS_CARD)
        tint_row.pack(fill="x", padx=12, pady=6)
        tk.Label(tint_row, text="Glass Tint Strength:", font=("Segoe UI", 9, "bold"), bg=self.GLASS_CARD, fg=self.TEXT).pack(side="left")
        self.tint_scale = tk.Scale(tint_row, from_=0.05, to=0.75, resolution=0.01, orient="horizontal", bg=self.GLASS_CARD, fg=self.ACCENT_DEEP, highlightthickness=0, command=lambda _v: self._render_bg_image())
        self.tint_scale.set(float(self.cfg.get("glass_tint_strength", 0.32)))
        self.tint_scale.pack(side="left", fill="x", expand=True, padx=10)

        btn_row = tk.Frame(card, bg=self.GLASS_CARD)
        btn_row.pack(anchor="w", padx=12, pady=8)
        tk.Button(btn_row, text="Apply BG & Save", bg=self.ACCENT_DEEP, fg="white", relief="flat", font=("Segoe UI", 10, "bold"), padx=12, pady=6, command=self._apply_banner).pack(side="left", padx=(0, 8))
        tk.Button(btn_row, text="Fetch Random Anime BG", bg="#E2E8F0", fg=self.TEXT, relief="flat", font=("Segoe UI", 10, "bold"), padx=12, pady=6, command=lambda: self._run_bg(self.fetch_and_show_internet_anime)).pack(side="left")

        mood_row = tk.Frame(card, bg=self.GLASS_CARD)
        mood_row.pack(anchor="w", padx=12, pady=(0, 12))
        for mood in self.MASCOTS:
            tk.Button(mood_row, text=mood, bg="#F1F5F9", fg=self.TEXT, relief="flat", command=lambda m=mood: self.mascot_lbl.config(text=m)).pack(side="left", padx=4)

    def _build_about_tab(self, parent):
        card = tk.Frame(parent, bg=self.GLASS_CARD, highlightbackground=self.GLASS_EDGE, highlightthickness=1)
        card.pack(fill="both", expand=True, padx=8, pady=8)

        top_bar = tk.Frame(card, bg=self.GLASS_CARD)
        top_bar.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(
            top_bar,
            text=f"{LAUNCHER_BYLINE}  •  Server: {self.cfg['server_name']} ({self.cfg['server_invite_url']})",
            font=("Segoe UI", 11, "bold"),
            bg=self.GLASS_CARD,
            fg=self.ACCENT_DEEP,
        ).pack(side="left")
        tk.Button(
            top_bar,
            text="Join Server",
            bg="#5865F2",
            fg="white",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=4,
            command=self._open_server_invite,
        ).pack(side="right", padx=(6, 0))
        tk.Button(
            top_bar,
            text="Copy Invite",
            bg="#E2E8F0",
            fg=self.TEXT,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=4,
            command=self._copy_server_invite,
        ).pack(side="right")

        box = scrolledtext.ScrolledText(card, wrap="word", font=("Segoe UI", 10), bg="#F8FAFC", fg=self.TEXT, relief="flat")
        box.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        box.insert("1.0", ABOUT_TEXT)
        box.config(state="disabled")

    def _build_text_tab(self, parent, title: str, content: str):
        card = tk.Frame(parent, bg=self.GLASS_CARD, highlightbackground=self.GLASS_EDGE, highlightthickness=1)
        card.pack(fill="both", expand=True, padx=8, pady=8)
        tk.Label(card, text=title, font=("Segoe UI", 12, "bold"), bg=self.GLASS_CARD, fg=self.ACCENT_DEEP).pack(anchor="w", padx=12, pady=(10, 4))
        box = scrolledtext.ScrolledText(card, wrap="word", font=("Segoe UI", 10), bg="#F8FAFC", fg=self.TEXT, relief="flat")
        box.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        box.insert("1.0", content)
        box.config(state="disabled")

    def _open_server_invite(self):
        invite = self.cfg.get("server_invite_url", SERVER_INVITE_URL)
        try:
            os.startfile(invite)
            self.log(f"Opened {self.cfg['server_name']} server invite: {invite}")
        except Exception as e:
            self.log(f"Could not open invite: {e}")

    def _copy_server_invite(self):
        invite = self.cfg.get("server_invite_url", SERVER_INVITE_URL)
        self.root.clipboard_clear()
        self.root.clipboard_append(invite)
        self.log(f"Copied {self.cfg['server_name']} invite: {invite}")

    def _path_row(self, parent, label: str, var: tk.StringVar, row: int):
        tk.Label(parent, text=label, font=("Segoe UI", 9, "bold"), bg=self.GLASS_CARD, fg=self.TEXT).grid(row=row, column=0, sticky="w", padx=10, pady=6)
        tk.Entry(parent, textvariable=var, font=("Consolas", 9), bg="#F8FAFC", fg=self.TEXT, insertbackground=self.ACCENT_DEEP).grid(row=row, column=1, sticky="ew", padx=6, pady=6)
        tk.Button(parent, text="Browse", bg="#E2E8F0", fg=self.TEXT, relief="flat", command=lambda v=var: self._browse(v)).grid(row=row, column=2, padx=8, pady=6)
        parent.columnconfigure(1, weight=1)

    def _browse(self, var: tk.StringVar):
        chosen = filedialog.askopenfilename(filetypes=[("Images", "*.png *.jpg *.jpeg *.gif")]) if var == self.banner_var else filedialog.askdirectory()
        if chosen:
            var.set(chosen)

    def _on_canvas_resize(self, _event):
        if self._resize_job is not None:
            self.root.after_cancel(self._resize_job)
        self._resize_job = self.root.after(90, self._render_bg_image)

    def _render_bg_image(self):
        if self.raw_bg_image is None:
            return
        try:
            from PIL import Image, ImageEnhance, ImageFilter, ImageTk
            w = max(200, self.bg_canvas.winfo_width())
            h = max(200, self.bg_canvas.winfo_height())
            mode = self.fit_mode_var.get() if hasattr(self, "fit_mode_var") else "fill"
            fitted = fit_image_to_box(self.raw_bg_image, w, h, mode)
            blurred = fitted.filter(ImageFilter.GaussianBlur(radius=3.5))
            tint = float(self.tint_scale.get()) if hasattr(self, "tint_scale") else 0.32
            # White glass frost overlay
            overlay = Image.new("RGBA", (w, h), (248, 250, 252, int(255 * tint)))
            composed = Image.alpha_composite(blurred.convert("RGBA"), overlay)
            composed = ImageEnhance.Brightness(composed).enhance(1.06)
            self.bg_photo_ref = ImageTk.PhotoImage(composed)
            self.bg_canvas.itemconfig(self.bg_canvas_img_id, image=self.bg_photo_ref)
        except Exception as e:
            self.log(f"Glass BG render skipped: {e}")

    def _load_bg_from_file(self, path_str: str) -> bool:
        if not path_str or not Path(path_str).exists():
            return False
        try:
            from PIL import Image
            self.raw_bg_image = Image.open(path_str)
            self.root.after(0, self._render_bg_image)
            return True
        except Exception as e:
            self.log(f"BG image error: {e}")
            return False

    def fetch_and_show_internet_anime(self):
        local_override = self.cfg.get("anime_banner_path", "")
        if local_override and self._load_bg_from_file(local_override):
            return
        img_url = fetch_random_anime_image_url(self.cfg.get("anime_api_urls", DEFAULT_CONFIG["anime_api_urls"]))
        if not img_url:
            return
        cache_dir = Path(os.environ.get("TEMP", ".")) / "azai_anime_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        ext = os.path.splitext(urllib.parse.urlparse(img_url).path)[1].lower() or ".png"
        if ext not in {".png", ".jpg", ".jpeg", ".gif"}:
            ext = ".png"
        cached_file = cache_dir / f"bg{ext}"
        try:
            req = urllib.request.Request(img_url, headers={"User-Agent": "COD-Warzone-Offline-Launcher-Azai/1.8"})
            with urllib.request.urlopen(req, timeout=15) as resp, cached_file.open("wb") as out:
                out.write(resp.read())
            if self._load_bg_from_file(str(cached_file)):
                self.log(f"Loaded anime background: {img_url}")
        except Exception:
            pass

    def _apply_banner(self):
        self.save_config()
        self._run_bg(self.fetch_and_show_internet_anime)

    def _on_tab_changed(self, _event):
        if self._tab_flash_job is not None:
            self.root.after_cancel(self._tab_flash_job)
        self.shell.config(highlightbackground="#FFFFFF")
        self._tab_flash_job = self.root.after(150, lambda: self.shell.config(highlightbackground=self.GLASS_EDGE))

    def _refresh_admin_badge(self):
        if is_admin():
            self.admin_badge.config(text="Admin: YES (๑•̀ㅂ•́)و✧", bg="#DCFCE7", fg="#166534")
        else:
            self.admin_badge.config(text="Admin: NO (Limited)", bg="#E2E8F0", fg=self.TEXT)

    def _on_elevate(self):
        if is_admin():
            messagebox.showinfo(APP_NAME, "Already running as Administrator!")
            return
        relaunch_as_admin(self.root)

    def _start_animations(self):
        glow_colors = ["#CBD5E1", "#F4A6CE", "#BAE6FD", "#FFFFFF", "#F4A6CE"]

        def _tick():
            self.anim_tick += 1
            if self.anim_tick % 6 == 0:
                self.mascot_lbl.config(text=self.MASCOTS[(self.anim_tick // 6) % len(self.MASCOTS)])
            self.glow_phase = (self.glow_phase + 0.08) % len(glow_colors)
            self.shell.config(highlightbackground=glow_colors[int(self.glow_phase)])
            w = max(1, self.bar_canvas.winfo_width())
            fill_w = int(w * (self.manual_progress / 100.0)) if not self.indeterminate_mode else int(w * 0.5)
            self.bar_canvas.coords(self.bar_fill_id, 0, 0, fill_w, 20)
            span = max(1, fill_w if fill_w > 60 else w)
            self.bar_pulse_pos += 16
            if self.bar_pulse_pos > span:
                self.bar_pulse_pos = -60
            self.bar_canvas.coords(self.bar_shine_id, self.bar_pulse_pos, 0, self.bar_pulse_pos + 60, 20)
            self.root.after(45, _tick)

        self.root.after(45, _tick)

    def log(self, msg: str):
        ts = time.strftime("%H:%M:%S")
        self.root.after(0, lambda: (self.log_box.insert("end", f"[{ts}] {msg}\n"), self.log_box.see("end")))

    def set_status(self, text: str, pct: float | None = None, indeterminate: bool = False):
        def _upd():
            self.status_var.set(text)
            self.indeterminate_mode = indeterminate
            if pct is not None:
                self.manual_progress = max(0.0, min(100.0, float(pct)))
        self.root.after(0, _upd)

    def _run_bg(self, fn):
        threading.Thread(target=fn, daemon=True).start()

    def copy_depot_cmds(self):
        self.root.clipboard_clear()
        self.root.clipboard_append("\n".join(DEPOT_COMMANDS))
        self.log("Copied all 4 Steam depot commands to clipboard!")

    def download_github_zip(self) -> Path | None:
        url = self.url_var.get().strip()
        if not url.startswith(("https://", "http://")):
            self.log("Please enter a valid zip URL.")
            return None
        stage_base = Path(self.stage_var.get().strip())
        patch_dir = stage_base / "_Azai_Patches" / "3_Offline_Plus"
        patch_dir.mkdir(parents=True, exist_ok=True)
        zip_path = patch_dir / "Warzone_Offline_Plus_v1.5.zip"

        self.set_status("Downloading Offline+ zip...", 0, indeterminate=True)
        self.log(f"Downloading: {url}")
        req = urllib.request.Request(url, headers={"User-Agent": "COD-Warzone-Offline-Launcher-Azai/1.8"})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp, zip_path.open("wb") as out:
                total = int(resp.headers.get("Content-Length") or 0)
                read = 0
                while True:
                    chunk = resp.read(1024 * 256)
                    if not chunk:
                        break
                    out.write(chunk)
                    read += len(chunk)
                    if total > 0:
                        self.set_status(f"Downloading... {read / (1024**2):.1f} / {total / (1024**2):.1f} MB", (read / total) * 100)
        except Exception as e:
            self.log(f"Download failed (URL may be expired; set a GitHub Release zip URL): {e}")
            self.set_status("Download failed", 0)
            return None

        expected = self.sha_var.get().strip().lower()
        if expected and sha256_file(zip_path) != expected:
            self.log("SHA-256 mismatch!")
            self.set_status("Checksum failed", 0)
            return None

        extract_dir = patch_dir / "_Extracted"
        shutil.rmtree(extract_dir, ignore_errors=True)
        safe_extract_archive(zip_path, extract_dir, self.log)
        self.set_status("Zip downloaded & extracted!", 100)
        return extract_dir

    def one_click_install_all(self):
        stage_base = Path(self.stage_var.get().strip())
        install_base = Path(self.install_var.get().strip())
        patch_root = stage_base / "_Azai_Patches"
        for sub in ("1_Initial_SRV", "2_Updated_BO7_Lumen", "3_Offline_Plus", "4_Optional_DDM"):
            (patch_root / sub).mkdir(parents=True, exist_ok=True)

        cod25_dir = install_base / "Call of Duty" / "cod25"
        cod25_dir.mkdir(parents=True, exist_ok=True)

        self._merge_depots_only(stage_base, install_base)

        srv_files = list((patch_root / "1_Initial_SRV").glob("*"))
        upd_files = list((patch_root / "2_Updated_BO7_Lumen").glob("*"))
        if not srv_files:
            self.log("1_Initial_SRV empty — opening Google Drive SRV link.")
            os.startfile(self.cfg["url_init_srv"])
        if not upd_files:
            self.log("2_Updated_BO7_Lumen empty — opening Gofile Lumen link.")
            os.startfile(self.cfg["url_upd_srv"])

        for sub in ("1_Initial_SRV", "2_Updated_BO7_Lumen", "4_Optional_DDM"):
            for arc in (patch_root / sub).iterdir():
                if arc.is_file():
                    tmp = patch_root / sub / f"_tmp_{arc.stem}"
                    shutil.rmtree(tmp, ignore_errors=True)
                    if safe_extract_archive(arc, tmp, self.log):
                        flatten_mod_bundle(tmp, cod25_dir, self.log)
                    shutil.rmtree(tmp, ignore_errors=True)

        extracted = self.download_github_zip()
        if extracted:
            flatten_mod_bundle(extracted, cod25_dir, self.log)
            install_bat = next(iter(extracted.rglob("INSTALL.bat")), None)
            if install_bat:
                shutil.copy2(install_bat, cod25_dir / "INSTALL.bat")
                self.log("Copied INSTALL.bat into cod25.")

        if is_admin():
            self._prepare_driver_only(install_base)
        else:
            self.log("Note: Click 'Elevate to Admin' before '4. Driver Setup' if Randgrid.sys needs loading.")

        self.set_status("One-Click Install complete! Click 'Launch COD Offline' to play.", 100)

    def step1_steam(self):
        if not is_admin():
            messagebox.showwarning(APP_NAME, "Please click 'Elevate to Admin' first for Steam junction linking.")
            return
        steam_dir = Path(self.steam_var.get().strip())
        stage_dir = Path(self.stage_var.get().strip()) / "_SteamStaging"
        stage_dir.mkdir(parents=True, exist_ok=True)
        steam_content = steam_dir / "steamapps" / "content"
        subprocess.run(["taskkill", "/F", "/IM", "steam.exe", "/T"], capture_output=True)
        time.sleep(2)
        steam_content.parent.mkdir(parents=True, exist_ok=True)
        if steam_content.is_symlink() or steam_content.exists():
            try:
                steam_content.rmdir()
            except Exception:
                pass
        if not steam_content.exists():
            subprocess.run(["cmd", "/c", "mklink", "/J", str(steam_content), str(stage_dir)], check=False)
        os.startfile(str(steam_dir / "steam.exe"))
        time.sleep(4)
        os.startfile("steam://open/console")
        self.copy_depot_cmds()
        self.log("Linked Steam content folder and opened Steam Console.")

    def toggle_depot_watch(self):
        self.monitoring_depots = not self.monitoring_depots
        if self.monitoring_depots:
            self.log("Started watching ~135 GB depot staging folder.")
            self._run_bg(self._watch_loop)
        else:
            self.log("Stopped depot watcher.")

    def _watch_loop(self):
        app_content = Path(self.stage_var.get().strip()) / "_SteamStaging" / "app_1938090"
        while self.monitoring_depots:
            total_bytes = sum(p.stat().st_size for p in app_content.rglob("*") if p.is_file()) if app_content.exists() else 0
            gb = total_bytes / (1024**3)
            pct = min(100.0, (gb / 135.0) * 100.0)
            self.set_status(f"Depot Staging: {gb:.2f} / ~135 GB ({pct:.1f}%)", pct)
            time.sleep(4)

    def _merge_depots_only(self, stage_base: Path, install_base: Path):
        app_content = stage_base / "_SteamStaging" / "app_1938090"
        game_root = install_base / "Call of Duty"
        if app_content.exists():
            game_root.mkdir(parents=True, exist_ok=True)
            for i, d in enumerate(DEPOT_DIRS, start=1):
                src = app_content / d
                if src.exists():
                    shutil.copytree(src, game_root, dirs_exist_ok=True)
                    self.log(f"Merged {d} -> {game_root}")
                self.set_status(f"Merging depots ({i}/4)", (i / 4) * 50)

    def step3_merge_and_patch(self):
        self._run_bg(self._merge_and_patch_worker)

    def _merge_and_patch_worker(self):
        stage_base = Path(self.stage_var.get().strip())
        install_base = Path(self.install_var.get().strip())
        cod25_dir = install_base / "Call of Duty" / "cod25"
        cod25_dir.mkdir(parents=True, exist_ok=True)
        self._merge_depots_only(stage_base, install_base)
        patch_root = stage_base / "_Azai_Patches"
        for sub in ("1_Initial_SRV", "2_Updated_BO7_Lumen", "3_Offline_Plus", "4_Optional_DDM"):
            folder = patch_root / sub
            if not folder.exists():
                continue
            for arc in folder.iterdir():
                if not arc.is_file():
                    continue
                tmp = folder / f"_tmp_{arc.stem}"
                shutil.rmtree(tmp, ignore_errors=True)
                if safe_extract_archive(arc, tmp, self.log):
                    flatten_mod_bundle(tmp, cod25_dir, self.log)
                shutil.rmtree(tmp, ignore_errors=True)
        self.set_status("Merge & patch complete (๑•̀ㅂ•́)و✧", 100)

    def _prepare_driver_only(self, install_base: Path) -> bool:
        found_sys = next(iter(install_base.rglob("Randgrid.sys")), None)
        drv = self.cfg["driver_name"]
        if not found_sys:
            self.log("Randgrid.sys not found yet.")
            return False
        sys_driver = Path(r"C:\Windows\System32\drivers\Randgrid.sys")
        shutil.copy2(found_sys, sys_driver)
        subprocess.run(["sc", "stop", "atvi-randgrid_sr"], capture_output=True)
        subprocess.run(["sc", "delete", "atvi-randgrid_sr"], capture_output=True)
        subprocess.run(["sc", "stop", drv], capture_output=True)
        subprocess.run(["sc", "delete", drv], capture_output=True)
        subprocess.run(["sc", "create", drv, "type=", "kernel", "binPath=", r"System32\drivers\Randgrid.sys"], capture_output=True)
        res = subprocess.run(["sc", "start", drv], capture_output=True, text=True)
        self.log(f"Driver start output: {(res.stdout + res.stderr).strip()}")
        return True

    def step4_driver_setup(self):
        if not is_admin():
            messagebox.showwarning(APP_NAME, "Driver setup requires Administrator privileges.")
            return
        self._run_bg(lambda: self._prepare_driver_only(Path(self.install_var.get().strip())))

    def launch_cod_offline(self):
        install_base = Path(self.install_var.get().strip())
        cod25_dir = install_base / "Call of Duty" / "cod25"
        exe = cod25_dir / "cod25-cod.exe"
        drv = self.cfg["driver_name"]
        if not exe.exists():
            self.log(f"Missing {exe} (base game depots / Lumen files still required).")
            return
        self.log(f"Launching {exe}...")
        subprocess.run([str(exe), self.cfg["launch_arg"]], cwd=str(cod25_dir))
        if is_admin():
            subprocess.run(["sc", "stop", drv], capture_output=True)


def main():
    root = tk.Tk()
    AnimeLauncherApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
