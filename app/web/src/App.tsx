import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { api } from "./api";
import { t } from "./i18n";
import { useApp, useRoute } from "./state";
import { burst, EASE, Icon, Tabs } from "./components/ui";
import { DecksView } from "./views/Decks";
import { DeckView } from "./views/Deck";
import { CompareView } from "./views/Compare";
import { CollectionView } from "./views/Collection";
import { endRecount, RecountView } from "./views/Recount";
import { ScanView } from "./views/Scan";
import { SettingsDialog, type UpdateState } from "./views/Settings";
import { SetupDialog } from "./views/Setup";

const PIXELS = ["--c-r", "--yel", "--teal", "--teal", "--c-r", "--yel"];
const NAV = [{ id: "decks", label: "Decks" }, { id: "sammlung", label: t("Sammlung", "Collection") }, { id: "scan", label: t("Scannen", "Scan") }];

export function App() {
  const route = useRoute();
  const { game, setGame, games, setup } = useApp();
  const [settings, setSettings] = useState(false), [wizard, setWizard] = useState(false);
  useEffect(() => { if (setup) setWizard(true); }, [setup]);
  // Der Server sieht beim Start einmal nach, ob es eine neue Version gibt
  const [fresh, setFresh] = useState<UpdateState["new_version"]>(null);
  useEffect(() => { const timer = setTimeout(() => api<UpdateState>("/api/update").then(u => setFresh(u.new_version)).catch(() => {}), 6000); return () => clearTimeout(timer); }, []);
  const [status, setStatus] = useState({ ready: false, failed: false, phone: false, scans: 0 });
  useEffect(() => {
    const poll = () => Promise.all([api<{ ready: boolean; failed: boolean; phone: boolean }>("/api/status"), api<unknown[]>("/api/scan/session")])
      .then(([s, rows]) => setStatus(old => {
        const now = { ready: s.ready, failed: s.failed, phone: s.phone, scans: rows.length };
        return JSON.stringify(now) === JSON.stringify(old) ? old : now; // nichts Neues: nicht neu zeichnen
      })).catch(() => {});
    poll(); const t = setInterval(poll, 2000); return () => clearInterval(t);
  }, []);

  useEffect(() => { endRecount(); }, []);

  // Haupttasten sprühen beim Drücken bunte Pixel
  useEffect(() => {
    const on = (e: MouseEvent) => { const k = (e.target as Element).closest(".key:not([disabled]), .key2, .btn.primary"); if (k) burst(k); };
    addEventListener("click", on); return () => removeEventListener("click", on);
  }, []);

  const [name, a, b] = route;
  const section = name === "deck" || name === "compare" || name === "recount" ? "decks" : name;
  // Schlüssel für den Seitenübergang: Spielwechsel lädt die Ansicht neu
  const viewKey = `${name === "sammlung" ? name : route.join("/")}|${game}`;
  const view = name === "deck" && a ? <DeckView id={a} />
    : name === "compare" && a && b ? <CompareView target={a} base={b} />
    : name === "recount" && a ? <RecountView id={a} />
    : name === "sammlung" ? <CollectionView section={a} />
    : name === "scan" ? <ScanView deckName={a ? decodeURIComponent(a) : undefined} />
    : <DecksView />;

  return (
    <>
      <div className="shell">
        <header className="top">
          <div className="brand"><span className="brand-mark" aria-hidden="true">
            {PIXELS.map((c, i) => <i key={i} style={{ background: `var(${c})` }} />)}
          </span>Kartenscanner</div>
          <nav className="nav" aria-label={t("Bereiche", "Sections")}>
            {NAV.map(n => (
              <a key={n.id} href={`#/${n.id}`} aria-current={section === n.id ? "page" : undefined}>
                {section === n.id && <motion.span layoutId="nav-line" className="nav-line" transition={{ duration: .3, ease: EASE }} />}
                <span>{n.label}</span>
                {n.id === "scan" && status.scans > 0 && <span className="count" aria-label={t(`${status.scans} ungespeicherte Scans`, `${status.scans} unsaved scans`)}>{status.scans}</span>}
              </a>
            ))}
          </nav>
          <div className="grow" />
          {/* Auf der Scan-Seite steht der Zustand schon groß am Kartenschacht */}
          {(section !== "scan" || status.failed) && <div className={`status${status.failed ? " bad" : status.ready && status.phone ? " on" : ""}`}><i />{status.failed ? t("Erkennung startet nicht", "Recognition does not start") : !status.ready ? t("Erkennung lädt", "Loading recognition") : status.phone ? t("Scanner bereit", "Scanner ready") : t("Handy nicht verbunden", "Phone not connected")}</div>}
          {games.length > 1 && <Tabs id="game" label={t("Spiel", "Game")} className="seg" value={game} onChange={g => { setGame(g); if (section === "decks") location.hash = "#/decks"; }}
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
        <footer className="mark">{fresh && <a href={fresh.url} target="_blank" rel="noreferrer">{t(`Version ${fresh.version} ist da`, `Version ${fresh.version} is available`)}</a>}© Finraen</footer>
      </div>
      <Splash />
      <SettingsDialog open={settings} onClose={() => setSettings(false)} onSetup={() => { setSettings(false); setWizard(true); }} />
      <SetupDialog open={wizard} onClose={() => setWizard(false)} />
    </>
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
