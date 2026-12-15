// Each request is independent. Decode, process and encode on the device.
const ranges = {
  Canny: {low: [0, 254], high: [1, 255]},
  Sobel: {gain: [1, 8]},
  中值滤波: {ksize: [1, 11, 2], noise: [0, 30]},
  高斯平滑: {sigma: [1, 10]},
  降采样: {factor: [2, 8], sigma: [0, 6]},
  直方图均衡: {strength: [0, 100]},
};
class InputError extends Error {}
const invalidImage = '无法读取图片，请使用完整的静态 JPEG、PNG 或 WebP 图片。';

function validate(method, params) {
  if (typeof method !== 'string' || !Object.hasOwn(ranges, method)) {
    throw new InputError('请选择支持的图像处理方法。');
  }
  const spec = ranges[method];
  if (!params || typeof params !== 'object' || Object.keys(params).length !== Object.keys(spec).length) {
    throw new InputError('参数与所选实验不匹配。');
  }
  for (const [key, [min, max, step = 1]] of Object.entries(spec)) {
    const n = params[key];
    if (!Number.isInteger(n) || n < min || n > max || (n - min) % step !== 0) {
      throw new InputError('请检查参数范围和步长。');
    }
  }
  if (method === 'Canny' && params.low >= params.high) throw new InputError('低阈值必须小于高阈值。');
}

function checkSize(w, h) {
  if (Math.min(w, h) < 2 || Math.max(w, h) > 16384 || w * h > 16000000) {
    throw new InputError('图像每边须为 2 至 16384 像素，总像素不超过 1600 万。');
  }
}

// Reject large canvas dimensions and animated containers before bitmap allocation.
function inspect(view) {
  const length = view.byteLength;
  const u16 = i => view.getUint16(i);
  const u32 = i => view.getUint32(i);
  const animated = '请从动图中选择一帧静态图片。';
  if (u32(0) === 0x89504e47 && u32(4) === 0x0d0a1a0a) {
    checkSize(u32(16), u32(20));
    for (let i = 8; i + 12 <= length; i += 12 + u32(i)) {
      if (u32(i + 4) === 0x6163544c) throw new InputError(animated); // acTL
      if (u32(i + 4) === 0x49444154) return; // IDAT
    }
  } else if (u16(0) === 0xffd8) {
    let i = 2;
    while (i + 4 <= length && view.getUint8(i) === 255) {
      while (i < length && view.getUint8(i) === 255) i++;
      const marker = view.getUint8(i++);
      if ([0xc0, 0xc1, 0xc2, 0xc3].includes(marker)) return checkSize(u16(i + 5), u16(i + 3));
      if (marker === 0xda || u16(i) < 2) break;
      i += u16(i);
    }
  } else if (u32(0) === 0x52494646 && u32(8) === 0x57454250) {
    const type = u32(12);
    if (type === 0x56503858) { // VP8X
      if (view.getUint8(20) & 2) throw new InputError(animated);
      const u24 = i => view.getUint16(i, true) + 65536 * view.getUint8(i + 2);
      return checkSize(1 + u24(24), 1 + u24(27));
    }
    if (type === 0x5650384c) { // VP8L
      const bits = view.getUint32(21, true);
      return checkSize(1 + (bits & 16383), 1 + ((bits >>> 14) & 16383));
    }
    if (type === 0x56503820) return checkSize(view.getUint16(26, true) & 16383, view.getUint16(28, true) & 16383);
  }
  throw new InputError(invalidImage);
}

async function pixels(blob) {
  if (!(blob instanceof Blob) || !blob.size || blob.size > 8 * 1024 * 1024) {
    throw new InputError('请选择大小不超过 8 MB 的非空图片。');
  }
  let image;
  try {
    inspect(new DataView(await blob.arrayBuffer()));
    image = await createImageBitmap(blob, {imageOrientation: 'from-image'});
    checkSize(image.width, image.height);
    const scale = Math.min(1, 1400 / Math.max(image.width, image.height));
    const w = Math.max(1, Math.round(image.width * scale));
    const h = Math.max(1, Math.round(image.height * scale));
    const context = new OffscreenCanvas(w, h).getContext('2d');
    context.fillStyle = '#fff';
    context.fillRect(0, 0, w, h);
    context.imageSmoothingQuality = 'high';
    context.drawImage(image, 0, 0, w, h);
    return context.getImageData(0, 0, w, h);
  } catch (error) {
    throw error instanceof InputError ? error : new InputError(invalidImage);
  } finally {
    image?.close();
  }
}

function absoluteDifference(a, b) {
  let total = 0;
  for (let i = 0; i < a.length; i++) total += Math.abs(a[i] - b[i]);
  return (total / (a.length * 0.75)).toFixed(2); // Opaque RGBA, average only RGB.
}

function saltPepper(data, noise) {
  let state = 2026;
  for (let i = 0; i < data.length; i += 4) {
    state = (Math.imul(1664525, state) + 1013904223) >>> 0;
    const v = state / 4294967296;
    if (v < noise / 200 || v >= 1 - noise / 200) {
      data[i] = data[i + 1] = data[i + 2] = v < 0.5 ? 0 : 255;
    }
  }
}

function processImage(cv, image, method, p) {
  const owned = [];
  function mat(...args) {
    const value = new cv.Mat(...args);
    owned.push(value);
    return value;
  }
  const stats = {};
  const {width, height} = image;
  try {
    const source = mat(height, width, cv.CV_8UC4);
    source.data.set(image.data);
    const gray = mat(), result = mat(), temp = mat();
    cv.cvtColor(source, gray, cv.COLOR_RGBA2GRAY);
    if (method === 'Canny') {
      cv.GaussianBlur(gray, temp, new cv.Size(3, 3), 0.9);
      cv.Canny(temp, result, p.low, p.high, 3, true);
      stats['边缘占比'] = (100 * cv.countNonZero(result) / (width * height)).toFixed(2) + '%';
    } else if (method === 'Sobel') {
      const dx = mat(), dy = mat();
      cv.Sobel(gray, dx, cv.CV_32F, 1, 0, 3);
      cv.Sobel(gray, dy, cv.CV_32F, 0, 1, 3);
      cv.magnitude(dx, dy, temp);
      stats['平均梯度幅值'] = cv.mean(temp)[0].toFixed(2);
      temp.convertTo(result, cv.CV_8U, p.gain / 4);
    } else if (method === '中值滤波') {
      source.copyTo(temp);
      saltPepper(temp.data, p.noise);
      if (p.ksize === 1) temp.copyTo(result);
      else cv.medianBlur(temp, result, p.ksize);
      stats['平均绝对误差'] = absoluteDifference(source.data, result.data);
    } else if (method === '高斯平滑') {
      cv.GaussianBlur(source, result, new cv.Size(0, 0), p.sigma);
      stats['平均绝对变化'] = absoluteDifference(source.data, result.data);
    } else if (method === '降采样') {
      if (p.sigma) cv.GaussianBlur(source, temp, new cv.Size(0, 0), p.sigma);
      const w = Math.ceil(width / p.factor), h = Math.ceil(height / p.factor);
      result.create(h, w, cv.CV_8UC4);
      const input = (p.sigma ? temp : source).data32S;
      const output = result.data32S;
      for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) output[y * w + x] = input[(y * width + x) * p.factor];
      }
      stats['保留像素比例'] = (100 * w * h / (width * height)).toFixed(2) + '%';
    } else {
      cv.equalizeHist(gray, temp);
      cv.addWeighted(gray, 1 - p.strength / 100, temp, p.strength / 100, 0, result);
      const mean = cv.mean(result)[0];
      let variance = 0;
      for (const value of result.data) variance += (value - mean) ** 2;
      stats['灰度标准差'] = Math.sqrt(variance / (width * height)).toFixed(2);
    }
    const rgba = mat();
    if (result.channels() === 1) cv.cvtColor(result, rgba, cv.COLOR_GRAY2RGBA);
    const bytes = new Uint8ClampedArray((result.channels() === 1 ? rgba : result).data);
    if (method === 'Canny') {
      for (let i = 0; i < bytes.length; i += 4) {
        if (!bytes[i]) {
          bytes[i] = 16;
          bytes[i + 1] = 21;
          bytes[i + 2] = 31;
        }
      }
    }
    stats['输出尺寸'] = result.cols + ' × ' + result.rows;
    return {output: new ImageData(bytes, result.cols, result.rows), stats};
  } finally {
    for (const m of owned) m.delete();
  }
}

let ready;
function loadOpencv() {
  if (!ready) {
    ready = new Promise((resolve, reject) => {
      importScripts('./opencv.js');
      // Some OpenCV builds expose a self-resolving thenable. Resolve a wrapper.
      if (self.cv.Mat) resolve({cv: self.cv});
      else self.cv.then(cv => resolve({cv}), reject);
    }).catch(() => {
      ready = null;
      throw new InputError('图像引擎加载失败，请刷新后重试。');
    });
  }
  return ready;
}

async function run({id, blob, method, params}) {
  try {
    validate(method, params);
    const image = await pixels(blob);
    const {cv} = await loadOpencv();
    const {output, stats} = processImage(cv, image, method, params);
    const canvas = new OffscreenCanvas(output.width, output.height);
    canvas.getContext('2d').putImageData(output, 0, 0);
    const png = await canvas.convertToBlob({type: 'image/png'});
    self.postMessage({id, png, stats});
  } catch (error) {
    self.postMessage({id, error: error instanceof InputError ? error.message : '图像处理失败，请换一张图片或调整参数。'});
  }
}

// Serialize decoding to bound peak image and WebAssembly memory during rapid edits.
let queue = Promise.resolve();
self.onmessage = event => {
  queue = queue.then(() => run(event.data || {}));
};
