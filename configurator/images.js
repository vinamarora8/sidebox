// The user's own images: making a chosen file small enough to keep, and showing the ones that the Mac has.
// In the layout, an image is only a name.

'use strict';

const IMAGE_PX = 256; // the longest side. More than the board shows, in case that gets bigger

const imageUrls = new Map(); // by name. null: it's on its way, or the Mac doesn't have it
let onImage = () => {};      // called when one arrives. Set by editor.js

// What to show for an image, or null without one
function imageUrl(name) {
  if (typeof name !== 'string') return null;
  if (!imageUrls.has(name)) {
    imageUrls.set(name, null);
    sidebox.image(name).then((png) => {
      if (!png) return;
      imageUrls.set(name, pngUrl(png));
      onImage();
    }, () => {}); // like one that the Mac doesn't have
  }
  return imageUrls.get(name);
}

// Give the Mac the image in a file. Returns its name.
async function keepImage(file) {
  const png = await smallPng(file);
  const name = await sidebox.saveImage(png);
  imageUrls.set(name, pngUrl(png));
  return name;
}

const pngUrl = (png) => `data:image/png;base64,${png}`;

// As base64. The browser can read more kinds of images than the helper.
async function smallPng(file) {
  const image = new Image();
  image.src = URL.createObjectURL(file);
  try {
    await image.decode();
    const canvas = document.createElement('canvas');
    const scale = IMAGE_PX / Math.max(image.naturalWidth, image.naturalHeight);
    canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
    const context = canvas.getContext('2d');
    context.imageSmoothingQuality = 'high';
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/png').split(',')[1];
  } catch {
    throw new Error('That file isn’t an image that can be shown.');
  } finally {
    URL.revokeObjectURL(image.src);
  }
}
