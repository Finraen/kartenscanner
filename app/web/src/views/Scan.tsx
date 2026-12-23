import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { api, pixelPaint, type Card, type ScanRow } from "../api";
import { go, useApp } from "../state";
import { locale, nCards, t } from "../i18n";
import { Bulbs, burst, Cabinet, CountUp, deckTint, Dialog, EASE, Icon, PixelMap, Pocket } from "../components/ui";

type Info = { url: string; qr: string; ready: boolean; phone: boolean };

export function ScanView({ deckName }: { deckName?: string }) {
  const { game, setGame, toast } = useApp();
  const [info, setInfo] = useState<Info | null>(null);
  const [showQr, setShowQr] = useState(false);
  const [rows, setRows] = useState<ScanRow[]>([]);
  const topId = useRef<number | null>(null);
  const [fresh, setFresh] = useState(false);
  const stageRef = useRef<HTMLElement>(null);
  const top0 = rows[0]?.id;
  // Neue Karte erkannt: bunte Pixel sprühen aus dem Kartenschacht – genau einmal pro Karte
  useEffect(() => { if (fresh && stageRef.current) burst(stageRef.current); }, [fresh, top0]);

  useEffect(() => {
    let live = true;
    const poll = () => {
      api<ScanRow[]>("/api/scan/session").then(r => {
        if (!live) return;
        const newTop = r[0]?.id ?? null, isNew = topId.current !== null && newTop !== null && newTop !== topId.current;
        setFresh(isNew);
        // Ohne Deck-Modus folgt der Spiel-Umschalter der zuletzt erkannten Karte
        if (isNew && !deckName && r[0].game !== game) setGame(r[0].game);
        topId.current = newTop; setRows(r);
      }).catch(() => {});
      api<Info>("/api/scan/info").then(i => live && setInfo(i)).catch(() => {});
    };
    poll(); const timer = setInterval(poll, 1500);
    return () => { live = false; clearInterval(timer); };
  }, [deckName, game, setGame]);

  const mine = deckName ? rows.filter(r => r.game === game) : rows; // Deck-Modus: nur das aktive Spiel
  const top = rows[0];
  const commit = async () => {
    try {
      const r = await api<{ added: number; deck_id: number | null }>("/api/scan/commit", { method: "POST", body: { deck: deckName ?? null, game } });
      if (r.deck_id) { toast(t(`Deck „${deckName}“ mit ${nCards(r.added)} angelegt`, `Deck “${deckName}” created with ${nCards(r.added)}`)); go(`#/deck/${r.deck_id}`); return; }
      toast(`${nCards(r.added)} ${t("in die Sammlung übernommen", "added to your collection")}`); setRows([]); topId.current = null;
    } catch (e) { toast((e as Error).message); }
  };
  const [fixing, setFixing] = useState<ScanRow | null>(null);
  const correct = async (row: ScanRow, game: string, key: string) => {
    try {
      const r = await api<{ learned: boolean }>(`/api/scan/${row.id}/correct`, { method: "POST", body: { game, key } });
      toast(r.learned ? t("Korrigiert, die Erkennung hat sich dein Foto gemerkt", "Corrected, the scanner will remember your photo") : t("Korrigiert", "Corrected"));
      setFixing(null); setRows(await api<ScanRow[]>("/api/scan/session"));
    } catch (e) { toast((e as Error).message); }
  };
  const drop = async (id: number) => { await api(`/api/scan/${id}`, { method: "DELETE" }); setRows(rs => rs.filter(r => r.id !== id)); };
  const pairing = !info?.phone || showQr;

  return (
    <div className="scan-wrap">
      <Cabinet label="Scanner" title={deckName ?? t("Scannen", "Scan")} tint={deckName ? deckTint(mine) : undefined}
        sub={deckName ? t("Alle Karten des Decks durchschieben", "Run all cards of the deck through") : t("Karten einfach durchschieben", "Just slide the cards through")}
        head={deckName ? <a className="knob" href="#/scan" aria-label={t("Deck-Modus beenden", "Leave deck mode")} title={t("Abbrechen", "Cancel")}><Icon name="x" /></a> : undefined}
        screen={<>
          <div className="big"><CountUp value={mine.length} /><small> {deckName ? t("im Deck", "in the deck") : t("gescannt", "scanned")}</small>{fresh && top && <span key={top.id} className="plus-one" style={{ left: 72 }}>+1</span>}</div>
          <div className="lbl">{!info?.ready ? t("Erkennung lädt …", "Loading recognition …") : info.phone ? t("Handy verbunden", "Phone connected") : t("Wartet auf Handy", "Waiting for phone")}</div>
          {mine.length > 0 && <PixelMap pop={fresh ? mine.length - 1 : null} cells={[...mine].reverse().map(r => ({ colors: r.colors, on: true, title: r.name }))} />}
        </>}
        body={pairing ? <>
          {info && <div className="qr" dangerouslySetInnerHTML={{ __html: info.qr }} aria-label={t("QR-Code zum Koppeln des Handys", "QR code to pair your phone")} role="img" />}
          <ol className="steps"><li>{t("QR-Code mit der Handykamera scannen", "Scan the QR code with your phone camera")}</li><li>{t("Warnung „nicht privat“ bestätigen. iPhone: Details, dann Website besuchen. Android: Erweitert, dann Weiter", "Accept the “not private” warning. iPhone: Show Details, then visit this website. Android: Advanced, then Proceed")}</li><li>{t("Im Browser-Menü „Zum Home-Bildschirm“ oder „Zum Startbildschirm“: startet künftig wie eine App", "Choose “Add to Home Screen” in the browser menu: it then opens like an app")}</li></ol>
          <p className="hint">{t("Klappt nicht? Handy und PC müssen im selben WLAN sein. Fragt Windows beim ersten Start nach der Firewall, „Zulassen“ wählen.", "Not working? Phone and PC must be on the same Wi-Fi. If Windows asks about the firewall at the first start, choose “Allow”.")}</p>
          {info?.phone && <button className="btn ghost" onClick={() => setShowQr(false)}>{t("QR-Code ausblenden", "Hide QR code")}</button>}
        </> : <div className="linked"><span>{t("Handy ist verbunden", "Phone is connected")}</span><button className="btn ghost" onClick={() => setShowQr(true)}>{t("QR-Code zeigen", "Show QR code")}</button></div>}
        controls={<button className="key" disabled={!mine.length} onClick={commit}><Icon name="check" />
          {deckName ? `${t("Deck anlegen", "Create deck")}${mine.length ? `, ${nCards(mine.length)}` : ""}` : (mine.length ? t(`${mine.length} in Sammlung übernehmen`, `Add ${mine.length} to collection`) : t("In Sammlung übernehmen", "Add to collection"))}</button>} />

      <section className="slot" aria-live="polite" ref={stageRef}>
        <div className="slot-head">
          <Bulbs />
          <h2>{t("Kartenschacht", "Card slot")}</h2>
          <span className={`slot-state${info?.phone ? " live" : ""}`}>{!info?.ready ? t("Erkennung lädt", "Loading recognition") : info.phone ? t("Bereit, Karte einschieben", "Ready, insert a card") : t("Handy koppeln", "Pair your phone")}</span>
        </div>
        <div className="slot-bay">
        {/* Alte Karte fliegt rechts raus, die neue fällt von oben in den Schacht */}
        <AnimatePresence mode="wait" initial={false}>
          {top ? (
            <motion.div key={top.id} className="stage-card" style={{ "--pc": pixelPaint(top.colors).glow } as React.CSSProperties}
              initial={fresh ? { opacity: 0, y: -160, rotate: -8 } : false} animate={{ opacity: 1, y: 0, rotate: 0 }} exit={{ opacity: 0, x: 140, rotate: 10, transition: { duration: .25, ease: EASE } }}
              transition={{ type: "spring", stiffness: 260, damping: 17 }}>
              <Pocket card={top} />
              <div>
                <div className="name">{top.lang === "DE" && top.de ? top.de : top.name}</div>
                <div className="meta">{top.game === "dcg" ? top.number : top.lang === "DE" ? t("Deutsch", "German") : top.lang === "EN" ? t("Englisch", "English") : t("Sprache unklar", "Language unclear")}</div>
                {top.unsure && <button className="unsure-btn" onClick={() => setFixing(top)}>{t("Unsicher, stimmt das?", "Not sure, is this right?")}</button>}
              </div>
            </motion.div>
          ) : (
            <motion.div key="none" className="stage-card" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
              <div className="pocket placeholder slot-empty"><span /></div>
              <div className="meta">{t("Noch keine Karte gescannt", "No card scanned yet")}</div>
            </motion.div>
          )}
        </AnimatePresence>
        </div>
      </section>

      <section className="log" aria-label={t("Diese Sitzung", "This session")}>
        <h2>{t("Diese Sitzung", "This session")}<span className="n">{nCards(rows.length)}</span></h2>
        <div className="log-list">
        <AnimatePresence initial={false}>
          {rows.map(r => (
            <motion.div key={r.id} className="log-row" layout initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, height: 0, paddingTop: 0, paddingBottom: 0 }} transition={{ duration: .28, ease: EASE }}>
              <Pocket card={r} />
              <div style={{ minWidth: 0 }}>
                <div className="nm"><span>{r.lang === "DE" && r.de ? r.de : r.name}</span><span className="tag">{r.game === "dcg" ? "EN" : r.lang === "?" ? "?" : r.lang}</span>{r.unsure && <button className="check" onClick={() => setFixing(r)}>{t("prüfen", "check")}</button>}</div>
                <div className="sub">{r.game === "dcg" ? r.number : r.lang === "DE" && r.de ? r.name : " "}</div>
              </div>
              <time className="t">{new Date(r.time * 1000).toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" })}</time>
              <button onClick={() => drop(r.id)} aria-label={t(`${r.name} aus der Sitzung entfernen`, `Remove ${r.name} from the session`)}><Icon name="x" /></button>
            </motion.div>
          ))}
        </AnimatePresence>
        {!rows.length && <p className="log-empty">{t("Gescannte Karten erscheinen hier", "Scanned cards appear here")}</p>}
        </div>
      </section>
      <FixDialog row={fixing} onClose={() => setFixing(null)} onPick={(g, k) => fixing && correct(fixing, g, k)} />
    </div>
  );
}

/** Korrektur eines unsicheren Scans: die nächstbesten Kandidaten oder freie Suche. */
function FixDialog({ row, onClose, onPick }: { row: ScanRow | null; onClose: () => void; onPick: (game: string, key: string) => void }) {
  const [q, setQ] = useState(""), [res, setRes] = useState<Card[]>([]);
  const game = row?.game ?? "mtg";
  useEffect(() => { setQ(""); setRes([]); }, [row]);
  useEffect(() => {
    if (q.trim().length < 2) { setRes([]); return; }
    const timer = setTimeout(() => api<Card[]>(`/api/search?game=${game}&q=${encodeURIComponent(q)}`).then(setRes).catch(() => setRes([])), 200);
    return () => clearTimeout(timer);
  }, [q, game]);
  return (
    <Dialog open={!!row} onClose={onClose} label={t("Scan korrigieren", "Correct scan")}>
      <h2>{t("Welche Karte ist es?", "Which card is it?")}</h2>
      <p>{t(`Erkannt wurde ${row?.name}. Wähle die richtige Karte, dann merkt sich die Erkennung dein Foto dafür.`, `Recognized as ${row?.name}. Pick the right card and the scanner will remember your photo.`)}</p>
      <div className="results">
        {row && [row as Card & { game: string }, ...row.alts].map(c => (
          <button key={`${c.game}:${c.key}`} onClick={() => onPick(c.game, c.key)}><Pocket card={c} /><div className="cap">{c.name}</div></button>
        ))}
      </div>
      <label className="search" style={{ flex: "none", width: "100%" }}><Icon name="search" />
        <input className="field" placeholder={game === "dcg" ? t("Andere Digimon-Karte suchen", "Search for another Digimon card") : t("Andere Magic-Karte suchen", "Search for another Magic card")} value={q} onChange={e => setQ(e.target.value)} aria-label={t("Karte suchen", "Search for a card")} /></label>
      {res.length > 0 && <div className="results">{res.map(c => (
        <button key={c.key} onClick={() => onPick(game, c.key)}><Pocket card={c} /><div className="cap">{c.name}</div></button>))}</div>}
      <div className="actions"><button className="btn ghost" onClick={onClose}>{t("Abbrechen", "Cancel")}</button></div>
    </Dialog>
  );
}
