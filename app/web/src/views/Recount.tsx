/** Deck nach dem Spielen nachzählen: Karten durchschieben und sehen, was fehlt. Nichts davon landet in der Sammlung. */
import { useEffect, useMemo, useRef, useState } from "react";
import { api, shown, type Card, type Deck, type ScanRow } from "../api";
import { go, store, useData } from "../state";
import { CardDetail } from "../components/CardDetail";
import { nCards, t } from "../i18n";
import { Cabinet, CardGrid, CountUp, deckTint, Failed, Icon, Loading, Openable, PixelMap, Pocket, Qty } from "../components/ui";

const session = () => api<ScanRow[]>("/api/scan/session");
/** Nachgezählte Karten aus der Sitzung nehmen: beim Verlassen und beim nächsten Start, falls die App mittendrin geschlossen wurde. */
export async function endRecount() {
  const after = store.get("recount");
  if (!after) return;
  try {
    const ids = (await session()).filter(x => x.id > Number(after)).map(x => x.id); // frisch gelesen: auch Karten nach der letzten Abfrage
    if (ids.length) await api("/api/scan/discard", { method: "POST", body: { ids } });
    if (store.get("recount") === after) store.set("recount", "");
  } catch { /* beim nächsten Start noch einmal */ }
}

export function RecountView({ id }: { id: string }) {
  const { data: d, error } = useData<Deck>(`/api/decks/${id}`);
  const [rows, setRows] = useState<ScanRow[]>([]), [phone, setPhone] = useState(false);
  const [big, setBig] = useState<string | null>(null);
  const from = useRef<number | null>(null);
  useEffect(() => {
    let live = true;
    const poll = () => {
      session().then(r => {
        if (!live) return;
        if (from.current === null) { from.current = Math.max(0, ...r.map(x => x.id)); store.set("recount", String(from.current)); } // was vorher in der Sitzung lag, bleibt unberührt
        setRows(r.filter(x => x.id > from.current!));
      }).catch(() => {});
      api<{ phone: boolean }>("/api/status").then(s => live && setPhone(s.phone)).catch(() => {});
    };
    poll(); const timer = setInterval(poll, 1200);
    return () => { live = false; clearInterval(timer); from.current = null; endRecount(); };
  }, []);

  const r = useMemo(() => {
    const seen = new Map<string, number>(), want = new Map<string, { card: Card; n: number }>();
    for (const x of rows) seen.set(x.key, (seen.get(x.key) ?? 0) + 1);
    for (const c of d?.cards ?? []) want.set(c.key, { card: c, n: (want.get(c.key)?.n ?? 0) + c.need });
    const list = [...want.values()].map(w => ({ ...w, key: w.card.key, got: Math.min(w.n, seen.get(w.card.key) ?? 0) }));
    const extra = [...seen].map(([key, n]) => ({ key, n: n - (want.get(key)?.n ?? 0), card: rows.find(x => x.key === key) as Card })).filter(x => x.n > 0);
    return { list, extra, total: list.reduce((s, x) => s + x.n, 0), got: list.reduce((s, x) => s + x.got, 0) };
  }, [rows, d]);
  if (error) return <Failed msg={error} back />;
  if (!d) return <Loading />;
  const open = r.list.filter(x => x.got < x.n), left = r.total - r.got;
  return (
    <div className="split">
      <Cabinet label={t("Nachzählen", "Recount")} title={d.name} tint={deckTint(d.cards)} sub={t("Alle Karten des Decks durchschieben", "Run all cards of the deck through")}
        head={<a className="knob" href={`#/deck/${id}`} aria-label={t("Zurück zum Deck", "Back to the deck")}><Icon name="back" /></a>}
        screen={<>
          <div className="big"><CountUp value={r.got} /><small>/{r.total}</small></div>
          <div className="lbl" role="status">{!phone ? t("Wartet auf Handy", "Waiting for phone") : left ? t(`Noch ${nCards(left)}`, `${nCards(left)} to go`) : t("Deck ist komplett", "Deck is complete")}</div>
          <PixelMap cells={r.list.flatMap(x => Array.from({ length: x.n }, (_, i) => ({ colors: x.card.colors, on: i < x.got, title: x.card.name })))} />
        </>}
        controls={<button className="key" onClick={() => go(`#/deck/${id}`)}><Icon name="check" />{t("Fertig", "Done")}</button>} />
      <section className="panel">
        <p className="small-note">{t("Gezählt wird mit dem Handy wie beim Scannen. Die Karten kommen nicht in die Sammlung.", "Counting works with the phone, just like scanning. The cards are not added to your collection.")}</p>
        {r.extra.length > 0 && <div className="section"><div className="bar"><h2>{t("Gehört nicht ins Deck", "Not part of the deck")}</h2><span className="n">{nCards(r.extra.reduce((s, x) => s + x.n, 0))}</span></div>
          <CardGrid items={r.extra} render={x => <Openable label={`${x.n}× ${shown(x.card)}`} onOpen={() => setBig(x.key)}><Pocket card={x.card} qty={<Qty need={x.n} />} /><div className="cap2">{shown(x.card)}</div></Openable>} /></div>}
        <div className="section"><div className="bar"><h2>{left ? t("Noch nicht gesehen", "Not seen yet") : t("Nichts fehlt", "Nothing is missing")}</h2>{left > 0 && <span className="n">{nCards(left)}</span>}</div>
          <CardGrid items={open} render={x => <Openable label={`${shown(x.card)}, ${x.got} ${t("von", "of")} ${x.n}`} onOpen={() => setBig(x.key)}><Pocket card={x.card} qty={<Qty have={x.got} need={x.n} />} /><div className="cap2">{shown(x.card)}</div></Openable>} /></div>
      </section>
      <CardDetail game={d.game} cardKey={big} onClose={() => setBig(null)} />
    </div>
  );
}
