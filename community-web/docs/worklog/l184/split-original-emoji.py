"""Split the two generated transparent masters into individual emoji files."""
from pathlib import Path

from PIL import Image, ImageDraw

root = Path(__file__).resolve().parents[3]
worklog = Path(__file__).resolve().parent
source = worklog / 'emoji-masters'
target = root / 'site_app' / 'static' / 'emoji'
target.mkdir(parents=True, exist_ok=True)
names = ['wave', 'laugh', 'think', 'surprised', 'approve', 'sleepy', 'shy', 'celebrate', 'proved']
assets = []
for group, master in [('compass-cat', 'compass-cat-generated.png'), ('proof-monster', 'proof-monster-generated.png')]:
    sheet = Image.open(source / master).convert('RGBA')
    width, height = sheet.size
    for index, name in enumerate(names):
        row, col = divmod(index, 3)
        box = (round(col * width / 3), round(row * height / 3),
               round((col + 1) * width / 3), round((row + 1) * height / 3))
        item = sheet.crop(box)
        alpha = item.getchannel('A').point(lambda value: 0 if value <= 24 else value)
        item.putalpha(alpha)
        bounds = alpha.getbbox()
        if bounds is None:
            raise ValueError(f'empty emoji: {group}-{name}')
        item = item.crop(bounds)
        item.thumbnail((164, 164), Image.Resampling.LANCZOS)
        canvas = Image.new('RGBA', (192, 192))
        canvas.alpha_composite(item, ((192 - item.width) // 2, (192 - item.height) // 2))
        path = target / f'{group}-{name}.png'
        canvas.save(path, optimize=True)
        assets.append((group, name, canvas))

# Show every item at 48 px on both light and dark backgrounds for visual review.
montage = Image.new('RGB', (9 * 76, 4 * 90), '#f5f7fa')
draw = ImageDraw.Draw(montage)
draw.rectangle((0, 180, montage.width, montage.height), fill='#1f2933')
for index, (_, _, item) in enumerate(assets):
    group_row, col = divmod(index, 9)
    small = item.resize((48, 48), Image.Resampling.LANCZOS)
    for background_row in range(2):
        x, y = col * 76 + 14, (background_row * 2 + group_row) * 90 + 14
        montage.paste(small, (x, y), small)
montage.save(worklog / 'emoji-review-light-dark.png')
print(f'Created {len(assets)} transparent PNGs in {target}')
