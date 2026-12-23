import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { AnimatePresence, motion } from "motion/react";
import { api, errText, type Game } from "./api";
import { t } from "./i18n";
import { Dialog, focusTitle, Icon } from "./components/ui";

const store = {
  get: (k: string) => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* privater Modus */ } },
};
export { store };

/** Route aus dem Hash: "#/deck/3" -> ["deck", "3"] */
export function useRoute(): string[] {
  const read = () => location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  const [route, setRoute] = useState(read);
  useEffect(() => { const on = () => setRoute(read()); addEventListener("hashchange", on); return () => removeEventListener("hashchange", on); }, []);
  return route.length ? route : ["decks"];
}
export const go = (hash: string) => { location.hash = hash; };

interface Ctx {
  game: Game; setGame: (g: Game) => void; 
  /** Kurze Meldung; mit undo steht „Rückgängig“ daneben, und sie bleibt bis zum Schließen oder Seitenwechsel */
  toast: (msg: string, undo?: () => void) => void;
  /** Fehlermeldung: bleibt stehen, bis man sie schließt */
  fail: (e: unknown) => void;
  /** Rückfrage vor etwas Endgültigem; yes ist die Beschriftung der Taste */
  ask: (text: string, yes: string) => Promise<boolean>;
  /** Spiele aus den Einstellungen; nur diese zeigt die Oberfläche und erkennt der Scanner */
  games: Game[]; setGames: (g: Game[]) => Promise<void>; version: string;
  /** noch keine Karten und Einrichtungshilfe nie abgeschlossen */
  setup: boolean;
}
const AppCtx = createContext<Ctx>(null!);
export const useApp = () => useContext(AppCtx);

export function AppProvider({ children }: { children: ReactNode }) {
  const [game, setGameState] = useState<Game>(store.get("game") === "dcg" ? "dcg" : "mtg");
  const [msg, setMsg] = useState<{ text: string; id: number; undo?: () => void; bad?: boolean } | null>(null);
  const [hold, setHold] = useState(false); // Maus oder Fokus auf der Meldung: nicht ausblenden
  const setGame = useCallback((g: Game) => { setGameState(g); store.set("game", g); }, []);
  const toast = useCallback((text: string, undo?: () => void) => setMsg({ text, undo, id: Date.now() }), []);
  const fail = useCallback((e: unknown) => setMsg({ text: errText(e), bad: true, id: Date.now() }), []);
  const [question, setQuestion] = useState<{ text: string; yes: string; done: (ok: boolean) => void } | null>(null);
  const ask = useCallback((text: string, yes: string) => new Promise<boolean>(done => setQuestion({ text, yes, done })), []);
  const answer = (ok: boolean) => { question?.done(ok); setQuestion(null); };
  const [games, setGamesState] = useState<Game[]>(["mtg", "dcg"]);
  const [version, setVersion] = useState(""), [setup, setSetup] = useState(false);
  const applyGames = useCallback((g: Game[]) => {
    setGamesState(g);
    setGameState(cur => { const next = g.includes(cur) ? cur : g[0]; store.set("game", next); return next; });
  }, []);
  useEffect(() => {
    api<{ games: Game[]; version: string; setup: boolean }>("/api/settings").then(s => { applyGames(s.games); setVersion(s.version); setSetup(s.setup); }).catch(() => {});
  }, [applyGames]);
  const setGames = useCallback(async (g: Game[]) => {
    const s = await api<{ games: Game[] }>("/api/settings", { method: "POST", body: { games: g } });
    applyGames(s.games);
  }, [applyGames]);
  useEffect(() => { if (!msg || msg.bad || msg.undo || hold) return; const timer = setTimeout(() => setMsg(null), 3500); return () => clearTimeout(timer); }, [msg, hold]);
  useEffect(() => { const on = () => setMsg(m => (m?.undo ? null : m)); addEventListener("hashchange", on); return () => removeEventListener("hashchange", on); }, []);
  const before = useRef<HTMLElement | null>(null); // hatte den Fokus, bevor man in die Meldung ging
  const dismiss = () => { setMsg(null); if (before.current?.isConnected) before.current.focus({ preventScroll: true }); else focusTitle(); before.current = null; };
  useEffect(() => { if (!msg) setHold(false); }, [msg]);
  useEffect(() => { document.body.dataset.game = game; }, [game]);
  return (
    <AppCtx.Provider value={{ game, setGame, toast, fail, ask, games, setGames, version, setup }}>
      {children}
      <AnimatePresence>
        {msg && (
          <motion.div key={msg.id} className={`toast${msg.bad ? " bad" : ""}`} role={msg.bad ? "alert" : "status"}
            onMouseEnter={() => setHold(true)} onMouseLeave={() => setHold(false)} onFocus={e => { setHold(true); if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) before.current = e.relatedTarget as HTMLElement; }} onBlur={() => setHold(false)}
            initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 8 }} transition={{ duration: .22, ease: [.22, 1, .36, 1] }}>
            <span>{msg.text}</span>
            {msg.undo && <button onClick={() => { msg.undo!(); dismiss(); }}>{t("Rückgängig", "Undo")}</button>}
            {(msg.bad || msg.undo) && <button className="x" onClick={dismiss} aria-label={t("Meldung schließen", "Close message")}><Icon name="x" /></button>}
          </motion.div>
        )}
      </AnimatePresence>
      <Dialog open={!!question} onClose={() => answer(false)} label={t("Bist du sicher?", "Are you sure?")}>
        <h2>{t("Bist du sicher?", "Are you sure?")}</h2>
        <p>{question?.text}</p>
        <div className="actions"><button className="btn ghost" data-autofocus onClick={() => answer(false)}>{t("Abbrechen", "Cancel")}</button><button className="btn danger" onClick={() => answer(true)}>{question?.yes}</button></div>
      </Dialog>
    </AppCtx.Provider>
  );
}

/** Daten laden mit Neuladen-Funktion; Fehler landen im Zustand, nicht in der Konsole. */
export function useData<T>(path: string | null, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) return;
    let live = true;
    fetch(path).then(async r => {
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.detail ?? `${t("Fehler", "Error")} ${r.status}`);
      return d as T;
    }).then(d => { if (live) { setData(d); setError(null); } }).catch(e => live && setError(errText(e)));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, tick, ...deps]);
  return { data, error, setData, reload: () => setTick(t => t + 1) };
}
