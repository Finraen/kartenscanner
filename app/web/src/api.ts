import { locale, t } from "./i18n";

export type Game = "mtg" | "dcg";
export interface Card { key: string; name: string; de?: string | null; number?: string; img: string | null; colors: string[]; price?: number | null }
export interface DeckCard extends Card { section: "main" | "side"; need: number; have: number }
export interface DeckSummary { id: number; name: string; kind: "list" | "built"; total: number; owned: number; value: number; missing_value: number; covers: (string | null)[]; pixels: { colors: string[]; on: boolean }[] }
export interface Deck { id: number; name: string; game: Game; kind: "list" | "built"; cards: DeckCard[] }
export interface CompareResult {
  target: { id: number; name: string }; base: { id: number; name: string }; game: Game;
  add: (Card & { need: number; have: number })[]; remove: (Card & { need: number })[]; keep: number; text: string; buy_total: number; buy_cost: number;
}
export interface CollectionItem extends Card { langs: Record<string, number> }
export interface ScanRow extends Card { id: number; time: number; game: Game; lang: string; unsure: boolean; alts: (Card & { game: Game })[] }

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
export const MULTI = t("mehrfarbig", "multi");
export function colorLabel(colors: string[], game: Game): string {
  if (colors.length === 0) return game === "mtg" ? t("farblos", "colorless") : t("ohne", "none");
  if (colors.length > 2 || (game === "mtg" && colors.length === 2)) return MULTI;
  return NAMES[colors[0]] ?? colors[0];
}
