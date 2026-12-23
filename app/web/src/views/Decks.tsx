import { useState } from "react";
import { motion } from "motion/react";
import { api, eur, type DeckSummary } from "../api";
import { go, useApp, useData } from "../state";
import { nCards, t } from "../i18n";
import { Bulbs, deckTint, Dialog, EASE, Failed, Icon, Loading, PixelMap } from "../components/ui";

const SOURCES = { mtg: t("Moxfield (Export als Text) oder Archidekt", "Moxfield (export as text) or Archidekt"), dcg: t("digimoncard.io (Export als Text)", "digimoncard.io (export as text)") };

export function DecksView() {
  const { game } = useApp();
  const { data, error } = useData<DeckSummary[]>(`/api/decks?game=${game}`, [game]);
  const [dlg, setDlg] = useState<"import" | "scan" | null>(null);
  if (error) return <Failed msg={error} />;
  if (!data) return <Loading />;
  return (
    <>
      <div className="bar" style={{ padding: "24px 32px 0" }}>
        <h2 className="grow" style={{ fontSize: 22 }}>Decks</h2>
        <button className="key2" onClick={() => setDlg("scan")}><Icon name="scan" />{t("Deck scannen", "Scan deck")}</button>
        <button className="btn primary" style={{ height: 44 }} onClick={() => setDlg("import")}><Icon name="plus" />{t("Deck importieren", "Import deck")}</button>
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
              <div className="marquee"><Bulbs /><h3>{d.name}</h3><span className="tag">{d.kind === "built" ? t("Gescannt", "Scanned") : t("Liste", "List")}</span></div>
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
  const [name, setName] = useState(""), [text, setText] = useState(""), [err, setErr] = useState("");
  const submit = async () => {
    try {
      const r = await api<{ id: number; unknown: string[] }>("/api/decks/import", { method: "POST", body: { text, name } });
      onClose(); setName(""); setText(""); setErr("");
      if (r.unknown.length) toast(`${r.unknown.length} ${t("Zeilen nicht erkannt", "lines not recognized")}: ${r.unknown.slice(0, 3).join(", ")}${r.unknown.length > 3 ? " …" : ""}`);
      go(`#/deck/${r.id}`);
    } catch (e) { setErr((e as Error).message); }
  };
  return (
    <Dialog open={open} onClose={onClose} label={t("Deck importieren", "Import deck")}>
      <h2>{t("Deck importieren", "Import deck")}</h2>
      <p>{t(`Liste aus ${SOURCES[game]} kopieren und hier einfügen. Deutsche und englische Namen gehen beide.`, `Copy a list from ${SOURCES[game]} and paste it here. German and English names both work.`)}</p>
      <input className="field" placeholder={t("Name des Decks", "Deck name")} maxLength={80} value={name} onChange={e => setName(e.target.value)} autoFocus />
      <textarea className="field" value={text} onChange={e => setText(e.target.value)} aria-label={t("Deckliste", "Deck list")}
        placeholder={game === "mtg" ? "4 Lightning Bolt\n1 Sol Ring (CMM) 400\n\nSIDEBOARD:\n2 Pyroblast" : "4 Agumon BT1-010\n4 Greymon BT1-011"} />
      {err && <div className="err" role="alert">{err}</div>}
      <div className="actions"><button className="btn ghost" onClick={onClose}>{t("Abbrechen", "Cancel")}</button><button className="btn primary" onClick={submit} disabled={!text.trim()}>{t("Importieren", "Import")}</button></div>
    </Dialog>
  );
}

function ScanDeckDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { game } = useApp();
  const [name, setName] = useState("");
  const start = () => { if (!name.trim()) return; onClose(); go(`#/scan/${encodeURIComponent(name.trim())}`); setName(""); };
  return (
    <Dialog open={open} onClose={onClose} label={t("Deck scannen", "Scan deck")}>
      <h2>{t("Deck scannen", "Scan deck")}</h2>
      <p>{t("Gib dem Deck einen Namen. Danach schiebst du alle Karten durch den Scanner, am Ende legt „Deck anlegen“ es an.", "Give the deck a name. Then run all its cards through the scanner and finish with “Create deck”.")}</p>
      <input className="field" placeholder={game === "mtg" ? t("z. B. Precon Atraxa", "e.g. Precon Atraxa") : t("z. B. Agumon Starter", "e.g. Agumon Starter")} maxLength={80} value={name}
        onChange={e => setName(e.target.value)} onKeyDown={e => e.key === "Enter" && start()} autoFocus />
      <div className="actions"><button className="btn ghost" onClick={onClose}>{t("Abbrechen", "Cancel")}</button><button className="btn primary" onClick={start} disabled={!name.trim()}><Icon name="scan" />{t("Scannen starten", "Start scanning")}</button></div>
    </Dialog>
  );
}
