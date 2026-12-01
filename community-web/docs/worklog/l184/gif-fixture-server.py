"""Isolated GIF compatibility fixture; never use with a real community database."""
import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root))
expected = Path(os.environ['TEMP']) / 'community-l184-gif-v1.sqlite'
if os.environ.get('SITE_ENV') != 'test' or Path(os.environ.get('COMMUNITY_DB', '')).resolve() != expected.resolve():
    raise SystemExit('Refusing to run outside the isolated GIF fixture database')

from PIL import Image, ImageChops
import uvicorn
from fastapi.responses import FileResponse
from site_app.emoji import EMOJI
from site_app.main import create_app

image = Image.open(root / 'site_app/static/emoji/compass-cat-wave.png').convert('RGBA')
shifted = ImageChops.offset(image, 4, 0)
gif = Path(os.environ['TEMP']) / 'community-l184-fixture.gif'
image.save(gif, save_all=True, append_images=[shifted], duration=200, loop=0, disposal=2)
EMOJI['fixture-gif'] = {'id': 'fixture-gif', 'name': '测试动态表情', 'alt': '圆规猫动态测试',
                        'file': 'fixture-gif.gif', 'groupName': '动态测试'}
app = create_app()

@app.get('/gif-test-fixture')
def gif_test_fixture():
    return FileResponse(gif, media_type='image/gif')

uvicorn.run(app, host='127.0.0.1', port=18982)
