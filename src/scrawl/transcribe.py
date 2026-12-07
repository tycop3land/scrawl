import anthropic

from scrawl.config import ANTHROPIC_API_KEY, TRANSCRIPTION_MODEL

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

TRANSCRIPTION_PROMPT = (
    "Transcribe all handwritten text from this image exactly as written. "
    "Preserve the original structure including line breaks, bullet points, "
    "headings, and any diagrams described in words. "
    "If text is unclear, make your best guess and wrap it in [brackets]. "
    "If the page is blank or contains only drawings with no text, respond with [blank page]."
)


def transcribe_page(image_base64: str) -> str:
    response = client.messages.create(
        model=TRANSCRIPTION_MODEL,
        max_tokens=4096,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/png",
                            "data": image_base64,
                        },
                    },
                    {"type": "text", "text": TRANSCRIPTION_PROMPT},
                ],
            }
        ],
    )
    return response.content[0].text


def transcribe_pages(images_base64: list[str]) -> list[str]:
    return [transcribe_page(img) for img in images_base64]
