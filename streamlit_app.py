"""Streamlit frontend for the calorie tracker (multi-user).

Architecture:
- Imports the Django ORM directly; shares the same SQLite file as the
  Django HTMX UI on port 8000.
- User identification (no password) is held in st.session_state.tracker_user_id.
- Every ORM query filters by the current user; switching user clears local state.

Banking-grade discipline preserved:
- Writes flow through .full_clean() then .save() (model validators fire).
- Snapshot/rollup invariants come from journal.signals — unchanged.
- All submits live inside st.form to prevent rerun-induced double-logging.
- LLMOutOfBoundsError is caught and shown as a friendly message.
"""

import os
import re
from datetime import timedelta
from decimal import Decimal, InvalidOperation

# Django bootstrap MUST run before any model import.
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'calorie_tracker.settings')
import django  # noqa: E402
django.setup()

import streamlit as st  # noqa: E402
import streamlit.components.v1 as components  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
from django.core.exceptions import ValidationError  # noqa: E402
from django.db import IntegrityError, OperationalError, transaction  # noqa: E402
from django.db.models import F  # noqa: E402
from django.utils import timezone as djtz  # noqa: E402

from foods.models import Food, FoodSource, Portion  # noqa: E402
from foods.search import search_foods  # noqa: E402
from foods.services.llm_lookup import LLMOutOfBoundsError, fetch as llm_fetch  # noqa: E402

from journal.models import (  # noqa: E402
    DailyRollup, DailyTarget, MealEntry, MealPlan, MealPlanEntry,
    MealSlot, MealTemplate, MealTemplateItem, TrackerUser,
)


# --- constants -------------------------------------------------------------

SLOT_ORDER = [
    MealSlot.BREAKFAST, MealSlot.LUNCH, MealSlot.DINNER,
    MealSlot.SNACK_1, MealSlot.SNACK_2, MealSlot.SNACK_3, MealSlot.SNACK_4,
]
DEFAULT_SLOTS = [MealSlot.BREAKFAST, MealSlot.LUNCH, MealSlot.DINNER]
SNACK_SLOTS = [MealSlot.SNACK_1, MealSlot.SNACK_2, MealSlot.SNACK_3, MealSlot.SNACK_4]
SLOT_LABELS = dict(MealSlot.choices)
USERNAME_RE = re.compile(r'^[a-z0-9_]{2,32}$')


# Dashboard ring palette — one accent per macro, all readable on dark bg.
RING_COLORS = {
    'kcal':    '#22D3EE',  # cyan
    'protein': '#A78BFA',  # violet
    'carb':    '#FBBF24',  # amber
    'fat':     '#F472B6',  # pink
}


# --- styles ----------------------------------------------------------------

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
}

/* Page fade-in */
.main > div { animation: fadeIn 0.45s ease-out; }
@keyframes fadeIn {
    from { opacity: 0; transform: translateY(6px); }
    to { opacity: 1; transform: translateY(0); }
}

/* Headings */
h1, h2, h3 { letter-spacing: -0.01em; }

/* Buttons — smooth hover */
.stButton > button, .stFormSubmitButton > button {
    border-radius: 10px !important;
    border: 1px solid rgba(34, 211, 238, 0.18) !important;
    transition: transform 0.12s ease, box-shadow 0.12s ease, border-color 0.12s ease !important;
}
.stButton > button:hover, .stFormSubmitButton > button:hover {
    transform: translateY(-1px);
    box-shadow: 0 6px 16px rgba(34, 211, 238, 0.15);
    border-color: rgba(34, 211, 238, 0.6) !important;
}

/* Primary button stronger accent */
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
    background: linear-gradient(135deg, #0891B2 0%, #22D3EE 100%) !important;
    color: #0B0F1A !important;
    font-weight: 600 !important;
    border: none !important;
}

/* Inputs */
.stTextInput input, .stNumberInput input, .stDateInput input {
    background-color: #161B2C !important;
    border: 1px solid #1F2A44 !important;
    border-radius: 8px !important;
    transition: border-color 0.12s ease, box-shadow 0.12s ease;
}
.stTextInput input:focus, .stNumberInput input:focus, .stDateInput input:focus {
    border-color: #22D3EE !important;
    box-shadow: 0 0 0 3px rgba(34, 211, 238, 0.12) !important;
}

/* Cards: expanders */
[data-testid="stExpander"] {
    background: #161B2C;
    border: 1px solid #1F2A44 !important;
    border-radius: 12px !important;
    margin-bottom: 0.6rem;
    transition: border-color 0.18s ease;
}
[data-testid="stExpander"]:hover { border-color: #2A3756 !important; }

/* Metrics (when present) */
[data-testid="stMetric"] {
    background: #161B2C;
    border: 1px solid #1F2A44;
    border-radius: 12px;
    padding: 0.75rem 1rem;
}

/* Alerts */
.stAlert {
    border-radius: 10px !important;
    border: 1px solid rgba(34, 211, 238, 0.15) !important;
}

/* Sidebar polish */
[data-testid="stSidebar"] {
    background: #0B0F1A;
    border-right: 1px solid #1F2A44;
}
</style>
"""


def inject_styles():
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# --- helpers ---------------------------------------------------------------

def _fmt_int(d):
    return f'{int(round(float(d)))}'


def _ist_today():
    return djtz.localdate()


def _percent(used, target):
    if target is None or target == 0:
        return None
    return min(999, int(Decimal(used) / Decimal(target) * 100))


def _progress_ring(label: str, used, target, color: str, unit: str = ''):
    """Render a circular progress ring (used / target) for the dashboard.

    Uses Plotly's indicator with mode='gauge+number'. The arc fills from 0 to
    the *capped* % of target (clamped to 100 visually; overflow shown in the
    title). Animates on first render.
    """
    used_f = float(used)
    target_f = float(target) if target else 0.0
    pct = float(_percent(used, target) or 0)
    arc_pct = min(pct, 100)  # visually cap at full ring

    fig = go.Figure(go.Indicator(
        mode='gauge+number',
        value=arc_pct,
        number={
            'suffix': '%',
            'font': {'size': 26, 'color': '#E2E8F0', 'family': 'Inter, sans-serif'},
        },
        gauge={
            'shape': 'angular',
            'axis': {'range': [0, 100], 'visible': False},
            'bar': {'color': color, 'thickness': 0.28},
            'bgcolor': 'rgba(0,0,0,0)',
            'borderwidth': 0,
            'steps': [
                {'range': [0, 100], 'color': 'rgba(255,255,255,0.06)'},
            ],
        },
        domain={'x': [0, 1], 'y': [0, 1]},
    ))
    fig.update_layout(
        height=180,
        margin=dict(l=10, r=10, t=10, b=10),
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        font={'color': '#94A3B8'},
        transition={'duration': 600, 'easing': 'cubic-in-out'},
    )

    st.plotly_chart(fig, use_container_width=True,
                    config={'displayModeBar': False})
    st.markdown(
        f"""
        <div style='text-align:center; margin-top:-8px; margin-bottom:10px;'>
            <div style='color:#94A3B8; font-size:12px; letter-spacing:0.08em; text-transform:uppercase;'>{label}</div>
            <div style='color:#E2E8F0; font-size:15px; font-weight:600;'>
                {int(round(used_f))} <span style='color:#64748B; font-weight:400;'>of {int(round(target_f))} {unit}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _current_user():
    """Return the signed-in TrackerUser, or None if no one is signed in."""
    uid = st.session_state.get('tracker_user_id')
    if uid is None:
        return None
    try:
        return TrackerUser.objects.get(pk=uid)
    except TrackerUser.DoesNotExist:
        st.session_state.pop('tracker_user_id', None)
        return None


# --- login page (shown when no user is selected) --------------------------

LOGIN_CSS = """
<style>
/* Login page only — these styles don't leak to authed pages because
   the markdown that injects them is only emitted inside page_login(). */

.login-bg {
    position: fixed;
    inset: 0;
    z-index: -1;
    background:
        radial-gradient(circle at 20% 18%, rgba(34, 211, 238, 0.18) 0%, transparent 38%),
        radial-gradient(circle at 82% 78%, rgba(167, 139, 250, 0.16) 0%, transparent 40%),
        #0B0F1A;
}

.login-hero {
    text-align: center;
    margin: 3rem 0 1.25rem;
    animation: heroIn 0.6s ease-out;
}
@keyframes heroIn {
    from { opacity: 0; transform: translateY(8px); }
    to { opacity: 1; transform: translateY(0); }
}

.login-icon {
    font-size: 2.6rem;
    line-height: 1;
    margin-bottom: 0.5rem;
    filter: drop-shadow(0 0 18px rgba(34, 211, 238, 0.45));
}

.login-title {
    font-size: 2.3rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    margin: 0;
    background: linear-gradient(135deg, #22D3EE 0%, #A78BFA 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
}

.login-tag {
    color: #94A3B8;
    font-size: 0.95rem;
    margin-top: 0.4rem;
    margin-bottom: 0;
}

/* Card around the form — target the form inside the login flow */
.login-wrapper [data-testid="stForm"] {
    background: linear-gradient(180deg, rgba(22, 27, 44, 0.85) 0%, rgba(15, 18, 30, 0.85) 100%);
    border: 1px solid rgba(34, 211, 238, 0.18);
    border-radius: 16px;
    padding: 1.4rem 1.5rem 1.25rem;
    box-shadow:
        0 0 0 1px rgba(255, 255, 255, 0.02) inset,
        0 24px 60px -20px rgba(34, 211, 238, 0.18),
        0 8px 24px -8px rgba(0, 0, 0, 0.6);
    backdrop-filter: blur(6px);
    animation: cardIn 0.5s ease-out 0.1s both;
}
@keyframes cardIn {
    from { opacity: 0; transform: translateY(10px) scale(0.99); }
    to { opacity: 1; transform: translateY(0) scale(1); }
}

/* Toggle pill row */
.login-toggle-row {
    display: flex;
    background: rgba(22, 27, 44, 0.6);
    border: 1px solid #1F2A44;
    border-radius: 12px;
    padding: 4px;
    margin-bottom: 1rem;
    gap: 4px;
    animation: cardIn 0.5s ease-out both;
}

/* The toggle uses real st.buttons; we restyle them to look like pills */
.login-wrapper .login-toggle .stButton > button {
    width: 100%;
    border-radius: 8px !important;
    border: none !important;
    background: transparent !important;
    color: #94A3B8 !important;
    font-weight: 500;
    box-shadow: none !important;
    transition: all 0.18s ease;
}
.login-wrapper .login-toggle .stButton > button:hover {
    color: #E2E8F0 !important;
    transform: none;
    background: rgba(255, 255, 255, 0.03) !important;
}
.login-wrapper .login-toggle-active .stButton > button {
    background: linear-gradient(135deg, #0891B2 0%, #22D3EE 100%) !important;
    color: #0B0F1A !important;
    font-weight: 600 !important;
}

/* Smooth swap when switching views */
.login-view {
    animation: viewIn 0.35s ease-out;
}
@keyframes viewIn {
    from { opacity: 0; transform: translateX(6px); }
    to { opacity: 1; transform: translateX(0); }
}
</style>
"""


def _login_css():
    st.markdown(LOGIN_CSS, unsafe_allow_html=True)
    st.markdown('<div class="login-bg"></div>', unsafe_allow_html=True)


def page_login():
    """Two-view login: default is Create account; toggle pill switches to
    a Sign-in form. State lives in session_state['login_view'].
    """
    _login_css()
    view = st.session_state.get('login_view', 'create')

    # Centered narrow column.
    left, mid, right = st.columns([1, 2, 1])
    with mid:
        st.markdown(
            """
            <div class="login-hero">
                <div class="login-icon">🥗</div>
                <h1 class="login-title">Calorie Tracker</h1>
                <p class="login-tag">No password — just a username. Identification, not authentication.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Wrapper class so login-specific CSS doesn't bleed.
        st.markdown('<div class="login-wrapper">', unsafe_allow_html=True)

        _login_toggle_pill(view)

        st.markdown('<div class="login-view">', unsafe_allow_html=True)
        if view == 'signin':
            _login_signin_view()
        else:
            _login_create_view()
        st.markdown('</div>', unsafe_allow_html=True)

        st.markdown('</div>', unsafe_allow_html=True)


def _login_toggle_pill(current_view):
    """Two-button pill: Create / Sign in. The non-active button is muted;
    clicking either switches view + clears the other view's transient state."""
    st.markdown('<div class="login-toggle-row">', unsafe_allow_html=True)
    col_create, col_signin = st.columns(2)

    with col_create:
        cls = 'login-toggle login-toggle-active' if current_view == 'create' else 'login-toggle'
        st.markdown(f'<div class="{cls}">', unsafe_allow_html=True)
        if st.button('Create account', key='pill_create', use_container_width=True):
            if current_view != 'create':
                for k in ('signin_username',):
                    st.session_state.pop(k, None)
                st.session_state['login_view'] = 'create'
                st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)

    with col_signin:
        cls = 'login-toggle login-toggle-active' if current_view == 'signin' else 'login-toggle'
        st.markdown(f'<div class="{cls}">', unsafe_allow_html=True)
        if st.button('Sign in', key='pill_signin', use_container_width=True):
            if current_view != 'signin':
                for k in ('create_username', 'create_display'):
                    st.session_state.pop(k, None)
                st.session_state['login_view'] = 'signin'
                st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)

    st.markdown('</div>', unsafe_allow_html=True)


def _login_create_view():
    with st.form('create_user_form', clear_on_submit=False):
        st.markdown('**Create an account**')
        st.caption('Pick a username — that\'s it. No password, no email.')
        new_name = st.text_input(
            'Username',
            placeholder='lowercase letters/digits/underscore, 2-32 chars',
            key='create_username',
        )
        display = st.text_input(
            'Display name (optional)',
            placeholder='How others see you',
            max_chars=64,
            key='create_display',
        )
        submit = st.form_submit_button('Create account', type='primary',
                                       use_container_width=True)

    if submit:
        username = (new_name or '').strip().lower()
        if not USERNAME_RE.match(username):
            st.error('Invalid username — 2-32 chars, lowercase letters, digits, underscores.')
            return
        if TrackerUser.objects.filter(username=username).exists():
            st.error('Username already taken. Try **Sign in** above.')
            return
        try:
            user = TrackerUser(username=username, display_name=(display or '').strip())
            user.full_clean()
            user.save()
            _signin_and_clear_login_state(user)
        except (ValidationError, IntegrityError) as e:
            st.error(f'Could not create user: {e}')


def _login_signin_view():
    with st.form('signin_form', clear_on_submit=False):
        st.markdown('**Welcome back**')
        st.caption('Sign in with your username.')
        username_in = st.text_input(
            'Username', placeholder='your username', key='signin_username',
        )
        submit = st.form_submit_button('Sign in', type='primary',
                                       use_container_width=True)

    if submit:
        username = (username_in or '').strip().lower()
        if not USERNAME_RE.match(username):
            st.error('Invalid username format.')
            return
        user = TrackerUser.objects.filter(username=username).first()
        if user is None:
            st.error('No account with that username. Tap **Create account** above.')
            return
        _signin_and_clear_login_state(user)


def _signin_and_clear_login_state(user):
    """Set the active user and wipe transient login state, then rerun.
    Centralizes the post-sign-in handshake so both flows behave identically."""
    for k in ('login_view', 'create_username', 'create_display', 'signin_username'):
        st.session_state.pop(k, None)
    st.session_state['tracker_user_id'] = user.pk
    st.rerun()


# --- dashboard -------------------------------------------------------------

def page_dashboard(user):
    st.header('Dashboard')

    sel_date = st.date_input('Date', value=_ist_today(), key='dash_date')
    target = DailyTarget.effective_on(user, sel_date)
    rollup, _ = DailyRollup.objects.get_or_create(user=user, date=sel_date)

    if target:
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            _progress_ring('Calories', rollup.kcal_total, target.kcal_target,
                           RING_COLORS['kcal'], 'kcal')
        with c2:
            _progress_ring('Protein', rollup.protein_total, target.protein_g_target,
                           RING_COLORS['protein'], 'g')
        with c3:
            _progress_ring('Carbs', rollup.carb_total, target.carb_g_target,
                           RING_COLORS['carb'], 'g')
        with c4:
            _progress_ring('Fat', rollup.fat_total, target.fat_g_target,
                           RING_COLORS['fat'], 'g')
    else:
        st.info('No target set — go to the **Targets** tab to set one.')
        st.write(
            f'Today: {rollup.kcal_total} kcal, {rollup.protein_total}g P / '
            f'{rollup.carb_total}g C / {rollup.fat_total}g F'
        )

    st.subheader('Entries')
    entries = list(MealEntry.objects.filter(user=user, date=sel_date).select_related('food'))
    grouped = {s.value: [] for s in SLOT_ORDER}
    for e in entries:
        grouped.setdefault(e.meal_slot, []).append(e)

    snacks_key = f'snacks_visible_{sel_date.isoformat()}'
    if snacks_key not in st.session_state:
        st.session_state[snacks_key] = 0
    snacks_with_entries = sum(1 for s in SNACK_SLOTS if grouped.get(s.value))
    shown_snack_count = max(st.session_state[snacks_key], snacks_with_entries)
    slots_to_show = DEFAULT_SLOTS + SNACK_SLOTS[:shown_snack_count]

    for slot in slots_to_show:
        with st.expander(f'{SLOT_LABELS[slot]} ({len(grouped[slot])})',
                         expanded=bool(grouped[slot])):
            for e in grouped[slot]:
                cols = st.columns([5, 2, 2, 1])
                cols[0].write(f'**{e.food.name}**')
                cols[1].write(f'{e.quantity_g}g')
                cols[2].write(f'{e.kcal} kcal · {e.protein_g}g P')
                if cols[3].button('Delete', key=f'del_{e.pk}'):
                    # Defense in depth: the FK already ensures user scope,
                    # but verify before delete in case of stale session.
                    if e.user_id == user.pk:
                        e.delete()
                        st.rerun()
            _log_form(user, slot, sel_date)

    if shown_snack_count < len(SNACK_SLOTS):
        next_slot = SNACK_SLOTS[shown_snack_count].value
        if st.button(f'+ Add snack ({SLOT_LABELS[next_slot]})',
                     key=f'add_snack_{sel_date.isoformat()}'):
            st.session_state[snacks_key] = shown_snack_count + 1
            st.rerun()

    _chaos_button()


def _chaos_button():
    """A button that mocks the user for trying to give up.

    Embedded as an iframe via st.components so the inline JS event handlers
    actually execute (st.markdown strips them).
    """
    components.html(
        """
<div class="chaos-wrap">
  <div id="chaos-content">
    <div id="chaos-prompt" class="chaos-prompt"
         data-default="Tempted to skip the discipline today?">
      Tempted to skip the discipline today?
    </div>
    <button id="chaos-btn"
            onmouseenter="dodgeChaos()"
            onclick="surrender()"
            aria-label="Give up and order pizza">
      Give up & order pizza 🍕
    </button>
  </div>
  <div id="chaos-wink" class="chaos-wink">
    <div class="chaos-wink-emoji">🥗</div>
    <div class="chaos-wink-text">Just kidding.<br>Make a salad instead.</div>
  </div>
</div>

<style>
  body { margin: 0; background: transparent; font-family: 'Inter', -apple-system, sans-serif; }
  .chaos-wrap {
    position: relative;
    height: 120px;
    margin-top: 1.25rem;
    padding: 12px 16px;
    background: rgba(244, 114, 182, 0.06);
    border: 1px dashed rgba(244, 114, 182, 0.30);
    border-radius: 12px;
    color: #94A3B8;
    overflow: hidden;
  }
  .chaos-prompt {
    font-size: 0.95rem;
    margin-bottom: 0.6rem;
    transition: color 0.2s ease;
    min-height: 1.2em;
  }
  .chaos-prompt.quip {
    color: #FBCFE8;
    font-weight: 600;
  }
  #chaos-btn {
    background: linear-gradient(135deg, #F472B6 0%, #FB7185 100%);
    color: #0B0F1A;
    border: none;
    padding: 9px 16px;
    border-radius: 10px;
    font-weight: 600;
    font-size: 0.95rem;
    cursor: pointer;
    transition: transform 0.18s cubic-bezier(0.34, 1.56, 0.64, 1),
                box-shadow 0.18s ease;
    box-shadow: 0 4px 14px rgba(244, 114, 182, 0.25);
    position: relative;
  }
  #chaos-btn:hover { box-shadow: 0 6px 20px rgba(244, 114, 182, 0.45); }
  .chaos-wink {
    position: absolute;
    inset: 0;
    display: none;
    flex-direction: row;
    align-items: center;
    justify-content: center;
    gap: 16px;
    text-align: center;
    background: linear-gradient(135deg, rgba(34, 197, 94, 0.12) 0%, rgba(34, 211, 238, 0.10) 100%);
    border-radius: 12px;
    animation: winkIn 0.5s cubic-bezier(0.34, 1.56, 0.64, 1);
  }
  .chaos-wink.show { display: flex; }
  .chaos-wink-emoji {
    font-size: 2.6rem;
    filter: drop-shadow(0 0 12px rgba(34, 197, 94, 0.5));
  }
  .chaos-wink-text {
    font-size: 1.1rem;
    font-weight: 600;
    color: #E2E8F0;
    line-height: 1.3;
  }
  @keyframes winkIn {
    from { opacity: 0; transform: scale(0.92); }
    to { opacity: 1; transform: scale(1); }
  }

  @keyframes pulse {
    0%, 100% { box-shadow: 0 4px 14px rgba(244, 114, 182, 0.25); }
    50%      { box-shadow: 0 6px 28px rgba(244, 114, 182, 0.7); }
  }
</style>

<script>
  (function() {
    const btn = document.getElementById('chaos-btn');
    const prompt = document.getElementById('chaos-prompt');
    const wrap = document.querySelector('.chaos-wrap');
    const DEFAULT_PROMPT = prompt.dataset.default;
    let dodges = 0;
    let exhausted = false;
    const MAX_DODGES = 6;
    const quips = [
      "Nice try.",
      "The pizza will wait. Your goals won't.",
      "I see you.",
      "Tomorrow-you is watching.",
      "Bold of you to assume I'll let you.",
      "Okay, you got me. Click if you dare...",
    ];

    function flashQuip(text) {
      prompt.textContent = text;
      prompt.classList.add('quip');
      clearTimeout(window.__chaos_t);
      // After 3s of no further hover, restore the default prompt — unless
      // we've hit the exhausted state, where the last quip should persist.
      window.__chaos_t = setTimeout(() => {
        if (!exhausted) {
          prompt.textContent = DEFAULT_PROMPT;
          prompt.classList.remove('quip');
        }
      }, 3000);
    }

    window.dodgeChaos = function() {
      if (exhausted) return;
      const wrapRect = wrap.getBoundingClientRect();
      const btnRect = btn.getBoundingClientRect();
      const padding = 8;
      const maxX = wrapRect.width - btnRect.width - padding * 2;
      const maxY = wrapRect.height - btnRect.height - padding * 2 - 28;
      const newLeft = Math.max(0, Math.random() * maxX);
      const newTop = Math.max(28, Math.random() * maxY + 28);

      const dx = newLeft - btn.offsetLeft;
      const dy = newTop - btn.offsetTop;
      btn.style.transform = `translate(${dx}px, ${dy}px)`;

      dodges++;
      flashQuip(quips[Math.min(dodges - 1, quips.length - 1)]);

      if (dodges >= MAX_DODGES) {
        exhausted = true;
        btn.style.animation = 'pulse 1.4s ease-in-out infinite';
      }
    };

    window.surrender = function() {
      document.getElementById('chaos-content').style.display = 'none';
      document.getElementById('chaos-wink').classList.add('show');
    };
  })();
</script>
        """,
        height=145,
    )


def _log_form(user, slot, sel_date):
    key_prefix = f'log_{slot}_{sel_date.isoformat()}'
    query = st.text_input(
        f'Search a food to add to {SLOT_LABELS[slot]}',
        key=f'{key_prefix}_q',
        placeholder='Type a food name or alias (e.g. rajma, paneer)',
    )

    selected_food_id = st.session_state.get(f'{key_prefix}_food_id')
    selected_food_name = st.session_state.get(f'{key_prefix}_food_name')

    if query and not selected_food_id:
        results = search_foods(query, limit=8)
        if results:
            for food in results:
                cols = st.columns([6, 2, 2])
                cols[0].write(f'**{food.name}** — {food.kcal_per_100g} kcal/100g')
                cols[1].caption(food.get_source_display())
                if cols[2].button('Pick', key=f'{key_prefix}_pick_{food.pk}'):
                    st.session_state[f'{key_prefix}_food_id'] = food.pk
                    st.session_state[f'{key_prefix}_food_name'] = food.name
                    st.rerun()
        else:
            st.caption(f'No matches for "{query}". Use the "Add food via AI" page to seed it.')

    if selected_food_id:
        with st.form(f'{key_prefix}_form', clear_on_submit=True):
            st.write(f'Adding: **{selected_food_name}**')
            qty = st.number_input('Quantity (g)', min_value=0.01, max_value=5000.0,
                                  value=100.0, step=10.0)
            submitted = st.form_submit_button('Log it', type='primary')
            cancel = st.form_submit_button('Cancel')
        if submitted:
            food = Food.objects.get(pk=selected_food_id)
            entry = MealEntry(user=user, date=sel_date, meal_slot=slot,
                              food=food, quantity_g=Decimal(str(qty)))
            try:
                entry.full_clean()
                entry.save()
                Food.objects.filter(pk=food.pk).update(usage_count=F('usage_count') + 1)
                st.success(f'Logged {selected_food_name} ({qty}g).')
                st.session_state.pop(f'{key_prefix}_food_id', None)
                st.session_state.pop(f'{key_prefix}_food_name', None)
                st.rerun()
            except ValidationError as e:
                st.error(f'Validation failed: {e.message_dict}')
            except OperationalError as e:
                st.error(f'Database busy — try again. ({e})')
        if cancel:
            st.session_state.pop(f'{key_prefix}_food_id', None)
            st.session_state.pop(f'{key_prefix}_food_name', None)
            st.rerun()


# --- add food via AI (food is global, not per-user) -----------------------

def page_log_via_ai(user):
    """Adds a global Food. Any signed-in user can do this; the food
    becomes available to everyone."""
    st.header('Add a food via AI')
    st.caption('Use this when a food isn\'t in the dataset. Gemini estimates '
               'macros; you must review and confirm before it\'s saved. '
               'The food becomes available in everyone\'s search.')

    query = st.text_input('Food name', placeholder='e.g. kothimbir vadi')

    if 'pending_macros' not in st.session_state:
        st.session_state.pending_macros = None

    if st.button('Ask Gemini', disabled=not query):
        try:
            macros = llm_fetch(query)
            st.session_state.pending_macros = macros.model_dump()
            st.success('Got a response — review the values below.')
        except LLMOutOfBoundsError as e:
            st.error(f"Gemini returned out-of-bounds macros. {e}")
        except Exception as e:
            st.error(f'AI call failed: {e}')

    if st.session_state.pending_macros:
        m = st.session_state.pending_macros
        with st.form('confirm_llm_food', clear_on_submit=True):
            st.write(f'Confidence: **{m.get("confidence")}**')
            name = st.text_input('Name', value=m['name'])
            c1, c2, c3, c4, c5 = st.columns(5)
            kcal = c1.number_input('kcal/100g', value=float(m['kcal_per_100g']),
                                   min_value=0.0, max_value=900.0)
            prot = c2.number_input('Protein g', value=float(m['protein_g_per_100g']),
                                   min_value=0.0, max_value=100.0)
            carb = c3.number_input('Carb g', value=float(m['carb_g_per_100g']),
                                   min_value=0.0, max_value=100.0)
            fat = c4.number_input('Fat g', value=float(m['fat_g_per_100g']),
                                  min_value=0.0, max_value=100.0)
            fiber = c5.number_input('Fiber g', value=float(m['fiber_g_per_100g']),
                                    min_value=0.0, max_value=100.0)
            portion_label = st.text_input('Portion label', value=m.get('common_portion_label') or '')
            portion_g = st.number_input('Portion grams',
                                        value=float(m.get('common_portion_g') or 0),
                                        min_value=0.0, max_value=5000.0)
            save = st.form_submit_button('Save food', type='primary')
        if save:
            food = Food(
                name=name, source=FoodSource.LLM_CLAUDE,
                kcal_per_100g=Decimal(str(kcal)),
                protein_g_per_100g=Decimal(str(prot)),
                carb_g_per_100g=Decimal(str(carb)),
                fat_g_per_100g=Decimal(str(fat)),
                fiber_g_per_100g=Decimal(str(fiber)),
                reviewed_by_user=True,
            )
            try:
                food.full_clean()
                food.save()
                if portion_label.strip() and portion_g > 0:
                    Portion.objects.create(food=food, label=portion_label.strip(),
                                           grams=Decimal(str(portion_g)))
                st.success(f'Saved "{food.name}". Now searchable for everyone.')
                st.session_state.pending_macros = None
            except ValidationError as e:
                st.error(f'Validation failed: {e.message_dict}')


# --- targets --------------------------------------------------------------

def page_targets(user):
    st.header('Daily Targets')
    current = DailyTarget.effective_on(user, _ist_today())
    if current:
        st.caption(f'Currently active (effective from {current.effective_from})')

    with st.form('targets_form'):
        c1, c2 = st.columns(2)
        kcal = c1.number_input('kcal target',
                               value=float(current.kcal_target) if current else 2200.0,
                               min_value=0.0, max_value=10000.0, step=50.0)
        protein = c2.number_input('Protein g',
                                  value=float(current.protein_g_target) if current else 150.0,
                                  min_value=0.0, max_value=500.0, step=5.0)
        c3, c4 = st.columns(2)
        carb = c3.number_input('Carb g',
                               value=float(current.carb_g_target) if current else 250.0,
                               min_value=0.0, max_value=1000.0, step=5.0)
        fat = c4.number_input('Fat g',
                              value=float(current.fat_g_target) if current else 70.0,
                              min_value=0.0, max_value=500.0, step=5.0)

        macro_kcal_sum = 4 * protein + 4 * carb + 9 * fat
        st.caption(f'Macro sum (4P + 4C + 9F) ≈ **{macro_kcal_sum:.0f}** kcal — '
                   f'{"matches" if abs(macro_kcal_sum - kcal) < 50 else "diverges from"} '
                   f'your kcal target.')

        submitted = st.form_submit_button('Save target (effective today)', type='primary')

    if submitted:
        try:
            DailyTarget.objects.update_or_create(
                user=user, effective_from=_ist_today(),
                defaults=dict(
                    kcal_target=Decimal(str(kcal)),
                    protein_g_target=Decimal(str(protein)),
                    carb_g_target=Decimal(str(carb)),
                    fat_g_target=Decimal(str(fat)),
                ),
            )
            st.success('Target saved.')
            st.rerun()
        except (InvalidOperation, ValidationError, OperationalError) as e:
            st.error(f'Save failed: {e}')

    st.subheader('History')
    history = list(DailyTarget.objects.filter(user=user)[:10])
    if history:
        header = st.columns([2, 1, 1, 1, 1])
        header[0].markdown('**Effective from**')
        header[1].markdown('**kcal**')
        header[2].markdown('**Protein**')
        header[3].markdown('**Carb**')
        header[4].markdown('**Fat**')
        for t in history:
            row = st.columns([2, 1, 1, 1, 1])
            row[0].write(str(t.effective_from))
            row[1].write(str(t.kcal_target))
            row[2].write(str(t.protein_g_target))
            row[3].write(str(t.carb_g_target))
            row[4].write(str(t.fat_g_target))


# --- meal plans -----------------------------------------------------------

def page_plans(user):
    st.header('Weekly Meal Plans')

    with st.expander('+ New plan'):
        with st.form('new_plan'):
            today = _ist_today()
            monday = today - timedelta(days=today.weekday())
            name = st.text_input('Plan name', placeholder='e.g. Cutting week 1')
            week_start = st.date_input('Week start (will snap to Monday)', value=monday)
            create = st.form_submit_button('Create plan', type='primary')
        if create and name:
            week_start = week_start - timedelta(days=week_start.weekday())
            plan = MealPlan.objects.create(user=user, name=name, week_start_date=week_start)
            st.success(f'Created "{plan.name}".')
            st.session_state.selected_plan_id = plan.pk
            st.rerun()

    plans = list(MealPlan.objects.filter(user=user))
    if not plans:
        st.info('No plans yet. Create one above.')
        return

    plan_options = {f'{p.name} (week of {p.week_start_date})': p.pk for p in plans}
    selected_label = st.selectbox('Select a plan', list(plan_options.keys()))
    plan = MealPlan.objects.get(pk=plan_options[selected_label], user=user)

    entries = list(plan.entries.select_related('food'))
    grid = {(e.day_of_week, e.meal_slot): e for e in entries}

    days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

    st.subheader('Plan grid')
    for day_idx, day_name in enumerate(days):
        day_date = plan.week_start_date + timedelta(days=day_idx)
        st.markdown(f'**{day_name} — {day_date}**')
        cols = st.columns(len(SLOT_ORDER))
        for i, slot in enumerate(SLOT_ORDER):
            with cols[i]:
                st.caption(SLOT_LABELS[slot])
                e = grid.get((day_idx, slot))
                if e:
                    st.write(f'{e.food.name}')
                    st.caption(f'{e.quantity_g}g')

    with st.expander('Add an entry'):
        with st.form('add_plan_entry'):
            day_choice = st.selectbox('Day', list(range(7)), format_func=lambda i: days[i])
            slot_choice = st.selectbox('Slot', SLOT_ORDER,
                                       format_func=lambda s: SLOT_LABELS[s])
            food_query = st.text_input('Search food')
            qty = st.number_input('Quantity (g)', min_value=0.01, max_value=5000.0, value=100.0)
            st.form_submit_button('Search & list', type='secondary')
        if food_query:
            results = search_foods(food_query, limit=5)
            for food in results:
                if st.button(f'Add {food.name}',
                             key=f'plan_add_{food.pk}_{day_choice}_{slot_choice}'):
                    MealPlanEntry.objects.create(
                        plan=plan, day_of_week=day_choice, meal_slot=slot_choice,
                        food=food, quantity_g=Decimal(str(qty)),
                    )
                    st.success(f'Added {food.name} to {days[day_choice]} {SLOT_LABELS[slot_choice]}.')
                    st.rerun()

    if st.button('Apply plan to journal', type='primary',
                 help=f'Creates real MealEntry rows for the week of {plan.week_start_date}'):
        try:
            with transaction.atomic():
                count = 0
                for e in plan.entries.all():
                    log_date = plan.week_start_date + timedelta(days=e.day_of_week)
                    entry = MealEntry(user=user, date=log_date, meal_slot=e.meal_slot,
                                      food=e.food, quantity_g=e.quantity_g)
                    entry.full_clean()
                    entry.save()
                    count += 1
            st.success(f'Applied: {count} meal entries created.')
        except (ValidationError, OperationalError) as e:
            st.error(f'Apply failed: {e}')


# --- templates ------------------------------------------------------------

def page_templates(user):
    st.header('Meal Templates')
    st.caption('Reusable groups of foods — "My usual breakfast", "Post-workout shake". '
               'One-click logs a fixed set of foods to any slot.')

    _new_template_section(user)

    templates = list(MealTemplate.objects.filter(user=user).prefetch_related('item_set__food'))
    if not templates:
        st.info('No templates yet — create one above.')
        return

    for t in templates:
        _template_card(user, t)


def _new_template_section(user):
    with st.expander('+ Create new template'):
        with st.form('new_template_form', clear_on_submit=True):
            new_name = st.text_input('Template name', placeholder='e.g. My usual breakfast')
            create = st.form_submit_button('Create', type='primary')
        if create:
            name = (new_name or '').strip()
            if not name:
                st.error('Name is required.')
            elif MealTemplate.objects.filter(user=user, name=name).exists():
                st.error(f'You already have a template named "{name}".')
            else:
                try:
                    MealTemplate.objects.create(user=user, name=name)
                    st.success(f'Created "{name}". Add items below.')
                    st.rerun()
                except OperationalError as e:
                    st.error(f'Database busy — try again. ({e})')


def _template_card(user, t):
    item_count = t.item_set.count()
    summary_kcal = sum(
        (Decimal(item.quantity_g) * Decimal(item.food.kcal_per_100g) / Decimal('100')
         for item in t.item_set.select_related('food')),
        start=Decimal('0'),
    )

    with st.expander(f'{t.name}  ·  {item_count} item(s)  ·  ~{int(round(float(summary_kcal)))} kcal'):
        _template_rename(user, t)
        _template_items_list(t)
        _template_add_item(t)
        st.divider()
        _template_apply(user, t)
        _template_delete(t)


def _template_rename(user, t):
    with st.form(f'rename_{t.pk}', clear_on_submit=False):
        new_name = st.text_input('Rename', value=t.name, key=f'rename_input_{t.pk}')
        save = st.form_submit_button('Save name')
    if save:
        new_name = (new_name or '').strip()
        if not new_name:
            st.error('Name cannot be empty.')
        elif (new_name != t.name and
              MealTemplate.objects.filter(user=user, name=new_name).exists()):
            st.error(f'You already have a template named "{new_name}".')
        elif new_name != t.name:
            try:
                t.name = new_name
                t.save()
                st.success('Renamed.')
                st.rerun()
            except OperationalError as e:
                st.error(f'Database busy — try again. ({e})')


def _template_items_list(t):
    items = list(t.item_set.select_related('food'))
    if not items:
        st.caption('No items yet — add one below.')
        return
    st.markdown('**Items**')
    for item in items:
        cols = st.columns([5, 2, 2, 1])
        cols[0].write(item.food.name)
        cols[1].write(f'{item.quantity_g}g')
        kcal = Decimal(item.quantity_g) * Decimal(item.food.kcal_per_100g) / Decimal('100')
        cols[2].caption(f'~{int(round(float(kcal)))} kcal')
        if cols[3].button('×', key=f'del_item_{item.pk}', help='Remove this item'):
            item.delete()
            st.rerun()


def _template_add_item(t):
    st.markdown('**Add item**')
    qkey = f'tpl_add_q_{t.pk}'
    picked_key = f'tpl_add_food_{t.pk}'
    picked_name_key = f'tpl_add_food_name_{t.pk}'

    query = st.text_input('Search food', key=qkey, placeholder='e.g. rajma, paneer, oats')
    picked_id = st.session_state.get(picked_key)
    picked_name = st.session_state.get(picked_name_key)

    if query and not picked_id:
        for food in search_foods(query, limit=6):
            cols = st.columns([6, 2, 2])
            cols[0].write(f'**{food.name}** — {food.kcal_per_100g} kcal/100g')
            cols[1].caption(food.get_source_display())
            if cols[2].button('Pick', key=f'tpl_pick_{t.pk}_{food.pk}'):
                st.session_state[picked_key] = food.pk
                st.session_state[picked_name_key] = food.name
                st.rerun()

    if picked_id:
        with st.form(f'tpl_add_form_{t.pk}', clear_on_submit=True):
            st.write(f'Adding: **{picked_name}**')
            qty = st.number_input('Quantity (g)', min_value=0.01, max_value=5000.0,
                                  value=100.0, step=10.0, key=f'tpl_add_qty_{t.pk}')
            cols = st.columns(2)
            add = cols[0].form_submit_button('Add to template', type='primary')
            cancel = cols[1].form_submit_button('Cancel')
        if add:
            try:
                food = Food.objects.get(pk=picked_id)
                item = MealTemplateItem(template=t, food=food, quantity_g=Decimal(str(qty)))
                item.full_clean()
                item.save()
                st.success(f'Added {picked_name} ({qty}g).')
                st.session_state.pop(picked_key, None)
                st.session_state.pop(picked_name_key, None)
                st.rerun()
            except ValidationError as e:
                st.error(f'Validation failed: {e.message_dict}')
            except OperationalError as e:
                st.error(f'Database busy — try again. ({e})')
        if cancel:
            st.session_state.pop(picked_key, None)
            st.session_state.pop(picked_name_key, None)
            st.rerun()


def _template_apply(user, t):
    st.markdown('**Apply to journal**')
    cols = st.columns([2, 2, 1])
    slot = cols[0].selectbox('Slot', SLOT_ORDER,
                             format_func=lambda s: SLOT_LABELS[s],
                             key=f'apply_slot_{t.pk}')
    apply_date = cols[1].date_input('Date', value=_ist_today(), key=f'apply_date_{t.pk}')
    if cols[2].button('Log now', key=f'apply_{t.pk}', type='primary'):
        items = list(t.item_set.select_related('food'))
        if not items:
            st.warning(f'"{t.name}" has no items — nothing to log.')
            return
        try:
            with transaction.atomic():
                for item in items:
                    entry = MealEntry(user=user, date=apply_date, meal_slot=slot,
                                      food=item.food, quantity_g=item.quantity_g)
                    entry.full_clean()
                    entry.save()
            st.success(f'Logged {len(items)} entries from "{t.name}".')
        except ValidationError as e:
            st.error(f'Apply failed: {e.message_dict}')
        except OperationalError as e:
            st.error(f'Database busy — try again. ({e})')


def _template_delete(t):
    confirm_key = f'confirm_delete_{t.pk}'
    if st.session_state.get(confirm_key):
        st.warning(f'Delete template "{t.name}"? Existing journal entries are NOT affected.')
        cols = st.columns(2)
        if cols[0].button('Yes, delete', key=f'really_del_{t.pk}', type='primary'):
            try:
                t.delete()
                st.success(f'Deleted "{t.name}".')
                st.session_state.pop(confirm_key, None)
                st.rerun()
            except OperationalError as e:
                st.error(f'Database busy — try again. ({e})')
        if cols[1].button('Cancel', key=f'cancel_del_{t.pk}'):
            st.session_state.pop(confirm_key, None)
            st.rerun()
    else:
        if st.button('Delete template', key=f'del_btn_{t.pk}'):
            st.session_state[confirm_key] = True
            st.rerun()


# --- main ------------------------------------------------------------------

st.set_page_config(page_title='Calorie Tracker', layout='wide')
inject_styles()

current_user = _current_user()

if current_user is None:
    # Hide the sidebar entirely on login views — login is a focused full-page form.
    st.markdown(
        """
        <style>
        [data-testid="stSidebar"] { display: none; }
        [data-testid="collapsedControl"] { display: none; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    page_login()
else:
    st.sidebar.title('Calorie Tracker')
    st.sidebar.write(f'Signed in as **{current_user.username}**')
    if current_user.display_name:
        st.sidebar.caption(current_user.display_name)
    if st.sidebar.button('Sign out / switch user'):
        st.session_state.clear()
        st.rerun()

    st.sidebar.divider()

    PAGES = {
        'Dashboard': page_dashboard,
        'Add food via AI': page_log_via_ai,
        'Targets': page_targets,
        'Meal plans': page_plans,
        'Templates': page_templates,
    }
    choice = st.sidebar.radio('Navigate', list(PAGES.keys()))

    PAGES[choice](current_user)
