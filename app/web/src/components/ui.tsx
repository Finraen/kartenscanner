import { useEffect, useRef, useState, type ReactNode } from "react";
import { animate, AnimatePresence, motion, useMotionValue, useTransform } from "motion/react";
import { colorLabel, eur, imgUrl, MULTI, pixelPaint, type Card, type Game } from "../api";
import { t } from "../i18n";

export const EASE = [.22, 1, .36, 1] as const;

const PATHS: Record<string, string> = {
  copy: "M8 8h12v12H8zM16 8V4H4v12h4", plus: "M12 5v14M5 12h14", x: "M6 6l12 12M18 6L6 18", back: "M15 5l-7 7 7 7",
  search: "M11 4.5a6.5 6.5 0 1 1 0 13 6.5 6.5 0 0 1 0-13zM16 16l4 4", trash: "M5 7h14M10 7V5h4v2M7 7l1 13h8l1-13",
  check: "M5 12.5l4.5 4.5L19 7.5", scan: "M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M9 8h6v8H9z",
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

type Cell = { colors: string[]; on: boolean; title?: string; key?: string };
/** LCD-Pixelkarte: jede Karte ein Pixel in ihrer Kartenfarbe, besessene leuchten.
 *  fit: Pixelgröße so wählen, dass die Karte eine Fläche von fit.w × fit.h füllt (Deck-Kacheln). */
export function PixelMap({ cells, cols, fit, hot, pop }: { cells: Cell[]; cols?: number; fit?: { w: number; h: number }; hot?: string | null; pop?: number | null }) {
  let c = cols ?? (cells.length > 75 ? 20 : 15), style: React.CSSProperties = {};
  if (fit && cells.length) {
    c = Math.max(1, Math.min(cells.length, Math.ceil(Math.sqrt(cells.length * fit.w / fit.h))));
    const rows = Math.ceil(cells.length / c), size = Math.min((fit.w - (c - 1) * 3) / c, (fit.h - (rows - 1) * 3) / rows, 34);
    style = { width: c * size + (c - 1) * 3 };
  }
  return (
    <div className="map" role="img" aria-label={`${cells.filter(x => x.on).length} ${t("von", "of")} ${cells.length} ${t("vorhanden", "owned")}`}
      style={{ ...style, gridTemplateColumns: `repeat(${c}, minmax(0, 1fr))` }}>
      {cells.map((cell, i) => {
        const p = pixelPaint(cell.colors), row = Math.floor(i / c), col = i % c;
        return <i key={i} title={cell.title} className={`px${cell.on ? " on" : ""}${hot && cell.key === hot ? " hot" : ""}${pop === i ? " pop" : ""}`}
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
export function Cabinet({ title, sub, tint, head, actions, screen, notice, body, controls, label }: {
  title: ReactNode; sub?: ReactNode; tint?: string; head?: ReactNode; actions?: ReactNode; screen: ReactNode; notice?: string | null; body?: ReactNode; controls?: ReactNode; label: string;
}) {
  return (
    <section className="cab" aria-label={label} style={{ "--deck": tint } as React.CSSProperties}>
      <div className="marquee">
        <Bulbs />
        {head}
        <div className="grow"><h1>{title}</h1>{sub && <div className="sub">{sub}</div>}</div>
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
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => { if (e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node)) setOpen(false); };
    addEventListener("mousedown", close); addEventListener("keydown", close);
    return () => { removeEventListener("mousedown", close); removeEventListener("keydown", close); };
  }, [open]);
  return (
    <div className="menu-wrap" ref={ref}>
      <button className="knob" aria-label={t("Weitere Aktionen", "More actions")} aria-expanded={open} onClick={() => setOpen(o => !o)}><Icon name="more" /></button>
      <AnimatePresence>
        {open && (
          <motion.div className="menu" role="menu" initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -4 }} transition={{ duration: .18, ease: EASE }}>
            {items.map(it => (
              <button key={it.label} role="menuitem" className={it.danger ? "danger" : ""} onClick={() => { setOpen(false); it.onSelect(); }}>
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
  const tag = showPrice && card.price ? <span className="price" title={t("Cardmarket, 30-Tage-Durchschnitt, günstigster Druck", "Cardmarket, 30-day average, cheapest printing")}>{eur(card.price)}</span> : null;
  if (!card.img) {
    return (
      <div className="pocket empty" title={card.name} style={pc}>
        <span className="dot" />
        <div className="nm">{card.name}</div>
        {card.de && card.de !== card.name && <div className="de">{card.de}</div>}
        {card.number && <div className="de">{card.number}</div>}
        {missing ? <div className="sign"><span /><b>{t("fehlt", "missing")} {missing}</b></div> : null}
        {children}
      </div>
    );
  }
  if (missing) {
    return (
      <div className="pocket ghost" title={`${card.name}: ${t("fehlt", "missing")} ${missing}`} style={pc} onMouseEnter={() => onHover?.(card.key)} onMouseLeave={() => onHover?.(null)}>
        <img src={imgUrl(card.img)} alt={card.name} loading="lazy" />
        <div className="sign"><span /><b>{t("fehlt", "missing")} {missing}</b></div>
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

/** Kartenraster: Karten rutschen gestaffelt in ihre Hüllen, beim Filtern ordnen sie sich animiert neu. */
export function CardGrid<T extends { key: string }>({ items, render }: { items: T[]; render: (item: T) => ReactNode }) {
  return (
    <motion.div className="grid" layout>
      <AnimatePresence mode="popLayout" initial={true}>
        {items.map((it, i) => (
          <motion.div key={it.key} layout initial={{ opacity: 0, y: -14 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, scale: .92 }}
            transition={{ duration: .36, ease: EASE, delay: .45 + Math.min(i, 8) * .04 }}>
            {render(it)}
          </motion.div>
        ))}
      </AnimatePresence>
    </motion.div>
  );
}

/** Gruppe aus Umschaltern; die Markierung gleitet zwischen den Einträgen. */
export function Tabs<V extends string>({ id, value, options, onChange, className = "tabs" }: {
  id: string; value: V; options: { value: V; label: ReactNode }[]; onChange: (v: V) => void; className?: string;
}) {
  return (
    <div className={className} role="group">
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
  document.body.append(ta); ta.select();
  const ok = document.execCommand("copy"); ta.remove(); return ok;
}

export function Dialog({ open, onClose, children, label }: { open: boolean; onClose: () => void; children: ReactNode; label: string }) {
  useEffect(() => {
    if (!open) return;
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    addEventListener("keydown", k); return () => removeEventListener("keydown", k);
  }, [open, onClose]);
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="scrim" onMouseDown={e => e.target === e.currentTarget && onClose()}
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: .18 }}>
          <motion.div className="dialog" role="dialog" aria-modal="true" aria-label={label}
            initial={{ opacity: 0, y: 14, scale: .97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 8, scale: .98 }} transition={{ duration: .26, ease: EASE }}>
            {children}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

export function Drawer({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  return (
    <AnimatePresence>
      {open && (
        <motion.aside className="drawer" aria-label={title} initial={{ x: "100%" }} animate={{ x: 0 }} exit={{ x: "100%" }} transition={{ duration: .34, ease: EASE }}>
          <div className="head"><h2>{title}</h2><button className="btn ghost" onClick={onClose} aria-label={t("Schließen", "Close")}><Icon name="x" /></button></div>
          {children}
        </motion.aside>
      )}
    </AnimatePresence>
  );
}

export function Loading() { return <div className="empty-state" aria-busy="true"><div className="pocket placeholder" /></div>; }
export function Failed({ msg }: { msg: string }) { return <div className="empty-state" role="alert"><h2>{t("Das hat nicht geklappt", "That did not work")}</h2>{msg}</div>; }
