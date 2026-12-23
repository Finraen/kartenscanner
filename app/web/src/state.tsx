import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { AnimatePresence, motion } from "motion/react";
import { api, type Game } from "./api";
import { t } from "./i18n";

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
  game: Game; setGame: (g: Game) => void; toast: (msg: string) => void;
  /** Spiele aus den Einstellungen; nur diese zeigt die Oberfläche und erkennt der Scanner */
  games: Game[]; setGames: (g: Game[]) => Promise<void>; version: string;
}
const AppCtx = createContext<Ctx>(null!);
export const useApp = () => useContext(AppCtx);

export function AppProvider({ children }: { children: ReactNode }) {
  const [game, setGameState] = useState<Game>(store.get("game") === "dcg" ? "dcg" : "mtg");
  const [msg, setMsg] = useState<{ text: string; id: number } | null>(null);
  const setGame = useCallback((g: Game) => { setGameState(g); store.set("game", g); }, []);
  const toast = useCallback((text: string) => setMsg({ text, id: Date.now() }), []);
  const [games, setGamesState] = useState<Game[]>(["mtg", "dcg"]);
  const [version, setVersion] = useState("");
  const applyGames = useCallback((g: Game[]) => {
    setGamesState(g);
    setGameState(cur => { const next = g.includes(cur) ? cur : g[0]; store.set("game", next); return next; });
  }, []);
  useEffect(() => {
    api<{ games: Game[]; version: string }>("/api/settings").then(s => { applyGames(s.games); setVersion(s.version); }).catch(() => {});
  }, [applyGames]);
  const setGames = useCallback(async (g: Game[]) => {
    const s = await api<{ games: Game[] }>("/api/settings", { method: "POST", body: { games: g } });
    applyGames(s.games);
  }, [applyGames]);
  useEffect(() => { if (!msg) return; const timer = setTimeout(() => setMsg(null), 2800); return () => clearTimeout(timer); }, [msg]);
  useEffect(() => { document.body.dataset.game = game; }, [game]);
  return (
    <AppCtx.Provider value={{ game, setGame, toast, games, setGames, version }}>
      {children}
      <AnimatePresence>
        {msg && (
          <motion.div key={msg.id} className="toast" role="status"
            initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 8 }} transition={{ duration: .22, ease: [.22, 1, .36, 1] }}>
            {msg.text}
          </motion.div>
        )}
      </AnimatePresence>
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
    }).then(d => { if (live) { setData(d); setError(null); } }).catch(e => live && setError(e.message));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, tick, ...deps]);
  return { data, error, reload: () => setTick(t => t + 1) };
}
