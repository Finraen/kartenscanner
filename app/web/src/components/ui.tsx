import { useEffect, useRef, useState, type ReactNode } from "react";
import { animate, AnimatePresence, motion, useMotionValue, useTransform } from "motion/react";
import { colorLabel, eur, imgUrl, MULTI, pixelPaint, type Card, type Game } from "../api";
import { t } from "../i18n";

export const EASE = [.22, 1, .36, 1] as const;

const PATHS: Record<string, string> = {
  copy: "M8 8h12v12H8zM16 8V4H4v12h4", plus: "M12 5v14M5 12h14", x: "M6 6l12 12M18 6L6 18", back: "M15 5l-7 7 7 7",
  search: "M11 4.5a6.5 6.5 0 1 1 0 13 6.5 6.5 0 0 1 0-13zM16 16l4 4", trash: "M5 7h14M10 7V5h4v2M7 7l1 13h8l1-13",
  check: "M5 12.5l4.5 4.5L19 7.5", scan: "M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M9 8h6v8H9z",
  edit: "M5 19l1-4L16 5l3 3L9 18zM14 7l3 3", image: "M4 5h16v14H4zM4 16l5-5 4 4 2-2 5 5M15 9h.01", down: "M12 4v11M7 11l5 5 5-5M5 20h14", up: "M12 16V5M7 9l5-5 5 5M5 20h14",
  redo: "M19 12a7 7 0 1 1-2-5M19 4v4h-4", warn: "M12 4l9 16H3zM12 10v4M12 17h.01", filter: "M4 5h16l-6 8v6l-4-2v-4z", heart: "M12 20s-8-5-8-11a4.5 4.5 0 0 1 8-2.8A4.5 4.5 0 0 1 20 9c0 6-8 11-8 11z",
  swap: "M7 7h11l-3-3M17 17H6l3 3", settings: "M4 7h9M17 7h3M15 5v4M4 17h3M11 17h9M9 15v4", more: "M6 12h.01M12 12h.01M18 12h.01",
};
export const Icon = ({ name }: { name: string }) => (
  <svg viewBox="0 0 24 24" aria-hidden="true"><path d={PATHS[name]} strokeWidth={name === "more" ? 3 : undefined} /></svg>
);

/** Zahl, die beim Erscheinen und bei Änderungen hochzählt – wie ein Punktezähler. */
export function CountUp({ value }: { value: number }) {
  const mv = useMotionValue(0);
  const text = useTransform(mv, v => Math.round(v).toString());
  useEffect(() => { const a = animate(mv, value, { duration: .9, ease: EASE, delay: .15 }); return () => a.stop(); }, [value, mv]);
  return <motion.span className="num">{text}</motion.span>;
}

/** Fenstertitel zur Ansicht; ging der Fokus beim Wechsel verloren, bekommt ihn die neue Überschrift. */
let started = false;
export function useTitle(title: string) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    document.title = `${title} – Kartenscanner`;
    if (started && document.activeElement === document.body) ref.current?.focus({ preventScroll: true });
    started = true;
  }, [title]);
  return ref;
}

/** paint: feste Farbe statt der Kartenfarbe, z. B. für Karten, die beim Umbau bleiben */
type Cell = { colors: string[]; on: boolean; title?: string; key?: string; paint?: string };
const MAX_PIXELS = 400;
/** LCD-Pixelkarte: jede Karte ein Pixel in ihrer Kartenfarbe, besessene leuchten.
 *  fit: Pixelgröße so wählen, dass die Karte eine Fläche von fit.w × fit.h füllt (Deck-Kacheln). */
export function PixelMap({ cells: all, cols, fit, hot, pop }: { cells: Cell[]; cols?: number; fit?: { w: number; h: number }; hot?: string | null; pop?: number | null }) {
  // Riesige Decks: gleichmäßig ausgedünnt, sonst zeichnet der Browser Tausende Pixel
  const step = Math.ceil(all.length / MAX_PIXELS), cells = step > 1 ? all.filter((_, i) => i % step === 0) : all;
  let c = cols ?? (cells.length > 75 ? 20 : 15), style: React.CSSProperties = {};
  if (fit && cells.length) {
    c = Math.max(1, Math.min(cells.length, Math.ceil(Math.sqrt(cells.length * fit.w / fit.h))));
    const rows = Math.ceil(cells.length / c), size = Math.min((fit.w - (c - 1) * 3) / c, (fit.h - (rows - 1) * 3) / rows, 34);
    style = { width: c * size + (c - 1) * 3 };
  }
  return (
    <div className="map" role="img" aria-label={`${all.filter(x => x.on).length} ${t("von", "of")} ${all.length} ${t("vorhanden", "owned")}`}
      style={{ ...style, gridTemplateColumns: `repeat(${c}, minmax(0, 1fr))` }}>
      {cells.map((cell, i) => {
        const p = cell.paint ? { bg: cell.paint, glow: "transparent" } : pixelPaint(cell.colors), row = Math.floor(i / c), col = i % c;
        return <i key={i} title={cell.title} className={`px${cell.on ? " on" : ""}${hot && cell.key === hot ? " hot" : ""}${step <= 1 && pop === i ? " pop" : ""}`}
          style={{ "--pc": p.bg, "--pc-glow": p.glow, "--d": `${Math.min(row, 12) * 70 + col * 8}ms` } as React.CSSProperties} />;
      })}
    </div>
  );
}

export function Legend({ cards, game }: { cards: { colors: string[] }[]; game: Game }) {
  const seen = new Map<string, string[]>();
  for (const c of cards) { const l = colorLabel(c.colors, game); if (!seen.has(l)) seen.set(l, c.colors); }
  return (
    <div className="legend">
      {[...seen].slice(0, 7).map(([label, colors]) => (
        <span key={label}><i style={{ "--pc": pixelPaint(label === MULTI ? ["W", "U", "B"] : colors).bg } as React.CSSProperties} />{label}</span>
      ))}
    </div>
  );
}

/** Häufigste Kartenfarbe eines Decks – färbt die Kopfzeile des Automaten. */
export function deckTint(cards: { colors: string[]; need?: number }[]): string {
  const n = new Map<string, number>();
  for (const c of cards) for (const col of c.colors) n.set(col, (n.get(col) ?? 0) + (c.need ?? 1));
  const top = [...n].sort((a, b) => b[1] - a[1])[0]?.[0];
  return top ? pixelPaint([top]).glow : "var(--yel)";
}

/** Automaten-Gehäuse: leuchtende Kopfzeile, eingerahmter Bildschirm, Bedienleiste. */
export function Cabinet({ title: heading, sub, tint, head, actions, screen, notice, body, controls, label }: {
  title: string; sub?: ReactNode; tint?: string; head?: ReactNode; actions?: ReactNode; screen: ReactNode; notice?: string | null; body?: ReactNode; controls?: ReactNode; label: string;
}) {
  const h1 = useTitle(heading);
  return (
    <section className="cab" aria-label={label} style={{ "--deck": tint } as React.CSSProperties}>
      <div className="marquee">
        <Bulbs />
        {head}
        <div className="grow"><h1 ref={h1} tabIndex={-1}>{heading}</h1>{sub && <div className="sub">{sub}</div>}</div>
        {actions}
      </div>
      <div className="bezel">
        <div className="screen">
          {screen}
          <AnimatePresence>
            {notice && (
              <motion.div className="notice" role="status" initial={{ opacity: 0 }} animate={{ opacity: [0, 1, .4, 1] }} exit={{ opacity: 0 }} transition={{ duration: .5 }}>
                {notice}
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
      {body && <div className="cab-body">{body}</div>}
      {controls ? <div className="panel-deck">{controls}</div> : <div style={{ height: 20 }} />}
    </section>
  );
}

/** Kleines Menü hinter dem ⋯-Knopf, z. B. für Löschen. */
export function Menu({ items }: { items: { label: string; icon: string; danger?: boolean; onSelect: () => void }[] }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null), knob = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    addEventListener("mousedown", close); return () => removeEventListener("mousedown", close);
  }, [open]);
  return (
    <div className="menu-wrap" ref={ref} onBlur={e => { if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}
      onKeyDown={e => { if (open && e.key === "Escape") { setOpen(false); knob.current?.focus(); } }}>
      <button ref={knob} className="knob" aria-label={t("Weitere Aktionen", "More actions")} aria-expanded={open} onClick={() => setOpen(o => !o)}><Icon name="more" /></button>
      <AnimatePresence>
        {open && (
          <motion.div className="menu" initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -4 }} transition={{ duration: .18, ease: EASE }}>
            {items.map(it => (
              <button key={it.label} className={it.danger ? "danger" : ""} onClick={() => { setOpen(false); knob.current?.focus(); it.onSelect(); }}>
                <Icon name={it.icon} />{it.label}
              </button>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

/** Mengenschild: „×4“ komplett, „5/8“ teilweise (zweite Zahl rot), „−1“ raus. */
export function Qty({ have, need, minus }: { have?: number; need: number; minus?: boolean }) {
  if (minus) return <span className="q minus">−{need}</span>;
  if (have === undefined || have >= need) return <span className="q">{need}<span className="x">×</span></span>;
  return <span className="q">{have}/<span className="of">{need}</span></span>;
}

function Bulbs() {
  return <div className="bulbs" aria-hidden="true">{Array.from({ length: 22 }, (_, i) => <i key={i} style={{ "--n": i % 4 } as React.CSSProperties} />)}</div>;
}
export { Bulbs };

/** Holo-Kippen: Karte folgt der Maus, Foil-Licht wandert mit. */
function tilt(e: React.MouseEvent<HTMLDivElement>, key: string, onHover?: (key: string | null) => void) {
  const el = e.currentTarget, r = el.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
  el.style.setProperty("--ry", `${(x - .5) * 18}deg`); el.style.setProperty("--rx", `${(.5 - y) * 18}deg`);
  el.style.setProperty("--mx", `${x * 100}%`); el.style.setProperty("--my", `${y * 100}%`);
  onHover?.(key);
}

/** Pixel-Explosion aus einer Taste – kurz, bunt, nur wenn Bewegung erwünscht ist. */
export function burst(el: Element) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const r = el.getBoundingClientRect(), cs = ["var(--yel)", "var(--pink)", "var(--teal)", "var(--c-r)", "var(--c-w)"];
  for (let i = 0; i < 14; i++) {
    const b = document.createElement("i"), a = Math.random() * Math.PI * 2, d = 36 + Math.random() * 56;
    b.className = "burst";
    b.style.cssText = `left:${r.left + r.width / 2}px;top:${r.top + r.height / 2}px;background:${cs[i % 5]};--x:${Math.cos(a) * d}px;--y:${Math.sin(a) * d}px`;
    document.body.append(b); setTimeout(() => b.remove(), 700);
  }
}

/** Kartenhülle. missing > 0: leere Hülle, das Kartenbild liegt als Schatten dahinter. */
export function Pocket({ card, qty, missing, children, onHover, showPrice }: { card: Card; qty?: ReactNode; missing?: number; children?: ReactNode; onHover?: (key: string | null) => void; showPrice?: boolean }) {
  const pc = { "--pc": pixelPaint(card.colors).glow } as React.CSSProperties;
  const tag = showPrice && card.price ? <span className="price" title={t("Cardmarket, 30-Tage-Durchschnitt; ohne bekannte Edition der günstigste Druck", "Cardmarket, 30-day average; cheapest printing if the edition is not known")}>{eur(card.price)}</span> : null;
  if (!card.img) {
    return (
      <div className="pocket empty" title={card.name} style={pc}>
        <span className="dot" />
        <div className="nm">{card.name}</div>
        {card.de && card.de !== card.name && <div className="de">{card.de}</div>}
        {card.number && <div className="de">{card.number}</div>}
        {missing ? <div className="sign"><b>{t("fehlt", "missing")} {missing}</b></div> : null}
        {children}
      </div>
    );
  }
  if (missing) {
    return (
      <div className="pocket ghost" title={`${card.name}: ${t("fehlt", "missing")} ${missing}`} style={pc} onMouseEnter={() => onHover?.(card.key)} onMouseLeave={() => onHover?.(null)}>
        <img src={imgUrl(card.img)} alt={card.name} loading="lazy" />
        <div className="sign"><b>{t("fehlt", "missing")} {missing}</b></div>
        {tag}
        {children}
      </div>
    );
  }
  return (
    <div className="pocket has" title={card.name} style={pc} onMouseMove={e => tilt(e, card.key, onHover)}
      onMouseLeave={e => { const el = e.currentTarget; el.style.setProperty("--rx", "0deg"); el.style.setProperty("--ry", "0deg"); onHover?.(null); }}>
      <img src={imgUrl(card.img)} alt={card.name} loading="lazy" />
      {qty}
      {tag}
      {children}
    </div>
  );
}

/** Karte zum Anklicken: mit der Maus die ganze Fläche, mit Tastatur und Screenreader der Knopf darin. */
export function Openable({ label, onOpen, children }: { label: string; onOpen: () => void; children: ReactNode }) {
  return <div className="clickable" onClick={onOpen}><button className="hit" aria-label={t(`${label} groß anzeigen`, `${label}, show large`)} />{children}</div>;
}

const PAGE = 200, ANIMATED = 120;
export const focusTitle = () => document.querySelector<HTMLElement>("main h1")?.focus({ preventScroll: true });
/** Kartenraster: Karten rutschen gestaffelt in ihre Hüllen, beim Filtern ordnen sie sich animiert neu. Große Mengen kommen seitenweise und ohne Bewegung. */
export function CardGrid<T extends { key: string }>({ items, render }: { items: T[]; render: (item: T) => ReactNode }) {
  const [n, setN] = useState(PAGE), ref = useRef<HTMLDivElement>(null), mounted = useRef(false);
  useEffect(() => { mounted.current = true; }, []);
  const list = items.slice(0, n), rest = items.length - list.length, calm = list.length > ANIMATED;
  // Verschwindet die Karte mit dem Fokus (letztes Exemplar entfernt), geht er auf die nächste, sonst auf die Überschrift
  const held = useRef<{ key: string; at: number } | null>(null);
  const lost = () => { const a = document.activeElement; return !a || a === document.body || !!ref.current?.contains(a); };
  useEffect(() => {
    const h = held.current;
    if (!h || items.some(x => x.key === h.key)) return;
    held.current = null;
    const next = items[Math.min(h.at, items.length - 1)], el = next && ref.current?.querySelector<HTMLElement>(`[data-k="${CSS.escape(next.key)}"] button`);
    if (lost()) { if (el) el.focus({ preventScroll: true }); else focusTitle(); }
  }, [items]);
  useEffect(() => () => { if (held.current) setTimeout(() => { if (document.activeElement === document.body) focusTitle(); }); }, []);
  const hold = { onFocus: (e: React.FocusEvent) => { const key = e.target.closest("[data-k]")?.getAttribute("data-k"); if (key) held.current = { key, at: items.findIndex(x => x.key === key) }; }, onBlur: (e: React.FocusEvent) => { if (e.relatedTarget) held.current = null; } };
  const more = () => { setN(n + PAGE); requestAnimationFrame(() => ref.current?.children[n]?.querySelector<HTMLElement>("button")?.focus({ preventScroll: true })); };
  return <>
    {calm ? <div className="grid" role="list" ref={ref} {...hold}>{list.map(it => <div key={it.key} data-k={it.key} role="listitem">{render(it)}</div>)}</div>
      : <motion.div className="grid" role="list" layout ref={ref} {...hold}>
        <AnimatePresence mode="popLayout" initial={true}>
          {list.map((it, i) => (
            <motion.div key={it.key} data-k={it.key} role="listitem" layout initial={{ opacity: 0, y: -14 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, scale: .92 }}
              transition={{ duration: .36, ease: EASE, delay: mounted.current ? 0 : .45 + Math.min(i, 8) * .04 }}>
              {render(it)}
            </motion.div>
          ))}
        </AnimatePresence>
      </motion.div>}
    {rest > 0 && <button className="btn more" onClick={more}>{t(`Weitere ${Math.min(rest, PAGE)} von ${rest} zeigen`, `Show ${Math.min(rest, PAGE)} more of ${rest}`)}</button>}
  </>;
}

/** Gruppe aus Umschaltern; die Markierung gleitet zwischen den Einträgen. */
export function Tabs<V extends string>({ id, label, value, options, onChange, className = "tabs" }: {
  id: string; label: string; value: V; options: { value: V; label: ReactNode }[]; onChange: (v: V) => void; className?: string;
}) {
  return (
    <div className={className} role="group" aria-label={label}>
      {options.map(o => (
        <button key={o.value} aria-pressed={o.value === value} onClick={() => onChange(o.value)}>
          {o.value === value && <motion.span layoutId={`pill-${id}`} className={className === "seg" ? "seg-pill" : "tab-pill"} transition={{ duration: .28, ease: EASE }} />}
          <span>{o.label}</span>
        </button>
      ))}
    </div>
  );
}

/** Hauptknopf, der nach dem Klick kurz „Kopiert“ zeigt. */
export function CopyKey({ label, disabled, onCopy }: { label: string; disabled?: boolean; onCopy: () => Promise<boolean> }) {
  const [done, setDone] = useState(false);
  const timer = useRef<number>(0);
  useEffect(() => () => clearTimeout(timer.current), []);
  return (
    <button className={`key${done ? " done" : ""}`} disabled={disabled} onClick={async () => {
      if (await onCopy()) { setDone(true); clearTimeout(timer.current); timer.current = window.setTimeout(() => setDone(false), 1600); }
    }}>
      <AnimatePresence mode="wait" initial={false}>
        <motion.span key={done ? "d" : "l"} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: .18, ease: EASE }}
          style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
          <Icon name={done ? "check" : "copy"} />{done ? t("Kopiert", "Copied") : label}
        </motion.span>
      </AnimatePresence>
    </button>
  );
}

/** Kurze Bildschirmmeldung im Automaten, z. B. „kopiert!“. */
export function useNotice(): [string | null, (msg: string) => void] {
  const [msg, setMsg] = useState<string | null>(null);
  const timer = useRef<number>(0);
  useEffect(() => () => clearTimeout(timer.current), []);
  return [msg, (m: string) => { setMsg(m); clearTimeout(timer.current); timer.current = window.setTimeout(() => setMsg(null), 1300); }];
}

export async function copyText(text: string): Promise<boolean> {
  try { await navigator.clipboard.writeText(text); return true; } catch { /* Fallback unten */ }
  const ta = Object.assign(document.createElement("textarea"), { value: text });
  const before = document.activeElement as HTMLElement | null;
  document.body.append(ta); ta.select();
  const ok = document.execCommand("copy"); ta.remove(); before?.focus({ preventScroll: true }); return ok;
}

const modals: HTMLElement[] = [];
/** Offenes Fenster: Fokus hinein (auf data-autofocus, sonst das Fenster), Tab bleibt darin, Escape schließt das oberste, danach geht der Fokus zurück an die alte Stelle. */
export function useModal(open: boolean, onClose: () => void) {
  const ref = useRef<HTMLDivElement>(null), close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const box = ref.current;
    if (!open || !box) return;
    const before = document.activeElement as HTMLElement | null;
    modals.push(box);
    (box.querySelector<HTMLElement>("[data-autofocus]") ?? box).focus({ preventScroll: true });
    const k = (e: KeyboardEvent) => {
      if (modals[modals.length - 1] !== box) return;
      if (e.key === "Escape") close.current();
      if (e.key !== "Tab") return;
      // Die Meldung unten gehört dazu, sonst wäre „Rückgängig“ bei offenem Fenster nicht erreichbar
      const all = [...box.querySelectorAll<HTMLElement>("button, a[href], input, select, textarea, summary, [tabindex='0']"), ...document.querySelectorAll<HTMLElement>(".toast button")].filter(x => !(x as HTMLButtonElement).disabled && x.offsetParent);
      const edge = e.shiftKey ? all[0] : all[all.length - 1], at = document.activeElement as HTMLElement;
      // auch von einer Überschrift vor dem ersten oder hinter dem letzten Knopf nicht hinaus
      const past = !!edge && !!(at.compareDocumentPosition(edge) & (e.shiftKey ? Node.DOCUMENT_POSITION_FOLLOWING : Node.DOCUMENT_POSITION_PRECEDING)) && !at.closest(".toast");
      if (at === edge || past || !(box.contains(at) || at.closest(".toast"))) { e.preventDefault(); (e.shiftKey ? all[all.length - 1] : all[0])?.focus(); }
    };
    addEventListener("keydown", k);
    return () => {
      removeEventListener("keydown", k); modals.splice(modals.indexOf(box), 1);
      (before?.isConnected ? before : document.querySelector<HTMLElement>("main h1"))?.focus({ preventScroll: true });
    };
  }, [open]);
  return ref;
}

export function Dialog({ open, onClose, children, label }: { open: boolean; onClose: () => void; children: ReactNode; label: string }) {
  const ref = useModal(open, onClose);
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="scrim" onMouseDown={e => e.target === e.currentTarget && onClose()}
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: .18 }}>
          <motion.div ref={ref} tabIndex={-1} className="dialog" role="dialog" aria-modal="true" aria-label={label}
            initial={{ opacity: 0, y: 14, scale: .97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 8, scale: .98 }} transition={{ duration: .26, ease: EASE }}>
            {children}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

export function Drawer({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  const ref = useModal(open, onClose);
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="scrim side" onMouseDown={e => e.target === e.currentTarget && onClose()}
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: .18 }}>
        <motion.div ref={ref} tabIndex={-1} className="drawer" role="dialog" aria-modal="true" aria-label={title} initial={{ x: "100%" }} animate={{ x: 0 }} exit={{ x: "100%" }} transition={{ duration: .34, ease: EASE }}>
          <div className="head"><h2>{title}</h2><button className="btn ghost icon-only" onClick={onClose} aria-label={t("Schließen", "Close")}><Icon name="x" /></button></div>
          {children}
        </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

const MAX_FILE = 5e6; // mehr nimmt der Server auch nicht an
/** Datei wählen und als Text lesen; Excel speichert CSV oft noch in Windows-1252 statt UTF-8. */
async function readText(f: File): Promise<string> {
  if (f.size > MAX_FILE) throw new Error(t("Die Datei ist zu groß, höchstens 5 MB", "The file is too large, 5 MB at most"));
  const raw = await f.arrayBuffer();
  try { return new TextDecoder("utf-8", { fatal: true }).decode(raw); } catch { return new TextDecoder("windows-1252").decode(raw); }
}
export function pickFile(accept: string): Promise<string | null> {
  return new Promise((done, bad) => {
    const i = Object.assign(document.createElement("input"), { type: "file", accept });
    i.onchange = () => { const f = i.files?.[0]; if (f) readText(f).then(done, bad); else done(null); };
    i.oncancel = () => done(null);
    i.click();
  });
}

export function Select<V extends string>({ label, value, options, onChange }: { label: string; value: V; options: [V, string][]; onChange: (v: V) => void }) {
  return <label className="sel"><span>{label}</span><select className="field" value={value} onChange={e => onChange(e.target.value as V)}>{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>;
}

export function Loading() { return <div className="empty-state" aria-busy="true"><div className="pocket placeholder" /></div>; }
/** Liste zum Lesen und Markieren; mit der Tastatur erreichbar, weil sie scrollt. */
export const Lines = ({ children, className }: { children: ReactNode; className?: string }) => <pre className={className} tabIndex={0} role="group" aria-label={t("Kartenliste", "Card list")}>{children}</pre>;
export function Failed({ msg, back }: { msg: string; back?: boolean }) { return <div className="empty-state" role="alert"><h2>{t("Das hat nicht geklappt", "That did not work")}</h2>{msg}{back && <div className="actions"><a className="btn" href="#/decks">{t("Zu den Decks", "Go to the decks")}</a></div>}</div>; }
