import { useEffect, useState } from "react";
import { AnimatePresence, motion, MotionConfig } from "motion/react";
import { api } from "./api";
import { lang, t } from "./i18n";
import { useApp, useRoute } from "./state";
import { burst, Dialog, EASE, Icon, Tabs } from "./components/ui";
import type { Game } from "./api";
import { DecksView } from "./views/Decks";
import { DeckView } from "./views/Deck";
import { CompareView } from "./views/Compare";
import { CollectionView } from "./views/Collection";
import { ScanView } from "./views/Scan";

const PIXELS = ["--c-r", "--yel", "--teal", "--teal", "--c-r", "--yel"];
const NAV = [{ id: "decks", label: "Decks" }, { id: "sammlung", label: t("Sammlung", "Collection") }, { id: "scan", label: t("Scannen", "Scan") }];

export function App() {
  const route = useRoute();
  const { game, setGame, games, setGames, version, toast } = useApp();
  const [settings, setSettings] = useState(false);
  const [status, setStatus] = useState({ ready: false, phone: false, scans: 0 });
  useEffect(() => {
    const poll = () => Promise.all([api<{ ready: boolean; phone: boolean }>("/api/status"), api<unknown[]>("/api/scan/session")])
      .then(([s, rows]) => setStatus({ ready: s.ready, phone: s.phone, scans: rows.length })).catch(() => {});
    poll(); const t = setInterval(poll, 2000); return () => clearInterval(t);
  }, []);

  // Haupttasten sprühen beim Drücken bunte Pixel
  useEffect(() => {
    const on = (e: MouseEvent) => { const k = (e.target as Element).closest(".key:not([disabled]), .key2, .btn.primary"); if (k) burst(k); };
    addEventListener("click", on); return () => removeEventListener("click", on);
  }, []);

  const [name, a, b] = route;
  const section = name === "deck" || name === "compare" ? "decks" : name;
  // Schlüssel für den Seitenübergang: Spielwechsel lädt die Ansicht neu
  const viewKey = `${route.join("/")}|${game}`;
  const view = name === "deck" && a ? <DeckView id={a} />
    : name === "compare" && a && b ? <CompareView target={a} base={b} />
    : name === "sammlung" ? <CollectionView />
    : name === "scan" ? <ScanView deckName={a ? decodeURIComponent(a) : undefined} />
    : <DecksView />;

  return (
    <MotionConfig reducedMotion="user">
      <div className="shell">
        <header className="top">
          <div className="brand"><span className="brand-mark" aria-hidden="true">
            {PIXELS.map((c, i) => <i key={i} style={{ background: `var(${c})` }} />)}
          </span>Kartenscanner</div>
          <nav className="nav">
            {NAV.map(n => (
              <a key={n.id} href={`#/${n.id}`} aria-current={section === n.id ? "page" : undefined}>
                {section === n.id && <motion.span layoutId="nav-line" className="nav-line" transition={{ duration: .3, ease: EASE }} />}
                <span>{n.label}</span>
                {n.id === "scan" && status.scans > 0 && <span className="count" aria-label={t(`${status.scans} ungespeicherte Scans`, `${status.scans} unsaved scans`)}>{status.scans}</span>}
              </a>
            ))}
          </nav>
          <div className="grow" />
          <div className={`status${status.ready && status.phone ? " on" : ""}`}><i />{!status.ready ? t("Erkennung lädt", "Loading recognition") : status.phone ? t("Scanner bereit", "Scanner ready") : t("Handy nicht verbunden", "Phone not connected")}</div>
          {games.length > 1 && <Tabs id="game" className="seg" value={game} onChange={g => { setGame(g); if (name === "deck" || name === "compare") location.hash = "#/decks"; }}
            options={[{ value: "mtg", label: "Magic" }, { value: "dcg", label: "Digimon" }]} />}
          <button className="btn ghost icon-only" aria-label={t("Einstellungen", "Settings")} title={t("Einstellungen", "Settings")} onClick={() => setSettings(true)}><Icon name="settings" /></button>
        </header>
        <main className="page">
          <AnimatePresence mode="wait">
            <motion.div key={viewKey} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: .26, ease: EASE }}>
              {view}
            </motion.div>
          </AnimatePresence>
        </main>
        <footer className="mark">© Finraen</footer>
      </div>
      <Splash />
      <Dialog open={settings} onClose={() => setSettings(false)} label={t("Einstellungen", "Settings")}>
        <h2>{t("Einstellungen", "Settings")}</h2>
        <p>Sprache / Language</p>
        <Tabs id="ui-lang" value={lang} options={[{ value: "de", label: "Deutsch" }, { value: "en", label: "English" }]}
          onChange={v => { if (v !== lang) api("/api/settings", { method: "POST", body: { lang: v } }).then(() => location.reload()).catch(e => toast(e.message)); }} />
        <p>{t("Welche Spiele sammelst du? Der Scanner erkennt nur diese und verwechselt sie dann seltener.", "Which games do you collect? The scanner only recognizes these, so it mixes them up less often.")}</p>
        <Tabs id="games-setting" value={games.join("+") as "mtg" | "dcg" | "mtg+dcg"}
          onChange={v => setGames(v.split("+") as Game[]).then(() => toast(t("Gespeichert", "Saved"))).catch(e => toast(e.message))}
          options={[{ value: "mtg", label: t("Nur Magic", "Magic only") }, { value: "dcg", label: t("Nur Digimon", "Digimon only") }, { value: "mtg+dcg", label: t("Beides", "Both") }]} />
        {games.includes("dcg") && <DigimonState open={settings} />}
        <p className="small">
          Kartenscanner {version}. {t("Kartendaten von", "Card data from")} <a href="https://scryfall.com" target="_blank" rel="noreferrer">Scryfall</a> {t("und", "and")} <a href="https://digimoncard.io/api-documentation" target="_blank" rel="noreferrer">DigimonCard.io</a>,{" "}
          {t("Preise von", "prices from")} <a href="https://www.cardmarket.com" target="_blank" rel="noreferrer">Cardmarket</a>. {t("Digimon Card Game gehört Bandai.", "Digimon Card Game belongs to Bandai.")}
        </p>
        <p className="small" lang="en">
          Kartenscanner is unofficial Fan Content permitted under the Fan Content Policy. Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC.
        </p>
        <p className="small">© 2026 Finraen, {t("Code unter MIT-Lizenz.", "code under the MIT License.")}</p>
        <div className="actions"><button className="btn" onClick={() => setSettings(false)}>{t("Fertig", "Done")}</button></div>
      </Dialog>
    </MotionConfig>
  );
}

/** Startanimation: einmal pro App-Start, Klick oder Taste überspringt sie. Die App lädt dahinter schon weiter. */
function Splash() {
  const [open, setOpen] = useState(() => { try { return !sessionStorage.getItem("splash"); } catch { return false; } });
  useEffect(() => {
    if (!open) return;
    const close = () => { try { sessionStorage.setItem("splash", "1"); } catch { /* Speicher gesperrt */ } setOpen(false); };
    const t = setTimeout(close, 2300);
    addEventListener("pointerdown", close); addEventListener("keydown", close);
    return () => { clearTimeout(t); removeEventListener("pointerdown", close); removeEventListener("keydown", close); };
  }, [open]);
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="splash" aria-hidden="true" exit={{ opacity: 0 }} transition={{ duration: .35, ease: EASE }}>
          <div className="splash-card">
            {PIXELS.map((c, i) => <i key={i} style={{ background: `var(${c})`, animationDelay: `${i * 80}ms` }} />)}
            <b />
          </div>
          <div className="splash-name">Kartenscanner</div>
          <div className="splash-by">© Finraen</div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

/** Digimon-Liste kommt erst beim Einschalten von DigimonCard.io: Zustand anzeigen, solange das Fenster offen ist. */
function DigimonState({ open }: { open: boolean }) {
  const [state, setState] = useState("");
  useEffect(() => {
    if (!open) return;
    const poll = () => api<{ digimon: string }>("/api/settings").then(s => setState(s.digimon)).catch(() => {});
    poll(); const t = setInterval(poll, 1500); return () => clearInterval(t);
  }, [open]);
  const text: Record<string, string> = {
    "lädt": t("Digimon-Kartenliste wird von DigimonCard.io geladen …", "Loading the Digimon card list from DigimonCard.io …"),
    "bereit": t("Digimon-Kartenliste ist geladen.", "The Digimon card list is loaded."),
    "fehler": t("Die Digimon-Kartenliste konnte nicht geladen werden. Ist der PC online? Beim nächsten Start versucht es die App erneut.", "The Digimon card list could not be loaded. Is the PC online? The app tries again at the next start."),
  };
  return text[state] ? <p className="small">{text[state]}</p> : null;
}
