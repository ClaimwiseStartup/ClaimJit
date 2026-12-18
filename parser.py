"""Turn a clinical note into billing codes with Claude.

Claude only reads the note. Every coding decision after that is made by the
deterministic rules in claim_validator/.
"""
import anthropic
from pydantic import BaseModel, Field

import settings


class ParsedLine(BaseModel):
    procedure_code: str = Field(description="CPT or HCPCS code, e.g. 99213")
    modifiers: list[str] = Field(default_factory=list, description="Modifiers on this line only, without dashes, e.g. ['25']")


class ParsedNote(BaseModel):
    lines: list[ParsedLine]
    icd10_codes: list[str] = Field(description="ICD-10-CM diagnosis codes, primary first")
    reasoning: str = Field(description="Brief explanation of why these codes were chosen")


class NoteParsingError(Exception):
    """The AI service failed or returned something unusable. Message is safe to show users."""


class NoteParsingUnavailable(Exception):
    """Note parsing is switched off because no API key is configured."""


PROMPT = """You are a medical coding assistant. Read the clinical note and extract the billing codes.

Return one line per billed service (CPT or HCPCS code), with any modifiers that belong to that line.
Only add a modifier when the note documents the reason for it. List ICD-10-CM diagnoses, primary first.

Clinical note:
{note}"""

_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    cfg = settings.get()
    if not cfg.anthropic_api_key:
        raise NoteParsingUnavailable("Note parsing is turned off on this server (no ANTHROPIC_API_KEY set).")
    if _client is None:
        _client = anthropic.Anthropic(api_key=cfg.anthropic_api_key, timeout=30.0, max_retries=2)
    return _client


def parse_clinical_note(note: str) -> ParsedNote:
    client = _get_client()
    try:
        response = client.messages.parse(
            model=settings.get().anthropic_model,
            max_tokens=2048,
            messages=[{"role": "user", "content": PROMPT.format(note=note)}],
            output_format=ParsedNote,
        )
    except anthropic.AuthenticationError as e:
        raise NoteParsingError("The AI service rejected the server's API key. The key needs to be replaced.") from e
    except anthropic.PermissionDeniedError as e:
        raise NoteParsingError("The server's API key isn't allowed to use this model.") from e
    except anthropic.RateLimitError as e:
        raise NoteParsingError("The AI service is busy right now. Try again in a minute.") from e
    except (anthropic.APITimeoutError, anthropic.APIConnectionError) as e:
        raise NoteParsingError("Couldn't reach the AI service. Try again in a minute.") from e
    except anthropic.APIStatusError as e:
        raise NoteParsingError(f"The AI service returned an error ({e.status_code}).") from e
    except anthropic.AnthropicError as e:
        # Includes replies that don't match the schema.
        raise NoteParsingError("The AI returned codes in a format we couldn't read. Try again.") from e

    if response.stop_reason == "refusal":
        raise NoteParsingError("The AI declined to code this note.")
    if response.stop_reason == "max_tokens" or response.parsed_output is None:
        raise NoteParsingError("The AI's answer was cut off. Try a shorter note.")
    return response.parsed_output
