// A continuous mountain range on the desk, individual prints on the book covers.
function landscape(canvas, variant) {
  let seed = 728 + variant;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const cover = variant > 0;
  const c = canvas.getContext("2d");
  const width = cover ? 128 : 660,
    height = cover ? 172 : 160;
  canvas.width = width * 2;
  canvas.height = height * 2;
  c.scale(2, 2);
  const [paper, far, mid, near, ink, sun] = [
    ["#f8f8f3", "#dfe7dc", "#c2d5ca", "#82a99c", "#2e665d", "#e58c61"],
    ["#dbe6d7", "#a6c3b4", "#739d8c", "#387667", "#124c43", "#e78650"],
    ["#f3dfbe", "#deb37e", "#cd8547", "#a95932", "#70381e", "#e37238"],
    ["#d4e1ec", "#9bb7cc", "#7897b6", "#476781", "#223e56", "#dc865b"],
  ][variant];

  function path(points, fill, stroke, size = 1) {
    c.beginPath();
    for (const [x, y] of points) c.lineTo(x, y);
    if (fill) {
      c.fillStyle = fill;
      c.fill();
    }
    if (stroke) {
      c.strokeStyle = stroke;
      c.lineWidth = size;
      c.stroke();
    }
  }
  function line(x, y, u, v, color, size) {
    path(
      [
        [x, y],
        [u, v],
      ],
      null,
      color,
      size,
    );
  }
  function ridge(knots, amount) {
    const points = [];
    function split(x, y, u, v, scale) {
      if (u - x <= 1) {
        points.push([x, y]);
        return;
      }
      const a = (x + u) / 2,
        b = (y + v) / 2 + scale * (random() - 0.5);
      split(x, y, a, b, scale * 0.64);
      split(a, b, u, v, scale * 0.64);
    }
    knots.slice(1).forEach(([x, y], i) => split(...knots[i], x, y, amount));
    return points;
  }
  function pine(x, y, h, color) {
    const top = y - h;
    line(x, y, x, top, color, h * 0.023);
    for (let i = 0; i < 24; i++) {
      const t = i / 30 + 0.05,
        w = h * t * (0.09 + random() * 0.14) * (i % 2 ? 1 : -1);
      const b = top + t * h;
      path(
        [
          [x, b - h * 0.05],
          [x + w * 0.58, b],
          [x + w, b + h * 0.084],
          [x + w * 0.55, b + h * 0.055],
          [x + w * 0.72, b + h * 0.085],
          [x, b + h * 0.03],
        ],
        color,
      );
    }
  }
  function layer(knots, color, rough, trees = 0) {
    const pts = ridge(knots, rough);
    path([...pts, [width, height], [0, height]], color);
    c.save();
    c.clip();
    for (let i = 0; i < pts.length; i += 2) {
      const [x, y] = pts[i],
        slope = (pts[i + 9]?.[1] ?? y) - y;
      const d = 3 + random() * 32;
      c.globalAlpha = random() * 0.32;
      path(
        [
          [x, y],
          [x - d * 0.45, y + d * 0.7],
          [x - d * 0.9, y + d],
        ],
        null,
        slope > 0 ? ink : paper,
        random() * 1.4,
      );
    }
    c.restore();
    if (trees) {
      for (const [x, y] of pts) {
        if (random() < 0.46)
          pine(x, y + 2, trees * (0.14 + random() ** 3) * (0.73 + 0.27 * Math.cos(x / 18)), color);
      }
    }
  }
  if (cover) {
    c.fillStyle = paper;
    c.fillRect(0, 0, width, height);
  }
  c.fillStyle = sun;
  c.beginPath();
  c.arc(cover ? 92 : 470, cover ? 82 : 53, cover ? 14 : 25, 0, 2 * Math.PI);
  c.fill();
  if (cover) {
    layer(
      [
        [0, 110],
        [42, 75],
        [76, 114],
        [102, 94],
        [130, 104],
      ],
      far,
      13,
    );
    layer(
      [
        [0, 120],
        [40, 111],
        [62, 117],
        [109, 94],
        [130, 104],
      ],
      mid,
      10,
    );
    layer(
      [
        [0, 110],
        [57, 128],
        [96, 120],
        [130, 116],
      ],
      near,
      7,
      12,
    );
    layer(
      [
        [0, 154],
        [50, 148],
        [130, 128],
      ],
      ink,
      6,
      28,
    );
    for (let i = 0; i < 7; i++) pine(random() * 50, 165, random() * 50 + 20, ink);
  } else {
    for (let i = 0; i < 70; i++) {
      const x = 130 + random() * 490,
        y = 34 + random() * 95;
      line(x, y, x + 4 + random() * 48, y, far, random() * 0.95);
    }
    layer(
      [
        [0, 159],
        [85, 142],
        [164, 105],
        [194, 112],
        [275, 67],
        [317, 87],
        [384, 49],
        [439, 90],
        [511, 69],
        [548, 80],
        [608, 68],
        [665, 99],
      ],
      far,
      15,
    );
    layer(
      [
        [0, 164],
        [156, 140],
        [231, 116],
        [304, 84],
        [326, 90],
        [389, 52],
        [408, 75],
        [423, 72],
        [470, 110],
        [530, 89],
        [590, 107],
        [660, 86],
      ],
      mid,
      14,
    );
    layer(
      [
        [0, 168],
        [180, 150],
        [231, 132],
        [292, 128],
        [349, 109],
        [397, 129],
        [464, 107],
        [511, 97],
        [555, 73],
        [610, 105],
        [661, 92],
      ],
      near,
      10,
      9,
    );
    layer(
      [
        [0, 164],
        [160, 163],
        [294, 143],
        [372, 154],
        [432, 138],
        [490, 146],
        [549, 124],
        [618, 113],
        [660, 99],
      ],
      ink,
      6,
      18,
    );
    for (let i = 0; i < 55; i++) {
      const x = 515 + random() * 135;
      pine(x, 147 - (x - 515) * 0.24, 10 + random() ** 2 * 59, ink);
    }
    for (const [x, y, r] of [
      [245, 62, 5],
      [264, 47, 8],
      [283, 53, 5],
      [228, 72, 3],
      [300, 38, 4],
    ]) {
      path(
        [
          [x - r, y - 3],
          [x - 2, y - 2],
          [x, y],
          [x + 2, y - 3],
          [x + r, y - 5],
          [x + 2, y - 2],
          [x, y + 1],
        ],
        ink,
        ink,
        0.6,
      );
    }
    c.globalAlpha = 0.65;
    for (let i = 0; i < 100; i++) {
      const x = 50 + random() * 409,
        y = 120 + random() * 40;
      line(x, y, x + random() * 78, y, paper, random() * 1.5);
    }
    c.globalAlpha = 1;
  }
  for (let i = 0; i < width * height * 0.55; i++) {
    c.fillStyle = random() > 0.5 ? paper : ink;
    c.globalAlpha = random() * 0.16;
    c.fillRect(random() * width, random() * height, 0.8, 0.8);
  }
}

export function printArt() {
  document.querySelectorAll("canvas[data-print]").forEach((el) => {
    landscape(el, Number(el.dataset.print));
    el.removeAttribute("data-print");
  });
}

export function volume(index) {
  const pages = [1, 2, 3][index];
  let stack = "";
  for (let i = pages - 1; i >= 0; i--) {
    stack += `<g transform="translate(0 ${i * 10 + (3 - pages) * 5})">
      <path fill="currentColor" d="M5 24l20-10 28 13v3L32 41 5 28z"/>
      <path fill="#fffff8" d="M6 20l26 12 20-10v6L32 39 6 27z"/>
      <path fill="var(--tint)" d="M5 19 26 9 53 21 32 33Z"/>
      <path d="M10 17l27 13M23 16l14 6M34 34v4"/>
      ${i === 0 ? '<path fill="#d9764b" stroke="none" d="m18 28 5 2v9l-2.5-3-2.5.5z"/>' : ""}
    </g>`;
  }
  return `<svg class="volume" viewBox="0 0 58 60" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" aria-hidden="true">${stack}</svg>`;
}
