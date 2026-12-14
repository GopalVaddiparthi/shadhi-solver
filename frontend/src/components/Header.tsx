import { Crown, Globe, RotateCcw, Sparkles } from "lucide-react";

interface HeaderProps {
  apiUrl: string;
  onApiUrlChange: (url: string) => void;
  apiHealthy: boolean | null;
  onCheckHealth: () => void;
  onLoadPreset: () => void;
  onResetWorkspace: () => void;
}

export function Header({
  apiUrl,
  onApiUrlChange,
  apiHealthy,
  onCheckHealth,
  onLoadPreset,
  onResetWorkspace,
}: HeaderProps) {
  return (
    <header className="border-b-2 border-gold/40 bg-maroon text-ivory shadow-md">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6 lg:px-8">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-gold/60 bg-maroon-dark shadow-inner">
            <Crown className="h-6 w-6 text-gold-light" />
          </div>
          <div>
            <h1 className="font-display text-2xl font-bold tracking-tight text-ivory">
              Shaadi Seating Solver
            </h1>
            <p className="text-xs font-medium tracking-wider text-gold-light uppercase">
              Royal Banquet Constraint Optimizer
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 rounded-lg border border-gold/40 bg-maroon-dark/80 px-3 py-1.5">
            <Globe className="h-4 w-4 text-gold-light" />
            <label htmlFor="api-endpoint" className="sr-only">
              API Endpoint
            </label>
            <input
              id="api-endpoint"
              type="url"
              value={apiUrl}
              onChange={(e) => onApiUrlChange(e.target.value)}
              placeholder="http://127.0.0.1:8000"
              className="w-56 bg-transparent text-xs text-ivory placeholder:text-ivory/50 focus:outline-none sm:w-64"
            />
            <button
              type="button"
              onClick={onCheckHealth}
              title="Ping /health endpoint"
              className="flex items-center gap-1.5 rounded border border-gold/30 px-2 py-0.5 text-[11px] font-medium text-ivory/90 transition hover:bg-maroon"
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  apiHealthy === true
                    ? "bg-emerald-400"
                    : apiHealthy === false
                      ? "bg-red-400"
                      : "bg-gold-light/60"
                }`}
              />
              {apiHealthy === true ? "Live" : apiHealthy === false ? "Offline" : "Ping"}
            </button>
          </div>

          <button
            type="button"
            onClick={onLoadPreset}
            className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-gold-light bg-gradient-to-r from-gold to-gold-light px-4 py-2 text-sm font-semibold text-maroon-dark shadow-sm transition hover:brightness-105 active:scale-[0.99]"
          >
            <Sparkles className="h-4 w-4" />
            Load 400-Guest Royal Wedding Preset
          </button>

          <button
            type="button"
            onClick={onResetWorkspace}
            title="Reset workspace to empty state"
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-gold/50 bg-maroon-dark px-3.5 py-2 text-sm font-semibold text-ivory shadow-sm transition hover:border-gold-light hover:bg-maroon-dark/80 active:scale-[0.99]"
          >
            <RotateCcw className="h-4 w-4 text-gold-light" />
            Reset / New
          </button>
        </div>
      </div>
    </header>
  );
}
