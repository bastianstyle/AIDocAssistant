import { ChevronDown, ChevronRight, FileText } from "lucide-react";
import { useState } from "react";

import type { Citation } from "@/types/chat";

interface CitationCardProps {
  citation: Citation;
}

export function CitationCard({ citation }: CitationCardProps) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 text-xs">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="w-full px-3 py-2 flex items-center justify-between gap-2 text-left hover:bg-slate-100 rounded-lg transition-colors"
      >
        <div className="flex items-center gap-2 min-w-0">
          <span className="inline-flex items-center rounded bg-blue-100 px-1.5 py-0.5 font-semibold text-blue-700 shrink-0">
            {citation.source_id}
          </span>
          <FileText className="h-3.5 w-3.5 text-slate-500 shrink-0" />
          <span className="font-medium text-slate-800 truncate">
            {citation.filename}
          </span>
          {citation.page_number !== null && (
            <span className="text-slate-500 shrink-0">
              • Page {citation.page_number}
            </span>
          )}
          {citation.section_title && (
            <span className="text-slate-500 truncate hidden sm:inline">
              • {citation.section_title}
            </span>
          )}
        </div>

        <div className="flex items-center gap-2 shrink-0 text-slate-500">
          <span>{Math.round(citation.similarity_score * 100)}% match</span>
          {expanded ? (
            <ChevronDown className="h-3.5 w-3.5" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5" />
          )}
        </div>
      </button>

      {expanded && (
        <div className="px-3 pb-3 pt-1 border-t border-slate-200 text-slate-700 leading-relaxed">
          <p className="whitespace-pre-wrap">{citation.excerpt}</p>
        </div>
      )}
    </div>
  );
}
