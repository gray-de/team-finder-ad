import hashlib
import uuid
from io import BytesIO

from django.conf import settings
from django.core.files.base import ContentFile
from PIL import Image, ImageDraw, ImageFont

from core.constants import (
    AVATAR_CENTER,
    AVATAR_COLORS,
    AVATAR_FONT_SIZE,
    AVATAR_INITIAL_LENGTH,
    AVATAR_SIZE,
    AVATAR_TEXT_COLOR,
    HEXADECIMAL_BASE,
)


def generate_avatar(email, name):
    color = AVATAR_COLORS[
        int(hashlib.sha256(email.encode()).hexdigest(), HEXADECIMAL_BASE)
        % len(AVATAR_COLORS)
    ]
    picture = Image.new("RGB", (AVATAR_SIZE, AVATAR_SIZE), color)
    font = ImageFont.truetype(
        str(
            settings.BASE_DIR / "static/fonts/Neue_Haas_Grotesk_Display_Pro_75_Bold.otf"
        ),
        AVATAR_FONT_SIZE,
    )
    ImageDraw.Draw(picture).text(
        (AVATAR_CENTER, AVATAR_CENTER),
        (name[:AVATAR_INITIAL_LENGTH] or "?").upper(),
        fill=AVATAR_TEXT_COLOR,
        font=font,
        anchor="mm",
    )
    output = BytesIO()
    picture.save(output, format="PNG")
    return ContentFile(output.getvalue(), name=f"{uuid.uuid4()}.png")
