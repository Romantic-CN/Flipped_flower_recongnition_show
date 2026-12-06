"""Supabase-backed flower recognition gallery for Streamlit Community Cloud."""

from __future__ import annotations

from html import escape
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import streamlit as st
from supabase import Client, create_client


TABLE_NAME = "flower_records"
IMAGE_BUCKET = "flower-images"
SIGNED_URL_TTL_SECONDS = 24 * 60 * 60
POLL_INTERVAL_HOURS = 24
POLL_SECONDS = POLL_INTERVAL_HOURS * 60 * 60
INITIAL_RECORD_LIMIT = 100
DISPLAY_TIMEZONE = ZoneInfo("Asia/Shanghai")
FIELDS = "id,created_at,captured_at,category,flower_name,confidence,image_path,device_id"

st.set_page_config(
    page_title="花朵识别记录",
    page_icon="🌼",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
      :root { color-scheme: dark; }
      [data-testid="stAppViewContainer"] { background: #16181d; color: #e9edf3; }
      [data-testid="stHeader"] { background: rgba(22, 24, 29, .92); }
      [data-testid="stMainBlockContainer"] {
        max-width: 1480px; padding-top: 1.4rem; padding-bottom: 3rem;
      }
      h1, h2, h3, p, label { color: #e9edf3; }
      [data-testid="stVerticalBlockBorderWrapper"] {
        background: #22262e; border-color: #333a45; border-radius: 12px;
      }
      .stButton > button {
        background: #2c313b; color: #e9edf3; border: 1px solid #333a45;
        border-radius: 9px; font-weight: 600;
      }
      .stButton > button:hover {
        background: #353b47; color: #ffffff; border-color: #4a5464;
      }
      [data-testid="stRadio"] [role="radiogroup"] { gap: .6rem; }
      [data-testid="stRadio"] label {
        background: #22262e; border: 1px solid #333a45;
        border-radius: 999px; padding: .35rem 1rem;
      }
      [data-testid="stRadio"] label:has(input:checked) {
        background: #3679e8; border-color: #4a8cff;
      }
      .flower-topline { color: #93a0b1; font-size: .9rem; }
      .photo-placeholder {
        display: grid; place-items: center; width: 100%; min-height: 150px;
        border-radius: 9px; background: #1a1d23; color: #8b97a7; font-size: .9rem;
      }
      .record-path { color: #8b97a7; font-size: .75rem; overflow-wrap: anywhere; }
      @media (max-width: 700px) {
        [data-testid="stMainBlockContainer"] { padding: 1rem .75rem 2rem; }
      }
    </style>
    """,
    unsafe_allow_html=True,
)


def read_secrets() -> tuple[str, str, str, str]:
    """Read public database credentials and server-side Auth credentials."""
    try:
        values = st.secrets
        project_url = str(values.get("SUPABASE_URL", "")).strip()
        api_key = str(
            values.get("SUPABASE_PUBLISHABLE_KEY", "")
            or values.get("SUPABASE_ANON_KEY", "")
        ).strip()
        auth_email = str(values.get("SUPABASE_AUTH_EMAIL", "")).strip()
        auth_password = str(values.get("SUPABASE_AUTH_PASSWORD", ""))
    except Exception:
        return "", "", "", ""
    return project_url, api_key, auth_email, auth_password


@st.cache_resource(show_spinner=False)
def supabase_client(project_url: str, api_key: str) -> Client:
    return create_client(project_url, api_key)


def image_storage_client(
    project_url: str, api_key: str, auth_email: str, auth_password: str
) -> Client:
    """Keep an authenticated Storage client private to this Streamlit session."""
    identity = (project_url, auth_email)
    client = st.session_state.get("flower_storage_client")
    if client is None or st.session_state.get("flower_storage_identity") != identity:
        client = create_client(project_url, api_key)
        client.auth.sign_in_with_password(
            {"email": auth_email, "password": auth_password}
        )
        st.session_state.flower_storage_client = client
        st.session_state.flower_storage_identity = identity
    return client


def create_signed_image_urls(
    client: Client, records: list[dict[str, Any]]
) -> dict[str, str]:
    """Create short-lived links in one Storage request for the visible records."""
    paths = list(
        dict.fromkeys(
            str(record.get("image_path") or "").strip()
            for record in records
            if str(record.get("image_path") or "").strip()
        )
    )
    if not paths:
        return {}

    response = client.storage.from_(IMAGE_BUCKET).create_signed_urls(
        paths, SIGNED_URL_TTL_SECONDS
    )
    if isinstance(response, dict):
        items = response.get("data") or response.get("signedURLs") or response.get("signedUrls") or []
    else:
        items = response

    if not isinstance(items, list):
        raise ValueError("Supabase 返回的签名图片链接格式无法识别。")

    signed_urls: dict[str, str] = {}
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        path = str(item.get("path") or item.get("name") or "").strip()
        signed_url = str(
            item.get("signedURL")
            or item.get("signedUrl")
            or item.get("signed_url")
            or ""
        ).strip()
        if not path and index < len(paths):
            path = paths[index]
        if path and signed_url:
            signed_urls[path] = signed_url
    return signed_urls


def as_record_id(record: dict[str, Any]) -> int:
    try:
        return int(record["id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("记录缺少有效的自增 id。") from exc


def format_time(value: Any) -> str:
    if not value:
        return "时间未提供"
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=ZoneInfo("UTC"))
        return parsed.astimezone(DISPLAY_TIMEZONE).strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return str(value)


def format_confidence(value: Any) -> str:
    if value is None or value == "":
        return "未提供"
    try:
        return f"{float(value) * 100:.1f}%"
    except (TypeError, ValueError):
        return str(value)


def fetch_initial_records(client: Client) -> list[dict[str, Any]]:
    response = (
        client.table(TABLE_NAME)
        .select(FIELDS)
        .order("id", desc=True)
        .limit(INITIAL_RECORD_LIMIT)
        .execute()
    )
    return list(response.data or [])


def fetch_new_records(client: Client, after_id: int) -> list[dict[str, Any]]:
    """Fetch only inserted rows since the last poll, not the gallery again."""
    response = (
        client.table(TABLE_NAME)
        .select(FIELDS)
        .gt("id", after_id)
        .order("id")
        .limit(500)
        .execute()
    )
    return list(response.data or [])


def fetch_older_records(client: Client, before_id: int) -> list[dict[str, Any]]:
    response = (
        client.table(TABLE_NAME)
        .select(FIELDS)
        .lt("id", before_id)
        .order("id", desc=True)
        .limit(INITIAL_RECORD_LIMIT)
        .execute()
    )
    return list(response.data or [])


def get_records(client: Client, *, force: bool = False) -> list[dict[str, Any]]:
    if "flower_records" not in st.session_state or force:
        records = fetch_initial_records(client)
        st.session_state.flower_records = records
        st.session_state.flower_last_id = max(
            (as_record_id(record) for record in records), default=0
        )
        st.session_state.flower_last_sync = datetime.now(DISPLAY_TIMEZONE)
        st.session_state.flower_loaded_all = False
        st.session_state.flower_poll_error = ""
        return records

    last_id = int(st.session_state.get("flower_last_id", 0))
    try:
        new_records = fetch_new_records(client, last_id)
        if new_records:
            seen = {as_record_id(record) for record in st.session_state.flower_records}
            for record in new_records:
                if as_record_id(record) not in seen:
                    st.session_state.flower_records.append(record)
            st.session_state.flower_last_id = max(
                [last_id, *(as_record_id(record) for record in new_records)]
            )
            st.session_state.flower_records.sort(key=as_record_id, reverse=True)
        st.session_state.flower_last_sync = datetime.now(DISPLAY_TIMEZONE)
        st.session_state.flower_poll_error = ""
    except Exception as exc:  # Keep cached records visible during a transient outage.
        st.session_state.flower_poll_error = str(exc)
    return list(st.session_state.flower_records)


def load_older_records(client: Client) -> bool:
    records = st.session_state.get("flower_records", [])
    if not records:
        return False
    first_id = min(as_record_id(record) for record in records)
    older = fetch_older_records(client, first_id)
    if not older:
        st.session_state.flower_loaded_all = True
        return False
    existing = {as_record_id(record) for record in records}
    records.extend(record for record in older if as_record_id(record) not in existing)
    records.sort(key=as_record_id, reverse=True)
    if len(older) < INITIAL_RECORD_LIMIT:
        st.session_state.flower_loaded_all = True
    return True


def record_card(record: dict[str, Any], signed_url: str = "") -> None:
    category = record.get("category")
    recognized = category == "recognized"
    label = str(record.get("flower_name") or ("未识别" if not recognized else "花名未提供"))
    captured_at = format_time(record.get("captured_at") or record.get("created_at"))
    confidence = format_confidence(record.get("confidence"))
    image_path = str(record.get("image_path") or "").strip()

    with st.container(border=True):
        if signed_url:
            st.image(signed_url, use_container_width=True)
        else:
            placeholder = "私有照片暂不可读" if image_path else "尚未关联照片"
            st.markdown(
                f'<div class="photo-placeholder">{placeholder}</div>',
                unsafe_allow_html=True,
            )
        st.markdown(f"### {escape(label)}")
        st.caption(f"拍摄时间　{captured_at}")
        st.caption(f"识别置信度　{confidence}")
        if record.get("device_id"):
            st.caption(f"设备　{record['device_id']}")
        if image_path:
            st.markdown(
                f'<div class="record-path">{escape(image_path)}</div>',
                unsafe_allow_html=True,
            )
        st.caption("已识别" if recognized else "未识别")


def render_gallery(
    project_url: str, api_key: str, auth_email: str, auth_password: str
) -> None:
    @st.fragment(run_every=POLL_SECONDS)
    def live_gallery() -> None:
        client = supabase_client(project_url, api_key)
        first_load = "flower_records" not in st.session_state
        records = get_records(client)
        if first_load and not records:
            st.info("数据库中还没有识别记录。树莓派写入第一条记录后，这里会自动显示。")

        recognized_count = sum(
            1 for record in records if record.get("category") == "recognized"
        )
        unknown_count = sum(
            1 for record in records if record.get("category") == "unknown"
        )
        chosen = st.radio(
            "识别类别",
            options=["已识别", "未识别"],
            horizontal=True,
            label_visibility="collapsed",
            key="flower_category",
            captions=[f"{recognized_count} 条缓存记录", f"{unknown_count} 条缓存记录"],
        )
        category = "recognized" if chosen == "已识别" else "unknown"
        visible = [record for record in records if record.get("category") == category]
        signed_urls: dict[str, str] = {}
        image_access_error = ""
        if auth_email and auth_password:
            try:
                storage_client = image_storage_client(
                    project_url, api_key, auth_email, auth_password
                )
                signed_urls = create_signed_image_urls(storage_client, visible)
                if any(
                    str(record.get("image_path") or "").strip()
                    and str(record.get("image_path") or "").strip() not in signed_urls
                    for record in visible
                ):
                    image_access_error = "部分 Storage 对象无法授权读取"
            except Exception as exc:
                image_access_error = type(exc).__name__
        else:
            image_access_error = "未配置 Streamlit Supabase Auth Secrets"

        last_sync = st.session_state.get("flower_last_sync")
        sync_label = last_sync.strftime("%H:%M:%S") if last_sync else "等待同步"
        st.markdown(
            f'<div class="flower-topline">自动检查间隔 {POLL_INTERVAL_HOURS} 小时　·　最近同步 {sync_label}　·　当前分类 {len(visible)} 条</div>',
            unsafe_allow_html=True,
        )
        poll_error = st.session_state.get("flower_poll_error")
        if poll_error:
            st.warning(
                "本次自动更新失败，暂时保留已有记录。请检查网络或 Supabase 权限。"
                f"({poll_error})"
            )
        if image_access_error and any(record.get("image_path") for record in visible):
            st.warning(
                "识别记录已读取，但私有照片授权读取失败。请检查 Streamlit Secrets 中的 Auth 邮箱/密码，"
                "以及 Storage 是否允许该用户读取自己 UID 目录下的对象。"
            )

        if visible:
            for start in range(0, len(visible), 4):
                columns = st.columns(4, gap="medium")
                for column, record in zip(columns, visible[start : start + 4]):
                    with column:
                        path = str(record.get("image_path") or "").strip()
                        record_card(record, signed_urls.get(path, ""))
        elif not first_load or records:
            st.info("这个分类下还没有记录。")

        if records and not st.session_state.get("flower_loaded_all", False):
            if st.button("加载更早记录", key="load_older"):
                try:
                    if load_older_records(client):
                        st.rerun(scope="fragment")
                    else:
                        st.info("没有更早的记录了。")
                except Exception as exc:
                    st.error(f"读取更早记录失败：{exc}")

    live_gallery()


st.title("花朵识别记录")
st.caption("查看树莓派上传的识别结果。新记录会自动同步，无需手动刷新。")

project_url, api_key, auth_email, auth_password = read_secrets()
if not project_url or not api_key:
    st.error(
        "还没有配置 Supabase 连接信息。请在 Streamlit Cloud 的 App settings → Secrets "
        "中添加 SUPABASE_URL 和 SUPABASE_PUBLISHABLE_KEY。"
    )
    st.code(
        'SUPABASE_URL = "https://你的项目ID.supabase.co"\n'
        'SUPABASE_PUBLISHABLE_KEY = "你的 publishable key"',
        language="toml",
    )
    st.stop()

if st.button("立即同步", type="secondary"):
    st.session_state.pop("flower_records", None)
    st.session_state.pop("flower_last_id", None)
    st.rerun()

try:
    render_gallery(project_url, api_key, auth_email, auth_password)
except Exception as exc:
    st.error(
        "连接 Supabase 失败。请检查项目 URL、publishable/anon key，以及 "
        "flower_records 表的 SELECT RLS 策略。"
    )
    st.caption(str(exc))
