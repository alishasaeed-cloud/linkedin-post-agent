"""
LinkedIn Post Agent
A Streamlit app for generating LinkedIn posts with Groq and publishing
to the authenticated member's LinkedIn profile.

Required Streamlit secrets (App settings > Secrets):
GROQ_API_KEY = "..."
LINKEDIN_CLIENT_ID = "..."
LINKEDIN_CLIENT_SECRET = "..."
LINKEDIN_REDIRECT_URI = "https://YOUR-APP.streamlit.app"

Optional:
GROQ_MODEL = "openai/gpt-oss-120b"
LINKEDIN_API_VERSION = "202601"
"""

from __future__ import annotations

import secrets
from urllib.parse import urlencode

import requests
import streamlit as st
from groq import Groq

# ---------------------------------------------------------------------
# App configuration and styling
# ---------------------------------------------------------------------

st.set_page_config(
    page_title="LinkedIn Post Agent",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&display=swap');
      html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
      .stApp { background: #f6f8fb; }
      .block-container { max-width: 1120px; padding-top: 2rem; padding-bottom: 3rem; }
      .hero {
        background: linear-gradient(120deg, #102a43 0%, #164e78 65%, #0a66c2 100%);
        padding: 2rem 2.2rem; border-radius: 22px; color: white; margin-bottom: 1.4rem;
      }
      .hero h1 { color: white; font-size: 2.25rem; margin: 0 0 .4rem 0; letter-spacing: -.8px; }
      .hero p { color: #dcecf8; margin: 0; font-size: 1rem; }
      .panel {
        background: white; border: 1px solid #e8edf3; border-radius: 18px;
        padding: 1.25rem 1.35rem; margin-bottom: 1rem;
      }
      .muted { color: #64748b; font-size: .9rem; }
      .status-pill {
        display: inline-block; padding: .35rem .7rem; border-radius: 999px;
        background: #e8f5ee; color: #167044; font-size: .82rem; font-weight: 700;
      }
      div.stButton > button[kind="primary"] {
        background: #0a66c2; border: 0; border-radius: 10px;
        font-weight: 700; min-height: 2.8rem;
      }
      div.stButton > button { border-radius: 10px; min-height: 2.6rem; }
      textarea, input { border-radius: 10px !important; }
      [data-testid="stMetric"] {
        background: white; padding: 1rem; border: 1px solid #e8edf3; border-radius: 14px;
      }
      footer { visibility: hidden; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------

def get_secret(name: str, default: str = "") -> str:
    """Read a Streamlit secret without exposing secret values in the UI."""
    try:
        value = st.secrets.get(name, default)
        return str(value).strip() if value is not None else default
    except Exception:
        return default


def config_status() -> tuple[bool, bool]:
    groq_ready = bool(get_secret("GROQ_API_KEY"))
    linkedin_ready = all(
        get_secret(key)
        for key in (
            "LINKEDIN_CLIENT_ID",
            "LINKEDIN_CLIENT_SECRET",
            "LINKEDIN_REDIRECT_URI",
        )
    )
    return groq_ready, linkedin_ready


def generate_post(
    topic: str,
    audience: str,
    tone: str,
    length: str,
    keywords: str,
    include_hashtags: bool,
    include_hook: bool,
) -> str:
    api_key = get_secret("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("The AI service is not configured yet. Please contact the app administrator.")

    model = get_secret("GROQ_MODEL", "openai/gpt-oss-120b")
    client = Groq(api_key=api_key, timeout=45.0, max_retries=2)

    length_guide = {
        "Short": "Around 80–130 words.",
        "Medium": "Around 150–220 words.",
        "Long": "Around 250–350 words.",
    }

    system_prompt = (
        "You are an expert LinkedIn ghostwriter and personal-brand strategist. "
        "Write authentic, useful, human-sounding LinkedIn posts. Avoid fake claims, "
        "engagement bait, clichés, excessive emojis, and unsupported statistics. "
        "Use clear line breaks and a natural conversational voice. Return only the post."
    )
    user_prompt = f"""
Create one original LinkedIn post using these details:

Topic or idea: {topic}
Target audience: {audience or "Professionals interested in this topic"}
Tone: {tone}
Length: {length_guide[length]}
Key points or keywords to include: {keywords or "Choose the most relevant points"}
Start with a strong opening hook: {"Yes" if include_hook else "No"}
Include 3–5 relevant hashtags at the end: {"Yes" if include_hashtags else "No"}

Requirements:
- Keep it relevant to LinkedIn.
- Make the main idea clear and valuable.
- Use readable short paragraphs.
- Do not invent personal experiences, credentials, statistics, or results.
- Do not add a title such as "LinkedIn Post".
"""
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.75,
        max_completion_tokens=1100,
    )
    result = response.choices[0].message.content
    if not result or not result.strip():
        raise RuntimeError("The AI returned an empty response. Please try again.")
    return result.strip()


def linkedin_authorize_url() -> str:
    client_id = get_secret("LINKEDIN_CLIENT_ID")
    redirect_uri = get_secret("LINKEDIN_REDIRECT_URI")
    state = secrets.token_urlsafe(24)
    st.session_state.linkedin_oauth_state = state
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "state": state,
        "scope": "openid profile w_member_social",
    }
    return "https://www.linkedin.com/oauth/v2/authorization?" + urlencode(params)


def handle_linkedin_callback() -> None:
    """Exchange the one-time authorization code and store the token in session."""
    code = st.query_params.get("code")
    returned_state = st.query_params.get("state")
    oauth_error = st.query_params.get("error")

    if oauth_error:
        st.session_state.linkedin_auth_message = (
            "LinkedIn authorization was cancelled or declined."
        )
        st.query_params.clear()
        return

    if not code:
        return

    expected_state = st.session_state.get("linkedin_oauth_state")
    if not expected_state or not returned_state or not secrets.compare_digest(
        str(expected_state), str(returned_state)
    ):
        st.session_state.linkedin_auth_message = (
            "The LinkedIn sign-in could not be verified. Please connect again."
        )
        st.query_params.clear()
        return

    token_url = "https://www.linkedin.com/oauth/v2/accessToken"
    payload = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": get_secret("LINKEDIN_REDIRECT_URI"),
        "client_id": get_secret("LINKEDIN_CLIENT_ID"),
        "client_secret": get_secret("LINKEDIN_CLIENT_SECRET"),
    }
    try:
        token_response = requests.post(token_url, data=payload, timeout=20)
        token_response.raise_for_status()
        token_data = token_response.json()
        access_token = token_data.get("access_token")
        if not access_token:
            raise ValueError("No access token was returned.")

        profile_response = requests.get(
            "https://api.linkedin.com/v2/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=20,
        )
        profile_response.raise_for_status()
        profile = profile_response.json()
        member_id = profile.get("sub")
        if not member_id:
            raise ValueError("LinkedIn did not return a member identifier.")

        st.session_state.linkedin_access_token = access_token
        st.session_state.linkedin_member_urn = f"urn:li:person:{member_id}"
        st.session_state.linkedin_member_name = profile.get("name", "LinkedIn member")
        st.session_state.linkedin_auth_message = "Your LinkedIn account is connected."
    except requests.RequestException:
        st.session_state.linkedin_auth_message = (
            "LinkedIn connection failed. Check your app permissions and redirect URL, then try again."
        )
    except (ValueError, KeyError):
        st.session_state.linkedin_auth_message = (
            "LinkedIn returned an unexpected response. Please reconnect your account."
        )
    finally:
        st.session_state.pop("linkedin_oauth_state", None)
        st.query_params.clear()


def publish_to_linkedin(post_text: str) -> str:
    access_token = st.session_state.get("linkedin_access_token")
    author_urn = st.session_state.get("linkedin_member_urn")
    if not access_token or not author_urn:
        raise RuntimeError("Connect your LinkedIn account before publishing.")

    api_version = get_secret("LINKEDIN_API_VERSION", "202601")
    endpoint = "https://api.linkedin.com/rest/posts"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "X-Restli-Protocol-Version": "2.0.0",
        "Linkedin-Version": api_version,
    }
    payload = {
        "author": author_urn,
        "commentary": post_text,
        "visibility": "PUBLIC",
        "distribution": {
            "feedDistribution": "MAIN_FEED",
            "targetEntities": [],
            "thirdPartyDistributionChannels": [],
        },
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }
    response = requests.post(endpoint, headers=headers, json=payload, timeout=25)
    if response.status_code not in (200, 201):
        if response.status_code == 401:
            raise RuntimeError("LinkedIn authorization expired. Disconnect and reconnect your account.")
        if response.status_code == 403:
            raise RuntimeError("LinkedIn denied publishing. Confirm your app has the w_member_social permission.")
        raise RuntimeError(
            f"LinkedIn could not publish this post (HTTP {response.status_code}). Please try again."
        )
    return response.headers.get("x-restli-id", "Post published successfully")


# ---------------------------------------------------------------------
# OAuth callback processing
# ---------------------------------------------------------------------

handle_linkedin_callback()

# ---------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------

st.markdown(
    """
    <div class="hero">
      <h1>✦ LinkedIn Post Agent</h1>
      <p>Turn your ideas into thoughtful LinkedIn content — then publish when you're ready.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

groq_ready, linkedin_configured = config_status()
connected = bool(st.session_state.get("linkedin_access_token"))

if not groq_ready:
    st.warning("AI generation is not configured. The app administrator needs to add the Groq API key in Streamlit Secrets.")

if st.session_state.get("linkedin_auth_message"):
    st.info(st.session_state.linkedin_auth_message)
    st.session_state.pop("linkedin_auth_message", None)

# ---------------------------------------------------------------------
# Main layout
# ---------------------------------------------------------------------

left, right = st.columns([1.08, 0.92], gap="large")

with left:
    st.markdown("### ✍️ Create your post")
    st.markdown('<p class="muted">Tell the agent what you want to talk about. You can refine the result before publishing.</p>', unsafe_allow_html=True)

    with st.form("post_generator_form"):
        topic = st.text_area(
            "What would you like to post about?",
            placeholder="Example: What I learned while building my first Python project...",
            height=125,
            max_chars=2500,
        )
        audience = st.text_input(
            "Who is this post for?",
            placeholder="Example: Students, software developers, startup founders",
            max_chars=180,
        )
        tone = st.selectbox(
            "Choose a tone",
            [
                "Professional",
                "Friendly and conversational",
                "Educational",
                "Inspirational",
                "Storytelling",
                "Thought leadership",
                "Confident and direct",
            ],
        )
        length = st.radio(
            "Post length",
            ["Short", "Medium", "Long"],
            horizontal=True,
            index=1,
        )
        keywords = st.text_input(
            "Key points or keywords (optional)",
            placeholder="Example: consistency, Python, learning, growth",
            max_chars=400,
        )
        opt1, opt2 = st.columns(2)
        with opt1:
            include_hook = st.checkbox("Strong opening hook", value=True)
        with opt2:
            include_hashtags = st.checkbox("Add hashtags", value=True)

        generate_clicked = st.form_submit_button(
            "✦ Generate LinkedIn post",
            type="primary",
            use_container_width=True,
            disabled=not groq_ready,
        )

    if generate_clicked:
        if not topic.strip():
            st.error("Please enter a topic or idea first.")
        else:
            try:
                with st.spinner("Creating your LinkedIn post..."):
                    st.session_state.generated_post = generate_post(
                        topic=topic.strip(),
                        audience=audience.strip(),
                        tone=tone,
                        length=length,
                        keywords=keywords.strip(),
                        include_hashtags=include_hashtags,
                        include_hook=include_hook,
                    )
                st.success("Your post is ready. Review it before publishing.")
            except Exception as exc:
                st.error(str(exc))

with right:
    st.markdown("### 👀 Post preview")
    current_post = st.session_state.get("generated_post", "")

    if current_post:
        edited_post = st.text_area(
            "Your post (you can edit this)",
            value=current_post,
            height=365,
            key="editable_post",
            help="Make any changes before copying or publishing.",
        )
        st.caption(f"{len(edited_post)} characters · {len(edited_post.split())} words")

        action1, action2 = st.columns(2)
        with action1:
            st.download_button(
                "⬇️ Download .txt",
                data=edited_post,
                file_name="linkedin_post.txt",
                mime="text/plain",
                use_container_width=True,
            )
        with action2:
            if st.button("🔄 Generate another", use_container_width=True):
                st.session_state.pop("generated_post", None)
                st.session_state.pop("editable_post", None)
                st.rerun()

        st.markdown("---")
        st.markdown("#### Publish to LinkedIn")

        if not linkedin_configured:
            st.info("LinkedIn publishing is not configured yet. The app administrator must complete the LinkedIn setup.")
        elif not connected:
            st.markdown(
                '<p class="muted">Connect your own LinkedIn account. LinkedIn will ask you to approve access.</p>',
                unsafe_allow_html=True,
            )
            st.link_button(
                "Connect LinkedIn account",
                linkedin_authorize_url(),
                type="primary",
                use_container_width=True,
            )
        else:
            st.markdown(
                f'<span class="status-pill">● Connected as {st.session_state.get("linkedin_member_name", "LinkedIn member")}</span>',
                unsafe_allow_html=True,
            )
            confirm_publish = st.checkbox(
                "I have reviewed this post and want to publish it publicly.",
                key="confirm_publish",
            )
            if st.button(
                "🚀 Publish post now",
                type="primary",
                use_container_width=True,
                disabled=not confirm_publish or not edited_post.strip(),
            ):
                try:
                    with st.spinner("Publishing to LinkedIn..."):
                        post_id = publish_to_linkedin(edited_post.strip())
                    st.success("Your post was published successfully!")
                    st.code(post_id, language="text")
                    st.link_button(
                        "Open LinkedIn",
                        "https://www.linkedin.com/feed/",
                        use_container_width=True,
                    )
                except Exception as exc:
                    st.error(str(exc))

            if st.button("Disconnect LinkedIn account", use_container_width=True):
                for key in (
                    "linkedin_access_token",
                    "linkedin_member_urn",
                    "linkedin_member_name",
                    "confirm_publish",
                ):
                    st.session_state.pop(key, None)
                st.rerun()
    else:
        st.markdown(
            """
            <div class="panel" style="min-height:310px; display:flex; flex-direction:column; justify-content:center; text-align:center;">
              <div style="font-size:2.6rem;">💡</div>
              <h3 style="margin:.6rem 0 .25rem 0;">Your next great post starts here</h3>
              <p class="muted">Add your idea on the left and click Generate. Your editable draft will appear here.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

# ---------------------------------------------------------------------
# Footer and deployment notes
# ---------------------------------------------------------------------

st.markdown("---")
st.markdown(
    """
    <div style="text-align:center; color:#94a3b8; font-size:.82rem;">
      LinkedIn Post Agent · AI-assisted writing · You stay in control of what gets published
    </div>
    """,
    unsafe_allow_html=True,
)
