import { useMemo, useState } from "react";
import { Heart, MapPin, Plus, ShieldAlert, Sparkles, X } from "lucide-react";
import {
  VALID_ZONES,
  ZONE_LABELS,
  type ConstraintRule,
  type ConstraintType,
  type Guest,
  type ZoneType,
} from "../types/solver";

interface RulesStepProps {
  guests: Guest[];
  constraints: ConstraintRule[];
  onAddRule: (rule: ConstraintRule) => void;
  onRemoveRule: (ruleId: string) => void;
  onPrevStep: () => void;
  onNextStep: () => void;
}

export function RulesStep({
  guests,
  constraints,
  onAddRule,
  onRemoveRule,
  onPrevStep,
  onNextStep,
}: RulesStepProps) {
  const [ruleType, setRuleType] = useState<ConstraintType>("must_separate");
  const [guestA, setGuestA] = useState(guests[0]?.id ?? "");
  const [guestB, setGuestB] = useState(guests[1]?.id ?? "");
  const [guestAQuery, setGuestAQuery] = useState("");
  const [guestBQuery, setGuestBQuery] = useState("");
  const [targetZone, setTargetZone] = useState<ZoneType>("mandap_front");
  const [weight, setWeight] = useState(25);
  const [reason, setReason] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const isSoftRule = ruleType === "prefer_together" || ruleType === "zone_preference";

  const guestMap = useMemo(() => {
    const map = new Map<string, Guest>();
    for (const g of guests) map.set(g.id, g);
    return map;
  }, [guests]);

  const preAddWarning = useMemo(() => {
    const gA = guestMap.get(guestA);
    const gB = ruleType !== "zone_preference" ? guestMap.get(guestB) : undefined;
    if (!gA || !gB) return null;

    if (
      ruleType === "must_separate" &&
      gA.fixed_table_id &&
      gA.fixed_table_id === gB.fixed_table_id
    ) {
      return `Pinned Table Conflict: ${gA.name} (${gA.id}) and ${gB.name} (${gB.id}) are both locked to ${gA.fixed_table_id}, so 'must_separate' cannot be satisfied.`;
    }

    if (ruleType === "must_sit_together") {
      if (
        gA.fixed_table_id &&
        gB.fixed_table_id &&
        gA.fixed_table_id !== gB.fixed_table_id
      ) {
        return `Pinned Table Conflict: ${gA.name} (${gA.fixed_table_id}) and ${gB.name} (${gB.fixed_table_id}) are locked to different tables, so 'must_sit_together' cannot be satisfied.`;
      }

      // Check connected component size if gA and gB are merged
      const adj = new Map<string, Set<string>>();
      for (const r of constraints) {
        if (r.type === "must_sit_together" && r.guest_b) {
          if (!adj.has(r.guest_a)) adj.set(r.guest_a, new Set());
          if (!adj.has(r.guest_b)) adj.set(r.guest_b, new Set());
          adj.get(r.guest_a)!.add(r.guest_b);
          adj.get(r.guest_b)!.add(r.guest_a);
        }
      }
      if (!adj.has(gA.id)) adj.set(gA.id, new Set());
      if (!adj.has(gB.id)) adj.set(gB.id, new Set());
      adj.get(gA.id)!.add(gB.id);
      adj.get(gB.id)!.add(gA.id);

      const visited = new Set<string>();
      const queue = [gA.id];
      while (queue.length > 0) {
        const curr = queue.pop()!;
        if (visited.has(curr)) continue;
        visited.add(curr);
        for (const nxt of adj.get(curr) ?? []) {
          if (!visited.has(nxt)) queue.push(nxt);
        }
      }
      if (visited.size > 10) {
        return `Capacity Overflow Chain: Merging ${gA.id} and ${gB.id} creates a 'must_sit_together' group of ${visited.size} guests, exceeding the 10-seat table limit.`;
      }
    }

    return null;
  }, [constraints, guestA, guestB, guestMap, ruleType]);

  const filteredGuestsA = useMemo(() => {
    const q = guestAQuery.trim().toLowerCase();
    if (!q) return guests;
    return guests.filter(
      (g) =>
        g.name.toLowerCase().includes(q) ||
        g.id.toLowerCase().includes(q) ||
        (g.group ?? "").toLowerCase().includes(q)
    );
  }, [guests, guestAQuery]);

  const filteredGuestsB = useMemo(() => {
    const q = guestBQuery.trim().toLowerCase();
    if (!q) return guests;
    return guests.filter(
      (g) =>
        g.name.toLowerCase().includes(q) ||
        g.id.toLowerCase().includes(q) ||
        (g.group ?? "").toLowerCase().includes(q)
    );
  }, [guests, guestBQuery]);

  const hardRules = useMemo(
    () =>
      constraints.filter(
        (r) => r.type === "must_separate" || r.type === "must_sit_together"
      ),
    [constraints]
  );

  const softRules = useMemo(
    () =>
      constraints.filter(
        (r) => r.type === "prefer_together" || r.type === "zone_preference"
      ),
    [constraints]
  );

  function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    setFormError(null);

    if (!guestA || !guestMap.has(guestA)) {
      setFormError("Please select a valid primary guest.");
      return;
    }

    if (ruleType !== "zone_preference") {
      if (!guestB || !guestMap.has(guestB)) {
        setFormError("Please select a valid second guest.");
        return;
      }
      if (guestA === guestB) {
        setFormError("Guest A and Guest B must be different people.");
        return;
      }
    }

    const id = `RULE_${Date.now().toString(36).toUpperCase()}_${constraints.length + 1}`;
    const newRule: ConstraintRule =
      ruleType === "zone_preference"
        ? {
            id,
            type: ruleType,
            guest_a: guestA,
            target_zone: targetZone,
            weight,
            reason: reason.trim() || null,
          }
        : {
            id,
            type: ruleType,
            guest_a: guestA,
            guest_b: guestB,
            weight,
            reason: reason.trim() || null,
          };

    onAddRule(newRule);
    setReason("");
  }

  function guestLabel(id: string | null | undefined): string {
    if (!id) return "—";
    const g = guestMap.get(id);
    return g ? `${g.name} (${g.id})` : id;
  }

  return (
    <section className="space-y-6">
      {/* Visual Rule Builder */}
      <div className="rounded-xl border border-gold/40 bg-ivory-card p-5 shadow-sm">
        <h2 className="font-display text-lg font-bold text-maroon">
          Constraint &amp; Affinity Rule Builder
        </h2>
        <p className="mb-4 text-xs text-charcoal/65">
          Hard rules (`must_separate`, `must_sit_together`) enforce zero-violation seating; soft rules
          (`prefer_together`, `zone_preference`) guide affinity optimization.
        </p>

        {formError && (
          <div className="mb-3 rounded-lg border border-crimson/40 bg-crimson/10 px-3 py-2 text-xs font-medium text-crimson">
            {formError}
          </div>
        )}

        {preAddWarning && (
          <div className="mb-3 flex items-start gap-2 rounded-lg border border-amber-500/50 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-900">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-crimson" />
            <span>{preAddWarning}</span>
          </div>
        )}

        <form onSubmit={handleAdd} className="grid grid-cols-1 gap-3 sm:grid-cols-6">
          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-semibold text-charcoal/70">Rule Type</label>
            <select
              value={ruleType}
              onChange={(e) => setRuleType(e.target.value as ConstraintType)}
              className="w-full rounded-lg border border-gold/40 bg-white px-3 py-2 text-sm focus:border-maroon focus:outline-none"
            >
              <option value="must_separate">Hard Grudge (must_separate)</option>
              <option value="must_sit_together">Hard Couple/Family (must_sit_together)</option>
              <option value="prefer_together">Soft Bond (prefer_together)</option>
              <option value="zone_preference">Zone Preference (zone_preference)</option>
            </select>
          </div>

          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-semibold text-charcoal/70">Guest A</label>
            <input
              type="text"
              placeholder="Filter Guest A (name or G001)..."
              value={guestAQuery}
              onChange={(e) => {
                const q = e.target.value;
                setGuestAQuery(q);
                const lower = q.trim().toLowerCase();
                if (lower) {
                  const firstMatch = guests.find(
                    (g) =>
                      g.name.toLowerCase().includes(lower) ||
                      g.id.toLowerCase().includes(lower)
                  );
                  if (firstMatch) setGuestA(firstMatch.id);
                }
              }}
              className="mb-1.5 w-full rounded-lg border border-gold/35 bg-ivory px-2.5 py-1.5 text-xs focus:border-maroon focus:outline-none"
            />
            <select
              value={guestA}
              onChange={(e) => setGuestA(e.target.value)}
              className="w-full rounded-lg border border-gold/40 bg-white px-3 py-2 text-sm focus:border-maroon focus:outline-none"
            >
              {filteredGuestsA.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.name} ({g.id})
                </option>
              ))}
            </select>
          </div>

          {ruleType === "zone_preference" ? (
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-semibold text-charcoal/70">
                Target Hall Zone
              </label>
              <select
                value={targetZone}
                onChange={(e) => setTargetZone(e.target.value as ZoneType)}
                className="w-full rounded-lg border border-gold/40 bg-white px-3 py-2 text-sm focus:border-maroon focus:outline-none"
              >
                {VALID_ZONES.map((z) => (
                  <option key={z} value={z}>
                    {ZONE_LABELS[z].label} ({z})
                  </option>
                ))}
              </select>
            </div>
          ) : (
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-semibold text-charcoal/70">Guest B</label>
              <input
                type="text"
                placeholder="Filter Guest B (name or G002)..."
                value={guestBQuery}
                onChange={(e) => {
                  const q = e.target.value;
                  setGuestBQuery(q);
                  const lower = q.trim().toLowerCase();
                  if (lower) {
                    const firstMatch = guests.find(
                      (g) =>
                        g.name.toLowerCase().includes(lower) ||
                        g.id.toLowerCase().includes(lower)
                    );
                    if (firstMatch) setGuestB(firstMatch.id);
                  }
                }}
                className="mb-1.5 w-full rounded-lg border border-gold/35 bg-ivory px-2.5 py-1.5 text-xs focus:border-maroon focus:outline-none"
              />
              <select
                value={guestB}
                onChange={(e) => setGuestB(e.target.value)}
                className="w-full rounded-lg border border-gold/40 bg-white px-3 py-2 text-sm focus:border-maroon focus:outline-none"
              >
                {filteredGuestsB.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name} ({g.id})
                  </option>
                ))}
              </select>
            </div>
          )}

          {isSoftRule && (
            <div className="sm:col-span-1">
              <label className="mb-1 block text-xs font-semibold text-charcoal/70">Weight</label>
              <input
                type="number"
                min={0}
                max={1000}
                step={1}
                value={weight}
                onChange={(e) => setWeight(Number(e.target.value))}
                className="w-full rounded-lg border border-gold/40 bg-white px-3 py-2 text-sm focus:border-maroon focus:outline-none"
              />
            </div>
          )}

          <div className={isSoftRule ? "sm:col-span-4" : "sm:col-span-5"}>
            <label className="mb-1 block text-xs font-semibold text-charcoal/70">
              Reason / Planner Note
            </label>
            <input
              type="text"
              placeholder="e.g. Old family feud, Newlyweds, Elder mandap view..."
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className="w-full rounded-lg border border-gold/40 bg-white px-3 py-2 text-sm focus:border-maroon focus:outline-none"
            />
          </div>

          <div className="flex items-end sm:col-span-1">
            <button
              type="submit"
              className="inline-flex w-full cursor-pointer items-center justify-center gap-1.5 rounded-lg bg-maroon px-4 py-2 text-sm font-semibold text-ivory transition hover:bg-maroon-dark"
            >
              <Plus className="h-4 w-4" />
              Add Rule
            </button>
          </div>
        </form>
      </div>

      {/* Hard vs Soft Rule Pills */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Hard Constraints */}
        <div className="rounded-xl border border-gold/40 bg-ivory-card p-5 shadow-sm">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="font-display flex items-center gap-2 text-base font-bold text-maroon">
              <ShieldAlert className="h-4 w-4 text-crimson" />
              Hard Constraints ({hardRules.length})
            </h3>
            <span className="rounded-full bg-crimson/10 px-2.5 py-0.5 text-[11px] font-semibold text-crimson">
              Zero Tolerance
            </span>
          </div>
          <div className="flex max-h-80 flex-wrap gap-2 overflow-auto pr-1">
            {hardRules.length === 0 ? (
              <p className="text-xs text-charcoal/55">No hard constraints configured.</p>
            ) : (
              hardRules.map((rule) => {
                const isSep = rule.type === "must_separate";
                return (
                  <div
                    key={rule.id}
                    className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-medium ${
                      isSep
                        ? "border-crimson/35 bg-crimson/10 text-crimson"
                        : "border-emerald/35 bg-emerald/10 text-emerald"
                    }`}
                  >
                    {isSep ? (
                      <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                    ) : (
                      <Heart className="h-3.5 w-3.5 shrink-0" />
                    )}
                    <span>
                      <strong>{isSep ? "Separate:" : "Together:"}</strong> {guestLabel(rule.guest_a)}{" "}
                      {isSep ? "≠" : "&"} {guestLabel(rule.guest_b)}
                      {rule.reason ? ` — ${rule.reason}` : ""}
                    </span>
                    <button
                      type="button"
                      onClick={() => onRemoveRule(rule.id)}
                      aria-label={`Delete rule ${rule.id}`}
                      className="cursor-pointer rounded-full p-0.5 transition hover:bg-black/10"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Soft Preferences */}
        <div className="rounded-xl border border-gold/40 bg-ivory-card p-5 shadow-sm">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="font-display flex items-center gap-2 text-base font-bold text-maroon">
              <Sparkles className="h-4 w-4 text-gold" />
              Soft Preferences ({softRules.length})
            </h3>
            <span className="rounded-full bg-gold/20 px-2.5 py-0.5 text-[11px] font-semibold text-maroon-dark">
              Affinity Weighted
            </span>
          </div>
          <div className="flex max-h-80 flex-wrap gap-2 overflow-auto pr-1">
            {softRules.length === 0 ? (
              <p className="text-xs text-charcoal/55">No soft preferences configured.</p>
            ) : (
              softRules.map((rule) => {
                const isZone = rule.type === "zone_preference";
                return (
                  <div
                    key={rule.id}
                    className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-medium ${
                      isZone
                        ? "border-gold/50 bg-gold/15 text-maroon-dark"
                        : "border-maroon/25 bg-maroon/10 text-maroon"
                    }`}
                  >
                    {isZone ? (
                      <MapPin className="h-3.5 w-3.5 shrink-0" />
                    ) : (
                      <Sparkles className="h-3.5 w-3.5 shrink-0" />
                    )}
                    <span>
                      {isZone ? (
                        <>
                          <strong>Zone:</strong> {guestLabel(rule.guest_a)} &rarr;{" "}
                          {rule.target_zone} (w:{rule.weight})
                        </>
                      ) : (
                        <>
                          <strong>Prefer:</strong> {guestLabel(rule.guest_a)} +{" "}
                          {guestLabel(rule.guest_b)} (w:{rule.weight})
                        </>
                      )}
                    </span>
                    <button
                      type="button"
                      onClick={() => onRemoveRule(rule.id)}
                      aria-label={`Delete rule ${rule.id}`}
                      className="cursor-pointer rounded-full p-0.5 transition hover:bg-black/10"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>

      <div className="flex items-center justify-between">
        <button
          type="button"
          onClick={onPrevStep}
          className="cursor-pointer rounded-lg border border-gold/50 bg-ivory-card px-4 py-2 text-sm font-semibold text-maroon transition hover:bg-gold/10"
        >
          &larr; Back to Guests
        </button>
        <button
          type="button"
          onClick={onNextStep}
          className="cursor-pointer rounded-lg bg-maroon px-5 py-2 text-sm font-semibold text-ivory transition hover:bg-maroon-dark"
        >
          Continue to Floor Plan &rarr;
        </button>
      </div>
    </section>
  );
}
