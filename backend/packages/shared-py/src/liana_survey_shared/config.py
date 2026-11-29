"""Settings read from environment variables (see .env.example)."""

from functools import lru_cache
from uuid import UUID

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Services connect as the app user, so row-level security applies.
    database_url: str = "postgresql://survey_app:change-me-app@localhost:5432/survey"
    rabbitmq_url: str = "amqp://survey:change-me-rabbit@localhost:5672/"

    # Answer links (#5, #42): where readers open them, and the key that signs them.
    # Set LINK_SIGNING_SECRET to a long random value outside local development.
    public_base_url: str = "http://localhost:8000"
    link_signing_secret: str = "change-me-link-secret"
    # LianaMailer's placeholder for the contact id in newsletter snippet links (#40).
    mailer_reader_tag: str = "$id$"

    # Where the admin app runs; "new responses" emails link to its results page.
    app_base_url: str = "http://localhost:4200"
    # "New responses" emails: at most one per survey per interval. The worker
    # checks for due emails every sweep.
    response_digest_interval_seconds: int = Field(default=3600, gt=0)
    response_digest_sweep_seconds: int = Field(default=60, gt=0)

    auth_mode: str = "dev"
    dev_tenant_id: UUID = UUID("00000000-0000-4000-8000-000000000001")
    dev_tenant_name: str = "Example Members Association"
    dev_user_id: UUID = UUID("00000000-0000-4000-8000-000000000101")
    dev_user_name: str = "Anna Virtanen"
    dev_user_email: str = "anna.virtanen@example.org"

    # mock = log "Contact me" requests only. lianaautomation = send them through each
    # organisation's own connection from the Integrations page.
    liana_adapter: str = "mock"
    # mock = log the email only. No real mail adapter yet.
    notification_mail_adapter: str = "mock"
    # Encrypts the LianaAutomation client secrets saved on the Integrations page.
    # Use a long random value outside local development; changing it makes saved
    # secrets unreadable (the page then asks for them again).
    integration_secret_key: str = "change-me-integration-secret-key"
    # LianaMailer REST API (HMAC signing), used by the connector to turn a reader's
    # contact id into the email address LianaAutomation matches contacts by. Server
    # settings only, never in the front end. Host e.g. rest.lianamailer.com; "demo"
    # is a built-in fake for local development (AUTH_MODE=dev). Empty = not set up.
    lianamailer_api_host: str = ""
    lianamailer_api_user: str = ""
    lianamailer_api_secret: str = ""
    lianamailer_api_realm: str = "EUR"

    # Comment insights (Results tab). mock = works offline, no model or LLM.
    # hdbscan = multilingual embeddings + HDBSCAN (needs data-analyzer[ai]).
    insights_grouper: str = "mock"
    # mock only for now: which LLM to use is still Liana's decision (docs/gdpr.md).
    insights_writer: str = "mock"
    # AI segment builder (Results tab): names and describes the suggested segments.
    # mock only for now, like insights_writer. Who is in a segment is always code.
    segments_writer: str = "mock"


@lru_cache
def get_settings() -> Settings:
    return Settings()
