// Injected before any page script, so that listeners are seen as they are added.
(() => {
  if (window.__webslop) return;

  const PRESSES = ["click", "mousedown", "mouseup", "pointerdown", "pointerup", "touchstart", "touchend", "submit"];
  const isPage = (node) => [window, document, document.documentElement, document.body].includes(node);
  // On the page as a whole a release only ends a drag.
  const presses = (type, node) => PRESSES.includes(type) && !(isPage(node) && /up$|end$/.test(type));
  const PER_THOUSAND = 120;
  const listening = new WeakSet();
  const broken = new WeakSet();
  const add = EventTarget.prototype.addEventListener;
  EventTarget.prototype.addEventListener = function (type, handler, options) {
    if (handler && presses(type, this ?? window)) listening.add(this ?? window);
    return add.call(this, type, handler, options);
  };
  add.call(window, "error", (event) => event.target instanceof HTMLImageElement && broken.add(event.target), true);

  // ---- colours ----

  let paint;
  const colours = new Map();
  const rgba = (value) => {
    if (!colours.has(value)) {
      paint ??= Object.assign(document.createElement("canvas"), { width: 1, height: 1 }).getContext("2d", {
        willReadFrequently: true,
      });
      paint.clearRect(0, 0, 1, 1);
      paint.fillStyle = "rgba(0,0,0,0)";
      paint.fillStyle = value;
      paint.fillRect(0, 0, 1, 1);
      const [r, g, b, a] = paint.getImageData(0, 0, 1, 1).data;
      colours.set(value, [r, g, b, a / 255]);
    }
    return colours.get(value);
  };
  const hex = ([r, g, b]) => "#" + [r, g, b].map((v) => v.toString(16).padStart(2, "0")).join("");
  const colour = (c) => (c[3] >= 0.95 ? hex(c) : `rgba(${c[0]},${c[1]},${c[2]},${+c[3].toFixed(2)})`);
  const over = (top, under) => [0, 1, 2].map((i) => Math.round(top[i] * top[3] + under[i] * (1 - top[3]))).concat(1);
  const saturated = ([r, g, b, a]) => {
    const max = Math.max(r, g, b);
    return a > 0.2 && max > 80 && (max - Math.min(r, g, b)) / max > 0.35;
  };
  const luminance = (c) => {
    const [r, g, b] = c.slice(0, 3).map((v) => {
      const s = v / 255;
      return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const contrast = (a, b) => {
    const [x, y] = [luminance(a), luminance(b)].sort((m, n) => n - m);
    return (x + 0.05) / (y + 0.05);
  };
  const COLOUR = /(?:rgba?|hsla?|oklch|oklab|lab|lch|color)\((?:[^()]|\([^()]*\))*\)|#[0-9a-f]{3,8}\b/gi;
  const coloursIn = (value) => [...new Set((value.match(COLOUR) ?? []).map((c) => colour(rgba(c))))];

  // ---- tree ----

  const parentOf = (el) => el.parentElement ?? (el.getRootNode() instanceof ShadowRoot ? el.getRootNode().host : null);
  const childrenOf = (el) => [...(el.shadowRoot ?? el).children];
  const everything = (root = document.body, out = []) => {
    for (const el of childrenOf(root)) {
      out.push(el);
      if (el.localName !== "svg") everything(el, out);
    }
    return out;
  };
  const ownText = (el) =>
    [...(el.shadowRoot ?? el).childNodes]
      .filter((n) => n.nodeType === 3)
      .map((n) => n.textContent)
      .join(" ")
      .replace(/\s+/g, " ")
      .trim();
  const clean = (text) => (text ?? "").replace(/[\u0000-\u001f\u007f\u2028\u2029\s]+/g, " ").trim();
  const quote = (text, most = 60) => {
    const points = [...clean(text)];
    return points.length > most ? points.slice(0, most - 1).join("") + "…" : points.join("");
  };
  const pageBox = (el) => {
    const r = el.getBoundingClientRect();
    return { left: r.left + scrollX, top: r.top + scrollY, right: r.right + scrollX, bottom: r.bottom + scrollY };
  };
  const opacityOf = (el) => {
    let opacity = 1;
    for (let at = el; at; at = parentOf(at)) opacity *= +getComputedStyle(at).opacity;
    return opacity;
  };
  const shiftOf = (el) => {
    const parts = [];
    for (let at = el; at && at !== document.body; at = parentOf(at)) {
      const style = getComputedStyle(at);
      if (style.transform !== "none" || style.translate !== "none")
        parts.push(`${style.transform} ${style.translate}`);
    }
    return parts.join(";");
  };
  const unseen = (el) => getComputedStyle(el).visibility === "hidden" || opacityOf(el) < 0.05;

  // ---- animations and scrolling ----

  const endless = new Map();
  const settle = () => {
    for (const animation of document.getAnimations()) {
      const timing = animation.effect?.getComputedTiming();
      const target = animation.effect?.target;
      try {
        if (timing && !Number.isFinite(timing.endTime)) {
          if (target) endless.set(target, animation.animationName || animation.id || "script");
          animation.pause();
        } else {
          animation.finish();
        }
      } catch {
        // An animation with a zero playback rate cannot be finished.
      }
    }
  };

  const shell = () => {
    const root = document.scrollingElement ?? document.documentElement;
    if (root.scrollHeight > innerHeight + 50 && getComputedStyle(root).overflowY !== "hidden") return null;
    let best = null;
    for (const el of everything(document.documentElement)) {
      if (el.scrollHeight - el.clientHeight < 50) continue;
      if (el.clientWidth < innerWidth * 0.5 || el.clientHeight < innerHeight * 0.6) continue;
      if (!/auto|scroll/.test(getComputedStyle(el).overflowY)) continue;
      if (!best || el.clientWidth * el.clientHeight > best.clientWidth * best.clientHeight) best = el;
    }
    return best;
  };

  // ---- scroll reveals ----

  let watched = [];
  const watch = () => {
    watched = [];
    for (const el of everything()) {
      if (watched.length >= 1500) break;
      const style = getComputedStyle(el);
      const block = ownText(el) || style.boxShadow !== "none" || parseFloat(style.borderTopWidth) > 0;
      if (!block || el.getBoundingClientRect().top + scrollY <= innerHeight) continue;
      watched.push({ el, hidden: unseen(el), shift: shiftOf(el), seen: false, shifted: false });
    }
  };
  const sample = () => {
    for (const item of watched) {
      const r = item.el.getBoundingClientRect();
      if (!r.height || r.bottom < 0 || r.top > innerHeight || unseen(item.el)) continue;
      item.seen = true;
      if (item.shift && shiftOf(item.el) !== item.shift) item.shifted = true;
    }
  };
  const painted = (pause) =>
    new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(done, pause))));
  // A busy computer can pass a block before its reveal fires, so what is still hidden gets a second visit.
  const revisit = async () => {
    for (const item of watched.filter((i) => !i.seen && i.hidden && i.el.isConnected).slice(0, 60)) {
      if (item.seen || !item.el.getClientRects().length) continue;
      item.el.scrollIntoView({ block: "center", behavior: "instant" });
      await painted(60);
      settle();
      sample();
    }
  };
  // A reveal that hides again once it leaves the screen would leave holes in the pictures.
  const restore = () => {
    for (const el of everything()) {
      // Chrome skips such a block while it is off the screen, and innerText is empty there.
      const { contentVisibility, contain } = getComputedStyle(el);
      if (contentVisibility !== "auto") continue;
      el.style.setProperty("content-visibility", "visible", "important");
      // The block also held its content in place, which "visible" alone would undo.
      const size = contain === "strict" ? "size" : contain.match(/(inline-)?size/)?.[0] ?? "";
      el.style.setProperty("contain", `${size} layout style paint`, "important");
    }
    for (const item of watched) {
      if (!item.seen || !item.el.isConnected || !unseen(item.el)) continue;
      for (let at = item.el; at && at !== document.body; at = parentOf(at)) {
        const style = getComputedStyle(at);
        if (+style.opacity < 0.05) {
          at.style.setProperty("transition", "none", "important");
          at.style.setProperty("opacity", "1", "important");
          at.style.setProperty("transform", "none", "important");
        }
        if (style.visibility === "hidden") at.style.setProperty("visibility", "visible", "important");
      }
    }
  };

  // ---- selectors ----

  const count = (selector) => document.querySelectorAll(selector).length;
  const step = (el) => {
    const tag = CSS.escape(el.localName);
    const same = [...(el.parentNode?.children ?? [])].filter((c) => c.localName === el.localName);
    return same.length > 1 ? `${tag}:nth-of-type(${same.indexOf(el) + 1})` : tag;
  };
  const goodId = (el) => {
    const id = el.getAttribute("id");
    if (!id || id.length > 40 || /\d{3,}|[:«»]|^radix|[a-f0-9]{8}|[_-][A-Za-z0-9]*\d[A-Za-z]+\d/.test(id)) return "";
    const selector = "#" + CSS.escape(id);
    return count(selector) === 1 ? selector : "";
  };
  const selectorOf = (el) => {
    while (el.getRootNode() instanceof ShadowRoot) el = el.getRootNode().host;
    if (goodId(el)) return goodId(el);
    const tail = [];
    let anchor = "";
    for (let at = el; at; at = at.parentElement) {
      tail.unshift(step(at));
      const up = at.parentElement;
      if (!anchor && up) {
        const tag = up.localName;
        anchor = goodId(up) || (/^(main|header|footer|nav|aside)$/.test(tag) && count(tag) === 1 ? tag : "");
      }
      const path = tail.join(" > ");
      if (anchor && count(`${anchor} ${path}`) === 1) return `${anchor} ${path}`;
      if (count(path) === 1 && (tail.length > 1 || !path.includes(":"))) return path;
    }
    return tail.join(" > ");
  };

  // ---- looks ----

  const sides = ["Top", "Right", "Bottom", "Left"];
  const bordersOf = (style) =>
    sides
      .map((side) => ({
        side: side.toLowerCase(),
        width: parseFloat(style[`border${side}Width`]),
        style: style[`border${side}Style`],
        colour: rgba(style[`border${side}Color`]),
      }))
      .filter((b) => b.width > 0 && b.style !== "none" && b.colour[3] > 0.02);
  const borderText = (style) => {
    const borders = bordersOf(style);
    if (!borders.length) return "";
    const describe = (b) => `${+b.width.toFixed(1)}px ${colour(b.colour)}`;
    const kinds = new Set(borders.map(describe));
    if (borders.length === 4 && kinds.size === 1) return `border ${describe(borders[0])}`;
    return borders.map((b) => `border-${b.side} ${describe(b)}`).join(", ");
  };
  const shadowText = (value) => {
    if (value === "none") return "";
    const layers = value.split(/,(?![^()]*\))/).map((layer) => {
      const found = layer.match(COLOUR)?.[0];
      const lengths = layer.replace(COLOUR, "").match(/-?[\d.]+px/g)?.map(parseFloat) ?? [];
      return { c: found ? rgba(found) : [0, 0, 0, 0], lengths, inset: layer.includes("inset") };
    });
    const drawn = layers.filter((l) => l.c[3] > 0.01 && l.lengths.some((n) => n !== 0));
    if (!drawn.length) return "";
    const layer = drawn.find((l) => saturated(l.c)) ?? drawn[drawn.length - 1];
    const [x = 0, y = 0, blur = 0, spread = 0] = layer.lengths;
    if (!x && !y && !blur) return `ring ${spread}px ${colour(layer.c)}`;
    const kind = saturated(layer.c) ? "coloured shadow" : "shadow";
    return `${layer.inset ? "inset " : ""}${kind} ${x} ${y} ${blur} ${colour(layer.c)}`;
  };
  const gradientText = (style) => {
    const image = style.backgroundImage;
    if (!image.includes("gradient(")) return "";
    const list = coloursIn(image).slice(0, 4).join(" ");
    const size = parseFloat(style.backgroundSize);
    if (size > 2 && size <= 80) {
      const lines = (image.match(/linear-gradient/g) ?? []).length;
      const pattern = image.includes("radial-gradient") ? "dot" : lines > 1 ? "grid" : "striped";
      return `${pattern} background ${size}px ${list}`;
    }
    const kind = image.match(/(repeating-)?(linear|radial|conic)-gradient/)?.[2] ?? "";
    return `${kind} gradient ${list}`;
  };
  const radiusText = (style, box) => {
    const radius = style.borderTopLeftRadius;
    if (!parseFloat(radius)) return "";
    const short = Math.min(box.right - box.left, box.bottom - box.top);
    const full = radius.endsWith("%") ? parseFloat(radius) >= 50 : parseFloat(radius) >= short / 2 && short <= 80;
    return full ? "fully rounded" : `radius ${radius.replace("px", "")}`;
  };
  const tiltOf = (style) => {
    let angle = parseFloat(style.rotate) || 0;
    if (style.transform !== "none") {
      const m = new DOMMatrix(style.transform);
      angle += (Math.atan2(m.b, m.a) * 180) / Math.PI;
    }
    angle = Math.round(angle);
    return angle && Math.abs(angle) < 45 ? `tilted ${angle}deg` : "";
  };
  const pseudoText = (el) => {
    const notes = [];
    for (const which of ["::before", "::after"]) {
      const style = getComputedStyle(el, which);
      if (style.content === "none" || style.content === "normal" || style.display === "none") continue;
      if (+style.opacity < 0.05 || style.visibility === "hidden") continue;
      const glyph = clean(style.content.replace(/^"(.*)"$/s, "$1"));
      const bg = rgba(style.backgroundColor);
      const gradient = gradientText(style);
      const blur = style.filter.match(/blur\([^)]*\)/)?.[0];
      const parts = [
        bg[3] > 0.02 ? colour(bg) : "",
        gradient,
        borderText(style),
        shadowText(style.boxShadow),
        blur ?? "",
      ].filter(Boolean);
      const width = parseFloat(style.width);
      const height = parseFloat(style.height);
      const size = width >= 1 && height >= 1 ? `${Math.round(width)}x${Math.round(height)}` : "";
      if (parts.length && size) {
        const round = style.borderTopLeftRadius;
        const dot = width <= 16 && height <= 16 && parseFloat(round) > 0;
        const bar = Math.min(width, height) <= 6 && Math.max(width, height) >= 16;
        const name = blur || gradient.startsWith("radial") ? "glow" : dot ? "dot" : bar ? "bar" : "shape";
        notes.push(`${which} ${name} ${size} ${parts.join(", ")}`);
      } else if (glyph && !glyph.startsWith("url(") && /[^\p{L}\p{N}\s"'/|()[\]{}.,:;-]/u.test(glyph)) {
        notes.push(`${which} "${quote(glyph, 6)}" ${colour(rgba(style.color))}`);
      }
    }
    return notes.join(", ");
  };

  // ---- what the screen shows as text ----
  // The element lines go to the AI service, so text that the picture hides stays out of them.

  const SHOW_VALUE = new Set([
    "text", "search", "email", "url", "tel", "number", "date", "time", "datetime-local", "month", "week",
    "button", "submit", "reset", "textarea", "select-one", "select-multiple",
  ]);
  const shownValue = (el) => {
    if (!SHOW_VALUE.has(el.type) || getComputedStyle(el).webkitTextSecurity !== "none") return "";
    return el.localName === "select" ? [...el.selectedOptions].map((o) => o.label).join(" ") : el.value;
  };

  const blurred = (style) => parseFloat(style.filter.match(/blur\(([\d.]+)px/)?.[1] ?? 0) >= 2;
  const CASES = { uppercase: (text) => text.toUpperCase(), lowercase: (text) => text.toLowerCase() };
  // Languages capitalise differently, so the comparison leaves out accents as well as spaces and case.
  const bare = (text) => text.normalize("NFD").replace(/[\s\p{M}]+/gu, "").toUpperCase();
  let drawn = new WeakMap();
  // innerText is what the browser draws: dots for a masked key, nothing for a closed answer.
  const drawnText = (node, style) => {
    let at = node.parentElement;
    while (at && !(at instanceof HTMLElement)) at = at.parentElement;
    if (!at) return "";
    if (at.childNodes.length === 1 && at === node.parentElement) return at.innerText;
    if (!drawn.has(at)) drawn.set(at, bare(at.innerText));
    const own = CASES[style.textTransform]?.(node.data) ?? node.data;
    return drawn.get(at).includes(bare(own)) ? own : "";
  };
  const shownText = (el, above = 1) => {
    const style = getComputedStyle(el);
    const opacity = above * +style.opacity;
    if (style.display !== "contents" && !el.checkVisibility()) return "";
    if (opacity < 0.05 || blurred(style) || /^(img|canvas|video|audio|iframe|object|progress|meter|title|desc)$/.test(el.localName)) return "";
    if (el.matches("input, textarea, select")) return el.localName === "select" ? shownValue(el) : "";
    const inside = el.localName === "slot" && el.assignedNodes().length ? el.assignedNodes() : (el.shadowRoot ?? el).childNodes;
    const parts = [...inside].map((node) => {
      if (node.nodeType === 3) return drawnText(node, style);
      if (node.nodeType !== 1) return "";
      const inline = !/^(br|select)$/.test(node.localName) && /^(inline|contents)/.test(getComputedStyle(node).display);
      return inline ? shownText(node, opacity) : ` ${shownText(node, opacity)} `;
    });
    return parts.join("");
  };

  // ---- measure one view ----

  const HEADING = /^h[1-6]$/;
  const CONTROL =
    "a, button, input:not([type=hidden]), select, textarea, summary, " +
    "[role=button], [role=link], [role=tab], [role=checkbox], [role=switch], [role=menuitem]";
  const MEDIA = new Set(["img", "svg", "canvas", "video", "iframe"]);

  const reactListens = (node) => Object.keys(node).some((k) => k.startsWith("_reactListening"));
  const listens = (node) => listening.has(node) && !reactListens(node);
  const HANDLERS = PRESSES.map((type) => `on${type}`);
  const handled = (props) =>
    Object.keys(props ?? {}).some((k) => HANDLERS.includes(k.toLowerCase()) && typeof props[k] === "function");
  const VUE = new RegExp(PRESSES.join("|"), "i"); // also "onClickOnce"
  const WIRED = [
    "popovertarget", "commandfor", "command", "aria-controls", "aria-haspopup", "aria-expanded", "data-toggle",
    "data-bs-toggle", "data-dismiss", "data-bs-dismiss", "data-target", "data-bs-target", "data-action", "data-open",
    "data-close", "data-modal", "hx-get", "hx-post", "@click", "x-on:click", "ng-click",
  ];
  const wired = (el) => {
    if (el.closest("summary, label") || WIRED.some((a) => el.hasAttribute(a))) return true;
    for (let at = el; at && at !== document.body && at !== document.documentElement; at = parentOf(at)) {
      if (listens(at) || HANDLERS.some((h) => at.hasAttribute(h) || typeof at[h] === "function")) return true;
      for (const key of Object.keys(at)) {
        if (/^__react(Props|EventHandlers)\$/.test(key) && handled(at[key])) return true;
        if (key === "_vei" && Object.keys(at[key] ?? {}).some((k) => VUE.test(k))) return true;
        if (key.startsWith("__") && PRESSES.includes(key.replace(/^__(on)?/, ""))) return true;
      }
    }
    return false;
  };
  const delegated = () =>
    [window, document, document.documentElement, document.body].some(
      (node) => listens(node) || PRESSES.some((type) => presses(type, node) && typeof node[`on${type}`] === "function"),
    );

  const leadsNowhere = (el) => {
    if (el.localName !== "a") return el.matches("button, input[type=button]") && !el.form && !el.closest("form");
    // Without an address a link is a mark in the text or the current page, unless the pointer promises a press.
    if (!el.hasAttribute("href")) return getComputedStyle(el).cursor === "pointer";
    const href = el.getAttribute("href").trim();
    if (!href || href === "#" || /^javascript:\s*(void\s*\(?\s*0\s*\)?)?\s*;?$/i.test(href)) return true;
    if (!/^#(?![/!])./.test(href) || href === "#top") return false;
    let name = href.slice(1);
    try {
      name = decodeURIComponent(name);
    } catch {} // a stray percent sign is part of the name
    return !document.getElementById(name) && !document.getElementsByName(name).length;
  };
  const isDead = (el) =>
    !el.matches(":disabled, [aria-disabled=true], [aria-current]") && !el.closest("[inert]") && leadsNowhere(el) && !wired(el);

  const HIDDEN_BY_DESIGN =
    /menu|drop|tooltip|modal|dialog|popover|popup|carousel|slide|swiper|slick|accordion|collapse|drawer|off-?canvas|sr-?only|visually|tab|skip|hidden/i;
  const hiddenOnPurpose = (el) => {
    for (let at = el; at && at !== document.body; at = parentOf(at)) {
      if (at.matches("[hidden], [aria-hidden=true], [inert], details:not([open]), dialog, [popover]")) return true;
      if (/menu|dialog|tooltip|tabpanel|listbox|alert|status/.test(at.getAttribute("role") ?? "")) return true;
      if (HIDDEN_BY_DESIGN.test(`${at.getAttribute("class") ?? ""} ${at.id}`)) return true;
      if (/absolute|fixed/.test(getComputedStyle(at).position)) return true;
    }
    return false;
  };

  const isDrawn = (item) => Boolean(item.ground || item.borders || item.gradient || item.shadow);

  let hoverGroups = [];
  let lost = [];

  const measure = ({ start, limit, phone }) => {
    drawn = new WeakMap();
    scrollTo({ left: 0, top: 0, behavior: "instant" });
    const root = document.documentElement;
    const width = root.clientWidth;
    const full = Math.max(root.scrollHeight, document.body.scrollHeight, innerHeight);
    const height = Math.min(full, limit);

    const items = [];
    const byEl = new Map();
    const groundOf = (el) => {
      const layers = [];
      for (let at = el; at; at = parentOf(at)) {
        const style = getComputedStyle(at);
        if (style.backgroundImage !== "none") return null;
        const c = rgba(style.backgroundColor);
        if (c[3] > 0.02) layers.push(c);
        if (c[3] >= 0.98) break;
      }
      return layers.reduceRight((under, layer) => over(layer, under), [255, 255, 255, 1]);
    };
    const canvasGround = [document.body, root]
      .map((n) => rgba(getComputedStyle(n).backgroundColor))
      .find((c) => c[3] > 0.02) ?? [255, 255, 255, 1];

    // ---- collect ----

    const fontChars = new Map();
    const textColours = new Map();
    const grounds = new Map();
    const painted = [];
    const accents = new Map();
    const ways = new Set();
    const bump = (map, key, by) => map.set(key, (map.get(key) ?? 0) + by);

    const visit = (el, parent, flow, escaped) => {
      const style = getComputedStyle(el);
      if (style.display === "none" || (style.display !== "contents" && !el.checkVisibility())) return;
      const fixed = style.position === "fixed";
      const clip = fixed
        ? { left: 0, top: 0, right: width, bottom: height }
        : style.position === "absolute"
          ? escaped
          : flow;
      const r = pageBox(el);
      const box = {
        left: Math.max(r.left, clip.left),
        top: Math.max(r.top, clip.top),
        right: Math.min(r.right, clip.right),
        bottom: Math.min(r.bottom, clip.bottom),
      };
      const sized = r.right - r.left >= 2 && r.bottom - r.top >= 2;
      const inView = box.right - box.left >= 2 && box.bottom - box.top >= 2;
      const opacity = (parent?.opacity ?? 1) * +style.opacity;
      const visible = style.visibility === "visible" && opacity >= 0.05;
      const blur = Boolean(parent?.blur) || blurred(style);
      const tag = el.localName;
      const info = { el, style, opacity, tag, box, parent: parent?.item ?? null, fixed, blurred: blur };

      if (inView && tag !== "body" && style.display !== "contents") {
        const item = classify(info, visible);
        if (item) {
          items.push(item);
          byEl.set(el, item);
          info.item = item;
        }
      }
      if (tag === "svg") return;

      let next = clip;
      if (style.display !== "contents" && `${style.overflowX}${style.overflowY}` !== "visiblevisible" && el !== document.body) {
        next = {
          left: style.overflowX === "visible" ? clip.left : Math.max(clip.left, r.left),
          right: style.overflowX === "visible" ? clip.right : Math.min(clip.right, r.right),
          top: style.overflowY === "visible" ? clip.top : Math.max(clip.top, r.top),
          bottom: style.overflowY === "visible" ? clip.bottom : Math.min(clip.bottom, r.bottom),
        };
      }
      if (!sized && style.overflow === "hidden" && style.display !== "contents") return;
      const holds = style.position !== "static" || style.transform !== "none";
      const context = { opacity, blur, item: info.item ?? parent?.item ?? null };
      for (const child of childrenOf(el)) visit(child, context, next, holds ? next : escaped);
    };

    const classify = (info, visible) => {
      const { el, style, tag, box } = info;
      const w = box.right - box.left;
      const h = box.bottom - box.top;
      const text = ownText(el);

      if (!visible) {
        if (text.length < 2 || w < 8 || h < 8) return null;
        const way = hiddenBy(el);
        ways.add(way);
        if (hiddenOnPurpose(el)) return null;
        return { ...info, kinds: new Set(["text"]), text, invisible: true, way, looks: ["invisible"] };
      }

      const up = parentOf(el);
      const upStyle = up ? getComputedStyle(up) : style;
      const kinds = new Set();
      const inline = style.display === "inline";
      const bg = rgba(style.backgroundColor);
      const behind = (up && groundOf(up)) || canvasGround;
      const tinted = bg[3] > 0.02 && hex(over(bg, behind)) !== hex(behind);
      const clipText = (style.backgroundClip === "text" || style.webkitBackgroundClip === "text") &&
        style.backgroundImage !== "none";
      const gradient = clipText ? "" : gradientText(style);
      const borders = borderText(style);
      const shadow = shadowText(style.boxShadow);
      const blur = style.filter.match(/blur\([^)]*\)/)?.[0] ?? "";
      const glass = style.backdropFilter && style.backdropFilter !== "none" ? style.backdropFilter : "";
      const picture = !clipText && style.backgroundImage.includes("url(");
      const pseudo = pseudoText(el);
      const heading = HEADING.test(tag);
      const control = el.matches(CONTROL);
      const media = MEDIA.has(tag) || picture;

      // An inline piece that looks like the text around it is part of that text.
      let accent = false;
      const word = !inline && /^(span|em|strong|b|i)$/.test(tag) && el.closest("h1, h2, h3, h4, h5, h6");
      const phrase = /^(span|em|strong|b|i|u|s|mark|small|sup|sub|font|code|kbd|abbr|time)$/.test(tag);
      if ((inline || word) && !control && !media) {
        const differs =
          style.color !== upStyle.color ||
          style.fontStyle !== upStyle.fontStyle ||
          style.fontFamily !== upStyle.fontFamily ||
          clipText || tinted || Boolean(gradient) || Boolean(borders) || Boolean(pseudo) ||
          style.textDecorationLine !== upStyle.textDecorationLine;
        const title = el.closest("h1, h2, h3") || parseFloat(style.fontSize) >= 24;
        accent = phrase && Boolean(title) && differs && clean(el.textContent) !== "";
        if (!accent && !tinted && !gradient && !borders && !shadow && !pseudo) {
          const lone = up && !ownText(up) && !HEADING.test(up.localName);
          if (!lone || !text) return null;
        }
      }

      if (control) kinds.add("control");
      if (media) kinds.add("media");
      const plainBox = !/^(img|svg|canvas|video|iframe|html|tr|tbody|thead)$/.test(tag);
      const draws = /::(before|after) (glow|dot|bar|shape)/.test(pseudo);
      if (plainBox && w >= 4 && (tinted || borders || shadow || blur || glass || gradient || draws))
        kinds.add("surface");
      const inlineOnly =
        !text && el.children.length > 0 && el.children.length <= 40 && clean(el.textContent) !== "" &&
        [...el.children].every((c) => getComputedStyle(c).display.startsWith("inline") && !c.matches(CONTROL));
      if (heading ? clean(el.textContent) : text || inlineOnly || (accent && clean(el.textContent))) kinds.add("text");
      if (!kinds.size && !endless.has(el)) return { ...info, kinds, text: "", looks: [], idle: true };

      const whole = kinds.has("control") || kinds.has("text");
      const field = el.matches("input, textarea, select");
      const quoted = whole && (tag === "select" || !field) ? clean(shownText(el)) : "";
      const name = el.getAttribute("alt") || el.getAttribute("aria-label") || (field && shownValue(el)) || el.placeholder ||
        (tag === "svg" && el.querySelector(":scope > title")?.textContent);
      const item = {
        ...info,
        kinds,
        text: info.blurred ? "" : quoted || clean(name || ""),
        accent: accent && up.closest("h1, h2, h3, h4, h5, h6, p, div") ? up.closest("h1, h2, h3, h4, h5, h6")?.localName ?? "text" : "",
        heading,
        looks: [],
        textLooks: [],
        ground: tinted ? colour(bg) : "",
        borders, shadow, radius: radiusText(style, box), gradient, pseudo,
      };

      if (kinds.has("text") || (kinds.has("control") && item.text)) textLook(item, clipText);
      if (tinted) item.looks.push(`bg ${item.ground}`);
      if (gradient) item.looks.push(gradient);
      if (picture) item.looks.push("background picture");
      if (borders) item.looks.push(borders);
      if (item.radius && (tinted || borders || shadow || gradient || media)) item.looks.push(item.radius);
      if (shadow) item.looks.push(shadow);
      if (glass) item.looks.push(`backdrop ${glass}`);
      if (blur) item.looks.push(blur);
      if (tiltOf(style)) item.looks.push(tiltOf(style));
      if (pseudo) item.looks.push(pseudo);
      if (endless.has(el)) item.looks.push(`endless animation ${endless.get(el)}`);
      if (/sticky|fixed/.test(style.position)) item.looks.push(style.position);

      const area = w * h;
      if (tinted && saturated(bg)) bump(accents, hex(bg), area);
      if (tinted && bg[3] > 0.5 && area > 4000) painted.push({ box, area, ground: hex(over(bg, behind)) });
      for (const b of bordersOf(style)) if (saturated(b.colour)) bump(accents, hex(b.colour), (w + h) * b.width);
      return item;
    };

    const mainFont = (() => {
      const chars = new Map();
      for (const el of everything().slice(0, 4000)) {
        const text = ownText(el);
        if (text) bump(chars, familyOf(getComputedStyle(el)), text.length);
      }
      return [...chars].sort((a, b) => b[1] - a[1])[0]?.[0] ?? "";
    })();

    function textLook(item, clipText) {
      const { el, style } = item;
      const out = item.textLooks;
      const family = familyOf(style);
      const size = +parseFloat(style.fontSize).toFixed(1);
      out.push(`${size}px/${style.fontWeight}${family === mainFont ? "" : " " + family}`);
      const fg = rgba(style.webkitTextFillColor || style.color);
      if (clipText) out.push(`text gradient ${coloursIn(style.backgroundImage).slice(0, 4).join(" ")}`);
      else out.push(colour(fg));
      if (style.textTransform === "uppercase") out.push("uppercase");
      const spacing = parseFloat(style.letterSpacing);
      if (Math.abs(spacing) >= 0.3) out.push(`spacing ${+spacing.toFixed(1)}px`);
      if (style.fontStyle === "italic") out.push("italic");
      if (style.textDecorationLine !== "none" && el.localName !== "a") out.push(style.textDecorationLine);
      if (style.textAlign === "center" && (item.heading || item.text.length > 60)) out.push("centred");
      const chars = item.text.length;
      bump(fontChars, `${family}\u0000${item.heading || el.closest("h1, h2, h3") ? 1 : 0}`, chars);
      if (!clipText) bump(textColours, colour(fg), chars);
      if (!clipText && saturated(fg)) bump(accents, hex(fg), chars * size * size * 0.5);
      const ground = clipText ? null : groundOf(el);
      if (ground && fg[3] > 0.02) item.contrast = { ratio: contrast(over(fg, ground), ground) };
    }

    const everywhere = { left: 0, top: 0, right: width, bottom: height };
    visit(document.body, null, everywhere, everywhere);

    painted.sort((a, b) => a.area - b.area);
    for (let y = 25; y < height; y += 50)
      for (let x = width / 48; x < width; x += width / 24) {
        const on = painted.find((p) => x >= p.box.left && x < p.box.right && y >= p.box.top && y < p.box.bottom);
        bump(grounds, on?.ground ?? hex(canvasGround), 1);
      }

    // ---- sections ----

    const big = (el) =>
      childrenOf(el).filter((c) => {
        const r = c.getBoundingClientRect();
        const s = getComputedStyle(c);
        return r.width >= width * 0.6 && r.height >= 40 && s.position !== "fixed" && s.visibility !== "hidden" &&
          r.top + scrollY < height;
      });
    const stacked = (kids) =>
      kids.length >= 2 &&
      kids.every((k, i) => !i || k.getBoundingClientRect().top >= kids[i - 1].getBoundingClientRect().bottom - 40);
    const sections = [];
    const split = (el, depth) => {
      const kids = big(el);
      const tall = el.getBoundingClientRect().height;
      const main = kids.find((k) => k.getBoundingClientRect().height >= tall * 0.7);
      if (depth < 12 && main && big(main).length) return kids.forEach((k) => (k === main ? split(k, depth + 1) : sections.push(k)));
      if (depth < 12 && kids.length === 1) return split(kids[0], depth + 1);
      // The rows of a long list are not the big parts of a page.
      const alike = new Set(kids.map((k) => `${k.localName} ${k.getAttribute("class")}`)).size === 1;
      if (kids.length >= 8 && alike && kids.every((k) => k.getBoundingClientRect().height < 300)) return sections.push(el);
      for (const kid of kids) {
        const h = kid.getBoundingClientRect().height;
        if (depth < 12 && (h > 1400 || kid.localName === "main") && stacked(big(kid))) split(kid, depth + 1);
        else if (h >= 40) sections.push(kid);
      }
    };
    split(document.body, 0);
    for (const el of sections) {
      const item = byEl.get(el);
      if (item && !item.invisible) {
        item.kinds.add("section");
        item.idle = false;
      }
    }

    // ---- groups ----

    const median = (values) => [...values].sort((a, b) => a - b)[Math.floor(values.length / 2)];
    const near = (value, mid, share) => Math.abs(value - mid) <= Math.max(mid * share, 4);
    for (const holder of [{ el: document.body }, ...items]) {
      const tags = new Map();
      for (const child of childrenOf(holder.el)) {
        const item = byEl.get(child);
        if (!item || item.invisible || /^(p|br|h[1-6]|option)$/.test(item.tag)) continue;
        if (item.box.right - item.box.left < 16 || item.box.bottom - item.box.top < 12) continue;
        if (!tags.has(item.tag)) tags.set(item.tag, []);
        tags.get(item.tag).push(item);
      }
      for (const same of tags.values()) {
        if (same.length < 3) continue;
        const ws = same.map((i) => i.box.right - i.box.left);
        const hs = same.map((i) => i.box.bottom - i.box.top);
        const [mw, mh] = [median(ws), median(hs)];
        const rows = new Set(same.map((i) => Math.round(i.box.top / 12)));
        const column = same.every((i) => Math.abs(i.box.left - same[0].box.left) < 12);
        const row = same.every((i) => Math.abs(i.box.top - same[0].box.top) < 12);
        const alike = same.filter((i, n) =>
          column ? near(ws[n], mw, 0.15) && near(hs[n], mh, 0.8)
            : row ? near(hs[n], mh, 0.3) && near(ws[n], mw, 0.6)
              : near(ws[n], mw, 0.25) && near(hs[n], mh, 0.4));
        if (alike.length < 3 || alike.length < same.length * 0.7) continue;
        if (column && mh > 700) continue;
        const columns = new Set(alike.map((i) => Math.round(i.box.left / 12))).size;
        const shape = row ? "in a row" : column ? "in a column" : columns > 1 && rows.size > 1 ? `in a grid of ${columns} columns` : "";
        if (!shape) continue;
        let group = byEl.get(holder.el);
        if (!group) break;
        group.kinds.add("group");
        group.idle = false;
        group.shape = `${alike.length} ${isDrawn(alike[0]) ? "cards" : alike[0].tag} ${shape}`;
        group.members = alike;
        alike.forEach((member, n) => {
          member.group = group;
          member.idle = false;
          member.late = n >= 2;
          if (!member.kinds.size) member.kinds.add("item");
        });
        // Rows that alternate, such as a title row and a detail row, are still the same list.
        same.filter((i) => !alike.includes(i)).forEach((other, n) => (other.late = n >= 2));
        break;
      }
    }

    // ---- faults ----

    const faulty = { "dead-control": [], "missing-content": [], "phone-overflow": [] };
    const blame = (rule, item) => {
      item.pinned = true;
      item.idle = false;
      faulty[rule].push(item);
    };
    if (!delegated()) {
      for (const item of items) {
        if (item.invisible || !item.kinds.has("control") || !isDead(item.el)) continue;
        item.looks.push("leads nowhere");
        blame("dead-control", item);
      }
    }

    const shown = new Set(items.filter((i) => !i.invisible && i.text).map((i) => bare(i.text)));
    const seenOnScroll = new Set(watched.filter((w) => w.seen).map((w) => w.el));
    for (const item of items) {
      if (item.invisible) {
        if (shown.has(bare(item.text)) || seenOnScroll.has(item.el)) continue;
        const b = item.box;
        const covered = items.some(
          (o) => !o.invisible && (o.kinds.has("text") || o.kinds.has("media")) && !item.el.contains(o.el) &&
            !o.el.contains(item.el) && o.box.left < b.right - 4 && o.box.right > b.left + 4 &&
            o.box.top < b.bottom - 4 && o.box.bottom > b.top + 4);
        if (!covered) blame("missing-content", item);
      } else if (item.tag === "img" && item.el.getAttribute("src")) {
        const svg = /\.svg(\?|$)|^data:image\/svg/.test(item.el.currentSrc);
        if (item.el.complete && !item.el.naturalWidth && (broken.has(item.el) || !svg)) {
          item.looks.push("picture failed to load");
          blame("missing-content", item);
        }
      }
    }
    for (const item of items) if (item.invisible) item.text = "";

    if (phone) {
      const sideways =
        Math.max(root.scrollWidth, document.body.scrollWidth) > width + 1 &&
        ![root, document.body].some((n) => /hidden|clip/.test(getComputedStyle(n).overflowX));
      const find = (el) => {
        for (const child of childrenOf(el)) {
          const s = getComputedStyle(child);
          if (s.display === "none" || s.position === "fixed") continue;
          const r = pageBox(child);
          const past = r.right - width;
          const drawn = s.visibility === "visible" && +s.opacity >= 0.05 && r.right - r.left >= 2 && r.bottom - r.top >= 2;
          if (past > 4 && drawn && r.top < height && s.display !== "contents") {
            let item = byEl.get(child);
            if (!item) {
              const left = Math.max(0, Math.min(r.left, width - 2));
              item = {
                el: child, tag: child.localName, kinds: new Set(), looks: [], text: "",
                box: { left, top: Math.max(0, r.top), right: width, bottom: Math.min(height, r.bottom) },
              };
              items.push(item);
              byEl.set(child, item);
            }
            blame("phone-overflow", item);
          } else if (s.overflowX === "visible" && child.localName !== "svg") {
            find(child);
          }
        }
      };
      if (sideways) find(document.body);
    }

    // ---- merge wrappers, cap, number ----

    const rank = (item) => ["section", "group", "control", "media", "surface", "text", "item"].findIndex((k) => item.kinds.has(k));
    const alias = new Map();
    const resolve = (item) => (alias.has(item) ? resolve(alias.get(item)) : item);
    const sameBox = (a, b) => ["left", "top", "right", "bottom"].every((k) => Math.abs(a[k] - b[k]) <= 2);
    for (const item of items) {
      let up = item.parent && resolve(item.parent);
      if (!up || up === item || !sameBox(up.box, item.box)) continue;
      const only = childrenOf(up.el).filter((c) => getComputedStyle(c).display !== "none").length === 1;
      if (!only || ownText(up.el)) continue;
      const [keep, drop] = rank(item) >= 0 && (rank(up) < 0 || rank(item) <= rank(up)) ? [item, up] : [up, item];
      if (drop.kinds.has("media") && !MEDIA.has(keep.tag)) drop.looks.push(`filled by ${drop.tag}`);
      for (const kind of drop.kinds) keep.kinds.add(kind);
      keep.looks = [...new Set([...keep.looks, ...drop.looks])];
      for (const key of ["pinned", "shape", "members", "group", "late", "accent", "heading"]) keep[key] ||= drop[key];
      keep.idle = keep.idle && drop.idle;
      for (const key of ["ground", "borders", "shadow", "radius", "gradient"]) keep[key] ||= drop[key];
      if (!keep.textLooks?.length) keep.textLooks = drop.textLooks;
      keep.text ||= drop.text;
      alias.set(drop, keep);
    }
    let kept = items.filter((i) => !alias.has(i) && !i.idle && (i.kinds.size || i.pinned));

    const order = (item) => {
      if (item.pinned || item.kinds.has("section")) return 0;
      for (let at = item.parent; at; at = at.parent) if (at.late) return 7;
      if (item.kinds.has("group")) return 1;
      if (item.kinds.has("surface") || item.accent) return 2;
      if (item.late) return 7;
      if (item.kinds.has("control")) return 3;
      if (item.heading) return 4;
      if (item.kinds.has("media")) return 5;
      return 6;
    };
    const buckets = new Map();
    for (const item of [...kept].sort((a, b) => order(a) - order(b))) {
      const band = Math.floor(item.box.top / 1000);
      if (!buckets.has(band)) buckets.set(band, []);
      if (buckets.get(band).length < PER_THOUSAND) buckets.get(band).push(item);
    }
    const chosen = new Set([...buckets.values()].flat());
    kept = kept.filter((i) => chosen.has(i));
    kept.forEach((item, n) => (item.id = start + n));

    const nameOf = (item) => {
      const { tag, box, el } = item;
      const w = box.right - box.left;
      const h = box.bottom - box.top;
      if (item.accent) return `accent span in ${item.accent}`;
      if (item.kinds.has("section")) return /^(header|footer|nav|aside)$/.test(tag) ? `${tag} section` : "section";
      if (item.kinds.has("group")) return `group of ${item.shape}`;
      if (item.heading) return tag;
      if (tag === "a") return item.ground || item.borders || item.gradient ? "button link" : "link";
      if (item.kinds.has("control")) {
        if (tag === "input") return `${el.type} input`;
        return el.getAttribute("role") || tag;
      }
      if (tag === "svg") return w <= 64 ? "svg icon" : "svg";
      if (MEDIA.has(tag)) return w <= 64 && h <= 64 ? `${tag} icon` : tag;
      if (item.kinds.has("surface")) {
        const drawn = isDrawn(item);
        if (drawn && w <= 96 && h <= 96 && w >= 20 && Math.abs(w - h) <= 6)
          return el.querySelector("svg, img") || [...item.text].length <= 2 ? "icon tile" : "tile";
        if (drawn && h <= 40 && item.radius === "fully rounded" && item.text) return "pill";
        if (h <= 6) return "line";
        if (w >= 120 && h >= 80) return item.group ? "card" : "box";
        if (drawn || !item.kinds.has("text")) return "box";
      }
      if (item.kinds.has("media")) return "picture box";
      return tag === "p" || tag === "li" ? tag : item.kinds.has("text") ? "text" : "item";
    };

    const lineOf = (item) => {
      const { box } = item;
      const group = item.group && resolve(item.group);
      const name = nameOf(item) + (group?.id ? ` in group ${group.id}` : "");
      const where = `${Math.round(box.left)},${Math.round(box.top)} ${Math.round(box.right - box.left)}x${Math.round(box.bottom - box.top)}`;
      const looks = [...(item.textLooks ?? [])];
      const ratio = item.contrast?.ratio;
      const overlaid = ratio < 4.5 && items.some(
        (o) => o.kinds.has("media") && !o.el.contains(item.el) && o.box.left < box.right && o.box.right > box.left &&
          o.box.top < box.bottom && o.box.bottom > box.top);
      if (ratio >= 1.15 && ratio < 4.5 && !overlaid) looks.push(`contrast ${(Math.floor(ratio * 10) / 10).toFixed(1)}`);
      looks.push(...item.looks);
      const container = (item.kinds.has("section") || item.kinds.has("group")) && item.el.childElementCount > 0;
      const text = item.text && !container ? ` | "${quote(item.text)}"` : "";
      const head = `#${item.id} ${name} | ${where}`;
      const room = 220 - head.length - text.length - 3;
      let look = looks.join(", ");
      if (look.length > room) look = look.slice(0, Math.max(0, room - 1)) + "…";
      return head + (look ? ` | ${look}` : "") + text;
    };

    const clampBox = (b) => {
      const left = Math.max(0, Math.min(Math.floor(b.left), width - 1));
      const top = Math.max(0, Math.min(Math.floor(b.top), height - 1));
      return {
        left, top,
        right: Math.max(left + 1, Math.min(Math.ceil(b.right), width)),
        bottom: Math.max(top + 1, Math.min(Math.ceil(b.bottom), height)),
      };
    };

    const sameOf = (el, selector) =>
      [selector, el.localName, clean(el.textContent) || el.getAttribute("src") || el.getAttribute("class")].join(" ");
    const elements = kept.map((item) => {
      const selector = selectorOf(item.el);
      return { id: item.id, box: clampBox(item.box), selector, line: lineOf(item), same: sameOf(item.el, selector) };
    });
    const idsOf = (found) => [...new Set(found.map((i) => resolve(i).id).filter(Boolean))];
    const faults = Object.fromEntries(Object.entries(faulty).map(([rule, found]) => [rule, idsOf(found)]));
    const waiting = Map.groupBy(faulty["missing-content"].filter((i) => i.invisible), (i) => i.way);
    const hidden = Object.fromEntries([...ways].map((way) => [way, idsOf(waiting.get(way) ?? [])]));
    // The first row of a list can be its title row, so the last one gets a try too.
    lost = [...waiting].slice(0, 20).flatMap(([way, alike]) =>
      [...new Set([alike[0], alike.at(-1)])].map((i) => ({ el: i.el, way })));

    // ---- facts ----

    const top = (map, most) => {
      const total = [...map.values()].reduce((a, b) => a + b, 0) || 1;
      return [...map].sort((a, b) => b[1] - a[1]).slice(0, most).map(([key, n]) => [key, Math.round((n / total) * 100) / 100]);
    };
    const fonts = new Map();
    for (const [key, chars] of fontChars) {
      const [family, inHeading] = key.split("\u0000");
      const font = fonts.get(family) ?? { family, chars: 0, headings: false };
      font.chars += chars;
      font.headings ||= inHeading === "1";
      fonts.set(family, font);
    }
    const allChars = [...fonts.values()].reduce((a, f) => a + f.chars, 0) || 1;
    const surfaces = kept.filter((i) => i.kinds.has("surface") && isDrawn(i));
    const tally = (values, most = 4) => {
      const map = new Map();
      for (const value of values) if (value) bump(map, value, 1);
      return Object.fromEntries([...map].sort((a, b) => b[1] - a[1]).slice(0, most));
    };

    const holds = (section) => {
      const inside = kept.filter((i) => i !== section && section.el.contains(i.el));
      const parts = [];
      const heading = inside.find((i) => i.heading);
      for (const item of inside) {
        if (parts.length >= 6) break;
        let ancestor = item.parent;
        while (ancestor && ancestor !== section && !resolve(ancestor).kinds.has("group")) ancestor = ancestor.parent;
        if (ancestor && ancestor !== section) continue;
        let part = "";
        if (item.kinds.has("group")) part = `group of ${item.members.length}`;
        else if (item.heading) part = "heading";
        else if (item.kinds.has("control")) part = item.ground || item.borders || item.gradient ? "button" : "";
        else if (item.kinds.has("media")) part = item.box.right - item.box.left > 64 ? "picture" : "";
        else if (item.kinds.has("text")) {
          const label = heading && item.box.bottom <= heading.box.top + 2 && item.text.length <= 40;
          part = label ? "label" : "text";
        }
        if (part && parts[parts.length - 1] !== part) parts.push(part);
      }
      return { heading: heading ? quote(heading.text, 50) : "", holds: parts.join(", ") };
    };

    hoverGroups = kept.filter((i) => i.members && !i.members[0].fixed).slice(0, 6);
    const hiddenBefore = watched.filter((w) => w.seen && (w.hidden || w.shifted)).length;
    const facts = {
      fonts: [...fonts.values()]
        .sort((a, b) => b.chars - a.chars)
        .slice(0, 4)
        .map((f) => ({ family: f.family, share: Math.round((f.chars / allChars) * 100) / 100, headings: f.headings })),
      colours: { grounds: top(grounds, 4), text: top(textColours, 5), accents: top(accents, 5) },
      surfaces: {
        total: surfaces.length,
        radius: tally(surfaces.map((i) => i.radius)),
        border: tally(surfaces.map((i) => i.borders)),
        shadow: tally(surfaces.map((i) => i.shadow)),
      },
      sections: kept
        .filter((i) => i.kinds.has("section"))
        .map((s) => ({ id: s.id, top: Math.round(s.box.top), height: Math.round(s.box.bottom - s.box.top), ...holds(s) })),
      motion: {
        hidden_before_scroll: `${hiddenBefore} of ${watched.length}`,
        endless: kept.filter((i) => endless.has(i.el)).slice(0, 6).map((i) => ({ id: i.id, name: quote(endless.get(i.el), 30) })),
      },
    };

    const tall = (b) => b.bottom - b.top >= 1300;
    return {
      width, height, left_out: Math.max(0, Math.round(full - height)), elements, faults, hidden, facts,
      solid: items.filter((i) => !i.idle && !tall(i.box)).map((i) => [i.box.top, i.box.bottom]),
      edges: kept.filter((i) => i.kinds.has("section")).flatMap((i) => [i.box.top, i.box.bottom]),
    };
  };

  function familyOf(style) {
    const name = style.fontFamily.split(",")[0].replace(/["']/g, "").trim();
    // Build tools rename web fonts, such as "__Inter_a1b2c3".
    return name.replace(/^__|_Fallback(?=_|$)|_[0-9a-f]{5,}$/g, "").replace(/_/g, " ").trim();
  }

  // ---- hover ----

  const look = (el) =>
    [el, ...[...el.querySelectorAll("*")].slice(0, 20)].map((node) => {
      const style = getComputedStyle(node);
      return [style.transform, style.translate, style.scale, style.boxShadow, node.offsetWidth, node.offsetHeight];
    });
  let before;
  const aim = (n) => {
    const member = hoverGroups[n]?.members[0].el;
    if (!member) return null;
    member.scrollIntoView({ block: "center", behavior: "instant" });
    settle();
    const r = member.getBoundingClientRect();
    before = look(member);
    return { id: hoverGroups[n].id, x: r.left + r.width / 2, y: r.top + r.height / 2 };
  };
  const hovered = (n) => {
    settle();
    const after = look(hoverGroups[n].members[0].el);
    const changed = (from, to) => after.some((now, i) => before[i] && from.some((k) => now[k] !== before[i][k] && to(now[k])));
    const found = [];
    if (changed([0, 1], () => true)) found.push("moves");
    if (changed([2, 4, 5], () => true)) found.push("grows");
    if (changed([3], (v) => v !== "none")) found.push("gains a shadow");
    return found.join(", ");
  };

  // ---- text that waits for the mouse ----

  // Rows of a list hide their text in the same way, and a phone hides it in the same way as a computer.
  const hiddenBy = (el) => {
    let veil = el;
    for (let at = el; at; at = parentOf(at)) {
      const style = getComputedStyle(at);
      if (+style.opacity < 0.05 || style.visibility === "hidden") veil = at;
    }
    return [veil, parentOf(veil)].map((at) => `${at?.localName}.${at?.getAttribute("class")}`).join(" in ");
  };
  const reach = (n) => {
    const el = lost[n]?.el;
    if (!el) return null;
    el.scrollIntoView({ block: "center", behavior: "instant" });
    const r = el.getBoundingClientRect();
    return { way: lost[n].way, x: r.left + r.width / 2, y: r.top + r.height / 2 };
  };
  const reached = async (n) => {
    for (const end = performance.now() + 400; performance.now() < end; ) {
      await painted(40);
      settle();
      if (!unseen(lost[n].el)) return true;
    }
    return false;
  };

  const cut = (height) => {
    document.documentElement.style.setProperty("overflow", "hidden", "important");
    const limits = { height: `${height}px`, "max-height": `${height}px`, "min-height": "0", overflow: "clip" };
    for (const [name, value] of Object.entries(limits)) document.body.style.setProperty(name, value, "important");
  };

  Object.defineProperty(window, "__webslop", {
    value: { settle, shell, watch, sample, painted, revisit, restore, measure, cut, aim, hovered, reach, reached },
  });
})();
