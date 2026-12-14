import { useMemo, useRef, useState } from "react";
import { Download, Plus, Search, Trash2, Upload, UserCheck } from "lucide-react";
import { MAX_GUESTS, type Guest, type SideType, type Table } from "../types/solver";

interface GuestsStepProps {
  guests: Guest[];
  tables: Table[];
  onAddGuest: (guest: Guest) => void;
  onRemoveGuest: (guestId: string) => void;
  onReplaceGuests: (guests: Guest[]) => void;
  onClearAll: () => void;
  onNextStep: () => void;
}

function parseCsvLine(line: string): string[] {
  const cols: string[] = [];
  let current = "";
  let inQuotes = false;
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        current += '"';
        i += 1;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === "," && !inQuotes) {
      cols.push(current.trim());
      current = "";
    } else {
      current += ch;
    }
  }
  cols.push(current.trim());
  return cols;
}

export function GuestsStep({
  guests,
  tables,
  onAddGuest,
  onRemoveGuest,
  onReplaceGuests,
  onClearAll,
  onNextStep,
}: GuestsStepProps) {
  const [name, setName] = useState("");
  const [side, setSide] = useState<SideType>("bride");
  const [group, setGroup] = useState("");
  const [vip, setVip] = useState(false);
  const [dietary, setDietary] = useState("");
  const [fixedTableId, setFixedTableId] = useState("");

  const [search, setSearch] = useState("");
  const [sideFilter, setSideFilter] = useState<"all" | SideType>("all");
  const [vipOnly, setVipOnly] = useState(false);
  const [importError, setImportError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const stats = useMemo(() => {
    const bride = guests.filter((g) => g.side === "bride").length;
    const groom = guests.filter((g) => g.side === "groom").length;
    const vipCount = guests.filter((g) => g.vip).length;
    const totalCapacity = tables.reduce((acc, t) => acc + t.capacity, 0);
    return { total: guests.length, bride, groom, vipCount, totalCapacity };
  }, [guests, tables]);

  const filteredGuests = useMemo(() => {
    const q = search.trim().toLowerCase();
    return guests.filter((g) => {
      if (sideFilter !== "all" && g.side !== sideFilter) return false;
      if (vipOnly && !g.vip) return false;
      if (!q) return true;
      return (
        g.name.toLowerCase().includes(q) ||
        g.id.toLowerCase().includes(q) ||
        (g.group ?? "").toLowerCase().includes(q)
      );
    });
  }, [guests, search, sideFilter, vipOnly]);

  function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed || guests.length >= MAX_GUESTS) return;

    const existingIds = new Set(guests.map((g) => g.id));
    let idx = guests.length + 1;
    let nextId = `G${String(idx).padStart(3, "0")}`;
    while (existingIds.has(nextId)) {
      idx += 1;
      nextId = `G${String(idx).padStart(3, "0")}`;
    }

    onAddGuest({
      id: nextId,
      name: trimmed,
      side,
      group: group.trim() || null,
      vip,
      dietary: dietary.trim() || null,
      notes: null,
      fixed_table_id: fixedTableId || null,
    });
    setName("");
    setGroup("");
    setVip(false);
    setDietary("");
    setFixedTableId("");
  }

  function handleExportJson() {
    const blob = new Blob([JSON.stringify(guests, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "shaadi-guests.json";
    a.click();
    URL.revokeObjectURL(url);
  }

  function handleExportCsv() {
    const header = "id,name,side,group,vip,dietary,fixed_table_id";
    const rows = guests.map((g) =>
      [
        g.id,
        `"${g.name.replace(/"/g, '""')}"`,
        g.side,
        `"${(g.group ?? "").replace(/"/g, '""')}"`,
        String(g.vip),
        `"${(g.dietary ?? "").replace(/"/g, '""')}"`,
        g.fixed_table_id ?? "",
      ].join(",")
    );
    const blob = new Blob([[header, ...rows].join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "shaadi-guests.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  async function handleFileImport(e: React.ChangeEvent<HTMLInputElement>) {
    setImportError(null);
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      if (file.name.toLowerCase().endsWith(".json")) {
        const parsed = JSON.parse(text) as unknown;
        if (!Array.isArray(parsed)) throw new Error("JSON must be an array of Guest objects");
        const normalized: Guest[] = parsed.slice(0, MAX_GUESTS).map((raw, idx) => {
          const item = raw as Record<string, unknown>;
          const rawSide = String(item.side ?? "both").toLowerCase();
          const validSide: SideType =
            rawSide === "bride" || rawSide === "groom" || rawSide === "both" ? rawSide : "both";
          return {
            id: String(item.id ?? `G${String(idx + 1).padStart(3, "0")}`),
            name: String(item.name ?? `Guest ${idx + 1}`),
            side: validSide,
            group: item.group ? String(item.group) : item.family ? String(item.family) : null,
            vip: Boolean(item.vip),
            dietary: item.dietary ? String(item.dietary) : null,
            notes: item.notes ? String(item.notes) : null,
            fixed_table_id: item.fixed_table_id ? String(item.fixed_table_id) : null,
          };
        });
        onReplaceGuests(normalized);
      } else {
        const lines = text.split(/\r?\n/).filter((l) => l.trim().length > 0);
        if (lines.length < 2) throw new Error("CSV must contain a header and at least one guest");
        const imported: Guest[] = lines.slice(1, MAX_GUESTS + 1).map((line, idx) => {
          const cols = parseCsvLine(line);
          const rawSide = (cols[2] ?? "both").toLowerCase();
          const validSide: SideType =
            rawSide === "bride" || rawSide === "groom" || rawSide === "both" ? rawSide : "both";
          return {
            id: cols[0] || `G${String(idx + 1).padStart(3, "0")}`,
            name: cols[1] || `Guest ${idx + 1}`,
            side: validSide,
            group: cols[3] || null,
            vip: cols[4]?.toLowerCase() === "true",
            dietary: cols[5] || null,
            notes: null,
            fixed_table_id: cols[6] || null,
          };
        });
        onReplaceGuests(imported);
      }
    } catch (err) {
      setImportError(err instanceof Error ? err.message : "Failed to parse import file");
    } finally {
      e.target.value = "";
    }
  }

  return (
    <section className="space-y-6">
      {/* KPI Cards */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
        <div className="rounded-xl border border-gold/40 bg-ivory-card p-4 shadow-sm">
          <div className="text-xs font-semibold tracking-wider text-charcoal/60 uppercase">
            Total Guests
          </div>
          <div className="mt-1 font-display text-2xl font-bold text-maroon">
            {stats.total} <span className="text-sm font-normal text-charcoal/50">/ {MAX_GUESTS}</span>
          </div>
        </div>
        <div className="rounded-xl border border-gold/40 bg-ivory-card p-4 shadow-sm">
          <div className="text-xs font-semibold tracking-wider text-charcoal/60 uppercase">
            Bride Side
          </div>
          <div className="mt-1 font-display text-2xl font-bold text-maroon">{stats.bride}</div>
        </div>
        <div className="rounded-xl border border-gold/40 bg-ivory-card p-4 shadow-sm">
          <div className="text-xs font-semibold tracking-wider text-charcoal/60 uppercase">
            Groom Side
          </div>
          <div className="mt-1 font-display text-2xl font-bold text-charcoal">{stats.groom}</div>
        </div>
        <div className="rounded-xl border border-gold/40 bg-ivory-card p-4 shadow-sm">
          <div className="text-xs font-semibold tracking-wider text-charcoal/60 uppercase">
            VIP Elders
          </div>
          <div className="mt-1 font-display text-2xl font-bold text-gold">{stats.vipCount}</div>
        </div>
        <div className="col-span-2 rounded-xl border border-gold/40 bg-ivory-card p-4 shadow-sm sm:col-span-1">
          <div className="text-xs font-semibold tracking-wider text-charcoal/60 uppercase">
            Seats Filled
          </div>
          <div
            className={`mt-1 font-display text-xl font-bold ${
              stats.total > stats.totalCapacity ? "text-crimson" : "text-emerald"
            }`}
          >
            {stats.total} / {stats.totalCapacity}
          </div>
        </div>
      </div>

      {/* Add Guest + Bulk Import/Export */}
      <div className="rounded-xl border border-gold/40 bg-ivory-card p-5 shadow-sm">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-display text-lg font-bold text-maroon">Add Guest to Roster</h2>
            <p className="text-xs text-charcoal/65">
              Matches backend `Guest` schema (`side`, `group`, `vip`, `dietary`, `fixed_table_id`).
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv,.json"
              onChange={handleFileImport}
              className="hidden"
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-gold/50 bg-ivory px-3 py-1.5 text-xs font-semibold text-maroon transition hover:bg-gold/10"
            >
              <Upload className="h-3.5 w-3.5" />
              Import CSV/JSON
            </button>
            <button
              type="button"
              onClick={onClearAll}
              disabled={guests.length === 0}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-crimson/40 bg-crimson/5 px-3 py-1.5 text-xs font-semibold text-crimson transition hover:bg-crimson/15 disabled:cursor-not-allowed disabled:opacity-45"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Clear List
            </button>
            <button
              type="button"
              onClick={handleExportCsv}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-gold/50 bg-ivory px-3 py-1.5 text-xs font-semibold text-maroon transition hover:bg-gold/10"
            >
              <Download className="h-3.5 w-3.5" />
              Export CSV
            </button>
            <button
              type="button"
              onClick={handleExportJson}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-gold/50 bg-ivory px-3 py-1.5 text-xs font-semibold text-maroon transition hover:bg-gold/10"
            >
              <Download className="h-3.5 w-3.5" />
              Export JSON
            </button>
          </div>
        </div>

        {importError && (
          <div className="mb-3 rounded-lg border border-crimson/40 bg-crimson/10 px-3 py-2 text-xs font-medium text-crimson">
            {importError}
          </div>
        )}

        <form onSubmit={handleAdd} className="grid grid-cols-1 gap-3 sm:grid-cols-6">
          <input
            type="text"
            required
            placeholder="Full Name (e.g. Meera Sharma)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="rounded-lg border border-gold/40 bg-white px-3 py-2 text-sm focus:border-maroon focus:outline-none sm:col-span-2"
          />
          <select
            value={side}
            onChange={(e) => setSide(e.target.value as SideType)}
            className="rounded-lg border border-gold/40 bg-white px-3 py-2 text-sm focus:border-maroon focus:outline-none"
          >
            <option value="bride">Bride Side</option>
            <option value="groom">Groom Side</option>
            <option value="both">Both Sides</option>
          </select>
          <input
            type="text"
            placeholder="Family / Group"
            value={group}
            onChange={(e) => setGroup(e.target.value)}
            className="rounded-lg border border-gold/40 bg-white px-3 py-2 text-sm focus:border-maroon focus:outline-none"
          />
          <input
            type="text"
            placeholder="Dietary (e.g. Jain)"
            value={dietary}
            onChange={(e) => setDietary(e.target.value)}
            className="rounded-lg border border-gold/40 bg-white px-3 py-2 text-sm focus:border-maroon focus:outline-none"
          />
          <select
            value={fixedTableId}
            onChange={(e) => setFixedTableId(e.target.value)}
            className="rounded-lg border border-gold/40 bg-white px-3 py-2 text-sm focus:border-maroon focus:outline-none"
          >
            <option value="">Any Table</option>
            {tables.map((t) => (
              <option key={t.id} value={t.id}>
                Pin: {t.name}
              </option>
            ))}
          </select>

          <div className="flex items-center justify-between gap-3 sm:col-span-6">
            <label className="inline-flex cursor-pointer items-center gap-2 text-sm font-medium text-charcoal">
              <input
                type="checkbox"
                checked={vip}
                onChange={(e) => setVip(e.target.checked)}
                className="h-4 w-4 rounded border-gold accent-maroon"
              />
              Mark as VIP Elder / Immediate Family
            </label>

            <button
              type="submit"
              disabled={guests.length >= MAX_GUESTS}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-maroon px-4 py-2 text-sm font-semibold text-ivory transition hover:bg-maroon-dark disabled:opacity-50"
            >
              <Plus className="h-4 w-4" />
              Add Guest
            </button>
          </div>
        </form>
      </div>

      {/* Searchable Guest Roster */}
      <div className="rounded-xl border border-gold/40 bg-ivory-card p-5 shadow-sm">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-charcoal/45" />
            <input
              type="text"
              placeholder="Search guests by name, ID, or family group..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full rounded-lg border border-gold/40 bg-white py-2 pr-3 pl-9 text-sm focus:border-maroon focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {(["all", "bride", "groom", "both"] as const).map((filterVal) => (
              <button
                key={filterVal}
                type="button"
                onClick={() => setSideFilter(filterVal)}
                className={`cursor-pointer rounded-lg px-3 py-1.5 text-xs font-semibold capitalize transition ${
                  sideFilter === filterVal
                    ? "bg-maroon text-ivory"
                    : "border border-gold/40 bg-ivory text-charcoal hover:bg-gold/10"
                }`}
              >
                {filterVal}
              </button>
            ))}
            <button
              type="button"
              onClick={() => setVipOnly((prev) => !prev)}
              className={`inline-flex cursor-pointer items-center gap-1 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                vipOnly
                  ? "bg-gold text-maroon-dark"
                  : "border border-gold/40 bg-ivory text-charcoal hover:bg-gold/10"
              }`}
            >
              <UserCheck className="h-3.5 w-3.5" />
              VIP Only
            </button>
          </div>
        </div>

        <div className="max-h-96 overflow-auto rounded-lg border border-gold/30">
          <table className="min-w-full divide-y divide-gold/25 text-left text-sm">
            <thead className="sticky top-0 bg-ivory text-xs font-semibold tracking-wider text-maroon uppercase">
              <tr>
                <th className="px-3 py-2.5">ID</th>
                <th className="px-3 py-2.5">Guest Name</th>
                <th className="px-3 py-2.5">Side</th>
                <th className="px-3 py-2.5">Family / Group</th>
                <th className="px-3 py-2.5">Tags</th>
                <th className="px-3 py-2.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gold/15 bg-white">
              {filteredGuests.slice(0, 150).map((g) => (
                <tr key={g.id} className="hover:bg-ivory/60">
                  <td className="px-3 py-2 font-mono text-xs text-charcoal/70">{g.id}</td>
                  <td className="px-3 py-2 font-medium text-charcoal">{g.name}</td>
                  <td className="px-3 py-2">
                    <span
                      className={`inline-flex rounded-full px-2 py-0.5 text-xs font-semibold capitalize ${
                        g.side === "bride"
                          ? "bg-maroon/10 text-maroon"
                          : g.side === "groom"
                            ? "bg-amber-900/10 text-amber-900"
                            : "bg-gold/20 text-maroon-dark"
                      }`}
                    >
                      {g.side}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-xs text-charcoal/80">{g.group ?? "—"}</td>
                  <td className="px-3 py-2">
                    <div className="flex flex-wrap gap-1">
                      {g.vip && (
                        <span className="rounded-full bg-gold/25 px-2 py-0.5 text-[11px] font-bold text-maroon-dark">
                          VIP
                        </span>
                      )}
                      {g.dietary && (
                        <span className="rounded-full bg-emerald/10 px-2 py-0.5 text-[11px] font-medium text-emerald">
                          {g.dietary}
                        </span>
                      )}
                      {g.fixed_table_id && (
                        <span className="rounded-full bg-charcoal/10 px-2 py-0.5 text-[11px] font-medium text-charcoal">
                          Pinned: {g.fixed_table_id}
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="px-3 py-2 text-right">
                    <button
                      type="button"
                      onClick={() => onRemoveGuest(g.id)}
                      aria-label={`Remove ${g.name}`}
                      className="cursor-pointer rounded p-1 text-charcoal/45 transition hover:bg-crimson/10 hover:text-crimson"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="mt-4 flex items-center justify-between text-xs text-charcoal/65">
          <span>
            Showing {Math.min(filteredGuests.length, 150)} of {filteredGuests.length} matching guests
          </span>
          <button
            type="button"
            onClick={onNextStep}
            className="cursor-pointer rounded-lg bg-maroon px-4 py-2 text-sm font-semibold text-ivory transition hover:bg-maroon-dark"
          >
            Continue to Rules &rarr;
          </button>
        </div>
      </div>
    </section>
  );
}
