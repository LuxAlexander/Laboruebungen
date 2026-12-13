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
    details.addEventListener('seats-changed', () => setRows(rowInput.value));
    details.hidden = false;
  }

  const details = document.querySelector('#direct-picker');
  if (details) setUpPicker(details);

  // Seat buttons: add or remove the seat in the background, so the page keeps its scroll position.
  // If the request fails, the form is sent the normal way (with a page reload).
  let redrawMap = () => {};
  const seatForm = document.querySelector('form.numbered-seats');
  if (seatForm && window.fetch) {
    const feedback = document.querySelector('.seat-feedback');
    const rowNumber = Number(seatForm.dataset.row);
    const marks = {available: 'a', selected: 'p', sold: 's'};
    let plainSubmit = false;
    let queue = Promise.resolve();

    const setCount = (element, value) => { if (element) element.textContent = value; };
    const setFeedback = (text, error) => {
      if (!feedback) return;
      feedback.textContent = text;
      feedback.toggleAttribute('data-error', error);
    };
    // keeps the data of the map and the direct picker in step with the buttons
    const markSeat = (number, mark) => {
      const row = active?.blocks.flatMap(block => block.rows).find(([n]) => n === rowNumber);
      if (row) row[1] = row[1].slice(0, number - 1) + mark + row[1].slice(number);
    };

    async function toggleSeat(button) {
      const body = new FormData(seatForm);
      body.set('seat_id', button.value);
      const response = await fetch(seatForm.action, {method: 'POST', body, headers: {Accept: 'application/json'}});
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const result = await response.json();
      if (result.redirect) {
        window.location.assign(result.redirect);
        return;
      }
      const number = Number(button.dataset.seat);
      const previous = button.dataset.state;
      button.dataset.state = result.state;
      button.setAttribute('aria-label', `Seat ${number}, ${result.state}`);
      if (result.state === 'sold') {
        button.disabled = true;
        button.insertAdjacentHTML('beforeend', '<span aria-hidden="true">×</span>');
      }
      const freeChange = (result.state === 'available') - (previous === 'available');
      for (const element of document.querySelectorAll('[data-row-free], .sector-link[aria-current] [data-sector-free]')) {
        setCount(element, Number(element.textContent) + freeChange);
      }
      for (const element of document.querySelectorAll('[data-basket-count], #basket-count')) {
        setCount(element, result.count);
      }
      markSeat(number, marks[result.state]);
      redrawMap();
      if (details) details.dispatchEvent(new Event('seats-changed'));
      const seats = `${result.count} seat${result.count === 1 ? '' : 's'} in your basket.`;
      if (result.error) setFeedback(result.error, true);
      else setFeedback(`Seat ${number} ${result.state === 'selected' ? 'added' : 'removed'}. ${seats}`, false);
    }

    seatForm.addEventListener('submit', event => {
      const button = event.submitter;
      if (plainSubmit || !button || button.name !== 'seat_id') return;
      event.preventDefault();
      // one request at a time, in the order of the clicks
      queue = queue.then(() => toggleSeat(button)).catch(() => {
        plainSubmit = true;
        seatForm.requestSubmit(button);
      });
    });
  }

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
  // Crops are windows into the overview's coordinates, not rotated seat plans.
  const crops = {A: [242, 8, 476, 262], B: [242, 230, 476, 262],
    C: [20, 140, 440, 220], D: [500, 140, 440, 220],
    E: [40, 16, 480, 240], F: [440, 16, 480, 240],
    G: [40, 244, 480, 240], H: [440, 244, 480, 240]};
  const zoomed = standardLayout && Boolean(active);
  const [viewX, viewY, viewWidth, viewHeight] = zoomed ? crops[active.name] : [0, 0, width, height];
  const activeBlock = Number(canvas.dataset.activeBlock);
  const activeRow = Number(canvas.dataset.activeRow);
  const stands = sectors.map((sector, i) => {
    const step = 360 / sectors.length;
    const [start, end] = standardLayout ? angles[sector.name] : [i * step - 90, (i + 1) * step - 90];
    return {sector, start, end, hit: ring(start, end, -.035, 1.04),
      tiers: tiers.map(([inner, outer]) => ring(start + .7, end - .7, inner, outer))};
  });
  const concourse = ring(0, 360, -.07, 1.12);
  let hovered = null;

  const crestY = 250;
  const crestSize = 34;
  const crests = ['home', 'away'].map((side, i) => ({
    x: i === 0 ? 424 : 536,
    initials: canvas.dataset[`${side}Initials`],
    src: canvas.dataset[`${side}Crest`],
  })).filter(({x}) => x - crestSize / 2 >= viewX && x + crestSize / 2 <= viewX + viewWidth
    && crestY - crestSize / 2 >= viewY && crestY + crestSize / 2 <= viewY + viewHeight);

  function drawCrests() {
    for (const {x, initials, image} of crests) {
      if (image?.naturalWidth) {
        const scale = crestSize / Math.max(image.naturalWidth, image.naturalHeight);
        const w = image.naturalWidth * scale, h = image.naturalHeight * scale;
        ctx.drawImage(image, x - w / 2, crestY - h / 2, w, h);
      } else if (initials) {
        ctx.fillStyle = '#f0f3ea';
        ctx.font = '800 13px system-ui';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(initials, x, crestY, crestSize);
      }
    }
  }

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
    drawCrests();
  }

  function drawStand(stand, palette) {
    const {sector, start, end} = stand;
    const emphasized = stand === hovered || (zoomed && sector === active);
    const dimmed = zoomed && !emphasized;
    for (const tier of stand.tiers) {
      ctx.fillStyle = emphasized ? palette.standHover : palette.stand;
      ctx.fill(tier);
      ctx.strokeStyle = emphasized ? sector.color : palette.line;
      ctx.lineWidth = emphasized ? 1.2 : .7;
      ctx.stroke(tier);
    }
    const span = (end - start - 1.4) / sector.blocks.length;
    for (const [index, block] of sector.blocks.entries()) {
      const focusedBlock = sector === active && activeBlock === block.first;
      ctx.globalAlpha = dimmed || (zoomed && sector === active && activeBlock && !focusedBlock) ? .28 : 1;
      const split = Math.ceil(block.rows.length / 2);
      for (const [r, [number, marks]] of block.rows.entries()) {
        const outside = r >= split;
        const [inner, outer] = tiers[Number(outside)];
        const rowCount = outside ? block.rows.length - split : split;
        const rowSpacing = (outer - inner) / rowCount;
        const depth = inner + rowSpacing * (r % split + .5);
        const focusedRow = focusedBlock && activeRow === number;
        if (focusedRow) {
          const edge = start + .7 + index * span;
          const halfWidth = Math.min(rowSpacing / 2, .014);
          ctx.fillStyle = palette.currentRow;
          ctx.fill(ring(edge, edge + span, depth - halfWidth, depth + halfWidth));
        }
        for (let i = 0; i < marks.length; i++) {
          const angle = start + .7 + index * span + .15 + (i + .5) * (span - .3) / marks.length;
          const [x, y] = pointAt(angle, depth);
          drawSeat(ctx, marks[i], x - .8, y - .75, 1.6, 1.5, focusedRow ? palette.currentRow : sector.color);
        }
      }
      ctx.globalAlpha = 1;
      if (focusedBlock) {
        ctx.strokeStyle = '#e6ffd5';
        ctx.lineWidth = 1.25;
        const edge = start + .7 + index * span;
        for (const [inner, outer] of tiers) ctx.stroke(ring(edge, edge + span, inner, outer));
      }
    }
    const [x, y] = pointAt((start + end) / 2, .495);
    ctx.fillStyle = dimmed ? palette.stand : sector.color;
    ctx.beginPath();
    ctx.roundRect(x - 15, y - 11, 30, 22, 5);
    ctx.fill();
    ctx.fillStyle = dimmed ? '#b6c4b8' : '#15211a';
    ctx.font = '800 14px system-ui';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(sector.name, x, y, 28);
  }

  function drawMap() {
    const ratio = Math.max(1, canvas.clientWidth / viewWidth) * (window.devicePixelRatio || 1);
    canvas.width = Math.round(viewWidth * ratio);
    canvas.height = Math.round(viewHeight * ratio);
    const scaleX = canvas.width / viewWidth, scaleY = canvas.height / viewHeight;
    ctx.setTransform(scaleX, 0, 0, scaleY, -viewX * scaleX, -viewY * scaleY);
    const palette = {
      stand: cssValue(canvas, '--map-stand'),
      standHover: cssValue(canvas, '--map-stand-hover'),
      line: cssValue(canvas, '--map-stand-line'),
      currentRow: cssValue(canvas, '--map-current-row'),
    };
    ctx.fillStyle = cssValue(canvas, '--map-bg');
    ctx.fillRect(viewX, viewY, viewWidth, viewHeight);
    ctx.fillStyle = cssValue(canvas, '--map-concourse');
    ctx.fill(concourse);
    drawPitch();
    stands.forEach(stand => drawStand(stand, palette));
  }

  function standAt(event) {
    const rect = canvas.getBoundingClientRect();
    const scale = Math.min(rect.width / viewWidth, rect.height / viewHeight);
    const x = (event.clientX - rect.x - (rect.width - viewWidth * scale) / 2) / scale + viewX;
    const y = (event.clientY - rect.y - (rect.height - viewHeight * scale) / 2) / scale + viewY;
    if (x < viewX || x > viewX + viewWidth || y < viewY || y > viewY + viewHeight) return null;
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
  redrawMap = drawMap;
  drawMap();
  for (const crest of crests) {
    if (!crest.src) continue;
    crest.image = new Image();
    crest.image.addEventListener('load', drawMap, {once: true});
    crest.image.src = crest.src;
  }
  window.addEventListener('resize', drawMap);
  onThemeChange(drawMap);
})();
