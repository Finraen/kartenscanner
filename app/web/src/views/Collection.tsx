import { useEffect, useMemo, useRef, useState } from "react";
import { api, colorLabel, errText, eur, pixelPaint, shown, typeLabel, type CollectionItem } from "../api";
import { go, store, useApp, useData } from "../state";
import { cardLang, locale, nCards, t } from "../i18n";
import { CardDetail } from "../components/CardDetail";
import { CardPicker } from "../components/CardPicker";
import { Cabinet, CardGrid, CountUp, Dialog, Failed, Icon, Lines, Loading, Menu, Openable, pickFile, Pocket, Qty, Select, Tabs } from "../components/ui";
import { HistoryPanel, TradePanel, WishPanel } from "./Extras";

type Lang = "all" | "DE" | "EN";
type Section = "karten" | "wuensche" | "tausch" | "wert";
const NO_FILTER = { type: "", cmc: "", price: "", place: "", set: "", dup: "", sort: "name" };
const PRICES: Record<string, [number, number]> = { a: [0, 1], b: [1, 5], c: [5, 20], d: [20, Infinity] };
const count = (i: CollectionItem) => Object.values(i.langs).reduce((a, b) => a + b, 0);

export function CollectionView({ section }: { section?: string }) {
  const { game, toast, fail } = useApp();
  const sec: Section = section === "wuensche" || section === "tausch" || section === "wert" ? section : "karten";
  const [q, setQ] = useState("");
  const [lang, setLang] = useState<Lang>((store.get("langFilter") as Lang) || "all");
  const [f, setF] = useState(NO_FILTER), [more, setMore] = useState(false), [inText, setInText] = useState(false);
  const [adding, setAdding] = useState(false), [importing, setImporting] = useState(false);
  const [open, setOpen] = useState<string | null>(null); // Karte in der Großansicht
  const { data, error, reload } = useData<{ items: CollectionItem[]; total: number; value: number; prices_date: string | null }>(`/api/collection?game=${game}${inText ? "&text=true" : ""}`, [game]);

  const items = useMemo(() => {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    const list = (data?.items ?? []).filter(i => {
      const hay = `${i.name} ${i.de ?? ""} ${i.number ?? ""} ${(inText && i.text) || ""}`.toLowerCase(), p = i.price ?? 0, r = PRICES[f.price];
      return words.every(w => hay.includes(w)) && (lang === "all" || game === "dcg" || i.langs[lang]) && (!f.type || i.type === f.type)
        && (!f.cmc || (f.cmc === "7" ? (i.cmc ?? -1) >= 7 : i.cmc === Number(f.cmc) && i.type !== "Land")) && (!r || (p >= r[0] && p < r[1])) && (!f.place || i.place === f.place) && (!f.dup || count(i) > 1)
        && (!f.set || (f.set === "open" ? i.prints.filter(p => p.ed).reduce((s, p) => s + p.qty, 0) < count(i) : f.set === "foil" ? i.prints.some(p => p.foil) : i.prints.some(p => p.set === f.set)));
    });
    if (f.sort === "price") list.sort((a, b) => (b.price ?? 0) - (a.price ?? 0));
    if (f.sort === "count") list.sort((a, b) => count(b) - count(a));
    return list;
  }, [data, q, inText, lang, f, game]);

  if (error) return <Failed msg={error} />;
  if (!data) return <Loading />;
  const post = (path: string, body: object) => api(path, { method: "POST", body: { game, ...body } });
  const change = async (key: string, l: string, delta: number) => {
    try { await post("/api/collection", { key, lang: l, delta }); reload(); return true; } catch (e) { fail(e); return false; }
  };
  /** Zurückholen mit allem, was beim Entfernen verloren ging: Edition, Foil und Lagerort. */
  const giveBack = async (i: CollectionItem, l: string) => {
    try {
      await post("/api/collection", { key: i.key, lang: l, delta: 1 });
      const now = (await api<{ prints: CollectionItem["prints"]; place: string }>(`/api/card?game=${game}&key=${encodeURIComponent(i.key)}`));
      const lost = i.prints.find(p => p.lang === l && p.qty > (now.prints.find(x => x.lang === l && x.ed === p.ed && x.foil === p.foil)?.qty ?? 0));
      if (lost) await post("/api/prints", { key: i.key, lang: l, ed: lost.ed, foil: lost.foil, delta: 1 });
      if (i.place && !now.place) await post("/api/place", { key: i.key, place: i.place });
    } catch (e) { fail(e); }
    reload();
  };
  const less = async (i: CollectionItem, l: string) => { if (await change(i.key, l, -1)) toast(`${shown(i)}: ${t("eine entfernt", "one removed")}`, () => giveBack(i, l)); };
  // Farbverteilung fürs LCD: Balken je Kartenfarbe
  const byColor = new Map<string, { n: number; colors: string[] }>();
  for (const i of data.items) {
    const l = colorLabel(i.colors, game), e = byColor.get(l) ?? { n: 0, colors: i.colors };
    e.n += count(i); byColor.set(l, e);
  }
  const maxN = Math.max(1, ...[...byColor.values()].map(e => e.n));
  const types = [...new Set(data.items.map(i => i.type))].filter(Boolean).sort(), sets = [...new Set(data.items.flatMap(i => i.prints.map(p => p.set)))].filter(Boolean).sort(), places = [...new Set(data.items.map(i => i.place))].filter(Boolean).sort();
  const active = Object.entries(f).filter(([k, v]) => k !== "sort" && v).length;
  const set = (k: keyof typeof NO_FILTER) => (v: string) => setF(o => ({ ...o, [k]: v }));

  return (
    <div className="split">
      <Cabinet label={t("Sammlung", "Collection")} title={t("Sammlung", "Collection")} sub={data.prices_date ? `${t("Preise: Cardmarket, 30-Tage-Schnitt, Stand", "Prices: Cardmarket, 30-day average, as of")} ${new Date(data.prices_date).toLocaleDateString(locale)}` : `${game === "mtg" ? "Magic" : "Digimon"}, ${t("Deutsch und Englisch zusammen", "German and English combined")}`}
        actions={<Menu items={[
          { label: t("Als Tabelle speichern (CSV)", "Save as table (CSV)"), icon: "down", onSelect: () => { location.href = `/api/export?game=${game}&fmt=csv`; } },
          { label: t("Als Text speichern", "Save as text"), icon: "down", onSelect: () => { location.href = `/api/export?game=${game}&fmt=txt`; } },
          { label: t("Karten einlesen", "Import cards"), icon: "up", onSelect: () => setImporting(true) },
        ]} />}
        screen={<>
          <div className="big"><CountUp value={data.total} /><small> {t("Karten", "cards")}</small></div>
          <div className="lbl">{data.items.length} {t("verschiedene, Wert", "different, value")} {eur(data.value)}</div>
          <div style={{ display: "grid", gap: 8, marginTop: 14 }}>
            {[...byColor].sort((a, b) => b[1].n - a[1].n).slice(0, 8).map(([label, e], i) => (
              <div key={label} style={{ display: "grid", gridTemplateColumns: "84px 1fr 40px", gap: 8, alignItems: "center", font: "400 19px/1 var(--pixel)", color: "var(--ink-2)" }}>
                <span>{label}</span>
                <span className="bar-fill" style={{ height: 10, borderRadius: 2, background: pixelPaint(e.colors).bg, width: `${(e.n / maxN) * 100}%`, boxShadow: `0 0 6px ${pixelPaint(e.colors).glow}`, animationDelay: `${150 + i * 70}ms` }} />
                <span style={{ textAlign: "right" }} className="num">{e.n}</span>
              </div>
            ))}
          </div>
        </>}
        controls={<button className="key" onClick={() => setAdding(true)}><Icon name="plus" />{t("Karte hinzufügen", "Add card")}</button>} />
      <section className="panel">
        <Tabs id="coll-section" label={t("Bereich der Sammlung", "Collection section")} value={sec} onChange={v => go(v === "karten" ? "#/sammlung" : `#/sammlung/${v}`)} options={[
          { value: "karten", label: t("Karten", "Cards") }, { value: "wuensche", label: t("Wunschliste", "Wish list") }, { value: "tausch", label: t("Tauschen", "Trade") }, { value: "wert", label: t("Wertverlauf", "Value over time") }]} />
        {sec === "wuensche" ? <WishPanel onOpen={setOpen} /> : sec === "tausch" ? <TradePanel onOpen={setOpen} /> : sec === "wert" ? <HistoryPanel onOpen={setOpen} /> : <>
          <div className="bar">
            <label className="search wide"><Icon name="search" /><input className="field" placeholder={inText ? t("Name oder Kartentext", "Name or card text") : t("Suchen", "Search")} value={q} onChange={e => setQ(e.target.value)} aria-label={t("In der Sammlung suchen", "Search the collection")} /></label>
            {game === "mtg" && <Tabs id="lang" label={t("Sprache der Karten", "Card language")} value={lang} onChange={v => { setLang(v); store.set("langFilter", v); }}
              options={[{ value: "all", label: t("Alle", "All") }, { value: "DE", label: t("Deutsch", "German") }, { value: "EN", label: t("Englisch", "English") }]} />}
            <button className="btn" aria-expanded={more} onClick={() => setMore(m => !m)}><Icon name="filter" />{t("Filter", "Filters")}{active > 0 && ` (${active})`}</button>
          </div>
          {more && <div className="filters">
            <Select label={t("Typ", "Type")} value={f.type} onChange={set("type")} options={[["", t("Alle", "All")], ...types.map(x => [x, typeLabel(x)] as [string, string])]} />
            <Select label={game === "mtg" ? t("Manawert", "Mana value") : t("Spielkosten", "Play cost")} value={f.cmc} onChange={set("cmc")} options={[["", t("Alle", "All")], ...["0", "1", "2", "3", "4", "5", "6"].map(x => [x, x] as [string, string]), ["7", t("7 und mehr", "7 and more")]]} />
            <Select label={t("Preis", "Price")} value={f.price} onChange={set("price")} options={[["", t("Alle", "All")], ["a", t("unter 1 €", "below €1")], ["b", t("1 bis 5 €", "€1 to €5")], ["c", t("5 bis 20 €", "€5 to €20")], ["d", t("über 20 €", "above €20")]]} />
            {game === "mtg" && <Select label="Edition" value={f.set} onChange={set("set")} options={[["", t("Alle", "All")], ["open", t("Edition offen", "Edition open")], ["foil", t("Nur Foil", "Foil only")], ...sets.map(x => [x, x] as [string, string])]} />}
            <Select label={t("Lagerort", "Storage place")} value={f.place} onChange={set("place")} options={[["", t("Alle", "All")], ...places.map(x => [x, x] as [string, string])]} />
            <Select label={t("Anzahl", "Count")} value={f.dup} onChange={set("dup")} options={[["", t("Alle", "All")], ["1", t("Nur mehrfache", "Duplicates only")]]} />
            <Select label={t("Reihenfolge", "Order")} value={f.sort} onChange={set("sort")} options={[["name", t("Name", "Name")], ["price", t("Preis", "Price")], ["count", t("Anzahl", "Count")]]} />
            <label className="tick"><input type="checkbox" checked={inText} onChange={e => setInText(e.target.checked)} />{t("Auch im Kartentext suchen", "Search card text too")}</label>
            {active > 0 && <button className="btn ghost" onClick={() => setF(NO_FILTER)}>{t("Filter löschen", "Clear filters")}</button>}
          </div>}
          <div className={q || active > 0 ? "small-note" : "sr"} role="status">{nCards(items.reduce((s, i) => s + count(i), 0))}, {items.length} {t("verschiedene", "different")}</div>
          {items.length ? (
            <CardGrid items={items} render={i => {
              const have = Object.entries(i.langs).filter(([, v]) => v), l = have.length === 1 ? have[0][0] : ""; // in zwei Sprachen: in der Großansicht wählen
              return (
                <Openable label={`${count(i)}× ${shown(i)}${i.price ? `, ${eur(i.price)}` : ""}`} onOpen={() => setOpen(i.key)}>
                  <Pocket card={i} showPrice qty={<Qty need={count(i)} />}>
                    <div className="tools">
                      {l && <button onClick={e => { e.stopPropagation(); less(i, l); }} aria-label={`${i.name}: ${t("eine weniger", "one less")}`}>−</button>}
                      <span>{have.map(([k, v]) => `${v} ${k}`).join("  ")}</span>
                      {l && <button onClick={e => { e.stopPropagation(); change(i.key, l, 1); }} aria-label={`${i.name}: ${t("eine mehr", "one more")}`}>+</button>}
                    </div>
                  </Pocket>
                  <div className="cap2">{shown(i)}{i.place && <small>{i.place}</small>}</div>
                </Openable>
              );
            }} />
          ) : (
            <div className="empty-state"><div className="pocket placeholder" /><h2>{data.items.length ? t("Nichts gefunden", "Nothing found") : t("Deine Sammlung ist noch leer", "Your collection is still empty")}</h2>
              {!data.items.length ? t("Scanne Karten mit dem Handy oder füge sie von Hand hinzu", "Scan cards with your phone or add them by hand")
                : active > 0 || lang !== "all" ? t("Vielleicht blendet ein Filter die Karte aus.", "A filter may be hiding the card.") : t("Diese Karte ist nicht in deiner Sammlung.", "This card is not in your collection.")}
              {data.items.length > 0 && <div className="actions">{(active > 0 || lang !== "all") && <button className="btn" onClick={() => { setF(NO_FILTER); setLang("all"); store.set("langFilter", "all"); }}>{t("Filter löschen", "Clear filters")}</button>}
                <button className="btn" onClick={() => setAdding(true)}><Icon name="plus" />{t("Karte hinzufügen", "Add card")}</button></div>}</div>
          )}
        </>}
      </section>
      <CardDetail game={game} cardKey={open} onClose={() => setOpen(null)} onChanged={reload} />
      <CardPicker open={adding} onClose={() => setAdding(false)} title={t("Karte hinzufügen", "Add card")} game={game} askLang onPick={async (c, l) => {
        if (await change(c.key, l, 1)) toast(`${shown(c, l === "DE")} ${t("hinzugefügt", "added")}`);
      }} />
      <ImportDialog open={importing} onClose={() => setImporting(false)} onDone={reload} />
    </div>
  );
}

function ImportDialog({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const { game, toast, fail } = useApp();
  const [text, setText] = useState(""), [lang, setLang] = useState<"DE" | "EN">(cardLang), [replace, setReplace] = useState("add"), [err, setErr] = useState(""), [unknown, setUnknown] = useState<string[]>([]), [busy, setBusy] = useState(false), saving = useRef(false);
  useEffect(() => { if (open) { setErr(""); setUnknown([]); setReplace("add"); } }, [open]);
  const submit = async () => {
    if (saving.current) return; // Doppelklick zählte die Liste zweimal dazu
    saving.current = true; setBusy(true);
    try {
      const r = await api<{ added: number; unknown: string[]; unknown_total: number }>("/api/import", { method: "POST", body: { game, text, lang, replace: replace === "replace" } });
      onDone(); toast(`${nCards(r.added)} ${t("eingelesen", "imported")}`);
      if (r.unknown_total) { setUnknown(r.unknown); setText(""); setErr(t(`${r.unknown_total} Zeilen nicht erkannt:`, `${r.unknown_total} lines not recognized:`)); } else { setText(""); onClose(); }
    } catch (e) { setErr(errText(e)); } finally { saving.current = false; setBusy(false); }
  };
  return (
    <Dialog open={open} onClose={onClose} label={t("Karten einlesen", "Import cards")}>
      <h2>{t("Karten einlesen", "Import cards")}</h2>
      <p>{t("CSV-Datei aus Moxfield, Archidekt, ManaBox oder dieser App, oder eine einfache Liste. Vorher legt die App eine Sicherung an.", "A CSV file from Moxfield, Archidekt, ManaBox or this app, or a simple list. The app makes a backup first.")}</p>
      <div className="bar">
        <button className="btn" onClick={() => pickFile(".csv,.txt").then(x => x !== null && setText(x)).catch(fail)}><Icon name="up" />{t("Datei wählen", "Choose file")}</button>
        {game === "mtg" && <Select label={t("Sprache, wenn keine dabeisteht", "Language if none is given")} value={lang} onChange={setLang} options={[["DE", t("Deutsch", "German")], ["EN", t("Englisch", "English")]]} />}
      </div>
      <textarea className="field" style={{ minHeight: 160 }} value={text} onChange={e => setText(e.target.value)} aria-label={t("Kartenliste", "Card list")} placeholder={"Count,Name,Language\n4,Lightning Bolt,English\n\n4 Lightning Bolt"} />
      <Tabs id="import-mode" label={t("Was mit den vorhandenen Karten geschieht", "What happens to existing cards")} value={replace} onChange={setReplace} options={[{ value: "add", label: t("Zur Sammlung dazuzählen", "Add to collection") }, { value: "replace", label: t("Sammlung ersetzen", "Replace collection") }]} />
      {err && <div className="err" role="alert">{err}</div>}
      {unknown.length > 0 && <Lines className="lines">{unknown.join("\n")}</Lines>}
      <div className="actions"><button className="btn ghost" onClick={onClose}>{unknown.length ? t("Fertig", "Done") : t("Abbrechen", "Cancel")}</button><button className="btn primary" onClick={submit} disabled={!text.trim() || busy}>{busy ? t("Moment …", "One moment …") : t("Einlesen", "Import")}</button></div>
    </Dialog>
  );
}
