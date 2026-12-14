import { Check, LayoutGrid, Scale, Users } from "lucide-react";

export type StepId = 1 | 2 | 3;

interface StepperNavProps {
  currentStep: StepId;
  onStepChange: (step: StepId) => void;
  guestCount: number;
  ruleCount: number;
  hasSolution: boolean;
}

export function StepperNav({
  currentStep,
  onStepChange,
  guestCount,
  ruleCount,
  hasSolution,
}: StepperNavProps) {
  const steps: Array<{
    id: StepId;
    title: string;
    subtitle: string;
    icon: typeof Users;
    badge: string;
  }> = [
    {
      id: 1,
      title: "1. Guests",
      subtitle: "Import & Roster",
      icon: Users,
      badge: `${guestCount} guests`,
    },
    {
      id: 2,
      title: "2. Rules",
      subtitle: "Grudges, Couples & Zones",
      icon: Scale,
      badge: `${ruleCount} rules`,
    },
    {
      id: 3,
      title: "3. Floor Plan",
      subtitle: "Interactive Seating Map",
      icon: LayoutGrid,
      badge: hasSolution ? "Solved" : "Ready",
    },
  ];

  return (
    <nav aria-label="Workflow steps" className="mx-auto max-w-7xl px-4 pt-6 sm:px-6 lg:px-8">
      <ol className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {steps.map((step) => {
          const Icon = step.icon;
          const isActive = currentStep === step.id;
          const isCompleted = currentStep > step.id || (step.id === 3 && hasSolution);

          return (
            <li key={step.id}>
              <button
                type="button"
                onClick={() => onStepChange(step.id)}
                className={`flex w-full cursor-pointer items-center justify-between rounded-xl border px-4 py-3.5 text-left transition ${
                  isActive
                    ? "border-gold bg-maroon text-ivory shadow-md"
                    : "border-gold/35 bg-ivory-card text-charcoal hover:border-gold hover:bg-ivory"
                }`}
              >
                <div className="flex items-center gap-3">
                  <div
                    className={`flex h-9 w-9 items-center justify-center rounded-lg border ${
                      isActive
                        ? "border-gold-light/70 bg-maroon-dark text-gold-light"
                        : isCompleted
                          ? "border-emerald/30 bg-emerald/10 text-emerald"
                          : "border-gold/30 bg-ivory text-maroon"
                    }`}
                  >
                    {isCompleted && !isActive ? (
                      <Check className="h-4 w-4" />
                    ) : (
                      <Icon className="h-4 w-4" />
                    )}
                  </div>
                  <div>
                    <div className="font-display text-base font-bold">{step.title}</div>
                    <div
                      className={`text-xs ${isActive ? "text-ivory/80" : "text-charcoal/65"}`}
                    >
                      {step.subtitle}
                    </div>
                  </div>
                </div>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                    isActive
                      ? "bg-gold/20 text-gold-light"
                      : "border border-gold/30 bg-ivory text-maroon"
                  }`}
                >
                  {step.badge}
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
