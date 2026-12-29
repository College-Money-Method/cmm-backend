"""Application entry point."""

import logging
from contextlib import asynccontextmanager

logging.basicConfig(level=logging.INFO)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Import all models FIRST so SQLAlchemy mapper can resolve cross-module
# relationships before any router (which imports models) is loaded.
import src.assets.models  # noqa: F401
import src.auth.models  # noqa: F401
import src.calendar.models  # noqa: F401
import src.content.models  # noqa: F401
import src.cycles.models  # noqa: F401
import src.meetings.models  # noqa: F401
import src.sales.models  # noqa: F401
import src.schools.models  # noqa: F401
import src.settings.models  # noqa: F401
import src.workshops.models  # noqa: F401
import src.guest_contacts.models  # noqa: F401
import src.paul_booking.models  # noqa: F401
import src.storage.models  # noqa: F401
import src.pages.models  # noqa: F401
import src.colleges.models  # noqa: F401
import src.colleges.data_set_models  # noqa: F401
import src.calculators.models  # noqa: F401
import src.app_config.models  # noqa: F401
import src.surveys.models  # noqa: F401
import src.communications.models  # noqa: F401
import src.communications.schedule_model  # noqa: F401
import src.communications.template_default_date_model  # noqa: F401
import src.content.translation_models  # noqa: F401
import src.emails.models  # noqa: F401
import src.emails.broadcast_models  # noqa: F401
import src.emails.automation_models  # noqa: F401
import src.emails.email_template_models  # noqa: F401
import src.emails.automation_ledger_models  # noqa: F401
import src.video_pipeline.models  # noqa: F401
import src.assistant.models  # noqa: F401

from src.auth.router import router as auth_router
from src.config import settings
from src.content.router import router as content_router
from src.content.submissions_router import router as submissions_router
from src.search.router import router as search_router
from src.cycles.router import router as cohorts_router
from src.db import get_supabase
from src.schools.prospects_router import router as school_prospects_router
from src.schools.school_leads_router import router as school_leads_router
from src.sales.demo_sign_router import router as sales_demo_sign_router
from src.sales.rate_card_router import router as cohort_prices_router
from src.schools.router import router as schools_router
from src.schools.hub_src_session_router import router as hub_src_session_router
from src.workshops.qa_router import router as webinar_qa_router
from src.workshops.host_questions_router import router as host_questions_router
from src.workshops.router import router as workshops_router
from src.guest_contacts.router import router as guest_contacts_router
from src.paul_booking.admin_router import router as paul_booking_admin_router
from src.paul_booking.public_router import router as paul_booking_router
from src.storage.router import router as storage_router
from src.pages.router import router as pages_router
from src.calculators.router import router as calculators_router
from src.app_config.router import router as app_config_router
from src.colleges.public_router import router as colleges_public_router
from src.colleges.data_set_router import admin_router as colleges_data_set_admin_router
from src.colleges.data_set_router import public_router as colleges_data_set_public_router
from src.assistant.admin_conversations_router import router as assistant_admin_conversations_router
from src.assistant.admin_feedback_router import router as assistant_admin_feedback_router
from src.assistant.admin_router import router as assistant_admin_router
from src.assistant.admin_settings_router import router as assistant_admin_settings_router
from src.assistant.router import router as assistant_router
from src.assistant.counselor_feedback_router import router as assistant_counselor_feedback_router
from src.assistant.counselor_router import router as assistant_counselor_router
from src.assistant.sync import register_assistant_sync_job
from src.colleges.admin_router import router as colleges_admin_router
from src.colleges.admin_edit_router import router as colleges_admin_edit_router
from src.analytics.router import router as analytics_router
from src.analytics.admin_router import router as analytics_admin_router
from src.communications.router import router as communications_router
from src.surveys.router import router as surveys_router
from src.surveys.config_router import router as survey_configs_router
from src.surveys.review_router import router as survey_review_router
from src.schools.new_school_digest_job import register_new_school_digest_job
from src.surveys.digest_job import register_survey_digest_job
from src.workshops.host_digest_job import register_host_digest_job
from src.zoom.webhook_router import router as zoom_webhook_router
from src.content.translation_router import router as translation_router
from src.content.video_cc_router import router as video_cc_router
from src.video_pipeline.job_stream import router as video_pipeline_stream_router
from src.video_pipeline.reel_router import router as video_pipeline_reel_router
from src.video_pipeline.router import router as video_pipeline_router
from src.video_pipeline.scheduler_jobs import register_video_pipeline_jobs
from src.emails.webhook_router import router as emails_webhook_router
from src.emails.email_preferences_router import router as emails_preferences_router
from src.emails.broadcast_router import router as emails_broadcast_router
from src.emails.automation_router import router as emails_automation_router
from src.emails.template_router import router as emails_template_router
from src.emails.preview_router import router as emails_preview_router
from src.emails.scheduler import init_scheduler, shutdown_scheduler
from src.emails.school_links import check_email_origin
from src.schools.src_session import check_src_session_secret


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: ensure Supabase client is created, report the origin outgoing
    email links are built from, start the in-process email-automation
    scheduler and register the video pipeline's sweep/reconcile jobs and the
    weekday survey digest on it.
    Shutdown: stop the scheduler."""
    get_supabase()
    check_email_origin()
    check_src_session_secret()
    scheduler = init_scheduler(app)
    register_video_pipeline_jobs(scheduler)
    register_survey_digest_job(scheduler)
    register_new_school_digest_job(scheduler)
    register_host_digest_job(scheduler)
    register_assistant_sync_job(scheduler)
    yield
    shutdown_scheduler()


app = FastAPI(
    title="CMM Backend",
    description="CMM API with Supabase (PostgreSQL) and AWS S3",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https://(.*\.)?collegemoneymethod\.com",
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
# Literal /schools/prospects paths must be registered before /schools/{school_id}
app.include_router(school_prospects_router)
app.include_router(school_leads_router)
# Before the schools router, so "/schools/me/..." never reads "me" as a school id.
app.include_router(hub_src_session_router)
app.include_router(schools_router)
app.include_router(cohorts_router)
app.include_router(content_router)
app.include_router(submissions_router)
app.include_router(workshops_router)
app.include_router(host_questions_router)
app.include_router(webinar_qa_router)
app.include_router(guest_contacts_router)
app.include_router(paul_booking_router)
app.include_router(paul_booking_admin_router)
app.include_router(storage_router)
app.include_router(search_router)
app.include_router(pages_router)
app.include_router(calculators_router)
app.include_router(app_config_router)
app.include_router(colleges_public_router)
app.include_router(colleges_admin_router)
app.include_router(colleges_admin_edit_router)
app.include_router(colleges_data_set_admin_router)
app.include_router(colleges_data_set_public_router)
app.include_router(assistant_router)
app.include_router(assistant_counselor_router)
app.include_router(assistant_counselor_feedback_router)
app.include_router(assistant_admin_router)
app.include_router(assistant_admin_feedback_router)
app.include_router(assistant_admin_conversations_router)
app.include_router(assistant_admin_settings_router)
app.include_router(analytics_router)
app.include_router(analytics_admin_router)
app.include_router(communications_router)
app.include_router(surveys_router)
app.include_router(survey_configs_router)
app.include_router(survey_review_router)
app.include_router(zoom_webhook_router)
app.include_router(translation_router)
app.include_router(video_cc_router)
app.include_router(video_pipeline_router)
app.include_router(video_pipeline_stream_router)
app.include_router(video_pipeline_reel_router)
app.include_router(emails_webhook_router)
app.include_router(emails_preferences_router)
app.include_router(emails_broadcast_router)
app.include_router(emails_automation_router)
app.include_router(emails_template_router)
app.include_router(emails_preview_router)
app.include_router(sales_demo_sign_router)
app.include_router(cohort_prices_router)


@app.get("/health")
def health():
    """Health check: reports config (no secrets)."""
    return {
        "status": "ok",
        "environment": settings.environment,
        "supabase_url": settings.supabase_url,
        "supabase_db_name": settings.supabase_db_name,
        "s3_bucket": settings.s3_bucket_name or "(not set)",
    }


def main():
    """Run the app (e.g. python -m src.main)."""
    import uvicorn
    uvicorn.run(
        "src.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
    )


if __name__ == "__main__":
    main()
