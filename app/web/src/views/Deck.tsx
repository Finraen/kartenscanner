import { useEffect, useMemo, useRef, useState } from "react";
import { api, eur, shown, type Deck, type DeckCard, type DeckSummary } from "../api";
import { go, store, useApp, useData } from "../state";
import { nCards, t } from "../i18n";
import { CardDetail } from "../components/CardDetail";
import { CardPicker } from "../components/CardPicker";
import { CheckPanel, EditDialog, HandPanel, saveDeckImage, StatsPanel } from "./DeckTools";
import { Cabinet, CardGrid, CopyKey, CountUp, copyText, deckTint, Dialog, Drawer, Failed, Icon, Legend, Lines, Loading, Menu, Openable, PixelMap, Pocket, Qty, Select, Tabs, useNotice } from "../components/ui";

type Sort = "deck" | "name" | "price" | "cost";
const SORT: Record<Exclude<Sort, "deck">, (a: DeckCard, b: DeckCard) => number> = { name: (a, b) => shown(a).localeCompare(shown(b)), price: (a, b) => (b.price ?? 0) - (a.price ?? 0), cost: (a, b) => (a.cmc ?? 99) - (b.cmc ?? 99) };
type Filter = "all" | "miss" | "have";
type Row = DeckCard & { got: number };
type Section = "karten" | "pruefen" | "auswertung" | "hand";

export function DeckView({ id }: { id: string }) {
  const { game, setGame, toast, fail, ask } = useApp();
  const { data: d, error, reload, setData } = useData<Deck>(`/api/decks/${id}`);
  const [sec, setSec] = useState<Section>("karten");
  const [dialog, setDialog] = useState<"edit" | "add" | null>(null), [editing, setEditing] = useState(false);
  const [filter, setFilter] = useState<Filter>((store.get("deckFilter") as Filter) || "all");
  const [drawer, setDrawer] = useState<{ text: string; total: number; cards: number; cost: number; copied: boolean } | null>(null);
  const [cmp, setCmp] = useState(false);
  const [q, setQ] = useState(""), [sort, setSort] = useState<Sort>("deck");
  const [hot, setHot] = useState<string | null>(null); // Karte unter der Maus – ihr Pixel springt im LCD auf
  const [open, setOpen] = useState<string | null>(null);
  const saving = useRef(false); // Doppelklick: die zweite Menge wäre noch von der alten Zahl gerechnet
  const [notice, flash] = useNotice();

  const rows = useMemo<Row[]>(() => {
    if (!d) return [];
    // Besitz pro Karte nur einmal anrechnen: Haupt- und Sideboard teilen sich die Sammlung
    const left: Record<string, number> = {};
    return d.cards.map(c => { left[c.key] ??= c.have; const got = Math.min(c.need, left[c.key]); left[c.key] -= got; return { ...c, got }; });
  }, [d]);
  useEffect(() => { if (d && d.game !== game) setGame(d.game); }, [d, game, setGame]);
  if (error) return <Failed msg={error} back />;
  if (!d) return <Loading />;

  const total = rows.reduce((s, c) => s + c.need, 0), owned = rows.reduce((s, c) => s + c.got, 0), missing = total - owned;
  const cells = rows.flatMap(c => Array.from({ length: c.need }, (_, i) => ({ colors: c.colors, on: i < c.got, title: c.name, key: c.key })));
  // Werte zum „ab“-Preis (günstigster Druck), Besitz wie oben nur einmal angerechnet
  const value = rows.reduce((s, c) => s + c.need * (c.price ?? 0), 0);
  const missingValue = rows.reduce((s, c) => s + (c.need - c.got) * (c.price ?? 0), 0);
  const words = q.toLowerCase().split(/\s+/).filter(Boolean);
  const keep = (c: Row) => words.every(w => `${c.name} ${c.de ?? ""} ${c.number ?? ""}`.toLowerCase().includes(w)) && (filter === "all" || (filter === "miss" ? c.got < c.need : c.got > 0));

  const copyMissing = async () => {
    const m = await api<{ text: string; total: number; cards: number; cost: number }>(`/api/decks/${id}/missing`).catch(fail);
    if (!m) return false;
    const ok = await copyText(m.text);
    if (ok) flash(t("kopiert!", "copied!"));
    setDrawer({ ...m, copied: ok });
    return ok;
  };
  const setQty = async (key: string, section: "main" | "side", qty: number) => {
    if (saving.current) return false;
    saving.current = true;
    try { setData(await api<Deck>(`/api/decks/${id}/card`, { method: "POST", body: { key, section, qty } })); return true; } catch (e) { fail(e); return false; }
    finally { saving.current = false; }
  };
  const less = async (c: Row, part: "main" | "side") => {
    if (await setQty(c.key, part, c.need - 1) && c.need === 1) toast(t(`${shown(c)} aus dem Deck genommen`, `${shown(c)} removed from the deck`), () => setQty(c.key, part, 1));
  };
  /** Steckt die Karte in anderen gebauten Decks und reicht der Rest nicht, dann sagen, wo sie ist. */
  const where = (c: Row) => {
    const used = c.elsewhere.reduce((s, e) => s + e.qty, 0);
    return c.got > 0 && used && c.have - used < c.need ? <small>{t("Steckt in", "Used in")} {c.elsewhere.map(e => e.name).join(", ")}</small> : null;
  };
  const remove = async () => {
    if (!await ask(t(`„${d.name}“ wird gelöscht. Deine Sammlung bleibt unverändert.`, `“${d.name}” will be deleted. Your collection stays unchanged.`), t("Deck löschen", "Delete deck"))) return;
    try { await api(`/api/decks/${id}`, { method: "DELETE" }); } catch (e) { fail(e); return; } toast(t(`„${d.name}“ gelöscht`, `“${d.name}” deleted`)); go("#/decks");
  };

  return (
    <div className="split">
      <Cabinet label={t("Deckstand", "Deck status")} title={d.name} tint={deckTint(rows)}
        sub={`${d.kind === "built" ? t("Gescanntes Deck", "Scanned deck") : t("Importierte Liste", "Imported list")}, ${nCards(total)}`}
        head={<a className="knob" href="#/decks" aria-label={t("Zurück zu den Decks", "Back to the decks")}><Icon name="back" /></a>}
        actions={<Menu items={[
          { label: t("Name, Format und Notizen", "Name, format and notes"), icon: "settings", onSelect: () => setDialog("edit") },
          { label: editing ? t("Ändern beenden", "Stop editing cards") : t("Karten ändern", "Edit cards"), icon: "edit", onSelect: () => { setEditing(e => !e); setSec("karten"); } },
          { label: t("Nachzählen mit dem Scanner", "Recount with the scanner"), icon: "scan", onSelect: () => go(`#/recount/${id}`) },
          { label: t("Als Bild speichern", "Save as image"), icon: "image", onSelect: () => { flash(t("Moment …", "One moment …")); saveDeckImage(d).catch(e => fail(e)); } },
          { label: t("Deck löschen", "Delete deck"), icon: "trash", danger: true, onSelect: remove }]} />}
        notice={notice}
        screen={<>
          <div className="big"><CountUp value={owned} /><small>/{total}</small></div>
          <div className="lbl">{t("Karten im Besitz", "Cards you own")}</div>
          <PixelMap cells={cells} hot={hot} />
          <Legend cards={rows} game={d.game} />
          <div className="screen-row"><span>{rows.length} {t("verschiedene", "different")}</span>{missing ? <b>{t("Fehlt", "Missing")} {missing}</b> : <span>{t("Komplett", "Complete")}</span>}</div>
          <div className="screen-row"><span>{t("Wert", "Value")} {eur(value)}</span>{missing > 0 && <b>{t("Fehlt für", "Missing:")} {eur(missingValue)}</b>}</div>
        </>}
        controls={<>
          <CopyKey label={missing ? t(`${missing} fehlende kopieren`, `Copy ${missing} missing`) : t("Nichts fehlt", "Nothing missing")} disabled={!missing} onCopy={copyMissing} />
          <button className="btn" onClick={() => setCmp(true)}><Icon name="swap" />{t("Mit anderem Deck vergleichen", "Compare with another deck")}</button>
        </>} />

      <section className="panel">
        <Tabs id="deck-section" label={t("Bereich des Decks", "Deck section")} value={sec} onChange={setSec} options={[{ value: "karten", label: t("Karten", "Cards") }, { value: "pruefen", label: t("Prüfung", "Check") }, { value: "auswertung", label: t("Auswertung", "Statistics") }, { value: "hand", label: t("Testhand", "Test hand") }]} />
        {sec === "pruefen" && <CheckPanel deck={d} onChanged={reload} />}
        {sec === "auswertung" && <StatsPanel deck={d} />}
        {sec === "hand" && <HandPanel deck={d} />}
        {sec === "karten" && <>
        {d.notes && <p className="notes">{d.notes}</p>}
        <div className="bar">
          <label className="search"><Icon name="search" /><input className="field" placeholder={t("Im Deck suchen", "Search the deck")} aria-label={t("Im Deck suchen", "Search the deck")} value={q} onChange={e => setQ(e.target.value)} /></label>
          <Tabs id="deck-filter" label={t("Welche Karten", "Which cards")} value={filter} onChange={v => { setFilter(v); store.set("deckFilter", v); }}
            options={[{ value: "all", label: <>{t("Alle", "All")}<span className="c">{total}</span></> }, { value: "miss", label: <>{t("Fehlt", "Missing")}<span className="c">{missing}</span></> }, { value: "have", label: <>{t("Vorhanden", "Owned")}<span className="c">{owned}</span></> }]} />
          <Select label={t("Reihenfolge", "Order")} value={sort} onChange={setSort} options={[["deck", t("Wie im Deck", "As in the deck")], ["name", "Name"], ["price", t("Preis", "Price")], ["cost", d.game === "mtg" ? t("Manawert", "Mana value") : t("Spielkosten", "Play cost")]]} />
          {editing && <><div className="grow" /><button className="btn" onClick={() => setDialog("add")}><Icon name="plus" />{t("Karte dazu", "Add card")}</button><button className="btn" onClick={() => setEditing(false)}><Icon name="check" />{t("Fertig", "Done")}</button></>}
        </div>
        {(["main", "side"] as const).map(part => {
          const list = rows.filter(c => c.section === part && keep(c));
          if (!list.length) return null;
          if (sort !== "deck") list.sort(SORT[sort]);
          return (
            <div className="section" key={part}>
              <div className="bar"><h2>{part === "main" ? t("Hauptdeck", "Main deck") : "Sideboard"}</h2><span className="n">{nCards(list.reduce((s, c) => s + c.need, 0))}</span></div>
              {/* Rasterschlüssel mit Bereich (Karte kann in Haupt- und Sideboard stehen), Karte selbst mit echtem Schlüssel */}
              <CardGrid items={list.map(c => ({ card: c, key: `${part}:${c.key}` }))} render={({ card: c }) =>
                <Openable label={`${shown(c)}, ${c.got} ${t("von", "of")} ${c.need} ${t("vorhanden", "owned")}${c.price ? `, ${eur(c.price)}` : ""}`} onOpen={() => setOpen(c.key)}>
                  <Pocket card={c} showPrice onHover={setHot} missing={c.got === 0 ? c.need : 0} qty={<Qty have={c.got} need={c.need} />} />
                  <div className="cap2">{shown(c)}{where(c)}</div>
                  {editing && <div className="step"><button className="btn" onClick={e => { e.stopPropagation(); less(c, part); }} aria-label={`${c.name}: ${t("eine weniger", "one less")}`}>−</button><span role="status">{c.need}</span><button className="btn" onClick={e => { e.stopPropagation(); setQty(c.key, part, c.need + 1); }} aria-label={`${c.name}: ${t("eine mehr", "one more")}`}>+</button></div>}
                </Openable>} />
            </div>
          );
        })}
        {!rows.some(keep) && <div className="empty-state"><h2>{q ? t("Nichts gefunden", "Nothing found") : filter === "miss" ? t("Dir fehlt keine Karte", "You are not missing any card") : t("Noch keine dieser Karten in der Sammlung", "None of these cards are in your collection yet")}</h2></div>}
        </>}
      </section>

      <Drawer open={!!drawer} onClose={() => setDrawer(null)} title={t("Für Cardmarket", "For Cardmarket")}>
        {drawer && <>
          <p>{drawer.copied ? t("In der Zwischenablage. ", "Copied to the clipboard. ") : ""}{nCards(drawer.total)}, {drawer.cards} {t("verschiedene, zusammen etwa", "different, about")} {eur(drawer.cost)}{t(". Bei Cardmarket in deine Wants-Liste einfügen.", " in total. Paste the list into your wants list on Cardmarket.")}</p>
          <Lines>{drawer.text}</Lines>
          <button className="btn primary" onClick={async () => { if (await copyText(drawer.text)) toast(t("Kopiert", "Copied")); else fail(new Error(t("Kopieren hat nicht geklappt. Markiere die Liste und drücke Strg+C.", "Copying did not work. Select the list and press Ctrl+C."))); }}><Icon name="copy" />{t("Nochmal kopieren", "Copy again")}</button>
        </>}
      </Drawer>
      <CardDetail game={d.game} cardKey={open} onClose={() => setOpen(null)} onChanged={reload} deckId={open && rows.some(c => c.key === open && c.got < c.need) ? d.id : undefined} />
      <EditDialog deck={d} open={dialog === "edit"} onClose={() => setDialog(null)} onSaved={reload} />
      <CardPicker open={dialog === "add"} onClose={() => setDialog(null)} title={t("Karte ins Deck", "Add to deck")} game={d.game} onPick={async c => {
        if (await setQty(c.key, "main", (d.cards.find(x => x.key === c.key && x.section === "main")?.need ?? 0) + 1)) toast(`${shown(c)} ${t("hinzugefügt", "added")}`);
      }} />
      <CompareDialog open={cmp} onClose={() => setCmp(false)} deck={d} />
    </div>
  );
}

function CompareDialog({ open, onClose, deck }: { open: boolean; onClose: () => void; deck: Deck }) {
  const { data } = useData<DeckSummary[]>(open ? `/api/decks?game=${deck.game}` : null, [open]);
  const others = (data ?? []).filter(x => x.id !== deck.id).sort((a, b) => Number(b.kind === "built") - Number(a.kind === "built"));
  return (
    <Dialog open={open} onClose={onClose} label={t("Vergleichen", "Compare")}>
      <h2>{t("Vergleichen", "Compare")}</h2>
      <p>{deck.kind === "built" ? t(`Wohin soll sich „${deck.name}“ entwickeln?`, `What should “${deck.name}” become?`) : t(`Welches Deck hast du schon? Es wird zu „${deck.name}“ umgebaut.`, `Which deck do you already have? It will be rebuilt into “${deck.name}”.`)}</p>
      {data && !others.length && <p>{t("Dafür brauchst du ein zweites Deck: Scanne dein Deck oder importiere eine Liste.", "You need a second deck for this: scan your deck or import a list.")}</p>}
      <div className="pick">
        {others.map(o => (
          <button key={o.id} onClick={() => { onClose(); go(deck.kind === "built" ? `#/compare/${o.id}/${deck.id}` : `#/compare/${deck.id}/${o.id}`); }}>
            <span>{o.name}</span><span className="tag">{o.kind === "built" ? t("Gescannt", "Scanned") : t("Liste", "List")}</span><span className="n">{nCards(o.total)}</span>
          </button>
        ))}
      </div>
      <div className="actions"><button className="btn ghost" onClick={onClose}>{t("Abbrechen", "Cancel")}</button></div>
    </Dialog>
  );
}
