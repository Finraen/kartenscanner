/** Der Server schreibt die gewählte Sprache in <html lang>. Umschalten lädt die Seite neu, deshalb reicht eine Konstante. */
export const lang = document.documentElement.lang === "en" ? "en" : "de";
export const locale = lang === "en" ? "en-GB" : "de-DE";
export const t = (de: string, en: string) => (lang === "en" ? en : de);
export const nCards = (n: number) => `${n} ${n === 1 ? t("Karte", "card") : t("Karten", "cards")}`;
/** Sprache, in der Karten von Hand zuerst eingetragen und angezeigt werden */
export const cardLang = lang === "en" ? "EN" : "DE";
