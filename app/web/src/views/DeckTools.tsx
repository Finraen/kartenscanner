/** Deck prüfen, auswerten, Testhand ziehen, bearbeiten und als Bild speichern. */
import { useEffect, useState } from "react";
import { api, colorLabel, errText, eur, imgUrl, pixelPaint, shown, typeLabel, type Deck, type DeckCard } from "../api";
import { useApp, useData } from "../state";
import { nCards, t } from "../i18n";
import { CardDetail } from "../components/CardDetail";
import { CardGrid, Dialog, Icon, Openable, Pocket, Select, Tabs } from "../components/ui";

const FORMATS: [string, string][] = [["", t("Kein Format", "No format")], ["commander", "Commander"], ["standard", "Standard"], ["pioneer", "Pioneer"], ["modern", "Modern"], ["legacy", "Legacy"], ["vintage", "Vintage"], ["pauper", "Pauper"]];
const patch = (d: Deck, body: Partial<Deck>) => api(`/api/decks/${d.id}`, { method: "PATCH", body });

export function CheckPanel({ deck, onChanged }: { deck: Deck; onChanged: () => void }) {
  const { fail } = useApp();
  const { data } = useData<{ level: "ok" | "warn" | "error"; text: string; cards: string[] }[]>(`/api/decks/${deck.id}/check`, [deck]);
  const errors = data?.filter(e => e.level === "error").length;
  return <>
    <div className="bar">
      {deck.game === "mtg" && <Select label="Format" value={deck.format} options={FORMATS} onChange={format => patch(deck, { format }).then(onChanged).catch(fail)} />}
      {data && <span className="small-note" role="status">{errors ? t(`${errors} ${errors === 1 ? "Punkt passt" : "Punkte passen"} nicht`, `${errors} ${errors === 1 ? "problem" : "problems"} found`) : deck.game === "mtg" && !deck.format ? t("Kein Format gewählt, nur Grundregeln geprüft", "No format chosen, only basic rules checked") : t("Alles in Ordnung", "All good")}</span>}
    </div>
    <ul className="checks">{data?.map(e => <li key={e.text} className={e.level}><Icon name={e.level === "ok" ? "check" : e.level === "warn" ? "warn" : "x"} /><div>{e.text}{e.cards.length > 0 && <small>{e.cards.join(", ")}</small>}</div></li>)}</ul>
  </>;
}

const sum = (l: DeckCard[]) => l.reduce((s, c) => s + c.need, 0);
export function StatsPanel({ deck }: { deck: Deck }) {
  const main = deck.cards.filter(c => c.section === "main"), spells = main.filter(c => c.type !== "Land" && c.type !== "Digi-Egg" && c.cmc !== null);
  const curve = Array.from({ length: deck.game === "mtg" ? 8 : 13 }, (_, i, ) => sum(spells.filter(c => (deck.game === "mtg" && i === 7) || i === 12 ? c.cmc! >= i : c.cmc === i)));
  const top = Math.max(1, ...curve), avg = spells.length ? spells.reduce((s, c) => s + c.cmc! * c.need, 0) / sum(spells) : 0;
  const group = (f: (c: DeckCard) => string) => { const m = new Map<string, DeckCard[]>(); for (const c of main) m.set(f(c), [...(m.get(f(c)) ?? []), c]); return [...m].sort((a, b) => sum(b[1]) - sum(a[1])); };
  const types = group(c => typeLabel(c.type)), colors = group(c => colorLabel(c.colors, deck.game));
  const bars = (rows: [string, DeckCard[]][], paint: (l: DeckCard[]) => string) => { const m = sum(rows[0]?.[1] ?? []) || 1; return <div className="hbars">{rows.flatMap(([k, l]) => [<span key={k}>{k}</span>, <i key={k + "b"} style={{ width: `${sum(l) / m * 100}%`, background: paint(l) }} />, <span key={k + "n"}>{sum(l)}</span>])}</div>; };
  const worth = [...main].sort((a, b) => (b.price ?? 0) - (a.price ?? 0)).slice(0, 5).filter(c => c.price);
  return (
    <div className="figs">
      <section className="fig"><h2>{deck.game === "mtg" ? t("Manakurve", "Mana curve") : t("Spielkosten", "Play cost")}</h2><p>{t("Im Schnitt", "Average")} {avg.toFixed(1).replace(".", t(",", "."))}{deck.game === "mtg" && t(", ohne Länder", ", without lands")}</p>
        <div className="curve" role="img" aria-label={curve.map((n, i) => `${i}${i === curve.length - 1 ? "+" : ""}: ${nCards(n)}`).join(", ")}>{curve.map((n, i) => <div key={i} title={`${i}: ${nCards(n)}`}>{n || ""}<i style={{ height: `${n / top * 75}%` }} />{i === curve.length - 1 ? `${i}+` : i}</div>)}</div></section>
      <section className="fig"><h2>{t("Kartentypen", "Card types")}</h2><p>{nCards(sum(main))}</p>{bars(types, () => "var(--teal)")}</section>
      <section className="fig"><h2>{t("Farben", "Colors")}</h2><p>{t("Nach Farbe der Karten", "By card color")}</p>{bars(colors, l => pixelPaint(l[0].colors).bg)}</section>
      <section className="fig"><h2>{t("Teuerste Karten", "Most expensive cards")}</h2><p>{t("Günstigster Druck bei Cardmarket", "Cheapest printing on Cardmarket")}</p><div className="hbars two">{worth.flatMap(c => [<span key={c.key}>{shown(c)}</span>, <span key={c.key + "p"}>{eur(c.price)}</span>])}</div></section>
    </div>
  );
}

export function HandPanel({ deck }: { deck: Deck }) {
  const start = deck.game === "mtg" ? 7 : 5;
  const shuffle = () => {
    const pile = deck.cards.filter(c => c.section === "main" && c.type !== "Digi-Egg").flatMap(c => Array<DeckCard>(Math.max(0, c.need - (deck.commander.includes(c.key) ? 1 : 0))).fill(c));
    for (let i = pile.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [pile[i], pile[j]] = [pile[j], pile[i]]; }
    return { pile, n: start, id: Date.now() };
  };
  const [open, setOpen] = useState<string | null>(null);
  const [hand, setHand] = useState(shuffle);
  const cards = hand.pile.slice(0, hand.n), lands = cards.filter(c => c.type === "Land").length;
  return <>
    <div className="bar"><button className="btn" onClick={() => setHand(shuffle())}><Icon name="redo" />{t("Neue Hand", "New hand")}</button>
      <button className="btn" disabled={hand.n >= hand.pile.length} onClick={() => setHand(h => ({ ...h, n: h.n + 1 }))}><Icon name="plus" />{t("Karte ziehen", "Draw a card")}</button>
      <span className="small-note" role="status">{hand.n > start && <span className="sr">{t("Gezogen", "Drawn")}: {shown(cards[cards.length - 1])}. </span>}{nCards(cards.length)}{deck.game === "mtg" && `, ${lands} ${lands === 1 ? t("Land", "land") : t("Länder", "lands")}`}{t(`, noch ${hand.pile.length - cards.length} im Stapel`, `, ${hand.pile.length - cards.length} left in the library`)}</span></div>
    <CardGrid items={cards.map((c, i) => ({ card: c, key: `${hand.id}-${i}` }))} render={({ card }) => <Openable label={shown(card)} onOpen={() => setOpen(card.key)}><Pocket card={card} /></Openable>} />
    <CardDetail game={deck.game} cardKey={open} onClose={() => setOpen(null)} />
  </>;
}

export function EditDialog({ deck, open, onClose, onSaved }: { deck: Deck; open: boolean; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState(deck), [err, setErr] = useState("");
  useEffect(() => { if (open) { setF(deck); setErr(""); } }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  const heads: [string, string][] = [["", t("Keiner", "None")], ...deck.cards.filter(c => c.section === "main" && (["Creature", "Planeswalker"].includes(c.type) || deck.commander.includes(c.key))).map(c => [c.key, shown(c)] as [string, string]).sort((a, b) => a[1].localeCompare(b[1]))];
  const head = (i: number) => (v: string) => setF(o => { const c = [o.commander[0] ?? "", o.commander[1] ?? ""]; c[i] = v; return { ...o, commander: [...new Set(c.filter(Boolean))] }; });
  const save = async () => {
    try { await patch(deck, { name: f.name, notes: f.notes, kind: f.kind, format: f.format, commander: f.format === "commander" ? f.commander : [] }); onSaved(); onClose(); }
    catch (e) { setErr(errText(e)); }
  };
  return (
    <Dialog open={open} onClose={onClose} label={t("Deck bearbeiten", "Edit deck")}>
      <h2>{t("Deck bearbeiten", "Edit deck")}</h2>
      <div className="form">
        <label className="sel"><span>{t("Name", "Name")}</span><input className="field" value={f.name} maxLength={80} onChange={e => setF({ ...f, name: e.target.value })} data-autofocus /></label>
        <div className="sel"><span>{t("Hast du dieses Deck gebaut? Dann zählen seine Karten als vergeben.", "Have you built this deck? Then its cards count as in use.")}</span>
          <Tabs id="deck-kind" label={t("Deck gebaut", "Deck built")} value={f.kind} onChange={kind => setF({ ...f, kind })} options={[{ value: "built", label: t("Gebaut", "Built") }, { value: "list", label: t("Nur eine Liste", "Just a list") }]} /></div>
        {deck.game === "mtg" && <Select label="Format" value={f.format} options={FORMATS} onChange={format => setF({ ...f, format })} />}
        {f.format === "commander" && <><Select label="Commander" value={f.commander[0] ?? ""} options={heads} onChange={head(0)} />
          {f.commander[0] && <Select label={t("Zweiter Commander (Partner)", "Second commander (partner)")} value={f.commander[1] ?? ""} options={heads.filter(h => h[0] !== f.commander[0])} onChange={head(1)} />}</>}
        <label className="sel"><span>{t("Notizen", "Notes")}</span><textarea className="field" value={f.notes} maxLength={5000} onChange={e => setF({ ...f, notes: e.target.value })} /></label>
      </div>
      {err && <div className="err" role="alert">{err}</div>}
      <div className="actions"><button className="btn ghost" onClick={onClose}>{t("Abbrechen", "Cancel")}</button><button className="btn primary" onClick={save} disabled={!f.name.trim()}>{t("Speichern", "Save")}</button></div>
    </Dialog>
  );
}

/** Deck als PNG zum Verschicken: alle Karten als Raster, Mengen darauf. */
export async function saveDeckImage(deck: Deck) {
  const cards = [...deck.cards].sort((a, b) => Number(deck.commander.includes(b.key)) - Number(deck.commander.includes(a.key)) || Number(a.section === "side") - Number(b.section === "side"));
  const cols = Math.min(10, Math.max(5, Math.ceil(Math.sqrt(cards.length * 1.6)))), w = 180, h = 251, gap = 12, pad = 40, head = 120;
  const c = document.createElement("canvas"), rows = Math.ceil(cards.length / cols);
  c.width = pad * 2 + cols * (w + gap) - gap; c.height = head + rows * (h + gap) + 60;
  const g = c.getContext("2d")!, css = (v: string) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  await document.fonts.ready;
  g.fillStyle = css("--bg"); g.fillRect(0, 0, c.width, c.height);
  g.fillStyle = css("--ink"); g.font = "46px Righteous"; g.fillText(deck.name, pad, 68, c.width - pad * 2);
  g.fillStyle = css("--ink-2"); g.font = "600 22px Nunito"; g.fillText(`${nCards(sum(deck.cards))}, ${t("Wert etwa", "worth about")} ${eur(cards.reduce((s, x) => s + x.need * (x.price ?? 0), 0))}`, pad, 100);
  const pics = await Promise.all(cards.map(x => new Promise<HTMLImageElement | null>(done => { if (!x.img) return done(null); const i = new Image(); i.onload = () => done(i); i.onerror = () => done(null); i.src = imgUrl(x.img); })));
  cards.forEach((x, i) => {
    const px = pad + i % cols * (w + gap), py = head + Math.floor(i / cols) * (h + gap);
    g.save(); g.beginPath(); g.roundRect(px, py, w, h, 10); g.clip();
    g.fillStyle = css("--cab"); g.fillRect(px, py, w, h);
    if (pics[i]) g.drawImage(pics[i], px, py, w, h); else { g.fillStyle = css("--ink"); g.font = "600 18px Nunito"; g.fillText(x.name, px + 12, py + 34, w - 24); }
    if (x.need > 1) { g.fillStyle = "#07081a"; g.beginPath(); g.roundRect(px + 8, py + h - 42, 48, 34, 6); g.fill(); g.fillStyle = css("--yel"); g.font = "700 22px Nunito"; g.fillText(`${x.need}×`, px + 16, py + h - 17, 36); }
    g.restore();
  });
  g.fillStyle = css("--ink-3"); g.font = "600 16px Nunito";
  g.fillText(`Kartenscanner © Finraen. ${deck.game === "mtg" ? t("Karten © Wizards of the Coast", "Cards © Wizards of the Coast") : t("Karten © Bandai", "Cards © Bandai")}`, pad, c.height - 24, c.width - pad * 2);
  const blob = await new Promise<Blob | null>(done => c.toBlob(done, "image/png"));
  if (!blob) throw new Error(t("Das Bild konnte nicht erstellt werden", "The image could not be created"));
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: `${deck.name.replace(/[\\/:*?"<>|]/g, "_")}.png` });
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}
