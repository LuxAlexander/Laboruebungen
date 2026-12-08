(() => {
  'use strict';

  const data = document.querySelector('#stadium-data');
  if (!data) return;
  const sectors = JSON.parse(data.textContent);
  const links = new Map(Array.from(document.querySelectorAll('[data-sector-id]'),
    link => [Number(link.dataset.sectorId), link]));
  for (const sector of sectors) {
    sector.link = links.get(sector.id);
  }

  const cssValue = (element, name) => getComputedStyle(element).getPropertyValue(name).trim();

  // colors depend on the theme, so they are read again whenever it changes
  function readSectorColors() {
    for (const sector of sectors) {
      sector.color = cssValue(sector.link, '--sector');
      sector.dot = cssValue(sector.link, '--sector-dot');
    }
  }
  readSectorColors();

  function onThemeChange(redraw) {
    new MutationObserver(() => {
      readSectorColors();
      redraw();
    }).observe(document.documentElement, {attributes: true, attributeFilter: ['data-bs-theme', 'data-season']});
  }

  const labels = {a: 'available', s: 'sold', r: 'reserved', p: 'in your basket'};

  function drawSeat(ctx, mark, x, y, width, height, color) {
    if (mark === '-') return;
    ctx.fillStyle = ({s: '#a2aaa5', r: '#030403', p: '#6cbaff'})[mark] || color;
    ctx.fillRect(x, y, width, height);
    if (mark === 's') {
      ctx.strokeStyle = '#42544a';
      ctx.lineWidth = .55;
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(x + width, y + height);
      ctx.moveTo(x + width, y);
      ctx.lineTo(x, y + height);
      ctx.stroke();
    }
  }

  function drawPreview(canvas, rows, color) {
    const ctx = canvas.getContext('2d');
    if (!ctx || !rows.length) return;
    const cellWidth = canvas.width / Math.max(...rows.map(([, marks]) => marks.length));
    const cellHeight = canvas.height / rows.length;
    rows.forEach(([, marks], rowIndex) => {
      for (let i = 0; i < marks.length; i++) {
        drawSeat(ctx, marks[i], i * cellWidth, rowIndex * cellHeight,
          cellWidth * .78, cellHeight * .8, color);
      }
    });
    canvas.dataset.ready = '';
  }

  const active = sectors.find(sector => sector.link.hasAttribute('aria-current'));
  function drawPreviews() {
    if (!active) return;
    for (const link of document.querySelectorAll('.sector-block')) {
      const block = active.blocks.find(item => item.first === Number(link.dataset.block));
      if (block) drawPreview(link.querySelector('canvas'), block.rows, active.dot);
    }
    const rows = new Map(active.blocks.flatMap(block => block.rows));
    for (const link of document.querySelectorAll('.block-row')) {
      const number = Number(link.dataset.row);
      if (rows.has(number)) drawPreview(link.querySelector('canvas'), [[number, rows.get(number)]], active.dot);
    }
  }
  drawPreviews();
  onThemeChange(drawPreviews);

  function setUpPicker(details) {
    const form = details.querySelector('form');
    const sectorInput = form.elements.sector;
    const rowInput = form.elements.row;
    const seatInput = form.elements.number;
    const submit = form.querySelector('button');
    const byId = new Map(sectors.map(s => [s.id, s]));
    let rows = new Map();

    function setSeats() {
      const marks = rows.get(Number(rowInput.value)) || '';
      seatInput.replaceChildren();
      for (let i = 0; i < marks.length; i++) {
        const mark = marks[i];
        if (mark === '-') continue;
        const option = new Option(`Seat ${i + 1}${mark === 'a' ? '' : ` · ${labels[mark]}`}`, i + 1);
        option.disabled = mark !== 'a';
        seatInput.add(option);
      }
      seatInput.selectedIndex = Array.from(seatInput.options).findIndex(option => !option.disabled);
      submit.disabled = seatInput.selectedIndex < 0;
    }

    function setRows(row = '') {
      const sector = byId.get(Number(sectorInput.value));
      rows = new Map(sector.blocks.flatMap(block => block.rows));
      rowInput.replaceChildren(...Array.from(rows.keys(), number => new Option(`Row ${number}`, number)));
      if (row && rows.has(Number(row))) rowInput.value = row;
      setSeats();
    }

    sectorInput.replaceChildren(...sectors.map(s => new Option(`Sector ${s.name}`, s.id)));
    if (form.dataset.activeSector) sectorInput.value = form.dataset.activeSector;
    setRows(form.dataset.activeRow);
    sectorInput.addEventListener('change', () => setRows());
    rowInput.addEventListener('change', setSeats);
    details.hidden = false;
  }

  const details = document.querySelector('#direct-picker');
  if (details) setUpPicker(details);

  const canvas = document.querySelector('#stadium-map');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const width = 960;
  const height = 500;
  const angles = {A: [226, 314], B: [46, 134], C: [158, 202], D: [-22, 22],
    E: [202, 226], F: [314, 338], G: [134, 158], H: [22, 46]};
  const tiers = [[.025, .445], [.55, .985]];

  // A superellipse gives the bowl straight-ish stands and rounded corners around the pitch.
  function pointAt(angle, depth) {
    const radians = angle * Math.PI / 180;
    const x = Math.cos(radians);
    const y = Math.sin(radians);
    const rx = 275 + 151 * depth;
    const ry = 128 + 93 * depth;
    const radius = 1 / ((x / rx) ** 4 + (y / ry) ** 4) ** .25;
    return [width / 2 + x * radius, height / 2 + y * radius];
  }

  function ring(start, end, inner, outer) {
    const path = new Path2D();
    const steps = Math.ceil(end - start);
    for (let i = 0; i <= steps; i++) {
      const point = pointAt(start + (end - start) * i / steps, outer);
      if (i) path.lineTo(...point);
      else path.moveTo(...point);
    }
    for (let i = steps; i >= 0; i--) path.lineTo(...pointAt(start + (end - start) * i / steps, inner));
    path.closePath();
    return path;
  }

  const standardLayout = sectors.length === 8 && sectors.every(s => Object.hasOwn(angles, s.name));
  const stands = sectors.map((sector, i) => {
    const step = 360 / sectors.length;
    const [start, end] = standardLayout ? angles[sector.name] : [i * step - 90, (i + 1) * step - 90];
    return {sector, start, end, hit: ring(start, end, -.035, 1.04),
      tiers: tiers.map(([inner, outer]) => ring(start + .7, end - .7, inner, outer))};
  });
  const concourse = ring(0, 360, -.07, 1.12);
  let hovered = null;

  function drawPitch() {
    const x = 250, y = 137, w = 460, h = 226;
    ctx.fillStyle = cssValue(canvas, '--map-pitch');
    ctx.fillRect(x, y, w, h);
    ctx.fillStyle = cssValue(canvas, '--map-pitch-stripe');
    for (let i = 0; i < 10; i += 2) ctx.fillRect(x + i * w / 10, y, w / 10, h);
    ctx.strokeStyle = cssValue(canvas, '--map-pitch-line');
    ctx.lineWidth = 1.6;
    ctx.strokeRect(x + 10, y + 10, w - 20, h - 20);
    for (const side of [x + 10, x + w - 73]) ctx.strokeRect(side, y + 63, 63, 100);
    for (const side of [x + 10, x + w - 33]) ctx.strokeRect(side, y + 87, 23, 52);
    ctx.beginPath();
    ctx.moveTo(480, y + 10);
    ctx.lineTo(480, y + h - 10);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(480, 250, 30, 0, Math.PI * 2);
    ctx.stroke();
  }

  function drawStand(stand, palette) {
    const {sector, start, end} = stand;
    for (const tier of stand.tiers) {
      ctx.fillStyle = stand === hovered ? palette.standHover : palette.stand;
      ctx.fill(tier);
      ctx.strokeStyle = stand === hovered ? sector.color : palette.line;
      ctx.lineWidth = stand === hovered ? 1.8 : .7;
      ctx.stroke(tier);
    }
    const span = (end - start - 1.4) / sector.blocks.length;
    for (const [index, block] of sector.blocks.entries()) {
      const split = Math.ceil(block.rows.length / 2);
      for (const [r, [, marks]] of block.rows.entries()) {
        const outside = r >= split;
        const [inner, outer] = tiers[Number(outside)];
        const rowCount = outside ? block.rows.length - split : split;
        const depth = inner + (outer - inner) * ((r % split + .5) / rowCount);
        for (let i = 0; i < marks.length; i++) {
          const angle = start + .7 + index * span + .15 + (i + .5) * (span - .3) / marks.length;
          const [x, y] = pointAt(angle, depth);
          drawSeat(ctx, marks[i], x - .8, y - .75, 1.6, 1.5, sector.color);
        }
      }
    }
    const [x, y] = pointAt((start + end) / 2, .495);
    ctx.fillStyle = sector.color;
    ctx.beginPath();
    ctx.roundRect(x - 15, y - 11, 30, 22, 5);
    ctx.fill();
    ctx.fillStyle = '#15211a';
    ctx.font = '800 14px system-ui';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(sector.name, x, y, 28);
  }

  function drawMap() {
    const ratio = Math.max(1, window.devicePixelRatio || 1);
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    ctx.setTransform(canvas.width / width, 0, 0, canvas.height / height, 0, 0);
    const palette = {
      stand: cssValue(canvas, '--map-stand'),
      standHover: cssValue(canvas, '--map-stand-hover'),
      line: cssValue(canvas, '--map-stand-line'),
    };
    ctx.fillStyle = cssValue(canvas, '--map-bg');
    ctx.fillRect(0, 0, width, height);
    ctx.fillStyle = cssValue(canvas, '--map-concourse');
    ctx.fill(concourse);
    drawPitch();
    stands.forEach(stand => drawStand(stand, palette));
  }

  function standAt(event) {
    const rect = canvas.getBoundingClientRect();
    const scale = Math.min(rect.width / width, rect.height / height);
    const x = (event.clientX - rect.x - (rect.width - width * scale) / 2) / scale;
    const y = (event.clientY - rect.y - (rect.height - height * scale) / 2) / scale;
    ctx.save();
    ctx.resetTransform();
    const stand = stands.find(item => ctx.isPointInPath(item.hit, x, y));
    ctx.restore();
    return stand;
  }

  canvas.addEventListener('pointermove', event => {
    const stand = standAt(event);
    if (stand !== hovered) {
      hovered = stand;
      canvas.classList.toggle('hit', Boolean(stand));
      drawMap();
    }
  });
  canvas.addEventListener('pointerleave', () => {
    if (hovered) {
      hovered = null;
      drawMap();
    }
  });
  canvas.addEventListener('click', event => {
    const stand = standAt(event);
    if (stand) window.location.assign(stand.sector.link.href);
  });
  canvas.hidden = false;
  drawMap();
  window.addEventListener('resize', drawMap);
  onThemeChange(drawMap);
})();
