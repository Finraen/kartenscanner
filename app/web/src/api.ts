import { locale, t } from "./i18n";

export type Game = "mtg" | "dcg";
export interface Card { key: string; name: string; de?: string | null; number?: string; img: string | null; colors: string[]; price?: number | null }
export interface InDeck { id: number; name: string; qty: number }
export interface DeckCard extends Card { section: "main" | "side"; need: number; have: number; type: string; cmc: number | null; elsewhere: InDeck[] }
export interface DeckSummary { id: number; name: string; kind: "list" | "built"; total: number; owned: number; value: number; missing_value: number; covers: (string | null)[]; pixels: { colors: string[]; on: boolean }[] }
export interface Deck { id: number; name: string; game: Game; kind: "list" | "built"; cards: DeckCard[]; notes: string; format: string; commander: string[] }
export interface CompareResult {
  target: { id: number; name: string }; base: { id: number; name: string }; game: Game;
  add: (Card & { need: number; have: number })[]; remove: (Card & { need: number })[]; keep: number; text: string; buy_total: number; buy_cost: number;
}
/** Exemplare mit bekannter Edition; ed „fic/123“, leer = nur Foil bekannt. */
export interface Print { ed: string; foil: boolean; set: string; nr: string; price: number | null }
export interface OwnPrint extends Print { lang: string; qty: number }
export const printLabel = (p: Pick<Print, "ed" | "set" | "nr">) => (p.ed ? `${p.set} ${p.nr}` : t("Edition offen", "Edition open"));
export interface CollectionItem extends Card { prints: OwnPrint[]; langs: Record<string, number>; type: string; cmc: number | null; place: string; decks: InDeck[]; text?: string }
export interface ScanRow extends Card, Partial<Omit<Print, "price">> { id: number; time: number; game: Game; lang: string; unsure: boolean; alts: (Card & { game: Game })[] }

export async function api<T>(path: string, opts: { method?: string; body?: unknown } = {}): Promise<T> {
  const r = await fetch(path, {
    method: opts.method ?? "GET",
    headers: opts.body ? { "Content-Type": "application/json" } : undefined,
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error((data as { detail?: string }).detail ?? `${t("Fehler", "Error")} ${r.status}`);
  return data as T;
}

/** Fehler in Worten; TypeError heißt bei fetch: keine Antwort bekommen. */
export const errText = (e: unknown) => (e instanceof TypeError ? t("Das Programm antwortet nicht. Läuft der Kartenscanner noch?", "The program does not answer. Is Kartenscanner still running?") : (e as Error).message);

const EUR = new Intl.NumberFormat(locale, { style: "currency", currency: "EUR" });
/** Cardmarket-Preis als „1,12 €“; ohne Preis ein Strich. */
export const eur = (v?: number | null) => (v || v === 0 ? EUR.format(v) : "–");

export const imgUrl = (id: string) => `/img/${encodeURIComponent(id)}.jpg`;

/** Kartenfarbe -> CSS-Farbe fürs LCD. Zwei Farben werden diagonal geteilt, ab drei gold. */
const COLOR: Record<string, string> = {
  W: "var(--c-w)", U: "var(--c-u)", B: "var(--c-b)", R: "var(--c-r)", G: "var(--c-g)",
  Red: "var(--c-r)", Blue: "var(--c-u)", Yellow: "var(--c-yellow)", Green: "var(--c-g)", Black: "var(--c-b)", Purple: "var(--c-purple)", White: "var(--c-w)",
};
export function pixelPaint(colors: string[]): { bg: string; glow: string } {
  const c = colors.map(x => COLOR[x]).filter(Boolean);
  if (c.length === 0) return { bg: "var(--c-c)", glow: "var(--c-c)" };
  if (c.length === 1) return { bg: c[0], glow: c[0] };
  if (c.length === 2) return { bg: `linear-gradient(135deg, ${c[0]} 50%, ${c[1]} 50%)`, glow: c[0] };
  return { bg: "var(--c-m)", glow: "var(--c-m)" };
}
const NAMES: Record<string, string> = { W: t("weiß", "white"), U: t("blau", "blue"), B: t("schwarz", "black"), R: t("rot", "red"), G: t("grün", "green"), Red: t("rot", "red"), Blue: t("blau", "blue"), Yellow: t("gelb", "yellow"), Green: t("grün", "green"), Black: t("schwarz", "black"), Purple: t("lila", "purple"), White: t("weiß", "white") };
const TYPES: Record<string, string> = {
  Creature: t("Kreatur", "Creature"), Planeswalker: "Planeswalker", Battle: t("Schlacht", "Battle"), Instant: t("Spontanzauber", "Instant"), Sorcery: t("Hexerei", "Sorcery"),
  Artifact: t("Artefakt", "Artifact"), Enchantment: t("Verzauberung", "Enchantment"), Land: t("Land", "Land"), "Digi-Egg": t("Digi-Ei", "Digi-Egg"),
};
export const typeLabel = (type: string) => TYPES[type] ?? (type || t("ohne Typ", "no type"));
/** Der Name, den man auf der eigenen Karte liest. */
export const shown = (c: Card, german = locale === "de-DE") => (german && c.de ? c.de : c.name);
export const MULTI = t("mehrfarbig", "multi");
export function colorLabel(colors: string[], game: Game): string {
  if (colors.length === 0) return game === "mtg" ? t("farblos", "colorless") : t("ohne", "none");
  if (colors.length > 2 || (game === "mtg" && colors.length === 2)) return MULTI;
  return NAMES[colors[0]] ?? colors[0];
}
