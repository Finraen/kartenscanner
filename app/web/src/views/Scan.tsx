import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { api, eur, pixelPaint, printLabel, type Card, type Game, type Print, type ScanRow } from "../api";
import { go, useApp } from "../state";
import { locale, nCards, t } from "../i18n";
import { CardSearch } from "../components/CardPicker";
import { Bulbs, burst, Cabinet, CountUp, deckTint, Dialog, EASE, focusTitle, Icon, PixelMap, Pocket } from "../components/ui";

export type Info = { url: string; qr: string; ready: boolean; failed: boolean; phone: boolean };

export function ScanView({ deckName }: { deckName?: string }) {
  const { game, setGame, toast, fail, ask } = useApp();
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
        const newTop = r[0]?.id ?? null, isNew = topId.current !== null && newTop !== null && newTop > topId.current; // kleiner: die oberste Karte wurde nur entfernt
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
    const open = mine.filter(r => r.unsure).length;
    if (open && !await ask(t(`Bei ${nCards(open)} ist die Erkennung unsicher. In der Liste mit „prüfen“ markiert. Trotzdem übernehmen?`, `The scanner is not sure about ${nCards(open)}. They are marked “check” in the list. Add them anyway?`), t("Trotzdem übernehmen", "Add anyway"))) return;
    try {
      const r = await api<{ added: number; deck_id: number | null }>("/api/scan/commit", { method: "POST", body: { deck: deckName ?? null, game } });
      if (r.deck_id) { toast(t(`Deck „${deckName}“ mit ${nCards(r.added)} angelegt`, `Deck “${deckName}” created with ${nCards(r.added)}`)); go(`#/deck/${r.deck_id}`); return; }
      toast(`${nCards(r.added)} ${t("in die Sammlung übernommen", "added to your collection")}`); setRows([]); topId.current = null;
    } catch (e) { fail(e); }
  };
  const [fixing, setFixing] = useState<ScanRow | null>(null);
  const correct = async (row: ScanRow, game: string, key: string) => {
    try {
      const r = await api<{ learned: boolean }>(`/api/scan/${row.id}/correct`, { method: "POST", body: { game, key } });
      toast(r.learned ? t("Korrigiert, die Erkennung hat sich dein Foto gemerkt", "Corrected, the scanner will remember your photo") : t("Korrigiert", "Corrected"));
      setFixing(null); setRows(await api<ScanRow[]>("/api/scan/session"));
    } catch (e) { fail(e); }
  };
  const setFoil = async (r: ScanRow) => {
    try { const p = await api<Print>("/api/scan/edition", { method: "POST", body: { id: r.id, foil: !r.foil } }); setRows(rs => rs.map(x => (x.id === r.id ? { ...x, ...p } : x))); }
    catch (e) { fail(e); }
  };
  const drop = async (r: ScanRow) => {
    try { await api(`/api/scan/${r.id}`, { method: "DELETE" }); } catch (e) { fail(e); return; }
    const at = rows.findIndex(x => x.id === r.id), next = rows[at + 1] ?? rows[at - 1];
    setRows(rs => rs.filter(x => x.id !== r.id));
    const el = next && document.querySelector<HTMLElement>(`[data-id="${next.id}"] .x`);
    if (el) el.focus({ preventScroll: true }); else focusTitle();
    toast(t(`${r.name} entfernt`, `${r.name} removed`), () => api(`/api/scan/${r.id}/restore`, { method: "POST" }).then(() => api<ScanRow[]>("/api/scan/session")).then(x => { topId.current = x[0]?.id ?? null; setRows(x); }).catch(fail));
  };
  const pairing = showQr || (!info?.phone && !rows.length), worth = mine.reduce((s, r) => s + (r.price ?? 0), 0);
  const state = info?.failed ? t("Erkennung startet nicht", "Recognition does not start") : !info?.ready ? t("Erkennung lädt", "Loading recognition") : info.phone ? t("Bereit, Karte einschieben", "Ready, insert a card") : t("Handy nicht verbunden", "Phone not connected");

  return (
    <div className="scan-wrap">
      <Cabinet label="Scanner" title={deckName ?? t("Scannen", "Scan")} tint={deckName ? deckTint(mine) : undefined}
        sub={deckName ? t("Alle Karten des Decks durchschieben", "Run all cards of the deck through") : t("Karten einfach durchschieben", "Just slide the cards through")}
        head={deckName ? <a className="knob" href="#/scan" aria-label={t("Deck-Modus beenden", "Leave deck mode")} title={t("Abbrechen", "Cancel")}><Icon name="x" /></a> : undefined}
        screen={<>
          <div className="big"><CountUp value={mine.length} /><small> {deckName ? t("im Deck", "in the deck") : t("gescannt", "scanned")}</small>{fresh && top && <span key={top.id} className="plus-one" style={{ left: 72 }}>+1</span>}</div>
          <div className="lbl">{t("Wert", "Value")} {eur(worth)}</div>
          {mine.length > 0 && <PixelMap pop={fresh ? mine.length - 1 : null} cells={[...mine].reverse().map(r => ({ colors: r.colors, on: true, title: r.name }))} />}
        </>}
        controls={<button className="key" disabled={!mine.length} onClick={commit}><Icon name="check" />
          {deckName ? `${t("Deck anlegen", "Create deck")}${mine.length ? `, ${nCards(mine.length)}` : ""}` : (mine.length ? t(`${mine.length} in Sammlung übernehmen`, `Add ${mine.length} to collection`) : t("In Sammlung übernehmen", "Add to collection"))}</button>} />

      <section className="slot" aria-label={t("Kartenschacht", "Card slot")} ref={stageRef}>
        {/* Nur die erkannte Karte vorlesen, nicht den ganzen Schacht mit QR-Code */}
        <div className="sr" role="status">{top ? `${top.lang === "DE" && top.de ? top.de : top.name}${top.unsure ? t(", unsicher", ", not sure") : ""}` : ""}</div>
        <div className="slot-head">
          <Bulbs />
          <div className="grow"><h2>{t("Kartenschacht", "Card slot")}</h2>
          <span className={`slot-state${info?.failed ? " bad" : info?.ready && info.phone ? " live" : ""}`} role="status">{state}</span></div>
          {(info?.phone || rows.length > 0) && <button className="btn" aria-pressed={showQr} onClick={() => setShowQr(s => !s)}>{t("QR-Code", "QR code")}</button>}
        </div>
        {info?.failed && <p className="slot-note" role="alert">{t("Die Kartendaten lassen sich nicht laden. Starte das Programm neu. Hilft das nicht, lade die ZIP-Datei noch einmal herunter und hole deine Karten über „Aus alter Version übernehmen“ zurück.", "The card data cannot be loaded. Restart the program. If that does not help, download the ZIP file again and get your cards back with “Move from an old version”.")}</p>}
        {pairing ? <div className="slot-pair"><PairSteps info={info} /></div> : <div className="slot-bay">
        {/* Alte Karte fliegt rechts raus, die neue fällt von oben in den Schacht */}
        <AnimatePresence mode="wait" initial={false}>
          {top ? (
            <motion.div key={top.id} className="stage-card" style={{ "--pc": pixelPaint(top.colors).glow } as React.CSSProperties}
              initial={fresh ? { opacity: 0, y: -160, rotate: -8 } : false} animate={{ opacity: 1, y: 0, rotate: 0 }} exit={{ opacity: 0, x: 140, rotate: 10, transition: { duration: .25, ease: EASE } }}
              transition={{ type: "spring", stiffness: 260, damping: 17 }}>
              <Pocket card={top} />
              <div>
                <div className="name">{top.lang === "DE" && top.de ? top.de : top.name}</div>
                <div className="meta">{top.game === "dcg" ? top.number : top.lang === "DE" ? t("Deutsch", "German") : top.lang === "EN" ? t("Englisch", "English") : t("Sprache unklar", "Language unclear")}{top.price ? `, ${eur(top.price)}` : ""}</div>
                {top.game === "mtg" && !top.unsure && <div className="meta">{printLabel({ ed: top.ed ?? "", set: top.set ?? "", nr: top.nr ?? "" })}{top.foil && ", Foil"}</div>}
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
        </div>}
      </section>

      <section className="log" aria-label={t("Diese Sitzung", "This session")}>
        <h2>{t("Diese Sitzung", "This session")}<span className="n">{nCards(rows.length)}</span></h2>
        <div className="log-list">
        <AnimatePresence initial={false}>
          {rows.map(r => (
            <motion.div key={r.id} data-id={r.id} className="log-row" layout initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, height: 0, paddingTop: 0, paddingBottom: 0 }} transition={{ duration: .28, ease: EASE }}>
              <Pocket card={r} />
              <div style={{ minWidth: 0 }}>
                <div className="nm"><span title={r.name}>{r.lang === "DE" && r.de ? r.de : r.name}</span>
                  <time className="t">{new Date(r.time * 1000).toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" })}</time></div>
                <div className="sub"><span className="tag">{r.game === "dcg" ? "EN" : r.lang === "?" ? "?" : r.lang}</span><span className="grow">{r.game === "dcg" ? r.number : r.ed ? printLabel({ ed: r.ed, set: r.set!, nr: r.nr! }) : r.lang === "DE" && r.de ? r.name : ""}</span>
              {r.unsure && <button className="check" onClick={() => setFixing(r)}>{t("prüfen", "check")}</button>}
              {r.game === "mtg" ? <button className="foil" aria-pressed={!!r.foil} onClick={() => setFoil(r)} aria-label={t(`${r.name} ist Foil`, `${r.name} is foil`)}>Foil</button> : null}</div>
              </div>
              <button className="x" onClick={() => drop(r)} aria-label={t(`${r.name} aus der Sitzung entfernen`, `Remove ${r.name} from the session`)}><Icon name="x" /></button>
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

/** QR-Code und die Schritte zum Koppeln; auch in der Einrichtungshilfe. */
export function PairSteps({ info }: { info: Info | null }) {
  return <>
    {info && <div className="qr" dangerouslySetInnerHTML={{ __html: info.qr }} aria-label={t("QR-Code zum Koppeln des Handys", "QR code to pair your phone")} role="img" />}
    <ol className="steps"><li>{t("QR-Code mit der Handykamera scannen", "Scan the QR code with your phone camera")}</li><li>{t("Warnung „nicht privat“ bestätigen. iPhone: Details, dann Website besuchen. Android: Erweitert, dann Weiter", "Accept the “not private” warning. iPhone: Show Details, then visit this website. Android: Advanced, then Proceed")}</li><li>{t("Im Browser-Menü „Zum Home-Bildschirm“ oder „Zum Startbildschirm“: startet künftig wie eine App", "Choose “Add to Home Screen” in the browser menu: it then opens like an app")}</li></ol>
    <p className="hint">{t("Klappt nicht? Handy und PC müssen im selben WLAN sein. Fragt Windows beim ersten Start nach der Firewall, „Zulassen“ wählen.", "Not working? Phone and PC must be on the same Wi-Fi. If Windows asks about the firewall at the first start, choose “Allow”.")}</p>
  </>;
}

/** Korrektur eines unsicheren Scans: die nächstbesten Kandidaten oder freie Suche. */
function FixDialog({ row, onClose, onPick }: { row: ScanRow | null; onClose: () => void; onPick: (game: string, key: string) => void }) {
  const game: Game = row?.game ?? "mtg";
  return (
    <Dialog open={!!row} onClose={onClose} label={t("Scan korrigieren", "Correct scan")}>
      <h2>{t("Welche Karte ist es?", "Which card is it?")}</h2>
      <p>{t(`Erkannt wurde ${row?.name}. Wähle die richtige Karte, dann merkt sich die Erkennung dein Foto dafür.`, `Recognized as ${row?.name}. Pick the right card and the scanner will remember your photo.`)}</p>
      <div className="results">
        {row && [row as Card & { game: string }, ...row.alts].map(c => (
          <button key={`${c.game}:${c.key}`} onClick={() => onPick(c.game, c.key)}><Pocket card={c} /><div className="cap">{c.name}</div></button>
        ))}
      </div>
      <CardSearch game={game} onPick={c => onPick(game, c.key)} placeholder={game === "dcg" ? t("Andere Digimon-Karte suchen", "Search for another Digimon card") : t("Andere Magic-Karte suchen", "Search for another Magic card")} />
      <div className="actions"><button className="btn ghost" onClick={onClose}>{t("Abbrechen", "Cancel")}</button></div>
    </Dialog>
  );
}
