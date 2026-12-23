/** Wunschliste, Tauschliste und Wertverlauf – Unterseiten der Sammlung. */
import { useRef, useState } from "react";
import { api, eur, shown, type Card, type Game } from "../api";
import { store, useApp, useData } from "../state";
import { locale, nCards, t } from "../i18n";
import { CardPicker } from "../components/CardPicker";
import { CardGrid, copyText, Failed, Icon, Loading, pickFile, Pocket, Qty, Select, Tabs } from "../components/ui";

type Open = (key: string) => void;
const Empty = ({ title, children }: { title: string; children: React.ReactNode }) => <div className="empty-state" style={{ margin: "6vh auto" }}><h2>{title}</h2>{children}</div>;
const Tile = ({ card, onOpen, qty, children }: { card: Card; onOpen: Open; qty?: number; children?: React.ReactNode }) => (
  <div><button className="plain-btn" onClick={() => onOpen(card.key)} aria-label={`${qty ? `${qty}× ` : ""}${shown(card)}${card.price ? `, ${eur(card.price)}` : ""}, ${t("groß anzeigen", "show large")}`}><Pocket card={card} showPrice qty={qty ? <Qty need={qty} /> : undefined} /></button>{children && <div className="cap2">{children}</div>}</div>);

export function WishPanel({ onOpen }: { onOpen: Open }) {
  const { game, toast, fail } = useApp();
  const { data, error, reload } = useData<(Card & { target: number | null; have: number; hit: boolean })[]>(`/api/wishes?game=${game}`, [game]);
  const [adding, setAdding] = useState(false);
  if (error) return <Failed msg={error} />;
  if (!data) return <Loading />;
  const save = async (key: string, on: boolean, msg: string) => {
    try { await api("/api/wishes", { method: "POST", body: { game, key, on } }); reload(); toast(msg); } catch (e) { fail(e); }
  };
  const list = [...data].sort((a, b) => Number(b.hit) - Number(a.hit)), hits = data.filter(w => w.hit).length;
  return <>
    <div className="bar"><button className="btn" onClick={() => setAdding(true)}><Icon name="plus" />{t("Karte wünschen", "Add a wish")}</button>
      {data.length > 0 && <button className="btn" onClick={async () => { if (await copyText(data.filter(w => !w.have).map(w => `1 ${w.name}${w.number ? ` (${w.number})` : ""}`).join("\n"))) toast(t("Für Cardmarket kopiert", "Copied for Cardmarket")); else fail(new Error(t("Kopieren hat nicht geklappt", "Copying did not work"))); }}><Icon name="copy" />{t("Für Cardmarket kopieren", "Copy for Cardmarket")}</button>}
      {hits > 0 && <span className="good">{t(`${nCards(hits)} zum Wunschpreis zu haben`, `${nCards(hits)} at or below your target price`)}</span>}</div>
    {list.length ? <CardGrid items={list} render={w => <Tile card={w} onOpen={onOpen}>
      <div>{shown(w)}</div>{w.hit ? <span className="good">{t("Wunschpreis erreicht", "Target price reached")}</span> : w.target ? `${t("Ziel", "Target")} ${eur(w.target)}` : t("Ohne Wunschpreis", "No target price")}
      {w.have > 0 && <div>{t(`Du hast ${w.have}`, `You own ${w.have}`)}</div>}
      <button className="link" onClick={() => save(w.key, false, t("Entfernt", "Removed"))}>{t("Entfernen", "Remove")}</button></Tile>} />
      : <Empty title={t("Noch keine Wünsche", "No wishes yet")}>{t("Füge Karten hinzu, die du gern hättest. In der Großansicht einer Karte legst du einen Wunschpreis fest. Sobald Cardmarket darunter liegt, steht es hier.", "Add cards you would like to have. Set a target price in the large view of a card. Once Cardmarket is below it, you will see it here.")}</Empty>}
    <CardPicker open={adding} onClose={() => setAdding(false)} title={t("Karte wünschen", "Add a wish")} game={game} onPick={c => save(c.key, true, `${shown(c)} ${t("steht auf der Wunschliste", "is on your wish list")}`)} />
  </>;
}

type TradeCard = Card & { n: number; game?: Game };
export function TradePanel({ onOpen }: { onOpen: Open }) {
  const { game, setGame, toast, fail } = useApp();
  const [keep, setKeep] = useState(store.get("tradeKeep") ?? "1"), [name, setName] = useState(store.get("tradeName") ?? "");
  const { data, error } = useData<{ cards: TradeCard[]; total: number; value: number; text: string }>(`/api/trade?game=${game}&keep=${keep}`, [game]);
  const [match, setMatch] = useState<{ name: string; give: TradeCard[]; get: TradeCard[] } | null>(null);
  if (error) return <Failed msg={error} />;
  if (!data) return <Loading />;
  const load = async () => {
    const text = await pickFile(".json").catch(fail);
    if (text) api<NonNullable<typeof match>>("/api/trade/match", { method: "POST", body: { text, keep: Number(keep) } }).then(setMatch).catch(fail);
  };
  const sum = (l: TradeCard[]) => l.reduce((s, c) => s + c.n * (c.price ?? 0), 0);
  const openIn = (c: TradeCard) => () => { if (c.game && c.game !== game) setGame(c.game); onOpen(c.key); };
  const side = (title: string, list: TradeCard[], none: string) => (
    <div className="col"><div className="bar"><h2>{title}</h2><span className="n">{nCards(list.reduce((s, c) => s + c.n, 0))}, {eur(sum(list))}</span></div>
      {list.length ? <div className="grid">{list.map(c => <Tile key={`${c.game}${c.key}`} card={c} qty={c.n} onOpen={openIn(c)}>{shown(c)}</Tile>)}</div> : <p className="small-note">{none}</p>}</div>);
  return <>
    <div className="section"><div className="bar"><h2>{t("Mit einem Freund abgleichen", "Match with a friend")}</h2></div>
      <p className="small-note">{t("Jeder speichert seine Tauschdatei und schickt sie dem anderen. Darin stehen nur Karten, die übrig sind, und Karten, die fehlen.", "Each of you saves a trade file and sends it to the other. It only contains spare cards and missing cards.")}</p>
      <div className="bar">
        <input className="field" style={{ width: 240 }} value={name} maxLength={40} placeholder={t("Dein Name in der Datei", "Your name in the file")} aria-label={t("Dein Name in der Datei", "Your name in the file")} onChange={e => { setName(e.target.value); store.set("tradeName", e.target.value); }} />
        <a className="btn" href={`/api/trade/file?keep=${keep}&name=${encodeURIComponent(name)}`} download><Icon name="down" />{t("Tauschdatei speichern", "Save trade file")}</a>
        <button className="btn" onClick={load}><Icon name="up" />{t("Datei vom Freund öffnen", "Open a friend’s file")}</button>
      </div></div>
    {match && <div className="swap">
      {side(match.name ? t(`Das hat ${match.name} für dich`, `${match.name} has these for you`) : t("Das bekommst du", "You can get"), match.get, t("Nichts, was dir fehlt", "Nothing you are missing"))}
      {side(match.name ? t(`Das sucht ${match.name}`, `${match.name} is looking for`) : t("Das kannst du geben", "You can give"), match.give, t("Nichts, was du übrig hast", "Nothing you have to spare"))}</div>}
    <div className="section">
      <div className="bar"><h2>{t("Übrig", "To spare")}</h2><span className="n" role="status">{nCards(data.total)}, {eur(data.value)}</span><div className="grow" />
        <Select label={t("Von jeder Karte behalten", "Keep of each card")} value={keep} onChange={v => { setKeep(v); store.set("tradeKeep", v); }} options={["0", "1", "2", "3", "4"].map(x => [x, x])} />
        <button className="btn" disabled={!data.total} onClick={async () => { await copyText(data.text); toast(t("Liste kopiert", "List copied")); }}><Icon name="copy" />{t("Als Text kopieren", "Copy as text")}</button></div>
      <p className="small-note">{t("Karten in gescannten Decks bleiben immer, Standardländer zählen nicht mit.", "Cards in scanned decks are always kept, basic lands are left out.")}</p>
      {data.cards.length ? <CardGrid items={data.cards} render={c => <Tile card={c} qty={c.n} onOpen={onOpen}>{shown(c)}</Tile>} /> : <Empty title={t("Nichts übrig", "Nothing to spare")}>{t("Du hast keine Karte öfter, als du sie brauchst", "You do not own more copies than you need")}</Empty>}
    </div>
  </>;
}

type Move = Card & { old: number; diff: number };
const day = (d: string) => new Date(d).toLocaleDateString(locale, { day: "numeric", month: "short" });
export function HistoryPanel({ onOpen }: { onOpen: Open }) {
  const { game } = useApp();
  const [days, setDays] = useState("30");
  const { data, error } = useData<{ points: { day: string; value: number; cards: number }[]; up: Move[]; down: Move[] }>(`/api/history?game=${game}&days=${days}`, [game]);
  if (error) return <Failed msg={error} />;
  if (!data) return <Loading />;
  const list = (title: string, moves: Move[]) => (
    <div className="col"><div className="bar"><h2>{title}</h2></div>{moves.length ? <div className="moves">{moves.map(m => (
      <button key={m.key} onClick={() => onOpen(m.key)}><Pocket card={m} /><span>{shown(m)}</span><span className="n">{eur(m.old)} → {eur(m.price)}</span><b>{m.diff > 0 ? "+" : "−"}{eur(Math.abs(m.diff))}</b></button>))}</div> : <p className="small-note">{t("Keine Änderung in diesem Zeitraum", "No change in this period")}</p>}</div>);
  return <>
    <Tabs id="hist" label={t("Zeitraum", "Period")} value={days} onChange={setDays} options={[{ value: "30", label: t("30 Tage", "30 days") }, { value: "90", label: t("3 Monate", "3 months") }, { value: "365", label: t("1 Jahr", "1 year") }, { value: "3650", label: t("Alles", "All") }]} />
    {data.points.length > 1 ? <ValueChart points={data.points} /> : <p className="small-note">{t("Der Verlauf beginnt heute. Die App merkt sich ab jetzt bei jedem Start den Tagesstand, ab dem zweiten Tag siehst du hier eine Kurve.", "Recording starts today. From now on the app stores the value whenever it runs, so the curve appears from the second day on.")}</p>}
    <div className="swap">{list(t("Gestiegen", "Gone up"), data.up)}{list(t("Gefallen", "Gone down"), data.down)}</div>
  </>;
}

const W = 760, H = 250, L = 64, R = 16, T = 14, B = 30;
function ValueChart({ points }: { points: { day: string; value: number; cards: number }[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const ref = useRef<SVGSVGElement>(null);
  const time = points.map(p => +new Date(p.day)), vals = points.map(p => p.value);
  const pad = Math.max((Math.max(...vals) - Math.min(...vals)) * .15, 1), lo = Math.max(0, Math.min(...vals) - pad), hi = Math.max(...vals) + pad;
  const x = (i: number) => L + (time[i] - time[0]) / (time[time.length - 1] - time[0]) * (W - L - R), y = (v: number) => T + (hi - v) / (hi - lo) * (H - T - B);
  const line = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(p.value).toFixed(1)}`).join("");
  const at = hover ?? points.length - 1, p = points[at];
  const move = (e: React.PointerEvent) => {
    const r = ref.current!.getBoundingClientRect(), px = (e.clientX - r.left) / r.width * W;
    setHover(points.reduce((best, _, i) => Math.abs(x(i) - px) < Math.abs(x(best) - px) ? i : best, 0));
  };
  return (
    <figure className="chart">
      <figcaption><b>{eur(p.value)}</b><span>{new Date(p.day).toLocaleDateString(locale)}, {nCards(p.cards)}</span></figcaption>
      <svg ref={ref} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t("Wert der Sammlung über die Zeit", "Collection value over time")} onPointerMove={move} onPointerLeave={() => setHover(null)}>
        {[0, .5, 1].map(f => { const v = lo + (hi - lo) * f; return <g key={f}><line x1={L} x2={W - R} y1={y(v)} y2={y(v)} className="gridline" /><text x={L - 10} y={y(v) + 5} textAnchor="end">{Math.round(v)} €</text></g>; })}
        <path d={`${line}L${x(points.length - 1)} ${H - B}L${L} ${H - B}Z`} className="area" /><path d={line} className="line-mark" />
        {hover !== null && <line x1={x(at)} x2={x(at)} y1={T} y2={H - B} className="cross" />}
        <circle cx={x(at)} cy={y(p.value)} r="5" className="dot-mark" />
        <text x={L} y={H - 8}>{day(points[0].day)}</text><text x={W - R} y={H - 8} textAnchor="end">{day(points[points.length - 1].day)}</text>
      </svg>
      <details><summary>{t("Als Tabelle", "As a table")}</summary><table><thead><tr><th scope="col">{t("Tag", "Day")}</th><th scope="col">{t("Karten", "Cards")}</th><th scope="col">{t("Wert", "Value")}</th></tr></thead><tbody>{[...points].reverse().map(q => <tr key={q.day}><td>{new Date(q.day).toLocaleDateString(locale)}</td><td>{nCards(q.cards)}</td><td>{eur(q.value)}</td></tr>)}</tbody></table></details>
    </figure>
  );
}
