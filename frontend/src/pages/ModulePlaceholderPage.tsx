import { Layers } from "lucide-react";

interface ModulePlaceholderPageProps {
  title: string;
  phase: string;
  description: string;
}

export function ModulePlaceholderPage({
  title,
  phase,
  description,
}: ModulePlaceholderPageProps) {
  return (
    <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
      <div className="mx-auto h-11 w-11 rounded-full bg-slate-100 text-slate-600 flex items-center justify-center">
        <Layers className="h-5 w-5" />
      </div>
      <p className="mt-3 text-xs font-semibold uppercase tracking-wider text-blue-600">
        Scheduled for {phase}
      </p>
      <h1 className="mt-1 text-xl font-semibold text-slate-900">{title}</h1>
      <p className="mt-2 max-w-md mx-auto text-sm text-slate-600">
        {description}
      </p>
    </div>
  );
}
