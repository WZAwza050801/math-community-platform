"""Create a synthetic two-color PNG for the isolated avatar browser test."""
import tempfile
import io
from pathlib import Path
from PIL import Image, ImageDraw

path = Path(tempfile.gettempdir()) / 'community-l184-avatar-sample.png'
image = Image.new('RGB', (640, 320), (210, 48, 42))
draw = ImageDraw.Draw(image)
draw.rectangle((320, 0, 639, 319), fill=(38, 93, 200))
draw.ellipse((60, 60, 260, 260), outline='white', width=8)
draw.rectangle((380, 60, 580, 260), outline='white', width=8)
output = io.BytesIO()
image.save(output, 'PNG')
payload = output.getvalue()
if path.exists():
    if path.read_bytes() != payload:
        raise SystemExit('Existing sample path contains different data; refusing to overwrite.')
else:
    with path.open('xb') as target:
        target.write(payload)
invalid = Path(tempfile.gettempdir()) / 'community-l184-avatar-invalid.png'
bad = b'not a PNG, synthetic browser test'
if invalid.exists():
    if invalid.read_bytes() != bad:
        raise SystemExit('Existing invalid-sample path contains different data; refusing to overwrite.')
else:
    with invalid.open('xb') as target:
        target.write(bad)
print(path)
