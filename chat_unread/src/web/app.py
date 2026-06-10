"""Streamlit dashboard for imported chat screenshots."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import streamlit as st

from src.ai.client import LLMClient
from src.ai.extractor import CandidateExtractor
from src.ai.summarizer import ConversationSummarizer
from src.config.settings import Settings
from src.models.contracts import ConversationDetailDTO, ConversationDTO, ScanResult, StatsDTO
from src.ocr.reader import OCRReader
from src.orchestrator.image_import import ImageImporter
from src.storage.db import ConversationRepository, Database, ScanRepository


@dataclass(frozen=True)
class AppRepositories:
    """Repositories used by the Streamlit app."""

    database: Database
    scans: ScanRepository
    conversations: ConversationRepository


@st.cache_resource
def get_settings() -> Settings:
    return Settings()


@st.cache_resource
def get_repositories(database_url: str) -> AppRepositories:
    database = Database(database_url)
    database.init()
    return AppRepositories(
        database=database,
        scans=ScanRepository(database),
        conversations=ConversationRepository(database),
    )


def build_default_importer(settings: Settings, repositories: AppRepositories) -> ImageImporter:
    llm_client = None
    if settings.llm_api_key:
        llm_client = LLMClient(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            model=settings.llm_model,
        )

    return ImageImporter(
        ocr=OCRReader(),
        summarizer=ConversationSummarizer(llm_client),
        extractor=CandidateExtractor(llm_client),
        scans=repositories.scans,
        conversations=repositories.conversations,
    )


def render_dashboard(
    *,
    conversations: ConversationRepository,
    stats: StatsDTO,
    import_image: Callable[[bytes, str], ScanResult | tuple[ScanResult, str | None]],
    st_module: Any = st,
) -> None:
    st_module.title("Chat Screenshot OCR")
    _render_top_bar(stats, st_module)
    _render_import_notice(st_module)
    _render_image_import(import_image, st_module)
    _render_stats(stats, st_module)

    detail_id = _query_detail_id(st_module)
    if detail_id is not None:
        _render_detail(conversations.get_detail(detail_id), st_module)
    else:
        _render_list(conversations.list_unread(limit=50), st_module)


def _render_image_import(
    import_image: Callable[[bytes, str], ScanResult | tuple[ScanResult, str | None]],
    st_module: Any,
) -> None:
    uploaded = st_module.file_uploader(
        "Drop or choose a chat screenshot",
        type=["png", "jpg", "jpeg", "bmp", "webp"],
        accept_multiple_files=False,
        key="image_import_uploader",
    )
    if uploaded is None:
        return

    if st_module.button("Import Image", type="primary"):
        with st_module.spinner("Recognizing image..."):
            result, error = _normalize_import_response(import_image(uploaded.getvalue(), uploaded.name))
        if result.succeeded:
            _set_import_notice(
                st_module,
                "success",
                f"Import complete: detected {result.total} total unread messages; "
                f"saved {result.succeeded} visible unread contacts (scan {result.scan_id})",
            )
        else:
            detail = error or "Please check that the image is readable and contains chat text."
            _set_import_notice(st_module, "error", f"Import failed: {detail}")
        st_module.rerun()


def _normalize_import_response(
    response: ScanResult | tuple[ScanResult, str | None],
) -> tuple[ScanResult, str | None]:
    if isinstance(response, tuple):
        return response
    return response, None


def _render_import_notice(st_module: Any) -> None:
    notice = st_module.session_state.pop("import_notice", None)
    if not notice:
        return

    level = notice.get("level")
    message = notice.get("message", "")
    if level == "success":
        st_module.success(message)
    else:
        st_module.error(message)


def _set_import_notice(st_module: Any, level: str, message: str) -> None:
    st_module.session_state["import_notice"] = {"level": level, "message": message}


def _render_top_bar(stats: StatsDTO, st_module: Any) -> None:
    last_scan = _format_datetime(stats.last_scan_at) if stats.last_scan_at else "-"
    st_module.caption(f"Last import: {last_scan}")


def _render_stats(stats: StatsDTO, st_module: Any) -> None:
    col1, col2, col3 = st_module.columns(3)
    col1.metric("Unread contacts", stats.unread_conversations)
    col2.metric("Total unread messages", stats.unread_messages)
    col3.metric("Structured rows", stats.candidates)


def _render_list(items: list[ConversationDTO], st_module: Any) -> None:
    st_module.subheader("Unread contacts")
    if not items:
        st_module.info("No imported conversations yet")
        return

    for item in items:
        with st_module.container(border=True):
            cols = st_module.columns([2, 1, 5, 2, 1])
            cols[0].markdown(f"**{item.contact or 'Unknown contact'}**")
            cols[1].markdown(f"Unread {item.unread_count}")
            cols[2].write(item.summary_snippet or "No summary yet")
            cols[3].caption(_format_datetime(item.scanned_at))
            if cols[4].button("Detail", key=f"detail-{item.id}", use_container_width=True):
                _set_detail_query(item.id, st_module)
                st_module.rerun()


def _render_detail(detail: ConversationDetailDTO, st_module: Any) -> None:
    if st_module.button("Back"):
        _clear_detail_query(st_module)
        st_module.rerun()

    st_module.subheader(f"{detail.contact or 'Unknown contact'} conversation")
    st_module.caption(f"{detail.unread_count} imported messages")

    left, right = st_module.columns([3, 2])
    with left:
        st_module.markdown("#### OCR Messages")
        if not detail.messages:
            st_module.info("No messages")
        for message in detail.messages:
            st_module.chat_message(_sender_role(message.sender)).write(message.text)

        st_module.markdown("#### Summary")
        if detail.summary and detail.summary.text:
            st_module.write(detail.summary.text)
            st_module.caption(f"Model: {detail.summary.model} | {_format_datetime(detail.summary.created_at)}")
        else:
            st_module.info("No summary")

    with right:
        st_module.markdown("#### Candidate")
        candidate = detail.candidate
        if candidate is None:
            st_module.info("No candidate data")
            return

        st_module.write(f"Name: {candidate.name or '-'}")
        st_module.write(f"Position: {candidate.position or '-'}")
        st_module.write(f"Experience: {candidate.experience or '-'}")
        st_module.write(f"Contact: {candidate.contact or '-'}")
        st_module.write(f"Expectation: {candidate.expectation or '-'}")
        if candidate.extra:
            st_module.json(candidate.extra)
        with st_module.expander("Raw OCR"):
            st_module.write(candidate.raw_ocr or "")


def _query_detail_id(st_module: Any) -> int | None:
    value = st_module.query_params.get("conversation_id")
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _set_detail_query(conversation_id: int, st_module: Any) -> None:
    st_module.query_params["conversation_id"] = str(conversation_id)


def _clear_detail_query(st_module: Any) -> None:
    if "conversation_id" in st_module.query_params:
        del st_module.query_params["conversation_id"]


def _sender_role(sender: str) -> str:
    if sender == "me":
        return "user"
    return "assistant"


def _format_datetime(value: Any) -> str:
    if value is None:
        return "-"
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d %H:%M")
    return str(value)


def main() -> None:
    st.set_page_config(page_title="Chat Screenshot OCR", layout="wide")
    settings = get_settings()
    repositories = get_repositories(settings.database_url)

    def import_image(data: bytes, name: str) -> tuple[ScanResult, str | None]:
        importer = build_default_importer(settings, repositories)
        result = importer.import_image(data, label=name)
        return result, getattr(importer, "last_error", None)

    try:
        stats = repositories.conversations.get_stats()
        render_dashboard(
            conversations=repositories.conversations,
            stats=stats,
            import_image=import_image,
        )
    except Exception as exc:
        st.error(f"Failed to load dashboard: {exc}")


if __name__ == "__main__":
    main()
