async page => {
  await page.goto('http://127.0.0.1:18946/');
  return await page.evaluate(async () => {
    const image = new Image();
    image.src = '/orientation.png';
    await image.decode();
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 256;
    const side = Math.min(image.naturalWidth, image.naturalHeight);
    const top = image.naturalHeight - side;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(image, 0, top, side, side, 0, 0, 256, 256);
    return {width: image.naturalWidth, height: image.naturalHeight, center: Array.from(ctx.getImageData(128, 128, 1, 1).data)};
  });
}
