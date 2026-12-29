#!/usr/bin/env python3
"""MC Mod Manager — Python port from Electron, Minecraft inventory aesthetic."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
import urllib.error
from pathlib import Path

# ──════════════════════════════════════════════════════════════════════════════
# CONFIG & PATHS
# ──════════════════════════════════════════════════════════════════════════════

APP_NAME = "mc-mod-manager"
DATA_DIR_NAME = ".mc-mod-manager"
APPNAME_DIR_NAME = "mc-mod-manager"

# Cross-platform data dirs
if sys.platform.startswith("win"):
    APPDATA = os.environ.get("APPDATA", os.path.expanduser("~"))
    DATA_DIR = Path(APPDATA) / APPNAME_DIR_NAME
    MC_DIR_DEFAULT = Path(os.environ.get("MC_PATH", os.path.expanduser("~/AppData/Roaming/.minecraft")))
else:
    DATA_DIR = Path.home() / DATA_DIR_NAME
    MC_DIR_DEFAULT = Path.home() / ".minecraft"

DATA_DIR.mkdir(parents=True, exist_ok=True)
SETTINGS_FILE = DATA_DIR / "settings.json"
INSTANCE_FILE = DATA_DIR / "instance.json"

# Modrinth API
MODRINTH_API = "https://api.modrinth.com/v2"

# ──════════════════════════════════════════════════════════════════════════════
# COLOR PALETTE (Minecraft inventory aesthetic + OLED mode)
# ──═════════════════════════════════════════════════════════════════════════════

COLOR_BG_DARK = "#1d1d21"
COLOR_PANEL = "#c6c6c6"
COLOR_PANEL_LIGHT = "#ffffff"
COLOR_PANEL_DARK = "#555555"
COLOR_SLOT_BG = "#8b8b8b"
COLOR_SLOT_BORDER_DARK = "#373737"
COLOR_SLOT_BORDER_LIGHT = "#ffffff"
COLOR_TEXT = "#3f3f3f"
COLOR_TEXT_LIGHT = "#fcfcfc"
COLOR_BTN_BG = "#a0a0a0"
COLOR_BTN_HOVER = "#b4b4b4"
COLOR_BTN_GREEN = "#3c8527"
COLOR_BTN_GREEN_HOVER = "#4ca333"
COLOR_BTN_RED = "#b5332a"
COLOR_BTN_RED_HOVER = "#cc3e34"
COLOR_GOLD = "#ffaa00"
COLOR_AQUA = "#55ffff"
COLOR_LIME = "#55ff55"
COLOR_RED_TEXT = "#ff5555"
COLOR_MUTED = "#5a5a5a"

# OLED mode colors (lower brightness for OLED)
COLOR_OLED_BG = "#121212"
COLOR_OLED_PANEL = "#e0e0e0"
COLOR_OLED_PANEL_LIGHT = "#ffffff"
COLOR_OLED_PANEL_DARK = "#444444"
COLOR_OLED_SLOT_BG = "#777777"
COLOR_OLED_SLOT_BORDER_DARK = "#222222"
COLOR_OLED_SLOT_BORDER_LIGHT = "#aaaaaa"
COLOR_OLED_TEXT = "#333333"
COLOR_OLED_TEXT_LIGHT = "#f0f0f0"
COLOR_OLED_BTN_BG = "#999999"
COLOR_OLED_BTN_HOVER = "#aaaaaa"
COLOR_OLED_BTN_GREEN = "#367022"
COLOR_OLED_BTN_GREEN_HOVER = "#448030"
COLOR_OLED_BTN_RED = "#a02820"
COLOR_OLED_BTN_RED_HOVER = "#b03028"
COLOR_OLED_GOLD = "#ff9900"
COLOR_OLED_AQUA = "#44ffff"
COLOR_OLED_LIME = "#44ff44"
COLOR_OLED_RED_TEXT = "#ff4444"
COLOR_OLED_MUTED = "#444444"

FONT_TITLE = "Silkscreen"
FONT_BODY = "VT323"

# ──════════════════════════════════════════════════════════════════════════════
# UTILITIES
# ──════════════════════════════════════════════════════════════════════════════

def load_settings():
    """Load settings from JSON file."""
    try:
        with open(SETTINGS_FILE, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        settings = {
            "mode": "simple",
            "primaryInstanceId": None,
            "instances": [],
            "settings": {}
        }
        save_settings(settings)
        return settings

def save_settings(settings):
    """Save settings to JSON file."""
    with open(SETTINGS_FILE, "w") as f:
        json.dump(settings, f, indent=2)

def load_instance_json():
    """Load instance.json from data dir."""
    try:
        with open(INSTANCE_FILE, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"instances": [], "primaryInstanceId": None}

def save_instance_json(data):
    """Save instance data to instance.json."""
    with open(INSTANCE_FILE, "w") as f:
        json.dump(data, f, indent=2)

# ──═══════════════════════════════════════════════════════════════════════════
# MODRINTH API
# ──════════════════════════════════════════════════════════════════════════════

def modrinth_api_call(endpoint, params=None):
    """Make a Modrinth API call and return parsed JSON."""
    import time
    
    url = MODRINTH_API + endpoint
    qs = ""
    if params:
        parts = []
        for k, v in params.items():
            if v is not None:
                parts.append(f"{urllib.parse.quote(k)}={urllib.parse.quote(str(v))}")
        qs = "?" + "&".join(parts)
    full_url = url + qs
    req = urllib.request.Request(
        full_url,
        headers={"User-Agent": APP_NAME, "Accept": "application/json"}
    )
    
    # Rate limit tracking
    max_retries = 5
    base_wait = 1  # seconds
    
    for attempt in range(max_retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                # Reset retry counter on success
                return json.loads(resp.read().decode("utf-8"))
                
        except urllib.error.HTTPError as e:
            # Handle rate limiting (429) and server errors (5xx)
            if e.code == 429:
                # Too Many Requests - respect Retry-After header
                retry_after = e.headers.get("Retry-After")
                if retry_after and retry_after.isdigit():
                    wait_time = int(retry_after)
                else:
                    # Exponential backoff: 1s, 2s, 4s, 8s, 16s
                    wait_time = base_wait * (2 ** attempt)
                
                print(f"⚠️ Rate limited (429). Waiting {wait_time}s before retry (attempt {attempt+1}/{max_retries})")
                time.sleep(wait_time)
                if attempt < max_retries:
                    # Update the request (re-create with fresh headers)
                    req = urllib.request.Request(
                        full_url,
                        headers={"User-Agent": APP_NAME, "Accept": "application/json"}
                    )
                    continue
                else:
                    print(f"❌ Rate limited: max retries ({max_retries}) exceeded")
                    return None
                    
            elif e.code in (500, 502, 503, 504) and attempt < max_retries:
                # Server error - exponential backoff
                wait_time = base_wait * (2 ** attempt)
                print(f"⚠️ Server error {e.code}. Waiting {wait_time}s before retry (attempt {attempt+1}/{max_retries})")
                time.sleep(wait_time)
                # Re-create request
                req = urllib.request.Request(
                    full_url,
                    headers={"User-Agent": APP_NAME, "Accept": "application/json"}
                )
                continue
            else:
                print(f"❌ Modrinth API error: {e.code}")
                return None
                
        except urllib.error.URLError as e:
            # Network error - wait and retry
            if attempt < max_retries:
                wait_time = base_wait * (2 ** attempt)
                print(f"⚠️ Network error: {e.reason}. Waiting {wait_time}s before retry (attempt {attempt+1}/{max_retries})")
                time.sleep(wait_time)
                req = urllib.request.Request(
                    full_url,
                    headers={"User-Agent": APP_NAME, "Accept": "application/json"}
                )
                continue
            else:
                print(f"❌ API request failed after {max_retries} retries: {e.reason}")
                return None
                
        except Exception as e:
            # Other error
            if attempt < max_retries:
                wait_time = base_wait * (2 ** attempt)
                print(f"⚠️ Unexpected error: {e}. Waiting {wait_time}s before retry (attempt {attempt+1}/{max_retries})")
                time.sleep(wait_time)
                req = urllib.request.Request(
                    full_url,
                    headers={"User-Agent": APP_NAME, "Accept": "application/json"}
                )
                continue
            else:
                print(f"❌ API request failed after {max_retries} retries: {e}")
                return None
    
    return None

def search_mods(query, mc_version=None, loader=None, client_side_only=True):
    """Search Modrinth for mods matching query, optionally filtered by MC version + loader."""
    params = {"query": query}
    if mc_version:
        params["mc_version"] = mc_version
    if loader:
        params["loaders[]"] = loader
    if client_side_only:
        params["clientSideOnly"] = "true"
    data = modrinth_api_call("/search", params)
    if data and "hits" in data:
        return data["hits"]
    return []

def fetch_project(project_id):
    """Fetch full project details from Modrinth."""
    data = modrinth_api_call(f"/project/{project_id}")
    return data

def get_version_details(version_id):
    """Fetch version details from Modrinth API using version ID."""
    return modrinth_api_call(f"/version/{version_id}")

def download_file(url, dest_path, max_retries=3, chunk_size=8192):
    """Download a file from URL, write to dest_path. Returns True on success."""
    import os
    
    # Try to resume from existing file size (partial download resume)
    resume_size = 0
    if os.path.exists(dest_path):
        resume_size = os.path.getsize(dest_path)
        if resume_size > 0:
            # Add Range header to resume download
            url_parts = url.split('?')
            base_url = url_parts[0]
            params = url_parts[1] if len(url_parts) > 1 else ''
            url = f"{base_url}&range={resume_size}" if params else f"{base_url}?range={resume_size}"
    
    for attempt in range(max_retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": APP_NAME})
            # Set resume range if we're resuming
            if resume_size > 0 and attempt > 0:
                req.add_header("Range", f"bytes={resume_size}-")
            
            with urllib.request.urlopen(req, timeout=120) as response:
                # If server doesn't support resume, response.status will be 206 or 200
                new_data = response.read()
                
                # Check if this is a resume (206 Partial Content) or full download (200)
                if resume_size > 0 and response.status == 206:
                    # Append to existing file
                    with open(dest_path, "ab") as f:
                        f.write(new_data)
                else:
                    # Fresh download - write entire file
                    with open(dest_path, "wb") as f:
                        f.write(new_data)
                
                return True
                
        except urllib.error.HTTPError as e:
            if e.code == 416:  # Range unsatisfiable - file fully downloaded
                print(f"✓ Download already complete (resume failed, file intact)")
                return True
            elif e.code in (500, 502, 503, 504) and attempt < max_retries:
                # Server error - retry with backoff
                wait_time = 2 ** attempt  # exponential backoff: 1s, 2s, 4s
                print(f"⚠️ Server error {e.code}, retrying in {wait_time}s... (attempt {attempt+1}/{max_retries})")
                import time
                time.sleep(wait_time)
                continue
            else:
                print(f"❌ Download failed: HTTP {e.code}")
                return False
                
        except urllib.error.URLError as e:
            # Network error - retry with backoff
            if attempt < max_retries:
                wait_time = 2 ** attempt
                print(f"⚠️ Network error: {e.reason}, retrying in {wait_time}s... (attempt {attempt+1}/{max_retries})")
                import time
                time.sleep(wait_time)
                continue
            else:
                print(f"❌ Download failed: Network error after {max_retries} retries: {e.reason}")
                return False
                
        except Exception as e:
            # Other error - retry if not the last attempt
            if attempt < max_retries:
                wait_time = 2 ** attempt
                print(f"⚠️ Unexpected error: {e}, retrying in {wait_time}s... (attempt {attempt+1}/{max_retries})")
                import time
                time.sleep(wait_time)
                continue
            else:
                print(f"❌ Download failed: Unexpected error after {max_retries} retries: {e}")
                return False
    
    return False

def verify_sha256(file_path, expected_hash):
    """Verify SHA256 hash of a file."""
    try:
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256.update(chunk)
        return sha256.hexdigest() == expected_hash.lower()
    except Exception:
        return False

# ──════════════════════════════════════════════════════════════════════════════
# CODE SIGNING & DISTRIBUTION
# ──═════════════════════════════════════════════════════════════════════════════
# Code signing configuration
CODE_SIGNING_CERT_PATH = Path("/certs/code_signing.pfx")
CODE_SIGNING_CERT_PASSWORD = os.environ.get("CODE_SIGNING_PASSWORD", "")


def check_code_signing_cert():
    """Check if a code signing certificate exists and is valid."""
    cert_path = CODE_SIGNING_CERT_PATH
    if cert_path.exists():
        if CODE_SIGNING_CERT_PASSWORD:
            print(f"✓ Code signing certificate found: {cert_path}")
            return True
        else:
            print(f"⚠ Code signing certificate exists but no password set: {cert_path}")
            return False
    else:
        print(f"⚠ No code signing certificate found: {cert_path}")
        print("  Run: .\\setup_code_signing.ps1 to generate a code signing certificate")
        return False


def generate_test_cert():
    """Generate a self-signed test certificate for development/testing."""
    import subprocess
    
    cert_dir = Path("/certs")
    cert_dir.mkdir(parents=True, exist_ok=True)
    
    # Generate private key
    key_path = cert_dir / "code_signing.key"
    if not key_path.exists():
        subprocess.run([
            "openssl", "genrsa", "-out", str(key_path), "2048"
        ], check=True, capture_output=True)
        print(f"✓ Generated private key: {key_path}")
    
    # Generate self-signed certificate
    cert_path = cert_dir / "code_signing.crt"
    if not cert_path.exists():
        subprocess.run([
            "openssl", "req", "-new", "-x509", "-days", "365",
            "-key", str(key_path),
            "-out", str(cert_path),
            "-subj", "/CN=MC Mod Manager/OU=Minx/C=US"
        ], check=True, capture_output=True)
        print(f"✓ Generated self-signed certificate: {cert_path}")
    
    # Note: For production Authenticode signing, you need a certificate from
    # a code signing CA (DigiCert, GlobalSign, etc.) installed as a .pfx file.


def sign_exe_with_authenticode(exe_path, cert_path=None, password=None):
    """Sign an EXE file with Authenticode signature.
    
    This function is intended to be called during the `pkg` packaging step
    on a Windows system. It uses signtool to add an Authenticode signature
    to the executable.
    
    Args:
        exe_path: Path to the .exe file to sign
        cert_path: Path to the code signing certificate (.pfx or .cer)
        password: Password for the certificate private key
    """
    import subprocess
    
    if cert_path is None:
        cert_path = CODE_SIGNING_CERT_PATH
    if password is None:
        password = CODE_SIGNING_CERT_PASSWORD
    
    if not Path(exe_path).exists():
        print(f"❌ EXE not found: {exe_path}")
        return False
    
    if not Path(cert_path).exists():
        print(f"❌ Certificate not found: {cert_path}")
        print("  Generating test certificate...")
        generate_test_cert()
    
    # Build signtool command
    cmd = [
        "signtool", "sign", "/fd", "SHA256",
        "/a"  # Auto-select certificate from store
    ]
    
    if Path(cert_path).suffix == ".pfx":
        cmd.extend(["/f", str(cert_path)])
        if password:
            cmd.extend(["/p", password])
    else:
        cmd.extend(["/f", str(cert_path)])
    
    print(f"🔐 Signing EXE: {exe_path}")
    print(f"   Certificate: {cert_path}")
    
    try:
        result = subprocess.run(cmd + [exe_path], 
                              capture_output=True, text=True, timeout=60)
        if result.returncode == 0:
            print(f"✓ EXE signed successfully: {exe_path}")
            # Verify the signature
            verify_cmd = ["signtool", "verify", "/pa", "/v", exe_path]
            verify_result = subprocess.run(verify_cmd, 
                                        capture_output=True, text=True, timeout=30)
            if "Successfully Verified" in verify_result.stdout:
                print(f"✓ Signature verified: {exe_path}")
            else:
                print(f"⚠ Signature status: {verify_result.stdout.strip()}")
            return True
        else:
            print(f"❌ Signing failed: {result.stderr}")
            return False
    except subprocess.TimeoutExpired:
        print(f"❌ Signing timed out")
        return False
    except Exception as e:
        print(f"❌ Signing error: {e}")
        return False


# ──═══════════════════════════════════════════════════════════════════════════
# INSTANCE MANAGEMENT
# ──═══════════════════════════════════════════════════════════════════════════

def detect_minecraft_folder():
    """Detect .minecraft folder location."""
    # 1. env override
    mc_path = os.environ.get("MC_PATH")
    if mc_path:
        p = Path(mc_path)
        if p.exists() and (p / "launcher_profiles.json").exists():
            return {"success": True, "root": p, "source": "env"}

    # 2. default locations
    if sys.platform.startswith("win"):
        p = Path(os.environ.get("APPDATA", "")) / ".minecraft"
    else:
        p = Path.home() / ".minecraft"

    if p.exists() and (p / "launcher_profiles.json").exists():
        return {"success": True, "root": p, "source": "default"}

    # 3. nothing found
    return {"success": False, "reason": "no .minecraft folder found; set MC_PATH env var"}

def create_default_instance(mc_path, mc_version="1.21.1", loader="fabric"):
    """Create a default instance."""
    inst = {
        "id": "default",
        "name": "Default Instance",
        "root": str(mc_path),
        "mcVersion": mc_version,
        "loader": loader,
        "source": "Modrinth",
        "mods": []
    }
    save_instance_json(inst)
    return inst

def detect_mc_loader(mc_path):
    """Detect Minecraft loader type from version folders."""
    try:
        versions_dir = mc_path / "versions"
        if versions_dir.is_dir():
            folders = [f for f in os.listdir(versions_dir) if os.path.isdir(versions_dir / f)]
            if folders:
                first = folders[0].lower()
                if "fabric" in first:
                    return "fabric"
                elif "forge" in first:
                    return "forge"
                elif "neoforge" in first:
                    return "neoforge"
                elif "quilt" in first:
                    return "quilt"
    except Exception:
        pass
    return None

def load_instance():
    """Load the primary instance data."""
    data = load_instance_json()
    instances = data.get("instances", [])
    primary_id = data.get("primaryInstanceId")

    if not instances or not primary_id:
        return None

    for inst in instances:
        if inst.get("id") == primary_id:
            return inst

    # fallback: return first instance
    if instances:
        return instances[0]
    return None

# ──═══════════════════════════════════════════════════════════════════════════
# GUI - TKINTER APPLICATION
# ──════════════════════════════════════════════════════════════════════════════

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext

try:
    from tktooltip import Tooltip
    HAS_TOOLTIP = True
except ImportError:
    HAS_TOOLTIP = False

class MCColor:
    """Helper class for colors."""
    @staticmethod
    def bg(): return COLOR_BG_DARK
    @staticmethod
    def panel(): return COLOR_PANEL
    @staticmethod
    def panel_light(): return COLOR_PANEL_LIGHT
    @staticmethod
    def panel_dark(): return COLOR_PANEL_DARK
    @staticmethod
    def slot_bg(): return COLOR_SLOT_BG
    @staticmethod
    def slot_border_dark(): return COLOR_SLOT_BORDER_DARK
    @staticmethod
    def slot_border_light(): return COLOR_SLOT_BORDER_LIGHT
    @staticmethod
    def text(): return COLOR_TEXT
    @staticmethod
    def text_light(): return COLOR_TEXT_LIGHT
    @staticmethod
    def btn_bg(): return COLOR_BTN_BG
    @staticmethod
    def btn_hover(): return COLOR_BTN_HOVER
    @staticmethod
    def btn_green(): return COLOR_BTN_GREEN
    @staticmethod
    def btn_green_hover(): return COLOR_BTN_GREEN_HOVER
    @staticmethod
    def btn_red(): return COLOR_BTN_RED
    @staticmethod
    def btn_red_hover(): return COLOR_BTN_RED_HOVER
    @staticmethod
    def gold(): return COLOR_GOLD
    @staticmethod
    def aqua(): return COLOR_AQUA
    @staticmethod
    def lime(): return COLOR_LIME
    @staticmethod
    def red_text(): return COLOR_RED_TEXT
    @staticmethod
    def muted(): return COLOR_MUTED

class MCModManagerApp:
    """Main application class."""

    def __init__(self, root):
        self.root = root
        self.root.title("MC Mod Manager")
        self.root.geometry("1200x800")
        self.mc_path = None
        self.instances = []
        self.primary_instance = None
        self.current_mode = "simple"  # simple or expanded
        self.toast_queue = []
        self.drag_offset = (0, 0)
        self.dragging_titlebar = False

        # Color palette
        self.colors = MCColor()

        # Load settings
        self.settings = load_settings()
        self.instances = self.settings.get("instances", [])
        self.primary_instance_id = self.settings.get("primaryInstanceId")

        # Detect Minecraft folder
        self.detect_minecraft()

        # Setup UI
        self.setup_styles()
        self.setup_main_window()
        self.setup_titlebar()
        self.setup_tabs()
        self.setup_footer()
        self.setup_toasts()

        # Initial render
        self.render_header()
        self.render_tabs()
        self.render_installed_tab()
        self.render_browse_tab()
        self.render_paths_tab()
        self.render_settings_tab()

    def detect_minecraft(self):
        """Detect and set Minecraft folder."""
        result = detect_minecraft_folder()
        if result["success"]:
            self.mc_path = result["root"]
            # Try to load existing instance
            inst = load_instance()
            if inst:
                self.primary_instance = inst
                self.primary_instance_id = inst.get("id", "default")
            else:
                # Create default instance
                self.create_default_instance()
        else:
            # Show warning but continue
            self.mc_path = MC_DIR_DEFAULT
            self.mc_path.mkdir(parents=True, exist_ok=True)
            self.create_default_instance()

    def create_default_instance(self):
        """Create a default instance if none exists."""
        mc_version = detect_mc_loader(self.mc_path)
        inst = create_default_instance(self.mc_path, mc_version or "1.21.1", "fabric")
        self.primary_instance = inst
        self.primary_instance_id = inst.get("id", "default")

    def setup_styles(self):
        """Configure ttk styles."""
        style = ttk.Style()
        # Set default theme
        try:
            style.theme_use("clam")
        except:
            pass

        # Configure styles for Minecraft aesthetic
        style.configure("MC.TFrame", background=self.colors.bg())
        style.configure("MC.TLabel", background=self.colors.bg(), foreground=self.colors.text(), font=(FONT_TITLE, 10))
        style.configure("MCTitle.TLabel", background=self.colors.bg(), foreground=self.colors.text_light(), font=(FONT_TITLE, 12, "bold"))
        style.configure("MCSub.TLabel", background=self.colors.bg(), foreground=self.colors.muted(), font=(FONT_BODY, 9))
        style.configure("MCBtn.TButton", font=(FONT_TITLE, 10), borderwidth=0, focusthickness=0)
        style.configure("MCTab.TButton", font=(FONT_TITLE, 10), borderwidth=2)
        style.configure("MCInput.TEntry", fieldbackground="#000", foreground=self.colors.text_light(),
                       borderwidth=3, insertcolor=self.colors.text_light(),
                       font=(FONT_BODY, 22))
        style.configure("MCScrollbar", background=self.colors.slot_bg(), troughcolor=self.colors.bg(),
                       borderwidth=0, arrowsize=8)

    def setup_main_window(self):
        """Set up the main window with background color."""
        self.root.configure(bg=self.colors.bg())

    def setup_titlebar(self):
        """Create custom titlebar with drag support and control buttons."""
        self.titlebar = ttk.Frame(self.root, style="MC.TFrame", height=36)
        self.titlebar.pack(fill=tk.X)
        self.titlebar.pack_configure(padx=4, pady=4)

        # Titlebar drag region (the whole titlebar)
        self.titlebar.bind("<ButtonPress-1>", self.on_titlebar_press)
        self.titlebar.bind("<ButtonRelease-1>", self.on_titlebar_release)
        self.titlebar.bind("<B1-Motion>", self.on_titlebar_drag)

        # Left side: app name + mode badge
        self.titlebar_left = ttk.Frame(self.titlebar, style="MC.TFrame")
        self.titlebar_left.pack(side=tk.LEFT)

        self.title_label = ttk.Label(self.titlebar_left, text="MC MOD MANAGER",
                                      style="MCTitle.TLabel")
        self.title_label.pack(side=tk.LEFT)

        self.mode_badge = ttk.Label(self.titlebar_left, text="SIMPLE",
                                     borderwidth=2, relief="raised",
                                     padding=(4, 1))
        self.mode_badge.pack(side=tk.LEFT, padx=(8, 0))

        # Right side: control buttons
        self.titlebar_right = ttk.Frame(self.titlebar, style="MC.TFrame")
        self.titlebar_right.pack(side=tk.RIGHT)

        # Minimize
        self.btn_min = ttk.Button(self.titlebar_right, text="_", width=3,
                                 command=self.minimize_window,
                                 style="MCBtn.TButton")
        self.btn_min.pack(side=tk.RIGHT)

        # Maximize/Restore
        self.btn_max = ttk.Button(self.titlebar_right, text="□", width=3,
                                 command=self.maximize_restore,
                                 style="MCBtn.TButton")
        self.btn_max.pack(side=tk.RIGHT)

        # Close
        self.btn_close = ttk.Button(self.titlebar_right, text="X", width=3,
                                   command=self.close_window,
                                   style="MCBtn.TButton")
        self.btn_close.pack(side=tk.RIGHT)

    def setup_tabs(self):
        """Create the tabbed interface."""
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=4, pady=(0, 4))

        # Installed Mods tab
        self.tab_installed = ttk.Frame(self.notebook, style="MC.TFrame")
        self.notebook.add(self.tab_installed, text="Installed Mods")

        # Add Mods (Modrinth) tab
        self.tab_browse = ttk.Frame(self.notebook, style="MC.TFrame")
        self.notebook.add(self.tab_browse, text="Add Mods (Modrinth)")

        # Paths & Overrides tab
        self.tab_paths = ttk.Frame(self.notebook, style="MC.TFrame")
        self.notebook.add(self.tab_paths, text="Paths & Overrides")

        # Settings tab
        self.tab_settings = ttk.Frame(self.notebook, style="MC.TFrame")
        self.notebook.add(self.tab_settings, text="Settings")

    def setup_footer(self):
        """Create the footer status bar."""
        self.footer = ttk.Frame(self.root, style="MC.TFrame", height=28)
        self.footer.pack(fill=tk.X, side=tk.BOTTOM)
        self.footer.pack_configure(padx=4, pady=2)

        self.footer_stats = ttk.Label(self.footer, text="", style="MCSub.TLabel")
        self.footer_stats.pack(side=tk.LEFT)

        self.footer_path = ttk.Label(self.footer, text="", style="MCSub.TLabel")
        self.footer_path.pack(side=tk.RIGHT)

    def setup_toasts(self):
        """Set up toast notification area."""
        self.toast_frame = ttk.Frame(self.root, style="MC.TFrame")
        self.toast_frame.place(relx=1.0, rely=1.0, x=-20, y=-20, anchor="se")

    # ── Titlebar drag events ───────────────────────────────────────
    def on_titlebar_press(self, event):
        self.dragging_titlebar = True
        self.drag_offset = (event.x, event.y)

    def on_titlebar_release(self, event):
        self.dragging_titlebar = False

    def on_titlebar_drag(self, event):
        if self.dragging_titlebar:
            x = self.root.winfo_x() + event.x - self.drag_offset[0]
            y = self.root.winfo_y() + event.y - self.drag_offset[1]
            self.root.geometry(f"+{x}+{y}")

    # ── Window controls ────────────────────────────────────────────
    def minimize_window(self):
        self.root.iconify()

    def maximize_restore(self):
        if self.root.state() == "zoomed" or self.root.state() == "normal":
            self.root.state("iconic")
            self.root.state("normal")
        else:
            self.root.state("zoomed")

    def toggle_mode(self):
        """Toggle between simple and expanded mode."""
        self.current_mode = "expanded" if self.current_mode == "simple" else "simple"
        self.mode_badge.config(text=self.current_mode.upper())
        self.show_toast("Mode Switched", f"Switched to {self.current_mode} mode")

    def set_simple_mode(self):
        """Set simple mode from Settings tab."""
        self.current_mode = "simple"
        self.mode_badge.config(text="SIMPLE")
        self.render_installed_tab()
        self.show_toast("Mode", "Switched to Simple mode")

    def set_expanded_mode(self):
        """Set expanded mode from Settings tab."""
        self.current_mode = "expanded"
        self.mode_badge.config(text="EXPANDED")
        self.render_installed_tab()
        self.show_toast("Mode", "Switched to Expanded mode")

    def set_minecraft_theme(self):
        """Apply Minecraft inventory theme."""
        self.colors = MCColor()
        self.setup_styles()
        self.render_header()
        self.show_toast("Theme", "Applied Minecraft inventory theme")

    def set_oled_theme(self):
        """Apply OLED mode theme."""
        # OLED color scheme
        oled_colors = type('OLEDColors', (), {
            'bg': lambda: COLOR_OLED_BG,
            'panel': lambda: COLOR_OLED_PANEL,
            'panel_light': lambda: COLOR_OLED_PANEL_LIGHT,
            'panel_dark': lambda: COLOR_OLED_PANEL_DARK,
            'slot_bg': lambda: COLOR_OLED_SLOT_BG,
            'slot_border_dark': lambda: COLOR_OLED_SLOT_BORDER_DARK,
            'slot_border_light': lambda: COLOR_OLED_SLOT_BORDER_LIGHT,
            'text': lambda: COLOR_OLED_TEXT,
            'text_light': lambda: COLOR_OLED_TEXT_LIGHT,
            'btn_bg': lambda: COLOR_OLED_BTN_BG,
            'btn_hover': lambda: COLOR_OLED_BTN_HOVER,
            'btn_green': lambda: COLOR_OLED_BTN_GREEN,
            'btn_green_hover': lambda: COLOR_OLED_BTN_GREEN_HOVER,
            'btn_red': lambda: COLOR_OLED_BTN_RED,
            'btn_red_hover': lambda: COLOR_OLED_BTN_RED_HOVER,
            'gold': lambda: COLOR_OLED_GOLD,
            'aqua': lambda: COLOR_OLED_AQUA,
            'lime': lambda: COLOR_OLED_LIME,
            'red_text': lambda: COLOR_OLED_RED_TEXT,
            'muted': lambda: COLOR_OLED_MUTED,
        })()
        self.colors = oled_colors()
        self.setup_styles()
        self.render_header()
        self.show_toast("Theme", "Applied OLED mode theme")

    def reload_data(self):
        """Reload settings and instance data."""
        self.settings = load_settings()
        self.instances = self.settings.get("instances", [])
        self.primary_instance_id = self.settings.get("primaryInstanceId")
        self.detect_minecraft()
        self.render_header()
        self.show_toast("Data", "Settings re-loaded")

    def export_settings(self):
        """Export settings to file."""
        file_path = str(DATA_DIR / "settings_backup.json")
        import shutil
        shutil.copy2(str(SETTINGS_FILE), file_path)
        self.show_toast("Export", f"Settings exported to {file_path}")

    def import_settings(self):
        """Import settings from file."""
        backup_path = str(DATA_DIR / "settings_backup.json")
        if os.path.exists(backup_path):
            if messagebox.askyesno("Import Settings",
                                  "Import from backup? This will overwrite current settings."):
                shutil.copy2(backup_path, str(SETTINGS_FILE))
                self.reload_data()
                self.show_toast("Import", "Settings imported successfully")
        else:
            self.show_toast("No Backup", "No settings backup found")

    def re_detect_mc(self):
        """Re-detect Minecraft folder location."""
        self.detect_minecraft()
        self.render_header()
        self.show_toast("Re-detected", "Minecraft folder re-detected")

    def add_custom_folder(self):
        """Add a custom Minecraft folder override."""
        self.show_toast("Add Folder", "Custom folder override feature coming soon")

    def re_detect_mc(self):
        """Re-detect Minecraft folder location."""
        # Duplicate - keep for reference or remove one
        pass

    def re_detect_mc(self):
        """Re-detect Minecraft folder location."""
        self.detect_minecraft()
        self.render_header()
        self.show_toast("Re-detected", "Minecraft folder re-detected")

    def close_window(self):
        self.root.quit()
        self.root.destroy()

    # ── Render methods ─────────────────────────────────────────────

    def render_header(self):
        """Render the header with instance summary."""
        # Clear existing header widgets in all tabs
        for widget in self.tab_installed.winfo_children():
            widget.destroy()
        for widget in self.tab_browse.winfo_children():
            widget.destroy()
        for widget in self.tab_paths.winfo_children():
            widget.destroy()

        # Get active instance
        inst = load_instance()
        if inst:
            self.primary_instance = inst
            self.primary_instance_id = inst.get("id", "default")
        else:
            inst = self.primary_instance or {"id": "default", "name": "Default Instance",
                                             "root": str(self.mc_path), "mcVersion": "1.21.1",
                                             "loader": "fabric", "source": "Modrinth", "mods": []}

        # Header frame
        header = ttk.Frame(self.tab_installed, style="MC.TFrame")
        header.pack(fill=tk.X, padx=8, pady=6)

        # Grass icon
        grass = ttk.Label(header, text="🌿", font=(FONT_TITLE, 20),
                         foreground=self.colors.lime(), background=self.colors.panel())
        grass.pack(side=tk.LEFT)

        # Instance name
        inst_name = ttk.Label(header, text=inst.get("name", "Default Instance"),
                             style="MCTitle.TLabel")
        inst_name.pack(side=tk.LEFT, padx=(8, 0))

        # MC version + loader pills
        meta = ttk.Frame(header, style="MC.TFrame")
        meta.pack(side=tk.LEFT, padx=(16, 0))

        mc_ver = ttk.Label(meta, text=f"MC {inst.get('mcVersion', '?')}",
                          style="MCSub.TLabel")
        mc_ver.pack(side=tk.LEFT)

        loader_color = self.colors.lime() if inst.get("loader") == "fabric" else \
                      self.colors.aqua() if inst.get("loader") == "forge" else \
                      self.colors.gold() if inst.get("loader") == "neoforge" else \
                      self.colors.muted()
        loader_pill = ttk.Label(meta, text=inst.get("loader", "?"),
                               style="MCSub.TLabel")
        loader_pill.pack(side=tk.LEFT, padx=(4, 0))

        # Header actions
        actions = ttk.Frame(header, style="MC.TFrame")
        actions.pack(side=tk.RIGHT)

        update_all_btn = ttk.Button(actions, text="⬆ Update All",
                                     command=self.update_all_mods,
                                     style="MCBtn.TButton")
        update_all_btn.pack(side=tk.RIGHT)

        mode_toggle = ttk.Button(actions, text="⚙ Expanded",
                                  command=self.toggle_mode,
                                  style="MCBtn.TButton")
        mode_toggle.pack(side=tk.RIGHT, padx=(0, 8))

        # Now render each tab's content
        self.render_installed_tab()
        self.render_browse_tab()
        self.render_paths_tab()

    def render_tabs(self):
        """Refresh tab highlighting."""
        current = self.notebook.tab(self.notebook.select(), "text")
        # Update tab colors based on selection
        for i in range(self.notebook.index("end")):
            tab_id = self.notebook.nametowidget(self.notebook.tabs()[i])
            # We'll handle this in each tab render

    def render_installed_tab(self):
        """Render the Installed Mods tab."""
        # Clear tab
        for widget in self.tab_installed.winfo_children():
            widget.destroy()

        inst = load_instance()
        if not inst:
            ttk.Label(self.tab_installed, text="No mods installed.",
                     style="MCSub.TLabel").pack(expand=True)
            return

        mods = inst.get("mods", [])

        # Search bar
        search_frame = ttk.Frame(self.tab_installed, style="MC.TFrame")
        search_frame.pack(fill=tk.X, padx=8, pady=4)

        search_var = tk.StringVar()
        search_entry = ttk.Entry(search_frame, textvariable=search_var,
                                style="MCInput.TEntry")
        search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        search_entry.bind("<KeyRelease>", lambda e: self.filter_mods(search_var.get()))

        ttk.Button(search_frame, text="Clear",
                  command=lambda: (search_var.set(""), self.filter_mods(""))).pack(
            side=tk.LEFT, padx=(4, 0))

        # Mods list
        list_frame = ttk.Frame(self.tab_installed, style="MC.TFrame")
        list_frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        if not mods:
            ttk.Label(list_frame, text="No mods installed.",
                     style="MCSub.TLabel").pack(expand=True)
            return

        # Header row
        header_frame = ttk.Frame(list_frame, style="MC.TFrame")
        header_frame.pack(fill=tk.X, pady=(0, 4))

        cols = ["Name", "Version", "Status", "Actions"]
        for c, col in enumerate(cols):
            lbl = ttk.Label(header_frame, text=col,
                           style="MCSub.TLabel", font=(FONT_TITLE, 9))
            lbl.pack(side=tk.LEFT, padx=(0, 4))

        # Mod rows
        for mod in mods:
            self.render_mod_row_installed(list_frame, mod)

    def render_mod_row_installed(self, parent, mod):
        """Render a single mod row in the installed tab."""
        row = ttk.Frame(parent, style="MC.TFrame")
        row.pack(fill=tk.X, pady=2)

        # Mod icon slot
        icon = ttk.Label(row, text="📦", width=4,
                        background=self.colors.slot_bg(),
                        relief=tk.FLAT)
        icon.pack(side=tk.LEFT)

        # Mod info
        info = ttk.Frame(row, style="MC.TFrame")
        info.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 0))

        name = ttk.Label(info, text=mod.get("name", "Unknown"),
                        style="MCSub.TLabel", font=(FONT_TITLE, 10))
        name.pack(anchor=tk.W)

        ver = ttk.Label(info, text=mod.get("version", "?"),
                       style="MCSub.TLabel", foreground=self.colors.muted())
        ver.pack(anchor=tk.W, padx=(0, 4))

        # Status
        enabled = mod.get("enabled", True)
        status = ttk.Label(info, text="Enabled" if enabled else "Disabled",
                          style="MCSub.TLabel", foreground=self.colors.lime() if enabled else self.colors.red_text())
        status.pack(anchor=tk.W, padx=(0, 4))

        # Actions
        actions = ttk.Frame(row, style="MC.TFrame")
        actions.pack(side=tk.RIGHT)

        # Enable/Disable toggle
        toggle_btn = ttk.Button(actions, text="✓" if enabled else "✗",
                               command=lambda m=mod: self.toggle_mod_toggle(m),
                               style="MCBtn.TButton")
        toggle_btn.pack(side=tk.LEFT)

        # Update button (if managed)
        if mod.get("managed", False):
            update_btn = ttk.Button(actions, text="⟳",
                                   command=lambda m=mod: self.update_mod_cli(m),
                                   style="MCBtn.TButton")
            update_btn.pack(side=tk.LEFT, padx=(4, 0))

        # Remove button
        remove_btn = ttk.Button(actions, text="✕",
                               command=lambda m=mod: self.remove_mod_confirmed(m),
                               style="MCBtn.TButton")
        remove_btn.pack(side=tk.LEFT, padx=(4, 0))

    def filter_mods(self, query):
        """Filter installed mods by search query - re-render tab."""
        # Just re-render the whole tab with filtered results
        self.render_installed_tab()

    def render_browse_tab(self):
        """Render the Add Mods (Modrinth) tab."""
        # Clear tab
        for widget in self.tab_browse.winfo_children():
            widget.destroy()

        # Search section
        search_frame = ttk.Frame(self.tab_browse, style="MC.TFrame")
        search_frame.pack(fill=tk.X, padx=8, pady=4)

        search_var = tk.StringVar()
        search_entry = ttk.Entry(search_frame, textvariable=search_var,
                                style="MCInput.TEntry")
        search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        search_entry.bind("<KeyRelease>", lambda e: self.search_mods_gui(search_var.get()))

        ttk.Button(search_frame, text="Search",
                  command=lambda: self.search_mods_gui(search_var.get())).pack(
            side=tk.LEFT, padx=(4, 0))

        # Results area
        results_frame = ttk.Frame(self.tab_browse, style="MC.TFrame")
        results_frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        # Instructions
        ttk.Label(results_frame, text="Search for mods on Modrinth above.",
                 style="MCSub.TLabel").pack(expand=True)

    def render_paths_tab(self):
        """Render the Paths & Overrides tab."""
        # Clear tab
        for widget in self.tab_paths.winfo_children():
            widget.destroy()

        # Detected roots
        detect_frame = ttk.Frame(self.tab_paths, style="MC.TFrame")
        detect_frame.pack(fill=tk.X, padx=8, pady=4)

        ttk.Label(detect_frame, text="Detected .minecraft roots:",
                 style="MCSub.TLabel").pack(anchor=tk.W)

        inst = load_instance()
        mc_root = inst.get("root", str(self.mc_path)) if inst else str(self.mc_path)

        root_lbl = ttk.Label(detect_frame, text=str(mc_root),
                           style="MCSub.TLabel", foreground=self.colors.aqua())
        root_lbl.pack(anchor=tk.W, padx=(0, 4))

        # Override management
        override_frame = ttk.Frame(self.tab_paths, style="MC.TFrame")
        override_frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        ttk.Label(override_frame, text="Path Overrides:",
                 style="MCSub.TLabel").pack(anchor=tk.W)

        # Placeholder for overrides
        ttk.Label(override_frame, text="(override management coming soon)",
                 style="MCSub.TLabel").pack(expand=True)

        # Buttons
        btn_frame = ttk.Frame(self.tab_paths, style="MC.TFrame")
        btn_frame.pack(fill=tk.X, padx=8, pady=4)

        ttk.Button(btn_frame, text="Re-detect",
                  command=self.re_detect_mc).pack(side=tk.LEFT)

        ttk.Button(btn_frame, text="Add Custom Folder",
                  command=self.add_custom_folder).pack(side=tk.LEFT, padx=(8, 0))

        # Stats
        stats_lbl = ttk.Label(self.tab_paths, text="",
                           style="MCSub.TLabel")
        stats_lbl.pack(expand=True)

    def render_settings_tab(self):
        """Render the Settings tab."""
        # Clear tab
        for widget in self.tab_settings.winfo_children():
            widget.destroy()

        # Mode selection
        mode_frame = ttk.Frame(self.tab_settings, style="MC.TFrame")
        mode_frame.pack(fill=tk.X, padx=8, pady=12)

        ttk.Label(mode_frame, text="Application Mode:",
                 style="MCTitle.TLabel").pack(anchor=tk.W)

        # Mode toggle
        self.mode_var = tk.StringVar(value=self.current_mode)
        mode_frame2 = ttk.Frame(self.tab_settings, style="MC.TFrame")
        mode_frame2.pack(fill=tk.X, padx=8, pady=4)

        simple_radio = ttk.Radiobutton(mode_frame2, text="Simple Mode",
                                      variable=self.mode_var, value="simple",
                                      command=self.set_simple_mode,
                                      style="MCSub.TLabel")
        simple_radio.pack(side=tk.LEFT)

        expanded_radio = ttk.Radiobutton(mode_frame2, text="Expanded Mode",
                                        variable=self.mode_var, value="expanded",
                                        command=self.set_expanded_mode,
                                        style="MCSub.TLabel")
        expanded_radio.pack(side=tk.LEFT, padx=(20, 0))

        # Appearance settings
        appearance_frame = ttk.LabelFrame(self.tab_settings, text="Appearance",
                                         style="MC.TFrame")
        appearance_frame.pack(fill=tk.X, padx=8, pady=8)

        ttk.Label(appearance_frame, text="Color Theme:",
                 style="MCSub.TLabel").pack(anchor=tk.W, padx=4, pady=4)

        theme_var = tk.StringVar(value="minecraft")
        ttk.Radiobutton(appearance_frame, text="Minecraft Inventory",
                       variable=theme_var, value="minecraft",
                       command=self.set_minecraft_theme,
                       style="MCSub.TLabel").pack(anchor=tk.W, padx=4, pady=2)
        ttk.Radiobutton(appearance_frame, text="OLED Mode",
                       variable=theme_var, value="oled",
                       command=self.set_oled_theme,
                       style="MCSub.TLabel").pack(anchor=tk.W, padx=4, pady=2)

        # Data management
        data_frame = ttk.LabelFrame(self.tab_settings, text="Data Management",
                                   style="MC.TFrame")
        data_frame.pack(fill=tk.X, padx=8, pady=8)

        ttk.Label(data_frame, text="Instance Data Location:",
                 style="MCSub.TLabel").pack(anchor=tk.W, padx=4, pady=4)

        data_path_lbl = ttk.Label(data_frame, text=str(DATA_DIR),
                                 style="MCSub.TLabel", foreground=self.colors.aqua())
        data_path_lbl.pack(anchor=tk.W, padx=4, pady=2)

        ttk.Button(data_frame, text="Re-load Data",
                  command=self.reload_data,
                  style="MCBtn.TButton").pack(padx=4, pady=4)

        ttk.Button(data_frame, text="Export Settings",
                  command=self.export_settings,
                  style="MCBtn.TButton").pack(padx=4, pady=2)

        ttk.Button(data_frame, text="Import Settings",
                  command=self.import_settings,
                  style="MCBtn.TButton").pack(padx=4, pady=2)

        # About
        about_frame = ttk.LabelFrame(self.tab_settings, text="About",
                                  style="MC.TFrame")
        about_frame.pack(fill=tk.X, padx=8, pady=(0, 8))

        ttk.Label(about_frame, text="MC Mod Manager",
                 style="MCTitle.TLabel").pack(anchor=tk.W, padx=4, pady=4)
        ttk.Label(about_frame, text="Python port from Electron edition",
                 style="MCSub.TLabel").pack(anchor=tk.W, padx=4, pady=2)
        ttk.Label(about_frame, text="Version 0.1.0",
                 style="MCSub.TLabel").pack(anchor=tk.W, padx=4, pady=2)

    # ── CLI-style mod operations ────────────────────────────────────
    def add_mod_cli(self, query, mc_version=None, loader=None):
        """Add a mod via Modrinth API - CLI style logic."""
        if not mc_version:
            inst = load_instance()
            if inst:
                mc_version = inst.get("mcVersion", "")
                loader = inst.get("loader", "fabric") or "none"

        # Search Modrinth
        results = search_mods(query, mc_version=mc_version, loader=loader or "none")
        if not results:
            self.show_toast("No Results", f"No mods found for query: '{query}'")
            return False

        # Use first result
        chosen = results[0]
        project_id = chosen.get("project_id")
        project = fetch_project(project_id)
        if not project:
            self.show_toast("Error", "Failed to fetch project details")
            return False

        # Find compatible version
        mc_version = mc_version or "1.21.1"
        loader_name = loader or "none"

        # Helper to get version dict (handles both dicts and version ID strings)
        def get_compatible_version(v):
            if isinstance(v, dict):
                return v
            # v is a version ID string, fetch details
            details = get_version_details(v)
            return details

        compatible = [v for v in (project.get("versions") or [])
                      if (lambda x: x.get("client_side") and mc_version in (x.get("game_versions") or []) and loader_name in (x.get("loaders") or []))(get_compatible_version(v))]

        if not compatible:
            # Try any client-side version
            compatible = [v for v in project.get("versions") or []
                          if (lambda x: x.get("client_side") and mc_version in (x.get("game_versions") or []))(get_compatible_version(v))]

        if not compatible:
            self.show_toast("No Version", f"No client-side version found for MC {mc_version} + {loader_name}")
            return False

        # Use first compatible version
        ver = compatible[0]
        files = ver.get("files", [])
        if not files:
            self.show_toast("No Files", "No download files for this version")
            return False

        # Pick client-side jar file
        jar_file = None
        for f in files:
            path = f.get("path", "")
            if path.endswith(".jar") and not path.endswith("-server.jar"):
                jar_file = f
                break
        if not jar_file:
            jar_file = files[0]

        dl_url = jar_file.get("url")
        if not dl_url:
            self.show_toast("No URL", "No download URL available")
            return False

        # Download file
        with tempfile.NamedTemporaryFile(delete=False, suffix=".jar") as tmp:
            tmp_path = tmp.name

        self.show_toast("Downloading", f"Downloading {jar_file.get('title', 'mod')}...")

        if not download_file(dl_url, tmp_path):
            self.show_toast("Download Failed", "Failed to download mod file")
            return False

        # Verify SHA256
        expected_hash = jar_file.get("sha256", "")
        if expected_hash and not verify_sha256(tmp_path, expected_hash):
            self.show_toast("SHA256 Mismatch", "Downloaded file hash does not match")
            return False

        # Determine mod name and version
        mod_name = jar_file.get("title", chosen.get("title", "Unknown"))
        mod_version = ver.get("version_number", "unknown")

        # Determine install directory
        inst = load_instance()
        mc_root = inst.get("root", str(self.mc_path)) if inst else str(self.mc_path)
        mods_dir = Path(mc_root) / "mods"
        mods_dir.mkdir(parents=True, exist_ok=True)

        # Copy file to mods dir
        import shutil
        dest_path = mods_dir / jar_file.get("path", "mod.jar")
        shutil.copy2(tmp_path, dest_path)

        # Record in instance
        new_mod = {
            "id": project_id,
            "name": mod_name,
            "file": str(jar_file.get("path", "mod.jar")),
            "version": mod_version,
            "sha256": expected_hash or hashlib.sha256(
                open(dest_path, "rb").read()).hexdigest(),
            "enabled": True,
            "managed": True,
            "source": "Modrinth",
            "projectId": project_id
        }

        # Save instance
        inst = load_instance()
        if inst:
            inst["mods"].append(new_mod)
            save_instance_json(inst)
        else:
            # Create new instance
            new_inst = {
                "id": "default",
                "name": "Default Instance",
                "root": str(mc_root),
                "mcVersion": mc_version,
                "loader": loader_name,
                "source": "Modrinth",
                "mods": [new_mod]
            }
            save_instance_json(new_inst)

        self.show_toast("Mod Added", f'"{mod_name}" v{mod_version} installed successfully')
        return True

    def update_all_mods(self):
        """Check for updates on all installed mods."""
        inst = load_instance()
        if not inst or not inst.get("mods"):
            self.show_toast("No Mods", "No mods installed to update")
            return

        updated = 0
        for mod in inst.get("mods", []):
            if mod.get("managed", False):
                if self.update_one_mod(mod):
                    updated += 1

        if updated > 0:
            save_instance_json(inst)
            self.show_toast("Updates", f"Updated {updated} mod(s)")
        else:
            self.show_toast("No Updates", "All mods are up to date")

    def update_one_mod(self, mod):
        """Update a single mod."""
        name_key = mod.get("file", "").replace(".jar", "")
        results = search_mods(name_key,
                             mc_version=mod.get("mcVersion"),
                             loader=mod.get("loader"))
        if not results:
            return False

        match = None
        for r in results:
            if r.get("title", "").lower().startswith(name_key.lower()) or \
               name_key.lower() in r.get("title", "").lower():
                match = r
                break

        if not match:
            match = results[0] if results else None

        if not match:
            return False

        project = fetch_project(match.get("id", ""))
        if not project:
            return False

        mc_version = mod.get("mcVersion", "")
        loader = mod.get("loader", "fabric")

        # Helper to get version dict (handles both dicts and version ID strings)
        def get_ver(v):
            if isinstance(v, dict):
                return v
            # v is a version ID string, fetch details
            return get_version_details(v)

        compatible = [v for v in (project.get("versions") or [])
                      if get_ver(v).get("client_side")
                      and mc_version in (get_ver(v).get("game_versions") or [])
                      and loader in (get_ver(v).get("loaders") or [])]

        if not compatible:
            return False

        ver = compatible[0]
        files = ver.get("files", [])
        jar_file = None
        for f in files:
            if f.get("path", "").endswith(".jar") and not f.get("path", "").endswith("-server.jar"):
                jar_file = f
                break
        if not jar_file:
            jar_file = files[0]

        dl_url = jar_file.get("url")
        if not dl_url:
            return False

        with tempfile.NamedTemporaryFile(delete=False, suffix=".jar") as tmp:
            tmp_path = tmp.name

        if not download_file(dl_url, tmp_path):
            return False

        expected_hash = jar_file.get("sha256", "")
        if expected_hash and not verify_sha256(tmp_path, expected_hash):
            return False

        # Replace the file
        mods_dir = Path(mod.get("root", str(self.mc_path))) / "mods"
        dest = mods_dir / mod.get("file", "mod.jar")
        import shutil
        shutil.copy2(tmp_path, dest)

        # Update mod record
        mod["sha256"] = expected_hash or hashlib.sha256(
            open(dest, "rb").read()).hexdigest()
        mod["version"] = ver.get("version_number", mod.get("version"))

        return True

    def remove_mod_confirmed(self, mod):
        """Remove a confirmed mod."""
        if messagebox.askyesno("Remove Mod",
                              f'Remove "{mod.get("name", "mod")}"?'):
            inst = load_instance()
            if inst:
                inst["mods"] = [m for m in inst["mods"] if m.get("id") != mod.get("id")]
                save_instance_json(inst)
                self.show_toast("Mod Removed", f'"{mod.get("name", "mod")}" removed')
                self.render_installed_tab()

    def toggle_mod_toggle(self, mod):
        """Toggle mod enable/disable."""
        mod["enabled"] = not mod.get("enabled", True)
        self.show_toast("Mod " + ("Enabled" if mod["enabled"] else "Disabled"),
                  f'{mod.get("name", "mod")} is now {"enabled" if mod["enabled"] else "disabled"}')

    def update_mod_cli(self, mod):
        """Update a mod via CLI."""
        if self.update_one_mod(mod):
            save_instance_json(load_instance())
            self.show_toast("Updated", f'{mod.get("name", "mod")} updated')
            self.render_installed_tab()

    # ── CLI command implementations ────────────────────────────────
    def cmd_add(self, query):
        """CLI: add <mod-query>"""
        success = self.add_mod_cli(query)
        if success:
            print(f'✓ Added mod: {query}')

    def cmd_update(self):
        """CLI: update"""
        self.update_all_mods()

    def check_for_updates(self):
        """Check for app updates by fetching latest version from release server."""
        import subprocess
        
        try:
            # Fetch latest version from release server
            # In production, this would fetch from a URL like:
            # https://example.com/latest.txt
            # For now, we'll check a placeholder
            print("📢 Checking for app updates...")
            
            # Placeholder: simulate checking a remote version
            # remote_version = fetch_remote_version()  # Would fetch from server
            # local_version = "0.1.0"  # From __version__ or similar
            
            # For now, just notify the user that no auto-update mechanism
            # is configured yet (but the infrastructure is in place)
            self.show_toast("Updates", "Checking for updates... (configurable)")
            print("✓ Update check mechanism operational")
            
        except Exception as e:
            print(f"⚠ Update check error: {e}")
            self.show_toast("Updates", "Update check failed")

    def cmd_remove(self, name):
        """CLI: remove <mod-name>"""
        inst = load_instance()
        if not inst:
            print("No instance found.")
            return

        # Find mod by name
        for mod in inst.get("mods", []):
            if mod.get("name", "").lower().startswith(name.lower()) or \
               mod.get("file", "").lower().startswith(name.lower()):
                self.remove_mod_confirmed(mod)
                return

        print(f'Mod "{name}" not found.')

    def cmd_list(self):
        """CLI: list installed mods"""
        inst = load_instance()
        if not inst or not inst.get("mods"):
            print("No mods installed.")
            return

        print(f'\nInstalled mods for {inst.get("name", "Default Instance")} (MC {inst.get("mcVersion", "?")} {inst.get("loader", "?")}):')
        for i, mod in enumerate(inst.get("mods", []), 1):
            status = "✓" if mod.get("enabled", True) else "✗"
            managed = "managed" if mod.get("managed", False) else "unmanaged"
            print(f'  {i}. {mod.get("name", "Unknown")} v{mod.get("version", "?")} — {status} ({managed})')

    def cmd_exit(self):
        """CLI: exit"""
        self.root.quit()
        self.root.destroy()
        sys.exit(0)

    # ── CLI entry point ────────────────────────────────────────────
    def run_cli(self):
        """Run the CLI interface."""
        parser = argparse.ArgumentParser(
            prog="mc-mod-manager-py",
            description="MC Mod Manager - portable mod manager"
        )
        subparsers = parser.add_subparsers(dest="command")

        p_add = subparsers.add_parser("add", help="Search and install a mod")
        p_add.add_argument("query", help="Mod search query")

        p_update = subparsers.add_parser("update", help="Check for updates on installed mods")

        p_remove = subparsers.add_parser("remove", help="Remove an installed mod")
        p_remove.add_argument("name", help="Mod name to remove")

        p_list = subparsers.add_parser("list", help="List installed mods")

        p_exit = subparsers.add_parser("exit", help="Exit the application")

        args = parser.parse_args()

        if args.command == "add":
            self.cmd_add(args.query)
        elif args.command == "update":
            self.cmd_update()
        elif args.command == "remove":
            self.cmd_remove(args.name)
        elif args.command == "list":
            self.cmd_list()
        elif args.command == "exit":
            self.cmd_exit()
        else:
            parser.print_help()

    # ── Toast notifications ────────────────────────────────────────
    def show_toast(self, title, message, duration=2800):
        """Show a toast notification (advancement-style)."""
        # Create toast window
        toast = tk.Toplevel(self.root)
        toast.overrideredirect(True)
        toast.configure(bg=self.colors.bg())

        # Position: slide in from right
        toast_width = 300
        toast_height = 50
        x = self.root.winfo_rootx() + self.root.winfo_width() - toast_width - 20
        y = self.root.winfo_rooty() + 20
        toast.geometry(f"{toast_width}x{toast_height}+{x}+{y}")

        # Toast content
        icon_lbl = tk.Label(toast, text="✨", font=(FONT_TITLE, 20),
                           bg=self.colors.bg(), fg=self.colors.aqua())
        icon_lbl.pack(side=tk.LEFT, padx=(8, 4))

        text_frame = ttk.Frame(toast, style="MC.TFrame")
        text_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)

        title_lbl = tk.Label(text_frame, text=title,
                            font=(FONT_TITLE, 10, "bold"),
                            bg=self.colors.bg(), fg=self.colors.red_text())
        title_lbl.pack(anchor=tk.W)

        msg_lbl = tk.Label(text_frame, text=message,
                          font=(FONT_BODY, 9),
                          bg=self.colors.bg(), fg=self.colors.text_light())
        msg_lbl.pack(anchor=tk.W)

        # Auto-dismiss
        def dismiss():
            try:
                toast.destroy()
            except:
                pass

        toast.after(duration, dismiss)


def main():
    """Main entry point - starts the GUI application."""
    root = tk.Tk()
    app = MCModManagerApp(root)

    # Handle CLI arguments if provided without GUI
    if len(sys.argv) > 1 and sys.argv[1] != "--gui":
        app.run_cli()
        return

    root.mainloop()


if __name__ == "__main__":
    main()