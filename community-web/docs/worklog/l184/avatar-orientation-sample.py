"""Create a synthetic PNG whose EXIF requests a 90-degree orientation."""
import io
import tempfile
from pathlib import Path
from PIL import Image

image = Image.new('RGB', (320, 160), 'red')
image.paste('blue', (160, 0, 320, 160))
exif = Image.Exif()
exif[274] = 6
output = io.BytesIO()
image.save(output, 'PNG', exif=exif)
payload = output.getvalue()
path = Path(tempfile.gettempdir()) / 'community-l184-avatar-orientation.png'
if path.exists():
    if path.read_bytes() != payload:
        raise SystemExit('Existing orientation sample differs; refusing to overwrite.')
else:
    with path.open('xb') as target:
        target.write(payload)
print(path)
