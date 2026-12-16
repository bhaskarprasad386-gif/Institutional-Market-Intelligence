/** Weekly RSI35 positional recovery scanner. Pure EOD evaluation, no orders. */
export type WeeklyBar = { week: string; close: number; rsi14: number };
export type Strength = { rs5: number; rs20: number };
export type RecoverySignal = {
  stock: string; state: "WATCH" | "CONFIRMED" | "CANCELLED";
  signalWeek: string; signalClose: number; confirmationWeek?: string;
  sectorRs5: number; sectorRs20: number; reason: string;
};
export function scanWeeklyRsi35(
  stock: string, bars: WeeklyBar[], sectorStrength: Strength,
  activePosition = false
): RecoverySignal[] {
  if (!stock || bars.some(b => !Number.isFinite(b.close) || b.close <= 0 ||
      !Number.isFinite(b.rsi14) || b.rsi14 < 0 || b.rsi14 > 100) ||
      !Number.isFinite(sectorStrength.rs5) || !Number.isFinite(sectorStrength.rs20))
    throw new Error("Invalid weekly market data");
  if (activePosition || (sectorStrength.rs5 <= 0 && sectorStrength.rs20 <= 0)) return [];
  const out: RecoverySignal[] = [];
  for (let i = 1; i < bars.length; i++) {
    if (!(bars[i - 1].rsi14 >= 35 && bars[i].rsi14 < 35)) continue;
    const signal = bars[i];
    const future = bars.slice(i + 1, i + 5);
    const confirmed = future.find(b => b.close > signal.close);
    const state = confirmed ? "CONFIRMED" : future.length === 4 ? "CANCELLED" : "WATCH";
    out.push({
      stock, state, signalWeek: signal.week, signalClose: signal.close,
      ...(confirmed ? { confirmationWeek: confirmed.week } : {}),
      sectorRs5: sectorStrength.rs5, sectorRs20: sectorStrength.rs20,
      reason: confirmed ? "Higher weekly close within four weeks; entry at next session open" :
        state === "CANCELLED" ? "No higher weekly close in four weeks" : "Awaiting weekly confirmation"
    });
  }
  return out;
}
