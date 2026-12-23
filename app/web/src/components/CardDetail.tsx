import { Fragment, useEffect, useState, type ReactNode } from "react";
import { AnimatePresence, motion } from "motion/react";
import { api, colorLabel, eur, pixelPaint, type Card, type Game } from "../api";
import { useApp } from "../state";
import { cardLang, nCards, t } from "../i18n";
import { EASE, Icon, Pocket, Tabs } from "./ui";

type Detail = Card & { game: Game; langs: Record<string, number>; details: Record<string, string | number | null> };

/** Manakosten und Symbole im Text: {R} -> farbiger Kreis, {2} -> graue Zahl, {T} -> Tap-Pfeil. */
function symbols(text: string): ReactNode[] {
  return text.split(/(\{[^}]+\})/g).map((part, i) => {
    const m = part.match(/^\{([^}]+)\}$/);
    if (!m) return <Fragment key={i}>{part}</Fragment>;
    const s = m[1].toUpperCase(), c = { W: "w", U: "u", B: "b", R: "r", G: "g" }[s[0]] ?? "c";
    return <span key={i} className={`mana ${/^[WUBRG]$/.test(s) ? c : "c"}`} aria-label={s}>{s === "T" ? "↷" : s.length > 2 ? s[0] : s}</span>;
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
export function CardDetail({ game, cardKey, onClose, onChanged }: { game: Game; cardKey: string | null; onClose: () => void; onChanged?: () => void }) {
  const { toast } = useApp();
  const [d, setD] = useState<Detail | null>(null);
  const [lang, setLang] = useState<"DE" | "EN">(cardLang);
  const load = (k: string) => api<Detail>(`/api/card?game=${game}&key=${encodeURIComponent(k)}`).then(setD).catch(e => toast(e.message));
  useEffect(() => { setD(null); if (cardKey) load(cardKey); }, [cardKey, game]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!cardKey) return;
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    addEventListener("keydown", k); return () => removeEventListener("keydown", k);
  }, [cardKey, onClose]);

  const change = async (l: string, delta: number) => {
    try {
      await api("/api/collection", { method: "POST", body: { game, key: d!.key, lang: l, delta } });
      await load(d!.key); onChanged?.();
    } catch (e) { toast((e as Error).message); }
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
          <motion.div className="detail" role="dialog" aria-modal="true" aria-label={d?.name ?? t("Karte", "Card")}
            style={{ "--pc": pixelPaint(d?.colors ?? []).glow } as React.CSSProperties}
            initial={{ opacity: 0, y: 20, scale: .96 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 10, scale: .98 }} transition={{ duration: .3, ease: EASE }}>
            <button className="btn ghost detail-close" onClick={onClose} aria-label={t("Schließen", "Close")}><Icon name="x" /></button>
            {!d ? <div className="detail-loading" aria-busy="true" /> : <>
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
                    <span>{type}</span>
                    {hasDe && <Tabs id="detail-lang" value={lang} onChange={setLang} options={[{ value: "DE", label: t("Deutsch", "German") }, { value: "EN", label: t("Englisch", "English") }]} />}
                  </div>
                  <div className="detail-text">{text ? paragraphs(text, symbols) : <p className="muted">{t("Kein Kartentext", "No card text")}</p>}</div>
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
                    {x.trait && <span>{t("Typ", "Trait")} <b>{String(x.trait)}</b></span>}
                  </div>
                  {x.digivolve && <div className="detail-text"><h3>{t("Digitieren", "Digivolve")}</h3>{paragraphs(String(x.digivolve), keywords)}</div>}
                  {x.effect && <div className="detail-text"><h3>{t("Effekt", "Effect")}</h3>{paragraphs(String(x.effect), keywords)}</div>}
                  {x.inherited && <div className="detail-text"><h3>{t("Vererbter Effekt", "Inherited effect")}</h3>{paragraphs(String(x.inherited), keywords)}</div>}
                  {!x.effect && !x.inherited && !x.digivolve && <div className="detail-text"><p className="muted">{t("Kein Kartentext", "No card text")}</p></div>}
                </>}

                <div className="owned">
                  <h3>{t("In deiner Sammlung", "In your collection")} <span className="n">{total ? nCards(total) : t("noch keine", "none yet")}</span></h3>
                  {langs.map(l => (
                    <div className="owned-row" key={l}>
                      <span>{l === "DE" ? t("Deutsch", "German") : t("Englisch", "English")}</span>
                      <button className="btn" onClick={() => change(l, -1)} disabled={!d.langs[l]} aria-label={t(`Eine ${l} weniger`, `One ${l} less`)}>−</button>
                      <b className="num">{d.langs[l] ?? 0}</b>
                      <button className="btn primary" onClick={() => change(l, 1)} aria-label={t(`Eine ${l} mehr`, `One ${l} more`)}>+</button>
                    </div>
                  ))}
                </div>
              </div>
            </>}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
