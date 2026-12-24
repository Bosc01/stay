import logging
import os
import re
from html import escape
from urllib.parse import quote

import resend
from fastapi import APIRouter, BackgroundTasks, HTTPException

from db import database_error, get_supabase
from models import ShelterInquiryCreate
from ratelimit import limited

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/shelter", tags=["shelter"])

SITE_URL = os.environ.get("SITE_URL", "https://trystay.org").rstrip("/")


def referral_slug(name: str) -> str:
    """The ?ref= value for a shelter. Same rule as slugifyShelterRef in ShelterPage.jsx."""
    return re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")[:64]


def build_welcome_email(name: str, shelter_name: str) -> dict:
    """Subject, html and text for a shelter that asked for Stay."""
    slug = referral_slug(shelter_name)
    link = f"{SITE_URL}?ref={quote(slug)}" if slug else SITE_URL
    paragraphs = [
        f"Hi {name},",
        f"Thank you for asking about Stay. This is the link for {shelter_name}:",
        link,
        "Send it to an owner who calls about giving up a dog over behavior. They answer "
        "three short questions and get one thing to try today. A bite, a child at risk, "
        "or an owner who is afraid is sent to a certified professional first.",
        "It is free, and there is nothing to install. Your page shows how many owners "
        f"used your link: {SITE_URL}/shelter?ref={quote(slug)}",
        "Reply to this email if you have a question or want a short call.",
        "You are getting this one email because someone entered this address on our "
        "shelter page. If that was not you, ignore it and we will not write again.",
        "Harekas, Stay",
    ]
    # Names come from a public form, so everything is escaped.
    html = "".join(
        f'<p><a href="{escape(p)}">{escape(p)}</a></p>' if p == link else f"<p>{escape(p)}</p>"
        for p in paragraphs
    )
    return {"subject": "Your Stay link", "html": html, "text": "\n\n".join(paragraphs)}


def send_welcome(name: str, shelter_name: str, email: str) -> None:
    """Best effort, after the response. The inquiry is saved either way."""
    try:
        resend.api_key = os.environ.get("RESEND_API_KEY")
        if not resend.api_key:
            logger.warning("RESEND_API_KEY not set, skipping shelter welcome email")
            return
        resend.Emails.send(
            {
                "from": "Stay <hello@trystay.org>",
                "to": email,
                "reply_to": "hello@trystay.org",
                **build_welcome_email(name, shelter_name),
            }
        )
    except Exception as e:
        logger.warning("Shelter welcome email failed to send: %s", e)


@router.post("/inquiry", dependencies=[limited("inquiry")])
def create_shelter_inquiry(body: ShelterInquiryCreate, background_tasks: BackgroundTasks):
    email = body.email.strip().lower()
    try:
        # One welcome per address, however many times the form is sent.
        seen = (
            get_supabase()
            .table("shelter_inquiries")
            .select("id")
            .eq("email", email)
            .limit(1)
            .execute()
        )
        res = (
            get_supabase()
            .table("shelter_inquiries")
            .insert(
                {
                    "name": body.name.strip(),
                    "shelter_name": body.shelter_name.strip(),
                    "email": email,
                    "role": body.role.strip() if body.role else None,
                }
            )
            .execute()
        )
    except Exception as e:
        err = str(e).lower()
        if "shelter_inquiries" in err or "relation" in err or "does not exist" in err:
            raise HTTPException(
                status_code=503,
                detail="Shelter inquiries table not configured. Run shelter_inquiries.sql in Supabase.",
            )
        raise database_error(e)

    if not res.data:
        raise HTTPException(status_code=500, detail="Insert failed")

    if not seen.data:
        background_tasks.add_task(
            send_welcome, body.name.strip(), body.shelter_name.strip(), email
        )

    row = res.data[0] if isinstance(res.data, list) else res.data
    return {"status": "ok", "id": row.get("id")}
