import base64
import os
import re
import tempfile
from email.utils import parseaddr

from .registry import ToolError, ToolRegistry, ToolSpec


SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]
_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CREDENTIALS_PATH = os.path.join(_BASE_DIR, "credentials.json")
TOKEN_PATH = os.path.join(_BASE_DIR, "token.json")
_reported_email_ids: list[str] = []
_email_summarizer = None


def set_email_summarizer(summarizer) -> None:
    global _email_summarizer
    _email_summarizer = summarizer


def _gmail_service():
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as e:
        raise ToolError(
            "Gmail access requires the Google API packages from requirements.txt."
        ) from e

    credentials = None
    if os.path.isfile(TOKEN_PATH):
        credentials = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
    if credentials and credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
    if not credentials or not credentials.valid:
        if not os.path.isfile(CREDENTIALS_PATH):
            raise ToolError(
                f"Add a Google Desktop OAuth client file at {CREDENTIALS_PATH} "
                "before using Gmail."
            )
        flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_PATH, SCOPES)
        credentials = flow.run_local_server(port=0)

    token_dir = os.path.dirname(TOKEN_PATH)
    os.makedirs(token_dir, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=token_dir, delete=False
        ) as token_file:
            temporary_path = token_file.name
            token_file.write(credentials.to_json())
        os.replace(temporary_path, TOKEN_PATH)
    except OSError as e:
        raise ToolError("Could not save the local Gmail OAuth token.") from e
    finally:
        if temporary_path and os.path.exists(temporary_path):
            try:
                os.remove(temporary_path)
            except FileNotFoundError:
                pass
    return build("gmail", "v1", credentials=credentials, cache_discovery=False)


def _execute(request):
    try:
        return request.execute()
    except Exception as e:
        raise ToolError(f"Gmail request failed: {e}") from e


def _headers(payload: dict) -> dict[str, str]:
    return {
        item.get("name", "").lower(): item.get("value", "")
        for item in payload.get("headers", [])
    }


def _plain_text(payload: dict) -> str:
    mime_type = payload.get("mimeType", "")
    body = payload.get("body", {})
    if mime_type == "text/plain" and body.get("data"):
        try:
            data = base64.urlsafe_b64decode(body["data"] + "===")
            return data.decode("utf-8", errors="replace")
        except (ValueError, TypeError):
            return ""
    for part in payload.get("parts", []):
        text = _plain_text(part)
        if text:
            return text
    return ""


def list_emails(max_results: int = 5) -> str:
    global _reported_email_ids
    if not 1 <= max_results <= 10:
        raise ToolError("Email list size must be from 1 to 10.")

    gmail = _gmail_service()
    result = _execute(
        gmail.users().messages().list(
            userId="me", labelIds=["INBOX"], maxResults=max_results
        )
    )
    messages = result.get("messages", [])
    _reported_email_ids = [message["id"] for message in messages if "id" in message]
    if not _reported_email_ids:
        return "There are no messages in the inbox."

    summaries = []
    for index, message_id in enumerate(_reported_email_ids, start=1):
        message = _execute(
            gmail.users().messages().get(
                userId="me", id=message_id, format="metadata",
                metadataHeaders=["From", "Subject"],
            )
        )
        headers = _headers(message.get("payload", {}))
        sender = headers.get("from", "Unknown sender")
        subject = headers.get("subject", "No subject")
        summaries.append(f"{index}. From {sender}, subject {subject}")
    return "Recent inbox messages: " + "; ".join(summaries)


def summarize_email(email_number: int) -> str:
    if not 1 <= email_number <= len(_reported_email_ids):
        raise ToolError("List inbox messages first, then choose a valid email number.")

    message_id = _reported_email_ids[email_number - 1]
    gmail = _gmail_service()
    message = _execute(
        gmail.users().messages().get(userId="me", id=message_id, format="full")
    )
    headers = _headers(message.get("payload", {}))
    sender = headers.get("from", "Unknown sender")
    subject = headers.get("subject", "No subject")
    body = _plain_text(message.get("payload", {})) or message.get("snippet", "")
    body = re.sub(r"\s+", " ", body).strip()[:12000]
    if not body:
        return f"Email from {sender}, subject {subject}, has no readable text body."
    if _email_summarizer is None:
        excerpt = body[:400]
        return f"Email from {sender}, subject {subject}. Excerpt: {excerpt}"
    summary = _email_summarizer(sender, subject, body)
    return f"Email from {sender}, subject {subject}. {summary}"


def _make_raw_message(to: str, subject: str, body: str) -> str:
    from email.message import EmailMessage

    parsed_to = parseaddr(to)[1]
    if (
        parsed_to != to.strip()
        or not re.fullmatch(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+", parsed_to)
    ):
        raise ToolError("Provide one valid recipient email address.")
    if (
        not subject.strip()
        or "\r" in subject
        or "\n" in subject
        or not body.strip()
    ):
        raise ToolError("Subject and body must be non-empty, and the subject cannot contain line breaks.")
    message = EmailMessage()
    message["To"] = parsed_to
    message["Subject"] = subject.strip()
    message.set_content(body)
    return base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")


def create_draft(to: str, subject: str, body: str) -> str:
    raw = _make_raw_message(to, subject, body)
    gmail = _gmail_service()
    draft = _execute(
        gmail.users().drafts().create(
            userId="me", body={"message": {"raw": raw}}
        )
    )
    draft_id = draft.get("id")
    if not draft_id:
        raise ToolError("Gmail did not return an ID for the saved draft.")
    return f"Draft saved. Its ID is {draft_id}. Nothing has been sent."


def send_draft(draft_id: str) -> str:
    if not draft_id.strip():
        raise ToolError("A draft ID is required.")
    gmail = _gmail_service()
    _execute(
        gmail.users().drafts().send(
            userId="me", body={"id": draft_id.strip()}
        )
    )
    return "The confirmed draft has been sent."


def trash_email(email_number: int) -> str:
    if not 1 <= email_number <= len(_reported_email_ids):
        raise ToolError("List inbox messages first, then choose a valid email number.")
    message_id = _reported_email_ids[email_number - 1]
    gmail = _gmail_service()
    _execute(
        gmail.users().messages().trash(userId="me", id=message_id)
    )
    return f"Moved email {email_number} to Trash."


def register_mail_tools(registry: ToolRegistry) -> None:
    registry.register(ToolSpec(
        name="list_emails",
        description="List up to 10 recent inbox email sender and subject lines.",
        parameters={
            "type": "object",
            "properties": {
                "max_results": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                }
            },
            "required": [],
            "additionalProperties": False,
        },
        run=list_emails,
    ))
    registry.register(ToolSpec(
        name="summarize_email",
        description="Summarize an email by its number in the latest inbox listing.",
        parameters={
            "type": "object",
            "properties": {
                "email_number": {"type": "integer", "minimum": 1, "maximum": 10}
            },
            "required": ["email_number"],
            "additionalProperties": False,
        },
        run=summarize_email,
    ))
    registry.register(ToolSpec(
        name="create_email_draft",
        description="Save an email draft without sending it.",
        parameters={
            "type": "object",
            "properties": {
                "to": {"type": "string", "minLength": 3, "maxLength": 254},
                "subject": {"type": "string", "minLength": 1, "maxLength": 300},
                "body": {"type": "string", "minLength": 1, "maxLength": 10000},
            },
            "required": ["to", "subject", "body"],
            "additionalProperties": False,
        },
        run=create_draft,
    ))
    registry.register(ToolSpec(
        name="send_email_draft",
        description="Send a saved Gmail draft. Requires spoken confirmation.",
        parameters={
            "type": "object",
            "properties": {
                "draft_id": {"type": "string", "minLength": 1, "maxLength": 256}
            },
            "required": ["draft_id"],
            "additionalProperties": False,
        },
        run=send_draft,
        requires_confirmation=True,
    ))
    registry.register(ToolSpec(
        name="trash_email",
        description="Move a numbered message in the latest inbox listing to Trash. Requires spoken confirmation.",
        parameters={
            "type": "object",
            "properties": {
                "email_number": {"type": "integer", "minimum": 1, "maximum": 10}
            },
            "required": ["email_number"],
            "additionalProperties": False,
        },
        run=trash_email,
        requires_confirmation=True,
    ))
