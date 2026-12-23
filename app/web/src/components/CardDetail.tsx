import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { AnimatePresence, motion } from "motion/react";
import { api, colorLabel, errText, eur, pixelPaint, printLabel, shown, type Card, type Game, type InDeck, type OwnPrint, type Print } from "../api";
import { useApp } from "../state";
import { cardLang, nCards, t } from "../i18n";
import { EASE, Failed, Icon, Pocket, Select, Tabs, useModal } from "./ui";

type Detail = Card & { prints: OwnPrint[]; game: Game; langs: Record<string, number>; details: Record<string, string | number | null>; place: string; decks: InDeck[]; wish: { target: number | null } | null };
type Similar = Card & { have: number; elsewhere: InDeck[] };

/** Ist der Knopf mit dem Fokus gerade verschwunden, weiter bei „In deiner Sammlung“. */
const rescue = () => requestAnimationFrame(() => { if (document.activeElement === document.body) document.querySelector<HTMLElement>(".owned h3")?.focus({ preventScroll: true }); });
const SYMBOL: Record<string, string> = { T: t("Tappen", "Tap"), Q: t("Enttappen", "Untap"), W: t("weißes Mana", "white mana"), U: t("blaues Mana", "blue mana"), B: t("schwarzes Mana", "black mana"), R: t("rotes Mana", "red mana"), G: t("grünes Mana", "green mana"), C: t("farbloses Mana", "colorless mana"), X: "X" };

/** Manakosten und Symbole im Text: {R} -> farbiger Kreis, {2} -> graue Zahl, {T} -> Tap-Pfeil. */
function symbols(text: string): ReactNode[] {
  return text.split(/(\{[^}]+\})/g).map((part, i) => {
    const m = part.match(/^\{([^}]+)\}$/);
    if (!m) return <Fragment key={i}>{part}</Fragment>;
    const s = m[1].toUpperCase(), c = { W: "w", U: "u", B: "b", R: "r", G: "g" }[s[0]] ?? "c";
    return <span key={i} className={`mana ${/^[WUBRG]$/.test(s) ? c : "c"}`} role="img" aria-label={SYMBOL[s] ?? (/^\d+$/.test(s) ? `${s} ${t("Mana", "mana")}` : s.split("/").map(x => SYMBOL[x] ?? x).join(t(" oder ", " or ")))}>{s === "T" ? "↷" : s.length > 2 ? s[0] : s}</span>;
  });
}
/** Digimon-Effekte: [Schlüsselwörter] und ＜Fähigkeiten＞ hervorheben. */
function keywords(text: string): ReactNode[] {
  return text.split(/(\[[^\]]+\]|＜[^＞]+＞|<[^>]+>)/g).map((part, i) =>
    /^(\[|＜|<)/.test(part) ? <span key={i} className="kw">{part.replace(/^[\[＜<]|[\]＞>]$/g, "")}</span> : <Fragment key={i}>{part}</Fragment>);
}
const paragraphs = (text: string, render: (text: string) => ReactNode[]) =>
  text.split(/\n+/).filter(Boolean).map((p, i) => <p key={i}>{render(p)}</p>);

/** Großansicht einer Karte: großes Bild, Texte, Werte, Bestand pro Sprache mit +/−. */
export function CardDetail({ game, cardKey, onClose, onChanged, deckId }: { game: Game; cardKey: string | null; onClose: () => void; onChanged?: () => void; deckId?: number }) {
  const { toast, fail } = useApp();
  const [d, setD] = useState<Detail | null>(null), [err, setErr] = useState("");
  const saving = useRef(false); // Doppelklick auf „eine weniger“ nahm sonst zwei weg
  const [lang, setLang] = useState<"DE" | "EN">(cardLang);
  const want = useRef(""); // langsame Antwort zur vorigen Karte nicht mehr anzeigen
  const load = (k: string) => api<Detail>(`/api/card?game=${game}&key=${encodeURIComponent(k)}`).then(x => { if (want.current === game + k) { setD(x); setErr(""); } }).catch(e => { if (want.current === game + k) setErr(errText(e)); });
  useEffect(() => { setD(null); setErr(""); want.current = game + (cardKey ?? ""); if (cardKey) load(cardKey); }, [cardKey, game]); // eslint-disable-line react-hooks/exhaustive-deps
  const ref = useModal(!!cardKey, onClose);

  const change = async (l: string, delta: number) => {
    if (saving.current || (delta < 0 && !d!.langs[l])) return;
    saving.current = true;
    try {
      await api("/api/collection", { method: "POST", body: { game, key: d!.key, lang: l, delta } });
      await load(d!.key); onChanged?.();
    } catch (e) { fail(e); } finally { saving.current = false; }
  };
  const post = async (path: string, body: object, msg: string) => {
    try { await api(path, { method: "POST", body: { game, key: d!.key, ...body } }); await load(d!.key); onChanged?.(); toast(msg); rescue(); }
    catch (e) { fail(e); }
  };
  const x = d?.details ?? {};
  const hasDe = !!x.de_text;
  const text = game === "mtg" ? String((lang === "DE" && hasDe ? x.de_text : x.text) ?? "") : "";
  const type = game === "mtg" ? String((lang === "DE" && hasDe && x.de_type ? x.de_type : x.type) ?? "") : "";
  const langs = game === "dcg" ? ["EN"] : ["DE", "EN"];
  const total = Object.values(d?.langs ?? {}).reduce((a, b) => a + b, 0);

  return (
    <AnimatePresence>
      {cardKey && (
        <motion.div className="scrim" onMouseDown={e => e.target === e.currentTarget && onClose()}
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: .18 }}>
          <motion.div ref={ref} tabIndex={-1} className="detail" role="dialog" aria-modal="true" aria-label={d?.name ?? t("Karte", "Card")}
            style={{ "--pc": pixelPaint(d?.colors ?? []).glow } as React.CSSProperties}
            initial={{ opacity: 0, y: 20, scale: .96 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 10, scale: .98 }} transition={{ duration: .3, ease: EASE }}>
            <button className="btn icon-only detail-close" onClick={onClose} aria-label={t("Schließen", "Close")}><Icon name="x" /></button>
            {err ? <div className="detail-loading"><Failed msg={err} /></div> : !d ? <div className="detail-loading" aria-busy="true" /> : <>
              <div className="detail-art">
                <motion.div initial={{ rotateY: -25, opacity: 0 }} animate={{ rotateY: 0, opacity: 1 }} transition={{ duration: .5, ease: EASE }}>
                  <Pocket card={d} />
                </motion.div>
              </div>
              <div className="detail-info">
                <div className="detail-head">
                  <h2>{d.name}</h2>
                  {game === "mtg" && x.mana ? <div className="cost">{symbols(String(x.mana))}</div> : null}
                </div>
                {d.de && d.de !== d.name && <div className="detail-de">{d.de}</div>}
                <div className="detail-price"><b>{d.price ? `${t("ab", "from")} ${eur(d.price)}` : t("Kein Preis", "No price")}</b><span>{t("Cardmarket, 30-Tage-Durchschnitt, günstigster Druck, alle Sprachen", "Cardmarket, 30-day average, cheapest printing, all languages")}</span></div>
                {game === "dcg" && <div className="detail-de">{d.number}{x.rarity ? `, ${x.rarity}` : ""}</div>}

                {game === "mtg" ? <>
                  <div className="detail-type">
                    <span lang={lang === "DE" && hasDe && x.de_type ? "de" : "en"}>{type}</span>
                    {hasDe && <Tabs id="detail-lang" label={t("Sprache des Kartentexts", "Language of the card text")} value={lang} onChange={setLang} options={[{ value: "DE", label: t("Deutsch", "German") }, { value: "EN", label: t("Englisch", "English") }]} />}
                  </div>
                  <div className="detail-text" lang={lang === "DE" && hasDe ? "de" : text ? "en" : undefined}>{text ? paragraphs(text, symbols) : <p className="muted">{t("Kein Kartentext", "No card text")}</p>}</div>
                  {x.pt ? <div className="stats"><span><b>{String(x.pt)}</b></span></div> : null}
                </> : <>
                  <div className="stats">
                    {x.type && <span>{t("Typ", "Type")} <b>{String(x.type)}</b></span>}
                    <span>{t("Farbe", "Color")} <b>{d.colors.length ? d.colors.map(c => colorLabel([c], "dcg")).join(", ") : t("ohne", "none")}</b></span>
                    {x.level != null && <span>{t("Stufe", "Level")} <b>{String(x.level)}</b></span>}
                    {x.cost != null && <span>{t("Kosten", "Cost")} <b>{String(x.cost)}</b></span>}
                    {x.dp != null && <span>DP <b>{String(x.dp)}</b></span>}
                    {x.form && x.form !== "None" && <span>Form <b>{String(x.form)}</b></span>}
                    {x.attribute && <span>{t("Attribut", "Attribute")} <b>{String(x.attribute)}</b></span>}
                    {x.trait && <span>{t("Merkmal", "Trait")} <b>{String(x.trait)}</b></span>}
                  </div>
                  {x.digivolve && <div className="detail-text"><h3>{t("Digitieren", "Digivolve")}</h3><div lang="en">{paragraphs(String(x.digivolve), keywords)}</div></div>}
                  {x.effect && <div className="detail-text"><h3>{t("Effekt", "Effect")}</h3><div lang="en">{paragraphs(String(x.effect), keywords)}</div></div>}
                  {x.inherited && <div className="detail-text"><h3>{t("Vererbter Effekt", "Inherited effect")}</h3><div lang="en">{paragraphs(String(x.inherited), keywords)}</div></div>}
                  {!x.effect && !x.inherited && !x.digivolve && <div className="detail-text"><p className="muted">{t("Kein Kartentext", "No card text")}</p></div>}
                </>}

                <div className="owned">
                  <h3 tabIndex={-1}>{t("In deiner Sammlung", "In your collection")} <span className="n">{total ? nCards(total) : t("noch keine", "none yet")}</span></h3>
                  {langs.map(l => (
                    <div className="owned-row" key={l}>
                      <span>{l === "DE" ? t("Deutsch", "German") : t("Englisch", "English")}</span>
                      <button className="btn" onClick={() => change(l, -1)} aria-disabled={!d.langs[l]} aria-label={l === "DE" ? t("Eine deutsche weniger", "One German less") : t("Eine englische weniger", "One English less")}>−</button>
                      <b className="num" role="status">{d.langs[l] ?? 0}</b>
                      <button className="btn" onClick={() => change(l, 1)} aria-label={l === "DE" ? t("Eine deutsche mehr", "One German more") : t("Eine englische mehr", "One English more")}>+</button>
                    </div>
                  ))}
                  {game === "mtg" && total > 0 && <Prints key={"p" + d.key} card={d} onDone={async () => { await load(d.key); onChanged?.(); }} />}
                  {total > 0 && <label className="line"><span>{t("Lagerort", "Storage place")}</span>
                    <input key={d.key + d.place} className="field" defaultValue={d.place} maxLength={40} placeholder={t("z. B. Box 2", "e.g. Box 2")}
                      onKeyDown={e => e.key === "Enter" && e.currentTarget.blur()} onBlur={e => e.target.value.trim() !== d.place && post("/api/place", { place: e.target.value }, t("Lagerort gespeichert", "Storage place saved"))} /></label>}
                  {d.decks.length > 0 && <div className="line"><span>{t("Steckt in", "Used in")}</span><b className="plain">{d.decks.map(k => `${k.name} (${k.qty})`).join(", ")}</b></div>}
                  <Wish key={d.key + (d.wish?.target ?? "")} wish={d.wish} save={(on, target) => post("/api/wishes", { on, target }, on ? t("Auf der Wunschliste", "On your wish list") : t("Von der Wunschliste genommen", "Removed from your wish list"))} />
                </div>
                {deckId !== undefined && <Replace key={d.key} game={game} card={d} deckId={deckId} />}
              </div>
            </>}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

/** Edition und Foil der eigenen Exemplare; was nicht zugeordnet ist, zählt mit dem günstigsten Preis. */
function Prints({ card, onDone }: { card: Detail; onDone: () => Promise<void> }) {
  const { fail } = useApp();
  const saving = useRef(false);
  const open = (l: string) => (card.langs[l] ?? 0) - card.prints.filter(p => p.lang === l).reduce((s, p) => s + p.qty, 0);
  const free = ["DE", "EN"].filter(l => open(l) > 0), left = free.reduce((s, l) => s + open(l), 0);
  const [adding, setAdding] = useState(false), [all, setAll] = useState<(Print & { finishes: string })[]>([]);
  const [ed, setEd] = useState(""), [foil, setFoil] = useState(false), [pick, setPick] = useState("");
  const lang = free.includes(pick) ? pick : free[0], fin = all.find(p => p.ed === ed)?.finishes ?? "nf";
  useEffect(() => { if (adding && !all.length) api<typeof all>(`/api/prints?key=${encodeURIComponent(card.key)}`).then(setAll).catch(fail); }, [adding]); // eslint-disable-line react-hooks/exhaustive-deps
  const box = useRef<HTMLDivElement>(null);
  const show = (on: boolean) => { setAdding(on); requestAnimationFrame(() => box.current?.querySelector<HTMLElement>(on ? ".print-form select" : ".line .set-ed")?.focus()); };
  const choose = (v: string) => { const f = all.find(p => p.ed === v)?.finishes ?? "nf"; setEd(v); setFoil(x => f === "f" || (f !== "n" && x)); };
  const send = async (body: object) => {
    if (saving.current) return false;
    saving.current = true;
    try { await api("/api/prints", { method: "POST", body: { key: card.key, ...body } }); await onDone(); rescue(); return true; }
    catch (e) { fail(e); return false; } finally { saving.current = false; }
  };
  return (
    <div className="prints" ref={box}>
      {card.prints.map(p => (
        <div className="line" key={p.lang + p.ed + p.foil}><b className="plain grow">{p.qty}× {printLabel(p)}{p.foil && ", Foil"}, {p.lang}</b><span className="num">{eur(p.price)}</span>
          <button className="btn ghost icon-only" onClick={() => send({ lang: p.lang, ed: p.ed, foil: p.foil, delta: -1 })} aria-label={t(`Edition ${printLabel(p)} bei einem Exemplar entfernen`, `Remove edition ${printLabel(p)} from one copy`)}><Icon name="x" /></button></div>
      ))}
      {left > 0 && !adding && <div className="line"><span>{t("Edition offen", "Edition open")}</span><b className="plain grow">{left}×</b><button className="btn set-ed" onClick={() => show(true)}>{t("Eintragen", "Set edition")}</button></div>}
      {left > 0 && adding && <div className="print-form">
        {free.length > 1 && <Select label={t("Sprache", "Language")} value={lang} onChange={setPick} options={[["DE", t("Deutsch", "German")], ["EN", t("Englisch", "English")]]} />}
        <Select label="Edition" value={ed} onChange={choose} options={[["", t("Unbekannt", "Unknown")], ...all.map(p => [p.ed, printLabel(p)] as [string, string])]} />
        <label className="tick"><input type="checkbox" checked={foil} disabled={fin !== "nf"} onChange={e => setFoil(e.target.checked)} />Foil</label>
        <button className="btn primary" disabled={!ed && !foil} onClick={async () => { if (await send({ lang, ed, foil, delta: 1 })) { setEd(""); setFoil(false); show(false); rescue(); } }}>{t("Speichern", "Save")}</button>
        <button className="btn ghost" onClick={() => show(false)}>{t("Abbrechen", "Cancel")}</button>
      </div>}
    </div>
  );
}

function Wish({ wish, save }: { wish: Detail["wish"]; save: (on: boolean, target: number | null) => void }) {
  const [v, setV] = useState(wish?.target ? String(wish.target).replace(".", ",") : "");
  const target = v.trim() ? Number(v.replace(",", ".")) : null;
  return (
    <div className="line">
      <span>{t("Wunschpreis", "Target price")}</span>
      <input className="field" inputMode="decimal" value={v} onChange={e => setV(e.target.value)} placeholder={t("ohne", "none")} aria-label={t("Wunschpreis in Euro", "Target price in euros")} />
      <button className="btn" disabled={target !== null && !(target > 0)} onClick={() => save(true, target)}><Icon name="heart" />{wish ? t("Ändern", "Change") : t("Wünschen", "Wish")}</button>
      {wish && <button className="btn ghost icon-only" onClick={() => save(false, null)} aria-label={t("Von der Wunschliste nehmen", "Remove from wish list")}><Icon name="x" /></button>}
    </div>
  );
}

/** Ähnliche Karten aus der eigenen Sammlung, falls diese fehlt. */
function Replace({ game, card, deckId }: { game: Game; card: Card; deckId: number }) {
  const [res, setRes] = useState<Similar[] | null>(null);
  const { fail } = useApp();
  const head = useRef<HTMLHeadingElement>(null);
  useEffect(() => { if (res) head.current?.focus({ preventScroll: true }); }, [res]);
  if (!res) return <button className="btn" style={{ alignSelf: "start" }} onClick={() => api<Similar[]>(`/api/similar?game=${game}&key=${encodeURIComponent(card.key)}&deck_id=${deckId}`).then(setRes).catch(fail)}><Icon name="swap" />{t("Ersatz aus meiner Sammlung suchen", "Find a replacement in my collection")}</button>;
  return (
    <div className="detail-text">
      <h3 ref={head} tabIndex={-1}>{t("Ähnliche Karten, die du hast", "Similar cards you own")}</h3>
      {res.length ? <div className="results">{res.map(c => (
        <div key={c.key}><Pocket card={c} /><div className="cap">{c.have}× {shown(c)}</div>{c.elsewhere.length > 0 && <div className="cap">{t("in", "in")} {c.elsewhere.map(e => e.name).join(", ")}</div>}</div>))}</div>
        : <p className="muted">{t("Nichts Passendes gefunden", "Nothing suitable found")}</p>}
    </div>
  );
}
