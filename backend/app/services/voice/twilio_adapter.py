"""Twilio TwiML XML builder for natural speech interaction."""
from xml.sax.saxutils import escape


def build_twiml_gather(
    text: str,
    action_url: str,
    *,
    language: str = "en-US",
    timeout: int = 6,
) -> str:
    """Return TwiML that speaks `text` and listens for natural speech with barge-in."""
    safe_text = escape(text)
    safe_action = escape(action_url)
    safe_lang = escape(language)
    no_input_msg = (
        "No escuché una respuesta. Por favor llame de nuevo para continuar su registro. Hasta pronto."
        if language.startswith("es")
        else "I did not hear a response. Please call back whenever you are ready to finish registration. Goodbye."
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        f'<Gather input="speech" action="{safe_action}" method="POST" '
        f'speechTimeout="auto" bargeIn="true" language="{safe_lang}" timeout="{timeout}">'
        f'<Say language="{safe_lang}">{safe_text}</Say>'
        "</Gather>"
        f'<Say language="{safe_lang}">{escape(no_input_msg)}</Say>'
        "<Hangup/>"
        "</Response>"
    )


def build_twiml_hangup(text: str, *, language: str = "en-US") -> str:
    """Return TwiML that speaks a closing message and ends the call gracefully."""
    safe_text = escape(text)
    safe_lang = escape(language)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        f'<Say language="{safe_lang}">{safe_text}</Say>'
        "<Hangup/>"
        "</Response>"
    )
