import { useEffect, useRef, useState } from "react";
import { motion } from "motion/react";
import { api, errText, eur, type DeckSummary, type ScanRow } from "../api";
import { go, useApp, useData } from "../state";
import { nCards, t } from "../i18n";
import { Bulbs, deckTint, Dialog, EASE, Failed, Icon, Lines, Loading, PixelMap, Tabs, useTitle } from "../components/ui";

const SOURCES = { mtg: t("Moxfield (Export als Text) oder Archidekt", "Moxfield (export as text) or Archidekt"), dcg: t("digimoncard.io (Export als Text)", "digimoncard.io (export as text)") };

export function DecksView() {
  const { game } = useApp();
  const { data, error } = useData<DeckSummary[]>(`/api/decks?game=${game}`, [game]);
  const h1 = useTitle("Decks");
  const [dlg, setDlg] = useState<"import" | "scan" | null>(null);
  if (error) return <Failed msg={error} />;
  if (!data) return <Loading />;
  return (
    <>
      <div className="bar page-head">
        <h1 className="grow" ref={h1} tabIndex={-1}>Decks</h1>
        <button className="key2" onClick={() => setDlg("scan")}><Icon name="scan" />{t("Deck scannen", "Scan deck")}</button>
        <button className="key" onClick={() => setDlg("import")}><Icon name="plus" />{t("Deck importieren", "Import deck")}</button>
      </div>
      {data.length === 0 ? (
        <div className="empty-state">
          <div className="pocket placeholder" />
          <h2>{t("Noch keine Decks", "No decks yet")}</h2>
          {t(`Scanne ein Deck, das du hast, oder füge eine Liste aus ${SOURCES[game]} ein`, `Scan a deck you own or paste a list from ${SOURCES[game]}`)}
        </div>
      ) : (
        <div className="decks">
          {data.map((d, i) => (
            <motion.a key={d.id} className="deck-tile" href={`#/deck/${d.id}`} style={{ "--deck": deckTint(d.pixels) } as React.CSSProperties}
              initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .36, ease: EASE, delay: Math.min(i, 8) * .06 }}>
              <div className="marquee"><Bulbs /><h2>{d.name}</h2><span className="tag">{d.kind === "built" ? t("Gescannt", "Scanned") : t("Liste", "List")}</span></div>
              <div className="bezel"><div className="screen"><PixelMap cells={d.pixels} fit={{ w: 270, h: 80 }} /></div></div>
              <div className="meta"><span><b>{d.owned}</b> {t("von", "of")} {nCards(d.total)}</span>{d.total > d.owned ? <span className="miss">{t("Fehlt", "Missing")} {d.total - d.owned}</span> : <span className="ok">{t("Komplett", "Complete")}</span>}</div>
              <div className="meta meta-2"><span>{t("Wert", "Value")} {eur(d.value)}</span>{d.missing_value > 0 && <span>{t("Fehlt für", "Missing:")} {eur(d.missing_value)}</span>}</div>
            </motion.a>
          ))}
        </div>
      )}
      <ImportDialog open={dlg === "import"} onClose={() => setDlg(null)} />
      <ScanDeckDialog open={dlg === "scan"} onClose={() => setDlg(null)} />
    </>
  );
}

function ImportDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { game, toast } = useApp();
  const [name, setName] = useState(""), [text, setText] = useState(""), [err, setErr] = useState(""), [busy, setBusy] = useState(false), saving = useRef(false);
  const [left, setLeft] = useState<{ id: number; lines: string[]; total: number } | null>(null); // angelegt, aber mit Zeilen, die niemand kennt
  const close = () => { if (left) { go(`#/deck/${left.id}`); setLeft(null); } onClose(); };
  const submit = async () => {
    if (saving.current) return; // Doppelklick legte das Deck zweimal an
    saving.current = true; setBusy(true);
    try {
      const r = await api<{ id: number; unknown: string[]; unknown_total: number }>("/api/decks/import", { method: "POST", body: { text, name } });
      setName(""); setText(""); setErr("");
      if (r.unknown_total) { setLeft({ id: r.id, lines: r.unknown, total: r.unknown_total }); return; }
      toast(t("Deck angelegt", "Deck created")); onClose(); go(`#/deck/${r.id}`);
    } catch (e) { setErr(errText(e)); } finally { saving.current = false; setBusy(false); }
  };
  return (
    <Dialog open={open} onClose={close} label={t("Deck importieren", "Import deck")}>
      {left ? <>
        <h2>{t("Deck angelegt, aber nicht ganz", "Deck created, but not complete")}</h2>
        <p role="status">{t(`${left.total} ${left.total === 1 ? "Zeile" : "Zeilen"} nicht erkannt. Diese Karten fehlen im Deck, du kannst sie dort von Hand hinzufügen:`, `${left.total} ${left.total === 1 ? "line" : "lines"} not recognized. These cards are missing from the deck, you can add them there by hand:`)}</p>
        <Lines className="lines">{left.lines.join("\n")}</Lines>
        <div className="actions"><button className="btn primary" data-autofocus onClick={close}>{t("Zum Deck", "Go to the deck")}</button></div>
      </> : <>
      <h2>{t("Deck importieren", "Import deck")}</h2>
      <p>{t(`Liste aus ${SOURCES[game]} kopieren und hier einfügen. Deutsche und englische Namen gehen beide.`, `Copy a list from ${SOURCES[game]} and paste it here. German and English names both work.`)} {game === "mtg" && t("Bei Archidekt reicht auch der Link zum Deck.", "For Archidekt, the link to the deck is enough.")}</p>
      <label className="sel wide"><span>{t("Name des Decks", "Deck name")}</span><input className="field" maxLength={80} value={name} onChange={e => setName(e.target.value)} data-autofocus /></label>
      <textarea className="field" value={text} onChange={e => setText(e.target.value)} aria-label={t("Deckliste", "Deck list")}
        placeholder={game === "mtg" ? "4 Lightning Bolt\n1 Sol Ring (CMM) 400\n\nSIDEBOARD:\n2 Pyroblast" : "4 Agumon BT1-010\n4 Greymon BT1-011"} />
      {err && <div className="err" role="alert">{err}</div>}
      <div className="actions"><button className="btn ghost" onClick={onClose}>{t("Abbrechen", "Cancel")}</button><button className="btn primary" onClick={submit} disabled={!text.trim() || busy}>{busy ? t("Moment …", "One moment …") : t("Importieren", "Import")}</button></div>
      </>}
    </Dialog>
  );
}

function ScanDeckDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { game, fail } = useApp();
  const [name, setName] = useState(""), [old, setOld] = useState(0), [what, setWhat] = useState<"coll" | "deck">("coll");
  // Liegen noch Karten vom letzten Scannen da, dürfen sie nicht ungefragt im neuen Deck landen
  useEffect(() => { if (open) { setWhat("coll"); api<ScanRow[]>("/api/scan/session").then(r => setOld(r.filter(x => x.game === game).length)).catch(() => setOld(0)); } }, [open, game]);
  const start = async () => {
    if (!name.trim()) return;
    if (old && what === "coll") try { await api("/api/scan/commit", { method: "POST", body: { deck: null, game } }); } catch (e) { fail(e); return; }
    onClose(); go(`#/scan/${encodeURIComponent(name.trim())}`); setName(""); };
  return (
    <Dialog open={open} onClose={onClose} label={t("Deck scannen", "Scan deck")}>
      <h2>{t("Deck scannen", "Scan deck")}</h2>
      <p>{t("Gib dem Deck einen Namen. Danach schiebst du alle Karten durch den Scanner, am Ende legt „Deck anlegen“ es an.", "Give the deck a name. Then run all its cards through the scanner and finish with “Create deck”.")}</p>
      <label className="sel wide"><span>{t("Name des Decks", "Deck name")}</span><input className="field" placeholder={game === "mtg" ? t("z. B. Precon Atraxa", "e.g. Precon Atraxa") : t("z. B. Agumon Starter", "e.g. Agumon Starter")} maxLength={80} value={name}
        onChange={e => setName(e.target.value)} onKeyDown={e => e.key === "Enter" && start()} data-autofocus /></label>
      {old > 0 && <div className="sel wide"><span>{t(`Vom letzten Scannen ${old === 1 ? "liegt" : "liegen"} noch ${nCards(old)} da. Wohin damit?`, `${nCards(old)} from your last scan ${old === 1 ? "is" : "are"} still waiting. Where should ${old === 1 ? "it" : "they"} go?`)}</span>
        <Tabs id="old-scans" label={t("Karten vom letzten Scannen", "Cards from the last scan")} value={what} onChange={setWhat} options={[{ value: "coll", label: t("In die Sammlung", "Into the collection") }, { value: "deck", label: t("In dieses Deck", "Into this deck") }]} /></div>}
      <div className="actions"><button className="btn ghost" onClick={onClose}>{t("Abbrechen", "Cancel")}</button><button className="btn primary" onClick={start} disabled={!name.trim()}><Icon name="scan" />{t("Scannen starten", "Start scanning")}</button></div>
    </Dialog>
  );
}
