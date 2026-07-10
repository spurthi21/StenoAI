"""
StenoAI — Full Streamlit Application
app.py  (place in project root)

Run:  streamlit run app.py
Deps: pip install streamlit PyPDF2 fpdf2 SpeechRecognition pyaudio
      PyPDF2 python-docx fpdf SpeechRecognition pyaudio
"""

import streamlit as st
import hashlib
import secrets
import sqlite3
import re
import io
import datetime
import sys
import os

# ── add models/ to path ──────────────────────────────────
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "models"))
sys.path.insert(0, os.path.dirname(__file__))

try:
    from steno_engine import StenoEngine
except ImportError:
    from steno_engine_1500 import StenoEngine

# ── SQLite database path ─────────────────────────────────
DB_PATH = os.path.join(os.path.dirname(__file__), "stenoai.db")
DB_AVAILABLE = True   # SQLite always available — no setup needed

# ── SQLite helpers ────────────────────────────────────────
def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def _init_db():
    conn = _get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id       INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email    TEXT DEFAULT '',
            password TEXT NOT NULL,
            role     TEXT DEFAULT 'user',
            created  TEXT
        );
        CREATE TABLE IF NOT EXISTS history (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER,
            input_text TEXT,
            steno_out  TEXT,
            system     TEXT,
            source     TEXT,
            created    TEXT
        );
        CREATE TABLE IF NOT EXISTS dictionary (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            word    TEXT,
            steno   TEXT,
            system  TEXT,
            tag     TEXT DEFAULT 'general'
        );
    """)
    conn.commit(); conn.close()

def save_history(user_id, input_text, steno_out, system, source="text"):
    try:
        conn = _get_conn()
        conn.execute(
            "INSERT INTO history (user_id,input_text,steno_out,system,source,created) VALUES (?,?,?,?,?,?)",
            (user_id, str(input_text)[:500], str(steno_out)[:500], system, source,
             datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )
        conn.commit(); conn.close()
    except Exception:
        pass

def get_history(user_id, search=""):
    try:
        conn = _get_conn()
        if search:
            rows = conn.execute(
                "SELECT * FROM history WHERE user_id=? AND input_text LIKE ? ORDER BY id DESC LIMIT 100",
                (user_id, f"%{search}%")
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM history WHERE user_id=? ORDER BY id DESC LIMIT 100",
                (user_id,)
            ).fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception:
        return []

_init_db()

try:
    import speech_recognition as sr
    SR_AVAILABLE = True
except Exception:
    SR_AVAILABLE = False

try:
    from fpdf import FPDF
    PDF_AVAILABLE = True
except Exception:
    PDF_AVAILABLE = False


# ════════════════════════════════════════════════════════
# PAGE CONFIG
# ════════════════════════════════════════════════════════
st.set_page_config(
    page_title="StenoAI",
    page_icon="✍️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ════════════════════════════════════════════════════════
# CUSTOM CSS
# ════════════════════════════════════════════════════════
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=DM+Sans:wght@300;400;500;600&display=swap');

:root {
    --bg:       #0d0f14;
    --surface:  #161921;
    --card:     #1d2130;
    --border:   #2a3045;
    --teal:     #00d4b4;
    --teal-dim: #00a68e;
    --gold:     #f5c542;
    --muted:    #7a849a;
    --text:     #e8eaf0;
    --danger:   #ff4f64;
    --success:  #3ddc97;
    --mono:     'Space Mono', monospace;
    --sans:     'DM Sans', sans-serif;
}

html, body, [class*="css"] {
    font-family: var(--sans) !important;
    background-color: var(--bg) !important;
    color: var(--text) !important;
}

#MainMenu, footer { visibility: hidden; }
.block-container { padding-top: 4rem !important; }

[data-testid="stSidebar"] {
    background: var(--surface) !important;
    border-right: 1px solid var(--border) !important;
}
[data-testid="stSidebar"] * { color: var(--text) !important; }

textarea, input[type="text"], input[type="password"] {
    background: var(--card) !important;
    border: 1px solid var(--border) !important;
    color: var(--text) !important;
    border-radius: 8px !important;
    font-family: var(--sans) !important;
}
textarea:focus, input:focus {
    border-color: var(--teal) !important;
    box-shadow: 0 0 0 2px rgba(0,212,180,0.15) !important;
}

[data-testid="stSelectbox"] > div > div {
    background: var(--card) !important;
    border: 1px solid var(--border) !important;
    color: var(--text) !important;
    border-radius: 8px !important;
}

.stButton > button {
    background: linear-gradient(135deg, var(--teal) 0%, var(--teal-dim) 100%) !important;
    color: #0d0f14 !important;
    border: none !important;
    border-radius: 8px !important;
    font-family: var(--mono) !important;
    font-weight: 700 !important;
    letter-spacing: 0.05em !important;
    padding: 0.5rem 1.5rem !important;
    transition: opacity 0.2s !important;
}
.stButton > button:hover { opacity: 0.85 !important; }

[data-testid="stMetric"] {
    background: var(--card) !important;
    border: 1px solid var(--border) !important;
    border-radius: 10px !important;
    padding: 1rem !important;
}
[data-testid="stMetricValue"] { color: var(--teal) !important; font-family: var(--mono) !important; }
[data-testid="stMetricLabel"] { color: var(--muted) !important; }

hr { border-color: var(--border) !important; }

.steno-box {
    background: var(--card);
    border: 1px solid var(--teal);
    border-radius: 10px;
    padding: 1.2rem 1.4rem;
    font-family: var(--mono);
    font-size: 1rem;
    color: var(--teal);
    line-height: 1.8;
    letter-spacing: 0.08em;
    word-break: break-word;
    margin-top: 0.5rem;
}

.info-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 1.2rem;
    margin-bottom: 0.8rem;
}

.page-title {
    font-family: var(--mono);
    font-size: 1.6rem;
    font-weight: 700;
    color: var(--teal);
    letter-spacing: 0.04em;
    margin-bottom: 0.2rem;
}
.page-subtitle {
    color: var(--muted);
    font-size: 0.9rem;
    margin-bottom: 1.5rem;
}

.word-pair-header {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 1rem;
    padding: 0.6rem 1rem;
    background: rgba(0,212,180,0.08);
    border-radius: 8px 8px 0 0;
    border: 1px solid var(--border);
    font-family: var(--mono);
    font-size: 0.78rem;
    color: var(--teal);
    letter-spacing: 0.08em;
    text-transform: uppercase;
}
.word-pair-row {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 1rem;
    padding: 0.45rem 1rem;
    border: 1px solid var(--border);
    border-top: none;
    font-size: 0.9rem;
}
.word-pair-row:last-child { border-radius: 0 0 8px 8px; }
.steno-cell { font-family: var(--mono); color: var(--teal); }

.court-line {
    background: var(--card);
    border-left: 3px solid var(--teal);
    padding: 0.5rem 1rem;
    margin: 0.3rem 0;
    border-radius: 0 8px 8px 0;
    font-family: var(--mono);
    font-size: 0.88rem;
}
.court-timestamp { color: var(--gold); font-size: 0.75rem; margin-right: 1rem; }

.alert-success {
    background: rgba(61,220,151,0.1);
    border: 1px solid rgba(61,220,151,0.3);
    border-radius: 8px;
    padding: 0.8rem 1rem;
    color: var(--success);
    font-size: 0.9rem;
}
.alert-error {
    background: rgba(255,79,100,0.1);
    border: 1px solid rgba(255,79,100,0.3);
    border-radius: 8px;
    padding: 0.8rem 1rem;
    color: var(--danger);
    font-size: 0.9rem;
}
.alert-info {
    background: rgba(0,212,180,0.08);
    border: 1px solid rgba(0,212,180,0.2);
    border-radius: 8px;
    padding: 0.8rem 1rem;
    color: var(--teal);
    font-size: 0.9rem;
}

.sidebar-logo {
    display: flex;
    align-items: center;
    gap: 0.9rem;
    margin-bottom: 1rem;
}
.sidebar-logo-icon {
    width: 46px;
    height: 46px;
    border-radius: 14px;
    background: linear-gradient(135deg, #00d4b4, #4b54ff);
    display: flex;
    align-items: center;
    justify-content: center;
    color: #ffffff;
    font-size: 1.35rem;
    font-weight: 800;
}
.sidebar-logo-text {
    line-height: 1.1;
}
.sidebar-logo-text strong {
    display: block;
    color: #00d4b4;
    font-family: var(--mono);
    font-size: 1rem;
}
.sidebar-logo-text span {
    color: var(--muted);
    font-size: 0.8rem;
}
.profile-card {
    background: #11151d;
    border: 1px solid rgba(61,220,180,0.18);
    border-radius: 18px;
    padding: 1rem;
    margin-bottom: 1rem;
}
.profile-card h4 {
    margin: 0 0 0.35rem;
    color: #e8eaf0;
    font-family: var(--mono);
}
.profile-card p {
    margin: 0.2rem 0;
    color: #7a849a;
    font-size: 0.82rem;
}
.profile-chip {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    background: rgba(0,212,180,0.1);
    border: 1px solid rgba(0,212,180,0.2);
    border-radius: 999px;
    padding: 0.35rem 0.75rem;
    color: #a8fff4;
    font-size: 0.78rem;
}
</style>
""", unsafe_allow_html=True)


# ════════════════════════════════════════════════════════
# SESSION STATE INIT
# ════════════════════════════════════════════════════════
def init_state():
    defaults = {
        "logged_in":   False,
        "username":    "",
        "user_id":     None,
        "user_email":  "",
        "user_created":"",
        "page":        "login",
        "users_db":    {},
        "history":     [],
        "court_lines": [],
        "user_role":     "user",
        "last_output": "",
        "last_input":  "",
        "last_sys":    "Pitman",
        "last_upload_name":   "",
        "last_upload_flat":   "",
        "last_upload_result": "",
        "last_upload_sys":    "",
        "check_all":   False,
        "settings_auto_save":          True,
        "settings_show_tips":          True,
        "settings_compact_sidebar":    False,
        "settings_default_system":     "Pitman",
        "settings_keyboard_shortcuts": True,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

init_state()
engine = StenoEngine()


def is_valid_email(email: str) -> bool:
    """Basic RFC-like email validation."""
    if not email:
        return False
    email = email.strip()
    # Split local and domain to apply special rules for gmail
    try:
        local, domain = email.rsplit("@", 1)
    except ValueError:
        return False

    # Reject empty local or domain
    if not local or not domain:
        return False

    # Special rule: Gmail addresses must use lowercase domain 'gmail.com'
    # and local-part may contain only lowercase letters and numbers.
    if domain.lower() == "gmail.com":
        # reject domain with any uppercase letters (user requested no capital GMAIL)
        if domain != "gmail.com":
            return False
        return re.match(r"^[a-z0-9]+$", local) is not None

    # fallback: allow common email chars for other domains
    pattern = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
    return re.match(pattern, email) is not None


def is_valid_username(username: str) -> bool:
    """Allow letters, numbers, underscores and hyphens; 3-30 chars."""
    if not username:
        return False
    username = username.strip()
    return re.match(r"^[A-Za-z0-9_-]{3,30}$", username) is not None


# ════════════════════════════════════════════════════════
# AUTH HELPERS  (hashlib — no bcrypt needed)
# ════════════════════════════════════════════════════════
def hash_pw(password: str) -> str:
    """SHA-256 + random 16-byte salt. Returns 'salt$hash' string."""
    salt = secrets.token_hex(16)
    h = hashlib.sha256((salt + password).encode()).hexdigest()
    return f"{salt}${h}"

def check_pw(password: str, stored: str) -> bool:
    """Verify password against stored 'salt$hash' string."""
    try:
        if isinstance(stored, bytes):
            stored = stored.decode()
        salt, h = stored.split("$", 1)
        return hashlib.sha256((salt + password).encode()).hexdigest() == h
    except Exception:
        return False

def register_user(username, password, email=""):
    uname = username.strip().lower()
    if not uname or not password:
        return False, "Username and password are required."
    if not is_valid_username(uname):
        return False, "Username must be 3-30 characters and may contain letters, numbers, '-' and '_'."
    if len(password) < 6:
        return False, "Password must be at least 6 characters."
    if email and not is_valid_email(email):
        return False, "Invalid email address format."
    try:
        conn = _get_conn()
        row = conn.execute("SELECT id FROM users WHERE username=?", (uname,)).fetchone()
        if row:
            conn.close()
            return False, "Username already exists."
        conn.execute(
            "INSERT INTO users (username, email, password, role, created) VALUES (?,?,?,?,?)",
            (uname, email, hash_pw(password), "user",
             datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )
        conn.commit(); conn.close()
        return True, "Registered successfully!"
    except Exception as e:
        return False, f"Registration error: {e}"

def login_user(username, password):
    uname = username.strip().lower()
    try:
        conn = _get_conn()
        row = conn.execute(
            "SELECT id, password, role, email, created FROM users WHERE username=?", (uname,)
        ).fetchone()
        conn.close()
        if not row:
            return False, "User not found."
        if check_pw(password, row["password"]):
            st.session_state.logged_in = True
            st.session_state.username  = uname
            st.session_state.user_id   = row["id"]
            st.session_state.user_role = row["role"]
            st.session_state.user_email = row["email"] or ""
            st.session_state.user_created = row["created"] or ""
            return True, "Login successful!"
        return False, "Incorrect password."
    except Exception as e:
        return False, f"Login error: {e}"

def save_to_history(input_text, output_text, system):
    entry = {
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "system":    system,
        "input":     input_text[:120],
        "output":    output_text[:120],
    }
    st.session_state.history.insert(0, entry)
    if st.session_state.user_id:
        save_history(st.session_state.user_id, input_text, output_text, system)


def get_user(user_id):
    try:
        conn = _get_conn()
        row = conn.execute(
            "SELECT id, username, email, role, created FROM users WHERE id=?",
            (user_id,)
        ).fetchone()
        conn.close()
        return dict(row) if row else None
    except Exception:
        return None


def update_user(user_id, username=None, email=None, password=None):
    if not user_id:
        return False, "User not found."
    fields = []
    params = []
    if username is not None:
        if not is_valid_username(username.strip().lower()):
            return False, "Username must be 3-30 characters and may contain letters, numbers, '-' and '_'."
        fields.append("username=?")
        params.append(username.strip().lower())
    if email is not None:
        if email and not is_valid_email(email):
            return False, "Invalid email address format."
        fields.append("email=?")
        params.append(email.strip())
    if password:
        if len(password) < 6:
            return False, "Password must be at least 6 characters."
        fields.append("password=?")
        params.append(hash_pw(password))
    if not fields:
        return False, "No changes to save."
    params.append(user_id)
    try:
        conn = _get_conn()
        if username is not None:
            dup = conn.execute(
                "SELECT id FROM users WHERE username=? AND id<>?",
                (username.strip().lower(), user_id)
            ).fetchone()
            if dup:
                conn.close()
                return False, "Username already taken."
        conn.execute(f"UPDATE users SET {', '.join(fields)} WHERE id=?", params)
        conn.commit()
        conn.close()
        return True, "Profile updated successfully."
    except Exception as e:
        return False, f"Update error: {e}"


# ════════════════════════════════════════════════════════
# DOWNLOAD HELPERS
# ════════════════════════════════════════════════════════
def make_txt(original, steno):
    lines = [
        "StenoAI — Conversion Output",
        "=" * 50,
        f"Generated : {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "",
        "ORIGINAL TEXT", "-" * 30, original, "",
        "STENO OUTPUT",  "-" * 30, steno,    "",
        "SIDE-BY-SIDE",  "-" * 30,
    ]
    for orig, sten in engine.get_steno_with_original(original):
        lines.append(f"{orig:<20} | {sten}")
    return "\n".join(lines).encode("utf-8")

def _safe(text):
    """Strip non-latin-1 chars so fpdf2 does not crash on steno unicode symbols."""
    return text.encode("latin-1", errors="replace").decode("latin-1")

def make_pdf(original, steno):
    """
    Generate a clean 2-column PDF.
    Steno symbols are unicode — we encode them safely for fpdf2.
    """
    if not PDF_AVAILABLE:
        raise RuntimeError("FPDF is not installed. Install fpdf2 to enable PDF export.")

    try:
        pdf = FPDF(orientation="P", unit="mm", format="A4")
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()

        # ── Header ──
        pdf.set_fill_color(13, 20, 35)
        pdf.rect(0, 0, 210, 22, "F")
        pdf.set_font("Helvetica", "B", 15)
        pdf.set_text_color(0, 212, 180)
        pdf.set_xy(10, 6)
        pdf.cell(0, 10, "StenoAI Conversion Report", ln=False)
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(150, 160, 180)
        pdf.set_xy(130, 8)
        pdf.cell(0, 6, _safe(datetime.datetime.now().strftime("Generated: %Y-%m-%d %H:%M")))
        pdf.ln(22)

        # ── Original Text block ──
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(60, 70, 90)
        pdf.cell(0, 7, "ORIGINAL TEXT", ln=True)
        pdf.set_draw_color(0, 212, 180)
        pdf.set_line_width(0.5)
        pdf.line(10, pdf.get_y(), 200, pdf.get_y())
        pdf.ln(2)
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(40, 50, 70)
        for line in original.split("\n")[:60]:
            pdf.multi_cell(0, 5, _safe(line))
        pdf.ln(4)

        # ── Steno Output block ──
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(0, 140, 120)
        pdf.cell(0, 7, "STENO OUTPUT", ln=True)
        pdf.line(10, pdf.get_y(), 200, pdf.get_y())
        pdf.ln(2)
        pdf.set_font("Courier", "", 9)
        pdf.set_text_color(0, 100, 90)
        for line in steno.split("\n")[:60]:
            pdf.multi_cell(0, 5, _safe(line))
        pdf.ln(6)

        # ── Side-by-side table ──
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(30, 40, 60)
        pdf.cell(0, 8, "WORD-BY-WORD BREAKDOWN", ln=True)
        pdf.ln(2)

        # Table header
        pdf.set_fill_color(13, 20, 35)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(90, 8, "  Original Word", border=0, fill=True)
        pdf.cell(90, 8, "  Steno Symbol", border=0, fill=True, ln=True)

        # Table rows
        pairs = engine.get_steno_with_original(original)[:80]
        for i, (orig, sten) in enumerate(pairs):
            fill = (i % 2 == 0)
            if fill:
                pdf.set_fill_color(235, 245, 245)
            else:
                pdf.set_fill_color(255, 255, 255)
            pdf.set_text_color(40, 50, 70)
            pdf.set_font("Helvetica", "", 9)
            pdf.cell(90, 6, "  " + _safe(orig[:38]), border=0, fill=True)
            pdf.set_font("Courier", "", 9)
            pdf.set_text_color(0, 100, 90)
            pdf.cell(90, 6, "  " + _safe(sten[:38]), border=0, fill=fill, ln=True)

        # Footer
        pdf.set_y(-15)
        pdf.set_font("Helvetica", "I", 7)
        pdf.set_text_color(150, 160, 180)
        pdf.cell(0, 5, f"StenoAI  |  {len(pairs)} words converted  |  Page 1", align="C")

        output = pdf.output(dest='S')
        if isinstance(output, bytearray):
            return bytes(output)
        if isinstance(output, bytes):
            return output
        return output.encode("latin-1", errors="replace")

    except Exception as e:
        raise RuntimeError(f"PDF generation error: {e}")


# ════════════════════════════════════════════════════════
# SIDEBAR
# ════════════════════════════════════════════════════════
def render_sidebar():
    with st.sidebar:
        st.markdown("""
        <div class='sidebar-logo'>
            <div class='sidebar-logo-icon'>S</div>
            <div class='sidebar-logo-text'>
                <strong>StenoAI</strong>
                <span>Shorthand Intelligence</span>
            </div>
        </div>
        <hr style='border-color:#2a3045;margin:0.8rem 0'>
        """, unsafe_allow_html=True)

        if st.session_state.logged_in:
            pages = [
                ("🏠", "dashboard",   "Dashboard"),
                ("📝", "convert",     "Text → Steno"),
                ("🎤", "voice",       "Voice → Steno"),
                ("📂", "upload",      "Upload File"),
                ("🔄", "reverse",     "Steno → English"),
                ("⚡", "court",       "Court Mode"),
                ("📚", "dictionary",  "Dictionary"),
            ]
            for icon, key, label in pages:
                if st.button(f"{icon}  {label}", key=f"nav_{key}",
                             use_container_width=True):
                    st.session_state.page = key
                    st.rerun()

            st.markdown("<hr style='border-color:#2a3045;margin:1rem 0'>",
                        unsafe_allow_html=True)
            if st.button("👤 Profile", key="nav_profile", use_container_width=True):
                st.session_state.page = "profile"
                st.rerun()
            if st.button("⚙️ Settings", key="nav_settings", use_container_width=True):
                st.session_state.page = "settings"
                st.rerun()
            if st.button("📜 History", key="nav_history", use_container_width=True):
                st.session_state.page = "history"
                st.rerun()
            st.markdown("<hr style='border-color:#2a3045;margin:1rem 0'>",
                        unsafe_allow_html=True)
            st.checkbox("Check all", value=st.session_state.get("check_all", False), key="check_all")
            if st.button("🚪  Logout", use_container_width=True, key="logout_btn"):
                for k in ("logged_in","username","user_id","user_email","user_created"):
                    st.session_state[k] = (False if k=="logged_in" else "" if k in ("username","user_email","user_created") else None)
                st.session_state.page = "login"
                st.rerun()
        else:
            for icon, key, label in [("🔐","login","Login"),("📋","register","Register")]:
                if st.button(f"{icon}  {label}", key=f"nav_{key}",
                             use_container_width=True):
                    st.session_state.page = key
                    st.rerun()

        sizes = engine.get_dictionary_size()
        st.markdown(f"""
        <div style='margin-top:2rem;text-align:center;color:#2a3045;
                    font-size:0.7rem;font-family:"Space Mono",monospace;'>
            Pitman {sizes['pitman_words']} · Gregg {sizes['gregg_words']}
        </div>""", unsafe_allow_html=True)


# ════════════════════════════════════════════════════════
# PAGE — LOGIN
# ════════════════════════════════════════════════════════
def page_login():
    st.markdown('<div class="auth-panel">', unsafe_allow_html=True)
    col1, col2, col3 = st.columns([1, 1.4, 1])
    with col2:
        st.markdown('<div class="auth-card">', unsafe_allow_html=True)
        st.markdown('<div class="page-title">🔐 Login</div>', unsafe_allow_html=True)
        st.markdown('<div class="page-subtitle">Sign in to your StenoAI account</div>', unsafe_allow_html=True)
        uname = st.text_input("Username", placeholder="your username", key="li_user")
        passw = st.text_input("Password", type="password", placeholder="••••••••", key="li_pass")
        if st.button("Sign In →", key="btn_login"):
            if uname and passw:
                ok, msg = login_user(uname, passw)
                if ok:
                    st.markdown(f'<div class="alert-success">✅ {msg}</div>', unsafe_allow_html=True)
                    st.session_state.page = "dashboard"
                    st.rerun()
                else:
                    st.markdown(f'<div class="alert-error">❌ {msg}</div>', unsafe_allow_html=True)
            else:
                st.markdown('<div class="alert-error">❌ Please fill in both fields.</div>', unsafe_allow_html=True)
        st.markdown('<div class="auth-note">No account? Click <b>Register</b> in the sidebar.</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

# ════════════════════════════════════════════════════════
# PAGE — REGISTER
# ════════════════════════════════════════════════════════
def page_register():
    st.markdown('<div class="auth-panel">', unsafe_allow_html=True)
    col1, col2, col3 = st.columns([1, 1.4, 1])
    with col2:
        st.markdown('<div class="auth-card">', unsafe_allow_html=True)
        st.markdown('<div class="page-title">📋 Register</div>', unsafe_allow_html=True)
        st.markdown('<div class="page-subtitle">Create your StenoAI account</div>', unsafe_allow_html=True)
        uname  = st.text_input("Username", placeholder="choose a username", key="rg_user")
        email  = st.text_input("Email (optional)", placeholder="you@example.com", key="rg_email")
        passw  = st.text_input("Password", type="password", placeholder="min 6 chars", key="rg_pass")
        passw2 = st.text_input("Confirm Password", type="password", placeholder="repeat", key="rg_pass2")
        if st.button("Create Account →", key="btn_register"):
            if passw != passw2:
                st.markdown('<div class="alert-error">❌ Passwords do not match.</div>', unsafe_allow_html=True)
            elif not uname or not is_valid_username(uname):
                st.markdown('<div class="alert-error">❌ Username must be 3-30 characters and may contain letters, numbers, - and _.</div>', unsafe_allow_html=True)
            elif email and not is_valid_email(email):
                st.markdown('<div class="alert-error">❌ Invalid email format.</div>', unsafe_allow_html=True)
            else:
                ok, msg = register_user(uname, passw, email)
                if ok:
                    st.markdown(f'<div class="alert-success">✅ {msg}</div>', unsafe_allow_html=True)
                    st.session_state.page = "login"
                    st.rerun()
                else:
                    st.markdown(f'<div class="alert-error">❌ {msg}</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)


# ════════════════════════════════════════════════════════
# PAGE — DASHBOARD
# ════════════════════════════════════════════════════════


# ════════════════════════════════════════════════════════════════════════
# PAGE — PROFILE
# ════════════════════════════════════════════════════════════════════════
def page_profile():
    st.markdown('<div class="page-title">👤 My Profile</div>', unsafe_allow_html=True)
    st.markdown('<div class="page-subtitle">View and edit your StenoAI account details</div>', unsafe_allow_html=True)

    user = get_user(st.session_state.user_id) if st.session_state.user_id else None
    if not user:
        st.error('Profile data is not available.')
        return

    st.session_state.user_email = user.get('email', '') or ''
    st.session_state.user_created = user.get('created', '') or ''

    c1, c2 = st.columns([1, 1])
    with c1:
        st.markdown('<div class="info-card">', unsafe_allow_html=True)
        st.markdown('<h4>Account overview</h4>', unsafe_allow_html=True)
        st.markdown(f'<p><strong>Username:</strong> @{user["username"]}</p>', unsafe_allow_html=True)
        st.markdown(f'<p><strong>Email:</strong> {user["email"] or "Not set"}</p>', unsafe_allow_html=True)
        st.markdown(f'<p><strong>Role:</strong> {user["role"].capitalize()}</p>', unsafe_allow_html=True)
        st.markdown(f'<p><strong>Member since:</strong> {user["created"][:10] if user["created"] else "Unknown"}</p>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

    with c2:
        st.markdown('<div class="info-card">', unsafe_allow_html=True)
        st.markdown('<h4>Edit your profile</h4>', unsafe_allow_html=True)
        new_username = st.text_input('Username', value=user['username'], key='profile_username')
        new_email = st.text_input('Email', value=user['email'] or '', key='profile_email')
        new_password = st.text_input('New password', type='password', placeholder='Leave blank to keep current password', key='profile_password')
        if st.button('Save profile changes', key='save_profile'):
            if not new_username:
                st.error('Username cannot be empty.')
            elif not is_valid_username(new_username):
                st.error('Username must be 3-30 characters and may contain letters, numbers, - and _.')
            elif new_email and not is_valid_email(new_email):
                st.error('Invalid email address.')
            else:
                ok, msg = update_user(
                    st.session_state.user_id,
                    username=new_username,
                    email=new_email,
                    password=new_password or None
                )
                if ok:
                    st.success(msg)
                    st.session_state.username = new_username.strip().lower()
                    st.session_state.user_email = new_email.strip()
                    st.rerun()
                else:
                    st.error(msg)
        st.markdown('</div>', unsafe_allow_html=True)


# ════════════════════════════════════════════════════════════════════════
# PAGE — SETTINGS
# ════════════════════════════════════════════════════════════════════════
def page_settings():
    st.markdown('<div class="page-title">⚙️ Settings</div>', unsafe_allow_html=True)
    st.markdown('<div class="page-subtitle">Personalize how StenoAI behaves for you.</div>', unsafe_allow_html=True)
    st.markdown('<div class="info-card">Use these settings to control history saving, sidebar layout, and interface guidance.</div>', unsafe_allow_html=True)

    st.checkbox('Auto-save history', value=st.session_state.settings_auto_save, key='settings_auto_save')
    st.checkbox('Show helpful tooltips', value=st.session_state.settings_show_tips, key='settings_show_tips')
    st.checkbox('Compact sidebar layout', value=st.session_state.settings_compact_sidebar, key='settings_compact_sidebar')
    st.checkbox('Enable keyboard shortcuts', value=st.session_state.settings_keyboard_shortcuts, key='settings_keyboard_shortcuts')
    st.selectbox('Default conversion system', ['Pitman', 'Gregg', 'Abbreviated'], key='settings_default_system')

    st.markdown(
        '<div style="color:#7a849a;font-size:0.95rem;line-height:1.5;">'
        'Auto-save history keeps recent conversions available during your session. '
        'Show helpful tooltips turns on contextual guidance across the app. '
        'Compact sidebar layout makes the menu tighter and more focused. '
        'Default conversion system chooses the initial system for quick conversions.</div>',
        unsafe_allow_html=True)

def page_dashboard():
    st.markdown(
        f'<div class="page-title">🏠 Welcome back, {st.session_state.username}</div>',
        unsafe_allow_html=True)
    st.markdown('<div class="page-subtitle">Your stenography command centre</div>',
                unsafe_allow_html=True)

    sizes = engine.get_dictionary_size()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Pitman Words",  f"{sizes['pitman_words']:,}")
    c2.metric("Gregg Words",   f"{sizes['gregg_words']:,}")
    c3.metric("Total Entries", f"{sizes['total']:,}")
    c4.metric("Conversions",   len(st.session_state.history))

    st.markdown("<hr>", unsafe_allow_html=True)
    st.markdown("### ⚡ Quick Convert")
    q_text = st.text_area("", placeholder="The court is in order…",
                          height=80, key="dash_input")
    qc1, qc2, _ = st.columns([1, 1, 2])
    with qc1:
        q_sys = st.selectbox("", ["Pitman", "Gregg", "Abbreviated"],
                             key="dash_sys", label_visibility="collapsed")
    with qc2:
        q_go = st.button("Convert ▶", key="dash_convert")

    if q_go and q_text.strip():
        result = engine.text_to_steno(q_text, q_sys)
        st.markdown(f'<div class="steno-box">{result}</div>', unsafe_allow_html=True)
        stats = engine.get_stats(q_text, q_sys)
        st.progress(stats["coverage_percent"] / 100,
                    text=f"Dictionary coverage: {stats['coverage_percent']}%")
        save_to_history(q_text, result, q_sys)

    st.markdown("<hr>", unsafe_allow_html=True)
    st.markdown("### Navigation")
    cols = st.columns(5)
    nav_items = [("📝","convert","Text → Steno"),("🎤","voice","Voice"),
                 ("📂","upload","Upload"),("⚡","court","Court Mode"),
                 ("📚","dictionary","Dictionary")]
    for col, (icon, key, label) in zip(cols, nav_items):
        with col:
            if st.button(f"{icon}\n{label}", key=f"dash_nav_{key}",
                         use_container_width=True):
                st.session_state.page = key
                st.rerun()

    if st.session_state.history:
        st.markdown("<hr>", unsafe_allow_html=True)
        st.markdown("### Recent Conversions")
        for entry in st.session_state.history[:5]:
            st.markdown(f"""
            <div class="info-card">
                <span style='color:#7a849a;font-size:0.75rem;
                             font-family:"Space Mono",monospace;'>
                    {entry['timestamp']} · {entry['system']}
                </span><br>
                <span style='font-size:0.88rem;'>{entry['input'][:80]}</span><br>
                <span style='font-family:"Space Mono",monospace;color:#00d4b4;
                             font-size:0.85rem;'>{entry['output'][:80]}</span>
            </div>""", unsafe_allow_html=True)


# ════════════════════════════════════════════════════════
# PAGE — TEXT TO STENO
# ════════════════════════════════════════════════════════
def page_convert():
    st.markdown('<div class="page-title">📝 Text → Stenography</div>', unsafe_allow_html=True)
    st.markdown('<div class="page-subtitle">Convert any text to Pitman, Gregg, or Abbreviated shorthand</div>',
                unsafe_allow_html=True)

    col_in, col_out = st.columns([1, 1], gap="large")

    with col_in:
        st.markdown("**Input Text**")
        text_input = st.text_area(
            "", label_visibility="collapsed",
            placeholder=(
                "Type or paste your text here…\n\n"
                "Try: The court is in order and the judge will hear the testimony of the witness.\n\n"
                "Or:  The patient requires immediate medical treatment and surgery."
            ),
            height=240, key="conv_input"
        )
        ctrl1, ctrl2 = st.columns(2)
        with ctrl1:
            system = st.selectbox("Steno System", ["Pitman", "Gregg", "Abbreviated"],
                                  key="conv_sys")
        with ctrl2:
            show_pairs = st.checkbox("Word-by-word view", value=True, key="conv_pairs")
        convert_btn = st.button("⟶  Convert to Steno", key="btn_convert",
                                use_container_width=True)

    with col_out:
        st.markdown("**Steno Output**")

        same_input_as_last = (
            text_input.strip() and
            st.session_state.last_input and
            text_input.strip() == st.session_state.last_input
        )
        display_cached = not convert_btn and same_input_as_last and st.session_state.last_output

        if convert_btn and text_input.strip():
            with st.spinner("Converting…"):
                result = engine.text_to_steno(text_input, system)
                stats  = engine.get_stats(text_input, system)
                st.session_state.last_output = result
                st.session_state.last_input  = text_input
                st.session_state.last_sys    = system
                save_to_history(text_input, result, system)

            st.markdown(f'<div class="steno-box">{result}</div>', unsafe_allow_html=True)
        elif display_cached:
            result = st.session_state.last_output
            system = st.session_state.last_sys
            stats  = engine.get_stats(text_input, system)
            st.markdown(f'<div class="steno-box">{result}</div>', unsafe_allow_html=True)
        else:
            st.markdown("""
            <div style='color:#2a3045;font-family:"Space Mono",monospace;
                        padding:4rem 2rem;text-align:center;font-size:0.85rem;'>
                ← Enter text and click Convert
            </div>""", unsafe_allow_html=True)

        if (convert_btn and text_input.strip()) or display_cached:
            try:
                pdf_data = make_pdf(text_input, result) if PDF_AVAILABLE else None
            except Exception as e:
                pdf_data = None
                st.warning(f"PDF export unavailable: {e}")

            c1, c2, c3 = st.columns(3)
            c1.metric("Words", stats["total_words"])
            c2.metric("From Dict", stats["dictionary_matches"])
            c3.metric("Coverage", f"{stats['coverage_percent']}%")
            st.progress(stats["coverage_percent"] / 100)

            dl1, dl2 = st.columns(2)
            with dl1:
                st.download_button("⬇ TXT", data=make_txt(text_input, result),
                                   file_name="steno.txt", mime="text/plain",
                                   use_container_width=True, key="dl_txt")
            with dl2:
                if pdf_data is not None:
                    st.download_button("⬇ PDF", data=pdf_data,
                                       file_name="steno.pdf", mime="application/pdf",
                                       use_container_width=True, key="dl_pdf")
                else:
                    st.button("PDF unavailable", disabled=True, use_container_width=True, key="dl_pdf_disabled")

    # word-by-word table
    if (st.session_state.last_output and st.session_state.last_input and show_pairs):
        st.markdown("<hr>", unsafe_allow_html=True)
        st.markdown("**Word-by-Word Breakdown**")
        pairs = engine.get_steno_with_original(
            st.session_state.last_input,
            st.session_state.get("last_sys", "Pitman")
        )
        st.markdown("""
        <div class="word-pair-header">
            <span>Original Word</span><span>Steno Symbol</span>
        </div>""", unsafe_allow_html=True)
        for orig, sten in pairs:
            is_abbr = "~" in sten
            badge   = (" <span style='color:#f5c542;font-size:0.7rem;'>abbrev</span>"
                       if is_abbr else "")
            st.markdown(f"""
            <div class="word-pair-row">
                <span>{orig}</span>
                <span class="steno-cell">{sten}{badge}</span>
            </div>""", unsafe_allow_html=True)


# ════════════════════════════════════════════════════════
# PAGE — VOICE
# ════════════════════════════════════════════════════════
def page_voice():
    st.markdown('<div class="page-title">🎤 Voice → Stenography</div>', unsafe_allow_html=True)
    st.markdown('<div class="page-subtitle">Record your voice or type text — converts to stenography</div>',
                unsafe_allow_html=True)

    system = st.selectbox("Steno System", ["Pitman","Gregg","Abbreviated"], key="voice_sys")
    col1, col2 = st.columns([1, 2])

    with col1:
        st.markdown("""
        <div class="info-card" style="text-align:center;padding:2rem;">
            <div style="font-size:2.5rem;margin-bottom:0.5rem;">🎙️</div>
            <div style="color:#7a849a;font-size:0.85rem;">
                Record or type your text below
            </div>
        </div>""", unsafe_allow_html=True)

        # Audio input
        audio = st.audio_input("🎤 Record Voice", key="voice_audio", help="Click to record, then stop. Audio will be transcribed automatically.")
        if audio is not None:
            with st.spinner("Transcribing audio..."):
                try:
                    import speech_recognition as sr
                    import tempfile
                    import os
                    recognizer = sr.Recognizer()
                    # Save audio to temp file
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
                        tmp.write(audio.read())
                        tmp_path = tmp.name
                    with sr.AudioFile(tmp_path) as source:
                        audio_data = recognizer.record(source)
                    captured = recognizer.recognize_google(audio_data)
                    os.unlink(tmp_path)  # clean up
                    st.session_state["voice_captured"] = captured
                    st.success(f"✅ Transcribed: {captured}")
                except Exception as e:
                    st.error(f"❌ Transcription failed: {e}")

        st.markdown("**Or paste/type text here:**")
        manual = st.text_area("", height=80, key="voice_manual",
                              label_visibility="collapsed",
                              placeholder="Paste transcription or type here…")
        if st.button("⟶ Convert to Steno", key="btn_vm", use_container_width=True):
            if manual.strip():
                st.session_state["voice_captured"] = manual

    with col2:
        captured = st.session_state.get("voice_captured", "")
        if captured:
            st.markdown("**Captured Text:**")
            st.markdown(f'<div class="info-card">{captured}</div>', unsafe_allow_html=True)
            result = engine.text_to_steno(captured, system)
            st.markdown("**Steno Output:**")
            st.markdown(f'<div class="steno-box">{result}</div>', unsafe_allow_html=True)
            stats = engine.get_stats(captured, system)
            c1, c2 = st.columns(2)
            c1.metric("Words", stats["total_words"])
            c2.metric("Coverage", f"{stats['coverage_percent']}%")
            save_to_history(captured, result, system)
            st.download_button("⬇ TXT", data=make_txt(captured, result),
                               file_name="voice_steno.txt", key="dl_voice")


# ════════════════════════════════════════════════════════
# PAGE — UPLOAD
# ════════════════════════════════════════════════════════
def page_upload():
    st.markdown('<div class="page-title">📂 Upload & Convert File</div>', unsafe_allow_html=True)
    st.markdown('<div class="page-subtitle">Upload TXT, PDF, or DOCX — full document converted</div>',
                unsafe_allow_html=True)

    col1, col2 = st.columns([1, 2], gap="large")
    with col1:
        uploaded = st.file_uploader("", type=["txt","pdf","docx"],
                                    key="file_upload", label_visibility="collapsed")
        system = st.selectbox("System", ["Pitman","Gregg","Abbreviated"], key="up_sys")
        go_btn = st.button("⟶  Convert File", key="btn_file", use_container_width=True)

    with col2:
        show_cached = (
            uploaded
            and st.session_state.last_upload_name == getattr(uploaded, 'name', '')
            and st.session_state.last_upload_result
            and st.session_state.last_upload_sys == system
        )

        if uploaded and go_btn:
            with st.spinner("Extracting and converting…"):
                try:
                    ext = uploaded.name.split(".")[-1].lower()
                    if ext == "txt":
                        raw = uploaded.read().decode("utf-8", errors="ignore")
                    elif ext == "pdf":
                        try:
                            import PyPDF2
                            reader = PyPDF2.PdfReader(uploaded)
                            raw = "\n".join(p.extract_text() or "" for p in reader.pages)
                        except Exception:
                            raw = "[PDF error — pip install PyPDF2]"
                    elif ext == "docx":
                        try:
                            import docx as dx
                            doc = dx.Document(uploaded)
                            raw = "\n".join(p.text for p in doc.paragraphs)
                        except Exception:
                            raw = "[DOCX error — pip install python-docx]"
                    else:
                        raw = ""

                    if raw.strip():
                        lines  = [l for l in raw.split("\n") if l.strip()][:200]
                        batch  = engine.convert_batch(lines, system)
                        result = "\n".join(s for _, s in batch)
                        flat   = " ".join(lines)
                        st.session_state.last_upload_name = uploaded.name
                        st.session_state.last_upload_flat = flat
                        st.session_state.last_upload_result = result
                        st.session_state.last_upload_sys = system
                        st.markdown(f"""
                        <div class="alert-success">
                            ✅ Converted {len(batch)} lines from <b>{uploaded.name}</b>
                        </div>""", unsafe_allow_html=True)
                        st.markdown("**Preview (first 20 lines):**")
                        preview = "\n".join(s for _, s in batch[:20])
                        st.markdown(f'<div class="steno-box">{preview}</div>',
                                    unsafe_allow_html=True)
                        save_to_history(f"[FILE] {uploaded.name}", result[:200], system)
                    else:
                        st.markdown('<div class="alert-error">❌ No text extracted.</div>',
                                    unsafe_allow_html=True)
                except Exception as e:
                    st.markdown(f'<div class="alert-error">❌ {e}</div>',
                                unsafe_allow_html=True)

        elif show_cached:
            flat   = st.session_state.last_upload_flat
            result = st.session_state.last_upload_result
            st.markdown(f"""
            <div class="alert-success">
                ✅ Restored converted output for <b>{st.session_state.last_upload_name}</b>
            </div>""", unsafe_allow_html=True)
            st.markdown("**Preview (first 20 lines):**")
            preview = "\n".join(result.split("\n")[:20])
            st.markdown(f'<div class="steno-box">{preview}</div>', unsafe_allow_html=True)

        else:
            st.markdown("""
            <div style='color:#2a3045;font-family:"Space Mono",monospace;
                        padding:4rem 2rem;text-align:center;font-size:0.85rem;'>
                ← Upload a file to begin
            </div>""", unsafe_allow_html=True)

        if (uploaded and go_btn) or show_cached:
            pdf_data = None
            if PDF_AVAILABLE:
                try:
                    pdf_data = make_pdf(flat[:2000], result[:2000])
                except Exception as e:
                    st.warning(f"PDF export unavailable: {e}")

            d1, d2 = st.columns(2)
            with d1:
                st.download_button("⬇ TXT", data=make_txt(flat, result),
                                   file_name="file_steno.txt",
                                   use_container_width=True, key="dl_ftxt")
            with d2:
                if pdf_data is not None:
                    st.download_button("⬇ PDF", data=pdf_data,
                                       file_name="file_steno.pdf", mime="application/pdf",
                                       use_container_width=True, key="dl_fpdf")
                else:
                    st.button("PDF unavailable", disabled=True, use_container_width=True, key="dl_fpdf_disabled")


# ════════════════════════════════════════════════════════
# PAGE — HISTORY
# ════════════════════════════════════════════════════════
def page_history():
    st.markdown('<div class="page-title">📜 Conversion History</div>', unsafe_allow_html=True)
    st.markdown('<div class="page-subtitle">All your previous conversions</div>',
                unsafe_allow_html=True)

    combined = list(st.session_state.history)
    if DB_AVAILABLE and st.session_state.user_id:
        try:
            for r in get_history(st.session_state.user_id):
                combined.append({"timestamp": str(r[3])[:16], "system": "—",
                                  "input": r[1][:80], "output": r[2][:80]})
        except Exception:
            pass

    if not combined:
        st.markdown("""
        <div class="alert-info">
            ℹ️ No conversions yet. Go to <b>Text → Steno</b> to start.
        </div>""", unsafe_allow_html=True)
        return

    sc1, sc2 = st.columns([2, 1])
    with sc1:
        search = st.text_input("🔍 Search", placeholder="Filter by word…", key="hist_s")
    with sc2:
        fsys = st.selectbox("System", ["All","Pitman","Gregg","Abbreviated"], key="hist_f")

    filtered = [e for e in combined
                if (not search or search.lower() in e["input"].lower()
                    or search.lower() in e["output"].lower())
                and (fsys == "All" or e["system"] == fsys)]

    st.markdown(f"**{len(filtered)} entries**")

    for i, entry in enumerate(filtered):
        with st.expander(f"🕐 {entry['timestamp']}  ·  {entry['system']}  ·  {entry['input'][:50]}"):
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("**Original**")
                st.markdown(f'<div class="info-card">{entry["input"]}</div>',
                            unsafe_allow_html=True)
            with c2:
                st.markdown("**Steno**")
                st.markdown(f'<div class="steno-box">{entry["output"]}</div>',
                            unsafe_allow_html=True)

    if st.button("🗑 Clear History", key="clear_hist"):
        st.session_state.history = []
        st.rerun()


# ════════════════════════════════════════════════════════
# PAGE — COURT MODE
# ════════════════════════════════════════════════════════
def page_court():
    st.markdown('<div class="page-title">⚡ Court Mode</div>', unsafe_allow_html=True)
    st.markdown('<div class="page-subtitle">Real-time line-by-line transcription with timestamps</div>',
                unsafe_allow_html=True)

    cc1, cc2, cc3 = st.columns([2, 1, 1])
    with cc1:
        speaker = st.text_input("Speaker", value="WITNESS", key="court_speaker",
                                placeholder="JUDGE / ATTORNEY / WITNESS")
    with cc2:
        system = st.selectbox("System", ["Pitman","Gregg","Abbreviated"], key="court_sys")
    with cc3:
        if st.button("🗑 Clear", key="court_clear"):
            st.session_state.court_lines = []
            st.rerun()

    col_in, col_out = st.columns([1, 1], gap="large")

    with col_in:
        st.markdown("**Enter spoken line:**")
        line_input = st.text_area("", label_visibility="collapsed",
                                  placeholder="Type what was said…",
                                  height=120, key="court_line_input")
        add_btn = st.button("➕ Add Line", key="court_add", use_container_width=True)

        if add_btn and line_input.strip():
            ts    = datetime.datetime.now().strftime("%H:%M:%S")
            steno = engine.text_to_steno(line_input, system)
            st.session_state.court_lines.append({
                "ts": ts, "speaker": speaker.upper(),
                "original": line_input.strip(), "steno": steno,
            })
            save_to_history(f"[COURT] {line_input}", steno, system)
            st.rerun()

    with col_out:
        st.markdown(f"**Live Transcript — {len(st.session_state.court_lines)} lines**")
        if not st.session_state.court_lines:
            st.markdown("""
            <div style='color:#2a3045;font-family:"Space Mono",monospace;
                        padding:2rem;text-align:center;font-size:0.82rem;'>
                Transcript will appear here…
            </div>""", unsafe_allow_html=True)
        else:
            for entry in reversed(st.session_state.court_lines[-30:]):
                st.markdown(f"""
                <div class="court-line">
                    <span class="court-timestamp">{entry['ts']}</span>
                    <span style="color:#f5c542;font-size:0.78rem;
                                 font-family:'Space Mono',monospace;">
                        [{entry['speaker']}]
                    </span><br>
                    <span style="font-size:0.85rem;color:#e8eaf0;">
                        {entry['original']}
                    </span><br>
                    <span style="color:#00d4b4;font-size:0.82rem;">
                        {entry['steno']}
                    </span>
                </div>""", unsafe_allow_html=True)

    if st.session_state.court_lines:
        st.markdown("<hr>", unsafe_allow_html=True)
        full_txt = "\n".join(
            f"[{e['ts']}] {e['speaker']}: {e['original']}\n  STENO: {e['steno']}"
            for e in st.session_state.court_lines
        )
        st.download_button("⬇ Download Transcript",
                           data=full_txt.encode("utf-8"),
                           file_name="court_transcript.txt",
                           key="dl_court")


# ════════════════════════════════════════════════════════
# PAGE — DICTIONARY
# ════════════════════════════════════════════════════════
def page_dictionary():
    st.markdown('<div class="page-title">📚 Dictionary Browser</div>', unsafe_allow_html=True)
    st.markdown('<div class="page-subtitle">Browse 1,500+ shorthand entries — look up any word instantly</div>',
                unsafe_allow_html=True)

    tab1, tab2, tab3 = st.tabs(["🔍 Lookup", "📋 Browse All", "💡 Suggest Brief"])

    with tab1:
        c1, c2 = st.columns([1, 1])
        with c1:
            lookup_word = st.text_input("Word to look up:",
                                        placeholder="testimony, evidence, patient, contract…",
                                        key="dict_lookup")
            if lookup_word.strip():
                w = lookup_word.strip().lower()
                p = engine.dictionary.get(w)
                g = engine.gregg_dictionary.get(w)
                if p or g:
                    st.markdown(f"""
                    <div class="info-card">
                        <div style="color:#7a849a;font-size:0.78rem;margin-bottom:0.5rem;">
                            DICTIONARY MATCH
                        </div>
                        <div style="font-size:1rem;margin-bottom:0.8rem;font-weight:600;">
                            {w}
                        </div>
                        <div style="display:grid;grid-template-columns:1fr 1fr;gap:1rem;">
                            <div>
                                <div style="color:#7a849a;font-size:0.75rem;">PITMAN</div>
                                <div style="font-family:'Space Mono',monospace;
                                            color:#00d4b4;font-size:1.2rem;">
                                    {p or "—"}
                                </div>
                            </div>
                            <div>
                                <div style="color:#7a849a;font-size:0.75rem;">GREGG</div>
                                <div style="font-family:'Space Mono',monospace;
                                            color:#f5c542;font-size:1.2rem;">
                                    {g or "—"}
                                </div>
                            </div>
                        </div>
                    </div>""", unsafe_allow_html=True)
                else:
                    abbr = engine._abbreviate(w)
                    st.markdown(f"""
                    <div class="alert-info">
                        ℹ️ <b>{w}</b> is not in the dictionary.<br>
                        Auto-abbreviated form: <code>{abbr}</code>
                    </div>""", unsafe_allow_html=True)

    with tab2:
        bs1, bs2 = st.columns([1, 2])
        with bs1:
            sys_f = st.selectbox("System:", ["Pitman","Gregg"], key="browse_sys")
        with bs2:
            search_b = st.text_input("", placeholder="Search words…",
                                     key="browse_search", label_visibility="collapsed")

        source = engine.dictionary if sys_f == "Pitman" else engine.gregg_dictionary
        filtered = {k: v for k, v in source.items()
                    if not search_b or search_b.lower() in k.lower()}

        st.markdown(f"**{len(filtered):,} entries**")
        st.markdown("""
        <div class="word-pair-header">
            <span>Word</span><span>Steno Symbol</span>
        </div>""", unsafe_allow_html=True)

        for word, sym in list(filtered.items())[:200]:
            st.markdown(f"""
            <div class="word-pair-row">
                <span>{word}</span>
                <span class="steno-cell">{sym}</span>
            </div>""", unsafe_allow_html=True)

        if len(filtered) > 200:
            st.markdown(f"""
            <div style='color:#7a849a;font-size:0.8rem;text-align:center;padding:0.5rem;'>
                Showing 200 of {len(filtered):,} — use search to filter
            </div>""", unsafe_allow_html=True)

    with tab3:
        sw = st.text_input("Enter any word:", placeholder="stenography, transcription…",
                           key="suggest_w")
        if sw.strip():
            res = engine.suggest_brief(sw.strip())
            badge = "✅ Found in dictionary" if res["source"] == "dictionary" else "⚡ Auto-generated"
            st.markdown(f"""
            <div class="info-card">
                <div style="color:#7a849a;font-size:0.78rem;margin-bottom:0.5rem;">{badge}</div>
                <div style="font-size:1rem;font-weight:600;margin-bottom:1rem;">{sw.strip().lower()}</div>
            """, unsafe_allow_html=True)
            options = res.get("options", {
                "Pitman": res["pitman"],
                "Gregg": res["gregg"],
                "Abbreviated": res["abbreviated"]
            })
            for label, val in options.items():
                st.markdown(f"""
                <div style="display:flex;justify-content:space-between;padding:0.4rem 0;
                            border-bottom:1px solid #2a3045;">
                    <span style="color:#7a849a;font-size:0.85rem;">
                        {label.replace('_', ' ').title()}
                    </span>
                    <span style="font-family:'Space Mono',monospace;color:#00d4b4;
                                 font-size:0.9rem;">{val}</span>
                </div>""", unsafe_allow_html=True)
            st.markdown("</div>", unsafe_allow_html=True)



# ════════════════════════════════════════════════════════
# PAGE — STENO TO ENGLISH (reverse lookup)
# ════════════════════════════════════════════════════════
def page_steno_to_english():
    st.markdown('<div class="page-title">🔄 Steno → English</div>', unsafe_allow_html=True)
    st.markdown('<div class="page-subtitle">Enter stenographic symbols and get the English word back</div>',
                unsafe_allow_html=True)

    # Build reverse dictionaries once per session
    if "reverse_pitman" not in st.session_state:
        st.session_state["reverse_pitman"] = {
            v: k for k, v in engine.dictionary.items()
        }
    if "reverse_gregg" not in st.session_state:
        st.session_state["reverse_gregg"] = {
            v: k for k, v in engine.gregg_dictionary.items()
        }

    rev_pitman = st.session_state["reverse_pitman"]
    rev_gregg  = st.session_state["reverse_gregg"]

    col1, col2 = st.columns(2)
    with col1:
        system_r = st.selectbox("Steno System", ["Pitman", "Gregg"], key="rev_sys")
    with col2:
        st.markdown("<br>", unsafe_allow_html=True)
        st.caption(f"Pitman reverse entries: {len(rev_pitman)} | Gregg: {len(rev_gregg)}")

    st.markdown("---")

    # ── Tab 1: Single symbol lookup ──
    tab1, tab2, tab3 = st.tabs(["🔍 Single Symbol", "📋 Batch Lookup", "⌨️ Full Steno Sentence"])

    with tab1:
        st.markdown("**Enter one steno symbol to find its English word:**")
        sym_input = st.text_input("Steno Symbol", key="rev_single",
                                   placeholder="e.g. ð  or  côrt  or  ĭz")

        if st.button("🔍 Look Up", key="rev_single_btn") and sym_input.strip():
            sym = sym_input.strip()
            rev = rev_pitman if system_r == "Pitman" else rev_gregg

            # exact match
            if sym in rev:
                st.markdown(f"""
                <div style='background:#1a2a20;border:1px solid #2a4a30;border-radius:10px;
                             padding:1.5rem;text-align:center;margin:1rem 0;'>
                    <div style='color:#7a849a;font-size:0.8rem;margin-bottom:0.3rem;'>Steno symbol</div>
                    <div style='font-family:"Space Mono",monospace;font-size:1.8rem;color:#00d4b4;'>{sym}</div>
                    <div style='font-size:1.5rem;margin:0.5rem 0;'>↓</div>
                    <div style='color:#7a849a;font-size:0.8rem;margin-bottom:0.3rem;'>English word</div>
                    <div style='font-size:1.8rem;font-weight:700;color:#e8eaf0;'>{rev[sym]}</div>
                    <div style='color:#3ddc97;font-size:0.75rem;margin-top:0.5rem;'>✅ Exact match</div>
                </div>
                """, unsafe_allow_html=True)
            else:
                # fuzzy: find closest matches
                close = [k for k in rev if sym.lower() in k.lower() or k.lower() in sym.lower()]
                if close:
                    st.warning(f"No exact match for `{sym}`. Close matches:")
                    for c in close[:8]:
                        st.markdown(f"  `{c}` → **{rev[c]}**")
                else:
                    st.error(f"Symbol `{sym}` not found in {system_r} dictionary.")
                    st.caption("Tip: The symbol must match exactly including special characters like ĭ ō ð")

    with tab2:
        st.markdown("**Paste multiple steno symbols — one per line:**")
        batch_input = st.text_area("Steno symbols (one per line)", height=180,
                                    key="rev_batch",
                                    placeholder="ð\ncôrt\nĭz\nĭn\nôrdər")
        if st.button("🔍 Look Up All", key="rev_batch_btn") and batch_input.strip():
            rev = rev_pitman if system_r == "Pitman" else rev_gregg
            symbols = [s.strip() for s in batch_input.strip().split("\n") if s.strip()]
            found = 0
            rows_html = ""
            for sym in symbols:
                if sym in rev:
                    eng = rev[sym]
                    found += 1
                    badge = '<span style="color:#3ddc97;font-size:0.7rem;">✓ found</span>'
                else:
                    eng = "— not found —"
                    badge = '<span style="color:#ff4f64;font-size:0.7rem;">✗ unknown</span>'
                rows_html += f"""
                <div style='display:flex;gap:1rem;padding:0.5rem 0.75rem;
                             border-bottom:1px solid #2a3045;align-items:center;'>
                    <span style='font-family:"Space Mono",monospace;color:#00d4b4;
                                 min-width:120px;font-size:0.95rem;'>{sym}</span>
                    <span style='color:#7a849a;'>→</span>
                    <span style='color:#e8eaf0;flex:1;'>{eng}</span>
                    {badge}
                </div>"""

            st.markdown(f"""
            <div style='background:#161921;border:1px solid #2a3045;border-radius:10px;
                         padding:0 0.5rem;margin-top:1rem;'>
                {rows_html}
            </div>
            """, unsafe_allow_html=True)
            st.markdown(f'<span style="color:#3ddc97;font-size:0.85rem;">✅ {found}/{len(symbols)} symbols matched</span>',
                        unsafe_allow_html=True)

            if found > 0:
                english_words = []
                for sym in symbols:
                    if sym in rev:
                        english_words.append(rev[sym])
                sentence = " ".join(english_words)
                st.markdown("**Reconstructed English sentence:**")
                st.markdown(f'<div class="steno-box" style="color:#e8eaf0;">{sentence}</div>',
                            unsafe_allow_html=True)

                dl_txt = ("Steno → English Lookup\n" + "="*40 + "\n" +
                          "\n".join(f"{s} → {rev.get(s,'—')}" for s in symbols))
                st.download_button("⬇ Download Results", data=dl_txt.encode(),
                                   file_name="steno_reverse.txt", mime="text/plain")

    with tab3:
        st.markdown("**Enter a full steno output string — convert word-by-word back to English:**")
        st.caption("Paste the steno output (space-separated symbols) and get English back.")
        full_steno = st.text_area("Steno sentence", height=100, key="rev_sentence",
                                   placeholder="ð  côrt  ĭz  ĭn  ôrdər  &  ðā  wĭl  prəsēd")

        if st.button("🔄 Convert to English", key="rev_sent_btn") and full_steno.strip():
            rev = rev_pitman if system_r == "Pitman" else rev_gregg

            # Split on 2+ spaces (the engine outputs double-spaced symbols)
            import re as _re
            tokens = _re.split(r'\s{2,}|\s', full_steno.strip())
            tokens = [t.strip() for t in tokens if t.strip()]

            english_words = []
            not_found = []
            pairs = []
            for tok in tokens:
                if tok in rev:
                    english_words.append(rev[tok])
                    pairs.append((tok, rev[tok], True))
                else:
                    # try stripping punctuation
                    clean = _re.sub(r'[^\w\u0100-\u024F]', '', tok)
                    if clean in rev:
                        english_words.append(rev[clean])
                        pairs.append((tok, rev[clean], True))
                    else:
                        english_words.append(f"[{tok}]")
                        not_found.append(tok)
                        pairs.append((tok, f"[{tok}]", False))

            sentence = " ".join(w for w in english_words if not w.startswith("["))

            st.markdown("**Reconstructed English:**")
            st.markdown(f'<div class="steno-box" style="color:#e8eaf0;font-size:1.1rem;">{sentence}</div>',
                        unsafe_allow_html=True)

            if not_found:
                st.warning(f"⚠️ {len(not_found)} symbol(s) not in dictionary: " +
                           ", ".join(f"`{s}`" for s in not_found[:10]))

            st.markdown("**Token breakdown:**")
            rows_html2 = ""
            for tok, eng, ok in pairs:
                col_eng = '#e8eaf0' if ok else '#ff4f64'
                badge = ('<span style="color:#3ddc97;font-size:0.7rem;">✓</span>'
                         if ok else '<span style="color:#ff4f64;font-size:0.7rem;">✗</span>')
                rows_html2 += f"""
                <div style='display:flex;gap:1rem;padding:0.45rem 0.75rem;
                             border-bottom:1px solid #2a3045;align-items:center;'>
                    <span style='font-family:"Space Mono",monospace;color:#00d4b4;
                                 min-width:130px;'>{tok}</span>
                    <span style='color:#7a849a;'>→</span>
                    <span style='color:{col_eng};flex:1;'>{eng}</span>
                    {badge}
                </div>"""
            st.markdown(f'<div style="background:#161921;border:1px solid #2a3045;border-radius:10px;padding:0 0.5rem;">{rows_html2}</div>',
                        unsafe_allow_html=True)

            matched = sum(1 for _,_,ok in pairs if ok)
            st.markdown(f'<span style="color:#3ddc97;font-size:0.85rem;">✅ {matched}/{len(pairs)} tokens resolved</span>',
                        unsafe_allow_html=True)

# ════════════════════════════════════════════════════════
# ROUTER
# ════════════════════════════════════════════════════════
def main():
    render_sidebar()

    if not st.session_state.logged_in and st.session_state.page not in ("login","register"):
        st.session_state.page = "login"

    p = st.session_state.page
    if   p == "login":      page_login()
    elif p == "register":   page_register()
    elif p == "dashboard":  page_dashboard()
    elif p == "convert":    page_convert()
    elif p == "voice":      page_voice()
    elif p == "upload":     page_upload()
    elif p == "reverse":    page_steno_to_english()
    elif p == "history":    page_history()
    elif p == "profile":    page_profile()
    elif p == "settings":   page_settings()
    elif p == "court":      page_court()
    elif p == "dictionary": page_dictionary()
    else:
        st.session_state.page = "dashboard"
        st.rerun()


if __name__ == "__main__":
    main()