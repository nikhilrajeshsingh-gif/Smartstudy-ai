import os
import re
import time
from urllib.parse import urlparse, parse_qs
from datetime import date, timedelta
import html
import io
import random
from pathlib import Path

import streamlit as st
from google import genai
from google.genai import types
from dotenv import load_dotenv
from pypdf import PdfReader
from PIL import Image, ImageOps

import database as db


# =====================================
# LOAD GEMINI API KEY
# =====================================

env_path = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=env_path)

api_key = os.getenv("GEMINI_API_KEY", "").strip()
try:
    # Streamlit Community Cloud stores secrets in st.secrets; local runs use .env.
    api_key = str(st.secrets.get("GEMINI_API_KEY", api_key)).strip()
except Exception:
    pass

if api_key:
    client = genai.Client(api_key=api_key)
else:
    client = None


# =====================================
# PAGE SETTINGS
# =====================================

st.set_page_config(
    page_title="Smart Study Assistant",
    page_icon="📚",
    layout="wide"
)


# =====================================
# SESSION STATE
# =====================================

defaults = {
    "study_content": "",
    "notes": [],
    "flashcards": [],
    "quiz_score": 0,
    "quiz_questions": [],
    "quiz_answers": {},
    "quiz_submitted": False,
    "last_quiz_score": None,
    "chat_history": [],
    "user": None,
    "display_name": "",
    "profile_photo": None,
    "quiz_id": 0,
    "timer_end": None,
    "focus_sessions": 0,
    "plan": [],
    "file_name": "",
    "feedback": "",
    "tmb_topic": "",
    "tmb_text": "",
    "minutes": 25,
    "exam_day": date.today() + timedelta(days=7),
    "topics_text": "",
    "video_url": "",
    "video_result": "",
    "saved_content": ""
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# Streamlit forgets a widget's value when its page is not on screen.
# Saving each value back to itself keeps it while you switch pages.
KEEP = ("ans_", "tmb_", "minutes", "exam_day", "topics_text", "video_url")

for key in list(st.session_state.keys()):
    if str(key).startswith(KEEP):
        st.session_state[key] = st.session_state[key]


# =====================================
# LOGIN / SIGN UP
# =====================================

# Create the database tables if they do not exist
db.init_db()


# =====================================
# DESIGN
# =====================================

APP_CSS = """
<style>
.stApp { background: #f6f5f1; }
[data-testid="stHeader"] { background: transparent; }
h1, h2, h3 { font-family: Georgia, "Times New Roman", serif; }

[data-testid="stSidebar"] { background: #14213d; }
[data-testid="stSidebar"] h1, [data-testid="stSidebar"] p,
[data-testid="stSidebar"] label { color: #f6f5f1; }
[data-testid="stSidebar"] [data-testid="stSidebarHeader"] button,
[data-testid="stSidebar"] [data-testid="stSidebarHeader"] span { color: #ffffff; }
[data-testid="stSidebar"] .stButton button {
    width: 100%;
    background: transparent;
    border: 1px solid #fca311;
}

[data-testid="stForm"], [data-testid="stMetric"],
[data-testid="stExpander"], [data-testid="stChatMessage"] {
    background: #ffffff;
    border: 1px solid #e3e0d8;
    border-radius: 14px;
    box-shadow: 0 6px 18px rgba(20, 33, 61, 0.07);
}
[data-testid="stMetric"] {
    padding: 18px 20px;
    border-top: 4px solid #fca311;
}

.panel {
    background: #14213d;
    border-radius: 18px;
    padding: 40px 36px;
    border-left: 8px solid #fca311;
}
.panel h1, .panel h3 { color: #ffffff; }
.panel p, .panel li { color: #d9deea; }

.cards {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
    gap: 16px;
}
.card {
    background: #ffffff;
    border: 1px solid #e3e0d8;
    border-radius: 14px;
    padding: 20px;
    color: #14213d;
}
.card span { font-size: 28px; }
.card b { display: block; margin: 8px 0 4px; }
.card small { color: #5c6475; }

@keyframes rise {
    from { opacity: 0; transform: translateY(24px); }
    to { opacity: 1; transform: translateY(0); }
}
@keyframes flow {
    0%, 100% { background-position: 0% 50%; }
    50% { background-position: 100% 50%; }
}
@keyframes bob {
    0%, 100% { transform: translateY(0); }
    50% { transform: translateY(-6px); }
}
.panel {
    background: linear-gradient(120deg, #14213d, #274690, #14213d);
    background-size: 220% 220%;
    animation: rise .6s ease both, flow 8s ease infinite;
}
[data-testid="stMetric"], [data-testid="stForm"] {
    animation: rise .7s ease both;
}
.card {
    animation: rise .6s ease both;
    transition: box-shadow .25s, border-color .25s, translate .25s;
}
.card:nth-child(2) { animation-delay: .1s; }
.card:nth-child(3) { animation-delay: .2s; }
.card:nth-child(4) { animation-delay: .3s; }
.card:nth-child(5) { animation-delay: .4s; }
.card:hover {
    translate: 0 -8px;
    border-color: #fca311;
    box-shadow: 0 14px 28px rgba(20, 33, 61, 0.16);
}
.card span { display: inline-block; animation: bob 2.5s ease-in-out infinite; }
.stButton button { transition: scale .2s; }
.stButton button:hover { scale: 1.04; }
@media (prefers-reduced-motion: reduce) {
    * { animation: none !important; transition: none !important; }
}

.stApp {
    background:
        radial-gradient(circle at 90% 5%, rgba(124, 58, 237, .16), transparent 35%),
        radial-gradient(circle at 25% 95%, rgba(6, 182, 212, .16), transparent 35%),
        #f5f6fc;
}
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0f1033, #2a1b5e);
}
[data-testid="stSidebar"] [role="radiogroup"] label {
    width: 100%;
    padding: 9px 12px;
    margin-bottom: 4px;
    border-radius: 10px;
    background: rgba(255, 255, 255, .07);
    transition: background .2s, translate .2s;
}
[data-testid="stSidebar"] [role="radiogroup"] label:hover {
    translate: 5px 0;
    background: rgba(255, 255, 255, .18);
}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
    background: linear-gradient(90deg, #7c3aed, #db2777);
}
.panel {
    position: relative;
    overflow: hidden;
    border-left: none;
    background: linear-gradient(120deg, #1e1b4b, #6d28d9, #db2777, #1e1b4b);
    background-size: 300% 300%;
    box-shadow: 0 18px 40px rgba(109, 40, 217, .3);
}
.panel::after {
    content: "";
    position: absolute;
    width: 260px;
    height: 260px;
    right: -60px;
    top: -90px;
    border-radius: 50%;
    background: rgba(255, 255, 255, .13);
    animation: bob 5s ease-in-out infinite;
}
.hero {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 20px;
}
.ring {
    position: relative;
    z-index: 1;
    width: 130px;
    height: 130px;
    border-radius: 50%;
    display: grid;
    place-items: center;
}
.ring div {
    width: 102px;
    height: 102px;
    border-radius: 50%;
    background: #2e1a6b;
    color: #ffffff;
    display: grid;
    place-items: center;
    font-size: 26px;
    font-weight: 700;
}
.stats {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
    gap: 16px;
    margin: 20px 0;
}
.stat {
    border-radius: 18px;
    padding: 20px;
    color: #ffffff;
    box-shadow: 0 10px 22px rgba(30, 27, 75, .18);
    animation: rise .7s ease both;
    transition: scale .2s;
}
.stat:hover { scale: 1.04; }
.stat b { display: block; font-size: 34px; }
.card {
    min-height: 150px;
    margin-bottom: 8px;
    border-top: 5px solid var(--c);
}
.card:hover { border-color: var(--c); }
[data-testid="stMain"] .stButton button {
    border: none;
    border-radius: 999px;
    color: #ffffff;
    background: linear-gradient(90deg, #6d28d9, #db2777);
}
[data-testid="stMain"] .stButton button p { color: #ffffff; }
.page-head {
    display: flex;
    align-items: center;
    gap: 22px;
    padding: 22px 28px;
    margin-bottom: 18px;
    border-radius: 20px;
    box-shadow: 0 14px 30px rgba(30, 27, 75, .22);
    animation: rise .6s ease both;
}
.page-head span { font-size: 54px; animation: bob 2.5s ease-in-out infinite; }
.page-head h2 { color: #ffffff; margin: 0; padding: 0; }
.page-head p { color: #ffffff; margin: 4px 0 0; }
[data-testid="stRadio"], [data-testid="stRadio"] [role="radiogroup"] { width: 100%; }
[data-testid="stSidebar"] [role="radiogroup"] { gap: 6px; }
[data-testid="stSidebar"] [role="radiogroup"] label {
    border: 1px solid rgba(255, 255, 255, .16);
}
@media (prefers-reduced-motion: reduce) {
    * { animation: none !important; transition: none !important; }
}
</style>
"""

st.markdown(APP_CSS, unsafe_allow_html=True)

# Study-studio visual system: warm paper, deep evergreen, and brass accents.
st.markdown("""
<style>
:root { color-scheme: light; }
[data-testid="stAppViewContainer"] {
  background: radial-gradient(ellipse at 88% 4%, rgba(202,166,103,.13), transparent 29%),
              radial-gradient(ellipse at 8% 94%, rgba(42,104,89,.08), transparent 32%), #f3f0e8;
}
[data-testid="stMainBlockContainer"] { max-width: 1260px; padding-top: 2rem; }
[data-testid="stHeader"] { background: rgba(243,240,232,.82); }
[data-testid="stSidebar"] {
  background: linear-gradient(165deg, #102e2a 0%, #173c36 55%, #204c43 100%);
  border-right: 1px solid rgba(255,255,255,.1);
}
[data-testid="stSidebar"] h1, [data-testid="stSidebar"] p,
[data-testid="stSidebar"] label { color: #f4f0e6; }
[data-testid="stSidebar"] [role="radiogroup"] label {
  width: 100%; padding: .72rem .9rem; margin-bottom: 5px; border-radius: 12px;
  border: 1px solid rgba(255,255,255,.08); background: rgba(255,255,255,.035);
  transition: background .18s ease, border-color .18s ease;
}
[data-testid="stSidebar"] [role="radiogroup"] label:hover {
  background: rgba(255,255,255,.11); border-color: rgba(210,176,111,.5);
}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
  background: linear-gradient(100deg, rgba(203,165,100,.28), rgba(255,255,255,.08));
  border-color: #cba564;
}
[data-testid="stForm"], [data-testid="stExpander"], [data-testid="stMetric"],
[data-testid="stChatMessage"] {
  background: #fffdf8; border: 1px solid #e4dfd2; border-radius: 18px;
  box-shadow: 0 8px 24px rgba(28,49,43,.055);
}
[data-testid="stMetric"] { padding: 18px 20px; border-top: 3px solid #cba564; }
[data-testid="stMain"] .stButton button, [data-testid="stMain"] .stDownloadButton button {
  min-height: 2.65rem; font-weight: 650; border: 1px solid #174b40; border-radius: 12px;
  color: #fffdf7; background: #174b40; transition: background .18s, transform .18s;
}
[data-testid="stMain"] .stButton button:hover, [data-testid="stMain"] .stDownloadButton button:hover {
  color: #fffdf7; background: #236455; border-color: #236455; transform: translateY(-1px);
}
[data-testid="stMain"] input, [data-testid="stMain"] textarea,
[data-testid="stMain"] [data-baseweb="select"] > div {
  border-radius: 11px; background: #fffdf8;
}
[data-testid="stFileUploader"] { padding: 8px; border: 1px dashed #b5bbaa; border-radius: 16px; background: #fbfaf5; }
.panel {
  background: linear-gradient(135deg, #143b34 0%, #1c5146 65%, #2d6657 100%) !important;
  border: 1px solid rgba(210,176,111,.42); border-radius: 26px;
  box-shadow: 0 22px 50px rgba(20,59,52,.18) !important;
  animation: none !important;
}
.panel::after { background: rgba(203,165,100,.13); animation: none; }
.panel h1, .panel h3 { letter-spacing: -.025em; }
.hero { min-height: 205px; }
.ring div { background: #17473e; }
.stats .stat {
  color: #183a33; background: #fffdf8 !important; border: 1px solid #e4dfd2;
  border-top: 3px solid #cba564; border-radius: 17px; box-shadow: none;
}
.stats .stat b { color: #183a33; }
.card {
  min-height: 150px; border: 1px solid #e4dfd2; border-top: 3px solid #cba564;
  border-radius: 17px; background: #fffdf8; color: #183a33;
  box-shadow: 0 7px 18px rgba(28,49,43,.045); animation: none;
  transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease;
}
.card:hover { transform: translateY(-3px); border-color: #cba564; box-shadow: 0 12px 24px rgba(28,49,43,.09); }
.card span { animation: none; }
.page-head {
  background: linear-gradient(110deg, #163c35, #286153) !important;
  border: 1px solid rgba(203,165,100,.38); border-radius: 20px;
  box-shadow: 0 12px 28px rgba(20,59,52,.12); animation: none;
}
.page-head span { animation: none; }
.profile-kicker { color:#a47e43; text-transform:uppercase; letter-spacing:.16em; font-size:.75rem; font-weight:700; }
.profile-card { padding:24px; border-radius:20px; background:#fffdf8; border:1px solid #e4dfd2; }
.avatar-empty {
  width:148px; height:148px; border-radius:50%; display:grid; place-items:center;
  color:#f7f1e5; background:linear-gradient(145deg,#174b40,#c29b5d);
  border:5px solid #fffdf8; box-shadow:0 8px 24px rgba(20,59,52,.18);
  font:600 52px Georgia,serif; margin:6px auto 18px;
}
[data-testid="stMain"] { color: #263d36; }
[data-testid="stMain"] h1, [data-testid="stMain"] h2, [data-testid="stMain"] h3 {
  color: #193b34 !important;
}
[data-testid="stMain"] .panel h1, [data-testid="stMain"] .panel h2,
[data-testid="stMain"] .panel h3 { color: #fffdf7 !important; }
[data-testid="stMain"] label, [data-testid="stMain"] [data-testid="stWidgetLabel"] p,
[data-testid="stMain"] .stCaptionContainer p { color: #455b52 !important; }
[data-testid="stMain"] input, [data-testid="stMain"] textarea { color: #203b34; }
[data-testid="stMain"] input:focus, [data-testid="stMain"] textarea:focus {
  border-color: #bd9657; box-shadow: 0 0 0 1px #bd9657;
}
[data-testid="stMain"] .stButton button,
[data-testid="stMain"] [data-testid="stFormSubmitButton"] button {
  color: #fffdf7 !important; background: #174b40 !important; border-color: #174b40 !important;
}
[data-testid="stMain"] .stButton button p,
[data-testid="stMain"] [data-testid="stFormSubmitButton"] button p { color: #fffdf7 !important; }
/* High-contrast black typography across the study workspace. */
[data-testid="stMain"] { color: #000000 !important; }
[data-testid="stMain"] h1, [data-testid="stMain"] h2, [data-testid="stMain"] h3,
[data-testid="stMain"] p, [data-testid="stMain"] li,
[data-testid="stMain"] [data-testid="stMarkdownContainer"],
[data-testid="stMain"] [data-testid="stWidgetLabel"],
[data-testid="stMain"] [data-testid="stWidgetLabel"] p,
[data-testid="stMain"] label, [data-testid="stMain"] [role="tab"],
[data-testid="stMain"] input, [data-testid="stMain"] textarea,
[data-testid="stMain"] [data-baseweb="select"] * {
  color: #000000 !important;
}
[data-testid="stMain"] .panel h1, [data-testid="stMain"] .panel h2,
[data-testid="stMain"] .panel h3, [data-testid="stMain"] .panel p,
[data-testid="stMain"] .panel li, [data-testid="stMain"] .page-head h2,
[data-testid="stMain"] .page-head p,
[data-testid="stMain"] .stButton button,
[data-testid="stMain"] .stButton button p,
[data-testid="stMain"] [data-testid="stFormSubmitButton"] button,
[data-testid="stMain"] [data-testid="stFormSubmitButton"] button p {
  color: #fffdf7 !important;
}
[data-testid="stMain"] .profile-kicker { color: #000000 !important; }
[data-testid="stMain"] .stat, [data-testid="stMain"] .stat b,
[data-testid="stMain"] .card { color: #000000 !important; }

@media (max-width: 760px) {
  [data-testid="stMainBlockContainer"] { padding: 1rem .8rem 2rem; }
  .hero { padding: 26px 22px; }
  .page-head { padding: 18px; gap: 14px; }
  .page-head span { font-size: 40px; }
}
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation:none !important; transition:none !important; } }
</style>
""", unsafe_allow_html=True)


def login_page():
    brand, form_side = st.columns([1.1, 1], gap="large")

    with brand:
        st.markdown(
            '<div class="panel"><h1>📚 Smart Study</h1>'
            '<h3>Turn your notes into practice.</h3>'
            '<p>One workspace for revision:</p>'
            '<ul><li>Quick study notes</li><li>Revision flashcards</li>'
            '<li>MCQ quizzes</li><li>AI chat tutor</li></ul></div>',
            unsafe_allow_html=True
        )

    with form_side:
        st.subheader("Welcome")

        login_tab, signup_tab = st.tabs(["🔑 Login", "🆕 Sign Up"])

        with login_tab:
            with st.form("login_form"):
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")

                if st.form_submit_button("Log In", type="primary"):
                    if db.check_user(username, password):
                        user = username.strip().lower()
                        file_name, saved = db.load_material(user)
                        st.session_state.user = user
                        st.session_state.display_name, st.session_state.profile_photo = db.get_profile(user)
                        st.session_state.profile_display_name = st.session_state.display_name
                        st.session_state.file_name = file_name
                        st.session_state.study_content = saved
                        st.session_state.saved_content = saved
                        st.session_state.quiz_score = len(db.quiz_history(user))
                        st.rerun()
                    else:
                        st.error("Incorrect username or password.")

        with signup_tab:
            with st.form("signup_form"):
                new_name = st.text_input("Choose a username")
                new_pass = st.text_input("Choose a password", type="password")
                confirm = st.text_input("Confirm password", type="password")

                if st.form_submit_button("Create Account", type="primary"):
                    if new_pass != confirm:
                        st.error("Passwords do not match.")
                    else:
                        error = db.create_user(new_name, new_pass)
                        if error:
                            st.error(error)
                        else:
                            st.success("Account created! Now log in from the Login tab.")


# Stop here until the user logs in
if not st.session_state.user:
    login_page()
    st.stop()


# =====================================
# HELPER FUNCTION
# =====================================

def get_sentences(text):
    return [
        s.strip()
        for s in re.split(r'(?<=[.!?])\s+|\n+', text)
        if len(s.strip()) > 30
    ]


# =====================================
# MCQ GENERATOR
# =====================================

def generate_mcqs(text, count=10):

    sentences = get_sentences(text)
    random.shuffle(sentences)

    questions = []

    for sentence in sentences:

        if len(questions) >= count:
            break

        words = re.findall(r'\b[A-Za-z]{4,}\b', sentence)

        if len(words) < 5:
            continue

        answer = random.choice(words)

        question = re.sub(
            r'\b' + re.escape(answer) + r'\b',
            "________",
            sentence,
            count=1
        )

        distractors = list(set(
            re.findall(r'\b[A-Za-z]{4,}\b', text)
        ))

        distractors = [
            w for w in distractors
            if w.lower() != answer.lower()
        ]

        random.shuffle(distractors)

        options = [answer] + distractors[:3]

        if len(options) < 4:
            continue

        random.shuffle(options)

        questions.append({
            "question": question,
            "options": options,
            "answer": answer
        })

    return questions


# =====================================
# EXAM PLAN AND FOCUS TIMER
# =====================================

def make_plan(topics, start, exam_day):
    """Spread topics over the days before the exam."""
    days = (exam_day - start).days
    plan = []

    for i in range(days):
        todays = topics[i * len(topics) // days:(i + 1) * len(topics) // days]
        plan.append((
            start + timedelta(days=i),
            ", ".join(todays) or "Revision"
        ))

    return plan


# Redraws only the timer every second, not the whole app
@st.fragment(run_every=1)
def show_timer():
    if not st.session_state.timer_end:
        st.info("Choose the minutes and press Start.")
        return

    left = int(st.session_state.timer_end - time.time())

    if left <= 0:
        st.session_state.timer_end = None
        st.session_state.focus_sessions += 1
        st.balloons()
        st.success("Session complete! Take a 5 minute break.")
        return

    st.markdown(f"# ⏳ {left // 60:02d}:{left % 60:02d}")


# =====================================
# YOUTUBE LINK CHECK
# =====================================

def youtube_url(link):
    """Return a standard YouTube URL, or None if the link is not valid."""
    link = link.strip()
    if "://" not in link:
        link = "https://" + link

    parts = urlparse(link)
    host = (parts.hostname or "").removeprefix("www.").removeprefix("m.")
    video_id = ""

    if host == "youtu.be":
        video_id = parts.path[1:]
    elif host == "youtube.com":
        if parts.path == "/watch":
            video_id = parse_qs(parts.query).get("v", [""])[0]
        elif parts.path.startswith(("/shorts/", "/live/", "/embed/")):
            video_id = parts.path.split("/")[2]

    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        return None

    return f"https://www.youtube.com/watch?v={video_id}"


# =====================================
# SIDEBAR
# =====================================

st.sidebar.title("📚 Smart Study")
st.sidebar.caption("YOUR PERSONAL STUDY STUDIO")
if st.session_state.profile_photo:
    st.sidebar.image(st.session_state.profile_photo, width=92)
st.sidebar.write(f"**{st.session_state.display_name or st.session_state.user.title()}**")
st.sidebar.caption("Keep learning, one session at a time.")

PAGES = {
    "Dashboard": ("🏠", "#6d28d9", "#db2777", ""),
    "Upload Material": ("📂", "#1d4ed8", "#0891b2", "Add a PDF or TXT file to begin."),
    "Video Link": ("🎬", "#9f1239", "#7c3aed", "Paste a YouTube link, get a summary and study material."),
    "AI Notes": ("📝", "#6d28d9", "#a21caf", "Quick study notes from your material."),
    "Flashcards": ("🎴", "#c2410c", "#d97706", "Revise one card at a time."),
    "MCQ Quiz": ("❓", "#047857", "#0d9488", "Test your knowledge."),
    "AI Chatbot": ("🤖", "#be185d", "#e11d48", "Ask your doubts."),
    "Teach Me Back": ("🧑‍🏫", "#4338ca", "#2563eb", "Explain a topic and get it checked."),
    "Focus Timer": ("⏱️", "#b91c1c", "#ea580c", "Study without distractions."),
    "Exam Planner": ("🗓️", "#0f766e", "#15803d", "A day-by-day plan until your exam."),
}
PAGES["My History"] = (
    "🗄️", "#334155", "#4f46e5", "Your data saved in the database."
)
PAGES["My Profile"] = ("\U0001F464", "#4f46e5", "#0891b2", "Manage your profile.")

menu = st.sidebar.radio(
    "Navigation",
    [
        "Dashboard",
        "Upload Material",
        "AI Notes",
        "Flashcards",
        "MCQ Quiz",
        "AI Chatbot",
        "Video Link",
        "Teach Me Back",
        "Focus Timer",
        "Exam Planner",
        "My History",
        "My Profile"
    ],
    key="menu",
    format_func=lambda page: f"{PAGES[page][0]}  {page}"
)

if st.sidebar.button("🚪 Logout"):
    # Clear everything so the next user cannot see this user's data
    st.session_state.clear()
    st.rerun()

content = st.session_state.study_content

if not st.session_state.get("welcomed"):
    st.toast(f"Welcome, {st.session_state.user.title()}!", icon="👋")
    st.session_state.welcomed = True


# =====================================
# DASHBOARD
# =====================================

# =====================================
# PAGE HEADER: own colour for every option
# =====================================

icon, color1, color2, subtitle = PAGES[menu]
gradient = f"linear-gradient(120deg, {color1}, {color2})"

if menu != "Dashboard":
    st.markdown(
        "<style>"
        f'[data-testid="stMain"] .stButton button {{ background: {gradient}; }}'
        f".page-head {{ background: {gradient}; }}"
        "</style>"
        f'<div class="page-head"><span>{icon}</span>'
        f"<div><h2>{menu}</h2><p>{subtitle}</p></div></div>",
        unsafe_allow_html=True
    )


if menu == "Dashboard":

    # Escape the username because it goes inside HTML
    name = html.escape(st.session_state.display_name or st.session_state.user.title())

    steps = {
        "Upload material": bool(content.strip()),
        "Generate notes": bool(st.session_state.notes),
        "Make flashcards": bool(st.session_state.flashcards),
        "Complete a quiz": st.session_state.quiz_score > 0,
    }
    done = sum(steps.values())
    percent = done * 100 // len(steps)

    st.markdown(
        '<div class="panel hero"><div>'
        f'<h1>Welcome back, {name} 🚀</h1>'
        f'<p>Learn smarter, not harder. {done} of {len(steps)} steps done.</p>'
        '</div>'
        '<div class="ring" style="background:conic-gradient('
        f'#fbbf24 {percent}%, rgba(255,255,255,.22) 0)">'
        f'<div>{percent}%</div></div></div>',
        unsafe_allow_html=True
    )

    stats = [
        ("📚 Study Materials", 1 if content.strip() else 0, "#2563eb,#06b6d4"),
        ("📝 Notes", len(st.session_state.notes), "#7c3aed,#c026d3"),
        ("🎴 Flashcards", len(st.session_state.flashcards), "#ea580c,#f59e0b"),
        ("🏆 Quizzes", st.session_state.quiz_score, "#059669,#14b8a6"),
    ]

    st.markdown(
        '<div class="stats">' + "".join(
            f'<div class="stat" style="background:linear-gradient(135deg,{colors})">'
            f'{label}<b>{value}</b></div>'
            for label, value, colors in stats
        ) + '</div>',
        unsafe_allow_html=True
    )

    st.subheader("Your study tools")

    tools = [
        ("📂", "Upload", "Add a PDF or TXT file", "Upload Material", "#2563eb"),
        ("📝", "Notes", "Key lines from your file", "AI Notes", "#7c3aed"),
        ("🎴", "Flashcards", "Revise card by card", "Flashcards", "#ea580c"),
        ("❓", "MCQ Quiz", "Test what you remember", "MCQ Quiz", "#059669"),
        ("🤖", "AI Chatbot", "Ask any doubt", "AI Chatbot", "#db2777"),
    ]

    def open_page(page):
        st.session_state.menu = page

    for column, (icon, title, text, page, color) in zip(st.columns(5), tools):
        with column:
            st.markdown(
                f'<div class="card" style="--c:{color}"><span>{icon}</span>'
                f'<b>{title}</b><small>{text}</small></div>',
                unsafe_allow_html=True
            )
            st.button(
                "Open →", key=f"open_{page}",
                on_click=open_page, args=(page,)
            )

    left, right = st.columns([1.5, 1], gap="large")

    with left:
        st.subheader("Today's checklist")
        for step, finished in steps.items():
            st.write(("✅ " if finished else "⬜ ") + step)

    with right:
        st.subheader("Study tip")
        st.info("Close your notes and explain the topic in your own words.")

        with st.popover("💡 More tips"):
            st.write("Study for 25 minutes, then take a 5 minute break.")
            st.write("Revise flashcards again the next day.")
            st.write("Retry the questions you got wrong.")


# =====================================
# UPLOAD MATERIAL
# =====================================

elif menu == "Upload Material":


    uploaded_file = st.file_uploader(
        "Choose your study file",
        type=["pdf", "txt"]
    )

    if uploaded_file:

        try:

            if uploaded_file.name.lower().endswith(".pdf"):

                reader = PdfReader(uploaded_file)

                text = ""

                for page in reader.pages:
                    text += page.extract_text() or ""

            else:

                text = uploaded_file.getvalue().decode(
                    "utf-8",
                    errors="ignore"
                )

            if text.strip():

                st.session_state.study_content = text
                st.session_state.file_name = uploaded_file.name

                # Reset old generated content
                st.session_state.notes = []
                st.session_state.flashcards = []
                st.session_state.quiz_questions = []
                st.session_state.quiz_answers = {}
                st.session_state.quiz_submitted = False
                st.session_state.chat_history = []

                st.success("File uploaded successfully!")
                st.toast("Study material is ready", icon="📂")

                st.write("File Name:", uploaded_file.name)
                st.write("File Size:", uploaded_file.size, "bytes")

                st.subheader("📖 Extracted Text")

                st.text_area(
                    "Your study material",
                    text,
                    height=300
                )

            else:

                st.warning("No readable text found.")

        except Exception as e:

            st.error(f"Error reading file: {e}")

    elif content.strip():

        st.success(f"Saved file: {st.session_state.file_name}")

        with st.expander("📖 View extracted text"):
            st.text(content[:5000])

        if st.button("🗑️ Remove File"):
            st.session_state.study_content = ""
            st.session_state.file_name = ""
            st.session_state.notes = []
            st.session_state.flashcards = []
            st.session_state.quiz_questions = []
            st.session_state.quiz_answers = {}
            st.session_state.quiz_submitted = False
            st.rerun()


# =====================================
# AI NOTES
# =====================================

elif menu == "AI Notes":



    if not content.strip():

        st.warning("Please upload study material first.")

    else:

        if st.button("Generate Notes"):

            sentences = get_sentences(content)

            st.session_state.notes = sentences[:10]
            st.toast("Notes are ready", icon="📝")

        if st.session_state.notes:

            st.subheader("📚 Your Study Notes")

            for i, sentence in enumerate(
                st.session_state.notes, 1
            ):

                st.markdown(f"**{i}.** {sentence}")

            st.success("Notes generated successfully!")


# =====================================
# FLASHCARDS
# =====================================

elif menu == "Flashcards":



    if not content.strip():

        st.warning("Please upload study material first.")

    else:

        if st.button("Generate Flashcards"):

            sentences = get_sentences(content)

            random.shuffle(sentences)

            st.session_state.flashcards = sentences[:10]
            st.toast("Flashcards are ready", icon="🎴")

        for i, card in enumerate(
            st.session_state.flashcards
        ):

            with st.expander(f"Flashcard {i+1}"):

                st.write(card)


# =====================================
# MCQ QUIZ
# =====================================

elif menu == "MCQ Quiz":



    if not content.strip():

        st.warning("📂 Please upload study material first!")

    else:

        st.info("Questions will be generated from your uploaded material.")

        if st.button("🎯 Generate New Quiz"):

            st.session_state.quiz_questions = generate_mcqs(
                content, 10
            )

            st.session_state.quiz_answers = {}
            st.session_state.quiz_submitted = False
            st.session_state.quiz_id += 1

            st.rerun()

        questions = st.session_state.quiz_questions

        if not questions:

            st.info("Click Generate New Quiz to start.")

        else:

            st.subheader("📝 Answer the Questions")

            for i, q in enumerate(questions):

                st.markdown(
                    f"### Q{i+1}. {q['question']}"
                )

                selected = st.radio(
                    "Choose your answer:",
                    q["options"],
                    index=None,
                    key=f"ans_{st.session_state.quiz_id}_{i}",
                    disabled=st.session_state.quiz_submitted
                )

                st.session_state.quiz_answers[i] = selected

            if st.button(
                "Submit Quiz",
                disabled=st.session_state.quiz_submitted
            ):

                answers = [
                    st.session_state.quiz_answers.get(i)
                    for i in range(len(questions))
                ]

                if any(a is None for a in answers):

                    st.warning("Please answer all questions first.")

                else:

                    score = sum(
                        answers[i] == questions[i]["answer"]
                        for i in range(len(questions))
                    )

                    st.session_state.quiz_score += 1
                    st.session_state.quiz_submitted = True
                    st.session_state.last_quiz_score = score
                    st.session_state.celebrate = True
                    db.save_quiz(st.session_state.user, score, len(questions))

                    st.rerun()

            if st.session_state.quiz_submitted:

                score = st.session_state.last_quiz_score

                st.success(
                    f"🎉 Your Score: {score}/{len(questions)}"
                )

                # Pop-up and balloons only once per submission
                if st.session_state.pop("celebrate", False):
                    if score / len(questions) >= 0.7:
                        st.balloons()
                        st.toast("Great score!", icon="🏆")
                    else:
                        st.toast("Keep practising, try again", icon="💪")

                st.subheader("✅ Answer Review")

                for i, q in enumerate(questions):

                    answer = st.session_state.quiz_answers[i]

                    if answer == q["answer"]:

                        st.write(f"Q{i+1}: Correct! ✅")

                    else:

                        st.write(
                            f"Q{i+1}: Correct answer: "
                            f"{q['answer']} ❌"
                        )


# =====================================
# AI CHATBOT - GENERAL PURPOSE AI
# =====================================

elif menu == "AI Chatbot":



    if not client:

        st.error(
            "Gemini API key not found. "
            "Please check your .env file."
        )

    else:

        # Display previous chat messages
        for message in st.session_state.chat_history:

            with st.chat_message(message["role"]):
                st.write(message["content"])

        question = st.chat_input(
            "Ask me anything..."
        )

        if question:

            # Get previous conversation before adding new question
            previous_messages = st.session_state.chat_history[-10:]

            # Save user question
            st.session_state.chat_history.append({
                "role": "user",
                "content": question
            })

            with st.chat_message("user"):
                st.write(question)

            with st.chat_message("assistant"):

                with st.spinner("AI is thinking..."):

                    try:

                        # Study material is optional
                        study_material = (
                            content[:20000]
                            if content.strip()
                            else "No study material uploaded."
                        )

                        # Previous conversation context
                        conversation_context = "\n".join(
                            [
                                f"{msg['role']}: {msg['content']}"
                                for msg in previous_messages
                            ]
                        )

                        prompt = f"""
You are Smart Study Assistant,
an intelligent, friendly and helpful AI tutor.

You are a GENERAL PURPOSE AI assistant.

You must answer questions on different topics,
not only questions related to uploaded study material.

You can help with:

1. Programming and Coding
2. Python, Java, C and C++
3. Data Structures and Algorithms
4. Mathematics
5. Science
6. History and Geography
7. English and Grammar
8. General Knowledge
9. Computer Science
10. Education and Technology
11. Logical Reasoning
12. Everyday Questions

IMPORTANT INSTRUCTIONS:

1. Answer questions on ANY topic using
   your general knowledge.

2. Never require the student to upload a PDF
   before answering questions.

3. If uploaded study material is relevant,
   use it to provide a better answer.

4. If information is not available in the uploaded
   material, use your general knowledge.

5. Do not restrict your answers to uploaded material.

6. Explain concepts in simple and easy language.

7. Give practical examples wherever useful.

8. For coding questions, provide code and
   explain it step by step.

9. For mathematics, show calculations step by step.

10. For definitions, provide clear meanings
    and examples.

11. If you are uncertain about an answer,
    clearly mention it instead of guessing.

12. Maintain context from previous conversation
    when answering follow-up questions.

13. Be polite, friendly and supportive.

14. Do not make up facts or sources.

15. For current or changing information,
    mention when your knowledge may be outdated.

UPLOADED STUDY MATERIAL:

{study_material}

PREVIOUS CONVERSATION:

{conversation_context}

STUDENT QUESTION:

{question}

Now provide a clear, useful and detailed answer.
"""

                        response = client.models.generate_content(
                            model="gemini-3.5-flash-lite",
                            contents=prompt
                        )

                        answer = (
                            response.text
                            or "No response received."
                        )

                        st.write(answer)

                        # Save AI response in chat history
                        st.session_state.chat_history.append({
                            "role": "assistant",
                            "content": answer
                        })

                    except Exception as e:

                        st.error(f"Gemini Error: {e}")


# =====================================
# TEACH ME BACK
# =====================================

elif menu == "Teach Me Back":


    if not client:

        st.error("Gemini API key not found. Please check your .env file.")

    else:

        topic = st.text_input(
            "Topic", placeholder="Example: What is a stack?", key="tmb_topic"
        )
        explanation = st.text_area(
            "Your explanation", height=180, key="tmb_text"
        )

        if st.button("Check My Understanding"):

            if not topic.strip() or not explanation.strip():

                st.warning("Please enter both the topic and your explanation.")

            else:

                prompt = (
                    "You are a friendly teacher. Check the student's explanation. "
                    "Reply in simple English with: a score out of 10, what is "
                    "correct, what is wrong or missing, and one follow-up question."
                    f"\n\nTopic: {topic}\n\nExplanation: {explanation}"
                )

                with st.spinner("Checking..."):

                    try:

                        response = client.models.generate_content(
                            model="gemini-3.5-flash-lite",
                            contents=prompt
                        )

                        st.session_state.feedback = (
                            response.text or "No response received."
                        )

                    except Exception as e:

                        st.error(f"Gemini Error: {e}")


        if st.session_state.feedback:
            st.markdown(st.session_state.feedback)


# =====================================
# FOCUS TIMER
# =====================================

elif menu == "Focus Timer":


    minutes = st.slider("Minutes", 1, 60, key="minutes")

    start_col, stop_col = st.columns(2)

    if start_col.button("▶️ Start"):
        st.session_state.timer_end = time.time() + minutes * 60

    if stop_col.button("⏹️ Stop"):
        st.session_state.timer_end = None

    show_timer()

    st.write(f"Sessions completed: {st.session_state.focus_sessions}")


# =====================================
# EXAM PLANNER
# =====================================

elif menu == "Exam Planner":


    exam_day = st.date_input(
        "Exam date",
        key="exam_day",
        min_value=date.today() + timedelta(days=1),
        max_value=date.today() + timedelta(days=365)
    )

    topics_text = st.text_area(
        "Topics (one per line)", height=180, key="topics_text"
    )

    if st.button("Make My Plan"):

        topics = [t.strip() for t in topics_text.splitlines() if t.strip()]

        if topics:
            st.session_state.plan = make_plan(topics, date.today(), exam_day)
        else:
            st.warning("Please enter at least one topic.")

    if st.session_state.plan:

        st.subheader(f"📌 {len(st.session_state.plan)} days to go")

        for day, work in st.session_state.plan:
            st.write(f"**{day.strftime('%d %b, %a')}**: {work}")


# =====================================
# VIDEO LINK
# =====================================

elif menu == "Video Link":

    if not client:

        st.error("Gemini API key not found. Please check your .env file.")

    else:

        link = st.text_input(
            "YouTube video link",
            placeholder="https://www.youtube.com/watch?v=...",
            key="video_url"
        )

        if st.button("✨ Create Study Material"):

            url = youtube_url(link)

            if not url:

                st.warning("Please paste a valid YouTube video link.")

            else:

                # Do not show an old video's result if this one fails
                st.session_state.video_result = ""

                prompt = (
                    "Watch this video and create study material in simple "
                    "English with these headings: Summary, Key Points, "
                    "Detailed Notes, Important Terms, Practice Questions with "
                    "Answers. Use only what is in the video."
                )

                with st.spinner("Watching the video... this can take a minute."):

                    try:

                        response = client.models.generate_content(
                            model="gemini-3.5-flash-lite",
                            contents=types.Content(parts=[
                                types.Part(
                                    file_data=types.FileData(file_uri=url)
                                ),
                                types.Part(text=prompt)
                            ])
                        )

                        st.session_state.video_result = response.text or ""

                        if not st.session_state.video_result:
                            st.warning("No response received.")

                    except Exception as e:

                        st.error(f"Gemini Error: {e}")

        result = st.session_state.video_result

        if result:

            st.markdown(result)

            st.download_button(
                "⬇️ Download Notes", result, file_name="video_notes.txt"
            )

            if st.button("📚 Use as Study Material"):

                # Remove markdown symbols so quiz and flashcards look clean
                st.session_state.study_content = re.sub(r"[*#`]+", "", result)
                st.session_state.file_name = "Video notes"
                st.session_state.notes = []
                st.session_state.flashcards = []
                st.session_state.quiz_questions = []
                st.session_state.quiz_answers = {}
                st.session_state.quiz_submitted = False
                st.session_state.chat_history = []

                st.success("Saved! Now open Flashcards, MCQ Quiz or AI Chatbot.")


# =====================================
# MY PROFILE
# =====================================

elif menu == "My Profile":

    st.markdown('<div class="profile-kicker">STUDY STUDIO / ACCOUNT</div>', unsafe_allow_html=True)
    st.title("Your profile")
    st.caption("Make this study space feel like yours.")
    photo_col, form_col = st.columns([1, 1.7], gap="large")

    with photo_col:
        st.markdown('<div class="profile-card">', unsafe_allow_html=True)
        if st.session_state.profile_photo:
            st.image(st.session_state.profile_photo, width=180)
        else:
            initial = html.escape((st.session_state.display_name or st.session_state.user)[:1].upper())
            st.markdown(f'<div class="avatar-empty">{initial}</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

    with form_col:
        st.markdown('<div class="profile-card">', unsafe_allow_html=True)
        st.text_input("Username", value=st.session_state.user, disabled=True)
        photo_file = st.file_uploader(
            "Profile photo", type=["png", "jpg", "jpeg", "webp"],
            help="Choose a square or portrait image up to 2 MB. It is resized and saved in this app's local database."
        )
        photo_bytes = None
        photo_error = None
        if photo_file is not None:
            raw_photo = photo_file.getvalue()
            if len(raw_photo) > 2 * 1024 * 1024:
                photo_error = "Photo must be 2 MB or smaller."
            else:
                try:
                    avatar = ImageOps.fit(
                        Image.open(io.BytesIO(raw_photo)).convert("RGB"),
                        (384, 384), method=Image.Resampling.LANCZOS
                    )
                    photo_buffer = io.BytesIO()
                    avatar.save(photo_buffer, format="JPEG", quality=86, optimize=True)
                    photo_bytes = photo_buffer.getvalue()
                    st.image(photo_bytes, caption="Photo preview", width=150)
                except Exception:
                    photo_error = "That image could not be opened. Try a JPG or PNG photo."

        with st.form("profile_form"):
            display_name = st.text_input(
                "Display name", max_chars=40, key="profile_display_name",
                help="This name appears on your dashboard and in the sidebar."
            )
            saved = st.form_submit_button("Save profile", type="primary")

        if saved:
            display_name = display_name.strip()
            if photo_error:
                st.error(photo_error)
            elif not display_name:
                st.error("Please enter a display name.")
            else:
                db.update_profile(st.session_state.user, display_name, photo_bytes)
                st.session_state.display_name = display_name
                if photo_bytes is not None:
                    st.session_state.profile_photo = photo_bytes
                st.success("Profile saved to your local database.")
                st.rerun()
        if photo_error:
            st.warning(photo_error)
        st.markdown('</div>', unsafe_allow_html=True)


# =====================================
# MY HISTORY (read from the database)
# =====================================

elif menu == "My History":

    history = db.quiz_history(st.session_state.user)
    file_name, saved = db.load_material(st.session_state.user)

    st.success("Database connected: study.db")
    st.write(f"Saved study material: {file_name if saved else 'None'}")
    st.subheader("Quiz history")

    if history:

        st.table([
            {"Date and time": taken_at, "Score": f"{score}/{total}"}
            for taken_at, score, total in history
        ])

    else:

        st.info("No quiz submitted yet.")


# =====================================
# SAVE STUDY MATERIAL WHEN IT CHANGES
# =====================================

if st.session_state.study_content != st.session_state.saved_content:

    db.save_material(
        st.session_state.user,
        st.session_state.file_name,
        st.session_state.study_content
    )
    st.session_state.saved_content = st.session_state.study_content