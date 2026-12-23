import { useEffect, useMemo, useState } from "react";
import { api, eur, type Deck, type DeckCard, type DeckSummary } from "../api";
import { go, store, useApp, useData } from "../state";
import { nCards, t } from "../i18n";
import { CardDetail } from "../components/CardDetail";
import { Cabinet, CardGrid, CopyKey, CountUp, copyText, deckTint, Dialog, Drawer, Failed, Icon, Legend, Loading, Menu, PixelMap, Pocket, Qty, Tabs, useNotice } from "../components/ui";

type Filter = "all" | "miss" | "have";
type Row = DeckCard & { got: number };

export function DeckView({ id }: { id: string }) {
  const { game, setGame, toast } = useApp();
  const { data: d, error } = useData<Deck>(`/api/decks/${id}`);
  const [filter, setFilter] = useState<Filter>((store.get("deckFilter") as Filter) || "all");
  const [drawer, setDrawer] = useState<{ text: string; total: number; cards: number; cost: number; copied: boolean } | null>(null);
  const [cmp, setCmp] = useState(false);
  const [hot, setHot] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null); // Karte unter der Maus – ihr Pixel springt im LCD auf
  const [notice, flash] = useNotice();

  const rows = useMemo<Row[]>(() => {
    if (!d) return [];
    // Besitz pro Karte nur einmal anrechnen: Haupt- und Sideboard teilen sich die Sammlung
    const left: Record<string, number> = {};
    return d.cards.map(c => { left[c.key] ??= c.have; const got = Math.min(c.need, left[c.key]); left[c.key] -= got; return { ...c, got }; });
  }, [d]);
  useEffect(() => { if (d && d.game !== game) setGame(d.game); }, [d, game, setGame]);
  if (error) return <Failed msg={error} />;
  if (!d) return <Loading />;

  const total = rows.reduce((s, c) => s + c.need, 0), owned = rows.reduce((s, c) => s + c.got, 0), missing = total - owned;
  const cells = rows.flatMap(c => Array.from({ length: c.need }, (_, i) => ({ colors: c.colors, on: i < c.got, title: c.name, key: c.key })));
  // Werte zum „ab“-Preis (günstigster Druck), Besitz wie oben nur einmal angerechnet
  const value = rows.reduce((s, c) => s + c.need * (c.price ?? 0), 0);
  const missingValue = rows.reduce((s, c) => s + (c.need - c.got) * (c.price ?? 0), 0);
  const keep = (c: Row) => filter === "all" || (filter === "miss" ? c.got < c.need : c.got > 0);

  const copyMissing = async () => {
    const m = await api<{ text: string; total: number; cards: number; cost: number }>(`/api/decks/${id}/missing`);
    const ok = await copyText(m.text);
    if (ok) flash(t("kopiert!", "copied!"));
    setDrawer({ ...m, copied: ok });
    return ok;
  };
  const remove = async () => {
    if (!confirm(t(`„${d.name}“ löschen? Deine Sammlung bleibt unverändert.`, `Delete “${d.name}”? Your collection stays unchanged.`))) return;
    await api(`/api/decks/${id}`, { method: "DELETE" }); toast(t(`„${d.name}“ gelöscht`, `“${d.name}” deleted`)); go("#/decks");
  };

  return (
    <div className="split">
      <Cabinet label={t("Deckstand", "Deck status")} title={d.name} tint={deckTint(rows)}
        sub={`${d.kind === "built" ? t("Gescanntes Deck", "Scanned deck") : t("Importierte Liste", "Imported list")}, ${nCards(total)}`}
        head={<a className="knob" href="#/decks" aria-label={t("Zurück zu den Decks", "Back to the decks")}><Icon name="back" /></a>}
        actions={<Menu items={[{ label: t("Deck löschen", "Delete deck"), icon: "trash", danger: true, onSelect: remove }]} />}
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
          <button className="key2" onClick={() => setCmp(true)}><Icon name="swap" />{t("Mit anderem Deck vergleichen", "Compare with another deck")}</button>
        </>} />

      <section className="panel">
        <div className="bar">
          <Tabs id="deck-filter" value={filter} onChange={v => { setFilter(v); store.set("deckFilter", v); }}
            options={[{ value: "all", label: <>{t("Alle", "All")}<span className="c">{total}</span></> }, { value: "miss", label: <>{t("Fehlt", "Missing")}<span className="c">{missing}</span></> }, { value: "have", label: <>{t("Vorhanden", "Owned")}<span className="c">{owned}</span></> }]} />
        </div>
        {(["main", "side"] as const).map(sec => {
          const list = rows.filter(c => c.section === sec && keep(c));
          if (!list.length) return null;
          return (
            <div className="section" key={sec}>
              <div className="bar"><h2>{sec === "main" ? t("Hauptdeck", "Main deck") : "Sideboard"}</h2><span className="n">{nCards(list.reduce((s, c) => s + c.need, 0))}</span></div>
              {/* Rasterschlüssel mit Bereich (Karte kann in Haupt- und Sideboard stehen), Karte selbst mit echtem Schlüssel */}
              <CardGrid items={list.map(c => ({ card: c, key: `${sec}:${c.key}` }))} render={({ card: c }) =>
                <div className="clickable" role="button" tabIndex={0} aria-label={t(`${c.name} groß anzeigen`, `Show ${c.name} large`)} onClick={() => setOpen(c.key)}
                  onKeyDown={e => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), setOpen(c.key))}>
                  <Pocket card={c} showPrice onHover={setHot} missing={c.got === 0 ? c.need : 0} qty={<Qty have={c.got} need={c.need} />} /></div>} />
            </div>
          );
        })}
        {!rows.some(keep) && <div className="empty-state"><h2>{filter === "miss" ? t("Dir fehlt keine Karte", "You are not missing any card") : t("Noch keine dieser Karten in der Sammlung", "None of these cards are in your collection yet")}</h2></div>}
      </section>

      <Drawer open={!!drawer} onClose={() => setDrawer(null)} title={t("Für Cardmarket", "For Cardmarket")}>
        {drawer && <>
          <p>{drawer.copied ? t("In der Zwischenablage. ", "Copied to the clipboard. ") : ""}{nCards(drawer.total)}, {drawer.cards} {t("verschiedene, zusammen etwa", "different, about")} {eur(drawer.cost)}{t(". Bei Cardmarket in deine Wants-Liste einfügen.", " in total. Paste the list into your wants list on Cardmarket.")}</p>
          <pre>{drawer.text}</pre>
          <button className="btn primary" onClick={async () => { await copyText(drawer.text); toast(t("Kopiert", "Copied")); }}><Icon name="copy" />{t("Nochmal kopieren", "Copy again")}</button>
        </>}
      </Drawer>
      <CardDetail game={d.game} cardKey={open} onClose={() => setOpen(null)} />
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
